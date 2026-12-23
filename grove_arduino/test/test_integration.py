"""Exercise a Linux PTY with real pyserial and, when installed, Humble."""
import os
import time

import pytest

from grove_arduino.config import Config
from grove_arduino.serial_worker import Worker
from mock_arduino import open_board

pytestmark = pytest.mark.skipif(not hasattr(os, 'openpty'), reason='Needs a Unix PTY')


def wait_for(predicate, step=lambda: time.sleep(.01), timeout=5):
    end = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < end, 'Timed out waiting for bridge'
        step()


def test_idle_reset_and_recovery():
    port, board, close = open_board()
    cfg = Config({'serial.port': port, 'serial.timeout_ms': 40,
                  'connection.reconnect_interval_sec': .15,
                  **{'polling.' + k + '_hz': 0.0
                     for k in ('adc', 'button', 'bmp', 'acceleration')}})
    w = Worker(cfg, boot_delay=0)
    try:
        assert not w.submit('LED', True)
        w.start()
        wait_for(lambda: w.online)
        w.submit('LED', True)
        wait_for(lambda: board.outputs['LED'] == '1')
        time.sleep(3.3)
        assert board.online and board.outputs['LED'] == '1'
        board.reset()
        wait_for(lambda: w.count['connections'] >= 2)
        assert board.outputs['LED'] == '0'
        board.fault = 'drop'
        w.submit('LED', True)
        wait_for(lambda: not w.online, timeout=8)
        assert not w.submit('LED', True)
        board.fault = ''
        wait_for(lambda: w.online)
        assert board.outputs['LED'] == '0'
    finally:
        w.stop_event.set()
        w.join(3)
        close()
    assert not w.is_alive() and not board.online


def test_ros_graph():
    rclpy = pytest.importorskip('rclpy')
    from diagnostic_msgs.msg import DiagnosticArray
    from geometry_msgs.msg import Vector3Stamped
    from rclpy.executors import SingleThreadedExecutor
    from rclpy.qos import QoSProfile, DurabilityPolicy
    from sensor_msgs.msg import RelativeHumidity
    from std_msgs.msg import Bool, String, UInt16
    from std_srvs.srv import Trigger
    from grove_arduino.grove_arduino_node import GroveArduinoNode
    port, board, close = open_board()
    rclpy.init(args=['--ros-args', '-p', 'serial.port:=' + port,
                     '-p', 'polling.dht_hz:=0.5'])
    executor = SingleThreadedExecutor()
    node = GroveArduinoNode()
    peer = rclpy.create_node('grove_test_peer')
    executor.add_node(node)
    executor.add_node(peer)
    seen = {}
    qos = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)

    def spin():
        executor.spin_once(timeout_sec=.03)

    def check(predicate):
        wait_for(predicate, spin, timeout=8)

    def call(name):
        client = peer.create_client(Trigger, '/grove/' + name)
        check(client.service_is_ready)
        task = client.call_async(Trigger.Request())
        check(task.done)
        assert task.result().success, task.result().message

    try:
        for topic, cls in [('sensor/humidity', RelativeHumidity),
                           ('sensor/acceleration', Vector3Stamped),
                           ('state/connected', Bool), ('state/led', Bool),
                           ('state/buzzer', UInt16), ('state/oled', String),
                           ('/diagnostics', DiagnosticArray)]:
            peer.create_subscription(cls, topic if topic.startswith('/') else '/grove/' + topic,
                                     lambda msg, key=topic: seen.update({key: msg}),
                                     qos if topic.startswith('state') else 5)
        check(lambda: len(seen) == 7 and seen['state/connected'].data)
        assert seen['sensor/humidity'].relative_humidity == .65
        assert seen['sensor/acceleration'].vector.z == 9.80665
        assert seen['sensor/acceleration'].header.frame_id == 'grove_link'
        for key, cls, value in [('led', Bool, True), ('buzzer', UInt16, 440),
                                ('oled', String, 'a,b\\c\nnext')]:
            pub = peer.create_publisher(cls, '/grove/cmd/' + key, 10)
            check(lambda: pub.get_subscription_count() > 0)
            pub.publish(cls(data=value))
            check(lambda: seen['state/' + key].data == value)
        call('refresh_state')
        call('reset_outputs')
        check(lambda: not any(seen['state/' + key].data for key in ('led', 'oled', 'buzzer')))
        call('reconnect')
        assert node.worker.count['connections'] == 2
        board.reset()
        check(lambda: node.worker.count['connections'] == 3)
    finally:
        executor.shutdown()
        node.destroy_node()
        peer.destroy_node()
        close()
        rclpy.shutdown()
    assert not board.online

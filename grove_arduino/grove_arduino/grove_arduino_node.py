import signal
from queue import Empty
from time import monotonic

import rclpy
from rcl_interfaces.msg import ParameterDescriptor
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.clock import Clock, ClockType
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.signals import SignalHandlerOptions
from rclpy.task import Future
from std_srvs.srv import Trigger

from .actuators import Actuators
from .config import Config, DEFAULTS
from .diagnostics import Diagnostics
from .protocol import GROUPS
from .sensors import Sensors
from .serial_worker import Worker


class GroveArduinoNode(Node):
    def __init__(self):
        super().__init__('grove_arduino_node', namespace='grove')
        self.cfg = Config({k: self.declare_parameter(
            k, v, ParameterDescriptor(read_only=True)).value for k, v in DEFAULTS.items()})
        self.worker = Worker(self.cfg, lambda: self.get_clock().now().to_msg(),
                             debug=self.get_logger().debug)
        self.sensors = Sensors(self)
        self.actuators = Actuators(self)
        self.diag = Diagnostics(self)
        self.pending = {}
        self.ticket = 0
        group = ReentrantCallbackGroup()
        for name in ('reconnect', 'reset_outputs', 'refresh_state'):
            self.create_service(Trigger, name, self.make_service(name), callback_group=group)
        clock = Clock(clock_type=ClockType.STEADY_TIME)
        self.create_timer(.01, self.drain, clock=clock)
        self.create_timer(1.0, self.diag.publish, clock=clock)
        self.worker.start()

    def make_service(self, name):
        async def serve(request, response):
            self.ticket += 1
            token = self.ticket
            future = Future(executor=self.executor)
            deadline = monotonic() + (10 if name == 'reconnect' else 5)
            self.pending[token] = future, deadline
            self.worker.service(name, token, deadline)
            response.success, response.message = await future
            return response
        return serve

    def drain(self):
        for _ in range(256):
            try:
                kind, *args = self.worker.events.get_nowait()
            except Empty:
                break
            if kind == 'done':
                pending = self.pending.pop(args[0], None)
                if pending:
                    pending[0].set_result((args[1], args[2]))
            elif kind == 'connected':
                self.actuators.publish('CONNECTED', args[0])
                self.get_logger().info('Connected' if args[0] else 'Disconnected')
            elif kind == 'late':
                self.get_logger().warning(args[0])
            elif kind == 'warning':
                self.diag.errors[args[0]] = args[1]
                self.get_logger().warning(f'{args[0]}: {args[1]}')
            elif kind == 'sample':
                dev, data, stamp = args
                if dev in GROUPS:
                    self.diag.last[dev] = monotonic()
                    self.diag.samples[dev] += 1
                    self.diag.errors.pop(dev, None)
                    self.sensors.publish(dev, data, stamp)
                else:
                    self.actuators.publish(dev, data)
        for token, (future, deadline) in list(self.pending.items()):
            if monotonic() >= deadline:
                del self.pending[token]
                future.set_result((False, 'Service timeout'))

    def destroy_node(self):
        self.worker.stop_event.set()
        self.worker.join()
        return super().destroy_node()


def main(args=None):
    # Launch may forward SIGINT after the terminal already delivered it.
    # Keep the ROS context alive until the serial shutdown handshake is done.
    stopping = False

    def stop(signum, frame):
        nonlocal stopping
        stopping = True

    rclpy.init(args=args, signal_handler_options=SignalHandlerOptions.NO)
    previous = {s: signal.signal(s, stop) for s in (signal.SIGINT, signal.SIGTERM)}
    node = None
    try:
        node = GroveArduinoNode()
        executor = rclpy.get_global_executor()
        executor.add_node(node)
        while rclpy.ok() and not stopping:
            executor.spin_once(timeout_sec=.1)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
        for sig, handler in previous.items():
            signal.signal(sig, handler)

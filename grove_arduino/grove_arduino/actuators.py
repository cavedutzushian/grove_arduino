from functools import partial

from rclpy.qos import QoSProfile, DurabilityPolicy, ReliabilityPolicy
from std_msgs.msg import Bool, UInt16, String


class Actuators:
    types = dict(LED=Bool, BUZZER=UInt16, OLED=String, CONNECTED=Bool)

    def __init__(self, node):
        self.node = node
        qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                         durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.pubs = {}
        for dev, cls in self.types.items():
            self.pubs[dev] = node.create_publisher(cls, 'state/' + dev.lower(), qos)
            if dev != 'CONNECTED':
                node.create_subscription(cls, 'cmd/' + dev.lower(),
                                         partial(self.command, dev), 10)
        self.publish('CONNECTED', False)

    def command(self, dev, msg):
        try:
            if not self.node.worker.submit(dev, msg.data):
                self.node.get_logger().warning(f'Dropped {dev}: disconnected')
        except ValueError as exc:
            self.node.get_logger().warning(f'Rejected {dev}: {exc}')

    def publish(self, dev, value):
        self.pubs[dev].publish(self.types[dev](data=value))

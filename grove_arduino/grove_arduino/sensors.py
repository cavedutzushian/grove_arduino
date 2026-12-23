"""Convert one validated serial group to ROS topic values."""



def convert(dev, data):
    if dev == 'DHT':
        return {'temperature': data[0], 'humidity': data[1] / 100}
    if dev == 'BMP':
        return {'pressure': data[0], 'altitude': data[1]}
    if dev == 'ADC':
        return dict(zip(('light', 'sound', 'rotary'), data))
    if dev == 'BTN':
        return {'button': data}
    if dev == 'ACC':
        return {'acceleration': tuple(v * 9.80665 for v in data)}
    raise ValueError(dev)


class Sensors:
    def __init__(self, node):
        from geometry_msgs.msg import Vector3Stamped
        from sensor_msgs.msg import Temperature, RelativeHumidity, FluidPressure
        from std_msgs.msg import Bool, UInt16, Float32
        self.types = dict(temperature=Temperature, humidity=RelativeHumidity,
                          pressure=FluidPressure, altitude=Float32, light=UInt16,
                          sound=UInt16, rotary=UInt16, button=Bool, acceleration=Vector3Stamped)
        self.pubs = {k: node.create_publisher(t, 'sensor/' + k, 5) for k, t in self.types.items()}
        self.frame = node.cfg.frame

    def publish(self, dev, data, stamp):
        for key, val in convert(dev, data).items():
            msg = self.types[key]()
            if hasattr(msg, 'header'):
                msg.header.stamp = stamp
                msg.header.frame_id = self.frame
            if key == 'acceleration':
                msg.vector.x, msg.vector.y, msg.vector.z = val
            elif key in ('temperature', 'humidity', 'pressure'):
                field = {'temperature': 'temperature', 'humidity': 'relative_humidity',
                         'pressure': 'fluid_pressure'}[key]
                setattr(msg, field, val)
            else:
                msg.data = val
            self.pubs[key].publish(msg)

"""Read-only startup settings."""
import math
import re

from .protocol import GROUPS

KEYS = dict(zip(GROUPS, ('dht', 'bmp', 'adc', 'button', 'acceleration')))
DEFAULTS = {
    'serial.port': 'auto', 'serial.usb_ids': ['10c4:ea60'],
    'serial.baudrate': 115200, 'serial.timeout_ms': 200,
    'serial.retry_count': 1, 'connection.auto_reconnect': True,
    'connection.boot_delay_sec': 3.0,
    'connection.handshake_timeout_ms': 1500,
    'connection.handshake_retry_count': 2,
    'connection.reconnect_interval_sec': 2.0,
    'connection.max_consecutive_failures': 5, 'frame_id': 'grove_link',
    **{f'phase_offset.{name}_ms': ms for name, ms in
       zip(KEYS.values(), (60, 45, 30, 15, 0))},
    **{f'sensor_timeout.{name}_ms': 1000 if dev == 'DHT' else 200
       for dev, name in KEYS.items()},
    **{f'polling.{name}_hz': rate for name, rate in
       zip(KEYS.values(), (0.2, 1.0, 5.0, 10.0, 10.0))}
}


class Config:
    def __init__(self, overrides=None):
        data = {**DEFAULTS, **(overrides or {})}
        for key, val in data.items():
            if key not in DEFAULTS or type(val) is not type(DEFAULTS[key]):
                raise ValueError(key)
            if isinstance(val, float) and not math.isfinite(val):
                raise ValueError(key)
        self.port = data['serial.port']
        self.ids = [v.lower() for v in data['serial.usb_ids']]
        self.baud = data['serial.baudrate']
        self.timeout = data['serial.timeout_ms'] / 1000
        self.sensor_timeouts = {dev: data[f'sensor_timeout.{name}_ms'] / 1000
                                for dev, name in KEYS.items()}
        if any(not 0 < t <= 1 for t in self.sensor_timeouts.values()):
            raise ValueError('Sensor timeouts must be between 1 and 1000 ms')
        self.retries = data['serial.retry_count']
        self.auto = data['connection.auto_reconnect']
        self.boot_delay = data['connection.boot_delay_sec']
        self.handshake_timeout = data['connection.handshake_timeout_ms'] / 1000
        self.handshake_retries = data['connection.handshake_retry_count']
        self.interval = data['connection.reconnect_interval_sec']
        self.limit = data['connection.max_consecutive_failures']
        self.frame = data['frame_id']
        self.rates = {k: data[f'polling.{v}_hz'] for k, v in KEYS.items()}
        self.offsets = {k: data[f'phase_offset.{v}_ms'] / 1000 for k, v in KEYS.items()}
        if any(delay < 0 for delay in self.offsets.values()):
            raise ValueError('Phase offsets must be non-negative')
        if not self.frame.strip() or not self.port.strip() or self.baud <= 0:
            raise ValueError('Invalid serial setting or frame_id')
        if any(not re.fullmatch('[0-9a-f]{4}:[0-9a-f]{4}', v) for v in self.ids):
            raise ValueError('Invalid USB VID:PID')
        if not 0 < self.timeout <= 1 or not 0 <= self.retries <= 5:
            raise ValueError('Invalid timeout or retry count')
        if self.interval <= 0 or self.limit < 1:
            raise ValueError('Invalid connection settings')
        if (self.boot_delay < 0 or self.handshake_timeout <= 0
                or not 0 <= self.handshake_retries <= 5):
            raise ValueError('Invalid handshake settings')
        for k, rate in self.rates.items():
            if not 0 <= rate <= (0.5 if k == 'DHT' else 50):
                raise ValueError(f'Invalid {k} rate: {rate}')

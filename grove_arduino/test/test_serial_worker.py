import time
from types import SimpleNamespace
import pytest

from grove_arduino.config import Config
from grove_arduino.serial_worker import Worker, select_port, Resync
from grove_arduino.protocol import DeviceError
from mock_arduino import Board


class Port:
    def __init__(self):
        self.board = Board()
        self.writes = []
        self.buf = []

    def write(self, raw):
        self.writes.append(raw)
        self.buf.append(self.board.handle(raw))

    def read_until(self, *args):
        if self.buf:
            return self.buf.pop(0)
        time.sleep(.001)
        return b''


def worker():
    w = Worker(Config({'serial.timeout_ms': 10}))
    w.io = Port()
    w.exchange('SYS', 'HELLO')
    return w


def test_stale_retry():
    w = worker()
    w.seq = 65535
    w.io.buf.extend([b'DATA,5,LED,1\n', b'junk\n'])
    assert not w.exchange('GET', 'LED')
    assert w.seq == 1
    w.io.board.fault = 'wrong-id'
    with pytest.raises(TimeoutError):
        w.exchange('GET', 'ACC')
    assert w.io.writes[-2:] == [b'GET,2,ACC\n', b'GET,3,ACC\n']
    assert w.count['timeouts'] == 2
    assert w.failures == 1
    w.io.board.fault = 'sensor'
    with pytest.raises(DeviceError):
        w.exchange('GET', 'DHT')
    assert w.seq == 4 and not w.failures


def test_watchdog():
    w = worker()
    w.exchange('SET', 'LED', True)
    assert not w.exchange('SYS', 'HELLO').endswith('NEW')
    assert w.exchange('GET', 'LED')
    w.io.board.last -= 4
    with pytest.raises(Resync):
        w.exchange('GET', 'ADC')
    assert w.exchange('SYS', 'HELLO').endswith(',NEW')
    assert not w.exchange('GET', 'LED')
    assert w.exchange('SYS', 'DISCONNECT') == 'BYE'


def test_ports():
    match = SimpleNamespace(vid=0x10c4, pid=0xea60, device='abc')
    assert select_port(Config(), [match]) == 'abc'
    with pytest.raises(OSError):
        select_port(Config(), [match, match])
    assert select_port(Config({'serial.port': '/dev/example'}), []) == '/dev/example'


def test_partial_service_failure():
    w = worker()
    w.exchange('SET', 'LED', True)
    w.exchange('SET', 'BUZZER', 440)
    original = w.io.board.handle

    def fail_buzzer(raw):
        if b'BUZZER' in raw:
            return b'ERR,' + raw.split(b',')[1] + b',OUT_OF_RANGE\n'
        return original(raw)

    w.io.board.handle = fail_buzzer
    ok, message = w.sync(reset=True)
    assert not ok and message == 'LED OK, BUZZER OUT_OF_RANGE, OLED OK'
    assert w.io.board.outputs == {'LED': '0', 'BUZZER': '440', 'OLED': ''}

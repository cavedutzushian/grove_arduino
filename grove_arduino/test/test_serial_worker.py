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

    def reset_input_buffer(self):
        self.buf.clear()

    def write(self, raw):
        self.writes.append(raw)
        self.buf.append(self.board.handle(raw))

    def read_until(self, *args):
        if self.buf:
            return self.buf.pop(0)
        time.sleep(.001)
        return b''


def worker():
    w = Worker(Config({'serial.timeout_ms': 10, 'sensor_timeout.acceleration_ms': 10}))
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


def test_handshake_delay_and_oled_guard():
    class SlowPort(Port):
        def write(self, raw):
            if raw.startswith(b'GET'):
                assert time.monotonic() >= self.ready
            super().write(raw)

        def read_until(self, *args):
            if self.writes[-1].startswith(b'SYS'):
                time.sleep(.26)
                self.ready = time.monotonic() + .16
            return super().read_until(*args)

    port = SlowPort()
    log = []
    cfg = Config({'serial.port': 'demo', 'connection.boot_delay_sec': 0.0})
    w = Worker(cfg, factory=lambda *a, **kw: port, debug=log.append)
    w.connect(True)
    assert w.online and w.seq == 4 and not w.count['timeouts']
    assert any('TX:' in s and 'HELLO' in s and '1500 ms' in s for s in log)
    assert any('RX:' in s and 'NEW' in s and 'response time=' in s for s in log)
    assert any('TX:' in s and 'GET' in s and '200 ms' in s for s in log)


def test_reopen_resets_counter_and_logs_bad_handshake():
    port = Port()
    port.board.fault = 'wrong-id'
    log = []
    cfg = Config({'serial.port': 'demo', 'connection.boot_delay_sec': 0.0,
                  'connection.handshake_timeout_ms': 10})
    w = Worker(cfg, factory=lambda *a, **kw: port, debug=log.append)
    w.failures = 5
    with pytest.raises(TimeoutError, match='UNMATCHED_ID'):
        w.connect(True)
    assert w.failures == 1 and w.count['retries'] == 2
    assert port.writes == [f'SYS,{n},HELLO\n'.encode() for n in (1, 2, 3)]
    assert any('Ignoring RX' in s and 'UNMATCHED_ID' in s for s in log)


@pytest.mark.parametrize('raw,reason', [(b'', 'no bytes'), (b'SYS,1', 'incomplete frame'),
                                        (b'SYS,1,HELLO,OTHER,1.0\n', 'INVALID_HANDSHAKE')])
def test_timeout_details(raw, reason):
    w = Worker(Config({'connection.handshake_timeout_ms': 10,
                       'connection.handshake_retry_count': 0}))
    w.io = Port()
    w.io.board.handle = lambda request: raw
    with pytest.raises(TimeoutError, match=reason):
        w.exchange('SYS', 'HELLO')


def test_late_dht_response_is_not_bmp(monkeypatch):
    clock = [0.]
    monkeypatch.setattr('grove_arduino.serial_worker.monotonic', lambda: clock[0])
    logs = []
    w = Worker(Config({'sensor_timeout.dht_ms': 200, 'serial.retry_count': 0}),
               debug=logs.append)
    w.io = Port()
    w.seq = 4
    frames = iter([(.2, b'DATA,5,DH'), (.533, b'T,24.00,78.00\n'),
                   (.54, b'DATA,6,BMP,101325,0\n'), (.56, b'DATA,7,DHT,24,79\n')])

    def read(*args):
        clock[0], raw = next(frames)
        return raw

    w.io.read_until = read
    with pytest.raises(TimeoutError):
        w.exchange('GET', 'DHT')
    clock[0] = .41
    assert w.exchange('GET', 'BMP') == (101325., 0.)
    kind, warning = w.events.get_nowait()
    assert kind == 'late' and 'DHT ID=5' in warning and '533.00 ms' in warning
    assert w.events.get_nowait()[:2] == ('sample', 'BMP')
    assert w.events.empty() and w.count['invalid'] == 0
    assert w.exchange('GET', 'DHT') == (24., 79.)
    assert w.sensor_stats['DHT'].fields() == dict(
        last_latency_ms=20., average_latency_ms=276.5, max_latency_ms=533.,
        timeout_count=1, late_response_count=1)
    assert w.sensor_stats['BMP'].fields()['last_latency_ms'] == 130.
    assert not any('123.00 ms' in s for s in logs)


def test_per_group_timeouts():
    cfg = Config({'serial.timeout_ms': 55, 'sensor_timeout.button_ms': 125})
    assert cfg.sensor_timeouts == dict(DHT=1., BMP=.2, ADC=.2, BTN=.125, ACC=.2)
    assert cfg.timeout == .055 and cfg.handshake_timeout == 1.5

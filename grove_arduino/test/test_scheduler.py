from grove_arduino.scheduler import Scheduler
from grove_arduino.config import Config


def test_latest_and_fair():
    s = Scheduler({'ACC': 10, 'DHT': 0})
    for n in range(5):
        s.submit('BUZZER', n + 100)
    assert s.take(0) == ('SET', 'BUZZER', 104)
    for n in range(2):
        s.submit('LED', True)
        assert s.take(0)[0] == 'SET'
    s.submit('LED', False)
    assert s.take(0) == ('GET', 'ACC', None)
    assert s.take(0)[2] is False
    assert s.take(0) is None
    assert s.take(.45)[1] == 'ACC'
    assert s.skipped['ACC'] == 3
    assert s.take(.45) is None
    s.complete('ACC', .71)
    assert s.take(.71) is None
    assert s.skipped['ACC'] == 6


def test_stagger_after_start_and_reconnect():
    cfg = Config()
    s = Scheduler(cfg.rates, cfg.offsets)
    for start in (0, 10):
        s.reset(start)
        for ms, dev in [(0, 'ACC'), (15, 'BTN'), (30, 'ADC'), (45, 'BMP'),
                        (60, 'DHT'), (100, 'ACC'), (115, 'BTN')]:
            assert s.take(start + ms / 1000 - .0001) is None
            assert s.take(start + ms / 1000 + .0001) == ('GET', dev, None)


def test_disabled_and_zero_offsets():
    cfg = Config({'polling.acceleration_hz': 0.0, 'phase_offset.dht_ms': 0})
    s = Scheduler(cfg.rates, cfg.offsets)
    assert s.take(0)[1] == 'DHT'
    assert 'ACC' not in s.next_due

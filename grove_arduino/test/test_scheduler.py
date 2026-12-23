from grove_arduino.scheduler import Scheduler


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

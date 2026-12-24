import csv
import pytest

from analyze_log import analyze, export_csv, render


def row(t, data, node='grove'):
    return f'\x1b[33m[DEBUG] [{t:.6f}] [{node}.grove_arduino_node]: {data}\x1b[0m'


def test_latency_percentiles_and_exports(tmp_path):
    lines = [row(0, 'Connected')]
    for n, t in enumerate([1., 1.1, 1.22], 1):
        lines.append(row(t, f"TX: b'GET,{n},BTN\\n' attempt=1/2 timeout=200 ms"))
        lines.append(row(t+.01, f"RX: b'DATA,{n},BTN,1\\n' response time={n}.00 ms"))
    report = analyze(lines)
    s = report.groups['BTN'].summary()
    assert s['mean_ms'] == 2
    assert s['p95_ms'] == pytest.approx(2.9)
    assert s['p99_ms'] == pytest.approx(2.98)
    assert s['jitter_ms'] == pytest.approx(10)
    assert s['hz'] == pytest.approx(1000/110)
    assert report.gaps['serial'] == pytest.approx(110)
    path = tmp_path / 'report.csv'
    export_csv(report, path)
    with path.open(encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 5 and rows[3]['ok'] == '3'
    html = render(report, '<script>bad</script>')
    assert '<script>' not in html and '<svg' in html


@pytest.mark.parametrize('prefix', ['RX', 'Late RX'])
def test_late_and_reconnect(prefix):
    report = analyze([
        row(1, 'Connected'),
        row(1.1, "TX: b'GET,65535,DHT\\n' attempt=1/2"),
        row(1.3, 'DHT timeout id=65535 (no bytes received)'),
        row(1.31, "TX: b'GET,1,DHT\\n' attempt=2/2"),
        row(1.63, prefix + ": b'DATA,65535,DHT,24.00,78.00\\n' response time=320.00 ms"),
        row(1.7, "RX: b'DATA,1,DHT,24.00,78.00\\n' response time=390.00 ms"),
        row(2, 'Disconnected'), row(20, 'Connected'),
        row(21, "TX: b'GET,1,DHT\\n' attempt=1/2"),
        row(21.05, "RX: b'DATA,1,DHT,24.00,78.00\\n' response time=50.00 ms")])
    assert report.late_examples[0][2] == pytest.approx(530)
    assert report.groups['DHT'].summary()['hz'] is None
    assert report.groups['DHT'].summary()['mean_ms'] == 220
    info = report.overview()
    for k in ['total_timeouts', 'total_late', 'total_retries', 'disconnects', 'reconnects']:
        assert info[k] == 1
    assert info['total_ok'] == 2 and info['max_tx_gap_ms'] == pytest.approx(210)


def test_system_and_bad_data():
    report = analyze([row(.1, "TX: b'SYS,1,HELLO\\n'"),
                      row(.2, "RX: b'SYS,1,HELLO,GROVE_BEGINNER,1.0,NEW\\n'"),
                      row(.3, "TX: b'GET,2,ADC\\n'"),
                      row(.4, "RX: b'DATA,2,ADC,bad\\n'"),
                      row(.5, "RX: b'ERR,2,SENSOR_READ_FAIL\\n'"),
                      row(.6, "TX: b'SYS,3,DISCONNECT\\n'"),
                      row(.7, "RX: b'SYS,3,BYE\\n'")])
    assert report.overview()['malformed'] == 1
    assert report.overview()['total_errors'] == 1
    assert report.overview()['total_ok'] == 2


def test_input_checks():
    with pytest.raises(ValueError, match='debug'):
        analyze(['no TX'])
    lines = [row(1., "TX: b'GET,1,ACC\\n'", n) for n in ('a','b')]
    with pytest.raises(ValueError, match='node'):
        analyze(lines)
    assert analyze(lines, node='a.grove_arduino_node').overview()['total_tx'] == 1

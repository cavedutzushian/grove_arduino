import pytest
from grove_arduino import protocol as p


@pytest.mark.parametrize('s', ['', 'a,b ', '\\n', 'abc\n,,\\', '\\' * 128,
                              '\n'.join(['x' * 16] * 8)])
def test_round_trip(s):
    frame = p.request(65535, 'SET', 'OLED', s)
    assert len(frame) <= 320
    assert p.parse(frame.replace(b'SET', b'ACK', 1), 65535, 'SET', 'OLED', s) == s


@pytest.mark.parametrize('s', ['a' * 129, '中文', '\n' * 8, '\r', '\x00'])
def test_invalid_screen(s):
    with pytest.raises(ValueError):
        p.oled(s)


@pytest.mark.parametrize('dev,val', [('ADC', '1,2,1024'), ('OLED', '\\t'), ('BTN', '2'),
                                     ('DHT', '20,nan'), ('BUZZER', '99'), ('BMP', '1'),
                                     ('ACC', '1,2,inf'), ('LED', '-1')])
def test_bad_data(dev, val):
    with pytest.raises(ValueError):
        p.payload(dev, val)


def test_matching():
    assert p.parse(b'DATA,1,LED,1\r\n', 1, 'GET', 'LED')
    with pytest.raises(p.DeviceError):
        p.parse(b'ERR,1,NOT_CONNECTED\n', 1, 'GET', 'LED')
    for line in (b'ACK,2,LED,1', b'ACK,1,LED,0', b'DATA,1,LED,1', b'ACK,1,BTN,1'):
        with pytest.raises(ValueError):
            p.parse(line, 1, 'SET', 'LED', True)

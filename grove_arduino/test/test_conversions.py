from grove_arduino.sensors import convert


def test_units():
    assert convert('DHT', (25., 65.))['humidity'] == .65
    assert convert('ACC', (0., 0., -1.))['acceleration'][2] == -9.80665
    assert convert('BMP', (102500., -75.))['altitude'] == -75.
    assert convert('ADC', (1, 2, 3)) == dict(light=1, sound=2, rotary=3)
    assert convert('BTN', False)['button'] is False

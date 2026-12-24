from pathlib import Path
import pytest
import yaml
from grove_arduino.config import Config, DEFAULTS


def test_yaml():
    file = Path(__file__).resolve().parents[1] / 'config/grove_params.yaml'
    data = yaml.safe_load(file.read_text())['/**']['ros__parameters']
    result = {}
    for k, v in data.items():
        if isinstance(v, dict):
            result.update({k + '.' + x: y for x, y in v.items()})
        else:
            result[k] = v
    assert result == DEFAULTS
    assert sum(Config(result).rates.values()) == 26.2


@pytest.mark.parametrize('key,val', [('polling.dht_hz', 1.0), ('serial.timeout_ms', 0),
                                     ('polling.bmp_hz', -1.0), ('serial.usb_ids', ['bad']),
                                     ('phase_offset.adc_ms', -1)])
def test_invalid(key, val):
    with pytest.raises(ValueError):
        Config({key: val})


@pytest.mark.parametrize('key,val', [('boot_delay_sec', -1.0), ('handshake_timeout_ms', 0),
                                     ('handshake_retry_count', -1)])
def test_bad_handshake_settings(key, val):
    with pytest.raises(ValueError):
        Config({'connection.' + key: val})


@pytest.mark.parametrize('ms', [0, -10, 1001, 2.5])
def test_bad_sensor_timeout(ms):
    with pytest.raises(ValueError):
        Config({'sensor_timeout.dht_ms': ms})

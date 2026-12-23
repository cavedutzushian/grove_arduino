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
                                     ('polling.bmp_hz', -1.0), ('serial.usb_ids', ['bad'])])
def test_invalid(key, val):
    with pytest.raises(ValueError):
        Config({key: val})

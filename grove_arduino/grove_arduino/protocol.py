"""Wire format shared by the bridge and test tools."""
import math
import re

OUTPUTS = ('LED', 'BUZZER', 'OLED')
GROUPS = ('DHT', 'BMP', 'ADC', 'BTN', 'ACC')
HELLO = 'GROVE_BEGINNER,1.0'


class DeviceError(Exception):
    """An ERR frame with a matching request ID."""


def oled(text):
    x = y = 0
    for c in text:
        if c == '\n':
            x, y = 0, y + 1
        elif ' ' <= c <= '~':
            if x == 16:
                x, y = 0, y + 1
            x += 1
        else:
            raise ValueError('INVALID_CHARACTER')
        if y >= 8:
            raise ValueError('DISPLAY_OVERFLOW')
    return text.replace('\\', '\\\\').replace('\n', '\\n')


def unescape(value):
    if not re.fullmatch(r'(?:[^\\]|\\[\\n])*', value):
        raise ValueError('INVALID_CHARACTER')
    text = re.sub(r'\\([\\n])', lambda m: '\n' if m[1] == 'n' else '\\', value)
    if oled(text) != value:
        raise ValueError('INVALID_CHARACTER')
    return text


def number(value, high):
    if not re.fullmatch('[0-9]+', value):
        raise ValueError('INVALID_VALUE')
    n = int(value)
    if n > high:
        raise ValueError('OUT_OF_RANGE')
    return n


def payload(device, raw):
    if device == 'OLED':
        return unescape(raw)
    if device in ('LED', 'BTN'):
        return bool(number(raw, 1))
    if device == 'BUZZER':
        n = number(raw, 5000)
        if 0 < n < 100:
            raise ValueError('OUT_OF_RANGE')
        return n
    parts = raw.split(',')
    if device == 'ADC' and len(parts) == 3:
        return tuple(number(v, 1023) for v in parts)
    limits = {'DHT': [(-40, 80), (0, 100)],
              'BMP': [(30000, 110000), (-2000, 15000)],
              'ACC': [(-16, 16)] * 3}.get(device)
    if not limits or len(parts) != len(limits):
        raise ValueError('INVALID_FORMAT')
    if not all(re.fullmatch(r'-?[0-9]+(?:\.[0-9]+)?', p) for p in parts):
        raise ValueError('INVALID_VALUE')
    values = tuple(map(float, parts))
    if any(not math.isfinite(n) or not a <= n <= b
           for n, (a, b) in zip(values, limits)):
        raise ValueError('OUT_OF_RANGE')
    return values


def encode(device, value):
    if device == 'OLED':
        return oled(value)
    wire = str(int(value))
    payload(device, wire)
    return wire


def request(seq, kind, device, value=None):
    if not 1 <= seq <= 65535:
        raise ValueError('INVALID_ID')
    line = f'{kind},{seq},{device}'
    if kind == 'SET':
        line += ',' + encode(device, value)
    return (line + '\n').encode('ascii')


def parse(line, seq, kind, device, value=None):
    fields = line.decode('ascii').removesuffix('\n').removesuffix('\r').split(',', 3)
    if len(fields) < 3 or fields[1] != str(seq):
        raise ValueError('UNMATCHED_ID')
    if fields[0] == 'ERR' and len(fields) == 3:
        raise DeviceError(fields[2])
    if kind == 'SYS':
        if device == 'DISCONNECT' and fields == ['SYS', str(seq), 'BYE']:
            return 'BYE'
        if (device == 'HELLO' and fields[:3] == ['SYS', str(seq), 'HELLO']
                and len(fields) == 4 and fields[3] in (HELLO, HELLO + ',NEW')):
            return fields[3]
        raise ValueError('INVALID_HANDSHAKE')
    expected = 'DATA' if kind == 'GET' else 'ACK'
    if len(fields) != 4 or fields[0] != expected or fields[2] != device:
        raise ValueError('UNMATCHED_REPLY')
    result = payload(device, fields[3])
    if kind == 'SET' and result != value:
        raise ValueError('UNMATCHED_ACK')
    return result

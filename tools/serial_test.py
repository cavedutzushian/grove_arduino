#!/usr/bin/env python3
"""Manual diagnostic client. Never open the same port as a running bridge."""
import argparse
from pathlib import Path
import sys
import time
import serial

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'grove_arduino'))
from grove_arduino import protocol as wire


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', required=True)
    parser.add_argument('--interactive', action='store_true')
    parser.add_argument('--outputs', action='store_true', help='Brief LED, buzzer and OLED test')
    args = parser.parse_args()
    with serial.Serial(args.port, 115200, timeout=1.5, write_timeout=.5) as port:
        time.sleep(3)
        port.reset_input_buffer()
        seq = 0

        def send(kind, dev, val=None):
            nonlocal seq
            seq += 1
            port.timeout = 1.5 if kind == 'SYS' else (1.0 if dev == 'DHT' else .5)
            start = time.monotonic()
            port.write(wire.request(seq, kind, dev, val))
            raw = port.read_until(b'\n', 320)
            if not raw.endswith(b'\n'):
                raise TimeoutError(dev)
            result = wire.parse(raw, seq, kind, dev, val)
            print('[PASS]', dev, repr(result), f'{(time.monotonic()-start)*1000:.2f} ms')

        send('SYS', 'HELLO')
        time.sleep(.2)
        if args.interactive:
            print('After 3 s idle, send SYS,1,HELLO to reconnect.')
            while True:
                try:
                    line = input('> ')
                except (EOFError, KeyboardInterrupt):
                    break
                port.write((line + '\n').encode('ascii'))
                print('<', port.readline().decode('ascii').rstrip())
            return
        failures = 0
        for dev in wire.GROUPS + wire.OUTPUTS:
            try:
                send('GET', dev)
            except (wire.DeviceError, ValueError, TimeoutError) as exc:
                print('[FAIL]', dev, exc)
                failures += 1
        if args.outputs:
            try:
                for dev, val in zip(wire.OUTPUTS, (True, 440, 'Hello\nROS2')):
                    send('SET', dev, val)
                time.sleep(.3)
            finally:
                send('SYS', 'DISCONNECT')
        print(f'{9 - failures}/9 read and handshake checks passed')
        return int(bool(failures))


if __name__ == '__main__':
    sys.exit(main())

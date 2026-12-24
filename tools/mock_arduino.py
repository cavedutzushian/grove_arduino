#!/usr/bin/env python3
"""Grove v1.0 board emulator with an optional Linux pseudo-terminal."""
import argparse
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'grove_arduino'))
from grove_arduino import protocol as wire


class Board:
    def __init__(self):
        self.samples = dict(DHT='25.0,65.0', BMP='101325.0,0.0', ADC='512,326,780',
                            BTN='1', ACC='0.0,0.0,1.0')
        self.fault = ''
        self.reset()

    def reset(self):
        self.online = False
        self.last = 0
        self.outputs = dict(LED='0', BUZZER='0', OLED='')

    def tick(self):
        if self.online and time.monotonic() - self.last >= 3:
            self.reset()

    def handle(self, raw):
        self.tick()
        if self.fault == 'drop':
            return b''
        if self.fault == 'garbage':
            return b'bad-frame\n'
        if self.fault == 'delay':
            time.sleep(.35)
        if self.fault == 'slow-dht' and raw.rstrip().endswith(b',DHT'):
            time.sleep(.533)
        seq = 0
        try:
            if len(raw) > 320:
                raise ValueError('BUFFER_OVERFLOW')
            parts = raw.decode('ascii').rstrip('\r\n').split(',', 3)
            if len(parts) < 3:
                raise ValueError('INVALID_FORMAT')
            kind, token, dev = parts[:3]
            seq = wire.number(token, 65535)
            if not seq:
                raise ValueError('INVALID_FORMAT')
            if self.fault == 'wrong-id':
                seq = seq % 65535 + 1
            if kind == 'SYS' and dev == 'HELLO':
                extra = '' if self.online else ',NEW'
                self.online = True
                reply = f'SYS,{seq},HELLO,{wire.HELLO}{extra}'
            elif kind == 'SYS' and dev == 'DISCONNECT':
                self.reset()
                reply = f'SYS,{seq},BYE'
            elif not self.online:
                raise ValueError('NOT_CONNECTED')
            elif dev not in self.outputs and dev not in self.samples:
                raise ValueError('UNKNOWN_DEVICE')
            elif kind == 'GET' and len(parts) == 3:
                if self.fault == 'sensor' and dev in self.samples:
                    self.last = time.monotonic()
                    raise ValueError('SENSOR_READ_FAIL')
                data = self.outputs.get(dev, self.samples.get(dev))
                reply = f'DATA,{seq},{dev},{data}'
            elif kind == 'SET' and len(parts) == 4 and dev in self.outputs:
                data = wire.encode(dev, wire.payload(dev, parts[3]))
                self.outputs[dev] = data
                reply = f'ACK,{seq},{dev},{data}'
            else:
                raise ValueError('INVALID_FORMAT' if kind in ('GET', 'SET') else 'UNKNOWN_COMMAND')
            self.last = time.monotonic()
        except ValueError as exc:
            reply = f'ERR,{seq},{exc}'
        return (reply + '\n').encode('ascii')


def serve(board, master, stop):
    import select
    buf = b''
    while not stop.is_set():
        board.tick()
        if not select.select([master], [], [], .05)[0]:
            continue
        buf += os.read(master, 1024)
        while b'\n' in buf:
            line, buf = buf.split(b'\n', 1)
            reply = board.handle(line + b'\n')
            if reply:
                os.write(master, reply)


def open_board():
    import threading
    import tty
    master, slave = os.openpty()
    tty.setraw(slave)
    board, stop = Board(), threading.Event()
    thread = threading.Thread(target=serve, args=(board, master, stop), daemon=True)
    thread.start()

    def close():
        stop.set()
        thread.join()
        os.close(master)
        os.close(slave)
    return os.ttyname(slave), board, close


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--fault', choices=['drop', 'garbage', 'wrong-id', 'sensor', 'delay', 'slow-dht'])
    args = parser.parse_args()
    port, board, close = open_board()
    board.fault = args.fault
    print(port, flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        close()

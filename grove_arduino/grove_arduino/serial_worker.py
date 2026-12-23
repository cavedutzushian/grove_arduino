"""Single-owner serial state machine. All deadlines use a monotonic clock."""
from collections import Counter
from queue import Empty, Queue
from threading import Event, Lock, Thread
from time import monotonic, time

import serial
from serial.tools import list_ports

from . import protocol as wire
from .scheduler import Scheduler


def select_port(config, ports=None):
    if config.port != 'auto':
        return config.port
    ports = list_ports.comports() if ports is None else ports
    choices = [p.device for p in ports if p.vid is not None and p.pid is not None
               and f'{p.vid:04x}:{p.pid:04x}' in config.ids]
    if len(choices) != 1:
        raise OSError(f'Expected one USB match, found {choices}. Specify serial.port.')
    return choices[0]


class Resync(Exception):
    pass


class Worker(Thread):
    def __init__(self, config, stamp=time, factory=serial.Serial, boot_delay=2.0):
        super().__init__(daemon=True, name='grove-serial')
        self.cfg, self.stamp, self.factory = config, stamp, factory
        self.boot_delay = boot_delay
        self.schedule = Scheduler(config.rates)
        self.events, self.services = Queue(), Queue()
        self.stop_event = Event()
        self.guard = Lock()
        self.online = False
        self.port = ''
        self.io = None
        self.seq = self.failures = 0
        self.count = Counter()
        self.last_tx = self.latency = 0.0
        self.phase = 'DISCONNECTED'
        self.active = None

    def submit(self, device, value):
        wire.encode(device, value)
        with self.guard:
            if not self.online:
                return False
            self.schedule.submit(device, value)
            return True

    def service(self, name, ticket, deadline):
        with self.guard:
            if self.active is not None or not self.services.empty():
                self.events.put(('done', ticket, False, 'Service busy'))
            elif not self.online and name != 'reconnect':
                self.events.put(('done', ticket, False, 'Disconnected'))
            else:
                self.services.put((name, ticket, deadline))

    def finish(self, ok, message):
        with self.guard:
            if self.active:
                self.events.put(('done', self.active[1], ok, message))
                self.active = None

    def offline(self):
        with self.guard:
            self.online = False
            self.schedule.reset(monotonic())
            self.phase = 'DISCONNECTED'
            self.events.put(('connected', False))
            if not self.services.empty():
                _, token, _ = self.services.get_nowait()
                self.events.put(('done', token, False, 'Disconnected'))

    def exchange(self, kind, dev, value=None):
        for attempt in range(self.cfg.retries + 1):
            if self.stop_event.is_set() and dev != 'DISCONNECT':
                raise InterruptedError('Shutdown')
            if attempt:
                self.count['retries'] += 1
            self.seq = self.seq % 65535 + 1
            self.last_tx = monotonic()
            self.io.write(wire.request(self.seq, kind, dev, value))
            deadline = self.last_tx + self.cfg.timeout
            buf = bytearray()
            while monotonic() < deadline:
                chunk = self.io.read_until(b'\n', 320 - len(buf))
                buf.extend(chunk)
                if not buf.endswith(b'\n'):
                    if len(buf) >= 320:
                        self.io.reset_input_buffer()
                        break
                    continue
                stamp = self.stamp()
                try:
                    result = wire.parse(bytes(buf), self.seq, kind, dev, value)
                except ValueError:
                    buf.clear()
                    self.count['invalid'] += 1
                    continue
                except wire.DeviceError as exc:
                    self.failures = 0
                    self.count['errors'] += 1
                    if str(exc) == 'NOT_CONNECTED':
                        raise Resync('Board restarted') from exc
                    raise
                self.failures = 0
                self.count['success'] += 1
                self.latency = (monotonic() - self.last_tx) * 1000
                if dev in wire.OUTPUTS + wire.GROUPS:
                    self.events.put(('sample', dev, result, stamp))
                return result
            self.count['timeouts'] += 1
        self.failures += 1
        if self.failures >= self.cfg.limit:
            raise OSError('Consecutive timeout limit')
        raise TimeoutError(dev + ' timeout')

    def sync(self, reset=False):
        details = []
        ok = True
        for dev, value in zip(wire.OUTPUTS, (False, 0, '')):
            if self.active and monotonic() >= self.active[2]:
                return False, 'Service timeout: ' + ', '.join(details)
            try:
                self.exchange('SET' if reset else 'GET', dev, value if reset else None)
                details.append(dev + ' OK')
            except (TimeoutError, wire.DeviceError) as exc:
                details.append(f'{dev} {exc}')
                ok = False
        return ok, ', '.join(details)

    def connect(self, new_port):
        if new_port:
            self.phase = 'CONNECTING'
            self.port = select_port(self.cfg)
            self.io = self.factory(self.port, self.cfg.baud, timeout=min(.02, self.cfg.timeout),
                                   write_timeout=self.cfg.timeout)
            if self.stop_event.wait(self.boot_delay):
                raise InterruptedError('Shutdown')
            self.io.reset_input_buffer()
        self.phase = 'HANDSHAKING'
        self.exchange('SYS', 'HELLO')
        self.phase = 'SYNCING'
        ok, message = self.sync()
        if not ok:
            raise OSError(message)
        with self.guard:
            self.schedule.reset(monotonic())
            self.online = True
            self.phase = 'CONNECTED'
            self.events.put(('connected', True))
        self.count['connections'] += 1
        self.finish(True, 'Connected: ' + message)

    def close_port(self):
        if self.io:
            try:
                self.io.close()
            except OSError:
                pass
            self.io = None

    def run(self):
        next_open = 0
        while not self.stop_event.is_set():
            try:
                with self.guard:
                    if not self.active:
                        try:
                            self.active = self.services.get_nowait()
                        except Empty:
                            pass
                if self.active:
                    name, _, deadline = self.active
                    if monotonic() >= deadline:
                        self.finish(False, 'Service timeout')
                        continue
                    if name == 'reconnect':
                        self.offline()
                        self.close_port()
                        next_open = 0
                    else:
                        self.finish(*self.sync(name == 'reset_outputs'))
                        continue
                if not self.online:
                    if monotonic() < next_open:
                        self.stop_event.wait(.02)
                        continue
                    self.connect(self.io is None)
                    continue
                now = monotonic()
                job = self.schedule.take(now)
                if job is None and now - self.last_tx >= 1:
                    job = ('SYS', 'HELLO', None)
                if job is None:
                    self.stop_event.wait(.004)
                    continue
                try:
                    result = self.exchange(*job)
                    if job[1] == 'HELLO' and result.endswith(',NEW'):
                        raise Resync('New session')
                except (wire.DeviceError, TimeoutError) as exc:
                    self.events.put(('warning', job[1], str(exc)))
                finally:
                    if job[0] == 'GET':
                        self.schedule.complete(job[1], monotonic())
            except Resync as exc:
                self.finish(False, str(exc))
                self.offline()
                next_open = 0
            except (OSError, wire.DeviceError, ValueError) as exc:
                self.finish(False, str(exc))
                if self.stop_event.is_set():
                    break
                self.events.put(('warning', 'Serial', str(exc)))
                self.offline()
                self.close_port()
                next_open = monotonic() + self.cfg.interval if self.cfg.auto else float('inf')
        if self.io:
            try:
                self.exchange('SYS', 'DISCONNECT')
            except (OSError, wire.DeviceError, Resync):
                pass
        self.close_port()
        self.offline()

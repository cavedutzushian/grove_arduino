"""Single-owner serial state machine. All deadlines use a monotonic clock."""
from collections import Counter, OrderedDict
from dataclasses import dataclass, replace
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


@dataclass(frozen=True)
class SensorStats:
    """Immutable snapshot shared between serial and diagnostics threads."""
    samples: int = 0
    total: float = 0.0
    last: float = 0.0
    peak: float = 0.0
    timeouts: int = 0
    late: int = 0

    def received(self, ms, late=False):
        return SensorStats(self.samples + 1, self.total + ms, ms, max(self.peak, ms),
                           self.timeouts, self.late + int(late))

    def fields(self):
        return dict(last_latency_ms=round(self.last, 2) if self.samples else 'n/a',
                    average_latency_ms=round(self.total / self.samples, 2) if self.samples else 'n/a',
                    max_latency_ms=round(self.peak, 2) if self.samples else 'n/a',
                    timeout_count=self.timeouts, late_response_count=self.late)


class Worker(Thread):
    def __init__(self, config, stamp=time, factory=serial.Serial, debug=None):
        super().__init__(daemon=True, name='grove-serial')
        self.cfg, self.stamp, self.factory = config, stamp, factory
        self.debug = debug or (lambda message: None)
        self.schedule = Scheduler(config.rates, config.offsets)
        self.events, self.services = Queue(), Queue()
        self.stop_event = Event()
        self.guard = Lock()
        self.online = False
        self.port = ''
        self.io = None
        self.seq = self.failures = 0
        self.count = Counter()
        self.sensor_stats = {dev: SensorStats() for dev in wire.GROUPS}
        self.expired = OrderedDict()
        self.partial = bytearray()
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
        self.expired.clear()
        self.partial.clear()
        with self.guard:
            self.online = False
            self.schedule.reset(monotonic())
            self.phase = 'DISCONNECTED'
            self.events.put(('connected', False))
            if not self.services.empty():
                _, token, _ = self.services.get_nowait()
                self.events.put(('done', token, False, 'Disconnected'))

    def consume_late(self, raw, expected, now):
        parts = raw.split(b',', 2)
        if len(parts) < 3 or not parts[1].isdigit():
            return False
        seq = int(parts[1])
        if seq not in self.expired:
            return False
        kind, dev, value, start = self.expired[seq]
        try:
            wire.parse(raw, seq, kind, dev, value)
        except wire.DeviceError:
            pass  # A delayed ERR still belongs to the original request.
        except ValueError:
            return False
        del self.expired[seq]
        ms = (now - start) * 1000
        if dev in self.sensor_stats:
            self.sensor_stats[dev] = self.sensor_stats[dev].received(ms, late=True)
        self.count['late'] += 1
        self.debug(f'Late RX: {raw!r} original latency={ms:.2f} ms')
        self.events.put(('late', f'Late response: expected {expected} ID={self.seq}, '
                         f'received {dev} ID={seq}, actual latency={ms:.2f} ms; discarded'))
        return True

    def exchange(self, kind, dev, value=None):
        hello = kind == 'SYS' and dev == 'HELLO'
        timeout = self.cfg.handshake_timeout if hello else self.cfg.timeout
        sensor = kind == 'GET' and dev in self.sensor_stats
        if sensor:
            timeout = self.cfg.sensor_timeouts[dev]
        retries = self.cfg.handshake_retries if hello else self.cfg.retries
        reasons = []
        for attempt in range(retries + 1):
            reason = 'no bytes received'
            if self.stop_event.is_set() and dev != 'DISCONNECT':
                raise InterruptedError('Shutdown')
            if attempt:
                self.count['retries'] += 1
            self.seq = self.seq % 65535 + 1
            self.expired.pop(self.seq, None)
            tx = wire.request(self.seq, kind, dev, value)
            self.debug(f'TX: {tx!r} attempt={attempt+1}/{retries+1} timeout={timeout*1000:g} ms')
            self.last_tx = monotonic()
            self.io.write(tx)
            deadline = self.last_tx + timeout
            # A timed-out line may finish during the next transaction.
            buf, self.partial = self.partial, bytearray()
            while monotonic() < deadline:
                # Finish a bounded in-flight read before asking the board to
                # disconnect. A slow DHT transaction can outlast both BYE waits.
                if self.stop_event.is_set() and hello:
                    raise InterruptedError('Shutdown')
                chunk = self.io.read_until(b'\n', 320 - len(buf))
                buf.extend(chunk)
                if not buf.endswith(b'\n'):
                    if len(buf) >= 320:
                        reason = 'oversized frame'
                        self.debug(f'RX overflow: {bytes(buf)!r}')
                        self.io.reset_input_buffer()
                        buf.clear()
                        break
                    continue
                received = monotonic()
                stamp = self.stamp()
                elapsed = (received - self.last_tx) * 1000
                raw = bytes(buf)
                if self.expired and self.consume_late(raw, dev, received):
                    reason = 'only late replies'
                    buf.clear()
                    continue
                try:
                    result = wire.parse(raw, self.seq, kind, dev, value)
                except ValueError as exc:
                    reason = f'invalid response: {exc}'
                    self.debug(f'Ignoring RX for {dev} id={self.seq}: {exc} raw={raw!r}')
                    buf.clear()
                    self.count['invalid'] += 1
                    continue
                except wire.DeviceError as exc:
                    self.debug(f'RX: {raw!r} response time={elapsed:.2f} ms')
                    if sensor:
                        self.sensor_stats[dev] = self.sensor_stats[dev].received(elapsed)
                    self.failures = 0
                    self.count['errors'] += 1
                    if str(exc) == 'NOT_CONNECTED':
                        raise Resync('Board restarted') from exc
                    raise
                self.debug(f'RX: {raw!r} response time={elapsed:.2f} ms')
                if sensor:
                    self.sensor_stats[dev] = self.sensor_stats[dev].received(elapsed)
                self.failures = 0
                self.count['success'] += 1
                self.latency = elapsed
                if dev in wire.OUTPUTS + wire.GROUPS:
                    self.events.put(('sample', dev, result, stamp))
                return result
            if buf:
                reason = 'incomplete frame'
                self.debug(f'RX partial: {bytes(buf)!r}')
                self.partial = buf
            self.debug(f'{dev} timeout id={self.seq} ({reason})')
            reasons.append(reason)
            self.count['timeouts'] += 1
            if sensor:
                stats = self.sensor_stats[dev]
                self.sensor_stats[dev] = replace(stats, timeouts=stats.timeouts + 1)
            self.expired[self.seq] = (kind, dev, value, self.last_tx)
            if len(self.expired) > 128:
                self.expired.popitem(last=False)
        self.failures += 1
        if self.failures >= self.cfg.limit:
            raise OSError('Consecutive timeout limit')
        raise TimeoutError(f'{dev} timeout ({", ".join(dict.fromkeys(reasons))})')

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
            self.debug(f'Opening {self.port} at {self.cfg.baud} baud')
            self.io = self.factory(self.port, self.cfg.baud, timeout=min(.02, self.cfg.timeout),
                                   write_timeout=self.cfg.timeout)
            self.failures = 0
            self.debug(f'Waiting for Arduino boot: {self.cfg.boot_delay}s')
            if self.stop_event.wait(self.cfg.boot_delay):
                raise InterruptedError('Shutdown')
            self.io.reset_input_buffer()
        self.phase = 'HANDSHAKING'
        reply = self.exchange('SYS', 'HELLO')
        self.debug(f'Handshake successful: {reply}')
        # On NEW the board renders ONLINE immediately after sending HELLO.
        if reply.endswith(',NEW') and self.stop_event.wait(.2):
            raise InterruptedError('Shutdown')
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

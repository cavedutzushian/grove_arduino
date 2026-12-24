"""One owner schedules reads. Other threads may submit latest desired outputs."""
from collections import Counter, OrderedDict
from threading import Lock


class Scheduler:
    def __init__(self, rates, offsets=None):
        self.period = {d: 1.0 / hz for d, hz in rates.items() if hz}
        self.offsets = dict(offsets or {})
        self.skipped = Counter()
        self.lock = Lock()
        self.commands = OrderedDict()
        self.reset(0)

    def reset(self, now):
        with self.lock:
            self.commands.clear()
        # Anchor each group to the same session start; never add the offset again.
        self.next_due = {d: now + self.offsets.get(d, 0.0) for d in self.period}
        self.burst = 0

    def submit(self, device, value):
        with self.lock:
            self.commands[device] = value

    def depth(self):
        with self.lock:
            return len(self.commands)

    def complete(self, key, now):
        # Discard timer ticks that elapsed while this same read was in flight.
        if key in self.next_due and now >= self.next_due[key]:
            period = self.period[key]
            missed = int((now - self.next_due[key]) / period) + 1
            self.skipped[key] += missed
            self.next_due[key] += missed * period

    def take(self, now):
        key = min(self.next_due, key=self.next_due.get, default=None)
        ready = key is not None and now >= self.next_due[key]
        with self.lock:
            if self.commands and (not ready or self.burst < 3):
                self.burst += 1
                return ('SET', *self.commands.popitem(last=False))
        if ready:
            self.burst = 0
            period = self.period[key]
            missed = int((now - self.next_due[key]) / period)
            self.skipped[key] += missed
            self.next_due[key] += (missed + 1) * period
            return ('GET', key, None)
        return None

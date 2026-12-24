from collections import Counter
from time import monotonic

from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue


class Diagnostics:
    def __init__(self, node):
        self.node = node
        self.pub = node.create_publisher(DiagnosticArray, '/diagnostics', 10)
        self.start = monotonic()
        self.started = self.start
        self.last = {}
        self.errors = {}
        self.samples = Counter()

    def publish(self):
        w = self.node.worker
        now = monotonic()
        report = DiagnosticArray()
        report.header.stamp = self.node.get_clock().now().to_msg()

        def add(key, level, message, fields):
            status = DiagnosticStatus()
            status.name = self.node.get_fully_qualified_name() + '/' + key
            status.hardware_id = w.port or 'unknown'
            status.level, status.message = bytes([level]), message
            status.values = [KeyValue(key=k, value=str(v)) for k, v in fields.items()]
            report.status.append(status)

        counts = w.count.copy()
        stats = {k: counts[k] for k in ('success', 'timeouts', 'retries', 'invalid', 'errors', 'late')}
        stats.update(baud=w.cfg.baud, protocol='GROVE_BEGINNER,1.0', port=w.port,
                     latency_ms=round(w.latency, 2), queue=w.schedule.depth() + w.services.qsize(),
                     reconnects=max(0, counts['connections'] - 1))
        add('serial', 2 if not w.online else int(bool(w.failures)), w.phase, stats)
        for dev, rate in w.cfg.rates.items():
            age = now - self.last.get(dev, self.started)
            level, msg = 0, 'OK' if rate else 'Disabled'
            if rate and dev in self.errors:
                level, msg = 1, self.errors[dev]
            if rate and age > max(2, 3 / rate):
                level, msg = 3, 'Stale'
            add(dev, level, msg, dict(**w.sensor_stats[dev].fields(),
                                      phase_offset_ms=round(w.cfg.offsets[dev] * 1000),
                                      timeout_ms=round(w.cfg.sensor_timeouts[dev] * 1000),
                                      target_hz=rate, skipped=w.schedule.skipped[dev],
                                      age_sec=round(age, 2) if dev in self.last else 'never',
                                      actual_hz=round(self.samples[dev] / (now - self.start), 2)))
        self.start = now
        self.samples.clear()
        self.pub.publish(report)

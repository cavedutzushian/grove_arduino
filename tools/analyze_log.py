#!/usr/bin/env python3
"""Analyze one Grove ROS 2 debug stream, without importing ROS or serial."""
import argparse
import ast
from collections import Counter, OrderedDict
import csv
from dataclasses import dataclass, field
from html import escape
import math
from pathlib import Path
import re
import statistics as stats

RATES = dict(DHT=.2, BMP=1., ADC=5., BTN=10., ACC=10.)
LABELS = dict(DHT='溫濕度', BMP='氣壓與高度', ADC='光線、聲音與旋鈕', BTN='按鈕', ACC='加速度')
ANSI = re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]')
ROW = re.compile(r'\[(\d+\.\d+)\]\s+\[([^\]]+)\]:\s*(.*)')
FRAME = re.compile(r"""(?:^| )(?P<side>TX|RX): (?P<data>b(?:'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*"))""")
TIMEOUT = re.compile(r'^\w+ timeout id=(\d+)\b')
LATENCY = re.compile(r'(?:response time|original latency)=([\d.]+) ms')


def percentile(values, fraction):
    if not values:
        return None
    ordered = sorted(values)
    index = (len(values) - 1) * fraction
    lo = int(index)
    return ordered[lo] + (ordered[math.ceil(index)] - ordered[lo]) * (index - lo)


def fmt(value, digits=2):
    if value is None:
        return '—'
    return f'{value:.{digits}f}' if isinstance(value, float) else str(value)


@dataclass
class Series:
    counts: Counter = field(default_factory=Counter)
    latency: list = field(default_factory=list)
    intervals: list = field(default_factory=list)
    previous: float = None

    def accept(self, timestamp, latency):
        if self.previous is not None and timestamp > self.previous:
            self.intervals.append((timestamp - self.previous) * 1000)
        self.previous = timestamp
        self.latency.append(latency)

    def summary(self):
        ms, gaps = self.latency, self.intervals
        return dict(tx=self.counts['tx'], ok=len(ms), retries=self.counts['retries'],
                    timeouts=self.counts['timeouts'], late=self.counts['late'],
                    errors=self.counts['errors'],
                    min_ms=min(ms, default=None), mean_ms=stats.fmean(ms) if ms else None,
                    median_ms=percentile(ms, .5), p95_ms=percentile(ms, .95),
                    p99_ms=percentile(ms, .99), max_ms=max(ms, default=None),
                    hz=1000/stats.fmean(gaps) if gaps else None,
                    interval_min_ms=min(gaps, default=None),
                    interval_mean_ms=stats.fmean(gaps) if gaps else None,
                    interval_max_ms=max(gaps, default=None),
                    jitter_ms=stats.pstdev(gaps) if len(gaps) >= 2 else None)


def matches(kind, dev, value, parts):
    if parts[0] == 'ERR':
        return len(parts) == 3
    if kind == 'SYS':
        if dev == 'DISCONNECT':
            return parts[2:] == ['BYE']
        return (dev == 'HELLO' and parts[2:] in
                (['HELLO', 'GROVE_BEGINNER,1.0'], ['HELLO', 'GROVE_BEGINNER,1.0,NEW']))
    if len(parts) != 4 or parts[2] != dev:
        return False
    if kind == 'SET':
        return parts[0] == 'ACK' and parts[3] == value
    if parts[0] != 'DATA':
        return False
    raw = parts[3]
    if dev == 'OLED':
        return True
    if dev in ('LED', 'BTN'):
        return raw in ('0', '1')
    if dev == 'BUZZER':
        return raw.isdigit() and (int(raw) == 0 or 100 <= int(raw) <= 5000)
    fields = raw.split(',')
    if dev == 'ADC':
        return len(fields) == 3 and all(x.isdigit() and int(x) <= 1023 for x in fields)
    limits = {'DHT': [(-40, 80), (0, 100)], 'BMP': [(30000, 110000), (-2000, 15000)],
              'ACC': [(-16, 16)] * 3}.get(dev, [])
    return (len(fields) == len(limits) and all(
        re.fullmatch(r'-?[0-9]+(?:\.[0-9]+)?', v) and lo <= float(v) <= hi
        for v, (lo, hi) in zip(fields, limits)))


class Report:
    def __init__(self, rates=None, node=None):
        self.rates = rates or RATES
        self.node = node
        self.all = Series()
        self.groups = {k: Series() for k in self.rates}
        self.pending = OrderedDict()
        self.expired = set()
        self.counts = Counter()
        self.gaps = {'tx': 0., 'rx': 0., 'serial': 0.}
        self.prev = {}
        self.longest = {}
        self.first = self.last = None
        self.sessions = 0
        self.online = False
        self.late_examples = []

    def boundary(self):
        self.prev.clear()
        self.pending.clear()
        self.expired.clear()
        self.all.previous = None
        for series in self.groups.values():
            series.previous = None

    def gap(self, name, ts, line):
        if name in self.prev:
            start, lineno = self.prev[name]
            ms = (ts - start) * 1000
            if ms > self.gaps[name]:
                self.gaps[name] = ms
                self.longest[name] = (lineno, line)
        self.prev[name] = (ts, line)

    def count(self, dev, key):
        self.all.counts[key] += 1
        if dev in self.groups:
            self.groups[dev].counts[key] += 1

    def feed(self, line, lineno):
        row = ROW.search(ANSI.sub('', line))
        if not row:
            return
        ts, node, msg = float(row[1]), row[2], row[3].strip()
        if not node.endswith('grove_arduino_node') or (self.node and node != self.node):
            return
        if self.first is None:
            self.first = ts
        if self.last is not None and ts < self.last - .1:
            self.boundary()
            self.counts['clock_reset'] += 1
        self.last = ts
        if msg.startswith('Opening '):
            self.boundary()
            self.online = False
        elif msg == 'Connected':
            self.online = True
            self.sessions += 1
        elif msg == 'Disconnected':
            self.counts['disconnects' if self.online else 'connect_failures'] += 1
            self.online = False
            self.boundary()
        timeout = TIMEOUT.match(msg)
        if timeout:
            seq = int(timeout[1])
            self.expired.add(seq)
            self.count(self.pending.get(seq, (None, None, None))[2], 'timeouts')
            return
        match = FRAME.search(msg)
        if not match:
            if msg.startswith('Ignoring RX'):
                self.counts['ignored'] += 1
            return
        try:
            raw = ast.literal_eval(match['data']).decode('ascii').rstrip('\r\n')
            parts = raw.split(',', 3)
            op, token, dev = parts[:3]
            seq = int(token)
        except (ValueError, SyntaxError, UnicodeError):
            self.counts['malformed'] += 1
            return
        if match['side'] == 'TX':
            if op == 'SYS' and dev == 'DISCONNECT':
                self.boundary()
            self.count(dev, 'tx')
            if re.search(r'attempt=(?!1/)\d+/', msg):
                self.count(dev, 'retries')
            self.pending.pop(seq, None)
            self.expired.discard(seq)
            self.pending[seq] = (ts, op, dev, parts[3] if len(parts) == 4 else None)
            if len(self.pending) > 129:
                self.expired.discard(self.pending.popitem(last=False)[0])
            if dev in self.groups:
                self.gap('tx', ts, lineno)
                self.gap('serial', ts, lineno)
            return
        self.counts['rx'] += 1
        if seq not in self.pending:
            self.counts['unmatched'] += 1
            return
        start, kind, target, value = self.pending[seq]
        if not matches(kind, target, value, parts):
            self.counts['malformed'] += 1
            return
        del self.pending[seq]
        if target in self.groups:
            self.gap('rx', ts, lineno)
            self.gap('serial', ts, lineno)
        if seq in self.expired or msg.startswith('Late RX:'):
            self.expired.discard(seq)
            self.count(target, 'late')
            if len(self.late_examples) < 10:
                self.late_examples.append((seq, target, (ts - start)*1000))
            return
        if op == 'ERR':
            self.count(target, 'errors')
            return
        latency = LATENCY.search(msg)
        ms = float(latency[1]) if latency else (ts - start) * 1000
        self.all.accept(ts, ms)
        if target in self.groups:
            self.groups[target].accept(ts, ms)

    def rows(self):
        for dev, series in self.groups.items():
            yield dict(group=dev, target_hz=self.rates[dev], **series.summary())

    def overview(self):
        c = self.all.counts
        ok, tx = len(self.all.latency), c['tx']
        return dict(total_tx=tx, total_rx=self.counts['rx'], total_ok=ok,
                    success_pct=100*ok/tx if tx else None,
                    total_timeouts=c['timeouts'], total_retries=c['retries'],
                    total_late=c['late'], total_errors=c['errors'],
                    disconnects=self.counts['disconnects'], reconnects=max(0, self.sessions-1),
                    connect_failures=self.counts['connect_failures'],
                    unmatched=self.counts['unmatched'], malformed=self.counts['malformed'],
                    clock_resets=self.counts['clock_reset'],
                    **{f'max_{k}_gap_ms': v if k in self.longest else None
                       for k, v in self.gaps.items()})


def analyze(lines, rates=None, node=None):
    report = Report(rates, node)
    nodes = set()
    for n, line in enumerate(lines, 1):
        if 'grove_arduino_node' not in line:
            continue
        match = ROW.search(ANSI.sub('', line))
        if match and match[2].endswith('grove_arduino_node'):
            nodes.add(match[2])
        report.feed(line, n)
    if len(nodes) > 1 and not node:
        raise ValueError('偵測到多個節點，請指定 --node ' + ' / '.join(sorted(nodes)))
    if not report.all.counts['tx']:
        raise ValueError('沒有可分析的 TX，請確認節點名稱及 log_level:=debug。')
    return report


def console(report):
    info = report.overview()
    print('Grove Serial  |  ' + str(report.node or 'all'))
    print('TX / RX / OK: {total_tx} / {total_rx} / {total_ok}    success: {success_pct:.2f}%'.format(**info))
    print('Timeout {total_timeouts}  Retry {total_retries}  Late {total_late}  ERR {total_errors}'
          '  Disconnect {disconnects}  Reconnect {reconnects}  Failed open/sync {connect_failures}'.format(**info))
    print('Group   OK/TX   target      Hz      min     mean      P95      P99      max   jitter  max gap  TO/retry/late')
    for row in report.rows():
        cols = ('target_hz', 'hz', 'min_ms', 'mean_ms', 'p95_ms', 'p99_ms',
                'max_ms', 'jitter_ms', 'interval_max_ms')
        data = ''.join(fmt(row[k], 4 if k == 'hz' else 2).rjust(9) for k in cols)
        print(f"{row['group']:<5}{row['ok']:>4}/{row['tx']:<4}{data}   "
              f"{row['timeouts']}/{row['retries']}/{row['late']}")
    print('Time in ms. Jitter = population SD of valid RX intervals.')
    for k, (a, b) in report.longest.items():
        print(f'Max polling {k} gap: {report.gaps[k]:.2f} ms (lines {a}-{b})')
    for seq, device, ms in report.late_examples:
        print(f'Late {device} ID={seq}  {ms:.2f} ms')


def export_csv(report, path):
    rows = [{**row, **report.overview()} for row in report.rows()]
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: round(v, 6) if isinstance(v, float) else v
                             for k, v in row.items()})


STYLE = """
*{box-sizing:border-box}body{margin:0;color:#173345;background:#f3f6f7;font:15px/1.55 system-ui,sans-serif;
font-variant-numeric:tabular-nums}main{max-width:1140px;margin:auto;padding:32px 20px}
header{background:#113449;padding:26px 30px;color:white;border-radius:16px 16px 0 0}
header small{color:#8ae2cc;letter-spacing:2px;font-weight:700}h1{margin:6px 0;font-size:30px}
header p{margin:4px 0;color:#c2d9df;overflow-wrap:anywhere}
section,.metrics{background:white;border:1px solid #dbe5e7;padding:20px 24px;border-radius:14px;margin:18px 0}
.metrics{margin:0;border-radius:0 0 16px 16px;display:grid;grid-template-columns:repeat(4,1fr);gap:10px}
.metrics b{font-size:25px;display:block;color:#087b71}.metrics .bad{color:#ad4a23}
h2{margin:0 0 6px;font-size:19px}p,small,th{color:#526c7b}p{margin:6px 0 12px}
.scroll{overflow:auto}table{width:100%;border-collapse:collapse;text-align:right;white-space:nowrap}
td,th{padding:10px 9px;border-bottom:1px solid #e2ebed}th{font-size:13px;background:#f5f8f9}
th:first-child,td:first-child{text-align:left}td:first-child{font-weight:650}
tr:last-child td{border-bottom:none}td.warn{color:#b34312;font-weight:bold}
.track{width:100%;height:9px;background:#edf3f4;position:relative;border-radius:6px;min-width:130px}
.track i{display:block;background:#158c81;height:100%;border-radius:6px}
.track b{height:17px;width:3px;position:absolute;top:-4px;background:#c97627}
svg{display:block;width:100%;height:46px;min-width:185px}summary{cursor:pointer;font-weight:650}
@media(max-width:650px){main{padding:12px}.metrics{grid-template-columns:repeat(2,1fr)}section{padding:14px}h1{font-size:24px}}
@media print{main{padding:0}section{break-inside:avoid}body{font-size:12px}td,th{padding:6px}*{print-color-adjust:exact}}
"""


def spark(gaps, target):
    if not gaps or target <= 0:
        return '—'
    # Retain the largest deviation in each bucket for long captures.
    step = max(1, math.ceil(len(gaps) / 240))
    values = [max(gaps[i:i+step], key=lambda x: abs(x-target)) - target
              for i in range(0, len(gaps), step)]
    peak = max(1, max(map(abs, values)))
    points = ' '.join(f'{i*240/max(1,len(values)-1):.2f},{23-v*21/peak:.2f}'
                      for i, v in enumerate(values))
    return (f'<svg viewBox="0 0 240 46" preserveAspectRatio="none"><title>±{peak:.2f} ms</title>'
            '<path d="M0 23H240" stroke="#9bb4c2" stroke-dasharray="4 3"/>'
            f'<polyline points="{points}" fill="none" stroke="#087b71" stroke-width="1.5"/></svg>')


def table(head, body):
    return ('<div class="scroll"><table><thead><tr>' +
            ''.join(f'<th>{s}</th>' for s in head) + '</tr></thead><tbody>' +
            ''.join('<tr>' + ''.join(f'<td>{x}</td>' for x in row) + '</tr>' for row in body)
            + '</tbody></table></div>')


def render(report, filename):
    info = report.overview()
    rows = list(report.rows())
    top = max([1] + [r['max_ms'] or 0 for r in rows])
    bars, intervals, faults = [], [], []
    for r in rows:
        dev = r['group']
        label = dev + ' · ' + LABELS[dev]
        bar = '—'
        if r['ok']:
            bar = (f'<div class="track"><i style="width:{100*r["mean_ms"]/top:.2f}%"></i>'
                   f'<b style="left:{100*r["p95_ms"]/top:.2f}%"></b></div>')
        bars.append([label, f'{r["ok"]} / {r["tx"]}', bar] +
                    [fmt(r[k]) for k in ('min_ms', 'mean_ms', 'median_ms', 'p95_ms', 'p99_ms', 'max_ms')])
        target = r['target_hz']
        intervals.append([label, fmt(target), fmt(r['hz'], 4),
                          spark(report.groups[dev].intervals, 1000/target if target else 0)] +
                         [fmt(r[k]) for k in ('interval_min_ms', 'interval_mean_ms', 'interval_max_ms', 'jitter_ms')])
        faults.append([label] + [r[k] for k in ('timeouts', 'retries', 'late', 'errors')])
    cards = [('成功率', fmt(info['success_pct'])+'%', info['success_pct'] < 100),
             ('成功 / 傳送', f"{info['total_ok']} / {info['total_tx']}", False),
             ('逾時 / 重試', f"{info['total_timeouts']} / {info['total_retries']}", info['total_timeouts']),
             ('輪詢最大收發空窗', fmt(info['max_serial_gap_ms'])+' ms', report.gaps['serial'] > 500)]
    metrics = ''.join(f'<div>{name}<b class="{"bad" if alert else ""}">{value}</b></div>'
                      for name, value, alert in cards)
    gap_rows = [[label, fmt(info[f'max_{key}_gap_ms']), ' – '.join(map(str,report.longest.get(key, ()))) or '—']
                for key,label in [('serial','相鄰感測器收發'),('tx','相鄰感測器 TX'),('rx','相鄰感測器 RX')]]
    examples = ''
    if report.late_examples:
        examples = '<h2>晚到封包 · 前 10 筆</h2>' + table(
            ['ID','組別','從原始 TX 到 RX（ms）'], [(n,k,fmt(ms)) for n,k,ms in report.late_examples])
    return f"""<!doctype html><html lang="zh-Hant"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Grove 通訊分析 · {escape(filename)}</title><style>{STYLE}</style><main>
<header><small>GROVE  /  ROS 2  ·  SERIAL</small><h1>感測器通訊分析</h1>
<p>{escape(filename)}　·　節點日誌跨度 {report.last-report.first:.2f} 秒　·　RX {info['total_rx']} 筆</p></header>
<div class="metrics">{metrics}</div>
<section><h2>回覆時間　<small>ms</small></h2>
<p>綠條為平均，橘線為 P95。五組共用 0 至 {top:.2f} ms 刻度。</p>
{table(['感測器','成功 / TX','平均與 P95','最小','平均','中位數','P95','P99','最大'],bars)}</section>
<section><h2>更新頻率與抖動</h2><p>虛線表示目標週期。波形按各組最大偏差縮放，向上代表間隔變長。抖動為間隔的母體標準差。</p>
{table(['感測器','目標 Hz','實測 Hz','間隔偏差','最短 ms','平均 ms','最長 ms','抖動 ms'],intervals)}</section>
<section><h2>連線與異常</h2><p>斷線 {info['disconnects']} 次　·　重新連線 {info['reconnects']} 次　·　連線失敗 {info['connect_failures']} 次　·　無配對 {info['unmatched']} 筆　·　格式異常 {info['malformed']} 筆　·　時鐘回退 {info['clock_resets']} 次</p>
{table(['感測器','逾時','重試','晚到','ERR'],faults)}
{table(['輪詢空窗','最長 ms','原始檔行號'],gap_rows)}{examples}</section>
<section><details open><summary>如何解讀</summary>
<p>成功率按每次 TX 計算，包含握手、狀態與關閉。逾時後才抵達的資料不算成功。頻率以同一連線內的有效 RX 間隔估算，未量測 DDS 訂閱端。空窗排除開埠、握手與結束流程，超過 500 ms 以橘色提示，低頻設定也可能有長空窗。</p>
<p>— 表示樣本不足。目標頻率來自預設設定或命令列覆寫。長日誌每組波形最多保留 240 個區段的最大偏差。日誌若截斷、丟行或有時間校正，結果可能受影響。</p>
</details></section></main></html>"""


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('log', type=Path)
    ap.add_argument('--csv', type=Path, help='Summary CSV output path')
    ap.add_argument('--html', type=Path, help='Offline HTML output path')
    ap.add_argument('--node', help='Logger name, e.g. grove.grove_arduino_node')
    ap.add_argument('--rate', action='append', default=[], metavar='GROUP=HZ',
                    help='Override a target, e.g. --rate ACC=20')
    args = ap.parse_args()
    rates = RATES.copy()
    try:
        for item in args.rate:
            group, value = item.upper().split('=', 1)
            hz = float(value)
            if group not in rates or not math.isfinite(hz) or hz < 0:
                raise ValueError('Invalid group or rate: ' + item)
            rates[group] = hz
        paths = [p.resolve() for p in (args.log, args.csv, args.html) if p]
        if len(set(paths)) != len(paths):
            raise ValueError('Input and output paths must be distinct.')
        with args.log.open(encoding='utf-8-sig', errors='replace') as f:
            report = analyze(f, rates, args.node)
        console(report)
        if args.csv:
            export_csv(report, args.csv)
        if args.html:
            args.html.write_text(render(report, args.log.name), encoding='utf-8')
    except (ValueError, OSError) as e:
        ap.error(str(e))


if __name__ == '__main__':
    main()

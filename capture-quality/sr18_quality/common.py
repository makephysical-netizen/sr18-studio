"""Bounded streaming statistics. Windows use first/last in observation order."""

from collections import Counter
from statistics import median


class FormatError(ValueError):
    """A known, bounded error code. Never echo input data as HTML or diagnostics."""


def window(source, clock, first, last, **values):
    return dict(source=source, clock=clock, first=first, last=last, values=values)


class Report:
    def __init__(self, kind):
        self.groups = {}
        self.flags = {}
        self.events = []
        self.notes = Counter()
        self.data = dict(
            schema="sr18.capture-quality/1",
            kind=kind,
            complete=True,
            groups=self.groups,
            findings=self.flags,
            events=self.events,
            event_totals=self.notes,
        )

    def put(self, key, group):
        self.groups[key] = group

    def flag(self, key, severity="review"):
        self.flags.setdefault(key, severity)

    def event(self, code, group, at, **details):
        self.notes[code] += 1
        if self.notes[code] <= 16 and len(self.events) < 192:
            self.events.append(dict(code=code, group=group, at=at, **details))

    def finish(self):
        if self.data["kind"] not in ("live", "raw") and "coverage" not in self.groups:
            self.groups["coverage"] = window("unavailable", None, None, None)
        for name in ("cloud", "imu", "angles", "device", "receiver", "wire", "container"):
            self.groups.setdefault(name, window("unavailable", None, None, None))
        order = ["observed", "limited", "review", "invalid"]
        self.data["verdict"] = max(self.flags.values(), default="observed", key=order.index)
        return self.data


class Stream:
    """Keep device sequence counters independent of sample timing and MCAP indices."""

    def __init__(self, report, key, source, clock, tick=None, bits=None):
        self.report, self.key, self.source, self.clock = report, key, source, clock
        self.tick, self.bits = tick, bits
        self.first = self.last = self.prev_seq = self.max_dt = self.min_dt = None
        self.seq_pairs = self.repeat = self.backward = self.gaps = self.absent = 0
        self.confirmed = self.wraps = self.n = self.bad = self.equal = self.back = 0
        self.late = self.early = self.regular_seq_late = self.pairs = 0
        self.samples = []
        self.nonzero_seq = False

    def add(self, stamp, seq=None, offset=None):
        if not self.n:
            self.first = stamp
        dt = None if stamp is None or self.last is None else stamp - self.last
        prev = self.prev_seq
        self.n += 1
        self.prev_seq = seq
        self.last = stamp
        jump = None
        if seq is not None:
            if seq:
                self.nonzero_seq = True
            if prev is not None:
                self.seq_pairs += 1
                jump = (seq - prev) % (1 << self.bits)
                if jump == 1:
                    if seq == 0:
                        self.wraps += 1
                else:
                    if not jump:
                        self.repeat += 1
                        label = "duplicate"
                    elif jump >= 1 << (self.bits - 1):
                        self.backward += 1
                        label = "back_or_reset"
                    else:
                        self.gaps += 1
                        self.absent += jump - 1
                        label = "gap"
                        if (
                            dt is not None
                            and self.tick
                            and abs(dt - jump * self.tick)
                            <= max(self.tick / 4, jump * self.tick * 0.02)
                        ):
                            self.confirmed += 1
                    self.report.event(
                        self.key + ".seq_" + label,
                        self.key,
                        stamp,
                        previous=prev,
                        current=seq,
                        dt=dt,
                        offset=offset,
                    )
        issue = None
        if stamp is None:
            self.bad += 1
            issue = "invalid"
        elif dt is not None:
            self.pairs += 1
            if dt <= 0:
                if dt == 0:
                    self.equal += 1
                    issue = "duplicate"
                else:
                    self.back += 1
                    issue = "backward"
            else:
                if self.max_dt is None or dt > self.max_dt:
                    self.max_dt = dt
                if self.min_dt is None or dt < self.min_dt:
                    self.min_dt = dt
                if len(self.samples) < 2048:
                    self.samples.append(dt)
                if self.tick and dt > 1.5 * self.tick:
                    self.late += 1
                    if jump == 1:
                        self.regular_seq_late += 1
                    issue = "long"
                elif self.tick and dt < 0.5 * self.tick:
                    self.early += 1
                    issue = "short"
        if issue:
            self.report.event(self.key + ".time_" + issue, self.key, stamp, dt=dt, offset=offset)
        return dt

    def save(self, **extra):
        f = self.report.flag
        seq = None
        if self.bits and self.seq_pairs:
            seq = dict(
                bits=self.bits,
                pairs=self.seq_pairs,
                gap_events=self.gaps,
                absent_candidates=self.absent,
                gaps_matching_time=self.confirmed if self.tick else None,
                duplicate=self.repeat,
                back_or_reset=self.backward,
                wraps=self.wraps,
            )
            if self.gaps or self.repeat or self.backward:
                f(self.key + ".sequence")
        if self.bad or self.equal or self.back or self.late or self.early:
            f(self.key + ".time")
        if self.n < 2:
            f(self.key + (".missing" if not self.n else ".short"), "limited")
        dt = self.last - self.first if self.first is not None and self.last is not None else None
        self.report.put(
            self.key,
            window(
                self.source,
                self.clock,
                self.first,
                self.last,
                count=self.n,
                pairs=self.pairs,
                invalid_time=self.bad,
                duplicate_time=self.equal,
                backward_time=self.back,
                nominal_dt=self.tick,
                long_intervals=self.late if self.tick and self.pairs else None,
                short_intervals=self.early if self.tick and self.pairs else None,
                long_with_continuous_sequence=self.regular_seq_late if seq and self.tick else None,
                minimum_dt=self.min_dt,
                maximum_dt=self.max_dt,
                initial_median_dt=median(self.samples) if self.samples else None,
                mean_hz=round((self.n - 1) * (1e6 if self.clock.endswith("_us") else 1e9) / dt, 4)
                if dt and dt > 0 and not (self.bad or self.back or self.equal)
                else None,
                sequence=seq,
                **extra,
            ),
        )


STATES = ("normal", "warning", "shutdown", "standby")
COUNTERS = (
    "crc_drops",
    "imu_seq_gaps",
    "cloud_seq_gaps",
    "time_resync_count",
    "pending_imu_drops",
    "pending_cloud_drops",
    "cloud_frames",
    "imu_frames",
    "usb_overruns",
)


def number(value):
    if isinstance(value, bool):
        return None
    try:
        s = str(value).strip()
        if len(s) > 21:
            return None
        n = int(s, 16 if s.lower().startswith("0x") else 10)
        return n if 0 <= n < (1 << 64) else None
    except (TypeError, ValueError):
        return None


class Device:
    def __init__(self, report, source, clock):
        self.report, self.source, self.clock = report, source, clock
        self.states = Counter()
        self.fault_samples = self.with_faults = self.n = 0
        self.codes = Counter()
        self.first = self.last = self.state = self.count = self.code = None

    def add(self, stamp, state, count, code):
        if not self.n:
            self.first = stamp
        self.n += 1
        self.last = stamp
        self.state = state if state in STATES else "unknown"
        self.states[self.state] += 1
        self.count = number(count)
        self.code = number(code) if self.count else None
        if self.count is not None:
            self.fault_samples += 1
            if self.count:
                self.with_faults += 1
                if self.code is not None and len(self.codes) < 64:
                    self.codes["0x%04X" % self.code] += 1
        if self.count or self.state in ("warning", "standby", "shutdown"):
            self.report.event(
                "device.status",
                "device",
                stamp,
                state=self.state,
                fault_count=self.count,
                code_hex=("0x%04X" % self.code) if self.code is not None else None,
            )
            self.report.flag("device.fault" if self.count else "device." + self.state)
            if self.count and self.state in ("standby", "shutdown"):
                self.report.flag("device." + self.state)

    def save(self):
        if not self.n or self.states["unknown"] or self.fault_samples != self.n:
            self.report.flag("device.unknown", "limited")
        self.report.put(
            "device",
            window(
                self.source,
                self.clock,
                self.first,
                self.last,
                reports=self.n,
                states=dict(self.states),
                last_state=self.state,
                last_fault_count=self.count,
                fault_count_samples=self.fault_samples,
                reports_with_faults=self.with_faults if self.fault_samples else None,
                observed_codes=dict(self.codes) if self.with_faults else None,
            ),
        )


class Diagnostics:
    """Differences of snapshots. Never use a running total as a file's loss count."""

    def __init__(self, report, source, clock):
        self.r, self.source, self.clock = report, source, clock
        self.device = Device(report, source, clock)
        self.samples = 0
        self.first = self.last = None
        self.bad_order = False
        self.series = {}
        self.time_sources = Counter()

    def add(self, stamp, kv):
        if stamp is None:
            self.bad_order = True
            self.r.flag("receiver.time")
        if not self.samples:
            self.first = stamp
        elif stamp is None or self.last is None or stamp <= self.last:
            self.bad_order = True
            self.r.flag("receiver.time")
        self.last = stamp
        self.samples += 1
        basis = kv.get("time_source")
        self.time_sources[basis if basis in ("device", "host_synced") else "unknown"] += 1
        if self.time_sources["device"] and self.time_sources["host_synced"]:
            self.r.flag("receiver.clock_change")
        self.device.add(
            stamp,
            kv.get("device_state") or kv.get("last_device_state"),
            kv.get("fault_count")
            if number(kv.get("fault_count")) is not None
            else kv.get("fault_codes_in_last_report"),
            kv.get("fault_code_decimal")
            if number(kv.get("fault_code_decimal")) is not None
            else kv.get("fault_code"),
        )
        for k in COUNTERS:
            n = number(kv.get(k))
            if n is None:
                continue
            s = self.series.setdefault(
                k,
                dict(first=stamp, last=stamp, initial=n, final=n, resets=0, samples=0, delta=None),
            )
            if n < s["final"]:
                s["resets"] += 1
                self.r.flag("receiver.reset")
            if n != s["final"] and k not in ("cloud_frames", "imu_frames"):
                self.r.event("receiver." + k, "receiver", stamp, old=s["final"], new=n)
                if n > s["final"]:
                    self.r.flag("receiver." + k)
            s.update(last=stamp, final=n, samples=s["samples"] + 1)

    def save(self):
        self.device.save()
        for k in COUNTERS:
            s = self.series.get(k)
            if s and s["samples"] >= 2 and not (s["resets"] or self.bad_order):
                s["delta"] = s["final"] - s["initial"]
            if k in ("crc_drops", "imu_seq_gaps") and (not s or s["delta"] is None):
                self.r.flag("receiver.unknown", "limited")
        self.r.put(
            "receiver",
            window(
                self.source,
                self.clock,
                self.first,
                self.last,
                snapshots=self.samples,
                time_source_samples=dict(self.time_sources),
                counters={k: self.series.get(k) for k in COUNTERS},
            ),
        )

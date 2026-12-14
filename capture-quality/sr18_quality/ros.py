"""ROS 2 CDR1 views. No message definitions, executables or import paths from a bag."""

import math
import struct
from array import array
from bisect import bisect_left
from statistics import median

from .common import Diagnostics, FormatError, Stream, window
from .container import BagReader, Cursor, require

TYPES = (
    "sensor_msgs/msg/PointCloud2",
    "sensor_msgs/msg/Imu",
    "diagnostic_msgs/msg/DiagnosticArray",
)
DEFAULTS = ("/sr18/points", "/sr18/imu", "/diagnostics")
SIZES = (0, 1, 1, 2, 2, 4, 4, 4, 8)
LIMIT = 3000000


class CDR(Cursor):
    def __init__(self, data):
        require(len(data) >= 4 and data[:2] in (b"\0\1", b"\0\0"), "ros.cdr")
        super().__init__(data[4:])
        self.order = "<" if data[1] else ">"

    def aligned(self, n):
        self.p += -self.p % n

    def u32(self):
        self.aligned(4)
        return self.word(self.order + "I")[0]

    def text(self):
        size = self.u32()
        require(0 < size <= 65536, "ros.string")
        a = self.take(size)
        require(not a[-1], "ros.string")
        return bytes(a[:-1]).decode("utf-8")

    def header(self):
        sec, ns = self.word(self.order + "iI")
        self.text()
        return None if ns >= 1000000000 else sec * 1000000000 + ns

    def boolean(self):
        n = self.take(1)[0]
        require(n in (0, 1), "ros.layout")
        return n

    def finish(self):
        require(len(self.rest()) <= 3, "ros.layout")


def layout(c):
    rows, cols, length = c.u32(), c.u32(), c.u32()
    require(length <= 256, "ros.layout")
    fields = {}
    for _ in range(length):
        name, offset = c.text(), c.u32()
        kind, repeat = c.take(1)[0], c.u32()
        require(0 < kind < len(SIZES) and repeat >= 1 and name not in fields, "ros.layout")
        fields[name] = offset, kind, repeat
    order = ">" if c.boolean() else "<"
    step, stride = c.u32(), c.u32()
    data = c.take(c.u32())
    dense = c.boolean()
    require(
        stride >= step * cols
        and stride * rows == len(data)
        and rows * cols <= LIMIT
        and (not rows * cols or 0 < step <= 65536),
        "ros.layout",
    )
    if not rows * cols:
        return 0, (), False, dense
    for start, kind, n in fields.values():
        require(start + SIZES[kind] * n <= step, "ros.layout")
    chosen = []
    for name in ("x", "y", "z", "time"):
        if name == "time" and (name not in fields or fields[name][1] not in (7, 8)):
            continue
        require(name in fields, "ros.xyz")
        off, kind, n = fields[name]
        require(n == 1 and kind in (7, 8), "ros.xyz")
        chosen.append((off, name, "f" if kind == 7 else "d", SIZES[kind]))
    pos = 0
    indices = {}
    for i, (off, name, fmt, size) in enumerate(sorted(chosen)):
        require(off >= pos, "ros.xyz")
        indices[name] = i
        order += str(off - pos) + "x" + fmt
        pos = off + size
    unpacker = struct.Struct(order + str(step - pos) + "x")
    items = (
        v
        for row in range(rows)
        for v in unpacker.iter_unpack(data[row * stride : row * stride + cols * step])
    )
    return rows * cols, items, indices, dense


class Clocks:
    """Time on disk and at publication, and optional record sequence per channel."""

    def __init__(self, r, name, tick=None):
        self.name, self.r = name, r
        self.log = Stream(r, name + "_log", "mcap.log_time", "log_ns")
        self.pub = Stream(r, name + "_publish", "mcap.publish_time", "publish_ns")
        self.prev = self.cid = None
        self.gaps = self.dups = self.backs = self.wrap = self.zeros = 0
        self.present = False
        self.gap_samples = []
        self.reference = tick
        self.pauses = [0, 0]

    def add(self, cid, seq, log, pub, offset):
        if self.cid is not None:
            require(cid == self.cid, "mcap.channels")
        self.cid = cid
        for i, (track, at) in enumerate(((self.log, log), (self.pub, pub))):
            dt = track.add(at, offset=offset)
            if dt and self.reference and dt > 3 * self.reference:
                self.pauses[i] += 1
                self.r.event(track.key + ".pause", track.key, at, dt=dt, offset=offset)
                self.r.flag(track.key + ".pause", "limited")
        self.zeros += pub == 0
        if seq:
            self.present = True
        if self.prev is not None:
            d = (seq - self.prev) % (1 << 32)
            self.wrap += d == 1 and seq == 0
            self.gaps += 1 < d < (1 << 31)
            self.backs += d >= 1 << 31
            self.dups += d == 0
            if d != 1 and len(self.gap_samples) < 8:
                self.gap_samples.append((log, self.prev, seq))
        self.prev = seq

    def save(self):
        seq = None
        if self.present and self.log.n > 1:
            seq = dict(
                gap_events=self.gaps, duplicate=self.dups, back_or_reset=self.backs, wraps=self.wrap
            )
            if self.gaps or self.dups or self.backs:
                self.r.flag(self.name + "_log.sequence")
                for stamp, prev, cur in self.gap_samples:
                    self.r.event(
                        self.name + "_log.record_sequence",
                        self.name + "_log",
                        stamp,
                        previous=prev,
                        current=cur,
                    )
        if self.log.n:
            self.log.save(
                record_sequence=seq,
                pause_above=3 * self.reference if self.reference else None,
                pauses=self.pauses[0] if self.reference else None,
            )
            self.pub.save(
                zero_publish_times=self.zeros,
                pause_above=3 * self.reference if self.reference else None,
                pauses=self.pauses[1] if self.reference else None,
            )


class ROS:
    def __init__(self, r, topics=DEFAULTS, imu_hz=200, cloud_hz=None):
        self.r, self.topics = r, topics
        self.selected = self.bad_imu = self.points = self.invalid = self.origin = 0
        self.timing_bad = self.unordered = self.timed = self.empty = self.dense_errors = 0
        self.zero = [0, 0]
        self.sizes, self.spans, self.timestamps = [], [], []
        self.imu_times = array("q")
        self.cloud = Stream(
            r, "cloud", "ros.PointCloud2", "header_ns", 1e9 / cloud_hz if cloud_hz else None
        )
        self.imu = Stream(r, "imu", "ros.Imu", "header_ns", 1e9 / imu_hz if imu_hz else None)
        self.clocks = [
            Clocks(r, "cloud", self.cloud.tick or 200000000),
            Clocks(r, "imu", self.imu.tick),
        ]
        self.diag = Diagnostics(r, "ros.DiagnosticArray", "header_ns")

    def frame(self, c, stamp, pos):
        n, points, idx, dense = layout(c)
        self.points += n
        if len(self.sizes) >= 250000:
            raise FormatError("mcap.limit")
        self.sizes.append(n)
        self.timestamps.append(stamp)
        if not n:
            self.empty += 1
            self.r.event("cloud.empty", "cloud", stamp, offset=pos)
            return
        ix, iy, iz, it = idx["x"], idx["y"], idx["z"], idx.get("time")
        last = low = high = None
        invalid = origin = bad = reverse = 0
        finite = math.isfinite
        for v in points:
            x, y, z = v[ix], v[iy], v[iz]
            if not (finite(x) and finite(y) and finite(z)):
                invalid += 1
            elif not (x or y or z):
                origin += 1
            if it is not None:
                t = v[it]
                if not finite(t) or not 0 <= t <= 1:
                    bad += 1
                else:
                    if last is not None and t < last:
                        reverse += 1
                    if low is None or t < low:
                        low = t
                    if high is None or t > high:
                        high = t
                    last = t
        self.invalid += invalid
        self.origin += origin
        self.dense_errors += bool(invalid and dense)
        self.timing_bad += bad
        self.unordered += reverse
        if invalid + origin == n:
            self.empty += 1
        if invalid or bad or reverse or origin == n:
            self.r.event(
                "cloud.values",
                "cloud",
                stamp,
                nonfinite=invalid,
                origin=origin,
                invalid_time=bad,
                reverse=reverse,
                offset=pos,
            )
        if it is not None:
            self.timed += 1
            if stamp is not None and low is not None and not bad:
                self.spans.append((stamp + round(low * 1e9), stamp + round(high * 1e9)))

    def message(self, topic, schema, encoding, cid, seq, log, pub, buf, pos):
        if topic not in self.topics:
            return
        j = self.topics.index(topic)
        require(schema == TYPES[j] and encoding == "cdr", "ros.type")
        c = CDR(buf)
        stamp = c.header()
        if j < 2:
            self.selected += 1
            self.clocks[j].add(cid, seq, log, pub, pos)
            self.zero[j] += stamp == 0
            (self.cloud if j == 0 else self.imu).add(stamp, offset=pos)
        if j == 0:
            self.frame(c, stamp, pos)
        elif j == 1:
            c.aligned(8)
            vals = c.word(c.order + "37d")
            if not all(map(math.isfinite, vals[13:16] + vals[25:28])):
                self.bad_imu += 1
                self.r.event("imu.values", "imu", stamp, offset=pos)
            if stamp is not None:
                require(len(self.imu_times) < LIMIT, "mcap.limit")
                self.imu_times.append(stamp)
        else:
            n = c.u32()
            require(n <= 2048, "ros.layout")
            used = False
            for _ in range(n):
                c.take(1)
                name = c.text()
                c.text()
                c.text()
                size = c.u32()
                require(size <= 4096, "ros.layout")
                kv = {}
                for _ in range(size):
                    key, value = c.text(), c.text()
                    kv[key] = value
                if "sr18" in name.lower() and any(
                    k in kv
                    for k in (
                        "crc_drops",
                        "imu_seq_gaps",
                        "device_state",
                        "last_device_state",
                        "fault_count",
                    )
                ):
                    require(not used, "ros.diagnostics")
                    used = True
                    self.diag.add(stamp, kv)
                    self.selected += 1
        c.finish()

    def sweep_rate(self):
        t = self.timestamps
        intervals = [b - a for a, b in zip(t, t[1:]) if a is not None and b is not None and b > a]
        if self.cloud.tick or len(intervals) < 3:
            return
        typical = median(intervals)
        for n in (100000000, 200000000):
            if abs(typical - n) <= n * 0.12:
                self.cloud.tick = n
                for a, b in zip(t, t[1:]):
                    if (
                        a is not None
                        and b is not None
                        and b > a
                        and not n * 0.5 <= b - a <= n * 1.5
                    ):
                        self.cloud.late += b - a > n * 1.5
                        self.cloud.early += b - a < n * 0.5
                        self.r.event("cloud.interval", "cloud", b, dt=b - a)
                break

    def coverage(self):
        r, t = self.r, self.imu_times
        if (
            not self.spans
            or not t
            or self.imu.back
            or self.imu.equal
            or self.imu.bad
            or (self.cloud.back or self.cloud.equal or self.cloud.bad)
        ):
            r.flag("coverage.unknown", "limited")
            return
        before = after = bracketed = holes = 0
        gap = [x for x, y in zip(t, t[1:]) if self.imu.tick and y - x > 1.5 * self.imu.tick]
        gap_end = [y for x, y in zip(t, t[1:]) if self.imu.tick and y - x > 1.5 * self.imu.tick]
        for a, b in self.spans:
            before += a < t[0]
            after += b > t[-1]
            if t[0] <= a and t[-1] >= b:
                bracketed += 1
                i = bisect_left(gap, b)
                if i and gap_end[i - 1] > a:
                    holes += 1
        if before or after or holes:
            r.flag("coverage.edges")
        r.put(
            "coverage",
            window(
                "ros.time_and_imu",
                "header_ns",
                self.spans[0][0],
                self.spans[-1][1],
                timed_frames=len(self.spans),
                bracketed=bracketed,
                start_before_imu=before,
                end_after_imu=after,
                bracketed_with_imu_gaps=holes if self.imu.tick else None,
                first_imu=t[0],
                last_imu=t[-1],
            ),
        )

    def save(self):
        r = self.r
        if not self.cloud.n and (self.imu.n or self.diag.samples):
            r.flag("cloud.telemetry")
        if self.bad_imu:
            r.flag("imu.values")
        if self.invalid or self.timing_bad or self.unordered:
            r.flag("cloud.values")
        if self.origin:
            r.flag("cloud.origin", "limited")
        if self.empty:
            r.flag("cloud.empty")
        if self.zero[0] or self.zero[1]:
            r.flag("ros.zero", "limited")
        self.sweep_rate()
        if not self.cloud.tick:
            r.flag("cloud.cadence", "limited")
        typical = median(self.sizes) if self.sizes else None
        small = 0
        if len(self.sizes) >= 3:
            for t, n in zip(self.timestamps, self.sizes):
                if n < typical * 0.5:
                    small += 1
                    r.event("cloud.small", "cloud", t, points=n)
        if small:
            r.flag("cloud.small")
        self.cloud.save(
            points=self.points,
            min_points=min(self.sizes, default=None),
            median_points=typical,
            max_points=max(self.sizes, default=None),
            below_half_median=small if len(self.sizes) >= 3 else None,
            empty=self.empty,
            nonfinite_xyz=self.invalid,
            origin_xyz=self.origin,
            dense_conflicts=self.dense_errors,
            frames_with_time=self.timed,
            invalid_point_times=self.timing_bad if self.timed else None,
            backward_point_times=self.unordered if self.timed else None,
            zero_time=self.zero[0],
        )
        self.imu.save(nonfinite_vectors=self.bad_imu, zero_time=self.zero[1])
        for clock in self.clocks:
            clock.save()
        self.coverage()
        self.diag.save()
        r.flag("angles.unknown", "limited")
        r.flag("ros.no_wire", "limited")


def mcap(stream, r, topics=DEFAULTS, imu_hz=200, cloud_hz=None):
    listener = ROS(r, topics, imu_hz, cloud_hz)
    bag = BagReader(r, listener)
    try:
        bag.run(stream)
    finally:
        bag.save()
    listener.save()

"""Read-only SR18 simple RAW stream. Never fabricate points in gaps."""

import calendar
import datetime
import struct
import zlib
from collections import Counter
from functools import lru_cache
from statistics import median

from .common import Device, FormatError, STATES, Stream, window


def reverse_byte(n):
    return sum(((n >> bit) & 1) << (7 - bit) for bit in range(8))


MIRROR = bytes(map(reverse_byte, range(256)))
DIST = struct.Struct("<" + "Hx" * 18)
HALF = struct.Struct("<H").unpack_from
MICRO = struct.Struct("<I").unpack_from
KINDS = {0: ("cloud", 87), 1: ("imu", 34), 11: ("multi", 532)}
STATUS = ("status", 41)


def checkword(body):
    """Non-reflected CRC-32/MPEG-2, low byte first on disk."""
    reg = ~zlib.crc32(body.translate(MIRROR)) & 0xFFFFFFFF
    return struct.pack(">I", reg).translate(MIRROR)


@lru_cache(maxsize=8)
def date_base(fields):
    s, minute, h, d, month, yr = fields
    d = datetime.datetime(1900 + yr, month, d, h, minute, s, tzinfo=datetime.timezone.utc)
    return calendar.timegm(d.timetuple()) * 1000000


def timestamp(b):
    try:
        (t,) = MICRO(b, 12)
        return None if t >= 1000000 else date_base(b[6:12]) + t
    except (OverflowError, ValueError):
        return None


class Sweeps:
    def __init__(self, r):
        self.r = r
        self.az = self.open = self.begin = self.end = None
        self.pending = self.covered = self.invalid = self.reverse = self.checked = 0
        self.pitches = [0, 0]
        self.widths = Counter()
        self.periods = []
        self.low = self.high = None
        self.contiguous = [0, 0]
        self.skipped = [0, 0]
        self.peak = None
        self.wraps = 0

    def add(self, a, t, dt, contiguous, pos):
        old = self.az
        if a >= 36000:
            self.invalid += 1
        if a >= 36000 or t is None or (dt is not None and dt <= 0):
            self.az = self.open = None
            return
        self.az = a
        if old is not None:
            arc = (a - old) % 36000
            if not 0 < arc < 18000:
                self.reverse += 1
            elif contiguous and dt is not None:
                if 250 <= dt <= 410:
                    self.checked += 1
                    self.pitches[0] += 50 <= arc <= 70
                    self.pitches[1] += 110 <= arc <= 130
                elif dt > 500:
                    self.r.event(
                        "angles.time_step",
                        "angles",
                        t,
                        offset=pos,
                        dt=dt,
                        from_deg=old / 100,
                        to_deg=a / 100,
                        advance_deg=arc / 100,
                    )
                    if self.peak is None or dt > self.peak["dt"]:
                        self.peak = dict(offset=pos, dt=dt, advance_deg=arc / 100)
                    ticks = round(dt * 0.003)
                    for j, pitch in enumerate((60, 120)):
                        if (
                            2 <= ticks < 18000 / pitch
                            and abs(ticks - dt * 0.003) <= max(0.25, ticks * 0.02)
                            and abs(arc - ticks * pitch) <= max(10, ticks * pitch * 0.02)
                        ):
                            self.contiguous[j] += 1
                            self.skipped[j] += ticks - 1
            if old - a > 18000:
                self.wraps += 1
                if self.open is not None:
                    dt = t - self.open
                    self.end = t
                    if self.begin is None:
                        self.begin = self.open
                    if len(self.periods) < 100000:
                        self.periods.append(dt)
                    self.low = dt if self.low is None else min(dt, self.low)
                    self.high = dt if self.high is None else max(dt, self.high)
                    if len(self.widths) > 8192:
                        raise FormatError("raw.unstable")
                    self.widths[self.pending] += 1
                    self.covered += self.pending
                    if self.pending not in (600, 300):
                        self.r.event("angles.width", "angles", self.open, steps=self.pending, end=t)
                self.pending = 0
                self.open = t
        if self.open is not None:
            self.pending += 1

    def save(self, cloud, multi):
        typical = median(self.periods) if self.periods else None
        size = idx = None
        n = sum(self.widths.values())
        if (
            typical
            and self.checked >= 100
            and not (
                self.invalid or self.reverse or multi or cloud.bad or cloud.equal or cloud.back
            )
        ):
            for i, hz in enumerate((5, 10)):
                if (
                    self.pitches[i] >= self.checked * 0.95
                    and abs(1e6 / typical / hz - 1) <= 0.02
                    and (0.9e6 / hz <= self.low <= self.high <= 1.1e6 / hz)
                ):
                    size, idx = 3000 // hz, i
                    break
        short = missing = extra = confirmed = skipped = None
        if size is not None:
            short = sum(v for k, v in self.widths.items() if k < size)
            missing = sum(max(0, size - k) * v for k, v in self.widths.items())
            extra = self.covered + missing - n * size
            confirmed, skipped = self.contiguous[idx], self.skipped[idx]
            if short or extra:
                self.r.flag("angles.width")
        else:
            self.r.flag("angles.unknown", "limited")
        if self.invalid or self.reverse:
            self.r.flag("angles.invalid")
        self.r.put(
            "angles",
            window(
                "raw.azimuth",
                "device_us",
                cloud.first,
                cloud.last,
                complete_first=self.begin,
                complete_end_exclusive=self.end,
                wraps=self.wraps,
                turns=n,
                steps_per_turn={str(k): v for k, v in sorted(self.widths.items())},
                expected_steps=size,
                short_turns=short,
                missing_steps=missing,
                extra_steps=extra,
                outside_complete_turns=cloud.n - self.covered,
                median_period_us=typical,
                period_sample_count=len(self.periods),
                invalid=self.invalid,
                repeat_or_reverse=self.reverse,
                ordinary_intervals=self.checked,
                near_060=self.pitches[0],
                near_120=self.pitches[1],
                timing_and_angle_gaps_contiguous=confirmed,
                skipped_steps_contiguous=skipped,
                peak_contiguous_gap=self.peak,
            ),
        )


def raw(stream, r, block=2**20):
    cloud = Stream(r, "cloud", "raw.standard_packets", "device_us", 1e6 / 3000, 16)
    imu = Stream(r, "imu", "raw.imu_packets", "device_us", 5000, 16)
    device = Device(r, "raw.status_payload", "byte_offset")
    turns = Sweeps(r)
    aligned, others, counts = Counter(), Counter(), Counter()
    read = good = legacy = zero = debris = fragments = 0
    front = edge = None
    raw_start = raw_end = status_start = status_end = None
    bad_status_clock = 0
    buff = b""
    while True:
        more = stream.read(block)
        origin = read - len(buff)
        read += len(more)
        buff += more
        stop = len(buff) - (531 if more else 5)
        p = 0
        while p < stop:
            h = buff.find(b"\xee", p, stop)
            if h < 0:
                break
            p = h + 1
            mark = buff[p]
            k = STATUS if mark == 221 else KINDS.get(buff[h + 5]) if mark == 255 else None
            if not k:
                continue
            name, size = k
            b = buff[h : h + size]
            if len(b) != size:
                continue
            body = b[13:-4] if k == STATUS else b[:-4]
            here = origin + h
            if checkword(body + bytes((-len(body)) & 3)) != b[-4:]:
                if name == "cloud" and checkword(body) == b[-4:]:
                    legacy += 1
                else:
                    known = here == edge
                    (aligned if known else others)[name] += 1
                    r.event("wire.crc" if known else "wire.candidate", "wire", here, stream=name)
                    continue
            p = h + size
            if front is None:
                front = here
            elif edge != here:
                fragments += 1
                debris += here - edge
                r.event("wire.fragment", "wire", edge, length=here - edge)
            edge = here + size
            good += size
            counts[name] += 1
            if name != "multi":
                t = timestamp(b) if name != "status" else timestamp(b"\0" * 6 + b[3:13])
                if t is not None and name != "status":
                    if raw_start is None:
                        raw_start = t
                    raw_end = t
            if name == "status":
                if t is None:
                    bad_status_clock += 1
                if not device.n:
                    status_start = t
                status_end = t
                state = b[13] >> 5
                device.add(
                    here, STATES[state] if state < len(STATES) else None, b[14] >> 4, HALF(b, 15)[0]
                )
            elif name == "cloud":
                seq = HALF(b, 81)[0]
                prev = cloud.prev_seq
                dt = cloud.add(t, seq, here)
                turns.add(
                    HALF(b, 16)[0], t, dt, prev is not None and (seq - prev) % 65536 == 1, here
                )
                zero += DIST.unpack_from(b, 18).count(0)
            elif name == "imu":
                imu.add(t, HALF(b, 28)[0], here)
        if not more:
            break
        buff = buff[max(0, p, stop) :]
    r.put(
        "wire",
        window(
            "raw.bytes",
            "byte_offset",
            0 if read else None,
            read - 1 if read else None,
            bytes=read,
            first_valid_data_us=raw_start,
            last_valid_data_us=raw_end,
            validated_bytes=good,
            validated_packets=dict(counts),
            boundary_crc_rejects=sum(aligned.values()) if good else None,
            rejects_by_stream=dict(aligned),
            unaligned_bad_candidates=dict(others),
            interior_bytes=debris,
            fragments=fragments,
            leading_bytes=front,
            trailing_bytes=read - edge if edge is not None else None,
            unpadded_cloud_crc=legacy,
        ),
    )
    if not good:
        raise FormatError("raw.empty")
    if counts["multi"]:
        r.flag("raw.multi", "limited")
    if aligned:
        r.flag("wire.crc")
    if debris:
        r.flag("wire.fragment")
    if front or edge != read:
        r.flag("wire.edges", "limited")
    if not cloud.n and (imu.n or device.n):
        r.flag("cloud.telemetry")
    if cloud.n and cloud.n * 18 == zero:
        r.flag("cloud.empty")
    cloud.save(slots=cloud.n * 18, zero_range=zero, nonzero_range=cloud.n * 18 - zero)
    imu.save()
    turns.save(cloud, counts["multi"])
    device.save()
    # Calendar bytes are outside the status payload CRC. Preserve byte positions as primary evidence.
    r.groups["device"]["values"].update(
        first_unprotected_status_us=status_start,
        last_unprotected_status_us=status_end,
        invalid_status_calendar=bad_status_clock if device.n else None,
    )
    if bad_status_clock:
        r.flag("device.time")

"""Count zone transitions of existing anonymous tracks, without inventing paths."""

from collections import Counter
from dataclasses import dataclass
from .common import csv_in, csv_out, digest, dump, fresh, name, nanoseconds, need, number

INPUT = ("time_ns", "track", "x_m", "y_m", "visible")
EVENT = ("track", "time_ns", "kind", "edge", "movement", "dwell_ns", "bracket_ns")
GAP = ("track", "start_ns", "end_ns", "reason")
BUDGET = ("inside_ns", "outside_ns", "transition_ns", "unknown_ns")
DEFAULT = (-1.0, -1.0, 1.0, 1.0)


@dataclass(frozen=True)
class Zone:
    bounds: tuple = DEFAULT
    margin: float = 0.1
    gap_ns: int = 450_000_000

    def __post_init__(self):
        need(len(self.bounds) == 4, "give xmin ymin xmax ymax")
        x, y, X, Y = tuple(number(e) for e in self.bounds)
        b = number(self.margin)
        need(0 <= b and min(X - x, Y - y) > 2 * b, "hysteresis margin leaves no interior")
        need(nanoseconds(self.gap_ns) > 0, "gap must be positive")
        object.__setattr__(self, "bounds", (x, y, X, Y))
        object.__setattr__(self, "margin", b)
        object.__setattr__(self, "gap_ns", int(self.gap_ns))

    def box(self, delta):
        x, y, X, Y = self.bounds
        return x + delta, y + delta, X - delta, Y - delta

    def state(self, p, prev):
        if p is None:
            return None
        x, y = p
        a, b, c, d = self.box(self.margin)
        if a <= x <= c and b <= y <= d:
            return True
        l, f, r, g = self.box(-self.margin)
        if x < l or x > r or y < f or y > g:
            return False
        return prev

    def edge(self, p):
        x, y = p
        l, b, r, t = self.box(self.margin)
        sides = [
            s
            for test, s in [(x < l, "west"), (x > r, "east"), (y < b, "south"), (y > t, "north")]
            if test
        ]
        return sides[0] if len(sides) == 1 else "ambiguous"

    def skip(self, a, b):
        # A chord through the contracted rectangle is not an observed entry.
        l, f, r, g = self.box(self.margin)
        low, high = 0.0, 1.0
        for p, q, m, M in [(a[0], b[0], l, r), (a[1], b[1], f, g)]:
            if p == q:
                if not m < p < M:
                    return False
                continue
            enter, leave = sorted(((m - p) / (q - p), (M - p) / (q - p)))
            low, high = max(low, enter), min(high, leave)
        return low < high


def read_samples(path):
    for row in csv_in(path, INPUT):
        stamp = nanoseconds(row["time_ns"])
        track = name(row["track"])
        v = row["visible"]
        need(v in ("0", "1"), "visible must be 0 or 1")
        if v == "0":
            need(not row["x_m"] and not row["y_m"], "hidden positions must be blank")
            p = None
        else:
            p = (number(row["x_m"]), number(row["y_m"]))
        yield stamp, track, p


def movement(start, end):
    if not start:
        return "open_start"
    if "ambiguous" in (start, end):
        return "ambiguous"
    if start == end:
        return "return"
    if {start, end} in ({"west", "east"}, {"south", "north"}):
        return "through"
    return "turn"


STANDARD_ZONE = Zone()


def analyze(samples, zone=STANDARD_ZONE):
    """Classify intervals between samples. Unknown time is summed per track."""
    state = {}
    events = []
    gaps = []
    summaries = {}
    raw = 0
    for stamp, k, p in samples:
        stamp = nanoseconds(stamp)
        k = name(k)
        if p is not None:
            need(len(p) == 2, "expected a 2D sample")
            p = tuple(number(v) for v in p)
        raw += 1
        if k not in state:
            inside = zone.state(p, None)
            state[k] = (stamp, p, inside, None, 0)
            summaries[k] = dict(
                track=k,
                first_ns=stamp,
                last_ns=stamp,
                unique=1,
                duplicates=0,
                entries=0,
                exits=0,
                partial_starts=int(inside is True),
                partial_ends=0,
                through=0,
                returns=0,
                **dict.fromkeys(BUDGET, 0),
            )
            continue
        prev, xy, before, origin, dwell = state[k]
        q = summaries[k]
        dt = stamp - prev
        need(dt >= 0, "time went backwards within a track")
        if not dt:
            need(xy == p, "conflicting positions for the same track and timestamp")
            q["duplicates"] += 1
            continue
        q["unique"] += 1
        q["last_ns"] = stamp
        reason = None
        if p is None or xy is None:
            reason = "unobserved"
        elif dt > zone.gap_ns:
            reason = "gap"
        after = zone.state(p, None if reason else before)
        if not reason and (before is None or after is None):
            reason = "unresolved_band"
        if not reason and before is after is False and zone.skip(xy, p):
            reason = "unseen_crossing"
        if reason:
            q["unknown_ns"] += dt
            q["partial_ends"] += int(before is True)
            q["partial_starts"] += int(after is True)
            origin = None
            dwell = 0
            if (
                gaps
                and gaps[-1]["track"] == k
                and gaps[-1]["reason"] == reason
                and gaps[-1]["end_ns"] == prev
            ):
                gaps[-1]["end_ns"] = stamp
            else:
                gaps.append(dict(track=k, start_ns=prev, end_ns=stamp, reason=reason))
        elif before != after:
            q["transition_ns"] += dt
            edge = zone.edge(xy if after else p)
            motion = "" if after else movement(origin, edge)
            events.append(
                dict(
                    track=k,
                    time_ns=stamp,
                    kind="enter" if after else "exit",
                    edge=edge,
                    movement=motion,
                    dwell_ns=0 if after else dwell,
                    bracket_ns=dt,
                )
            )
            q["entries" if after else "exits"] += 1
            if motion == "through":
                q["through"] += 1
            if motion == "return":
                q["returns"] += 1
            origin = edge if after else None
            dwell = 0
        elif after:
            dwell += dt
            q["inside_ns"] += dt
        else:
            q["outside_ns"] += dt
        state[k] = (stamp, p, after, origin, dwell)
    need(state, "no samples")
    tracks = []
    for k, q in sorted(summaries.items()):
        q["partial_ends"] += int(state[k][2] is True)
        need(sum(q[x] for x in BUDGET) == q["last_ns"] - q["first_ns"], "unbalanced durations")
        need(
            q["entries"] + q["partial_starts"] == q["exits"] + q["partial_ends"],
            "unbalanced visits",
        )
        tracks.append(q)
    total = {
        col: sum(q[col] for q in tracks)
        for col in tracks[0]
        if col not in ("track", "first_ns", "last_ns")
    }
    total.update(samples=raw, tracks=len(tracks))
    # Interleaved objects may be logged in different orders. Merge only per track.
    blocks = []
    for item in sorted(gaps, key=lambda z: (z["track"], z["start_ns"])):
        if (
            blocks
            and blocks[-1]["track"] == item["track"]
            and blocks[-1]["end_ns"] == item["start_ns"]
            and blocks[-1]["reason"] == item["reason"]
        ):
            blocks[-1]["end_ns"] = item["end_ns"]
        else:
            blocks.append(item)
    return dict(
        events=sorted(events, key=lambda z: (z["time_ns"], z["track"])),
        gaps=blocks,
        tracks=tracks,
        total=total,
    )


def score(events, expected):
    """Match exact, pre-labelled observation instants once each."""

    def keys(items):
        return Counter(
            (name(e["track"]), nanoseconds(e["time_ns"]), e["kind"], e["edge"], e["movement"])
            for e in items
        )

    got = keys(events)
    gold = keys(expected)
    need(
        all(
            v == 1
            and k[2] in ("enter", "exit")
            and k[3] in ("west", "east", "south", "north", "ambiguous")
            and k[4] in ("", "through", "turn", "return", "ambiguous", "open_start")
            for k, v in gold.items()
        ),
        "invalid or repeated reference event",
    )
    return dict(
        matched=sum((got & gold).values()),
        missed=sum((gold - got).values()),
        extra=sum((got - gold).values()),
        duplicates=sum(v - 1 for v in got.values()),
    )


def export(source, out, zone=STANDARD_ZONE, labels=None):
    h = digest_before(source)
    result = analyze(read_samples(source), zone)
    need(digest(source) == h, "input changed")
    check = None
    if labels is not None:
        check = score(result["events"], csv_in(labels, EVENT[:5]))
    report = dict(
        schema="sr18.zone-rules/1",
        input_sha256=h,
        zone=zone.__dict__,
        summary=result["total"],
        exact_event_score=check,
        input_kind="anonymous_tracks",
        clock="integer ns within one time base",
        time_budget="sum per track within observation endpoints",
        detects_or_tracks_objects=False,
        physical_accuracy_verified=False,
    )
    with fresh(out) as d:
        csv_out(d / "events.csv", EVENT, result["events"])
        csv_out(d / "unknown.csv", GAP, result["gaps"])
        csv_out(d / "tracks.csv", list(result["tracks"][0]), result["tracks"])
        dump(d / "report.json", report)
    return report


def digest_before(path):
    from .common import local

    return digest(local(path))

"""Evaluate time-matched poses in a shared frame. No fitting or time alignment."""

import math
from pathlib import Path
import statistics
from .common import csv_in, csv_out, digest, dump, fresh, nanoseconds, need, number
from .exchange import Pose, source

POSE = ("time_ns", "x_m", "y_m", "z_m", "qx", "qy", "qz", "qw")


def poses(path):
    rows = []
    for r in csv_in(path, POSE, 200000):
        t = nanoseconds(r["time_ns"])
        need(not rows or t > rows[-1][0], "time must increase strictly")
        pos = tuple(number(r[k]) for k in POSE[1:4])
        q = tuple(number(r[k], limit=1.001) for k in POSE[4:])
        norm = math.hypot(*q)
        need(abs(norm - 1.0) < 1e-5, "rotation must be a unit quaternion (x y z w)")
        rows.append((t, pos, tuple(a / norm for a in q)))
    need(len(rows) > 1, "need at least two poses")
    return rows


def mul(a, b):
    x, y, z, w = a
    i, j, k, s = b
    return (
        w * i + x * s + y * k - z * j,
        w * j + y * s + z * i - x * k,
        w * k + z * s + x * j - y * i,
        w * s - x * i - y * j - z * k,
    )


def inv(q):
    return (-q[0], -q[1], -q[2], q[3])


def relative(a, b):
    t0, pos, q = a
    t1, end, r = b
    delta = tuple(x - y for x, y in zip(end, pos))
    back = inv(q)
    return t1 - t0, mul(mul(back, delta + (0.0,)), q)[:3], mul(back, r)


def error(a, b):
    _, x, q = relative(a, b)
    return math.hypot(*x), math.degrees(2.0 * math.atan2(math.hypot(*q[:3]), abs(q[3])))


def summary(values):
    a = sorted(values)
    need(a, "no observations")
    return dict(
        n=len(a),
        rmse=math.sqrt(math.fsum(x * x for x in a) / len(a)),
        median=statistics.median(a),
        p95=a[math.ceil(0.95 * len(a)) - 1],
        maximum=a[-1],
    )


def controls(file):
    # This independent check is specific to the fixture walls, in the first sensor frame.
    pts, meta = source(file, Pose())
    result = {}
    for i, (left, right) in enumerate(((-5.0, 6.0), (-4.0, 6.5))):
        planes = []
        for ref in (left, right):
            a = [
                q[i]
                for q in pts
                if abs(q[i] - ref) < 0.25 and -2.5 < q[1 - i] < 4.5 and -0.6 < q[2] < 2.0
            ]
            need(len(a) >= 40, "too few samples on a reference wall")
            planes.append(dict(median=statistics.median(a), count=len(a), reference=ref))
        span = planes[1]["median"] - planes[0]["median"]
        result["xy"[i]] = dict(
            planes=planes, span_m=span, target_m=right - left, error_m=span - (right - left)
        )
    return dict(walls=result, points=len(pts), map_sha256=meta["source_sha256"])


def grade(estimate, truth, out, *, lag_ns=1_000_000_000, map_pcd=None):
    lag = nanoseconds(lag_ns)
    need(lag > 0, "positive lag needed")
    actual, ref = poses(estimate), poses(truth)
    need(
        len(actual) == len(ref) and all(a[0] == r[0] for a, r in zip(actual, ref)),
        "exact same ordered timestamps required",
    )
    need(not Path(estimate).samefile(truth), "use an independent reference file")
    index = {row[0]: i for i, row in enumerate(ref)}
    rows = []
    for x, y in zip(actual, ref):
        a, b = error(y, x)
        k = index.get(x[0] - lag)
        c, d = (None, None) if k is None else error(relative(ref[k], y), relative(actual[k], x))
        rows.append(dict(time_ns=x[0], ape_m=a, ape_deg=b, rpe_m=c, rpe_deg=d))
    metrics = {f: summary(r[f] for r in rows if r[f] is not None) for f in list(rows[0])[1:]}
    report = dict(
        schema="sr18.trajectory/1",
        frame="common reference, no alignment, world_from_sensor",
        pairing="strict timestamps in nanoseconds, no interpolation",
        lag_ns=lag,
        frames=len(actual),
        duration_ns=ref[-1][0] - ref[0][0],
        estimate_sha256=digest(estimate),
        reference_sha256=digest(truth),
        reference_independence="caller must verify",
        metrics=metrics,
        start_to_end_m=math.dist(actual[0][1], actual[-1][1]),
        endpoint_relative_error_m=error(relative(ref[0], ref[-1]), relative(actual[0], actual[-1]))[
            0
        ],
        controls=controls(map_pcd) if map_pcd is not None else None,
    )
    with fresh(out) as d:
        csv_out(d / "residuals.csv", rows[0].keys(), rows)
        dump(d / "score.json", report)
    return report

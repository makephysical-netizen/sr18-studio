"""Stationary checks and signed single-axis motion comparisons in a named local frame."""

import math
from bisect import bisect_left
from statistics import fmean
from .common import csv_in, csv_out, digest, dump, fresh, nanoseconds, need, number
from .exchange import Pose, apply
from .trajectory import summary

IMU = ("time_ns", "ax", "ay", "az", "wx", "wy", "wz")
MARKS = ("start_ns", "end_ns", "axis", "reference_deg", "split")
AXES = "xyz"
STEP_NS = 5_000_000


def series(file, rotation):
    matrix = Pose(rpy=rotation).matrix
    times = []
    acc = []
    rates = []
    for row in csv_in(file, IMU, 500000):
        t = nanoseconds(row["time_ns"])
        need(not times or t > times[-1], "IMU timestamps must strictly increase")
        times.append(t)
        acc.append(apply(matrix, [number(row[k], limit=500.0) for k in IMU[1:4]]))
        rates.append(apply(matrix, [number(row[k], limit=50.0) for k in IMU[4:]]))
    need(len(times) >= 10, "too few IMU samples")
    return times, acc, rates


def window(values):
    return [fmean(a) for a in zip(*values)]


def integrate(times, rates):
    sums = [[0.0] * 3]
    for i in range(1, len(times)):
        dt = (times[i] - times[i - 1]) * 1e-9
        sums.append([a + 0.5 * (b + c) * dt for a, b, c in zip(sums[-1], rates[i], rates[i - 1])])

    def at(t):
        k = bisect_left(times, t)
        if k < len(times) and t == times[k]:
            return sums[k]
        need(k > 0 and k < len(times), "motion window outside recorded time")
        alpha = (t - times[k - 1]) / (times[k] - times[k - 1])
        dt = (t - times[k - 1]) * 1e-9
        return [
            v + dt * (a + 0.5 * alpha * (b - a))
            for v, a, b in zip(sums[k - 1], rates[k - 1], rates[k])
        ]

    return at


def load_marks(file, lo, hi):
    events = []
    for row in csv_in(file, MARKS, 256):
        start, end = map(nanoseconds, (row["start_ns"], row["end_ns"]))
        need(
            lo <= start < end <= hi and (not events or start >= events[-1][1]),
            "ordered, non-overlapping reference windows required",
        )
        axis = row["axis"]
        split = row["split"]
        angle = number(row["reference_deg"], limit=150)
        need(
            axis in tuple(AXES) and split in ("fit", "holdout") and abs(angle) >= 1.0,
            "use signed single-axis changes and a separate holdout",
        )
        events.append((start, end, axis, angle, split))
    need(events and any(x[-1] == "fit" for x in events), "no fit events")
    return events


def compare(imu, out, marks=None, rotation=(0, 0, 0), max_gap_ms=12.0, search_ms=40):
    """Offsets are added to reference times to locate the matching IMU readings."""
    t, a, g = series(imu, rotation)
    gap = number(max_gap_ms, limit=200)
    need(gap > 0 and type(search_ms) == int and 1 <= search_ms <= 100, "invalid time bounds")
    intervals = [j - i for i, j in zip(t, t[1:])]
    breaks = sum(dt > gap * 1e6 for dt in intervals)
    start = bisect_left(t, t[0] + 500_000_000)
    need(start >= 10 and t[-1] >= t[0] + 500_000_000, "begin with at least 0.5 s of rest")
    bias = window(g[:start])
    gravity = window(a[:start])
    settled = (
        9.2 <= math.hypot(*gravity) <= 10.4 and max(map(lambda r: math.hypot(*r), g[:start])) < 0.08
    )
    adjusted = [tuple(v - m for v, m in zip(row, bias)) for row in g]
    report = dict(
        schema="sr18.motion/1",
        samples=len(t),
        imu_sha256=digest(imu),
        duration_ns=t[-1] - t[0],
        imu_to_reference_rpy_deg=list(map(float, rotation)),
        bias_rad_s=bias,
        initial_acceleration_m_s2=gravity,
        gravity_norm_m_s2=math.hypot(*gravity),
        rest_consistent=settled,
        interval_ns=summary(intervals),
        gap_threshold_ms=gap,
        gaps=breaks,
        excited_fraction=sum(math.hypot(*r) > 0.1 for r in adjusted) / len(t),
        timing=None,
        physical_axes_verified=False,
        translation_observed=False,
        absolute_clock_sync=False,
    )
    reasons = []
    if not settled:
        reasons.append("rest_not_confirmed")
    if breaks:
        reasons.append("sample_gap")
    if marks is None:
        reasons.append("no_independent_markers")
    if report["excited_fraction"] < 0.01:
        reasons.append("insufficient_motion")
    scored = []
    loss = []
    if marks is not None:
        report["markers_sha256"] = digest(marks)
        bound = search_ms * 1_000_000
        events = load_marks(marks, t[0] + 500_000_000 + bound, t[-1] - bound)
        for split in ("fit", "holdout"):
            actual = {(axis, angle > 0) for _, _, axis, angle, s in events if s == split}
            if len(actual) != 6:
                reasons.append("need_both_signs_on_each_axis_" + split)
    if not reasons:
        at = integrate(t, adjusted)

        def calc(event, ms):
            start, end, axis, deg, split = event
            d = ms * 1_000_000
            v = [math.degrees(y - x) for x, y in zip(at(start + d), at(end + d))]
            expected = [0.0] * 3
            expected[AXES.index(axis)] = deg
            return dict(
                start_ns=start,
                end_ns=end,
                axis=axis,
                split=split,
                reference_deg=deg,
                measured_deg=v[AXES.index(axis)],
                error_deg=math.dist(v, expected),
                sign_ok=v[AXES.index(axis)] * deg > 0,
            )

        fit = [e for e in events if e[-1] == "fit"]
        for ms in range(-search_ms, search_ms + 1):
            score = summary(calc(e, ms)["error_deg"] for e in fit)["rmse"]
            loss.append(dict(offset_ms=ms, fit_rmse_deg=score))
        best = min(loss, key=lambda row: row["fit_rmse_deg"])
        ms = best["offset_ms"]
        if abs(ms) == search_ms:
            reasons.append("search_boundary")
        competing = [row["fit_rmse_deg"] for row in loss if abs(row["offset_ms"] - ms) >= 5]
        if not competing or min(competing) - best["fit_rmse_deg"] < 0.01:
            reasons.append("time_offset_unresolved")
        scored = [calc(e, ms) for e in events]
        held = summary(e["error_deg"] for e in scored if e["split"] == "holdout")
        if not all(r["sign_ok"] for r in scored):
            reasons.append("wrong_sign")
        if held["maximum"] > 1.0:
            reasons.append("holdout_error_above_one_degree")
        report["timing"] = dict(
            convention="imu_time = reference_time + offset",
            candidate_offset_ms=ms,
            accepted_offset_ms=None if reasons else ms,
            resolution_ms=1,
            fit_rmse_deg=best["fit_rmse_deg"],
            holdout_vector_error_deg=held,
            excitation_method="single-axis gyro integration, no translation estimation",
        )
    report.update(limitations=reasons, usable_comparison=not reasons)
    with fresh(out) as d:
        csv_out(
            d / "trace.csv",
            IMU,
            (dict(zip(IMU, [stamp, *acc, *rate])) for stamp, acc, rate in zip(t, a, g)),
        )
        for label, rows in (("residuals", scored), ("offsets", loss)):
            if rows:
                csv_out(d / (label + ".csv"), rows[0].keys(), rows)
        dump(d / "report.json", report)
    return report


def fixture(out):
    """Known smooth rotations. Independent reference is an analytic integral, never measured IMU."""
    dt = STEP_NS
    shift = 15_000_000
    specs = [
        (i, AXES.index(k), sgn, "fit" if i < 6 else "holdout")
        for i, (k, sgn) in enumerate([(axis, s) for axis in "xyzzyx" for s in (1.0, -1.0)])
    ]

    # Continuous angular rate, sin-squared over 0.8 s. Unequal window ends expose delay.
    def integral(s):
        return 0.5 * s - 0.8 / (4 * math.pi) * math.sin(2 * math.pi * s / 0.8)

    rate = [0.8, 1.0, 0.7]

    def sample(ns):
        v = [0.002, -0.001, 0.003]
        a = [0.0, 0.0, 9.80665]
        for i, j, sign, _ in specs:
            s = (ns - shift - (i + 1) * 1_000_000_000) * 1e-9
            if 0 <= s <= 0.8:
                v[j] += sign * rate[j] * math.sin(math.pi * s / 0.8) ** 2
                break
        # The acceleration channel is a constant rest control in this rate-only exercise.
        return dict(zip(IMU, [ns, *a, *v]))

    rows = []
    for i, j, sign, split in specs:
        start = (i + 1) * 1_000_000_000
        value = math.degrees(sign * rate[j] * (integral(0.47) - integral(0.07)))
        rows.append(
            dict(zip(MARKS, [start + 70_000_000, start + 470_000_000, AXES[j], value, split]))
        )
    with fresh(out) as d:
        csv_out(d / "imu.csv", IMU, (sample(k * dt) for k in range(2801)))
        csv_out(d / "markers.csv", MARKS, rows)
        dump(
            d / "expected.json",
            dict(
                synthetic=True,
                offset_ms=15,
                constant_acceleration_channel=True,
                marker_count=12,
                physical_axes_verified=False,
            ),
        )

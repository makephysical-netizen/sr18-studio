"""Circle sections of already isolated, vertical stems in a local metre frame."""

import math
from collections import defaultdict
from .common import csv_in, csv_out, digest, dump, fresh, name, need, number
from .trajectory import summary

INPUT = ("tree", "x_m", "y_m", "z_m")
TRUTH = ("tree", "section_z_m", "tape_diameter_m", "range_m")
FIELDS = (
    "tree",
    "range_m",
    "section_z_m",
    "n",
    "coverage_deg",
    "rms_m",
    "status",
    "x_m",
    "y_m",
    "diameter_m",
    "tape_diameter_m",
    "error_m",
)


def fit(points):
    """Centred algebraic fit. Require coverage and radial residuals before reporting."""
    n = len(points)
    if n < 12:
        return dict(status="too_few")
    cx, cy = (math.fsum(coord) / n for coord in zip(*points))
    rows = [(x - cx, y - cy) for x, y in points]
    xx = math.fsum(x * x for x, y in rows)
    yy = math.fsum(y * y for x, y in rows)
    xy = math.fsum(x * y for x, y in rows)
    det = xx * yy - xy * xy
    if det <= max((xx + yy) ** 2 * 1e-6, 1e-18):
        return dict(status="degenerate")
    ax = 0.5 * math.fsum(x * (x * x + y * y) for x, y in rows)
    ay = 0.5 * math.fsum(y * (x * x + y * y) for x, y in rows)
    u = cx + (yy * ax - xy * ay) / det
    v = cy + (xx * ay - xy * ax) / det
    distances = [math.hypot(x - u, y - v) for x, y in points]
    radius = math.fsum(distances) / n
    angles = sorted(math.degrees(math.atan2(y - v, x - u)) for x, y in points)
    coverage = 360.0 - max(b - a for a, b in zip(angles, angles[1:] + [360.0 + angles[0]]))
    rms = math.sqrt(math.fsum((d - radius) ** 2 for d in distances) / n)
    diag = dict(coverage_deg=coverage, rms_m=rms)
    if radius < 0.02 or radius > 1.0:
        return dict(status="radius_out_of_exercise", **diag)
    sectors = {int((a + 180) % 360 // 15) for a in angles}
    if coverage < 150.0 or len(sectors) < 10:
        return dict(status="short_arc", **diag)
    if rms > min(0.008, 0.05 * radius):
        return dict(status="high_residual", **diag)
    return dict(status="fit", x_m=u, y_m=v, diameter_m=2 * radius, **diag)


def analyze(points, references, out, half_band=0.025):
    half_band = number(half_band)
    need(0.001 <= half_band <= 0.1, "choose a section half-width from 1 to 100 mm")
    sections = {}
    data = defaultdict(list)
    taken = []
    for r in csv_in(references, TRUTH, 10000):
        code = name(r["tree"])
        need(code not in sections, "duplicate stem reference")
        ref = number(r["tape_diameter_m"])
        distance = number(r["range_m"])
        need(ref > 0 and distance > 0, "tape and range must be positive")
        sections[code] = (number(r["section_z_m"]), ref, distance)
    need(sections, "reference table is empty")
    for r in csv_in(points, INPUT, 250000):
        code = name(r["tree"])
        need(code in sections, "unknown stem ID")
        x, y, z = [number(r[k]) for k in INPUT[1:]]
        if abs(z - sections[code][0]) <= half_band:
            data[code].append((x, y))
            taken.append(dict(zip(INPUT, [code, x, y, z])))
    rows = []
    buckets = defaultdict(list)
    for code, (height, ref, dist) in sorted(sections.items()):
        unique = sorted(set(data[code]))
        values = fit(unique)
        if values["status"] == "fit":
            values["error_m"] = values["diameter_m"] - ref
        row = dict(
            tree=code,
            range_m=dist,
            section_z_m=height,
            n=len(unique),
            tape_diameter_m=ref,
            **values,
        )
        rows.append(row)
        buckets[
            "under_3_m" if dist < 3 else "3_to_under_6_m" if dist < 6 else "6_m_and_over"
        ].append(row)
    reject = sum(r["status"] != "fit" for r in rows)
    result = dict(
        schema="sr18.sections/1",
        stems=len(rows),
        accepted=len(rows) - reject,
        refused=reject,
        refusal_fraction=reject / len(rows),
        band_half_width_m=half_band,
        points_sha256=digest(points),
        reference_sha256=digest(references),
        groups={},
        note="Pre-segmented upright stems only. The reference height and tape value come from the caller.",
    )
    for k, group in buckets.items():
        errors = [abs(row["error_m"]) for row in group if row["status"] == "fit"]
        result["groups"][k] = dict(
            stems=len(group),
            refused=len(group) - len(errors),
            absolute_error_m=summary(errors) if errors else None,
        )
    with fresh(out) as d:
        # Keep full precision for scoring. Stable review columns avoid platform-dependent last digits.
        def presented(item):
            if type(item) is not float:
                return item
            formatted = round(item, 9)
            return formatted if formatted else 0.0

        csv_out(
            d / "measurements.csv",
            FIELDS,
            ({k: presented(v) for k, v in row.items()} for row in rows),
        )
        csv_out(d / "section_points.csv", INPUT, taken)
        dump(d / "report.json", result)
    return result


def fixture(out):
    refs = []
    rows = []
    for i, (diameter, n, arc, warp) in enumerate(
        (
            (0.30, 49, 240, 0.0),
            (0.44, 42, 180, 0.001),
            (0.2, 30, 60, 0.0),
            (0.18, 6, 240, 0.0),
            (0.35, 53, 330, 0.025),
            (0.25, 0, 0, 0.0),
        )
    ):
        code = "T" + str(i + 1)
        refs.append(dict(zip(TRUTH, [code, 1.3, diameter, 1.5 + i * 1.2])))
        for j in range(n):
            a = math.radians(-arc / 2 + arc * j / (n - 1))
            r = 0.5 * diameter + warp * math.cos(3 * a)
            rows.append(
                dict(
                    zip(
                        INPUT,
                        [
                            code,
                            1.5 + i * 1.2 + r * math.cos(a),
                            r * math.sin(a),
                            1.3 + (j % 3 - 1) * 0.01,
                        ],
                    )
                )
            )
        rows.append(dict(zip(INPUT, [code, 1.0, 1.0, 1.8])))
    with fresh(out) as d:
        csv_out(d / "points.csv", INPUT, rows)
        csv_out(d / "tape.csv", TRUTH, refs)
        dump(
            d / "expected.json",
            dict(synthetic=True, accepted=["T1", "T2"], refused=["T3", "T4", "T5", "T6"]),
        )

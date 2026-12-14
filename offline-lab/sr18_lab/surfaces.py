"""Two registered local surfaces, conservative height differences and 2.5D volume."""

import math
from collections import Counter
from .common import csv_out, dump, fresh, need, number, digest
from .exchange import Pose, source, package, write_las, write_ply

FIELDS = (
    "column",
    "row",
    "xmin_m",
    "ymin_m",
    "step_m",
    "count_a",
    "count_b",
    "mean_a_m",
    "mean_b_m",
    "spread_a_m",
    "spread_b_m",
    "delta_m",
    "status",
    "decision",
)


def index(x, lo, h):
    # Snap round-off near grid seams. Half-open cells assign the seam to the upper cell.
    q = (x - lo) / h
    return round(q) if abs(q - round(q)) <= max(1e-11, 8 * math.ulp(q)) else math.floor(q)


def cells_for(points, x, y, nx, ny, h):
    blocks = {}
    outside = 0
    for px, py, pz in points:
        need(all(math.isfinite(v) for v in (px, py, pz)), "non-finite point")
        i = index(px, x, h)
        j = index(py, y, h)
        if not (0 <= i < nx and 0 <= j < ny):
            outside += 1
            continue
        blocks.setdefault((i, j), []).append(pz)
    return {k: (len(v), math.fsum(v) / len(v), max(v) - min(v)) for k, v in blocks.items()}, outside


def compare(a, b, bounds, step, spread, noise, registered=False, single_surface=False):
    """Positive changes are above the reference. No filling or extrapolation."""
    need(len(bounds) == 4, "give xmin ymin xmax ymax")
    x, y, X, Y = (number(v) for v in bounds)
    h = number(step)
    limit = number(spread)
    floor = number(noise)
    need(
        h >= 1e-5 and limit >= 0 and floor >= 0 and X > x and Y > y,
        "invalid grid, tolerance or extent",
    )
    nx, ny = round((X - x) / h), round((Y - y) / h)
    need(
        nx > 0
        and ny > 0
        and nx * ny <= 250000
        and abs((X - x) / h - nx) <= 1e-8
        and abs((Y - y) / h - ny) <= 1e-8,
        "choose whole cells and no more than 250000 cells",
    )
    need(
        type(registered) == bool and type(single_surface) == bool,
        "explicit boolean declarations required",
    )
    first, out_a = cells_for(a, x, y, nx, ny, h)
    second, out_b = cells_for(b, x, y, nx, ny, h)
    rows = []
    for j in range(ny):
        for i in range(nx):
            av, am, ar = first.get((i, j), (0, None, None))
            bv, bm, br = second.get((i, j), (0, None, None))
            if not (av or bv):
                state = "neither"
            elif not av:
                state = "missing_base"
            elif not bv:
                state = "missing_current"
            elif ar > limit or br > limit:
                state = "vertical_spread"
            else:
                state = "paired"
            dz = bm - am if state == "paired" else None
            if dz is None or not registered:
                result = "unknown"
            elif abs(dz) <= floor:
                result = "unresolved"
            else:
                result = "rise" if dz > 0 else "fall"
            rows.append(
                dict(
                    zip(
                        FIELDS,
                        (i, j, x + i * h, y + j * h, h, av, bv, am, bm, ar, br, dz, state, result),
                    )
                )
            )
    summary = Counter(q["status"] for q in rows)
    reasons = []
    if not registered:
        reasons.append("registration_unconfirmed")
    if not single_surface:
        reasons.append("single_surface_unconfirmed")
    if summary["vertical_spread"]:
        reasons.append("vertical_spread")
    if summary["paired"] + summary["vertical_spread"] != nx * ny:
        reasons.append("missing_coverage")
    diffs = [q["delta_m"] for q in rows if q["delta_m"] is not None]
    raised = h * h * math.fsum(max(0, d) for d in diffs)
    lowered = h * h * math.fsum(max(0, -d) for d in diffs)
    union = nx * ny
    result = dict(
        schema="sr18.surfaces/1",
        bounds_m=[x, y, X, Y],
        step_m=h,
        columns=nx,
        rows=ny,
        cells=union,
        grid="half-open, X columns, Y rows, origin lower left",
        area_m2=h * h * union,
        paired_fraction=summary["paired"] / union,
        status=dict(summary),
        ignored_outside=dict(base=out_a, current=out_b),
        maximum_within_cell_spread_m=limit,
        change_threshold_m=floor,
        change=dict(Counter(q["decision"] for q in rows)),
        registered=registered,
        single_surface=single_surface,
        registration_verified_by_tool=False,
        refused=reasons,
        volume_m3=None if reasons else dict(added=raised, removed=lowered, net=raised - lowered),
        support_area_m2=h * h * summary["paired"],
        note="Arithmetic cell means. No gap filling. Reported volume is not a precision guarantee.",
    )
    return rows, result


LOCAL_METRES = Pose()


def export(
    a,
    b,
    out,
    *,
    bounds,
    step,
    spread,
    noise,
    registered=False,
    single_surface=False,
    pose_a=LOCAL_METRES,
    pose_b=LOCAL_METRES,
):
    pa, ma = source(a, pose_a)
    pb, mb = source(b, pose_b)
    rows, r = compare(pa, pb, bounds, step, spread, noise, registered, single_surface)
    r.update(base=ma, current=mb)
    with fresh(out) as d:
        csv_out(d / "grid.csv", FIELDS, rows)
        package(d / "coverage.gpkg", cells=rows)
        write_ply(d / "base.ply", pa)
        write_ply(d / "current.ply", pb)
        r["local_las"] = {
            k: write_las(d / (k + ".las"), pts) for k, pts in [("base", pa), ("current", pb)]
        }
        r["files"] = {q.name: digest(q) for q in sorted(d.iterdir())}
        dump(d / "report.json", r)
    return r


def fixture(out):
    """One metre-valued, axis-aligned box with a 2 m x 2 m footprint and a 0.75 m rise."""
    rows = []
    for j in range(24):
        for i in range(32):
            x, y = (i + 0.5) / 8, (j + 0.5) / 8
            z = 0.75 if 1 <= x < 3 and 0.5 <= y < 2.5 else 0.0
            rows.append((x, y, z))
    with fresh(out) as d:
        for file, data in (
            ("base", ((x, y, 0.0) for x, y, z in rows)),
            ("current", rows),
            ("occluded", [(x, y, z) for x, y, z in rows if not (1 <= x < 1.5 and 1 <= y < 1.5)]),
            ("layers", [*rows, (1.03, 1.05, 0.0)]),
            ("moved", [(x, y, 0.03 if x < 2 else -0.01) for x, y, z in rows]),
            ("repeat", [(x, y, 0.001 * ((i % 5) - 2)) for i, (x, y, z) in enumerate(rows)]),
        ):
            csv_out(d / (file + ".csv"), ("x", "y", "z"), (dict(x=x, y=y, z=z) for x, y, z in data))
        dump(
            d / "reference.json",
            dict(
                kind="synthetic",
                bounds_m=[0, 0, 4, 3],
                volume_m3=3.0,
                steps_m=[0.25, 0.5],
                spread_m=0.02,
                noise_m=0.005,
                crs=None,
                frame="same local Cartesian metres in both scans",
            ),
        )

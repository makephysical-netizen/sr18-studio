"""Validate an existing pinhole transform on independent observations. Never fit on holdouts."""

import math
from .common import csv_in, csv_out, dump, digest, fresh, json_in, name, nanoseconds, need, number
from .trajectory import summary

FIELDS = (
    "frame",
    "point",
    "split",
    "scene",
    "lidar_ns",
    "camera_ns",
    "x_m",
    "y_m",
    "z_m",
    "u_px",
    "v_px",
)
OUT = (
    "frame",
    "point",
    "split",
    "scene",
    "delta_ns",
    "in_view",
    "reason",
    "projected_u",
    "projected_v",
    "error_px",
)
K = ("fx", "fy", "cx", "cy")


def calibration(p):
    c = json_in(p)
    need(
        c["model"] == "rectified_pinhole"
        and c["direction"] == "camera_from_lidar"
        and c["units"] == "m",
        "expected a rectified pinhole model, metres and camera_from_lidar",
    )
    dims = c["size_px"]
    need(
        len(dims) == 2 and all(type(n) == int and 1 <= n <= 16384 for n in dims),
        "invalid image size",
    )
    k = [number(c[key], key) for key in K]
    need(min(k[:2]) > 0 and all(0 <= x < n for x, n in zip(k[2:], dims)), "invalid intrinsics")
    matrix = [[number(v, limit=1.0001) for v in a] for a in c["rotation"]]
    translation = [number(v, limit=100.0) for v in c["translation_m"]]
    need(
        len(matrix) == len(translation) == 3 and all(len(row) == 3 for row in matrix),
        "expected a 3x3 rotation and XYZ translation",
    )
    for i, u in enumerate(matrix):
        for j, v in enumerate(matrix):
            need(abs(sum(a * b for a, b in zip(u, v)) - (i == j)) < 1e-6, "non-orthogonal rotation")
    a, b, d = matrix
    cross = [a[(i + 1) % 3] * b[(i + 2) % 3] - a[(i + 2) % 3] * b[(i + 1) % 3] for i in range(3)]
    need(math.dist(cross, d) < 1e-6, "reflection is not a rigid camera rotation")
    offset = c["camera_minus_lidar_ns"]
    need(type(offset) == int and abs(offset) <= 10**12, "integer offset required in ns")
    return dims, k, matrix, translation, offset


def check(infile, config, out, *, time_ms=3.0, pixels=2.0):
    (w, h), (fx, fy, cx, cy), rotation, t, offset = calibration(config)
    ns = number(time_ms, limit=500.0) * 1e6
    px = number(pixels, limit=1000.0)
    need(ns >= 0 and px > 0, "invalid tolerances")
    seen = set()
    frames = {}
    pairs = {}
    rows = []
    overlay = []
    errors = []
    groups = {a + "_" + b: [] for a in ("reference", "holdout") for b in ("static", "moving")}
    for r in csv_in(infile, FIELDS, 100000):
        f = name(r["frame"])
        key = (f, name(r["point"]))
        need(key not in seen, "duplicate point in frame")
        seen.add(key)
        split = r["split"]
        scene = r["scene"]
        need(
            split in ("reference", "holdout") and scene in ("static", "moving"),
            "unknown split or scene",
        )
        src = nanoseconds(r["lidar_ns"])
        target = nanoseconds(r["camera_ns"])
        item = (src, target, split, scene)
        need(frames.setdefault(f, item) == item, "inconsistent frame timestamps or split")
        for kind, stamp in enumerate((src, target)):
            need(
                pairs.setdefault((kind, stamp), f) == f, "a timestamp has been reused in two frames"
            )
        delta = target - src - offset
        xyz = [number(r[axis + "_m"]) for axis in "xyz"]
        x, y, z = [sum(a * b for a, b in zip(row, xyz)) + s for row, s in zip(rotation, t)]
        missing = r["u_px"] == r["v_px"] == ""
        if not missing:
            u, v = [number(r[i + "_px"]) for i in "uv"]
            need(0 <= u < w and 0 <= v < h, "reference outside image")
        U, V = (fx * x / z + cx, fy * y / z + cy) if z > 1e-6 else (None, None)
        visible = U is not None and 0 <= U < w and 0 <= V < h
        err = None
        if abs(delta) > ns:
            reason = "time_mismatch"
        elif visible and not missing:
            err = math.hypot(u - U, v - V)
            groups[split + "_" + scene].append(err)
            reason = "ok" if err <= px else "pixel_residual"
            if len(overlay) < 5000:
                overlay.append(
                    f'<line x1="{u}" y1="{v}" x2="{U}" y2="{V}" stroke="#ff9657"/><circle cx="{u}" cy="{v}" r="5" fill="none" stroke="#ffffff"/><circle cx="{U}" cy="{V}" r="2" fill="#34e4cb"/>'
                )
        elif not visible and missing:
            reason = "outside_overlap"
        else:
            reason = "overlap_mismatch"
        if reason not in ("ok", "outside_overlap"):
            errors.append(reason)
        rows.append(dict(zip(OUT, [*key, split, scene, delta, int(visible), reason, U, V, err])))
    need(frames, "no observations")
    seq = sorted(frames.values())
    if any(a[1] >= b[1] for a, b in zip(seq, seq[1:])):
        errors.append("frame_order")
    for k, values in groups.items():
        if len(values) < 3:
            errors.append("insufficient_" + k)
    result = dict(
        schema="sr18.projection/1",
        points=len(rows),
        frames=len(frames),
        matched=sum(len(a) for a in groups.values()),
        source_sha256=digest(infile),
        calibration_sha256=digest(config),
        limits=dict(max_residual_px=px, max_time_ns=ns),
        residual_px={k: summary(a) if a else None for k, a in groups.items()},
        accepted=not errors,
        issues={k: errors.count(k) for k in sorted(set(errors))},
        note="Residual check only. No intrinsics, extrinsics or timing parameters were fitted.",
    )
    with fresh(out) as d:
        csv_out(d / "mask.csv", OUT, rows)
        (d / "overlay.svg").write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}"><title>Paired observations across frames (first 5000)</title><rect width="100%" height="100%" fill="#102334"/>'
            + "".join(overlay)
            + "</svg>",
            encoding="ascii",
        )
        dump(d / "report.json", result)
    return result


def fixture(out):
    rows = []
    for i in range(8):
        t = (i + 1) * 100_000_000
        scene = "static" if i % 2 == 0 else "moving"
        for j in range(12):
            x = 2.0 + 0.1 * j if j != 11 else -1.0
            y = (j - 5) * 0.19 + (0.024 * i if i % 2 else 0.0)
            z = 0.3 * math.cos(j)
            uv = (
                [380 * (0.06 - y) / (0.02 + x) + 320, 385 * (0.04 - z) / (0.02 + x) + 240]
                if x > 0
                else ["", ""]
            )
            rows.append(
                dict(
                    zip(
                        FIELDS,
                        [
                            f"f{i}",
                            f"p{j}",
                            "reference" if i < 4 else "holdout",
                            scene,
                            t,
                            t + 8_000_000,
                            x,
                            y,
                            z,
                            *uv,
                        ],
                    )
                )
            )
    config = dict(
        model="rectified_pinhole",
        units="m",
        direction="camera_from_lidar",
        size_px=[640, 480],
        fx=380,
        fy=385,
        cx=320,
        cy=240,
        rotation=[[0, -1, 0], [0, 0, -1], [1, 0, 0]],
        translation_m=[0.06, 0.04, 0.02],
        camera_minus_lidar_ns=8_000_000,
        synthetic=True,
    )
    with fresh(out) as d:
        csv_out(d / "pairs.csv", FIELDS, rows)
        dump(d / "camera.json", config)

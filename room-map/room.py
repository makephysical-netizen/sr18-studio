"""Synthetic geometry and independent map checks. No ROS or sensor required."""

import math
import numpy as np

# The dimensions are an input to the generator and a reference for scoring.
# No wall coordinates or expected sizes are supplied to the estimator.
ROOM = (8.0, 6.0)
COLUMNS = ((-2.95, -2.58, 0.55, 0.96), (2.53, 2.89, -1.55, -0.90))
HEIGHT = 0.85
SECONDS = 16
CELL = 0.05
MAX_RANGE_ERROR = 1e-4


def require(ok, message):
    if not ok:
        raise ValueError(message)


def beams(hz):
    require(type(hz) is int and hz in (5, 10), "Choose 5 or 10 simulated Hz.")
    return 3000 // hz


def path(hz):
    count = SECONDS * hz
    beams(hz)
    for i in range(count + 1):
        u = 2 * math.pi * i / count
        yield 1.62 * math.sin(u), 0.78 * (1 - math.cos(u)), 0.32 * math.sin(2 * u)


def rays(position, yaw, count, plain=False):
    """Intersect horizontal unit rays with the room and two rectangular posts."""
    x, y = position
    w, h = (n / 2 for n in ROOM)
    require(-w < x < w and -h < y < h, "The viewpoint must be inside the room.")
    # Stay just inside each angular bin, including the bin near -pi.
    a = (np.arange(count) + 0.02) * (math.tau / count) - math.pi
    dx, dy = np.cos(a + yaw), np.sin(a + yaw)
    with np.errstate(divide="ignore"):
        tx = np.where(dx > 0, w - x, -w - x) / dx
        ty = np.where(dy > 0, h - y, -h - y) / dy
        tx, ty = np.abs(tx), np.abs(ty)
        hit = np.minimum(tx, ty)
        # Two alcoves in the positive X and Y walls. Their side edges keep
        # both measured faces inside the grid, away from its upper bounds.
        if not plain:
            east = y + tx * dy
            north = x + ty * dx
            side_e = np.where(dy > 0, (0.40 - y) / dy, (-0.40 - y) / dy)
            side_n = np.where(dx > 0, (-1.20 - x) / dx, (-2.00 - x) / dx)
            use_e = (dx > 0) & (tx < ty) & (east > -0.40) & (east < 0.40)
            use_n = (dy > 0) & (ty < tx) & (north > -2.00) & (north < -1.20)
            hit = np.where(use_e, np.minimum((w + 0.50 - x) / dx, side_e), hit)
            hit = np.where(use_n, np.minimum((h + 0.50 - y) / dy, side_n), hit)
        for left, right, low, high in COLUMNS:
            require(
                not (left <= x <= right and low <= y <= high), "Viewpoint in a post."
            )
            near = np.maximum(
                np.minimum((left - x) / dx, (right - x) / dx),
                np.minimum((low - y) / dy, (high - y) / dy),
            )
            far = np.minimum(
                np.maximum((left - x) / dx, (right - x) / dx),
                np.maximum((low - y) / dy, (high - y) / dy),
            )
            hit = np.where((near > 0) & (near <= far), np.minimum(near, hit), hit)
    require(np.all(np.isfinite(hit)) and np.all(hit > 0), "Invalid synthetic ray.")
    return a, hit


def cloud(pose, hz, plain=False):
    """Return little-endian XYZ rows (18 per angle) and reference planar ranges."""
    count = beams(hz)
    a, dist = rays(pose[:2], pose[2], count, plain)
    # Idealized elevations, not the calibration table of a physical sensor.
    tangents = np.tan(np.deg2rad(np.arange(-8, 27, 2)))
    require(len(tangents) == 18, "Unexpected beam layout.")
    with np.errstate(divide="ignore"):
        # The parallel ray at zero elevation meets a vertical wall.
        cap = np.where(tangents >= 0, (3.0 - HEIGHT) / tangents, -HEIGHT / tangents)
    r = np.minimum(dist[:, None], cap[None, :])
    points = np.stack(
        (np.cos(a)[:, None] * r, np.sin(a)[:, None] * r, r * tangents), axis=-1
    )
    return points.astype("<f4").reshape(-1, 3), dist


def check_scan(observed, reference):
    """Reject non-finite, shifted, shortened or geometrically inconsistent scans."""
    values = np.asarray(observed, dtype=float)
    target = np.asarray(reference, dtype=float)
    require(
        values.ndim == 1 and values.shape == target.shape and values.size in (300, 600),
        "Wrong number of angular bins.",
    )
    require(
        np.isfinite(values).all()
        and np.isfinite(target).all()
        and np.min(values) >= 0.2
        and np.max(values) <= 20,
        "Bad projected range.",
    )
    err = float(np.max(np.abs(values - target)))
    require(
        err < MAX_RANGE_ERROR, "Projected ranges disagree with the ray intersections."
    )
    return err


def extract_lines(occupied, axis):
    """Locate exactly two long parallel bands in the given direction."""
    # Count occupied sites over the other dimension. Scattered points and
    # short internal surfaces do not qualify as walls.
    mat = occupied if axis == 1 else occupied.T
    active = np.flatnonzero(mat.any(axis=0))
    require(active.size >= 30, "Too little two-dimensional wall coverage.")
    lo, hi = active[0], active[-1] + 1
    line_counts = mat[:, lo:hi].sum(axis=1)
    support = np.flatnonzero(line_counts >= 0.20 * (hi - lo))
    blocks = np.split(support, np.where(np.diff(support) > 3)[0] + 1)
    peaks = []
    for block in blocks:
        if not block.size:
            continue
        require(block[-1] - block[0] <= 5, "Wall band too broad or oblique.")
        band = mat[block[0] : block[-1] + 1, lo:hi].any(axis=0)
        if np.mean(band) < 0.60:
            continue
        require(
            np.mean(band[: len(band) // 4]) > 0.30
            and np.mean(band[-len(band) // 4 :]) > 0.30,
            "Wall endpoints not observed.",
        )
        centre = np.average(block.astype(float) + 0.5, weights=line_counts[block])
        peaks.append((float(centre), float(np.mean(band))))
    require(len(peaks) == 2, "Need two distinct long walls on each axis.")
    require(peaks[1][0] - peaks[0][0] >= 20, "Walls too close for this exercise.")
    return peaks


def measure(grid, resolution):
    """Measure centreline spacing in an aligned ROS OccupancyGrid without fitting to truth."""
    v = np.asarray(grid)
    require(
        v.ndim == 2 and 30 <= min(v.shape) and max(v.shape) <= 2048,
        "Invalid grid size.",
    )
    require(
        np.issubdtype(v.dtype, np.integer) and v.min() >= -1 and v.max() <= 100,
        "Use a ROS occupancy grid, not the exported image.",
    )
    require(
        isinstance(resolution, (int, float))
        and not isinstance(resolution, bool)
        and math.isfinite(resolution)
        and 0 < resolution <= 1,
        "Invalid grid scale.",
    )
    require((v == 0).mean() >= 0.15, "Insufficient observed free area.")
    occ = v >= 65
    x, y = (extract_lines(occ, k) for k in (0, 1))
    x0, x1 = (a[0] for a in x)
    y0, y1 = (b[0] for b in y)
    # A room must have observations throughout the interior.
    inner = v[
        math.ceil(y0) + 2 : math.floor(y1) - 2, math.ceil(x0) + 2 : math.floor(x1) - 2
    ]
    require((inner == 0).mean() >= 0.60, "Insufficient interior coverage.")

    # Independent endpoint check on the two faces without a recess. Withhold
    # a length if the centre row or column has a gap or does not reach both corners.
    def segment(line, first, last):
        indices = np.flatnonzero(line)
        if len(indices) < 2 or np.any(np.diff(indices) != 1):
            return None
        if max(abs(indices[0] + 0.5 - first), abs(indices[-1] + 0.5 - last)) > 1.0:
            return None
        return float(indices[-1] - indices[0]) * resolution

    lengths = [
        segment(occ[math.floor(y0), :], x0, x1),
        segment(occ[:, math.floor(x0)], y0, y1),
    ]
    return dict(
        lower_edge_lengths_m=lengths,
        spacing_m=[(x1 - x0) * resolution, (y1 - y0) * resolution],
        wall_support=[b[1] for b in x + y],
        grid_lines=[x0, x1, y0, y1],
        occupied=int(occ.sum()),
        free=int((v == 0).sum()),
        unknown=int((v == -1).sum()),
    )


def score(grid, resolution, target=ROOM):
    result = measure(grid, resolution)
    require(
        len(target) == 2 and all(math.isfinite(n) and n > 0 for n in target),
        "Provide two positive reference lengths.",
    )
    errors = [m - r for m, r in zip(result["spacing_m"], target)]
    edge_errors = [
        None if m is None else m - r
        for m, r in zip(result["lower_edge_lengths_m"], target)
    ]
    return dict(
        **result,
        lower_edge_errors_m=edge_errors,
        expected_m=list(target),
        signed_error_m=errors,
        tolerance_m=2 * CELL,
        passed=all(
            e is not None and abs(e) <= 2 * CELL + 1e-9 for e in errors + edge_errors
        ),
    )


def pgm(grid):
    """Conventional top-down PGM. Unknown cells remain grey."""
    ny, nx = grid.shape
    pixels = np.where(grid == -1, 205, np.where(grid >= 65, 0, 254))
    return f"P5\n{nx} {ny}\n255\n".encode("ascii") + pixels[::-1].astype("u1").tobytes()

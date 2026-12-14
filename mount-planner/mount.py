#!/usr/bin/env python3
"""A static LiDAR mounting study. All distances in metres, angles in degrees."""
import argparse
import csv
import hashlib
import io
import json
import math
import re
import statistics
import struct
import sys
from pathlib import Path

VERSION = "0.1.0"
EPS = 1e-9
RAD = math.pi / 180
FIELDS = ("ring", "channel", "elevation_deg", "ros_azimuth_offset_deg")
LIMIT = 32 * 1024 * 1024
LIMITS = {
    "x": (-20, 20), "y": (-20, 20), "z": (.01, 20),
    "roll": (-180, 180), "pitch": (-180, 180), "yaw": (-180, 180),
    "slope": (-40, 40), "near": (0, 50), "far": (.1, 200),
    "phase": (-180, 180), "bearing": (-180, 180), "front": (.05, 100),
    "width": (.005, 20), "depth": (.005, 20), "height": (.005, 20),
    "bottom": (0, 20), "tolerance": (.0001, 1)
}
BODY_LIMITS = {"x": (-100, 100), "y": (-100, 100), "z": (-20, 100),
               "length": (.001, 100), "width": (.001, 100),
               "height": (.001, 100), "yaw": (-180, 180)}
DEFAULT = dict(version=1, x=0., y=0., z=.45, roll=0., pitch=0., yaw=0.,
               slope=0., near=.15, far=12., columns=600, phase=0.,
               bearing=0., front=2.2, width=.4, depth=.3, height=.2,
               bottom=0., tolerance=.03, bodies=[], angles=None, inferred=False)
POST = dict(x=.32, y=0., z=.37, length=.08, width=.19, height=.30, yaw=0.)
DECK = dict(x=.03, y=0., z=.12, length=.58, width=.42, height=.24, yaw=0.)
PRESETS = {
    "upright": {},
    "tilted": {"pitch": 12.},
    "inverted": {"roll": 180.},
    "blocked": {"bodies": [POST]},
    "rover": {"z": .34, "pitch": 9., "front": .9, "height": .15,
              "bodies": [DECK]},
    "table": {"z": .32, "bottom": .71, "height": .065, "width": .85,
              "depth": .55, "front": 1.3},
    "slope": {"z": .46, "slope": 8., "pitch": 4., "height": .12,
              "width": .3, "front": 1.25, "bodies": [DECK]},
    "side": {"bearing": 90., "front": 1.2, "height": .52,
             "bodies": [dict(POST, x=.06, y=.36, width=.08, yaw=20.)]}
}


def preset(name="upright"):
    return json.loads(json.dumps({**DEFAULT, **PRESETS[name]}))


def number(x, key, limits):
    if (isinstance(x, bool) or not isinstance(x, (int, float)) or
            not limits[0] <= x <= limits[1] or not math.isfinite(x)):
        raise ValueError(f"{key} must be a number from {limits[0]} to {limits[1]}")
    return x


def profile(rows):
    if not isinstance(rows, list) or len(rows) != 18:
        raise ValueError("Expected 18 rows ordered by ring 0 to 17")
    last = -90.
    for i, row in enumerate(rows):
        if not isinstance(row, list) or len(row) != 4:
            raise ValueError("Expected four angle fields")
        ring, channel, el, off = row
        number(ring, "ring", (i, i))
        number(channel, "channel", (17-i, 17-i))
        number(el, "elevation", (-89.99, 89.99))
        number(off, "azimuth offset", (-180, 180))
        if el <= last:
            raise ValueError("Elevation must increase with ring")
        last = el
    return rows


def parse_angles(text):
    lines = [[x.strip() for x in row] for row in
             csv.reader(io.StringIO(text.lstrip("\ufeff")), strict=True)]
    if not lines or tuple(lines[0]) != FIELDS:
        raise ValueError("Use the angle template header")
    nums = []
    for row in lines[1:]:
        if not row or row == [""]:
            continue
        if any(not re.fullmatch(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[Ee][+-]?\d+)?", v, re.ASCII)
               for v in row):
            raise ValueError("Supply a number for each angle field")
        nums.append([float(v) for v in row])
    return profile(nums)


def grid(c):
    if c["angles"] is not None:
        return profile(c["angles"])
    return [[i, 17-i, -8 + i*48/17, 0] for i in range(18)]


def axes(angle):
    return math.cos(angle*RAD), math.sin(angle*RAD)


def check(c):
    if not isinstance(c, dict) or sorted(c) != sorted(DEFAULT):
        raise ValueError("Scene fields do not match version 1")
    number(c["version"], "version", (1, 1))
    for key, lim in LIMITS.items():
        number(c[key], key, lim)
    if c["columns"] not in (300, 600):
        raise ValueError("Choose 300 or 600 columns")
    if c["near"] >= c["far"]:
        raise ValueError("The far limit must exceed the near limit")
    if c["z"] <= c["x"]*math.tan(c["slope"]*RAD)+EPS:
        raise ValueError("The sensor origin must be above the ground plane")
    if not isinstance(c["bodies"], list) or len(c["bodies"]) > 12:
        raise ValueError("Use zero to twelve blockers")
    for b in c["bodies"]:
        if not isinstance(b, dict) or sorted(b) != sorted(BODY_LIMITS):
            raise ValueError("Check the blocker fields")
        for key, lim in BODY_LIMITS.items():
            number(b[key], "blocker "+key, lim)
        if inside(c, b):
            raise ValueError("A blocker contains or touches the sensor origin")
    grid(c)
    if not isinstance(c["inferred"], bool) or (c["inferred"] and c["angles"] is None):
        raise ValueError("An inferred profile requires a table")
    return c


def inside(c, b):
    a, s = axes(b["yaw"])
    x, y = c["x"]-b["x"], c["y"]-b["y"]
    return (abs(a*x+s*y) <= b["length"]/2+EPS and
            abs(a*y-s*x) <= b["width"]/2+EPS and
            abs(c["z"]-b["z"]) <= b["height"]/2+EPS)


def rotation(c):
    """Fixed-axis roll, pitch and yaw map sensor coordinates into the base."""
    a, b = axes(c["roll"])
    g, h = axes(c["pitch"])
    i, j = axes(c["yaw"])

    def unit(v):
        x, y, z = v
        y, z = a*y-b*z, b*y+a*z
        x, z = g*x+h*z, g*z-h*x
        return i*x-j*y, j*x+i*y, z
    return unit


def transform(c):
    r, p, y = (c[k]*RAD/2 for k in ("roll", "pitch", "yaw"))
    cr, sr, cp, sp, cy, sy = (math.cos(r), math.sin(r), math.cos(p),
                              math.sin(p), math.cos(y), math.sin(y))
    return dict(parent="base_link", child="sr18", xyz_m=[c[k] for k in "xyz"],
                xyzw=[sr*cp*cy-cr*sp*sy, cr*sp*cy+sr*cp*sy,
                      cr*cp*sy-sr*sp*cy, cr*cp*cy+sr*sp*sy])


def lattice(c):
    rot = rotation(check(c))
    for ring, _, el, offset in grid(c):
        h, z = axes(el)
        for k in range(int(c["columns"])):
            a, s = axes(c["phase"] + offset + 360*k/c["columns"])
            yield rot((a*h, s*h, z)), int(ring)


def intersect(ray, bounds):
    """Distance to the first nonnegative ray/box intersection, including edges."""
    enter, leave = 0., math.inf
    for d, (lo, hi) in zip(ray, bounds):
        if abs(d) < 1e-12:
            if lo > EPS or hi < -EPS:
                return math.inf
            continue
        a, b = lo/d, hi/d
        enter, leave = max(enter, min(a, b)), min(leave, max(a, b))
        if enter > leave + EPS:
            return math.inf
    return enter


def obstruction(c):
    walls = []
    for b in c["bodies"]:
        a, s = axes(b["yaw"])
        x, y = b["x"]-c["x"], b["y"]-c["y"]
        center = a*x+s*y, a*y-s*x, b["z"]-c["z"]
        bounds = [(v-b[k]/2, v+b[k]/2) for k, v in zip(("length", "width", "height"), center)]
        walls.append((a, s, bounds))
    slope = math.tan(c["slope"]*RAD)
    height = c["z"]-slope*c["x"]

    def test(ray):
        x, y, z = ray
        down = x*slope-z
        t = height/down if down > 1e-12 else math.inf
        why = "ground"
        for a, s, bounds in walls:
            candidate = intersect((a*x+s*y, a*y-s*x, z), bounds)
            if candidate <= t:
                t, why = candidate, "body"
        return t, why
    return test


def target(c, distance=None, bearing=None):
    front = c["front"] if distance is None else number(distance, "front", LIMITS["front"])
    a, s = axes(c["bearing"] if bearing is None else bearing)
    lo = (c["x"]+front*a)*math.tan(c["slope"]*RAD) + c["bottom"] - c["z"]
    box = ((front, front+c["depth"]), (-c["width"]/2, c["width"]/2),
           (lo, lo+c["height"]))

    def hit(ray):
        x, y, z = ray
        along = x*a+y*s
        if along <= 0:
            return math.inf, along
        return intersect((along, y*a-x*s, z), box), along
    return hit


def classify(c, entry, stop):
    if not math.isfinite(entry):
        return "miss"
    if stop[0] <= entry + EPS:
        return stop[1]
    if entry < c["near"]-EPS or entry > c["far"]+EPS:
        return "range"
    return "clear"


def prepare(c):
    stop = obstruction(check(c))
    return [(v, ring, stop(v)) for v, ring in lattice(c)]


def predict(c, distance=None, bearing=None, rays=None):
    """Test a single box. Counts refer to one modelled revolution."""
    if rays is None:
        rays = prepare(c)
    hit = target(c, distance, bearing)
    counts = dict(miss=0, body=0, ground=0, range=0, clear=0)
    rings = [0]*18
    for v, ring, stop in rays:
        category = classify(c, hit(v)[0], stop)
        counts[category] += 1
        if category == "clear":
            rings[ring] += 1
    return {**counts, "rings": rings, "support": len(rays)-counts["miss"]}


# Binary rows are little-endian. Reading only scalar fields keeps the parser small.
FORMATS = {"F4": "f", "F8": "d", "U1": "B", "U2": "H", "U4": "I", "U8": "Q",
           "I1": "b", "I2": "h", "I4": "i", "I8": "q"}
COLUMNS = {"x", "y", "z", "ring", "channel", "distance_cm", "azimuth_raw"}


def read_pcd(data):
    """Read one bounded, scalar PCD frame. No coordinate system is inferred."""
    if len(data) > LIMIT:
        raise ValueError("Choose a PCD under 32 MiB")
    f = io.BytesIO(data)
    hdr = {}
    while True:
        line = f.readline(8193)
        if not line or len(line) > 8192 or f.tell() > 65536 or not line.endswith(b"\n"):
            raise ValueError("Incomplete or oversized PCD header")
        line = line.decode("ascii").strip()
        if not line or line.startswith("#"):
            continue
        key, *args = line.split()
        if key in hdr or not args:
            raise ValueError("Ambiguous PCD header")
        hdr[key] = args
        if key == "DATA":
            break

    def natural(s):
        if not re.fullmatch(r"[0-9]{1,8}", s):
            raise ValueError("Invalid PCD header number")
        return int(s)

    def scalar(key):
        if len(hdr.get(key, [])) != 1:
            raise ValueError("Missing or invalid "+key)
        return natural(hdr[key][0])

    names = hdr.get("FIELDS", [])
    n = scalar("POINTS")
    if (not 1 <= n <= 200000 or n != scalar("WIDTH")*scalar("HEIGHT") or
            len(set(names)) != len(names) or len(names) > 48 or
            not {"x", "y", "z"} <= set(names) or
            any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k) for k in names)):
        raise ValueError("Check PCD dimensions and unique x, y, z fields")
    if ("COUNT" in hdr and hdr["COUNT"] != ["1"]*len(names)) or any(
            len(hdr.get(k, [])) != len(names) for k in ("SIZE", "TYPE")):
        raise ValueError("Only scalar fields with matching SIZE and TYPE are supported")
    fmt = [FORMATS.get(a+b) for a, b in zip(hdr["TYPE"], hdr["SIZE"])]
    if None in fmt:
        raise ValueError("Unknown PCD type")
    for name, ty in zip(names, hdr["TYPE"]):
        if name in ("x", "y", "z") and ty != "F":
            raise ValueError("XYZ must be floating-point metres")
    layout = struct.Struct("<"+"".join(fmt))
    if layout.size * n > LIMIT:
        raise ValueError("Decoded frame exceeds 32 MiB")
    keep = [(i, k) for i, k in enumerate(names) if k in COLUMNS]
    if hdr["DATA"] == ["binary"]:
        body = f.read()
        if len(body) != n*layout.size:
            raise ValueError("PCD binary length mismatch")
        for row in layout.iter_unpack(body):
            yield {k: row[i] for i, k in keep}
    elif hdr["DATA"] == ["ascii"]:
        count = 0
        for line in f:
            parts = line.decode("ascii").split()
            if not parts:
                continue
            count += 1
            if count > n or len(parts) != len(names) or len(line) > 8192:
                raise ValueError("Check PCD ASCII row length")
            values = []
            for v, ty in zip(parts, fmt):
                if "_" in v or len(v) > 64:
                    raise ValueError("Malformed ASCII value")
                values.append(float(v) if ty in "fd" else int(v))
            try:
                row = layout.unpack(layout.pack(*values))
            except (OverflowError, struct.error) as ex:
                raise ValueError("Value outside PCD scalar range") from ex
            yield {k: row[i] for i, k in keep}
        if count != n:
            raise ValueError("PCD ASCII length mismatch")
    else:
        raise ValueError("Use binary or ASCII PCD without compression")


def point(row, axes_name):
    x, y, z = (row[k] for k in "xyz")
    if axes_name == "sdk":
        x, y = y, -x
    elif axes_name != "ros":
        raise ValueError("Specify axes as sdk or ros")
    length = math.hypot(x, y, z)
    ring = row.get("ring")
    ch = row.get("channel")
    az = row.get("azimuth_raw")
    cm = row.get("distance_cm")
    for value, maximum in ((ring, 17), (ch, 17), (az, 36000), (cm, 65535)):
        if value is not None and not (0 <= value <= maximum and int(value) == value):
            return "invalid", None, None, None, None
    if ch is not None:
        if ring is not None and ring != 17-ch:
            return "invalid", None, None, None, None
        ring = 17-ch
    ring = None if ring is None else int(ring)
    if not math.isfinite(length) or length > 100000.:
        return "invalid", None, None, None, None
    if length == 0:
        return ("zero" if cm == 0 else ("unknown" if cm is None else "invalid"),
                None, 0., ring, az)
    if cm is not None and (cm == 0 or abs(cm*.01-length) > .011):
        return "invalid", None, None, None, None
    return "return", (x/length, y/length, z/length), length, ring, az


def angle_error(row, unit, az):
    elev = math.atan2(unit[2], math.hypot(*unit[:2]))/RAD
    direction = math.atan2(unit[1], unit[0])/RAD
    return max(abs(elev-row[2]), abs((direction+az*.01-row[3]+180) % 360-180))


def estimate(data, axes_name):
    """Reproduce one extended PCD's directions. This is not calibration."""
    buckets = [dict() for _ in range(18)]
    for row in read_pcd(data):
        kind, v, _, ring, az = point(row, axes_name)
        if kind == "invalid":
            raise ValueError("Invalid rows prevent angle estimation")
        if kind != "return":
            continue
        if ring is None or az is None:
            raise ValueError("Need an extended PCD with azimuth_raw and channel or ring")
        key = az % 36000
        elev = math.atan2(v[2], math.hypot(*v[:2]))/RAD
        offset = (math.atan2(v[1], v[0])/RAD+az*.01+180) % 360-180
        buckets[ring].setdefault(key, (elev, offset))
    table = []
    for ring, group in enumerate(buckets):
        if len(group) < 3:
            raise ValueError(f"Ring {ring} needs at least three distinct positive bearings")
        el, off = [statistics.median(col) for col in zip(*group.values())]
        if abs(off) > 45:
            raise ValueError("Encoder offset outside the estimate window. Check the input axes")
        table.append([ring, 17-ring, el, off])
    profile(table)
    for row in read_pcd(data):
        kind, v, _, ring, az = point(row, axes_name)
        if kind == "return" and angle_error(table[ring], v, az) > .05:
            raise ValueError("Directions vary within a ring. Supply a verified profile")
    return table


def profile_kind(c):
    if c["inferred"]:
        return "inferred_from_points"
    if c["angles"] is None or c["angles"] == grid(DEFAULT):
        return "illustrative"
    return "supplied"


def sector(v):
    # Bins are left-closed. Snap sub-nanodegree noise at the seam upward.
    return int((math.atan2(v[1], v[0])/RAD + 362.5 + 1e-9) % 360 / 5)


def observe(c, data, axes_name):
    """Compare stored directions against the fixture, independently of model spacing."""
    rot, stop, hit = rotation(check(c)), obstruction(c), target(c)
    stats = dict(rows=0, positive=0, zero=0, unknown=0, invalid=0, directed_zero=0,
                 checked=0, conflicts=0, on_path=0, no_return=0, short=0, long=0,
                 near_surface=0, blocked_path=0, front_count=0)
    table = grid(c)
    points = []
    raw_columns = set()
    checked = [set() for _ in range(18)]
    bad = set()
    worst = 0.
    sectors = [[0, 0] for _ in range(72)]
    for row in read_pcd(data):
        stats["rows"] += 1
        kind, v, length, ring, az = point(row, axes_name)
        stats["positive" if kind == "return" else kind] += 1
        if kind in ("unknown", "invalid"):
            continue
        points.append((v, length, ring, az))
        if ring is not None and az is not None:
            raw_columns.add(az % 36000)
            if v is not None and c["angles"] is not None:
                err = angle_error(table[ring], v, az)
                stats["checked"] += 1
                checked[ring].add(az % 36000)
                worst = max(worst, err)
                if err > .05:
                    bad.add(ring)
                    stats["conflicts"] += 1
    diffs = []
    fronts = []
    for v, length, ring, az in points:
        if v is None:
            if (az is None or ring is None or len(checked[ring]) < 3 or bad):
                continue
            _, _, el, offset = table[ring]
            h, z = axes(el)
            a, s = axes(offset-az*.01)
            v = (a*h, s*h, z)
            stats["directed_zero"] += 1
        v = rot(v)
        if math.hypot(*v[:2]) > 1e-12:
            sectors[sector(v)][int(length == 0)] += 1
        if bad:
            continue
        entry, along = hit(v)
        category = classify(c, entry, stop(v))
        if category in {"ground", "body"}:
            stats["blocked_path"] += 1
        if category != "clear":
            continue
        stats["on_path"] += 1
        if length == 0:
            stats["no_return"] += 1
            continue
        delta = length-entry
        if abs(delta) > c["tolerance"] + EPS:
            stats["short" if delta < 0 else "long"] += 1
            continue
        stats["near_surface"] += 1
        diffs.append(delta)
        if abs(entry*along-c["front"]) < 1e-7:
            fronts.append(length*along)
    stats["front_count"] = len(fronts)
    stats["median_delta_m"] = statistics.median(diffs) if diffs else None
    stats["front_estimate_m"] = statistics.median(fronts) if fronts else None
    stats["front_error_m"] = stats["front_estimate_m"]-c["front"] if fronts else None
    stats["max_angle_error_deg"] = worst if stats["checked"] else None
    stats["raw_columns"] = len(raw_columns) or None
    stats["unassigned_zero"] = stats["zero"]-stats["directed_zero"]
    stats["comparison"] = ("angle_conflict" if bad else
                           "review_invalid" if stats["invalid"] else
                           "no_direction" if not stats["on_path"] else
                           "no_front_match" if not fronts else "candidate")
    return dict(axes=axes_name, sha256=hashlib.sha256(data).hexdigest(),
                stats=stats, sectors=sectors)



def distances(c):
    return sorted({.3, .5, .75, 1., 1.25, 1.5, 2., 2.5, 3., 4., 5., 6., 8., 10., c["front"]})


def study(c, data=None, axes_name=None):
    rays = prepare(c)
    result = dict(schema="mount.study/1", version=VERSION, scene=c,
                  profile=profile_kind(c),
                  transform=transform(c), model=predict(c, rays=rays),
                  observations=observe(c, data, axes_name) if data is not None else None)
    result["at_distance"] = [
        {"front_m": d, **predict(c, d, rays=rays)} for d in distances(c)]
    return result


def sector_map(c, steps=24, extent=6.):
    """Polar cells are independent box placements. The radius is front distance."""
    if not isinstance(steps, int) or not 1 <= steps <= 100:
        raise ValueError("Use 1 to 100 radial steps")
    number(extent, "map extent", (.05*steps, 100))
    rays = prepare(c)
    for b in range(-180, 180, 5):
        co, si = axes(b)
        forward = [(v, r, o) for v, r, o in rays if v[0]*co+v[1]*si > 0]
        for i in range(1, steps+1):
            d = extent*i/steps
            candidates = []
            for v, r, o in forward:
                if abs(v[1]*co-v[0]*si)*d <= c["width"]*.5*(v[0]*co+v[1]*si)+EPS:
                    candidates.append((v, r, o))
            p = predict(c, d, b, candidates)
            yield dict(bearing_deg=b, front_m=d, **{
                key: p[key] for key in ("support", "clear", "body", "ground", "range")})


def load(path, maximum=LIMIT):
    if not path.is_file() or path.stat().st_size > maximum:
        raise ValueError(f"Missing or oversized input {path.name}")
    with path.open("rb") as f:
        b = f.read(maximum+1)
    if len(b) > maximum:
        raise ValueError("Oversized input")
    return b


def read_scene(p):
    return check(json.loads(load(p, 131072).decode("utf-8-sig")))


def compare_series(c, manifest):
    """Read independent placements of the same target. Never reuse a capture."""
    header = ["station", "repeat", "front_m", "pcd", "axes"]
    f = io.StringIO(load(manifest, 131072).decode("utf-8-sig"))
    reader = csv.DictReader(f, strict=True)
    if reader.fieldnames != header:
        raise ValueError("Expected CSV columns "+",".join(header))
    base = manifest.parent.resolve()
    rows, seen, labels, fronts = [], set(), set(), {}
    rays = prepare(c)
    for r in reader:
        if len(rows) == 250 or None in r or None in r.values():
            raise ValueError("Use 1 to 250 complete measurement rows")
        tag, repeat = r["station"], r["repeat"]
        for v in [tag, repeat]:
            if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,47}", v):
                raise ValueError("Use short alphanumeric station and repeat IDs")
        d = number(float(r["front_m"]), "front_m", LIMITS["front"])
        if (tag, repeat) in labels or fronts.get(tag, d) != d:
            raise ValueError("Keep one front distance per station and unique repeat IDs")
        labels.add((tag, repeat))
        fronts[tag] = d
        path = (base/r["pcd"]).resolve()
        if (Path(r["pcd"]).is_absolute() or base not in path.parents or
                path.suffix.lower() != ".pcd"):
            raise ValueError("Keep frame paths inside the manifest directory")
        if rows and r["axes"] != rows[0]["axes"]:
            raise ValueError("Keep one input coordinate convention per series")
        if r["axes"] not in ("ros", "sdk"):
            raise ValueError("Use sdk or ros in the axes column")
        observed = observe({**c, "front": d}, load(path), r["axes"])
        if observed["sha256"] in seen:
            raise ValueError("A measurement was reused. Capture a different frame for each row")
        seen.add(observed["sha256"])
        st, model = observed["stats"], predict(c, d, rays=rays)
        rows.append(dict(station=tag, repeat=repeat, front_m=d, axes=r["axes"],
                         frame_sha256=observed["sha256"], model_clear=model["clear"],
                         model_body=model["body"], model_ground=model["ground"],
                         model_range=model["range"], **st))
    if not rows:
        raise ValueError("Provide at least one station")
    for r in rows:
        r["repeat_frames"] = sum(1 for q in rows if q["station"] == r["station"])
        r["profile"] = profile_kind(c)
    return rows


def save_csv(path, rows):
    with path.open("x", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def save_json(path, info):
    with path.open("x", encoding="utf-8") as f:
        json.dump(info, f, indent=2, allow_nan=False)
        f.write("\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--preset", choices=PRESETS)
    src.add_argument("--scene", type=Path, help="Scene JSON from the planner")
    beam = ap.add_mutually_exclusive_group()
    beam.add_argument("--angles", type=Path, help="Per-ring CSV, replaces the scene profile")
    beam.add_argument("--estimate", action="store_true", help="Estimate a profile from --pcd")
    ap.add_argument("--front", type=float, help="Front face distance in metres")
    obs = ap.add_mutually_exclusive_group()
    obs.add_argument("--pcd", type=Path, help="One local frame")
    obs.add_argument("--series", type=Path, help="CSV with station,repeat,front_m,pcd,axes")
    ap.add_argument("--axes", choices=("ros", "sdk"), help="Required for --pcd")
    ap.add_argument("--map", action="store_true", help="Also sample a 72 by 24 sector map")
    ap.add_argument("-o", "--output", type=Path, help="Create a new results directory")
    ap.add_argument("--version", action="version", version=VERSION)
    args = ap.parse_args(argv)
    if (args.pcd is None) != (args.axes is None):
        ap.error("Use --pcd and --axes together")
    if args.estimate and args.pcd is None:
        ap.error("Use --estimate with an extended --pcd and --axes")
    if args.series and args.front is not None:
        ap.error("The series supplies its own front distances")
    if args.output and (args.output.exists() or args.output.is_symlink()):
        ap.error("Choose a new output directory")
    try:
        c = read_scene(args.scene) if args.scene else preset(args.preset or "upright")
        data = load(args.pcd) if args.pcd else None
        if args.estimate:
            c["angles"] = estimate(data, args.axes)
            c["inferred"] = True
        if args.angles:
            c["inferred"] = False
            c["angles"] = parse_angles(load(args.angles, 65536).decode("utf-8-sig"))
        if args.front is not None:
            c["front"] = args.front
        result = study(check(c), data, args.axes)
        if args.series:
            result["stations"] = compare_series(c, args.series)
        if args.map:
            result["sectors"] = list(sector_map(c, extent=min(100., max(6., c["front"]*1.2))))
        if not args.output:
            print(json.dumps(result, indent=2, allow_nan=False))
        else:
            out = args.output
            out.mkdir()
            save_json(out/"scene.json", c)
            save_json(out/"report.json", result)
            if args.estimate:
                save_csv(out/"estimated-angles.csv", [dict(zip(FIELDS, r)) for r in c["angles"]])
                print("Estimated from the same frame. Use independent angles for validation.")
            save_csv(out/"distance.csv", [{k: v for k, v in row.items() if k != "rings"}
                                          for row in result["at_distance"]])
            for key in ("stations", "sectors"):
                if key in result:
                    save_csv(out/(key+".csv"), result[key])
            print(f"Saved {out}  |  {result['model']['clear']} unblocked model rays")
            if result["profile"] == "illustrative":
                print("Illustrative angles. Use a verified table for your sensor.")
            stats = ([result["observations"]["stats"]] if args.pcd else
                     result.get("stations", []))
            if any(s["conflicts"] or s["invalid"] for s in stats):
                print("Review angle conflicts and invalid records before interpreting the results.",
                      file=sys.stderr)
    except (OSError, ValueError, OverflowError, RecursionError, csv.Error) as err:
        ap.error(str(err))


if __name__ == "__main__":
    main()


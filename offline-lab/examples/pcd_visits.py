"""Turn a short sequence of fixed-view PCD files into anonymous track segments.

This is an offline teaching baseline for well-separated clusters. The first
files must describe the empty scene from exactly the same sensor pose.
"""

import argparse
import csv
import json
import math
import re
from collections import Counter
from pathlib import Path

from sr18_lab import exchange, zones
from sr18_lab.common import csv_in, csv_out, digest, dump, fresh, local, nanoseconds, need, number
from sr18_lab.pcd import LIMIT

MANIFEST = ("time_ns", "role", "file")
CELL = 0.10
NEIGHBOURS = [(x, y) for x in (-1, 0, 1) for y in (-1, 0, 1)]
MIN_CELLS = 4
MAX_SPAN = 12
REFERENCE_LIMIT = 250_000
MAX_SAMPLES = 100_000
MAX_CLUSTERS = 128


def bin_index(x):
    # Preserve the half-open convention at exact decimal grid boundaries.
    u = x / CELL
    n = round(u)
    return n if abs(u - n) < 1e-9 else math.floor(u)


def grid(points, heights):
    lo, hi = heights
    cells = set()
    for x, y, z in points:
        if lo <= z <= hi:
            cells.add((bin_index(x), bin_index(y)))
    return cells


def clusters(cells):
    """Connected components of novel occupied cells. Each cell gets one vote."""
    remaining = set(cells)
    centers = []
    dropped = Counter(small=0, wide=0)
    while remaining:
        group = [remaining.pop()]
        for x, y in group:
            for a, b in NEIGHBOURS:
                cell = (x + a, y + b)
                if cell in remaining:
                    group.append(cell)
                    remaining.remove(cell)
        if len(group) < MIN_CELLS:
            dropped["small"] += 1
            continue
        u, v = zip(*group)
        if max(max(u) - min(u), max(v) - min(v)) >= MAX_SPAN:
            dropped["wide"] += 1
            continue
        center = tuple((sum(axis) / len(group) + 0.5) * CELL for axis in (u, v))
        centers.append(center)
        need(len(centers) <= MAX_CLUSTERS, "too many components for this simple example")
    return sorted(centers), dict(dropped)


class Segments:
    """Only continue mutually unique associations. End a segment on any lost observation."""

    def __init__(self, speed, gap_ns):
        self.speed = speed
        self.gap_ns = gap_ns
        self.active = {}
        self.counter = 0
        self.last = None
        self.rows = []

    def update(self, stamp, centers):
        stamp = nanoseconds(stamp)
        need(self.last is None or stamp > self.last, "non-increasing frame time")
        dt = stamp - self.last if self.last is not None else 0
        radius = CELL + self.speed * dt / 1e9
        prior = [[] for _ in centers]
        degree = Counter()
        if dt <= self.gap_ns:
            for i, point in enumerate(centers):
                for track, pos in self.active.items():
                    if math.dist(point, pos) <= radius:
                        prior[i].append(track)
                        degree[track] += 1
        current = {}
        ambiguous = 0
        joined = 0
        for point, candidates in zip(centers, prior):
            if len(candidates) == 1 and degree[candidates[0]] == 1:
                key = candidates[0]
                joined += 1
            else:
                ambiguous += int(bool(candidates))
                self.counter += 1
                key = f"c{self.counter:06d}"
            current[key] = point
        cut = sorted(set(self.active) - set(current))
        for key in cut:
            self.rows.append(dict(time_ns=stamp, track=key, x_m="", y_m="", visible=0))
        for key, (x, y) in current.items():
            self.rows.append(dict(time_ns=stamp, track=key, x_m=x, y_m=y, visible=1))
        need(len(self.rows) <= MAX_SAMPLES, "split the run into shorter sequences")
        self.active = current
        self.last = stamp
        return dict(
            linked=joined, ambiguous=ambiguous, lost=len(cut), long_gap=int(dt > self.gap_ns)
        )


def manifest(source):
    table = local(source, 1024 * 1024)
    stamp = -1
    trials = 0
    references = 0
    total = 0
    for entry in csv_in(table, MANIFEST, maximum=3000):
        now = nanoseconds(entry["time_ns"])
        need(now > stamp, "use strictly increasing integer nanoseconds")
        stamp = now
        role, name = entry["role"], entry["file"]
        if role == "empty":
            need(not trials, "all empty references must precede the observations")
            references += 1
        else:
            need(references and role in ("scan", "missing"), "start with an empty scene")
            trials += 1
        path = None
        if role == "missing":
            need(not name, "leave file blank for a missing scan")
        else:
            need(
                re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}\.[pP][cC][dD]", name),
                "use a PCD filename beside the manifest, without directory components",
            )
            path = local(table.parent / name, LIMIT)
            total += path.stat().st_size
            need(total <= 512 * 1024**2, "use a sequence totalling at most 512 MiB")
        yield now, role, path
    need(trials > 0, "no observations in the sequence")


def run(source, out, *, pose, zone, heights, speed=2.0, truth=None):
    lo, hi = [number(h, "height", 1000) for h in heights]
    speed = number(speed, "speed", 100)
    need(lo < hi and speed > 0, "give an increasing height window and a positive speed")
    desc = digest(local(source, 1024 * 1024))
    segments = Segments(speed, zone.gap_ns)
    empty, frames = set(), []
    seen = {}
    samples = 0
    for stamp, role, path in manifest(source):
        live = dict(
            time_ns=stamp,
            role=role,
            sha256="",
            xyz=0,
            occupied=0,
            novel=0,
            small=0,
            wide=0,
            clusters=0,
            linked=0,
            ambiguous=0,
            lost=0,
            long_gap=0,
            scene_gap_ns=0,
        )
        cells = set()
        if path is not None:
            pts, meta = exchange.source(path, pose)
            signature = meta["source_sha256"]
            need(seen.setdefault(path, signature) == signature, "a repeated input changed")
            cells = grid(pts, (lo, hi))
            live.update(sha256=signature, xyz=len(pts), occupied=len(cells))
        if role == "empty":
            need(cells, "empty-scene reference has no support in the height window")
            for x, y in cells:
                empty.update((x + dx, y + dy) for dx, dy in NEIGHBOURS)
                need(len(empty) <= REFERENCE_LIMIT, "empty-scene mask is too large")
        else:
            novel = cells - empty
            centers, dropped = clusters(novel)
            live.update(novel=len(novel), clusters=len(centers), **dropped)
            live.update(segments.update(stamp, centers))
            if frames[-1]["role"] != "empty" and (
                role == "missing" or frames[-1]["role"] == "missing" or live["long_gap"]
            ):
                live["scene_gap_ns"] = stamp - frames[-1]["time_ns"]
            samples += int(role == "scan")
        frames.append(live)
    need(samples and digest(source) == desc, "no scan files or manifest changed")
    need(all(digest(local(path, LIMIT)) == sign for path, sign in seen.items()), "input changed")
    report = dict(
        schema="sr18.pcd-visits/1",
        input_sha256=desc,
        local_from_input=pose.matrix,
        input_axes=pose.axes,
        input_unit=pose.unit,
        height_m=[lo, hi],
        zone=zone.__dict__,
        cell_m=CELL,
        min_cells=MIN_CELLS,
        max_span_cells=MAX_SPAN,
        max_speed_m_s=speed,
        reference_frames=sum(f["role"] == "empty" for f in frames),
        scan_frames=samples,
        missing_frames=sum(f["role"] == "missing" for f in frames),
        padded_background_cells=len(empty),
        detections=sum(f["clusters"] for f in frames),
        ambiguous_detections=sum(f["ambiguous"] for f in frames),
        ended_segments=sum(f["lost"] for f in frames),
        long_gaps=sum(f["long_gap"] for f in frames),
        scene_gap_ns=sum(f["scene_gap_ns"] for f in frames),
        segments=segments.counter,
        fits_browser_limits=0 < len(segments.rows) <= 15_000 and segments.counter <= 64,
        truth_sha256=digest(local(truth)) if truth is not None else None,
        scope="Fixed pose, isolated components. No class or identity inference. Check gaps separately.",
        physical_accuracy_verified=False,
    )
    with fresh(out) as folder:
        csv_out(folder / "frames.csv", frames[0], frames)
        tracks = folder / "tracks.csv"
        csv_out(tracks, zones.INPUT, segments.rows)
        report["fits_browser_limits"] &= tracks.stat().st_size <= 4 * 1024**2
        if segments.rows:
            scores = zones.export(tracks, folder / "visits", zone, truth)
            report.update(
                status="inspect_segments",
                visits=scores["summary"],
                score=scores["exact_event_score"],
            )
        else:
            expected = csv_in(truth, zones.EVENT[:5]) if truth is not None else None
            report.update(
                status="no_detections",
                visits=None,
                score=zones.score([], expected) if expected is not None else None,
            )
        if truth is not None:
            need(digest(truth) == report["truth_sha256"], "labels changed during the run")
        dump(folder / "report.json", report)
    return report


def sample(out):
    """Two separated moving patches in the same fixed scene. No IDs in point data."""
    wall = [(j / 10 + 0.05, 2.45, 0.8) for j in range(-22, 22)]
    start = 1_800_000_000_000_000_000
    step = 200_000_000
    with fresh(out) as d:
        refs = []
        for i in range(2):
            path = d / f"empty-{i}.pcd"
            exchange.write_pcd(path, wall)
            refs.append(dict(time_ns=start - (2 - i) * step, role="empty", file=path.name))
        frames = []
        for i in range(17):
            x = (i - 8) / 5
            pts = wall + [(2.45, 0.15, 0.7), (0.55, -0.15, -0.2)]
            for a, b in ((x, -0.6), (-x, 0.6)):
                pts.extend(
                    (a + dx, b + dy, z)
                    for dx in (-0.05, 0.05)
                    for dy in (-0.05, 0.05)
                    for z in (0.5, 0.8)
                )
            path = d / f"frame-{i:03d}.pcd"
            exchange.write_pcd(path, pts)
            frames.append(dict(time_ns=start + i * step, role="scan", file=path.name))
        csv_out(d / "sequence.csv", MANIFEST, refs + frames)
        broken = list(frames)
        broken[4] = dict(time_ns=frames[4]["time_ns"], role="missing", file="")
        csv_out(d / "gap.csv", MANIFEST, refs + broken)
        truth = []
        for k, first, last in [("c000001", "west", "east"), ("c000002", "east", "west")]:
            for i, kind, edge, move in [(4, "enter", first, ""), (14, "exit", last, "through")]:
                truth.append(
                    dict(track=k, time_ns=start + i * step, kind=kind, edge=edge, movement=move)
                )
        csv_out(d / "truth.csv", zones.EVENT[:5], truth)
        dump(
            d / "sample.json",
            dict(
                synthetic=True,
                fixed_frame=True,
                unit="m",
                axes="local",
                visible_height_m=[0.3, 1.2],
                score_clean=dict(matched=4, missed=0, extra=0, duplicates=0),
                gap_case="Missing entry observations. Expect two new partial starts and no observed entry.",
            ),
        )
    return {"created": True, "synthetic": True}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    action = p.add_subparsers(dest="action", required=True)
    create = action.add_parser("make")
    create.add_argument("out", type=Path)
    run_cmd = action.add_parser("run")
    run_cmd.add_argument("sequence", type=Path)
    run_cmd.add_argument("out", type=Path)
    run_cmd.add_argument("--axes", required=True, choices=["local", "sdk", "ros"])
    run_cmd.add_argument("--unit", required=True, choices=list(exchange.SCALES))
    run_cmd.add_argument("--height", type=float, nargs=2, required=True, metavar=("MIN_M", "MAX_M"))
    run_cmd.add_argument("--bounds", type=float, nargs=4, default=zones.DEFAULT)
    run_cmd.add_argument("--margin", type=float, default=0.1)
    run_cmd.add_argument("--gap-ms", type=int, default=450)
    run_cmd.add_argument("--speed", type=float, default=2.0)
    run_cmd.add_argument("--truth", type=Path)
    args = p.parse_args()
    try:
        if args.action == "make":
            result = sample(args.out)
        else:
            result = run(
                args.sequence,
                args.out,
                pose=exchange.Pose(args.axes, args.unit),
                zone=zones.Zone(tuple(args.bounds), args.margin, args.gap_ms * 1_000_000),
                heights=args.height,
                speed=args.speed,
                truth=args.truth,
            )
    except (ValueError, OSError, csv.Error, OverflowError) as exc:
        p.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

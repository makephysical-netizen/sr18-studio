"""Run offline checks with only the Python standard library."""

import argparse
import csv
import json
import shutil
import sqlite3
import struct
import sys
import zipfile
from pathlib import Path

from . import (
    __version__,
    annotations,
    exchange,
    motion,
    projection,
    sections,
    surfaces,
    trajectory,
    visibility,
    world,
    zones,
)
from .common import csv_in, dump, fresh, local, need

SAMPLES = Path(__file__).resolve().parent / "samples"
GENERATORS = {
    "surfaces": surfaces.fixture,
    "cuboids": annotations.generate,
    "motion": motion.fixture,
    "projection": projection.fixture,
    "sections": sections.fixture,
    "visibility": visibility.fixture,
}


def demo(destination):
    with fresh(destination) as root:
        for f in ("tracks.csv", "truth.csv", "local-input.csv", "controls.csv"):
            shutil.copyfile(SAMPLES / f, root / f)
        events = zones.export(root / "tracks.csv", root / "visits", labels=root / "truth.csv")
        exact = events["exact_event_score"]
        need(exact == dict(matched=8, missed=0, extra=0, duplicates=0), "unexpected event score")
        point = exchange.exchange(
            root / "local-input.csv",
            root / "exchange",
            exchange.Pose("local", "mm", (3, 4, 1), (0, 0, 90)),
            root / "controls.csv",
        )
        need(
            point["control"]["maximum_m"] < 1e-10 and point["points"] == 6,
            "unexpected control residual",
        )
        for k, fn in GENERATORS.items():
            fn(root / k)
        checks = {}
        for k in ("current", "layers", "occluded", "repeat", "moved"):
            for step in (0.25, 0.5):
                label = k + "-" + str(step)
                r = surfaces.export(
                    root / "surfaces/base.csv",
                    root / "surfaces" / (k + ".csv"),
                    root / label,
                    bounds=(0, 0, 4, 3),
                    step=step,
                    spread=0.02,
                    noise=0.005,
                    registered=True,
                    single_surface=True,
                )
                checks[label] = dict(
                    volume_m3=r["volume_m3"], refused=r["refused"], change=r["change"]
                )
                if k == "current":
                    need(r["volume_m3"]["net"] == 3.0, "unexpected volume")
                if k in ("layers", "occluded"):
                    need(r["volume_m3"] is None, "expected volume refusal")
        m = motion.compare(
            root / "motion/imu.csv", root / "motion-report", root / "motion/markers.csv"
        )
        need(m["timing"]["accepted_offset_ms"] == 15, "unexpected delay")
        cam = projection.check(
            root / "projection/pairs.csv",
            root / "projection/camera.json",
            root / "projection-report",
        )
        need(cam["matched"] == 88 and cam["accepted"], "projection comparison failed")
        stems = sections.analyze(
            root / "sections/points.csv", root / "sections/tape.csv", root / "sections-report"
        )
        need(stems["accepted"] == 2 and stems["refused"] == 4, "unexpected section fit")
        view = visibility.analyze(root / "visibility/visibility.csv", root / "visibility-report")
        need(
            view["trials"] == 120 and view["totals"]["unknown"] == 6, "unexpected visibility counts"
        )
        cv = annotations.verify(root / "cuboids/sly.zip")
        for hz in (5, 10):
            world.save_world(root / f"sr18_{hz}.sdf", hz)
        report = dict(
            schema="sr18.demo/1",
            version=__version__,
            synthetic=True,
            sensor_required=False,
            matched_events=exact["matched"],
            events=events["summary"],
            control_points=point["points"],
            box_m3=checks["current-0.25"]["volume_m3"]["net"],
            surface_checks=checks,
            offset_ms=m["timing"]["accepted_offset_ms"],
            projections=cam["matched"],
            sections=stems["accepted"],
            visibility_trials=view["trials"],
            cuboid_frames=cv["frames"],
            cuboid_corners=cv["corners"],
            point_order=cv["points"],
        )
        dump(root / "summary.json", report)
    return report


def parser():
    parent = argparse.ArgumentParser(prog="sr18-lab", description=__doc__)
    parent.add_argument("--version", action="version", version="%(prog)s " + __version__)
    commands = parent.add_subparsers(dest="action", required=True)

    def command(key, text, *paths):
        p = commands.add_parser(key, help=text, description=text)
        for k in paths:
            p.add_argument(k, type=Path)
        return p

    command("demo", "Run the complete standard library exercise in a new folder.", "out")
    p = command("make", "Generate a synthetic input folder.")
    p.add_argument("exercise", choices=sorted(GENERATORS))
    p.add_argument("out", type=Path)
    p = command("zones", "Count visits of already tracked anonymous objects.", "tracks", "out")
    p.add_argument("--truth", type=Path)
    p.add_argument("--bounds", type=float, nargs=4, default=zones.DEFAULT)
    p.add_argument("--margin", type=float, default=0.1)
    p.add_argument("--gap-ms", type=int, default=450)
    p = command(
        "exchange", "Write local PCD, LAS, PLY, CSV and GeoPackage geometry.", "source", "out"
    )
    p.add_argument("--axes", choices=["local", "sdk", "ros"], required=True)
    p.add_argument("--unit", choices=["m", "cm", "mm"], required=True)
    p.add_argument("--translate", nargs=3, type=float, default=(0.0,) * 3, help="metres")
    p.add_argument(
        "--rpy", nargs=3, type=float, default=(0.0,) * 3, help="degrees, roll then pitch then yaw"
    )
    p.add_argument("--controls", type=Path)
    p.add_argument("--precision", type=float, default=0.0001, help="LAS integer step in metres")
    p = command(
        "surfaces",
        "Compare two local, metre-valued surface files on a fixed grid.",
        "base",
        "current",
        "out",
    )
    p.add_argument(
        "--bounds", nargs=4, type=float, required=True, metavar=("XMIN", "YMIN", "XMAX", "YMAX")
    )
    for arg in ("step", "spread", "noise"):
        p.add_argument("--" + arg, required=True, type=float, help="metres")
    for flag in ("registered", "single-surface"):
        p.add_argument("--" + flag, action="store_true")
    p = command(
        "check-cuboids",
        "Compare a Sly Point Cloud export with the ten original lab frames.",
        "archive",
    )
    p.add_argument("--labels-only", action="store_true", help="allow an export without media")
    p = command(
        "pack-cuboids",
        "Build a Sly ZIP for ten ordered local PCD files and their boxes.",
        "boxes",
        "frames",
        "out",
    )
    p = command(
        "grade",
        "Score an estimate against independently known poses at identical times.",
        "estimate",
        "reference",
        "out",
    )
    p.add_argument("--lag-ns", type=int, default=1_000_000_000)
    p.add_argument(
        "--lab-map", type=Path, help="only for the generated room with two known wall spans"
    )
    p = command(
        "motion",
        "Compare input IMU rates with optional independent signed intervals.",
        "imu",
        "out",
    )
    p.add_argument("--markers", type=Path)
    p.add_argument("--rpy", type=float, nargs=3, default=(0.0,) * 3)
    p.add_argument("--max-gap-ms", type=float, default=12.0)
    p.add_argument("--search-ms", type=int, default=40)
    p = command(
        "project",
        "Check a rectified camera transform on paired observations.",
        "pairs",
        "calibration",
        "out",
    )
    p.add_argument("--max-ms", type=float, default=3.0)
    p.add_argument("--max-px", type=float, default=2.0)
    p = command(
        "sections", "Fit numbered, pre-segmented upright stem sections.", "points", "tape", "out"
    )
    p.add_argument("--half-band", type=float, default=0.025)
    p = command("visibility", "Summarize manually labelled repeat observations.", "trials", "out")
    p.add_argument("--repeats", type=int, default=3)
    p = command("world", "Write one illustrative Gazebo SDF.", "file")
    p.add_argument("--hz", type=int, choices=(5, 10), default=5)
    return parent


def execute(a):
    key = a.action
    if key == "demo":
        return demo(a.out)
    if key == "make":
        GENERATORS[a.exercise](a.out)
        return dict(exercise=a.exercise, synthetic=True)
    if key == "zones":
        return zones.export(
            a.tracks, a.out, zones.Zone(a.bounds, a.margin, a.gap_ms * 1_000_000), a.truth
        )
    if key == "exchange":
        return exchange.exchange(
            a.source,
            a.out,
            exchange.Pose(a.axes, a.unit, a.translate, a.rpy),
            a.controls,
            a.precision,
        )
    if key == "surfaces":
        return surfaces.export(
            a.base,
            a.current,
            a.out,
            bounds=a.bounds,
            step=a.step,
            spread=a.spread,
            noise=a.noise,
            registered=a.registered,
            single_surface=a.single_surface,
        )
    if key == "check-cuboids":
        return annotations.verify(a.archive, labels_only=a.labels_only)
    if key == "pack-cuboids":
        with fresh(a.out) as d:

            def read(i):
                return local(a.frames / annotations.FRAME.format(i), 2_000_000).read_bytes()

            annotations.from_table(csv_in(a.boxes, annotations.COLUMNS, 20), read, d / "sly.zip")
        return dict(frames=10, format="Sly Point Cloud", conversion_only=True)
    if key == "grade":
        return trajectory.grade(a.estimate, a.reference, a.out, lag_ns=a.lag_ns, map_pcd=a.lab_map)
    if key == "motion":
        return motion.compare(a.imu, a.out, a.markers, a.rpy, a.max_gap_ms, a.search_ms)
    if key == "project":
        return projection.check(a.pairs, a.calibration, a.out, time_ms=a.max_ms, pixels=a.max_px)
    if key == "sections":
        return sections.analyze(a.points, a.tape, a.out, a.half_band)
    if key == "visibility":
        return visibility.analyze(a.trials, a.out, a.repeats)
    if key == "world":
        world.save_world(a.file, a.hz)
        return dict(simulated_hz=a.hz, hardware_mode_verified=False)
    raise ValueError("unknown command")


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        result = execute(args)
        score = result.get("exact_event_score") or {}
        refused = bool(result.get("refused")) if args.action == "surfaces" else False
        refused = (
            refused or result.get("accepted") is False or result.get("usable_comparison") is False
        )
        if args.action == "sections" and result["accepted"] == 0:
            refused = True
        print(json.dumps(result, allow_nan=False, indent=2, sort_keys=True))
        return 3 if refused or score.get("missed") or score.get("extra") else 0
    except (
        ValueError,
        TypeError,
        OSError,
        IndexError,
        KeyError,
        AttributeError,
        OverflowError,
        RecursionError,
        RuntimeError,
        csv.Error,
        sqlite3.Error,
        struct.error,
        zipfile.BadZipFile,
        NotImplementedError,
    ) as exc:
        print("sr18-lab: " + str(exc), file=sys.stderr)
        return 2

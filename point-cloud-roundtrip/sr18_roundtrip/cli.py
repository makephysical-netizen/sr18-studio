"""Command line for sr18-roundtrip."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

from . import bundle, fixture, __version__
from .points import (
    load_file,
    read_csv,
    read_pcd,
    csv_meta,
    write_table_csv,
    write_pcd,
    need,
)
from .profile import PROFILES, CAPS, summarize


def commands():
    p = argparse.ArgumentParser(
        prog="sr18-roundtrip",
        description="Preserve and check ROS 2 point fields across MCAP, PCD and CSV.",
    )
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    def new(name, help_text, *, source=False, out=False, profile=False, require=False):
        task = sub.add_parser(name, help=help_text, description=help_text)
        if source:
            task.add_argument("input", type=Path)
        if out:
            task.add_argument(
                "-o",
                "--out",
                type=Path,
                required=True,
                help="new output path; existing files are never replaced",
            )
        if profile:
            task.add_argument(
                "--profile",
                choices=PROFILES if name != "pack" else ("sr18-sdk", "sr18-ros"),
                required=name == "pack",
                default="unknown",
                help="declare known source axes and time conventions",
            )
        if require:
            task.add_argument(
                "--require",
                default="",
                metavar="LIST",
                help="comma-separated checks: " + ", ".join(sorted(CAPS)),
            )
        task.add_argument(
            "--json", action="store_true", help="print machine-readable output"
        )
        return task

    new(
        "demo", "Generate seven synthetic scans and verify both return paths.", out=True
    )
    new(
        "inspect",
        "List available fields, clocks and missing information.",
        source=True,
        profile=True,
        require=True,
    )
    task = new(
        "export",
        "Write a new frame bundle from a ROS 2 MCAP file.",
        source=True,
        out=True,
        profile=True,
        require=True,
    )
    task.add_argument("--format", choices=("pcd", "csv", "both"), default="both")
    task = new(
        "restore",
        "Rebuild MCAP using the selected point files and their manifest.",
        source=True,
        out=True,
    )
    task.add_argument("--via", required=True, choices=("pcd", "csv"))
    task = new(
        "compare", "Compare ordered messages, clocks, topics, schemas and metadata."
    )
    task.add_argument("before", type=Path)
    task.add_argument("after", type=Path)
    task = new(
        "pack",
        "Build a point-only ROS 2 MCAP in the supplied frame order.",
        out=True,
        profile=True,
        require=True,
    )
    task.add_argument(
        "inputs",
        type=Path,
        nargs="+",
        help="binary PCD, Studio CSV or typed CSV with sidecar",
    )
    task.add_argument("--frame-id", required=True, help="target ROS sensor frame")
    task.add_argument("--topic", default="/sr18/points")
    task.add_argument(
        "--stamp-ns",
        type=int,
        help="known header time for one frame, in integer nanoseconds",
    )
    task.add_argument(
        "--drop-origin",
        action="store_true",
        help="explicitly remove zero XYZ from an absolute-time or untimed frame",
    )
    task = new(
        "raw",
        "Run your licensed local raw_replay decoder and pack point frames.",
        source=True,
        out=True,
        require=True,
    )
    task.add_argument(
        "--decoder",
        type=Path,
        required=True,
        help="absolute path to a trusted raw_replay with --pcd-dir",
    )
    task.add_argument(
        "--edges",
        choices=("keep", "interior"),
        required=True,
        help="keep every decoded frame or omit the first and last",
    )
    task.add_argument(
        "--drop-origin",
        action="store_true",
        help="remove zero XYZ and derive offsets from the first retained point",
    )
    task.add_argument("--frame-id", required=True)
    task.add_argument("--topic", default="/sr18/points")
    new(
        "convert",
        "Convert one PCD to typed CSV or one typed CSV to PCD.",
        source=True,
        out=True,
        profile=True,
        require=True,
    )
    return p


def run(args):
    if args.cmd == "inspect":
        result = bundle.inspect(args.input, args.profile)
        bundle.require(result, args.require)
        return result
    if args.cmd == "compare":
        return bundle.compare(args.before, args.after)
    out = args.out
    need(
        out.name not in ("", ".", "..") and out.parent.is_dir(),
        "Choose a new output path in an existing directory",
    )
    need(not os.path.lexists(out), f"Output already exists: {out}")
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".sr18-") as tmp:
        root = Path(tmp)
        if args.cmd in ("export", "demo"):
            stage = root / "data"
            stage.mkdir()
            if args.cmd == "demo":
                result = fixture.demo(stage)
            else:
                need(
                    args.input.suffix.lower() == ".mcap",
                    "Supply a ROS 2 .mcap recording",
                )
                result = bundle.export(
                    args.input, stage, args.format, args.profile, args.require
                )
            need(not os.path.lexists(out), "Output appeared while processing")
            stage.rename(out)
            return result
        dest = root / "file"
        extra = None
        if args.cmd == "convert":
            table = load_file(args.input)
            result = summarize(table, args.profile)
            result.update(table.schema())
            bundle.require(result, args.require)
            pair = (args.input.suffix.lower(), out.suffix.lower())
            if pair == (".pcd", ".csv"):
                need(not os.path.lexists(csv_meta(out)), "CSV sidecar already exists")
                write_table_csv(dest, table)
                check = read_csv(dest)
                extra = csv_meta(dest)
            else:
                need(pair == (".csv", ".pcd"), "Use PCD to CSV or CSV to PCD")
                write_pcd(dest, table)
                check = read_pcd(dest)
            need(
                check.schema() == table.schema()
                and check.signature() == table.signature(),
                "Table read-back mismatch",
            )
            result["point_bytes_verified"] = True
        else:
            need(out.suffix.lower() == ".mcap", "Choose a .mcap output file")
            if args.cmd == "raw":
                from .raw import decode

                result = decode(args, root, dest)
            elif args.cmd == "pack":
                result = bundle.pack(
                    args.inputs,
                    dest,
                    args.profile,
                    args.frame_id,
                    args.topic,
                    args.stamp_ns,
                    args.drop_origin,
                    args.require,
                )
            else:
                result = bundle.restore(args.input, args.via, dest)
        # A hard link gives no-replace semantics on the same file system.
        os.link(dest, out)
        if extra:
            try:
                os.link(extra, csv_meta(out))
            except OSError:
                if out.samefile(dest):
                    out.unlink()
                raise
        return result


def describe(r):
    if r.get("match"):
        print(
            "MATCH  Ordered message bytes, clocks, topics, schemas and metadata agree."
        )
        print("Stream SHA-256:", r["stream_sha256"])
        return
    print(f"{r.get('frames', 1):,} frame(s)  |  {r['points']:,} points")
    if "matches" in r:
        print("MATCH  MCAP -> PCD bundle -> MCAP")
        print("MATCH  MCAP -> CSV bundle -> MCAP")
    if "formats" in r:
        print("Keep manifest.jsonl, report.json and other.bin with the frame files.")
    if r.get("message_bytes_verified"):
        print(
            f"MATCH  Verified {r['messages']:,} message payloads via {r['via'].upper()}."
        )
    if r.get("point_bytes_verified"):
        print(
            "MATCH  Verified the point table and field types. Keep .csv.sr18.json with CSV."
        )
    if "fields" in r:
        print("Fields:", ", ".join(name + ":" + kind for name, kind in r["fields"]))
    for layout in r.get("layouts", []):
        v = layout["layout"]
        print(
            v["topic"],
            v["frame_id"] or "(no frame)",
            v["data_endian"] + "-endian",
            " ".join(f"{k}:{t}@{o}" for k, t, o in v["fields"]),
        )
    for k, v in r.get("clocks", {}).items():
        print(k, "first clocks (ns)", v["first"])
        print(k, "last clocks (ns)", v["last"])
    if "capabilities" in r:
        print("Available on every frame:", ", ".join(r["capabilities"]))
    for note in r.get("warnings", []):
        print("Check:", note)
    for change in r.get("changes", []):
        print("Change:", change)


def main(argv=None):
    args = commands().parse_args(argv)
    try:
        result = run(args)
    except Exception as exc:
        # Include decoder/CRC failures from optional compressed MCAP readers.
        status = 3 if isinstance(exc, bundle.MissingFields) else 2
        message = str(exc) or type(exc).__name__
        if args.json:
            print(json.dumps({"error": message, "code": status}), file=sys.stderr)
        else:
            print("Error:", message, file=sys.stderr)
        return status
    if args.json:
        print(json.dumps(result, indent=2, allow_nan=False))
    else:
        describe(result)
        if hasattr(args, "out"):
            print("Saved:", args.out)
    return 0

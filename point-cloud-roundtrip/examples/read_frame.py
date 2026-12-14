#!/usr/bin/env python3
"""Read the first frame without ROS. Time offsets are separate from the header."""

from pathlib import Path
import argparse
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sr18_roundtrip.bundle import records
from sr18_roundtrip.cdr import parse
from sr18_roundtrip.profile import summarize, PROFILES


def read_one(path, profile, topic=None):
    for kind, obj in records(path):
        if kind != "frame":
            continue
        msg, ch = obj
        if topic and topic != ch.topic:
            continue
        layout = parse(msg.data)
        table, _ = layout.extract(msg.data)
        print(ch.topic, layout.frame_id, table.width, table.height)
        print(
            "header_ns",
            layout.stamp,
            "log_ns",
            msg.log_time,
            "publish_ns",
            msg.publish_time,
        )
        print("first", dict(zip(table.data.dtype.names, table.data[0].tolist())))
        print("last", dict(zip(table.data.dtype.names, table.data[-1].tolist())))
        info = summarize(table, profile, layout.stamp, layout.frame_id)
        print("nonzero_offsets", info.get("nonzero_offsets", "unknown"))
        for note in info["warnings"]:
            print("Check:", note)
        return table
    raise SystemExit("No matching PointCloud2 frame")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("bag", type=Path)
    p.add_argument("--profile", choices=PROFILES, default="unknown")
    p.add_argument("--topic")
    args = p.parse_args()
    read_one(args.bag, args.profile, args.topic)

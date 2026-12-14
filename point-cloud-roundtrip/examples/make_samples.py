#!/usr/bin/env python3
"""Create three representations of the same artificial scan and a negative example."""

from pathlib import Path
import argparse
import json
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sr18_roundtrip.fixture import scans, generate
from sr18_roundtrip.points import Table, dtype, VIEWER, write_pcd


def make(folder):
    folder.mkdir(exist_ok=False)
    generate(folder / "example.mcap")
    _, scan = next(scans())
    # All coordinates, azimuths and timestamps below are artificial.
    data = scan.data
    order = np.lexsort((data["channel"], data["t"]))
    source = data[order]
    extra = [
        ("echo", "u1"),
        ("timestamp_s", "u8"),
        ("timestamp_ns", "u4"),
        ("distance_cm", "u2"),
        ("azimuth_raw", "u2"),
    ]
    points = np.zeros(len(source), dtype(VIEWER + extra))
    points["x"] = -source["y"]
    points["y"] = source["x"]
    for key in ("z", "intensity", "channel"):
        points[key] = source[key]
    base = 31_925_000_003
    ns = source["t"].astype("i8") + base
    points["timestamp_s"] = ns // 10**9
    points["timestamp_ns"] = ns % 10**9
    points["timestamp"] = ns / 10**9
    points["echo"] = 1
    points["distance_cm"] = np.rint(
        np.sqrt(sum(points[key].astype("f8") ** 2 for key in "xyz")) * 100
    )
    points["azimuth_raw"] = np.repeat(np.arange(96) * 375, 18)
    fields = {}
    for filename, layout in [
        ("studio.pcd", VIEWER + extra),
        ("viewer.pcd", VIEWER),
        ("xyzi.pcd", VIEWER[:4]),
    ]:
        a = np.empty(len(points), dtype(layout))
        for name in a.dtype.names:
            a[name] = points[name]
        write_pcd(folder / filename, Table(a, len(a)))
        fields[filename] = list(a.dtype.names)
    expected = {
        "synthetic": True,
        "example.mcap": {"frames": 7, "points": 12096, "topic": "/sr18/points"},
        "pcd_fields": fields,
        "pcd_points_each": 1728,
        "sdk_source_first_ns": base,
        "sdk_source_last_ns": int(ns[-1]),
        "first_channel": 0,
        "first_ring_after_pack": 17,
        "xyzi_require_point_time_exit": 3,
    }
    (folder / "expected.json").write_text(
        json.dumps(expected, indent=2) + "\n", encoding="ascii"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("new_folder", type=Path)
    make(parser.parse_args().new_folder)

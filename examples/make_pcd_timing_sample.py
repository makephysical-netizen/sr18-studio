#!/usr/bin/env python3
"""Create a synthetic SR18-style binary PCD sequence for playback checks."""

import argparse
from datetime import datetime, timedelta, timezone
import math
import os
from pathlib import Path
import struct


OFFSETS_MS = (0, 1200, 3200, 4400, 6400, 7600, 9600)
BASE = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
CHANNELS = 18
COLUMNS = 600
POINTS = CHANNELS * COLUMNS
POINT = struct.Struct("<ffffdBB")
HEADER = (
    "# .PCD v0.7\n"
    "VERSION 0.7\n"
    "FIELDS x y z intensity timestamp channel contamination\n"
    "SIZE 4 4 4 4 8 1 1\n"
    "TYPE F F F F F U U\n"
    "COUNT 1 1 1 1 1 1 1\n"
    f"WIDTH {POINTS}\n"
    "HEIGHT 1\n"
    "VIEWPOINT 0 0 0 1 0 0 0\n"
    f"POINTS {POINTS}\n"
    "DATA binary\n"
).encode("ascii")


def write_frame(path, frame_index, offset_ms):
    with path.open("xb") as stream:
        stream.write(HEADER)
        for column in range(COLUMNS):
            angle = math.tau * column / COLUMNS
            point_time = 1000 + offset_ms / 1000 + column / 5000
            for channel in range(CHANNELS):
                radius = 1.5 + channel * 0.04
                x = radius * math.cos(angle)
                y = radius * math.sin(angle)
                z = 0.25 * math.sin(3 * angle + frame_index * 0.4) + channel * 0.02
                intensity = float((column + 11 * channel) % 256)
                stream.write(POINT.pack(x, y, z, intensity, point_time, channel, 0))
    base_ns = int(BASE.timestamp()) * 1_000_000_000
    frame_ns = base_ns + offset_ms * 1_000_000
    os.utime(path, ns=(frame_ns, frame_ns))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Directory to create")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    for index, offset_ms in enumerate(OFFSETS_MS):
        frame_time = BASE + timedelta(milliseconds=offset_ms)
        stem = frame_time.strftime("%H_%M_%S_%f")[:-3]
        write_frame(args.output / f"{stem}.pcd", index, offset_ms)
    manifest = "".join(f"{offset_ms / 1000:.3f}\n" for offset_ms in OFFSETS_MS)
    (args.output / "frame-times.txt").write_text(manifest, encoding="ascii")
    print(f"Created {len(OFFSETS_MS)} PCD frames with {POINTS:,} points each in {args.output}")


if __name__ == "__main__":
    main()

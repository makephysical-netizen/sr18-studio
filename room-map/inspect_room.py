#!/usr/bin/env python3
"""Estimate wall spacing from a small axis-aligned trinary P5 PGM using NumPy."""

import argparse
import json
import math
from pathlib import Path
import re
import numpy as np
from room import measure, require

MAX_BYTES = 2048 * 2048 + 4096


def decode(raw):
    require(
        type(raw) is bytes and len(raw) <= MAX_BYTES,
        "Expected a PGM up to 2048 by 2048.",
    )
    # Consume a single separator after maxval. Never strip the image body.
    tokens = []
    index = 0
    header = raw[:4096]
    space = b" \f\t\v\r\n"
    for i in range(4):
        if i:
            require(header[index : index + 1] in space, "Missing PGM separator.")
            while index < len(header):
                if header[index] in space:
                    index += 1
                elif header[index] == 35:
                    index = header.find(b"\n", index)
                    require(index != -1, "Unterminated comment.")
                else:
                    break
        start = index
        while index < len(header) and header[index] not in space:
            index += 1
        tokens.append(header[start:index])
    magic, width, height, maximum = tokens
    require(
        magic == b"P5" and maximum == b"255", "Use an 8-bit P5 image with maxval 255."
    )
    require(
        all(
            re.fullmatch(rb"[1-9][0-9]{0,3}", n) and 30 <= int(n) <= 2048
            for n in [width, height]
        ),
        "Expected each side to be 30 to 2048 cells.",
    )
    require(
        index < len(header) and header[index] in space, "Missing PGM image separator."
    )
    index += 2 if header[index : index + 2] == b"\r\n" else 1
    nx, ny = int(width), int(height)
    require(index <= 4096 and len(raw) == index + nx * ny, "Wrong number of pixels.")
    pixels = np.frombuffer(raw, dtype=np.uint8, offset=index).reshape(ny, nx)
    require(
        np.isin(pixels, [0, 205, 254, 255]).all(),
        "Only 0, 205, 254 or 255 are supported.",
    )
    return np.where(pixels == 0, 100, np.where(pixels == 205, -1, 0))[::-1].astype(
        np.int8
    )


def inspect(grid, resolution):
    require(
        math.isfinite(resolution) and 0.000001 <= resolution <= 1,
        "Use 0.000001 to 1 metre per cell.",
    )
    result = dict(
        cell_m=resolution,
        grid=list(grid.shape[::-1]),
        occupied=int((grid == 100).sum()),
        unknown=int((grid == -1).sum()),
        free=int((grid == 0).sum()),
    )
    try:
        result.update(measure(grid, resolution))
    except ValueError as e:
        result["measurement_error"] = str(e)
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("pgm", type=Path)
    ap.add_argument(
        "--resolution",
        required=True,
        type=float,
        help="Metres per cell from the matching negate=0 map YAML.",
    )
    args = ap.parse_args()
    require(args.pgm.is_file(), "Choose a local PGM file.")
    with args.pgm.open("rb") as f:
        grid = decode(f.read(MAX_BYTES + 1))
    result = inspect(grid, args.resolution)
    print(json.dumps(result, allow_nan=False, indent=2))
    if "measurement_error" in result:
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as problem:
        raise SystemExit(str(problem)) from problem

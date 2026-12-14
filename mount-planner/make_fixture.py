#!/usr/bin/env python3
"""Create entirely artificial low-box measurements and repeat trials."""
import argparse
import math
import struct
from pathlib import Path

import mount

COLUMNS = ["x", "y", "z", "intensity", "channel", "azimuth_raw", "distance_cm"]


def frame(front=2.2, trial=0):
    """A level sensor is 45 cm high. A cardboard-sized box faces +X.

    The box has a 40 cm front and stands 20 cm tall. A flat floor and a
    synthetic distant surface produce other returns. A sector is omitted.
    """
    body = bytearray()
    pack = struct.Struct("<ffffBHH")
    for k in range(600):
        tick = k*60
        if 8400 <= tick < 11100:
            continue
        ang = math.radians(-tick/100)
        for ring in range(18):
            el = math.radians(-8+ring*48/17)
            x, y, z = math.cos(el)*math.cos(ang), math.cos(el)*math.sin(ang), math.sin(el)
            depth = 5.5+.15*math.sin(3*ang)+.02*trial
            if z < 0:
                depth = min(depth, -.45/z)
            if x > 1e-10:
                t = front/x
                if abs(y*t) <= .2 and 0 <= .45+z*t <= .20:
                    depth = min(depth, t+(.005 if not trial else -.007)/x)
            if (20000 <= tick < 21800 or (k+ring*31+trial*13) % 197 == 0):
                depth = 0.
            intensity = 42. if depth else 0.
            body.extend(pack.pack(x*depth, y*depth, z*depth, intensity,
                                  17-ring, tick, math.floor(depth*100)))
    count = len(body)//pack.size
    header = ("# Synthetic demonstration, ROS axes, metres\nVERSION 0.7\n"
              "FIELDS "+" ".join(COLUMNS)+"\nSIZE 4 4 4 4 1 2 2\nTYPE F F F F U U U\n"
              "COUNT 1 1 1 1 1 1 1\n"
              f"WIDTH {count}\nHEIGHT 1\nVIEWPOINT 0 0 0 1 0 0 0\nPOINTS {count}\nDATA binary\n")
    return header.encode("ascii")+body


def create(folder):
    folder.mkdir()
    scene = mount.preset()
    scene["angles"] = mount.grid(scene)
    mount.save_json(folder/"scene.json", scene)
    mount.save_csv(folder/"illustrative.csv",
                   [dict(zip(mount.FIELDS, row)) for row in scene["angles"]])
    rows = []
    for i, front in enumerate([1.2, 2.2, 3.4], 1):
        for trial in [0, 1]:
            rep = "AB"[trial]
            name = f"demo-{i}-{rep}.pcd"
            (folder/name).write_bytes(frame(front, trial))
            rows.append(dict(station=f"S{i}", repeat=rep, front_m=front, pcd=name, axes="ros"))
    mount.save_csv(folder/"stations.csv", rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="New output folder")
    try:
        create(parser.parse_args().folder)
    except OSError as err:
        parser.error(str(err))

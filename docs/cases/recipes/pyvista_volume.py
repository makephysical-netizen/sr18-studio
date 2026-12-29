"""Check how tessellation changes the signed volume of a closed pile model.

Run with PyVista. Stdout contains a two-survey CSV at 128 sides. Use "coarse" for 8.
Code MIT. Synthetic values in metres. See NOTICE.txt.
"""
import csv
import math
import sys

import pyvista as pv


def measured_volume(mesh):
    surface = mesh.triangulate()
    if surface.n_open_edges or not surface.is_manifold:
        raise ValueError("A closed surface is required")
    return surface.volume


def pile(height, sides, closed=True):
    # The common base stays on z = 0 even as the tip moves.
    return pv.Cone(center=(0, 0, height / 2), direction=(0, 0, 1),
                   radius=1.8, height=height, resolution=sides, capping=closed)


def main():
    if sys.argv[1:] not in ([], ["coarse"]):
        raise SystemExit("Optional argument: coarse")
    exact = math.pi * 1.8 ** 2 * (1.3 - 1) / 3
    errors = []
    for n in (8, 32, 128):
        start, end = (measured_volume(pile(h, n)) for h in (1.0, 1.3))
        change = end - start
        errors.append(abs(change - exact))
        print(f"{n:3d} sides | {change:+.4f} m3 | {100 * (change / exact - 1):+.3f}%",
              file=sys.stderr)
    assert errors[0] > errors[1] > errors[2] and errors[-1] < 0.001
    assert round(measured_volume(pile(0.8, 128)) - start, 2) == -0.68
    try:
        measured_volume(pile(1.3, 128, closed=False))
    except ValueError:
        print("Open base rejected", file=sys.stderr)
    else:
        raise AssertionError("Unexpected open surface")
    if sys.argv[1:]:
        start, end = (measured_volume(pile(h, 8)) for h in (1.0, 1.3))
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["time_s", "volume_m3"])
    out.writerows([(0, round(start, 6)), (10, round(end, 6))])


if __name__ == "__main__":
    main()

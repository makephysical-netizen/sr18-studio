"""Fit a rigid transform on three paired landmarks. Test a held-out corner.

Run with Open3D and NumPy. Save stdout as CSV to review the raw, unaligned
pairs in a browser. Optional argument "bend" adds a 20 cm local offset. Code MIT. Synthetic square. See NOTICE.txt.
"""
import csv
from math import atan2, degrees
import sys

import numpy as np
import open3d as o3d


def sample(bend=False):
    # 4 m square, one measurement every 0.1 s. The frames share an origin.
    t = np.arange(101) / 10
    anchors = np.array([[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]])
    reference = np.column_stack([np.interp(t, t[::25], dim) for dim in anchors.T]
                                + [np.zeros(len(t))])
    angle = np.deg2rad(5)
    c, s = np.cos(angle), np.sin(angle)
    path = reference.copy()
    if bend:
        # Leave all three fitting landmarks fixed. Move the unseen corner.
        path[:, 0] += 0.20 * np.maximum(0, 1 - abs(t - 5) / 2.5)
    estimate = path @ np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])
    return t, reference, estimate


def fit(estimate, reference, indices=(0, 25, 75)):
    """Map estimate to reference. Requires matched, non-collinear observations."""
    ids = np.asarray(indices, dtype=np.int32)
    for positions in (estimate, reference):
        points = positions[ids]
        if len(ids) < 3 or np.linalg.matrix_rank(points - points[0]) < 2:
            raise ValueError("Use three or more non-collinear landmarks")
    reg = o3d.pipelines.registration
    source = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(estimate))
    target = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(reference))
    pairs = o3d.utility.Vector2iVector(np.column_stack([ids, ids]))
    return reg.TransformationEstimationPointToPoint(False).compute_transformation(
        source, target, pairs
    )


def main():
    if sys.argv[1:] not in ([], ["bend"]):
        raise SystemExit("Optional argument: bend")
    bent = bool(sys.argv[1:])
    t, ref, est = sample(bent)
    transform = fit(est, ref)
    corrected = est @ transform[:3, :3].T + transform[:3, 3]
    raw = np.linalg.norm(est - ref, axis=1)
    after = np.linalg.norm(corrected - ref, axis=1)
    yaw = degrees(atan2(transform[1, 0], transform[0, 0]))
    assert raw[-1] == 0 and abs(yaw + 5) < 1e-8
    assert abs(after.max() - (0.2 if bent else 0)) < 1e-8
    if not bent:
        assert raw.argmax() == 50 and round(raw[50], 2) == 0.49
    print(f"Raw end {raw[-1]:.2f} m | held-out corner {raw[50]:.3f} m at 5 s",
          file=sys.stderr)
    print(f"Fitted yaw {yaw:.2f} deg | corrected corner {after[50]:.3f} m",
          file=sys.stderr)
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["time_s", "x_m", "y_m", "estimated_x_m", "estimated_y_m"])
    for ts, a, b in zip(t, ref, est):
        out.writerow([ts, *np.round(a[:2], 6), *np.round(b[:2], 6)])


if __name__ == "__main__":
    main()

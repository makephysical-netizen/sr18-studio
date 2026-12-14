"""Small point-to-plane baseline for regularly sampled synthetic sweeps only."""

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation


def reference(xyz):
    # Use local differences to reject discontinuities without looking at the scene layout.
    points = xyz.reshape((18, -1, 3))
    centre = points[1:-1]
    h1 = np.roll(centre, 1, axis=1) - centre
    h2 = centre - np.roll(centre, -1, axis=1)
    v1 = points[:-2] - centre
    v2 = centre - points[2:]
    normals = np.cross(h1 + h2, v1 + v2)
    length = np.linalg.norm(normals, axis=2)
    keep = (
        (length > 1e-5)
        & (np.linalg.norm(h1 - h2, axis=2) < 0.035)
        & (np.linalg.norm(v1 - v2, axis=2) < 0.065)
    )
    good = centre[keep]
    if len(good) < 120:
        raise ValueError("too few stable local surfaces")
    return cKDTree(good), normals[keep] / length[keep, None]


class PlaneOdometry:
    """Incremental registration with constant-velocity initialization and no loop adjustment."""

    def __init__(self):
        self.last_pose = np.eye(4)
        self.step = np.eye(4)
        self.ref = None
        self.quality = []

    def register_frame(self, xyz):
        current = reference(xyz)
        if self.ref is None:
            self.ref = current
            return current[0].data
        tree, normals = self.ref
        transform = self.step.copy()
        moving = current[0].data
        iteration = 0
        for i in range(15):
            iteration = i + 1
            changed = moving @ transform[:3, :3].T + transform[:3, 3]
            distance, index = tree.query(changed, k=1)
            keep = distance < 0.28
            x = changed[keep]
            y = tree.data[index[keep]]
            ns = normals[index[keep]]
            residual = np.einsum("ij,ij->i", ns, y - x)
            jac = np.hstack((np.cross(x, ns), ns))
            weights = np.sqrt(0.01 / np.maximum(0.01, np.abs(residual)))
            step, _, rank, singular = np.linalg.lstsq(
                weights[:, None] * jac, weights * residual, rcond=1e-7
            )
            if len(x) < 120 or rank < 6 or singular[-1] / singular[0] < 0.003:
                raise ValueError("weak geometry in the six-axis solve")
            update = np.eye(4)
            update[:3, :3] = Rotation.from_rotvec(step[:3]).as_matrix()
            update[:3, 3] = step[3:]
            transform = update @ transform
            if np.linalg.norm(step) < 1e-5:
                break
        self.quality.append(
            dict(
                correspondences=len(x),
                iterations=iteration,
                ratio=float(singular[-1] / singular[0]),
                residual_m=float(np.median(np.abs(residual))),
                converged=bool(np.linalg.norm(step) < 1e-5),
            )
        )
        self.step = transform
        self.last_pose = self.last_pose @ transform
        self.ref = current
        return x

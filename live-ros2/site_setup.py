"""Sensor-local geometry. All downstream distances are in metres."""

import math
from drawing import SHAPES, validate_shapes
import numpy as np

AXES = {
    "FLU": np.eye(3),
    "FRD": np.diag([1, -1, -1]),
    "RDF": np.array([[0, 0, 1], [-1, 0, 0], [0, -1, 0]]),
    "RFU": np.array([[0, 1, 0], [-1, 0, 0], [0, 0, 1]]),
}
DEFAULT = dict(
    **SHAPES,
    height=0.85,
    roll=0.0,
    pitch=0.0,
    yaw=0.0,
    axes="FLU",
    units="m",
    region=[-40, -40, 40, 40],
    z=[-0.15, 2.35],
    measurement=[2, -0.4, 3, 0.4],
    people=[1, -1.5, 3, 1.5],
    warehouse=[-1.35, -3.2, -0.55, -2.45],
    robotics=[-40, -40, 40, 40],
    traffic=[-16, 3, 16, 10],
    safety=[0.6, 1.1, 2.4, 2.7],
)
BOXES = [
    "region",
    "measurement",
    "people",
    "warehouse",
    "robotics",
    "traffic",
    "safety",
]


def validate(q):
    if not isinstance(q, dict) or set(q) - set(DEFAULT):
        raise ValueError("Unknown profile field")
    v = {**DEFAULT, **q}

    def num(x, a, b):
        return type(x) in (int, float) and a <= x <= b

    if (
        v["units"] not in ("m", "mm")
        or not isinstance(v["axes"], str)
        or v["axes"] not in AXES
    ):
        raise ValueError("Select source axes and units")
    if not num(v["height"], 0.3, 3):
        raise ValueError("Height must be 0.30–3.00 m")
    for k in ("roll", "pitch", "yaw"):
        if not num(v[k], -180, 180):
            raise ValueError("Use angles within ±180 degrees")
    for k in BOXES + ["z"]:
        box = v[k]
        if (
            not isinstance(box, list)
            or len(box) != (2 if k == "z" else 4)
            or not all(num(n, -40, 40) for n in box)
        ):
            raise ValueError("Check " + k + " coordinates (±40 m)")
        if k == "z":
            if box[1] - box[0] < 0.05:
                raise ValueError("Check height band")
            continue
        x, y, u, w = box
        if min(u - x, w - y) < (
            0.5 if k in ("safety", "warehouse", "people") else 0.05
        ):
            raise ValueError("Check minimum and maximum for " + k)
        if k in ("people", "warehouse", "safety") and max(map(abs, box)) > 7:
            raise ValueError(k + " requires coordinates within ±7 m")
        if k == "traffic" and (
            abs(x + u) > 1e-6
            or not 10 <= u <= 40
            or not 5.2 <= w - y <= 10
            or abs(y) > 25
        ):
            raise ValueError(
                "Road: use symmetric X ±10–40 m, Y span 5.2–10 m, |min Y| ≤25 m"
            )
    validate_shapes(v)
    return v


def rotation(roll, pitch, yaw):
    r, p, y = np.radians([roll, pitch, yaw])
    a, b, c = np.cos([r, p, y])
    d, e, f = np.sin([r, p, y])
    return (
        np.array([[c, -f, 0], [f, c, 0], [0, 0, 1]])
        @ np.array([[b, 0, e], [0, 1, 0], [-e, 0, b]])
        @ np.array([[1, 0, 0], [0, a, -d], [0, d, a]])
    )


def inside(a, box):
    x, y, u, v = box
    return (a[:, 0] >= x) & (a[:, 0] <= u) & (a[:, 1] >= y) & (a[:, 1] <= v)


def plane(a):
    # Equalise point density in XY and vote on independent patches.
    x, y, z = a.T
    d = np.hypot(x, y)
    a = a[(d > 0.6) & (d < 8) & (z < 0.75) & (z > -4.5)]
    if len(a) < 120:
        return None
    keys = np.floor(a[:, :2] * 5).astype(np.int32)
    _, i = np.unique(keys[:, 0] * 128 + keys[:, 1], return_index=True)
    if len(i) < 90:
        return None
    rng = np.random.default_rng(34)
    a = a[rng.choice(i, min(1400, len(i)), replace=False)].astype(float)
    p, q, r = a[rng.integers(len(a), size=(3, 256))]
    n = np.cross(q - p, r - p)
    n *= np.sign(n[:, 2:])
    n /= np.maximum(1e-8, np.linalg.norm(n, axis=1, keepdims=True))
    h = -np.sum(n * p, axis=1)
    good = (n[:, 2] > 0.94) & (h >= 0.3) & (h <= 3)
    if not good.any():
        return None
    n, h = n[good], h[good]
    residual = a @ n.T + h
    scores = (abs(residual) < 0.05).sum(axis=0)
    j = int(np.argmax(scores))
    mask = abs(residual[:, j]) < 0.05
    for _ in range(2):
        if mask.sum() < 65:
            return None
        s = a[mask]
        normal = np.linalg.svd(s - s.mean(0), full_matrices=False)[2][-1]
        if normal[2] < 0:
            normal = -normal
        height = -float(s.mean(0) @ normal)
        err = a @ normal + height
        mask = abs(err) < 0.05
    if (
        not 0.3 <= height <= 3
        or normal[2] < 0.94
        or mask.mean() < 0.23
        or mask.sum() < 65
        or (err < -0.12).mean() > 0.05
        or np.linalg.eigvalsh(np.cov(a[mask, :2].T))[0] < 0.23
    ):
        return None
    if np.any((scores > 0.7 * mask.sum()) & (abs(h - height) > 0.18)):
        return None
    return [
        height,
        math.degrees(math.atan2(normal[1], normal[2])),
        -math.degrees(math.asin(normal[0])),
        float(mask.mean()),
        float(np.sqrt(np.mean(err[mask] ** 2))),
    ]


class Setup:
    def __init__(self, mode, profile, factory):
        self.profile = v = validate(profile)
        self.mode = mode
        self.factory = factory
        self.engine = factory(mode, v)
        self.rot = rotation(v["roll"], v["pitch"], v["yaw"]).astype(np.float32)
        self.basis = AXES[v["axes"]].astype(np.float32)
        self.last = -1
        self.planes = []
        from semantics import Scene

        self.scene = Scene(mode, v)
        self.cal = dict(
            status=(
                "Moving sensor · manual setup"
                if mode != "fixed"
                else "Looking for a floor"
            )
        )

    def __call__(self, xyz, t):
        v = self.profile
        raw = xyz @ self.basis.T
        if self.mode == "fixed" and t - self.last >= 0.7:
            self.last = t
            self.planes = (self.planes + [plane(raw)])[-5:]
            valid = [p for p in self.planes if p is not None]
            self.cal = dict(status="Insufficient floor evidence", votes=len(valid))
            if len(valid) >= 4 and self.planes[-1] is not None:
                vals = np.array(valid)
                if (np.ptp(vals[:, :3], axis=0) < [0.045, 0.8, 0.8]).all():
                    h, r, p, support, rms = np.median(vals, axis=0).tolist()
                    self.cal = dict(
                        status="Review floor candidate",
                        height=round(h, 3),
                        roll=round(r, 2),
                        pitch=round(p, 2),
                        support=round(support, 3),
                        rms_mm=round(rms * 1000, 1),
                        votes=len(valid),
                    )
                else:
                    self.cal = dict(status="Inconsistent planes")
        a = raw @ self.rot.T
        a = a[inside(a, v["region"])]
        if len(a) < 100:
            self.engine = None
            self.scene.__init__(self.mode, v)
            result = dict(apps={k: "Insufficient returns in region" for k in BOXES[1:]})
        else:
            if self.engine is None:
                self.engine = self.factory(self.mode, v)
            result = self.engine(a, t)
            result["semantic"] = self.scene.update(
                a,
                t,
                result.get("trajectory") or result.get("apps", {}).get("trajectory"),
            )
        result.update(
            calibration=self.cal,
            selected=len(a),
            xy=a[:: max(1, (len(a) + 699) // 700), :2].round(3).tolist(),
        )
        return result

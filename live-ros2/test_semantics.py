"""Reproducible synthetic XYZ scenes. All coordinates are in metres."""

import unittest
import numpy as np
from semantics import Scene
from site_setup import DEFAULT, validate


def fixture(k, i):
    points = []

    def face(a, b, y, levels):
        points.extend((x, y, z) for x in np.arange(a, b, 0.055) for z in levels)

    levels = np.arange(0.25, 2.15, 0.17)
    if k == "aisle":
        for y in [-1.28, 1.28]:
            face(-4, 4, y, levels)
    elif k == "rack":
        face(1, 3.6, -2.3, [0.26, 0.91, 1.61, 2.15])
        for x in [1, 3.45]:
            face(x, x + 0.14, -2.3, np.arange(0.22, 2.25, 0.07))
    elif k == "car":
        face(-8, 8, -5, levels)
        if i >= 14:
            x = (i - 19) * 0.95
            for y in [2.22, 3.92]:
                face(x - 2, x + 2, y, [0.3, 0.85, 1.5])
            for xx in [x - 2, x + 2]:
                points.extend(
                    (xx, y, z)
                    for y in np.arange(2.22, 3.93, 0.13)
                    for z in [0.3, 0.85, 1.5]
                )
    else:
        face(-4, -0.68, 1.35, levels)
        face(0.68, 4, 1.35, levels)
        if k == "walk" and i >= 14:
            for y in [1.35 + 0.29 * (i - 19)]:
                face(-0.21, 0.22, y, np.arange(0.3, 1.72, 0.15))
    a = np.array(points, dtype="f4")
    a[:, 2] -= 0.85
    return a


def run_scene(k, n=25, theta=0):
    s = Scene("fixed", DEFAULT)
    for i in range(n):
        a = fixture(k, i)
        if theta:
            c, d = np.cos(theta), np.sin(theta)
            a[:, :2] = a[:, :2] @ np.array([[c, -d], [d, c]])
        out = s.update(a, i * 0.2)
        for q in out["plans"].values():
            validate(q["patch"])
    return out, a


class Cases(unittest.TestCase):
    def test_tasks(self):
        for k, task in [
            ("rack", "warehouse"),
            ("rack", "measurement"),
            ("aisle", "robotics"),
            ("walk", "people"),
            ("car", "traffic"),
            ("door", "safety"),
        ]:
            with self.subTest(k=k, task=task):
                r, _ = run_scene(k)
                self.assertIn(task, r["plans"])

    def test_cross(self):
        r, _ = run_scene("walk")
        self.assertEqual({i["key"] for i in r["items"]}, {"person", "door"})
        self.assertTrue(next(i for i in r["items"] if i["key"] == "door")["path"])

    def test_motion(self):
        r, _ = run_scene("car")
        self.assertIn("vehicle", [i["key"] for i in r["items"]])
        self.assertLess(abs(r["plans"]["traffic"]["patch"]["roadGate"]), 1)

    def test_stationary(self):
        r, _ = run_scene("door")
        self.assertFalse(any(i["path"] for i in r["items"]))

    def test_reset(self):
        s = Scene("fixed", DEFAULT)
        for i in range(25):
            s.update(fixture("walk", i), i * 0.2)
        self.assertFalse(s.update(fixture("walk", 23), 10)["items"])

    def test_no_ego_confusion(self):
        s = Scene("vehicle", DEFAULT)
        for i in range(10):
            r = s.update(
                fixture("car", i + 14),
                i * 0.2,
                dict(valid=True, xy_m=[i, 0], yaw_rad=0),
            )
        self.assertEqual(list(r["plans"]), ["robotics"])

    def test_stale(self):
        s = Scene("fixed", DEFAULT)
        for i in range(62):
            r = s.update(fixture("walk" if i < 25 else "door", i), i * 0.2)
        self.assertFalse(any(p["path"] for p in r["items"]))

    def test_rotations(self):
        for k, task in [
            ("walk", "people"),
            ("rack", "warehouse"),
            ("aisle", "robotics"),
        ]:
            for angle in [30, 60, 90, 120, 150]:
                with self.subTest(k=k, angle=angle):
                    self.assertIn(
                        task, run_scene(k, theta=np.radians(angle))[0]["plans"]
                    )

    def test_wall(self):
        a = fixture("door", 0)
        a[a[:, 0] > 0, 0] -= 1.32
        s = Scene("fixed", DEFAULT)
        for i in range(20):
            r = s.update(a, i * 0.2)
        self.assertNotIn("door", [x["key"] for x in r["items"]])

    def test_near_sensor(self):
        a = fixture("door", 0)
        a[:, 1] -= 1.3
        s = Scene("fixed", DEFAULT)
        for i in range(20):
            r = s.update(a, i * 0.2)
        self.assertNotIn("door", [x["key"] for x in r["items"]])

    def test_tracks_without_opening(self):
        s = Scene("fixed", DEFAULT)
        for i in range(25):
            a = fixture("walk", i)
            a[len(fixture("door", 0)) :, 0] += 2.4
            r = s.update(a, i * 0.2)
        self.assertFalse(next(p for p in r["items"] if p["key"] == "door")["path"])

    def test_short(self):
        for k in ["walk", "car", "aisle", "rack"]:
            self.assertFalse(run_scene(k, 7)[0]["plans"])

    def test_wrong_heading(self):
        self.assertNotIn("traffic", run_scene("car", theta=np.pi / 2)[0]["plans"])

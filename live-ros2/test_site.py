from unittest import TestCase
import numpy as np
from cloud_stream import decode
from test_stream import cloud
from dashboard import Checks
from site_setup import AXES, DEFAULT, BOXES, validate, Setup, rotation, inside, plane


def floor(height=1.23, roll=6, pitch=-4, seed=4):
    r = np.random.default_rng(seed)
    a = r.uniform(-4, 4, (3600, 3))
    a[:, 2] = r.normal(-height, 0.009, len(a))
    a[:400, 2] += r.uniform(0.2, 3, 400)
    return (a @ rotation(roll, pitch, 0)).astype("f4")


class SiteTests(TestCase):
    def test_floor(self):
        for r, p in [(0, 0), (5, -7), (-10, 8)]:
            s = Setup("fixed", {}, Checks)
            for i in range(5):
                c = s(floor(1.23, r, p, seed=i), i)["calibration"]
            self.assertAlmostEqual(c["height"], 1.23, delta=0.012)
            self.assertAlmostEqual(c["pitch"], p, delta=0.15)
            self.assertAlmostEqual(c["roll"], r, delta=0.15)
            self.assertEqual(s.profile["height"], 0.85)

    def test_wall_and_sparse(self):
        self.assertIsNone(plane(floor()[:30]))
        a = floor()
        a[:, 0] = 1.0
        self.assertIsNone(plane(a))

    def test_moving(self):
        r = Setup("vehicle", {}, Checks)
        for i in range(6):
            self.assertNotIn("height", r(floor(), i)["calibration"])

    def test_conflict(self):
        r = Setup("fixed", {}, Checks)
        for i in range(7):
            self.assertNotIn("height", r(floor(1 + i % 2 * 0.2), i)["calibration"])

    def test_empty_roi(self):
        s = Setup("fixed", dict(region=[-2, -2, 2, 2]), Checks)
        self.assertTrue(s(floor(), 0)["selected"] > 100)
        m = s(floor() + 20, 1)
        self.assertEqual(m["selected"], 0)
        self.assertTrue(all("Insufficient" in v for v in m["apps"].values()))
        self.assertTrue(s(floor(), 2)["selected"] > 100)

    def test_validate(self):
        for q in [
            dict(height=True),
            dict(height=float("nan")),
            dict(roll=-182),
            dict(yaw=None),
            dict(axes="XYZ"),
            dict(units="cm"),
            dict(z=[1, 0]),
            dict(traffic=[1, 2, 3, 4]),
            dict(bogus=1),
            dict(people=[0, 0, 0.1, 1]),
        ]:
            with self.assertRaises(ValueError):
                validate(q)
        for k in BOXES:
            with self.assertRaises(ValueError):
                validate({k: [1, 2, 1, 4]})

    def test_mm(self):
        m = cloud()
        a = np.frombuffer(m.data, "<f4")
        a[:] *= 10000
        np.testing.assert_allclose(decode(m, 0.001)[0], [10, 20, 30], rtol=1e-6)

    def test_basis(self):
        for name, m in AXES.items():
            np.testing.assert_allclose(m @ m.T, np.eye(3))
            self.assertAlmostEqual(np.linalg.det(m), 1)
        np.testing.assert_allclose(AXES["RDF"] @ [2, 3, 1], [1, -2, -3])
        np.testing.assert_allclose(AXES["RFU"] @ [2, 1, 3], [1, -2, 3])
        np.testing.assert_allclose(AXES["FRD"] @ [1, 2, 3], [1, -2, -3])
        np.testing.assert_allclose(rotation(0, 0, 90) @ [1, 0, 0], [0, 1, 0], atol=1e-7)

    def test_regions(self):
        a = np.tile([2.25, 0, 0], (200, 1))
        out = Setup("fixed", {}, Checks)(a, 0)
        self.assertIn("200 zone", out["apps"]["measurement"])
        for k in ["measurement", "people", "warehouse", "robotics", "safety"]:
            x = Setup("fixed", {k: [2, -1, 3, 1]}, Checks)(a, 0)["apps"]
            y = Setup("fixed", {k: [3, -1, 4, 1]}, Checks)(a, 0)["apps"]
            self.assertNotEqual(x[k], y[k])
        self.assertIn(
            "200 lane",
            Setup("fixed", dict(traffic=[-12, -3, 12, 3]), Checks)(a, 0)["apps"][
                "traffic"
            ],
        )

    def test_limit(self):
        self.assertEqual(
            inside(
                np.array([[2.0, -0.4], [3, 0.4], [3.01, 0.4]]), DEFAULT["measurement"]
            ).tolist(),
            [True, True, False],
        )

    def test_height(self):
        a = np.tile([2.25, 0, -1.6], (200, 1))
        self.assertIn("0 zone", Setup("fixed", {}, Checks)(a, 0)["apps"]["measurement"])
        self.assertIn(
            "200 zone",
            Setup("fixed", dict(height=1.7), Checks)(a, 0)["apps"]["measurement"],
        )

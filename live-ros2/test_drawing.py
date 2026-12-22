"""Public geometry tests with no sensor or ROS dependency."""

from unittest import TestCase
import numpy as np
from site_setup import validate, Setup
from dashboard import Checks
from drawing import templates, gate, strip, contains, fence, rectangle


class Drawing(TestCase):
    def test_templates(self):
        all_scenes = templates()
        self.assertEqual(len(all_scenes), 12)
        for name in (
            "people",
            "warehouse",
            "robotics",
            "measurement",
            "traffic",
            "safety",
        ):
            self.assertEqual(sum(row[0] == name for row in all_scenes), 2)
        for task, name, tip, patch in all_scenes:
            self.assertIn(task, patch)
            x = validate(patch)
            self.assertGreater(len(tip), 20)
            self.assertEqual(x["height"], 0.85)

    def test_default_gate(self):
        self.assertEqual(gate(validate({})), [2, -1.5, 2, 1.5])
        self.assertEqual(gate(validate(dict(people=[1, -1, 4, 1]))), [2.5, -1, 2.5, 1])

    def test_custom_gate(self):
        line = [1, -1, 3, 1]
        v = validate(dict(countLine=line))
        pts = np.array([[1, -1], [2, 0], [3, 1], [4, 2], [2, 1]])
        self.assertEqual(strip(pts, gate(v)).tolist(), [True, True, True, False, False])

    def test_lines(self):
        for line in [
            [1, 1, 1, 1.4],
            [0, 0, 8, 1],
            [1, 1, 2],
            [],
            [True, 1, 2, 3],
            [0, 0, float("nan"), 3],
        ]:
            with self.assertRaises(ValueError):
                validate(dict(countLine=line))

    def test_road_margin(self):
        for x in [-11, 11, True, float("nan"), None]:
            with self.assertRaises(ValueError):
                validate(dict(roadGate=x))
        with self.assertRaises(ValueError):
            validate(dict(traffic=[-10, 0, 10, 6], roadGate=6))

    def test_concave(self):
        p = templates()[-1][-1]["danger"]
        pts = np.array([[1.5, 2], [2.5, 2], [1.5, -2], [0, 0], [2, 2]])
        self.assertEqual(contains(pts, p).tolist(), [False, True, True, False, True])
        np.testing.assert_equal(contains(pts, p[::-1]), contains(pts, p))

    def test_invalid_fences(self):
        for p in [
            [],
            [[0, 0], [1, 1]],
            [[0, 0], [3, 2], [0, 2], [2, 0]],
            [[0, 0], [1, 0], [2, 0], [1, 1]],
            [[0, 0], [6, 6], [0, 2]],
            [[0, 0], [1, 0], [1, 0], [1, 1]],
            [[0, 0], [float("nan"), 2], [1, 1]],
            [[0, 0], [1, 1], [0, 1]] * 5,
        ]:
            for key in ("danger", "perimeter"):
                with self.assertRaises(ValueError):
                    validate({key: p})

    def test_public_geometry(self):
        a = np.tile([2.0, 0.0, 0.0], (200, 1))

        def app(k, **v):
            return Setup("fixed", v, Checks)(a, 0)["apps"][k]

        self.assertIn("200 on line", app("people"))
        self.assertIn("0 on line", app("people", countLine=[4, -1, 4, 1]))
        self.assertIn(
            "200 on line", app("traffic", traffic=[-12, -3, 12, 3], roadGate=2)
        )
        self.assertIn(
            "Nearest return 2.00", app("safety", danger=rectangle([1, -1, 3, 1]))
        )
        self.assertIn(
            "0 inside perimeter", app("safety", perimeter=rectangle([-3, -1, -1, 1]))
        )

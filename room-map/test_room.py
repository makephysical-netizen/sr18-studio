"""Run with python3 -m unittest -v test_room. Does not import ROS."""

import math
import unittest

import numpy as np

from inspect_room import decode, inspect
from room import ROOM, beams, check_scan, cloud, measure, path, pgm, rays, score


def rectangle(width=160, height=120, pad=8):
    grid = np.full((height + 2 * pad + 1, width + 2 * pad + 1), -1, dtype=np.int8)
    grid[pad:-pad, pad:-pad] = 0
    grid[pad:-pad, [pad, -pad - 1]] = 100
    grid[[pad, -pad - 1], pad:-pad] = 100
    return grid


def segments(plain):
    # Alternate implementation using a list of line segments, in global metres.
    x = [(-4, -3, 3), (4, -3, 3)]
    y = [(-3, -4, 4), (3, -4, 4)]
    if not plain:
        x = x[:1] + [
            (4, -3, -0.4),
            (4, 0.4, 3),
            (4.5, -0.4, 0.4),
            (-2, 3, 3.5),
            (-1.2, 3, 3.5),
        ]
        y = y[:1] + [
            (3, -4, -2),
            (3, -1.2, 4),
            (3.5, -2, -1.2),
            (-0.4, 4, 4.5),
            (0.4, 4, 4.5),
        ]
    for a, b, c, d in [(-2.95, -2.58, 0.55, 0.96), (2.53, 2.89, -1.55, -0.9)]:
        x.extend([(a, c, d), (b, c, d)])
        y.extend([(c, a, b), (d, a, b)])
    return x, y


def independent(pose, bearing, walls):
    px, py, yaw = pose
    dx, dy = math.cos(yaw + bearing), math.sin(yaw + bearing)
    result = []
    for origin, ray, side, rise, edges in [
        (px, dx, py, dy, walls[0]),
        (py, dy, px, dx, walls[1]),
    ]:
        if abs(ray) < 1e-14:
            continue
        for q, lo, hi in edges:
            r = (q - origin) / ray
            if r > 0 and lo <= side + r * rise <= hi:
                result.append(r)
    return min(result)


class RoomTests(unittest.TestCase):
    def test_reference_loop(self):
        for hz, count in [(5, 81), (10, 161)]:
            samples = list(path(hz))
            self.assertEqual(len(samples), count)
            np.testing.assert_allclose(samples[0], samples[-1], atol=1e-12)
            self.assertGreater(np.ptp(np.array(samples)[:, 0]), 3)
            self.assertGreater(np.ptp(np.array(samples)[:, 2]), 0.5)

    def test_independent_intersections(self):
        for plain in (False, True):
            walls = segments(plain)
            for hz in (5, 10):
                for pose in list(path(hz))[::8]:
                    a, r = rays(pose[:2], pose[2], beams(hz), plain)
                    other = [independent(pose, theta, walls) for theta in a]
                    np.testing.assert_allclose(r, other, rtol=1e-11, atol=1e-11)

    def test_wrong_frequency_and_invalid_viewpoints(self):
        for bad in (0, 6, 20, True, "5", 5.0):
            with self.assertRaises(ValueError):
                beams(bad)
        for at in [(0, 3), (0, -4), (-2.75, 0.6), (float("nan"), 0)]:
            with self.assertRaises(ValueError):
                rays(at, 0, 300)

    def test_project_all_bins(self):
        for hz in (5, 10):
            cols = beams(hz)
            for pose in path(hz):
                xyz, wanted = cloud(pose, hz)
                self.assertEqual(xyz.shape, (cols * 18, 3))
                x, y, z = xyz.astype(float).T
                self.assertTrue(np.isfinite(xyz).all())
                self.assertGreaterEqual(z.min(), -0.85001)
                self.assertLessEqual(z.max(), 2.15001)
                keep = (z >= -0.15) & (z <= 0.35)
                bins = np.floor((np.arctan2(y, x) + math.pi) * cols / math.tau).astype(
                    int
                )
                projected = np.full(cols, np.inf)
                np.minimum.at(projected, bins[keep], np.hypot(x, y)[keep])
                self.assertLess(check_scan(projected, wanted), 1e-5)

    def test_invalid_scan(self):
        _, r = cloud((0, 0, 0), 5)
        for b in [r[:-1], r[:-2], np.roll(r, 1), r[:, None], r * 0.99, r * 0]:
            with self.assertRaises(ValueError):
                check_scan(b, r)
        for value in [math.nan, math.inf, -math.inf, 0]:
            b = r.copy()
            b[0] = value
            with self.assertRaises(ValueError):
                check_scan(b, r)

    def test_measure_padded(self):
        for pad in (1, 8, 24):
            grid = rectangle(pad=pad)
            self.assertTrue(score(grid, 0.05)["passed"])
            self.assertEqual(measure(grid, 0.05)["spacing_m"], list(ROOM))
        self.assertTrue(score(rectangle(320, 240), 0.025)["passed"])

    def test_measure_does_not_assume_size(self):
        grid = rectangle(148, 132)
        actual = score(grid, 0.05)
        self.assertFalse(actual["passed"])
        np.testing.assert_allclose(actual["signed_error_m"], [-0.6, 0.6])
        self.assertTrue(score(grid, 0.05, (7.4, 6.6))["passed"])

    def test_edges_are_measured_separately(self):
        g = rectangle()
        self.assertEqual(score(g, 0.05)["lower_edge_lengths_m"], [8.0, 6.0])
        g[8, 71] = -1
        result = score(g, 0.05)
        self.assertEqual(result["spacing_m"], [8.0, 6.0])
        self.assertEqual(result["lower_edge_lengths_m"], [None, 6.0])
        self.assertFalse(result["passed"])
        g = rectangle()
        g[8, 8] = -1
        result = score(g, 0.05)
        np.testing.assert_allclose(result["lower_edge_errors_m"], [-0.05, -0.05])
        self.assertTrue(result["passed"])

    def test_wrong_units(self):
        self.assertFalse(score(rectangle(), 0.005)["passed"])
        for bad in (0, -1, math.nan, math.inf, 50, True, None):
            with self.assertRaises(ValueError):
                measure(rectangle(), bad)

    def test_missing_walls(self):
        grid = rectangle()
        # 160 x 120 pixels look exactly right, but the top and right faces are absent.
        crop = grid[8:-9, 8:-9]
        self.assertEqual(crop.shape, (120, 160))
        with self.assertRaises(ValueError):
            score(crop, 0.05)
        for line in (
            (8, slice(None)),
            (-9, slice(None)),
            (slice(None), 8),
            (slice(None), -9),
        ):
            g = grid.copy()
            g[line] = -1
            with self.assertRaises(ValueError):
                score(g, 0.05)

    def test_incomplete_or_ambiguous_map(self):
        g = rectangle()
        g[8:-8, 90] = 100
        with self.assertRaises(ValueError):
            score(g, 0.05)
        g = rectangle()
        g[17:-17, 17:-17] = -1
        with self.assertRaises(ValueError):
            score(g, 0.05)
        g = rectangle()
        g[8, 8:78] = -1
        with self.assertRaises(ValueError):
            score(g, 0.05)

    def test_malformed(self):
        g = rectangle()
        for a in [
            g.astype(float),
            np.zeros((300,)),
            g[:9],
            np.full_like(g, 100),
            np.zeros_like(g),
            np.full_like(g, -1),
            np.full_like(g, -3),
            np.full_like(g, 101),
        ]:
            with self.assertRaises(ValueError):
                measure(a, 0.05)

    def test_read_export(self):
        g = rectangle()
        g[17, 42] = 100
        raw = pgm(g)
        pixels = raw.split(b"\n", 3)[3]
        for header in [
            b"P5\n177 137\n255\n",
            b"P5\r\n# ignored\r\n177 137\r\n255\r\n",
            b"P5 # room\n177\t137\n# another comment\n255\n",
        ]:
            np.testing.assert_array_equal(decode(header + pixels), g)
            np.testing.assert_array_equal(
                decode(header + pixels.replace(b"\xfe", b"\xff")), g
            )
        self.assertEqual(inspect(decode(raw), 0.05)["spacing_m"], [8.0, 6.0])
        self.assertEqual(inspect(decode(raw), 0.025)["spacing_m"], [4.0, 3.0])
        self.assertIn("measurement_error", inspect(decode(pgm(g[8:-9, 8:-9])), 0.05))

    def test_invalid_pgm(self):
        raw = pgm(rectangle())
        for data in [
            b"",
            raw[:11],
            raw[:-1],
            raw + b"\n",
            b"P2" + raw[2:],
            raw.replace(b"255", b"65535"),
            raw.replace(b"177", b"2177"),
            b"P5\n#" + b"x" * 4096 + raw,
            raw[:-1] + b"\x80",
            b"P5\n1 1\n255\n\0",
            b"P5\n# no newline",
            b"P5\n-10 10\n255\n",
        ]:
            with self.assertRaises(ValueError):
                decode(data)
        for bad in [0, -0.05, 0.00000099, 1.0001, math.nan, math.inf]:
            with self.assertRaises(ValueError):
                inspect(rectangle(), bad)

    def test_threshold_boundaries(self):
        self.assertTrue(score(rectangle(158, 122), 0.05)["passed"])
        self.assertFalse(score(rectangle(157, 122), 0.05)["passed"])
        for value in [40, 64]:
            g = rectangle()
            g[g == 100] = value
            with self.assertRaises(ValueError):
                measure(g, 0.05)

    def test_saved_image_orientation(self):
        grid = rectangle()
        grid[18, 26] = 100
        raw = pgm(grid)
        magic, sz, mx, pixels = raw.split(b"\n", 3)
        self.assertEqual((magic, sz, mx), (b"P5", b"177 137", b"255"))
        img = np.frombuffer(pixels, dtype="u1").reshape(grid.shape)
        self.assertEqual(int(img[-19, 26]), 0)
        self.assertEqual(int(img[18, 26]), 254)
        self.assertEqual(int(img[0, 0]), 205)


if __name__ == "__main__":
    unittest.main()

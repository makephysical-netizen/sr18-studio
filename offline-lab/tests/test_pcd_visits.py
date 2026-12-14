"""The fixed-scene example must not turn missed detections into crossings."""

import csv
import importlib.util
import json
import random
from pathlib import Path
import tempfile
import unittest

from sr18_lab import exchange, zones
from sr18_lab.common import csv_out, digest
from sr18_lab.pcd import read_pcd

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("pcd_visits", ROOT / "examples/pcd_visits.py")
example = importlib.util.module_from_spec(spec)
spec.loader.exec_module(example)


def load(path):
    with path.open(newline="", encoding="utf-8") as source:
        return list(csv.DictReader(source))


class Sequence(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name) / "new experiment"
        self.out = Path(tmp.name) / "run"
        example.sample(self.d)
        self.rows = load(self.d / "sequence.csv")

    def evaluate(self, file="sequence.csv", **params):
        cfg = dict(pose=exchange.Pose("local"), zone=zones.Zone(), heights=(0.3, 1.2))
        return example.run(self.d / file, self.out, **{**cfg, **params})

    def custom(self, rows, name="custom.csv"):
        csv_out(self.d / name, example.MANIFEST, rows)
        return name

    def test_clean_reference_events(self):
        v = self.evaluate(truth=self.d / "truth.csv")
        self.assertEqual(v["score"], dict(matched=4, missed=0, extra=0, duplicates=0))
        self.assertEqual((v["scan_frames"], v["detections"], v["segments"]), (17, 34, 2))
        self.assertEqual(v["visits"]["inside_ns"], 3_600_000_000)
        self.assertEqual(v["visits"]["through"], 2)
        self.assertEqual(v["scene_gap_ns"], 0)
        self.assertTrue(v["fits_browser_limits"])
        self.assertFalse(v["physical_accuracy_verified"])
        self.assertEqual(len(load(self.out / "tracks.csv")), 34)
        self.assertEqual(
            json.loads((self.out / "report.json").read_text()), json.loads(json.dumps(v))
        )
        self.assertTrue(all(int(r["small"]) == 1 for r in load(self.out / "frames.csv")[2:]))

    def test_gap_breaks_both_links(self):
        v = self.evaluate("gap.csv")
        self.assertEqual(v["scene_gap_ns"], 400_000_000)
        self.assertEqual((v["segments"], v["ended_segments"]), (4, 2))
        self.assertEqual(v["visits"]["entries"], 0)
        self.assertEqual(v["visits"]["partial_starts"], 2)
        self.assertEqual(v["visits"]["through"], 0)
        self.assertEqual(v["visits"]["exits"], 2)
        self.assertEqual(
            [r["movement"] for r in load(self.out / "visits/events.csv")], ["open_start"] * 2
        )
        self.assertEqual(len(load(self.out / "visits/unknown.csv")), 2)
        self.assertTrue(
            all(
                not r["x_m"] and not r["y_m"]
                for r in load(self.out / "tracks.csv")
                if r["visible"] == "0"
            )
        )

    def test_adjacent_gaps_are_not_double_counted(self):
        rows = list(self.rows)
        for i in (6, 7):
            rows[i] = dict(rows[i], role="missing", file="")
        result = self.evaluate(self.custom(rows))
        self.assertEqual(result["scene_gap_ns"], 600_000_000)
        self.assertEqual(result["ended_segments"], 2)
        self.assertEqual(result["visits"]["entries"], 0)

    def test_large_time_jump_resets(self):
        rows = self.rows[:5] + self.rows[8:]
        v = self.evaluate(self.custom(rows))
        self.assertEqual(v["long_gaps"], 1)
        self.assertEqual(v["scene_gap_ns"], 800_000_000)
        self.assertEqual(v["visits"]["entries"], 0)

    def test_stationary_empty_scene_is_not_a_confirmed_zero(self):
        v = self.evaluate(
            self.custom([dict(x, file=self.rows[0]["file"]) for x in self.rows]),
            truth=self.d / "truth.csv",
        )
        self.assertEqual(v["status"], "no_detections")
        self.assertIsNone(v["visits"])
        self.assertEqual(v["score"]["missed"], 4)
        self.assertFalse(v["fits_browser_limits"])
        self.assertFalse((self.out / "visits").exists())

    def test_one_disappearance_does_not_create_an_exit(self):
        rows = list(self.rows)
        rows[9] = dict(rows[9], file=self.rows[0]["file"])
        v = self.evaluate(self.custom(rows))
        self.assertEqual(v["visits"]["through"], 0)
        self.assertEqual(v["visits"]["partial_starts"], 2)
        self.assertEqual(v["visits"]["partial_ends"], 2)
        self.assertEqual(v["scene_gap_ns"], 0)
        self.assertEqual(v["ended_segments"], 2)

    def test_refuse_wrong_time_or_reference_order(self):
        for i, rows in enumerate(
            [
                self.rows[2:],
                self.rows[:1],
                self.rows[:4] + self.rows[:1],
                [self.rows[0], self.rows[2], self.rows[2]],
                self.rows[:1] + self.rows[:1],
                self.rows[:3] + [dict(self.rows[4], role="empty")],
                self.rows[:2] + [dict(self.rows[2], role="missing", file="")],
                self.rows[:2] + [dict(self.rows[2], role="target")],
                [dict(self.rows[0], time_ns="0.5")] + self.rows[1:],
            ]
        ):
            with self.subTest(i=i), self.assertRaises(ValueError):
                self.evaluate(self.custom(rows, f"case{i}.csv"))
            self.assertFalse(self.out.exists())

    def test_refuse_unsafe_names_and_missing_with_file(self):
        for i, value in enumerate(
            ("../a.pcd", "x/y.pcd", "/tmp/a.pcd", "=.pcd", "x.csv", "a\\b.pcd", "")
        ):
            rows = self.rows[:2] + [dict(self.rows[2], file=value)]
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.evaluate(self.custom(rows, f"file{i}.csv"))
        with self.assertRaises(ValueError):
            self.evaluate(self.custom(self.rows[:2] + [dict(self.rows[2], role="missing")]))
        self.assertFalse(self.out.exists())

    def test_short_body_is_refused_without_creating_output(self):
        bad = self.d / "frame-014.pcd"
        bad.write_bytes(bad.read_bytes()[:-2])
        with self.assertRaises(ValueError):
            self.evaluate()
        self.assertFalse(self.out.exists())

    def test_no_overwrite(self):
        self.evaluate()
        checksum = digest(self.out / "tracks.csv")
        with self.assertRaises(FileExistsError):
            self.evaluate("gap.csv")
        with self.assertRaises(FileExistsError):
            example.sample(self.d)
        self.assertEqual(digest(self.out / "tracks.csv"), checksum)

    def test_speed_range_height_and_empty_support(self):
        for config in [
            dict(speed=0),
            dict(speed=-1),
            dict(speed=float("nan")),
            dict(heights=(1, 1)),
            dict(heights=(1.2, 0.3)),
            dict(heights=(20, 21)),
            dict(heights=(0, float("inf"))),
        ]:
            with self.subTest(config=config), self.assertRaises(ValueError):
                self.evaluate(**config)
        self.assertFalse(self.out.exists())

    def test_sdk_xyz_millimetres_with_order_permutations(self):
        rng = random.Random(203)
        for path in sorted(self.d.glob("*.pcd")):
            points = [
                (-z["y"] * 1000, z["x"] * 1000, z["z"] * 1000) for z in read_pcd(path.read_bytes())
            ]
            rng.shuffle(points)
            head = (
                "VERSION 0.7\nFIELDS x y z distance_cm\nSIZE 4 4 4 2\nTYPE F F F U\n"
                f"COUNT 1 1 1 1\nWIDTH {len(points) + 1}\nHEIGHT 1\nPOINTS {len(points) + 1}\nDATA ascii\n"
            )
            path.write_text(
                head + "".join(f"{x} {y} {z} 1\n" for x, y, z in points) + "0 0 0 0\n",
                encoding="ascii",
            )
        v = self.evaluate(pose=exchange.Pose("sdk", "mm"), truth=self.d / "truth.csv")
        self.assertEqual(v["score"]["matched"], 4)
        self.assertEqual(v["visits"]["through"], 2)

    def test_ros_binary_and_reimport(self):
        self.evaluate(pose=exchange.Pose("ros"))
        zones.export(self.out / "tracks.csv", self.out / "again")
        for filename in ["events.csv", "unknown.csv", "tracks.csv"]:
            self.assertEqual(
                digest(self.out / "visits" / filename), digest(self.out / "again" / filename)
            )

    def test_bad_truth_preserves_prior_inputs(self):
        capture = digest(self.d / "sequence.csv")
        with self.assertRaises(ValueError):
            self.evaluate(truth=self.d / "sequence.csv")
        self.assertFalse(self.out.exists())
        self.assertEqual(digest(self.d / "sequence.csv"), capture)


class Association(unittest.TestCase):
    def test_merge_is_not_an_identity_match(self):
        z = example.Segments(2, 450_000_000)
        z.update(0, [(-0.3, 0), (0.3, 0)])
        got = z.update(200_000_000, [(0, 0)])
        self.assertEqual((got["linked"], got["ambiguous"], got["lost"]), (0, 1, 2))
        self.assertEqual(set(z.active), {"c000003"})

    def test_split_starts_new_segments(self):
        z = example.Segments(2, 450_000_000)
        z.update(0, [(0, 0)])
        got = z.update(200_000_000, [(-0.3, 0), (0.3, 0)])
        self.assertEqual((got["linked"], got["ambiguous"], got["lost"]), (0, 2, 1))
        self.assertEqual(set(z.active), {"c000002", "c000003"})

    def test_one_far_link_is_refused(self):
        z = example.Segments(1, 450_000_000)
        z.update(0, [(0, 0)])
        got = z.update(200_000_000, [(1, 0)])
        self.assertEqual(got["lost"], 1)
        self.assertEqual(got["linked"], 0)
        with self.assertRaises(ValueError):
            z.update(200_000_000, [(1, 0)])

    def test_grid_boundaries_and_height(self):
        values = [-0.3, -0.2, -0.1, 0.0, 0.1, 0.2, 0.3]
        self.assertEqual([example.bin_index(x) for x in values], list(range(-3, 4)))
        self.assertEqual(example.bin_index(-0.3001), -4)
        points = [(0.15, -0.15, 0.3), (0.25, 0.01, 1.2), (0, 0, 1.2001), (0, 0, 0.2999)]
        self.assertEqual(example.grid(points * 3, (0.3, 1.2)), {(1, -2), (2, 0)})

    def test_cell_connectivity_noise_and_oversize(self):
        tiny = {(1, 3), (1, 4)}
        wide = {(i, 12) for i in range(13)}
        group = {(30, 30), (31, 31), (31, 32), (32, 33)}
        centers, filtered = example.clusters(tiny | wide | group)
        self.assertEqual(filtered, {"small": 1, "wide": 1})
        self.assertEqual(len(centers), 1)
        self.assertAlmostEqual(centers[0][0], 3.15)

    def test_crowding_has_an_explicit_limit(self):
        cells = {
            (4 * i + j, k) for i in range(example.MAX_CLUSTERS + 1) for j in (0, 1) for k in (0, 1)
        }
        with self.assertRaises(ValueError):
            example.clusters(cells)


if __name__ == "__main__":
    unittest.main()

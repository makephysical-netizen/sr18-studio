"""Offline checks for the public SR18 mount planner. Requires no hardware."""
import contextlib
import csv
import io
import json
import math
import random
import tempfile
import unittest
from pathlib import Path

import make_fixture as fixture
import mount as m


def ascii_pcd(rows, fields="x y z", types=None):
    n = len(rows)
    columns = len(fields.split())
    types = types or " ".join(["F"]*columns)
    return (f"VERSION 0.7\nFIELDS {fields}\nSIZE"+(" 4"*columns)+
            f"\nTYPE {types}\nWIDTH {n}\nHEIGHT 1\nPOINTS {n}\nDATA ascii\n"+
            "\n".join(rows)+"\n").encode()


def independent_box(ray, bounds):
    """Enumerate the six faces as a reference, without interval clipping."""
    if all(lo <= 0 <= hi for lo, hi in bounds):
        return 0.
    distances = []
    for j, v in enumerate(ray):
        if not v:
            continue
        for face in bounds[j]:
            t = face/v
            if t >= 0 and all(lo-1e-9 <= d*t <= hi+1e-9
                              for d, (lo, hi) in zip(ray, bounds)):
                distances.append(t)
    return min(distances, default=math.inf)


class Geometry(unittest.TestCase):
    def test_eight_models_twice(self):
        expected = {"upright": (17, 0), "tilted": (49, 0), "inverted": (34, 0),
                    "blocked": (0, 17), "rover": (121, 0), "table": (130, 0),
                    "slope": (65, 0), "side": (90, 65)}
        for key in m.PRESETS:
            scene = m.preset(key)
            result = m.predict(scene)
            self.assertEqual((result["clear"], result["body"]), expected[key])
            self.assertEqual(sum(result["rings"]), result["clear"])
            self.assertEqual(result["miss"]+result["support"], 10800)
            self.assertEqual(result, m.predict(json.loads(json.dumps(scene))))

    def test_angles(self):
        for key, vec, expected in [("yaw", (1, 0, 0), (0, 1, 0)),
                                   ("roll", (0, 1, 0), (0, 0, 1)),
                                   ("pitch", (1, 0, 0), (0, 0, -1))]:
            out = m.rotation({**m.preset(), key: 90})(vec)
            for a, b in zip(out, expected):
                self.assertAlmostEqual(a, b)
        self.assertAlmostEqual(m.transform(m.preset("inverted"))["xyzw"][0], 1.)

    def test_box_reference(self):
        rng = random.Random(2813)
        for _ in range(3000):
            center = [rng.uniform(-2, 2) for _ in range(3)]
            bounds = [(c-.8, c+.8) for c in center]
            ray = [rng.uniform(-1, 1) for _ in range(3)]
            self.assertAlmostEqual(m.intersect(ray, bounds), independent_box(ray, bounds))

    def test_parallel_and_tangent(self):
        bounds = [(1, 2), (-1, 1), (-1, 1)]
        self.assertEqual(m.intersect((1, 1, 1), bounds), 1)
        for v in [(0, 1, 1), (-1, 0, 0), (1, 1.0001, -1)]:
            self.assertEqual(m.intersect(v, bounds), math.inf)

    def test_first_stop(self):
        c = m.preset("blocked")
        self.assertAlmostEqual(m.obstruction(c)((1, 0, 0))[0], .28)
        self.assertEqual(m.obstruction(c)((0, 0, -1)), (.45, "ground"))
        self.assertEqual(m.classify(c, 1., (1., "body")), "body")
        self.assertEqual(m.classify(c, .08, (1., "body")), "range")
        self.assertEqual(m.classify(c, .15, (1., "body")), "clear")
        c["bodies"][0]["x"] = 4
        self.assertEqual(m.predict(c)["clear"], 17)

    def test_admissible_range(self):
        c = m.preset()
        for patch in [dict(far=1.), dict(near=3.)]:
            stats = m.predict({**c, **patch})
            self.assertEqual((stats["range"], stats["clear"]), (17, 0))

    def test_phase_and_wrap(self):
        c = m.preset()
        c["columns"] = 300
        self.assertEqual(len(m.prepare(c)), 5400)
        c["phase"] = 1.2
        self.assertEqual(m.predict(c), m.predict(dict(c, phase=0)))
        for degree, want in [(2.5, 1), (2.49999, 0), (-2.5, 0), (-2.5001, 71),
                             (177.5, 36), (180., 36), (-180., 36), (357.5, 0)]:
            self.assertEqual(m.sector(m.axes(degree)), want)

    def test_sampled_map(self):
        c = m.preset("side")
        rows = list(m.sector_map(c, 2, 2.4))
        self.assertEqual(len(rows), 144)
        for row in rows[::13]+[rows[108]]:
            ref = m.predict(c, row["front_m"], row["bearing_deg"])
            for key in ("support", "clear", "ground", "range", "body"):
                self.assertEqual(row[key], ref[key])

    def test_bad_scene(self):
        for change in [dict(front=0), dict(front=math.nan), dict(x=True),
                       dict(z=-1), dict(x=1, slope=34), dict(near=12),
                       dict(columns=200), dict(extra="x"), dict(inferred=True),
                       dict(bodies=[dict(m.POST, x=0)]), dict(bodies=[m.POST]*13)]:
            with self.assertRaises(ValueError):
                m.check({**m.preset(), **change})

    def test_angle_table(self):
        rows = m.grid(m.preset())
        for k, v in [(1, 14), (0, 10), (3, math.nan), (2, -9), (3, 360)]:
            with self.assertRaises(ValueError):
                a = [r.copy() for r in rows]
                a[1][k] = v
                m.profile(a)
        with self.assertRaises(ValueError):
            m.parse_angles("ring,wrong\n1,2")
        self.assertEqual(m.profile(rows), rows)


class Frames(unittest.TestCase):
    def setUp(self):
        self.c = m.preset()
        self.c["angles"] = m.grid(self.c)

    def test_demo_and_residual(self):
        r = m.observe(self.c, fixture.frame(), "ros")
        s = r["stats"]
        self.assertEqual((s["rows"], s["positive"], s["zero"]), (9990, 9402, 588))
        self.assertEqual((s["on_path"], s["near_surface"], s["no_return"]), (17, 16, 1))
        self.assertAlmostEqual(s["front_error_m"], .005, places=6)
        self.assertEqual(s["raw_columns"], 555)
        self.assertEqual(r["sectors"].count([0, 0]), 4)
        self.assertEqual(sum(sum(v) for v in r["sectors"]), s["rows"])

    def test_no_estimate_without_evidence(self):
        for name in ["blocked", "upright"]:
            c = m.preset(name)
            c["front"] = 1.2 if name == "upright" else 2.2
            stats = m.observe(c, fixture.frame(c["front"]), "ros")["stats"]
            self.assertIsNone(stats["front_error_m"])
            self.assertEqual(stats["on_path"], 0)

    def test_incompatible_axes(self):
        s = m.observe(self.c, fixture.frame(), "sdk")["stats"]
        self.assertGreater(s["conflicts"], 0)
        self.assertEqual((s["on_path"], s["directed_zero"]), (0, 0))
        with self.assertRaises(ValueError):
            m.estimate(fixture.frame(), "sdk")

    def test_infer_and_recheck(self):
        rows = m.estimate(fixture.frame(), "ros")
        for a, b in zip(rows, self.c["angles"]):
            for x, y in zip(a, b):
                self.assertAlmostEqual(x, y, places=5)
        c = dict(self.c, inferred=True, angles=rows)
        self.assertEqual(m.profile_kind(c), "inferred_from_points")
        self.assertEqual(m.observe(c, fixture.frame(2.2, 1), "ros")["stats"]["conflicts"], 0)

    def test_missing_angle_evidence(self):
        for data in [ascii_pcd(["1 2 3"]), ascii_pcd(["1 2 3 1 0"], "x y z channel azimuth_raw")]:
            with self.assertRaises(ValueError):
                m.estimate(data, "ros")
        s = m.observe(m.preset(), fixture.frame(), "ros")["stats"]
        self.assertEqual((s["unassigned_zero"], s["directed_zero"]), (588, 0))

    def test_origins_and_bad_rows(self):
        data = ascii_pcd(["0 0 0", "NaN 0 0", "0 0 1", "inf 0 0"])
        s = m.observe(self.c, data, "ros")["stats"]
        self.assertEqual((s["positive"], s["unknown"], s["invalid"], s["zero"]), (1, 1, 2, 0))
        self.assertEqual(m.point(dict(x=1, y=2, z=0), "sdk")[1][1], -1/math.sqrt(5))
        for patch in [dict(channel=4, ring=4), dict(azimuth_raw=36001),
                      dict(distance_cm=0), dict(distance_cm=500)]:
            self.assertEqual(m.point(dict(x=1, y=2, z=0, **patch), "ros")[0], "invalid")

    def test_malformed(self):
        a = ascii_pcd(["1 2 3"])
        b = fixture.frame()
        for data in [b"", a[:27], b[:-4], b+b"\0", a.replace(b"x y", b"x x"),
                     a.replace(b"ascii", b"binary_compressed"), a.replace(b"F F", b"I U"),
                     a.replace(b"POINTS 1", b"POINTS 0"), a.replace(b"1 2 3", b"1 2"),
                     a.replace(b"SIZE", b"COUNT 1 1 2\nSIZE"), a.replace(b"TYPE", b"TYPE Z\nTYPE")]:
            with self.assertRaises(ValueError):
                list(m.read_pcd(data))

    def test_duplicate_direction(self):
        data = ascii_pcd(["1 0 0 17 0 100"]*4+["0 0 0 17 0 0"],
                         "x y z channel azimuth_raw distance_cm")
        s = m.observe(dict(self.c, angles=[[i, 17-i, i-17, 0] for i in range(18)]),
                      data, "ros")["stats"]
        self.assertEqual((s["zero"], s["directed_zero"], s["unassigned_zero"]), (1, 0, 1))

    def test_measurement_groups(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)/"demo"
            fixture.create(root)
            scene = m.read_scene(root/"scene.json")
            self.assertEqual(m.parse_angles((root/"illustrative.csv").read_text()), scene["angles"])
            rows = m.compare_series(scene, root/"stations.csv")
            self.assertEqual(len(rows), 6)
            self.assertTrue(all(r["repeat_frames"] == 2 for r in rows))
            for r, want in zip(rows, [None, None, .005, -.007, .005, -.007]):
                self.assertAlmostEqual(r["front_error_m"], want, places=6)

    def test_station_guards(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)/"demo"
            fixture.create(root)
            path = root/"stations.csv"
            head, first, second = path.read_text().splitlines()[:3]
            for bad in [first, second.replace("2.2", "1.3").replace("1.2", "1.3"),
                        second.replace("-B.pcd", "-A.pcd"),
                        second.replace("demo-1-B.pcd", "../outside.pcd"),
                        second.replace("ros", "unknown"), second.replace("S1", "=X")]:
                path.write_text("\n".join([head, first, bad]))
                with self.assertRaises(ValueError):
                    m.compare_series(self.c, path)


class CommandLine(unittest.TestCase):
    def test_save_and_protect_existing(self):
        with tempfile.TemporaryDirectory() as td, contextlib.redirect_stdout(io.StringIO()):
            root = Path(td)
            pcd = root/"box.pcd"
            pcd.write_bytes(fixture.frame())
            out = root/"results"
            args = ["--estimate", "--pcd", str(pcd), "--axes", "ros", "-o", str(out)]
            m.main(args)
            study = json.loads((out/"report.json").read_text())
            self.assertEqual(study["profile"], "inferred_from_points")
            self.assertEqual(study["observations"]["stats"]["near_surface"], 16)
            with (out/"distance.csv").open() as f:
                self.assertEqual(len(list(csv.DictReader(f))), 15)
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                m.main(args)

    def test_missing_axes(self):
        for args in [["--pcd", "test.pcd"], ["--axes", "ros"], ["--estimate"]]:
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                m.main(args)


if __name__ == "__main__":
    unittest.main()

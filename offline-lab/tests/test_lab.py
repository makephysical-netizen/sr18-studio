"""End-to-end and failure-path checks. No external packages or hardware."""

import contextlib
import csv
import io
import json
import math
import random
import sqlite3
import struct
import tempfile
import unittest
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

from sr18_lab import (
    annotations as ann,
    cli,
    common,
    exchange as ex,
    motion,
    projection,
    sections,
    surfaces,
    trajectory as tr,
    visibility,
    world,
    zones,
)
from sr18_lab.pcd import read_pcd


class Case(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.root = Path(box.name) / "Lab with spaces"
        self.root.mkdir()
        self.out = self.root / "report"

    def call(self, *args, code=0):
        with (
            contextlib.redirect_stderr(io.StringIO()) as e,
            contextlib.redirect_stdout(io.StringIO()) as o,
        ):
            self.assertEqual(cli.main(list(map(str, args))), code, e.getvalue()[:220])
        if code == 2:
            self.assertTrue(e.getvalue().startswith("sr18-lab:"))
            return e.getvalue()
        return json.loads(o.getvalue())

    def write(self, name, text):
        f = self.root / name
        f.write_text(text, encoding="utf8")
        return f


class Files(Case):
    def test_demo(self):
        report = self.call("demo", self.out)
        self.assertEqual(report["matched_events"], 8)
        self.assertEqual(report["box_m3"], 3.0)
        self.assertEqual(report["offset_ms"], 15)
        self.assertEqual(report["point_order"], 4030)
        self.assertEqual(report, common.json_in(self.out / "summary.json"))
        self.assertFalse(any(p.suffix in (".raw", ".mcap") for p in self.out.rglob("*")))

    def test_existing_path(self):
        self.out.mkdir()
        x = self.out / "keep"
        x.write_bytes(b"test")
        self.call("demo", self.out, code=2)
        self.assertEqual(list(self.out.iterdir()), [x])
        self.assertEqual(x.read_bytes(), b"test")

    def test_interrupted(self):
        with self.assertRaises(RuntimeError):
            with common.fresh(self.out) as folder:
                (folder / "file").touch()
                raise RuntimeError("simulated failure")
        self.assertFalse(self.out.exists())
        self.assertEqual(list(self.root.iterdir()), [])

    def test_appeared(self):
        with self.assertRaises(FileExistsError):
            with common.fresh(self.out):
                self.out.write_text("mine", encoding="ascii")
        self.assertEqual(self.out.read_text(), "mine")

    def test_linked_inputs(self):
        try:
            self.out.symlink_to(cli.SAMPLES / "tracks.csv")
        except OSError:
            self.skipTest("symlinks unavailable")
        self.call("zones", self.out, self.root / "bad", code=2)

    def test_duplicate_json(self):
        for v in ('{"a":1,"a":2}', '{"x":NaN}', '{"x":1e999}'):
            with self.assertRaises(ValueError):
                common.json_in(self.write("bad.json", v))

    def test_reject_numbers(self):
        for v in (True, "-", "1_0", " 1", "+ 2", "NaN", math.inf, "1e1000000", None, 1j, 10**4000):
            with self.assertRaises(ValueError):
                common.number(v)

    def test_ns(self):
        self.assertEqual(common.nanoseconds("9223372036854775807"), 2**63 - 1)
        for v in [1.0, "1e3", -1, "01", "+1", True, "9223372036854775808"]:
            with self.assertRaises(ValueError):
                common.nanoseconds(v)


class Tracks(Case):
    def test_built_in(self):
        r = self.call(
            "zones", cli.SAMPLES / "tracks.csv", self.out, "--truth", cli.SAMPLES / "truth.csv"
        )
        self.assertEqual(r["exact_event_score"], dict(matched=8, missed=0, extra=0, duplicates=0))
        s = r["summary"]
        self.assertEqual(
            [s[i] for i in ("tracks", "entries", "exits", "through", "returns", "duplicates")],
            [8, 4, 4, 2, 1, 3],
        )
        self.assertEqual(
            [s[k] for k in zones.BUDGET], [5800000000, 3000000000, 1600000000, 2200000000]
        )

    def test_unseen(self):
        r = zones.analyze([(0, "A", (-2, 0)), (1, "A", (2, 0))])
        self.assertEqual(r["events"], [])
        self.assertEqual(r["gaps"][0]["reason"], "unseen_crossing")

    def test_ambiguous(self):
        r = zones.analyze([(0, "A", (-2, -2)), (1, "A", (0, 0)), (2, "A", (2, 0))])
        self.assertEqual(r["events"][0]["edge"], "ambiguous")
        self.assertEqual(r["events"][1]["movement"], "ambiguous")

    def test_hysteresis(self):
        points = [(-2, 0), (-0.94, 0), (-0.85, 0), (-1.04, 0), (-0.96, 0), (-1.15, 0)]
        s = zones.analyze([(i, "A", v) for i, v in enumerate(points)])
        self.assertEqual([e["time_ns"] for e in s["events"]], [2, 5])
        self.assertEqual(s["events"][1]["dwell_ns"], 2)
        self.assertEqual(s["total"]["returns"], 1)

    def test_gap(self):
        for last in [None, (4, 5)]:
            r = zones.analyze([(0, "A", (0, 0)), (450000001, "A", last)])
            self.assertEqual(r["total"]["exits"], 0)
            self.assertEqual(r["total"]["unknown_ns"], 450000001)

    def test_hidden(self):
        s = zones.analyze([(0, "A", (-2, 0)), (1, "A", None), (2, "A", (0, 0)), (3, "A", (2, 0))])
        self.assertEqual(s["events"][0]["movement"], "open_start")
        self.assertEqual(s["total"]["entries"], 0)
        self.assertEqual(s["total"]["unknown_ns"], 2)

    def test_formula_and_unknown(self):
        for r in [
            "1,=1+1,0,0,1",
            "1,A,0,0,0",
            "1,A,NaN,0,1",
            "1,A,,,1",
            "1,A,0,0,2",
            "1,A,0,0,1,b",
        ]:
            f = self.write("a.csv", ",".join(zones.INPUT) + "\n" + r + "\n")
            self.call("zones", f, self.out, code=2)

    def test_conflict(self):
        for v in [1, 2]:
            with self.assertRaises(ValueError):
                zones.analyze([(2, "A", (2, 0)), (v, "A", (0, 0))])

    def test_duration_at_epoch(self):
        t = 1_800_000_000_000_000_000
        r = zones.analyze(
            [(t, "A", (0.0, 0.0)), (t + 1, "A", (0.0, 0.0)), (t + 2, "A", (2.0, 0.0))]
        )
        self.assertEqual(r["events"][0]["dwell_ns"], 1)
        self.assertEqual(r["events"][0]["time_ns"], t + 2)

    def test_bounds(self):
        for a in (dict(bounds=(1, 1, 1, 1)), dict(margin=1.0), dict(margin=-1.0), dict(gap_ns=0)):
            with self.assertRaises(ValueError):
                zones.Zone(**a)

    def test_reference_mismatch(self):
        r = self.call(
            "zones",
            cli.SAMPLES / "tracks.csv",
            self.out,
            "--truth",
            cli.SAMPLES / "truth.csv",
            "--bounds",
            20,
            20,
            30,
            30,
            code=3,
        )
        self.assertEqual(r["exact_event_score"]["missed"], 8)

    def test_seeded_conservation(self):
        rng = random.Random(1766)
        for _ in range(250):
            seq = []
            t = 0
            for _ in range(28):
                t += rng.choice((1, 5, 25, 38))
                row = (
                    t,
                    "Q",
                    rng.choice([None, (0, 0), (1.0, 1.01), (2.0, 0), (-2.0, 0), (0.75, 1.2)]),
                )
                seq += [row] * (2 if rng.randrange(4) == 0 else 1)
            q = zones.analyze(seq, zones.Zone(gap_ns=25))["total"]
            self.assertEqual(q["unique"], 28)
            self.assertEqual(q["entries"] + q["partial_starts"], q["exits"] + q["partial_ends"])
            self.assertEqual(sum(q[k] for k in zones.BUDGET), t - seq[0][0])


class Geometry(Case):
    def test_controls(self):
        r = self.call(
            "exchange",
            cli.SAMPLES / "local-input.csv",
            self.out,
            "--axes",
            "local",
            "--unit",
            "mm",
            "--translate",
            3,
            4,
            1,
            "--rpy",
            0,
            0,
            90,
            "--controls",
            cli.SAMPLES / "controls.csv",
        )
        self.assertEqual(r["control"]["count"], 6)
        self.assertLess(r["control"]["maximum_m"], 1.0e-12)
        self.assertIsNone(r["epsg"])
        pts = list(read_pcd((self.out / "local.pcd").read_bytes()))
        self.assertEqual(pts[1], {"x": 3.0, "y": 5.0, "z": 1.0})
        for k, h in r["files"].items():
            self.assertEqual(h, common.digest(self.out / k))

    def test_crs(self):
        r = ex.exchange(cli.SAMPLES / "local-input.csv", self.out, ex.Pose())
        with contextlib.closing(sqlite3.connect(self.out / "local.gpkg")) as db:
            self.assertEqual(
                db.execute("PRAGMA application_id").fetchone()[0], int.from_bytes(b"GPKG", "big")
            )
            self.assertEqual(db.execute("select srs_id from gpkg_contents").fetchone()[0], -1)
            for raw, x, y, z in db.execute("select geom,x_m,y_m,z_m from local_xyz"):
                self.assertEqual(
                    struct.unpack("<2sBBiBI3d", raw), (b"GP", 0, 1, -1, 1, 1001, x, y, z)
                )
        self.assertEqual(r["points"], 6)

    def test_handedness(self):
        p = ex.Pose("sdk", "cm", (3, 2, 1), (0, 0, 0))
        self.assertEqual(ex.apply(p.matrix, (300, 400, 500)), (7.0, -1.0, 6.0))
        r = ex.Pose("local", "m", (0, 0, 0), (90, 0, 90))
        self.assertLess(math.dist(ex.apply(r.matrix, (0, 1, 0)), (0, 0, 1)), 1.0e-12)

    def test_seeded_rigid(self):
        rng = random.Random(666)
        for _ in range(240):
            matrix = ex.Pose(
                "sdk",
                "mm",
                tuple(rng.random() for _ in range(3)),
                tuple(180 * rng.uniform(-1, 1) for _ in range(3)),
            ).matrix
            u, v = [tuple(rng.uniform(-500, 500) for _ in range(3)) for _ in range(2)]
            self.assertAlmostEqual(
                math.dist(ex.apply(matrix, u), ex.apply(matrix, v)),
                math.dist(u, v) / 1000,
                places=12,
            )

    def test_quantization(self):
        pts = [(-1.001, 2.0, -0.013), (2.0, 4.0, 0.017), (0.3, 0.7, 1.7)]
        ex.write_las(self.out, pts, 0.001)
        data = self.out.read_bytes()
        self.assertEqual(len(data), 227 + 60)
        scale = struct.unpack_from("<3d", data, 131)
        offs = struct.unpack_from("<3d", data, 155)
        for k, p in enumerate(pts):
            ints = struct.unpack_from("<iii", data, 227 + 20 * k)
            self.assertLessEqual(
                math.dist(p, [x * h + t for x, h, t in zip(ints, scale, offs)]),
                math.sqrt(3) * 0.0005001,
            )

    def test_overflow(self):
        self.call(
            "exchange",
            cli.SAMPLES / "local-input.csv",
            self.out,
            "--axes",
            "local",
            "--unit",
            "m",
            "--precision",
            1e-9,
            code=2,
        )
        self.assertFalse(self.out.exists())

    def test_pcd(self):
        stub = b"FIELDS x y z distance_cm\nSIZE 4 4 4 2\nTYPE F F F U\nWIDTH 2\nHEIGHT 1\nPOINTS 2\nDATA ascii\n"
        data = stub + b"1 2 3 20\n4 5 6 0\n"
        f = self.root / "p.pcd"
        f.write_bytes(data)
        a, r = ex.source(f, ex.Pose("sdk"))
        self.assertEqual(a, [(2.0, -1.0, 3.0)])
        self.assertEqual(r["skipped"], 1)
        for modified in (
            stub + b"1 2 3 4\n",
            data.replace(b"WIDTH 2", b"WIDTH 3"),
            data.replace(b"x y", b"x x"),
            data.replace(b"20\n", b"65537\n"),
            data.replace(b"ascii", b"binary"),
            data.replace(b"1 2 3", b"inf 2 3"),
        ):
            f.write_bytes(modified)
            with self.assertRaises(ValueError):
                ex.source(f, ex.Pose("local"))

    def test_no_latlon(self):
        with self.assertRaises(ValueError):
            ex.Pose("gps", "m")
        with self.assertRaises(ValueError):
            ex.Pose("sdk", "degrees")

    def test_sensor_origin(self):
        f = self.write("p.csv", "x,y,z\n0,0,0\n")
        self.assertEqual(ex.source(f, ex.Pose())[0], [(0, 0, 0)])
        with self.assertRaises(ValueError):
            ex.source(f, ex.Pose("ros"))


class Grids(Case):
    def test_box_both_resolutions(self):
        surfaces.fixture(self.out)
        for h, n in [(0.25, 192), (0.5, 48)]:
            report = self.call(
                "surfaces",
                self.out / "base.csv",
                self.out / "current.csv",
                self.out / str(h),
                "--bounds",
                0,
                0,
                4,
                3,
                "--step",
                h,
                "--spread",
                0.02,
                "--noise",
                0.005,
                "--registered",
                "--single-surface",
            )
            self.assertEqual(report["cells"], n)
            self.assertEqual(report["volume_m3"], dict(added=3.0, removed=0.0, net=3.0))

    def test_missing_or_multilayer(self):
        surfaces.fixture(self.out)
        for key, reason in [("layers", "vertical_spread"), ("occluded", "missing_coverage")]:
            r = self.call(
                "surfaces",
                self.out / "base.csv",
                self.out / (key + ".csv"),
                self.out / key,
                "--bounds",
                0,
                0,
                4,
                3,
                "--step",
                0.25,
                "--spread",
                0.02,
                "--noise",
                0.005,
                "--registered",
                "--single-surface",
                code=3,
            )
            self.assertIsNone(r["volume_m3"])
            self.assertIn(reason, r["refused"])

    def test_unaligned(self):
        a = [(0.1, 0.1, 0)]
        for reg, single in [(False, False), (False, True), (True, False)]:
            q, r = surfaces.compare(
                a, [(0.1, 0.1, 0.5)], [0, 0, 1, 1], 1.0, 0.01, 0.001, reg, single
            )
            self.assertIsNone(r["volume_m3"])
            if not reg:
                self.assertEqual(q[0]["decision"], "unknown")

    def test_threshold(self):
        d, r = surfaces.compare(
            [(0.2, 0.3, 0.0)], [(0.2, 0.3, 0.005)], [0, 0, 1, 1], 1.0, 0.1, 0.005, True, True
        )
        self.assertEqual(d[0]["decision"], "unresolved")
        self.assertEqual(r["volume_m3"]["net"], 0.005)

    def test_boundary(self):
        a = [(0.1, 0.5, 0.0), (0.3 - 0.2, 0.5, 0.0), (0, 0.1, 0.0), (1, 0.1, 0.0), (-0.1, 0.1, 0.2)]
        g, skipped = surfaces.cells_for(a, 0.0, 0.0, 10, 10, 0.1)
        self.assertEqual(g[(1, 5)][0], 2)
        self.assertEqual(skipped, 2)

    def test_invalid_extent(self):
        for h in [0, -1, 0.3, 0.0001]:
            with self.assertRaises(ValueError):
                surfaces.compare([], [], [0, 0, 1, 1], h, 0.1, 0.1)

    def test_reversal(self):
        a = [(0, 0, 1.0), (0, 1, 4.0)]
        b = [(0, 0, 5.0), (0, 1, 3.0)]
        _, r = surfaces.compare(a, b, [0, 0, 1, 2], 1.0, 0.0, 0.0, True, True)
        _, s = surfaces.compare(b, a, [0, 0, 1, 2], 1.0, 0.0, 0.0, True, True)
        self.assertEqual(r["volume_m3"]["added"], 4.0)
        self.assertEqual(r["volume_m3"]["removed"], 1.0)
        self.assertEqual(r["volume_m3"]["net"], -s["volume_m3"]["net"])


class Annotations(Case):
    def setUp(self):
        super().setUp()
        self.sample = self.root / "data"
        ann.generate(self.sample)
        self.archive = self.sample / "sly.zip"

    def mutate(self, fn):
        target = self.root / "mutant.zip"
        with zipfile.ZipFile(self.archive) as src, zipfile.ZipFile(target, "w") as dst:
            for n in reversed(src.namelist()):
                v = fn(n, src.read(n))
                if v is not None:
                    dst.writestr(n, v)
        return target

    def test_reverse_members(self):
        file = self.mutate(lambda n, d: d)
        r = self.call("check-cuboids", file)
        self.assertEqual((r["frames"], r["points"], r["corners"]), (10, 4030, 112))
        self.assertTrue(r["point_order_checked"])
        self.assertEqual(r["labels"], {"box": 10, "ignore": 4})

    def test_no_media(self):
        f = self.mutate(lambda n, d: None if n.endswith(".pcd") else d)
        self.call("check-cuboids", f, code=2)
        q = self.call("check-cuboids", f, "--labels-only")
        self.assertIsNone(q["points"])
        self.assertFalse(q["point_order_checked"])

    def test_wrong_order(self):
        def edit(n, data):
            if n.endswith("001.pcd"):
                return data[:-24] + data[-12:] + data[-24:-12]
            return data

        self.call("check-cuboids", self.mutate(edit), code=2)

    def test_missing_frame(self):
        self.call(
            "check-cuboids", self.mutate(lambda n, d: None if "009.pcd.json" in n else d), code=2
        )

    def test_class(self):
        self.call(
            "check-cuboids",
            self.mutate(lambda n, d: d.replace(b'"ignore"', b'"box"') if "/ann/" in n else d),
            code=2,
        )

    def test_geometry(self):
        def edit(n, d):
            if not n.endswith("002.pcd.json"):
                return d
            x = json.loads(d)
            x["figures"][0]["geometry"]["rotation"]["z"] += 0.03
            return json.dumps(x)

        self.call("check-cuboids", self.mutate(edit), code=2)

    def test_repack(self):
        with zipfile.ZipFile(self.sample / "frames.zip") as z:
            for i in range(10):
                file = ann.FRAME.format(i)
                (self.sample / file).write_bytes(z.read(file))
        self.call("pack-cuboids", self.sample / "boxes.csv", self.sample, self.out)
        self.assertEqual(common.digest(self.archive), common.digest(self.out / "sly.zip"))

    def test_corrupt(self):
        f = self.write("bad.zip", "invalid")
        self.call("check-cuboids", f, code=2)


class Poses(Case):
    def setUp(self):
        super().setUp()
        self.header = ",".join(tr.POSE) + "\n"
        self.text = self.header + "0,0,0,0,0,0,0,1\n1000000000,1,0,0,0,0,0,1\n"
        self.ref = self.write("true.csv", self.text)

    def test_linear(self):
        estimate = self.write("est.csv", self.text.replace(",1,0,0,", ",1.2,0,0,"))
        r = self.call("grade", estimate, self.ref, self.out)
        self.assertAlmostEqual(r["metrics"]["rpe_m"]["rmse"], 0.2)
        self.assertAlmostEqual(r["metrics"]["ape_m"]["rmse"], math.sqrt(0.02))
        self.assertAlmostEqual(r["endpoint_relative_error_m"], 0.2)

    def test_rotated_displacement(self):
        h = math.sqrt(0.5)
        a = (100, (0, 0, 0), (0, 0, h, h))
        b = (200, (0, 3, 0), (0, 0, 1, 0))
        t, delta, q = tr.relative(a, b)
        self.assertLess(math.dist(delta, (3, 0, 0)), 1.0e-10)
        self.assertLess(math.dist(q, (0, 0, h, h)), 1.0e-10)
        self.assertEqual(t, 100)

    def test_no_lag(self):
        f = self.write("other.csv", self.text)
        self.call("grade", f, self.ref, self.out, "--lag-ns", 17, code=2)

    def test_wrong_pairing(self):
        f = self.write("est.csv", self.text.replace("1000000000", "999999999"))
        self.call("grade", f, self.ref, self.out, code=2)

    def test_same_path(self):
        self.call("grade", self.ref, self.ref, self.out, code=2)

    def test_bad_norm(self):
        f = self.write("est.csv", self.text.replace(",1\n", ",.9\n"))
        self.call("grade", f, self.ref, self.out, code=2)

    def test_sign_change(self):
        f = self.write("est.csv", self.text.replace(",1\n", ",-1\n"))
        r = self.call("grade", f, self.ref, self.out)
        self.assertEqual(r["metrics"]["ape_deg"]["maximum"], 0.0)

    def test_no_map_reference(self):
        f = self.write("est.csv", self.text)
        d = self.root / "no.pcd"
        ex.write_pcd(d, [(1, 2, 3)])
        self.call("grade", f, self.ref, self.out, "--lab-map", d, code=2)


class Motion(Case):
    def setUp(self):
        super().setUp()
        root = self.root / "mock"
        motion.fixture(root)
        self.imu = root / "imu.csv"
        self.marks = root / "markers.csv"

    def test_signed_fit(self):
        r = self.call("motion", self.imu, self.out, "--markers", self.marks)
        self.assertEqual(r["timing"]["accepted_offset_ms"], 15)
        self.assertEqual(r["timing"]["holdout_vector_error_deg"]["n"], 6)
        self.assertFalse(r["physical_axes_verified"])

    def test_missing(self):
        r = self.call("motion", self.imu, self.out, code=3)
        self.assertIsNone(r["timing"])

    def test_wrong_frame(self):
        r = self.call(
            "motion", self.imu, self.out, "--markers", self.marks, "--rpy", 0, 0, 180, code=3
        )
        self.assertIn("wrong_sign", r["limitations"])
        self.assertIsNone(r["timing"]["accepted_offset_ms"])

    def test_short_search(self):
        r = self.call(
            "motion", self.imu, self.out, "--markers", self.marks, "--search-ms", 5, code=3
        )
        self.assertIn("search_boundary", r["limitations"])

    def test_no_excitations(self):
        d = self.write(
            "quiet.csv",
            ",".join(motion.IMU)
            + "\n"
            + "".join(f"{n * 5000000},0,0,9.8,0,0,0\n" for n in range(2801)),
        )
        r = self.call("motion", d, self.out, "--markers", self.marks, code=3)
        self.assertIn("insufficient_motion", r["limitations"])
        self.assertIsNone(r["timing"])

    def test_dropout(self):
        lines = self.imu.read_text().splitlines(True)
        f = self.write("drop.csv", "".join(lines[:300] + lines[302:]))
        q = self.call("motion", f, self.out, "--markers", self.marks, code=3)
        self.assertEqual(q["gaps"], 1)
        self.assertIsNone(q["timing"])

    def test_reverse_time(self):
        lines = self.imu.read_text().splitlines(True)
        f = self.write("rev.csv", "".join(lines[:7] + lines[6:20]))
        self.call("motion", f, self.out, code=2)

    def test_missing_axis(self):
        f = self.write("short.csv", "\n".join(self.marks.read_text().splitlines()[:-1]) + "\n")
        q = self.call("motion", self.imu, self.out, "--markers", f, code=3)
        self.assertIn("need_both_signs_on_each_axis_holdout", q["limitations"])


class Camera(Case):
    def setUp(self):
        super().setUp()
        d = self.root / "data"
        projection.fixture(d)
        self.cal = d / "camera.json"
        self.pairs = d / "pairs.csv"
        self.ref = common.json_in(self.cal)

    def change(self, **params):
        return self.write("new.json", json.dumps({**self.ref, **params}))

    def test_all_splits(self):
        q = self.call("project", self.pairs, self.cal, self.out)
        self.assertEqual((q["matched"], q["points"], q["frames"]), (88, 96, 8))
        self.assertEqual(q["residual_px"]["holdout_moving"]["n"], 22)
        self.assertTrue(ET.parse(self.out / "overlay.svg").getroot().tag.endswith("svg"))

    def test_extrinsic(self):
        d = self.change(translation_m=[0.16, 0.04, 0.02])
        q = self.call("project", self.pairs, d, self.out, code=3)
        self.assertEqual(q["issues"]["pixel_residual"], 88)

    def test_wrong_units_or_direction(self):
        for delta in [
            dict(units="mm"),
            dict(direction="lidar_from_camera"),
            dict(model="fisheye"),
            dict(size_px=[0, 480]),
            dict(rotation=[[0, 1, 0], [0, 0, -1], [1, 0, 0]]),
            dict(rotation=[[0, 2, 0], [0, 0, -1], [1, 0, 0]]),
        ]:
            self.call("project", self.pairs, self.change(**delta), self.out, code=2)

    def test_wrong_frame(self):
        q = self.call(
            "project", self.pairs, self.change(camera_minus_lidar_ns=-8000000), self.out, code=3
        )
        self.assertEqual(q["issues"]["time_mismatch"], 96)

    def test_holdout(self):
        f = self.write("none.csv", self.pairs.read_text().replace("holdout", "reference"))
        q = self.call("project", f, self.cal, self.out, code=3)
        self.assertIn("insufficient_holdout_moving", q["issues"])

    def test_duplicate(self):
        text = self.pairs.read_text()
        self.call(
            "project",
            self.write("dup.csv", text + text.splitlines()[1] + "\n"),
            self.cal,
            self.out,
            code=2,
        )


class Applications(Case):
    def test_sections(self):
        d = self.root / "input"
        sections.fixture(d)
        r = self.call("sections", d / "points.csv", d / "tape.csv", self.out)
        self.assertEqual((r["stems"], r["accepted"], r["refused"]), (6, 2, 4))
        with (self.out / "measurements.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(
            Counter(r["status"] for r in rows), dict(fit=2, short_arc=1, too_few=2, high_residual=1)
        )
        self.assertTrue(all(not r["error_m"] for r in rows if r["status"] != "fit"))

    def test_collinear(self):
        self.assertEqual(sections.fit([(i, i) for i in range(32)])["status"], "degenerate")

    def test_known_trees(self):
        for r in [0.05, 0.125, 0.55]:
            points = [(1e4 + r * math.cos(a), 2e4 + r * math.sin(a)) for a in range(24)]
            self.assertAlmostEqual(sections.fit(points)["diameter_m"], 2 * r, places=9)

    def test_anonymous_range(self):
        d = self.root / "range"
        visibility.fixture(d)
        q = self.call("visibility", d / "visibility.csv", self.out)
        self.assertEqual((q["trials"], q["groups"]), (120, 30))
        t = q["totals"]
        self.assertEqual([t["seen"], t["misses"], t["unknown"], t["clear"]], [34, 50, 6, 30])
        self.assertEqual(t["evaluable"] + t["unknown"], 120)

    def test_no_pooling(self):
        f = self.write(
            "grid.csv",
            ",".join(visibility.FIELDS)
            + "\n"
            + "".join(
                f"{site},flat,dev,mount,x,2,0,0,n,present,seen,2,2\n"
                for site in ("left", "right", "back")
            ),
        )
        q = self.call("visibility", f, self.out)
        self.assertEqual(q["groups"], 3)
        self.assertTrue(all(k["nearest_confirmed_m"] is None for k in q["conditions"]))

    def test_conflicting_trials(self):
        d = self.root / "range"
        visibility.fixture(d)
        s = (d / "visibility.csv").read_text()
        self.call("visibility", self.write("dup.csv", s + s.splitlines()[1]), self.out, code=2)

    def test_world(self):
        for hz in (5, 10):
            f = self.root / f"range-{hz}.sdf"
            r = self.call("world", f, "--hz", hz)
            self.assertFalse(r["hardware_mode_verified"])
            dom = ET.parse(f)
            self.assertEqual(int(dom.findtext(".//horizontal/samples")), 3000 // hz)
            self.assertEqual(int(dom.findtext(".//vertical/samples")), 18)
            self.assertEqual(int(dom.findtext(".//update_rate")), hz)
            self.assertFalse(dom.findall(".//uri"))
            self.assertEqual(len(dom.findall(".//model")), 7)
            local = (
                Path(__file__).resolve().parents[1]
                / "ros2"
                / "sr18_offline_lab"
                / "worlds"
                / ("sr18_" + str(hz) + ".sdf")
            )
            self.assertEqual(f.read_bytes(), local.read_bytes())
            self.call("world", f, code=2)

    def test_unsupported_world(self):
        with self.assertRaises(ValueError):
            world.make_world(20)


if __name__ == "__main__":
    unittest.main()

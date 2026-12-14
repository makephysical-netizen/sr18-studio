"""Offline regression tests with no sensor, ROS installation or SDK."""

from __future__ import annotations

import contextlib
import hashlib
import io
import itertools
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from mcap.writer import Writer, CompressionType
from mcap.reader import make_reader

from sr18_roundtrip import bundle as b, cdr, fixture, profile
from sr18_roundtrip.cli import main
from sr18_roundtrip.points import (
    STUDIO,
    VIEWER,
    Table,
    dtype,
    nan_bits,
    read_pcd,
    write_pcd,
    read_csv,
    csv_meta,
    write_table_csv,
)


STAMP = 1_735_689_600_123_456_789


def studio():
    a = np.zeros(36, dtype([*STUDIO, ("timestamp", "f8")]))
    a["x"] = np.linspace(-3.1415926, 6.32, 36)
    a["y"] = 2.25
    a["z"] = -0.0
    a["intensity"] = 241
    a["channel"] = np.tile(np.arange(18), 2)
    a["distance_cm"] = 120
    a["azimuth_raw"] = np.repeat([0, 60], 18)
    a["echo"] = 1
    a["timestamp_s"] = STAMP // 10**9
    a["timestamp_ns"] = np.repeat([STAMP % 10**9, STAMP % 10**9 + 333000], 18)
    a["timestamp"] = a["timestamp_s"] + a["timestamp_ns"] * 1e-9
    return Table(a, 18, 2)


def simple(table, columns):
    arr = np.empty(len(table.data), dtype(columns))
    for n in arr.dtype.names:
        if n in table.data.dtype.names:
            arr[n] = table.data[n]
        else:
            arr[n] = 0
    return Table(arr, table.width, table.height)


class Case(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.src = self.root / "scan.mcap"
        self.bundle = self.root / "frames"
        self.input = self.root / "frame.pcd"
        self.out = self.root / "output.mcap"
        self.stamp, self.frame = next(fixture.scans())

    def call(self, *args, code=0):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            status = main([str(x) for x in args])
        self.assertEqual(status, code, (args, stdout.getvalue(), stderr.getvalue()))
        return (stdout if status == 0 else stderr).getvalue()

    def wrap(self, vectors, compression=CompressionType.NONE, attach=False, path=None):
        with (path or self.src).open("xb") as f:
            w = Writer(f, compression=compression, enable_data_crcs=True)
            w.start(profile="ros2")
            sc = w.register_schema(cdr.MSG, "ros2msg", cdr.SCHEMA)
            a = w.register_channel(
                "/front/points", "cdr", sc, metadata={"channel": "original"}
            )
            side = w.register_channel("/calibration", "bytes", 0)
            w.add_metadata("cal", {"axes": "declared"})
            same = w.register_channel("/rear/points", "cdr", sc)
            for i, raw in enumerate(vectors):
                ns = STAMP + 20_000_000 * (i + 1)
                w.add_message(
                    channel_id=side,
                    sequence=25 + i,
                    log_time=ns + 3,
                    publish_time=ns - 8,
                    data=b"\x01\0\x02",
                )
                w.add_message(
                    channel_id=a if i % 2 == 0 else same,
                    sequence=i + 2,
                    log_time=ns,
                    publish_time=ns - 6,
                    data=raw,
                )
            if attach:
                w.add_attachment(1, 1, "extra", "text/plain", b"private attachment")
            w.finish()

    def check(self):
        self.bundle.mkdir()
        result = b.export(self.src, self.bundle, profile="sr18-ros")
        for via in ("pcd", "csv"):
            path = self.root / (via + ".mcap")
            info = b.restore(self.bundle, via, path)
            self.assertTrue(info["message_bytes_verified"])
            self.assertTrue(b.compare(self.src, path)["match"])
        return result


class Tables(Case):
    def test_binary_and_typed_csv_round_trip(self):
        for i, t in enumerate(
            [studio(), simple(studio(), VIEWER), simple(studio(), VIEWER[:4])]
        ):
            save = self.root / f"test-{i}.pcd"
            csv = self.root / f"test-{i}.csv"
            write_pcd(save, t)
            self.call("convert", save, "-o", csv)
            self.assertTrue(csv_meta(csv).is_file())
            back = self.root / f"back-{i}.pcd"
            self.call("convert", csv, "-o", back)
            self.assertEqual(read_pcd(back).data.tobytes(), t.data.tobytes())
            self.assertEqual(read_pcd(back).schema(), t.schema())

    def test_float32_csv_precision(self):
        t = studio()
        t.data["x"][0] = np.nextafter(np.float32(1.0), np.float32(2.0))
        f = self.root / "typed.csv"
        write_table_csv(f, t)
        self.assertEqual(read_csv(f).data.tobytes(), t.data.tobytes())

    def test_typed_unsigned_64_and_signed_64(self):
        t = simple(studio(), VIEWER[:4] + [("long_id", "u8"), ("signed_id", "i8")])
        t.data["long_id"][0] = 2**64 - 1
        t.data["signed_id"][0] = -(2**63)
        f = self.root / "id.csv"
        write_table_csv(f, t)
        self.assertEqual(t.signature(), read_csv(f).signature())

    def test_native_csv_aliases(self):
        for i, header in enumerate(
            (
                "x,y,z,distance_cm,intensity,channel,azimuth,echo,contamination,timestamp_s,timestamp_ns",
                "x_m,y_m,z_m,distance_cm,intensity,channel,azimuth_raw,echo,contamination,timestamp_s,timestamp_ns",
            )
        ):
            f = self.root / f"example-{i}.csv"
            f.write_text(header + "\n0.5,2,3,370,100,7,610,1,2,120,123456789\n")
            t = read_csv(f)
            self.assertEqual(t.fields, STUDIO)
            self.assertEqual(t.data["timestamp_ns"][0], 123456789)
            self.assertEqual(t.data["azimuth_raw"][0], 610)

    def test_csv_rejects_guessing_and_integer_wrap(self):
        p = self.root / "sample.csv"
        p.write_text("x,y,z\n1,2,3\n")
        with self.assertRaisesRegex(ValueError, "sidecar"):
            read_csv(p)
        for val in ("-1", "256", "1.5", "99999999999999999999999", "7e1"):
            p.write_text(
                ",".join(k for k, v in STUDIO) + f"\n1,2,3,4,5,{val},7,8,9,1,20\n"
            )
            with self.assertRaises((ValueError, OverflowError)):
                read_csv(p)

    def test_stale_csv_schema(self):
        p = self.root / "sample.csv"
        write_table_csv(p, studio())
        p.write_bytes(p.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "Stale"):
            read_csv(p)

    def test_viewpoint(self):
        t = studio()
        t.view = "1 2 3 1 0 0 0"
        write_pcd(self.input, t)
        f = self.root / "pose.csv"
        self.call("convert", self.input, "-o", f)
        self.assertEqual(read_csv(f).view, t.view)
        with self.assertRaisesRegex(ValueError, "VIEWPOINT"):
            profile.to_ros(t, "sr18-sdk")

    def test_bad_headers(self):
        write_pcd(self.input, self.frame)
        data = self.input.read_bytes()
        for bad in (
            data[:-1],
            data + b"x",
            data.replace(b"COUNT 1", b"COUNT 2", 1),
            data.replace(b"FIELDS x y", b"FIELDS x x", 1),
            data.replace(b"binary", b"ascii", 1),
            data.replace(b"HEIGHT 1", b"HEIGHT 0", 1),
            data.replace(b"WIDTH ", b"WIDTH 99999999", 1),
            data.replace(b"FIELDS x", b"FIELDS =x", 1),
            data.replace(b"TYPE F", b"TYPE U", 1),
            b"#" + b"x" * 66000,
        ):
            self.input.write_bytes(bad)
            with self.assertRaises(ValueError):
                read_pcd(self.input)

    def test_no_unsigned_downcast_without_check(self):
        t = studio()
        t.data["timestamp_s"] = 2**32 + 1
        with self.assertRaises(ValueError):
            profile.to_ros(t, "sr18-sdk")

    def test_empty(self):
        with self.assertRaisesRegex(ValueError, "empty frame"):
            Table(self.frame.data[:0], 0)

    def test_nan_payload_infinity_and_signed_zero(self):
        t = studio()
        t.data["x"].view("<u4")[:4] = [0x7FC12345, 0xFFC00000, 0x7F800000, 0x80000000]
        t.data["timestamp"].view("<u8")[0] = 0x7FF8000000000008
        self.assertEqual(len(nan_bits(t)["x"]), 2)
        f = self.root / "special.csv"
        write_table_csv(f, t)
        self.assertEqual(read_csv(f).signature(), t.signature())
        self.assertEqual(profile.summarize(t, "sr18-sdk")["nonfinite_xyz"], 3)


class Semantics(Case):
    def test_sdk_to_ros_rotation_range_and_ring(self):
        a = studio()
        t, stamp, _ = profile.to_ros(a, "sr18-sdk")
        self.assertEqual(stamp, STAMP)
        for key, expected in (
            ("x", a.data["y"]),
            ("y", -a.data["x"]),
            ("z", a.data["z"]),
            ("ring", 17 - a.data["channel"]),
            ("channel", a.data["channel"]),
        ):
            np.testing.assert_array_equal(t.data[key], expected)
        np.testing.assert_array_equal(t.data["t"], np.repeat([0, 333000], 18))
        np.testing.assert_array_equal(t.data["timestamp_ns"], a.data["timestamp_ns"])

    def test_no_double_rotation(self):
        t, stamp, _ = profile.to_ros(self.frame, "sr18-ros", self.stamp)
        self.assertEqual(t.signature(), self.frame.signature())
        self.assertEqual(stamp, self.stamp)

    def test_origin_policy_is_explicit(self):
        a = studio()
        for k in "xyz":
            a.data[k][:18] = 0
        full, stamp, _ = profile.to_ros(a, "sr18-sdk")
        reduced, first, _ = profile.to_ros(a, "sr18-sdk", drop_origin=True)
        self.assertEqual((full.height, stamp), (2, STAMP))
        self.assertEqual(
            (reduced.width, reduced.height, first), (18, 1, STAMP + 333000)
        )
        self.assertTrue((reduced.data["t"] == 0).all())

    def test_all_zero(self):
        a = studio()
        for k in "xyz":
            a.data[k][:] = 0
        with self.assertRaisesRegex(ValueError, "No points"):
            profile.to_ros(a, "sr18-sdk", drop_origin=True)

    def test_invalid_ids(self):
        for field in ("ring", "channel"):
            prior = self.frame.data[field][0].item()
            self.frame.data[field][0] = 255
            self.assertNotIn(
                field, profile.summarize(self.frame, "sr18-ros")["capabilities"]
            )
            with self.assertRaises(ValueError):
                profile.to_ros(self.frame, "sr18-ros", self.stamp)
            self.frame.data[field][0] = prior

    def test_swapped_ring(self):
        self.frame.data["channel"][0] = 0
        d = profile.summarize(self.frame, "sr18-ros", STAMP, "sr18")
        self.assertNotIn("deskew-inputs", d["capabilities"])
        self.assertIn("disagree", " ".join(d["warnings"]))

    def test_undeclared_axes(self):
        d = profile.summarize(self.frame, "unknown", STAMP, "sr18")
        for key in ("axes", "point-time", "channel", "ring", "deskew-inputs"):
            self.assertNotIn(key, d["capabilities"])

    def test_missing_point_time_and_channel(self):
        g = simple(studio(), VIEWER[:4])
        write_pcd(self.input, g)
        err = self.call(
            "inspect",
            self.input,
            "--profile",
            "sr18-ros",
            "--require",
            "point-time,channel,ring",
            code=3,
        )
        for k in ("ring", "channel", "point-time"):
            self.assertIn(k, err)
        with self.assertRaisesRegex(ValueError, "Missing absolute time"):
            profile.to_ros(g, "sr18-ros")
        out, _, _ = profile.to_ros(g, "sr18-ros", STAMP)
        self.assertEqual(g.fields, out.fields)

    def test_time_scale(self):
        for field, kind, scale, prof in (
            ("time", "f4", 1e-9, "sr18-ros"),
            ("t", "u4", 1, "sr18-ros"),
            ("time_offset", "f8", 1e-9, "legacy-sample"),
        ):
            g = simple(self.frame, VIEWER[:4] + [(field, kind)])
            g.data[field] = self.frame.data["t"] * scale
            label, integer, absolute, ns = profile.time_column(g, prof)
            self.assertEqual((label, integer, absolute), (field, field == "t", False))
            self.assertLessEqual(abs(int(ns[-1]) - 190000000), 8)

    def test_epoch_time_rounding(self):
        g = simple(studio(), VIEWER)
        _, _, _, ns = profile.time_column(g, "sr18-sdk")
        self.assertNotEqual(int(ns[0]), STAMP)
        self.assertLessEqual(abs(int(ns[0]) - STAMP), 240)
        self.assertNotIn(
            "integer-time", profile.summarize(g, "sr18-sdk")["capabilities"]
        )

    def test_unanchored_relative_time(self):
        self.frame.data["t"] += 1
        with self.assertRaisesRegex(ValueError, "unanchored"):
            profile.to_ros(self.frame, "sr18-ros", STAMP)

    def test_time_reversals_constant_and_nan(self):
        for values in ([0, 1, 0], [0, 0, 0], [0, np.nan, 1], [0, -1, 2]):
            d = np.zeros(3, dtype(VIEWER[:4] + [("time", "f4")]))
            d["time"] = values
            summary = profile.summarize(Table(d, 3), "sr18-ros", STAMP, "sr18")
            self.assertNotIn("point-time", summary["capabilities"])

    def test_inconsistent_timestamps(self):
        for key, val in (("timestamp_ns", 10**9), ("timestamp", 0.0)):
            a = studio()
            a.data[key][1] = val
            with self.assertRaises(ValueError):
                profile.to_ros(a, "sr18-sdk")

    def test_split_time_overflow_and_clock_contradiction(self):
        a = simple(studio(), STUDIO)
        a.data["timestamp_s"][-1] += 5
        with self.assertRaisesRegex(ValueError, "overflowing"):
            profile.to_ros(a, "sr18-sdk")
        with self.assertRaisesRegex(ValueError, "conflicts"):
            profile.to_ros(studio(), "sr18-sdk", STAMP - 1)

    def test_viewer_source_does_not_gain_precision(self):
        t = simple(studio(), VIEWER)
        r, stamp, _ = profile.to_ros(t, "sr18-sdk")
        self.assertIn("t", r.data.dtype.names)
        self.assertNotIn(
            "integer-time",
            profile.summarize(r, "sr18-ros", stamp, "sr18")["capabilities"],
        )


class Binary(Case):
    def test_all_byte_orders_and_organized_padding(self):
        t, stamp, _ = profile.to_ros(studio(), "sr18-sdk")
        messages = []
        for big, cdr_big in itertools.product((True, False), repeat=2):
            raw = bytearray(
                cdr.encode(
                    t, stamp, "sr18", big=big, cdr_big=cdr_big, point_pad=2, row_pad=4
                )
            )
            layout = cdr.parse(raw)
            start = len(layout.prefix)
            for y in range(t.height):
                for x in range(t.width):
                    i = start + y * layout.stride + (x + 1) * layout.step
                    raw[i - 2 : i] = b"\xbe\xef"
                j = start + (y + 1) * layout.stride
                raw[j - 4 : j] = b"ABCD"
            raw = bytes(raw) + b"\0\0"
            wrap = cdr.parse(raw)
            self.assertEqual(wrap.stamp, stamp)
            self.assertEqual(wrap.big, big)
            table, holes = wrap.extract(raw)
            self.assertEqual(table.signature(), t.signature())
            self.assertEqual(holes, b"\xbe\xef" * 36 + b"ABCD" * 2)
            self.assertEqual(raw, wrap.rebuild(table, holes))
            messages.append(raw)
        self.wrap(messages)
        r = self.check()
        self.assertEqual(r["frames"], 4)
        self.assertEqual(len(r["layouts"]), 4)
        self.assertEqual(r["points"], 144)
        self.assertNotIn("deskew-inputs", r["capabilities"])

    def test_big_endian_nan_payload(self):
        self.frame.data["x"].view("<u4")[1] = 0xFFC34567
        self.frame.data["z"][0] = np.inf
        self.wrap([cdr.encode(self.frame, self.stamp, "unit", big=True)])
        result = self.check()
        self.assertEqual(result["nonfinite_xyz"], 2)
        self.assertNotIn("finite", result["capabilities"])

    def test_truncated_or_invalid_cdr(self):
        raw = cdr.encode(self.frame, self.stamp, "sr18")
        header = cdr.parse(raw)
        for bad in (
            raw[:-1],
            b"\0\7" + raw[2:],
            raw[:8] + struct.pack("<I", 10**9) + raw[12:],
            raw[:12] + struct.pack("<I", 92455) + raw[16:],
            raw[:-1] + b"\7",
            raw + b"extra",
            raw[: len(header.prefix) - 4] + b"\1\0\0\0" + raw[len(header.prefix) :],
        ):
            with self.assertRaises(ValueError):
                cdr.parse(bad)

    def test_overlapping_fields_and_non_scalar(self):
        raw = cdr.encode(self.frame, self.stamp, "sr18")
        pos = raw.index(b"intensity\0")
        off = (pos + len("intensity") + 4) & ~3
        for delta, n in ((0, 0), (0, 2**31), (8, 2)):
            bad = bytearray(raw)
            struct.pack_into("<I", bad, off + delta, n)
            with self.assertRaises(ValueError):
                cdr.parse(bytes(bad))

    def test_ros_stamp_limits(self):
        for stamp in (-1, 2**31 * 10**9):
            with self.assertRaises(ValueError):
                cdr.encode(self.frame, stamp, "sr18")

    def test_unrecognized_schema_and_incomplete(self):
        write_pcd(self.input, self.frame)
        self.src.write_bytes(b"not MCAP")
        self.call("inspect", self.src, code=2)
        self.src.unlink()
        fixture.generate(self.src)
        self.src.write_bytes(self.src.read_bytes()[:-5])
        self.call("export", self.src, "-o", self.bundle, code=2)
        self.assertFalse(self.bundle.exists())

    def test_nonfinite_intensity_preserved(self):
        self.frame.data["intensity"][:3] = [np.inf, np.nan, -np.inf]
        self.wrap([cdr.encode(self.frame, self.stamp, "sr18")])
        self.check()

    def test_mcap_compression(self):
        for mode in (CompressionType.LZ4, CompressionType.ZSTD):
            with self.subTest(mode=mode):
                file = self.root / (mode.name + ".mcap")
                self.wrap([cdr.encode(self.frame, self.stamp, "sr18")], mode, path=file)
                directory = self.root / mode.name
                directory.mkdir()
                b.export(file, directory, "csv", "sr18-ros")
                out = self.root / (mode.name + "-back.mcap")
                b.restore(directory, "csv", out)
                b.compare(file, out)

    def test_checksum_damage_in_source(self):
        raw = cdr.encode(self.frame, self.stamp, "sr18")
        self.wrap([raw])
        data = bytearray(self.src.read_bytes())
        data[data.index(raw) + len(raw) // 2] ^= 1
        self.src.write_bytes(data)
        self.call("export", self.src, "-o", self.bundle, code=2)
        self.assertFalse(self.bundle.exists())

    def test_attachment_rejection(self):
        self.wrap([cdr.encode(self.frame, self.stamp, "sr18")], attach=True)
        err = self.call("export", self.src, "-o", self.bundle, code=2)
        self.assertIn("attachments", err)
        self.assertFalse(self.bundle.exists())


class Commands(Case):
    def test_demo(self):
        result = json.loads(self.call("demo", "-o", self.bundle, "--json"))
        self.assertEqual((result["points"], result["frames"]), (12096, 7))
        self.assertEqual(result["pcd"], result["csv"])
        self.assertIn(
            "MATCH",
            self.call("compare", self.bundle / "pcd.mcap", self.bundle / "csv.mcap"),
        )

    def test_pack_sequence(self):
        inputs = []
        for i in range(3):
            t = studio()
            t.data["timestamp_s"] += i
            t.data["timestamp"] += i
            path = self.root / f"{i}.pcd"
            write_pcd(path, t)
            inputs.append(path)
        self.call(
            "pack",
            *inputs,
            "--frame-id",
            "lidar",
            "--topic",
            "/custom/scan",
            "--profile",
            "sr18-sdk",
            "-o",
            self.out,
        )
        report = json.loads(
            self.call("inspect", self.out, "--profile", "sr18-ros", "--json")
        )
        self.assertEqual(report["topics"], {"/custom/scan": 3})
        self.assertEqual(report["clocks"]["/custom/scan"]["first"]["stamp_ns"], STAMP)
        self.assertEqual(report["layouts"][0]["layout"]["frame_id"], "lidar")
        with self.out.open("rb") as f:
            s, c, m = next(make_reader(f).iter_messages())
            self.assertEqual(s.name, cdr.MSG)
            self.assertEqual(c.topic, "/custom/scan")
            self.assertEqual(m.log_time, STAMP)
        self.call(
            "pack",
            *inputs[::-1],
            "--frame-id",
            "lidar",
            "--profile",
            "sr18-sdk",
            "-o",
            self.src,
            code=2,
        )
        self.assertFalse(self.src.exists())

    def test_single_format_cannot_restore_missing_format(self):
        fixture.generate(self.src)
        self.call("export", self.src, "--format", "pcd", "-o", self.bundle)
        self.assertFalse((self.bundle / "csv").exists())
        self.call("restore", self.bundle, "--via", "csv", "-o", self.out, code=2)
        self.assertFalse(self.out.exists())
        self.call("restore", self.bundle, "--via", "pcd", "-o", self.out)
        self.call("compare", self.src, self.out)

    def test_mixed_layout_gate(self):
        t = simple(self.frame, VIEWER[:4])
        self.wrap(
            [
                cdr.encode(self.frame, self.stamp, "sr18"),
                cdr.encode(t, self.stamp, "rear"),
            ]
        )
        self.call(
            "export",
            self.src,
            "--profile",
            "sr18-ros",
            "--require",
            "channel,ring,point-time",
            "-o",
            self.bundle,
            code=3,
        )
        self.assertFalse(self.bundle.exists())
        self.assertEqual(self.check()["frames"], 2)

    def test_distinct_clocks_and_unrelated_payload(self):
        raw = cdr.encode(self.frame, self.stamp, "sr18")
        self.wrap([raw])
        r = self.check()
        self.assertEqual(r["publish_differs_from_log"], 1)
        self.assertEqual(r["log_differs_from_stamp"], 1)
        self.assertEqual((self.bundle / "other.bin").read_bytes(), b"\1\0\2")
        self.assertEqual(r["messages"], 2)

    def test_compare_different(self):
        self.wrap([cdr.encode(self.frame, self.stamp, "sr18")])
        self.wrap([cdr.encode(self.frame, self.stamp + 1, "sr18")], path=self.out)
        self.call("compare", self.src, self.out, code=2)

    def test_hashes_are_checked(self):
        fixture.generate(self.src)
        self.call("export", self.src, "-o", self.bundle)
        for name in ("manifest.jsonl", "other.bin", "pcd/000001.pcd", "csv/000001.csv"):
            file = self.bundle / name
            data = file.read_bytes()
            file.write_bytes(data + b"\0")
            self.call(
                "restore",
                self.bundle,
                "--via",
                "csv" if name.startswith("csv") else "pcd",
                "-o",
                self.out,
                code=2,
            )
            self.assertFalse(self.out.exists())
            file.write_bytes(data)

    def test_no_hidden_point_copy(self):
        fixture.generate(self.src)
        self.call("export", self.src, "-o", self.bundle)
        self.assertEqual((self.bundle / "other.bin").stat().st_size, 0)
        self.assertLess(
            (self.bundle / "manifest.jsonl").stat().st_size,
            self.src.stat().st_size // 8,
        )
        file = self.bundle / "pcd/000001.pcd"
        file.write_bytes(file.read_bytes()[:-1] + b"\xff")
        self.call("restore", self.bundle, "--via", "pcd", "-o", self.out, code=2)
        self.call("restore", self.bundle, "--via", "csv", "-o", self.out)
        self.call("compare", self.src, self.out)

    def test_no_clobber(self):
        fixture.generate(self.src)
        self.out.write_bytes(b"do not overwrite")
        self.call("demo", "-o", self.out, code=2)
        self.assertEqual(self.out.read_bytes(), b"do not overwrite")
        self.bundle.mkdir()
        self.call("export", self.src, "-o", self.bundle, code=2)
        self.assertEqual(list(self.bundle.iterdir()), [])

    def test_clock_must_agree(self):
        write_pcd(self.input, studio())
        self.call(
            "pack",
            self.input,
            "--frame-id",
            "sr18",
            "--profile",
            "sr18-sdk",
            "--stamp-ns",
            STAMP - 1,
            "-o",
            self.out,
            code=2,
        )
        self.assertFalse(self.out.exists())

    def test_refuse_untyped_raw_and_implicit_decoder(self):
        f = self.root / "input.raw"
        f.write_bytes(b"test")
        err = self.call("inspect", f, code=2)
        self.assertIn("authorized decoder", err)
        self.call(
            "raw",
            f,
            "--decoder",
            "raw_replay",
            "--edges",
            "keep",
            "--frame-id",
            "sr18",
            "-o",
            self.out,
            code=2,
        )
        self.assertFalse(self.out.exists())

    def test_strict_json(self):
        fixture.generate(self.src)
        report = json.loads(
            self.call("inspect", self.src, "--require", "offset", "--json", code=3)
        )
        self.assertEqual(report["code"], 3)
        self.assertIn("offset", report["error"])
        self.call("inspect", self.src, "--require", "misspelled", code=2)

    def test_changed_frame_with_new_file_checksum(self):
        fixture.generate(self.src)
        self.call("export", self.src, "-o", self.bundle)
        path = self.bundle / "csv/000001.csv"
        rows = path.read_text().splitlines()
        rows[1] = "12," + rows[1].split(",", 1)[1]
        path.write_text("\n".join(rows) + "\n")
        manifest = self.bundle / "manifest.jsonl"
        items = [json.loads(line) for line in manifest.read_text().splitlines()]
        frame = next(item for item in items if item["type"] == "frame")
        frame["csv_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        manifest.write_text("".join(json.dumps(item) + "\n" for item in items))
        meta = self.bundle / "report.json"
        report = json.loads(meta.read_text())
        report["manifest_sha256"] = hashlib.sha256(manifest.read_bytes()).hexdigest()
        meta.write_text(json.dumps(report))
        err = self.call("restore", self.bundle, "--via", "csv", "-o", self.out, code=2)
        self.assertIn("Point values changed", err)
        self.assertFalse(self.out.exists())

    def test_decoder_contract(self):
        import sys
        from types import SimpleNamespace

        f = self.root / "example.raw"
        f.write_bytes(b"no recorded data")

        def stub(cmd, **options):
            self.assertEqual(cmd[1:3], [str(f.resolve()), "--pcd-dir"])
            self.assertFalse(options.get("shell", False))
            folder = Path(cmd[-1])
            folder.mkdir()
            for i in range(3):
                t = studio()
                t.data["timestamp_s"] += i
                t.data["timestamp"] += i
                write_pcd(folder / f"frame-{i:06d}.pcd", t)
            return SimpleNamespace(returncode=0)

        with patch("sr18_roundtrip.raw.subprocess.run", side_effect=stub):
            r = json.loads(
                self.call(
                    "raw",
                    f,
                    "--decoder",
                    sys.executable,
                    "--edges",
                    "interior",
                    "--frame-id",
                    "sr18",
                    "-o",
                    self.out,
                    "--json",
                )
            )
        self.assertEqual(r["frames"], 1)
        self.assertEqual(r["points"], 36)
        self.assertEqual(
            r["clocks"]["/sr18/points"]["first"]["stamp_ns"], STAMP + 10**9
        )


if __name__ == "__main__":
    unittest.main()

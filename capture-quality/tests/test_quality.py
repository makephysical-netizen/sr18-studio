import io
import json
import os
from pathlib import Path
import random
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from sr18_quality.example import packet, polynomial, synthetic
from fixtures import N, simple, bad, imu, points, diag, bag, observation, MAGIC
from sr18_quality import check_file, check_snapshots, as_json, check_live
from sr18_quality.common import Report
from sr18_quality.live import snapshot, endpoint
from sr18_quality.cli import finalized
from sr18_quality.report import html_report, text_report
from sr18_quality.wire import checkword, raw


class Cases(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)

    def run_file(self, data, ext=".raw", error=None, **options):
        f = self.base / ("sensor" + ext)
        f.write_bytes(data)
        self.result = d = check_file(f, **options)
        self.assertEqual(d["complete"], error is None, d["findings"])
        if error:
            self.assertEqual(d["verdict"], "invalid")
            self.assertIn(error, d["findings"])
        self.assertEqual(json.loads(as_json(d)), d)
        self.assertNotIn(str(self.base), as_json(d))
        self.assertEqual(f.read_bytes(), data)
        for g in d["groups"].values():
            self.assertTrue({"source", "clock", "first", "last", "values"} <= set(g))
        return {k: g["values"] for k, g in d["groups"].items()}

    def bag(self, msgs, **kwargs):
        return self.run_file(bag(msgs), ".mcap", **kwargs)

    def test_crc_vectors(self):
        self.assertEqual(checkword(b"123456789"), struct.pack("<I", 0x0376E6E7))
        for length in [1, 24, 30, 32, 83, 84, 528]:
            data = bytes(i % 256 for i in range(length))
            self.assertEqual(checkword(data), polynomial(data))

    def test_demo_turns(self):
        g = self.run_file(b"".join(synthetic()))
        self.assertEqual(g["angles"]["steps_per_turn"], {"583": 1, "600": 1})
        self.assertEqual(g["angles"]["missing_steps"], 17)
        self.assertEqual(g["angles"]["skipped_steps_contiguous"], 17)
        self.assertEqual(g["cloud"]["sequence"]["gap_events"], 0)
        self.assertEqual(g["cloud"]["sequence"]["wraps"], 1)
        self.assertEqual(g["imu"]["sequence"]["gap_events"], 1)
        self.assertEqual(g["wire"]["boundary_crc_rejects"], 0)
        self.assertEqual(g["angles"]["short_turns"], 1)

    def test_10hz_formula(self):
        g = self.run_file(b"".join(synthetic(300)))
        self.assertEqual(g["angles"]["expected_steps"], 300)
        self.assertEqual(g["angles"]["missing_steps"], 17)

    def test_profile_veto(self):
        cloud = b"".join(synthetic())
        for extra in [packet("multi"), packet("cloud", angle=36000), packet("cloud", usec=1)]:
            g = self.run_file(cloud + extra)
            self.assertIsNone(g["angles"]["expected_steps"])
            self.assertIsNone(g["angles"]["missing_steps"])

    def test_edges_and_short_reads(self):
        parts = [packet("cloud", i, i * 333, i * 60) for i in range(21)]
        b = parts[0][31:] + b"".join(parts[1:20]) + parts[-1][:18]
        for block in [1, 3, 100, 531, 532, 533, 1024, 6000]:
            r = Report("raw")
            raw(io.BytesIO(b), r, block)
            w = r.groups["wire"]["values"]
            self.assertEqual(w["validated_packets"], {"cloud": 19})
            self.assertEqual((w["leading_bytes"], w["trailing_bytes"]), (56, 18))
            self.assertEqual(w["boundary_crc_rejects"], 0)
            self.assertIsNone(r.groups["angles"]["values"]["missing_steps"])

    def test_aligned_crc_and_recovery(self):
        d = packet("imu") + bad(packet("imu", 1, 5000)) + packet("imu", 2, 10000)
        g = self.run_file(d)
        self.assertEqual(g["wire"]["rejects_by_stream"], {"imu": 1})
        self.assertEqual(g["wire"]["interior_bytes"], 34)
        self.assertEqual(g["imu"]["sequence"]["absent_candidates"], 1)
        self.assertEqual(g["imu"]["sequence"]["gaps_matching_time"], 1)
        self.assertEqual(g["imu"]["long_with_continuous_sequence"], 0)

    def test_bad_candidate_unaligned(self):
        g = self.run_file(bad(packet("cloud")) + packet("cloud", padded=False))
        self.assertEqual(g["wire"]["unpadded_cloud_crc"], 1)
        self.assertEqual(g["wire"]["unaligned_bad_candidates"], {"cloud": 1})
        self.assertEqual(g["wire"]["boundary_crc_rejects"], 0)

    def test_corrupt_only_and_truncated(self):
        for b in (b"", bad(packet("status")), b"\xee\xff" * 15, packet("imu")[:-1]):
            self.run_file(b, error="raw.empty")
            self.assertIsNone(self.result["groups"]["wire"]["values"]["boundary_crc_rejects"])

    def test_imu_wrap_duplicate_reset(self):
        data = b"".join(
            packet("imu", s, 5000 * i) for i, s in enumerate([65535, 0, 0, 1, 65000, 65003])
        )
        seq = self.run_file(data)["imu"]["sequence"]
        self.assertEqual(
            [
                seq[k]
                for k in (
                    "wraps",
                    "duplicate",
                    "back_or_reset",
                    "gap_events",
                    "absent_candidates",
                    "gaps_matching_time",
                )
            ],
            [1, 1, 1, 1, 2, 0],
        )

    def test_timestamp_duplicate_reverse_invalid(self):
        b = bytearray(packet("imu", 3, 2000)[:-4])
        b[10] = 0
        g = self.run_file(
            packet("imu", 0, 5000)
            + packet("imu", 1, 5000)
            + packet("imu", 2, 1000)
            + b
            + polynomial(b + b"\0\0")
        )
        self.assertEqual(
            [g["imu"][k] for k in ("invalid_time", "duplicate_time", "backward_time")], [1, 1, 1]
        )

    def test_imu_clock_gap_without_sequence_gap(self):
        g = self.run_file(packet("imu", 8) + packet("imu", 9, 15000))
        self.assertEqual(g["imu"]["long_with_continuous_sequence"], 1)
        self.assertEqual(g["imu"]["sequence"]["gap_events"], 0)

    def test_telemetry_only(self):
        g = self.run_file(packet("imu") + packet("imu", 1, 5000))
        self.assertEqual(g["cloud"]["count"], 0)
        self.assertIsNone(g["device"]["last_fault_count"])
        self.assertIn("cloud.telemetry", self.result["findings"])

    def test_standby_zero_faults(self):
        g = self.run_file(packet("status", state=3, code=111))
        self.assertEqual(g["device"]["last_state"], "standby")
        self.assertEqual(g["device"]["last_fault_count"], 0)
        self.assertIsNone(g["device"]["observed_codes"])
        self.assertIn("device.standby", self.result["findings"])
        self.assertIn("待机", html_report(self.result, "zh"))
        self.assertIn("standby", text_report(self.result))

    def test_status_history(self):
        g = self.run_file(
            packet("status", state=2, code=533, faults=1) + packet("status") + packet("cloud")
        )
        self.assertEqual(g["device"]["states"], {"shutdown": 1, "normal": 1})
        self.assertEqual(g["device"]["observed_codes"], {"0x0215": 1})
        self.assertEqual(g["device"]["reports_with_faults"], 1)

    def test_unknown_state_and_zero_points(self):
        g = self.run_file(packet("status", state=7) + packet("cloud", zero=True))
        self.assertEqual(g["device"]["last_state"], "unknown")
        self.assertEqual(g["cloud"]["zero_range"], 18)
        self.assertIn("cloud.empty", self.result["findings"])

    def test_mcap_container(self):
        g = self.bag(simple())
        self.assertTrue(g["container"]["data_crc_verified"])
        self.assertTrue(g["container"]["summary_crc_verified"])
        self.assertEqual(g["container"]["chunks_crc_checked"], 1)
        self.assertEqual(g["coverage"]["bracketed"], 1)
        self.assertIsNone(g["imu"]["sequence"])
        self.assertIsNone(g["imu_log"]["record_sequence"])
        self.assertIsNone(g["receiver"]["counters"]["imu_seq_gaps"])

    def test_mcap_no_crc(self):
        for chunk in [True, False]:
            g = self.run_file(bag(simple(), crc=False, chunk=chunk), ".mcap")
            self.assertIsNone(g["container"]["data_crc_verified"])
            self.assertIn("mcap.coverage", self.result["findings"])

    def test_mcap_crc_damage(self):
        for name in ["chunk", "data", "summary"]:
            self.run_file(bag(simple(), damage=name), ".mcap", "mcap.crc_" + name)

    def test_mcap_truncation(self):
        b = bag(simple())
        for i in (0, 7, 9, 22, 254, len(b) - 10, len(b) - 1):
            p = self.base / "input.mcap"
            p.write_bytes(b[:i])
            self.assertFalse(check_file(p)["complete"])
        self.run_file(b + b"extra", ".mcap", "mcap.truncated")

    def test_mcap_caps_profile_compression(self):
        self.run_file(MAGIC + struct.pack("<BQ", 1, 2**50), ".mcap", "mcap.length")
        self.run_file(bag(simple(), profile="ros1"), ".mcap", "mcap.profile")
        self.run_file(bag(simple(), compression="unrecognized"), ".mcap", "mcap.codec")

    def test_big_endian_padded(self):
        g = self.bag([(1, N, points(N, big=True, padding=24)), (2, N, imu(N, big=True))])
        self.assertEqual(g["cloud"]["points"], 2)
        self.assertEqual(g["cloud"]["nonfinite_xyz"], 0)
        self.assertEqual(g["imu"]["count"], 1)

    def test_point_schema(self):
        for kwargs, reason in (
            ({"malformed": True}, "ros.layout"),
            ({"missing": True}, "ros.xyz"),
            ({"mismatch": True}, "ros.layout"),
        ):
            self.bag([(1, N, points(N, **kwargs))], error=reason)

    def test_point_nan_origin_invalid_time(self):
        g = self.bag(
            [
                (1, N, points(N, [(0, 0, 0, 0.003), (float("nan"), 1, 1, 0.001), (1, 2, 3, -1)])),
                (2, N, imu(N, float("inf"))),
            ]
        )
        self.assertEqual(
            [
                g["cloud"][k]
                for k in [
                    "nonfinite_xyz",
                    "origin_xyz",
                    "invalid_point_times",
                    "backward_point_times",
                    "dense_conflicts",
                ]
            ],
            [1, 1, 1, 1, 1],
        )
        self.assertEqual(g["imu"]["nonfinite_vectors"], 1)

    def test_empty_cloud(self):
        g = self.bag([(1, N, points(N, []))])
        self.assertEqual(g["cloud"]["empty"], 1)
        self.assertEqual(g["imu"]["count"], 0)

    def test_header_and_recorder_clocks_are_separate(self):
        g = self.bag(
            [
                (2, N, imu(N), 1, 6, 11),
                (2, N, imu(N - 1), 4, 7, 11),
                (2, N, imu(N, invalid=True), 5, 5, 12),
            ]
        )
        self.assertEqual(g["imu"]["backward_time"], 1)
        self.assertEqual(g["imu"]["invalid_time"], 1)
        self.assertEqual(g["imu_log"]["backward_time"], 1)
        self.assertEqual(g["imu_publish"]["duplicate_time"], 1)
        self.assertEqual(g["imu_log"]["record_sequence"]["gap_events"], 1)
        self.assertIsNone(g["imu"]["sequence"])

    def test_timestamp_holes_and_edges(self):
        g = self.bag(
            [
                (2, N, imu(N)),
                (1, N, points(N)),
                (2, N + 10000000, imu(N + 10000000)),
                (1, N + 10000000, points(N + 10000000)),
            ]
        )
        self.assertEqual(g["coverage"]["bracketed_with_imu_gaps"], 1)
        self.assertEqual(g["coverage"]["end_after_imu"], 1)
        self.assertEqual(g["imu"]["long_intervals"], 1)
        self.assertIsNone(g["receiver"]["counters"]["imu_seq_gaps"])

    def test_cadence_auto_and_manual(self):
        for dt in [10**8, 2 * 10**8]:
            ts = [N + i * dt for i in [0, 1, 2, 4, 5]]
            g = self.bag([(1, s, points(s)) for s in ts])
            self.assertEqual(g["cloud"]["long_intervals"], 1)
        g = self.bag([(1, s, points(s)) for s in [N, N + 50000000]], cloud_hz=20)
        self.assertEqual(g["cloud"]["short_intervals"], 0)

    def test_topics(self):
        self.run_file(bag(simple(), prefix="/test"), ".mcap", "mcap.topics")
        self.run_file(
            bag(simple(), prefix="/test"),
            ".mcap",
            topics=("/test/points", "/test/imu", "/diagnostics"),
        )
        self.run_file(bag(simple(), schema="std_msgs/msg/String"), ".mcap", "ros.type")
        self.bag(simple(), imu_hz=float("nan"), error="ros.options")

    def test_diagnostic_windows(self):
        a = dict(
            crc_drops=41, imu_seq_gaps=12, last_device_state="standby", fault_codes_in_last_report=0
        )
        g = self.bag([(3, N, diag(N, a)), (3, N + 1, diag(N + 1, dict(a, crc_drops=43)))])
        counters = g["receiver"]["counters"]
        self.assertEqual(counters["crc_drops"]["delta"], 2)
        self.assertEqual(counters["imu_seq_gaps"]["delta"], 0)
        self.assertEqual(g["device"]["last_state"], "standby")
        self.assertIn("cloud.telemetry", self.result["findings"])
        self.assertEqual(counters["crc_drops"]["last"], N + 1)
        self.assertIsNone(g["imu"]["sequence"])

    def test_diagnostics_single_reset_reverse(self):
        for series in [[(N, 12)], [(N, 12), (N + 1, 0)], [(N, 12), (N - 1, 15)]]:
            g = self.bag([(3, t, diag(t, dict(imu_seq_gaps=v))) for t, v in series])
            self.assertIsNone(g["receiver"]["counters"]["imu_seq_gaps"]["delta"])
            self.assertIsNone(g["device"]["last_fault_count"])

    def test_live_snapshot_privacy(self):
        x = snapshot(
            dict(
                live=dict(
                    frames=10,
                    imu_count=20,
                    stamp="7.000000023",
                    serial="private",
                    diagnostic=dict(crc_drops="4", hardware="private"),
                    imu=[dict(stamp="7.000000012", a=[1, 2, 3])],
                ),
                receiver_running=True,
                port="private",
            ),
            N,
        )
        self.assertNotIn("private", json.dumps(x))
        self.assertEqual(x["cloud_stamp"], 7000000023)
        self.assertEqual(x["imu_stamp"], 7000000012)

    def test_live_unchanged_counter(self):
        d = check_snapshots([observation(N, 25, 100), observation(2 * N, 30, 300)])
        self.assertEqual(d["groups"]["cloud"]["values"]["count"], 5)
        self.assertEqual(d["groups"]["imu"]["values"]["count"], 200)
        self.assertEqual(d["groups"]["receiver"]["values"]["counters"]["crc_drops"]["delta"], 0)
        self.assertEqual(d["verdict"], "limited")

    def test_live_standby_and_no_cloud(self):
        d = check_snapshots(
            [observation(N, 0, 1, "standby"), observation(2 * N, 0, 201, "standby")]
        )
        self.assertIn("device.standby", d["findings"])
        self.assertIn("cloud.telemetry", d["findings"])
        self.assertEqual(d["groups"]["device"]["values"]["last_fault_count"], 0)

    def test_live_reset_and_bad_order(self):
        for t in (N, N + 1):
            d = check_snapshots([observation(N, 10, 100), observation(t, 2, 200, crc=0)])
            self.assertIsNone(d["groups"]["cloud"]["values"]["count"])
            self.assertIsNone(d["groups"]["receiver"]["values"]["counters"]["crc_drops"]["delta"])
            self.assertIn("receiver.reset", d["findings"])

    def test_loopback_only(self):
        self.assertEqual(endpoint("http://localhost:17618"), ("127.0.0.1", 17618))
        self.assertEqual(endpoint("http://[::1]:18080"), ("::1", 18080))
        with patch("http.client.HTTPConnection") as conn:
            for addr in (
                "http://host.example",
                "http://127.0.0.1.example",
                "file:///tmp/x",
                "http://user@localhost",
                "http://127.0.0.1:0",
                "http://localhost/foo",
            ):
                self.assertIn("live.url", check_live(1, addr)["findings"])
            conn.assert_not_called()

    def test_file_changed(self):
        from sr18_quality import raw as inspect

        p = self.base / "changing.raw"
        p.write_bytes(packet("cloud"))

        def change(s, r):
            inspect(s, r)
            with p.open("ab") as f:
                f.write(packet("imu"))

        with patch("sr18_quality.raw", change):
            d = check_file(p)
        self.assertIn("input.changed", d["findings"])
        self.assertFalse(d["complete"])

    def test_library_ignores_unfinalized(self):
        a, b = self.base / "sr18-a.raw", self.base / "sr18-b.raw"
        a.write_bytes(packet("imu"))
        b.write_bytes(packet("imu"))
        (self.base / "sr18-b.raw.done").touch()
        folder = self.base / "sr18-archive"
        folder.mkdir()
        bagfile = folder / "recording.mcap"
        bagfile.write_bytes(bag(simple()))
        self.assertEqual(list(finalized(self.base)), [b])
        (folder / "metadata.yaml").touch()
        self.assertEqual(set(finalized(self.base)), {b, bagfile})
        (folder / "second.mcap").touch()
        self.assertEqual(list(finalized(self.base)), [b])

    @unittest.skipIf(os.name == "nt", "symlinks depend on Windows privileges")
    def test_link_rejection(self):
        target = self.base / "real.raw"
        target.write_bytes(packet("cloud"))
        link = self.base / "sr18-link.raw"
        link.symlink_to(target)
        (self.base / "sr18-link.raw.done").touch()
        self.assertIn("input.regular", check_file(link)["findings"])
        self.assertEqual(list(finalized(self.base)), [])

    def test_bounded_examples(self):
        g = self.run_file(packet("imu") * 200)
        self.assertEqual(g["imu"]["duplicate_time"], 199)
        self.assertEqual(self.result["event_totals"]["imu.time_duplicate"], 199)
        self.assertLessEqual(len(self.result["events"]), 32)

    def test_cli_json_and_status(self):
        cmd = [sys.executable, "-ISB", str(Path(__file__).resolve().parents[1] / "check.py")]
        p = subprocess.run(cmd + ["--demo", "--strict", "--json"], capture_output=True)
        self.assertEqual(p.returncode, 1)
        self.assertEqual(json.loads(p.stdout)["groups"]["angles"]["values"]["missing_steps"], 17)
        p = subprocess.run(cmd + [str(self.base / "absent.raw"), "--json"], capture_output=True)
        self.assertEqual(p.returncode, 2)
        self.assertFalse(json.loads(p.stdout)["complete"])

    def test_cli_html_no_overwrite(self):
        cmd = [sys.executable, "-ISB", str(Path(__file__).resolve().parents[1] / "check.py")]
        dest = self.base / "new folder"
        p = self.base / "点云 & 1.raw"
        p.write_bytes(packet("status", state=3))
        args = cmd + [str(p), "--lang", "zh", "--out", str(dest)]
        subprocess.run(args, check=True, capture_output=True)
        title = (dest / "index.html").read_text(encoding="utf8")
        self.assertIn("待机", title)
        self.assertIn("standby", title)
        self.assertNotIn("<script", title)
        self.assertNotIn("点云 & 1.raw", (dest / "index-zh.html").read_text(encoding="utf8"))
        self.assertEqual(subprocess.run(args, capture_output=True).returncode, 2)
        self.assertEqual((dest / "index.html").read_text(encoding="utf8"), title)

    def test_malformed_corpus(self):
        rng = random.Random(17)
        p = self.base / "case.mcap"
        for _ in range(100):
            buf = bytearray(bag(simple()))
            pos = rng.randrange(len(buf))
            buf[pos] ^= 1 << rng.randrange(8)
            p.write_bytes(buf)
            d = check_file(p)
            self.assertFalse(d["complete"])
            self.assertNotIn("Traceback", html_report(d))

    def test_live_and_error_have_no_hash(self):
        from sr18_quality.cli import output

        live = check_snapshots([observation(N, 10, 200), observation(2 * N, 15, 400)])
        out = self.base / "reports"
        out.mkdir()
        entries = []
        output(out, entries, "Live", live, "zh", False)
        output(out, entries, "Missing", check_file(self.base / "gone.mcap"), "zh", False)
        title = (out / "index.html").read_text(encoding="utf8")
        self.assertIn("Live", title)
        self.assertIn("无法核验", title)

    def test_slow_connection_uses_elapsed_time(self):
        from sr18_quality.live import observe

        clock = [0]

        def advance(n):
            clock[0] += n

        def slow(_):
            advance(2.5)
            return int(clock[0] * 1e9)

        with (
            patch("sr18_quality.live.sample", slow),
            patch("time.monotonic", side_effect=lambda: clock[0]),
            patch("time.sleep", advance),
        ):
            rows = list(observe("local", 60))
        duration = (rows[-1] - rows[0]) * 1e-9
        self.assertGreaterEqual(duration, 60)
        self.assertLessEqual(duration, 62.5)
        self.assertLess(len(rows), 30)

    def test_log_pause_does_not_create_device_gap(self):
        g = self.bag(
            [
                (2, N, imu(N), 0, N, N),
                (2, N + 5000000, imu(N + 5000000), 0, N + 25000000, N + 5000000),
            ]
        )
        self.assertEqual(g["imu_log"]["pauses"], 1)
        self.assertEqual(g["imu_publish"]["pauses"], 0)
        self.assertEqual(g["imu"]["long_intervals"], 0)
        self.assertIsNone(g["imu"]["sequence"])

    def test_changed_time_source(self):
        g = self.bag(
            [
                (3, N, diag(N, dict(crc_drops=1, time_source="device"))),
                (3, N + 1, diag(N + 1, dict(crc_drops=1, time_source="host_synced"))),
            ]
        )
        self.assertEqual(g["receiver"]["time_source_samples"], {"device": 1, "host_synced": 1})
        self.assertIn("receiver.clock_change", self.result["findings"])

    def test_counter_subset_and_invalid_time(self):
        def mk(i):
            return diag(i, {"crc_drops": "4"})

        g = self.bag(
            [
                (3, N, mk(N)),
                (3, N + 1, mk(N + 1)),
                (3, N + 2, diag(N + 2, {"imu_seq_gaps": "0", "device_state": ""})),
            ]
        )
        self.assertEqual(g["receiver"]["counters"]["crc_drops"]["last"], N + 1)
        self.assertIsNone(g["receiver"]["counters"]["imu_seq_gaps"]["delta"])

    def test_no_opposite_inference_from_scan_without_imu(self):
        g = self.bag([(1, N, points(N)), (1, N + 200000000, points(N + 200000000))])
        self.assertIsNone(g["receiver"]["counters"]["imu_seq_gaps"])
        self.assertIsNone(g["imu"]["long_intervals"])
        self.assertIn("imu.missing", self.result["findings"])

    def test_raw_status_clock_outside_crc(self):
        b = bytearray(packet("status", state=3))
        b[7] = 0
        g = self.run_file(b)
        self.assertIn("device.time", self.result["findings"])
        self.assertEqual(g["device"]["last_state"], "standby")
        self.assertIsNone(g["device"]["first_unprotected_status_us"])

    def test_report_navigation_even_with_missing_data(self):
        import re

        samples = [
            check_file(self.base / "unknown.mcap"),
            check_file(self.base / "not-supported.zip"),
            check_snapshots([observation(N, 0, 0)]),
        ]
        self.bag([(2, N, imu(N))])
        samples.append(self.result)
        self.assertIn("coverage", self.result["groups"])
        self.run_file(packet("status", state=3))
        samples.append(self.result)
        for d in samples:
            for lang in ("en", "zh"):
                doc = html_report(d, lang)
                anchors = re.findall('href="#([^"]+)"', doc)
                self.assertGreaterEqual(len(anchors), 8)
                for key in anchors:
                    self.assertIn('id="' + key + '"', doc)

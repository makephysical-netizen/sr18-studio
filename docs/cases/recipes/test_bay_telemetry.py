"""Run with Python 3.10 or newer. No packages or network needed."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

root = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("demo", root / "bay_telemetry.py")
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)


def run_file(name, ms=500):
    samples = root / "csv" if (root / "csv").is_dir() else root
    return list(demo.replay(demo.read_csv(samples / name), ms))


class TelemetryTest(unittest.TestCase):
    def setUp(self):
        self.rows = run_file("pallet_dwell-gap.csv")
        self.full = run_file("pallet_dwell.csv")

    def test_download_matches(self):
        self.assertEqual(self.rows, json.loads((root / "bay-telemetry.json").read_text()))

    def test_clock(self):
        for rows in (self.rows, self.full):
            self.assertEqual([p["ts"] for p in rows], list(range(1767225600000, 1767225610001, 100)))

    def test_missing_is_explicit(self):
        absent = [i for i, p in enumerate(self.rows) if not p["values"]["sim_observed"]]
        self.assertEqual(absent, [43, 44, 45, 46, 47])
        for i in absent:
            self.assertEqual(self.rows[i]["values"], {
                "sim_observed": False, "sim_bay_a": "UNKNOWN", "sim_bay_b": "UNKNOWN",
                "sim_count_label": "Unknown"
            })

    def test_restart(self):
        for i in range(48, 53):
            v = self.rows[i]["values"]
            self.assertEqual([v["sim_bay_a"], v["sim_bay_b"], v["sim_count_label"]],
                             ["WAITING", "WAITING", "0 / 2"])
        self.assertEqual(self.rows[53]["values"]["sim_count_label"], "2 / 2")
        self.assertEqual(self.rows[55]["values"]["sim_count_label"], "1 / 2")

    def test_control(self):
        self.assertEqual(self.full[45]["values"]["sim_count_label"], "2 / 2")
        self.assertEqual(self.full[50]["values"]["sim_count_label"], "2 / 2")
        self.assertEqual(self.full[80]["values"]["sim_bay_a"], "NO_RETURN")

    def test_longer_minimum(self):
        for name, first in (("pallet_dwell.csv", 30), ("pallet_dwell-gap.csv", 30)):
            rows = run_file(name, 2000)
            self.assertEqual(next(i for i, p in enumerate(rows)
                                  if p["values"]["sim_count_label"] == "1 / 2"), first)
            self.assertFalse(any(p["values"]["sim_bay_b"] == "QUALIFIED" for p in rows))

    def test_report_even_at_edges(self):
        ticks = list(demo.replay({4200: (1, 0)}))
        self.assertEqual(sum(v["values"]["sim_observed"] for v in ticks), 1)
        self.assertEqual(ticks[0]["values"]["sim_bay_a"], "UNKNOWN")
        self.assertEqual(ticks[-1]["values"]["sim_bay_a"], "UNKNOWN")

    def test_interval_limit(self):
        for interval, expected in ((300, "QUALIFIED"), (400, "WAITING")):
            run = list(demo.replay({0: (1, 0), interval: (1, 0)}, 300))
            self.assertEqual(run[interval // 100]["values"]["sim_bay_a"], expected)

    def test_invalid_flags_and_settings(self):
        for data in ({}, {1: (1, 1)}, {0: ("0", 1)}, {0: (0, 2)}, {0: None}, {0: (True, 1)}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                list(demo.replay(data))
        for minimum in (-2, 0, 3.5, True, 10001):
            with self.subTest(minimum=minimum), self.assertRaises(ValueError):
                list(demo.replay({0: (0, 1)}, minimum))

    def test_bad_csv(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "input.csv"
            for line in ("", "0,0", "0,1,", "0,0,x", "0,0,0,1", "0.05,0,1", "NaN,1,1",
                         "0,1,0\n0,0,1", "2,1,1\n1,1,0", "10.1,1,0", "0.1000001,0,1"):
                p.write_text("time_s,present_A,present_B\n" + line, encoding="utf-8")
                with self.subTest(line=line), self.assertRaises(ValueError):
                    demo.read_csv(p)
            p.write_text("time,other\n1,2", encoding="utf-8")
            with self.assertRaises(ValueError):
                demo.read_csv(p)


if __name__ == "__main__":
    unittest.main()

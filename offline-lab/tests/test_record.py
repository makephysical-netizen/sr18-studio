"""Blank templates, record integrity and review boundaries."""

import csv
import importlib.util
from pathlib import Path
import tempfile
import unittest
from sr18_lab.visibility import FIELDS

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("lab_record", ROOT / "examples/check_record.py")
record = importlib.util.module_from_spec(spec)
spec.loader.exec_module(record)


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name)
        self.rows = []
        for k in ("capture", "reference"):
            f = self.d / (k + ".csv")
            f.write_text(k, encoding="ascii")
            self.rows.append(
                dict(
                    zip(
                        record.HEADER,
                        [
                            "demo",
                            "target",
                            "one",
                            k,
                            f.name,
                            record.fingerprint(f),
                            "fake",
                            "level",
                            "local",
                            "synthetic",
                            "0",
                            "500",
                            "ruler",
                            "local_only",
                        ],
                    )
                )
            )

    def check(self, rows=None):
        card = self.d / "card.csv"
        with card.open("w", newline="", encoding="ascii") as f:
            w = csv.DictWriter(f, fieldnames=record.HEADER)
            w.writeheader()
            w.writerows(self.rows if rows is None else rows)
        return record.verify(card)

    def test_templates(self):
        root = ROOT / "recipes"
        self.assertEqual(
            (root / "record-template.csv").read_text().strip(), ",".join(record.HEADER)
        )
        self.assertEqual((root / "observation-template.csv").read_text().strip(), ",".join(FIELDS))
        with self.assertRaises(ValueError):
            record.verify(root / "record-template.csv")

    def test_hash_and_privacy(self):
        q = self.check()
        self.assertEqual(q["verified"], 2)
        self.assertTrue(q["complete_metadata"])
        self.assertFalse(q["publication_authorized"])
        self.assertFalse(q["physical_evidence_checked"])
        self.assertNotIn(str(self.d), str(q))

    def test_renamed(self):
        result = self.check(self.rows + [dict(r, trial="two") for r in self.rows])
        self.assertIn([4, "reused_capture"], result["issues"])

    def test_stale(self):
        (self.d / "capture.csv").write_text("new")
        result = self.check()
        self.assertFalse(result["complete_metadata"])
        self.assertEqual(result["verified"], 1)

    def test_extra_fields(self):
        result = self.check([dict(r, case="imu") for r in self.rows])
        self.assertEqual(
            {q[1] for q in result["issues"]},
            {"missing_calibration", "missing_events", "missing_timing", "missing_mount"},
        )

    def test_rejected(self):
        for key, val in [
            ("file", "../file"),
            ("file", "/tmp/one"),
            ("sha256", "x"),
            ("start_ns", "501"),
            ("end_ns", "9223372036854775808"),
            ("rights", "publish"),
            ("run", "=na"),
        ]:
            with self.assertRaises(ValueError):
                self.check([dict(self.rows[0], **{key: val}), self.rows[1]])

    def test_different_cases(self):
        for case in record.CASES:
            q = self.check([dict(r, case=case) for r in self.rows])
            self.assertFalse(q["publication_authorized"])

    def test_unknown(self):
        result = self.check([dict(r, mount="unknown") for r in self.rows])
        self.assertFalse(result["complete_metadata"])

    def test_conflicting_context(self):
        with self.assertRaises(ValueError):
            self.check([dict(self.rows[0], clock="other"), self.rows[1]])

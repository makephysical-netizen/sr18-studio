"""Offline checks for norfair_gap_audit.py. Run from the same environment."""
import csv
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("demo", ROOT / "norfair_gap_audit.py")
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)


def check_trace(*sequence):
    audit = demo.Audit()
    for f, row in enumerate(sequence):
        audit.step(f, [] if row is None else [row])
    audit.finish()
    return audit


class Reconciliation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {key: demo.replay(key) for key in demo.RUNS}

    def test_independent_counts(self):
        expected = {"complete": (4, 0, 0), "gap": (3, 1, 0), "turn": (3, 0, 1),
                    "new_id": (3, 0, 1), "lost": (3, 0, 1)}
        for key, r in self.cases.items():
            with self.subTest(case=key):
                self.assertEqual(len(r["log"]), 101)
                final = r["log"][-1]
                self.assertEqual((final["counted"], final["review"], len(r["unresolved"])), expected[key])
                self.assertEqual([e["end_ms"] for e in r["events"] if e["lane"] == 1],
                                 [2000, 6000, 8000])
                self.assertEqual([e["lane"] for e in r["events"] if e["kind"] == "counted"],
                                 [1, 2, 1, 1] if key == "complete" else [1, 1, 1])

    def test_original_counts_if_available(self):
        for case, name in [("complete", "norfair_lanes.csv"), ("gap", "norfair_lanes-gap.csv")]:
            path = ROOT / "csv" / name
            self.assertTrue(path.is_file(), "Include both reference CSVs in the download")
            with path.open(encoding="utf-8", newline="") as f:
                ref = list(csv.DictReader(f))
            self.assertEqual(len(ref), 101)
            for raw, point in zip(ref, self.cases[case]["log"]):
                self.assertEqual(round(float(raw["time_s"]) * 1000), point["time_ms"])
                self.assertEqual(point["counted"], int(raw["lane_1"]) + int(raw["lane_2"]))
                for lane in [1, 2]:
                    expected = sum(e["kind"] == "counted" and e["lane"] == lane
                                   and e["end_ms"] <= point["time_ms"] for e in self.cases[case]["events"])
                    self.assertEqual(expected, int(raw[f"lane_{lane}"]))

    def test_gap_brackets_only(self):
        r = self.cases["gap"]
        before, after = r["log"][37], r["log"][43]
        self.assertEqual(before["track"], after["track"])
        self.assertEqual((before["observation_m"], after["observation_m"]), (-.625, .875))
        c, = [e for e in r["events"] if e["kind"] == "review"]
        self.assertEqual((c["lane"], c["direction"], c["missed"]), (2, "+x", 5))
        self.assertEqual((c["start_ms"], c["end_ms"], c["model_ms"]), (3700, 4300, 3950))
        self.assertTrue(all(p["observation_m"] is None for p in r["log"][38:43]))
        self.assertTrue(r["log"][40]["pending"])
        self.assertFalse(r["log"][43]["pending"])
        self.assertEqual(r["log"][42]["review"], 0)
        self.assertEqual(r["log"][43]["review"], 1)

    def test_turnback_prediction_does_not_count(self):
        a = self.cases["gap"]["log"]
        b = self.cases["turn"]["log"]
        for f in range(38, 43):
            self.assertEqual(a[f]["prediction_m"], b[f]["prediction_m"])
        self.assertGreater(b[40]["prediction_m"], 0)
        self.assertLess(-.625 + .25**2/(4 * .02525), 0)  # negative even at the vertex
        self.assertEqual(b[37]["track"], b[43]["track"])
        self.assertEqual(b[43]["observation_m"], -.034)
        self.assertEqual(self.cases["turn"]["unresolved"][0]["reason"], "no measured side change")

    def test_expiration_and_new_id(self):
        log = self.cases["new_id"]["log"]
        self.assertNotEqual(log[46]["track"], log[37]["track"])
        self.assertGreater(log[46]["observation_m"], 0)
        self.assertIsNone(self.cases["lost"]["log"][46]["track"])
        for key in ["lost", "new_id"]:
            self.assertEqual(self.cases[key]["unresolved"][0]["reason"], "track ended")

    def test_ambiguous_examples(self):
        before = (11, 2, -.5, -.5)
        predict = (11, 2, None, .7)
        after = (11, 2, .4, .4)
        for seq in [(predict, None), (predict,), (predict, (11, 1, .4, .4)),
                    (predict, (33, 2, .4, .4)), (predict, None, after),
                    (predict, (11, 2, -.1, .2)), ((11, 2, None, .7),)*7 + (after,)]:
            with self.subTest(sequence=seq):
                a = check_trace(before, *seq)
                self.assertEqual((a.events, len(a.unresolved)), ([], 1))
                self.assertFalse(a.pending)

    def test_uninterrupted_and_half_open_gate(self):
        def obs(x):
            return (3, 1, x, x)
        a = check_trace(*map(obs, [-1., 0., 0., .5, .2, .0, -.1, .1]))
        self.assertEqual([e["end_ms"] for e in a.events], [100, 700])
        self.assertEqual([e["kind"] for e in a.events], ["counted", "counted"])
        self.assertEqual(check_trace(obs(.1), obs(-.2)).events, [])
        self.assertEqual(check_trace(obs(-.1), (3, 1, None, -.05), obs(.1)).events[0]["kind"], "review")

    def test_direction_lane_and_interval(self):
        r = self.cases["gap"]["events"]
        idx = next(i for i, t in enumerate(r) if t["kind"] == "review")
        for t in [3700, 4301, 4600]:
            self.assertEqual(demo.match_marks(r, [(t, 2, "+x")]), [])
        for t in [3701, 3950, 4000, 4300]:
            self.assertEqual(demo.match_marks(r, [(t, 2, "+x")]), [(idx, 0)])
        self.assertEqual(demo.match_marks(r, [(4000, 2, "-x"), (4000, 1, "+x")]), [])

    def test_one_to_one_matching(self):
        a = self.cases["gap"]["events"][1]
        b = self.cases["complete"]["events"][1]
        self.assertEqual(demo.match_marks([a, b], [(4000, 2, "+x")]), [(1, 0)])
        self.assertEqual(len(demo.match_marks([a], [(3950, 2, "+x"), (4000, 2, "+x")])), 1)
        self.assertEqual(len(demo.match_marks([a, a], [(3950, 2, "+x")])), 1)
        self.assertEqual(a["kind"], "review")

    def test_reject_bad_inputs(self):
        for row in [(1, 4, 2., 2.), (1, 1, float("nan"), 4.), (2, 1, 3., float("inf"))]:
            with self.assertRaises(ValueError):
                demo.Audit().step(0, [row])
        with self.assertRaises(ValueError):
            demo.Audit().step(2, [])
        with self.assertRaises(ValueError):
            demo.Audit().step(0, [(1, 1, 2., 2.)] * 2)
        with self.assertRaises(ValueError):
            demo.replay("missing")


if __name__ == "__main__":
    unittest.main()

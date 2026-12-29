"""Review five synthetic two-lane runs without adding predictions to traffic.

Use Python 3.12, numpy==1.26.4 and norfair==2.3.0. Run this file for a
summary, use --csv for the frame log, or --json for the browser replay.
All frames are 100 ms apart. Coordinates are in metres. This exercise
counts only motion from x < 0 to x >= 0 in one fixed lane.

MIT code. The synthetic examples are CC BY 4.0. See NOTICE.txt.
Discussion that prompted the tests:
https://github.com/tryolabs/norfair/discussions/342#discussioncomment-20866748
"""
import argparse
import csv
import json
import math
import sys

import numpy as np
from norfair import Detection, Tracker

RUNS = ("complete", "gap", "turn", "new_id", "lost")
DT_MS = 100
# A review window in this small example, not a speed or safety threshold.
MAX_SPAN = 6


def detections(f, case):
    yield Detection(points=np.array([[-4.0, 1.0]]), data=f)
    for t, lane in ((20, 1), (40, 2), (60, 1), (80, 1)):
        if abs(f - t) > 10:
            continue
        x = (f - t + 0.5) * 0.25
        if lane == 2:
            if case != "complete" and 38 <= f <= 42:
                continue
            if case == "lost" and f > 37:
                continue
            if case == "new_id" and f in (43, 44):
                continue  # Old track expires. A new ID appears past the gate.
            if case == "turn" and f > 37:
                # Relative to frame 37. Even the vertex stays at negative x.
                n = f - 37
                x = -0.625 + 0.25 * n - 0.02525 * n * n
        yield Detection(points=np.array([[x, float(lane)]]), data=f)


class Audit:
    """Feed one frame at a time. Only new detections can create events."""

    def __init__(self):
        self.previous = {}
        self.pending = {}
        self.events = []
        self.unresolved = []
        self.frame = -1

    def close_prediction(self, key, reason):
        if key in self.pending:
            self.unresolved.append(dict(track=key, prediction=self.pending.pop(key), reason=reason))

    def step(self, frame, samples):
        # samples contains one (track, lane, fresh x or None, estimate) per active track.
        if frame != self.frame + 1:
            raise ValueError("Supply consecutive frames, including frames with no tracks.")
        active = set()
        for key, lane, x, estimate in samples:
            if key is None or key in active or lane not in (1, 2):
                raise ValueError("Use one stable ID per active track and lane 1 or 2.")
            if not math.isfinite(estimate) or (x is not None and not math.isfinite(x)):
                raise ValueError("Coordinates must be finite.")
            active.add(key)
            old = self.previous.get(key)
            if x is None:
                if old and old[1] == lane and old[2] < 0 <= estimate:
                    self.pending.setdefault(key, frame)
                continue
            if old:
                f0, lane0, x0 = old
                span = frame - f0
                if lane0 != lane:
                    self.close_prediction(key, "lane changed")
                elif span > MAX_SPAN:
                    self.close_prediction(key, "observation interval too long")
                elif x0 < 0 <= x:
                    # A pending prediction is resolved in place, never added as another pass.
                    event = dict(kind="counted" if span == 1 else "review",
                                 track=key, lane=lane, direction="+x",
                                 start_ms=f0 * DT_MS, end_ms=frame * DT_MS,
                                 before_m=x0, after_m=x, missed=span - 1,
                                 model_ms=round((f0 + span * (-x0) / (x - x0)) * DT_MS, 4))
                    self.events.append(event)
                    self.pending.pop(key, None)
                else:
                    self.close_prediction(key, "no measured side change")
            self.previous[key] = (frame, lane, x)
        for key in self.previous.keys() - active:
            self.close_prediction(key, "track ended")
            del self.previous[key]
        self.frame = frame

    def finish(self):
        for key in list(self.pending):
            self.close_prediction(key, "recording ended")
        self.previous.clear()


def match_marks(events, marks):
    """Match independent (ms, lane, direction) reference marks once.

    Both sides are consumed at most once. Boundaries are open on the left,
    closed on the right. Prefer adjacent measurements, then the earliest end.
    This is a reconciliation aid. A match never changes an event's class.
    """
    used = set()
    pairs = []
    for kind in ("counted", "review"):
        for i, event in sorted(enumerate(events), key=lambda item: item[1]["end_ms"]):
            if event["kind"] != kind:
                continue
            for j, (ms, lane, direction) in sorted(enumerate(marks), key=lambda item: item[1][0]):
                if (j not in used and (lane, direction) == (event["lane"], event["direction"])
                        and event["start_ms"] < ms <= event["end_ms"]):
                    pairs.append((i, j))
                    used.add(j)
                    break
    return pairs


def replay(case):
    if case not in RUNS:
        raise ValueError("Unknown run")
    tracker = Tracker(distance_function="euclidean", distance_threshold=0.8,
                      initialization_delay=1, hit_counter_max=6)
    log = []
    audit = Audit()
    for f in range(101):
        obs = list(detections(f, case))
        pairs = []
        row = dict(case=case, frame=f, time_ms=f * DT_MS, track=None,
                   observation_m=None, prediction_m=None, pending=False)
        for obj in tracker.update(detections=obs):
            det = obj.last_detection
            # Predictions retain the previous detection's stamp.
            lane = int(det.points[0, 1])
            x = float(det.points[0, 0]) if det.data == f else None
            yhat = float(obj.estimate[0, 0])
            pairs.append((int(obj.id), lane, x, yhat))
            if lane == 2:
                row.update(track=int(obj.id), observation_m=None if x is None else round(x, 6),
                           prediction_m=round(yhat, 6) if x is None else None)
        audit.step(f, pairs)
        row["pending"] = row["track"] in audit.pending
        row["counted"] = sum(e["kind"] == "counted" for e in audit.events)
        row["review"] = len(audit.events) - row["counted"]
        log.append(row)
    audit.finish()
    return dict(case=case, log=log, events=audit.events, unresolved=audit.unresolved)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--csv", action="store_true")
    mode.add_argument("--json", action="store_true")
    args = parser.parse_args()
    tests = [replay(k) for k in RUNS]
    if args.json:
        print(json.dumps(tests, allow_nan=False, separators=(",", ":")))
    elif args.csv:
        writer = csv.DictWriter(sys.stdout, fieldnames=list(tests[0]["log"][0]), lineterminator="\n")
        writer.writeheader()
        for t in tests:
            writer.writerows(t["log"])
    else:
        print("Run        Counted   For review   Unresolved predictions")
        for t in tests:
            final = t["log"][-1]
            print(f'{t["case"]:10} {final["counted"]:7} {final["review"]:12} {len(t["unresolved"]):24}')
        candidate = [e for e in tests[1]["events"] if e["kind"] == "review"][0]
        print("Lane 2 review interval (ms)", candidate["start_ms"], candidate["end_ms"])
        print("Linear estimate (ms)", candidate["model_ms"])
        # Four invented marks, used only to demonstrate one-to-one reconciliation.
        marks = [(2000, 1, "+x"), (4000, 2, "+x"), (6000, 1, "+x"), (8000, 1, "+x")]
        pairs = match_marks(tests[1]["events"], marks)
        print("Reference matches by class", [tests[1]["events"][i]["kind"] for i, j in pairs])


if __name__ == "__main__":
    main()

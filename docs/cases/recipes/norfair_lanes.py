"""Create two lanes of synthetic centroids, track with Norfair, count passes.

Run with Norfair and NumPy. Stdout contains cumulative counters for a browser.
Code MIT. See NOTICE.txt for data credits. No frames or model weights needed.
"""
import csv
import sys

import numpy as np
from norfair import Detection, Tracker


def observations(frame, drop=False):
    # Four passers and one stationary object. Distances are metres.
    yield Detection(points=np.array([[-4.0, 1.0]]), data=frame)
    for step, lane in ((20, 1), (40, 2), (60, 1), (80, 1)):
        if drop and step == 40 and 38 <= frame <= 42:
            continue
        if -10 <= frame - step <= 10:
            x = (frame - step + 0.5) * 0.25
            yield Detection(points=np.array([[x, float(lane)]]), data=frame)


def sample(drop=False):
    tracker = Tracker(distance_function="euclidean", distance_threshold=0.8,
                      initialization_delay=1, hit_counter_max=6)
    previous, counts, crossings = {}, [0, 0], []
    for frame in range(101):
        tracks = tracker.update(detections=list(observations(frame, drop)))
        for obj in tracks:
            detection = obj.last_detection
            if detection.data != frame:
                continue  # Still tracked, but no measurement on this frame.
            x, y = detection.points[0]
            lane = int(y)
            old = previous.get(obj.id)
            if old and old[0] == frame - 1 and old[1] < 0 <= x and old[2] == lane:
                counts[lane - 1] += 1
                crossings.append((frame / 10, lane))
            previous[obj.id] = (frame, x, lane)
        yield (frame / 10, *counts)
    print("Observed crossings (s, lane)", crossings, file=sys.stderr)


def main():
    if sys.argv[1:] not in ([], ["gap"]):
        raise SystemExit("Optional argument: gap")
    gap = bool(sys.argv[1:])
    rows = list(sample(gap))
    assert rows[70][1:] == (2, int(not gap))
    assert rows[-1][1:] == (3, int(not gap))
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["time_s", "lane_1", "lane_2"])
    out.writerows(rows)


if __name__ == "__main__":
    main()

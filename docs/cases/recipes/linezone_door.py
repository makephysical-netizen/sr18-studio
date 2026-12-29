"""Test a turning track with supervision.LineZone, then review the signed CSV.

Run with supervision and NumPy. Stdout is CSV. Code MIT. Synthetic track.
The scale is chosen for this test, not a real camera calibration. See NOTICE.txt.
"""
import csv
import sys

import numpy as np
import supervision as sv


def count(gate_m, split=False, reverse=False):
    y = 350 + round(100 * gate_m)
    # Positive position points down the page. Draw right to left to count IN.
    left, right = sv.Point(0, y), sv.Point(400, y)
    a, b = (left, right) if reverse else (right, left)
    line = sv.LineZone(start=a, end=b,
                       triggering_anchors=[sv.Position.BOTTOM_CENTER])
    seen = []
    rows = []
    for frame in range(101):
        # One turn at +1.5 m. The virtual floor scale is 100 pixels per metre.
        cm = 150 - abs(frame - 50) * 9
        foot = 350 + cm
        track = 2 if split and frame >= 34 else 1
        box = sv.Detections(xyxy=np.array([[190, foot - 40, 210, foot]], float),
                            class_id=np.array([0]), tracker_id=np.array([track]))
        entering, leaving = line.trigger(box)
        if entering[0] or leaving[0]:
            seen.append((frame / 10, "in" if entering[0] else "out"))
        rows.append((frame / 10, track, cm / 100))
    return seen, rows


def main():
    if sys.argv[1:] not in ([], ["split"], ["reverse"]):
        raise SystemExit("Optional argument: split or reverse")
    split = sys.argv[1:] == ["split"]
    reverse = sys.argv[1:] == ["reverse"]
    seen, rows = count(0, split, reverse)
    if not reverse:
        assert seen == ([(6.7, "out")] if split else [(3.4, "in"), (6.7, "out")])
    assert count(2)[0] == []
    flipped = count(0, reverse=True)[0]
    assert flipped == [(3.4, "out"), (6.7, "in")]
    print("Gate at 0 m", seen, file=sys.stderr)
    print("Reversed ends with stable ID", flipped, file=sys.stderr)
    print("Gate at 2 m", count(2, split)[0], file=sys.stderr)
    print("ID change at 3.4 s", count(0, True)[0], file=sys.stderr)
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["time_s", "track_id", "position_m"])
    # A reversed orientation also changes the sign of the CSV coordinate.
    out.writerows((t, k, -x if reverse else x) for t, k, x in rows)


if __name__ == "__main__":
    main()

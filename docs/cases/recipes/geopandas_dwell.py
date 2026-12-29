"""Test boundary policy and a missing interval in a synthetic local-metre zone.

Pass covered_by (default), within or gap. Save stdout as CSV. No site coordinates,
identifiers, broker, camera or external service are needed. Code MIT. See NOTICE.txt.
"""
import csv
import sys

import geopandas as gpd
from shapely.geometry import box


def sample():
    # One synthetic track. Each reading represents the state until the next one.
    ms = list(range(0, 10001, 100))
    x = [-1 if m < 2000 else 0 if m < 4000 else 1 if m < 6000
         else 2 if m < 8000 else 3 for m in ms]
    points = gpd.GeoSeries(gpd.points_from_xy(x, [1] * len(x)), index=ms)
    zone = box(0, 0, 2, 2)
    edge_in = points.covered_by(zone)
    interior = points.within(zone)
    gap = edge_in[(edge_in.index <= 4800) | (edge_in.index >= 5400)]
    return {"covered_by": edge_in, "within": interior, "gap": gap}


def starts(series, threshold_ms=3000, max_gap_ms=350):
    """One threshold crossing per visit. Never infer time across a long gap."""
    previous = start = None
    fired = False
    for t, inside in series.items():
        if previous is not None and t <= previous:
            raise ValueError("Timestamps must increase")
        if previous is not None and t - previous > max_gap_ms:
            start = None
        if inside and start is None:
            start, fired = t, False
        if start is not None and not fired and t - start >= threshold_ms:
            yield t
            fired = True
        if not inside:
            start = None
        previous = t


def main():
    samples = sample()
    mode = sys.argv[1] if len(sys.argv) > 1 else "covered_by"
    if mode not in samples or len(sys.argv) > 2:
        raise SystemExit("Choose covered_by, within or gap")
    for name, mask in samples.items():
        events = list(starts(mask))
        assert events == ([5000] if name == "covered_by" else [])
        print(f"{name} | dwell events at {events} ms", file=sys.stderr)
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["time_s", "inside"])
    out.writerows((m / 1000, int(v)) for m, v in samples[mode].items())


if __name__ == "__main__":
    main()

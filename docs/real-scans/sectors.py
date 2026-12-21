"""Count returns in fixed azimuth bins with and without a height filter."""
import csv
import math
import sys
from pathlib import Path
from pcd import read_pcd, LIMIT


def counts(points):
    full = [0] * 36
    band = [0] * 36
    for row in points:
        x, y, z = (row[k] for k in ('x', 'y', 'z'))
        if not all(map(math.isfinite, (x, y, z))):
            raise ValueError('Expected finite coordinates')
        if math.hypot(x, y) < .05:
            continue
        index = int((math.degrees(math.atan2(y, x)) % 360) / 10) % 36
        full[index] += 1
        band[index] += abs(z) <= .5
    if not sum(full):
        raise ValueError('No usable points')
    return full, band


def analyze(path):
    if path.stat().st_size > LIMIT:
        raise ValueError('Maximum PCD size is 32 MiB')
    full, band = counts(read_pcd(path.read_bytes()))
    for i, (a, b) in enumerate(zip(full, band)):
        yield [path.name, 10*i, 10*(i+1), a, b]


if __name__ == '__main__':
    paths = [Path(x) for x in sys.argv[1:]]
    if not paths:
        paths = sorted(Path(__file__).parent.glob('scan????.pcd'))
    if not paths or len({p.name for p in paths}) != len(paths):
        raise SystemExit('Provide PCD files with distinct names')
    rows = [row for p in paths for row in analyze(p)]
    out = csv.writer(sys.stdout, lineterminator='\n')
    out.writerow(['scan','start_deg','end_deg','all_returns','band_returns'])
    out.writerows(rows)

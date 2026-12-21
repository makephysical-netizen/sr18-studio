"""Six descriptive checks on a stationary PCD sequence. Standard library only."""
import argparse
import csv
import math
from pathlib import Path
import statistics
from pcd import read_pcd, LIMIT

FIELDS = ['frame','time_s','gate_returns','near_pct','grid_overlap_pct',
          'patch_x_m','interval_ms','zone_returns','zone_run_s']


def metrics(points):
    gate = near = total = zone = 0
    patch, grid = [], set()
    for row in points:
        x, y, z = (row[k] for k in ('x', 'y', 'z'))
        if not all(math.isfinite(v) for v in (x, y, z)):
            raise ValueError('Non-finite XYZ')
        r = math.hypot(x, y)
        if r < .05 or r > 100:
            continue
        total += 1
        gate += 1 < x < 2 and abs(y) < .4 and 0 < z < 1
        near += r < .5
        if 1 < r < 6 and -.5 < z < 1:
            grid.add((math.floor(x*5), math.floor(y*5)))
        if 1 < x < 5 and abs(y) < .4 and 0 < z < 1:
            patch.append(x)
        zone += 2 < x < 3 and abs(y) < .4 and 0 < z < 1
    if not total:
        raise ValueError('No usable returns')
    return gate, round(100*near/total, 3), grid, (round(statistics.median(patch), 5) if len(patch)>=10 else ''), zone


def run(folder):
    with (folder/'frames.csv').open(encoding='utf8', newline='') as f:
        records = list(csv.DictReader(f))
    if len(records) < 2:
        raise ValueError('Need at least two frames')
    previous = start = None
    seen = set()
    for i, row in enumerate(records):
        t = float(row['time_s'])
        if not math.isfinite(t) or (previous is not None and t <= previous):
            raise ValueError('Require increasing timestamps in seconds')
        name = row['file']
        if not name.endswith('.pcd') or '/' in name or chr(92) in name or ':' in name or name in seen:
            raise ValueError('Use distinct adjacent PCD files')
        seen.add(name)
        path = folder/name
        if path.is_symlink() or path.stat().st_size > LIMIT:
            raise ValueError('Use regular PCD files under 32 MiB')
        gate, near, grid, patch, zone = metrics(read_pcd(path.read_bytes()))
        if i == 0:
            ref = grid
        overlap = round(100*len(grid & ref)/len(grid | ref), 3) if ref and grid else ''
        dt = round(1000*(t-previous), 3) if previous is not None else ''
        if zone < 10:
            start = None
        elif start is None or (dt != '' and dt > 350):
            start = t
        yield [i, t, gate, near, overlap, patch, dt, zone, round(t-start, 4) if start is not None else '']
        previous = t


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    rows = list(run(args.folder))
    with args.output.open('x', newline='', encoding='utf8') as f:
        writer = csv.writer(f)
        writer.writerow(FIELDS)
        writer.writerows(rows)
    print(len(rows), 'frames checked')

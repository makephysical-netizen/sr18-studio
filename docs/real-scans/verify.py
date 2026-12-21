"""Reproduce the reference table and exercise sector boundaries."""
import csv
import hashlib
from pathlib import Path
from sectors import analyze, counts

root = Path(__file__).resolve().parent
for line in (root/'SHA256SUMS.txt').read_text().splitlines():
    digest, name = line.split('  ')
    if hashlib.sha256((root/name).read_bytes()).hexdigest() != digest:
        raise SystemExit('File mismatch: '+name)
rows = [list(map(str, r)) for p in sorted(root.glob('scan????.pcd')) for r in analyze(p)]
with (root/'expected.csv').open(newline='') as stream:
    expected = list(csv.reader(stream))[1:]
if len(rows) != 180 or rows != expected or sum(int(r[3]) for r in rows) != 102950:
    raise SystemExit('Reference counts differ')
full, band = counts([dict(x=x,y=y,z=z) for x,y,z in
                     [(1,0,.5),(0,1,-.5),(-1,0,.6),(0,-1,1),(.01,0,0)]])
if sum(full)!=4 or sum(band)!=2 or not (band[0] and band[9] and full[18] and full[27]):
    raise SystemExit('Boundary test failed')
print('PASS five scans, 102950 returns, 180 sectors, two height settings')

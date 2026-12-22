"""Check the bundled KUCL scan against known answers without dependencies."""
from pathlib import Path
import json
import hashlib
from scan_core import analyze
root = Path(__file__).resolve().parent
if (root/'SHA256SUMS.txt').exists():
    for line in (root/'SHA256SUMS.txt').read_text().splitlines():
        sha, name = line.split('  ')
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=sha:
            raise SystemExit('File changed: '+name)
sample = json.loads((root/'scan-sample.js').read_text().split('const scanSample=',1)[1].strip().rstrip(';')).encode()
if (root/'sample.pcd').exists() and sample!=(root/'sample.pcd').read_bytes():
    raise SystemExit('Example differs from embedded data')
r = analyze(sample,unit='m',centered=True,box=[1,3,-.4,.4,-.5,.5])
if [r['full'][22],r['filtered'][22],r['selected'],round(r['range_m']['median'],3)]!=[66,0,80,2.93]:
    raise SystemExit('Unexpected sector or range result')
print('PASS KUCL Scan 04: 66 to 0 returns, 80 points in region, median 2.930 m')

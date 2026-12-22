"""Run one scan, replay a browser report, or check a timestamp manifest."""
import argparse
from pathlib import Path
import csv
import json
import math
from scan_core import analyze, read, need, save_csv


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('input',type=Path)
    p.add_argument('--unit',choices=['m','cm','mm','unknown'],default='unknown')
    p.add_argument('--centered',action='store_true',help='Confirm sensor origin and Z-up axes')
    p.add_argument('--band',type=float,nargs=2,default=[-.5,.5])
    p.add_argument('--box',type=float,nargs=6,metavar=('X0','X1','Y0','Y1','Z0','Z1'))
    p.add_argument('--replay',type=Path,help='Apply JSON settings to the same file and verify its digest')
    p.add_argument('--sequence',action='store_true',help='Input is a file,time_s manifest of independent per-frame checks')
    p.add_argument('--csv',type=Path)
    a=p.parse_args()
    opts=dict(unit=a.unit,centered=a.centered,band=a.band,box=a.box)
    if a.replay:
        report=json.loads(read(a.replay))
        need(report['version']==1 and type(report['centered']) is bool,'Invalid report')
        opts={k:report[k] for k in opts}
    def single(path):
        return analyze(read(path),path.suffix.lower()=='.csv',**opts)
    if a.sequence:
        need(not (a.replay or a.csv),'Use JSON for manifests')
        previous=None
        seen=set()
        results=[]
        with a.input.open(encoding='utf8',newline='') as f:
            for row in csv.DictReader(f):
                name=row['file']
                t=float(row['time_s'])
                path=a.input.parent/name
                need(math.isfinite(t) and (previous is None or t>previous),'Timestamps must increase')
                need(name.endswith('.pcd') and name not in seen and not path.is_symlink() and
                     not any(c in name for c in ('/',chr(92),':')), 'Expected distinct adjacent PCD files')
                results.append(dict(time_s=t,report=single(path)))
                previous=t
                seen.add(name)
        need(len(results)>=2,'Expected two or more timestamped files')
        print(json.dumps(results,allow_nan=False))
    else:
        result=single(a.input)
        if a.replay:
            need(result['sha256']==report['sha256'],'Different input file or missing SHA-256')
            for key in ('full','filtered','rejected','axis_excluded','selected'):
                need(result[key]==report[key], 'Replay differs for '+key)
            if result['range_m'] is None:
                need(report['range_m'] is None, 'Unexpected range')
            else:
                for key,value in result['range_m'].items():
                    need(math.isclose(value,report['range_m'][key],rel_tol=1e-12,abs_tol=1e-10),'Range differs')
        if a.csv:
            with a.csv.open('x',encoding='utf8',newline='') as stream:
                save_csv(result,stream)
        print(json.dumps(result,indent=2,allow_nan=False))


if __name__=='__main__':
    try:
        main()
    except (ValueError, OSError, TypeError, KeyError, OverflowError, csv.Error) as error:
        raise SystemExit('Scan Check: '+str(error))

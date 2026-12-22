"""Local preview for level, overlapping LiDAR sequences."""
import argparse
import csv
from decimal import Decimal
import json
from pathlib import Path
import sys
import tempfile
import numpy as np
from odometry import Odometry, adjust, rotate


def example():
    scene = np.random.default_rng(25).uniform([-16,-16,-.5], [16,16,1], (2600,3))
    for i in range(121):
        a = np.pi*i/60
        center = [8*np.sin(a),8*(1-np.cos(a))]
        points = scene.copy()
        points[:,:2] = rotate(scene[:,:2]-center,-a)
        yield i*100000000, points


def scans(folder):
    sys.path.append(str(Path(__file__).resolve().parent.parent/'point-cloud-roundtrip'))
    from sr18_roundtrip.points import read_pcd
    previous = None
    seen = set()
    with (folder/'frames.csv').open(encoding='utf-8-sig',newline='') as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or len(reader.fieldnames)!=len(set(reader.fieldnames)):
            raise ValueError('Missing or ambiguous CSV header')
        for i,row in enumerate(reader):
            name = row['file']
            frame = row['frame_id'].strip()
            if not i:
                first = frame
            if not frame or frame!=first or i>=3000:
                raise ValueError('Expected one named frame and at most 3000 scans')
            p = folder/name
            if (not name.lower().endswith('.pcd') or p.name!=name or p.is_symlink()
                    or name in seen or p.stat().st_size>64*1024**2):
                raise ValueError('Use unique local PCD files up to 64 MiB')
            seen.add(name)
            stamp = Decimal(row['time_s'])
            if not stamp.is_finite() or not 0<=stamp<10**12 or stamp.as_tuple().exponent < -9:
                raise ValueError('Use seconds with nanosecond precision or coarser')
            ns = int(stamp*10**9)
            if previous is not None and not 0<ns-previous<=350000000:
                raise ValueError('Missing continuity. Split the recording at gaps over 350 ms.')
            previous = ns
            a = read_pcd(p).data
            if not 100<=len(a)<=500000:
                raise ValueError('Expected 100 to 500000 points per scan')
            q = np.column_stack([a[k] for k in 'xyz'])
            if not np.isfinite(q).all() or np.max(np.abs(q))>=10000:
                raise ValueError('Invalid XYZ')
            yield ns,q.astype('<f4')


def build(source, out, synthetic=False):
    if out.exists() or out.is_symlink():
        raise ValueError('Choose a new output directory')
    engine = Odometry()
    rows, times = [], []
    for ns,points in source:
        times.append(ns)
        r = engine.step(points,(ns-times[0])*1e-9)
        if 'xy_m' not in r:
            raise ValueError(f"Stopped at frame {len(times)}. "+r['status'])
        rows.append(r)
    if len(rows)<2:
        raise ValueError('Need at least two scans')
    poses = adjust(rows)
    closure = next((i+1 for i,r in enumerate(rows) if r['closure']),None)
    summary = dict(frames=len(rows),synthetic=synthetic,first_revisit_confirmed_frame=closure,
                   travel_m=float(np.linalg.norm(np.diff(poses[:,:2],axis=0),axis=1).sum()),
                   axes='First sensor frame, X forward, Y left. Relative only.')
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        d = Path(tmp)/'result'
        d.mkdir()
        with (d/'trajectory.csv').open('w',newline='') as f:
            w = csv.writer(f)
            w.writerow('time_ns raw_x_m raw_y_m raw_yaw_rad x_m y_m yaw_rad'.split())
            for ns,r,a in zip(times,rows,poses):
                w.writerow([ns,*r['xy_m'],r['yaw_rad'],*a])
        clouds = [rotate(np.array(r['returns_m'])-r['xy_m'],a[2]-r['yaw_rad'])+a[:2]
                  for r,a in zip(rows,poses)]
        pts = np.vstack(clouds)
        with (d/'returns.ply').open('w') as f:
            f.write(f'ply\nformat ascii 1.0\nelement vertex {len(pts)}\nproperty float x\nproperty float y\nproperty float z\nend_header\n')
            np.savetxt(f,pts,fmt='%.3f %.3f 0')
        lo = pts.min(axis=0)
        scale = 930/max(1,np.ptp(pts,axis=0).max())
        def xy(p):
            x,y = (p-lo)*scale
            return f'{35+x:.2f},{965-y:.2f}'
        with (d/'map.svg').open('w') as f:
            f.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1040"><rect width="100%" height="100%" fill="#092333"/>')
            f.write('<path stroke="#7891a0" stroke-width="1.8" d="'+''.join('M'+xy(p)+'h1' for p in pts)+'"/>')
            f.write('<polyline fill="none" stroke="#53f3cc" stroke-width="4" points="'+' '.join(xy(a[:2]) for a in poses)+'"/>')
            msg='Revisit confirmed' if closure else 'No verified revisit'
            label='Synthetic' if synthetic else 'Recorded'
            f.write(f'<text x="35" y="1010" font-family="sans-serif" fill="white" font-size="22">{label} | {len(rows)} scans | {summary["travel_m"]:.1f} m | {msg} | Relative XY only</text></svg>')
        (d/'summary.json').write_text(json.dumps(summary,indent=2))
        d.rename(out)
    return summary


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--demo',action='store_true')
    mode.add_argument('--level-xyz-meters',type=Path,help='Folder with frames.csv and binary PCDs')
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    try:
        print(json.dumps(build(example() if args.demo else scans(args.level_xyz_meters),args.out,args.demo),indent=2))
    except (KeyError,ValueError,ArithmeticError,OSError,AttributeError) as e:
        parser.error(str(e))

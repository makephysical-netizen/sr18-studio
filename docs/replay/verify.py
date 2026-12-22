"""Run a synthetic conversion and reject invalid clock and frame combinations."""
import csv
from pathlib import Path
import tempfile
from sr18_roundtrip import cdr
from sr18_roundtrip.bundle import writer
from sr18_roundtrip.fixture import generate, scans
from convert import convert


def main():
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        generate(d/'demo.mcap')
        if convert(d/'demo.mcap','/sr18/points',d/'pcd')!=7:
            raise RuntimeError('Expected 7 frames')
        with (d/'pcd/frames.csv').open() as f:
            rows=list(csv.DictReader(f))
        if [int(r['header_ns']) for r in rows]!=[t for t,_ in scans()]:
            raise RuntimeError('Timestamps differ')
        table=next(scans())[1]
        for i,(a,b,frame) in enumerate([(1,2,''),(1,2,'other'),(0,1,'lidar'),(1,1,'lidar'),(9,8,'lidar'),(1,350000002,'lidar')]):
            path=d/f'case{i}.mcap'
            out=d/f'out{i}'
            with path.open('wb') as stream:
                w=writer(stream)
                cid=w.register_channel('/points','cdr',w.register_schema(cdr.MSG,'ros2msg',cdr.SCHEMA))
                for n,key in [(a,'lidar'),(b,frame)]:
                    data=cdr.encode(table,n,key or 'abc')
                    if not key:
                        data=data[:12]+bytes([1])+bytes(7)+data[20:]
                    w.add_message(channel_id=cid,log_time=n,publish_time=n,data=data)
                w.finish()
            try:
                convert(path,'/points',out)
            except ValueError:
                if i==5 or out.exists():
                    raise
            else:
                if i!=5 or not (out/'frames.csv').read_text().strip().endswith(',1'):
                    raise RuntimeError('Unexpected clock handling')
    print('PASS seven frames, missing or changing frame, invalid timestamps and discontinuity')


if __name__=='__main__':
    main()

"""Convert a single ROS 2 PointCloud2 topic into a local PCD replay folder."""
import argparse
import csv
import json
import re
import tempfile
from pathlib import Path
import numpy as np
from sr18_roundtrip import cdr
from sr18_roundtrip.bundle import records
from sr18_roundtrip.points import write_pcd,read_pcd


def convert(source, topic, folder):
    if folder.exists():
        raise ValueError('Use a new output directory')
    rows = []
    prev = None
    frame = None
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        dest = Path(tmp)/'frames'
        dest.mkdir()
        for kind, item in records(source):
            if kind != 'frame':
                continue
            msg, channel = item
            if channel.topic != topic:
                continue
            layout = cdr.parse(msg.data)
            n = layout.stamp
            if not n or n < 0 or (prev is not None and n <= prev):
                raise ValueError('Missing, repeated or reversed header time')
            if prev is None:
                frame = layout.frame_id
                start = n
            if not re.fullmatch(r'[A-Za-z0-9_/.-]+',frame or '') or frame != layout.frame_id:
                raise ValueError('Missing or changing frame ID. Resolve TF before conversion.')
            if len(rows)>=3000 or n-start>86400000000000:
                raise ValueError('Split the recording before conversion')
            table,_ = layout.extract(msg.data)
            if (len(table.data)>500000 or len(table.fields)>48 or
                    any(k not in table.data.dtype.names or table.data[k].dtype.kind!='f'
                        or not np.isfinite(table.data[k]).all() for k in 'xyz')):
                raise ValueError('Need finite float XYZ and at most 500,000 points / 48 fields')
            name = f'{len(rows):06}.pcd'
            write_pcd(dest/name,table)
            check=read_pcd(dest/name)
            if check.signature()!=table.signature() or check.schema()!=table.schema():
                raise ValueError('Point fields changed during export')
            rows.append((name,f'{n//10**9}.{n%10**9:09}',frame,n,msg.log_time,
                         msg.publish_time,msg.sequence,int(prev is not None and n-prev>350000000)))
            prev = n
        if len(rows)<2:
            raise ValueError('Need two or more PointCloud2 messages on the chosen topic')
        with (dest/'frames.csv').open('w',newline='',encoding='utf8') as f:
            w=csv.writer(f)
            w.writerow(['file','time_s','frame_id','header_ns','log_ns','publish_ns','sequence','gap'])
            w.writerows(rows)
        (dest/'source.json').write_text(json.dumps(dict(topic=topic,frame_id=frame,
            clock='ROS header',transform='none',frames=len(rows)),indent=2))
        dest.rename(folder)
    return len(rows)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('--topic',required=True)
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    print('Verified frames:',convert(args.source,args.topic,args.out))

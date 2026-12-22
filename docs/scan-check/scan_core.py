"""Local scalar PCD and XYZ-table analysis. Python 3.9+, standard library only."""
import csv
import hashlib
import json
import math
import re
import statistics
import struct
from pathlib import Path

LIMIT = 64 * 1024 * 1024
MAX = 500000
FORMAT = dict(F4='f', F8='d', I1='b', I2='h', I4='i', I8='q', U1='B', U2='H', U4='I', U8='Q')
FLOAT = re.compile(r'[+-]?(?:(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?|inf(?:inity)?|nan)',re.I)
NAME = re.compile('[a-zA-Z_][a-zA-Z_0-9]*')
UNITS = {'m':1, 'cm':.01, 'mm':.001, 'unknown':1}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def number(t):
    need(len(t)==1 and re.fullmatch('[0-9]{1,8}', t[0]), 'Missing or invalid PCD dimension')
    return int(t[0])


def describe(data, table=False):
    need(0 < len(data) <= LIMIT, 'Empty or oversized input (64 MiB max)')
    pos = 0
    hdr = {}
    while 'DATA' not in hdr:
        stop = data.find(b'\n', pos, 8192)
        need(stop >= 0, 'Missing DATA or header over 8192 bytes')
        line = data[pos:stop].decode('ascii').strip()
        pos = stop + 1
        if table:
            names = [s.strip() for s in line.split(',')]
            hdr = dict(FIELDS=names, DATA=['csv'], TYPE=['F']*len(names), SIZE=['8']*len(names))
            break
        if not line or line.startswith('#'):
            continue
        k, *args = line.split()
        need(k not in hdr and args, 'Duplicate or empty PCD header field')
        hdr[k] = args
    if 'VERSION' in hdr:
        need(hdr['VERSION'] in (['0.7'],['.7']), 'Expected PCD v0.7')
    names = hdr.get('FIELDS', [])
    need(3 <= len(names) <= 48 and len(names)==len(set(names)) and
         all(NAME.fullmatch(k) for k in names) and set('xyz')<=set(names), 'Unique scalar x, y and z fields required')
    need(hdr.get('COUNT',['1']*len(names))==['1']*len(names) and
         len(hdr.get('TYPE',[]))==len(hdr.get('SIZE',[]))==len(names), 'Use scalar fields with matching sizes')
    types = [k+s for k,s in zip(hdr['TYPE'],hdr['SIZE'])]
    need(all(k in FORMAT for k in types) and all(types[names.index(k)] in ('F4','F8') for k in 'xyz'), 'Use float32 or float64 XYZ')
    n = None
    if not table:
        n = number(hdr.get('POINTS',[]))
        need(0<n<=MAX and n==number(hdr.get('WIDTH',[]))*number(hdr.get('HEIGHT',[])), 'Invalid point count or dimensions')
        need(hdr['DATA'] in (['binary'],['ascii']), 'Export uncompressed binary or ASCII PCD')
    return dict(fields=names, types=types, encoding=hdr['DATA'][0], points=n), pos


def rows(data, meta, pos):
    layout = struct.Struct('<'+''.join(FORMAT[k] for k in meta['types']))
    expected = meta['points']
    if meta['encoding']=='binary':
        need(len(data)-pos == expected * layout.size, 'Binary length mismatch')
        yield from layout.iter_unpack(memoryview(data)[pos:])
        return
    count = 0
    while pos<len(data):
        end=data.find(b'\n',pos)
        if end<0:
            end=len(data)
        need(end-pos<=8192, 'Row exceeds 8192 bytes')
        line=data[pos:end].decode('ascii').strip()
        pos=end+1
        if not line:
            continue
        tokens = [v.strip() for v in line.split(',')] if meta['encoding']=='csv' else line.split()
        count+=1
        need(count <= (expected or MAX) and len(tokens)==len(meta['fields']), 'Invalid row size or count')
        values=[]
        for token, code in zip(tokens,meta['types']):
            need(0<len(token)<=64,'Invalid number')
            if code.startswith('F'):
                need(FLOAT.fullmatch(token),'Invalid float')
                v=float(token)
                need(not math.isinf(v) or 'inf' in token.lower(),'Float overflow')
            else:
                need(re.fullmatch('[+-]?[0-9]+', token),'Invalid integer')
                v=int(token)
            values.append(v)
        try:
            yield layout.unpack(layout.pack(*values))
        except (struct.error,OverflowError) as e:
            raise ValueError('Value outside scalar range') from e
    need(count and (expected is None or count==expected),'Truncated or empty table')


def read(path):
    p=Path(path)
    need(p.stat().st_size<=LIMIT,'Input exceeds 64 MiB')
    return p.read_bytes()


def decode(data, table=False):
    meta,pos=describe(data,table)
    indices=[meta['fields'].index(k) for k in 'xyz']
    points=[tuple(r[i] for i in indices) for r in rows(data,meta,pos)]
    meta['points']=len(points)
    return meta,points


def analyze(data, table=False, unit='unknown', band=(-.5,.5), box=None, centered=False):
    need(unit in UNITS,'Specify m, cm, mm or unknown')
    for coords,n in ((band,2),(box,6)):
        if coords is None and n==6:
            continue
        need(isinstance(coords,(tuple,list)) and len(coords)==n and
             all(type(v) in (int,float) and math.isfinite(v) for v in coords) and
             all(a<=b for a,b in zip(coords[::2],coords[1::2])), 'Check bounds')
    meta,points=decode(data,table)
    full=[0]*36
    cut=[0]*36
    ranges=[]
    rejected=axis=0
    valid=0
    for src in points:
        x,y,z=(v*UNITS[unit] for v in src)
        if not all(math.isfinite(v) for v in src) or (x==y==z==0):
            rejected+=1
            continue
        need(max(abs(x),abs(y),abs(z))<=1e12,'Check coordinate scale')
        valid+=1
        inside=band[0]<=z<=band[1]
        if math.hypot(x,y)<(.05 if unit!='unknown' else 0) or x==y==0:
            axis+=1
        else:
            k=int(math.degrees(math.atan2(y,x))%360/10)%36
            full[k]+=1
            cut[k]+=int(inside)
        if inside and (box is None or all(a<=v<=b for v,a,b in zip((x,y,z),box[::2],box[1::2]))):
            ranges.append(math.hypot(x,y,z))
    need(valid,'No finite non-origin points')
    distances=None
    if ranges and unit!='unknown' and centered:
        distances=dict(nearest=min(ranges),median=statistics.median(ranges),farthest=max(ranges))
    return dict(version=1,sha256=hashlib.sha256(data).hexdigest(),input=meta,
                unit=unit,centered=bool(centered),band=list(band),box=None if box is None else list(box),
                rejected=rejected,axis_excluded=axis,full=full,filtered=cut,selected=len(ranges),range_m=distances)


def save_csv(result, stream):
    writer=csv.writer(stream)
    writer.writerow(['start_deg','end_deg','full','filtered','status'])
    for i,(a,b) in enumerate(zip(result['full'],result['filtered'])):
        writer.writerow([i*10,i*10+10,a,b,'observed' if b else 'filtered' if a else 'unknown'])

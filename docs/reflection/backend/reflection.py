"""Fixed, calibrated plane in metres, XYZI. Keep the source for audit."""
from collections import deque
import numpy as np

def cells(x, width):
    a,b,c = np.floor(x/width).astype(np.int64).T
    return (a*16384+b)*16384+c

def matches(q, reference, radius=.085, compete=False):
    # Exact sphere query. Bound work for degenerate scans.
    # Encode adjacent Y strips in disjoint X intervals.
    key = np.floor(reference[:,1]/.17)*2048+reference[:,0]
    order = key.argsort()
    key = key[order]
    target = (np.floor(q[:,1,None]/.17)+[-1,0,1])*2048+q[:,0,None]
    a = np.searchsorted(key,target.ravel()-.08500001)
    b = np.searchsorted(key,target.ravel()+.08500001,side='right')
    n = b-a
    if n.sum()>1800000:
        raise ValueError('Dense input')
    i = np.repeat(np.arange(len(n))//3,n)
    j = np.arange(len(i))+np.repeat(b-n.cumsum(),n)
    delta = q[i]-reference[order[j]]
    distance2 = np.einsum('ij,ij->i',delta,delta)
    ok = distance2<=radius**2
    if compete:
        # Preserve a weaker candidate when a much closer echo already
        # explains the same reference point. A different match can still win.
        best = np.full(len(reference),np.inf)
        np.minimum.at(best,j,distance2)
        ok &= (best[j]>.025**2) | (distance2<=.045**2)
    return np.bincount(i[ok],minlength=len(q))>0

class Filter:
    def __init__(self, normal, offset, mode='raw', tilt=.11):
        n = np.asarray(normal,float)
        length = np.linalg.norm(n)
        if (n.shape!=(3,) or not np.isfinite(length) or length<1e-6
            or not np.isfinite(offset) or offset<=0 or mode not in ('raw','indoor','smart')):
            raise ValueError('Invalid calibration or mode')
        self.n,self.h,self.mode,self.tilt = n/length,offset/length,mode,tilt
        self.reset()

    def reset(self):
        self.history = deque(maxlen=4)
        self.previous = None
        self.last = -np.inf

    def apply(self, data, stamp, offsets=None, enabled=True):
        p = np.frombuffer(data,'<f4').reshape(-1,4)
        keep = np.ones(len(p),bool)
        info = dict(mode=self.mode,active='raw',raw=len(p),removed=0,high=0)
        def original(reason):
            self.reset()
            return data,offsets,dict(info,reason=reason)
        if self.mode=='raw' or not enabled or not np.isfinite(stamp):
            return original('Raw' if self.mode=='raw' else 'Source or mount changed')
        if stamp<=self.last or stamp-self.last>.55:
            self.reset()
        self.last = stamp
        xyz = p[:,:3].astype(float)
        if not (100<=len(p)<=60000 and np.all(np.abs(xyz)<160)):
            return original('Invalid scan')
        d = np.einsum('ij,j->i',xyz,self.n)-self.h
        far = np.flatnonzero(d>.32)
        if (np.abs(d)<=.09).sum()<350 or len(far)<100:
            return original('Insufficient plane support')
        f = xyz[far]
        level = xyz[:,2]-self.tilt*xyz[:,0]
        anchor = (np.abs(level[far]-.15)<1.1)&((f[:,:2]**2).sum(1)<81)
        try:
            hit = matches(f-2*d[far,None]*self.n,xyz[d<-.32])
        except ValueError:
            return original('Dense scan')
        span = np.floor(2*(f[hit,0]*self.n[1]-f[hit,1]*self.n[0]))
        if (len(np.unique(span))<6 or hit.sum()<90 or anchor.sum()<100
            or hit[anchor].sum()<.53*anchor.sum()):
            return original('Scene mismatch')
        if self.mode=='indoor':
            keep = d<=.09
        else:
            hit = matches(f-2*d[far,None]*self.n,xyz[d<-.32],compete=True)
            _,idx,size = np.unique(cells(f,.30),return_inverse=True,return_counts=True)
            group = np.bincount(idx,weights=hit)
            candidate = hit & (group[idx]>=.65*size[idx])
            token = f[candidate]
            votes = np.zeros(len(token),np.int8)
            for past in self.history:
                votes += matches(token,past,.035)
            # Moving clusters cross fine cells. Require a dense, almost
            # entirely matched neighbourhood and support in the prior scan.
            dense = np.zeros(len(f),bool)
            for shift in (0.,.3):
                _,region,total = np.unique(cells(f+shift,.60),return_inverse=True,return_counts=True)
                votes3 = np.bincount(region,weights=hit)
                dense |= (total[region]>=9) & (votes3[region]>=.96*total[region]) & hit
            dynamic = np.zeros(len(f),bool)
            if self.previous is not None and dense.any():
                # Two staggered grids avoid most boundary flicker.
                for shift in (0.,.43):
                    dynamic[dense] |= np.isin(cells(f[dense]+shift,.86),cells(self.previous+shift,.86))
            self.previous = f[dense].copy()
            self.history.append(token.copy())
            if len(self.history)<3:
                return data,offsets,dict(info,reason='Learning')
            keep[far[candidate][votes>=2]] = False
            keep[far[dynamic]] = False
        info.update(active=self.mode,removed=int((~keep).sum()),high=int((~keep & (level>=1.25)).sum()))
        return p[keep].tobytes(), None if offsets is None else offsets[keep], info

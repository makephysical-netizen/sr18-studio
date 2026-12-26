"""Automatic mirror-plane suggestions for stationary, sensor-centred XYZ scans."""
import numpy as np
try:
    from .reflection import matches
except ImportError:
    from reflection import matches


def valid_xyz(points):
    p = np.asarray(points)
    if p.ndim != 2 or p.shape[1] < 3 or not 700 <= len(p) <= 60000:
        return None
    x = p[:, :3].astype(float)
    if not (np.abs(x) < 160).all():
        return None
    return x


def planes(x, seed):
    rng = np.random.default_rng(seed)
    candidates = []
    r2 = (x*x).sum(1)
    for radius in (2., 12.):
        q = x[r2 < radius**2]
        if len(q) < 350:
            continue
        sample = q[rng.choice(len(q), min(len(q), 1100), replace=False)]
        a,b,c = q[rng.integers(len(q), size=(3,1800))]
        n = np.cross(b-a,c-a)
        n /= np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1e-8)
        h = (a*n).sum(1)
        n *= np.sign(h)[:,None]
        h = np.abs(h)
        ok = (h>.035)&(h<8)&(np.abs(n[:,2])<.35)
        n,h = n[ok],h[ok]
        support = (abs(np.einsum('ij,kj->ik',n,sample)-h[:,None])<.065).sum(1)
        for i in np.argsort(-support)[:45]:
            if support[i]*len(q)<220*len(sample):
                break
            if any(abs(h[i]-v)<.18 and u@n[i]>.98 for u,v in candidates):
                continue
            m,t = n[i],h[i]
            for width in (.09,.075,.06):
                inliers = q[np.abs(np.einsum('ij,j->i',q,m)-t)<width]
                if len(inliers)<220:
                    break
                center = inliers.mean(0)
                m = np.linalg.svd(inliers-center,full_matrices=False)[2][-1]
                m *= np.sign(m@center)
                t = float(center@m)
            if t>.03 and abs(m[2])<.3:
                candidates.append((m,t))
    return candidates[:10]


def evidence(x,n,h,controls=False):
    d = np.einsum('ij,j->i',x,n)-h
    f,near = x[d>.32],x[d<-.32]
    support = int((np.abs(d)<=.09).sum())
    if support<350 or not 100<=len(f)<=14000 or len(near)<100:
        return None
    target = f-2*d[d>.32,None]*n
    hit = matches(target,near)
    mid = (np.abs(f[:,2]-.15)<1.1)&((f[:,:2]**2).sum(1)<81)
    along = f[hit,0]*n[1]-f[hit,1]*n[0]
    if mid.sum()<100 or hit.sum()<90 or len(np.unique(np.floor(2*along)))<6:
        return None
    middle = hit[mid].mean()
    if middle<.53 or hit.mean()<.22:
        return None
    score = float(.4*middle+.6*hit.mean())
    if controls:
        contrast = score-max(.4*z[mid].mean()+.6*z.mean()
                             for z in (matches(target+.36*n,near),matches(target-.36*n,near)))
        if contrast<.08:
            return None
        return dict(support=support, pairs=int(hit.sum()), far=len(f),
                    contrast=round(float(contrast),3),agreement=round(float(hit.mean()),3))
    return score


def discover(frames):
    """Use independent frames for fitting and validation. None means abstain."""
    if len(frames)<5:
        return None
    x = [valid_xyz(p) for p in frames[:5]]
    if any(a is None for a in x):
        return None
    try:
        options = []
        for n,h in planes(x[0],18)+planes(x[1],39):
            score = evidence(x[0],n,h)
            if score:
                options.append((score,n,h))
        for n,h in (planes(x[0],18)[:2] if not options else []):
            for dz in (-.10,-.06,-.03,.03,.06,.10):
                m = n.copy()
                m[2] += dz
                m /= np.linalg.norm(m)
                score = evidence(x[0],m,h)
                if score:
                    options.append((score,m,h))
        if not options:
            return None
        best,n,h = max(options,key=lambda v:v[0])
        if any(score>best-.07 and (m@n<.985 or abs(t-h)>.15) for score,m,t in options):
            return None
        for step in (.02,.008,.003):
            for axis in (0,1,2):
                for direction in (-1,1):
                    m = n.copy()
                    t = h
                    if axis==0:
                        m += direction*step*np.array([-n[1],n[0],0])
                    elif axis==1:
                        m[2] += direction*step
                    else:
                        t += direction*step
                    m /= np.linalg.norm(m)
                    score = evidence(x[0],m,t)
                    if score and score>best:
                        best,n,h = score,m,t
        proof = [evidence(a,n,h,True) for a in x[2:]]
        if not all(proof):
            return None
        return dict(normal=n.tolist(),offset=float(h),verified=len(proof),
                    **min(proof,key=lambda z:z['contrast']))
    except (ValueError,np.linalg.LinAlgError):
        return None


def recommend(frames):
    """Require agreement across two independent windows, with a third retry."""
    proposals = []
    for i in range(0,min(15,len(frames)-4),5):
        result = discover(frames[i:i+5])
        if result is None:
            continue
        for other in proposals:
            angle = np.rad2deg(np.arccos(np.clip(np.dot(result['normal'],other['normal']),-1,1)))
            delta = abs(result['offset']-other['offset'])
            if angle<1.7 and delta<.05:
                chosen = max((other,result),key=lambda z:z['contrast'])
                cross = [evidence(valid_xyz(x),np.array(chosen['normal']),chosen['offset'],True)
                         for x in frames[2:i+5:5] if valid_xyz(x) is not None]
                if all(cross):
                    return dict(chosen,windows=2,spread_deg=round(float(angle),2),
                                spread_mm=round(1000*delta,1))
        proposals.append(result)
    return None

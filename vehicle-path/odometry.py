"""Planar scan-to-local-map odometry. Relative XY only, never a clearance map."""
import math
import numpy as np


def rotate(p, a):
    c, s = math.cos(a), math.sin(a)
    return np.column_stack((p[:, 0]*c-p[:, 1]*s, p[:, 0]*s+p[:, 1]*c))


def sample(xyz):
    x, y, z = xyz.T
    r2 = x*x+y*y
    p = xyz[(r2 > 9) & (r2 < 1600) & (z > -1) & (z < 2.5), :2]
    bins = np.floor(p*6).astype(np.int32)
    ids = np.unique(bins[:, 0]*1024+bins[:, 1], return_index=True)[1]
    return p[ids[::max(1, math.ceil(len(ids)/4000))]].astype(float)


def align(p, ref, guess, initial, turning=False):
    # Direct address grid, 10 cm cells. Never wrap coordinates across rows.
    width = 1024
    offsets = np.arange(-3,4)
    near = (offsets[:,None]*width+offsets).ravel()
    def keys(a):
        b = np.floor(a*10).astype(np.int32)+width//2
        return b[:,0]*width+b[:,1]
    ref = ref[(np.abs(ref)<49).all(axis=1)]
    if len(ref)<200:
        return None
    idx = np.full(width*width,-1,np.int32)
    idx[keys(ref)] = np.arange(len(ref))
    shift, yaw = guess[:2].copy(), guess[2]
    if initial:
        # Acquire forward, lateral or reverse translation before refinement.
        seeds = np.mgrid[-25:26,-15:16].reshape(2,-1).T
        best=-1
        for angle in (np.deg2rad(np.arange(-5,6)) if turning else [0.]):
            small = keys(rotate(p[::6],angle))
            scores = np.zeros(len(seeds))
            for i in range(0,len(seeds),50):
                a = seeds[i:i+50]
                scores[i:i+len(a)] = (idx[small+(a[:,0]*width+a[:,1])[:,None]]>=0).sum(axis=1)
            if scores.max()>best:
                best=scores.max()
                shift=seeds[scores.argmax()]/10.
                yaw=angle
    q = p[::max(1,math.ceil(len(p)/1200))]
    for _ in range(10):
        moved = rotate(q,yaw)+shift
        if np.abs(moved).max()>50:
            return None
        nn = idx[keys(moved)[:,None]+near]
        dx = ref[nn,0]-moved[:,0,None]
        dy = ref[nn,1]-moved[:,1,None]
        d = dx*dx+dy*dy
        d[nn<0] = np.inf
        j = d.argmin(axis=1)
        i = np.arange(len(j))
        good = d[i,j] < .28**2
        ratio = float(good.mean())
        if ratio<.32 or good.sum()<120:
            return None
        a,b = moved[good],ref[nn[i,j][good]]
        ac,bc = a.mean(axis=0),b.mean(axis=0)
        h = (a-ac).T@(b-bc)
        angle = math.atan2(h[0,1]-h[1,0],h.trace())
        yaw += angle
        shift = rotate((shift-ac)[None],angle)[0]+bc
        if abs(angle)<.00003 and np.linalg.norm(ac-bc)<.001:
            break
    return np.r_[shift,yaw],ratio,float(np.sqrt(d[i,j][good].mean()))


class Odometry:
    def __init__(self):
        self.frames=[]
        self.pose=np.zeros(3)
        self.velocity=np.zeros(3)
        self.distance=0.
        self.failed=False
        self.anchor=None
        self.candidate=None
        self.checked=-1.
        self.closed=False

    def step(self,xyz,t):
        def stop(reason):
            self.failed=True
            return dict(status=reason,valid=False)
        if self.failed:
            return stop('Lost · restart with overlapping scans')
        p=sample(xyz)
        if len(p)<200 or np.linalg.eigvalsh(np.cov(p.T))[0]<2:
            return stop('Insufficient geometry')
        ratio=error=None
        if self.frames:
            dt=t-self.time
            if not 0<dt<=.350000001:
                return stop('Time discontinuity')
            ref=np.concatenate(self.frames)-self.pose[:2]
            fit=align(p,ref,self.velocity*dt+np.r_[0.,0.,self.pose[2]],len(self.frames)==1)
            if len(self.frames)==1 and (fit is None or fit[1]<.65 or fit[2]>.13):
                fit=align(p,ref,np.zeros(3),True,turning=True)
            if fit is None:
                return stop('Insufficient overlap')
            step,ratio,error=fit
            delta=step.copy()
            delta[2]-=self.pose[2]
            length=float(np.linalg.norm(delta[:2]))
            if length>min(3.,dt*30) or abs(delta[2])>dt or error>.13 or ratio<.65:
                return stop('Unreliable match')
            # Do not integrate sub-centimetre noise. Keep the reference
            # unchanged so slow motion can accumulate against the last keyframe.
            if length<.012 and abs(delta[2])<.001:
                delta[:]=0
                length=0.
            self.velocity=delta/dt
            self.pose+=delta
            self.distance+=length
        closure=None
        if self.anchor is None:
            self.anchor=p
        elif (not self.closed and self.distance>35 and
              self.distance-self.checked>.65 and
              np.linalg.norm(self.pose[:2])<min(28,10+.035*self.distance)):
            self.checked=self.distance
            hit=revisit(p,self.anchor,self.pose)
            if hit is not None:
                pose,overlap,rms=hit
                delta=pose-self.pose
                if np.linalg.norm(delta[:2])<min(24,1+.035*self.distance):
                    if self.candidate is not None:
                        last,dist=self.candidate
                        if (.65<self.distance-dist<5 and np.linalg.norm(last[:2]-delta[:2])<.45
                                and abs(last[2]-delta[2])<.018):
                            closure=dict(target=pose.tolist(),overlap=overlap,residual_m=rms)
                            self.closed=True
                    self.candidate=(delta,self.distance)
        self.time=t
        world=rotate(p,self.pose[2])+self.pose[:2]
        if not self.frames or np.any(self.velocity):
            self.frames=(self.frames+[world])[-4:]
        return dict(status='Tracking' if ratio else 'Origin',valid=ratio is not None,
                    closure=closure,xy_m=self.pose[:2].tolist(),yaw_rad=float(self.pose[2]),distance_m=self.distance,
                    match_fraction=ratio,residual_m=error,returns_m=world[::max(1,math.ceil(len(world)/180))].round(2).tolist())

def revisit(points, anchor, prediction):
    """Search for a unique planar alignment with the start, independent of GNSS."""
    # 128 m tile with a non-wrapping central search window.
    def grid(a):
        mask=np.zeros((512,512),dtype=np.float32)
        ix,iy=np.floor(a*4).astype(int).T
        mask[ix,iy]=1
        return np.fft.rfft2(mask)
    template=grid(anchor)
    peaks=[]
    for angle in prediction[2]+np.deg2rad(np.arange(-12,13)):
        corr=np.fft.irfft2(template*grid(rotate(points,angle)).conj(),s=(512,512))
        area=np.roll(corr,(52,52),(0,1))[:105,:105]
        for _ in range(2):
            x,y=np.unravel_index(area.argmax(),area.shape)
            peaks.append((area[x,y],(x-52)*.25,(y-52)*.25,angle))
            area[max(0,x-4):x+5,max(0,y-4):y+5]=0
    peaks.sort(reverse=True)
    score,x,y,a=peaks[0]
    alternative=max(v for v,u,w,b in peaks if math.hypot(x-u,y-w)>1 or abs(a-b)>.07)
    if score<max(100,1.35*alternative):
        return None
    pair=align(points,anchor,np.array([x,y,a]),False)
    if pair is None:
        return None
    pose,overlap,rms=pair
    reverse=align(anchor,rotate(points,pose[2])+pose[:2],np.zeros(3),False)
    if (overlap<.67 or rms>.13 or reverse is None or reverse[1]<.67
            or np.linalg.norm(reverse[0][:2])>.1 or abs(reverse[0][2])>.009
            or np.linalg.norm(pose[:2])>9):
        return None
    return pose,overlap,rms


def adjust(rows):
    """Distribute one verified SE(2) constraint by path length; keep original estimates."""
    k=next((i for i,r in enumerate(rows) if r.get('closure')),None)
    poses=np.array([[*r['xy_m'],r['yaw_rad']] for r in rows])
    if k is None:
        return poses.copy()
    target=np.asarray(rows[k]['closure']['target'])
    w=np.minimum(1.,np.array([r['distance_m'] for r in rows])/rows[k]['distance_m'])
    da=(target[2]-poses[k,2])*w
    dx,dy=np.diff(poses[:,:2],axis=0).T
    a=(da[1:]+da[:-1])*.5
    c,s=np.cos(a),np.sin(a)
    path=np.vstack((np.zeros(2),np.cumsum(np.c_[dx*c-dy*s,dx*s+dy*c],axis=0)))
    path+=w[:,None]*(target[:2]-path[k])
    return np.c_[path,poses[:,2]+da]

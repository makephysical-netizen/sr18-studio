import unittest
import numpy as np
from auto_plane import recommend
from reflection import Filter


def sample(angle=0,h=1,noise=.003,kind='mirror'):
    rng = np.random.default_rng(108)
    a=np.deg2rad(angle)
    rot=np.array([[np.cos(a),np.sin(a),0],[-np.sin(a),np.cos(a),0],[0,0,1]])
    wall=rng.uniform([-4,h-.03,-1],[4,h+.03,2],(620,3))
    src=rng.uniform([-3,-2,-.7],[3,-.6,3],(700,3))
    ghost=src.copy()
    ghost[:,1]=2*h-src[:,1]
    if kind=='independent':
        ghost[:,0]+=12
    real=rng.uniform([4,h+1,0],[5,h+2,2],(120,3))
    parts=[wall,src] if kind=='wall' else [wall,src,ghost,real]
    p=np.vstack(parts)@rot
    return [np.column_stack([p+rng.normal(0,noise,p.shape),np.arange(len(p))]).astype('<f4') for _ in range(15)]


class AutoTests(unittest.TestCase):
    def test_rotations(self):
        for angle,h in [(0,.16),(35,.8),(90,1.4),(160,2),(-120,1),(-60,3)]:
            with self.subTest(angle=angle):
                frames=sample(angle,h)
                r=recommend(frames)
                self.assertIsNotNone(r)
                n=np.array([-np.sin(np.deg2rad(angle)),np.cos(np.deg2rad(angle)),0])
                self.assertGreater(n@r['normal'],.999)
                self.assertLess(abs(r['offset']-h),.03)
                e=Filter(r['normal'],r['offset'],'smart',0)
                for i,p in enumerate(frames):
                    data,_,info=e.apply(p.tobytes(),i*.2)
                    if i>=2:
                        labels=np.frombuffer(data,'<f4').reshape(-1,4)[:,3]
                        self.assertEqual(sum(labels<1320),1320)
                        self.assertEqual(sum(labels>=2020),120)
                        self.assertGreater(info['removed'],670)
    def test_competing_returns(self):
        frames=sample()
        r=recommend(frames)
        e=Filter(r['normal'],r['offset'],'smart',0)
        for i,p in enumerate(frames):
            extra=p[1320:1420].copy()
            extra[:,0]+=.07
            extra[:,3]=5000
            out,_,info=e.apply(np.vstack([p,extra]).tobytes(),i*.2)
            if i>=2:
                self.assertGreaterEqual(sum(np.frombuffer(out,'<f4')[3::4]==5000),90)
                self.assertGreater(info['removed'],600)
    def test_reject(self):
        for k in ('wall','independent'):
            self.assertIsNone(recommend(sample(kind=k)))
        self.assertIsNone(recommend(sample()[:5]))
        self.assertIsNone(recommend(sample()[:5]+sample(70)[:5]+sample(-50)[:5]))
        self.assertIsNone(recommend([np.zeros((2500,3))]*15))
        self.assertIsNone(recommend([np.full((2500,3),np.nan)]*15))

if __name__=='__main__':unittest.main()

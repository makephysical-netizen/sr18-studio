import unittest
import numpy as np
from reflection import Filter

def scene():
    rng=np.random.default_rng(18)
    wall=rng.uniform([-4,.95,-1],[4,1.05,2],(500,3))
    inside=rng.uniform([-3,-2,-.7],[3,-1,3],(700,3))
    mirror=inside.copy()
    mirror[:,1]=2-inside[:,1]
    real=rng.uniform([4,3,0],[5,4,2],(120,3))
    return np.column_stack([np.vstack([wall,inside,mirror,real]),np.arange(2020)]).astype('<f4')

class TestFilter(unittest.TestCase):
    def test_targets(self):
        p=scene()
        for mode,n in [('raw',2020),('indoor',1200),('smart',1320)]:
            e=Filter([0,1,0],1,mode)
            for i in range(10):
                data,t,info=e.apply(p.tobytes(),i*.2,np.arange(len(p)))
                q=np.frombuffer(data,'<f4').reshape(-1,4)
                np.testing.assert_array_equal(q[:,3],t)
                self.assertEqual(len(q),2020 if mode=='smart' and i<2 else n)
                np.testing.assert_array_equal(q[:1200],p[:1200])
                if mode=='smart':
                    np.testing.assert_array_equal(q[-120:],p[-120:])
                    if i>=2:self.assertGreater(info['high'],200)
    def test_guards(self):
        e=Filter([0,1,0],1,'smart')
        p=scene()
        for t in (1,1.2,1.4,3,2,2):
            self.assertEqual(e.apply(p.tobytes(),t)[2]['removed'],700 if t==1.4 else 0)
        for q in [p[:600],p[500:],p+20,p*np.nan]:
            self.assertEqual(e.apply(q.tobytes(),4)[0],q.tobytes())
        self.assertEqual(e.apply(p.tobytes(),5,enabled=False)[0],p.tobytes())
    def test_no_evidence(self):
        p=scene()
        p[1200:1900,0]+=10
        self.assertEqual(Filter([0,1,0],1,'indoor').apply(p.tobytes(),3)[2]['active'],'raw')
    def test_invalid(self):
        with self.assertRaises(ValueError):Filter([0,0,0],1)
        with self.assertRaises(ValueError):Filter([0,1,0],1,'bad')

if __name__=='__main__':unittest.main()

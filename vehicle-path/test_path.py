import sys, unittest
from pathlib import Path
import numpy as np
from odometry import Odometry, revisit, rotate, adjust, sample


class LoopTests(unittest.TestCase):
    def setUp(self):
        self.scene=np.random.default_rng(25).uniform([-16,-16,-.5],[16,16,1],(2600,3))

    def test_loop(self):
        engine=Odometry()
        rows=[]
        for i in range(121):
            a=np.pi*i/60
            center=[8*np.sin(a),8*(1-np.cos(a))]
            q=self.scene.copy()
            q[:,:2]=rotate(q[:,:2]-center,-a)
            rows.append(engine.step(q,i*.1))
        self.assertEqual(1,sum(bool(r.get('closure')) for r in rows))
        self.assertLess(np.linalg.norm(adjust(rows)[-1,:2]),.15)

    def test_mismatch(self):
        another=np.random.default_rng(26).uniform([-16,-16,-.5],[16,16,1],(2600,3))
        self.assertIsNone(revisit(sample(self.scene),sample(another),np.zeros(3)))

    def test_repeated_columns(self):
        a=np.mgrid[-18:18,-18:18].reshape(2,-1).T
        self.assertIsNone(revisit(a,a,np.zeros(3)))

    def test_no_snap(self):
        rows=[dict(xy_m=[i,0],yaw_rad=0,distance_m=i) for i in range(8)]
        self.assertEqual(7,adjust(rows)[-1,0])
        rows[5]['closure']=dict(target=[3,1,0])
        np.testing.assert_allclose(adjust(rows)[[0,5,7]],[[0,0,0],[3,1,0],[5,1,0]])

class InputTests(unittest.TestCase):
    def test_timing_and_frame_guards(self):
        import tempfile
        from pathmap import scans
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in ('a.pcd','b.pcd'):
                header='VERSION 0.7\nFIELDS x y z\nSIZE 4 4 4\nTYPE F F F\nCOUNT 1 1 1\nWIDTH 101\nHEIGHT 1\nPOINTS 101\nDATA binary\n'
                (root/name).write_bytes(header.encode()+np.ones((101,3),'<f4').tobytes())
            for line in ['b.pcd,1.35,r','b.pcd,1.350000001,r','b.pcd,1,r','b.pcd,1.1,s','a.pcd,1.1,r','b.pcd,0.9,r']:
                (root/'frames.csv').write_text('file,time_s,frame_id\na.pcd,1,r\n'+line+'\n')
                if line=='b.pcd,1.35,r':
                    self.assertEqual(len(list(scans(root))),2)
                else:
                    with self.assertRaises(ValueError):
                        list(scans(root))

    def test_no_overwrite(self):
        from pathmap import build,example
        with self.assertRaises(ValueError):
            build(example(),Path.cwd())

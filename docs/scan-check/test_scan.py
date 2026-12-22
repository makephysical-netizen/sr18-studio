import unittest
import struct
from scan_core import analyze,decode,describe,rows


def sample(payload,kind='ascii',fields='x y z',size='8 8 8',types='F F F',count=1):
    return f'VERSION 0.7\nFIELDS {fields}\nSIZE {size}\nTYPE {types}\nWIDTH {count}\nHEIGHT 1\nPOINTS {count}\nDATA {kind}\n'.encode()+payload


class TestScan(unittest.TestCase):
    def test_permutation(self):
        data=sample(b'20 0 3 4\n',fields='ring z x y',size='2 4 4 4',types='U F F F')
        self.assertEqual(analyze(data,unit='m',centered=True)['range_m']['nearest'],5)
        self.assertEqual(decode(data)[0]['fields'][0],'ring')

    def test_64bit(self):
        data=sample(struct.pack('<dddQ',1,0,0,2**63+1),'binary','x y z stamp','8 8 8 8','F F F U')
        self.assertEqual(next(rows(data,*describe(data)))[-1],2**63+1)

    def test_limits(self):
        for bad in [b'',sample(b'1 2'),sample(b'1 2 3','binary'),sample(b'0 2 3','binary_compressed'),
                    sample(b'1 2 3',fields='x x z'),sample(b'1e999 2 3'),sample(b'1 2 3',count=500001),
                    sample(b'0 0 0'),sample(b'1 0 0\n3 0 0')]:
            with self.assertRaises(ValueError):
                analyze(bad)

    def test_unknown(self):
        self.assertIsNone(analyze(sample(b'1 0 0'),centered=True)['range_m'])
        self.assertIsNone(analyze(sample(b'1 0 0'),unit='m')['range_m'])
        self.assertIsNone(analyze(sample(b'1 0 0'),unit='m',centered=True,box=[2,3,-1,1,-1,1])['range_m'])

    def test_edges(self):
        r=analyze(sample(b'1 0 .5\n0 1 -.5\n-1 0 1\n0 -1 2\nnan 0 0\n0 0 0\n0 0 .2',count=7),unit='m',centered=True)
        self.assertEqual([r['full'][i] for i in (0,9,18,27)],[1]*4)
        self.assertEqual([r['selected'],r['rejected'],r['axis_excluded'],sum(r['filtered'])],[3,2,1,2])

    def test_scale(self):
        for unit,s in [('m',1),('cm',100),('mm',1000)]:
            r=analyze(f'z,x,y\n0,{s},0\n0,{s*3},0'.encode(),True,unit=unit,centered=True,box=[1,3,-1,1,0,0])
            self.assertEqual(r['range_m'],dict(nearest=1,median=2,farthest=3))

    def test_empty_band(self):
        r=analyze(sample(b'1 0 1'))
        self.assertEqual((r['full'][0],r['filtered'][0],r['selected']),(1,0,0))
        with self.assertRaises(ValueError):
            analyze(sample(b'1 0 0'),band=(1,-1))

if __name__=='__main__':
    unittest.main()

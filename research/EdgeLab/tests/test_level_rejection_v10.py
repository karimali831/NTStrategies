import sys
from pathlib import Path
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from level_rejection_v10 import scan,levels,confirm,scalp,markouts,entry_index,SECOND,MINUTE

class LevelTests(unittest.TestCase):
    def test_reclaim_and_mirror(self):
        base=945*MINUTE
        ts=base+np.arange(7,dtype=np.int64)*SECOND
        lev=np.full((1380,6),-1,dtype=np.int64)
        lev[:,1]=100
        p=np.array([102,101,99,96,98,101,103],dtype=np.int32)
        r=scan(ts,p,0,lev)
        self.assertEqual(r.shape,(1,6))
        self.assertEqual(r[0,:5].tolist(),[5,0,1,100,4])
        lev[:,1]=-1
        lev[:,0]=100
        r2=scan(ts,200-p,0,lev)
        self.assertEqual(r2[0,:5].tolist(),[5,0,-1,100,4])
        np.testing.assert_array_equal(scan(ts[:6],p[:6],0,np.column_stack([np.full(1380,-1),np.full(1380,100),np.full((1380,4),-1)])),r)

    def test_levels_are_prior_only(self):
        ts=np.arange(1380,dtype=np.int64)*MINUTE
        p=np.arange(1380,dtype=np.int32)+100
        a=levels(ts,p,0)
        self.assertEqual(a[945].tolist(),[1029,100,1044,1030,1044,1015])
        p[945:]+=10000
        np.testing.assert_array_equal(levels(ts,p,0)[945],a[945])

    def test_velocity_and_no_chase(self):
        ts=np.arange(8,dtype=np.int64)*SECOND
        p=np.array([90,90,94,97,101,104,105,106])
        path=np.r_[0,np.cumsum(np.abs(np.diff(p)))]
        self.assertEqual(confirm(ts,p,path,4,1,100),4)
        self.assertEqual(confirm(ts,p,path,4,1,92),-1)

    def test_fill_cost_delay_and_gap(self):
        ts=np.array([0,1,2,3,100],dtype=np.int64)*SECOND
        p=np.array([100,100,100,112,112],dtype=np.int32)
        a=scalp(ts,p,0,1,0,1)
        self.assertEqual(a[:3],(2,3,12000))
        self.assertEqual(scalp(ts,p,0,1,1000,2)[:3],(2,3,9500))
        p[3]=100
        self.assertEqual(scalp(ts,p,0,1,0,1)[0],6)
        self.assertEqual(entry_index(ts,0,0),(1,1))

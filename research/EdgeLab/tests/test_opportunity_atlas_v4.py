import sys
from pathlib import Path
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from opportunity_atlas_v4 import bracket,schedule,raw_path,Book,SECOND

class AdaptiveTests(unittest.TestCase):
    def test_mapping_and_cap(self):
        self.assertEqual(bracket(10),(8,8))
        self.assertEqual(bracket(42),(11,11))
        self.assertEqual(bracket(100),(25,16))

    def test_common_schedule(self):
        ts=np.arange(10,dtype=np.int64)*300*SECOND
        self.assertEqual(schedule(ts,np.full(10,6.)).tolist(),[0,4,8])
        self.assertEqual(schedule(ts,np.zeros(10)).tolist(),[])

    def test_path_target_and_mirror(self):
        ts=np.arange(1000,dtype=np.int64)*SECOND
        px=np.full(1000,100,dtype=np.int64)
        px[10]=94
        px[20]=117
        p=raw_path(ts,px,0,1,8)
        self.assertEqual(p,(2,SECOND,20*SECOND,17,17,-6,6))
        self.assertEqual(raw_path(ts,200-px,0,-1,8),p)

    def test_gap_stop_and_unknown(self):
        ts=np.arange(1000,dtype=np.int64)*SECOND
        px=np.full(1000,100,dtype=np.int64)
        px[10]=80
        self.assertEqual(raw_path(ts,px,0,1,8)[3],-20)
        keep=(ts<10*SECOND)|(ts>=100*SECOND)
        self.assertEqual(raw_path(ts[keep],px[keep],0,1,8)[0],4)

    def test_time_exit_wait(self):
        ts=np.arange(1000,dtype=np.int64)*SECOND
        px=np.full(1000,100,dtype=np.int64)
        self.assertEqual(raw_path(ts,px,0,1,8)[2],901*SECOND)
        keep=(ts<901*SECOND)|(ts>=907*SECOND)
        self.assertEqual(raw_path(ts[keep],px[keep],0,1,8)[0],6)

    def test_costs_and_continuous_peak(self):
        b=Book(5500)
        b.step(0,(2,1,2,32,32,0,0))
        self.assertEqual(b.balance,34500)
        self.assertEqual(b.dd,5500)
        b.step(3,(1,4,5,-16,20,-16,36))
        self.assertEqual(b.balance,9000)
        self.assertEqual(b.dd,45000)
        b.step(6,(1,7,8,-200,0,-200,200))
        self.assertIsNotNone(b.first_invalid)
        self.assertEqual(b.prefix_trades,2)

    def test_unknown_invalidates_not_zero_trade(self):
        b=Book(3000)
        b.step(0,(4,1,0,0,0,0,0))
        b.step(3,(2,4,5,32,32,0,0))
        self.assertEqual(b.prefix_trades,0)
        self.assertEqual(b.balance,37000)
        self.assertFalse(b.report()["full_path_certifiable_in_proxy"])

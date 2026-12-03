import sys
from pathlib import Path
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from opportunity_atlas_v21 import context_at,EXTRA_NAMES,SECOND,MINUTE
from opportunity_atlas_v2 import context_at as old_context

class AvailabilityTests(unittest.TestCase):
    def fixture(self):
        ts=np.arange(1380,dtype=np.int64)*MINUTE
        px=np.arange(len(ts),dtype=np.int32)+20000
        vol=np.ones(len(ts),dtype=np.int64)
        return ts,px,vol

    def test_complete_context_matches_v2(self):
        ts,px,vol=self.fixture()
        t=1000*MINUTE
        a=old_context(ts,px,vol,0,t,8.,[],"2024-05-20")
        b=context_at(ts,px,vol,0,t,8.,[],"2024-05-20")
        np.testing.assert_array_equal(a,b[:-1])
        self.assertEqual(b[-1],1)
        self.assertEqual(len(b),len(EXTRA_NAMES))

    def test_overnight_gap_masks_not_drops(self):
        ts,px,vol=self.fixture()
        keep=np.arange(len(ts))!=100
        t=1000*MINUTE
        self.assertIsNone(old_context(ts[keep],px[keep],vol[keep],0,t,8.,[],"2024-05-20"))
        b=context_at(ts[keep],px[keep],vol[keep],0,t,8.,[],"2024-05-20")
        self.assertEqual(b[-1],0)
        self.assertEqual(b[6],1)
        np.testing.assert_array_equal(b[:3],[0,0,0])
        px[1000:]+=9999
        vol[1000:]+=9999
        np.testing.assert_array_equal(context_at(ts[keep],px[keep],vol[keep],0,t,8.,[],"2024-05-20"),b)

    def test_old_cash_gap_masks_not_drops(self):
        ts,px,vol=self.fixture()
        keep=np.arange(len(ts))!=950
        t=1100*MINUTE
        b=context_at(ts[keep],px[keep],vol[keep],0,t,8.,[],"2024-05-20")
        self.assertEqual(b[-1],1)
        np.testing.assert_array_equal(b[3:7],[0,0,0,0])

    def test_at_cash_open_cash_not_yet_available(self):
        ts,px,vol=self.fixture()
        b=context_at(ts,px,vol,0,930*MINUTE,8.,[],"2024-05-20")
        self.assertEqual(b[-1],1)
        self.assertEqual(b[6],0)

import sys
from pathlib import Path
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from structure_v3 import structural_rows,EXTRA,previous_weekday
from structure_discovery_v3 import action_map,mapped_choose,FEATURES
from outcome_batch import session_bounds,MINUTE


class StructureTests(unittest.TestCase):
    def test_causality_and_prior_cash(self):
        day="2024-05-21"
        lo,hi=session_bounds(day)
        ts=np.arange(lo,hi,MINUTE,dtype=np.int64)
        px=(21000+np.arange(len(ts))%41).astype(np.int32)
        vol=np.ones(len(ts),dtype=np.int64)
        decisions=np.array([lo+65*MINUTE,lo+960*MINUTE])
        prior=("2024-05-20",21100,20900,21000)
        a,cash=structural_rows(ts,px,vol,day,decisions,prior)
        changed=px.copy()
        changed[ts>=decisions[0]]+=100
        b,_=structural_rows(ts,changed,vol,day,decisions,prior)
        np.testing.assert_allclose(a[0],b[0],equal_nan=True)
        self.assertTrue(np.isnan(a[0,EXTRA.index("distance_overnight_high_scaled")]))
        self.assertTrue(np.isfinite(a[1,EXTRA.index("distance_overnight_high_scaled")]))
        self.assertTrue(np.isfinite(a[1,EXTRA.index("distance_opening_range_high_scaled")]))
        self.assertEqual(cash[0],day)
        no,_=structural_rows(ts,px,vol,day,decisions,("2024-05-17",21100,20900,21000))
        self.assertTrue(np.isnan(no[:,EXTRA.index("distance_prior_cash_high_scaled")]).all())
        self.assertEqual(previous_weekday("2024-05-20"),"2024-05-17")

    def test_gap_does_not_invent_session_level(self):
        day="2024-05-21"
        lo,hi=session_bounds(day)
        ts=np.arange(lo,hi,MINUTE,dtype=np.int64)
        keep=ts!=lo+MINUTE
        px=np.full(len(ts),21000,dtype=np.int32)
        vol=np.ones(len(ts),dtype=np.int64)
        x,_=structural_rows(ts[keep],px[keep],vol[keep],day,np.array([lo+100*MINUTE]))
        self.assertTrue(np.isnan(x[0,EXTRA.index("distance_session_high_scaled")]))
        self.assertTrue(np.isfinite(x[0,EXTRA.index("distance_1h_high_scaled")]))

    def test_adaptive_action_mapping(self):
        x=np.zeros((3,len(FEATURES)))
        x[:,FEATURES.index("mean_range_12_ticks")]=[4,11,40]
        m=action_map(x)
        self.assertEqual(m.tolist(),[[0,1,6,7],[2,3,8,9],[4,5,10,11]])
        self.assertEqual(mapped_choose(np.array([[100,0,0,0],[0,4000,0,0],[0,0,5000,0]]),2000,m).tolist(),[-1,3,10])

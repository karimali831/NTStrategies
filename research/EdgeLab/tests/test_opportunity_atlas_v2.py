import sys
from pathlib import Path
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from opportunity_atlas_v2 import (response_path,profile,context_at,session_summary,
    metrics,paired,EXTRA_NAMES,SECOND,MINUTE)


class ResponseTests(unittest.TestCase):
    def test_response_and_excursions(self):
        ts=np.arange(3700,dtype=np.int64)*SECOND
        px=np.full(len(ts),100,dtype=np.int64)
        px[10]=120
        px[20]=90
        px[61]=105
        s,v,a,e=response_path(ts,px,0)
        self.assertEqual(a,SECOND)
        self.assertEqual(e[0],61*SECOND)
        self.assertEqual(v[0].tolist(),[5,20,10])
        self.assertTrue((s==0).all())

    def test_preserve_early_markout_before_gap(self):
        ts=np.r_[np.arange(100),np.arange(200,3700)].astype(np.int64)*SECOND
        px=np.full(len(ts),100,dtype=np.int64)
        s,v,a,e=response_path(ts,px,0)
        self.assertEqual(s.tolist(),[0,2,2,2,2])
        self.assertTrue((e[1:]==0).all())

    def test_no_entry_and_strict_delay(self):
        ts=np.array([0,250_000_000,6*SECOND,7*SECOND],dtype=np.int64)
        s,v,a,e=response_path(ts,np.array([100,100,110,120]),0)
        self.assertTrue((s==1).all())
        self.assertEqual(a,0)

    def test_profile(self):
        lo,poc,vwap,vl,vh,hist=profile(np.array([100,101,102]),np.array([2,6,2]))
        self.assertEqual((lo,poc,vl,vh),(100,101,100,101))
        self.assertEqual(vwap,101)

    def test_context_excludes_current_and_future_prints(self):
        ts=np.arange(1380,dtype=np.int64)*MINUTE
        px=np.arange(len(ts),dtype=np.int32)+20000
        vol=np.ones(len(ts),dtype=np.int64)
        t=950*MINUTE
        a=context_at(ts,px,vol,0,t,8.,[],"2024-05-20")
        self.assertEqual(a.shape,(len(EXTRA_NAMES),))
        self.assertEqual(a[14],0)
        px[950:]+=10000
        vol[950:]+=10000
        np.testing.assert_array_equal(context_at(ts,px,vol,0,t,8.,[],"2024-05-20"),a)

    def test_cash_summary_excludes_post_cash(self):
        ts=np.arange(1380,dtype=np.int64)*MINUTE
        px=np.arange(len(ts),dtype=np.int32)+20000
        vol=np.ones(len(ts),dtype=np.int64)
        a=session_summary(ts,px,vol,0,"2024-05-20")
        px[1320:]+=10000
        self.assertEqual(session_summary(ts,px,vol,0,"2024-05-20"),a)

    def test_selected_cost_and_unknown(self):
        d={"ts":np.arange(4),"session":np.array(["a","a","b","b"]),
            "scale":np.ones(4),"status":np.zeros((4,5),dtype=np.int8),
            "path_ticks":np.zeros((4,5,3),dtype=np.int64)}
        d["status"][1,2]=1
        d["status"][2,2]=2
        d["path_ticks"][0,2,0]=8
        r,a=metrics(d,np.array([6.,6.,6.,0.]))
        self.assertEqual(r["selected"],3)
        self.assertEqual(r["selected_unknown"],1)
        self.assertEqual(r["selected_no_entry"],1)
        self.assertEqual(r["selected_mean_stress_cents"],2250.)
        q=paired(d,np.zeros(4),np.zeros(4))
        self.assertEqual(q["mean_scaled_mae_improvement"],0.)

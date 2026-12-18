import sys
from pathlib import Path
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tick_intelligence_v8 import tick_features,paired_diagnostics,TickAccount,TICK_FEATURES,SECOND,MINUTE


class TickIntelligenceTests(unittest.TestCase):
    def test_excludes_decision_and_future(self):
        ts=np.arange(0,302,dtype=np.int64)*SECOND
        p=np.arange(len(ts),dtype=np.int32)+21000
        v=np.ones(len(ts),dtype=np.int64)
        a=tick_features(ts,p,v,5*MINUTE)
        p[300:]=100
        v[300:]=999
        np.testing.assert_allclose(a,tick_features(ts,p,v,5*MINUTE))
        self.assertEqual(a[0],1)
        self.assertEqual(a[1],1)
        self.assertEqual(a[4],1)
        self.assertAlmostEqual(a[-1],.1)
        self.assertEqual(len(a),len(TICK_FEATURES))

    def test_duplicate_time_and_neutral_price(self):
        ts=np.array([1,1,2],dtype=np.int64)*SECOND
        p=np.array([100,100,100])
        a=tick_features(ts,p,np.ones(3),3*SECOND)
        self.assertEqual(a[2],0)
        self.assertEqual(a[4],0)
        self.assertEqual(a[9],.5)

    def test_paired_comparison(self):
        d={"status":np.array([["TIME_MARKET"]*4,["TIME_MARKET","TIME_MARKET","TIME_MARKET","CENSORED_GAP"]]),
           "net_pnl_cents":np.array([[0,100,0,200],[0,100,0,0]]),
           "session":np.array(["a","b"])}
        r=paired_diagnostics(d,np.array([[100,0],[100,0]]),np.array([[0,200],[0,200]]))
        self.assertEqual(r["paired_known_count"],1)
        self.assertEqual(r["paired_delta_mean_cents"],100)

    def test_censor_uses_actual_horizon(self):
        b=TickAccount()
        b.step(0,1,2,{"status":np.array([["TIME_MARKET"]*3+["CENSORED_GAP"]])},0)
        self.assertEqual(b.busy_until,3660*SECOND)
        self.assertIsNotNone(b.first_invalid)

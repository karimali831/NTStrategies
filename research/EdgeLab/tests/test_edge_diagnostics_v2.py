import sys
from pathlib import Path
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from edge_diagnostics_v2 import summarize,vol_prior,paired,window_indices,FEATURES


class DiagnosticTests(unittest.TestCase):
    def test_censor_accounting(self):
        s=summarize(np.array([3000,3000,3000]),np.array(["TIME_MARKET","NO_ENTRY","CENSORED_GAP"]),
                    np.array([6000,0,0]),np.ones(3,dtype=bool))
        self.assertEqual(s["known_attempt_mean_cents"],3000)
        self.assertEqual(s["observed_closed_mean_cents"],6000)
        self.assertEqual(s["censored"],1)
        self.assertAlmostEqual(s["scenario_mean_cents"]["-40000"],-34000/3)
        self.assertIsNone(summarize(np.array([]),np.array([],dtype=str),np.array([]),np.array([],dtype=bool))["known_attempt_mean_cents"])

    def test_vol_prior_uses_only_training(self):
        x=np.zeros((9,len(FEATURES)))
        x[:,FEATURES.index("mean_range_12_ticks")]=np.arange(9)
        y=np.arange(108).reshape(9,12)
        z=x[:2].copy()
        a,e=vol_prior(x,y,z)
        b,f=vol_prior(x,y,np.vstack([z,x[-1:]*100]))
        np.testing.assert_allclose(a,b[:2])
        self.assertEqual(e,f)

    def test_pair_and_windows(self):
        x=np.zeros((3,len(FEATURES)))
        x[:,FEATURES.index("minute_et")]=[0,570,960]
        self.assertEqual(window_indices(x).tolist(),[0,2,3])
        status=np.full((3,24),"TIME_MARKET",dtype="U24")
        status[2,1]="CENSORED_GAP"
        pnl=np.zeros((3,24),dtype=int)
        pnl[:,1]=[100,200,0]
        data={"status":status,"net_pnl_cents":pnl,"session":np.array(["a","a","b"])}
        r=paired(data,np.zeros(3,dtype=int),np.ones(3,dtype=int),np.ones(3,dtype=bool))
        self.assertEqual(r["paired_known"],2)
        self.assertEqual(r["paired_excluded"],1)
        self.assertEqual(r["mean_delta_cents"],150)
        self.assertEqual(r["sessions"],1)

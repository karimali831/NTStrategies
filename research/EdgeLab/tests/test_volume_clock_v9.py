import sys
from pathlib import Path
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from volume_clock_v9 import volume_decision,calibration_samples,features_at,slot_starts,VolumeAccount,SECOND,MINUTE


class VolumeClockTests(unittest.TestCase):
    def test_first_crossing_and_cutoff(self):
        ts=np.array([0,1,2,3,1500],dtype=np.int64)*SECOND
        cum=np.array([0,2,5,8,10,110],dtype=np.int64)
        self.assertEqual(volume_decision(ts,cum,SECOND,6),3*SECOND)
        self.assertIsNone(volume_decision(ts,cum,0,11))
        self.assertEqual(volume_decision(ts,cum,0,5),SECOND)

    def test_calibration_only_first_fifteen_minutes(self):
        s=slot_starts(0)[0]
        ts=np.array([s,s+14*MINUTE,s+15*MINUTE],dtype=np.int64)
        self.assertEqual(calibration_samples(ts,np.array([10,20,100]),0)[0],30)

    def test_features_strictly_before_decision(self):
        ts=np.arange(0,3700,dtype=np.int64)*SECOND
        px=np.arange(len(ts),dtype=np.int32)+21000
        vol=np.ones(len(ts),dtype=np.int64)
        t=3600*SECOND
        a=features_at(ts,px,vol,t,0,t)
        self.assertIsNotNone(a)
        px[3600:]=1
        vol[3600:]=999
        np.testing.assert_allclose(a,features_at(ts,px,vol,t,0,t))
        keep=(ts<100*SECOND)|(ts>=200*SECOND)
        self.assertIsNone(features_at(ts[keep],px[keep],vol[keep],t,0,t))

    def test_censor_horizon(self):
        b=VolumeAccount()
        b.step(0,0,2,{"status":np.array([["TIME_MARKET","CENSORED_GAP"]])},0)
        self.assertEqual(b.busy_until,1860*SECOND)
        self.assertIsNotNone(b.first_invalid)

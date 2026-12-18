import sys
from pathlib import Path
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from momentum_transition_v11 import sampled,detect,response,frozen_levels,SECOND,MINUTE

class TransitionTests(unittest.TestCase):
    def test_sampling_excludes_same_timestamp(self):
        ts=np.array([0,SECOND,SECOND,4*SECOND],dtype=np.int64)
        g,p,v=sampled(ts,np.array([100,101,102,999]),0,6*SECOND)
        self.assertFalse(v[0])
        self.assertEqual(p[1],100)
        self.assertEqual(p[2],102)
        self.assertFalse(v[4])
        self.assertEqual(p[5],999)

    def test_impulse_and_transition_mirror(self):
        p=np.full(6100,100,dtype=np.int64)
        p[4600:4610]=np.arange(10)*2+100
        p[4610:4620]=120
        p[4620:4630]=np.arange(10)*-2+120
        p[4630:]=100
        valid=np.ones(len(p),dtype=bool)
        a=detect(p,valid,4500,4900)
        self.assertEqual(len(a),1)
        self.assertEqual(a[0,0],4608)
        self.assertGreater(a[0,4],a[0,0])
        self.assertEqual(a[0,6],2)
        b=detect(200-p,valid,4500,4900)
        self.assertEqual(a[0,4],b[0,4])
        self.assertEqual(b[0,1],-1)
        changed=p.copy()
        changed[a[0,4]+1:]=999
        np.testing.assert_array_equal(detect(changed,valid,4500,4900)[0],a[0])
        valid[4611]=False
        self.assertEqual(detect(p,valid,4500,4900)[0,6],1)

    def test_response_delay_and_cost_basis(self):
        ts=np.arange(0,1000,dtype=np.int64)*SECOND
        px=np.arange(len(ts),dtype=np.int64)+20000
        gaps=np.zeros(len(ts),dtype=np.int64)
        self.assertEqual(response(ts,px,gaps,0,1)["10"],["OBSERVED",12500])
        gaps[5:]=1
        self.assertEqual(response(ts,px,gaps,0,1)["10"],["CENSORED_GAP",None])

    def test_levels_exclude_impulse_and_future(self):
        ts=np.arange(1100,dtype=np.int64)*MINUTE
        px=np.arange(len(ts),dtype=np.int64)+100
        t=950*MINUTE
        a=frozen_levels(ts,px,0,t)
        self.assertEqual(a["pre_impulse_high"],1034)
        self.assertEqual(a["opening_high"],1044)
        px[945:]+=9999
        self.assertEqual(frozen_levels(ts,px,0,t),a)

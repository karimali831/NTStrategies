import sys
from pathlib import Path
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from price_zone_v12 import detect, sampled, zone_features, match, groups, response, SECOND, MINUTE
from chart_gallery import bars

class PriceZoneTests(unittest.TestCase):
    def test_sparse_watch_pauses_not_terminates(self):
        p=np.full(6100,100,dtype=np.int64)
        p[4600:4610]=np.arange(10)*2+100
        p[4610:4620]=120
        p[4620:4630]=np.arange(10)*-2+120
        p[4630:]=100
        age=np.ones(len(p),dtype=np.int64)*SECOND
        age[4611:4614]=3*SECOND
        r=detect(p,age,4500,4900)
        self.assertEqual(len(r),1)
        self.assertEqual(r[0,6],2)
        self.assertEqual(r[0,7],3)
        age[4612]=61*SECOND
        self.assertEqual(detect(p,age,4500,4900)[0,6],1)

    def test_asof(self):
        ts=np.array([0,SECOND,SECOND,4*SECOND],dtype=np.int64)
        g,p,age=sampled(ts,np.array([100,101,102,999]),0,6*SECOND)
        self.assertEqual(p[1],100)
        self.assertEqual(p[2],102)
        self.assertEqual(age[4],3*SECOND)

    def test_profile_and_reactions_frozen(self):
        ts=np.arange(200,dtype=np.int64)*MINUTE
        px=np.full(200,100,dtype=np.int32)
        px[60]=112
        px[80]=112
        vol=np.ones(200,dtype=np.int64)
        _,b=bars(ts,px,vol,0,200*MINUTE,MINUTE)
        z=zone_features(ts,px,vol,0,b,150*MINUTE,1,112)
        self.assertEqual(z["reaction_count"],2)
        self.assertEqual(z["poc_ticks"],100)
        px[135:]=999
        _,b2=bars(ts,px,vol,0,200*MINUTE,MINUTE)
        self.assertEqual(zone_features(ts,px,vol,0,b2,150*MINUTE,1,112),z)
        self.assertFalse(zone_features(ts,px,vol,0,b2,150*MINUTE,1,999)["inside_prior_range"])

    def test_match_outcome_blind_and_no_replacement(self):
        def row(t,d=1):
            return {"contract":"ES 12-23","transition_ns":t,"direction":d,"time_bucket":0,
                    "impulse_ticks":20,"threshold_ticks":16,"transition_seconds":30}
        a=[row(1),row(2)]
        b=[row(3),row(4,-1)]
        self.assertEqual(match(a,b),[(a[0],b[0])])
        a[0]["response"]={"irrelevant":100}
        b[0]["response"]={"irrelevant":-100}
        self.assertEqual(match(a,b),[(a[0],b[0])])

    def test_response_sparse_and_hard_gap(self):
        ts=np.arange(0,1000,dtype=np.int64)*SECOND
        px=np.arange(len(ts),dtype=np.int64)+20000
        gap=np.zeros(len(ts),dtype=np.int64)
        self.assertEqual(response(ts,px,gap,0,1)["60"],["OBSERVED",75000])
        gap[5:]=1
        self.assertEqual(response(ts,px,gap,0,1)["60"],["CENSORED_GAP",None])

import sys
from pathlib import Path
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from response_discovery_v6 import (session_features,responses,crossing,
    select_indices,evaluate,aggregate,FEATURES,RULES,MINUTE,SECOND)


class ResponseTests(unittest.TestCase):
    def test_features_causal_and_gap(self):
        ts=np.arange(0,100,dtype=np.int64)*MINUTE
        px=np.arange(len(ts),dtype=np.int32)+21000
        vol=np.ones(len(ts),dtype=np.int64)
        t,x=session_features(ts,px,vol,0,100*MINUTE)
        self.assertEqual(t[0],61*MINUTE)
        changed=px.copy()
        changed[ts>=t[0]]+=100
        _,y=session_features(ts,changed,vol,0,100*MINUTE)
        np.testing.assert_allclose(x[0],y[0])
        keep=ts!=30*MINUTE
        t2,_=session_features(ts[keep],px[keep],vol[keep],0,100*MINUTE)
        self.assertEqual(t2[0],92*MINUTE)

    def test_response_cost_independent_and_censor(self):
        ts=np.arange(0,1001,dtype=np.int64)*SECOND
        px=np.full(len(ts),21000,dtype=np.int32)
        px[0]=22000  # decision tick must not fill entry
        px[900]=21010
        state,move=responses(ts,px,np.array([0],dtype=np.int64),1001*SECOND)
        self.assertEqual(state[0].tolist(),[1,3,3])
        self.assertEqual(move[0,0],12500)
        keep=(ts<100*SECOND)|(ts>=170*SECOND)
        state,_=responses(ts[keep],px[keep],np.array([0],dtype=np.int64),1001*SECOND)
        self.assertEqual(state[0,0],2)

    def test_cross_and_fixed_nonoverlap(self):
        t=np.array([0,1,2,3,20,21,22],dtype=np.int64)*MINUTE
        x=np.zeros((len(t),len(FEATURES)))
        x[:,0]=[0,2,0,2,0,2,0]
        data={"contract":"test","ts":t,"x":x,"session":np.full(len(t),"a"),
              "week":np.full(len(t),"w"),"weeks":["w"],
              "state":np.ones((len(t),3),dtype=np.int8),
              "move":np.full((len(t),3),10000,dtype=np.int64)}
        cuts=np.tile([-1.,1.],(len(FEATURES),1))
        self.assertEqual(crossing(data,0,"high",1).tolist(),[False,True,False,True,False,True,False])
        self.assertEqual(select_indices(data,(0,"high",1,0),cuts).tolist(),[1,5])
        data["state"][1,0]=2
        r=evaluate(data,(0,"high",1,0),cuts)
        self.assertEqual(r["attempts"],2)
        self.assertEqual(r["censored"],1)
        self.assertEqual(r["known_stress_cents"],4500)
        self.assertEqual(r["stress_scenarios_cents"]["80000"],-75500)
        self.assertFalse(aggregate([r])["eligible_signal_screen"])
        self.assertEqual(len(RULES),72)

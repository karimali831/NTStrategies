import sys
from pathlib import Path
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from event_discovery_v4 import (event_directions,make_view,EventAccount,EXTRA,
                               RULES,FIELDS,BAR,SECOND,train_rank)


class EventTests(unittest.TestCase):
    def test_crossing_and_no_gap_cross(self):
        ts=np.array([0,1,2,4,5,6],dtype=np.int64)*BAR
        x=np.full((len(ts),len(EXTRA)),np.nan)
        x[:,EXTRA.index("distance_prior_cash_high_scaled")]=[-1,1,2,-1,1,-1]
        ev=event_directions(ts,x)
        self.assertEqual(ev[:,0].tolist(),[0,1,0,0,1,0])
        self.assertEqual(ev[:,1].tolist(),[0,0,0,0,0,-1])
        changed=x.copy()
        changed[3:]*=-1
        np.testing.assert_array_equal(event_directions(ts,changed)[:3],ev[:3])
        self.assertEqual(len(RULES),192)

    def test_view_direction_and_known_cutoff(self):
        shape=(3,3,2,2)
        d={"contract":"ES test","ts":np.arange(3,dtype=np.int64)*BAR,
           "events":np.zeros((3,8),dtype=np.int8),"window":np.array([1,2,1]),
           "eligible":np.ones((3,3),dtype=bool),
           "status":np.full(shape,"TIME_MARKET",dtype="U24"),
           **{k:np.zeros(shape,dtype=np.int64) for k in FIELDS}}
        d["events"][:,0]=[1,-1,1]
        d["eligible"][2,2]=False
        d["net_pnl_cents"][0,2,1,:]=[100,200]
        v=make_view(d,(0,-1,1,2))
        self.assertEqual(v["ts"].tolist(),[0])
        self.assertEqual(v["net_pnl_cents"].tolist(),[[100,200]])

    def test_censor_uses_real_horizon(self):
        b=EventAccount()
        b.horizon=5400
        d={"status":np.array([["CENSORED_GAP","CENSORED_GAP"]])}
        b.step(0,0,2,d,0)
        self.assertEqual(b.busy_until,5460*SECOND)
        self.assertIsNotNone(b.first_invalid)

    def test_empty_selection(self):
        d={"contract":"ES test","ts":np.empty(0,dtype=np.int64),
           "events":np.empty((0,8),dtype=np.int8),"window":np.empty(0,dtype=int),
           "eligible":np.empty((0,3),dtype=bool),
           "status":np.empty((0,3,2,2),dtype="U24"),
           **{k:np.empty((0,3,2,2),dtype=np.int64) for k in FIELDS}}
        chosen,counts=train_rank([d])
        self.assertEqual(chosen,{"signal":None,"risk":None})
        self.assertEqual(counts,{})

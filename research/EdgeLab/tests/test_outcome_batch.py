import sys
from pathlib import Path
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from execution import Request,simulate_trade,UnobservableOutcome,SECOND
from outcome_batch import label,build_session,STATUS,ACTIONS,MINUTE


class OutcomeTests(unittest.TestCase):
    def test_reference_parity(self):
        rng=np.random.default_rng(816)
        for i in range(30):
            ts=np.arange(0,1201,dtype=np.int64)*SECOND
            px=21000+np.cumsum(rng.integers(-2,3,size=len(ts)))
            for d,s,t,h,k in ACTIONS:
                if h>=1200:
                    continue
                q=Request(0,d,s,t,h,adverse_ticks_per_side=k)
                ref,_=simulate_trade(zip(ts,px),q,0,1201*SECOND)
                code,a,b,ep,xp,pnl,mfe,mae,dd=label(ts,px,0,1201*SECOND,d,s,t,h,k)
                self.assertEqual((STATUS[code],int(ts[a]),int(ts[b]),ep,xp,pnl,mfe,mae,dd),
                    (ref["exit_reason"],ref["entry_ns"],ref["exit_ns"],ref["entry_ticks"],ref["exit_ticks"],
                     ref["net_pnl_cents"],ref["mfe_net_cents"],ref["mae_net_cents"],ref["max_drawdown_cents"]))

    def test_gap_and_boundary(self):
        ts=np.array([1,70],dtype=np.int64)*SECOND
        px=np.array([21000,21000],dtype=np.int32)
        self.assertEqual(label(ts,px,0,100*SECOND,1,16,24,80,1)[0],6)
        self.assertEqual(label(ts,px,0,80*SECOND,1,16,24,80,1)[0],5)

    def test_future_price_cannot_modify_features(self):
        ts=np.arange(0,100*60,dtype=np.int64)*SECOND
        px=np.full(len(ts),21000,dtype=np.int32)
        v=np.ones(len(ts),dtype=np.int64)
        f,o,_=build_session("ES 06-24","2024-05-21",ts,px,v,0,100*MINUTE)
        self.assertEqual(f[0]["decision_ns"],65*MINUTE)
        changed=px.copy()
        changed[ts>=65*MINUTE]+=100
        f2,_,_=build_session("ES 06-24","2024-05-21",ts,changed,v,0,100*MINUTE)
        self.assertEqual(f[0],f2[0])
        self.assertEqual(len(o),len(f)*len(ACTIONS))
        self.assertTrue(any(r["status"]=="CENSORED_BOUNDARY" and r["net_pnl_cents"] is None for r in o))
        mask=(ts<70*MINUTE)|(ts>=71*MINUTE)
        f3,o3,invalid=build_session("ES 06-24","2024-05-21",ts[mask],px[mask],v[mask],0,100*MINUTE)
        self.assertEqual(f3[0],f[0])
        self.assertTrue(any(r["decision_ns"]==65*MINUTE and r["status"]=="CENSORED_BOUNDARY" for r in o3))
        self.assertEqual(invalid,1)

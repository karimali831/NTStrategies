import sys
from pathlib import Path
import unittest
from importlib.util import find_spec
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from opportunity_atlas import (sequence_grid,sequences_at,labels_at,known,choose,compact,
    rule_search,cnn_predict,AtlasAccount,run_fold,SECOND,MINUTE,ACTIONS,FIELDS)

class AtlasTests(unittest.TestCase):
    def test_half_open_and_inactivity(self):
        ts=np.array([0,SECOND,SECOND,4*SECOND],dtype=np.int64)
        px=np.array([100,102,101,999],dtype=np.int32)
        f,age=sequence_grid(ts,px,np.ones(4,dtype=np.int64),0,6*SECOND,1)
        self.assertEqual(f[1,0],1)
        self.assertEqual(f[1,1],1)
        self.assertEqual(f[2,0],0)
        self.assertEqual(f[2,3],0)
        self.assertEqual(age[3],3*SECOND)
        self.assertEqual(f[4,0],898)

    def test_future_cannot_change_sequence(self):
        ts=np.arange(0,3700,dtype=np.int64)*SECOND
        px=np.arange(len(ts),dtype=np.int32)+20000
        v=np.ones(len(ts),dtype=np.int64)
        def x(p):
            return sequences_at([sequence_grid(ts,p,v,0,3700*SECOND,s) for s in (1,10,60)],60)
        a=x(px)
        px[3600:]+=1000
        np.testing.assert_array_equal(x(px),a)
        self.assertEqual(a.shape,(60,15))

    def test_labels_and_action_order(self):
        ts=np.arange(1000,dtype=np.int64)*SECOND
        px=np.arange(len(ts),dtype=np.int32)+20000
        st,v=labels_at(ts,px,0,1000*SECOND)
        self.assertEqual(st[0],"TARGET_MARKET")
        self.assertEqual(st[2],"STOP_MARKET")
        self.assertEqual(v["net_pnl_cents"][0],20750)
        self.assertEqual(v["exit_ns"][0],20*SECOND)
        self.assertEqual(len(st),2*len(ACTIONS))

    def test_choose_and_censor(self):
        np.testing.assert_array_equal(choose(np.array([[2000,0,0,0],[1999,1,1,1]])),[0,-1])
        d={"status":np.array([["NO_ENTRY"]*8,["NO_ENTRY"]*7+["CENSORED_GAP"]])}
        np.testing.assert_array_equal(known(d),[True,False])

    def test_risk_account_path_and_overlap(self):
        d={"contract":"ES test","ts":np.array([0,SECOND,20*SECOND]),"session":np.array(["a","a","a"]),
           "status":np.full((3,8),"TARGET_MARKET")}
        for k in FIELDS:
            d[k]=np.zeros((3,8),dtype=np.int64)
        d["exit_ns"][0,:]=10*SECOND
        d["exit_ns"][2,:]=30*SECOND
        d["net_pnl_cents"][:,:]=10000
        d["mfe_net_cents"][:,:]=10000
        d["max_drawdown_cents"][2,:]=200000
        b=AtlasAccount()
        run_fold(b,d,np.zeros(3,dtype=int),1)
        self.assertEqual(b.counts["busy_skips"],1)
        self.assertEqual(b.prefix_trades,1)
        self.assertFalse(b.report()["full_path_certifiable_in_proxy"])

    def test_rule_budget(self):
        rng=np.random.default_rng(4)
        x=rng.normal(size=(400,5))
        y=np.ones((400,4))*5000
        a,info=rule_search(x,y,x,y,x,[str(i) for i in range(5)],816)
        self.assertEqual(a.shape,(400,4))
        self.assertLessEqual(info["distinct_rules"],64)
        self.assertEqual(info["candidate_evaluations"],64)

    @unittest.skipUnless(find_spec("torch"),"optional CPU torch not installed")
    def test_cnn_smoke(self):
        x=np.zeros((32,60,15),dtype=np.float32)
        m=np.arange(32,dtype=np.int32)
        y=np.zeros((32,4),dtype=np.float32)
        p,info=cnn_predict(x,m,y,x[:3],m[:3],816)
        self.assertEqual(p.shape,(3,4))
        self.assertTrue(np.isfinite(p).all())

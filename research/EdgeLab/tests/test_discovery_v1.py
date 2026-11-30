import sys
from pathlib import Path
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from discovery_v1 import Account,choose,SECOND


def data(p,mfe,mae,dd,status="TIME_MARKET",t=0):
    return {"status":np.array([[status]*24]),
            "net_pnl_cents":np.full((1,24),p),
            "mfe_net_cents":np.full((1,24),mfe),
            "mae_net_cents":np.full((1,24),mae),
            "max_drawdown_cents":np.full((1,24),dd),
            "exit_ns":np.full((1,24),t+SECOND)}


class DiscoveryTests(unittest.TestCase):
    def test_prior_peak_and_breach(self):
        a=Account()
        a.step(0,0,1,data(10000,100000,-1000,90000),0)
        a.step(2*SECOND,0,1,data(-110000,0,-110000,110000,t=2*SECOND),0)
        self.assertEqual(a.dd,200000)
        self.assertEqual(a.prefix_pnl,10000)
        self.assertEqual(a.first_invalid["reason"],"TRAILING_BREACH_WITHIN_TRADE")
        a.step(4*SECOND,0,1,data(20000,20000,0,0,t=4*SECOND),0)
        self.assertEqual(a.prefix_pnl,10000)

    def test_censor_not_zero_or_silent_skip(self):
        a=Account()
        a.step(0,0,1,data(0,0,0,0,"CENSORED_GAP"),0)
        a.step(SECOND,0,1,data(10000,10000,0,0),0)
        self.assertFalse(a.report()["full_path_certifiable_in_proxy"])
        self.assertEqual(a.counts["busy_skips"],1)
        self.assertEqual(a.prefix_trades,0)

    def test_choice_and_no_trade(self):
        pred=np.array([[100,200],[4000,3000],[3000,5000]])
        self.assertEqual(choose(pred,4000).tolist(),[-1,0,1])

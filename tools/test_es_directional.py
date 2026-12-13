import unittest
from types import SimpleNamespace
import numpy as np
import pandas as pd

from es_directional_data import clocks
from es_directional import touch, folds, decisions, smoothed
from es_directional_execution import barrier, hurdle, schedule
from es_directional_check import fit_net


class ClockTests(unittest.TestCase):
    def test_half_open_dst(self):
        for d,start in [("2025-03-17",240),("2025-04-07",180),("2025-10-30",240)]:
            windows = clocks(d)
            self.assertEqual(windows[0],(start,start+120))
            slots = [m for left,right in windows for m in range(left,right,15)]
            self.assertEqual((len(set(slots)),slots[20],slots[-1]),(46,570,945))

    def test_causal_snapshots(self):
        day = "2025-03-17"
        frame = pd.DataFrame(dict(Open=100.,High=101.,Low=99.,Close=100.,Volume=10.,
                                  EMA21_15m=100.,EMA9=100.,EMA21=100.,ATR14=2.,VWAP=100.,
                                  Efficiency30=.2,AsiaH=101.,AsiaL=99.,PMH=102.,PML=98.),
                             index=range(264))
        raw = np.ones((960,5))
        def build():
            return decisions({day:"ES"},{day:frame},{day:raw})
        before = build()
        frame.loc[186:,"Close"] = 200.
        after = build()
        pd.testing.assert_frame_equal(before.iloc[:21],after.iloc[:21])
        self.assertNotEqual(before.Close[21],after.Close[21])
        self.assertEqual((before.Horizon[19],before.Horizon[45]),(45,15))
        raw[240:570] = np.nan
        self.assertEqual(len(build()),26)


class PriceTests(unittest.TestCase):
    def test_ambiguity_and_gap(self):
        path = np.array([[100,110,90,99,1]],dtype=float)
        self.assertEqual(touch(path,8),("Both",1))
        self.assertEqual(barrier(path,-1,8)["Gross"],-400)
        self.assertEqual(barrier(path,-1,8,True)["Gross"],400)
        gap = np.array([[100,101,99,100,1],[91,115,90,102,1]],float)
        self.assertEqual(touch(gap,8),("Down",2))
        self.assertEqual(barrier(gap,1,8)["Gross"],-450)
        self.assertEqual(barrier(gap,-1,8)["Gross"],400)

    def test_touch_is_not_target_fill(self):
        path = np.array([[100,108,98,101,1]],float)
        self.assertEqual(touch(path,8),("Up",1))
        self.assertEqual(touch(path,10),("Timeout",1))
        self.assertEqual(barrier(path,1,8)["Gross"],50)
        self.assertEqual(barrier(path,1,8)["Reason"],"Time")
        self.assertEqual(hurdle(8),.5875)

    def test_daily_caps_and_no_overlap(self):
        rows = [SimpleNamespace(Date="d",Contract="ES",ID=m,Window="W",
                                Minute=m,Horizon=60,Width=8,Logit=.61)
                for m in range(180,700,15)]
        arr = np.tile([100.,101.,99.,100.,1.],(960,1))
        trades = schedule(rows,{"d":arr},"Logit")
        self.assertEqual([r["Start"] for r in trades],[180,240,300])
        arr[:,2] = 91.
        self.assertEqual(len(schedule(rows,{"d":arr},"Logit")),2)


class FitTests(unittest.TestCase):
    def test_held_period_and_embargo(self):
        from es_directional import CONTINUOUS
        x = pd.DataFrame({k:np.arange(8,dtype=float) for k in CONTINUOUS})
        x["Date"] = pd.date_range("2024-12-26",periods=8).strftime("%Y-%m-%d")
        x["Quarter"] = ["2024Q4"]*6+["2025Q1"]*2
        x["Window"] = "NYOpen"
        _,fit,test = next(folds(x))
        self.assertEqual((fit.sum(),test.sum()),(5,2))
        y = np.zeros((8,2))
        a = fit_net(x,y)
        y[5:] = 9999
        np.testing.assert_allclose(a,fit_net(x,y),equal_nan=True)

    def test_unseen_state_defaults(self):
        train = pd.DataFrame({"Window":["A"],"y":[1.]})
        test = pd.DataFrame({"Window":["A","B"]})
        np.testing.assert_allclose(smoothed(train,test,["Window"]),[11/21,.5])

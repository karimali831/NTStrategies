import unittest
from es_structure import (REFERENCES, assess, impulse, observe, sweeps, update_pivots)
from es_structure_trials import eligible, portfolio


def bar(o=100,h=101,l=99,c=100,v=100):
    return dict(Open=o,High=h,Low=l,Close=c,Volume=v,ATR14=2,EMA9=100,EMA21=100,
                EMA21_15m=100,RelativeVolume20=1,Range30=2,Efficiency30=0,
                VWAP=100,AsOfET="09:45",**{k:None for k in REFERENCES})


class StructureTests(unittest.TestCase):
    def test_lagged_pivot_and_ties(self):
        pivots = {1:[], -1:[]}
        bars = [bar(),bar(),bar(h=105),bar(),bar()]
        update_pivots(bars[:4],pivots)
        self.assertEqual(pivots[1],[])
        update_pivots(bars,pivots)
        self.assertEqual(pivots[1],[105])
        bars[-1]["High"] = 105
        update_pivots(bars,pivots)
        self.assertEqual(pivots[1],[105])

    def test_sweep_requires_inside(self):
        levels = dict(PMH=101,PML=99)
        self.assertEqual(sweeps(bar(h=102),levels),{-1:"PMH"})
        self.assertFalse(sweeps(bar(o=102,h=102),levels))
        self.assertEqual(len(sweeps(bar(h=102,l=98),levels)),2)

    def test_retrace_requires_follow_through(self):
        bars = [bar(),bar(100,102,100,102),bar(102,104,102,104),bar(104,106,104,106),
                bar(106,106,103,104,50),bar(104,107,104,107)]
        s,_,f = impulse(bars)
        self.assertEqual((s,f["Retrace"],f["VolumeRatio"]),(1,.5,.5))
        bars[-1]["Close"] = 106
        self.assertIsNone(impulse(bars))

    def test_reference_and_budget(self):
        for s in (1,-1):
            b = bar(h=102.75,l=97.25)
            def assess_at(distance,budget):
                return assess([b],("Test",s,[b],True,{}),"Trend",
                              {"front":100+distance*s,"behind":100-s},s,{1:[],-1:[]},budget)
            self.assertEqual(assess_at(6,8)["Risk"],3)
            self.assertFalse(assess_at(6,8)["RoomOK"])
            self.assertTrue(assess_at(6.25,6)["RoomOK"])
            self.assertFalse(assess_at(7,None)["BudgetOK"])

    def test_future_bar_cannot_change_signal(self):
        bars = [bar() for _ in range(264)]
        bars[188].update(PMH=101,High=102)
        history = [[10]*65 for _ in range(20)]
        before = observe("d","c",bars,[],history.copy())[0][0]
        bars[189]["High"] = 999
        after = observe("d","c",bars,[],history.copy())[0][0]
        self.assertEqual(before,after)
        self.assertEqual((before["Start"],before["Budget"]),(15,10))

    def test_gates_and_daily_limits(self):
        r = dict(Date="d",Contract="c",Family="Break",Regime="Trend",Risk=3,
                 Source="New",RiskOK=True,RoomOK=True,BudgetOK=True,Side=1,
                 Close=100,Quality=False,Room=8)
        self.assertTrue(eligible(r,"A"))
        self.assertFalse(eligible(r,"B"))
        rows = [dict(r,ID=i,Start=i) for i in [15,20,75,135,195]]
        tape = {"d":[(100,101,99,100,10)]*390}
        self.assertEqual([t["ID"] for t in portfolio(rows,tape,"A")],[15,75,135])
        tape["d"] = [(100,101,96,100,10)]*390
        self.assertEqual(len(portfolio(rows,tape,"A")),2)

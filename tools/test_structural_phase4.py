"""Synthetic tests for the offline Phase 4 research tool."""
import unittest
from datetime import date, timedelta

from structural_phase4 import (Rule, Slot, SKIP, block_test, ceiling, followup, funded,
                               ledger, menu, metrics, parameters, run, trade)

D = date(2025, 1, 1)


def slot(*bars, day=D):
    fill = bars[-1][-1] if bars else 0
    tape = list(bars)+[(fill,)*4]*(60-len(bars))
    return Slot(1, day, 'Test', 'Test', 600, 5000, 360, 160, tape)


def daily(pnl):
    return [(D+timedelta(days=i), value, min(0, value), True)
            for i, value in enumerate(pnl)]


class Orders(unittest.TestCase):
    def test_unique_keys(self):
        rules = menu()+followup()
        self.assertEqual((len(menu()), len(followup())), (471, 174))
        self.assertEqual(len({r.key for r in rules}), len(rules))

    def test_prior_high_only(self):
        w = slot((0, 101, -12, 90), (90, 91, 35, 50))
        t = trade(w, Rule('ES'))
        self.assertEqual((t.End,t.Exit,t.Net,t.Low), (602,5012.5,595,-150))
        other = trade(w, Rule('M5', exit='L2'))
        self.assertEqual((other.Exit,other.Net), (5016.75, 398.75))

    def test_peak_retraced_before_activation(self):
        w = slot((0, 100, -20, 12), (10, 120, -40, 20))
        t = trade(w, Rule('ES'))
        self.assertEqual((t.Gap, t.End, t.Exit, t.High), (True, 601, 5002.5, 1250))

    def test_stop_and_bar_ordering(self):
        w = slot((0, 100, -40, 10))
        r = Rule('ES', stop='P10')
        for early, high in ((False, 1250), (True, 0)):
            t = trade(w, r, low_first=early)
            self.assertEqual((t.High, t.Net, t.Reason), (high, -530, 'Initial'))

    def test_break_even_fees(self):
        w = slot((0, 40, -10, 20), (20, 21, -1, 0))
        self.assertEqual(trade(w, Rule('M5', exit='B40')).Net, -20)
        self.assertEqual(trade(w, Rule('M5', exit='C40')).Net, 5)
        self.assertEqual(trade(w, Rule('ES', exit='C40')).Net, 7.5)

    def test_early_next_open(self):
        w = slot()
        w.bars[10] = (-9, 40, -13, 14)
        t = trade(w, Rule('ES', exit='F10'))
        self.assertEqual((t.Reason,t.End,t.Exit,t.High), ('Early',610,4997.75,0))

    def test_daily_gap_and_reservation(self):
        w = slot((0, 5, -5, -5), (-50, 0, -65, -15))
        self.assertEqual(trade(w, Rule('ES',daily='A500')).Net, -655)
        w = slot((0, 5, -45, -44))
        ts = run([w, slot(), slot(day=D+timedelta(days=1))], Rule('ES', daily='A500'))
        self.assertEqual((ts[0].Net, ts[1], ts[2].Net), (-492.5, SKIP, -30))
        self.assertEqual(run([w, slot()], Rule('ES',daily='D500'))[0].Net, -580)
        self.assertEqual(run([w, slot()], Rule('ES',daily='D500'))[1], SKIP)

    def test_volatility_pre_signal(self):
        w = slot()
        self.assertEqual(parameters(w, Rule('V7'))[0], 7)
        self.assertEqual(parameters(w, Rule('O5'))[0], 5)
        self.assertEqual(parameters(w, Rule('R500',stop='T5')), (6,7.5,24,60))
        self.assertEqual(parameters(w._replace(tr=1440), Rule('V7'))[0], 2)
        self.assertEqual(trade(w, Rule('ES'), adverse=1).Net, -55)

    def test_equity_from_unrealized_high(self):
        slots = [slot((0,40,-4,20)), slot((0,0,-30,-10))]
        ts = run(slots, Rule('ES'))
        out = metrics(ts)
        self.assertEqual((out['Net'],out['OpenDD'],out['ClosedDD']), (65,655,155))
        self.assertEqual(ledger(slots, ts)[0][2], -155)

    def test_block_seed(self):
        rows = [slot(day=D+timedelta(days=i)) for i in range(20)]
        cal = [s.day for s in rows]
        res = block_test(rows,run(rows,Rule('ES')),cal,repeats=10,width=5,length=8)
        self.assertEqual(res['MedianNet'], -240)


class Funding(unittest.TestCase):
    def test_eod_floor_and_touch(self):
        rows = daily([1000,-4500])
        self.assertEqual(funded(rows,D,horizon=2)['Status'], 'breach')
        self.assertEqual(funded(daily([1000,-4499]),D,horizon=2)['Status'], 'open')

    def test_payout_debit_and_floor(self):
        days = daily([500]*5+[-1150])
        a = funded(days, D)
        self.assertEqual((a['Status'],a['Paid60'],a['FirstLag']), ('breach',1125,4))
        b = funded(days,D,mode='reserve')
        self.assertEqual(b['Requests'], 0)

    def test_cycle_reset_and_five(self):
        self.assertEqual(funded(daily([500]*9), D)['Requests'], 1)
        self.assertEqual(funded(daily([500]*25), D)['Status'], 'five')
        self.assertEqual(funded(daily([200]*8), D,plan=50)['Requests'], 1)
        self.assertEqual(funded(daily([200]*8), D,plan=150)['Requests'], 0)

    def test_month_windows_and_ceiling(self):
        days = daily([500]*150)
        pay = funded(days,D,mode='pace')
        self.assertEqual((pay['FirstLag'],pay['Paid60'],pay['Paid90'],pay['Each']),
                         (60,0,1000.8,True))
        self.assertEqual(ceiling(days,D), (150,True))
        self.assertEqual(ceiling(days[:60],D), (60,False))


if __name__ == '__main__':
    unittest.main()

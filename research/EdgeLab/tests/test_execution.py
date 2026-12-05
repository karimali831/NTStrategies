import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from execution import Request,simulate_trade,UnobservableOutcome,SECOND
from risk import TrailingEquity


def run(rows,direction=1,stop=8,target=8,horizon=10,ledger=None,**kw):
    q=Request(0,direction,stop,target,horizon,**kw)
    return simulate_trade([(s*SECOND,p) for s,p in rows],q,0,120*SECOND,ledger)


class ExecutionTests(unittest.TestCase):
    def test_long_target_and_costs(self):
        r,_=run([(0,99),(1,100),(2,109)])
        self.assertEqual((r["entry_ticks"],r["exit_ticks"],r["net_pnl_cents"]),(101,108,8250))
        self.assertEqual(r["exit_reason"],"TARGET_MARKET")

    def test_short_stop_gaps_through(self):
        r,_=run([(1,100),(2,110)],direction=-1)
        self.assertEqual((r["entry_ticks"],r["exit_ticks"],r["net_pnl_cents"]),(99,111,-15500))
        self.assertEqual(r["exit_reason"],"STOP_MARKET")

    def test_time_exit_flat_price_costs(self):
        r,_=run([(1,100),(10,100)])
        self.assertEqual(r["exit_reason"],"TIME_MARKET")
        self.assertEqual(r["net_pnl_cents"],-3000)

    def test_peak_and_breach_terminal(self):
        book=TrailingEquity()
        r,b=run([(1,100),(2,170),(3,9)],stop=100,target=200,ledger=book)
        self.assertEqual(r["exit_reason"],"ACCOUNT_BREACH")
        self.assertTrue(b.breached)
        self.assertEqual(b.max_drawdown_cents,161*1250)
        self.assertFalse(book.breached)

    def test_no_entry_and_censor(self):
        r,_=run([(6,100)])
        self.assertEqual(r["status"],"NO_ENTRY_WITHIN_WAIT")
        with self.assertRaises(UnobservableOutcome):
            run([(1,100),(70,100)],horizon=80)
        with self.assertRaises(UnobservableOutcome):
            run([(1,100)])
        with self.assertRaises(UnobservableOutcome):
            simulate_trade([],Request(0,1,8,8,10),0,10*SECOND)

    def test_same_timestamp_after_entry_is_ordered(self):
        r,_=run([(0,500),(1,100),(1,109)])
        self.assertEqual(r["entry_ns"],r["exit_ns"])
        self.assertEqual(r["exit_reason"],"TARGET_MARKET")

import csv
from datetime import datetime,timedelta
from pathlib import Path
import sys,tempfile,unittest,zipfile,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from render_overnight_edge_trades import match,aggregate15,bracket,run,excursion_summary

class ReviewTests(unittest.TestCase):
    def events(self):
        e={"RunId":"run","Instrument":"ES 06-25","StrategyVersion":"1.5.1-pmh-regime-baseline","Signal":"PMH-CONT-L","Direction":"Long","ReviewTradeId":"id",
           "EntryExecutionTimeET":"2025-05-20 10:00:01.000","EventTime":"2025-05-20 10:00:01.000","SignalBarEndET":"2025-05-20 10:00:00.000","Context5mBarEndET":"2025-05-20 10:00:00.000",
           "EntryPrice":"5000","EntryFilledQuantity":"1","PlannedStopTicks":"12","PlannedTargetTicks":"24","EventType":"TradeEntry","ProcessingState":"Realtime"}
        x={**e,"EventType":"TradeExit","EventTime":"2025-05-20 10:10:00.000","ExitPrice":"5006","TradeGross":"300","ExitName":"Profit target"}
        return e,x

    def test_pairing_and_brackets(self):
        e,x=self.events()
        self.assertEqual(len(match([e,x])[0]),1)
        self.assertEqual(bracket(e)[:2],(4997,5006))
        self.assertEqual(len(match([e,e,x])[0]),0)
        self.assertEqual(len(match([e])[1]),1)
        x["RunId"]="different"
        self.assertEqual(len(match([e,x])[0]),0)

    def test_complete_aggregation(self):
        t=datetime(2025,5,20,10)
        r={"Open":"100","High":"103","Low":"99","Close":"101"}
        b=[(t+timedelta(minutes=i),r) for i in (5,10,15,20,30)]
        self.assertEqual(len(aggregate15(b)),1)
        self.assertEqual(aggregate15(b)[0][0],t+timedelta(minutes=15))

    def test_excursion_summary_distinguishes_winners(self):
        base={"ExcursionQuality":"ObservedLastTicks","EntryFilledQuantity":"1","ObservedMfeTicks":"32","ObservedMaeTicks":"20",
              "BreakEvenPath":"8|2025-05-20 10:01:00.000|2025-05-20 10:02:00.000|0|Last"}
        stop={**base,"ExitName":"Stop loss","TradeGross":"-250"}
        win={**base,"ExitName":"Profit target","TradeGross":"500"}
        unavailable={**stop,"ExcursionQuality":"NoInteriorTicks"}
        s=excursion_summary([stop,win,unavailable])
        self.assertEqual(s["usable_observed_paths"],2)
        self.assertEqual(s["excluded_or_legacy"],1)
        self.assertEqual(s["thresholds"][0]["stop_losses_mfe_at_least_trigger"],1)
        self.assertEqual(s["thresholds"][0]["stop_losses_trigger_then_return"],1)
        self.assertEqual(s["thresholds"][0]["winners_trigger_then_return"],1)
        self.assertEqual(s["thresholds"][-1]["stop_losses_mfe_at_least_trigger"],0)

    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);inp=d/"input";inp.mkdir()
            def write(name,rs):
                cols=list(dict.fromkeys(k for r in rs for k in r))
                with (inp/name).open("w",newline="",encoding="utf-8") as f:
                    w=csv.DictWriter(f,fieldnames=cols);w.writeheader();w.writerows(rs)
            e,x=self.events()
            write("overnight_edge_research_run.csv",[e,x])
            start=datetime(2025,5,20,8)
            bars=[{"RunId":"run","Instrument":"ES 06-25","BarEndET":str(start+timedelta(minutes=i)),
                   "Open":"5000","High":"5007","Low":"4996","Close":"5001"} for i in range(1,180)]
            write("overnight_edge_bars_run.csv",bars)
            write("overnight_edge_context_run.csv",bars[4::5])
            a=run(inp,d/"out")[0]
            with zipfile.ZipFile(a) as z:
                r=json.loads(z.read("review_summary.json"))
                self.assertEqual(r["matched_completed_trades"],1)
                self.assertEqual(r["images"],2)
                self.assertEqual(r["matched_trade_gross_sum"],300)
                self.assertEqual(len([n for n in z.namelist() if n.endswith(".png")]),2)
                self.assertIn("raw/overnight_edge_research_run.csv",z.namelist())

if __name__=="__main__":
    unittest.main()

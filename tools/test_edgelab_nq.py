import tempfile
import unittest
from pathlib import Path

from edgelab_nq import OPEN, SECOND, Print, Risk, compare, flow, plan, run, settle


def tick(sec, bid, ask=None, sell=False):
    ask = ask if ask is not None else bid+1
    return Print(OPEN+sec*SECOND, bid if sell else ask, bid, ask, 1)


def sample(symbol, folder, mode="declared_market_replay", expiry="03-27", bad=False):
    path = Path(folder)/(symbol+".csv")
    with path.open("w") as f:
        f.write(f"EL1,{symbol} {expiry},{mode},ET\nseq,time_et,last,bid,ask,volume\n")
        for i in range(7202):
            hh, ss = divmod(570*60+i-1, 3600)
            mm, ss = divmod(ss, 60)
            bid = 0 if bad and i == 41 else 20000
            last = 20000 if ss == 30 else 20000.25
            f.write(f"{i+1},20261216 {hh:02}{mm:02}{ss:02}.0000000,{last},{bid},20000.25,1\n")
    return path


class Pilot(unittest.TestCase):
    def setUp(self):
        self.risk = Risk()
        self.context = [tick(-50, 39980), tick(-1, 40000)]
        self.row = plan(flow(self.context), self.context, OPEN, 50000, 48000, self.risk)

    def test_no_lookahead_and_costs(self):
        tape = [tick(1, 39998), tick(2, 40000), tick(60, 40001)]
        r = settle(self.row, tape, OPEN, self.risk)
        self.assertEqual(r["entry"], 10000.50)
        self.assertEqual(r["signed_mid_ticks_60s"], 1)
        self.assertEqual(r["net"], -15)
        self.assertEqual(r["exit_value"], 0)

    def test_gap_and_first_touch(self):
        tape = [tick(2, 40000), tick(3, 39900), tick(4, 40100), tick(60, 40005)]
        r = settle(self.row, tape, OPEN, self.risk)
        self.assertEqual(r["exit_reason"], "stop")
        self.assertTrue(r["exceeded_budget"])
        self.assertEqual(r["exit"], 39899/4)
        self.assertLess(r["exit_value"], 0)

    def test_short_profit(self):
        context = [tick(-50, 40020, sell=True), tick(-1, 40000, sell=True)]
        row = plan(flow(context), context, OPEN, 50000, 48000, self.risk)
        tape = [tick(2, 40000), tick(5, 39900), tick(60, 40001)]
        r = settle(row, tape, OPEN, self.risk)
        self.assertEqual(r["exit_reason"], "target")
        self.assertEqual(r["exit"], r["target"]+.25)
        self.assertGreater(r["net"], 0)

    def test_risk_caps_and_expiry(self):
        r = plan(flow(self.context), self.context, OPEN, 48010, 48000, self.risk)
        self.assertEqual(r["status"], "planned")
        self.assertEqual(r["advisory"], "skip")
        self.assertEqual(self.row["advisory"], "MNQ")
        self.assertEqual(self.row["qty"], 1)
        for tape in ([tick(1, 39800), tick(2, 40000), tick(60, 40000)],
                     [tick(5, 40000), tick(60, 40000)]):
            self.assertEqual(settle(self.row, tape, OPEN, self.risk)["status"], "skip")
        with self.assertRaises(ValueError):
            Risk(floor=50000).validate()

    def test_full_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            nq, mnq = sample("NQ", tmp), sample("MNQ", tmp)
            r = run(nq, mnq)
            self.assertEqual(len(r["nq_minutes"]), 120)
            self.assertEqual(r["summary"]["closed"], 24)
            self.assertEqual(r["summary"]["net"], -480)
            self.assertEqual(r["journal"][1]["balance"], 49980)
            self.assertEqual(r["mnq_check"]["summary"]["net"], -84)
            self.assertEqual(r["journal"], run(nq)["journal"])
            self.assertEqual(r["reference"], "1 NQ")
            self.assertEqual(r["journal"][0]["advisory"], "NQ")
            for kwargs in (dict(expiry="06-27"), dict(mode="unknown"), dict(bad=True)):
                bad = run(nq, sample("MNQ", tmp, **kwargs))
                self.assertTrue(bad["mnq_check"]["blocked"])
                self.assertNotIn("journal", bad["mnq_check"])
                self.assertEqual(bad["journal"], r["journal"])

    def test_repeat_and_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            nq, mnq = sample("NQ", tmp), sample("MNQ", tmp)
            a = run(nq, mnq)
            self.assertEqual(a, run(nq, mnq))
            nq.write_text(nq.read_text().replace("093100.0000000,20000.25", "093100.0000000,20000"))
            b = run(nq, mnq)
            self.assertEqual(a["journal"][0], b["journal"][0])
            self.assertNotEqual(a["nq_minutes"][1], b["nq_minutes"][1])
            self.assertEqual(a["summary"]["win_pct"], 0)

    def test_recorder_surface(self):
        src = (Path(__file__).resolve().parents[1] / "src/Strategies/NinjexEdgeLabCapture"
               / "NinjexEdgeLabCapture.cs").read_text()
        for token in ("Playback101", "State.Realtime", "MarketDataType.Last",
                      "seq,time_et,last,bid,ask,volume", "declared_market_replay"):
            self.assertIn(token, src)
        for token in ("EnterLong", "EnterShort", "SubmitOrder", "SetStopLoss",
                      "SetProfitTarget", "Account.Submit", "Account.CreateOrder", "HttpClient"):
            self.assertNotIn(token, src)

    def test_sources_and_comparison(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = run(sample("NQ", tmp))
            b = run(sample("NQ", tmp, "declared_stamped_history"))
            self.assertEqual(compare(a,b)["delta_mismatches"], 0)
            self.assertEqual(compare(a,b)["side_mismatches"], 0)
            b["nq_minutes"][0]["delta"] *= -1
            self.assertEqual(compare(a,b)["delta_mismatches"], 1)
            with self.assertRaises(ValueError):
                compare(b,a)
            b["feeds"]["NQ"]["day"] = "20261217"
            with self.assertRaises(ValueError):
                compare(a,b)
            for kw in (dict(mode="unknown"), dict(mode="declared_stamped_history",bad=True)):
                u = run(sample("NQ", tmp, **kw))
                self.assertTrue(u["blocked"])
                self.assertNotIn("journal", u)
                self.assertNotIn("delta", u["price_volume"][0])
                self.assertNotIn("side_mismatches", compare(a,u))

    def test_one_nq_is_invariant_to_advisory_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            nq = sample("NQ", tmp)
            normal = run(nq)
            small = run(nq, risk=Risk(cap=1))
            self.assertEqual(small["summary"], normal["summary"])
            self.assertTrue(all(x["advisory"] == "skip" and x["qty"] == 1
                                for x in small["journal"]))

    def test_instrument_mixup(self):
        with tempfile.TemporaryDirectory() as tmp:
            for symbol in ("MNQ", "MES"):
                with self.assertRaisesRegex(ValueError,"expected EL1 NQ"):
                    run(sample(symbol, tmp))

    def test_corrupt(self):
        with tempfile.TemporaryDirectory() as tmp:
            nq = sample("NQ", tmp)
            nq.write_text(nq.read_text().replace("\n10,", "\n9,"))
            with self.assertRaises(ValueError):
                run(nq)
            with self.assertRaises(ValueError):
                run(nq.with_suffix(".partial"))


if __name__ == "__main__":
    unittest.main()

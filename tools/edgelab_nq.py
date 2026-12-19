"""EdgeLab EL1. Local opening-window data audit and independent shadow benchmark."""
import argparse
import csv
import json
import math
import re
import sys
from dataclasses import dataclass, asdict
from datetime import date
from pathlib import Path
from typing import NamedTuple

SECOND = 10_000_000
MINUTE = 60 * SECOND
OPEN = 570 * MINUTE  # timestamps in ET
END = OPEN + 120 * MINUTE
TICK_DOLLARS = {"NQ": 5.0, "MNQ": 0.50}
TRUSTED = {"declared_market_replay", "declared_stamped_history"}


class Print(NamedTuple):
    t: int
    price: int
    bid: int
    ask: int
    size: int


def price_ticks(s):
    v = float(s) * 4
    if not math.isfinite(v) or not v.is_integer() or v <= 0:
        raise ValueError("missing or off-grid price " + s)
    return int(v)


def stamp(s):
    if not re.fullmatch(r"\d{8} \d{6}\.\d{7}", s):
        raise ValueError("expected ET timestamp with seven fractional digits")
    h, m, sec = int(s[9:11]), int(s[11:13]), int(s[13:15])
    if h > 23 or m > 59 or sec > 59:
        raise ValueError("invalid ET time")
    return s[:8], ((h * 60 + m) * 60 + sec) * SECOND + int(s[16:])


def stream(path, symbol, audit):
    if path.suffix != ".csv":
        raise ValueError("use only closed CSV captures")
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.reader(f)
        schema, instrument, source, zone = next(rows, [])
        if (schema, zone) != ("EL1", "ET") or not re.fullmatch(symbol + r" (03|06|09|12)-\d{2}", instrument):
            raise ValueError(f"expected EL1 {symbol} quarterly ET capture, selected {instrument} in {path}")
        if next(rows, []) != "seq,time_et,last,bid,ask,volume".split(","):
            raise ValueError("wrong header")
        audit.update(instrument=instrument, source=source, trades=0, volume=0,
                     max_gap_s=0, at_ask=0, at_bid=0, unclassified=0, bad_quotes=0)
        last = -1
        for i, (seq, ts, px, bid, ask, size) in enumerate(rows, 1):
            day, t = stamp(ts)
            if i == 1:
                date(int(day[:4]), int(day[4:6]), int(day[6:]))
                audit["day"] = day
                audit["start_ok"] = t < OPEN
            if day != audit["day"] or int(seq) != i or t < last:
                raise ValueError("expected one ordered day with sequential events")
            if OPEN <= t < END:
                if last >= 0:
                    gap = (t - max(OPEN, last)) / SECOND
                    audit["max_gap_s"] = max(gap, audit["max_gap_s"])
                p, v = price_ticks(px), int(size)
                if v <= 0:
                    raise ValueError("nonpositive volume")
                try:
                    b, a = price_ticks(bid), price_ticks(ask)
                    if b >= a:
                        raise ValueError("locked/crossed")
                except ValueError:
                    audit["bad_quotes"] += 1
                    b = a = 0
                side = "at_ask" if p == a else "at_bid" if p == b else "unclassified"
                audit[side] += v
                audit["volume"] += v
                audit["trades"] += 1
                yield Print(t, p, b, a, v)
            elif t >= END and last < END:
                audit["max_gap_s"] = max(audit["max_gap_s"], (END - max(OPEN, last)) / SECOND)
            last = t
        audit["end_ok"] = last >= END
        if not audit["trades"]:
            raise ValueError("no trades in 09:30–11:30 ET")


@dataclass(frozen=True)
class Risk:
    balance: float = 50000
    floor: float = 48000
    fraction: float = .05
    cap: float = 100
    fee: float = 5
    micro_fee: float = 2
    slip: int = 1
    delay_ms: int = 2000

    def validate(self):
        if not all(math.isfinite(v) for v in asdict(self).values()) or not (
                self.balance > self.floor >= 0 and 0 < self.fraction <= 1 and
                self.cap > 0 and self.micro_fee >= 0 and self.fee >= 0 and self.slip >= 0
                and 0 < self.delay_ms < 60000):
            raise ValueError("invalid scenario settings")


def flow(tape):
    buy = sum(p.size for p in tape if p.price == p.ask)
    sell = sum(p.size for p in tape if p.price == p.bid)
    return dict(open=tape[0].price/4, close=tape[-1].price/4,
                high=max(p.price for p in tape)/4, low=min(p.price for p in tape)/4,
                trades=len(tape), mean_spread_ticks=round(sum(p.ask-p.bid for p in tape)/len(tape), 5),
                volume=sum(p.size for p in tape), at_ask=buy, at_bid=sell,
                delta=buy-sell, change_ticks=tape[-1].price-tape[0].price)


def plan(signal, context, cutoff, cash, floor, risk):
    side = (signal["delta"] > 0) - (signal["delta"] < 0)
    budget = min(risk.cap, max(0, cash-floor)*risk.fraction)
    row = dict(signal, decision_et=f"{cutoff//MINUTE//60:02}:{cutoff//MINUTE%60:02}",
               balance=cash, floor=floor, budget=budget, side=side,
               reason="prior minute NQ ask volume minus bid volume", status="skip")
    if not side:
        return dict(row, why="neutral", advisory="skip")
    stop = min(p.price for p in context)-1 if side > 0 else max(p.price for p in context)+1
    ref = (context[-1].ask if side > 0 else context[-1].bid) + side*risk.slip
    distance = (ref-stop)*side
    if distance <= 0:
        return dict(row, why="invalid stop", advisory="skip")
    # The reference trade always uses one NQ. This scenario never gates the model.
    per = (distance+risk.slip)*TICK_DOLLARS["NQ"]+risk.fee
    micro = (distance+risk.slip)*TICK_DOLLARS["MNQ"]+risk.micro_fee
    advisory = "NQ" if per <= budget else "MNQ" if micro <= budget else "skip"
    return dict(row, stop=stop/4, target=(ref+side*2*distance)/4, qty=1,
                planned_risk=per, micro_risk_estimate=micro, advisory=advisory, status="planned")


def settle(row, tape, cutoff, risk, symbol="NQ"):
    fee = risk.fee if symbol == "NQ" else risk.micro_fee
    tick = TICK_DOLLARS[symbol]
    row = dict(row, symbol=symbol)
    if row["status"] != "planned":
        return row
    side, qty = row["side"], row["qty"]
    stop, target = row["stop"]*4, row["target"]*4
    due = cutoff + risk.delay_ms*10000
    first = next((p for p in tape if p.t >= due), None)
    horizon = next((p for p in tape if p.t >= cutoff + MINUTE), None)
    if not first or not horizon or first.t >= cutoff+MINUTE or first.t-due > SECOND or horizon.t-cutoff-MINUTE > SECOND:
        return dict(row, status="skip", why="missing timely quotes")
    entry = (first.ask if side > 0 else first.bid) + side*risk.slip
    cost = (side*(entry-stop)+risk.slip)*tick+fee
    if (side*(entry-stop) <= 0 or side*(target-entry) <= 0
            or any(side*((p.bid if side > 0 else p.ask)-stop) <= 0 or
                   side*((p.bid if side > 0 else p.ask)-target) >= 0
                   for p in tape[:tape.index(first)+1])):
        return dict(row, status="skip", why="invalidated before fill")

    def liquidation(p):
        return (p.bid if side > 0 else p.ask)-side*risk.slip

    def net(px):
        return round(qty*((px-entry)*side*tick-fee), 4)

    moves = []
    for p in tape:
        if p.t < first.t:
            continue
        mark = p.bid if side > 0 else p.ask
        moves.append((mark-entry)*side)
        if (mark-stop)*side <= 0:
            reason = "stop"
        elif (mark-target)*side >= 0:
            reason = "target"
        elif p.t >= cutoff + MINUTE:
            reason = "time"
        else:
            continue
        exit_px = liquidation(p)
        if reason == "target":
            exit_px = target - side*risk.slip  # no favourable gap credit
        pnl = net(exit_px)
        mid_change = (horizon.bid+horizon.ask-first.bid-first.ask)*side/2
        return dict(row, status="closed", entry=entry/4, exit=exit_px/4, entry_risk=qty*cost,
                    delay_s=(first.t-cutoff)/SECOND, exit_s=(p.t-cutoff)/SECOND,
                    exit_reason=reason, mfe_ticks=max(0, max(moves)), mae_ticks=min(0, min(moves)),
                    signed_mid_ticks_60s=mid_change, net=pnl,
                    time_only_net=net(liquidation(horizon)),
                    exit_value=round(pnl-net(liquidation(horizon)), 4),
                    exceeded_budget=-pnl > row["budget"])
    raise ValueError("missing exit")


def buckets(events):
    # Bounded memory. Half-open windows exclude all later events from features.
    event = next(events, None)
    for start in range(OPEN, END, MINUTE):
        tape = []
        while event and event.t < start+MINUTE:
            tape.append(event)
            event = next(events, None)
        yield tape


def run(nq, mnq=None, risk=Risk()):
    risk.validate()
    data = {"NQ": {}}
    nq_minutes = buckets(stream(nq, "NQ", data["NQ"]))
    if mnq:
        data["MNQ"] = {}
        micro = buckets(stream(mnq, "MNQ", data["MNQ"]))
    cash, floor = risk.balance, risk.floor
    journal, bars, micro_rows = [], [], []
    for i, tape in enumerate(nq_minutes):
        m = next(micro) if mnq else []
        if not tape or (mnq and not m):
            raise ValueError(f"empty minute at offset {i}")
        start = OPEN+i*MINUTE
        signal = flow(tape)
        bars.append(dict(signal, minute_et=f"{start//MINUTE//60:02}:{start//MINUTE%60:02}"))
        if i % 5 == 0:
            cutoff = start+MINUTE
            candidate = plan(signal, tape, cutoff, cash, floor, risk)
        elif i % 5 == 1:
            future, micro_future = tape, m
        elif i % 5 == 2:
            result = settle(candidate, future+tape, cutoff, risk)
            journal.append(result)
            cash = round(cash+result.get("net", 0), 4)
            floor = max(floor, cash-(risk.balance-risk.floor))
            if mnq:
                # Same NQ levels and decision time, independent MNQ execution proxy.
                micro_plan = dict(candidate)
                for key in ("balance", "floor", "advisory", "planned_risk", "micro_risk_estimate"):
                    micro_plan.pop(key, None)
                micro_rows.append(settle(micro_plan, micro_future+m, cutoff, risk, "MNQ"))

    def issues(a):
        problems = []
        if a["source"] not in TRUSTED:
            problems.append("unverified source")
        if not a["start_ok"] or not a["end_ok"] or a["max_gap_s"] > 10:
            problems.append("incomplete coverage or gap >10s")
        if a["bad_quotes"]:
            problems.append("invalid bid/ask stamps")
        if problems:
            for key in ("at_ask", "at_bid", "unclassified"):
                del a[key]
        return problems

    def summarize(rows):
        closed = [r for r in rows if r["status"] == "closed"]
        count = len(closed)
        hits = sum(r["signed_mid_ticks_60s"] > 0 for r in closed)
        wins = sum(r["net"] > 0 for r in closed)
        return dict(closed=count, skipped=len(rows)-count, direction_correct=hits,
                    flat=sum(r["signed_mid_ticks_60s"] == 0 for r in closed),
                    profitable=wins, net=round(sum(r["net"] for r in closed), 4),
                    directional_pct=round(100*hits/count, 2) if count else None,
                    win_pct=round(100*wins/count, 2) if count else None,
                    exit_value=round(sum(r["exit_value"] for r in closed), 4))

    blocks = issues(data["NQ"])
    report = dict(version="EL1.1", feeds=data, blocked=blocks,
                  notice="Source is operator-declared. One NQ research only. Relay retains account routing.")
    if blocks:
        report["price_volume"] = [{k: b[k] for k in ("minute_et", "open", "high", "low", "close", "trades", "volume", "change_ticks")} for b in bars]
        return report
    report.update(nq_minutes=bars, reference="1 NQ",
                  benchmark="five-minute sampling of prior minute delta sign, no AI",
                  scenario=asdict(risk), journal=journal, summary=summarize(journal))
    if mnq:
        errors = issues(data["MNQ"])
        if (data["NQ"]["day"] != data["MNQ"]["day"] or
                data["NQ"]["instrument"].split()[1] != data["MNQ"]["instrument"].split()[1]):
            errors.append("day or expiry mismatch")
        report["mnq_check"] = dict(blocked=errors)
        if not errors:
            report["mnq_check"].update(journal=micro_rows, summary=summarize(micro_rows))
    return report


def compare(reference, historical):
    """Compare two NQ runs without guessing whether historical quotes are genuine."""
    original, other = reference["feeds"]["NQ"], historical["feeds"]["NQ"]
    if (original["day"], original["instrument"]) != (other["day"], other["instrument"]):
        raise ValueError("comparison requires identical NQ day and expiry")
    if original["source"] != "declared_market_replay" or other["source"] == original["source"]:
        raise ValueError("choose Market Replay NQ first, then Historical NQ")
    a = reference.get("nq_minutes") or reference["price_volume"]
    b = historical.get("nq_minutes") or historical["price_volume"]
    result = dict(replay=original, historical=other,
                  volume_mismatches=sum(x["volume"] != y["volume"] for x,y in zip(a,b)),
                  ohlc_mismatches=sum(any(x[k] != y[k] for k in ("open","high","low","close"))
                                      for x,y in zip(a,b)),
                  move_mismatches=sum(x["change_ticks"] != y["change_ticks"] for x,y in zip(a,b)),
                  blocked=reference["blocked"]+historical["blocked"])
    if not result["blocked"]:
        result.update(spread_mismatches=sum(x["mean_spread_ticks"] != y["mean_spread_ticks"] for x,y in zip(a,b)),
                      fill_mismatches=sum(any(x.get(k) != y.get(k) for k in ("status","entry","exit","exit_reason"))
                                        for x,y in zip(reference["journal"],historical["journal"])),
                      delta_mismatches=sum(x["delta"] != y["delta"] for x,y in zip(a,b)),
                      side_mismatches=sum(x["side"] != y["side"] for x,y in
                                          zip(reference["journal"], historical["journal"])),
                      replay_summary=reference["summary"], historical_summary=historical["summary"])
    return result


def pick_files(compare_mode=False):
    # Windows Python with Tk. Keep both data and results outside the repo.
    from tkinter import Tk, filedialog
    from datetime import datetime
    root = Tk()
    root.withdraw()
    folder = Path.home()/"Documents"/"NinjaTrader 8"/"NinjexData"/"NinjexEdgeLabCapture"
    files = []
    titles = ["Choose NQ Market Replay CSV", "Choose same-session NQ Historical CSV"] if compare_mode else ["Choose NQ ticks CSV (one NQ)"]
    for title in titles:
        path = filedialog.askopenfilename(title=title, initialdir=str(folder),
                                          filetypes=[("EdgeLab", "*.csv")])
        if not path:
            raise SystemExit("Cancelled")
        files.append(path)
        folder = Path(path).parent.parent
    root.destroy()
    output = Path(files[0]).parent/("report_"+datetime.now().strftime("%Y%m%d_%H%M%S")+".json")
    if compare_mode:
        files.insert(1, "--compare")
        output = output.with_name("comparison_"+output.name)
    return files+["--out", str(output)]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nq", type=Path)
    parser.add_argument("mnq", nargs="?", type=Path)
    parser.add_argument("--compare", type=Path, help="same-day NQ Historical CSV")
    parser.add_argument("--out", type=Path, required=True)
    for key, val in asdict(Risk()).items():
        parser.add_argument("--"+key.replace("_", "-"), type=int if key in
                            ("slip", "delay_ms") else float, default=val)
    args = sys.argv[1:]
    if args in (["--pick"], ["--pick-compare"]):
        args = pick_files(args == ["--pick-compare"])
    opts = vars(parser.parse_args(args))
    other = opts.pop("compare")
    if other and opts["mnq"]:
        parser.error("use either MNQ or an NQ source comparison")
    dest = opts.pop("out")
    try:
        nq, mnq = opts.pop("nq"), opts.pop("mnq")
        risk = Risk(**opts)
        result = run(nq, mnq, risk)
        if other:
            result = compare(result, run(other, risk=risk))
        with dest.open("x", encoding="utf-8") as f:
            json.dump(result, f, indent=2, allow_nan=False)
        print(dest, result.get("summary", result.get("feeds", result)))
        if result["blocked"]:
            parser.error(", ".join(result["blocked"]))
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))

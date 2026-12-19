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
TICK_DOLLARS = 0.50  # MNQ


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
            raise ValueError(f"expected EL1 {symbol} quarterly ET capture")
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
    max_qty: int = 3
    fee: float = 2
    slip: int = 1
    delay_ms: int = 2000

    def validate(self):
        if not all(math.isfinite(v) for v in asdict(self).values()) or not (
                self.balance > self.floor >= 0 and 0 < self.fraction <= 1 and
                self.cap > 0 and self.max_qty > 0 and self.fee >= 0 and self.slip >= 0
                and 0 < self.delay_ms < 60000):
            raise ValueError("invalid scenario settings")


def flow(tape):
    buy = sum(p.size for p in tape if p.price == p.ask)
    sell = sum(p.size for p in tape if p.price == p.bid)
    return dict(volume=sum(p.size for p in tape), at_ask=buy, at_bid=sell,
                delta=buy-sell, change_ticks=tape[-1].price-tape[0].price)


def plan(signal, context, cutoff, cash, floor, risk):
    side = (signal["delta"] > 0) - (signal["delta"] < 0)
    budget = min(risk.cap, max(0, cash-floor)*risk.fraction)
    row = dict(signal, decision_et=f"{cutoff//MINUTE//60:02}:{cutoff//MINUTE%60:02}",
               balance=cash, floor=floor, budget=budget, side=side,
               reason="prior minute NQ ask volume minus bid volume", status="skip")
    if not side or not budget:
        return dict(row, why="neutral" if not side else "no cushion")
    stop = min(p.price for p in context)-1 if side > 0 else max(p.price for p in context)+1
    ref = (context[-1].ask if side > 0 else context[-1].bid) + side*risk.slip
    distance = (ref-stop)*side
    if distance <= 0:
        return dict(row, why="invalid stop")
    per = (distance+risk.slip)*TICK_DOLLARS+risk.fee
    qty = min(risk.max_qty, int(budget/per))
    row.update(stop=stop/4, target=(ref+side*2*distance)/4, qty=qty, planned_risk=qty*per)
    if not qty:
        return dict(row, why="insufficient budget")
    return dict(row, status="planned")


def settle(row, tape, cutoff, risk):
    if row["status"] != "planned":
        return row
    side, qty = row["side"], row["qty"]
    stop, target = row["stop"]*4, row["target"]*4
    due = cutoff + risk.delay_ms*10000
    first = next((p for p in tape if p.t >= due), None)
    horizon = next((p for p in tape if p.t >= cutoff + MINUTE), None)
    if not first or not horizon or first.t-due > SECOND or horizon.t-cutoff-MINUTE > SECOND:
        return dict(row, status="skip", why="missing timely quotes")
    entry = (first.ask if side > 0 else first.bid) + side*risk.slip
    cost = (side*(entry-stop)+risk.slip)*TICK_DOLLARS+risk.fee
    if (cost*qty > row["budget"] or side*(entry-stop) <= 0 or side*(target-entry) <= 0
            or any(side*((p.bid if side > 0 else p.ask)-stop) <= 0 or
                   side*((p.bid if side > 0 else p.ask)-target) >= 0
                   for p in tape[:tape.index(first)+1])):
        return dict(row, status="skip", why="invalidated or over budget before fill")

    def liquidation(p):
        return (p.bid if side > 0 else p.ask)-side*risk.slip

    def net(px):
        return round(qty*((px-entry)*side*TICK_DOLLARS-risk.fee), 4)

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
    journal, bars = [], []
    for i, tape in enumerate(nq_minutes):
        m = next(micro) if mnq else []
        if not tape or (mnq and not m):
            raise ValueError(f"empty minute at offset {i}")
        start = OPEN+i*MINUTE
        signal = flow(tape)
        bars.append(dict(signal, minute_et=f"{start//MINUTE//60:02}:{start//MINUTE%60:02}"))
        if not mnq:
            continue
        if i % 5 == 0:
            cutoff = start+MINUTE
            candidate = plan(signal, m, cutoff, cash, floor, risk)
        elif i % 5 == 1:
            future = m
        elif i % 5 == 2:
            result = settle(candidate, future+m, cutoff, risk)
            journal.append(result)
            cash = round(cash+result.get("net", 0), 4)
            floor = max(floor, cash-(risk.balance-risk.floor))  # closed balance trail
    blocks = []
    for symbol, a in data.items():
        if a["source"] != "declared_market_replay":
            blocks.append(symbol+" unverified source")
        if not a["start_ok"] or not a["end_ok"] or a["max_gap_s"] > 10:
            blocks.append(symbol+" incomplete coverage or gap >10s")
        if a["bad_quotes"]:
            blocks.append(symbol+" invalid bid/ask stamps")
    if mnq and (data["NQ"]["day"] != data["MNQ"]["day"] or
                data["NQ"]["instrument"].split()[1] != data["MNQ"]["instrument"].split()[1]):
        blocks.append("day or expiry mismatch")
    report = dict(version="EL1", feeds=data, blocked=blocks,
                  notice="Source is operator-declared. No inference of quote provenance or actual fills.")
    if blocks:
        for a in data.values():
            # Unverified quotes cannot support a directional volume classification.
            for key in ("at_ask", "at_bid", "unclassified"):
                del a[key]
        return report
    report["nq_minutes"] = bars
    if mnq:
        closed = [r for r in journal if r["status"] == "closed"]
        report.update(benchmark="five-minute sampling of prior minute delta sign, no AI",
                      scenario=asdict(risk), journal=journal, summary=dict(
                          closed=len(closed), skipped=len(journal)-len(closed),
                          direction_correct=sum(r["signed_mid_ticks_60s"] > 0 for r in closed),
                          flat=sum(r["signed_mid_ticks_60s"] == 0 for r in closed),
                          profitable=sum(r["net"] > 0 for r in closed),
                          net=round(cash-risk.balance, 4),
                          directional_pct=round(100*sum(r["signed_mid_ticks_60s"] > 0 for r in closed)/len(closed), 2) if closed else None,
                          win_pct=round(100*sum(r["net"] > 0 for r in closed)/len(closed), 2) if closed else None,
                          exit_value=round(sum(r["exit_value"] for r in closed), 4)))
    return report


def pick_files():
    # Windows Python with Tk. Keep both data and results outside the repo.
    from tkinter import Tk, filedialog
    from datetime import datetime
    root = Tk()
    root.withdraw()
    folder = Path.home()/"Documents"/"NinjaTrader 8"/"NinjexData"/"NinjexEdgeLabCapture"
    files = []
    for symbol in ("NQ", "MNQ"):
        title = "Choose "+symbol+" ticks.csv"
        if files:
            title += " (Cancel for NQ audit only)"
        path = filedialog.askopenfilename(title=title, initialdir=str(folder),
                                          filetypes=[("EdgeLab", "*.csv")])
        if not path:
            if not files:
                raise SystemExit("Cancelled")
            break
        files.append(path)
        folder = Path(path).parent.parent
    root.destroy()
    output = Path(files[0]).parent/("report_"+datetime.now().strftime("%Y%m%d_%H%M%S")+".json")
    return files+["--out", str(output)]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nq", type=Path)
    parser.add_argument("mnq", nargs="?", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    for key, val in asdict(Risk()).items():
        parser.add_argument("--"+key.replace("_", "-"), type=int if key in
                            ("max_qty", "slip", "delay_ms") else float, default=val)
    opts = vars(parser.parse_args(pick_files() if sys.argv[1:] == ["--pick"] else None))
    dest = opts.pop("out")
    try:
        result = run(opts.pop("nq"), opts.pop("mnq"), Risk(**opts))
        with dest.open("x", encoding="utf-8") as f:
            json.dump(result, f, indent=2, allow_nan=False)
        print(dest, result.get("summary", result["feeds"]))
        if result["blocked"]:
            parser.error(", ".join(result["blocked"]))
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))

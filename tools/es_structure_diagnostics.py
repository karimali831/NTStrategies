"""Post hoc diagnostics. These checks were chosen after the main results were known."""
from collections import defaultdict
from statistics import mean
from pathlib import Path
import argparse
import csv
import gzip

from es_behaviour import save_rectangular
from es_context_trials import metrics, race, read, tape
from es_structure_trials import portfolio


def diagnose(study, archive, out):
    calendar = {r["TradingDate"]:r["Contract"] for r in read(study,"coverage")
                if r["Coverage"] == "COMPLETE"}
    minutes = tape(study,archive,calendar)
    universe = []
    for r in read(out,"opportunities"):
        if r["Source"]!="New" or any(r[k]!="True" for k in ("RiskOK","RoomOK","BudgetOK")):
            continue
        for k in ("Start","Side","ID"):
            r[k] = int(r[k])
        for k in ("Close","Risk","ATR"):
            r[k] = float(r[k])
        r["Room"] = float(r["Room"]) if r["Room"] else None
        universe.append(r)
    results = []
    for reverse in (False,True):
        for variant in ("All","FirstDaily","FirstPerFamily","WithoutSwingFades"):
            seen, kept = set(), []
            for r in universe:
                key = (r["Date"],r["Family"] if variant=="FirstPerFamily" else "")
                if variant.startswith("First") and key in seen:
                    continue
                seen.add(key)
                if variant=="WithoutSwingFades" and r["Reference"].startswith("Swing"):
                    continue
                kept.append(dict(r,Side=-r["Side"] if reverse else r["Side"]))
            trades = portfolio(kept,minutes,"A")
            results.append(dict(Variant=variant,Reverse=reverse,**metrics(trades),
                                Gross=metrics(trades,0)["Net"],Stress=metrics(trades,55)["Net"]))
    save_rectangular(out/"diagnostics.csv",results)
    # Same clock and direction. Nearest ATR from up to 20 earlier dates, same contract.
    atr = {}
    with gzip.open(study/"five_minute.csv.gz","rt",encoding="utf8") as stream:
        for r in csv.DictReader(stream):
            if r["AsOfET"][:10] == r["Date"] and r["ATR14"]:
                atr[r["AsOfET"]] = float(r["ATR14"])
    past, pool = {}, defaultdict(list)
    for d,c in calendar.items():
        past[d] = pool[c][-20:]
        pool[c].append(d)
    pairs = defaultdict(list)
    for r in universe:
        if len(past[r["Date"]]) < 5:
            continue
        others = sorted(past[r["Date"]], key=lambda d:abs(atr[d+r["SignalET"][10:]]-r["ATR"]))[:5]
        def net(d):
            return race(minutes[d],r["Start"],r["Side"],r["Risk"])["Gross"]-30
        actual = net(r["Date"])
        control = mean(net(d) for d in others)
        for k in ["All",r["Family"],r["Date"][:4]]:
            pairs[k].append((actual,control))
    save_rectangular(out/"atr_controls.csv",[
        dict(Group=k,N=len(v),Net=mean(x for x,y in v),Control=mean(y for x,y in v),
             Diff=mean(x-y for x,y in v)) for k,v in sorted(pairs.items())])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for arg in ("study","archive","out"):
        parser.add_argument(arg,type=Path)
    args = parser.parse_args()
    diagnose(args.study,args.archive,args.out)

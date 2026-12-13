"""ES structural risk trial runner. See docs/research/es-structure-02.md."""
import argparse
import csv
import gzip
import json
from collections import defaultdict
from datetime import date
from itertools import groupby
from pathlib import Path
from statistics import mean, median

import numpy as np

from es_behaviour import save_rectangular
from es_context_trials import digest, load_inputs, metrics, race
from es_structure import observe, REFERENCES

RULES = ("AllFixed","RiskFixed","Structural","Clearance","A","B","LegacyFixed","LegacyA")


def eligible(r, rule):
    if (r["Source"]=="Legacy") != rule.startswith("Legacy"):
        return False
    if rule in ("AllFixed","LegacyFixed"):
        return True
    if not r["RiskOK"]:
        return False
    if rule in ("RiskFixed","Structural"):
        return True
    return r["RoomOK"] and (rule=="Clearance" or r["BudgetOK"]) and (rule!="B" or r["Quality"])


def observations(study, calendar, legacy):
    cols = "Open High Low Close Volume EMA9 EMA21 EMA21_15m VWAP ATR14 Efficiency30 Range30 RelativeVolume20".split()
    history, records, slots = [], [], []
    with gzip.open(study/"five_minute.csv.gz","rt",encoding="utf8") as stream:
        for d, rows in groupby(csv.DictReader(stream),key=lambda r:r["Date"]):
            bars = [dict(AsOfET=r["AsOfET"],**{k:float(r[k]) if r[k] else None
                                              for k in cols+REFERENCES}) for r in rows]
            obs, audit = observe(d,calendar[d],bars,legacy[d],history)
            records.extend(obs)
            slots.extend(audit)
    return records,slots


def portfolio(rows, minutes, rule, optimistic=False):
    trades = []
    for day, group in groupby(rows,key=lambda x:x["Date"]):
        busy = wins = losses = count = 0
        for r in group:
            if not eligible(r,rule) or r["Start"] < busy:
                continue
            risk = 5 if rule.endswith("Fixed") else r["Risk"]
            t = race(minutes[day], r["Start"], r["Side"],risk,optimistic)
            gap = (t["Entry"]-r["Close"])*r["Side"]
            trades.append(dict(Policy=rule,Date=day,Contract=r["Contract"],ID=r["ID"],
                               Family=r["Family"],Regime=r["Regime"],RiskPts=risk,
                               SignedGap=gap,RoomLost=r["RoomOK"] and r["Room"] is not None
                               and gap+2*risk+.25 > r["Room"], **t))
            busy = t["End"]
            wins += t["Gross"] > 0
            losses += t["Gross"] < 0
            count += 1
            if wins >= 2 or losses >= 2 or count >= 3:
                break
    return trades


def bootstrap(pairs, calendar):
    # Weekly dollars and matched observation counts are resampled together.
    origin = date.fromisoformat(min(calendar))
    week = lambda d: (date.fromisoformat(d)-origin).days//7
    n = week(max(calendar))+1
    totals = np.zeros((n,2))
    for r in pairs:
        totals[week(r["Date"])] += (r["Difference"],1)
    rng = np.random.default_rng(6002)
    starts = rng.integers(n,size=(10000,(n+3)//4))
    draws = (starts[:,:,None]+np.arange(4))%n
    diff, count = totals[draws.reshape(10000,-1)[:,:n]].sum(axis=1).T
    if not count.any():
        return None,None
    return np.percentile(diff[count>0]/count[count>0],[1.25,98.75])


def first_passage(records, calendar, minutes, out):
    prior = defaultdict(list)
    matches = {}
    for day,c in calendar.items():
        matches[day] = prior[c][-5:]
        prior[c].append(day)
    groups = defaultdict(list)
    pairs = []
    for r in records:
        if r["Source"]=="Legacy":
            continue
        d = r["Date"]
        for kind in ["2","3","4","5","6"]+(["Structural"] if r["RiskOK"] else []):
            risk = r["Risk"] if kind=="Structural" else int(kind)
            def fill(day):
                return race(minutes[day],r["Start"],r["Side"],risk)
            t = fill(d)
            control = mean(fill(x)["Gross"] for x in matches[d]) if len(matches[d])==5 else None
            item = dict(ID=r["ID"],Date=d,Contract=r["Contract"],Kind=kind,
                        Family=r["Family"],Regime=r["Regime"],Reason=t["Reason"],
                        Ambiguous=t["Ambiguous"],Gross=t["Gross"],ControlGross=control,
                        Difference=t["Gross"]-control if control is not None else None)
            pairs.append(item)
            groups[kind,"All"].append(item)
            if kind=="Structural":
                for key in ("Family","Regime","Quality","RoomOK","BudgetOK"):
                    groups[kind,key+"="+str(r[key])].append(item)
                for key in ("A","B"):
                    if eligible(r,key):
                        groups[kind,key].append(item)
                        groups[kind,key+"."+d[:4]].append(item)
    scores = []
    for (kind,key),items in groups.items():
        paired = [r for r in items if r["Difference"] is not None]
        lo,hi = bootstrap(paired,calendar) if key in ("A","B") else (None,None)
        scores.append(dict(Bracket=kind,Group=key,N=len(items),
                           Targets=sum(x["Reason"].endswith("Target") for x in items),
                           Stops=sum(x["Reason"].endswith("Stop") for x in items),
                           Timeout=sum(x["Reason"]=="Time" for x in items),
                           Ambiguous=sum(x["Ambiguous"] for x in items),
                           NetPerSignal=mean(x["Gross"] for x in items)-30,
                           Matched=len(paired),
                           MatchedNet=mean(x["Gross"] for x in paired)-30 if paired else None,
                           ControlNet=mean(x["ControlGross"] for x in paired)-30 if paired else None,
                           Lift=mean(x["Difference"] for x in paired) if paired else None,
                           Low=lo,High=hi))
    save_rectangular(out/"passage.csv",scores)
    with gzip.open(out/"individual.csv.gz","wt",encoding="utf8",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=list(pairs[0]))
        writer.writeheader()
        writer.writerows(pairs)


def score(records, calendar, minutes, out):
    tables = defaultdict(list)
    months = sorted({d[:7] for d in calendar})
    for rule in RULES:
        trades = portfolio(records,minutes,rule)
        tables["trades"].extend(trades)
        rates = []
        for c in dict.fromkeys(calendar.values()):
            part = [t for t in trades if t["Contract"]==c]
            days = list(calendar.values()).count(c)
            rates.append(20*len(part)/days)
            tables["contracts"].append(dict(Policy=rule,Contract=c,Days=days,
                                            Per20=rates[-1],**metrics(part)))
            tables["influence"].append(dict(Policy=rule,Excluded=c,**metrics(
                [t for t in trades if t["Contract"]!=c])))
        for y in sorted({d[:4] for d in calendar}):
            part = [t for t in trades if t["Date"].startswith(y)]
            tables["periods"].append(dict(Policy=rule,Year=y,**metrics(part),
                                          Stress=metrics(part,55)["Net"]))
        windows = []
        for i in range(1,len(months)-12):
            first,last = months[i],months[i+11]
            m = metrics([t for t in trades if first<=t["Date"][:7]<=last])
            windows.append(m["Net"])
            tables["rolling"].append(dict(Policy=rule,From=first,Through=last,**m))
        active = {t["Date"] for t in trades}
        longest = streak = 0
        for day in calendar:
            streak = 0 if day in active else streak+1
            longest = max(longest,streak)
        optimistic = portfolio(records,minutes,rule,True)
        tables["results"].append(dict(Policy=rule,**metrics(trades),Gross=metrics(trades,0)["Net"],
                                      GrossDD=metrics(trades,0)["DD"],Light=metrics(trades,17.5)["Net"],
                                      Stress=metrics(trades,55)["Net"],StressDD=metrics(trades,55)["DD"],
                                      BestFill=metrics(optimistic)["Net"],MinRolling=min(windows),
                                      MaxRolling=max(windows),MinRate=min(rates),MedianRate=median(rates),
                                      MaxRate=max(rates),Consistent=min(rates)>=median(rates)/2>0,
                                      IdleMonths=len(set(months[1:-1])-{d[:7] for d in active}),
                                      DryDays=longest,ActiveDays=len(active),
                                      RoomLost=sum(t["RoomLost"] for t in trades)))
    for name,rows in tables.items():
        save_rectangular(out/(name+".csv"),rows)


def run(study, archive, out):
    out.mkdir(parents=True,exist_ok=False)
    calendar,minutes,legacy = load_inputs(study,archive)
    records, slots = observations(study,calendar,legacy)
    if len(slots)!=len(calendar)*63:
        raise ValueError("Incomplete decision grid")
    for i,r in enumerate(records):
        r["ID"] = i
    save_rectangular(out/"opportunities.csv",records)
    save_rectangular(out/"grid.csv",slots)
    score(records,calendar,minutes,out)
    first_passage(records,calendar,minutes,out)
    paths = [archive,Path(__file__),Path(__file__).with_name("es_structure.py"),
             Path(__file__).with_name("es_context_trials.py"),*sorted(study.glob("*.csv")),
             study/"manifest.json",study/"five_minute.csv.gz"]
    (out/"hashes.json").write_text(json.dumps({p.name:digest(p) for p in paths},indent=2))


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("study",type=Path)
    parser.add_argument("archive",type=Path)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    run(args.study,args.archive,args.output)

"""Batch 01. Offline ES comparison of direct and confirmed entries."""
import argparse
import csv
import gzip
import hashlib
import io
import json
import statistics
import zipfile
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path

import numpy as np

from es_behaviour import save_rectangular, values

FAMILIES = ("Drive", "Premarket", "OpeningRange", "London", "Trend")
POLICIES = ("Base", "Confirmed")
TRIALS = [p + "." + f for p in POLICIES for f in FAMILIES + ("Pool",)] + ["Long", "Cash"]


def read(study, name):
    with (study / (name+".csv")).open(encoding="utf8") as stream:
        return list(csv.DictReader(stream))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tape(study, archive, calendar):
    """Re-read the minute source pinned by the original audit; never mix runs."""
    manifest = json.loads((study/"manifest.json").read_text(encoding="utf8"))
    if digest(archive) != manifest["archive_sha256"]:
        raise ValueError("Archive hash differs from audited input")
    days = defaultdict(list)
    with zipfile.ZipFile(archive) as z:
        for contract, meta in manifest["inputs"].items():
            name = next(n for n in meta["sources_sha256"] if n.startswith("overnight_edge_bars_"))
            data = z.read(name)
            if hashlib.sha256(data).hexdigest() != meta["sources_sha256"][name]:
                raise ValueError(name)
            for r in csv.DictReader(io.StringIO(data.decode("utf-8-sig"))):
                stamp = datetime.fromisoformat(r["BarEndET"])
                d = str(stamp.date())
                if calendar.get(d) != contract or not time(9,30) < stamp.time() <= time(16):
                    continue
                if r["RunId"] != meta["run_id"] or r["Instrument"] != contract:
                    raise ValueError("Unexpected run")
                expected = datetime.combine(stamp.date(), time(9,31))+timedelta(minutes=len(days[d]))
                if stamp != expected:
                    raise ValueError(f"Expected {expected}, got {stamp}")
                days[d].append(values(r))
    if set(days) != set(calendar) or any(len(b) != 390 for b in days.values()):
        raise ValueError("Minute coverage differs from calendar")
    return days


def signals(bars, state, events):
    """Return (5m close index, family, direction, version). No outcome inputs."""
    out = []

    def add(i, family, side, strict=False):
        if i < 36:
            out.append((i, family, side, POLICIES[int(strict)]))

    def extreme(i, side):
        return bars[i]["High" if side == 1 else "Low"]

    if "Drive" in events:
        i, side = events["Drive"]
        add(i, "Drive", side)
        close = bars[i]["Close"]
        size = abs(close-bars[0]["Open"])
        retraced = False
        for j in range(i+1, 15):
            depth = side*(close-extreme(j, -side))/size
            if depth > .60:
                break
            if retraced and side*(bars[j]["Close"]-extreme(j-1, side)) > 0:
                add(j, "Drive", side, True)
                break
            retraced |= depth >= .25

    for prefix, family in (("FailedPM", "Premarket"), ("FailedLondon", "London")):
        hits = sorted(v for k, v in events.items() if k.startswith(prefix))
        if not hits or (len(hits) > 1 and hits[0][0] == hits[1][0]):
            continue
        i, side = hits[0]
        add(i, family, side)
        if family == "London":
            failed = state["LondonFailedAsia" + ("H" if side < 0 else "L")]
            if failed == "True" and side*(bars[i]["Close"]-bars[i]["VWAP"]) > 0:
                add(i, family, side, True)
        else:
            for j in range(i+1, min(36, i+4)):
                if side*(extreme(j, -side)-extreme(i, -side)) < 0:
                    break
                if side*(bars[j]["Close"]-extreme(i, side)) > 0:
                    add(j, family, side, True)
                    break

    if "OR15Break" in events:
        i, side = events["OR15Break"]
        add(i, "OpeningRange", side)
        level = bars[i]["OR15H" if side > 0 else "OR15L"]
        rank = state["PMRangeRank20"]
        if i < 35 and rank and float(rank) <= .25 and side*(bars[i+1]["Close"]-level) > 0:
            add(i+1, "OpeningRange", side, True)

    first = False
    direction = 0
    touched = clear = False
    for i, b in enumerate(bars[:36]):
        spread = b["EMA9"]-b["EMA21"]
        slope = b["EMA21_15m"]-b["previous15"]
        side = (1 if spread > 0 else -1) if spread*slope > 0 else 0
        if side != direction:
            touched = clear = False
            direction = side
        if not side:
            continue
        if side*(extreme(i, -side)-b["EMA21"]) > 0:
            clear |= touched
        elif side*(b["Close"]-b["EMA21"]) > 0:
            if not first:
                add(i, "Trend", side)
                first = True
            if touched and clear:
                add(i, "Trend", side, True)
                break
            touched = True
    return sorted(out, key=lambda e: (e[0], FAMILIES.index(e[1])))


def load_inputs(study, archive):
    calendar = {r["TradingDate"]:r["Contract"] for r in read(study,"coverage")
                if r["Coverage"] == "COMPLETE"}
    states = {r["Date"]:r for r in read(study,"at_ny_open")}
    if list(states) != sorted(calendar):
        raise ValueError("State dates do not match eligible dates")
    events, groups = defaultdict(dict), defaultdict(list)
    for r in read(study,"events"):
        stamp = datetime.fromisoformat(r["AsOfET"])
        i = (stamp.hour*60+stamp.minute-570)//5-1
        if calendar[r["Date"]] != r["Contract"] or not 0 <= i < 36:
            raise ValueError("Bad event")
        events[r["Date"]][r["Event"]] = (i,int(r["Direction"]))
    cols = "Open High Low Close EMA9 EMA21 EMA21_15m VWAP OR15H OR15L".split()
    with gzip.open(study/"five_minute.csv.gz","rt",encoding="utf8") as f:
        for r in csv.DictReader(f):
            d = r["Date"]
            if r["Contract"] != calendar[d]:
                raise ValueError("Unexpected contract")
            j = len(groups[d])
            if datetime.fromisoformat(r["AsOfET"]) != datetime.fromisoformat(d+" 16:00")-timedelta(minutes=5*(263-j)):
                raise ValueError("Non-contiguous context")
            groups[d].append({k:float(r[k]) if r[k] else None for k in cols})
    minutes = tape(study, archive, calendar)
    candidates = {}
    for d in calendar:
        b = groups[d]
        if len(b) != 264 or states[d]["Contract"] != calendar[d]:
            raise ValueError(d)
        for i in range(186,264):
            b[i]["previous15"] = b[i-3]["EMA21_15m"]
            m = minutes[d][(i-186)*5:(i-185)*5]
            if (m[0][0],max(x[1] for x in m),min(x[2] for x in m),m[-1][3]) != tuple(
                    b[i][k] for k in ("Open","High","Low","Close")):
                raise ValueError("Price mismatch "+d)
        candidates[d] = signals(b[186:], states[d], events[d])
    return calendar, minutes, candidates


def race(bars, start, side, stop, target_first=False):
    """Signed price excursions in points. Exit bar path is bounded, never inferred."""
    entry = bars[start][0]
    target = 2*stop
    peak = worst = trough = 0.
    for j in range(start, start+60):
        o, h, l, c, _ = bars[j]
        opening = side*(o-entry)
        high, low = ((h-entry,l-entry) if side == 1 else (entry-l,entry-h))
        hit_stop, hit_target = low <= -stop, high >= target+.25
        ambiguous = hit_stop and hit_target and -stop < opening < target+.25
        if opening <= -stop:
            result = high = low = opening
            reason = "GapStop"
        elif opening >= target+.25:
            result = high = low = target
            reason = "GapTarget"
        elif hit_stop and not (target_first and ambiguous):
            result = low = -stop
            high = min(target, high)
            reason = "Stop"
        elif hit_target:
            result = high = target
            low = max(low, -stop)
            reason = "Target"
        else:
            result, reason = side*(c-entry), "Time"
        # Allow a touch without penetration before a later target fill.
        before_low = max(peak, high)
        worst = max(worst, before_low-low)
        trough = min(trough, low)
        peak = max(peak, high)
        if hit_target or hit_stop or j == start+59:
            return dict(Start=start, End=j+1, Side=side, Entry=entry, Exit=entry+side*result,
                        Reason=reason, Ambiguous=ambiguous, Gross=result*50,
                        Peak=peak*50, Low=trough*50, WithinDD=worst*50)


def schedule(events, minutes, trial, stop, target_first=False):
    if trial == "Cash":
        return []
    if trial == "Long":
        events = [(2,"Long",1,"Long")]
    else:
        policy, name = trial.split(".")
        events = [e for e in events if e[3] == policy and name in ("Pool",e[1])]
    trades = []
    wins = losses = busy = 0
    for i, family, side, _ in events:
        start = 5*(i+1)
        if start < busy:
            continue
        trade = race(minutes, start, side, stop, target_first)
        trades.append(dict(Family=family, **trade))
        busy = trade["End"]
        wins += trade["Gross"] > 0
        losses += trade["Gross"] < 0
        if wins == 2 or losses == 2 or len(trades) == 3:
            break
    return trades


def metrics(trades, cost=30):
    equity = peak = dd = 0.
    breach = ""
    for t in trades:
        dd = max(dd, peak-equity-t["Low"], t["WithinDD"])
        peak = max(peak, equity+t["Peak"])
        equity += t["Gross"]-cost
        dd = max(dd, peak-equity)
        if dd >= 2000 and not breach:
            breach = t["Date"]
    return dict(N=len(trades), Net=equity, DD=dd, FirstTouch=breach,
                Ambiguous=sum(t["Ambiguous"] for t in trades))


def forecast(study, out):
    states = {r["Date"]:r for r in read(study,"at_ny_open")}
    labels = read(study,"day_labels")
    history, matrix, predictions = [], [], []
    for row in labels:
        d = row["Date"]
        if len(history) >= 20:
            s = states[d]
            matrix.append((d, statistics.median(h[0] for h in history[-20:]),
                           float(s["AsiaRange"]),float(s["LondonRange"]),
                           statistics.median(h[1] for h in history[-20:]),float(row["First2hRange"])))
        history.append((float(row["NYRange"]),float(row["First2hRange"])))
    X = np.array([[1,*r[1:4]] for r in matrix])
    y = np.array([r[-1] for r in matrix])
    last = None
    for i, (d, *rest) in enumerate(matrix):
        if d < "2025":
            continue
        quarter = d[:4]+"Q"+str((int(d[5:7])-1)//3+1)
        if quarter != last:
            last = quarter
            fit_end = i-1
            fits = [np.linalg.lstsq(X[:fit_end,:n],y[:fit_end],rcond=None)[0] for n in (2,3,4)]
        predictions.append(dict(Date=d, Quarter=quarter, LastFit=matrix[fit_end-1][0],
                                Actual=y[i], Median=rest[-2],
                                **{k:float(X[i,:len(b)]@b)
                                   for k,b in zip(("Recent","AddAsia","AddLondon"),fits)}))
    save_rectangular(out/"forecasts.csv",predictions)
    scores = []
    for q in sorted({r["Quarter"] for r in predictions})+["All"]:
        sample = [r for r in predictions if q in ("All", r["Quarter"])]
        scores.append(dict(Quarter=q,N=len(sample), **{
            k:statistics.mean(abs(r["Actual"]-r[k]) for r in sample)
            for k in ("Median","Recent","AddAsia","AddLondon")}))
    save_rectangular(out/"forecast_mae.csv",scores)


def weekly(calendar, ledgers):
    """Paired same-week bootstrap. 99% intervals give a Bonferroni 5% family error budget."""
    weeks = defaultdict(lambda: np.zeros((len(FAMILIES),2)))
    for day in calendar:
        weeks[date.fromisoformat(day).isocalendar()[:2]]
    for i, family in enumerate(FAMILIES):
        for j, policy in enumerate(POLICIES):
            for trade in ledgers[policy+"."+family]:
                weeks[date.fromisoformat(trade["Date"]).isocalendar()[:2]][i,j] += trade["Gross"]-30
    diffs = np.diff(np.stack(list(weeks.values())),axis=2)[:,:,0]
    n = len(weeks)
    rng = np.random.default_rng(812)
    samples = rng.multinomial(n, np.full(n,1/n), size=20000) @ diffs
    lower,upper = np.percentile(samples,[.5,99.5],axis=0)
    return [dict(Family=f,Weeks=n,ConfirmedMinusBase=diffs[:,i].sum(),
                 Low99=lower[i],High99=upper[i]) for i,f in enumerate(FAMILIES)]


def run(study, archive, out):
    out.mkdir(parents=True, exist_ok=False)
    calendar, minutes, candidates = load_inputs(study, archive)
    audit = []
    for d, events in candidates.items():
        for version in POLICIES:
            for family in FAMILIES:
                hit = next((e for e in events if e[1] == family and e[3] == version),None)
                audit.append(dict(Date=d,Contract=calendar[d],Family=family,Version=version,
                                  TriggerET=(datetime.fromisoformat(d+" 09:30")+
                                             timedelta(minutes=5*(hit[0]+1))).strftime("%H:%M") if hit else "",
                                  Direction=hit[2] if hit else 0))
    save_rectangular(out/"signals.csv",audit)
    summaries, executions, folds, rates, windows, ledgers = [], [], [], [], [], {}
    months = sorted({d[:7] for d in calendar})
    for trial in TRIALS:
        for stop in ((5,) if trial=="Cash" else (5,4,6)):
            def simulate(optimistic):
                return [dict(Date=d,Contract=calendar[d],Trial=trial,Stop=stop,**t)
                        for d, e in candidates.items()
                        for t in schedule(e,minutes[d],trial,stop,optimistic)]
            trades = simulate(False)
            executions.extend(trades)
            if stop == 5:
                ledgers[trial] = trades
            key = dict(Trial=trial,Stop=stop)
            counts = []
            for contract in dict.fromkeys(calendar.values()):
                days = list(calendar.values()).count(contract)
                subset = [r for r in trades if r["Contract"] == contract]
                counts.append(20*len(subset)/days)
                rates.append(dict(**key,Contract=contract,Days=days,Per20=counts[-1],**metrics(subset)))
            by_year = {}
            for year in ("2023","2024","2025","2026","2023-24"):
                subset = [r for r in trades if (r["Date"]<"2025" if year=="2023-24"
                                                else r["Date"].startswith(year))]
                by_year[year] = metrics(subset)["Net"]
                folds.append(dict(**key,Period=year,**metrics(subset),StressNet=metrics(subset,55)["Net"]))
            rolling = []
            for i in range(1,len(months)-12):
                first, last = months[i], months[i+11]
                part = metrics([t for t in trades if first<=t["Date"][:7]<=last])
                rolling.append(part["Net"])
                windows.append(dict(**key,From=first,Through=last,**part))
            base = metrics(trades)
            stress = metrics(trades,55)
            median = statistics.median(counts)
            summaries.append(dict(**key,**base,StressNet=stress["Net"],StressDD=stress["DD"],
                                  TargetFirstNet=metrics(simulate(True))["Net"],
                                  Net2024=by_year["2024"],Net2025=by_year["2025"],Net2026=by_year["2026"],
                                  MinRolling=min(rolling),MaxRolling=max(rolling),
                                  MinPer20=min(counts),MedianPer20=median,
                                  ActivityOK=median>0 and min(counts)>=median/2,
                                  IdleMonths=len(set(months[1:-1])-{r["Date"][:7] for r in trades})))
    for name,data in [("trials",summaries),("executions",executions),("periods",folds),
                      ("contracts",rates),("rolling",windows),("paired",weekly(calendar,ledgers))]:
        save_rectangular(out/(name+".csv"),data)
    forecast(study,out)
    hashes = {p.name:digest(p) for p in sorted(study.iterdir()) if p.suffix in (".csv",".gz",".json")}
    hashes.update({archive.name:digest(archive), "script":digest(Path(__file__))})
    (out/"checksums.json").write_text(json.dumps(hashes,indent=2),encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("study",type=Path)
    parser.add_argument("archive",type=Path)
    parser.add_argument("out",type=Path)
    args = parser.parse_args()
    run(args.study,args.archive,args.out)

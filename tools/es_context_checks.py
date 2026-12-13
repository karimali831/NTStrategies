"""Diagnostic rerun agreement, cost sensitivity, and influence of individual contracts."""
import argparse
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from es_behaviour import save_rectangular, values
from es_context_trials import metrics, read
from es_session_discovery import read_source


def compare(study, reruns, archive):
    from es_context_trials import tape
    calendar = {r["TradingDate"]:r["Contract"] for r in read(study,"coverage")
                if r["Coverage"] == "COMPLETE"}
    source = tape(study,archive,calendar)
    report = []
    for path in sorted(reruns):
        ds, meta = read_source(path)
        for d, contract in calendar.items():
            if ds["contract"] != contract:
                continue
            start = datetime.fromisoformat(d+" 09:31")
            counts = Counter()
            for i, bar in enumerate(source[d]):
                later = ds["bars"].get(start+timedelta(minutes=i))
                if later is None:
                    counts["Missing"] += 1
                else:
                    other = values(later)
                    counts["DifferentOHLC"] += bar[:4] != other[:4]
                    counts["DifferentVolume"] += bar[4] != other[4]
            report.append(dict(Date=d,Contract=contract,RunId=meta["run_id"],
                               **{k:counts[k] for k in ("Missing","DifferentOHLC","DifferentVolume")}))
    return report


def checks(out):
    ledger = [t for t in read(out,"executions") if t["Stop"]=="5" and t["Trial"].endswith(".Pool")]
    for t in ledger:
        for k in ("Gross","Peak","Low","WithinDD"):
            t[k] = float(t[k])
        t["Ambiguous"] = t["Ambiguous"]=="True"
    costs, influence, paths = [], [], []
    for policy in ("Base.Pool","Confirmed.Pool"):
        trades = [t for t in ledger if t["Trial"]==policy]
        for fee in (0,5,17.5,30,55):
            for y in ("All","2023","2024","2025","2026"):
                sample = [t for t in trades if y=="All" or t["Date"].startswith(y)]
                costs.append(dict(Trial=policy,Cost=fee,Period=y,**metrics(sample,fee)))
        for c in dict.fromkeys(t["Contract"] for t in trades):
            influence.append(dict(Trial=policy,Excluded=c,
                                  **metrics([t for t in trades if t["Contract"] != c])))
        equity = peak = worst = 0
        for t in trades:
            worst = max(worst,peak-equity-t["Low"],t["WithinDD"])
            peak = max(peak,equity+t["Peak"])
            equity += t["Gross"]-30
            worst = max(worst,peak-equity)
            paths.append(dict(Trial=policy,Date=t["Date"],Contract=t["Contract"],
                              Family=t["Family"],Equity=equity,RunningHigh=peak,
                              CurrentDD=peak-equity,MaxDD=worst))
    for name, data in (("costs",costs),("influence",influence),("equity",paths)):
        save_rectangular(out/(name+".csv"),data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("study",type=Path)
    parser.add_argument("archive",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("reruns",nargs="*",type=Path)
    opts = parser.parse_args()
    checks(opts.out)
    if opts.reruns:
        save_rectangular(opts.out/"reruns.csv",compare(opts.study,opts.reruns,opts.archive))

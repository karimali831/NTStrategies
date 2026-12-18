#!/usr/bin/env python3
"""Render actual Overnight Edge research executions offline. No NT UI, no orders."""
import argparse
import csv
from collections import Counter, defaultdict
from datetime import datetime, timedelta
import hashlib
import json
import math
from pathlib import Path
import re
import zipfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

LEVELS=(("PremarketHigh","PMH"),("PremarketLow","PML"),("OvernightHigh","ONH"),
        ("OvernightLow","ONL"),("PriorDayClose","PDC"),("RthOpen","RTH open"))
FIELDS=("Open","High","Low","Close")
BASE_VERSION="1.5.1-pmh-regime-baseline"


def rows(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        yield from csv.DictReader(f)


def dt(s):
    return datetime.fromisoformat(s) if s else None


def num(s):
    try:
        x=float(s)
        return x if math.isfinite(x) else None
    except (TypeError,ValueError):
        return None


def safe(s):
    return re.sub(r"[^a-zA-Z0-9_.-]","_",s)[:100]


def key(r):
    return r["RunId"],r["Instrument"]


def trade_key(r):
    # New IDs never cross runs; legacy fallback must match exactly, not by nearest time.
    rid=r.get("ReviewTradeId")
    if rid:
        return (*key(r),rid)
    if not r.get("EntryExecutionTimeET") or not r.get("ModelTradeOccurrenceToday"):
        return None
    return (*key(r),r["Signal"],r["EntryExecutionTimeET"],r["ModelTradeOccurrenceToday"])


def match(events):
    groups=defaultdict(lambda:{"TradeEntry":[],"TradeExit":[]})
    issues=[]
    for r in events:
        kind=r.get("EventType")
        if kind not in ("TradeEntry","TradeExit"):
            continue
        k=trade_key(r)
        if k is None:
            issues.append({"reason":"missing_trade_identity","row":r})
            continue
        groups[k][kind].append(r)
    pairs=[]
    for k,g in groups.items():
        if len(g["TradeEntry"])!=1 or len(g["TradeExit"])!=1:
            issues.append({"reason":"unmatched_or_ambiguous_trade","key":k,"entry_count":len(g["TradeEntry"]),"exit_count":len(g["TradeExit"])})
            continue
        e,x=g["TradeEntry"][0],g["TradeExit"][0]
        te,tx=dt(e.get("EntryExecutionTimeET")),dt(x.get("EventTime"))
        if (not te or not tx or tx<te or dt(e.get("EventTime"))!=te
            or e.get("Signal")!=x.get("Signal") or e.get("Direction")!=x.get("Direction")
            or e.get("EntryExecutionTimeET")!=x.get("EntryExecutionTimeET")
            or num(e.get("EntryPrice")) is None or num(x.get("ExitPrice")) is None
            or num(x.get("TradeGross")) is None or e.get("Direction") not in ("Long","Short")):
            issues.append({"reason":"inconsistent_entry_exit","key":k})
            continue
        pairs.append((k,e,x))
    return sorted(pairs,key=lambda p:dt(p[1]["EntryExecutionTimeET"])),issues


def bars_for(items):
    out={}
    for r in items:
        t=dt(r.get("BarEndET"))
        p=tuple(num(r.get(f)) for f in FIELDS)
        if t is None or any(x is None for x in p) or p[1]<max(p[0],p[3],p[2]) or p[2]>min(p[0],p[3]):
            raise ValueError("invalid bar timestamp/OHLC")
        prev=out.get(t)
        if prev is not None and any(num(prev.get(f))!=v for f,v in zip(FIELDS,p)):
            raise ValueError("conflicting duplicate bar at "+str(t))
        out.setdefault(t,r)
    return sorted(out.items())


def aggregate15(bars):
    """Only complete 15-minute bars from exactly three adjacent end-stamped 5m bars."""
    buckets=defaultdict(list)
    for t,r in bars:
        end=t.replace(second=0,microsecond=0)
        end+=timedelta(minutes=(-end.minute)%15)
        buckets[end].append((t,r))
    out=[]
    for t,b in sorted(buckets.items()):
        if [s for s,r in b]!=[t-timedelta(minutes=10),t-timedelta(minutes=5),t]:
            continue
        r={"Open":b[0][1]["Open"],"Close":b[-1][1]["Close"],
           "High":max(num(z["High"]) for s,z in b),"Low":min(num(z["Low"]) for s,z in b)}
        out.append((t,r))
    return out


def bracket(e):
    p=num(e.get("EntryPrice"))
    d=1 if e.get("Direction")=="Long" else -1
    st,tg=num(e.get("AbsoluteStopPrice")),num(e.get("AbsoluteTargetPrice"))
    if st is not None and tg is not None:
        return st,tg,"recorded absolute plan"
    s,t=num(e.get("PlannedStopTicks")),num(e.get("PlannedTargetTicks"))
    if p is None or s is None or t is None or s<=0 or t<=0:
        return None,None,"unavailable"
    return p-d*s*.25,p+d*t*.25,"fill-relative plan (ES)"


def select(bars,left,right):
    return [(t,r) for t,r in bars if left<=t<=right]


def panel(ax,bars,width,left,right,e,x,entry_only,stop,target,levels):
    te=dt(e["EntryExecutionTimeET"]);p=num(e["EntryPrice"])
    ax.set_xlim(mdates.date2num(left),mdates.date2num(right))
    if not bars:
        ax.text(.5,.5,"No completed bars in this window",transform=ax.transAxes,ha="center")
    else:
        for t,r in bars:
            o,h,l,c=(num(r[f]) for f in FIELDS)
            z=mdates.date2num(t-timedelta(minutes=width/2))
            col="#16856b" if c>=o else "#c44e58"
            ax.vlines(z,l,h,color=col,lw=.8)
            ax.add_patch(Rectangle((z-width*.34/1440,min(o,c)),width*.68/1440,max(abs(c-o),.025),color=col,lw=0))
        ax.autoscale_view(scalex=False)
    # Limit unrelated reference levels to the visible price range, but always show the bracket.
    vals=[p]+[num(r[f]) for _,r in bars for f in ("High","Low")]
    if not entry_only:
        vals.append(num(x["ExitPrice"]))
    vals.extend(z for z in (stop,target) if z is not None)
    low,high=min(vals),max(vals)
    pad=max(.75,(high-low)*.08)
    for field,label in LEVELS:
        y=num(levels.get(field))
        if y is not None and low-pad<=y<=high+pad:
            ax.axhline(y,color="#817d99",ls=":",lw=.8)
            ax.text(.995,y,label,transform=ax.get_yaxis_transform(),ha="right",va="bottom",fontsize=7,color="#676277")
    ax.set_ylim(low-pad,high+pad)
    for price,label,color in ((stop,"Planned stop","#c44e58"),(target,"Planned target","#16856b")):
        if price is not None:
            ax.hlines(price,te,right,color=color,ls="--",lw=1)
            ax.text(.995,price,label,transform=ax.get_yaxis_transform(),ha="right",va="bottom",fontsize=7,color=color)
    signal=dt(e.get("SignalBarEndET"))
    if signal and left<=signal<=right:
        ax.axvline(signal,ls=":",lw=.9,color="#666")
    ax.scatter([te],[p],marker="^" if e["Direction"]=="Long" else "v",color="#1c5d9a",s=65,zorder=9,label="Actual entry")
    if not entry_only:
        tx=dt(x["EventTime"])
        ax.axvspan(te,tx,alpha=.05,color="#1c5d9a")
        ax.scatter([tx],[num(x["ExitPrice"])],marker="X",color="#202b38",s=65,zorder=9,label="Actual exit")
        ax.axvline(tx,color="#202b38",alpha=.4,lw=.8)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%m-%d %H:%M"))
    ax.grid(alpha=.14,ls=":")
    ax.yaxis.tick_right()
    ax.legend(loc="upper left",fontsize=7,frameon=False)


def render(path,e,x,b1,b5,b15,entry_only):
    te=dt(e["EntryExecutionTimeET"]);tx=dt(x["EventTime"])
    sig=dt(e.get("SignalBarEndET")) or te
    sig=min(sig,te)
    ctx=dt(e.get("Context5mBarEndET"))
    # If missing authoritative 5m timestamp, use strictly completed prior 5m bars.
    cutoff=min(sig,ctx) if ctx else sig-timedelta(microseconds=1)
    st,tg,source=bracket(e)
    right=te+timedelta(minutes=2) if entry_only else tx+timedelta(minutes=30)
    fig,axs=plt.subplots(3,1,figsize=(15,10),dpi=115,constrained_layout=True)
    try:
        for ax,series,width,minutes,name in zip(axs,(b15,b5,b1),(15,5,1),(480,120,30),("15m broader context","5m setup","1m execution")):
            left=te-timedelta(minutes=minutes)
            end=(sig if width==1 else cutoff) if entry_only else right
            subset=select(series,left,end)
            panel(ax,subset,width,left,right,e,x,entry_only,st,tg,e)
            ax.set_title(name,loc="left",fontsize=10,weight="bold")
        title=f'{e["Instrument"]} | {e["Signal"]} | {e["Direction"]} | {te:%Y-%m-%d %H:%M:%S} ET'
        if entry_only:
            sub="ENTRY-ONLY: completed bars at signal + actual entry fill; no outcome"
        else:
            sub=f'REVIEW: {x.get("ExitName","")} | recorded gross USD {num(x["TradeGross"]):+.2f} | after-exit context (hindsight)'
        fig.suptitle(title+"\n"+sub,fontsize=13,weight="bold")
        fig.text(.01,.002,"Reconstructed NT exported OHLC, end-stamped ET. No intrabar path implied. Bracket: "+source+"; not confirmed working-order prices.",fontsize=8)
        fig.savefig(path,facecolor="white")
    finally:
        plt.close(fig)


def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1<<20),b""):
            h.update(chunk)
    return h.hexdigest()


def excursion_summary(index):
    """Observed single-contract trade excursions; never turn MFE into a fill."""
    usable=[x for x in index if x.get("ExcursionQuality")=="ObservedLastTicks"
            and num(x.get("ObservedMfeTicks")) is not None and num(x.get("ObservedMaeTicks")) is not None
            and num(x.get("EntryFilledQuantity"))==1]
    def stop(r):
        return "stop loss" in (r.get("ExitName") or "").lower()
    stops=[x for x in usable if stop(x)]
    winners=[x for x in usable if num(x.get("TradeGross")) is not None and num(x["TradeGross"])>0]
    table=[]
    for threshold in (8,12,16,20,24,28,32,36):
        def touches(x):
            for part in (x.get("BreakEvenPath") or "").split(";"):
                fields=part.split("|")
                if len(fields)==5 and fields[0]==str(threshold):
                    return bool(fields[1]),bool(fields[2])
            return False,False
        reached=[x for x in stops if num(x["ObservedMfeTicks"])>=threshold]
        table.append({"trigger_ticks":threshold,"trigger_gross_usd_one_es":threshold*12.5,
                      "stop_losses_mfe_at_least_trigger":len(reached),
                      "stop_losses_trigger_then_return":sum(all(touches(x)) for x in stops),
                      "winners_trigger_then_return":sum(all(touches(x)) for x in winners),
                      "all_trigger_then_return":sum(all(touches(x)) for x in usable)})
    return {"matched_trades":len(index),"usable_observed_paths":len(usable),
            "excluded_or_legacy":len(index)-len(usable),"stop_losses":len(stops),
            "gross_winners":len(winners),"thresholds":table,
            "notes":["MFE/MAE are observed Last-price excursions plus actual exit fill, not guaranteed full tick coverage.",
                     "Return requires a later timestamp after an observed trigger; actual exit fill can establish return, not activation.",
                     "Gross winners and stop losses counted separately. No counterfactual order fill, net PnL or portfolio simulation.",
                     "Excludes non-single-contract trades, no interior ticks, suspected >60s gaps or timestamp regression. Equal-entry timestamps intentionally excluded."]}


def run(input_dir,output_dir,run_ids=None,limit=0):
    # Separate all instances and contracts by exact identity. Never merge replay reruns.
    events=defaultdict(list); bars=defaultdict(list); contexts=defaultdict(list)
    source_files=defaultdict(set)
    for prefix,target in (("research",events),("bars",bars),("context",contexts)):
        for path in sorted(input_dir.glob("overnight_edge_"+prefix+"_*.csv")):
            for r in rows(path):
                if not r.get("RunId") or not r.get("Instrument"):
                    continue
                if run_ids and r["RunId"] not in run_ids:
                    continue
                k=key(r);target[k].append(r);source_files[k].add(path)
    if not events:
        raise ValueError("No research events. Enable Research Telemetry and Session Export during replay.")
    # Include zero-trade sessions and raw regime/portfolio diagnostics in the output.
    for prefix in ("sessions","pmh_regime","portfolio_drawdown","shadow"):
        for path in sorted(input_dir.glob("overnight_edge_"+prefix+"_*.csv")):
            for r in rows(path):
                if r.get("RunId") and r.get("Instrument") and key(r) in source_files:
                    source_files[key(r)].add(path)
    output_dir.mkdir(parents=True,exist_ok=True)
    outputs=[]
    for k in sorted(set(events)|set(bars)|set(contexts)):
        rid,instrument=k
        if not instrument.startswith("ES "):
            raise ValueError("ES-only trade review: "+instrument)
        dest=output_dir/(safe(instrument)+"_"+safe(rid))
        dest.mkdir(exist_ok=False)
        chartdir=dest/"charts";chartdir.mkdir()
        er=events[k]
        pairs,issues=match(er)
        b1=bars_for(bars[k]);b5=bars_for(contexts[k]);b15=aggregate15(b5)
        index=[];rendered=0
        for identity,e,x in pairs:
            tid=hashlib.sha256(json.dumps(identity).encode()).hexdigest()[:20]
            te,tx=dt(e["EntryExecutionTimeET"]),dt(x["EventTime"])
            st,tg,source=bracket(e)
            qty=num(x.get("EntryFilledQuantity"))
            gross=num(x["TradeGross"])
            expected=(num(x["ExitPrice"])-num(e["EntryPrice"]))*(1 if e["Direction"]=="Long" else -1)*50
            warnings=[]
            if qty!=1:
                warnings.append("quantity_not_verified_as_one")
            if abs(expected-gross)>.005:
                warnings.append("single_ES_gross_mismatch")
            if not e.get("ReviewTradeId"):
                warnings.append("legacy_identity")
            if st is None or tg is None:
                warnings.append("bracket_unavailable")
            if not b1 or not b5:
                warnings.append("missing_bar_export")
            if not select(b1,te-timedelta(minutes=30),te) or not select(b1,tx,tx+timedelta(minutes=30)):
                warnings.append("incomplete_entry_or_post_exit_window")
            record=dict(x)
            record.update({"TradeReviewId":tid,"EntryEventState":e.get("ProcessingState"),"ExitEventState":x.get("ProcessingState"),
                           "PlannedStopPrice":st,"PlannedTargetPrice":tg,"BracketSource":source,
                           "SingleESGrossCheck":expected,"ReviewWarnings":";".join(warnings),
                           "EntryImage":"","ReviewImage":""})
            if not limit or rendered<limit:
                p1=chartdir/(tid+"_entry.png");p2=chartdir/(tid+"_review.png")
                render(p1,e,x,b1,b5,b15,True);render(p2,e,x,b1,b5,b15,False)
                record["EntryImage"]=p1.relative_to(dest).as_posix()
                record["ReviewImage"]=p2.relative_to(dest).as_posix()
                rendered+=1
            index.append(record)
        cols=list(dict.fromkeys(c for r in index for c in r))
        if not cols:
            cols=["TradeReviewId","EntryImage","ReviewImage"]
        with (dest/"trade_index.csv").open("w",encoding="utf-8",newline="") as f:
            w=csv.DictWriter(f,fieldnames=cols);w.writeheader();w.writerows(index)
        candidates=Counter((r.get("Signal"),r.get("Qualified"),r.get("PortfolioEligible")) for r in er if r.get("EventType")=="Candidate")
        summary={"schema":"overnight-edge-trade-review-v1","run_id":rid,"instrument":instrument,
                 "versions":sorted({r.get("StrategyVersion","") for r in er}),
                 "entry_rows":sum(r.get("EventType")=="TradeEntry" for r in er),
                 "exit_rows":sum(r.get("EventType")=="TradeExit" for r in er),
                 "matched_completed_trades":len(pairs),"rendered_trades":rendered,"images":2*rendered,
                 "render_limit":limit,"all_matched_trades_rendered":rendered==len(pairs),"issues":issues,
                 "minute_bars":len(b1),"five_minute_bars":len(b5),"fifteen_minute_bars":len(b15),
                 "candidate_counts":[{"signal":s,"qualified":q,"portfolio_eligible":p,"count":n} for (s,q,p),n in sorted(candidates.items(),key=lambda v:str(v[0]))],
                 "matched_trade_gross_sum":sum(num(x["TradeGross"]) for _,e,x in pairs),
                 "excursion_analysis":excursion_summary(index),
                 "warnings":dict(Counter(w for r in index for w in r["ReviewWarnings"].split(";") if w)),
                 "source_files":[{"name":p.name,"sha256":sha(p)} for p in sorted(source_files[k])],
                 "notes":["Per-instance exports, not a deduplicated portfolio or certified account path.",
                          "Actual fills from strategy telemetry, planned brackets only. No inferred MAE/MFE from partial candles; use NT trade export/ticks.",
                          "Entry-only panels omit post-signal candles and use entry snapshots, not outcome-level prices.",
                          "Both Historical and Realtime events preserved and labeled; reconcile against NT export to identify actual replay executions.",
                          "No net PnL or continuous trailing DD claim; commission and true order prices require separate execution evidence."]}
        (dest/"review_summary.json").write_text(json.dumps(summary,indent=2,allow_nan=False),encoding="utf-8")
        archive=output_dir/(dest.name+".zip")
        with zipfile.ZipFile(archive,"x",compression=zipfile.ZIP_DEFLATED) as z:
            for p in sorted(dest.rglob("*")):
                if p.is_file(): z.write(p,p.relative_to(dest).as_posix())
            for p in sorted(source_files[k]):
                z.write(p,"raw/"+p.name)
        outputs.append(archive)
        print(f"{instrument} {rid}: {rendered}/{len(pairs)} trades, {len(issues)} pairing issues. Upload {archive}",flush=True)
    return outputs


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    p.add_argument("--run-id",action="append");p.add_argument("--limit",type=int,default=0,help="Smoke-test chart limit per run; 0 all.")
    a=p.parse_args()
    if a.limit<0: p.error("--limit must be nonnegative")
    run(a.input,a.output,a.run_id,a.limit)

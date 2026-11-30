"""Final bounded development family: one clock-anchored ES opportunity per session."""
import argparse
from collections import Counter
from datetime import date, datetime, time as clock
from itertools import product
import json
from pathlib import Path
import subprocess
import time
import uuid
from zoneinfo import ZoneInfo

import numpy as np
import pyarrow.parquet as pq
from numba import njit

from discovery_v1 import Account, CONTRACTS, digest, SECOND
from outcome_batch import STATUS, MINUTE, session_bounds
from audit_store import NY, REVIEW_DATES, CUTOFF, window_ns

ANCHORS=(("london_0805",8,5,"Europe/London"),("cash_0935",9,35,"America/New_York"),
         ("cash_1300",13,0,"America/New_York"))
DIRECTIONS=("long","short","follow_1h","fade_1h")
EXITS=((16,32,3600),(24,48,7200))
RULES=list(product(range(len(ANCHORS)),DIRECTIONS,range(len(EXITS))))
FIELDS=("exit_ns","net_pnl_cents","mfe_net_cents","mae_net_cents","max_drawdown_cents")


@njit(cache=True)
def path_label(ts,px,decision,segment_end,d,stop,target,horizon,slip):
    """Reference economics with path-aware censoring. No tick after first gap.
    Entry within five seconds; time exit at first observed tick at/after deadline.
    Known scheduled close is checked by caller. Segment end may be unknown ex ante.
    """
    deadline=decision+horizon*SECOND
    i=np.searchsorted(ts,decision,side="right")
    if i>=len(ts) or ts[i]>=segment_end:
        return (7,-1,0,0,0,0)
    if i==0 or ts[i]-ts[i-1]>60*SECOND:
        return (6,-1,0,0,0,0)
    if ts[i]>decision+5*SECOND:
        return (0,-1,0,0,0,0)
    entry=int(px[i])+d*slip
    peak=trough=dd=0
    for j in range(i,len(ts)):
        if ts[j]>=segment_end:
            return (5,-1,0,0,0,0)
        if j>i and ts[j]-ts[j-1]>60*SECOND:
            return (6,-1,0,0,0,0)
        exit_px=int(px[j])-d*slip
        pnl=d*(exit_px-entry)*1250-500
        peak=max(peak,pnl)
        trough=min(trough,pnl)
        dd=max(dd,peak-pnl)
        move=d*(int(px[j])-entry)
        code=0
        if peak-pnl>=200000:
            code=4
        elif move<=-stop:
            code=1
        elif move>=target:
            code=2
        elif ts[j]>=deadline:
            code=3
        if code:
            return (code,j,pnl,peak,trough,dd)
    return (7,-1,0,0,0,0)


def anchor_ns(day,anchor):
    _,h,m,zone=ANCHORS[anchor]
    return int(datetime.combine(date.fromisoformat(day),clock(h,m),
                                ZoneInfo(zone)).timestamp())*SECOND


def prior_direction(ts,px,t):
    """Direction of 60m close-to-close move; require 61 occupied minutes.
    Strictly pre-decision prints only. None means missing context, zero is flat.
    """
    grid=np.arange(t-61*MINUTE,t+1,MINUTE,dtype=np.int64)
    idx=np.searchsorted(ts,grid,side="left")
    if np.any(np.diff(idx)==0):
        return None
    a,b=int(idx[1]-1),int(idx[-1]-1)
    if np.any(np.diff(ts[int(idx[0]):int(idx[-1])])>60*SECOND):
        return None
    return int(np.sign(int(px[b])-int(px[a])))


def direction(mode,trend):
    if mode=="long":
        return 1
    if mode=="short":
        return -1
    return trend if mode=="follow_1h" else -trend


def describe(rule):
    a,m,e=rule
    s,g,h=EXITS[e]
    return {"anchor":ANCHORS[a][0],"direction":m,"stop_ticks":s,
            "target_ticks":g,"horizon_seconds":h}


def make_row(ts,px,t,end,d,e):
    s,g,h=EXITS[e]
    status=[]
    vals={k:[] for k in FIELDS}
    for slip in (1,2):
        code,j,p,mfe,mae,dd=path_label(ts,px,t,end,d,s,g,h,slip)
        status.append(STATUS[code])
        for k,v in zip(FIELDS,(int(ts[j]) if j>=0 else 0,p,mfe,mae,dd)):
            vals[k].append(v)
    return {"ts":t,"status":status,**vals}


def build(source,audit,root,rules):
    contract=source["contract"]
    path=root/(contract.replace(" ","_")+".parquet")
    if (audit["contract"]!=contract or audit["status"]!="READBACK_MATCHED_MANIFEST" or
        digest(path)!=source["parquet_sha256"] or audit["parquet_sha256"]!=source["parquet_sha256"]):
        raise ValueError("source audit mismatch")
    start,end=window_ns(source["window_start_utc"]),window_ns(source["window_end_exclusive_utc"])
    if not start<end<=CUTOFF:
        raise ValueError("invalid discovery window")
    rows={r:[] for r in rules}
    skipped=Counter()
    for day,count in sorted(audit["session_records"].items()):
        lo,hi=session_bounds(day)
        if day in REVIEW_DATES or lo<start or hi>end:
            skipped["excluded_session"]+=1
            continue
        tab=pq.read_table(path,columns=["timestamp_ns","last_ticks"],
                          filters=[("timestamp_ns",">=",lo),("timestamp_ns","<",hi)])
        ts,px=[tab[k].to_numpy() for k in ("timestamp_ns","last_ticks")]
        if len(ts)!=count or not len(ts):
            raise ValueError("session count mismatch")
        empty=np.flatnonzero(np.bincount(((ts-lo)//MINUTE).astype(np.int64),
                              minlength=(hi-lo)//MINUTE)==0)
        for a in sorted({r[0] for r in rules}):
            t=anchor_ns(day,a)
            if t-61*MINUTE<lo or t>=hi:
                raise ValueError("anchor outside session")
            trend=prior_direction(ts,px,t)
            if trend is None:
                skipped[ANCHORS[a][0]+"_missing_context"]+=1
                continue
            j=np.searchsorted(empty,(t-lo)//MINUTE)
            boundary=int(lo+empty[j]*MINUTE) if j<len(empty) else hi
            cache={}
            for r in rules:
                if r[0]!=a:
                    continue
                _,m,e=r
                d=direction(m,trend)
                if not d:
                    continue
                if t+(EXITS[e][2]+60)*SECOND>=hi:
                    raise ValueError("scheduled horizon crosses close")
                if (d,e) not in cache:
                    cache[d,e]=make_row(ts,px,t,boundary,d,e)
                rows[r].append(cache[d,e])
    views={}
    for r,rr in rows.items():
        views[r]={"contract":contract,"ts":np.array([x["ts"] for x in rr],dtype=np.int64),
                  "status":np.array([x["status"] for x in rr],dtype="U24").reshape(-1,2),
                  **{k:np.array([x[k] for x in rr],dtype=np.int64).reshape(-1,2) for k in FIELDS}}
    return views,{"contract":contract,"skipped":dict(skipped),
                  "attempts_by_rule":[{"rule":describe(r),"attempts":len(rows[r])} for r in rules]}


def summarize(views,rule):
    books={1:Account(),2:Account()}
    for v in views:
        d=v[rule]
        for slip,b in books.items():
            b.run_fold(d,np.zeros(len(d["ts"]),dtype=int),slip)
    return {"baseline":books[1].report(),"stress":books[2].report()}


def gate(result,min_trades):
    b,s=result["baseline"],result["stress"]
    return bool(b["full_path_certifiable_in_proxy"] and s["full_path_certifiable_in_proxy"] and
        b["observed_shadow_max_dd_cents"]<=150000 and s["observed_shadow_max_dd_cents"]<200000 and
        all(r["counts"].get("closed",0)>=min_trades and r["observed_shadow_net_cents"]>0 and
            all(f["closed"]>=10 for f in r["folds"]) and
            sum(f["observed_shadow_net_cents"]>0 for f in r["folds"])>=(2*len(r["folds"])+2)//3
            for r in (b,s)))


def choose_rule(results):
    eligible=[]
    for r,z in results.items():
        a,m,e=r
        z["passes_risk_sample_screen"]=gate(z,60)
        z["beats_clock_controls"]=True
        if m in ("follow_1h","fade_1h"):
            z["beats_clock_controls"]=(z["stress"]["observed_shadow_net_cents"]>
                max(results[(a,k,e)]["stress"]["observed_shadow_net_cents"] for k in ("long","short")))
        if z["passes_risk_sample_screen"] and z["beats_clock_controls"]:
            eligible.append(r)
    return max(eligible,key=lambda r:results[r]["stress"]["observed_shadow_net_cents"],default=None)


def run(manifest_path,audit_path,v6_path,output_dir):
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    audit=json.loads(audit_path.read_text(encoding="utf-8"))
    v6=json.loads(v6_path.read_text(encoding="utf-8"))
    mh=digest(manifest_path)
    ah=digest(audit_path)
    if (manifest.get("schema")!="edgelab-tick-store-v1" or not manifest.get("training_only") or
        manifest.get("quote_features_allowed") or manifest.get("discovery_enabled") or
        audit.get("schema")!="edgelab-store-audit-v1" or audit.get("status")!="READBACK_MATCHED_CALENDAR_REVIEW_REQUIRED" or
        audit.get("quote_features_allowed") or audit.get("manifest_sha256")!=mh or
        [s["contract"] for s in manifest["sources"]]!=CONTRACTS or
        [s["contract"] for s in audit["sources"]]!=CONTRACTS or
        v6.get("schema")!="edgelab-response-discovery-v6" or v6.get("manifest_sha256")!=mh or
        v6.get("audit_sha256")!=ah or v6.get("selected") is not None or
        v6.get("confirmation_contracts_evaluated")!=[] or v6.get("reserved_contract_not_evaluated")!="ES 09-25" or
        len(v6["training_rules"])!=72 or any(r["training"]["eligible_signal_screen"] for r in v6["training_rules"])):
        raise ValueError("matched audited basket and failed v6 required")
    begin=time.perf_counter()
    train=[]
    diag=[]
    for s,a in zip(manifest["sources"][:3],audit["sources"][:3],strict=True):
        v,r=build(s,a,manifest_path.parent,RULES)
        train.append(v)
        diag.append(r)
        print("Training sessions:",s["contract"],flush=True)
    results={r:summarize(train,r) for r in RULES}
    chosen=choose_rule(results)
    confirmation=None
    if chosen is not None:
        a,m,e=chosen
        # Matched unconditional directions are controls only, never alternatives for selection.
        controls=[r for r in ((a,"long",e),(a,"short",e)) if r!=chosen]
        frozen=[chosen]+controls
        test=[]
        for s,v in zip(manifest["sources"][3:7],audit["sources"][3:7],strict=True):
            x,r=build(s,v,manifest_path.parent,frozen)
            test.append(x)
            diag.append(r)
            print("Frozen confirmation:",s["contract"],flush=True)
        z=summarize(test,chosen)
        confirmation={"rule":describe(chosen),"results":z,
                      "passes_development_risk_sample_screen":gate(z,100),
                      "matched_clock_controls":[{"rule":describe(r),**summarize(test,r)} for r in controls]}
    out={"schema":"edgelab-session-discovery-v7","status":"FINAL_BOUNDED_DEVELOPMENT_FAMILY_NO_PROMOTION",
         "revision":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
         "manifest_sha256":mh,"audit_sha256":ah,"v6_sha256":digest(v6_path),
         "reserved_contract_not_evaluated":"ES 09-25","live_trading_enabled":False,
         "budget":{"rules":len(RULES),"maximum_selected":1,"anchors":[list(x) for x in ANCHORS],
                   "directions":list(DIRECTIONS),"exits":[list(x) for x in EXITS]},
         "diagnostics":diag,"training_rules":[{"rule":describe(r),**z} for r,z in results.items()],
         "selected":describe(chosen) if chosen is not None else None,"confirmation":confirmation,
         "elapsed_seconds":round(time.perf_counter()-begin,3),
         "notes":["One scheduled opportunity per session per rule; no future-data entry filtering.",
                  "Matched clock controls share the same causal 61 occupied-minute context; zero trend abstains only for conditional modes.",
                  "Path-aware exits before a later gap are retained; gaps on open paths censor. No fictional fills.",
                  "Time exit first tick at/after horizon, with >60s gaps censored; entry wait five seconds. Scheduled close buffer 60s.",
                  "One ES, 5 USD round-trip fee, 1/2 adverse ticks each side, target market trigger. Last-only proxy.",
                  "Shared-account DD across contracts; breach/censor invalidates path, subsequent shadow not valid account PnL.",
                  "Training: >=60 closed each cost, >=10 per contract, >=2/3 positive contracts each cost, positive net, valid paths, baseline DD <=1500/stress <2000.",
                  "Conditional rules must beat both same-clock same-exit unconditional controls on training stress shadow total.",
                  "Select at most one by stressed net on first three contracts; freeze for four reused development contracts, no test tuning.",
                  "Confirmation gate uses 100 closed; annual target not established. No statistical significance or independent confirmation claimed.",
                  "This completes the predeclared research-family budget; checkpoint required before more search."]}
    output_dir.mkdir(parents=True,exist_ok=True)
    dest=output_dir/("edgelab-session-v7-"+uuid.uuid4().hex[:12]+".json")
    with dest.open("x",encoding="utf-8") as f:
        json.dump(out,f,indent=2,allow_nan=False)
    print("Session discovery report:",dest)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("manifest","audit","v6-report","output-dir"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    run(a.manifest,a.audit,a.v6_report,a.output_dir)


if __name__=="__main__":
    main()

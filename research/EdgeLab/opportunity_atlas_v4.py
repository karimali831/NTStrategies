"""Atlas v4: matched execution experiment using frozen v2.1 entries and v3 median range.
Development only. No orders, reserve access, parameter search or promotion.
"""
import argparse
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import subprocess
import time
import uuid
import zipfile

import numpy as np
from numba import njit
from threadpoolctl import threadpool_limits

from discovery_v1 import digest, SECOND
from outcome_batch import MINUTE
from opportunity_atlas import validate_manifest
from opportunity_atlas_v3 import load, predict, CONTRACTS
from volume_clock_v9 import read_sessions

GATE=6.
DELAY=250_000_000
HORIZON=900*SECOND
EMBARGO=1200*SECOND
WAIT=5*SECOND
GAP=60*SECOND
COSTS=(1700,3000,5500)
ALLOWANCE=200000
FIXED=16
MIN_STOP=8
MAX_STOP=16
ARMS=("fixed","statistical","ai","statistical_abstain","ai_abstain")
STATUS=("NO_ENTRY","STOP_MARKET","TARGET_MARKET","TIME_MARKET","CENSORED_GAP","CENSORED_END","CENSORED_EXIT_WAIT")


def bracket(forecast):
    # Deliberately fixed mapping, not calibrated on test profit.
    requested=max(MIN_STOP,int(np.floor(float(forecast)/4+.5)))
    return requested,min(MAX_STOP,requested)


def schedule(ts,score):
    """Common 20-minute embargo regardless of execution or cost.
    Entry delay + entry wait + 15m hold + exit wait < 20 minutes.
    """
    keep=[]
    last=None
    for i,(t,p) in enumerate(zip(ts,score,strict=True)):
        if abs(p)>=GATE and (last is None or int(t)-last>=EMBARGO):
            keep.append(i)
            last=int(t)
    return np.asarray(keep,dtype=np.int64)


@njit(cache=True)
def raw_path(ts,px,t,d,stop):
    """Bracket anchored at raw reference print; market triggers execute at
    first crossing Last (including gap-through). No assumed limit priority.
    Horizon measured from reference entry. Returns raw movement extrema
    INCLUDING reference entry; cents and friction applied separately.
    """
    a=np.searchsorted(ts,t+DELAY,side="right")
    if a==0 or a>=len(ts):
        return 5,0,0,0,0,0,0
    if ts[a]-ts[a-1]>GAP:
        return 4,0,0,0,0,0,0
    if ts[a]>t+DELAY+WAIT:
        return 0,0,0,0,0,0,0
    base=int(px[a])
    deadline=ts[a]+HORIZON
    peak=trough=dd=0
    for j in range(a,len(ts)):
        if j>a and ts[j]-ts[j-1]>GAP:
            return 4,int(ts[a]),0,0,0,0,0
        # Do not credit any stop/target reached after a stale time-exit window.
        if ts[j]>deadline+WAIT:
            return 6,int(ts[a]),0,0,0,0,0
        move=d*(int(px[j])-base)
        peak=max(peak,move)
        trough=min(trough,move)
        dd=max(dd,peak-move)
        code=1 if move<=-stop else (2 if move>=2*stop else (3 if ts[j]>=deadline else 0))
        if code:
            return code,int(ts[a]),int(ts[j]),move,peak,trough,dd
    return 5,int(ts[a]),0,0,0,0,0


class Book:
    """Observed continuous liquidation-equity proxy; no reset at rollovers.
    Cost charged at entry for marking, retained throughout trade.
    First breach/unknown invalidates path; later numbers explicitly shadow.
    """
    def __init__(self,cost):
        self.cost=cost
        self.balance=self.high=self.dd=0
        self.gains=self.losses=0
        self.first_invalid=None
        self.prefix_pnl=self.prefix_trades=0
        self.count=Counter()
        self.folds=[]
        self.last_exit=-1

    def step(self,t,path):
        if t<=self.last_exit:
            raise ValueError("matched schedule overlaps")
        self.count["attempts"]+=1
        code,entry,exit_ns,move,peak,trough,dd=map(int,path)
        self.count[STATUS[code]]+=1
        if code==0:
            return
        if code>=4:
            if self.first_invalid is None:
                self.first_invalid={"decision_ns":int(t),"reason":STATUS[code]}
            return
        self.last_exit=exit_ns
        p=move*1250-self.cost
        # Include flat pre-entry equity as a peak; round-trip costs are reserved
        # from entry, not double counted at exit.
        mfe=max(0,peak*1250-self.cost)
        mae=min(0,trough*1250-self.cost)
        trade_dd=max(self.high-(self.balance+mae),dd*1250,
                     -mae)
        self.dd=max(self.dd,trade_dd)
        if self.first_invalid is None:
            if trade_dd>=ALLOWANCE:
                self.first_invalid={"decision_ns":int(t),"reason":"TRAILING_BREACH_WITHIN_TRADE"}
            else:
                self.prefix_pnl+=p
                self.prefix_trades+=1
        self.high=max(self.high,self.balance+mfe)
        self.balance+=p
        self.count["closed"]+=1
        self.count["wins"]+=int(p>0)
        self.gains+=max(0,p)
        self.losses+=max(0,-p)

    def report(self):
        return {"cost_cents":self.cost,"shadow_net_cents":self.balance,
                "shadow_max_dd_cents":self.dd,
                "shadow_profit_factor":self.gains/self.losses if self.losses else None,
                "counts":dict(self.count),"first_invalid":self.first_invalid,
                "valid_completed_prefix_pnl_cents":self.prefix_pnl,
                "valid_completed_prefix_trades":self.prefix_trades,
                "full_path_certifiable_in_proxy":self.first_invalid is None,
                "folds":self.folds}


def screen(b,s):
    return all(r["full_path_certifiable_in_proxy"] and r["shadow_max_dd_cents"]<ALLOWANCE
               and r["shadow_net_cents"]>=500000 and r["counts"].get("closed",0)>=100
               and all(f["closed"]>=10 and f["shadow_net_cents"]>0 for f in r["folds"])
               for r in (b,s)) and b["shadow_max_dd_cents"]<=150000


def read_scores(archive,report,data):
    # Re-open exact hash-checked v2.1 arrays, use previously generated predictions.
    # Model gate is unchanged from v2.1, not selected by v4 outcomes.
    with zipfile.ZipFile(archive) as z:
        for k in range(3,7):
            s=report["sources"][k]
            raw=z.read(s["file"])
            if hashlib.sha256(raw).hexdigest()!=s["sha256"]:
                raise ValueError("prediction source hash mismatch")
            with np.load(io.BytesIO(raw),allow_pickle=False) as a:
                if not np.array_equal(a["ts"],data[k]["ts"]):
                    raise ValueError("timestamp mismatch")
                p=a["prediction_boost_context"]*a["scale"]
                if not np.isfinite(p).all() or p.shape!=data[k]["ts"].shape:
                    raise ValueError("bad prediction")
                data[k]["score"]=p


def run(archive,manifest,audit,output_dir):
    start=time.perf_counter()
    r,data=load(archive)
    if r["gate_gross_ticks"]!=GATE or r["entry_delay_ms"]!=250 or r["primary_horizon_seconds"]!=900:
        raise ValueError("unexpected source protocol")
    m=json.loads(manifest.read_text(encoding="utf-8"))
    a=json.loads(audit.read_text(encoding="utf-8"))
    mh,ah=digest(manifest),digest(audit)
    validate_manifest(m,a,mh)
    if mh!=r["manifest_sha256"] or ah!=r["audit_sha256"]:
        raise ValueError("tick store differs from response archive")
    read_scores(archive,r,data)
    books={name:{cost:Book(cost) for cost in COSTS} for name in ARMS}
    rows=[]
    folds=[]
    with threadpool_limits(limits=4):
        for k in range(3,7):
            test=data[k]
            forecasts=predict(data[:k],test,.5)
            selected=schedule(test["ts"],test["score"])
            wanted={int(test["ts"][i]):int(i) for i in selected}
            processed=set()
            snapshots={name:{cost:(book.balance,book.count.copy()) for cost,book in bb.items()} for name,bb in books.items()}
            stats=Counter()
            for day,lo,hi,ts,px,vol in read_sessions(m["sources"][k],a["sources"][k],manifest.parent):
                ix=selected[test["session"][selected]==day]
                for i in ix:
                    t=int(test["ts"][i])
                    if not lo+930*MINUTE<=t<=lo+1255*MINUTE or t+DELAY+WAIT+HORIZON+WAIT>=lo+1320*MINUTE:
                        raise ValueError("invalid cash decision")
                    if t in processed or wanted.get(t)!=i:
                        raise ValueError("duplicate or unmatched decision")
                    processed.add(t)
                    d=1 if test["score"][i]>0 else -1
                    sr,ss=bracket(forecasts["scale_time"][i])
                    ar,astop=bracket(forecasts["boost_context"][i])
                    stats["statistical_cap"]+=int(sr>MAX_STOP)
                    stats["ai_cap"]+=int(ar>MAX_STOP)
                    stops={"fixed":FIXED,"statistical":ss,"ai":astop,
                           "statistical_abstain":ss if sr<=MAX_STOP else 0,
                           "ai_abstain":astop if ar<=MAX_STOP else 0}
                    cache={}
                    row={"contract":CONTRACTS[k],"session":str(day),"decision_ns":t,
                         "direction":d,"direction_score_ticks":float(test["score"][i]),
                         "statistical_range_ticks":float(forecasts["scale_time"][i]),
                         "ai_range_ticks":float(forecasts["boost_context"][i]),
                         "statistical_requested_stop_ticks":sr,"ai_requested_stop_ticks":ar,"arms":{}}
                    for name,s in stops.items():
                        if s==0:
                            row["arms"][name]={"status":"ABSTAIN_RISK"}
                            for book in books[name].values(): book.count["risk_abstain"]+=1
                            continue
                        if s not in cache: cache[s]=tuple(map(int,raw_path(ts,px,t,d,s)))
                        path=cache[s]
                        if path[2] and path[2]>=lo+1320*MINUTE: raise ValueError("cash close crossed")
                        row["arms"][name]={"stop_ticks":s,"target_ticks":2*s,"status":STATUS[path[0]],
                            "entry_ns":path[1],"exit_ns":path[2],"gross_ticks":path[3],
                            "mfe_ticks":path[4],"mae_ticks":path[5],"intratrade_dd_ticks":path[6]}
                        for book in books[name].values(): book.step(t,path)
                    rows.append(row)
            if processed!=set(wanted): raise ValueError("missing selected ticks")
            folds.append({"contract":CONTRACTS[k],"eligible_before_embargo":int((np.abs(test["score"])>=GATE).sum()),
                          "matched_decisions":len(selected),"cap_counts":dict(stats)})
            for name,bb in books.items():
                for cost,book in bb.items():
                    old,cnt=snapshots[name][cost]
                    book.folds.append({"contract":CONTRACTS[k],"shadow_net_cents":book.balance-old,
                        "closed":book.count["closed"]-cnt["closed"],"counts":dict(book.count-cnt),
                        "account_invalid_so_far":book.first_invalid is not None})
            print("Completed v4 fold:",CONTRACTS[k],len(selected),flush=True)
    results=[]
    for name,bb in books.items():
        reports={str(cost):book.report() for cost,book in bb.items()}
        results.append({"arm":name,"cost_paths":reports,
                        "passes_development_screen":screen(reports["3000"],reports["5500"])})
    # Paired observed gross difference, common selected entries (cost identical).
    paired={}
    for name in ("statistical","ai"):
        other="fixed" if name=="statistical" else "statistical"
        a0=[(row["arms"][name],row["arms"][other]) for row in rows]
        diffs=[(x["gross_ticks"]-y["gross_ticks"])*1250 for x,y in a0
               if x["status"] in STATUS[1:4] and y["status"] in STATUS[1:4]]
        paired[name+"_vs_"+other]={"jointly_closed":len(diffs),"mean_delta_cents":float(np.mean(diffs)) if diffs else None}
    dest=output_dir/("adaptive-v4-"+uuid.uuid4().hex[:12]);dest.mkdir(parents=True,exist_ok=False)
    trades=dest/"edgelab-adaptive-v4-decisions.jsonl"
    with trades.open("w",encoding="utf-8") as f:
        for row in rows: f.write(json.dumps(row,allow_nan=False)+"\n")
    out={"schema":"edgelab-opportunity-atlas-v4","status":"REUSED_DEVELOPMENT_NO_PROMOTION",
         "revision":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
         "archive_sha256":digest(archive),"manifest_sha256":mh,"audit_sha256":ah,
         "reserved_contract_not_evaluated":"ES 09-25","live_trading_enabled":False,
         "budget":{"direction":"frozen v2.1 boost_context, abs predicted >=6 ticks","embargo_seconds":1200,
                   "max_holding_seconds_from_entry":900,"entry_delay_ms":250,"entry_exit_wait_seconds":5,
                   "fixed_stop_ticks":16,"adaptive_mapping":"round half up median 15m range /4, floor8 cap16",
                   "reward_risk":2,"cost_proxies_cents":list(COSTS),"trailing_allowance_cents":ALLOWANCE,
                   "new_range_model_fits":8,"primary_comparison":"ai vs statistical, common selected entries",
                   "risk_abstention":"secondary arms omit requested stops >16"},
         "folds":folds,"results":results,"paired_gross_differences":paired,"decisions_sha256":digest(trades),
         "elapsed_seconds":round(time.perf_counter()-start,3),
         "notes":["Same entry timestamps/direction for primary arms; common embargo even if trade exits early.",
                  "Raw Last reference brackets; stop and target market triggers at first crossing print, not limit fills. Costs reserved from entry as fixed round-trip proxy; no per-fill slippage alters trigger levels. $17 Playback sensitivity only, not live calibration.",
                  "Stop cap implies $255 planned stressed risk before gap-through. No guarantee of maximum loss. Secondary abstention arms differ in entry coverage.",
                  "Unknown paths and >=$2k observed trailing breach terminate certifiable prefix; no exact breach liquidation. Later shadow trades not achievable funded PnL.",
                  "Development screen only: both $30/$55 paths survive, >=$5k net each across four folds, >=100 closes and positive each fold with >=10 closes, baseline DD <=$1500. Not three-year validation.",
                  "No MES simulation: ES Last prints cannot establish MES fill costs or execution. No selection or promotion based on lower-cost sensitivity. No live changes."]}
    report=dest/"edgelab-opportunity-atlas-v4.json"
    report.write_text(json.dumps(out,indent=2,allow_nan=False),encoding="utf-8")
    zip_path=dest/"edgelab-opportunity-atlas-v4.zip"
    with zipfile.ZipFile(zip_path,"x",compression=zipfile.ZIP_DEFLATED) as z:
        z.write(report,report.name);z.write(trades,trades.name)
    print("Upload:",zip_path,flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("archive","manifest","audit","output-dir"): p.add_argument("--"+key,type=Path,required=True)
    args=p.parse_args()
    run(args.archive,args.manifest,args.audit,args.output_dir)

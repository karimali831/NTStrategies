"""Bounded causal market-response discovery. NOT a stop/target or account backtest."""
import argparse
from collections import Counter
from datetime import date, timedelta
from itertools import product
import json
from pathlib import Path
import subprocess
import time
import uuid

import numpy as np
import pyarrow.parquet as pq

from discovery_v1 import CONTRACTS, digest, SECOND
from outcome_batch import session_bounds, MINUTE
from audit_store import REVIEW_DATES, CUTOFF, window_ns

FEATURES=("impulse_15","trend_60","efficiency_60","compression_15",
          "location_60","activity_15")
HORIZONS=(15,60,120)
RULES=list(product(range(len(FEATURES)),("low","high"),(1,-1),range(len(HORIZONS))))
WAIT=5*SECOND
COSTS=(0,3000,5500)  # cents, one ES; gross, baseline, stress
PENALTIES=(40000,80000)  # sensitivity only, not bounds
# 0 known no entry, 1 observed endpoint, 2 censored (unknown), 3 scheduled ineligible
STATES=("NO_ENTRY","OBSERVED","CENSORED","SCHEDULE_INELIGIBLE")


def responses(ts,px,decisions,end):
    """Fixed-horizon Last-price responses. Never assume a fill in a gap.
    Entry strictly after decision; exit first tick at/after deadline.
    Both must occur within 5 seconds. No stopping or account simulation.
    Censor any >60-second intertick gap spanning entry wait or open path.
    An absent minute implies such a gap (apart from exact endpoints).
    """
    n=len(decisions)
    state=np.full((n,len(HORIZONS)),3,dtype=np.int8)
    move=np.zeros_like(state,dtype=np.int64)
    if not len(ts):
        raise ValueError("empty session")
    i=np.searchsorted(ts,decisions,side="right")
    safe_i=np.minimum(i,len(ts)-1)
    prev=np.maximum(i-1,0)
    entry_exists=i<len(ts)
    entry_gap=entry_exists & (i>0) & (ts[safe_i]-ts[prev]>60*SECOND)
    entry_ok=entry_exists & (ts[safe_i]<=decisions+WAIT) & ~entry_gap
    # Without continuous observation through the entry deadline, do not
    # classify absence of a prompt fill as a known no-entry.
    no_entry=entry_exists & (ts[safe_i]>decisions+WAIT) & ~entry_gap
    gaps=np.flatnonzero(np.diff(ts)>60*SECOND)+1
    for h,m in enumerate(HORIZONS):
        deadline=decisions+m*MINUTE
        eligible=deadline+WAIT<end
        j=np.searchsorted(ts,deadline,side="left")
        safe_j=np.minimum(j,len(ts)-1)
        # All gap right endpoints in (entry index, exit index].
        intact=np.searchsorted(gaps,safe_j,side="right")==np.searchsorted(gaps,safe_i,side="right")
        observed=(eligible & entry_ok & (j<len(ts)) & (j>=i) &
                  (ts[safe_j]<=deadline+WAIT) & intact)
        state[eligible,h]=2
        state[eligible & no_entry,h]=0
        state[observed,h]=1
        move[observed,h]=(px[safe_j[observed]].astype(np.int64)-px[safe_i[observed]].astype(np.int64))*1250
    return state,move


def session_features(ts,px,vol,lo,hi):
    """Every completed minute after 61 contiguous occupied minutes.
    Six dimensionless price/activity descriptors, no future bar or quote.
    """
    grid=np.arange(lo,hi+1,MINUTE,dtype=np.int64)
    idx=np.searchsorted(ts,grid,side="left")
    bars=[]
    out=[]
    for b in range(len(grid)-1):
        a,z=int(idx[b]),int(idx[b+1])
        if a==z:
            bars.clear()
            continue
        p=px[a:z]
        bars.append((int(p.max()),int(p.min()),int(p[-1]),int(vol[a:z].sum(dtype=np.int64))))
        if len(bars)>61:
            bars.pop(0)
        if len(bars)<61:
            continue
        q=np.asarray(bars,dtype=float)
        h,l,c,v=q.T
        rng=h-l
        scale=max(1.,float(rng[-60:].mean()))
        path=np.abs(np.diff(c)).sum()
        earlier=q[-61:-1]
        low=float(earlier[:,1].min())
        width=max(1.,float(earlier[:,0].max()-low))
        out.append((int(grid[b+1]),[
            (c[-1]-c[-16])/(scale*np.sqrt(15)),
            (c[-1]-c[0])/(scale*np.sqrt(60)),
            abs(c[-1]-c[0])/path if path else 0.,
            float(rng[-15:].mean())/max(1.,float(rng[-60:-15].mean())),
            (c[-1]-low)/width,
            float(v[-15:].mean())/max(1.,float(v[-60:-15].mean()))]))
    return (np.asarray([a for a,b in out],dtype=np.int64),
            np.asarray([b for a,b in out],dtype=float).reshape(-1,len(FEATURES)))


def build(source,audit,root):
    contract=source["contract"]
    path=root/(contract.replace(" ","_")+".parquet")
    if (audit["contract"]!=contract or audit["status"]!="READBACK_MATCHED_MANIFEST" or
        digest(path)!=source["parquet_sha256"] or audit["parquet_sha256"]!=source["parquet_sha256"]):
        raise ValueError("source audit mismatch")
    start,end=window_ns(source["window_start_utc"]),window_ns(source["window_end_exclusive_utc"])
    if not start<end<=CUTOFF:
        raise ValueError("invalid discovery window")
    pieces=[]
    weeks=set()
    excluded=Counter()
    for day,count in sorted(audit["session_records"].items()):
        lo,hi=session_bounds(day)
        if day in REVIEW_DATES or lo<start or hi>end:
            excluded["calendar" if day in REVIEW_DATES else "partial"]+=1
            continue
        tab=pq.read_table(path,columns=["timestamp_ns","last_ticks","volume"],
                          filters=[("timestamp_ns",">=",lo),("timestamp_ns","<",hi)])
        ts,px,vol=[tab[n].to_numpy() for n in ("timestamp_ns","last_ticks","volume")]
        if len(ts)!=count or not len(ts):
            raise ValueError("session count mismatch")
        t,x=session_features(ts,px,vol,lo,hi)
        state,move=responses(ts,px,t,hi)
        dt=date.fromisoformat(day)
        week=(dt-timedelta(days=dt.weekday())).isoformat()
        weeks.add(week)
        pieces.append({"ts":t,"x":x,"state":state,"move":move,
                       "week":np.full(len(t),week,dtype="U10"),
                       "session":np.full(len(t),day,dtype="U10")})
    if not pieces:
        raise ValueError("no sessions")
    out={"contract":contract,"weeks":sorted(weeks),
         **{n:np.concatenate([p[n] for p in pieces]) for n in pieces[0]}}
    if not len(out["ts"]) or np.any(np.diff(out["ts"])<=0) or not np.isfinite(out["x"]).all():
        raise ValueError("invalid response observations")
    out["diagnostic"]={"contract":contract,"observations":len(out["ts"]),
        "weeks":len(weeks),"excluded_sessions":dict(excluded),
        "states_by_horizon":{str(h):{s:int(np.count_nonzero(out["state"][:,i]==j))
                          for j,s in enumerate(STATES)} for i,h in enumerate(HORIZONS)}}
    return out


def crossing(data,feature,tail,cut):
    z=data["x"][:,feature]
    if len(z)==0:
        return np.zeros(0,dtype=bool)
    contiguous=np.r_[False,(np.diff(data["ts"])==MINUTE)&(data["session"][1:]==data["session"][:-1])]
    before=np.r_[np.nan,z[:-1]]
    # A single crossing into a tail, not every minute spent in the tail.
    return contiguous & ((before>cut)&(z<=cut) if tail=="low" else (before<cut)&(z>=cut))


def select_indices(data,rule,cuts):
    f,tail,d,h=rule
    cut=cuts[f,0 if tail=="low" else 1]
    mask=crossing(data,f,tail,cut)&(data["state"][:,h]!=3)
    chosen=[]
    busy=-1
    for i in np.flatnonzero(mask):
        t=int(data["ts"][i])
        if t<=busy:
            continue
        chosen.append(i)
        # Reserve a fixed interval even if no entry or censored.
        # No outcome-dependent scheduling, and no overlapping attempts per rule.
        busy=t+HORIZONS[h]*MINUTE+WAIT
    return np.asarray(chosen,dtype=np.int64)


def evaluate(data,rule,cuts):
    f,tail,d,h=rule
    i=select_indices(data,rule,cuts)
    state=data["state"][i,h]
    gross=d*data["move"][i,h]
    filled=state==1
    unknown=state==2
    known=~unknown
    net=np.where(filled,gross-COSTS[2],0)
    weekly={}
    stress=np.where(unknown,-PENALTIES[1],net)
    for w in data["weeks"]:
        weekly[w]=int(stress[data["week"][i]==w].sum())
    def mean(a):
        return float(a.mean()) if len(a) else None
    return {"contract":data["contract"],"attempts":len(i),"observed":int(filled.sum()),
            "no_entry":int((state==0).sum()),"censored":int(unknown.sum()),
            "known_gross_cents":int(gross[known].sum()),
            "known_baseline_cents":int(np.where(filled,gross-COSTS[1],0)[known].sum()),
            "known_stress_cents":int(net[known].sum()),
            "known_stress_mean_cents":mean(net[known]),
            "stress_scenarios_cents":{str(p):int(np.where(unknown,-p,net).sum()) for p in PENALTIES},
            "weekly_stress_800_scenario_cents":weekly}


def aggregate(rows):
    weekly=Counter()
    for r in rows:
        weekly.update(r["weekly_stress_800_scenario_cents"])
    a=np.array(list(weekly.values()),dtype=float)
    mean=float(a.mean()) if len(a) else 0.
    se=float(a.std(ddof=1)/np.sqrt(len(a))) if len(a)>1 else None
    score=mean-3.5*se if se is not None else None
    attempts=sum(r["attempts"] for r in rows)
    obs=sum(r["observed"] for r in rows)
    cens=sum(r["censored"] for r in rows)
    pos=sum(r["stress_scenarios_cents"]["80000"]>0 for r in rows)
    stress=sum(r["stress_scenarios_cents"]["80000"] for r in rows)
    eligible=(obs>=60 and len(a)>=12 and attempts>0 and cens/attempts<=.02 and
              pos>=(2*len(rows)+2)//3 and stress>0 and score is not None and score>0)
    return {"attempts":attempts,"observed":obs,"censored":cens,
            "known_gross_cents":sum(r["known_gross_cents"] for r in rows),
            "known_baseline_cents":sum(r["known_baseline_cents"] for r in rows),
            "known_stress_cents":sum(r["known_stress_cents"] for r in rows),
            "stress_800_scenario_cents":stress,"positive_contracts_under_scenario":pos,
            "weekly_clusters":len(a),"weekly_mean_cents":mean,
            "weekly_standard_error_cents":se,"conservative_weekly_score_cents":score,
            "eligible_signal_screen":bool(eligible)}


def describe(rule,cuts):
    f,tail,d,h=rule
    return {"feature":FEATURES[f],"tail":tail,"threshold":float(cuts[f,0 if tail=="low" else 1]),
            "direction":"long" if d==1 else "short","horizon_minutes":HORIZONS[h]}


def discover(train,test):
    # Fit 20/80 cuts on initial three contracts ONLY. Frozen for all later tests.
    x=np.concatenate([d["x"] for d in train])
    cuts=np.quantile(x,[.2,.8],axis=0).T
    rows=[]
    best=None
    for rule in RULES:
        r=[evaluate(d,rule,cuts) for d in train]
        a=aggregate(r)
        rows.append({"rule":describe(rule,cuts),"training":a,"contracts":r})
        if a["eligible_signal_screen"]:
            key=a["conservative_weekly_score_cents"]
            if best is None or key>best[0]:
                best=(key,rule)
    # No evaluation of losing alternatives on test contracts.
    chosen=None
    if best is not None:
        r=[evaluate(d,best[1],cuts) for d in test]
        chosen={"rule":describe(best[1],cuts),"development_confirmation":aggregate(r),
                "contracts":r}
    return {"training_quantiles":cuts.tolist(),"training_rules":rows,"selected":chosen}


def run(manifest_path,audit_path,v5_path,output_dir):
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    audit=json.loads(audit_path.read_text(encoding="utf-8"))
    v5=json.loads(v5_path.read_text(encoding="utf-8"))
    mh=digest(manifest_path)
    if (manifest.get("schema")!="edgelab-tick-store-v1" or not manifest.get("training_only") or
        manifest.get("quote_features_allowed") or manifest.get("discovery_enabled") or
        audit.get("schema")!="edgelab-store-audit-v1" or audit.get("status")!="READBACK_MATCHED_CALENDAR_REVIEW_REQUIRED" or
        audit.get("quote_features_allowed") or audit.get("manifest_sha256")!=mh or
        [s["contract"] for s in manifest["sources"]]!=CONTRACTS or
        [s["contract"] for s in audit["sources"]]!=CONTRACTS or
        v5.get("schema")!="edgelab-event-attrition-v5" or
        v5.get("status")!="TRAINING_DIAGNOSTICS_NO_PROMOTION" or
        v5.get("reserved_contract_not_evaluated")!="ES 09-25" or
        len(v5["folds"])!=4 or any(f["signal_pass"] or f["risk_pass"] for f in v5["folds"])):
        raise ValueError("expected audited training basket and failed v5")
    begin=time.perf_counter()
    train=[]
    for s,a in zip(manifest["sources"][:3],audit["sources"][:3],strict=True):
        train.append(build(s,a,manifest_path.parent))
        print("Training responses:",train[-1]["diagnostic"],flush=True)
    # Selection performed before decoding subsequent contracts. If nothing
    # qualifies, do not inspect any new test rows.
    first=discover(train,[])
    selected_candidates=[r for r in first["training_rules"] if r["training"]["eligible_signal_screen"]]
    test=[]
    if selected_candidates:
        for s,a in zip(manifest["sources"][3:7],audit["sources"][3:7],strict=True):
            test.append(build(s,a,manifest_path.parent))
            print("Confirmation responses:",test[-1]["diagnostic"],flush=True)
        if any(a["ts"][-1]+120*MINUTE+WAIT>=b["ts"][0] for a,b in zip(train+test,(train+test)[1:])):
            raise ValueError("overlapping horizons")
        result=discover(train,test)
    else:
        result=first
    report={"schema":"edgelab-response-discovery-v6","status":"SIGNAL_RESEARCH_ONLY_NO_PROMOTION",
            "revision":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
            "manifest_sha256":mh,"audit_sha256":digest(audit_path),"v5_sha256":digest(v5_path),
            "reserved_contract_not_evaluated":"ES 09-25","live_trading_enabled":False,
            "budget":{"candidate_rules":len(RULES),"features":list(FEATURES),"horizons_minutes":list(HORIZONS),
                      "tails":[.2,.8],"costs_cents":list(COSTS),"censor_penalties_cents":list(PENALTIES),
                      "maximum_selected_rules":1},
            "training_contracts":[d["contract"] for d in train],
            "confirmation_contracts_evaluated":[d["contract"] for d in test],
            "diagnostics":[d["diagnostic"] for d in train+test],**result,
            "elapsed_seconds":round(time.perf_counter()-begin,3),
            "notes":["Fixed-horizon directional markouts, NOT executable risk-controlled strategy results. No stops or account drawdown.",
                     "Cost scenarios use fixed 30/55 USD round trip on observed entries, zero known no-entry, separate hypothetical penalties on censors.",
                     "A censor penalty is not a loss bound. Unknown paths cannot support deployment.",
                     "One-minute completed bars, 61-minute contiguous warmup, training-only 20/80 cuts; fixed-horizon nonoverlap per rule.",
                     "Weekly score = mean weekly scenario net minus 3.5 standard errors; descriptive conservative screen, NOT calibrated statistical significance. Weeks and rules may be dependent.",
                     "Minimum 60 observed, 12 weekly clusters, <=2% censors, >=2/3 positive contracts under scenario and positive conservative score.",
                     "Only one frozen rule eligible for reused development confirmation, no test tuning or reserve access.",
                     "Any positive signal requires separate path-aware stop/risk simulation and genuinely independent evidence."] }
    output_dir.mkdir(parents=True,exist_ok=True)
    dest=output_dir/("edgelab-response-v6-"+uuid.uuid4().hex[:12]+".json")
    with dest.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2,allow_nan=False)
    print("Response discovery report:",dest)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("manifest","audit","v5-report","output-dir"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    run(a.manifest,a.audit,a.v5_report,a.output_dir)


if __name__=="__main__":
    main()

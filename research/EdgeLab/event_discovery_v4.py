"""Bounded event-triggered rule discovery on reused development contracts."""
import argparse
from collections import Counter
from itertools import product
import json
from pathlib import Path
import subprocess
import time
import uuid

import numpy as np
import pyarrow.parquet as pq

from discovery_v1 import (Account, CONTRACTS, FEATURES, ACTIONS, CENSORED,
                          digest, load_contract, SECOND)
from outcome_batch import label, STATUS, MINUTE, BAR, session_bounds
from structure_v3 import EXTRA, structural_rows

FAMILIES=("prior_cash_break","prior_cash_reclaim","overnight_break",
          "overnight_reclaim","opening_range_break","rolling_1h_break",
          "vwap_cross","momentum_impulse")
WINDOWS=("all","overnight","premarket","cash")
# Stop, target and horizon seconds. Fixed before outcomes are seen.
EXITS=((16,24,1800),(24,36,3600),(24,48,5400))
RULES=list(product(range(len(FAMILIES)),(1,-1),range(len(WINDOWS)),range(len(EXITS))))
FIELDS=("exit_ns","net_pnl_cents","mfe_net_cents","mae_net_cents","max_drawdown_cents")


def event_directions(ts,extra):
    """Completed 5m observations only; no interpolation across missing bars.
    For static levels: outward break or inward reclaim. Rolling boundaries
    can move with the lookback; their transitions are not static-level breaks.
    Returns +1 upward, -1 downward, 0 no event. Conflicts abstain.
    """
    n=len(ts)
    valid=np.r_[False,np.diff(ts)==BAR] if n else np.zeros(0,dtype=bool)
    def cross(name,level=0.0):
        z=extra[:,EXTRA.index(name)]-level
        prev=np.r_[np.nan,z[:-1]] if n else z
        up=valid & np.isfinite(z)&np.isfinite(prev)&(prev<=0)&(z>0)
        down=valid & np.isfinite(z)&np.isfinite(prev)&(prev>=0)&(z<0)
        return up,down
    def combine(up,down):
        return up.astype(np.int8)-down.astype(np.int8)
    def boundary(prefix,reclaim=False):
        hi,hd=cross("distance_"+prefix+"_high_scaled")
        lu,ld=cross("distance_"+prefix+"_low_scaled")
        return combine(lu,hd) if reclaim else combine(hi,ld)
    vu,vd=cross("distance_session_vwap_scaled")
    mu,_=cross("return_1h_scaled",1.5)
    _,md=cross("return_1h_scaled",-1.5)
    return np.column_stack([
        boundary("prior_cash"),boundary("prior_cash",True),
        boundary("overnight"),boundary("overnight",True),
        boundary("opening_range"),boundary("1h"),combine(vu,vd),combine(mu,md)])


def window_codes(x):
    m=x[:,FEATURES.index("minute_et")]
    return np.select([(m>=1080)|(m<120),(m>=120)&(m<570),(m>=570)&(m<960)],
                     [1,2,3],default=0)


def make_view(data,rule):
    family,polarity,window,e=rule
    direction=data["events"][:,family]*polarity
    mask=(direction!=0)&data["eligible"][:,e]
    if window:
        mask &= data["window"]==window
    i=np.flatnonzero(mask)
    side=(direction[i]<0).astype(int)
    return {"contract":data["contract"],"ts":data["ts"][i],
            "status":data["status"][i,e,side,:],
            **{k:data[k][i,e,side,:] for k in FIELDS}}


def build_contract(data,source,audit,root):
    contract=data["contract"]
    path=root/(contract.replace(" ","_")+".parquet")
    if (source["contract"]!=contract or audit["contract"]!=contract or
        audit["status"]!="READBACK_MATCHED_MANIFEST" or
        digest(path)!=source["parquet_sha256"] or audit["parquet_sha256"]!=source["parquet_sha256"]):
        raise ValueError("tick source alignment/hash mismatch")
    prior=None
    parts=[]
    counts=Counter()
    for day in np.unique(data["session"]):
        lo,hi=session_bounds(day)
        mask=data["session"]==day
        decisions=data["ts"][mask]
        table=pq.read_table(path,columns=["timestamp_ns","last_ticks","volume"],
                            filters=[("timestamp_ns",">=",lo),("timestamp_ns","<",hi)])
        ts,px,vol=[table[k].to_numpy() for k in ("timestamp_ns","last_ticks","volume")]
        if len(ts)!=audit["session_records"][day]:
            raise ValueError("session count mismatch")
        extra,prior=structural_rows(ts,px,vol,day,decisions,prior)
        events=event_directions(decisions,extra)
        keep=np.any(events!=0,axis=1)
        t=decisions[keep]
        events=events[keep]
        win=window_codes(data["x"][mask][keep])
        eligible=np.column_stack([t+(h+60)*SECOND<=hi for _,_,h in EXITS])
        shape=(len(t),len(EXITS),2,2)
        st=np.full(shape,"NOT_ELIGIBLE",dtype="U24")
        values={k:np.zeros(shape,dtype=np.int64) for k in FIELDS}
        empty=np.flatnonzero(np.bincount(((ts-lo)//MINUTE).astype(np.int64),
                         minlength=(hi-lo)//MINUTE)==0)
        for i,decision in enumerate(t):
            minute=(decision-lo)//MINUTE
            j=np.searchsorted(empty,minute)
            end=int(lo+empty[j]*MINUTE) if j<len(empty) else hi
            for e,(stop,target,horizon) in enumerate(EXITS):
                if not eligible[i,e]:
                    continue
                for side,d in enumerate((1,-1)):
                    for k,slip in enumerate((1,2)):
                        code,a,b,ep,xp,pnl,mfe,mae,dd=label(ts,px,int(decision),end,d,stop,target,horizon,slip)
                        idx=(i,e,side,k)
                        st[idx]=STATUS[code]
                        counts[STATUS[code]]+=1
                        if 1<=code<=4:
                            for name,value in zip(FIELDS,(ts[b],pnl,mfe,mae,dd)):
                                values[name][idx]=value
        parts.append({"ts":t,"events":events,"window":win,"eligible":eligible,"status":st,**values})
    if not parts:
        raise ValueError("no included sessions")
    out={"contract":contract,**{k:np.concatenate([p[k] for p in parts]) for k in parts[0]}}
    if np.any(np.diff(out["ts"])<=0):
        raise ValueError("event timestamps not strictly ordered")
    out["diagnostic"]={"contract":contract,"event_decisions":len(out["ts"]),
        "events_by_family":{name:int(np.count_nonzero(out["events"][:,i])) for i,name in enumerate(FAMILIES)},
        "label_status":dict(counts)}
    return out


class EventAccount(Account):
    """Reuse v1 path arithmetic; apply the rule's actual horizon on censored shadow paths."""
    def __init__(self):
        super().__init__()
        self.horizon=0

    def step(self,t,action,slip,data,i):
        before=self.counts["attempts"]
        super().step(t,action,slip,data,i)
        if self.counts["attempts"]!=before and str(data["status"][i,slip-1]) in CENSORED:
            self.busy_until=t+(self.horizon+60)*SECOND

    def run_rule(self,data,rule,slip):
        if rule is None:
            view={"contract":data["contract"],"ts":np.empty(0,dtype=np.int64)}
        else:
            self.horizon=EXITS[rule[3]][2]
            view=make_view(data,rule)
        self.run_fold(view,np.zeros(len(view["ts"]),dtype=int),slip)


def describe(rule):
    if rule is None:
        return None
    f,p,w,e=rule
    s,t,h=EXITS[e]
    return {"family":FAMILIES[f],"direction":"follow" if p==1 else "fade",
            "window":WINDOWS[w],"stop_ticks":s,"target_ticks":t,"horizon_seconds":h}


def train_rank(train):
    """Select strictly using earlier contracts. Two distinct fixed selectors:
    signal: positive worst-contract stress expectancy (no censor, min count).
    risk: same signal constraint + shared-account survival under both costs.
    No test or reserve data enters the ranking.
    """
    best_signal=best_risk=None
    signal_key=risk_key=None
    counts=Counter()
    for rule in RULES:
        stress=EventAccount()
        means=[]
        eligible=True
        closed=0
        for d in train:
            before=stress.balance
            n=stress.counts["closed"]
            attempts=stress.counts["attempts"]
            censored=sum(stress.counts[k] for k in CENSORED)
            stress.run_rule(d,rule,2)
            delta=stress.balance-before
            nc=stress.counts["closed"]-n
            na=stress.counts["attempts"]-attempts
            closed+=nc
            if nc<10 or not na or sum(stress.counts[k] for k in CENSORED)!=censored:
                eligible=False
                break
            means.append(delta/na)
        if not eligible or closed<60 or min(means)<=0:
            continue
        counts["positive_every_training_contract"]+=1
        key=(min(means),stress.balance)
        if signal_key is None or key>signal_key:
            signal_key=key
            best_signal=rule
        if stress.first_invalid is not None or closed<100:
            continue
        base=EventAccount()
        for d in train:
            base.run_rule(d,rule,1)
        if (base.first_invalid is not None or base.dd>150000 or base.balance<=0 or
            base.counts["closed"]<100):
            continue
        counts["risk_qualified_training"]+=1
        if risk_key is None or key>risk_key:
            risk_key=key
            best_risk=rule
    return {"signal":best_signal,"risk":best_risk},dict(counts)


def run(report_path,manifest_path,audit_path,v3_path,output_dir):
    report=json.loads(report_path.read_text(encoding="utf-8"))
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    audit=json.loads(audit_path.read_text(encoding="utf-8"))
    v3=json.loads(v3_path.read_text(encoding="utf-8"))
    mh=digest(manifest_path)
    if (report.get("schema")!="edgelab-outcome-batch-v1" or report.get("status")!="TRAINING_LABELS_ONLY_NO_MODEL" or
        not report.get("training_only") or report.get("quote_features_allowed") or report.get("discovery_enabled") or
        report["feature_columns"]!=FEATURES or report["action_grid"]!=[list(a) for a in ACTIONS] or
        report["commission_round_trip_cents"]!=500 or
        [s["contract"] for s in report["sources"]]!=CONTRACTS or
        [s["contract"] for s in manifest["sources"]]!=CONTRACTS or
        [s["contract"] for s in audit["sources"]]!=CONTRACTS or
        report["manifest_sha256"]!=mh or report["audit_sha256"]!=digest(audit_path) or audit.get("manifest_sha256")!=mh or
        manifest.get("schema")!="edgelab-tick-store-v1" or not manifest.get("training_only") or manifest.get("quote_features_allowed") or manifest.get("discovery_enabled") or
        audit.get("schema")!="edgelab-store-audit-v1" or audit.get("status")!="READBACK_MATCHED_CALENDAR_REVIEW_REQUIRED" or audit.get("quote_features_allowed") or
        v3.get("schema")!="edgelab-structure-discovery-v3" or v3.get("outcome_report_sha256")!=digest(report_path) or
        v3.get("reserved_contract_not_evaluated")!="ES 09-25" or any(r["screen"]!="REJECT" for r in v3["results"])):
        raise ValueError("matched audited training reports and rejected v3 required")
    for name in ("features.parquet","outcomes.parquet"):
        if digest(report_path.parent/name)!=report["outputs"][name]["sha256"]:
            raise ValueError("outcome hash mismatch")
    begin=time.perf_counter()
    data=[]
    for s,m,v in zip(report["sources"][:-1],manifest["sources"][:-1],audit["sources"][:-1],strict=True):
        d=load_contract(report_path.parent,s["contract"],s["counts"])
        data.append(build_contract(d,m,v,manifest_path.parent))
        print("Event outcomes:",s["contract"],data[-1]["diagnostic"],flush=True)
    if len(data)!=7 or any(not len(d["ts"]) for d in data) or any(a["ts"][-1]+5400*SECOND>=b["ts"][0] for a,b in zip(data,data[1:])):
        raise ValueError("invalid chronological event folds")
    books={k:{1:EventAccount(),2:EventAccount()} for k in ("signal","risk")}
    folds=[]
    for k in range(3,7):
        selections,counts=train_rank(data[:k])
        folds.append({"test_contract":data[k]["contract"],
                      "training_contracts":[a["contract"] for a in data[:k]],
                      "training_rule_counts":counts,
                      "selected_rules":{n:describe(r) for n,r in selections.items()}})
        for n,r in selections.items():
            for slip in (1,2):
                books[n][slip].run_rule(data[k],r,slip)
        print("Completed fold",folds[-1],flush=True)
    results=[]
    for name,b in books.items():
        base,stress=b[1].report(),b[2].report()
        qualified=(base["full_path_certifiable_in_proxy"] and stress["full_path_certifiable_in_proxy"] and
                   base["observed_shadow_max_dd_cents"]<=150000 and stress["observed_shadow_max_dd_cents"]<200000 and
                   base["counts"].get("closed",0)>=100 and stress["counts"].get("closed",0)>=100 and
                   base["observed_shadow_net_cents"]>0 and stress["observed_shadow_net_cents"]>0)
        pnl=base["observed_shadow_net_cents"]
        screen=("PRIMARY_SCREEN" if pnl>=1000000 else "SECONDARY_SCREEN" if pnl>=500000 else "COMPONENT_RESEARCH") if qualified else "REJECT"
        results.append({"selector":name,"baseline":base,"stress":stress,"screen":screen})
    out={"schema":"edgelab-event-discovery-v4","status":"DEVELOPMENT_ONLY_NO_PROMOTION",
         "revision":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
         "outcome_report_sha256":digest(report_path),"v3_report_sha256":digest(v3_path),
         "reserved_contract_not_evaluated":"ES 09-25","live_trading_enabled":False,
         "budget":{"training_rule_candidates_per_fold":len(RULES),"outer_selectors":2,
                   "families":list(FAMILIES),"windows":list(WINDOWS),"exits":[list(e) for e in EXITS],
                   "no_trade_control_net_cents":0},
         "event_diagnostics":[d["diagnostic"] for d in data],"folds":folds,"results":results,
         "elapsed_seconds":round(time.perf_counter()-begin,3),
         "notes":["Events use completed five-minute bars, not tick-instant signals; no crossing across missing decision bars.",
                  "Same previously inspected development folds; no reserve evaluation. Prior calendar exclusions and warmup retained.",
                  "One rule or flat per selector per fold, chosen from earlier contracts only; score is worst training-contract stressed net per attempt.",
                  "Signal selector requires >=10 closed per training contract and >=60 total, positive stressed net in every training contract and zero selected censored paths; may fail account survival.",
                  "Risk selector additionally requires both shared paths survive, >=100 completed each, positive baseline net and baseline DD <=1500.",
                  "Close cutoff is known ex ante; missing intervals censor outcomes. Shadow after censor/breach is not surviving PnL.",
                  "30/60/90 minute outcome paths generated from Last ticks with original fees/slippage, not executable quotes.",
                  "No rule promoted; exact replay and independent confirmation required. No-trade comparator is flat."]}
    output_dir.mkdir(parents=True,exist_ok=True)
    dest=output_dir/("edgelab-event-v4-"+uuid.uuid4().hex[:12]+".json")
    with dest.open("x",encoding="utf-8") as f:
        json.dump(out,f,indent=2,allow_nan=False)
    print("Event discovery report:",dest)
    return dest


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("report","manifest","audit","v3-report","output-dir"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    run(a.report,a.manifest,a.audit,a.v3_report,a.output_dir)


if __name__=="__main__":
    main()

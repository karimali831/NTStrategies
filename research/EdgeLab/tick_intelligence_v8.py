"""ES-only tick-path information ablation. Reused development data; no promotion."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import time
import uuid

import numpy as np
import pyarrow.parquet as pq
from threadpoolctl import threadpool_limits

from discovery_v1 import (Account, CONTRACTS, FEATURES, ACTIONS, CLOSED, CENSORED,
                          SECOND, digest, load_contract, scores, choose)
from outcome_batch import MINUTE, STATUS, session_bounds
from structure_v3 import EXTRA, structural_rows
from session_discovery_v7 import path_label

TICK_FEATURES=("price_changes_per_record","up_fraction_of_changes","tick_rule_volume_proxy",
               "direction_switch_fraction","path_efficiency","quadratic_move_scaled",
               "largest_record_volume_fraction","volume_concentration",
               "median_positive_interarrival_ms","equal_timestamp_fraction",
               "last_30s_record_fraction","last_30s_volume_fraction")
HORIZON=3600
STOP=16
TARGET=32
THRESHOLD=4000
FIELDS=("exit_ns","net_pnl_cents","mfe_net_cents","mae_net_cents","max_drawdown_cents")


def tick_features(ts,px,vol,t):
    """Last five completed minutes; never use tick at decision or later.
    Trade-record activity is not exchange order count. Tick-rule volume is a
    directional price-change proxy, never actual aggressor or quote imbalance.
    Zero-price-change records are neutral. Preserve source order and duplicates.
    """
    a,b=np.searchsorted(ts,[t-5*MINUTE,t],side="left")
    t0=ts[a:b]
    p=px[a:b].astype(np.int64)
    v=vol[a:b].astype(np.float64)
    if len(p)<2 or v.sum()<=0:
        return np.full(len(TICK_FEATURES),np.nan)
    delta=np.diff(p)
    signs=np.sign(delta)
    nonzero=signs[signs!=0]
    dt=np.diff(t0)
    positive=dt[dt>0]
    total=v.sum()
    path=np.abs(delta).sum()
    scale=max(1,int(p.max()-p.min()))
    recent=t0>=t-30*SECOND
    return np.array([
        len(nonzero)/len(delta),
        np.mean(nonzero>0) if len(nonzero) else .5,
        np.dot(signs,v[1:])/total,
        np.mean(nonzero[1:]!=nonzero[:-1]) if len(nonzero)>1 else 0.,
        abs(p[-1]-p[0])/path if path else 0.,
        np.sqrt(np.dot(delta.astype(float),delta.astype(float)))/scale,
        v.max()/total,
        np.dot(v,v)/(total*total),
        np.median(positive)/1e6 if len(positive) else np.nan,
        np.mean(dt==0),
        np.mean(recent),
        v[recent].sum()/total],dtype=float)


class TickAccount(Account):
    def step(self,t,action,slip,data,i):
        before=self.counts["attempts"]
        super().step(t,action,slip,data,i)
        if self.counts["attempts"]!=before and str(data["status"][i,2*action+slip-1]) in CENSORED:
            self.busy_until=t+(HORIZON+60)*SECOND


def build(data,source,audit,root):
    c=data["contract"]
    path=root/(c.replace(" ","_")+".parquet")
    if (source["contract"]!=c or audit["contract"]!=c or
        audit["status"]!="READBACK_MATCHED_MANIFEST" or
        digest(path)!=source["parquet_sha256"] or audit["parquet_sha256"]!=source["parquet_sha256"]):
        raise ValueError("source integrity mismatch")
    parts=[]
    prior=None
    for day in np.unique(data["session"]):
        lo,hi=session_bounds(day)
        ix=np.flatnonzero((data["session"]==day)&
            (data["x"][:,FEATURES.index("session_minutes")]%15==0)&
            (data["ts"]+(HORIZON+60)*SECOND<hi))
        t=data["ts"][ix]
        tab=pq.read_table(path,columns=["timestamp_ns","last_ticks","volume"],
                          filters=[("timestamp_ns",">=",lo),("timestamp_ns","<",hi)])
        ts,px,vol=[tab[k].to_numpy() for k in ("timestamp_ns","last_ticks","volume")]
        if len(ts)!=audit["session_records"][day]:
            raise ValueError("session count mismatch")
        struct,prior=structural_rows(ts,px,vol,day,t,prior)
        base=np.column_stack([data["x"][ix],struct])
        micro=np.asarray([tick_features(ts,px,vol,int(k)) for k in t]).reshape(-1,len(TICK_FEATURES))
        empty=np.flatnonzero(np.bincount(((ts-lo)//MINUTE).astype(np.int64),
                             minlength=(hi-lo)//MINUTE)==0)
        status=np.empty((len(t),4),dtype="U24")
        values={k:np.zeros((len(t),4),dtype=np.int64) for k in FIELDS}
        for i,decision in enumerate(t):
            j=np.searchsorted(empty,(decision-lo)//MINUTE)
            boundary=int(lo+empty[j]*MINUTE) if j<len(empty) else hi
            for side,d in enumerate((1,-1)):
                for slip in (1,2):
                    col=2*side+slip-1
                    code,exit_i,p,mfe,mae,dd=path_label(ts,px,int(decision),boundary,d,STOP,TARGET,HORIZON,slip)
                    status[i,col]=STATUS[code]
                    if 1<=code<=4:
                        for name,value in zip(FIELDS,(ts[exit_i],p,mfe,mae,dd)):
                            values[name][i,col]=value
        parts.append({"ts":t,"session":data["session"][ix],"bar":base,
                      "tick":np.column_stack([base,micro]),"status":status,**values})
    if not parts:
        raise ValueError("no included sessions")
    out={"contract":c,**{k:np.concatenate([p[k] for p in parts]) for k in parts[0]}}
    if not len(out["ts"]) or np.any(np.diff(out["ts"])<=0):
        raise ValueError("invalid decision sequence")
    return out


def training_target(d):
    y=d["net_pnl_cents"][:,1::2].astype(float)
    y[np.isin(d["status"][:,1::2],list(CENSORED))]=-40000
    return y


def paired_diagnostics(data,base,tick):
    # Same timestamp and actions for prediction error. Greedy action comparison
    # is a counterfactual diagnostic, not a nonoverlapping portfolio.
    s=data["status"][:,1::2]
    p=data["net_pnl_cents"][:,1::2]
    known=~np.isin(s,list(CENSORED))
    i=np.arange(len(p))
    a,b=base.argmax(axis=1),tick.argmax(axis=1)
    both=known[i,a]&known[i,b]
    delta=p[i,b]-p[i,a]
    days=np.unique(data["session"][both])
    daily=[float(delta[both&(data["session"]==d)].mean()) for d in days]
    def mean(v):
        return float(np.mean(v)) if len(v) else None
    return {"known_action_count":int(known.sum()),
            "bar_mae_cents":mean(np.abs(base-p)[known]),
            "tick_mae_cents":mean(np.abs(tick-p)[known]),
            "different_greedy_actions":int((a!=b).sum()),
            "paired_known_count":int(both.sum()),
            "paired_unknown_count":int((~both).sum()),
            "bar_greedy_known_mean_cents":mean(p[i,a][both]),
            "tick_greedy_known_mean_cents":mean(p[i,b][both]),
            "paired_delta_mean_cents":mean(delta[both]),
            "equal_session_delta_mean_cents":mean(daily),
            "positive_session_fraction":mean(np.array(daily)>0)}


def run(report_path,manifest_path,audit_path,output_dir):
    report=json.loads(report_path.read_text(encoding="utf-8"))
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    audit=json.loads(audit_path.read_text(encoding="utf-8"))
    mh=digest(manifest_path)
    if (report.get("schema")!="edgelab-outcome-batch-v1" or report.get("status")!="TRAINING_LABELS_ONLY_NO_MODEL" or
        not report.get("training_only") or report.get("quote_features_allowed") or report.get("discovery_enabled") or
        report["feature_columns"]!=FEATURES or report["action_grid"]!=[list(a) for a in ACTIONS] or
        report["manifest_sha256"]!=mh or report["audit_sha256"]!=digest(audit_path) or
        manifest.get("schema")!="edgelab-tick-store-v1" or not manifest.get("training_only") or
        manifest.get("quote_features_allowed") or manifest.get("discovery_enabled") or
        audit.get("schema")!="edgelab-store-audit-v1" or audit.get("status")!="READBACK_MATCHED_CALENDAR_REVIEW_REQUIRED" or
        audit.get("manifest_sha256")!=mh or audit.get("quote_features_allowed") or
        any([s["contract"] for s in obj["sources"]]!=CONTRACTS for obj in (report,manifest,audit))):
        raise ValueError("matched audited training basket required")
    for n in ("features.parquet","outcomes.parquet"):
        if digest(report_path.parent/n)!=report["outputs"][n]["sha256"]:
            raise ValueError("cached dataset hash mismatch")
    begin=time.perf_counter()
    data=[]
    coverage=[]
    for s,m,v in zip(report["sources"][:-1],manifest["sources"][:-1],audit["sources"][:-1],strict=True):
        d=build(load_contract(report_path.parent,s["contract"],s["counts"]),m,v,manifest_path.parent)
        data.append(d)
        coverage.append({"contract":d["contract"],"observations":len(d["ts"]),
                         "tick_feature_availability":dict(zip(TICK_FEATURES,np.isfinite(d["tick"][:,-len(TICK_FEATURES):]).mean(axis=0).tolist())),
                         "label_status":dict(Counter(d["status"].ravel().tolist()))})
        print("Tick intelligence:",d["contract"],len(d["ts"]),flush=True)
    if any(a["ts"][-1]+(HORIZON+60)*SECOND>=b["ts"][0] for a,b in zip(data,data[1:])):
        raise ValueError("overlapping fold horizons")
    books={m:{s:TickAccount() for s in (1,2)} for m in ("bar","tick")}
    folds=[]
    with threadpool_limits(limits=4):
        for k in range(3,7):
            train,test=data[:k],data[k]
            y=np.concatenate([training_target(d) for d in train])
            predictions={}
            for m in ("bar","tick"):
                x=np.concatenate([d[m] for d in train])
                pred=scores("hist_gradient",x,y,test[m])
                if not np.isfinite(pred).all():
                    raise ValueError("nonfinite prediction")
                predictions[m]=pred
                act=choose(pred,THRESHOLD)
                for slip,book in books[m].items():
                    book.run_fold(test,act,slip)
            folds.append({"test_contract":test["contract"],"train_observations":len(y),
                          "test_observations":len(test["ts"]),
                          **paired_diagnostics(test,predictions["bar"],predictions["tick"])})
            print("Completed paired fold:",test["contract"],flush=True)
    out={"schema":"edgelab-tick-intelligence-v8","status":"REUSED_DEVELOPMENT_ABLATION_NO_PROMOTION",
         "revision":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
         "manifest_sha256":mh,"audit_sha256":digest(audit_path),"outcome_report_sha256":digest(report_path),
         "reserved_contract_not_evaluated":"ES 09-25","live_trading_enabled":False,
         "budget":{"ml_fits":16,"policies":2,"decision_interval_minutes":15,"stop_ticks":STOP,
                   "target_ticks":TARGET,"horizon_seconds":HORIZON,"threshold_cents":THRESHOLD},
         "bar_features":FEATURES+EXTRA,"additional_tick_features":list(TICK_FEATURES),
         "coverage":coverage,"folds":folds,
         "results":{m:{"baseline":b[1].report(),"stress":b[2].report()} for m,b in books.items()},
         "elapsed_seconds":round(time.perf_counter()-begin,3),
         "notes":["No NQ or quote data. Tick-rule volume is a price-change proxy, not true aggressor imbalance.",
                  "Matched 15-minute decisions; last five minutes of individual records are strictly pre-decision.",
                  "One fixed bracket family chosen before results; no threshold or exit search. Both sides, path-aware labels, original fee and slippage.",
                  "Censored training targets use -400 USD surrogate; diagnostics disclose known-pair selection, not statistical significance.",
                  "Shared-account proxy terminates valid prefix at breach or censor; shadow metrics after failure are not surviving returns.",
                  "Previously inspected development folds; no independent evidence or automatic promotion. No-trade reference is zero."]}
    output_dir.mkdir(parents=True,exist_ok=True)
    dest=output_dir/("edgelab-tick-intelligence-v8-"+uuid.uuid4().hex[:12]+".json")
    with dest.open("x",encoding="utf-8") as f:
        json.dump(out,f,indent=2,allow_nan=False)
    print("Tick intelligence report:",dest)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("report","manifest","audit","output-dir"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    run(a.report,a.manifest,a.audit,a.output_dir)


if __name__=="__main__":
    main()

"""Bounded structural-context discovery on development contracts only."""
import argparse
import json
from pathlib import Path
import subprocess
import time
import uuid
import numpy as np
import pyarrow.parquet as pq
from threadpoolctl import threadpool_limits

from discovery_v1 import (FEATURES,ACTIONS,CONTRACTS,THRESHOLDS,Account,
                          digest,load_contract,target,scores,choose,SECOND)
from outcome_batch import session_bounds
from structure_v3 import EXTRA,structural_rows

POLICIES=("structure_fixed","structure_adaptive","time_fixed","time_adaptive")


def action_map(x):
    """Choose closest available stop to 1.5x trailing 5m mean range.
    Clipped to existing 12/16/24 grid; not unrestricted adaptive stops.
    Four actions remain: long/short x 10/30 minute horizon.
    """
    ranges=x[:,FEATURES.index("mean_range_12_ticks")]
    stops=np.asarray([12,16,24])
    i=np.argmin(np.abs(1.5*ranges[:,None]-stops[None,:]),axis=1)
    return np.column_stack([2*i,2*i+1,6+2*i,6+2*i+1])


def mapped_choose(pred,threshold,mapping=None):
    a=choose(pred,threshold)
    if mapping is None:
        return a
    return np.where(a>=0,mapping[np.arange(len(a)),np.maximum(a,0)],-1)


def enrich(data,source,audit,root):
    if source["contract"]!=data["contract"] or audit["contract"]!=data["contract"]:
        raise ValueError("source alignment")
    path=root/(source["contract"].replace(" ","_")+".parquet")
    if digest(path)!=source["parquet_sha256"] or audit["parquet_sha256"]!=source["parquet_sha256"] or audit["status"]!="READBACK_MATCHED_MANIFEST":
        raise ValueError("source hash mismatch")
    extras=np.full((len(data["ts"]),len(EXTRA)),np.nan)
    prior=None
    # Iterate included observations only; absent/excluded sessions cannot seed prior levels.
    for day in np.unique(data["session"]):
        lo,hi=session_bounds(day)
        mask=data["session"]==day
        table=pq.read_table(path,columns=["timestamp_ns","last_ticks","volume"],
                             filters=[("timestamp_ns",">=",lo),("timestamp_ns","<",hi)])
        ts,px,vol=[table[k].to_numpy() for k in ("timestamp_ns","last_ticks","volume")]
        if len(ts)!=audit["session_records"][day]:
            raise ValueError("session count mismatch")
        extras[mask],prior=structural_rows(ts,px,vol,day,data["ts"][mask],prior)
    data["struct"]=np.column_stack([data["x"],extras])
    data["structure_availability"]={n:float(np.isfinite(extras[:,i]).mean()) for i,n in enumerate(EXTRA)}
    return data


def tier(base,stress):
    # These four folds cover approximately one year; totals are not independent annual results.
    ok=(base["full_path_certifiable_in_proxy"] and stress["full_path_certifiable_in_proxy"] and
        base["observed_shadow_max_dd_cents"]<=150000 and stress["observed_shadow_max_dd_cents"]<200000 and
        base["counts"].get("closed",0)>=100 and stress["counts"].get("closed",0)>=100 and
        stress["observed_shadow_net_cents"]>0)
    if not ok:
        return "REJECT"
    p=base["observed_shadow_net_cents"]
    return "PRIMARY_SCREEN" if p>=1000000 else "SECONDARY_SCREEN" if p>=500000 else "COMPONENT_RESEARCH" if p>0 else "REJECT"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("report","manifest","audit","diagnostics","output-dir"):
        p.add_argument("--"+k,type=Path,required=True)
    args=p.parse_args()
    report=json.loads(args.report.read_text(encoding="utf-8"))
    manifest=json.loads(args.manifest.read_text(encoding="utf-8"))
    audit=json.loads(args.audit.read_text(encoding="utf-8"))
    diag=json.loads(args.diagnostics.read_text(encoding="utf-8"))
    mh=digest(args.manifest)
    if (report.get("schema")!="edgelab-outcome-batch-v1" or report.get("status")!="TRAINING_LABELS_ONLY_NO_MODEL" or
        not report.get("training_only") or report.get("quote_features_allowed") or report.get("discovery_enabled") or
        report["feature_columns"]!=FEATURES or report["action_grid"]!=[list(a) for a in ACTIONS] or report["commission_round_trip_cents"]!=500 or
        [s["contract"] for s in report["sources"]]!=CONTRACTS or report["manifest_sha256"]!=mh or
        report["audit_sha256"]!=digest(args.audit) or audit.get("manifest_sha256")!=mh or
        manifest.get("schema")!="edgelab-tick-store-v1" or not manifest.get("training_only") or manifest.get("quote_features_allowed") or manifest.get("discovery_enabled") or
        audit.get("schema")!="edgelab-store-audit-v1" or audit.get("status")!="READBACK_MATCHED_CALENDAR_REVIEW_REQUIRED" or audit.get("quote_features_allowed") or
        diag.get("schema")!="edgelab-edge-diagnostics-v2" or diag.get("outcome_report_sha256")!=digest(args.report) or diag.get("reserved_contract_not_evaluated")!="ES 09-25"):
        raise ValueError("matched audited discovery sources required")
    for name in ("features.parquet","outcomes.parquet"):
        if digest(args.report.parent/name)!=report["outputs"][name]["sha256"]:
            raise ValueError("outcome hash mismatch")
    begin=time.perf_counter()
    data=[]
    for s,m,v in zip(report["sources"][:-1],manifest["sources"][:-1],audit["sources"][:-1],strict=True):
        d=load_contract(args.report.parent,s["contract"],s["counts"])
        enrich(d,m,v,args.manifest.parent)
        d["mapping"]=action_map(d["x"])
        data.append(d)
        print("Structural context built:",s["contract"],len(d["ts"]),flush=True)
    if len(data)!=7 or any(a["ts"][-1]+1800*SECOND>=b["ts"][0] for a,b in zip(data,data[1:])):
        raise ValueError("invalid chronological folds")
    books={(m,t):{1:Account(),2:Account()} for m in POLICIES for t in THRESHOLDS}
    folds=[]
    with threadpool_limits(limits=4):
        for k in range(3,7):
            train=data[:k]
            test=data[k]
            x=np.concatenate([d["struct"] for d in train])
            y=np.concatenate([target(d) for d in train])
            map_train=np.concatenate([d["mapping"] for d in train])
            adapt_y=np.take_along_axis(y,map_train,axis=1)
            z=test["struct"]
            predictions={
                "structure_fixed":scores("hist_gradient",x,y,z),
                "structure_adaptive":scores("hist_gradient",x,adapt_y,z),
                "time_fixed":scores("time_prior",x,y,z),
                "time_adaptive":scores("time_prior",x,adapt_y,z)}
            for m,pred in predictions.items():
                if not np.isfinite(pred).all():
                    raise ValueError("nonfinite model prediction")
                for t in THRESHOLDS:
                    act=mapped_choose(pred,t,test["mapping"] if m.endswith("adaptive") else None)
                    for slip in (1,2):
                        books[(m,t)][slip].run_fold(test,act,slip)
            folds.append({"test_contract":test["contract"],"train_observations":len(x),
                          "test_observations":len(z)})
            print("Completed fold:",test["contract"],flush=True)
    results=[]
    for (m,t),b in books.items():
        base,stress=b[1].report(),b[2].report()
        results.append({"model":m,"threshold_cents":t,"baseline":base,"stress":stress,
                        "screen":tier(base,stress)})
    # No automated promotion: development is reused. Compare controls in review.
    out={"schema":"edgelab-structure-discovery-v3","status":"DEVELOPMENT_ONLY_NO_PROMOTION",
         "revision":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
         "outcome_report_sha256":digest(args.report),"diagnostics_sha256":digest(args.diagnostics),
         "reserved_contract_not_evaluated":"ES 09-25","live_trading_enabled":False,
         "feature_columns":FEATURES+EXTRA,"budget":{"ml_fits":64,"policy_configurations":12,
             "no_trade_control_net_cents":0,"thresholds_cents":list(THRESHOLDS),
             "adaptive_stop_rule":"nearest of 12,16,24 ticks to 1.5 times trailing mean five-minute range"},
         "context_availability":[{"contract":d["contract"],"fractions":d["structure_availability"]} for d in data],
         "folds":folds,"results":results,"elapsed_seconds":round(time.perf_counter()-begin,3),
         "notes":["New context and adaptive action grouping are fixed before this run; same development folds have already been inspected.",
                  "Adaptive stop is bounded by the original grid; no new outcome simulation.",
                  "Missing context is NaN. Previous cash levels require immediately prior weekday and complete cash bars within same contract.",
                  "Shared-account screening inherits v1 shadow/prefix semantics; censor or breach invalidates the path.",
                  "Thresholds and tiers are preliminary; no reserve use or candidate promotion; exact replay and forward validation required.",
                  "Primary and secondary screens refer to aggregate four-fold baseline net, not proven yearly returns."]}
    args.output_dir.mkdir(parents=True,exist_ok=True)
    dest=args.output_dir/("edgelab-structure-v3-"+uuid.uuid4().hex[:12]+".json")
    with dest.open("x",encoding="utf-8") as f:
        json.dump(out,f,indent=2,allow_nan=False)
    print("Structure discovery report:",dest)


if __name__=="__main__":
    main()

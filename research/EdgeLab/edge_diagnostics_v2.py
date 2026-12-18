"""Diagnose failed v1 predictions without selecting a new trading policy."""
import argparse
import json
from pathlib import Path
import subprocess
import time
import uuid

import numpy as np
from threadpoolctl import threadpool_limits

from discovery_v1 import (ACTIONS, ACTIONS_BASE, FEATURES, CONTRACTS, CENSORED,
                          CLOSED, SECOND, digest, load_contract, target, scores)

MODELS=("ridge","hist_gradient","time_prior","time_vol_prior","unconditional")
BINS=(-np.inf,0,2000,4000,6000,np.inf)
BIN_NAMES=("negative","0_to_20","20_to_40","40_to_60","60_plus")
# Fixed ET research windows, not official exchange or London/Asia session definitions.
WINDOWS=("18:00-02:00","02:00-09:30","09:30-16:00","16:00-17:00")
PENALTIES=(-40000,-80000)


def vol_prior(x,y,z):
    """Training-only volatility terciles, fixed session hour, hierarchical shrinkage."""
    col=FEATURES.index("mean_range_12_ticks")
    tm=FEATURES.index("session_minutes")
    edges=np.quantile(x[:,col],[1/3,2/3])
    a=x[:,tm]//60
    b=z[:,tm]//60
    v=np.searchsorted(edges,x[:,col],side="right")
    w=np.searchsorted(edges,z[:,col],side="right")
    parent=scores("time_prior",x,y,z)
    pred=parent.copy()
    for hour in np.unique(b):
        for regime in range(3):
            train=(a==hour)&(v==regime)
            test=(b==hour)&(w==regime)
            if np.any(test):
                pred[test]=(y[train].sum(axis=0)+200*parent[test])/(train.sum()+200)
    return pred,edges.tolist()


def window_indices(x):
    m=x[:,FEATURES.index("minute_et")]
    return np.select([(m>=1080)|(m<120),(m>=120)&(m<570),
                      (m>=570)&(m<960),(m>=960)&(m<1020)],
                     [0,1,2,3],default=-1)


def avg(a):
    return float(np.mean(a)) if len(a) else None


def summarize(predicted,status,pnl,mask):
    status=status[mask]
    pnl=pnl[mask]
    predicted=predicted[mask]
    closed=np.isin(status,list(CLOSED))
    known=closed|(status=="NO_ENTRY")
    censored=np.isin(status,list(CENSORED))
    if not np.all(known|censored):
        raise ValueError("unknown status")
    return {"observations":int(len(status)),"closed":int(closed.sum()),
            "no_entry":int((status=="NO_ENTRY").sum()),"censored":int(censored.sum()),
            "predicted_mean_cents":avg(predicted),
            "observed_closed_mean_cents":avg(pnl[closed]),
            "known_attempt_mean_cents":avg(pnl[known]),
            "known_attempt_total_cents":int(pnl[known].sum()),
            "scenario_mean_cents":{str(p):avg(np.where(censored,p,pnl)) for p in PENALTIES}}


def selected_arrays(data,action,slip):
    j=2*action+slip-1
    i=np.arange(len(action))
    return data["status"][i,j],data["net_pnl_cents"][i,j]


def paired(data,action,control,mask):
    a,p=selected_arrays(data,action,2)
    b,q=selected_arrays(data,control,2)
    known=(~np.isin(a,list(CENSORED)))&(~np.isin(b,list(CENSORED)))&mask
    delta=p-q
    days=np.unique(data["session"][known])
    daily=[float(delta[known&(data["session"]==day)].mean()) for day in days]
    # Equal session weighting: descriptive only; not independent observations or a p-value.
    return {"paired_known":int(known.sum()),"paired_excluded":int(mask.sum()-known.sum()),
            "mean_delta_cents":avg(delta[known]),"sessions":len(days),
            "equal_session_mean_delta_cents":avg(daily),
            "positive_session_fraction":avg(np.asarray(daily)>0),
            "scenario_mean_delta_cents":{str(k):avg((np.where(np.isin(a,list(CENSORED)),k,p)-
                        np.where(np.isin(b,list(CENSORED)),k,q))[mask]) for k in PENALTIES}}


def diagnose(model,pred,data,control):
    if not np.isfinite(pred).all():
        raise ValueError("nonfinite score")
    action=np.argmax(pred,axis=1)
    best=pred[np.arange(len(action)),action]
    status,pnl=selected_arrays(data,action,2)
    bs,bp=selected_arrays(data,action,1)
    bins=np.searchsorted(BINS,best,side="right")-1
    windows=window_indices(data["x"])
    if np.any(windows<0):
        raise ValueError("unexpected session minute")
    all_status=data["status"][:,1::2]
    all_pnl=data["net_pnl_cents"][:,1::2]
    known=~np.isin(all_status,list(CENSORED))
    err=pred-all_pnl
    out={"model":model,"all_action_known_mae_cents":avg(np.abs(err[known])),
         "all_action_known_bias_cents":avg(err[known]),
         "all_action_known_count":int(known.sum()),
         "score_bins":{},"et_windows":{},"selected_action_counts":np.bincount(action,minlength=12).tolist()}
    for i,n in enumerate(BIN_NAMES):
        mask=bins==i
        out["score_bins"][n]={"stress":summarize(best,status,pnl,mask),
                              "baseline":summarize(best,bs,bp,mask),
                              "paired_vs_time_vol":paired(data,action,control,mask)}
    for i,n in enumerate(WINDOWS):
        # v1 lowest threshold fixed; do not select a session based on this table.
        mask=(windows==i)&(best>=2000)
        out["et_windows"][n]={"stress":summarize(best,status,pnl,mask),
                             "baseline":summarize(best,bs,bp,mask),
                             "paired_vs_time_vol":paired(data,action,control,mask)}
    return out


def run(report_path,v1_path,output_dir):
    report=json.loads(report_path.read_text(encoding="utf-8"))
    v1=json.loads(v1_path.read_text(encoding="utf-8"))
    root=report_path.parent
    if (report.get("schema")!="edgelab-outcome-batch-v1" or report.get("status")!="TRAINING_LABELS_ONLY_NO_MODEL" or
        not report.get("training_only") or report.get("quote_features_allowed") or report.get("discovery_enabled") or
        report["feature_columns"]!=FEATURES or report["action_grid"]!=[list(x) for x in ACTIONS] or
        report["commission_round_trip_cents"]!=500 or [s["contract"] for s in report["sources"]]!=CONTRACTS or
        v1.get("schema")!="edgelab-discovery-v1" or v1.get("outcome_report_sha256")!=digest(report_path) or
        v1.get("selected_for_confirmation") is not None or v1.get("reserved_contract_not_evaluated")!="ES 09-25"):
        raise ValueError("expected matched failed v1 and original training report")
    for name in ("features.parquet","outcomes.parquet"):
        if digest(root/name)!=report["outputs"][name]["sha256"]:
            raise ValueError("dataset hash mismatch")
    data=[load_contract(root,s["contract"],s["counts"]) for s in report["sources"][:-1]]
    if any(a["ts"][-1]+1800*SECOND>=b["ts"][0] for a,b in zip(data,data[1:])):
        raise ValueError("overlapping horizons")
    folds=[]
    begin=time.perf_counter()
    with threadpool_limits(limits=4):
        for k in range(3,7):
            test=data[k]
            x=np.concatenate([a["x"] for a in data[:k]])
            y=np.concatenate([target(a) for a in data[:k]])
            z=test["x"]
            cv,edges=vol_prior(x,y,z)
            control=np.argmax(cv,axis=1)
            predictions={"time_vol_prior":cv,"unconditional":np.broadcast_to(y.mean(axis=0),(len(z),12))}
            for name in ("ridge","hist_gradient","time_prior"):
                predictions[name]=scores(name,x,y,z)
            drift={name:{"train_p10_p50_p90":np.quantile(x[:,i],[.1,.5,.9]).tolist(),
                         "test_p10_p50_p90":np.quantile(z[:,i],[.1,.5,.9]).tolist()}
                   for i,name in enumerate(FEATURES)}
            folds.append({"test_contract":test["contract"],"observations":len(z),
                          "training_volatility_terciles_ticks":edges,"feature_drift":drift,
                          "models":[diagnose(name,predictions[name],test,control) for name in MODELS]})
            print("Diagnosed",test["contract"],flush=True)
    result={"schema":"edgelab-edge-diagnostics-v2","status":"DEVELOPMENT_DIAGNOSTICS_NO_PROMOTION",
            "outcome_report_sha256":digest(report_path),"v1_report_sha256":digest(v1_path),
            "revision":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
            "reserved_contract_not_evaluated":"ES 09-25","live_trading_enabled":False,
            "budget":{"repeated_ml_fits":96,"new_policy_searches":0,"models":list(MODELS),
                      "score_bins_cents":["<0","0-1999","2000-3999","4000-5999",">=6000"],
                      "censor_scenarios_cents":list(PENALTIES),"actions":[list(a) for a in ACTIONS_BASE]},
            "folds":folds,"elapsed_seconds":round(time.perf_counter()-begin,3),
            "notes":["Overlapping hypothetical decisions, not portfolio PnL or independent observations.",
                     "Known outcomes include zero for no-entry; censored labels excluded from known means and separately penalized in hypothetical scenarios.",
                     "Censor penalties are sensitivity assumptions, not bounds or actual losses.",
                     "Pair comparisons use same decision timestamps, stress costs and time/volatility control's best action even if negative.",
                     "Score bins and ET windows are descriptive; no policy selection or claims of significance.",
                     "No reserve rows decoded, no holdout use, no live trading."]}
    output_dir.mkdir(parents=True,exist_ok=True)
    dest=output_dir/("edgelab-edge-diagnostics-"+uuid.uuid4().hex[:12]+".json")
    with dest.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,allow_nan=False)
    print("Diagnostic report:",dest)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--report",type=Path,required=True)
    p.add_argument("--v1-report",type=Path,required=True)
    p.add_argument("--output-dir",type=Path,required=True)
    a=p.parse_args()
    run(a.report,a.v1_report,a.output_dir)


if __name__=="__main__":
    main()

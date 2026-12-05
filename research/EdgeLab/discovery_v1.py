"""Fixed-budget chronological policy discovery. Research only; no live orders."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import time
import uuid

import numpy as np
import pyarrow.parquet as pq
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from outcome_batch import FEATURES, ACTIONS

CONTRACTS=["ES 12-23","ES 03-24","ES 06-24","ES 09-24","ES 12-24",
           "ES 03-25","ES 06-25","ES 09-25"]
MODELS=("ridge","hist_gradient","time_prior")
THRESHOLDS=(2000,4000,6000) # integer cents predicted stressed expected PnL
CENSOR_TRAIN_SURROGATE=-40000 # sensitivity assumption, NOT an observed outcome
ACTIONS_BASE=[a[:4] for a in ACTIONS if a[4]==1]
CLOSED={"STOP_MARKET","TARGET_MARKET","TIME_MARKET","ACCOUNT_BREACH"}
CENSORED={"CENSORED_BOUNDARY","CENSORED_GAP","CENSORED_END"}
SECOND=1_000_000_000
ALLOWANCE=200000


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def load_contract(root,contract,expected):
    ft=pq.read_table(root/"features.parquet",filters=[("contract","=",contract)])
    lt=pq.read_table(root/"outcomes.parquet",filters=[("contract","=",contract)])
    n=ft.num_rows
    if n!=expected["features"] or lt.num_rows!=n*24 or lt.num_rows!=expected["outcomes"] or not n:
        raise ValueError("dataset row counts mismatch")
    ts=ft["decision_ns"].to_numpy()
    session=np.asarray(ft["session"].to_pylist())
    x=np.column_stack([ft[f].to_numpy() for f in FEATURES])
    if not np.isfinite(x).all() or np.any(np.diff(ts)<=0):
        raise ValueError("invalid causal features or ordering")
    if not np.array_equal(lt["decision_ns"].to_numpy(),np.repeat(ts,24)) or not np.array_equal(np.asarray(lt["session"].to_pylist()),np.repeat(session,24)):
        raise ValueError("label keys mismatch")
    for j,name in enumerate(("direction","stop_ticks","target_ticks","horizon_seconds","slippage_ticks_per_side")):
        if not np.array_equal(lt[name].to_numpy().reshape(n,24),np.broadcast_to(np.asarray(ACTIONS)[:,j],(n,24))):
            raise ValueError("action grid mismatch")
    names=("entry_ns","exit_ns","net_pnl_cents","mfe_net_cents","mae_net_cents","max_drawdown_cents")
    statuses=np.asarray(lt["status"].to_pylist()).reshape(n,24)
    if not set(np.unique(statuses)) <= CLOSED|CENSORED|{"NO_ENTRY"}:
        raise ValueError("unknown status")
    is_closed=np.isin(statuses,list(CLOSED))
    # Preserve nanosecond timestamps as integers, not floats.
    arrays={}
    for name in names:
        col=lt[name].combine_chunks()
        null=np.asarray(col.is_null()).reshape(n,24)
        if not np.array_equal(null,~is_closed):
            raise ValueError("outcome nullability mismatch: "+name)
        arrays[name]=col.fill_null(0).to_numpy().reshape(n,24)
    if np.any(is_closed & ((arrays["entry_ns"]<=ts[:,None]) | (arrays["exit_ns"]<arrays["entry_ns"]))):
        raise ValueError("noncausal label")
    pnl=arrays["net_pnl_cents"]
    mfe=arrays["mfe_net_cents"]
    mae=arrays["mae_net_cents"]
    dd=arrays["max_drawdown_cents"]
    if np.any(is_closed & ((mfe<np.maximum(0,pnl))|(mae>np.minimum(0,pnl))|(dd<-mae)|(dd<mfe-pnl)|(dd>mfe-mae))):
        raise ValueError("inconsistent equity excursion")
    # Known schedule filter, NOT future censoring filter. Reserve 35 minutes before close.
    keep=(x[:,FEATURES.index("session_minutes")]<=1345)
    return {"contract":contract,"ts":ts[keep],"session":session[keep],"x":x[keep],
            "status":statuses[keep],**{k:a[keep] for k,a in arrays.items()}}


def target(data):
    y=data["net_pnl_cents"][:,1::2].astype(float)
    status=data["status"][:,1::2]
    y[np.isin(status,list(CENSORED))]=CENSOR_TRAIN_SURROGATE
    return y # NO_ENTRY is zero; censored paths receive predeclared training penalty only.


def scores(model,x,y,z):
    if model=="time_prior":
        # Fixed 60-minute session buckets with shrinkage to unconditional mean.
        key=FEATURES.index("session_minutes")
        a=(x[:,key]//60).astype(int)
        b=(z[:,key]//60).astype(int)
        prior=y.mean(axis=0)
        out=np.empty((len(z),y.shape[1]))
        for k in np.unique(b):
            sample=y[a==k]
            out[b==k]=(sample.sum(axis=0)+100*prior)/(len(sample)+100)
        return out
    out=np.empty((len(z),y.shape[1]))
    for a in range(y.shape[1]):
        if model=="ridge":
            estimator=make_pipeline(StandardScaler(),Ridge(alpha=100.0))
        elif model=="hist_gradient":
            estimator=HistGradientBoostingRegressor(max_iter=60,max_leaf_nodes=15,
                min_samples_leaf=100,l2_regularization=10.0,early_stopping=False,random_state=816)
        else:
            raise ValueError(model)
        estimator.fit(x,y[:,a])
        out[:,a]=estimator.predict(z)
    return out


def choose(pred,threshold):
    best=np.argmax(pred,axis=1)
    return np.where(pred[np.arange(len(best)),best]>=threshold,best,-1)


class Account:
    """Observed-path screening, not an executable breach liquidation simulator."""
    def __init__(self):
        self.balance=0
        self.high=0
        self.dd=0
        self.busy_until=-1
        self.counts=Counter()
        self.gains=self.losses=0
        self.first_invalid=None
        self.prefix_pnl=0
        self.prefix_trades=0
        self.folds=[]

    def step(self,t,action,slip,data,i):
        if action<0:
            return
        if t<=self.busy_until:
            self.counts["busy_skips"]+=1
            return
        j=2*action+slip-1
        status=str(data["status"][i,j])
        self.counts["attempts"]+=1
        self.counts[status]+=1
        if status=="NO_ENTRY":
            self.busy_until=t+5*SECOND
            return
        if status in CENSORED:
            # Do not pretend no trade occurred. The certified account path
            # terminates; later observed-only diagnostics are explicitly shadow.
            if self.first_invalid is None:
                self.first_invalid={"decision_ns":t,"reason":status}
            self.busy_until=t+(ACTIONS_BASE[action][3]+60)*SECOND
            return
        if status not in CLOSED:
            raise ValueError("unexpected status")
        p,mfe,mae,dd=(int(data[k][i,j]) for k in ("net_pnl_cents","mfe_net_cents","mae_net_cents","max_drawdown_cents"))
        # Exact maximum observed DD for nonoverlapping known paths:
        # prior global peak to this trade minimum OR within-trade DD.
        trade_dd=max(self.high-(self.balance+mae),dd)
        self.dd=max(self.dd,trade_dd)
        if self.first_invalid is None:
            if trade_dd>=ALLOWANCE or status=="ACCOUNT_BREACH":
                self.first_invalid={"decision_ns":t,"reason":"TRAILING_BREACH_WITHIN_TRADE"}
            else:
                self.prefix_pnl+=p
                self.prefix_trades+=1
        self.high=max(self.high,self.balance+mfe)
        self.balance+=p
        self.busy_until=int(data["exit_ns"][i,j])
        self.counts["closed"]+=1
        self.counts["wins"]+=int(p>0)
        self.gains+=max(p,0)
        self.losses+=max(-p,0)

    def run_fold(self,data,actions,slip):
        before=self.balance
        cnt=self.counts.copy()
        for i,(t,a) in enumerate(zip(data["ts"],actions)):
            self.step(int(t),int(a),slip,data,i)
        self.folds.append({"contract":data["contract"],
            "observed_shadow_net_cents":self.balance-before,
            "attempts":self.counts["attempts"]-cnt["attempts"],
            "closed":self.counts["closed"]-cnt["closed"],
            "censored":sum(self.counts[s]-cnt[s] for s in CENSORED),
            "account_path_invalid_so_far":self.first_invalid is not None})

    def report(self):
        return {"observed_shadow_net_cents":self.balance,"observed_shadow_max_dd_cents":self.dd,
            "observed_shadow_profit_factor":self.gains/self.losses if self.losses else None,
            "counts":dict(self.counts),"first_invalid":self.first_invalid,
            "valid_completed_prefix_pnl_cents":self.prefix_pnl,"valid_completed_prefix_trades":self.prefix_trades,
            "full_path_certifiable_in_proxy":self.first_invalid is None,"folds":self.folds}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--report",type=Path,required=True)
    p.add_argument("--output-dir",type=Path,required=True)
    a=p.parse_args()
    report=json.loads(a.report.read_text(encoding="utf-8"))
    root=a.report.parent
    if (report.get("schema")!="edgelab-outcome-batch-v1" or report.get("status")!="TRAINING_LABELS_ONLY_NO_MODEL" or
        not report.get("training_only") or report.get("quote_features_allowed") or report.get("discovery_enabled") or
        report["feature_columns"]!=FEATURES or report["action_grid"]!=[list(x) for x in ACTIONS] or
        report["commission_round_trip_cents"]!=500 or [s["contract"] for s in report["sources"]]!=CONTRACTS):
        raise ValueError("unexpected training report")
    for n in ("features.parquet","outcomes.parquet"):
        if digest(root/n)!=report["outputs"][n]["sha256"]:
            raise ValueError("dataset hash mismatch")
    # Never decode reserved ES 09-25 rows into model input or evaluation.
    data=[load_contract(root,s["contract"],s["counts"]) for s in report["sources"][:-1]]
    if any(a["ts"][-1]+1800*SECOND>=b["ts"][0] for a,b in zip(data,data[1:])):
        raise ValueError("overlapping train/test horizons")
    names=[(m,t) for m in MODELS for t in THRESHOLDS]+[("no_trade",0)]
    books={n:{1:Account(),2:Account()} for n in names}
    fold_reports=[]
    begin=time.perf_counter()
    with threadpool_limits(limits=4):
        for k in range(3,7):
            train=data[:k]
            test=data[k]
            x=np.concatenate([v["x"] for v in train])
            y=np.concatenate([target(v) for v in train])
            fold_reports.append({"training_contracts":[v["contract"] for v in train],"test_contract":test["contract"],
                                 "train_observations":len(x),"test_observations":len(test["x"])})
            for model in MODELS:
                pred=scores(model,x,y,test["x"])
                if not np.isfinite(pred).all():
                    raise ValueError("nonfinite prediction")
                for threshold in THRESHOLDS:
                    actions=choose(pred,threshold)
                    for slip in (1,2):
                        books[(model,threshold)][slip].run_fold(test,actions,slip)
            for slip in (1,2):
                books[("no_trade",0)][slip].run_fold(test,np.full(len(test["x"]),-1),slip)
            print("Completed fold",test["contract"],flush=True)
    results=[]
    for (m,t),b in books.items():
        base,stress=b[1].report(),b[2].report()
        # Fixed preliminary gate, not annual or independent confirmation.
        gate=(m!="no_trade" and base["full_path_certifiable_in_proxy"] and stress["full_path_certifiable_in_proxy"] and
              base["observed_shadow_max_dd_cents"]<=150000 and stress["observed_shadow_max_dd_cents"]<200000 and
              stress["observed_shadow_net_cents"]>0 and base["observed_shadow_net_cents"]>0 and
              base["counts"].get("closed",0)>=100 and stress["counts"].get("closed",0)>=100 and
              all(f["observed_shadow_net_cents"]>0 for f in base["folds"]) and
              all(f["observed_shadow_net_cents"]>0 for f in stress["folds"]))
        results.append({"model":m,"threshold_cents":t,"baseline":base,"stress":stress,"preliminary_gate":gate})
    eligible=[r for r in results if r["preliminary_gate"] and r["model"]!="time_prior"]
    # ML must beat the strongest passing time-only control; no pass means no promotion.
    controls=[r for r in results if r["preliminary_gate"] and r["model"]=="time_prior"]
    control=max([r["stress"]["observed_shadow_net_cents"] for r in controls],default=0)
    eligible=[r for r in eligible if r["stress"]["observed_shadow_net_cents"]>control]
    winner=max(eligible,key=lambda r:r["stress"]["observed_shadow_net_cents"],default=None)
    selected={k:winner[k] for k in ("model","threshold_cents")} if winner else None
    try:
        revision=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    except (OSError,subprocess.CalledProcessError):
        revision=None
    out={"schema":"edgelab-discovery-v1","status":"DEVELOPMENT_WALK_FORWARD_ONLY",
         "outcome_report_sha256":digest(a.report),"revision":revision,
         "training_only":True,"quote_features_allowed":False,"live_trading_enabled":False,
         "reserved_contract_not_evaluated":"ES 09-25","folds":fold_reports,"results":results,
         "budget":{"ml_fits":96,"policy_configurations":10,"thresholds_cents":list(THRESHOLDS),
                   "censored_training_surrogate_cents":CENSOR_TRAIN_SURROGATE,
                   "threads":4,"seed":816},"selected_for_confirmation":selected,
         "elapsed_seconds":round(time.perf_counter()-begin,3),
         "notes":["Observed shadow metrics after breach or censored decision are diagnostic only, not surviving account PnL.",
                  "Censored selections terminate the certifiable prefix; shadow assumes occupation through horizon plus 60s.",
                  "Breach timing/liquidation price not reconstructed; any breach rejects the policy.",
                  "Account state carried across development folds separately for each cost scenario.",
                  "No annual target or payout claim; development folds were used for selection. Reserved confirmation is separate.",
                  "Same predicted action at each decision in baseline and stress; occupancy can differ.",
                  "Training labels from censored actions use fixed surrogate, never reported as observed profit.",
                  "Last-only fill proxy; no actual quote or latency validation."]}
    a.output_dir.mkdir(parents=True,exist_ok=True)
    dest=a.output_dir/("edgelab-discovery-"+uuid.uuid4().hex[:12]+".json")
    with dest.open("x",encoding="utf-8") as f:
        json.dump(out,f,indent=2,allow_nan=False)
    print("Discovery report:",dest)


if __name__=="__main__":
    main()

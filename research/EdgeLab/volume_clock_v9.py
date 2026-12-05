"""Fixed-volume versus fixed-time observation experiment. No deployment."""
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

from discovery_v1 import Account, CONTRACTS, CENSORED, digest, scores, choose, SECOND
from outcome_batch import MINUTE, STATUS, session_bounds
from audit_store import REVIEW_DATES, CUTOFF, window_ns
from session_discovery_v7 import path_label
from tick_intelligence_v8 import tick_features, TICK_FEATURES

# Cash session 09:30–15:00 ET in 30-minute slots. No choice of slots after results.
SLOTS=11
HORIZON=1800
STOP=16
TARGET=32
THRESHOLD=4000
MODES=("clock","volume")
FIELDS=("exit_ns","net_pnl_cents","mfe_net_cents","mae_net_cents","max_drawdown_cents")
FEATURES=("slot","minutes_into_slot","return_5_scaled","return_15_scaled",
          "return_60_scaled","range_5_scaled","range_15_scaled",
          "relative_volume_5","relative_records_5","location_60")+TICK_FEATURES


def slot_starts(lo):
    return lo+(930+np.arange(SLOTS,dtype=np.int64)*30)*MINUTE


def calibration_samples(ts,vol,lo):
    """Volume during the first 15 minutes of each fixed slot."""
    cum=np.r_[np.int64(0),np.cumsum(vol,dtype=np.int64)]
    starts=slot_starts(lo)
    a=np.searchsorted(ts,starts,side="left")
    b=np.searchsorted(ts,starts+15*MINUTE,side="left")
    return cum[b]-cum[a]


def volume_decision(ts,cum,start,threshold):
    """First record reaching fixed volume, in first 25 minutes.
    No threshold crossing => no decision. No dependence on future slot volume.
    cum has an initial zero. Timestamp ties retain source order; execution
    strictly after the triggering timestamp, and features strictly before it.
    """
    a=int(np.searchsorted(ts,start,side="left"))
    b=int(np.searchsorted(ts,start+25*MINUTE,side="left"))
    j=int(np.searchsorted(cum,cum[a]+threshold,side="left"))-1
    return int(ts[j]) if a<=j<b else None


def features_at(ts,px,vol,t,slot,start):
    """Causal 60-minute history. Reject a known prior gap, never a future gap."""
    a,b=map(int,np.searchsorted(ts,[t-60*MINUTE,t],side="left"))
    if b-a<2 or ts[a]-(t-60*MINUTE)>60*SECOND or t-ts[b-1]>60*SECOND:
        return None
    if np.any(np.diff(ts[a:b])>60*SECOND):
        return None
    p=px[a:b].astype(np.int64)
    v=vol[a:b].astype(np.float64)
    width=max(1,int(p.max()-p.min()))
    vals=[]
    for m in (5,15):
        j=int(np.searchsorted(ts,t-m*MINUTE,side="left"))-a
        if j<0 or j>=len(p):
            return None
        vals.append((p[-1]-p[j],int(p[j:].max()-p[j:].min()),float(v[j:].sum()),len(p)-j))
    r5,r15=vals
    x=[slot,(t-start)/MINUTE,r5[0]/width,r15[0]/width,(p[-1]-p[0])/width,
       r5[1]/width,r15[1]/width,12*r5[2]/v.sum(),12*r5[3]/len(p),
       (p[-1]-p.min())/width]
    return np.r_[x,tick_features(ts,px,vol,t)]


def read_sessions(source,audit,root):
    c=source["contract"]
    path=root/(c.replace(" ","_")+".parquet")
    if (audit["contract"]!=c or audit["status"]!="READBACK_MATCHED_MANIFEST" or
        digest(path)!=source["parquet_sha256"] or audit["parquet_sha256"]!=source["parquet_sha256"]):
        raise ValueError("source integrity mismatch")
    start,end=window_ns(source["window_start_utc"]),window_ns(source["window_end_exclusive_utc"])
    if not start<end<=CUTOFF:
        raise ValueError("invalid source window")
    for day,count in sorted(audit["session_records"].items()):
        lo,hi=session_bounds(day)
        if day in REVIEW_DATES or lo<start or hi>end:
            continue
        table=pq.read_table(path,columns=["timestamp_ns","last_ticks","volume"],
                            filters=[("timestamp_ns",">=",lo),("timestamp_ns","<",hi)])
        ts,px,vol=[table[k].to_numpy() for k in ("timestamp_ns","last_ticks","volume")]
        if len(ts)!=count or not len(ts):
            raise ValueError("session count mismatch")
        yield day,lo,hi,ts,px,vol


def calibrate(source,audit,root):
    samples=[]
    for _,lo,_,ts,_,vol in read_sessions(source,audit,root):
        samples.append(calibration_samples(ts,vol,lo))
    if len(samples)<20:
        raise ValueError("insufficient calibration sessions")
    thresholds=np.maximum(1,np.ceil(np.median(samples,axis=0))).astype(np.int64)
    return thresholds,len(samples)


def build(source,audit,root,thresholds):
    rows={m:[] for m in MODES}
    skipped={m:Counter() for m in MODES}
    sessions=0
    for day,lo,hi,ts,px,vol in read_sessions(source,audit,root):
        sessions+=1
        cum=np.r_[np.int64(0),np.cumsum(vol,dtype=np.int64)]
        empty=np.flatnonzero(np.bincount(((ts-lo)//MINUTE).astype(np.int64),
                                minlength=(hi-lo)//MINUTE)==0)
        for slot,start in enumerate(slot_starts(lo)):
            start=int(start)
            decisions={"clock":start+15*MINUTE,
                       "volume":volume_decision(ts,cum,start,int(thresholds[slot]))}
            for mode,t in decisions.items():
                if t is None:
                    skipped[mode]["volume_not_reached"]+=1
                    continue
                if t+(HORIZON+60)*SECOND>=lo+1320*MINUTE:
                    raise ValueError("decision horizon exceeds cash close")
                x=features_at(ts,px,vol,t,slot,start)
                if x is None:
                    skipped[mode]["prior_gap"]+=1
                    continue
                j=np.searchsorted(empty,(t-lo)//MINUTE)
                end=min(int(lo+empty[j]*MINUTE) if j<len(empty) else hi,lo+1320*MINUTE)
                status=[]
                vals={k:[] for k in FIELDS}
                for direction in (1,-1):
                    for slip in (1,2):
                        code,i,p,mfe,mae,dd=path_label(ts,px,t,end,direction,STOP,TARGET,HORIZON,slip)
                        status.append(STATUS[code])
                        for k,value in zip(FIELDS,(int(ts[i]) if i>=0 else 0,p,mfe,mae,dd)):
                            vals[k].append(value)
                rows[mode].append({"key":day+":"+str(slot),"ts":t,"x":x,"status":status,**vals})
    data={}
    diagnostics={}
    for mode,rr in rows.items():
        d={"contract":source["contract"],"key":np.array([r["key"] for r in rr]),
           "ts":np.array([r["ts"] for r in rr],dtype=np.int64),
           "x":np.array([r["x"] for r in rr],dtype=float).reshape(-1,len(FEATURES)),
           "status":np.array([r["status"] for r in rr],dtype="U24").reshape(-1,4),
           **{k:np.array([r[k] for r in rr],dtype=np.int64).reshape(-1,4) for k in FIELDS}}
        if not len(d["ts"]) or np.any(np.diff(d["ts"])<=0) or len(set(d["key"]))!=len(d["key"]):
            raise ValueError("invalid observation order")
        if len(rr)+sum(skipped[mode].values())!=sessions*SLOTS:
            raise ValueError("slot reconciliation")
        data[mode]=d
        diagnostics[mode]={"observations":len(rr),"skipped":dict(skipped[mode]),
                           "label_status":dict(Counter(d["status"].ravel().tolist()))}
    return data,{"contract":source["contract"],"sessions":sessions,"scheduled_slots":sessions*SLOTS,**diagnostics}


class VolumeAccount(Account):
    def step(self,t,action,slip,data,i):
        before=self.counts["attempts"]
        super().step(t,action,slip,data,i)
        if self.counts["attempts"]!=before and str(data["status"][i,2*action+slip-1]) in CENSORED:
            self.busy_until=t+(HORIZON+60)*SECOND


def target(d):
    y=d["net_pnl_cents"][:,1::2].astype(float)
    y[np.isin(d["status"][:,1::2],list(CENSORED))]=-40000
    return y


def diagnostic(d,pred):
    known=~np.isin(d["status"][:,1::2],list(CENSORED))
    p=d["net_pnl_cents"][:,1::2]
    i=np.arange(len(p))
    a=np.argmax(pred,axis=1)
    mask=known[i,a]
    return {"known_action_count":int(known.sum()),
            "mae_cents":float(np.abs(pred-p)[known].mean()) if known.any() else None,
            "greedy_known_count":int(mask.sum()),
            "greedy_known_mean_cents":float(p[i,a][mask].mean()) if mask.any() else None}


def paired(data,predictions):
    """Same session/slot, different decision times; diagnostic, not causal attribution."""
    a,b=(data[m] for m in MODES)
    keys,i,j=np.intersect1d(a["key"],b["key"],return_indices=True)
    ia=np.argmax(predictions["clock"][i],axis=1)*2+1
    ib=np.argmax(predictions["volume"][j],axis=1)*2+1
    keep=~np.isin(a["status"][i,ia],list(CENSORED)) & ~np.isin(b["status"][j,ib],list(CENSORED))
    delta=b["net_pnl_cents"][j,ib]-a["net_pnl_cents"][i,ia]
    return {"matched_slots":len(keys),"paired_known":int(keep.sum()),
            "paired_unknown":int((~keep).sum()),
            "mean_volume_minus_clock_cents":float(delta[keep].mean()) if keep.any() else None,
            "median_volume_decision_minus_clock_seconds":float(np.median((b["ts"][j]-a["ts"][i])/SECOND)) if len(keys) else None}


def run(manifest_path,audit_path,v8_path,output_dir):
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    audit=json.loads(audit_path.read_text(encoding="utf-8"))
    v8=json.loads(v8_path.read_text(encoding="utf-8"))
    mh,ah=digest(manifest_path),digest(audit_path)
    if (manifest.get("schema")!="edgelab-tick-store-v1" or not manifest.get("training_only") or
        manifest.get("quote_features_allowed") or manifest.get("discovery_enabled") or
        audit.get("schema")!="edgelab-store-audit-v1" or
        audit.get("status")!="READBACK_MATCHED_CALENDAR_REVIEW_REQUIRED" or
        audit.get("quote_features_allowed") or audit.get("manifest_sha256")!=mh or
        any([s["contract"] for s in o["sources"]]!=CONTRACTS for o in (manifest,audit)) or
        v8.get("schema")!="edgelab-tick-intelligence-v8" or
        v8.get("status")!="REUSED_DEVELOPMENT_ABLATION_NO_PROMOTION" or
        v8.get("manifest_sha256")!=mh or v8.get("audit_sha256")!=ah or
        v8.get("reserved_contract_not_evaluated")!="ES 09-25"):
        raise ValueError("matched audited store and v8 report required")
    begin=time.perf_counter()
    thresholds,n=calibrate(manifest["sources"][0],audit["sources"][0],manifest_path.parent)
    data=[]
    coverage=[]
    for s,a in zip(manifest["sources"][:7],audit["sources"][:7],strict=True):
        d,r=build(s,a,manifest_path.parent,thresholds)
        data.append(d)
        coverage.append(r)
        print("Volume clock:",s["contract"],r["clock"]["observations"],r["volume"]["observations"],flush=True)
    for mode in MODES:
        if any(a[mode]["ts"][-1]+(HORIZON+60)*SECOND>=b[mode]["ts"][0] for a,b in zip(data,data[1:])):
            raise ValueError("overlapping train/test horizons")
    books={m:{s:VolumeAccount() for s in (1,2)} for m in MODES}
    folds=[]
    with threadpool_limits(limits=4):
        for k in range(3,7):
            preds={}
            row={"test_contract":data[k]["clock"]["contract"]}
            # First contract calibrates observation clock only, not model targets.
            for mode in MODES:
                train=[d[mode] for d in data[1:k]]
                test=data[k][mode]
                x=np.concatenate([d["x"] for d in train])
                y=np.concatenate([target(d) for d in train])
                p=scores("hist_gradient",x,y,test["x"])
                if not np.isfinite(p).all():
                    raise ValueError("nonfinite predictions")
                preds[mode]=p
                act=choose(p,THRESHOLD)
                for slip,book in books[mode].items():
                    book.run_fold(test,act,slip)
                row[mode]={"train_observations":len(x),"test_observations":len(p),**diagnostic(test,p)}
            row["paired_slots"]=paired(data[k],preds)
            folds.append(row)
            print("Completed fold:",row["test_contract"],flush=True)
    out={"schema":"edgelab-volume-clock-v9","status":"REUSED_DEVELOPMENT_CLOCK_COMPARISON_NO_PROMOTION",
         "revision":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
         "manifest_sha256":mh,"audit_sha256":ah,"v8_sha256":digest(v8_path),
         "reserved_contract_not_evaluated":"ES 09-25","live_trading_enabled":False,
         "calibration":{"contract":CONTRACTS[0],"sessions":n,"volume_thresholds":thresholds.tolist()},
         "budget":{"ml_fits":16,"policies":2,"slots_per_session":SLOTS,"features":list(FEATURES),
                   "stop_ticks":STOP,"target_ticks":TARGET,"horizon_seconds":HORIZON,"threshold_cents":THRESHOLD},
         "coverage":coverage,"folds":folds,
         "results":{m:{"baseline":b[1].report(),"stress":b[2].report()} for m,b in books.items()},
         "elapsed_seconds":round(time.perf_counter()-begin,3),
         "notes":["Fixed 30-minute cash-session slots 09:30–15:00 ET. Clock at +15m; volume threshold crossing before +25m; no crossing means no opportunity.",
                  "Thresholds fixed from median first-15-minute volume by slot in ES 12-23 only. Calibration contract not used for ML fitting.",
                  "Same feature definitions, fixed bracket, cost model, prediction threshold and expanding chronological evaluation. No search over volume thresholds or exits.",
                  "Different observation times and coverage; matched-slot greedy outcomes are descriptive, not independent, not portfolio PnL or proof of causal improvement.",
                  "No future prices or volume enter features. Source records and volume, not genuine aggressor/order book. Path-aware censoring; censored training targets use -400 USD surrogate.",
                  "Account failure invalidates subsequent shadow results. No-trade control zero. Reused development data, no reserve access, no promotion."]}
    output_dir.mkdir(parents=True,exist_ok=True)
    dest=output_dir/("edgelab-volume-clock-v9-"+uuid.uuid4().hex[:12]+".json")
    with dest.open("x",encoding="utf-8") as f:
        json.dump(out,f,indent=2,allow_nan=False)
    print("Volume clock report:",dest)
    return dest


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("manifest","audit","v8-report","output-dir"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    run(a.manifest,a.audit,a.v8_report,a.output_dir)


if __name__=="__main__":
    main()

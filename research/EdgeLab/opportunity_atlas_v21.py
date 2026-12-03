"""Market-response Atlas: causal context ablation, not an executable strategy."""
import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path
import subprocess
import time
import uuid
import zipfile

import numpy as np
from numba import njit
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from discovery_v1 import CONTRACTS, digest, SECOND
from outcome_batch import MINUTE
from opportunity_atlas import validate_manifest, sequence_grid, sequences_at, compact
from volume_clock_v9 import read_sessions

HORIZONS=(60,300,900,1800,3600)
PRIMARY=2
DELAY=250_000_000
GAP=60*SECOND
COSTS=(3000,5500)
GATE_TICKS=6.0  # $75 gross, $20 stressed expected net
SEED=816
STATUSES=("OBSERVED","NO_ENTRY","CENSORED_GAP","CENSORED_END","CENSORED_EXIT_WAIT")
EXTRA_NAMES=("overnight_return","distance_overnight_high","distance_overnight_low",
    "cash_return","distance_cash_high","distance_cash_low","cash_context_available",
    "prior_cash_close_distance","prior_cash_high_distance","prior_cash_low_distance",
    "prior_cash_return","prior_cash_range","prior_cash_poc_distance","prior_cash_vwap_distance",
    "prior_cash_available","prior_calendar_age","three_cash_return_mean","three_cash_range_mean",
    "three_cash_high_distance","three_cash_low_distance","three_cash_available",
    "rolling_60_poc_distance","rolling_60_vwap_distance","rolling_60_volume_rank",
    "rolling_60_value_area_position","rolling_60_relative_volume","overnight_context_available")
MODELS=("flat","time_prior","ridge_local","ridge_context","boost_local","boost_context")


@njit(cache=True)
def response_path(ts,px,t):
    """Fixed horizons from first eligible raw Last print; no assumed fills.
    Preserve resolved short horizons even if a later path becomes unknown.
    Column 0: signed terminal ticks; 1: nonnegative up excursion; 2: down
    excursion magnitude. Extrema include entry and exit prints.
    """
    hs=np.array((60,300,900,1800,3600),dtype=np.int64)
    status=np.full(len(hs),3,dtype=np.int8)
    vals=np.zeros((len(hs),3),dtype=np.int64)
    exit_ns=np.zeros(len(hs),dtype=np.int64)
    ready=t+DELAY
    a=np.searchsorted(ts,ready,side="right")
    if a==0 or a>=len(ts):
        return status,vals,0,exit_ns
    if ts[a]-ts[a-1]>GAP:
        status[:]=2
        return status,vals,0,exit_ns
    if ts[a]>ready+5*SECOND:
        status[:]=1
        return status,vals,0,exit_ns
    base=int(px[a])
    up=down=0
    k=0
    for j in range(a,len(ts)):
        if j>a and ts[j]-ts[j-1]>GAP:
            status[k:]=2
            break
        move=int(px[j])-base
        up=max(up,move)
        down=max(down,-move)
        while k<len(hs) and ts[j]>=ts[a]+hs[k]*SECOND:
            if ts[j]>ts[a]+hs[k]*SECOND+5*SECOND:
                status[k]=4
            else:
                status[k]=0
                vals[k,0]=move
                vals[k,1]=up
                vals[k,2]=down
                exit_ns[k]=ts[j]
            k+=1
        if k==len(hs):
            break
    return status,vals,int(ts[a]),exit_ns


def profile(p,v):
    """Reported Last volume only. 70% contiguous value area around POC.
    Deterministic lower-price tie break. Input prices in integer ticks.
    """
    p=p.astype(np.int64)
    low=int(p.min())
    hist=np.bincount(p-low,weights=v.astype(np.float64))
    total=float(hist.sum())
    if total<=0:
        raise ValueError("nonpositive volume")
    poc=int(np.argmax(hist))
    left=right=poc
    accumulated=hist[poc]
    while accumulated<.7*total:
        l=hist[left-1] if left>0 else -1
        r=hist[right+1] if right+1<len(hist) else -1
        if l>=r:
            left-=1
            accumulated+=hist[left]
        else:
            right+=1
            accumulated+=hist[right]
    return low,poc+low,float(np.dot(hist,np.arange(len(hist))+low)/total),left+low,right+low,hist


def session_summary(ts,px,vol,lo,day):
    a,b=np.searchsorted(ts,[lo+930*MINUTE,lo+1320*MINUTE],side="left")
    if b<=a:
        return None
    p=px[a:b].astype(np.int64)
    if (ts[a]-(lo+930*MINUTE)>GAP or lo+1320*MINUTE-ts[b-1]>GAP
        or np.any(np.diff(ts[a:b])>GAP)):
        return None
    _,poc,vwap,_,_,_=profile(p,vol[a:b])
    return {"day":day,"open":int(p[0]),"close":int(p[-1]),"high":int(p.max()),
            "low":int(p.min()),"poc":poc,"vwap":vwap}


def context_at(ts,px,vol,lo,t,scale,prior,day):
    """All indices strictly before decision; prior is completed eligible cash sessions
    of the SAME contract, never stitched across rollovers. Missing masks explicit.
    """
    a,b,c=np.searchsorted(ts,[lo,lo+930*MINUTE,t],side="left")
    if c<=a or ts[c-1]<t-GAP:
        return None
    p=int(px[c-1])
    on_ok=bool(b>a and ts[a]-lo<=GAP and lo+930*MINUTE-ts[b-1]<=GAP
               and not np.any(np.diff(ts[a:b])>GAP))
    if on_ok:
        on=px[a:b].astype(np.int64)
        x=[(on[-1]-on[0])/scale,(p-on.max())/scale,(p-on.min())/scale]
    else:
        x=[0.,0.,0.]
    cash=px[b:c].astype(np.int64)
    cash_ok=bool(c>b and ts[b]-(lo+930*MINUTE)<=GAP
                 and not np.any(np.diff(ts[b:c])>GAP))
    x.extend([(p-cash[0])/scale,(p-cash.max())/scale,(p-cash.min())/scale,1.]
             if cash_ok else [0.,0.,0.,0.])
    latest=prior[-1] if prior else None
    age=(date.fromisoformat(day)-date.fromisoformat(latest["day"])).days if latest else 0
    if latest and not 0<age<=7:
        latest=None
    if latest:
        x.extend([(p-latest[k])/scale for k in ("close","high","low")])
        x.extend([(latest["close"]-latest["open"])/scale,
                  (latest["high"]-latest["low"])/scale,
                  (p-latest["poc"])/scale,(p-latest["vwap"])/scale,1.,float(age)])
    else:
        x.extend([0.]*9)
    recent=prior[-3:]
    if latest and len(recent)==3 and (date.fromisoformat(day)-date.fromisoformat(recent[0]["day"])).days<=14:
        x.extend([float(np.mean([r["close"]-r["open"] for r in recent]))/scale,
                  float(np.mean([r["high"]-r["low"] for r in recent]))/scale,
                  (p-max(r["high"] for r in recent))/scale,(p-min(r["low"] for r in recent))/scale,1.])
    else:
        x.extend([0.]*5)
    j=int(np.searchsorted(ts,t-60*MINUTE,side="left"))
    low,poc,vwap,vl,vh,hist=profile(px[j:c],vol[j:c])
    ix=p-low
    value=hist[ix]
    rank=(np.sum(hist<value)+.5*np.sum(hist==value))/len(hist)
    k=int(np.searchsorted(ts,t-5*MINUTE,side="left"))
    rel=12*float(vol[k:c].sum(dtype=np.int64))/float(hist.sum())
    x.extend([(p-poc)/scale,(p-vwap)/scale,float(rank),(p-vl)/max(1,vh-vl),rel])
    x.append(float(on_ok))
    return np.asarray(x,dtype=np.float32)


def build(source,audit,root):
    rows=[]
    prior=[]
    counts=Counter()
    for day,lo,hi,ts,px,vol in read_sessions(source,audit,root):
        counts["sessions"]+=1
        grids=[sequence_grid(ts,px,vol,lo,hi,s) for s in (1,10,60)]
        gaps=ts[1:][np.diff(ts)>GAP]
        # Common opportunity grid; 60m final label remains within cash hours.
        for minute in range(930,1260,5):
            counts["scheduled"]+=1
            t=int(lo+minute*MINUTE)
            seq=sequences_at(grids,minute)
            if seq is None or np.searchsorted(gaps,t,side="left")!=np.searchsorted(gaps,t-60*MINUTE,side="right"):
                counts["missing_local"]+=1
                continue
            scale=max(1.,float(seq[:,11].mean()))  # mean completed 1m range (ticks)
            ctx=context_at(ts,px,vol,lo,t,scale,prior,day)
            if ctx is None:
                counts["missing_context"]+=1
                continue
            counts["overnight_context_masked"]+=int(ctx[-1]==0)
            counts["cash_context_masked_after_open"]+=int(minute>930 and ctx[6]==0)
            status,vals,entry,exit_ns=response_path(ts,px,t)
            if np.any(exit_ns>=lo+1320*MINUTE):
                raise ValueError("response crossed cash close")
            rows.append((t,day,minute-930,seq,scale,ctx,status,vals,entry,exit_ns))
        # Update only AFTER all decisions for this session have been produced.
        summary=session_summary(ts,px,vol,lo,day)
        if summary is None:
            counts["unavailable_prior_cash_summary"]+=1
            prior=[]  # do not silently bridge a known incomplete eligible session
        else:
            prior.append(summary)
            prior=prior[-3:]
    if not rows:
        raise ValueError("no eligible observations")
    x=np.stack([r[3] for r in rows])
    minute=np.asarray([r[2] for r in rows],dtype=np.int32)
    scale=np.asarray([r[4] for r in rows],dtype=np.float32)
    local,names=compact(x,minute)
    # Normalize directional/range features by one causal common volatility scale.
    norm=local.copy()
    for k,name in enumerate(names):
        if name.endswith(("net_ticks","mean_range")):
            norm[:,k]/=scale
    local=np.column_stack((norm,np.log1p(scale))).astype(np.float32)
    names=[name+"_scaled" if name.endswith(("net_ticks","mean_range")) else name for name in names]+["log_mean_1m_range"]
    out={"contract":source["contract"],"ts":np.asarray([r[0] for r in rows],dtype=np.int64),
        "session":np.asarray([r[1] for r in rows]),"minute":minute,"scale":scale,
        "local":local,"context":np.stack([r[5] for r in rows]),"status":np.stack([r[6] for r in rows]),
        "path_ticks":np.stack([r[7] for r in rows]),"entry_ns":np.asarray([r[8] for r in rows],dtype=np.int64),
        "exit_ns":np.stack([r[9] for r in rows])}
    if not np.isfinite(local).all() or not np.isfinite(out["context"]).all() or np.any(np.diff(out["ts"])<=0):
        raise ValueError("invalid causal feature data")
    return out,dict(counts),names


def target(d):
    s=d["status"][:,PRIMARY]
    return d["path_ticks"][:,PRIMARY,0]/d["scale"],s<=1


def features(d,context):
    return np.column_stack((d["local"],d["context"])) if context else d["local"]


def dist(d):
    out={}
    for k,h in enumerate(HORIZONS):
        s=d["status"][:,k]
        observed=s==0
        r=d["path_ticks"][observed,k]
        scale=d["scale"][observed]
        out[str(h)]={"status_counts":{STATUSES[int(a)]:int(b) for a,b in zip(*np.unique(s,return_counts=True))},
            "observed":int(observed.sum()),
            "mean_return_ticks":float(r[:,0].mean()) if len(r) else None,
            "median_up_excursion_ticks":float(np.median(r[:,1])) if len(r) else None,
            "median_down_excursion_ticks":float(np.median(r[:,2])) if len(r) else None,
            "median_abs_return_scaled":float(np.median(np.abs(r[:,0])/scale)) if len(r) else None}
    return out


def prior_prediction(train,test):
    m=np.concatenate([d["minute"] for d in train])
    y=np.concatenate([target(d)[0] for d in train])
    mask=np.concatenate([target(d)[1] for d in train])
    avg=float(y[mask].mean())
    p=np.full(len(test["ts"]),avg)
    for bucket in range(11):
        v=y[mask&(m//30==bucket)]
        p[test["minute"]//30==bucket]=(v.sum()+100*avg)/(len(v)+100)
    return p


def fit_predict(train,test,kind,context):
    x=np.concatenate([features(d,context) for d in train])
    y=np.concatenate([target(d)[0] for d in train])
    mask=np.concatenate([target(d)[1] for d in train])
    if mask.sum()<1000:
        raise ValueError("insufficient known training labels")
    if kind=="ridge":
        model=make_pipeline(StandardScaler(),Ridge(alpha=100.))
    else:
        model=HistGradientBoostingRegressor(max_iter=100,max_leaf_nodes=15,
            min_samples_leaf=200,l2_regularization=10.,learning_rate=.05,
            early_stopping=False,random_state=SEED)
    model.fit(x[mask],y[mask])
    return model.predict(features(test,context))


def metrics(d,p):
    y,known=target(d)
    if not known.any():
        raise ValueError("no known primary test responses")
    actual=d["path_ticks"][:,PRIMARY,0]
    status=d["status"][:,PRIMARY]
    pred=p*d["scale"]
    action=np.where(np.abs(pred)>=GATE_TICKS,np.sign(pred),0).astype(np.int8)
    observed=status==0
    selected=action!=0
    direction_mask=observed&(actual!=0)
    chosen=selected&known
    gross=action*actual*1250
    gross=np.where(chosen,gross,0)
    pnl={name:gross-cost*(selected&observed) for name,cost in zip(("baseline","stress"),COSTS)}
    report={"known":int(known.sum()),"unknown":int((~known).sum()),
        "mae_ticks":float(np.abs(pred[known]-actual[known]).mean()),
        "mae_scaled":float(np.abs(p[known]-y[known]).mean()),
        "mse_scaled":float(np.mean((p[known]-y[known])**2)),
        "direction_accuracy_nonzero":float(np.mean(np.sign(pred[direction_mask])==np.sign(actual[direction_mask]))) if direction_mask.any() else None,
        "selected":int(selected.sum()),"selected_known":int(chosen.sum()),
        "selected_unknown":int((selected&~known).sum()),"selected_observed":int((selected&observed).sum()),
        "selected_no_entry":int((selected&(status==1)).sum()),
        "selected_mean_predicted_abs_ticks":float(np.abs(pred[selected]).mean()) if selected.any() else None,
        "selected_mean_gross_cents":float(gross[chosen].mean()) if chosen.any() else None,
        "selected_mean_baseline_cents":float(pnl["baseline"][chosen].mean()) if chosen.any() else None,
        "selected_mean_stress_cents":float(pnl["stress"][chosen].mean()) if chosen.any() else None,
        "calibration":[]}
    for lo,hi in ((0,2),(2,4),(4,6),(6,10),(10,np.inf)):
        m=known&(np.abs(pred)>=lo)&(np.abs(pred)<hi)
        report["calibration"].append({"abs_prediction_ticks":[lo,hi if np.isfinite(hi) else None],
            "known":int(m.sum()),"mean_predicted_abs_ticks":float(np.abs(pred[m]).mean()) if m.any() else None,
            "mean_directional_realized_ticks":float((np.sign(pred[m])*actual[m]).mean()) if m.any() else None})
    # Overlapping markouts; no sum described as strategy PnL. Unknown rows remain separate.
    return report,action


def paired(d,a,b):
    """Paired absolute-error change; positive = new context improves.
    Resample whole sessions, not individual overlapping observations.
    """
    y,k=target(d)
    if not k.any():
        raise ValueError("no jointly known responses")
    delta=np.abs(a-y)-np.abs(b-y)
    days=np.unique(d["session"])
    sums=np.array([delta[k&(d["session"]==day)].sum() for day in days])
    counts=np.array([(k&(d["session"]==day)).sum() for day in days])
    rng=np.random.default_rng(SEED)
    ids=rng.integers(0,len(days),size=(400,len(days)))
    den=counts[ids].sum(axis=1)
    estimates=sums[ids].sum(axis=1)/np.maximum(1,den)
    return {"known":int(k.sum()),"mean_scaled_mae_improvement":float(delta[k].mean()),
        "session_bootstrap_percentiles_2_5_50_97_5":np.percentile(estimates[den>0],[2.5,50,97.5]).tolist()}


def run(manifest_path,audit_path,output_dir):
    start=time.perf_counter()
    m=json.loads(manifest_path.read_text(encoding="utf-8"))
    a=json.loads(audit_path.read_text(encoding="utf-8"))
    mh,ah=digest(manifest_path),digest(audit_path)
    validate_manifest(m,a,mh)
    dest=output_dir/("response-v21-"+uuid.uuid4().hex[:12])
    dest.mkdir(parents=True,exist_ok=False)
    data=[]
    sources=[]
    for s,v in zip(m["sources"][:7],a["sources"][:7],strict=True):
        d,c,names=build(s,v,manifest_path.parent)
        # Conservative 14 calendar days is feature-history maximum, but
        # multi-session context resets within each contract; no cross-roll inputs.
        if data and data[-1]["ts"][-1]+3600*SECOND+10*SECOND>=d["ts"][0]-60*MINUTE:
            raise ValueError("contract windows overlap")
        data.append(d)
        sources.append({"contract":s["contract"],"counts":c,"observations":len(d["ts"]),
            "response_distribution":dist(d)})
        print("Response Atlas built:",s["contract"],len(d["ts"]),flush=True)
    folds=[]
    with threadpool_limits(limits=4):
        for k in range(3,7):
            train,test=data[:k],data[k]
            preds={"flat":np.zeros(len(test["ts"])),"time_prior":prior_prediction(train,test)}
            for kind in ("ridge","boost"):
                for context in (False,True):
                    name=kind+("_context" if context else "_local")
                    preds[name]=fit_predict(train,test,kind,context)
            reports={}
            for name,p in preds.items():
                if not np.isfinite(p).all():
                    raise ValueError("nonfinite prediction")
                reports[name],act=metrics(test,p)
                test["prediction_"+name]=p
                test["decision_"+name]=act
            folds.append({"contract":test["contract"],"training_contracts":[d["contract"] for d in train],
                "training_known":sum(int(target(d)[1].sum()) for d in train),
                "models":reports,"paired_context_vs_local":{kind:paired(test,preds[kind+"_local"],preds[kind+"_context"])
                                                              for kind in ("ridge","boost")},
                "paired_context_vs_time_prior":{kind:paired(test,preds["time_prior"],preds[kind+"_context"])
                                                               for kind in ("ridge","boost")}})
            print("Completed response fold:",test["contract"],flush=True)
    pooled={key:np.concatenate([d[key] for d in data[3:]])
            for key in ("ts","session","scale","status","path_ticks")}
    aggregate={name:metrics(pooled,np.concatenate([d["prediction_"+name] for d in data[3:]]))[0]
               for name in MODELS}
    pooled_pairs={kind:paired(pooled,np.concatenate([d["prediction_"+kind+"_local"] for d in data[3:]]),
                                  np.concatenate([d["prediction_"+kind+"_context"] for d in data[3:]]))
                  for kind in ("ridge","boost")}
    common=np.concatenate([(d["context"][:,-1]==1)&((d["minute"]==0)|(d["context"][:,6]==1)) for d in data[3:]])
    original_support={key:value[common] for key,value in pooled.items()}
    support_metrics={name:metrics(original_support,np.concatenate([d["prediction_"+name] for d in data[3:]])[common])[0]
                     for name in MODELS} if common.any() and target(original_support)[1].any() else None
    for d,s in zip(data,sources,strict=True):
        path=dest/(d["contract"].replace(" ","_")+".npz")
        np.savez_compressed(path,**{k:v for k,v in d.items() if k!="contract"})
        s.update({"file":path.name,"sha256":digest(path)})
    out={"schema":"edgelab-opportunity-atlas-v2.1","status":"REUSED_DEVELOPMENT_RESPONSE_ONLY",
        "revision":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
        "manifest_sha256":mh,"audit_sha256":ah,"reserved_contract_not_evaluated":"ES 09-25",
        "live_trading_enabled":False,"horizons_seconds":list(HORIZONS),"primary_horizon_seconds":HORIZONS[PRIMARY],
        "decision_grid_minutes":5,"decision_window_et":"09:30–14:55","entry_delay_ms":250,
        "entry_exit_wait_seconds":5,"local_features":names,"additional_context_features":list(EXTRA_NAMES),
        "status_codes":list(STATUSES),"path_columns":["return_ticks","up_excursion_ticks","down_excursion_ticks"],
        "cost_proxies_cents":list(COSTS),"gate_gross_ticks":GATE_TICKS,"model_fits":16,
        "sources":sources,"folds":folds,"aggregate_models":aggregate,
        "aggregate_paired_context_vs_local":pooled_pairs,"original_eligibility_test_rows":int(common.sum()),
        "original_eligibility_subset_models":support_metrics,"elapsed_seconds":round(time.perf_counter()-start,3),
        "notes":["No strategy PnL or drawdown simulated. All markouts may overlap; no automatic promotion.",
            "Fixed clock grid, not on-each-tick signals; only 15m model fitting, other horizons descriptive.",
            "Raw Last reference entry/exit prints, no bracket or actual fills. 250ms delay, 5s wait, gaps >60s unknown; cost proxies deducted once on observed selected marks.",
            "Target is signed terminal ticks / mean previous 60 completed 1m ranges (floor one tick), no-entry zero, unknown excluded and counted.",
            "Both model variants use identical eligible observations, target, algorithm and hyperparameters; added context only differs.",
            "V2.1 masks unavailable overnight or cash context instead of rejecting the decision; original 60s gap rule unchanged. Zero placeholders have availability indicators; no assertion that gaps prove lost trades. Local eligibility and response labeling unchanged.",
            "Prior cash summaries are preceding eligible complete sessions of same contract (not necessarily yesterday); reset at contract boundary and known invalid cash summary. Age and availability explicit.",
            "Volume profile from trailing 60m and completed prior cash, reported traded Last volume, not genuine bid/ask or liquidity.",
            "Session bootstrap descriptive, no multiple-test correction; reused development contracts, not pristine validation.",
            "No measured cost calibration included; actual execution logs needed separately. No reserve or later contracts decoded."]}
    report=dest/"edgelab-opportunity-atlas-v2.1.json"
    report.write_text(json.dumps(out,indent=2,allow_nan=False),encoding="utf-8")
    archive=dest/"edgelab-opportunity-atlas-v2.1.zip"
    with zipfile.ZipFile(archive,"x",compression=zipfile.ZIP_DEFLATED) as z:
        z.write(report,report.name)
        for s in sources:
            z.write(dest/s["file"],s["file"])
    print("Upload:",archive,flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("manifest","audit","output-dir"):
        p.add_argument("--"+key,type=Path,required=True)
    a=p.parse_args()
    run(a.manifest,a.audit,a.output_dir)


if __name__=="__main__":
    main()

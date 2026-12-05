"""Causal tick-level rejection research. ES only; no live orders."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import time
import uuid

import numpy as np
from numba import njit
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from discovery_v1 import Account, CONTRACTS, CENSORED, digest, SECOND
from outcome_batch import MINUTE, STATUS
from volume_clock_v9 import read_sessions

FAMILIES=("overnight","opening_range","rolling_30m")
HORIZONS=(1,3,5,10,30,60,120)
DELAYS=(0,250,1000)
PRIMARY=250
STOP=8
TARGET=12
HOLD=120
GAP=5*SECOND
COOLDOWN=126*SECOND
MAX_EVENTS=8
FEATURES=("family_overnight","family_opening","family_rolling","direction",
          "minutes_from_open","sweep_depth_ticks","sweep_seconds","distance_inside_ticks",
          "velocity_3s","efficiency_3s","velocity_10s","efficiency_10s","volume_3s_per_sec")
FIELDS=("exit_ns","net_pnl_cents","mfe_net_cents","mae_net_cents","max_drawdown_cents")
PROB_THRESHOLD=.65


def levels(ts,px,lo):
    """Minute-start levels from [start,end) intervals, never current minute.
    Columns: overnight high/low, OR high/low, rolling 30m high/low.
    -1 means unavailable. Require occupied minutes in source window.
    """
    grid=lo+np.arange(1381,dtype=np.int64)*MINUTE
    ix=np.searchsorted(ts,grid,side="left")
    h=np.full(1380,-1,dtype=np.int64)
    l=h.copy()
    for k in range(1380):
        a,b=ix[k:k+2]
        if b>a:
            h[k]=px[a:b].max()
            l[k]=px[a:b].min()
    out=np.full((1380,6),-1,dtype=np.int64)
    for k in range(945,1380):
        for f,a,b in ((0,0,930),(1,930,945),(2,k-30,k)):
            if np.all(l[a:b]>=0):
                out[k,2*f]=h[a:b].max()
                out[k,2*f+1]=l[a:b].min()
    return out


@njit(cache=True)
def scan(ts,px,lo,lev):
    """Cross a known level, extend >=4 ticks, reclaim by >=1 tick within 30s.
    Freeze level at initial crossing; reset on prior gap. One shared event
    stream; priority overnight, OR, rolling; then high before low on ties.
    """
    active=np.zeros(6,dtype=np.int64)
    frozen=np.zeros(6,dtype=np.int64)
    extreme=np.zeros(6,dtype=np.int64)
    previous=np.full(6,-1,dtype=np.int64)
    start=lo+945*MINUTE
    end=lo+1050*MINUTE
    a=np.searchsorted(ts,start)
    b=np.searchsorted(ts,end)
    rows=np.empty((MAX_EVENTS,6),dtype=np.int64)
    n=0
    busy=-1
    for i in range(a,b):
        if i==0 or ts[i]-ts[i-1]>GAP or ts[i]<=busy:
            active[:]=0
            previous[:]=-1
            continue
        k=(ts[i]-lo)//MINUTE
        p=int(px[i])
        prev=int(px[i-1])
        for j in range(6):
            direction=-1 if j%2==0 else 1
            level=lev[k,j]
            if active[j] and ts[i]-active[j]>30*SECOND:
                active[j]=0
            if active[j]==0:
                if level>=0 and previous[j]==level and direction*(prev-level)>=0 and direction*(p-level)<0:
                    active[j]=ts[i]
                    frozen[j]=level
                    extreme[j]=-direction*(p-level)
            else:
                dist=direction*(p-frozen[j])
                extreme[j]=max(extreme[j],-dist)
                if dist>=1:
                    if extreme[j]>=4 and dist<=8:
                        rows[n,0]=i
                        rows[n,1]=j//2
                        rows[n,2]=direction
                        rows[n,3]=frozen[j]
                        rows[n,4]=extreme[j]
                        rows[n,5]=ts[i]-active[j]
                        n+=1
                        busy=ts[i]+COOLDOWN
                        active[:]=0
                        previous[:]=-1
                        break
                    active[j]=0
            previous[j]=level
        if n==MAX_EVENTS:
            break
    return rows[:n]


@njit(cache=True)
def motion(ts,px,path,i,seconds,d):
    t=ts[i]-seconds*SECOND
    j=np.searchsorted(ts[:i+1],t,side="right")-1
    if j<0 or t-ts[j]>SECOND:
        return 0.,0.,False
    # path is cumulative absolute tick movement.
    for k in range(j+1,i+1):
        if ts[k]-ts[k-1]>GAP:
            return 0.,0.,False
    net=d*(int(px[i])-int(px[j]))
    length=path[i]-path[j]
    return net/((ts[i]-ts[j])/SECOND), net/max(1,length),True


@njit(cache=True)
def confirm(ts,px,path,i,d,level):
    """First observable 3 ticks/sec, >=.65 efficiency within 5s of reclaim.
    Cancel if price breaks back outside or chases >8 ticks inside.
    """
    for j in range(i,len(ts)):
        if ts[j]>ts[i]+5*SECOND or (j>i and ts[j]-ts[j-1]>GAP):
            break
        dist=d*(int(px[j])-level)
        if dist<0 or dist>8:
            break
        v,e,ok=motion(ts,px,path,j,3,d)
        if ok and v>=3 and e>=.65:
            return j
    return -1


@njit(cache=True)
def entry_index(ts,i,delay):
    ready=ts[i]+delay*1_000_000
    j=np.searchsorted(ts,ready,side="right")
    if j>=len(ts):
        return 7,-1
    if ts[j]-ts[j-1]>GAP:
        return 6,-1
    if ts[j]>ready+SECOND:
        return 0,-1
    return 1,j


@njit(cache=True)
def scalp(ts,px,i,d,delay,slip):
    """Gross reference bracket on observed entry print. Adverse slippage
    each side and 5 USD commission applied once; time exit from actual entry.
    No limit-fill assumption. Censor unresolved gaps, retain early exits.
    """
    code,a=entry_index(ts,i,delay)
    if a<0:
        return code,-1,0,0,0,0
    deadline=ts[a]+HOLD*SECOND
    peak=trough=dd=0
    for j in range(a,len(ts)):
        if j>a and ts[j]-ts[j-1]>GAP:
            return 6,-1,0,0,0,0
        move=d*(int(px[j])-int(px[a]))
        p=(move-2*slip)*1250-500
        peak=max(peak,p)
        trough=min(trough,p)
        dd=max(dd,peak-p)
        status=0
        if peak-p>=200000:
            status=4
        elif ts[j]>=deadline:
            status=3
        elif move<=-STOP:
            status=1
        elif move>=TARGET:
            status=2
        if status:
            return status,j,p,peak,trough,dd
    return 7,-1,0,0,0,0


def markouts(ts,px,i,d,delay,gaps):
    code,a=entry_index(ts,i,delay)
    out=[]
    for h in HORIZONS:
        if a<0:
            out.append((STATUS[code],None))
            continue
        t=ts[a]+h*SECOND
        b=int(np.searchsorted(ts,t,side="left"))
        if b>=len(ts):
            out.append(("CENSORED_END",None))
        elif gaps[b]!=gaps[a] or ts[b]>t+SECOND:
            out.append(("CENSORED_GAP",None))
        else:
            out.append(("OBSERVED",int(d*(int(px[b])-int(px[a]))*1250)))
    return out


def observation(ts,px,vol,path,i,f,d,level,depth,elapsed,lo):
    v,e,ok=motion(ts,px,path,i,3,d)
    v10,e10,ok10=motion(ts,px,path,i,10,d)
    a=int(np.searchsorted(ts[:i+1],ts[i]-3*SECOND,side="right"))
    if not ok or not ok10:
        # Explicit missing-motion flags represented by zero; count separately.
        v,e=(v,e) if ok else (0.,0.)
        v10,e10=(v10,e10) if ok10 else (0.,0.)
    x=[int(f==j) for j in range(3)]+[d,(ts[i]-lo)/MINUTE-930,depth,elapsed/SECOND,
        d*(int(px[i])-level),v,e,v10,e10,float(vol[a:i+1].sum(dtype=np.int64))/3]
    return x, bool(ok and ok10)


def build(source,audit,root):
    rows={"immediate":[],"momentum":[]}
    counts=Counter()
    for day,lo,hi,ts,px,vol in read_sessions(source,audit,root):
        counts["sessions"]+=1
        path=np.r_[np.int64(0),np.cumsum(np.abs(np.diff(px.astype(np.int64))),dtype=np.int64)]
        gaps=np.r_[np.int64(0),np.cumsum(np.diff(ts)>GAP,dtype=np.int64)]
        for i,f,d,level,depth,elapsed in scan(ts,px,lo,levels(ts,px,lo)):
            counts[FAMILIES[f]]+=1
            j=confirm(ts,px,path,i,d,level)
            if j>=0:
                counts["confirmed"]+=1
            for mode,idx in (("immediate",i),("momentum",j)):
                if idx<0:
                    continue
                x,ready=observation(ts,px,vol,path,idx,f,d,level,depth,elapsed+ts[idx]-ts[i],lo)
                if not ready:
                    counts[mode+"_motion_context_missing"]+=1
                labels={}
                for delay in DELAYS:
                    status=[]
                    vals={k:[] for k in FIELDS}
                    for slip in (1,2):
                        code,b,p,mfe,mae,dd=scalp(ts,px,idx,d,delay,slip)
                        status.append(STATUS[code])
                        for k,z in zip(FIELDS,(int(ts[b]) if b>=0 else 0,p,mfe,mae,dd)):
                            vals[k].append(z)
                    labels[delay]={"status":status,**vals}
                rows[mode].append({"ts":int(ts[idx]),"reclaim_ns":int(ts[i]),"day":day,
                    "family":FAMILIES[f],"x":x,"labels":labels,
                    "markouts":{delay:markouts(ts,px,idx,d,delay,gaps) for delay in DELAYS}})
    return rows,dict(counts)


def view(contract,rows,delay):
    return {"contract":contract,"ts":np.array([r["ts"] for r in rows],dtype=np.int64),
        "status":np.array([r["labels"][delay]["status"] for r in rows],dtype="U24").reshape(-1,2),
        **{k:np.array([r["labels"][delay][k] for r in rows],dtype=np.int64).reshape(-1,2) for k in FIELDS}}


class ScalpAccount(Account):
    def step(self,t,action,slip,data,i):
        before=self.counts["attempts"]
        super().step(t,action,slip,data,i)
        if self.counts["attempts"]!=before and str(data["status"][i,slip-1]) in CENSORED:
            self.busy_until=t+COOLDOWN


def run_book(book,contract,rows,delay,actions,slip):
    book.run_fold(view(contract,rows,delay),actions,slip)


def mark_summary(rows):
    out={}
    for delay in DELAYS:
        for k,h in enumerate(HORIZONS):
            a=[r["markouts"][delay][k] for r in rows]
            p=np.array([v for s,v in a if s=="OBSERVED"],dtype=float)
            known=len(p)+sum(s=="NO_ENTRY" for s,v in a)
            gross=float(p.sum())
            out[str(delay)+":"+str(h)]={"attempts":len(a),"observed":len(p),"known":known,
                "status":dict(Counter(s for s,v in a)),
                "gross_mean_cents":gross/known if known else None,
                "baseline_mean_cents":(gross-3000*len(p))/known if known else None,
                "stress_mean_cents":(gross-5500*len(p))/known if known else None}
    return out


def ml_arrays(rows):
    x=np.asarray([r["x"] for r in rows],dtype=float).reshape(-1,len(FEATURES))
    d=view("ml",rows,PRIMARY)
    known=~np.isin(d["status"][:,1],list(CENSORED))
    y=(d["net_pnl_cents"][:,1]>0).astype(int)
    return x,y,known


def predict(train,test):
    x,y,known=ml_arrays(train)
    z,b,k=ml_arrays(test)
    count=np.bincount(y[known],minlength=2)
    prior=float(y[known].mean()) if known.any() else None
    if min(count)<20 or count.sum()<100 or not len(z):
        return np.full(len(z),-1,dtype=int),{"training_known":int(known.sum()),"class_counts":count.tolist(),
            "fitted":False,"test_known":int(k.sum())}
    model=make_pipeline(StandardScaler(),LogisticRegression(C=.1,max_iter=1000))
    model.fit(x[known],y[known])
    p=model.predict_proba(z)[:,1]
    actions=np.where(p>=PROB_THRESHOLD,0,-1)
    bins=[]
    for a,c in ((0,.4),(.4,.6),(.6,.8),(.8,1.000001)):
        m=k&(p>=a)&(p<c)
        bins.append({"range":[a,min(c,1.)],"known":int(m.sum()),
            "mean_predicted":float(p[m].mean()) if m.any() else None,
            "positive_fraction":float(b[m].mean()) if m.any() else None})
    return actions,{"fitted":True,"training_known":int(known.sum()),"class_counts":count.tolist(),
        "test_known":int(k.sum()),"train_prior":prior,"selected":int((actions==0).sum()),
        "brier":float(np.mean((p[k]-b[k])**2)) if k.any() else None,
        "prior_brier":float(np.mean((prior-b[k])**2)) if k.any() else None,"calibration":bins}


def run(manifest_path,audit_path,output_dir):
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    audit=json.loads(audit_path.read_text(encoding="utf-8"))
    mh,ah=digest(manifest_path),digest(audit_path)
    if (manifest.get("schema")!="edgelab-tick-store-v1" or not manifest.get("training_only") or
        manifest.get("quote_features_allowed") or manifest.get("discovery_enabled") or
        audit.get("schema")!="edgelab-store-audit-v1" or
        audit.get("status")!="READBACK_MATCHED_CALENDAR_REVIEW_REQUIRED" or
        audit.get("quote_features_allowed") or audit.get("manifest_sha256")!=mh or
        any([s["contract"] for s in o["sources"]]!=CONTRACTS for o in (manifest,audit))):
        raise ValueError("matched audited development store required")
    begin=time.perf_counter()
    data=[]
    diagnostics=[]
    for s,a in zip(manifest["sources"][:7],audit["sources"][:7],strict=True):
        rows,counts=build(s,a,manifest_path.parent)
        data.append(rows)
        diagnostics.append({"contract":s["contract"],**counts})
        print("Level events:",s["contract"],counts,flush=True)
    books={(m,delay,slip):ScalpAccount() for m in ("immediate","momentum","ml_immediate")
           for delay in (DELAYS if m!="ml_immediate" else (PRIMARY,)) for slip in (1,2)}
    folds=[]
    with threadpool_limits(limits=4):
        for k in range(3,7):
            c=CONTRACTS[k]
            r=data[k]
            train=[v for d in data[:k] for v in d["immediate"]]
            act,diag=predict(train,r["immediate"])
            for (m,delay,slip),book in books.items():
                rr=r["immediate" if m=="ml_immediate" else m]
                actions=act if m=="ml_immediate" else np.zeros(len(rr),dtype=int)
                run_book(book,c,rr,delay,actions,slip)
            folds.append({"contract":c,"ml":diag,"immediate_events":len(r["immediate"]),
                "momentum_events":len(r["momentum"])})
            print("Completed fold:",c,diag,flush=True)
    test={m:[r for d in data[3:] for r in d[m]] for m in ("immediate","momentum")}
    ids={r["reclaim_ns"] for r in test["momentum"]}
    out={"schema":"edgelab-level-rejection-v10","status":"REUSED_DEVELOPMENT_NO_PROMOTION",
        "revision":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
        "manifest_sha256":mh,"audit_sha256":ah,"reserved_contract_not_evaluated":"ES 09-25",
        "live_trading_enabled":False,"budget":{"families":list(FAMILIES),"stop_ticks":STOP,
        "target_ticks":TARGET,"hold_seconds":HOLD,"delays_ms":list(DELAYS),"primary_delay_ms":PRIMARY,
        "probability_threshold":PROB_THRESHOLD,"maximum_events_per_session":MAX_EVENTS,
        "features":list(FEATURES),"maximum_ml_fits":4},
        "diagnostics":diagnostics,"folds":folds,
        "results":[{"policy":m,"delay_ms":delay,"slip":slip,**b.report()} for (m,delay,slip),b in books.items()],
        "markouts":{m:mark_summary(r) for m,r in test.items()},
        "immediate_markouts_on_later_confirmed_subset":mark_summary([r for r in test["immediate"] if r["reclaim_ns"] in ids]),
        "by_level":{m:{f:mark_summary([r for r in rr if r["family"]==f]) for f in FAMILIES} for m,rr in test.items()},
        "elapsed_seconds":round(time.perf_counter()-begin,3),
        "notes":["Levels are causal reference extremes, not proven liquidity pools. No true bid/ask or aggressor inference.",
        "One shared event stream, 126-second cooldown after reclaim, max eight per session, 09:45–11:30 ET.",
        "Reclaim requires >=4 ticks excursion and return >=1 tick inside in <=30 seconds; max 8 ticks inside.",
        "Confirmation first >=3 ticks/sec over trailing approximately 3 seconds, efficiency >=.65 within five seconds. Cancel on rebreak/chase.",
        "Entry strictly later than signal timestamp + delay, <=1s wait; gap >5s censors unresolved paths. Gross bracket triggers on raw entry print; adverse ticks on both fills and $5 fee.",
        "Markouts after entry, known no-entry zero, censored excluded and explicitly counted. Matched confirmed subset is hindsight diagnostic, never an entry rule.",
        "ML logistic probability of positive stressed scalp net, not probability of full market reversal. Censored training labels omitted; no-entry negative. Missing motion set zero, counts reported.",
        "Fixed .65 ML cutoff, min 100 known/20 each class, expanding folds. No parameter tuning. All development history previously inspected; no independent promotion.",
        "Account shadow after breach/censor is not surviving PnL. No-trade control zero; annual target and live execution not established."]}
    output_dir.mkdir(parents=True,exist_ok=True)
    dest=output_dir/("edgelab-level-rejection-v10-"+uuid.uuid4().hex[:12]+".json")
    with dest.open("x",encoding="utf-8") as f:
        json.dump(out,f,indent=2,allow_nan=False)
    print("Level rejection report:",dest)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("manifest","audit","output-dir"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    run(a.manifest,a.audit,a.output_dir)


if __name__=="__main__":
    main()

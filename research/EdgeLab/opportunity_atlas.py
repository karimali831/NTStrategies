"""Opportunity Atlas v1: bounded autonomous ES sequence/rule research, no live orders."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import time
import uuid

import numpy as np
from sklearn.cluster import MiniBatchKMeans
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeRegressor, export_text
from threadpoolctl import threadpool_limits

from discovery_v1 import Account, CONTRACTS, CENSORED, digest, SECOND
from outcome_batch import MINUTE, STATUS
from session_discovery_v7 import path_label
from volume_clock_v9 import read_sessions

SEED=816
SCALES=(1,10,60)
STEPS=60
CHANNELS=("return_ticks","range_ticks","log_volume","log_records","last_age_seconds")
# Each action has baseline and stress columns adjacent.
ACTIONS=((1,12,18,120),(-1,12,18,120),(1,16,32,600),(-1,16,32,600))
FIELDS=("exit_ns","net_pnl_cents","mfe_net_cents","mae_net_cents","max_drawdown_cents")
MODELS=("time_prior","ridge_sequence","temporal_cnn","cluster","symbolic_tree","evolutionary_rule")
POLICIES=MODELS+("flat",)+tuple("fixed_"+str(i) for i in range(len(ACTIONS)))
THRESHOLD=2000
DELAY=250_000_000
GAP=60*SECOND
POP=16
GENERATIONS=4
EPOCHS=5
MAX_THREADS=4


def validate_manifest(m,a,mh):
    if (m.get("schema")!="edgelab-tick-store-v1" or not m.get("training_only") or
        m.get("quote_features_allowed") or m.get("discovery_enabled") or
        a.get("schema")!="edgelab-store-audit-v1" or
        a.get("status")!="READBACK_MATCHED_CALENDAR_REVIEW_REQUIRED" or
        a.get("quote_features_allowed") or a.get("manifest_sha256")!=mh or
        any([s["contract"] for s in o["sources"]]!=CONTRACTS for o in (m,a))):
        raise ValueError("matched audited development store required")


def sequence_grid(ts,px,vol,lo,hi,seconds):
    """Half-open intervals. As-of last price carries through empty bins;
    volume/count zero, age explicit. Never use next interval's first print.
    """
    width=seconds*SECOND
    grid=np.arange(lo,hi+1,width,dtype=np.int64)
    ix=np.searchsorted(ts,grid,side="left")
    counts=np.diff(ix)
    n=len(counts)
    end=ix[1:]-1
    k=np.maximum(end,0)
    close=px[k].astype(np.int64)
    before=ix[:-1]-1
    prev=px[np.maximum(before,0)].astype(np.int64)
    ret=close-prev
    ret[before<0]=0
    age=np.where(end>=0,grid[1:]-ts[k],GAP+SECOND)
    span=np.zeros(n,dtype=np.float32)
    nonempty=np.flatnonzero(counts)
    if len(nonempty):
        # All supplied ticks lie in session; consecutive nonempty starts
        # delimit exactly each nonempty interval, even across empty bins.
        starts=ix[nonempty]
        q=px[:ix[-1]]
        span[nonempty]=np.maximum.reduceat(q,starts)-np.minimum.reduceat(q,starts)
    cum=np.r_[np.int64(0),np.cumsum(vol,dtype=np.int64)]
    volume=np.diff(cum[ix])
    f=np.column_stack((ret,span,np.log1p(volume),np.log1p(counts),
                       np.minimum(age,GAP+SECOND)/SECOND)).astype(np.float32)
    return f,age


def sequences_at(grids,minute):
    result=[]
    for sec,(f,age) in zip(SCALES,grids,strict=True):
        end=minute*60//sec
        if end<STEPS or np.any(age[end-STEPS:end]>GAP):
            return None
        result.append(f[end-STEPS:end])
    return np.concatenate(result,axis=1)


def labels_at(ts,px,t,boundary):
    statuses=[]
    fields={k:[] for k in FIELDS}
    for d,s,g,h in ACTIONS:
        for slip in (1,2):
            code,j,p,mfe,mae,dd=path_label(ts,px,t+DELAY,boundary,d,s,g,h,slip)
            statuses.append(STATUS[code])
            for key,value in zip(FIELDS,(int(ts[j]) if j>=0 else 0,p,mfe,mae,dd)):
                fields[key].append(value)
    return statuses,fields


def build(source,audit,root):
    rows=[]
    counts=Counter()
    for day,lo,hi,ts,px,vol in read_sessions(source,audit,root):
        counts["sessions"]+=1
        grids=[sequence_grid(ts,px,vol,lo,hi,s) for s in SCALES]
        minute_counts=np.bincount(((ts-lo)//MINUTE).astype(np.int64),minlength=(hi-lo)//MINUTE)
        empty=np.flatnonzero(minute_counts==0)
        gap_times=ts[1:][np.diff(ts)>GAP]
        for minute in range(930,1290):
            t=int(lo+minute*MINUTE)
            counts["scheduled"]+=1
            x=sequences_at(grids,minute)
            if x is None or np.searchsorted(gap_times,t,side="left")!=np.searchsorted(gap_times,t-60*MINUTE,side="right"):
                counts["missing_context"]+=1
                continue
            # Minute close availability is only used to censor labels, never features.
            j=np.searchsorted(empty,minute)
            boundary=int(lo+empty[j]*MINUTE) if j<len(empty) else hi
            if t+DELAY+600*SECOND>=lo+1320*MINUTE:
                raise ValueError("decision exceeds cash session")
            status,vals=labels_at(ts,px,t,boundary)
            rows.append((t,day,minute-930,x,status,vals))
    if not rows:
        raise ValueError("no observations")
    result={"contract":source["contract"],"ts":np.array([r[0] for r in rows],dtype=np.int64),
        "session":np.array([r[1] for r in rows]),"minute":np.array([r[2] for r in rows],dtype=np.int32),
        "x":np.stack([r[3] for r in rows]),"status":np.array([r[4] for r in rows],dtype="U24"),
        **{k:np.asarray([r[5][k] for r in rows],dtype=np.int64) for k in FIELDS}}
    if np.any(np.diff(result["ts"])<=0) or not np.isfinite(result["x"]).all():
        raise ValueError("nonfinite or unordered atlas")
    return result,dict(counts)


def compact(x,minute):
    """Interpretable rule representation; neural and ridge see full sequences."""
    out=[minute.astype(np.float32)/360]
    names=["cash_session_fraction"]
    for i,s in enumerate(SCALES):
        q=x[:,:,i*len(CHANNELS):(i+1)*len(CHANNELS)]
        for n in (5,15,60):
            w=q[:,-n:,:]
            r=w[:,:,0]
            out.extend((r.sum(axis=1),w[:,:,1].mean(axis=1),w[:,:,2].mean(axis=1),
                        w[:,:,3].mean(axis=1),r.sum(axis=1)/np.maximum(1,np.abs(r).sum(axis=1))))
            names.extend(f"{s}s_{n}_{k}" for k in ("net_ticks","mean_range","mean_log_volume",
                                                   "mean_log_records","signed_efficiency"))
    return np.column_stack(out).astype(np.float32),names


def known(data):
    return ~np.isin(data["status"][:,1::2],list(CENSORED)).any(axis=1)


def train_arrays(data):
    x=np.concatenate([r["x"] for r in data])
    minute=np.concatenate([r["minute"] for r in data])
    y=np.concatenate([r["net_pnl_cents"][:,1::2] for r in data]).astype(np.float32)
    mask=np.concatenate([known(r) for r in data])
    # Complete-case mask shared across models; report exclusions.
    return x[mask],minute[mask],y[mask],int((~mask).sum())


def normalizer(x):
    sc=StandardScaler()
    sc.fit(x.reshape(-1,x.shape[-1]))
    return sc


def transform(sc,x):
    return sc.transform(x.reshape(-1,x.shape[-1])).reshape(x.shape).astype(np.float32)


def flatten(x,minute):
    return np.column_stack((x.reshape(len(x),-1),minute/360)).astype(np.float32)


def prior(minute,y,test):
    out=np.zeros((len(test),y.shape[1]),dtype=np.float32)
    overall=y.mean(axis=0)
    for i in range(12):
        v=y[minute//30==i]
        # 100-observation shrinkage to global historical mean.
        mean=(v.sum(axis=0)+100*overall)/(len(v)+100)
        out[test//30==i]=mean
    return out


def cnn_predict(x,minute,y,z,tm,seed):
    import torch
    from torch import nn
    torch.manual_seed(seed)
    torch.set_num_threads(MAX_THREADS)
    torch.use_deterministic_algorithms(True)
    class Network(nn.Module):
        def __init__(self):
            super().__init__()
            self.branches=nn.ModuleList([nn.Sequential(
                nn.Conv1d(5,12,5,padding=2),nn.ReLU(),
                nn.Conv1d(12,12,5,dilation=2,padding=4),nn.ReLU())
                for _ in SCALES])
            self.head=nn.Sequential(nn.Linear(12*3*len(SCALES)+1,32),nn.ReLU(),nn.Linear(32,len(ACTIONS)))
        def forward(self,x,t):
            blocks=[]
            for i,m in enumerate(self.branches):
                h=m(x[:,:,5*i:5*(i+1)].transpose(1,2))
                blocks.extend((h.mean(dim=2),h.amax(dim=2),h[:,:,-1]))
            return self.head(torch.cat([*blocks,t[:,None]],dim=1))
    model=Network()
    opt=torch.optim.AdamW(model.parameters(),lr=.001,weight_decay=.01)
    xx=torch.from_numpy(x)
    tt=torch.from_numpy(minute.astype(np.float32)/360)
    yy=torch.from_numpy(y/10000)
    rng=np.random.default_rng(seed)
    losses=[]
    model.train()
    for epoch in range(EPOCHS):
        accum=0.
        for ids in np.array_split(rng.permutation(len(x)),max(1,(len(x)+255)//256)):
            opt.zero_grad()
            loss=nn.functional.mse_loss(model(xx[ids],tt[ids]),yy[ids])
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(),1.)
            opt.step()
            accum+=float(loss.detach())*len(ids)
        losses.append(accum/len(x))
    model.eval()
    p=[]
    with torch.no_grad():
        for a in range(0,len(z),512):
            p.append(model(torch.from_numpy(z[a:a+512]),torch.from_numpy(tm[a:a+512].astype(np.float32)/360)).numpy()*10000)
    return np.concatenate(p),{"epochs":EPOCHS,"training_mse_scaled":losses,
                             "parameters":sum(p.numel() for p in model.parameters())}


def cluster_predict(x,y,z,seed):
    rng=np.random.default_rng(seed)
    ids=rng.choice(len(x),min(len(x),30000),replace=False)
    model=MiniBatchKMeans(n_clusters=24,batch_size=1024,n_init=1,max_iter=30,random_state=seed)
    model.fit(x[ids])
    labels=model.predict(x)
    means=[]
    counts=[]
    for k in range(24):
        v=y[labels==k]
        counts.append(len(v))
        means.append((v.sum(axis=0)+100*y.mean(axis=0))/(len(v)+100))
    return np.asarray(means)[model.predict(z)],{"cluster_counts":counts}


def rule_mask(x,rule,cut):
    action,f1,q1,sign1,f2,q2,sign2=rule
    a=x[:,f1]>=cut[q1,f1] if sign1 else x[:,f1]<=cut[q1,f1]
    b=x[:,f2]>=cut[q2,f2] if sign2 else x[:,f2]<=cut[q2,f2]
    return a&b


def rule_search(x,y,v,vy,z,names,seed):
    """Bounded evolutionary search, fit quantiles and search on inner-train only.
    Inner chronological validation ranks top 8 distinct finalists, never outer test.
    Fitness: mean net per available decision including abstentions, >=50 selections.
    It is a proposal score, not a risk/portfolio return.
    """
    rng=np.random.default_rng(seed)
    cut=np.quantile(x,[.2,.5,.8],axis=0)
    bounds=[len(ACTIONS),x.shape[1],3,2,x.shape[1],3,2]
    def new():
        return tuple(int(rng.integers(b)) for b in bounds)
    def fitness(a,b,r):
        mask=rule_mask(a,r,cut)
        n=int(mask.sum())
        mean=float(b[mask,r[0]].mean()) if n else 0.
        return (mean*n/len(a) if n>=50 and mean>=THRESHOLD else -1e20),n,mean
    pop=[new() for _ in range(POP)]
    seen={}
    for gen in range(GENERATIONS):
        for r in pop:
            seen[r]=fitness(x,y,r)
        ranked=sorted(pop,key=lambda r:(-seen[r][0],r))
        if gen+1<GENERATIONS:
            parents=ranked[:4]
            pop=[]
            for _ in range(POP):
                r=list(parents[int(rng.integers(len(parents)))])
                k=int(rng.integers(len(r)))
                r[k]=int(rng.integers(bounds[k]))
                pop.append(tuple(r))
    finalists=sorted(seen,key=lambda r:(-seen[r][0],r))[:8]
    candidates=[(fitness(v,vy,r),r) for r in finalists if seen[r][0]>-1e20]
    best=max(candidates,key=lambda q:(q[0][0],q[1]),default=None)
    pred=np.full((len(z),len(ACTIONS)),-1e6,dtype=np.float32)
    report={"distinct_rules":len(seen),"candidate_evaluations":POP*GENERATIONS,"rule":None}
    if best is not None and best[0][0]>-1e20:
        val,r=best
        pred[rule_mask(z,r,cut),r[0]]=seen[r][2]
        report.update({"rule":{"action":r[0],"conditions":[{"feature":names[f],"op":">=" if s else "<=",
                    "threshold":float(cut[q,f])} for f,q,s in ((r[1],r[2],r[3]),(r[4],r[5],r[6]))]},
                    "inner_fit_count":seen[r][1],"inner_fit_mean_cents":seen[r][2],
                    "inner_validation_count":val[1],"inner_validation_mean_cents":val[2]})
    return pred,report


def choose(p):
    if not np.isfinite(p).all():
        raise ValueError("nonfinite predictions")
    a=np.argmax(p,axis=1)
    return np.where(p[np.arange(len(a)),a]>=THRESHOLD,a,-1)


class AtlasAccount(Account):
    """Adapt shared account screen to Atlas's different action horizons."""
    def step(self,t,action,slip,data,i):
        before=self.counts["attempts"]
        super().step(t,action,slip,data,i)
        if self.counts["attempts"]==before:
            return
        status=str(data["status"][i,2*action+slip-1])
        if status in CENSORED:
            self.busy_until=t+DELAY+(ACTIONS[action][3]+65)*SECOND
        elif status=="NO_ENTRY":
            self.busy_until=t+DELAY+5*SECOND


def run_fold(book,data,actions,slip):
    before=book.balance
    cnt=book.counts.copy()
    sessions=[]
    for day in np.unique(data["session"]):
        ix=np.flatnonzero(data["session"]==day)
        start=book.balance
        for i in ix:
            book.step(int(data["ts"][i]),int(actions[i]),slip,data,i)
        sessions.append(int(book.balance-start))
    book.folds.append({"contract":data["contract"],"observed_shadow_net_cents":book.balance-before,
                       "attempts":book.counts["attempts"]-cnt["attempts"],
                       "closed":book.counts["closed"]-cnt["closed"],
                       "censored":sum(book.counts[s]-cnt[s] for s in CENSORED),
                       "account_path_invalid_so_far":book.first_invalid is not None,
                       "session_shadow_net_cents":sessions})


def bootstrap(book):
    """Descriptive 5-session circular block resampling within each fold.
    Includes post-failure shadow; not independent significance or account survival.
    """
    rng=np.random.default_rng(SEED)
    sums=np.zeros(400)
    count=0
    for f in book.folds:
        y=np.asarray(f["session_shadow_net_cents"])
        n=len(y)
        count+=n
        if n:
            starts=rng.integers(0,n,size=(400,(n+4)//5))
            ids=((starts[:,:,None]+np.arange(5))%n).reshape(400,-1)[:,:n]
            sums+=y[ids].sum(axis=1)
    return {"sessions":count,"replicates":400,"block_sessions":5,
            "shadow_total_cents_percentiles_2_5_50_97_5":np.percentile(sums,[2.5,50,97.5]).tolist()}


def screen(b,s):
    return bool(b["full_path_certifiable_in_proxy"] and s["full_path_certifiable_in_proxy"] and
        b["observed_shadow_max_dd_cents"]<=150000 and s["observed_shadow_max_dd_cents"]<200000 and
        all(r["counts"].get("closed",0)>=100 and r["observed_shadow_net_cents"]>=500000 and
            all(f["closed"]>=10 and f["observed_shadow_net_cents"]>0 for f in r["folds"]) for r in (b,s)))


def evaluate(data):
    books={m:{k:AtlasAccount() for k in (1,2)} for m in POLICIES}
    folds=[]
    with threadpool_limits(limits=MAX_THREADS):
        for k in range(3,7):
            seed=SEED+k
            test=data[k]
            x,minute,y,excluded=train_arrays(data[:k])
            z,tm=test["x"],test["minute"]
            if len(x)<1000:
                raise ValueError("insufficient known training observations")
            sc=normalizer(x)
            a,b=transform(sc,x),transform(sc,z)
            ax,bx=flatten(a,minute),flatten(b,tm)
            cx,names=compact(x,minute)
            cz,_=compact(z,tm)
            ridge=Ridge(alpha=100.,solver="lsqr",tol=.001)
            ridge.fit(ax,y)
            tree=DecisionTreeRegressor(max_depth=4,min_samples_leaf=200,random_state=seed)
            tree.fit(cx,y)
            pred={"time_prior":prior(minute,y,tm),"ridge_sequence":ridge.predict(bx),
                  "symbolic_tree":tree.predict(cz)}
            info={"symbolic_tree":{"rules":export_text(tree,feature_names=names)}}
            pred["temporal_cnn"],info["temporal_cnn"]=cnn_predict(a,minute,y,b,tm,seed)
            pred["cluster"],info["cluster"]=cluster_predict(ax,y,bx,seed)
            inner_end=len(x)-int(known(data[k-1]).sum())
            if inner_end<100 or len(x)-inner_end<100:
                raise ValueError("insufficient inner rule research data")
            pred["evolutionary_rule"],info["evolutionary_rule"]=rule_search(cx[:inner_end],y[:inner_end],cx[inner_end:],y[inner_end:],cz,names,seed)
            mask=known(test)
            actual=test["net_pnl_cents"][:,1::2]
            actions={m:choose(p) for m,p in pred.items()}
            actions["flat"]=np.full(len(z),-1,dtype=int)
            actions.update({"fixed_"+str(j):np.full(len(z),j,dtype=int) for j in range(len(ACTIONS))})
            folds.append({"contract":test["contract"],"train_contracts":[r["contract"] for r in data[:k]],
                "known_training":len(x),"excluded_training":excluded,"test_observations":len(z),
                "jointly_known_test":int(mask.sum()),"details":info,
                "prediction_mae_cents":{m:float(np.abs(p[mask]-actual[mask]).mean()) if mask.any() else None
                                        for m,p in pred.items() if m!="evolutionary_rule"},
                "selected_before_occupancy":{m:int((v>=0).sum()) for m,v in actions.items()}})
            for m,acts in actions.items():
                for slip,book in books[m].items():
                    run_fold(book,test,acts,slip)
            print("Atlas completed outer fold:",test["contract"],flush=True)
    result=[]
    for m,book in books.items():
        b,s=book[1].report(),book[2].report()
        result.append({"policy":m,"baseline":b,"stress":s,"passes_development_screen":screen(b,s),
                       "stress_shadow_block_resampling":bootstrap(book[2])})
    control=max([r["stress"]["observed_shadow_net_cents"] for r in result
                 if r["passes_development_screen"] and (r["policy"]=="time_prior" or r["policy"].startswith("fixed_"))],default=0)
    for r in result:
        r["eligible_for_later_confirmation_review"]=bool(r["policy"] in MODELS[1:] and
            r["passes_development_screen"] and r["stress"]["observed_shadow_net_cents"]>max(0,control))
    return folds,result


def run(manifest_path,audit_path,output_dir):
    import torch
    start=time.perf_counter()
    m=json.loads(manifest_path.read_text(encoding="utf-8"))
    a=json.loads(audit_path.read_text(encoding="utf-8"))
    mh,ah=digest(manifest_path),digest(audit_path)
    validate_manifest(m,a,mh)
    dest=output_dir/("atlas-"+uuid.uuid4().hex[:12])
    dest.mkdir(parents=True,exist_ok=False)
    data=[]
    sources=[]
    for s,v in zip(m["sources"][:7],a["sources"][:7],strict=True):
        d,c=build(s,v,manifest_path.parent)
        if data and data[-1]["ts"][-1]+(600+65)*SECOND+DELAY>=d["ts"][0]-60*MINUTE:
            raise ValueError("train/test feature and outcome windows overlap")
        path=dest/(s["contract"].replace(" ","_")+".npz")
        np.savez_compressed(path,**{k:x for k,x in d.items() if k!="contract"})
        sources.append({"contract":s["contract"],"counts":c,"observations":len(d["ts"]),
                        "known_stress_all_actions":int(known(d).sum()),"atlas_file":path.name,"sha256":digest(path),
                        "status_counts":dict(Counter(d["status"].ravel().tolist()))})
        data.append(d)
        print("Atlas built:",s["contract"],len(d["ts"]),flush=True)
    folds,results=evaluate(data)
    out={"schema":"edgelab-opportunity-atlas-v1","status":"REUSED_DEVELOPMENT_NO_PROMOTION",
        "revision":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
        "manifest_sha256":mh,"audit_sha256":ah,"reserved_contract_not_evaluated":"ES 09-25",
        "live_trading_enabled":False,"torch_version":torch.__version__,
        "budget":{"scales_seconds":list(SCALES),"steps":STEPS,"channels":list(CHANNELS),
                  "actions":[list(a) for a in ACTIONS],"costs":"1/2 adverse ticks per fill + $5 fee",
                  "decision_interval_seconds":60,"decision_window_et":"09:30–15:29",
                  "entry_delay_ms":250,"score_threshold_cents":THRESHOLD,
                  "outer_folds":4,"model_fits_max":16,"time_prior_fits":4,
                  "evolutionary_candidate_evaluations_max":POP*GENERATIONS*4,
                  "cnn_epochs":EPOCHS,"policies":list(POLICIES),"seed":SEED},
        "sources":sources,"folds":folds,"results":results,
        "eligible_for_later_confirmation_review":[r["policy"] for r in results if r["eligible_for_later_confirmation_review"]],
        "elapsed_seconds":round(time.perf_counter()-start,3),
        "notes":["Seven previously used development contracts only; reserve and later data not decoded. No independent confirmation or annual performance claim.",
                 "60-second opportunity grid, no setup gate. 60 completed bins each of 1s/10s/60s Last returns/range/volume/records/age, no future data. Empty bins retain last observed price, zero activity; reject >60s stale context or a prior interprint gap over 60s.",
                 "Four fixed actions, one ES, bracket triggers relative to slipped entry, market-trigger exit with adverse slippage; 250ms delay and <=5s entry wait. Time deadline relative to delayed decision, not fill. Shared audited path proxy.",
                 "Censor future empty minute or >60s gap; no-entry zero. Complete-case stressed labels shared by all model fits; excluded counts reported. Missing outcome not silently counted as profit.",
                 "All models predict stressed net cents except evolutionary rule, which proposes one conditional action. Train earlier contracts only. Full contract separation; no threshold/architecture selection from outer folds.",
                 "Tree rules and evolutionary thresholds learned only on earlier contracts; rule finalists ranked on last inner training contract. Cluster fitting unsupervised then outcome means estimated on training only.",
                 "Single fixed $20 score gate. All candidates and controls recorded, no automatic reruns or promotion. Screening requires both cost paths valid, baseline DD <=1500, stress DD <2000, >=100 closes, >=10/fold, positive each fold, >=5000 total development net each scenario.",
                 "Account prefix ends at first breach/censor; shadow figures thereafter are hypothetical. No exact breach liquidation, true quotes, fill queue or live trading.",
                 "Session block resampling is descriptive shadow uncertainty; not multiplicity-adjusted or proof of independence. All development folds previously inspected.",
                 "No real-money use or live NinjaScript implementation."]}
    path=dest/("edgelab-opportunity-atlas-v1-"+uuid.uuid4().hex[:12]+".json")
    with path.open("x",encoding="utf-8") as f:
        json.dump(out,f,indent=2,allow_nan=False)
    print("Upload report:",path,flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("manifest","audit","output-dir"):
        p.add_argument("--"+key,type=Path,required=True)
    args=p.parse_args()
    run(args.manifest,args.audit,args.output_dir)


if __name__=="__main__":
    main()

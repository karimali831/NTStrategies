"""Fixed training-only price-zone mechanism diagnostic. No orders or fitting."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import subprocess
import time
import uuid

import numpy as np
from numba import njit

from discovery_v1 import CONTRACTS, digest, SECOND
from outcome_batch import MINUTE
from volume_clock_v9 import read_sessions
from chart_gallery import bars

HORIZONS=(60,300,600)
PRIMARY=300
FRESH=2*SECOND
HARD_GAP=60*SECOND
LOOKBACK=120
ZONE=4
WATCH=600
COOLDOWN=900


def sampled(ts,px,lo,hi):
    """As-of Last, strictly before clock. Age is not a quote or proof of data loss."""
    grid=np.arange(lo,hi,SECOND,dtype=np.int64)
    j=np.searchsorted(ts,grid,side="left")-1
    k=np.maximum(j,0)
    age=np.where(j>=0,grid-ts[k],HARD_GAP+SECOND)
    return grid,px[k].astype(np.int64),age


@njit(cache=True)
def detect(p,age,first,last):
    """Same v11 impulse and transition thresholds; sparse periods pause decisions.
    Last-price path includes unchanged as-of prices during inactivity, not fabricated trades.
    >60s stale terminates watch and invalidates preceding 75m context.
    """
    rows=np.empty((last-first,8),dtype=np.int64)
    n=0
    armed=False
    busy=-1
    hard=np.empty(len(p)+1,dtype=np.int64)
    hard[0]=0
    for k in range(len(p)):
        hard[k+1]=hard[k]+int(age[k]>HARD_GAP)
    for i in range(max(first,4500),last):
        if i<=busy:
            continue
        if hard[i+1]!=hard[i-4500]:
            armed=False
            continue
        fresh=True
        for k in range(6):
            if age[i-k*900]>FRESH:
                fresh=False
        if not fresh:
            continue
        base=np.empty(4,dtype=np.float64)
        for k in range(4):
            base[k]=abs(p[i-(k+1)*900]-p[i-(k+2)*900])
        cut=max(16.,2*np.median(base))
        move=p[i]-p[i-900]
        if abs(move)<cut:
            armed=True
            continue
        if not armed:
            continue
        armed=False
        d=1 if move>0 else -1
        e=i
        transition=-1
        reason=0
        paused=0
        for j in range(i+1,min(i+WATCH+1,len(p))):
            if age[j]>HARD_GAP:
                reason=1
                break
            if age[j]>FRESH:
                paused+=1
                continue
            if d*(p[j]-p[e])>0:
                e=j
            if j<i+10 or age[j-10]>FRESH:
                continue
            retreat=d*(p[e]-p[j])
            net=-d*(p[j]-p[j-10])
            path=0
            for k in range(j-9,j+1):
                path+=abs(p[k]-p[k-1])
            if 4*retreat>=abs(move) and net>=4 and 2*net>=path:
                transition=j
                reason=2
                break
        rows[n,0]=i
        rows[n,1]=d
        rows[n,2]=move
        rows[n,3]=int(np.ceil(cut))
        rows[n,4]=transition
        rows[n,5]=e
        rows[n,6]=reason
        rows[n,7]=paused
        n+=1
        busy=i+COOLDOWN
    return rows[:n]


def reactions(b,first,last,d):
    """Confirmed 1m pivots, two prior and three subsequent completed bars.
    d=+1 means resistance; d=-1 support. Departure >=8 ticks by close.
    Every returned confirmation precedes the excluded impulse window.
    """
    out=[]
    for k in range(first+2,last-3):
        w=b[k-2:k+4]
        if not np.isfinite(w).all():
            continue
        if d==1:
            level=int(round(b[k,1]*4))
            if b[k,1]<max(b[k-2:k,1]) or b[k,1]<=max(b[k+1:k+4,1]):
                continue
            dep=level-int(round(b[k+1:k+4,3].min()*4))
        else:
            level=int(round(b[k,2]*4))
            if b[k,2]>min(b[k-2:k,2]) or b[k,2]>=min(b[k+1:k+4,2]):
                continue
            dep=int(round(b[k+1:k+4,3].max()*4))-level
        if dep>=8:
            out.append((k,level,dep))
    return out


def zone_features(ts,px,vol,lo,b,t,d,extreme):
    # Freeze all inputs before the incoming 15m impulse (completed minutes).
    last=int((t-lo)//MINUTE)-15
    first=last-LOOKBACK
    if first<0 or last>len(b) or not np.isfinite(b[first:last]).all():
        return None
    a,z=np.searchsorted(ts,[lo+first*MINUTE,lo+last*MINUTE],side="left")
    if z<=a:
        return None
    q=px[a:z].astype(np.int64)
    low,high=int(q.min()),int(q.max())
    # Outside previous traded range is an explicit class, not a low-volume zone.
    inside=low<=extreme<=high
    hits=[]
    for k,level,dep in reactions(b,first,last,d):
        if abs(level-extreme)<=ZONE and (not hits or k-hits[-1][0]>=5):
            hits.append((k,level,dep))
    hist=np.bincount(q-low,weights=vol[a:z].astype(np.float64),minlength=high-low+1)
    cs=np.r_[0.,np.cumsum(hist)]
    j=np.arange(len(hist))
    local=cs[np.minimum(len(hist),j+ZONE+1)]-cs[np.maximum(0,j-ZONE)]
    rank=None
    share=None
    if inside and hist.sum()>0:
        v=local[extreme-low]
        rank=float((np.sum(local<v)+.5*np.sum(local==v))/len(local))
        share=float(v/hist.sum())
    return {"reaction_count":len(hits),
            "reaction_mean_ticks":float(np.mean([x[2] for x in hits])) if hits else None,
            "latest_reaction_age_minutes":float((t-lo)/MINUTE-(hits[-1][0]+4)) if hits else None,
            "reaction_prices_ticks":[int(x[1]) for x in hits],
            "profile_low_ticks":low,"profile_high_ticks":high,
            "poc_ticks":int(low+np.argmax(hist)),
            "inside_prior_range":bool(inside),"local_volume_rank":rank,"local_volume_share":share}


def response(ts,px,gaps,t,d):
    """250ms delay; <=1s entry wait and <=5s exit wait.
    Hard interprint gap >60s censors paths. Exit unavailability separate.
    No claims of executable quotes; cost proxies applied in summary.
    """
    ready=t+250_000_000
    a=int(np.searchsorted(ts,ready,side="right"))
    if a>=len(ts) or a==0:
        return {str(h):["CENSORED_END",None] for h in HORIZONS}
    if ts[a]-ts[a-1]>HARD_GAP:
        return {str(h):["CENSORED_GAP",None] for h in HORIZONS}
    if ts[a]>ready+SECOND:
        return {str(h):["NO_ENTRY",0] for h in HORIZONS}
    out={}
    for h in HORIZONS:
        end=ts[a]+h*SECOND
        b=int(np.searchsorted(ts,end,side="left"))
        if b>=len(ts):
            s,v="CENSORED_END",None
        elif gaps[b]!=gaps[a]:
            s,v="CENSORED_GAP",None
        elif ts[b]>end+5*SECOND:
            s,v="CENSORED_EXIT_WAIT",None
        else:
            s,v="OBSERVED",int(d*(int(px[b])-int(px[a]))*1250)
        out[str(h)]=[s,v]
    return out


def net(pair,cost):
    s,v=pair
    if s=="OBSERVED":
        return v-cost
    if s=="NO_ENTRY":
        return 0
    return None


def summarize(rows):
    out={}
    for h in HORIZONS:
        r=[x["response"][str(h)] for x in rows]
        values=[net(x,0) for x in r]
        known=[v for v in values if v is not None]
        out[str(h)]={"attempts":len(r),"statuses":dict(Counter(x[0] for x in r)),
            "known":len(known)}
        for cost,name in ((0,"gross"),(3000,"baseline"),(5500,"stress")):
            v=[net(x,cost) for x in r]
            v=[x for x in v if x is not None]
            out[str(h)][name+"_mean_cents"]=float(np.mean(v)) if v else None
    return out


def groups(rows,mode):
    """Restrict both arms to the prior traded price range.
    Reaction count=1 and middle volume ranks are deliberately excluded.
    """
    a,b=[],[]
    for r in rows:
        z=r["zone"]
        if z is None or not z["inside_prior_range"]:
            continue
        if mode=="reactions":
            n=z["reaction_count"]
            if n>=2:
                a.append(r)
            elif n==0:
                b.append(r)
        else:
            v=z["local_volume_rank"]
            if v is None:
                continue
            if v>=.8:
                a.append(r)
            elif v<=.2:
                b.append(r)
    return a,b


def match(a,b):
    """Deterministic outcome-blind matching, no replacement.
    Exact contract, original direction, 90m transition-time bucket.
    Calipers: initial impulse and threshold within factor 1.5;
    transition latency within 120s. Minimize normalized distance.
    """
    def key(r):
        return (r["contract"],r["direction"],r["time_bucket"])
    buckets=defaultdict(list)
    for r in b:
        buckets[key(r)].append(r)
    used=set()
    pairs=[]
    for x in sorted(a,key=lambda r:(r["contract"],r["transition_ns"])):
        best=None
        for y in buckets[key(x)]:
            ident=(y["contract"],y["transition_ns"])
            if ident in used:
                continue
            m,n=abs(x["impulse_ticks"]),abs(y["impulse_ticks"])
            c,e=x["threshold_ticks"],y["threshold_ticks"]
            delta=abs(x["transition_seconds"]-y["transition_seconds"])
            if max(m,n)>1.5*min(m,n) or max(c,e)>1.5*min(c,e) or delta>120:
                continue
            score=abs(np.log(m/n))+abs(np.log(c/e))+delta/120
            rank=(score,y["transition_ns"])
            if best is None or rank<best[0]:
                best=(rank,ident,y)
        if best is not None:
            used.add(best[1])
            pairs.append((x,best[2]))
    return pairs


def comparison(rows,mode):
    a,b=groups(rows,mode)
    pairs=match(a,b)
    out={"zone_events":len(a),"control_events":len(b),"matched_pairs":len(pairs),
         "unmatched_zone_events":len(a)-len(pairs),
         "unmatched_control_events":len(b)-len(pairs),
         "zone_unmatched_summary":summarize(a),"control_unmatched_summary":summarize(b)}
    results={}
    for h in HORIZONS:
        k=str(h)
        known=[(x,y) for x,y in pairs if net(x["response"][k],0) is not None
                                   and net(y["response"][k],0) is not None]
        r={"jointly_known_pairs":len(known),"censored_pairs":len(pairs)-len(known)}
        for cost,name in ((0,"gross"),(3000,"baseline"),(5500,"stress")):
            u=[net(x["response"][k],cost) for x,y in known]
            v=[net(y["response"][k],cost) for x,y in known]
            r[name]={"zone_mean_cents":float(np.mean(u)) if u else None,
                     "control_mean_cents":float(np.mean(v)) if v else None,
                     "paired_delta_mean_cents":float(np.mean(np.array(u)-np.array(v))) if u else None}
        r["by_contract"]={}
        for c in CONTRACTS[:3]:
            d=[net(x["response"][k],5500)-net(y["response"][k],5500)
               for x,y in known if x["contract"]==c]
            r["by_contract"][c]={"pairs":len(d),"stress_delta_mean_cents":float(np.mean(d)) if d else None}
        results[k]=r
    out["results"]=results
    out["pair_ids"]=[[x["contract"],x["transition_ns"],y["transition_ns"]] for x,y in pairs]
    return out


def build(source,audit,root):
    rows=[]
    counts=Counter()
    for day,lo,hi,ts,px,vol in read_sessions(source,audit,root):
        counts["sessions"]+=1
        g,p,age=sampled(ts,px,lo,hi)
        gaps=np.r_[0,np.cumsum(np.diff(ts)>HARD_GAP,dtype=np.int64)]
        _,b=bars(ts,px,vol,lo,hi,MINUTE)
        for i,d,move,cut,j,e,reason,paused in detect(p,age,930*60,1295*60):
            counts["impulses"]+=1
            counts[("timeout","hard_stale","confirmed")[reason]]+=1
            counts["paused_seconds"]+=int(paused)
            counts["episodes_with_pause"]+=int(paused>0)
            if j<0:
                continue
            t=int(g[i]); u=int(g[j])
            z=zone_features(ts,px,vol,lo,b,t,d,int(p[e]))
            counts["zone_unavailable"]+=int(z is None)
            counts["outside_prior_range"]+=int(z is not None and not z["inside_prior_range"])
            rows.append({"contract":source["contract"],"session":day,"impulse_ns":t,
                         "transition_ns":u,"direction":int(d),"impulse_ticks":int(move),
                         "threshold_ticks":int(cut),"transition_seconds":int((u-t)//SECOND),
                         "time_bucket":int((u-lo-930*MINUTE)//(90*MINUTE)),
                         "extreme_ticks":int(p[e]),"zone":z,
                         "response":response(ts,px,gaps,u,-d)})
    return rows,dict(counts)


def run(manifest_path,audit_path,output_dir):
    begin=time.perf_counter()
    m=json.loads(manifest_path.read_text(encoding="utf-8"))
    a=json.loads(audit_path.read_text(encoding="utf-8"))
    mh,ah=digest(manifest_path),digest(audit_path)
    if (m.get("schema")!="edgelab-tick-store-v1" or not m.get("training_only") or
        m.get("quote_features_allowed") or m.get("discovery_enabled") or
        a.get("schema")!="edgelab-store-audit-v1" or
        a.get("status")!="READBACK_MATCHED_CALENDAR_REVIEW_REQUIRED" or
        a.get("quote_features_allowed") or a.get("manifest_sha256")!=mh or
        any([s["contract"] for s in o["sources"]]!=CONTRACTS for o in (m,a))):
        raise ValueError("matched audited development store required")
    rows=[]
    reports=[]
    for s,x in zip(m["sources"][:3],a["sources"][:3],strict=True):
        r,c=build(s,x,manifest_path.parent)
        rows.extend(r)
        reports.append({"contract":s["contract"],**c,"all_transition_response":summarize(r)})
        print("Zone episodes:",s["contract"],c,flush=True)
    out={"schema":"edgelab-price-zone-v12","status":"TRAINING_DIAGNOSTICS_ONLY",
         "revision":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
         "manifest_sha256":mh,"audit_sha256":ah,"reserved_contract_not_evaluated":"ES 09-25",
         "live_trading_enabled":False,"new_policy_searches":0,"primary_horizon_seconds":PRIMARY,
         "contracts":reports,"all_transition_response":summarize(rows),
         "comparisons":{k:comparison(rows,k) for k in ("reactions","volume")},
         "episodes":rows,"elapsed_seconds":round(time.perf_counter()-begin,3),
         "notes":["Training only: first three contracts. No independent evidence, fitting, bracket simulation or drawdown claim.",
         "Same v11 impulse/transition magnitude rules, fresh endpoints required; sparse observations pause decisions, hard stale >60s terminates. As-of Last is not a fabricated fill.",
         "Reference window fixed 120 completed minutes before current 15m impulse. No previous session memory. Confirmed pivots use two earlier/three later completed bars within reference window.",
         "Directional prior reactions within +/-4 ticks of extreme, at least 8 ticks departure by close, at least 5 minutes between counted pivots. Reference extreme is known at transition, not impulse.",
         "Volume-at-price is traded Last volume, not depth, delta or absorption. Local 9-tick volume rank across prior traded range, midpoint tie rank. Outside range and unavailable separate.",
         "Two fixed comparisons: >=2 versus zero reactions; >=80th versus <=20th volume rank. 300s primary, 60/600s descriptive. No selection based on other horizons.",
         "Exact contract/direction/90m time bucket and magnitude, threshold, latency calipers; greedy chronological matching without replacement, before inspecting outcomes. Remaining confounding and correlated episodes possible.",
         "Jointly known matched pairs only for differences; censored counts explicit, no-entry zero. Fixed cost proxies $30/$55, no assumed real fills. No p-values or causal effect claim.",
         "V12 changes stale and exit wait conventions, so aggregate change versus v11 is not a controlled improvement estimate. All thresholds provisional and fixed before run."]}
    output_dir.mkdir(parents=True,exist_ok=True)
    dest=output_dir/("edgelab-price-zone-v12-"+uuid.uuid4().hex[:12]+".json")
    with dest.open("x",encoding="utf-8") as f:
        json.dump(out,f,indent=2,allow_nan=False)
    print("Price-zone report:",dest)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("manifest","audit","output-dir"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    run(a.manifest,a.audit,a.output_dir)


if __name__=="__main__":
    main()

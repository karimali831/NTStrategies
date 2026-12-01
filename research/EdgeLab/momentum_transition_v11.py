"""Training-only impulse/transition observations. No policy search or deployment."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import uuid
import time

import numpy as np
from numba import njit

from discovery_v1 import CONTRACTS, digest, SECOND
from outcome_batch import MINUTE
from volume_clock_v9 import read_sessions

HORIZONS=(10,30,60,120,300,600)
DELAY_MS=250
GAP=5*SECOND
IMPULSE=900  # seconds
WATCH=600
COOLDOWN=900
LEVEL_NAMES=("overnight_high","overnight_low","opening_high","opening_low","pre_impulse_high","pre_impulse_low")


def sampled(ts,px,lo,hi):
    """At each exact second, only prints strictly before that second are known.
    As-of Last permitted for <=2s; otherwise mark unavailable. No future fill.
    """
    grid=np.arange(lo,hi,SECOND,dtype=np.int64)
    j=np.searchsorted(ts,grid,side="left")-1
    k=np.maximum(j,0)
    valid=(j>=0)&(grid-ts[k]<=2*SECOND)
    return grid,px[k].astype(np.int64),valid


@njit(cache=True)
def detect(p,valid,first,last):
    """One episode per threshold crossing, no outcome-selected events.
    Threshold: max(16 ticks, twice median abs displacement of four
    nonoverlapping 15m blocks preceding the current 15m block).
    Track the original direction's running extreme for up to 10 minutes.
    Transition requires >=25% retracement of initial displacement,
    >=4 opposing ticks over 10s and sampled efficiency >=0.5.
    Return impulse index, original direction, displacement, threshold,
    transition index (-1 if none), extreme index at transition/end, termination.
    """
    rows=np.empty((last-first,7),dtype=np.int64)
    n=0
    armed=False
    busy=-1
    for i in range(max(first,4500),last):
        if i<=busy:
            continue
        known=True
        for k in range(6):
            if not valid[i-k*IMPULSE]:
                known=False
        if not known:
            armed=False
            continue
        # Reject long gaps within the prior history, using the as-of validity.
        # Up to 10 consecutive invalid sampled seconds allowed.
        base=np.empty(4,dtype=np.float64)
        for k in range(4):
            base[k]=abs(p[i-(k+1)*IMPULSE]-p[i-(k+2)*IMPULSE])
        cut=max(16.,2*np.median(base))
        move=p[i]-p[i-IMPULSE]
        if abs(move)<cut:
            armed=True
            continue
        if not armed:
            continue
        armed=False
        run=0
        for j in range(i-4500,i+1):
            run=0 if valid[j] else run+1
            if run>10:
                known=False
                break
        if not known:
            continue
        d=1 if move>0 else -1
        e=i
        transition=-1
        reason=0
        for j in range(i+1,min(i+WATCH+1,len(p))):
            if not valid[j]:
                # Missing samples do not imply a reversal. Terminate episode.
                reason=1
                break
            if d*(p[j]-p[e])>0:
                e=j
            if j<i+10:
                continue
            retreat=d*(p[e]-p[j])
            net=-d*(p[j]-p[j-10])
            path=0
            ok=True
            for k in range(j-9,j+1):
                if not valid[k-1] or not valid[k]:
                    ok=False
                path+=abs(p[k]-p[k-1])
            if ok and 4*retreat>=abs(move) and net>=4 and 2*net>=path:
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
        n+=1
        # Fixed cooldown independent of future price response or trade result.
        busy=i+COOLDOWN
    return rows[:n]


def frozen_levels(ts,px,lo,t):
    """Only reference ranges completed at impulse detection.
    Pre-impulse range excludes entire current 15m impulse window.
    Return unavailable when any minute in a reference range is empty.
    """
    ranges=[(lo,lo+930*MINUTE),(lo+930*MINUTE,lo+945*MINUTE),
            (t-75*MINUTE,t-15*MINUTE)]
    out=[]
    for a,b in ranges:
        if a<lo or b>t:
            out.extend([None,None])
            continue
        grid=np.r_[np.arange(a,b,MINUTE,dtype=np.int64),b]
        ix=np.searchsorted(ts,grid,side="left")
        if np.any(np.diff(ix)==0):
            out.extend([None,None])
            continue
        q=px[ix[0]:ix[-1]]
        out.extend([int(q.max()),int(q.min())])
    return dict(zip(LEVEL_NAMES,out))


def response(ts,px,gaps,t,d):
    """Fixed markouts from first print strictly after decision+250ms.
    1s entry/exit wait, >5s intertick gap invalidates unresolved path.
    No brackets, no assumed executable quotes or account returns.
    """
    ready=t+DELAY_MS*1_000_000
    a=int(np.searchsorted(ts,ready,side="right"))
    out={}
    if a>=len(ts) or a==0:
        return {str(h):["CENSORED_END",None] for h in HORIZONS}
    if ts[a]-ts[a-1]>GAP:
        return {str(h):["CENSORED_GAP",None] for h in HORIZONS}
    if ts[a]>ready+SECOND:
        return {str(h):["NO_ENTRY",0] for h in HORIZONS}
    for h in HORIZONS:
        end=ts[a]+h*SECOND
        b=int(np.searchsorted(ts,end,side="left"))
        if b>=len(ts):
            out[str(h)]=["CENSORED_END",None]
        elif gaps[b]!=gaps[a] or ts[b]>end+SECOND:
            out[str(h)]=["CENSORED_GAP",None]
        else:
            out[str(h)]=["OBSERVED",int(d*(int(px[b])-int(px[a]))*1250)]
    return out


def summaries(rows,mode):
    r=[x[mode] for x in rows if x.get(mode) is not None]
    out={}
    for h in HORIZONS:
        pairs=[x[str(h)] for x in r]
        counts=Counter(s for s,v in pairs)
        gross=sum(v for s,v in pairs if s=="OBSERVED")
        filled=counts["OBSERVED"]
        known=filled+counts["NO_ENTRY"]
        out[str(h)]={"attempts":len(pairs),"statuses":dict(counts),"known":known,
            "gross_mean_cents":gross/known if known else None,
            "baseline_mean_cents":(gross-3000*filled)/known if known else None,
            "stress_mean_cents":(gross-5500*filled)/known if known else None}
    return out


def summarize(rows):
    return {"impulses":len(rows),"transitions":sum(r["transition_ns"] is not None for r in rows),
        "termination":dict(Counter(r["termination"] for r in rows)),
        "responses":{m:summaries(rows,m) for m in ("follow_impulse","fade_impulse","follow_at_transition","reverse_at_transition")}}


def build(source,audit,root):
    rows=[]
    sessions=0
    for day,lo,hi,ts,px,vol in read_sessions(source,audit,root):
        sessions+=1
        grid,p,valid=sampled(ts,px,lo,hi)
        gaps=np.r_[0,np.cumsum(np.diff(ts)>GAP,dtype=np.int64)]
        # 09:30–15:35 ET: allows full observation + 600s markout before close.
        for i,d,move,cut,j,e,reason in detect(p,valid,930*60,1295*60):
            t=int(grid[i])
            lev=frozen_levels(ts,px,lo,t)
            near=[k for k,v in lev.items() if v is not None and abs(v-int(p[i]))<=8]
            row={"contract":source["contract"],"session":day,"impulse_ns":t,
                "direction":int(d),"impulse_ticks":int(move),"threshold_ticks":int(cut),
                "price_ticks":int(p[i]),"levels_ticks":lev,"near_level_at_impulse":near,
                "transition_ns":int(grid[j]) if j>=0 else None,
                "termination":("timeout","missing_sample","confirmed")[reason],
                "follow_impulse":response(ts,px,gaps,t,d),
                "fade_impulse":response(ts,px,gaps,t,-d),
                "follow_at_transition":None,"reverse_at_transition":None}
            if j>=0:
                u=int(grid[j])
                row.update({"extreme_ticks":int(p[e]),"transition_price_ticks":int(p[j]),
                    "near_level_at_extreme":[k for k,v in lev.items() if v is not None and abs(v-int(p[e]))<=8],
                    "transition_seconds":float((u-t)/SECOND),
                    "follow_at_transition":response(ts,px,gaps,u,d),
                    "reverse_at_transition":response(ts,px,gaps,u,-d)})
            rows.append(row)
    return rows,sessions


def run(manifest_path,audit_path,gallery_path,output_dir):
    start=time.perf_counter()
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    audit=json.loads(audit_path.read_text(encoding="utf-8"))
    gallery=json.loads(gallery_path.read_text(encoding="utf-8"))
    mh,ah=digest(manifest_path),digest(audit_path)
    if (manifest.get("schema")!="edgelab-tick-store-v1" or not manifest.get("training_only") or
        manifest.get("quote_features_allowed") or manifest.get("discovery_enabled") or
        audit.get("schema")!="edgelab-store-audit-v1" or
        audit.get("status")!="READBACK_MATCHED_CALENDAR_REVIEW_REQUIRED" or
        audit.get("manifest_sha256")!=mh or audit.get("quote_features_allowed") or
        any([s["contract"] for s in o["sources"]]!=CONTRACTS for o in (manifest,audit)) or
        gallery.get("schema")!="edgelab-chart-gallery-v1" or gallery.get("manifest_sha256")!=mh or
        gallery.get("audit_sha256")!=ah or gallery.get("contracts")!=CONTRACTS[:3]):
        raise ValueError("matched audited store and chart gallery required")
    rows=[]
    contracts=[]
    for s,a in zip(manifest["sources"][:3],audit["sources"][:3],strict=True):
        r,n=build(s,a,manifest_path.parent)
        if n!=gallery["candidate_counts"][s["contract"]]["session"]:
            raise ValueError("gallery session count mismatch")
        rows.extend(r)
        contracts.append({"contract":s["contract"],"sessions":n,**summarize(r)})
        print("Impulse episodes:",s["contract"],len(r),flush=True)
    confirmed=[r for r in rows if r["transition_ns"] is not None]
    out={"schema":"edgelab-momentum-transition-v11","status":"TRAINING_DIAGNOSTICS_ONLY",
        "revision":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
        "manifest_sha256":mh,"audit_sha256":ah,"gallery_sha256":digest(gallery_path),
        "reserved_contract_not_evaluated":"ES 09-25","new_policy_searches":0,
        "live_trading_enabled":False,"contracts":contracts,"aggregate":summarize(rows),
        "transition_near_frozen_level":summarize([r for r in confirmed if r["near_level_at_extreme"]]),
        "transition_not_near_frozen_level":summarize([r for r in confirmed if not r["near_level_at_extreme"]]),
        "episodes":rows,"elapsed_seconds":round(time.perf_counter()-start,3),
        "notes":["First three training contracts only. No selection from gallery outcome labels, no fitting or profitability claim.",
                 "One-second causal as-of observations, strictly pre-second prints, max age 2s; not OnEachTick NinjaScript.",
                 "15m impulse threshold max(16 ticks, twice median preceding four nonoverlapping 15m moves); fixed 15m cooldown, threshold crossing only.",
                 "09:30–15:35 ET impulse starts; observe up to 10m for opposing transition; missing sampled price terminates watch.",
                 "Transition requires 25% initial impulse retracement, four opposing ticks over 10s and sampled efficiency >=0.5.",
                 "Level ranges frozen at impulse; proximity <=8 ticks at observed extreme for confirmed events. Unavailable levels not evidence of absence.",
                 "Four markout controls, 250ms entry delay, $30/$55 cost assumptions. Censored excluded and counted; no-entry zero.",
                 "Fixed horizon marks are not actual trade PnL, stop/target simulation, account DD or independent evidence. Overlap possible.",
                 "All thresholds are provisional descriptive hypotheses fixed before running, not optimized. No reserve or confirmation contracts opened."]}
    output_dir.mkdir(parents=True,exist_ok=True)
    dest=output_dir/("edgelab-momentum-transition-v11-"+uuid.uuid4().hex[:12]+".json")
    with dest.open("x",encoding="utf-8") as f:
        json.dump(out,f,indent=2,allow_nan=False)
    print("Transition report:",dest)
    return dest


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("manifest","audit","gallery","output-dir"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    run(a.manifest,a.audit,a.gallery,a.output_dir)


if __name__=="__main__":
    main()

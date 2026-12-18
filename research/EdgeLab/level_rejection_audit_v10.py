"""Explain v10 confirmation attrition, without fitting or testing another policy."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import time
import uuid

import numpy as np

from discovery_v1 import CONTRACTS, digest, SECOND
from volume_clock_v9 import read_sessions
from level_rejection_v10 import FAMILIES, GAP, levels, scan, confirm


def sampled_efficiency(ts,px,j,d):
    """Descriptive 250ms last-price sampling, anchored at observed tick j.
    Do not use a later same-timestamp record or stale observation >1s.
    Not an alternative trading rule.
    """
    grid=ts[j]-np.arange(12,-1,-1,dtype=np.int64)*250_000_000
    ix=np.searchsorted(ts[:j+1],grid,side="right")-1
    if ix[0]<0 or np.any(grid-ts[ix]>SECOND):
        return None
    p=px[ix].astype(np.int64)
    return float(d*(p[-1]-p[0])/max(1,np.abs(np.diff(p)).sum()))


def inspect(ts,px,path,gaps,i,d,level):
    """Reproduce exact v10 admissible prefix and every velocity/efficiency gate.
    Separate unqualified velocity from efficiency and cancellations.
    Later observations in the 5s window are diagnostic only.
    """
    end=int(np.searchsorted(ts,ts[i]+5*SECOND,side="right"))
    j=np.arange(i,end,dtype=np.int64)
    dist=d*(px[j].astype(np.int64)-level)
    bad=(dist<0)|(dist>8)|(gaps[j]!=gaps[i])
    cut=np.flatnonzero(bad)
    stop=int(cut[0]) if len(cut) else len(j)
    reason="timeout"
    if len(cut):
        k=int(cut[0])
        reason="gap" if gaps[j[k]]!=gaps[i] else "rebreak" if dist[k]<0 else "chase"
    before=np.searchsorted(ts,ts[j]-3*SECOND,side="right")-1
    a=np.maximum(before,0)
    valid=(before>=0)&(ts[j]-3*SECOND-ts[a]<=SECOND)&(gaps[j]==gaps[a])
    net=d*(px[j].astype(np.int64)-px[a].astype(np.int64))
    vel=np.divide(net,(ts[j]-ts[a])/SECOND,out=np.zeros(len(j)),where=ts[j]>ts[a])
    eff=net/np.maximum(1,path[j]-path[a])
    eligible=valid & (np.arange(len(j))<stop)
    speed=eligible & (vel>=3)
    both=speed & (eff>=.65)
    first=int(j[np.flatnonzero(both)[0]]) if both.any() else -1
    best=int(np.argmax(np.where(eligible,vel,-np.inf))) if eligible.any() else -1
    return {"confirmation_index":first,
            "outcome":"confirmed" if first>=0 else reason,
            "valid_motion":bool(eligible.any()),"velocity_pass":bool(speed.any()),
            "efficiency_pass":bool((eligible&(eff>=.65)).any()),
            "joint_pass_after_cancellation":bool((valid&(vel>=3)&(eff>=.65)&(np.arange(len(j))>=stop)).any()),
            "max_admissible_velocity":float(vel[best]) if best>=0 else None,
            "raw_efficiency_at_max_velocity":float(eff[best]) if best>=0 else None,
            "sampled_efficiency_at_max_velocity":sampled_efficiency(ts,px,int(j[best]),d) if best>=0 else None,
            "max_efficiency_at_passing_velocity":float(eff[speed].max()) if speed.any() else None}


def describe(rows):
    counts=Counter()
    for r in rows:
        counts[r["outcome"]]+=1
        for k in ("valid_motion","velocity_pass","efficiency_pass","joint_pass_after_cancellation"):
            counts[k]+=int(r[k])
        counts["velocity_without_confirmation"]+=int(r["velocity_pass"] and r["confirmation_index"]<0)
    stats={}
    for k in ("max_admissible_velocity","raw_efficiency_at_max_velocity",
              "sampled_efficiency_at_max_velocity","max_efficiency_at_passing_velocity",
              "sweep_depth_ticks","sweep_seconds"):
        v=[r[k] for r in rows if r[k] is not None]
        stats[k]={"n":len(v),"percentiles_10_50_90_99":np.percentile(v,[10,50,90,99]).tolist() if v else None}
    pairs=[r for r in rows if r["sampled_efficiency_at_max_velocity"] is not None]
    dif=[r["sampled_efficiency_at_max_velocity"]-r["raw_efficiency_at_max_velocity"] for r in pairs]
    return {"events":len(rows),"counts":dict(counts),"distributions":stats,
            "paired_efficiency_delta_median":float(np.median(dif)) if dif else None}


def run(manifest_path,audit_path,v10_path,output_dir):
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    audit=json.loads(audit_path.read_text(encoding="utf-8"))
    old=json.loads(v10_path.read_text(encoding="utf-8"))
    mh,ah=digest(manifest_path),digest(audit_path)
    if (manifest.get("schema")!="edgelab-tick-store-v1" or not manifest.get("training_only") or
        manifest.get("quote_features_allowed") or manifest.get("discovery_enabled") or
        audit.get("schema")!="edgelab-store-audit-v1" or
        audit.get("status")!="READBACK_MATCHED_CALENDAR_REVIEW_REQUIRED" or
        audit.get("quote_features_allowed") or audit.get("manifest_sha256")!=mh or
        any([s["contract"] for s in o["sources"]]!=CONTRACTS for o in (manifest,audit)) or
        old.get("schema")!="edgelab-level-rejection-v10" or
        old.get("status")!="REUSED_DEVELOPMENT_NO_PROMOTION" or
        old.get("manifest_sha256")!=mh or old.get("audit_sha256")!=ah or
        old.get("reserved_contract_not_evaluated")!="ES 09-25" or
        [r["contract"] for r in old["diagnostics"]]!=CONTRACTS[:7]):
        raise ValueError("matched audited v10 store required")
    begin=time.perf_counter()
    all_rows=[]
    reports=[]
    # First three training contracts only. No label generation or test replay.
    for s,a,expected in zip(manifest["sources"][:3],audit["sources"][:3],old["diagnostics"][:3],strict=True):
        rows=[]
        counts=Counter()
        for day,lo,hi,ts,px,vol in read_sessions(s,a,manifest_path.parent):
            counts["sessions"]+=1
            path=np.r_[np.int64(0),np.cumsum(np.abs(np.diff(px.astype(np.int64))),dtype=np.int64)]
            gaps=np.r_[np.int64(0),np.cumsum(np.diff(ts)>GAP,dtype=np.int64)]
            for i,f,d,level,depth,elapsed in scan(ts,px,lo,levels(ts,px,lo)):
                r=inspect(ts,px,path,gaps,i,d,level)
                if r["confirmation_index"]!=confirm(ts,px,path,i,d,level):
                    raise ValueError("confirmation parity mismatch")
                counts[FAMILIES[f]]+=1
                counts["confirmed"]+=int(r["confirmation_index"]>=0)
                rows.append({**r,"family":FAMILIES[f],"sweep_depth_ticks":int(depth),"sweep_seconds":float(elapsed/SECOND)})
        for k in ("sessions","confirmed",*FAMILIES):
            if counts[k]!=expected.get(k,0):
                raise ValueError("v10 reproduction mismatch: "+s["contract"]+" "+k)
        all_rows.extend(rows)
        reports.append({"contract":s["contract"],**describe(rows)})
        print("Reproduced training events:",s["contract"],dict(counts),flush=True)
    out={"schema":"edgelab-level-rejection-audit-v10","status":"TRAINING_DIAGNOSTICS_ONLY",
         "revision":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
         "manifest_sha256":mh,"audit_sha256":ah,"v10_sha256":digest(v10_path),
         "reserved_contract_not_evaluated":"ES 09-25","new_policy_searches":0,
         "training_contracts":reports,"aggregate":describe(all_rows),
         "by_family":{f:describe([r for r in all_rows if r["family"]==f]) for f in FAMILIES},
         "elapsed_seconds":round(time.perf_counter()-begin,3),
         "notes":["Reproduces v10 counts and exact confirmation index on each initial training event.",
                  "Outcome categories confirmed, rebreak, chase, gap, timeout are exclusive. Other gate counts overlap.",
                  "Joint pass after cancellation is descriptive hindsight, not a tradable signal.",
                  "250ms sampling compares efficiency at the same maximum-admissible-velocity tick, not a new entry policy.",
                  "Maxima inspect the entire admissible window for diagnostics only. No PnL, labels, model fitting or threshold selection.",
                  "Only ES 12-23, 03-24, 06-24 decoded; no new test/reserve evaluation."]}
    output_dir.mkdir(parents=True,exist_ok=True)
    dest=output_dir/("edgelab-level-rejection-audit-v10-"+uuid.uuid4().hex[:12]+".json")
    with dest.open("x",encoding="utf-8") as f:
        json.dump(out,f,indent=2,allow_nan=False)
    print("Momentum audit:",dest)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("manifest","audit","v10-report","output-dir"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    run(a.manifest,a.audit,a.v10_report,a.output_dir)


if __name__=="__main__":
    main()

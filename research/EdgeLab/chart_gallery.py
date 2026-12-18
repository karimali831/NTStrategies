"""Generate a reproducible visual research gallery from the ES training tick store.
No trading, fitting, or reserve access. Outcome-selected examples are hindsight only.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import uuid
import zipfile
from zoneinfo import ZoneInfo

import numpy as np
import pyarrow.parquet as pq

from discovery_v1 import CONTRACTS, digest, SECOND
from outcome_batch import MINUTE, session_bounds
from volume_clock_v9 import read_sessions
from level_rejection_v10 import levels, scan, FAMILIES
from level_rejection_audit_v10 import inspect

NY=ZoneInfo("America/New_York")
SEED="edgelab-gallery-v1"
TRAIN=tuple(CONTRACTS[:3])


def stable_key(*parts):
    return hashlib.sha256(("|".join([SEED,*map(str,parts)])).encode()).hexdigest()


def et(t):
    return datetime.fromtimestamp(int(t)/SECOND,timezone.utc).astimezone(NY).isoformat()


def bars(ts,px,vol,lo,hi,width):
    """Dense half-open bars, labelled by start. Missing intervals remain NaN."""
    grid=np.arange(lo,hi,width,dtype=np.int64)
    edges=np.r_[grid,np.int64(hi)]
    ix=np.searchsorted(ts,edges,side="left")
    out=np.full((len(grid),5),np.nan)
    for k in np.flatnonzero(np.diff(ix)>0):
        a,b=ix[k:k+2]
        p=px[a:b]
        out[k]=(p[0]/4,p.max()/4,p.min()/4,p[-1]/4,vol[a:b].sum(dtype=np.int64))
    return grid,out


def impulse_examples(grid,b,lo):
    """Descriptive hindsight sampler, NOT a detector or trading rule.
    Anchor is completed minute end. Require 30m before and 20m after.
    15m incoming close displacement >=16 ticks; at least half that displacement
    in the same/opposite direction over next 10m. Rank by incoming magnitude,
    not future profit. This intentionally supplies both outcome classes.
    """
    c=b[:,3]
    result=[]
    for k in range(29,len(c)-20):
        t=int(grid[k]+MINUTE)
        if not lo+945*MINUTE<=t<=lo+1300*MINUTE:
            continue
        if not np.isfinite(b[k-29:k+21]).all():
            continue
        incoming=float((c[k]-c[k-15])*4)
        if abs(incoming)<16:
            continue
        future=float((c[k+10]-c[k])*4)
        ratio=future/incoming
        if ratio<=-.5:
            kind="impulse_reversal"
        elif ratio>=.5:
            kind="impulse_continuation"
        else:
            continue
        result.append({"kind":kind,"anchor_ns":t,"incoming_ticks":incoming,
                       "next_10m_ticks":future,"score":abs(incoming)})
    return result


def pick(best,new):
    """Strongest preceding impulse; deterministic earliest timestamp tie."""
    if best is None or (new["score"],-new["anchor_ns"])>(best["score"],-best["anchor_ns"]):
        return new
    return best


def select(source,audit,root):
    contract=source["contract"]
    best={"session":None,"impulse_reversal":None,"impulse_continuation":None,"v10_rebreak":None}
    counts={k:0 for k in best}
    for day,lo,hi,ts,px,vol in read_sessions(source,audit,root):
        grid,b=bars(ts,px,vol,lo,hi,MINUTE)
        base={"contract":contract,"session":day}
        key=stable_key(contract,day)
        counts["session"]+=1
        if best["session"] is None or key<best["session"]["key"]:
            best["session"]={**base,"kind":"session","key":key}
        for row in impulse_examples(grid,b,lo):
            kind=row["kind"]
            counts[kind]+=1
            best[kind]=pick(best[kind],{**base,**row})
        path=np.r_[np.int64(0),np.cumsum(np.abs(np.diff(px.astype(np.int64))),dtype=np.int64)]
        gaps=np.r_[np.int64(0),np.cumsum(np.diff(ts)>5*SECOND,dtype=np.int64)]
        for i,f,d,level,depth,elapsed in scan(ts,px,lo,levels(ts,px,lo)):
            r=inspect(ts,px,path,gaps,i,d,level)
            if r["outcome"]!="rebreak":
                continue
            t=int(ts[i])
            counts["v10_rebreak"]+=1
            key=stable_key(contract,t)
            if best["v10_rebreak"] is None or key<best["v10_rebreak"]["key"]:
                best["v10_rebreak"]={**base,"kind":"v10_rebreak","key":key,
                    "anchor_ns":t,"family":FAMILIES[f],"direction":int(d),
                    "level_ticks":int(level),"depth_ticks":int(depth),
                    "sweep_seconds":float(elapsed/SECOND)}
    return [v for v in best.values() if v is not None],counts


def draw_candles(ax,grid,b,width,origin):
    from matplotlib.collections import LineCollection
    from matplotlib.patches import Rectangle
    x=(grid-origin)/MINUTE
    valid=np.isfinite(b[:,3])
    for up,color in ((True,"#167c69"),(False,"#be454b")):
        idx=np.flatnonzero(valid & ((b[:,3]>=b[:,0])==up))
        if len(idx):
            seg=[[(x[i],b[i,2]),(x[i],b[i,1])] for i in idx]
            ax.add_collection(LineCollection(seg,colors=color,linewidths=.8))
            for i in idx:
                o,h,l,c,v=b[i]
                ax.add_patch(Rectangle((x[i]-.35*width/MINUTE,min(o,c)),
                    .7*width/MINUTE,max(abs(c-o),.025),facecolor=color,edgecolor=color,linewidth=.4))
    ax.autoscale_view()
    ax.set_xlim(x[0]-.5*width/MINUTE,x[-1]+.5*width/MINUTE)
    ax.set_ylabel("ES price (points)")
    ax.ticklabel_format(axis="y",style="plain",useOffset=False)
    ax.grid(alpha=.18)


def time_axis(ax,origin,unit):
    from matplotlib.ticker import FuncFormatter,MaxNLocator
    fmt="%H:%M" if unit==MINUTE else "%H:%M:%S"
    ax.xaxis.set_major_locator(MaxNLocator(8))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x,p:datetime.fromtimestamp(
        (origin+int(x*unit))/SECOND,timezone.utc).astimezone(NY).strftime(fmt)))
    ax.set_xlabel("Exchange time (ET)")


def render(row,ts,px,vol,lo,hi,dest):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    session=row["kind"]=="session"
    fig,axes=plt.subplots(2 if session else 3,1,figsize=(14,8 if session else 12),
                         constrained_layout=True,gridspec_kw={"height_ratios":[3,1] if session else [2,3,2]})
    try:
        fig.suptitle(f'{row["contract"]} | {row["session"]} | {row["kind"].replace("_"," ").upper()}',
                    fontsize=16,fontweight="bold")
        grid,b=bars(ts,px,vol,lo,hi,5*MINUTE)
        draw_candles(axes[0],grid,b,5*MINUTE,lo)
        axes[0].axvspan(930,1320,color="#7094bc",alpha=.10,label="US cash session")
        axes[0].set_title("Complete Globex session | 5-minute OHLC")
        time_axis(axes[0],lo,MINUTE)
        if session:
            axes[0].legend(loc="upper left")
            axes[1].bar((grid-lo)/MINUTE,b[:,4],width=3.5,color="#647b92")
            axes[1].set_xlim(0,1380)
            axes[1].set_ylabel("Volume")
            axes[1].set_title("Reported traded volume per 5-minute bar")
            time_axis(axes[1],lo,MINUTE)
        else:
            t=row["anchor_ns"]
            axes[0].axvline((t-lo)/MINUTE,color="#b27a20",linewidth=1.5,label="Diagnostic anchor")
            axes[0].legend(loc="upper left")
            a=max(lo,(t//MINUTE-30)*MINUTE)
            z=min(hi,(t//MINUTE+21)*MINUTE)
            g,m=bars(ts,px,vol,a,z,MINUTE)
            draw_candles(axes[1],g,m,MINUTE,t)
            axes[1].axvline(0,color="#b27a20",linewidth=1.5)
            axes[1].axvspan(0,(z-t)/MINUTE,color="#b27a20",alpha=.08)
            axes[1].set_title("One-minute context | shaded region is AFTER the anchor (hindsight)")
            time_axis(axes[1],t,MINUTE)
            a=max(lo,t-60*SECOND)
            z=min(hi,t+120*SECOND)
            g,m=bars(ts,px,vol,a,z,SECOND)
            axes[2].plot((g+SECOND-t)/SECOND,m[:,3],color="#315d86",linewidth=1.1,marker=".",markersize=2)
            axes[2].axvline(0,color="#b27a20",linewidth=1.5)
            axes[2].axvspan(0,(z-t)/SECOND,color="#b27a20",alpha=.08)
            axes[2].set_xlim((a-t)/SECOND,(z-t)/SECOND)
            axes[2].set_ylabel("ES price (points)")
            axes[2].ticklabel_format(axis="y",style="plain",useOffset=False)
            axes[2].grid(alpha=.18)
            axes[2].set_title("One-second Last closes | gaps not filled | no simulated entry")
            time_axis(axes[2],t,SECOND)
            if "level_ticks" in row:
                for ax in axes[1:]:
                    ax.axhline(row["level_ticks"]/4,color="#80529a",linestyle="--",label="Frozen v10 level")
                    ax.legend(loc="best")
            info=f'Anchor: {et(t)} | retrospective visual example, NOT a trade'
            if "incoming_ticks" in row:
                info+=f' | prior 15m: {row["incoming_ticks"]:+.0f}t | next 10m: {row["next_10m_ticks"]:+.0f}t'
            if "family" in row:
                info+=f' | {row["family"]} | sweep {row["depth_ticks"]}t'
            fig.supxlabel(info,fontsize=10)
        fig.savefig(dest,dpi=140,facecolor="white")
    finally:
        plt.close(fig)


def run(manifest_path,audit_path,output_dir):
    import matplotlib
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    audit=json.loads(audit_path.read_text(encoding="utf-8"))
    mh=digest(manifest_path)
    if (manifest.get("schema")!="edgelab-tick-store-v1" or not manifest.get("training_only") or
        manifest.get("quote_features_allowed") or manifest.get("discovery_enabled") or
        audit.get("schema")!="edgelab-store-audit-v1" or
        audit.get("status")!="READBACK_MATCHED_CALENDAR_REVIEW_REQUIRED" or
        audit.get("quote_features_allowed") or audit.get("manifest_sha256")!=mh or
        any([s["contract"] for s in o["sources"]]!=CONTRACTS for o in (manifest,audit))):
        raise ValueError("matched audited training store required")
    root=manifest_path.parent
    dest=output_dir/("edgelab-chart-gallery-"+uuid.uuid4().hex[:12])
    dest.mkdir(parents=True,exist_ok=False)
    entries=[]
    counts={}
    for s,a in zip(manifest["sources"][:3],audit["sources"][:3],strict=True):
        rows,n=select(s,a,root)
        counts[s["contract"]]=n
        print("Selected chart examples:",s["contract"],n,flush=True)
        path=root/(s["contract"].replace(" ","_")+".parquet")
        if digest(path)!=s["parquet_sha256"]:
            raise ValueError("source changed between selection and render")
        for row in rows:
            lo,hi=session_bounds(row["session"])
            table=pq.read_table(path,columns=["timestamp_ns","last_ticks","volume"],
                filters=[("timestamp_ns",">=",lo),("timestamp_ns","<",hi)])
            ts,px,vol=[table[k].to_numpy() for k in ("timestamp_ns","last_ticks","volume")]
            if len(ts)!=a["session_records"][row["session"]]:
                raise ValueError("session count mismatch")
            name=f'{row["contract"].replace(" ","_")}_{row["session"]}_{row["kind"]}.png'
            render(row,ts,px,vol,lo,hi,dest/name)
            entries.append({**row,"file":name,"sha256":digest(dest/name),
                            "anchor_et":et(row["anchor_ns"]) if "anchor_ns" in row else None,
                            "tick_records":len(ts)})
    report={"schema":"edgelab-chart-gallery-v1","status":"VISUAL_DIAGNOSTICS_ONLY",
            "revision":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
            "manifest_sha256":mh,"audit_sha256":digest(audit_path),
            "contracts":list(TRAIN),"reserved_contract_not_evaluated":"ES 09-25",
            "candidate_counts":counts,"charts":entries,
            "notes":["Only first three training contracts decoded. No fitted model, strategy trades or new policy search.",
                "Session and v10 rebreak selected by deterministic hash independent of magnitude; rebreak class itself is outcome-selected.",
                "Impulse examples intentionally use future 10m response to select contrasting examples; rank by prior 15m magnitude. Not random or representative frequency evidence.",
                "Missing intervals remain blank; no forward fill. Bars use half-open intervals and candles labelled by start; 1s line labelled by close interval end.",
                "An anchor is an inspection reference, never a simulated entry. Shaded post-anchor data cannot be used as live input.",
                "If a category has no eligible example, it is omitted rather than fabricated."]}
    report_path=dest/"chart-gallery.json"
    report_path.write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
    archive=dest/"edgelab-chart-gallery.zip"
    with zipfile.ZipFile(archive,"x",compression=zipfile.ZIP_DEFLATED) as z:
        z.write(report_path,report_path.name)
        for row in entries:
            z.write(dest/row["file"],row["file"])
    print("Charts:",len(entries))
    print("Upload:",archive)
    return archive


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("manifest","audit","output-dir"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    run(a.manifest,a.audit,a.output_dir)


if __name__=="__main__":
    main()

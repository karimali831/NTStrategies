"""Training-only causal 5-minute feature/outcome pilot. No model selection."""
import argparse
from collections import Counter
from datetime import date, datetime, timedelta, time as clock
import hashlib
import json
from pathlib import Path
import shutil
import time
import uuid
from zoneinfo import ZoneInfo

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from numba import njit
from audit_store import NY, REVIEW_DATES, MINUTE, CUTOFF, window_ns

SECOND=1_000_000_000
BAR=5*MINUTE
LONDON=ZoneInfo("Europe/London")
# Fixed first action grid, not an optimized strategy. Prices in ES ticks.
ACTIONS=[(d,s,t,h,k) for d in (1,-1) for s,t in ((12,18),(16,24),(24,36))
         for h in (600,1800) for k in (1,2)]
STATUS={0:"NO_ENTRY",1:"STOP_MARKET",2:"TARGET_MARKET",3:"TIME_MARKET",
        4:"ACCOUNT_BREACH",5:"CENSORED_BOUNDARY",6:"CENSORED_GAP",7:"CENSORED_END"}
FEATURES=["return_1_ticks","return_3_ticks","return_12_ticks","range_ticks",
          "body_ticks","mean_range_12_ticks","realized_move_12_ticks",
          "distance_vwap_12_ticks","volume","tick_count","relative_volume_12",
          "relative_tick_count_12","minute_et","minute_london","session_minutes"]
FS=pa.schema([("contract",pa.string()),("session",pa.string()),("decision_ns",pa.int64())]+
             [(f,pa.float64()) for f in FEATURES])
LS=pa.schema([("contract",pa.string()),("session",pa.string()),("decision_ns",pa.int64()),
              ("direction",pa.int8()),("stop_ticks",pa.int16()),("target_ticks",pa.int16()),
              ("horizon_seconds",pa.int16()),("slippage_ticks_per_side",pa.int8()),
              ("status",pa.string()),("entry_ns",pa.int64()),("exit_ns",pa.int64()),
              ("entry_ticks",pa.int32()),("exit_ticks",pa.int32()),
              ("net_pnl_cents",pa.int64()),("mfe_net_cents",pa.int64()),
              ("mae_net_cents",pa.int64()),("max_drawdown_cents",pa.int64())])


@njit(cache=True)
def label(ts,px,decision,segment_end,d,stop,target,horizon,slip):
    # Mirrors execution.py fresh-account liquidation-equity semantics.
    # Missing/invalid outcomes have no PnL; sentinel values are not published.
    deadline=decision+horizon*SECOND
    if deadline>=segment_end:
        return (5,-1,-1,0,0,0,0,0,0)
    i=np.searchsorted(ts,decision,side="right")
    if i>=len(ts) or ts[i]>=segment_end:
        return (7,-1,-1,0,0,0,0,0,0)
    if ts[i]>decision+5*SECOND:
        return (0,-1,-1,0,0,0,0,0,0)
    entry=int(px[i])+d*slip
    peak=0
    trough=0
    dd=0
    for j in range(i,len(ts)):
        if ts[j]>=segment_end:
            break
        if j>i and ts[j]-ts[j-1]>60*SECOND:
            return (6,-1,-1,0,0,0,0,0,0)
        exit_px=int(px[j])-d*slip
        pnl=d*(exit_px-entry)*1250-500
        peak=max(peak,pnl)
        trough=min(trough,pnl)
        dd=max(dd,peak-pnl)
        move=d*(int(px[j])-entry)
        code=0
        if peak-pnl>=200000:
            code=4
        elif move<=-stop:
            code=1
        elif move>=target:
            code=2
        elif ts[j]>=deadline:
            code=3
        if code:
            return (code,i,j,entry,exit_px,pnl,peak,trough,dd)
    return (7,-1,-1,0,0,0,0,0,0)


def session_bounds(day):
    d=date.fromisoformat(day)
    if d.weekday()>=5:
        raise ValueError("invalid weekday session")
    start=datetime.combine(d-timedelta(days=1),clock(18),NY)
    end=datetime.combine(d,clock(17),NY)
    return int(start.timestamp())*SECOND,int(end.timestamp())*SECOND


def build_session(contract,day,ts,px,vol,start,end):
    """Full regular session only. Features never consume the decision tick.
    Each contiguous occupied-minute segment is independent. A future gap
    censors outcome labels rather than silently removing feature rows.
    """
    nmin=(end-start)//MINUTE
    minute_counts=np.bincount(((ts-start)//MINUTE).astype(np.int64),minlength=nmin)
    if len(minute_counts)!=nmin:
        raise ValueError("timestamp outside session")
    empty=minute_counts==0
    starts=np.arange(start,end+1,BAR,dtype=np.int64)
    idx=np.searchsorted(ts,starts,side="left")
    bars=[]
    features=[]
    outcomes=[]
    invalid=0
    for b in range(len(starts)-1):
        lo,hi=int(idx[b]),int(idx[b+1])
        if empty[b*5:b*5+5].any() or lo==hi:
            bars.clear()
            invalid+=1
            continue
        x=px[lo:hi].astype(np.int64)
        v=vol[lo:hi]
        total=int(v.sum())
        bars.append((int(x[0]),int(x.max()),int(x.min()),int(x[-1]),total,
                     hi-lo,int(np.dot(x,v))))
        if len(bars)>13:
            bars.pop(0)
        if len(bars)<13:
            continue
        decision=int(starts[b+1])
        a=np.asarray(bars,dtype=np.float64)
        o,h,l,c,vv,nn,pv=a.T
        recent=a[-12:]
        t=datetime.fromtimestamp(decision//SECOND,NY)
        london=t.astimezone(LONDON)
        values=[c[-1]-c[-2],c[-1]-c[-4],c[-1]-c[0],h[-1]-l[-1],
                c[-1]-o[-1],float(np.mean((h-l)[-12:])),
                float(np.sqrt(np.mean(np.diff(c)**2))),
                c[-1]-float(recent[:,6].sum()/recent[:,4].sum()),vv[-1],nn[-1],
                vv[-1]/vv[:-1].mean(),nn[-1]/nn[:-1].mean(),
                t.hour*60+t.minute,london.hour*60+london.minute,(decision-start)//MINUTE]
        base={"contract":contract,"session":day,"decision_ns":decision}
        features.append(dict(base,**dict(zip(FEATURES,map(float,values)))))
        # Segment end at first zero-print minute after decision, or known close.
        # This is retrospective label censoring ONLY, never a feature or entry filter.
        future=np.flatnonzero(empty[(decision-start)//MINUTE:])
        segment_end=decision+int(future[0])*MINUTE if len(future) else end
        for d,s,g,horizon,k in ACTIONS:
            code,i,j,ep,xp,pnl,mfe,mae,dd=label(ts,px,decision,segment_end,d,s,g,horizon,k)
            closed=1<=code<=4
            outcomes.append(dict(base,direction=d,stop_ticks=s,target_ticks=g,
                horizon_seconds=horizon,slippage_ticks_per_side=k,status=STATUS[code],
                entry_ns=int(ts[i]) if closed else None,exit_ns=int(ts[j]) if closed else None,
                entry_ticks=ep if closed else None,exit_ticks=xp if closed else None,
                net_pnl_cents=pnl if closed else None,mfe_net_cents=mfe if closed else None,
                mae_net_cents=mae if closed else None,max_drawdown_cents=dd if closed else None))
    return features,outcomes,invalid


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def run(manifest_path,audit_path,output_dir):
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    audit=json.loads(audit_path.read_text(encoding="utf-8"))
    mh=digest(manifest_path)
    if (manifest.get("schema")!="edgelab-tick-store-v1" or
        not manifest.get("training_only") or manifest.get("discovery_enabled") or
        manifest.get("quote_features_allowed") or audit.get("quote_features_allowed") or
        audit.get("schema")!="edgelab-store-audit-v1" or
        audit.get("status")!="READBACK_MATCHED_CALENDAR_REVIEW_REQUIRED" or
        audit.get("manifest_sha256")!=mh):
        raise ValueError("audited training store required")
    src=manifest["sources"]
    audits=audit["sources"]
    expected=json.loads((Path(__file__).parent/"plans"/"es-discovery-basket.json").read_text())
    if manifest["plan"]!=expected or [s["contract"] for s in src]!=[s["contract"] for s in expected["sources"]] or len(audits)!=len(src):
        raise ValueError("expected fixed eight-contract discovery basket")
    output_dir.mkdir(parents=True,exist_ok=True)
    token=uuid.uuid4().hex[:12]
    stage=output_dir/(".partial-"+token)
    final=output_dir/("outcomes-"+token)
    stage.mkdir()
    reports=[]
    try:
        with pq.ParquetWriter(stage/"features.parquet",FS,compression="zstd") as fw, pq.ParquetWriter(stage/"outcomes.parquet",LS,compression="zstd") as lw:
            for s,v in zip(src,audits):
                begin=time.perf_counter()
                contract=s["contract"]
                path=manifest_path.parent/(contract.replace(" ","_")+".parquet")
                start,end=window_ns(s["window_start_utc"]),window_ns(s["window_end_exclusive_utc"])
                if not start<end<=CUTOFF or v["contract"]!=contract or v["status"]!="READBACK_MATCHED_MANIFEST" or digest(path)!=v["parquet_sha256"] or v["parquet_sha256"]!=s["parquet_sha256"]:
                    raise ValueError("source integrity mismatch")
                counts=Counter()
                statuses=Counter()
                excluded=[]
                for day,expected_count in sorted(v["session_records"].items()):
                    lo,hi=session_bounds(day)
                    if day in REVIEW_DATES or lo<start or hi>end:
                        excluded.append({"session":day,"reason":"CALENDAR_REVIEW" if day in REVIEW_DATES else "PARTIAL_WINDOW","records":expected_count})
                        continue
                    table=pq.read_table(path,columns=["timestamp_ns","last_ticks","volume"],
                          filters=[("timestamp_ns",">=",lo),("timestamp_ns","<",hi)])
                    ts,px,vol=[table[name].to_numpy() for name in ("timestamp_ns","last_ticks","volume")]
                    if len(ts)!=expected_count or len(ts)==0:
                        raise ValueError(f"{contract} {day}: session count mismatch")
                    f,o,invalid=build_session(contract,day,ts,px,vol,lo,hi)
                    if f:
                        fw.write_table(pa.Table.from_pylist(f,schema=FS))
                        lw.write_table(pa.Table.from_pylist(o,schema=LS))
                    counts.update({"sessions":1,"session_ticks":len(ts),"features":len(f),"outcomes":len(o),"invalid_5m_bars":invalid})
                    statuses.update(row["status"] for row in o)
                r={"contract":contract,"counts":dict(counts),"outcome_status":dict(statuses),
                   "excluded_sessions":excluded,"outside_regular_hours_records":v["outside_regular_hours_records"],
                   "elapsed_seconds":round(time.perf_counter()-begin,3)}
                reports.append(r)
                print(contract,dict(counts),dict(statuses),flush=True)
        for name,key in (("features.parquet","features"),("outcomes.parquet","outcomes")):
            if pq.ParquetFile(stage/name).metadata.num_rows!=sum(r["counts"].get(key,0) for r in reports):
                raise ValueError("output row count mismatch")
        report={"schema":"edgelab-outcome-batch-v1","status":"TRAINING_LABELS_ONLY_NO_MODEL",
                "manifest_sha256":mh,"audit_sha256":digest(audit_path),"training_only":True,
                "quote_features_allowed":False,"discovery_enabled":False,
                "feature_columns":FEATURES,"action_grid":[list(a) for a in ACTIONS],
                "action_fields":["direction","stop_ticks","target_ticks","horizon_seconds","slippage_ticks_per_side"],
                "commission_round_trip_cents":500,"sources":reports,
                "outputs":{n:{"sha256":digest(stage/n),"bytes":(stage/n).stat().st_size} for n in ("features.parquet","outcomes.parquet")},
                "notes":["Five-minute observations with 13 contiguous complete bars of causal context; no cross-session warmup.",
                         "Calendar-review sessions and partial discovery sessions excluded, off-hours ticks not read.",
                         "Future zero-print intervals censor outcomes, never enter features; report censoring and sensitivity before policy evaluation.",
                         "Each action uses independent fresh-account proxy; overlapping labels are not portfolio trades.",
                         "No ML fitted; purge overlapping outcome windows before chronological validation. No actual bid/ask fill guarantee."]}
        (stage/"edgelab-outcomes.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
        stage.rename(final)
    except BaseException:
        shutil.rmtree(stage,ignore_errors=True)
        raise
    print("Report:",final/"edgelab-outcomes.json")
    return final


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--audit",type=Path,required=True)
    p.add_argument("--output-dir",type=Path,required=True)
    a=p.parse_args()
    run(a.manifest,a.audit,a.output_dir)


if __name__=="__main__":
    main()

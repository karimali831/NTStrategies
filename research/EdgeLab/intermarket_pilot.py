"""Read-only ES/NQ alignment pilot. No model, labels, or trading."""
import argparse
from collections import Counter
from datetime import datetime, timezone, timedelta, date
import hashlib
import json
from pathlib import Path
import re

import numpy as np
import pyarrow.parquet as pq

from ingest_ticks import price_ticks
from audit_store import window_ns
from outcome_batch import session_bounds, MINUTE, SECOND

ES="ES 06-24"
NQ="NQ 06-24"
DAYS=tuple((date(2024,5,20)+timedelta(days=i)).isoformat() for i in range(5))
START=session_bounds(DAYS[0])[0]
END=session_bounds(DAYS[-1])[1]
FIELDS=("open_ticks","high_ticks","low_ticks","close_ticks","volume")
STAMP=re.compile(rb"\d{8} \d{6}")
VOL=re.compile(rb"[0-9]{1,12}")


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def iso(ns):
    return datetime.fromtimestamp(int(ns)//SECOND,timezone.utc).isoformat()


def read_nq(path):
    """Native NT Minute Last export: UTC end timestamp; never forward-fill."""
    bars={}
    outside=0
    previous=None
    for line_no,raw in enumerate(path.read_bytes().splitlines(),1):
        if line_no==1:
            raw=raw.removeprefix(b"\xef\xbb\xbf")
        raw=raw.strip()
        if not raw:
            continue
        fields=raw.split(b";")
        try:
            if len(fields)!=6 or not STAMP.fullmatch(fields[0]):
                raise ValueError("expected native six-field minute bar")
            t=int(datetime.strptime(fields[0].decode("ascii"),"%Y%m%d %H%M%S")
                  .replace(tzinfo=timezone.utc).timestamp())*SECOND
            if t%MINUTE or (previous is not None and t<=previous):
                raise ValueError("off-minute, duplicate or reversed timestamp")
            previous=t
            if not START<t<=END:
                outside+=1
                continue
            o,h,l,c=(price_ticks(x) for x in fields[1:5])
            if not l<=min(o,c)<=max(o,c)<=h:
                raise ValueError("invalid OHLC")
            if not VOL.fullmatch(fields[5]) or int(fields[5])<=0:
                raise ValueError("invalid volume")
            bars[t]=(o,h,l,c,int(fields[5]))
        except (ValueError,UnicodeError) as exc:
            raise ValueError(f"{path.name}:{line_no}: {exc}") from exc
    if not bars:
        raise ValueError("no NQ minute bars in pilot window")
    return bars,outside


def aggregate_es(ts,px,vol):
    """[minute start, minute end) intervals, labeled with UTC end."""
    if not len(ts):
        return {}
    if np.any(np.diff(ts)<0) or np.any(px<=0) or np.any(vol<=0):
        raise ValueError("invalid ES ticks")
    ends=(ts//MINUTE+1)*MINUTE
    starts=np.r_[0,np.flatnonzero(np.diff(ends))+1]
    stops=np.r_[starts[1:],len(ts)]
    highs=np.maximum.reduceat(px,starts)
    lows=np.minimum.reduceat(px,starts)
    volume=np.add.reduceat(vol.astype(np.int64),starts)
    return {int(t):tuple(map(int,row)) for t,row in zip(ends[starts],
            zip(px[starts],highs,lows,px[stops-1],volume))}


def expected_ends(day):
    lo,hi=session_bounds(day)
    return set(range(lo+MINUTE,hi+1,MINUTE))


def compare(es,nq,expected):
    a=set(es)&expected
    b=set(nq)&expected
    both=a&b
    # Contiguous paired minute returns only, within the same session.
    # No forecast is fitted; correlation is contemporaneous, not predictive.
    pairs=sorted(t for t in both if t-MINUTE in both)
    re=np.array([np.log(es[t][3]/es[t-MINUTE][3]) for t in pairs])
    rn=np.array([np.log(nq[t][3]/nq[t-MINUTE][3]) for t in pairs])
    corr=float(np.corrcoef(re,rn)[0,1]) if len(re)>1 and re.std()>0 and rn.std()>0 else None
    return {"expected_minutes":len(expected),"es_minutes":len(a),"nq_minutes":len(b),
            "paired_minutes":len(both),"paired_fraction":len(both)/len(expected),
            "es_only_minutes":len(a-b),"nq_only_minutes":len(b-a),
            "missing_both_minutes":len(expected-(a|b)),
            "missing_es_ends_utc":[iso(t) for t in sorted(expected-a)],
            "missing_nq_ends_utc":[iso(t) for t in sorted(expected-b)],
            "contiguous_paired_returns":len(pairs),"contemporaneous_log_return_correlation":corr,
            "first_pair_end_utc":iso(min(both)) if both else None,
            "last_pair_end_utc":iso(max(both)) if both else None}


def run(manifest_path,audit_path,nq_path,output):
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    audit=json.loads(audit_path.read_text(encoding="utf-8"))
    mh=digest(manifest_path)
    if (manifest.get("schema")!="edgelab-tick-store-v1" or
        not manifest.get("training_only") or manifest.get("quote_features_allowed") or
        manifest.get("discovery_enabled") or audit.get("schema")!="edgelab-store-audit-v1" or
        audit.get("status")!="READBACK_MATCHED_CALENDAR_REVIEW_REQUIRED" or
        audit.get("manifest_sha256")!=mh or audit.get("quote_features_allowed")):
        raise ValueError("matched audited ES training store required")
    if nq_path.name!="NQ 06-24.Last.txt":
        raise ValueError("expected native NQ 06-24.Last.txt minute export")
    source=next(s for s in manifest["sources"] if s["contract"]==ES)
    verified=next(s for s in audit["sources"] if s["contract"]==ES)
    if not (window_ns(source["window_start_utc"])<=START<END<=window_ns(source["window_end_exclusive_utc"])):
        raise ValueError("pilot outside ES contract window")
    path=manifest_path.parent/"ES_06-24.parquet"
    if (verified["status"]!="READBACK_MATCHED_MANIFEST" or
        digest(path)!=source["parquet_sha256"] or
        verified["parquet_sha256"]!=source["parquet_sha256"]):
        raise ValueError("ES parquet hash mismatch")
    nq,excluded=read_nq(nq_path)
    expected=set().union(*(expected_ends(day) for day in DAYS))
    extra=sorted(set(nq)-expected)
    daily=[]
    for day in DAYS:
        lo,hi=session_bounds(day)
        table=pq.read_table(path,columns=["timestamp_ns","last_ticks","volume"],
                            filters=[("timestamp_ns",">=",lo),("timestamp_ns","<",hi)])
        ts,px,vol=[table[k].to_numpy() for k in ("timestamp_ns","last_ticks","volume")]
        if len(ts)!=verified["session_records"][day]:
            raise ValueError("ES session count mismatch: "+day)
        es=aggregate_es(ts,px,vol)
        grid=expected_ends(day)
        # 09:30–16:00 ET, minute ends 09:31 through 16:00.
        cash=set(range(lo+931*MINUTE,lo+1321*MINUTE,MINUTE))
        daily.append({"session":day,"es_ticks":len(ts),"full_session":compare(es,nq,grid),
                      "cash_session":compare(es,nq,cash)})
    total=sum(d["full_session"]["paired_minutes"] for d in daily)
    cash_total=sum(d["cash_session"]["paired_minutes"] for d in daily)
    report={"schema":"edgelab-intermarket-pilot-v1","status":"ALIGNMENT_DIAGNOSTICS_ONLY",
            "es_contract":ES,"nq_contract_declared":NQ,"nq_source_format":"NT native Minute Last UTC end timestamps",
            "manifest_sha256":mh,"audit_sha256":digest(audit_path),
            "es_parquet_sha256":source["parquet_sha256"],"nq_source_sha256":digest(nq_path),
            "nq_source_bytes":nq_path.stat().st_size,"pilot_start_utc":iso(START),
            "pilot_end_exclusive_utc":iso(END),"nq_bars_in_window":len(nq),
            "nq_rows_outside_pilot_window":excluded,"nq_off_session_ends_utc":[iso(t) for t in extra],
            "paired_full_minutes":total,"expected_full_minutes":len(expected),
            "paired_cash_minutes":cash_total,"expected_cash_minutes":1950,
            "daily":daily,"reserved_contract_not_evaluated":"ES 09-25",
            "discovery_enabled":False,"live_trading_enabled":False,
            "notes":["Filename and native format do not certify NQ provider or contract identity; verify source provenance separately.",
                     "ES bars reconstructed from Last ticks; NQ export assumed to use documented end-of-bar UTC convention. Compare sample NT bars before expanding.",
                     "Missing minutes not filled; no cross-session returns, no future returns, no lag scan, no prediction or profitability conclusions.",
                     "Ordinary five-session pilot only; not a full exchange-calendar certification.",
                     "Original ES/NQ files are unchanged. ES 09-25 and later reserved periods not accessed."]}
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2,allow_nan=False)
    print("Paired full minutes:",total,"/",len(expected))
    print("Paired cash minutes:",cash_total,"/ 1950")
    print("Pilot report:",output)
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("manifest","audit","nq-minute","output"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    run(a.manifest,a.audit,a.nq_minute,a.output)


if __name__=="__main__":
    main()

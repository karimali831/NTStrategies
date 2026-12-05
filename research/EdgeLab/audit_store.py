"""Independent readback and calendar diagnostics. Read only; no model or trade."""
import argparse
from collections import Counter
from datetime import datetime, timezone, timedelta
import hashlib
import json
from pathlib import Path
import time
from zoneinfo import ZoneInfo

import numpy as np
import pyarrow.parquet as pq

NY=ZoneInfo("America/New_York")
MINUTE=60_000_000_000
GAP=20*MINUTE
CUTOFF=1756699200000000000  # 2025-09-01 04:00 UTC
# These dates require exchange-calendar verification; not automatically waived.
REVIEW_DATES=set("""2023-11-23 2023-11-24 2023-12-25 2024-01-01
2024-01-15 2024-02-19 2024-03-29 2024-05-27 2024-06-19 2024-07-03
2024-07-04 2024-09-02 2024-11-28 2024-11-29 2024-12-24 2024-12-25
2025-01-01 2025-01-09 2025-01-20 2025-02-17 2025-04-18 2025-05-26
2025-06-19 2025-07-03 2025-07-04""".split())


def minute_et(m):
    return datetime.fromtimestamp(int(m)*60,timezone.utc).astimezone(NY)


def iso_minute(m):
    return minute_et(m).isoformat()


def regular_open(t):
    weekday=t.weekday()
    return ((weekday<5 and t.hour<17) or
            (weekday in (0,1,2,3,6) and t.hour>=18))


def trade_date(t):
    return (t.date()+timedelta(days=int(t.hour>=18))).isoformat()


def ranges(values):
    out=[]
    for m in sorted(values):
        if out and m==out[-1][1]+1:
            out[-1][1]=m
        else:
            out.append([m,m])
    return out


def describe_ranges(values, counts=None):
    result=[]
    for a,b in ranges(values):
        row={"start_et":iso_minute(a),"end_exclusive_et":iso_minute(b+1),
             "minutes":b-a+1}
        if counts is not None:
            row["records"]=sum(counts[m] for m in range(a,b+1))
        result.append(row)
    return result


def window_ns(text):
    return int(datetime.strptime(text,"%Y%m%d %H%M%S").replace(tzinfo=timezone.utc).timestamp())*1_000_000_000


def audit_source(root,s):
    name=s["parquet"]
    if Path(name).name!=name or name!=s["contract"].replace(" ","_")+".parquet":
        raise ValueError("unexpected parquet path")
    path=root/name
    start,end=window_ns(s["window_start_utc"]),window_ns(s["window_end_exclusive_utc"])
    if not start<end<=CUTOFF:
        raise ValueError("invalid discovery window")
    with path.open("rb") as f:
        digest=hashlib.file_digest(f,"sha256").hexdigest()
    if digest!=s["parquet_sha256"] or path.stat().st_size!=s["parquet_bytes"]:
        raise ValueError(f"{name}: file hash or size mismatch")
    pf=pq.ParquetFile(path)
    counts=Counter()
    metrics=Counter()
    previous_ns=previous_line=first_ns=first_line=None
    gaps=[]
    begin=time.perf_counter()
    cols=["timestamp_ns","source_line","last_ticks","volume",
          "unverified_bid_ticks","unverified_ask_ticks"]
    for batch in pf.iter_batches(batch_size=250_000,columns=cols):
        for i in range(4):
            if batch.column(i).null_count:
                raise ValueError(f"{name}: null required field")
        ns,line,px,vol=[batch.column(i).to_numpy(zero_copy_only=False) for i in range(4)]
        if not len(ns):
            continue
        if (np.any(ns<start) or np.any(ns>=end) or np.any(ns%100) or
            np.any(px<=0) or np.any(vol<=0) or np.any(line<=0) or
            np.any(ns[1:]<ns[:-1]) or np.any(line[1:]<=line[:-1]) or
            (previous_ns is not None and (ns[0]<previous_ns or line[0]<=previous_line))):
            raise ValueError(f"{name}: invalid tick/order/window")
        if first_ns is None:
            first_ns,first_line=int(ns[0]),int(line[0])
        if previous_ns is not None:
            delta=int(ns[0])-previous_ns
            metrics["max_gap_ns"]=max(metrics["max_gap_ns"],delta)
            metrics["equal_timestamp"]+=int(delta==0)
            if delta>GAP:
                gaps.append((previous_ns,int(ns[0])))
        delta=np.diff(ns)
        if len(delta):
            metrics["max_gap_ns"]=max(metrics["max_gap_ns"],int(delta.max()))
            metrics["equal_timestamp"]+=int(np.count_nonzero(delta==0))
            for i in np.flatnonzero(delta>GAP):
                gaps.append((int(ns[i]),int(ns[i+1])))
        previous_ns,previous_line=int(ns[-1]),int(line[-1])
        metrics["records"]+=len(ns)
        metrics["volume"]+=int(vol.sum(dtype=np.int64))
        bid,ask=[batch.column(i).to_numpy(zero_copy_only=False) for i in (4,5)]
        present=~np.isnan(bid) & ~np.isnan(ask)
        if np.any(np.isnan(bid)!=np.isnan(ask)):
            raise ValueError(f"{name}: inconsistent quote nulls")
        metrics["five_field"]+=int(np.count_nonzero(present))
        metrics["three_field"]+=int(np.count_nonzero(~present))
        metrics["fallback_quote"]+=int(np.count_nonzero(present & (bid==px) & (ask==px+1)))
        metrics["missing_quote"]+=int(np.count_nonzero(present & ((bid==0)|(ask==0))))
        metrics["crossed_quote"]+=int(np.count_nonzero(present & (bid>ask)&(ask>0)))
        minutes,n=np.unique(ns//MINUTE,return_counts=True)
        counts.update(dict(zip(map(int,minutes),map(int,n))))
    metrics["gaps_over_20m"]=len(gaps)
    for k in ("records","volume","max_gap_ns","equal_timestamp","gaps_over_20m",
              "three_field","five_field","fallback_quote","missing_quote","crossed_quote"):
        if metrics[k]!=s["stats"].get(k,0):
            raise ValueError(f"{name}: {k} mismatch {metrics[k]} != {s['stats'].get(k,0)}")
    if (pf.metadata.num_rows!=metrics["records"] or first_ns!=s["first_ns"] or
        previous_ns!=s["last_ns"] or first_line!=s["first_source_line"] or
        previous_line!=s["last_source_line"]):
        raise ValueError(f"{name}: count or endpoint mismatch")
    if not s["gap_examples_truncated"]:
        expected=[(g["previous_ns"],g["next_ns"]) for g in s["gap_examples"]]
        if gaps!=expected:
            raise ValueError(f"{name}: gap endpoint mismatch")
    outside=[m for m in counts if not regular_open(minute_et(m))]
    missing=[]
    review=[]
    days=Counter()
    for m in range(start//MINUTE,end//MINUTE):
        t=minute_et(m)
        if not regular_open(t):
            continue
        day=trade_date(t)
        if m in counts:
            days[day]+=counts[m]
        elif day in REVIEW_DATES:
            review.append(m)
        else:
            missing.append(m)
    return {"contract":s["contract"],"parquet_sha256":digest,"readback_metrics":dict(metrics),
            "status":"READBACK_MATCHED_MANIFEST",
            "outside_regular_hours":describe_ranges(outside,counts),
            "outside_regular_hours_records":sum(counts[m] for m in outside),
            "missing_regular_minutes":len(missing),
            "missing_regular_ranges":describe_ranges(missing),
            "calendar_review_missing_minutes":len(review),
            "calendar_review_ranges":describe_ranges(review),
            "session_records":dict(sorted(days.items())),
            "elapsed_seconds":round(time.perf_counter()-begin,3)}


def audit(manifest_path,output):
    data=json.loads(manifest_path.read_text(encoding="utf-8"))
    if data.get("schema")!="edgelab-tick-store-v1" or not data.get("training_only"):
        raise ValueError("expected training-only tick store")
    if not data.get("sources") or data.get("quote_features_allowed") or data.get("discovery_enabled"):
        raise ValueError("invalid research store state")
    results=[]
    prev_end=None
    for s in data["sources"]:
        start,end=window_ns(s["window_start_utc"]),window_ns(s["window_end_exclusive_utc"])
        if prev_end is not None and start<prev_end:
            raise ValueError("overlapping source windows")
        prev_end=end
        r=audit_source(manifest_path.parent,s)
        results.append(r)
        print(s["contract"],"readback matched",r["readback_metrics"]["records"],
              "outside hours:",r["outside_regular_hours_records"],flush=True)
    report={"schema":"edgelab-store-audit-v1","status":"READBACK_MATCHED_CALENDAR_REVIEW_REQUIRED",
            "manifest":str(manifest_path),"manifest_sha256":hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
            "quote_features_allowed":False,"discovery_enabled":False,
            "notes":["Regular hours are a diagnostic baseline, not a certified historical exchange calendar.",
                     "Zero-record minutes are not necessarily data loss; inspect holiday and halt schedules.",
                     "No records were removed. No automatic repair or coverage certification.",
                     "Original raw text hashes are not independently checked by Parquet readback.",
                     "Adjacent identical record count is preserved in the ingestion manifest but not independently recomputed here."],
            "sources":results}
    output.parent.mkdir(parents=True,exist_ok=True)
    if output.exists():
        raise FileExistsError(output)
    with output.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2)
    print("Audit:",output)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    audit(a.manifest,a.output)


if __name__=="__main__":
    main()

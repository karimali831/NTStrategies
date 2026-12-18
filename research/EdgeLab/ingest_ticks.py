"""Bounded, training-only native ES tick -> Parquet. No orders or ML."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import shutil
import time
import uuid

import pyarrow as pa
import pyarrow.parquet as pq

CUTOFF = "20250901 040000"
STAMP = re.compile(rb"(\d{8} \d{6})(?: (\d{7}))?")
PRICE = re.compile(rb"(\d{1,7})(?:\.(0+|25(?:0*)|50*|75(?:0*)))?")
SIZE = re.compile(rb"[0-9]{1,10}")
GAP_NS = 1_200_000_000_000
SCHEMA = pa.schema([
    ("timestamp_ns", pa.int64()), ("source_line", pa.int64()),
    ("last_ticks", pa.int32()), ("volume", pa.int64()),
    ("unverified_bid_ticks", pa.int32()), ("unverified_ask_ticks", pa.int32()),
], metadata={b"timestamp_ns": b"UTC Unix nanoseconds; source resolution 100ns",
             b"price_units": b"integer ES quarter points",
             b"quotes": b"UNVERIFIED; prohibited for discovery and fills"})


@lru_cache(maxsize=4096)
def second_ns(stamp):
    t = datetime.strptime(stamp.decode("ascii"), "%Y%m%d %H%M%S").replace(tzinfo=timezone.utc)
    return int(t.timestamp()) * 1_000_000_000


def price_ticks(raw, allow_zero=False):
    m = PRICE.fullmatch(raw)
    if not m:
        raise ValueError("invalid or off-tick price")
    whole, frac = m.groups()
    ticks = int(whole)*4 + {b"":0,b"25":1,b"5":2,b"75":3}[(frac or b"").rstrip(b"0")]
    if not allow_zero and ticks <= 0:
        raise ValueError("nonpositive Last price")
    return ticks


def boundary(s):
    if not isinstance(s,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z",s):
        raise ValueError("window must be whole-second UTC ISO timestamp ending in Z")
    return datetime.strptime(s,"%Y-%m-%dT%H:%M:%SZ").strftime("%Y%m%d %H%M%S")


def plan_sources(plan, input_dir):
    if plan.get("schema") != "edgelab-ingestion-plan-v1" or not isinstance(plan.get("sources"),list) or not plan["sources"]:
        raise ValueError("invalid or empty ingestion plan")
    entries=[]
    contracts=set()
    previous_end=None
    for e in plan["sources"]:
        contract=e["contract"]
        if not re.fullmatch(r"ES (03|06|09|12)-\d{2}",contract) or contract in contracts:
            raise ValueError("require one unique dated ES contract per source")
        start,end=boundary(e["start_utc"]),boundary(e["end_utc"])
        if not start < end <= CUTOFF or (previous_end and start < previous_end):
            raise ValueError("windows must be chronological, nonoverlapping and discovery-only")
        if e["file"] != contract+".Last.txt":
            raise ValueError("expected exact native filename matching dated contract")
        path=input_dir/e["file"]
        if not path.is_file():
            raise FileNotFoundError(path)
        contracts.add(contract)
        previous_end=end
        entries.append((contract,path,start.encode(),end.encode()))
    return entries


def ingest_source(entry, dest, chunk_rows):
    contract,path,start,end=entry
    out=dest/(contract.replace(" ","_")+".parquet")
    digest=hashlib.sha256()
    stats=Counter()
    gaps=[]
    first=last=prev_stamp=None
    first_line=last_line=None
    prev_record=None
    columns=[[] for _ in SCHEMA]
    start_time=time.perf_counter()
    def flush(writer):
        if columns[0]:
            writer.write_table(pa.Table.from_arrays([pa.array(c,type=f.type) for c,f in zip(columns,SCHEMA)],schema=SCHEMA))
            for c in columns:
                c.clear()
    with path.open("rb") as source, pq.ParquetWriter(out,SCHEMA,compression="zstd") as writer:
        for line_no,raw in enumerate(source,1):
            if line_no==1:
                row=raw.removeprefix(b"\xef\xbb\xbf").strip()
            else:
                row=raw.strip()
            if not row:
                stats["blank_lines"]+=1
                continue
            stamp,sep,rest=row.partition(b";")
            m=STAMP.fullmatch(stamp)
            if not sep or not m:
                raise ValueError(f"{path.name}:{line_no}: malformed timestamp")
            second,fraction=m.groups()
            try:
                ns=second_ns(second)+int(fraction or b"0")*100
            except ValueError as exc:
                raise ValueError(f"{path.name}:{line_no}: {exc}") from exc
            if prev_stamp is not None and ns<prev_stamp:
                raise ValueError(f"{path.name}:{line_no}: reversed timestamp")
            prev_stamp=ns
            if second>=end:
                stats["stopped_at_window_end"]=1
                break
            if second<start:
                stats["before_window"]+=1
                continue
            try:
                f=rest.split(b";")
                if len(f) not in (2,4):
                    raise ValueError("expected 3 or 5 fields")
                px=price_ticks(f[0])
                if not SIZE.fullmatch(f[-1]) or int(f[-1])<=0:
                    raise ValueError("invalid volume")
                size=int(f[-1])
                bid=ask=None
                if len(f)==4:
                    bid,ask=price_ticks(f[1],True),price_ticks(f[2],True)
                    stats["five_field"]+=1
                    stats["fallback_quote"]+=int(bid==px and ask==px+1)
                    stats["missing_quote"]+=int(bid==0 or ask==0)
                    stats["crossed_quote"]+=int(bid>ask and ask>0)
                else:
                    stats["three_field"]+=1
            except ValueError as exc:
                raise ValueError(f"{path.name}:{line_no}: {exc}") from exc
            if last is not None:
                gap=ns-last
                stats["max_gap_ns"]=max(stats["max_gap_ns"],gap)
                if gap>GAP_NS:
                    stats["gaps_over_20m"]+=1
                    if len(gaps)<1000:
                        gaps.append({"previous_ns":last,"next_ns":ns,"gap_ns":gap})
                stats["equal_timestamp"]+=int(ns==last)
                stats["adjacent_identical"]+=int((ns,px,size,bid,ask)==prev_record)
            if first is None:
                first,first_line=ns,line_no
            last,last_line=ns,line_no
            prev_record=(ns,px,size,bid,ask)
            stats["records"]+=1
            stats["volume"]+=size
            digest.update(raw)
            for col,value in zip(columns,(ns,line_no,px,size,bid,ask)):
                col.append(value)
            if len(columns[0])>=chunk_rows:
                flush(writer)
        flush(writer)
    if not stats["records"]:
        raise ValueError(f"{path.name}: no ticks in planned window")
    elapsed=time.perf_counter()-start_time
    meta=pq.ParquetFile(out).metadata
    if meta.num_rows!=stats["records"]:
        raise RuntimeError("Parquet row count mismatch")
    return {"contract":contract,"source":str(path),"source_bytes":path.stat().st_size,
            "parquet":out.name,"parquet_bytes":out.stat().st_size,
            "parquet_sha256":hashlib.file_digest(out.open("rb"),"sha256").hexdigest(),
            "accepted_raw_records_sha256":digest.hexdigest(),
            "hash_scope":"accepted nonblank raw lines only",
            "window_start_utc":start.decode(),"window_end_exclusive_utc":end.decode(),
            "first_ns":first,"last_ns":last,"first_source_line":first_line,"last_source_line":last_line,
            "stats":dict(stats),"gap_examples":gaps,"gap_examples_truncated":stats["gaps_over_20m"]>len(gaps),
            "quote_features_allowed":False,"elapsed_seconds":round(elapsed,3),
            "records_per_second":round(stats["records"]/max(elapsed,1e-9),1)}


def ingest(plan_path,input_dir,output_dir,chunk_rows=250_000):
    if not 1<=chunk_rows<=1_000_000:
        raise ValueError("chunk rows must be 1..1000000")
    plan=json.loads(plan_path.read_text(encoding="utf-8-sig"))
    entries=plan_sources(plan,input_dir)
    output_dir.mkdir(parents=True,exist_ok=True)
    token=uuid.uuid4().hex[:12]
    final=output_dir/("ticks-"+token)
    staging=output_dir/(".partial-"+token)
    staging.mkdir()
    try:
        reports=[]
        for e in entries:
            r=ingest_source(e,staging,chunk_rows)
            reports.append(r)
            print(e[0],r["stats"]["records"],"records",r["records_per_second"],"records/s",flush=True)
        report={"schema":"edgelab-tick-store-v1","status":"INGESTED_NOT_COVERAGE_CERTIFIED",
                "plan":plan,"training_only":True,"quote_features_allowed":False,
                "discovery_enabled":False,"sources":reports}
        (staging/"edgelab-ingestion.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
        staging.rename(final)
    except BaseException:
        shutil.rmtree(staging,ignore_errors=True)
        raise
    print("Manifest:",final/"edgelab-ingestion.json")
    return final


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--plan",required=True,type=Path)
    p.add_argument("--input-dir",required=True,type=Path)
    p.add_argument("--output-dir",required=True,type=Path)
    p.add_argument("--chunk-rows",default=250_000,type=int)
    a=p.parse_args()
    ingest(a.plan,a.input_dir,a.output_dir,a.chunk_rows)


if __name__=="__main__":
    main()

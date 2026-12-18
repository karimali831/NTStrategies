"""Fixed diagnostic trades on audited ES 06-24 data, not candidate performance."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import pyarrow.parquet as pq

from execution import Request,simulate_trade,SECOND
from audit_store import REVIEW_DATES

NY=ZoneInfo("America/New_York")
CONTRACT="ES 06-24"
DATE="2024-05-21"
# Fixed plumbing checks, never used to pick an entry model or its settings.
CASES=[("09:35",1),("10:30",-1),("13:00",1),("14:30",-1)]


def ns(clock):
    return int(datetime.fromisoformat(DATE+"T"+clock).replace(tzinfo=NY).timestamp())*SECOND


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--audit",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    manifest=json.loads(a.manifest.read_text(encoding="utf-8"))
    audit=json.loads(a.audit.read_text(encoding="utf-8"))
    if (audit.get("schema")!="edgelab-store-audit-v1" or
        audit.get("status")!="READBACK_MATCHED_CALENDAR_REVIEW_REQUIRED" or
        audit.get("manifest_sha256")!=hashlib.sha256(a.manifest.read_bytes()).hexdigest() or
        not manifest.get("training_only") or manifest.get("discovery_enabled") or
        manifest.get("quote_features_allowed")):
        raise ValueError("audit and training manifest must match")
    s=next(s for s in manifest["sources"] if s["contract"]==CONTRACT)
    v=next(s for s in audit["sources"] if s["contract"]==CONTRACT)
    if v["status"]!="READBACK_MATCHED_MANIFEST" or v["parquet_sha256"]!=s["parquet_sha256"]:
        raise ValueError("source audit mismatch")
    if DATE in REVIEW_DATES:
        raise ValueError("calendar review session")
    path=a.manifest.parent/"ES_06-24.parquet"
    with path.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=s["parquet_sha256"]:
            raise ValueError("parquet changed after audit")
    results=[]
    for clock,d in CASES:
        start=ns(clock)
        end=start+12*60*SECOND
        for key in ("missing_regular_ranges","calendar_review_ranges","outside_regular_hours"):
            for r in v[key]:
                lo=int(datetime.fromisoformat(r["start_et"]).timestamp())*SECOND
                hi=int(datetime.fromisoformat(r["end_exclusive_et"]).timestamp())*SECOND
                if lo<end and hi>start:
                    raise ValueError("diagnostic segment intersects flagged data")
        table=pq.read_table(path,columns=["timestamp_ns","last_ticks"],
                            filters=[("timestamp_ns",">=",start),("timestamp_ns","<",end)])
        ts=table["timestamp_ns"].to_numpy()
        px=table["last_ticks"].to_numpy()
        for slip in (1,2):
            q=Request(start,d,16,24,600,adverse_ticks_per_side=slip)
            result,_=simulate_trade(zip(ts,px),q,start,end)
            results.append({"decision_et":DATE+" "+clock,"slippage_ticks_per_side":slip,
                            "segment_records":len(ts),"result":result})
    report={"schema":"edgelab-execution-probe-v1","status":"REFERENCE_DIAGNOSTICS_ONLY",
            "contract":CONTRACT,"manifest_sha256":audit["manifest_sha256"],
            "quote_features_allowed":False,"discovery_enabled":False,
            "notes":["Each case starts a fresh account; do not aggregate as a portfolio.",
                     "Last-tick market-fill proxy, not actual historical executable quotes.",
                     "No profitable-strategy inference; fixed diagnostics only."],
            "cases":results}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2)
    print("Execution diagnostic:",a.output)


if __name__=="__main__":
    main()

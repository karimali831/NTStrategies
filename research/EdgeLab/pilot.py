"""Run the existing training-only tick pilot in a unique local directory."""
import argparse
import datetime as dt
import json
from pathlib import Path
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from ai_market_tick_pilot_v11 import ingest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--contract", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--limit-rows", type=int)
    args = parser.parse_args()
    run_dir = args.output_dir / (dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:12])
    run_dir.mkdir(parents=True, exist_ok=False)
    start = time.perf_counter()
    report = ingest(args.input, args.contract, run_dir, ticks_per_bar=2000, limit_rows=args.limit_rows)
    elapsed = time.perf_counter() - start
    report.update({
        "edgeLabStatus": "PARSER_PILOT_ONLY_NOT_DATASET_CERTIFIED",
        "elapsedSeconds": round(elapsed, 6),
        "rowsPerSecond": round(report["ticksRead"] / max(elapsed, 1e-9), 2),
        "completeSampleNotCertified": True,
        "chartParityVerified": False,
        "sourceCoverageVerified": False,
        "discoveryEnabled": False,
    })
    dest = run_dir / "edgelab-pilot.json"
    temp = dest.with_suffix(".partial")
    temp.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    temp.replace(dest)
    print("EdgeLab parser pilot:", dest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

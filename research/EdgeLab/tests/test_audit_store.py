import json
from pathlib import Path
import sys
import tempfile
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ingest_ticks import ingest
from audit_store import audit,regular_open,trade_date


class StoreAuditTests(unittest.TestCase):
    def test_sunday_and_close(self):
        ny=ZoneInfo("America/New_York")
        self.assertFalse(regular_open(datetime(2025,8,24,12,37,tzinfo=ny)))
        self.assertTrue(regular_open(datetime(2025,8,24,18,0,tzinfo=ny)))
        self.assertFalse(regular_open(datetime(2025,8,25,17,0,tzinfo=ny)))
        self.assertEqual(trade_date(datetime(2025,8,24,18,0,tzinfo=ny)),"2025-08-25")

    def test_readback_and_closed_minute(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"ES 09-25.Last.txt").write_bytes(
                b"20250824 163727 0000001;6400;6400;6400.25;2\n"
                b"20250824 220000 0000000;6400.25;3\n"
                b"20250824 220000 0000001;6400.5;4\n")
            plan={"schema":"edgelab-ingestion-plan-v1","sources":[{"contract":"ES 09-25",
                  "file":"ES 09-25.Last.txt","start_utc":"2025-08-24T16:00:00Z",
                  "end_utc":"2025-08-24T22:02:00Z"}]}
            p=root/"p.json";p.write_text(json.dumps(plan))
            out=ingest(p,root,root/"store",1)
            report=root/"audit.json"
            audit(out/"edgelab-ingestion.json",report)
            r=json.loads(report.read_text())["sources"][0]
            self.assertEqual(r["outside_regular_hours_records"],1)
            self.assertEqual(r["missing_regular_minutes"],1)
            self.assertEqual(r["readback_metrics"]["volume"],9)
            self.assertEqual(r["readback_metrics"]["fallback_quote"],1)
            with (out/"ES_09-25.parquet").open("ab") as f:
                f.write(b"damage")
            with self.assertRaisesRegex(ValueError,"hash or size"):
                audit(out/"edgelab-ingestion.json",root/"bad.json")

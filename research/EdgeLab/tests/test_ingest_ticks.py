import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pyarrow.parquet as pq
from ingest_ticks import ingest, price_ticks, plan_sources


class TickStoreTests(unittest.TestCase):
    def test_price(self):
        for s,n in [(b"5334.5",21338),(b"5334.75",21339),(b"5334.2500",21337),(b"5334.00",21336)]:
            self.assertEqual(price_ticks(s),n)
        for s in [b"1.1",b"nan",b"-1",b"0"]:
            with self.assertRaises(ValueError):
                price_ticks(s)

    def test_native_rows_and_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            src=root/"ES 06-24.Last.txt"
            src.write_bytes(b"20240520 040001 5875321;5334.5;5334.5;5334.75;2\n"
                            b"20240520 040001 5875321;5334.5;5334.5;5334.75;2\n"
                            b"20240520 040001 5875322;5334.75;3\n"
                            b"20240520 040002 0000000;POISON\n")
            plan={"schema":"edgelab-ingestion-plan-v1","sources":[{"contract":"ES 06-24","file":src.name,
                  "start_utc":"2024-05-20T04:00:00Z","end_utc":"2024-05-20T04:00:02Z"}]}
            p=root/"plan.json"
            p.write_text(json.dumps(plan))
            dest=ingest(p,root,root/"out",2)
            r=json.loads((dest/"edgelab-ingestion.json").read_text())["sources"][0]
            table=pq.read_table(dest/r["parquet"]).to_pydict()
            self.assertEqual(table["volume"],[2,2,3])
            self.assertEqual(table["last_ticks"],[21338,21338,21339])
            self.assertEqual(table["timestamp_ns"][2]-table["timestamp_ns"][1],100)
            self.assertEqual(table["source_line"],[1,2,3])
            self.assertEqual(r["stats"]["adjacent_identical"],1)
            self.assertEqual(r["stats"]["fallback_quote"],2)
            self.assertFalse(r["quote_features_allowed"])
            self.assertEqual(r["stats"]["stopped_at_window_end"],1)
            plan["sources"][0]["end_utc"]="2025-09-01T04:00:01Z"
            with self.assertRaises(ValueError):
                plan_sources(plan,root)
            src.write_bytes(b"20240520 040001;5334.5;2\n20240520 040000;5334.5;2\n")
            with self.assertRaisesRegex(ValueError,"reversed"):
                ingest(p,root,root/"failed",2)
            self.assertEqual(list((root/"failed").iterdir()),[])


if __name__=="__main__":
    unittest.main()

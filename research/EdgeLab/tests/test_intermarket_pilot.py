import sys
from pathlib import Path
import tempfile
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from intermarket_pilot import aggregate_es,read_nq,compare,expected_ends,MINUTE,START,SECOND


class IntermarketTests(unittest.TestCase):
    def test_tick_boundary(self):
        ts=np.array([0,MINUTE-100,MINUTE,MINUTE+100],dtype=np.int64)
        px=np.array([100,104,99,101],dtype=np.int32)
        vol=np.array([1,2,3,4],dtype=np.int64)
        self.assertEqual(aggregate_es(ts,px,vol),{MINUTE:(100,104,100,104,3),
                         2*MINUTE:(99,101,99,101,7)})

    def test_native_end_timestamp_and_duplicate_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"NQ 06-24.Last.txt"
            line="20240519 220100;18000;18001;17999.75;18000.25;7\n"
            p.write_text(line)
            bars,out=read_nq(p)
            self.assertEqual(bars,{START+MINUTE:(72000,72004,71999,72001,7)})
            self.assertEqual(out,0)
            p.write_text(line+line)
            with self.assertRaisesRegex(ValueError,"duplicate"):
                read_nq(p)

    def test_missing_not_filled(self):
        a={i*MINUTE:(100,101,99,100+i,1) for i in (1,2,3,4)}
        b={i*MINUTE:(200,201,199,200+i,1) for i in (1,3,4)}
        r=compare(a,b,set(a))
        self.assertEqual(r["paired_minutes"],3)
        self.assertEqual(r["es_only_minutes"],1)
        self.assertEqual(r["contiguous_paired_returns"],1)
        self.assertIsNone(r["contemporaneous_log_return_correlation"])
        self.assertEqual(len(expected_ends("2024-05-20")),1380)

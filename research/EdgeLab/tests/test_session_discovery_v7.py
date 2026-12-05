import sys
from pathlib import Path
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from session_discovery_v7 import path_label,prior_direction,anchor_ns,RULES,SECOND,MINUTE
from outcome_batch import label


class SessionTests(unittest.TestCase):
    def test_early_exit_before_gap(self):
        ts=np.array([0,1,2,100],dtype=np.int64)*SECOND
        px=np.array([100,100,134,100],dtype=np.int32)
        self.assertEqual(path_label(ts,px,0,60*SECOND,1,16,32,3600,1)[0],2)
        self.assertEqual(label(ts,px,0,60*SECOND,1,16,32,3600,1)[0],5)
        px[2]=100
        self.assertEqual(path_label(ts,px,0,60*SECOND,1,16,32,3600,1)[0],5)

    def test_gap_across_entry_and_open(self):
        ts=np.array([0,100,101],dtype=np.int64)*SECOND
        px=np.full(3,100,dtype=np.int32)
        self.assertEqual(path_label(ts,px,99*SECOND,200*SECOND,1,16,32,3600,1)[0],6)
        ts=np.array([0,1,100],dtype=np.int64)*SECOND
        self.assertEqual(path_label(ts,px,0,200*SECOND,1,16,32,3600,1)[0],6)

    def test_normal_path_parity(self):
        ts=np.arange(0,4001,dtype=np.int64)*SECOND
        px=np.full(len(ts),21000,dtype=np.int32)
        for d in (1,-1):
            for slip in (1,2):
                a=path_label(ts,px,0,4001*SECOND,d,16,32,3600,slip)
                b=label(ts,px,0,4001*SECOND,d,16,32,3600,slip)
                self.assertEqual(a,(b[0],b[2],*b[5:]))
        self.assertEqual(len(RULES),24)

    def test_causal_context_and_dst(self):
        ts=np.arange(62,dtype=np.int64)*MINUTE
        px=np.arange(62,dtype=np.int32)+21000
        t=61*MINUTE
        self.assertEqual(prior_direction(ts,px,t),1)
        px[-1]=1
        self.assertEqual(prior_direction(ts,px,t),1)
        keep=ts!=20*MINUTE
        self.assertIsNone(prior_direction(ts[keep],px[keep],t))
        # UK/US DST offset differs in March 2024.
        from datetime import datetime,timezone
        from zoneinfo import ZoneInfo
        a=datetime.fromtimestamp(anchor_ns("2024-03-15",0)//SECOND,timezone.utc).astimezone(ZoneInfo("America/New_York"))
        self.assertEqual((a.hour,a.minute),(4,5))

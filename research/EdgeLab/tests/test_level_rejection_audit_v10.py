import sys
from pathlib import Path
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from level_rejection_audit_v10 import inspect,sampled_efficiency,SECOND
from level_rejection_v10 import confirm,GAP

class AuditTests(unittest.TestCase):
    def check(self,p,i,level):
        ts=np.arange(len(p),dtype=np.int64)*SECOND
        px=np.array(p,dtype=np.int32)
        path=np.r_[0,np.cumsum(np.abs(np.diff(px.astype(np.int64))))]
        gaps=np.r_[0,np.cumsum(np.diff(ts)>GAP)]
        r=inspect(ts,px,path,gaps,i,1,level)
        self.assertEqual(r["confirmation_index"],confirm(ts,px,path,i,1,level))
        return r

    def test_confirm_and_chase(self):
        r=self.check([90,90,94,97,101,104,105,106],4,100)
        self.assertEqual(r["outcome"],"confirmed")
        r=self.check([90,90,94,97,101,104,105,106],4,92)
        self.assertEqual(r["outcome"],"chase")
        self.assertFalse(r["velocity_pass"])

    def test_rebreak(self):
        r=self.check([100,100,100,101,99,98,98,98,98],3,100)
        self.assertEqual(r["outcome"],"rebreak")
        self.assertFalse(r["velocity_pass"])

    def test_sampling_uses_only_seen_records(self):
        ts=np.array([0,1,2,3,3,4],dtype=np.int64)*SECOND
        px=np.array([100,103,106,109,1,1])
        self.assertEqual(sampled_efficiency(ts,px,3,1),1.)

    def test_efficiency_failure(self):
        # Net +9 over 3s, but total absolute movement 49; then rebreak.
        r=self.check([90,110,90,99,97,97,97,97,97],3,98)
        self.assertTrue(r["velocity_pass"])
        self.assertEqual(r["confirmation_index"],-1)

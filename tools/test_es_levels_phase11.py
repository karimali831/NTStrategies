import unittest
import numpy as np
import pandas as pd
from es_levels_phase11 import signals,first


class Levels(unittest.TestCase):
    def test_touch_only(self):
        self.assertEqual(list(signals(np.array([[99,100,98,99]]),100,1)),[])

    def test_break_retest_reclaim(self):
        b=np.array([[99,101,98,101],[101,102,100,101],[101,101,98,99],[99,99,97,98]])
        self.assertEqual(list(signals(b,100,1)),[('Probe',0,1),('Break',0,1),
                                                   ('Reclaim',3,-1),('Retest',1,1)])
        self.assertEqual(list(signals(b[:2],100,1)),[('Probe',0,1),('Break',0,1),('Retest',1,1)])

    def test_low_and_invalidation(self):
        b=np.array([[101,101,99,99],[99,101,99,101],[101,102,98,99]])
        self.assertEqual(list(signals(b,100,-1)),[('Probe',0,-1),('Break',0,-1)])

    def test_expired(self):
        b=np.array([[100,101,99,100]]*6+[[100,101,99,101]])
        self.assertEqual(list(signals(b,100,1)),[('Probe',0,1)])

    def test_ties(self):
        d=pd.DataFrame(dict(Session='NY',Date='2025-01-03',Pattern='Probe',Elapsed=[5,5,10],
                            Level=['AsiaH','PDL','PMH'],Side=[1,-1,1]))
        self.assertTrue(first(d).iloc[0].Opposed)
        d.loc[1,'Side']=1
        self.assertEqual(len(first(d)),1)
        self.assertFalse(first(d).iloc[0].Opposed)

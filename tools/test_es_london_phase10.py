import unittest
import numpy as np
import pandas as pd
from es_london_phase10 import simulate,account,lifecycle


class ExitTests(unittest.TestCase):
    def setUp(self):
        self.p=np.zeros((60,4))

    def test_be_next_minute_and_gap(self):
        self.p[0]=[0,4,-2,2]
        self.p[1]=[-1,0,-1,0]
        r=simulate(self.p,'BE',4,4)
        self.assertEqual((r['Gross'],r['Minute'],r['Reason']),(-50,2,'GapStop'))

    def test_stop_first(self):
        self.p[0]=[0,9,-6,0]
        r=simulate(self.p,'Bracket',4,4)
        self.assertTrue(r['Tie'])
        self.assertEqual((r['Gross'],r['PriorPeak']),(-200,0))
        self.assertFalse(lifecycle(self.p,r)['LaterNetTouch'])

    def test_penetration(self):
        self.p[0,1]=8
        self.p[1,1]=8.25
        self.assertEqual(simulate(self.p,'Bracket',4,4)['Minute'],2)

    def test_trail(self):
        self.p[0]=[0,6,-1,5]
        self.p[1]=[5,5,1,2]
        self.assertEqual(simulate(self.p,'Trail',4,4)['Gross'],100)

    def test_exit_open(self):
        self.p[15]=[1,9,-6,0]
        self.assertEqual(simulate(self.p,'Early',4,4)['Gross'],50)

    def test_next_trade_switch(self):
        g=pd.DataFrame(dict(Date=['2025-01-02','2025-01-03'],Gross=[-970,100],
                            Peak=[0,100],Low=[-970,0],WithinDD=[970,0]))
        a=account(g,'Switch')
        self.assertEqual((a['MicroTrades'],a['Net'],a['DD']),(1,-994,1000))

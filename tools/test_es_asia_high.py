import unittest
import numpy as np
from es_asia_high_v1 import trigger,path
from es_asia_high_phase12 import variants,micro_size


class AsiaHigh(unittest.TestCase):
    def setUp(self):
        self.b=np.full((960,5),100.)

    def test_no_touch_fill(self):
        self.assertIsNone(trigger(self.b,100))
        self.b[570,1]=100.25
        self.assertEqual(trigger(self.b,100),575)
        self.b[570,0]=100.25
        self.assertIsNone(trigger(self.b,100))

    def test_cutoff(self):
        self.b[900,1]=101
        self.assertIsNone(trigger(self.b,100))
        self.b[899,1]=101
        self.assertEqual(trigger(self.b,100),900)

    def test_hour(self):
        self.b[634,:4]=[101,104,98,103]
        self.b[635,1]=300
        r=path(self.b,575,635)
        self.assertEqual((r['Gross'],r['WithinDD'],r['EndET']),(150,300,635))

    def test_next_minute_gap(self):
        self.b[575,:4]=[100,110,99,108]
        self.b[576,:4]=[102,103,101,102]
        r=path(self.b,575,635,'Protect',4)
        self.assertEqual((r['Reason'],r['Exit']),('Gap',102))

    def test_reclaim(self):
        self.b[579,3]=101
        self.assertEqual(dict(variants(self.b,575,100))['Reclaim'],580)
        self.b[574,3]=101
        self.b[584,3]=100
        self.b[589,3]=101
        v=dict(variants(self.b,575,100))
        self.assertEqual((v['Pullback'],v['Second']),(580,590))
        self.assertNotIn('Reclaim',v)

    def test_size(self):
        self.assertEqual([micro_size(r) for r in [4,10,50]],[10,4,0])

    def test_shadow_clocks_and_last_bar(self):
        import pandas as pd
        from es_asia_high_shadow import check
        for d,cut in [('2024-03-15','04:00'),('2024-04-03','03:00')]:
            ts=pd.date_range(pd.Timestamp(d)-pd.Timedelta(minutes=355),periods=264,freq='5min')
            g=pd.DataFrame(dict(Date=d,Contract='ES 06-24',AsOfET=ts,Open=100,High=100,Low=100,Close=100))
            idx=ts.get_loc(pd.Timestamp(d+' '+cut))
            g.loc[idx,'High']=101
            g.loc[idx+1,'High']=103
            g.loc[ts.get_loc(pd.Timestamp(d+' 15:00')),'High']=102
            self.assertEqual(check(g)['AsiaH'],101)
            self.assertEqual(check(g)['MinuteET'],900)
            self.assertEqual(check(g.iloc[1:])['Status'],'Invalid')

"""Offline review tests. Real adapter CSV pairing is also exercised by Check-3A.cmd."""
import unittest
from pathlib import Path

from check_mes_structural_playback import calendar, publisher
from review_structural_playback import simulate


class Review(unittest.TestCase):
    def test_dates(self):
        symbols=['MES 12-23']+['MES '+m+'-'+str(y) for y in range(24,27) for m in ['03','06','09','12']]
        all_dates=[d for symbol in symbols for d in calendar(symbol)]
        self.assertEqual(761,len(all_dates))
        self.assertEqual(sorted(set(all_dates)),all_dates)
        ds=calendar('MES 12-26')
        self.assertEqual((41,'2026-09-15','2026-11-13'),(len(ds),ds[0],ds[-1]))
        self.assertNotIn('2026-10-12',ds)
        self.assertIn('2026-07-14',calendar('MES 09-26'))
        self.assertRaises(ValueError,calendar,'MES 03-27')

    def test_pair_identification(self):
        root=Path('logs')
        run=root/'NinjexMesStructuralPlayback'/'Expanded'/'MES_12-26'/'run'
        token='20261216_180000_'+'a'*32
        def records(name):
            return [dict(Action='Publisher',Detail=name),dict(Action='Contract',Detail='MES 12-26')]
        self.assertEqual(root/'NinjexEsStructuralPlayback'/'PlaybackDates'/'ES_12-26'/token,
                         publisher(run,records(token)))
        self.assertRaises(ValueError,publisher,run,records('../other'))
        self.assertRaises(ValueError,publisher,run,records(token)*2)

    def setUp(self):
        self.rows=[dict(Date='2026-09-29',Contract='ES 12-26',Minute=t,Open=5000,High=5001,Low=4999,Close=5000,Setup='')
                   for t in range(571,961)]

    def calc(self):
        return simulate('2026-09-29','ES 12-26',self.rows)

    def test_short_then_core(self):
        self.rows[4]['Setup']='AH_F'
        self.rows[6]['Setup']='Prior close'
        self.rows[7]['Open']=4999
        short,core=self.calc()
        self.assertEqual((4,'Yield',577,4),(short.trade.Qty,short.trade.Reason,short.trade.End,short.trade.Net))
        self.assertEqual((7,577,7),(core.trade.Qty,core.minute,core.trade.Net))
        self.rows[9]['Setup']='OFF_F'
        self.assertRaises(ValueError,self.calc)

    def test_target_requires_penetration(self):
        self.rows[14]['Setup']='OFF_F'
        self.rows[15]['Low']=4982
        self.assertEqual('Time',self.calc()[0].trade.Reason)
        self.rows[16]['Low']=4981.75
        self.assertEqual(344,self.calc()[0].trade.Net)
        self.rows[16]['High']=5012
        self.assertEqual(-256,self.calc()[0].trade.Net)

    def test_core_daily_lock_and_reset(self):
        self.rows[4]['Setup']='Asia high'
        self.rows[64]['Close']=4960
        self.rows[64]['Low']=4960
        self.rows[64]['Setup']='Prior close'
        self.assertEqual([-1428],[r.trade.Net for r in self.calc()])
        self.rows[64]['Close']=5000
        self.assertEqual(2,len(self.calc()))

    def test_bad_data_and_core_reservation(self):
        self.assertFalse(self.calc())
        self.rows[4]['Setup']='Asia high'
        self.rows[5]['Setup']='Prior close'
        self.assertRaises(ValueError,self.calc)
        self.rows[5]['Setup']=''
        self.rows[5]['High']=5001.01
        self.assertRaises(ValueError,self.calc)
        del self.rows[5]
        self.assertRaises(ValueError,self.calc)

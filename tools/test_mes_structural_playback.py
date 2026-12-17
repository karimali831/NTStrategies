"""Offline review tests. Real adapter CSV pairing is also exercised by Check-3A.cmd."""
import csv
import io
import unittest
from contextlib import redirect_stdout
from tempfile import TemporaryDirectory
from pathlib import Path

from check_mes_structural_playback import calendar, publisher, compare_proxy, report_proxy
from review_structural_playback import review, simulate, size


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

    def test_full_es_reports_missing_first_capture(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            with (path/'actions.csv').open('w', newline='') as f:
                writer = csv.writer(f)
                writer.writerows([['TimeET','Action','Detail'], ['', 'Window', 'PlaybackDates'],
                                  ['', 'Contract', 'ES 12-26'], ['', 'Calendar', 'Phase5']])
                writer.writerows([day, 'Session', 'Complete'] for day in calendar('MES 12-26')[1:])
                writer.writerow(['', 'Finished', ''])
            with self.assertRaisesRegex(ValueError, '40/41.*2026-09-15'):
                review(path, full=True)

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

    def protected(self, **options):
        return [r.trade for r in simulate('2026-09-29','ES 12-26',self.rows,protected=True,**options)]

    def test_initial_stop_lock_and_gap(self):
        self.rows[4]['Setup']='Asia high'
        self.rows[64]['Setup']='Prior close'
        self.rows[7]['Low']=4968
        self.assertEqual([('Initial',-1148,128)],[(t.Reason,t.Net,t.StopTicks) for t in self.protected()])
        self.assertEqual(2,len(self.calc()))  # the frozen control ignores the intrabar low
        self.rows[7].update(Open=4958,Low=4958)
        gap,=self.protected()
        self.assertEqual((True,4958,-1498),(gap.Gap,gap.Exit,gap.Net))

    def test_risk_uses_completed_signal_minutes_only(self):
        self.rows[4]['Setup']='Asia high'
        self.rows[64]['Setup']='Prior close'
        self.rows[5]['High']=5015
        self.assertEqual([7,7],[t.Qty for t in self.protected()])
        self.rows[4]['High']=5014  # 15 points, rolling window only
        self.assertEqual([2,7],[t.Qty for t in self.protected()])
        self.rows[4]['High']=5019  # 20 points, reduced for entire session
        self.assertEqual([2,2],[t.Qty for t in self.protected()])
        self.assertEqual([],self.protected(expanded=False,es=True))

    def test_es_diagnostic_stop(self):
        self.rows[4]['Setup']='Asia high'
        self.rows[6]['Low']=4980
        trade,=self.protected(expanded=False,es=True)
        self.assertEqual((1,'Initial',80,-1030),(trade.Qty,trade.Reason,trade.StopTicks,trade.Net))
        self.assertEqual('60m',self.protected()[0].Reason)

    def test_short_pnl_reduces_long_risk_budget(self):
        self.rows[4]['Setup']='AH_F'
        self.rows[5]['High']=5012
        self.rows[64]['Setup']='Prior close'
        short,core=self.protected()
        self.assertEqual((-256,6),(short.Net,core.Qty))
        small_short,small_core=self.protected(small=True)
        self.assertEqual((-128,2),(small_short.Net,small_core.Qty))
        self.assertEqual(3,self.protected(expanded=False,small=True)[0].Qty)
        self.rows[64]['High']=5014
        self.assertEqual(1,self.protected(small=True)[1].Qty)
        self.rows[64]['High']=5001
        self.assertEqual(7,self.protected(expanded=False)[0].Qty)
        self.assertEqual([0,1,6,7],[size(False,x) for x in (-1236.01,-1236,-252.01,-252)])
        self.assertEqual(0,size(False,500,stopped=True))

    def test_partial_needs_explicit_permission_and_complete_trade_window(self):
        self.rows[4]['Setup']='Asia high'
        del self.rows[65:]
        self.assertRaisesRegex(ValueError,'Incomplete ES',self.protected)
        self.assertEqual(1,len(self.protected(partial=True)))
        self.rows.pop()
        self.assertRaisesRegex(ValueError,'position window',self.protected,partial=True)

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

    def test_proxy_includes_unmatched_and_normalizes_long_timeout(self):
        self.rows[4]['Setup']='AH_F'
        self.rows[6]['Setup']='Prior close'
        events = self.calc()
        fill = dict(Key='20260929_0937', Setup='Prior close', Qty='7', Entry='5000.25',
                    Exit='4999.75', Reason='Time', Net='-45.50')
        result = compare_proxy(events, [fill], 'Expanded', 105)
        self.assertEqual((1, 1, 0), (result['matched'], result['within'], result['exits']))
        self.assertEqual(['ES only', 'Matched'], [r['Status'] for r in result['rows']])
        self.assertEqual(-1.5, result['net_delta'])
        self.assertEqual(33.5, result['gross_error'])
        self.assertEqual(105 - (20 + 16 + 35), result['dd_delta'])  # prior high, short fee and long MAE
        self.assertEqual([1, -1], [result['rows'][1][k] for k in ('EntryTicks','ExitTicks')])
        baseline = compare_proxy(events, [fill], 'Baseline', 105)
        self.assertEqual((1, -17.5), (len(baseline['rows']), baseline['net_delta']))
        with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            path = Path(tmp)/'compare.csv'
            report_proxy(result, path)
            with path.open(newline='') as f:
                self.assertEqual(2, len(list(csv.DictReader(f))))
            self.assertRaises(FileExistsError, report_proxy, result, path)

    def test_proxy_changed_days_and_exits(self):
        self.rows[14]['Setup']='OFF_F'
        self.rows[15]['Low']=4981.75
        events = self.calc()
        record = dict(Key='20260929_0945', Setup='OFF_F', Qty='4', Entry='5000',
                      Exit='5012', Reason='Stop', Net='-256')
        result = compare_proxy(events, [record], 'Expanded', 256)
        self.assertEqual((1, 0, 1, 1), tuple(result[k] for k in ('matched','within','exits','wins')))
        self.assertEqual(['20260929'], result['days'])
        self.assertEqual(-600, result['net_delta'])
        orphan = compare_proxy([], [record], 'Expanded', 256)
        self.assertEqual('MES only', orphan['rows'][0]['Status'])
        self.assertRaises(ValueError, compare_proxy, events, [record, record], 'Expanded', 256)
        with redirect_stdout(io.StringIO()) as logs:
            report_proxy(compare_proxy([], [], 'Expanded', 0))
        self.assertIn('no trades', logs.getvalue())

"""Deterministic regression tests for the offline ES session research prototype."""
import csv
import io
import json
import sys
import tempfile
import unittest
import zipfile
from datetime import date, datetime, time, timedelta
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from es_session_discovery import (
    stamps, etnaive, prior_globex, period_ends, aggregates,
    snap_row, compare_ohlc, read_source, run
)


def make_fixture(path, d=date(2024,3,15), contract='ES 06-24', runid='synthetic-run'):
    start=prior_globex(d)
    close=datetime.combine(d,time(16))
    times=period_ends(start,close,5)
    ctx=[{'RunId':runid,'Instrument':contract,'BarEndET':t.isoformat(' '),
          'Open':'5000','High':'5001','Low':'4999','Close':'5000','Volume':'5'}
         for t in times]
    minutes=period_ends(datetime.combine(d,time(2,55)),close,1)
    bars=[{'RunId':runid,'Instrument':contract,'BarEndET':t.isoformat(' '),
           'Open':'5000','High':'5001','Low':'4999','Close':'5000','Volume':'1'}
          for t in minutes]
    sessions=[{'RunId':runid,'Instrument':contract,'TradingDate':d.isoformat(),
               'RthMinuteBars':'390'}]
    with zipfile.ZipFile(path,'w') as z:
        for kind,rows in (('bars',bars),('context',ctx),('sessions',sessions)):
            stream=io.StringIO()
            w=csv.DictWriter(stream,fieldnames=list(rows[0]))
            w.writeheader();w.writerows(rows)
            z.writestr(f'raw/overnight_edge_{kind}_{contract.replace(" ","_")}_{runid}.csv',stream.getvalue())


class TimezoneTests(unittest.TestCase):
    def test_us_uk_dst_mismatch(self):
        self.assertEqual(etnaive(stamps(date(2024,3,15))['Asia']).hour,4)
        self.assertEqual(etnaive(stamps(date(2024,4,2))['Asia']).hour,3)
        self.assertEqual(etnaive(stamps(date(2024,10,30))['Asia']).hour,4)
        self.assertEqual(etnaive(stamps(date(2024,11,5))['Asia']).hour,3)
        self.assertEqual(etnaive(stamps(date(2024,3,15))['London']).hour,9)
        self.assertEqual(etnaive(stamps(date(2024,3,15))['NewYork']).hour,16)

    def test_completed_groups_only(self):
        start=datetime(2024,3,14,18)
        data={t:{'Open':'10','High':'12','Low':'9','Close':'11','Volume':'1'}
              for t in period_ends(start,start+timedelta(hours=2),5)}
        complete=aggregates(data,15,start,start+timedelta(hours=2))
        self.assertEqual(len(complete),8)
        data.pop(start+timedelta(minutes=10))
        broken=aggregates(data,15,start,start+timedelta(hours=2))
        self.assertEqual(len(broken),7)
        self.assertEqual(len(aggregates(data,60,start,start+timedelta(minutes=35))),0)

    def test_strict_asof_excludes_future_high(self):
        day=date(2024,3,15)
        a=etnaive(stamps(day)['London'])
        start=prior_globex(day)
        ds={'contract':'ES 06-24','run_id':'test','sessions':{day:{}},'bars':{},'context':{}}
        for t in period_ends(start,a+timedelta(hours=1),5):
            ds['context'][t]={'Open':'5000','High':'5010','Low':'4990','Close':'5001','Volume':'2'}
        ds['context'][a+timedelta(minutes=5)]['High']='9999'
        london,*_=snap_row(ds,day,'London')
        self.assertEqual(london['LondonHigh'],5010)
        self.assertLess(london['LastPrice'],9999)
        self.assertEqual(london['FutureRowsUsed'],0)
        ny,*_=snap_row(ds,day,'NewYork')
        self.assertEqual(ny['LondonHigh'],5010)
        self.assertGreater(ny['AsiaHigh'],0)


class ArchiveTests(unittest.TestCase):
    def test_render_and_reconcile_synthetic_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp); p=d/'input.zip'; make_fixture(p)
            ds,m=read_source(p)
            self.assertEqual(m['days'],1)
            self.assertEqual(m['five_minute_bars'],264)
            self.assertEqual(compare_ohlc(ds).get('Volume_mismatches',0),0)
            result=run([p],d/'out',{date(2024,3,15)},0)
            self.assertEqual(result['generated_snapshots'],3)
            self.assertEqual(result['incomplete_sessions'],0)
            self.assertEqual(len(list((d/'out'/'charts').glob('*.png'))),3)
            with (d/'out'/'snapshot_features.csv').open() as f:
                data=list(csv.DictReader(f))
            self.assertEqual(len(data),3)
            self.assertEqual([r['Snapshot'] for r in data],['Asia','London','NewYork'])
            self.assertEqual(data[0]['LondonHigh'],'')
            self.assertNotEqual(data[1]['LondonHigh'],'')
            self.assertEqual(data[0]['FutureRowsUsed'],'0')
            self.assertTrue((d/'out'/'integrity_report.html').exists())

    def test_overlapping_contracts_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            make_fixture(d/'one.zip',contract='ES 06-24',runid='a')
            make_fixture(d/'two.zip',contract='ES 09-24',runid='b')
            with self.assertRaisesRegex(ValueError,'Overlapping contract dates'):
                run([d/'one.zip',d/'two.zip'],d/'out',{date(2024,3,15)},0)

    def test_immutable_archive_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);p=d/'one.zip';make_fixture(p)
            before=p.read_bytes();read_source(p)
            self.assertEqual(before,p.read_bytes())


if __name__=='__main__':unittest.main()
"""Synthetic quarterly ES log checks. No execution adapter is invoked."""
import contextlib
import csv
from datetime import datetime,timedelta
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from check_structural_playback import compare,read,inspect_run


def save(path,name,header,rows):
    with (path/(name+'.csv')).open('w',newline='') as f:
        w=csv.writer(f);w.writerow(header.split());w.writerows(rows)


class PlaybackAudit(unittest.TestCase):
    def setUp(self):
        root=TemporaryDirectory()
        self.addCleanup(root.cleanup)
        a=Path(root.name)
        self.ref=a/'ref';self.path=a/'run'
        self.ref.mkdir();self.path.mkdir()
        self.fixture()

    def fixture(self,full=False,stress=False):
        contract='ES 03-25' if stress else 'ES 06-25'
        d1='2025-04-01';d2='2025-04-02'
        k1='20250401_1055';k2='20250402_1032'
        buys=[(d1,k1,'Asia high',655,5000.,5010.,'Stop',470.),
              (d2,k2,'Prior close',632,5100.,5115.,'Time',720.)]
        trades=[];events=[];actions=[['','Armed','',0,'Playback101']];orders=[];fills=[];native=[]
        sessions=[[d1,'Complete'],[d2,'Complete']]
        if full or stress:
            actions.insert(0,['','Window','',0,'3C' if stress else '3B'])
            # Synthetic prices. Include both same-day pairs and distinct stop instructions.
            sessions=[[d.strftime('%Y-%m-%d'),'Complete'] for i in range(24)
                      if (d:=datetime(2025,3,19)+timedelta(days=i)).weekday()<5]
            clock=['0319_0935','0320_1040','0320_1239','0327_1040','0331_1130',
                   '0401_1055','0402_1032','0407_1000','0409_0935','0411_1145','0411_1250']
            prior=(2,6,9)
            if stress:
                actions.insert(1,['','Contract','',0,contract])
                sessions=[[d.strftime('%Y-%m-%d'),'Complete'] for i in range(13)
                          if (d:=datetime(2025,2,28)+timedelta(days=i)).weekday()<5]
                clock=['0228_1005','0303_1044','0305_1210','0305_1405','0307_0950',
                       '0307_1333','0311_0944','0311_1455','0312_1043']
                prior=(1,2,5,6,8)
            buys=[]
            for i,hm in enumerate(clock):
                key='2025'+hm
                t=datetime.strptime(key,'%Y%m%d_%H%M')
                entry=5000+i*20
                buys.append((t.date().isoformat(),key,'Prior close' if i in prior else 'Asia high',
                             t.hour*60+t.minute,entry,entry+10,'Stop',470.))
        for d,k,setup,t,entry,exit_,reason,net in buys:
            start=d+f' {t//60:02}:{t%60:02}:00.0000000'
            arm_min=t+5 if full or stress else 660
            exit_min=t+10 if full or stress else 692
            day=datetime.fromisoformat(d)
            arm=(day+timedelta(minutes=arm_min,milliseconds=150)).isoformat(' ')
            end=(day+timedelta(minutes=exit_min,seconds=-5 if reason=='Stop' else 0)).isoformat(' ')
            trades.append([d,t,setup,entry,exit_min,exit_,'Stop' if reason=='Stop' else '60m',net])
            events.extend([[d,t,'Signal',setup,entry],[d,arm_min,'Protect',setup,entry+10]])
            if d==d2:events.append([d,690,'Overlap','Asia high',entry+25])
            if k=='20250307_0950':events.append([d,617,'Overlap','Prior close',entry+25])
            actions.extend([[start,'Queued','',entry,setup],[start,'Buy',k,entry,setup],
                            [arm,'Place',k,entry+10,'']])
            orders.extend([['NX3B_'+k,'Filled',1,1,0,'NoError'],['NX3S_'+k,'Working',1,0,entry+10,'NoError']])
            name='NX3S_'+k
            if reason=='Time':
                orders.append([name,'Cancelled',1,0,entry+10,'NoError'])
                name='NX3X_'+k
                actions.extend([[end,'Cancel',k,entry+10,reason],[end,'Sell',k,entry+10,reason]])
            orders.append([name,'Filled',1,1,entry+10,'NoError'])
            fills.extend([[start,'NX3B_'+k,'Buy',1,entry],[end,name,'Sell',1,exit_]])
            native.append([k,setup,start,start,entry,end,exit_,reason,net+30,net,50])
        actions.append(['','Finished','',len(buys),''])
        def reference(path,table,header,rows):
            save(path,table,'Date Contract '+header,[[r[0],contract,*r[1:]] for r in rows])
        for path in [self.ref,self.path]:
            reference(path,'sessions','Status',sessions)
            reference(path,'events','Minute Event Setup Value',events)
            reference(path,'trades','Minute Setup Entry ExitMinute Exit Reason Net',trades)
        save(self.path,'actions','TimeET Action Key Value Detail',actions)
        save(self.path,'orders','Name State Qty Filled Stop Error',orders)
        save(self.path,'fills','TimeET Name Side Qty Price',fills)
        save(self.path,'native','Key Setup SignalET EntryET Entry ExitET Exit Reason Gross Net30 Marks',native)

    def alter(self,table,n,**values):
        rows=read(self.path,table)
        if not values:rows.pop(n)
        else:rows[n].update(values)
        save(self.path,table,' '.join(rows[0].keys()),[r.values() for r in rows])

    def audit(self):return compare(self.ref,self.path)
    def test_matching(self):
        errors,review,_,total=self.audit()
        self.assertEqual((errors,review,total),([],[],1190.))

    def test_fill_drift(self):
        self.alter('fills',1,Price=5009.75)
        self.alter('native',0,Exit=5009.75,Gross=487.5,Net30=457.5)
        errors,review,_,total=self.audit()
        self.assertFalse(errors);self.assertTrue(review);self.assertEqual(total,1177.5)

    def test_reject_bad(self):
        for name,n,vals in [('sessions',0,{}),('events',2,{}),('orders',4,{'State':'Rejected'}),
                            ('orders',5,{}),('orders',-1,{'Qty':'2'}),('native',-1,{'Reason':'Time','Net30':0}),
                            ('actions',0,{'Action':'Disabled'}),('actions',-1,{}),('fills',-1,{}),
                            ('native',-1,{'Key':'bad'}),('orders',1,{'Stop':'0'})]:
            with self.subTest(name=name,index=n):
                self.fixture();self.alter(name,n,**vals)
                self.assertTrue(self.audit()[0])

    def test_separate_runs(self):
        with self.assertRaises(ValueError):
            compare(self.path,self.path)

    def test_full_window(self):
        self.fixture(True)
        self.assertEqual(len(read(self.path,'sessions')),18)
        self.assertEqual(len(read(self.path,'fills')),22)
        errors,review,rows,total=self.audit()
        self.assertEqual((errors,review,len(rows),total),([],[],11,5170.))
        self.assertTrue(rows[0].startswith('20250319_0935'))
        self.assertTrue(rows[-1].startswith('20250411_1250'))

    def test_wrong_phase(self):
        with self.assertRaisesRegex(ValueError,'export is 3A'):
            compare(self.ref,self.path,'3B')
        self.fixture(True)
        with self.assertRaisesRegex(ValueError,'export is 3B'):
            compare(self.ref,self.path,'3A')

    def test_stress(self):
        self.fixture(stress=True)
        errors,review,rows,total=compare(self.ref,self.path,'3C')
        self.assertEqual((errors,review,len(rows),total),([],[],9,4230.))
        self.assertTrue(rows[0].startswith('20250228_1005'))
        self.assertTrue(rows[-1].startswith('20250312_1043'))
        self.alter('actions',1,Detail='ES 06-25')
        self.assertTrue(self.audit()[0])

    def playback_dates(self):
        # Different year, expiry and date range. Include historical preload and a no-signal day.
        for folder in (self.ref,self.path):
            for path in folder.glob('*.csv'):
                x=path.read_text().replace('ES 06-25','ES 12-26')
                path.write_text(x.replace('2025-04-','2026-12-').replace('202504','202612'))
            save(folder,'sessions','Date Contract Status',
                 [[day,'ES 12-26','Complete'] for day in
                  ('2026-11-30','2026-12-01','2026-12-02','2026-12-03')])
        actions=read(self.path,'actions')
        rows=[['','Window','',0,'PlaybackDates'],['','Contract','',0,'ES 12-26']]
        rows.extend(r.values() for r in actions[:-1])
        rows.extend([day+' 00:00:00','Session','',count,'Complete']
                    for day,count in [('2026-12-01',1),('2026-12-02',1),('2026-12-03',0)])
        rows.append(actions[-1].values())
        save(self.path,'actions','TimeET Action Key Value Detail',rows)

    def test_phase5_calendar_before_arming(self):
        self.playback_dates()
        # October 1, 2 and 5 are consecutive study dates for ES 12-26.
        for folder in (self.ref,self.path):
            for path in folder.glob('*.csv'):
                text=path.read_text().replace('2026-12-03','2026-10-05').replace('2026-12-','2026-10-')
                path.write_text(text.replace('202612','202610'))
        actions=read(self.path,'actions')
        def with_header(extra):
            rows=[list(r.values()) for r in actions]
            rows[2:2]=extra
            save(self.path,'actions',' '.join(actions[0]),rows)
        marker=['','Calendar','',0,'Phase5']
        with_header([marker])
        errors,notes,rows,total=self.audit()
        self.assertEqual((errors,notes,len(rows),total),([],[],2,1190.))
        self.alter('actions',3,Detail='Sim101')
        self.assertTrue(self.audit()[0])
        for extra in ([marker,marker],[['','Calendar','',0,'Bad']]):
            with_header(extra)
            self.assertTrue(self.audit()[0])

    def test_playback_dates(self):
        self.playback_dates()
        errors,notes,rows,total=compare(self.ref,self.path,'PlaybackDates')
        self.assertEqual((errors,notes,len(rows),total),([],[],2,1190.))
        self.alter('sessions',2,Contract='ES 03-27')
        self.assertTrue(self.audit()[0])

    def test_es_initial_stop_and_volatile_skip(self):
        self.playback_dates()
        a=read(self.path,'actions')
        times=[x['TimeET'] for x in a if x['Action']=='Queued']
        k='20261201_1055'
        buy='NX3B_'+k
        xt='2026-12-01 10:56:15'
        actions=[list(x.values()) for x in a[:2]]+[
            ['', 'Risk','',80,'Protected1'],['','Armed','',0,'Playback101'],
            [times[0],'Queued','',5000,'Asia high'],[times[0],'Buy',k,5000,'Asia high'],
            [times[0],'InitialStop',k,80,'Ticks'],[times[1],'Queued','',5100,'Prior close'],
            [times[1],'RiskSkip','20261202_1032',0,'Volatility']]
        actions.extend(list(x.values()) for x in a if x['Action']=='Session')
        save(self.path,'actions','TimeET Action Key Value Detail',actions+[['','Finished','',1,'']])
        save(self.path,'rth','Date Minute Open High Low Close',[
            [d,t,5000,5020 if t==575 and d.endswith('02') else 5001,4999,5000]
            for d in ('2026-12-01','2026-12-02','2026-12-03') for t in range(571,961)])
        save(self.path,'orders','Name State Qty Filled Stop Error FromEntry',[
            [buy,'Filled',1,1,0,'NoError',''],['Stop loss','Working',1,0,4980,'NoError',buy],
            ['Stop loss','Filled',1,1,4980,'NoError',buy]])
        save(self.path,'fills','TimeET Name Side Qty Price FromEntry',[
            [times[0],buy,'Buy',1,5000,''],[xt,'Stop loss','Sell',1,4979.75,buy]])
        save(self.path,'native','Key Setup SignalET EntryET Entry ExitET Exit Reason Gross Net30 Marks',[
            [k,'Asia high',times[0],times[0],5000,xt,4979.75,'Initial',-1012.50,-1042.50,5]])
        errors,notes,rows,total=self.audit()
        self.assertEqual((errors,len(rows),total),([],1,-1042.50))
        self.assertTrue(notes)  # protected exit legitimately differs from the v1 reference
        self.alter('orders',1,Stop=4979)
        self.alter('orders',2,Stop=4979)
        self.assertTrue(self.audit()[0])

    def test_custom_inspection(self):
        self.playback_dates()
        root=self.path.parent/'Playback'
        target=root/'PlaybackDates'/'ES_12-26'/'20261216_090000_playback'
        target.parent.mkdir(parents=True)
        self.path.rename(target)
        output=io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(inspect_run(root),'PlaybackDates')
        self.assertIn('ES 12-26',output.getvalue())
        self.assertIn('3 complete sessions',output.getvalue())

    def test_custom_rejects_missing_session_or_bad_contract(self):
        self.playback_dates()
        self.alter('actions',-3)
        self.assertTrue(self.audit()[0])
        self.alter('actions',1,Detail='MES 12-26')
        with self.assertRaisesRegex(ValueError,'quarterly ES'):
            self.audit()

    def test_full_rejects_incomplete_runs(self):
        for table,n,change in [('actions',1,{'Action':'Disabled'}),('actions',-1,{'Action':'Incomplete'}),
                               ('actions',-1,{'Value':2}),('native',-1,{}),('fills',0,{}),
                               ('sessions',0,{'Status':'NoPrior'}),('sessions',-1,{}),
                               ('orders',0,{'State':'Rejected'})]:
            with self.subTest(table=table,n=n):
                self.fixture(True)
                self.alter(table,n,**change)
                self.assertTrue(self.audit()[0])

    def test_inspect_latest_and_shadow(self):
        root=self.path.parent/'NinjexEsStructuralPlayback'
        with self.assertRaisesRegex(ValueError,'No runs found'):
            inspect_run(root)
        (root/'3A'/'ES_06-25'/'20251201_090000_pilot').mkdir(parents=True)
        self.fixture(True)
        self.alter('actions',1,Action='Disabled',Detail='Check opt-in')
        latest=root/'3B'/'ES_06-25'/'20251201_100000_full'
        latest.parent.mkdir(parents=True)
        self.path.rename(latest)
        output=io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(inspect_run(root),'3B')
        self.assertIn('18/18 complete sessions',output.getvalue())
        self.assertIn('Disabled',output.getvalue())

    def test_bad_reference(self):
        for name,n,vals in [('sessions',0,{'Status':'Partial'}),('events',-1,{}),
                            ('trades',0,{'Net':0}),('trades',-1,{'Contract':'ES 03-25'})]:
            with self.subTest(name=name,index=n):
                self.fixture()
                self.alter(name,n,**vals)
                (self.ref/(name+'.csv')).write_bytes((self.path/(name+'.csv')).read_bytes())
                self.assertTrue(self.audit()[0])


if __name__=='__main__':unittest.main()

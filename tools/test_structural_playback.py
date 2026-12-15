"""Synthetic 3A log checks. No execution adapter is invoked."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from check_structural_playback import compare,read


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

    def fixture(self):
        d1='2025-04-01';d2='2025-04-02'
        k1='20250401_1055';k2='20250402_1032'
        buys=[(d1,k1,'Asia high',655,5000.,5010.,'Stop',470.),
              (d2,k2,'Prior close',632,5100.,5115.,'Time',720.)]
        trades=[];events=[];actions=[['','Armed','',0,'Playback101']];orders=[];fills=[];native=[]
        for d,k,setup,t,entry,exit_,reason,net in buys:
            start=d+f' {t//60:02}:{t%60:02}:00.0000000'
            arm=d+' 11:00:00.1500000'
            end=d+(' 11:31:55.0000000' if reason=='Stop' else ' 11:32:00.0000000')
            trades.append([d,t,setup,entry,692,exit_,'Stop' if reason=='Stop' else '60m',net])
            events.extend([[d,t,'Signal',setup,entry],[d,660,'Protect',setup,entry+10]])
            if d==d2:events.append([d,690,'Overlap','Asia high',entry+25])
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
        actions.append(['','Finished','',2,''])
        def reference(path,table,header,rows):
            save(path,table,'Date Contract '+header,[[r[0],'ES 06-25',*r[1:]] for r in rows])
        for path in [self.ref,self.path]:
            reference(path,'sessions','Status',[[d1,'Complete'],[d2,'Complete']])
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

    def test_bad_reference(self):
        for name,n,vals in [('sessions',0,{'Status':'Partial'}),('events',-1,{}),
                            ('trades',0,{'Net':0}),('trades',-1,{'Contract':'ES 03-25'})]:
            with self.subTest(name=name,index=n):
                self.fixture()
                self.alter(name,n,**vals)
                (self.ref/(name+'.csv')).write_bytes((self.path/(name+'.csv')).read_bytes())
                self.assertTrue(self.audit()[0])


if __name__=='__main__':unittest.main()

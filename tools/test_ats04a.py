"""Run python tools/test_ats04a.py ATS01_DIR ATS04A_DIR for the integrated checks."""
from pathlib import Path
import sys
import unittest
import numpy as np
import pandas as pd
from ats04a import triggers,nonoverlap,chronological,load

roots=list(map(Path,sys.argv[1:]))


class PriorClose(unittest.TestCase):
    def examples(self):
        d=pd.DataFrame(dict(PDC=[100.]))
        f=np.tile([100.,115,80,100,1],(1,264,1))
        f[0,0,1]=130
        m=np.tile([100.,101,99,100,1],(1,390,1))
        for t in [2,5,60,62,389]:
            m[0,t-1,3]=100.25
        m[0,4,1]=106.5
        m[0,389,3]=110
        return d,f,m

    def test_inclusive(self):
        d,f,m=self.examples()
        _,x=triggers(d,f,m)
        self.assertEqual(x.Minute.tolist(),[575,630,632,959])
        self.assertTrue(x.Qualified.all())
        f[0,108:186,1]=114.75
        self.assertEqual(triggers(d,f,m)[1].Qualified.tolist(),[False,False,True,True])

    def test_boundaries(self):
        d,f,m=self.examples()
        m[0,4,1]+=.25
        self.assertFalse(triggers(d,f,m)[1].Qualified.iloc[0])
        f[0,0,1]-=.25
        self.assertFalse(triggers(d,f,m)[1].Qualified.any())

    def test_future(self):
        d,f,m=self.examples()
        a=triggers(d,f,m)[1]
        m[:,5:,:]+=1000
        f[:,186:,:]+=1000
        pd.testing.assert_frame_equal(a[:1],triggers(d,f,m)[1][:1])

    def test_cooldown(self):
        a=pd.DataFrame(dict(Date=['A','A','A','B'],Minute=[575,634,635,575]))
        self.assertEqual(nonoverlap(a).index.tolist(),[0,2,3])

    def test_order(self):
        a=pd.DataFrame(dict(Date=['2025-01-02']*2,Minute=[700,600],TimePts=[-2,4],
            TimePeak=[1,4],TimeLow=[-2,-2],TimeDD=[3,2]))
        self.assertEqual(chronological(a,'Time',50,0)['DD'],150)

    @unittest.skipUnless(len(roots)==2,'supply directories')
    def test_events(self):
        d=pd.read_csv(roots[1]/'calendar.csv')
        cal,f,m=load(roots[0])
        self.assertEqual(d.Date.tolist(),cal.Date.tolist())
        archive=pd.read_csv(roots[1]/'audit.csv')
        expected=[]
        for r in d.itertuples():
            for t in range(5,390):
                b=m[r.i,t-1]
                if m[r.i,t-2,3]<=r.Logged<b[3]:
                    ok=4*(b[1]-b[2])<=30 and 4*r.LoggedON>=200 and (t>60 or 4*r.LoggedPM>=140)
                    expected.append((r.Date,570+t,int(ok)))
        self.assertTrue(expected==list(zip(archive.Date,archive.Minute,archive.LoggedQualified)))
        self.assertTrue((archive.Alignment=='both').all())
        self.assertTrue((d.PriorDate<d.Date).all())
        self.assertEqual(d.Use.sum(),765)

    @unittest.skipUnless(len(roots)==2,'supply directories')
    def test_primary(self):
        d=pd.read_csv(roots[1]/'calendar.csv')
        _,_,m=load(roots[0])
        x=pd.read_csv(roots[1]/'paths.csv')
        first=x[x.Sample=='FirstQualified']
        self.assertTrue(first.Date.is_unique)
        scores=[]
        for a in first.itertuples():
            k=a.Minute-570
            prices=m[a.i,k:k+60]
            self.assertEqual(prices[-1,3]-prices[0,0],a.P60)
            days=d[d.Use & (d.Contract==a.Contract)].i
            scores.append(np.mean(m[days,k+59,3]>m[days,k,0]))
        r=pd.read_csv(roots[1]/'reference.csv',index_col=0)
        self.assertAlmostEqual(np.mean(scores),r.loc['ClockRight','Observed'])
        e=x[x.Sample=='Reentry']
        self.assertTrue((e.groupby('Date').Minute.diff().dropna()>=60).all())
        self.assertEqual(e.drop_duplicates('Date').Date.tolist(),first.Date.tolist())


if __name__=='__main__':
    unittest.main(argv=sys.argv[:1])

"""Run with python tools/test_ats02.py [ATS01_DIR ATS02_DIR]."""
from pathlib import Path
import sys
import unittest
import numpy as np
import pandas as pd
from ats02 import states,labels,candidates,risk,load

ROOTS=list(map(Path,sys.argv[1:]))


class Engine(unittest.TestCase):
    def setUp(self):
        self.cal=pd.DataFrame({'Date':['2025-01-02'],'Contract':['ES 03-25']})
        self.f=np.tile([105.,110,100,105,1],(1,264,1))
        self.m=np.tile([105.,106,104,105,1],(1,390,1))

    def test_temporal(self):
        original=states(self.cal,self.f,self.m)
        self.f[:,187:]+=100
        self.m[:,5:]+=100
        pd.testing.assert_frame_equal(original[:1],states(self.cal,self.f,self.m)[:1])

    def test_boundary(self):
        self.m[0,0,1]=109.5
        self.m[0,1,2]=100
        self.f[0,186,3]=100
        self.f[0,187:189,3]=99
        s=states(self.cal,self.f,self.m)
        self.assertEqual(s.First.iloc[0],'High')
        self.assertEqual(s[s.FirstDown].Minute.tolist(),[580])
        self.m[0,0,2]=100
        self.assertEqual(states(self.cal,self.f,self.m).First.iloc[0],'Tie')

    def test_entry_exit(self):
        self.m[0,4,1]=900
        self.m[0,5,0]=106
        self.m[0,64,3]=104
        self.m[0,65,2]=20
        self.m[0,389,3]=103
        y=labels(self.m)
        self.assertEqual((y.Short60.iloc[0],y.Short60.iloc[-1]),(2,2))
        self.assertEqual((y.MFE60.iloc[0],y.MAE60.iloc[0]),(2,0))

    def test_cost_and_intra(self):
        t=pd.DataFrame([dict(Date='D',MFE60=25,MAE60=16,WithinDD=2050,Gross=500)])
        self.assertEqual(risk(t,30),dict(N=1,Net=470,OpenDD=2050,ClosedDD=0,FirstTouch='D'))

    def test_match(self):
        t=pd.DataFrame(dict(Minute=[600,570,630,631,600],Range30=[1]*5,Momentum=[0]*5,Contract=list('AAAAB')))
        self.assertEqual(candidates(t[:1],t[1:])[0].tolist(),[0,1])

    @unittest.skipUnless(len(ROOTS)==2,'provide input and output directories for integration')
    def test_full_history(self):
        cal,f,m=load(ROOTS[0])
        pairs=pd.read_csv(ROOTS[1]/'primary_pairs.csv')
        events=pd.read_csv(ROOTS[1]/'breaks.csv').set_index('Date')
        for d,b,x in zip(cal.Date,f,m):
            high=max(b[:186,1])
            low=min(b[:186,2])
            k=next((t for t in range(5,331,5) if x[t-1,3]<low),None)
            self.assertEqual(d in events.index,k is not None)
            if k is None:
                continue
            e=events.loc[d]
            self.assertEqual(k,e.Minute-570)
            h=next((i for i in range(k) if x[i,1]>=high-(high-low)/20),999)
            l=next(i for i in range(k) if x[i,2]<=low+(high-low)/20)
            self.assertEqual(e.First,'Tie' if h==l else 'High' if h<l else 'Low')
            self.assertEqual(e.Gross,50*(x[k,0]-x[k+59,3]))
            path=x[k,0]-x[k:k+60,[2,1]].flatten()
            self.assertEqual(e.WithinDD,max(np.maximum.accumulate(path)-path)*50)
        lows=events.query("Reason=='Eligible' and First=='Low'")
        for p in pairs.itertuples():
            a=events.loc[p.High_Date]
            eligible=lows[(lows.Contract==a.Contract)&((lows.Minute-a.Minute).abs()<=30)]
            scores=abs(eligible.Minute-a.Minute)/30+abs(np.log(a.Range30/eligible.Range30))+abs(a.Momentum-eligible.Momentum)
            self.assertEqual(scores.idxmin(),p.Low_Date)


if __name__=='__main__':
    unittest.main(argv=sys.argv[:1])

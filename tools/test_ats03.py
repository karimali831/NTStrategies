"""Run python tools/test_ats03.py ATS01_DIR ATS03_DIR for the full suite."""
from pathlib import Path
import sys
import unittest
import numpy as np
import pandas as pd
from ats03 import simulate,equity,rules,load,NAMES

roots=list(map(Path,sys.argv[1:]))


class Study(unittest.TestCase):
    def test_tie(self):
        b=np.array([[100,109,95,101,50]])
        self.assertEqual(simulate(b,1,4)[:4],(-4,'Stop',1,True))
        self.assertEqual(simulate(b,1,4,True)[:4],(8,'Target',1,True))

    def test_gap(self):
        b=np.array([[100,100,99,100,50],[94,112,92,100,1]])
        self.assertEqual(simulate(b,1,4)[:4],(-6,'Gap',2,False))
        b[1,0]=110
        self.assertEqual(simulate(b,1,4)[:4],(8,'Target',2,False))

    def test_reflection(self):
        b=np.array([[100,103,99,102,1],[102,110,96,100,1]])
        c=200-b[:,[0,2,1,3,4]]
        for s in [4,8,np.inf]:
            self.assertEqual(simulate(b,1,s),simulate(c,-1,s))

    def test_known_pull(self):
        f=np.tile([100.,101,99,100,1],(1,264,1))
        f[:,178:184]=[100,110,100,110,1]
        f[:,184:185]=[110,110,107,107,1]
        f[:,185]=[107,108,106,107,1]
        f[:,186]=[107,111,107,111,1]
        c=pd.DataFrame(dict(Date=['2026-03-10'],London=[True]))
        self.assertEqual(rules(c,f)['Pullback'][0,0],1)

    @unittest.skipUnless(len(roots)==2,'requires data')
    def test_causal(self):
        cal,f,m=load(roots[0])
        x=rules(cal,f)
        for k in (0,12,52):
            new=f.copy()
            new[:,187+k:,:4]+=1000
            for name,a in rules(cal,new).items():
                np.testing.assert_array_equal(x[name][:,:k+1],a[:,:k+1])

    @unittest.skipUnless(len(roots)==2,'requires data')
    def test_paths(self):
        cal,f,m=load(roots[0])
        for prefix in ['','delayed_']:
            if not (roots[1]/(prefix+'trades.csv')).exists():
                continue
            e=pd.read_csv(roots[1]/(prefix+'trades.csv'))
            self.assertFalse(e.duplicated(['Rule','Date']).any())
            for x in e.itertuples():
                k=x.Minute-570
                b=m[x.i,k:k+60,:4]
                self.assertEqual(x.Entry,b[0,0])
                for t in [15,30,60]:
                    self.assertEqual(getattr(x,'P'+str(t)),(b[t-1,3]-x.Entry)*x.Side)
                for name,stop in [('Tight',4),('Wide',8)]:
                    prices=x.Side*(b-x.Entry)
                    idx=np.flatnonzero((prices.min(1)<=-stop)|(prices.max(1)>=2*stop))
                    if len(idx):
                        v=prices[idx[0]]
                        expected=min(v[0],-stop) if v.min()<=-stop and v[0]<2*stop else 2*stop
                    else:
                        expected=x.P60
                    self.assertEqual(expected,getattr(x,name+'Pts'))
        e=pd.read_csv(roots[1]/'trades.csv')
        for name,net,dd in [('AsiaHigh',35932.5,14962.5),('ONShort',15665,7717.5)]:
            score=equity(e[e.Rule==name],'Time',50,30)
            self.assertEqual((score['Net'],score['DD']),(net,dd))

    @unittest.skipUnless(len(roots)==2,'requires data')
    def test_reference(self):
        cal,f,m=load(roots[0])
        e=pd.read_csv(roots[1]/'trades.csv')
        r=pd.read_csv(roots[1]/'primary.csv').set_index('Rule')
        for name in NAMES:
            baseline=[]
            for row in e[e.Rule==name].itertuples():
                k=row.Minute-570
                p=m[(cal.Contract==row.Contract).values,k:k+30]
                baseline.append(((p[:,-1,3]-p[:,0,0])*row.Side>0).mean())
            self.assertAlmostEqual(np.mean(baseline),r.loc[name,'Reference'])


if __name__=='__main__':
    unittest.main(argv=sys.argv[:1])

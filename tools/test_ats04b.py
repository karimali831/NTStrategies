"""Run python tools/test_ats04b.py ats01 ats04a ats04b."""
import sys,unittest
from pathlib import Path
import numpy as np
import pandas as pd
from ats04b import gates,history,cohorts,RULES
from ats02 import load

roots=list(map(Path,sys.argv[1:]))


class Thresholds(unittest.TestCase):
    def test_boundary(self):
        x=pd.DataFrame(dict(Minute=[630,631,630],Share=[.69,.69,.70],ON=[50]*3,PM=[34.5,34.5,35],
            Percentile=[.70]*3,Median20=[30]*3,ATR20=[62.5]*3,Range=[7.5]*3,Qualified=[False,True,True]))
        for name in RULES:
            self.assertEqual(gates(x)[name].tolist(),[False,True,True])


@unittest.skipUnless(len(roots)==3,'needs extracts')
class Study(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        a,b,c=roots
        _,cls.f,cls.m=load(a)
        cls.days=pd.read_csv(b/'calendar.csv')
        cls.d=pd.read_csv(c/'dates.csv')
        cls.x=pd.read_csv(c/'events.csv')
        cls.s=cohorts(cls.x)
        cls.r=pd.read_csv(c/'score.csv')
        cls.inf=pd.read_csv(c/'inference.csv').set_index('Sample')

    def test_history(self):
        prior=self.days[self.days.Use]
        for i,a in enumerate(self.d.itertuples()):
            g=prior.iloc[i:i+20]
            self.assertLess(g.Date.max(),a.Date)
            self.assertEqual(g.ON.median(),a.Median20)
            self.assertEqual((g.ON<=a.ON).mean(),a.Percentile)
        # Future regular-session prices cannot affect earlier ATR or rank.
        new=self.m.copy()
        new[self.d.i.iloc[50]:,:,:4]+=1000
        d=history(self.days,self.f,new)
        np.testing.assert_allclose(d.ATR20[:51],self.d.ATR20[:51])
        np.testing.assert_allclose(d.Percentile[:51],self.d.Percentile[:51])

    def test_baseline(self):
        old=pd.read_csv(roots[1]/'paths.csv')
        for k,v in [('Fixed','FirstQualified'),('FixedRepeat','Reentry')]:
            a=old[(old.Sample==v)&old.Date.isin(self.d.Date)]
            for key in ['Date','Minute','P60']:
                self.assertEqual(self.s[k][key].tolist(),a[key].tolist())

    def test_expiry(self):
        r=self.r.query("Scope=='Expiry' and Size=='ES'")
        for name,g in self.s.items():
            a=r[r.Sample==name]
            self.assertEqual(len(a),13)
            self.assertEqual(a.N.sum(),len(g))
            self.assertEqual(a.Net.sum(),(g.P60*50-30).sum())
            if name.endswith('Repeat'):
                self.assertTrue((g.groupby('Date').Minute.diff().dropna()>=60).all())

    def test_reference(self):
        for k in RULES:
            hits=[]
            for a in self.s[k].itertuples():
                j=a.Minute-570
                i=self.d[self.d.Contract==a.Contract].i
                hits.append(np.mean(self.m[i,j+59,3]>self.m[i,j,0]))
            self.assertAlmostEqual(self.inf.at[k,'Clock'],np.mean(hits))
        self.assertEqual(self.inf.at['ShareOnlyAdded','N'],0)
        self.assertTrue(np.isnan(self.inf.at['ShareOnlyAdded','Lower']))

    def test_attribution(self):
        t=pd.read_csv(roots[2]/'shared.csv')
        p=self.r.query("Scope=='Total' and Size=='ES'").set_index('Sample').Net
        for k in RULES[1:]:
            self.assertEqual(p[k],p.Fixed+p[k+'Added']-p[k+'Lost']+t[t.Rule==k].ChangeES.sum())

    def test_pairs(self):
        p=pd.read_csv(roots[2]/'pairs.csv')
        x=self.x.set_index('ID')
        self.assertEqual(len(p),len(self.s['Fixed']))
        self.assertFalse(p.ControlDate.isin(p.CaseDate).any())
        self.assertTrue((p.ClockGap<=30).all())
        self.assertEqual(x.loc[p.Case].Contract.tolist(),x.loc[p.Control].Contract.tolist())

    def test_features(self):
        for a in self.x.itertuples():
            k=a.Minute-570
            j=k-1
            b=self.m[a.i]
            while j>0 and b[j-1,3]<=a.PDC:
                j-=1
            self.assertEqual(k-1-j,a.BelowMinutes)
            self.assertEqual(a.PDC-min(b[j:k,2]),a.Depth)
            self.assertEqual(b[k+59,3]-b[k,0],a.P60)


if __name__=='__main__':
    unittest.main(argv=sys.argv[:1])

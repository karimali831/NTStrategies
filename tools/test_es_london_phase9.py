import unittest
import pandas as pd
import numpy as np
from es_london_phase9 import features,predict,BASE


class Activity(unittest.TestCase):
    def test_cutoff(self):
        a=pd.DataFrame(dict(Open=[100]*15,Close=[100]*14+[101.0],High=104,Low=100,
                            Prints=[1]*15,Volume=3,AbsolutePathPoints=1))
        self.assertEqual(features(a)['Stall'],1)
        self.assertEqual(features(a)['Event'],0)
        a.loc[14,'Prints']=2
        self.assertEqual(features(a)['Event'],1)
        a.loc[14,'Close']=101.25
        self.assertEqual(features(a)['Event'],0)
        with self.assertRaises(ValueError):
            features(a.iloc[:14])

    def test_model_does_not_see_future(self):
        a=pd.DataFrame(np.arange(30).reshape(6,5),columns=BASE)
        a['Net']=np.arange(6)
        test=a.iloc[3:].copy()
        score=predict(a.iloc[:3],test,BASE)[0]
        test.loc[4:,:]=9999
        test['Net']=-500
        self.assertAlmostEqual(score,predict(a.iloc[:3],test,BASE)[0])

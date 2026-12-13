import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
import pandas as pd
import numpy as np
from es_london import signals,intervals
from es_london_ticks import scan,windows,parse


class London(unittest.TestCase):
    def test_dst(self):
        self.assertEqual(windows('2024-03-15'),[('London',240),('NY',570)])
        self.assertEqual(windows('2024-04-03')[0][1],180)

    def test_break(self):
        b = np.ones((120,5))*100
        b[14,3]=b[14,1]=101
        b[19,3]=101
        b[59,3]=99
        self.assertEqual(list(signals(b)),[('Drive',15,1),('Break',60,-1)])
        b[59,3]=100
        b[64,3]=99
        self.assertEqual(list(signals(b)),[('Drive',15,1)])

    def test_blocks(self):
        self.assertTrue((intervals(np.ones((51,3)))==1).all())

    def test_ticks(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'test.txt'
            path.write_text('20240520 070000 0000001;5300;5300;5300.25;7\n'
                            '20240520 070000 0000001;5301;5301;5301.25;3\n'
                            '20240520 090000 0000000;5302;5302;5302.25;5\n')
            m,s,a = scan(path,'ES 06-24','20240520','20240521',1)
            self.assertEqual(len(m),1)
            self.assertEqual((m[0]['Volume'],m[0]['Close'],s[0]['RepeatedTimes']),(10,5301,1))
            self.assertEqual(a['PlaceholderMatches'],3)
            self.assertFalse(s[0]['Complete'])
            path.write_text('20240520 070000 0000002;5300;4\n20240520 070000 0000001;5300;2\n')
            with self.assertRaises(ValueError):
                scan(path,'ES 06-24','20240520','20240521',1)

    def test_native(self):
        row = ['20240520 070000 0000001',5300,3]
        x = parse(pd.DataFrame([row]))
        self.assertEqual(x.ts.iloc[0].nanosecond,100)
        self.assertEqual(x.q.iloc[0],3)
        for v in [[5300.1,2],[5300,0],[5300,2.5]]:
            with self.assertRaises(ValueError):
                parse(pd.DataFrame([[row[0],*v]]))

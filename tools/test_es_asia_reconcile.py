from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import pandas as pd
from es_asia_reconcile import compare,TRADE,DAY,KEY


class Reconciliation(unittest.TestCase):
    def test_differences(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            f=root/'sessions.csv'
            a=pd.DataFrame([{**dict.fromkeys(TRADE+DAY,1),'Date':'2025-03-19','Contract':'ES 06-25',
                             'Status':'Trade','Entry':5685.75,'Reason':'Time'}])
            a[KEY+DAY].to_csv(root/'calendar.csv',index=False)
            a[KEY+TRADE].to_csv(root/'baseline_v1.csv',index=False)
            a.to_csv(f,index=False)
            self.assertTrue(compare(root,[f])[2].empty)
            with self.assertRaises(ValueError):
                compare(root,[f,f])
            a.loc[0,'Entry']+=.25
            a.to_csv(f,index=False)
            self.assertEqual(compare(root,[f])[2].Field.tolist(),['Entry'])
            a.loc[0,'Date']='2025-03-20'
            a.to_csv(f,index=False)
            self.assertEqual(set(compare(root,[f])[2].Field),{'Missing','OutsideReference'})

    def test_no_order_interface(self):
        folder=Path(__file__).resolve().parents[1]/'src/Strategies/NinjexEsAsiaHigh'
        files=list(folder.glob('*.cs'))
        self.assertEqual(len(files),2)
        for f in files:
            self.assertNotRegex(f.read_text(),r'Enter(Long|Short)|Exit(Long|Short)|SubmitOrder|Account\.|CreateOrder|AtmStrategy')

import tempfile
import unittest
from datetime import datetime,timedelta
from pathlib import Path
from zipfile import ZipFile

import pandas as pd
from ats01 import unique_only,utc
from ats_nq_minutes import pack


class Audit(unittest.TestCase):
    def test_time(self):
        self.assertEqual(list(utc(pd.Series(['2026-03-06 09:31','2026-03-09 09:31'])).dt.hour),[14,13])

    def test_conflict(self):
        df=pd.DataFrame(dict(key=[1,1,2,2],price=[5,5,5,6]))
        kept,bad=unique_only(df,['key'],['price'])
        self.assertEqual(list(kept.key),[1])
        self.assertEqual(list(bad.key),[2])

    def test_pack(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            src=root/'NQ 06-26.Last.txt'
            dest=root/'ATS-NQ-minutes.zip'
            for broken in ['20260316 133100;1;2','20260316 133100;1;2;1;1;1\n'*2,
                           '20260316 133100;1;2;1;1.12;1']:
                src.write_text(broken)
                with self.assertRaises(ValueError):
                    pack(root)
                self.assertFalse(dest.exists())
            src.write_text(''.join((datetime(2026,3,16,7,1)+timedelta(minutes=i)).strftime(
                '%Y%m%d %H%M%S;1;2;1;1;1\n') for i in range(780)))
            pack(root)
            with ZipFile(dest) as z:
                self.assertIn(b'NQ 06-26,2026-03-16,390,390,',z.read('coverage.csv'))
            with self.assertRaises(FileExistsError):
                pack(root)


if __name__=='__main__':
    unittest.main()

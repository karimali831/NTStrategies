"""Synthetic fixtures only. The private v1 replay is a separate regression."""
import csv
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from datetime import datetime,timedelta
import structural_lab as lab


class StructuralLab(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root=Path(td.name)
        self.b={m:(400,404,396,400) for m in range(-355,181,5)}
        self.b.update({m:(400,404,396,400) for m in range(181,961)})

    def test_close_only_and_reservation(self):
        self.b[571]=(400,408,396,407)
        self.b[221]=(400,600,396,400)
        self.b[590]=(400,405,398,404)
        self.b[635]=(400,405,398,404)
        self.b[651]=(400,405,398,404)
        self.assertEqual(list(lab.signals(self.b,180,400)),[(575,'Asia high',1),(651,'Prior close',1)])

    def test_short(self):
        for i in range(571,586):
            self.b[i]=(410,415,409,414)
        self.assertEqual(list(lab.signals(self.b,180,400)),[(585,'OFF_F',-1)])
        self.b[575]=(410,415,398,401)
        self.assertEqual(list(lab.signals(self.b,180,400)),[(575,'AH_F',-1)])

    def test_rth_input(self):
        f=self.root/'rth.csv'
        with f.open('w',newline='') as out:
            w=csv.writer(out)
            w.writerow('Date Contract Minute Open High Low Close Setup'.split())
            for i in range(571,961):
                w.writerow(['2026-09-15','ES 12-26',i,100,101,99,100,'Prior close' if i==580 else ''])
            w.writerow(['2026-09-16','ES 12-26',571,100,101,99,100,''])
        x=lab.build([f],[])
        self.assertEqual(len(x['skipped']),1)
        self.assertEqual(x['days'][0]['signals'][0]['atr'],2)
        self.assertRaises(ValueError,lab.build,[f,f],[])
        self.assertNotIn('/*ENGINE*/',lab.render(x))

    def test_utc_last_pair_and_missing_minute(self):
        try:
            lab.ZoneInfo('America/New_York')
            lab.ZoneInfo('Europe/London')
        except lab.ZoneInfoNotFoundError:
            self.skipTest('Install tzdata to check UTC conversion')
        es=self.root/'ES 12-26.Last.txt'
        mes=self.root/'MES 12-26.Last.txt'
        midnight=datetime(2026,10,27,4)
        def tick(m,p):
            return (midnight+timedelta(minutes=m)).strftime('%Y%m%d %H%M%S')+f' 0000000;{p};99;102;1\n'
        es.write_text(tick(-482,100)+''.join(tick(j,101 if j==572 else 100) for j in range(-360,960)))
        mes.write_text(''.join(tick(j,102) for j in range(570,959)))
        self.assertRaises(ValueError,lab.build,[es],[mes])
        with mes.open('a') as f:
            f.write(tick(959,102))
        x=lab.build([es],[mes])
        self.assertTrue(x['micro'])
        self.assertEqual(x['days'][0]['signals'][0]['ticks'],[[408]]*60)

    @unittest.skipUnless(shutil.which('node'),'Node needed for browser engine regression')
    def test_js(self):
        subprocess.run(['node',str(Path(__file__).with_suffix('.js'))],check=True)


if __name__=='__main__':
    unittest.main()

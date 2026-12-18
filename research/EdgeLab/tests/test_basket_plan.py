import json
from datetime import datetime, timedelta
from pathlib import Path
import unittest
from zoneinfo import ZoneInfo


class BasketPlanTests(unittest.TestCase):
    def test_training_windows(self):
        path=Path(__file__).resolve().parents[1]/"plans"/"es-discovery-basket.json"
        plan=json.loads(path.read_text(encoding="utf-8"))
        rows=plan["sources"]
        self.assertEqual([r["contract"] for r in rows],["ES 12-23","ES 03-24","ES 06-24","ES 09-24","ES 12-24","ES 03-25","ES 06-25","ES 09-25"])
        ny=ZoneInfo("America/New_York")
        prev=None
        for r in rows:
            start=datetime.fromisoformat(r["start_utc"]).astimezone(ny)
            end=datetime.fromisoformat(r["end_utc"]).astimezone(ny)
            self.assertEqual((start.weekday(),start.hour,start.minute),(6,18,0))
            self.assertEqual(r["file"],r["contract"]+".Last.txt")
            self.assertLess(start,end)
            if prev:
                self.assertLess(prev,start)
                self.assertEqual(start-prev,timedelta(days=2,hours=1))
            if r is not rows[-1]:
                self.assertEqual((end.weekday(),end.hour,end.minute),(4,17,0))
                m,y=map(int,r["contract"].split()[1].split("-"))
                first=datetime(2000+y,m,1,tzinfo=ny)
                third_friday=first+timedelta(days=(4-first.weekday())%7+14)
                self.assertEqual(end.date(),(third_friday-timedelta(days=7)).date())
            prev=end
        self.assertEqual(end.isoformat(),"2025-09-01T00:00:00-04:00")

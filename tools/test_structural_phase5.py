"""Synthetic tests. No historical files or order platform required."""
import unittest
from datetime import date, timedelta

from structural_phase5 import (Day, Signal, execute, extra, queue, signals,
                               universe, exploratory, uncertainty, monthly, PLANS)

START = date(2025,2,3)


def market(high=400, opening=412, width=150):
    # Values are synthetic integer ticks. The first NY minute opens above Asia.
    b = {k:(high-8,high,high-12,high-8) for k in range(-355,181,5)}
    b.update({k:(opening,)*4 for k in range(181,961)})
    b[181] = (high-8,opening,opening-width,opening)
    return Day(START,'Test',180,high,b,{k:2 for k in range(571,961)},False,[],999,width < 200)


def flat():
    d=market()
    d.b.update({i:(400,)*4 for i in range(571,961)})
    return d


SELL=Signal(585,'OFF_F',-1)
BUY=Signal(600,'NY_D',1)


class MarketTests(unittest.TestCase):
    def test_grid(self):
        self.assertEqual(len(set(universe()+exploratory())),155)

    def test_open_conditions(self):
        for width,hit in ((199,True),(200,False)):
            d=market(width=width)
            d.b[585]=(412,415,412,414)
            d.events=signals(d)
            self.assertEqual(queue(d,'ShortS'),[SELL] if hit else [])
        d=market(opening=400)
        self.assertNotIn('OFF_F',[e.setup for e in signals(d)])

    def test_first_touch_is_consumed(self):
        d=market()
        d.b[575]=(412,412,397,405)
        d.b[580]=(412,412,390,397)
        d.events=signals(d)
        self.assertEqual(queue(d,'ShortA'),[])
        d.b[575]=(412,412,397,400)
        d.events=signals(d)
        self.assertEqual(queue(d,'ShortA'),[Signal(580,'AH_F',-1)])

    def test_future_noise_does_not_change_first_order(self):
        d=market()
        d.b[575]=(412,412,397,399)
        d.events=signals(d)
        self.assertEqual(queue(d,'ShortSA')[0].minute,575)
        d.b.update({k:(501,505,402,502) for k in range(576,961)})
        d.events=signals(d)
        self.assertEqual(queue(d,'ShortSA')[0],Signal(575,'AH_F',-1))

    def test_no_favourable_lookahead(self):
        d=flat()
        d.events=[SELL,Signal(600,'WEAK',-1)]
        d.first=585
        self.assertFalse(extra(d,'ShortSAW.B18'))
        d.first=586
        self.assertFalse(extra(d,'ShortSAW.B18',delay=1))
        t=extra(d,'ShortSAW.B18')
        self.assertEqual(len(t),1)
        self.assertEqual((t[0].trade.Reason,t[0].trade.End),('Yield',586))

    def test_baseline_open_only(self):
        d=flat()
        d.first=590
        d.b[591]=(402,500,100,370)
        t=execute(d,SELL,PLANS['B18']).trade
        self.assertEqual((t.Reason,t.Exit,t.Net,t.Low),('Yield',100.5,-26,-10))

    def test_one_tick_beyond_limit(self):
        d=flat()
        d.b[586]=(400,401,328,400)
        self.assertEqual(execute(d,SELL,PLANS['B18']).trade.Reason,'Time')
        d.b[586]=(400,401,327,400)
        t=execute(d,SELL,PLANS['B18']).trade
        self.assertEqual((t.Reason,t.Net,t.High,t.Low),('Target',344,360,-5))
        self.assertEqual(execute(d,SELL,PLANS['B18'],stress=1).trade.Net,334)

    def test_stop_first_and_gap(self):
        d=flat()
        d.b[586]=(400,448,327,400)
        s=execute(d,SELL,PLANS['B18'])
        self.assertTrue(s.tie)
        self.assertEqual((s.trade.Reason,s.trade.Net),('Stop',-256))
        self.assertEqual(execute(d,SELL,PLANS['B18'],target_first=True).trade.Net,344)
        d=flat()
        d.b[587]=(460,465,450,455)
        t=execute(d,SELL,PLANS['B18']).trade
        self.assertTrue(t.Gap)
        self.assertEqual(t.Net,-316)

    def test_long_and_short(self):
        d=flat()
        d.b[601]=(400,480,399,420)
        self.assertEqual(execute(d,BUY,PLANS['B18']).trade.Net,344)
        d.b[601]=(400,408,340,390)
        self.assertEqual(execute(d,BUY,PLANS['B18']).trade.Net,-256)

    def test_pre_open_and_deadline(self):
        d=flat()
        a=execute(d,Signal(555,'PRE_P',-1),PLANS['B18'])
        self.assertEqual(a.trade.End,565)
        b=execute(d,Signal(900,'END_L',1),PLANS['T55'])
        self.assertEqual(b.trade.End,955)

    def test_repeat_locks(self):
        d=flat()
        d.events=[Signal(t,'VW_P',1) for t in (600,603,620,640)]
        f=extra(d,'Repeat.S4')
        self.assertEqual([e.minute for e in f],[600,620])
        d.b[601]=(400,430,400,400)
        d.b[621]=(400,430,400,400)
        self.assertEqual(len(extra(d,'Repeat.S6')),1)

    def test_block_bounds(self):
        r=uncertainty([[0]*50,[1]*50],repeats=10)
        self.assertEqual(r[1]['FamilyLow'],50)

    def test_fixed_windows(self):
        cal=[START+timedelta(days=j) for j in range(365)]
        net={d:(500,0,True) for d in cal}
        r=monthly(cal,net,START,0)
        self.assertTrue(r['Each'])
        self.assertEqual((r['Status'],r['Cash']),('five',5004))
        self.assertEqual(r['Dates'].split('|')[0],str(cal[60]))
        net[cal[0]]=(-4500,-4500,True)
        self.assertEqual(monthly(cal,net,START,2000)['Status'],'breach')


if __name__=='__main__':
    unittest.main()

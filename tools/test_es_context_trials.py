import unittest
from es_context_trials import metrics, race, schedule, signals


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.tape = [(100,101,99,100,10)]*390

    def test_ambiguous_and_mirror(self):
        for direction, bar in [(1,(100,111,94,102,10)),(-1,(100,106,89,98,10))]:
            self.tape[15] = bar
            t = race(self.tape,15,direction,5)
            self.assertTrue(t["Ambiguous"])
            self.assertEqual((t["Gross"],t["End"],t["WithinDD"]),(-250,16,750))
            self.assertEqual(race(self.tape,15,direction,5,True)["Gross"],500)

    def test_touch_no_fill_and_time(self):
        self.tape[5] = (100,110,100,109,1)
        self.tape[64] = (100,101,99,101,1)
        self.tape[65] = (100,140,75,101,1)
        t = race(self.tape,5,1,5)
        self.assertEqual((t["Gross"],t["Reason"],t["Peak"]),(50,"Time",500))

    def test_open_gap_precedes_extremes(self):
        self.tape[6] = (92,115,90,110,10)
        t = race(self.tape,5,1,5)
        self.assertEqual((t["Gross"],t["Reason"],t["Peak"]),(-400,"GapStop",50))

    def test_priority_occupancy_and_cap(self):
        e = [(i,"Drive",1,"Base") for i in [2,3,14,26,28]]
        fills = schedule(e,self.tape,"Base.Pool",5)
        self.assertEqual([t["Start"] for t in fills],[15,75,135])
        self.tape[15] = self.tape[20] = (100,111,100,101,10)
        self.assertEqual(len(schedule(e,self.tape,"Base.Pool",5)),2)

    def test_stitched_peak_and_empty(self):
        self.assertEqual(metrics([])["DD"],0)
        self.tape[0] = (100,109,99,101,5)
        self.tape[60] = (100,101,95,96,5)
        seq = [dict(Date=str(i),**race(self.tape,i,1,5)) for i in (0,60)]
        self.assertEqual(metrics(seq)["DD"],760)


class CausalTests(unittest.TestCase):
    def setUp(self):
        self.bars = [dict(Open=100,High=101,Low=99,Close=100,EMA21=100,
                          EMA9=100,EMA21_15m=100,previous15=100,OR15H=101,VWAP=100)
                     for i in range(78)]

    def test_drive_needs_later_confirmation(self):
        self.bars[2].update(High=105,Close=105)
        self.bars[3].update(Open=105,High=106,Low=103,Close=105)
        self.bars[4].update(Open=105,High=108,Low=104,Close=107)
        actual = signals(self.bars,{},{"Drive":(2,1)})
        self.assertEqual(actual,[(2,"Drive",1,"Base"),(4,"Drive",1,"Confirmed")])
        self.bars[3]["Low"] = 101
        self.assertEqual(len(signals(self.bars,{},{"Drive":(2,1)})),1)

    def test_or_needs_two_closes(self):
        self.bars[3]["Close"] = self.bars[4]["Close"] = 102
        event = {"OR15Break":(3,1)}
        state = {"PMRangeRank20":"0.25"}
        self.assertEqual(signals(self.bars,state,event)[1][0],4)
        self.bars[4]["Close"] = 100
        self.assertEqual(len(signals(self.bars,state,event)),1)

    def test_skip_two_sided_and_late_confirmation(self):
        self.assertEqual(signals(self.bars,{},{"FailedPMH":(4,-1),"FailedPML":(4,1)}),[])
        self.bars[36]["Close"] = 120
        self.assertEqual(len(signals(self.bars,{},{"FailedPML":(35,1)})),1)

    def test_second_touch_needs_separation(self):
        for b in self.bars[:4]:
            b.update(EMA9=101,EMA21_15m=101,Close=101)
        self.assertEqual(len(signals(self.bars,{},{})),1)
        self.bars[2]["Low"] = 100.25
        self.assertEqual(signals(self.bars,{},{})[-1],(3,"Trend",1,"Confirmed"))

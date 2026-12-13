import unittest
from datetime import date, datetime, time
from es_behaviour import (day_data, first_return, prior_levels, prior_globex,
                          period_ends, rank, split)


class BehaviourTests(unittest.TestCase):
    def setUp(self):
        self.day = date(2024, 3, 15)
        times = period_ends(prior_globex(self.day), datetime.combine(self.day, time(16)), 5)
        self.bars = [(t, (100, 101, 99, 100, 100)) for t in times]

    def test_availability(self):
        _, features, events, _, label = day_data(self.day, 'ES 06-24', self.bars, {}, [])
        self.assertEqual(len(features), 264)
        self.assertNotIn('PMH', features[-80])
        self.assertEqual(features[-79]['PMH'], 101)
        self.assertNotIn('OR15H', features[-77])
        self.assertEqual(features[-76]['OR15H'], 101)
        self.assertFalse(events)
        self.assertEqual(label['Observations'], 0)
        self.assertEqual(len(split(self.bars, self.day)[0]), 120)

    def test_future_mutation(self):
        self.bars[-76] = (self.bars[-76][0], (100, 105, 100, 105, 20))
        before = day_data(self.day, 'ES 06-24', self.bars, {}, [])
        self.bars[-75] = (self.bars[-75][0], (104, 999, 98, 105, 9999))
        after = day_data(self.day, 'ES 06-24', self.bars, {}, [])
        self.assertEqual(before[0], after[0])
        self.assertEqual(before[1][:-75], after[1][:-75])
        self.assertEqual(before[2][0], after[2][0])
        self.assertEqual(before[2][0]['Event'], 'Drive')
        self.assertNotEqual(before[3][0], after[3][0])

    def test_sweep_expiry(self):
        outside = (None, (100, 102, 100, 102, 1))
        inside = (None, (102, 102, 99, 100, 1))
        self.assertEqual(first_return([outside, inside], 101, 1), 1)
        self.assertIsNone(first_return([outside]*3+[inside], 101, 1))
        self.assertEqual(first_return([(None,(100,100,98,100,1))], 99, -1), 0)

    def test_history_and_gap(self):
        self.assertIsNone(rank(10, [2]*19))
        self.assertEqual(rank(10, [99]+[2]*20), 1)
        self.assertFalse(prior_levels((date(2024, 3, 13), {}), self.day))

import unittest
import numpy as np
from es_overnight_levels import describe,outcome


class Overnight(unittest.TestCase):
    def setUp(self):
        self.b=np.tile([100.,101.,99.,100.,1],(390,1))

    def test_no_approach(self):
        self.assertEqual(describe(self.b,110,90)[0]['State'],'Neither')

    def test_sequence(self):
        self.b[0,1]=109
        self.b[4,3]=108
        self.b[4,1]=108
        self.b[14,2:4]=[88,89]
        r,tr=describe(self.b,110,90)
        self.assertEqual(r['State'],'Near')
        self.assertFalse(r['HitH'])
        self.assertEqual(r['FarCloseET'],585)
        self.assertIn(('FarBreak',15,-1),tr)
        self.assertIn(('Near',5,-1),tr)
        self.assertEqual(outcome(self.b,15,-1)['Net'],-30)

    def test_close_required(self):
        self.b[0,1]=110.25
        self.b[60,2]=88
        r,tr=describe(self.b,110,90)
        self.assertEqual(r['State'],'Reject')
        self.assertTrue(r['FarAfter'])
        self.assertFalse(r['FarClose'])

    def test_exclusions(self):
        self.b[0,1:3]=[111,89]
        self.assertEqual(describe(self.b,110,90)[0]['State'],'BothZones')
        self.b[0,0]=111
        self.assertEqual(describe(self.b,110,90)[0]['State'],'OpenOutside')

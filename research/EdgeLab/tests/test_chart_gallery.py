import sys
from pathlib import Path
import tempfile
import unittest
from importlib.util import find_spec
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from chart_gallery import bars,impulse_examples,pick,stable_key,render,MINUTE,SECOND

class GalleryTests(unittest.TestCase):
    def test_half_open_and_missing(self):
        ts=np.array([0,MINUTE-1,MINUTE,3*MINUTE],dtype=np.int64)
        px=np.array([100,104,96,108])
        grid,b=bars(ts,px,np.array([2,3,4,5]),0,4*MINUTE,MINUTE)
        np.testing.assert_allclose(b[0],[25,26,25,26,5])
        self.assertTrue(np.isnan(b[2]).all())
        self.assertEqual(b[1,3],24)

    def test_impulse_classes(self):
        g=np.arange(1380,dtype=np.int64)*MINUTE
        b=np.ones((1380,5))*100
        b[945:961,3]=np.arange(16)+100
        b[961:971,3]=np.linspace(114,100,10)
        r=impulse_examples(g,b,0)
        self.assertTrue(any(x["kind"]=="impulse_reversal" for x in r))
        b[961:971,3]=np.linspace(116,130,10)
        r=impulse_examples(g,b,0)
        self.assertTrue(any(x["kind"]=="impulse_continuation" for x in r))

    def test_selection_ties(self):
        a={"score":30,"anchor_ns":5}
        b={"score":30,"anchor_ns":4}
        self.assertIs(pick(a,b),b)
        self.assertEqual(stable_key("ES","day"),stable_key("ES","day"))

    @unittest.skipUnless(find_spec("matplotlib"),"optional chart dependency not installed")
    def test_render_png(self):
        ts=np.arange(1380,dtype=np.int64)*MINUTE
        px=np.arange(len(ts),dtype=np.int32)+20000
        vol=np.ones(len(ts),dtype=np.int64)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"chart.png"
            render({"contract":"ES test","session":"2024-05-20","kind":"session"},
                ts,px,vol,0,1380*MINUTE,p)
            self.assertEqual(p.read_bytes()[:8],b"\x89PNG\r\n\x1a\n")

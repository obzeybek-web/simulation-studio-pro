"""Optional engines run against an enumeration with no commercial dependency."""
import unittest
import sys
from pathlib import Path
from importlib.util import find_spec
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import solvers, optimize

class Solvers(unittest.TestCase):
    def setUp(self):
        self.v = optimize.oku()

    def test_boundaries(self):
        for key in ("cp-sat", "highs"):
            self.assertEqual(solvers.solve(dict(self.v,sure_ms=0),key)["durum"],"kesildi")
        with self.assertRaises(ValueError):
            solvers.solve(self.v,"other")
        with patch.object(solvers,"_highs",return_value=("uygunsuz",None)):
            with self.assertRaises(ValueError):
                solvers.solve(self.v,"highs")
        with patch.object(solvers,"_cpsat",return_value=("optimum",[1.0]*324)):
            with self.assertRaises(ValueError):
                solvers.solve(self.v,"cp-sat")

    def run_examples(self, key):
        for changes, target in [({},37),({"butce_tl":36},None),({"talep":[48,24]},67),
                                ({"talep":[500,500]},None),({"talep":[1,1]},25)]:
            v=dict(self.v,**changes)
            ans=solvers.solve(v,key)
            self.assertIs(ans["kanit"],True)
            self.assertEqual(ans["gider_tl"],target)
            self.assertEqual(ans["alt_tl"],target)
            e=optimize.plan(v)["cevaplar"]["194"]["secim"]
            self.assertEqual(ans["karar"],e and e["karar"])

    @unittest.skipUnless(find_spec('ortools'),"İsteğe bağlı ortools eksik")
    def test_cpsat(self):
        self.run_examples("cp-sat")

    @unittest.skipUnless(find_spec('highspy'),"İsteğe bağlı highspy eksik")
    def test_highs(self):
        self.run_examples("highs")

if __name__=='__main__':
    unittest.main()

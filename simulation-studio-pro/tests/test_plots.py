import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import plots


class PlotTests(unittest.TestCase):
    def test_each_source(self):
        samples = json.loads(json.dumps(plots.bundle(), allow_nan=False))
        self.assertEqual(len(samples), 17)
        for key, spec in samples.items():
            with self.subTest(key=key):
                self.assertTrue(plots.validate(key,spec))
                self.assertTrue(all(len(row)==len(spec["cols"]) for row in spec["rows"]))
                self.assertEqual(json.loads(spec["source"]),[key,spec["title"],spec["cols"],spec["rows"],spec["note"]])
                for bad in [None, -9000, float("nan"), True]:
                    broken = deepcopy(spec)
                    broken["rows"][0][1] = bad
                    with self.assertRaises(ValueError):
                        plots.validate(key,broken)
                broken = deepcopy(spec)
                broken["rows"].append(broken["rows"][0])
                with self.assertRaises(ValueError):
                    plots.validate(key,broken)
        with self.assertRaises(ValueError):
            plots.validate("149.4",{})

    def test_controls(self):
        samples = plots.bundle()
        def rows(k):
            return samples[f"149.{k}"]["rows"]
        self.assertEqual(samples["129"]["rows"][0][4], -14)
        self.assertEqual(samples["129"]["rows"][5][3], -500)
        self.assertEqual(sum(r[2] for r in rows(1)[:2]),sum(r[2] for r in rows(1)[2:]))
        for k in [2,3]:
            self.assertEqual([sum(r[2] for r in rows(k) if r[0]==g) for g in "AB"],[60,40])
        self.assertEqual(sum(r[1] for r in rows(6)[:-1]), rows(6)[-1][1])
        self.assertEqual(rows(9)[2][4], rows(9)[1][4])
        self.assertTrue(all(r==sorted(r) for r in rows(14)))
        self.assertEqual([r[0] for r in rows(17) if r[2]=="Sınır"],[3,4,6,9])


if __name__=="__main__":
    unittest.main()

"""Sınırlı sayım, ortak gecikme ve tek eşlemeli teyit. Yalnız sentetik veri."""
import sys
import unittest
from pathlib import Path
from random import Random
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import engine
import reader


def example(name):
    return reader.read(ROOT / "examples" / (name + ".json"), allow=True)[0]


def model():
    return dict(schema=1, title="Örnek", source="sentetik", kind="general",
                origin="2027-01-31T00:00Z", cutoff=0,
                resources=[dict(id=k, ready=at, latest=last, known=0, transfer=0, row=i)
                           for i, (k, at, last) in enumerate([("A", 10, 12), ("B", 1, 2)], 1)],
                tasks=[dict(id="İş", at=10, duration=1, eligible=["A"], known=0, row=3)])


class Design(unittest.TestCase):
    def test_six_distinct_worlds(self):
        with patch.object(engine, "_events", wraps=engine._events) as calls:
            out = engine.run(model(), trials=6, shift=1, design={})
        s = out["stats"]
        self.assertTrue(s["exact"])
        self.assertEqual(s["evaluations"], calls.call_count)
        worlds = [tuple(c.args[1].values()) for c in calls.call_args_list[:6]]
        self.assertEqual(worlds, [(10, 1), (12, 2), (10, 2), (11, 1), (11, 2), (12, 1)])
        self.assertEqual(s["mean_gain"], 2/6)
        self.assertEqual(s["sample_gain"], .5)
        self.assertEqual(s["sensitivity"], 2/6 - .5)
        self.assertEqual(out, engine.run(model(), trials=6, shift=1, design={}))
        self.assertFalse(engine.run(model(), trials=5, design={})["stats"]["exact"])

    def test_fixed_and_legacy(self):
        m = model()
        for r in m["resources"]:
            r["latest"] = r["ready"]
        s = engine.run(m, design={})["stats"]
        self.assertTrue(s["exact"])
        self.assertEqual((s["trials"], s["evaluations"]), (1, 3))
        self.assertIsNone(s["daily"][0]["base"]["late"])
        self.assertIsNone(s["sample_gain"])
        old = engine.run(m, design=None)["stats"]
        self.assertEqual(old["trials"], 100)
        self.assertNotIn("exact", old)
        self.assertEqual(engine.run(example("depot")), engine.run(example("depot"), design={}))

    def test_month_and_late_trace(self):
        m = example("ay")
        old = engine.run(m)
        out = engine.run(m, design={})
        for key in ("records", "daily", "selected", "evaluations"):
            self.assertEqual(out["stats"][key], old["stats"][key])
        for key in ("scenarios", "late_scenarios", "late_diff", "first_diff"):
            self.assertEqual(out[key], old[key])
        self.assertEqual(out["stats"]["evaluations"], 700)

    def test_grid_and_common(self):
        opts = dict(grid=[0, 1, 2], common=1, loss=25, budget=180, holdout=.25)
        with patch.object(engine, "_events", wraps=engine._events) as calls:
            out = engine.run(model(), "C", trials=100, design=opts)
        s = out["stats"]
        self.assertEqual(s["chosen_index"], 3)
        self.assertEqual((s["selected"], s["shift"]), ("A", 2))
        self.assertEqual(s["runner_up"]["shift"], 1)
        self.assertEqual(len(s["candidates"]), 7)
        self.assertEqual(s["candidates"][0]["mean_loss"], 25 * s["mean_gain"])
        self.assertEqual(out["late_diff"]["policy"], "A")
        self.assertEqual(s["stress"], dict(delay=1, early=[1, 0], late=[1, 1]))
        c = s["confirmation"]
        self.assertNotEqual(c["seed"], s["seed"])
        self.assertEqual(s["evaluations"], 7*s["trials"] + 2*c["trials"] + 4)
        self.assertEqual(calls.call_count, s["evaluations"])
        self.assertLessEqual(s["evaluations"], 180)
        rng = Random(c["seed"])
        for row in c["records"]:
            self.assertEqual(row, [int(rng.randint(10, 12) > 10), 0])
            rng.randint(1, 2)
        clean = engine.run(model(), "C", design=dict(opts, common=0, budget=176))["stats"]
        self.assertEqual(clean["records"], s["records"])
        self.assertEqual(clean["confirmation"], c)
        self.assertIsNone(clean["stress"])

    def test_budget_and_legacy_rounding(self):
        legacy = engine.run(model(), "C", target="A", trials=58)["stats"]
        self.assertEqual(legacy["confirmation"]["trials"], 14)
        for opts in ({}, dict(common=1), dict(budget=20, common=1, holdout=.5)):
            s = engine.run(model(), "C", target="A", trials=20000, design=opts)["stats"]
            self.assertEqual(s["evaluations"], opts.get("budget", 20000))
        with self.assertRaisesRegex(ValueError, "Bütçe"):
            engine.run(example("ay"), "C", design=dict(grid=[0, 1, 2], budget=20))

    def test_validation(self):
        for opts in ([], {"xyz": 1}, dict(holdout=True), dict(holdout=float("nan")),
                     dict(grid=[]), dict(grid=[2, 2]), dict(grid=[1, 2, 3, 4, 5, 6]),
                     dict(grid=[False]), dict(grid=[[]]), dict(grid=[100001]), dict(loss=0),
                     dict(common=1.0), dict(common=-1), dict(budget=20001), dict(budget=19)):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                engine.run(model(), "C", design=opts)
        with self.assertRaises(ValueError):
            engine.run(model(), "B", design=dict(grid=[1]))


if __name__ == "__main__":
    unittest.main()

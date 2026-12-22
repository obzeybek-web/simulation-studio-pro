"""Motorun sayısal ve davranışsal kontrolleri. python -B -m unittest discover -s tests"""

import copy
import itertools
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import engine


def resource(key, at=590):
    return dict(id=key, ready=at, latest=at, transfer=0, known=540, row=2)


def task(key, eligible, at=600):
    return dict(id=key, at=at, duration=30, eligible=list(eligible), known=540, row=4)


def case():
    return dict(schema=1, title="Örnek", kind="rail", source="sentetik",
                origin="2026-01-01T00:00:00+03:00", cutoff=540,
                resources=[resource("A"), resource("B", 605), resource("C")],
                tasks=[task("G1", "A"), task("G2", "BC")], reserve=None)


def count(events):
    return sum(e["resource"] is None for e in events)


class TestEngine(unittest.TestCase):
    def test_p0(self):
        model = case()
        late_a = dict(A=605, B=590, C=590)
        self.assertEqual(count(engine.simulate(model, dict(A=590, B=605, C=590))), 0)
        self.assertEqual(count(engine.simulate(model, late_a)), 1)
        model["tasks"][0]["eligible"].append("B")
        self.assertEqual(count(engine.simulate(model, late_a)), 0)

    def test_all_three_by_three_graphs(self):
        model = case()
        choices = ["A", "B", "C", "AB", "AC", "BC", "ABC"]
        for graph in itertools.product(choices, repeat=3):
            model["tasks"] = [task(str(i), c) for i, c in enumerate(graph)]
            oracle = max(len(set(selection)) for selection in itertools.product(*graph))
            actual = engine.simulate(model, dict.fromkeys("ABC", 600))
            self.assertEqual(3-count(actual), oracle, graph)
            self.assertEqual(len({e["resource"] for e in actual if e["resource"]}), oracle)
            model["tasks"].reverse()
            model["resources"].reverse()
            for t in model["tasks"]:
                t["eligible"].reverse()
            self.assertEqual(actual, engine.simulate(model, dict.fromkeys("ABC", 600)))

    def test_transfer_twice(self):
        model = case()
        model["resources"][0]["transfer"] = 5
        model["tasks"] = [task("I", "A"), task("II", "A", 634), task("III", "A", 635)]
        timeline = engine.simulate(model, dict.fromkeys("ABC", 595))
        self.assertEqual([e["resource"] for e in timeline], ["A", None, "A"])
        self.assertEqual(timeline[0]["available_again"], 635)
        self.assertIsNone(engine.simulate(model, dict.fromkeys("ABC", 596))[0]["resource"])

    def test_no_bad_or_future_data(self):
        for group, bad in (("tasks", dict(known=541)), ("tasks", dict(eligible=["Z"])),
                           ("tasks", dict(at=539)), ("tasks", dict(duration=False)),
                           ("resources", dict(known=None)), ("resources", dict(transfer=-1)),
                           ("resources", dict(ready=None)), ("resources", dict(latest=580)),
                           ("resources", dict(inferred=True))):
            model = case()
            model[group][0].update(bad)
            with self.assertRaises(ValueError):
                engine.run(model)

    def test_fixed_policy_and_threshold(self):
        model = case()
        model["tasks"][1]["eligible"] = ["B"]
        for mode in "ABC":
            out = engine.run(model, mode, seed=0, trials=8)
            self.assertEqual([s["missed"] for s in out["scenarios"]], [1, 0])
            self.assertEqual(out["first_diff"], dict(at=600, task="G2", base=None, policy="B"))
            self.assertEqual(out["stats"]["recommendation"], "B")
            self.assertIsNone(engine.run(model, mode, trials=8, delta=1)["stats"]["recommendation"])
        self.assertEqual(out["stats"]["confirmation"]["interval"], [1, 1])
        self.assertEqual(engine.run(model, target="A")["scenarios"][1]["ready"]["A"], 580)

    def test_robustness_and_replay(self):
        model = case()
        model["resources"][0].update(latest=615, inferred=True)
        original = copy.deepcopy(model)
        out = engine.run(model, "C", trials=100)
        self.assertEqual(model, original)
        self.assertEqual(out, engine.run(model, "C", trials=100))
        self.assertEqual(out, json.loads(json.dumps(out, allow_nan=False)))
        self.assertEqual(out["counterexample"]["policy_missed"], 1)
        stats = out["stats"]
        self.assertNotEqual(stats["seed"], stats["confirmation"]["seed"])
        for i, summary in enumerate(stats["candidates"]):
            counts = [r[i] for r in stats["records"]]
            self.assertEqual(summary["mean_missed"], sum(counts)/100)
            self.assertEqual(summary["miss_rate"], sum(counts)/200)
            self.assertEqual(summary["any_rate"], sum(c > 0 for c in counts)/100)
        hold = stats["confirmation"]
        self.assertEqual(hold["mean_gain"], sum(a-b for a,b in hold["records"])/hold["trials"])

    def test_budget(self):
        model = case()
        model["resources"].extend(resource(str(i)) for i in range(20))
        b = engine.run(model, trials=200)["stats"]
        self.assertEqual(b["evaluations"], 2400)
        self.assertIsNone(b["confirmation"])
        c = engine.run(model, "C", trials=20000, target="B")["stats"]
        self.assertEqual(c["evaluations"], 20000)
        self.assertEqual(c["confirmation"]["trials"], 2000)
        for bad in (dict(trials=201), dict(seed=-1), dict(seconds=0), dict(mode="D")):
            with self.assertRaises(ValueError):
                engine.run(model, **bad)
        with patch.object(engine, "monotonic", side_effect=[0, 61]):
            with self.assertRaisesRegex(ValueError, "Süre"):
                engine.run(model)

    def test_s11(self):
        model = case()
        model.update(resources=[resource(k, 595) | dict(latest=605) for k in "AB"],
                     tasks=[task("G1", "AB")],
                     reserve=dict(task="G1", fee=8, loss=20, dual=True,
                                  worlds=[dict(A=595, B=605), dict(A=605, B=595)]))
        out = engine.run(model)
        s = out["stats"]
        self.assertEqual(s["mean_cost"], {"A": 10, "B": 10, "A+B": 8})
        self.assertEqual(s["threshold"], 10)
        self.assertEqual(s["worlds"][0]["cost"], {"A": 0, "B": 20, "A+B": 8})
        self.assertEqual(s["worlds"][1]["cost"], {"A": 20, "B": 0, "A+B": 8})
        self.assertEqual(out["counterexample"]["cost"]["A+B"], 28)
        with self.assertRaises(ValueError):
            engine.run(model, "C")
        model["reserve"]["dual"] = False
        self.assertNotIn("A+B", engine.run(model)["stats"]["mean_cost"])


if __name__ == "__main__":
    unittest.main()

"""Takvim ve giriş sözleşmesi. Yalnız bellek içi, sentetik modeller."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import engine
import reader


def resource(key, ready=0, latest=None, transfer=0):
    return dict(id=key, ready=ready, latest=ready if latest is None else latest,
                transfer=transfer, known=0, row=1)


def task(key, at, eligible="A", duration=1):
    return dict(id=key, at=at, duration=duration, eligible=list(eligible), known=0, row=1)


def case(resources, tasks):
    return dict(schema=1, title="Takvim", kind="general", source="sentetik",
                origin="2027-12-31T00:00:00+03:00", cutoff=0,
                resources=resources, tasks=tasks)


class InputTests(unittest.TestCase):
    def test_headings_only(self):
        def table(header):
            rows = [(1, header.split()), (2, ["RESOURCE", "Iıİi", "0", "", "", "", "0", "0"]),
                    (3, ["TASK", "İşI", "1", "", "5", "Iıİi", "", "0"])]
            return reader.table(rows, "2027-01-01T00:00Z", 0, "general")

        tr = table("TÜR KİMLİK ZAMAN SON SÜRE UYGUN GEÇİŞ BİLGİ")
        en = table("TYPE ID TIME LATEST DURATION ELIGIBLE TRANSFER KNOWN")
        self.assertEqual(tr, en)
        self.assertEqual(en["resources"][0]["id"], "Iıİi")
        self.assertEqual(en["tasks"][0]["eligible"], ["Iıİi"])
        self.assertEqual(en["tasks"][0]["id"], "İşI")
        for collision in ("ID", "KİMLİK", "id"):
            with self.assertRaisesRegex(ValueError, "BAŞLIK"):
                table(f"TYPE ID {collision} LATEST DURATION ELIGIBLE TRANSFER KNOWN")

    def test_negative_numbers_and_formulas_are_distinct(self):
        sources = [["kaynak", "A", "2", "5", "", "", "1", "0"],
                   ["görev", "X", "4", "", "2", "A", "", "0"]]
        for line, column, value, category in (
                (0, 6, "-1", "ARALIK"), (0, 2, "-1", "ARALIK"),
                (0, 3, "-1,5 saat", "ARALIK"), (1, 2, "-1", "ZAMAN"),
                (1, 4, "-1", "ZAMAN"), (1, 7, "-2", "BİLGİ"),
                (0, 1, "-1", "TABLO"), (0, 6, "-1+1", "TABLO"),
                (1, 4, "=1", "TABLO"), (1, 2, "@SUM(A1)", "TABLO")):
            with self.subTest(cell=(line, column), value=value):
                row = sources[line].copy()
                row[column] = value
                with self.assertRaisesRegex(ValueError, "^" + category + " ·"):
                    reader.table([(1, reader.COLUMNS), (2, row)], "2027-01-01T00:00Z", 0, "general")

    def test_minute_boundaries(self):
        model = case([resource("A", 0, 10**7)], [task("X", 0)])
        self.assertEqual(reader.minutes("10000000"), 10**7)
        for value in (0, 10**7):
            self.assertEqual(engine.simulate(model, {"A": value})[0]["resource"],
                             "A" if value == 0 else None)
        for bad in (-1, 10**7 + 1, False, 1.0):
            with self.assertRaises(ValueError):
                engine.simulate(model, {"A": bad})
            for field in ("ready", "latest"):
                item = dict(resource("A", 0, 10**7), **{field: bad})
                with self.assertRaises(ValueError):
                    engine.validate(case([item], model["tasks"]))
            reservation = case([resource("A"), resource("B")], [task("G", 0, "AB")])
            reservation["reserve"] = dict(task="G", fee=1, loss=2, dual=True,
                                          worlds=[dict(A=0, B=1), dict(A=1, B=bad)])
            with self.assertRaises(ValueError):
                engine.run(reservation)

    def test_midnight_and_budget(self):
        model = case([resource("A")], [task("X", 0)])
        for stamp in ("2027-12-31T12:30Z", "2027-12-31T00:00", "2027-12-31T00:00+01:99"):
            with self.assertRaises(ValueError):
                engine.validate(dict(model, origin=stamp))
        with self.assertRaises(ValueError):
            engine.run(model, "B", seconds=61)


class CalendarTests(unittest.TestCase):
    def test_transfer_survives_midnight_and_empty_days(self):
        model = case([resource("A", transfer=5)], [
            task("D", 4320), task("C", 1450), task("B", 1449), task("A", 1435, duration=10)])
        report = engine.run(model, trials=2)
        rows = report["stats"]["daily"]
        self.assertEqual([(r["day"], r["date"], r["tasks"]) for r in rows],
                         [(0, "2027-12-31", 1), (1, "2028-01-01", 2), (3, "2028-01-03", 1)])
        self.assertEqual([r["base"]["total"] for r in rows], [0, 2, 0])
        self.assertEqual(rows[1]["policy"], dict(hits=2, total=2, early=1, late=1,
                                                sample_hits=0, sample_total=0))
        self.assertEqual(report["scenarios"][0]["events"][0]["available_again"], 1450)
        self.assertIsNone(report["late_scenarios"])
        self.assertIsNone(report["late_diff"])
        choices = " ".join(reader.profile(model, "")["opportunities"])
        self.assertIn("devreden", choices)
        self.assertIn("gün bazında", choices)
        model["tasks"] = [task("A", 1450)]
        self.assertNotIn("devreden", " ".join(reader.profile(model, "")["opportunities"]))

    def test_one_trial(self):
        model = case([resource("A", 0, 2)], [task("A", 1)])
        for mode in "ABC":
            report = engine.run(model, mode, trials=1)
            self.assertIsNone(report["late_scenarios"])
            self.assertIsNone(report["late_diff"])
            for plan in ("base", "policy"):
                row = report["stats"]["daily"][0][plan]
                self.assertEqual(row, dict(early=0, late=None, hits=0, total=0,
                                           sample_hits=0, sample_total=0))

    def test_selected_is_second_candidate(self):
        # A iki erken fırsatla ilk sırada, ancak C zaten o görevleri karşılıyor.
        model = case([resource("A", 1430, 1450), resource("B", 1439, 1445), resource("C")],
                     [task("X", 1425, "AC"), task("Y", 1430, "AC"), task("Z", 1440, "B")])
        report = engine.run(model, trials=2)
        stats = report["stats"]
        self.assertEqual(stats["candidates"][2]["target"], "B")
        self.assertEqual(stats["selected"], "B")
        self.assertEqual(stats["records"], [[0, 0, 0, 0], [1, 1, 0, 1]])
        self.assertEqual(stats["daily"][1]["base"]["late"], 1)
        self.assertEqual(stats["daily"][1]["policy"]["late"], 0)
        self.assertIsNone(report["first_diff"])
        self.assertEqual(report["late_diff"], dict(task="Z", at=1440, base=None, policy="B"))
        for i, scene in enumerate(report["late_scenarios"]):
            self.assertEqual(scene["ready"], dict(A=1450, B=1445-i*10, C=0))
            self.assertEqual(scene["events"], engine.simulate(model, scene["ready"]))

    def test_samples_can_miss_when_both_boundaries_pass(self):
        model = case([resource("A", 1431, 1439), resource("C", 1430, 1442)],
                     [task("X", 1435, "AC", 31), task("Y", 1440), task("Z", 1441)])
        # Sekiz örnekten yalnız (1432, 1440) ile (1431, 1431) A'yı geceye bağlıyor.
        for mode in "BC":
            with patch.object(engine, "_events", wraps=engine._events) as calls:
                report = engine.run(model, mode, trials=10, seed=42, shift=0, target="A")
                stats = report["stats"]
                self.assertEqual(calls.call_count, stats["evaluations"])
            self.assertEqual(stats["evaluations"], 24 if mode == "C" else 20)
            self.assertIsNone(report["late_diff"])
            for plan in ("base", "policy"):
                self.assertEqual(stats["daily"][1][plan], dict(
                    early=0, late=0, hits=2, total=4, sample_hits=2, sample_total=4))


if __name__ == "__main__":
    unittest.main()

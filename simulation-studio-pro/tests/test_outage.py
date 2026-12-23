"""Independent daily checks of the synthetic five-year outage experiment."""

import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from outage import evaluate, matrix


# Fixed example inventory and commissioning schedules, counted by hand.
BASE = {
    "hat": 8, "diger_hat": 13, "torna": 14, "yikama": 14, "kopru": 13,
    "manevra": 13, "vardiya": 15, "ekip": 8, "ambar": 16, "parca": 14,
    "bakim": 15, "ariza": 15, "sure": 14, "serbest": 13, "transfer": 15,
}
LEVELS = {
    "": (0, 0, 0, 0, 0),
    "1": (0, 1, 1, 1, 1), "2": (0, 0, 1, 1, 1),
    "3": (0, 0, 0, 1, 1), "4": (0, 0, 0, 0, 1),
    "12": (0, 1, 2, 2, 2), "13": (0, 1, 1, 2, 2),
    "14": (0, 1, 1, 1, 2), "23": (0, 0, 1, 2, 2),
    "24": (0, 0, 1, 1, 2), "34": (0, 0, 0, 1, 2),
}
STAFF = {"Y": (8, 8, 10), "D": (10, 10, 12)}
YEARS = ((2027, 365, 7), (2028, 366, 9), (2029, 365, 10),
         (2030, 365, 11), (2031, 365, 12))


def example_rows():
    for prefix, staff in STAFF.items():
        for orders, levels in LEVELS.items():
            for i, level in enumerate(levels):
                resources = dict(BASE, hat=(8, 10, 12)[level], ekip=staff[level])
                yield prefix + orders, i, resources


def daily_shortage(resources, demand, days, common_days):
    """Serve available units day by day, then count unserved requests."""
    capacity = min(resources.values())
    return [demand - min(demand, max(0, capacity - int(day < common_days)))
            for day in range(days)]


def daily_outcome(resources, demand, days, code, duration, loss, common_days, limit):
    """Extend the outage by one day at a time to find every feasible duration."""
    reduced = resources.copy()
    reduced[code] = 0 if loss is None else max(0, resources[code] - loss)
    before = daily_shortage(resources, demand, days, common_days)
    during = daily_shortage(reduced, demand, days, common_days)
    totals = [sum(before)]
    for usual, impaired in zip(before, during):
        totals.append(totals[-1] - usual + impaired)
    feasible = [n for n, shortage in enumerate(totals) if shortage <= limit]
    floor = min(reduced.values())
    return {
        "once": totals[0], "sonra": totals[duration], "ek": totals[duration] - totals[0],
        "kalan": reduced[code], "tavan": floor,
        "dar": sorted(k for k, v in reduced.items() if v == floor),
        "sinir_ici": totals[duration] <= limit, "ortak_kesisim": min(duration, common_days),
        "azami_gun": max(feasible, default=-1),
    }


class OutageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = json.loads((ROOT / "examples" / "site.json").read_text(encoding="utf-8"))
        cls.data = matrix(copy.deepcopy(cls.site))

    def test_matrix_all_plans_and_years(self):
        data = self.data
        self.assertEqual(set(data["kaynaklar"]), set(BASE))
        self.assertTrue(all(isinstance(v, str) and v.strip() for v in data["kaynaklar"].values()))
        self.assertEqual((data["limit"], data["ortak_gun"], data["secim"]), (12, 10, "D13"))
        self.assertIs(data["saha_onayi"], False)
        self.assertEqual(set(data["planlar"]), {p + o for p in STAFF for o in LEVELS})
        for plan, i, resources in example_rows():
            year, days, demand = YEARS[i]
            with self.subTest(plan=plan, year=year):
                rows = data["planlar"][plan]
                self.assertEqual(len(rows), 5)
                row = rows[i]
                self.assertEqual((row["yil"], row["gun"], row["talep"]), YEARS[i])
                self.assertEqual(row["kaynak"], resources)
                self.assertTrue(all(type(n) is int for n in row["kaynak"].values()))
                self.assertEqual(row["kapasite"], min(resources.values()))
                self.assertCountEqual(row["dar"], [k for k, v in resources.items()
                                                   if v == min(resources.values())])
                self.assertIs(row["butce_ok"], True)
                for field, common_days in (("normal", 0), ("ortak", 10)):
                    self.assertEqual(row[field], sum(daily_shortage(resources, demand, days, common_days)))

    def test_all_resources_full_partial_and_no_loss(self):
        snapshot = copy.deepcopy(self.data)
        for plan, i, resources in example_rows():
            year, days, demand = YEARS[i]
            for code in BASE:
                for duration, loss in ((days, None), (4, 1), (17, 0)):
                    for common in (False, True):
                        with self.subTest(plan=plan, year=year, resource=code, loss=loss, common=common):
                            expected = daily_outcome(resources, demand, days, code, duration, loss,
                                                     10 if common else 0, 12)
                            actual = evaluate(self.data, plan, year, code, duration, loss, common)
                            self.assertIs(actual["sinir_ici"], expected["sinir_ici"])
                            self.assertEqual(dict(actual, dar=sorted(actual["dar"])), expected)
        self.assertEqual(self.data, snapshot)

    def test_overlap_limit_and_leap_year(self):
        # In 2031 demand equals the D13 ceiling. A one-unit outage adds one
        # unserved request daily on top of the ten common losses.
        for duration in (0, 2, 3, 9, 10, 11, 365):
            result = evaluate(self.data, "D13", 2031, "hat", duration, 1, True)
            self.assertEqual(result["sonra"], 10 + duration)
            self.assertEqual(result["ortak_kesisim"], min(10, duration))
            self.assertEqual(result["azami_gun"], 2)
            self.assertIs(result["sinir_ici"], duration <= 2)
        full = evaluate(self.data, "D13", 2028, "ambar", 366, None, True)
        self.assertEqual(full["sonra"], 366 * 9)
        self.assertEqual(full, evaluate(self.data, "D13", 2028, "ambar", 366, 10000, True))
        self.assertEqual(evaluate(self.data, "Y", 2028, "hat", 0, 0, False)["azami_gun"], -1)

    def test_low_budget_and_no_common_days(self):
        site = copy.deepcopy(self.site)
        site.update(butce=[0] * 5, ortak_gun=0, sinir=0)
        data = matrix(site)
        self.assertIsNone(data["secim"])
        self.assertIs(data["saha_onayi"], False)
        self.assertEqual([row["butce_ok"] for row in data["planlar"]["D13"]],
                         [False, True, False, True, True])
        for common in (False, True):
            result = evaluate(data, "D13", 2031, "hat", 1, 1, common)
            self.assertEqual((result["once"], result["sonra"], result["ortak_kesisim"],
                              result["azami_gun"]), (0, 1, 0, 0))

    def test_invalid_inputs(self):
        valid = ["D13", 2027, "hat", 1, 1, False]
        for index, values in enumerate((("X",), (2026, 2032, True, 2027.0), ("missing",),
                                        (-1, 366, True, 1.0, "1", None),
                                        (-1, 10001, False, 1.0, "1"), (0, 1, "true", None))):
            for value in values:
                args = valid.copy()
                args[index] = value
                with self.subTest(index=index, value=value), self.assertRaises(ValueError):
                    evaluate(self.data, *args)


if __name__ == "__main__":
    unittest.main()

import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from reliability import analyze


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "examples/archive.json").read_text(encoding="utf-8"))
        self.units = self.data["arsiv"]
        self.events = self.units[0]["olaylar"]

    def test_counts_and_maintenance(self):
        original = deepcopy(self.data)
        result = analyze(self.data)
        self.assertEqual(original, self.data)
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)
        self.assertIs(result["saha_onayi"], False)
        expected = dict(ekipman=4, maruziyet_saat=40, ariza=3, tekrar=1,
                        sansur=2, bildirim=1, durus_saat=10, onarim_saat=6,
                        mttr_saat=2, kullanilabilirlik=0.8, ariza_1000_saat=75)
        for key, value in expected.items():
            self.assertEqual(result[key], value, key)
        self.events.reverse()
        self.assertEqual(result, analyze(self.data))

    def test_first_failure_and_tied_censor(self):
        self.assertEqual(analyze(self.data)["yasam"], [
            dict(saat=4, risk=4, ariza=1, sansur=0, sagkalim=0.75),
            dict(saat=6, risk=3, ariza=1, sansur=1, sagkalim=0.5),
            dict(saat=12, risk=1, ariza=0, sansur=1, sagkalim=0.5),
        ])

    def test_alert_only(self):
        self.data["arsiv"] = self.units[2:]
        result = analyze(self.data)
        self.assertEqual((result["ariza"], result["sansur"], result["bildirim"]), (0, 2, 1))
        self.assertIsNone(result["mttr_saat"])
        self.assertEqual(result["kullanilabilirlik"], 1)
        self.assertEqual([r["sagkalim"] for r in result["yasam"]], [1, 1])

    def test_control_does_not_change_base(self):
        before = analyze(self.data)
        self.assertEqual(before.pop("dis_donem")["ariza_1000_saat"], 100)
        self.assertEqual(before.pop("fark_1000_saat"), 25)
        self.data["dis_donem"][0].update(olaylar=[], hizmet_saat=12)
        after = analyze(self.data)
        self.assertEqual(after.pop("fark_1000_saat"), -75)
        self.assertEqual(after.pop("dis_donem")["ariza"], 0)
        self.assertEqual(before, after)

    def test_invalid_fields(self):
        first, second = self.events
        order = first["is_emri"]
        for row, key, value in [
            (self.data, "veri", "gercek"), (self.data, "sema", "arsiv-2"),
            (self.data, "arsiv", []), (self.data, "kontrol_saat", 20),
            (self.data, "kesim_saat", True), (self.data, "kesim_saat", 20.0),
            (self.data, "dis_donem", self.units), (self.units[0], "id", []),
            (self.units[0], "hizmet_saat", 11), (self.units[0], "id", "E2"),
            (self.units[0], "kayit_saat", 21), (first, "teyit_saat", 21),
            (first, "teyit_saat", 4), (first, "id", second["id"]),
            (first, "is_emri", None), (first, "tur", "bildirim"),
            (order, "kayit_saat", 21), (order, "son_saat", 6),
            (order, "id", "I4"), (self.data["dis_donem"][0], "bas_saat", 19),
            (self.units[2]["olaylar"][0], "kayit_saat", 21),
        ]:
            with self.subTest(field=key, value=value):
                original = row[key]
                row[key] = value
                try:
                    with self.assertRaises(ValueError):
                        analyze(self.data)
                finally:
                    row[key] = original

    def test_unknown_and_missing_fields(self):
        self.events[0]["ek"] = True
        with self.assertRaises(ValueError):
            analyze(self.data)
        del self.events[0]["ek"], self.events[0]["teyit_saat"]
        with self.assertRaises(ValueError):
            analyze(self.data)

    def test_duplicate_alert_distinct_ids(self):
        alerts = self.units[2]["olaylar"]
        alerts.append(dict(alerts[0], id="B2"))
        with self.assertRaises(ValueError):
            analyze(self.data)

    def test_overlap_even_when_hours_sum(self):
        self.events[1].update(saat=7, kayit_saat=7, teyit_saat=7)
        self.units[0]["hizmet_saat"] = 5
        with self.assertRaises(ValueError):
            analyze(self.data)


if __name__ == "__main__":
    unittest.main()

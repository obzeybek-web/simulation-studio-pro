"""Integration tests for Turkish commands and traceable month comparisons."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import studio


class Month(unittest.TestCase):
    def run_case(self, folder, *args):
        report = studio.main(["dene", *args, "--cikti", str(folder)])
        data = studio.check_saved(folder)
        self.assertEqual(report["run"], data["run"])
        return report, data

    def test_threshold_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            for i, threshold in enumerate(("0.25", "0.25015", "1")):
                report, data = self.run_case(Path(tmp)/str(i), "--ornek", "rail", "--esik", threshold)
                self.assertIn(threshold.replace(".", ","), report["karar"]["switch"])
                self.assertIn("10:08", report["karar"]["switch"])
                self.assertEqual(data["stats"]["recommendation"] is not None,
                                 data["stats"]["mean_gain"] > float(threshold))

    def test_date_selection_and_trace(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/"Aylık örnek"
            report, data = self.run_case(folder, "--ornek", "ay")
            stats = data["stats"]
            rows = {r["date"]: r for r in stats["daily"]}
            self.assertEqual(stats["evaluations"], 700)
            self.assertEqual(stats["selected"], "A")
            self.assertEqual(report["gun_ozeti"]["kayitsiz"], 31-len(rows))
            self.assertNotIn("2027-01-03", rows)
            self.assertEqual(rows["2027-01-04"]["base"]["hits"], 100)
            self.assertEqual(rows["2027-01-04"]["policy"]["early"], 0)
            self.assertEqual(rows["2027-01-04"]["policy"]["late"], 1)
            self.assertEqual(rows["2027-01-08"]["base"]["total"], 100)
            self.assertEqual(rows["2027-01-11"]["base"]["hits"], 0)
            self.assertEqual(rows["2027-01-25"]["base"]["total"], 200)
            self.assertEqual(rows["2027-01-25"]["base"]["hits"], 100)
            late = {e["task"]: e for e in data["late_scenarios"][0]["events"]}
            self.assertEqual(late["G10"]["resource"], "F")
            self.assertEqual(late["G06"]["available_again"], late["G08"]["at"])
            self.assertIsNone(late["G07"]["resource"])
            self.assertIsNone(data["late_diff"])
            self.assertEqual(report["ilk_fark"]["task"], "G03")
            self.assertEqual(len((folder/"olaylar.yerel.jsonl").read_text(encoding="utf8").splitlines()), 60)
            rows["2027-01-25"]["base"]["sample_hits"] -= 1
            with self.assertRaisesRegex(ValueError, "Günlük"):
                studio.validate_result(data["model"], data)

    def test_partial_sampling_and_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            for i in (1, 2, 3):
                report, data = self.run_case(Path(tmp)/str(i), "--ornek", "ay", "--tekrar", str(i))
                self.assertEqual(bool(data["late_scenarios"]), i > 1)
                self.assertEqual(report["gun_ozeti"]["tekrar"], i)
                self.assertEqual(data["stats"]["daily"][2]["base"]["sample_hits"], max(0, i-2))
            path = Path(tmp)/"3"/"rapor.yerel.html"
            path.write_bytes(path.read_bytes()+b" ")
            with self.assertRaisesRegex(ValueError, "Bütünlük"):
                studio.check_saved(path.parent)

    def test_calendar_with_explicit_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, data = self.run_case(Path(tmp)/"control", "--ornek", "ay", "--mod", "C",
                                    "--kapsamli-onay", "--tekrar", "50", "--esik", "0.2")
            stats = data["stats"]
            self.assertIsNotNone(stats["confirmation"])
            self.assertIn("0,2", data["decision"]["switch"])
            self.assertEqual(stats["daily"][2]["base"]["hits"], 50)
            self.assertEqual(stats["evaluations"], 350+2*stats["confirmation"]["trials"])

    def test_opportunities(self):
        profile = studio.main(["kesfet", "--ornek", "ay", "--amac", "Hangi gün yığılma var?"])["profile"]
        self.assertTrue(any("devreden" in item for item in profile["opportunities"]))
        self.assertTrue(any("gün" in item for item in profile["opportunities"]))


if __name__ == "__main__":
    unittest.main()

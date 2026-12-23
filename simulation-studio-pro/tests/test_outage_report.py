import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import lab
from outage import evaluate
from outage_report import experiment
from site_plan import digest


class ReportTests(unittest.TestCase):
    def test_thresholds_and_curves(self):
        data = experiment()
        signature = data.pop("deney")
        self.assertEqual(digest(data), signature)
        self.assertFalse(data["saha_onayi"])
        m = data["matris"]
        count = 0
        for plan, rows in m["planlar"].items():
            for i, row in enumerate(rows):
                for resource, curves in data["egri"][plan][i].items():
                    for loss, pair in zip(data["kayiplar"], curves, strict=True):
                        for common, (early, late, longest) in zip((False, True), pair, strict=True):
                            overlap = m["ortak_gun"] if common else 0
                            base = row["ortak" if common else "normal"]
                            for n in (0, 1, 10, 11, row["gun"]):
                                v = evaluate(m, plan, row["yil"], resource, n, loss, common)
                                actual = base + early * min(overlap,n) + late * max(0,n-overlap)
                                self.assertEqual((actual,longest),(v["sonra"],v["azami_gun"]))
                            count += 1
        self.assertEqual(count, 19800)

    def test_cli_and_integrity(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "Türkçe örnek"
            cmd = ["kaynak", str(folder)]
            verify = ["kaynak-dogrula", str(folder)]
            for bad in (["kaynak"],cmd+["--yerel-izin"],cmd+["--dosya","x"],verify):
                with self.assertRaises(ValueError):
                    lab.main(bad)
            r = lab.main(cmd)
            self.assertEqual(lab.main(verify)["dosyalar"],r["dosyalar"])
            with self.assertRaises(ValueError):
                lab.main(cmd)
            data = json.loads((folder/"kesinti.json").read_bytes())
            page = (folder/"kesinti.html").read_text(encoding="utf8")
            self.assertEqual(data["deney"],r["deney"])
            self.assertIn(data["deney"],page)
            self.assertNotIn("@@DATA@@",page)
            for name in r["dosyalar"]:
                p = folder / name
                old = p.read_bytes()
                p.write_bytes(old.replace(b"2031", b"2032"))
                with self.assertRaises(ValueError):
                    lab.main(verify)
                p.write_bytes(old)
            (folder/"fazla.txt").touch()
            with self.assertRaises(ValueError):
                lab.main(verify)


if __name__ == "__main__":
    unittest.main()

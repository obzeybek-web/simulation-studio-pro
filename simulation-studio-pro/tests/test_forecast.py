"""F2 açık geliştirme örnekleri."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import forecast as f


from datetime import date,timedelta
from random import Random
def control(d):
    rng=Random(20261222)
    rows=[]
    y=0
    for i in range(6000):
        t=(date(2000,1,1)+timedelta(days=i)).isoformat()
        jump=rng.random()<.14
        y=.50*y+(rng.choice([-50,50]) if jump else rng.uniform(-.25,.25))
        rows.append([t,t,round(100+y,5),jump])
    return dict(d,satir=rows,tavan=10,etki=.25,kesim=rows[-1][0])

class Seri(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(f.ORNEK.read_text(encoding="utf-8"))

    def test_izin(self):
        with patch.object(f, "oku") as spy:
            with self.assertRaises(ValueError):
                f.calistir(["--dosya", "series.json"])
            spy.assert_not_called()
        self.assertEqual(f.calistir([]), f.calistir(["--dosya", str(f.ORNEK), "--yerel-izin"]))

    def test_hatalar(self):
        for degis in [dict(sansur=True), dict(x=1), dict(isinma=1), dict(aile=True),
                      dict(etki=0), dict(birim="TL"), dict(satir=self.d["satir"][1:50])]:
            with self.assertRaises(ValueError):
                f.analiz({**self.d, **degis})
        for i, v in enumerate(["2025-01-02", "2025-01-02", float("nan"), 0]):
            row = self.d["satir"][0]
            with self.assertRaises(ValueError):
                f.analiz(dict(self.d, satir=[row[:i]+[v]+row[i+1:]]+self.d["satir"][1:]))

    def test_kesim(self):
        d = self.d
        for degis in [dict(kesim="2025-08-29"), dict(tur="olcum"), dict(etki=30)]:
            self.assertIsNone(f.analiz({**d, **degis})["sonraki"])
        for row in d["satir"]:
            row[2] = 1
        self.assertIsNone(f.analiz(d)["sonraki"])

    def test_iz(self):
        out = f.analiz(self.d)
        self.assertIsNone(out["sonraki"])
        self.assertEqual(out["kiyas"]["gecikme"],2)
        m = out["model"]
        self.assertEqual(out["uyari"]["dogru"], 30)
        self.assertEqual(out["basit_uyari"]["yanlis"], 0)
        self.assertEqual(out["anomali"]["yanlis"], 10)
        self.assertAlmostEqual(out["etki"]["basit_mae"], 146/60)
        self.assertAlmostEqual(out["etki"]["alt"], -14.345314443765908)
        for r in out["iz"]:
            self.assertAlmostEqual(m["sabit"]+r["katki"]+m["duzeltme"], r["model"])
        self.assertIsNone(out["dagilim"]["aday"])
        self.assertEqual(f.analiz(dict(self.d, rejim="denge", isinma=10))["isinma"]["atilan"], 10)

    def test_gelecegi_gormez(self):
        eski = f.analiz(self.d)
        for row in self.d["satir"][-30:]:
            row[2] += 80
        yeni = f.analiz(self.d)
        for key in ("model", "dagilim", "isinma", "kiyas"):
            self.assertEqual(eski[key], yeni[key])
        self.assertEqual(eski["iz"][30]["model"], yeni["iz"][30]["model"])
        self.assertIsNone(yeni["sonraki"])

    def test_alt_sinir(self):
        self.d["birim"] = "adet"
        for row in self.d["satir"]:
            row[2] -= 17
        self.d["satir"][-1][2] = 46
        sonuc = f.analiz(self.d)
        self.assertIn("Bant fiziksel alt sınırın dışında", sonuc["engeller"])
        self.assertIsNone(sonuc["sonraki"])
        self.d["satir"][-1][2] = -1
        with self.assertRaises(ValueError):
            f.analiz(self.d)

    def test_positive_control(self):
        d = control(self.d)
        result = f.analiz(d)
        self.assertEqual(result["kiyas"]["gecikme"],1)
        self.assertGreater(result["etki"]["alt"],d["etki"])
        self.assertIsNotNone(result["sonraki"])
        self.assertIsNone(f.analiz(dict(d, tur="olcum"))["sonraki"])

    def test_olaysiz(self):
        self.assertIsNone(f.sayim([False], [False])["duyarlilik"])
        self.assertIsNone(f.sayim([True], [True])["yanlis_oran"])


if __name__ == "__main__":
    unittest.main()

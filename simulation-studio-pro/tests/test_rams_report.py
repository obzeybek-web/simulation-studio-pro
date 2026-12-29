"""RAMS komutlarının kayıt, izin, bütünlük ve çevrimdışı sayfa kontrolleri. Hız için az tekrarlı girdi kullanır."""
import copy
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import lab
import rams_report
import rota_report
from site_plan import digest

ORNEK = json.loads((ROOT / "examples/rams.json").read_text(encoding="utf-8"))
KISA = ORNEK | dict(tekrar=50, tarama_tekrar=50, gun=17, taramalar=ORNEK["taramalar"][3:4], alternatifler=ORNEK["alternatifler"][2:3],
                    takvim=ORNEK["takvim"][:2])


class RamsKaydi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.once = copy.deepcopy(KISA)
        cls.out, cls.dosya = rams_report.dosyalar(KISA)

    def yaz(self, d, veri=KISA, ad="girdi.json"):
        p = Path(d) / ad
        p.write_text(veri if type(veri) is str else json.dumps(veri, ensure_ascii=False), encoding="utf-8")
        return ["--dosya", str(p), "--yerel-izin"]

    def test_komut_ve_butunluk(self):
        with tempfile.TemporaryDirectory() as d:
            klasor, ek = Path(d) / "Türkçe ay", self.yaz(d)
            yap, dogrula = ["rams", str(klasor), *ek], ["rams-dogrula", str(klasor), *ek]
            for kotu in (["rams"], ["rams", "--yerel-izin"], yap[:-1], ["rams", str(klasor), "--yerel-izin"], [*yap[:-1], "--yerel"],
                         [*yap, "fazla"], dogrula, ["rams", str(Path(d) / "yok" / "alt"), *ek]):
                with self.subTest(kotu=len(kotu)), self.assertRaises(ValueError):
                    lab.main(kotu)
            self.assertEqual([p.name for p in Path(d).iterdir()], ["girdi.json"])  # Reddedilen komut iz bırakmaz.
            r = lab.main(yap)
            self.assertEqual((r["gun"], r["tekrar"], r["saha_onayi"], r["emniyet"], r["islem"]), (17, 50, False, "bekliyor", "oluşturuldu"))
            k = self.out["karar"]  # İki ölçünün kararı komut çıktısında da ayrıdır.
            self.assertEqual((r["yolda_kalan_dahil_tercih"], r["birlikte"]), (k["genis_tercih"], k["birlikte"]))
            tekrar = lab.main(dogrula)
            self.assertEqual((tekrar["dosyalar"], tekrar["islem"]), (r["dosyalar"], "yeniden doğrulandı"))
            with self.assertRaises(ValueError):  # Var olan çıktının üstüne yazılmaz.
                lab.main(yap)
            with self.assertRaises(ValueError):  # Yerleşik örnekle üretilmiş sayılmaz.
                lab.main(["rams-dogrula", str(klasor), *self.yaz(d, KISA | dict(tohum=1), "baska.json")])
            for ad in r["dosyalar"]:
                p = klasor / ad
                eski = p.read_bytes()
                for yeni in (eski.replace(b'"tekrar":50', b'"tekrar":51', 1), eski + b" ", eski.replace(b'"bekliyor"', b'"onaylandi"')):
                    self.assertNotEqual(yeni, eski)
                    p.write_bytes(yeni)
                    with self.assertRaises(ValueError):
                        lab.main(dogrula)
                p.write_bytes(eski)
            (klasor / "fazla.txt").touch()
            with self.assertRaises(ValueError):
                lab.main(dogrula)
            (klasor / "fazla.txt").unlink()
            self.assertEqual(lab.main(dogrula)["deney"], r["deney"])

    def test_kayit_kimligi_ve_surum(self):
        self.assertEqual({rams_report.PAKET, rota_report.PAKET, lab.VERSION}, {"0.12.3-dev"})
        kayit = json.loads(self.dosya["rams.json"])
        self.assertEqual(kayit, json.loads(json.dumps(self.out)))
        imza = kayit.pop("deney")
        self.assertEqual(digest(kayit), imza)
        self.assertEqual((kayit["girdi"], kayit["girdi_sha256"]), (KISA, digest(KISA)))
        self.assertEqual(KISA, self.once)
        kilit = json.loads((ROOT / "references/lock.json").read_text(encoding="utf-8"))
        self.assertEqual(kilit["version"], lab.VERSION)
        ozet = {x["file"]: x["sha256"] for x in kilit["files"]}
        self.assertTrue(all(ozet[ad] == o for ad, o in kayit["kod_sha256"].items()))
        self.assertGreaterEqual(set(kayit["kod_sha256"]), {"scripts/rams.py", "scripts/rota.py", "scripts/gecmis.py", "assets/rams.html"})

    def test_ayri_sureclerde_ayni_bayt(self):
        with tempfile.TemporaryDirectory() as d:
            ek, baytlar = self.yaz(d), [self.dosya]
            for tohum in ("1", "77"):
                hedef = Path(d) / tohum
                r = subprocess.run([sys.executable, "-B", "-X", "utf8", str(ROOT / "scripts/lab.py"), "rams", str(hedef), *ek],
                                   capture_output=True, env={**os.environ, "PYTHONHASHSEED": tohum})
                self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
                self.assertNotIn(d.encode(), r.stdout)
                baytlar.append({p.name: p.read_bytes() for p in hedef.iterdir()})
            self.assertEqual(baytlar[0], baytlar[1])
            self.assertEqual(baytlar[1], baytlar[2])

    def test_bozuk_dosya_ve_saha_etiketi(self):
        with tempfile.TemporaryDirectory() as d:
            for metin in (json.dumps(KISA).replace('"sentetik"', '"saha"', 1), '{"sema":"rams-1","sema":"rams-1"}', "[]", "{", "NaN",
                          json.dumps(KISA).replace('"tekrar": 50', '"tekrar": 5e1', 1), json.dumps(KISA).replace('"tohum": ', '"tohum": 0.', 1)):
                with self.subTest(metin=metin[:20]), self.assertRaises(ValueError):
                    lab.main(["rams", str(Path(d) / "yeni"), *self.yaz(d, metin)])
            self.assertFalse((Path(d) / "yeni").exists())

    def test_girdi_metni_sayfada_calismaz(self):
        veri = copy.deepcopy(KISA)
        veri["politikalar"][0]["ad"] = "</script><img src=x onerror=alert(1)>"
        veri["takvim"][0]["ad"] = "<!--<script>&amp;"
        sayfa = rams_report.dosyalar(veri)[1]["rams.html"].decode("utf-8")
        self.assertNotIn("<img", sayfa)
        self.assertNotIn("<!--", sayfa)
        self.assertEqual((sayfa.count("<script"), sayfa.count("</script>")), (2, 2))
        gomulu = sayfa.split('id="veri">')[1].split("</script>")[0]
        self.assertEqual(json.loads(gomulu)["politikalar"][0]["ad"], "</script><img src=x onerror=alert(1)>")

    def test_sayfa_cevrimdisi_ve_kisisiz(self):
        for bayt in self.dosya.values():
            metin = bayt.decode("utf-8")
            self.assertIsNone(re.search(r"https?:|//[a-z]+\.|[A-Za-z]:\\|/Users/|\\Users|file:", metin))
        sayfa = self.dosya["rams.html"].decode("utf-8")
        self.assertIn(self.out["deney"], sayfa)
        self.assertIn("default-src 'none'", sayfa)
        for yasak in ("innerHTML", "outerHTML", "insertAdjacent", "document.write", "eval(", "Function(", "fetch(", "XMLHttp", "WebSocket", "sendBeacon",
                      "localStorage", "<link", "<iframe", " src=", "@import", "url(", "@@VERI@@"):
            self.assertNotIn(yasak, sayfa)


if __name__ == "__main__":
    unittest.main()

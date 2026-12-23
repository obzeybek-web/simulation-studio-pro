"""Rota komutlarının kayıt, izin, bütünlük ve çevrimdışı sayfa kontrolleri."""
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
import rota_report
from site_plan import digest

ORNEK = ROOT / "examples" / "rota.json"


class RotaKaydi(unittest.TestCase):
    def test_komut_ve_butunluk(self):
        with tempfile.TemporaryDirectory() as d:
            klasor = Path(d) / "Türkçe örnek"
            yap, dogrula = ["rota", str(klasor)], ["rota-dogrula", str(klasor)]
            for kotu in (["rota"], ["rota", "--yerel-izin"], [*yap, "--dosya", str(ORNEK)], [*yap, "--yerel-izin"],
                         [*yap, "--dosya", str(ORNEK), "--yerel"], [*yap, "fazla"], dogrula):
                with self.subTest(kotu=kotu[1:]), self.assertRaises(ValueError):
                    lab.main(kotu)
            self.assertFalse(klasor.exists())
            r = lab.main(yap)
            self.assertEqual((r["senaryo"], r["saha_onayi"], r["baslangic"]["aksayan"]), (60, False, ["G5"]))
            self.assertEqual(lab.main(dogrula)["dosyalar"], r["dosyalar"])
            with self.assertRaises(ValueError):
                lab.main(yap)
            for ad in r["dosyalar"]:
                p = klasor / ad
                eski = p.read_bytes()
                for yeni in (eski.replace(b"G5", b"G6", 1), eski + b" "):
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
        veri = json.loads(ORNEK.read_text(encoding="utf-8"))
        out, dosya = rota_report.dosyalar(veri)
        self.assertEqual(rota_report.PAKET, lab.VERSION)
        kayit = json.loads(dosya["rota.json"])
        self.assertEqual(kayit, json.loads(json.dumps(out)))
        imza = kayit.pop("deney")
        self.assertEqual(digest(kayit), imza)
        self.assertEqual(kayit["girdi"], veri)
        self.assertEqual(kayit["girdi_sha256"], digest(veri))
        kilit = {x["file"]: x["sha256"] for x in json.loads((ROOT / "references/lock.json").read_text(encoding="utf-8"))["files"]}
        self.assertTrue(all(kilit[ad] == ozet for ad, ozet in kayit["kod_sha256"].items()))

    def test_ayri_sureclerde_ayni_bayt(self):
        with tempfile.TemporaryDirectory() as d:
            baytlar = []
            for tohum in ("1", "77"):
                hedef = Path(d) / tohum
                r = subprocess.run([sys.executable, "-B", "-X", "utf8", str(ROOT / "scripts/lab.py"), "rota", str(hedef)],
                                   capture_output=True, env={**os.environ, "PYTHONHASHSEED": tohum})
                self.assertEqual(r.returncode, 0)
                baytlar.append({p.name: p.read_bytes() for p in hedef.iterdir()})
            self.assertEqual(*baytlar)

    def test_kendi_sentetik_girdisi_ve_kacis(self):
        with tempfile.TemporaryDirectory() as d:
            veri = json.loads(ORNEK.read_text(encoding="utf-8"))
            veri["gorevler"][0]["ad"] = "</script><img src=x onerror=alert(1)>"
            veri["gorevler"][4]["kalkis"] = "18:00"
            girdi, hedef = Path(d) / "gun.json", Path(d) / "sonuc"
            girdi.write_text(json.dumps(veri, ensure_ascii=False), encoding="utf-8")
            ek = ["--dosya", str(girdi), "--yerel-izin"]
            r = lab.main(["rota", str(hedef), *ek])
            self.assertEqual(lab.main(["rota-dogrula", str(hedef), *ek])["deney"], r["deney"])
            with self.assertRaises(ValueError):  # Yerleşik örnekle üretilmiş sayılmaz.
                lab.main(["rota-dogrula", str(hedef)])
            sayfa = (hedef / "rota.html").read_text(encoding="utf-8")
            self.assertNotIn("<img", sayfa)
            self.assertEqual(sayfa.count("</script>"), 2)
            for metin in (girdi.read_text(encoding="utf-8").replace("sentetik", "saha"),
                          '{"sema":"rota-1","sema":"rota-1"}', "[]", "{"):
                girdi.write_text(metin, encoding="utf-8")
                with self.assertRaises(ValueError):
                    lab.main(["rota", str(Path(d) / "yeni"), *ek])
            self.assertFalse((Path(d) / "yeni").exists())

    def test_sayfa_cevrimdisi_ve_kisisiz(self):
        out, dosya = rota_report.dosyalar(json.loads(ORNEK.read_text(encoding="utf-8")))
        for bayt in dosya.values():
            metin = bayt.decode("utf-8")
            self.assertIsNone(re.search(r"https?:|//[a-z]+\.|[A-Za-z]:\\|/Users/|\\Users|file:", metin))
        sayfa = dosya["rota.html"].decode("utf-8")
        self.assertIn(out["deney"], sayfa)
        self.assertIn("default-src 'none'", sayfa)
        for yasak in ("innerHTML", "eval(", "fetch(", "<link", "<iframe", " src=", "@import", "url(", "@@VERI@@"):
            self.assertNotIn(yasak, sayfa)

    def test_girdi_degismez(self):
        veri = json.loads(ORNEK.read_text(encoding="utf-8"))
        once = copy.deepcopy(veri)
        rota_report.kayit(veri)
        self.assertEqual(veri, once)


if __name__ == "__main__":
    unittest.main()

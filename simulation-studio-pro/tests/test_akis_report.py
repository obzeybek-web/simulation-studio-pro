"""Saha akışı komutlarının kayıt, izin, bütünlük, kaçış ve çevrimdışı sayfa kontrolleri."""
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
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import akis_report
from akis_vaka import gorev, gun, lok, yedek
import lab
from site_plan import digest

ORNEK = ROOT / "examples" / "saha-akis.json"


def kucuk():
    """İki koşul, iki düzen. Kayıt denetimleri için yeterli ve hızlı."""
    return gun(lokomotifler=[lok("L1"), lok("L2"), yedek("L9")], gorevler=[gorev("G1", "L1", 460), gorev("G2", "L2", 530)],
               kosullar=[{"id": "temel", "ad": "Temel", "degisim": []}, {"id": "gec", "ad": "L1 geç", "degisim": [{"tur": "gelis", "lokomotif": "L1", "saat": "06:10"}]}],
               duzenler=[{"id": "mevcut", "ad": "Mevcut", "degisim": []}, {"id": "stok", "ad": "Stok +1", "degisim": [{"tur": "stok", "parca": "P1", "fark": 1}]}])


def girdi_yaz(klasor, veri):
    p = Path(klasor) / "gun.json"
    p.write_text(veri if isinstance(veri, str) else json.dumps(veri, ensure_ascii=False), encoding="utf-8")
    return ["--dosya", str(p), "--yerel-izin"]


class Komut(unittest.TestCase):
    def test_yerlesik_ornek(self):
        with tempfile.TemporaryDirectory() as d:
            klasor = str(Path(d) / "Türkçe örnek")
            r = lab.main(["saha-akis", klasor])
            self.assertEqual((r["durum"], r["mevcut"]["aksayan"], r["onerilen"]["aksayan"], r["saha_onayi"], r["yatirim_onayi"], r["emniyet"]), ("kosullu", ["G3"], [], False, False, "bekliyor"))
            self.assertEqual(lab.main(["saha-akis-dogrula", klasor])["dosyalar"], r["dosyalar"])

    def test_izin_butunluk_ve_tahrif(self):
        with tempfile.TemporaryDirectory() as d:
            klasor, ek = Path(d) / "sonuc", girdi_yaz(d, kucuk())
            yap, dogrula = ["saha-akis", str(klasor)], ["saha-akis-dogrula", str(klasor)]
            for kotu in (["saha-akis"], ["saha-akis", "--yerel-izin"], [*yap, *ek[:2]], [*yap, ek[2]], [*yap, *ek[:2], "--yerel"], [*yap, "fazla"], [*dogrula, *ek]):
                with self.subTest(kotu=kotu[1:]), self.assertRaises(ValueError):
                    lab.main(kotu)
            self.assertFalse(klasor.exists())
            r = lab.main([*yap, *ek])
            self.assertEqual(lab.main([*dogrula, *ek])["deney"], r["deney"])
            for kotu in ([*yap, *ek], dogrula):  # Var olan klasör ve yerleşik örnekle üretilmemiş kayıt.
                with self.assertRaises(ValueError):
                    lab.main(kotu)
            for ad in r["dosyalar"]:
                p = klasor / ad
                eski = p.read_bytes()
                for yeni in (eski.replace(b'"G2"', b'"G3"', 1), eski + b" "):
                    p.write_bytes(yeni)
                    with self.assertRaises(ValueError):
                        lab.main([*dogrula, *ek])
                p.write_bytes(eski)
            (klasor / "fazla.txt").touch()
            with self.assertRaises(ValueError):
                lab.main([*dogrula, *ek])

    def test_bozuk_dosya(self):
        with tempfile.TemporaryDirectory() as d:
            for metin in (json.dumps(kucuk()).replace("sentetik", "saha"), '{"sema":"saha-akis-1","sema":"saha-akis-1"}', "[]", "{", json.dumps(kucuk()).replace('"stok": 1', '"stok": NaN')):
                with self.assertRaises(ValueError):
                    lab.main(["saha-akis", str(Path(d) / "yeni"), *girdi_yaz(d, metin)])
            self.assertFalse((Path(d) / "yeni").exists())

    def test_ayri_sureclerde_ayni_bayt(self):
        with tempfile.TemporaryDirectory() as d:
            ek, surec = girdi_yaz(d, kucuk()), []
            for tohum in ("1", "77"):
                surec.append(subprocess.Popen([sys.executable, "-B", "-X", "utf8", str(ROOT / "scripts/lab.py"), "saha-akis", str(Path(d) / tohum), *ek],
                                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env={**os.environ, "PYTHONHASHSEED": tohum}))
            self.assertEqual([p.wait() for p in surec], [0, 0])
            a, b = ({p.name: p.read_bytes() for p in (Path(d) / t).iterdir()} for t in ("1", "77"))
            self.assertEqual(a, b)


class Kayit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.veri = kucuk()
        cls.once = copy.deepcopy(cls.veri)
        cls.out, cls.dosya = akis_report.dosyalar(cls.veri)
        cls.sayfa = cls.dosya["saha-akis.html"].decode("utf-8")

    def test_kimlik_surum_ve_kilit(self):
        self.assertEqual((akis_report.PAKET, self.veri), (lab.VERSION, self.once))
        kayit = json.loads(self.dosya["saha-akis.json"])
        self.assertEqual(kayit, json.loads(json.dumps(self.out)))
        imza = kayit.pop("deney")
        self.assertEqual((digest(kayit), digest(self.veri)), (imza, kayit["girdi_sha256"]))
        self.assertEqual((kayit["veri"], kayit["saha_onayi"], kayit["yatirim_onayi"], kayit["emniyet"]), ("sentetik", False, False, "bekliyor"))
        kilit = {x["file"]: x["sha256"] for x in json.loads((ROOT / "references/lock.json").read_text(encoding="utf-8"))["files"]}
        self.assertEqual({ad: kilit.get(ad) for ad in kayit["kod_sha256"]}, kayit["kod_sha256"])

    def test_sayfa_ayni_kaydi_tasir(self):
        gomulu = re.search(r'<script type="application/json" id="veri">(.*?)</script>', self.sayfa, re.S).group(1)
        self.assertEqual(json.loads(gomulu), json.loads(self.dosya["saha-akis.json"]))

    def test_cevrimdisi_ve_kisisiz(self):
        sablon = (ROOT / "assets/akis.html").read_text(encoding="utf-8") + (ROOT / "assets/akis-sahne.js").read_text(encoding="utf-8")
        for yasak in ("http:", "https:", "eval(", "fetch(", "XMLHttp", "WebSocket", "<link", "<iframe", " src=", "@import", "url("):
            self.assertNotIn(yasak, sablon)
        self.assertIn("default-src 'none'", self.sayfa)
        self.assertIsNone(re.search(r"[A-Za-z]:\\\\?[A-Z]|/Users/|\\Users|file:/", self.dosya["saha-akis.json"].decode("utf-8")))
        self.assertNotIn("@@VERI@@", self.sayfa)

    def test_girdi_metni_betik_olamaz(self):
        v, kotu = kucuk(), "</script><img src=x onerror=alert(1)>"
        for hedef in (v["gorevler"][0], v["lokomotifler"][0], v["hatlar"][0], v["kosullar"][1], v["duzenler"][1], v["parcalar"][0], v["saha"]["giris"]):
            hedef["ad"] = kotu
        v["islemler"]["onarim"] = v["ozellikler"]["yolcu"] = "<b>" + "/*SAHNE*/@@VERI@@"
        sayfa = akis_report.dosyalar(v)[1]["saha-akis.html"].decode("utf-8")
        self.assertNotIn("<img", sayfa)
        self.assertEqual(sayfa.count("</script>"), self.sayfa.count("</script>"))

    def test_adlar_sayfada_kacisli_yazilir(self):
        """Kayıttaki serbest metin HTML'e yalnız kac() üzerinden girer."""
        sablon = (ROOT / "assets/akis.html").read_text(encoding="utf-8")
        for i, satir in enumerate(sablon.splitlines(), 1):
            for m in re.finditer(r"innerHTML", satir):
                for ad in re.findall(r"(?<!kac\()\b(?:V\.adlar\[[^\]]+\]|[a-z]\.ad\b|[a-z]\.metin\b)", satir[m.end():]):
                    self.fail(f"akis.html:{i} kaçışsız metin: {ad}")


if __name__ == "__main__":
    unittest.main()

"""Erken uyarı komutlarının kayıt, izin, bütünlük ve çevrimdışı sayfa kontrolleri. Hız için on iki araçlık kesit kullanır."""
import copy
import hashlib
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
import erken_ornek
import erken_report
import lab
from site_plan import digest

KISA = json.loads(json.dumps(erken_ornek.uret(arac=12)))
KISA["karar"].update(asgari_olay_egitim=10, onyukleme=1000)
IKI = {"erken-uyari.html", "erken-uyari.json"}


class ErkenKaydi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.once = copy.deepcopy(KISA)
        cls.out, cls.dosya = erken_report.dosyalar(KISA)

    def yaz(self, d, veri=KISA, ad="kesit.json"):
        p = Path(d) / ad
        p.write_text(veri if type(veri) is str else json.dumps(veri, ensure_ascii=False), encoding="utf-8")
        return ["--dosya", str(p), "--yerel-izin"]

    def test_komut_ve_butunluk(self):
        with tempfile.TemporaryDirectory() as d:
            klasor, ek = Path(d) / "Türkçe uyarı", self.yaz(d)
            kesit = Path(d) / "kesit.json"
            girdi = hashlib.sha256(kesit.read_bytes()).hexdigest(), kesit.stat().st_mtime_ns
            yap, dogrula = ["erken-uyari", str(klasor), *ek], ["erken-uyari-dogrula", str(klasor), *ek]
            for kotu in (["erken-uyari"], ["erken-uyari", "--yerel-izin"], yap[:-1], ["erken-uyari", str(klasor), "--yerel-izin"], [*yap[:-1], "--yerel"], [*yap, "fazla"], [*yap, "--yerel-izin"],
                         [*yap, "--ornek", "seyrek"], [*yap, "--kapasite", "0"], [*yap, "--kapasite", "13"], [*yap, "--kapasite", "5.0"], [*yap, "--kapasite"], ["erken-uyari", str(klasor), "--ornek", "gercek"],
                         dogrula, ["erken-uyari", str(Path(d) / "yok" / "alt"), *ek]):
                with self.subTest(kotu=kotu[2:]), self.assertRaises(ValueError):
                    lab.main(kotu)
            self.assertEqual([p.name for p in Path(d).iterdir()], ["kesit.json"])  # Reddedilen komut iz bırakmaz.
            r = lab.main(yap)
            self.assertEqual((r["veri"], r["saha_onayi"], r["t13b"], r["emniyet"], r["islem"], set(r["dosyalar"])), ("sentetik", False, "acik", "bekliyor", "oluşturuldu", IKI))
            self.assertEqual((r["oneri"], r["durum"], r["deney"]), (self.out["karar"]["baslik"], self.out["karar"]["durum"], self.out["deney"]))
            self.assertEqual({p.name: p.read_bytes() for p in klasor.iterdir()}, self.dosya)
            self.assertEqual((hashlib.sha256(kesit.read_bytes()).hexdigest(), kesit.stat().st_mtime_ns), girdi)  # Kesit yalnız okunur.
            self.assertEqual(lab.main(dogrula)["islem"], "yeniden doğrulandı")
            with self.assertRaises(ValueError):  # Var olan çıktının üstüne yazılmaz.
                lab.main(yap)
            with self.assertRaises(ValueError):  # Başka girdiyle üretilmiş sayılmaz.
                lab.main([*dogrula, "--kapasite", "3"])
            for ad in IKI:
                p = klasor / ad
                eski = p.read_bytes()
                for yeni in (eski.replace(b'"gercek_onay":false', b'"gercek_onay":true', 1), eski + b" ", eski.replace(b'"bekliyor"', b'"onaylandi"')):
                    self.assertNotEqual(yeni, eski)
                    p.write_bytes(yeni)
                    with self.assertRaises(ValueError):
                        lab.main(dogrula)
                p.write_bytes(eski)
            (klasor / "fazla.txt").touch()
            with self.assertRaises(ValueError):
                lab.main(dogrula)

    def test_kapasite_secimi(self):
        with tempfile.TemporaryDirectory() as d:
            ek = self.yaz(d)
            r = lab.main(["erken-uyari", str(Path(d) / "k4"), *ek, "--kapasite", "4"])
            self.assertEqual(r["kapasite"], 4)
            v = json.loads((Path(d) / "k4" / "erken-uyari.json").read_text(encoding="utf-8"))
            self.assertEqual([x["kapasite"] for x in v["kiyas"]], [3, 4, 5, 8, 12])
            self.assertEqual((v["protokol"]["birlikte"], self.out["protokol"]["birlikte"]), (4, 3))  # Yeni kapasite aralığı genişletir.
            self.assertEqual((len(r["kiyas_sirasi"]["model"]), r["kiyas_sirasi"]["oneri"]), (4, False))

    def test_bes_ve_on_iki_secenege_kapasite(self):
        for secenekler, n in (([2, 4, 5, 8, 12], 3), (list(range(1, 13)), 7)):
            v = copy.deepcopy(KISA)
            v["kapasite"].update(ana=5, secenekler=secenekler)
            with self.subTest(n=n), tempfile.TemporaryDirectory() as d:
                ek = [*self.yaz(d, v), "--kapasite", str(n)]
                r = lab.main(["erken-uyari", str(Path(d) / "k"), *ek])
                self.assertEqual((r["kapasite"], lab.main(["erken-uyari-dogrula", str(Path(d) / "k"), *ek])["deney"]), (n, r["deney"]))

    def test_komut_oneriyi_kiyastan_ayirir(self):
        """Teslim örneği ve karşı örnekler gerçek komutla: atama yalnız önerilen araçlara, boş yerler saatleriyle."""
        for ek, kume, neden in (([], ["A06"], None), (["--ornek", "sinyalsiz"], [], "sira"), (["--ornek", "seyrek"], [], "veri"), (["--kapasite", "12"], [], "yer")):
            with self.subTest(ek=ek), tempfile.TemporaryDirectory() as d:
                r = lab.main(["erken-uyari", str(Path(d) / "k"), *ek])
                self.assertEqual((r["denenecek_araclar"], [x["arac"] for x in r["yer_atamalari"]], r["oneri_yok_nedeni"]), (kume, kume, neden))
                self.assertEqual((r["bos_yer"]["haftada"], len(r["bos_yer"]["saatler"])), (9 - len(kume),) * 2)
                self.assertEqual(r["oneri"].startswith("Öneri yok: "), not kume)
                self.assertIs(r["kiyas_sirasi"]["oneri"], False)
                self.assertEqual((r["arsiv_ozeti"]["durum"], r["arsiv_ozeti"]["alinan"] + len(r["arsiv_ozeti"]["disarida"])), ("tam" if not r["arsiv_ozeti"]["disarida"] else "kismi", 40))
                if r["dis_donem"]:
                    for ad in ("model", "kural"):
                        x = r["dis_donem"][ad]
                        self.assertEqual(x["inceleme"], x["bos"] + x["bilinmeyen"] + sum(1 for h in self.haftalar(d) for a in h if a[ad] and a[ad] <= r["kapasite"] and a["sonuc"]))
                if kume:
                    self.assertEqual((r["yer_atamalari"][0]["gun"], r["yer_atamalari"][0]["bas"], r["bos_yer"]["kapasitede"], r["bos_yer"]["saatler"][0]), ("Salı", "14:00", 4, "Salı 16:30"))
                    self.assertGreater(r["oneri_dayanagi"]["aralik"][0], r["oneri_dayanagi"]["gereken_100"])
                else:
                    self.assertNotRegex(" ".join((r["oneri"], r["bu_hafta"], r["alternatif"])), r"\bA\d\d\b")

    @staticmethod
    def haftalar(d):
        return [h["arac"] for h in json.loads((Path(d) / "k" / "erken-uyari.json").read_text(encoding="utf-8"))["haftalar"] if h["durum"] == "olculdu"]

    def test_kayit_kimligi_ve_kilit(self):
        self.assertEqual((erken_report.PAKET, lab.VERSION), ("0.12.3-dev", "0.12.3-dev"))
        kayit = json.loads(self.dosya["erken-uyari.json"])
        gomulu = json.loads(self.dosya["erken-uyari.html"].decode("utf-8").split('id="veri">')[1].split("</script>")[0])
        self.assertEqual(gomulu, kayit)  # Sayfa ve JSON tek kayıttır.
        imza = kayit.pop("deney")
        self.assertEqual(digest(kayit), imza)
        self.assertEqual((kayit["girdi_sha256"], KISA), (digest(KISA), self.once))
        self.assertNotIn("araclar", kayit)  # Ham kesit kayda gömülmez.
        kilit = json.loads((ROOT / "references/lock.json").read_text(encoding="utf-8"))
        ozet = {x["file"]: x["sha256"] for x in kilit["files"]}
        self.assertEqual(kilit["version"], lab.VERSION)
        self.assertTrue(all(ozet[ad] == o for ad, o in kayit["kod_sha256"].items()))
        self.assertGreaterEqual(set(kayit["kod_sha256"]), {"scripts/erken.py", "scripts/gecmis.py", "scripts/rota.py", "assets/erken.html"})

    def test_ayri_sureclerde_ayni_bayt(self):
        with tempfile.TemporaryDirectory() as d:
            ek = self.yaz(d)
            for tohum in ("1", "77"):
                hedef = Path(d) / tohum
                r = subprocess.run([sys.executable, "-B", "-X", "utf8", str(ROOT / "scripts/lab.py"), "erken-uyari", str(hedef), *ek],
                                   capture_output=True, env={**os.environ, "PYTHONHASHSEED": tohum})
                self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
                self.assertNotIn(d.encode(), r.stdout)
                self.assertEqual({p.name: p.read_bytes() for p in hedef.iterdir()}, self.dosya)

    def test_bozuk_dosya_ve_saha_etiketi(self):
        metin = json.dumps(KISA)
        with tempfile.TemporaryDirectory() as d:
            for bozuk in (metin.replace('"veri": "sentetik"', '"veri": "saha"', 1), '{"sema":"erken-uyari-1","sema":"erken-uyari-1"}', "[]", "{", "NaN", metin.replace('"ana": 5', '"ana": 5e0', 1),
                          metin.replace('"deger": ', '"deger": 1', 1), " " * (4 * 1024 * 1024 + 1)):
                with self.subTest(bozuk=bozuk[:24]), self.assertRaises(ValueError):
                    lab.main(["erken-uyari", str(Path(d) / "yeni"), *self.yaz(d, bozuk)])
            self.assertFalse((Path(d) / "yeni").exists())

    def test_hata_metni_deger_tasimaz(self):
        with tempfile.TemporaryDirectory() as d:
            v = copy.deepcopy(KISA)
            v["araclar"][0]["olaylar"][0]["id"] = "gizli-9471"
            v["kaynak"]["araclar_sha256"] = digest(v["araclar"])
            r = subprocess.run([sys.executable, "-B", "-X", "utf8", str(ROOT / "scripts/lab.py"), "erken-uyari", str(Path(d) / "x"), *self.yaz(d, v, "ozel-5183.json")], capture_output=True)
            hata = r.stderr.decode("utf-8", "replace")
            self.assertEqual((r.returncode, r.stdout), (2, b""))
            self.assertIsNone(re.search(r"9471|5183|Traceback|[A-Za-z]:\\", hata))
            self.assertIn("SSP-", hata)

    def test_girdi_metni_sayfada_calismaz(self):
        veri = copy.deepcopy(KISA)
        veri["gruplar"]["dizel"] = "</script><img src=x onerror=alert(1)>"
        veri["senaryolar"][1]["ad"] = "<!--<script>&amp;"
        sayfa = erken_report.dosyalar(veri)[1]["erken-uyari.html"].decode("utf-8")
        self.assertNotIn("<img", sayfa)
        self.assertNotIn("<!--", sayfa)
        self.assertEqual((sayfa.count("<script"), sayfa.count("</script>")), (2, 2))
        gomulu = sayfa.split('id="veri">')[1].split("</script>")[0]
        self.assertEqual(json.loads(gomulu)["adlar"]["grup"]["dizel"], "</script><img src=x onerror=alert(1)>")

    def test_sayfa_cevrimdisi_ve_kisisiz(self):
        for bayt in self.dosya.values():
            metin = bayt.decode("utf-8")
            self.assertIsNone(re.search(r"https?:|//[a-z]+\.|[A-Za-z]:\\|/Users/|\\Users|file:|[\w.]+@[\w-]+\.[a-z]{2,}", metin))
        sayfa = self.dosya["erken-uyari.html"].decode("utf-8")
        self.assertIn(self.out["deney"], sayfa)
        self.assertIn("default-src 'none'", sayfa)
        for yasak in ("innerHTML", "outerHTML", "insertAdjacent", "document.write", "eval(", "Function(", "fetch(", "XMLHttp", "WebSocket", "sendBeacon",
                      "localStorage", "<link", "<iframe", " src=", "@import", "url(", "@@VERI@@"):
            self.assertNotIn(yasak, sayfa)


if __name__ == "__main__":
    unittest.main()

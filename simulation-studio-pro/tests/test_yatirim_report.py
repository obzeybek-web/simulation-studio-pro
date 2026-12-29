"""Yatırım komutlarının kayıt, izin, bütünlük ve çevrimdışı sayfa kontrolleri. Hız için küçük örneği kullanır."""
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
import horizon
import lab
import rams_report
import rota_report
import yatirim_report
from site_plan import digest
from test_filo import KUCUK, degis

KISA = degis(KUCUK, duyarlilik__kosullar=[], teyit__tohumlar=[])


class YatirimKaydi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.once = copy.deepcopy(KISA)
        cls.out, cls.dosya = yatirim_report.dosyalar(KISA)

    def yaz(self, d, veri=KISA, ad="girdi.json"):
        p = Path(d) / ad
        p.write_text(veri if type(veri) is str else json.dumps(veri, ensure_ascii=False), encoding="utf-8")
        return ["--dosya", str(p), "--yerel-izin"]

    def test_komut_ve_butunluk(self):
        with tempfile.TemporaryDirectory() as d:
            klasor, ek = Path(d) / "Türkçe yatırım", self.yaz(d)
            yap, dogrula = ["yatirim", str(klasor), *ek], ["yatirim-dogrula", str(klasor), *ek]
            for kotu in (["yatirim-dogrula"], yap[:-1], ["yatirim", str(klasor), "--yerel-izin"], [*yap[:-1], "--yerel"], [*yap, "fazla"], dogrula,
                         ["yatirim", str(Path(d) / "yok" / "alt"), *ek]):
                with self.subTest(kotu=len(kotu)), self.assertRaises(ValueError):
                    lab.main(kotu)
            self.assertEqual([p.name for p in Path(d).iterdir()], ["girdi.json"])  # Reddedilen komut iz bırakmaz.
            r = lab.main(yap)
            self.assertEqual((r["karar"], r["secim"], r["siparis_yili"], r["devreye_giris_yili"], r["bugunku_maliyet_tl"]),
                             ("secildi", "d0-2", dict(torna2=2), dict(torna2=3), 10_492_495))
            self.assertEqual((r["lokomotif"], r["saha_onayi"], r["yatirim_onayi"], r["emniyet"], r["islem"]), ([3, 3, 4, 4, 4], False, False, "bekliyor", "oluşturuldu"))
            tekrar = lab.main(dogrula)
            self.assertEqual((tekrar["dosyalar"], tekrar["islem"]), (r["dosyalar"], "yeniden doğrulandı"))
            with self.assertRaises(ValueError):  # Var olan çıktının üstüne yazılmaz.
                lab.main(yap)
            with self.assertRaises(ValueError):  # Başka girdinin kaydı sayılmaz.
                lab.main(["yatirim-dogrula", str(klasor), *self.yaz(d, KISA | dict(tohum=9), "baska.json")])
            for ad in r["dosyalar"]:
                p = klasor / ad
                eski = p.read_bytes()
                for yeni in (eski.replace(b'"npv":10492495', b'"npv":10492494', 1), eski + b" ", eski.replace(b'"bekliyor"', b'"onaylandi"')):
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

    def test_eski_yatirim_komutu_korunur(self):
        """Argümansız ve seçenekli yatirim, önceki beş yıllık ufuk hesabını döndürür."""
        self.assertEqual(lab.main(["yatirim"]), horizon.calistir(["yatirim"]))
        self.assertEqual(lab.main(["yatirim", "--dosya", str(horizon.ORNEK), "--yerel-izin"]), horizon.plan(horizon.oku()))
        self.assertEqual({"yatirim", "yatirim yatirim1", "yatirim-dogrula yatirim1"} - set(lab.main([])["komutlar"]), set())

    def test_kazanan_yoksa_siparis_yazilmaz(self):
        with tempfile.TemporaryDirectory() as d:
            for no, (veri, durum) in enumerate(((degis(KISA, butce=[1] * 5), "uygulanamaz"), (degis(KISA, maliyet__isletme=None), "eksik"))):
                r = lab.main(["yatirim", str(Path(d) / str(no)), *self.yaz(d, veri)])
                self.assertEqual((r["karar"], r["secim"], r["siparis_yili"], r["devreye_giris_yili"], r["bugunku_maliyet_tl"]), (durum, None, None, None, None))
                self.assertIsNotNone(r["en_yakin"])

    def test_omur_ve_vardiya_komuttan(self):
        """Kısa ömürlü yatırımın son hizmet yılı komut çıktısında ve kayıtta yazar. Vardiyayı uzatan girdi iz bırakmadan reddedilir."""
        with tempfile.TemporaryDirectory() as d:
            r = lab.main(["yatirim", str(Path(d) / "kisa"), *self.yaz(d, degis(KISA, yatirimlar__0__omur_yil=3))])
            self.assertEqual((r["secim"], r["devreye_giris_yili"], r["son_hizmet_yili"], r["bugunku_maliyet_tl"]), ("d0-2", dict(torna2=3), dict(torna2=5), 14_838_944))
            uzun = degis(KISA, hatlar__0__acik=["06:00", "22:00"], yeniden_dagitim__degisim=[dict(tur="vardiya", ekip="E1", bas="06:00", son="22:00")])
            with self.assertRaisesRegex(ValueError, "uzatamaz"):
                lab.main(["yatirim", str(Path(d) / "uzun"), *self.yaz(d, uzun)])
            self.assertFalse((Path(d) / "uzun").exists())
        self.assertTrue(any("Yenileme varsayılmaz" in k for k in self.out["kurallar"]["karar"]))
        self.assertIn("Muhasebedeki amortisman süresi ayrıdır", self.dosya["yatirim.html"].decode("utf-8"))

    def test_kayit_kimligi_ve_surum(self):
        self.assertEqual({yatirim_report.PAKET, rams_report.PAKET, rota_report.PAKET, lab.VERSION}, {"0.12.3-dev"})
        kayit = json.loads(self.dosya["yatirim.json"])
        self.assertEqual(kayit, json.loads(json.dumps(self.out)))
        imza = kayit.pop("deney")
        self.assertEqual(digest(kayit), imza)
        self.assertEqual((kayit["girdi"], kayit["girdi_sha256"]), (KISA, digest(KISA)))
        self.assertEqual(KISA, self.once)
        kilit = json.loads((ROOT / "references/lock.json").read_text(encoding="utf-8"))
        self.assertEqual(kilit["version"], lab.VERSION)
        ozet = {x["file"]: x["sha256"] for x in kilit["files"]}
        self.assertTrue(all(ozet[ad] == o for ad, o in kayit["kod_sha256"].items()))
        self.assertGreaterEqual(set(kayit["kod_sha256"]), {"scripts/filo.py", "scripts/yatirim.py", "scripts/rams.py", "scripts/rota.py", "assets/yatirim.html", "assets/filo.js"})

    def test_ayri_sureclerde_ayni_bayt(self):
        with tempfile.TemporaryDirectory() as d:
            ek, baytlar = self.yaz(d), [self.dosya]
            for tohum in ("1", "77"):
                hedef = Path(d) / tohum
                r = subprocess.run([sys.executable, "-B", "-X", "utf8", str(ROOT / "scripts/lab.py"), "yatirim", str(hedef), *ek],
                                   capture_output=True, env={**os.environ, "PYTHONHASHSEED": tohum})
                self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
                self.assertNotIn(d.encode(), r.stdout)
                baytlar.append({p.name: p.read_bytes() for p in hedef.iterdir()})
            self.assertEqual(baytlar[0], baytlar[1])
            self.assertEqual(baytlar[1], baytlar[2])

    def test_bozuk_dosya_ve_saha_etiketi(self):
        ham = json.dumps(KISA)
        with tempfile.TemporaryDirectory() as d:
            for metin in (ham.replace('"sentetik"', '"saha"', 1), '{"sema":"filo-yatirim-1","sema":"filo-yatirim-1"}', "[]", "{", "NaN",
                          ham.replace('"tekrar": 10', '"tekrar": 1e1', 1), ham.replace('"tohum": 1', '"tohum": 1.0', 1), ham + " " * 33_000):
                with self.subTest(metin=metin[:20]), self.assertRaises(ValueError):
                    lab.main(["yatirim", str(Path(d) / "yeni"), *self.yaz(d, metin)])
            self.assertFalse((Path(d) / "yeni").exists())

    def test_girdi_metni_sayfada_calismaz(self):
        kotu = "</script><img src=x onerror=alert(1)>"
        veri = degis(KISA, yatirimlar__0__ad=kotu, stres__ad="<!--<script>&amp;", gorevler__0__ad="/*SAHNE*/ @@VERI@@")
        sayfa, temiz = (yatirim_report.dosyalar(v)[1]["yatirim.html"].decode("utf-8") for v in (veri, KISA))
        self.assertNotIn("<img", sayfa)
        self.assertEqual((sayfa.count("<script"), sayfa.count("</script>"), sayfa.count("<!--")), (temiz.count("<script"), 4, temiz.count("<!--")))
        gomulu = json.loads(sayfa.split('id="veri">')[1].split("</script>")[0])["girdi"]
        self.assertEqual((gomulu["yatirimlar"][0]["ad"], gomulu["gorevler"][0]["ad"]), (kotu, "/*SAHNE*/ @@VERI@@"))

    def test_sayfa_cevrimdisi_ve_kisisiz(self):
        sayfa = self.dosya["yatirim.html"].decode("utf-8")
        varlik = ROOT / "assets"
        ucuncu = (varlik / "LICENSE-three.txt").read_text(encoding="utf-8"), (varlik / "three.min.js").read_text(encoding="utf-8")
        kendi = sayfa
        for metin in ucuncu:  # Üçüncü taraf paket değiştirilmeden gömülür. Kendi kodumuz ayrıca taranır.
            self.assertEqual(sayfa.count(metin), 1)
            kendi = kendi.replace(metin, "")
        for metin in (kendi, self.dosya["yatirim.json"].decode("utf-8")):
            self.assertIsNone(re.search(r"https?:|//[a-z]+\.|[A-Za-z]:\\|/Users/|\\Users|file:", metin))
        self.assertIsNone(re.search(r"[A-Za-z]:\\\\?Users|/Users/|/home/", sayfa))
        self.assertIn(self.out["deney"], sayfa)
        self.assertIn("default-src 'none'", sayfa)  # Ağ, resim, yazı tipi ve çerçeve tarayıcıda da kapalıdır.
        for yasak in ("innerHTML", "outerHTML", "insertAdjacent", "document.write", "eval(", "Function(", "fetch(", "XMLHttp", "WebSocket", "sendBeacon",
                      "localStorage", "<link", "<iframe", " src=", "@import", "url(", "/*VENDOR*/", "/*SAHNE*/", "@@VERI@@"):
            self.assertNotIn(yasak, kendi)

    def test_sayfa_baglantilari_ve_kimlikleri(self):
        """Her kimlik tektir. Etiket, açıklama ve iç bağlantıların hedefi sayfada vardır."""
        govde = (ROOT / "assets/yatirim.html").read_text(encoding="utf-8").split("<script>")[0]
        kimlik = re.findall(r'\sid="([^"]+)"', govde)
        self.assertEqual(len(kimlik), len(set(kimlik)))
        hedef = [x for m in re.findall(r'\s(?:for|aria-labelledby|aria-describedby|aria-controls)="([^"]+)"', govde) for x in m.split()] + re.findall(r'href="#([^"]+)"', govde)
        self.assertTrue(hedef)
        self.assertEqual(set(hedef) - set(kimlik), set())
        self.assertIn('<html lang="tr">', govde)


if __name__ == "__main__":
    unittest.main()

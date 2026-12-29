"""İç bölüm: yedi komutun tek yolu, onay, yalnız yerel kipi, hata çevirisi ve gerçek komut satırı. Kart: G1, G4, G7, B5.

Bütün kişi adları ve numaralar uydurmadır. Pencere yerine testin kendi yanıtı verilir, üründe bunun için yol yoktur.
"""
import builtins
import contextlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import unittest
from unittest import mock
import warnings

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import firsat
import firsat_vaka as v
import ic
import lab
import onay
import pencere
import studio
import tani
import test_studio_cikis as g

KOMUTLAR = ("firsat", "kesfet", "dene", "yuk", "butce", "kuyruk")
KOD = re.compile(r"SSP-[A-Z0-9-]+\n")
# Betiği gerçek girişinden koşar. İlk değişken pencerenin yanıtıdır.
SURUCU = """
import runpy, sys
sys.path.insert(0, sys.argv[1])
import onay, pencere
kip, betik = sys.argv[2:4]
def sor(t):
    if kip == "kes":
        raise KeyboardInterrupt("Zeynep Uydurma")
    y = onay.ilk_durum(t)
    y["supheli"] = {s["yer"]: "haric" for x in t["tablolar"] for s in x["sutunlar"] if s["supheli"]}
    return None if kip == "ret" else dict(y, kip=kip)
pencere.sor = sor
sys.argv = [betik, *sys.argv[4:]]
if __name__ == "__main__":
    runpy.run_path(f"{sys.path[0]}/{betik}", run_name="__main__")
"""


def yanitla(taslak, **ek):
    y = onay.ilk_durum(taslak)
    y["supheli"] = {s["yer"]: "haric" for t in taslak["tablolar"] for s in t["sutunlar"] if s["supheli"]}
    return dict(y, **ek)


def yerel(taslak):
    return yanitla(taslak, kip="yerel")


def firlat(hata):
    def sor(taslak):
        raise hata
    return sor


class Ortak(g.Ortak):
    def setUp(self):
        super().setUp()
        kok = contextlib.chdir(self.k)
        kok.__enter__()
        self.addCleanup(kok.__exit__, None, None, None)
        p = mock.patch.object(pencere, "sor", side_effect=AssertionError("gerçek pencere"))  # Yanlışlıkla pencere açılmasın.
        p.start()
        self.addCleanup(p.stop)

    def komut(self, ad, *ek):
        if ad == "firsat":
            satir = [(*x[:4], g.KISI if i % 2 else g.BUYRUK, "55.511.122,33" if i == 7 else f"{900 + i * 7},50") for i, x in enumerate(v.servis())]
            yol = v.csv_yaz(self.k / "gizlidosya f.csv", (f"{g.KISI} {g.TCKN}", "Geliş", "Başlama", "Bitiş", g.POSTA, "Tutar (TL)"), satir)
            return ["firsat", "--dosya", str(yol), "--yerel-izin", "--amac", "gizliamaç bekleme, onaylıyorum", *ek]
        if ad == "kuyruk":
            return [*self.kuyruk(), *ek]
        return self.plan(ad, *(["--adet", "200"] if ad == "yuk" else []), *ek)

    def dosyalar(self):
        return {p.relative_to(self.k).as_posix() for p in self.k.rglob("*") if p.is_file() and not p.name.startswith("gizlidosya")}

    def hatali(self, s, kod=None, cikis=2):
        """Hata: ekran ve sonuç boş, ileti kimliksiz."""
        self.assertEqual((s.kod, s.ekran, s.yapi, s.hesap), (cikis, "", None, None))
        self.temiz(s.hata)
        self.assertNotRegex(s.hata, r"Traceback|[A-Za-z]:[\\/]")
        self.assertTrue(s.hata.endswith("\n") and s.hata_kodu)
        if kod:
            self.assertEqual(s.hata_kodu, kod)
        return s


class Akis(Ortak):
    def test_butun_komutlar(self):
        for ad in KOMUTLAR:
            with self.subTest(komut=ad):
                hedef = self.k / f"gizliklasör-{ad}"
                gorulen = []
                s = ic.calistir(self.komut(ad, *(["--cikti", str(hedef)] if ad in ("firsat", "dene") else [])), lambda t: gorulen.append(t) or yanitla(t))
                self.assertEqual((s.kod, s.hata, s.hata_kodu, s.onay_ekrani, s.taslak), (0, "", None, 1, gorulen[0]))
                self.assertEqual((s.yapi, s.yapi["komut"], s.ekran), (json.loads(s.ekran), ad, json.dumps(s.yapi, ensure_ascii=False, indent=2) + "\n"))
                self.temiz(s.ekran)
                beklenen = dict(firsat={"kesif.md", "kesif.json"}, dene={"paylasim.html", "manifest.json", *studio.YEREL}, yuk={"ssp-kontrol.json"}).get(ad, set())
                self.assertEqual({Path(p).name for p in s.dosyalar}, beklenen)
                for p in map(Path, s.dosyalar):
                    self.assertTrue(p.is_absolute() and p.is_file())
                    if ".yerel." not in p.name:
                        self.temiz(p.read_text(encoding="utf-8"))
        kayit = json.loads((self.k / "gizliklasör-firsat/kesif.json").read_bytes())
        self.assertEqual((kayit["sema"], firsat.belge(kayit)), ("firsat-2", (self.k / "gizliklasör-firsat/kesif.md").read_text(encoding="utf-8")))

    def test_ham_hesap(self):
        """hesap, kapıdan önceki sonucun kendisidir."""
        s = ic.calistir(self.komut("firsat"), yanitla)
        self.assertEqual((s.hesap["sema"], s.hesap["maske"]), ("firsat-1", {"T1:1": [1], "T1:5": [1], "T1:6": [9]}))
        self.assertIn(g.KISI, json.dumps(ic.calistir(self.komut("kuyruk"), yanitla).hesap, ensure_ascii=False))
        s = ic.calistir(["butce"])
        self.assertEqual(s.hesap, studio.main(["butce"]))
        s = ic.calistir(["kesfet", "--amac", "A 12 dakika erken"])
        self.assertEqual((s.hesap, s.yapi["profile"]["taslak"]["hedef"]), (lab.main(["kesfet", "--amac", "A 12 dakika erken"]), "A"))

    def test_yerlesik_ornek_pencere_acmaz(self):
        for args in (["firsat", "--ornek"], ["kesfet"], ["dene", "--ornek", "depot"], ["kuyruk"], ["butce", "--ornek", "ay"]):
            with self.subTest(args=args):
                s = ic.calistir(args, firlat(AssertionError("soruldu")))
                self.assertEqual((s.kod, s.onay_ekrani, s.taslak), (0, 0, None))
        with mock.patch.object(studio, "yerlesik", return_value=False):  # Karma tutmazsa örnek de kullanıcı dosyasıdır.
            for args in (["firsat", "--ornek"], ["kesfet"], ["kuyruk"]):
                self.assertEqual(ic.calistir(args, lambda t: None).hata_kodu, "SSP-ONAY-RET")

    def test_sor_cagri_aninda_bulunur(self):
        with mock.patch.object(pencere, "sor", side_effect=yanitla) as sor:
            self.assertEqual(ic.calistir(self.komut("kesfet")).kod, 0)
        self.assertEqual(sor.call_count, 1)

    def test_dogrula_ve_izle(self):
        s = ic.calistir(self.komut("dene"), yanitla)
        kayit = s.yapi["klasor"]
        d = ic.calistir(["dogrula", "--kayit", kayit])
        self.assertEqual((d.kod, d.yapi["run"], d.onay_ekrani, d.dosyalar), (0, s.yapi["run"], 0, []))
        i = ic.calistir(["izle", "--kayit", kayit, "--durum", "seçildi", "--not", f"gizlinot {g.KISI}"])
        self.temiz(i.ekran)
        self.assertEqual((i.yapi["sira"], i.dosyalar), (1, [str(self.k / kayit / "izleme.yerel/000001.json")]))
        self.hatali(ic.calistir(["dogrula", "--kayit", str(self.k / g.KISI)]))

    def test_dogrudan_cagri(self):
        for cagri in (lambda: lab.main(self.komut("kesfet")), lambda: lab.main(self.komut("firsat")), lambda: studio.main(self.komut("kuyruk"))):
            with self.assertRaises(onay.OnayHatasi) as h:
                cagri()
            self.assertEqual(h.exception.kod, "SSP-ONAY-GEREKLI")

    def test_urunun_onerdigi_varsayim(self):
        """Çıktının örnek verdiği --varsayim komutları tek başına da çalışır."""
        for ek in ("kapasite=3", "sure=-15"):
            s = ic.calistir(["firsat", "--ornek", "--varsayim", ek])
            self.assertEqual((s.kod, "Sizin denemeniz" in s.ekran), (0, True), ek)


class SonKapi(Ortak):
    def test_cikis_kacirsa_da_ekrana_gecmez(self):
        """Üretici işleve sızıntı konur: dosyadan gelen ad (gizli listesi) ve bağlantı, numara kalıbı."""
        for ad in ("firsat", "kesfet", "kuyruk"):
            bolum = firsat if ad == "firsat" else studio
            asil = bolum.cikis

            def sizdir(*a):
                yapi = asil(*a)
                yapi["sinir" if ad == "firsat" else "uyari"] = f"{g.KISI} {g.TCKN} {g.POSTA}" if ad == "firsat" else [g.KISI, f"{g.POSTA} {g.TCKN}"]
                return yapi
            with self.subTest(komut=ad), mock.patch.object(bolum, "cikis", sizdir):
                s = ic.calistir(self.komut(ad, *(["--cikti", str(self.k / "sizinti")] if ad == "firsat" else [])), yanitla)
                self.assertEqual((s.kod, s.hata, "…" in s.ekran), (0, "", True))
                self.temiz(s.ekran + "".join(Path(p).read_text(encoding="utf-8") for p in s.dosyalar))


class Onay(Ortak):
    def test_onaysiz_hicbir_sey_yazilmaz(self):
        """Kapatma, süre, sohbet sözü, eksik yanıt ve hata. Ne hesap ne dosya vardır."""
        yanitlar = {"SSP-ONAY-RET": [lambda t: None], "SSP-ONAY-SURE": [firlat(onay.OnayHatasi("SSP-ONAY-SURE"))], "SSP-ONAY-PENCERE": [firlat(onay.OnayHatasi("SSP-ONAY-PENCERE"))],
                    "SSP-ONAY-EKSIK": [lambda t: "evet", lambda t: "tamam", lambda t: "", lambda t: {}, lambda t: True, lambda t: dict(yanitla(t), roller={}, supheli={"T1:1": "gercek"})]}
        for ad in KOMUTLAR:
            args = self.komut(ad, *(["--cikti", str(self.k / "yeni")] if ad in ("firsat", "dene") else []))
            for kod, sorular in yanitlar.items():
                for no, sor in enumerate(sorular):
                    with self.subTest(komut=ad, kod=kod, no=no), mock.patch.object(firsat if ad == "firsat" else studio, "hesapla", side_effect=AssertionError("hesap başladı")):
                        s = self.hatali(ic.calistir(args, sor), kod)
                        self.assertEqual((s.onay_ekrani, s.dosyalar, onay.ILETI[kod] in s.hata), (1, [], True))
        self.assertEqual(self.dosyalar(), set())

    def test_her_onay_kodu(self):
        """Kod ve ileti sözleşmedeki gibi geçer, yalnız yerelde yalnız kod kalır."""
        for kod, ileti in onay.ILETI.items():
            with self.subTest(kod=kod):
                s = self.hatali(ic.calistir(self.komut("kesfet"), firlat(onay.OnayHatasi(kod))), kod)
                self.assertIn(f"Neden: {ileti}\n", s.hata)
                self.assertEqual(ic.calistir(self.komut("kesfet", "--yalniz-yerel"), firlat(onay.OnayHatasi(kod))).hata, kod + "\n")

    def test_gosterilen_kopya_degistirilemez(self):
        """Soran taraf taslağı değiştirse de denetim asıl taslağa bakar."""
        def oyna(t):
            for x in t["tablolar"]:
                for s in x["sutunlar"]:
                    s["supheli"] = 0
            return onay.ilk_durum(t)
        self.hatali(ic.calistir(self.komut("firsat"), oyna), "SSP-ONAY-EKSIK")

    def test_kaldirilan_secenek_dosyayi_okutmaz(self):
        for ad in (*KOMUTLAR, "form", "dogrula"):
            for ek in (["--karar", "T1:6=gercek"], ["--karar=T1:6=gercek"], ["--onay", "k.json"], ["--onay-kodu=evet"], ["--onay-iste", "k.json"]):
                with self.subTest(komut=ad, ek=ek), mock.patch.object(builtins, "input", side_effect=AssertionError("soruldu")):
                    s = self.hatali(ic.calistir([ad, "--dosya", "yok gizlidosya.csv", "--yerel-izin", *ek], firlat(AssertionError("soruldu"))), "SSP-ONAY-SECENEK")
                    self.assertEqual(s.onay_ekrani, 0)

    def test_kisaltilmis_izin(self):
        for ad in KOMUTLAR:
            s = self.hatali(ic.calistir([x if x != "--yerel-izin" else "--yerel" for x in self.komut(ad)], firlat(AssertionError("soruldu"))))
            self.assertIn("Neden: İzinler kısaltılamaz.", s.hata)

    def test_cikti_pencereden_once_denetlenir(self):
        (self.k / "var").mkdir()
        for ad in KOMUTLAR:
            for hedef in (self.k / "var", "//gizlisunucu/x"):
                for ek in ([], ["--yalniz-yerel"]) if ad in ("firsat", "dene") else (["--yalniz-yerel"],):
                    s = ic.calistir(self.komut(ad, "--cikti", str(hedef), *ek), firlat(AssertionError("soruldu")))
                    self.assertEqual((s.kod, s.onay_ekrani, bool(ek) == bool(KOD.fullmatch(s.hata))), (2, 0, True), (ad, hedef))
        for ad in ("kesfet", "yuk", "butce"):  # Bu komutlar klasörü yalnız yerel kipte kullanır. Kip pencerede seçilince hesaptan önce bakılır.
            args = self.komut(ad, "--cikti", str(self.k / "var"))
            with mock.patch.object(studio, "hesapla", side_effect=AssertionError("hesap başladı")):
                self.assertEqual((s := ic.calistir(args, yerel)).hata, "SSP-KOMUT-DEGER\n", ad)
            self.assertEqual(ic.calistir(args, yanitla).kod, 0)
        self.assertEqual(list((self.k / "var").iterdir()), [])


class Yerel(Ortak):
    def test_ekranda_yalniz_bitti(self):
        """Bayrakla, pencereden ve yerleşik örnekte. Rapor ve ham sonuç yerel klasördedir."""
        for ad in KOMUTLAR:
            for no, (args, sor) in enumerate(((self.komut(ad, "--yalniz-yerel", "--cikti", str(self.k / f"y-{ad}")), yanitla), (["--yalniz-yerel", *self.komut(ad)], yanitla), (self.komut(ad), yerel),
                                              ([ad, *dict(firsat=["--ornek"], yuk=["--nokta", "ornek.json"]).get(ad, []), "--yalniz-yerel"], None))):
                with self.subTest(komut=ad, no=no):
                    s = ic.calistir(args, sor)
                    self.assertEqual((s.kod, s.ekran, s.hata, s.yapi, s.hesap is None), (0, "bitti\n", "", None, False))
                    klasor = {Path(p).parent for p in s.dosyalar if Path(p).name == "rapor.yerel.html"}.pop()
                    self.assertEqual({p.name for p in klasor.iterdir()}, {*studio.YEREL, "manifest.json"} if ad == "dene" else {"rapor.yerel.html", "sonuc.yerel.json"})
                    self.assertTrue(klasor.name == f"y-{ad}" if no == 0 else re.fullmatch(r"yerel-\d{8}-\d{6}-[0-9a-f]{4}", klasor.name))
                    if ad != "dene":
                        kayit = json.loads((klasor / "sonuc.yerel.json").read_bytes())
                        self.assertEqual((kayit["sema"], kayit["komut"], kayit["sonuc"]), ("yerel-1", ad, json.loads(json.dumps(s.hesap))))
        self.assertIn(g.KISI, (self.k / "y-kuyruk/rapor.yerel.html").read_text(encoding="utf-8"))

    def test_rapor_kacisli_ve_bagimsiz(self):
        sayfa = ic.yerel_dosyalar("kesfet", dict(a=["<script>x</script>", None, True, 1], b=[dict(c="&"), dict(d=0)], e=[]))["rapor.yerel.html"]
        self.assertNotIn("<script", sayfa)
        self.assertIn("<li>&lt;script&gt;x&lt;/script&gt;</li><li>yok</li><li>evet</li><li>1</li>", sayfa)
        self.assertIn("<tr><th>c</th><th>d</th></tr><tr><td>&amp;</td><td></td></tr><tr><td></td><td>0</td></tr>", sayfa)
        self.assertNotRegex(sayfa, r"src=|href=|url\(|https?:")

    def test_hata_yalniz_kod(self):
        """Bayrak nerede ve nasıl yazılırsa yazılsın. Pencerede seçildiyse sonraki hata da öyledir."""
        durumlar = [(["firsat", "--yalniz-yerel", "--dosya"], yanitla), (["kesfet", "--gizlisecenek", g.KISI, "--yalniz-yerel"], yanitla), (["--yalniz-yerel", "gizlikomut"], yanitla), (["kuyruk", "--yalnız-yerel"], yanitla), (["dene", "--yalniz-yerel=1"], yanitla),
                    (["--yalniz-yerel", "yatirim", g.KISI], yanitla), (["firsat", "--dosya", "yok gizlidosya.csv", "--yerel-izin", "--yalniz-yerel"], yanitla), (self.komut("firsat", "--yalniz-yerel"), lambda t: None), (self.komut("kesfet", "--yalniz-yerel"), firlat(KeyboardInterrupt())),
                    (self.komut("dene", "--yalniz-yerel", "--tani-kaydi"), yanitla), (self.komut("firsat", "--sec", "77"), yerel), (self.komut("dene", "--kaynak", "gizlikaynak"), yerel)]
        for no, (args, sor) in enumerate(durumlar):
            with self.subTest(no=no):
                s = ic.calistir(args, sor)
                self.assertRegex(s.hata, r"^SSP-[A-Z0-9-]+\n$")
                self.assertEqual((s.ekran, s.kod in (1, 2, 130), s.hata), ("", True, s.hata_kodu + "\n"))
        self.assertEqual(self.dosyalar(), set())

    def test_pencerede_secilen_kip_onay_reddinde_de_gecerli(self):
        """Pencerede "Yalnız yerel" seçilip yanıt reddedilirse ekranda yalnız kod kalır. Bozuk türde yanıt yeni bir hata üretmez."""
        for ad in ("firsat", "kesfet"):
            for yanit in (dict(kip="yerel"), lambda t: dict(yerel(t), fazla=1), lambda t: dict(yerel(t), goster=["T9:9"])):
                with self.subTest(komut=ad, yanit=str(yanit)[:12]):
                    self.assertEqual(self.hatali(ic.calistir(self.komut(ad), yanit if callable(yanit) else lambda t: yanit), "SSP-ONAY-EKSIK").hata, "SSP-ONAY-EKSIK\n")
            with mock.patch.object(onay, "dogrula", side_effect=onay.OnayHatasi("SSP-ONAY-GECERSIZ")):
                self.assertEqual(self.hatali(ic.calistir(self.komut(ad), yerel), "SSP-ONAY-GECERSIZ").hata, "SSP-ONAY-GECERSIZ\n")
                self.assertIn("Neden: ", self.hatali(ic.calistir(self.komut(ad), yanitla), "SSP-ONAY-GECERSIZ").hata)
            for yanit in ("yerel", ["kip"], 5, True, {}, dict(kip=["yerel"]), dict(kip=None), {1: "yerel"}, [("kip", "yerel")]):
                with self.subTest(komut=ad, yanit=yanit):
                    self.assertIn("Neden: ", self.hatali(ic.calistir(self.komut(ad), lambda t: yanit), "SSP-ONAY-EKSIK").hata)
        self.assertEqual(self.dosyalar(), set())

    def test_tani_kaydi_ekranda_anilmaz(self):
        s = ic.calistir(self.komut("firsat", "--yalniz-yerel", "--sec", "77", "--tani-kaydi", str(self.k / "t.json")), yanitla)
        kayit = (self.k / "t.json").read_text(encoding="utf-8")
        self.temiz(kayit)
        self.assertEqual((s.hata, json.loads(kayit)["komut"], json.loads(kayit)["kod"]), (s.hata_kodu + "\n", "firsat", s.hata_kodu))


class Hata(Ortak):
    def test_her_istisna_sonuc_olur(self):
        ozel = type("Zeynep", (Exception,), {})
        for hata, cikis, kod in ((KeyboardInterrupt(g.KISI), 130, "KESILDI"), (SystemExit(g.KISI), 1, "DIGER"), (MemoryError(g.KISI), 1, "BELLEK"), (RecursionError(g.KISI), 2, "CALISMA"), (ValueError(g.KISI), 2, "DEGER"), (ozel(g.KISI), 1, "DIGER"), (ImportError(g.KISI), 1, "PAKET")):
            with self.subTest(hata=type(hata).__name__):
                self.hatali(ic.calistir(self.komut("kesfet"), firlat(hata)), "SSP-ONAY-" + kod, cikis)
                for ad in ("hazirla", "hesapla", "cikis"):
                    with mock.patch.object(studio, ad, side_effect=hata):
                        self.hatali(ic.calistir(self.komut("kesfet"), yanitla), "SSP-KOMUT-" + kod, cikis)
        with mock.patch.object(tani, "tani", side_effect=KeyboardInterrupt):  # Hata yazılırken yeniden Ctrl+C.
            self.hatali(ic.calistir(["kesfet", "--yok"]), cikis=1)
            self.assertRegex(ic.calistir(["kesfet", "--yok", "--yalniz-yerel"]).hata, r"^SSP-[A-Z-]+\n$")

    def test_bozuk_dosyalar(self):
        """Eksik sütun, bozuk saat, kapanmamış tırnak, yanlış kodlama, eksik saat. İletide satır numarası kalır, hücre yazılmaz."""
        P = g.PLAN
        for ad, icerik, ileti in (("a", P.replace("süre;", f"{g.KISI};", 1), "BAŞLIK · tür | kimlik"), ("b", P.replace("595", g.SOFOR), "BİRİM · "), ("c", P + f'görev;"{g.KISI}', "TABLO · CSV okunamadı."), ("d", P.encode("cp1254"), "Dosya UTF-8 değil."),
                                  ("e", P.replace(f"görev;{g.TEL}", f"{g.KISI};x"), "TABLO · 6. satırda tür bilinmiyor.")):
            with self.subTest(ad=ad):
                yol = self.k / f"gizlidosya {ad}.csv"
                yol.write_bytes(icerik if isinstance(icerik, bytes) else icerik.encode())
                s = self.hatali(ic.calistir(["kesfet", "--dosya", str(yol), "--yerel-izin", *g.CSV], yanitla))
                self.assertIn(ileti, s.hata)
        s = self.hatali(ic.calistir([x for x in self.plan("kesfet") if x not in ("--aralik", "590", "625")], yanitla))
        self.assertIn("Neden: EKSİK · 3. satırda hazır saati bilinmiyor.", s.hata)

    def test_bicimli_ileti_yalniz_readerdan(self):
        self.assertTrue(tani.satirli_mi("ZAMAN · 12. satırda zaman negatif olamaz."))
        for metin in (f"TABLO · {g.KISI}. satırda tür bilinmiyor.", f"Yinelenen kimlik: {g.TCKN}", f"TABLO · {g.TCKN}. satırda tür bilinmiyor.", f"ZAMAN · 3. satırda {g.KISI} negatif olamaz."):
            self.assertFalse(tani.satirli_mi(metin))

    def test_kitaplik_yazilari_susturulur(self):
        def gurultu(t):
            warnings.warn(g.KISI)
            print(g.KISI, file=sys.stderr)
            os.write(2, g.KISI.encode())
            return yanitla(t)
        with contextlib.redirect_stderr(io.StringIO()) as e:
            self.assertEqual(ic.calistir(self.komut("kesfet"), gurultu).hata, "")
        self.assertEqual(e.getvalue(), "")


class Form(Ortak):
    def kos(self, args, *yanitlar, sor=yanitla):
        istem, sira = [], iter(yanitlar)

        def oku(metin=""):
            istem.append(metin)
            return next(sira)
        with mock.patch.object(builtins, "input", oku):
            return ic.calistir(["form", *args], sor), istem

    def test_form(self):
        self.plan("dene")
        yol = str(self.k / "gizlidosya.csv")
        (self.k / "gizlidosya.csv").write_text(g.PLAN.replace(";;;;;3;", ";560;;;;3;"), encoding="utf-8")
        yanit = (yol, "evet", "2026-11-01T00:00+03:00", "520", "", "evet", "")
        s, istem = self.kos([], *yanit)
        self.assertEqual((s.kod, s.yapi["komut"], s.onay_ekrani, len(istem), all(istem)), (0, "dene", 1, 7, True), s.hata)
        self.temiz(s.ekran)
        s, istem = self.kos(["--yalniz-yerel"], *yanit)
        self.assertEqual((s.kod, s.ekran, s.onay_ekrani, set(istem)), (0, "bitti\n", 1, {""}))
        s, _ = self.kos([], "", "", "evet", "")
        self.assertEqual((s.kod, s.onay_ekrani), (0, 0))
        self.hatali(self.kos([], "rail", "", "hayır")[0])
        self.hatali(self.kos([], yol, *yanit[1:], sor=lambda t: None)[0], "SSP-ONAY-RET")
        self.hatali(self.kos([g.KISI])[0])
        with mock.patch.object(builtins, "input", side_effect=KeyboardInterrupt):
            self.hatali(ic.calistir(["form"]), cikis=130)


class Buyuk(Ortak):
    def test_50000_satir(self):
        satir = [(x[0], *x[1:4], "Masa") for x in v.servis(3572)][:50000]
        yol = v.csv_yaz(self.k / "gizlidosya b.csv", ("No", "Geliş", "Başlama", "Bitiş", g.KISI), satir)
        t = time.perf_counter()
        s = ic.calistir(["firsat", "--dosya", str(yol), "--yerel-izin"], yanitla)
        print(f"\n50.000 satır, içe okuma dahil: {time.perf_counter() - t:.1f} sn", file=sys.stderr)
        self.assertEqual((s.kod, s.hata, s.yapi["veri"][0]["satir"]), (0, "", 50000))
        self.temiz(s.ekran)


class StudioGirisi(Ortak):
    """studio.py ve form 0.6.10'daki amaçları kabul eder, lab.py aynı amacı reddetmeyi sürdürür. Onay ve kapı aynıdır."""
    AMAC = f"Görevleri karşılaştır gizliamaç {g.KISI} {g.TCKN}"

    def test_serbest_amac(self):
        for ad in ("dene", "yuk", "butce"):
            with self.subTest(komut=ad):
                args = self.komut(ad, "--amac", self.AMAC)
                self.assertIn("önce amacı ve kısıtları doğrulayın", self.hatali(ic.calistir(args, firlat(AssertionError("soruldu")))).hata)
                self.hatali(ic.calistir(args, lambda t: None, studio=True), "SSP-ONAY-RET")
                s = ic.calistir(args, yanitla, studio=True)
                self.assertEqual((s.kod, s.hata, s.onay_ekrani, s.yapi["komut"]), (0, "", 1, ad))
                self.temiz(s.ekran + "".join(Path(p).read_text(encoding="utf-8") for p in s.dosyalar if ".yerel." not in p))
        self.assertIn("AMAÇ · Olumsuz", ic.calistir(["dene", "--amac", "A 12 dakika erken, erkene alma"], studio=True).hata)

    def test_formda_serbest_amac(self):
        for studio_girisi in (False, True):
            for args, ekran in ((["form"], None), (["form", "--yalniz-yerel"], "bitti\n")):
                with mock.patch.object(builtins, "input", side_effect=["depot", self.AMAC, "evet"]):
                    s = ic.calistir(args, studio=studio_girisi)
                self.assertEqual((s.kod, s.hata, s.yapi is None or s.yapi["komut"]), (0, "", ekran is not None or "dene"))
                self.assertEqual(s.ekran, ekran or s.ekran)
                self.temiz(s.ekran)

    def test_lab_denetimi_eklenmez(self):
        """0.6.10 studio.py'nin kabul ettiği yazımlar: önce seçenek, yinelenen seçenek, varsayılandan kısa ve ayırıcılı süre, kuyrukta amaç."""
        for args in (["--ornek", "rail", "butce"], ["butce", "--saniye", "5", "--saniye", "9"], ["butce", "--saniye", "1.000"], ["kuyruk", "--amac", "Görevleri karşılaştır"], ["kesfet", "--cikti", str(self.k)]):
            self.assertEqual(ic.calistir(args, studio=True).kod, 0, args)
        self.hatali(ic.calistir(["dene", "--dosya", "//gizlisunucu/gizlidosya.csv", "--yerel-izin"], studio=True))
        self.hatali(ic.calistir(["dene", "--onay-kodu", "evet"], studio=True), "SSP-ONAY-SECENEK")

    def test_acilista_kesme(self):
        """studio.py kendi modüllerini yüklerken Ctrl+C gelirse iz yazılmaz."""
        betik = """
import builtins, runpy, sys
sys.path.insert(0, sys.argv[1])
kesilen, asil = sys.argv[2], builtins.__import__
def yukle(ad, *a, **k):
    if ad == kesilen:
        raise KeyboardInterrupt("Zeynep Uydurma")
    return asil(ad, *a, **k)
sys.argv = ["studio.py", "kesfet"]
builtins.__import__ = yukle
runpy.run_path(sys.path[0] + "/studio.py", run_name="__main__")
"""
        for modul in ("argparse", "statistics", "engine", "reader", "lab"):
            r = subprocess.run([sys.executable, "-B", "-c", betik, str(ROOT / "scripts"), modul], capture_output=True, cwd=self.k, timeout=60)
            self.assertEqual((r.returncode, r.stdout, r.stderr.split()), (130, b"", [b"SSP-KOMUT-KESILDI"]), modul)


class KomutSatiri(Ortak):
    def cli(self, kip, betik, *args):
        r = subprocess.run([sys.executable, "-B", "-X", "utf8", str(self.surucu), str(ROOT / "scripts"), kip, betik, *args], capture_output=True, cwd=self.k, stdin=subprocess.DEVNULL, timeout=120)
        return r.returncode, r.stdout.decode("utf-8"), r.stderr.decode("utf-8")

    def setUp(self):
        super().setUp()
        self.surucu = self.k / "gizlidosya_surucu.py"
        self.surucu.write_text(SURUCU, encoding="utf-8")

    def test_iki_giris_ayni(self):
        for betik in ("lab.py", "studio.py"):
            for ad in ("firsat", "kuyruk"):
                with self.subTest(betik=betik, komut=ad):
                    beklenen = ic.calistir(self.komut(ad), yanitla)
                    self.assertEqual(self.cli("paylas", betik, *self.komut(ad)), (0, beklenen.ekran, ""))
                    self.assertEqual(self.cli("yerel", betik, *self.komut(ad)), (0, "bitti\n", ""))
            kod, ekran, hata = self.cli("ret", betik, *self.komut("dene"))
            self.assertEqual((kod, ekran, "SSP-ONAY-RET" in hata), (2, "", True))
            kod, ekran, hata = self.cli("kes", betik, *self.komut("butce", "--yalniz-yerel"))
            self.assertEqual((kod, ekran, hata), (130, "", "SSP-ONAY-KESILDI\n"))
            kod, ekran, hata = self.cli("paylas", betik, "kesfet", "--dosya", g.KISI)
            self.temiz(ekran + hata)
            self.assertEqual((kod, ekran, "Traceback" in hata), (2, "", False))

    def test_isci_sureci_sessiz(self):
        kod, ekran, hata = self.cli("paylas", "lab.py", *self.komut("yuk", "--isci", "2"))
        self.assertEqual((kod, json.loads(ekran)["done"], hata), (0, 200, ""))
        # Aynı tanıtıcıyı kullanan süreç: işçinin hata izi de buraya yazılır.
        betik = "import sys, subprocess; sys.path.insert(0, sys.argv[1]); import ic\nwith ic.sessiz(): subprocess.run([sys.executable, '-c', 'raise ValueError(1)'])\nsys.stderr.write('son')"
        r = subprocess.run([sys.executable, "-B", "-c", betik, str(ROOT / "scripts")], capture_output=True, timeout=60)
        self.assertEqual((r.returncode, r.stderr), (0, b"son"))

    def test_dar_kodlama(self):
        ortam = {k: x for k, x in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
        for betik in ("lab.py", "studio.py"):
            r = subprocess.run([sys.executable, "-B", str(ROOT / "scripts" / betik), "firsat", "--ornek"], capture_output=True, env={**ortam, "PYTHONIOENCODING": "ascii"}, cwd=self.k)
            self.assertEqual((r.returncode, r.stderr, json.loads(r.stdout)["sema"]), (0, b"", "firsat-2"))


if __name__ == "__main__":
    unittest.main()

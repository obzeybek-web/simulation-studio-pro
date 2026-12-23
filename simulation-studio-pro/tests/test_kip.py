"""B ve C kipleri: açılma koşulu, bütçe, süre ve bellek koruması, ek tekrar, dondurma ve bağımsız teyit."""
from itertools import count
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import kip
import lab
import olcer
import yatirim
import yatirim_report
from site_plan import digest
from test_filo import KUCUK, ORNEK, degis

SADE = degis(KUCUK, duyarlilik__kosullar=[], teyit__tohumlar=[])  # Arıza yok, her gelecek aynıdır.
RAST = degis(SADE, turler__0__ariza_10000_saat=[20] * 5, hizmet=dict(asgari_zamaninda_bp=9700, stres_asgari_bp=9000))  # Arızalı, d0-2 ile d0-1 yakın.
KISA_C = dict(degerlendirme=1_000)


def sahte_saat(adim):
    """Her bakışta adim kadar ilerleyen saat. Süre koruması makine hızına bağlı olmadan sınanır."""
    c = count()
    return SimpleNamespace(perf_counter=lambda: next(c) * adim)


def ornekle(veri, M, planlar, n):
    """Kip kodunu kullanmadan ilk n gelecek. Döner: plan ağacı ve ham sayımlar."""
    agac = yatirim.agac(M, planlar)
    isler, adlar = yatirim.dagit(veri, [("x", (), agac[0], M["tohum"], n)])
    return agac, yatirim.topla(adlar, [yatirim.is_kos(i) for i in isler])["x"]


def duz(out):
    return json.dumps(out, ensure_ascii=False, sort_keys=True)


class Acilma(unittest.TestCase):
    """C yalnız komuttaki iki açık seçenekle başlar. Dosya, süre veya kayıt onu açamaz."""

    def yaz(self, d, veri, ad="girdi.json"):
        p = Path(d) / ad
        p.write_text(json.dumps(veri, ensure_ascii=False), encoding="utf-8")
        return ["--dosya", str(p), "--yerel-izin"]

    def test_acik_onaysiz_c_baslamaz(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(kip.Kosucu, "yurut", side_effect=AssertionError("Benzetim başladı.")):
            ek, hedef = self.yaz(d, SADE), str(Path(d) / "yeni")
            for kotu in (["--mod", "C"], ["--kapsamli-onay"], ["--mod", "B", "--kapsamli-onay"], ["--mod", "c", "--kapsamli-onay"], ["--mod=C", "--kapsamli-onay"],
                         ["--mod", "C", "--kapsamli"], ["--mod", "C", "--kapsamli-onay", "--kapsamli-onay"], ["--mod", "C", "--mod", "C", "--kapsamli-onay"], ["C"],
                         ["--mod", "--kapsamli-onay"], ["--mod", "BC", "--kapsamli-onay"]):
                with self.subTest(kotu=kotu), self.assertRaises(ValueError):
                    lab.main(["yatirim", hedef, *ek, *kotu])
            for alan in (dict(mod="C"), dict(kip="C", kapsamli_onay=True), dict(hesap=dict(kip="C"))):  # Girdi dosyası kip seçemez.
                with self.subTest(alan=list(alan)), self.assertRaises(ValueError):
                    lab.main(["yatirim", hedef, *self.yaz(d, {**SADE, **alan}, "ek.json")])
            self.assertFalse(Path(hedef).exists())

    def test_b_sinirlari_buyutulemez(self):
        for secim in (dict(saniye=61), dict(isci=3), dict(isci=0), dict(degerlendirme=2_400), dict(bellek_mib=4096), dict(teyit_payi=20), dict(saniye=True), dict(saniye="60")):
            with self.subTest(secim=secim), self.assertRaises(ValueError):
                kip.sinirlar("B", **secim)
        for secim in (dict(saniye=3601), dict(isci=17), dict(degerlendirme=40_001), dict(teyit_payi=51), dict(bellek_mib=100)):
            with self.subTest(secim=secim), self.assertRaises(ValueError):
                kip.sinirlar("C", **secim)
        with self.assertRaises(ValueError):
            kip.sinirlar("D")
        self.assertEqual(kip.sinirlar("B"), dict(kip="B", saniye=60, isci=2, degerlendirme=2_400, teyit_payi=0, aday=12, tekrar=200, bellek_mib=2048))
        self.assertEqual({k: kip.sinirlar("C")[k] for k in ("saniye", "isci", "degerlendirme", "teyit_payi")}, dict(saniye=600, isci=2, degerlendirme=20_000, teyit_payi=20))

    def test_butce_komutu_benzetim_yapmaz(self):
        with mock.patch.object(yatirim, "is_kos", side_effect=AssertionError("Benzetim başladı.")):
            b, c = lab.main(["yatirim-butce"]), lab.main(["yatirim-butce", "--mod", "C"])
        self.assertEqual((b["mod"], b["denenecek_plan"], b["tam_sayim"], b["baslatmak_icin"]), ("B", 12, False, "yatirim KLASÖR"))
        self.assertEqual((c["mod"], c["denenecek_plan"], c["tam_sayim"], c["baslatmak_icin"]), ("C", 50, True, "yatirim KLASÖR --mod C --kapsamli-onay"))
        for r in (b, c):
            self.assertLessEqual(r["en_cok_degerlendirme"]["toplam"], r["sinir"]["degerlendirme"])
            self.assertFalse(r["benzetim_yapildi"])

    def test_iki_kayit_birbirini_degistirmez(self):
        with tempfile.TemporaryDirectory() as d:
            ek, b, c = self.yaz(d, RAST), Path(d) / "b", Path(d) / "c"
            onay = ["--mod", "C", "--kapsamli-onay", "--degerlendirme", "1000"]
            rb = lab.main(["yatirim", str(b), *ek])
            once = {p.name: p.read_bytes() for p in b.iterdir()}
            rc = lab.main(["yatirim", str(c), *ek, *onay])
            self.assertEqual((rb["mod"], rb["bagimsiz_teyit"], rc["mod"], rc["bagimsiz_teyit"] is None), ("B", None, "C", False))
            self.assertNotEqual(rb["deney"], rc["deney"])
            self.assertEqual(once, {p.name: p.read_bytes() for p in b.iterdir()})
            for kotu in (["yatirim", str(b), *ek, *onay], ["yatirim-dogrula", str(c), *ek], ["yatirim-dogrula", str(b), *ek, "--mod", "C", "--kapsamli-onay"],
                         ["yatirim-dogrula", str(b), *ek, "--saniye", "30"], ["yatirim-dogrula", str(b), *ek, "--onbellek", str(Path(d) / "o")]):
                with self.subTest(kotu=kotu[0]), mock.patch.object(kip, "kos", side_effect=AssertionError("Benzetim başladı.")), self.assertRaises(ValueError):
                    lab.main(kotu)
            self.assertEqual(lab.main(["yatirim-dogrula", str(b), *ek])["deney"], rb["deney"])
            self.assertEqual(lab.main(["yatirim-dogrula", str(c), *ek, "--mod", "C", "--kapsamli-onay", "--isci", "1"])["deney"], rc["deney"])


class Butce(unittest.TestCase):
    def test_is_plani_sinirlara_sigar(self):
        """Hiçbir girdi ve seçim için planlanan iş seçilen değerlendirme sınırını ve kip tavanlarını aşmaz."""
        for veri in (KUCUK, RAST, ORNEK, degis(ORNEK, tekrar=40), degis(KUCUK, tekrar=200)):
            M = yatirim.model(veri)
            for ad, secim in (("B", {}), ("C", {}), ("C", dict(degerlendirme=40_000, teyit_payi=50)), ("C", dict(degerlendirme=6_000, teyit_payi=5))):
                s = kip.sinirlar(ad, **secim)
                T = kip.tasarla(M, s)
                with self.subTest(plan=len(M["planlar"]), kip=ad, **secim):
                    self.assertLessEqual(sum(T["yuk"].values()), s["degerlendirme"])
                    self.assertLessEqual(T["plan"], s["aday"])
                    self.assertLessEqual(T["ana"] + T["ek"], s["tekrar"])
                    self.assertGreaterEqual(T["ana"], 10)
                    self.assertEqual(kip.tasarla(M, s), T)
        with self.assertRaisesRegex(ValueError, "yetmiyor"):
            kip.tasarla(yatirim.model(ORNEK), kip.sinirlar("C", degerlendirme=1_000))

    def test_b_adaylari_sonuc_gormeden_ve_temsil_eder(self):
        M = yatirim.model(ORNEK)
        T = kip.tasarla(M, kip.sinirlar("B"))
        ilk = [(p["kod"], n) for p, n in T["ilk"]]
        self.assertEqual(ilk[:2], [("d0-0-0", "temel"), ("d1-0-0", "aktarim")])
        self.assertEqual((len(ilk), T["plan"], T["tam"], {n for _, n in ilk[2:]}), (8, 12, False, {"temsil"}))
        bilesim = {(p["dagitim"], *map(bool, p["siparis"])) for p, _ in T["ilk"]}
        self.assertEqual(len(bilesim), 8)  # İki dağıtım × dört yatırım bileşiminin her birinden bir takvim.
        self.assertTrue(all(not yatirim.butce_durumu(M, p, yatirim.ayar(M))[0] for p, _ in T["ilk"]))

    def test_komsular_yalniz_sigan_ve_denenmemis(self):
        M = yatirim.model(ORNEK)
        T, plan = kip.tasarla(M, kip.sinirlar("B")), {p["kod"]: p for p in M["planlar"]}
        yeni = [p["kod"] for p, _ in kip.komsular(T["siganlar"], plan["d1-4-2"], {"d1-4-2", "d1-4-3"}, 3)]
        self.assertEqual((yeni[0], len(yeni)), ("d1-4-1", 3))  # En yakın takvim tek siparişi bir yıl kaydırandır.
        self.assertTrue(set(yeni) <= {p["kod"] for p in T["siganlar"]} and not set(yeni) & {"d1-4-2", "d1-4-3"} and all(k.startswith("d1") for k in yeni))


class Koruma(unittest.TestCase):
    def test_sure_dolunca_kismi_ve_durust(self):
        """Süre B'de dolarsa C'ye geçilmez, tekrar sayısı kısalır ve kayıt kısmi yazılır. Aynı iş planı saatsiz aynen üretilir."""
        for adim, en_az, veri in ((1.0, 1, RAST), (.5, 10, degis(RAST, tekrar=40))):
            with self.subTest(adim=adim):
                with mock.patch.object(kip, "time", sahte_saat(adim)):
                    out, K = kip.kos(veri, kip.sinirlar("B"), isci=1)
                h, n = out["hesap"], out["arama"]["tekrar"]
                self.assertEqual((h["kip"], h["kismi"], K.durduran, out["teyit_grubu"]), ("B", True, "sure", None))
                self.assertTrue(en_az <= n < veri["tekrar"] and h["yapilan"]["ana"] == n and h["planlanan"]["ana"] == veri["tekrar"])
                self.assertIn(f"Taban: planlanan {veri['tekrar']} gelecekten {n} tanesi bitti.", h["kalan"])
                self.assertTrue(any("kısmi" in x for x in out["karar"]["acik"]))
                self.assertEqual(duz(kip.kos(veri, kip.sinirlar("B"), h["yapilan"])[0]), duz(out))

    def test_hic_gelecek_bitmezse_kayit_yok(self):
        with mock.patch.object(kip, "time", sahte_saat(100)), self.assertRaisesRegex(ValueError, "SÜRE"):
            kip.kos(RAST, kip.sinirlar("B"), isci=1)

    def test_bellek_asilinca_durur(self):
        """Ölçülen bellek sınırı aşarsa yeni iş verilmez. Tek ve iki işçide aynı koruma geçerlidir."""
        with mock.patch.object(olcer, "bellek", lambda: (5000.0, 5000.0)):
            for isci in (1, 2):  # Verilmiş iş biter, bu yüzden en çok işçi sayısı kadar gelecek tamamlanır.
                out, K = kip.kos(RAST, kip.sinirlar("B"), isci=isci)
                self.assertEqual((K.isci, K.durduran, out["arama"]["tekrar"], out["hesap"]["kismi"], out["karar"]["en_iyi"]), (isci, "bellek", isci, True, None))
        with mock.patch.object(olcer, "bellek", lambda: (None, None)):  # Ölçülemeyen bellek sıfır sayılmaz, bilinmiyor yazılır.
            self.assertIsNone(kip.kos(SADE, kip.sinirlar("B"))[1].olcum()["bellek_tepe_mib"])

    def test_kayitta_makine_bilgisi_yok(self):
        out, K = yatirim_report.kayit(RAST)
        metin = json.dumps(out)
        for ad in ("sure_sn", "islemci_sn", "bellek_tepe", "durduran", "hesaplanan"):
            self.assertNotIn(ad, metin)
        self.assertEqual(set(K.olcum()), {"islemci_sn", "bellek_tepe_mib", "surec", "hesaplanan_is"})
        self.assertTrue(K.olcum()["bellek_tepe_mib"] > 5 and K.olcum()["islemci_sn"] >= 0)

    def test_isci_sayisi_sonucu_degistirmez(self):
        tek, _ = kip.kos(RAST, kip.sinirlar("C", **KISA_C), isci=1)
        with mock.patch.object(yatirim, "COK_IS", 0):
            cift, K = kip.kos(RAST, kip.sinirlar("C", **KISA_C), isci=2)
        self.assertEqual((K.isci, len(K.surecler) >= 1, duz(tek)), (2, True, duz(cift)))

    def test_kayitli_is_plani_komut_degildir(self):
        s, M = kip.sinirlar("B"), yatirim.model(RAST)
        iyi = dict(ana=10, komsu=True, ek=0, teyit=0, sinama=True, kosul=[], tohum=[])
        self.assertEqual(kip.program_oku(iyi, s, M), iyi)
        for kotu in (dict(ana=0), dict(ana=11), dict(ana=True), dict(ek=33), dict(teyit=1), dict(kosul=[0]), dict(tohum=[5]), dict(komsu=1), dict(sinama=None), dict(fazla=1)):
            with self.subTest(kotu=kotu), self.assertRaises(ValueError):
                kip.program_oku({**iyi, **kotu}, s, M)


class EkTekrar(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kollar = []
        asil = kip.Kosucu.dugum

        def izle(K, kollar, son=None):
            cls.kollar[-1] += [(ad, tohum, list(tekrarlar)) for ad, _, _, tohum, tekrarlar in kollar]
            return asil(K, kollar, son)

        cls.out = {}
        with mock.patch.object(kip.Kosucu, "dugum", izle):
            for ad, veri in dict(dogrulandi=RAST, degisti=degis(RAST, tohum=2), acik=degis(RAST, hizmet__asgari_zamaninda_bp=9750), kesin=SADE).items():
                cls.kollar.append([])
                cls.out[ad] = kip.kos(veri, kip.sinirlar("C", degerlendirme=6_000))[0]

    def test_gelecekler_ayri(self):
        """Taban, ek ve teyit aynı geleceği paylaşmaz. Teyit tohumu girdideki hiçbir tohum değildir."""
        for kollar in self.kollar:
            gorulen = set()
            for ad, tohum, tekrarlar in {k[0]: k for k in kollar}.values():
                bu = {(tohum, r) for r in tekrarlar}
                self.assertFalse(bu & gorulen, ad)
                gorulen |= bu
            for ad, tohum, _ in kollar:
                self.assertEqual(ad == "teyit", tohum not in (1, 2))

    def test_sonuc_turleri(self):
        beklenen = dict(dogrulandi=("gereksiz", "d0-2", "dogrulandi", []), degisti=("degisti", "d0-1", "dogrulanmadi", ["Bağımsız teyit seçimi doğrulamadı."]),
                        acik=("acik", None, None, ["Hiçbir planın bütün koşulları sağladığı kesin değil."]), kesin=("gereksiz", "d0-2", "dogrulandi", []))
        for ad, (ek, secim, teyit, acik) in beklenen.items():
            out = self.out[ad]
            with self.subTest(ad=ad):
                self.assertEqual((out["ek_tekrar"]["sonuc"], out["karar"]["en_iyi"], out["karar"]["teyit"], out["karar"]["acik"]), (ek, secim, teyit, acik))
                self.assertEqual(out["karar"]["dayanak"], "taban" if ek == "gereksiz" else "ek")

    def test_karar_yalniz_taze_geleceklerden(self):
        """Ek tekrarın kararı, yalnız o geleceklerle baştan kurulan karar ile aynıdır. Tablodaki tutar taban ortalaması olarak kalır."""
        out, veri = self.out["degisti"], degis(RAST, tohum=2)
        M, e = yatirim.model(veri), out["ek_tekrar"]
        plan = {p["kod"]: p for p in M["planlar"]}
        self.assertEqual((e["ilk_tekrar"], e["tekrar"], e["planlanan"], len(e["adaylar"]) <= kip.EK_ADAY), (11, 64, 64, True))
        agac, ham = ornekle(veri, M, [plan[k] for k in e["adaylar"]], 74)
        S = yatirim.Ornek(*agac, ham[10:], yatirim.yillik_gorev(M))
        D = yatirim.degerlendir(M, S, yatirim.ayar(M))
        self.assertEqual(yatirim.sec(M, D)["en_iyi"], e["secim"])
        self.assertEqual([p["durum"] for p in e["planlar"]], [D[k]["durum"] for k in e["adaylar"]])
        kayitli = {p["kod"]: p for p in out["planlar"]}
        genis, taban = ornekle(veri, M, M["planlar"], 10)
        D0 = yatirim.degerlendir(M, yatirim.Ornek(*genis, taban, yatirim.yillik_gorev(M)), yatirim.ayar(M))
        for k in e["adaylar"]:
            self.assertEqual(kayitli[k]["npv"], yatirim.tl(D0[k]["npv"]))
            self.assertEqual(kayitli[k]["durum"], D[k]["durum"])
        self.assertEqual(out["arama"]["tekrar"], 10)

    def test_kosul_satirlari_elle(self):
        """Sınır, pay ve durum ham sayılardan yeniden hesaplanır."""
        for p in self.out["degisti"]["ek_tekrar"]["planlar"] + self.out["degisti"]["teyit_grubu"]["planlar"]:
            self.assertEqual([(c["yil"], c["kesinti"]) for c in p["kosullar"]], [(1, False), (2, False), (3, False), (4, False), (5, False), (4, True)])
            for c in p["kosullar"]:
                self.assertAlmostEqual(c["sinir"], c["gorev"] * (10_000 - c["esik_bp"]) / 10_000, places=5)
                self.assertAlmostEqual(c["marj"], c["sinir"] - c["aralik"][1], places=5)
                self.assertEqual(c["durum"], "saglar" if c["marj"] >= 0 else "asar" if c["aralik"][0] > c["sinir"] else "belirsiz")
            en_dar = min(p["kosullar"], key=lambda c: c["marj"] / c["gorev"])
            self.assertEqual(p["kosullar"][p["kritik"]], en_dar)

    def test_dondurma_ozeti_ve_secim_sabit(self):
        for ad in ("dogrulandi", "degisti", "kesin"):
            out, d = self.out[ad], self.out[ad]["teyit_grubu"]["dondurma"]
            with self.subTest(ad=ad):
                self.assertEqual(d["ozet"], digest({k: v for k, v in d.items() if k != "ozet"}))
                self.assertEqual((out["karar"]["en_iyi"], [p["kod"] for p in out["teyit_grubu"]["planlar"]]), (d["secim"], d["adaylar"]))  # Teyit seçimi değiştirmez.
                self.assertEqual(d["aralik_sayisi"], len(d["adaylar"]) * 6 + len(d["adaylar"]) - 1)
                self.assertLessEqual(2 * len(d["adaylar"]) * d["tekrar"], out["hesap"]["sinir"]["degerlendirme"] * out["hesap"]["sinir"]["teyit_payi"] // 100)

    def test_degerlendirme_sayimi(self):
        """Yazılan toplam, yürütülen aday × tekrar × iki senaryodan elle bulunur ve sınırı aşmaz."""
        for ad, out in self.out.items():
            h, e, t = out["hesap"]["degerlendirme"], out["ek_tekrar"], out["teyit_grubu"]
            with self.subTest(ad=ad):
                self.assertEqual((h["taban"], h["ek"], h["teyit"]), (2 * 10 * 10, 2 * len(e["adaylar"]) * e["tekrar"], 2 * len(t["dondurma"]["adaylar"]) * t["tekrar"] if t else 0))
                self.assertEqual(h["toplam"], sum(v for k, v in h.items() if k != "toplam"))
                self.assertLessEqual(h["toplam"], out["hesap"]["sinir"]["degerlendirme"])

    def test_b_teyit_yapmaz(self):
        out, _ = kip.kos(degis(RAST, tohum=2), kip.sinirlar("B"))
        self.assertEqual((out["teyit_grubu"], out["hesap"]["yapilan"]["teyit"], out["ek_tekrar"]["tekrar"]), (None, 0, 32))
        self.assertEqual("Bağımsız teyit yapılmadı." in out["karar"]["acik"], out["karar"]["en_iyi"] is not None)


class TeyitKurali(unittest.TestCase):
    """Kural tablosu elle kurulan sayımlarla. Örnekte arıza yoktur, belirsizlik yalnız eklenen oynamadan gelir."""

    @classmethod
    def setUpClass(cls):
        cls.veri = degis(SADE, maliyet__aksayan_gorev=1)
        cls.M = yatirim.model(cls.veri)
        cls.plan = {p["kod"]: p for p in cls.M["planlar"]}

    def sonuc(self, adaylar, oynat=None, n=12):
        """oynat: (plan, yıl). O planın o olağan yılındaki aksaması sınırın iki yanında dalgalanır."""
        M = self.M
        dugumler, yollar = yatirim.agac(M, [self.plan[k] for k in adaylar])
        with kip.Kosucu(self.veri, kip.sinirlar("B"), 1, False) as K:
            ham = [list(t) for t in K.dugum([("x", (), dugumler, 5, range(n))])["x"]]
        if oynat:
            i = yollar[oynat[0]][0][oynat[1] - 1]
            self.assertFalse(any(i in yollar[k][0] for k in adaylar if k != oynat[0]))
            for r, t in enumerate(ham):
                t[i] = ((150 * (r % 2), *t[i][0][1:]), *t[i][1:])
        donmus = dict(adaylar=adaylar, aralik_sayisi=7 * len(adaylar) - 1)
        return kip.teyit_degerlendir(M, donmus, ham)

    def test_kural_tablosu(self):
        for adaylar, oynat, beklenen, durum in (
                (["d0-2", "d0-1"], None, "dogrulandi", ["uygun", "uygun"]), (["d0-1", "d0-2"], None, "dogrulanmadi", ["uygun", "uygun"]),
                (["d0-1", "d0-2"], ("d0-2", 4), "belirsiz", ["uygun", "belirsiz"]), (["d0-0", "d0-2"], None, "dogrulanmadi", ["hizmet", "uygun"]),
                (["d0-2", "d0-0"], None, "dogrulandi", ["uygun", "hizmet"]), (["d0-2", "d0-1"], ("d0-2", 4), "belirsiz", ["belirsiz", "uygun"]), (["d0-2"], None, "dogrulandi", ["uygun"])):
            with self.subTest(adaylar=adaylar, oynat=oynat):
                t = self.sonuc(adaylar, oynat)
                self.assertEqual((t["sonuc"], [p["durum"] for p in t["planlar"]]), (beklenen, durum))

    def test_az_tekrar_belirsizdir(self):
        self.assertEqual((lambda t: (t["sonuc"], t["planlar"], t["tekrar"]))(self.sonuc(["d0-2", "d0-1"], n=9)), ("belirsiz", [], 9))


if __name__ == "__main__":
    unittest.main()

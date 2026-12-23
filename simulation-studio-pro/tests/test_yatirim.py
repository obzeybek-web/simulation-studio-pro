"""Yatırım kararının elle hesap, bağımsız tam sayım, kısıt, eşitlik, eksik, belirsizlik ve duyarlılık kontrolleri."""
import copy
from fractions import Fraction
from itertools import product
import json
from pathlib import Path
from random import Random
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import filo
import yatirim
from test_filo import KUCUK, ORNEK, atolye_isleri, degis, sayim

F = Fraction
# Sipariş yılı -> yıllık aksayan görev. test_filo.ElleHesap bu sayıları gün gün gerekçelendirir.
ELLE = {0: [3, 3, 365, 365, 365], 1: [18, 3, 4, 4, 4], 2: [3, 18, 4, 4, 4], 3: [3, 3, 380, 4, 4], 4: [3, 3, 365, 380, 4]}
BAKIM = [3, 3, 4, 4, 4]
GOREV = [365 * 3, 366 * 3, 365 * 4, 365 * 4, 365 * 4]
SADE = degis(KUCUK, duyarlilik__kosullar=[], teyit__tohumlar=[])


def ayri_npv(siparis, dagitim, oran=F(1, 10), tutar=10_000_000, aksayan=10_000):
    """Kodun akış ve iskonto işlevlerini kullanmaz. Her kalem doğrudan tanımından yazılır."""
    yil_sonu = lambda y: 1 / (1 + oran) ** y
    toplam = sum((1_000_000 + 100_000 * dagitim + 50_000 * b + aksayan * a) * yil_sonu(y) for y, (a, b) in enumerate(zip(ELLE[siparis], BAKIM), 1))
    if siparis:
        kullanilan = 5 - siparis  # Siparişten bir yıl sonra girer, ufkun sonuna kadar çalışır.
        toplam += tutar / (1 + oran) ** (siparis - 1) + sum(500_000 * yil_sonu(y) for y in range(siparis + 1, 6))
        toplam -= F(tutar * (10 - kullanilan), 10) * yil_sonu(5)
    return toplam


def ornek(veri, tekrar=None):
    """Karar hesabı için model ve ana örneklem. Darboğaz ve iz koşmaz."""
    M = yatirim.model(veri)
    n = tekrar or M["tekrar"]
    dugumler, yollar = yatirim.agac(M, M["planlar"])
    gorev = [sum((M["bas"].weekday() + d) % 7 in g["gunler"] and g["yil"] <= y for g in M["gorevler"] for d in range(*M["sinir"][y - 1:y + 1])) for y in range(1, 6)]
    ham = [t[0] for t in yatirim.is_dugum(veri, [((), dugumler)], M["tohum"], range(n))]
    return M, yatirim.Ornek(dugumler, yollar, ham, gorev)


def karar(veri, **a):
    M, S = ornek(veri)
    D = yatirim.degerlendir(M, S, yatirim.ayar(M, **a))
    return yatirim.sec(M, D), D


class ElleKarar(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.once = copy.deepcopy(KUCUK)
        cls.d = yatirim.deney(KUCUK, 1)
        cls.plan = {p["kod"]: p for p in cls.d["planlar"]}

    def test_elle_hesaplanan_tutarlar(self):
        """references/yatirim.md içindeki el hesabı. Tutarlar kâğıttan yazılmıştır, koddan alınmamıştır."""
        self.assertEqual({k: self.plan[k]["npv"] for k in ("d0-0", "d0-1", "d0-2", "d0-3")},
                         {"d0-0": 12_015_894, "d0-1": 12_448_127, "d0-2": 10_492_495, "d0-3": 11_370_447})
        self.assertEqual(self.plan["d0-2"]["kalem"], dict(yatirim=9_090_909, isletme=4_818_412, bakim=671_380, kesinti=258_243, kalinti=-4_346_449))

    def test_tam_sayim_ve_secim(self):
        """10 planın tamamı bağımsız formülle hesaplanır, kısıtlar elle sayılan aksamadan sınanır, en düşüğü ayrıca bulunur."""
        self.assertEqual(set(self.plan), {f"d{d}-{s}" for d in (0, 1) for s in range(5)})
        uygun = {}
        for d, s in product((0, 1), range(5)):
            p = self.plan[f"d{d}-{s}"]
            self.assertLessEqual(abs(p["npv"] - ayri_npv(s, d)), F(1, 2))
            self.assertEqual([self.d["dugumler"][i]["aksayan"]["ort"] for i in p["dugum"]["normal"]], ELLE[s])
            stres = ELLE[s][3] + (30 if s in (0, 4) else 10)  # Yatırımsız gün 4 görev kaybeder, zaten biri kayıptı.
            tutar = all(20 * a <= g for a, g in zip(ELLE[s], GOREV)) and 10 * stres <= GOREV[3]
            self.assertEqual(p["durum"], "uygun" if tutar else "hizmet")
            if tutar:
                uygun[p["kod"]] = ayri_npv(s, d)
        sira = sorted(uygun, key=uygun.get)
        k = self.d["karar"]
        self.assertEqual((k["durum"], k["en_iyi"], k["ikinci"], k["uygun"], k["saha_karari"]), ("secildi", sira[0], sira[1], 4, None))
        self.assertEqual(sira, ["d0-2", "d1-2", "d0-1", "d1-1"])
        fark = k["ayrinti"]["farklar"]["d0-1"]
        self.assertEqual((fark["ort"], fark["aralik"]), (1_955_632, [1_955_632, 1_955_632]))  # Rastlantı yok, aralık tek noktadır.

    def test_kapasite_pencere_ve_darbogaz(self):
        k = self.d["kapasite"][0]
        self.assertEqual((k["plan"], k["son_uygun_yil"], k["lokomotif"], k["gorev"]), ("d0-0", 2, 3, round((1098 - 3) / 366, 6)))
        self.assertEqual([(s["gun"], s["gorev"], s["aksayan"]["ort"]) for s in self.d["pencereler"][0]["satirlar"]], [(30, 90, 1), (90, 270, 2), (365, 1095, 3)])
        yatirimsiz = self.d["darbogaz"]["planlar"][0]["yillar"]
        self.assertEqual([y["darbogaz"] for y in yatirimsiz], [None, None, "torna", "torna", "torna"])
        self.assertEqual([y["azalan"]["torna"]["ort"] for y in yatirimsiz], [0, 0, 361, 361, 361])
        self.assertEqual({x["id"]: (x["ek"]["d0-0"]["ort"], x["ek"]["d0-2"]["ort"]) for x in self.d["kapatma"]["kaynaklar"]}, dict(T1=(90, 29), E1=(90, 29), ATL=(0, 11)))

    def test_duyarlilik_elle(self):
        y = self.d["duyarlilik"]
        self.assertEqual([(x["bp"], x["durum"], x["secim"]) for x in y["hizmet"]],
                         [(9000, "secildi", "d0-2"), (9500, "secildi", "d0-2"), (9800, "secildi", "d0-2"), (9900, "uygulanamaz", None)])
        for x in y["iskonto"]:  # Seçim her oranda bağımsız formülün en düşüğüdür.
            aday = {s: ayri_npv(s, 0, F(x["bp"], 10_000)) for s in (1, 2)}
            iyi = min(aday, key=aday.get)
            self.assertEqual((x["secim"], x["npv"]), (f"d0-{iyi}", round(aday[iyi])))
        sure, genis = y["kosul"]
        # 132 dakikalık torna: L1 08:12'de biter, 08:00 seferi her gün kaçar. Uygun plan kalmaz.
        self.assertEqual((sure["durum"], sure["secim"], sure["ana_durum"]), ("uygulanamaz", None, "hizmet"))
        self.assertEqual((genis["secim"], genis["ana_durum"], genis["ayni"]), ("d0-2", "uygun", True))
        self.assertEqual([(t["tohum"], t["secim"], t["ayni"]) for t in self.d["teyit"]], [(2, "d0-2", True)])
        self.assertEqual({t["kod"]: t["butce_kati"] for t in y["tutar"]}["torna2.tutar"], 1.2)

    def test_iz_ayni_sayimdan(self):
        iz, n = self.d["iz"], self.d["dugumler"]
        self.assertEqual(iz["toplam"], [sum(ELLE[0]), sum(ELLE[2])])
        for i, d in enumerate(iz["dugum"]):
            gunluk = [int(c, 36) for c in d["aksayan"]]
            gun = self.d["yillar"][n[i]["yil"] - 1]["gun"]
            hafta = [d["lok"][j:j + 4] for j in range(0, len(d["lok"]), 4)]
            self.assertEqual((sum(gunluk), len(gunluk)), (n[i]["aksayan"]["ort"], gun))
            self.assertEqual(len(hafta), len(range(d["gun"], self.sinir(n[i]["yil"]), 7)))
            self.assertTrue(all((h[3] == ".") == (n[i]["yil"] < 3) and set(h) <= {*iz["harfler"], "."} for h in hafta))
        for g in iz["gunler"]:
            for kod, x in g["planlar"].items():
                i = self.plan[kod]["dugum"]["normal"][g["yil"] - 1]
                acik = sum(satir[3] == "acik" for satir in x["gorev"])
                self.assertEqual(acik, int(iz["dugum"][i]["aksayan"][g["gun"] - self.sinir(g["yil"] - 1)], 36))

    def test_izin_haftalari_toplami_verir(self):
        """Örnek cuma başlar. Haftaların toplamı günlük izin ve kaydın toplamıdır, ilk üç gün de içindedir."""
        iz = self.d["iz"]
        self.assertEqual((iz["hafta"][0], iz["hafta"][1][:3], iz["hafta"][-1][2]), ([1, 0, 3, 0], [1, 3, 10], self.sinir(5)))
        for kod, toplam in zip(("d0-0", "d0-2"), iz["toplam"]):
            yol = self.plan[kod]["dugum"]["normal"]
            gunluk = [int(c, 36) for i in yol for c in iz["dugum"][i]["aksayan"]]
            self.assertEqual(sum(sum(gunluk[a:b]) for _, a, b, _ in iz["hafta"]), toplam)
            self.assertEqual(sum(len(iz["dugum"][i]["lok"]) for i in yol), len(iz["hafta"]) * len(iz["lokomotif"]))

    def sinir(self, yil):
        return sum(y["gun"] for y in self.d["yillar"][:yil])

    def test_girdi_degismez_ve_kapilar_acik(self):
        self.assertEqual(KUCUK, self.once)
        self.assertEqual((self.d["emniyet"]["durum"], self.d["emniyet"]["karar"]), ("bekliyor", None))
        self.assertEqual([y["lokomotif"] for y in self.d["yillar"]], [3, 3, 4, 4, 4])
        self.assertEqual((self.d["arama"]["plan"], self.d["arama"]["benzetilen"], self.d["arama"]["tam_sayim"], self.d["arama"]["siparis_yillari"]),
                         (10, 10, True, dict(torna2=[0, 1, 2, 3, 4])))


class Kisitlar(unittest.TestCase):
    def test_butce_siparis_yilini_degistirir(self):
        """İkinci yılın bütçesi yetmezse daha pahalı ama uygun olan birinci yıl siparişi seçilir."""
        k, D = karar(degis(SADE, butce__1=9_999_999))
        self.assertEqual((k["en_iyi"], D["d0-2"]["durum"], D["d0-2"]["butce"]), ("d0-1", "butce", [2]))
        self.assertEqual(karar(degis(SADE, butce__1=10_000_000))[0]["en_iyi"], "d0-2")  # Tam sınırdaki sipariş uygundur.

    def test_uygulanamaz_durumda_kazanan_yok(self):
        d = yatirim.deney(degis(SADE, butce=[9_000_000] * 5), 1)
        self.assertEqual((d["karar"]["durum"], d["karar"]["en_iyi"], d["karar"]["ikinci"], d["karar"]["ayrinti"]), ("uygulanamaz", None, None, None))
        self.assertEqual(d["karar"]["aday"][:4], "d0-0")  # Bütçe içindeki en yakın plan yalnız gösterilir.
        self.assertEqual((d["duyarlilik"]["butcesiz"]["secim"], d["duyarlilik"]["tutar"], d["arama"]["butce_disi"]), ("d0-2", [], 8))

    def test_ekipsiz_yatirim_secilmez(self):
        """Falsifikasyon: ekibi olmayan torna kapasite eklemez, bu yüzden hizmet koşulunu kurtaramaz."""
        k, D = karar(degis(SADE, yatirimlar__0__ekipler=[]))
        self.assertEqual((k["durum"], k["en_iyi"]), ("uygulanamaz", None))
        self.assertEqual({r["durum"] for r in D.values()}, {"hizmet"})

    def test_ortak_kesinti_kosulu_ayri_eler(self):
        """Olağan yıllarda uygun olan plan yalnız kesinti yılındaki eşikle elenebilir."""
        veri = degis(SADE, hizmet__stres_asgari_bp=9950)
        self.assertEqual(karar(veri)[0]["durum"], "uygulanamaz")
        self.assertEqual(karar(veri, stressiz=True)[0]["en_iyi"], "d0-2")

    def test_esitlik_acikca_yazilir(self):
        """İskonto, tutar, gider ve kurulum sıfırken dört uygun plan aynı maliyettedir. Kural az yatırım, geç sipariş, dağıtımsız."""
        veri = degis(SADE, iskonto_bp=0, yatirimlar__0__tutar=0, yatirimlar__0__yillik_gider=0, yatirimlar__0__kurulum__gun=0, yeniden_dagitim__yillik_gider=0)
        k, _ = karar(veri)
        self.assertEqual((k["durum"], k["en_iyi"], sorted(k["esitler"])), ("esit", "d0-2", ["d0-1", "d0-2", "d1-1", "d1-2"]))

    def test_eksik_tutar_veya_kaynakta_kazanan_yok(self):
        for yol, ad in {"maliyet__aksayan_gorev": "maliyet.aksayan_gorev", "maliyet__onarim_saat": "maliyet.onarim_saat", "butce__2": "butce.3",
                        "yatirimlar__0__tutar": "yatirimlar.torna2.tutar", "yatirimlar__0__yillik_gider": "yatirimlar.torna2.yillik_gider",
                        "yatirimlar__0__ekipler": "yatirimlar.torna2.ekipler", "yatirimlar__0__atolye_yer": "yatirimlar.torna2.atolye_yer",
                        "yeniden_dagitim__yillik_gider": "yeniden_dagitim.yillik_gider"}.items():
            with self.subTest(ad=ad):
                d = yatirim.deney(degis(KUCUK, **{yol: None}), 1)
                k = d["karar"]
                self.assertEqual((k["durum"], k["en_iyi"], k["ikinci"], k["eksik"], d["duyarlilik"], d["teyit"]), ("eksik", None, None, [ad], None, []))
                self.assertFalse(d["arama"]["tam_sayim"])
        # Bilinmeyen tutar sıfır sayılmaz: maliyeti bilinmeyen planın bugünkü değeri de yazılmaz.
        d = yatirim.deney(degis(KUCUK, yatirimlar__0__tutar=None), 1)
        self.assertEqual({p["kod"]: p["npv"] is None for p in d["planlar"] if not p["dagitim"]}, {"d0-0": False, **{f"d0-{i}": True for i in range(1, 5)}})

    def test_hesap_siniri_kosudan_once(self):
        with mock.patch.object(yatirim, "is_kos", side_effect=AssertionError):
            for yollar in (dict(tekrar=200, teyit=dict(tohumlar=[2, 3, 4, 5, 6], tekrar=200)), dict(tekrar=9), dict(teyit__tohumlar=[1]), dict(duyarlilik__hizmet_bp=[9800, 9000]),
                           dict(duyarlilik__kosullar=[dict(ad="x", tur="sure", deger=100)]), dict(duyarlilik__kosullar=[dict(ad="x", tur="yok", deger=1)]), dict(butce=[1] * 4),
                           dict(hizmet__asgari_zamaninda_bp=10_000), dict(maliyet__isletme=-1), dict(iskonto_bp=5001), dict(tekrar=True)):
                with self.subTest(yollar=yollar), self.assertRaises(ValueError):
                    yatirim.deney(degis(KUCUK, **yollar), 1)


class Belirsizlik(unittest.TestCase):
    def test_hizmet_araligi_elle(self):
        """On tekrar, ortalama 5, sapma 1: aralık 5 ± 2,262 / √10 = 4,285–5,715. Sınır 600 görevin %1'i, yani 6."""
        v = [4, 6, 4, 6, 4, 6, 4, 6, 5, 5]
        self.assertEqual(sum((x - 5) ** 2 for x in v), 8)
        kare = sum(x * x for x in v)
        durum, o = yatirim.hizmet_durumu(50, kare, 10, 600, 9900)
        yari = 2.262 * (8 / 9) ** .5 / 10**.5
        self.assertTrue(all(abs(a - b) < .002 for a, b in zip(o["aralik"], (5 - yari, 5 + yari))))
        self.assertEqual(durum, "saglar")
        self.assertEqual([yatirim.hizmet_durumu(50, kare, 10, g, 9900)[0] for g in (550, 500, 450, 400)], ["belirsiz", "belirsiz", "belirsiz", "asar"])

    def test_belirsiz_plan_secilmez(self):
        """Arızalı küçük filoda eşik, beşinci yıl aralığının içine konur. Ucuz plan belirsiz kalır ve kazanan ilan edilmez."""
        veri = degis(SADE, turler__0__ariza_10000_saat=[40] * 5)
        M, S = ornek(veri)
        i = S.yollar["d0-2"][0]
        ust = max(S.hizmet(j, 9500)[1]["aralik"][0] / S.gorev[y] for y, j in enumerate(i))
        bp = int(10_000 * (1 - ust)) - 1  # En zor yılın alt ucunun hemen üstündeki sınır.
        D = yatirim.degerlendir(M, S, yatirim.ayar(M, hizmet=bp))
        k = yatirim.sec(M, D)
        self.assertEqual(D["d0-2"]["durum"], "belirsiz")
        self.assertNotEqual(k["en_iyi"], "d0-2")
        self.assertIn(k["durum"], ("belirsiz", "secildi"))
        if k["durum"] == "secildi":
            self.assertIn("d0-2", k["belirsiz_ucuz"])

    def test_eslenmis_fark_ayni_geleceklerden(self):
        """Plan farkının aralığı tekrar tekrar eşlenir. Aynı planın kendisiyle farkı tam sıfırdır."""
        M, S = ornek(degis(SADE, turler__0__ariza_10000_saat=[40] * 5))
        a = yatirim.ayar(M)
        x, y = (yatirim.tekrar_maliyeti(M, S, k, a) for k in ("d0-2", "d1-2"))
        gider = float(sum(F(100_000) / F(11, 10) ** i for i in range(1, 6)))
        self.assertTrue(all(abs(b - c - gider) < 1e-3 for b, c in zip(y, x)))  # Etkisiz dağıtım yalnız giderini ekler.
        self.assertGreater(max(x) - min(x), 1000)
        D = yatirim.degerlendir(M, S, a)
        self.assertAlmostEqual(sum(x) / len(x), float(D["d0-2"]["npv"]), places=3)


class Esikler(unittest.TestCase):
    """Hizmet eşiği %50'ye inince 10 planın hepsi uygundur, tutar değişince seçim gerçekten el değiştirir."""

    def test_kat_esigi_elle_ve_geri_sinama(self):
        veri = degis(SADE, hizmet=dict(asgari_zamaninda_bp=5000, stres_asgari_bp=5000), butce=[10**9] * 5)
        M, S = ornek(veri)
        D = yatirim.degerlendir(M, S, yatirim.ayar(M))
        k = yatirim.sec(M, D)
        self.assertEqual((k["en_iyi"], k["uygun"]), ("d0-2", 10))
        E = {x["kod"]: x for x in yatirim.kat_esikleri(M, S, D, k)}
        # Elle: torna tutarı artınca d0-0 ile kesişme 1 + (12.015.894 − 10.492.495) / 4.744.460, aksama bedeli azalınca 5.772.085 / 7.295.484.
        self.assertEqual((E["torna2.tutar"]["ust"]["secim"], E["aksayan_gorev"]["alt"]["secim"]), ("d0-0", "d0-0"))
        self.assertAlmostEqual(E["torna2.tutar"]["ust"]["kat"], 1.321090, places=5)
        self.assertAlmostEqual(E["aksayan_gorev"]["alt"]["kat"], .791186, places=5)
        for ad, uc, yon in (("torna2.tutar", "ust", 1), ("aksayan_gorev", "alt", -1)):
            for ek, beklenen in ((-yon, "d0-2"), (yon, "d0-0")):
                kat = F(round(E[ad][uc]["kat"] * 10**6) + 10 * ek, 10**6)
                a = yatirim.ayar(M, kat={ad: kat})
                self.assertEqual(yatirim.sec(M, yatirim.degerlendir(M, S, a))["en_iyi"], beklenen, (ad, float(kat)))
        self.assertEqual((E["yolda_kalma"]["alt"], E["yolda_kalma"]["ust"]), (None, None))  # Arıza yok, bedeli hiçbir şeyi değiştirmez.


class EsikTamKiyas(unittest.TestCase):
    """Eşik listesinden okunan karar, her tutar katında bütün planları baştan değerlendiren kararla kıyaslanır.

    Aday noktalar listeden alınmaz. Maliyet doğrusal olduğu için karar yalnız iki planın kesiştiği veya bir siparişin bütçe sınırına
    geldiği katta değişebilir. Bu katların kendisi, hemen iki yanı ve aralarındaki orta noktalar denenince 0–5 kat arası boşluksuz sınanır.
    """
    ALTI = ["torna2.tutar", "torna2.yillik_gider", "aksayan_gorev", "yolda_kalma", "onarim_saat", "yeniden_dagitim"]
    YOL = {"torna2.tutar": "yatirimlar__0__tutar", "torna2.yillik_gider": "yatirimlar__0__yillik_gider", "yeniden_dagitim": "yeniden_dagitim__yillik_gider"}
    GEVSEK = dict(hizmet=dict(asgari_zamaninda_bp=7000, stres_asgari_bp=7500))
    HEPSI = dict(hizmet=dict(asgari_zamaninda_bp=5000, stres_asgari_bp=5000))
    ESIT = dict(HEPSI, iskonto_bp=0, yatirimlar__0__tutar=12_800_000, maliyet__aksayan_gorev=5000, butce=[10**9] * 5)
    HAKEM = {  # Ad: değişen girdi, bugünkü seçim, yön, torna tutarındaki ilk değişim (kat, son geçerli lira, tam o katta mı, yeni seçim, neden).
        "ucuzlayınca bütçeye giren": (dict(butce__1=9_500_000), "d0-1", "alt", (.95, 9_500_001, True, "d0-2", "butce")),
        "rakip daha önce düşen": (dict(GEVSEK, butce=[12_000_000, 30_000_000, 15_000_000, 30_000_000, 30_000_000]), "d0-2", "ust", (3.0, 30_000_000, False, None, "butce")),
        "kazanan bütçeden düşen": (dict(GEVSEK, butce=[12_000_000, 12_000_000, 30_000_000, 30_000_000, 30_000_000]), "d0-2", "ust", (1.2, 12_000_000, False, "d0-3", "butce")),
        "bugün tam eşit olan": (ESIT, "d0-0", "alt", (1.0, 12_800_000, False, "d0-2", "maliyet")),
    }

    @classmethod
    def setUpClass(cls):
        cls.S = ornek(SADE)[1]  # Arıza ve rastlantı yok, tutar ve eşik benzetimi değiştirmez.

    def esikler(self, veri, S):
        """Döner: model, bugünkü karar, kayıt satırları ve satır başına kesin eşik listeleri (aşağı, yukarı)."""
        M, liste, asil = yatirim.model(veri), [], yatirim.degisimler
        D = yatirim.degerlendir(M, S, yatirim.ayar(M))
        with mock.patch.object(yatirim, "degisimler", lambda *x: liste.append(asil(*x)) or liste[-1]):
            k = yatirim.sec(M, D)
            satir = yatirim.kat_esikleri(M, S, D, k)
        return M, k, satir, {x["kod"]: liste[2 * i:2 * i + 2] for i, x in enumerate(satir)}

    @staticmethod
    def tam(M, S, ad=None, t=1):
        k = yatirim.sec(M, yatirim.degerlendir(M, S, yatirim.ayar(M, kat={ad: t} if ad else {})))
        return k["en_iyi"], "secildi" if k["durum"] == "esit" else k["durum"]

    @staticmethod
    def oku(bugun, listeler, t):
        """Listeden t katındaki karar. Bugünden t'ye giderken geçilen son değişim geçerlidir."""
        yon = 1 if t > 1 else -1
        for kat, tam_orada, secim, durum, _ in listeler[t > 1] if t != 1 else ():
            if (t - kat) * yon > 0 or t == kat and tam_orada:
                bugun = secim, durum
        return bugun

    def adaylar(self, M, S, ad):
        """Eşik kodunu kullanmaz: iki kattaki tam değerlendirmeden doğru, ham girdiden bütçe katı."""
        A, B = (yatirim.degerlendir(M, S, yatirim.ayar(M, kat={ad: t})) for t in (0, 1))
        dogru = {(A[k]["npv"], B[k]["npv"] - A[k]["npv"]) for k in A}
        nokta = {F(a - c, d - b) for a, b in dogru for c, d in dogru if b != d}
        if ad.endswith(".tutar"):
            nokta |= {F(b, x["tutar"]) for x in M["yatirimlar"] for b in M["butce"] if x["tutar"]}
        return sorted({F(0), F(1), F(5)} | {n for n in nokta if 0 <= n <= 5})

    def sina(self, degisen, taban=SADE, S=None, adlar=ALTI):
        """Döner: listelenen değişim sayısı ve denenen kat sayısı."""
        S, veri = S or self.S, degis(taban, **degisen)
        M, k, satir, listeler = self.esikler(veri, S)
        bugun, degisim, denenen, e = (k["en_iyi"], "secildi"), 0, 0, F(1, 10**9)
        for x in satir:
            ad, taban_tl = x["kod"], x["taban"]
            if ad not in adlar:
                continue
            nokta = self.adaylar(M, S, ad)
            for t in sorted({n + i * e for n in nokta for i in (-1, 0, 1)} | {(a + b) / 2 for a, b in zip(nokta, nokta[1:])}):
                if 0 <= t <= 5:
                    self.assertEqual(self.oku(bugun, listeler[ad], t), self.tam(M, S, ad, t), (ad, float(t)))
                    denenen += 1
            degisim += len(listeler[ad][0]) + len(listeler[ad][1])
            for yon, uc, kesin in ((-1, "alt", listeler[ad][0]), (1, "ust", listeler[ad][1])):
                self.assertEqual(x[uc], (x["asagi"] if yon < 0 else x["yukari"])[0] if kesin else None)
                for kayit, (kat, tam_orada, secim, durum, _) in zip(x["asagi"] if yon < 0 else x["yukari"], kesin):
                    self.assertTrue(0 <= (kat - F(str(kayit["kat"]))) * yon < F(1, 10**6))  # Yazılan kat 1'e doğru yuvarlanır.
                    self.assertEqual((kayit["secim"], kayit["durum"], kayit["dahil"]), (secim, durum, tam_orada))
                    self.assertTrue(0 <= (kat * taban_tl - kayit["tl"]) * yon <= 1)
                if kesin:  # Tam lira: girdi değiştirilip model baştan kurulur. Son geçerli lirada karar aynıdır, bir lira ötede değişir.
                    tl = x[uc]["tl"]
                    for lira, beklenen in ((tl, bugun), (tl + yon, self.oku(bugun, listeler[ad], F(tl + yon, taban_tl)))):
                        yeni = yatirim.model(degis(veri, **{self.YOL.get(ad, "maliyet__" + ad): lira}))
                        self.assertEqual(self.tam(yeni, S), beklenen, (ad, lira))
                    self.assertNotEqual(self.oku(bugun, listeler[ad], F(tl + yon, taban_tl)), bugun)
            if ad.endswith(".tutar") and x["butce_tl"] is not None:
                i = {p["kod"]: p for p in M["planlar"]}[k["en_iyi"]]["siparis"][0]
                self.assertEqual(x["butce_tl"], M["butce"][i - 1])
        return degisim, denenen

    def test_hakem_ornekleri_elle(self):
        for ad, (degisen, bugun, uc, beklenen) in self.HAKEM.items():
            with self.subTest(ad=ad):
                _, k, satir, _ = self.esikler(degis(SADE, **degisen), self.S)
                e = next(x for x in satir if x["kod"] == "torna2.tutar")[uc]
                self.assertEqual((k["en_iyi"], (e["kat"], e["tl"], e["dahil"], e["secim"], e["neden"])), (bugun, beklenen))

    def test_butun_katlarda_tam_kararla_ayni(self):
        toplam = [0, 0]
        for degisen in [x[0] for x in self.HAKEM.values()] + [
                {}, dict(butce__1=10_000_000), dict(butce__1=9_999_999), dict(self.HEPSI, butce=[9_000_000, 11_000_000, 25_000_000, 40_000_000, 0]),
                dict(self.GEVSEK, butce=[30_000_000, 10_000_000, 14_000_000, 10_000_000, 0], iskonto_bp=2500),
                dict(iskonto_bp=0, yatirimlar__0__tutar=0, yatirimlar__0__yillik_gider=0, yatirimlar__0__kurulum__gun=5, yeniden_dagitim__yillik_gider=0)]:
            with self.subTest(degisen=degisen):
                toplam = [a + b for a, b in zip(toplam, self.sina(degisen))]
        self.assertTrue(toplam[0] >= 20 and toplam[1] > 1500, toplam)

    def test_rastgele_butce_ve_tutarlarda_ayni(self):
        degisim = 0
        for tohum in range(12):
            z = Random(tohum)
            yuvarlak = lambda a, b: z.randrange(a, b) * 500_000
            degisen = dict(z.choice((self.GEVSEK, self.HEPSI, {})), butce=[yuvarlak(16, 70) for _ in range(5)], yatirimlar__0__tutar=yuvarlak(10, 40),
                           iskonto_bp=z.choice((0, 400, 1000, 3000)), maliyet__aksayan_gorev=z.choice((2000, 5000, 10_000, 30_000)))
            if self.tam(yatirim.model(degis(SADE, **degisen)), self.S)[0]:
                degisim += self.sina(degisen, adlar=["torna2.tutar", "aksayan_gorev"])[0]
        self.assertGreater(degisim, 12)

    def test_belirsiz_plan_da_izlenir(self):
        """Arızalı filoda %97 eşiğini d0-2 sağlar, d0-1 belirsiz kalır. Torna pahalandıkça ikinci yılın 11, sonra birinci yılın 20 milyonu yetmez."""
        taban = degis(SADE, turler__0__ariza_10000_saat=[20] * 5, hizmet=dict(asgari_zamaninda_bp=9700, stres_asgari_bp=9000), butce=[20_000_000, *[11_000_000] * 4])
        S = ornek(taban)[1]
        M, k, satir, _ = self.esikler(taban, S)
        D = yatirim.degerlendir(M, S, yatirim.ayar(M))
        self.assertEqual((k["en_iyi"], D["d0-2"]["durum"], D["d0-1"]["durum"]), ("d0-2", "uygun", "belirsiz"))
        self.assertEqual([(x["kat"], x["tl"], x["secim"], x["durum"]) for x in satir[4]["yukari"]], [(1.1, 11_000_000, None, "belirsiz"), (2.0, 20_000_000, None, "uygulanamaz")])
        self.assertGreater(self.sina({}, taban, S, ["torna2.tutar", "onarim_saat"])[1], 50)


class GenisKesinti(unittest.TestCase):
    """Geniş ortak kesinti, tabanda vurduğu kaynak türünü yatırımla gelenlerde de vurur. Vurmadığı türe ve tabanda açık kalana dokunmaz."""

    def dorduncu_yil(self, siparis, **degisen):
        """Taban ve geniş kesintide dördüncü yılın aksayan görevi. Kesinti 100–109. günlerdedir."""
        veri = degis(SADE, **degisen)
        M = yatirim.model(veri)
        dugumler, yollar = yatirim.agac(M, [p for p in M["planlar"] if p["kod"] == f"d0-{siparis}"])
        i = yollar[f"d0-{siparis}"][1][3]
        return tuple(x[i][0][0] for x in yatirim.is_dugum(veri, [((), dugumler), ((("stres_genis", 1),), dugumler)], 1, [0])[0])

    def test_kaynak_turu_tek_tek_elle(self):
        """Olağan yıl 4 aksama. Tek torna kalırsa günde 1, hiç torna kalmazsa günde 4 görev aksar.

        L1'in bakımı kesintinin 4. gününe düşer (faz 262). Atölye hiç açılmazsa L1 yedi gün daha durur, günde bir görev aksar.
        """
        kesinti = lambda **k: dict(stres=dict(SADE["stres"], hatlar=[], ekipler=[], atolye_yer=0) | k)
        yer = lambda taban, yeni: dict(atolye__yer=taban, yatirimlar__0__atolye_yer=yeni, filo__lokomotifler__0__faz=262)
        for ad, degisen, beklenen in (
                ("hat", kesinti(hatlar=["T1"]), (14, 44)), ("ekip", kesinti(ekipler=["E1"]), (14, 44)), ("hat ve ekip", kesinti(hatlar=["T1"], ekipler=["E1"]), (14, 44)),
                ("tek yer", kesinti(atolye_yer=1) | yer(1, 0), (11, 11)), ("tek yer, yeni yer", kesinti(atolye_yer=1) | yer(1, 1), (4, 11)),
                ("iki yerden biri", kesinti(atolye_yer=1) | yer(2, 0), (4, 4)), ("iki yerden biri, yeni yer", kesinti(atolye_yer=1) | yer(2, 1), (4, 4)),
                ("yalnız hat, yeni yer", kesinti(hatlar=["T1"]) | dict(yatirimlar__0__atolye_yer=1), (14, 44))):
            with self.subTest(ad=ad):
                self.assertEqual(self.dorduncu_yil(2, **degisen), beklenen)

    def test_yatirim_devrede_degilken_etkisiz(self):
        """Sipariş yoksa, daha devreye girmediyse veya ömrü dolduysa geniş kesinti taban kesintiyle aynıdır."""
        for siparis, omur in ((0, 10), (4, 10), (1, 2)):
            a, b = self.dorduncu_yil(siparis, yatirimlar__0__omur_yil=omur)
            self.assertTrue(a == b and a >= 355 + 40, (siparis, omur, a, b))

    def test_kural_tablosu(self):
        """Büyük örnek: torna yatırımı T4 ve kendi ekibini, atölye yatırımı yeni yer getirir."""
        M = yatirim.model(ORNEK)
        yeni_hat, yeni_ekip = ({k["id"] for x in ORNEK["yatirimlar"] for k in x[ad]} for ad in ("hatlar", "ekipler"))
        self.assertTrue(yeni_hat and yeni_ekip)
        ilk_hat, ilk_ekip = ORNEK["hatlar"][0]["id"], ORNEK["ekipler"][0]["id"]
        for hatlar, ekipler, yer in (((ilk_hat,), (), 0), ((), (ilk_ekip,), 0), ((), (), 1), ((ilk_hat,), (ilk_ekip,), 1)):
            g = yatirim.genis_stres(dict(M, stres=dict(M["stres"], hatlar=hatlar, ekipler=ekipler, yer=yer)))
            self.assertEqual((set(g["hatlar"]), set(g["ekipler"]), g["yer"], g["yeni_yer"]),
                             ({*hatlar} | (yeni_hat if hatlar else set()), {*ekipler} | (yeni_ekip if ekipler else set()), yer, bool(yer)))


class Omur(unittest.TestCase):
    """Fiziksel ömür dolunca kapasite, yıllık gider ve kalıntı birlikte biter. Beş yıldan kısa ömür de geçerli girdidir."""
    YATIRIMSIZ, DEVREDE = [3, 3, 365, 365, 365], [3, 3, 4, 4, 4]

    def elle(self, siparis, dagitim, omur):
        """Kodun akış ve ömür işlevlerini kullanmaz. Döner: yıllık aksama, bugünkü maliyet, son hizmet yılı."""
        devrede = [y for y in range(1, 6) if siparis and siparis < y <= siparis + omur]
        aksama = [(self.DEVREDE if y in devrede else self.YATIRIMSIZ)[y - 1] + 15 * (y == siparis) for y in range(1, 6)]
        yil_sonu = lambda y: F(10, 11) ** y
        npv = sum((1_000_000 + 100_000 * dagitim + 50_000 * BAKIM[y - 1] + 10_000 * aksama[y - 1] + 500_000 * (y in devrede)) * yil_sonu(y) for y in range(1, 6))
        if siparis:
            npv += 10_000_000 * yil_sonu(siparis - 1) - F(10_000_000 * (omur - len(devrede)), omur) * yil_sonu(5)
        return aksama, npv, siparis + omur if siparis else 0

    def test_bir_dort_yil_ve_uzun_omur_elle(self):
        for omur in (1, 2, 3, 4, 10):
            M, S = ornek(degis(SADE, yatirimlar__0__omur_yil=omur), 2)
            a = yatirim.ayar(M)
            D = yatirim.degerlendir(M, S, a)
            for p in M["planlar"]:
                with self.subTest(omur=omur, plan=p["kod"]):
                    aksama, npv, son = self.elle(p["siparis"][0], p["dagitim"], omur)
                    kayit = yatirim.plan_kaydi(M, p, S, D[p["kod"]], a)
                    self.assertEqual([S.toplam[i][0] / 2 for i in S.yollar[p["kod"]][0]], aksama)
                    self.assertEqual((D[p["kod"]]["npv"], kayit["son_yil"]), (npv, [son]))
                    if omur == 10:
                        self.assertEqual(npv, ayri_npv(p["siparis"][0], p["dagitim"]))
                    if son and son <= 5:  # Ufuk içinde biten ömürde gider ve kalıntı kalmaz.
                        self.assertEqual((kayit["yillik"][4]["kalinti"], [y["isletme"] - 1_000_000 - 100_000 * p["dagitim"] for y in kayit["yillik"]][son:]), (0, [0] * (5 - son)))

    def test_karar_omre_gore_degisir(self):
        """Üç yıllık torna 3, 4 ve 5. yılı ancak ikinci yıl siparişle karşılar. İki yıllık torna hiçbir yıl siparişle yetmez."""
        k, D = karar(degis(SADE, yatirimlar__0__omur_yil=3))
        self.assertEqual((k["en_iyi"], k["uygun"], D["d0-1"]["durum"], round(D["d0-2"]["npv"])), ("d0-2", 2, "hizmet", 14_838_944))  # 10.492.495 + 4.346.449 kalıntı
        self.assertEqual([karar(degis(SADE, yatirimlar__0__omur_yil=n))[0]["durum"] for n in (1, 2)], ["uygulanamaz"] * 2)

    def test_agac_ayri_yurutmeyle_ayni_ve_is_kaybolmaz(self):
        """Büyük örnek, torna 1 ve atölye 2 yıl ömürlü. Ömrü dolan yatırım geçmişte kalır, yeri çıkan yarım iş kaybolmaz."""
        agir = [dict(t, ariza_10000_saat=[60] * 5, onarim_saat_yuzde=[[30, 50], [90, 50]]) for t in ORNEK["turler"]]
        veri = degis(ORNEK, yatirimlar__0__omur_yil=1, yatirimlar__1__omur_yil=2, turler=agir)
        M, cikan = yatirim.model(veri), []
        secilen = [p for p in M["planlar"] if p["kod"] in ("d1-1-1", "d0-2-2", "d0-0-1", "d1-3-2")]
        dugumler, yollar = yatirim.agac(M, secilen)
        G, azalt = filo.Gelecek(M, 77, 3), filo.yer_azalt
        sonuc, _ = yatirim.yurut(M, filo.Bellek(M), G, dugumler, 100)
        omurler, periyodik = [x["omur_yil"] for x in veri["yatirimlar"]], {x["id"]: M["turler"][x["tur"]]["periyodik_dk"] for x in M["loklar"]}

        def say(d, n, an):
            cikan.append(sum(i is not None for _, i in d.yerler[n:]))
            azalt(d, n, an)

        for p in secilen:
            for stres in (False, True):
                d, B, yapilan, ilerlet, s = filo.ilk_durum(M, G), filo.Bellek(M), [0], filo.ilerlet, []

                def isle(yer, is_, *x):
                    once = is_[2]
                    ilerlet(yer, is_, *x)
                    yapilan[0] += once - is_[2]

                giris = [o + x["devre_yil"] if o else 99 for x, o in zip(veri["yatirimlar"], p["siparis"])]
                with mock.patch.object(filo, "yer_azalt", say), mock.patch.object(filo, "ilerlet", isle):
                    for y in range(1, 6):
                        etkin = tuple(i for i, g in enumerate(giris) if g <= y <= g + omurler[i] - 1)
                        s.append(filo.yil_yurut(B, G, y, p["dagitim"], etkin, tuple(i for i, g in enumerate(giris) if g == y + 1), d, stres))
                        self.assertEqual(s[-1], sonuc[yollar[p["kod"]][stres][y - 1]])
                        self.assertEqual(len(d.yerler), veri["atolye"]["yer"] + sum(veri["yatirimlar"][i]["atolye_yer"] for i in etkin))
                kalan = [*d.kuyruk, *(i for _, i in d.yerler if i)]
                self.assertEqual(sum(sayim(s, "onarim_dk")) + sum(periyodik[k] for g in M["vade"] for k in g), yapilan[0] + sum(x[2] for x in kalan))
                self.assertEqual(len(kalan), len({x[1] for x in kalan}))
        self.assertTrue(len(cikan) >= 8 and sum(cikan), cikan)  # En az bir yer, içinde yarım iş varken çıkar.

    def test_kisalan_vardiyanin_dolulugu_kendi_suresine_bolunur(self):
        """Dağıtım E1'i 06:00–10:00'a indirir. Günde altı saatlik torna işi vardır, dört saatlik vardiya tam dolar, %50 görünmez."""
        veri = degis(SADE, yeniden_dagitim__degisim=[dict(tur="vardiya", ekip="E1", bas="06:00", son="10:00")])
        d = yatirim.deney(veri, 1)
        plan = {p["kod"]: p["dugum"]["normal"] for p in d["planlar"]}
        self.assertEqual((d["dugumler"][plan["d1-0"][0]]["doluluk"]["E1"], d["dugumler"][plan["d1-0"][0]]["doluluk"]["T1"]), (1, .5))
        self.assertLessEqual(max(v for n in d["dugumler"] for v in n["doluluk"].values()), 1)


class Agac(unittest.TestCase):
    def test_paylasilan_yil_ayri_yurutmeyle_ayni(self):
        """Büyük örnekte beş plan, ağacı kullanmadan baştan sona yürütülünce bütün yıl sayımları aynıdır."""
        M = yatirim.model(ORNEK)
        dugumler, yollar = yatirim.agac(M, M["planlar"])
        self.assertEqual((len(M["planlar"]), len(dugumler)), (50, 208))
        secilen = Random(2).sample(M["planlar"], 4) + [p for p in M["planlar"] if p["kod"] == "d1-4-2"]
        alt, alt_yol = yatirim.agac(M, secilen)
        G = filo.Gelecek(M, 77, 3)
        sonuc, _ = yatirim.yurut(M, filo.Bellek(M), G, alt, 100)
        for p in secilen:
            for stres in (False, True):
                d, B = filo.ilk_durum(M, G), filo.Bellek(M)
                giris = [o + x["devre"] if o else 99 for x, o in zip(M["yatirimlar"], p["siparis"])]
                for y in range(1, 6):
                    r = filo.yil_yurut(B, G, y, p["dagitim"], tuple(i for i, g in enumerate(giris) if g <= y), tuple(i for i, g in enumerate(giris) if g == y + 1), d, stres)
                    self.assertEqual(r, sonuc[alt_yol[p["kod"]][stres][y - 1]])
        for kod, (normal, stresli) in yollar.items():  # Kesinti yılına kadar iki yol aynı düğümdür.
            self.assertEqual(normal[:M["stres"]["yil"] - 1], stresli[:M["stres"]["yil"] - 1])
            self.assertNotEqual(normal[M["stres"]["yil"] - 1], stresli[M["stres"]["yil"] - 1])

    def test_butceye_giren_planlar(self):
        """50 planın bütçe durumu elle: torna yalnız 2. ve 4. yıl, atölye her yıl sığar, ikisi aynı yıla sığmaz."""
        M = yatirim.model(ORNEK)
        disi = {p["kod"] for p in M["planlar"] if yatirim.butce_durumu(M, p, yatirim.ayar(M))[0]}
        beklenen = {f"d{d}-{a}-{b}" for d in (0, 1) for a, b in product(range(5), repeat=2) if a in (1, 3) or a and a == b}
        self.assertEqual((disi, len(disi)), (beklenen, 24))


class Belirlenimlik(unittest.TestCase):
    def test_isci_ve_is_bolumu_sonucu_degistirmez(self):
        """Arızalı küçük filoda tek süreç, iki süreç ve başka iş bölümü aynı kaydı üretir."""
        veri = degis(SADE, turler__0__ariza_10000_saat=[40, 41, 42, 43, 44], teyit__tohumlar=[2])
        ilk = yatirim.deney(veri, 1)
        with mock.patch.object(yatirim, "COK_IS", 0):
            self.assertEqual(yatirim.deney(veri, 2), ilk)
        with mock.patch.object(yatirim, "parcala", lambda a, b, boy=2: [[i] for i in range(a, b)]):
            self.assertEqual(yatirim.deney(veri, 1), ilk)
        self.assertNotEqual(yatirim.deney(degis(veri, tohum=5), 1)["dugumler"], ilk["dugumler"])

    def test_kosul_ve_teyit_ana_sonucu_degistirmez(self):
        a, b = yatirim.deney(degis(KUCUK, turler__0__ariza_10000_saat=[40] * 5), 1), yatirim.deney(degis(SADE, turler__0__ariza_10000_saat=[40] * 5), 1)
        for ad in ("planlar", "dugumler", "karar", "darbogaz", "kapatma", "iz", "kapasite", "pencereler"):
            self.assertEqual(a[ad], b[ad])


if __name__ == "__main__":
    unittest.main()

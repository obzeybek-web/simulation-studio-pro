"""Kesit hesabı: elle sayılmış yaşam tablosu, paydalar, sansür, açık onarım, dış dönem sızıntısı ve aralıklar."""
import copy
from decimal import Decimal, localcontext
from fractions import Fraction
from itertools import product
import json
from math import comb, exp, factorial, isfinite, lgamma, log
from pathlib import Path
import random
from statistics import fmean, stdev
import sys
from time import perf_counter
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import aralik
import gecmis
from reliability import _kaplan_meier, analyze

ORNEK = json.loads((ROOT / "examples/rams.json").read_text(encoding="utf-8"))
VARSAYIM = {g["id"]: g["ariza_10000_saat"] for g in ORNEK["gruplar"]}


def ariza(saat, sayac, donus, kayit=None, onarim=None):
    return dict(tur="ariza", saat=saat, sayac=sayac, kayit=saat if kayit is None else kayit,
                onarim=saat if onarim is None else onarim, donus=donus)


def kucuk():
    """Kesim 100, bitiş 160. A1 iki kez arızalanır. A2'nin onarımı kesimde açıktır ve 120'de biter."""
    return dict(kesim=100, son=160, asgari_maruziyet=50, birimler=[
        dict(id="A1", grup="g", okumalar=[[0, 100], [100, 150], [160, 180]],
             olaylar=[ariza(20, 110, 30), dict(tur="bildirim", saat=50), ariza(60, 130, 70)]),
        dict(id="A2", grup="g", okumalar=[[0, 0], [100, 40], [160, 60]], olaylar=[ariza(70, 40, 120)])])


class ElleSayilanKesit(unittest.TestCase):
    def setUp(self):
        self.r = gecmis.incele(kucuk(), dict(g=300))
        self.e = self.r["egitim"]["g"]

    def test_paydalar_ayri(self):
        beklenen = dict(maruziyet=90, takvim=200, ariza=3, yinelenen=1, sansur=1, durus_ariza=50, bildirim=1,
                        kullanilabilirlik=.75, arizasiz_pay=.75, durum="yeterli")
        self.assertEqual({k: self.e[k] for k in beklenen}, beklenen)
        self.assertAlmostEqual(self.e["hiz"], 10000 * 3 / 90, places=5)  # Takvim saatine değil hizmete bölünür.
        self.assertNotAlmostEqual(self.e["hiz"], 10000 * 3 / 200, places=0)

    def test_yasam_tablosu(self):
        # Aralar 10, 20, 40 arıza ve 20 sansür. Aynı saatteki sansür o saatin risk kümesindedir.
        self.assertEqual([(s["saat"], s["risk"], s["ariza"], s["sansur"], s["sagkalim"]) for s in self.e["yasam"]],
                         [(10, 4, 1, 0, .75), (20, 3, 1, 1, .5), (40, 1, 1, 0, 0)])

    def test_acik_onarim_bitmis_sayilmaz(self):
        self.assertEqual(self.e["onarim"], dict(kapali=2, acik=1, kapali_ortalama=10, alt_ortalama=round(50 / 3, 6), medyan=10))
        # Kapanış saati kesimden sonra öğrenilir. Eğitim onu görmez.
        uzun = kucuk()
        uzun["birimler"][1]["olaylar"][0]["donus"] = 139
        self.assertEqual(gecmis.incele(uzun, dict(g=300))["egitim"], self.r["egitim"])

    def test_dis_donem_devreden_durus(self):
        d = self.r["dis_donem"]["g"]
        beklenen = dict(maruziyet=50, takvim=120, ariza=0, devreden=1, durus_ariza=20, sansur=2)
        self.assertEqual({k: d[k] for k in beklenen}, beklenen)
        self.assertEqual(d["onarim"]["kapali"], 0)  # Önceki dönemin onarım süresi buraya kısa görünerek girmez.

    def test_bildirim_hizi_degistirmez(self):
        v = kucuk()
        v["birimler"][0]["olaylar"][1:1] = [dict(tur="bildirim", saat=s) for s in range(31, 49)]
        e = gecmis.incele(v, dict(g=300))["egitim"]["g"]
        self.assertEqual((e["bildirim"], e["ariza"], e["hiz"]), (19, 3, self.e["hiz"]))

    def test_planli_bakim_ariza_degildir(self):
        v = kucuk()
        v["birimler"][0]["olaylar"].append(dict(tur="bakim", saat=80, sayac=140, donus=90))
        e = gecmis.incele(v, dict(g=300))["egitim"]["g"]
        self.assertEqual((e["ariza"], e["durus_bakim"], e["durus_ariza"], e["hiz"]), (3, 10, 50, self.e["hiz"]))
        self.assertEqual((e["kullanilabilirlik"], e["arizasiz_pay"]), (.7, round(140 / 190, 6)))


class EskiHesaplaUyum(unittest.TestCase):
    def test_kapali_kesitte_reliability_ile_ayni(self):
        """Sayaç hizmet saatine eşit ilerlerse iki ayrı okuyucu aynı sayıları verir."""
        eski = json.loads((ROOT / "examples/archive.json").read_text(encoding="utf-8"))
        birimler = []
        for b in eski["arsiv"] + eski["dis_donem"]:
            olaylar, durus = [], 0
            for e in sorted(b["olaylar"], key=lambda x: x["saat"]):
                if e["tur"] == "bildirim":
                    olaylar.append(dict(tur="bildirim", saat=e["saat"]))
                    continue
                o = e["is_emri"]
                olaylar.append(ariza(e["saat"], e["saat"] - b["bas_saat"] - durus, o["son_saat"], e["kayit_saat"], o["bas_saat"]))
                durus += o["son_saat"] - e["saat"]
            birimler.append(dict(id=b["id"], grup="g", olaylar=olaylar,
                                 okumalar=[[b["bas_saat"], 0], [b["son_saat"], b["hizmet_saat"]]]))
        r = gecmis.incele(dict(kesim=20, son=32, asgari_maruziyet=1, birimler=birimler), dict(g=750))
        beklenen = analyze(eski)
        for yeni, eski_ in ((r["egitim"]["g"], beklenen), (r["dis_donem"]["g"], beklenen["dis_donem"])):
            self.assertEqual((yeni["maruziyet"], yeni["ariza"], yeni["bildirim"], yeni["durus_ariza"], yeni["yinelenen"]),
                             tuple(eski_[k] for k in ("maruziyet_saat", "ariza", "bildirim", "durus_saat", "tekrar")))
            self.assertAlmostEqual(yeni["hiz"], 10 * eski_["ariza_1000_saat"], places=5)
            self.assertAlmostEqual(yeni["kullanilabilirlik"], eski_["kullanilabilirlik"], places=6)


class Sizinti(unittest.TestCase):
    def test_kesimden_sonrasi_egitimi_degistirmez(self):
        ilk = gecmis.incele(ORNEK["gecmis"], VARSAYIM)
        v = copy.deepcopy(ORNEK["gecmis"])
        silinen = 0
        for b in v["birimler"]:
            once = len(b["olaylar"])
            b["olaylar"] = [e for e in b["olaylar"] if e["saat"] < v["kesim"]]
            silinen += once - len(b["olaylar"])
            for e in b["olaylar"]:  # Kesimde açık onarımların gerçek bitişi de gizlensin.
                if e["tur"] == "ariza" and e["donus"] > v["kesim"]:
                    e["donus"] = v["kesim"] + 1
        son = gecmis.incele(v, VARSAYIM)
        self.assertGreater(silinen, 30)
        self.assertEqual(son["egitim"], ilk["egitim"])
        self.assertEqual((son["varsayim"], son["destek"]), (ilk["varsayim"], ilk["destek"]))
        self.assertNotEqual(son["dis_donem"], ilk["dis_donem"])

    def test_gec_kayit_egitimde_gorunmez(self):
        v = kucuk()
        v["birimler"][0]["olaylar"][2]["kayit"] = 101
        r = gecmis.incele(v, dict(g=300))
        self.assertEqual((r["egitim"]["g"]["ariza"], r["egitim"]["g"]["gec_kayit"]), (2, 0))
        self.assertEqual((r["dis_donem"]["g"]["ariza"], r["dis_donem"]["g"]["gec_kayit"]), (0, 1))
        v["birimler"][0]["olaylar"][2]["kayit"] = 100
        self.assertEqual(gecmis.incele(v, dict(g=300))["egitim"]["g"]["ariza"], 3)

    def test_ornek_kesitte_basarisiz_kiyas_gizlenmez(self):
        r = gecmis.incele(ORNEK["gecmis"], VARSAYIM)
        k = r["kiyas"]
        self.assertEqual({g: x["durum"] for g, x in k["gruplar"].items()},
                         dict(elektrikli="icinde", dizel="disinda", cift_modlu="kiyaslanmadi"))
        self.assertEqual((k["gruplar"]["dizel"]["aralik"], k["gruplar"]["dizel"]["gozlenen"]), ([8, 26], 28))
        self.assertEqual(r["egitim"]["dizel"]["onarim"]["acik"], 1)
        self.assertGreater(r["egitim"]["dizel"]["onarim"]["alt_ortalama"], r["egitim"]["dizel"]["onarim"]["kapali_ortalama"])
        self.assertEqual(r["dis_donem"]["elektrikli"]["gec_kayit"], 1)


class YetersizMaruziyet(unittest.TestCase):
    def test_sifir_ve_az_maruziyet_hiz_vermez(self):
        v = kucuk()
        v["birimler"].append(dict(id="B1", grup="bos", okumalar=[[0, 7], [160, 7]], olaylar=[]))
        v["birimler"][-1]["okumalar"].insert(1, [100, 7])
        v["birimler"].append(dict(id="C1", grup="az", okumalar=[[0, 0], [90, 49]], olaylar=[]))
        r = gecmis.incele(v, dict(g=300, bos=10, az=10, olmayan=10))
        e = r["egitim"]
        self.assertEqual({g: (x["durum"], x["hiz"]) for g, x in e.items() if g != "g"},
                         dict(bos=("yok", None), az=("yetersiz", 0), olmayan=("yok", None)))
        self.assertIsNone(e["bos"]["hiz_aralik"])
        self.assertGreater(e["az"]["hiz_aralik"][1], 700)  # Sıfır arıza, sıfır risk demek değildir.
        self.assertEqual({g: r["destek"][g] for g in ("bos", "az", "olmayan")}, dict.fromkeys(("bos", "az", "olmayan"), "kesit_yetersiz"))
        self.assertEqual(r["kiyas"]["gruplar"]["bos"]["durum"], "kiyaslanmadi")
        self.assertIsNone(e["olmayan"]["kullanilabilirlik"])

    def test_hic_kiyas_yoksa_kayip_yok(self):
        v = kucuk()
        v["asgari_maruziyet"] = 91
        self.assertIsNone(gecmis.incele(v, dict(g=300))["kiyas"]["kayip"])


def tek_birim(okumalar, arizalar, kimlik="S1", grup="g"):
    """arizalar: (saat, sayaç, dönüş)"""
    return dict(id=kimlik, grup=grup, okumalar=okumalar, olaylar=[ariza(t, s, d) for t, s, d in arizalar])


class DonemSiniri(unittest.TestCase):
    """Dış dönem ilk arızadan değil kesimden başlar. Aralığın o ana kadarki yaşı kaybolmaz."""

    def dis(self, *birimler, kesim=100, son=200):
        return gecmis.incele(dict(kesim=kesim, son=son, asgari_maruziyet=10, birimler=list(birimler)), dict(g=300))["dis_donem"]["g"]

    @staticmethod
    def satirlar(d):
        return [(s["saat"], s["risk"], s["ariza"], s["sansur"], round(s["sagkalim"], 4)) for s in d["yasam"]]

    def test_kesimde_ve_hemen_sonra_ariza(self):
        # S1: son yenileme sayaç 20. Kesimde sayaç 60, yaş 40 ve tam o an arıza. Sonra 60 saat arızasız.
        # S2: gözlem başından beri 50 saat, kesimden bir saat sonra sayaç ilerlemeden arıza. Sonra 40 saat arızasız.
        d = self.dis(tek_birim([[0, 0], [100, 60], [200, 120]], [(30, 20, 40), (100, 60, 110)]),
                     tek_birim([[0, 0], [100, 50], [200, 90]], [(101, 50, 111)], "S2"))
        self.assertEqual((d["ariza"], d["maruziyet"], d["yinelenen"], d["sansur"]), (2, 100, 0, 2))
        self.assertEqual(self.satirlar(d), [(40, 3, 1, 1, .6667), (50, 2, 1, 0, .3333), (60, 1, 0, 1, .3333)])
        self.assertTrue(all(s["saat"] > 0 for s in d["yasam"]))

    def test_devreden_yas_gec_giristir(self):
        # Kesimde yaşı 80 olan S1, 30 yaşındaki S2 arızasında risk kümesinde değildir.
        d = self.dis(tek_birim([[0, 0], [100, 80], [200, 140]], [(150, 110, 160)]),
                     tek_birim([[0, 0], [100, 70], [200, 130]], [(80, 60, 90), (120, 90, 130)], "S2"))
        # S1: 80 → 110 arıza, sonra 0 → 30 sansür. S2: 10 → 30 arıza, sonra 0 → 40 sansür.
        self.assertEqual(self.satirlar(d), [(30, 3, 1, 1, .6667), (40, 1, 0, 1, .6667), (110, 1, 1, 0, 0)])

    def test_olay_maruziyet_ve_sansur_korunur(self):
        """Ara uzunlukları dönem içi hizmete iner. Arıza ve sansür sayısı tablo toplamına eşittir."""
        r = gecmis.incele(ORNEK["gecmis"], VARSAYIM)
        k = gecmis.oku(ORNEK["gecmis"], VARSAYIM)
        for donem, bas, son in (("egitim", 0, k["kesim"]), ("dis_donem", k["kesim"], k["son"])):
            for g, d in r[donem].items():
                self.assertEqual((sum(s["ariza"] for s in d["yasam"]), sum(s["sansur"] for s in d["yasam"])), (d["ariza"], d["sansur"]))
                self.assertTrue(all(s["saat"] > 0 and s["risk"] >= s["ariza"] + s["sansur"] for s in d["yasam"]))
            for b in k["birimler"]:
                if x := gecmis.birim_donemi(b, bas, son):
                    self.assertEqual(sum(c - g for g, c, _ in x["aralar"]), x["maruziyet"], b["id"])

    def test_gec_giris_yoksa_eski_tabloyla_ayni(self):
        z = random.Random("tablo")
        for _ in range(60):
            x = [(z.randrange(1, 12), z.random() < .6) for _ in range(z.randrange(1, 25))]
            eski = _kaplan_meier([dict(ilk_takip_saat=s, ariza=oldu) for s, oldu in x])
            yeni = gecmis.tablo([(0, s, oldu) for s, oldu in x])
            self.assertEqual([(s["saat"], s["risk"], s["ariza"], s["sansur"]) for s in yeni], [(s["saat"], s["risk"], s["ariza"], s["sansur"]) for s in eski])
            for a, b in zip(yeni, eski):
                self.assertAlmostEqual(a["sagkalim"], b["sagkalim"], places=5)

    def test_gec_giris_ayri_sayimla_ayni(self):
        z = random.Random("geç giriş")
        for _ in range(60):
            x = [(g, g + z.randrange(1, 9), z.random() < .5) for g in (z.randrange(0, 9) for _ in range(z.randrange(1, 20)))]
            sag = Fraction(1)
            for s in gecmis.tablo(x):
                t = s["saat"]
                risk, olen = sum(g < t <= c for g, c, _ in x), sum(c == t and oldu for _, c, oldu in x)
                sag *= Fraction(risk - olen, risk)
                self.assertEqual((s["risk"], s["ariza"]), (risk, olen))
                self.assertAlmostEqual(s["sagkalim"], float(sag), places=12)


class KiyasNedeni(unittest.TestCase):
    def kesit(self, dis_sayac, asgari=10):
        return gecmis.incele(dict(kesim=100, son=200, asgari_maruziyet=asgari, birimler=[
            tek_birim([[0, 0], [100, 60], [200, dis_sayac]], [(30, 20, 40)])]), dict(g=300, bos=10))["kiyas"]

    def test_neden_ayri_yazilir(self):
        for dis_sayac, asgari, neden in ((120, 10, None), (60, 10, "dis_donem"), (120, 61, "egitim"), (60, 61, "ikisi")):
            k = self.kesit(dis_sayac, asgari)
            self.assertEqual((k["gruplar"]["g"]["neden"], k["gruplar"]["g"]["durum"] == "kiyaslanmadi"), (neden, neden is not None))
            self.assertEqual((k["gruplar"]["bos"]["neden"], k["kiyaslanan"]), ("ikisi", neden is None))
            self.assertEqual(k["kayip"] is None, neden is not None)


class AsiriDisDonem(unittest.TestCase):
    """Uzun dış dönemde P(0 arıza) sıfıra yuvarlanır. Hesap yine sonlu, hızlı ve doğrudur."""

    @staticmethod
    def kesin_log(k, n, sure, yeni):
        """Altmış basamaklı doğrudan çarpım: Γ(k+r)/(k! Γ(r)) p^r q^k."""
        with localcontext() as c:
            c.prec = 60
            r, t, x = Decimal(2 * n + 1) / 2, Decimal(sure + yeni), Decimal(1)
            for i in range(k):
                x = x * (r + i) / (i + 1)
            return float(x.ln() + r * (Decimal(sure) / t).ln() + k * (Decimal(yeni) / t).ln())

    def test_gecerli_kesit_takilmaz(self):
        olaylar = [(10 * i + 5, 2 * i + 1, 10 * i + 9) for i in range(35)]
        kesit = dict(kesim=1000, son=101000, asgari_maruziyet=100, birimler=[
            tek_birim([[0, 0], [1000, 100], [101000, 100100]], olaylar, f"K{b}") for b in range(5)])
        t = perf_counter()
        r = gecmis.incele(kesit, dict(g=300))
        self.assertLess(perf_counter() - t, 3)
        self.assertEqual((r["egitim"]["g"]["ariza"], r["egitim"]["g"]["maruziyet"], r["dis_donem"]["g"]["maruziyet"]), (175, 500, 500000))
        g = r["kiyas"]["gruplar"]["g"]
        self.assertEqual((g["durum"], g["beklenen"], g["gozlenen"]), ("disinda", 175000, 0))
        self.assertTrue(130000 < g["aralik"][0] < 175000 < g["aralik"][1] < 220000)
        # Sıfır arızanın eksi log olasılığı kapalı formüldür: (n + 1/2) ln(1 + yeni / eski).
        self.assertAlmostEqual(r["kiyas"]["kayip"]["grup"], 175.5 * log(1001), places=4)
        json.dumps(r, allow_nan=False)

    def test_aralik_ayri_toplamla_ayni(self):
        """Log toplamı baştan sona elle biriktirilir. Eski yöntemin taştığı ve taşmadığı girdiler birlikte."""
        for n, sure, yeni in ((0, 50, 50), (3, 100, 1), (12, 300, 100), (28, 5000, 900), (175, 500, 50000), (400, 900, 9000)):
            r, k, birik, uclar = n + .5, 0, 0.0, []
            while len(uclar) < 2:
                birik += exp(lgamma(k + r) - lgamma(r) - lgamma(k + 1) + r * log(sure / (sure + yeni)) + k * log(yeni / (sure + yeni)))
                while len(uclar) < 2 and birik >= (.025, .975)[len(uclar)]:
                    uclar.append(k)
                k += 1
            self.assertEqual(aralik.sonraki_aralik(n, sure, yeni), uclar, (n, sure, yeni))

    def test_log_olasilik_kesin_degerle_ayni(self):
        for k, n, sure, yeni in ((0, 0, 1, 1), (3, 2, 10, 4), (40, 12, 300, 100), (900, 175, 500, 2500), (0, 175, 500, 500000), (2000, 2400, 100, 90),
                                 (5, 0, 1, 40_000_000), (5, 2400, 40_000_000, 1)):
            x = aralik.sonraki_log(k, n, sure, yeni)
            self.assertAlmostEqual(x / self.kesin_log(k, n, sure, yeni), 1, places=11, msg=str((k, n, sure, yeni)))
        for k, p in ((0, .5 ** .5), (1, .5 ** .5 / 4), (2, .5 ** .5 * 3 / 32)):  # n = 0, eşit süre: elle.
            self.assertAlmostEqual(exp(aralik.sonraki_log(k, 0, 7, 7)), p, places=14)

    def test_sozlesmenin_koseleri(self):
        """Kırk birim, birim başına en çok 60 olay ve bir milyon saat. Bütün köşeler sonlu ve sıralıdır."""
        sureler = (1, 7, 1000, 1_000_000, 40_000_000)
        t = perf_counter()
        for n, sure, yeni in product((0, 1, 60, 2400), sureler, sureler):
            a, b = aralik.sonraki_aralik(n, sure, yeni)
            self.assertTrue(0 <= a <= b < 10**13, (n, sure, yeni, a, b))
            F = lambda k: aralik.sonraki_altinda(k, n, sure, yeni) if k >= 0 else 0
            self.assertTrue(F(a - 1) < .025 <= F(a) and F(b - 1) < .975 <= F(b), (n, sure, yeni))
            for g in (0, 1, n, 2400):
                self.assertTrue(isfinite(aralik.sonraki_kayip(n, sure, yeni, g)) and aralik.sonraki_kayip(n, sure, yeni, g) >= 0)
        self.assertLess(perf_counter() - t, 20)

    def test_birikim_iki_yoldan_ayni(self):
        for n, sure, yeni in ((0, 9, 4), (12, 300, 100), (175, 500, 5000)):
            birik = 0.0
            for k, p in zip(range(300), (p for _, p in aralik.sonraki(n, sure, yeni))):
                birik += p
                self.assertAlmostEqual(aralik.sonraki_altinda(k, n, sure, yeni), birik, places=11)

    def test_yakinsamayan_hesap_aciklamayla_durur(self):
        with mock.patch.object(aralik, "AZAMI_ADIM", 3), self.assertRaisesRegex(ValueError, "yakınsamadı"):
            aralik.sonraki_aralik(175, 500, 500000)


class GecersizKesit(unittest.TestCase):
    def test_yaniltici_kayit_reddedilir(self):
        A = lambda v: v["birimler"][0]
        for ad, boz in {
            "ondalık saat": lambda v: A(v)["olaylar"][0].update(saat=20.0), "mantıksal": lambda v: v.update(kesim=True),
            "kesim sonda": lambda v: v.update(kesim=160), "sayaç geriye": lambda v: A(v)["okumalar"].__setitem__(1, [100, 120]),
            "sayaç takvimden hızlı": lambda v: A(v)["okumalar"].__setitem__(2, [160, 211]),
            "duruşta artan sayaç": lambda v: v["birimler"][1]["okumalar"].__setitem__(1, [100, 41]),
            "eksik kesim okuması": lambda v: A(v)["okumalar"].pop(1), "çakışan duruş": lambda v: A(v)["olaylar"][2].update(saat=29, sayac=110),
            "hizmetsiz ikinci arıza": lambda v: A(v)["olaylar"][2].update(saat=30, sayac=110),
            "gelecekten kayıt": lambda v: A(v)["olaylar"][0].update(kayit=19), "ters onarım": lambda v: A(v)["olaylar"][0].update(onarim=30),
            "gözlem dışı": lambda v: A(v)["olaylar"][2].update(saat=160), "tanımsız grup": lambda v: A(v).update(grup="x"),
            "yinelenen birim": lambda v: A(v).update(id="A2"), "bilinmeyen tür": lambda v: A(v)["olaylar"][1].update(tur="uyari"),
            "fazla alan": lambda v: A(v)["olaylar"][1].update(not_="x"), "liste değil": lambda v: A(v).update(olaylar={}),
            "tür listesi": lambda v: A(v)["olaylar"][1].update(tur=[]), "bitmemiş bakım": lambda v: A(v)["olaylar"].append(
                dict(tur="bakim", saat=80, sayac=140, donus=None)), "sıfır asgari": lambda v: v.update(asgari_maruziyet=0),
        }.items():
            v = kucuk()
            boz(v)
            with self.subTest(ad=ad), self.assertRaises(ValueError):
                gecmis.incele(v, dict(g=300))


class Araliklar(unittest.TestCase):
    def test_bilinen_degerler(self):
        for n, alt, ust in ((0, 0, 3.6889), (1, .0253, 5.5716), (5, 1.6235, 11.6683), (10, 4.7954, 18.3904), (100, 81.3639, 121.6272)):
            a, b = aralik.poisson(n)
            self.assertAlmostEqual(a, alt, places=3)
            self.assertAlmostEqual(b, ust, places=3)
        self.assertEqual([round(x, 4) for x in aralik.oran(5, 10)], [.2366, .7634])
        self.assertEqual([round(x, 4) for x in aralik.oran(0, 10)], [0, .2775])
        for v, t in ((9, 2.262157), (29, 2.045230), (199, 1.971957)):
            self.assertAlmostEqual(aralik.t_kritik(v), t, delta=.001)

    def test_poisson_ucunda_ayri_toplam(self):
        for n in (1, 4, 28):
            a, b = aralik.poisson(n)
            birik = lambda k, m: sum(m**i * exp(-m) / factorial(i) for i in range(k + 1))
            self.assertAlmostEqual(1 - birik(n - 1, a), .025, places=9)
            self.assertAlmostEqual(birik(n, b), .025, places=9)

    def test_sonraki_donem_olasiligi(self):
        p = [x for _, x in zip(range(400), (p for _, p in aralik.sonraki(12, 300, 100)))]
        self.assertAlmostEqual(sum(p), 1, places=12)
        self.assertAlmostEqual(sum(k * x for k, x in enumerate(p)), 12.5 / 3, places=9)
        a, b = aralik.sonraki_aralik(12, 300, 100)
        self.assertLess(sum(p[:a]), .025)
        self.assertGreaterEqual(sum(p[:b + 1]), .975)
        self.assertLess(sum(p[:b]), .975)

    def test_uc_durumlar(self):
        self.assertIsNone(aralik.oran(0, 0))
        self.assertIsNone(aralik.eslenmis(0, 0, 0))
        a, b = aralik.eslenmis(0, 0, 100)  # Hiç ayrışma yoksa da fark sıfır diye kesinleşmez.
        self.assertAlmostEqual(a, -b)
        self.assertGreater(b, .01)
        self.assertEqual(aralik.oran(100, 100)[1], 1)
        self.assertLess(aralik.oran(100, 100)[0], .97)
        self.assertEqual(aralik.ortalama(0, 0, 0), dict(ort=None, sapma=None, aralik=None))
        self.assertEqual(aralik.ortalama(1, 7, 49), dict(ort=7, sapma=None, aralik=None))
        self.assertIsNone(aralik.ortalama(5, 15, 55)["aralik"])
        self.assertEqual(aralik.ortalama(50, 150, 450), dict(ort=3, sapma=0, aralik=[3, 3]))

    def test_tam_sayi_toplami_ayri_hesapla_ayni(self):
        z = random.Random(5)
        x = [z.randrange(-9, 31) for _ in range(83)]
        r = aralik.ortalama(len(x), sum(x), sum(v * v for v in x))
        self.assertAlmostEqual(r["ort"], fmean(x), places=5)
        self.assertAlmostEqual(r["sapma"], stdev(x), places=5)

    def test_iki_yuz_deneyde_kapsama(self):
        """Tanı testi. Tohum tek seferde sabitlendi. Nominal %95 aralık 200 deneyin %91–99'unda gerçeği kapsamalı."""
        z = random.Random("kapsama-tek-tohum")
        deger, olasilik = (0, 1, 2, 7), (Fraction(1, 2), Fraction(1, 4), Fraction(1, 5), Fraction(1, 20))
        ort = sum(v * p for v, p in zip(deger, olasilik))
        var = sum(v * v * p for v, p in zip(deger, olasilik)) - ort**2
        self.assertEqual((ort, var), (1, Fraction(5, 2)))
        kapsar = dict(oran=0, nadir=0, eslenmis=0, ortalama=0)
        for _ in range(200):
            x = sum(z.random() < .3 for _ in range(200))
            a, b = aralik.oran(x, 200)
            kapsar["oran"] += a <= .3 <= b
            x = sum(z.random() < .01 for _ in range(400))
            a, b = aralik.oran(x, 400)
            kapsar["nadir"] += a <= .01 <= b
            cift = z.choices((1, -1, 0), (.12, .05, .83), k=300)
            a, b = aralik.eslenmis(cift.count(1), cift.count(-1), 300)
            kapsar["eslenmis"] += a <= .07 <= b
            y = z.choices(deger, [float(p) for p in olasilik], k=200)
            a, b = aralik.ortalama(200, sum(y), sum(v * v for v in y))["aralik"]
            kapsar["ortalama"] += a <= 1 <= b
        for ad, n in kapsar.items():
            with self.subTest(ad=ad, n=n):
                self.assertTrue(182 <= n <= 198, n)

    def test_wilson_kesin_kapsama_ayri_sayim(self):
        # Tekrara dayanmayan ek denetim: bütün binom sonuçları toplanır.
        for p, n in ((.05, 200), (.4, 200), (.97, 800)):
            q = sum(comb(n, x) * p**x * (1 - p)**(n - x) for x in range(n + 1)
                    if (a := aralik.oran(x, n))[0] <= p <= a[1])
            self.assertTrue(.92 < q < .98, (p, n, q))


if __name__ == "__main__":
    unittest.main()

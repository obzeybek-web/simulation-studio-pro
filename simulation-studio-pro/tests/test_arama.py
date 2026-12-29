"""Arama şeması, planlar, dayanaklar ve takma adlar."""
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import arama
import dil
from test_dil import O, eksik_taslak, kisit
from test_model import KISILER, taslak

K = "/arama/kararlar/0"
H = "/arama/hedefler/0"
D = "/arama/duyarlilik/0"
B = "/arama/bilgi"
GEL = "/turler/0/gelis/ortalama"
SURE = "/turler/0/sure/0/ortalama"


def bagla(t, alan, soz, hesap):
    t["soru"] += f" {soz}."
    t["dayanak"].append(dict(alan=alan, soz=soz, sira=1, hesap=str(hesap)))


def ornek():
    t = taslak(KISILER[0], tekrar=30, tohum=4219)
    karar = dict(tur="adet", kaynak=KISILER[0]["usta"], alt=1, ust=2, maliyet=0)
    t.update(sema="arama-1", arama=dict(
        mod="en_ucuz", para="TL", kararlar=[karar], sabit_maliyet=0,
        hedefler=[kisit(O(), "en_cok", 10)], yon=None, pareto=None,
        duyarlilik=[], bilgi=None))
    bagla(t, K + "/alt", "Alt sınır 1 kişi", 1)
    bagla(t, K + "/ust", "Üst sınır 2 kişi", 2)
    bagla(t, H + "/deger", "Bekleme hedefi 10 dakika", 10)
    return t


def sayi(**ek):
    return dict(dict(tur="sayi", yol=GEL, alt=8, ust=8.3, adim=.1, maliyet=0), **ek)


def bilgi(**ek):
    return dict(dict(yol=GEL, degerler=[8, 14], olasilik=None,
                     ceza=dict(olcu=O(), birim=5)), **ek)


class Arama(unittest.TestCase):
    def test_hata_yollari(self):
        a = ornek()["arama"]
        k, h = a["kararlar"][0], a["hedefler"][0]
        kural = dict(tur="kural", maliyet=dict(sira=0, kisa=0))
        d = dict(yol=GEL, yuzde=10)

        def karar(**ek):
            return dict(kararlar=[dict(k, **ek)])

        def hedef(**ek):
            return dict(hedefler=[dict(h, **ek)])

        vakalar = [
            ("alt_ustten_buyuk", K + "/ust", karar(alt=3)),
            ("alt_sifir", K + "/alt", karar(alt=0)),
            ("ust_1001", K + "/ust", karar(ust=1001)),
            ("alt_ondalik", K + "/alt", karar(alt=1.5)),
            ("plan_501", "/arama/kararlar", karar(ust=501)),
            ("ayni_kaynak", "/arama/kararlar/1/kaynak", dict(kararlar=[k, k])),
            ("olmayan_kaynak", K + "/kaynak", karar(kaynak="Olmayan")),
            ("iki_kural", "/arama/kararlar/2/tur", dict(kararlar=[k, kural, kural])),
            ("bes_karar", "/arama/kararlar", dict(kararlar=[k] * 5)),
            ("bos_kararlar", "/arama/kararlar", dict(kararlar=[])),
            ("bos_hedefler", "/arama/hedefler", dict(hedefler=[])),
            ("dort_hedef", "/arama/hedefler", dict(hedefler=[h] * 4)),
            ("bilinmeyen_olcu", H + "/olcu", hedef(olcu=O("bilinmeyen"))),
            ("sinir_esit", H + "/sinir", hedef(sinir="esit")),
            ("eksi_hedef", H + "/deger", hedef(deger=-1)),
            ("eksi_maliyet", K + "/maliyet", karar(maliyet=-1)),
            ("maliyet_2e9", K + "/maliyet", karar(maliyet=2e9)),
            ("eksi_sabit_maliyet", "/arama/sabit_maliyet", dict(sabit_maliyet=-1)),
            ("para_gbp", "/arama/para", dict(para="GBP")),
            ("mod_en_iyi", "/arama/mod", dict(mod="en_iyi")),
            ("yon_dolu", "/arama/yon", dict(yon="en_kucuk")),
            ("geri_adet", K + "/tur", dict(mod="geri", yon="en_buyuk")),
            ("izinsiz_yol", K + "/yol", dict(kararlar=[sayi(yol="/ufuk")])),
            ("adim_sifir", K + "/adim", dict(kararlar=[sayi(adim=0)])),
            ("duyarlilik_yuzde_51", D + "/yuzde", dict(duyarlilik=[dict(d, yuzde=51)])),
            ("duyarlilik_yuzde_0", D + "/yuzde", dict(duyarlilik=[dict(d, yuzde=0)])),
            ("duyarlilik_ayni_yol", "/arama/duyarlilik/1/yol", dict(duyarlilik=[d, d])),
            ("duyarlilik_izinsiz_yol", D + "/yol", dict(duyarlilik=[dict(d, yol="/ufuk")])),
            ("bilgi_olasilik_09", B + "/olasilik", dict(bilgi=bilgi(olasilik=[.4, .5]))),
            ("bilgi_tek_deger", B + "/degerler", dict(bilgi=bilgi(degerler=[8]))),
            ("bilgi_yinelenen_deger", B + "/degerler", dict(bilgi=bilgi(degerler=[8, 8]))),
            ("pareto_sil", "/arama", {}),
        ]
        for ad, yol, ek in vakalar:
            with self.subTest(ad=ad):
                t = ornek()
                t["arama"].update(deepcopy(ek))
                if ad == "pareto_sil":
                    del t["arama"]["pareto"]
                sonuc = arama.taslak_denetle(t)
                self.assertEqual(sonuc["durum"], "duzelt")
                self.assertIn(dict(kod="MODEL", alan=yol), sonuc["hatalar"])
        for ad, yol, ek in (("bilinmeyen_anahtar", "/", dict(yabanci=True)),
                            ("yanlis_sema", "/sema", dict(sema="taslak-1"))):
            with self.subTest(ad=ad):
                sonuc = arama.taslak_denetle(dict(ornek(), **ek))
                self.assertEqual(sonuc["durum"], "duzelt")
                self.assertIn(dict(kod="SEMA", alan=yol), sonuc["hatalar"])

    def test_izgara_ve_carpim_sirasi(self):
        t = ornek()
        m, a = t["model"], t["arama"]
        a["kararlar"] = [sayi()]
        arama.denetle(m, a)
        self.assertEqual(arama.planlar(m, a), [(8,), (8.1,), (8.2,), (8.3,)])
        self.assertIs(type(arama.planlar(m, a)[0][0]), int)
        a["kararlar"].append(dict(tur="kural", maliyet=dict(sira=0, kisa=5)))
        self.assertEqual(arama.planlar(m, a),
                         [(x, y) for x in (8, 8.1, 8.2, 8.3) for y in ("sira", "kisa")])
        yeni = arama.uygula(m, a, (8.3, "kisa"))
        self.assertEqual((yeni["turler"][0]["gelis"]["ortalama"], yeni["kural"]), (8.3, "kisa"))
        self.assertEqual((m["turler"][0]["gelis"]["ortalama"], m["kural"]), (10, "sira"))

    def test_plan_siniri(self):
        t = ornek()
        m, a = t["model"], t["arama"]
        a["kararlar"][0]["ust"] = 500
        arama.denetle(m, a)
        self.assertEqual(arama.planlar(m, a), [(i,) for i in range(1, 501)])
        a["kararlar"][0]["ust"] = 501
        with self.assertRaises(dil.ModelHatasi) as hata:
            arama.denetle(m, a)
        self.assertEqual((hata.exception.kod, hata.exception.alan), ("BOYUT", "/arama/kararlar"))

    def test_taslak_korunur_ve_sifir_serbest(self):
        t = ornek()
        once = deepcopy(t)
        d = arama.taslak_denetle(t)
        self.assertEqual((d["durum"], d["hatalar"]), ("hazir", []))
        self.assertEqual(t, once)
        for yol in (K + "/maliyet", "/arama/sabit_maliyet"):
            with self.subTest(yol=yol):
                x = deepcopy(t)
                if yol == K + "/maliyet":
                    x["arama"]["kararlar"][0]["maliyet"] = 1
                else:
                    x["arama"]["sabit_maliyet"] = 1
                self.assertIn(dict(kod="DAYANAK-YOK", alan=yol), arama.taslak_denetle(x)["hatalar"])

    def test_kesin_dayanak(self):
        t = ornek()
        k = t["arama"]["kararlar"][0]
        k["maliyet"] = 532123457
        i = len(t["dayanak"])
        bagla(t, K + "/maliyet", "532123457", 532123457)
        self.assertEqual(arama.taslak_denetle(t)["durum"], "hazir")
        k["maliyet"] = 532123456.7
        once = deepcopy(t)
        self.assertIn(dict(kod="HESAP", dayanak=i), arama.taslak_denetle(t)["hatalar"])
        self.assertEqual(t, once)
        t["dayanak"][i]["soz"] = "olmayan bedel 532123457"
        self.assertIn(dict(kod="SOZ-YOK", dayanak=i), arama.taslak_denetle(t)["hatalar"])

    def test_varsayimlar(self):
        t = ornek()
        t["arama"]["kararlar"].append(sayi(alt=10, ust=12, adim=1))
        t["arama"]["duyarlilik"] = [dict(yol=SURE, yuzde=10)]
        yollar = ["/ufuk", "/kaynaklar/0/adet", GEL, K + "/alt", K + "/ust", D + "/yuzde"]
        yollar += ["/arama/kararlar/1/" + ad for ad in ("alt", "ust", "adim")]
        t["varsayim"] = [dict(alan=p, neden="Deneme aralığı") for p in yollar]
        t["dayanak"] = [d for d in t["dayanak"] if d["alan"] not in yollar]
        t["soru"] = ". ".join(d["soz"] for d in t["dayanak"])
        t["kullanilmayan"] = []
        d = arama.taslak_denetle(t)
        self.assertEqual(d["durum"], "hazir", d)
        self.assertCountEqual(d["varsayim"], yollar)
        t["model"]["kaynaklar"][0]["adet"] = 2
        self.assertIn(dict(kod="VARSAYIM", alan="/kaynaklar/0/adet"), arama.taslak_denetle(t)["hatalar"])

    def test_varsayilamaz(self):
        t = ornek()
        t["arama"]["kararlar"][0]["maliyet"] = 20
        t["arama"]["bilgi"] = bilgi(olasilik=[.25, .75])
        for p, soz, x in [(K + "/maliyet", "Bedel 20 TL", 20), (B + "/ceza/birim", "Ceza 5 TL", 5),
                          (B + "/degerler/0", "İlk durum 8 dakika", 8), (B + "/degerler/1", "Son durum 14 dakika", 14),
                          (B + "/olasilik/0", "İlk olasılık 0,25", .25), (B + "/olasilik/1", "Son olasılık 0,75", .75)]:
            bagla(t, p, soz, x)
        self.assertEqual(arama.taslak_denetle(t)["durum"], "hazir")
        for p in (K + "/maliyet", H + "/deger", B + "/olasilik/0", B + "/degerler/0"):
            with self.subTest(yol=p):
                x = deepcopy(t)
                x["dayanak"] = [d for d in x["dayanak"] if d["alan"] != p]
                x["varsayim"] = [dict(alan=p, neden="Deneme")]
                self.assertIn(dict(kod="VARSAYIM", alan=p), arama.taslak_denetle(x)["hatalar"])

    def test_eksik_ve_takmali(self):
        t = dict(eksik_taslak("amac"), sema="arama-1", arama=None)
        with mock.patch.object(arama, "denetle", side_effect=AssertionError("denetlendi")):
            self.assertEqual(arama.taslak_denetle(t)["durum"], "eksik")
        t = ornek()
        m, a = t["model"], t["arama"]
        a["hedefler"][0]["olcu"] = O("kaynak_adedi", kaynak=KISILER[0]["usta"])
        a["pareto"] = dict(yon="kucult", olcu=O(tur=KISILER[0]["tur"]))
        a["bilgi"] = bilgi(ceza=dict(olcu=O(tur=KISILER[0]["tur"]), birim=5))
        once = deepcopy(t)
        n, b = arama.takmali(m, a)
        self.assertEqual(b["kararlar"][0]["kaynak"], "Kaynak 01")
        self.assertEqual(b["hedefler"][0]["olcu"]["kaynak"], "Kaynak 01")
        for x in (b["pareto"], b["bilgi"]["ceza"]):
            self.assertEqual(x["olcu"]["tur"], "Tür 01")
        arama.denetle(n, b)
        self.assertEqual(t, once)


if __name__ == "__main__":
    unittest.main()

"""Arama sonuçları, istatistik, hizmet bütçesi ve komut sözleşmesi."""
import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import arama
import eniyi_hesap as hesap
import eniyi_sayfa
import motor
import onay
from test_arama import GEL, H, K, bilgi, ornek, sayi
from test_dil import O, S, eksik_taslak, kisit
from test_model import KISILER, Ortak

HAZIR = "ENIYI · Taslak koşmaya hazır değil. eniyi-denetle ile eksikleri görün."
BUYUK = "ENIYI · Arama çok büyük. Seçenek aralığını, süreyi veya tekrarı azaltın."


def girdiler(rastgele=False):
    t = ornek()
    m, a = t["model"], t["arama"]
    if not rastgele:
        m["turler"][0].update(gelis=S(10), sure=[S(15)])
        m["tekrar"] = 1
    a["kararlar"][0]["maliyet"] = 10
    a["hedefler"] = [kisit(O("red_pay"), "en_cok", .5)]
    return m, a


def sabit(*hedefler):
    return lambda n, r, pm: [0, hedefler[n - 1]]


class Hesap(unittest.TestCase):
    def coz(self, m, a, satir):
        def kos(pm, karar, r):
            self.assertIsNone(karar)
            self.assertIsNone(pm["amac"])
            v = satir(pm["kaynaklar"][0]["adet"], r, pm)
            self.assertEqual(len(v), len(pm["olculer"]) + len(pm["kisitlar"]))
            return dict(olculer=v)
        with mock.patch.object(motor, "kos", side_effect=kos) as f:
            sonuc = hesap.coz(m, a)
        return sonuc, f.call_count

    def test_ondalik_gelis_tam_bitis_aninda(self):
        m, a = girdiler()
        t = m["turler"][0]
        t.update(gelis=S(3.4), ilk=15.2, sure=[S(1.4)], sabir=None)
        m["asamalar"][0]["sinir"] = 0
        m["asamalar"][0]["kaynaklar"] = [m["kaynaklar"][0]["ad"]]
        m["kaynaklar"][0]["vardiya"] = None
        m.update(ufuk=24, isinma=0,
                 isler=[dict(ad="Uzun", tur=t["ad"], an=0, sure=[22], kaynaklar=None)],
                 olculer=[O("biten"), O("son_bitis"), O("red_pay")])
        # Tek kaynak 0–22 dolu. 15,2 ve 18,6 reddedilir.
        # 22'de önce bitiş, sonra geliş. Son iş 23,4'te biter.
        # Dört işten ikisi biter, ikisi reddedilir.
        s = hesap.coz(m, a)
        self.assertEqual(s["planlar"][0]["olculer"], [2, 23.4, .5])
        self.assertEqual(s["planlar"][0]["hukum"], "saglar")
        self.assertEqual(s["sonuc"]["durum"], "kanitli")
        self.assertEqual(s["sonuc"]["plan"], 1)

    def test_alti_durum(self):
        vakalar = [
            (False, (1, 0), "kanitli", 2, 0, [1, 1]),
            (True, (1, 0), "denemeyle", 2, 0, [30, 30]),
            (True, (None, 0), "aday", 2, 1, [120, 30]),
            (False, (1, 1), "yok_kanitli", None, 0, [1, 1]),
            (True, (1, 1), "yok_denemeyle", None, 0, [30, 30]),
            (False, (None, None), "belirsiz", None, 2, [1, 1]),
        ]
        for rastgele, v, durum, no, acik, tekrar in vakalar:
            with self.subTest(durum=durum):
                m, a = girdiler(rastgele)
                s, n = self.coz(m, a, sabit(*v))
                self.assertEqual(s["belirli"], not rastgele)
                self.assertEqual(s["sonuc"], dict(durum=durum, plan=no, acik=acik, es=[]))
                self.assertEqual([p["tekrar"] for p in s["planlar"]], tekrar)
                self.assertEqual([p["maliyet"] for p in s["planlar"]], [10, 20])
                self.assertEqual(n, sum(tekrar))

    def test_geri_iki_yon(self):
        m, a = girdiler()
        a.update(mod="geri", kararlar=[sayi(yol="/turler/0/gelis/deger")])
        def satir(n, r, pm):
            kat = pm["ufuk"] / m["ufuk"]
            gelis = pm["turler"][0]["gelis"]["deger"] / kat
            return [0, int(gelis not in (8.1, 8.3))]
        for yon, no, soz in (("en_kucuk", 2, "en küçük değer"), ("en_buyuk", 4, "en büyük değer")):
            with self.subTest(yon=yon):
                a["yon"] = yon
                arama.denetle(m, a)
                s, n = self.coz(m, a, satir)
                self.assertEqual(n, 4)
                self.assertEqual(s["sonuc"], dict(durum="kanitli", plan=no, acik=0, es=[]))
                self.assertEqual([p["maliyet"] for p in s["planlar"]], [None] * 4)
                cumle = eniyi_sayfa.cumleler(s, m, a)[0]
                self.assertIn(soz, cumle)
                self.assertNotIn("Maliyeti", cumle)

    def test_es_maliyet_ve_pareto(self):
        m, a = girdiler()
        a["kararlar"][0].update(ust=5, maliyet=0)
        a["pareto"] = dict(yon="kucult", olcu=O("sistem_ort"))
        olcu = [4, 4, 4.0000000004, 5, None]
        hedef = [0, 1, None, 0, 0]
        s, n = self.coz(m, a, lambda i, r, pm: [7, olcu[i - 1], hedef[i - 1]])
        self.assertEqual(n, 5)
        self.assertEqual(s["sonuc"], dict(durum="kanitli", plan=1, acik=0, es=[4, 5]))
        self.assertEqual(s["pareto"], [1, 2, 3])
        self.assertEqual([p["pareto_ort"] for p in s["planlar"]], olcu)
        self.assertEqual([p["olculer"] for p in s["planlar"]], [[7]] * 5)

    def test_sifir_yayilim_ve_none(self):
        q = (.025 / 6) ** (1 / 30)
        for ad in ("asan_pay", "red_pay", "terk_pay", "doluluk", "bekleme_ort"):
            with self.subTest(ad=ad):
                alt, ust = hesap.aralik_kur([.25] * 30, 6, ad)
                self.assertAlmostEqual(alt, .25 * q)
                if ad in ("asan_pay", "red_pay", "terk_pay"):
                    self.assertAlmostEqual(ust, .25 * q + 1 - q)
                else:
                    self.assertIsNone(ust)
        self.assertIsNone(hesap.aralik_kur([0] * 29 + [None], 6, "red_pay"))
        for yon, esik, karar in (("en_cok", 2, "belirsiz"), ("en_cok", .1, "saglamaz"),
                                 ("en_az", .1, "saglar")):
            h = kisit(O("doluluk"), yon, esik)
            self.assertEqual(hesap.hukum(h, [.25] * 30, False, 6), karar)
        h = kisit(O(), "en_cok", 10)
        self.assertEqual(hesap.hukum(h, [None], True, 6), "belirsiz")
        self.assertEqual(hesap.hukum(h, [10 + 5e-9], True, 6), "saglar")
        self.assertEqual(hesap.hukum(h, [10 + 2e-8], True, 6), "saglamaz")
        self.assertEqual(hesap.hukum(h, [10, 10 + 2e-15] * 15, False, 6), "saglar")
        h = kisit(O("kaynak_adedi", kaynak="Usta"), "en_cok", 2)
        self.assertEqual(hesap.hukum(h, [2] * 30, False, 6), "saglar")

    def test_kademe_ve_yeni_en_ucuz(self):
        for esik, tekrar in ((.10, [60, 30]), (.05, [120, 60])):
            with self.subTest(esik=esik):
                m, a = girdiler(True)
                a["hedefler"][0]["deger"] = esik
                s, n = self.coz(m, a, sabit(0, 0))
                self.assertEqual([p["tekrar"] for p in s["planlar"]], tekrar)
                self.assertEqual(n, sum(tekrar))
                self.assertEqual(s["sonuc"], dict(durum="denemeyle", plan=1, acik=0, es=[]))

    def test_ek_hizmet_butcesi(self):
        m, a = girdiler(True)
        m["ufuk"] = 500000
        # Plan başına 50.000 hizmet. İlk ek kademe 3 milyon,
        # ilk planın ikinci ek kademesi 3 milyon daha tüketir.
        self.assertEqual(hesap.yuk(m, a), 3_000_000)
        s, n = self.coz(m, a, sabit(None, None))
        self.assertEqual([p["tekrar"] for p in s["planlar"]], [120, 60])
        self.assertEqual(n, 180)
        self.assertEqual(s["sonuc"], dict(durum="belirsiz", plan=None, acik=2, es=[]))

    def test_duyarlilik_onbellekle_ve_bastan(self):
        m, a = girdiler(True)
        a["kararlar"].append(dict(tur="kural", maliyet=dict(sira=0, kisa=10)))
        maliyet, hedef = K + "/maliyet", H + "/deger"
        a["duyarlilik"] = [dict(yol=y, yuzde=20) for y in (maliyet, hedef)]
        def satir(n, r, pm):
            return [0, 0 if n == 2 else (.45 if pm["kural"] == "kisa" else .55)]
        once = deepcopy((m, a))
        s, _ = self.coz(m, a, satir)
        self.assertEqual((m, a), once)
        self.assertEqual(s["sonuc"]["plan"], 3)
        beklenen = [(maliyet, "azalt", 8, 3), (maliyet, "artir", 12, 2),
                    (hedef, "azalt", .4, 3), (hedef, "artir", .6, 1)]
        self.assertEqual(len(s["duyarlilik"]), 4)
        for d, (yol, yon, x, no) in zip(s["duyarlilik"], beklenen):
            with self.subTest(yol=yol, yon=yon):
                b = deepcopy(a)
                b["duyarlilik"] = []
                if yol == maliyet:
                    b["kararlar"][0]["maliyet"] = x
                else:
                    b["hedefler"][0]["deger"] = x
                yeni = self.coz(m, b, satir)[0]["sonuc"]
                self.assertEqual((yeni["durum"], yeni["plan"]), ("denemeyle", no))
                self.assertEqual(d, dict(yol=yol, yuzde=20, yon=yon, deger=x,
                                         durum=yeni["durum"], plan=no, ayni=no == 3))

    def test_bilginin_degeri(self):
        m, a = girdiler()
        a["bilgi"] = bilgi(yol="/turler/0/gelis/deger", olasilik=[.25, .75])
        def satir(n, r, pm):
            gelis = pm["turler"][0]["gelis"]["deger"]
            return [0, 6 if gelis == 8 and n == 1 else 0, 1]
        # Durum maliyetleri (40, 20) ve (10, 20).
        # Bilgisiz min(17,5, 20), tam bilgiyle 12,5.
        s, _ = self.coz(m, a, satir)
        self.assertEqual(s["sonuc"]["durum"], "yok_kanitli")
        self.assertEqual(s["bilgi"], dict(deger=5.0, bilgisiz=1, durumlar=[2, 1], aralik=None))
        s, _ = self.coz(m, a, lambda n, r, pm: [0, None if n == 1 else 0, 1])
        self.assertEqual(s["bilgi"], dict(deger=None, bilgisiz=None, durumlar=None, aralik=None))


class Komut(Ortak):
    def test_yuk_ve_hazir_olmayan(self):
        t = ornek()
        t["model"]["ufuk"] = 500010
        t["soru"] = t["soru"].replace("8 saat", "500010 dakika")
        t["dayanak"][4].update(soz="500010 dakika", hesap="500010")
        self.assertEqual(arama.taslak_denetle(t)["durum"], "hazir")
        self.assertEqual(hesap.yuk(t["model"], t["arama"]), 3_000_060)
        eksik = dict(eksik_taslak("amac"), sema="arama-1", arama=None)
        bozuk = ornek()
        bozuk["arama"]["para"] = "GBP"
        for x, ileti in ((t, BUYUK), (eksik, HAZIR), (bozuk, HAZIR)):
            with self.subTest(ileti=ileti), self.motor_calismaz():
                s = self.kos(x, "--cikti", "sonuclar", komut="eniyi")
                self.durdu(s, ileti=ileti)
                self.assertEqual(s.onay_ekrani, 0)
                self.assertFalse((self.k / "sonuclar").exists())
        with self.motor_calismaz():
            s = self.kos(t, komut="eniyi-denetle")
            self.assertEqual((s.kod, s.yapi["durum"]), (0, "hazir"))

    def test_onaysiz(self):
        with self.motor_calismaz():
            s = self.kos(ornek(), "--cikti", "sonuclar", komut="eniyi", sor=lambda t: None)
            self.durdu(s, "SSP-ONAY-RET")
            self.assertEqual(s.onay_ekrani, 1)
        self.assertEqual([p.name for p in self.k.iterdir()], ["taslak.json"])

    def test_paylas_ve_yalniz_yerel(self):
        for yerel in (False, True):
            with self.subTest(yerel=yerel):
                hedef = self.k / ("yerelsonuc" if yerel else "paylasimsonuc")
                ek = ["--yalniz-yerel"] if yerel else []
                s = self.kos(ornek(), *ek, "--cikti", str(hedef), komut="eniyi", sor=onay.ilk_durum)
                self.assertEqual((s.kod, s.hata, s.onay_ekrani), (0, "", 1))
                adlar = ({"eniyi.yerel.html", "rapor.yerel.html", "sonuc.yerel.json"}
                         if yerel else {"eniyi.html", "eniyi.json"})
                self.assertEqual({p.name for p in hedef.iterdir()}, adlar)
                self.assertCountEqual([Path(p).name for p in s.dosyalar], adlar)
                html = (hedef / ("eniyi.yerel.html" if yerel else "eniyi.html")).read_text(encoding="utf-8")
                self.assertNotRegex(html, r"(?i)<\s*script\b|javascript:|\son\w+\s*=")
                self.assertIn("default-src 'none'; style-src 'unsafe-inline'", html)
                self.assertIn('id="planlar"', html)
                if yerel:
                    self.assertEqual((s.ekran, s.yapi), ("bitti\n", None))
                    self.assertIn(KISILER[0]["usta"], html)
                else:
                    self.assertEqual(s.yapi["sema"], "eniyi-sonuc-1")
                    self.assertEqual(json.loads((hedef / "eniyi.json").read_bytes()), s.yapi)
                    self.assertIn("Kaynak 01", html)
                    self.assertNotIn("tohum", html.casefold())
                    self.temiz(html + s.ekran, KISILER[0])

    def test_denetle_rakamli_anahtarlar(self):
        vakalar = (
            ("arama", "0532", {"123": {"45": {"67": 1}}}, "/arama", "0532"),
            ("karar", "532123", {"4567": 1}, K, "532123"),
            ("arama", "para", {"0": 1}, "/arama/para", "/arama/para/0"),
            ("arama", "para", [[[1]]], "/arama/para/0/0", "/arama/para/0/0/0"),
        )
        for konum, ad, deger, yol, gizli in vakalar:
            with self.subTest(yol=yol), self.motor_calismaz():
                t = ornek()
                a = t["arama"]
                nesne = a if konum == "arama" else a["kararlar"][0]
                nesne[ad] = deger
                s = self.kos(t, komut="eniyi-denetle")
                self.assertEqual((s.kod, s.yapi["durum"]), (0, "duzelt"))
                self.assertIn(dict(kod="DAYANAK-YOK", alan=yol), s.yapi["hatalar"])
                self.assertNotIn(gizli, s.ekran + s.hata + json.dumps(s.yapi))

    def test_alan_liste_siniri_ve_kok(self):
        import eniyi
        t = {"arama": {"kararlar": [{"alt": 1}]}, "model": {"kaynaklar": [{"adet": 1}]}}
        for yol, beklenen in (
            ("/arama/kararlar/1/alt", "/arama/kararlar"),
            ("/arama/kararlar/999999/alt", "/arama/kararlar"),
            (K + "/alt", K + "/alt"),
            (K + "/ust", K + "/ust"),
            (K + "/0", K),
            ("/kaynaklar/0/adet", "/kaynaklar/0/adet"),
            ("/kaynaklar/1/adet", "/kaynaklar"),
            ("/arama/bilgi/ceza/0", "/arama/bilgi/ceza"),
        ):
            with self.subTest(yol=yol):
                self.assertEqual(eniyi._alan(t, yol), beklenen)
        for yol in ("/sema", "/soru", "/model"):
            self.assertEqual(eniyi._alan({"model": None, "soru": None}, yol, "SEMA"), yol)
        self.assertEqual(eniyi._alan({"arama": {"para": [0] * 1001}}, "/arama/para/1000"), "/arama/para")
        for bozuk in (None, [], {"model": None}, {"model": 1}):
            self.assertEqual(eniyi._alan(bozuk, "/"), "/")

    def test_denetle_bilinen_hata_yolu(self):
        t = ornek()
        t["arama"]["kararlar"][0]["alt"] = None
        with self.motor_calismaz():
            s = self.kos(t, komut="eniyi-denetle")
        self.assertEqual(s.kod, 0)
        self.assertIn(dict(kod="MODEL", alan=K + "/alt"), s.yapi["hatalar"])

    def test_denetle_varsayimda_anahtari_yazmaz(self):
        t = ornek()
        a = t["arama"]
        yol = "/arama/0532/123/45/67"
        a["0532"] = {"123": {"45": {"67": 1}}}
        a["kararlar"][0].update(tur="sayi", yol=yol, alt=1)
        t["varsayim"].append(dict(alan=yol, neden="Deneme"))
        with self.motor_calismaz():
            s = self.kos(t, komut="eniyi-denetle")
        self.assertEqual((s.kod, s.yapi["durum"]), (0, "duzelt"))
        self.assertNotIn(yol, s.yapi["varsayim"])
        self.assertNotIn("0532", s.ekran + s.hata + json.dumps(s.yapi))

    def test_dokuz_yuz_kat_derinlik(self):
        t = ornek()
        x = 1
        for _ in range(900):
            x = [x]
        t["arama"]["para"] = x
        with self.motor_calismaz():
            s = self.kos(t, komut="eniyi-denetle")
            self.assertEqual((s.kod, s.yapi["durum"], s.dosyalar), (0, "duzelt", []))
            self.assertEqual(s.yapi["hatalar"], [dict(kod="SEMA", alan="/")])
            self.assertEqual(s.yapi["okuma"], [])
            s = self.kos(t, "--cikti", "sonuclar", komut="eniyi")
            self.durdu(s, ileti=HAZIR)
            self.assertEqual((s.kod, s.onay_ekrani, s.dosyalar), (2, 0, []))
        self.assertEqual([p.name for p in self.k.iterdir()], ["taslak.json"])

    def test_denetle_anahtari_yazmaz(self):
        anahtar = "KullaniciOzelAnahtari"
        for konum, yol in (("ust", "/"), ("karar", K), ("arama", "/arama")):
            with self.subTest(konum=konum), self.motor_calismaz():
                t = ornek()
                nesne = {"ust": t, "karar": t["arama"]["kararlar"][0], "arama": t["arama"]}[konum]
                nesne[anahtar] = 1
                s = self.kos(t, komut="eniyi-denetle")
                self.assertEqual((s.kod, s.onay_ekrani, s.dosyalar), (0, 0, []))
                self.assertEqual((s.yapi["sema"], s.yapi["durum"]), ("eniyi-denetim-1", "duzelt"))
                self.assertNotIn(anahtar, s.ekran + s.hata + json.dumps(s.yapi))
                self.assertIn(yol, [h.get("alan") for h in s.yapi["hatalar"]])


class Sayfa(unittest.TestCase):
    def _kur(self, rastgele=True, bilgi_sonuc=None, pareto_ayar=None,
             planlar=None, pareto=None, durum="denemeyle", secilen=1, hedefler=None):
        m, a = girdiler(rastgele)
        if hedefler is not None:
            a["hedefler"] = hedefler
        if bilgi_sonuc is not None:
            a["bilgi"] = bilgi(yol=GEL if rastgele else "/turler/0/gelis/deger")
        if pareto_ayar is not None:
            a["pareto"] = pareto_ayar
        r = m["tekrar"]
        if planlar is None:
            planlar = [
                dict(no=1, deger=[1], maliyet=10, hukum="saglar", tekrar=r,
                     hedefler=[dict(ort=0.2, aralik=None)] * len(a["hedefler"]),
                     pareto_ort=4.0 if pareto_ayar else None),
                dict(no=2, deger=[2], maliyet=20, hukum="saglar", tekrar=r,
                     hedefler=[dict(ort=0.1, aralik=None)] * len(a["hedefler"]),
                     pareto_ort=2.0 if pareto_ayar else None),
            ]
        ham = dict(belirli=not rastgele, sonuc=dict(durum=durum, plan=secilen, acik=0, es=[]),
                   planlar=planlar, pareto=pareto, duyarlilik=[], bilgi=bilgi_sonuc)
        v = eniyi_sayfa.veri(ham, m, a, [])
        return m, v, eniyi_sayfa.sayfa_kur(v)

    def test_bilgi_sozleri(self):
        ek = "Aralık hesabın belirsizliğini gösterir, ödenecek tutar değildir."
        vakalar = [
            (True, dict(deger=0, aralik=[0, 15]),
             "{} önceden bilinse beklenen toplam maliyette azalma görülmedi (yaklaşık 0 TL, aralık 0 ile 15). " + ek),
            (True, dict(deger=1e-7, aralik=[0, 0.5]),
             "{} önceden bilinse beklenen toplam maliyette azalma görülmedi (yaklaşık 0 TL, aralık 0 ile 0,5). " + ek),
            (True, dict(deger=12.5, aralik=[2, 25]),
             "{} önceden bilinse beklenen toplam maliyet yaklaşık 12,5 TL azalır (aralık 2 ile 25). " + ek),
            (False, dict(deger=5, aralik=None),
             "{} önceden bilinse beklenen toplam maliyet 5 TL azalır; bu bilgiye bundan çok ödemeyin."),
            (True, dict(deger=5, aralik=None),
             "{} önceden bilinse beklenen toplam maliyet yaklaşık 5 TL azalır, üst sınırı hesaplanamadı."),
        ]
        for rastgele, b, sablon in vakalar:
            with self.subTest(rastgele=rastgele, b=b):
                m, v, _ = self._kur(rastgele=rastgele, bilgi_sonuc=b)
                konu = f"{m['turler'][0]['ad']} geliş aralığı"
                self.assertEqual(v["bolumler"]["bilgi"][0], sablon.format(konu))

    def test_pareto_tekrar_notu(self):
        pr = dict(yon="kucult", olcu=O("sistem_ort"))
        m5 = ("Pareto ortalamaları her planın ilk 30 tekrarından hesaplanır. "
              "Üstteki tabloda daha çok tekrar denenen planların ortalaması bu yüzden farklı görünebilir.")
        planlar = [
            dict(no=1, deger=[1], maliyet=10, hukum="saglar", tekrar=30,
                 hedefler=[dict(ort=0.2, aralik=None)], pareto_ort=4.0),
            dict(no=2, deger=[2], maliyet=20, hukum="saglar", tekrar=60,
                 hedefler=[dict(ort=0.1, aralik=None)], pareto_ort=2.0),
        ]
        _, v, html = self._kur(pareto_ayar=pr, planlar=planlar, pareto=[1, 2], secilen=1)
        self.assertEqual(v["pareto"]["not"], f"Halkalı nokta önerilen plandır (No 1). {m5}")
        self.assertIn(f'<h2>Pareto sınırı (ortalamalara göre)</h2><p id="pareto-not">{v["pareto"]["not"]}</p>', html)

        planlar[1]["tekrar"] = 30
        planlar.append(dict(no=3, deger=[2], maliyet=25, hukum="belirsiz", tekrar=60,
                            hedefler=[dict(ort=0.3, aralik=None)], pareto_ort=None))
        _, v2, _ = self._kur(pareto_ayar=pr, planlar=planlar, pareto=[1, 2], secilen=1)
        self.assertEqual(v2["pareto"]["not"], "Halkalı nokta önerilen plandır (No 1).")

    def test_pareto_baslik_eksen_ve_secilen(self):
        hedefler = [kisit(O("bekleme_ort"), "en_cok", 8), kisit(O("biten"), "en_az", 20)]
        pr = dict(yon="kucult", olcu=O("bekleme_ort"))
        planlar = [
            dict(no=1, deger=[1], maliyet=10, hukum="saglamaz", tekrar=30,
                 hedefler=[dict(ort=9, aralik=None), dict(ort=18, aralik=None)], pareto_ort=4.0),
            dict(no=2, deger=[2], maliyet=20, hukum="saglar", tekrar=30,
                 hedefler=[dict(ort=6, aralik=None), dict(ort=22, aralik=None)], pareto_ort=2.0),
            dict(no=3, deger=[2], maliyet=25, hukum="saglar", tekrar=30,
                 hedefler=[dict(ort=5, aralik=None), dict(ort=25, aralik=None)], pareto_ort=5.0),
        ]
        _, v, html = self._kur(pareto_ayar=pr, planlar=planlar, pareto=[1, 2],
                               durum="denemeyle", secilen=3, hedefler=hedefler)
        self.assertEqual(v["sutun"][5], "1. hedef: ortalama bekleme (dakika), en çok 8 dakika, hedef için düşük olan iyi")
        self.assertEqual(v["sutun"][6], "2. hedef: biten iş sayısı (iş), en az 20 iş, hedef için yüksek olan iyi")
        self.assertEqual(v["pareto"]["sutun"][2],
                         "ortalama bekleme (dakika), hedef en çok 8 dakika, Pareto kıyasında düşük olan iyi")
        self.assertEqual(v["pareto"]["eksen"], ["Maliyet (TL) · 10 – 25", "ortalama bekleme (dakika) · 2 – 5"])
        self.assertEqual(v["pareto"]["not"], "Halkalı nokta önerilen plandır (No 3).")
        self.assertEqual(v["pareto"]["secilen"], 3)
        p3 = v["pareto"]["noktalar"][2]
        self.assertEqual((p3["sinir"], p3["secili"], p3["etiket"], p3["satir"][3]), (False, True, "3", "Hayır"))
        self.assertIn('<circle class="secili"', html)
        self.assertIn('r="10" fill="none" stroke="#b42318" stroke-width="3"/>', html)
        self.assertEqual(html.count('fill="#075b51"'), 2)
        self.assertIn('>3</text>', html)
        self.assertIn('<tr class="secilen"><td>3</td><td>25</td><td>5</td><td>Hayır</td></tr>', html)
        self.assertIn("white-space:normal", html)

        _, v_aday, html_aday = self._kur(pareto_ayar=dict(yon="buyult", olcu=O("doluluk", kaynak=KISILER[0]["usta"])),
                                         planlar=planlar[:2], pareto=[1, 2], durum="aday", secilen=2, hedefler=hedefler)
        self.assertEqual(v_aday["pareto"]["sutun"][2],
                         f"doluluk oranı, {KISILER[0]['usta']} (oran), Pareto kıyasında yüksek olan iyi")
        self.assertEqual(v_aday["pareto"]["eksen"][1], "doluluk oranı (oran) · 2 – 4")
        self.assertEqual(v_aday["pareto"]["not"], "Halkalı nokta aday plandır (No 2).")
        self.assertIn('<p id="pareto-not">Halkalı nokta aday plandır (No 2).</p>', html_aday)

        _, v_yok, html_yok = self._kur(pareto_ayar=pr, planlar=planlar[:2], pareto=[1, 2],
                                       durum="yok_denemeyle", secilen=None, hedefler=hedefler)
        self.assertIsNone(v_yok["pareto"]["secilen"])
        self.assertIsNone(v_yok["pareto"]["not"])
        self.assertNotIn('id="pareto-not"', html_yok)
        self.assertNotIn('class="secili"', html_yok)
        self.assertNotIn('class="secilen"', html_yok)


if __name__ == "__main__":
    unittest.main()

"""Erken uyarı motorunun elle çözülen, ham kesitten ayrı hesaplanan ve bilerek bozulan kontrolleri."""
import copy
from datetime import date, timedelta
import json
from math import exp, log
from pathlib import Path
import re
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import erken
import erken_ornek
import erken_vaka
from site_plan import digest
from test_rota import ayri_cizelge, ayri_model, ayri_sira, dk

ORNEK = json.loads((ROOT / "examples" / "erken-uyari.json").read_text(encoding="utf-8"))
SONUC = {}


def sonuc(tur="sinyalli"):
    """Üç tam örneğin sonucu, süreçte bir kez hesaplanır."""
    if tur not in SONUC:
        SONUC[tur] = erken.deney(ORNEK if tur == "sinyalli" else erken_ornek.uret(tur))
    return SONUC[tur]


def kucuk(**karar):
    v = json.loads(json.dumps(erken_ornek.uret(arac=6)))
    v["karar"].update(dict(asgari_olay_egitim=10, asgari_olay_dis=10, onyukleme=1000) | karar)
    return v


KUCUK = kucuk()


def degistir(f, veri=KUCUK, ozetle=True):
    """Kopyayı değiştir. ozetle=False iken kaynak özeti eski kalır."""
    v = copy.deepcopy(veri)
    f(v)
    if ozetle:
        v["kaynak"]["araclar_sha256"] = digest(v["araclar"])
    return v


# --- Ham kesitten ayrı hesap: motorun hiçbir işlevi çağrılmaz ---------------

G = date.fromisoformat


def ayri_isaret(a, sabah):
    """O sabahtan önceki günlerde kayda girmiş satırlardan işaretler, ISO tarihlerle."""
    tur = lambda ad, alan: sorted((e for e in a["olaylar"] if e["tur"] == ad and e[alan] and G(e[alan]) < sabah), key=lambda e: e["tarih"])
    ariza = tur("ariza", "teyit")
    if any(e["is_emri"]["kapanis"] is None or G(e["is_emri"]["kapanis"]) >= sabah for e in ariza):
        return "onarimda", None
    if (sabah - G(a["giris"])).days < 28:
        return "yeni", None
    okuma = [(G(g), s) for g, s in a["okumalar"] if G(g) < sabah]
    son_gun, son_sayac = okuma[-1]
    once = [x for x in okuma if (son_gun - x[0]).days >= 28]
    if (sabah - son_gun).days > 14 or not once:
        return "sayac", None
    gozlem = tur("gozlem", "kayit")
    if not gozlem or (sabah - G(gozlem[-1]["tarih"])).days > 42:
        return "gozlem", None
    bakim = tur("bakim", "kayit")
    son_bakim = bakim[-1]["sayac"] if bakim else a["okumalar"][0][1]
    return None, [sum((sabah - G(e["tarih"])).days <= 28 for e in tur("bildirim", "kayit")), sum((sabah - G(e["tarih"])).days <= 91 for e in ariza),
                  max(0, son_sayac - son_bakim), gozlem[-1]["deger"], round(7 * (son_sayac - once[-1][1]) / (son_gun - once[-1][0]).days, 1)]


def ayri_sonuc(a, sabah, gun, son):
    """Ufuk içindeki teyitli arızalar. Araç ufuk dolmadan ayrıldıysa ve arızası yoksa None."""
    bit = sabah + timedelta(days=gun)
    olay = [e["id"] for e in sorted(a["olaylar"], key=lambda e: e["tarih"]) if e["tur"] == "ariza" and e["teyit"] and sabah <= G(e["tarih"]) < bit]
    return olay if olay or (G(a["cikis"]) if a["cikis"] else son) >= bit else None


class ElleCozulen(unittest.TestCase):
    """Sayıları kâğıtta bulunan küçük örnekler."""

    def test_lojistik_kapali_cozum(self):
        # İşaret 0 iken 4 pencerenin 1'i, 1 iken 3'ü arızalı. Cezasız çözüm gözlenen oranın kendisidir.
        satir = [((x, 0, 5, 0, 0), int(i < n)) for x, n in ((0, 1), (1, 3)) for i in range(4)]
        m = erken.uydur(satir, 1e-9)
        self.assertAlmostEqual(erken.risk(m, (0, 0, 5, 0, 0)), .25, 6)
        self.assertAlmostEqual(erken.risk(m, (1, 0, 5, 0, 0)), .75, 6)
        self.assertAlmostEqual(2 * m["agirlik"][0], 2 * log(3), 6)  # Bir birim iki sapmadır.
        self.assertEqual([round(w, 9) for w in m["agirlik"][1:]], [0, 0, 0, 0])  # Değişmeyen işaret ağırlık almaz.

    def test_cezali_cozumun_egimi_sifir(self):
        # Eğim koşulu ayrı döngüyle: sabit terimde Σ(y−p)=0, ağırlıkta Σ(y−p)z = ceza·w.
        satir = [((i % 3, i % 2, 100 * (i % 7), 30 + i % 11, 60.0 + i % 5), int(i % 4 == 0 or i % 7 == 6)) for i in range(60)]
        for ceza in (1, 10, 100):
            m = erken.uydur(satir, ceza)
            fark, egim = 0.0, [0.0] * 5
            for x, y in satir:
                z = [(v - o) / s for v, o, s in zip(x, m["ort"], m["sapma"])]
                p = 1 / (1 + exp(-(m["sabit"] + sum(a * b for a, b in zip(m["agirlik"], z)))))
                fark += y - p
                egim = [e + (y - p) * zj for e, zj in zip(egim, z)]
            self.assertAlmostEqual(fark, 0, 7)
            for e, w in zip(egim, m["agirlik"]):
                self.assertAlmostEqual(e, ceza * w, 6)

    def arac(self, id, ariza=(), cikis=100):
        return dict(id=id, grup="g", giris=0, cikis=cikis, ayrildi=cikis < 100, ariza=[dict(id=f"F{id}{i}", gun=g, teyit=t, donus=g + 3) for i, (g, t) in enumerate(ariza)])

    def donem(self, araclar, H, haftalar, bilgi):
        tablo = {t: [(a, None, (0, 0, 0, 0, 0), {}) for a in araclar if t < a["cikis"]] for t in haftalar}
        return erken.Donem(dict(araclar=araclar), tablo, H, haftalar, bilgi), tablo

    def test_olay_ve_pencere_ayri_sayilir(self):
        # Ufuk 14 gün, karar 0, 7 ve 14. günlerde. A 8. gün, B 20. gün arızalanır. C 17. gün ayrılır. D'nin arızası 40. gün teyit edilir.
        A, B, C, D = self.arac("A", [(8, 9)]), self.arac("B", [(20, 21)]), self.arac("C", cikis=17), self.arac("D", [(10, 40)])
        d, _ = self.donem([A, B, C, D], 2, [0, 7, 14], 30)
        say = {k: None if v is None else len(v) for k, v in d.pencere.items()}
        self.assertEqual(say, {("A", 0): 1, ("A", 7): 1, ("A", 14): 0, ("B", 0): 0, ("B", 7): 1, ("B", 14): 1, ("C", 0): 0, ("C", 7): None, ("C", 14): None,
                               ("D", 0): 0, ("D", 7): 0, ("D", 14): 0})
        self.assertEqual([e["id"] for e in d.gorulebilir], ["FA0", "FB0"])  # Dört arızalı pencere, iki arıza.
        self.assertEqual(d.olc({0: {"A"}, 7: {"A"}, 14: {"C"}}), dict(inceleme=3, isabet=2, bos=0, bilinmeyen=1, yakalanan=1, kacan=1, farkli_arac=2))
        # Dört uygun araçtan biri seçilir, her arıza iki listede şans bulur: 1 − (3/4)².
        self.assertEqual({k: round(v, 12) for k, v in d.rastgele(1).items()}, dict(FA0=.4375, FB0=.4375))
        self.assertEqual(set(d.rastgele(4).values()), {1.0})

    def test_ufuk_siniri_ve_egitim_bilgisi(self):
        # Yedinci gün, 0 haftasının değil 7 haftasının arızasıdır. Teyidi donma gününe yetişmeyen arıza eğitimde görülmez.
        A, B = self.arac("A", [(7, 8), (14, 45)]), self.arac("B")
        d, tablo = self.donem([A, B], 1, [0, 7, 14, 21, 28], 40)
        self.assertEqual([len(d.pencere["A", t]) for t in (0, 7, 14, 21)], [0, 1, 0, 0])
        satir, olay = erken.ornekler(dict(araclar=[A, B], olgunluk=14), tablo, 1, 42)
        self.assertEqual((len(satir), sum(y for _, y in satir), olay), (8, 1, 1))  # 0, 7, 14 ve 21. 28 haftası olgunlaşmadı.
        satir, olay = erken.ornekler(dict(araclar=[A, B], olgunluk=14), tablo, 1, 49)
        self.assertEqual((len(satir), sum(y for _, y in satir), olay), (10, 2, 2))

    def test_onyukleme_bilinen_dagilim(self):
        k = dict(karar=dict(onyukleme=4000, tohum=7))
        ciftler = [(0, 1), (1, 1)]  # İki çekilişin oranı: %25 sıfır, %50 yarım, %25 bir.
        self.assertEqual(erken.onyukle(ciftler, 1, k, .1, "a"), [0, 1])
        self.assertEqual(erken.onyukle(ciftler, 1, k, .3, "a"), [.5, .5])
        self.assertEqual(erken.onyukle(ciftler, 2, k, .025, "a"), [.5, .5])  # İki haftalık blok her çekilişte iki haftayı da alır.
        self.assertEqual(erken.onyukle([(3, 2)] * 5, 1, k, .025, "a"), [1.5, 1.5])  # Değişkenlik yoksa aralık noktadır.
        self.assertIsNone(erken.onyukle([(0, 0), (1, 1)], 1, k, .025, "a"))  # Paydasız çekiliş aralık kurmaz.
        self.assertEqual(erken.onyukle(ciftler * 5, 4, k, .025, "x"), erken.onyukle(ciftler * 5, 4, k, .025, "x"))

    def test_siralama_esitligi_ve_tekillik(self):
        uygun = [(dict(id=i), x) for i, x in (("A2", (1, 0, 50, 40, 60)), ("A1", (1, 0, 50, 40, 60)), ("A3", (1, 0, 90, 10, 60)), ("A4", (0, 0, 99, 99, 60)))]
        self.assertEqual(erken.kural_sirasi("bildirim", uygun), ["A3", "A1", "A2", "A4"])
        self.assertEqual(erken.kural_sirasi("gozlem", uygun), ["A4", "A1", "A2", "A3"])
        self.assertEqual(erken.ilk({0: ["A1", "A2", "A1"]}, 3), {0: {"A1", "A2"}})


class HamKesitten(unittest.TestCase):
    """Teslim örneğinin kaydı, ham JSON'dan ayrı hesapla satır satır aynı."""

    @classmethod
    def setUpClass(cls):
        cls.r = sonuc()
        cls.arac = {a["id"]: a for a in ORNEK["araclar"]}
        cls.dis, cls.son = G(ORNEK["donem"]["dis"]), G(ORNEK["donem"]["son"])
        cls.olculen = [h for h in cls.r["haftalar"] if G(h["tarih"]) + timedelta(days=7 + ORNEK["olgunluk_gun"]) <= cls.son]

    def test_isaretler_ve_sonuclar(self):
        satir = 0
        for h in self.r["haftalar"]:
            t = G(h["tarih"])
            filo = {i for i, a in self.arac.items() if G(a["giris"]) <= t and (a["cikis"] is None or t < G(a["cikis"]))}
            self.assertEqual({a["id"] for a in h["arac"]}, filo)
            for a in h["arac"]:
                satir += 1
                self.assertEqual((a["neden"], a["x"]), ayri_isaret(self.arac[a["id"]], t), (h["tarih"], a["id"]))
                gercek = None if h["durum"] == "gelecek" else ayri_sonuc(self.arac[a["id"]], t, 7, self.son)
                self.assertEqual(None if a["sonuc"] is None else [e[0] for e in a["sonuc"]], gercek)
                for e in a["sonuc"] or []:  # Kimlik, olay günü, teyit günü ve iş emri ham kayıttaki gibi düz metindir.
                    ham = next(x for x in self.arac[a["id"]]["olaylar"] if x["id"] == e[0])
                    self.assertEqual(e, [ham["id"], ham["tarih"], ham["teyit"], ham["is_emri"]["no"]])
        self.assertGreater(satir, 2500)
        self.assertEqual([h["durum"] for h in self.r["haftalar"]], ["olculdu"] * 76 + ["olgunlasmadi"] * 2 + ["gelecek"])

    def test_kiyas_kayittaki_siradan_yeniden_sayilir(self):
        gorulebilir = {e[0] for h in self.olculen for a in h["arac"] if a["neden"] is None for e in a["sonuc"] or []}
        self.assertEqual(len(gorulebilir), self.r["dis"]["gorulebilir"])
        for s in self.r["kiyas"][:3]:
            for ad in ("model", "kural"):
                liste = [a for h in self.olculen for a in h["arac"] if a[ad] and a[ad] <= s["kapasite"]]
                yakalanan = {e[0] for a in liste for e in a["sonuc"] or []}
                self.assertEqual((s[ad]["inceleme"], s[ad]["yakalanan"], s[ad]["kacan"], s[ad]["bos"], s[ad]["bilinmeyen"]),
                                 (len(liste), len(yakalanan), len(gorulebilir - yakalanan), sum(a["sonuc"] == [] for a in liste), sum(a["sonuc"] is None for a in liste)))
                self.assertEqual(len(liste), 76 * s["kapasite"])  # İki yöntem de aynı kapasiteyi kullanır.
            self.assertAlmostEqual(s["fark_100"], 100 * (s["model"]["yakalanan"] - s["kural"]["yakalanan"]) / s["model"]["inceleme"], 5)
            self.assertEqual(s["ortak"] + s["yalniz_model"], s["model"]["yakalanan"])
            self.assertEqual(s["ortak"] + s["yalniz_model"] + s["yalniz_kural"] + s["hicbiri"], len(gorulebilir))
        k = self.r["kalibrasyon"]
        bilinen = [a for h in self.olculen for a in h["arac"] if a["neden"] is None and a["sonuc"] is not None]
        self.assertEqual((k["pencere"], k["arizali"]), (len(bilinen), sum(bool(a["sonuc"]) for a in bilinen)))
        self.assertAlmostEqual(k["beklenen"], sum(a["risk"] for a in bilinen), 4)
        poz, neg = ([a["risk"] for a in bilinen if bool(a["sonuc"]) == v] for v in (True, False))
        self.assertAlmostEqual(k["ayrim"], sum((p > n) + .5 * (p == n) for p in poz for n in neg) / (len(poz) * len(neg)), 5)

    def test_risk_ve_sira_kayittaki_modelden(self):
        m = self.r["model"]
        for h in self.r["haftalar"][::7]:
            uygun = [a for a in h["arac"] if a["neden"] is None]
            for a in uygun:
                s = m["sabit"] + sum(i["agirlik"] * (v - i["ort"]) / i["sapma"] for i, v in zip(m["isaretler"], a["x"]))
                self.assertAlmostEqual(a["risk"], 1 / (1 + exp(-s)), 4)
            self.assertEqual([a["id"] for a in sorted(uygun, key=lambda a: a["model"])], [a["id"] for a in sorted(uygun, key=lambda a: (-a["risk"], a["id"]))])
            self.assertEqual(sorted(a["model"] for a in uygun), list(range(1, len(uygun) + 1)))  # Bir araç bir haftada tek sıradadır.
            self.assertEqual(sorted(a["kural"] for a in uygun), list(range(1, len(uygun) + 1)))

    def test_arsiv_sayilari(self):
        olay = [e for a in ORNEK["araclar"] for e in a["olaylar"]]
        say = lambda tur: sum(e["tur"] == tur for e in olay)
        A = self.r["arsiv"]
        self.assertEqual((A["teyitli"], A["teyitsiz"]), (sum(e["tur"] == "ariza" and e["teyit"] is not None for e in olay), sum(e["tur"] == "ariza" and e["teyit"] is None for e in olay)))
        self.assertEqual((A["bildirim"], A["gozlem"], A["bakim"]), (say("bildirim"), say("gozlem"), say("bakim")))
        self.assertEqual(A["egitim"]["elektrik"]["ariza"] + A["egitim"]["dizel"]["ariza"] + A["egitim"]["cift"]["ariza"],
                         sum(e["tur"] == "ariza" and e["teyit"] is not None and G(e["teyit"]) < self.dis for e in olay))
        kapsam = sum(self.r["dis"]["kapsam_disi"].values())
        self.assertEqual(self.r["dis"]["olay"], self.r["dis"]["gorulebilir"] + kapsam)


class GelecekSizmaz(unittest.TestCase):
    @staticmethod
    def kes(v, gun):
        """gun ve sonrasında öğrenilen her şeyi boz: arızaları ve bildirimleri sil, puanları sıfırla, iş saatini ve sayaç dizisini değiştir."""
        sonra = lambda g: g is not None and g >= gun
        for a in v["araclar"]:
            a["olaylar"] = [e for e in a["olaylar"] if not (e["tur"] == "ariza" and sonra(e["teyit"]) or e["tur"] == "bildirim" and sonra(e["kayit"]))]
            for e in a["olaylar"]:
                if e["tur"] == "gozlem" and sonra(e["kayit"]):
                    e["deger"] = 0
                if e["tur"] == "ariza" and e["is_emri"] and sonra(e["is_emri"]["kapanis"]):
                    e["is_emri"]["is_saati"] = 1
            a["okumalar"] = [o for i, o in enumerate(a["okumalar"]) if not sonra(o[0]) or i == len(a["okumalar"]) - 1]

    def test_gelecek_kayitlar_degisince_eski_listeler_ayni(self):
        once, haftalar = sonuc(), sonuc()["haftalar"]
        karar_ani = lambda h: [{k: a[k] for k in ("id", "neden", "x", "risk", "katki", "model", "kural", "iz")} for a in h["arac"]]
        for n in (0, 20, 50):
            gun = haftalar[n]["tarih"]
            r = erken.deney(degistir(lambda v: self.kes(v, gun), ORNEK))
            with self.subTest(gun=gun):
                self.assertEqual([karar_ani(h) for h in r["haftalar"][:n + 1]], [karar_ani(h) for h in haftalar[:n + 1]])
                self.assertEqual((r["model"]["kimlik"], r["protokol"]["secilen_kural"]), (once["model"]["kimlik"], once["protokol"]["secilen_kural"]))
                self.assertNotEqual(karar_ani(r["haftalar"][n + 8]), karar_ani(haftalar[n + 8]))  # Değişiklik gerçekten yapıldı.
                self.assertLess(r["dis"]["gorulebilir"], once["dis"]["gorulebilir"])

    def test_sizdiran_isaret_yakalanir(self):
        asil = erken.isaret

        def bildirim_gunu(a, t):  # Kayıt günü yerine olay gününe bakan hatalı kural.
            return asil(dict(a, bildirim=[dict(e, kayit=e["gun"]) for e in a["bildirim"]]), t)

        def ariza_gunu(a, t):
            return asil(dict(a, ariza=[dict(e, teyit=e["gun"]) for e in a["ariza"]]), t)

        for hatali in (bildirim_gunu, ariza_gunu):
            with self.subTest(hatali=hatali.__name__), mock.patch.object(erken, "isaret", hatali), self.assertRaisesRegex(ValueError, "gelecek bilgisi"):
                erken.deney(KUCUK)

    def test_girdi_degismez_ve_tekrar_ayni(self):
        v = copy.deepcopy(KUCUK)
        a, b = erken.deney(v), erken.deney(v)
        self.assertEqual(v, KUCUK)
        self.assertEqual(json.dumps(a), json.dumps(b))
        ters = degistir(lambda x: x["araclar"].reverse())  # Dosyadaki araç sırası sonucu değiştirmez.
        c = erken.deney(ters)
        self.assertEqual((c["kiyas"], c["gelecek"]), (a["kiyas"], a["gelecek"]))


class Kararlar(unittest.TestCase):
    def test_uc_dunya(self):
        r = sonuc()
        s = next(x for x in r["kiyas"] if x["kapasite"] == 5)
        self.assertEqual((r["karar"]["durum"], r["karar"]["yontem"], r["karar"]["saha_karari"]), ("model", "model", None))
        self.assertTrue(s["aralik"][0] > 1 and s["sansa_gore"]["model"]["aralik"][0] > 0)
        # Kıyas beş aracı sıralar, öneri yalnız eşiği geçen tek araca tek saat yazar.
        self.assertEqual((r["karar"]["kume"], r["karar"]["bos_yer"], r["karar"]["atama"]), (["A06"], 4, [dict(arac="A06", **r["gelecek"]["yerler"][0])]))
        self.assertEqual((len(r["gelecek"]["kiyas_sirasi"]["model"]), r["gelecek"]["kiyas_sirasi"]["oneri"]), (5, False))
        r = sonuc("sinyalsiz")
        self.cekimser(r, "sinyalsiz", "sira")
        self.assertTrue(r["karar"]["hafta"].startswith("Bu hafta hiçbir araca yer yazılmadı"))
        r = sonuc("seyrek")
        self.cekimser(r, "yetersiz", "veri")
        self.assertEqual((r["model"], r["kiyas"], r["gelecek"]["kiyas_sirasi"]["model"]), (None, [], []))
        self.assertLess(r["protokol"]["egitim_olay"], 30)

    def cekimser(self, r, durum, neden):
        """Öneri yoksa araç adı, saat, yöntem yönlendirmesi ve yer ataması da yok."""
        q = r["karar"]
        self.assertEqual((q["durum"], q["kume_neden"], q["kume"], q["atama"]), (durum, neden, [], []))
        self.assertTrue(q["baslik"].startswith("Öneri yok: "), q["baslik"])
        self.assertIsNone(re.search(r"\bA\d\d\b|basit kuralla kalın|kuralına dönün|bunlardan başlayın", " ".join((q["baslik"], q["hafta"], q["alternatif"]))))
        self.assertIn("No vehicle is suggested", r["ozet_en"])

    def durum(self, esik, takas=False):
        """Teslim örneğinde yalnız önceden konan eşik değişir, iki liste istenirse yer değiştirir."""
        k = erken.oku(ORNEK)
        k["karar"]["asgari_fark_100"] = esik
        tablo = erken.tablo_kur(k)
        _, D, m, b, _ = erken.ufuk_sinamasi(k, tablo, 1, 3, 0)
        m, b = ({t: s[t] for t in D.haftalar} for s in ((b, m) if takas else (m, b)))
        return erken.kiyasla(k, D, m, b, 5, 3)["durum"]

    def test_esik_sonucu_belirler(self):
        alt, ust = next(x for x in sonuc()["kiyas"] if x["kapasite"] == 5)["aralik"]
        self.assertEqual([self.durum(e) for e in (0, int(alt), int(alt) + 1, int(ust) + 1)], ["model", "model", "belirsiz", "esit"])
        self.assertEqual([self.durum(e, True) for e in (0, int(alt) + 1)], ["kural", "belirsiz"])

    def test_yalniz_bildirimden_ariza_cikmaz(self):
        def sil(v):
            for a in v["araclar"]:
                for e in a["olaylar"]:
                    if e["tur"] == "ariza":
                        e.update(teyit=None, is_emri=None)
        r = erken.deney(degistir(sil, ORNEK))
        self.assertEqual((r["karar"]["durum"], r["protokol"]["egitim_olay"], r["dis"]["olay"], r["arsiv"]["teyitli"]), ("yetersiz", 0, 0, 0))
        self.assertGreater(r["arsiv"]["bildirim"], 1000)

    def test_kapasite_ustune_tahsis_yok(self):
        r = sonuc()
        self.assertEqual((r["denetim"]["kapasite_asimi"], r["denetim"]["cift_arac"], r["denetim"]["sizinti"], r["denetim"]["sigan_yer"]), (0, 0, 0, 9))
        self.assertEqual([(x["kapasite"], x["durum"] is None) for x in r["kiyas"]], [(3, False), (5, False), (8, False), (12, True)])
        self.cekimser(erken.deney(degistir(lambda v: v["kapasite"].update(ana=12))), "sigmaz", "yer")
        r = erken.deney(degistir(lambda v: v["kapasite"].update(ana=9, secenekler=list(range(1, 13)))))  # On iki seçenek ve tam sınır.
        self.assertEqual([x["durum"] is None for x in r["kiyas"]], [False] * 9 + [True] * 3)
        self.assertEqual((r["protokol"]["birlikte"], r["denetim"]["atama_hatasi"]), (9, 0))

    def test_dolu_beyan_onay_vermez(self):
        r = erken.deney(degistir(lambda v: v["beyan"].update(dict.fromkeys(v["beyan"], "Yazılı belge var"))))
        self.assertEqual({x["durum"] for x in r["on_kosul"]["yetki"]}, {"beyan"})
        self.assertTrue(all("doğrulanmadı" in x["bilgi"] for x in r["on_kosul"]["yetki"]))
        self.assertEqual((r["on_kosul"]["durum"], r["on_kosul"]["gercek_onay"], r["emniyet"], r["karar"]["saha_karari"]), ("acik", False, "bekliyor", None))
        self.assertEqual({x["bilgi"] for x in sonuc()["on_kosul"]["yetki"]}, {"Bekliyor"})

    def sec(self, durum="model", destek=(True, True), yeterli=(True, True), kalibre="tutarli", K=3, yer=9, risk=(.4, .125, .02), sira=("A1", "A2", "A3")):
        """Öneri basamakları elle kurulmuş bir kıyasla. Döner: yöntem, küme, neden, dolu yer sayısı."""
        s = dict(durum=durum, destek=dict(zip(("model", "kural"), destek)), karsilik={ad: dict(yeterli=v) for ad, v in zip(("model", "kural"), yeterli)})
        q = erken.sec(None, dict(model={}), s, K, dict(model=list(sira), kural=list(sira)[::-1]), dict(zip(sira, risk)), kalibre, .125, [dict(gun="Salı", bas=str(i)) for i in range(yer)])
        self.assertEqual([x["arac"] for x in q["atama"]], q["kume"])
        self.assertEqual(bool(q["kume"]), q["kume_neden"] is None)
        return q["yontem"], q["kume"], q["kume_neden"]

    def test_oneri_basamaklari(self):
        self.assertEqual(self.sec(), ("model", ["A1", "A2"], None))  # Riski tam eşikte olan araç girer, altındaki girmez.
        self.assertEqual(self.sec(K=1), ("model", ["A1"], None))
        self.assertEqual(self.sec(yer=3), ("model", ["A1", "A2"], None))
        self.assertEqual(self.sec(yer=2), (None, [], "yer"))
        self.assertEqual(self.sec(risk=(.12, .1, .02)), ("model", [], "esik"))
        self.assertEqual(self.sec(sira=()), ("model", [], "arac"))
        for kalibre in ("sapma", "belirsiz"):
            self.assertEqual(self.sec(kalibre=kalibre), ("model", [], "yuzde"))
        self.assertEqual(self.sec(yeterli=(False, True)), ("model", [], "puan"))  # Kuralın karşılığı modelin eksiğini kapatmaz.
        self.assertEqual(self.sec("kural"), ("kural", ["A3", "A2", "A1"], None))
        self.assertEqual(self.sec("kural", kalibre="sapma")[1], ["A3", "A2", "A1"])  # Kural yüzdeye dayanmaz.
        self.assertEqual(self.sec("kural", yeterli=(True, False)), ("kural", [], "puan"))
        self.assertEqual(self.sec("esit"), ("kural", ["A3", "A2", "A1"], None))
        self.assertEqual(self.sec("esit", destek=(True, False)), (None, [], "sira"))  # Fark yok demek kuralın işe yaradığı anlamına gelmez.
        for durum in ("belirsiz", "sinyalsiz", "yetersiz"):
            self.assertEqual(self.sec(durum), (None, [], "sira"))

    def test_hafta_cumlesi_karara_uyar(self):
        risk, yer = dict(A1=.4, A2=.05, A3=.02), [dict(gun="Salı", bas="14:00"), dict(gun="Salı", bas="16:30")]
        s = dict(karsilik=dict(model=dict(yakalama_100=10.0, aralik=[4, 16], gereken_100=12.5), kural=dict(yakalama_100=20.0, aralik=[15, 25], gereken_100=12.5)))

        def metin(yontem, kume, neden=None, K=3, aday=("A1", "A2", "A3"), kal="tutarli"):
            q = dict(yontem=yontem, kume=kume, kume_neden=neden, atama=[dict(arac=a, **y) for a, y in zip(kume, yer)])
            return erken.hafta_metni(q, s, K, 9, list(aday), risk, .125, dict(beklenen=50.0, arizali=20, durum=kal))
        self.assertEqual(metin("model", ["A1"]), "Yer ayırmayı deneyin: A1 (Salı 14:00, risk %40,0). Kapasitedeki diğer 2 yeri boş bırakın: sıradaki araçların riski %12,5 eşiğinin altında, en yükseği %5,0.")
        self.assertIn("A2 (Salı 14:00) ve A3 (Salı 16:30). Kapasitedeki 2 yerin hepsi dolu. Kural araç başına risk vermez.", metin("kural", ["A2", "A3"], K=2))
        for neden, beklenen in (("sira", "haftadaki 9 inceleme yeri boş."), ("yuzde", "50,0 arızalı araç-hafta bekleniyordu, 20 gerçekleşti. Yüzde tutmadığı için"), ("puan", "100 incelemede 10,0 arıza yakalandı (aralık 4,0 ile 16,0). Varsayılan puan en az 12,5 istiyor."),
                                ("esik", "En yüksek risk %40,0, eşik %12,5."), ("arac", "filodan ayrılmış veya kaydı eksik.")):
            m = metin("model", [], neden, kal="sapma")
            self.assertTrue(m.startswith("Bu hafta hiçbir araca yer yazılmadı") and beklenen in m, m)
            self.assertNotRegex(m, r"\bA\d")
        self.assertIn("gösterilemediği", metin("model", [], "yuzde", kal="belirsiz"))

    def test_onleme_iddiasi_yok(self):
        for tur in erken_ornek.TURLER:
            r = sonuc(tur)
            metin = json.dumps([r["karar"], r["kararlar"], r["ozet_en"]], ensure_ascii=False).lower()
            for yasak in ("önledi", "önler", "engeller", "nedeniyle arızalan", "prevents", "will fail"):
                self.assertNotIn(yasak, metin)
            self.assertIn("not a prevented failure", r["ozet_en"])

    def test_ufuk_kontrolu_ortusen_pencereleri_ayirir(self):
        u = sonuc()["ufuk_kontrol"]
        self.assertGreater(u["arizali_pencere"], 1.8 * u["olay"])
        self.assertEqual(u["kiyas"]["model"]["yakalanan"] + u["kiyas"]["model"]["kacan"], u["olay"])


class VardiyaYerleri(unittest.TestCase):
    """Yerler, rotanın ayrı dakika hesabına karşı. Bakım hattı tek olduğu için en çok yer dinamik programla bulunur."""

    def bos_dakika(self, plan, yok=(), kapali=()):
        ham = copy.deepcopy(plan)
        hat, ekip, _, one = ayri_model(ham, [dict(tur="kapat", hat=h, bas=a, son=b) for h, a, b in kapali])
        for e in yok:
            ekip[e][0] = set()
        kayit, _ = ayri_cizelge(ham, hat, ekip, ayri_sira(ham, one))
        dolu = lambda x: {t for a, b, h, e in kayit.values() if x in (h, e) for t in range(a, b)}
        return hat["H1"][1] - dolu("H1"), {e: v[1] - dolu(e) for e, v in ekip.items() if "bakim" in v[0]}

    def test_her_senaryo(self):
        k, plan = erken.oku(ORNEK), ORNEK["gunluk_plan"]
        sayilar = []
        for s, ham in zip(k["senaryolar"], ORNEK["senaryolar"]):
            hat, ekip = self.bos_dakika(plan, ham["ekip_yok"], ham["hat_kapali"])
            yer = erken.bos_yerler(s["m"], "bakim", 150)
            for a, b, h, e in yer:
                self.assertEqual((b - a, h), (150, "H1"))
                self.assertLessEqual(set(range(a, b)), hat & ekip[e])
            self.assertTrue(all(x[1] <= y[0] for x, y in zip(yer, yer[1:])))
            en_cok = [0] * (24 * 60 + 151)
            for t in range(24 * 60 - 1, -1, -1):
                d = set(range(t, t + 150))
                en_cok[t] = max(en_cok[t + 1], 1 + en_cok[t + 150] if d <= hat and any(d <= v for v in ekip.values()) else 0)
            self.assertEqual(len(yer), en_cok[0])
            sayilar.append(3 * len(yer))
        self.assertEqual(sayilar, [9, 0, 3, 3])
        self.assertEqual([x["haftalik_yer"] for x in sonuc()["is_yuku"]], sayilar)

    def test_liste_yerlere_sirayla(self):
        g = sonuc()["gelecek"]
        self.assertEqual([(y["gun"], y["bas"]) for y in g["yerler"][:4]], [("Salı", "14:00"), ("Salı", "16:30"), ("Salı", "19:00"), ("Çarşamba", "14:00")])
        self.assertTrue(all(dk(y["bit"]) - dk(y["bas"]) == 150 for y in g["yerler"]))
        for q in sonuc()["kararlar"]:  # Her kapasitede i. araç i. yerdedir, araç ve yer yinelenmez.
            self.assertEqual(q["atama"], [dict(arac=a, **y) for a, y in zip(q["kume"], g["yerler"])])
            self.assertEqual(len({(y["gun"], y["bas"]) for y in q["atama"]}), len(set(q["kume"])))


class KarsiOrnekler(unittest.TestCase):
    """Sözleşmeye uyan zor kesitler. İlk sürümde her biri ya kanıtsız öneri vermiş ya da hesabı durdurmuştu."""

    cekimser = Kararlar.cekimser

    def sonuc(self, ad):
        r = erken.deney(erken_vaka.kesit(ad))
        self.assertEqual((r["denetim"]["sizinti"], r["denetim"]["atama_hatasi"]), (0, 0))
        return r, next((x for x in r["kiyas"] if x["kapasite"] == r["karar"]["kapasite"]), None)

    def test_rastgeleyi_gecemeyen_kural_onerilmez(self):
        for ad, durum in (("kural_desteksiz_belirsiz", "belirsiz"), ("kural_desteksiz_esit", "esit")):
            with self.subTest(ad=ad):
                r, s = self.sonuc(ad)
                self.assertTrue(s["sansa_gore"]["model"]["aralik"][0] > 0 >= s["sansa_gore"]["kural"]["aralik"][0])
                self.assertEqual(s["destek"], dict(model=True, kural=False))
                self.cekimser(r, durum, "sira")

    def test_dis_donem_yetersizse_oneri_yok(self):
        r, s = self.sonuc("dis_yetersiz_gurultu")
        self.assertTrue(r["protokol"]["egitim_olay"] >= 30 and r["dis"]["gorulebilir"] < 20)
        self.assertEqual(s["destek"], dict(model=False, kural=False))
        self.cekimser(r, "yetersiz", "sira")

    def test_esik_yuzde_ve_karsilik(self):
        r, s = self.sonuc("esik_ustu_yok")  # Model önde, yüzde tuttu, ama bu hafta eşiği geçen araç yok.
        self.cekimser(r, "model", "esik")
        self.assertEqual((r["karar"]["bos_yer"], r["kalibrasyon"]["durum"], s["karsilik"]["model"]["yeterli"]), (5, "tutarli", True))
        self.assertLess(max(a["risk"] for a in r["haftalar"][-1]["arac"] if a["risk"] is not None), .125)
        r, _ = self.sonuc("kalibrasyon_sapma")
        self.cekimser(r, "model", "yuzde")
        self.assertEqual(r["kalibrasyon"]["durum"], "sapma")
        self.assertGreater(max(a["risk"] for a in r["haftalar"][-1]["arac"] if a["risk"] is not None), .125)  # Yüzdeye güvenilseydi öneri çıkardı.
        r, s = self.sonuc("karsilik_kesin_degil")
        self.cekimser(r, "model", "puan")
        self.assertLessEqual(s["karsilik"]["model"]["aralik"][0], s["karsilik"]["model"]["gereken_100"])

    def test_destekli_kural_onerilir(self):
        r, s = self.sonuc("kural_destekli")  # Çekimserlik her zaman değil: dayanağı olan kural listesi çıkar.
        self.assertEqual((r["karar"]["durum"], r["karar"]["yontem"], r["karar"]["kume"]), ("esit", "kural", r["gelecek"]["kiyas_sirasi"]["kural"]))
        self.assertTrue(s["destek"]["kural"] and s["karsilik"]["kural"]["aralik"][0] > s["karsilik"]["kural"]["gereken_100"])
        self.assertEqual((len(r["karar"]["atama"]), r["karar"]["bos_yer"]), (5, 0))

    def test_arsiv_ozeti_eksigi_sakli_kalmaz(self):
        asil = [a["id"] for a in ORNEK["araclar"]]
        for ad, durum, disarida in (("sayac_cumartesi", "yok", [(a, "sinir") for a in asil]), ("uzun_kimlik", "tam", []), ("hizmetsiz_ariza", "kismi", [("A01", "hizmetsiz")])):
            with self.subTest(ad=ad):
                r, _ = self.sonuc(ad)
                o, maruziyet = r["arsiv"]["ozet"], next(x for x in r["on_kosul"]["veri"] if x["alan"] == "Çalışma maruziyeti")
                self.assertEqual((o["durum"], [(x["arac"], x["neden"]) for x in o["disarida"]], o["alinan"]), (durum, disarida, 40 - len(disarida)))
                self.assertEqual((maruziyet["durum"], r["arsiv"]["dis"] is None), ("sentetik" if durum == "tam" else "kismi", durum == "yok"))
                self.assertEqual(len(r["karar"]["kume"]), 1)  # Yardımcı özet öneriyi değiştirmez.

    def test_az_veya_bos_donem_hesabi_durdurmaz(self):
        r, _ = self.sonuc("dis_az_pencere")
        self.cekimser(r, "yetersiz", "sira")
        self.assertTrue(0 < r["kalibrasyon"]["pencere"] < 5 and len(r["kalibrasyon"]["gruplar"]) == r["kalibrasyon"]["pencere"])
        self.assertEqual((r["kalibrasyon"]["durum"], r["kalibrasyon"]["oran_aralik"], r["kalibrasyon"]["ayrim"]), ("belirsiz", None, None))
        for ad, baslik in (("dis_uygun_yok", "dış dönemde sınanabilen araç yok"), ("ayar_bos", "ayar döneminde sıralanabilen araç yok")):
            r, _ = self.sonuc(ad)
            self.cekimser(r, "yetersiz", "veri")
            self.assertEqual((r["karar"]["baslik"], r["model"], r["kalibrasyon"]), ("Öneri yok: " + baslik, None, None))
        r, _ = self.sonuc("filo_bitti")
        self.cekimser(r, "model", "arac")

    def test_kontrol_ufku_ana_sonucu_durdurmaz(self):
        r, _ = self.sonuc("kontrol_ufku_uzun")
        self.assertEqual((r["ufuk_kontrol"]["kiyas"], r["ufuk_kontrol"]["ufuk_gun"]), (None, 28))
        self.assertIn("yeterli olgun hafta kalmıyor", r["ufuk_kontrol"]["neden"])

    def test_karsilik_elle(self):
        # Üç hafta, iki araç. A her hafta listede ve bir kez arızalı: 3 incelemede 1 arıza, 8 puan değer, 3 puan yük.
        k = dict(karar=dict(yakalama_degeri=8, inceleme_yuku=1, onyukleme=1000, tohum=7), araclar=[
            dict(id=i, grup="g", giris=0, cikis=100, ayrildi=False, ariza=a) for i, a in (("A", [dict(id="F1", gun=8, teyit=8, donus=9)]), ("B", []))])
        D = erken.Donem(k, {t: [(a, None, (0,) * 5, {}) for a in k["araclar"]] for t in (0, 7, 14)}, 1, [0, 7, 14], 40)
        r = erken.karsilik(k, D, {t: {"A"} for t in (0, 7, 14)}, 1, "x", 1)
        self.assertEqual((r["inceleme"], r["yakalanan"], r["puan"], r["gereken_100"], round(r["yakalama_100"], 6), r["aralik"], r["yeterli"]), (3, 1, 5, 12.5, 33.333333, None, False))  # Tek araçtan aralık kurulmaz.
        r = erken.karsilik(k, D, {t: set() for t in (0, 7, 14)}, 1, "x", 1)
        self.assertEqual((r["inceleme"], r["yakalama_100"], r["yeterli"]), (0, None, False))


class Sozlesme(unittest.TestCase):
    """Yanıltıcı kayıt düzeltilmez, nedeni söylenerek reddedilir."""

    @staticmethod
    def bul(v, tur, sart=lambda e: True):
        return next((a, e) for a in v["araclar"] for e in a["olaylar"] if e["tur"] == tur and sart(e))

    def ret(self, ileti, f, **secenek):
        with self.subTest(ileti=ileti), self.assertRaisesRegex(ValueError, ileti):
            erken.oku(degistir(f, **secenek))

    def test_kaynak_izi(self):
        kapali = lambda e: e["is_emri"] and e["is_emri"]["kapanis"]
        self.assertEqual(len(erken.oku(KUCUK)["araclar"]), 6)
        self.ret("kaynak özetiyle eşleşmiyor", lambda v: self.bul(v, "gozlem")[1].update(deger=99), ozetle=False)
        self.ret("iş emri yok", lambda v: self.bul(v, "ariza", kapali)[1].update(is_emri=None))
        self.ret("Teyitsiz kayda iş emri", lambda v: self.bul(v, "ariza", kapali)[1].update(teyit=None))
        self.ret("Yalnız sentetik kesit", lambda v: v.update(veri="saha"))
        self.ret("salt okunur", lambda v: v["kaynak"].update(salt_okunur=False))
        self.ret("salt okunur", lambda v: v["kaynak"].update(amac="egitim"))
        self.ret("Kesit günü", lambda v: v["kaynak"].update(kesit="2026-12-21"))
        self.ret(".", lambda v: v["kaynak"].pop("surum"))
        self.ret(".", lambda v: v.update(onay=True))

    def test_tarih_birim_ve_mukerrer(self):
        kapali = lambda e: e["is_emri"] and e["is_emri"]["kapanis"]

        def ileri(v):
            a, e = self.bul(v, "ariza", kapali)
            e["teyit"] = (G(e["tarih"]) - timedelta(days=1)).isoformat()

        def ikiz(v, yeni_kimlik):
            a, e = self.bul(v, "bildirim")
            a["olaylar"].append(dict(e, id="S99-999" if yeni_kimlik else e["id"]))

        def sayac_geri(v):
            v["araclar"][0]["okumalar"][5][1] = 0

        def cakisan(v):
            a, e = self.bul(v, "ariza", kapali)
            a["olaylar"].append(dict(id="B99-999", tur="bakim", tarih=(G(e["tarih"]) + timedelta(days=1)).isoformat(), donus=e["is_emri"]["donus"], kayit=e["is_emri"]["donus"], sayac=e["sayac"]))

        def yari_acik(v):
            self.bul(v, "ariza", kapali)[1]["is_emri"]["donus"] = None

        self.ret("olaydan önce olamaz", ileri)
        self.ret("Mükerrer kayıt kimliği", lambda v: ikiz(v, False))
        self.ret("aynı türden mükerrer", lambda v: ikiz(v, True))
        self.ret("Sayaç geriye gidemez", sayac_geri)
        self.ret("duruşları çakışıyor", lambda v: cakisan(v) if (lambda a, e: G(e["is_emri"]["donus"]) - G(e["tarih"]))(*self.bul(v, "ariza", kapali)).days > 1 else self.fail("Örnek arıza bir günde kapanıyor."))
        self.ret("birlikte boş kalır", yari_acik)
        self.ret("Birimler", lambda v: v["birim"].update(calisma="dakika"))
        self.ret("YYYY-AA-GG", lambda v: self.bul(v, "gozlem")[1].update(tarih="01.02.2024"))
        self.ret("Takvimde olmayan", lambda v: self.bul(v, "gozlem")[1].update(tarih="2024-02-30"))
        self.ret("Kesit gününden sonraki", lambda v: self.bul(v, "gozlem")[1].update(kayit="2027-01-05"))
        self.ret("Gözlem puanı", lambda v: self.bul(v, "gozlem")[1].update(deger=40.5))
        self.ret("Gözlem puanı", lambda v: self.bul(v, "gozlem")[1].update(deger=True))
        self.ret("filoda olduğu dönemin dışında", lambda v: self.bul(v, "gozlem")[1].update(tarih="2027-01-01"))

    def test_deney_sinirlari(self):
        self.ret("pazartesiler", lambda v: v["donem"].update(dis="2025-07-01"))
        self.ret("pazartesiler", lambda v: v["donem"].update(dis=v["donem"]["ayar"]))
        self.ret("Ana kapasite", lambda v: v["kapasite"].update(ana=4))
        self.ret("Ana kapasite", lambda v: v["kapasite"].update(secenekler=[5, 3]))
        self.ret("Kapasite", lambda v: v["kapasite"].update(ana=0, secenekler=[0, 5]))
        self.ret("Yakalama değeri", lambda v: v["karar"].update(yakalama_degeri=1, inceleme_yuku=1))
        self.ret("Karar varsayımı", lambda v: v["karar"].update(asgari_olay_egitim=0))
        self.ret("Kontrol ufku", lambda v: v.update(ufuk_kontrol=1))
        self.ret("grubu tanımsız", lambda v: v["araclar"][0].update(grup="uzay"))
        self.ret("İnceleme işlemi", lambda v: v["inceleme"].update(islem="boya"))
        self.ret("İlk senaryo", lambda v: v["senaryolar"].reverse())
        self.ret("en az sekiz hafta", lambda v: v["donem"].update(dis="2026-11-02"))  # Hesap başlamadan, sözleşmede reddedilir.
        self.ret("en az dört hafta", lambda v: v["donem"].update(ayar="2025-06-09"))


class OrnekUretici(unittest.TestCase):
    def test_ornek_ureticiden_ve_uc_tur_gecerli(self):
        self.assertEqual(json.loads(json.dumps(erken_ornek.uret())), ORNEK)
        for tur in erken_ornek.TURLER:
            v = erken_ornek.uret(tur, 5, arac=6)
            self.assertEqual(len(erken.oku(v)["araclar"]), 6)
        self.assertNotEqual(erken_ornek.uret(tohum=5, arac=6)["araclar"], erken_ornek.uret(tohum=6, arac=6)["araclar"])


if __name__ == "__main__":
    unittest.main()

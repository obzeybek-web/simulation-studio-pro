"""Hesaptan önceki maske: hariç hücre, dosyada baştan boş hücreyle aynı sonucu verir.

Kıyas ürünün kendi maskesiyle değil, maskedeki hücreleri boş yazılmış ikinci bir dosyayla yapılır. Bütün numaralar üretilmiş deneme dizisidir.
"""
from datetime import timedelta
from pathlib import Path
import random
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import firsat_vaka as v
import gizlilik_vaka as g
import profil
import tablo

tr = lambda x, hane=2: f"{x:,.{hane}f}".translate(str.maketrans(",.", ".,"))
cep = lambda r: r.randrange(5_300_000_000, 5_599_999_999)
kaymis = lambda r: tr((g.denetimli(r.randrange(100_000_000, 999_999_999)) if r.random() < .5 else cep(r)) / 10 ** r.randint(2, 4), r.randint(1, 3))
tutar = lambda r: tr(r.uniform(50, 10 ** r.randint(3, 7)))
KOD = "ABCDEFGH"
OLAGAN = {
    "Tutar (TL)": tutar, "Tutar": tutar, "Yol (km)": lambda r: tr(r.uniform(1, 900_000), 1), "Süre (dk)": lambda r: str(r.randint(3, 400)), "İşlem süresi": lambda r: str(r.randint(3, 400)),
    "Stok (adet)": lambda r: str(r.randint(0, 5000)), "Miktar": lambda r: str(r.randint(1, 900)), "Parça kodu": lambda r: f"{r.choice(KOD)}-{r.randint(100, 999)}", "Sipariş no": lambda r: str(r.randrange(10 ** 9, 10 ** 10)),
    "Sayaç": lambda r: str(r.randrange(10 ** 8, 10 ** 11)), "Tarih": lambda r: f"{v.PZT + timedelta(days=r.randint(0, 200)):%d.%m.%Y}", "Ekip": lambda r: f"Ekip {r.randint(1, 5)}", "": lambda r: str(r.randint(1, 60)),
    "Fatura (TL)": lambda r: tr(r.uniform(1e8, 9.9e8)), "Oran": lambda r: f"{r.randint(1, 80)}.{r.randint(100, 999)}"}
AYKIRI = (kaymis, kaymis, lambda r: str(cep(r)), lambda r: str(g.denetimli(r.randrange(100_000_000, 999_999_999))), lambda r: str(r.randrange(10 ** 8, 10 ** 11)), lambda r: tr(r.uniform(1e8, 9.9e8)),
          lambda r: f"0{cep(r)}", lambda r: r.choice(KOD) + str(r.randint(10, 99)), lambda r: "yok", lambda r: tr(r.randrange(10 ** 8, 10 ** 9), 0))


def uret(r):
    """Karışık türde rastgele tablo: [başlık, satırlar]. Sütunların bir bölümüne numara, kaymış numara, kod ve boşluk serpilir."""
    n, adlar = r.choice((r.randint(3, 34), r.randint(20, 60))), r.sample(sorted(OLAGAN), r.randint(2, 5))
    sutunlar = []
    for ad in adlar:
        s, pay, kac = [OLAGAN[ad](r) for _ in range(n)], r.choice((0, 0, .04, .1, .25, .45, .7)), r.randint(1, 3)
        turler, bos = r.sample(AYKIRI, kac), r.choice((0, 0, .1, .4))
        sutunlar.append(["" if r.random() < bos else r.choice(turler)(r) if r.random() < pay else h for h in s])
    satirlar = [list(x) for x in zip(*sutunlar)]
    for _ in range(r.choice((0, 0, 1, 3))):  # Yinelenen satır
        satirlar.insert(r.randint(0, len(satirlar)), list(r.choice(satirlar)))
    if r.random() < .2:  # Boş satır da numaralanır.
        satirlar.insert(r.randint(0, len(satirlar)), [""] * len(adlar))
    return ([adlar] if r.random() < .93 else []) + satirlar, len(adlar)


def yaz(yol, satirlar):
    yol.write_text("\n".join(";".join(r) for r in satirlar), encoding="utf-8")
    return yol


def oku(yol):
    t, okunmayan = tablo.oku([yol])
    return t[0] if t else okunmayan[0]["neden"]


def yanit(t, istek="haric", kapat=()):
    """Pencerenin yanıtı: şüpheli sütuna istek, kabul edilmiyorsa haric."""
    k = {(t.ad, k.yer): istek if k.acilir else "haric" for k in profil.cikar(t, {}).kolonlar if k.bekleyen}
    return dict(karar=k | {(t.ad, y): "kullanma" for y in kapat})


def ikiz(satirlar, maske, bas):
    """maske hücreleri baştan boş yazılmış satırlar."""
    c = [list(r) for r in satirlar]
    for yer, nolar in maske.items():
        for no in nolar:
            c[no + bas - 1][int(yer.split(":")[1]) - 1] = ""
    return c


class Rastgele(unittest.TestCase):
    TABLO = 400

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.k = Path(d.name)

    def kiyas(self, tohum, istek="haric"):
        """Tek rastgele tablo. Döner: (maske, ilk profil) veya okunmayan tabloda None."""
        satirlar, _ = uret(random.Random(tohum))
        t = oku(yaz(self.k / "a.csv", satirlar))
        if isinstance(t, str):
            return None
        secim = yanit(t, istek)
        eski = profil.cikar(t, secim)
        t2, p, maske, ilk = profil.maskeli(t, secim)
        self.assertEqual(ilk, eski)
        kapali = {k.yer for k in ilk.kolonlar if k.kisisel}
        if not maske:
            self.assertIs(t2, t)
            self.assertIs(p, ilk)
            return maske, ilk
        b = oku(yaz(self.k / "b.csv", ikiz(satirlar, maske, t.bas)))
        if isinstance(b, str):
            self.assertEqual((t2, p), (b, None))
            return maske, ilk
        self.assertEqual((t2.basliklar, t2.yerler, t2.satirlar, t2.anahtar), (b.basliklar, b.yerler, b.satirlar, b.anahtar))
        self.assertEqual(p, profil.cikar(b, yanit(b, istek)))
        self.assertFalse([k.adres for k in p.kolonlar if k.gizli and not k.kisisel])
        for k in p.kolonlar:  # Kapalı sütun kapalı kalır, açık sütun yalnız bütünüyle boşalınca kapanır.
            self.assertTrue(k.kisisel if k.yer in kapali else not k.kisisel or not k.dolu)
            self.assertFalse(k.yer in kapali and k.dolu and k.adres in maske)
        self.assertEqual(profil.maskeli(b, yanit(b, istek))[2], {})  # İkinci uygulama hiçbir şeyi değiştirmez.
        return maske, ilk

    def test_haric_bos_ile_ayni(self):
        maskeli = kapali = temiz = 0
        for i in range(self.TABLO):
            with self.subTest(tohum=i):
                if s := self.kiyas(i):
                    maskeli, temiz = maskeli + bool(s[0]), temiz + (not s[0])
                    kapali += bool(s[0]) and any(k.kisisel for k in s[1].kolonlar)
        self.assertGreater(maskeli, 150)  # Sınav boş geçmemeli.
        self.assertGreater(kapali, 20)
        self.assertGreater(temiz, 50)


class Maske(unittest.TestCase):
    setUp = Rastgele.setUp

    def tablo(self, satirlar):
        return oku(yaz(self.k / "a.csv", satirlar))

    def test_satir_numarasi(self):
        cepli = "5321234567"
        satir = [[f"P-{i}", str(100 + i)] for i in range(40)]
        satir[4][1], satir[9] = cepli, ["", ""]
        satir[12] = ["", cepli]
        for ust, bas in (([["Aylık döküm", ""], ["Parça", "Miktar"]], 2), ([["Parça", "Miktar"]], 1)):
            with self.subTest(ust=len(ust)):
                t = self.tablo(ust + satir)
                t2, p, maske, ilk = profil.maskeli(t, {})
                self.assertEqual((t.bas, maske), (bas, {"T1:2": [5, 13]}))
                self.assertEqual((ilk.n, p.n, len(t2.satirlar)), (39, 38, 38))  # Bütünüyle boşalan satır düşer.
        t = self.tablo(satir)
        self.assertEqual((t.bas, profil.maskeli(t, {})[2]), (0, {"T1:2": [5, 13]}))

    def test_bosalan_satirda_kapali_sutun(self):
        satir = [[f"kisi{i}@ornek.test" if i % 2 else "", str(100 + i)] for i in range(40)]
        satir[4][1] = satir[5][1] = "5321234567"
        t2, p, maske, _ = profil.maskeli(self.tablo([["E-posta", "Miktar"], *satir]), {})
        self.assertEqual((maske, p.n, len(t2.satirlar)), ({"T1:2": [5, 6]}, 39, 39))

    def test_xlsx(self):
        satir = [[f"P-{i}", 100 + i] for i in range(40)]
        satir[3][1], satir[7] = 5321234567, [None, None]
        satir[11] = [None, 5321234568]
        oku_x = lambda s: tablo.oku([v.xlsx(self.k / "a.xlsx", {"S": [["Parça", "Miktar"], *s]})])[0][0]
        _, p, maske, _ = profil.maskeli(oku_x(satir), {})
        self.assertEqual(maske, {"T1:2": [4, 12]})
        satir[3][1] = satir[11][1] = None
        self.assertEqual(p, profil.cikar(oku_x(satir), {}))

    def test_gercek_acik_kalir(self):
        r = random.Random(7)
        satir = [[f"P-{i}", tutar(r)] for i in range(30)]
        satir[3][1] = satir[8][1] = "55.511.122,33"
        t = self.tablo([["Parça", "Tutar (TL)"], *satir])
        t2, p, maske, ilk = profil.maskeli(t, yanit(t, "gercek"))
        self.assertEqual((maske, p is ilk, t2 is t), ({}, True, True))
        k = next(k for k in p.kolonlar if k.yer == 2)
        self.assertEqual(k.deger, [float(s[1].replace(".", "").replace(",", ".")) for s in satir])
        _, p, maske, _ = profil.maskeli(t, yanit(t))
        self.assertTrue({4, 9} <= set(maske["T1:2"]))

    def test_dokuz_hane_ve_kurus_ayrilir(self):
        r = random.Random(11)
        t = self.tablo([["Parça", "Fatura (TL)"], *([f"P-{i}", tr(r.uniform(1e8, 9.9e8))] for i in range(60))])
        ilk = profil.cikar(t, yanit(t))
        _, p, maske, ilk2 = profil.maskeli(t, yanit(t))
        self.assertEqual(ilk, ilk2)
        k = next(k for k in ilk.kolonlar if k.yer == 2)
        self.assertGreaterEqual(len(maske["T1:2"]), len(k.gizli))
        self.assertGreater(len(k.gizli), 0)

    def test_kullanma_yalniz_o_sutunu_kapatir(self):
        r = random.Random(5)
        t = self.tablo([["Parça", "Miktar", "Yol (km)"], *([f"P-{i}", str(i % 9 + 1), tr(r.uniform(1, 900), 1)] for i in range(30))])
        _, p, maske, _ = profil.maskeli(t, yanit(t, kapat=[2]))
        a, b = ({k.yer: k for k in x.kolonlar} for x in (profil.cikar(t, {}), p))
        self.assertEqual((maske, a[1].tek, a[3].tek), ({}, b[1].tek, b[3].tek))
        self.assertEqual((b[2].kisisel, b[2].tur, set(b[2].deger), b[2].karar), (True, "kisisel", {None}, "kullanma"))

    def test_hic_satir_kalmaz(self):
        t = tablo.oku([v.xlsx(self.k / "a.xlsx", {"S": [["Tutar (TL)"], *([55511122.33 + i] for i in range(12))]})])[0][0]
        self.assertEqual({k.tur for k in profil.cikar(t, {}).kolonlar}, {"onay"})
        t2, p, maske, _ = profil.maskeli(t, yanit(t))
        self.assertEqual((t2, p, maske), ("boş sayfa veya yalnız başlık", None, {"T1:1": list(range(1, 13))}))

    def test_satir_sirasi(self):
        for i in range(60):
            r = random.Random(1000 + i)
            satirlar, _ = uret(r)
            if satirlar[0][0] not in OLAGAN or satirlar[0] == [""]:
                continue
            karisik = satirlar[1:]
            r.shuffle(karisik)
            a, b = (oku(yaz(self.k / "a.csv", s)) for s in (satirlar, [satirlar[0], *karisik]))
            if isinstance(a, str) or isinstance(b, str) or not a.bas or not b.bas:
                continue
            with self.subTest(tohum=1000 + i):
                p, q = (profil.maskeli(t, yanit(t))[1] for t in (a, b))
                self.assertEqual(*((x and (x.anahtar, x.n, x.sorunlar, [(k.yer, k.tur, k.dolu, sorted(map(repr, k.tek[1]))) for k in x.kolonlar])) for x in (p, q)))

    def test_maskesiz_hiz(self):
        t = self.tablo([["Parça", "Miktar"], *([f"P-{i}", str(i % 900 + 1)] for i in range(20_000))])
        ilk = profil.cikar(t, {})
        bas = time.perf_counter()
        self.assertIs(profil.maskeli(t, {}, ilk)[1], ilk)
        self.assertLess(time.perf_counter() - bas, .2)


if __name__ == "__main__":
    unittest.main()

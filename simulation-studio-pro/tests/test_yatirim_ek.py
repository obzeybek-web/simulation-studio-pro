"""0.6.6 eşlik ve regresyon kontrolleri: hızlandırılan çizelge, kısıt denetimi, neden etiketi, eşzamanlı aralık ve kapsam eşliği."""
from fractions import Fraction as F
from math import sqrt
from pathlib import Path
from random import Random
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import aralik
import filo
import kip
import olcer
import rota
import yatirim
from test_filo import KUCUK, degis
from test_kip import RAST, SADE
from yatirim import Dogru


def rastgele_gun(z):
    """Küçük, rastgele bir gün: işlemler, bölünmüş açık pencereler, yetkili ekipler ve adımlı lokomotifler."""
    islem = [f"i{j}" for j in range(z.randint(1, 3))]

    def pencere():
        a, b = sorted(z.sample(range(0, 600, 5), 2))
        c, d = sorted(z.sample(range(600, 900, 5), 2))
        return ((a, b), (c, d)) if z.random() < .4 else ((a, d),)
    hatlar = [dict(id=f"H{j + 1}", islem=z.choice(islem), acik=pencere()) for j in range(z.randint(1, 4))]
    ekipler = [dict(id=f"E{j + 1}", yetki=set(z.sample(islem, z.randint(1, len(islem)))), vardiya=tuple(sorted(z.sample(range(0, 960, 5), 2)))) for j in range(z.randint(1, 4))]
    loklar = [dict(id=f"L{j + 1}", gelis=z.randrange(0, 400, 5), rota=tuple((z.choice(islem), z.randrange(5, 120, 5)) for _ in range(z.randint(0, 3)))) for j in range(z.randint(1, 6))]
    return dict(islemler=dict.fromkeys(islem, "x"), hatlar=hatlar, ekipler=ekipler, lokomotifler=loklar, gecis=z.choice((0, 5, 20)))


def hizli(m, sira):
    """Döner: filo.gun_cizelgesi girdisi ve çıktısı. Rutini olmayan lokomotif çizelgeye girmez."""
    lok = {x["id"]: x for x in m["lokomotifler"]}
    adlar = [k for k in sira if lok[k]["rota"]]
    loklar = [(lok[k]["gelis"], lok[k]["rota"]) for k in adlar]
    return adlar, loklar, *filo.gun_cizelgesi(filo.sevk_hazirla(m), loklar, m["gecis"])


class Cizelge(unittest.TestCase):
    def test_rota_ile_ayni(self):
        """Sıra numaralı hızlı sevk, rota.cizelge ile her adımda aynı başlangıcı, hattı ve ekibi verir. Kendi kısıt denetiminden de geçer."""
        z, adim, yarim = Random(66), 0, 0
        for _ in range(2500):
            m = rastgele_gun(z)
            sira = z.sample([x["id"] for x in m["lokomotifler"]], len(m["lokomotifler"]))
            adlar, loklar, kayit, bitis = hizli(m, sira)
            kaynak = [x["id"] for t in ("hatlar", "ekipler") for x in m[t]]
            beklenen = rota.cizelge(m, sira)
            self.assertEqual({(adlar[i], no): (a, b, kaynak[h], kaynak[e]) for i, no, a, b, h, e in kayit}, {k: v[1:] for k, v in beklenen.items()})
            self.assertTrue(filo.cizelge_denetle(filo.kaynak_siniri(m), loklar, kayit, bitis, m["gecis"]))
            adim, yarim = adim + len(kayit), yarim + bitis.count(None)
        self.assertTrue(adim > 4000 and yarim > 300, (adim, yarim))

    def test_bozulan_cizelge_reddedilir(self):
        """Denetim sevk kodunu kullanmaz. Geçerli çizelgedeki her tek bozma yakalanır."""
        z, denenen = Random(7), dict.fromkeys(("erken", "sure", "hat", "ekip", "sil", "yinele", "bitis"), 0)
        for _ in range(400):
            m = rastgele_gun(z)
            _, loklar, kayit, bitis = hizli(m, [x["id"] for x in m["lokomotifler"]])
            if not kayit:
                continue
            sinir, j = filo.kaynak_siniri(m), z.randrange(len(kayit))
            i, no, a, b, h, e = kayit[j]
            nh = len(sinir[0])
            bozuk = dict(erken=(i, no, loklar[i][0] - 1, loklar[i][0] - 1 + b - a, h, e), sure=(i, no, a, b - 1, h, e))
            baska = [x for x in range(nh) if sinir[0][x][0] != sinir[0][h][0]]
            yetkisiz = [x + nh for x, y in enumerate(sinir[1]) if sinir[0][h][0] not in y[0]]
            if baska:
                bozuk["hat"] = (i, no, a, b, baska[0], e)
            if yetkisiz:
                bozuk["ekip"] = (i, no, a, b, h, yetkisiz[0])
            for ad, satir in bozuk.items():
                self.assertFalse(filo.cizelge_denetle(sinir, loklar, [*kayit[:j], satir, *kayit[j + 1:]], bitis, m["gecis"]), ad)
                denenen[ad] += 1
            self.assertFalse(filo.cizelge_denetle(sinir, loklar, [*kayit[:j], *kayit[j + 1:]], bitis, m["gecis"]) and bitis[i] is not None)
            self.assertFalse(filo.cizelge_denetle(sinir, loklar, [*kayit[:j + 1], *kayit[j:]], bitis, m["gecis"]))
            self.assertFalse(filo.cizelge_denetle(sinir, loklar, kayit, [(x or 0) + 1 for x in bitis], m["gecis"]))
            for ad in ("sil", "yinele", "bitis"):
                denenen[ad] += 1
        self.assertTrue(min(denenen.values()) > 50, denenen)


class NedenEtiketi(unittest.TestCase):
    """Kesişme ile bütçe tavanı aynı katta. 0.6.5 bu durumda nedeni bütçe yazıyordu."""

    def test_esitlik_ve_tavan_ayni_noktada(self):
        A = Dogru(F(0), F(10), F(3, 2), True, (1, 0))
        for ad, B, beklenen in (
                ("rakip tam tavanda eşit, ötesinde ucuz", Dogru(F(15), F(0), yatirim.inf, True, (0, 0)), [(F(3, 2), True, "B", "secildi", "maliyet")]),  # Eşitlikte az yatırımlı kazanır.
                ("eşitlikte seçim kalır, ötesinde ikisi birden", Dogru(F(15), F(0), yatirim.inf, True, (2, 0)), [(F(3, 2), False, "B", "secildi", "maliyet")]),
                ("rakip hâlâ pahalı, yalnız bütçe", Dogru(F(16), F(0), yatirim.inf, True, (0, 0)), [(F(3, 2), False, "B", "secildi", "butce")]),
                ("rakip tavandan önce ucuz", Dogru(F(14), F(0), yatirim.inf, True, (0, 0)), [(F(7, 5), True, "B", "secildi", "maliyet")])):
            with self.subTest(ad=ad):
                self.assertEqual(yatirim.degisimler(dict(A=A, B=B), "A", 1), beklenen)
        # Aşağı yönde: B ancak ucuzlayınca bütçeye girer ve o anda zaten daha ucuzdur, neden bütçedir. Hep sığsaydı seçim çoktan onundu.
        self.assertEqual(yatirim.degisimler(dict(A=Dogru(F(10), F(0), yatirim.inf, True, (0, 0)), B=Dogru(F(0), F(10), F(1, 2), True, (1, 0))), "A", -1), [(F(1, 2), True, "B", "secildi", "butce")])

    def test_gercek_girdiden_ayni_nokta(self):
        """Bütçe tavanı, elle bulunan kesişme katına ayarlanır. Karar iki nedenle birden değişir, etiket maliyettir."""
        # İskonto 0 ve ömür 12 yıl: üç yıllık kullanımın payı 1/4 olur, kesişme tam TL'ye düşer.
        taban = degis(SADE, iskonto_bp=0, yatirimlar__0__omur_yil=12, hizmet=dict(asgari_zamaninda_bp=5000, stres_asgari_bp=5000), butce=[10**9] * 5)
        M = yatirim.model(taban)
        agac = yatirim.agac(M, M["planlar"])
        isler, adlar = yatirim.dagit(taban, [("x", (), agac[0], 1, 10)])
        S = yatirim.Ornek(*agac, yatirim.topla(adlar, [yatirim.is_kos(i) for i in isler])["x"], yatirim.yillik_gorev(M))

        def satir(veri):
            M = yatirim.model(veri)
            D = yatirim.degerlendir(M, S, yatirim.ayar(M))
            return next(x for x in yatirim.kat_esikleri(M, S, D, yatirim.sec(M, D)) if x["kod"] == "torna2.tutar")
        ust = satir(taban)["ust"]
        self.assertTrue(ust["dahil"])  # Eşitlikte az yatırımlı plan kazanır, yazılan tl eşitlikten bir lira öncedir.
        tl = ust["tl"] + 1
        for butce, neden in ((tl, "maliyet"), (tl - 1_000_000, "butce"), (tl + 1_000_000, "maliyet")):
            ust = satir(degis(taban, butce=[butce] * 5))["ust"]
            with self.subTest(butce=butce - tl):
                self.assertEqual((ust["secim"], ust["neden"]), ("d0-0", neden))


class Aralik(unittest.TestCase):
    def test_t_noktasi_tablosu(self):
        for v, kuyruk, t in ((9, .025, 2.262157), (30, .005, 2.749996), (10, .0005, 4.586894), (199, .025, 1.971957), (1, .025, 12.706205), (4, .05, 2.131847)):
            self.assertAlmostEqual(aralik.t_noktasi(v, kuyruk), t, places=5)
        self.assertAlmostEqual(aralik.t_kuyrugu(0, 12), .5)
        for v in (9, 15, 63, 199):  # Tekli aralıkta kullanılan açılım ile kesin hesap uyuşur.
            self.assertAlmostEqual(aralik.t_noktasi(v, .025), aralik.t_kritik(v), delta=.001)

    def test_eszamanli_aralik_elle_ve_kapsama(self):
        v = [float(x) for x in range(12)]
        ort, (a, b) = aralik.es_zamanli(v, 1)
        self.assertAlmostEqual(ort, 5.5)
        self.assertAlmostEqual(b - ort, 2.200985 * sqrt(13) / sqrt(12), places=5)
        self.assertTrue(aralik.es_zamanli(v, 20)[1][1] > b)
        self.assertEqual(aralik.es_zamanli(v[:9], 3), (4.0, None))
        z, tuttu = Random(5), 0
        for _ in range(600):  # 10 bağımsız iddianın tamamı birlikte: en az %95 hedefi, 600 denemede rastlantı payıyla.
            tuttu += all(ar[0] <= 0 <= ar[1] for ar in (aralik.es_zamanli([z.gauss(0, 1) for _ in range(12)], 10)[1] for _ in range(10)))
        self.assertGreaterEqual(tuttu / 600, .93)

    def test_bellek_ve_islemci_olculur(self):
        simdi, tepe = olcer.bellek()
        self.assertTrue(simdi is None or 5 < simdi <= tepe + 1)
        self.assertGreater(olcer.islemci(), 0)


class Kapsam(unittest.TestCase):
    def test_tam_kumede_eski_deneyle_ayni(self):
        """Kip katmanı, 0.6.5 kapsamındaki yatirim.deney ile aynı plan, düğüm, darboğaz, iz, koşul ve tohum sonuçlarını verir."""
        for ad, veri in dict(kosullu=KUCUK, sade=SADE).items():
            eski, yeni = yatirim.deney(veri, 1), kip.kos(veri, kip.sinirlar("C"), isci=1)[0]
            with self.subTest(ad=ad):
                self.assertEqual(yeni["ek_tekrar"]["sonuc"], "gereksiz")
                for k, v in eski.items():
                    self.assertEqual({x: yeni[k][x] for x in v} if type(v) is dict else yeni[k], v, k)
        # Ek tekrar kararı değiştirse de taban ölçümleri ve tutarları eski deneyle aynı kalır.
        veri = degis(RAST, tohum=2)
        eski, yeni = yatirim.deney(veri, 1), kip.kos(veri, kip.sinirlar("B"), isci=1)[0]
        for k in ("yillar", "dugumler", "kapasite"):
            self.assertEqual(yeni[k], eski[k], k)
        self.assertEqual([(p["kod"], p["npv"], p["kalem"]) for p in yeni["planlar"]], [(p["kod"], p["npv"], p["kalem"]) for p in eski["planlar"]])


if __name__ == "__main__":
    unittest.main()

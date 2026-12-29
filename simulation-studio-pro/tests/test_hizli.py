"""Eski iki çekirdek ile yeni motor: 300'er rastgele girdide tam eşitlik, alt küme sınırları, bozulmuş izde ret, hız."""
from copy import deepcopy
from pathlib import Path
from random import Random
from time import perf_counter
from unittest import mock
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import dil
import firsat_deney
import hizli
import motor
import operations

ADLAR = ["K 10", "K 2", "K 1", "Ça", "Z", "k 3", "Ş 1"]  # metin kıyasında "K 10" < "K 2"


def sabit(x):
    return {"dagilim": "sabit", "deger": x}


def kuyruk_girdisi(r, is_sayisi=None, kaynak=None, adlar=ADLAR):
    """Rastgele queue-1. Dar an aralığı eş anlı geliş, bitişik aralık ve yarım kalan iş üretir."""
    n, en = is_sayisi or r.randint(1, 25), r.choice([6, 30, 120])
    vardiya = {}
    for ad in r.sample(adlar, kaynak or r.randint(1, 5)):
        k = sorted(r.sample(range(en * 2 + 8), 2 * r.randint(1, 3)))
        aralik = [[a, b] for a, b in zip(k[::2], k[1::2])]
        if r.random() < .3:
            aralik[1:1] = [[aralik[0][1], aralik[0][1] + 1]] if len(aralik) == 1 or aralik[1][0] > aralik[0][1] else []
        vardiya[ad] = aralik if r.random() < .7 else [[0, 10**7]]
    return {"schema": "queue-1", "unit": "dk", "horizon": r.randint(1, en * 2), "shifts": vardiya,
            "jobs": [{"id": f"İş {i}", "arrival": r.randint(0, en), "duration": r.randint(1, 9),
                      "eligible": r.sample(list(vardiya), r.randint(1, len(vardiya)))} for i in range(n)]}


def secenekler(q):
    return [operations.queue(q, kural) for kural in ("fifo", "short")]


def firsat_girdisi(r, tur):
    """tur: tam (eş anlı), kesirli (0,1'in katları) veya surekli."""
    n = r.randint(1, 40)
    say = {"tam": lambda en: r.randint(0, en), "kesirli": lambda en: r.randint(0, en * 10) * .1, "surekli": lambda en: r.random() * en}[tur]
    isler = [(say(20), say(8)) for _ in range(n)]
    return isler, r.randint(1, 6), r.choice([None, 0, say(15)])


def beklemeler(m, secenek=None):
    """Yeni motorun beklemeleri, isler sırasıyla. Başlamayanda None."""
    cikti = [None] * len(m["isler"])
    for s in motor.kos(m, secenek, iz=True)["iz"]:
        if s["baslangic"] is not None:
            cikti[s["no"] - 1] = s["bekleme"]
    return cikti


def genel_model(r):
    """operations'ın alt kümesinden model: çok birimli kaynak, ada bağlı olmayan tercih sırası, dönen vardiya, iki eşitlik."""
    adlar = r.sample(ADLAR, r.randint(1, 4))
    ufuk = r.choice([None, r.randint(5, 90)])
    kaynaklar = []
    for ad in adlar:
        a = r.randint(0, 9)
        vardiya = r.choice([None, {"dongu": None, "acik": [[a, None]]}, {"dongu": None, "acik": [[a, a + 7], [a + 7, a + 20]]}]
                           + [{"dongu": 24, "acik": [[a, a + 6], [a + 8, 24]]}] * 2 * (ufuk is not None))
        kaynaklar.append({"ad": ad, "adet": r.randint(1, 3), "vardiya": vardiya})
    isler = []
    for i in range(r.randint(1, 25)):
        uygun = [ad for ad in adlar if r.random() < .6]  # hepsi aynı tercih sırasını korur
        isler.append({"ad": f"İş {i}", "tur": r.choice(["A", "B"]), "an": r.randint(0, 30),
                      "sure": r.choice([None, [r.randint(1, 9)]]), "kaynaklar": uygun or None})
    tur = {"gelis": None, "ilk": None, "oncelik": 3, "sabir": None}
    return hizli._model(kaynaklar, []) | dict(turler=[tur | {"ad": "A", "sure": [sabit(4)]}, tur | {"ad": "B", "sure": [sabit(2)]}], isler=isler,
                                              kural=r.choice(["sira", "kisa"]), esitlik=r.choice(["satir", "kisa"]), ufuk=ufuk,
                                              tasma=all(k["vardiya"] is None for k in kaynaklar))


class Kuyruk(unittest.TestCase):
    def test_300_girdi(self):
        r, durumlar = Random(1), set()
        for _ in range(300):
            q = kuyruk_girdisi(r)
            s = secenekler(q)
            hizli.tanik_kuyruk(q, s)
            durumlar |= {x["state"] for y in s for x in y["trace"]}
            for ad, kural in (("sira", "fifo"), ("kisa", "short")):
                m = hizli.kuyruktan(q, kural)
                self.assertEqual(m["kural"], ad)
                self.assertEqual(hizli.eski(m, "operations"), beklemeler(m))
        self.assertEqual(durumlar, {"çıktı", "işlemde", "bekliyor"})

    def test_ad_sirasi(self):
        q = {"schema": "queue-1", "unit": "dk", "horizon": 50, "shifts": {"K 2": [[0, 50]], "K 10": [[0, 50]]},
             "jobs": [{"id": "a", "arrival": 0, "duration": 5, "eligible": ["K 2", "K 10"]}]}
        m = hizli.kuyruktan(q, "fifo")
        self.assertEqual([k["ad"] for k in m["kaynaklar"]], ["K 10", "K 2"])
        self.assertEqual(motor.kos(m, iz=True)["iz"][0]["kaynak"], "K 10")
        hizli.tanik_kuyruk(q, secenekler(q))

    def test_girdi_degismez(self):
        q = kuyruk_girdisi(Random(5))
        once = deepcopy(q)
        m = hizli.kuyruktan(q, "short")
        m["kaynaklar"][0]["vardiya"]["acik"][0][0] = -1
        self.assertEqual(q, once)

    def test_tek_alan_bozulunca_ret(self):
        # Üç iş, üç durum: biri biter, biri ufku aşar, biri bekler.
        q = {"schema": "queue-1", "unit": "dk", "horizon": 10, "shifts": {"K 2": [[0, 90]], "K 10": [[5, 7]]},
             "jobs": [{"id": f"İş {i}", "arrival": a, "duration": d, "eligible": ["K 2", "K 10"]} for i, (a, d) in enumerate([(0, 6), (1, 8), (2, 9)])]}
        temiz = secenekler(q)
        self.assertEqual([x["state"] for x in temiz[0]["trace"]], ["çıktı", "işlemde", "bekliyor"])
        hizli.tanik_kuyruk(q, temiz)
        sinanan = 0
        for i, s in enumerate(temiz):
            for j, satir in enumerate(s["trace"]):
                for alan, deger in satir.items():
                    bozuk = deepcopy(temiz)
                    bozuk[i]["trace"][j][alan] = deger + 1 if type(deger) is int else {"çıktı": "işlemde", "K 2": "K 10"}.get(deger, "çıktı")
                    with self.subTest(i=i, j=j, alan=alan), self.assertRaisesRegex(ValueError, "^TANIK · "):
                        hizli.tanik_kuyruk(q, bozuk)
                    sinanan += 1
                eksik = deepcopy(temiz)
                eksik[i]["trace"].pop(j)
                self.assertRaises(ValueError, hizli.tanik_kuyruk, q, eksik)
        self.assertEqual(sinanan, 2 * (8 + 8 + 5))

    def test_yeni_motor_bozulunca_ret(self):
        q = kuyruk_girdisi(Random(3), 12, 3)
        s, asil = secenekler(q), motor.kos
        for alan in ("is", "no", "gelis", "baslangic", "bitis", "kaynak", "bekleme", "durum"):
            def bozuk(*a, **k):
                h = asil(*a, **k)
                satir = next(x for x in h["iz"] if x["durum"] == "bitti")
                satir[alan] = "islemde" if alan == "durum" else satir[alan] + (1 if type(satir[alan]) is int else "x")
                return h
            with self.subTest(alan=alan), mock.patch.object(motor, "kos", bozuk):
                self.assertRaises(ValueError, hizli.tanik_kuyruk, q, s)


class Firsat(unittest.TestCase):
    def test_300_girdi(self):
        for no, tur in enumerate(("tam", "kesirli", "surekli")):
            r = Random(no)
            for _ in range(300):
                isler, kapasite, acilis = firsat_girdisi(r, tur)
                for kural in ("sira", "kisa"):
                    m = hizli.firsattan(isler, kapasite, acilis, kural)
                    beklenen = firsat_deney.kuyruk(isler, kapasite, acilis, kural)
                    self.assertEqual(hizli.eski(m, "firsat"), beklenen)
                    self.assertEqual(beklemeler(m), beklenen)
                    self.assertTrue(hizli.tanik_model(m))

    def test_ufuklu(self):
        r, kesilen = Random(7), 0
        for i in range(300):
            isler, kapasite, acilis = firsat_girdisi(r, ("tam", "kesirli", "surekli")[i % 3])
            m = hizli.firsattan(isler, kapasite, acilis, r.choice(["sira", "kisa"])) | {"ufuk": r.choice([9, 14.5, 20.3])}
            self.assertEqual(hizli.eski(m, "firsat"), beklemeler(m))
            kesilen += None in beklemeler(m)
        self.assertGreater(kesilen, 50)

    def test_ufuk_siniri_yuvarlanmaz(self):
        # İkinci iş ufuktan bir kayan sayı adımı önce başlar. Geliş ile bekleme toplanınca başlangıç ufka yuvarlanır.
        ilk, gelis, ufuk = 7.8, 2.9, 7.800000000000001
        self.assertTrue(ilk < ufuk <= gelis + (ilk - gelis))
        for son in (ufuk, ilk):
            m = hizli.firsattan([(0, ilk), (gelis, 1)], 1, None, "sira") | {"ufuk": son}
            self.assertEqual(hizli.eski(m, "firsat"), [0, ilk - gelis if son == ufuk else None])
            self.assertEqual(hizli.eski(m, "firsat"), beklemeler(m))

    def test_esitlik_iki_deger(self):
        isler = [(0, 5), (0, 2), (0, 1)]
        m = hizli.firsattan(isler, 1, None, "sira")
        self.assertEqual(beklemeler(m), [3, 1, 0])
        self.assertEqual(hizli.eski(m, "operations"), [3, 1, 0])
        m["esitlik"] = "satir"
        self.assertEqual(beklemeler(m), [0, 5, 7])
        self.assertEqual(hizli.eski(m, "operations"), [0, 5, 7])
        self.assertIsNone(hizli.eski(m, "firsat"))


class Model(unittest.TestCase):
    def test_300_genel_model(self):
        r, esit, bos = Random(11), set(), 0
        for _ in range(300):
            m = genel_model(r)
            dil.denetle(m)
            eski = hizli.eski(m, "operations")
            self.assertIsNotNone(eski)
            self.assertEqual(eski, beklemeler(m))
            self.assertTrue(hizli.tanik_model(m))
            esit.add((m["kural"], m["esitlik"]))
            bos += None in eski
        self.assertEqual(len(esit), 4)
        self.assertGreater(bos, 30)

    def test_tercih_sirasi_ada_bagli_degil(self):
        # Z yazıda önce: ilk iş onu alır, yalnız Z'ye giren ikinci iş bekler.
        m = hizli._model([{"ad": ad, "adet": 1, "vardiya": None} for ad in ("Z", "A")],
                         [("1", 0, 5, ["Z", "A"]), ("2", 0, 5, ["Z"])], kural="sira", esitlik="satir", ufuk=None)
        self.assertEqual(hizli.eski(m, "operations"), [0, 5])
        self.assertEqual(beklemeler(m), [0, 5])
        m["isler"].append(m["isler"][0] | {"ad": "3", "kaynaklar": ["A", "Z"]})  # çelişen tercih tek ada indirgenemez
        self.assertIsNone(hizli.eski(m, "operations"))

    def test_karar_secenekleri(self):
        isler = [(0, 5), (0, 2), (1, 9), (1, 1), (3, 4)]
        kural = {"karar": {"alan": "kural", "kaynak": None, "secenekler": ["kisa", "sira"]}}
        adet = {"karar": {"alan": "adet", "kaynak": "Kaynak", "secenekler": [1, 2, 60]}}
        for ek in (kural, adet):
            m = hizli.firsattan(isler, 1, None, "sira") | ek
            self.assertTrue(hizli.tanik_model(m))
            asil = motor.kos

            def bozuk(m, secenek, **k):  # yalnız ikinci seçenek bozuk
                h = asil(m, secenek, **k)
                h["iz"][-1]["bekleme"] += secenek == 1
                return h
            with mock.patch.object(motor, "kos", bozuk), self.assertRaisesRegex(ValueError, "^TANIK · "):
                hizli.tanik_model(m)
        # 60 birim operations'a sığmaz, esitlik "satir" iken firsat da almaz: öbür seçenekler kıyaslanır, sonuç yine False.
        m |= {"esitlik": "satir"}
        self.assertFalse(hizli.tanik_model(m))
        with mock.patch.object(motor, "kos", bozuk):
            self.assertRaises(ValueError, hizli.tanik_model, m)

    def test_sifir_adim_yakinlik_yok(self):
        m, asil = hizli.firsattan([(0, 1.1), (.3, 1)], 1, None, "sira"), motor.kos

        def bozuk(*a, **k):
            h = asil(*a, **k)
            h["iz"][1]["bekleme"] += 2**-52
            return h
        with mock.patch.object(motor, "kos", bozuk):
            self.assertRaises(ValueError, hizli.tanik_model, m)

    def test_rastgele_tur_suresi_ezilirse_sigar(self):
        m = hizli.firsattan([(0, 3), (1, 2)], 1, None, "kisa") | {"tekrar": 10}
        m["turler"][0]["sure"] = [{"dagilim": "ustel", "ortalama": 3}]
        self.assertTrue(hizli.tanik_model(m))
        m["isler"][1]["sure"] = None
        self.assertFalse(hizli.tanik_model(m))


class AltKume(unittest.TestCase):
    """Dışarıda kalan her koşul tek başına None verir."""

    def setUp(self):
        self.m = hizli.firsattan([(0, 3), (1, 2)], 1, None, "kisa") | {"ufuk": 100}
        self.k, self.t, self.a = self.m["kaynaklar"][0], self.m["turler"][0], self.m["asamalar"][0]

    def bak(self, operations, firsat):
        dil.denetle(self.m)
        self.assertEqual([hizli.eski(self.m, ad) is not None for ad in ("operations", "firsat")], [operations, firsat])
        self.assertEqual(hizli.tanik_model(self.m), operations or firsat)

    def test_taban(self):
        self.bak(True, True)

    def test_ikisi_de_almaz(self):
        def asama():
            self.m["asamalar"].append(self.a | {"ad": "Son"})
            self.t["sure"] = [None, None]
            for x in self.m["isler"]:
                x["sure"] = x["sure"] + [1]
        for degis in (asama, lambda: self.a.update(sinir=5), lambda: self.t.update(sabir=sabit(9)),
                      lambda: self.t.update(gelis=sabit(30), sure=[sabit(1)]),
                      lambda: self.m["turler"].append(self.t | {"ad": "Acil", "oncelik": 2})):
            self.setUp()
            degis()
            self.bak(False, False)

    def test_yalniz_firsat(self):
        for degis in (lambda: self.m["isler"][0].update(an=.5), lambda: self.m["isler"][0].update(sure=[2.5]),
                      lambda: self.m["isler"][0].update(sure=[0]), lambda: self.k.update(adet=51), lambda: self.m.update(ufuk=99.5),
                      lambda: self.m["isler"][0].update(an=10**7 + 1),
                      lambda: self.m.update(tasma=True) or self.k.update(vardiya={"dongu": None, "acik": [[2, None]]})):
            self.setUp()
            degis()
            self.bak(False, True)

    def test_yalniz_operations(self):
        ikinci = {"ad": "L", "adet": 1, "vardiya": None}
        for degis in (lambda: self.k.update(vardiya={"dongu": None, "acik": [[2, 50]]}), lambda: self.k.update(vardiya={"dongu": 20, "acik": [[2, 9]]}),
                      lambda: self.m["kaynaklar"].append(ikinci), lambda: self.m.update(kural="sira", esitlik="satir")):
            self.setUp()
            degis()
            self.bak(True, False)

    def test_tam_degerli_kesirli_tip(self):
        self.m["isler"][0].update(an=0.0, sure=[3.0])
        self.bak(True, True)

    def test_queue_1_sinirlari(self):
        self.k["vardiya"] = {"dongu": 10, "acik": [[0, 9]]}
        self.m["ufuk"] = 3660
        self.bak(True, False)
        self.m["ufuk"] = 3661  # 367. aralık
        self.bak(False, False)
        self.k["vardiya"] = {"dongu": 10, "acik": [[0, 1], [2, 3], [4, 5], [6, 7]]}
        self.m["ufuk"] = 913  # 91 tam gün ve iki aralık: 366
        self.bak(True, False)
        self.m["ufuk"] = 915
        self.bak(False, False)

    def test_en_buyuk_ana_varan_is(self):
        # Sonu olmayan aralık queue-1'de 10⁷'de kapanır. Oraya varabilecek modelde operations tanık olamaz.
        self.m["ufuk"] = None
        self.m["isler"][1]["an"] = 10**7 - 5
        self.bak(True, True)
        self.m["isler"][1]["sure"] = [6]
        self.bak(False, True)


class Hiz(unittest.TestCase):
    def test_500_is_50_kaynak(self):
        q = kuyruk_girdisi(Random(2), 500, 50, [f"K {i}" for i in range(60)])
        q["horizon"] = 10**7
        for j in q["jobs"]:
            j["eligible"] = list(q["shifts"])
        s = secenekler(q)
        bas = perf_counter()
        hizli.tanik_kuyruk(q, s)
        self.assertLess(perf_counter() - bas, 2)


if __name__ == "__main__":
    unittest.main()

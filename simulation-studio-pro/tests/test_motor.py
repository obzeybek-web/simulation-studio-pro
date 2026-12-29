"""Olay motoru: elle çözülen küçük modeller, kuram, eşlenmiş tohum, kısıt ve öneri, hız."""
from copy import deepcopy
from pathlib import Path
from time import perf_counter
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import motor
import simpy


def sabit(x):
    return {"dagilim": "sabit", "deger": x}


def ustel(x):
    return {"dagilim": "ustel", "ortalama": x}


def olcu(ad, tur=None, kaynak=None, esik=None):
    return {"ad": ad, "tur": tur, "kaynak": kaynak, "esik": esik}


def tur(ad="T", gelis=None, sure=(sabit(1),), oncelik=1, sabir=None, ilk=None):
    return {"ad": ad, "gelis": gelis, "ilk": ilk, "sure": list(sure), "oncelik": oncelik, "sabir": sabir}


def model(isler=None, turler=None, kaynaklar=(("K", 1, None),), asamalar=((["K"], None),), **ek):
    """isler: (tür, an, süreler). kaynaklar: (ad, adet, vardiya). asamalar: (kaynaklar, sınır)."""
    return {"sema": "model-1",
            "kaynaklar": [{"ad": ad, "adet": n, "vardiya": v} for ad, n, v in kaynaklar],
            "asamalar": [{"ad": f"A{i}", "kaynaklar": k, "sinir": s} for i, (k, s) in enumerate(asamalar, 1)],
            "turler": turler or [tur(sure=[sabit(1)] * len(asamalar))],
            "isler": isler and [{"ad": f"İş {i}", "tur": t, "an": an, "sure": sure, "kaynaklar": None}
                                for i, (t, an, sure) in enumerate(isler, 1)],
            "kural": "sira", "esitlik": "satir", "tasma": True, "ufuk": None, "isinma": 0, "tekrar": 1, "tohum": 1,
            "karar": None, "olculer": [olcu("biten")], "amac": None, "kisitlar": []} | ek


def iz(m, *alanlar):
    return [tuple(s[a] for a in alanlar) for s in motor.kos(m, iz=True)["iz"]]


class AyniAn(unittest.TestCase):
    """Sözleşmenin beş adımı, her biri elle çözülmüş."""

    def test_1_bitis_once(self):
        # Birinci 5'te biter. Aynı anda gelen ikinci boş birimi bulur, bekleme yeri olmadığı hâlde reddedilmez.
        m = model([("T", 0, [5]), ("T", 5, [3])], asamalar=[(["K"], 0)])
        self.assertEqual(iz(m, "baslangic", "bitis", "durum"), [(0, 5, "bitti"), (5, 8, "bitti")])

    def test_2_gelis_atamadan_once(self):
        # 5'te birim boşalır. O anda gelen acil iş, 1'den beri bekleyenin önüne geçer.
        m = model([("Olağan", 0, [5]), ("Olağan", 1, [2]), ("Acil", 5, [4])], [tur("Olağan", oncelik=2), tur("Acil")])
        self.assertEqual(iz(m, "baslangic", "bekleme"), [(0, 0), (9, 8), (5, 0)])

    def test_3_atama_bir_kez_gezer(self):
        # Sıfır süreli ilk iş K'yi gezinti bitene kadar tutar: ikinci L'ye gider, üçüncü sonraki gezintide K'yi alır.
        m = model([("T", 0, [0]), ("T", 0, [4]), ("T", 0, [6])], kaynaklar=[("K", 1, None), ("L", 1, None)],
                  asamalar=[(["K", "L"], None)])
        self.assertEqual(iz(m, "kaynak", "baslangic", "bitis"), [("K", 0, 0), ("L", 0, 4), ("K", 0, 6)])

    def test_3_arkadaki_denenir(self):
        # İlk iş vardiyaya sığmaz ve kalır, arkasındaki başlar. Tam vardiya sonunda biten iş sığar.
        m = model([("T", 0, [12]), ("T", 0, [10])], kaynaklar=[("K", 1, {"dongu": None, "acik": [[0, 10]]})], tasma=False)
        self.assertEqual(iz(m, "baslangic", "bitis", "bekleme", "durum"), [(None, None, 10, "bekliyor"), (0, 10, 0, "bitti")])

    def test_4_terk_atamadan_sonra(self):
        # İkisinin de sabrı 5'te dolar. Yer bulan başlar, öbürü o anda çıkar.
        m = model([("T", 0, [5]), ("T", 2, [1]), ("T", 2, [1])], [tur(sabir=sabit(3))])
        self.assertEqual(iz(m, "baslangic", "bekleme", "durum"), [(0, 0, "bitti"), (5, 3, "bitti"), (None, 3, "terk")])

    def test_5_sinir_bu_anda_gireni_reddeder(self):
        # Kuyruğun sonunda eski olağan iş vardır. Yine de o anda giren acil iş reddedilir.
        m = model([("Olağan", 0, [9]), ("Olağan", 1, [1]), ("Acil", 2, [1])], [tur("Olağan", oncelik=2), tur("Acil")],
                  asamalar=[(["K"], 1)])
        self.assertEqual(iz(m, "baslangic", "durum"), [(0, "bitti"), (9, "bitti"), (None, "red")])

    def test_5_sinir_terkten_sonra(self):
        # Bekleyen 4'te terk eder, yeri aynı anda gelene kalır.
        m = model([("T", 0, [9]), ("Sabırsız", 1, [1]), ("T", 4, [1])], [tur(), tur("Sabırsız", sabir=sabit(3))],
                  asamalar=[(["K"], 1)])
        self.assertEqual(iz(m, "baslangic", "durum"), [(0, "bitti"), (None, "terk"), (9, "bitti")])


class Kurallar(unittest.TestCase):
    def test_tam_ufukta_biten(self):
        # Son aşamaysa iş bitmiştir. Değilse iz satırı "bitti", iş "islemde" sayılır ve sonraki aşamaya girmez.
        tek = motor.kos(model([("T", 0, [10])], ufuk=10, olculer=[olcu("biten"), olcu("sistem_ort"), olcu("son_bitis")]))
        self.assertEqual((tek["olculer"], tek["sayim"]["islemde"]), ([1, 10, 10], 0))
        cok = motor.kos(model([("T", 0, [10, 5])], ufuk=10, asamalar=[(["K"], None)] * 2), iz=True)
        self.assertEqual([(s["asama"], s["durum"]) for s in cok["iz"]], [(1, "bitti")])
        self.assertEqual((cok["sayim"]["biten"], cok["sayim"]["islemde"]), (0, 1))

    def test_ufuksuz_son(self):
        self.assertEqual(motor.kos(model([("T", 0, [2])], [tur(sabir=sabit(100))]))["son"], 2)

    def test_asama_atlama_ve_no(self):
        # Birinci tür ikinci aşamayı atlar. Ufuktan sonraki liste işi numarasını korur, üretilenler ondan sonra gelir.
        m = model([("Kısa", 0, None), ("Uzun", 99, None)], ufuk=9, asamalar=[(["K"], None)] * 2,
                  turler=[tur("Uzun", sabit(5), [sabit(1), sabit(2)]), tur("Kısa", sure=[sabit(3), None])])
        self.assertEqual(iz(m, "no", "is", "asama", "baslangic"), [(1, "İş 1", 1, 0), (3, None, 1, 5), (3, None, 2, 6)])

    def test_vardiya(self):
        # Dilim [0, 4), her 10 dakikada bir. 4'te kapalıdır, 10'da açılır.
        kaynak = [("K", 1, {"dongu": 10, "acik": [[0, 4]]})]
        m = model([("T", 0, [4]), ("T", 0, [6])], kaynaklar=kaynak, ufuk=20, olculer=[olcu("doluluk", kaynak="K"), olcu("kuyruk_ort")])
        self.assertEqual(iz(m, "baslangic", "bitis"), [(0, 4), (10, 16)])
        self.assertEqual(motor.kos(m)["olculer"], [10 / 8, 10 / 20])

    def test_vardiya_kesirli_ve_tam(self):
        v = {"dongu": 0.7, "acik": [[0, 0.7]]}
        ac = motor.acilislar(v, 1400)
        self.assertIs(ac, motor.acilislar(v, 1400))
        self.assertEqual(len(ac), 2000)
        self.assertTrue(all(ac[i][1] == ac[i + 1][0] for i in range(1999)))
        sinirlar = [0] + [ac[i][1] for i in range(1999)]
        for p in range(0, 2000, 500):
            anlar = sinirlar[p:p + 500]
            m = model([("T", an, [0.1]) for an in anlar], kaynaklar=[("K", 1, v)], ufuk=1400)
            self.assertEqual(iz(m, "baslangic", "bekleme"), [(an, 0) for an in anlar])
        tam = motor.acilislar({"dongu": 1440, "acik": [[0, 540]]}, 2880)
        kes = motor.acilislar({"dongu": 1440, "acik": [[0, 540.0]]}, 2880)
        self.assertEqual(tam, kes)
        self.assertIs(type(tam[0][1]), int)
        self.assertIs(type(kes[0][1]), float)
        for k in range(200):
            dongu = 10 + (k % 17) * 5
            a1, b1 = k % 3, 4 + k % 5
            acik = [[a1, b1]] if k % 2 else [[a1, b1], [b1, dongu]]
            ufuk = dongu * (2 + k % 4) + k % 7
            v = {"dongu": dongu, "acik": acik}
            beklenen = [(a + j * dongu, b + j * dongu) for j in range(int(ufuk // dongu) + 1) for a, b in acik if a + j * dongu < ufuk]
            gercek = motor.acilislar(v, ufuk)
            self.assertEqual(gercek, beklenen)
            self.assertTrue(all(type(a) is int and type(b) is int for a, b in gercek))
            m = model([("T", (i * 3 + k) % ufuk, [1 + (i + k) % 4]) for i in range(5)], kaynaklar=[("K", 1 + k % 2, v)], ufuk=ufuk, tasma=bool(k % 2))
            self.assertEqual(motor.kos(m), motor.kos(m))

    def test_isinma(self):
        # İlk iş ısınmada gelir ve sayılmaz, ama kuyruğu ve birimi doldurur.
        m = model([("T", 0, [6]), ("T", 1, [6]), ("T", 5, [2])], ufuk=20, isinma=4, olculer=[
            olcu("biten"), olcu("bekleme_ort"), olcu("sistem_ort"), olcu("asan_pay", esik=7), olcu("kuyruk_ort"), olcu("doluluk", kaynak="K")])
        self.assertEqual(motor.kos(m)["olculer"], [1, 7, 9, 0, (2 + 7) / 16, 10 / 16])

    def test_bos_olcu(self):
        m = model([("T", 0, [1])], [tur(), tur("Boş")], olculer=[olcu(ad, tur="Boş") for ad in ("biten", "bekleme_ort", "red_pay", "sistem_ort")])
        self.assertEqual(motor.kos(m)["olculer"], [0, None, None, None])

    def test_gomulu_simpy(self):
        self.assertEqual(Path(simpy.__file__).resolve().parent, ROOT / "scripts" / "simpy")


def rastgele(**ek):
    """M/M/1: geliş 20, süre 10 dakika. Kuramda bekleme 10 dakika."""
    return model(turler=[tur(gelis=ustel(20), sure=[ustel(10)])],
                 **{"ufuk": 21_000, "isinma": 1_000, "tekrar": 30, "olculer": [olcu("bekleme_ort")]} | ek)


ADET = {"alan": "adet", "kaynak": "K", "secenekler": [1, 2, 3]}


class Rastgele(unittest.TestCase):
    def test_kuram(self):
        x = motor.sonuc(rastgele(ufuk=110_000, isinma=10_000))["secenekler"][0]["olculer"][0]
        self.assertEqual(x["n"], 30)
        self.assertLess(x["aralik"][0], 10)
        self.assertGreater(x["aralik"][1], 10)
        self.assertLess(abs(x["ort"] - 10), .5)

    def test_eslenmis_tohum(self):
        m = rastgele(karar=ADET) | {"turler": [tur(gelis=ustel(20), sure=[ustel(10)], sabir=ustel(15))]}
        isler = [[(s["no"], s["gelis"]) for s in motor.kos(m, i, 3, True)["iz"]] for i in range(3)]
        self.assertTrue(isler[0] == isler[1] == isler[2])
        sure = [{s["no"]: s["bitis"] - s["gelis"] - s["bekleme"] for s in motor.kos(m, i, 3, True)["iz"] if s["bitis"]} for i in (0, 2)]
        for no in sure[0].keys() & sure[1].keys():
            self.assertAlmostEqual(sure[0][no], sure[1][no], places=6)
        self.assertNotEqual(motor.kos(m, 0, 3)["olculer"], motor.kos(m, 0, 4)["olculer"])

    def test_kisitin_uc_hukmu(self):
        alt, ust = motor.sonuc(rastgele())["secenekler"][0]["olculer"][0]["aralik"]
        for sinir, degerler in {"en_cok": (ust, (alt + ust) / 2, alt - .01), "en_az": (alt, (alt + ust) / 2, ust + .01)}.items():
            m = rastgele(tekrar=30)
            for deger, beklenen in zip(degerler, ("saglar", "belirsiz", "saglamaz")):
                m["kisitlar"] = [{"olcu": olcu("bekleme_ort"), "sinir": sinir, "deger": deger}]
                self.assertEqual(motor.sonuc(m)["secenekler"][0]["kisitlar"], [beklenen])

    def test_oneri(self):
        amac = {"yon": "kucult", "olcu": olcu("bekleme_ort")}
        m = rastgele(karar=ADET, amac=amac, olculer=[olcu("kaynak_adedi", kaynak="K")])
        once = deepcopy(m)
        x = motor.sonuc(m)
        self.assertEqual(m, once)
        self.assertEqual((x["oneri"], x["neden"], x["fark"]["rakip"], x["fark"]["kesin"], x["iz"]), (2, "secildi", 1, True, None))
        self.assertEqual([s["olculer"][0]["ort"] for s in x["secenekler"]], [1, 2, 3])
        self.assertEqual(x["secenekler"][1]["tekrarlar"][7], motor.kos(m, 1, 7)["olculer"])
        self.assertEqual(motor.sonuc(m | {"karar": None})["neden"], "karar-yok")
        self.assertEqual(motor.sonuc(m | {"amac": None})["neden"], "amac-yok")
        kisit = {"olcu": olcu("kaynak_adedi", kaynak="K"), "sinir": "en_cok", "deger": 0}
        self.assertEqual(motor.sonuc(m | {"kisitlar": [kisit]})["neden"], "uygun-yok")
        x = motor.sonuc(m | {"kisitlar": [kisit | {"deger": 1}]})
        self.assertEqual((x["oneri"], x["neden"], x["fark"]), (0, "secildi", None))

    def test_belirli(self):
        # Üç iş aynı anda gelir. Tek birimde beklemeler 0, 4, 8; iki birimde 0, 0, 4.
        m = model([("T", 0, [4])] * 3, karar=ADET, amac={"yon": "kucult", "olcu": olcu("bekleme_ort")},
                  kisitlar=[{"olcu": olcu("bekleme_en_uzun"), "sinir": "en_cok", "deger": 4}])
        x = motor.sonuc(m)
        self.assertEqual([s["kisitlar"][0] for s in x["secenekler"]], ["saglamaz", "saglar", "saglar"])
        self.assertEqual((x["belirli"], x["oneri"], x["fark"]), (True, 2, dict(rakip=1, ort=4 / 3, aralik=None, kesin=True)))
        self.assertEqual(len(motor.sonuc(m | {"karar": None})["iz"]), 3)

    def test_hiz(self):
        m = model(turler=[tur(gelis=ustel(10), sure=[ustel(7)])], ufuk=1_000_000, tekrar=10)
        t = perf_counter()
        x = motor.kos(m)
        self.assertGreater(x["sayim"]["gelen"], 99_000)
        self.assertLess(perf_counter() - t, 5)


if __name__ == "__main__":
    unittest.main()

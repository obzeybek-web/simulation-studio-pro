"""atolye: bağımsız dakika sayımı (300 dünya), tanık (100 dünya), kur, km, kestir, öner."""
import copy
from pathlib import Path
import random
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import atolye
import atolye_vaka as vaka


def dk_benzet(m, s, kalanlar, sonraki):
    son, arac, sec = m["son"], m["arac"], m["secenekler"][s]
    n_arac, n_yer = len(arac), len(sec)
    calisan, kuyruk, isler = [[] for _ in range(n_yer)], [[] for _ in range(n_yer)], []
    serviste, bi, ariza = [False] * n_arac, [0] * n_arac, [None] * n_arac
    for v, a in enumerate(arac):
        is_ = a["is"]
        if is_ is None:
            serviste[v] = True
            d, y, su = sonraki(v)
            ariza[v] = (d, y, su)
        elif is_["giris"] is None:
            calisan[is_["yer"]].append((v, None, 0, kalanlar[v]))
            isler.append((v, is_["yer"], None, 0, kalanlar[v]))
        else:
            kuyruk[is_["yer"]].append((is_["giris"], v, kalanlar[v]))
    for t in range(son):
        biten = []
        for y in range(n_yer):
            kalan_c = []
            for c in calisan[y]:
                (biten.append(c[0]) if c[3] == t else kalan_c.append(c))
            calisan[y] = kalan_c
        for v in sorted(biten):
            serviste[v] = True
            d, y, su = sonraki(v)
            ariza[v] = (t + d, y, su)
        for v in range(n_arac):
            b = arac[v]["bakim"]
            if serviste[v] and bi[v] < len(b) and b[bi[v]][0] <= t:
                _, su, y = b[bi[v]]
                bi[v] += 1
                serviste[v], ariza[v] = False, None
                kuyruk[y].append((t, v, su))
        for v in range(n_arac):
            if serviste[v] and ariza[v] is not None and ariza[v][0] == t:
                _, y, su = ariza[v]
                serviste[v], ariza[v] = False, None
                kuyruk[y].append((t, v, su))
        for y in range(n_yer):
            if kuyruk[y] and any(a <= t < b for a, b in sec[y]["acik"]):
                kuyruk[y].sort()
                while kuyruk[y] and len(calisan[y]) < sec[y]["adet"]:
                    g, v, su = kuyruk[y].pop(0)
                    calisan[y].append((v, g, t, t + su))
                    isler.append((v, y, g, t, t + su))
    for y, q in enumerate(kuyruk):
        for g, v, _ in q:
            isler.append((v, y, g, None, None))
    return isler


def dk_aksama(m, isler):
    tur_a = [a["tur"] for a in m["arac"]]
    filo = [tur_a.count(i) for i in range(len(m["turler"]))]
    sonuc = set()
    for tur, liste in enumerate(m["gerek"]):
        for an, req in liste:
            mesgul = sum(1 for v, _, g, _, bi in isler if tur_a[v] == tur and (0 if g is None else g) <= an and (bi is None or an < bi))
            if filo[tur] - mesgul < req:
                sonuc.add((an // 1440 - m["kay"] + 1, tur))
    return sonuc


def kucuk_dunya(tohum):
    r = random.Random(tohum)
    n_yer, n_arac, son = r.choice((1, 2)), r.randint(2, 5), 120
    sec = []
    for _ in range(n_yer):
        a1 = r.randint(0, 15)
        b1 = a1 + r.randint(15, 35)
        a2 = r.randint(60, 80)
        acik = [[0, son]] if r.random() < 0.35 else [[a1, b1], [a2, min(son, a2 + r.randint(15, 40))]]
        sec.append({"adet": r.choice((1, 2)), "acik": acik})
    arac, kalanlar = [], {}
    for v in range(n_arac):
        bakim = []
        if r.random() < 0.6:
            t1, su1 = r.randint(0, 40), r.randint(5, 25)
            bakim.append([t1, su1, r.randrange(n_yer)])
            t2 = t1 + su1 + r.randint(0, 20)
            if r.random() < 0.4 and t2 < son:
                bakim.append([t2, r.randint(5, 20), r.randrange(n_yer)])
        d = r.randrange(4)
        is_ = None if d < 2 else ({"yer": r.randrange(n_yer), "giris": None, "gecen": 10, "kalan": None} if d == 2 else {"yer": r.randrange(n_yer), "giris": -r.randint(1, 20), "gecen": None, "kalan": None})
        if is_ is not None:
            kalanlar[v] = r.randint(1, 45)
        arac.append({"ad": f"A{v}", "tur": v % 2, "bakim": bakim, "is": is_})
    gerek = [[[t, r.randint(1, 3)] for t in sorted(r.sample(range(son), 5))] for _ in range(2)]
    m = {"sema": "atolye-1", "gun": 1, "kay": 0, "son": son, "turler": ["T0", "T1"], "yerler": [f"Y{y}" for y in range(n_yer)],
         "arac": arac, "secenekler": [sec], "gerek": gerek, "maruz": [1000, 1000], "ariza": [[1] * n_yer, [1] * n_yer], "sure": [[[10, 1]] for _ in range(n_yer)]}
    return m, kalanlar


def sabit_sonraki(tohum, n_arac, n_yer):
    qs = [random.Random(f"d|{tohum}|{v}") for v in range(n_arac)]
    return lambda v: (qs[v].randint(1, 45), qs[v].randrange(n_yer), qs[v].randint(5, 30))


class AtolyeTest(unittest.TestCase):
    def test_kur_km_kalan_elle(self):
        kesim = vaka.an(2026, 4, 1)
        filo = [{"arac": f"A{i}", "tur": "T1", "bas": vaka.an(2026, 1, 1), "son": None} for i in range(1, 6)]
        ariza = [{"arac": f"A{i % 5 + 1}", "ariza": vaka.an(2026, 1, 2, 8) + i * 8 * 1440, "giris": vaka.an(2026, 1, 2, 9) + i * 8 * 1440,
                  "donus": vaka.an(2026, 1, 2, 12) + i * 8 * 1440, "yer": "Y1"} for i in range(10)]
        ariza.append({"arac": "A1", "ariza": kesim - 100, "giris": kesim - 40, "donus": None, "yer": "Y1"})
        bakim = [
            {"arac": "A2", "giris": vaka.an(2026, 2, 1), "sure": 300, "yer": "Y1"},
            {"arac": "A1", "giris": ariza[0]["ariza"] + 180, "sure": 180, "yer": "Y1"},
            {"arac": "A3", "giris": kesim + 60, "sure": 500, "yer": "Y1"},
            {"arac": "A4", "giris": kesim - 50, "sure": 200, "yer": "Y1"},
        ]
        veri = {"plan": [{"an": kesim + 480, "sure": 120, "tur": "T1", "adet": 4}], "filo": filo, "bakim": bakim, "ariza": ariza,
                "yer": [{"secenek": 1, "yer": "Y1", "adet": 1, "ac": 0, "kapa": 0, "gunler": frozenset(range(7))}], "kayit": []}
        m = atolye.kur(veri, kesim, (2026, 4))
        self.assertEqual(m["maruz"], [5 * 90 * 1440 - (2400 + 100 + 300 + 120 + 50)])
        self.assertEqual((m["ariza"], m["sure"][0][-1], len(m["sure"][0])), ([[11]], [40, 0], 11))
        self.assertEqual((m["arac"][0]["is"]["gecen"], m["arac"][2]["bakim"], m["arac"][3]["is"]["kalan"]), (40, [[60, 500, 0]], 150))
        d, b = atolye.km([[10, 1], [10, 0], [20, 1], [30, 0]])
        self.assertEqual(d, [10, 20, 30])
        self.assertEqual([round(x, 6) for x in b], [0.25, 0.625, 1.0])
        self.assertEqual((atolye.kalan([d, b], 10, 0.4), atolye.kalan([d, b], 35, 0.1)), (10, 10))

    def test_300_dunya_ve_100_tanik(self):
        anahtar = lambda x: (x[0], x[1], -10**9 if x[2] is None else x[2], -1 if x[3] is None else x[3])
        for tohum in range(300):
            m, kalanlar = kucuk_dunya(tohum)
            na, ny = len(m["arac"]), len(m["yerler"])
            i1 = atolye.benzet(m, 0, kalanlar, sabit_sonraki(tohum, na, ny))
            i2 = dk_benzet(m, 0, kalanlar, sabit_sonraki(tohum, na, ny))
            self.assertEqual(sorted(i1, key=anahtar), sorted(i2, key=anahtar), tohum)
            self.assertEqual(atolye.aksama(m, i1), dk_aksama(m, i2), tohum)
            if tohum < 100:
                self.assertTrue(atolye.tanik(m, 0, i1), tohum)
        m, _ = kucuk_dunya(0)
        m["arac"] = [{"ad": "A0", "tur": 0, "bakim": [], "is": None}]
        m["secenekler"] = [[{"adet": 1, "acik": [[0, 60]]}]]
        m["son"] = 60
        isler = atolye.benzet(m, 0, {}, lambda v: (5, 0, 10))
        self.assertTrue(atolye.tanik(m, 0, isler))
        bozuk = [(isler[0][0], isler[0][1], isler[0][2], isler[0][3] + 1, isler[0][4] + 1), *isler[1:]]
        with self.assertRaises(ValueError) as h:
            atolye.tanik(m, 0, bozuk)
        self.assertEqual(str(h.exception), atolye.TANIK_HATA)

    def test_kestir_tekrarlanir_ve_ozdes_secenek(self):
        m = atolye.kur(vaka.veri_uret(), vaka.an(2026, 4, 28), (2026, 5))
        r1, r2 = atolye.kestir(m), atolye.kestir(m)
        self.assertEqual(r1, r2)
        self.assertEqual((len(r1["kume"][0]), len(r1["toplam"][0])), (40, 1000))
        self.assertEqual(round(sum(r1["p"][0].values()) * 1000), sum(r1["toplam"][0]))
        self.assertEqual(sum(r1["toplam"][0]), round(25 * sum(r1["kume"][0])))
        m2 = copy.deepcopy(m)
        m2["secenekler"] = [m["secenekler"][0], copy.deepcopy(m["secenekler"][0])]
        ro = atolye.kestir(m2)
        self.assertEqual(ro["toplam"][0], ro["toplam"][1])
        self.assertEqual(atolye.oner(ro["kume"]), {"no": 1, "rakip": 2, "fark": 0.0, "aralik": [0.0, 0.0], "kesin": False})


if __name__ == "__main__":
    unittest.main()

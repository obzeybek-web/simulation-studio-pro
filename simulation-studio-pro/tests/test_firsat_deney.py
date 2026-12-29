"""Fırsat deneylerinin elle çözülen küçük örnekleri ve bağımsız dakika sayımıyla karşılaştırması."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import firsat_deney as d
import firsat_vaka as v


def ornekler():
    """Tekrarlanabilir küçük iş listeleri. Çarpanlı sayaçtır, rastgele üreteç kullanılmaz."""
    x = 7
    for n in range(2, 14):
        isler = []
        for _ in range(n):
            x = x * 1103 % 9973
            isler.append((x % 40, 1 + x // 41 % 17))
        yield isler


class Kuyruk(unittest.TestCase):
    def test_elle(self):
        dort = [(0, 10)] * 4  # Tek kaynak: 0+10+20+30. İki kaynak: 0+0+10+10.
        self.assertEqual((sum(d.kuyruk(dort, 1)), sum(d.kuyruk(dort, 2)), sum(d.kuyruk(dort, 4))), (60, 20, 0))
        self.assertEqual(d.kuyruk([(0, 5), (2, 5)], 1, acilis=10), [10, 13])
        # 0'da gelen 10 dk iş başlar. 1'de gelen 8 ve 2'de gelen 1 dk iş bekler. Kısa önce: 1 dk iş 10'da, 8 dk iş 11'de.
        self.assertEqual(d.kuyruk([(0, 10), (1, 8), (2, 1)], 1, kural="kisa"), [0, 10, 8])
        self.assertEqual(d.kuyruk([(0, 10), (1, 8), (2, 1)], 1), [0, 9, 16])

    def test_dakika_sayimi(self):
        for isler in ornekler():
            for k in (1, 2, 3):
                for acilis in (0, 12):
                    self.assertEqual(d.kuyruk(isler, k, acilis), v.dakika_sayimi(isler, k, acilis), (isler, k))

    def test_kisa_kurali_korunumlari(self):
        for isler in ornekler():
            for k in (1, 2):
                w = d.kuyruk(isler, k, 0, "kisa")
                ar = [(a + x, a + x + s) for (a, s), x in zip(isler, w)]
                self.assertGreaterEqual(min(w), 0)
                self.assertLessEqual(d.zirve(ar), k)
                # Bekleyen iş varken boş kaynak kalmaz.
                self.assertAlmostEqual(d.dolu_pay([(a, a + x) for (a, _), x in zip(isler, w)], ar, k), 1.0 if sum(w) else 0.0)

    def test_yay(self):
        self.assertEqual(d.yay([(0, 5), (0, 6), (0, 7), (30, 8)]), [(0, 5), (10, 6), (20, 7), (30, 8)])


class Aralik(unittest.TestCase):
    AR = [(0, 10), (5, 15), (8, 9), (20, 30)]  # Zirve 3 yalnız [8,9).

    def test_elle(self):
        self.assertEqual(d.adimlar(self.AR), [(0, 1), (5, 2), (8, 3), (9, 2), (10, 1), (15, 0), (20, 1), (30, 0)])
        self.assertEqual((d.zirve(self.AR), d.ustunde(self.AR, 0), d.ustunde(self.AR, 1), d.ustunde(self.AR, 2)), (3, 31, 6, 1))
        self.assertEqual((d.en_az(self.AR, 1), d.en_az(self.AR, 2)), (25, 5))
        self.assertEqual([d.karsilanmayan(self.AR, k) for k in (0, 1, 2, 3)], [4, 2, 1, 0])
        self.assertAlmostEqual(d.dolu_pay([(4, 12)], self.AR, 2), 5 / 8)

    def test_dakika_sayimi(self):
        for isler in ornekler():
            ar = [(a, a + s) for a, s in isler]
            say = [sum(a <= t < z for a, z in ar) for t in range(70)]
            for k in (0, 1, 2):
                self.assertEqual(d.ustunde(ar, k), sum(max(0, n - k) for n in say))
            self.assertEqual((d.zirve(ar), d.en_az(ar, 2)), (max(say), sum(n >= 2 for n in say)))


class Digerleri(unittest.TestCase):
    def test_birikim(self):
        # 10 kapasite: 15 → 5 kalır, 15 → 10 kalır, 0 → 0, 5 → 5 boş.
        self.assertEqual(d.birikim([15, 15, 0, 5], 10), dict(birikimli=2, en=10, son=0, bos=5 / 40))

    def test_stok_izi(self):
        # İlk 5, her gün 5 çıkar, 1. günde 10 girer: 0, 5, 0. Giriş bir gün gecikirse 0, -5, 0. Bir gün erken gelirse 10, 5, 0.
        h = {0: (0, 5), 1: (10, 5), 2: (0, 5)}
        self.assertEqual([d.stok_izi(5, h, 3, k) for k in (0, 1, -1)], [[0, 5, 0], [0, -5, 0], [10, 5, 0]])
        self.assertEqual(d.stok_izi(5, h, 3, 5), [0, -5, -10])  # Ufuk dışına çıkan giriş sayılmaz.
        self.assertEqual(d.stok_izi(5, h, 3, 0, 2.0), [-5, -5, -15])

    def test_sira_iliskisi(self):
        self.assertAlmostEqual(d.sira_iliskisi([1, 2, 3, 4], [10, 20, 30, 90]), 1)
        self.assertAlmostEqual(d.sira_iliskisi([1, 2, 3], [3, 2, 1]), -1)
        self.assertAlmostEqual(d.sira_iliskisi([1, 2, 3, 4], [1, 3, 2, 4]), .8)  # 1 − 6·2/(4·15)
        self.assertIsNone(d.sira_iliskisi([1, 1, 1], [1, 2, 3]))


if __name__ == "__main__":
    unittest.main()

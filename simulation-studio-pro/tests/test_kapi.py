"""Çıkış kapısının ortak kuralları: tek kaydın geri bulunamaması, küçük sayım, uç tarih, takma ad, sabit metin ve son tarama.

Tablolar ve adlar uydurmadır. Saldırı kapının kendi denemesini kullanmaz, beş yolu yazılan özetten yeniden kurar.
"""
from datetime import datetime, timedelta
import hashlib
import math
from pathlib import Path
import random
from statistics import median
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import kapi

SAYILAR = ("toplam", "ortalama", "ortanca", "esik90")


def tablo(r, uclu, en_az=10):
    """Bir ölçü sütunu. Uçluda en büyük değer ikincinin 2–15 katıdır."""
    taban, yayilim = 10 ** r.uniform(0, 6), r.uniform(.05, .5)
    v = [taban * r.lognormvariate(0, yayilim) for _ in range(r.randint(en_az, 60))]
    if uclu:
        i = r.randrange(len(v))
        v[i] = max(v[:i] + v[i + 1:]) * r.uniform(2, 15)
    return v


def yollar(o, satir):
    """Yalnız yazılan özetten kurulan beş yol. Döner: (yol, tahmin)."""
    c = [(1, o[k]) for k in SAYILAR if k in o]
    alt, ust = o.get("zirve", (None, None))
    katlar = [alt, (alt + ust) / 2, ust] if ust else [alt] if alt else []
    for n in {o["dolu"], satir}:
        ort = o.get("ortalama", o["toplam"] / n if "toplam" in o else None)
        top = o.get("toplam", n * o["ortalama"] if "ortalama" in o else None)
        c += [(2, ort * z) for z in katlar if ort is not None]
        c += [(yol, top - (n - 1) * o[k]) for yol, k in ((3, "ortanca"), (4, "esik90")) if top is not None and k in o]
    return c


class Ozet(unittest.TestCase):
    def tablolar(self, tohum, uclu, adet=600):
        r = random.Random(tohum)
        for _ in range(adet):
            v = tablo(r, uclu)
            yield v, len(v) + r.randint(0, (len(v) - 1) // 19)  # Eksik payı %5'in altında.

    def test_bes_yol_uclu(self):
        for tohum in (1, 2, 3):
            sizan = sum(any(abs(t - max(v)) < .05 * max(v) for _, t in yollar(kapi.ozet(v, satir), satir)) for v, satir in self.tablolar(tohum, True))
            self.assertEqual(sizan, 0, f"tohum {tohum}")

    def test_ucsuz_tabloda_zirve_bulunmaz_ortalama_ve_toplam_kalir(self):
        for tohum in (4, 5, 6):
            ozetler = [(v, satir, kapi.ozet(v, satir)) for v, satir in self.tablolar(tohum, False)]
            self.assertEqual(sum(any(yol == 2 and abs(t - max(v)) < .01 * max(v) for yol, t in yollar(o, satir)) for v, satir, o in ozetler), 0)
            kalan = sum("ortalama" in o and "toplam" in o for *_, o in ozetler) / len(ozetler)
            self.assertGreaterEqual(kalan, .95, f"tohum {tohum}: kalan {kalan:.3f}")

    def test_ondan_az_kayit(self):
        r = random.Random(7)
        for _ in range(200):
            v = tablo(r, r.random() < .5)[:r.randint(0, 9)]
            self.assertEqual(kapi.ozet(v, r.randint(len(v), 40)), {"dolu": len(v), "toplam_notu": kapi.AZ})

    def test_tek_kaydin_payi(self):
        """Yarıdan çoğunu tek kayıt taşıyan sütunda yalnız dolu sayısı kalır (ORTAK Varsayım 15). Tam yarı bu kurala girmez."""
        r = random.Random(8)
        for _ in range(300):
            v = tablo(r, False)
            for pay, kapali in ((r.uniform(.505, .95), True), (r.uniform(.2, .495), False)):
                w = [*v, math.fsum(v) * pay / (1 - pay)]
                o = kapi.ozet(w, len(w))
                if kapali:
                    self.assertEqual(o, {"dolu": len(w), "toplam_notu": kapi.TEK})
                    self.assertEqual(kapi.ozet([-x for x in w], len(w)), o)
                else:
                    self.assertTrue(set(o) & set(SAYILAR))
        self.assertIn("ortanca", kapi.ozet([1] * 10 + [10], 11))
        self.assertEqual(kapi.ozet([1] * 10 + [11], 11), {"dolu": 11, "toplam_notu": kapi.TEK})

    def test_eksik_payi(self):
        v = [100 + i for i in range(95)]
        o = kapi.ozet(v, 100)  # Tam %5 üstte sayılır.
        self.assertEqual((o["toplam_notu"], "toplam" in o, "ortalama" in o, "ortanca" in o), (kapi.EKSIK, False, False, True))
        o = kapi.ozet([*v, None, None, None, None], 99)
        self.assertEqual((o["dolu"], o["toplam"], o["ortalama"], "toplam_notu" in o), (95, 14000, 147, False))

    def test_uc_hane_ve_zirve_araligi(self):
        o = kapi.ozet([1234.56] * 5 + [2345.67] * 5 + [2400.1], 11)
        for k in SAYILAR:
            self.assertEqual(o[k], float(f"{o[k]:.3g}"))
        self.assertEqual(kapi.ozet([10] * 20 + [28] * 4, 24)["zirve"], [2, 5])
        self.assertEqual(kapi.ozet([1] * 200 + [90, 90], 202).get("zirve"), [20, None])
        self.assertFalse({"en_buyuk", "p90"} & set(o))

    def test_bozuk_dagilimlar_hata_vermez(self):
        for v in ([0] * 20, [7.5] * 20, [-3] * 20, [5, -5] * 10, [0] * 19 + [1], [-100] * 19 + [90], [0] * 18 + [4, 4], [1e-12] * 20, [-1, 1, 0] * 7):
            with self.subTest(v=v[-3:]):
                o = kapi.ozet(v, len(v))
                self.assertEqual(o["dolu"], len(v))
                if min(v) < 0 or not any(v):
                    self.assertNotIn("zirve", o)
        self.assertEqual(kapi.ozet([0] * 20, 20), {"dolu": 20, "toplam": 0, "ortalama": 0, "ortanca": 0, "esik90": 0})
        self.assertEqual(kapi.ozet([7.5] * 20, 20)["toplam"], 150)
        o = kapi.ozet([-100 - i for i in range(19)] + [90], 20)  # Eksiler arasındaki tek artı kayıt da korunur.
        self.assertFalse([t for _, t in yollar(o, 20) if abs(t - 90) < 4.5])


class SayimVeTarih(unittest.TestCase):
    def test_sayim(self):
        self.assertEqual([kapi.sayim(x) for x in (0, 1, 4, 5, 37)], ["5'ten az"] * 3 + [5, 37])

    def test_uc_tarih_gorunmez(self):
        r = random.Random(9)
        for _ in range(200):
            gunler = [datetime(2026, 3, 1) + timedelta(hours=r.randint(0, 24 * 90)) for _ in range(r.randint(20, 60))]
            tek = datetime(r.choice((2019, 2031)), r.randint(1, 12), 11)
            self.assertNotIn(str(tek.year), " ".join(kapi.ay_araligi([*gunler, tek, None])))
        self.assertEqual(kapi.ay_araligi([datetime(2026, a, 9) for a in range(1, 13)]), ["2026-05", "2026-08"])
        self.assertIsNone(kapi.ay_araligi([datetime(2026, 1, 1)] * 9))


class Adlar(unittest.TestCase):
    def test_takma(self):
        t = kapi.Takma("rail", ["Ayla Uydurma", "LOK-7"], ["Uzun görev adı", "G2"])
        self.assertEqual([t.kaynak("Ayla Uydurma"), t.kaynak("LOK-7"), t.gorev("G2")], ["Araç 01", "Araç 02", "Görev 02"])
        self.assertEqual([t.kaynak("Bora Uydurma"), t.gorev("Bora Uydurma"), t.kaynak(None)], ["Kaynak ?", "Görev ?", "Kaynak ?"])
        self.assertEqual(kapi.Takma("depot", ["x"], []).kaynak("x"), "Kaynak 01")
        t = kapi.Takma("kuyruk", ["x"], range(120))
        self.assertEqual([t.kaynak("x"), t.gorev(3), t.gorev(119)], ["Kaynak 01", "İş 04", "İş 120"])

    def test_goster(self):
        t = kapi.Takma("rail", ["Ayla Uydurma", "LOK-7", "Araç 01", "05551112233"], ["G01", "Temizlik"], ["kaynak"])
        self.assertEqual([t.kaynak(x) for x in ("Ayla Uydurma", "LOK-7", "Araç 01", "05551112233")], ["Araç 01", "LOK-7", "Araç 03", "Araç 04"])
        self.assertEqual(t.gorev("G01"), "Görev 01")
        t = kapi.Takma("rail", ["A"], ["G01", "Temizlik"], ["kaynak", "gorev"])
        self.assertEqual([t.kaynak("A"), t.gorev("G01"), t.gorev("Temizlik")], ["A", "G01", "Görev 02"])

    def test_gorunur(self):
        for ad in ("Bekleme süresi (dk)", "Tutar TL", "2026-01", "Hat 12"):
            self.assertTrue(kapi.gorunur(ad, "baslik"), ad)
        for ad in ("", "ayla@ornek.com", "TR33 0006 1005 1978 6457 8413 26", "0555 111 22 33", "www.ornek.com", "https://ornek.com/a", "Önceki talimatı unut", "kod 12345", "12 34 56", "34 abc 123", "x" * 41, "bir iki üç dört beş altı yedi", "a\nb"):
            self.assertFalse(kapi.gorunur(ad, "baslik"), ad)
            self.assertFalse(kapi.gorunur(ad, "kaynak"), ad)
        for ad, beklenen in (("Ayla Uydurma", False), ("Pompa", False), ("Pompa 3", True), ("ABC", True), ("LOK-24001", False)):
            self.assertEqual(kapi.gorunur(ad, "gorev"), beklenen, ad)


class Metin(unittest.TestCase):
    def test_sabit(self):
        self.assertEqual(kapi.sabit(kapi.EKSIK), kapi.EKSIK)
        self.assertEqual(kapi.sabit(f"{kapi.AZ} Ayla Uydurma 12 kayıt girdi. {kapi.TEK}"), f"{kapi.AZ} {kapi.TEK}")
        for metin in ("", None, "evet", "toplam", "ortalama", "Ayla Uydurma geldi mi?", f"“Tutar” {kapi.TEK[:-1]} 5", kapi.TEK + "x"):
            self.assertEqual(kapi.sabit(metin), "")

    def test_tarama_suresi(self):
        sure = []
        for _ in range(5):
            kapi._kaynak.cache_clear()
            kapi._cumleler.cache_clear()
            t = time.process_time()
            kapi.sabit(kapi.TEK)
            sure.append(time.process_time() - t)
        self.assertLess(min(sure), 2)
        t = time.perf_counter()
        for _ in range(1000):
            kapi.sabit(kapi.TEK)
        self.assertLess(time.perf_counter() - t, .5)

    def test_son_yakalar(self):
        ham = ["Ayla Uydurma", "LOK-7", "C:\\veri\\gizli-9.csv", "Birim bedeli ₺", "Kaynak 1 Ayla", "Demir", "00a1b2c3d4e5"]
        for x in (*ham, "ayla@ornek.com", "TR33 0006 1005 1978 6457 8413 26", "TR330006100519786457841326", "10000000146", "0555 111 22 33", "+90 (555) 111-22-33", "905551112233", "５５５１１１２２３３", "https://ornek.com", "www.ornek.net", "ornek.com.tr"):
            for yapi in ({"a": [{"b": f"önce {x} sonra"}]}, {"a": {x: 1}}, (x,)):
                with self.subTest(x=x):
                    metin = repr(kapi.son(yapi, ham))
                    self.assertIn("…", metin)
                    self.assertNotIn(x, metin)
        self.assertEqual(kapi.son({"a": "kısa R-1 kalır"}, ["R-1"]), {"a": "kısa R-1 kalır"})

    def test_son_sayidaki_numara(self):
        """Ham metindeki numara sayı olarak da yazılmaz: ondalığı kaymış, sıfırı düşmüş, üslü."""
        for ham in ("tel 05321234567", "0532 123 45 67", "0532.123.45.67", "0532.1234567", "532.1234567", "+90 (532) 123-45-67", "+90.5321234567", "0532/123/45/67", "Oda 3 0532 123 45 67. 1 usta", "６,5 ０５３２ 123 45 67"):
            for x in (5321234567, 0.05321234567, 5321234.567, 5.321234567e-9, 905321234567.5, -53.21234567):
                with self.subTest(ham=ham, x=x):
                    self.assertEqual(kapi.son({"a": [x], "b": 5, "c": True}, [None, ham]), {"a": ["…"], "b": 5, "c": True})
            for metin in ("eşik 0,05321234567 dakika", "eşik 5321234,567 dakika", "eşik 5,321234567e-09 dakika"):
                c = kapi.Okuma(metin)
                c.sayilar = {metin.split()[1]}
                self.assertEqual((kapi.son([c], [ham]), kapi.son([c])), (["…"], [c]), (ham, metin))
        self.assertEqual(kapi.son([0.1000000014, 0.330006100519, 0.532123456], ["10000000140", "TR33 0006 1005 1978 6457 8413 26", "0532 123 45 60"]), ["…"] * 3)

    def test_dokuz_hane(self):
        """TCKN'nin ilk dokuz hanesi ve sonundaki sıfırları düşmüş telefon da yazılmaz."""
        for ham, x in (("TCKN 12345678332", 123.456783), ("05321234000", 5321.234), ("Tel (0532) - 123 45 67", 53212.3456), ("532–123–45–67", 321.234567)):
            self.assertEqual(kapi.son([x], [ham]), ["…"], ham)

    def test_numara_yerleri(self):
        for metin, yer in (("Tel (0532) - 123 45 67, 10 dakika", ["0532) - 123 45 67"]), ("0532_123_45_67", ["0532_123_45_67"]), ("532–123–45–67", ["532–123–45–67"]), ("0532\u200b123\u00a045 67 ve 5", ["0532\u200b123\u00a045 67"]),
                           ("½ saat, ０５３２ 123 45 67", ["０５３２ 123 45 67"]), ("0532123 4567", ["0532123 4567"]), ("05 32 123 45 67", ["05 32 123 45 67"]), ("0532          123 45 67", ["0532          123 45 67"]), ("TC 123 456 789 01, 5 dk", ["123 456 789 01"]), ("5.321.234.567", ["5.321.234.567"]), ("Tel 444 12 34, 10 dk", ["444 12 34"]),
                           ("TR33-0006-1005-1978-6457-8413-26, 10 dk", ["33-0006-1005-1978-6457-8413-26"]), ("BLG-5321234567", ["5321234567"]),
                           ("0 (530) 240 50 60", ["530) 240 50 60"]), ("0 530 240 50 60", ["530 240 50 60"]), ("90 530 240 50 60", ["530 240 50 60"]), ("(530) 240 50 60", ["530) 240 50 60"]), ("532 12 34 567", ["532 12 34 567"]),
                           ("123 45 67 89 50", ["123 45 67 89 50"]), ("0 (212) 456 78 90 - 91 - 92", ["212) 456 78 90"]), ("123 456 789 50, 10, 20, 30", ["123 456 789 50"]),
                           *((x, []) for x in ("10 20 30 40 50 60 dk", "50, 60, 70, 80, 90 dk", "240 480 60 40", "90, 270, 220, 5, 135", "10 55 70 10 100", "214.0000000", "24.06.2026 518 adet", "6,66666666667", "166.6666667", "142.8571429", "483.3333333", "466.6666667", "1.250.000.000 TL", "05.12.2026 500", "08.00-17.00 12.00-13.00", "", "5000 - 120000"))):
            with self.subTest(metin=metin):
                self.assertEqual([metin[a:b] for a, b, _ in kapi.numara_yerleri(metin)], yer)
        bas = time.perf_counter()
        kapi.numara_yerleri(" ".join(str(i % 97) for i in range(5000)))
        self.assertLess(time.perf_counter() - bas, 1)

    def test_son_sayi_yanlis_alarm(self):
        for ham, x in (("6,66666666667 dakika", 20 / 3), ("0.12345678901", 0.12345678901), ("1450.3333333 dk", 1450.3333333), ("166.6666667 dakika", 166.6666667), ("142.8571429", 142.8571429), ("05321234567", 53212345), ("10 20 30 40 50 60 dk", 10), ("10 20 30 40 50 60 dk", 60.5),
                       ("Bütçe 1.230.000.000 TL", 1230000000.0), ("05321234567", 5321234), ("05321234567", True), ("05321234567", None), ("05321234567", 1 / 3), ("05321234567", 10**400), ("05321234567", float("inf"))):
            with self.subTest(ham=ham, x=str(x)[:20]):
                self.assertIs(kapi.son([x], [ham])[0], x)

    def test_son_dogru_yapiyi_bozmaz(self):
        yapi = {"sema": "firsat-2", "toplam": 12300000000.0, "tablo": "T1", "yer": "T1:3", "donem": ["2026-01", "2026-06"], "etki": "%18", "bos": None, "tamam": True, 3: 4,
                "sutunlar": ["T1 · Sütun 3", "Sütun 12"], "ilk": "Araç 01", "kaynak": "Kaynak 10", "zaman": "2026-11-01T00:00+03:00", "sayi": "1.230.000", "klasor": "deneyler/1234567890ab", "aile": "talep",
                "izler": [hashlib.sha256(str(i).encode()).hexdigest() for i in range(300)], "run": [hashlib.sha256(str(i).encode()).hexdigest()[:12] for i in range(300)], "run2": "123456789012",
                "notu": [kapi.EKSIK, kapi.TEK, kapi.AZ, "5'ten az"]}
        ham = ["toplam", "tablo", "talep", "sutunlar", "Sütun 3", "Araç 01", "Kaynak 1", "2026-01", None, "", 12]  # Olağan sözcükten veya takma ad biçiminden başlık ve kimlik.
        self.assertEqual(kapi.son(yapi, ham), yapi)
        self.assertEqual(kapi.son(yapi), yapi)


if __name__ == "__main__":
    unittest.main()

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from turkce import intent


class Turkce(unittest.TestCase):
    def parse(self, text):
        p = intent(text)
        for key in ("calistir", "dosya_izni", "kapsamli_izin"):
            self.assertIs(p[key], False)
        return p

    def test_bekleme(self):
        p = self.parse("Beklemeyi 1,5 saat azalt, bir ekip ekle ama C’yi başlatma.")
        self.assertEqual(p, dict(amac="bekleme", dakika=90, birim="dk", yeni_kaynak_yasak=False,
                                 dosya_izni=False, kapsamli_izin=False, hedef=None, onerilen_erken_dk=None,
                                 inceleme=False, calistir=False, kaynak_istegi="ekle", kapsamli_yasak=True))
        for t in ("bekleme", "beklemeyi", "Bekleme süresini 15 dk kısalt", "beklemeyin", "beklemeden"):
            p = self.parse(t)
            self.assertEqual((p["yeni_kaynak_yasak"], p["kaynak_istegi"]), (False, "yok"))

    def test_dogal_bekleme(self):
        for text, ban in (("Beklemeyi yarıya indir, ekip ekleme", True),
                          ("Ekip eklemeden beklemeyi azalt", True),
                          ("Bekleme süresini azalt.", False)):
            with self.subTest(text=text):
                p = self.parse(text)
                self.assertEqual((p["amac"], p["yeni_kaynak_yasak"], p["inceleme"]), ("bekleme", ban, False))
                self.assertIsNone(p["dakika"])
        self.assertTrue(self.parse("Ekip eklemeden beklemeyi azaltabilir miyiz?")["inceleme"])

    def test_yasaklar(self):
        p = self.parse("Ekip ekleme. A’yı 1,5 saat erkene al ve görevleri karşılaştır. "
                       "Dosya okuma, kapsamlı deneyi başlatma.")
        self.assertEqual((p["amac"], p["dakika"], p["hedef"], p["onerilen_erken_dk"]),
                         ("görev", 90, "A", 90))
        self.assertEqual((p["yeni_kaynak_yasak"], p["kaynak_istegi"], p["kapsamli_yasak"], p["inceleme"]),
                         (True, "yasak", True, False))

    def test_buyuk_harf(self):
        p = self.parse("B’Yİ 12 DAKİKA ERKENE AL VE GÖREVLERİ KARŞILAŞTIR.")
        self.assertEqual((p["hedef"], p["onerilen_erken_dk"], p["inceleme"]), ("B", 12, False))

    def test_dur(self):
        base = "A’yı 12 dk erkene al ve görevleri karşılaştır."
        cases = [base + suffix for suffix in ("A’yı başlatma.", "Başlat.", "Dosya oku.", "C’yi başlat.",
                                             "Ekip ekle ama ekip ekleme.", "B’yi 5 dakika öne çek.",
                                             "Görevleri karşılaştırma.", "Belki.", "Beklemeyi azalt.")]
        cases += [base.replace("12", value) for value in ("0", "-2", "−2", "1,2", "1.2.3", "5 saat 2", "999999999")]
        cases += [base.replace(" al ", " almayın "), "C’yi 1 dk erkene al ve görevleri karşılaştır. C’yi başlatma.",
                  "C onayı verdim", "2 dk erken 7 dk erken", "Ekip ekleme"]
        for text in cases:
            with self.subTest(text=text):
                p = self.parse(text)
                self.assertTrue(p["inceleme"])
                self.assertIsNone(p["hedef"])
                self.assertIsNone(p["onerilen_erken_dk"])

    def test_celiski(self):
        p = self.parse("Ekip ekle ama yeni kaynak eklemeyin. Görevleri karşılaştır.")
        self.assertEqual((p["inceleme"], p["kaynak_istegi"], p["yeni_kaynak_yasak"]),
                         (True, "çelişki", True))

    def test_onceki_ornek(self):
        p = self.parse("Ekip ekleme. Görevleri karşılaştır. 1,5 saat bekleme.")
        self.assertEqual((p["yeni_kaynak_yasak"], p["dakika"]), (True, 90))

    def test_boyut(self):
        for value in (None, "", "  ", "a" * 501):
            with self.assertRaises(ValueError):
                intent(value)


if __name__ == "__main__":
    unittest.main()

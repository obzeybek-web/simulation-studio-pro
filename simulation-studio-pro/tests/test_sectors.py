import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import sectors


# Alan, karar, kanıt, değişen tek girdi, yeni karar
DENEME = [
    (277, "ikame", "hazir_dk", 45, {"yetki": 0}, "bekler"),
    (278, "iş kalır", "yapilan", 2, {"lokomotif": 0}, "tam"),
    (280, "bloke", "bekleme_dk", 2, {"bosalma_dk": 4}, "açık"),
    (281, "geç", "toplam_dk", 25, {"transfer_dk": 9}, "zamanında"),
    (282, "sarktı", "etki_gun", 2, {"ara_gun": 3}, "korundu"),
    (283, "eksik kayıt", "karsilanmayan", 6, {"kayit_adet": 6}, "tam kayıt"),
    (284, "taşar", "kapi_dk", 16, {"kapi_kuyruk": 2}, "sığar"),
    (285, "açık", "kalan", 8, {"otobus": 0}, "yeterli"),
    (286, "geç", "son_gun", 9, {"vinc_bos_gun": 4}, "zamanında"),
    (287, "açık", "enerji_kwh", -6, {"uretim_kw": 7}, "denge"),
    (288, "kısıt ihlali", "fark_saat", 3, {"diger_saat": 5}, "uyumlu"),
    (289, "B", "sira", "BA", {"oncelik_b": 1}, "A"),
    (290, "eşik üstü", "en_kotu_pb", 100, {"esik_pb": 100}, "eşik içinde"),
    (291, "iptalde gecikir", "iptalli_gun", 11, {"iptal_ek_gun": 2}, "sığar"),
    (292, "aşım", "yuk_p95_ms", 14, {"asim_ms": 14}, "sınır içinde"),
    (293, "başarısız", "maliyet_pb", 7, {"butce_pb": 7}, "başarılı"),
    (294, "tutarsız", "beklenen_m", 12, {"aciklama_m": 12}, "tutarlı"),
    (295, "kare", "kare", 4, {"kor_x": 4}, "doğrusal"),
    (296, "bütçe aşıldı", "iz", [0,3,6,9,12], {"islem_us": 16000}, "bütçe içinde"),
    (297, "inceleme eksik", "frekans", 0, {"uzman": 1}, "alternatif"),
]


class SektorTesti(unittest.TestCase):
    def setUp(self):
        self.veri = json.loads(sectors.ORNEK.read_text(encoding="utf-8"))

    def test_alanlar(self):
        toplu = sectors.calistir([])
        self.assertTrue(toplu["sentetik"])
        self.assertEqual([s["alan"] for s in toplu["alanlar"]], [277, 278, *range(280, 298)])
        for j, (i, karar, anahtar, sonuc, fark, yeni) in enumerate(DENEME):
            with self.subTest(alan=i):
                s = toplu["alanlar"][j]
                self.assertEqual(sectors.calistir(["--alan", str(i)])["alanlar"], [s])
                self.assertEqual(s["karar"], karar)
                self.assertEqual(s["kanit"][anahtar], sonuc)
                veri = self.veri[str(i)]
                self.assertEqual(sectors.hesapla(i, veri | fark)["karar"], yeni)
                with self.assertRaises(ValueError):
                    sectors.hesapla(DENEME[j-1][0], veri)

    def test_ret(self):
        for alan, degisim in [
            (280, dict(kapasite=1)), (284, dict(pencere_bas_dk=16)),
            (287, dict(sure_saat=False)), (287, dict(uretim_kw=-1)),
            (288, dict(yetki=2)), (289, dict(kimlik=1)), (290, dict(kesim_yili=2024)),
            (291, dict(takvim_onay=0)), (292, dict(yuk_ms=[])), (293, dict(hata_adet=[0])),
            (296, dict(adim_sayisi=1001)), (297, dict(olay=101)),
        ]:
            with self.subTest(alan=alan), self.assertRaises(ValueError):
                sectors.hesapla(alan, self.veri[str(alan)] | degisim)
        enerji = self.veri["287"]
        enerji["uretim_kwh"] = enerji.pop("uretim_kw")
        with self.assertRaises(ValueError):
            sectors.hesapla(287, enerji)
        with self.assertRaises(ValueError):
            sectors.hesapla(279, {})

    def test_ek_kontroller(self):
        def dene(i, **fark):
            return sectors.hesapla(i, self.veri[str(i)] | fark)
        self.assertEqual(dene(277, kalkis_dk=45, uygun=0)["karar"], "ikame")
        self.assertEqual(dene(283)["kanit"]["kalan"], 2)
        self.assertEqual(dene(284, vinc_adet=0)["karar"], "kaynak yok")
        self.assertEqual(dene(292, yuk_ms=list(range(1, 21)))["kanit"]["yuk_p95_ms"], 19)
        self.assertEqual(dene(294, aciklama_m=12, temsili=0)["karar"], "tutarsız")
        self.assertEqual(dene(295, kor_x=1, kor_y=1)["karar"], "belirsiz")
        self.assertAlmostEqual(dene(297)["kanit"]["ust95_sifir_olay"], .02951305)
        self.assertEqual(dene(297, uzman=1, alternatif_acik=0)["karar"], "kapalı")


if __name__ == "__main__":
    unittest.main()

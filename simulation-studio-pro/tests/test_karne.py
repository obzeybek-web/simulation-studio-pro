"""karne: zincir doğrulama, bozma tespiti ve gerçekleşen puanlama."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import atolye_vaka as vaka
import karne


def p_ay(gun_say, s1, s2=None):
    satir = lambda d: [d.get(i) for i in range(1, gun_say + 1)]
    return [[satir(s1)]] + ([[satir(s2)]] if s2 is not None else [])


class KarneTest(unittest.TestCase):
    def test_zincir_bozulunca_yakalanir(self):
        for boz in ("rakam", "sil", "yerel", "yarim"):
            with self.subTest(boz=boz), tempfile.TemporaryDirectory() as d, mock.patch.object(karne, "BUGUN", return_value="2026-10-20"):
                kok = Path(d)
                k1 = karne.kaydet(kok, "2026-11", p_ay(30, {1: 0.23}), 1, False, ["TUR_ANA"])
                k2 = karne.kaydet(kok, "2026-12", p_ay(31, {1: 0.5}), 1, True, ["TUR_ANA"])
                ok = karne.dogrula(kok)
                self.assertEqual((len(ok), ok[0]["p"][0][0][0], ok[1]["onceki"]), (2, 0.25, k1["karma"]))
                self.assertEqual(len(json.loads((kok / "kestirim-0001.yerel.json").read_text(encoding="utf-8"))["tuz"]), 32)
                if boz == "rakam":
                    p = kok / "kestirim-0001.json"
                    p.write_text(p.read_text(encoding="utf-8").replace("0.25", "0.26", 1), encoding="utf-8")
                    bek = karne.ZINCIR_HATA
                elif boz == "sil":
                    (kok / "kestirim-0001.json").rename(kok / "baska.txt")
                    bek = karne.ZINCIR_HATA
                elif boz == "yerel":
                    p = kok / "kestirim-0001.yerel.json"
                    p.write_text(p.read_text(encoding="utf-8").replace("TUR_ANA", "TUR_XNA", 1), encoding="utf-8")
                    bek = karne.ZINCIR_HATA
                else:
                    (kok / "kestirim-0003.yerel.json").write_text("{}", encoding="utf-8")
                    bek = karne.YARIM_HATA
                with self.assertRaises(ValueError) as h:
                    karne.dogrula(kok)
                self.assertEqual(str(h.exception), bek)

    def test_puanlama_ve_durumlar(self):
        with tempfile.TemporaryDirectory() as d:
            kok = Path(d)
            for tarih, ay, p in (
                ("2026-10-15", "2026-11", p_ay(30, {1: 0.1})),
                ("2026-10-25", "2026-11", p_ay(30, {1: 0.2, 2: 0.5, 3: 0.6, 4: 0.9}, {1: 0.8, 2: 0.5, 3: 0.6})),
                ("2026-11-01", "2026-11", p_ay(30, {1: 0.1})),
                ("2026-11-20", "2026-12", p_ay(31, {1: 0.1})),
                ("2026-09-20", "2026-10", p_ay(31, {1: 0.1})),
            ):
                with mock.patch.object(karne, "BUGUN", return_value=tarih):
                    karne.kaydet(kok, ay, p, None, False, ["TUR_ANA"])
            kayitlar = karne.dogrula(kok)
            veri = {"kayit": [
                {"gun": vaka.gun(2026, 11, 1), "tur": "TUR_ANA", "istenen": 5, "karsilanan": 5},
                {"gun": vaka.gun(2026, 11, 2), "tur": "TUR_ANA", "istenen": 5, "karsilanan": 4},
                {"gun": vaka.gun(2026, 11, 3), "tur": "TUR_ANA", "istenen": 5, "karsilanan": 5},
                {"gun": vaka.gun(2026, 11, 30), "tur": "TUR_ANA", "istenen": 5, "karsilanan": 5},
            ]}
            son = karne.puanla(kayitlar, veri)
            self.assertEqual([r["durum"] for r in son["kayitlar"]], ["yinelenen", "puanlandi", "gec", "ay-bitmedi", "gerceklesen-yok"])
            r2 = son["kayitlar"][1]
            self.assertEqual((r2["hucre"], r2["puansiz"], r2["hakli"]), (3, 1, 2))
            self.assertAlmostEqual(r2["brier"], (0.04 + 0.25 + 0.36) / 3)
            self.assertEqual(son["dilimler"], [{"hucre": 0, "aksayan": 0}, {"hucre": 1, "aksayan": 0}, {"hucre": 1, "aksayan": 1}, {"hucre": 1, "aksayan": 0}, {"hucre": 0, "aksayan": 0}])
            son2 = karne.puanla(kayitlar, veri, {"2026-11": 2})
            self.assertEqual((son2["kayitlar"][1]["secenek"], son2["kayitlar"][1]["hakli"]), (2, 1))
            with self.assertRaises(ValueError):
                karne.puanla(kayitlar, veri, {"2026-08": 1})
            with self.assertRaises(ValueError):
                karne.puanla(kayitlar, veri, {"2026-11": 3})


if __name__ == "__main__":
    unittest.main()

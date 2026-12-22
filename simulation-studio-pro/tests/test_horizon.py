"""T13a · El hesabı, sınırlar ve komut satırı."""
import io
import json
import subprocess
import sys
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK / "scripts"))
import horizon


def sabit():
    return dict(horizon.oku(), talep=[1]*5, kapasite=[1]*5, azami_acik=[0]*5, butce=[100]*5,
                isletme=30, bakim=0, kesinti=0, isletme_farki=1, tasarruf=30, yatirim=100,
                kalinti=0, gecikme_yil=0)


def cli(*args):
    return subprocess.run([sys.executable, "-B", "-X", "utf8", "scripts/horizon.py", *args],
                          cwd=KOK, capture_output=True, encoding="utf-8", timeout=15)


class Plan(unittest.TestCase):
    def test_el_hesabi(self):
        # Y1 ödemesi t=0, beş veya dört yıl sonu tasarrufu.
        for bp, gecikme, fark, kazanan in [(1000, 0, "13.72", "yatirim-1"),
                                            (2000, 0, "-10.28", "baz"),
                                            (1000, 1, "-13.55", "baz")]:
            with self.subTest(bp=bp, gecikme=gecikme):
                r = horizon.plan(dict(sabit(), iskonto_bp=bp, gecikme_yil=gecikme))
                self.assertEqual(r["secenekler"][2]["net_fark_tl"], fark)
                self.assertEqual(r["en_iyi"], kazanan)
                self.assertTrue(all(s["uygun"] for s in r["secenekler"]))

    def test_takvim(self):
        s = horizon.plan(horizon.oku())["secenekler"][0]
        self.assertEqual([p["bitis"] for p in s["fizik"]], ["2028-01-13", "2028-03-13", "2028-12-13"])
        self.assertEqual([p["gun"] for p in s["yillar"]], [366, 365, 365, 365, 366])
        self.assertEqual(s["yillar"][0]["bitis"], "2028-12-14")
        self.assertEqual(s["yillar"][1]["baslangic"], "2028-12-15")
        self.assertEqual(s["acik"], 9504)
        self.assertEqual(s["kayip_tl"], "9504.00")
        artik = horizon.plan(dict(sabit(), baslangic="2028-02-29"))["secenekler"][0]["yillar"]
        self.assertEqual(artik[1]["baslangic"], "2029-02-28")
        self.assertEqual(artik[4]["baslangic"], "2032-02-29")

    def test_sinirlar_ve_ters_secim(self):
        r = horizon.plan(horizon.oku())
        self.assertEqual([d["en_iyi"] for d in r["duyarlilik"]],
                         ["yatirim-1", "yatirim-1", "yatirim-2", "isletme"])
        baz, isletme, y1, y2, y3, y4, y5 = r["secenekler"]
        self.assertEqual(baz["ihlaller"], ["5. yıl hizmet"])
        self.assertIn("3. yıl hizmet", y3["baglayici"])
        self.assertEqual(y4["ihlaller"], ["4. yıl bütçe"])
        self.assertEqual(y2["net_fark_tl"], "2869.43")
        self.assertEqual(y1["net_fark_tl"], "2906.62")
        self.assertEqual(y5["etkin_yil"], 6)
        self.assertTrue(y5["yarar_ufuk_disinda"])
        self.assertEqual(y5["yillar"][-1]["kalinti_tl"], "0.00")
        self.assertEqual(isletme["yillar"][0]["gunluk_kapasite"], 97)
        self.assertEqual([d["yil_basi_tl"] for d in y2["yillar"]], ["0.00", "5500.00"] + ["0.00"]*3)

    def test_sifir_iskonto_ve_esitlik(self):
        m = dict(sabit(), iskonto_bp=0, kalinti=10, bakim=7, kesinti=3)
        self.assertEqual(horizon.plan(m)["secenekler"][2]["net_fark_tl"], "60.00")
        r = horizon.plan(dict(m, kalinti=0, yatirim=0, tasarruf=0, isletme_farki=0))
        self.assertEqual(len(r["esitler"]), 7)
        self.assertEqual(r["alternatif"], "isletme")

    def test_kurus_alti_fark_esitlik_sayilmaz(self):
        m = dict(sabit(), iskonto_bp=1, yatirim=Decimal("0.05"), tasarruf=Decimal("0.01"))
        r = horizon.plan(m)
        self.assertEqual(r["secenekler"][2]["net_fark_tl"], "0.00")
        self.assertEqual(r["en_iyi"], "baz")
        self.assertEqual(r["esitler"], [])

    def test_olursuz_ve_tek_uygun(self):
        m = dict(sabit(), talep=[1000]*5)
        r = horizon.plan(m)
        self.assertIsNone(r["en_iyi"])
        self.assertIsNone(r["alternatif"])
        self.assertFalse(any(s["uygun"] for s in r["secenekler"]))
        tek = horizon.plan(dict(m, isletme_ek=1000))
        self.assertEqual(tek["en_iyi"], "isletme")
        self.assertIsNone(tek["alternatif"])

    def test_ozet(self):
        m = sabit()
        h = horizon.plan(m)["girdi_sha256"]
        self.assertEqual(horizon.plan(dict(m, yatirim=Decimal("100.00")))["girdi_sha256"], h)
        self.assertNotEqual(horizon.plan(dict(m, fiyat_yili=2026))["girdi_sha256"], h)

    def test_kapali_sema(self):
        m = sabit()
        for k in m:
            eksik = m.copy()
            del eksik[k]
            with self.assertRaises(ValueError):
                horizon.plan(eksik)
        for hata in [[], None, dict(fazla="özel"), dict(para="USD"), dict(birim="araç"),
                     dict(kaynak="gerçek"), dict(talep=[True]*5), dict(kapasite=[1]*4),
                     dict(azami_acik=[-1]*5), dict(butce=[None]*5), dict(gecikme_yil=6),
                     dict(baslangic="2027-02-29"), dict(iskonto_bp=10001), dict(yatirim=False),
                     dict(bakim=10**9+1), dict(kesinti=Decimal("0.001")), dict(tasarruf=31),
                     dict(kalinti=101), dict(bakim=Decimal("Infinity")), dict(kayip_birim=-1)]:
            with self.subTest(hata=hata), self.assertRaises(ValueError):
                horizon.plan(dict(m, **hata) if type(hata) is dict else hata)

    def test_json_sinirlari(self):
        ham = horizon.ORNEK.read_bytes()
        for bozuk in [b" "*(horizon.SINIR+1), b'{"x":0,"x":0}', b"\xff",
                      *(ham.replace(b"9000", s) for s in (b"NaN", b"Infinity", b"-Infinity", b"1e999999"))]:
            with patch.object(Path, "open", return_value=io.BytesIO(bozuk)), self.assertRaises(ValueError):
                horizon.plan(horizon.oku())

    def test_komut(self):
        sonuc = cli("yatirim")
        self.assertEqual(sonuc.returncode, 0, sonuc.stderr)
        self.assertEqual(json.loads(sonuc.stdout), horizon.plan(horizon.oku()))
        self.assertEqual(cli("yatirim", "--dosya", "examples/five.json", "--yerel-izin").stdout, sonuc.stdout)
        for args in [("--dosya", "examples/five.json"), ("--dosya", "gizli.json", "--yerel-izin"),
                     ("--dosya", "examples/queue.json", "--yerel-izin"), ("--gizli",)]:
            ret = cli("yatirim", *args)
            self.assertEqual((ret.returncode, ret.stdout), (2, ""))
            self.assertTrue(ret.stderr)
            self.assertNotIn("gizli", ret.stderr)
            self.assertNotIn("Traceback", ret.stderr)


if __name__ == "__main__":
    unittest.main()

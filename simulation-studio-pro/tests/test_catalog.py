"""T14b · Kapalı kayıt, kaynak doğrulaması ve sınırlı aktarım."""
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK / "scripts"))
import catalog


class Katalog(unittest.TestCase):
    def test_tam_sayim(self):
        sonuc = catalog.katalog()
        self.assertEqual((sonuc["kimlik"], sonuc["surum"], sonuc["sema"], sonuc["birim"]),
                         ("operations.queue", "0.3.0", "queue-1", "dk"))
        self.assertIsNone(sonuc["onceki_surum"])
        aktarim = sonuc["aktarim"]
        self.assertEqual(aktarim["onceden_belirlenen_esik"], 0)
        self.assertEqual(aktarim["ust_sinir"], 0)
        tablo = {(tuple(d["sureler"]), d["kural"]): d for d in aktarim["denemeler"]}
        self.assertEqual(len(tablo), 8)
        self.assertEqual(tablo[((2, 1), "short")]["gozlenen"], [("B", 0, 1), ("A", 1, 3)])
        self.assertEqual(tablo[((2, 1), "fifo")]["gozlenen"], [("A", 0, 2), ("B", 2, 3)])
        self.assertTrue(all(d["gozlenen"] == d["beklenen"] for d in tablo.values()))

    def test_karantina(self):
        kimlik = catalog.KIMLIK.copy()
        for basvuru in [{}, kimlik, None, [], *(dict(kimlik, **{alan: "gizli"})
                          for alan in ("birim", "kimlik", "surum", "sema", "ozel", "kod"))]:
            ret = catalog.basvuru(basvuru)
            self.assertFalse(ret["izin"])
            self.assertEqual(ret["durum"], "karantina")
            self.assertNotIn("gizli", str(ret))

    def test_kaynak_degisti(self):
        for dosya in ("operations.py", "reader.py"):
            with patch.dict(catalog.DOSYALAR, {dosya: "0"*64}), self.assertRaises(ValueError):
                catalog.katalog()

    def test_iz_uyusmazligi(self):
        kuyruk = catalog.bilesen()

        def hatali(m, kural):
            r = kuyruk(m, kural)
            r["trace"][0]["end"] += 1
            return r

        with patch.object(catalog, "bilesen", return_value=hatali), self.assertRaises(ValueError):
            catalog.katalog()

    def test_komut(self):
        def dene(*args):
            return subprocess.run([sys.executable, "-B", "-X", "utf8", "scripts/horizon.py", "katalog", *args],
                                  cwd=KOK, capture_output=True, encoding="utf-8", timeout=15)
        sonuc = dene()
        self.assertEqual(sonuc.returncode, 0, sonuc.stderr)
        self.assertEqual(json.loads(sonuc.stdout)["aktarim"]["durum_sayisi"], 8)
        ret = dene("--dosya", "gizli.json", "--yerel-izin")
        self.assertEqual((ret.returncode, ret.stdout), (2, ""))
        self.assertNotIn("gizli", ret.stderr)
        self.assertNotIn("Traceback", ret.stderr)


if __name__ == "__main__":
    unittest.main()

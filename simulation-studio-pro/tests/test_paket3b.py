"""`paket_3b`: kurulum, denetim ve bozuk parça/GLB hata yolları."""
import json, struct, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts")]
import paket_3b

def sahte_glb(adlar=paket_3b.MODELLER, bin_veri=b"\x00\x00\x00\x00", surum=2, sihir=b"glTF", jtag=b"JSON", btag=b"BIN\x00"):
    j = json.dumps({"nodes": [{"name": a} for a in sorted(adlar)]}).encode()
    j, b = j + b" " * (-len(j) % 4), bin_veri + b"\x00" * (-len(bin_veri) % 4)
    return sihir + struct.pack("<II", surum, 28 + len(j) + len(b)) + struct.pack("<I4s", len(j), jtag) + j + struct.pack("<I4s", len(b), btag) + b

class Paket3B(unittest.TestCase):
    def _hazirla(self, kok, taban=b"/*three*/var THREE={};", cekirdek=b"var SSP3B={yukle(){}};"):
        d = kok / "assets"
        d.mkdir(exist_ok=True)
        for ad, veri in (("three.min.js", taban), ("cekirdek.js", cekirdek), ("modeller.glb", sahte_glb())):
            (d / ad).write_bytes(veri)
        return d

    def test_urun_ve_kur(self):
        sonuc = paket_3b.denetle()
        self.assertTrue(set(sonuc) == {"taban", "cekirdek", "glb", "toplam"} and all(v > 0 for v in sonuc.values()))
        with tempfile.TemporaryDirectory() as td:
            kok = Path(td)
            d = self._hazirla(kok)
            paket_3b.kur(kok)
            ilk, bilgi = (d / "three.min.js").read_bytes(), paket_3b.denetle(kok)
            paket_3b.kur(kok)
            self.assertEqual(((d / "three.min.js").read_bytes(), bilgi["toplam"]), (ilk, len(ilk)))

    def test_glb_ozeti(self):
        """cekirdek.js, sayfadaki modelin tek baytı değişse de kabul etmez; özet dosyayla aynı kalmalı."""
        ham, oz = (ROOT / "assets/modeller.glb").read_bytes(), 0x811C9DC5
        for b in ham:
            oz = ((oz ^ b) * 0x01000193) & 0xFFFFFFFF
        self.assertIn(f"GLB_OZET = [{len(ham)}, 0x{oz:08x}]", (ROOT / "assets/cekirdek.js").read_text(encoding="utf-8"))

    def test_bozuk_paket_ve_glb(self):
        bozuklar = [
            ("isaret_yok", 0, "three.min.js", b"var THREE={};"), ("cift_isaret", 0, "three.min.js", b"a" + paket_3b.ISARET_CEKIRDEK * 2),
            ("taban_bos", 0, "three.min.js", paket_3b.ISARET_CEKIRDEK + b"x" + paket_3b.ISARET_MODELLER + b"y"),
            ("model_yok", 0, "three.min.js", b"a" + paket_3b.ISARET_CEKIRDEK + b"b"), ("cekirdek_fark", 0, "cekirdek.js", b"baska"),
            ("glb_fark", 0, "modeller.glb", sahte_glb(bin_veri=b"\x01\x02\x03\x04")), ("sihir", 1, "modeller.glb", sahte_glb(sihir=b"BAD!")),
            ("surum", 1, "modeller.glb", sahte_glb(surum=1)), ("json_tag", 1, "modeller.glb", sahte_glb(jtag=b"TEXT")),
            ("bin_tag", 1, "modeller.glb", sahte_glb(btag=b"BAD\x00")), ("eksik_model", 1, "modeller.glb", sahte_glb(adlar=paket_3b.MODELLER - {"raf"})),
        ]
        for ad, yeniden, dosya, veri in bozuklar:
            with self.subTest(ad=ad), tempfile.TemporaryDirectory() as td:
                kok = Path(td)
                d = self._hazirla(kok)
                paket_3b.kur(kok)
                (d / dosya).write_bytes(veri)
                if yeniden:
                    paket_3b.kur(kok)
                self.assertRaises(ValueError, paket_3b.denetle, kok)
        with tempfile.TemporaryDirectory() as td:
            self._hazirla(Path(td), cekirdek=b"x" + paket_3b.ISARET_CEKIRDEK)
            self.assertRaises(ValueError, paket_3b.kur, Path(td))

if __name__ == "__main__":
    unittest.main()

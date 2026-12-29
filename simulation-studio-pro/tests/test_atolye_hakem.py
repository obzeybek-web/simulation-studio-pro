"""Hakem tur 1 örneklerinin regresyon testleri. tests/test_atolye_hakem.py olarak ürüne konur."""
import io
import re
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime, time
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import atolye
import atolye_form
import atolye_komut
import atolye_sina
import ic
import karne
import motor
from test_motor import model


class Hakem(unittest.TestCase):
    def test_kalan_esitlik(self):
        k = atolye.km([[1, 1]] * 5 + [[1, 0]] + [[2, 1]] * 10 + [[3, 1]] * 7 + [[4, 1]] * 17)
        self.assertEqual(3, atolye.kalan(k, 1, .5))
        k = atolye.km([[2, 1], [3, 1]])
        self.assertEqual((2, 1), (atolye.sure_cek(k, .5 - 2 ** -41), atolye.kalan(k, 1, .5 - 2 ** -41)))
        self.assertEqual(1, atolye.kalan(k, 1, .5 - 2 ** -53))
        self.assertEqual(2, atolye.kalan(atolye.km([[x, int(x not in {1, 2, 5, 7, 9, 11, 12, 15, 17, 19, 20, 23})] for x in range(1, 26)]), 23, .5))

    def test_hukum_esitlik(self):
        x = [[[v] * 3 for v in (.1, .2, -.3)]] + [[[1] * 3] * 4] * 2
        self.assertEqual("ayirt-edilemedi", atolye_sina.hukum(x))
        self.assertEqual("daha-iyi", atolye_sina.hukum([[[2 ** -40] * 3] * 2] * 3))
        self.assertEqual("daha-iyi", atolye_sina.hukum([[[1] * 3, [-1 + 2 ** -40] * 3]] + [[[10] * 3] * 2] * 2))
        self.assertEqual("daha-iyi", atolye_sina.hukum([[[55] * 3, [-54.9999999999999] * 3]] + [[[100] * 3] * 2] * 2))

    def test_oneri_esitlik(self):
        self.assertEqual(1, atolye.oner([[.28, .08] + [0] * 38, [.36] + [0] * 39])["no"])
        o = atolye.oner([[.32] * 40, [.56] * 39 + [.96]])
        self.assertEqual((.25, 0), (o["fark"], atolye_komut._y2(o["fark"])))

    def test_ham_ad(self):
        self.assertEqual("10000000000000000", atolye_form._ad(1e16, "filo", 1, 2, 1, {}))
        for ham in ("A" * 47 + "\u1100\u1161", " A", ""):
            with self.assertRaisesRegex(ValueError, "FORM-DEGER"):
                atolye_form._ad("A", "filo", 1, 2, 1, {(2, 1): ham})

    def test_kapanisa_tam_yetisen(self):
        for sure, beklenen in ((0.2, 0.1), (0.2000000000001, None)):
            m = model([("T", 0.1, [sure])], kaynaklar=[("K", 1, {"dongu": 0.3, "acik": [[0.1, 0.3]]})], ufuk=0.4, tasma=False)
            self.assertEqual(beklenen, motor.kos(m, iz=True)["iz"][0]["baslangic"])

    def test_yetisir(self):
        for x, beklenen in (((0, 0.300000000000002, 0.3), False), ((0.1, 0.2, 0.3), True), ((0.1 + 0.2, 0.1, 0.4), True), ((3, 4, 7), True), ((3, 5, 7), False)):
            self.assertEqual(beklenen, motor._yetisir(*x), x)

    def test_karne_izi_okunan_bayttan(self):
        with tempfile.TemporaryDirectory(dir=ROOT.parent) as d:
            karne.kaydet(Path(d), "2099-01", [[[0.5] * 31]], None, False, ["T"])
            (Path(d) / "not.txt").write_text("x", encoding="utf-8")
            iz = []
            karne.dogrula(Path(d), iz)
            self.assertEqual(atolye_komut._kayit_izleri(Path(d)), iz)

    def test_gece_yarisina_yuvarlanan_saat(self):
        self.assertEqual(1440, atolye_form._saat(time(23, 59, 30), "plan", 1, 2, 2))

    def test_adlar_paketin_sozu(self):
        h = {"yerlesik": True, "args": type("A", (), {"out": None})(), "kayitlar": [{"turler": ["ür 02", "ır, sah", "nı ve a", "ınmış b", "Gizli Tır"]}]}
        self.assertEqual(["Gizli Tır"], atolye_komut.gizli(h))

    def _yamali(self, uye, kalip, yeni):
        """Örnek formun bir hücresini değiştirir, baytları döner."""
        cikti = io.BytesIO()
        with zipfile.ZipFile(ROOT / "examples" / "atolye.xlsx") as z, zipfile.ZipFile(cikti, "w") as y:
            for ad in z.namelist():
                b = z.read(ad)
                if ad == uye:
                    b, n = re.subn(kalip, lambda m: yeni.encode("utf-8"), b, count=1, flags=re.S)
                    self.assertEqual(1, n)
                y.writestr(ad, b)
        return cikti.getvalue()

    def test_telaffuz_gece_yarisi_9999(self):
        s1, s2 = "xl/worksheets/sheet1.xml", "xl/worksheets/sheet2.xml"
        x = self._yamali(s2, rb'<c r="A2"[^>]*>.*?</c>', '<c r="A2" t="inlineStr"><is><t>AB</t><rPh sb="0" eb="2"><t>YZ</t></rPh></is></c>')
        self.assertEqual("AB", atolye_form.oku(x, {"filo"})[0]["filo"][0]["arac"])
        asil = atolye_form.oku((ROOT / "examples" / "atolye.xlsx").read_bytes(), {"plan"})[0]["plan"][0]["an"]
        bicim = re.search(rb'<c r="B2" s="(\d+)"', zipfile.ZipFile(ROOT / "examples" / "atolye.xlsx").read(s1))[1].decode()
        x = self._yamali(s1, rb'<c r="B2"[^>]*>.*?</c>', f'<c r="B2" s="{bicim}"><v>0.9999971064814814</v></c>')
        self.assertEqual((asil // 1440 + 1) * 1440, atolye_form.oku(x, {"plan"})[0]["plan"][0]["an"])
        for v in (datetime(9999, 12, 31, 23, 59, 30), "9999-12-31 23:59:30"):
            with self.assertRaisesRegex(ValueError, "FORM-DEGER"):
                atolye_form._an(v, "filo", 1, 2, 3)

    def test_tek_yuvarlama_ve_telaffuz_sure(self):
        s1 = "xl/worksheets/sheet1.xml"
        ornek = (ROOT / "examples" / "atolye.xlsx").read_bytes()
        gun = atolye_form.oku(ornek, {"plan"})[0]["plan"][0]["an"] // 1440 * 1440
        bicim = re.search(rb'<c r="B2" s="(\d+)"', zipfile.ZipFile(io.BytesIO(ornek)).read(s1))[1].decode()
        for ham, dakika in (("0.000344", 0), ("0.00034721759", 0), ("0.0003472222222", 1), (".000348", 1), (".999997", 1440), ("9.99997E-1", 1440), ("0.5", 720)):
            x = self._yamali(s1, rb'<c r="B2"[^>]*>.*?</c>', f'<c r="B2" s="{bicim}"><v>{ham}</v></c>')
            self.assertEqual(gun + dakika, atolye_form.oku(x, {"plan"})[0]["plan"][0]["an"], ham)
        x = self._yamali(s1, rb'<c r="C2"[^>]*>.*?</c>', '<c r="C2" t="inlineStr"><is><t>0</t><rPh sb="0" eb="1"><t>2</t></rPh></is></c>')
        with self.assertRaisesRegex(ValueError, "FORM-DEGER"):
            atolye_form.oku(x, {"plan"})

    def test_tanik_sonuca_giren_izi_gorur(self):
        asil, ilk = atolye.benzet, []

        def bozuk(*a, **k):
            isler = asil(*a, **k)
            if not ilk:
                ilk.append(1)
                i = next(i for i, x in enumerate(isler) if x[2] is not None and x[3] is not None)
                v, y, g, b, bi = isler[i]
                isler[i] = (v, y, g, b + 1, bi + 1)
            return isler
        with mock.patch.object(atolye, "benzet", bozuk):
            s = ic.calistir(["atolye", "--ornek"])
        self.assertEqual((2, True), (s.kod, "TANIK" in (s.hata or "")))

    def test_adlar_harfi_harfine(self):
        asil = (ROOT / "examples" / "atolye.xlsx").read_bytes()
        ilk = atolye_form.oku(asil, {"filo"})[0]["filo"][0]["arac"]
        for ad in ("NAN", "unknown", "\u212a", ilk + " "):
            cikti = io.BytesIO()
            with zipfile.ZipFile(io.BytesIO(asil)) as z, zipfile.ZipFile(cikti, "w") as y:
                for uye in z.namelist():
                    b = z.read(uye)
                    if uye == "xl/worksheets/sheet2.xml":
                        b, n = re.subn(rb'(<c r="A2"[^>]*><is><t)[^>]*>[^<]*', lambda m: m[1] + b' xml:space="preserve">' + ad.encode("utf-8"), b, count=1)
                        self.assertEqual(1, n)
                    y.writestr(uye, b)
            self.assertEqual(ad, atolye_form.oku(cikti.getvalue(), {"filo"})[0]["filo"][0]["arac"])

    def test_hata_hucresi(self):
        cikti = io.BytesIO()
        with zipfile.ZipFile(ROOT / "examples" / "atolye.xlsx") as z, zipfile.ZipFile(cikti, "w") as y:
            for ad in z.namelist():
                b = z.read(ad)
                if ad == "xl/worksheets/sheet4.xml":
                    b, n = re.subn(rb'<c r="D3"[^>]*>.*?</c>', b'<c r="D3" t="e"><v>#VALUE!</v></c>', b, count=1, flags=re.S)
                    self.assertEqual(1, n)
                y.writestr(ad, b)
        ham = cikti.getvalue()
        with self.assertRaisesRegex(ValueError, "FORM-DEGER"):
            atolye_form.oku(ham, {"ariza", "filo", "bakim"})


if __name__ == "__main__":
    unittest.main()

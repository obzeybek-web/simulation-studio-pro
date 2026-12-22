"""Yerel sentetik yayın ve dört belgenin aynı kararı taşıması."""
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import publish


class YayinGirdi(unittest.TestCase):
    def setUp(self):
        gecici = tempfile.TemporaryDirectory()
        self.addCleanup(gecici.cleanup)
        self.kok = Path(gecici.name).resolve()
        self.hedef = self.kok / "yeni"
        self.dosya = self.kok / "plan.json"
        self.args = [str(self.hedef), "--dosya", str(self.dosya), "--yerel-izin"]

    def yaz(self, **fark):
        d = publish.horizon.oku()
        d.update(fark)
        self.dosya.write_text(json.dumps(d), encoding="utf-8")
        return d

    def test_izin_yol(self):
        with patch.object(publish.horizon, "oku") as oku:
            for args in (self.args[:-1], self.args[:-1]+["--yerel"], self.args+["x"],
                         [self.hedef, "--dosya", "//host/d/plan.json", "--yerel-izin"],
                         [r"\\host\d\yeni"]):
                with self.assertRaises(publish.horizon.Hata):
                    publish.calistir(args)
            oku.assert_not_called()
        self.assertFalse(self.hedef.exists())

    def test_baglanti(self):
        self.yaz()
        bag = self.kok / "bag"
        hedef = self.kok / "asli"
        hedef.mkdir()
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(hedef), str(bag))
        else:
            bag.symlink_to(hedef, target_is_directory=True)
        for args in ([bag/"yayin"], [self.hedef, "--dosya", bag/"plan.json", "--yerel-izin"]):
            with self.assertRaisesRegex(publish.horizon.Hata, "bağlantı"):
                publish.calistir(args)
        self.assertFalse(self.hedef.exists())
        self.assertFalse((hedef/"yayin").exists())

    def test_ret(self):
        for fark, neden in ((dict(sema="gorev-1"), "Şema"),
                            (dict(kaynak="gerçek"), "kaynak"),
                            (dict(talep=[9999]*5), "Uygun seçenek yok"),
                            (dict(bakim=100000000), "sığmıyor")):
            self.yaz(**fark)
            with self.assertRaisesRegex(publish.horizon.Hata, neden):
                publish.calistir(self.args)
            self.assertEqual(list(self.kok.iterdir()), [self.dosya])

    def belgeler(self, **fark):
        try:
            import docx
            import pptx
            import pypdf
            import openpyxl
            import reportlab
            import xlsxwriter
            publish.fontlar()
        except (ImportError, publish.horizon.Hata) as hata:
            self.skipTest(str(hata))
        model = self.yaz(**fark)
        yay = publish.calistir(self.args)
        ham = (self.hedef/"sonuc.json").read_bytes()
        self.assertEqual(json.loads(ham), publish.horizon.plan(model))
        kimlik = hashlib.sha256(ham).hexdigest()
        self.assertEqual(kimlik, yay["sonuc_sha256"])
        doc = docx.Document(self.hedef/"karar.docx")
        pdf = pypdf.PdfReader(self.hedef/"karar.pdf")
        self.assertEqual(len(pdf.pages), 1)
        ppt = pptx.Presentation(self.hedef/"karar.pptx")
        self.assertEqual(len(ppt.slides), 3)
        xls = openpyxl.load_workbook(self.hedef/"karar.xlsx", data_only=True)
        self.addCleanup(xls.close)
        kar = xls["Karar"]
        metinler = [" ".join(p.text for p in doc.paragraphs), pdf.pages[0].extract_text(),
                    " ".join(s.text for sl in ppt.slides for s in sl.shapes if s.has_text_frame),
                    " ".join(str(c.value) for row in kar for c in row)]
        for metin in metinler:
            self.assertIn(kimlik, metin)
        return doc, ppt, kar, metinler

    def test_ikinci_yil(self):
        doc, ppt, kar, metinler = self.belgeler(iskonto_bp=2000)
        for metin in metinler:
            for beklenen in ("%20", "2. yıl yatırımı", "810,35 TL", "Alternatif 3. yıl yatırımı"):
                self.assertIn(beklenen, metin)
            self.assertNotIn("net fark 2.906,62", metin)
        self.assertEqual(kar["B3"].value, .2)
        self.assertAlmostEqual(kar["C9"].value, 810.35, places=2)
        self.assertEqual(doc.tables[1].cell(2, 3).text, "5.500,00")
        for i, no in ((0, 4), (2, 3)):
            tablo = next(s.table for s in ppt.slides[i].shapes if s.has_table)
            self.assertEqual(str(tablo.cell(no, 0).fill.fore_color.rgb), publish.ACIK)
            self.assertIn(publish.ACIK, doc.tables[i].cell(no, 0)._tc.xml)
        self.assertTrue(kar["A9"].fill.fgColor.rgb.endswith(publish.ACIK))

    def test_esitlik_ve_kesirli_oran(self):
        doc, ppt, kar, metinler = self.belgeler(
            baslangic="2028-02-29", fiyat_yili=2034, iskonto_bp=1255,
            talep=[0]*5, isletme_farki=0, tasarruf=0, kalinti=0, gecikme_yil=2)
        for metin in metinler:
            for beklenen in ("29.02.2028", "27.02.2033", "2034 TL", "%12,55",
                             "Eşit maliyet", "Baz plan", "gecikmesi 2 yıl", "değeri 0 TL"):
                self.assertIn(beklenen, metin)
        self.assertEqual(len(doc.tables[2].rows), 6)
        self.assertEqual(kar["B3"].number_format, "0.00%")
        self.assertEqual(kar["B17"].value, "Baz plan (=2)")


if __name__ == "__main__":
    unittest.main()

"""E2 • Özgün JSON ve dört belgeyi geçici dizinden tekrar oku."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import publish


class TestPublish(unittest.TestCase):
    def test_hedef(self):
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(publish.horizon.Hata):
                publish.calistir([t])
            with patch.object(publish, "import_module", side_effect=ImportError):
                with self.assertRaisesRegex(publish.horizon.Hata, "python-docx"):
                    publish.calistir([str(Path(t)/"yeni")])
            self.assertEqual(list(Path(t).iterdir()), [])

    def test_geri_oku(self):
        try:
            import docx
            import pptx
            import pypdf
            import openpyxl
            import reportlab
            import xlsxwriter
        except ImportError as hata:
            self.skipTest(f"İsteğe bağlı yayın paketi eksik · {hata.name}")
        try:
            publish.fontlar()
        except publish.horizon.Hata as hata:
            self.skipTest(str(hata))

        with tempfile.TemporaryDirectory() as t:
            yer = Path(t)/"deneme"
            sonuc = publish.calistir([str(yer)])
            veri = (yer/"sonuc.json").read_bytes()
            d = json.loads(veri)
            self.assertEqual(d, publish.horizon.plan(publish.horizon.oku()))
            kimlik = hashlib.sha256(veri).hexdigest()
            self.assertEqual(sonuc["sonuc_sha256"], kimlik)
            self.assertEqual(sorted(sonuc["dosyalar"]), sorted(p.name for p in yer.iterdir()))
            doc = docx.Document(yer/"karar.docx")
            self.assertEqual(len(doc.tables[0].rows), 8)
            word = " ".join(p.text for p in doc.paragraphs)
            pdf = pypdf.PdfReader(yer/"karar.pdf")
            self.assertEqual(len(pdf.pages), 1)
            sunum = pptx.Presentation(yer/"karar.pptx")
            self.assertEqual(len(sunum.slides), 3)
            slayt = " ".join(s.text for p in sunum.slides for s in p.shapes if s.has_text_frame)
            for metin in (word, pdf.pages[0].extract_text(), slayt):
                for etiket in (kimlik, "2.906,62", "500 TL", "%10", "%20", "2027 TL", "tavsiyesi"):
                    self.assertIn(etiket, metin)
            yol = yer/"karar.xlsx"
            form = openpyxl.load_workbook(yol)
            excel = openpyxl.load_workbook(yol, data_only=True)
            self.assertIn(kimlik, excel["Karar"]["A2"].value)
            for i, s in enumerate(d["secenekler"]):
                for col, key in (("B","maliyet_tl"), ("C","net_fark_tl"), ("D","acik")):
                    adr = f"{col}{6+i}"
                    self.assertEqual(form["Karar"][adr].data_type, "f")
                    self.assertAlmostEqual(excel["Karar"][adr].value, float(s[key]), places=2)
                toplam = sum(excel["Yillar"][f"H{6+5*i+j}"].value for j in range(5))
                self.assertAlmostEqual(toplam, excel["Karar"][f"B{6+i}"].value, places=7)
                for j, y in enumerate(s["yillar"]):
                    adr = f"H{6+5*i+j}"
                    self.assertEqual(form["Yillar"][adr].data_type, "f")
                    self.assertAlmostEqual(excel["Yillar"][adr].value, float(y["bugunku_tl"]), places=2)
            form.close()
            excel.close()


if __name__ == "__main__":
    unittest.main()

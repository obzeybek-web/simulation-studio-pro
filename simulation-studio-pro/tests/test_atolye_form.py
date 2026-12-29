"""atolye_form: boş form, kayıpsız gidiş-dönüş ve sekiz hata kodu."""
import copy
import io
from pathlib import Path
import sys
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import atolye
import atolye_form
import atolye_vaka as vaka


def zip_degis(ham, ad, fn):
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(ham), "r") as zin, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            b = zin.read(info.filename)
            zout.writestr(zipfile.ZipInfo(info.filename, (1980, 1, 1, 0, 0, 0)), fn(zin, b) if info.filename == ad else b, zipfile.ZIP_DEFLATED)
    return out.getvalue()


class FormTest(unittest.TestCase):
    def bekle(self, kod, fn):
        with self.assertRaises(ValueError) as h:
            fn()
        ileti = str(h.exception)
        self.assertTrue(ileti.startswith(f"{kod} ·"), ileti)
        self.assertNotIn("GIZLI99", ileti)

    def test_bos_ve_deterministik(self):
        ham = atolye_form.yaz()
        self.assertEqual(ham, atolye_form.yaz())
        with zipfile.ZipFile(io.BytesIO(ham), "r") as z:
            self.assertFalse(any(n.startswith("docProps/") for n in z.namelist()))
            self.assertEqual({i.date_time for i in z.infolist()}, {(1980, 1, 1, 0, 0, 0)})
        veri, bilgi = atolye_form.oku(ham, vaka.TUM)
        self.assertEqual(veri, {k: [] for k in vaka.TUM})
        self.assertEqual(bilgi["fazla_sutun"], 0)

    def test_dolu_kayipsiz(self):
        veri = vaka.veri_uret()
        veri["filo"].append({"arac": "0012", "tur": "TUR_ANA", "bas": vaka.an(2025, 1, 1), "son": None})
        okunan, bilgi = atolye_form.oku(vaka.form_yaz(veri), vaka.TUM)
        self.assertEqual((okunan, bilgi["fazla_sutun"]), (veri, 0))
        saran = vaka.sayfalar_yaz([[], [], [], [], [(1, "Y_GECE", 1, 1320, 360, "Cmt-Pzt")], []])
        v2, _ = atolye_form.oku(saran, ("yer",))
        self.assertEqual(v2["yer"], [{"secenek": 1, "yer": "Y_GECE", "adet": 1, "ac": 1320, "kapa": 360, "gunler": frozenset({5, 6, 0})}])
        bozuk_plan = vaka.sayfalar_yaz([[(("ham", 45000, 0), 480, 60, "T", 1)], [], [], [], [], [(x["gun"], x["tur"], x["istenen"], x["karsilanan"]) for x in veri["kayit"]]])
        v3, _ = atolye_form.oku(bozuk_plan, ("kayit",))
        self.assertEqual((v3["plan"], v3["kayit"]), ([], veri["kayit"]))

    def test_sekiz_hata_kodu(self):
        temel = vaka.veri_uret()
        ham = vaka.form_yaz(temel)
        def boz_veri(yap, ger=vaka.TUM):
            v = copy.deepcopy(temel)
            yap(v)
            return lambda: atolye_form.oku(vaka.form_yaz(v), ger)

        durumlar = [
            ("FORM-SAYFA", lambda: atolye_form.oku(zip_degis(ham, "xl/worksheets/sheet1.xml", lambda _, b: b.replace(b">Tarih<", b">GIZLI99<", 1)), vaka.TUM)),
            ("FORM-SAYFA", lambda: atolye_form.oku(zip_degis(ham, "xl/worksheets/sheet2.xml", lambda _, b: b.replace(b">Ara\xc3\xa7<", b">GIZLI99<", 1)), vaka.TUM)),
            ("FORM-CIFT", lambda: atolye_form.oku(zip_degis(ham, "xl/worksheets/sheet7.xml", lambda z, _: z.read("xl/worksheets/sheet1.xml")), vaka.TUM)),
            ("FORM-CIFT", lambda: atolye_form.oku(zip_degis(ham, "xl/worksheets/sheet7.xml", lambda z, _: z.read("xl/worksheets/sheet2.xml")), vaka.TUM)),
            ("FORM-DEGER", lambda: atolye_form.oku(vaka.sayfalar_yaz([[(("ham", 45000, 0), 480, 60, "GIZLI99", 1)]]), ("plan",))),
            ("FORM-DEGER", lambda: atolye_form.oku(vaka.sayfalar_yaz([[], [], [], [("ARK001", "GIZLI99", None, None, "YER_ANA")], [], []]), ("ariza",))),
            ("FORM-DEGER", lambda: atolye_form.oku(vaka.sayfalar_yaz([[], [], [], [], [(0, "GIZLI99", 1, 480, 1020, "her gün")], []]), ("yer",))),
            ("FORM-SIRA", boz_veri(lambda v: v["filo"][0].update(son=v["filo"][0]["bas"]))),
            ("FORM-SIRA", boz_veri(lambda v: v["ariza"][0].update(giris=None, donus=v["ariza"][0]["ariza"] + 60))),
            ("FORM-SIRA", boz_veri(lambda v: v["kayit"][0].update(istenen=5, karsilanan=6))),
            ("FORM-BAG", boz_veri(lambda v: v["ariza"][0].update(arac="GIZLI99"))),
            ("FORM-BAG", boz_veri(lambda v: v["bakim"][0].update(yer="GIZLI99"))),
            ("FORM-BAG", boz_veri(lambda v: v["yer"][2].update(secenek=3))),
            ("FORM-CAKISMA", boz_veri(lambda v: v["filo"].append({"arac": "ARK001", "tur": "GIZLI99", "bas": vaka.an(2026, 1, 1), "son": None}))),
            ("FORM-CAKISMA", boz_veri(lambda v: v["ariza"].append(dict(v["ariza"][0])))),
            ("FORM-CAKISMA", boz_veri(lambda v: v["kayit"].append(dict(v["kayit"][0])))),
            ("FORM-BOYUT", boz_veri(lambda v: v["yer"][2].update(secenek=5))),
            ("FORM-BOYUT", boz_veri(lambda v: v.update(yer=[{"secenek": 1, "yer": f"GIZLI99_{i}", "adet": 1, "ac": 480, "kapa": 1020, "gunler": frozenset(range(5))} for i in range(11)]), ("yer",))),
            ("FORM-VERI", lambda: atolye.kur(dict(temel, ariza=[dict(temel["ariza"][0], ariza=vaka.an(2026, 4, 10, 9), giris=vaka.an(2026, 4, 10, 10), donus=vaka.an(2026, 4, 10, 15))]), vaka.an(2026, 4, 28), (2026, 5))),
            ("FORM-VERI", lambda: atolye.kur(dict(temel, ariza=temel["ariza"][:5]), vaka.an(2026, 4, 28), (2026, 5))),
        ]
        for i, (kod, fn) in enumerate(durumlar):
            with self.subTest(i=i, kod=kod):
                self.bekle(kod, fn)


if __name__ == "__main__":
    unittest.main()

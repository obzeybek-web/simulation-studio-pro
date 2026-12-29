"""`canli` komutu: onaysız koşu yok, tohum yok, ikiz sayfa aynı, kapı farkı ve model.asiri engeli."""
import json, sys, unittest
from pathlib import Path
from unittest import mock
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import canli, ic, lab, model, motor, onay, studio
from test_ic import firlat
from test_model import KISILER, Ortak, taslak

class Canli(Ortak):
    def _cikis_yok(self, s, hedef, ileti=None):
        self.assertEqual((s.kod, s.ekran, s.yapi, s.dosyalar, hedef.exists()), (2, "", None, [], False))
        self.assertIn(ileti or "", s.hata)

    def test_ikiz_sayfa_ve_tohum_yok(self):
        hepsi = []
        for k in KISILER:
            klasor = self.k / k["klasor"]
            klasor.mkdir(parents=True)
            yol, hedef = klasor / k["dosya"], klasor / k["usta"]
            yol.write_text(json.dumps(taslak(k, tohum=4219), ensure_ascii=False), encoding="utf-8")
            args = ["canli", "--dosya", str(yol), "--yerel-izin"]
            s = ic.calistir([*args, "--cikti", str(hedef)], onay.ilk_durum)
            self.assertEqual((s.kod, s.hata, s.yapi["sayfa"], s.yapi["gelecek"]), (0, "", "canli.html", s.hesap["gelecek"]))
            dosyalar = {Path(p).name: Path(p).read_text(encoding="utf-8") for p in s.dosyalar if ".yerel." not in p}
            html, v = dosyalar["canli.html"], canli.veri(s.hesap, canli.hazirla(args))
            self.assertTrue("tohum" not in v["model"] and '"tohum":' not in html and '"sema":"canli-1"' in html)
            self.temiz(s.ekran + s.hata + json.dumps(v, ensure_ascii=False), k)
            for giz in (k["giris"], "10000000146", str(self.k), self.k.as_posix(), *(("Zeynep", "Uydurma", "Örnekoğlu", "Kaya", "0555", "Şükrü", "TR0000") if k is KISILER[0] else ())):
                self.assertNotIn(giz, html)
            hepsi.append((s.kod, s.ekran, s.hata, s.hata_kodu, dosyalar))
        self.assertEqual(hepsi[0], hepsi[1])

    def test_yerlesik_ornek(self):
        with mock.patch.object(studio, "yerlesik", return_value=True):
            s = ic.calistir(["canli", "--ornek"], firlat(AssertionError("soruldu")))
            self.assertEqual((s.kod, s.onay_ekrani, s.taslak, s.yapi["sayfa"], "canli.html" in [Path(p).name for p in s.dosyalar]), (0, 0, None, "canli.html", True))
        with mock.patch.object(studio, "yerlesik", return_value=False), self.motor_calismaz():
            self.durdu(ic.calistir(["canli", "--ornek"], lambda t: None), "SSP-ONAY-RET")

    def test_kapi_farkinda_sayfa_yok(self):
        asil, hedef = canli.veri, self.k / "kapi_fark"
        with mock.patch.object(canli, "veri", lambda ham, h: dict(asil(ham, h), okuma=[KISILER[0]["usta"]])):
            s = self.kos(taslak(KISILER[0]), "--cikti", str(hedef), komut="canli")
        self._cikis_yok(s, hedef, canli.GIZLI_ILETI)

    def test_onaysiz_kosu_yok(self):
        yol, hedef = self.yaz(taslak(KISILER[0])), self.k / "yeni"
        args = ["canli", "--dosya", yol, "--yerel-izin"]
        with self.motor_calismaz(), mock.patch.object(motor, "cekimler", side_effect=AssertionError("çekti")):
            for kod, sor in (("SSP-ONAY-RET", lambda t: None), ("SSP-ONAY-SURE", firlat(onay.OnayHatasi("SSP-ONAY-SURE"))), ("SSP-ONAY-EKSIK", lambda t: "evet")):
                self.durdu(ic.calistir([*args, "--cikti", str(hedef)], sor), kod)
            self.durdu(ic.calistir([*args, "--onay"], onay.ilk_durum), "SSP-ONAY-SECENEK")
            for cagri, kod in ((lambda: canli.run(args), "SSP-ONAY-GEREKLI"), (lambda: lab.main(args), "SSP-ONAY-GEREKLI"),
                               (lambda: canli.hesapla(canli.hazirla(args), None), "SSP-ONAY-GECERSIZ")):
                with self.assertRaises(onay.OnayHatasi) as h:
                    cagri()
                self.assertEqual(h.exception.kod, kod)
        self.assertFalse(hedef.exists())

    def test_asiri_isinma(self):
        t = taslak(KISILER[0], isinma=53.21234567)
        self.assertEqual((model.asiri(taslak(KISILER[0])), model.asiri(t)), (False, True))
        self.assertTrue(model._cok_basamak(532123000.0) and model._cok_basamak(532123000) and not model._cok_basamak(1440.0) and not model._cok_basamak(600000))
        yol = self.yaz(t)
        self.assertEqual(model.takma_okuma(canli.hazirla(["canli", "--dosya", yol, "--yerel-izin"])), [])
        for komut in ("model", "canli"):
            hedef = self.k / f"asiri_{komut}"
            s = ic.calistir([komut, "--dosya", yol, "--yerel-izin", "--cikti", str(hedef)], onay.ilk_durum)
            self._cikis_yok(s, hedef, canli.GIZLI_ILETI if komut == "canli" else None)

    def _ornek_taslak(self):
        t = json.loads((ROOT / model.ORNEK).read_bytes())
        t["model"]["tekrar"] = 10
        return t

    def _sahte_sonuc(self, oneri, neden, fark, kisitlar=("saglamaz", "saglar", "saglar")):
        olcu = [dict(ort=1.0, aralik=[0.5, 1.5])] * 3
        return dict(belirli=False, oneri=oneri, neden=neden, fark=fark, iz=None,
                    secenekler=[dict(deger=d, olculer=olcu, kisitlar=[k], tekrarlar=[])
                                for d, k in zip((2, 3, 4), kisitlar)])

    def test_belirsiz_uyari(self):
        t = self._ornek_taslak()
        fark = dict(rakip=2, ort=1.0, aralik=[1.0, 1.0], kesin=True)
        with mock.patch.object(motor, "sonuc", return_value=self._sahte_sonuc(1, "secildi", fark, ("belirsiz", "saglar", "saglar"))):
            s = self.kos(t, "--cikti", str(self.k / "m1_var"), komut="canli")
        self.assertEqual((s.kod, s.yapi["oneri"]["belirsiz"], s.yapi["oneri"]["uyari"]), (0, [1], model.UYARI))
        v = canli.veri(s.hesap, canli.hazirla(["canli", "--dosya", str(self.k / "taslak.json"), "--yerel-izin"]))
        self.assertEqual((v["sonuc"]["oneri"]["belirsiz"], v["sonuc"]["oneri"]["uyari"]), ([1], model.UYARI))
        html = next(Path(p).read_text(encoding="utf-8") for p in s.dosyalar if Path(p).name == "canli.html")
        self.assertIn('<p id="uyari" role="status" hidden></p>', html)
        self.assertIn(model.UYARI, html)
        with mock.patch.object(motor, "sonuc", return_value=self._sahte_sonuc(1, "secildi", fark)):
            s2 = self.kos(t, "--cikti", str(self.k / "m1_yok"), komut="canli")
        self.assertEqual(s2.kod, 0)
        self.assertEqual(set(s2.yapi["oneri"]), {"no", "neden", "fark"})

    def test_sol_sag_secimi(self):
        t = self._ornek_taslak()
        fark = dict(rakip=1, ort=1.0, aralik=[0.5, 1.5], kesin=True)
        for i, (oneri, neden, fk, bek_sol, bek_sag) in enumerate((
            (2, "secildi", fark, 1, 2),
            (2, "secildi", None, 0, 2),
            (0, "secildi", None, 1, 0),
            (None, "uygun-yok", None, 0, 1),
        )):
            with self.subTest(i=i), mock.patch.object(motor, "sonuc", return_value=self._sahte_sonuc(oneri, neden, fk)):
                s = self.kos(t, "--cikti", str(self.k / f"m4_{i}"), komut="canli")
            self.assertEqual((s.kod, s.hesap["sol"], s.hesap["sag"]), (0, bek_sol, bek_sag))

    def test_tur_guncelle_adet(self):
        js = lab.read("assets/canli.js")
        sakla = js.split("function adetSakla()", 1)[1].split("function turGuncelle()", 1)[0]
        govde = js.split("function turGuncelle()", 1)[1].split("function hataKapat()", 1)[0]
        kapat, ekle = govde.split("mTurEl.value === 'kapat'", 1)[1].split("} else {", 1)
        self.assertIn("sonAdet = '1'", js)
        self.assertIn("mAdetEl.addEventListener('input', adetSakla);", js)
        for parca in ("mAdetEl.validity && mAdetEl.validity.badInput", "Number.isInteger(n) && n >= 1 && n <= 20", "sonAdet = String(n)"):
            self.assertIn(parca, sakla)
        for parca in ("adetSakla();", "mAdetEl.value = ''", "mAdetEl.placeholder = 'tamamı'", "mAdetEl.disabled = true"):
            self.assertIn(parca, kapat)
        self.assertLess(kapat.index("adetSakla();"), kapat.index("mAdetEl.value = ''"))
        for parca in ("mAdetEl.disabled = !hazir", "mAdetEl.placeholder = ''", "if (!mAdetEl.value.trim()) mAdetEl.value = sonAdet;"):
            self.assertIn(parca, ekle)

    def test_adet_baslangic_ve_hata_yolu(self):
        html, js = lab.read("assets/canli.html"), lab.read("assets/canli.js")
        adet = html.split('<input id="m-adet"', 1)[1].split(">", 1)[0]
        self.assertNotIn("value", adet.lower())
        self.assertIn('placeholder="tamamı"', adet)
        self.assertIn("disabled", adet.split())
        tur = html.split('<select id="m-tur">', 1)[1].split("</select>", 1)[0]
        self.assertIn('value="kapat"', tur.split("<option", 1)[1].split(">", 1)[0])
        baslat_on = js.split("function baslat()", 1)[1].split("turGuncelle();", 1)[0]
        for parca in (
            "typeof WebGL2RenderingContext === 'undefined' || !kok.SSP3B || kok.SSP3B.hata || typeof kok.canliSahne !== 'function') return hataKapat();",
            "if (!esitOlcu(d.olculer[j], bek[j])) return hataKapat();",
            "if (!sahne || kok.SSP3B.hata) return hataKapat();",
        ):
            self.assertIn(parca, baslat_on)
        hata = js.split("function hataKapat()", 1)[1].split("function kararYaz()", 1)[0]
        self.assertNotIn("mAdetEl", hata)
        self.assertNotIn(".value", hata)
        self.assertIn("mAdetEl", js.split("const denetimler = [", 1)[1].split("];", 1)[0])
        self.assertIn("for (const el of denetimler) if (el) el.disabled = true;", hata)

if __name__ == "__main__":
    unittest.main()

"""atolye komutları: dört komutun sözleşme anahtarları, onay kapısı, küçük tür ve gizlilik."""
import contextlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import atolye
import atolye_form
import atolye_sina
import atolye_vaka as vaka
import ic
import karne
import onay
import pencere

GIZLI = ("ARK001", "ARK002", "ARK003", "ARK004", "ARK005", "ARK006", "ARK091", "ARK092", "TUR_ANA", "TUR_KUCUK", "YER_ANA", "YER_YAN")
ANAHTAR = {
    "atolye-form": {"sema", "komut", "sayfa"},
    "atolye": {"sema", "komut", "ay", "kesim", "arac", "ariza", "acik_is", "turler", "olasilik", "riskli", "riskli_kalan", "secenekler", "oneri", "tanik", "karne", "uyarilar", "varsayimlar", "sinir"},
    "atolye-sina": {"sema", "komut", "aylar", "toplam", "farklar", "hukum", "uyarilar", "sinir"},
    "karne": {"sema", "komut", "kayitlar", "toplam", "dilimler", "sinir"},
}


class AtolyeKomutTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.k = Path(d.name)
        yer = contextlib.chdir(self.k)
        yer.__enter__()
        self.addCleanup(yer.__exit__, None, None, None)
        p = mock.patch.object(pencere, "sor", side_effect=AssertionError("pencere"))
        p.start()
        self.addCleanup(p.stop)

    def temiz(self, ekran):
        for g in GIZLI:
            self.assertNotIn(g, ekran)

    def test_dort_komut_anahtarlar_kucuk_tur_ve_gizlilik(self):
        bos = self.k / "bos.xlsx"
        sf = ic.calistir(["atolye-form", "--cikti", str(bos)], sor=lambda t: (_ for _ in ()).throw(AssertionError("soruldu")))
        self.assertEqual((sf.kod, sf.onay_ekrani, set(sf.yapi), bos.read_bytes() == atolye_form.yaz()), (0, 0, ANAHTAR["atolye-form"], True))

        form = self.k / "girdi.xlsx"
        form.write_bytes(vaka.form_yaz(vaka.veri_uret(kucuk=True)))
        karne_k = self.k / "karne_kayit"
        with mock.patch.object(karne, "BUGUN", return_value="2026-04-28"):
            sa = ic.calistir(["atolye", "--dosya", str(form), "--yerel-izin", "--ay", "2026-05", "--kesim", "2026-04-28", "--karne", str(karne_k)], sor=onay.ilk_durum)
        self.assertEqual((sa.kod, sa.onay_ekrani, set(sa.yapi)), (0, 1, ANAHTAR["atolye"]), sa.hata)
        self.assertIsNone(sa.yapi["arac"])
        self.assertEqual(sa.yapi["turler"][1], {"tur": "Tür 02", "arac": "5'ten az"})
        self.assertEqual(set(sa.yapi["olasilik"]), {"Tür 01"})
        self.assertEqual(set(sa.yapi["secenekler"][0]), {"no", "beklenen", "yerler"})
        self.assertEqual(set(sa.yapi["secenekler"][0]["yerler"][0]), {"yer", "adet", "adet_fark", "acik_saat", "doluluk"})
        self.assertEqual(set(sa.yapi["oneri"]), {"no", "rakip", "fark", "aralik", "kesin"})
        self.assertEqual(set(sa.yapi["karne"]), {"no", "karma", "gec"})
        self.temiz(sa.ekran)

        ss = ic.calistir(["atolye-sina", "--dosya", str(form), "--yerel-izin"], sor=onay.ilk_durum)
        self.assertEqual((ss.kod, ss.onay_ekrani, set(ss.yapi)), (0, 1, ANAHTAR["atolye-sina"]), ss.hata)
        self.assertEqual(set(ss.yapi["aylar"][0]), {"ay", "hucre", "model", "tur_payi", "tur_hafta_gunu", "gecmis_serviste"})
        self.assertEqual(set(ss.yapi["toplam"]), {"hucre", "model", "tur_payi", "tur_hafta_gunu", "gecmis_serviste"})
        self.assertEqual(set(ss.yapi["farklar"][0]), {"yontem", "fark", "aralik"})
        self.temiz(ss.ekran)

        form_son = self.k / "son.xlsx"
        form_son.write_bytes(vaka.form_yaz(vaka.veri_uret(kucuk=True, mayis_kayit=True)))
        sk = ic.calistir(["karne", "--kayit", str(karne_k), "--dosya", str(form_son), "--yerel-izin"], sor=onay.ilk_durum)
        self.assertEqual((sk.kod, sk.onay_ekrani, set(sk.yapi)), (0, 1, ANAHTAR["karne"]), sk.hata)
        self.assertEqual(set(sk.yapi["kayitlar"][0]), {"no", "ay", "durum", "secenek", "hucre", "puansiz", "hakli", "brier"})
        self.assertEqual(set(sk.yapi["toplam"]), {"hucre", "hakli", "brier"})
        self.assertEqual(set(sk.yapi["dilimler"][0]), {"dilim", "hucre", "gerceklesen"})
        self.temiz(sk.ekran)

    def test_onaysiz_kestir_cagrilmaz(self):
        form = self.k / "girdi.xlsx"
        form.write_bytes(vaka.form_yaz(vaka.veri_uret()))
        with mock.patch.object(atolye, "kestir", wraps=atolye.kestir) as m_kes, mock.patch.object(atolye_sina, "sina", wraps=atolye_sina.sina) as m_sin:
            s1 = ic.calistir(["atolye", "--dosya", str(form), "--yerel-izin", "--ay", "2026-05", "--kesim", "2026-04-28"], sor=lambda t: None)
            s2 = ic.calistir(["atolye-sina", "--dosya", str(form), "--yerel-izin"], sor=lambda t: None)
        self.assertEqual((s1.kod, s1.hata_kodu, s2.kod, s2.hata_kodu, m_kes.call_count, m_sin.call_count), (2, "SSP-ONAY-RET", 2, "SSP-ONAY-RET", 0, 0))

    def test_sizinti_ornekleri(self):
        import hashlib, io, json, re, zipfile
        n = [0]
        def kos(veri, k_dosya=None):
            n[0] += 1
            f = self.k / f"s{n[0]}.xlsx"
            f.write_bytes(veri if isinstance(veri, bytes) else vaka.form_yaz(veri))
            args = ["atolye", "--ay", "2026-05", "--kesim", "2026-04-30"]
            if k_dosya is not None:
                d = self.k / f"k{n[0]}"
                d.mkdir()
                for ad, icerik in k_dosya.items():
                    (d / ad).write_bytes(icerik)
                args = ["karne", "--kayit", str(d)]
            return ic.calistir([*args, "--dosya", str(f), "--yerel-izin"], sor=onay.ilk_durum)
        ham = vaka.form_yaz(vaka.veri_uret())
        s1 = kos(ham, {"kestirim-010000000146.json": b"{}"})
        buf = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(ham), "r") as zin, zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zout:
            for ad in zin.namelist():
                b = zin.read(ad)
                if ad == "xl/worksheets/sheet1.xml":
                    b = re.sub(r'<row r="2">.*?</row>', lambda m: re.sub(r'\br="([A-Z]*)2"', r'r="\g<1>10000000146"', m.group(0)), b.decode("utf-8"), count=1).encode("utf-8")
                zout.writestr(ad, b)
        s2 = kos(buf.getvalue())
        self.assertEqual((s1.kod, "10000000146" in s1.hata, s2.kod, "10000000146" in s2.hata), (2, False, 2, False))
        v3 = vaka.veri_uret(kucuk=True)
        v3["filo"] += [dict(v3["filo"][-1], arac=a) for a in ("X", "Y")]
        v3["ariza"] = v3["ariza"][:10]
        for kac, beklenen in ((5, 5), (6, None), (10, None)):  # Görünen 6 araç: bir az, eşit, büyük (ORTAK-3 §8).
            v3["bakim"] = [dict(arac=f["arac"], giris=vaka.an(2026, 4, 29, 20), sure=720, yer="YER_ANA") for f in v3["filo"][:kac]]
            s3 = kos(v3)
            self.assertEqual((s3.kod, s3.yapi and s3.yapi["acik_is"]), (0, beklenen), s3.hata)
        v4 = dict(vaka.veri_uret(kucuk=True), kayit=[dict(gun=vaka.gun(2026, 5, 31), tur="TUR_KUCUK", istenen=1, karsilanan=0)])
        y4 = json.dumps(dict(sema="kestirim-yerel-1", tuz="a" * 32, turler=["TUR_KUCUK"] * 20)).encode()
        k4 = dict(sema="kestirim-1", no=1, ay="2026-05", yazildi="2026-04-30", p=[[[None] * 30 + [0]] * 20], oneri=None, kesin=False, yerel=hashlib.sha256(y4).hexdigest(), onceki="")
        k4["karma"] = karne._karma(k4)
        s4 = kos(v4, {"kestirim-0001.yerel.json": y4, "kestirim-0001.json": json.dumps(k4).encode()})
        self.assertEqual((s4.kod, s4.yapi), (2, None))
        for ad in ("AAA", "26-05"):
            v5 = vaka.veri_uret()
            v5["filo"].append(dict(v5["filo"][0], arac=ad))
            s5 = kos(v5)
            self.assertEqual((s5.kod, s5.yapi and s5.yapi["ay"]), (0, "2026-05"), s5.hata)
        self.assertTrue(atolye.oner([[4 / 25] * 40, [12 / 25] * 20 + [21 / 25] * 20])["kesin"])


if __name__ == "__main__":
    unittest.main()

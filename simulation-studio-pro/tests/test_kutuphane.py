"""Şablon kurulumu, kayıt bütünlüğü ve süreçler arası numara seçimi."""
import json
import multiprocessing
import sys
import unittest
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import ic
from test_alan_paketi import paket
from test_model import KISILER, Ortak, listeli

KAYIT = "KUTUPHANE · Kayıt klasörü okunamıyor ya da dolu."
DEGER = "KUTUPHANE · Değer geçersiz ya da sınır dışında."


def isci_hazirla(engel):
    global ENGEL
    ENGEL = engel


def isci(args):
    ENGEL.wait(timeout=12)
    s = ic.calistir(args, sor=lambda t: None)
    return s.kod, s.yapi, s.hata, s.onay_ekrani


class Kutuphane(Ortak):
    def setUp(self):
        super().setUp()
        self.alan = self.yaz(paket(), "SakliAlan.json")
        self.klasor = self.k / "SakliKitaplik"
        self.dizin = self.klasor / "dizin.jsonl"
        self.raw = json.dumps(listeli(KISILER[0], 3), ensure_ascii=False, indent=2).encode() + b"\r\n"
        self.girdi = self.yaz(self.raw, "SakliTaslak.json")

    def komut(self, *args):
        with self.motor_calismaz():
            s = ic.calistir(list(args))
        self.assertEqual(s.onay_ekrani, 0)
        self.assertNotRegex(s.ekran + s.hata, "Sakli|Zeynep|10000000146|Traceback")
        return s

    def kur(self, *degerler, hedef="sonuc", sablon="temsilci-sayisi"):
        ek = [x for d in degerler for x in ("--deger", d)]
        return self.komut("kutuphane-kur", "--alan", self.alan, "--yerel-izin",
                          "--sablon", sablon, *ek, "--cikti", self.k / hedef)

    def sakla_args(self, yol, *ek):
        return ["kutuphane-sakla", "--dosya", yol, "--yerel-izin",
                "--klasor", str(self.klasor), *ek]

    def sakla(self, *ek):
        return self.komut(*self.sakla_args(self.girdi, *ek))

    def liste(self):
        return self.komut("kutuphane", "--klasor", self.klasor, "--yerel-izin")

    def kayit(self, no):
        return self.klasor / f"kayit-{no:04d}.json"

    def satirlar(self):
        return [json.loads(x) for x in self.dizin.read_bytes().splitlines()]

    def kontrol(self, s, no, yeni):
        self.assertEqual((s.kod, s.hata), (0, ""))
        self.assertEqual(s.yapi, dict(sema="kutuphane-sakla-1", komut="kutuphane-sakla",
                                     no=no, yeni=yeni))
        self.assertIs(s.yapi["yeni"], yeni)
        self.assertNotIn(sha256(self.raw).hexdigest(), s.ekran)

    def test_kur_sinirlar_ve_yazim(self):
        for i, (adet, aralik, beklenen) in enumerate((
            (1, "1", 1), (5, "4", 4), (2, "1,125", 1.125), (2, "1.125", 1.125),
        )):
            with self.subTest(adet=adet, aralik=aralik):
                hedef = f"kurulum{i}"
                s = self.kur(f"temsilci={adet}", f"aralik={aralik}", hedef=hedef)
                self.assertEqual((s.kod, s.hata), (0, ""))
                self.assertEqual((s.yapi["sema"], s.yapi["tur"], s.yapi["dosya"]),
                                 ("kutuphane-kur-1", "model", "taslak.yerel.json"))
                self.assertIn("Kaynak 01", s.ekran)
                self.assertNotIn("Temsilci", s.ekran)
                f, = (self.k / hedef).iterdir()
                self.assertEqual(f.name, "taslak.yerel.json")
                t = json.loads(f.read_bytes())
                self.assertEqual(f.read_bytes(), (json.dumps(t, ensure_ascii=False, indent=1) + "\n").encode())
                self.assertEqual(t["model"]["karar"]["secenekler"], [adet, adet + 1])
                self.assertEqual(t["model"]["turler"][0]["gelis"]["ortalama"], beklenen)
                self.assertEqual(t["model"]["kisitlar"][0]["deger"], 0.1)
        self.assertEqual((self.k / "kurulum2/taslak.yerel.json").read_bytes(),
                         (self.k / "kurulum3/taslak.yerel.json").read_bytes())

    def test_kur_ret(self):
        for ds in (("SakliParametre=17",), ("temsilci=0",), ("temsilci=6",),
                   ("temsilci=2,5",), ("aralik=1.1234",), ("aralik=1e3",),
                   ("aralik=-1",), ("aralik=NaN",), ("aralik=2", "aralik=3")):
            with self.subTest(degerler=ds):
                s = self.kur(*ds)
                self.durdu(s, ileti=DEGER)
                self.assertFalse((self.k / "sonuc").exists())
        self.durdu(self.kur(sablon="SakliSablon"), ileti="Şablon bulunamadı")
        hedef = self.k / "sonuc"
        hedef.mkdir()
        (hedef / "eski").write_bytes(b"koru")
        self.durdu(self.kur(), ileti="Çıktı zaten var")
        self.assertEqual([(f.name, f.read_bytes()) for f in hedef.iterdir()], [("eski", b"koru")])

    def test_ayni_bayt_degismis_kayit_ve_onceki(self):
        self.kontrol(self.sakla(), 1, True)
        self.assertEqual(self.kayit(1).read_bytes(), self.raw)
        eski = self.dizin.read_bytes()
        self.assertEqual(self.satirlar(), [dict(no=1, tur="model", sha256=sha256(self.raw).hexdigest(),
                                                surum="0.12.3-dev", onceki=None)])
        self.kontrol(self.sakla(), 1, False)
        self.assertEqual(self.dizin.read_bytes(), eski)
        self.assertFalse(self.kayit(2).exists())
        self.kayit(1).write_bytes(b"degismis")
        self.kontrol(self.sakla("--onceki", "1"), 2, True)
        self.assertEqual(self.kayit(1).read_bytes(), b"degismis")
        self.assertEqual(self.kayit(2).read_bytes(), self.raw)
        self.assertTrue(self.dizin.read_bytes().startswith(eski))
        self.assertEqual(self.satirlar()[1]["onceki"], 1)
        self.kontrol(self.sakla(), 2, False)
        s = self.liste()
        self.assertEqual([(x["no"], x["durum"], x["onceki"]) for x in s.yapi["kayitlar"]],
                         [(1, "degismis", None), (2, "saglam", 1)])
        self.assertNotIn("sha256", s.ekran)
        self.kayit(2).rename(self.k / "tasindi.json")
        self.kontrol(self.sakla(), 3, True)
        self.assertEqual([x["durum"] for x in self.liste().yapi["kayitlar"]],
                         ["degismis", "yok", "saglam"])

    def test_olmayan_onceki(self):
        self.durdu(self.sakla("--onceki", "8"), ileti=KAYIT)
        self.assertFalse(self.klasor.exists())
        self.kontrol(self.sakla(), 1, True)
        eski = self.dizin.read_bytes()
        self.durdu(self.sakla("--onceki", "2"), ileti=KAYIT)
        self.assertEqual(self.dizin.read_bytes(), eski)

    def test_dizinsiz_ve_eski_baytlar(self):
        self.kontrol(self.sakla(), 1, True)
        self.kayit(7).write_bytes(b"eski")
        eski = self.dizin.read_bytes()
        self.assertEqual(self.liste().yapi["kayitlar"][1],
                         dict(no=7, tur=None, surum=None, onceki=None, durum="dizinsiz"))
        self.yaz(self.raw + b" ", "SakliTaslak.json")
        self.kontrol(self.sakla("--onceki", "1"), 8, True)
        self.assertEqual(self.kayit(1).read_bytes(), self.raw)
        self.assertEqual(self.kayit(7).read_bytes(), b"eski")
        self.assertEqual(self.kayit(8).read_bytes(), self.raw + b" ")
        self.assertTrue(self.dizin.read_bytes().startswith(eski))
        self.assertEqual([x["no"] for x in self.liste().yapi["kayitlar"]], [1, 7, 8])

    def test_yarim_ve_gecersiz_dizin_satiri(self):
        self.kontrol(self.sakla(), 1, True)
        once = self.dizin.read_bytes()
        satir = dict(self.satirlar()[0], no=2, surum="SakliSurum")
        for ek in (b'{"no":2,', json.dumps(satir).encode() + b"\n"):
            with self.subTest(ek=ek):
                self.dizin.write_bytes(once + ek)
                self.durdu(self.liste(), ileti=KAYIT)
                self.durdu(self.sakla(), ileti=KAYIT)
                self.assertEqual(self.dizin.read_bytes(), once + ek)
                self.assertEqual(self.kayit(1).read_bytes(), self.raw)
                self.assertFalse(self.kayit(2).exists())

    def test_buyuk_harf_ve_ayni_numara(self):
        from unittest.mock import patch
        self.klasor.mkdir()
        buyuk = self.klasor / "KAYIT-0001.JSON"
        buyuk.write_bytes(self.raw)
        self.assertEqual(self.liste().yapi["kayitlar"][0]["durum"], "dizinsiz")
        self.kayit(1).touch()
        with patch.object(Path, "iterdir", return_value=[buyuk, self.kayit(1)]):
            self.durdu(self.liste(), ileti=KAYIT)

    def test_surum_parcalari(self):
        self.kontrol(self.sakla(), 1, True)
        satir = self.satirlar()[0]
        for surum in ("123.456.789-dev", "1000.1.2", "1.1000.2-dev", "1.2.1000"):
            veri = json.dumps(dict(satir, surum=surum)).encode() + b"\n"
            self.dizin.write_bytes(veri)
            if surum == "123.456.789-dev":
                self.assertEqual(self.liste().kod, 0)
            else:
                self.durdu(self.liste(), ileti=KAYIT)
                self.durdu(self.sakla(), ileti=KAYIT)
                self.assertEqual(self.dizin.read_bytes(), veri)

    def test_kilavuzlar(self):
        kilavuz = (ROOT / "references/kutuphane.md").read_text(encoding="utf-8")
        alanlar = self.komut("kutuphane").yapi["alanlar"]
        self.assertGreaterEqual(len(alanlar), 3)
        for alan in alanlar:
            for s in alan["sablonlar"]:
                self.assertIn(f"| `{alan['ad']}/{s['ad']}` |", kilavuz)
        self.assertIn("dizini elle onarma", kilavuz)
        self.assertIn("klasörü sakla ve yeni bir klasörle devam et", kilavuz)
        pano = (ROOT / "references/pano.md").read_text(encoding="utf-8")
        self.assertRegex(pano, r"\| Karar açık \| .*koşulları belirsiz")

    def test_999_siniri(self):
        self.klasor.mkdir()
        satirlar = [dict(no=n, tur="model", sha256=f"{n:064x}", surum="0.12.3-dev", onceki=None)
                    for n in range(1, 999)]
        self.dizin.write_bytes(b"".join(json.dumps(x).encode() + b"\n" for x in satirlar))
        self.kontrol(self.sakla(), 999, True)
        eski = self.dizin.read_bytes()
        self.yaz(self.raw + b" ", "SakliTaslak.json")
        self.durdu(self.sakla(), ileti=KAYIT)
        self.assertFalse(self.kayit(1000).exists())
        self.assertEqual(self.dizin.read_bytes(), eski)
        self.yaz(self.raw, "SakliTaslak.json")
        self.kontrol(self.sakla(), 999, False)
        self.assertEqual(self.dizin.read_bytes(), eski)

    def test_dort_es_zamanli_surec(self):
        ctx = multiprocessing.get_context("spawn")
        engel = ctx.Barrier(4)
        hamlar = [self.raw, self.raw, self.raw + b" ", self.raw + b"  "]
        args = [self.sakla_args(self.yaz(raw, f"girdi{i}.json")) for i, raw in enumerate(hamlar)]
        with ProcessPoolExecutor(4, mp_context=ctx, initializer=isci_hazirla, initargs=(engel,)) as havuz:
            sonuclar = list(havuz.map(isci, args, timeout=25))
        for raw, (kod, y, hata, pencere) in zip(hamlar, sonuclar):
            self.assertEqual((kod, hata, pencere), (0, "", 0))
            self.assertEqual(self.kayit(y["no"]).read_bytes(), raw)
        ys = [s[1] for s in sonuclar]
        self.assertEqual(ys[0]["no"], ys[1]["no"])
        self.assertEqual(sum(y["yeni"] for y in ys), 3)
        self.assertEqual([x["no"] for x in self.satirlar()], [1, 2, 3])
        self.assertEqual([x["durum"] for x in self.liste().yapi["kayitlar"]], ["saglam"] * 3)


if __name__ == "__main__":
    unittest.main()

"""Görev ve kuyruk komutlarının hazırlığı ve ham hesabı: tek okuma, taslak, onay kapısı, kimliksiz hata iletisi, değişmeyen sonuç."""
import contextlib
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import onay
import operations
import reader
import studio
from test_studio import make_xlsx

AD, NO, POSTA = "Zeynep Uydurma", "10000000146", "zeynep.uydurma@ornek.test"
CSV = ["--baslangic", "2026-11-01T00:00+03:00", "--kesim", "520", "--alan", "rail"]
BASLIK = "tür;kimlik;zaman;son;süre;uygun;geçiş;bilgi\n"
PLAN = BASLIK + "kaynak;Zeynep;560;570;;;2;500\nkaynak;Kaya;560;;;;3;500\n\ngörev;İzmir işi;600;;30;Zeynep|Kaya;;500\n"
# Taban 0.6.10-dev ile üretildi. Motor kimliği sabitlenir, çünkü kaynak dosyaların özetidir. Süre, rapor yolu ve paketlenen dosya adları kıyaslanmaz.
BEKLENEN = {
    "kesfet --ornek rail": "227d740266201931",
    "kesfet --ornek depot": "de41726f8c2d392b",
    "kesfet --ornek ay": "1b9bf717a528a914",
    "butce --ornek rail": "18a8580cec81b2a9",
    "butce --ornek depot": "7b98a1cb98bc1153",
    "butce --ornek ay --mod C --izgara 2 6 17 --ortak-gecikme 8": "078e2c38572c759a",
    "dene --ornek rail": "c00c013be3a94dbc",
    "dene --ornek depot": "d4020ca5bdca5d96",
    "dene --ornek ay": "b26dc4bb62d6c188",
    "dene --ornek depot --bilgi-bedeli 3": "870fa1735621ee3b",
    "dene --ornek rail --hazir A 599 601 --kaynak A --erken 4": "3332a5719b85e0dc",
    "dene --ornek rail --mod C --kapsamli-onay --izgara 2 6 17 --ortak-gecikme 8 --tekrar 100 --butce 1000 --kayip 7": "f73b549d342e14e4",
    "yuk --ornek rail": "de6f1a536dcd92f8",
    "yuk --ornek ay": "2965b6a0804b14db",
    "kuyruk": "a5947c46e985afc9",
    "yonlendir --amac S11": "ef1261d373939f3a",
}


def ham_ozet(args, klasor):
    """Ham dönüşün özeti. run ve key değerleri de içindedir."""
    ek = {"dene": ["--cikti", str(klasor / "c")], "yuk": ["--adet", "300", "--nokta", str(klasor / "n.json")]}.get(args[0], [])
    with mock.patch.object(studio, "engine_key", lambda: "sabit"):
        sonuc = studio.main([*args, *ek])
    return studio.sha(studio.dump({k: v for k, v in sonuc.items() if k not in ("rapor", "elapsed")}).encode())[:16]


class Ortak(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(prefix="zeynep.uydurma-")
        self.addCleanup(d.cleanup)
        self.k = Path(d.name)

    def yaz(self, ad, icerik):
        yol = self.k / ad
        yol.write_bytes(icerik if isinstance(icerik, bytes) else icerik.encode("utf-8"))
        return yol

    def json(self, ornek="rail", **ust):
        return dict(json.loads((ROOT / f"examples/{ornek}.json").read_bytes()), **ust)

    def komut(self, yol, ad="kesfet", *ek):
        return [ad, "--dosya", str(yol), "--yerel-izin", *(CSV if yol.suffix != ".json" else []), *ek]

    def onayla(self, h, **ek):
        return onay.ver(h["taslak"], dict(onay.ilk_durum(h["taslak"]), **ek))

    def hata(self, args, *beklenen):
        """Ret iletisinde kimlik ve yol yoktur, hiçbir akışa yazılmaz."""
        akis = io.StringIO()
        with contextlib.redirect_stdout(akis), contextlib.redirect_stderr(akis), self.assertRaises((ValueError, OSError)) as c:
            studio.main(args)
        self.assertEqual(akis.getvalue(), "")
        metin = " ".join((str(c.exception), repr(c.exception.args)))
        for iz in ("zeynep", "uydurma", "kaya", NO, "gizli", str(self.k).lower(), "users"):
            self.assertNotIn(iz, metin.lower())
        self.assertTrue(c.exception.__cause__ is None and (c.exception.__context__ is None or c.exception.__suppress_context__))
        for parca in beklenen:
            self.assertIn(parca, str(c.exception))
        return c.exception


class Yerlesik(Ortak):
    def test_ham_donus_tabanla_ayni(self):
        for no, (komut, beklenen) in enumerate(BEKLENEN.items()):
            with self.subTest(komut=komut):
                (self.k / str(no)).mkdir()
                self.assertEqual(ham_ozet(komut.split(), self.k / str(no)), beklenen)

    def test_onay_istemez(self):
        for args in (["kesfet"], ["kesfet", "--ornek", "depot"], ["kuyruk"], ["yonlendir", "--amac", "S01"]):
            h = studio.hazirla(args)
            self.assertIsNone(h["taslak"])
            self.assertEqual(h["yerlesik"], args[0] != "yonlendir")

    def test_ornegin_kopyasi_ve_degismis_ornek_onay_ister(self):
        kopya = self.yaz("rail.json", (ROOT / "examples/rail.json").read_bytes())
        for args in (self.komut(kopya), self.komut(ROOT / "examples/rail.json"), ["kuyruk", "--dosya", str(ROOT / "examples/queue.json"), "--yerel-izin"]):
            with self.assertRaises(onay.OnayHatasi) as c:
                studio.main(args)
            self.assertEqual(c.exception.kod, "SSP-ONAY-GEREKLI")
        (self.k / "examples").mkdir()
        (self.k / "references").mkdir()
        self.yaz("references/lock.json", (ROOT / "references/lock.json").read_bytes())
        self.yaz("examples/rail.json", json.dumps(self.json(title="Değişti")))
        with mock.patch.object(studio, "ROOT", self.k), self.assertRaises(onay.OnayHatasi):
            studio.main(["kesfet"])


class Hazirlik(Ortak):
    def test_csv_taslagi(self):
        yol = self.yaz("Zeynep planı.csv", PLAN)
        t = studio.hazirla(self.komut(yol))["taslak"]
        self.assertEqual((t["komut"], t["izler"], t["yerel_sabit"], t["goster_ek"]), ("kesfet", [studio.digest(yol)], False, ["kaynak", "gorev"]))
        tablo = t["tablolar"][0]
        self.assertEqual((tablo["ad"], tablo["dosya_adi"], tablo["satir"]), ("T1", "Zeynep planı.csv", 3))
        self.assertEqual([(s["yer"], s["baslik"], s["dolu"]) for s in tablo["sutunlar"]],
                         [(f"T1:{i}", ad, n) for i, (ad, n) in enumerate(zip(reader.COLUMNS, (3, 3, 3, 1, 1, 1, 2, 3)), 1)])
        self.assertRegex(t["yerel_klasor"], r"^deneyler[\\/]yerel-\d{8}-\d{6}-[0-9a-f]{4}$")
        self.assertTrue(studio.hazirla(self.komut(yol, "kesfet", "--yalniz-yerel", "--cikti", "x"))["taslak"]["yerel_sabit"])

    def test_basliklar_dosyadaki_sirada_ve_yazimda(self):
        satirlar = [s.split(";") for s in PLAN.replace("tür;kimlik", "TYPE;Id").splitlines() if s]
        duz = "\n".join(";".join(reversed(s)) for s in satirlar)
        yol = self.k / "plan.xlsx"
        make_xlsx(yol, duz)
        t = studio.hazirla(self.komut(yol))["taslak"]["tablolar"][0]
        self.assertEqual((t["sayfa_adi"], t["satir"]), ("plan", 3))
        self.assertEqual([s["baslik"] for s in t["sutunlar"]][-2:], ["Id", "TYPE"])
        self.assertEqual([s["tur"] for s in t["sutunlar"]][-2:], ["kimlik", "kategori"])

    def test_json_ve_kuyruk_taslagi(self):
        for args, adlar in ((self.komut(self.yaz("d.json", json.dumps(self.json("depot")))), ["kimlik", "zaman", "son", "süre", "uygun", "geçiş", "bilgi", "rezervasyon"]),
                            (["kuyruk", *self.komut(self.yaz("q.json", json.dumps(self.json("queue"))))[1:]], ["kimlik", "geliş", "süre", "uygun", "vardiya"])):
            h = studio.hazirla(args)
            t = h["taslak"]
            self.assertEqual([s["baslik"] for s in t["tablolar"][0]["sutunlar"]], adlar)
            self.assertEqual(json.loads(self.onayla(h, goster=["kaynak"]).yanit)["goster"], ["kaynak"])
            with self.assertRaises(onay.OnayHatasi):
                self.onayla(h, goster=["T1:1"])

    def test_dosya_bir_kez_okunur_ve_hesap_ayni_baytlardandir(self):
        for args, ornek in ((self.komut(self.yaz("p.csv", PLAN)), None), (["kuyruk", *self.komut(self.yaz("q.json", json.dumps(self.json("queue"))))[1:]], "queue")):
            with self.subTest(args=args[0]):
                okunan, asil = [], Path.read_bytes

                def say(yol):
                    okunan.append(yol.name) if yol.parent == self.k else None
                    return asil(yol)
                with mock.patch.object(Path, "read_bytes", say):
                    h = studio.hazirla(args)
                    o = self.onayla(h)
                    Path(args[2]).write_bytes(b"degisti")
                    once = copy.deepcopy(h["model"])
                    a, b = studio.hesapla(h, o), studio.hesapla(h, o)
                self.assertEqual((len(okunan), a, h["model"]), (1, b, once))
                self.assertTrue(a["source"] == "kullanıcı")

    def test_onaysiz_veya_baska_onayla_hesap_yok(self):
        h, baska = (studio.hazirla(self.komut(self.yaz(ad, PLAN + ek))) for ad, ek in (("a.csv", ""), ("b.csv", "\n")))
        for o in (None, "evet", True, self.onayla(baska)):
            with self.assertRaises(onay.OnayHatasi) as c, mock.patch.object(studio, "deney", side_effect=AssertionError("hesap başladı")):
                studio.hesapla(h, o)
            self.assertEqual(c.exception.kod, "SSP-ONAY-GECERSIZ")
        self.assertEqual(studio.hesapla(h, self.onayla(h))["profile"]["tasks"], 1)

    def test_uyarilar_ham_donuste_ayni_cikista_kimliksiz(self):
        yol = self.yaz("e.csv", PLAN.replace("Kaya;560;", "Kaya;;"))
        h = studio.hazirla(self.komut(yol, "kesfet", "--aralik", "590", "620", "--hazir", "Zeynep", "580", "585"))
        self.assertEqual(h["uyarilar"], ["SSP-UYARI-ARALIK · 3. satırda hazır olma saati eksik. Aralık kullanıcı varsayımı.",
                                         "SSP-UYARI-HAZIR · 2. satırda hazır olma varsayımı değiştirildi."])
        self.assertEqual(studio.hesapla(h, self.onayla(h))["warnings"], ["Kaya hazır olma saati eksik. Aralık kullanıcı varsayımı.",
                                                                       "Zeynep için hazır olma varsayımı değiştirildi."])
        self.assertEqual([r["ready"] for r in h["model"]["resources"]], [560, 590])  # Hesap hazırlığı değiştirmez.


class Hata(Ortak):
    def test_bozuk_dosyalar(self):
        rail = self.json()
        rail["resources"][2].update(id=AD, ready=None, latest=None)
        ikiz = self.json()
        ikiz["tasks"][1]["id"] = ikiz["tasks"][0]["id"] = AD
        gec = self.json()
        gec["tasks"][0].update(id=AD, known=9999)
        yabanci = self.json()
        yabanci["tasks"][0]["eligible"] = [AD]
        xlsx = self.k / "iyi.xlsx"
        make_xlsx(xlsx, PLAN)
        with zipfile.ZipFile(xlsx) as z:
            parca = {n: z.read(n).decode() for n in z.namelist()}

        def paket(**degisen):
            tampon = io.BytesIO()
            with zipfile.ZipFile(tampon, "w") as z:
                for n, b in parca.items():
                    z.writestr(n, degisen.get("sayfa", b) if "sheet1" in n else b)
            return tampon.getvalue()
        sayfa = parca["xl/worksheets/sheet1.xml"]
        for ad, icerik, *beklenen in (
                ("eksik-saat.json", json.dumps(rail), "EKSİK · 3. satırda hazır saati bilinmiyor."),
                ("eksik-saat.csv", PLAN.replace("Kaya;560;", "Kaya;;"), "EKSİK · 3. satırda hazır saati bilinmiyor."),
                ("ikiz.json", json.dumps(ikiz), "KİMLİK · "), ("gec.json", json.dumps(gec), "BİLGİ · "), ("yabanci.json", json.dumps(yabanci), "UYGUNLUK · "),
                ("posta.csv", PLAN.replace("Kaya", POSTA), "KİMLİK · "),
                ("tirnak.csv", PLAN.replace("Kaya", '"Kaya'), "TABLO · CSV okunamadı."), ("tirnak2.csv", PLAN.replace("Kaya", '"Kaya"' + NO), "TABLO · CSV okunamadı."),
                ("eksik-sutun.csv", PLAN.replace(";bilgi", ""), "BAŞLIK · "), ("baslik.csv", PLAN.replace("bilgi", AD), "BAŞLIK · "),
                ("tur.csv", PLAN.replace("görev;", AD + ";"), "TABLO · 5. satırda tür bilinmiyor."), ("formul.csv", PLAN.replace("Kaya", "=" + AD), "TABLO · 3. satırda formül"),
                ("saat.csv", PLAN.replace(";600;", f";{AD};"), "BİRİM · "), ("kod.csv", PLAN.encode("cp1254"), "UTF-8"), ("kod.json", b'{"title": "' + AD.encode() + b'\xff"}', "UTF-8"),
                ("yarim.json", '{"title": "' + AD, "ŞEMA · JSON okunamadı."), ("derin.json", "[" * 100000, "ŞEMA · JSON okunamadı."),
                ("alan.json", json.dumps(self.json(**{AD: 1})), "ŞEMA · Tanımsız üst alan."), ("sayi.json", '{"schema": ' + NO * 500 + "}", "ŞEMA · Geçersiz sayı."),
                ("tarih.json", json.dumps(self.json(origin="2026-13-45T00:00:00+03:00")), "ZAMAN · "),
                ("zip.xlsx", AD.encode() * 40, "XLSX · Dosya okunamadı."), ("xml.xlsx", paket(sayfa=sayfa.replace("</t>", "<", 1)), "XLSX · Dosya okunamadı."),
                ("satir.xlsx", paket(sayfa=sayfa.replace('<row r="2"', f'<row r="{AD}"')), "XLSX · Satır sırası"),
                ("dizin.xlsx", paket(sayfa=sayfa.replace('t="inlineStr"><is><t>Zeynep</t></is>', 't="s"><v>²</v>')), "XLSX · Metin dizini"),
                (AD + ".txt", PLAN, "BİÇİM · ")):
            with self.subTest(ad=ad):
                self.hata(self.komut(self.yaz(ad, icerik)), *beklenen)

    def test_bozuk_kuyruk(self):
        model = self.json("queue")
        model["jobs"][0]["eligible"] = [AD]
        for ad, icerik, beklenen in (("q.json", json.dumps(model), "UYGUNLUK · "), ("y.json", '{"jobs": "' + AD, "ŞEMA · JSON okunamadı."),
                                     ("k.json", b"\xff" + AD.encode(), "UTF-8"), ("q.csv", AD, "BİÇİM · JSON")):
            with self.subTest(ad=ad):
                self.hata(["kuyruk", "--dosya", str(self.yaz(ad, icerik)), "--yerel-izin"], beklenen)

    def test_yol_ve_erisim_hatasi(self):
        self.hata(self.komut(self.k / "yok.json"), "BOYUT · ")
        yol = self.yaz("kilitli.json", "{}")
        with mock.patch.object(Path, "read_bytes", side_effect=PermissionError(13, "x", str(yol))):
            self.assertIs(type(self.hata(self.komut(yol), "Dosya okunamadı.")), PermissionError)

    def test_ayni_iki_saat_kimligi_yazmaz(self):
        yol = self.yaz("e.csv", PLAN.replace("Kaya;560;", "Kaya;;"))
        self.hata(self.komut(yol, "kesfet", "--aralik", "590", "590"), "ARALIK · ")

    def test_secenek_hatalari(self):
        """argparse kendisi yazmaz ve çıkmaz. Kısaltma kabul edilmez."""
        for args in (["kesfet", "--dosy", AD], ["kesfet", "--yerel"], ["kesfet", f"--{AD}"], [AD], ["dene", "--tohum", AD], ["dene", "--mod", AD],
                     ["dene", "--ornek"], ["dene", "--ornek", "rail", "--dosya", AD], ["dene", "--hazir", AD], ["kesfet", "--yalniz"]):
            with self.subTest(args=args):
                self.hata(args, "KOMUT · Seçenekler okunamadı.")

    def test_kalkmis_onay_secenekleri_dosya_okunmadan(self):
        for ek in (["--onay", AD], ["--onay=" + AD], ["--onay-iste", "x.json"], ["--onay-kodu", "evet"], ["--karar", "T1:1=gercek"]):
            with mock.patch.object(reader, "oku", side_effect=AssertionError("dosya okundu")):
                self.assertEqual(self.hata([*self.komut(self.k / "yok.csv"), *ek]).kod, "SSP-ONAY-SECENEK")

    def test_yardim_kullanici_metni_tasimaz(self):
        for args in (["--help"], ["dene", "-h", "--amac", AD]):
            metin = studio.main(args)["yardim"]
            self.assertIn("--yalniz-yerel", metin)
            self.assertNotIn(AD, metin)


class Form(Ortak):
    def test_sorular_ve_secenekler(self):
        def kos(args, *yanit):
            akis, istem = io.StringIO(), []
            with mock.patch("builtins.input", side_effect=lambda m: (istem.append(m), next(it))[1]), contextlib.redirect_stdout(akis):
                it = iter(yanit)
                h = studio.hazirla(args)
            self.assertEqual(akis.getvalue(), "")
            return h, istem
        h, istem = kos(["form"], "", "", "evet", "12")
        self.assertEqual((h["komut"], h["yerlesik"], h["args"].shift, len(istem)), ("dene", True, 12, 4))
        yol = self.yaz("p.csv", PLAN)
        h, istem = kos(["form", "--yalniz-yerel"], str(yol), "evet", "2026-11-01T00:00+03:00", "520", "", "evet", "")
        self.assertEqual((set(istem), h["taslak"]["yerel_sabit"], h["args"].shift), ({""}, True, 10))

    def test_ret_ve_biten_girdi(self):
        with mock.patch("builtins.input", side_effect=["", "", "hayır"]), self.assertRaisesRegex(ValueError, "başlatılmadı"):
            studio.main(["form"])
        with mock.patch("builtins.input", side_effect=EOFError):
            self.hata(["form"], "FORM · ")
        self.hata(["form", AD], "FORM · ")


class Kuyruk(Ortak):
    def test_onceden_okunmus_bayt(self):
        raw = (ROOT / "examples/queue.json").read_bytes()
        self.assertEqual(operations.compare(self.k / "yok.json", True, True, raw), operations.compare(ROOT / "examples/queue.json", True, True))
        rail = (ROOT / "examples/rail.json").read_bytes()
        self.assertEqual(reader.read(self.k / "yok.json", allow=True, raw=rail), reader.read(ROOT / "examples/rail.json", allow=True))
        for isle in (lambda: operations.compare("yok.json", False, True, raw), lambda: reader.read("yok.json", raw=rail)):
            with self.assertRaisesRegex(ValueError, "İZİN"):
                isle()


if __name__ == "__main__":
    unittest.main()

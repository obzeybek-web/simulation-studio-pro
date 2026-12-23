"""Komut satırı hata tanısı: korunan çıkış kodları, aşama ve sınıf, sızıntı yokluğu, yineleme, kodlama ve klasör adlandırma."""
from concurrent.futures.process import BrokenProcessPool
import contextlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import kip
import lab
import tani
import yatirim
import yatirim_report
from test_kip import SADE

GIZLI = "C:\\Users\\gizli.kisi\\Belgeler parola=S3cR3t-9 /home/gizli"


def calistir(*args):
    """Döner: çıkış kodu, stdout, stderr. Aynı süreçte, gerçek hata yolundan."""
    cikti, hata = io.StringIO(), io.StringIO()
    tani.asama("komut")
    with contextlib.redirect_stdout(cikti), contextlib.redirect_stderr(hata):
        kod = lab.calistir([str(x) for x in args])
    return kod, cikti.getvalue(), hata.getvalue()


class Tani(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(prefix="gizli.kisi-")
        self.addCleanup(self.d.cleanup)
        self.k = Path(self.d.name)
        self.girdi = self.k / "ozel-girdi.json"
        self.girdi.write_text(json.dumps(SADE, ensure_ascii=False), encoding="utf-8")
        self.ek = ["--dosya", self.girdi, "--yerel-izin"]

    def temiz(self, metin):
        for iz in ("gizli", "S3cR3t", "parola", "ozel-girdi", str(self.k), "Users", "/home", os.environ.get("USERNAME") or "gizli.kisi"):
            self.assertNotIn(iz, metin)
        self.assertIsNone(re.search(r"[A-Za-z]:[\\/]", metin), metin)

    def test_enjekte_edilen_her_sinif(self):
        """Hata iletisinde yol ve sır olsa da yazılmaz. Çıkış kodu önceki sürümdekiyle aynıdır."""
        for no, (hata, kod, ad) in enumerate(((ValueError(GIZLI), 2, "DEGER"), (KeyError(GIZLI), 2, "ALAN"), (TypeError(GIZLI), 2, "ALAN"), (IndexError(GIZLI), 2, "ALAN"),
                              (ZeroDivisionError(GIZLI), 2, "SAYI"), (PermissionError(13, "x", GIZLI), 2, "ERISIM"), (FileNotFoundError(2, "x", GIZLI), 2, "YOK"),
                              (OSError(28, "x", GIZLI), 2, "DOSYA"), (BrokenProcessPool(GIZLI), 2, "ISCI"), (RuntimeError(GIZLI), 2, "CALISMA"),
                              (UnicodeEncodeError("ascii", GIZLI, 0, 1, GIZLI), 2, "METIN"), (MemoryError(GIZLI), 1, "BELLEK"), (AttributeError(GIZLI), 1, "ALAN"),
                              (ImportError(GIZLI), 1, "PAKET"), (type(GIZLI[:3] + "Ozel", (Exception,), {})(GIZLI), 1, "DIGER"))):
            with self.subTest(sinif=type(hata).__name__), mock.patch.object(kip, "tasarla", side_effect=hata):
                yol = self.k / f"tani-{no}.json"
                c, cikti, metin = calistir("yatirim", self.k / "yeni", *self.ek, "--tani-kaydi", yol)
                self.assertEqual((c, cikti), (kod, ""))
                self.assertIn(f"Tanı: SSP-TASARIM-{ad} · aşama tasarim · sınıf ", metin)
                self.assertRegex(metin, r"işlem [0-9a-f]{8} · konum .*kip\.py:\d+")
                self.temiz(metin)
                kayit = yol.read_text(encoding="utf-8")
                self.temiz(kayit)
                t = json.loads(kayit)
                self.assertEqual((t["kod"], t["asama"], t["komut"], t["secenekler"], t["surum"]), (f"SSP-TASARIM-{ad}", "tasarim", "yatirim", ["--dosya", "--yerel-izin"], lab.VERSION))
                self.assertFalse((self.k / "yeni").exists())

    def test_asama_adlari(self):
        """Hata hangi adımda çıkarsa tanıda o adım yazar."""
        for hedef, ad, asama in ((yatirim, "degerlendir", "TABAN"), (yatirim, "sinamalar", "SINAMA"), (yatirim, "duyarlilik", "DUYARLILIK"), (yatirim_report, "sayfa", "SAYFA"), (yatirim_report, "klasor_yaz", "YAZMA")):
            with self.subTest(asama=asama), mock.patch.object(hedef, ad, side_effect=KeyError(GIZLI)):
                kod, _, metin = calistir("yatirim", self.k / "yeni", *self.ek)
                self.assertEqual(kod, 2)
                self.assertIn(f"SSP-{asama}-ALAN", metin)
                self.temiz(metin)

    def test_sabit_neden_yazilir_degerli_ileti_yazilmaz(self):
        kod, _, metin = calistir("yatirim", self.k / "yeni", *self.ek, "--mod", "C")
        self.assertEqual(kod, 2)
        self.assertIn("Neden: C kipi yalnız --mod C --kapsamli-onay birlikte yazılınca başlar.", metin)
        self.assertIn("SSP-GIRDI-DEGER", metin)
        self.girdi.write_text('{"sema": "' + GIZLI.replace("\\", "/"), encoding="utf-8")
        kod, _, metin = calistir("yatirim", self.k / "yeni", *self.ek)
        self.assertEqual(kod, 2)
        self.temiz(metin)
        kod, _, metin = calistir(GIZLI, "--" + GIZLI)
        self.assertEqual(kod, 2)
        self.temiz(metin)

    def test_ayni_hata_ayni_kod(self):
        """Aynı hata her seferinde aynı çıkış kodu, aynı tanı kodu ve aynı konumla döner."""
        metinler = {calistir("yatirim-belge", self.k / "yok", self.k / "b")[::2] for _ in range(5)}
        self.assertEqual(len(metinler), 1)
        kod, metin = metinler.pop()
        self.assertEqual(kod, 2)
        self.assertIn("SSP-KAYIT-DEGER", metin)
        islem = [subprocess.run([sys.executable, "-B", "-X", "utf8", str(ROOT / "scripts/lab.py"), "yatirim-belge", "yok", str(self.k / "b")], capture_output=True) for _ in range(2)]
        ayikla = [re.sub(r"işlem [0-9a-f]{8}", "", r.stderr.decode("utf-8")) for r in islem]
        self.assertEqual(([r.returncode for r in islem], ayikla[0]), ([2, 2], ayikla[1]))
        self.assertNotEqual(islem[0].stderr, islem[1].stderr)  # İşlem kimliği her çalıştırmada yenidir.

    def test_tani_kaydi_yalniz_yeni_yerel_dosyaya(self):
        var = self.k / "var.json"
        var.write_text("dokunma", encoding="utf-8")
        for yol in (var, self.k / "x.txt", self.k / "yok" / "x.json", "//sunucu/paylasim/x.json"):
            with self.subTest(yol=Path(str(yol)).name):
                kod, _, metin = calistir("yatirim", self.k / "yeni", *self.ek, "--mod", "C", "--tani-kaydi", yol)
                self.assertEqual(kod, 2)
                self.assertIn("Tanı kaydı yazılamadı", metin)
        self.assertEqual(var.read_text(encoding="utf-8"), "dokunma")
        for kotu in (["--tani-kaydi"], ["--tani-kaydi", "--mod"], ["--tani-kaydi", "a.json", "--tani-kaydi", "b.json"]):
            self.assertEqual(calistir("kontrol", *kotu)[0], 2)
        self.assertEqual(sorted(p.name for p in self.k.iterdir()), ["ozel-girdi.json", "var.json"])
        kod, cikti, metin = calistir("yorumla", "A ekibini 10 dakika erkene al", "--tani-kaydi", self.k / "gereksiz.json")
        self.assertEqual((kod, metin, bool(json.loads(cikti))), (0, "", True))
        self.assertFalse((self.k / "gereksiz.json").exists())  # Başarılı komut tanı dosyası bırakmaz.

    def test_durdurma_ve_uzun_koru(self):
        with mock.patch.object(kip, "tasarla", side_effect=KeyboardInterrupt):
            self.assertEqual(calistir("yatirim", self.k / "yeni", *self.ek)[::2], (130, "İşlem kullanıcı tarafından durduruldu.\n"))

    def test_isci_surecindeki_hata_konumu(self):
        """Alt süreçten gelen hatanın paket içi satırı da okunur, izindeki yol okunmaz."""
        class _RemoteTraceback(Exception):
            pass
        h = ValueError(GIZLI)
        h.__cause__ = _RemoteTraceback('File "C:\\Users\\gizli\\scripts\\filo.py", line 511, in coz\n  File "C:\\Users\\gizli\\baska.py", line 3')
        self.assertEqual(tani.konumlar(h), [("filo.py", 511)])
        self.temiz(tani.metin(tani.tani(h, ["yatirim"], "x"), None))

    def test_dar_kodlamali_cikti_isi_bozmaz(self):
        """Yönlendirilen çıktı bir harfi yazamıyorsa iş 0 ile biter ve JSON aynı değeri taşır. Hata metni de okunur kalır."""
        ortam = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
        komut = [sys.executable, "-B", str(ROOT / "scripts/lab.py"), "yatirim-butce"]
        beklenen = lab.main(["yatirim-butce"])
        self.assertEqual(json.loads('"' + "Ü İ ₺ 😀".encode("ascii", "ssp-json").decode() + '"'), "Ü İ ₺ 😀")
        for kodlama in ("ascii", "cp1254", "cp437", "utf-8"):
            r = subprocess.run(komut, capture_output=True, env={**ortam, "PYTHONIOENCODING": kodlama})
            self.assertEqual((r.returncode, r.stderr), (0, b""), kodlama)
            self.assertEqual(json.loads(r.stdout.decode(kodlama)), beklenen, kodlama)
            r = subprocess.run([*komut, "--mod", "D"], capture_output=True, env={**ortam, "PYTHONIOENCODING": kodlama})
            self.assertEqual(r.returncode, 2, kodlama)
            self.assertIn(b"SSP-GIRDI-DEGER", r.stderr)


class Klasor(unittest.TestCase):
    def test_gecici_erisim_hatasinda_adlandirma_yinelenir(self):
        with tempfile.TemporaryDirectory() as d:
            hedef, asil, say = Path(d) / "c", os.rename, []

            def tutulan(a, b):
                say.append(1)
                if len(say) < 3:
                    raise PermissionError(13, GIZLI)
                asil(a, b)

            with mock.patch.object(yatirim_report.os, "rename", tutulan), mock.patch.object(yatirim_report.time, "sleep", lambda s: None):
                yatirim_report.klasor_yaz(hedef, {"a.txt": b"1"})
            self.assertEqual((len(say), [p.name for p in Path(d).rglob("*")]), (3, ["c", "a.txt"]))

    def test_surekli_erisim_hatasi_iz_birakmaz(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(yatirim_report.os, "rename", side_effect=PermissionError(13, GIZLI)), mock.patch.object(yatirim_report.time, "sleep", lambda s: None):
                with self.assertRaises(PermissionError):
                    yatirim_report.klasor_yaz(Path(d) / "c", {"a.txt": b"1"})
            self.assertEqual(list(Path(d).iterdir()), [])


if __name__ == "__main__":
    unittest.main()

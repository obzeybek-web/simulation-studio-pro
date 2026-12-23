"""Yerel önbellek: soğuk, sıcak ve değişen girdi eşliği, geçersiz kılma, bozuk ve bilerek değiştirilmiş dosya, klasör sınırı."""
import copy
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import kip
import lab
import onbellek
import yatirim
import yatirim_report
from onbellek import Onbellek
from site_plan import digest
from test_filo import KUCUK, ORNEK, degis
from test_kip import RAST, duz

# Benzetimi değiştirmeyen alanlar. Listede olmayan her yaprak anahtarı değiştirmelidir.
DISI = re.compile(r"(para|fiyat_yili|iskonto_bp|tohum|tekrar|(teyit|duyarlilik|butce|hizmet|maliyet)/.+|rutinler/\w+/ad|(turler|gorevler|hatlar|ekipler|gunluk_olay)/\d+/ad"
                  r"|(atolye|stres)/ad|yeniden_dagitim/(ad|kisa|yillik_gider)|yatirimlar/\d+/(ad|kisa|tutar|yillik_gider)|yatirimlar/\d+/(hatlar|ekipler)/\d+/ad)")


def yapraklar(v, yol=()):
    if isinstance(v, (dict, list)):
        for k, x in (v.items() if isinstance(v, dict) else enumerate(v)):
            yield from yapraklar(x, (*yol, k))
    else:
        yield yol, v


def oynat(veri, yol, v):
    yeni = copy.deepcopy(veri)
    hedef = yeni
    for k in yol[:-1]:
        hedef = hedef[k]
    hedef[yol[-1]] = v + "x" if type(v) is str else 7 if v is None else v + 1
    return yeni


def ilk_sayiyi_artir(x):
    """Kodlanmış kayıttaki ilk tam sayı değerini yerinde bir artırır. Sözlük anahtarlarına dokunmaz. Döner: bulundu mu."""
    if type(x) is dict:
        (tur, icerik), = x.items()
        return any([ilk_sayiyi_artir(cift[1]) for cift in icerik]) if tur == "d" else ilk_sayiyi_artir(icerik)
    for i, v in enumerate(x if type(x) is list else ()):
        if type(v) is int:
            x[i] += 1
            return True
        if ilk_sayiyi_artir(v):
            return True
    return False


class Anahtar(unittest.TestCase):
    def test_her_yaprak_tek_tek(self):
        """Girdinin her değeri tek tek değiştirilir. Fiziği etkileyen her değişiklik anahtarı da değiştirir."""
        sayi = [0, 0]
        for veri in (KUCUK, ORNEK):
            taban = onbellek.fizik(veri)
            for yol, v in yapraklar(veri):
                disi = bool(DISI.fullmatch("/".join(map(str, yol))))
                self.assertEqual(onbellek.fizik(oynat(veri, yol, v)) == taban, disi, yol)
                sayi[disi] += 1
        self.assertTrue(sayi[0] > 400 and sayi[1] > 80, sayi)
        self.assertNotEqual(onbellek.fizik({**KUCUK, "yeni_alan": 1}), onbellek.fizik(KUCUK))  # Tanınmayan alan anahtarda kalır.
        ters = dict(ORNEK, islemler=dict(reversed(ORNEK["islemler"].items())))
        self.assertEqual(ters, ORNEK)
        self.assertNotEqual(onbellek.fizik(ters), onbellek.fizik(ORNEK))  # İşlemlerin sırası çekim sırasını belirler.

    def test_anahtar_disi_alanlar_benzetimi_degistirmez(self):
        """Anahtara girmeyen alanlar değişince ham sayımlar gerçekten aynı kalır."""
        def ham(veri):
            return yatirim.is_dugum(veri, [((), yatirim.agac(yatirim.model(veri), yatirim.model(veri)["planlar"])[0])], 1, [0])
        taban, denenen = ham(RAST), 0
        for yol, v in yapraklar(RAST):
            if DISI.fullmatch("/".join(map(str, yol))):
                try:
                    yeni = oynat(RAST, yol, v)
                    yatirim.model(yeni)
                except ValueError:  # Sözleşmenin zaten reddettiği değer.
                    continue
                self.assertEqual(ham(yeni), taban, yol)
                denenen += 1
        self.assertGreater(denenen, 20)

    def test_kodlama_geri_doner(self):
        for x in ({(1, False, 0, ((0, 2),)): ((1, 2), (3,), {"T1": 4}, (0.5, None))}, [1, "a", True, {}], (), {}, {1: {2: ()}}):
            y = onbellek.coz(json.loads(json.dumps(onbellek.kodla(x))))
            self.assertEqual((y, repr(y)), (x, repr(x)))
        with self.assertRaises(TypeError):
            onbellek.kodla({1, 2})


class Kosu(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gecici = tempfile.TemporaryDirectory()
        cls.kok = Path(cls.gecici.name)
        cls.s = kip.sinirlar("C", degerlendirme=1_000)
        cls.temiz = kip.kos(RAST, cls.s, isci=1)[0]
        cls.dolu = cls.kok / "dolu"
        cls.soguk, cls.K = cls.kos(RAST, cls.dolu)

    @classmethod
    def tearDownClass(cls):
        cls.gecici.cleanup()

    @classmethod
    def kos(cls, veri, klasor, s=None):
        return kip.kos(veri, s or cls.s, onbellek=Onbellek(klasor, veri), isci=1)

    def kopya(self, ad):
        shutil.copytree(self.dolu, self.kok / ad)
        return self.kok / ad

    def test_soguk_sicak_ve_onbelleksiz_ayni(self):
        self.assertEqual(duz(self.soguk), duz(self.temiz))
        self.assertGreater(self.K.onbellek.sayac["yazilan"], 0)
        sicak, K = self.kos(RAST, self.kopya("sicak"))
        self.assertEqual(duz(sicak), duz(self.temiz))
        self.assertEqual((K.hesaplanan, K.onbellek.sayac["yoklanan"], K.onbellek.sayac["yazilan"], K.onbellek.sayac["uyusmayan"]), (2, 2, 0, 0))  # Yalnız rastgele yoklama.
        self.assertTrue(all(p.name == onbellek.ISARET or onbellek.AD.fullmatch(p.name) for p in self.dolu.iterdir()))

    def test_maliyet_ve_metin_degisince_benzetim_yinelenmez(self):
        klasor = self.kopya("maliyet")
        B = kip.sinirlar("B")
        self.kos(RAST, klasor, B)
        for ad, degisen in dict(tutar=dict(yatirimlar__0__tutar=9_000_000), butce=dict(butce=[10_000_000] * 5), iskonto=dict(iskonto_bp=500), bedel=dict(maliyet__aksayan_gorev=9_000),
                                ad=dict(yatirimlar__0__ad="Yeni ad", stres__ad="Başka kesinti")).items():
            veri = degis(RAST, **degisen)
            with self.subTest(ad=ad):
                yeni, K = self.kos(veri, klasor, B)
                self.assertEqual(duz(yeni), duz(kip.kos(veri, B, isci=1)[0]))
                self.assertEqual((K.hesaplanan, K.onbellek.sayac["yoklanan"], K.onbellek.sayac["yazilan"], yeni["ek_tekrar"]["tekrar"]), (2, 2, 0, 0))
        # Teyit tohumu girdinin tamamından türer. Girdi değişince görülmüş geleceklerle ikinci teyit yapılmaz, yalnız o grup yeniden benzetilir.
        yeni, K = self.kos(degis(RAST, iskonto_bp=500), klasor)
        self.assertEqual(K.hesaplanan - K.onbellek.sayac["yoklanan"], yeni["teyit_grubu"]["tekrar"])
        self.assertNotEqual(yeni["teyit_grubu"]["dondurma"]["tohum"], self.temiz["teyit_grubu"]["dondurma"]["tohum"])

    def test_fizik_tohum_ve_motor_degisince_okunmaz(self):
        for ad, degisen in dict(ariza=dict(turler__0__ariza_10000_saat=[21] * 5), tohum=dict(tohum=9), omur=dict(yatirimlar__0__omur_yil=3)).items():
            veri = degis(RAST, **degisen)
            with self.subTest(ad=ad):
                yeni, K = self.kos(veri, self.kopya(ad), kip.sinirlar("B"))
                self.assertEqual((K.onbellek.sayac["okunan"], duz(yeni)), (0, duz(kip.kos(veri, kip.sinirlar("B"), isci=1)[0])))
        with mock.patch.object(onbellek, "motor_ozeti", lambda: "baska"):
            self.assertEqual(self.kos(RAST, self.kopya("motor"))[1].onbellek.sayac["okunan"], 0)
        self.assertTrue(set(onbellek.MOTOR) >= {"filo.py", "rams.py", "rota.py", "yatirim.py", "horizon.py"})

    def test_bozuk_dosya_kullanilmaz(self):
        klasor = self.kopya("bozuk")
        dosya = sorted(p for p in klasor.iterdir() if onbellek.AD.fullmatch(p.name))
        ham = dosya[0].read_bytes()
        dosya[0].write_bytes(ham[:len(ham) // 2])
        dosya[1].write_bytes(b"\xff\x00")
        dosya[2].write_bytes(dosya[3].read_bytes())  # Başka anahtarın sağlam kaydı.
        v = json.loads(dosya[4].read_bytes())
        dosya[4].write_text(json.dumps(v | dict(ozet="0" * 64)), encoding="utf-8")
        dosya[5].write_text("[" * 3000, encoding="utf-8")
        for icerik in ([1, 2], {"d": [[1, 2]]}):  # Özeti tutan ama biçimi yanlış düğüm kaydı.
            v = json.loads(next(p for p in dosya[6:] if p.name.startswith("dugum")).read_bytes())
            next(p for p in dosya[6:] if p.name.startswith("dugum")).write_text(json.dumps(v | dict(icerik=icerik, ozet=digest(icerik))), encoding="utf-8")
        yeni, K = self.kos(RAST, klasor)
        self.assertEqual((duz(yeni), K.onbellek.sayac["bozuk"] >= 6), (duz(self.temiz), True), K.onbellek.sayac)
        self.assertEqual(duz(self.kos(RAST, klasor)[0]), duz(self.temiz))  # Yerine yazılan kayıtlar sağlamdır.

    def test_bilerek_degistirilen_kayit_yakalanir(self):
        """Özeti de yenilenmiş sahte sayımlar. Rastgele yoklama uyuşmazlığı görür, önbellek bırakılır ve her şey baştan hesaplanır."""
        for tur in ("dugum", "is"):
            klasor = self.kopya("sahte-" + tur)
            for p in klasor.glob(tur + "-*.json"):
                v = json.loads(p.read_bytes())
                self.assertTrue(ilk_sayiyi_artir(v["icerik"]))
                p.write_text(json.dumps(v | dict(ozet=digest(v["icerik"]))), encoding="utf-8")
            with self.subTest(tur=tur):
                yeni, K = self.kos(RAST, klasor)
                self.assertEqual(duz(yeni), duz(self.temiz))
                self.assertEqual((K.onbellek.sayac["uyusmayan"], K.onbellek.sayac["bozuk"]), (1, 0))

    def test_dolu_onbellek_sonucu_degistirmez(self):
        with mock.patch.object(onbellek, "AZAMI_BAYT", 20_000):
            yeni, K = self.kos(RAST, self.kok / "dar")
        self.assertEqual((duz(yeni), K.onbellek.sayac["dolu"]), (duz(self.temiz), True))
        self.assertLessEqual(K.onbellek.bayt, 20_000)


class Klasor(unittest.TestCase):
    def test_baska_klasore_yazilmaz(self):
        with tempfile.TemporaryDirectory() as d:
            d, girdi = Path(d), Path(d) / "g.json"
            girdi.write_text(json.dumps(RAST), encoding="utf-8")
            (d / "baska").mkdir()
            (d / "baska" / "onemli.txt").write_text("dokunma", encoding="utf-8")
            (d / "sahte").mkdir()
            (d / "sahte" / onbellek.ISARET).write_text("{}", encoding="utf-8")
            ek = ["--dosya", str(girdi), "--yerel-izin", "--onbellek"]
            for yol in ("baska", "sahte", "cikti", "cikti/alt", "yok/alt"):
                with self.subTest(yol=yol), self.assertRaises(ValueError):
                    lab.main(["yatirim", str(d / "cikti"), *ek, str(d / yol)])
            with self.assertRaises(ValueError):  # Beceri klasörüne önbellek açılmaz.
                lab.main(["yatirim", str(d / "cikti"), *ek, str(ROOT / "onbellek")])
            girdi.write_text(json.dumps(degis(RAST, kaynak="saha")), encoding="utf-8")
            with self.assertRaises(ValueError):  # Geçersiz girdi klasör bile açmaz.
                lab.main(["yatirim", str(d / "cikti"), *ek, str(d / "yeni")])
            self.assertEqual({p.relative_to(d).as_posix() for p in d.rglob("*")}, {"g.json", "baska", "baska/onemli.txt", "sahte", "sahte/onbellek.json"})
            self.assertFalse((ROOT / "onbellek").exists())

    def test_komuttan_ayni_bayt(self):
        with tempfile.TemporaryDirectory() as d:
            girdi = Path(d) / "g.json"
            girdi.write_text(json.dumps(RAST, ensure_ascii=False), encoding="utf-8")
            ek = ["--dosya", str(girdi), "--yerel-izin"]
            r = [lab.main(["yatirim", str(Path(d) / ad), *ek, *o]) for ad, o in (("1", []), ("2", ["--onbellek", str(Path(d) / "o")]), ("3", ["--onbellek", str(Path(d) / "o")]))]
            self.assertEqual((r[0]["dosyalar"], r[1]["dosyalar"]), (r[1]["dosyalar"], r[2]["dosyalar"]))
            self.assertNotIn("onbellek", r[0])
            self.assertTrue(r[2]["onbellek"]["okunan"] > 0 and r[2]["onbellek"]["yazilan"] == 0)
            self.assertNotIn("onbellek", (Path(d) / "3" / "yatirim.json").read_text(encoding="utf-8"))  # Kayıt önbellekten geldiğini gizli bir farkla taşımaz.
            self.assertEqual(lab.main(["yatirim-dogrula", str(Path(d) / "3"), *ek])["deney"], r[0]["deney"])

    def test_rapor_dosyalari_anahtarda_degil(self):
        self.assertFalse({"yatirim_report.py", "yatirim_belge.py", "kip.py", "sunum.py", "cizim.py", "lab.py"} & set(onbellek.MOTOR))
        self.assertTrue(set(yatirim_report.KOD) >= {"scripts/" + x for x in onbellek.MOTOR})


if __name__ == "__main__":
    unittest.main()

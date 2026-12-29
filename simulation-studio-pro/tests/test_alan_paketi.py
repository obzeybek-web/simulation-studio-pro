"""Alan şeması, güvenli hata yolları, doldurma ve paket kilidi."""
import json
import sys
import unittest
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import alan_paketi as alan
import ic
import lab
from test_model import Ortak

S = "/sablonlar/0"
P = S + "/parametreler"
T = S + "/taslak"


def paket():
    for f in sorted((ROOT / "examples/alanlar").glob("*.json")):
        p = json.loads(f.read_bytes())
        if p["sablonlar"][0]["ad"] == "temsilci-sayisi":
            return p
    raise AssertionError("Yüzde hesabı içeren örnek bulunamadı.")


def nesneler(x):
    if isinstance(x, dict):
        yield x
        for v in x.values():
            yield from nesneler(v)
    elif isinstance(x, list):
        for v in x:
            yield from nesneler(v)


class Alan(Ortak):
    def test_ornekler(self):
        dosyalar = sorted((ROOT / "examples/alanlar").glob("*.json"))
        self.assertGreaterEqual(len(dosyalar), 2)
        for f in dosyalar:
            with self.subTest(dosya=f.name):
                p = json.loads(f.read_bytes())
                self.assertEqual(p["ad"], f.stem)
                self.assertEqual(len(p["sablonlar"]), 3)
                self.assertIsNone(alan.denetle(p))

    def test_bilinmeyen_anahtar_her_duzeyde(self):
        for sablon in paket()["sablonlar"][:2]:
            p = dict(paket(), sablonlar=[sablon])
            t = sablon["taslak"]
            t["soru"] = t["soru"].split(". ", 1)[1] + " Etiket 97."
            t["dayanak"].pop(0)
            t["varsayim"] = [dict(alan="/ufuk", neden="Örnek süre")]
            t["kullanilmayan"] = [dict(soz="Etiket 97", sira=1, neden="Etiket")]
            self.assertIsNone(alan.denetle(p))
            yollar = {id(p): "/", id(sablon): S}
            yollar.update({id(a): f"{P}/{i}" for i, a in enumerate(sablon["parametreler"])})
            for i, x in enumerate(list(nesneler(p))):
                yol = yollar.get(id(x), T)
                for ad in ("05321234567", "0", "Sakli/Alan", "Sakli~Alan", "/0532~1", "~0/17"):
                    with self.subTest(tur=t["sema"], nesne=i, anahtar=ad):
                        x[ad] = {"GizliAnahtar": 17}
                        try:
                            self.assertEqual(alan.denetle(p), yol)
                            s = ic.calistir(["kutuphane", "--alan",
                                            self.yaz(p, "SakliDosya.json"), "--yerel-izin"])
                            self.assertEqual((s.kod, s.hata, s.onay_ekrani, s.dosyalar), (0, "", 0, []))
                            self.assertEqual(s.yapi, dict(sema="kutuphane-1", komut="kutuphane",
                                alan_dosyasi=dict(durum="bozuk", yer=yol, sablon=0)))
                            self.assertNotRegex(s.ekran, "GizliAnahtar|Sakli|05321234567")
                        finally:
                            del x[ad]

    def test_derin_girdi(self):
        for n in (900, 5000):
            with self.subTest(kat=n), self.motor_calismaz():
                p = paket()
                kaynak = p["sablonlar"][0]["taslak"]["model"]["kaynaklar"][0]
                kaynak["vardiya"] = "DERIN"
                raw = json.dumps(p).encode().replace(
                    b'"DERIN"', b"[" * n + b'{"Sakli/987~":1}' + b"]" * n)
                x = 1
                for _ in range(n):
                    x = [x]
                kaynak["vardiya"] = x
                self.assertEqual(alan.denetle(p), T)
                yol = self.yaz(raw, "SakliDosya.json")
                try:
                    json.loads(raw)
                except RecursionError:
                    kod = 2
                else:
                    kod = 0
                s = ic.calistir(["kutuphane", "--alan", yol, "--yerel-izin"])
                self.assertEqual((s.kod, s.onay_ekrani, s.dosyalar), (kod, 0, []))
                if kod == 0:
                    self.assertEqual(s.yapi["alan_dosyasi"], dict(durum="bozuk", yer=T, sablon=0))
                self.assertNotRegex(s.ekran + s.hata, "Sakli|Traceback|RecursionError")

    def test_sayi_turu_ve_sinirlar(self):
        for i, k, x in (
            (0, "alt", True), (0, "alt", 1.5), (0, "ust", 1000001),
            (0, "varsayilan", False), (0, "varsayilan", 2.5),
            (0, "alt", -1), (0, "ust", 0), (0, "varsayilan", 6),
            (1, "alt", -0.001), (1, "ust", 1000000.001),
            (1, "varsayilan", 1.1234), (1, "varsayilan", True),
            (1, "alt", float("nan")), (1, "ust", float("inf")),
            (1, "varsayilan", float("nan")),
        ):
            with self.subTest(i=i, alan=k, deger=x):
                p = paket()
                p["sablonlar"][0]["parametreler"][i][k] = x
                self.assertEqual(alan.denetle(p), f"{P}/{i}/{k}")
        for tur, x in (("tam", 50), ("ondalik", 1.125)):
            p = paket()
            s = p["sablonlar"][1]
            s["parametreler"][2].update(tur=tur, alt=0, ust=1000000, varsayilan=x)
            self.assertIsNone(alan.denetle(dict(p, sablonlar=[s])))

    def test_yer_tutucu_ve_ust_sinir_denetimi(self):
        for nerede, yol in (("soru", T + "/soru"), ("kaynak", T),
                            ("hesap", P + "/0/ad"), ("ust", T)):
            with self.subTest(nerede=nerede):
                p = paket()
                s = p["sablonlar"][0]
                t = s["taslak"]
                if nerede == "soru":
                    t["soru"] += " {tanimsiz}"
                elif nerede == "kaynak":
                    t["model"]["kaynaklar"][0]["ad"] = "{temsilci}"
                elif nerede == "hesap":
                    for d in t["dayanak"]:
                        d["hesap"] = d["hesap"].replace("{temsilci}", "3")
                else:
                    s["parametreler"][0]["ust"] = 1000
                self.assertEqual(alan.denetle(p), yol)

    def test_doldurma_kesir_ve_tam_sayi(self):
        s = paket()["sablonlar"][0]
        once = deepcopy(s)
        t = alan.doldur(s, dict(temsilci=4, aralik=1.125, sure=6.0, hedef=17))
        self.assertEqual(s, once)
        self.assertIn("Çağrı aralığı ortalama 1,125 dakika", t["soru"])
        self.assertNotIn("{", t["soru"])
        self.assertEqual(t["dayanak"][1]["soz"], "Çağrı aralığı ortalama 1,125 dakika")
        self.assertEqual([d["hesap"] for d in t["dayanak"]],
                         ["120", "1.125", "6", "3", "4", "4", "4+1", "17/100"])
        m = t["model"]
        self.assertEqual(m["turler"][0]["gelis"]["ortalama"], 1.125)
        self.assertEqual(m["kisitlar"][0]["deger"], 0.17)
        self.assertEqual(m["karar"]["secenekler"], [4, 5])
        for x in [m["kaynaklar"][0]["adet"], m["turler"][0]["sure"][0]["ortalama"],
                  *m["karar"]["secenekler"]]:
            self.assertIs(type(x), int)
        for deger in (True, float("nan"), 1.0001, 0.999, 4.001):
            with self.subTest(deger=deger), self.assertRaises(ValueError):
                alan.doldur(s, {"aralik": deger})

    def test_arama_yolu(self):
        s = paket()["sablonlar"][1]
        t = alan.doldur(s, dict(maliyet=750, hedef=0.375))
        self.assertEqual(t["arama"]["kararlar"][0]["maliyet"], 750)
        self.assertIs(type(t["arama"]["kararlar"][0]["maliyet"]), int)
        self.assertEqual(t["arama"]["hedefler"][0]["deger"], 0.375)
        self.assertIn("0,375 dakika", t["soru"])

    def test_kilitsiz_ve_degistirilmis(self):
        klasor = self.k / "examples/alanlar"
        klasor.mkdir(parents=True)
        (self.k / "references").mkdir()
        kilit = []
        for ad in ("sabit", "sakliyeni", "saklidegisen"):
            f = klasor / (ad + ".json")
            raw = json.dumps(dict(paket(), ad=ad, baslik=ad)).encode()
            f.write_bytes(raw + (b" " if ad == "saklidegisen" else b""))
            if ad != "sakliyeni":
                kilit.append(dict(file=f.relative_to(self.k).as_posix(), sha256=sha256(raw).hexdigest()))
        self.yaz(dict(files=kilit), "references/lock.json")
        with mock.patch.object(lab, "ROOT", self.k), self.motor_calismaz():
            ps, n = alan.paketler()
            self.assertEqual(([p["ad"] for p in ps], n), (["sabit"], 2))
            s = ic.calistir(["kutuphane"])
            self.assertEqual((s.kod, s.yapi["kilitsiz"]), (0, 2))
            self.assertEqual([p["ad"] for p in s.yapi["alanlar"]], ["sabit"])
            self.assertNotIn("sakli", s.ekran + s.hata)
            for ad in ("sakliyeni", "saklidegisen"):
                s = ic.calistir(["kutuphane-kur", "--sablon", ad + "/temsilci-sayisi",
                                 "--cikti", self.k / "sonuc"])
                self.durdu(s, ileti="Şablon bulunamadı")
                self.assertNotIn(ad, s.hata)
                self.assertFalse((self.k / "sonuc").exists())


if __name__ == "__main__":
    unittest.main()

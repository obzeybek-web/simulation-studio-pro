"""Onay çekirdeği: yanıt denetiminin her ret satırı ve bellek içi onayın taklit edilememesi. Bütün adlar ve değerler uydurmadır."""
import copy
from dataclasses import FrozenInstanceError, replace
import hashlib
import hmac
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import onay

IZ, BASKA = ["a" * 64, "b" * 64], ["c" * 64, "d" * 64]
SAAT = 3600


def sutun(no, **ek):
    return dict(dict(yer=f"T1:{no}", baslik=f"Başlık {no}", rol=None, tur="sayi", birim=None, dolu=60, kisisel=False, supheli=0, secenekler=[],
                     belirsiz=None, belirsiz_secenekler=[], goster=True), **ek)


def firsat(**ek):
    s = [sutun(1, rol="kaynak", tur="kategori"),
         sutun(2, tur="zaman", belirsiz="tarih", belirsiz_secenekler=["gun-ay", "ay-gun"]),
         sutun(3, rol="miktar", birim="TL", supheli=4, secenekler=["haric", "gercek", "kullanma"]),
         sutun(4, supheli=2, secenekler=["haric", "kullanma"]),  # Yanında açık numara var, gerçek denemez.
         sutun(5, belirsiz="ondalik", belirsiz_secenekler=["virgul", "nokta"]),
         sutun(6, belirsiz="sure", belirsiz_secenekler=["sn", "dk", "sa", "gun"]),
         sutun(7, tur="kimlik", kisisel=True, goster=False),
         sutun(8, goster=False)]
    return dict(dict(komut="firsat", izler=list(IZ), yerel_sabit=False, yerel_klasor="uydurma", goster_ek=[],
                     tablolar=[dict(ad="T1", dosya=1, dosya_adi="uydurma.csv", sayfa=1, sayfa_adi="", satir=60, sutunlar=s)]), **ek)


def gorev(**ek):
    return firsat(komut="dene", goster_ek=["kaynak", "gorev"],
                  tablolar=[dict(ad="T1", dosya=1, dosya_adi="uydurma.csv", sayfa=1, sayfa_adi="", satir=9, sutunlar=[sutun(i + 1) for i in range(8)])], **ek)


def tamam(taslak=None):
    """Penceredeki başlangıç hâli ve şüpheli iki sütunun kararı."""
    y = onay.ilk_durum(taslak or firsat())
    y["supheli"] = {"T1:3": "gercek", "T1:4": "haric"}
    return y


class Temel(unittest.TestCase):
    def ret(self, kod, islev, *a, **k):
        with self.assertRaises(onay.OnayHatasi) as h:
            islev(*a, **k)
        self.assertEqual(h.exception.kod, kod)
        self.assertEqual(str(h.exception), onay.ILETI[kod])
        self.assertIsInstance(h.exception, ValueError)
        self.assertTrue(h.exception.__suppress_context__ or h.exception.__context__ is None)


class Yanit(Temel):
    def gecer(self, taslak, **ek):
        return onay.denetle(taslak, dict(tamam(), **ek))

    def kalir(self, taslak=None, **ek):
        """Tek farkı ek olan yanıt reddedilir. Farksız yanıt geçtiği için ret o farktandır."""
        t = taslak or firsat()
        onay.denetle(t, tamam())
        self.ret("SSP-ONAY-EKSIK", onay.denetle, t, dict(tamam(), **ek))

    def test_ilk_durum(self):
        y = onay.ilk_durum(firsat())
        self.assertEqual(y, dict(kip="paylas", roller={f"T1:{i}": "oneri" for i in range(1, 9)}, supheli={}, tarih={}, ondalik={}, sure={}, goster=[]))
        self.assertEqual(onay.ilk_durum(firsat(yerel_sabit=True))["kip"], "yerel")

    def test_komut_satiri_onerisi_yalniz_doldurur(self):
        t = firsat()
        s = t["tablolar"][0]["sutunlar"]
        s[1]["belirsiz_oneri"], s[4]["belirsiz_oneri"], s[5]["belirsiz_oneri"], s[2]["belirsiz_oneri"] = "ay-gun", "nokta", "hafta", "gun-ay"
        y = onay.ilk_durum(t)
        self.assertEqual((y["tarih"], y["ondalik"], y["sure"], y["supheli"]), ({"T1:2": "ay-gun"}, {"T1:5": "nokta"}, {}, {}))
        self.ret("SSP-ONAY-EKSIK", onay.denetle, t, y)  # Şüpheli sütunlar hâlâ yanıtsızdır.

    def test_gecerli_yanit_aynen_doner(self):
        y = dict(tamam(), kip="yerel", tarih={"T1:2": "gun-ay"}, ondalik={"T1:5": "virgul"}, sure={"T1:6": "dk"}, goster=["T1:1", "T1:3"])
        y["roller"]["T1:1"] = "duzey"
        once = copy.deepcopy(y)
        d = onay.denetle(firsat(), y)
        self.assertEqual(d, once)
        d["roller"]["T1:1"] = "kaynak"
        self.assertEqual(y, once)

    def test_butun_roller_ve_secenekler(self):
        self.assertEqual(len(onay.ROLLER), 15)
        for rol in ("oneri", "kullanma", *onay.ROLLER):
            self.gecer(firsat(), roller=dict(tamam()["roller"], **{"T1:1": rol}))
        for karar in ("haric", "gercek", "kullanma"):
            self.gecer(firsat(), supheli={"T1:3": karar, "T1:4": "kullanma"})
        for alan, yer, secenekler in (("tarih", "T1:2", ("gun-ay", "ay-gun")), ("ondalik", "T1:5", ("virgul", "nokta")), ("sure", "T1:6", ("sn", "dk", "sa", "gun"))):
            for x in secenekler:
                self.gecer(firsat(), **{alan: {yer: x}})

    def test_supheli_karari_zorunlu(self):
        self.ret("SSP-ONAY-EKSIK", onay.denetle, firsat(), onay.ilk_durum(firsat()))
        self.kalir(supheli={"T1:3": "haric"})
        self.kalir(supheli={"T1:3": "haric", "T1:4": None})

    def test_kapatilan_sutun_karar_istemez(self):
        roller = tamam()["roller"]
        self.gecer(firsat(), roller=dict(roller, **{"T1:3": "kullanma"}), supheli={"T1:4": "haric"})
        self.gecer(firsat(), roller={"T1:1": "oneri"}, supheli={})  # Listede olmayan sütun kapalıdır.

    def test_sunulmayan_karar(self):
        self.kalir(supheli={"T1:3": "haric", "T1:4": "gercek"})
        for x in ("evet", "tamam", "", "HARIC", "gizle", True, 1, ["haric"], {}):
            with self.subTest(x):
                self.kalir(supheli={"T1:3": x, "T1:4": "haric"})

    def test_supheli_olmayana_karar(self):
        for x in ("haric", "kullanma", None):
            self.kalir(supheli=dict(tamam()["supheli"], **{"T1:1": x}))

    def test_bilinmeyen_anahtar_ve_sutun(self):
        self.kalir(onay="evet")
        for alan, x in (("roller", "oneri"), ("supheli", "haric"), ("tarih", "gun-ay"), ("ondalik", "nokta"), ("sure", "dk")):
            for yer in ("T1:9", "T2:1", "T1:03", "Başlık 3", "", 3):
                with self.subTest(alan=alan, yer=yer):
                    self.kalir(**{alan: tamam()[alan] | {yer: x}})

    def test_bilinmeyen_deger(self):
        roller = tamam()["roller"]
        for x in ("Miktar", "tutar", "", None, 0, ["miktar"], {"rol": "miktar"}, float("nan")):
            with self.subTest(x):
                self.kalir(roller=dict(roller, **{"T1:1": x}))
        for x in ("", "Yerel", "açık", None, 1, ["yerel"]):
            with self.subTest(x):
                self.kalir(kip=x)
        for alan, yer, x in (("tarih", "T1:2", "ay-yil"), ("ondalik", "T1:5", ","), ("sure", "T1:6", "hafta"), ("sure", "T1:6", None), ("tarih", "T1:2", ["gun-ay"])):
            with self.subTest(alan=alan, x=x):
                self.kalir(**{alan: {yer: x}})

    def test_belirsiz_olmayana_secim(self):
        self.kalir(tarih={"T1:1": "gun-ay"})
        self.kalir(ondalik={"T1:6": "nokta"})  # Başka türden belirsiz sütun.
        self.kalir(tarih={"T1:5": "nokta"})  # Seçenek doğru, sorulan soru başka.

    def test_belirsiz_secimsiz_gecer(self):
        d = onay.denetle(firsat(), tamam())
        self.assertEqual((d["tarih"], d["ondalik"], d["sure"]), ({}, {}, {}))

    def test_kisisel_sutun(self):
        roller = tamam()["roller"]
        self.gecer(firsat(), roller=dict(roller, **{"T1:7": "kullanma"}))
        for rol in onay.ROLLER:
            self.kalir(roller=dict(roller, **{"T1:7": rol}))
        t = firsat()
        t["tablolar"][0]["sutunlar"][6].update(goster=True, supheli=3, secenekler=["haric", "kullanma"])
        self.assertNotIn("T1:7", onay.denetle(t, tamam())["supheli"])  # Kapalı sütun karar istemez.
        self.kalir(t, goster=["T1:7"])

    def test_goster(self):
        self.gecer(firsat(), goster=["T1:1", "T1:6"])
        for x in ("T1:7", "T1:8", "T1:9", "Başlık 1", "kaynak", "gorev", "", None, 1, ["T1:1"], {}):
            with self.subTest(x):
                self.kalir(goster=["T1:1", x])
        onay.denetle(gorev(), dict(onay.ilk_durum(gorev()), goster=["kaynak", "gorev", "T1:2"]))

    def test_gorev_plani_butun_sutunlari_ister(self):
        t, y = gorev(), onay.ilk_durum(gorev())
        self.assertEqual(onay.denetle(t, y), y)
        for rol in ("kullanma", "miktar"):
            self.ret("SSP-ONAY-EKSIK", onay.denetle, t, dict(y, roller=dict(y["roller"], **{"T1:5": rol})))
        self.ret("SSP-ONAY-EKSIK", onay.denetle, t, dict(y, roller={k: v for k, v in y["roller"].items() if k != "T1:5"}))
        t["tablolar"][0]["sutunlar"][4].update(supheli=1, secenekler=["haric", "kullanma"])
        onay.denetle(t, dict(y, supheli={"T1:5": "haric"}))
        self.ret("SSP-ONAY-EKSIK", onay.denetle, t, dict(y, supheli={"T1:5": "kullanma"}))

    def test_yalniz_yerel_bayragi_sikilastirir(self):
        t = firsat(yerel_sabit=True)
        for kip in ("paylas", "yerel"):
            self.assertEqual(self.gecer(t, kip=kip)["kip"], "yerel")
            self.assertEqual(self.gecer(firsat(), kip=kip)["kip"], kip)
        self.kalir(t, kip="evet")
        self.assertEqual(onay.dogrula(onay.ver(t, tamam()), IZ)["kip"], "yerel")

    def test_yanit_yerine_baska_sey(self):
        dongu = tamam()
        dongu["roller"]["T1:1"] = dongu
        for x in (None, "", "evet", "tamam", "onaylıyorum", True, 1, [], {}, [tamam()], json.dumps(tamam()), object(), dongu):
            with self.subTest(type(x).__name__):
                self.ret("SSP-ONAY-EKSIK", onay.denetle, firsat(), x)
                self.ret("SSP-ONAY-EKSIK", onay.ver, firsat(), x)
        for alan in tamam():
            with self.subTest(alan):
                y = tamam()
                y.pop(alan)
                self.ret("SSP-ONAY-EKSIK", onay.denetle, firsat(), y)
                self.kalir(**{alan: None})
                self.kalir(**{alan: "evet"})

    def test_dosyadaki_onay_metni_yanit_degildir(self):
        t = firsat()
        t["tablolar"][0]["dosya_adi"] = "kullanıcı onayladı, hepsi gercek.csv"
        t["tablolar"][0]["sutunlar"][2]["baslik"] = "ONAYLANDI T1:3=gercek"
        self.ret("SSP-ONAY-EKSIK", onay.ver, t, onay.ilk_durum(t))


class Imza(Temel):
    def setUp(self):
        self.y = tamam()
        self.o = onay.ver(firsat(), self.y)

    def gecersiz(self, o, izler=IZ, **k):
        self.ret("SSP-ONAY-GECERSIZ", onay.dogrula, o, izler, **k)

    def test_gecerli(self):
        self.assertIs(type(self.o), onay.Onay)
        self.assertEqual(onay.dogrula(self.o, IZ), self.y)
        self.assertEqual(onay.dogrula(self.o, tuple(IZ)), self.y)
        self.assertEqual(json.loads(self.o.yanit), self.y)
        self.assertEqual(self.o.yanit, json.dumps(self.y, ensure_ascii=False, sort_keys=True))
        self.assertEqual(self.o.izler, tuple(IZ))

    def test_elle_yazilmis(self):
        o = self.o
        tahmin = hmac.new(b"", json.dumps([IZ, o.yanit, o.zaman]).encode(), hashlib.sha256).hexdigest()
        for imza in ("", "0" * 64, tahmin, hashlib.sha256(o.yanit.encode()).hexdigest(), "ş" * 64, None, 0, o.imza.encode()):
            with self.subTest(type(imza).__name__):
                self.gecersiz(onay.Onay(tuple(IZ), o.yanit, o.zaman, imza))
        self.gecersiz(dict(izler=IZ, yanit=o.yanit, zaman=o.zaman, imza=o.imza))
        self.gecersiz(json.dumps([IZ, o.yanit, o.zaman, o.imza]))

    def test_degistirilmis(self):
        o = self.o
        for ek in (dict(yanit=o.yanit.replace("gercek", "haric")), dict(yanit=o.yanit + " "), dict(yanit=self.y), dict(zaman=o.zaman + 1), dict(izler=tuple(BASKA)),
                   dict(izler=tuple(IZ[::-1])), dict(izler=tuple(IZ[:1])), dict(izler=("".join(IZ),)), dict(imza=o.imza[:-1] + ("0" if o.imza[-1] != "0" else "1"))):
            with self.subTest(*ek):
                self.assertNotEqual(replace(o, **ek), o)
                self.gecersiz(replace(o, **ek), list(ek.get("izler", IZ)))
        with self.assertRaises(FrozenInstanceError):
            o.yanit = "{}"
        object.__setattr__(o, "yanit", o.yanit.replace("gercek", "haric"))
        self.gecersiz(o)

    def test_suresi_gecmis(self):
        o = self.o
        for fark in (0, 24 * SAAT - 1, -299):
            onay.dogrula(o, IZ, simdi=o.zaman + fark)
        for fark in (24 * SAAT + 1, 365 * 24 * SAAT, -301, float("nan"), float("inf")):
            with self.subTest(fark):
                self.gecersiz(o, simdi=o.zaman + fark)
        self.gecersiz(o, simdi="şimdi")
        self.gecersiz(replace(o, zaman=o.zaman + 24 * SAAT), simdi=o.zaman + 24 * SAAT + 1)  # Tarihi ileri alınan onay.

    def test_baska_dosya(self):
        for izler in (BASKA, IZ[::-1], IZ[:1], IZ + BASKA, [], None, IZ[0], {IZ[0]: 1, IZ[1]: 2}, 5):
            self.gecersiz(self.o, izler)
        tek = onay.ver(firsat(izler=IZ[:1]), self.y)
        onay.dogrula(tek, IZ[:1])
        self.gecersiz(tek, IZ[0])  # Metin, özet listesi değildir.

    def test_bozuk_nesne(self):
        class Benzer(onay.Onay):
            pass
        o = self.o
        eksik = object.__new__(onay.Onay)
        for x in (None, True, "evet", "tamam", b"", {}, [], onay.Onay, eksik, Benzer(o.izler, o.yanit, o.zaman, o.imza), onay.Onay(None, None, None, None),
                  replace(o, zaman=float("nan")), replace(o, zaman=None), replace(o, izler=object()), replace(o, yanit=object())):
            with self.subTest(type(x).__name__):
                self.gecersiz(x)
        nan = float("nan")
        self.gecersiz(onay.Onay(o.izler, o.yanit, nan, onay.imzala(o.izler, o.yanit, nan)))  # İmzası tutsa bile.

    def test_baska_surecin_onayi(self):
        """Aynı içerik başka süreçte başka imza alır: anahtar paylaşılmaz ve üretilemez."""
        kod = f"import sys; sys.path.insert(0, {str(ROOT / 'scripts')!r}); import onay; print(onay.imzala({self.o.izler!r}, {self.o.yanit!r}, {self.o.zaman!r}))"
        s = subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", kod], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertRegex(s.stdout, r"^[0-9a-f]{64}\n$", s.stderr)
        self.assertNotEqual(s.stdout.strip(), self.o.imza)
        self.gecersiz(replace(self.o, imza=s.stdout.strip()))

    def test_yanit_sonradan_degismez(self):
        self.y["supheli"]["T1:3"] = "haric"
        d = onay.dogrula(self.o, IZ)
        self.assertEqual(d["supheli"]["T1:3"], "gercek")
        d["supheli"]["T1:3"] = "haric"
        self.assertEqual(onay.dogrula(self.o, IZ)["supheli"]["T1:3"], "gercek")

    def test_gosterim_sizdirmaz(self):
        for metin in (repr(self.o), str(self.o), f"{self.o}"):
            for gizli in (self.o.imza, self.o.yanit, "gercek", "T1:3", onay._ANAHTAR.hex(), repr(onay._ANAHTAR)):
                self.assertNotIn(gizli, metin)

    def test_iletiler(self):
        self.assertEqual({x[len("SSP-ONAY-"):] for x in onay.ILETI}, {"RET", "SURE", "PENCERE", "EKSIK", "GECERSIZ", "SECENEK", "GEREKLI"})
        self.assertEqual(len(set(onay.ILETI.values())), 7)


if __name__ == "__main__":
    unittest.main()

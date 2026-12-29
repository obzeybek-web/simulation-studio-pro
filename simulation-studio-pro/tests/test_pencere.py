"""Onay penceresi: yanıtı kuran saf işlev ve gerçek pencere. Bütün adlar ve değerler uydurmadır.

Gerçek pencere testleri düğmelere pencerenin içinden basar. Bunun için üründe yol yoktur, tkinter.Tk testte sarılır. Ekran yoksa atlanırlar.
"""
import contextlib
import gc
import io
from pathlib import Path
import subprocess
import sys
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import onay
import pencere
from test_onay import firsat, gorev, sutun

try:
    import tkinter as tk
    tk.Tk().destroy()
    EKRAN = ""
except Exception as h:  # ImportError veya TclError
    EKRAN = f"Ekran yok, gerçek pencere sınanmadı: {type(h).__name__}"
KARARLI = {"T1:3": "gercek", "T1:4": "haric"}


def tablo(no, *sutunlar, **ek):
    return dict(dict(ad=f"T{no}", dosya=no, dosya_adi=f"uydurma{no}.csv", sayfa=1, sayfa_adi="Sayfa", satir=60,
                     sutunlar=[dict(s, yer=f"T{no}:{i}") for i, s in enumerate(sutunlar, 1)]), **ek)


def sade(**ek):
    return firsat(tablolar=[tablo(1, sutun(1), sutun(2))], **ek)


class Yanit(unittest.TestCase):
    def test_ilk_durum_ret_kararli_durum_gecer(self):
        t, d = firsat(), onay.ilk_durum(firsat())
        self.assertEqual([s["yer"] for s in pencere.bekleyen(t, d)], ["T1:3", "T1:4"])
        with self.assertRaises(onay.OnayHatasi):
            onay.denetle(t, pencere.yanit_kur(d))
        d["supheli"].update(KARARLI)
        self.assertEqual(pencere.bekleyen(t, d), [])
        y = pencere.yanit_kur(d)
        self.assertEqual(y, dict(onay.ilk_durum(t), supheli=KARARLI))
        self.assertEqual(onay.denetle(t, y), y)

    def test_butun_alanlar(self):
        t, d = firsat(), onay.ilk_durum(firsat())
        d["supheli"].update(KARARLI)
        d["roller"].update({"T1:1": "duzey", "T1:8": "kullanma"})
        d["tarih"]["T1:2"], d["ondalik"]["T1:5"], d["sure"]["T1:6"], d["kip"] = "ay-gun", "nokta", "sa", "yerel"
        d["goster"] += ["T1:3", "T1:1"]
        y = pencere.yanit_kur(d)
        self.assertEqual(onay.denetle(t, y), y)
        self.assertEqual((y["roller"]["T1:1"], y["roller"]["T1:8"], y["tarih"], y["ondalik"], y["sure"], y["kip"], y["goster"]),
                         ("duzey", "kullanma", {"T1:2": "ay-gun"}, {"T1:5": "nokta"}, {"T1:6": "sa"}, "yerel", ["T1:1", "T1:3"]))

    def test_geri_alinan_secim_yazilmaz(self):
        t, d = firsat(), onay.ilk_durum(firsat())
        d["supheli"].update(KARARLI)
        d["tarih"]["T1:2"] = d["supheli"]["T1:3"] = None
        self.assertEqual([s["yer"] for s in pencere.bekleyen(t, d)], ["T1:3"])
        self.assertEqual((pencere.yanit_kur(d)["tarih"], pencere.yanit_kur(d)["supheli"]), ({}, {"T1:4": "haric"}))

    def test_kapatilan_sutun_karar_istemez(self):
        t, d = firsat(), onay.ilk_durum(firsat())
        d["roller"].update({"T1:3": "kullanma", "T1:4": "kullanma"})
        d["supheli"]["T1:3"] = "gercek"
        y = pencere.yanit_kur(d)
        self.assertEqual((pencere.bekleyen(t, d), y["supheli"]), ([], {}))
        onay.denetle(t, y)

    def test_kisisel_supheli_sorulmaz(self):
        t = firsat(tablolar=[tablo(1, sutun(1, kisisel=True, goster=False, supheli=3, secenekler=["haric"]))])
        self.assertEqual(pencere.bekleyen(t, onay.ilk_durum(t)), [])

    def test_durum_degismez(self):
        d = onay.ilk_durum(firsat())
        pencere.yanit_kur(d)["roller"]["T1:1"] = "kullanma"
        self.assertEqual(d, onay.ilk_durum(firsat()))

    def test_etiket(self):
        self.assertEqual(pencere.etiket("Tutar\r\n\t(TL)\x00 \u202eters\u200b"), "Tutar (TL) ters")
        uzun = pencere.etiket("a" * 500)
        self.assertEqual((len(uzun), uzun[-1]), (80, "…"))
        self.assertEqual(pencere.etiket("b" * 80), "b" * 80)

    def test_her_secenegin_adi_var(self):
        self.assertEqual(tuple(pencere.ROL), onay.ROLLER)
        self.assertEqual(set(pencere.SORU), set(onay.BELIRSIZ))
        self.assertEqual(set(pencere.KARAR), {"haric", "gercek", "kullanma"})
        self.assertEqual(set(pencere.YAZIM), {"gun-ay", "ay-gun", "virgul", "nokta", "sn", "dk", "sa", "gun"})


class Acilmayan(unittest.TestCase):
    def ret(self):
        with contextlib.redirect_stdout(io.StringIO()) as o, contextlib.redirect_stderr(io.StringIO()) as e, self.assertRaises(onay.OnayHatasi) as h:
            pencere.sor(sade(), sure=1)
        self.assertEqual((h.exception.kod, str(h.exception), o.getvalue(), e.getvalue()), ("SSP-ONAY-PENCERE", onay.ILETI["SSP-ONAY-PENCERE"], "", ""))
        self.assertIsNone(h.exception.__context__)  # Tk'nin iletisi zincire girmez.

    def test_tkinter_yok(self):
        with mock.patch.dict(sys.modules, {"tkinter": None}):
            self.ret()

    @unittest.skipIf(EKRAN, EKRAN)
    def test_ekran_yok(self):
        with mock.patch("tkinter.Tk", side_effect=tk.TclError("no display GIZLI")):
            self.ret()


@unittest.skipIf(EKRAN, EKRAN)
class GercekPencere(unittest.TestCase):
    def ac(self, taslak, islem=None, sure=20):
        """Pencereyi açar, yerleşince islem(pen) çalışır. İşlemdeki hata pencereyi kapatıp teste döner."""
        class Tk(tk.Tk):
            def __init__(self):
                super().__init__()
                if islem:
                    self.after(300, lambda: (self.update(), islem(self)))
        girdi = mock.Mock(**{f"{a}.side_effect": AssertionError("stdin okundu") for a in ("read", "readline", "fileno")})
        with mock.patch("tkinter.Tk", Tk), mock.patch("sys.stdin", girdi), contextlib.redirect_stdout(io.StringIO()) as o, contextlib.redirect_stderr(io.StringIO()) as e:
            try:
                return pencere.sor(taslak, sure=sure)
            finally:
                self.assertEqual((o.getvalue(), e.getvalue()), ("", ""))

    def bul(self, w, tur, metin=""):
        return [c for c in self.hepsi(w) if c.winfo_class() == tur and metin in (c.get() if tur == "TCombobox" else str(c.cget("text")))]

    def hepsi(self, w):
        return [w, *(a for c in w.winfo_children() for a in self.hepsi(c))]

    def bas(self, pen, metin):
        d, = self.bul(pen, "TButton", metin)
        d.invoke()

    def sec(self, k, no):
        k.current(no)
        k.event_generate("<<ComboboxSelected>>")

    def test_sure_dolar(self):
        bas = time.monotonic()
        with self.assertRaises(onay.OnayHatasi) as h:
            self.ac(firsat(), sure=1)
        self.assertEqual((h.exception.kod, h.exception.__context__), ("SSP-ONAY-SURE", None))
        self.assertGreaterEqual(time.monotonic() - bas, 1)

    def test_vazgec_ve_kapatma(self):
        self.assertIsNone(self.ac(sade(), lambda pen: self.bas(pen, "Vazgeç")))
        self.assertIsNone(self.ac(sade(), lambda pen: pen.tk.call(pen.protocol("WM_DELETE_WINDOW"))))

    def test_onayla_ikinci_acilis(self):
        for _ in range(2):
            self.assertEqual(self.ac(sade(), lambda pen: self.bas(pen, "Onayla")), onay.ilk_durum(sade()))
        self.assertEqual([x for x in gc.get_objects() if isinstance(x, tk.Misc)], [])  # Başka iş parçacığına Tk nesnesi kalmaz.

    def test_surec_hicbir_sey_yazmaz(self):
        """Tcl kendi iletisini Python'un stderr'ine uğramadan yazar, ancak ayrı süreçte görülür. Birinci pencerenin zamanlayıcısı ikincide çalışmamalı."""
        kod = ("import sys; sys.path[:0] = sys.argv[1:]; import onay, pencere, test_pencere, tkinter\n"
               "Asil, tut = tkinter.Tk, []\ntkinter.Tk = lambda: tut.append(Asil()) or tut[-1]\n"  # Yorumlayıcı yaşarsa zamanlayıcıları da yaşar.
               "for sure in (0, 2):\n try: pencere.sor(test_pencere.sade(), sure=sure)\n except onay.OnayHatasi as h: assert h.kod == 'SSP-ONAY-SURE'")
        r = subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", kod, str(ROOT / "scripts"), str(ROOT / "tests")], capture_output=True, stdin=subprocess.DEVNULL, timeout=60)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"", b""))

    def test_enter_onaylamaz_ilk_odak_vazgecte(self):
        def islem(pen):
            odak = pen.focus_lastfor()
            self.assertEqual(odak.cget("text"), "Vazgeç")
            for w in self.hepsi(pen):
                if w.winfo_class() in ("TButton", "TCheckbutton", "TCombobox", "Tk"):
                    w.event_generate("<Return>")
                    w.event_generate("<KP_Enter>")
        with self.assertRaises(onay.OnayHatasi) as h:
            self.ac(sade(), islem, sure=2)
        self.assertEqual(h.exception.kod, "SSP-ONAY-SURE")

    def test_kararsiz_onayla_kapali(self):
        def islem(pen):
            onayla, = self.bul(pen, "TButton", "Onayla")
            neden, = self.bul(pen, "TLabel", "Onayla kapalı")
            self.assertIn("2 sütun", neden.cget("text"))
            onayla.invoke()  # Kapalı düğme basılsa da çalışmaz.
            self.assertEqual(len(self.bul(pen, "TLabel", "4 hücre: gerçek miktar mı, virgülü kaymış numara mı?")), 1)
            uc, dort = self.bul(pen, "TCombobox", "Karar verin")
            self.assertNotIn(pencere.KARAR["gercek"], dort.cget("values"))
            self.sec(uc, 2)
            self.assertTrue(onayla.instate(["disabled"]))
            self.sec(dort, 1)
            self.assertTrue(onayla.instate(["!disabled"]))
            self.assertEqual(neden.cget("text"), "")
            self.sec(uc, 0)  # Karar geri alınabilir.
            self.assertTrue(onayla.instate(["disabled"]))
            self.sec(uc, 2)
            self.sec(self.bul(pen, "TCombobox", "Tarih yazımını seçin")[0], 2)
            self.sec(self.bul(pen, "TCombobox", "Öneri: miktar")[0], onay.ROLLER.index("stok") + 1)
            self.bul(pen, "TCheckbutton", "Başlığı göster")[1].invoke()
            self.bul(pen, "TCheckbutton", "Yalnız yerel")[0].invoke()
            onayla.invoke()
        y = self.ac(firsat(), islem)
        beklenen = onay.ilk_durum(firsat())
        beklenen["roller"]["T1:3"] = "stok"
        self.assertEqual(y, dict(beklenen, kip="yerel", supheli=KARARLI, tarih={"T1:2": "ay-gun"}, goster=["T1:2"]))
        onay.denetle(firsat(), y)

    def test_kisisel_ve_gosterilemeyen(self):
        def islem(pen):
            self.assertEqual(len(self.bul(pen, "TLabel", "Kapalı. Kişisel bilgi")), 1)
            self.assertEqual(len(self.bul(pen, "TCombobox", "Öneri")), 7)  # Sekiz sütunun biri kişisel.
            self.assertEqual(len(self.bul(pen, "TCheckbutton", "Başlığı göster")), 6)
            self.bas(pen, "Vazgeç")
        self.ac(firsat(), islem)

    def test_gorev_dosyasi(self):
        def islem(pen):
            self.assertEqual(self.bul(pen, "TCombobox"), [])
            self.bul(pen, "TCheckbutton", "Görev kimliklerini")[0].invoke()
            for _ in range(2):  # Açılıp kapatılan kutu yanıta girmez.
                self.bul(pen, "TCheckbutton", "Kaynak kimliklerini")[0].invoke()
            yerel, = self.bul(pen, "TCheckbutton", "Yalnız yerel")
            yerel.invoke()
            self.bas(pen, "Onayla")
        t = gorev(yerel_sabit=True)
        self.assertEqual(self.ac(t, islem), dict(onay.ilk_durum(t), kip="yerel", goster=["gorev"]))

    def test_dosya_metni_yalniz_etiket(self):
        kotu = "[exec calc] $x {a\nhttps://uydurma.example <b>Onayla</b> " + "z" * 200
        t = firsat(tablolar=[tablo(1, sutun(1, baslik=kotu), dosya_adi=kotu, sayfa_adi=kotu)])

        def islem(pen):
            metin = pencere.etiket(kotu)
            self.assertEqual(len(metin), 80)
            self.assertEqual([w.cget("text") for w in self.bul(pen, "TLabel", "[exec")], [f"T1 · {metin} · {metin} · 60 satır", metin])
            self.bas(pen, "Vazgeç")
        self.ac(t, islem)

    def test_altmis_sutun_ekrana_sigar(self):
        def islem(pen):
            tuval = next(w for w in self.hepsi(pen) if w.winfo_class() == "Canvas")
            self.assertLessEqual(pen.winfo_rootx() + pen.winfo_width(), pen.winfo_screenwidth())
            self.assertLessEqual(pen.winfo_rooty() + pen.winfo_height(), pen.winfo_screenheight())
            for ad in ("Onayla", "Vazgeç"):
                d, = self.bul(pen, "TButton", ad)
                self.assertLessEqual(d.winfo_rooty() + d.winfo_height(), pen.winfo_rooty() + pen.winfo_height())
            k = self.bul(pen, "TCombobox", "Öneri")[0]
            k.event_generate("<MouseWheel>", delta=-120)
            pen.update()
            self.assertEqual(k.current(), 0)  # Kaydırma seçimi değiştirmez, listeyi kaydırır.
            self.assertGreater(tuval.yview()[0], 0)
            tuval.yview_moveto(1)
            pen.update()
            son = self.bul(pen, "TCombobox", "Öneri")[-1]
            self.assertLessEqual(son.winfo_rooty() + son.winfo_height(), tuval.winfo_rooty() + tuval.winfo_height())
            self.bas(pen, "Vazgeç")
        self.ac(firsat(tablolar=[tablo(1, *(sutun(i, baslik="Uzun başlık " * 9) for i in range(1, 61)))]), islem)

    def test_cok_tablo_bekleyende_acilir(self):
        t = firsat(tablolar=[tablo(1, sutun(1)), tablo(2, sutun(1), sutun(2, supheli=5, secenekler=["haric", "gercek"])), tablo(3, sutun(1))])

        def islem(pen):
            liste, = self.bul(pen, "TCombobox", "T2 · ")
            self.assertTrue(liste.get().endswith("1 karar bekliyor"))
            self.sec(self.bul(pen, "TCombobox", "Karar verin")[0], 1)
            self.assertNotIn("bekliyor", liste.get())
            self.sec(liste, 0)
            self.sec(self.bul(pen, "TCombobox", "Öneri")[0], len(onay.ROLLER) + 1)
            self.sec(liste, 1)  # Öbür tabloya geçince seçim kaybolmaz.
            self.assertEqual(len(self.bul(pen, "TCombobox", pencere.KARAR["haric"])), 1)
            self.bas(pen, "Onayla")
        y = self.ac(t, islem)
        self.assertEqual((y["supheli"], y["roller"]), ({"T2:2": "haric"}, {"T1:1": "kullanma", "T2:1": "oneri", "T2:2": "oneri", "T3:1": "oneri"}))

    def test_pencere_icindeki_hata_onay_uretmez(self):
        with self.assertRaises(KeyError):
            self.ac(sade(), lambda pen: {}["uydurma"])
        with self.assertRaises(KeyboardInterrupt):
            self.ac(sade(), mock.Mock(side_effect=KeyboardInterrupt))
        with self.assertRaises(onay.OnayHatasi) as h:
            self.ac(sade(), lambda pen: pen.tk.call("olmayan_komut"))
        self.assertEqual(h.exception.kod, "SSP-ONAY-PENCERE")


if __name__ == "__main__":
    unittest.main()

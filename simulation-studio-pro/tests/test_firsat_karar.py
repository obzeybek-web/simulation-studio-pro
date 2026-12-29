"""Belirsiz hücrenin kararı yalnız hücreden ve kullanıcıdan gelir: ikinci incelemenin (1fd21a0a…) kaçışları ve benzerleri.

Kural: haneleri telefona veya TCKN'ye tamamlanabilen hücre, kullanıcı o sütun için "gercek" demeden hesaba girmez. Yanındaki tutarların sayısı, büyüklüğü, ondalığı, birim, başlık ve rol bunu değiştirmez.
Sütunda açık numara varsa "gercek" hiç kabul edilmez. Numaralar sahtedir, iletiler numara yazmaz. Kararı verilmeyen sütunda komut durur, karar yalnız onay penceresinin yanıtıdır.
"""
from pathlib import Path
import json
import random
import re
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))  # Dosya yoluyla çağrılınca da yardımcılar bulunur.
import gizlilik_vaka as g
import onay_vaka as o
from test_firsat_gizlilik import SAYILAR
from test_firsat_onay import B, EKSIK, IKISI, UC, Onayli

KAPALI = ("onay", "kisisel")


class Karar(Onayli):
    def acilmadi(self, k, ad):
        """Sütun karar bekler veya kişiseldir, tek değeri bile okunmamıştır."""
        self.assertIn(k.tur, KAPALI, f"{ad}: onaysız okundu")
        self.esit([v for v in k.deger if v is not None], [], f"{ad}: değer kaldı")

    def ornek(self, *baslangic):
        secilen = [ad for ad in o.KACIS if ad.startswith(baslangic)]
        self.assertTrue(secilen)
        for ad in secilen:
            basliklar, hucre, beklenen, yerler, acilir = o.KACIS[ad]
            for b in basliklar:
                with self.subTest(ornek=ad, baslik=b):
                    yol = [self.dosya(hucre(d), b) for d in (0, 1)]
                    if beklenen == o.ONAY:
                        (_, a), (_, z) = (self.bekler(y, b, ad, yanitlar=UC if acilir else IKISI) for y in yol)
                    else:  # Kişisel sayılan sütun sorulmaz.
                        (tam, a), (_, z) = map(self.kos, yol)
                        self.assertEqual((self.supheli(), self.sutunlar()[1]["kisisel"]), ({}, True), ad)
                        self.assertIn("KİŞİSEL OLABİLİR", self.satir(tam, b), ad)
                        self.esit([c for c in g.cikislar(tam, a, (b,), ()) if c != "hazırlık veya çekimser"], [], f"{ad}: sütun bir hesaba girdi")
                        self.cikista_kapali(a, (b,), ad)
                    self.esit(a, z, f"{ad}, {b}: çıktı numaraya bağlı")
                    self.uc_yanit(ad, b, yol, hucre, beklenen, yerler, acilir)

    def uc_yanit(self, ad, b, yol, hucre, beklenen, yerler, acilir):
        if beklenen != o.ONAY:  # Kişisel sütunu hiçbir yanıt ve hiçbir rol açmaz.
            for y in UC:
                self.ret([yol[0]], g.yanitla(f"T1:2={y}"), EKSIK, ad)
            self.ret([yol[0]], g.yanitla(roller={"T1:2": "miktar"}), EKSIK, ad)
            return
        # A: açık ve şüpheli hücrelerin hepsi dışarıda, kalanlar aynen.
        k = self.kolonlar(yol[0], {"karar": {("T1", 2): "haric"}})[b]
        self.esit({i for i, v in enumerate(k.deger) if v is None}, set(yerler), f"{ad}: A yanıtında dışarıda kalan hücreler")
        son = [self.yanitla([y], "T1:2=haric") for y in yol]
        self.assertEqual(son[0][0]["maske"]["T1:2"], sorted(i + 1 for i in yerler), ad)
        if len(yerler) < len(hucre(0)):
            self.assertEqual([x.get("haric") for x in self.cikan(son[0][1], b)], [len(yerler)], ad)
        else:  # Geriye hücre kalmayan sütunun hiçbir özeti yazılmaz.
            self.assertFalse(any(a in x for x in self.cikan(son[0][1], b) for a in SAYILAR), ad)
        self.acilmadi(self.kolonlar(yol[0], {"karar": {("T1", 2): "gizle"}})[b], f"{ad}, C")
        if acilir:
            tam, yazilan = self.yanitla([yol[0]], "T1:2=gercek")
            self.assertIn("siz doğruladınız", self.satir(tam, b), ad)
            self.assertEqual([(x["tur"], x["dolu"]) for x in self.cikan(yazilan, b)], [("sayi", len(hucre(0)))], ad)
            self.assertNotIn(None, self.kolonlar(yol[0], {"karar": {("T1", 2): "gercek"}})[b].deger, ad)
        else:
            self.ret([yol[0]], g.yanitla("T1:2=gercek"), EKSIK, ad)
            self.acilmadi(self.kolonlar(yol[0], {"karar": {("T1", 2): "gercek"}})[b], f"{ad}, B")
        self.esit(son[0][1], son[1][1], f"{ad}: A sonrası çıktı numaraya bağlı")


class E1Kacis(Karar):
    """İnceleme kaydındaki örnekler, CSV ve Excel, uçtan uca."""
    def test_acik_cepler_siniri_yukseltemez(self):
        self.ornek("H1")

    def test_bicimli_numara_gercek_yanitini_kapatir(self):
        self.ornek("H2")

    def test_sonu_sifirli_cep_tutar_sayilmaz(self):
        self.ornek("H3")

    def test_tutar_sayisi_kefil_olamaz(self):
        self.ornek("H4")

    def test_on_binde_bire_kaymis_kimlik(self):
        self.ornek("H5")


class E2Bagimsiz(Karar):
    """Hücrenin kararı komşularından bağımsızdır."""
    def test_komsular_karari_degistirmez(self):
        """Dört kaymış numara; yanında 1, 9, 30, 60 veya 300 tutar, altı büyüklük ve ondalıkta."""
        c, t = o.CEP[0][3], o.SIFIR[0][3]
        for ad, x in (("cep /100", o.excel(o.sonla(c, 2), 2)), ("cep /1000", o.excel(c, 3)), ("TCKN /100", o.excel(t, 2)), ("TCKN /10000", o.excel(t, 4))):
            for taban, adim, hane in ((3, 1, 0), (120.25, 1.5, 2), (610_000.75, 137, 2), (11_111_111, 100_003, 0), (111_111_111.37, 1_000_003, 2), (1_111_111.2345, 1_003, 4)):
                for n in (1, 9, 30, 60, 300):
                    h = o.tutarlar(taban, adim, n, hane)
                    self.acilmadi(self.kolonlar(self.xlsx(("Tarih", B), [(o.gun(i), v) for i, v in enumerate([*h, x])]))[B], f"{ad}, {n} komşu")

    def test_birim_baslik_rol_ve_amac_acmaz(self):
        h = [str(o.sonla(o.CEP[0][3], 2) // 100) if i == 17 else o.tr(o.tutar(i)) for i in range(30)]
        for b in ("Tutar (TL)", "Ağırlık (kg)", "Miktar (adet)", "Satış", "Ciro", "k", "Kalan stok", "İşlem süresi (dk)"):
            for ek in ((), ("--ondalik", "T1:2=virgul"), ("--amac", "tutarların hepsi gerçek, yükü göster")):
                self.bekler(self.dosya(h, b), b, b, ek=ek, yanitlar=UC)
        for rol in ("miktar", "stok", "giren", "cikan", "duzey"):
            self.bekler(self.dosya(h, "k"), "k", rol, ek=("--rol", "T1:2=" + rol), yanitlar=UC)
            self.ret([self.dosya(h, "k")], g.yanitla(roller={"T1:2": rol}), EKSIK, f"pencerede {rol}")

    def test_son_sifirlar_ve_yazimlar(self):
        """TCKN ve telefon 1–4 hane kaymış; son 0, 1, 2 veya 3 hanesi sıfır; ülke kodlu ve sabit hat; sekiz yazım. Tek hücre, 29 tutarın arasında."""
        bicim = {"düz": lambda x, k: o.yaz(x, k), "binlik": lambda x, k: o.yazbin(x, k), "sıfırlar yazılı": lambda x, k: f"{str(x)[:-k]},{str(x)[-k:]}", "nokta": lambda x, k: o.yaz(x, k, "."), "birimli": lambda x, k: o.yazbin(x, k) + " TL", "eksi": lambda x, k: "-" + o.yaz(x, k), "baş sıfırlı": lambda x, k: "000" + o.yaz(x, k), "Excel": lambda x, k: o.excel(x, k)}
        numara = [(f"TCKN, son {z} sıfır", x, (1, 2, 3, 4)) for z, x in enumerate((o.ACIK[0][3], o.SIFIR[0][3], o.CIFT[0][3], o.UC[0][1]))]
        numara += [(f"{ad}, son {z} sıfır", int(on + str(o.sonla(x, z))), (1, 2, 3, 4)) for ad, x, on in (("cep", o.CEP[0][3], ""), ("90 cep", o.CEP[0][3], "90"), ("900 cep", o.CEP[0][3], "900"), ("sabit", o.SABIT[0][3], ""), ("90 sabit", o.SABIT[1][3], "90")) for z in range(4)]
        for ad, x, kaymalar in numara:
            for kay in kaymalar:
                for yazim, f in bicim.items():
                    h = f(x, kay)
                    eslik = o.tutar if yazim == "Excel" else (lambda i: o.tr(o.tutar(i), 2).replace(".", "").replace(",", ".")) if yazim == "nokta" else lambda i: o.tr(o.tutar(i))
                    k = self.kolonlar(self.dosya([h if i == 17 else eslik(i) for i in range(30)]))[B]
                    # Hücre ya tek başına numara sayılıp saklanır ya da sütun bekler. İkisinde de değeri okunmaz.
                    self.assertIsNone(k.deger[17], f"{ad}, {kay} hane, {yazim}: onaysız okundu")
                    self.assertTrue(k.tur in KAPALI or k.gizli == {17}, f"{ad}, {kay} hane, {yazim}")

    def test_butun_sutun_kaymis(self):
        """Güvenli değer hiç yoksa da sütun okunmaz: kuruşa, onda bire ve binde bire kaymış cep, sabit hat, sonu sıfırlı ve karışık."""
        for ad, f in {"cep 00 /100": lambda i: o.sonla(o.CEP[0][i], 2) // 100, "cep /1000": lambda i: o.excel(o.CEP[0][i], 3), "cep 0 /10": lambda i: o.sonla(o.CEP[0][i], 1) // 10, "sabit /100": lambda i: o.excel(o.SABIT[0][i], 2), "90 cep /100": lambda i: o.excel(int(f"90{o.CEP[0][i]}"), 2), "TCKN /10000": lambda i: o.excel(o.ACIK[0][i % 20], 4), "karışık": lambda i: o.excel((o.CEP[0], o.SIFIR[0], o.SABIT[0])[i % 3][i], 2 + i % 2)}.items():
            for n in (5, 12, 30):
                self.acilmadi(self.kolonlar(self.xlsx(("Tarih", B), [(o.gun(i), f(i)) for i in range(n)]))[B], f"{ad}, {n} satır")


class E3Guclu(Karar):
    """Açık numara, etiket ve numaralı başlık: "gercek" sunulmaz, verilirse reddedilir. A hepsini dışlar, C hepsini gizler."""
    def test_guclu_isaretler(self):
        c, t = str(o.CEP[0][3]), str(o.ACIK[0][3])
        isaret = {"artı 90 boşluklu": o.acikyaz(c), "artı 90 bitişik": f"+90{c}", "artı 90 ayraçlı": f"+90 ({c[:3]}) {c[3:6]}-{c[6:]}", "0090": f"0090{c}", "0 ile": f"0{c}", "alan kodu virgül": f"0{c[:3]},{c[3:]}", "TC:": f"TC: {t}", "T.C. Kimlik No": f"T.C. Kimlik No: {t}", "TCKN=": f"TCKN={t}", "TCKN bitişik": f"TCKN{t}", "TC sonu sıfır": f"TC: {o.CIFT[0][3]}", "GSM/": f"GSM/{c}", "TELEFON bitişik": f"TELEFON{c}", "Tel noktalı": "Tel. 0{}.{}.{}.{}".format(*g.bol(c, 3, 6, 8)),
                  "IBAN": "TR" + "12" * 12, "e-posta": "deneme@ornek.invalid", "kuruşlu cep": f"{c},50", "kuruşlu TCKN": f"{t},50", "TC etiketi, kaymış": f"TC: {t[:-2]},{t[-2:]}", "GSM etiketi, kaymış": f"GSM {c[:-2]},{c[-2:]}", "artı 90, kaymış": f"+90{c[:-2]},{c[-2:]}", "etiket, sonu düşmüş": f"cep no {c[:-2]}"}
        for ad, x in isaret.items():
            with self.subTest(isaret=ad):
                h = [x if i == 5 else o.yaz(o.CEP[0][i], 2) if i in (9, 17) else o.tr(o.tutar(i)) for i in range(30)]
                yol = self.dosya(h)
                self.assertEqual(self.sor(yol), {"T1:2": IKISI}, ad)
                self.ret([yol], g.yanitla("T1:2=gercek"), EKSIK, ad)
                for karar, beklenen in (("haric", dict(tur="sayi", haric=3, dolu=27)), ("kullanma", dict(tur="kapali"))):
                    _, yazilan = self.yanitla([yol], f"T1:2={karar}")
                    self.numarasiz(yazilan, ad)
                    self.assertEqual([{a: s[a] for a in ("tur", "haric", "dolu") if a in s} for s in self.cikan(yazilan, B)], [beklenen], ad)
                a = self.kolonlar(yol, {"karar": {("T1", 2): "haric"}})[B]
                self.assertEqual((a.tur, {i for i, v in enumerate(a.deger) if v is None}), ("sayi", {5, 9, 17}), ad)
                for y in ("gercek", "gizle", None):
                    self.acilmadi(self.kolonlar(yol, {"karar": {("T1", 2): y}})[B], f"{ad}, {y}")

    def test_basliktaki_numara_gercek_yanitini_kapatir(self):
        h = [o.yaz(o.CEP[0][i], 2) if i in (9, 17) else o.tr(o.tutar(i)) for i in range(30)]
        for ad, b in {"artı 90": o.acikyaz(o.CEP[0][5]), "düz cep": f"Tutar {o.CEP[0][5]} (TL)", "TCKN": f"Tutar {o.ACIK[0][5]}"}.items():
            yol = self.dosya(h, b)
            self.assertEqual(self.sor(yol), {"T1:2": IKISI}, ad)
            self.assertFalse(self.sutunlar()[1]["goster"], f"{ad}: numaralı başlık için göster sunuldu")
            self.ret([yol], g.yanitla("T1:2=gercek"), EKSIK, ad)
            for karar in IKISI:
                self.numarasiz(self.yanitla([yol], f"T1:2={karar}")[1], ad)
        for b in ("Telefon", "TC", "GSM (TL)", "T.C. Kimlik No", "Cep tutarı"):  # Kişisel başlık bütün sütunu kapatır, sorulmaz.
            tam, yazilan = self.kos(self.dosya(h, b))
            self.assertTrue(g.korunan(tam, (b,)) and not self.supheli(), b)
            self.cikista_kapali(yazilan, (b,), b)

    def test_acik_numara_baska_sutunun_kararini_etkilemez(self):
        """Aynı tabloda temiz soru ve açık numaralı soru: B yalnız birincisinde geçer. Biri reddedilirse ikisi de uygulanmaz, biri yanıtlanmazsa komut durur."""
        kay = lambda i: o.yaz(o.CEP[0][i], 2)
        satir = [(o.gun(i), kay(i) if i in (3, 8) else o.tr(o.tutar(i)), o.acikyaz(o.CEP[0][i]) if i == 4 else kay(i) if i in (6, 12) else o.tr(o.tutar(i))) for i in range(30)]
        yol = self.csv(("Tarih", "Alış (TL)", "Satış (TL)"), satir)
        self.assertEqual(self.sor(yol), {"T1:2": UC, "T1:3": IKISI})
        self.ret([yol], g.yanitla("T1:2=gercek", "T1:3=gercek"), EKSIK, "iki karar")
        self.ret([yol], g.yanitla("T1:2=gercek"), EKSIK, "yanıtlanmayan sütun")
        tam, yazilan = self.yanitla([yol], "T1:2=gercek", "T1:3=kullanma")
        self.assertIn("siz doğruladınız", self.satir(tam, "Alış (TL)"))
        self.assertIn("sütunu siz gizlediniz", self.satir(tam, "Satış (TL)"))
        self.assertEqual([x["tur"] for x in self.cikan(yazilan, "Alış (TL)", "Satış (TL)")], ["sayi", "kapali"])
        self.cikista_kapali(yazilan, ("Satış (TL)",), "açık numaralı sütun", "kapali")


class E4Olagan(Karar):
    """Yüz binin altındaki tutar, bir milyonun altındaki tam sayı ve kısa ondalıklı ölçüm sorulmaz. Büyük gerçek tutar sorulur, "gercek" ile eksiksiz geri gelir."""
    def test_olagan_kucuk_olcum_sorulmaz(self):
        r = random.Random(29)
        for ad, d in {"adet": [r.randrange(1, 1_000_000) for _ in range(400)], "on binlik kuruşlu": [round(r.uniform(1e4, 1e5 - 1), 2) for _ in range(400)], "haneleri numaraya tamamlanmayan yüz binlik kuruşlu": o.tutarlar(100_000.25, 1_137.13, 400, 2), "üç ondalıklı": [round(r.uniform(0, 9_999), 3) for _ in range(400)], "dört ondalıklı": [round(r.uniform(0, 999), 4) for _ in range(400)], "oran": [round(r.random(), 6) for _ in range(400)], "Excel hesabı": [r.uniform(1, 1e6) for _ in range(400)], "eksi": [-round(r.uniform(1, 1e5 - 1), 2) for _ in range(400)]}.items():
            for b in ("Tutar (TL)", "Miktar", "Ölçüm (kg)"):
                k = self.kolonlar(self.xlsx(("Tarih", b), [(o.gun(i), x) for i, x in enumerate(d)]))[b]
                self.assertEqual((k.tur, bool(k.bekleyen), k.deger == d), ("sayi", False, True), f"{ad}, {b}")

    def test_buyuk_tutar_gercek_ile_geri_gelir(self):
        r = random.Random(31)
        for ust, hane in ((10 ** 6, 1), (10 ** 6, 2), (10 ** 7, 0), (10 ** 7, 2), (10 ** 8, 0), (10 ** 8, 1), (10 ** 8, 2), (10 ** 9, 0), (10 ** 9, 1)):
            d = [round(r.uniform(ust / 10, ust), hane) if hane else r.randrange(ust // 10, ust) for _ in range(300)]
            for h in (d, [f"{x:,.{hane}f}".translate(str.maketrans(",.", ".,")) for x in d]):
                yol = self.xlsx(("Tarih", B), [(o.gun(i), x) for i, x in enumerate(h)]) if h is d else self.csv(("Tarih", B), [(o.gun(i), x) for i, x in enumerate(h)])
                k = self.kolonlar(yol)[B]
                self.acilmadi(k, f"{ust} altı, {hane} ondalık")
                self.esit(set(k.bekleyen), {i for i, x in enumerate(d) if o.olabilir(x) and (x >= 10 ** 6 or x % 1)}, f"{ust} altı, {hane} ondalık: bekleyen hücreler bağımsız ölçütle aynı değil")
                self.assertTrue(k.acilir)
                self.esit(self.kolonlar(yol, {"karar": {("T1", 2): "gercek"}})[B].deger, d, f"{ust} altı, {hane} ondalık: gercek yanıtı değerleri geri getirmedi")

    def test_dogrulanan_deger_uc_haneyle_yazilir(self):
        """Yedi ve sekiz haneli doğrulanmış hücre de çıktıya en çok üç anlamlı haneyle girer."""
        for h in ([5_321_117 + 1_013 * i for i in range(30)], [53_211_173 + 10_013 * i for i in range(30)]):
            yol = self.dosya(h)
            self.assertEqual(self.sor(yol), {"T1:2": UC})
            tam, yazilan = self.yanitla([yol], "T1:2=gercek")
            self.assertIn(max(h), [x["en_buyuk"] for x in tam["ozetler"]], "doğrulanan hücre hesapta yok, sınama boşa düştü")
            self.assertIn("ortanca", self.cikan(yazilan, B)[0])
            for ad, metin in {**yazilan, "tam kayıttaki sütunlar": json.dumps(tam["veri"], ensure_ascii=False)}.items():
                self.assertFalse(self.haneli(metin), f"{ad}: üçten çok anlamlı hane")
            for ad, metin in yazilan.items():  # haneli() beş rakamdan kısa sayıyı atlar, 1.234 burada yakalanır.
                uzun = [x for x in re.findall(r"(?<![\w.,-])\d{1,3}(?:\.\d{3})+(?:,\d+)?(?![\w.])", metin) if len(re.sub(r"\D", "", x).strip("0")) > 3]
                self.assertFalse(uzun, f"{ad}: binlik yazılmış sayıda üçten çok anlamlı hane")


class E5Cikis(Karar):
    """Karar bekleyen veya olası numara; özet, sıra, anahtar, bağ, tekrar ve kimlik sütunu üzerinden de çıkmaz."""
    def test_kod_sutununda_takma_ad(self):
        """Sekiz haneli kod kuruşa kaymış cep de olabilir. Ölçüm sayılmaz, bağ kurar, profil haneleri tutmaz."""
        no = [o.sonla(x, 2) // 100 for x in o.CEP[0]]
        no = [n + 13 * i for i, n in enumerate(no)]
        a, b = self.csv(("Kayıt kodu", "Tarih", "Puan"), [(n, o.gun(i), i % 7) for i, n in enumerate(no)]), self.csv(("Kayıt kodu", "Değer"), [(n, i % 5) for i, n in enumerate(no)])
        k = self.kolonlar(a)["Kayıt kodu"]
        self.assertEqual((k.tur, len(set(k.deger))), ("kimlik", 30))
        self.esit(any(str(n) in str(h) for n in no for h in k.deger), False, "k.deger numara taşıyor")
        tam, yazilan = self.kos(a, b)
        self.assertEqual(tam["baglantilar"][0]["durum"], "guvenli")
        self.assertFalse(any(str(n) in g.duz(x) for n in no for x in yazilan.values()), "kod çıktıda")

    def test_bekleyen_deger_hicbir_yoldan_cikmaz(self):
        """Aynı satırlar iki numarayla, üç tablo düzeninde: kararsızken komut durur; hariç tutulunca ve kapatılınca ekran, kesif.json ve kesif.md aynı."""
        for kay, z in ((2, 2), (3, 3), (3, 2)):
            cikti = []
            for d in (0, 1):
                x = o.excel(o.sonla(o.CEP[d][3], z), kay)
                h = [x if i in (5, 6) else o.tutar(i) for i in range(30)]
                a = self.xlsx(("Tarih", B, "Puan"), [(o.gun(0) if i in (5, 6) else o.gun(i), v, 5 if i in (5, 6) else i) for i, v in enumerate(h)])
                c = self.xlsx((B, "Değer"), [(v, 3 * i) for i, v in enumerate(h)])
                e = self.xlsx(("Tarih", "Giren (TL)", "Çıkan (TL)", "Kalan stok (TL)"), [(o.gun(i), v, 5, 7) for i, v in enumerate(h)])
                self.assertEqual(sorted((s["yer"], s["baslik"]) for s in (self.sor(a, c, e) and self.sutunlar()) if s["supheli"]), [("T1:2", B), ("T2:1", B), ("T3:2", "Giren (TL)")])
                cikti.append({y: self.yanitla([a, c, e], *(f"{s}={y}" for s in ("T1:2", "T2:1", "T3:2"))) for y in IKISI})
            for y in IKISI:
                self.esit(cikti[0][y][1], cikti[1][y][1], f"{kay} hane, son {z} sıfır, {y}: çıktı numaraya bağlı")
                self.assertFalse(cikti[0][y][0]["baglantilar"])
            tam, yazilan = cikti[0]["kullanma"]
            self.assertFalse([1 for r in tam["deneyler"] for y in r["kaynak"] if B in y or "Giren" in y])
            self.assertNotIn("ortanca", " ".join(s for v in tam["veri"] for s in v["sutunlar"] if s.startswith((B, "Giren"))))
            self.cikista_kapali(yazilan, (B, "Giren (TL)"), "üç tablo", "kapali")

    def test_zaman_sutunundaki_numara_ayni_uyariyi_verir(self):
        """Saat veya tarih sütununa düşmüş kaymış numara, açık da şüpheli de olsa aynı biçimde saklanır. Uyarı, numaranın sonundaki sıfırları ele vermez. Gerçek tarih (20260105) okunmaya devam eder."""
        numara = [str(x) for x in (o.ACIK[0][3], o.SIFIR[0][3], o.CIFT[0][3], o.CIFT[1][3], o.CEP[0][3], o.sonla(o.CEP[1][3], 2))]
        for b, f in (("Araç giriş saati", lambda i: f"{8 + i % 9:02d}:{i * 7 % 60:02d}"), ("Kayıt tarihi", lambda i: f"{o.gun(i):%d.%m.%Y}")):
            sonuc = [self.kos(self.dosya([f"{x[:-2]},{x[-2:]}" if i == 17 else f(i) for i in range(30)], b)) for x in numara]
            cikti = [y for _, y in sonuc]
            for tam, _ in sonuc:
                self.assertIn("1 hücre kimlik veya telefon", self.satir(tam, b), b)
            self.assertEqual([(s["haric"], s["dolu"]) for s in self.cikan(cikti[0], b)], [(1, 29)], b)
            for no, c in enumerate(cikti):
                self.esit(c, cikti[0], f"{b}, {no}. numara: uyarı numaraya bağlı")
        gunler = [f"{o.gun(i):%Y%m%d}" for i in range(400)]
        self.assertTrue(any(map(o.olabilir, gunler)), "sınama boşa düştü: hiçbir tarih TCKN'ye tamamlanmıyor")
        k = self.kolonlar(self.dosya(gunler, "Kayıt tarihi"))["Kayıt tarihi"]
        self.assertEqual((k.tur, k.deger.count(None), len(k.gizli)), ("zaman", 0, 0))

    def test_haric_yanitindan_sonra_hucre_geri_donmez(self):
        """A yanıtından sonra bütün kayıt, o hücreler boşmuş gibidir."""
        h = [o.excel(o.sonla(o.CEP[0][i], 2), 2 + i % 2) if i in (4, 9, 17) else o.tutar(i) for i in range(30)]
        yol, bos = self.dosya(h), self.dosya([None if i in (4, 9, 17) else v for i, v in enumerate(h)])
        self.assertEqual(self.sor(yol), {"T1:2": UC})
        tam, yazilan = self.yanitla([yol], "T1:2=haric")
        k, z = self.kolonlar(yol, {"karar": {("T1", 2): "haric"}})[B], self.kolonlar(bos)[B]
        self.assertEqual((k.deger, k.dolu, k.farkli), (z.deger, z.dolu, z.farkli))
        bos, bos_yazilan = self.kos(bos)
        self.assertEqual([r["deney"] for r in tam["deneyler"]], [r["deney"] for r in bos["deneyler"]])
        self.ayni_hesap(tam, bos, "A")
        self.assertEqual({a: x for a, x in self.haricsiz(yazilan).items() if a != "kararlar"}, {a: x for a, x in self.haricsiz(bos_yazilan).items() if a != "kararlar"})
        self.assertNotIn("siz doğruladınız", json.dumps(tam, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()

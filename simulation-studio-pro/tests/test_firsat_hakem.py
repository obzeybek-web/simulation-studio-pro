"""Bağımsız hakemin altı bulgusunun kalıcı karşı örnekleri. Aynı dosya ilk teslimde ve son kodda koşturulur, bu yüzden yalnız iki sürümde de bulunan arayüz kullanılır.

Bütün değerler sentetiktir. Kimlik numaraları 100000001 ile başlayan deneme dizisidir, telefonlar 555 000 ile başlar.
"""
import contextlib
from datetime import timedelta
import io
import json
from pathlib import Path
import random
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import firsat
import firsat_vaka as v
import lab
import pencere
import profil
import tablo
import tani

SERVIS, STOK = ("Başvuru No", "Geliş", "Başlama", "Bitiş", "Masa"), ("Tarih", "Ürün", "Giren", "Çıkan", "Kalan")
SOZLU = ("Sipariş tarihi", "Teslim tarihi", "Söz verilen tarih")


def denetimli(bas):
    """Dokuz haneye TCKN denetim hanelerini ekler."""
    d = [int(c) for c in str(bas)]
    d.append((7 * sum(d[::2]) - sum(d[1::2])) % 10)
    return int("".join(map(str, [*d, sum(d) % 10])))


KIMLIK = [denetimli(100000001 + i) for i in range(5)]
TELEFON = [5550001101 + 7 * i for i in range(5)]
gun = lambda i, saat=0, dk=0: v.PZT + timedelta(days=i, hours=saat, minutes=dk)


def gecikmeli(sureler, soz=5):
    return [(gun(i), gun(i + s), gun(i + soz)) for i, s in enumerate(sureler)]


class Ortak(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(prefix="hakem-")
        self.addCleanup(d.cleanup)
        self.k, self.no = Path(d.name), 0

    def csv(self, baslik, satirlar, ad=None, **ek):
        self.no += 1
        return v.csv_yaz(self.k / (ad or f"d{self.no}.csv"), baslik, satirlar, **ek)

    def xlsx(self, baslik, satirlar, ad=None):
        self.no += 1
        return v.xlsx(self.k / (ad or f"d{self.no}.xlsx"), {"S": [baslik, *satirlar]})

    def tam(self, *dosyalar, **ek):
        return v.kesfet([str(d) for d in dosyalar], **ek)[0]

    def sonuc(self, *dosyalar, ek=(), sor=v.oneri):
        return v.ic_kos(["firsat", *[x for d in dosyalar for x in ("--dosya", str(d))], "--yerel-izin", *ek], sor)

    def kos(self, *dosyalar, ek=()):
        return self.sonuc(*dosyalar, ek=ek).hesap["kisa"]

    def yazilan(self, *dosyalar, ek=()):
        """Ekrana ve iki dosyaya yazılan her şey."""
        self.no += 1
        hedef, cikti, hata = self.k / f"s{self.no}", io.StringIO(), io.StringIO()
        tani.asama("komut")
        with patch.object(pencere, "sor", v.oneri), contextlib.redirect_stdout(cikti), contextlib.redirect_stderr(hata):
            kod = lab.calistir(["firsat", *[x for d in dosyalar for x in ("--dosya", str(d))], "--yerel-izin", "--cikti", str(hedef), *ek])
        self.assertEqual((kod, hata.getvalue()), (0, ""))
        return cikti.getvalue() + "".join(p.read_text(encoding="utf-8") for p in sorted(hedef.iterdir()))

    def metin(self, x):
        return json.dumps(x, ensure_ascii=False)

    def aile(self, tam, ad):
        return [x["durum"] for x in tam["izler"] if x["aile"] == ad]


class B1Gizlilik(Ortak):
    def sizmaz(self, metin, degerler):
        """Değer hiçbir yazımla geçmez: düz, binlik noktalı, boşluklu veya ondalıklı."""
        duz = re.sub(r"(?<=\d)[.,\s'](?=\d)", "", metin)
        for d in degerler:
            self.assertNotIn(str(d), duz)

    def test_sayisal_kimlik_ve_telefon_xlsx(self):
        """Hakemin örneği: beş farklı 11 haneli sayı, dörder kez, sayı biçimli Excel hücresinde."""
        for degerler in (KIMLIK, TELEFON, [float(x) for x in KIMLIK], [905550001101 + i for i in range(5)]):
            for baslik in ("Müşteri", "k", "Tutar", "Miktar"):
                with self.subTest(baslik=baslik, ilk=str(degerler[0])[:3]):
                    d = self.xlsx(("Tarih", baslik), [(gun(i), degerler[i % 5]) for i in range(20)])
                    self.sizmaz(self.yazilan(d), [int(x) for x in degerler])
                    t = self.tam(d)
                    self.assertNotIn("ortanca", self.metin(t["veri"][0]["sutunlar"]))
                    self.assertFalse([x for x in t["deneyler"] if "Müşteri" in self.metin(x["kaynak"]) or "“k”" in self.metin(x["kaynak"])])

    def test_csv_ve_xlsx_ayni_korunur(self):
        satir = [(gun(i), KIMLIK[i % 5]) for i in range(20)]
        for baslik in ("Müşteri", "k"):
            a, b = self.tam(self.csv(("Tarih", baslik), satir)), self.tam(self.xlsx(("Tarih", baslik), satir))
            self.assertEqual((a["veri"][0]["sutunlar"], a["icerik_ozeti"]), (b["veri"][0]["sutunlar"], b["icerik_ozeti"]))
            self.assertIn(f"{baslik}: KİŞİSEL OLABİLİR", self.metin(b["veri"][0]["sutunlar"]))

    def test_bilimsel_ve_ayiricili_yazim(self):
        """Excel'in CSV'ye bilimsel yazdığı numara ve noktalı yazım da korunur."""
        for yaz in (lambda x: f"{x:.10E}".replace(".", ","), lambda x: f"{x:,}".replace(",", "."), lambda x: f"{x},00"):
            d = self.csv(("Tarih", "k"), [(gun(i), yaz(KIMLIK[i % 5])) for i in range(20)])
            self.sizmaz(self.yazilan(d), KIMLIK)

    def test_numara_yuk_sayilmaz_rol_acmaz(self):
        d = self.xlsx(("Tarih", "Müşteri"), [(gun(i), KIMLIK[i % 5]) for i in range(20)])
        for ek in ((), ("--rol", "T1:2=miktar")):
            try:
                s = self.sonuc(d, ek=ek)
                metin = self.metin(s.hesap["kisa"]) + s.ekran
            except ValueError as e:  # Kişisel sütuna rol verilemez.
                metin = str(e)
            self.sizmaz(metin, KIMLIK)
            self.assertNotIn("ortalama “Müşteri”", metin)

    def test_gercek_miktar_ve_tutar_calismaya_devam_eder(self):
        """Koruma: birimi yazılı büyük tutar ve olağan miktar kişisel sayılmaz."""
        t = self.tam(self.xlsx(("Gün", "Ciro (TL)", "Ziyaretçi sayısı"), [(gun(i), 20_000_000_000 + 10 ** 9 * (i * 7 % 11), 100 + 90 * (i % 7 == 5)) for i in range(42)]))
        self.assertNotIn("KİŞİSEL", self.metin(t["veri"]))
        self.assertEqual(self.aile(t, "talep"), ["kosullu"])


class B2Oncelik(Ortak):
    def servis_ve_teslim(self):
        """Bekleme %83 dolayında azalır. Teslimde yalnız 2/40 kayıt geç, ama erken isteme ikisini de kapatır: %100."""
        return self.csv(SERVIS, v.servis()), self.csv(SOZLU, gecikmeli([8 if i in (9, 29) else 4 for i in range(40)]))

    def test_farkli_aileler_yuzdeyle_yarismaz(self):
        t = self.tam(*self.servis_ve_teslim())
        self.assertEqual((t["oncelik_durumu"], {x["baslik"] for x in t["deneyler"]}), ("esit", {"Bekleme ve kapasite", "Teslim süresi"}))
        self.assertNotRegex(t["oncelik_nedeni"], r"%\d")

    def test_esit_sorusunun_yaniti_gercekten_secer(self):
        d = self.servis_ve_teslim()
        t = self.tam(*d)
        self.assertEqual(t["oncelik_durumu"], "esit")
        amaclar = re.findall(r'--amac "([^"]+)"', t["soru"]["yanit"])
        secilen = [self.tam(*d, amac=a) for a in amaclar]
        self.assertEqual([x["oncelik_durumu"] for x in secilen], ["secildi"] * 2)
        self.assertEqual({x["deneyler"][0]["baslik"] for x in secilen}, {"Bekleme ve kapasite", "Teslim süresi"})

    def test_kapasite_onbir_ve_ustunde_kosullu_olmaz(self):
        """Her gün 8 araç 08.00–12.15, 4 araç 12.00–16.00: zirve 12 yalnız 15 dakika. Bir eksik yerin payı 1/12 olduğu için eski eşik deneyi düşürüyordu."""
        s = [(gun(g, 8), gun(g, 12, 15)) for g in range(5) for _ in range(8)] + [(gun(g, 12), gun(g, 16)) for g in range(5) for _ in range(4)]
        t = self.tam(self.csv(("Araç giriş saati", "Araç çıkış saati"), [(a, z) for a, z in s]))
        self.assertEqual(self.aile(t, "eszaman"), ["denendi"])
        self.assertIn("Aynı anda 12 iş", t["deneyler"][0]["neden"])

    def test_atil_stok_bekleme_ile_kiyaslanmaz(self):
        """Stok hiç bitmiyorsa etki stoksuz gün değil, hiç inilmeyen stokun payıdır. Ne olduğu yazılır, bekleme yüzdesiyle yarışmaz."""
        t = self.tam(self.csv(SERVIS, v.servis()), self.csv(STOK, v.stok(tampon=20)))
        self.assertEqual(t["oncelik_durumu"], "esit")
        etki = {x["baslik"]: x["etki"] for x in t["deneyler"]}
        self.assertRegex(etki["Stok ve ikmal"], r"^%\d+ \(ortalama stokta hiç inilmeyen pay\)$")
        self.assertRegex(etki["Bekleme ve kapasite"], r"^%\d+ \(toplam bekleme azalması\)$")

    def test_ayni_konu_ancak_acik_farkla_secilir(self):
        """İki tabloda da bekleme var. Küçük tablo yüzdede, büyük tablo toplamda önde: sıra verilmez. Hem pay hem toplam öndeyse verilir."""
        hafif = lambda g: [(f"C-{i}", *r[1:]) for i, r in enumerate(v.servis(gunler=g))]
        agir = lambda g: v.servis(gunler=g, carpan=1.6)
        a, b = self.csv(SERVIS, hafif(5)), self.csv(SERVIS, agir(20))
        tam, _, sira = v.kesfet([str(a), str(b)])
        etki = {x["n"]: x["etki"] for x in sira}
        self.assertGreaterEqual(etki[70] - etki[280], .10)
        self.assertEqual((tam["oncelik_durumu"], len({x["deney"]["ilk"] for x in sira})), ("esit", 1))
        tam, _, sira = v.kesfet([str(self.csv(SERVIS, agir(3))), str(self.csv(SERVIS, hafif(30)))])
        self.assertEqual((tam["oncelik_durumu"], sira[0]["n"]), ("secildi", 420))


class B3Baslik(Ortak):
    def oku(self, d):
        t = tablo.oku([str(d)])[0][0]
        return t, profil.cikar(t, {})

    def test_kisa_ve_donem_basliklari(self):
        sayi = lambda n: [(10 + i, 20 + i * 3 % 7, 30 + i * 5 % 11)[:n] for i in range(12)]
        for baslik, satir, genis in ((("T1", "T2", "Miktar"), sayi(3), False), (("T", "Değer"), sayi(2), False), (("Ürün", "2024", "2025", "2026"), [(f"Ürün {chr(65 + i)}", *r) for i, r in enumerate(sayi(3))], True),
                                     (("2026-01", "2026-02", "2026-03"), sayi(3), True), (("Ürün", "Ocak", "Şubat"), [(f"Ürün {chr(65 + i)}", *r) for i, r in enumerate(sayi(2))], True), (("Q1", "Q2", "Tutar"), sayi(3), True),
                                     (("Kalem", "Satış 2024", "Satış 2025"), [(f"Ürün {chr(65 + i)}", *r) for i, r in enumerate(sayi(2))], True)):
            for yaz in (self.csv, self.xlsx):
                with self.subTest(baslik=baslik, yaz=yaz.__name__):
                    t, p = self.oku(yaz(baslik, satir))
                    self.assertEqual((sorted(t.basliklar), len(t.satirlar)), (sorted(baslik), 12))
                    self.assertEqual(any("Dönemler sütunlara yayılmış" in x for x in p.sorunlar), genis)

    def test_excelde_sayi_ve_tarih_bicimli_donem(self):
        """Excel'de yıl başlığı sayı, ay başlığı tarih hücresidir."""
        for baslik, adlar in ((("Ürün", 2024, 2025, 2026), ["2024", "2025", "2026", "Ürün"]), (("Ürün", v.PZT.replace(month=1, day=1), v.PZT.replace(month=2, day=1), v.PZT.replace(month=3, day=1)), ["2026-01-01", "2026-02-01", "2026-03-01", "Ürün"])):
            t, p = self.oku(self.xlsx(baslik, [(f"Ürün {chr(65 + i)}", 10 + i, 20 + i, 30 + i) for i in range(12)]))
            self.assertEqual((sorted(t.basliklar), len(t.satirlar)), (adlar, 12))
            self.assertIn("Dönemler sütunlara yayılmış", " ".join(p.sorunlar))

    def test_basliksiz_kayit_baslik_sayilmaz(self):
        """Koruma: ilk satırı veri olan dosyada kayıt başlık sanılıp yitirilmez."""
        for satir in ([(gun(i), 5 + i) for i in range(12)], [(f"B-{i}", gun(i), 5 + i) for i in range(12)], [(2010 + i, 2011 + i) for i in range(12)], [(100 + i, 200 + i) for i in range(12)]):
            t, _ = self.oku(self.csv(satir[0], satir[1:]))
            self.assertEqual((len(t.satirlar), set(t.basliklar)), (12, {""}))

    def test_genis_tabloda_tek_donem_yuk_sayilmaz(self):
        s = [(gun(i), 100 + 90 * (i % 7 == 5), 80 + 70 * (i % 7 == 4)) for i in range(42)]
        t = self.tam(self.csv(("Gün", "Satış 2024", "Satış 2025"), s))
        self.assertEqual((t["deneyler"], self.aile(t, "talep")), ([], ["hazirlik"]))


class B4Bag(Ortak):
    SIP, TES = ("Sipariş No", "Sipariş tarihi", "Söz verilen tarih", "Miktar (adet)"), ("Sipariş No", "Teslim tarihi", "Taşıyıcı")

    def test_tek_yanli_kapsama_guvenli_degil(self):
        """Hakemin örneği: 100 sipariş, 40 teslimat. Teslimatların hepsi eşleşir ama 60 sipariş karşılıksızdır."""
        a, b = v.siparis(100)
        yol = [self.csv(self.SIP, a), self.csv(self.TES, b[:40])]
        for d in (yol, yol[::-1]):
            g = self.tam(*d)["baglantilar"][0]
            self.assertEqual((g["tur"], g["durum"]), ("bire bir", "guvenilmez"))
            self.assertIn("60/100", self.metin(g["riskler"]))
            with self.assertRaises(ValueError):
                self.kos(*d, ek=("--bagla", "1"))

    def test_kucuk_eksik_sayisiyla_yazilir(self):
        """100 siparişin 98 teslimatı: bağ kurulabilir, eşi olmayan 2 satır sonuçta görünür."""
        a, b = v.siparis(100)
        d = self.csv(self.SIP, a), self.csv(self.TES, b[:98])
        g = self.tam(*d)["baglantilar"][0]
        self.assertEqual(g["durum"], "guvenli")
        t = self.tam(*d, bagla=1)
        self.assertRegex(self.metin(t["deneyler"][0]["guvenme"]), r"100 satırın 2 tanesinin karşılığı yok")

    def test_ozellik_listesi_ve_olay_tablosu_ayrilir(self):
        """Kullanılmayan ürün tanımı olağandır. Aynı eksik, zamanı olan bir tabloda yitirilen olaydır."""
        olay = [(f"P{i % 6}", gun(i), 5 + i % 4) for i in range(30)]
        g = self.tam(self.csv(("Parça kodu", "Gün", "Adet"), olay), self.csv(("Parça kodu", "Renk"), [(f"P{i}", f"renk {i % 3}") for i in range(12)]))["baglantilar"][0]
        self.assertEqual((g["tur"], g["durum"]), ("çoktan bire", "guvenli"))
        self.assertIn("6/12", self.metin(g["riskler"]))
        g = self.tam(self.csv(("Parça kodu", "Gün", "Adet"), olay), self.csv(("Parça kodu", "Teslim tarihi"), [(f"P{i}", gun(i)) for i in range(12)]))["baglantilar"][0]
        self.assertEqual(g["durum"], "guvenilmez")

    def test_saat_dilimi_farkli_tablolar(self):
        a = [(f"S{i:03d}", f"{gun(i, 9):%Y-%m-%dT%H:%M}:00+03:00") for i in range(30)]
        b = [(f"S{i:03d}", f"{gun(i, 8):%Y-%m-%dT%H:%M}:00Z") for i in range(30)]
        g = self.tam(self.csv(("Kayıt kodu", "Başlama"), a), self.csv(("Kayıt kodu", "Bitiş"), b))["baglantilar"][0]
        self.assertEqual(g["durum"], "guvenilmez")
        self.assertIn("saat dilimi", self.metin(g["riskler"]))


class B5Aile(Ortak):
    def test_gun_duzeyinde_ariza_ayni_ana_yigilmaz(self):
        """Günde üç arıza, ikişer saat. Saatleri bilinmediği için aynı anda üç birim kapalı denemez."""
        s = [(gun(g), f"Pompa {m + 1}", 2) for g in range(12) for m in range(3)]
        t = self.tam(self.csv(("Arıza tarihi", "Pompa", "Duruş süresi (saat)"), s))
        self.assertEqual((self.aile(t, "ariza")[0], t["deneyler"]), ("hazirlik", []))
        self.assertNotIn("aynı anda en çok 3", self.metin(t))
        self.assertIn("Arızanın başladığı saat", self.metin(t["hazirlik"]))

    def test_ariza_tipi_birim_degildir(self):
        s = [(("Mekanik", "Elektrik")[i % 2], a.replace("Asansör", "Pompa"), b, c) for i, (a, b, c) in enumerate(v.arizalar())]
        x = self.tam(self.csv(("Arıza tipi", "Pompa", "Arıza zamanı", "Dönüş zamanı"), s))["deneyler"][0]
        self.assertIn("T1 · “Pompa”", x["kaynak"])
        self.assertNotIn("T1 · “Arıza tipi”", x["kaynak"])
        # Yalnız arıza tipi varsa birim bilinmez. Uydurulmaz, sorulur.
        t = self.tam(self.csv(("Arıza tipi", "Arıza zamanı", "Dönüş zamanı"), [(r[0], *r[2:]) for r in s]))
        self.assertIn("birim sütunu: yok", t["deneyler"][0]["olcumler"])
        self.assertEqual(t["deneyler"][0]["durum"], "kosullu")
        self.assertIn("=kaynak", t["soru"]["yanit"])

    def test_yasakta_artis_onerilmez_ve_stres_diye_yazilmaz(self):
        ariza = self.csv(("Cihaz", "Arıza zamanı", "Dönüş zamanı"), v.arizalar())
        for amac in ("Yedek ekleme. Arızada kapalı süreyi azalt", "Yedek almadan arızayı azalt"):
            t = self.tam(ariza, amac=amac)
            self.assertNotRegex(self.metin(t["deneyler"]), r"[Yy]edek \+|bir yedek kadar|yedek sayısı")
            self.assertIn("Kaynak ekleme yasağı uygulandı", t["amac_uyumu"])
            with self.assertRaises(ValueError):
                self.tam(ariza, amac=amac, var=dict(yedek=2))
        yuk = self.csv(("Gün", "Ziyaretçi sayısı"), [(gun(i), (100, 90, 95, 105, 160, 210, 180)[i % 7]) for i in range(42)])
        t = self.tam(yuk, amac="Kapasite artırma. Yükü azalt")
        self.assertTrue(t["deneyler"])
        self.assertNotRegex(self.metin(t["deneyler"]), r"Kapasite \+|Kapasite payı")
        self.assertTrue(all("Yedek +2 [stres]" not in x for x in self.tam(ariza)["deneyler"][0]["deney"]["satirlar"]))

    def test_etkisiz_deneme_one_gecmez(self):
        """30 sipariş 4 günde, 10 sipariş 25 günde gelir, söz 5 gün. 14 gün erken istemek hiçbirini kurtarmaz."""
        t = self.tam(self.csv(SOZLU, gecikmeli([25 if i % 4 == 3 else 4 for i in range(40)])))
        x = t["deneyler"][0]
        self.assertEqual((x["durum"], x["deney"]["ilk"]), ("denendi", "En uzun teslimleri ortanca süreye indir"))
        self.assertIn("geciken 10 → 0/40", next(s for s in x["deney"]["satirlar"] if s.startswith("En uzun")))
        # İki deneme de işe yaramıyorsa öneri yoktur: bütün gecikenler 25 gün, ortanca da 25 gün.
        t = self.tam(self.csv(SOZLU, gecikmeli([25 if i % 4 else 4 for i in range(40)])))
        self.assertEqual((t["deneyler"], self.aile(t, "teslim")), ([], ["cekimser"]))

    def ikili(self):
        """Giriş ve çıkış aynı günde ayrı satırda, kalan her satırda yazılı."""
        s = []
        for t, u, g, c, k in v.stok(gecikme=2):
            s += [(t, u, g, 0, k + c), (t, u, 0, c, k)] if g else [(t, u, g, c, k)]
        return s

    def test_stokta_satir_sirasi_sonucu_degistirmez(self):
        s, ozetler, sifir = self.ikili(), set(), set()
        for tohum in range(4):
            karma = s[:]
            random.Random(tohum).shuffle(karma)
            t = self.tam(self.csv(STOK, karma if tohum else s))
            ozetler.add(t["icerik_ozeti"])
            sifir |= {o for x in t["deneyler"] for o in x["olcumler"] if o.startswith("stoksuz gün")}
        self.assertEqual((len(ozetler), sifir), (1, {"stoksuz gün: 12 gün (payda: 80 kayıtlı kalem-gün)"}))

    def test_haftalik_stok_kaydinda_gun_uydurulmaz(self):
        """Haftada bir yazılan 40 kayıt. Aradaki günlerin stoku bilinmez, stoksuz sayılmaz."""
        s, kalan = [], 0
        for i in range(40):
            giren, cikan = (30, 10) if i % 4 == 0 else (0, 10)
            kalan = max(0, kalan + giren - cikan)
            s.append((gun(7 * i), giren, cikan if i % 4 != 3 else 0, kalan))
        t = self.tam(self.csv(("Tarih", "Giren", "Çıkan", "Kalan"), s))
        kayit = next(x for x in t["deneyler"] if x["baslik"] == "Stok ve ikmal")
        self.assertIn(f"stoksuz gün: {sum(k == 0 for *_, k in s)} gün (payda: 40 kayıtlı kalem-gün)", kayit["olcumler"])
        self.assertEqual(kayit["durum"], "kosullu")


class B6Yazim(Ortak):
    def kolonlar(self, baslik, satir, secim=None):
        t = tablo.oku([str(self.csv(baslik, satir))])[0][0]
        return {k.ad: k for k in profil.cikar(t, secim or {}).kolonlar}

    def test_ondalik_ve_tarih_karari_sutundan_sutuna_tasinmaz(self):
        s = [(f"{1 + i % 9}.{100 + i * 37 % 900}", f"{i},5") for i in range(12)]
        k = self.kolonlar(("Tutar", "Kur"), s)
        self.assertEqual((k["Tutar"].tur, k["Kur"].tur), ("belirsiz", "sayi"))
        self.assertIn("--ondalik T1:1=", k["Tutar"].soru[2])
        s = [(f"{13 + i}/03/2026", f"0{1 + i % 9}/0{1 + i * 2 % 7}/2026") for i in range(12)]
        k = self.kolonlar(("Sipariş tarihi", "Fatura tarihi"), s)
        self.assertEqual((k["Sipariş tarihi"].tur, k["Fatura tarihi"].tur), ("zaman", "belirsiz"))
        self.assertIn("--tarih T1:2=", k["Fatura tarihi"].soru[2])

    def test_secim_yalniz_gosterilen_sutuna_islenir(self):
        d = self.csv(("Tutar", "Oran", "Gün"), [(f"{1 + i % 9}.{100 + i * 37 % 900}", f"{1 + i % 5}.{200 + i * 11 % 700}", gun(i)) for i in range(20)])
        sutun = self.metin(self.kos(d, ek=("--ondalik", "T1:1=virgul", "--ondalik", "T1:2=nokta"))["veri"][0]["sutunlar"])
        self.assertNotIn("BELİRSİZ", sutun)
        self.assertRegex(sutun, r"Oran: sayı, birimi yazılmamış; ortanca yaklaşık \d,\d")
        self.assertRegex(sutun, r"Tutar: sayı, birimi yazılmamış; ortanca yaklaşık \d\.\d{3}")

    def dilimli(self, bitis_dilimi):
        fark = dict(Z=-3).get(bitis_dilimi, 0)
        yaz = lambda t, z, f=0: f"{t + timedelta(hours=f):%Y-%m-%dT%H:%M}:00{z}"
        return [(n, yaz(g, "+03:00"), yaz(b, "+03:00"), yaz(z, bitis_dilimi, fark), m) for n, g, b, z, m in v.servis()]

    def test_sutunlar_arasi_saat_dilimi(self):
        """Aynı anlar, bitiş UTC yazılmış. Bekleme ve işlem süresi değişmemeli: 1.070 dk."""
        for dilim in ("+03:00", "Z"):
            x = self.tam(self.csv(SERVIS, self.dilimli(dilim)))["deneyler"]
            self.assertTrue(x, dilim)
            self.assertIn("toplam bekleme: 1.070 dk (payda: 70)", x[0]["olcumler"])

    def test_dilim_esitliginde_satir_sirasi_onemsiz(self):
        s = [r if i % 2 else (r[0], *[f"{x - timedelta(hours=3):%Y-%m-%dT%H:%M}:00Z" for x in r[1:4]], r[4]) if i % 2 == 0 else r for i, r in enumerate(v.servis())]
        s = [tuple(x if isinstance(x, str) else f"{x:%Y-%m-%dT%H:%M}:00+03:00" for x in r) for r in s]
        a, b = (self.tam(self.csv(SERVIS, x)) for x in (s, s[::-1]))
        self.assertEqual(a["icerik_ozeti"], b["icerik_ozeti"])
        self.assertEqual(a["veri"][0]["zaman"], b["veri"][0]["zaman"])

    def test_birlesen_gun_ve_saatte_doluluk(self):
        s = [(gun(i) if i % 3 else None, f"{8 + i % 5:02}:10", f"{14 + i % 5:02}:20") for i in range(30)]
        k = self.kolonlar(("Tarih", "Başlama saati", "Bitiş saati"), s)
        self.assertEqual([(x.dolu, sum(h is not None for h in x.deger)) for x in (k["Başlama saati"], k["Bitiş saati"])], [(20, 20)] * 2)

    def test_gecersiz_rol_sessizce_yutulmaz(self):
        d = self.csv(SERVIS, v.servis())
        for rol in (("T1:99=basla",), ("T1:1=basla",), ("T1:5=miktar",), ("T1:2=gelis", "T1:3=gelis")):
            with self.subTest(rol=rol), self.assertRaises(ValueError):
                self.kos(d, ek=[x for r in rol for x in ("--rol", r)])

    def test_kapasite_sorusu_beklemeyle_eslesir(self):
        t = self.tam(self.csv(SERVIS, v.servis()), amac="Kapasite yeter mi?")
        self.assertIn("Bekleme ve kapasite konusu önce gelen deneyle eşleşiyor", t["amac_uyumu"])
        self.assertNotIn("açılamadı", t["amac_uyumu"])

    def test_okuma_sozu_izin_reddi_degildir(self):
        d = self.csv(SERVIS, v.servis())
        for amac in ("Sayaç okuma süresi neden uzuyor, beklemeyi azalt", "Barkod okuma kuyruğunu kısalt", "Yeni şube açmayın, beklemeyi azaltın"):
            with self.subTest(amac=amac):
                self.assertEqual(self.kos(d, ek=("--amac", amac))["oncelik_durumu"], "secildi")
        for amac in ("Dosyayı okuma", "Dosyayı okuma, beklemeyi azalt", "Verileri okumayın", "Tabloyu okumadan yanıtla"):
            with self.subTest(amac=amac), self.assertRaises(ValueError):
                self.kos(d, ek=("--amac", amac))

    def test_disalama_ve_yasak_cumleciginde_kalir(self):
        """İki tablo eşit düzeyde. Dışlanan konu öne geçmez, yasak sözü istenen konu sayılmaz."""
        d = self.csv(SERVIS, v.servis()), self.csv(STOK, v.stok(gecikme=2))
        for amac, konu, yasak in (("Stok beni ilgilendirmiyor, beklemeyi azalt", "Bekleme ve kapasite", False), ("Personel sayısını artırmadan kuyruğu kısalt", "Bekleme ve kapasite", True), ("Beklemeye bakma, stoğu incele", "Stok ve ikmal", False), ("Bekleme dışında ne yapılabilir?", "Stok ve ikmal", False), ("Kapasite artırmadan beklemeyi azalt", "Bekleme ve kapasite", True),
                                  ("Beklemeyi azalt ama yeni personel almayalım", "Bekleme ve kapasite", True), ("Personel alma maliyeti yüksek, stok ne zaman tükenir?", "Stok ve ikmal", False)):
            with self.subTest(amac=amac):
                t = self.tam(*d, amac=amac)
                self.assertEqual((t["oncelik_durumu"], t["deneyler"][0]["baslik"]), ("secildi", konu))
                self.assertEqual("Kaynak ekleme yasağı uygulandı" in (t["amac_uyumu"] or ""), yasak)

    def test_yakinma_ve_soru_dislama_sayilmaz(self):
        d = self.csv(SERVIS, v.servis()), self.csv(STOK, v.stok(gecikme=2))
        for amac in ("Bekleme normal değil", "Sorun stok değil, bekleme", "Bekleme konusunda kaynak eklemeden önce neye bakmalı?"):
            with self.subTest(amac=amac):
                t = self.tam(*d, amac=amac)
                self.assertEqual((t["oncelik_durumu"], t["deneyler"][0]["baslik"]), ("secildi", "Bekleme ve kapasite"))
                self.assertNotIn("Kaynak ekleme yasağı", t["amac_uyumu"])
        t = self.tam(self.csv(("Cihaz", "Arıza zamanı", "Dönüş zamanı"), v.arizalar()), amac="Yedek gerekmez mi?")
        self.assertIn("Kapalı birim ve yedek konusu önce gelen deneyle eşleşiyor", t["amac_uyumu"])


class Korunan(Ortak):
    def test_asiri_sure_bellek_tuketmez(self):
        """Dakika sütununa yazılmış milyarlık sayılar milyarlık kapasite dizisi kurdurmaz. Kapasite iş sayısını aşamaz."""
        d = self.csv(("Geliş", "İşlem süresi (dk)"), [(gun(i % 3, 9, i), 5 * 10 ** 12 + i) for i in range(30)])
        try:
            t = self.tam(d)
        except MemoryError:
            self.fail("bellek tükendi")
        self.assertNotIn("denendi", self.aile(t, "akis"))
        self.assertTrue(self.tam(self.csv(("Geliş", "İşlem süresi (dk)"), [(gun(i % 3, 9, i), 45) for i in range(30)]), var=dict(kapasite=1_000_000))["cekimser"])

    def test_t_adli_sutun_ve_tablo_sirasi(self):
        """T1 adlı sütun tablo numarası sanılmaz. Dosya sırası içerik özetini değiştirmez."""
        a, b = self.csv(("Gün", "T1", "T2"), [(gun(i), 100 + 90 * (i % 7 == 5), 50) for i in range(42)]), self.csv(SERVIS, v.servis())
        self.assertEqual(self.tam(a, b)["icerik_ozeti"], self.tam(b, a)["icerik_ozeti"])

    def test_onceki_kesif_esit_durumu_ad_diye_yazmaz(self):
        a, b = self.csv(SERVIS, v.servis()), self.csv(STOK, v.stok(tampon=20))
        self.kos(a, ek=("--cikti", str(self.k / "once")))
        s = self.sonuc(a, b, ek=("--onceki", str(self.k / "once")))
        self.assertIn("Öncelik değişti: Bekleme ve kapasite → eşit seçenekler, öncelik yok.", s.yapi["degisim"])

    def test_belgede_baslik_bicim_uretmez(self):
        d = self.csv((*SERVIS[:4], "Masa_[A]_#1"), v.servis())
        self.sonuc(d, ek=("--cikti", str(self.k / "o")), sor=lambda t: dict(v.oneri(t), goster=["T1:5"]))
        md = (self.k / "o" / "kesif.md").read_text(encoding="utf-8")
        self.assertIn(r"Masa\_\[A\]\_\#1", md)
        self.assertNotIn("Masa_[A]_#1", md)


if __name__ == "__main__":
    unittest.main()

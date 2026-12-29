"""firsat hazırlığı ve kapıdan önceki ham hesap: tek okuma, taslak, onaylı yanıt, eksik veri, kararlılık ve 0.6.10 ile aynılık.

TABAN özetleri 0.6.10 kodunun kendi çıktısındandır. Numaralar üretilmiş deneme dizisidir.
"""
from datetime import timedelta
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import firsat
import firsat_vaka as v
import onay
import onay_vaka
import profil

TABAN = dict(
    ornek="sema:a9a5f51d mod:955cca1c amac_uyumu:74234e98 kararlariniz:4f53cda1 veri:46a6eeaf okunmayan:4f53cda1 oncelik_durumu:7c58a688 oncelik_nedeni:48ad9fb0 deneyler:9b2bc4e2 hazirlik:4f53cda1 cekimser:4f53cda1 baglantilar:4f53cda1 soru:e0919a7b sinir:f0905869 yeniden_oynatma:785f3ec7 icerik_ozeti:51892b3a izler:8d46d09b sira:4f53cda1",
    servis="sema:a9a5f51d mod:955cca1c amac_uyumu:74234e98 kararlariniz:4f53cda1 veri:913805e6 okunmayan:4f53cda1 oncelik_durumu:72357888 oncelik_nedeni:612f69ad deneyler:0fad6d1e hazirlik:4f53cda1 cekimser:4f53cda1 baglantilar:4f53cda1 soru:74234e98 sinir:f0905869 yeniden_oynatma:e629fa65 icerik_ozeti:e0fe2f1b izler:988db851 sira:3533af9c",
    stok="sema:a9a5f51d mod:955cca1c amac_uyumu:74234e98 kararlariniz:4f53cda1 veri:2b6b6582 okunmayan:4f53cda1 oncelik_durumu:72357888 oncelik_nedeni:612f69ad deneyler:abeedeba hazirlik:4f53cda1 cekimser:4f53cda1 baglantilar:4f53cda1 soru:74234e98 sinir:f0905869 yeniden_oynatma:9400f1b2 icerik_ozeti:45a9a2ee izler:f6348424 sira:a48a2d8c",
    bagli="sema:a9a5f51d mod:955cca1c amac_uyumu:74234e98 kararlariniz:4f53cda1 veri:747577e8 okunmayan:4f53cda1 oncelik_durumu:1d1b4501 oncelik_nedeni:249749c9 deneyler:4f53cda1 hazirlik:42e5b10d cekimser:11305018 baglantilar:fc82de8d soru:4cf38015 sinir:f0905869 yeniden_oynatma:5feceb66 icerik_ozeti:10b48cec izler:fcd2afab sira:4f53cda1",
    ariza="sema:a9a5f51d mod:955cca1c amac_uyumu:74234e98 kararlariniz:4f53cda1 veri:a33fcef9 okunmayan:4f53cda1 oncelik_durumu:ab03da19 oncelik_nedeni:d195f338 deneyler:148c2744 hazirlik:4f53cda1 cekimser:c10f2ef9 baglantilar:4f53cda1 soru:19169844 sinir:f0905869 yeniden_oynatma:4b227777 icerik_ozeti:e278fc3f izler:cd9133b7 sira:4f53cda1")
KIYAS = ("oncelik_durumu", "oncelik_nedeni", "deneyler", "hazirlik", "cekimser", "baglantilar", "soru")
EKSIK = "Ölçü sütununun %5 veya daha çoğu eksik."
KAYMIS = "55.511.122,33"  # Kuruşa kaymış cep de gerçek tutar da olabilir.
tr = lambda x: f"{x:,.2f}".translate(str.maketrans(",.", ".,"))
gun = lambda i: v.PZT + timedelta(days=i)


def yuk(n=50, bos=(), supheli=()):
    """Haftanın iki günü yoğun günlük tutar. bos ve supheli: satır sıraları."""
    r = random.Random(5)
    return [(gun(i), "" if i in bos else KAYMIS if i in supheli else tr(r.uniform(900, 1100) * (2.5 if i % 7 in (1, 2) else 1))) for i in range(n)]


def deger(metin):
    return Decimal(metin.replace(".", "").replace(",", "."))


class Ortak(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.k = Path(d.name)

    def csv(self, baslik, satirlar, ad="a.csv"):
        return str(v.csv_yaz(self.k / ad, baslik, satirlar))

    def hazirla(self, *yollar, ek=()):
        return firsat.hazirla([*(x for d in yollar for x in ("--dosya", str(d))), "--yerel-izin", *ek])

    def hesapla(self, h, karar="haric", **ek):
        """Öneri yanıtı, şüpheli sütunlara tek karar. ek: yanıtın değişen alanları."""
        y = onay.ilk_durum(h["taslak"])
        y["supheli"] = {s["yer"]: karar for t in h["taslak"]["tablolar"] for s in t["sutunlar"] if s["supheli"]}
        for alan, d in ek.items():
            y[alan] |= d
        return firsat.hesapla(h, onay.ver(h["taslak"], y))

    def ozet(self, ham, yer):
        return next(o for o in ham["ozetler"] if o["yer"] == yer)

    def kod(self, kod, f, *a):
        with self.assertRaises(onay.OnayHatasi) as h:
            f(*a)
        self.assertEqual(h.exception.kod, kod)

    def ayni(self, a, b, haric=()):
        """B1 kıyası: yalnız karar notu ve hariç sayısı atlanır."""
        for alan in KIYAS:
            x, y = ([{k: d for k, d in r.items() if k != "karar_notlari"} for r in t[alan]] if isinstance(t[alan], list) else t[alan] for t in (a, b))
            self.assertEqual(x, y, alan)
        x, y = ([{k: d for k, d in o.items() if k != "haric"} for o in t["ozetler"] if o["yer"] not in haric] for t in (a, b))
        self.assertEqual(x, y)


class Taban(Ortak):
    def test_ham_kayit_0610_ile_ayni(self):
        a, b = v.siparis()
        dosya = dict(servis=[(("Başvuru No", "Geliş", "Başlama", "Bitiş", "Masa"), v.servis())], stok=[(("Tarih", "Ürün", "Giren", "Çıkan", "Kalan"), v.stok(gecikme=2))],
                     bagli=[(("Sipariş No", "Sipariş tarihi", "Söz verilen tarih", "Miktar (adet)"), a), (("Sipariş No", "Teslim tarihi", "Taşıyıcı"), b)], ariza=[(("Birim", "Arıza zamanı", "Devreye dönüş"), v.arizalar())])
        for ad, beklenen in TABAN.items():
            with self.subTest(ad=ad):
                ham = firsat.hesapla(firsat.hazirla(["--ornek"])) if ad == "ornek" else self.hesapla(self.hazirla(*(self.csv(*x, f"{i}.csv") for i, x in enumerate(dosya[ad]))))
                self.assertEqual(ham["onay_bekleyen"], [])
                ozet = {k: hashlib.sha256(json.dumps(x, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:8] for k, x in ham.items() if k not in ("kisa", "ozetler", "maske", "onay_bekleyen")}
                self.assertEqual(ozet, dict(x.split(":") for x in beklenen.split()))

    def test_run(self):
        self.assertEqual(firsat.run(["--ornek"]), firsat.hesapla(firsat.hazirla(["--ornek"]))["kisa"])
        self.kod("SSP-ONAY-GEREKLI", firsat.run, ["--dosya", self.csv(("Tarih", "Tutar (TL)"), yuk()), "--yerel-izin"])

    def test_oneri_secim_sayilmaz(self):
        h = self.hazirla(self.csv(("Tarih", "Tutar (TL)"), yuk()))
        ham = self.hesapla(h)
        self.assertFalse(any(k.secildi for x in ham.yapisal["tablolar"] for k in x["profil"].kolonlar))
        ham = self.hesapla(h, roller={"T1:2": "miktar"})
        self.assertEqual([k.yer for x in ham.yapisal["tablolar"] for k in x["profil"].kolonlar if k.secildi], [2])


class Hazirlik(Ortak):
    def test_onay_secenegi_dosyadan_once_reddedilir(self):
        for ek in (["--onay", "x.json"], ["--onay-iste", "x.json"], ["--onay-kodu", "KOD"], ["--karar", "T1:2=gercek"], ["--karar=T1:2=gercek"], ["--onay=evet"], ["--onayla"]):
            with self.subTest(ek=ek), mock.patch.object(firsat, "oku", side_effect=AssertionError("dosya okundu")):
                self.kod("SSP-ONAY-SECENEK", firsat.hazirla, ["--dosya", "yok.csv", "--yerel-izin", *ek])

    def test_dosya_bir_kez_okunur(self):
        yol = self.csv(("Tarih", "Tutar (TL)"), yuk(supheli=(4,)))
        bayt, asil, say = Path(yol).read_bytes(), Path.read_bytes, []

        def oku(p):
            say.append(p.name)
            return asil(p)
        with mock.patch.object(Path, "read_bytes", oku):
            h = self.hazirla(yol)
            self.assertEqual((say.count("a.csv"), h["izler"]), (1, [hashlib.sha256(bayt).hexdigest()]))
            self.hesapla(h)
        self.assertEqual(say.count("a.csv"), 1)

    def test_onay_bu_dosyaya_baglidir(self):
        h, b = self.hazirla(self.csv(("Tarih", "Tutar (TL)"), yuk())), self.hazirla(self.csv(("Tarih", "Tutar (TL)"), yuk(40), "b.csv"))
        self.kod("SSP-ONAY-GECERSIZ", firsat.hesapla, h)
        self.kod("SSP-ONAY-GECERSIZ", firsat.hesapla, h, onay.ver(b["taslak"], onay.ilk_durum(b["taslak"])))

    def test_taslak(self):
        satir = [(f"0{1 + i % 9}/0{1 + i % 5}/2026", KAYMIS if i == 3 else tr(200 + 7 * i), f"kisi{i}@ornek.test", str(100 + i * 7 % 60)) for i in range(40)]
        yol = self.csv(("Tarih", "Tutar (TL)", "E-posta", "Bekleme süresi"), satir)
        t = self.hazirla(yol, ek=("--yalniz-yerel", "--tarih", "T1:1=ay-gun", "--rol", "T1:2=cikan"))["taslak"]
        self.assertEqual((t["komut"], t["yerel_sabit"], t["goster_ek"], len(t["izler"])), ("firsat", True, [], 1))
        (tablo,) = t["tablolar"]
        self.assertEqual((tablo["ad"], tablo["dosya"], tablo["dosya_adi"], tablo["satir"]), ("T1", 1, "a.csv", 40))
        a, b, c, d = tablo["sutunlar"]
        self.assertEqual([s["yer"] for s in (a, b, c, d)], ["T1:1", "T1:2", "T1:3", "T1:4"])
        self.assertEqual((a["belirsiz"], a["belirsiz_secenekler"], a["belirsiz_oneri"], a["dolu"]), ("tarih", ["gun-ay", "ay-gun"], "ay-gun", 40))
        self.assertEqual((b["rol"], b["supheli"], b["secenekler"], b["kisisel"]), ("cikan", 1, ["haric", "gercek", "kullanma"], False))
        self.assertEqual((c["kisisel"], c["goster"], c["supheli"]), (True, False, 0))
        self.assertEqual((d["belirsiz"], d["belirsiz_secenekler"]), ("sure", ["sn", "dk", "sa", "gun"]))
        self.assertNotIn("belirsiz_oneri", d)
        self.assertEqual(onay.ilk_durum(t)["tarih"], {"T1:1": "ay-gun"})
        self.assertFalse(self.hazirla(yol)["taslak"]["yerel_sabit"])

    def test_haric_sonrasi_ondalik_belirsizligi_bastan_sorulur(self):
        satir = [(gun(i), KAYMIS if i == 3 else f"{80 + i}.{100 + i * 13}") for i in range(30)]
        h = self.hazirla(self.csv(("Tarih", "Tutar (TL)"), satir))
        s = h["taslak"]["tablolar"][0]["sutunlar"][1]
        self.assertEqual((s["supheli"] > 0, s["belirsiz"]), (True, "ondalik"))
        self.assertIsNone(self.ozet(self.hesapla(h), "T1:2")["toplam"])
        self.assertEqual(self.ozet(self.hesapla(h, ondalik={"T1:2": "nokta"}), "T1:2")["dolu"], 29)

    def test_kisisel_sutun_oneri_ile_acilmaz(self):
        h = self.hazirla(self.csv(("Tarih", "E-posta", "Tutar (TL)"), [(a, f"kisi{i}@ornek.test", b) for i, (a, b) in enumerate(yuk())]))
        o = self.ozet(self.hesapla(h), "T1:2")
        self.assertTrue(o["kapali"])
        self.assertEqual({o[a] for a in ("satir", "dolu", "bozuk", "toplam", "ortalama", "ortanca", "p90", "en_buyuk", "haric")}, {None})


class Eksik(Ortak):
    """50 günde 2 eksik %4, 3 eksik %6'dır."""
    def durum(self, **ek):
        ham = self.hesapla(self.hazirla(self.csv(("Tarih", "Tutar (TL)"), yuk(**ek))))
        return ham, self.ozet(ham, "T1:2")

    def test_yuzde_dort(self):
        for ek in (dict(bos=(5, 20)), dict(supheli=(5, 20)), dict(bos=(5,), supheli=(20,))):
            with self.subTest(ek=ek):
                ham, o = self.durum(**ek)
                gercek = sum(deger(h) for _, h in yuk(bos=(5, 20)) if h)
                self.assertEqual((o["satir"], o["dolu"], round(o["toplam"], 2)), (50, 48, float(gercek)))
                self.assertEqual((ham["oncelik_durumu"], len(ham["deneyler"]), ham["hazirlik"]), ("kosullu", 1, []))

    def test_yuzde_alti(self):
        for ek in (dict(bos=(5, 20, 33)), dict(supheli=(5, 20, 33)), dict(bos=(5,), supheli=(20, 33))):
            with self.subTest(ek=ek):
                ham, o = self.durum(**ek)
                v = [float(deger(h)) for _, h in yuk(bos=(5, 20, 33)) if h]
                self.assertEqual((o["satir"], o["dolu"], o["toplam"], round(o["ortalama"], 6)), (50, 47, None, round(sum(v) / 47, 6)))  # Ortalama yalnız ham kayıttadır.
                self.assertEqual({"toplam", "ortalama"} & set(firsat.cikis(ham)["veri"][0]["sutunlar"][1]), set())
                self.assertEqual((ham["oncelik_durumu"], ham["deneyler"], [r["neden"] for r in ham["hazirlik"]]), ("yok", [], [EKSIK]))
                self.assertNotIn("olcumler", ham["hazirlik"][0])
                self.assertNotIn("oncelik", ham["kisa"])

    def test_stok_olcusu_eksik(self):
        satir = [list(x) for x in v.stok(gecikme=2, kalemler=("U-1",))]
        tam = self.hesapla(self.hazirla(self.csv(("Tarih", "Ürün", "Giren", "Çıkan", "Kalan"), satir)))
        self.assertEqual(tam["oncelik_durumu"], "secildi")
        for i in (9, 19, 29):
            satir[i][2] = None
        ham = self.hesapla(self.hazirla(self.csv(("Tarih", "Ürün", "Giren", "Çıkan", "Kalan"), satir)))
        self.assertFalse([r for r in ham.yapisal["deneyler"] if r["aile"] == "stok"])

    def test_sure_olcusu_eksik(self):
        for eksik, durum, neden in (((), "kosullu", []), ((5, 20), "kosullu", []), ((5, 20, 33), "yok", [EKSIK])):
            satir = [(no, gelis, "" if i in eksik else round((bitis - basla).total_seconds() / 60)) for i, (no, gelis, basla, bitis, _) in enumerate(v.servis(4)[:50])]
            ham = self.hesapla(self.hazirla(self.csv(("Kayıt No", "Geliş", "İşlem süresi (dk)"), satir)))
            with self.subTest(eksik=len(eksik)):
                self.assertEqual((ham["oncelik_durumu"], [r["neden"] for r in ham["hazirlik"]]), (durum, neden))


class Toplam(Ortak):
    def test_kurusuna_kadar(self):
        r = random.Random(3)
        for baslik, ust, kurus in (("Fatura (TL)", 9_999_999, True), ("Yıllık gider (TL)", 999_999_999, False), ("Yol (km)", 900_000, True)):
            d = [Decimal(r.randrange(100, ust * 100)) / 100 if kurus else Decimal(r.randrange(1000, ust)) for _ in range(60)]
            yaz = (lambda x: tr(x)) if kurus else (lambda x: f"{x:,}".replace(",", "."))
            h = self.hazirla(self.csv(("Tarih", baslik), [(gun(i), yaz(x)) for i, x in enumerate(d)]))
            o = self.ozet(self.hesapla(h, "gercek"), "T1:2")
            with self.subTest(baslik=baslik):
                self.assertEqual((round(o["toplam"], 2), o["dolu"], o["en_buyuk"]), (float(sum(d)), 60, float(max(d))))
                self.assertEqual(o["p90"], float(sorted(d)[53]))  # En yakın sıra: 60 değerin 54'üncüsü.

    def test_rastlanti_denetim_sutunu_kapatmaz(self):
        """B3: olağan uzunlukta tutarların beşte birinden çoğu, sonuna sıfır eklenince TCKN denetimini tutuyor. Sütun kapanmaz, kullanıcıya sorulur ve "gercek" ile kuruşuna kadar okunur."""
        tutan = [2_694_153, 48_344_142, 55_436_809, 376_315_708]  # Uydurma. Hiçbirinde on bir hane yazılı değil.
        for baslik, d in (("Yol (km)", [14_260, *tutan[:3], 674_990, 202_176, 11_172_619, 82_202_331, 1_058_025, 500_140, 71_300, 9_400, 33_750, 6_121_700]),  # 14 satırda üç hücre.
                          ("Fatura tutarı (TL)", [*tutan, 14_260, 11_172_619, 82_202_331, 1_058_025, 6_121_700, 7_310_255]),
                          ("Maaş (TL)", [*map(Decimal, ("67491784.13", "2694153.00", "48344142", "1250.75", "980.10", "8120455.50", "3905118.25", "6340027.10", "1250300.75"))])):
            yol = self.csv(("Tarih", baslik), [(gun(i), tr(x) if baslik == "Maaş (TL)" else f"{x:,}".replace(",", ".")) for i, x in enumerate(d)])
            h = self.hazirla(yol)
            s = h["taslak"]["tablolar"][0]["sutunlar"][1]
            with self.subTest(baslik=baslik):
                self.assertEqual((s["kisisel"], s["secenekler"]), (False, ["haric", "gercek", "kullanma"]))
                o = self.ozet(self.hesapla(h, "gercek"), "T1:2")
                self.assertEqual((o["kapali"], o["dolu"], round(o["toplam"], 2)), (False, len(d), float(sum(d))))
                o = self.ozet(self.hesapla(self.hazirla(yol)), "T1:2")  # "haric" yalnız sorulan hücreleri çıkarır.
                self.assertEqual((o["dolu"], o["haric"]), (len(d) - s["supheli"], s["supheli"]))

    def test_butun_hucreleri_haric_sutun_acik_kalir(self):
        """Kuruşlu tutarların hepsi telefona benzer ve sorulur. "haric" yanıtı hepsini çıkarır: sütun kapanmış sayılmaz, boş ve hariç sayısıyla yazılır, maskesi de kapalı sütunu göstermez."""
        d = [f"{50_000_000 + 30_011 * i},{10 + i}" for i in range(1, 17)]
        h = self.hazirla(self.csv(("Tarih", "Referans", "Adet"), [(gun(i), x, 5 + i % 7) for i, x in enumerate(d)]))
        self.assertEqual(h["taslak"]["tablolar"][0]["sutunlar"][1]["supheli"], 16)
        ham = self.hesapla(h)
        o = self.ozet(ham, "T1:2")
        self.assertEqual((o["kapali"], o["dolu"], o["haric"], o["toplam"], ham["maske"]["T1:2"]), (False, 0, 16, None, list(range(1, 17))))

    def sorulur(self, baslik, d, tutan=range(3)):
        """Tek sütunu çözer. True: tutan satırların hepsi sorulur. False: eski kural geçerlidir, hiçbiri sorulmaz, hepsi saklanır. Arası hatadır."""
        k = profil.Kolon(baslik, 2, ipucu=profil.ipuclari(baslik), birim=profil.birim_bul(baslik))
        profil.coz(k, d, {})
        sorulan, saklanan = set(tutan) & k.bekleyen, set(tutan) <= k.gizli
        self.assertEqual((k.tur == "onay", sorulan), (True, set(tutan)) if sorulan else (False, set()), (d, k.not_))
        self.assertTrue(saklanan, (d, k.not_))  # Sütun beklerken de, eski kuralda da hiçbir değer okunmaz.
        return bool(sorulan)

    def test_rastlanti_istisnasi_disinda_eski_kural(self):
        """Sütun 0.6.10'daki gibi sorulmadan kapanır: tutar yinelenmiş, tutanlar çoğunlukta, hücre uzun, ondalık üç hane, sütunda metin veya hücrede birim var."""
        a, b = [2_694_153, 48_344_142, 55_436_809], [53_211_122, 53_211_123, 1_111_111, 1_111_112, 1_111_113]
        for baslik, d in (("Tutar", [x for x in a for _ in (0, 1)] + [1250, 1350, 1450, 1550]), ("Tutar", [*a, 1250, 980]), ("Tutar (TL)", [*a, *b, 1_111_114, 1_234_567_890]),
                          ("Tutar (TL)", ["48344,142", "55436,809", "376315,708", *b, 1_111_114, 1_111_115]), ("Tutar", [*a, *b, "yok", "yok"]), ("Tutar", [f"{x} TL" for x in (*a, *b, 1_111_114, 1_111_115)])):
            with self.subTest(d=d):
                h = self.hazirla(self.csv(("Tarih", baslik), [(gun(i), x) for i, x in enumerate(d)]))
                k = h["taslak"]["tablolar"][0]["sutunlar"][1]
                self.assertEqual((k["kisisel"], k["supheli"]), (True, 0))
                self.assertTrue(self.ozet(self.hesapla(h), "T1:2")["kapali"])
        # Metin hücreli uzun sütun kapanmaz, tutan üç hücre eskisi gibi saklanır ve bildirilir.
        d = [*a, *b[:4], 4210, 5333, 61_250, 7480, 81_999, "yok", "yok"]
        h = self.hazirla(self.csv(("Tarih", "Tutar"), [(gun(i), x) for i, x in enumerate(d)]))
        ham = self.hesapla(h)
        self.assertEqual((h["taslak"]["tablolar"][0]["sutunlar"][1]["kisisel"], ham["maske"]["T1:2"][:3]), (False, [1, 2, 3]))
        self.assertIn("okunmadı", json.dumps(ham["veri"], ensure_ascii=False))

    def test_istisna_yalniz_listedeki_basliklarda(self):
        """Aynı rastlantı sütunu listedeki başlıkta sorulur, başka her başlıkta 0.6.10'daki gibi sorulmadan kapanır."""
        d = [55_628_229, 217_571_709, 32_012_859, 14_187_341, 80_666_540, 49_207_062, 5_887_903, 17_371_883, 98_465_126, 395_158_455, 310_804_083, 48_809_849, 69_056_856, 25_232_344, 45_563_232]
        sorulan = "Tutar|Ek tutar|Fatura tutarı|Maaş|Yıllık gider|Değer|Miktar|Tüketim|Yol|Mesafe|Ölçüm|Referans|Açıklama|Tutar (TL)|Yol (km)|Tüketim (kWh)|Ek tutar (TL)|Yıllık gider (bin TL)|Ölçüm (kg)".split("|")
        kapanan = ("Şahıs|Yetkili|Alıcı|Müşteki|Şüpheli|Bilirkişi|Satıcı|Ödeyen|Sigortalı|Mükellef|Hastalar|Vatandaş|Sicil|Net maaş|Toplam tutar|Fiyat|Bakiye|Kod|No"
                   "|Tutar (kişi)|Tutar (USD)|Yetkili (TL)|Tutar Yetkili|Tutarı|Fatura|Fatura (TL)|Gider (TL)|Hastane gideri (TL)|İşçilik (TL)|Abonelik (TL)|Hak sahibi|Araç sürücüsü"
                   "|TUTAR|FATURA TUTARI|YILLIK GİDER|ŞAHIS|Tutar(TL)|Tutar (TL) (TL)").split("|")  # Kod ve No: ürün bu sütunları sormadığı için eski kural işler.
        for baslik in sorulan + kapanan:
            with self.subTest(baslik=baslik):
                h = self.hazirla(self.csv(("Tarih", baslik), [(gun(i), x) for i, x in enumerate(d)]))
                k = h["taslak"]["tablolar"][0]["sutunlar"][1]
                self.assertEqual((k["kisisel"], k["supheli"] > 0), (baslik in kapanan, baslik in sorulan))

    def test_bos_isareti_istisnayi_kaldirir(self):
        """Hücre gerçekten boşsa sütun sorulur, "-" veya "bilinmiyor" yazıyorsa 0.6.10'daki gibi kapanır. CSV ve Excel aynıdır, okunan değerler değişmez."""
        d = [55_628_229, 217_571_709, 32_012_859, 14_187_341, 80_666_540, 49_207_062, 5_887_903, 17_371_883, 98_465_126, 395_158_455, 310_804_083, 48_809_849, 69_056_856, 25_232_344, 45_563_232]
        for bos, sorulur in ((None, True), ("", True), ("-", False), ("?", False), ("bilinmiyor", False)):
            satir = [(gun(i), x) for i, x in enumerate([*d, bos])]
            for yol in (self.csv(("Tarih", "Tutar"), satir), str(v.xlsx(self.k / "a.xlsx", {"S": [("Tarih", "Tutar"), *satir]}, ortak=True))):
                with self.subTest(bos=bos, tur=str(yol)[-4:]):
                    k = self.hazirla(yol)["taslak"]["tablolar"][0]["sutunlar"][1]
                    self.assertEqual((k["kisisel"], k["supheli"] > 0), (not sorulur, sorulur))

    def test_rastlanti_istisnasinin_sinirlari(self):
        """Her şartın iki yanı: sınırda sütun sorulur, bir adım ötede eski kural geçerlidir."""
        a, b = [2_694_153, 48_344_142, 55_436_809], [11_172_619, 82_202_331, 1_058_025, 6_121_700]  # Üçü tutar, dördü sınanır ama tutmaz.
        kisa, taban = [14_260, 9400, 33_750, 71_300, 1250, 980, 7480], [*a, *b, 1250]
        for d in ([*a, *b], taban, [*a, *b, *kisa], [str(x) for x in taban], [f"{x:,}".replace(",", ".") for x in taban], [float(x) for x in taban], [*a, *b, *b],  # 7 ve 14 dolu hücre, yedi ayrı hane.
                  [*taban, 376_315_707], [*taban, "82202331,15"], [*taban, "1250,5"], [*taban, "0,50"], [*taban, 1250.75], [*a, *b[:3], 1_200_000]):
            with self.subTest(sorulur=d):
                self.assertTrue(self.sorulur("Tutar (TL)", d))
        for ad, d in dict(yarisi=[*a, *b[:3]], sinananin_yarisi=[*a, *b[:3], 1250, 980], tek_haneli=[*a, *b[:3], 1_000_000], alti_hane=[*a, *b[:3], 105_803], on_hane=[*taban, 1_234_567_890], dokuz_hane_kurus=[*taban, "822023311,5"],
                          uc_ondalik=[*taban, "1250,755"], kayan=[*taban, 123456789.0000004], kayan_kurus=[*taban, 12345678.12000004], excel_uc_ondalik=[*taban, 1250.755], eksi=[*taban, -1250], bastan_sifir=[*taban, "01250"], cift_sifir=[*taban, "00,50"], birim=[*taban, "1250 TL"], metin=[*taban, "yok"],
                          noktali=[*taban, "1250.5"], yinelenen=[*taban, *b, a[0], 71_300], yinelenen_yazim=[*map(str, taban), "2.694.153", *kisa[:2]], yinelenen_kurus=[*map(str, taban), "2694153,00", *kisa[:2]],
                          sorulmayan=[*taban, "26941,53", "7310255", 71_300], acik=[*taban, onay_vaka.ACIK[0][0]]).items():
            with self.subTest(eski=ad):
                self.assertFalse(self.sorulur("Tutar (TL)", d))
        self.assertFalse(self.sorulur("Kod", taban))  # Kod sayılan sütun sorulmaz, istisna geri alınır.
        self.assertFalse(self.sorulur("Telefon", taban))
        self.assertTrue(self.sorulur("Tutar (TL)", [*a, *b, *kisa, 505]))  # On beşte üç, beşte birden çok değildir: eski kural da sorar.
        # Altı tutan: on sekiz ayrı hanede olasılık milyonda 0,96, on dokuzunda 1,37.
        alti, dolgu = [], [x for x in range(7_310_201, 7_310_400) if not onay_vaka.olabilir(x)]
        for x in range(2_694_153, 9_999_999):
            if x % 10 and profil.tckn_mi(f"{x}0000"):
                alti.append(x)
            if len(alti) == 6:
                break
        self.assertEqual([self.sorulur("Tutar (TL)", [*alti, *dolgu[:n - 6]], range(6)) for n in (18, 19)], [False, True])

    def test_uzun_yazilmis_kimlikler_sorulmadan_kapanir(self):
        """Tutarların arasında dokuz hane ve küsuratla yazılmış TCKN'ler beşte birden çoksa hiçbir yanıt onları açmaz. Bütün hücreleri tutan kısa sütun da kapalıdır."""
        h = self.hazirla(self.csv(("Tarih", "Tutar (TL)"), [(gun(i), f"{x // 100},{x % 100 // 10}" if i % 3 == 0 else tr(2500.25 + i)) for i, x in enumerate(onay_vaka.SIFIR[0][:24])]))
        self.assertEqual((h["taslak"]["tablolar"][0]["sutunlar"][1]["supheli"], self.ozet(self.hesapla(h), "T1:2")["dolu"]), (0, 16))
        h = self.hazirla(self.csv(("Tarih", "Tutar (TL)"), [(gun(i), x // 100) for i, x in enumerate(onay_vaka.CIFT[0])]))
        self.assertTrue(h["taslak"]["tablolar"][0]["sutunlar"][1]["kisisel"])
        # Sütunda tek açık TCKN varsa sonu sıfır olanlar, kısa yazılmış olsa da rastlantı sayılmaz.
        d = [onay_vaka.yaz(x, 3) for x in (onay_vaka.ACIK[0][0], *onay_vaka.SIFIR[0][:12])]
        h = self.hazirla(self.csv(("Tarih", "No"), [(gun(i), x) for i, x in enumerate(d)]))
        self.assertTrue(h["taslak"]["tablolar"][0]["sutunlar"][1]["kisisel"])

    def test_tutarlarin_arasindaki_kimlikler_acilamaz(self):
        """30 hücrenin 12'si, sıfırları düşmüş ve bine bölünmüş ayrı TCKN. Bu kadarı rastlantı değildir: sorulmadan ayrılır, "gercek" sunulmaz, hesapta yalnız tutarlar kalır."""
        for d in (onay_vaka.SIFIR[0], onay_vaka.CIFT[1]):
            for baslik in ("No", "Tutar (TL)"):
                with self.subTest(baslik=baslik):
                    v = [d[i] / 1000 if i % 5 < 2 else 2500.25 + i for i in range(30)]
                    h = self.hazirla(self.csv(("Tarih", baslik), [(gun(i), f"{x:.2f}".rstrip("0").rstrip(".").replace(".", ",")) for i, x in enumerate(v)]))
                    s = h["taslak"]["tablolar"][0]["sutunlar"][1]
                    self.assertTrue(s["kisisel"] or "gercek" not in s["secenekler"], s["secenekler"])
                    o = self.ozet(self.hesapla(h), "T1:2")
                    self.assertTrue(o["kapali"] or (o["dolu"], o["haric"], o["en_buyuk"]) == (18, 12, 2529.25), o)
        # Sınanan ayrı hanelerin yarısı veya çoğu tutuyorsa rastlantı sayılmaz. Yinelenen numara bir kez sayılır.
        k, tutar = [str(x // 1000) + "," + str(x % 1000).rstrip("0") for x in onay_vaka.SIFIR[0]], [str(x) for x in (82_202_331, 11_172_619, 1_058_025, 6_121_700, 7_310_255)]
        for d, sorulur in (([*k[:4], *tutar], True), ([*k[:4], *tutar[:4], "980"], False), ([*k[:4], *tutar[:2]], False), (k[:3], False), ([*k[:3], *k[:3]], False), ([*k[:4], *map(str, range(1_000_001, 1_000_061))], True)):
            with self.subTest(d=d[:12]):
                self.assertEqual(self.sorulur("Tutar (TL)", d, range(min(4, len(set(d))))), sorulur)
        # Denetimi tutması mümkün olmayan yuvarlak ve çok uzun değerler numaraları soruya düşüremez.
        d = [10_000_045, 10_000_144, 10_000_243, 10_000_342, 1_000_000, 2_000_000]
        for baslik in ("No", "Tutar (TL)"):
            for ek in ((), ("123.456.789.012,34",)):
                s = self.hazirla(self.csv(("Tarih", baslik), [(gun(i), x) for i, x in enumerate([*d, *ek])]))["taslak"]["tablolar"][0]["sutunlar"][1]
                self.assertTrue(s["kisisel"] or "gercek" not in s["secenekler"], s["secenekler"])

    def test_tek_uzun_yazilmis_kimlik_eski_kurali_geri_getirir(self):
        """14 satırda rastlantıyla tutan iki tutarın yanında tek bir uzun yazılmış TCKN varsa üçü de numara sayılır, "gercek" sunulmaz. Uzun hücrenin yerinde tutar varsa, üçüncüsü de tutsa bile, sütun sorulur ve açılabilir."""
        tutar = [14_260, 2_694_153, 48_344_142, 674_990, 202_176, 11_172_619, 82_202_331, 1_058_025, 500_140, 71_300, 9_400, 33_750, 6_121_700]
        uzun = onay_vaka.SIFIR[0][0] // 10 / 10  # Dokuz hane ve bir ondalık. Sondaki sıfırı düşmüş, yüze bölünmüş.
        for son, acilir in ((uzun, False), (55_436_809, True), (250_140.5, True)):
            h = self.hazirla(self.csv(("Tarih", "Tutar (TL)"), [(gun(i), str(x).replace(".", ",")) for i, x in enumerate([*tutar, son])]))
            s = h["taslak"]["tablolar"][0]["sutunlar"][1]
            with self.subTest(son=son):
                self.assertEqual((s["supheli"] > 0 and not s["kisisel"] and "gercek" in s["secenekler"]), acilir, s)
                if acilir:
                    o = self.ozet(self.hesapla(h, "gercek"), "T1:2")
                    self.assertEqual((o["dolu"], round(o["toplam"], 2)), (14, float(sum(tutar) + son)))

    def test_olmayan_alan_kodu_sessizce_atlanmaz(self):
        """218.830,28 telefon kalıbına uyar, ama 0218 diye bir alan kodu yok. Öbür tutarlar çok küçük veya hepsi kuruşsuzken de okunur."""
        for d in ([71.33, 141.22, 51.34, 271.53, 87.83, 81.66, 29.37, 112.25, 95.4, 218_830.28], [1000.0 + 250 * i for i in range(20)] + [218_830.28]):
            h = self.hazirla(self.csv(("Tarih", "Tüketim (kWh)"), [(gun(i), tr(x)) for i, x in enumerate(d)]))
            o = self.ozet(self.hesapla(h, "gercek"), "T1:2")
            self.assertEqual((o["dolu"], o["haric"], round(o["toplam"], 2)), (len(d), 0, round(sum(d), 2)))

    def test_sure_dakikadir_ve_yinelenen_satir_ozette_kalir(self):
        satir = [(f"K-{i}", gun(i), 1 + i % 4) for i in range(30)]
        ham = self.hesapla(self.hazirla(self.csv(("Kayıt No", "Tarih", "İşlem süresi (saat)"), [*satir, satir[7]])))
        o = self.ozet(ham, "T1:3")
        self.assertEqual((o["tur"], o["satir"], o["dolu"], o["toplam"]), ("sure", 31, 31, 60.0 * sum(x[2] for x in [*satir, satir[7]])))


class Kararli(Ortak):
    B = ("Tarih", "Tutar (TL)", "Puan")

    def satir(self, r, n=45):
        s = [[a, KAYMIS if r.random() < .03 else b, str(r.randint(1, 60))] for a, b in yuk(n)]
        s += [list(r.choice(s)) for _ in range(r.randint(0, 4))]
        if r.random() < .3:
            s.append(["", KAYMIS, ""])  # Yalnız şüpheli hücresi dolu satır.
        return s

    def test_haric_bos_ile_ayni_ve_not_ayri(self):
        notlu = 0
        for i in range(60):
            with self.subTest(tohum=i):
                s = self.satir(random.Random(i))
                a = self.hesapla(self.hazirla(self.csv(self.B, s)))
                for yer, nolar in a["maske"].items():
                    for no in nolar:
                        s[no - 1][int(yer.split(":")[1]) - 1] = ""
                b = self.hesapla(self.hazirla(self.csv(self.B, s)))
                self.assertEqual(b["maske"], {})
                self.ayni(a, b)
                kayit = [r for ad in ("deneyler", "hazirlik", "cekimser") for r in a[ad]]
                notlu += any("hariç" in x for r in kayit for x in r.get("karar_notlari", []))
                self.assertNotIn("hariç", json.dumps([[r.get("neden"), r.get("guvenme")] for r in kayit], ensure_ascii=False))
                self.assertFalse([r for ad in ("deneyler", "hazirlik", "cekimser") for r in b[ad] if "karar_notlari" in r])
        self.assertGreater(notlu, 10)

    def test_satir_sirasi(self):
        for i in range(40):
            with self.subTest(tohum=i):
                s = self.satir(random.Random(i))
                a = self.hesapla(self.hazirla(self.csv(self.B, s)))
                random.Random(i).shuffle(s)
                b = self.hesapla(self.hazirla(self.csv(self.B, s)))
                self.ayni(a, b)
                self.assertEqual(a["icerik_ozeti"], b["icerik_ozeti"])

    def test_kapatilan_sutun_obur_ozetleri_degistirmez(self):
        s = [*self.satir(random.Random(1)), ["", KAYMIS, ""]]
        h = self.hazirla(self.csv(self.B, s))
        self.assertGreater(h["taslak"]["tablolar"][0]["sutunlar"][1]["supheli"], 0)
        a = self.hesapla(h)
        b = self.hesapla(h, "kullanma")
        self.assertEqual([o for o in a["ozetler"] if o["yer"] != "T1:2"], [o for o in b["ozetler"] if o["yer"] != "T1:2"])
        self.assertTrue(self.ozet(b, "T1:2")["kapali"])
        self.assertNotIn("Tutar", json.dumps([b[x] for x in KIYAS], ensure_ascii=False))
        self.assertEqual(b["kararlariniz"][0]["hucre"], f"{len(s)} hücre")
        self.ayni(a, self.hesapla(h))  # Aynı hazırlık yeniden kullanılabilir.

    def test_gunluk_toplam_satir_sirasindan_bagimsiz(self):
        """Günde on kuruşlu kayıt. Düz toplama bu tohumlarda ters sırada başka yuvarlanan sonuç verir."""
        for tohum in (30, 72, 92, 218):
            r = random.Random(tohum)
            s = [(gun(i % 16), f"{r.randint(1, 300) * (3 if i % 16 % 7 == 1 else 1) / 10:.1f}".replace(".", ",")) for i in range(160)]
            with self.subTest(tohum=tohum):
                self.ayni(*(self.hesapla(self.hazirla(self.csv(self.B[:2], x))) for x in (s, s[::-1])))

    def test_gercek_yaniti(self):
        ham = self.hesapla(self.hazirla(self.csv(("Tarih", "Tutar (TL)"), yuk(supheli=(5,)))), "gercek")
        self.assertEqual((ham["maske"], ham["onay_bekleyen"], self.ozet(ham, "T1:2")["dolu"]), ({}, [], 50))
        self.assertEqual(self.ozet(ham, "T1:2")["en_buyuk"], 55511122.33)
        kayit = [r for ad in ("deneyler", "hazirlik", "cekimser") for r in ham[ad]]
        self.assertTrue(any("sizin beyanınızdır" in x for r in kayit for x in r.get("karar_notlari", [])))
        self.assertNotIn("beyan", json.dumps([[r.get("neden"), r.get("guvenme")] for r in kayit], ensure_ascii=False))

    def test_maskeden_sonra_ayni_olan_tablo(self):
        s, c = yuk(supheli=(5,)), yuk(bos=(5,))
        h = self.hazirla(self.csv(self.B[:2], s), self.csv(self.B[:2], c, "b.csv"))
        self.assertEqual(len(h["taslak"]["tablolar"]), 2)
        ham = self.hesapla(h)
        self.assertEqual(([x["tablo"] for x in ham["veri"]], len(ham["okunmayan"])), (["T1"], 1))


class Yapisal(Ortak):
    def test_kapinin_alanlari(self):
        ham = firsat.hesapla(firsat.hazirla(["--ornek"]))
        for r in ham.yapisal["deneyler"]:
            with self.subTest(aile=r["aile"]):
                self.assertLessEqual({"aile", "tablo", "sutunlar", "duzey", "etki", "kosullar", "ilk", "ikinci", "olcu_sutunlari"}, r.keys())
                self.assertTrue(all(x.startswith(r["tablo"] + ":") for x in r["sutunlar"]) and set(r["olcu_sutunlari"]) <= set(r["sutunlar"]))
                self.assertIsInstance(r["etki"], float)
                self.assertTrue(all(isinstance(k["gecti"], bool) and k["kod"] for k in r["kosullar"]))
        self.assertEqual({r["aile"]: r["olcu_sutunlari"] for r in ham.yapisal["deneyler"]}, {"akis": [], "stok": ["T2:3", "T2:4", "T2:5"]})
        self.assertFalse({"sutunlar", "olcu_sutunlari", "ilk", "ikinci", "aile", "karar_notlari"} & {k for r in ham["deneyler"] for k in r})
        json.dumps(ham)  # Yerel kayıt olarak yazılabilir, iç alan kayda girmez.
        self.assertNotIn("yapisal", ham)


if __name__ == "__main__":
    unittest.main()

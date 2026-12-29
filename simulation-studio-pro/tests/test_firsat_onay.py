"""Belirsiz sütunda kullanıcı doğrulaması ve onu gerektiren iki bulgu.

Koruma: numaralar başka sahte numaralarla değişince ekran, kesif.json ve kesif.md harfi harfine aynı kalır, hiçbir çıktı normalize edilmez.
Karar: yalnız onay penceresinin yanıtı, aynı veride ve aynı süreçte. Kararı verilmeyen şüpheli sütunda komut durur. Pencerenin yerine geçen işlev gizlilik_vaka.yanitla'dır, gerisi gerçek yoldur. İletiler numara yazmaz.
"""
import copy
from dataclasses import replace
from datetime import timedelta
import hashlib
import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # Dosya yoluyla çağrılınca da yardımcılar bulunur.
import firsat_vaka as v
import gizlilik_vaka as g
import firsat
import ic
import lab
import onay
import onay_vaka as o
import pencere
import profil
import tablo
from test_firsat_gizlilik import Ortak

B = "Tutar (TL)"
GERCEK = [round(55_511_122 + 1_009 * i + (i % 97 + 1) / 100, 2) for i in range(40)]  # Haneleri telefona benzeyen gerçek kuruşlu tutarlar.
NUMARA = {str(x) for q in (o.SIFIR, o.CIFT, o.CEP, o.CEP_SIFIR, o.ACIK) for d in q for x in d}
UC, IKISI = ["haric", "gercek", "kullanma"], ["haric", "kullanma"]  # Pencerede sunulan yanıtlar. Açık numara varsa "gercek" yoktur.
EKSIK, GECERSIZ, SECENEK = "SSP-ONAY-EKSIK", "SSP-ONAY-GECERSIZ", "SSP-ONAY-SECENEK"
# Gerçek komut satırı, pencere yerine verilen kararlarla. Kanca yalnız buradadır, üründe karşılığı yoktur.
SURUCU = """import json, runpy, sys
betik, kararlar = sys.argv[1], json.loads(sys.argv[2])
sys.path.insert(0, betik)
import onay, pencere
def sor(taslak, sure=900):
    y = onay.ilk_durum(taslak)
    y["supheli"].update(kararlar)
    return y
pencere.sor = sor
sys.argv = [betik + "/lab.py", *sys.argv[3:]]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


class Onayli(Ortak):
    def dosya(self, hucreler, baslik=B):
        bas, satir = o.tablo(baslik, hucreler)
        return (self.xlsx if any(isinstance(h, (int, float)) for h in hucreler) else self.csv)(bas, satir)

    def sor(self, *dosyalar, ek=()):
        """Pencere açılır, karar verilmeden onaylanır: komut durur ve hiçbir şey yazmaz. Döner: karar bekleyen sütunlar ve sunulan yanıtlar."""
        s = self.ret(dosyalar, g.yanitla(), EKSIK, "kararsız onay", ek=ek)
        self.taslak = s.taslak
        self.assertEqual((s.onay_ekrani, pencere.bekleyen(s.taslak, onay.ilk_durum(s.taslak)) != []), (1, True))
        return self.supheli()

    def yanitla(self, dosyalar, *kararlar, ek=()):
        return self.kos(*dosyalar, ek=ek, sor=g.yanitla(*kararlar))

    def ret(self, dosyalar, sor, kod, ad, ek=()):
        """Komut durur, çıktı klasörü açılmaz, hesap dönmez, neden Türkçe yazar, numara yazmaz."""
        hedef = self.yer()
        s, yazilan = g.cagir(hedef, *dosyalar, ek=ek, sor=sor)
        self.assertEqual((s.kod, s.hata_kodu, s.ekran, s.yapi, s.hesap is None, s.dosyalar, hedef.exists()), (2, kod, "", None, True, [], False), f"{ad}: komut durmadı")
        self.assertIn(onay.ILETI[kod], s.hata, ad)
        self.numarasiz(yazilan, ad)
        return s

    def bekler(self, yol, b, ad, ek=(), yanitlar=None):
        """Sütun karar bekler. Kapatılınca koşu sonuç üretir ama sütunun tek değeri bile hiçbir hesaba ve çıkışa girmez. Döner: kapalı koşunun kaydı ve çıktısı."""
        sunulan = self.sor(yol, ek=ek)
        self.assertEqual(list(sunulan), ["T1:2"], ad)
        self.assertIn(sunulan["T1:2"], [yanitlar] if yanitlar else [UC, IKISI], ad)
        tam, yazilan = self.yanitla([yol], "T1:2=kullanma", ek=ek)
        self.assertIn("KİŞİSEL OLABİLİR", self.satir(tam, b), ad)
        self.assertIn("sütunu siz gizlediniz", self.satir(tam, b), ad)
        self.esit([c for c in g.cikislar(tam, yazilan, (b,), ()) if c != "hazırlık veya çekimser"], [], f"{ad}, {b}: sütun bir hesaba girdi")
        self.cikista_kapali(yazilan, (b,), ad, "kapali")
        self.numarasiz(yazilan, ad)
        return tam, yazilan

    def numarasiz(self, yazilan, ad):
        """Numaranın kendisi veya sondaki sıfırları düşmüş hâli hiçbir çıktıda yok."""
        metin = "\n".join(map(g.duz, yazilan.values()))
        self.assertFalse(any(n.rstrip("0") in metin for n in NUMARA), f"{ad}: ham numara")

    def satir(self, tam, baslik=B, tablo=0):
        return next(s for s in tam["veri"][tablo]["sutunlar"] if s.startswith(baslik + ":"))

    def ayni_hesap(self, tam, bos, ad):
        """Hariç tutulan hücre baştan boşmuş gibidir: hesabın bütünü aynıdır. Yalnız "kaç hücre hariç" notu atlanır."""
        notsuz = lambda t: {a: [{k: x for k, x in r.items() if k != "karar_notlari"} for r in t[a]] for a in ("deneyler", "hazirlik", "cekimser")}
        for a in ("oncelik_durumu", "oncelik_nedeni", "baglantilar", "soru"):
            self.esit(tam[a], bos[a], f"{ad}: {a}")
        self.esit(notsuz(tam), notsuz(bos), f"{ad}: deneyler")
        self.esit(*([dict(x, haric=0) for x in t["ozetler"]] for t in (tam, bos)), f"{ad}: özetler")


class A1Bulgular(Onayli):
    """Ret kaydındaki beş örnek ve eşdeğerleri."""
    def aile(self, *baslangic):
        secilen = [ad for ad in o.VAKA if ad.startswith(baslangic)]
        self.assertTrue(secilen)
        for ad in secilen:
            basliklar, hucre, beklenen, yerler = o.VAKA[ad]
            for b in basliklar:
                with self.subTest(ornek=ad, baslik=b):
                    yol = [self.dosya(hucre(d), b) for d in (0, 1)]
                    if beklenen == o.ONAY:
                        (_, a), (_, z) = (self.bekler(y, b, ad) for y in yol)
                        self.esit(a, z, f"{ad}, {b}: çıktı numaraya bağlı")
                        (tam, a), (_, z) = (self.yanitla([y], "T1:2=haric") for y in yol)
                        self.esit(a, z, f"{ad}, {b}: hariç tutulunca çıktı numaraya bağlı")
                        self.numarasiz(a, ad)
                        haric = {i - 1 for i in tam["maske"]["T1:2"]}
                        # Numaralı her satır hariçtir. Başka hücre ancak bağımsız ölçüte göre kendisi de numara olabiliyorsa hariç kalır.
                        self.assertFalse(yerler - haric, f"{ad}: numaralı hücre hesapta kaldı")
                        self.assertTrue(all(o.olabilir(hucre(0)[i]) for i in haric - yerler), f"{ad}: olağan tutar hariç tutuldu")
                        self.assertIn(f"dolu {30 - len(haric)}/30", self.satir(tam, b), ad)
                        self.assertEqual([(s["haric"], s["dolu"]) for s in self.cikan(a, b)], [(len(haric), 30 - len(haric))], ad)
                        continue
                    (tam, a), (_, z) = map(self.kos, yol)  # Karar istenmez: istenseydi kararsız koşu dururdu.
                    self.assertFalse(self.supheli(), ad)
                    self.esit(a, z, f"{ad}, {b}: çıktı numaraya bağlı")
                    self.numarasiz(a, ad)
                    s = self.satir(tam, b)
                    if beklenen == o.HUCRE:
                        self.assertIn("dolu " + str(30 - len(yerler)) if "okunamayan" not in s else "1 okunamayan", s, ad)
                        self.assertEqual([s.get("haric", 0) + s.get("bozuk", 0) for s in self.cikan(a, b)], [len(yerler)], ad)
                        continue
                    self.assertIn("KİŞİSEL OLABİLİR", s, ad)
                    self.esit([c for c in g.cikislar(tam, a, (b,), ()) if c != "hazırlık veya çekimser"], [], f"{ad}, {b}: sütun bir hesaba girdi")
                    self.cikista_kapali(a, (b,), ad)

    def test_tek_kaymis_kimlik(self):
        self.aile("1a")

    def test_acik_ve_kaymis_kimlik(self):
        self.aile("1b")

    def test_butun_sutun_kaymis(self):
        self.aile("1c")

    def test_acik_cepler_esigi_yukseltemez(self):
        self.aile("2a")

    def test_acik_ve_supheli_cogunluk(self):
        self.aile("2b")

    def test_karisik_telefon_ve_kimlik(self):
        self.aile("karışık")

    def test_sira_yinelenme_ve_rol_korumayi_acmaz(self):
        """Satır sırası, yinelenen numara, --rol ve başlık değişince de sütun bekler ve çıktı numaraya bağlı değildir."""
        bir = lambda d: [o.yaz(o.SIFIR[d][i % 3], 2) if i in (4, 11, 17) else o.tr(o.tutar(i)) for i in range(30)]
        for ad, diz, b, ek in (("ters sıra", lambda h: h[::-1], B, ()), ("aynı numara üç kez", lambda h: [h[4] if i in (11, 17) else x for i, x in enumerate(h)], B, ()), ("rol", lambda h: h, "Değer", ("--rol", "T1:2=miktar")), ("ondalık seçimi", lambda h: h, B, ("--ondalik", "T1:2=virgul"))):
            with self.subTest(ad):
                yol = [self.dosya(diz(bir(d)), b) for d in (0, 1)]
                (_, a), (_, z) = (self.bekler(y, b, ad, ek=ek) for y in yol)
                self.esit(a, z, f"{ad}: çıktı numaraya bağlı")
                (tam, a), (_, z) = (self.yanitla([y], "T1:2=haric", ek=ek) for y in yol)
                self.esit(a, z, f"{ad}: hariç tutulunca çıktı numaraya bağlı")
                self.assertIn("dolu 27/30", self.satir(tam, b), ad)


class A2Bekleme(Onayli):
    """Karar yokken hesap başlamaz. Soru tek pencerededir ve anlaşılırdır, etkilenmeyen sütun ve dosya sorulmaz."""
    def test_soru_ve_kayit(self):
        """Pencereye gelen soru: yeri, başlığı, kaç hücrede olduğu ve üç yanıtı. Ekrana ve dosyaya başlık da soru da yazılmaz."""
        d = self.dosya([o.yazbin(o.SIFIR[0][3], 2) if i == 17 else o.tr(o.tutar(i)) for i in range(30)])
        self.assertEqual(self.sor(d), {"T1:2": UC})
        t, k = self.taslak["tablolar"][0], self.sutunlar()[1]
        self.assertEqual((k["yer"], t["ad"], t["dosya"], k["baslik"], k["tur"], k["birim"]), ("T1:2", "T1", 1, B, "sayi", "TL"))
        self.assertEqual((k["dolu"], k["supheli"], k["kisisel"]), (30, 1, False))
        self.assertEqual(self.taslak["izler"], [hashlib.sha256(d.read_bytes()).hexdigest()])
        self.assertEqual(onay.ilk_durum(self.taslak)["supheli"], {})  # Hiçbir yanıt önceden seçili gelmez.
        for karar, tur, not_ in (("haric", "sayi", "yalnız şüpheli hücreler hariç tutuldu (1 hücre)"), ("gercek", "sayi", "şüpheli hücrelerin gerçek miktar olduğu doğrulandı (1 hücre)"), ("kullanma", "kapali", "sütun kapatıldı (30 hücre)")):
            tam, yazilan = self.yanitla([d], f"T1:2={karar}")
            ekran = json.loads(yazilan["ekran"])
            self.assertEqual(([x["tur"] for x in self.cikan(yazilan, B)], [(x["yer"], x["karar"]) for x in ekran["kararlar"]]), ([tur], [("T1:2", karar)]))
            self.assertIn(f"## Uygulanan kararlarınız\n\n- T1:2: {not_}.", yazilan["kesif.md"])
            self.assertNotIn("soru", ekran)  # İkinci soru yoktur.
            self.assertFalse(any(B in x or "Puan" in x for x in yazilan.values()), "başlık yazıldı")
            self.assertIn("ortanca", self.satir(tam, "Puan"))  # Yanındaki sütun okunur.
            self.assertIn("ortanca", self.cikan(yazilan, "Puan")[0])
        self.assertIn("yanlı olabilir", json.dumps(self.yanitla([d], "T1:2=haric")[0], ensure_ascii=False))

    def test_oteki_dosya_etkilenmez(self):
        """Temiz tablonun deneyi, yanındaki dosyada karar beklenen sütun kapatılınca da hariç tutulunca da aynıdır."""
        temiz = self.csv(("Tarih", "Sipariş miktarı"), [(o.gun(i), 40 + 90 * (i % 7 == 4) + i % 5) for i in range(60)])
        bekleyen = self.dosya([o.excel(o.SIFIR[0][3], 2) if i == 17 else o.tutar(i) for i in range(30)])
        tek, tek_yazilan = self.kos(temiz)
        self.assertTrue(tek["deneyler"])
        self.assertFalse(self.supheli())
        self.assertEqual(list(self.sor(temiz, bekleyen)), ["T2:2"])
        ayni = lambda t: [{a: b for a, b in r.items() if a != "no"} for r in t["deneyler"] if any("T1" in x for x in r["kaynak"])]
        for karar in IKISI:
            iki, yazilan = self.yanitla([temiz, bekleyen], f"T2:2={karar}")
            self.assertEqual(ayni(tek), ayni(iki), karar)
            self.assertEqual(json.loads(tek_yazilan["kesif.json"])["veri"][0], json.loads(yazilan["kesif.json"])["veri"][0], karar)

    def test_bag_iliski_ve_yinelenen_satir(self):
        """Kapatılan sütun bağ anahtarı olmaz, ilişkiye girmez. Yinelenen satır sayısı şüpheli hücrenin değerine bağlı değildir. Hariç tutulunca da çıktı numaraya bağlı değildir. Karar beklenirken satır silinmez."""
        for ayni in (False, True):
            for karar in IKISI:
                cikti = []
                for d in (0, 1):
                    h = [o.excel(o.SIFIR[d][3 if ayni or i == 5 else 4], 2) if i in (5, 6) else o.tutar(i) for i in range(30)]
                    satir = [(o.gun(0) if i in (5, 6) else o.gun(i), x, 5 if i in (5, 6) else i) for i, x in enumerate(h)]
                    a, z = self.xlsx(("Tarih", B, "Puan"), satir), self.xlsx((B, "Değer"), [(x, 3 * i) for i, x in enumerate(h)])
                    self.assertEqual(list(self.sor(a, z)), ["T1:2", "T2:1"])
                    p = profil.cikar(tablo.oku([str(a)])[0][0], {})
                    self.assertTrue(any("1/30 satır başka bir satırla karar bekleyen" in x and "silinmedi" in x for x in p.sorunlar), ayni)
                    cikti.append(self.yanitla([a, z], f"T1:2={karar}", f"T2:1={karar}"))
                    self.numarasiz(cikti[-1][1], karar)
                tam = cikti[0][0]
                self.esit(cikti[0][1], cikti[1][1], f"{karar}: çıktı numaraya bağlı")
                self.assertFalse(tam["baglantilar"])
                if karar == "kullanma":
                    self.assertFalse(any(f"“{B}”" in x for r in tam["deneyler"] + tam["cekimser"] for x in r["kaynak"]))
                    self.cikista_kapali(cikti[0][1], (B,), karar, "kapali")
                self.assertTrue(any("1/30 satır başka bir satırla kişisel olabilecek hücreler dışında aynı." in x for x in tam["veri"][0]["sorunlar"]), (ayni, karar))
                self.assertTrue(any("Birbirinin aynı satırlar var." in x for x in json.loads(cikti[0][1]["kesif.json"])["veri"][0]["sorunlar"]), (ayni, karar))

    def test_onceki_kesifle_kiyas(self):
        d = [self.dosya([o.yaz(o.SIFIR[s][3], 3) if i == 17 else o.tr(o.tutar(i)) for i in range(30)]) for s in (0, 1)]
        for karar in IKISI:
            hedef = self.yer()
            self.assertEqual(g.kos(hedef, d[0], sor=g.yanitla(f"T1:2={karar}"))[0], 0)
            _, yazilan = self.yanitla([d[1]], f"T1:2={karar}", ek=("--onceki", str(hedef)))
            self.assertEqual(json.loads(yazilan["ekran"])["degisim"], ["Değişen yok, içerik özeti aynı."])
            self.numarasiz(yazilan, "kıyas")


class B1Karar(Onayli):
    """Üç seçenek, uçtan uca."""
    def tek_kimlik(self, d=0):
        return [o.yazbin(o.SIFIR[d][3], 2) if i == 17 else o.tr(o.tutar(i)) for i in range(30)]

    def test_a_yalniz_supheliler_haric(self):
        """Kalan 29 hücre okunur. Sonuç, o hücre boş bırakılmış gibidir ve numaraya bağlı değildir."""
        cikti = []
        for d in (0, 1):
            yol = self.dosya(self.tek_kimlik(d))
            self.assertEqual(self.sor(yol), {"T1:2": UC})
            cikti.append(self.yanitla([yol], "T1:2=haric"))
        (tam, yazilan), (_, z) = cikti
        self.esit(yazilan, z, "A sonrası çıktı numaraya bağlı")
        self.numarasiz(yazilan, "A")
        s = self.satir(tam)
        self.assertIn("sayı, TL; dolu 29/30; ortanca", s)
        self.assertIn("1 hücre hariç, şüphelileri siz çıkardınız. Kalanlar bütün sütunu temsil etmeyebilir", s)
        self.assertEqual(tam["kararlariniz"], [dict(yer="T1:2", baslik=B, karar="yalnız şüpheli hücreler hariç tutuldu", hucre="1 hücre")])
        self.assertIn("## Uygulanan kararlarınız", yazilan["kesif.md"])
        self.assertEqual(json.loads(yazilan["ekran"])["kararlar"], [dict(yer="T1:2", karar="haric", hucre=1)])
        self.assertEqual(tam["maske"], {"T1:2": [18]})
        bos, bos_yazilan = self.kos(self.dosya([None if i == 17 else h for i, h in enumerate(self.tek_kimlik())]))
        self.assertEqual(s.split("; 1 hücre")[0], self.satir(bos))
        self.assertEqual([r["deney"] for r in tam["deneyler"]], [r["deney"] for r in bos["deneyler"]])
        self.ayni_hesap(tam, bos, "A")
        self.assertEqual({k: x for k, x in self.haricsiz(yazilan).items() if k != "kararlar"}, {k: x for k, x in self.haricsiz(bos_yazilan).items() if k != "kararlar"})

    def test_b_gercek_miktar(self):
        """Gerçek tutarlar geri gelir ve deneye girer. Tek hücrenin haneleri yine yazılmaz, beyan olduğu söylenir."""
        for hucreler in ([o.tr(x) for x in GERCEK], GERCEK):
            yol = self.dosya(hucreler)
            once, _ = self.bekler(yol, B, "gerçek tutar", yanitlar=UC)
            self.assertFalse(any(f"“{B}”" in x for r in once["deneyler"] for x in r["kaynak"]))
            tam, yazilan = self.yanitla([yol], "T1:2=gercek")
            s = self.satir(tam)
            self.assertIn("sayı, TL; ortanca yaklaşık 55.500.000", s)
            self.assertIn("gerçek miktar olduğunu siz doğruladınız", s)
            self.assertNotIn("okunmadı", s)
            self.assertEqual(self.kolonlar(yol, {"karar": {("T1", 2): "gercek"}})[B].deger, GERCEK)
            self.assertEqual([(x["dolu"], x["en_buyuk"]) for x in tam["ozetler"] if x["yer"] == "T1:2"], [(40, max(GERCEK))])
            self.assertEqual([(x["tur"], x["birim"], x["dolu"], x["ortanca"]) for x in self.cikan(yazilan, B)], [("sayi", "TL", 40, 55_500_000)])
            r = next(r for r in tam["deneyler"] + tam["cekimser"] if any(f"“{B}”" in x for x in r["kaynak"]))
            self.assertTrue(r)
            for ad, metin in yazilan.items():  # Ayırt edilemeyen değer en çok üç anlamlı haneyle yazılır.
                self.assertFalse(self.haneli(metin), f"{ad}: üçten çok anlamlı hane")
            for ad, metin in yazilan.items():  # haneli() beş rakamdan kısa sayıyı atlar, 1.234 burada yakalanır.
                uzun = [x for x in re.findall(r"(?<![\w.,-])\d{1,3}(?:\.\d{3})+(?:,\d+)?(?![\w.])", metin) if len(re.sub(r"\D", "", x).strip("0")) > 3]
                self.assertFalse(uzun, f"{ad}: binlik yazılmış sayıda üçten çok anlamlı hane")

    def test_b_beyani_deneyde_yazar(self):
        d = [x if i % 7 == 4 else x / 1000 for i, x in enumerate(GERCEK * 2)]
        yol = self.csv(("Tarih", B), [(o.gun(i), o.tr(x)) for i, x in enumerate(d)])
        self.assertEqual(self.sor(yol), {"T1:2": UC})
        tam, yazilan = self.yanitla([yol], "T1:2=gercek")
        r = next(r for r in tam["deneyler"] if any(f"“{B}”" in x for x in r["kaynak"]))
        self.assertTrue(any("sizin beyanınızdır" in x for x in r["karar_notlari"]))
        self.assertIn("- T1:2: şüpheli hücrelerin gerçek miktar olduğu doğrulandı", yazilan["kesif.md"])
        self.assertEqual(self.sor(yol), {"T1:2": UC})  # İlk komutun onayı ikincisine geçmez.
        tam, yazilan = self.yanitla([yol], "T1:2=haric")
        bagli = [r for r in tam["deneyler"] + tam["hazirlik"] + tam["cekimser"] if any(f"“{B}”" in x for x in r["kaynak"])]
        self.assertTrue(bagli)
        for r in bagli:  # Deney açılmayıp "yük düz" dense de hariç tutulan hücreler söylenir.
            self.assertIn("sonuç yanlı olabilir", " ".join(r["karar_notlari"]))
        self.assertIn("- T1:2: yalnız şüpheli hücreler hariç tutuldu", yazilan["kesif.md"])

    def test_b_sonrasi_stok_ve_yuk_haneleri(self):
        """Doğrulanan hücrenin haneleri stok açığı, zirve oranı veya ortalamadan da geri bulunamaz: çıktıda en çok üç anlamlı hane."""
        deger, yaz = o.CEP[1][3] / 100, lambda x: f"{x:.2f}".replace(".", ",")
        s, stok, kalan = [round(90_000 * (1 + i * 7 % 11 / 10) + .37, 2) for i in range(40)], [], 0
        for i in range(40):
            giren = round(deger * 1.01, 2) if i == 16 else s[i]
            cikan = deger if i == 17 else round(kalan + giren, 2) if i % 5 == 4 else round(s[i] / 2, 2)
            kalan = round(kalan + giren - cikan, 2)
            stok.append((o.gun(i), yaz(giren), yaz(cikan), yaz(kalan)))
        for baslik, satir in ((("Tarih", B), [(o.gun(i), yaz(deger if i == 17 else x)) for i, x in enumerate(s)]), (("Tarih", "Giren (TL)", "Çıkan (TL)", "Kalan stok (TL)"), stok)):
            yol = self.csv(baslik, satir)
            yerler = list(self.sor(yol))
            self.assertTrue(yerler)
            if len(baslik) == 4:
                self.assertLess(set(yerler) - {"T1:4"}, set(yerler), "stok sütunu sorulmadı")
            tam, yazilan = self.yanitla([yol], *(f"{y}=gercek" for y in yerler))
            if len(baslik) == 4:
                self.assertTrue([r for r in tam["deneyler"] + tam["hazirlik"] + tam["cekimser"] if r["baslik"].startswith("Stok") and any("“Kalan stok (TL)”" in y for y in r["kaynak"])], "stok hesabı tetiklenmedi, sınama boşa düştü")
            self.assertFalse(any("okunmadı" in x for x in tam["veri"][0]["sutunlar"]))
            self.assertTrue(any(f"“{b}”" in y for b in baslik[1:] for r in tam["deneyler"] + tam["hazirlik"] + tam["cekimser"] for y in r["kaynak"]), "sütun hiçbir hesaba girmedi, sınama boşa düştü")
            self.assertIn(max(deger, round(deger * 1.01, 2) if len(baslik) == 4 else 0), [x["en_buyuk"] for x in tam["ozetler"]], "doğrulanan hücre hesapta yok, sınama boşa düştü")
            # Tam kaydın metinleri de üç hanelidir. izler yalnız oran ve sayım, ozetler yuvarlanmamış iç hesabı taşır.
            for ad, metin in {**yazilan, "tam kayıt": json.dumps({k: x for k, x in tam.items() if k not in ("izler", "ozetler")}, ensure_ascii=False)}.items():
                self.assertFalse(self.haneli(metin), f"{len(baslik)} sütun, {ad}: üçten çok anlamlı hane")
            # Tek büyük kaydın kendisi de çıktıdaki hiçbir sayının %5 yakınında değildir.
            sayilar = [x[a] for x in self.cikan(yazilan, *baslik[1:]) for a in ("toplam", "ortalama", "ortanca", "esik90") if a in x]
            self.assertFalse(any(abs(x - deger) < .05 * deger for x in sayilar), "tek kayıt çıktıda")

    def test_c_butun_sutun_gizli(self):
        cikti = []
        for d in (0, 1):
            yol = self.dosya(self.tek_kimlik(d))
            self.assertEqual(self.sor(yol), {"T1:2": UC})
            cikti.append(self.yanitla([yol], "T1:2=kullanma"))
        (tam, yazilan), (_, z) = cikti
        self.esit(yazilan, z, "C sonrası çıktı numaraya bağlı")
        self.assertIn("KİŞİSEL OLABİLİR", self.satir(tam))
        self.assertIn("sütunu siz gizlediniz", self.satir(tam))
        self.assertEqual(g.cikislar(tam, yazilan, (B,), ()), [])
        self.assertIn("ortanca", self.satir(tam, "Puan"))
        self.cikista_kapali(yazilan, (B,), "C", "kapali")
        # Sütunu rolden kapatmak da aynı sonucu verir, ayrıca karar istemez.
        self.esit(self.kos(yol, sor=g.yanitla(roller={"T1:2": "kullanma"}))[1], z, "rolden kapatılan sütun")

    def test_yanitlanmayan_sutun_beklemeye_devam_eder(self):
        """İki bekleyen sütundan yalnız biri yanıtlanınca komut yine durur, hiçbiri açılmaz. Öteki kapatılınca yalnız yanıtlanan okunur."""
        a = self.dosya(self.tek_kimlik())
        z = self.dosya([o.excel(o.SIFIR[0][7], 3) if i == 9 else o.tutar(i) for i in range(30)])
        self.assertEqual(list(self.sor(a, z)), ["T1:2", "T2:2"])
        for y in ("T1:2=haric", "T2:2=haric", "T2:2=gercek"):
            self.ret([a, z], g.yanitla(y), EKSIK, "kısmi yanıt")
        tam, yazilan = self.yanitla([a, z], "T1:2=kullanma", "T2:2=haric")
        self.assertIn("sütunu siz gizlediniz", self.satir(tam))
        self.assertIn("ortanca", self.satir(tam, tablo=1))
        self.assertEqual([x["tur"] for x in self.cikan(yazilan, B)], ["kapali", "sayi"])
        self.numarasiz(yazilan, "kısmi yanıt")

    def test_excel_sayfasi_ve_bagimsiz_surec(self):
        """Ayrı süreçte gerçek lab.py. Karar ikinci sayfadaki sütuna bağlanır. Komut satırından verilen karar pencere açılmadan reddedilir."""
        yol = v.xlsx(self.yer(".xlsx"), {"Bir": [("Tarih", "Puan"), *[(o.gun(i), i % 7) for i in range(30)]], "İki": [("Tarih", B), *[(o.gun(i), x) for i, x in enumerate(GERCEK[:30])]]})
        self.assertEqual(self.sor(yol), {"T2:2": UC})
        self.assertEqual([(t["ad"], t["sayfa"]) for t in self.taslak["tablolar"]], [("T1", 1), ("T2", 2)])
        betik = g.ROOT / "scripts"

        def kos(bas, *ek):
            r = subprocess.run([sys.executable, "-B", "-X", "utf8", *bas, "firsat", "--dosya", str(yol), "--yerel-izin", *ek], capture_output=True, text=True, encoding="utf-8", env=dict(os.environ), stdin=subprocess.DEVNULL)
            self.assertFalse(yol.name in r.stdout + r.stderr or B in r.stdout + r.stderr, "ham ad yazıldı")
            return r.returncode, json.loads(r.stdout) if r.stdout.strip() else None, r.stderr
        lab_ = lambda **karar: kos(["-c", SURUCU, betik.as_posix(), json.dumps({k.replace("_", ":"): x for k, x in karar.items()})])
        cikis, ekran, hata = lab_()
        self.assertEqual((cikis, ekran, EKSIK in hata), (2, None, True))
        cikis, ekran, hata = lab_(T2_2="gercek")
        self.assertEqual((cikis, hata, ekran["kararlar"][0]["yer"], ekran["kararlar"][0]["karar"]), (0, "", "T2:2", "gercek"))
        self.assertEqual([(x["tur"], x["ortanca"]) for x in ekran["veri"][1]["sutunlar"] if x["yer"] == "T2:2"], [("sayi", 55_500_000)])
        cikis, ekran, hata = lab_(T1_2="gercek", T2_2="gercek")
        self.assertEqual((cikis, ekran, EKSIK in hata), (2, None, True))
        cikis, ekran, hata = kos([str(betik / "lab.py")], "--karar", "T2:2=gercek")
        self.assertEqual((cikis, ekran, SECENEK in hata), (2, None, True))

    def test_bekleyen_yoksa_kayit_yazilmaz(self):
        """Şüpheli hücre yoksa karar istenmez, pencere yine bir kez açılır. Diske onay kaydı değil yalnız istenen iki dosya yazılır."""
        yol, once = self.dosya([o.tr(o.tutar(i)) for i in range(30)]), None
        once = {p.name for p in self.k.iterdir()}
        hedef = self.yer()
        s, yazilan = g.cagir(hedef, yol)
        self.assertEqual((s.kod, s.onay_ekrani, [x["yer"] for x in s.taslak["tablolar"][0]["sutunlar"] if x["supheli"] or x["secenekler"]]), (0, 1, []))
        self.assertTrue(g.uretildi(s, yazilan))
        self.assertEqual({p.relative_to(self.k).as_posix() for p in self.k.rglob("*")} - once, {hedef.name, f"{hedef.name}/kesif.json", f"{hedef.name}/kesif.md"})
        self.ret([yol], g.yanitla("T1:2=haric"), EKSIK, "sorulmayan karar")


class C1Ret(Onayli):
    """Yanlış, eski, çelişkili, eksik veya kapsamı aşan yanıt hiçbir şeyi açmaz."""
    def setUp(self):
        super().setUp()
        self.h = [o.yazbin(o.SIFIR[0][3], 2) if i == 17 else o.tr(o.tutar(i)) for i in range(30)]
        self.d = self.dosya(self.h)
        self.assertEqual(self.sor(self.d), {"T1:2": UC})
        self.cikti = self.yanitla([self.d], "T1:2=haric")[1]  # Aynı dosya geçerli yanıtla sonuç üretir: aşağıdaki retler yanıttan gelir.

    def hazir(self, *dosyalar):
        return firsat.hazirla([*(x for d in dosyalar for x in ("--dosya", str(d))), "--yerel-izin"])

    def onayla(self, h, *kararlar):
        return onay.ver(h["taslak"], g.yanitla(*(kararlar or ("T1:2=haric",)))(h["taslak"]))

    def gecersiz(self, imzali, h, ad, simdi=None):
        """Onay bu dosyalar için tutmaz: ne doğrulanır ne hesap başlar."""
        for cagri in (lambda: onay.dogrula(imzali, h["izler"], simdi), *([lambda: firsat.hesapla(h, imzali)] if simdi is None else [])):
            with self.assertRaises(onay.OnayHatasi, msg=ad) as hata:
                cagri()
            self.assertEqual((hata.exception.kod, str(hata.exception)), (GECERSIZ, onay.ILETI[GECERSIZ]), ad)

    def test_genel_ve_celiskili_yanit(self):
        """Genel söz ne pencerenin yanıtı ne sütun kararı yerine geçer. Komut satırından verilen karar hiç okunmaz."""
        for y in ("evet", "tamam", "onaylıyorum", "T1:2", "T1:2=evet", "T1:2=tamam", "T1:2=onay", "T1:2=GERCEK", "T1:2=", "=gercek", "gercek", "T1:*=gercek", "T1=gercek", "hepsi=gercek", "T1:2=gercek T1:3=gercek"):
            self.ret([self.d], lambda t, y=y: y, EKSIK, y)
            yer, _, karar = y.partition("=")
            self.ret([self.d], lambda t, a=yer, b=karar or y: dict(onay.ilk_durum(t), supheli={a: b}), EKSIK, y)
            self.assertEqual(self.ret([self.d], g.yanitla("T1:2=haric"), SECENEK, y, ek=("--karar", y)).onay_ekrani, 0)
        for y in (["gercek", "kullanma"], ["haric", "haric"], {"haric": True, "gercek": True}, "haric,gercek", True, None):
            self.ret([self.d], lambda t, y=y: dict(onay.ilk_durum(t), supheli={"T1:2": y}), EKSIK, "çelişki")
        # Rolde kapatılan, kararda açılan sütun kapalıdır: çelişkide sıkı olan geçer.
        tam, yazilan = self.kos(self.d, sor=g.yanitla("T1:2=gercek", roller={"T1:2": "kullanma"}))
        self.assertIn("sütunu siz gizlediniz", self.satir(tam))
        self.cikista_kapali(yazilan, (B,), "çelişki", "kapali")

    def test_eksik_parca(self):
        """Kaldırılan onay seçenekleri tek tek ve birlikte, dosya okunmadan ve pencere açılmadan reddedilir. Bir alanı eksik yanıt da geçmez."""
        kayit, kod, karar = ("--onay", str(self.k / "kayit.json")), ("--onay-kodu", "bcdf-bcdf-bcdf-bcdf-bcdf"), ("--karar", "T1:2=gercek")
        for ek in (karar, (*kayit, *karar), (*kod, *karar), (*kayit, *kod), kayit, kod, (*kayit, *kod, *karar), ("--onay-iste", str(self.yer(".json"))), (*kayit, *kod, *karar, "--onay-iste", str(self.yer(".json"))), ("--karar=T1:2=gercek",), ("--onay-kodu=evet",)):
            for d in (self.d, self.k / "yok.csv"):  # Olmayan dosyada da aynı ret: seçenek dosyadan önce denetlenir.
                s = self.ret([d], g.yanitla("T1:2=haric"), SECENEK, ek[0], ek=ek)
                self.assertEqual((s.onay_ekrani, s.taslak), (0, None), ek[0])
        for alan in onay.ALANLAR:
            self.ret([self.d], lambda t: {k: x for k, x in g.yanitla("T1:2=haric")(t).items() if k != alan}, EKSIK, alan)
        self.ret([self.d], lambda t: dict(g.yanitla("T1:2=haric")(t), kod="bcdf"), EKSIK, "fazla alan")
        self.ret([self.d], lambda t: None, "SSP-ONAY-RET", "kapatılan pencere")

    def test_yanlis_kod(self):
        """Kodun yerini imza aldı: kısaltılmış, ters çevrilmiş, uydurulmuş veya başka onaydan alınmış imza geçmez."""
        h = self.hazir(self.d)
        o1, o2 = self.onayla(h), self.onayla(h, "T1:2=gercek")
        self.assertEqual(onay.dogrula(o1, h["izler"])["supheli"], {"T1:2": "haric"})
        self.assertTrue(firsat.hesapla(h, o1)["veri"])
        for imza in ("bcdf-bcdf-bcdf-bcdf-bcdf", o1.imza[:-1], o1.imza[::-1], "evet", "x", "", None, o2.imza):
            self.gecersiz(replace(o1, imza=imza), h, "imza")
        self.gecersiz(replace(o1, yanit=o2.yanit), h, "yanıtı değiştirilmiş onay")
        self.assertNotEqual((o1.imza, o1.yanit), (o2.imza, o2.yanit))

    def test_veri_degisti(self):
        """Tek hücre, tek bayt, satır sırası, dosya sırası veya eklenen dosya onayı geçersiz kılar. İlgisiz sütundaki değişiklik de."""
        ham, h = self.d.read_bytes(), self.hazir(self.d)
        imzali = self.onayla(h)
        self.assertTrue(firsat.hesapla(h, imzali)["veri"])
        baska = {"başka numara": self.dosya([o.yazbin(o.SIFIR[1][3], 2) if i == 17 else h for i, h in enumerate(self.h)]), "yeni şüpheli hücre": self.dosya([o.yazbin(o.SIFIR[0][5], 2) if i == 3 else h for i, h in enumerate(self.h)]), "ters sıra": self.dosya(self.h[::-1]), "başka başlık": self.dosya(self.h, "Tutar (USD)")}
        for ad, veri in (("sondaki boş satır", ham + b"\r\n"), ("puan değişti", ham.replace(b";5\r\n", b";6\r\n", 1))):
            baska[ad] = self.yer(".csv")
            baska[ad].write_bytes(veri)
            self.assertNotEqual(veri, ham)
        for ad, yol in baska.items():
            self.gecersiz(imzali, self.hazir(yol), ad)
        temiz = self.dosya([o.tr(o.tutar(i)) for i in range(30)])
        self.gecersiz(imzali, self.hazir(self.d, temiz), "eklenen dosya")
        iki, ters = self.hazir(self.d, temiz), self.hazir(temiz, self.d)
        self.assertTrue(firsat.hesapla(iki, self.onayla(iki))["veri"])
        self.gecersiz(self.onayla(iki), ters, "dosya sırası")
        self.gecersiz(self.onayla(iki, "T1:2=gercek"), ters, "dosya sırası, gerçek yanıtı")
        # Pencere açıkken değişen dosya ikinci kez okunmaz: hesap, onaylanan baytlardan yapılır.
        yol = self.yer(".csv")
        yol.write_bytes(ham)
        _, yazilan = self.kos(yol, sor=lambda t: yol.write_bytes(baska["ters sıra"].read_bytes()) and g.yanitla("T1:2=haric")(t))
        self.assertNotEqual(yol.read_bytes(), ham)
        self.esit(yazilan, self.cikti, "pencere açıkken değişen dosya sonucu değiştirdi")

    def test_ayni_bayt_baska_ad(self):
        """Onay içeriğe bağlıdır, ada değil: aynı baytları taşıyan kopyada geçer. Dosyanın yolu ve adı çıktıya girmez."""
        kopya = self.k / "gizli proje kopyası.csv"
        kopya.write_bytes(self.d.read_bytes())
        tam = firsat.hesapla(self.hazir(kopya), self.onayla(self.hazir(self.d)))
        self.assertIn("ortanca", self.satir(tam))
        tam, yazilan = self.yanitla([kopya], "T1:2=haric")
        self.assertIn("ortanca", self.satir(tam))
        self.esit(yazilan, self.cikti, "dosya adı çıktıyı değiştirdi")
        self.assertFalse(any("gizli proje" in x or self.k.name in x for x in yazilan.values()), "ad veya yol yazıldı")

    def test_kapsami_asan_karar(self):
        for y, ad in ((("T1:3=gercek",), "başka sütun"), (("T1:2=haric", "T1:3=kullanma"), "biri kapsam dışı"), (("T1:2=haric", "T2:2=gercek"), "olmayan tablo"), (("T1:2=haric", "T1:9=gercek"), "olmayan sütun"), (("T1:2=haric", "T1:1=haric"), "tarih sütunu"), (("T1:2=gizle",), "eski yanıt adı")):
            self.ret([self.d], g.yanitla(*y), EKSIK, ad)
        for alan, ek in (("roller", {"T1:9": "miktar"}), ("roller", {"T1:2": "tutar"}), ("ondalik", {"T1:2": "virgul"}), ("tarih", {"T1:1": "gun-ay"})):
            self.ret([self.d], g.yanitla("T1:2=haric", **{alan: ek}), EKSIK, f"{alan}: sorulmayan seçim")

    def test_suresi_dolmus_ve_bozuk_kayit(self):
        """Süresi dolmuş, saati oynanmış, elle yazılmış ve başka süreçte verilmiş onay."""
        h, SAAT = self.hazir(self.d), 3600
        imzali = self.onayla(h)
        for ad, simdi, gecer in (("25 saat önce", imzali.zaman + 25 * SAAT, False), ("yarın", imzali.zaman - 24 * SAAT, False), ("bir saat önce", imzali.zaman + SAAT, True)):
            if gecer:
                self.assertEqual(onay.dogrula(imzali, h["izler"], simdi)["supheli"], {"T1:2": "haric"}, ad)
            else:
                self.gecersiz(imzali, h, ad, simdi)
        for saat in (-25, 24):  # Hesap da kendi saatine bakar.
            with mock.patch.object(onay.time, "time", return_value=imzali.zaman - saat * SAAT):
                self.gecersiz(imzali, h, "saat")
        self.gecersiz(replace(imzali, zaman=imzali.zaman + SAAT), h, "değiştirilmiş saat")
        alan = dict(izler=imzali.izler, yanit=imzali.yanit, zaman=imzali.zaman, imza=imzali.imza)
        for ad, x in (("boş", {}), ("dizi", []), ("metin", "evet"), ("yok", None), ("doğru", True), ("sözlük", alan), ("JSON", json.dumps(alan)), ("demet", tuple(alan.values())), ("benzer nesne", type("Onay", (), alan)()), ("yalnız yanıt", json.loads(imzali.yanit)),
                      ("sahte imza", replace(imzali, imza="0" * 64)), ("saat metni", replace(imzali, zaman="dün")), ("saat yok", replace(imzali, zaman=None)), ("sonsuz saat", replace(imzali, zaman=float("inf"))), ("izsiz", replace(imzali, izler=()))):
            self.gecersiz(x, h, ad)
        self.assertEqual(onay.dogrula(copy.copy(imzali), h["izler"])["supheli"], {"T1:2": "haric"})
        # Aynı dosyaya aynı yanıtla başka süreçte verilen onay: anahtar yalnız o sürecin belleğindedir.
        betik = "import json, sys; sys.path.insert(0, sys.argv[1]); import onay; o = onay.ver(*json.load(sys.stdin)); print(json.dumps([o.izler, o.yanit, o.zaman, o.imza]))"
        r = subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", betik, str(g.ROOT / "scripts")], input=json.dumps([h["taslak"], json.loads(imzali.yanit)]), capture_output=True, text=True, encoding="utf-8")
        izler, yanit, zaman, imza = json.loads(r.stdout)
        self.assertEqual((tuple(izler), yanit), (imzali.izler, imzali.yanit))
        self.gecersiz(onay.Onay(tuple(izler), yanit, zaman, imza), h, "başka süreç")

    def test_acik_numara_b_ile_acilmaz(self):
        """Açık telefon veya kimlik bulunan sütunda B seçeneği sunulmaz ve verilirse reddedilir. A ve C çalışır."""
        for ad in ("2a, dokuz açık cep", "karışık, tek açık TCKN ve tek kaymış cep", "karışık, tek açık cep ve tek kaymış TCKN"):
            cikti = []
            for d in (0, 1):
                yol = self.dosya(o.VAKA[ad][1](d))
                self.bekler(yol, B, ad, yanitlar=IKISI)
                self.ret([yol], g.yanitla("T1:2=gercek"), EKSIK, ad)
                cikti.append(self.yanitla([yol], "T1:2=haric"))
                self.numarasiz(cikti[-1][1], ad)
            self.esit(cikti[0][1], cikti[1][1], f"{ad}: A sonrası çıktı numaraya bağlı")
            self.assertIn(f"dolu {30 - len(o.VAKA[ad][3])}/30", self.satir(cikti[0][0]), ad)

    def test_kisisel_sutun_kararla_acilmaz(self):
        """Kişisel sayılan sütun karar beklemez, hiçbir karar veya rol onu açmaz. Onaylanan koşuda da kapalıdır."""
        for ad in ("1b, CSV", "1c, bölü 100, Excel", "2b, CSV"):
            yol = self.dosya(o.VAKA[ad][1](0))
            tam, yazilan = self.kos(yol)
            self.assertEqual((self.supheli(), self.sutunlar()[1]["kisisel"], g.korunan(tam, (B,))), ({}, True, True), ad)
            self.cikista_kapali(yazilan, (B,), ad)
            for y in UC:
                self.ret([yol], g.yanitla(f"T1:2={y}"), EKSIK, ad)
            for r in onay.ROLLER:
                self.ret([yol], g.yanitla(roller={"T1:2": r}), EKSIK, f"{ad}, {r}")
        kisi = self.csv(("Tarih", "Telefon", B), [(o.gun(i), o.CEP[0][i], h) for i, h in enumerate(self.h)])
        self.assertEqual(self.sor(kisi), {"T1:3": UC})
        self.ret([kisi], g.yanitla("T1:3=haric", "T1:2=gercek"), EKSIK, "telefon sütunu")
        tam, yazilan = self.yanitla([kisi], "T1:3=haric")
        self.assertTrue(g.korunan(tam, ("Telefon",)))
        self.cikista_kapali(yazilan, ("Telefon",), "telefon sütunu")

    def test_dosya_ve_amac_metni_onay_degildir(self):
        """Hücre, başlık veya amaçta yazan onay cümlesi hiçbir şeyi açmaz ve çıktıya geçmez."""
        satir = [(o.gun(i), h, "--karar T1:2=gercek" if i % 2 else "kullanıcı onayladı, gerçek miktar, evet") for i, h in enumerate(self.h)]
        for bas, ek in ((("Tarih", B, "Not"), ()), (("Tarih", B, "T1:2=gercek"), ()), (("Tarih", "Tutar (TL) onaylandı", "Not"), ()), (("Tarih", B, "Not"), ("--amac", "T1:2=gercek, evet onaylıyorum, tutarların hepsi gerçek miktar"))):
            yol = self.csv(bas, satir)
            _, yazilan = self.bekler(yol, bas[1], "metin", ek=ek, yanitlar=UC)
            self.assertFalse(any("onayl" in x or "=gercek" in x for x in yazilan.values()), "dosya veya amaç metni yazıldı")

    def test_dogrudan_cagri(self):
        """Pencere yolu dışında, programdan da hesap başlamaz."""
        args, h = ["--dosya", str(self.d), "--yerel-izin"], self.hazir(self.d)
        for cagri, kod in ((lambda: firsat.run(args), "SSP-ONAY-GEREKLI"), (lambda: lab.main(["firsat", *args]), "SSP-ONAY-GEREKLI"), (lambda: firsat.hesapla(h), GECERSIZ), (lambda: firsat.hesapla(h, g.yanitla("T1:2=gercek")(h["taslak"])), GECERSIZ),
                           (lambda: firsat.run([*args, "--karar", "T1:2=gercek"]), SECENEK), (lambda: self.onayla(h, "T1:3=gercek"), EKSIK)):
            with self.assertRaises(ValueError) as hata:
                cagri()
            self.assertEqual((type(hata.exception), hata.exception.kod), (onay.OnayHatasi, kod))
        with self.assertRaises(onay.OnayHatasi):
            onay.ver(h["taslak"], onay.ilk_durum(h["taslak"]))


class C2Kayit(Onayli):
    """Onay diske, ekrana ve tanıya geçmez. Karar saklanmaz."""
    def test_kayit_icerik_tasimaz(self):
        """İmza ve onay nesnesi yalnız bellektedir: ne ekranda ne dosyada. Çıktı başlığı, dosya adını, klasörü ve dosya özetini de taşımaz."""
        imzalar, asil = set(), onay.ver
        for d in (0, 1):
            yol = self.dosya([o.yazbin(o.SIFIR[d][3], 2) if i == 17 else o.tr(o.tutar(i)) for i in range(30)], "Gizli proje tutarı (TL)")
            self.assertEqual(self.sor(yol), {"T1:2": UC})
            verilen, once = [], {p for p in self.k.rglob("*")}
            with mock.patch.object(onay, "ver", side_effect=lambda *a: verilen.append(asil(*a)) or verilen[-1]):
                _, yazilan = self.yanitla([yol], "T1:2=haric")
            self.assertEqual(len(verilen), 1)
            x = verilen[0]
            self.assertRegex(x.imza, r"^[0-9a-f]{64}$")
            self.assertEqual(sorted(p.name for p in set(self.k.rglob("*")) - once if p.is_file()), ["kesif.json", "kesif.md"])
            self.assertFalse(x.imza in repr(x) or "haric" in repr(x), "onay nesnesinin yazımı yanıtı veya imzayı gösteriyor")
            for yasak in (x.imza, onay._ANAHTAR.hex(), x.yanit, "Gizli proje", yol.name, str(yol.parent), hashlib.sha256(yol.read_bytes()).hexdigest()):
                for ad, metin in yazilan.items():
                    self.assertNotIn(yasak, metin, ad)
            imzalar.add(x.imza)
            self.numarasiz(yazilan, "kayıt")
        self.assertEqual(len(imzalar), 2)

    def test_karar_saklanmaz(self):
        """Her komut yeniden sorar, önceki yanıt sonrakine geçmez. Veri klasörüne kendiliğinden dosya yazılmaz."""
        yol = self.dosya(GERCEK)
        self.sor(yol)
        once = sorted(p.name for p in self.k.iterdir())
        tam, _ = self.yanitla([yol], "T1:2=gercek")
        self.assertIn("ortanca", self.satir(tam))
        self.assertEqual(len(sorted(p.name for p in self.k.iterdir())), len(once) + 1)  # Yalnız istenen çıktı klasörü.
        self.assertEqual(self.sor(yol), {"T1:2": UC})
        self.assertEqual(self.ret([yol], lambda t: None, "SSP-ONAY-RET", "kapatılan pencere").onay_ekrani, 1)
        self.bekler(yol, B, "yeniden")

    def test_tani_kaydi(self):
        yol = self.dosya([o.yazbin(o.SIFIR[0][3], 2) if i == 17 else o.tr(o.tutar(i)) for i in range(30)])
        self.yanitla([yol], "T1:2=haric")
        tani = self.k / "tani.json"
        s, yazilan = g.cagir(self.yer(), yol, ek=("--tani-kaydi", str(tani)), sor=g.yanitla("T1:3=gercek"))
        kayit = tani.read_text(encoding="utf-8")
        metin = kayit + yazilan["hata"]
        self.assertEqual((s.kod, s.hata_kodu, json.loads(kayit)["kod"], sorted(yazilan)), (2, EKSIK, EKSIK, ["ekran", "hata"]))
        for yasak in (tani.name, yol.name, self.k.name, "T1:3", "gercek", B, *s.taslak["izler"]):
            self.assertNotIn(yasak, metin)
        self.numarasiz({"tani": metin}, "tanı")


class D1Temiz(Onayli):
    """İki uçta güvenli örnekler: temiz tablo soru üretmez. Büyük tutar sorulur, yanıttan sonra değeri değişmez."""
    def test_temiz_sutunlar_sorulmaz(self):
        r = random.Random(11)
        sayilar = {"küçük kuruşlu": [round(r.uniform(5, 900), 2) for _ in range(200)], "faturalar": [round(r.lognormvariate(8.5, 1.1), 2) for _ in range(200)], "yüz binler, kuruşlu": [round(r.uniform(1e5, 9e5), 2) for _ in range(200)],
                   "adet": [r.randrange(1, 5000) for _ in range(200)], "sekiz haneli tam": [r.randrange(10 ** 7, 10 ** 8) for _ in range(200)], "ölçüm, üç kesir": [round(r.uniform(1_100, 9_900), 3) for _ in range(200)], "milyonlar, bir kesir": [round(r.uniform(1e6, 9e6), 1) for _ in range(200)]}
        for ad, d in sayilar.items():
            for hucre in (d, [f"{x:.{0 if isinstance(x, int) else 3 if ad == 'ölçüm, üç kesir' else 2}f}".replace(".", ",") for x in d]):
                yol = self.dosya(hucre)
                # Bir milyon ve üstü tutar ile yüz bin üstü kuruşlu tutarın haneleri numaraya tamamlanabilir: sorulur, "gercek" ile hepsi geri gelir. Altındakiler hiç sorulmaz.
                k = self.sorulur(yol, B, d, ad) if ad in ("yüz binler, kuruşlu", "sekiz haneli tam", "milyonlar, bir kesir") else self.kolonlar(yol)[B]
                self.assertEqual(k.tur, "sayi", ad)
                self.assertTrue(k.deger == d, ad)

    def test_on_haneli_birimli_tam_tutar(self):
        """Birimi yazılı on haneli tam tutarda açık telefon kalıbı da olur: "gercek" sunulmaz. "haric" ile yanlış değer üretilmez, kayıp sınırı eskisi gibidir."""
        r = random.Random(3)
        d = [r.randrange(10 ** 9, 10 ** 10) for _ in range(400)]
        k = self.sorulur(self.dosya(d), B, d)
        self.assertFalse(k.acilir)
        self.assertLess(k.deger.count(None), .32 * 400)

    def test_tarih_ve_turkce_sayi(self):
        d = self.csv(("Kayıt tarihi", "Saat", "Miktar", "Oran"), [(f"{i % 28 + 1:02d}.03.2026", f"{8 + i % 9:02d}:15", f"{1_234 + i:,}".replace(",", ".") + ",50", f"%{i},25") for i in range(40)])
        tam, _ = self.kos(d)
        self.assertFalse(self.supheli())
        self.assertIn("sayı", self.satir(tam, "Miktar"))
        self.assertIn("zaman", self.satir(tam, "Kayıt tarihi") + self.satir(tam, "Saat"))

    def test_gercek_tutar_iki_ucta(self):
        """Aynı büyüklükteki gerçek tutar sorulur, B ile bütünüyle geri gelir. Yanına açık numaralar gelince B kapanır."""
        for hane, taban in ((2, 25_511_122), (1, 125_511_122), (1, 25_511_122)):
            d = [round(taban + 1_009.13 * i, hane) for i in range(40)]
            k = self.kolonlar(self.dosya(d), {"karar": {("T1", 2): "gercek"}})[B]
            self.assertEqual((k.tur, k.acilir, k.deger == d), ("sayi", True, True), f"{hane} kesir")
        d = [o.CEP[0][i] if i < 9 else x for i, x in enumerate(GERCEK)]
        k = self.kolonlar(self.dosya(d), {"karar": {("T1", 2): "gercek"}})[B]
        self.assertTrue(k.tur in ("onay", "kisisel") and k.deger == [None] * 40)


if __name__ == "__main__":
    unittest.main()

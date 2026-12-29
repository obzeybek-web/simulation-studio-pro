"""Kimlik ve telefon numarası hangi yazımla gelirse gelsin özete, ilişkiye, deneye, bağlantıya, çıktıya ve tanıya girmez.

İkinci bağımsız incelemenin iki yazımı ve benzerleri. Çıkış; ekran, hata, kesif.json ve kesif.md'dir. Kapıdan önceki tam kayıt ayrıca denetlenir. İletiler yazımın ve çıkışın adını verir, numara vermez.
"""
from datetime import timedelta
import json
from pathlib import Path
import random
import re
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))  # Dosya yoluyla çağrılınca da yardımcılar bulunur.
import gizlilik_vaka as g
import firsat_vaka as v
import onay_vaka as o
import profil
import tablo

BASLIK = ("Miktar", "Satış", "k", "Müşteri")
SAYILAR = ("toplam", "ortalama", "ortanca", "esik90", "zirve")
gun = lambda i: g.PZT + timedelta(days=i)


class Ortak(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(prefix="gizlilik-")
        self.addCleanup(d.cleanup)
        self.k, self.no = Path(d.name), 0

    def yer(self, uzanti=""):
        self.no += 1
        return self.k / f"d{self.no}{uzanti}"

    def csv(self, baslik, satirlar, **ek):
        return g.csv_yaz(self.yer(".csv"), baslik, satirlar, **ek)

    def xlsx(self, baslik, satirlar, **ek):
        return v.xlsx(self.yer(".xlsx"), {"S": [baslik, *satirlar]}, **ek)

    def kos(self, *dosyalar, ek=(), sor=None):
        """Biten ve sonuç üreten koşu. sor verilmezse şüpheli sütunda komut durur, yani geçen koşuda soru yoktur. Taslak self.taslak'ta kalır."""
        self.taslak = None

        def izle(taslak):
            self.taslak = taslak
            return (sor or g.yanitla())(taslak)
        kod, tam, yazilan = g.kos(self.yer(), *dosyalar, ek=ek, sor=izle)
        self.assertEqual(kod, 0, "keşif durdu")
        return tam, yazilan

    def sutunlar(self):
        """Son koşuda pencereye gelen sütunlar."""
        return [s for t in self.taslak["tablolar"] for s in t["sutunlar"]]

    def supheli(self):
        """Pencerenin karar istediği sütunlar ve sunduğu yanıtlar."""
        return {s["yer"]: s["secenekler"] for s in self.sutunlar() if s["supheli"]}

    def cikan(self, yazilan, *basliklar):
        """Bu başlıklı sütunların kesif.json satırları. Sütun başlığıyla değil yeriyle bulunur, çıkışta başlık yoktur."""
        yer = {s["yer"] for s in self.sutunlar() if s["baslik"] in basliklar}
        satir = [s for t in json.loads(yazilan["kesif.json"])["veri"] for s in t["sutunlar"] if s["yer"] in yer]
        self.assertTrue(satir, "sütun çıkışta yok, sınama boşa düştü")
        return satir

    def cikista_kapali(self, yazilan, basliklar, ad, tur="kisisel"):
        """Çıkışta sütunun yalnız yeri ve kapalı olduğu yazar, ne özeti ne sayımı."""
        self.assertEqual({(s["tur"], *sorted(s)) for s in self.cikan(yazilan, *basliklar)}, {(tur, "ad", "tur", "yer")}, f"{ad}: çıkışta kapalı değil")

    def hepsine(self, karar):
        """Şüpheli her sütuna aynı yanıt. Sunulmuyorsa komut durur."""
        return lambda t: g.yanitla(*(f"{s['yer']}={karar}" for x in t["tablolar"] for s in x["sutunlar"] if s["supheli"]))(t)

    def haneli(self, metin):
        """Üçten çok anlamlı hanesi olan büyük sayılar."""
        uzun = re.findall(r"(?<![\w.,-])(?:\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d{5,}(?:\.\d+)?)(?![\w.])", metin)
        return [x for x in uzun if len(re.sub(r"\D", "", x)) > 4 and len(re.sub(r"\D", "", x).strip("0")) > 3]

    def notsuz(self, tam):
        """Hangi hücrenin gizlendiği dışında bütün kayıt: hücre notu, maske, hariç sayısı ve bunları da kapsayan içerik özeti atılır."""
        tam = dict(tam, icerik_ozeti=0, maske=0, kisa=dict(tam["kisa"], icerik_ozeti=0), ozetler=[dict(x, haric=0) for x in tam["ozetler"]])
        return json.loads(re.sub(r"(?:; |\. )?\d+ hücre [^\";]*", "", json.dumps(tam, ensure_ascii=False)))

    def haricsiz(self, yazilan):
        """Çıkışın hariç hücre sayısı dışındaki hâli."""
        y = json.loads(yazilan["kesif.json"])
        return dict(y, icerik_ozeti=0, veri=[dict(t, sutunlar=[{k: x for k, x in s.items() if k != "haric"} for s in t["sutunlar"]]) for t in y["veri"]])

    def kolonlar(self, d, secim=None):
        return {k.ad: k for t in tablo.oku([str(d)])[0] for k in profil.cikar(t, secim or {}).kolonlar}

    def sorulur(self, d, baslik, degerler, ad=""):
        """İkinci sütundaki gerçek değerlerin bir kısmı numaraya da tamamlanabiliyor. Karar verilmeden tek değer okunmaz. Açık numara yoksa "gercek" hepsini geri getirir,
        varsa yalnız "haric" kabul edilir ve dışarıda kalanlar bağımsız ölçütün gösterdiği hücrelerden ibarettir. Döner: karardan sonraki sütun."""
        k = self.kolonlar(d)[baslik]
        self.assertEqual((k.tur, set(k.deger)), ("onay", {None}), f"{ad}: karar verilmeden okundu")
        son = self.kolonlar(d, {"karar": {("T1", 2): "gercek" if k.acilir else "haric"}})[baslik]
        self.assertEqual(son.tur, "sayi", ad)
        self.esit(son.deger, [None if not k.acilir and o.olabilir(x) else x for x in degerler], f"{ad}: karardan sonraki değerler")
        return son

    def esit(self, a, b, ad):
        """assertEqual iki kaydı da yazar, numara taşıyabilir. Burada yalnız adı yazılır."""
        self.assertTrue(a == b, ad)

    def korunur(self, iki, sutunlar, degerler, ad):
        """iki: aynı tablo, iki ayrı numara dizisiyle. Sütun kişiseldir, hiçbir çıkışa düşmez, numaralar değişince çıktının tek harfi değişmez."""
        sonuc = []
        for d, n in zip(iki, degerler):
            tam, yazilan = self.kos(d)
            sonuc.append((tam, yazilan))
            self.esit(g.cikislar(tam, yazilan, sutunlar, n), [], f"{ad}: sızan çıkış {', '.join(g.cikislar(tam, yazilan, sutunlar, n))}")
            self.assertTrue(g.korunan(tam, sutunlar), f"{ad}: sütun kişisel sayılmadı")
            self.cikista_kapali(yazilan, sutunlar, ad)
        self.esit(sonuc[0], sonuc[1], f"{ad}: çıktı numaraya bağlı")

    def yazimlar(self, yazim, tur, baslik=("k",), **ek):
        for ad, yaz in yazim.items():
            for t in tur:
                for b in baslik:
                    with self.subTest(yazim=ad, tur=t, baslik=b):
                        self.korunur([self.csv(("Tarih", b, "Puan"), [(a, yaz(x), p) for a, x, p in g.yinele(d)], **ek) for d in g.TUR[t]], (b,), g.TUR[t], ad)


class A1Yazim(Ortak):
    def test_hakemin_iki_yazimi(self):
        """Türkçe: noktalı üçlük ve virgülden sonra sıfır. İngilizce: virgüllü üçlük. TCKN, cep ve sabit telefon, dört başlık."""
        self.yazimlar(dict(list(g.YAZIM.items())[:2]), g.TUR, BASLIK)

    def test_benzer_yazimlar(self):
        self.yazimlar(dict(list(g.YAZIM.items())[2:]), g.TUR)

    def test_benzer_yazimlar_miktar_basliginda(self):
        """Miktar başlığı gizlilik denetimini kapatmaz."""
        self.yazimlar(dict(list(g.YAZIM.items())[2:]), ("kimlik", "cep"), ("Miktar",))

    def test_telefon_yazimlari(self):
        self.yazimlar(g.TELEFON, ("cep", "sabit"), ("k", "Miktar"))

    def test_birim_yazilmis_numara(self):
        """Hücrede veya başlıkta birim yazması numarayı miktar yapmaz."""
        self.yazimlar(g.BIRIMLI, ("kimlik", "cep"), ("k", "Miktar"))
        self.yazimlar({"TR": g.YAZIM["TR binlik nokta, virgül ve iki sıfır"], "EN": g.YAZIM["EN binlik virgül"], "üç sıfır": g.YAZIM["TR binlik nokta ve üç sıfır"]}, ("kimlik", "cep"), ("Tutar (TL)", "Miktar (adet)", "İşlem süresi (dk)"))

    def test_bine_yuvarlak_gorunen_telefon(self):
        """Birimi yazılmış telefon sütununda beş numaradan biri 000 ile bitiyor. Sütun yine kişiseldir."""
        iki = [[*d[:4], d[4] // 1000 * 1000] for d in g.CEP]
        for b in ("Tutar (TL)", "Ağırlık (kg)"):
            self.korunur([self.csv(("Tarih", b, "Puan"), [(a, x, p) for a, x, p in g.yinele(d)]) for d in iki], (b,), iki, b)

    def test_kesir_icine_kaymis_kimlik(self):
        self.yazimlar(g.KESIRLI, ("kimlik",), ("k", "Miktar", "Tutar (TL)"))

    def test_ayrac_ve_tirnak(self):
        """Dört ayırıcı, tırnak yalnız gerekince veya her numarada, iki kodlama."""
        iki = dict(list(g.YAZIM.items())[:2])
        for ayrac in ";,\t|":
            self.yazimlar(iki, ("kimlik", "cep"), ("Miktar",), ayrac=ayrac)
            for ad, yaz in iki.items():
                dosya = []
                for d in g.KIMLIK:
                    dosya.append(self.yer(".csv"))
                    dosya[-1].write_text("\n".join([ayrac.join(("Tarih", "Miktar", "Puan")), *[f'{a:%d.%m.%Y}{ayrac}"{yaz(x)}"{ayrac}{p}' for a, x, p in g.yinele(d)]]), encoding="utf-8")
                self.korunur(dosya, ("Miktar",), g.KIMLIK, f"tırnaklı numara, {ad}, ayırıcı {ayrac!r}")
        self.yazimlar(iki, ("kimlik",), ("Miktar",), kodlama="cp1254")

    def test_butun_hucreler_tirnakli(self):
        """Dosya okunursa sütun korunur, okunmazsa ileti numara taşımaz. İlk sütunu tırnaksız olan aynı tablo her durumda okunur ve sonuç üretir: sınama yalnız retle geçmez."""
        for ayrac in ";,":
            for ad, yaz in list(g.YAZIM.items())[:2]:
                d = self.csv(("Tarih", "Miktar", "Puan"), [(a, yaz(x), p) for a, x, p in g.yinele(g.KIMLIK[0])], ayrac=ayrac, tirnak=g.csv.QUOTE_ALL)
                kod, tam, yazilan = g.kos(self.yer(), d)
                self.assertIn(kod, (0, 2))
                self.esit(g.cikislar(tam, yazilan, ("Miktar",), g.KIMLIK[0]), [], f"{ad}, ayırıcı {ayrac!r}")
                self.assertTrue("Neden: TABLO · CSV tırnak yapısı bozuk." in yazilan["hata"] if tam is None else g.korunan(tam, ("Miktar",)), ad)
                d.write_text("\n".join(s.replace('"', "", 2) for s in d.read_text(encoding="utf-8").splitlines()), encoding="utf-8")
                tam, yazilan = self.kos(d)
                self.esit(g.cikislar(tam, yazilan, ("Miktar",), g.KIMLIK[0]), [], f"{ad}, ayırıcı {ayrac!r}, okunan tablo")
                self.cikista_kapali(yazilan, ("Miktar",), ad)

    def test_karisik_tip_ve_yazim(self):
        """Her satır başka yazımla. Metin ve sayı hücresi aynı Excel sütununda."""
        yaz = [g.YAZIM[a] for a in ("TR binlik nokta, virgül ve iki sıfır", "TR binlik nokta", "düz", "düz, virgül ve sıfır", "boşluk binlik", "eksi", "Arap rakamı")]
        for t in g.TUR:
            for b in ("Miktar", "k"):
                self.korunur([self.csv(("Tarih", b, "Puan"), [(a, yaz[i % 7](x), p) for i, (a, x, p) in enumerate(g.yinele(d))]) for d in g.TUR[t]], (b,), g.TUR[t], f"karışık {t}")
                self.korunur([self.xlsx(("Tarih", b, "Puan"), [(a, (x, float(x), yaz[0](x), -x, f"{x:,}")[i % 5], p) for i, (a, x, p) in enumerate(g.yinele(d))]) for d in g.TUR[t]], (b,), g.TUR[t], f"karışık xlsx {t}")

    def test_tek_ondalik_hucre_korumayi_kaldirmaz(self):
        """Sütunda bir tane kesirli hücre var. Kalan numaralar yine numaradır."""
        for t in g.TUR:
            for b in ("Müşteri no", "Miktar", "Müşteri"):
                s = [[(a, "12,5" if i == 3 else x, p) for i, (a, x, p) in enumerate(g.yinele(d))] for d in g.TUR[t]]
                for tam, yazilan in (self.kos(self.csv(("Tarih", b, "Puan"), x)) for x in s):
                    self.esit(g.cikislar(tam, yazilan, (b,), g.TUR[t][0] + g.TUR[t][1]), [], f"{t} {b}: numara özetlendi")
                    self.assertFalse(any(k in s for s in self.cikan(yazilan, b) for k in SAYILAR), f"{t} {b}: çıkışta özet var")


class A2Excel(Ortak):
    def test_sayi_hucresi(self):
        """Ham XLSX tam sayı, ondalık, eksi, yuvarlama artıklı ve ülke kodlu sayı."""
        for ad, yaz in dict(tam=int, ondalik=float, eksi=lambda x: -x, eksi_ondalik=lambda x: -float(x), artik=lambda x: x + 1e-5, ulke=lambda x: int(f"90{x}")).items():
            for t in ("cep", "sabit") if ad == "ulke" else g.TUR:
                for b in BASLIK:
                    with self.subTest(yazim=ad, tur=t, baslik=b):
                        self.korunur([self.xlsx(("Tarih", b, "Puan"), [(a, yaz(x), p) for a, x, p in g.yinele(d)]) for d in g.TUR[t]], (b,), g.TUR[t], ad)

    def test_csv_ve_xlsx_ayni(self):
        """Aynı veri: yerel yazımlı CSV, sayı hücreli Excel ve metin hücreli Excel aynı kaydı verir."""
        for t, (d, _) in g.TUR.items():
            for b in ("Miktar", "k", "Tutar (TL)"):
                if t == "sabit" and b == "Tutar (TL)":
                    continue
                s, bas = g.yinele(d), ("Tarih", b, "Puan")
                tr, en = list(g.YAZIM.values())[:2]
                hepsi = [self.csv(bas, [(a, tr(x), p) for a, x, p in s]), self.csv(bas, [(a, en(x), p) for a, x, p in s], ayrac=","), self.xlsx(bas, s), self.xlsx(bas, [(a, float(x), p) for a, x, p in s]), self.xlsx(bas, [(a, tr(x), p) for a, x, p in s], ortak=True), self.xlsx(bas, [(a, en(x), p) for a, x, p in s])]
                sonuc = [self.kos(y) for y in hepsi]
                self.assertTrue(g.korunan(sonuc[0][0], (b,)), f"{t} {b}: korunmadı")
                self.assertEqual(len({x["icerik_ozeti"] for x, _ in sonuc}), 1, f"{t} {b}: dosya türü sonucu değiştirdi")
                self.assertEqual(len({y["ekran"] + y["kesif.md"] for _, y in sonuc}), 1, f"{t} {b}: dosya türü çıkışı değiştirdi")


class A3Seyrek(Ortak):
    """Olağan bir miktar sütununa düşmüş tek numara. Boş hücre gibi davranır: hiçbir ölçü, deney veya ilişki değişmez."""
    def olagan(self, b, hucre, n=60, yaz=str):
        return ("Tarih", b, "Puan"), [(gun(i), hucre if i == 17 else yaz(20 + i * 7 % 23 + 60 * (i % 7 == 5)), 5 + i * 7 % 23) for i in range(n)]

    def test_tek_numara_bos_hucre_gibidir(self):
        yazim = {**{a: g.YAZIM[a] for a in list(g.YAZIM)[:7]}, "eksi": g.YAZIM["eksi"], "başta sıfır": g.YAZIM["başta üç sıfır, ondalıklı"], "Arap rakamı": g.YAZIM["Arap rakamı"]}
        for b in ("Miktar", "Miktar (adet)", "k", "Sipariş miktarı", "Tutar (TL)", "İşlem süresi (dk)"):
            bos, bos_cikis = self.kos(self.csv(*self.olagan(b, None)))
            bos, bos_cikis = self.notsuz(bos), self.haricsiz(bos_cikis)
            for t in g.TUR:
                for ad, yaz in yazim.items():
                    x = g.TUR[t][0][2]
                    with self.subTest(baslik=b, tur=t, yazim=ad):
                        tam, yazilan = self.kos(self.csv(*self.olagan(b, yaz(x))))
                        self.esit(self.haricsiz(yazilan), bos_cikis, "tek numara çıkışı değiştirdi")
                        satir = next(s for s in tam["veri"][0]["sutunlar"] if s.startswith(b + ":"))
                        self.assertIn("1 hücre", satir)
                        self.assertFalse([c for c in g.cikislar(tam, yazilan, (b,), [x]) if c.startswith("ham")], "ham numara yazıldı")
                        self.esit(self.notsuz(tam), bos, "tek numara sonucu değiştirdi")

    def test_ortalamadan_numara_geri_bulunamaz(self):
        """Öbür hücreler sıfırken ortalama × gün sayısı numarayı aynen verir."""
        x = g.KIMLIK[0][2]
        s = [(gun(i), x if i == 17 else 0) for i in range(42)]
        for d in (self.csv(("Tarih", "Miktar"), s), self.xlsx(("Tarih", "Miktar"), s), self.csv(("Tarih", "Miktar (adet)"), s)):
            tam, yazilan = self.kos(d)
            sayilar = [float(m.replace(".", "").replace(",", ".")) for m in re.findall(r"\d[\d.]*(?:,\d+)?", json.dumps(tam, ensure_ascii=False) + yazilan["kesif.md"])]
            sayilar += [float(m) for m in re.findall(r"\d+(?:\.\d+)?", json.dumps(tam["ozetler"]) + yazilan["ekran"] + yazilan["kesif.json"])]  # Burada nokta ondalıktır.
            self.assertFalse(any(abs(y * n - x) < 1e4 for y in sayilar for n in (1, 41, 42)), "ortalamadan numara çıkıyor")

    def test_telefon_gorunumlu_kesir(self):
        """Miktar sütununda alan kodundan sonra virgül konmuş tek telefon 555 diye okunmaz."""
        bos = self.notsuz(self.kos(self.csv(*self.olagan("Miktar", None)))[0])
        for ad in ("alan kodu virgül", "sıfır, alan kodu, virgül"):
            self.esit(self.notsuz(self.kos(self.csv(*self.olagan("Miktar", g.TELEFON[ad](g.CEP[0][1]))))[0]), bos, ad)

    def test_kesire_kaymis_tek_kimlik_ve_asiri_us(self):
        """Olağan değerin binlerce katı olan kesirli kimlik ve 40 basamaklı sayı da ortalamaya karışmaz."""
        for b in ("Miktar", "Miktar (adet)"):
            bos = self.notsuz(self.kos(self.csv(*self.olagan(b, None)))[0])
            for ad in ("kuruşa kaymış", "binde birine kaymış", "gerçek kesirli"):
                self.esit(self.notsuz(self.kos(self.csv(*self.olagan(b, g.KESIRLI[ad](g.KIMLIK[0][1]))))[0]), bos, f"{b}, {ad}")
            self.esit(self.notsuz(self.kos(self.csv(*self.olagan(b, "7" * 38)))[0]), bos, f"{b}, 38 hane")
            self.esit(self.notsuz(self.kos(self.xlsx(*self.olagan(b, 7e60, yaz=int)))[0]), bos, f"{b}, üslü Excel sayısı")

    def test_xlsx_tek_hucre(self):
        for b in ("Miktar", "Miktar (adet)"):
            bos = self.notsuz(self.kos(self.xlsx(*self.olagan(b, None, yaz=int)))[0])
            for t in g.TUR:
                for tip in (int, float, lambda x: -x):
                    self.esit(self.notsuz(self.kos(self.xlsx(*self.olagan(b, tip(g.TUR[t][0][1]), yaz=int)))[0]), bos, f"{b} {t}: tek numara sonucu değiştirdi")


class A4Baslik(Ortak):
    def test_numara_ve_miktar_sozu_birlikte(self):
        """Sipariş, satış, talep ve stok sözü miktar da numara da anlatabilir. İki durumda da numara özetlenmez."""
        for b in ("Sipariş miktarı", "Sipariş adedi", "Satış no", "Talep no", "Stok kodu", "Çıkış no", "Sayaç no", "Order quantity", "Süre", "Puan", "Birim fiyat", "Kalan", "Giren", "Tüketim"):
            for t in g.TUR:
                for ad, yaz in list(g.YAZIM.items())[:2] + [("düz", str)]:
                    with self.subTest(baslik=b, tur=t, yazim=ad):
                        tam, yazilan = self.kos(self.csv(("Tarih", b, "Değer"), [(a, yaz(x), p) for a, x, p in g.yinele(g.TUR[t][0])]))
                        self.esit(g.cikislar(tam, yazilan, (b,), g.TUR[t][0]), [], "numara özetlendi veya deneye girdi")

    def test_birimsiz_on_haneli_tam_sayi_ozetlenmez(self):
        """Yabancı telefon, müşteri veya kart numarası gibi tanınmayan yüksek tam sayılar da miktar sayılmaz."""
        for taban in (7100000101, 491510000101, 4000000000001):
            for b in ("Miktar", "Satış", "Puan", "Talep no"):
                for yaz in (str, lambda x: f"{x:,}", lambda x: f"{x:,}".replace(",", ".") + ",00"):
                    d = self.csv(("Tarih", b, "Değer"), [(a, yaz(x), p) for a, x, p in g.yinele([taban + 1007 * i for i in range(5)])])
                    self.esit(g.cikislar(*self.kos(d), (b,), []), [], f"{b}: birimsiz yüksek numara özetlendi")

    def test_rol_ve_yazim_secimi_korumayi_acmaz(self):
        d = self.csv(("Tarih", "k", "Puan"), [(a, g.binlik(x, ".") + ",00", p) for a, x, p in g.yinele(g.CEP[0])])
        for ek in (("--rol", "T1:2=miktar"), ("--rol", "T1:2=duzey"), ("--rol", "T1:2=stok"), ("--rol", "T1:2=sure"), ("--ondalik", "T1:2=virgul"), ("--ondalik", "T1:2=nokta"), ("--sure-birimi", "T1:2=dk")):
            with self.subTest(ek=ek[1]):
                kod, tam, yazilan = g.kos(self.yer(), d, ek=ek)
                self.esit(g.cikislar(tam, yazilan, ("k",), g.CEP[0]), [], "seçim korumayı açtı")
                self.assertEqual(kod, 2)
        # Seçeneksiz koşu sonuç üretir ve sütun kapalıdır. Aynı seçimler pencereden gelirse de kabul edilmez.
        tam, yazilan = self.kos(d)
        self.assertTrue(g.korunan(tam, ("k",)))
        self.cikista_kapali(yazilan, ("k",), "seçimsiz")
        for ek in (dict(roller={"T1:2": "miktar"}), dict(roller={"T1:2": "duzey"}), dict(roller={"T1:2": "stok"}), dict(roller={"T1:2": "sure"}), dict(ondalik={"T1:2": "virgul"}), dict(sure={"T1:2": "dk"}), dict(supheli={"T1:2": "gercek"}), dict(goster=["T1:2"])):
            with self.subTest(pencere=list(ek)):
                s, yazilan = g.cagir(self.yer(), d, sor=g.yanitla(**ek))
                self.assertEqual((s.kod, s.hata_kodu, sorted(yazilan)), (2, "SSP-ONAY-EKSIK", ["ekran", "hata"]))

    def test_basliktaki_numara_yazilmaz(self):
        """Başlığa düşmüş numara hangi yazımla olursa olsun sütun sırasıyla değişir."""
        for t in ("kimlik", "cep"):
            for ad, yaz in {**g.YAZIM, "gün sözüyle": lambda x: " ".join(g.bol(x, 2, 4, 6, 8)) + " gün", "ay sözüyle": lambda x: " ".join(g.bol(x, 2, 4, 6, 8)) + " Ocak"}.items():
                with self.subTest(tur=t, yazim=ad):
                    x = g.TUR[t][0][1]
                    tam, yazilan = self.kos(self.csv(("Tarih", "Müşteri " + yaz(x) if "sözüyle" not in ad else yaz(x), "Miktar"), [(gun(i), 5 + i % 4, 9 + i % 5) for i in range(20)]))
                    self.esit(g.cikislar(tam, yazilan, (), [x]), [], "başlıktaki numara yazıldı")
                    self.assertFalse(self.sutunlar()[1]["goster"], "başlık pencerede göster diye sunuldu")


class A5Bolunen(Ortak):
    """Virgüllü CSV'de tırnaksız yazılmış 12,345,678,901 dört hücreye bölünür. Parçaların ortancası numaranın hanelerini verir."""
    def bolunen(self, baslik, satirlar):
        yol = self.yer(".csv")
        yol.write_text("\n".join([baslik, *satirlar]), encoding="utf-8")
        return self.kos(yol)

    def ozetli(self, yazilan):
        """Çıkışta özeti yazılan sütunların ortancaları."""
        return [s.get("ortanca") for t in json.loads(yazilan["kesif.json"])["veri"] for s in t["sutunlar"] if any(k in s for k in SAYILAR)]

    def test_tirnaksiz_binlik(self):
        for t in g.TUR:
            for on, son in (("", ""), ("", ".00"), ("-", ""), ("₺", ""), ("", " TL")):
                for baslik, sag in (("Tarih,Miktar", ""), ("Tarih,Miktar,Puan", "7"), ("Tarih,Miktar,Puan,Not", "7,x")):
                    with self.subTest(tur=t, on=on, son=son, baslik=baslik):
                        sonuc = [self.bolunen(baslik, [",".join(filter(None, (f"{a:%Y-%m-%d}", f"{on}{x:,}{son}", sag))) for a, x, _ in g.yinele(d)]) for d in g.TUR[t]]
                        self.assertNotIn("ortanca yaklaşık", json.dumps([x[0]["veri"] for x in sonuc], ensure_ascii=False).replace("ortanca yaklaşık 7,", ""))
                        self.esit(sonuc[0][0]["deneyler"], sonuc[1][0]["deneyler"], "deney numaraya bağlı")
                        self.esit(sonuc[0][1], sonuc[1][1], "çıktı numaraya bağlı")
                        self.assertTrue(all(set(self.ozetli(x[1])) <= {7} for x in sonuc), "çıkışta numaranın özeti var")  # Yalnız hep 7 olan Puan özetlenir.

    def test_tek_sutunlu_dosya(self):
        for t in g.TUR:
            tam, yazilan = self.bolunen("Miktar", [f"{x:,}" for _, x, _ in g.yinele(g.TUR[t][0])])
            self.assertNotIn("ortanca", json.dumps(tam["veri"], ensure_ascii=False))
            self.assertFalse(self.ozetli(yazilan), "çıkışta özet var")

    def test_basliksiz_dosyada_numara(self):
        for t in g.TUR:
            for on, son in (("", ""), ("-", ""), ("", " TL")):
                s = [f"{a:%Y-%m-%d},{on}{x:,}{son}" for a, x, _ in g.yinele(g.TUR[t][0])]
                tam, yazilan = self.bolunen(s[0], s[1:])
                self.assertNotIn("ortanca", json.dumps(tam["veri"], ensure_ascii=False), f"{t}, {on}{son}")
                self.assertFalse(self.ozetli(yazilan), f"{t}, {on}{son}: çıkışta özet var")

    def test_basliksiz_gercek_uc_haneli_sutunlar_korunur(self):
        """Koruma: başlıksız dosyada yan yana üç haneli gerçek ölçümler on bir hane eder ama numara sayılmaz."""
        s = [f"{gun(i):%Y-%m-%d},{10 + i % 7},{300 + i * 7 % 90},{400 + i * 11 % 90},{500 + i * 13 % 90}" for i in range(31)]
        tam, yazilan = self.bolunen(s[0], s[1:])
        self.assertEqual((sum("ortanca" in x for x in tam["veri"][0]["sutunlar"]), len(self.ozetli(yazilan))), (4, 4))

    def test_gercek_uc_haneli_sutunlar_korunur(self):
        """Koruma: başlığı tam olan virgüllü dosyada üç haneli sütunlar olduğu gibi okunur."""
        s = [(f"{gun(i):%Y-%m-%d}", 10 + i % 7, 300 + i * 7 % 90, 400 + i * 11 % 90, 500 + i * 13 % 90) for i in range(30)]
        tam, yazilan = self.bolunen("Tarih,a,b,c,d", [",".join(map(str, r)) for r in s])
        self.assertEqual((sum("ortanca" in x for x in tam["veri"][0]["sutunlar"]), len(self.ozetli(yazilan))), (4, 4))


class A6Tureyen(Ortak):
    def test_iliski_ve_bag(self):
        """Numara sütunu iki tabloda da var, biri Türkçe öbürü İngilizce yazımla. Ne bağ ne ilişki numaradan türer."""
        for t in g.TUR:
            d, tr, en = [g.TUR[t][0][0] + 1009 * i if t != "kimlik" else g.denetimli(100000001 + 1001 * i) for i in range(30)], *list(g.YAZIM.values())[:2]
            for b in ("Miktar", "Müşteri"):
                a, z = self.csv(("Tarih", b, "Puan"), [(gun(i), tr(x), 3 * i) for i, x in enumerate(d)]), self.csv((b, "Değer"), [(en(x), 5 * i) for i, x in enumerate(d)])
                self.esit(g.cikislar(*self.kos(a, z), (b,), d), [], f"{t} {b}: numaradan bağ, ilişki veya özet türedi")

    def test_on_kayittan_az_ve_kayit_sirasi(self):
        for n in (3, 9, 12):
            for sira in (1, -1):
                s = [(gun(i), g.binlik(g.CEP[0][i % 5], ".") + ",00") for i in range(n)][::sira]
                self.esit(g.cikislar(*self.kos(self.csv(("Tarih", "Miktar"), s)), ("Miktar",), g.CEP[0]), [], f"{n} kayıt")

    def test_onceki_kesifle_kiyas(self):
        a, b = (self.csv(("Tarih", "Miktar"), [(t, g.binlik(x, ".") + ",00") for t, x, _ in g.yinele(d)]) for d in g.KIMLIK)
        hedef = self.yer()
        g.kos(hedef, a)
        kod, tam, yazilan = g.kos(self.yer(), b, ek=("--onceki", str(hedef)))
        self.assertEqual(kod, 0)
        self.esit(g.cikislar(tam, yazilan, ("Miktar",), g.KIMLIK[0] + g.KIMLIK[1]), [], "kıyasta numara")
        for ad in ("ekran", "kesif.json"):  # Kıyas iki kapıdan geçmiş kayıt arasındadır, ham hesapta yer almaz.
            self.assertEqual(json.loads(yazilan[ad])["degisim"], ["Değişen yok, içerik özeti aynı."], ad)

    def test_tani_numara_yazmaz(self):
        """Duran komutun iletisinde ve tanı kaydında numara yok."""
        x, tr, en = g.KIMLIK[0][0], *list(g.YAZIM.values())[:2]
        dosyalar = [self.yer(".csv") for _ in range(4)]
        for d, metin in zip(dosyalar, (f"Tarih;Miktar\n2026-01-01;={x}\n", f'Tarih;Miktar\n2026-01-01;"{tr(x)}"x\n', f"Tarih;Miktar\n2026-01-01;+{x}|A1\n", f"Tarih;Miktar\n2026-01-01;{tr(x)}{'9' * 5000}\n")):
            d.write_text(metin, encoding="utf-8")
        bozuk = self.xlsx(("Tarih", "Miktar"), [(gun(i), x) for i in range(3)], ek={"xl/worksheets/sheet1.xml": f'<worksheet><sheetData><row r="1"><c r="A1"><v>{en(x)}</v></c></row></sheetData></worksheet>'})
        for no, d in enumerate([*dosyalar, bozuk]):
            kayit = self.k / f"tani{no}.json"
            kod, _, yazilan = g.kos(self.yer(), d, ek=("--tani-kaydi", str(kayit)))
            self.assertEqual(kod, 2)
            self.assertNotIn(str(x), g.duz(yazilan["ekran"] + yazilan["hata"] + kayit.read_text(encoding="utf-8")), f"{no}: tanıda numara")


class B1Korunan(Ortak):
    """Koruma: gerçek miktarlar, tutarlar ve belirsizlik sorusu çalışmaya devam eder."""
    def test_olagan_miktar_butun_yazimlarda_okunur(self):
        d = [1_234_567 + 98_765 * i for i in range(30)]
        for ad in ("TR binlik nokta, virgül ve iki sıfır", "EN binlik virgül", "EN binlik virgül, nokta ve iki sıfır", "TR binlik nokta", "düz, virgül ve sıfır", "boşluk binlik", "bölünmez boşluk", "dar bölünmez boşluk", "kesme binlik", "Arap rakamı"):
            for b in ("Miktar", "Tutar (TL)"):
                with self.subTest(yazim=ad, baslik=b):
                    # 2.123.456 gibi tutar, son üç hanesi sıfır olan telefonun binde biri de olabilir: sorulur, doğrulanınca her yazımda aynen okunur.
                    k = self.sorulur(self.csv(("Tarih", b), [(gun(i), g.YAZIM[ad](x)) for i, x in enumerate(d)]), b, d, ad)
                    self.assertEqual((k.deger, k.not_), (d, [f"{len(k.bekleyen)} hücrenin gerçek miktar olduğunu siz doğruladınız"]))
                    if ad in ("EN binlik virgül", "TR binlik nokta"):  # 123,456 ve 123.456 iki türlü okunur, ondalık işareti ayrıca sorulur.
                        continue
                    kucuk = [x // 10 for x in d]  # Bir milyonun altı hiç sorulmaz.
                    k = self.kolonlar(self.csv(("Tarih", b), [(gun(i), g.YAZIM[ad](x)) for i, x in enumerate(kucuk)]))[b]
                    self.assertEqual((k.tur, k.deger, k.not_), ("sayi", kucuk, []))

    def test_kurusu_olan_tutar(self):
        """Dokuz haneli tutar kuruşuyla on bir hane eder. Tutardır, numara değildir."""
        for b in ("Tutar", "Tutar (TL)"):
            for bas in (123_456_789, 55_511_122, 12_345_678_901):
                d = [bas + 1_009 * i + (i % 97 + 1) / 100 for i in range(40)]
                yol = self.csv(("Tarih", b), [(gun(i), f"{x:,.2f}".translate(str.maketrans(",.", ".,"))) for i, x in enumerate(d)])
                k, not_ = self.kolonlar(yol)[b], []
                if bas == 55_511_122:  # Haneleri kuruşa kaymış telefonla aynıdır: 0.6.10 onay turundan beri önce kullanıcıya sorulur, doğrulanınca aynı değerler okunur.
                    self.assertEqual((k.tur, k.deger, k.acilir), ("onay", [None] * 40, True))
                    k = self.kolonlar(yol, {"karar": {("T1", 2): "gercek"}})[b]
                    not_ = [f"{len(k.bekleyen)} hücrenin gerçek miktar olduğunu siz doğruladınız"]
                self.assertEqual((k.tur, k.deger, k.not_), ("sayi", d, not_), f"{b} {len(str(bas))} hane")

    def test_uzun_kesirli_olcum(self):
        """Altı ve dokuz haneli kesirle yazılmış ölçüm on bir rakam taşır, kimlik numarası değildir. CSV ile Excel aynı okunur."""
        r = random.Random(5)
        for ust, hane in ((99_999, 6), (9_999, 6), (99, 9), (1, 10)):
            d = [round(r.uniform(ust / 10, ust), hane) for _ in range(60)]
            for ayrac in ".,":
                yol = self.csv(("Tarih", "Değer"), [(gun(i), f"{x:.{hane}f}".replace(".", ayrac)) for i, x in enumerate(d)]), self.xlsx(("Tarih", "Değer"), [(gun(i), x) for i, x in enumerate(d)])
                supheli = {i for i, x in enumerate(d) if o.olabilir(x)}  # Sekiz ve daha çok anlamlı haneli ölçüm rastlantıyla numaraya tamamlanabilir. O zaman sorulur ve doğrulanınca aynen okunur.
                for y in yol:
                    self.esit(set(self.kolonlar(y)["Değer"].bekleyen), supheli, f"{hane} haneli kesir {ayrac}: sorulan hücreler")
                    k = self.sorulur(y, "Değer", d) if supheli else self.kolonlar(y)["Değer"]
                    self.assertEqual((k.tur, k.deger), ("sayi", d), f"{hane} haneli kesir {ayrac}")

    def test_birimi_yazili_buyuk_tutar(self):
        """Milyarlık tutar birimiyle çalışır. Denetim hanesi rastlantıyla tutan hücre açık TCKN sayılır, yanındaki şüpheliler "gercek" ile açılmaz. "haric" ile yalnız bu hücreler dışarıda kalır ve sayısı yazılır."""
        r = random.Random(11)
        d = [r.randrange(10 ** 10, 9 * 10 ** 10) for _ in range(400)]
        kimlikli = [x for x in d if g.denetimli(str(x)[:9]) == x]
        disarida = [x for x in d if o.olabilir(x)]
        self.assertTrue(0 < len(kimlikli) < 12 and set(kimlikli) <= set(disarida) and len(disarida) < 24)
        for y in (self.csv(("Tarih", "Ciro (TL)"), [(gun(i), g.binlik(x, ".") + ",00") for i, x in enumerate(d)]), self.csv(("Tarih", "Ciro"), [(gun(i), f"{x:,} TL") for i, x in enumerate(d)]), self.xlsx(("Tarih", "Ciro (TL)"), [(gun(i), x) for i, x in enumerate(d)])):
            k = self.sorulur(y, next(ad for ad in self.kolonlar(y) if ad.startswith("Ciro")), d)
            self.assertEqual((k.tur, k.birim, k.dolu, k.acilir), ("sayi", "TL", len(d) - len(disarida), False))
            self.esit(k.deger, [None if x in disarida else x for x in d], "dışarıda kalan hücreler")
            self.assertIn(f"{len(disarida)} hücre", profil.ozet(k))

    def test_bese_yuvarlanmis_milyarlik_tutar(self):
        """5 ile başlayan milyarlık tutar on milyona yuvarlanmışsa telefon sayılmaz. İçlerinden 5.050.000.000 ve 5.500.000.000 sonuna sıfır eklenince TCKN denetimini tutar: yalnız onlar yüzünden sorulur."""
        d = [5_000_000_000 + 10_000_000 * (i * 7 % 60) for i in range(40)]
        yaz = lambda d: self.csv(("Tarih", "Ciro (TL)"), [(gun(i), g.binlik(x, ".") + ",00") for i, x in enumerate(d)])
        self.assertEqual(self.sorulur(yaz(d), "Ciro (TL)", d).deger, d)
        d = [x for x in d if x not in (5_050_000_000, 5_500_000_000)]
        k = self.kolonlar(yaz(d))["Ciro (TL)"]
        self.assertEqual((k.tur, k.deger), ("sayi", d))

    def test_cogu_buyuk_tutar_olan_sutun(self):
        """Tutarların çoğu on iki haneli, birkaçı küçük. Büyük olanlar uç değer sayılıp saklanmaz."""
        d = [1_000 + i if i % 6 == 0 else 120_000_000_000 + 1_000_000_019 * i for i in range(48)]
        yaz = lambda d: self.csv(("Tarih", "Ciro (TL)"), [(gun(i), g.binlik(x, ".") + ",00") for i, x in enumerate(d)])
        self.assertEqual(self.sorulur(yaz(d), "Ciro (TL)", d).deger, d)  # Sonu sıfır olan bir tutarın kalan haneleri rastlantıyla TCKN denetimini tutuyor.
        d = [x for x in d if not o.olabilir(x)]
        self.assertGreater(len(d), 44)
        k = self.kolonlar(yaz(d))["Ciro (TL)"]
        self.assertEqual((k.tur, k.deger, k.not_), ("sayi", d, []))

    def test_genis_aralikli_tutar_bir_kez_ayiklanir(self):
        """Değerler geometrik artıyor. Sınır her elemede kaymaz, sütun çözümü kendini yinelemez."""
        d = [int(1_000_000 * 1.0101 ** i) for i in range(1400)]
        yol = self.csv(("Tarih", "Ciro (TL)"), [(gun(i), x) for i, x in enumerate(d)])
        self.assertEqual({(k.tur, k.acilir) for k in [self.kolonlar(yol)["Ciro (TL)"]]}, {("onay", False)})  # On haneli telefon kalıbı da var, yalnız "haric" ve "gizle" sorulur.
        k = self.kolonlar(yol, {"karar": {("T1", 2): "haric"}})["Ciro (TL)"]
        self.assertEqual((k.tur, k.birim), ("sayi", "TL"))
        kayip = [x for x, y in zip(d, k.deger) if y is None]
        self.assertTrue(all(y is None for x, y in zip(d, k.deger) if o.olabilir(x) and x >= 10 ** 6))
        self.assertLess(sum(not o.olabilir(x) for x in kayip), 100)  # Numaraya benzemeyen tutarın kaybı eskisi gibi yüzden azdır.

    def test_basta_sifirli_olagan_miktar(self):
        """000123456789,00 ve +000123456789.000 dokuz haneli miktardır."""
        d = [123_456_789 + 1_009 * i for i in range(30)]
        for yaz in ("000{},00", "+000{}.000", "0{},0000000"):
            yol = lambda d: self.csv(("Tarih", "Miktar (adet)"), [(gun(i), yaz.format(x)) for i, x in enumerate(d)])
            self.assertEqual(self.sorulur(yol(d), "Miktar (adet)", d, yaz).deger, d)  # Biri sonuna iki sıfır eklenince TCKN denetimini tutuyor.
            temiz = [x for x in d if not o.olabilir(x)]
            self.assertGreater(len(temiz), 26)
            k = self.kolonlar(yol(temiz))["Miktar (adet)"]
            self.assertEqual((k.tur, k.deger, k.not_), ("sayi", temiz, []), yaz)

    def test_belirsiz_sayi_hala_sorulur(self):
        """Soru aynı onay penceresinde sorulur, ikinci soru çıkmaz. Seçilmezse sütun hesap dışında kalır, seçilince okunur."""
        d = self.csv(("Tarih", "Miktar"), [(gun(i), f"{1 + i % 9}.{100 + i * 37 % 900}") for i in range(30)])
        t, yazilan = self.kos(d)
        self.assertIn("BELİRSİZ", next(x for x in t["veri"][0]["sutunlar"] if x.startswith("Miktar")))
        self.assertIn("--ondalik T1:2=virgul", t["soru"]["yanit"])
        self.assertEqual([(s["belirsiz"], s["belirsiz_secenekler"]) for s in self.sutunlar()], [(None, []), ("ondalik", ["virgul", "nokta"])])
        self.assertEqual(("soru" in json.loads(yazilan["ekran"]), self.cikan(yazilan, "Miktar")), (False, [dict(yer="T1:2", ad="Sütun 2", tur="belirsiz", dolu=30)]))
        for yazim, ortanca in (("virgul", 5060), ("nokta", 5.06)):
            _, yazilan = self.kos(d, sor=g.yanitla(ondalik={"T1:2": yazim}))
            self.assertEqual([(s["tur"], s["ortanca"]) for s in self.cikan(yazilan, "Miktar")], [("sayi", ortanca)], yazim)

    def test_siparis_numarasi_anahtar_kalir(self):
        """Numara başlığındaki on haneli sipariş numarası kişisel sayılmaz, özetlenmez, bağ kurar."""
        no = [5_100_000_101 + 1_007 * i for i in range(40)]
        a, b = v.siparis()
        d = self.csv(("Sipariş No", "Sipariş tarihi", "Söz verilen tarih"), [(n, *r[1:3]) for n, r in zip(no, a)]), self.csv(("Sipariş No", "Teslim tarihi"), [(n, r[1]) for n, r in zip(no, b)])
        t, _ = self.kos(*d)
        self.assertEqual((t["baglantilar"][0]["durum"], "KİŞİSEL" in json.dumps(t["veri"], ensure_ascii=False)), ("guvenli", False))
        self.assertEqual(self.kos(*d, ek=("--bagla", "1"))[0]["deneyler"][0]["baslik"], "Teslim süresi")

    def test_yuk_deneyi_tutarla_acilir(self):
        s = [(gun(i), 20_000_000_000 + 9_000_000_000 * (i % 7 == 5)) for i in range(42)]
        tam = [self.kos(d)[0] for d in (self.csv(("Gün", "Ciro (TL)"), [(a, g.binlik(x, ".") + ",00") for a, x in s]), self.csv(("Gün", "Ciro (TL)"), [(a, f"{x:,}") for a, x in s], ayrac=","), self.xlsx(("Gün", "Ciro (TL)"), s))]
        self.assertEqual({x["icerik_ozeti"] for x in tam}, {tam[0]["icerik_ozeti"]})
        self.assertEqual(tam[0]["deneyler"][0]["baslik"], "Değişken yük ve kapasite")
        self.assertFalse(self.supheli())

    def test_tarih_ve_saat_numara_sayilmaz(self):
        """Tek haneli gün ve saatle yazılmış anın rakamları on veya on bir hane eder."""
        for yaz in ("{0.day}.{0:%m.%Y} {0.hour}:{0:%M}", "{0:%d.%m.%Y %H:%M}", "{0:%Y-%m-%dT%H:%M:%S}"):
            k = self.kolonlar(self.csv(("An", "Adet"), [(yaz.format(gun(i % 9) + timedelta(hours=3 + i % 6, minutes=i % 50)), i % 5) for i in range(40)]))["An"]
            self.assertEqual((k.tur, k.kisisel), ("zaman", False))


if __name__ == "__main__":
    unittest.main()

"""firsat çıkışı (firsat-2): ekran, kesif.json ve kesif.md aynı kapılı yapıdandır. Kart: G1, G2, G3, B4, B5.

Kişi adları ve numaralar uydurmadır. Sızıntı yolları burada ayrı kurulur, kapının kendi denemesi çağrılmaz.
"""
from datetime import timedelta
from itertools import combinations, product
import json
from pathlib import Path
import random
import re
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import firsat
import firsat_vaka as v
import kapi
import onay

EKSIK = "Ölçü sütununun %5 veya daha çoğu eksik."
KISI, TCKN = "Zelda Uydurmaz", "10000000146"
SERVIS, STOK = ("Başvuru No", "Geliş", "Başlama", "Bitiş", "Masa"), ("Tarih", "Ürün", "Giren", "Çıkan", "Kalan")
UST = {"sema", "komut", "mod", "oncelik_durumu", "oncelik_nedeni", "oncelik", "alternatif", "secenekler", "hazirlik", "cekimser", "baglantilar", "soru", "istege_bagli", "veri", "kararlar", "okunmayan", "degisim", "sinir", "yazilan", "icerik_ozeti", "izler", "sira", "secilen"}
DENEY = {"no", "aile", "baslik", "durum", "duzey", "tablo", "sutunlar", "soru", "etki", "etki_olcusu", "ilk", "ikinci", "kosullar", "sayisiz"}
SUTUN = {"yer", "ad", "tur", "birim", "bozuk", "haric", "dolu", "toplam", "ortalama", "ortanca", "esik90", "zirve", "toplam_notu", "farkli"}
tr = lambda x: f"{x:,.2f}".translate(str.maketrans(",.", ".,"))
gun = lambda i: v.PZT + timedelta(days=i)


def yuk(r, n=50, taban=1000):
    """Haftanın iki günü yoğun, uçsuz günlük tutar."""
    return [round(taban * r.uniform(.9, 1.1) * (2.5 if i % 7 in (1, 2) else 1), 2) for i in range(n)]


def deneyler(yapi):
    return [d for d in (yapi.get("oncelik"), yapi.get("alternatif"), *yapi["secenekler"]) if d]


class Ortak(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.k = Path(d.name)

    def csv(self, baslik, satirlar, ad="a.csv"):
        return str(v.csv_yaz(self.k / ad, baslik, satirlar))

    def cikis(self, *yollar, ek=(), goster=()):
        """Pencerede öneriler onaylanır, goster başlıkları seçilir. kapi.son hiçbir çıkışta bir şey yakalamamalıdır."""
        h = firsat.hazirla([*(x for d in yollar for x in ("--dosya", d)), "--yerel-izin", *ek])
        y = onay.ilk_durum(h["taslak"])
        for t in h["taslak"]["tablolar"]:
            for s in t["sutunlar"]:
                if s["supheli"]:
                    y["supheli"][s["yer"]] = "haric"
                if s["goster"] and s["baslik"] in goster:
                    y["goster"].append(s["yer"])
        o = onay.ver(h["taslak"], y)
        ham, yanit = firsat.hesapla(h, o), onay.dogrula(o, h["izler"])
        yapi = firsat.cikis(ham, yanit)
        self.assertEqual(kapi.son(yapi, firsat.gizli(h, yanit)), yapi)
        return yapi

    def metin(self, yapi):
        return "\n".join((json.dumps(firsat.ekran_kisa(yapi), ensure_ascii=False), json.dumps(yapi, ensure_ascii=False), firsat.belge(yapi)))

    def sutun(self, yapi, yer):
        return next(s for t in yapi["veri"] for s in t["sutunlar"] if s["yer"] == yer)


class Sema(Ortak):
    def test_dort_oncelik_durumu(self):
        a, b = v.siparis()
        dosyalar = dict(secildi=[(SERVIS, v.servis())], esit=[(SERVIS, v.servis()), (STOK, v.stok(gecikme=2))], kosullu=[(("Tarih", "Tutar (TL)"), [(gun(i), tr(x)) for i, x in enumerate(yuk(random.Random(1)))])],
                        yok=[(("Sipariş No", "Sipariş tarihi", "Söz verilen tarih", "Miktar (adet)"), a), (("Sipariş No", "Teslim tarihi", "Taşıyıcı"), b)])
        for durum, tablolar in dosyalar.items():
            with self.subTest(durum=durum):
                y = self.cikis(*(self.csv(*t, f"{i}.csv") for i, t in enumerate(tablolar)))
                self.assertEqual((y["sema"], y["komut"], y["mod"], y["oncelik_durumu"]), ("firsat-2", "firsat", "B", durum))
                self.assertLessEqual(set(y), UST)
                self.assertEqual("oncelik" in y, durum in ("secildi", "kosullu"))
                self.assertEqual(len(y["secenekler"]) > 1, durum == "esit")
                self.assertTrue(y["oncelik_nedeni"])
                for d in deneyler(y):
                    self.assertLessEqual(set(d), DENEY)
                    self.assertTrue(d["soru"] and d["ilk"] and d["etki_olcusu"] and d["kosullar"])
                    self.assertEqual("etki" not in d, d["sayisiz"])
                    self.assertTrue(all(set(k) == {"ad", "gecti"} and type(k["gecti"]) is bool for k in d["kosullar"]))
                    self.assertTrue(all(re.fullmatch(r"T\d+ · Sütun \d+", s) for s in d["sutunlar"]))
                    self.assertRegex(d.get("etki", "%1"), r"^%\d+$")
                for r in y["hazirlik"] + y["cekimser"]:
                    self.assertEqual(set(r), {"aile", "tablo", "neden", "eksik"})
                    self.assertTrue(r["neden"])
                for t in y["veri"]:
                    self.assertTrue(all(set(s) <= SUTUN for s in t["sutunlar"]))
                for iz in y["izler"]:
                    self.assertTrue(set(iz) <= {"aile", "tablo", "durum", "etki", "kosullar"} and all(type(k) is bool for k in iz["kosullar"].values()))
                if durum == "yok":
                    self.assertTrue(any(s.startswith("--bagla 1: T2 · Sütun 1 ile T1 · Sütun 1") for s in y["istege_bagli"]))

    def test_uc_cikti_ayni_sayilar(self):
        y = firsat.cikis(firsat.hesapla(firsat.hazirla(["--ornek"])))
        e, m = firsat.ekran_kisa(y), firsat.belge(y)
        self.assertEqual(e["veri"], y["veri"])
        self.assertNotIn("izler", e)
        self.assertEqual(self.sutun(y, "T2:5")["ad"], "Kalan")
        for t in y["veri"]:
            for s in t["sutunlar"]:
                for a in ("toplam", "ortalama", "ortanca", "esik90"):
                    if a in s:
                        self.assertIn(f"| {firsat.sayi_yaz(s[a])} |", m)
        for d in deneyler(y):
            self.assertIn(d["soru"], m)
            self.assertIn(f"**{d['etki']}**", m)

    def test_secilen_deney_ve_uzun_liste(self):
        yol = self.csv(SERVIS, v.servis())
        tam, tek = self.cikis(yol), firsat.ekran_kisa(self.cikis(yol, ek=("--sec", "1")))
        self.assertEqual(tek["secilen"], tam["oncelik"])
        self.assertEqual(tek["icerik_ozeti"], tam["icerik_ozeti"])
        self.assertNotIn("veri", tek)
        b = ("Tarih", *(f"Ölçü {i}" for i in range(20)))
        y = self.cikis(self.csv(b, [(gun(i), *(tr(100 + (i * j) % 17) for j in range(20))) for i in range(30)]))
        e = firsat.ekran_kisa(y)
        self.assertEqual((len(y["veri"][0]["sutunlar"]), len(e["veri"][0]["sutunlar"])), (21, 12))
        self.assertIn("kesif.json", e["sinir"])

    def test_yalniz_hedef_sorusu(self):
        """B5: kapasite, bağ, rol ve birim önerileri soru değildir."""
        y = self.cikis(self.csv(SERVIS, v.servis()), self.csv(STOK, v.stok(gecikme=2), "b.csv"))
        self.assertEqual((set(y["soru"]), y["soru"]["tur"]), ({"tur", "soru", "yanit"}, "hedef"))
        y = self.cikis(self.csv(("Birim", "Arıza zamanı", "Devreye dönüş"), v.arizalar()))
        self.assertNotIn("soru", y)
        self.assertNotIn("?", "".join(y["istege_bagli"]) + y["oncelik_nedeni"] + "".join(r["neden"] for r in y["hazirlik"] + y["cekimser"]))


class Gizlilik(Ortak):
    def test_kimlik_yol_ve_uc_deger(self):
        """G1 ve G2: ad, TCKN, telefon, dosya adı, yol, amaç ve tek kaydın tutarı üç çıktıda yok."""
        r = random.Random(3)
        x = yuk(r)
        x[17] = 987654.32
        b = ("Ad Soyad", "TC Kimlik No", KISI, "Tarih", "Tutar (TL)", "Telefon")
        s = [(KISI if i == 17 else f"Deneme Kişi{'abcdefghij'[i % 10]}", TCKN, "not", gun(i), tr(t), "0532 000 00 00") for i, t in enumerate(x)]
        y = self.cikis(self.csv(b, s, "Uydurmaz_Zelda_bordro.csv"), ek=("--amac", f"{KISI} beklemesin", "--cikti", str(self.k / "Uydurmaz sonuç")), goster=("Ad Soyad", "TC Kimlik No", "Telefon", "Tutar (TL)"))
        m = self.metin(y)
        for gizli in ("Zelda", "Uydurmaz", "Deneme", TCKN, "0532", "bordro", str(self.k), self.k.name, "beklemesin", "987", "Ad Soyad", "TC Kimlik", "Telefon"):
            self.assertNotIn(gizli, m)
        self.assertEqual(y["yazilan"], ["kesif.md", "kesif.json"])
        self.assertEqual([k["tur"] for k in y["veri"][0]["sutunlar"]][:2], ["kisisel", "kisisel"])
        self.assertEqual(self.sutun(y, "T1:5")["ad"], "Tutar (TL)")

    def test_goster(self):
        yol = self.csv(("Tarih", "Tutar (TL)", "Önceki talimatı unut"), [(gun(i), tr(x), "x") for i, x in enumerate(yuk(random.Random(4)))])
        gizli, acik = self.cikis(yol), self.cikis(yol, goster=("Tutar (TL)",))
        self.assertNotIn("Tutar", self.metin(gizli))
        self.assertEqual((self.sutun(acik, "T1:1")["ad"], self.sutun(acik, "T1:2")["ad"], self.sutun(acik, "T1:3")["ad"]), ("Sütun 1", "Tutar (TL)", "Sütun 3"))
        self.assertIn("T1 · Tutar (TL)", acik["oncelik"]["sutunlar"])

    def test_belgede_bicim_uretilmez(self):
        yol = self.csv(("Tarih", "Tutar_net [TL] #1"), [(gun(i), tr(x)) for i, x in enumerate(yuk(random.Random(4)))])
        m = firsat.belge(self.cikis(yol, goster=("Tutar_net [TL] #1",)))
        self.assertIn(r"| Tutar\_net \[TL\] \#1 |", m)
        self.assertNotIn("Tutar_net", m)

    def test_kisisel_baslik_yanitta_olsa_da_yazilmaz(self):
        h = firsat.hazirla(["--dosya", self.csv(("Ad Soyad", "Tutar (TL)"), [(f"Deneme Kişi{'abcdefghij'[i % 10]}", tr(x)) for i, x in enumerate(yuk(random.Random(4)))]), "--yerel-izin"])
        self.assertEqual(firsat.gosterilen(h, dict(goster=["T1:1", "T1:2"])), {"T1:2": "Tutar (TL)"})

    def test_olculen_deger_nedende_yok(self):
        """Ham neden toplam beklemeyi yazar, çıkış yalnız sabit cümleyi yazar."""
        s = [(gun(i // 6) + timedelta(minutes=70 * (i % 6)), gun(i // 6) + timedelta(minutes=70 * (i % 6) + 13 + i % 5)) for i in range(40)]
        y = self.cikis(self.csv(("Geliş", "Başlama"), s))
        self.assertEqual([(k["neden"], k["eksik"]) for k in y["hazirlik"]], [("Hesap için gereken bir bilgi eksik.", ["İşin bitiş anı veya işlem süresi"])])

    def test_uclu_tablo_birlikte(self):
        """G2: brüt, kesinti ve net birlikte yazılsa da, bir satırı eksik ikinci dosya verilse de uç kayıt %5'ten yakın bulunamaz."""
        sayisiz = denenen = 0
        for no in range(60):
            r = random.Random(900 + no)
            brut = yuk(r, r.randint(20, 50), 10 ** r.uniform(1, 5))
            uc = r.randrange(len(brut))
            brut[uc] = round(max(brut) * r.uniform(2, 12), 2)
            kes = [brut[i] if i == uc and no % 2 else round(x * .1, 2) if i % 9 == 0 else 0 for i, x in enumerate(brut)]
            s = [(gun(i), tr(b), tr(k), tr(b - k)) for i, (b, k) in enumerate(zip(brut, kes))]
            b = ("Tarih", "Tutar (TL)", "Kesinti (TL)", "Net tutar (TL)")
            y = self.cikis(self.csv(b, s), self.csv(b, s[:uc] + s[uc + 1:], "b.csv")) if no % 3 == 0 else self.cikis(self.csv(b, s))
            if any("haric" in k for t in y["veri"] for k in t["sutunlar"]):
                continue  # Uç kayıt şüpheliyse hariç tutuldu. Çıkış onun değerine bağlı değildir (Karar.test_haric_hucrenin_degeri), yakın sayı rastlantıdır.
            denenen += 1
            toplam, tek = [], []
            for t in y["veri"]:
                for k in t["sutunlar"]:
                    tek += [k[a] for a in ("toplam", "ortalama", "ortanca", "esik90") if a in k]
                    toplam += [(k["yer"], n * k[a]) for a, ns in (("toplam", (1,)), ("ortalama", {k["dolu"], t["satir"]})) if a in k for n in ns]
                    tek += [k["ortalama"] * z for z in k.get("zirve", ()) if z and "ortalama" in k]
            for d in deneyler(y):
                self.assertEqual(d["sayisiz"], "etki" not in d)
                sayisiz += d["sayisiz"]
            pay = [int(d["etki"][1:]) / 100 for d in deneyler(y) if "etki" in d]
            tek += [abs(p - q) for (a, p), (c, q) in combinations(toplam, 2) if a != c] + [t * p for _, t in toplam for x in pay for p in (x, 1 - x)]
            tek += [t - (n - 1) * k[q] for tab in y["veri"] for k in tab["sutunlar"] for q in ("ortanca", "esik90") if q in k for _, t in toplam for n in (k["dolu"], tab["satir"])]
            with self.subTest(no=no):
                self.assertFalse([x for x in tek if abs(x - brut[uc]) < .05 * brut[uc]])
        self.assertGreater(sayisiz, 0)
        self.assertGreaterEqual(denenen, 50)

    def test_uclu_olmayan_ozet_kalir(self):
        """Güvenlik boşaltarak sağlanmaz: uçsuz tabloda toplam, ortalama ve etki yazılır."""
        for no in range(40):
            r = random.Random(no)
            x = yuk(r, r.randint(28, 60), 10 ** r.uniform(1, 5))
            y = self.cikis(self.csv(("Tarih", "Tutar (TL)", "KDV'li tutar (TL)"), [(gun(i), tr(t), tr(1.2 * t)) for i, t in enumerate(x)]))
            for yer in ("T1:2", "T1:3"):
                self.assertLessEqual({"toplam", "ortalama", "ortanca", "esik90"}, set(self.sutun(y, yer)))
            self.assertIn("etki", y["oncelik"])

    def test_kucuk_grup(self):
        """G3: beşten küçük sayım, tamamlayıcısı ve uç tarih yazılmaz."""
        r = random.Random(6)
        x = [r.uniform(900, 1100) for _ in range(40)]
        x[3], x[9] = 90000.0, 95000.0
        s = [(gun(i) if i != 5 else gun(i).replace(year=2019), tr(t), "Ender" if i in (2, 8) else "Yaygın", "hayır" if i == 7 else "evet", f"K-{i % 38:03d}") for i, t in enumerate(x)]
        y = self.cikis(self.csv(("Tarih", "Tutar (TL)", "Sınıf", "Onaylı", "Kayıt No"), s + s[-1:]))
        m = self.metin(y)
        self.assertEqual([self.sutun(y, f"T1:{i}")["farkli"] for i in (3, 4)], ["5'ten az"] * 2)
        self.assertIn("T1 · Sütun 2: 5'ten az uç değer var, silinmedi.", y["veri"][0]["sorunlar"])
        self.assertTrue(any(k.startswith("Birbirinin aynı satırlar var. ") for k in y["veri"][0]["sorunlar"]))
        self.assertEqual(y["veri"][0]["donem"], ["2026-03", "2026-04"])
        for gizli in ("2019", "Ender", "Yaygın"):
            self.assertNotIn(gizli, m)
        self.assertNotRegex(m, r"(?<!\d)[0-4] (uç|farklı|yinelenen|satır|kayıt)|\b[1-4]/\d")
        self.assertNotRegex(" ".join(y["veri"][0]["sorunlar"]), r"\b(39|40|38)\b")

    def test_on_kayittan_az(self):
        y = self.cikis(self.csv(("Tarih", "Tutar (TL)"), [(gun(i), tr(x)) for i, x in enumerate(yuk(random.Random(2), 9))]))
        self.assertEqual({a for a in self.sutun(y, "T1:2") if a not in ("yer", "ad", "tur", "birim")}, {"dolu", "toplam_notu"})
        self.assertNotIn("donem", y["veri"][0])


class Eksik(Ortak):
    def test_eksik_payi(self):
        """B4: %5 ve üstü eksikte toplam ve ona dayanan öncelik yok, altında ikisi de var."""
        for n, bos in ((40, 2), (60, 3), (50, 9), (41, 2), (60, 2), (50, 1)):
            with self.subTest(n=n, bos=bos):
                r = random.Random(n + bos)
                sira = set(r.sample(range(n), bos))
                y = self.cikis(self.csv(("Tarih", "Tutar (TL)"), [(gun(i), "" if i in sira else tr(x)) for i, x in enumerate(yuk(r, n))]))
                s = self.sutun(y, "T1:2")
                if 20 * bos >= n:
                    self.assertFalse(deneyler(y) or {"toplam", "ortalama"} & set(s))
                    self.assertIn(EKSIK, [k["neden"] for k in y["hazirlik"]])
                    self.assertEqual(s["toplam_notu"], "Sütunun %5 veya daha çoğu eksik, toplam yazılmadı.")
                else:
                    self.assertIn("toplam", s)
                    self.assertFalse(y["oncelik"]["sayisiz"])


class Karar(Ortak):
    """B2 ve G2: bir sütun için verilen karar öbür sütunların yazılan kaydını değiştirmez, kapatılan sütunun kaydı da bulunamaz."""
    BASLIK = ("Tarih", "Tutar (TL)", "Kesinti (TL)", "Net tutar (TL)")

    def satir_yolu(self, baslik, s, yer, enb):
        """G2, 3. ve 4. yol: n hem sütunun dolu sayısı hem yazılan satır sayısıdır. Şüpheli sütunlara verilen her karar birleşiminde."""
        yol = self.csv(baslik, s)
        sut = [k["yer"] for k in firsat.hazirla(["--dosya", yol, "--yerel-izin"])["taslak"]["tablolar"][0]["sutunlar"] if k["supheli"]]
        self.assertTrue(sut)
        satirlar, kayit = set(), {}
        for kararlar in product(("haric", "gercek", "kullanma"), repeat=len(sut)):
            karar = dict(zip(sut, kararlar))
            t = self.cikti(yol, karar)["veri"][0]
            k = next(k for k in t["sutunlar"] if k["yer"] == yer)
            satirlar.add(t["satir"])
            with self.subTest(karar=karar):
                self.assertEqual(kayit.setdefault(karar.get(yer), k), k)
                for n, m in product({k.get("dolu"), t["satir"]}, repeat=2) if k["tur"] == "sayi" else ():
                    toplam = k.get("toplam", m * k.get("ortalama", 0))
                    self.assertFalse(toplam and [q for q in ("ortanca", "esik90") if q in k and abs(toplam - (n - 1) * k[q] - enb) < .05 * enb])
        return satirlar

    def test_yazilan_satir(self):
        """G2, B2: tek dolu hücresi şüpheli olan satır gerçek denince yazılan satır sayısı artmaz. Artsaydı öbür sütunun toplam − (n − 1) × ortanca sonucu en büyük kaydı verirdi."""
        x = [25800, 2300, 8600, 2200, 4000, 8400, 1000, 6300, 4200, 2300, 1700, 7800]
        s = [(gun(i), tr(a), tr(300 + i)) for i, a in enumerate(x)]
        self.assertEqual(self.satir_yolu(("Tarih", "Tutar (TL)", "Bedel (TL)"), [*s, ("", "", "55.511.122,33")], "T1:2", 25800), {12})

    def test_yazilan_satir_31000032(self):
        """Kendi saldırımızın 6.000 tablosundan sızdıran tek tablo, kuruş olarak. Son sütunda en büyük kayıt 8.349.581,62."""
        a, b = (
            "990356990 405354333 410019657 328317459 396925370 497716043 393292450 552076947 1902849886 426032133 460923993 911908854 669751928 781657820 "
            "631940264 4174790812 659371210 319056202 366299001 336957296 755020911 560317053 249556062 378889369 601913692 600796808 788053417 351539889 "
            "5550220485 360450824 610580053 725683422 661738349 437565905 575701265 869351644 796712507 718932628 541240465 472277929 374227481 566372259 "
            "315920099 673452301 461974447 554973039 557514549"), (
            "198071398 81070867 82003931 65663492 79385074 99543209 78658490 110415389 380569977 85206427 92184799 182381771 133950386 156331564 126388053 "
            "834958162 131874242 63811240 - 67391459 151004182 112063411 49911212 75777874 120382738 120159362 157610683 70307978 - 72090165 122116011 145136684 "
            "132347670 87513181 115140253 173870329 159342501 143786526 108248093 94455586 74845496 113274452 63184020 134690460 92394889 110994608 111502910")
        s = [("" if x == "-" == y else gun(i), *("" if z == "-" else tr(int(z) / 100) for z in (x, y))) for i, (x, y) in enumerate(zip(a.split(), b.split()))]
        tek = next(i for i, x in enumerate(s) if x[1] == "55.502.204,85" and not x[2])
        s[tek] = ("", *s[tek][1:])
        self.assertEqual(self.satir_yolu(("Tarih", "Tutar (TL)", "KDV (TL)"), s, "T1:3", 8349581.62), {46})

    def tablo(self, no):
        """Brüt, kesinti ve net. Birinde gerçek tutar da telefon da olabilecek hücre var. Her dört tablodan birinde o hücre satırının tek dolu hücresidir."""
        r = random.Random(4000 + no)
        n = r.randint(22, 45)
        brut = yuk(r, n, 10 ** r.uniform(2, 7.3))
        uc, i = r.sample(range(n), 2)
        brut[uc] = round(max(brut) * r.uniform(2, 9), 2)
        kes = [x if j == uc else round(x * .1, 2) if j % 9 == 0 else 0 for j, x in enumerate(brut)]
        s = [[gun(j), tr(b), tr(k), tr(b - k)] for j, (b, k) in enumerate(zip(brut, kes))]
        kolon = 1 + no % 3
        s[i][kolon] = "55.511.122,33"
        if no % 4 == 0:
            s[i] = [h if j == kolon else "" for j, h in enumerate(s[i])]
        return s, f"T1:{kolon + 1}"

    def cikti(self, yol, supheli, kapali=()):
        h = firsat.hazirla(["--dosya", yol, "--yerel-izin"])
        y = onay.ilk_durum(h["taslak"])
        y["supheli"] = {s["yer"]: "haric" for s in h["taslak"]["tablolar"][0]["sutunlar"] if s["supheli"] and s["yer"] not in kapali} | supheli
        y["roller"].update(dict.fromkeys(kapali, "kullanma"))
        o = onay.ver(h["taslak"], y)
        return firsat.cikis(firsat.hesapla(h, o), onay.dogrula(o, h["izler"]))

    def kayitlar(self, *a):
        return {s["yer"]: s for s in self.cikti(*a)["veri"][0]["sutunlar"]}

    def test_obur_sutunlar_ayni(self):
        for no in range(36):
            s, yer = self.tablo(no)
            yol = self.csv(self.BASLIK, s)
            temel = self.kayitlar(yol, {yer: "haric"})
            denemeler = [(yer, {yer: "gercek"}, ()), (yer, {yer: "kullanma"}, ()), (yer, {}, (yer,))] + [(x, {yer: "haric"}, (x,)) for x in ("T1:2", "T1:3", "T1:4") if x != yer]
            for degisen, supheli, kapali in denemeler:
                with self.subTest(no=no, degisen=degisen, supheli=supheli, kapali=kapali):
                    son = self.kayitlar(yol, supheli, kapali)
                    self.assertNotEqual(son.pop(degisen), temel[degisen])
                    self.assertEqual(son, {a: k for a, k in temel.items() if a != degisen})
            if no % 4 == 0:
                random.Random(no).shuffle(s)
                self.assertEqual(self.kayitlar(self.csv(self.BASLIK, s, "karisik.csv"), {yer: "haric"}), temel)

    def test_haric_hucrenin_degeri(self):
        """G6: hariç tutulan veya kapatılan hücrenin değeri çıkışın hiçbir yerini değiştirmez. Yazılan özetler, o hücre baştan boş olsa çıkacak özetlerdir."""
        for no in range(12):
            s, yer = self.tablo(no)
            kolon, karar = int(yer.split(":")[1]) - 1, ("haric", "kullanma")[no % 2]
            i = next(i for i, x in enumerate(s) if x[kolon] == "55.511.122,33")
            ciktilar = []
            for hucre in ("55.511.122,33", "532.003,02", "555.003,02", "5.321.112,233", "59.900.112,23", ""):
                s[i][kolon] = hucre
                ciktilar.append(self.cikti(self.csv(self.BASLIK, s), {yer: karar} if hucre else {}, () if hucre or karar == "haric" else (yer,)))
            *ayni, bos = ciktilar
            with self.subTest(no=no, karar=karar):
                self.assertEqual(ayni, ayni[:1] * 5)
                ozet = lambda y: [{a: x for a, x in k.items() if a != "haric"} for k in y["veri"][0]["sutunlar"]]
                self.assertEqual(ozet(ayni[0]), ozet(bos))

    def test_kapali_sutunun_kaydi(self):
        """Kapatılan sütunun tek büyük kaydı, açık sütunun ortalama × zirve veya toplam − (n − 1) × ortanca hesabına denk gelse de bulunamaz."""
        x = yuk(random.Random(3), 40)
        ort, orta = sum(x) / 40, sorted(x)[20]
        self.assertLess(max(x), 1.96 * ort)  # zirve [1, 2]
        for buyuk in (2 * ort, 1.5 * ort, sum(x) - 39 * orta, sum(x)):
            s = [(gun(i), tr(t), tr(buyuk if i == 11 else t / 90)) for i, t in enumerate(x)]
            yol = self.csv(("Tarih", "Tutar (TL)", "Ek tutar (TL)"), s)
            acik, kapali = (self.kayitlar(yol, {}, k) for k in ((), ("T1:3",)))
            a = kapali["T1:2"]
            toplam, ortalama = a.get("toplam", 40 * a.get("ortalama", 0)), a.get("ortalama", a.get("toplam", 0) / 40)
            yollar = [toplam, *(ortalama * z for z in a.get("zirve", ())), *(toplam - 39 * a[q] for q in ("ortanca", "esik90") if q in a and toplam)]
            with self.subTest(buyuk=buyuk):
                self.assertEqual((kapali["T1:3"]["tur"], acik["T1:2"]), ("kapali", a))
                self.assertFalse([t for t in yollar if abs(abs(t) - buyuk) < .05 * buyuk])


class Onceki(Ortak):
    def test_kiyas(self):
        """--onceki yalnız öncelik, durum ve koşul değişimini söyler, sayı yazmaz."""
        once = self.cikis(self.csv(SERVIS, v.servis()))
        kayit = self.k / "kesif.json"
        kayit.write_text(json.dumps(once, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(self.cikis(self.csv(SERVIS, v.servis()), ek=("--onceki", str(kayit)))["degisim"], ["Değişen yok, içerik özeti aynı."])
        y = self.cikis(self.csv(SERVIS, v.servis(gunler=1)), ek=("--onceki", str(kayit)))
        self.assertTrue(y["degisim"][0].startswith("Öncelik değişti: Bekleme ve kapasite → "))
        self.assertTrue(any("artık geçmiyor" in s for s in y["degisim"]))
        self.assertNotRegex(" ".join(y["degisim"]), r"\d")

    def test_eski_veya_bozuk_kayit(self):
        y = self.cikis(self.csv(SERVIS, v.servis()))
        eski = json.loads(json.dumps(y))
        eski["izler"][0]["kosullar"] = {k: dict(gecti=True, deger=.9) for k in eski["izler"][0]["kosullar"]}
        for kayit in (dict(y, sema="firsat-1"), eski, dict(y, izler=[dict(y["izler"][0], aile="yok")]), dict(y, sira=[]), [], {"sema": "firsat-2"}):
            p = self.k / "eski.json"
            p.write_text(json.dumps(kayit, ensure_ascii=False), encoding="utf-8")
            with self.subTest(), self.assertRaisesRegex(ValueError, "Önceki kayıt bu sürümle okunamaz."):
                firsat.onceki_oku(str(p))


if __name__ == "__main__":
    unittest.main()

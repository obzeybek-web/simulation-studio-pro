"""Duyarlı hücre tek başına korunur: birim, başlık, rol, çoğunluk ve öbür hücreler korumayı açamaz. Numaranın değişmesi sonucu, sırayı ve uyarıları değiştirmez.

Üçüncü bağımsız incelemenin üç bulgusu ve benzerleri. İletiler yazımın ve çıkışın adını verir, numara vermez.
"""
from datetime import timedelta
import json
from pathlib import Path
import random
import re
import sys
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))  # Dosya yoluyla çağrılınca da yardımcılar bulunur.
import gizlilik_vaka as g
import firsat_vaka as v
import onay_vaka as o
import profil
import tablo
from test_firsat_gizlilik import Ortak

gun = lambda i: g.PZT + timedelta(days=i)
nokta = lambda x: g.binlik(x, ".")
TCKN, CEP, SABIT = g.KIMLIK[0], g.CEP[0], g.SABIT[0]
BIRIMLI = ("Miktar (adet)", "Tutar (TL)", "İşlem süresi (dk)")
# Kesirli görünen numara. Her biri tek başına yeterlidir.
KESIR = {"alan kodu virgül": (lambda x: f"{str(x)[:3]},{str(x)[3:]}", "tel"), "alan kodu nokta": (lambda x: f"{str(x)[:3]}.{str(x)[3:]}", "tel"), "sıfır, alan kodu, virgül": (lambda x: f"0{str(x)[:3]},{str(x)[3:]}", "tel"), "ülke kodu, alan kodu, virgül": (lambda x: f"90{str(x)[:3]},{str(x)[3:]}", "tel"),
         "kuruşlu": (lambda x: f"{x},50", "hepsi"), "TR binlik, kuruşlu": (lambda x: nokta(x) + ",50", "hepsi"), "EN binlik, kuruşlu": (lambda x: f"{x:,}.75", "hepsi"), "binlik, birimli, kuruşlu": (lambda x: nokta(x) + ",25 TL", "hepsi"),
         "kuruşa kaymış": (lambda x: ",".join(g.bol(x, -2)), "tckn"), "binde birine kaymış, binlik": (lambda x: nokta(int(str(x)[:-3])) + "," + str(x)[-3:], "tckn")}


class Tekil(Ortak):
    def tablo(self, baslik, hucreler):
        """(başlık, satırlar): günlük kayıt ve ona bağlı bir puan sütunu. Özet, yük deneyi ve ilişki satırı açılabilir."""
        return ("Tarih", baslik, "Puan"), [(gun(i), h, 5 + i * 7 % 23) for i, h in enumerate(hucreler)]

    def bos_gibi(self, baslik, hucreler, yerler, ad, yaz=None, ek=()):
        """Numaralı hücreler boş bırakılmış gibi davranır. Karşılaştırma bütün kaydı kapsar."""
        yaz = yaz or self.csv
        bos = [None if i in yerler else h for i, h in enumerate(hucreler)]
        tam, yazilan = self.kos(yaz(*self.tablo(baslik, hucreler)), ek=ek)
        self.assertEqual([s.get("haric") for s in self.cikan(yazilan, baslik)], [len(yerler)], f"{baslik}, {ad}: hariç sayısı çıkışta yok")
        bos, bos_yazilan = self.kos(yaz(*self.tablo(baslik, bos)), ek=ek)
        self.esit(self.notsuz(tam), self.notsuz(bos), f"{baslik}, {ad}: numara sonucu değiştirdi")
        self.esit(self.haricsiz(yazilan), self.haricsiz(bos_yazilan), f"{baslik}, {ad}: numara çıkışı değiştirdi")
        satir = next(s for s in tam["veri"][0]["sutunlar"] if s.startswith(baslik + ":"))
        self.assertIn(f"{len(yerler)} hücre", satir, f"{baslik}, {ad}: gizlenen hücre sayılmadı")
        self.esit([c for c in g.cikislar(tam, yazilan, (), [h for h in TCKN + CEP + SABIT]) if c.startswith("ham")], [], f"{baslik}, {ad}: ham numara")

    def gizli(self, baslik, hucreler, ad, yaz=None):
        """Hücrelerin hepsi numara: sütun hiçbir çıkışa düşmez."""
        tam, yazilan = self.kos((yaz or self.csv)(*self.tablo(baslik, hucreler)))
        self.esit(g.cikislar(tam, yazilan, (baslik,), TCKN + CEP + SABIT), [], f"{baslik}, {ad}: sızan çıkış")


class C1Hakem(Tekil):
    """İncelemenin sayılarıyla: aynı satır sayısı, aynı oran, aynı büyüklük."""
    def test_birimli_sutunda_alan_kodu_virgul(self):
        """29 olağan satır ve tek 5XX,XXXXXXX. CSV metni ve Excel sayısı."""
        olagan = [20 + i * 17 % 81 for i in range(30)]
        for b in BIRIMLI[:2]:
            for x in CEP[1:3]:
                s = list(olagan)
                s[17] = f"{str(x)[:3]},{str(x)[3:]}"
                self.bos_gibi(b, s, {17}, "alan kodu virgül")
                s[17] = float(f"{str(x)[:3]}.{str(x)[3:]}")
                self.bos_gibi(b, s, {17}, "Excel sayısı", self.xlsx)

    def test_birimli_iki_tur_birlikte(self):
        """18 cep ve 12 kesirli TCKN: ayrı ayrı %90 ve %50 altında, birlikte sütunun tamamı."""
        s = [nokta(CEP[i % 5]) + ",00" if i < 18 else nokta(TCKN[i % 5]) + ",50" for i in range(30)]
        for tohum in range(3):
            random.Random(tohum).shuffle(s)
            for b in BIRIMLI:
                self.gizli(b, s, "18 cep ve 12 TCKN")
        self.assertTrue(g.korunan(self.kos(self.csv(*self.tablo("Tutar (TL)", s)))[0], ("Tutar (TL)",)))

    def test_buyuk_eslik_eden_deger_siniri_buyutemez(self):
        """%80 cep, %20 on milyonluk tutar: ortancanın bin katı on milyar eder, telefon altında kalır."""
        s = [nokta(CEP[i % 5]) + ",00" if i % 5 else nokta(10_000_000 + i) for i in range(30)]
        self.gizli("Ciro (TL)", s, "%80 cep")

    def test_buyuk_ortancada_tek_kesirli_kimlik(self):
        """Ortanca on beş binin üstündeyken virgülü üç hane kaymış tek TCKN bin katı aşamıyordu."""
        for taban in (15_000, 250_000, 40_000_000):
            for ondalik in ("", ",50"):
                s = [nokta(int(x)) + ondalik for x in o.tutarlar(taban + (.5 if ondalik else 0), 137, 30, 1 if ondalik else 0)]  # Hiçbiri kendisi numaraya benzemez. Benzeseydi sütun sorulurdu.
                s[11] = nokta(int(str(TCKN[1])[:-3])) + "," + str(TCKN[1])[-3:]
                self.bos_gibi("Ciro (TL)", s, {11}, f"ortanca {len(str(taban))} hane")

    def test_seyrek_sifirli_telefon(self):
        """Tek 05XXXXXXXXX sütunu metne çevirmez, miktar olarak okunmaya devam eder."""
        for b in ("Miktar", "Miktar (adet)", "k", "Tutar (TL)"):
            for no, yaz in enumerate((lambda x: f"0{x}", lambda x: f"0090{x}", lambda x: f"000{x}")):
                s = [20 + i * 17 % 81 for i in range(30)]
                s[17] = yaz(CEP[2])
                self.bos_gibi(b, s, {17}, f"baştaki sıfır {no}")

    def test_baslik_ve_tek_deger_profile_girmez(self):
        """Profilde ne hücre ne anahtar numaradan türer. Başlıktaki numara da."""
        for b in ("Miktar", "Miktar (adet)", "Sipariş No", "Stok kodu", "Açıklama"):
            iz = set()
            for x in (CEP[1], CEP[3]):
                s = [(gun(i), f"0{x}" if i == 17 else 20 + i % 9, 5 + i % 4) for i in range(30)]
                p = profil.cikar(tablo.oku([str(self.csv(("Tarih", b, f"Müşteri {x}"), s))])[0][0], {})
                self.esit(any(str(x) in g.duz(str(h)) for k in p.kolonlar for h in k.deger), False, f"{b}: k.deger numara taşıyor")
                iz.add(p.anahtar)
            self.assertEqual(len(iz), 1, f"{b}: p.anahtar numaraya bağlı")


class C2Tek(Tekil):
    def test_kesir_gorunumu_her_ortancada(self):
        """Tek numara, dört ortanca ve kuruşlu komşular. Oran ve büyüklük sonucu değiştirmez."""
        for ad, (yaz, tur) in KESIR.items():
            for x in dict(tel=(CEP[1], SABIT[1]), tckn=(TCKN[1],), hepsi=(CEP[1], TCKN[1], SABIT[1]))[tur]:
                for taban, son in ((20, ""), (15_000, ",50"), (900_000, ",25"), (7_000_000_000, ",75")):
                    for b in ("Tutar (TL)", "Miktar (adet)") if taban > 10 ** 9 else ("Tutar (TL)", "Miktar"):
                        with self.subTest(yazim=ad, ortanca=len(str(taban)), baslik=b):
                            s = [f"{int(t)}{son}" for t in o.tutarlar(taban + float(son.replace(",", ".") or 0), 13, 24, 2 if son else 0)] if taban < 10 ** 9 else [f"{taban + 13 * i}{son}" for i in range(24)]  # Eşlikçi tutarların kendisi soru çıkarmaz.
                            s[9] = yaz(x)
                            self.bos_gibi(b, s, {9}, ad)

    def test_tam_sayi_yazimlari_birimli_sutunda(self):
        """Eski yazım listesinin tamamı, ortancası milyarı aşan birimli sütunda."""
        for ad, yaz in {**g.YAZIM, **g.BIRIMLI}.items():
            for t in g.TUR:
                with self.subTest(yazim=ad, tur=t):
                    s = [f"{7_000_000_000 + 1_300_013 * i}" for i in range(24)]
                    s[9] = yaz(g.TUR[t][0][2])
                    self.bos_gibi("Ciro (TL)", s, {9}, ad)

    def test_telefon_yazimlari_birimli_sutunda(self):
        for ad, yaz in g.TELEFON.items():
            for x in (CEP[2], SABIT[2]):
                s = [f"{7_000_000_000 + 1_300_013 * i}" for i in range(24)]
                s[9] = yaz(x)
                self.bos_gibi("Ciro (TL)", s, {9}, ad)

    def test_excel_sayi_hucreleri(self):
        """Tam, ondalıklı, eksi, hesap artıklı ve sonundaki sıfırı düşmüş sayı hücresi."""
        cep = lambda x: float(f"{str(x)[:3]}.{str(x)[3:]}")
        for ad, h in dict(tam=CEP[1], ondalik=float(CEP[1]), eksi=-CEP[1], kurus=CEP[1] + .5, artik=CEP[1] + 1e-5, alan=cep(CEP[1]), alan_artik=cep(CEP[1]) + 1e-13, alan_sifir=cep(CEP[1] // 10 * 10), kimlik=TCKN[1], kimlik_kurus=TCKN[1] + .5, kimlik_kaymis=TCKN[1] / 100, kimlik_binde=TCKN[1] / 1000).items():
            for b in ("Miktar", "Tutar (TL)"):
                s = [40_000 + 17 * i for i in range(24)]
                s[9] = h
                with self.subTest(yazim=ad, baslik=b):
                    if ad != "alan_sifir":
                        self.bos_gibi(b, s, {9}, ad, self.xlsx)
                        continue
                    # Son sıfırı düşmüş 5XX,XXXXXX altı ondalıklı ölçüm de olabilir. Eskiden yalnız hücre atlanırdı, artık bütün sütun kararı bekler. "haric" yanıtı aynı sonuca götürür.
                    yol, bos = self.xlsx(*self.tablo(b, s)), self.xlsx(*self.tablo(b, [None if i == 9 else x for i, x in enumerate(s)]))
                    k = self.kolonlar(yol)[b]
                    self.assertEqual((k.tur, set(k.deger), k.bekleyen), ("onay", {None}, {9}))
                    self.esit(self.kolonlar(yol, {"karar": {("T1", 2): "haric"}})[b].deger, self.kolonlar(bos)[b].deger, f"{b}, {ad}: haric yanıtı")

    def test_tarih_ve_sure_bicimli_excel_hucresi(self):
        """Tarih biçimi verilmiş 5XX.XXXXXXX 1901 yılına dönmez, süre biçimlisi dakikaya çevrilmez."""
        for stil in (1, 2, 3):
            x = f"{str(CEP[1])[:3]}.{str(CEP[1])[3:]}"
            yol = self.xlsx(("Tarih", "Puan"), [(gun(i), i % 7) for i in range(24)])
            with zipfile.ZipFile(yol) as z:
                parca = {n: z.read(n) for n in z.namelist()}
            ad = "xl/worksheets/sheet1.xml"
            parca[ad] = re.sub(rb'<c r="A9" s="1"><v>[^<]*</v>', f'<c r="A9" s="{stil}"><v>{x}</v>'.encode(), parca[ad])
            with zipfile.ZipFile(yol, "w") as z:
                for n, b in parca.items():
                    z.writestr(n, b)
            tam, _ = self.kos(yol)
            self.assertFalse("1901" in json.dumps(tam), f"biçim {stil}: numara tarih oldu")

    def test_karisik_yazim_ve_oran(self):
        """Olağan tutarlar arasında %5, %20 ve %40 numara, her biri başka yazımla. Kalan tutarlar aynen okunur."""
        yaz = [lambda x: nokta(x) + ",00", lambda x: f"{x:,}", lambda x: f"0{x}", lambda x: f"{str(x)[:3]},{str(x)[3:]}", lambda x: f"{x},50", lambda x: f"{x} TL"]
        for pay in (.05, .2, .4):
            r = random.Random(int(pay * 100))
            s = [f"{x:.2f}".replace(".", ",") for x in (r.randrange(20_000, 900_000) + r.randrange(1, 100) / 100 for _ in range(90)) if not o.olabilir(x)][:40]  # Eşlikçi tutarların kendisi soru çıkarmaz.
            yer = set(r.sample(range(40), int(40 * pay)))
            for i in yer:
                s[i] = yaz[i % 6](CEP[i % 5])
            self.bos_gibi("Tutar (TL)", s, yer, f"%{pay * 100:.0f} numara")

    def test_metin_ve_kategori_sutununda_tek_numara(self):
        """Tek numara metin, kategori veya karışık sütunda da profile, bağa ve sıraya girmez."""
        for ad, olagan in dict(kategori=[("Doğu", "Batı", "Kuzey")[i % 3] for i in range(30)], metin=[f"açıklama {chr(97 + i % 26)}{chr(98 + i % 11)}" for i in range(30)], karisik=[str(i) if i % 3 else "az" for i in range(30)], tarih=[f"{gun(i):%d.%m.%Y}" for i in range(30)]).items():
            for yaz in (str, lambda x: f"0{x}", lambda x: f"Ali Örnek, cep {x}", lambda x: f"{x} (cep)", lambda x: f"tel:0{x}"):
                iz = []
                for x in CEP[1:3]:
                    s = [yaz(x) if i == 17 else h for i, h in enumerate(olagan)]
                    p = profil.cikar(tablo.oku([str(self.csv(*self.tablo("Not", s)))])[0][0], {})
                    self.esit(any(str(x) in g.duz(str(h)) for k in p.kolonlar for h in k.deger), False, f"{ad}: k.deger numara taşıyor")
                    iz.append((p.anahtar, [profil.ozet(k) for k in p.kolonlar]))
                self.esit(iz[0], iz[1], f"{ad}: numara özeti veya anahtarı değiştirdi")

    def test_metne_gomulu_numara(self):
        """Hücrelerin çoğunda ad ve numara birlikte: sütun kişiseldir, bağ kurmaz. Büyük harfli belge kodu numara sayılmaz."""
        kisi = [f"{a}, {yaz}" for i, a in enumerate(["Ali Örnek", "Ayşe Deneme"] * 15) for yaz in [("cep 0{0}", "no: {0}", "TC {1}")[i % 3].format(CEP[i % 5] + i, g.denetimli(300000003 + 1001 * i))]]
        a, b = self.csv(("Tarih", "Açıklama", "Puan"), [(gun(i), h, i % 7) for i, h in enumerate(kisi)]), self.csv(("Açıklama", "Değer"), [(h, i % 5) for i, h in enumerate(kisi)])
        tam, _ = self.kos(a, b)
        self.assertEqual((tam["baglantilar"], g.korunan(tam, ("Açıklama",))), ([], True))
        kod = [f"BLG-{5_321_000_101 + 1007 * i}" for i in range(30)]
        a, b = self.csv(("Tarih", "Belge", "Puan"), [(gun(i), h, i % 7) for i, h in enumerate(kod)]), self.csv(("Belge", "Değer"), [(h, i % 5) for i, h in enumerate(kod)])
        self.assertEqual(self.kos(a, b)[0]["baglantilar"][0]["durum"], "guvenli")

    def test_sonu_sifir_olan_kimlik_kurusa_kayinca(self):
        """Sonu 00 olan TCKN kuruşa kayınca 123.456.789,00 gibi olağan tutara benzer. Yanında açık TCKN varsa o da saklanır, tek başınaysa sorulur ve yalnız "gercek" yanıtıyla okunur."""
        sifirli = next(x for b in range(100_000_001, 100_001_000) if str(x := g.denetimli(b)).endswith("00"))
        kay = lambda x: ",".join(g.bol(x, -2))
        for b in ("Tutar (TL)", "Miktar"):
            s = [f"{40_000 + 17 * i},50" for i in range(24)]
            s[5], s[9] = kay(sifirli), kay(TCKN[1])
            self.bos_gibi(b, s, {5, 9}, "sonu 00 olan kimlik")
            d = [123_000_000 + 17 * i for i in range(24)]
            d[5] = sifirli // 100
            self.esit(self.sorulur(self.csv(*self.tablo(b, [f"{x},00" for x in d])), b, d, b).deger, d, f"{b}: gercek yanıtı")

    def test_yurt_disi_numara(self):
        """00 ile yazılmış yurt dışı numara birimli sütunda da miktar değildir."""
        for b in ("Ciro (TL)", "Miktar"):
            s = [f"{7_000_000_000 + 1_300_013 * i}" if "TL" in b else 20 + i for i in range(24)]
            s[9] = f"0049{1_711_000_101}"
            self.bos_gibi(b, s, {9}, "yurt dışı")

    def test_birimli_aykiri_yazim_profilde_ham_kalmaz(self):
        """Sayı olarak okunamayan yazıma birim eklenince numara metin sanılıyor ve profilde ham duruyordu."""
        for ad, yaz in {"eğik kesme, dk": lambda x: g.binlik(x, "’") + " dk", "üs, TL": lambda x: g.us(x, "E+") + " TL", "ayraçta üs": lambda x: f"({g.us(x, 'E+')})", "orta nokta, kg": lambda x: g.binlik(x, "·") + " kg", "para işareti, virgül tire": lambda x: "-$" + g.binlik(x, "’") + ",-"}.items():
            for x in (CEP[1], TCKN[1], SABIT[1]):
                for b in ("Miktar", "Tutar (TL)", "Açıklama"):
                    s = [yaz(x) if i % 9 == 4 else f"{20 + i} kg" for i in range(30)]
                    k = self.kolonlar(self.csv(*self.tablo(b, s)))[b]
                    self.esit(any(str(x) in re.sub(r"\W", "", str(h)) or str(x)[1:] in re.sub(r"\W", "", str(h)) for h in k.deger), False, f"{b}, {ad}: profil ham numara taşıyor")

    def test_metinde_egik_cizgili_ve_binlik_telefon(self):
        for h in (f"0{str(CEP[1])[:3]}/{str(CEP[1])[3:]} evde", f"cep {nokta(CEP[1])}, akşam", f"kimlik {TCKN[1]:,} (asıl)"):
            k = self.kolonlar(self.csv(*self.tablo("Açıklama", [h if i == 9 else f"not {i % 6}" for i in range(24)])))["Açıklama"]
            self.assertEqual((k.deger[9], k.deger[8], k.dolu), (None, "not 2", 23))

    def test_kisa_kodlar_arasinda_tek_numara(self):
        """Numara başlığının ayrıcalığı bütün sütun uzun numaraysa geçerlidir. Kısa kodların arasındaki telefon veya TCKN bağ anahtarı olmaz."""
        for x in (CEP[1], TCKN[1]):
            for b in ("Sipariş No", "Stok kodu"):
                s = [str(x) if i == 9 else f"S-{i:03}" for i in range(24)]
                k = self.kolonlar(self.csv(*self.tablo(b, s)))[b]
                self.assertEqual((k.deger[9], k.deger[8], k.dolu), (None, "S-008", 23), b)

    def test_tirnaksiz_binlik_basligi_tam_dosyada(self):
        """Başlık satırı bölünen parçaları karşılıyor. Dört parçanın ortancası numarayı aynen verirdi."""
        for t in g.TUR:
            for d in g.TUR[t]:
                yol = self.yer(".csv")
                yol.write_text("\n".join(["Tarih,Miktar,Puan,Not,Ek", *[f"{gun(i):%Y-%m-%d},{d[2]:,}" for i in range(24)]]), encoding="utf-8")
                self.assertNotIn("ortanca", json.dumps(self.kos(yol)[0]["veri"], ensure_ascii=False), t)


class C3Baslik(Tekil):
    def test_kisi_basliginda_numara_anahtar_olmaz(self):
        """Sipariş numarası anahtar kalır. Müşteri, hasta veya üye numarası telefon kalıbındaysa bağa girmez."""
        for b in ("Müşteri no", "Abone no", "Üye kodu", "Customer id"):
            a, z = self.csv(("Tarih", b, "Puan"), [(gun(i), f"0{CEP[0] + 1009 * i}", i % 7) for i in range(30)]), self.csv((b, "Değer"), [(f"0{CEP[0] + 1009 * i}", i % 5) for i in range(30)])
            tam, _ = self.kos(a, z)
            self.assertEqual((tam["baglantilar"], g.korunan(tam, (b,))), ([], True), b)

    def test_rol_ve_birim_secimi_acmaz(self):
        """--rol ile verilen her rol, tek hücre için de sütun için de aynı sonucu verir."""
        olagan = [f"0{CEP[2]}" if i == 9 else 20 + i * 17 % 81 for i in range(30)]
        for rol in ("miktar", "giren", "cikan", "stok", "duzey", "sure"):
            for h in (olagan, [f"{str(CEP[2])[:3]},{str(CEP[2])[3:]}" if i == 9 else x for i, x in enumerate(olagan)]):
                self.bos_gibi("k", h, {9}, f"rol {rol}", ek=("--rol", "T1:2=" + rol))
        for rol in ("siparis", "kaynak", "miktar"):
            d = self.csv(*self.tablo("k", [CEP[i % 5] for i in range(30)]))
            self.assertEqual(g.kos(self.yer(), d, ek=("--rol", "T1:2=" + rol))[0], 2, rol)

    def test_numara_basliginda_deger_takma_adla_tutulur(self):
        """Sipariş numarası telefona benziyorsa bağ yine kurulur, ama profil numaranın kendisini tutmaz. Yazım farkı riski görünmeye devam eder."""
        no = [5_100_000_101 + 1_007 * i for i in range(40)]
        d = self.csv(("Sipariş No", "Sipariş tarihi"), [(n, gun(i)) for i, n in enumerate(no)])
        p = profil.cikar(tablo.oku([str(d)])[0][0], {})
        k = next(k for k in p.kolonlar if k.ad == "Sipariş No")
        self.assertEqual((k.tur, len(set(k.deger))), ("kimlik", 40))
        self.esit(any(str(n) in str(h) for n in no for h in k.deger), False, "k.deger numara taşıyor")
        a, b = self.csv(("Sipariş No", "Sipariş tarihi"), [(f"A.{n}", gun(i)) for i, n in enumerate(no)]), self.csv(("Sipariş No", "Teslim tarihi"), [(f"A{n}", gun(i + 3)) for i, n in enumerate(no)])
        self.assertIn("yazımı farklı", json.dumps(self.kos(a, b)[0]["baglantilar"], ensure_ascii=False))


class C4Sira(Tekil):
    """Aynı dosya iki numara dizisiyle. Çıktının tek harfi, içerik özeti ve sıra değişmez."""
    def ayni(self, yaz, ad, tekrar=6):
        """yaz(x): numaranın x. karşılığıyla dosyaları yazar. Eski sıra karma özetine bağlıydı, tek denemede rastlantıyla tutabilirdi."""
        ilk = None
        for i in range(tekrar):
            kod, tam, yazilan = g.kos(self.yer(), *yaz(lambda n: CEP[0] + 1009 * (n + 1) + 7_919 * i))
            sonuc = kod, tam, {k: x for k, x in yazilan.items() if k != "hata"}
            ilk = ilk or sonuc
            self.assertEqual(kod, 0, ad)
            self.esit(sonuc, ilk, f"{ad}: çıktı numaraya bağlı")

    def test_basliksiz_sutunlarin_sirasi(self):
        self.ayni(lambda x: [self.csv((x(0), 5, 7, x(1)), [(x(2 + i), 5 + i % 9, 7 + i * 5 % 13, x(40 + i)) for i in range(20)])], "başlıksız sütunlar")

    def test_tablolarin_sirasi(self):
        """İki tablonun sırası numaranın karma özetinden geliyordu: bağ satırı, deney ve soru yer değiştiriyordu."""
        def yaz(x):
            a = self.csv(("Tarih", "Talep no", "Adet"), [(gun(i), x(i), 50 + 90 * (i % 7 == 5)) for i in range(30)])
            b = self.csv(("Tarih", "Talep no", "Ziyaretçi sayısı"), [(gun(i), x(100 + i), 40 + 90 * (i % 7 == 4)) for i in range(30)])
            return a, b
        self.ayni(yaz, "numara başlığı")
        self.ayni(lambda x: (self.csv(("Tarih", "Adet", f"Müşteri {x(1)}"), [(gun(i), 50 + 90 * (i % 7 == 5), i % 3) for i in range(30)]), self.csv(("Tarih", "Adet", f"Hasta {x(2)}"), [(gun(i), 40 + 90 * (i % 7 == 4), i % 5) for i in range(30)])), "başlıkta numara")

    def test_binlik_gorunen_uc_sifir(self):
        """5.XXX.XXX.XXX.000 on üç haneli okunur. Kişisel kalıp okunmuş değerde değil yazımda görünür."""
        self.ayni(lambda x: (self.csv(("Tarih", "Talep no", "Adet"), [(gun(i), nokta(x(i)) + ".000", 50 + 90 * (i % 7 == 5)) for i in range(30)]), self.csv(("Tarih", "Talep no", "Ziyaretçi sayısı"), [(gun(i), nokta(x(100 + i)) + ".000", 40 + 90 * (i % 7 == 4)) for i in range(30)])), "üç sıfırlı numara")

    def test_metindeki_numara_tablo_sirasini_degistirmez(self):
        """Metnin içindeki öneksiz sabit telefon, sıfırla başlayan TCKN ve TEL- ile yazılmış cep."""
        for ad, yazi in {"sabit telefon": lambda n: f"Ali Örnek {n - CEP[0] + SABIT[0]}", "sıfırlı kimlik": lambda n: f"no 0{g.denetimli(100_000_000 + n % 800_000_000)}", "TEL önekli": lambda n: f"TEL-{n}"}.items():
            self.ayni(lambda x: (self.csv(("Tarih", "Açıklama", "Adet"), [(gun(i), yazi(x(i)), 50 + 90 * (i % 7 == 5)) for i in range(30)]), self.csv(("Tarih", "Açıklama", "Ziyaretçi sayısı"), [(gun(i), yazi(x(100 + i)), 40 + 90 * (i % 7 == 4)) for i in range(30)])), ad)

    def test_basliktaki_numara_sutun_sirasini_degistirmez(self):
        self.ayni(lambda x: [self.csv(("Tarih", *sorted((f"{x(0)}", f"{x(5000)}"), key=lambda s: s[::-1]), "Adet"), [(gun(i), i % 4, i % 6 + 3, 50 + 90 * (i % 7 == 5)) for i in range(30)])], "iki numara başlık")

    def test_satir_tekrari_uyarisi(self):
        """Yalnız numarası farklı satırlar ile numarası da aynı satırlar aynı uyarıyı verir. Kayıt kimliği varsa iki durumda da bir kez sayılır."""
        for kimlik in (False, True):
            sonuc = []
            for kac in (30, 5, 1):  # Kaç ayrı numara var.
                s = [(f"S{i % 25:03}" if kimlik else "a", gun(i % 25), 5 + i % 25 % 4, CEP[0] + 1009 * (i % kac)) for i in range(30)]
                tam, yazilan = self.kos(self.csv(("Kayıt no" if kimlik else "Tür", "Tarih", "Adet", "Telefon"), s))
                sonuc.append((tam, yazilan))
            self.esit(sonuc[0], sonuc[1], "tekrar uyarısı numaraya bağlı")
            self.esit(sonuc[0], sonuc[2], "tekrar uyarısı numaraya bağlı")
            self.assertIn("5/30 satır", json.dumps(sonuc[0][0]["veri"], ensure_ascii=False))
            self.assertEqual(sonuc[0][0]["veri"][0]["satir"], 25 if kimlik else 30)

    def test_ayni_tablo_denetimi(self):
        """İkinci dosya yalnız telefonda ayrılıyor veya birebir aynı. İki durumda da bir kez sayılır, okunmama nedeni aynıdır."""
        s = lambda b: [(gun(i), g.CEP[b][i % 5], 50 + 90 * (i % 7 == 5)) for i in range(30)]
        bas = ("Tarih", "Telefon", "Adet")
        sonuc = [self.kos(self.csv(bas, s(0)), self.csv(bas, s(b))) for b in (0, 1)]
        self.esit(sonuc[0], sonuc[1], "tablo sayısı numaraya bağlı")
        self.assertEqual([len(x["okunmayan"]) for x, _ in sonuc], [1, 1])
        # Kişisel olmayan tek hücre farkı ayrı tablodur.
        farkli = s(1)
        farkli[3] = (*farkli[3][:2], 51)
        self.assertEqual(self.kos(self.csv(bas, s(0)), self.csv(bas, farkli))[0]["okunmayan"], [])

    def test_ilk_satir_kayit_olabilir(self):
        """Rakamsız tabloda ilk satır kayıt da olabilir. İçindeki metin yazılmaz, sütun sırasını da belirlemez."""
        def yaz(ilk):
            return self.csv(ilk, [(("Doğu", "Batı", "Kuzey")[i % 3], ("var", "belki")[i % 2], "xyz"[i % 3]) for i in range(20)])
        a, b = (self.kos(yaz(ilk))[0] for ilk in (("Ayşe Örnek", "Mehmet Deneme", "Zeynep Sahte"), ("Zeynep Sahte", "Mehmet Deneme", "Ayşe Örnek")))
        self.esit(a, b, "ilk satır sonucu değiştirdi")

    def test_numarali_kalem_sirasi(self):
        """Kalem kodu numaraya benziyor. Kalemlerin hesap sırası numaradan değil içerikten gelir."""
        def yaz(x):
            return [self.csv(("Tarih", "Stok kodu", "Giren", "Çıkan", "Kalan"), [(t, x(ord(u[-1])), a + .1, c + .1, k + .3) for t, u, a, c, k in v.stok(gecikme=2, kalemler=("U-1", "U-2", "U-3"))])]
        self.ayni(yaz, "numaralı kalem")


class D1Sinir(Tekil):
    """Koruma bedelinin sınırı: gerçek miktarlar okunur, dışarıda kalan hücre sayısıyla yazılır."""
    def kolon(self, baslik, hucreler, yaz=None):
        return self.kolonlar((yaz or self.csv)(*self.tablo(baslik, hucreler)))[baslik]

    def test_on_haneden_kisa_tutar_etkilenmez(self):
        """Altı haneye kadar tam sayı ve yüz binin altındaki kuruşlu tutar sorulmadan, dokuz haneye kadar tam sayı ve yüz bin üstü kuruşlu tutar "gercek" yanıtıyla okunur: iki durumda da tek hücre kaybı yok."""
        r = random.Random(3)
        for ust in (10 ** 3, 10 ** 6, 10 ** 9):
            for b in ("Miktar", "Tutar (TL)"):
                d = [r.randrange(ust // 10, ust) for _ in range(300)]
                yol = self.csv(*self.tablo(b, [nokta(x) + ",00" for x in d]))
                self.assertEqual((self.kolonlar(yol)[b] if ust < 10 ** 9 else self.sorulur(yol, b, d)).deger, d)
        for alt, ust in ((10 ** 5, 10 ** 7), (10 ** 5, 10 ** 8), (10 ** 5, 10 ** 9)):  # Yüz bin, bir milyon ve on milyon liraya kadar, kuruşlu.
            d = [r.randrange(alt, ust) / 100 for _ in range(300)]
            yol = self.csv(*self.tablo("Tutar (TL)", [f"{x:.2f}".replace(".", ",") for x in d]))
            self.assertEqual((self.kolonlar(yol)["Tutar (TL)"] if ust < 10 ** 8 else self.sorulur(yol, "Tutar (TL)", d)).deger, d)

    def test_basina_sifir_eklenmis_miktar(self):
        """00045223868,00 sekiz haneli miktardır. Baştaki ve sondaki sıfırlar telefon hanesi sayılmaz."""
        r = random.Random(5)
        for yaz in ("000{},00", "0{},0", "000{}.000", "0{}.00"):
            for ust in (10 ** 8, 10 ** 9):
                d = [r.randrange(ust // 10, ust) for _ in range(200)]
                k = self.sorulur(self.csv(*self.tablo("Miktar", [yaz.format(x) for x in d])), "Miktar", d, yaz)
                self.assertEqual((k.acilir, k.deger), (True, d), yaz)  # Doğrulanınca kayıp yok. Eskiden 200 hücrede dörde kadar kayıp vardı.

    def test_milyarlik_tutarda_kayip_sinirli_ve_yazili(self):
        """On haneli tutarın yaklaşık dörtte biri açık telefon kalıbına düşer ve hiçbir yanıtla okunmaz. Yanındaki şüpheliler için yalnız "haric" ve "gizle" sorulur.
        "haric" ile kalanı aynen okunur, sayı notta yazar, değeri bozulan hücre yoktur. On haneli sınır eskisiyle aynıdır. On bir hanede sınır %3 idi: sonu sıfır olan tutar da sorulduğu için %6."""
        r = random.Random(7)
        for ust, sinir in ((10 ** 10, .32), (10 ** 11, .06), (10 ** 12, .01)):
            d = [r.randrange(ust // 10, ust) for _ in range(600)]
            k = self.sorulur(self.csv(*self.tablo("Ciro (TL)", d)), "Ciro (TL)", d, str(ust))
            kayip = k.deger.count(None)
            self.assertLessEqual(kayip, sinir * 600)
            self.assertTrue(not kayip or f"{kayip} hücre" in profil.ozet(k))

    def test_kesirli_olcum_kaybi(self):
        """9+2 haneli tutarda ve 8+3 haneli ölçümde denetim hanesi tutan hücre açık TCKN sayılır, "haric" sonrası kayıp yüzde dört dolayıdır. Tam kısmı kısa ölçümde "gercek" ile kayıp yok."""
        r = random.Random(9)
        for ust, hane, sinir in ((10 ** 9, 2, .06), (10 ** 8, 3, .06), (10 ** 3, 6, 0), (10 ** 5, 6, 0), (10 ** 2, 9, 0)):
            d = [round(r.uniform(ust / 10, ust), hane) for _ in range(500)]
            for yaz, h in ((self.csv, [f"{x:.{hane}f}".replace(".", ",") for x in d]), (self.xlsx, d)):
                k = self.sorulur(yaz(*self.tablo("Ölçüm (kg)", h)), "Ölçüm (kg)", d, f"{hane} haneli kesir")
                self.assertLessEqual(k.deger.count(None), sinir * 500, f"{hane} haneli kesir")

    def test_yuvarlak_milyarlar_ve_birim(self):
        """On milyona yuvarlanmış tutar telefon olamaz, abone hanelerinin hepsi sıfırdır. İkisi TCKN denetimini tuttuğu için sorulur, kayıp yoktur. Milyon cinsinden yazılan tutar hiç etkilenmez."""
        d = [5_000_000_000 + 10_000_000 * (i * 7 % 60) for i in range(40)]
        self.assertEqual(self.sorulur(self.csv(*self.tablo("Ciro (TL)", d)), "Ciro (TL)", d).deger, d)
        d = [5_325 + i * 7 % 60 for i in range(40)]
        self.assertEqual(self.kolon("Ciro (milyon TL)", d).deger, d)

    def test_kuruslu_sekiz_haneli_tutarlar(self):
        """55 milyon dolayındaki kuruşlu tutarların haneleri telefona benzer. Veriden ayırt edilemez, kullanıcıya sorulur. Doğrulanınca hepsi okunur, araya düşmüş küçük tutar bunu değiştirmez."""
        d = [55_511_122 + 1_009 * i + (i % 97 + 1) / 100 for i in range(40)]
        d[7], d[21] = 120, 95.5
        yol = self.csv(*self.tablo("Tutar (TL)", [f"{x:.2f}".replace(".", ",") for x in d]))
        k = self.kolonlar(yol)["Tutar (TL)"]
        self.assertEqual((k.tur, k.deger, k.acilir), ("onay", [None] * 40, True))
        self.assertEqual(self.kolonlar(yol, {"karar": {("T1", 2): "gercek"}})["Tutar (TL)"].deger, d)

    def test_ayirt_edilemeyen_deger_haneleriyle_yazilmaz(self):
        """Gerçek tutardan ayrılamadığı için okunan hücre çıktıya en çok üç anlamlı haneyle girer. Stok açığı ile zirve oranı ve ortalamanın çarpımı onu geri verirdi."""
        sifirli = next(x for b in range(367_458_201, 367_459_200) if str(x := g.denetimli(b)).endswith("00"))
        yaz = lambda x: f"{x:.2f}".replace(".", ",")
        for ad, numara, taban in (("kuruşa kaymış cep", CEP[1], 90_000), ("sonu 00 olan kimlik", sifirli, 900_000), ("olağan tutar", None, 9_000)):  # Yüz bini aşan kuruşlu stok da sorulur. Olağan örnek onun altında kalır.
            s, deger = [round(taban * (1 + i * 7 % 11 / 10) + .37, 2) for i in range(40)], numara and numara / 100
            stok, kalan = [], 0
            for i in range(40):
                giren = round(deger * 1.01, 2) if numara and i == 16 else s[i]
                cikan = deger if numara and i == 17 else round(kalan + giren, 2) if i % 5 == 4 else round(s[i] / 2, 2)
                kalan = round(kalan + giren - cikan, 2)
                stok.append((gun(i), yaz(giren), yaz(cikan), yaz(kalan)))
            yuk = [(gun(i), yaz(deger if numara and i == 17 else x)) for i, x in enumerate(s)]
            for baslik, satir in ((("Tarih", "Tutar (TL)"), yuk), (("Tarih", "Giren (TL)", "Çıkan (TL)", "Kalan stok (TL)"), stok)):
                yol = self.csv(baslik, satir)
                for karar in ("haric", "kullanma", "gercek") if numara else ("",):
                    tam, yazilan = self.kos(yol, sor=self.hepsine(karar))
                    self.assertEqual(bool(self.supheli()), bool(numara), f"{ad}: soru")
                    # Kapıdan önceki tam kaydın metinleri. izler yalnız oran ve sayım, ozetler ise yuvarlanmamış iç hesabı taşır.
                    metin = json.dumps({k: x for k, x in tam.items() if k not in ("izler", "ozetler")}, ensure_ascii=False)
                    self.assertFalse(any("okunmadı" in x for x in tam["veri"][0]["sutunlar"]), f"{ad}: hücre saklandı, sınama boşa düştü")
                    if karar != "kullanma":
                        self.assertTrue(any(self.haneli(json.dumps(tam["ozetler"]))), f"{ad}: iç hesapta sütun yok, sınama boşa düştü")
                    if karar in ("", "gercek"):  # Olağan tutar tam haneyle, ayırt edilemeyen değer üç haneyle yazılır.
                        self.assertEqual(bool(self.haneli(metin)), not numara, f"{ad}, {karar}, {len(baslik)} sütun: tam kayıttaki hane sayısı")
                    for yer, x in yazilan.items():  # Kapıdan geçen metinde olağan tutar da üç hanelidir.
                        self.assertFalse(self.haneli(x), f"{ad}, {karar}, {len(baslik)} sütun, {yer}: çıktıda üçten çok anlamlı hane")


if __name__ == "__main__":
    unittest.main()

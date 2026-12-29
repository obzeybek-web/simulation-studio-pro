"""Tek onay, kartların sırası, gizlilik ve bağımsız HTML sayfaları."""
import html
import json
import re
import sys
import unittest
from hashlib import sha256
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import arama
import ic
import onay
import pano
import pano_sayfa as sayfa
from test_arama import ornek
from test_dil import O, S
from test_model import KISILER, Ortak, listeli, taslak

K = dict(KISILER[0], usta="Yelkovan", tezgah="Lacivert", tur="Kozalak",
         giris="Saklisoru Yelkovan.", asama="Zambak", isler="Palamut")


def arama_ornegi():
    t = ornek()
    t["model"]["turler"][0].update(gelis=S(10), sure=[S(15)])
    t["model"]["tekrar"] = 1
    for d in t["dayanak"][:2]:
        d["alan"] = d["alan"].replace("ortalama", "deger")
    return t


class Pano(Ortak):
    def setUp(self):
        super().setUp()
        self.a = self.yaz(arama_ornegi(), "sakliarama.json")
        self.b = self.yaz(listeli(K, 3), "saklimodel.json")
        self.hedef = self.k / "panohedef"

    def args(self, *yollar):
        return ["pano", *[v for f in yollar for v in ("--dosya", f)],
                "--yerel-izin", "--cikti", str(self.hedef)]

    def reddet(self, yollar, ileti):
        sor = mock.Mock(return_value=None)
        with self.motor_calismaz():
            s = ic.calistir(self.args(*yollar), sor)
        self.durdu(s, ileti=ileti)
        sor.assert_not_called()
        self.assertEqual(s.onay_ekrani, 0)
        self.assertFalse(self.hedef.exists())

    def test_tekil_sonuc_sira_tek_onay_ve_gizlilik(self):
        tek = []
        for komut, f in (("eniyi", self.a), ("model", self.b)):
            s = ic.calistir([komut, "--dosya", f, "--yerel-izin",
                             "--cikti", self.k / komut], onay.ilk_durum)
            self.assertEqual((s.kod, s.hata), (0, ""))
            tek.append(json.loads(s.ekran))
        sor = mock.Mock(side_effect=onay.ilk_durum)
        s = ic.calistir(self.args(self.a, self.b), sor)
        self.assertEqual((s.kod, s.hata, s.onay_ekrani), (0, "", 1))
        sor.assert_called_once()
        izler = [sha256(Path(f).read_bytes()).hexdigest() for f in (self.a, self.b)]
        self.assertEqual(sor.call_args.args[0]["izler"], izler)
        okuma = sor.call_args.args[0]["okuma"]
        self.assertEqual([x for x in okuma if x in ("Karar 1", "Karar 2")], ["Karar 1", "Karar 2"])
        self.assertEqual(s.yapi["sema"], "pano-sonuc-1")
        kartlar = s.yapi["kartlar"]
        self.assertEqual([(k["no"], k["tur"], k["durum"]) for k in kartlar],
                         [(1, "eniyi", "hazir"), (2, "model", "olcum")])
        self.assertEqual([k["sonuc"] for k in kartlar], tek)
        self.assertEqual(kartlar[1]["cumle"], "Ölçüm: ortalama bekleme 0 dakika.")
        self.assertEqual(s.yapi["ozet"],
                         "2 karar incelendi: 1 hazır, 1 yalnız ölçüm.")
        self.assertEqual({f.name for f in self.hedef.iterdir()}, {"pano.html", "rapor.html", "pano.json"})
        self.assertEqual((self.hedef / "pano.json").read_bytes(), s.ekran.encode())
        for metin in [s.ekran, *(f.read_text(encoding="utf-8") for f in self.hedef.iterdir())]:
            self.assertIn("Kaynak 01", metin)
            self.temiz(metin, KISILER[0])
            for soz in ("Yelkovan", "Lacivert", "Kozalak", "Saklisoru", "Zambak", "Palamut",
                        "sakliarama", "saklimodel", "tohum", *izler):
                self.assertNotIn(soz, html.unescape(metin))
        for ad in ("pano.html", "rapor.html"):
            metin = (self.hedef / ad).read_text(encoding="utf-8")
            bolumler = re.findall(r"<section\b[^>]*>(.*?)</section>", metin, re.S)
            self.assertEqual(len(bolumler), 2)
            for i, bolum in enumerate(bolumler):
                self.assertIn(f"Karar {i + 1}", bolum)
                self.assertIn(html.escape(kartlar[i]["cumle"]), bolum)

    def test_yinelenen_ve_hazir_olmayan(self):
        ayni = self.yaz(Path(self.a).read_bytes(), "kopya.json")
        farkli_yazim = self.yaz(json.dumps(arama_ornegi(), indent=2).encode(), "bosluk.json")
        for f in (self.a, ayni, farkli_yazim):
            self.reddet([self.a, f], "Aynı taslak birden çok kez verilmiş")
        bozuk = self.yaz(dict(listeli(K, 3), dayanak=[]), "eksik.json")
        self.reddet([bozuk, self.a], "1. taslak koşmaya hazır değil")
        self.reddet([self.a, bozuk], "2. taslak koşmaya hazır değil")

    def test_toplam_yuk_pencereden_once(self):
        def buyuk(tekrar, tohum):
            t = taslak(KISILER[0], ufuk=1000000, tekrar=tekrar, tohum=tohum)
            t["dayanak"][-1]["hesap"] = "8*1000*1000/8"
            return t
        a, b, c = buyuk(40, 1), buyuk(40, 2), buyuk(41, 3)
        self.assertEqual(pano.yuk([a, b]), 8000000)
        self.assertEqual(pano.yuk([a, c]), 8100000)
        fa, fb, fc = [self.yaz(t, f"yuk{i}.json") for i, t in enumerate((a, b, c))]
        with self.motor_calismaz():
            s = ic.calistir(self.args(fa, fb), lambda t: None)
            self.durdu(s, "SSP-ONAY-RET")
            self.assertEqual(s.onay_ekrani, 1)
        self.reddet([fa, fc], "Kararların toplamı çok büyük")

    def test_onaysiz_ve_baska_iz(self):
        args = self.args(self.a, self.b)
        with self.motor_calismaz():
            s = ic.calistir(args, lambda t: None)
            self.durdu(s, "SSP-ONAY-RET")
            self.assertEqual(s.onay_ekrani, 1)
            h = pano.hazirla(args)
            t = h["taslak"]
            for izler in (list(reversed(t["izler"])), [t["izler"][0], "0" * 64]):
                o = onay.ver(dict(t, izler=izler), onay.ilk_durum(t))
                with self.assertRaises(onay.OnayHatasi) as hata:
                    pano.hesapla(h, o)
                self.assertEqual(hata.exception.kod, "SSP-ONAY-GECERSIZ")
        self.assertFalse(self.hedef.exists())

    def test_pencerede_degisirse_okunan_icerik(self):
        def sor(t):
            Path(self.b).write_bytes(b"{}")
            return onay.ilk_durum(t)
        s = ic.calistir(self.args(self.b), sor)
        self.assertEqual((s.kod, s.onay_ekrani), (0, 1), s.hata)
        self.assertEqual(s.yapi["kartlar"][0]["cumle"], "Ölçüm: ortalama bekleme 0 dakika.")

    def test_obur_kartin_gizli_sozu_reddedilir(self):
        asil = sayfa.kart

        def sizdir(y, m, a):
            k = asil(y, m, a)
            if a is not None:
                k["cumle"] = "Yelkovan"
            return k
        with mock.patch.object(sayfa, "kart", sizdir):
            s = ic.calistir(self.args(self.a, self.b), onay.ilk_durum)
        self.durdu(s, ileti="Sonuçta gizlenmesi gereken bir değer var")
        self.assertFalse(self.hedef.exists())

    def test_sabit_baslik_ve_kacak(self):
        f = self.yaz(listeli(dict(K, usta="Karar 1"), 3), "karar-1.json")
        g = self.yaz(arama_ornegi(), "Karar 1.json")
        asil = sayfa.kart
        with mock.patch.object(sayfa, "kart", lambda *a: dict(asil(*a), cumle="Karar 1")):
            self.durdu(ic.calistir(self.args(f, g), onay.ilk_durum), ileti=pano.GIZLI)
        self.assertEqual(ic.calistir(self.args(f, g), onay.ilk_durum).kod, 0)

    def test_ortak_okuma_numarayi_elemez(self):
        h = pano.hazirla(self.args(self.b, self.a))
        soz, no = "16 dakika", "05321234567"
        with (mock.patch.object(pano.eniyi, "gizli", return_value=[soz, no]),
              mock.patch.object(pano.eniyi, "takma_okuma", return_value=[soz, no])):
            sakli = pano.gizli(h)
        self.assertNotIn(soz, sakli)
        self.assertIn(no, sakli)

    def _pano_reddi(self, *yollar):
        self.durdu(ic.calistir(self.args(*yollar), onay.ilk_durum), ileti=pano.GIZLI)
        self.assertFalse(self.hedef.exists())

    def _sizinti(self, b, ilk, diger, yabanci=False):
        hazirla, oku, cikis = pano.hazirla, b.takma_okuma, b.cikis

        def kaynak(h):
            return h["icerik"]["model"]["kaynaklar"][0]["ad"]

        def hazir(*args, **kwargs):
            h = hazirla(*args, **kwargs)
            if yabanci:
                h["altlar"][0]["yabanci"] = kaynak(h["altlar"][1])
            return h

        def ekle(h, satirlar):
            ad = h.get("yabanci") if yabanci else kaynak(h)
            return [*satirlar, pano.kapi.Okuma(ad)] if ad else satirlar

        def bozuk_cikis(komut, ham, h, yanit=None):
            y = cikis(komut, ham, h, yanit)
            if b is pano.eniyi:
                y["okuma"] = ekle(h, y["okuma"])
            return y

        with (mock.patch.object(pano, "hazirla", hazir),
              mock.patch.object(b, "takma_okuma", lambda h: ekle(h, oku(h))),
              mock.patch.object(b, "cikis", bozuk_cikis)):
            h = pano.hazirla(self.args(ilk, diger))
            ad = kaynak(h["altlar"][1 if yabanci else 0])
            sakli = pano.gizli(h)
            self._pano_reddi(ilk, diger)
            return ad, sakli

    def test_okumaya_kendi_ve_yabanci_ad_sizarsa(self):
        for b, ilk, diger in ((pano.model, self.b, self.a),
                              (pano.eniyi, self.a, self.b)):
            for yabanci in (False, True):
                with self.subTest(bolum=b.__name__, yabanci=yabanci):
                    ad, sakli = self._sizinti(b, ilk, diger, yabanci)
                    self.assertIn(ad, sakli)

    def test_takmali_gercek_kaynagi_birakirsa(self):
        takmali = pano.dil.takmali

        def bozuk(m):
            t = takmali(m)
            eski = t["kaynaklar"][0]["ad"]
            gercek = m["kaynaklar"][0]["ad"]
            return json.loads(json.dumps(t).replace(json.dumps(eski), json.dumps(gercek)))

        with mock.patch.object(pano.dil, "takmali", bozuk):
            self._pano_reddi(self.b, self.a)

    def _adli(self, ad, dosya):
        k = dict(K, usta=ad, giris=f"Saklisoru {ad}.")
        return self.yaz(listeli(k, 3), dosya)

    def test_kalip_sozcugu_ad_ciktiyi_degistirmez(self):
        ilk = None
        for i, ad in enumerate(("Yelkovan", "kaynak", "süre", "ar", "Meta", "solid", "bekleme", "sira", "belirsiz",
                                "bitti", "islemde", "bekliyor", "red", "terk")):
            with self.subTest(ad=ad):
                self.hedef = self.k / f"kalip{i}"
                s = ic.calistir(self.args(self._adli(ad, f"kalip{i}.json"), self.a), onay.ilk_durum)
                self.assertEqual((s.kod, s.hata), (0, ""))
                cikti = {f.name: f.read_bytes() for f in self.hedef.iterdir()}
                ilk = ilk or cikti
                self.assertEqual(cikti, ilk)

    def test_kalip_sozcugu_ad_sizarsa(self):
        takmali, tablo, sonuc = pano.dil.takmali, pano.model.tablo, pano.model.motor.sonuc

        def takma_yok(m):
            t = takmali(m)
            eski, gercek = t["kaynaklar"][0]["ad"], m["kaynaklar"][0]["ad"]
            return json.loads(json.dumps(t).replace(json.dumps(eski), json.dumps(gercek)))

        def ham_iz(ham, m, en_cok=None):
            y = tablo(ham, m, en_cok)
            for x, asil in zip(y["iz"], ham["iz"]):
                x["kaynak"] = asil["kaynak"]
            return y

        def ham_soz(ham, m, en_cok=None):
            y = tablo(ham, m, en_cok)
            for x, asil in zip(y["iz"], ham["iz"]):
                x["not"] = asil["not"]
            return y

        def notlu(m):
            y = sonuc(m)
            for x in y["iz"]:
                x["not"] = f"{x['kaynak']} (1)"
            return y

        def ham_model(ham, m, en_cok=None):
            return dict(tablo(ham, m, en_cok), ek=ham["model"]["kaynaklar"][0]["ad"])

        for ad in ("kaynak", "süre", "ar", "Meta", "solid", "bekleme"):
            yol = self._adli(ad, f"sizan-{ad}.json")
            for nesne, islev, bozuk in ((pano.dil, "takmali", takma_yok), (pano.model, "tablo", ham_iz),
                                        (pano.model, "tablo", ham_model)):
                with self.subTest(ad=ad, bozuk=bozuk.__name__), mock.patch.object(nesne, islev, bozuk):
                    self._pano_reddi(yol, self.a)
            with (self.subTest(ad=ad, bozuk="ham_soz"), mock.patch.object(pano.model.motor, "sonuc", notlu),
                  mock.patch.object(pano.model, "tablo", ham_soz)):
                self._pano_reddi(yol, self.a)

    def test_kalip_sozcugu_ad_aramadan_sizarsa(self):
        takmali = pano.arama.takmali

        def bozuk(m, a):
            t, b = takmali(m, a)
            t["kaynaklar"][0]["ad"] = m["kaynaklar"][0]["ad"]
            return t, b

        metin = json.dumps(arama_ornegi(), ensure_ascii=False)
        eski = json.dumps(arama_ornegi()["model"]["kaynaklar"][0]["ad"], ensure_ascii=False)
        for ad in ("kaynak", "ar", "Meta", "bitti"):
            with self.subTest(ad=ad):
                yol = self.yaz(json.loads(metin.replace(eski, json.dumps(ad, ensure_ascii=False))), f"arama-{ad}.json")
                self.hedef = self.k / f"arama-{ad}"
                s = ic.calistir(self.args(yol, self.b), onay.ilk_durum)
                self.assertEqual((s.kod, s.hata), (0, ""))
                self.hedef = self.k / f"arama-bozuk-{ad}"
                with mock.patch.object(pano.arama, "takmali", bozuk):
                    self._pano_reddi(yol, self.b)

    def test_okumaya_dort_harfli_ad_sizarsa(self):
        k = dict(K, usta="Efes", giris="Saklisoru Efes.")
        yol = self.yaz(listeli(k, 3), "efes.json")
        ad, _ = self._sizinti(pano.model, yol, self.a)
        self.assertEqual(ad, "Efes")

    def test_obur_taslagin_okumasindaki_ortak_soz(self):
        args = self.args(self.b, self.a)
        hazirla = pano.hazirla
        diger = hazirla(args)["altlar"][1]
        kaynak = tuple(pano.kapi._kaynak())
        soz = next((s for satir in pano.eniyi.takma_okuma(diger)
                    for s in map(str.strip, re.split(r"\d+", satir))
                    if sum(map(str.isalpha, s)) >= 5
                    and not any(s in k for k in kaynak)), None)
        self.assertIsNotNone(soz)
        self.assertFalse(pano.kapi.numaralar([soz]))
        self.assertFalse(any(soz in k for k in kaynak))

        def hazir(*args, **kwargs):
            h = hazirla(*args, **kwargs)
            h["altlar"][0]["icerik"]["kullanilmayan"].append(
                {"soz": "7", "neden": soz})
            return h

        with mock.patch.object(pano, "hazirla", hazir):
            h = pano.hazirla(args)
            ilk = dict(h["altlar"][0], takma_okuma=[])
            self.assertIn(soz, pano.eniyi.gizli(ilk))
            self.assertNotIn(soz, pano.gizli(h))
            s = ic.calistir(args, onay.ilk_durum)
        self.assertEqual(s.kod, 0, s.hata)

    def test_ikiz_adlari_degistirir_okumayi_korur(self):
        h = pano.hazirla(self.args(self.b, self.a))
        for alt in h["altlar"]:
            with self.subTest(komut=alt["komut"]):
                b = pano._bolum(alt)
                once = json.dumps(alt["icerik"])
                okuma = b.takma_okuma(alt)
                ikiz = pano._ikiz(alt)
                self.assertEqual(json.dumps(alt["icerik"]), once)
                self.assertEqual(b.takma_okuma(ikiz), okuma)
                self.assertEqual(pano._ikiz_okuma(alt), okuma)
                metin = json.dumps(ikiz["icerik"], ensure_ascii=False)
                for liste in ("kaynaklar", "asamalar", "turler", "isler"):
                    for x in alt["icerik"]["model"][liste] or []:
                        self.assertNotIn(x["ad"], metin)

    def test_yerel(self):
        s = ic.calistir([*self.args(self.a, self.b), "--yalniz-yerel"], onay.ilk_durum)
        self.assertEqual((s.kod, s.ekran, s.hata, s.yapi), (0, "bitti\n", "", None))
        self.assertEqual({f.name for f in self.hedef.iterdir()},
                         {"pano.yerel.html", "rapor.yerel.html", "sonuc.yerel.json"})
        for ad in ("pano.yerel.html", "rapor.yerel.html"):
            metin = (self.hedef / ad).read_text(encoding="utf-8")
            bir, iki = re.findall(r"<section\b[^>]*>(.*?)</section>", metin, re.S)
            self.assertIn(KISILER[0]["usta"], bir)
            self.assertNotIn("Yelkovan", bir)
            self.assertIn("Saklisoru Yelkovan", iki)
            self.assertNotIn(KISILER[0]["usta"], iki)
        pano_html = (self.hedef / "pano.yerel.html").read_text(encoding="utf-8")
        rapor_html = (self.hedef / "rapor.yerel.html").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r'(?i)\bhref\s*=\s*(?:"[^"]*"|\'[^\']*\'|\S*)', pano_html),
                         ['href="rapor.yerel.html"'])
        self.assertIn('<a href="rapor.yerel.html">ayrıntılı rapordadır</a>', pano_html)
        self.assertNotRegex(rapor_html, r"(?i)\bhref\s*=")

    def test_paylasim_rapor_baglantisi_ve_varsayim(self):
        t = arama_ornegi()
        t["dayanak"] = [d for d in t["dayanak"] if d["alan"] not in ("/ufuk", "/arama/kararlar/0/alt")]
        t["soru"] = t["soru"].replace(", 8 saat çalışılır", "").replace(" Alt sınır 1 kişi.", "")
        t["varsayim"] = [dict(alan="/ufuk", neden="Deneme."),
                         dict(alan="/arama/kararlar/0/alt", neden="Deneme.")]
        yol = self.yaz(t, "varsayimli.json")
        s = ic.calistir(self.args(yol), onay.ilk_durum)
        self.assertEqual((s.kod, s.hata), (0, ""))
        self.assertEqual(s.yapi["kartlar"][0]["sonuc"]["varsayim"],
                         ["/ufuk", "/arama/kararlar/0/alt"])
        pano_html = (self.hedef / "pano.html").read_text(encoding="utf-8")
        rapor_html = (self.hedef / "rapor.html").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r'(?i)\bhref\s*=\s*(?:"[^"]*"|\'[^\']*\'|\S*)', pano_html),
                         ['href="rapor.html"'])
        self.assertIn('<a href="rapor.html">ayrıntılı rapordadır</a>', pano_html)
        self.assertNotRegex(rapor_html, r"(?i)\bhref\s*=")
        self.assertIn("<h3>Varsayımlar</h3><p>koşu süresi 480 dakika.</p>"
                      "<p>Kaynak 01 adedi için alt sınır 1.</p>", rapor_html)
        self.assertNotIn("/ufuk", rapor_html)
        self.assertNotIn("/arama/kararlar/0/alt", rapor_html)


class Sayfa(unittest.TestCase):
    def test_durumlar_tek_secenek_kacis_ve_kaynaklar(self):
        m = dict(karar=dict(alan="adet", kaynak="Ekip"), olculer=[O()])
        v = []
        for i, (neden, fark, durum, rozet, cumle) in enumerate((
            ("secildi", None, "hazir", "Karar hazır",
             "Önerilen seçenek: Ekip 2 adet. İkinci bir uygun seçenekle karşılaştırma yapılamadı."),
            ("secildi", {"kesin": False}, "acik", "Karar açık",
             "Önerilen seçenek: Ekip 2 adet. En yakın uygun seçenekten farkı kesin değil."),
            ("uygun-yok", None, "yok", "Hedefi tutan yok", "Koşulları tutan seçenek yok."),
            ("amac-yok", None, "olcum", "Yalnız ölçüm", "Seçenekler ölçüldü. Amaç verilmediği için öneri yok."),
        ), 1):
            y = dict(belirli=True, oneri=dict(no=1 if neden == "secildi" else None, neden=neden, fark=fark),
                     secenekler=[dict(deger=2, olculer=[dict(ort=3.5, aralik=None)])],
                     varsayim=[], okuma=["<etiket> & örnek"])
            k = dict(no=i, **sayfa.kart(y, m, None))
            self.assertEqual((k["durum"], k["cumle"]), (durum, cumle))
            self.assertEqual(k["gosterge"], [dict(ad="ortalama bekleme", deger="3,5 dakika")])
            v.append(dict(kart=k, model=m, arama=None, soru='<script>"A" & B</script>'))
            for ad, metin in (("pano", sayfa.pano(v)), ("rapor", sayfa.rapor(v))):
                self.assertIn(rozet, metin)
                self.assertIn("&lt;script&gt;&quot;A&quot; &amp; B&lt;/script&gt;", metin)
                self.assertIn("default-src 'none'; style-src 'unsafe-inline'", metin)
                self.assertNotRegex(metin, r"(?i)<\s*(script|iframe|link|img|object)\b|javascript:|\son\w+\s*=")
                self.assertNotRegex(metin, r"(?i)\bsrc\s*=|@import|url\s*\(")
                self.assertEqual(re.findall(r'(?i)\bhref\s*=\s*(?:"[^"]*"|\'[^\']*\'|\S*)', metin),
                                 ['href="rapor.html"'] if ad == "pano" else [])
        self.assertEqual(sayfa.ozet([x["kart"] for x in v]),
                         "4 karar incelendi: 1 hazır, 1 açık, 1 hedefi tutan yok, 1 yalnız ölçüm.")
        self.assertIn("&lt;etiket&gt; &amp; örnek", sayfa.rapor(v))
        self.assertIn("@page", sayfa.rapor(v))

    def test_belirsiz_rakip(self):
        s, r = dict(deger=2), dict(deger=1, kisitlar=["belirsiz"])
        m = dict(karar=dict(alan="adet", kaynak="Ekip"))
        o = dict(no=1, neden="secildi", fark=None)
        y = dict(secenekler=[s, r], oneri=o, belirli=False)
        for fark in (None, dict(kesin=True), dict(kesin=False)):
            o["fark"] = fark
            self.assertEqual(sayfa._model_sozu(y, m, s), ("acik",
                "Önerilen seçenek: Ekip 2 adet. Daha iyi olabilecek bir seçenekte koşullar belirsiz kaldı."))
        m["amac"] = dict(yon="kucult", olcu=dict(ad="kaynak_adedi", kaynak="Ekip"))
        for yon, n, durum in (("kucult", 1, "acik"), ("kucult", 3, "hazir"),
                              ("buyult", 1, "hazir"), ("buyult", 3, "acik")):
            o["fark"], m["amac"]["yon"], r["deger"] = None, yon, n
            self.assertEqual(sayfa._model_sozu(y, m, s)[0], durum)
        r["kisitlar"].append("saglamaz")
        self.assertEqual(sayfa._model_sozu(y, m, s)[0], "hazir")

    def test_kisa_sayilar(self):
        bek, pay, adet = O(), dict(O(), ad="doluluk"), dict(O(), ad="kaynak_adedi")
        uclu = dict(ort=3.484054, aralik=[2.907857, 4.06025])
        for o, x, kosul, beklenen in (
            (bek, uclu, [], "3,5 dakika (aralık 2,9 ile 4,1)"),
            (bek, dict(ort=3.484054, aralik=[2.907857, None]), [], "3,5 dakika (en az 2,9)"),
            (bek, dict(ort=None, aralik=None), [], "hesaplanamadı"),
            (bek, dict(ort=0.657502, aralik=None), [], "0,66 dakika (yaklaşık 39,5 saniye)"),
            (bek, dict(ort=480, aralik=None), [], "480 dakika (8 saat)"),
            (bek, dict(ort=125.26, aralik=None), [], "125,3 dakika (yaklaşık 2,1 saat)"),
            (bek, dict(ort=0, aralik=[0, 0]), [], "0 dakika (aralık 0 ile 0)"),
            (pay, dict(ort=0.053613, aralik=[0.040591, 0.066635]), [], "yüzde 5,4 (aralık yüzde 4,1 ile 6,7)"),
            (pay, dict(ort=0.99996, aralik=None), [], "yüzde 99,996"),
            (pay, dict(ort=0.000012, aralik=None), [], "yüzde 0,0012"),
            (adet, dict(ort=3, aralik=None), [], "3 adet"),
            # Eşiği aşan veya tutan sayı, yuvarlanınca öbür tarafta görünmez.
            (bek, dict(ort=8.004, aralik=None), [8], "8,004 dakika"),
            (bek, dict(ort=7.96, aralik=None), [8], "7,96 dakika"),
            (bek, dict(ort=8, aralik=None), [8], "8 dakika"),
            (pay, dict(ort=0.1002, aralik=None), [0.1], "yüzde 10,02"),
            # Yanındaki tanıdık birim de sınırı gözetir, uçlar kendi birimini taşır.
            (bek, dict(ort=481, aralik=None), [480], "481 dakika (yaklaşık 8,02 saat)"),
            (bek, dict(ort=479, aralik=None), [480], "479 dakika (yaklaşık 7,98 saat)"),
            (bek, dict(ort=0.000087, aralik=None), [], "0,000087 dakika (yaklaşık 0,0052 saniye)"),
            (dict(O(), ad="biten"), dict(ort=1234567.25, aralik=None), [], "1234567,2 iş"),
            # Birim karşılığı altı ondalıkta sınırdan ayrışmıyorsa hiç yazılmaz.
            (bek, dict(ort=1440.0005, aralik=None), [1440], "1440,001 dakika"),
            (bek, dict(ort=1440.0008, aralik=None), [1440.001], "1440 dakika (yaklaşık 1 gün)"),
            (bek, dict(ort=60.00002, aralik=[59, 61]), [60], "60,00002 dakika (aralık 59 ile 61)"),
            (bek, dict(ort=1440.01, aralik=None), [1440], "1440,01 dakika (yaklaşık 1,00001 gün)"),
            (bek, dict(ort=1440, aralik=None), [1440], "1440 dakika (1 gün)"),
            (bek, dict(ort=70, aralik=None), [70], "70 dakika (yaklaşık 1,166667 saat)"),
            (bek, dict(ort=0.996, aralik=None), [], "1 dakika"),
            (bek, dict(ort=0.996, aralik=None), [1], "0,996 dakika (yaklaşık 59,8 saniye)"),
            (bek, dict(ort=2951, aralik=None), [2880], "2951 dakika (yaklaşık 2,05 gün)"),
            (bek, dict(ort=1511, aralik=[1359.94, 1662.06]), [],
             "1511 dakika (yaklaşık 1 gün) (aralık 1359,9 ile 1662,1 dakika)"),
            (bek, dict(ort=120, aralik=[90, None]), [], "120 dakika (2 saat) (en az 90 dakika)"),
            # Farklı uçlar aynı sayıya dönüşmez.
            (bek, dict(ort=5.01, aralik=[5.001, 5.02]), [], "5,01 dakika (aralık 5 ile 5,02)"),
        ):
            with self.subTest(beklenen):
                kosullar = [dict(olcu=o, sinir="en_cok", deger=d) for d in kosul]
                ort, soz = sayfa._kisa_olcum(o, x, kosullar)
                self.assertEqual(soz, beklenen)
                self.assertTrue(soz.startswith(ort))
        self.assertEqual(sayfa._kisa_olcum(bek, dict(ort=8.004, aralik=None),
                                           [dict(olcu=dict(bek, tur="Araç"), deger=8)])[1], "8 dakika")

    def test_kart_kisa_rapor_tam(self):
        x = dict(ort=3.484054, aralik=[2.907857, 4.06025])
        m = dict(karar=None, olculer=[O()])
        y = dict(belirli=False, oneri=dict(no=None, neden="karar-yok", fark=None),
                 secenekler=[dict(deger=None, olculer=[x])], varsayim=[], okuma=[])
        k = dict(no=1, **sayfa.kart(y, m, None))
        self.assertEqual(k["cumle"], "Ölçüm: ortalama bekleme 3,5 dakika.")
        self.assertEqual(k["sonuc"]["secenekler"][0]["olculer"][0], x)
        v = [dict(kart=k, model=m, arama=None, soru=None)]
        pano, rapor = sayfa.pano(v), sayfa.rapor(v)
        self.assertIn("3,5 dakika (aralık 2,9 ile 4,1)", pano)
        self.assertNotIn("3,484054", pano)
        self.assertIn(sayfa.YUVARLAMA, re.sub(r"<[^>]+>", "", pano))
        self.assertIn('<a href="rapor.html">ayrıntılı rapordadır</a>', pano)
        self.assertIn("3,484054 dakika (aralık 2,907857 dakika ile 4,06025 dakika)", rapor)
        self.assertNotIn(sayfa.YUVARLAMA, rapor)

    def test_plan_yok(self):
        y = dict(sonuc=dict(durum="yok_kanitli", plan=None), planlar=[{}, {}], plan_kalan=3,
                 cumle=["Hedefi tutan plan yok."])
        k = sayfa.kart(y, {}, dict(mod="en_ucuz"))
        self.assertEqual((k["durum"], k["cumle"]), ("yok", "Hedefi tutan plan yok."))
        self.assertEqual(k["gosterge"], [dict(ad="denenen seçenek", deger="5")])

    def test_oneri_yok_ait(self):
        s = dict(deger=2, olculer=[dict(ort=3.5, aralik=None)])
        m_karar = dict(karar=dict(alan="adet", kaynak="Ekip"), olculer=[O()])
        m_yok = dict(karar=None, olculer=[O()])
        beklenen = "Öneri yok. Aşağıdaki ölçüler yalnız ilk seçeneğe ait: Ekip 2 adet."
        for neden, no, m, var in (
            ("uygun-yok", None, m_karar, True),
            ("amac-yok", None, m_karar, True),
            ("secildi", 1, m_karar, False),
            ("karar-yok", None, m_yok, False),
        ):
            with self.subTest(neden=neden):
                y = dict(belirli=True, oneri=dict(no=no, neden=neden, fark=None),
                         secenekler=[s], varsayim=[], okuma=[])
                k = dict(no=1, **sayfa.kart(y, m, None))
                html_pano = sayfa.pano([dict(kart=k, model=m, arama=None, soru=None)])
                if var:
                    self.assertEqual(k["ait"], beklenen)
                    self.assertIn(f'</p><p class="ait">{beklenen}</p><dl class="gosterge">', html_pano)
                else:
                    self.assertNotIn("ait", k)
                    self.assertNotIn('class="ait"', html_pano)

    def test_ozet_sifir_yok(self):
        durumlar = (("hazir", "hazır"), ("acik", "açık"),
                    ("yok", "hedefi tutan yok"), ("olcum", "yalnız ölçüm"))
        for maske in range(1, 16):
            sec = [(d, ad) for i, (d, ad) in enumerate(durumlar) if maske & (1 << i)]
            kartlar = [dict(durum=d) for i, (d, _) in enumerate(sec, 1) for _ in range(i)]
            beklenen = (f"{len(kartlar)} karar incelendi: "
                        + ", ".join(f"{i} {ad}" for i, (_, ad) in enumerate(sec, 1)) + ".")
            self.assertEqual(sayfa.ozet(kartlar), beklenen)

    def test_varsayim_sozleri(self):
        m = dict(
            ufuk=480, karar=dict(alan="adet", kaynak="Usta", secenekler=[2, 3]),
            kaynaklar=[dict(ad="Usta", adet=1)],
            asamalar=[dict(ad="Tezgâh", sinir=4)],
            turler=[dict(ad="İş", gelis=dict(dagilim="ustel", ortalama=10),
                         sure=[dict(dagilim="sabit", deger=60)],
                         sabir=dict(dagilim="sabit", deger=30))],
            olculer=[O()],
        )
        a = dict(
            mod="en_ucuz", para="TL", hedefler=[dict(olcu=O(), sinir="en_cok", deger=10)],
            kararlar=[
                dict(tur="adet", kaynak="Usta", alt=1, ust=3, maliyet=10),
                dict(tur="sayi", yol="/turler/0/gelis/ortalama", alt=8, ust=12, adim=.5, maliyet=0),
            ],
            duyarlilik=[dict(yol="/turler/0/gelis/ortalama", yuzde=15)],
        )
        beklenen = (
            ("/arama/kararlar/0/alt", "Usta adedi için alt sınır 1"),
            ("/arama/kararlar/0/ust", "Usta adedi için üst sınır 3"),
            ("/arama/kararlar/1/alt", "İş geliş aralığı için alt sınır 8"),
            ("/arama/kararlar/1/ust", "İş geliş aralığı için üst sınır 12"),
            ("/arama/kararlar/1/adim", "İş geliş aralığı için adım 0,5"),
            ("/arama/duyarlilik/0/yuzde", "İş geliş aralığı için duyarlılık oranı yüzde 15"),
            ("/kaynaklar/0/adet", "Usta için modeldeki adet 1"),
            ("/asamalar/0/sinir", "Tezgâh bekleme yeri 4"),
            ("/turler/0/gelis/ortalama", "İş geliş aralığı 10 dakika"),
            ("/turler/0/sure/0/deger", "İş Tezgâh süresi 60 dakika (1 saat)"),
            ("/turler/0/sabir/deger", "İş sabrı 30 dakika"),
        )
        for yol, soz in beklenen:
            with self.subTest(yol=yol):
                self.assertEqual(arama.varsayim_sozu(m, a, yol), soz)
        y_m = dict(belirli=True, oneri=dict(no=1, neden="secildi", fark=None),
                   secenekler=[dict(deger=2, olculer=[dict(ort=1, aralik=None)])],
                   varsayim=["/ufuk", "/karar/secenekler/0"], okuma=[])
        k_m = dict(no=1, **sayfa.kart(y_m, m, None))
        rapor_m = sayfa.rapor([dict(kart=k_m, model=m, arama=None, soru=None)])
        self.assertIn("<h3>Varsayımlar</h3><p>koşu süresi 480 dakika.</p><p>1. seçenek, 2 adet.</p>", rapor_m)
        y_a = dict(sonuc=dict(durum="kanitli", plan=1),
                   planlar=[dict(no=1, deger=[1, 8], hukum="saglar", maliyet=10,
                                 hedefler=[dict(ort=2, aralik=None)])],
                   cumle=["Hedef tamam."], varsayim=[yol for yol, _ in beklenen], okuma=[])
        k_a = dict(no=1, **sayfa.kart(y_a, m, a))
        rapor_a = sayfa.rapor([dict(kart=k_a, model=m, arama=a, soru=None)])
        for yol, soz in beklenen:
            self.assertIn(f"<p>{soz}.</p>", rapor_a)
            self.assertNotIn(yol, rapor_a)

    def test_rapor_secilen_plan(self):
        m = dict(karar=dict(alan="adet", kaynak="Ekip"), olculer=[O()])
        a = dict(mod="en_ucuz", para="TL",
                 kararlar=[dict(tur="adet", kaynak="Ekip", alt=1, ust=2, maliyet=10)],
                 hedefler=[dict(olcu=O(), sinir="en_cok", deger=10)])
        planlar = [
            dict(no=1, deger=[1], hukum="saglamaz", maliyet=10, hedefler=[dict(ort=12, aralik=None)]),
            dict(no=2, deger=[2], hukum="saglar", maliyet=20, hedefler=[dict(ort=5, aralik=None)]),
        ]
        for durum, plan, beklenen_ek in (
            ("kanitli", 2, "Ekip 2 adet · önerilen"),
            ("aday", 1, "Ekip 1 adet · aday"),
            ("yok_kanitli", None, None),
        ):
            with self.subTest(durum=durum):
                y = dict(sonuc=dict(durum=durum, plan=plan), planlar=planlar,
                         cumle=["Özet."], varsayim=[], okuma=[])
                k = dict(no=1, **sayfa.kart(y, m, a))
                rapor_html = sayfa.rapor([dict(kart=k, model=m, arama=a, soru=None)])
                if beklenen_ek is None:
                    self.assertNotIn('class="secilen"', rapor_html)
                    self.assertNotIn("· önerilen", rapor_html)
                    self.assertNotIn("· aday", rapor_html)
                else:
                    self.assertEqual(rapor_html.count('<tr class="secilen">'), 1)
                    self.assertIn(f'<tr class="secilen"><td data-ad="No">{plan}</td>'
                                  f'<td data-ad="Plan">{beklenen_ek}</td>', rapor_html)
        y_m = dict(belirli=True, oneri=dict(no=1, neden="secildi", fark=None),
                   secenekler=[dict(deger=2, olculer=[dict(ort=3, aralik=None)])],
                   varsayim=[], okuma=[])
        k_m = dict(no=1, **sayfa.kart(y_m, m, None))
        rapor_m = sayfa.rapor([dict(kart=k_m, model=m, arama=None, soru=None)])
        self.assertNotIn('class="secilen"', rapor_m)
        self.assertNotIn("· önerilen", rapor_m)
        self.assertNotIn("· aday", rapor_m)
        pano._ornek([dict(tur="eniyi", durum="hazir")])


if __name__ == "__main__":
    unittest.main()

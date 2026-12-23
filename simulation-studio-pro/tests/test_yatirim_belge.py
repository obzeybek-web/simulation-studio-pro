"""Yönetici özeti, fizibilite raporu ve sunum: ortak sayılar, her karar durumu, OOXML bütünlüğü, kaçışlar ve bozuk kayıt."""
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import posixpath
import re
import sys
import tempfile
import unittest
from unittest import mock
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import cizim
import kip
import lab
import yatirim_belge
import yatirim_report
from site_plan import digest
from test_filo import KUCUK, degis
from test_kip import KISA_C, RAST, SADE

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
BOS = {"meta", "br", "path", "circle", "rect", "link", "img", "input", "hr"}
UCLU = dict(yatirimlar=[dict(KUCUK["yatirimlar"][0], id=f"t{i}", kisa=f"{i}. torna", ad=f"{i}. torna ve ekibi", tutar=4_000_000, hatlar=[dict(KUCUK["yatirimlar"][0]["hatlar"][0], id=f"T{i}")],
                             ekipler=[dict(KUCUK["yatirimlar"][0]["ekipler"][0], id=f"E{i}")]) for i in (2, 3)])


class Okur(HTMLParser):
    """Etiketlerin kapandığını denetler, görünen metni ve bağlantı hedeflerini toplar."""

    def __init__(self, metin):
        super().__init__()
        self.yigin, self.metin, self.kimlik, self.hedef, self.etiket = [], [], [], [], set()
        self.feed(metin)

    def handle_starttag(self, ad, oz):
        oz = dict(oz)
        self.etiket.add(ad)
        self.kimlik += [oz["id"]] if "id" in oz else []
        self.hedef += [oz["href"][1:]] if oz.get("href", "").startswith("#") else []
        if ad not in BOS:
            self.yigin.append(ad)

    def handle_startendtag(self, ad, oz):
        self.etiket.add(ad)

    def handle_endtag(self, ad):
        assert self.yigin and self.yigin[-1] == ad, (ad, self.yigin[-3:])
        self.yigin.pop()

    def handle_data(self, d):
        if self.yigin and self.yigin[-1] not in ("style", "title"):
            self.metin.append(d)


def duzen(b):
    """Her slaytta görünen düzen metni: uyarı, altlık."""
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        kullanilan = {posixpath.basename(r.get("Target")) for x in z.namelist() if re.fullmatch(r"ppt/slides/_rels/slide\d+\.xml\.rels", x) for r in ET.fromstring(z.read(x)) if r.get("Type").endswith("/slideLayout")}
        ana = " ".join(t.text or "" for t in ET.fromstring(z.read("ppt/slideMasters/slideMaster1.xml")).iter(A + "t"))
        return [ana + " " + " ".join(t.text or "" for t in ET.fromstring(z.read("ppt/slideLayouts/" + x)).iter(A + "t")) for x in sorted(kullanilan)]


def slaytlar(b):
    """Döner: slayt başına görünen metin parçaları."""
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        adlar = sorted((x for x in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", x)), key=lambda x: int(re.search(r"\d+", x)[0]))
        return [[t.text or "" for t in ET.fromstring(z.read(x)).iter(A + "t")] for x in adlar]


class Belgeler(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        C = kip.sinirlar("C", **KISA_C)
        girdi = dict(kesin=(SADE, None), dogrulandi=(RAST, C), degisti=(degis(RAST, tohum=2), C), belirsiz=(degis(RAST, hizmet__asgari_zamaninda_bp=9750), None),
                     uygulanamaz=(degis(SADE, butce=[1] * 5), None), eksik=(degis(SADE, maliyet__isletme=None), None),
                     esit=(degis(SADE, iskonto_bp=0, yatirimlar__0__tutar=12_800_000, maliyet__aksayan_gorev=5000, butce=[10**9] * 5, hizmet=dict(asgari_zamaninda_bp=5000, stres_asgari_bp=5000)), None),
                     kosullu=(KUCUK, None), omur=(degis(SADE, yatirimlar__0__omur_yil=3), None), uclu=(degis(SADE, **UCLU), None))
        cls.kayit = {ad: json.loads(json.dumps(yatirim_report.kayit(veri, s, isci=1)[0])) for ad, (veri, s) in girdi.items()}
        cls.belge = {ad: yatirim_belge.belgeler(D) for ad, D in cls.kayit.items()}

    def test_uc_belge_ayni_sayilari_yazar(self):
        """Ana tutar, fark, eşik, seçim ve açık nedenler üç belgede de vardır ve kayıttaki değerden türer."""
        for ad, D in self.kayit.items():
            o = yatirim_belge.Olgu(D)
            html = {k: Okur(self.belge[ad][k].decode("utf-8")) for k in ("ozet.html", "fizibilite.html")}
            metin = {k: " ".join(v.metin) for k, v in html.items()} | {"sunum.pptx": " ".join(sum(slaytlar(self.belge[ad]["sunum.pptx"]), []))}
            p = next(p for p in D["planlar"] if p["kod"] == D["karar"]["aday"])
            self.assertTrue(all(yatirim_belge.UYARI in m for m in [metin["ozet.html"], metin["fizibilite.html"], *duzen(self.belge[ad]["sunum.pptx"])]), ad)
            beklenen = ["Gerçek yatırım: GİTME", D["deney"][:16], "English summary" if ad else "", *o.adimlar()]
            beklenen += [cizim.sayi(p["npv"] / 1e6) + " milyon TL"] if p["npv"] is not None else ["bilinmiyor"]
            beklenen += [f"eşik %{D['girdi']['hizmet']['asgari_zamaninda_bp'] / 100:g}".replace(".", ",")]
            beklenen += ["Seçilen takvim" if D["karar"]["en_iyi"] and not D["karar"]["acik"] else "Geçici seçim" if D["karar"]["en_iyi"] else "En yakın plan, öneri değildir"]
            for belge, m in metin.items():
                for b in beklenen:
                    self.assertIn(b, m, (ad, belge))
                self.assertEqual(bool(re.search(r"Model içinde: GİT\b", m)), ad == "dogrulandi", (ad, belge))
                self.assertIsNone(re.search(r"\b(None|undefined|nan|inf|Fraction)\b|[{}]", m), (ad, belge))

    def test_html_kapali_cevrimdisi_ve_bagli(self):
        for ad, dosyalar in self.belge.items():
            for k in ("ozet.html", "fizibilite.html"):
                ham = dosyalar[k].decode("utf-8")
                o = Okur(ham)
                with self.subTest(ad=ad, belge=k):
                    self.assertEqual((o.yigin, set(o.hedef) - set(o.kimlik), len(o.kimlik) - len(set(o.kimlik))), (["html"][:len(o.yigin)], set(), 0))
                    self.assertFalse(o.etiket & {"script", "img", "link", "iframe", "object", "form", "video"})
                    self.assertIsNone(re.search(r"https?:|url\(|@import|[A-Za-z]:\\|/Users/|file:|\son\w+=", ham))
                    self.assertIn("default-src 'none'", ham)
                    self.assertIn('<html lang="tr">', ham)
                    self.assertIn("@page", ham)

    def test_sunum_ooxml_butunlugu(self):
        for ad, dosyalar in self.belge.items():
            with self.subTest(ad=ad), zipfile.ZipFile(io.BytesIO(dosyalar["sunum.pptx"])) as z:
                self.assertIsNone(z.testzip())
                adlar, agac = z.namelist(), {}
                self.assertEqual((adlar[0], len(adlar)), ("[Content_Types].xml", len(set(adlar))))
                for x in adlar:
                    agac[x] = ET.fromstring(z.read(x))
                tur = {x.get("PartName") for x in agac["[Content_Types].xml"] if x.get("PartName")}
                self.assertEqual(tur, {"/" + x for x in adlar if x != "[Content_Types].xml" and not x.endswith(".rels")})
                for x in adlar:
                    if x.endswith(".rels"):
                        temel = posixpath.dirname(posixpath.dirname(x))
                        kimlik = {}
                        for r in agac[x]:
                            self.assertNotEqual(r.get("TargetMode"), "External")
                            kimlik[r.get("Id")] = posixpath.normpath(posixpath.join(temel, r.get("Target")))
                            self.assertIn(kimlik[r.get("Id")], adlar)
                        kaynak = posixpath.join(temel, posixpath.basename(x)[:-5])
                        if kaynak in agac:
                            kullanilan = {v for e in agac[kaynak].iter() for k, v in e.attrib.items() if k.startswith(R)}
                            self.assertTrue(kullanilan <= set(kimlik), kaynak)
                slayt = [x for x in adlar if re.fullmatch(r"ppt/slides/slide\d+\.xml", x)]
                self.assertTrue(10 <= len(slayt) <= 14, len(slayt))
                for x in slayt:
                    kimlik = [e.get("id") for e in agac[x].iter(P + "cNvPr")]
                    self.assertEqual(len(kimlik), len(set(kimlik)), x)
                    baslik = [e for e in agac[x].iter(P + "ph") if e.get("type") in ("title", "ctrTitle")]
                    self.assertEqual(len(baslik), 1, x)
                    for e in agac[x].iter(A + "ext"):
                        self.assertTrue(int(e.get("cx")) >= 0 and int(e.get("cy")) >= 0)
                    for grup in agac[x].iter(P + "grpSp"):
                        self.assertGreater(len(grup.find(f"{P}nvGrpSpPr/{P}cNvPr").get("descr")), 20)  # Grafiğin yazılı karşılığı.
                    for t in agac[x].iter(A + "tbl"):
                        sutun = len(t.findall(f"{A}tblGrid/{A}gridCol"))
                        self.assertTrue(all(len(r.findall(A + "tc")) == sutun for r in t.findall(A + "tr")), x)
                ham = b"".join(z.read(x) for x in adlar)
                self.assertIsNone(re.search(rb"TargetMode|[A-Za-z]:\\|/Users/|<dcterms:created|lastModifiedBy", ham))
                self.assertEqual({x.date_time for x in z.infolist()}, {(1980, 1, 1, 0, 0, 0)})

    def test_ayni_kayit_ayni_bayt_ve_benzetim_yok(self):
        with mock.patch.object(kip, "kos", side_effect=AssertionError("Benzetim başladı.")):
            for ad in ("degisti", "eksik"):
                self.assertEqual(yatirim_belge.belgeler(self.kayit[ad]), self.belge[ad])

    def test_kosullar_ve_donumler_kayittan(self):
        D, o = self.kayit["kosullu"], yatirim_belge.Olgu(self.kayit["kosullu"])
        satir = {a: b for a, b, _ in o.kosullar()}
        for k in D["duyarlilik"]["kosul"]:
            self.assertEqual(satir[k["ad"]] == "Karar aynı", k["secim"] == D["duyarlilik"]["temel"])
        self.assertEqual({x[0] for x in o.donumler()}, {t["ad"] for t in D["duyarlilik"]["tutar"] if t["alt"] or t["ust"]})
        metin = " ".join(Okur(self.belge["kosullu"]["fizibilite.html"].decode("utf-8")).metin)
        for t in D["duyarlilik"]["tutar"]:
            for uc in (t["alt"], t["ust"]):
                if uc:
                    self.assertIn(cizim.sayi(uc["tl"], 0) + " TL", metin)

    def test_kip_ve_kapsam_durust(self):
        """Eksik sayım tam arama diye, B sonucu teyitli diye yazılmaz."""
        tam = " ".join(Okur(self.belge["kesin"]["ozet.html"].decode("utf-8")).metin)
        self.assertIn("Bağımsız teyit yapılmadı.", tam)
        eksik = json.loads(json.dumps(self.kayit["kesin"]))
        eksik["arama"].update(tam_sayim=False, benzetilen=8, denenmeyen=2)
        for p in eksik["planlar"][-2:]:
            p.update(durum="denenmedi", npv=None, kalem=None, normal=[], stres=[], dugum=None)
        belge = yatirim_belge.belgeler(eksik)
        for k in ("ozet.html", "fizibilite.html"):
            m = " ".join(Okur(belge[k].decode("utf-8")).metin)
            self.assertIn("10 planın 8 tanesi", m)
        self.assertIn("Denenmeyen planlar daha iyi olabilir.", " ".join(sum(slaytlar(belge["sunum.pptx"]), [])))

    def test_girdi_metni_isaretleme_olmaz(self):
        kotu = '</a:t><script>&"\'<b>'
        D = json.loads(json.dumps(yatirim_report.kayit(degis(SADE, yatirimlar__0__kisa=kotu, yeniden_dagitim__kisa="<i>&amp;"), isci=1)[0]))
        belge = yatirim_belge.belgeler(D)
        for k in ("ozet.html", "fizibilite.html"):
            o = Okur(belge[k].decode("utf-8"))
            self.assertFalse(o.etiket & {"script", "i", "a:t"})
            self.assertIn(kotu, " ".join(o.metin))
        self.assertIn(kotu, " ".join(sum(slaytlar(belge["sunum.pptx"]), [])))

    def test_komut_ve_bozuk_kayit(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "k").mkdir()
            icerik = yatirim_report.yaz(self.kayit["degisti"])
            for ad, b in icerik.items():
                (d / "k" / ad).write_bytes(b)
            r = lab.main(["yatirim-belge", str(d / "k"), str(d / "b1")])
            r2 = lab.main(["yatirim-belge", str(d / "k" / "yatirim.json"), str(d / "b2")])
            self.assertEqual((sorted(r["dosyalar"]), r["dosyalar"], r["benzetim_yapildi"]), (["fizibilite.html", "ozet.html", "sunum.pptx"], r2["dosyalar"], False))
            self.assertEqual({p.name: p.read_bytes() for p in (d / "b1").iterdir()}, self.belge["degisti"])
            for kotu in ([str(d / "k"), str(d / "b1")], [str(d / "k")], [str(d / "yok"), str(d / "b3")], [str(d / "k" / "yatirim.html"), str(d / "b3")], [str(d / "k"), str(d / "b3"), "--mod", "C"]):
                with self.subTest(kotu=len(kotu)), self.assertRaises(ValueError):
                    lab.main(["yatirim-belge", *kotu])
            D = self.kayit["degisti"]
            imzali = lambda v: v | dict(deney=digest({k: x for k, x in v.items() if k != "deney"}))
            for ad, v in dict(tutar=D | dict(karar=D["karar"] | dict(en_iyi="d0-2")), onay=imzali(D | dict(yatirim_onayi=True)), eski=imzali(D | dict(sema="filo-yatirim-sonuc-1")), liste=[1], bos={}).items():
                (d / f"{ad}.json").write_text(json.dumps(v), encoding="utf-8")
                with self.subTest(ad=ad), self.assertRaises(ValueError):
                    lab.main(["yatirim-belge", str(d / f"{ad}.json"), str(d / "b3")])
            self.assertEqual({p.name for p in d.iterdir() if p.is_dir()}, {"k", "b1", "b2"})


class Cizimler(unittest.TestCase):
    def test_sayi_bicimi(self):
        for x, n, beklenen in ((1234567.25, 1, "1.234.567,3"), (-.04, 1, "0,0"), (-1.25, 1, "−1,3"), (0, 0, "0"), (999.5, 0, "1.000"), (None, 1, "yok")):
            self.assertEqual(cizim.sayi(x, n), beklenen)

    def test_esik_yuvarlamasi_yaniltmaz(self):
        """Eşiğin altındaki değer eşikteymiş gibi yazılmaz, tek basamakta aynı görünen ortalama ve sınır ayrılır."""
        self.assertEqual([yatirim_belge.yuz_esik(x, 9700) for x in (.96996, .97, .9812, .96949)], ["%96,996"[:7], "%97,0", "%98,1", "%96,9"])
        self.assertEqual((yatirim_belge.ayri(100.06, 100.14), yatirim_belge.ayri(5, 9.04), yatirim_belge.ayri(3, 3)), (("100,06", "100,14"), ("5,0", "9,0"), ("3,0", "3,0")))

    def test_etiketler_ayrilir(self):
        for y in ([10, 11, 12], [100, 100, 100], [50, 10, 51]):
            a = sorted(cizim.ayir(y, 20, 0, 100))
            self.assertTrue(all(q - p >= 20 - 1e-9 for p, q in zip(a, a[1:])) and a[0] >= 0 and a[-1] <= 100, a)


if __name__ == "__main__":
    unittest.main()

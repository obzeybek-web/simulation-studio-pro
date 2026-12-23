"""Yatırım sayfası ve belgelerinin dört ifadesi: ayrı tohum satırının kıyası, ek tekrarın yapılmama nedeni, taban seçimine ait notlar, çürüyen seçimin başlığı.

Sayfa testleri, kayıttan üretilen yatirim.html içindeki betiği küçük bir belge taklidiyle Node'da çalıştırır ve ekrana yazılacak metni okur. Kaynak metin aranmaz.
"kurgu" yazan kayıtlarda benzetim sayımının üstüne elle aksama yazılır (test_kesinlik.kurgu).
"""
import copy
from functools import lru_cache
import io
from itertools import count
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unittest
from unittest import mock
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import kip
import olcer
import yatirim
import yatirim_belge
import yatirim_report
from test_filo import KUCUK, degis
from test_kesinlik import B, C, GECIS, UCUZ, bir_kez, kayit
from test_kip import SADE

TABAN_NOTU = "taban yarım, gerek belirlenmedi"
UCUZLAR = ("d0-0", "d1-0", "d0-4", "d1-4")
BETIK = r"""
class Node{
 constructor(ad){this.tagName=ad.toUpperCase();this.cocuk=[];this.style={};this.hidden=false;this.classList={add(){},toggle(){}}}
 append(...x){this.cocuk.push(...x)} replaceChildren(...x){this.cocuk=x} setAttribute(){} addEventListener(){} closest(){return new Node('div')}
 get textContent(){return this.cocuk.map(c=>c instanceof Node?c.textContent:String(c)).join('')} set textContent(v){this.cocuk=[String(v)]}
 bul(ad){return this.cocuk.flatMap(c=>c instanceof Node?[...(c.tagName===ad?[c]:[]),...c.bul(ad)]:[])}
}
const cikti=JSON.parse(require('node:fs').readFileSync(0,'utf8')).map(([veri,kod])=>{
 const y={},al=i=>y[i]||=new Node('div');al('veri').textContent=veri;
 new Function('document','window','Node',kod+'\nust();gerekce();duyarlilik();')({getElementById:al,createElement:a=>new Node(a)},{matchMedia:()=>({matches:false})},Node);
 return {bas:al('karar').cocuk[0].textContent,karar:al('karar').textContent,kapsam:al('kapsam').cocuk.map(e=>e.cocuk.map(c=>c instanceof Node?c.textContent:c)),gerekce:al('gerekce').textContent,
  kosul:al('kosullar').bul('TR').slice(1).map(r=>r.cocuk.map(c=>c.textContent)),tutar:al('tutarlar').textContent};
});
console.log(JSON.stringify(cikti));
"""


def ekran(*kayitlar):
    """Her kayıt için sayfanın üst kararı, kapsam satırları, gerekçesi, koşul tablosu ve tutar notları."""
    istek = []
    for D in kayitlar:
        parca = re.findall(r"<script(?: [^>]*)?>(.*?)</script>", yatirim_report.yaz(D)["yatirim.html"].decode("utf-8"), re.S)
        kod, ayrac, _ = parca[-1].partition("\nust();takvim();")
        assert ayrac, "Sayfanın başlatma satırı bulunamadı."
        istek.append((parca[-3], kod))
    r = subprocess.run([shutil.which("node"), "-e", BETIK], input=json.dumps(istek), capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout)


def ek_satiri(x):
    """Kapsam listesinin ek tekrar satırı."""
    return next(k for k in x["kapsam"] if k[0].startswith("Ek tekrar yok") or "taze gelecek" in k[0])


def tohum_satiri(x):
    return next(r for r in x["kosul"] if r[0].startswith("Başka gelecekler"))


@lru_cache(1)
def ornekler():
    """ad -> kayıt. Bütün benzetim burada bir kez koşar, testler yalnız metne bakar."""
    kosul, c2 = KUCUK["duyarlilik"]["kosullar"][:2], kip.sinirlar("C", degerlendirme=2_000)
    son = dict(
        baska=kayit(degis(UCUZ, duyarlilik__kosullar=kosul, teyit__tohumlar=[7]), c2, harita=GECIS),
        birakti=kayit(degis(UCUZ, duyarlilik__kosullar=kosul, teyit__tohumlar=[7]), B, harita=dict(ana={k: "belirsiz" for k in UCUZLAR[:3]}, ek={k: "asar" for k in UCUZLAR})),
        yok=kayit(degis(KUCUK, turler__0__ariza_10000_saat=[20] * 5, hizmet=dict(asgari_zamaninda_bp=9700, stres_asgari_bp=9000), teyit__tohumlar=[7], tohum=2), B),
        secim=kayit(degis(KUCUK, teyit__tohumlar=[7]), B), tam_c=kayit(SADE, C), hizli=kayit(UCUZ, B, harita=GECIS), gecti=kayit(UCUZ, C, harita=GECIS),
        # Teyide iki aday sığar. Dondurulan ucuz plan seçimi çürütür, üç rakip de sınanmadan kalır.
        cift=kayit(UCUZ, kip.sinirlar("C", degerlendirme=1_000, teyit_payi=5), harita=dict(ana={k: "belirsiz" for k in UCUZLAR}, ek={k: "belirsiz" for k in UCUZLAR}, teyit={k: "asar" for k in UCUZLAR[1:]})),
        esit=kayit(degis(SADE, yeniden_dagitim__yillik_gider=0), C, harita=dict(teyit={"d0-2": "asar"})))
    kes = lambda ad, veri, s, harita=None, **k: kayit(veri, s, {**son[ad]["hesap"]["yapilan"], **k}, harita)
    son.update(teyit_yarim=kes("tam_c", SADE, C, teyit=12), teyit_araliksiz=kes("tam_c", SADE, C, teyit=5), taban_yarim=kes("tam_c", SADE, C, ana=5, teyit=0), ek_hic=kes("gecti", UCUZ, C, GECIS, ek=0, teyit=0))
    uzun = degis(SADE, tekrar=40)
    tam = kayit(uzun, B)
    son["taban_aralikli"] = kayit(uzun, B, {**tam["hesap"]["yapilan"], "ana": 18})
    son["sinama_yarim"] = kayit(uzun, B, {**tam["hesap"]["yapilan"], "sinama": False})
    asil = yatirim.is_kos

    def bellek_dolar(is_):  # Sınama işleri başlayınca bellek dolar. Taban ve karar aşaması bitmiştir.
        dolu.extend([1] * (is_[0] == "darbogaz"))
        return asil(is_)
    dolu = []
    with mock.patch.object(yatirim, "is_kos", bellek_dolar), mock.patch.object(olcer, "bellek", lambda: (9_000.0, 9_000.0) if dolu else (50.0, 50.0)):
        son["bellek_sinamada"] = kayit(SADE, B)
    c = count()
    with mock.patch.object(olcer, "bellek", lambda: (9_000.0, 9_000.0) if next(c) >= 4 else (50.0, 50.0)):
        son["bellek_tabanda"] = kayit(uzun, B)
    for k in ("baska", "secim"):  # Kurgu: siparişi bütçeye bağlı ama 0–5 kat arasında hiç dönüm noktası olmayan tutar.
        D = son[f"{k}_donmeyen"] = copy.deepcopy(son[k])
        D["duyarlilik"]["tutar"][0].update(asagi=[], yukari=[], alt=None, ust=None, butce_tl=12_345_678)
    return son


class Ortak(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        yama = mock.patch.object(yatirim, "is_kos", bir_kez)
        yama.start()
        cls.addClassCleanup(yama.stop)
        cls.D = ornekler()


class Ornekler(Ortak):
    def test_kayitlar_istenen_durumda(self):
        """Metin testlerinin dayandığı kayıtlar gerçekten o durumdadır."""
        D = self.D
        self.assertEqual({k: D[k]["duyarlilik"]["kiyas"] for k in ("baska", "birakti", "yok", "secim")}, dict(baska="baska_plan", birakti="baska_plan", yok="yok", secim="secim"))
        self.assertEqual([D[k]["karar"]["en_iyi"] is None for k in ("baska", "birakti", "yok", "secim")], [False, True, False, False])
        self.assertTrue(all(len(D[k]["teyit"]) == 1 for k in ("baska", "birakti", "yok", "secim")))
        self.assertEqual((D["cift"]["karar"]["teyit"], len(D["cift"]["karar"]["sinanmayan"])), ("dogrulanmadi", 3))
        self.assertEqual((D["esit"]["karar"]["durum"], D["esit"]["karar"]["teyit"]), ("esit", "dogrulanmadi"))
        yarim = {k: v for k, v in D.items() if v["hesap"]["kismi"]}
        self.assertEqual(set(yarim), {"teyit_yarim", "teyit_araliksiz", "taban_yarim", "ek_hic", "taban_aralikli", "sinama_yarim", "bellek_sinamada", "bellek_tabanda"})
        self.assertEqual({k for k, v in yarim.items() if v["ek_tekrar"]["gerek"]}, {"ek_hic"})
        self.assertEqual({k for k, v in yarim.items() if v["hesap"]["yapilan"]["ana"] < v["hesap"]["planlanan"]["ana"]}, {"taban_yarim", "taban_aralikli", "bellek_tabanda"})


@unittest.skipUnless(shutil.which("node"), "Node gerekli")
class Sayfa(Ortak):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.x = dict(zip(cls.D, ekran(*cls.D.values())))

    def test_ayri_tohum_satiri_kiminle_kiyaslandigini_yazar(self):
        """Tablonun öteki satırları taban seçimiyle kıyaslanır, bu satır son seçimle. Ölçü aynıysa veya son seçim yoksa not yazılmaz."""
        self.assertEqual({k: "seçilen planla kıyas" in tohum_satiri(self.x[k])[0] for k in ("baska", "yok", "birakti", "secim")}, dict(baska=True, yok=True, birakti=False, secim=False))
        for k in ("baska", "yok", "secim"):
            D = self.D[k]
            self.assertEqual(tohum_satiri(self.x[k])[2], "Aynı" if D["teyit"][0]["secim"] == D["karar"]["en_iyi"] else "Değişti", k)
        self.assertEqual(tohum_satiri(self.x["birakti"])[2], "")
        self.assertFalse([r for x in self.x.values() for r in x["kosul"] if "seçilen planla kıyas" in r[0] and not r[0].startswith("Başka gelecekler")])

    def test_ek_tekrar_neden_yok(self):
        beklenen = dict(tam_c="gerek görülmedi", secim="gerek görülmedi", teyit_yarim="gerek görülmedi", teyit_araliksiz="gerek görülmedi", sinama_yarim="gerek görülmedi", bellek_sinamada="gerek görülmedi",
                        taban_yarim=TABAN_NOTU, taban_aralikli=TABAN_NOTU, bellek_tabanda=TABAN_NOTU, ek_hic="süre veya bellek yetmedi")
        self.assertEqual({k: ek_satiri(self.x[k]) for k in beklenen}, {k: ["Ek tekrar yok", v] for k, v in beklenen.items()})

    def test_bellek_sure_diye_yazilmaz(self):
        """Kayıt sınırı hangisinin doldurduğunu saklamaz. Bu yüzden sayfa hiçbir yarım kayıtta yalnız süreyi suçlamaz."""
        for k, x in self.x.items():
            with self.subTest(ad=k):
                self.assertNotRegex(json.dumps(x, ensure_ascii=False), r"[Ss]üre yetme")
        self.assertIn("Süre veya bellek yetmediği için aralık hesaplanamadı.", self.x["teyit_araliksiz"]["gerekce"])

    def test_tutar_notlari_olculen_secimi_soyler(self):
        for k in ("baska", "birakti"):
            t = self.x[k]["tutar"]
            self.assertIn("Taban seçimini döndürmeyen tutarlar, bugünkü değerleriyle: ", t)
            self.assertNotRegex(t, r"\b[Kk]arar")
        t = self.x["baska_donmeyen"]["tutar"]
        self.assertIn("0–5 kat arasında taban seçimi değişmiyor.Sipariş yılının bütçesine en çok 12.345.678 TL sığar.", t)
        self.assertNotRegex(t, r"\b[Kk]arar")
        self.assertIn("0–5 kat arasında karar değişmiyor.", self.x["secim_donmeyen"]["tutar"])
        t = self.x["secim"]["tutar"]
        self.assertRegex(t, r"Bir tutar ne kadar değişirse karar döner\?.*Yazılan tutara kadar karar aynıdır\.")
        self.assertNotIn("aban seçimi", t)

    def test_curuyen_secimin_basligi(self):
        """Teyit seçimi doğrulamadıysa ilk söz budur, belge de aynı şeyi söyler. Sınanmayan rakip gerekçede durur."""
        for k in ("cift", "esit", "gecti"):
            self.assertEqual(self.x[k]["bas"], "Geçici seçim. Teyit seçimi doğrulamadı, karar açık", k)
            self.assertEqual(yatirim_belge.Olgu(self.D[k]).sonuc(), "Bağımsız teyit modelin seçimini doğrulamadı, karar açık", k)
        self.assertIn("Sınanmayan rakip: 3 plan", self.x["cift"]["gerekce"])
        self.assertEqual(self.x["hizli"]["bas"], "Geçici seçim. Daha iyi olabilecek 1 plan sınanmadı")


class Belge(Ortak):
    def test_fizibilite_ve_sunum_olculen_secimi_soyler(self):
        """Görünen metin, erişilebilir ad ve slayt çiziminin açıklaması birlikte okunur."""
        for k, taban in (("baska", True), ("birakti", True), ("secim", False)):
            b = yatirim_belge.belgeler(self.D[k])
            rapor = b["fizibilite.html"].decode("utf-8")
            bolum = re.search(r"<h2[^>]*>\d+\. Kararı ne değiştirir\?</h2>(.*?)</section>", rapor, re.S)[1]
            with zipfile.ZipFile(io.BytesIO(b["sunum.pptx"])) as z:
                slayt = " ".join(z.read(x).decode("utf-8") for x in z.namelist() if x.startswith("ppt/slides/slide"))
            with self.subTest(ad=k):
                self.assertTrue(yatirim_belge.Olgu(self.D[k]).donumler())
                for m, asil in (("ne zaman değişir?", "Karar "), ("aynı kaldığı tutar aralığı", "Kararın ")):
                    ad = asil.replace("Kararın", "Taban seçiminin").replace("Karar ", "Taban seçimi ")
                    self.assertEqual((ad + m in bolum, asil + m in bolum), (taban, not taban), m)
                self.assertEqual(("Koşullara göre taban seçimi" in bolum, "Koşullara göre karar" in bolum), (taban, not taban))
                self.assertEqual(("Taban seçiminin aynı kaldığı tutar aralığı" in slayt, "Kararın aynı kaldığı tutar aralığı" in slayt), (taban, not taban))


if __name__ == "__main__":
    unittest.main()

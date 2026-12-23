"""Yanlış kesinliğe karşı testler: yarım hesap, sınanmayan rakip, eşitlik, tutarın ve değişim hesabının dayanağı, önbellek biçimi.

"kurgu" yazan testlerde benzetim sayımının üstüne elle aksama yazılır. Örnekte arıza olmadığı için her plan her gelecekte aynıdır ve
hangi planın hangi aşamada elendiği tam olarak kurulabilir.
"""
import ast
import copy
from itertools import count
import json
from pathlib import Path
import pickle
import re
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import cizim
import kip
import lab
import olcer
import onbellek
import yatirim
import yatirim_belge
import yatirim_report
from site_plan import digest
from test_filo import KUCUK, degis
from test_kip import KISA_C, RAST, SADE, duz, sahte_saat
from test_yatirim_belge import Okur, slaytlar

B, C = kip.sinirlar("B"), kip.sinirlar("C", **KISA_C)
# Hizmet eşiği gevşek, aksama bedeli önemsiz: maliyet sırası d0-0 < d1-0 < d0-4 < d1-4 < d0-3 < d1-3 < d0-2 ...
UCUZ = degis(SADE, hizmet=dict(asgari_zamaninda_bp=5000, stres_asgari_bp=5000), maliyet__aksayan_gorev=1, yeniden_dagitim__yillik_gider=20_000)
GECIS = dict(ana={"d0-0": "belirsiz", "d1-4": "belirsiz", "d1-0": "asar"}, ek={"d0-4": "asar", "d0-0": "asar"}, teyit={"d0-4": "asar", "d0-0": "asar"})
KESIN_SOZ = r"[Ss]eçilen takvim|[Gg]eçici seçim|en düşük maliyetli|öne çıkarıyor|seçimi doğruladı|seçim doğrulandı|\boptim|Karar aynı|[Ss]elected schedule|confirmed"


_ISLER, _is_kos = {}, yatirim.is_kos


def bir_kez(is_):
    """Akış testleri aynı benzetimi onlarca kez ister. Aynı işin sonucu süreç içinde saklanır, her okuyana kendi kopyası verilir.

    Komut, doğrulama ve önbellek testleri bunu kullanmaz, onlar her seferinde gerçekten koşar (YarimKomut, OnbellekBicimi).
    """
    k = repr(is_)
    if k not in _ISLER:
        _ISLER[k] = pickle.dumps(_is_kos(is_))
    return pickle.loads(_ISLER[k])


def kurgu(harita):
    """harita: aşama -> plan -> 'asar' veya 'belirsiz'. Yalnız planın kendi 5. yıl düğümünün aksaması değişir."""
    asil, M = kip.Kosucu.dugum, yatirim.model(UCUZ)
    gorev, plan = yatirim.yillik_gorev(M)[4], {p["kod"]: p for p in M["planlar"]}
    son = {k: yatirim.agac(M, [p])[0][-2]["no"] for k, p in plan.items()}

    def dugum(K, kollar, sinir=None):
        ham = asil(K, kollar, sinir)
        for ad, _, dugumler, *_ in kollar:
            for kod, tur in harita.get(ad, {}).items():
                for j in [j for j, x in enumerate(dugumler) if x["no"] == son[kod]]:
                    ham[ad] = [[((gorev if tur == "asar" else gorev * (r % 2), *v[0][1:]), *v[1:]) if i == j else v for i, v in enumerate(t)] for r, t in enumerate(ham[ad])]
        return ham
    return mock.patch.object(kip.Kosucu, "dugum", dugum)


def kayit(veri, s, program=None, harita=None, **k):
    with kurgu(harita or {}):
        return json.loads(json.dumps(yatirim_report.kayit(veri, s, program, isci=1, **k)[0]))


def metinler(D):
    """Üç belgenin görünen metni."""
    b = yatirim_belge.belgeler(D)
    return {k: " ".join(Okur(b[k].decode("utf-8")).metin) for k in ("ozet.html", "fizibilite.html")} | {"sunum.pptx": " ".join(sum(slaytlar(b["sunum.pptx"]), []))}


class Yardimci(unittest.TestCase):
    is_kos = staticmethod(bir_kez)

    @classmethod
    def setUpClass(cls):
        yama = mock.patch.object(yatirim, "is_kos", cls.is_kos)
        yama.start()
        cls.addClassCleanup(yama.stop)

    def yarim(self, D):
        """Yarım kaydın hiçbir alanı ve alt kararı kesin sonuç taşımaz. Görülen yalnız on_iz ve on_* alanlarındadır."""
        k, e, t = D["karar"], D["ek_tekrar"], D["teyit_grubu"]
        self.assertTrue(D["hesap"]["kismi"] and D["hesap"]["kalan"] and D["hesap"]["yapilan"] != D["hesap"]["planlanan"])
        self.assertEqual((k["durum"], k["en_iyi"], k["ikinci"], k["esitler"], k["belirsiz_ucuz"], k["uygun"], k["ayrinti"], k["taban"], k["dayanak"], k["rakipler"], k["sinanmayan"]), ("kismi", None, None, [], [], None, None, None, None, [], []))
        self.assertEqual((e["sonuc"], e["secim"], e["taban_secim"], D["duyarlilik"], D["teyit"]), ("kismi", None, None, None, []))
        self.assertEqual((k["teyit"], t and t["sonuc"]), ("kismi", "kismi") if t else (None, None))
        self.assertIn("kısmi, kesin seçim yapılmadı", k["acik"][0])
        self.assertEqual(set(k["on_iz"]), {"durum", "secim", "ikinci", "esitler", "belirsiz_ucuz", "uygun", "dayanak", "taban", "rakipler", "sinanmayan"})
        self.assertNotEqual(k["on_iz"]["durum"], "kismi")
        self.assertEqual(k["aday"], k["on_iz"]["secim"] or k["aday"])


class SureVeBellek(Yardimci):
    """Koruma hesabın herhangi bir anında tetiklenebilir. Kayıt ya yarımdır ve kesin seçim taşımaz ya da kesintisiz koşunun aynısıdır."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.adet = count()
        with mock.patch.object(kip, "time", SimpleNamespace(perf_counter=lambda: next(cls.adet) * 1e-6)):
            out, _ = kip.kos(SADE, C, isci=1)
        cls.tam, cls.toplam = duz(out), next(cls.adet)

    def kesim(self, an):
        """an'ıncı bakıştan sonra saat sınırı çok aşar."""
        c = count()
        with mock.patch.object(kip, "time", SimpleNamespace(perf_counter=lambda: (lambda i: i * 1e-6 + 1e5 * (i >= an))(next(c)))):
            out, K = kip.kos(SADE, C, isci=1)
            return out, K, K.gecen()

    def test_sure_her_anda(self):
        gorulen = set()
        for an in sorted({8, *(self.toplam * k // 11 for k in range(1, 11)), self.toplam - 25}):
            with self.subTest(an=an):
                out, K, _ = self.kesim(an)
                if out["hesap"]["kismi"]:
                    self.yarim(out)
                    self.assertEqual(K.durduran or "sure", "sure")
                    self.assertEqual(duz(kip.kos(SADE, C, out["hesap"]["yapilan"], isci=1)[0]), duz(out))  # Doğrulama aynı yarım kaydı verir, tamamlamaz.
                    y, p = out["hesap"]["yapilan"], out["hesap"]["planlanan"]
                    gorulen.add("taban" if y["ana"] < p["ana"] else "teyit" if y["teyit"] < p["teyit"] else "sinama")
                else:
                    self.assertEqual(duz(out), self.tam)
                    gorulen.add("tam")
        self.assertTrue(gorulen >= {"taban", "teyit"}, gorulen)

    def test_son_is_sinirda_biterse_kayit_tamdir(self):
        """Bütün işler bittiyse süre aşılmış olsa bile kayıt kesintisiz koşunun aynısıdır. Aşım ölçümde görünür, durduran boştur."""
        out, K, gecen = self.kesim(self.toplam - 2)
        self.assertGreater(gecen, C["saniye"])
        self.assertEqual((out["hesap"]["kismi"], duz(out)), (False, self.tam))
        o = yatirim_report.olcum(K, C, out["hesap"], 1e5, False)
        self.assertEqual((o["durduran"], o["sinir_icinde"]["sure"]), (None, False))

    def test_sinama_ortasinda_dolarsa(self):
        """Darboğaz ve kapatma işleri başladıktan sonra dolan sınır da yeni iş verdirmez. Yarım sınama yazılmaz, biten iz yeniden koşmaz."""
        for neden in ("sure", "bellek"):
            saat, mib, kosan = [0.0], [50.0], []

            def is_kos(is_):
                kosan.append(is_[0])
                if is_[0] == "darbogaz":
                    if neden == "sure":
                        saat[0] = 1e5
                    else:
                        mib[0] = 9_000.0
                return bir_kez(is_)
            with self.subTest(neden=neden), mock.patch.object(kip, "time", SimpleNamespace(perf_counter=lambda: saat[0])), mock.patch.object(olcer, "bellek", lambda: (mib[0], mib[0])), mock.patch.object(yatirim, "is_kos", is_kos):
                out, K = kip.kos(SADE, B, isci=1)
                self.yarim(out)
                self.assertEqual((out["hesap"]["yapilan"]["sinama"], K.durduran, kosan.count("iz"), kosan.count("darbogaz"), kosan.count("kapatma")), (False, neden, 1, 1, 0))
                self.assertEqual((out["darbogaz"], out["kapatma"], out["hesap"]["kalan"][0]), (None, None, "Darboğaz ve kaynak kapatma sınamaları yapılmadı."))
            self.assertEqual(duz(kip.kos(SADE, B, out["hesap"]["yapilan"], isci=1)[0]), duz(out))

    def test_bellek_her_anda(self):
        gorulen = set()
        for an in (2, 15, 60, 90, 130, 10**6):
            c = count()
            with self.subTest(an=an), mock.patch.object(olcer, "bellek", lambda: (9_000.0, 9_000.0) if next(c) >= an else (50.0, 50.0)):
                out, K = kip.kos(SADE, C, isci=1)
            gorulen.add(out["hesap"]["kismi"])
            if out["hesap"]["kismi"]:
                self.yarim(out)
                self.assertEqual(K.durduran, "bellek")
            else:
                self.assertEqual(duz(out), self.tam)
        self.assertEqual(gorulen, {True, False})


class YarimPlan(Yardimci):
    """Her aşamanın tek tek yarım kaldığı kayıtlar ve belgeleri."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.veri = degis(UCUZ, duyarlilik__kosullar=KUCUK["duyarlilik"]["kosullar"][:2], teyit__tohumlar=[7])
        cls.s = kip.sinirlar("C", degerlendirme=2_000)
        cls.tam = kayit(cls.veri, cls.s, harita=GECIS)
        cls.plan = cls.tam["hesap"]["yapilan"]

    def kes(self, **k):
        return kayit(self.veri, self.s, {**self.plan, **k}, GECIS)

    def test_her_asama_yarim_kalabilir(self):
        self.assertEqual((self.plan["ek"], self.plan["kosul"], self.plan["tohum"], self.tam["hesap"]["kismi"]), (64, [0, 1], [0], False))
        for ad, k, asama in (("taban, aralıksız", dict(ana=5), None), ("ek hiç", dict(ek=0), None), ("ek, aralıksız", dict(ek=5), None), ("ek, aralıklı", dict(ek=20), None),
                             ("teyit hiç", dict(teyit=0), "yarim"), ("teyit, aralıklı", dict(teyit=12), "yarim"), ("sınama", dict(sinama=False), "bitti"), ("koşul", dict(kosul=[0]), "bitti"), ("tohum", dict(tohum=[]), "bitti")):
            with self.subTest(ad=ad):
                D = self.kes(**k)
                self.yarim(D)
                t = D["teyit_grubu"]
                self.assertEqual(t is not None, asama is not None)  # Yarım arama dondurulup teyit edilmez.
                if t:  # Teyidin kendi bulgusu ancak planlanan bütün gelecekler bittiyse ön iz olarak durur.
                    self.assertEqual(t["on_sonuc"], None if asama == "yarim" else self.tam["teyit_grubu"]["sonuc"])
                o = yatirim_belge.Olgu(D)
                self.assertEqual((o.sonuc(), o.kapi()[1][0], o.kosullar(), o.donumler(), o.neden(), len(o.kapilar())), ("Hesap yarım kaldı, kesin seçim yok", "Model içinde: GİTME", [], [], [], 1))
        for belge, m in metinler(D).items():
            self.assertIsNone(re.search(KESIN_SOZ, m), belge)
            self.assertIn("Kısmi sonuç", m)
            self.assertIn("Ön iz. Hesap yarım, kesin seçim değildir", m)
            self.assertNotIn("hiçbiri bütün koşulları sağlamıyor", m)
        for belge, m in metinler(self.kes(ana=5)).items():  # On gelecek bile bitmediyse ön izde plan da yoktur.
            self.assertIn("Hesap yarım. En yakın plan, öneri değildir", m, belge)
            self.assertIsNone(re.search(KESIN_SOZ, m), belge)

    def test_taban_yanli_secimine_dusulmez(self):
        """Ek tekrar ondan az gelecekte kesilirse taban seçimi sonuç olmaz, yalnız ön izde ve dayanağıyla görünür."""
        D = self.kes(ek=5)
        self.assertEqual((D["karar"]["on_iz"]["secim"], D["karar"]["on_iz"]["dayanak"], D["ek_tekrar"]["on_sonuc"], self.tam["karar"]["en_iyi"]), ("d0-4", "taban", "yetersiz", "d0-3"))


class YarimKomut(Yardimci):
    """Komut satırı, doğrulama ve önbellek. Benzetim her seferinde gerçekten koşar."""

    is_kos = staticmethod(_is_kos)

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = Path(d.name)

    def test_komut_ve_dogrulama(self):
        """Komut özeti, yeniden doğrulama ve belge komutu yarım kayıtta aynı şeyi söyler. Sonradan kazanan yazılmış yarım kayıt reddedilir."""
        girdi = self.d / "g.json"
        girdi.write_text(json.dumps(degis(RAST, tekrar=40), ensure_ascii=False), encoding="utf-8")
        ek = ["--dosya", str(girdi), "--yerel-izin"]
        with mock.patch.object(kip, "time", sahte_saat(.5)):
            r = lab.main(["yatirim", str(self.d / "k"), *ek, "--isci", "1"])
        v = lab.main(["yatirim-dogrula", str(self.d / "k"), *ek])
        for x in (r, v):
            self.assertEqual((x["kismi"], x["karar"], x["secim"], x["ikinci"], x["siparis_yili"], x["bugunku_maliyet_tl"], x["maliyet_dayanagi"], x["en_yakin"], x["ek_tekrar"]["sonuc"]), (True, "kismi", None, None, None, None, None, None, "kismi"))
            self.assertEqual((x["on_iz"]["plan"], x["deney"]), ("d0-2", r["deney"]))
            self.assertIn("seçim veya öneri değildir", x["on_iz"]["not"])
        self.assertEqual((r["olcum"]["durduran"], v["olcum"]["durduran"]), ("sure", None))
        b = lab.main(["yatirim-belge", str(self.d / "k"), str(self.d / "b")])
        self.assertEqual((b["kismi"], b["karar"], b["secim"]), (True, "kismi", None))
        D = json.loads((self.d / "k" / "yatirim.json").read_text(encoding="utf-8"))
        for ad, degisen in dict(kazanan=dict(karar=dict(D["karar"], en_iyi="d0-2", durum="secildi")), etiket=dict(hesap=dict(D["hesap"], kismi=False))).items():
            kotu = {k: x for k, x in (D | degisen).items() if k != "deney"}
            (self.d / f"{ad}.json").write_text(json.dumps(kotu | dict(deney=digest(kotu))), encoding="utf-8")
            with self.subTest(ad=ad), self.assertRaises(ValueError):
                lab.main(["yatirim-belge", str(self.d / f"{ad}.json"), str(self.d / "b2")])

    def test_onbellek_yarim_hesabi_karara_cevirmez(self):
        """Önbellek yalnız ham sayım tutar. Yarım koşudan kalan kayıtlarla biten koşu soğuk koşunun aynısıdır, yine yarım kalırsa yine seçim yoktur."""
        klasor = self.d / "onb"
        for _ in range(2):
            with mock.patch.object(kip, "time", sahte_saat(20)):
                out, K = kip.kos(RAST, C, onbellek=onbellek.Onbellek(klasor, RAST), isci=1)
            self.yarim(out)
        self.assertNotIn(b"karar", b"".join(p.read_bytes() for p in klasor.iterdir()))
        tam, K = kip.kos(RAST, C, onbellek=onbellek.Onbellek(klasor, RAST), isci=1)
        self.assertGreater(K.onbellek.sayac["okunan"], 0)
        self.assertEqual((duz(tam), tam["hesap"]["kismi"]), (duz(kip.kos(RAST, C, isci=1)[0]), False))


class Rakipler(Yardimci):
    """Seçimin yerini alabilecek her plan ya sınanır ya da adıyla açık bırakılır."""

    def rakip_kumesi(self, D):
        """Kaydın kendi tablolarından, kip.py kodu kullanılmadan: bütçesi ve hizmeti elenmemiş, maliyeti kesin yüksek olmayan planlar."""
        k, taze = D["karar"], {p["kod"]: p["fark"] for p in D["ek_tekrar"]["planlar"]}
        M = yatirim.model(D["girdi"])
        plan = {p["kod"]: p for p in D["planlar"]}
        son = set()
        for kod, p in plan.items():
            if kod == k["en_iyi"] or p["durum"] not in ("uygun", "belirsiz"):
                continue
            # Arızasız örnekte maliyet farkı her gelecekte aynıdır, aralığın alt ucu ortalamadır. Aksama bedeli 1 TL olduğu için kurgu bunu değiştirmez.
            alt = taze[kod]["aralik"][0] if kod in taze else p["npv"] - plan[k["en_iyi"]]["npv"] - 2 * yatirim.yillik_gorev(M)[4]
            if alt <= 0:
                son.add(kod)
        return son

    def test_pahali_plana_gecis(self):
        """Ek tekrar daha pahalı plana geçince tabanda pahalı duran belirsiz plan ucuz rakip olur. İlk sürüm bunu teyit etmeden 'doğrulandı' yazıyordu."""
        hizli, genis = kayit(UCUZ, B, harita=GECIS), kayit(UCUZ, C, harita=GECIS)
        for D in (hizli, genis):
            self.assertEqual((D["karar"]["taban"]["en_iyi"], D["ek_tekrar"]["adaylar"], D["ek_tekrar"]["sonuc"], D["karar"]["en_iyi"]), ("d0-4", ["d0-4", "d0-0", "d0-3"], "degisti", "d0-3"))
            self.assertEqual({r["kod"] for r in D["karar"]["rakipler"]}, {"d1-4"})
            self.assertEqual({r["kod"] for r in D["karar"]["rakipler"]}, self.rakip_kumesi(D))
            self.assertEqual(D["karar"]["belirsiz_ucuz"], ["d1-4"])
        self.assertEqual((hizli["karar"]["sinanmayan"], hizli["karar"]["acik"]), (["d1-4"], ["Daha iyi olabilecek 1 plan taze geleceklerde sınanmadı.", "Bağımsız teyit yapılmadı."]))
        self.assertEqual((genis["teyit_grubu"]["dondurma"]["adaylar"][:2], genis["karar"]["sinanmayan"], genis["karar"]["teyit"]), (["d0-3", "d1-4"], [], "dogrulanmadi"))
        for m in metinler(hizli).values():
            self.assertRegex(m, "Sınanmayan rakip plan")
        o, o2 = yatirim_belge.Olgu(genis), yatirim_belge.Olgu(hizli)  # Teyidin çürüttüğü seçim koşullu öneri bile değildir, sınanmayan rakibi olan seçim koşulludur.
        self.assertEqual((o.sonuc(), o.kapi()[1][0], len(o.kapilar())), ("Bağımsız teyit modelin seçimini doğrulamadı, karar açık", "Model içinde: GİTME", 1))
        self.assertEqual((o2.kapi()[1][0], len(o2.kapilar())), ("Model içinde: KOŞULLU", 2))
        risk = {a: (b, c) for a, b, c in o.riskler()}  # Çürüyen seçim için hiçbir öneri "seçilen takvimde kalın" demez, daha iyi çıkan plan ilk risktir.
        self.assertEqual((o.riskler()[0][0], o2.riskler()[0][0]), ("Teyit seçimi doğrulamadı", "Sınanmayan rakip plan"))
        self.assertRegex(risk["Teyit seçimi doğrulamadı"][0], rf"^{re.escape(o.ad('d1-4'))}, 20 teyit geleceğinde .* daha ucuz ve her koşulu sağlıyor\.$")
        for m in metinler(genis).values():
            self.assertNotIn("seçilen takvimde kalın", m)
            self.assertIn("Seçilen takvimi sipariş etmeyin", m)
        self.assertIn(f"{o.ad('d1-4')}: ", metinler(genis)["ozet.html"])
        for m in metinler(hizli).values():  # Ek tekrarda yer vardı, plan sonradan rakip oldu.
            self.assertNotIn("sığmadı", m)
        for m in metinler(genis).values():
            self.assertNotIn("öne çıkarıyor", m)
        elenen = copy.deepcopy(GECIS)
        elenen["teyit"]["d1-4"] = "asar"  # Rakip teyitte gerçekten elenirse karar kapanabilir.
        D = kayit(UCUZ, C, harita=elenen)
        self.assertEqual((D["karar"]["teyit"], D["karar"]["acik"]), ("dogrulandi", []))
        self.assertIn(f"Teyit yalnız dondurulan {len(D['teyit_grubu']['planlar'])} adayı kapsar.", metinler(D)["ozet.html"])
        self.assertRegex(metinler(D)["fizibilite.html"], r"güvencesi yalnız dondurulan 5 aday içindir\. Öteki 5 planın 5 tanesi önceki aşamalarda tek tek %95 aralıkla elendi\. Bunlar güvenceye girmez\.")

    def test_uctan_cok_ucuz_rakip(self):
        """Dört ucuz ve belirsiz plan varken ek tekrara üçü sığar. Dördüncü B'de adıyla açık kalır, C'de teyide girer."""
        harita = dict(ana={k: "belirsiz" for k in ("d0-0", "d1-0", "d0-4", "d1-4")}, ek={k: "asar" for k in ("d0-0", "d1-0", "d0-4")}, teyit={k: "asar" for k in ("d0-0", "d1-0", "d0-4")})
        D = kayit(UCUZ, B, harita=harita)
        self.assertEqual((D["ek_tekrar"]["adaylar"], D["karar"]["en_iyi"], D["karar"]["sinanmayan"]), (["d0-3", "d0-0", "d1-0", "d0-4"], "d0-3", ["d1-4"]))
        self.assertIn("4 planın en ucuz görünen 3 tanesi alındı", D["ek_tekrar"]["neden"])
        self.assertIn("Daha iyi olabilecek 1 plan taze geleceklerde sınanmadı.", D["karar"]["acik"])
        D = kayit(UCUZ, C, harita=harita)
        self.assertEqual((set(D["teyit_grubu"]["dondurma"]["adaylar"]) >= {"d0-3", "d1-4", "d0-0", "d1-0", "d0-4"}, D["karar"]["teyit"], D["karar"]["sinanmayan"]), (True, "dogrulanmadi", []))
        o, n = yatirim_belge.Olgu(D), len(D["teyit_grubu"]["planlar"])  # Slayta en çok dört aday sığar. Seçimi çürüten rakip her zaman slayttadır, gerisi sayıyla yazılır.
        (ilk, *oteki), disarida = o.one_cikan(4)
        self.assertEqual((ilk["kod"], oteki[0]["kod"], len(oteki), disarida, len(o.one_cikan()[0])), ("d0-3", "d1-4", 3, n - 4, n))
        self.assertIn(f"Dondurulan öteki {n - 4} adayın sonucu fizibilite raporundadır.", metinler(D)["sunum.pptx"])
        for kod in D["teyit_grubu"]["dondurma"]["adaylar"]:
            self.assertIn(o.ad(kod), metinler(D)["fizibilite.html"])

    def test_teyide_sigmayan_rakip_dogrulamayi_engeller(self):
        """Teyit payı iki adaya yetiyor. Dondurulan iki plan her şeyi sağlasa bile dışarıda kalan rakip yüzünden doğrulandı yazılmaz."""
        harita = dict(ana={k: "belirsiz" for k in ("d0-0", "d1-0", "d0-4", "d1-4")}, teyit={k: "asar" for k in ("d0-0", "d1-0", "d0-4", "d1-4")})
        harita["ek"] = dict(harita["ana"])
        D = kayit(UCUZ, kip.sinirlar("C", degerlendirme=1_000, teyit_payi=5), harita=harita)
        d = D["teyit_grubu"]["dondurma"]
        self.assertEqual((len(d["adaylar"]), len(d["kapsam_disi"]), D["karar"]["sinanmayan"] == d["kapsam_disi"], D["karar"]["teyit"]), (2, 3, True, "belirsiz"))
        self.assertGreaterEqual(d["tekrar"], 10)
        self.assertIn("Daha iyi olabilecek 3 plan teyide sığmadı.", D["karar"]["acik"])
        self.assertIn("3 tanesi elenemedi ama teyide sığmadı", metinler(D)["fizibilite.html"])

    def test_ek_tekrar_hicbirini_secmezse_sinanmayan_uygunlar_yazilir(self):
        """Tabanda seçilen d1-4 ve üç ucuz rakibi taze geleceklerde elenir. Tabanda uygun görünen pahalı planlar hiç sınanmadı."""
        harita = dict(ana={k: "belirsiz" for k in ("d0-0", "d1-0", "d0-4")}, ek={k: "asar" for k in ("d0-0", "d1-0", "d0-4", "d1-4")})
        D = kayit(UCUZ, B, harita=harita)
        self.assertEqual((D["ek_tekrar"]["sonuc"], D["karar"]["durum"], D["karar"]["en_iyi"]), ("acik", "belirsiz", None))
        self.assertEqual((D["karar"]["taban"]["en_iyi"], set(D["karar"]["sinanmayan"])), ("d1-4", {p["kod"] for p in D["planlar"]} - set(D["ek_tekrar"]["adaylar"])))
        self.assertRegex(D["karar"]["acik"][0], r"tabanda sağlayan \d plan ise sınanmadı")
        for m in metinler(D).values():
            self.assertNotIn("Hiçbir plan koşulları", m)
            self.assertNotIn("hiçbiri bütün koşulları sağlamıyor", m)

    def test_tam_esitlik(self):
        """Her gelecekte aynı maliyetli iki uygun plan: seçim sadelik sırasıyladır, bu yazılır ve teyit kesin sonuç veremez."""
        veri = degis(SADE, yeniden_dagitim__yillik_gider=0)
        for s, teyit in ((B, None), (C, "belirsiz")):
            D = kayit(veri, s)
            with self.subTest(kip=s["kip"]):
                self.assertEqual((D["karar"]["durum"], D["karar"]["esitler"], D["karar"]["teyit"], D["ek_tekrar"]["sonuc"]), ("esit", ["d0-2", "d1-2"], teyit, "gereksiz"))
                self.assertIn("Tam eşit maliyetli 1 uygun plan daha var, seçim sadelik sırasıyla yapıldı.", D["karar"]["acik"])
                self.assertEqual([(r["kod"], r["fark"]["aralik"]) for r in D["karar"]["rakipler"]], [("d1-2", [0, 0])])

    def test_kural_teyit_kapsami_ve_yarim_teyit(self):
        """Kuralın kendisi: aynı sayımlar, yalnız dondurma kaydı farklı."""
        veri = degis(SADE, maliyet__aksayan_gorev=1)
        M = yatirim.model(veri)
        plan = {p["kod"]: p for p in M["planlar"]}
        with kip.Kosucu(veri, B, 1, False) as K:
            ham = K.dugum([("x", (), yatirim.agac(M, [plan["d0-2"], plan["d0-1"]])[0], 5, range(12))])["x"]
        d = dict(adaylar=["d0-2", "d0-1"], aralik_sayisi=13)
        for ek, beklenen in (({}, "dogrulandi"), (dict(kapsam_disi=[]), "dogrulandi"), (dict(kapsam_disi=["d1-2"]), "belirsiz"), (dict(tekrar=12), "dogrulandi"), (dict(tekrar=13), "kismi")):
            with self.subTest(ek=ek):
                self.assertEqual(kip.teyit_degerlendir(M, d | ek, ham)["sonuc"], beklenen)

    def test_arizali_ornekte_her_rakip_izlenir(self):
        """Gerçek benzetim: kaydedilen rakip kümesi, ham sayımlardan ayrı hesaplanan kümeye eşittir."""
        for tohum in (2, 3):
            D = kayit(degis(RAST, tohum=tohum), B)
            k = D["karar"]
            if not k["en_iyi"]:
                self.assertEqual(k["rakipler"], [])
                continue
            taze = {p["kod"]: p["fark"] for p in D["ek_tekrar"]["planlar"]}
            M = yatirim.model(D["girdi"])
            agac = yatirim.agac(M, M["planlar"])
            S = yatirim.Ornek(*agac, [t[0] for t in yatirim.is_dugum(D["girdi"], [((), agac[0])], tohum, range(D["arama"]["tekrar"]))], yatirim.yillik_gorev(M))
            iyi, a, bek = yatirim.tekrar_maliyeti(M, S, k["en_iyi"], yatirim.ayar(M)), yatirim.ayar(M), set()
            for p in D["planlar"]:
                if p["kod"] != k["en_iyi"] and p["durum"] in ("uygun", "belirsiz"):
                    f = taze.get(p["kod"]) or yatirim.ozet(x - y for x, y in zip(yatirim.tekrar_maliyeti(M, S, p["kod"], a), iyi))
                    if f["aralik"][0] <= 0:
                        bek.add(p["kod"])
            with self.subTest(tohum=tohum):
                self.assertEqual({r["kod"] for r in k["rakipler"]}, bek)
                self.assertEqual(set(k["sinanmayan"]), bek - set(D["ek_tekrar"]["adaylar"]) - {r["kod"] for r in k["rakipler"] if kip.esit_mi(r)})


class Dayanak(Yardimci):
    """Tutarın hangi geleceklerden geldiği ve değişim hesabının hangi planı ölçtüğü her belgede yazılıdır."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        kosullu = degis(KUCUK, turler__0__ariza_10000_saat=[20] * 5, hizmet=dict(asgari_zamaninda_bp=9700, stres_asgari_bp=9000), teyit__tohumlar=[], tohum=2)
        cls.D = dict(yok=kayit(kosullu, B), baska=kayit(degis(UCUZ, duyarlilik__kosullar=KUCUK["duyarlilik"]["kosullar"][:2]), kip.sinirlar("C", degerlendirme=2_000), harita=GECIS), secim=kayit(KUCUK, B))
        cls.metin = {ad: metinler(D) for ad, D in cls.D.items()}

    def test_uc_durum(self):
        self.assertEqual({ad: (D["duyarlilik"]["kiyas"], D["duyarlilik"]["temel"], D["duyarlilik"]["hedef"]) for ad, D in self.D.items()},
                         dict(yok=("yok", None, "d0-2"), baska=("baska_plan", "d0-4", "d0-3"), secim=("secim", self.D["secim"]["karar"]["en_iyi"], self.D["secim"]["karar"]["en_iyi"])))
        for ad, m in self.metin.items():
            for belge, x in m.items():
                with self.subTest(ad=ad, belge=belge):
                    self.assertNotIn("Seçim olmadığı için", x)
                    if belge == "ozet.html":
                        continue
                    self.assertEqual("Değişim hesabı 10 taban geleceğinde yapılır ve orada kesin seçim yoktu." in x, ad == "yok")
                    self.assertEqual("Aşağıdaki satırlar son seçimin değil, 10 taban geleceğindeki seçimin değerlendirmesidir: İkinci torna 4. yıl." in x, ad == "baska")
                    self.assertEqual("Karar aynı" in x, ad == "secim")
                    self.assertEqual("Taban seçimi aynı" in x, ad == "baska")
        self.assertIn("Değişim hesabı seçilen takvimin değil, taban seçiminin", self.metin["baska"]["sunum.pptx"])
        self.assertIn("Değişim hesabı bu seçim için kullanılamaz", self.metin["yok"]["sunum.pptx"])

    def test_risk_satirlari_son_secimi_anlatir(self):
        """Koşul riskinde 'Seçilen takvim' yalnız son seçimin o koşuldaki durumudur. Aynı koşulda bırakılan taban seçiminin durumu yazılmaz."""
        for ad, D in self.D.items():
            U, o = D["duyarlilik"], yatirim_belge.Olgu(D)
            satir = {r[0]: r[1] for r in o.riskler()}
            self.assertEqual([k["ad"] for k in U["hedef_kosul"]], [k["ad"] for k in U["kosul"]])
            for k, taban in zip(U["hedef_kosul"], U["kosul"]):
                with self.subTest(ad=ad, kosul=k["ad"]):
                    self.assertEqual(k["ad"] in satir, not k["ayni"])
                    self.assertEqual((k["secim"], k["ayni"]), (taban["secim"], taban["secim"] == D["karar"]["en_iyi"]))
                    if k["ad"] in satir:
                        self.assertTrue(satir[k["ad"]].startswith("Seçilen takvim: " + yatirim_belge.kucult(yatirim_belge.DURUM[k["ana_durum"]]) + "."))
                    if U["kiyas"] == "secim":
                        self.assertEqual((k["ana_durum"], k["ana_npv"]), (taban["ana_durum"], taban["ana_npv"]))

    def test_hedef_kosulu_bagimsiz_hesap(self):
        """Son seçimin koşul altındaki durumu ve tutarı, o koşul baştan benzetilerek bulunanla aynıdır."""
        D = self.D["yok"]
        M = yatirim.model(D["girdi"])
        p = next(p for p in M["planlar"] if p["kod"] == D["karar"]["en_iyi"])
        k = D["duyarlilik"]["hedef_kosul"][0]
        agac = yatirim.agac(M, [p])
        S = yatirim.Ornek(*agac, [t[0] for t in yatirim.is_dugum(D["girdi"], [(((k["tur"], k["deger"]),), agac[0])], M["tohum"], range(k["tekrar"]))], yatirim.yillik_gorev(M))
        r = yatirim.degerlendir(M, S, yatirim.ayar(M))[p["kod"]]
        self.assertEqual((k["ana_durum"], k["ana_npv"]), (r["durum"], round(r["npv"])))

    def test_tutarin_dayanagi(self):
        """Ana tutarın yanında taban gelecek sayısı, varsa ek tekrar ve teyit tutarları kendi gelecek sayılarıyla yazılır."""
        for ad, D in self.D.items():
            p, e, t = next(p for p in D["planlar"] if p["kod"] == D["karar"]["en_iyi"]), D["ek_tekrar"], D["teyit_grubu"]
            beklenen = [f"{D['arama']['tekrar']} taban geleceği", f"İki tutar ve fark, {D['arama']['tekrar']} ortak taban geleceğinin ortalamasıdır."]
            asama = [("ek tekrar", e["tekrar"], next(q["npv"]["ort"] for q in e["planlar"] if q["kod"] == p["kod"]))] if e["planlar"] else []
            asama += [("teyit", t["tekrar"], t["planlar"][0]["npv"])] if t else []
            beklenen += [f"{n} {x} geleceğinde {cizim.sayi(tl / 1e6)} milyon TL" for x, n, tl in asama]
            self.assertEqual(yatirim_report.tutarlar(D, p), [("taban", D["arama"]["tekrar"], p["npv"]), *asama])
            for belge, m in self.metin[ad].items():
                for b in beklenen:
                    with self.subTest(ad=ad, belge=belge):
                        self.assertIn(b, m)
            self.assertEqual("Bugünkü maliyet, milyon TL" in self.metin[ad]["fizibilite.html"], True)
            for x, n, _ in asama:
                self.assertIn(f"{yatirim_belge.buyut(x)}, {n} gelecek", self.metin[ad]["fizibilite.html"])

    def test_ozet_orneklem_boyutunu_yazar(self):
        self.assertIn("32 taze gelecekte yeniden sınandı", self.metin["yok"]["ozet.html"])
        self.assertIn(f"{self.D['baska']['teyit_grubu']['tekrar']} yeni gelecekte bir kez sınandı", self.metin["baska"]["ozet.html"])

    def test_eski_sema_reddedilir(self):
        with tempfile.TemporaryDirectory() as d:
            eski = {k: v for k, v in self.D["secim"].items() if k != "deney"} | dict(sema="filo-yatirim-sonuc-2")
            (Path(d) / "e.json").write_text(json.dumps(eski | dict(deney=digest(eski))), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "yeniden üretin"):
                lab.main(["yatirim-belge", str(Path(d) / "e.json"), str(Path(d) / "b")])


class OnbellekBicimi(unittest.TestCase):
    def test_motor_listesi_ice_aktarma_zincirinin_tamami(self):
        """yatirim.py'den başlayarak yüklenirken içe aktarılan yerel dosyalar izlenir, hepsi önbellek anahtarındadır.

        horizon.py'nin katalog komutu üç dosyayı daha işlev içinde yükler, benzetim o işlevi çağırmaz.
        """
        gorulen, sira = set(), ["yatirim.py"]
        while sira:
            ad = sira.pop()
            if ad in gorulen or not (ROOT / "scripts" / ad).is_file():
                continue
            gorulen.add(ad)
            for n in ast.parse((ROOT / "scripts" / ad).read_text(encoding="utf-8")).body:
                sira += [x.name.split(".")[0] + ".py" for x in n.names] if isinstance(n, ast.Import) else [n.module.split(".")[0] + ".py"] if isinstance(n, ast.ImportFrom) and n.module else []
        self.assertEqual(gorulen, set(onbellek.MOTOR))

    def test_sinama_ve_iz_kayitlarinin_bicimi(self):
        """Darboğaz, kapatma ve iz kayıtları: gerçek sonuç kabul edilir, özeti tutan ama biçimi bozuk kayıt kullanılmaz ve sonuç değişmez."""
        isler, asil = [], kip.Kosucu.kos

        def izle(K, liste):
            sonuc = asil(K, liste)
            isler.extend(zip(liste, sonuc))
            return sonuc

        with tempfile.TemporaryDirectory() as d, mock.patch.object(kip.Kosucu, "kos", izle):
            temiz = kip.kos(SADE, B, onbellek=onbellek.Onbellek(d, SADE), isci=1)[0]
            self.assertEqual({i[0] for i, _ in isler}, {"iz", "darbogaz", "kapatma"})
            for is_, x in isler:
                self.assertTrue(kip.bicimli_is(is_, x), is_[0])
                bozuk = [None, {}, 1, x[:-1], [*x, 0], (*x, 0)]
                if is_[0] != "iz":
                    bozuk += [[y[:-1] for y in x], [[-1] * len(y) for y in x], [[.5] * len(y) for y in x], [["1"] * len(y) for y in x]]
                else:
                    bozuk += [({}, *x[1:]), (x[0], x[1][:-1], x[2]), (*x[:2], x[2][:-1]), (*x[:2], [[None] * len(a) for a in x[2]])]
                for kotu in bozuk:
                    self.assertFalse(kip.bicimli_is(is_, kotu), (is_[0], str(kotu)[:60]))
            for p in Path(d).glob("is-*.json"):
                v = json.loads(p.read_bytes())
                v["icerik"] = [[0]]
                p.write_text(json.dumps(v | dict(ozet=digest(v["icerik"]))), encoding="utf-8")
            yeni, K = kip.kos(SADE, B, onbellek=onbellek.Onbellek(d, SADE), isci=1)
            self.assertEqual((duz(yeni), K.onbellek.sayac["bozuk"], K.onbellek.sayac["uyusmayan"]), (duz(temiz), len({json.dumps(onbellek.kodla(list(i[2:])), sort_keys=True) + i[0] for i, _ in isler}), 0))


if __name__ == "__main__":
    unittest.main()

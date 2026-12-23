"""Günün ilk ve son dakikası, sıfır süreli duruş ve tarama metni. Elle çözülen günler, küçük günlerin tamamı, ayrı tam arama ve tahrif."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import akis
import akis_karar
from akis_denetim import denetle
from akis_vaka import dakika, dar_gun, gorev, gun, kucuk_gunler, lok, yedek
import lab
from test_akis_dakika import olaylar, tam_arama, verilen

BAS, SON = 360, 1080


def ilk_gun(*gorevler, hazir=("L1",), yer=4, gelen=None, **yeni):
    """Baştan hazır araçlar ve sahaya gelen L9. L9 06:00'da gelirse 399'da hazır hattında yer ayırır, 405'te hazırdır."""
    return gun(**{**dict(lokomotifler=[*(yedek(k) for k in hazir), gelen or lok("L9", isler=[])], gorevler=list(gorevler), tarama={"lokomotif": "L9", "ust": 5}), **yeni},
               saha={**gun()["saha"], "cikis": {"ad": "Hazır", "aci": 0, "yer": yer}})


def kos(v):
    m = akis.model(v)[0]
    r = akis.kos(m)
    return m, r, denetle(m, r)


def yerler(r, k):
    return next(x for x in r["lokomotifler"] if x["id"] == k)["yerler"]


class IlkDakika(unittest.TestCase):
    """Baştan hazır araç, gün başlarken hazır hattındadır. Hazırlıksız görev ilk dakikadaysa oradaki duruşu sıfır dakikadır."""

    BULGU = ilk_gun(gorev("G1", "L1", BAS, 420, hazirlik=0))

    def test_hazir_arac_ilk_dakikada_cikar(self):
        _, r, ihlal = kos(self.BULGU)
        self.assertEqual((verilen(r), r["aksayan"], r["gorevler"][0]["pay"]), ({"G1": "L1"}, [], 0))
        self.assertEqual(olaylar(r, BAS), [("girdi", "L9", "giris"), ("gorev_plan", "L1", "G1"), ("kalkti", "L1", "G1")])
        self.assertEqual(yerler(r, "L1"), [["cikis", 0, 360, 360], ["gorev", 0, 360, 420], ["dis", 0, 420, 420], ["cikis", 1, 420, SON]])  # 0 numaralı yeri 399'da L9 ayırdı.
        self.assertEqual(ihlal, [])

    def test_deney_ve_tarama_uretilir(self):
        d = akis_karar.deney(self.BULGU)
        self.assertEqual((d["karar"]["durum"], d["tarama"]["oneri"]), ("mudahalesiz", [dict(alt=0, ust=5, aksayan=[])]))
        self.assertEqual(akis_karar.tara(akis.model(self.BULGU)[0], {"lokomotif": "L9", "ust": 3}), [dict(alt=0, ust=3, aksayan=[])])

    def test_komut_kaydeder_ve_dogrular(self):
        with tempfile.TemporaryDirectory() as d:
            girdi = Path(d) / "gun.json"
            girdi.write_text(json.dumps(self.BULGU, ensure_ascii=False), encoding="utf-8")
            ek = [str(Path(d) / "kayit"), "--dosya", str(girdi), "--yerel-izin"]
            r = lab.main(["saha-akis", *ek])
            self.assertEqual((r["durum"], lab.main(["saha-akis-dogrula", *ek])["deney"]), ("mudahalesiz", r["deney"]))

    def test_ilk_dakika_ve_bir_sonraki_hazirlikli_ve_hazirliksiz(self):
        for t in (BAS, BAS + 1):
            for h in (0, 1, 10):
                with self.subTest(ihtiyac=t, hazirlik=h):
                    _, r, ihlal = kos(ilk_gun(gorev("G1", "L1", t, 420, hazirlik=h)))
                    self.assertEqual((ihlal, r["aksayan"], r["gorevler"][0]["pay"], yerler(r, "L1")[:2]), ([], [], t - BAS, [["cikis", 0, BAS, t + h], ["gorev", 0, t + h, 420]]))

    def test_cok_hazir_arac_birlikte_cikar_biri_kalir(self):
        _, r, ihlal = kos(ilk_gun(*(gorev(f"G{i}", f"L{i}", BAS, 420, hazirlik=0) for i in (1, 2)), gorev("G3", "L3", BAS, 420), hazir=("L1", "L2", "L3", "L4"), yer=4))
        self.assertEqual((ihlal, verilen(r)), ([], {"G1": "L1", "G2": "L2", "G3": "L3"}))
        self.assertEqual([yerler(r, f"L{i}")[0] for i in range(1, 5)], [["cikis", 0, 360, 360], ["cikis", 1, 360, 360], ["cikis", 2, 360, 370], ["cikis", 3, 360, SON]])

    def test_ikame_yalniz_uygun_ve_hazir_aractan(self):
        """Plandaki L9 daha yoldadır. Yük aracı L1 uymaz, L2 ilk dakikada yerine çıkar. L2 olmasaydı görev aksardı."""
        for hazir, sonuc in ((("L1", "L2"), ("yedek", "L2")), (("L1",), ("acik", None))):
            with self.subTest(hazir=hazir):
                loklar = [yedek(k, ("yuk",) if k == "L1" else ("yolcu",)) for k in hazir]
                _, r, ihlal = kos(ilk_gun(gorev("G1", "L9", BAS, 420, hazirlik=0), lokomotifler=[*loklar, lok("L9", isler=[])]))
                self.assertEqual((ihlal, (r["gorevler"][0]["durum"], r["gorevler"][0]["lok"]), r["gorevler"][0]["gec"]), ([], sonuc, 45))

    def test_tek_arac_iki_es_gorevden_birini_alir(self):
        _, r, ihlal = kos(ilk_gun(gorev("G1", "L9", BAS, 420, hazirlik=0), gorev("G2", "L1", BAS, 420, hazirlik=0)))
        self.assertEqual((ihlal, verilen(r), r["aksayan"]), ([], {"G1": None, "G2": "L1"}, ["G1"]))

    def test_her_dakika_cikip_donen_arac(self):
        """L1 tek yerden 360, 361 ve 362'de çıkar, her seferinde bir dakika sonra döner ve aynı dakikada yeniden çıkar."""
        _, r, ihlal = kos(ilk_gun(*(gorev(f"G{i + 1}", "L1", BAS + i, BAS + i + 1, hazirlik=0) for i in range(3)), yer=1))
        self.assertEqual((ihlal, r["aksayan"]), ([], []))
        self.assertEqual([y for y in yerler(r, "L1") if y[0] == "cikis"], [["cikis", 0, t, t] for t in (360, 361, 362)] + [["cikis", 0, 363, SON]])

    def test_iki_dakikalik_gun_ve_gunun_iki_ucu(self):
        """Gün 00:00'da başlayabilir, 24:00'te bitebilir. İlk dakikada çıkan araç dönüp son dakikada yine çıkar."""
        for bas in (0, BAS, 1438):
            with self.subTest(bas=bas):
                v = dar_gun(bas, bas + 2, [yedek("L1"), lok("L9", bas, [])], [gorev("G1", "L1", bas, bas + 1, hazirlik=0), gorev("G2", "L1", bas + 1, bas + 2, hazirlik=0)], 1)
                _, r, ihlal = kos(v)
                self.assertEqual((ihlal, r["aksayan"], yerler(r, "L1")[-1]), ([], [], ["dis", 0, bas + 2, bas + 2]))
                self.assertEqual(akis_karar.deney(v)["karar"]["durum"], "mudahalesiz")


class TamTarama(unittest.TestCase):
    """Motorun seçimi, ulaşılabilen bütün son eşlemelerin en iyisi olmalı ve denetim doğru izi reddetmemeli."""

    def dogru(self, gunler):
        n = ilk = 0
        for n, v in enumerate(gunler, 1):
            m, r, ihlal = kos(v)
            self.assertEqual((ihlal, tam_arama(m, r)[0]), ([], []), v["gorevler"])
            ilk += any(y[:1] + y[2:] == ["cikis", m["ufuk"][0], m["ufuk"][0]] for x in r["lokomotifler"] for y in x["yerler"])
        return n, ilk

    def test_kucuk_gunlerin_tamami_bir_ve_iki_gorev(self):
        n, ilk = self.dogru(v for kac in (1, 2) for v in kucuk_gunler(kac))
        self.assertEqual(n, 1079)  # Üreteç sessizce daralırsa test düşer.
        self.assertGreater(ilk, 400)

    def test_kucuk_gunlerin_tamami_uc_gorev(self):
        n, ilk = self.dogru(kucuk_gunler(3))
        self.assertEqual(n, 2478)
        self.assertGreater(ilk, 1200)

    def test_ilk_dakikada_gorevli_sikisik_gunler(self):
        n, ilk = self.dogru(dakika(tohum, True) for tohum in range(600))
        self.assertGreater(ilk, 200)


class Tahrif(unittest.TestCase):
    """Sıfır süreli duruş görülür oldu diye bozuk iz kabul edilmez."""

    @classmethod
    def setUpClass(cls):
        """L1 ve L2 ilk dakikada çıkar, gün sonuna kadar dönmez. L3 bekler, L4 yük aracıdır. L9 gün biterken gelir, hazır hattına giren olmaz."""
        v = ilk_gun(*(gorev(f"G{i}", f"L{i}", BAS, SON, hazirlik=0) for i in (1, 2)), lokomotifler=[yedek("L1"), yedek("L2"), yedek("L3"), yedek("L4", ("yuk",)), lok("L9", SON - 9, [])], tarama={"lokomotif": "L9", "ust": 1})
        cls.m, cls.r, cls.ihlal = kos(v)

    def bozuk(self, boz):
        r = copy.deepcopy(self.r)
        boz(r)
        return denetle(self.m, r)

    def test_dogru_iz_gecer(self):
        self.assertEqual((self.ihlal, verilen(self.r)), ([], {"G1": "L1", "G2": "L2"}))

    def test_gun_basinda_ayni_yer_no(self):
        """Gün başında hepsi aynı anda yerindedir. Biri hemen çıksa da numarası ötekininkiyle aynı olamaz."""
        for k in ("L2", "L3"):
            with self.subTest(lok=k):
                self.assertIn("yer_no", self.bozuk(lambda r: yerler(r, k)[0].__setitem__(1, 0)))

    def test_ayni_dakikada_birlikte_duranlar_ayni_yer_no_alamaz(self):
        """İki yer. L1 ve L2 450'de döner, yerleri L3 ve L4 tutar. 470'te L3 ve L4 çıkar, L1 ve L2 birlikte girip birlikte çıkar."""
        v = ilk_gun(*(gorev(f"G{i}", f"L{i}", 370, 450, hazirlik=0) for i in (1, 2)), *(gorev(f"G{i + 2}", f"L{k}", 470, 600, hazirlik=0) for i, k in enumerate((3, 4, 1, 2), 1)), yer=2,
                    lokomotifler=[yedek("L1"), yedek("L2"), lok("L3", isler=[]), lok("L4", isler=[])], tarama={"lokomotif": "L3", "ust": 1})
        m, r, ihlal = kos(v)
        self.assertEqual((ihlal, r["aksayan"], [[y for y in yerler(r, k) if y[2] == y[3] == 470] for k in ("L1", "L2")]), ([], [], [[["cikis", 0, 470, 470]], [["cikis", 1, 470, 470]]]))
        next(y for y in yerler(r, "L2") if y[2] == y[3] == 470)[1] = 0
        self.assertIn("yer_no", denetle(m, r))

    def test_sahte_kayitlar(self):
        def baska(k, durum="yedek"):
            def boz(r):
                yerler(r, k)[1:] = [["gorev", 0, BAS, SON], ["dis", 0, SON, SON]]
                yerler(r, k)[0][3], yerler(r, "L1")[:] = BAS, [["cikis", 0, BAS, SON]]
                r["gorevler"][0].update(lok=k, durum=durum)
                r["yedekle"] = ["G1"]
                for o in r["olaylar"]:
                    if "G1" in o[4:]:
                        o[2], o[3] = o[2].replace("gorev_plan", "gorev_yedek"), k
            return boz

        def gec_kalkis(r):
            yerler(r, "L1")[0][3] = yerler(r, "L1")[1][2] = BAS + 1

        def once_kalkis(r):
            i, j = (next(i for i, o in enumerate(r["olaylar"]) if o[2:5] == [kod, "L1", "G1"]) for kod in ("gorev_plan", "kalkti"))
            r["olaylar"][i], r["olaylar"][j] = r["olaylar"][j], r["olaylar"][i]

        self.assertEqual(self.bozuk(baska("L3")), [], "Uygun boş aracın çıkması geçerli bir izdir, kurma yöntemi doğrudur.")
        for ad, boz, kod in (("uymayan araç", baska("L4"), "uygunluk"), ("hazır olmayan araç", baska("L9"), "gec"), ("bir dakika geç kalkış", gec_kalkis, "gorev_yeri"), ("başlangıç duruşu silinmiş", lambda r: yerler(r, "L1").pop(0), "konum_surekli"),
                             ("bir araç iki görevde", lambda r: r["gorevler"][1].update(lok="L1", durum="yedek"), "cifte_gorev"), ("sahte hazır anı", lambda r: r["lokomotifler"][-1].update(hazir=BAS), "hazir"),
                             ("olmayan yer", lambda r: yerler(r, "L1")[0].__setitem__(1, 9), "yer_no"), ("önce kalkış", once_kalkis, "olay_sirasi")):
            with self.subTest(ad=ad):
                self.assertIn(kod, self.bozuk(boz))

    def test_ilk_dakikada_haksiz_aksama(self):
        """Görevi hazır araca vermeyen motorun izi reddedilir. Bütün görevler ve yalnız biri açık bırakılınca."""
        eski = akis.Kosu.esle
        for ad, secim in (("hiçbiri", lambda s: (None,) * len(s)), ("biri", lambda s: (*s[:-1], None))):
            with self.subTest(ad=ad), mock.patch.object(akis.Kosu, "esle", lambda self, *a: secim(eski(self, *a))):
                self.assertIn("bos_yedek", denetle(self.m, akis.kos(self.m)))

    def test_gun_basinda_sigmayan_hazir_araclar(self):
        """Girdi okuyucu bunu zaten reddeder. Denetim de hepsi ilk dakikada çıkıyor diye kabul etmez."""
        for yer in (2, 3):
            m = {**self.m, "cikis": {**self.m["cikis"], "yer": yer}}
            self.assertIn("yer_no", denetle(m, akis.kos(m)))


class TaramaMetni(unittest.TestCase):
    def metin(self, *parcalar):
        return akis_karar.tarama_metni(dict(lokomotif="L3", ust=60, oneri=[dict(alt=alt, ust=ust, aksayan=list(aksayan)) for alt, ust, *aksayan in parcalar]))

    def test_azalis_acik_yazilir(self):
        self.assertEqual(self.metin((0, 19, "G1"), (20, 60)), "L3 geç kalınca önerilen düzende aksayan görev sayısı artmıyor, şu gecikmelerde azalıyor: 20–60 dk (aksayan görev yok). 60 dakikaya kadar her dakika denendi.")
        self.assertIn("azalıyor: 20 dk (G2). ", self.metin((0, 19, "G1", "G2"), (20, 20, "G2"), (21, 60, "G1", "G2")))

    def test_artis(self):
        self.assertEqual(self.metin((0, 19), (20, 60, "G3")), "L3 en az 20 dk geç gelirse önerilen düzende de görev aksar: G3. 60 dakikaya kadar her dakika denendi.")
        self.assertEqual(self.metin((0, 19, "G1"), (20, 60, "G1", "G3")), "L3 en az 20 dk geç gelirse önerilen düzende daha çok görev aksar: G1, G3. 60 dakikaya kadar her dakika denendi.")
        self.assertEqual(self.metin((0, 19), (20, 40, "G3"), (41, 60, "G4")), "L3 en az 20 dk geç gelirse önerilen düzende de görev aksar, hangi görevin aksadığı gecikmeyle değişiyor: 20–40 dk (G3); 41–60 dk (G4). 60 dakikaya kadar her dakika denendi.")

    def test_esitlik_ve_degisen_gorev(self):
        self.assertEqual(self.metin((0, 60, "G1")), "L3 60 dk geç kalsa bile önerilen düzenin sonucu değişmiyor.")
        self.assertEqual(self.metin((0, 19, "G1"), (20, 60, "G2")), "L3 geç kalınca önerilen düzende aksayan görev sayısı değişmiyor, ama hangi görevin aksadığı değişiyor: 20–60 dk (G2). 60 dakikaya kadar her dakika denendi.")

    def test_tekduze_olmayan(self):
        m = self.metin((0, 9, "G1"), (10, 19), (20, 29, "G2"), (30, 60, "G1", "G2"))
        for parca in ("L3 en az 30 dk geç gelirse önerilen düzende daha çok görev aksar: G1, G2.", "Şu gecikmelerde daha az görev aksar: 10–19 dk (aksayan görev yok).", "Şu gecikmelerde sayı aynı kalır, aksayan görev değişir: 20–29 dk (G2)."):
            self.assertIn(parca, m)
        m = self.metin((0, 9, "G1"), (10, 19, "G1", "G2"), (20, 60))
        self.assertIn("daha çok görev aksatır: 10–19 dk (G1, G2). Aradaki gecikmelerde artış yok, sonuç gecikmeyle düzenli değişmiyor. Şu gecikmelerde daha az görev aksar: 20–60 dk (aksayan görev yok).", m)

    def test_gercek_gunde_azalis_kayda_yazilir(self):
        """Tek yer. Yük aracı L2 zamanında gelirse 399'da yeri ayırır, 450'de dönen L1 giremez ve G2 aksar. L2 51 dk gecikirse 450'de önce L1 girer.

        G5'in aracı parça bekler, stok düzeni onu kurtarır. Böylece öneri çıkar ve tarama metni kayda girer.
        """
        v = gun(lokomotifler=[yedek("L1"), lok("L2", isler=[], ozellik=("yuk",)), lok("L3", 510)], tarama={"lokomotif": "L2", "ust": 60}, parcalar=[{"id": "P1", "ad": "Valf", "stok": 0, "ikmal": []}],
                gorevler=[gorev("G1", "L1", 370, 450, hazirlik=0), gorev("G2", "L1", 460, 510), gorev("G3", "L2", 500, 900, ("yuk",), 0), gorev("G4", "L1", 520, 900, hazirlik=0), gorev("G5", "L3", 700, 900)],
                duzenler=[{"id": "mevcut", "ad": "Mevcut", "degisim": []}, {"id": "stok", "ad": "Bir valf", "degisim": [{"tur": "stok", "parca": "P1", "fark": 1}]}])
        v["saha"]["cikis"]["yer"] = 1
        d = akis_karar.deney(v)
        self.assertEqual((d["karar"]["oneri"], d["tarama"]["oneri"]), ("stok", [dict(alt=0, ust=50, aksayan=["G2"]), dict(alt=51, ust=60, aksayan=[])]))
        self.assertIn("L2 geç kalınca önerilen düzende aksayan görev sayısı artmıyor, şu gecikmelerde azalıyor: 51–60 dk (aksayan görev yok). 60 dakikaya kadar her dakika denendi.", d["karar"]["degisen"])


if __name__ == "__main__":
    unittest.main()

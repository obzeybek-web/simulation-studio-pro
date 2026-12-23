"""Aynı dakikada hazırlıksız kalkış, boşalan yer ve kalan görevler. Elle çözülen dakikalar, ayrı tam arama, tahrif ve bozuk motor."""
import copy
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import akis
import akis_karar
from akis_denetim import denetle
from akis_vaka import dakika, gorev, gun, lok, rastgele, saat, yedek

SON = 1080


def tek_yer(gorevler, *ek, **yeni):
    """Tek hazır yeri. L1 370'te çıkar. L2: giriş→test 9, test 20, serbest 10, test→hazır 6 dk, 405'te hazır ve yeri tutar. L1 dönünce dışarıda bekler."""
    v = gun(lokomotifler=[yedek("L1"), lok("L2", isler=[]), *ek], gorevler=gorevler, tarama={"lokomotif": "L2", "ust": 1}, **yeni)
    v["saha"]["cikis"]["yer"] = 1
    return v


def kos(v):
    m = akis.model(v)[0]
    r = akis.kos(m)
    assert denetle(m, r) == [], denetle(m, r)
    return m, r


def verilen(r):
    return {g["id"]: g["lok"] for g in r["gorevler"]}


def olaylar(r, t):
    return [tuple(o[2:5]) for o in r["olaylar"] if o[0] == t and o[2] in ("gorev_plan", "gorev_yedek", "gorev_acik", "kalkti", "girdi", "dondu")]


# --- Üçüncü hesap: motorun ve denetimin yönteminden ayrı. Durum = (yerdekiler, sıradakiler, kalan görevler). ---

def atama_oncesi(m, r, t):
    """Olay listesi, o dakikanın ilk görev satırına kadar yürütülür. Yalnız hazır araçların yeri izlenir."""
    yerde, disarida, donus = {x["id"] for x in m["lokomotifler"] if x["gelis"] is None}, set(), {}
    son = {g["id"]: g["donus"] for g in m["gorevler"]}
    for o in r["olaylar"]:
        if o[0] > t or o[0] == t and o[2].startswith("gorev_"):
            break
        kod, k = o[2], o[3]
        if kod == "hazir":
            yerde.add(k)
        elif kod in ("gorev_plan", "gorev_yedek"):
            donus[k] = son[o[4]]
        elif kod == "kalkti":
            yerde.discard(k)
        elif kod == "dondu":
            disarida.add(k)
            del donus[k]
        elif kod == "girdi" and o[4] == "cikis":
            disarida.discard(k)
            yerde.add(k)
    ilk = {}
    for g in sorted(m["gorevler"], key=lambda g: g["ihtiyac"]):
        ilk.setdefault(g["plan"], g["kalkis"])
    return sorted(yerde - set(donus)), sorted(disarida, key=lambda k: (ilk.get(k, 9999), int(k[1:]))), donus


def butun_sonuclar(m, yerde, sirada, ayni, t):
    """Tek tek atama adımlarıyla ulaşılabilen bütün son eşlemeler. Budama veya formül yok."""
    ozellik = {x["id"]: set(x["ozellik"]) for x in m["lokomotifler"]}
    bas, gorulen = (frozenset(yerde), tuple(sirada), frozenset()), set()
    yigin = [bas]
    while yigin:
        d = yigin.pop()
        if d in gorulen:
            continue
        gorulen.add(d)
        burada, sira, es = d
        for g in ayni:
            if g["id"] in {n for n, _ in es}:
                continue
            for k in burada:
                if set(g["gerek"]) <= ozellik[k]:
                    kalan = burada - {k}
                    yigin.append((kalan | set(sira[:1]), sira[1:], es | {(g["id"], k)}) if g["kalkis"] == t else (kalan, sira, es | {(g["id"], k)}))
    return {es for _, _, es in gorulen}


def sonraki_en_cok(m, t, bos):
    """Bilinen sonraki görevlerden en çok kaçı karşılanır? Bütün durumlar ileri doğru yürütülür."""
    ozellik, durumlar = {x["id"]: set(x["ozellik"]) for x in m["lokomotifler"]}, {tuple(sorted(bos.items())): 0}
    for g in sorted((g for g in m["gorevler"] if g["ihtiyac"] > t), key=lambda g: g["ihtiyac"]):
        yeni = dict(durumlar)
        for d, n in durumlar.items():
            for k, an in d:
                if an <= g["ihtiyac"] and set(g["gerek"]) <= ozellik[k]:
                    s = tuple(sorted({**dict(d), k: g["donus"]}.items()))
                    yeni[s] = max(yeni.get(s, 0), n + 1)
        durumlar = yeni
    return max(durumlar.values())


def tam_arama(m, r):
    """Her ihtiyaç dakikasında motorun eşlemesini bütün olası son eşlemelerle karşılaştır. Döner: hatalar, zincirli dakika, zincirle kurtulan görev."""
    hata, zincirli, kurtulan, sonuc = [], 0, 0, verilen(r)
    for t in sorted({g["ihtiyac"] for g in m["gorevler"]}):
        ayni = [g for g in m["gorevler"] if g["ihtiyac"] == t]
        yerde, sirada, donus = atama_oncesi(m, r, t)
        hepsi = butun_sonuclar(m, yerde, sirada, ayni, t)
        es = frozenset((g["id"], sonuc[g["id"]]) for g in ayni if sonuc[g["id"]])
        g_ = {g["id"]: g for g in ayni}

        def puan(es):
            bos = {**{k: t for k in (*yerde, *sirada)}, **donus, **{k: g_[n]["donus"] for n, k in es}}
            return len(es), sonraki_en_cok(m, t, bos), sum(g_[n]["plan"] == k for n, k in es), -sum(len(next(x for x in m["lokomotifler"] if x["id"] == k)["ozellik"]) for _, k in es)

        cok = max(map(len, hepsi))
        if es not in hepsi or puan(es) != max(puan(e) for e in hepsi if len(e) == cok):
            hata.append((t, sorted(es)))
        zincirli += any(k in sirada for _, k in es)
        kurtulan += sum(k in sirada for _, k in es)
    return hata, zincirli, kurtulan


class ElleCozum(unittest.TestCase):
    """Beklenen satırlar kâğıtta bulundu. Hazırlıksız kalkış yer açar, yer sırayla dolar, kalan görev yeniden bakılır."""

    def test_bosalan_yere_donen_arac_ayni_dakikada_gorev_alir(self):
        v = tek_yer([gorev("G9", "L1", 370, 450, hazirlik=0), gorev("G1", "L2", 460, 600, hazirlik=0), gorev("G2", "L1", 460, 600)])
        _, r = kos(v)
        self.assertEqual((verilen(r), r["aksayan"], r["yedekle"]), ({"G9": "L1", "G1": "L2", "G2": "L1"}, [], []))
        self.assertEqual(olaylar(r, 460), [("gorev_plan", "L2", "G1"), ("kalkti", "L2", "G1"), ("girdi", "L1", "cikis"), ("gorev_plan", "L1", "G2")])
        self.assertEqual([g["pay"] for g in r["gorevler"]], [10, 55, 0])  # L2 405'te hazır. L1 yerine tam ihtiyaç dakikasında girdi.
        self.assertEqual(akis_karar.deney(v)["karar"]["durum"], "mudahalesiz")

    def test_iki_adimli_zincir(self):
        """L3 410'da çıkar. L2 yerini 447'de ayırır, 453'te hazırdır. L1 ve L3 455'te dönüp bekler. 470'te L2 çıkar, L1 girip çıkar, L3 girer."""
        v = tek_yer([gorev("G7", "L1", 370, 455, hazirlik=0), gorev("G8", "L3", 410, 455, hazirlik=0), gorev("G1", "L2", 470, 600, hazirlik=0), gorev("G2", "L1", 470, 600, hazirlik=0), gorev("G3", "L3", 470, 600)],
                    lok("L3", isler=[]))
        _, r = kos(v)
        self.assertEqual(r["aksayan"], [])
        self.assertEqual(olaylar(r, 470), [("gorev_plan", "L2", "G1"), ("kalkti", "L2", "G1"), ("girdi", "L1", "cikis"), ("gorev_plan", "L1", "G2"), ("kalkti", "L1", "G2"), ("girdi", "L3", "cikis"), ("gorev_plan", "L3", "G3")])
        self.assertIn(["cikis", 0, 470, 470], next(x for x in r["lokomotifler"] if x["id"] == "L1")["yerler"])  # Girdiği dakikada çıktı.

    def test_tek_uygun_arac_erken_harcanmaz(self):
        """Planı korumak L2'yi hazırlıklı G1'e verir, yer boşalmaz ve G2 aksardı. Doğrusu: L2 hazırlıksız G2'ye, yerine giren L1 G1'e."""
        _, r = kos(tek_yer([gorev("G9", "L1", 370, 450, hazirlik=0), gorev("G1", "L2", 460, 600), gorev("G2", "L1", 460, 600, hazirlik=0)]))
        self.assertEqual((verilen(r), r["aksayan"], r["yedekle"]), ({"G9": "L1", "G1": "L1", "G2": "L2"}, [], ["G1", "G2"]))

    def test_uymayan_arac_gorev_almaz_ve_aksama_bir_kez_yazilir(self):
        """Yere giren L1 yük çekemez. G2 gerçekten aksar, satırı dakikanın sonunda ve tektir."""
        v = tek_yer([gorev("G9", "L1", 370, 450, hazirlik=0), gorev("G1", "L2", 460, 600, hazirlik=0), gorev("G2", "L2", 460, 610, gerek=["yuk"])][:2] + [gorev("G2", "L3", 460, 600, gerek=["yuk"])], lok("L3", 900, ozellik=["yuk"]))
        _, r = kos(v)
        self.assertEqual((r["aksayan"], olaylar(r, 460)), (["G2"], [("gorev_plan", "L2", "G1"), ("kalkti", "L2", "G1"), ("girdi", "L1", "cikis"), ("gorev_acik", None, "G2")]))
        self.assertEqual(sum(o[2] == "gorev_acik" for o in r["olaylar"]), 1)

    def test_donus_ayni_dakikada_ve_bir_dakika_sonra(self):
        """L1 tam 460'ta dönerse yere girip görevi alır. 461'de dönecekse 460'ta bilinse de kullanılamaz, görev aksar."""
        for donus, aksayan in ((460, []), (461, ["G2"])):
            with self.subTest(donus=donus):
                v = tek_yer([gorev("G9", "L1", 370, donus, hazirlik=0), gorev("G1", "L2", 460, 600, hazirlik=0), gorev("G2", "L3", 460, 600)], lok("L3", 900))
                self.assertEqual(kos(v)[1]["aksayan"], aksayan)

    def test_gunun_son_dakikasi(self):
        v = tek_yer([gorev("G9", "L1", 370, 450, hazirlik=0), gorev("G1", "L2", SON - 1, SON, hazirlik=0), gorev("G2", "L1", SON - 1, SON, hazirlik=0)])
        _, r = kos(v)
        self.assertEqual((r["aksayan"], olaylar(r, SON - 1)), ([], [("gorev_plan", "L2", "G1"), ("kalkti", "L2", "G1"), ("girdi", "L1", "cikis"), ("gorev_plan", "L1", "G2"), ("kalkti", "L1", "G2")]))
        self.assertEqual(olaylar(r, SON), [("dondu", "L2", "G1"), ("dondu", "L1", "G2")])

    def test_hazirlikli_kalkis_yer_acmaz(self):
        """G1 on dakika hazırlıklıysa L2 470'e kadar yerindedir. L1 460'ta giremez, G2 aksar."""
        _, r = kos(tek_yer([gorev("G9", "L1", 370, 450, hazirlik=0), gorev("G1", "L2", 460, 600), gorev("G2", "L1", 460, 600)]))
        self.assertEqual((r["aksayan"], olaylar(r, 470)), (["G2"], [("kalkti", "L2", "G1"), ("girdi", "L1", "cikis")]))
        self.assertIn("saha dışında bekliyor", next(a for a in r["gorevler"][2]["adaylar"] if a["lok"] == "L1")["metin"])

    def test_bekleyen_arac_cikis_manevrasindan_once_girer(self):
        """L3 test hattında çıkış için yer bekler. Boşalan tek yere önce saha dışındaki L1 girer, manevra yer kalmadığı için başlamaz."""
        v = tek_yer([gorev("G9", "L1", 370, 450, hazirlik=0), gorev("G1", "L2", 470, 600, hazirlik=0)], lok("L3", isler=[]))
        _, r = kos(v)
        self.assertEqual(olaylar(r, 470), [("gorev_plan", "L2", "G1"), ("kalkti", "L2", "G1"), ("girdi", "L1", "cikis")])
        self.assertFalse([h for h in r["hareketler"] if h["lok"] == "L3" and h["nereye"] == "cikis"])


class AyriHesap(unittest.TestCase):
    def tara(self, bas):
        """500 sıkışık gün: her dakikada ulaşılabilen bütün son eşlemeler tek tek adımlanır, motorun seçimi en iyisi olmalı."""
        zincirli = kurtulan = 0
        for tohum in range(bas, bas + 500):
            m = akis.model(dakika(tohum))[0]
            r = akis.kos(m)
            self.assertEqual(denetle(m, r), [], tohum)
            hata, a, b = tam_arama(m, r)
            self.assertEqual(hata, [], tohum)
            zincirli, kurtulan = zincirli + a, kurtulan + b
            self.assertEqual(sum(o[2].startswith("gorev_") for o in r["olaylar"]), len(m["gorevler"]))  # Her görev tek satır.
            if tohum % 10 == 0:
                self.assertEqual(akis_karar.sizinti(m, r)["sizan"], [], tohum)
        self.assertGreater(zincirli, 30)
        self.assertGreaterEqual(kurtulan, zincirli)

    def test_es_saatli_gunlerde_tam_arama_ile_ayni_1(self):
        self.tara(0)

    def test_es_saatli_gunlerde_tam_arama_ile_ayni_2(self):
        self.tara(500)

    def test_es_saatli_gunlerde_tam_arama_ile_ayni_3(self):
        self.tara(1000)

    def test_genel_gunlerde_de_ayni(self):
        for tohum in range(7000, 7200):
            m = akis.model(rastgele(tohum))[0]
            self.assertEqual(tam_arama(m, akis.kos(m))[0], [], tohum)

    def test_dort_es_gorev_tek_yer_sonlu_ve_kaynak_bir_kez(self):
        """Tek yerde dört hazırlıksız görev, sekiz araçla: döngü biter, hiçbir araç aynı dakikada iki görev almaz."""
        for tohum in range(300):
            v = dakika(tohum)
            v["saha"]["cikis"]["yer"] = max(1, sum(x["gelis"] == "hazir" for x in v["lokomotifler"]))
            m = akis.model({**v, "gorevler": [{**g, "hazirlik": 0, "kalkis": saat(akis.dakika(g["kalkis"]) - g["hazirlik"])} for g in v["gorevler"]]})[0]
            r = akis.kos(m)
            self.assertEqual(denetle(m, r), [], tohum)
            for t in {g["ihtiyac"] for g in m["gorevler"]}:
                kim = [g["lok"] for g in r["gorevler"] if g["ihtiyac"] == t and g["lok"]]
                self.assertEqual(len(kim), len(set(kim)))


class BozukMotor(unittest.TestCase):
    """Denetim yalnız doğru motoru onaylamamalı. Her bozuk kural sıkışık günlerde yakalanır."""

    def yakalanan(self, gunler=range(400)):
        kodlar = {}
        for tohum in gunler:
            m = akis.model(dakika(tohum))[0]
            for kod in denetle(m, akis.kos(m)):
                kodlar[kod] = kodlar.get(kod, 0) + 1
        return kodlar

    def test_yer_bekleyeni_gormeyen_atama(self):
        eski = akis.Kosu.esle
        with mock.patch.object(akis.Kosu, "esle", lambda self, t, gorevler, hazir, sirada: eski(self, t, gorevler, hazir, [])):
            self.assertGreater(self.yakalanan().get("bos_yedek", 0), 20)

    def test_ilk_uyani_alan_atama(self):
        def ilk_uyan(self, t, gorevler, hazir, sirada):
            bos, secim = list(hazir), []
            for g in gorevler:
                k = next((k for k in bos if set(g["gerek"]) <= set(self.lok[k]["ozellik"])), None)
                secim.append(k)
                bos = [x for x in bos if x != k]
            return secim
        with mock.patch.object(akis.Kosu, "esle", ilk_uyan):
            self.assertGreater(self.yakalanan().get("bos_yedek", 0), 20)

    def test_ters_giris_sirasi(self):
        eski = akis.oncelik
        with mock.patch.object(akis, "oncelik", lambda m: tuple(reversed(eski(m)))):
            kodlar = self.yakalanan()
        self.assertGreater(min(kodlar.get("dakika_sirasi", 0), kodlar.get("sira", 0)), 20)


class Tahrif(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m, cls.r = kos(tek_yer([gorev("G9", "L1", 370, 450, hazirlik=0), gorev("G1", "L2", 460, 600, hazirlik=0), gorev("G2", "L1", 460, 600)]))

    def bozuk(self, boz):
        r = copy.deepcopy(self.r)
        boz(r)
        return denetle(self.m, r)

    def test_olay_sirasi_ve_izi(self):
        i = next(i for i, o in enumerate(self.r["olaylar"]) if o[0] == 460)
        yer_degis = lambda a, b: lambda r: r["olaylar"].__setitem__(slice(None), [r["olaylar"][{a: b, b: a}.get(j, j)] for j in range(len(r["olaylar"]))])
        for ad, boz, kod in (("kalkmadan giriş", yer_degis(i + 1, i + 2), "olay_sirasi"), ("girmeden görev", yer_degis(i + 2, i + 3), "olay_sirasi"), ("saat geri", yer_degis(0, i), "olay_sirasi"),
                             ("silinen kalkış", lambda r: r["olaylar"].pop(i + 1), "olay_izi"), ("yinelenen görev", lambda r: r["olaylar"].insert(i, r["olaylar"][i]), "olay_izi"), ("başka araç", lambda r: r["olaylar"][i + 3].__setitem__(3, "L2"), "olay_izi")):
            with self.subTest(ad=ad):
                self.assertIn(kod, self.bozuk(boz))

    def test_haksiz_aksama_iki_kez_yazilamaz(self):
        """Düzeltmeden önceki kayıt: G2 önce aksadı yazılır, sonra L1 boşalan yere girer. Aynı iz artık reddedilir."""
        def eski(r):
            i = next(i for i, o in enumerate(r["olaylar"]) if o[0] == 460)
            r["olaylar"][i + 1:i + 4] = [[460, 4, "gorev_acik", None, "G2", "L1"], *r["olaylar"][i + 1:i + 3]]
            r["olaylar"] = [o for o in r["olaylar"] if not (o[2] in ("kalkti", "dondu") and o[4] == "G2") and o[0] <= 460]
            r["gorevler"][2].update(lok=None, durum="acik", pay=None)
            r["aksayan"] = ["G2"]
            next(x for x in r["lokomotifler"] if x["id"] == "L1")["yerler"][3:] = [["cikis", 0, 460, SON]]
        self.assertLessEqual({"bos_yedek"}, set(self.bozuk(eski)))

    def test_yerler_ve_bekleme(self):
        lok_ = lambda r, k: next(x for x in r["lokomotifler"] if x["id"] == k)
        for ad, boz, kod in (("geç giriş", lambda r: (lok_(r, "L1")["yerler"][2].__setitem__(3, 465), lok_(r, "L1")["yerler"][3].__setitem__(2, 465)), "dakika_sirasi"), ("aynı yer no", lambda r: lok_(r, "L2")["yerler"][5].__setitem__(1, 1), "yer_no"),
                             ("dönüş beklemesi silinmiş", lambda r: lok_(r, "L1")["bekleme"].pop(0), "disarida_bekleme"), ("yanlış engel", lambda r: lok_(r, "L1")["bekleme"][0].update(neden=[["cikis_dolu", ["L9"]]]), "disarida_bekleme"),
                             ("öncelik", lambda r: r["sira"].reverse(), "sira")):
            with self.subTest(ad=ad):
                self.assertIn(kod, self.bozuk(boz))
        for ad, boz in (("dönüş beklemesi ana toplama katılmış", lambda r: r.update(bekleme_dk=r["bekleme_dk"] + r["donus_bekleme_dk"])), ("dönüş toplamı", lambda r: r.update(donus_bekleme_dk=0))):
            with self.subTest(ad=ad):
                self.assertEqual(self.bozuk(boz), ["toplam"])
        self.assertIn("arac_beklemesi", self.bozuk(lambda r: lok_(r, "L1").update(bekleme_dk=10, donus_bekleme_dk=0)))


class BeklemeKapsami(unittest.TestCase):
    def test_arac_basina_ve_sahada_gecen_sureyle_ayni_temel(self):
        """L1 iki kez döner: 450–460 yer bekler, 600'de boş yere girer. L2 600'de döner, yeri L1 aldığı için gün sonuna kadar bekler."""
        _, r = kos(tek_yer([gorev("G9", "L1", 370, 450, hazirlik=0), gorev("G1", "L2", 460, 600, hazirlik=0), gorev("G2", "L1", 460, 600)]))
        x = {x["id"]: (x["bekleme_dk"], x["donus_bekleme_dk"]) for x in r["lokomotifler"]}
        self.assertEqual((x, r["bekleme_dk"], r["donus_bekleme_dk"], r["sahada"], r["bekleme_ogesi"]), ({"L1": (0, 10), "L2": (0, 480)}, 0, 490, 45, {}))

    def test_her_gunde_bekleme_sahada_gecen_sureyi_asmaz(self):
        asardi = 0
        for uret, gunler in ((dakika, range(300)), (rastgele, range(300))):
            for tohum in gunler:
                m, r = kos(uret(tohum))
                for x, y in zip(m["lokomotifler"], r["lokomotifler"]):
                    sure = 0 if x["gelis"] is None else (m["ufuk"][1] if y["hazir"] is None else y["hazir"]) - x["gelis"]
                    self.assertTrue(0 <= y["bekleme_dk"] <= sure, (tohum, x["id"]))
                    asardi += y["bekleme_dk"] + y["donus_bekleme_dk"] > sure
        self.assertGreater(asardi, 50)  # Eski toplam bu araçlarda sahada geçen süreyi aşardı.


class ParcaVeEkip(unittest.TestCase):
    def test_iki_parcali_aracta_sira_parca_basina_denetlenir(self):
        """Aynı araçta P1 ve P2. Toplama kayıtlarının parçası değiştirilirse toplam sıralar aynı kalır, parça başına sıra bozulur."""
        v = gun(lokomotifler=[lok("L1", isler=[("onarim", 30, "P1", 1), ("ayar", 20, "P2", 1)])], parcalar=[{"id": "P1", "ad": "Valf", "stok": 1, "ikmal": []}, {"id": "P2", "ad": "Kömür", "stok": 1, "ikmal": []}])
        v["ambar"]["istek"] = "geliste"
        v["ambar"].update(toplama=30, teslim=1)
        v["ambar"]["gorevliler"] = [{"id": "A1", "ad": "A", "acik": v["ambar"]["gorevliler"][0]["acik"]}, {"id": "A2", "ad": "B", "acik": [["06:20", "18:00"]]}]
        m, r = kos(v)
        a, b = [s for s in r["ambar"] if s["tur"] == "toplama"]
        self.assertEqual((a["parca"], b["parca"]), ("P1", "P2"))
        self.assertLess(next(s["bas"] for s in r["ambar"] if s["tur"] == "teslim" and s["parca"] == "P1"), b["bit"])
        a["parca"], b["parca"] = "P2", "P1"
        self.assertIn("parca_sirasi", denetle(m, r))

    def test_gerekmeyen_ayirma(self):
        """Defteri tutan ama hiçbir işe ait olmayan ayırma kabul edilmez."""
        v = gun(parcalar=[{"id": "P1", "ad": "Valf", "stok": 2, "ikmal": []}])
        m, r = kos(v)
        r["stok"].append([600, "P1", "ayirma", 1, "L1", 0, 1, 0, 1])
        r["olaylar"].append([600, 3, "parca_ayrildi", "L1", "P1", 1])
        self.assertIn("fazla_ayirma", denetle(m, r))

    def test_ayni_hatta_yurume_bahanesi_yakalanir(self):
        """Ekip aynı hatta kalırken de yürüme sayan motor 12 dakika boşuna bekletir. Denetim bunu haksız bekleme sayar."""
        class HepBaskaHat(dict):
            def __getitem__(self, k):
                return "baska"

        v = gun(lokomotifler=[lok("L1", isler=[("onarim", 30), ("ayar", 20)])])
        v["saha"]["ekip_gecis"] = 12
        m, dogru = kos(v)
        eski = akis.Kosu.__init__

        def kur(self, m):
            eski(self, m)
            self.ekip_yer = HepBaskaHat()
        with mock.patch.object(akis.Kosu, "__init__", kur):
            r = akis.kos(m)
        bas = lambda r: [s["bas"] for s in r["isler"]]
        self.assertEqual(bas(r)[1] - bas(dogru)[1], 12)
        self.assertEqual(denetle(m, r), ["haksiz_bekleme"])


class Tarama(unittest.TestCase):
    def test_her_dakika_denetlenir(self):
        m = akis.model(gun())[0]
        with mock.patch.object(akis_karar, "denetle", return_value=["yer_no"]), self.assertRaises(ValueError):
            akis_karar.tara(m, {"lokomotif": "L1", "ust": 3})
        with mock.patch.object(akis_karar, "denetle", return_value=[]) as d:
            akis_karar.tara(m, {"lokomotif": "L1", "ust": 3})
        self.assertEqual(d.call_count, 4)

    def test_metin_tekduze_varsaymaz(self):
        p = lambda alt, ust, *aksayan: dict(alt=alt, ust=ust, aksayan=list(aksayan))
        metin = lambda *parcalar: akis_karar.tarama_metni(dict(lokomotif="L3", ust=60, oneri=list(parcalar)))
        self.assertEqual(metin(p(0, 60)), "L3 60 dk geç kalsa bile önerilen düzenin sonucu değişmiyor.")
        self.assertEqual(metin(p(0, 19), p(20, 40, "G3"), p(41, 60, "G3", "G4")), "L3 en az 20 dk geç gelirse önerilen düzende de görev aksar: G3. 60 dakikaya kadar her dakika denendi.")
        self.assertIn("20–30 dk (G3); 45 dk (G2). Aradaki gecikmelerde artış yok", metin(p(0, 19), p(20, 30, "G3"), p(31, 44), p(45, 45, "G2"), p(46, 60)))
        self.assertIn("hangi görevin aksadığı değişiyor", metin(p(0, 19, "G1"), p(20, 60, "G2")))


if __name__ == "__main__":
    unittest.main()

"""RAMS motoru: kapalı formül, motordan ayrı ay hesabı, gün devri, eşlenmişlik ve hatalı girdi."""
import copy
from itertools import product
import json
from math import comb, exp, sqrt
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))
import rams
import rota
import test_rota as ayri

ORNEK = json.loads((ROOT / "examples/rams.json").read_text(encoding="utf-8"))
ETKISIZ = [dict(tur="kapat", hat="T1", bas="21:59", son="22:00")]  # Model değişir, hiçbir iş etkilenmez.
KESIT = dict(kesim=10, son=20, asgari_maruziyet=1, birimler=[dict(id="K1", grup="g", okumalar=[[0, 0], [10, 5], [20, 9]], olaylar=[])])


def gun(loklar, gorevler, hat=("06:00", "22:00"), ekip=("06:00", "22:00")):
    """loklar: kimlik -> (geliş, torna dakikaları). gorevler: kimlik -> (kalkış, dönüş, plan). Herkes her göreve uygundur."""
    return dict(
        sema="rota-1", kaynak="sentetik", birim="dk", ufuk=["06:00", "22:00"], gecis=5,
        islemler=dict(torna="Torna"), ozellikler=dict(x="X"),
        hatlar=[dict(id="T1", ad="Hat", islem="torna", acik=list(hat))],
        ekipler=[dict(id="E1", ad="Ekip", yetki=["torna"], vardiya=list(ekip))],
        lokomotifler=[dict(id=k, ad="Lok", ozellik=[], gelis=g, rota=[["torna", s] for s in r]) for k, (g, r) in loklar.items()],
        gorevler=[dict(id=k, ad="Görev", kalkis=a, donus=b, hazirlik=0, gerek=[], plan=p) for k, (a, b, p) in gorevler.items()],
        eksenler=[dict(id="hat", ad="Hat", rol="kosul", secenekler=[
            dict(id="acik", ad="Açık", degisim=[]), dict(id="son", ad="Son", degisim=ETKISIZ)]),
            dict(id="is", ad="İş", rol="mudahale", secenekler=[
                dict(id="yok", ad="Yok", degisim=[]), dict(id="one", ad="Öne", degisim=[dict(tur="one_al", lokomotif="L1")])])],
        tarama=dict(ekip="E1", alt=0, ust=0))


def girdi(plan, hiz=0, **degis):
    return dict(
        sema="rams-1", kaynak="sentetik", baslangic="2027-01-04", gun=10, tohum=7, tekrar=50, tarama_tekrar=50, gunluk_plan=plan,
        politikalar=[dict(id="a", ad="A", kisa="A", degisim=[]), dict(id="b", ad="B", kisa="B", degisim=ETKISIZ)], alternatifler=[],
        sure_yuzde={k: [100, 100, 100] for k in plan["islemler"]},
        gruplar=[dict(id="g", ad="Grup", lok=[x["id"] for x in plan["lokomotifler"]], ariza_10000_saat=hiz)],
        onarim=dict(ad="Onarım", vardiya=["06:00", "22:00"], cekme=0, saat_yuzde=[[720, 100]]), baslangic_onarim=[], takvim=[],
        gunluk_olay=[], taramalar=[], karar=dict(asgari_gun=1), gecmis=KESIT) | degis


def ay(veri, tekrar=0, politika=0, K=None, D=None):
    M = rams.model(veri)
    return rams.Ay(M, M["politikalar"][politika], D or rams.Dis(M, tekrar), K or rams.kosul(M), True, True)


TEK = gun(dict(L1=("06:00", ())), dict(G1=("08:00", "22:00", "L1")))  # Günde 14 saat hizmet.


# --- Kapalı formül ----------------------------------------------------------

class Analitik(unittest.TestCase):
    """Tohumlar bir kez yazıldı. Sınır, binom standart sapmasının dört katıdır."""

    def sina(self, sayi, n, p, ad):
        with self.subTest(ad=ad, sayi=sayi, beklenen=round(n * p, 1)):
            self.assertLessEqual(abs(sayi - n * p), 4 * sqrt(n * p * (1 - p)) + 1e-9)

    def test_yedeksiz_tek_lokomotif(self):
        # Onarım ufuktan uzundur. d. gün, önceki d-1 günün hizmetinde arıza olduysa aksar.
        r = rams.deney(girdi(TEK, 100, gun=15, tekrar=2000))
        for g in r["gunler"]:
            self.sina(g["p"][0]["aksama"], 2000, 1 - exp(-.14 * (g["no"] - 1)), g["no"])
            self.assertEqual(g["fark"]["yalniz"], [0, 0])
        # Yolda arıza dahil gün: arızanın olduğu gün de sayılır, yani d günlük hizmet.
        for g in r["gunler"]:
            self.sina(g["p"][0]["genis"], 2000, 1 - exp(-.14 * g["no"]), g["no"])
        x = r["politikalar"][0]
        self.assertAlmostEqual(x["ram"]["R"]["hiz_10000"], 100, delta=4 * 100 / sqrt(2000 * x["ram"]["R"]["ay_en_az_bir"]))

    def test_yedekli_iki_lokomotif(self):
        plan = gun(dict(L1=("06:00", ()), L2=("06:00", ())), dict(G1=("08:00", "22:00", "L1")))
        r, p = rams.deney(girdi(plan, 200, gun=12, tekrar=2000)), 1 - exp(-.28)
        for g in r["gunler"]:
            n = g["no"] - 1
            self.sina(g["p"][0]["aksama"], 2000, 1 - sum(comb(n, k) * p**k * (1 - p)**(n - k) for k in (0, 1)), g["no"])
        self.assertEqual([g["p"][0]["aksama"] for g in r["gunler"][:2]], [0, 0])  # İki arıza için iki gün gerekir.

    def test_ucgen_sure_ve_ekip_yoklugu(self):
        # 100 dakikalık iş 06:00'da başlar, görev 07:50'de. 110,5 ve üstü yuvarlanınca geç kalır.
        plan = gun(dict(L1=("06:00", (100,))), dict(G1=("07:50", "22:00", "L1")))
        gec = (130 - 110.5)**2 / ((130 - 80) * (130 - 100))
        r = rams.deney(girdi(plan, gun=5, tekrar=2000, sure_yuzde=dict(torna=[80, 100, 130])))
        self.sina(r["politikalar"][0]["aksamali_gun"]["ort"] * 2000, 10000, gec, "süre")
        r = rams.deney(girdi(plan, gun=5, tekrar=2000, sure_yuzde=dict(torna=[80, 100, 130]),
                             gunluk_olay=[dict(ad="Ekip yok", tur="ekip_yok", kim="E1", binde=200)]))
        self.sina(r["politikalar"][0]["aksamali_gun"]["ort"] * 2000, 10000, 1 - .8 * (1 - gec), "süre ve ekip")

    def test_onarim_suresi_dagilimi(self):
        M = rams.model(girdi(TEK, 100, onarim=dict(ad="O", vardiya=["06:00", "22:00"], cekme=0, saat_yuzde=[[4, 40], [10, 35], [24, 20], [48, 5]])))
        D = rams.Dis(M, 0)
        sure = [D.ariza("L1", i)[1] for i in range(4000)]
        for saat, yuzde in M["onarim"]["dagilim"]:
            self.sina(sure.count(60 * saat), 4000, yuzde / 100, saat)
        self.assertAlmostEqual(sum(D.ariza("L1", i)[0] for i in range(4000)) / 4000, 1, delta=4 / sqrt(4000))

    def test_yuz_tohumda_aralik_gercegi_kapsar(self):
        gercek, kapsar = sum(1 - exp(-.14 * d) for d in range(6)), 0
        for tohum in range(100):
            alt, ust = rams.deney(girdi(TEK, 100, gun=6, tohum=tohum))["politikalar"][0]["aksamali_gun"]["aralik"]
            kapsar += alt <= gercek <= ust
        self.assertTrue(88 <= kapsar <= 100, kapsar)


# --- Motordan ayrı ay hesabı ------------------------------------------------

def ayri_atama(ham, son, yasak, giden=()):
    """Kuralın sözlü hâli: zamanındaki plan kalır, kalanlarda bütün eşlemeler denenir, eşitlikte ilk aday kalır.

    giden: gün içi yeniden dağıtımda, ihtiyaç saati geçmiş görevlerin değişmeyen lokomotifi.
    """
    ozellik = {x["id"]: set(x["ozellik"]) for x in ham["lokomotifler"]}
    gorev = sorted(ham["gorevler"], key=lambda g: (ayri.dk(g["kalkis"]), int(g["id"][1:])))
    an = [(ayri.dk(g["kalkis"]) - g["hazirlik"], ayri.dk(g["donus"])) for g in gorev]

    def olur(i, k):
        return k not in yasak and set(gorev[i]["gerek"]) <= ozellik[k] and son[k] is not None and son[k] <= an[i][0]

    sirali = sorted(ozellik, key=lambda k: (len(ozellik[k]), int(k[1:])))
    secenek = [[giden[g["id"]]] if g["id"] in giden else [g["plan"]] if olur(i, g["plan"]) else [k for k in sirali if olur(i, k)] + [None]
               for i, g in enumerate(gorev)]
    en_iyi = None
    for aday in product(*secenek):
        if not any(aday[i] and aday[i] == aday[j] and an[i][0] < an[j][1] and an[j][0] < an[i][1] for i in range(len(an)) for j in range(i)):
            puan = (sum(map(bool, aday)), [bool(x) for x in aday])
            if en_iyi is None or puan > en_iyi[0]:
                en_iyi = puan, aday
    return {g["id"]: k for g, k in zip(gorev, en_iyi[1])}


def ayri_yurut(ham, sabah, hizmet, esik, hiz):
    """Günü dakika dakika oynat. Bir lokomotif arızalanınca, kalan görevi varsa gelecekteki görevler baştan dağıtılır.

    sabah: (dağıtım, hazır dakikaları, göreve verilmeyenler). hizmet: son onarımdan beri biriken dakika.
    """
    atama, son, yasak = sabah
    an = {g["id"]: (ayri.dk(g["kalkis"]) - g["hazirlik"], ayri.dk(g["kalkis"]), ayri.dk(g["donus"])) for g in ham["gorevler"]}
    giden, ariza, hizmet, dagitim = {}, {}, dict(hizmet), 0
    for t in range(min(a for a, *_ in an.values()), max(c for *_, c in an.values()) + 1):
        if {k for k, (_, z) in ariza.items() if z == t} & {atama[g] for g in an if an[g][0] >= t}:
            atama, dagitim = ayri_atama(ham, son, yasak | set(ariza), giden), dagitim + 1
        giden |= {g: atama[g] for g in an if an[g][0] == t}
        for g, k in giden.items():
            if k and k not in ariza and an[g][1] <= t < an[g][2]:
                hizmet[k] += 1
                if hizmet[k] * hiz[k] > esik[k]:
                    ariza[k] = g, t + 1
    return giden, ariza, hizmet, dagitim


def dakika_onar(isler, bas, son):
    """Onarım yeri dakika dakika. Sıradaki ilk gelmiş ve bitmemiş iş bir dakika ilerler."""
    for t in range(bas, son):
        for x in isler:
            if x["kalan"] and x["giris"] <= t:
                x["kalan"] -= 1
                if not x["kalan"]:
                    x["bit"] = t + 1
                break


def ayri_ay(v, D, degisim, onbellek):
    """rams.json kurallarını baştan uygular. Motordan yalnız çekilmiş dış koşullar alınır."""
    ham = v["gunluk_plan"]
    yeniden = 0
    hiz = {k: g["ariza_10000_saat"] / 600000 for g in v["gruplar"] for k in g["lok"]}
    isler = [dict(lok=x["lok"], ariza=0, giris=0, kalan=60 * x["saat"], bit=None) for x in v["baslangic_onarim"]]
    sira_no, hizmet, gunler = {k: 0 for k in hiz}, {k: 0 for k in hiz}, []

    def coz(d, onarimda, bakimda, kapali, yok, sabit):
        """onarimda: lokomotif -> bugünkü dönüş dakikası veya None. Döner: dağıtım, hazır dakikaları, göreve verilmeyenler."""
        loklar, yasak_ = [], set()
        for i, x in enumerate(ham["lokomotifler"]):
            rota_ = [[a, s if sabit else int(s * D.yuzde[d][i][j] / 100 + .5)] for j, (a, s) in enumerate(x["rota"])]
            gelis = ayri.dk(x["gelis"])
            if x["id"] in bakimda or onarimda.get(x["id"], 0) is None:
                rota_ = []
                yasak_.add(x["id"])
            elif x["id"] in onarimda:
                gelis = max(gelis, onarimda[x["id"]] + ham["gecis"])
            loklar.append(dict(x, rota=rota_, gelis=f"{gelis // 60:02d}:{gelis % 60:02d}"))
        no = json.dumps([degisim, loklar, sorted(yasak_), kapali, yok])
        if no not in onbellek:
            hat, ekip, yasak, one = ayri.ayri_model(ham, degisim)
            for kim, a, b in kapali:
                hat[kim][1] -= set(range(a, b))
            for kim in yok:
                ekip[kim][0] = set()
            bugun = dict(ham, lokomotifler=loklar)
            son = ayri.ayri_cizelge(bugun, hat, ekip, ayri.ayri_sira(ham, one))[1]
            onbellek[no] = ayri_atama(bugun, son, yasak | yasak_), son, yasak | yasak_
        return onbellek[no]

    for d in range(v["gun"]):
        bas = 1440 * d
        bugun = [x for x in v["takvim"] if d + 1 in x["gunler"]]
        kapali = [(x["kim"], ayri.dk(x["bas"]), ayri.dk(x["son"])) for x in bugun if x["tur"] == "hat_kapali"]
        kapali += [(x["kim"], *x["pencere"]) for x in D.olay[d] if x["tur"] == "hat_kapali"]
        yok = [x["kim"] for x in [*bugun, *D.olay[d]] if x["tur"] == "ekip_yok"]
        bakimda = {x["kim"] for x in bugun if x["tur"] == "planli_bakim"}
        calisir = not any(x["tur"] == "onarim_yok" for x in [*bugun, *D.olay[d]])
        a, b = (bas + ayri.dk(x) if calisir else bas for x in v["onarim"]["vardiya"])
        sabah = [x for x in isler if x["bit"] is None]
        deneme = copy.deepcopy(sabah)
        dakika_onar(deneme, a, b)
        onarimda = {x["lok"]: None if x["bit"] is None else x["bit"] - bas for x in deneme}
        esik, once = {k: D.ariza(k, sira_no[k])[0] for k in hiz}, hizmet
        atama, ariza, hizmet, dagitim = ayri_yurut(ham, coz(d, onarimda, bakimda, kapali, yok, False), once, esik, hiz)
        yeniden += dagitim
        aksayan, arizalar, nedenler = [g for g, k in atama.items() if k is None], [(k, g, t) for k, (g, t) in ariza.items()], {}
        # Etkeni kaldırılan gün, aynı eşiklerle baştan oynatılır. Arıza kaldırılınca gün içi arıza da olmaz.
        tek = dict(bakim=(onarimda, (), kapali, yok, False), ariza=({}, bakimda, kapali, yok, False),
                   kaynak=(onarimda, bakimda, [], [], False), sure=(onarimda, bakimda, kapali, yok, True)) if aksayan else {}
        gunler_ = {e: coz(d, *x)[0] if e == "ariza" else ayri_yurut(ham, coz(d, *x), once, esik, hiz)[0] for e, x in tek.items()}
        for g in aksayan:
            kurtaran = [e for e, x in gunler_.items() if x[g]]
            nedenler[g] = "duzen" if coz(d, {}, (), [], [], True)[0][g] is None else kurtaran[0] if len(kurtaran) == 1 else "coklu"
        for k, _, t in sorted(arizalar, key=lambda x: (x[2], x[0])):
            isler.append(dict(lok=k, ariza=bas + t, giris=bas + t + v["onarim"]["cekme"], kalan=D.ariza(k, sira_no[k])[1], bit=None))
            sira_no[k] += 1
            hizmet[k] = 0
        dakika_onar([x for x in isler if x["bit"] is None], a, b)
        gunler.append((atama, sorted(aksayan), nedenler, sorted(arizalar), [x["lok"] for x in sabah]))
    onbellek["yeniden"] = onbellek.get("yeniden", 0) + yeniden
    return gunler, sorted((x["lok"], x["ariza"], x["bit"] or 1440 * v["gun"]) for x in isler)


class AyriHesap(unittest.TestCase):
    def test_ornek_ayin_tamami(self):
        """Yirmi ayrı tekrar içinden dördü. Tahsis, aksama, neden, arıza dakikası ve onarım bitişi tek tek aynı."""
        M, onbellek, gorulen, ariza = rams.model(ORNEK), {}, set(), 0
        K = rams.kosul(M)
        for tekrar in (0, 1, 2, 3):
            D = rams.Dis(M, tekrar)
            for P, ham in zip(M["politikalar"], ORNEK["politikalar"]):
                x = rams.Ay(M, P, D, K, True, True)
                gunler, duruslar = ayri_ay(ORNEK, D, ham["degisim"], onbellek)
                for d, (atama, aksayan, neden, arizalar, sabah) in enumerate(gunler):
                    g = x.gunler[d]
                    with self.subTest(tekrar=tekrar, politika=P["id"], gun=d + 1):
                        self.assertEqual({i: k for i, k, *_ in g["gorev"]}, {i: None if i in aksayan else k for i, k in atama.items()})
                        self.assertEqual((sorted(g["aksayan"]), g["neden"], sorted(map(tuple, g["ariza"])), g["onarimda"]),
                                         (aksayan, neden, arizalar, sabah))
                    gorulen |= set(neden.values())
                    ariza += len(arizalar)
                self.assertEqual(sorted(x.duruslar), duruslar)
                self.assertEqual(x.denetim, [])
        self.assertGreaterEqual(gorulen, {"bakim", "sure", "duzen", "coklu"})
        self.assertGreater(ariza, 10)

    def test_kucuk_ay_yogun_ariza(self):
        """Aynı gün iki sefer, kısa ve uzun onarım, onarımsız gün. Yineleme ve kuyruk sık oluşur."""
        plan = gun(dict(L1=("06:00", (60,)), L2=("06:30", (45, 30)), L3=("07:00", ())), dict(
            G1=("08:00", "12:00", "L1"), G2=("09:30", "15:00", "L2"), G3=("13:00", "22:00", "L1")), ekip=("06:00", "14:00"))
        v = girdi(plan, 500, gun=30, sure_yuzde=dict(torna=[80, 100, 150]), baslangic_onarim=[dict(lok="L3", saat=20)],
                  onarim=dict(ad="O", vardiya=["07:00", "19:00"], cekme=45, saat_yuzde=[[2, 50], [9, 30], [30, 20]]),
                  takvim=[dict(ad="B", tur="planli_bakim", kim="L2", gunler=[3, 4]), dict(ad="O", tur="onarim_yok", gunler=[5, 6, 20])],
                  gunluk_olay=[dict(ad="E", tur="ekip_yok", kim="E1", binde=80), dict(ad="O", tur="onarim_yok", binde=50),
                               dict(ad="H", tur="hat_kapali", kim="T1", binde=100, bas="06:00", son="07:30")])
        M, onbellek, gorulen, tekrarlayan = rams.model(v), {}, set(), 0
        for tekrar in range(25):
            D = rams.Dis(M, tekrar)
            x = rams.Ay(M, M["politikalar"][0], D, rams.kosul(M), True, True)
            gunler, duruslar = ayri_ay(v, D, [], onbellek)
            for g, (atama, aksayan, neden, arizalar, _) in zip(x.gunler, gunler):
                self.assertEqual((sorted(g["aksayan"]), g["neden"], sorted(map(tuple, g["ariza"]))), (aksayan, neden, arizalar))
                gorulen |= set(neden.values())
            self.assertEqual(sorted(x.duruslar), duruslar)
            tekrarlayan += max(x.sayac.values()) >= 2
        self.assertEqual(gorulen, {"bakim", "ariza", "kaynak", "coklu"})
        self.assertGreater(tekrarlayan, 15)
        self.assertGreater(onbellek["yeniden"], 60)  # Gün içi yeniden dağıtım da iki hesapta aynı.


# --- Gün devri, yineleme, korunum -------------------------------------------

class GunDevri(unittest.TestCase):
    def test_onarim_gece_bolunur(self):
        v = girdi(TEK, gun=4, baslangic_onarim=[dict(lok="L1", saat=20)])
        x = ay(v)
        self.assertEqual(x.isler, [("L1", 360, 1320), ("L1", 1800, 2040)])  # 16 saat, ertesi gün 06:00–10:00.
        self.assertEqual(x.duruslar, [("L1", 0, 2040)])
        self.assertEqual([g["aksayan"] for g in x.gunler], [["G1"], ["G1"], [], []])
        self.assertEqual([g["neden"].get("G1") for g in x.gunler], ["ariza", "ariza", None, None])
        self.assertEqual((x.aksamali, x.kapanan, x.acik, x.maruziyet), (2, 1, {}, 2 * 14 * 60))
        y = ay(v | dict(takvim=[dict(ad="Yok", tur="onarim_yok", gunler=[2])]))
        self.assertEqual(y.duruslar, [("L1", 0, 2040 + 1440)])
        self.assertEqual(y.aksamali, 3)

    def test_ihtiyac_dakikasi_ve_donus_payi(self):
        # Onarım 07:00'de biter, 5 dakika geçişle 07:05'te hazırdır. Bir dakika fark sonucu değiştirir.
        for saat, aksayan in (("07:05", []), ("07:04", ["G1"])):
            plan = gun(dict(L1=("06:00", ())), dict(G1=(saat, "22:00", "L1")))
            self.assertEqual(ay(girdi(plan, gun=1, baslangic_onarim=[dict(lok="L1", saat=1)])).gunler[0]["aksayan"], aksayan)

    def test_yedek_yetisirse_aksama_yok(self):
        plan = lambda gelis: gun(dict(L1=("06:00", ()), L2=(gelis, ())), dict(G1=("08:00", "22:00", "L1")))
        v = lambda gelis: girdi(plan(gelis), gun=2, takvim=[dict(ad="B", tur="planli_bakim", kim="L1", gunler=[1])])
        self.assertEqual(ay(v("08:00")).gunler[0]["gorev"], [["G1", "L2", "yedek", 480]])
        self.assertEqual((ay(v("08:00")).aksamali, ay(v("08:01")).aksamali), (0, 1))

    def test_yineleme_her_arizaya_yeni_esik_verir(self):
        v = girdi(TEK, 1000, gun=30, onarim=dict(ad="O", vardiya=["06:00", "22:00"], cekme=0, saat_yuzde=[[1, 100]]))
        M = rams.model(v)
        D = rams.Dis(M, 0)
        x = ay(v, D=D)
        self.assertGreater(x.ariza, 10)
        self.assertEqual(x.sayac["L1"], x.ariza)
        # Her arıza, kendi eşiğini aşan ilk tam hizmet dakikasında olur. Kalan hizmet sıradaki eşiğe yetmez.
        esik = [int(D.ariza("L1", i)[0] / M["hiz"]["L1"]) + 1 for i in range(x.ariza + 1)]
        self.assertTrue(0 <= x.maruziyet - sum(esik[:-1]) < esik[-1])

    def test_ornek_ayda_korunum_ve_sinirlar(self):
        M = rams.model(ORNEK)
        for tekrar in range(20):
            D = rams.Dis(M, tekrar)
            for P in M["politikalar"]:
                x = rams.Ay(M, P, D, rams.kosul(M), True, True)
                self.assertEqual(x.kapanan + len(x.acik), x.ariza + 1)  # Bir onarım önceki dönemden devreder.
                for liste in (sorted((a, b) for _, a, b in x.isler), *(sorted((a, b) for n, a, b in x.duruslar if n == k) for k in M["hiz"])):
                    self.assertTrue(all(p[1] <= s[0] for p, s in zip(liste, liste[1:])))
                for _, a, b in x.isler:
                    d = a // 1440
                    self.assertTrue(1440 * d + 360 <= a < b <= 1440 * d + 1320)
                    self.assertNotIn(d + 1, (7, 14, 21, 28))
                T = {g["id"]: g for g in M["temel"]["gorevler"]}
                sefer = 0
                for g in x.gunler:
                    kesildi = {no: t for _, no, t in g["ariza"]}
                    sefer += sum(kesildi.get(no, T[no]["donus"]) - T[no]["kalkis"] for no, k, *_ in g["gorev"] if k)
                self.assertEqual(x.maruziyet, sefer)
                ariza, bakim = x.durus()
                self.assertEqual(ariza, sum(b - a for _, a, b in x.duruslar))
                self.assertLessEqual(bakim, 3 * 1440)
                self.assertEqual(x.denetim, [])
                for g in x.gunler:  # Arızalı veya bakımdaki lokomotif göreve verilmez, aynı lokomotif çakışan iki sefere gitmez.
                    atanan = [(k, no) for no, k, *_ in g["gorev"] if k]
                    yok = set(g["bakimda"]) | set(g["onarimda"]) - set(g["donen"])
                    self.assertFalse({k for k, _ in atanan} & yok)
                    for i, (k, a) in enumerate(atanan):
                        for n, b in atanan[i + 1:]:
                            self.assertFalse(k == n and rota.kesisir(*(rota.bul(M["temel"], "gorevler", z) for z in (a, b))))

    def test_cakisan_durus_bir_kez_sayilir(self):
        x = ay(girdi(TEK, gun=3, baslangic_onarim=[dict(lok="L1", saat=20)], takvim=[dict(ad="B", tur="planli_bakim", kim="L1", gunler=[1, 2, 3])]))
        self.assertEqual(x.durus(), (2040, 3 * 1440 - 2040))

    def test_sefer_sonrasi_rutin_biten_adimlari_tasir(self):
        plan = gun(dict(L1=("06:00", (60,)), L2=("06:00", (60, 60))), dict(G1=("07:00", "22:00", "L1")))
        tarama = [dict(tur="rutin", ad="Rutin", degerler=["her_gun", "sefer_sonrasi"])]
        v = girdi(plan, gun=3, taramalar=tarama, takvim=[dict(ad="B", tur="planli_bakim", kim="L1", gunler=[3])])
        M = rams.model(v)
        self.assertEqual(ay(v).gunler[2]["aksayan"], ["G1"])  # Her gün rutin gerekirse L2 08:05'te hazır olur.
        x = ay(v, K=rams.kosul(M, "rutin", None, "sefer_sonrasi"))
        self.assertEqual(x.gunler[2]["gorev"], [["G1", "L2", "yedek", 360]])


# --- Nedenler ----------------------------------------------------------------

class Nedenler(unittest.TestCase):
    def ilk(self, plan, **degis):
        return ay(girdi(plan, **({"gun": 1} | degis))).gunler[0]["neden"].get("G1")

    def test_tek_ve_coklu_neden(self):
        is_li = gun(dict(L1=("06:00", (60,))), dict(G1=("07:00", "22:00", "L1")))
        bakim = dict(ad="B", tur="planli_bakim", kim="L1", gunler=[1])
        kapali = dict(ad="K", tur="hat_kapali", kim="T1", gunler=[1], bas="06:00", son="08:00")
        devreden = [dict(lok="L1", saat=48)]
        self.assertIsNone(self.ilk(is_li))
        self.assertEqual(self.ilk(is_li, takvim=[bakim]), "bakim")
        self.assertEqual(self.ilk(is_li, baslangic_onarim=devreden), "ariza")
        self.assertEqual(self.ilk(is_li, takvim=[kapali]), "kaynak")
        self.assertEqual(self.ilk(is_li, takvim=[dict(ad="E", tur="ekip_yok", kim="E1", gunler=[1])]), "kaynak")
        self.assertEqual(self.ilk(is_li, sure_yuzde=dict(torna=[100, 100, 300])), "sure")
        self.assertEqual(self.ilk(gun(dict(L1=("06:00", (90,))), dict(G1=("07:00", "22:00", "L1")))), "duzen")
        self.assertEqual(self.ilk(is_li, takvim=[bakim, kapali]), "coklu")  # İkisi birlikte kalkmadan yetişmez.
        yedekli = gun(dict(L1=("06:00", ()), L2=("06:00", ())), dict(G1=("07:00", "22:00", "L1")))
        self.assertEqual(self.ilk(yedekli, takvim=[bakim], baslangic_onarim=[dict(lok="L2", saat=48)]), "coklu")  # Biri kalksa yeter.

    def test_ayni_gun_ikinci_sefer(self):
        plan = gun(dict(L1=("06:00", ())), dict(G1=("07:00", "14:00", "L1"), G2=("15:00", "22:00", "L1")))
        v = girdi(plan, 5000, gun=1)
        gorulen = 0
        for tekrar in range(30):
            g = ay(v, tekrar).gunler[0]
            if g["kesilen"] == ["G1"]:
                gorulen += 1
                self.assertEqual((g["aksayan"], g["neden"]), (["G2"], dict(G2="ariza")))
        self.assertGreater(gorulen, 20)


# --- Gün içi yeniden dağıtım -----------------------------------------------------

class YenidenDagitim(unittest.TestCase):
    """Eşikler elle yazılır, arıza dakikası bellidir. 600/10.000 saat, hizmet dakikası başına 0,001 birikimdir."""

    def gunu(self, plan, arizalar, politika=0, **degis):
        """arizalar: lokomotif -> ilk arızaya kadar hizmet dakikası."""
        v = girdi(plan, 600, **({"gun": 1} | degis))
        M = rams.model(v)
        D = rams.Dis(M, 0)
        for k, (_, liste) in D.arizalar.items():
            liste += [((dk - .5) / 1000, 60) for ad, dk in arizalar.items() if ad == k] + [(99, 60)] * 3
        x = ay(v, D=D, politika=politika)
        self.assertEqual(x.denetim, [])
        return x.gunler[0], x

    def iki_sefer(self, **yedek):
        """L1 günde iki sefere yazılı: 07:00–14:00 ve 15:00–22:00. yedek: kimlik -> geliş."""
        return gun(dict(L1=("06:00", ()), **{k: (g, ()) for k, g in yedek.items()}),
                   dict(G1=("07:00", "14:00", "L1"), G2=("15:00", "22:00", "L1")))

    def test_bos_yedek_ikinci_gorevi_alir(self):
        g, x = self.gunu(self.iki_sefer(L2="06:00"), dict(L1=60))
        self.assertEqual(g["ariza"], [["L1", "G1", 480]])
        self.assertEqual([s[:3] for s in g["gorev"]], [["G1", "L1", "plan"], ["G2", "L2", "yedek"]])
        self.assertEqual((g["aksayan"], g["kesilen"], g["plansiz"]), ([], ["G1"], dict(G2="arizalandi")))
        self.assertEqual((x.aksamali, x.genis, x.maruziyet), (0, 1, 60 + 7 * 60))
        g, x = self.gunu(self.iki_sefer(), dict(L1=60))  # Yedek yoksa görev aksar.
        self.assertEqual((g["aksayan"], g["neden"], x.maruziyet), (["G2"], dict(G2="ariza"), 60))

    def test_ihtiyac_dakikasinda_ogrenilen_ariza(self):
        plan = gun(dict(L1=("06:00", ()), L2=("06:00", ())), dict(G1=("07:00", "15:00", "L1"), G2=("15:00", "22:00", "L1")))
        g, _ = self.gunu(plan, dict(L1=480))  # Tam 15:00'te, dönüşün son dakikasında.
        self.assertEqual((g["ariza"], g["aksayan"], g["gorev"][1][1]), ([["L1", "G1", 900]], [], "L2"))

    def test_gec_mesgul_uygunsuz_ve_verilmeyen_yedek_atanmaz(self):
        for gelis, aksayan in (("15:00", []), ("15:01", ["G2"])):
            self.assertEqual(self.gunu(self.iki_sefer(L2=gelis), dict(L1=60))[0]["aksayan"], aksayan, gelis)
        for donus, aksayan in (("15:00", []), ("15:01", ["G2"])):  # Seferdeki lokomotif dönüşüne kadar boş değildir.
            plan = self.iki_sefer(L2="06:00")
            plan["gorevler"].append(dict(plan["gorevler"][0], id="G3", kalkis="08:00", donus=donus, plan="L2"))
            self.assertEqual(self.gunu(plan, dict(L1=60))[0]["aksayan"], aksayan, donus)
        plan = self.iki_sefer(L2="06:00")
        plan["lokomotifler"][0]["ozellik"], plan["gorevler"][1]["gerek"] = ["x"], ["x"]
        self.assertEqual(self.gunu(plan, dict(L1=60))[0]["aksayan"], ["G2"])
        politikalar = [dict(id="a", ad="A", kisa="A", degisim=[]), dict(id="b", ad="B", kisa="B", degisim=[dict(tur="goreve_verme", lokomotif="L2")])]
        for j, aksayan in enumerate(([], ["G2"])):
            self.assertEqual(self.gunu(self.iki_sefer(L2="06:00"), dict(L1=60), j, politikalar=politikalar)[0]["aksayan"], aksayan)

    def test_arizali_yedek_verilmez_siradaki_verilir(self):
        plan = self.iki_sefer(L2="06:00", L3="06:00")
        plan["gorevler"].append(dict(plan["gorevler"][0], id="G3", kalkis="08:00", donus="12:00", plan="L2"))
        g, _ = self.gunu(plan, dict(L1=60, L2=30))
        self.assertEqual((g["kesilen"], g["aksayan"], {s[0]: s[1] for s in g["gorev"]}), (["G1", "G3"], [], dict(G1="L1", G2="L3", G3="L2")))

    def test_zamanindaki_plan_ve_baslamis_gorev_korunur(self):
        plan = self.iki_sefer(L2="06:00")
        plan["gorevler"] += [dict(plan["gorevler"][0], id="G3", kalkis="07:30", donus="12:00", plan="L2"),
                             dict(plan["gorevler"][0], id="G4", kalkis="15:00", donus="21:00", plan="L2")]
        g, _ = self.gunu(plan, dict(L1=60))
        self.assertEqual({s[0]: s[1] for s in g["gorev"]}, dict(G1="L1", G2=None, G3="L2", G4="L2"))
        plan["lokomotifler"].append(dict(plan["lokomotifler"][0], id="L3"))
        g, _ = self.gunu(plan, dict(L1=60), gruplar=[dict(id="g", ad="G", lok=["L1", "L2", "L3"], ariza_10000_saat=600)])
        self.assertEqual({s[0]: s[1] for s in g["gorev"]}, dict(G1="L1", G2="L3", G3="L2", G4="L2"))

    def test_bakim_ve_gun_ici_ariza_coklu_nedendir(self):
        bakim = [dict(ad="B", tur="planli_bakim", kim="L2", gunler=[1])]
        g, _ = self.gunu(self.iki_sefer(L2="06:00"), dict(L1=60), takvim=bakim)
        self.assertEqual((g["aksayan"], g["neden"]), (["G2"], dict(G2="coklu")))  # Bakım olmasa L2, arıza olmasa L1 giderdi.
        g, _ = self.gunu(self.iki_sefer(L2="15:01"), dict(L1=60))
        self.assertEqual(g["neden"], dict(G2="ariza"))  # Yedek zaten geç, tek etken arızadır.

    def test_yurutme_girdiyi_degistirmez(self):
        M = rams.model(girdi(self.iki_sefer(L2="06:00"), 600))
        hazir, atama, kalan = dict(L1=360, L2=360), dict(G1="L1", G2="L1"), dict(L1=.0595, L2=99)
        once = copy.deepcopy((hazir, atama, kalan))
        sefer, ariza, hizmet, yeni = rams.gunu_yurut(M["politikalar"][0]["m"], hazir, atama, kalan, M["hiz"])
        self.assertEqual((sefer, ariza, hizmet), (dict(G1="L1", G2="L2"), dict(L1=(480, "G1")), 480))
        self.assertAlmostEqual(yeni["L2"], 99 - .42)
        self.assertEqual((hazir, atama, kalan), once)

    def test_planlinin_neden_gitmedigi_ayri_yazilir(self):
        bos, isli = (gun(dict(L1=("06:00", r)), dict(G1=("07:00", "22:00", "L1"))) for r in ((), (120,)))
        verme = [dict(id="a", ad="A", kisa="A", degisim=[]), dict(id="b", ad="B", kisa="B", degisim=[dict(tur="goreve_verme", lokomotif="L1")])]
        for kod, plan, politika, degis in (
                ("goreve_verilmez", bos, 1, dict(politikalar=verme)), ("onarimda", bos, 0, dict(baslangic_onarim=[dict(lok="L1", saat=48)])),
                ("bakimda", bos, 0, dict(takvim=[dict(ad="B", tur="planli_bakim", kim="L1", gunler=[1])])), ("gec", isli, 0, {}),
                ("bitmedi", isli, 0, dict(takvim=[dict(ad="E", tur="ekip_yok", kim="E1", gunler=[1])]))):
            g, _ = self.gunu(plan, {}, politika, **degis)
            self.assertEqual((g["aksayan"], g["plansiz"], g["ariza"]), (["G1"], dict(G1=kod), []), kod)
        self.assertEqual(self.gunu(bos, {})[0]["plansiz"], {})


class SureKipi(unittest.TestCase):
    """En sık sürenin planın kendisi olmadığı dağılım."""
    PLAN = gun(dict(L1=("06:00", (60,))), dict(G1=("07:00", "22:00", "L1")))

    def test_sapma_kapaninca_plan_suresi_kullanilir(self):
        tarama = [dict(tur="kapat", ad="Kapat", degerler=["yok", "sure", "hepsi"]), dict(tur="sure", ad="Süre", kim="torna", degerler=[90, 100])]
        v = girdi(self.PLAN, gun=5, sure_yuzde=dict(torna=[140, 150, 160]), taramalar=tarama)
        r = rams.deney(v)
        self.assertEqual({s["deger"]: s["p"][0]["ort"] for s in r["taramalar"][0]["satirlar"]}, dict(yok=5, sure=0, hepsi=0))
        self.assertEqual([g["p"][0]["neden"]["G1"] for g in r["gunler"]], [dict(sure=50)] * 5)
        M = rams.model(v)
        self.assertEqual({x for g in rams.Dis(M, 0).rotalar(rams.kosul(M, "kapat", None, "sure")) for x in g}, {(("torna", 60),)})
        ikisi = rams.kosul(M, "sure", "torna", 90) | dict(kapat=frozenset(("sure",)))
        self.assertEqual({x for g in rams.Dis(M, 0).rotalar(ikisi) for x in g}, {(("torna", 54),)})

    def test_plan_suresi_de_yetmiyorsa_neden_duzendir(self):
        plan = gun(dict(L1=("06:00", (61,))), dict(G1=("07:00", "22:00", "L1")))
        r = rams.deney(girdi(plan, gun=2, sure_yuzde=dict(torna=[140, 150, 160])))
        self.assertEqual(r["gunler"][0]["p"][0]["neden"]["G1"], dict(duzen=50))


# --- İki ölçü, iki karar ---------------------------------------------------------

def celiski():
    """İlk düzende G2 sık gecikir. İkincide G1'i çok arızalanan L2 alır. İki ölçü ters yöndedir."""
    plan = gun(dict(L1=("06:00", (60,)), L2=("06:00", ()), L3=("06:00", (60,))), dict(G1=("07:35", "22:00", "L1"), G2=("08:00", "22:00", "L3")))
    plan["lokomotifler"][2]["ozellik"], plan["gorevler"][1]["gerek"] = ["x"], ["x"]
    return girdi(plan, gun=30, sure_yuzde=dict(torna=[50, 100, 150]),
                 gruplar=[dict(id="g", ad="A", lok=["L1", "L3"], ariza_10000_saat=0), dict(id="s", ad="B", lok=["L2"], ariza_10000_saat=5000)],
                 onarim=dict(ad="O", vardiya=["06:00", "22:00"], cekme=0, saat_yuzde=[[1, 100]]),
                 politikalar=[dict(id="a", ad="A", kisa="A", degisim=[]), dict(id="b", ad="B", kisa="B", degisim=[dict(tur="one_al", lokomotif="L3")])])


class IkiKarar(unittest.TestCase):
    def test_birlikte_tablosu(self):
        for a, b, beklenen in (("ilk", "ilk", "ilk"), ("ikinci", "ikinci", "ikinci"), ("esit", "esit", "esit"), ("belirsiz", "belirsiz", "belirsiz"),
                               ("ilk", "ikinci", "celisik"), ("ikinci", "ilk", "celisik"), ("esit", "belirsiz", "belirsiz"), ("belirsiz", "esit", "belirsiz"),
                               *((k, z, "yalniz_zamaninda") for k in ("ilk", "ikinci") for z in ("esit", "belirsiz")),
                               *((z, k, "yalniz_yolda") for k in ("ilk", "ikinci") for z in ("esit", "belirsiz"))):
            self.assertEqual(rams.birlikte(a, b), beklenen, (a, b))

    def test_ters_yondeki_olculer_tek_oneriye_birlesmez(self):
        v = celiski()
        for ters in (False, True):
            r = rams.deney(v | dict(politikalar=v["politikalar"][::-1]) if ters else v)
            k, f, isaret = r["karar"], r["fark"], -1 if ters else 1
            self.assertEqual((k["tercih"], k["genis_tercih"], k["birlikte"]), (*(("ilk", "ikinci") if ters else ("ikinci", "ilk")), "celisik"))
            self.assertGreater(isaret * f["aksamali_gun"]["ort"], 10)
            self.assertLess(isaret * f["genis_gun"]["ort"], -10)

    def test_ornekte_iki_olcu_ayni_yonde(self):
        k = rams.deney(ORNEK | dict(tekrar=50, tarama_tekrar=50, taramalar=[], alternatifler=[]))["karar"]
        self.assertEqual((k["tercih"], k["genis_tercih"], k["birlikte"]), ("ikinci", "ikinci", "ikinci"))


class Alternatifler(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.veri = ORNEK | dict(tekrar=70, tarama_tekrar=50, taramalar=ORNEK["taramalar"][:1])
        cls.r = rams.deney(cls.veri)

    def test_iki_duzene_karsi_esli_fark_elle_ayni(self):
        """Tekrar tekrar koşulan aylardan, motorun toplamı kullanılmadan. Yalnız ilk 50 tekrar girer."""
        M = rams.model(self.veri)
        aylar = []
        for i in range(50):
            D, K = rams.Dis(M, i), rams.kosul(M)
            aylar.append([(x.aksamali, x.genis) for x in (rams.Ay(M, P, D, K) for P in M["politikalar"] + M["alternatifler"])])
        for no, a in enumerate(self.r["alternatifler"]):
            for olcu, kayit in enumerate((a, a["genis"])):
                for j, ad in enumerate(("ilkten_az", "ikinciden_az")):
                    f = [s[j][olcu] - s[2 + no][olcu] for s in aylar]
                    ort = sum(f) / 50
                    sapma = sqrt(sum((x - ort)**2 for x in f) / 49)
                    pay = 2.009575 * sapma / sqrt(50)  # Student t, 49 serbestlik.
                    self.assertAlmostEqual(kayit[ad]["ort"], ort, places=5)
                    for bulunan, beklenen in zip(kayit[ad]["aralik"], (ort - pay, ort + pay)):
                        self.assertAlmostEqual(bulunan, beklenen, places=3)
                    self.assertEqual(kayit["kiyas"][j], "az" if ort - pay > 1 else "cok" if ort + pay < -1 else
                                     "esit" if -1 <= ort - pay and ort + pay <= 1 else "belirsiz")
            self.assertAlmostEqual(a["aksamali_gun"]["ort"], sum(s[2 + no][0] for s in aylar) / 50, places=5)
            self.assertAlmostEqual(a["genis_gun"]["ort"], sum(s[2 + no][1] for s in aylar) / 50, places=5)

    def test_politika_sirasi_oneriyi_degistirmez(self):
        r = rams.deney(self.veri | dict(politikalar=self.veri["politikalar"][::-1]))
        self.assertEqual(r["secenek"], self.r["secenek"])
        self.assertEqual((self.r["karar"]["tercih"], r["karar"]["tercih"]), ("ikinci", "ilk"))
        for a, b in zip(self.r["alternatifler"], r["alternatifler"]):
            for x, y in ((a, b), (a["genis"], b["genis"])):
                self.assertEqual((x["ilkten_az"], x["ikinciden_az"], x["kiyas"]), (y["ikinciden_az"], y["ilkten_az"], y["kiyas"][::-1]))
        self.assertEqual(self.r["secenek"]["en_iyi"], "sira30")

    def test_bir_ana_duzenden_kotu_secenek_onerilmez(self):
        vardiya = [dict(tur="vardiya", ekip="E3", bas="08:10", son="16:10")]
        v = self.veri | dict(alternatifler=[dict(id="on", ad="08:10", kisa="08:10", degisim=vardiya)])
        for sira, kiyas in ((1, ["az", "cok"]), (-1, ["cok", "az"])):
            r = rams.deney(v | dict(politikalar=v["politikalar"][::sira]))
            self.assertEqual(r["alternatifler"][0]["kiyas"], kiyas)
            self.assertEqual(r["secenek"], dict(tekrar=50, en_iyi=None, ayrilmayan=[]))

    def test_esik_kesin_asilmadan_iyi_denmez(self):
        v = ORNEK | dict(tekrar=200, taramalar=[], alternatifler=[x for x in ORNEK["alternatifler"] if x["id"] == "kaydir15"])
        r = rams.deney(v)
        a = r["alternatifler"][0]
        alt, ust = a["ikinciden_az"]["aralik"]
        self.assertTrue(0 < alt < 1 < ust, (alt, ust))  # Yön belli, 1 gün eşiği aşılmıyor.
        self.assertEqual((a["kiyas"], r["secenek"]["en_iyi"]), (["az", "belirsiz"], None))

    def test_ayrilmayan_secenek_yazilir(self):
        iyi = next(x for x in ORNEK["alternatifler"] if x["id"] == "sira30")
        r = rams.deney(self.veri | dict(alternatifler=[iyi, dict(iyi, id="kopya", ad="Kopya", kisa="Kopya")]))
        self.assertEqual(r["secenek"], dict(tekrar=50, en_iyi="sira30", ayrilmayan=["kopya"]))
        self.assertEqual(rams.deney(self.veri | dict(alternatifler=[]))["secenek"], dict(tekrar=50, en_iyi=None, ayrilmayan=[]))

    def test_taramada_iki_olcu_ayri(self):
        t = self.r["taramalar"][0]
        self.assertEqual(self.r["tarama_tabani"], {k: v for k, v in t["satirlar"][0].items() if k != "deger"})
        for s in t["satirlar"]:
            for x in (s, s["genis"]):
                self.assertAlmostEqual(x["fark"]["ort"], x["p"][0]["ort"] - x["p"][1]["ort"], places=5)
                self.assertEqual(x["tercih"], rams.tercih(x["fark"], 1))
            self.assertTrue(all(g["ort"] >= z["ort"] for g, z in zip(s["genis"]["p"], s["p"])))
        self.assertEqual(t["genis_degisen"], [s["deger"] for s in t["satirlar"] if s["genis"]["tercih"] != t["satirlar"][0]["genis"]["tercih"]])
        kapali = next(s for s in t["satirlar"] if s["deger"] == "ariza")
        self.assertEqual(kapali["genis"]["p"], kapali["p"])  # Arıza yoksa iki ölçü aynıdır.


# --- Eşlenmişlik ve tekrar üretim ---------------------------------------------

class Eslenmislik(unittest.TestCase):
    def test_etkisiz_politika_farki_sifir(self):
        r = rams.deney(girdi(TEK, 100, gun=8, tekrar=60, alternatifler=[dict(id="c", ad="C", kisa="C", degisim=[])]))
        self.assertEqual(r["fark"]["aksamali_gun"], dict(ort=0, sapma=0, aralik=[0, 0]))
        self.assertEqual(r["fark"]["tekrar"], dict(ilk_az=0, esit=60, ikinci_az=0))
        self.assertEqual(r["politikalar"][0]["aksamali_gun"], r["politikalar"][1]["aksamali_gun"])
        self.assertEqual(r["karar"]["tercih"], "esit")
        self.assertTrue(all(g["fark"]["aralik"][0] < 0 < g["fark"]["aralik"][1] for g in r["gunler"]))

    def test_dis_kosul_politikadan_ve_siradan_bagimsiz(self):
        M = rams.model(ORNEK)
        K = rams.kosul(M)

        class Belleksiz(dict):
            def __contains__(self, _):
                return False

        for tekrar in range(6):
            gorulen = []
            for sira, belleksiz in (((0, 1), False), ((1, 0), False), ((0, 1), True)):
                D = rams.Dis(M, tekrar)
                if belleksiz:
                    D.bellek = Belleksiz()
                x = {j: rams.Ay(M, M["politikalar"][j], D, K, True, True) for j in sira}
                gorulen.append([(x[j].gunler, x[j].duruslar, x[j].maruziyet) for j in (0, 1)])
                gorulen[-1].append((D.yuzde, D.kaynak, [[D.ariza(k, i) for i in range(5)] for k in M["hiz"]]))
            self.assertEqual(gorulen[0], gorulen[1])
            self.assertEqual(gorulen[0], gorulen[2])

    def test_kosul_ve_tekrar_sayisi_ana_sonucu_degistirmez(self):
        """Tarama eklemek veya tekrar artırmak önceki tekrarların dış koşulunu kaydırmaz."""
        temel = rams.deney(girdi(TEK, 100, gun=6, tekrar=60))
        ek = rams.deney(girdi(TEK, 100, gun=6, tekrar=60, taramalar=[dict(tur="ariza", ad="A", degerler=[0, 100, 300])]))
        self.assertEqual(temel["gunler"], ek["gunler"])
        self.assertEqual(temel["politikalar"], ek["politikalar"])
        satir = {s["deger"]: s["p"][0]["ort"] for s in ek["taramalar"][0]["satirlar"]}
        self.assertEqual((satir[0], satir[0] < satir[100] < satir[300]), (0, True))
        self.assertEqual(rams.Dis(rams.model(girdi(TEK, 100)), 3).yuzde, rams.Dis(rams.model(girdi(TEK, 100, tekrar=90)), 3).yuzde)

    def test_belirsizlik_kapaninca_rota_gunune_doner(self):
        M = rams.model(ORNEK)
        for tekrar in (0, 7):
            D = rams.Dis(M, tekrar)
            a, b = (rams.Ay(M, P, D, rams.kosul(M, "kapat", None, "hepsi"), True) for P in M["politikalar"])
            self.assertEqual((a.aksamali, b.aksamali, a.ariza, b.ariza), (30, 0, 0, 0))
            self.assertEqual({tuple(g["aksayan"]) for g in a.gunler}, {("G5",)})
        s = rota.deney(ORNEK["gunluk_plan"])["sonuclar"]
        self.assertEqual((s["0-0-0-0"]["aksayan"], s["0-1-0-0"]["aksayan"]), (["G5"], []))

    def test_gun_ici_sevk_ayni_sayida_gorev_karsilar(self):
        """Tahsis günün hazır saatlerini birlikte görür. Yalnız o ana kadarki bilgiyle yapılan sevk de aynı sayıya ulaşıyor.

        Sevk, görevleri kalkış sırasında ele alır. Sonraki görevin planlı lokomotifini ödünç vermez.
        """
        M = rams.model(ORNEK)
        ozellik = {x["id"]: x["ozellik"] for x in M["temel"]["lokomotifler"]}
        gunler, asil = [], rams.gun_coz

        def izle(*x):
            gunler.append(asil(*x))
            return gunler[-1]
        with mock.patch.object(rams, "gun_coz", izle):
            for tekrar in range(40):
                D = rams.Dis(M, tekrar)
                for P in M["politikalar"]:
                    rams.Ay(M, P, D, rams.kosul(M))
        self.assertEqual(len(gunler), 40 * 2 * 30)
        yedekli = 0
        for m, _, hazir, atama in gunler:
            dolu, verilen = {}, 0
            for g in m["gorevler"]:
                uygun = [k for k in hazir if rota.bul(m, "lokomotifler", k)["goreve"] and hazir[k] is not None and hazir[k] <= g["ihtiyac"]
                         and set(g["gerek"]) <= set(ozellik[k]) and not any(rota.kesisir(g, o) for o in dolu.get(k, ()))]
                ayrilan = {o["plan"] for o in m["gorevler"] if o is not g and o["ihtiyac"] >= g["ihtiyac"] and rota.kesisir(g, o)}
                uygun = [g["plan"]] if g["plan"] in uygun else sorted((k for k in uygun if k not in ayrilan), key=lambda k: (len(ozellik[k]), k))
                if uygun:
                    verilen += 1
                    yedekli += uygun[0] != g["plan"]
                    dolu.setdefault(uygun[0], []).append(g)
            self.assertEqual(verilen, len(atama))
        self.assertGreater(yedekli, 1000)


# --- Çıktının iç tutarlılığı ---------------------------------------------------

class Cikti(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.veri = ORNEK | dict(tekrar=60, tarama_tekrar=50)
        cls.once = copy.deepcopy(cls.veri)
        cls.r = rams.deney(cls.veri)

    def test_sayimlar_birbirini_tutar(self):
        N = 60
        for j, p in enumerate(self.r["politikalar"]):
            gunluk = [g["p"][j] for g in self.r["gunler"]]
            self.assertEqual(sum(n for _, n in p["dagilim"]), N)
            self.assertEqual(sum(k * n for k, n in p["dagilim"]), sum(g["aksama"] for g in gunluk))
            self.assertAlmostEqual(p["aksamali_gun"]["ort"] * N, sum(g["aksama"] for g in gunluk), places=3)
            gorev = sum(sum(g["gorev"].values()) for g in gunluk)
            self.assertAlmostEqual(p["aksayan_gorev"]["ort"] * N, gorev, places=3)
            self.assertAlmostEqual(p["zamaninda"], 1 - gorev / (N * 150), places=5)
            for g in gunluk:
                self.assertEqual({k: sum(v.values()) for k, v in g["neden"].items()}, g["gorev"])
                self.assertTrue(max(g["gorev"].values()) <= g["aksama"] <= g["genis"] <= N)
                self.assertLessEqual(g["genis"], g["aksama"] + g["kesilen"])
            sirali = sorted(range(30), key=lambda d: (-gunluk[d]["aksama"], -sum(gunluk[d]["gorev"].values()), d))
            self.assertEqual(p["kritik"], [d + 1 for d in sirali[:5]])
        for g in self.r["gunler"]:
            self.assertEqual(g["fark"]["yalniz"][0] - g["fark"]["yalniz"][1], g["p"][0]["aksama"] - g["p"][1]["aksama"])
        f = self.r["fark"]
        self.assertEqual(sum(f["tekrar"].values()), N)
        a, b = (p["aksamali_gun"]["ort"] for p in self.r["politikalar"])
        self.assertAlmostEqual(f["aksamali_gun"]["ort"], a - b, places=5)

    def test_ornek_iz_yeniden_kosulunca_ayni(self):
        iz = self.r["iz"]
        M = rams.model(self.veri)
        D = rams.Dis(M, iz["tekrar"] - 1)
        for j, P in enumerate(M["politikalar"]):
            x = rams.Ay(M, P, D, rams.kosul(M), True, True)
            self.assertEqual(iz["aksamali"][j], x.aksamali)
            self.assertEqual(iz["aksamali"][j], sum(any(s[2] == "acik" for s in g["p"][j]["gorev"]) for g in iz["gunler"]))
            for g, y in zip(iz["gunler"], x.gunler):
                self.assertEqual({s[0]: s[4] for s in g["p"][j]["gorev"] if s[4]}, y["neden"])

    def test_tarama_tabani_ana_kosulun_alt_kumesi(self):
        for t in self.r["taramalar"]:
            taban = next(s for s in t["satirlar"] if s["deger"] == t["taban"])
            self.assertEqual(taban["p"], [s["p"] for s in self.r["taramalar"][0]["satirlar"] if s["deger"] == "yok"][0])
            self.assertEqual(t["degisen"], [s["deger"] for s in t["satirlar"] if s["tercih"] != taban["tercih"]])
        hepsi = next(s for s in self.r["taramalar"][0]["satirlar"] if s["deger"] == "hepsi")
        self.assertEqual([p["ort"] for p in hepsi["p"]], [30, 0])

    def test_kapilar_acik_kalir_ve_girdi_degismez(self):
        self.assertEqual((self.r["emniyet"]["durum"], self.r["emniyet"]["karar"], self.r["karar"]["saha_karari"]), ("bekliyor", None, None))
        self.assertEqual(self.r["denetim"], dict(gun=2 * 20 * 30, ihlal=0))
        self.assertEqual(self.veri, self.once)
        self.assertEqual(ORNEK["gunluk_plan"], ayri.HAM)
        json.dumps(self.r, allow_nan=False)

    def test_tercih_kurali(self):
        for aralik, beklenen in (((1.1, 3), "ikinci"), ((1, 3), "belirsiz"), ((-3, -1.1), "ilk"), ((-1, 1), "esit"), ((-1.1, 1), "belirsiz"), ((.2, .8), "esit")):
            self.assertEqual(rams.tercih(dict(aralik=list(aralik)), 1), beklenen)
        self.assertEqual(rams.tercih(dict(aralik=[0, 0]), 0), "esit")

    def test_sifir_ariza_ve_tek_gun(self):
        r = rams.deney(girdi(TEK, gun=1))
        x = r["politikalar"][0]
        self.assertEqual((x["aksamali_gun"]["ort"], x["zamaninda"], x["ram"]["R"]["hiz_10000"], x["ram"]["A"]["kullanilabilirlik"]), (0, 1, 0, 1))
        self.assertGreater(r["gunler"][0]["p"][0]["aralik"][1], .05)  # Elli tekrarda görülmemek imkânsızlık değildir.
        hic = rams.deney(girdi(TEK, gun=1, baslangic_onarim=[dict(lok="L1", saat=48)]))["politikalar"][0]
        self.assertEqual((hic["ram"]["R"]["maruziyet_saat"], hic["ram"]["R"]["hiz_10000"], hic["zamaninda"]), (0, None, 0))


# --- Hatalı girdi -------------------------------------------------------------

class GecersizGirdi(unittest.TestCase):
    def test_reddedilen_alanlar(self):
        def ata(*yol_ve_deger):
            *yol, son, deger = yol_ve_deger

            def f(v):
                for x in yol:
                    v = v[x]
                v[son] = deger
            return f
        for ad, boz in {
            "gerçek veri etiketi": ata("kaynak", "saha"), "şema": ata("sema", "rams-2"), "fazla alan": ata("not", 1),
            "eksik alan": lambda v: v.pop("tohum"), "olmayan tarih": ata("baslangic", "2027-02-30"), "kısa tarih": ata("baslangic", "20270104"),
            "az tekrar": ata("tekrar", 49), "ondalık tekrar": ata("tekrar", 800.0), "mantıksal gün": ata("gun", True),
            "tarama tekrarı fazla": ata("tarama_tekrar", 801), "tek politika": lambda v: v["politikalar"].pop(),
            "aynı politika": ata("politikalar", 1, "degisim", []), "yinelenen politika": ata("alternatifler", 0, "id", "plan"),
            "politikada bilinmeyen değişim": ata("politikalar", 1, "degisim", [dict(tur="sil", hat="T1")]),
            "süre sırası": ata("sure_yuzde", "torna", [100, 90, 120]), "eksik işlem": lambda v: v["sure_yuzde"].pop("torna"),
            "negatif süre": ata("sure_yuzde", "torna", [-5, 90, 120]), "grupsuz lokomotif": lambda v: v["gruplar"][0]["lok"].pop(),
            "iki grupta": lambda v: v["gruplar"][1]["lok"].append("L1"), "aynı üye iki kez": ata("gruplar", 2, "lok", ["L5", "L5"]),
            "negatif hız": ata("gruplar", 0, "ariza_10000_saat", -1), "ondalık hız": ata("gruplar", 0, "ariza_10000_saat", 40.5),
            "tanımsız üye": ata("gruplar", 2, "lok", ["L9"]), "grup üyesi liste": ata("gruplar", 2, "lok", [["L5"]]),
            "yüzde toplamı": ata("onarim", "saat_yuzde", [[4, 40], [10, 35]]), "onarım sırası": ata("onarim", "saat_yuzde", [[10, 50], [4, 50]]),
            "onarım ufuk dışı": ata("onarim", "vardiya", ["05:00", "22:00"]), "tanımsız devreden": ata("baslangic_onarim", 0, "lok", "L9"),
            "iki kez devreden": lambda v: v["baslangic_onarim"].append(dict(lok="L3", saat=1)), "takvim dışı gün": ata("takvim", 0, "gunler", [31]),
            "yinelenen gün": ata("takvim", 0, "gunler", [9, 9]), "takvimde tanımsız kaynak": ata("takvim", 0, "kim", "E3"),
            "takvim türü": ata("takvim", 0, "tur", "grev"), "takvim türü liste": ata("takvim", 0, "tur", ["x"]),
            "binde": ata("gunluk_olay", 0, "binde", 1001), "günlük planlı bakım": ata("gunluk_olay", 0, "tur", "planli_bakim"),
            "tarama tabansız": ata("taramalar", 1, "degerler", [-30, -20]), "tarama türü": ata("taramalar", 0, "tur", "hepsi"),
            "tarama gelişi ufuk dışı": ata("taramalar", 1, "degerler", [-240, 0]) if ORNEK["gunluk_plan"]["lokomotifler"][5]["gelis"] < "10:00"
            else ata("taramalar", 1, "degerler", [0, 241]), "tarama yinelenen": lambda v: v["taramalar"].append(copy.deepcopy(v["taramalar"][2])),
            "tarama değeri metin": ata("taramalar", 2, "degerler", [100, "120"]), "kapat değeri": ata("taramalar", 0, "degerler", ["yok", "hava"]),
            "asgari fark": ata("karar", "asgari_gun", 31), "uzun ad": ata("politikalar", 0, "ad", "x" * 61), "satır sonu": ata("politikalar", 0, "kisa", "a\nb"),
            "bozuk günlük plan": ata("gunluk_plan", "gecis", -1), "kesitte olmayan grup": ata("gecmis", "birimler", 0, "grup", "baska"),
            "kök liste": None,
        }.items():
            v = [] if boz is None else copy.deepcopy(ORNEK)
            if boz:
                boz(v)
            with self.subTest(ad=ad), self.assertRaises(ValueError):
                rams.model(v)

    def test_hesap_siniri_kosudan_once(self):
        v = copy.deepcopy(ORNEK) | dict(tekrar=5000, tarama_tekrar=1000)
        with self.assertRaisesRegex(ValueError, "Hesap sınırı"):
            rams.model(v)
        rams.model(ORNEK)


if __name__ == "__main__":
    unittest.main()

"""Rota motorunun elle sayılmış, bağımsız dakika sayımlı ve bozulmuş girdili kontrolleri."""
import copy
from itertools import permutations, product
import json
from pathlib import Path
import random
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import rota

HAM = json.loads((ROOT / "examples" / "rota.json").read_text(encoding="utf-8"))


# --- Motorun hiçbir yardımcısını çağırmayan ayrı hesap -----------------------

def dk(s):
    h, m = s.split(":")
    return 60 * int(h) + int(m)


def ayri_model(ham, degisimler):
    """Ham JSON'dan dakika kümeleri. Kapanma, açık dakikalardan silinir."""
    hat = {h["id"]: [h["islem"], set(range(dk(h["acik"][0]), dk(h["acik"][1])))] for h in ham["hatlar"]}
    ekip = {e["id"]: [set(e["yetki"]), set(range(*map(dk, e["vardiya"])))] for e in ham["ekipler"]}
    yasak, one = set(), []
    for d in degisimler:
        if d["tur"] == "kapat":
            hat[d["hat"]][1] -= set(range(dk(d["bas"]), dk(d["son"])))
        elif d["tur"] == "vardiya":
            ekip[d["ekip"]][1] = set(range(dk(d["bas"]), dk(d["son"])))
        elif d["tur"] == "yetki":
            ekip[d["ekip"]][0].add(d["islem"])
        elif d["tur"] == "ekip_ekle":
            e = d["ekip"]
            ekip[e["id"]] = [set(e["yetki"]), set(range(*map(dk, e["vardiya"])))]
        elif d["tur"] == "goreve_verme":
            yasak.add(d["lokomotif"])
        else:
            one = [d["lokomotif"]] + [x for x in one if x != d["lokomotif"]]
    return hat, ekip, yasak, one


def ayri_sira(ham, one):
    def deger(lok):
        kalkis = [dk(g["kalkis"]) for g in ham["gorevler"] if g["plan"] == lok["id"]]
        return (min(kalkis) if kalkis else 99999, int(lok["id"][1:]))
    return one + [x["id"] for x in sorted(ham["lokomotifler"], key=deger) if x["id"] not in one]


def ayri_cizelge(ham, hat, ekip, sira):
    """Her dakikada bütün lokomotifleri öncelik sırasıyla dene."""
    rota_ = {x["id"]: x["rota"] for x in ham["lokomotifler"]}
    hazir = {x["id"]: dk(x["gelis"]) for x in ham["lokomotifler"]}
    adim = {k: 0 for k in sira}
    mesgul, kayit = {}, {}
    for t in range(*map(dk, ham["ufuk"])):
        for k in sira:
            if adim[k] >= len(rota_[k]) or hazir[k] > t:
                continue
            islem, sure = rota_[k][adim[k]]
            dakikalar = set(range(t, t + sure))
            h = [x for x, (i, acik) in hat.items() if i == islem and dakikalar <= acik and mesgul.get(x, 0) <= t]
            e = [x for x, (y, v) in ekip.items() if islem in y and dakikalar <= v and mesgul.get(x, 0) <= t]
            if h and e:
                h = min(h, key=lambda x: int(x[1:]))
                e = min(e, key=lambda x: (len(ekip[x][0]), int(x[1:])))
                mesgul[h] = mesgul[e] = t + sure
                kayit[k, adim[k]] = (t, t + sure, h, e)
                adim[k] += 1
                hazir[k] = t + sure + ham["gecis"]
    son = {}
    for k in sira:
        n = len(rota_[k])
        son[k] = dk(next(x["gelis"] for x in ham["lokomotifler"] if x["id"] == k)) if not n else (
            kayit[k, n - 1][1] if adim[k] == n else None)
    return kayit, son


def ayri_tahsis(ham, son, yasak, koru=True):
    """Görev başına bütün lokomotifleri dene. En çok karşılanan görev sayısı ve en iyi vektörler."""
    ozellik = {x["id"]: set(x["ozellik"]) for x in ham["lokomotifler"]}
    gorev = sorted(ham["gorevler"], key=lambda g: (dk(g["kalkis"]), int(g["id"][1:])))
    basla = [dk(g["kalkis"]) - g["hazirlik"] for g in gorev]

    def olur(i, k):
        return (k not in yasak and set(gorev[i]["gerek"]) <= ozellik[k]
                and son[k] is not None and son[k] <= basla[i])

    secenek = [[g["plan"]] if koru and olur(i, g["plan"]) else
               [None] + [k for k in ozellik if olur(i, k)] for i, g in enumerate(gorev)]
    en_iyi, vektor = -1, None
    for aday in product(*secenek):
        if any(aday[i] and aday[i] == aday[j] and basla[i] < dk(gorev[j]["donus"]) and basla[j] < dk(gorev[i]["donus"])
               for i in range(len(gorev)) for j in range(i)):
            continue
        olcu = (sum(x is not None for x in aday), [x is not None for x in aday])
        if vektor is None or olcu > (en_iyi, vektor):
            en_iyi, vektor = olcu
    return [g["id"] for g, v in zip(gorev, vektor) if not v]


def degisimler(ham, secim):
    return [d for e, i in zip(ham["eksenler"], secim) for d in e["secenekler"][i]["degisim"]]


def kos(ham, degisim=()):
    temel, _, _ = rota.model(ham)
    m = rota.uygula(temel, degisim)
    return m, rota.kos(m)


def durumlar(r):
    return {g["id"]: (g["durum"], g["lok"]) for g in r["gorevler"]}


def rastgele(tohum):
    """Şemaya uyan küçük gün. İkinci eksen sıra, birinci eksen kapanmadır."""
    z = random.Random(tohum)
    s = lambda n: f"{n // 60:02d}:{n % 60:02d}"
    ops, oz = ["a", "b", "c"], ["x", "y"]

    def pencere(alt=30):
        a = z.randrange(360, 660, 5)
        return [s(a), s(min(720, a + z.randrange(alt, 300, 5)))]

    hat = [dict(id=f"H{i}", ad="Hat", islem=z.choice(ops), acik=pencere(90)) for i in range(1, z.randint(3, 5))]
    ekip = [dict(id=f"E{i}", ad="Ekip", yetki=z.sample(ops, z.randint(0, 3)), vardiya=pencere(60))
            for i in range(1, z.randint(3, 6))]
    lok = [dict(id=f"L{i}", ad="Lok", ozellik=z.sample(oz, z.randint(0, 2)), gelis=s(z.randrange(360, 480, 5)),
                rota=[[z.choice(ops), z.randrange(5, 60, 5)] for _ in range(z.randint(0, 3))])
           for i in range(1, z.randint(4, 6))]
    gorev, dolu = [], set()
    for i in range(1, z.randint(3, 6)):
        k = z.choice([x for x in lok if x["id"] not in dolu] or lok)
        if k["id"] in dolu:
            break
        dolu.add(k["id"])
        a = z.randrange(420, 690, 5)
        gorev.append(dict(id=f"G{i}", ad="Görev", kalkis=s(a), donus=s(min(720, a + z.randrange(20, 200, 5))),
                          hazirlik=z.choice([0, 5, 15]), gerek=z.sample(k["ozellik"], z.randint(0, len(k["ozellik"]))),
                          plan=k["id"]))
    return dict(sema="rota-1", kaynak="sentetik", birim="dk", ufuk=["06:00", "12:00"], gecis=z.choice([0, 5]),
                islemler=dict(a="A", b="B", c="C"), ozellikler=dict(x="X", y="Y"), hatlar=hat, ekipler=ekip,
                lokomotifler=lok, gorevler=gorev, eksenler=[
                    dict(id="hat", ad="Hat", rol="kosul", secenekler=[
                        dict(id="acik", ad="Açık", degisim=[]),
                        dict(id="kapali", ad="Kapalı", degisim=[dict(tur="kapat", hat="H1", bas="07:00", son="09:00")])]),
                    dict(id="sira", ad="Sıra", rol="mudahale", secenekler=[
                        dict(id="plan", ad="Plan", degisim=[]),
                        dict(id="one", ad="Öne", degisim=[dict(tur="one_al", lokomotif=lok[-1]["id"])])])],
                tarama=dict(ekip="E1", alt=0, ust=0))


def sade_gun(hatlar, ekipler, loklar, mudahale=None):
    """Her lokomotifin yalnız kendisinin yapabildiği tek görevi olan geçerli gün. Yedek etkisi yoktur.

    hatlar: kimlik -> (işlem, açılış, kapanış). ekipler: kimlik -> (yetki, başlangıç, bitiş).
    loklar: kimlik -> (geliş, rota, ihtiyaç saati). Öncelik ihtiyaç saatinden gelir.
    """
    mudahale = mudahale or [[dict(tur="one_al", lokomotif=list(loklar)[-1])]]
    return dict(
        sema="rota-1", kaynak="sentetik", birim="dk", ufuk=["06:00", "22:00"], gecis=5,
        islemler=dict(yikama="Yıkama", torna="Torna"), ozellikler={"o" + k[1:]: "Yalnız " + k for k in loklar},
        hatlar=[dict(id=k, ad="Hat", islem=i, acik=[a, b]) for k, (i, a, b) in hatlar.items()],
        ekipler=[dict(id=k, ad="Ekip", yetki=[i], vardiya=[a, b]) for k, (i, a, b) in ekipler.items()],
        lokomotifler=[dict(id=k, ad="Lok", ozellik=["o" + k[1:]], gelis=a, rota=[list(x) for x in r])
                      for k, (a, r, _) in loklar.items()],
        gorevler=[dict(id="G" + k[1:], ad="Görev", kalkis=t, donus="22:00", hazirlik=0, gerek=["o" + k[1:]], plan=k)
                  for k, (_, _, t) in loklar.items()],
        eksenler=[
            dict(id="hat", ad="Hat", rol="kosul", secenekler=[
                dict(id="acik", ad="Açık", degisim=[]),
                dict(id="son", ad="Son dakika kapalı", degisim=[
                    dict(tur="kapat", hat=next(iter(hatlar)), bas="21:59", son="22:00")])]),
            dict(id="is", ad="Müdahale", rol="mudahale", secenekler=[dict(id="yok", ad="Yok", degisim=[])] + [
                dict(id=f"m{i}", ad=f"Seçenek {i}", degisim=d) for i, d in enumerate(mudahale, 1)])],
        tarama=dict(ekip=next(iter(ekipler)), alt=0, ust=0))


ACIK = dict(Y1=("yikama", "06:00", "22:00"), T1=("torna", "06:00", "22:00"))
TAM = dict(E1=("yikama", "06:00", "22:00"), E3=("torna", "06:00", "22:00"))
YT = (("yikama", 30), ("torna", 30))
# Her gün L1'in gecikmesini sınar. Son iki alan bağımsız karşı olgudur: hangi rakibin işi silinirse L1 yetişir?
SIRA_VAKALARI = dict(
    # Asıl gecikme L2'den. L3, görev zaten kaçtıktan sonra daha uzun bekletir.
    ihtiyactan_sonraki_bekleme=(sade_gun(ACIK, TAM, dict(
        L1=("08:00", YT, "09:10"), L2=("08:00", (("yikama", 40),), "09:00"), L3=("09:14", (("torna", 120),), "12:00"))),
        ("yikama", 480, 520, "L2", 545), "L2", "L3"),
    # Beş dakikalık pay L2'de biter. L3'ün 59 dakikası ihtiyaçtan önce başlar, yine de sonucu değiştirmez.
    pay_bittikten_sonraki_bekleme=(sade_gun(ACIK, TAM, dict(
        L1=("08:00", YT, "09:10"), L2=("08:00", (("yikama", 10),), "09:00"), L3=("08:44", (("torna", 60),), "12:00"))),
        ("yikama", 480, 490, "L2", 545), "L2", "L3"),
    # L2'nin 60 dakikası nasılsa beklenecek torna vardiyasında erir. L3'ün 20 dakikası görevi kaçırtır.
    vardiyada_eriyen_bekleme=(sade_gun(ACIK, dict(TAM, E3=("torna", "10:00", "18:00")), dict(
        L1=("08:00", YT, "10:40"), L2=("08:00", (("yikama", 60),), "09:00"), L3=("08:00", (("torna", 20),), "10:20"))),
        ("torna", 600, 620, "L3", 630), "L3", "L2"),
    # İki bekleme de payı yer. Yalnız L3 tek başına yeterlidir.
    pay_iki_beklemede_biter=(sade_gun(ACIK, TAM, dict(
        L1=("08:00", YT, "09:40"), L2=("08:00", (("yikama", 20),), "09:00"), L3=("08:34", (("torna", 100),), "12:00"))),
        ("torna", 535, 614, "L3", 545), "L3", "L2"),
)
# Kısıt vakaları: gün, beklenen (kod, işlem, başlangıç, bitiş), kurtaran düzeltme, kurtarmayan düzeltme.
KISIT_VAKALARI = dict(
    kisa_vardiya=(sade_gun(ACIK, dict(E3=("torna", "06:10", "07:00")), dict(L1=("06:00", (("torna", 90),), "10:00"))),
        ("vardiya_yetmez", "torna", 370, 420), dict(ekip=("E3", "06:10", "07:40")), dict(ekip=("E3", "06:00", "07:00"))),
    kisa_acik_hat=(sade_gun(dict(T1=("torna", "06:10", "07:00")), TAM, dict(L1=("06:00", (("torna", 90),), "10:00"))),
        ("hat_yetmez", "torna", 370, 420), dict(hat=("T1", "06:10", "07:40")), dict(hat=("T1", "06:00", "07:00"))),
    # Y1 120 dakika bekletir ama torna ekibi zaten 10:00'da gelir.
    sonraki_vardiyada_eriyen_kapanma=(sade_gun(
        dict(ACIK, Y1=("yikama", "08:00", "22:00")), dict(TAM, E3=("torna", "10:00", "18:00")),
        dict(L1=("06:00", YT, "10:00"))),
        ("vardiya_disi", "torna", 515, 600), dict(ekip=("E3", "08:30", "16:30")), dict(hat=("Y1", "06:00", "22:00"))),
    # İki kısa vardiyadan işe daha çok yaklaşan yazılır.
    iki_kisa_vardiya=(sade_gun(ACIK, dict(E3=("torna", "06:10", "06:40"), E4=("torna", "07:00", "08:20")),
                               dict(L1=("06:00", (("torna", 90),), "10:00"))),
        ("vardiya_yetmez", "torna", 420, 500), dict(ekip=("E4", "07:00", "08:30")), dict(ekip=("E3", "06:00", "06:40"))),
    # Hiçbir kısıt olmasa da 07:30'da hazır olur.
    rota_zaten_sigmaz=(sade_gun(ACIK, dict(E3=("torna", "06:10", "18:00")), dict(L1=("06:00", (("torna", 90),), "07:20"))),
        ("rota_suresi", None, None, None), None, dict(ekip=("E3", "06:00", "18:00"))),
)
# L3 öndeyken (L3, L1, L2) sırasında G2 aksar. (L1, L3, L2) de kurtarmaz, yalnız (L1, L2, L3) ve (L2, L1, L3) kurtarır.
ONE_VAKASI = sade_gun(dict(T1=ACIK["T1"]), dict(E3=TAM["E3"]), dict(
    L1=("08:00", (("torna", 30),), "09:00"), L2=("08:00", (("torna", 30),), "09:00"), L3=("08:00", (("torna", 30),), "09:30")))
# Üç yol da aksamayı sıfırlar: iki değişiklikli seçenek, tek değişiklikli seçenek.
SAYIM_VAKASI = sade_gun(dict(T1=ACIK["T1"]), dict(E3=("torna", "06:10", "07:00")), dict(L1=("06:00", (("torna", 90),), "10:00")), [
    [dict(tur="vardiya", ekip="E3", bas="06:00", son="08:00"), dict(tur="one_al", lokomotif="L1")],
    [dict(tur="vardiya", ekip="E3", bas="06:00", son="08:00")]])


def ayri_bitis(ham, hat, ekip, k, no=0, t=None):
    """Motordan ayrı: k yalnızken, no adımı t dakikasında hazırsa rota ne zaman biter? Bitmezse sonsuz."""
    x = next(x for x in ham["lokomotifler"] if x["id"] == k)
    x = dict(x, rota=x["rota"][no:], gelis=x["gelis"] if t is None else f"{t // 60:02d}:{t % 60:02d}")
    son = ayri_cizelge(dict(ham, lokomotifler=[x]), hat, ekip, [k])[1][k]
    return float("inf") if son is None else son


class OrnekGun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.once = copy.deepcopy(HAM)
        cls.d = rota.deney(HAM)
        cls.s = cls.d["sonuclar"]

    def test_elle_sayilan_baslangic(self):
        r = self.s["0-0-0-0"]
        beklenen = {  # lokomotif, işlem: başlangıç, bitiş, hat, ekip
            ("L1", "torna"): ("08:00", "09:30", "T1", "E3"), ("L1", "bakim"): ("10:05", "10:25", "H1", "E2"),
            ("L2", "yikama"): ("06:00", "06:30", "Y1", "E1"), ("L2", "torna"): ("09:30", "11:30", "T1", "E3"),
            ("L2", "bakim"): ("11:35", "12:05", "H1", "E2"), ("L3", "bakim"): ("06:30", "08:00", "H1", "E2"),
            ("L3", "yikama"): ("08:05", "08:35", "Y1", "E1"), ("L4", "yikama"): ("08:35", "09:15", "Y1", "E1"),
            ("L4", "bakim"): ("09:20", "10:05", "H1", "E2"), ("L5", "yikama"): ("06:30", "07:10", "Y1", "E1"),
        }
        gercek = {(s["lok"], s["islem"]): (rota.saat(s["bas"]), rota.saat(s["bit"]), s["hat"], s["ekip"])
                  for s in r["adimlar"] if s["bas"] is not None}
        self.assertEqual(gercek, beklenen)
        self.assertEqual(durumlar(r), {"G1": ("yedek", "L5"), "G2": ("plan", "L3"), "G3": ("plan", "L2"),
                                       "G4": ("plan", "L4"), "G5": ("acik", None)})
        g5 = r["gorevler"][4]
        self.assertEqual((g5["neden"]["kod"], g5["neden"]["tur"], g5["neden"]["bas"], g5["neden"]["bit"]),
                         ("vardiya_yetmez", "kisit", 880, 960))
        self.assertIn("80 dk vardiya kaldı. 10 dk eksik", g5["metin"])
        self.assertEqual({a["lok"]: a["kod"] for a in g5["adaylar"]},
                         dict(L1="uygun_degil", L2="uygun_degil", L3="tahsisli", L4="uygun_degil",
                              L5="tahsisli", L6="hazir_degil"))
        self.assertEqual(r["gorevler"][0]["neden"]["kod"], "vardiya_disi")

    def test_mudahaleler_ve_kosullar(self):
        for kod, aksayan in {
            "0-0-0-0": "G5", "0-1-0-0": "", "0-2-0-0": "G3", "0-3-0-0": "", "0-4-0-0": "", "0-0-1-0": "G1 G5",
            "1-0-0-0": "G3 G5", "1-0-0-1": "G5", "1-1-0-0": "G3", "1-1-0-1": "", "2-0-0-0": "G3 G5",
            "2-4-0-0": "G3 G5", "2-3-0-1": "G3 G5", "2-0-1-0": "G1 G3 G5", "0-1-1-0": "G1",
        }.items():
            with self.subTest(kod=kod):
                self.assertEqual(self.s[kod]["aksayan"], aksayan.split())
        # 30 dakikalık kaydırma G5'i kurtarırken G3'ün payını 40 dakikadan 10 dakikaya indirir.
        self.assertEqual([self.s[kod]["gorevler"][2]["pay"] for kod in ("0-0-0-0", "0-1-0-0")], [40, 10])
        self.assertEqual(self.s["0-1-0-0"]["gorevler"][0]["lok"], "L5")
        self.assertEqual(len(self.s), 60)
        self.assertEqual(HAM, self.once)

    def test_kapanan_tornada_ilgisiz_isler_ayni(self):
        def adimlar(kod, islem):
            return [(s["lok"], s["bas"], s["bit"], s["hat"], s["ekip"]) for s in self.s[kod]["adimlar"] if s["islem"] == islem]
        temel = adimlar("0-0-0-0", "yikama")
        self.assertEqual(len(temel), 4)
        for kod in self.s:
            self.assertEqual(adimlar(kod, "yikama"), temel)
        kapali = self.s["2-0-0-0"]
        self.assertTrue(all(s[1] is None for s in adimlar("2-0-0-0", "torna")))
        self.assertEqual(kapali["islemler"]["yikama"], dict(toplam=4, biten=4, ayni=4))
        self.assertEqual(kapali["islemler"]["torna"], dict(toplam=3, biten=0, ayni=0))
        # Tornaya girmeyen üç lokomotif, kapanmada da aynı dakikada hazır.
        for k in ("L3", "L4", "L5"):
            self.assertEqual(kapali["hazir"][k], self.s["0-0-0-0"]["hazir"][k])

    def test_yedegin_etkisi_tek_basina(self):
        for on in ("0-0", "1-1", "2-0"):
            var, yok = self.s[on + "-0-0"], self.s[on + "-1-0"]
            self.assertEqual(var["adimlar"], yok["adimlar"])
            self.assertEqual(set(yok["aksayan"]) - set(var["aksayan"]), {"G1"})
            self.assertEqual(yok["gorevler"][0]["adaylar"][4]["kod"], "goreve_verilmez")

    def test_kaydirma_sinirlari_dogrudan_kosuyla(self):
        r = self.s["0-0-0-0"]["kaydirma"]
        self.assertEqual(r["simdi"], 0)
        self.assertEqual([(p["alt"], p["ust"], p["aksayan"], p["yedek"]) for p in r["parcalar"]], [
            (-60, -40, [], [["G5", "L5"]]), (-39, 9, ["G5"], [["G1", "L5"]]),
            (10, 40, [], [["G1", "L5"]]), (41, 120, ["G3"], [["G1", "L5"]])])
        for x, aksayan in ((-40, []), (-39, ["G5"]), (9, ["G5"]), (10, []), (40, []), (41, ["G3"])):
            _, sonuc = kos(HAM, [dict(tur="vardiya", ekip="E3", bas=rota.saat(480 + x), son=rota.saat(960 + x))])
            self.assertEqual([g["id"] for g in sonuc["gorevler"] if g["durum"] == "acik"], aksayan)

    def test_butun_senaryolar_ayri_hesapla_ayni(self):
        for kod, r in self.s.items():
            secim = list(map(int, kod.split("-")))
            hat, ekip, yasak, one = ayri_model(HAM, degisimler(HAM, secim))
            sira = ayri_sira(HAM, one)
            kayit, son = ayri_cizelge(HAM, hat, ekip, sira)
            with self.subTest(kod=kod):
                self.assertEqual(r["sira"], sira)
                self.assertEqual({(s["lok"], s["no"]): (s["bas"], s["bit"], s["hat"], s["ekip"])
                                  for s in r["adimlar"] if s["bas"] is not None}, kayit)
                self.assertEqual(r["hazir"], son)
                self.assertEqual(r["aksayan"], ayri_tahsis(HAM, son, yasak))
                self.assertEqual(r["serbest_tahsis"], len(ayri_tahsis(HAM, son, yasak, koru=False)))

    def test_sira_taramasi_ve_alt_sinir(self):
        for kod in ("0-0-0-0", "0-2-0-0", "1-0-0-0", "2-0-1-0"):
            hat, ekip, yasak, _ = ayri_model(HAM, degisimler(HAM, list(map(int, kod.split("-")))))
            aksama = [len(ayri_tahsis(HAM, ayri_cizelge(HAM, hat, ekip, s)[1], yasak))
                      for s in permutations([f"L{i}" for i in range(1, 7)])] if kod == "1-0-0-0" else None
            s = self.s[kod]["sira_denemesi"]
            self.assertEqual(s["denenen"], 720)
            self.assertLessEqual(self.s[kod]["alt_sinir"], s["en_az"])
            if aksama:
                self.assertEqual((s["en_az"], s["en_cok"]), (min(aksama), max(aksama)))
                self.assertEqual(s["one_al"], ["L2"])
        # Örnekte alt sınır her senaryoda bir sırayla yakalanır.
        self.assertTrue(all(r["alt_sinir"] == r["sira_denemesi"]["en_az"] for r in self.s.values()))

    def test_karsilastirma_kurali(self):
        k = {x["kosul"]: x for x in self.d["karsilastirma"]}
        self.assertEqual(len(k), 6)
        self.assertEqual([s["kod"] for s in k["0-0-0-0"]["secenekler"]], ["0-1-0-0", "0-3-0-0", "0-4-0-0"])
        self.assertEqual([s["yeni_ekip"] for s in k["0-0-0-0"]["secenekler"]], [False, False, True])
        self.assertEqual((k["1-0-0-0"]["en_az"], k["1-0-0-0"]["degisiklik"]), (0, 2))
        self.assertEqual((k["2-0-0-0"]["en_az"], k["2-0-0-0"]["degisiklik"]), (2, 0))

    def test_olay_sirasi(self):
        for r in self.s.values():
            self.assertEqual([o[0] for o in r["olaylar"]], sorted(o[0] for o in r["olaylar"]))
        o = self.s["0-0-0-0"]["olaylar"]
        ayni = [x[1:3] for x in o if x[0] == 570]
        self.assertEqual(ayni, [["bitti", "L1"], ["basladi", "L2"]])
        self.assertLess(o.index([480, "vardiya_basladi", "E3"]), o.index([480, "basladi", "L1", "torna", "T1", "E3"]))


class RastgeleGunler(unittest.TestCase):
    def test_yuz_elli_gun_ayri_hesapla_ayni(self):
        gorulen = set()
        for tohum in range(150):
            ham = rastgele(tohum)
            for secim in product((0, 1), repeat=2):
                degisim = degisimler(ham, secim)
                m, r = kos(ham, degisim)
                hat, ekip, yasak, one = ayri_model(ham, degisim)
                kayit, son = ayri_cizelge(ham, hat, ekip, ayri_sira(ham, one))
                with self.subTest(tohum=tohum, secim=secim):
                    self.assertEqual(rota.denetle(m, r), [])
                    self.assertEqual({(s["lok"], s["no"]): (s["bas"], s["bit"], s["hat"], s["ekip"])
                                      for s in r["adimlar"] if s["bas"] is not None}, kayit)
                    self.assertEqual([g["id"] for g in r["gorevler"] if g["durum"] == "acik"],
                                     ayri_tahsis(ham, son, yasak))
                    for s in r["adimlar"]:  # Bekleme parçaları boşluk bırakmadan toplamı verir.
                        if s["hazir"] is not None:
                            bit = 720 if s["bas"] is None else s["bas"]
                            self.assertEqual(sum(b[1] - b[0] for b in s["bekleme"]), max(0, bit - s["hazir"]))
                            gorulen.update(b[2] for b in s["bekleme"])
                    gorulen.update(g["durum"] for g in r["gorevler"])
        self.assertEqual(gorulen, {"hat_kapali", "hat_yetmez", "yetki_yok", "vardiya_disi", "vardiya_yetmez",
                                   "dolu", "plan", "yedek", "acik"})

    def test_alt_sinir_hicbir_sirada_asilmaz(self):
        for tohum in range(40):
            ham = rastgele(1000 + tohum)
            hat, ekip, yasak, _ = ayri_model(ham, [])
            m, _ = kos(ham)
            alt = rota.alt_sinir(m)
            for s in permutations([x["id"] for x in ham["lokomotifler"]]):
                son = ayri_cizelge(ham, hat, ekip, list(s))[1]
                self.assertLessEqual(alt, len(ayri_tahsis(ham, son, yasak, koru=False)))


class Nedenler(unittest.TestCase):
    """Yazılan neden kalkınca sonuç değişmeli. Değiştirmeyen engel neden diye yazılmamalı."""

    def g1(self, ham):
        return next(g for g in kos(ham)[1]["gorevler"] if g["id"] == "G1")

    def test_sira_nedeni_gorevi_kaciran_bekleme(self):
        for ad, (ham, (islem, bas, bit, onunde, yalniz), kurtaran, kurtarmayan) in SIRA_VAKALARI.items():
            with self.subTest(ad=ad):
                g = self.g1(ham)
                n = g["neden"]
                self.assertEqual((g["durum"], n["tur"], n["islem"], n["bas"], n["bit"], n["tek_basina"]),
                                 ("acik", "sira", islem, bas, bit, yalniz))
                self.assertIn(f"{bit - bas} dk sıra bekledi, önünde {onunde} vardı", g["metin"])
                self.assertEqual(onunde, kurtaran)
                for k, durum in ((kurtaran, "plan"), (kurtarmayan, "acik")):  # Rakibin işini sil, günü yeniden kur.
                    bos = copy.deepcopy(ham)
                    next(x for x in bos["lokomotifler"] if x["id"] == k)["rota"] = []
                    self.assertEqual(self.g1(bos)["durum"], durum, k)

    def test_kisit_nedeni_duzeltilince_yetisir(self):
        for ad, (ham, beklenen, kurtaran, kurtarmayan) in KISIT_VAKALARI.items():
            with self.subTest(ad=ad):
                n = self.g1(ham)["neden"]
                self.assertEqual((n["kod"], n.get("islem"), n.get("bas"), n.get("bit")), beklenen)
                self.assertEqual(n["tur"], "kisit")
                for duzelt, durum in ((kurtaran, "plan"), (kurtarmayan, "acik")):
                    if duzelt:
                        yeni = copy.deepcopy(ham)
                        for tablo, alan in (("hat", "acik"), ("ekip", "vardiya")):
                            if tablo in duzelt:
                                kim, a, b = duzelt[tablo]
                                next(x for x in yeni[tablo + ("lar" if tablo == "hat" else "ler")] if x["id"] == kim)[alan] = [a, b]
                        self.assertEqual(self.g1(yeni)["durum"], durum, duzelt)

    def test_kisa_vardiya_metni_iki_engeli_de_yazar(self):
        metin = self.g1(KISIT_VAKALARI["kisa_vardiya"][0])["metin"]
        self.assertIn("yetkili ekip E3 için 50 dk vardiya kaldı. 40 dk eksik.", metin)
        self.assertIn("E3 07:00–10:00 arasında vardiyada değil.", metin)
        metin = self.g1(KISIT_VAKALARI["kisa_acik_hat"][0])["metin"]
        self.assertIn("açık kaldığı süre 90 dk işe yetmiyor.", metin)
        self.assertIn("Hat 07:00–10:00 arasında kapalı.", metin)

    def test_rastgele_gunlerde_neden_ayri_hesapla_dogru(self):
        sayac = dict.fromkeys(("sira", "kisit", "rota_suresi", "kurtaran"), 0)
        for tohum in range(400):
            ham = rastgele(5000 + tohum)
            _, r = kos(ham)
            hat, ekip, _, _ = ayri_model(ham, [])
            butun = set(range(*map(dk, ham["ufuk"])))
            for g in r["gorevler"]:
                if g["durum"] == "plan":
                    continue
                k, son, n = g["plan"], g["ihtiyac"], g["neden"]
                bit = lambda no=0, t=None, h=hat, e=ekip: ayri_bitis(ham, h, e, k, no, t)
                with self.subTest(tohum=tohum, gorev=g["id"]):
                    self.assertEqual(n["tek_basina"], None if bit() == float("inf") else bit())
                    if n["tur"] == "sira":
                        sayac["sira"] += 1
                        self.assertLessEqual(bit(), son)
                        itme, toplam = {}, 0
                        for s in r["adimlar"]:
                            for a, b, kod, _ in s["bekleme"] if s["lok"] == k else ():
                                once, sonra = bit(s["no"], a), bit(s["no"], b)
                                toplam += sonra - once if once < float("inf") else 0
                                if kod != "dolu":  # Sıra dışındaki engel yalnızken de beklenirdi.
                                    self.assertEqual(once, sonra)
                                elif once <= son:
                                    itme[s["islem"], a, b] = sonra - once
                        # Sıra beklemelerinin itmesi, gecikmenin tamamını eksiksiz açıklar.
                        self.assertEqual(toplam, (float("inf") if r["hazir"][k] is None else r["hazir"][k]) - bit())
                        self.assertGreater(itme[n["islem"], n["bas"], n["bit"]], 0)
                        self.assertEqual(itme[n["islem"], n["bas"], n["bit"]], max(itme.values()))
                        continue
                    self.assertGreater(bit(), son)
                    lok = next(x for x in ham["lokomotifler"] if x["id"] == k)
                    sureler = [x[1] for x in lok["rota"]]
                    en_kisa = dk(lok["gelis"]) + sum(sureler) + ham["gecis"] * max(0, len(sureler) - 1)
                    self.assertEqual(n["kod"] == "rota_suresi", en_kisa > son)
                    if n["kod"] == "rota_suresi":
                        sayac["rota_suresi"] += 1
                        continue
                    sayac["kisit"] += 1
                    # Bir işlemin hat veya ekip engelini kaldır. Herhangi biri kurtarıyorsa yazılan da kurtarmalı.
                    onsuz = {(i, tur): bit(h={**hat, "H100": [i, butun]} if tur == "hat" else hat,
                                           e={**ekip, "E100": [{i}, butun]} if tur == "ekip" else ekip)
                             for i in ham["islemler"] for tur in ("hat", "ekip")}
                    yazilan = onsuz[n["islem"], "hat" if n["kod"].startswith("hat") else "ekip"]
                    if min(onsuz.values()) <= son:
                        sayac["kurtaran"] += 1
                        self.assertLessEqual(yazilan, son)
        self.assertTrue(all(v >= 20 for v in sayac.values()), sayac)


class OneAlmaVeSayim(unittest.TestCase):
    def test_one_al_onerisi_secili_siradan_denenir(self):
        r = rota.deney(ONE_VAKASI)["sonuclar"]["0-1"]
        self.assertEqual((r["sira"], r["aksayan"]), (["L3", "L1", "L2"], ["G2"]))
        self.assertEqual((r["sira_denemesi"]["denenen"], r["sira_denemesi"]["en_az"], r["sira_denemesi"]["one_al"]), (6, 0, []))
        temel = rota.deney(ONE_VAKASI)["sonuclar"]["0-0"]["sira_denemesi"]
        self.assertEqual((temel["en_az"], temel["one_al"]), (0, ["L1", "L2"]))

    def test_one_al_onerisi_uygulaninca_en_aza_iner(self):
        etkin = 0
        for tohum in range(60):
            ham = rastgele(7000 + tohum)
            hat, ekip, yasak, _ = ayri_model(ham, [])
            loklar = [x["id"] for x in ham["lokomotifler"]]
            say = lambda one: len(ayri_tahsis(ham, ayri_cizelge(ham, hat, ekip, ayri_sira(ham, one))[1], yasak))
            for one in ([], *([k] for k in loklar), loklar[:1:-1]):
                m, _ = kos(ham, [dict(tur="one_al", lokomotif=k) for k in reversed(one)])
                self.assertEqual(list(m["one"]), one)
                s = rota.sira_taramasi(m, rota.Bellek())
                beklenen = {k for k in loklar if say([k] + [x for x in one if x != k]) == s["en_az"]}
                with self.subTest(tohum=tohum, one=one):
                    self.assertEqual(set(s["one_al"]), beklenen)
                etkin += bool(one) and s["en_az"] < say(one)
        self.assertGreaterEqual(etkin, 10)

    def test_bir_secenekteki_butun_degisiklikler_sayilir(self):
        k = rota.deney(SAYIM_VAKASI)["karsilastirma"][0]
        self.assertEqual((k["mudahalesiz"], k["en_az"], k["degisiklik"]), (1, 0, 1))
        self.assertEqual([s["kod"] for s in k["secenekler"]], ["0-2"])
        ham = copy.deepcopy(SAYIM_VAKASI)
        ham["eksenler"][1]["secenekler"].pop()
        k = rota.deney(ham)["karsilastirma"][0]
        self.assertEqual((k["degisiklik"], [s["kod"] for s in k["secenekler"]]), (2, ["0-1"]))


class Sinirlar(unittest.TestCase):
    def durum(self, degistir, gorev, degisim=()):
        ham = copy.deepcopy(HAM)
        degistir(ham)
        return durumlar(kos(ham, degisim)[1])[gorev]

    def test_vardiya_ve_kapanma_bitisi_tam_sigar(self):
        for son, bas in (("16:10", 880), ("16:09", None)):
            _, r = kos(HAM, [dict(tur="vardiya", ekip="E3", bas="08:00", son=son)])
            self.assertEqual(next(s["bas"] for s in r["adimlar"] if s["lok"] == "L6"), bas)
        for kapanis, bas in (("09:30", 480), ("09:29", None)):
            _, r = kos(HAM, [dict(tur="kapat", hat="T1", bas=kapanis, son="22:00")])
            self.assertEqual(next(s["bas"] for s in r["adimlar"] if s["lok"] == "L1"), bas)

    def test_hazir_olma_ihtiyac_saatine_esit(self):
        def g3(saat):
            return lambda h: h["gorevler"][2].update(kalkis=saat)
        self.assertEqual(self.durum(g3("12:20"), "G3"), ("plan", "L2"))
        self.assertEqual(self.durum(g3("12:19"), "G3"), ("acik", None))

        def g1(saat):
            return lambda h: h["gorevler"][0].update(kalkis=saat)
        self.assertEqual(self.durum(g1("07:25"), "G1"), ("yedek", "L5"))
        self.assertEqual(self.durum(g1("07:24"), "G1"), ("acik", None))

    def test_ayni_yedek_ancak_gorevler_ayrikken_ikisini_alir(self):
        def donus(saat):
            return lambda h: h["gorevler"][0].update(donus=saat)
        self.assertEqual(self.durum(donus("17:00"), "G5"), ("yedek", "L5"))
        self.assertEqual(self.durum(donus("17:01"), "G5"), ("acik", None))

    def test_ayni_dakikada_oncelik_ve_ekip_secimi(self):
        def iki(h):
            h["gorevler"] = [dict(h["gorevler"][0], id=f"G{i}", kalkis="12:00", plan=f"L{i}") for i in (1, 2)]
            h["lokomotifler"] = [dict(x, gelis="08:00", rota=[["bakim", 30]], ozellik=["elektrik"]) for x in h["lokomotifler"][:2]]
            h["ekipler"].append(dict(id="E7", ad="Geniş", yetki=["bakim", "torna"], vardiya=["06:00", "22:00"]))
        ham = copy.deepcopy(HAM)
        iki(ham)
        _, r = kos(ham)
        self.assertEqual([(s["lok"], s["bas"], s["ekip"]) for s in r["adimlar"]], [("L1", 480, "E2"), ("L2", 510, "E2")])
        self.assertEqual(r["adimlar"][1]["bekleme"], [[480, 510, "dolu", ["L1"]]])
        _, r = kos(ham, [dict(tur="one_al", lokomotif="L2")])
        self.assertEqual([(s["lok"], s["bas"]) for s in r["adimlar"]], [("L1", 510), ("L2", 480)])
        # İkinci hat açılırsa aynı dakikada geniş yetkili ekip de başlar.
        ham["hatlar"].append(dict(id="H2", ad="İkinci", islem="bakim", acik=["06:00", "22:00"]))
        self.assertEqual([(s["bas"], s["hat"], s["ekip"]) for s in kos(ham)[1]["adimlar"]],
                         [(480, "H1", "E2"), (480, "H2", "E7")])

    def test_yetki_yok_ve_rota_suresi(self):
        ham = copy.deepcopy(HAM)
        ham["ekipler"][2]["yetki"] = []
        _, r = kos(ham)
        self.assertEqual(r["gorevler"][2]["neden"]["kod"], "yetki_yok")
        self.assertIsNone(r["hazir"]["L2"])
        ham = copy.deepcopy(HAM)
        ham["lokomotifler"][2]["gelis"] = "09:00"
        _, r = kos(ham)
        self.assertEqual(r["gorevler"][1]["neden"]["kod"], "rota_suresi")
        # Tek yedek iki açık göreve uygun. Eşitlikte erken kalkan G1'e gider, G2 aksar.
        self.assertEqual(durumlar(r)["G1"], ("yedek", "L5"))
        self.assertEqual(durumlar(r)["G2"], ("acik", None))
        self.assertEqual(r["gorevler"][1]["adaylar"][4]["kod"], "tahsisli")

    def test_planli_tahsis_korunur_ve_serbest_deger_ayri(self):
        # L4 erken gelirse L1 ile görev takası aksamayı sıfırlar. Kural bunu kendiliğinden yapmaz.
        ham = copy.deepcopy(HAM)
        ham["lokomotifler"][3]["gelis"] = "07:00"
        r = rota.deney(ham)["sonuclar"]["0-0-0-0"]
        self.assertEqual((r["aksayan"], r["alt_sinir"], r["serbest_tahsis"]), (["G5"], 0, 0))
        self.assertEqual(r["sira_denemesi"]["en_az"], 1)


class Ihlaller(unittest.TestCase):
    def test_bozulan_cizelge_yakalanir(self):
        m, temel = kos(HAM)
        self.assertEqual(rota.denetle(m, temel), [])

        def bul(r, lok, no):
            return next(s for s in r["adimlar"] if (s["lok"], s["no"]) == (lok, no))

        def kaydir(r, lok, no, bas):
            s = bul(r, lok, no)
            s.update(bas=bas, bit=bas + s["sure"])
        for kod, boz in {
            "cakisma": lambda r: kaydir(r, "L2", 1, 520),
            "vardiya": lambda r: kaydir(r, "L1", 0, 390),
            "yetki": lambda r: bul(r, "L1", 0).update(ekip="E2"),
            "hat_islem": lambda r: bul(r, "L1", 0).update(hat="H1"),
            "sure": lambda r: bul(r, "L1", 0).update(bit=560),
            "sira": lambda r: kaydir(r, "L2", 2, 691),
            "rota": lambda r: r["adimlar"].pop(),
            "hazir": lambda r: r["hazir"].update(L6=900),
            "gec": lambda r: r["gorevler"][0].update(lok="L1"),
            "uygunluk": lambda r: r["gorevler"][4].update(lok="L4"),
            "cifte_tahsis": lambda r: r["gorevler"][4].update(lok="L5"),
            "gorev": lambda r: r["gorevler"].pop(),
        }.items():
            r = copy.deepcopy(temel)
            boz(r)
            with self.subTest(kod=kod):
                self.assertIn(kod, rota.denetle(m, r))
        kapali = rota.uygula(m, [dict(tur="kapat", hat="T1", bas="09:00", son="10:00")])
        self.assertIn("hat_kapali", rota.denetle(kapali, temel))


class GecersizGirdi(unittest.TestCase):
    def test_reddedilen_alanlar(self):
        def ata(*yol_ve_deger):
            *yol, son, deger = yol_ve_deger

            def f(h):
                for x in yol:
                    h = h[x]
                h[son] = deger
            return f
        for ad, boz in {
            "gerçek veri etiketi": ata("kaynak", "saha"), "şema": ata("sema", "rota-2"), "birim": ata("birim", "saat"),
            "fazla alan": ata("not", "x"), "eksik alan": lambda h: h.pop("gecis"),
            "ondalık süre": ata("lokomotifler", 0, "rota", 0, 1, 90.0), "mantıksal süre": ata("lokomotifler", 0, "rota", 0, 1, True),
            "sıfır süre": ata("lokomotifler", 0, "rota", 0, 1, 0), "noktalı saat": ata("lokomotifler", 0, "gelis", "06.00"),
            "olmayan saat": ata("lokomotifler", 0, "gelis", "25:00"), "Arap rakamı": ata("lokomotifler", 0, "gelis", "٠٦:00"),
            "ters vardiya": ata("ekipler", 0, "vardiya", ["14:00", "06:00"]), "tanımsız işlem": ata("lokomotifler", 0, "rota", 0, 0, "boya"),
            "çifte kimlik": ata("lokomotifler", 1, "id", "L1"), "türler arası kimlik": ata("ekipler", 0, "id", "L1"),
            "bozuk kimlik": ata("lokomotifler", 0, "id", "L01"), "tanımsız plan": ata("gorevler", 0, "plan", "L9"),
            "uygunsuz plan": ata("gorevler", 0, "plan", "L3"), "ufuk dışı": ata("ufuk", ["06:00", "12:00"]),
            "yinelenen yetki": ata("ekipler", 0, "yetki", ["yikama", "yikama"]), "liste yerine metin": ata("hatlar", "Y1"),
            "kapsam dışı kaydırma": ata("tarama", "ust", 600), "tanımsız ekip": ata("tarama", "ekip", "E9"),
            "değişmeyen seçenek": ata("eksenler", 0, "secenekler", 1, "degisim", []),
            "değişen ilk seçenek": ata("eksenler", 0, "secenekler", 0, "degisim", [{"tur": "one_al", "lokomotif": "L1"}]),
            "tek eksen": lambda h: h.update(eksenler=h["eksenler"][:1]), "satır sonu": ata("hatlar", 0, "ad", "Y\nX"),
            "hazırlık ufuktan önce": ata("gorevler", 0, "kalkis", "06:05"),
        }.items():
            ham = copy.deepcopy(HAM)
            boz(ham)
            with self.subTest(ad=ad), self.assertRaises(ValueError):
                rota.model(ham)

    def test_planda_cifte_tahsis_reddedilir(self):
        ham = copy.deepcopy(HAM)
        ham["gorevler"][3]["plan"] = "L1"
        with self.assertRaises(ValueError):
            rota.model(ham)
        ham["gorevler"][0]["donus"] = "14:45"
        self.assertEqual(rota.model(ham)[0]["gorevler"][3]["plan"], "L1")

    def test_gecersiz_mudahaleler(self):
        temel, _, _ = rota.model(HAM)
        for d in (dict(tur="kapat", hat="T9", bas="06:00", son="07:00"), dict(tur="kapat", hat="T1", bas="07:00", son="07:00"),
                  dict(tur="vardiya", ekip="E9", bas="06:00", son="07:00"), dict(tur="yetki", ekip="E3", islem="torna"),
                  dict(tur="yetki", ekip="E3", islem="boya"), dict(tur="one_al", lokomotif="L9"), dict(tur="one_al", lokomotif=["L1"]),
                  dict(tur="ekip_ekle", ekip=dict(id="E1", ad="x", yetki=[], vardiya=["06:00", "07:00"])),
                  dict(tur="sil", hat="T1"), dict(tur="goreve_verme", lokomotif="L5", neden="x"), "kapat", {}):
            with self.subTest(d=d), self.assertRaises(ValueError):
                rota.uygula(temel, [d])

    def test_sinirlar_acikca_reddedilir(self):
        ham = copy.deepcopy(HAM)
        for e in ham["eksenler"][:2]:
            e["secenekler"] += [dict(id=f"ek{i}", ad="Ek", degisim=[dict(tur="one_al", lokomotif="L1")]) for i in range(3)]
        with self.assertRaises(ValueError):
            rota.model(ham)
        ham = copy.deepcopy(HAM)
        ham["lokomotifler"].append(dict(ham["lokomotifler"][4], id="L7"))
        r = rota.deney(ham)["sonuclar"]["0-0-0-0"]
        self.assertEqual((r["sira_denemesi"]["denenen"], r["sira_denemesi"]["en_az"]), (0, None))


if __name__ == "__main__":
    unittest.main()

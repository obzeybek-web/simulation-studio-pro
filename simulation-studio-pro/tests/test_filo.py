"""Çok yıllı filo yürütücüsünün elle hesap, ayrı hesap, RAMS motoruyla eşlik ve yıl geçişi kontrolleri."""
import copy
from datetime import date, timedelta
import json
from pathlib import Path
from random import Random
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import filo
import rams
import rota
from site_plan import fleet
from test_rota import ayri_cizelge, ayri_model, ayri_sira, ayri_tahsis

KUCUK = json.loads((ROOT / "examples/yatirim-kucuk.json").read_text(encoding="utf-8"))
ORNEK = json.loads((ROOT / "examples/yatirim.json").read_text(encoding="utf-8"))
BUTUN_HAFTA = [1, 2, 3, 4, 5, 6, 7]


def degis(veri, **yollar):
    """Derin kopya. Anahtar alt çizgi çifti ile yol: filo__lokomotifler__0__faz=3."""
    v = copy.deepcopy(veri)
    for yol, deger in yollar.items():
        *ara, son = [int(x) if x.isdigit() else x for x in yol.split("__")]
        hedef = v
        for x in ara:
            hedef = hedef[x]
        hedef[son] = deger
    return v


def yuru(veri, siparis=0, dagitim=False, stres=False, tohum=1, tekrar=0, yillar=range(1, 6), B=None, G=None, izler=None, **ek):
    """Tek yatırımlı planı yıl yıl, ağaç kullanmadan yürüt. Döner: yıl sonuçları ve yıl sonu durumları."""
    M = B.M if B else filo.model(veri)
    B, G = B or filo.Bellek(M), G or filo.Gelecek(M, tohum, tekrar)
    d, cikti, durumlar = filo.ilk_durum(M, G), [], []
    for y in yillar:
        giris = siparis + M["yatirimlar"][0]["devre"] if siparis else 99
        iz = None if izler is None else izler.setdefault(y, {})
        cikti.append(filo.yil_yurut(B, G, y, dagitim, (0,) if giris <= y else (), (0,) if giris == y + 1 else (), d, stres, iz=iz, **ek))
        durumlar.append(d.kopya())
    return cikti, durumlar


def aksayan(sonuc):
    return [x["sayim"][0] for x in sonuc]


def sayim(sonuc, ad):
    return [x["sayim"][filo.SAYIM.index(ad)] for x in sonuc]


class ElleHesap(unittest.TestCase):
    """yatirim-kucuk.json: her gün lokomotif başına 2 saat torna. Hesap references/yatirim.md içinde adım adım yazılıdır."""

    def test_yillik_aksama(self):
        # Bakım günü bir görev aksar. 4. lokomotif tek tornada 14:00'te biter, 13:00 seferine her gün geç kalır.
        # Kurulumda torna 5 gün kapanır: 3 görevli yılda 15, zaten günde bir görevi aksayan 4 görevli yılda 15 ek aksama.
        for siparis, beklenen in {0: [3, 3, 365, 365, 365], 1: [18, 3, 4, 4, 4], 2: [3, 18, 4, 4, 4], 3: [3, 3, 380, 4, 4],
                                  4: [3, 3, 365, 380, 4]}.items():
            for dagitim in (False, True):  # Zaten ilk sıradaki L1'i öne almak hiçbir şeyi değiştirmez.
                with self.subTest(siparis=siparis, dagitim=dagitim):
                    s, _ = yuru(KUCUK, siparis, dagitim)
                    self.assertEqual(aksayan(s), beklenen)
                    self.assertEqual((sayim(s, "periyodik"), sayim(s, "ariza"), sayim(s, "acik_is")), ([3, 3, 4, 4, 4], [0] * 5, [0] * 5))

    def test_hizmet_suresi_ve_doluluk(self):
        s, _ = yuru(KUCUK)
        # 1. yıl: 365 gün × (8 + 6 + 6) saat, bakım günlerinde birer sefer eksik.
        self.assertEqual(s[0]["sayim"][filo.SAYIM.index("hizmet_dk")], 365 * 1200 - 1200)
        # 3. yıl: 4 lokomotif × 2 saat. Dört bakım gününde üç lokomotif torna görür.
        self.assertEqual((s[2]["dolu"]["T1"], s[2]["dolu"]["E1"]), (365 * 480 - 4 * 120,) * 2)

    def test_ortak_kesinti_yili(self):
        # 10 gün T1 kapalı. Yatırımsız günde 4 görev, ikinci tornayla günde yalnız sonuncu görev aksar.
        self.assertEqual((aksayan(yuru(KUCUK, 0, stres=True)[0])[3], aksayan(yuru(KUCUK, 2, stres=True)[0])[3]), (355 + 40, 4 + 10))

    def test_gunun_cizelgesi(self):
        beklenen = {0: ([["L1", "torna", 360, 480, "T1", "E1"], ["L2", "torna", 480, 600, "T1", "E1"], ["L3", "torna", 600, 720, "T1", "E1"],
                         ["L4", "torna", 720, 840, "T1", "E1"]], ["G4", None, "L4", "acik", 840]),
                    2: ([["L1", "torna", 360, 480, "T1", "E1"], ["L2", "torna", 360, 480, "T2", "E2"], ["L3", "torna", 480, 600, "T1", "E1"],
                         ["L4", "torna", 480, 600, "T2", "E2"]], ["G4", "L4", "L4", "plan", 600])}
        for siparis, (adim, g4) in beklenen.items():
            izler = {3: dict(istenen={731})}
            yuru(KUCUK, siparis, izler=izler)
            gun = izler[3]["gun"][731]
            self.assertEqual((gun["adim"], gun["gorev"][3], gun["tarih"]), (adim, g4, "2029-01-01"))

    def test_kaynak_kapatma(self):
        """Son yılın ilk 30 günü tek kaynak kapalı. L1'in bakımı 20. güne düşer."""
        M = filo.model(KUCUK)
        B, bas = filo.Bellek(M), M["sinir"][4]
        T1, E1 = (("T1", 360, 1320),), ("E1",)
        for siparis, beklenen in {0: (90, 90, 0), 2: (29, 29, 11)}.items():
            _, durum = yuru(KUCUK, siparis, B=B, G=(G := filo.Gelecek(M, 1, 0)))
            taban = 365 if not siparis else 4
            fark = []
            for kapali, yok, yer in ((T1, (), 0), ((), E1, 0), ((), (), 1)):
                r = filo.yil_yurut(B, G, 5, False, (0,) if siparis else (), (), durum[3].kopya(), sinama=(bas, 30, B.atom(kapali, yok), yer))
                fark.append(r["sayim"][0] - taban)
            self.assertEqual(tuple(fark), beklenen)

    def test_yedek_zamaninda_hazirsa_aksama_yok(self):
        """L3'ün kendi görevi kalkınca yedektir. İhtiyaç dakikasında hazır olan yeter, bir dakika sonrası yetmez."""
        gorev = [dict(KUCUK["gorevler"][0], kalkis="10:00", donus="16:00"), dict(KUCUK["gorevler"][1], kalkis="12:00", donus="18:00")]
        veri = degis(KUCUK, gorevler=gorev)
        s, _ = yuru(veri, yillar=[1])  # L1 bakımda: L2 08:00, L3 10:00 biter. L2 bakımda: L1 08:00, L3 10:00 biter.
        self.assertEqual((aksayan(s), sayim(s, "yedekle")), ([0], [2]))
        gorev[0]["hazirlik"] = 1
        self.assertEqual(aksayan(yuru(degis(KUCUK, gorevler=gorev), yillar=[1])[0]), [1])
        baska = dict(KUCUK["turler"][0], id="baska", ozellik=["ozel"])  # Yetişir ama göreve uygun değildir.
        veri = degis(veri, ozellikler={"hat": "Ana hat", "ozel": "Özel"}, turler=[KUCUK["turler"][0], baska], filo__lokomotifler__2__tur="baska")
        self.assertEqual(aksayan(yuru(veri, yillar=[1])[0]), [2])

    def test_ekipsiz_torna_kapasite_eklemez(self):
        s, _ = yuru(degis(KUCUK, yatirimlar__0__ekipler=[]), 2)
        self.assertEqual(aksayan(s), [3, 18, 365, 365, 365])

    def test_ek_atolye_yeri_yalniz_cakisan_isi_hizlandirir(self):
        """Üç lokomotifin bakımı aynı güne düşer. Tek yerde 1, 2, 3 gün, iki yerde 1, 1, 2 gün durur."""
        veri = degis(KUCUK, filo__lokomotifler__1__faz=345, filo__lokomotifler__2__faz=345)
        self.assertEqual(aksayan(yuru(veri, yillar=[1])[0]), [6])
        self.assertEqual(aksayan(yuru(veri, yillar=[1], ek_yer=1)[0]), [4])


def dakika_atolye(isler, yer, gunler):
    """Motordan ayrı: her dakikada boş yer, girişi gelmiş ilk işi alır ve bir dakika çalışır. Döner: bitiş anları ve toplam bekleme."""
    sira, yerde, bitis, bekleme = [list(x) for x in isler], [None] * yer, {}, 0
    for a, b in gunler:
        for t in range(a, b):
            for y in range(yer):
                if yerde[y] is None and sira and sira[0][0] <= t:
                    yerde[y] = sira.pop(0)
                    bekleme += t - yerde[y][0]
                if yerde[y] is not None:
                    yerde[y][2] -= 1
                    if not yerde[y][2]:
                        bitis[yerde[y][1]] = t + 1
                        yerde[y] = None
    return bitis, bekleme


class Atolye(unittest.TestCase):
    def isler(self, z):
        giris = sorted(z.randrange(0, 3000, z.choice((1, 60))) for _ in range(z.randint(1, 7)))
        return [[t, f"L{i}", z.randint(1, 900), "ariza"] for i, t in enumerate(giris, 1)]

    def test_tek_yer_rams_onarimiyla_ayni(self):
        for tohum in range(150):
            z = Random(tohum)
            isler = self.isler(z)
            a, b = [x[:3] for x in copy.deepcopy(isler)], copy.deepcopy(isler)
            bos, yerler, d1, d2 = 0, [[0, None]], {}, {}
            for gun in range(8):
                if z.random() < .8:
                    pencere = (1440 * gun + 360, 1440 * gun + 960)
                    bos = rams.onar(a, pencere, bos, d1, [])
                    filo.atolye_yurut(b, yerler, pencere, d2)
                self.assertEqual(d1, d2)
            self.assertEqual({x[1]: x[2] for x in a}, {x[1]: x[2] for x in b + [i for _, i in yerler if i]})

    def test_iki_ve_uc_yer_dakika_dakika_ayni(self):
        for tohum in range(60):
            z = Random(tohum)
            isler, yer = self.isler(z), z.choice((2, 3))
            gunler = [(1440 * g + 360, 1440 * g + z.choice((600, 960))) for g in range(12)]
            kuyruk, yerler, donen = copy.deepcopy(isler), [[0, None] for _ in range(yer)], {}
            bekleme = sum(filo.atolye_yurut(kuyruk, yerler, p, donen) for p in gunler)
            self.assertEqual((donen, bekleme), dakika_atolye(isler, yer, gunler))

    def test_kapali_yerdeki_is_bekler(self):
        yerler, donen = [[100, [0, "L1", 50, "ariza"]], [0, None]], {}
        filo.atolye_yurut([[0, "L2", 30, "ariza"]], yerler[1:], (100, 200), donen)
        self.assertEqual((donen, yerler[0][1][2]), ({"L2": 130}, 50))
        filo.atolye_yurut([], yerler, (300, 400), donen)
        self.assertEqual(donen["L1"], 350)

    def test_atolyedeyken_gelen_bakim_ayni_yatisa_eklenir(self):
        """20 günde bir gelen 170 saatlik bakım günde 8 saatte bitmez. Yeni bakım günü gelince ayrı sıra açılmaz, iş uzar."""
        veri = degis(KUCUK, turler__0__periyodik=dict(gun=20, saat=170))
        s, durum = yuru(veri, yillar=[1])
        isler = [x[1] for x in durum[0].kuyruk] + [i[1] for _, i in durum[0].yerler if i]
        self.assertEqual(len(isler), len(set(isler)))
        self.assertGreater(sayim(s, "periyodik")[0], len(isler))


def dakika_yillar(M, arizalar):
    """Motordan ayrı atölye, ilk iki yıl. Her açık dakikada boş yer, gelmiş işlerin en erkenini alır. Döner: (lokomotif, bitiş anı)."""
    at, sira, yerde, biten = M["atolye"], [], [None] * M["atolye"]["yer"], []
    for d in range(M["sinir"][2]):
        for k in M["vade"][d]:
            dk = M["turler"][next(x["tur"] for x in M["loklar"] if x["id"] == k)]["periyodik_dk"]
            var = next((x for x in [*sira, *yerde] if x and x[1] == k), None)
            if var:
                var[2] += dk
            else:
                sira.append([1440 * d, k, dk])
        sira += [list(x) for x in arizalar if x[0] - at["cekme"] in range(1440 * d, 1440 * (d + 1))]
        sira.sort(key=lambda x: x[0])
        if (M["bas"].weekday() + d) % 7 in at["gunler"]:
            for t in range(1440 * d + at["vardiya"][0], 1440 * d + at["vardiya"][1]):
                for y in range(at["yer"]):
                    if yerde[y] is None and sira and sira[0][0] <= t:
                        yerde[y] = sira.pop(0)
                    if yerde[y]:
                        yerde[y][2] -= 1
                        if not yerde[y][2]:
                            biten.append((yerde[y][1], t + 1))
                            yerde[y] = None
    return sorted(biten)


def atolye_isleri(veri, G=None, yillar=(1, 2), **ek):
    """Motorun atölyede işlediği parçalar [lokomotif, gün, başlangıç, bitiş saati], biten işler, arızayla açılanlar ve öne geçen iş sayısı."""
    parca, biten, arizalar, one, ilerlet, koy = [], [], [], [0], filo.ilerlet, filo.siraya_koy

    def say(yer, is_, bas, son, donen):
        once = is_[2]
        ilerlet(yer, is_, bas, son, donen)
        if is_[2] < once:
            parca.append([is_[1], bas // 1440, bas % 1440 / 60, (yer[0] - bas // 1440 * 1440) / 60])
        if yer[1] is None:
            biten.append((is_[1], yer[0]))

    def sirala(kuyruk, is_):
        if is_[3] == "ariza":
            arizalar.append(tuple(is_[:3]))
        koy(kuyruk, is_)
        one[0] += kuyruk[-1] is not is_

    with mock.patch.object(filo, "ilerlet", say), mock.patch.object(filo, "siraya_koy", sirala):
        yuru(veri, G=G, yillar=yillar, **ek)
    return parca, sorted(biten), arizalar, one[0]


class AtolyeSirasi(unittest.TestCase):
    """İş, atölyeye geliş anına göre sıraya girer. Dün geç arızalanan lokomotif daha yoldayken sabahki bakım onu beklemez."""
    GEC = dict(gorevler=[dict(KUCUK["gorevler"][0], kalkis="13:00", donus="21:30")], turler__0__ariza_10000_saat=[100] * 5,
               turler__0__onarim_saat_yuzde=[[4, 100]], atolye__cekme=600)

    def gec_ariza(self, sefer_gunu, **ek):
        """L1 her gün 8,5 saat hizmettedir. sefer_gunu tam günden sonraki seferinde 21:00'de arızalanır, ertesi gün 07:00'de atölyededir."""
        veri = degis(KUCUK, **self.GEC, **ek)
        M = filo.model(veri)
        G = filo.Gelecek(M, 1, 0)
        G.arizalar["L1"][1][:] = [(100 / 600_000 * (sefer_gunu * 510 + 480) - 1e-9, 240), (1e9, 240)]
        for k in ("L2", "L3", "L4"):
            G.arizalar[k][1][:] = [(1e9, 240)]
        return veri, G, filo.Bellek(M)

    def test_sabah_bakimi_yoldaki_arizayi_beklemez(self):
        """Hakem örneği. L2'nin 8 saatlik bakımı 11. gün 06:00'da başlar. Eskiden atölye 07:00'ye kadar boş bekliyor, L1 öne geçiyordu."""
        veri, G, B = self.gec_ariza(10, filo__lokomotifler__1__faz=354)
        parca, *_, one = atolye_isleri(veri, G, (1,), B=B)
        self.assertEqual(([x for x in parca if 10 <= x[1] <= 13], one), ([["L2", 11, 6, 14], ["L1", 12, 6, 10]], 1))

    def test_kisa_vardiyada_bakim_ayni_gun_baslar(self):
        """Atölye yalnız 06:00–07:00 açıktır. Bakım ilk sabah başlar ve sekiz sabahta biter, L1 dokuzuncu sabahı bekler."""
        veri, G, B = self.gec_ariza(10, filo__lokomotifler__1__faz=354, filo__lokomotifler__0__faz=0, atolye__vardiya=["06:00", "07:00"])
        parca = [x for x in atolye_isleri(veri, G, (1,), B=B)[0] if x[1] <= 22]
        self.assertEqual(parca, [["L2", g, 6, 7] for g in range(11, 19)] + [["L1", g, 6, 7] for g in range(19, 23)])

    def test_yil_gecisinde_de_gelis_sirasi(self):
        """L1 31 Aralık 21:00'de arızalanır, L2'nin bakım günü 1 Ocak'tır. L1 yıl içinde yalnız kendi bakım günü (20. gün) göreve çıkmaz."""
        veri, G, B = self.gec_ariza(363, filo__lokomotifler__1__faz=0)
        parca, *_, one = atolye_isleri(veri, G, B=B)
        self.assertEqual(([x for x in parca if 360 <= x[1] <= 370], one), ([["L2", 365, 6, 14], ["L1", 366, 6, 10]], 1))

    def test_siraya_koy_kararli_siralamadir(self):
        for tohum in range(300):
            z, kuyruk, gelen = Random(tohum), [], []
            for i in range(z.randint(1, 9)):
                is_ = [z.randrange(0, 6) * 60, f"L{i}", 10, "ariza"]
                gelen.append(is_)
                filo.siraya_koy(kuyruk, is_)
            self.assertEqual(kuyruk, sorted(gelen, key=lambda x: x[0]))  # sorted eşitlerde ilk geleni önde bırakır.

    def test_iki_yil_dakika_dakika_ayni(self):
        """Sık arıza, uzun çekme, sık bakım, kapalı günler ve 1–3 yer. Bütün bitiş anları motordan ayrı dakika hesabıyla aynıdır."""
        saatler, gecen, is_sayisi = (("13:00", "21:30"), ("14:00", "21:59"), ("12:10", "20:00")), 0, 0
        gorev = [dict(g, yil=1, kalkis=a, donus=b) for g, (a, b) in zip(KUCUK["gorevler"], saatler)]
        for tohum in range(8):
            z = Random(tohum)
            veri = degis(KUCUK, gorevler=gorev, turler__0__ariza_10000_saat=[z.choice((40, 90))] * 5, turler__0__periyodik=dict(gun=z.choice((11, 17)), saat=z.choice((5, 13))),
                         turler__0__onarim_saat_yuzde=[[3, 50], [19, 50]], atolye__cekme=z.choice((420, 600, 720)), atolye__yer=1 + tohum % 3,
                         atolye__vardiya=["06:00", z.choice(("08:30", "14:00", "20:00"))], atolye__gunler=z.choice(([1, 2, 3, 4, 5, 6, 7], [1, 2, 3, 4, 5])))
            _, biten, arizalar, one = atolye_isleri(veri, tohum=tohum)
            self.assertEqual(biten, dakika_yillar(filo.model(veri), arizalar))
            gecen, is_sayisi = gecen + one, is_sayisi + len(biten)
        self.assertTrue(gecen > 20 and is_sayisi > 500, (gecen, is_sayisi))  # Sınama boş değildir.


class AtolyeYeriCikar(unittest.TestCase):
    """Ömrü dolan atölye yeri yıl başında çıkar. Oradaki yarım iş kalan süresiyle taşınır."""

    def durum(self, yerler, kuyruk=()):
        d = filo.Durum()
        d.kalan, d.sayac, d.borc, d.yerler, d.kuyruk = {}, {}, (), copy.deepcopy(yerler), copy.deepcopy(list(kuyruk))
        return d

    def test_bos_yer_varsa_oraya_gecer(self):
        d = self.durum([[100, None], [50, [10, "L1", 30, "ariza"]]], [[900, "L4", 10, "bakim"]])
        filo.yer_azalt(d, 1, 1440)
        self.assertEqual((d.yerler, d.kuyruk), ([[100, [10, "L1", 30, "ariza"]]], [[900, "L4", 10, "bakim"]]))

    def test_yer_yoksa_siranin_basina_gecer(self):
        d = self.durum([[100, [5, "L2", 40, "bakim"]], [50, [10, "L1", 30, "ariza"]], [60, [7, "L3", 20, "bakim"]]], [[900, "L4", 10, "bakim"]])
        filo.yer_azalt(d, 1, 1440)
        self.assertEqual((d.yerler, d.kuyruk), ([[100, [5, "L2", 40, "bakim"]]], [[1440, "L3", 20, "bakim"], [1440, "L1", 30, "ariza"], [900, "L4", 10, "bakim"]]))
        filo.siraya_koy(d.kuyruk, [1440, "L5", 5, "bakim"])  # Aynı sabahın yeni işi taşınanların arkasındadır.
        self.assertEqual([x[1] for x in d.kuyruk], ["L3", "L1", "L4", "L5"])


class Haftalar(unittest.TestCase):
    """Sahnenin haftaları bütün günleri kapsar. Baştaki ve sondaki eksik hafta düşmez."""

    def test_yedi_baslangic_gunu(self):
        for i in range(7):
            bas = date(2027, 1, 1) + timedelta(i)
            with self.subTest(bas=bas.isoformat()):
                M = filo.model(degis(KUCUK, baslangic=bas.isoformat()))
                son = (date(2032, bas.month, bas.day) - bas).days
                self.assertEqual([d for _, a, b, _ in M["haftalar"] for d in range(a, b)], list(range(son)))
                for j, (yil, a, b, gun) in enumerate(M["haftalar"]):
                    gunler = [bas + timedelta(d) for d in range(a, b)]
                    self.assertTrue(j == 0 or gunler[0].weekday() == 0)
                    self.assertTrue(b == son or gunler[-1].weekday() == 6)
                    carsamba = [x for x in gunler if x.weekday() == 2]
                    self.assertEqual(bas + timedelta(gun), carsamba[0] if carsamba else min(gunler, key=lambda x: abs(x.weekday() - 2)))
                    self.assertTrue(M["sinir"][yil - 1] <= gun < M["sinir"][yil])

    def test_izde_her_haftanin_bir_harfi_var(self):
        """G1 bir saat erken hazırlık ister, bu yüzden her gün en az bir görev aksar. Hiçbir haftanın toplamı kaybolursa gizlenmez."""
        for bas in ("2027-01-01", "2027-01-04", "2027-01-06"):
            veri, izler = degis(KUCUK, baslangic=bas, gorevler__0__hazirlik=60), {}
            s, _ = yuru(veri, 2, izler=izler)
            M = filo.model(veri)
            gunluk = [x for y in range(1, 6) for x in izler[y]["aksayan"]]
            self.assertGreaterEqual(min(gunluk), 1)
            self.assertEqual(sum(sum(gunluk[a:b]) for _, a, b, _ in M["haftalar"]), sum(aksayan(s)))
            self.assertEqual([(y, g) for y in range(1, 6) for g in izler[y]["hafta_gun"]], [(y, g) for y, _, _, g in M["haftalar"]])
            self.assertTrue(all(len(izler[y]["lok"]) == len(izler[y]["hafta_gun"]) for y in izler))


class RamsEsligi(unittest.TestCase):
    """Tek atölye yeri, tek süre düzeyi ve her gün aynı rutinle filo yürütücüsü RAMS ayıyla gün gün aynıdır."""

    def test_yogun_arizada_gun_gun(self):
        gun, toplam = 60, [0, 0, 0]
        loklar = [dict(x, yil=0, faz=0, gelis=g) for x, g in zip(KUCUK["filo"]["lokomotifler"], ("06:00", "06:00", "06:30", "07:00"))]
        gorevler = [dict(g, yil=1, kalkis=k, donus=d, hazirlik=h) for g, (k, d, h) in zip(KUCUK["gorevler"], (
            ("08:30", "12:00", 15), ("10:15", "15:00", 15), ("12:40", "17:00", 10), ("15:20", "21:00", 20)))]
        gorevler.append(dict(gorevler[0], id="G5", kalkis="13:10", donus="20:00"))
        veri = degis(KUCUK, filo=dict(artis_yuzde=0, lokomotifler=loklar), gorevler=gorevler, teslim_adimi=1, gecis=5,
                     turler__0__ariza_10000_saat=[700] * 5, turler__0__periyodik=dict(gun=365, saat=0),
                     hatlar__0__acik=["06:00", "19:00"], ekipler__0__vardiya=["06:00", "19:00"], atolye__cekme=45, atolye__vardiya=["07:00", "18:00"])
        M = filo.model(veri)
        sablon = filo.Bellek(M).hafta(1, False, ())[0]
        temel = {**sablon.P["m"], "lokomotifler": [{**x, "rota": (("torna", 120),)} for x in sablon.P["m"]["lokomotifler"]]}
        R = dict(tohum=9, gun=gun, temel=temel, olaylar=[], sure={"torna": [100, 100, 100]}, hiz={x["id"]: 700 / 600_000 for x in M["loklar"]},
                 gunler=[dict(kaynak=((), (), False), bakimda=frozenset())] * gun, devreden=[],
                 onarim=dict(vardiya=(420, 1080), cekme=45, dagilim=[(4, 60), (12, 40)]))
        P = dict(id="p", m=temel, sira=rota.oncelik(temel), kaynak={})
        for tekrar in range(25):
            ay = rams.Ay(R, P, rams.Dis(R, tekrar), rams.kosul(R, "kapat", None, "sure"), ayrinti=True)
            izler = {1: {}}
            s, _ = yuru(veri, tohum=9, tekrar=tekrar, yillar=[1], izler=izler)
            self.assertEqual(s[0]["gunluk"][:gun], [len(g["aksayan"]) for g in ay.gunler])
            self.assertEqual(izler[1]["ariza"][:gun], [len(g["kesilen"]) for g in ay.gunler])
            toplam = [a + b for a, b in zip(toplam, (ay.aksayan, ay.ariza, ay.kapanan))]
        self.assertTrue(all(x > 100 for x in toplam), toplam)  # Sınama boş değildir.


class AyriHesap(unittest.TestCase):
    """Büyük örneğin çözülen günleri, ham JSON'dan dakika dakika kuran ayrı hesapla karşılaştırılır."""

    def test_cizelge_ve_tahsis(self):
        coz, gunler = filo.Bellek.coz, []

        def kaydet(B, no, s, es, kesinti, atolyede, donen, borc):
            c = coz(B, no, s, es, kesinti, atolyede, donen, borc)
            gunler.append((s, es, kesinti[:2], atolyede, donen, borc, c, B.sure_yuzde))
            return c

        M = filo.model(ORNEK)
        with mock.patch.object(filo.Bellek, "coz", kaydet):
            for sure, dagitim, etkin, tekrar in ((100, True, (0, 1), 0), (100, False, (), 1), (110, True, (1,), 2)):
                B, G = filo.Bellek(M, sure), filo.Gelecek(M, 5, tekrar)
                d = filo.ilk_durum(M, G)
                for y in range(1, 6):
                    filo.yil_yurut(B, G, y, dagitim, etkin if y > 2 else (), etkin if y == 2 else (), d, stres=True, ariza_yuzde=200)
        self.assertGreater(len(gunler), 3000)
        secilen = Random(3).sample(gunler, 260)
        kapsam = [sum(bool(f(g)) for g in secilen) for f in (lambda g: g[2][0], lambda g: g[2][1], lambda g: g[3], lambda g: g[4], lambda g: g[5],
                                                             lambda g: g[6].eksik, lambda g: g[6].yedek)]
        self.assertTrue(all(kapsam), kapsam)  # Kapalı hat, eksik ekip, atölye, dönüş, devreden iş, aksama ve yedek örneklemde var.
        for s, es, (kapali, yok), atolyede, donen, borc, c, sure in secilen:
            yil, dagitim, etkin, h = s.no
            ham = self.ham_gun(yil, h, etkin, es, atolyede, dict(donen), dict(borc), sure)
            hat, ekip, yasak, one = ayri_model(ham, (ORNEK["yeniden_dagitim"]["degisim"] if dagitim else [])
                                              + [dict(tur="kapat", hat=k, bas=rota.saat(a), son=rota.saat(b)) for k, a, b in kapali])
            for k in yok:
                ekip[k][0] = set()
            sira = [k for k in ayri_sira(ham, one) if k not in atolyede]
            calisan = dict(ham, lokomotifler=[x for x in ham["lokomotifler"] if x["id"] not in atolyede])
            _, son = ayri_cizelge(calisan, hat, ekip, sira)
            self.assertEqual(c.hazir, {**son, **dict.fromkeys(atolyede)})
            self.assertEqual([g["id"] for g in s.P["m"]["gorevler"] if g["id"] not in c.atama], ayri_tahsis(calisan | dict(
                lokomotifler=ham["lokomotifler"]), c.hazir, yasak))

    @staticmethod
    def ham_gun(yil, h, etkin, es, atolyede, donen, borc, sure):
        tur = {t["id"]: t for t in ORNEK["turler"]}
        yuzde = {k: v[i][0] for (k, v), i in zip(ORNEK["sure_duzeyi"].items(), es)}
        loklar = []
        for x in ORNEK["filo"]["lokomotifler"]:
            if x["yil"] <= yil:
                adimlar = ORNEK["rutinler"][x["hafta"][h]]["adimlar"] if x["hafta"][h] else []
                bugun = {i for i, _ in adimlar}
                adimlar = [a for a in borc.get(x["id"], ()) if a[0] not in bugun] + adimlar
                gelis = max(rota.dakika(x["gelis"]), donen.get(x["id"], 0))
                loklar.append(dict(id=x["id"], ozellik=tur[x["tur"]]["ozellik"], gelis=f"{gelis // 60:02d}:{gelis % 60:02d}",
                                   rota=[(i, max(1, (2 * n * sure * yuzde[i] + 10_000) // 20_000)) for i, n in adimlar]))
        yat = [ORNEK["yatirimlar"][i] for i in etkin]
        return dict(ufuk=ORNEK["ufuk"], gecis=ORNEK["gecis"], lokomotifler=loklar, hatlar=ORNEK["hatlar"] + [k for y in yat for k in y["hatlar"]],
                    ekipler=ORNEK["ekipler"] + [k for y in yat for k in y["ekipler"]],
                    gorevler=[g for g in ORNEK["gorevler"] if g["yil"] <= yil and h + 1 in g["gunler"]])


class YilGecisi(unittest.TestCase):
    def test_yarim_is_ertesi_yila_devreder(self):
        """40 saatlik bakım yılın son günü başlar. Günde 8 saatten beş gün sürer: 1 gün bu yıl, 4 gün ertesi yıl."""
        uzun = dict(KUCUK["turler"][0], id="uzun", periyodik=dict(gun=730, saat=40))
        veri = degis(KUCUK, turler=[dict(KUCUK["turler"][0], periyodik=dict(gun=365, saat=0)), uzun],
                     filo__lokomotifler__0__tur="uzun", filo__lokomotifler__0__faz=730 - 364)
        s, durum = yuru(veri, yillar=[1, 2])
        self.assertEqual((aksayan(s), sayim(s, "acik_is"), sum(s[1]["gunluk"][:4])), ([1, 4], [1, 0], 4))
        self.assertEqual(durum[0].yerler[0][1][1:], ["L1", 32 * 60, "bakim"])

    def test_bitmeyen_rutin_ertesi_yila_devreder(self):
        """L1'in haftalık tornası yılın son gününe düşer, torna o gün kapalıdır. İş ertesi yılın ilk günü yapılır, 07:00 seferi kaçar."""
        gun = (filo.model(KUCUK)["bas"].weekday() + 364) % 7
        hafta = ["tornali" if i == gun else None for i in range(7)]
        loklar = [dict(KUCUK["filo"]["lokomotifler"][0], hafta=hafta, faz=0)]
        veri = degis(KUCUK, filo=dict(artis_yuzde=0, lokomotifler=loklar), gorevler=[dict(KUCUK["gorevler"][0], kalkis="07:00", gunler=[(gun + 1) % 7 + 1])],
                     stres=dict(KUCUK["stres"], yil=1, bas_gun=365, gun=1), turler__0__periyodik=dict(gun=365, saat=0))
        s, durum = yuru(veri, stres=True, yillar=[1, 2])
        self.assertEqual((durum[0].borc, sayim(s, "devreden_rutin"), aksayan(s), s[1]["gunluk"][0]), ((("L1", (("torna", 120),)),), [0, 1], [0, 1], 1))

    def test_ariza_birikimi_yil_basinda_sifirlanmaz(self):
        """L1 her gün 8 saat hizmet görür. İlk arızanın günü, eşik bölü günlük birikimle elde hesaplanır."""
        bulunan = 0
        for tohum in range(40):
            veri = degis(KUCUK, turler=[KUCUK["turler"][0] | dict(periyodik=dict(gun=365, saat=0)),
                                        KUCUK["turler"][0] | dict(id="arizali", ariza_10000_saat=[2] * 5, periyodik=dict(gun=365, saat=0))],
                         filo__lokomotifler__0__tur="arizali")
            G = filo.Gelecek(filo.model(veri), tohum, 0)
            esik = G.ariza("L1", 0)[0]
            gun = int(esik / (8 * 2 / 10_000))  # Sıfırdan sayılan tam hizmet günü.
            if 365 <= gun < 1826:
                bulunan += 1
                izler = {}
                yuru(veri, tohum=tohum, izler=izler)
                self.assertEqual([n for y in range(1, 6) for n in izler[y]["ariza"]].index(1), gun)
        self.assertGreater(bulunan, 10)

    def test_atolye_is_korunumu(self):
        """Beş yılda açılan iş dakikası, yapılan ve sonda kalan işe eşittir. Hiçbir iş yıl sınırında kaybolmaz."""
        yapilan, ilerlet = [0], filo.ilerlet

        def say(yer, is_, bas, son, donen):
            once = is_[2]
            ilerlet(yer, is_, bas, son, donen)
            yapilan[0] += once - is_[2]

        M = filo.model(ORNEK)
        with mock.patch.object(filo, "ilerlet", say):
            s, durum = yuru(ORNEK, tekrar=3)
        periyodik = {x["id"]: M["turler"][x["tur"]]["periyodik_dk"] for x in M["loklar"]}
        acilan = sum(sayim(s, "onarim_dk")) + sum(periyodik[k] for g in M["vade"] for k in g)
        kalan = sum(x[2] for x in durum[-1].kuyruk) + sum(i[2] for _, i in durum[-1].yerler if i)
        self.assertEqual(acilan, yapilan[0] + kalan)
        self.assertGreater(yapilan[0], 100_000)

    def test_otuz_doksan_ve_bir_yil_ayni_yurutmenin_parcasi(self):
        g = yuru(KUCUK, yillar=[1])[0][0]["gunluk"]
        self.assertEqual([sum(g[:n]) for n in (30, 90, 365)], [1, 2, 3])
        self.assertEqual([i for i, v in enumerate(g) if v], [20, 60, 200])


class Eslenmislik(unittest.TestCase):
    def test_gelecek_bilgisi_sizmaz(self):
        """200. günden sonrası değişen gelecekte ilk 200 günün sonucu ve kararı değişmez, sonrası değişir."""
        M = filo.model(ORNEK)
        A, C = filo.Gelecek(M, 7, 0), filo.Gelecek(M, 7, 0)
        baska = filo.Gelecek(M, 8, 0)
        C.duzey[200:], C.olay[200:] = baska.duzey[200:], baska.olay[200:]
        izler = [{1: dict(istenen={198, 199})} for _ in range(2)]
        a, c = (yuru(ORNEK, B=filo.Bellek(M), G=G, yillar=[1], izler=iz)[0][0]["gunluk"] for G, iz in zip((A, C), izler))
        self.assertEqual((a[:200], izler[0][1]["gun"]), (c[:200], izler[1][1]["gun"]))
        self.assertNotEqual(a[200:], c[200:])

    def test_plan_dis_kosulu_degistirmez(self):
        """Aynı gelecek nesnesi önce başka planda kullanılsa da sonuç aynıdır. Arıza eşikleri istek sırasına bağlı değildir."""
        M = filo.model(ORNEK)
        tek = filo.Gelecek(M, 7, 1)
        ortak = filo.Gelecek(M, 7, 1)
        yuru(ORNEK, 1, True, G=ortak, B=filo.Bellek(M))
        self.assertEqual(yuru(ORNEK, B=filo.Bellek(M), G=ortak)[0], yuru(ORNEK, B=filo.Bellek(M), G=tek)[0])
        for k in ("L1", "L7"):
            self.assertEqual([tek.ariza(k, i) for i in (3, 0, 2)], [filo.Gelecek(M, 7, 1).ariza(k, i) for i in (3, 0, 2)])

    def test_bellek_sonucu_degistirmez(self):
        M = filo.model(ORNEK)
        G, B = filo.Gelecek(M, 11, 0), filo.Bellek(M)
        ilk = yuru(ORNEK, 2, True, G=G, B=B)[0]
        self.assertEqual(yuru(ORNEK, 2, True, G=G, B=B)[0], ilk)  # Bütün günler bellekten.
        with mock.patch.object(filo, "AZAMI_COZUM", -1):
            B.yeni_gelecek()
        self.assertEqual((len(B.cozumler), len(B.cizelgeler)), (0, 0))
        self.assertEqual(yuru(ORNEK, 2, True, G=G, B=B)[0], ilk)

    def test_kurulmayan_yatirimin_kesintisi_etkisiz(self):
        """Yeni tornanın arıza olayı, torna devrede değilken sonucu değiştirmez."""
        olaysiz = degis(ORNEK, gunluk_olay=[*ORNEK["gunluk_olay"][:2], dict(ORNEK["gunluk_olay"][2], binde=0)])
        self.assertEqual(yuru(ORNEK, tekrar=4)[0], yuru(olaysiz, tekrar=4)[0])
        self.assertNotEqual(aksayan(yuru(ORNEK, 1, tekrar=4)[0]), aksayan(yuru(olaysiz, 1, tekrar=4)[0]))


class Kisitlar(unittest.TestCase):
    def test_bozuk_tahsis_yakalanir(self):
        s = filo.Bellek(filo.model(KUCUK)).hafta(3, False, ())[0]
        hazir = dict(L1=480, L2=480, L3=480, L4=600)
        filo.tahsis_denetle(s, hazir, dict(G1="L1", G2="L2"))
        for ad, sefer, h, ariza in (("çifte", dict(G1="L1", G2="L1"), hazir, {}), ("geç", dict(G1="L4"), hazir, {}), ("hazır değil", dict(G1="L1"), hazir | dict(L1=None), {}),
                                    ("arızalı", dict(G2="L1"), hazir, dict(L1=(600, "G1")))):
            with self.subTest(ad=ad), self.assertRaises(ValueError):
                filo.tahsis_denetle(s, h, sefer, ariza)

    def test_yolda_ariza_ayri_sayilir(self):
        """Arızalı günde sefer çıkmıştır. Aksama sayısı artmaz, yolda kalma sayısı artar."""
        gorev = [dict(KUCUK["gorevler"][0], kalkis="12:00", donus="20:00")]  # Üç lokomotiften ikisi yedektir.
        veri = degis(KUCUK, gorevler=gorev, turler__0__ariza_10000_saat=[60] * 5)
        s, _ = yuru(veri, yillar=[1])
        self.assertEqual(aksayan(s), [0])
        self.assertGreater(sayim(s, "ariza")[0], 5)

    def test_yeniden_dagitim_kaynak_eklemez(self):
        M = filo.model(ORNEK)
        a, b = (filo.Bellek(M).hafta(5, d, (0,))[0] for d in (False, True))
        self.assertEqual((a.hatlar, a.ekipler), (b.hatlar, b.ekipler))
        self.assertEqual([e["vardiya"][1] - e["vardiya"][0] for e in a.P["m"]["ekipler"]], [e["vardiya"][1] - e["vardiya"][0] for e in b.P["m"]["ekipler"]])

    def test_yeniden_dagitim_vardiyayi_uzatamaz(self):
        """Kaydırma ve kısaltma serbesttir. Bir dakika uzatma bile ek işgücüdür, yatırım olarak yazılmalıdır."""
        veri = degis(KUCUK, hatlar__0__acik=["06:00", "22:00"])
        vardiya = lambda *v: [dict(tur="vardiya", ekip="E1", bas=a, son=b) for a, b in v]
        for uzun in (vardiya(("06:00", "22:00")), vardiya(("06:00", "14:01")), vardiya(("06:00", "10:00"), ("12:00", "21:00"))):
            with self.subTest(uzun=uzun), self.assertRaisesRegex(ValueError, "uzatamaz"):
                filo.model(degis(veri, yeniden_dagitim__degisim=uzun))
        for sure, uygun in ((480, vardiya(("14:00", "22:00"))), (240, vardiya(("06:00", "10:00"))), (480, vardiya(("06:00", "22:00"), ("07:00", "15:00")))):
            B = filo.Bellek(filo.model(degis(veri, yeniden_dagitim__degisim=uygun)))
            a, b = B.hafta(1, True, ())[0].P["m"]["ekipler"][0]["vardiya"]
            self.assertEqual(b - a, sure)

    def test_atolyenin_kapali_gunune_dusen_bakim_ilk_acik_gune_kayar(self):
        M = filo.model(degis(KUCUK, atolye__gunler=[1], turler__0__periyodik=dict(gun=30, saat=1)))
        dolu = [d for d, k in enumerate(M["vade"]) if k]
        self.assertTrue(dolu and all((M["bas"].weekday() + d) % 7 == 0 for d in dolu))


class Girdi(unittest.TestCase):
    def test_artis_yolu(self):
        """Saha deneyinin artış kuralıyla aynıdır: %6'lık doğrusal adım, yalnız toplam yuvarlanır, yarım yukarı."""
        for ilk in range(1, 60):
            self.assertEqual([filo.beklenen_filo(ilk, 30, y) for y in range(1, 6)], [fleet(dict(toplam=ilk, filo=dict(D1=0)), y) for y in range(1, 6)])
        self.assertEqual(filo.model(ORNEK)["filo"], dict(artis_yuzde=30, sayi=[10, 11, 11, 12, 12, 13]))
        self.assertEqual(filo.model(KUCUK)["filo"], dict(artis_yuzde=30, sayi=[3, 3, 3, 4, 4, 4]))

    def test_filo_gorev_ariza_ve_bakim_ayri_girdilerdir(self):
        """Lokomotif sayısı değişmeden yalnız görev, yalnız arıza veya yalnız bakım yükü değişebilir."""
        M = filo.model(ORNEK)
        self.assertEqual([sum(g["yil"] <= y for g in M["gorevler"]) for y in range(1, 6)], [8, 9, 10, 10, 11])
        for ad, deger in (("gorevler", ORNEK["gorevler"][:-1]), ("turler__0__ariza_10000_saat", [9] * 5), ("turler__0__periyodik", dict(gun=90, saat=10))):
            self.assertEqual(filo.model(degis(ORNEK, **{ad: deger}))["filo"], M["filo"])

    def test_reddedilen_alanlar(self):
        lok, gorev, yat = KUCUK["filo"]["lokomotifler"], KUCUK["gorevler"], KUCUK["yatirimlar"][0]
        for ad, yollar in {
            "gerçek veri etiketi": dict(kaynak="saha"), "başka şema": dict(sema="filo-yatirim-2"), "fazla alan": dict(sir=1), "başka para": dict(para="EUR"),
            "eksik lokomotif": dict(filo__lokomotifler=lok[:3]), "erken katılım": dict(filo__lokomotifler__3__yil=2), "başka artış": dict(filo__artis_yuzde=60),
            "yinelenen lokomotif": dict(filo__lokomotifler=[*lok[:3], dict(lok[3], id="L1")]), "altı günlük hafta": dict(filo__lokomotifler__0__hafta=["tornali"] * 6),
            "tanımsız rutin": dict(filo__lokomotifler__0__hafta=["yok"] * 7), "tanımsız tür": dict(filo__lokomotifler__0__tur="yok"),
            "yılı gelmemiş planlı lokomotif": dict(gorevler__3__yil=2), "çifte tahsisli plan": dict(gorevler=[*gorev[:3], dict(gorev[3], plan="L3")]),
            "uygunsuz planlı lokomotif": dict(gorevler__0__gerek=["yok"]), "boş görev günü": dict(gorevler__0__gunler=[]), "sekizinci gün": dict(gorevler__0__gunler=[8]),
            "eksi tutar": dict(yatirimlar__0__tutar=-1), "ondalık tutar": dict(yatirimlar__0__tutar=1.5), "evet tutar": dict(yatirimlar__0__tutar=True),
            "kaynaksız yatırım": dict(yatirimlar=[dict(yat, hatlar=[], ekipler=[])]), "yinelenen hat": dict(yatirimlar__0__hatlar=[dict(yat["hatlar"][0], id="T1")]),
            "yinelenen yatırım": dict(yatirimlar=[yat, yat]), "sıfır devre": dict(yatirimlar__0__devre_yil=0), "tanımsız kurulum hattı": dict(yatirimlar__0__kurulum__hatlar=["T9"]),
            "kaynak ekleyen dağıtım": dict(yeniden_dagitim__degisim=[dict(tur="ekip_ekle", ekip=dict(id="E9", ad="Ek", yetki=["torna"], vardiya=["06:00", "14:00"]))]),
            "yeni lokomotifi öne alma": dict(yeniden_dagitim__degisim=[dict(tur="one_al", lokomotif="L4")]), "boş ortak kesinti": dict(stres__hatlar=[]),
            "yılı aşan kesinti": dict(stres__bas_gun=360), "yüzdesi eksik süre": dict(sure_duzeyi={"torna": [[100, 90]]}), "tanımsız süre": dict(sure_duzeyi={}),
            "beşten az arıza yılı": dict(turler__0__ariza_10000_saat=[0] * 4), "azalan onarım saati": dict(turler__0__onarim_saat_yuzde=[[12, 40], [4, 60]]),
            "geçersiz tarih": dict(baslangic="2027-02-29"), "yer sayısı": dict(atolye__yer=5), "tanımsız olay kaynağı": dict(gunluk_olay=[dict(ad="x", tur="ekip_yok", kim="E9", binde=1)]),
        }.items():
            with self.subTest(ad=ad), self.assertRaises((ValueError, KeyError, TypeError)):
                filo.model(degis(KUCUK, **yollar))
        once = copy.deepcopy(KUCUK)
        filo.model(KUCUK)
        self.assertEqual(KUCUK, once)


if __name__ == "__main__":
    unittest.main()

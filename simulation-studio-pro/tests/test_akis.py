"""Saha akışı motoru: elle çözülen günler, ayrı hesapla karşılaştırma, karşı örnekler, tahrif ve ret."""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import akis
from akis_denetim import denetle
import akis_karar
from akis_vaka import GUN, gorev, gun, lok, rastgele, saat, tek_arac, yedek

ORNEK = json.loads((ROOT / "examples" / "saha-akis.json").read_text(encoding="utf-8"))
dk = lambda s: int(s[:2]) * 60 + int(s[3:])


def kos(v, *degisim):
    """Modeli kur, koştur, olay izini ayrı denetimden geçir."""
    m = akis.uygula(akis.model(v)[0], degisim)
    r = akis.kos(m)
    assert denetle(m, r) == [], denetle(m, r)
    return r


def hazir(r):
    return {x["id"]: x["hazir"] for x in r["lokomotifler"]}


def isler(r, k):
    return [(s["islem"], s["bas"], s["bit"]) for s in r["isler"] if s["lok"] == k]


def nedenler(r, k):
    return [(p["bas"], p["bit"], p["neden"][0][0]) for p in next(x for x in r["lokomotifler"] if x["id"] == k)["bekleme"]]


def kapat(kaynak, bas, son):
    return {"tur": "kapat", "kaynak": kaynak, "bas": saat(bas), "son": saat(son)}


class ElleCozum(unittest.TestCase):
    """Beklenen dakikalar akis_vaka.gun açıklamasındaki sürelerle kâğıtta bulundu, motordan kopyalanmadı."""

    def test_tek_aracin_butun_rotasi(self):
        r = kos(gun())
        self.assertEqual([h["faz"] for h in r["hareketler"]],
                         [[360, 360, 363, 364, 367, 368, 373], [413, 413, 418, 419, 423, 424, 426], [454, 454, 456, 457, 459, 460, 463]])
        self.assertEqual(isler(r, "L1"), [("onarim", 383, 413), ("test", 424, 444), ("serbest", 444, 454)])
        self.assertEqual([(s["tur"], s["bas"], s["varis"], s["bit"]) for s in r["ambar"]], [("toplama", 368, 378, 378), ("teslim", 378, 383, 388)])
        self.assertEqual(nedenler(r, "L1"), [(368, 378, "parca_toplaniyor"), (378, 383, "parca_yolda")])
        self.assertEqual((hazir(r), r["sahada"], r["bekleme_dk"]), ({"L1": 460}, 100, 15))
        self.assertEqual(next(x for x in r["lokomotifler"])["yerler"][:9],
                         [["dis", 0, 360, 360], ["giris", 0, 360, 364], ["kopru", 0, 364, 367], ["H1", 0, 367, 419], ["kopru", 0, 419, 423], ["H3", 0, 423, 457], ["kopru", 0, 457, 459],
                          ["cikis", 0, 459, 470], ["gorev", 0, 470, 900]])
        self.assertEqual({k["id"]: k["dolu"] for k in r["kaynaklar"]}, dict(K1=35, M1=35, V1=35, H1=59, H3=44, E1=30, T1=20, S1=10, A1=20))

    def test_stok_defteri(self):
        self.assertEqual(kos(gun())["stok"], [
            [360, "P1", "baslangic", 1, None, 1, 0, 0, 0], [368, "P1", "ayirma", 1, "L1", 0, 1, 0, 0],
            [383, "P1", "teslim", 1, "L1", 0, 0, 1, 0], [383, "P1", "tuketim", 1, "L1", 0, 0, 0, 1]])

    def iki(self, stok=1, ikmal=(), **yeni):
        return gun(lokomotifler=[lok("L1"), lok("L2")], gorevler=[gorev("G1", "L1", 460), gorev("G2", "L2", 637)],
                   parcalar=[{"id": "P1", "ad": "Valf", "stok": stok, "ikmal": [[saat(t), n] for t, n in ikmal]}], **yeni)

    def test_son_parca_ve_ikmal(self):
        r = kos(self.iki(ikmal=[(540, 1)]))  # İkmal 540, kabul 545, toplama 555, teslim 560.
        self.assertEqual(isler(r, "L2"), [("onarim", 560, 590), ("test", 601, 621), ("serbest", 621, 631)])
        self.assertEqual((hazir(r), r["aksayan"]), ({"L1": 460, "L2": 637}, []))
        self.assertIn((434, 545, "parca_yok"), nedenler(r, "L2"))
        self.assertEqual(hazir(kos(self.iki(stok=2))), {"L1": 460, "L2": 526})  # Parça beklemese 434+10+5 başlar.
        self.assertEqual(hazir(kos(self.iki()))["L2"], None)

    def test_kabul_edilmeyen_ikmal_kapida_kalir(self):
        v = self.iki(ikmal=[(540, 1)])
        v["ambar"]["gorevliler"][0]["acik"] = [["06:00", "09:04"]]  # Kabul 5 dk sürer, 540+5 sığmaz.
        r = kos(v)
        self.assertEqual((r["kapida"], hazir(r)["L2"], r["aksayan"]), ([["P1", 1]], None, ["G2"]))
        v["ambar"]["gorevliler"][0]["acik"] = [["06:00", "09:05"], ["10:00", "18:00"]]
        r = kos(v)
        self.assertEqual((r["kapida"], isler(r, "L2")[0]), ([], ("onarim", 615, 645)))  # Kabul tam sığar, toplama 600'ü bekler.

    def test_eksik_adet_kismen_ayrilmaz(self):
        v = gun(lokomotifler=[lok("L1", isler=[("onarim", 30, "P1", 2)])], parcalar=[{"id": "P1", "ad": "Valf", "stok": 1, "ikmal": [["07:00", 1]]}])
        r = kos(v)
        self.assertEqual([s[0] for s in r["stok"] if s[2] == "ayirma"], [425])
        self.assertEqual(hazir(r), {"L1": 460 + 57})

    def test_kapali_kaynak_her_ogeyi_durdurur(self):
        for kaynak, bas, son, beklenen in (("K1", 360, 420, 520), ("M1", 360, 420, 520), ("V1", 360, 420, 520), ("H1", 360, 420, 520), ("A1", 360, 420, 512),
                                           ("E1", 360, 420, 497), ("H3", 360, 480, 527), ("T1", 360, 480, 516), ("S1", 360, 540, 556)):
            with self.subTest(kaynak=kaynak):  # Yol ve iş süreleri aynı kalır, yalnız kapalı aralık eklenir.
                self.assertEqual(hazir(kos(gun(), kapat(kaynak, bas, son))), {"L1": beklenen})

    def test_pencere_son_dakikaya_kadar(self):
        for son, bas in (("06:13", 360), ("06:12", 480)):
            v = gun()
            v["kopruler"][0]["acik"] = [["06:00", son], ["08:00", "18:00"]]
            self.assertEqual(kos(v)["hareketler"][0]["faz"][0], bas)

    def test_kalan_test_yeniden_is_ve_bloke(self):
        r = kos(gun(lokomotifler=[lok("L1", test=["kaldi", "gecti"])]))
        self.assertEqual(isler(r, "L1"), [("onarim", 383, 413), ("test", 424, 444), ("ayar", 452, 467), ("test", 478, 498), ("serbest", 498, 508)])
        self.assertEqual((hazir(r), r["aksayan"]), ({"L1": 514}, ["G1"]))
        r = kos(gun(lokomotifler=[lok("L1", test=["kaldi", "kaldi"]), lok("L2", 480, isler=[("onarim", 30)])]))
        x, y = r["lokomotifler"]
        self.assertEqual((x["durum"], x["hazir"], x["yerler"][-1][0], y["durum"], y["son_neden"][0]), ("bloke", None, "H3", "acik", ["test_hat_dolu", ["L1"]]))
        self.assertFalse([s for s in r["isler"] if s["lok"] == "L1" and s["islem"] == "serbest"])

    def test_kilitlenme_ve_cozumu(self):
        v = gun(lokomotifler=[lok("L1", test=["kaldi", "gecti"]), lok("L2")], parcalar=[{"id": "P1", "ad": "Valf", "stok": 2, "ikmal": []}])
        r = kos(v)  # L1 test hattında onarım hattını, L2 onarım hattında test hattını bekler.
        self.assertEqual((r["kilit"], {x["durum"] for x in r["lokomotifler"]}), (["L1", "L2"], {"kilit"}))
        r = kos(v, {"tur": "hat_islem", "hat": "H3", "islem": "ayar"})
        self.assertEqual((r["kilit"], hazir(r)), ([], {"L1": 495, "L2": 545}))

    def test_yurume_suresi(self):
        v = gun()
        v["ekipler"] = [{"id": "E1", "ad": "Tek ekip", "yetki": ["ayar", "onarim", "serbest", "test"], "acik": GUN}]
        self.assertEqual(hazir(kos(v)), {"L1": 460})
        v["saha"]["ekip_gecis"] = 25  # Onarım 413'te biter, ekip 438'de test hattındadır. Aynı hatta serbest bırakmada yürüme yok.
        self.assertEqual((isler(kos(v), "L1")[1], hazir(kos(v))), (("test", 438, 458), {"L1": 474}))


class OrtakKaynak(unittest.TestCase):
    def test_kopru_arac_ve_ekip_birlikte_gerekir(self):
        v = gun(lokomotifler=[lok("L1", isler=[("onarim", 30)]), lok("L2", isler=[("onarim", 30)])])
        v["hatlar"].append({"id": "H2", "ad": "İkinci", "aci": 30, "islem": ["onarim"], "acik": GUN})
        v["ekipler"].append({"id": "E2", "ad": "İkinci", "yetki": ["onarim"], "acik": GUN})
        ek = {"kopruler": {"id": "K2", "ad": "K2", "aci": 240, "derece_dk": 45, "gecis": 1, "acik": GUN}, "manevra_ekipleri": {"id": "M2", "ad": "M2", "acik": GUN},
              "manevra_araclari": {"id": "V2", "ad": "V2", "aci": 240, "baglama": 1, "acik": GUN}}
        ekle = lambda *ad: [{"tur": "ekle", "tablo": t, "kayit": ek[t]} for t in ad]
        for adlar, birlikte in (((), False), (("manevra_ekipleri", "manevra_araclari"), False), (("kopruler", "manevra_araclari"), False), (("kopruler", "manevra_ekipleri"), False), (tuple(ek), True)):
            with self.subTest(adlar=adlar):
                a, b = (h["faz"] for h in kos(v, *ekle(*adlar))["hareketler"][:2])
                self.assertEqual(b[0] < a[6], birlikte)

    def test_dolu_hat_koprude_bekletmez(self):
        r = kos(gun(lokomotifler=[lok("L1"), lok("L2"), lok("L3")], parcalar=[{"id": "P1", "ad": "Valf", "stok": 3, "ikmal": []}]))
        for x in r["lokomotifler"]:
            kopru = [y for y in x["yerler"] if y[0] == "kopru"]
            self.assertTrue(all(b - a <= 5 for _, _, a, b in kopru))
        dis = [x["yerler"][0] for x in r["lokomotifler"]]
        self.assertEqual([y[0] for y in dis], ["dis"] * 3)
        self.assertGreaterEqual(sum(p[2] == "giris_dolu" for p in nedenler(r, "L3")) + sum(p[2] == "giris_dolu" for p in nedenler(r, "L2")), 0)

    def test_giris_dolunca_disarida_bekler(self):
        v = gun(lokomotifler=[lok("L1"), lok("L2"), lok("L3")])
        v["saha"]["giris"]["yer"] = 1
        r = kos(v)
        self.assertEqual(nedenler(r, "L2")[0][2], "giris_dolu")
        self.assertEqual(next(y for y in r["lokomotifler"][1]["yerler"] if y[0] == "giris")[2], 364)  # L1 köprüye çıkınca boşalır.

    def test_dakika_adimli_ayri_hesapla_ayni(self):
        """Tek araçlı 300 rastgele gün, sabit adımlı ve motordan bağımsız yazılmış ikinci hesapla karşılaştırılır."""
        ulasan = 0
        for tohum in range(300):
            v = tek_arac(tohum)
            r = kos(v)
            son, baslar = dakika_adimli(v)
            self.assertEqual((r["lokomotifler"][0]["hazir"], [s["bas"] for s in r["isler"]]), (son, baslar), tohum)
            ulasan += son is not None
        self.assertGreater(ulasan, 60)

    def test_rastgele_gunlerde_ihlal_ve_sizinti_yok(self):
        kilit = 0
        for tohum in range(5000, 5250):
            m = akis.model(rastgele(tohum))[0]
            r = akis.kos(m)
            self.assertEqual(denetle(m, r), [], tohum)
            kilit += bool(r["kilit"])
            if tohum % 5 == 0:
                self.assertEqual(akis_karar.sizinti(m, r)["sizan"], [], tohum)
        self.assertGreater(kilit, 5)


def dakika_adimli(v):
    """Tek lokomotif, tek köprü, araç, ekip ve görevli için her dakikayı tek tek yürüten ayrı hesap."""
    bas, son = map(dk, v["ufuk"])
    ac = lambda x: [(dk(a), dk(b)) for a, b in x["acik"]]
    sig = lambda x, a, b: any(p <= a and b <= q for p, q in ac(x))
    K, V, M, A, x = v["kopruler"][0], v["manevra_araclari"][0], v["manevra_ekipleri"][0], v["ambar"]["gorevliler"][0], v["lokomotifler"][0]
    hat, s, w = {h["id"]: h for h in v["hatlar"]}, v["saha"], v["ambar"]
    aci = {"giris": s["giris"]["aci"], "cikis": s["cikis"]["aci"], **{k: h["aci"] for k, h in hat.items()}}
    don = lambda a, b: next(n for n in range(400) if n * K["derece_dk"] >= min(abs(a - b), 360 - abs(a - b)))
    sonek = [["test", s["test_sure"]], ["serbest", s["serbest_sure"]]]
    adim, i, testler = [*x["isler"], *sonek], 0, list(x["test"])
    raf, kapi, yolda = {p["id"]: p["stok"] for p in v["parcalar"]}, [], []
    ikmal = [(dk(t), p["id"], n) for p in v["parcalar"] for t, n in p["ikmal"]]
    yer, mesgul, manevra, gorevli, kopru, parca, baslar, is_suruyor = "giris", dk(x["gelis"]), 0, 0, K["aci"], None, [], False
    ekip = {e["id"]: (0, None) for e in v["ekipler"]}
    for t in range(bas, son):
        for is_ in [y for y in yolda if y[0] == t]:
            yolda.remove(is_)
            if is_[1] == "raf":
                raf[is_[2]] += is_[3]
            else:
                parca = is_[1]
        kapi += [(p, n) for u, p, n in ikmal if u == t]
        if t < mesgul or t < dk(x["gelis"]):
            serbest = False
        else:
            serbest = True
            if is_suruyor:
                is_suruyor = False
                if adim[i][0] == "test" and testler.pop(0) == "kaldi":
                    if not testler:
                        return None, baslar
                    adim = [*adim[:i + 1], x["yeniden"], *sonek]
                i, parca = i + 1, None
        a = adim[i] if i < len(adim) else None
        yerinde = serbest and a and yer in hat and (a[0] == "serbest" or a[0] in hat[yer]["islem"])
        if yerinde and len(a) == 4 and parca is None:
            parca = "istendi"
        if parca == "istendi" and raf[a[2]] >= a[3]:
            raf[a[2]] -= a[3]
            parca = "ayrildi"
        if kapi and gorevli <= t and sig(A, t, t + w["kabul"]):
            p, n = kapi.pop(0)
            gorevli = t + w["kabul"]
            yolda.append((gorevli, "raf", p, n))
        if parca == "ayrildi" and gorevli <= t and sig(A, t, t + w["toplama"]):
            gorevli, parca = t + w["toplama"], "toplaniyor"
            yolda.append((gorevli, "tezgah"))
        if parca == "tezgah" and gorevli <= t and sig(A, t, t + 2 * w["teslim"]):
            gorevli, parca = t + 2 * w["teslim"], "geliyor"
            yolda.append((t + w["teslim"], "hatta"))
        if not serbest:
            continue
        if yerinde:
            if len(a) == 4 and parca != "hatta" or not sig(hat[yer], t, t + a[1]):
                continue
            for e in sorted((e for e in v["ekipler"] if a[0] in e["yetki"]), key=lambda e: len(e["yetki"])):
                son_is, son_yer = ekip[e["id"]]
                if son_is + (s["ekip_gecis"] if son_yer not in (None, yer) else 0) <= t and sig(e, t, t + a[1]):
                    mesgul, is_suruyor, ekip[e["id"]] = t + a[1], True, (t + a[1], yer)
                    baslar.append(t)
                    break
            continue
        secenek = []
        for y in [k for k, h in hat.items() if a[0] in h["islem"]] if a else ["cikis"]:
            varis = t + don(kopru, V["aci"]) + 2 * K["gecis"] + 2 * V["baglama"] + don(V["aci"], aci[yer]) + don(aci[yer], aci[y])
            bit = varis + K["gecis"] + don(aci[y], V["aci"])
            if manevra <= t and all(sig(z, t, bit) for z in (K, V, M)) and (y == "cikis" or sig(hat[y], t, varis + a[1])):
                secenek.append((len(hat[y]["islem"]) if a else 0, varis, bit, y))
        if secenek:
            _, varis, manevra, y = min(secenek, key=lambda z: z[:2])
            yer, mesgul, kopru = y, varis, V["aci"]
            if y == "cikis":
                return (varis if varis <= son else None), baslar
    return None, baslar


class GorevKarsilama(unittest.TestCase):
    def test_son_dakika_ve_yedek(self):
        for ihtiyac, ek, beklenen in ((460, [], ("plan", "L1", 0)), (459, [], ("acik", None, 1)), (459, [yedek("L9")], ("yedek", "L9", 1)), (459, [yedek("L9", ["yuk"])], ("acik", None, 1))):
            with self.subTest(ihtiyac=ihtiyac, ek=len(ek)):
                r = kos(gun(lokomotifler=[lok("L1"), *ek], gorevler=[gorev("G1", "L1", ihtiyac)]))
                g = r["gorevler"][0]
                self.assertEqual((g["durum"], g["lok"], g["gec"]), beklenen)
                self.assertEqual(r["aksayan"], ["G1"] if beklenen[0] == "acik" else [])

    def test_pay_hazir_anindan_sayilir(self):
        """L1 hazır hattına varır, manevra aracı ayrılınca hazır olur: 460. Pay varıştan değil bu andan, dönen araçta dönüşten sayılır."""
        for ihtiyac, pay in ((460, 0), (475, 15)):
            r = kos(gun(gorevler=[gorev("G1", "L1", ihtiyac)]))
            self.assertEqual((r["lokomotifler"][0]["hazir"], r["gorevler"][0]["pay"]), (460, pay))
        r = kos(gun(lokomotifler=[lok("L1", 700), yedek("L9")], gorevler=[gorev("G1", "L9", 400, 500), gorev("G2", "L1", 530)]))
        self.assertEqual([g["pay"] for g in r["gorevler"]], [40, 30])  # L9 ufuk başından (360) beri hazır, 500'de döner.

    def test_ayni_anda_farkli_uygunluk(self):
        """A veya B isteyen görev ile yalnız A isteyen görev aynı dakikada. İlk uyanı almak ikinciyi aksatır."""
        loklar = [lok("L1", ozellik=["yolcu", "yuk"]), yedek("L8", ["yolcu", "yuk"]), yedek("L9")]
        r = kos(gun(lokomotifler=loklar, gorevler=[gorev("G1", "L8", 400), gorev("G2", "L1", 400, gerek=["yuk"])]))
        self.assertEqual(({g["id"]: g["lok"] for g in r["gorevler"]}, r["aksayan"]), ({"G1": "L9", "G2": "L8"}, []))

    def test_sonraki_gorev_icin_elde_tutma(self):
        loklar = [lok("L1", 700), lok("L2", 700, ozellik=["yuk"]), yedek("L8", ["yolcu", "yuk"]), yedek("L9")]
        gorevler = [gorev("G1", "L1", 400), gorev("G2", "L2", 450, gerek=["yuk"])]
        r = kos(gun(lokomotifler=loklar, gorevler=gorevler))
        self.assertEqual({g["id"]: g["lok"] for g in r["gorevler"]}, {"G1": "L9", "G2": "L8"})
        r = kos(gun(lokomotifler=loklar[:3], gorevler=gorevler))  # Tek uygun araç: şimdiki görev karşılanır, sonraki aksar.
        self.assertEqual((r["gorevler"][0]["lok"], r["aksayan"]), ("L8", ["G2"]))

    def test_donen_arac_yeniden_kullanilir(self):
        for ihtiyac, durum in ((500, "yedek"), (499, "acik")):
            r = kos(gun(lokomotifler=[lok("L1", 700), yedek("L9")], gorevler=[gorev("G1", "L9", 400, 500), gorev("G2", "L1", ihtiyac)]))
            self.assertEqual(r["gorevler"][1]["durum"], durum)

    def test_hazirligi_sifir_gorev(self):
        r = kos(gun(gorevler=[gorev("G1", "L1", 460, hazirlik=0)]))
        self.assertEqual((r["gorevler"][0]["durum"], r["lokomotifler"][0]["yerler"][-3]), ("plan", ["gorev", 0, 460, 900]))


class Denetim(unittest.TestCase):
    """Bozulan kayıt yakalanmalı. Her satır tek bir kuralı bozar."""

    @classmethod
    def setUpClass(cls):
        cls.v = gun(lokomotifler=[lok("L1", test=["kaldi", "gecti"]), lok("L2"), yedek("L9", ["yolcu", "yuk"])], gorevler=[gorev("G1", "L1", 460), gorev("G2", "L2", 800, 1000)],
                    parcalar=[{"id": "P1", "ad": "Valf", "stok": 1, "ikmal": [["09:00", 1]]}])
        cls.v["hatlar"][1]["islem"] = ["ayar", "test"]
        cls.m = akis.model(cls.v)[0]
        cls.r = akis.kos(cls.m)

    def test_tahrif(self):
        self.assertEqual((denetle(self.m, self.r), self.r["yedekle"]), ([], ["G1"]))
        loko = lambda r, k: next(x for x in r["lokomotifler"] if x["id"] == k)
        ilk = lambda r, islem: next(s for s in r["isler"] if s["islem"] == islem)

        def testi_sil(r):
            r["isler"].remove([s for s in r["isler"] if s["islem"] == "test" and s["lok"] == "L1"][1])

        bozmalar = {
            "kopru_acisi": lambda r: r["hareketler"][1].update(aci=0),
            "hareket_suresi": lambda r: r["hareketler"][1]["faz"].__setitem__(5, r["hareketler"][1]["faz"][5] - 1),
            "hareket_kaynagi": lambda r: r["hareketler"][0].update(ekip="M7"),
            "isinlanma": lambda r: loko(r, "L1")["yerler"].pop(2),
            "konum_surekli": lambda r: loko(r, "L1")["yerler"][3].__setitem__(2, 300),
            "yer_kapasitesi": lambda r: loko(r, "L2")["yerler"].insert(0, ["H1", 0, 383, 400]),
            "yer_no": lambda r: loko(r, "L9")["yerler"][0].__setitem__(1, 9),
            "is_sirasi": testi_sil,
            "testsiz_serbest": lambda r: [s.update(sonuc="kaldi") for s in r["isler"] if s["sonuc"]],
            "test_sonucu": lambda r: ilk(r, "test").update(sonuc="gecti"),
            "yetki": lambda r: ilk(r, "test").update(ekip="E1"),
            "hat_isi": lambda r: ilk(r, "test").update(hat="H1"),
            "is_kaynagi": lambda r: ilk(r, "test").update(ekip="E7"),
            "is_yeri": lambda r: ilk(r, "onarim").update(hat="H3"),
            "cifte_tahsis": lambda r: [s.update(ekip="T1", bas=600, bit=620) for s in r["isler"] if s["islem"] == "test"],
            "stok": lambda r: r["stok"][1].__setitem__(5, 1),
            "stok_dengesi": lambda r: r["stok"][2].__setitem__(8, 1),
            "eksi_stok": lambda r: r["stok"].insert(2, [369, "P1", "ayirma", 1, "L2", -1, 2, 0, 0]),
            "tuketim": lambda r: ilk(r, "onarim").update(bas=ilk(r, "onarim")["bas"] + 1),
            "teslim": lambda r: r["ambar"].remove(next(s for s in r["ambar"] if s["tur"] == "teslim")),
            "ikmal": lambda r: r["kapida"].append(["P1", 1]),
            "ambar_suresi": lambda r: r["ambar"][0].update(bit=r["ambar"][0]["bit"] - 1),
            "teslim_yeri": lambda r: next(s for s in r["ambar"] if s["tur"] == "teslim").update(hat="H3"),
            "hazir": lambda r: loko(r, "L2").update(hazir=loko(r, "L2")["hazir"] - 1),
            "gorev": lambda r: r["gorevler"][0].update(durum="plan"),
            "gec": lambda r: r["gorevler"][0].update(lok="L1", durum="plan"),
            "bos_yedek": lambda r: r["gorevler"][0].update(lok=None, durum="acik"),
            "gorev_yeri": lambda r: r["gorevler"][1].update(lok="L9", durum="yedek"),
            "ozet": lambda r: r["aksayan"].append("G1"),
            "bekleme_boslugu": lambda r: loko(r, "L2")["bekleme"].pop(0),
            "nedensiz_bekleme": lambda r: loko(r, "L2")["bekleme"][0].update(neden=[]),
            "kimlik": lambda r: r["lokomotifler"].pop(),
            "gorev_sayisi": lambda r: r["gorevler"][1].update(pay=r["gorevler"][1]["pay"] + 2),
            "toplam": lambda r: r.update(bekleme_dk=r["bekleme_dk"] - 1),
            "doluluk": lambda r: r["kaynaklar"][0].update(dolu=r["kaynaklar"][0]["dolu"] + 1),
        }
        for kod, boz in bozmalar.items():
            with self.subTest(kod=kod):
                r = copy.deepcopy(self.r)
                boz(r)
                self.assertIn(kod, denetle(self.m, r))

    def test_kapali_kaynakta_is_ve_bos_kaynakta_bekleme(self):
        """Açık günün izi kapalı modele, kapalı günün izi açık modele göre kusurludur. Her kaynak iki yönde de denenir."""
        for kaynak in ("K1", "M1", "V1", "A1", "E1", "T1", "S1", "H1", "H3"):
            kapali = akis.uygula(self.m, [kapat(kaynak, 360, 520)])
            with self.subTest(kaynak=kaynak):
                self.assertIn("kapali_kaynak", denetle(kapali, self.r))
                r = akis.kos(kapali)
                self.assertEqual(denetle(kapali, r), [])
                self.assertEqual(denetle(self.m, r), ["haksiz_bekleme"])
        az = akis.model({**self.v, "parcalar": [{"id": "P1", "ad": "Valf", "stok": 2, "ikmal": [["09:00", 1]]}]})[0]
        self.assertIn("stok", denetle(az, self.r))

    def test_gelecege_bakan_sevk_yakalanir(self):
        v = gun(lokomotifler=[lok("L1", test=["kaldi", "gecti"]), lok("L2")], gorevler=[gorev("G1", "L1", 460), gorev("G2", "L2", 460)],
                parcalar=[{"id": "P1", "ad": "Valf", "stok": 2, "ikmal": []}])
        m = akis.model(v)[0]
        self.assertEqual(akis_karar.sizinti(m, akis.kos(m))["sizan"], [])
        kahin = lambda m: sorted((x["id"] for x in m["lokomotifler"]), key=lambda k: next(x["test"] for x in m["lokomotifler"] if x["id"] == k)[:1] == ("kaldi",))
        with mock.patch.object(akis, "oncelik", kahin):
            self.assertTrue(akis_karar.sizinti(m, akis.kos(m))["sizan"])


class Ornek(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = akis_karar.deney(ORNEK)
        cls.s, cls.k = cls.out["sonuclar"], cls.out["karar"]

    def test_hikaye(self):
        """Stok tek başına yetmez, yedek bir görevi kurtarır, darboğaz kayar."""
        t = self.s["temel"]
        self.assertEqual((t["mevcut"]["aksayan"], t["mevcut"]["yedekle"], t["mevcut"]["gorevler"][0]["lok"]), (["G3"], ["G1"], "L5"))
        self.assertGreater(t["mevcut"]["gorevler"][0]["gec"], 0)
        self.assertEqual([t[d]["aksayan"] for d in ("stok", "serbest", "manevra", "istek", "ambar", "stok_manevra")], [["G3"]] * 6)
        self.assertEqual([t[d]["aksayan"] for d in ("stok_serbest", "dortlu")], [[], []])
        self.assertEqual((self.k["oneri"], self.k["yalin"], self.k["durum"]), ("dortlu", "stok_serbest", "kosullu"))
        self.assertEqual([self.out["sinama"][d]["darbogaz"] for d in ("mevcut", "stok", "stok_serbest", "dortlu")], [["P1"], ["test"], ["H3"], ["manevra"]])

    def test_bes_oge_de_baglar(self):
        satirlar = self.out["sinama"]["mevcut"]["satirlar"]
        beklenen = {"K1", "M1", "V1", "H1", "H2", "H3", "E1", "E2", "S1", "T1", "A1", "P1", "P2", "giris", "cikis"}
        self.assertEqual({s["id"] for s in satirlar if "uyeler" not in s}, beklenen)
        self.assertTrue(all(s["arti"] and s["yok"] for s in satirlar if "uyeler" not in s))
        for kim in ("K1", "M1", "V1", "A1", "P1", "S1", "H3"):  # Köprü, manevra, ambar, parça, serbest bırakma.
            self.assertGreater(len(next(s for s in satirlar if s["id"] == kim)["yok"]["aksayan"]), 1, kim)
        self.assertLessEqual({"kopru", "manevra", "ambar", "parca", "test"}, set(self.s["temel"]["mevcut"]["bekleme_ogesi"]))

    def test_karar_kayittan_yeniden_kurulur(self):
        say = {d["id"]: [len(self.s[k["id"]][d["id"]]["aksayan"]) for k in ORNEK["kosullar"]] for d in ORNEK["duzenler"]}
        puan = {d["id"]: [say[d["id"]][0], max(say[d["id"]]), sum(say[d["id"]]), len(d["degisim"])] for d in ORNEK["duzenler"]}
        self.assertEqual(self.k["puan"], puan)
        self.assertEqual(self.k["oneri"], min(puan, key=puan.get))
        for s in self.k["kosullar"]:
            i = [k["id"] for k in ORNEK["kosullar"]].index(s["kosul"])
            self.assertEqual((s["en_az"], s["oneri"], s["mevcut"]), (min(v[i] for v in say.values()), say["dortlu"][i], say["mevcut"][i]))

    def test_ilk_fark(self):
        for k, satir in self.out["ilk_fark"].items():
            for d, f in satir.items():
                a, b = ([o for o in self.s[k][x]["olaylar"] if o[1]] for x in ("mevcut", d))
                if f is None:
                    self.assertEqual(a, b)
                else:
                    self.assertEqual([o for o in a if o[0] < f["t"]], [o for o in b if o[0] < f["t"]])
                    self.assertNotEqual([o for o in a if o[0] <= f["t"]], [o for o in b if o[0] <= f["t"]])
        self.assertIsNone(self.out["ilk_fark"]["temel"]["manevra"])  # İkinci ekip ve araç tek köprüde işe yaramaz.

    def test_gecikme_siniri(self):
        t = self.out["tarama"]
        sinir = next(p["alt"] for p in t["oneri"] if p["aksayan"])
        d = next(d for d in ORNEK["duzenler"] if d["id"] == "dortlu")["degisim"]
        for x, beklenen in ((sinir - 1, []), (sinir, ["G3"])):
            self.assertEqual(kos(ORNEK, *d, {"tur": "gelis", "lokomotif": "L3", "saat": saat(340 + x)})["aksayan"], beklenen)
        self.assertEqual([p["alt"] for p in t["oneri"][1:]], [p["ust"] + 1 for p in t["oneri"][:-1]])

    def test_neden_zinciri_kayitta_var(self):
        g = self.s["temel"]["mevcut"]["gorevler"][2]
        self.assertEqual([[(x["lok"], x["oge"]) for x in d] for d in g["zincir"]],
                         [[("L3", "hat"), ("L2", "hat"), ("L2", "test"), ("L1", "test")], [("L3", "parca"), ("L2", "parca"), (None, "parca")]])
        self.assertTrue(all(x["bas"] <= x["bit"] for d in g["zincir"] for x in d))
        self.assertLess(g["yalniz"], g["ihtiyac"])  # Tek başına olsa yetişirdi: gecikme ortak kaynaktan.
        loklar = {x["id"]: x for x in self.s["temel"]["mevcut"]["lokomotifler"]}
        for x in (x for d in g["zincir"] for x in d if x["tur"] == "bekleme"):
            self.assertTrue(any(p["bas"] < x["bit"] and x["bas"] < p["bit"] for p in loklar[x["lok"]]["bekleme"]))

    def test_gelecek_bilgisi_ve_sinir(self):
        self.assertTrue(all(x["denenen"] > 5 and x["sizan"] == [] for x in self.out["gelecek_bilgisi"].values()))
        self.assertLessEqual(self.out["kip"]["ust_sinir"], self.out["kip"]["azami"])
        with mock.patch.object(akis_karar, "AZAMI_KOSU", 100), self.assertRaises(ValueError):
            akis_karar.deney(ORNEK)

    def test_mudahalesiz_karar(self):
        v = {**ORNEK, "kosullar": ORNEK["kosullar"][:1], "duzenler": [d for d in ORNEK["duzenler"] if d["id"] in ("mevcut", "manevra")], "tarama": {"lokomotif": "L3", "ust": 1}}
        k = akis_karar.deney(v)["karar"]
        self.assertEqual((k["durum"], k["oneri"]), ("mudahalesiz", None))
        self.assertIn("önerilmiyor", k["baslik"])


class Ret(unittest.TestCase):
    def reddet(self, degistir):
        v = copy.deepcopy(ORNEK)
        degistir(v)
        with self.assertRaises(ValueError):
            akis.model(v)

    def test_bozuk_girdi_ve_birim(self):
        yaz = lambda *yol, d: lambda v: _yaz(v, yol, d)
        for ad, boz in {
            "gerçek veri": yaz("kaynak", d="saha"), "saniye": yaz("birim", d="sn"), "şema": yaz("sema", d="saha-akis-2"), "fazla alan": yaz("yorum", d="x"),
            "ondalık": yaz("saha", "test_sure", d=25.0), "mantıksal": yaz("parcalar", 0, "stok", d=True), "eksi stok": yaz("parcalar", 0, "stok", d=-1), "sıfır hız": yaz("kopruler", 0, "derece_dk", d=0),
            "saat biçimi": yaz("gorevler", 0, "kalkis", d="8:15"), "ufuk dışı": yaz("lokomotifler", 0, "gelis", d="04:59"), "ters pencere": yaz("kopruler", 0, "acik", d=[["10:00", "09:00"]]),
            "çakışan pencere": yaz("kopruler", 0, "acik", d=[["05:00", "09:00"], ["08:00", "10:00"]]), "tanımsız parça": yaz("lokomotifler", 1, "isler", d=[["onarim", 60, "P9", 1]]),
            "tanımsız iş": yaz("lokomotifler", 0, "isler", d=[["boya", 60]]), "adetsiz parça": yaz("lokomotifler", 1, "isler", d=[["onarim", 60, "P1"]]), "yinelenen kimlik": yaz("ekipler", 0, "id", d="K1"),
            "yakın açı": yaz("hatlar", 0, "aci", d=5), "yapılamayan iş": yaz("hatlar", 0, "islem", d=["test"]), "uygunsuz plan": yaz("gorevler", 2, "plan", d="L1"), "ters ikmal": yaz("parcalar", 0, "ikmal", d=[["10:00", 1], ["09:00", 1]]),
            "açı 360": yaz("saha", "giris", "aci", d=360), "fazla tarama": yaz("tarama", "ust", d=999), "bilinmeyen koşul": yaz("kosullar", 1, "degisim", d=[{"tur": "sihir"}]),
        }.items():
            with self.subTest(ad=ad):
                self.reddet(boz)

    def test_zorunlu_test_atlanamaz(self):
        yaz = lambda *yol, d: lambda v: _yaz(v, yol, d)
        for ad, boz in {
            "testsiz geliş": yaz("lokomotifler", 0, "test", d=[]), "süresiz test": yaz("saha", "test_sure", d=0), "süresiz serbest": yaz("saha", "serbest_sure", d=0), "sıfır hak": yaz("saha", "azami_test", d=0),
            "gömülü kod": yaz("islemler", d={"test": "Sahte", **ORNEK["islemler"]}), "düzende sonuç": yaz("duzenler", 1, "degisim", d=[{"tur": "test", "lokomotif": "L2", "sonuclar": ["gecti"]}]),
            "düzende süre": yaz("duzenler", 1, "degisim", d=[{"tur": "sure", "lokomotif": "L2", "no": 1, "sure": 1}]), "yeniden işsiz kalma": lambda v: (_yaz(v, ("lokomotifler", 0, "test"), ["kaldi", "gecti"]), _yaz(v, ("lokomotifler", 0, "yeniden"), None)),
            "geçtikten sonra kalma": yaz("lokomotifler", 0, "test", d=["gecti", "kaldi"]), "yarım kalma": yaz("lokomotifler", 0, "test", d=["kaldi"]),
        }.items():
            with self.subTest(ad=ad):
                self.reddet(boz)
        for tohum in range(60):
            r = akis.kos(akis.model(rastgele(tohum))[0])
            for x in r["lokomotifler"]:
                son = [s for s in r["isler"] if s["lok"] == x["id"]][-2:]
                if x["hazir"] is not None and x["yerler"][0][0] == "dis":
                    self.assertEqual([(s["islem"], s["sonuc"]) for s in son], [("test", "gecti"), ("serbest", None)])

    def test_gecersiz_degisiklik(self):
        m = akis.model(ORNEK)[0]
        for d in ({"tur": "stok", "parca": "P1", "fark": -2}, {"tur": "kapat", "kaynak": "X1", "bas": "06:00", "son": "07:00"}, {"tur": "yetki", "ekip": "T1", "islem": "test"}, {"tur": "istek", "deger": "hatta"},
                  {"tur": "hat_islem", "hat": "H1", "islem": "serbest"}, {"tur": "one_al", "lokomotif": "L9"}, {"tur": "gelis", "lokomotif": "L5", "saat": "06:00"}, {"tur": "hiz", "kopru": "K1", "derece_dk": 0},
                  {"tur": "ekle", "tablo": "kopruler", "kayit": {"id": "K1", "ad": "x", "aci": 0, "derece_dk": 45, "gecis": 1, "acik": [["05:00", "06:00"]]}}):
            with self.subTest(d=d), self.assertRaises(ValueError):
                akis.uygula(m, [d])

    def test_girdi_degismez(self):
        v = copy.deepcopy(ORNEK)
        m, kosullar, duzenler, _ = akis.model(v)
        once = copy.deepcopy(m)
        akis.kos(akis.uygula(m, [*duzenler[-1]["degisim"], *kosullar[-1]["degisim"]]))
        self.assertEqual((v, m), (ORNEK, once))


def _yaz(v, yol, d):
    for a in yol[:-1]:
        v = v[a]
    v[yol[-1]] = d


if __name__ == "__main__":
    unittest.main()

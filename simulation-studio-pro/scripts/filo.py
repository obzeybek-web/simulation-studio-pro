"""Beş yıl boyunca büyüyen filoyu gün gün yürütür.

Günün çizelgesi, önceliği ve görev tahsisi rota.py'dedir. Seferdeki arıza ve gün içi yeniden dağıtım rams.py'dedir.
Bu dosya yıldan yıla değişen filoyu, görevleri, haftalık rutinleri ve atölyeyi yönetir. Arıza eşikleri, atölye sırası
ve yarım kalan iş yıl sınırında silinmez. Bir geleceğin bütün dış koşulları plandan önce üretilir.
"""
from collections import Counter
from datetime import timedelta
from heapq import heapify, heappop, heappush
from itertools import product
from math import inf, log
from random import Random

import rams
import rota
from horizon import gerekli, takvim
from rota import alanlar, aralik, dizi, tam, yazi

SURUM = "filo-1.1"
GUN_DK = 1440
YIL = 5
SINIR = dict(lokomotif=16, gorev=14, hat=8, ekip=10, yatirim=3, islem=4)
AZAMI_COZUM = 60_000  # İşçi başına saklanan benzersiz çizelge. Aşılınca boşaltılır, sonuç değişmez.
IZ_GUNU = 2  # Sahnede gösterilen hafta içi gün: çarşamba. Eksik haftada ona en yakın gün.
SAYIM = ("aksayan", "yedekle", "ariza", "onarim_dk", "periyodik", "hizmet_dk", "bekleme_dk", "acik_is", "devreden_rutin")
NEDENLER = ("gec", "atolye", "ariza")
KURALLAR = [
    "Her gün, o günün hatları, ekipleri ve lokomotifleriyle rota deneyinin çizelge ve tahsis kuralıyla çözülür.",
    "Zamanında hazır uygun yedek varsa görev aksamış sayılmaz. İhtiyaç saatinden bir dakika geç kalan aksar.",
    "Seferde arıza ayrı sayılır. Lokomotif çekilir, atölye sırasına girer, kalan görevler aynı gün yeniden dağıtılır.",
    "Atölyede her yerde bir iş yapılır. İşler geliş sırasıyla başlar, gece durur, ertesi iş günü kaldığı yerden sürer.",
    "Arızalı lokomotifin gelişi çekilip atölyeye vardığı andır. Çekilirken ondan önce gelen iş onu beklemeden başlar.",
    "Periyodik bakım günü gelen lokomotif gün başında atölye sırasına girer ve işi bitene kadar göreve verilmez.",
    "O gün bitmeyen rutin adımı silinmez, lokomotifin ertesi günkü rutinine eklenir.",
    "Yıl değişince arıza eşikleri, atölye sırası, yarım kalan iş ve bitmeyen rutin aynen devreder.",
    "Ömrü dolan yatırımın hattı, ekibi ve atölye yeri yıl başında birlikte çıkar. Oradaki yarım iş boş yere, yoksa sıranın başına geçer.",
    "Aynı gün aynı işlemin bütün adımları tek süre düzeyini paylaşır. Düzey gün başında çekilir.",
    "Bütün planlar aynı gelecekte aynı süreleri, kesintileri, arıza eşiklerini ve onarım sürelerini görür. "
    "Eşik hizmet saatiyle dolar, bu yüzden arızanın günü plana göre değişebilir.",
]


# --- Girdi -----------------------------------------------------------------

def hafta_gunleri(v):
    dizi(v, 1, 7)
    for g in v:
        tam(g, 1, 7, "Hafta günü")
    gerekli(v == sorted(set(v)), "Hafta günleri artan ve tekil olmalı.")
    return frozenset(g - 1 for g in v)


def hat_oku(h, islemler, ufuk):
    alanlar(h, "id ad islem acik")
    gerekli(type(h["islem"]) is str and h["islem"] in islemler, "Hattın işlemi tanımsız.")
    return dict(id=rota.kimlik(h["id"]), ad=yazi(h["ad"]), islem=h["islem"], acik=(aralik(h["acik"], ufuk),))


def yuzdeli(v, alt, ust, en_cok, ad):
    """[[değer, yüzde], …] artan değerler, toplam yüzde 100."""
    sonuc = []
    for x in dizi(v, 1, en_cok):
        dizi(x, 2, 2)
        sonuc.append((tam(x[0], alt, ust, ad), tam(x[1], 1, 100, ad + " yüzdesi")))
    degerler = [a for a, _ in sonuc]
    gerekli(sum(p for _, p in sonuc) == 100 and degerler == sorted(set(degerler)), f"{ad} artmalı, yüzdeler 100 etmeli.")
    return sonuc


def beklenen_filo(ilk, yuzde, yil):
    """Doğrusal artış yolu. Toplam yüzde beş yıla eşit bölünür, yalnız sonuç en yakına, yarım yukarı yuvarlanır."""
    return (2 * ilk * (100 * YIL + yuzde * yil) + 100 * YIL) // (200 * YIL)


def filo_oku(v, turler, rutinler, ufuk):
    alanlar(v, "artis_yuzde lokomotifler")
    loklar = []
    for x in dizi(v["lokomotifler"], 1, SINIR["lokomotif"]):
        alanlar(x, "id tur yil gelis hafta faz")
        gerekli(type(x["tur"]) is str and x["tur"] in turler, "Lokomotif türü tanımsız.")
        gelis = rota.dakika(x["gelis"])
        gerekli(ufuk[0] <= gelis < ufuk[1], "Geliş ufkun dışında.")
        hafta = dizi(x["hafta"], 7, 7)
        gerekli(all(r is None or type(r) is str and r in rutinler for r in hafta), "Haftalık rutin tanımsız.")
        t = turler[x["tur"]]
        loklar.append(dict(id=rota.kimlik(x["id"]), tur=x["tur"], ad=t["ad"], ozellik=t["ozellik"], yil=tam(x["yil"], 0, YIL, "Katılım yılı"),
                           gelis=gelis, hafta=tuple(hafta), faz=tam(x["faz"], 0, 366, "Bakım fazı")))
    loklar = rota.kimlikler(loklar)
    yuzde, sayi = tam(v["artis_yuzde"], 0, 100, "Filo artışı"), [sum(x["yil"] <= y for x in loklar) for y in range(YIL + 1)]
    gerekli(sayi[0] and sayi == [beklenen_filo(sayi[0], yuzde, y) for y in range(YIL + 1)],
            "Lokomotif katılım yılları yazılan toplam artış yoluyla uyuşmuyor.")
    return loklar, dict(artis_yuzde=yuzde, sayi=sayi)


def gorev_oku(v, loklar, ozellikler, ufuk):
    """Görev planı lokomotif sayısından ayrı bir girdidir. Her görevin başladığı yıl ve hafta günleri yazılır."""
    gorevler, lok = [], {x["id"]: x for x in loklar}
    for g in dizi(v, 1, SINIR["gorev"]):
        alanlar(g, "id ad yil gunler kalkis donus hazirlik gerek plan")
        kalkis, donus = aralik([g["kalkis"], g["donus"]], ufuk)
        ihtiyac = kalkis - tam(g["hazirlik"], 0, 240, "Hazırlık")
        yil, gerek = tam(g["yil"], 1, YIL, "Görev yılı"), rota.secili(g["gerek"], ozellikler, True)
        gerekli(ihtiyac >= ufuk[0], "Hazırlık ufuktan önce başlıyor.")
        gerekli(type(g["plan"]) is str and g["plan"] in lok, "Planlı lokomotif tanımsız.")
        gerekli(lok[g["plan"]]["yil"] <= yil and set(gerek) <= set(lok[g["plan"]]["ozellik"]), "Planlı lokomotif o yıl yok veya uygun değil.")
        gorevler.append(dict(id=rota.kimlik(g["id"]), ad=yazi(g["ad"]), kalkis=kalkis, donus=donus, ihtiyac=ihtiyac, gerek=gerek,
                             plan=g["plan"], yil=yil, gunler=hafta_gunleri(g["gunler"])))
    gorevler = sorted(rota.kimlikler(gorevler), key=lambda g: g["kalkis"])
    for i, a in enumerate(gorevler):
        for b in gorevler[i + 1:]:
            gerekli(a["plan"] != b["plan"] or not a["gunler"] & b["gunler"] or not rota.kesisir(a, b), "Planda çifte tahsis var.")
    return gorevler


def yatirim_oku(v, temel, atolye_yeri):
    """Bir kez verilebilen sipariş. null, sıfır değil bilinmiyor demektir. omur_yil fiziksel hizmet yılıdır, amortisman süresi değildir."""
    alanlar(v, "id ad kisa tutar omur_yil devre_yil yillik_gider hatlar ekipler atolye_yer kurulum")
    hatlar = None if v["hatlar"] is None else [hat_oku(h, temel["islemler"], temel["ufuk"]) for h in dizi(v["hatlar"], 0, 3)]
    ekipler = None if v["ekipler"] is None else [rota.ekip_oku(e, temel["islemler"], temel["ufuk"]) for e in dizi(v["ekipler"], 0, 3)]
    yer = None if v["atolye_yer"] is None else tam(v["atolye_yer"], 0, 3, "Atölye yeri")
    gerekli(None in (hatlar, ekipler, yer) or hatlar or ekipler or yer, "Yatırım en az bir kaynak eklemeli.")
    k = alanlar(v["kurulum"], "gun hatlar bas son atolye_yer")
    kurulum = dict(gun=tam(k["gun"], 0, 90, "Kurulum günü"), hatlar=[h for h in dizi(k["hatlar"], 0, 8)],
                   pencere=aralik([k["bas"], k["son"]], temel["ufuk"]), yer=tam(k["atolye_yer"], 0, atolye_yeri, "Kurulumda kapanan yer"))
    gerekli(all(type(h) is str and rota.bul(temel, "hatlar", h) for h in kurulum["hatlar"]), "Kurulumda kapanan hat tanımsız.")
    return dict(id=rams.kod(v["id"]), ad=yazi(v["ad"]), kisa=yazi(v["kisa"]), devre=tam(v["devre_yil"], 1, YIL, "Devreye girme yılı"),
                hatlar=hatlar, ekipler=ekipler, yer=yer, kurulum=kurulum, omur=tam(v["omur_yil"], 1, 60, "Ömür"),
                tutar=para(v["tutar"]), gider=para(v["yillik_gider"]))


def para(v):
    """TL tam sayı. null bilinmiyor demektir, sıfır sayılmaz."""
    return None if v is None else tam(v, 0, 10**9, "Tutar")


def model(veri):
    """Ham JSON sözleşmesini doğrula, iç modele çevir. Gerçek veri etiketi ve eksik alan reddedilir."""
    alanlar(veri, "sema kaynak para baslangic fiyat_yili iskonto_bp tohum tekrar teyit duyarlilik ufuk gecis teslim_adimi islemler "
                  "ozellikler rutinler turler filo gorevler hatlar ekipler atolye sure_duzeyi gunluk_olay yeniden_dagitim "
                  "yatirimlar butce hizmet stres maliyet")
    gerekli((veri["sema"], veri["kaynak"], veri["para"]) == ("filo-yatirim-1", "sentetik", "TL"),
            "Yalnız sentetik filo-yatirim-1 girdisi ve TL kabul edilir.")
    bas = rams.tarih(veri["baslangic"])
    donemler = takvim(bas)
    ufuk = aralik(veri["ufuk"], (0, GUN_DK))
    islemler = rota.sozluk(veri["islemler"], SINIR["islem"])
    ozellikler = rota.sozluk(veri["ozellikler"], 8)
    hatlar = rota.kimlikler([hat_oku(h, islemler, ufuk) for h in dizi(veri["hatlar"], 1, SINIR["hat"])])
    ekipler = rota.kimlikler([rota.ekip_oku(e, islemler, ufuk) for e in dizi(veri["ekipler"], 1, SINIR["ekip"])])

    gerekli(type(veri["rutinler"]) is dict and 1 <= len(veri["rutinler"]) <= 8, "Rutin sayısı sınır dışında.")
    rutinler = {}
    for k, r in veri["rutinler"].items():
        alanlar(r, "ad adimlar")
        adimlar = []
        for adim in dizi(r["adimlar"], 1, 6):
            dizi(adim, 2, 2)
            gerekli(type(adim[0]) is str and adim[0] in islemler, "Rutin işlemi tanımsız.")
            adimlar.append((adim[0], tam(adim[1], 1, 720, "Süre")))
        rutinler[rams.kod(k)] = dict(ad=yazi(r["ad"]), adimlar=tuple(adimlar))
    turler = {}
    for t in dizi(veri["turler"], 1, 6):
        alanlar(t, "id ad ozellik ariza_10000_saat periyodik onarim_saat_yuzde")
        gerekli(rams.kod(t["id"]) not in turler, "Yinelenen tür.")
        p = alanlar(t["periyodik"], "gun saat")
        turler[t["id"]] = dict(
            ad=yazi(t["ad"]), ozellik=rota.secili(t["ozellik"], ozellikler, True),
            hiz=[tam(x, 0, 5000, "Arıza varsayımı") for x in dizi(t["ariza_10000_saat"], YIL, YIL)],
            periyot=tam(p["gun"], 7, 3660, "Bakım aralığı"), periyodik_dk=60 * tam(p["saat"], 0, 240, "Bakım süresi"),
            onarim=yuzdeli(t["onarim_saat_yuzde"], 1, 720, 8, "Onarım saati"))
    loklar, filo = filo_oku(veri["filo"], turler, rutinler, ufuk)
    gorevler = gorev_oku(veri["gorevler"], loklar, ozellikler, ufuk)

    a = alanlar(veri["atolye"], "ad yer vardiya gunler cekme")
    atolye = dict(ad=yazi(a["ad"]), yer=tam(a["yer"], 1, 4, "Atölye yeri"), vardiya=aralik(a["vardiya"], ufuk),
                  gunler=hafta_gunleri(a["gunler"]), cekme=tam(a["cekme"], 0, 720, "Çekme"))
    sure = veri["sure_duzeyi"]
    gerekli(type(sure) is dict and set(sure) == set(islemler), "Her işlem için süre düzeyi gerekli.")
    sure = {k: yuzdeli(sure[k], 20, 300, 3, "Süre düzeyi") for k in islemler}

    temel = dict(ufuk=ufuk, gecis=tam(veri["gecis"], 0, 120, "Geçiş"), islemler=islemler, ozellikler=ozellikler, hatlar=hatlar, ekipler=ekipler,
                 lokomotifler=[dict(id=x["id"], ad=x["ad"], ozellik=x["ozellik"], gelis=x["gelis"], rota=(), goreve=True) for x in loklar],
                 gorevler=gorevler, one=())
    d = alanlar(veri["yeniden_dagitim"], "ad kisa degisim yillik_gider")
    degisim = dizi(d["degisim"], 1, 6)
    gerekli(all(type(x) is dict and x.get("tur") in ("vardiya", "yetki", "one_al") for x in degisim),
            "Yeniden dağıtım yeni kaynak eklemez. Yalnız vardiya, yetki ve öncelik değişir.")
    gerekli(all(x["tur"] != "one_al" or any(k["id"] == x.get("lokomotif") and k["yil"] == 0 for k in loklar) for x in degisim),
            "Öne alınan lokomotif başlangıç filosunda olmalı.")
    vardiya_boyu = lambda m: {e["id"]: e["vardiya"][1] - e["vardiya"][0] for e in m["ekipler"]}
    once, sonra = vardiya_boyu(temel), vardiya_boyu(rota.uygula(temel, degisim))
    gerekli(all(sonra[k] <= v for k, v in once.items()),
            "Yeniden dağıtım vardiyayı uzatamaz, bu ek işgücüdür. Vardiyayı kaydırın veya ek ekibi yatırım olarak yazın.")
    dagitim = dict(ad=yazi(d["ad"]), kisa=yazi(d["kisa"]), degisim=degisim, gider=para(d["yillik_gider"]))

    yatirimlar = [yatirim_oku(x, temel, atolye["yer"]) for x in dizi(veri["yatirimlar"], 1, SINIR["yatirim"])]
    rams.tekil([x["id"] for x in yatirimlar], "yatırım")
    butun = dict(temel, hatlar=hatlar + [h for x in yatirimlar for h in x["hatlar"] or ()],
                 ekipler=ekipler + [e for x in yatirimlar for e in x["ekipler"] or ()])
    rams.tekil([x["id"] for ad in ("hatlar", "ekipler", "lokomotifler", "gorevler") for x in butun[ad]], "kimlik")
    olaylar = [rams.olay_oku(x, dict(hat_kapali=rams.OLAY["hat_kapali"], ekip_yok=rams.OLAY["ekip_yok"]), butun, 366)
               for x in dizi(veri["gunluk_olay"], 0, 6)]

    s = alanlar(veri["stres"], "ad yil bas_gun gun hatlar ekipler atolye_yer")
    yil = tam(s["yil"], 1, YIL, "Stres yılı")
    boy = (donemler[yil - 1][1] - donemler[yil - 1][0]).days
    stres = dict(ad=yazi(s["ad"]), yil=yil, bas=tam(s["bas_gun"], 1, boy, "Stres başlangıcı"), gun=tam(s["gun"], 1, 120, "Stres günü"),
                 hatlar=rota.secili(s["hatlar"], [h["id"] for h in butun["hatlar"]], True),
                 ekipler=rota.secili(s["ekipler"], [e["id"] for e in butun["ekipler"]], True),
                 yer=tam(s["atolye_yer"], 0, atolye["yer"], "Streste kapanan yer"), yeni_yer=False)  # yeni_yer: yatırımla gelen yerler de kapanır.
    gerekli(stres["bas"] - 1 + stres["gun"] <= boy, "Stres dönemi yılı aşıyor.")
    gerekli(stres["hatlar"] or stres["ekipler"] or stres["yer"], "Stres en az bir kaynağı kapatmalı.")

    gun = [0]
    for x, y in donemler:
        gun.append(gun[-1] + (y - x).days)
    M = dict(bas=bas, donemler=donemler, sinir=gun, temel=temel, butun=butun, rutinler=rutinler, turler=turler, loklar=loklar, filo=filo,
             gorevler=gorevler, atolye=atolye, sure=sure, olaylar=olaylar, dagitim=dagitim, yatirimlar=yatirimlar, stres=stres,
             teslim=tam(veri["teslim_adimi"], 1, 240, "Teslim adımı"), islem=list(islemler),
             duzeyler=list(product(*(range(len(sure[k])) for k in islemler))), vade=[], haftalar=[], iz_gunu=())
    M["vade"], M["haftalar"] = vadeler(M), haftalar(M)
    M["iz_gunu"] = frozenset(gun for *_, gun in M["haftalar"])
    return M


def haftalar(M):
    """Ufuktaki bütün takvim haftaları: (yıl, ilk gün, son günün ertesi, sahnede gösterilen gün). Her gün tam bir haftadadır.

    Hafta pazartesi başlar. Baştaki ve sondaki eksik hafta da listededir, çarşambası yoksa ona en yakın günü gösterilir.
    """
    liste, son = [], M["sinir"][-1]
    for pazartesi in range(-M["bas"].weekday(), son, 7):
        a, b = max(0, pazartesi), min(son, pazartesi + 7)
        gun = min(max(pazartesi + IZ_GUNU, a), b - 1)
        liste.append((next(y for y in range(1, YIL + 1) if gun < M["sinir"][y]), a, b, gun))
    return liste


def vadeler(M):
    """Gün başına periyodik bakım günü gelen lokomotifler. Atölyenin kapalı gününe düşen iş, ilk açık güne kayar."""
    gunler = [[] for _ in range(M["sinir"][-1])]
    for x in M["loklar"]:
        t = M["turler"][x["tur"]]
        ilk = M["sinir"][max(0, x["yil"] - 1)]
        for d in range(ilk + 1, len(gunler)):
            if t["periyodik_dk"] and (d - ilk + x["faz"]) % t["periyot"] == 0:
                while d < len(gunler) and (M["bas"].weekday() + d) % 7 not in M["atolye"]["gunler"]:
                    d += 1
                if d < len(gunler):
                    gunler[d].append(x["id"])
    return [tuple(g) for g in gunler]


# --- Dış koşullar ----------------------------------------------------------

class Gelecek:
    """Bir tekrarın dış koşulları. Planı, siparişi ve senaryoyu bilmez."""

    def __init__(self, M, tohum, tekrar):
        z = Random(f"{tohum}:{tekrar}:gun")
        self.M, self.no = M, (tohum, tekrar)
        paylar = [M["sure"][k] for k in M["islem"]]
        sira = {t: i for i, t in enumerate(M["duzeyler"])}
        self.duzey, self.olay = [], []
        for _ in range(M["sinir"][-1]):
            self.duzey.append(sira[tuple(sec(p, 100 * z.random()) for p in paylar)])
            self.olay.append(tuple(i for i, x in enumerate(M["olaylar"]) if 1000 * z.random() < x["binde"]))
        self.arizalar = {x["id"]: (Random(f"{tohum}:{tekrar}:{x['id']}"), [], M["turler"][x["tur"]]["onarim"]) for x in M["loklar"]}

    def duzey_es(self, d):
        """Devreden iş varsa bütün işlemlerin düzeyi anlamlıdır, günler birleştirilmez."""
        return self.M["duzeyler"][self.duzey[d]]

    def ariza(self, k, i):
        """k lokomotifinin i. arızası: birim üstel eşik ve onarım dakikası. rams.Dis ile aynı çekim sırası."""
        z, liste, dagilim = self.arizalar[k]
        while len(liste) <= i:
            esik = -log(1 - z.random())
            liste.append((esik, 60 * dagilim[sec(dagilim, 100 * z.random())][0]))
        return liste[i]


def sec(dagilim, u):
    """Birikimli yüzdesi u'yu aşan ilk seçenek."""
    for i, (_, p) in enumerate(dagilim):
        u -= p
        if u < 0:
            return i
    return len(dagilim) - 1


# --- Bir gün ---------------------------------------------------------------

class Sablon:
    """Bir yılın bir hafta günü: hatlar, ekipler, lokomotifler, görevler ve rutinler. Arızadan etkilenmeyen kısım."""

    def __init__(self, no, M, yil, hafta, dagitim, etkin, sure_yuzde, ek=()):
        yat = [M["yatirimlar"][i] for i in etkin]
        self.no = no
        self.loklar = [x for x in M["loklar"] if x["yil"] <= yil]
        m = dict(M["temel"], hatlar=rota.kimlikler(M["temel"]["hatlar"] + [h for x in yat for h in x["hatlar"]]),
                 ekipler=rota.kimlikler(M["temel"]["ekipler"] + [e for x in yat for e in x["ekipler"]]),
                 lokomotifler=[x for x in M["temel"]["lokomotifler"] if any(k["id"] == x["id"] for k in self.loklar)],
                 gorevler=[g for g in M["gorevler"] if g["yil"] <= yil and hafta in g["gunler"]])
        m = rota.uygula(m, M["dagitim"]["degisim"] if dagitim else [])
        for tablo, kaynak in ek:  # Yalnız darboğaz sınaması: tek bir ek hat veya ekip.
            m = {**m, tablo: [*m[tablo], kaynak]}
        self.P = dict(id=no, m=m, sira=rota.oncelik(m), kaynak={})
        self.gorev = len(m["gorevler"])
        self.sirali = sorted(m["gorevler"], key=lambda g: g["ihtiyac"])
        rutin = [M["rutinler"][r]["adimlar"] if (r := x["hafta"][hafta]) else () for x in self.loklar]
        kullanilan = [any(i == k for r in rutin for i, _ in r) for k in M["islem"]]
        # O gün hiç kullanılmayan işlemin süre düzeyi sonucu değiştirmez. Böyle günler aynı çözümü paylaşır.
        self.es = [tuple(d if v else 0 for d, v in zip(t, kullanilan)) for t in M["duzeyler"]]
        self.rutin, self.M, self.sure_yuzde, self.yer = rutin, M, sure_yuzde, {x["id"]: i for i, x in enumerate(self.loklar)}
        self.rotalar, self.durum = {}, {}
        self.hatlar, self.ekipler = ({x["id"] for x in m[t]} for t in ("hatlar", "ekipler"))
        self.kimler, sirasi = tuple(self.yer), {k: i for i, k in enumerate(self.P["sira"])}
        self.onde = sorted(range(len(self.loklar)), key=lambda i: sirasi[self.kimler[i]])
        # Görev, planlı lokomotifinin sırası ve göreve uygun bütün lokomotiflerin sıraları.
        self.uygun = [(g["id"], g["ihtiyac"], self.kimler.index(g["plan"]), [i for i, x in enumerate(self.loklar) if set(g["gerek"]) <= set(x["ozellik"])])
                      for g in m["gorevler"]]
        # İçeriği aynı olan şablonlar çizelgeyi ve tahsisi paylaşır.
        self.kaynak_no = tuple((h["id"], h["islem"], h["acik"]) for h in m["hatlar"]), tuple((e["id"], e["yetki"], e["vardiya"]) for e in m["ekipler"])
        self.gorev_no = tuple(g["id"] for g in m["gorevler"]), len(self.loklar)

    def rota(self, es, borc=()):
        """Lokomotif başına bugünkü adımlar. borc: dünden bitmeyen (lokomotif, adımlar)."""
        if (es, borc) not in self.rotalar:
            M = self.M
            yuzde = {k: M["sure"][k][i][0] for k, i in zip(M["islem"], es)}
            self.rotalar[es, borc] = [tuple((i, max(1, int(s * self.sure_yuzde * yuzde[i] / 10000 + .5))) for i, s in r) for r in self.adimlar(borc)]
        return self.rotalar[es, borc]

    def durumlar(self, es, borc=()):
        """Lokomotif başına (geliş, bugünkü adımlar). Atölyedekiler ve oradan dönenler günün çözümünde ayrıca işlenir."""
        if (es, borc) not in self.durum:
            self.durum[es, borc] = [(x["gelis"], r) for x, r in zip(self.loklar, self.rota(es, borc))]
        return self.durum[es, borc]

    def adimlar(self, borc):
        """Dünden kalan adım bugünün rutininde yoksa başa eklenir. Aynı işlem bir günde iki kez yapılmaz."""
        r = list(self.rutin)
        for k, kalan in borc:
            i = self.yer[k]
            r[i] = tuple(x for x in kalan if all(x[0] != y[0] for y in r[i])) + r[i]
        return r


def sevk_hazirla(m):
    """Aynı kaynaklı günlerde bir kez hazırlanır. Hat ve ekip, adlar listesindeki sırasıyla anılır. Seçim sırası rota.sevk_kaynagi'nındır."""
    adlar = [x["id"] for t in ("hatlar", "ekipler") for x in m[t]]
    sira = {k: j for j, k in enumerate(adlar)}
    hatlar, ekipler, acilis = rota.sevk_kaynagi(m)
    return ({k: [(sira[h], p) for h, p in v] for k, v in hatlar.items()}, {k: [(sira[e], a, b) for e, a, b in v] for k, v in ekipler.items()},
            sorted(set(acilis)), adlar)


def gun_cizelgesi(sevk, loklar, gecis):
    """rota.cizelge ile aynı sevk kuralı, ad yerine sıra numarasıyla. loklar: öncelik sırasıyla (geliş, adımlar), adımlar boş değildir.

    Döner: başlama sırasıyla (lokomotif, adım, başlangıç, bitiş, hat, ekip) satırları ve lokomotif başına bitiş anı veya None.
    """
    hatlar, ekipler, acilis, adlar = sevk
    n, bos, kayit, son = len(loklar), [0] * len(adlar), [], -1
    hazir, no, bitis, acik = [x[0] for x in loklar], [0] * n, [None] * n, list(range(n))
    engel = dict.fromkeys(hatlar, 0)  # Bu andan önce o işleme boş hat veya görevde boş ekip çıkmaz.
    olay = hazir + acilis
    heapify(olay)
    while olay and acik:
        t = heappop(olay)
        if t == son:
            continue
        son = t
        for i in acik[:]:
            if hazir[i] > t:
                continue
            adim = no[i]
            islem, sure = loklar[i][1][adim]
            if engel[islem] > t:
                continue
            bit = t + sure
            for hat, pencereler in hatlar[islem]:
                if bos[hat] <= t and rota.sigar(pencereler, t, bit):
                    break
            else:
                engel[islem] = min([bos[h] for h, _ in hatlar[islem]], default=inf)
                continue
            for ekip, bas, bitim in ekipler[islem]:
                if bas <= t and bit <= bitim and bos[ekip] <= t:
                    break
            else:
                engel[islem] = min([max(bos[e], x) for e, x, y in ekipler[islem] if y > t], default=inf)
                continue
            bos[hat] = bos[ekip] = bit
            kayit.append((i, adim, t, bit, hat, ekip))
            heappush(olay, bit)
            if adim + 1 < len(loklar[i][1]):
                no[i], hazir[i] = adim + 1, bit + gecis
                heappush(olay, bit + gecis)
            else:
                acik.remove(i)
                bitis[i] = bit
    return kayit, bitis


def kaynak_siniri(m):
    """Denetimin kullandığı hat ve ekip sınırları. Sevk listesinden değil, modelin kendisinden kurulur."""
    return [(h["islem"], h["acik"]) for h in m["hatlar"]], [(e["yetki"], *e["vardiya"]) for e in m["ekipler"]]


def cizelge_denetle(sinir, loklar, kayit, bitis, gecis):
    """Sevk kararlarını kullanmadan yalnız kısıtları sınar: adım sırası, süre, geçiş, işlem, açık pencere, yetki, vardiya, tek iş, bitiş."""
    hatlar, ekipler = sinir
    nh = len(hatlar)
    sira, serbest, bos = [0] * len(loklar), [x[0] for x in loklar], [0] * (nh + len(ekipler))
    for i, no, a, b, hat, ekip in kayit:
        rutin = loklar[i][1]
        if no != sira[i] or no >= len(rutin) or not 0 <= hat < nh or not nh <= ekip < len(bos):
            return False
        islem, sure = rutin[no]
        hat_islem, acik = hatlar[hat]
        yetki, bas, son = ekipler[ekip - nh]
        if (b - a != sure or a < serbest[i] or hat_islem != islem or islem not in yetki or a < bas or b > son or a < bos[hat] or a < bos[ekip]
                or not rota.sigar(acik, a, b)):
            return False
        sira[i], serbest[i] = no + 1, b + gecis
        bos[hat] = bos[ekip] = b
    return bitis == [s - gecis if n == len(r) else None for n, s, (_, r) in zip(sira, serbest, loklar)]


class Cozum:
    """Bir günün sabah planı. Aynı girdili gün yeniden çözülmez."""
    __slots__ = ("hazir", "atama", "seyir", "gorev", "eksik", "yedek", "neden", "dolu", "borc")


class Bellek:
    """Bir süre varsayımı için gün şablonları, benzersiz çizelgeler ve benzersiz tahsisler. Yalnız hız içindir.

    Çizelge yalnız kaynaklara ve o gün rutini olan lokomotiflere bağlıdır. Tahsis yalnız planı tutmayan görevlere ve bunlara
    yetişen uygun lokomotiflere bağlıdır. ortak: arıza veya ortak kesinti varsayımı değişmiş aynı modelin belleği.
    """

    def __init__(self, M, sure_yuzde=100, ek_kaynak=(), ortak=None):
        self.M, self.sure_yuzde, self.ek = M, sure_yuzde, ek_kaynak
        self.sablonlar, self.cizelgeler, self.tahsisler, self.numara, self.cozumler = (
            (ortak.sablonlar, ortak.cizelgeler, ortak.tahsisler, ortak.numara, ortak.cozumler) if ortak else ({}, {}, {}, {}, {}))
        self.kesinti = {}
        s = M["stres"]
        ufuk = M["temel"]["ufuk"]
        # Kapanma atomları: rastlantısal olaylar, sonra kurulumlar, en son ortak kesinti.
        self.atomlar = [(((x["kim"], *x["pencere"]),), ()) if x["tur"] == "hat_kapali" else ((), (x["kim"],)) for x in M["olaylar"]]
        self.kurulum0 = len(self.atomlar)
        self.atomlar += [(tuple((h, *x["kurulum"]["pencere"]) for h in x["kurulum"]["hatlar"]), ()) for x in M["yatirimlar"]]
        self.stres = len(self.atomlar)
        self.atomlar.append((tuple((h, *ufuk) for h in s["hatlar"]), s["ekipler"]))

    def yeni_gelecek(self):
        """Günün tam çözümü yalnız bir gelecek boyunca saklanır. Çizelgeler sınıra kadar kalır."""
        self.cozumler.clear()
        if len(self.cizelgeler) > AZAMI_COZUM:
            self.cizelgeler.clear()

    def atom(self, kapali, yok):
        """Kapatma sınaması için yeni bir kapanma. Aynısı varsa sırası döner."""
        if (kapali, yok) not in self.atomlar[self.stres + 1:]:
            self.atomlar.append((kapali, yok))
        return self.atomlar.index((kapali, yok), self.stres + 1)

    def hafta(self, yil, dagitim, etkin):
        """Bir yılın yedi hafta günü şablonu. Yalnız atölye yeri ekleyen yatırım günün çizelgesini değiştirmez."""
        etkin = tuple(i for i in etkin if self.M["yatirimlar"][i]["hatlar"] or self.M["yatirimlar"][i]["ekipler"])
        no = yil, dagitim, etkin
        if no not in self.sablonlar:
            self.sablonlar[no] = [Sablon((*no, h), self.M, yil, h, dagitim, etkin, self.sure_yuzde, self.ek) for h in range(7)]
        return self.sablonlar[no]

    def kesintiler(self, s, atomlar):
        """Bu şablonda bulunan kaynaklara düşen kapanmalar. Devrede olmayan yatırımın kesintisi sonucu değiştirmez."""
        no = s.no, atomlar
        if no not in self.kesinti:
            kapali = tuple(x for a in atomlar for x in self.atomlar[a][0] if x[0] in s.hatlar)
            yok = tuple(sorted({x for a in atomlar for x in self.atomlar[a][1] if x in s.ekipler}))
            icerik = s.kaynak_no, kapali, yok
            if icerik not in self.numara:
                m = s.P["m"]
                for hat, a, b in kapali:
                    m = rota.degistir(m, "hatlar", hat, acik=rota.kes(rota.bul(m, "hatlar", hat)["acik"], a, b))
                for ekip in yok:
                    m = rota.degistir(m, "ekipler", ekip, yetki=())
                self.numara[icerik] = len(self.numara), sevk_hazirla(m), kaynak_siniri(m)
            self.kesinti[no] = kapali, yok, *self.numara[icerik]
        return self.kesinti[no]

    def coz(self, no, s, es, kesinti, atolyede, donen, borc):
        """Günün çizelgesi rota.py'nin sevk kuralıyla, tahsisi rota.py ile çözülür. Her yeni çizelge ve tahsis kısıt denetiminden geçer."""
        kaynak, sevk, sinir = kesinti[2:]
        durumlar = s.durumlar(es, borc)
        if atolyede or donen:
            durumlar = list(durumlar)
            for k, t in donen:
                gelis, r = durumlar[s.yer[k]]
                durumlar[s.yer[k]] = (max(gelis, t), r)
            for k in atolyede:
                durumlar[s.yer[k]] = None
        sirada = [i for i in s.onde if (d := durumlar[i]) and d[1]]
        cizelge_no = kaynak, tuple([durumlar[i] for i in sirada])  # Lokomotifin adı çizelgeyi değiştirmez, yalnız sırası, gelişi ve işi değiştirir.
        z = self.cizelgeler.get(cizelge_no)
        if z is None:
            loklar, gecis = cizelge_no[1], self.M["temel"]["gecis"]
            kayit, bitis = gun_cizelgesi(sevk, loklar, gecis)
            gerekli(cizelge_denetle(sinir, loklar, kayit, bitis, gecis), "Çizelge kısıt denetiminden geçmedi.")
            dolu, biten = {}, [0] * len(loklar)
            for i, _, a, b, hat, ekip in kayit:
                biten[i] += 1
                for ad in (sevk[3][hat], sevk[3][ekip]):
                    dolu[ad] = dolu.get(ad, 0) + b - a
            z = self.cizelgeler[cizelge_no] = (bitis, dolu, [(i, n) for i, n in enumerate(biten) if n < len(loklar[i][1])])
        bitis, dolu, kalan = z
        c = Cozum()
        hazir = [None if x is None else x[0] for x in durumlar]
        for i, b in zip(sirada, bitis):
            hazir[i] = b
        c.hazir = dict(zip(s.kimler, hazir))
        yarim = {s.kimler[sirada[i]]: n for i, n in kalan}
        # Planı tutmayan görevler ve her birine yetişen uygun lokomotifler. Tahsis bundan başka hiçbir şeye bağlı değildir.
        tahsis_no = s.gorev_no, tuple([(g, *[i for i in uygun if hazir[i] is not None and hazir[i] <= son])
                                       for g, son, p, uygun in s.uygun if hazir[p] is None or hazir[p] > son])
        t = self.tahsisler.get(tahsis_no)
        if t is None:
            atama = rota.tahsis(s.P["m"], c.hazir)
            tahsis_denetle(s, c.hazir, atama)
            t = self.tahsisler[tahsis_no] = (atama, [(atama[g["id"]], g["donus"] - g["kalkis"]) for g in s.sirali if g["id"] in atama],
                                             s.gorev - len(atama), sum(atama.get(g["id"], g["plan"]) != g["plan"] for g in s.sirali),
                                             [g["plan"] for g in s.sirali if g["id"] not in atama])
        c.atama, c.seyir, c.eksik, c.yedek, acik = t
        c.gorev, c.dolu = s.gorev, dolu
        donus = dict(donen)
        atolyeden = sum(k in atolyede or k in donus for k in acik)
        c.neden = len(acik) - atolyeden, atolyeden, 0
        c.borc = tuple((k, r[yarim[k]:]) for k, r in zip(s.kimler, s.adimlar(borc)) if k in yarim) if yarim else ()
        self.cozumler[no] = c
        return c


# --- Atölye ----------------------------------------------------------------

def atolye_yurut(kuyruk, yerler, pencere, donen):
    """Giriş sırası, her yerde bir iş. İş: [giriş, lokomotif, kalan dk, tür]. Yer: [boşalma anı, iş veya None].

    Tek yerde rams.onar ile aynıdır. Biten işin anı donen'e yazılır. Döner: başlayan işlerin toplam beklemesi.
    """
    a, b = pencere
    bekleme = 0
    for yer in yerler:
        if yer[1] is not None:
            bas = max(yer[0], a)
            ilerlet(yer, yer[1], bas, b, donen)
    while kuyruk:
        bos = [y for y in yerler if y[1] is None]
        if not bos:
            break
        yer = min(bos, key=lambda y: max(y[0], a))
        bas = max(yer[0], a, kuyruk[0][0])
        if bas >= b:
            break
        bekleme += bas - kuyruk[0][0]
        ilerlet(yer, kuyruk.pop(0), bas, b, donen)
    return bekleme


def ilerlet(yer, is_, bas, son, donen):
    sure = min(is_[2], son - bas)
    if sure > 0:
        is_[2] -= sure
        yer[0] = bas + sure
    yer[1] = is_ if is_[2] else None
    if not is_[2]:
        donen[is_[1]] = yer[0]


def siraya_koy(kuyruk, is_):
    """Sıra atölyeye geliş anına göredir. Aynı anda gelenlerden önce yazılan önde kalır."""
    i = len(kuyruk)
    while i and kuyruk[i - 1][0] > is_[0]:
        i -= 1
    kuyruk.insert(i, is_)


def yer_azalt(durum, n, an):
    """Ömrü dolan atölye yerleri an dakikasında çıkar, ilk n yer kalır. Yarım iş kaybolmaz, kalan süresiyle taşınır.

    Boş yer varsa oraya geçer. Yoksa sıranın başında bekler, beklemesi an'dan sayılır.
    """
    kalan, tasinan = durum.yerler[:n], sorted(i for _, i in durum.yerler[n:] if i is not None)
    durum.yerler = kalan
    sirada = []
    for is_ in tasinan:
        yer = next((y for y in reversed(kalan) if y[1] is None), None)
        if yer:
            yer[1] = is_
        else:
            sirada.append([an, *is_[1:]])
    durum.kuyruk[:0] = sirada


class Durum:
    """Yıldan yıla devreden her şey: arıza eşiğine kalan birikim, arıza sayısı, atölye sırası, yerlerdeki iş, bitmeyen rutin."""
    __slots__ = ("kalan", "sayac", "kuyruk", "yerler", "borc")

    def kopya(self):
        d = Durum()
        d.kalan, d.sayac = dict(self.kalan), dict(self.sayac)
        d.kuyruk = [list(x) for x in self.kuyruk]
        d.yerler = [[t, None if i is None else list(i)] for t, i in self.yerler]
        d.borc = self.borc
        return d

    def atolyede(self):
        return {x[1] for x in self.kuyruk} | {i[1] for _, i in self.yerler if i is not None}


def ilk_durum(M, G):
    d = Durum()
    d.kalan = {x["id"]: G.ariza(x["id"], 0)[0] for x in M["loklar"]}
    d.sayac = {x["id"]: 0 for x in M["loklar"]}
    d.kuyruk, d.yerler, d.borc = [], [[0, None] for _ in range(M["atolye"]["yer"])], ()
    return d


# --- Bir yıl ---------------------------------------------------------------

def yil_yurut(B, G, yil, dagitim, etkin, kurulum, durum, stres=False, ariza_yuzde=100, iz=None, sinama=None, ek_yer=0):
    """Bir yılı gün gün yürüt. durum yerinde değişir ve ertesi yıla geçer.

    yil: 1–5. etkin: devredeki yatırım sıraları. kurulum: bu yılın son günlerinde kurulan yatırımlar.
    sinama: (ilk gün, gün sayısı, kapanma atomu, kapanan atölye yeri) tek kaynak kapatma sınaması.
    iz: None veya boş sözlük. Verilirse günlük ve haftalık iz yazılır, sonuç değişmez.
    """
    M = B.M
    bas, son = M["sinir"][yil - 1], M["sinir"][yil]
    hafta, ilk_gun = B.hafta(yil, dagitim, etkin), M["bas"].weekday()
    oran = {x["id"]: M["turler"][x["tur"]]["hiz"][yil - 1] * ariza_yuzde / 60_000_000 for x in M["loklar"]}
    at, turler = M["atolye"], {x["id"]: M["turler"][x["tur"]]["periyodik_dk"] for x in M["loklar"]}
    # Önce tabandaki yerler, sonra yatırımla gelenler. Ömrü dolan yatırımın yeri sondan çıkar.
    yeni_yer = sum(M["yatirimlar"][i]["yer"] for i in etkin)
    yer_sayisi = at["yer"] + ek_yer + yeni_yer
    durum.yerler += [[GUN_DK * bas, None] for _ in range(yer_sayisi - len(durum.yerler))]
    if len(durum.yerler) > yer_sayisi:
        yer_azalt(durum, yer_sayisi, GUN_DK * bas)
    s = M["stres"]
    stres_gun = range(bas + s["bas"] - 1, bas + s["bas"] - 1 + s["gun"]) if stres and s["yil"] == yil else range(0)
    kurulumlar = [(i, son - M["yatirimlar"][i]["kurulum"]["gun"]) for i in kurulum]
    sinama_gun = range(sinama[0], sinama[0] + sinama[1]) if sinama else range(0)
    cozumler, gelis, teslim, gecis = B.cozumler, at["cekme"], M["teslim"], M["temel"]["gecis"]
    kullanim = Counter()
    aksayan = yedekle = ariza_say = onarim_dk = periyodik = hizmet = bekleme = devreden = 0
    nedenler, gunluk = [0, 0, 0], []

    for d in range(bas, son):
        h = (ilk_gun + d) % 7
        sablon, sabah = hafta[h], GUN_DK * d
        acik_gun = h in at["gunler"]
        atom, kapali_yer, son_yer = G.olay[d], 0, yer_sayisi
        for i, ilk in kurulumlar:
            if d >= ilk:
                atom += (B.kurulum0 + i,)
                kapali_yer = max(kapali_yer, M["yatirimlar"][i]["kurulum"]["yer"])
        if d in stres_gun:
            atom += (B.stres,)
            kapali_yer = max(kapali_yer, s["yer"])
            if s["yeni_yer"]:
                son_yer -= yeni_yer
        if d in sinama_gun:
            atom += (sinama[2],)
            kapali_yer = max(kapali_yer, sinama[3])
        pencere = (sabah + at["vardiya"][0], sabah + at["vardiya"][1]) if acik_gun else None

        for k in M["vade"][d]:
            periyodik += 1
            var = next((x for x in [*durum.kuyruk, *(i for _, i in durum.yerler if i is not None)] if x[1] == k), None)
            if var:  # Zaten atölyede: bakım aynı yatışa eklenir.
                var[2] += turler[k]
            else:
                siraya_koy(durum.kuyruk, [sabah, k, turler[k], "bakim"])  # Dün arızalanan daha gelmediyse bakım öndedir.
        donen = {}
        if durum.kuyruk or any(i is not None for _, i in durum.yerler):
            if pencere:
                bekleme += atolye_yurut(durum.kuyruk, durum.yerler[kapali_yer:son_yer], pencere, donen)
            atolyede = tuple(sorted(durum.atolyede()))
            donus = tuple(sorted((k, -(-(t - sabah + gecis) // teslim) * teslim) for k, t in donen.items()))
        else:
            atolyede = donus = ()
        es = sablon.es[G.duzey[d]]
        kesinti = B.kesintiler(sablon, atom)
        # Atölyeye giren lokomotifin bekleyen rutini orada yapılmış sayılır.
        borc = tuple(x for x in durum.borc if x[0] not in atolyede) if durum.borc and atolyede else durum.borc
        if borc:
            es = G.duzey_es(d)
            devreden += len(borc)
        no = sablon.no, es, kesinti[2], atolyede, donus, borc
        c = cozumler.get(no) or B.coz(no, sablon, es, kesinti, atolyede, donus, borc)
        durum.borc = c.borc
        kullanim[c] += 1

        once, kalan, sure, arizasiz = durum.kalan, dict(durum.kalan), 0, True
        for k, dk in c.seyir:
            yuk = oran[k] * dk
            if yuk and kalan[k] <= yuk:
                arizasiz = False
                break
            kalan[k] -= yuk
            sure += dk
        if arizasiz:
            durum.kalan = kalan
            eksik, yedek, neden, ariza, sefer = c.eksik, c.yedek, c.neden, {}, c.atama
        else:  # Bugün en az bir arıza var. Gün, rams.py ile görev sırasıyla baştan yürütülür.
            sefer, ariza, sure, durum.kalan = rams.gunu_yurut(sablon.P["m"], c.hazir, c.atama, once, oran)
            eksik = c.gorev - len(sefer)
            yedek = sum(sefer.get(g["id"], g["plan"]) != g["plan"] for g in sablon.sirali)
            neden = gun_nedeni(sablon, sefer, ariza, atolyede, donen)
            if sefer != c.atama:
                tahsis_denetle(sablon, c.hazir, sefer, ariza)
            for k, (t, _) in sorted(ariza.items(), key=lambda x: (x[1][0], x[0])):
                dk = G.ariza(k, durum.sayac[k])[1]
                durum.sayac[k] += 1
                durum.kalan[k] = G.ariza(k, durum.sayac[k])[0]
                siraya_koy(durum.kuyruk, [sabah + t + gelis, k, dk, "ariza"])
                ariza_say += 1
                onarim_dk += dk
            if pencere:  # Bugün arızalananın onarımı aynı vardiyada başlayabilir, o gün göreve dönmez.
                bekleme += atolye_yurut(durum.kuyruk, durum.yerler[kapali_yer:son_yer], pencere, {})
        hizmet += sure
        aksayan += eksik
        yedekle += yedek
        if eksik:
            nedenler[0] += neden[0]
            nedenler[1] += neden[1]
            nedenler[2] += neden[2]
        gunluk.append(eksik)
        if iz is not None:
            iz_yaz(iz, M, sablon, c, d, h, durum, atolyede, donen, sefer, ariza, eksik, kesinti[:2], es, borc)

    dolu = Counter()
    for c, n in kullanim.items():
        for k, v in c.dolu.items():
            dolu[k] += n * v
    acik = len(durum.kuyruk) + sum(i is not None for _, i in durum.yerler)
    return dict(sayim=(aksayan, yedekle, ariza_say, onarim_dk, periyodik, hizmet, bekleme, acik, devreden), neden=tuple(nedenler), dolu=dolu, gunluk=gunluk)


def gun_nedeni(sablon, sefer, ariza, atolyede, donen):
    """Aksayan görevin planlı lokomotifi: rutini geç bitti, atölyedeydi veya aynı gün arızalandı."""
    say = [0, 0, 0]
    for g in sablon.sirali:
        if g["id"] not in sefer:
            k = g["plan"]
            say[2 if k in ariza and ariza[k][0] <= g["ihtiyac"] else 1 if k in atolyede or k in donen else 0] += 1
    return say


def tahsis_denetle(sablon, hazir, sefer, ariza={}):
    """Tahsis kuralını kullanmadan yalnız kısıtları sınar: hazır, uygun, arızasız ve aynı saatte tek görev."""
    m = sablon.P["m"]
    for g in m["gorevler"]:
        k = sefer.get(g["id"])
        if k is None:
            continue
        x = rota.bul(m, "lokomotifler", k)
        gerekli(hazir[k] is not None and hazir[k] <= g["ihtiyac"] and set(g["gerek"]) <= set(x["ozellik"])
                and not (k in ariza and ariza[k][0] <= g["ihtiyac"])
                and not any(sefer.get(d["id"]) == k and d is not g and rota.kesisir(d, g) for d in m["gorevler"]),
                "Görev tahsisi kısıt denetiminden geçmedi.")


# --- İz --------------------------------------------------------------------

def iz_yaz(iz, M, sablon, c, d, h, durum, atolyede, donen, sefer, ariza, eksik, kesinti, es, borc):
    """gunluk: gün başına aksayan görev. lok: her haftanın gösterilen gününde lokomotif başına bir harf. gun: istenen günlerin tam çizelgesi."""
    iz.setdefault("aksayan", []).append(eksik)
    iz.setdefault("ariza", []).append(len(ariza))
    if d in M["iz_gunu"]:
        yerde = {i[1]: i[3] for _, i in durum.yerler if i is not None}
        giden = {k: g for g, k in sefer.items()}
        plan = {g["id"]: g["plan"] for g in sablon.sirali}
        harf = []
        for x in M["loklar"]:
            k = x["id"]
            if x not in sablon.loklar:
                harf.append(".")
            elif k in ariza:
                harf.append("A")
            elif k in atolyede:
                harf.append(("O" if yerde[k] == "ariza" else "B") if k in yerde else "K")
            elif k in giden:
                harf.append("S" if any(plan[g] == k for g, n in sefer.items() if n == k) else "Y")
            else:
                harf.append("H" if c.hazir[k] is not None else "R")
        iz.setdefault("lok", []).append("".join(harf))
        iz.setdefault("hafta_gun", []).append(d)
    if d in iz.get("istenen", ()):
        kapali, yok = kesinti
        donus = {k: t - GUN_DK * d for k, t in donen.items()}
        teslim, gecis = M["teslim"], M["temel"]["gecis"]
        durumlar = [None if x["id"] in atolyede else
                    (max(x["gelis"], -(-(donus[x["id"]] + gecis) // teslim) * teslim if x["id"] in donus else 0), r)
                    for x, r in zip(sablon.loklar, sablon.rota(es, borc))]
        m, kayit, hazir, _ = rams.gun_coz(sablon.P, (kapali, yok, False), durumlar, {})
        rotalar = {x["id"]: x["rota"] for x in m["lokomotifler"]}
        iz.setdefault("gun", {})[d] = dict(
            tarih=(M["bas"] + timedelta(d)).isoformat(), hafta=h + 1,
            adim=[[k, rotalar[k][no][0], a, b, hat, ekip] for (k, no), (_, a, b, hat, ekip) in sorted(kayit.items(), key=lambda x: (rota.sirali(x[0][0]), x[0][1]))],
            bitmeyen=sorted(({k for k, r in rotalar.items() if r and hazir[k] is None}), key=rota.sirali),
            gorev=[[g["id"], sefer.get(g["id"]), g["plan"], "acik" if g["id"] not in sefer else "plan" if sefer[g["id"]] == g["plan"] else "yedek",
                    c.hazir[sefer.get(g["id"], g["plan"])]] for g in m["gorevler"]],
            atolye=sorted(atolyede, key=rota.sirali), donen=donus, kapali=[list(x) for x in kapali], ekip_yok=list(yok),
            ariza=[[k, g, t] for k, (t, g) in ariza.items()], devreden=[k for k, _ in borc])

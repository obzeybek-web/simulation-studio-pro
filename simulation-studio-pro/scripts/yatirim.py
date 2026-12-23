"""Filo beş yılda büyürken hangi yatırım hangi yıl sipariş edilmeli? Sonlu plan kümesinin tamamı aynı geleceklerde denenir.

Hizmet filo.py'nin gün gün benzetiminden gelir. Maliyet aynı benzetimin sayımlarından hesaplanır. Bir plan ancak her yıl
bütçeyi, zamanında çıkış eşiğini ve ortak kesinti yılındaki eşiği sağlarsa uygundur. Eksik maliyet veya kaynakta seçim yoktur.
"""
from collections import namedtuple
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from itertools import product
from math import ceil, floor, inf
import gc
import json
import os

import filo
from aralik import ortalama, yuvarla
from filo import SAYIM, YIL
from horizon import bugun, gerekli
from rota import alanlar, dizi, tam, uygula, yazi
from site_plan import digest

SURUM = "filo-yatirim-1.2"
ISCI = min(8, max(1, (os.cpu_count() or 1) // 3))  # Sonuç işçi sayısına bağlı değildir.
AZAMI_PLAN = 72
AZAMI_DEGERLENDIRME = 20_000  # plan × tekrar × senaryo, bütün koşullar ve tohumlar birlikte.
COK_IS = 400  # Bundan az yıl düğümü tek süreçte koşar.
KAPATMA_GUN = 30
PENCERE = (30, 90, 365)
KAT = 5  # Maliyet eşiği bu katın ötesinde aranmaz.
KOSUL = dict(ariza=(50, 300, 100), sure=(50, 200, 100), stres_genis=(0, 1, 0))  # alt, üst, taban
MALIYET = "isletme periyodik_bakim onarim_saat aksayan_gorev yolda_kalma".split()
KALEM = ("yatirim", "isletme", "bakim", "kesinti", "kalinti")
KURALLAR = [
    "Sipariş yıl başında verilir ve tutarın tamamı o gün ödenir. Kaynak, devre süresi kadar yıl sonra yıl başında hizmete girer.",
    "Kullanılmayan bütçe sonraki yıla devretmez. Yıllık sipariş toplamı o yılın bütçesini aşan plan elenir.",
    "Ufuk içinde hizmete giremeyen sipariş yılları kümede yoktur. Yalnız maliyet ekler, hizmeti değiştirmez.",
    "İşletme, bakım, kesinti ve kalıntı yıl sonunda yazılır. Bütün tutarlar aynı fiyat yılındadır ve reel oranla iskonto edilir.",
    "Aksayan görev bedeli yalnız zamanında çıkmayan görev içindir. Yolda kalan sefer ayrı bedel taşır, aksayan sayılmaz.",
    "Kurulum günlerinin zararı ayrı bir tutar değildir. Kapanan hat ve atölye benzetimde görevleri aksatır, bedeli oradan gelir.",
    "Ömür fiziksel hizmet yılıdır, devreye girişten sayılır. Dolunca kapasite ve yıllık gider birlikte biter. Yenileme varsayılmaz.",
    "Kalıntı, ömrün kullanılmayan yıllarının tutardaki doğrusal payıdır. Yalnız beşinci yıl sonunda bir kez yazılır, ömrü dolanda sıfırdır. "
    "Defter değeri veya amortisman değildir.",
    "Hizmet eşiği ancak yıllık aksamanın %95 aralığı bütünüyle sınırın içindeyse sağlanmış sayılır.",
]


# --- Girdi -----------------------------------------------------------------

def model(veri):
    """filo.model sözleşmesine karar, maliyet ve deney ayarlarını ekler."""
    M = filo.model(veri)
    M["fiyat_yili"] = tam(veri["fiyat_yili"], 2000, 2100, "Fiyat yılı")
    M["iskonto"] = tam(veri["iskonto_bp"], 0, 5000, "İskonto")
    M["tohum"] = tam(veri["tohum"], 0, 2**53, "Tohum")
    M["tekrar"] = tam(veri["tekrar"], 10, 200, "Tekrar")
    t = alanlar(veri["teyit"], "tohumlar tekrar")
    tohumlar = [tam(x, 0, 2**53, "Teyit tohumu") for x in dizi(t["tohumlar"], 0, 5)]
    gerekli(len({M["tohum"], *tohumlar}) == len(tohumlar) + 1, "Teyit tohumları ana tohumdan ve birbirinden farklı olmalı.")
    M["teyit"] = dict(tohumlar=tohumlar, tekrar=tam(t["tekrar"], 10, 200, "Teyit tekrarı"))
    d = alanlar(veri["duyarlilik"], "tekrar darbogaz_tekrar hizmet_bp kosullar")
    kosullar = []
    for k in dizi(d["kosullar"], 0, 6):
        alanlar(k, "ad tur deger")
        gerekli(type(k["tur"]) is str and k["tur"] in KOSUL, "Duyarlılık türü tanınmıyor.")
        alt, ust, taban = KOSUL[k["tur"]]
        gerekli(tam(k["deger"], alt, ust, "Duyarlılık değeri") != taban, "Duyarlılık değeri tabandan farklı olmalı.")
        kosullar.append(dict(ad=yazi(k["ad"]), tur=k["tur"], deger=k["deger"]))
    gerekli(len({(k["tur"], k["deger"]) for k in kosullar}) == len(kosullar), "Yinelenen duyarlılık.")
    esikler = [tam(x, 5000, 9999, "Hizmet eşiği") for x in dizi(d["hizmet_bp"], 0, 9)]
    gerekli(esikler == sorted(set(esikler)), "Hizmet eşikleri artmalı.")
    M["duyarlilik"] = dict(tekrar=tam(d["tekrar"], 10, 200, "Duyarlılık tekrarı"), kosullar=kosullar, hizmet=esikler,
                           darbogaz=tam(d["darbogaz_tekrar"], 2, 50, "Darboğaz tekrarı"))
    M["butce"] = [filo.para(x) for x in dizi(veri["butce"], YIL, YIL)]
    h = alanlar(veri["hizmet"], "asgari_zamaninda_bp stres_asgari_bp")
    M["hizmet"], M["stres_hizmet"] = (tam(h[k], 5000, 9999, "Hizmet eşiği") for k in ("asgari_zamaninda_bp", "stres_asgari_bp"))
    c = alanlar(veri["maliyet"], " ".join(MALIYET))
    M["maliyet"] = {k: filo.para(c[k]) for k in MALIYET}
    M["planlar"] = planlar(M)
    gerekli(len(M["planlar"]) <= AZAMI_PLAN, "Plan kümesi sınırı aşıyor.")
    kosu = M["tekrar"] + len(tohumlar) * M["teyit"]["tekrar"] + len(kosullar) * M["duyarlilik"]["tekrar"]
    gerekli(2 * len(M["planlar"]) * kosu <= AZAMI_DEGERLENDIRME, "Hesap sınırı aşılıyor. Tekrar veya koşul sayısını azaltın.")
    M["eksik"] = eksikler(M)
    return M


def planlar(M):
    """Bütün planlar: mevcut kaynağın yeniden dağıtılması ve her yatırımın sipariş yılı. 0 sipariş yok demektir."""
    secenek = [(0, *range(1, YIL - x["devre"] + 1)) for x in M["yatirimlar"]]
    return [dict(kod="-".join(("d1" if dag else "d0", *map(str, siparis))), dagitim=dag, siparis=siparis)
            for dag in (False, True) for siparis in product(*secenek)]


def eksikler(M):
    """null bırakılan her tutar ve kaynak. Biri bile varsa kazanan ilan edilmez."""
    liste = [f"maliyet.{k}" for k, v in M["maliyet"].items() if v is None]
    liste += [f"butce.{i + 1}" for i, v in enumerate(M["butce"]) if v is None]
    if M["dagitim"]["gider"] is None:
        liste.append("yeniden_dagitim.yillik_gider")
    for x in M["yatirimlar"]:
        liste += [f"yatirimlar.{x['id']}.{ad}" for ad, k in (("tutar", "tutar"), ("yillik_gider", "gider"), ("hatlar", "hatlar"),
                                                              ("ekipler", "ekipler"), ("atolye_yer", "yer")) if x[k] is None]
    return liste


def kaynagi_belli(M, p):
    return all(None not in (x["hatlar"], x["ekipler"], x["yer"]) for x, o in zip(M["yatirimlar"], p["siparis"]) if o)


# --- Yıl düğümleri ---------------------------------------------------------

def agac(M, secilen):
    """Aynı geçmişi paylaşan planlar o yılı da paylaşır. Döner: düğümler ve plan -> [olağan yıllar, ortak kesintili yıllar]."""
    dugumler, yer, yollar = [], {}, {p["kod"]: ([], []) for p in secilen}
    for yil in range(1, YIL + 1):
        for stres in (False, True):
            for p in secilen:
                gercek = stres and yil >= M["stres"]["yil"]  # Kesinti yılına kadar iki yol aynıdır.
                gecmis, etkin, kurulum = [], [], []
                for i, (x, o) in enumerate(zip(M["yatirimlar"], p["siparis"])):
                    giris = o + x["devre"] if o else YIL + 2
                    if giris <= yil:
                        if yil < giris + x["omur"]:  # Ömrü dolan kaynak çıkar, geçmişi aşağıda kalır.
                            etkin.append(i)
                    elif giris == yil + 1 and x["kurulum"]["gun"]:
                        kurulum.append(i)
                    gecmis.append(giris if giris <= yil or i in kurulum else 0)
                no = yil, gercek, p["dagitim"], tuple(gecmis)
                if no not in yer:
                    yer[no] = len(dugumler)
                    onceki = yollar[p["kod"]][stres][-1] if yil > 1 else None
                    dugumler.append(dict(no=no, yil=yil, stres=gercek, dagitim=p["dagitim"], etkin=tuple(etkin), kurulum=tuple(kurulum), ust=onceki))
                yollar[p["kod"]][stres].append(yer[no])
    return dugumler, yollar


_BELLEK = {}  # Yalnız hız içindir. Anahtar girdinin ve koşulun tamamıdır, sonuç bundan etkilenmez.


def hazirla(veri, kosul, ek=None):
    """Döner: model, bellek ve arıza yüzdesi. Temel bellek kalır, süre veya ek kaynak değişen son bellek bir öncekinin yerini alır."""
    k = dict(kosul)
    # İşlemlerin yazılış sırası çekimi belirler, bu yüzden anahtar sırayı korur. digest() sıralı yazdığı için burada yetmez.
    kim, sure = json.dumps(veri, ensure_ascii=False), k.get("sure", 100)
    no, temel = (kim, sure, ek), (kim, 100, None)
    if no not in _BELLEK:
        for eski in [x for x in _BELLEK if x != temel]:
            del _BELLEK[eski]
        M = filo.model(veri)
        _BELLEK[no] = filo.Bellek(M, sure, ek_kaynak(M, ek))
    B = _BELLEK[no]
    M = B.M
    if k.get("stres_genis"):
        M = dict(M, stres=genis_stres(M))
        B = filo.Bellek(M, sure, ek_kaynak(M, ek), B)
    return M, B, k.get("ariza", 100)


def genis_stres(M):
    """Ortak neden, tabanda vurduğu kaynak türünü yatırımla gelenlerde de vurur: hat, ekip, atölye yeri.

    Tabanda hiç vurulmayan türde yeni kaynak açık kalır. Tabanda açık kalan hat, ekip ve atölye yeri de açık kalır.
    """
    s = M["stres"]
    yeni = lambda ad: tuple(sorted({*s[ad], *(k["id"] for x in M["yatirimlar"] for k in x[ad] or ())})) if s[ad] else ()
    return dict(s, hatlar=yeni("hatlar"), ekipler=yeni("ekipler"), yeni_yer=bool(s["yer"]))


def ek_kaynak(M, islem):
    """Darboğaz sınaması: bir işleme bütün gün açık tek hat ve bütün gün görevde tek ekip."""
    if islem is None:
        return ()
    ufuk = M["temel"]["ufuk"]
    return (("hatlar", dict(id="Z100", ad="Ek hat", islem=islem, acik=(ufuk,))), ("ekipler", dict(id="Z101", ad="Ek ekip", yetki=(islem,), vardiya=ufuk)))


def yurut(M, B, G, dugumler, ariza, iz=None, ek_yer=0):
    """Bir geleceği bütün yıl düğümlerinde yürüt. Döner: düğüm sonuçları ve her düğümün yıl sonu durumu."""
    sonuc, durumlar = [], []
    for i, n in enumerate(dugumler):
        d = filo.ilk_durum(M, G) if n["ust"] is None else durumlar[n["ust"]].kopya()
        sonuc.append(filo.yil_yurut(B, G, n["yil"], n["dagitim"], n["etkin"], n["kurulum"], d, n["stres"], ariza,
                                    None if iz is None else iz.setdefault(i, {}), ek_yer=ek_yer))
        durumlar.append(d)
    return sonuc, durumlar


def is_kos(is_):
    """Bir işçinin tek işi. Girdisinin dışında hiçbir şeye bağlı değildir."""
    ad, veri, *geri = is_
    esik = gc.get_threshold()
    gc.set_threshold(100_000, 50, 100)  # Yüz binlerce kalıcı çözüm sık sık yeniden taranmasın.
    try:
        return dict(dugum=is_dugum, darbogaz=is_darbogaz, kapatma=is_kapatma, iz=is_iz)[ad](veri, *geri)
    finally:
        gc.set_threshold(*esik)


def is_dugum(veri, kollar, tohum, tekrarlar):
    """kollar: aynı geleceği paylaşan (koşul, düğümler) çiftleri. Tekrar -> kol -> düğüm başına sayımlar.

    Birinci yıl düğümlerinde 30, 90 ve 365 günlük aksama da yazılır.
    """
    cikti = []
    for r in tekrarlar:
        satir = []
        for no, (kosul, dugumler) in enumerate(kollar):
            M, B, ariza = hazirla(veri, kosul)
            if not no:
                B.yeni_gelecek()
            sonuc, _ = yurut(M, B, filo.Gelecek(M, tohum, r), dugumler, ariza)
            satir.append([(s["sayim"], s["neden"], tuple(sorted(s["dolu"].items())),
                           tuple(sum(s["gunluk"][:n]) for n in PENCERE) if x["yil"] == 1 else None) for x, s in zip(dugumler, sonuc)])
        cikti.append(satir)
    return cikti


def is_darbogaz(veri, ek, dugumler, tohum, tekrarlar):
    """Bir kaynak bir birim artırılmış beş yıl. Tekrar -> düğüm başına aksayan görev."""
    M, B, ariza = hazirla(veri, (), None if ek == "atolye" else ek)  # Ek atölye yeri günün çizelgesini değiştirmez.
    cikti = []
    for r in tekrarlar:
        B.yeni_gelecek()
        cikti.append([s["sayim"][0] for s in yurut(M, B, filo.Gelecek(M, tohum, r), dugumler, ariza, ek_yer=int(ek == "atolye"))[0]])
    return cikti


def is_kapatma(veri, dugumler, sonlar, sinamalar, tohum, tekrarlar):
    """Son yılın ilk günlerinde tek kaynak kapanır. Yıl başındaki durum aynı kalır. Tekrar -> [son düğüm][sınama] yıllık aksama."""
    M, B, ariza = hazirla(veri, ())
    bas, cikti = M["sinir"][YIL - 1], []
    for r in tekrarlar:
        B.yeni_gelecek()
        G = filo.Gelecek(M, tohum, r)
        _, durumlar = yurut(M, B, G, dugumler, ariza)
        satir = []
        for i in sonlar:
            n = dugumler[i]
            satir.append([sum(filo.yil_yurut(B, G, YIL, n["dagitim"], n["etkin"], n["kurulum"], durumlar[n["ust"]].kopya(), False, ariza,
                                             sinama=(bas, KAPATMA_GUN, B.atom(tuple(kapali), tuple(yok)), yer))["gunluk"])
                          for kapali, yok, yer in sinamalar])
        cikti.append(satir)
    return cikti


def is_iz(veri, dugumler, tohum, tekrar, yollar):
    """Tek tekrarın izi. yollar: ilk ve son yolun aksama farkının en büyük olduğu gün, her yıl bütün yollarda tam yazılır."""
    M, B, ariza = hazirla(veri, ())
    B.yeni_gelecek()
    iz, gunler = {}, []
    yurut(M, B, filo.Gelecek(M, tohum, tekrar), dugumler, ariza, iz)
    for y in range(YIL):
        a, b = (iz[yol[y]]["aksayan"] for yol in (yollar[0], yollar[-1]))
        gunler.append(M["sinir"][y] + max(range(len(a)), key=lambda d: (a[d] - b[d], a[d], -d)))
    ayrinti = {i: {} for i in range(len(dugumler))}
    for yol in yollar:
        for y, i in enumerate(yol):
            ayrinti[i]["istenen"] = {gunler[y]}
    yurut(M, B, filo.Gelecek(M, tohum, tekrar), dugumler, ariza, ayrinti)
    return iz, gunler, [[ayrinti[i]["gun"][gunler[y]] for y, i in enumerate(yol)] for yol in yollar]


class Havuz:
    """İşleri sırasıyla dağıtır, sonuçları aynı sırayla döner. Küçük deneyde yeni süreç açmaz."""

    def __init__(self, isci):
        self.havuz = ProcessPoolExecutor(isci) if isci > 1 else None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self.havuz:
            self.havuz.shutdown(cancel_futures=True)

    def kos(self, isler):
        return list(self.havuz.map(is_kos, isler) if self.havuz else map(is_kos, isler))


def parcala(ilk, son, boy=2):
    return [list(range(i, min(son, i + boy))) for i in range(ilk, son, boy)]


def dagit(veri, kollar):
    """kollar: (ad, koşul, düğümler, tohum, tekrar). Aynı tohumu ve süreyi paylaşanlar aynı işte koşar. Döner: işler ve kol adları."""
    gruplar, isler, adlar = {}, [], []
    for kol in kollar:
        gruplar.setdefault((kol[3], dict(kol[1]).get("sure", 100)), []).append(kol)
    for (tohum, _), grup in gruplar.items():
        kesim = sorted({0, *(kol[4] for kol in grup)})
        for a, b in zip(kesim, kesim[1:]):
            suren = [kol for kol in grup if kol[4] > a]
            for r in parcala(a, b):
                isler.append(("dugum", veri, [(kosul, dugumler) for _, kosul, dugumler, _, _ in suren], tohum, r))
                adlar.append([kol[0] for kol in suren])
    return isler, adlar


def topla(adlar, cikti):
    """Kol adı -> tekrar sırasıyla ham sayımlar."""
    ham = {}
    for ad, parca in zip(adlar, cikti):
        for satir in parca:
            for k, v in zip(ad, satir):
                ham.setdefault(k, []).append(v)
    return ham


# --- Maliyet ve karar ------------------------------------------------------

def ayar(M, **degis):
    """Karar ayarları. Maliyet duyarlılığı benzetimi tekrarlamadan yalnız bunları değiştirir."""
    return dict(iskonto=M["iskonto"], hizmet=M["hizmet"], stres_hizmet=M["stres_hizmet"], kat={}, butcesiz=False, stressiz=False) | degis


def carp(v, kat):
    return None if v is None else v * kat


def akis(M, p, sayimlar, a):
    """Yıl başına kalemler, TL. sayimlar: yıl başına sayım toplamı ve tekrar sayısı. Bilinmeyen tutar varsa None.

    Yatırım yıl başında, diğer kalemler yıl sonunda. Yıllık gider devreye girişten ömrün sonuna kadar. Kalıntı yalnız son yılda, eksi işaretle.
    """
    k, c = a["kat"], M["maliyet"]
    birim = {ad: carp(c[ad], k.get(ad, 1)) for ad in MALIYET}
    dagitim = carp(M["dagitim"]["gider"], k.get("yeniden_dagitim", 1)) if p["dagitim"] else 0
    yat = [(o + x["devre"], o, carp(x["tutar"], k.get(x["id"] + ".tutar", 1)), carp(x["gider"], k.get(x["id"] + ".yillik_gider", 1)), x["omur"])
           for x, o in zip(M["yatirimlar"], p["siparis"]) if o]
    if None in birim.values() or dagitim is None or any(t is None or g is None for _, _, t, g, _ in yat):
        return None
    satirlar = []
    for yil, (s, n) in enumerate(sayimlar, 1):
        s = dict(zip(SAYIM, s))
        satirlar.append(dict(
            yatirim=sum((t for _, o, t, _, _ in yat if o == yil), Fraction(0)),
            isletme=birim["isletme"] + dagitim + sum(g for giris, _, _, g, omur in yat if giris <= yil < giris + omur),
            bakim=Fraction(s["periyodik"] * birim["periyodik_bakim"] + Fraction(s["onarim_dk"], 60) * birim["onarim_saat"], n),
            kesinti=Fraction(s["aksayan"] * birim["aksayan_gorev"] + s["ariza"] * birim["yolda_kalma"], n),
            kalinti=-sum((Fraction(t) * max(0, omur - (YIL + 1 - giris)) / omur for giris, _, t, _, omur in yat), Fraction(0)) if yil == YIL else Fraction(0)))
    return satirlar


def bugunku(satirlar, bp):
    """Beş yılın bugünkü değeri, kalem kalem. İskonto horizon.bugun ile yapılır."""
    if satirlar is None:
        return None
    return {k: sum(bugun([(Fraction(s[k]), 0) if k == "yatirim" else (0, Fraction(s[k])) for s in satirlar], bp)) for k in KALEM}


def hizmet_durumu(toplam, kareler, n, gorev, bp):
    """Yıllık aksayan görevin aralığı sınırın bütünüyle içinde mi? Döner: durum, ortalama ve aralık."""
    o, sinir = ortalama(n, toplam, kareler), gorev * (10_000 - bp) / 10_000
    alt, ust = o["aralik"] or (0, float("inf"))
    return "saglar" if ust <= sinir else "asar" if alt > sinir else "belirsiz", o


def yillik_siparis(M, p, a):
    """Yıl başına sipariş toplamı. Bilinmeyen tutarda None."""
    satir = []
    for yil in range(1, YIL + 1):
        t = [carp(x["tutar"], a["kat"].get(x["id"] + ".tutar", 1)) for x, o in zip(M["yatirimlar"], p["siparis"]) if o == yil]
        satir.append(None if None in t else sum(t))
    return satir


def butce_durumu(M, p, a):
    """Bütçeyi aşan yıllar ve bilinmeyen var mı."""
    asan, bilinmez = [], False
    for yil, (t, b) in enumerate(zip(yillik_siparis(M, p, a), M["butce"]), 1):
        if t is None or t and b is None:
            bilinmez = True
        elif t and t > b:
            asan.append(yil)
    return asan, bilinmez


class Ornek:
    """Bir tohum ve koşulun düğüm toplamları. Tekrar başına ham sayımlar da durur."""

    def __init__(self, dugumler, yollar, ham, gorev):
        self.dugumler, self.yollar, self.gorev, self.ham = dugumler, yollar, gorev, ham
        self.n = len(self.ham)
        self.toplam = [tuple(sum(t[i][0][j] for t in self.ham) for j in range(len(SAYIM))) for i in range(len(dugumler))]
        self.kare = [sum(t[i][0][0] ** 2 for t in self.ham) for i in range(len(dugumler))]

    def hizmet(self, i, bp):
        n = self.dugumler[i]
        return hizmet_durumu(self.toplam[i][0], self.kare[i], self.n, self.gorev[n["yil"] - 1], bp)


def degerlendir(M, S, a):
    """Her planın durumu ve bugünkü maliyeti. Sıra: bütçe, sonra hizmet, sonra maliyet."""
    sonuc = {}
    for p in M["planlar"]:
        asan, bilinmez = butce_durumu(M, p, a)
        r = dict(kod=p["kod"], butce=asan, normal=[], stres=[], hizmet=None, durum=None, npv=None, kalem=None, akis=None)
        sonuc[p["kod"]] = r
        if p["kod"] in S.yollar:
            normal, stres = S.yollar[p["kod"]]
            r["normal"] = [S.hizmet(i, a["hizmet"])[0] for i in normal]
            r["stres"] = [S.hizmet(i, a["stres_hizmet"])[0] if S.dugumler[i]["yil"] == M["stres"]["yil"] else None for i in stres]
            r["akis"] = akis(M, p, [(S.toplam[i], S.n) for i in normal], a)
            r["kalem"] = bugunku(r["akis"], a["iskonto"])
            r["npv"] = None if r["kalem"] is None else sum(r["kalem"].values())
        hepsi = r["normal"] + ([] if a["stressiz"] else [x for x in r["stres"] if x])
        r["hizmet"] = None if p["kod"] not in S.yollar else "hizmet" if "asar" in hepsi else "belirsiz" if "belirsiz" in hepsi else "uygun"
        r["durum"] = "butce" if asan and not a["butcesiz"] else "bilinmiyor" if bilinmez or r["hizmet"] is None else r["hizmet"]
        if r["durum"] in ("uygun", "belirsiz") and r["npv"] is None:
            r["durum"] = "bilinmiyor"
    return sonuc


def sade(p):
    """Eşit maliyette önce az yatırım, sonra geç sipariş, sonra dağıtımsız, en son kod sırası."""
    return sum(map(bool, p["siparis"])), -sum(p["siparis"]), p["dagitim"], p["kod"]


def sec(M, D):
    """Uygun planların en düşük maliyetlisi. Döner: durum, kazanan, ikinci, eşitler ve daha ucuz ama hizmeti belirsiz planlar."""
    plan = {p["kod"]: p for p in M["planlar"]}
    uygun = sorted((k for k, r in D.items() if r["durum"] == "uygun"), key=lambda k: (D[k]["npv"], sade(plan[k])))
    belirsiz = [k for k, r in D.items() if r["durum"] == "belirsiz"]
    if M["eksik"]:
        return dict(durum="eksik", en_iyi=None, ikinci=None, esitler=[], belirsiz_ucuz=[], uygun=0)
    if not uygun:
        return dict(durum="belirsiz" if belirsiz else "uygulanamaz", en_iyi=None, ikinci=None, esitler=[], belirsiz_ucuz=[], uygun=0)
    iyi = uygun[0]
    esit = [k for k in uygun if D[k]["npv"] == D[iyi]["npv"]]
    return dict(durum="esit" if len(esit) > 1 else "secildi", en_iyi=iyi, ikinci=uygun[1] if len(uygun) > 1 else None, esitler=esit if len(esit) > 1 else [],
                belirsiz_ucuz=sorted((k for k in belirsiz if D[k]["npv"] <= D[iyi]["npv"]), key=lambda k: D[k]["npv"]), uygun=len(uygun))


def en_yakin(M, S, D):
    """Uygun plan yoksa sınırı en az aşan plan. Öneri değildir. Önce bütçe içindekiler, sonra en büyük hizmet açığı en küçük olan."""
    plan = {p["kod"]: p for p in M["planlar"]}

    def acik(k):
        normal, stres = S.yollar[k]
        g = [S.toplam[i][0] / S.n / S.gorev[y] - (10_000 - M["hizmet"]) / 10_000 for y, i in enumerate(normal)]
        i = stres[M["stres"]["yil"] - 1]
        return max(*g, S.toplam[i][0] / S.n / S.gorev[M["stres"]["yil"] - 1] - (10_000 - M["stres_hizmet"]) / 10_000)

    return min((k for k in D if k in S.yollar), key=lambda k: (bool(D[k]["butce"]), acik(k), sade(plan[k])))


def tekrar_maliyeti(M, S, kod, a):
    """Planın tekrar başına bugünkü maliyeti. Yalnız eşlenmiş farkın aralığı için kullanılır."""
    p = next(p for p in M["planlar"] if p["kod"] == kod)
    return [float(sum(bugunku(akis(M, p, [(t[i][0], 1) for i in S.yollar[kod][0]], a), a["iskonto"]).values())) for t in S.ham]


def ozet(degerler):
    """Ondalıklı tekrar değerlerinin ortalaması ve %95 aralığı, TL."""
    v = [round(x) for x in degerler]
    o = ortalama(len(v), sum(v), sum(x * x for x in v))
    return dict(ort=round(o["ort"]), aralik=None if o["aralik"] is None else [round(x) for x in o["aralik"]])


# --- Duyarlılık ------------------------------------------------------------

Dogru = namedtuple("Dogru", "sifir egim tavan kesin sade")  # Bir planın maliyeti sıfır + t × eğim. Sipariş tavan katına kadar bütçeye sığar.


def kat_esikleri(M, S, D, karar):
    """Bir tutar tek başına kaç katına çıkar veya inerse karar değişir?

    Maliyet her tutarda doğrusaldır. Karar yalnız iki planın maliyeti kesişince veya bir sipariş bütçeye girip çıkınca değişir.
    İki tür nokta da kesin kesirle bulunur. Bugün bütçeye sığmayan plan da izlenir, ucuzlayınca uygun olabilir.
    """
    plan = {p["kod"]: p for p in M["planlar"]}
    c, izlenen = M["maliyet"], [k for k, r in D.items() if r["hizmet"] in ("uygun", "belirsiz")]
    adlar = [("aksayan_gorev", "Aksayan görev bedeli", c["aksayan_gorev"]), ("yolda_kalma", "Yolda kalma bedeli", c["yolda_kalma"]),
             ("onarim_saat", "Onarım saati gideri", c["onarim_saat"]), ("yeniden_dagitim", "Yeniden dağıtım gideri", M["dagitim"]["gider"])]
    for x in M["yatirimlar"]:
        adlar += [(x["id"] + ".tutar", x["kisa"] + " tutarı", x["tutar"]), (x["id"] + ".yillik_gider", x["kisa"] + " yıllık gideri", x["gider"])]
    cikti = []
    for ad, metin, taban in adlar:
        L = {}
        for k in izlenen:
            sifir = sum(bugunku(akis(M, plan[k], [(S.toplam[i], S.n) for i in S.yollar[k][0]], ayar(M, kat={ad: 0})), M["iskonto"]).values())
            L[k] = Dogru(sifir, D[k]["npv"] - sifir, butce_tavani(M, plan[k], ad), D[k]["hizmet"] == "uygun", sade(plan[k]))
        asagi, yukari = ([esik_kaydi(*x, yon, taban) for x in degisimler(L, karar["en_iyi"], yon)] for yon in (-1, 1))
        tavan = L[karar["en_iyi"]].tavan
        cikti.append(dict(kod=ad, ad=metin, taban=taban, alt=asagi[0] if asagi else None, ust=yukari[0] if yukari else None, asagi=asagi, yukari=yukari,
                          butce_kati=None if tavan == inf else kat_yaz(tavan, 1), butce_tl=None if tavan == inf else floor(tavan * taban)))
    return cikti


def butce_tavani(M, p, ad):
    """Bu tutar kaç katına çıkana kadar planın bütün siparişleri bütçeye sığar? Sınır yoksa sonsuz, hiçbir katta sığmıyorsa -1."""
    tavan = inf
    for yil, b in enumerate(M["butce"], 1):
        bu = [x for x, o in zip(M["yatirimlar"], p["siparis"]) if o == yil]
        sabit, oynak = (sum(x["tutar"] for x in bu if (x["id"] + ".tutar" == ad) == v) for v in (False, True))
        if sabit > b:
            return -1
        if oynak:
            tavan = min(tavan, Fraction(b - sabit, oynak))
    return tavan


def siganlar(L, t, yon=0):
    """t katında (yon 1 hemen üstünde, -1 hemen altında) siparişleri bütçeye sığan planlar."""
    return [k for k, x in L.items() if (t < x.tavan if yon > 0 else t <= x.tavan)]


def kattaki(L, t, yon=0, sigan=None):
    """t katındaki karar: (kazanan, durum). yon 0 tam t'de, 1 hemen üstünde, -1 hemen altında. sec() ile aynı kural.

    sigan verilirse bütçe kümesi o kabul edilir. Değişimin nedeni böyle ayrılır.
    """
    sigan = siganlar(L, t, yon) if sigan is None else sigan
    uygun = [k for k in sigan if L[k].kesin]
    if not uygun:
        return None, "belirsiz" if sigan else "uygulanamaz"
    return min(uygun, key=lambda k: (L[k].sifir + t * L[k].egim, yon * L[k].egim, L[k].sade)), "secildi"


def degisimler(L, en_iyi, yon):
    """Bugünkü tutardan 0'a (yon -1) veya KAT katına (yon 1) giderken kararın değiştiği bütün yerler, sırasıyla ve kesin kesirle.

    Döner: (kat, tam o katta mı yoksa hemen ötesinde mi, kazanan, durum, neden). Bütçeye sığan küme hiç değişmeseydi de aynı karar
    çıkacaksa neden maliyettir, plan o katta bütçe tavanına değse bile. Yalnız kümenin değişmesiyle çıkan karar bütçedendir.
    """
    t, son, simdi, liste = Fraction(1), KAT if yon > 0 else 0, (en_iyi, "secildi"), []
    while True:
        for an in (0, yon):
            if an and t == son or not an and t == 1:
                continue
            yeni = kattaki(L, t, an)
            if yeni != simdi:
                onceki = siganlar(L, t, 0 if an else -yon)  # Değişimden hemen önce bütçeye sığanlar.
                liste.append((t, not an, *yeni, "maliyet" if kattaki(L, t, an, onceki) == yeni else "butce"))
                simdi = yeni
        nokta, x = [d.tavan for d in L.values() if d.tavan != inf], L.get(simdi[0])
        if x:
            nokta += [(d.sifir - x.sifir) / (x.egim - d.egim) for d in L.values() if d.kesin and d.egim != x.egim]
        ileri = [n for n in nokta if (n - t) * yon > 0 and (son - n) * yon >= 0]
        if not ileri:
            return liste
        t = Fraction(min(ileri, key=lambda n: n * yon))


def esik_kaydi(t, dahil, secim, durum, neden, yon, taban):
    """tl: önceki kararın geçerli olduğu son tam lira. Girdi tam lira olduğu için bir lira ötesi yeni karardır."""
    n = t * taban
    tl = n - yon if dahil and n == int(n) else floor(n) if yon > 0 else ceil(n)
    return dict(kat=kat_yaz(t, yon), tl=int(tl), dahil=dahil, secim=secim, durum=durum, neden=neden)


def kat_yaz(t, yon):
    """Altı basamak, 1'e doğru yuvarlanır. Yuvarlama yüzünden eşiğin öte yanına geçilmez."""
    return float(Fraction((floor if yon > 0 else ceil)(t * 10**6), 10**6))


# --- Deney -----------------------------------------------------------------

def yillik_gorev(M):
    gorev = [sum(sum(g["yil"] <= y and (M["bas"].weekday() + d) % 7 in g["gunler"] for g in M["gorevler"]) for d in range(*M["sinir"][y - 1:y + 1]))
             for y in range(1, YIL + 1)]
    gerekli(all(gorev), "Her yıl en az bir görev gerekli.")
    return gorev


def tabanlar(M):
    """Hiçbir şey yapmamak ve yalnız yeniden dağıtım."""
    return ["d0" + "-0" * len(M["yatirimlar"]), "d1" + "-0" * len(M["yatirimlar"])]


def deney(veri, isci=ISCI):
    """Bütün planların tam sayımı, teyit tohumları ve duyarlılık. Kip, süre sınırı ve ek tekrar içermez, 0.6.5 deneyiyle aynı kapsamdır."""
    M = model(veri)
    a, gorev = ayar(M), yillik_gorev(M)
    belli = [p for p in M["planlar"] if kaynagi_belli(M, p)]
    butceli = [p for p in belli if not butce_durumu(M, p, a)[0]]
    genis, dar = agac(M, belli), agac(M, butceli)
    n, tey, duy = M["tekrar"], M["teyit"], M["duyarlilik"]
    kollar = [("ana", (), genis[0], M["tohum"], n)]
    if not M["eksik"]:
        kollar += [(("kosul", k["tur"], k["deger"]), ((k["tur"], k["deger"]),), dar[0], M["tohum"], duy["tekrar"]) for k in duy["kosullar"]]
        kollar += [(("teyit", t), (), dar[0], t, tey["tekrar"]) for t in tey["tohumlar"]]
    isler, adlar = dagit(veri, kollar)
    with Havuz(isci if sum(len(k[2]) * k[4] for k in kollar) > COK_IS else 1) as havuz:
        ham = topla(adlar, havuz.kos(isler))
        S = Ornek(*genis, ham["ana"], gorev)
        D = degerlendir(M, S, a)
        karar = sec(M, D)
        aday = karar["en_iyi"] or en_yakin(M, S, D)
        sinama = sinamalar(M, veri, havuz, S, [*dict.fromkeys([*tabanlar(M), aday])])
    return govde(M, S, D, karar, aday, sinama) | dict(
        duyarlilik=duyarlilik(M, S, D, karar, ham, dar, gorev), teyit=ayri_tohumlar(M, ham, dar, gorev, a, karar["en_iyi"]))


def ayri_tohumlar(M, ham, dar, gorev, a, ana):
    return [dict(tohum=t, **alt_karar(M, Ornek(*dar, ham["teyit", t], gorev), a, ana)) for t in M["teyit"]["tohumlar"] if ("teyit", t) in ham]


def govde(M, S, D, karar, aday, sinama):
    """Kaydın duyarlılık dışındaki bölümleri. S: bütün düğümlerin ortak gelecekleri. sinama: darboğaz, kapatma ve iz."""
    a, gorev, taban = ayar(M), S.gorev, tabanlar(M)
    kiyas = list(dict.fromkeys([*taban, aday, *([karar["ikinci"]] if karar["ikinci"] else [])]))
    darbogaz, kapatma, iz = sinama
    n, benzetilen = S.n, len(S.yollar)
    out = dict(
        yillar=yil_ozetleri(M, gorev), planlar=[plan_kaydi(M, p, S, D[p["kod"]], a) for p in M["planlar"]],
        dugumler=[dugum_kaydi(M, S, i, a) for i in range(len(S.dugumler))],
        karar=dict(**karar, aday=aday, eksik=M["eksik"], ayrinti=karar_ayrintisi(M, S, D, karar, a), saha_karari=None),
        kiyas=kiyas, kapasite=[kapasite(M, S, k) for k in taban], darbogaz=darbogaz, kapatma=kapatma,
        pencereler=[pencere_kaydi(M, S, k) for k in dict.fromkeys([*taban, aday])], iz=iz,
        arama=dict(plan=len(M["planlar"]), butce_disi=sum(bool(butce_durumu(M, p, a)[0]) for p in M["planlar"]), benzetilen=benzetilen,
                   dugum=len(S.dugumler), dar_dugum=len(agac(M, [p for p in M["planlar"] if p["kod"] in S.yollar and not butce_durumu(M, p, a)[0]])[0]),
                   tekrar=n, degerlendirme=2 * benzetilen * n, gun=n * sum(M["sinir"][x["yil"]] - M["sinir"][x["yil"] - 1] for x in S.dugumler),
                   tam_sayim=not M["eksik"] and benzetilen == len(M["planlar"]),
                   siparis_yillari={x["id"]: [0, *range(1, YIL - x["devre"] + 1)] for x in M["yatirimlar"]}),
        emniyet=dict(durum="bekliyor", karar=None, gereken=[
            "Yetkili maliyet, bütçe ve sipariş süresi belgesi", "Gerçek filo, görev ve arıza kayıtlarının doğrulanmış kesiti",
            "Hat, ekip ve atölye kapasitesinin yerinde ölçümü", "Mevzuat, imalatçı belgesi ve emniyet uzmanı değerlendirmesi"]),
        kurallar=dict(gun=list(filo.KURALLAR), karar=list(KURALLAR)))
    return out


def yil_ozetleri(M, gorev):
    satirlar = []
    for y, (bas, son) in enumerate(M["donemler"], 1):
        loklar = [x for x in M["loklar"] if x["yil"] <= y]
        satirlar.append(dict(
            yil=y, bas=bas.isoformat(), son=son.isoformat(), gun=(son - bas).days, lokomotif=len(loklar),
            tur={k: sum(x["tur"] == k for x in loklar) for k in M["turler"]}, yeni=[x["id"] for x in loklar if x["yil"] == y],
            gorev_tanimi=sum(g["yil"] <= y for g in M["gorevler"]), gorev=gorev[y - 1],
            ariza_10000_saat={k: t["hiz"][y - 1] for k, t in M["turler"].items()},
            rutin_dk={i: sum(s for x in loklar for r in x["hafta"] if r for j, s in M["rutinler"][r]["adimlar"] if j == i) for i in M["islem"]},
            butce=M["butce"][y - 1]))
    return satirlar


def tl(x):
    return None if x is None else round(x)


def plan_kaydi(M, p, S, r, a):
    """Yıllık akış sabit fiyatla, bugünkü kalemler iskontolu. Yuvarlama yalnız kayıtta yapılır."""
    yol = S.yollar.get(p["kod"])
    kayit = dict(kod=p["kod"], dagitim=p["dagitim"], siparis=list(p["siparis"]), giris=[o + x["devre"] if o else 0 for x, o in zip(M["yatirimlar"], p["siparis"])],
                 son_yil=[o + x["devre"] + x["omur"] - 1 if o else 0 for x, o in zip(M["yatirimlar"], p["siparis"])],  # Fiziksel ömrün son hizmet yılı.
                 durum=r["durum"], butce_asan=r["butce"], siparis_tutari=yillik_siparis(M, p, a), normal=r["normal"], stres=r["stres"],
                 dugum=None if yol is None else dict(normal=yol[0], stres=yol[1]), npv=tl(r["npv"]),
                 kalem=None if r["kalem"] is None else {k: tl(v) for k, v in r["kalem"].items()},
                 yillik=None if r["akis"] is None else [{k: tl(v) for k, v in s.items()} for s in r["akis"]], stres_npv=None)
    if yol and r["npv"] is not None:
        kayit["stres_npv"] = tl(sum(bugunku(akis(M, p, [(S.toplam[i], S.n) for i in yol[1]], a), a["iskonto"]).values()))
    return kayit


def dugum_kaydi(M, S, i, a):
    """Bir yıl düğümünün tekrar ortalamaları. Zamanında oranının aralığı aksamanın aralığından gelir."""
    n, t = S.dugumler[i], dict(zip(SAYIM, S.toplam[i]))
    gorev = S.gorev[n["yil"] - 1]
    durum, o = S.hizmet(i, a["stres_hizmet"] if n["stres"] and n["yil"] == M["stres"]["yil"] else a["hizmet"])
    neden = [sum(r[i][1][j] for r in S.ham) for j in range(3)]
    dolu = {}
    for r in S.ham:
        for k, v in r[i][2]:
            dolu[k] = dolu.get(k, 0) + v
    gun = M["sinir"][n["yil"]] - M["sinir"][n["yil"] - 1]
    m = uygula(M["butun"], M["dagitim"]["degisim"]) if n["dagitim"] else M["butun"]  # Kısalan vardiyanın doluluğu kendi süresine bölünür.
    sunulan = {x["id"]: sum(b - a_ for a_, b in (x["acik"] if "acik" in x else (x["vardiya"],))) for tablo in ("hatlar", "ekipler") for x in m[tablo]}
    ort = lambda k, b=1: yuvarla(t[k] / S.n / b)
    return dict(
        yil=n["yil"], stres=n["stres"], dagitim=n["dagitim"], etkin=list(n["etkin"]), kurulum=list(n["kurulum"]), durum=durum,
        aksayan=dict(ort=o["ort"], aralik=o["aralik"]), zamaninda=yuvarla(1 - o["ort"] / gorev),
        zamaninda_aralik=None if o["aralik"] is None else yuvarla([max(0, 1 - o["aralik"][1] / gorev), min(1, 1 - o["aralik"][0] / gorev)]),
        yedekle=ort("yedekle"), yolda=ort("ariza"), onarim_saat=ort("onarim_dk", 60), periyodik=ort("periyodik"), hizmet_saat=ort("hizmet_dk", 60),
        atolye_bekleme_saat=ort("bekleme_dk", 60), yil_sonu_acik_is=ort("acik_is"), devreden_rutin=ort("devreden_rutin"),
        neden={k: yuvarla(v / S.n) for k, v in zip(filo.NEDENLER, neden)},
        dolu_saat={k: yuvarla(v / S.n / 60 / gun) for k, v in sorted(dolu.items())},
        doluluk={k: yuvarla(v / S.n / gun / sunulan[k]) for k, v in sorted(dolu.items())})


def karar_ayrintisi(M, S, D, karar, a):
    """Kazananın diğer uygun planlara göre eşlenmiş maliyet farkı. Aralığı sıfırı içeren plan ayrışmamış sayılır."""
    if not karar["en_iyi"]:
        return None
    iyi = tekrar_maliyeti(M, S, karar["en_iyi"], a)
    farklar = {}
    for k, r in D.items():
        if r["durum"] == "uygun" and k != karar["en_iyi"]:
            farklar[k] = ozet(x - y for x, y in zip(tekrar_maliyeti(M, S, k, a), iyi))
    return dict(npv=ozet(iyi), farklar=dict(sorted(farklar.items(), key=lambda x: (x[1]["ort"], x[0]))),
                ayrilmayan=[k for k, f in farklar.items() if f["aralik"][0] <= 0 <= f["aralik"][1]])


def kapasite(M, S, kod):
    """Yatırımsız yolda her yıl gerçekten zamanında çıkan görev ve hizmet eşiğinin korunduğu son yıl."""
    satirlar, son = [], 0
    for y, i in enumerate(S.yollar[kod][0], 1):
        durum, o = S.hizmet(i, M["hizmet"])
        gun = M["sinir"][y] - M["sinir"][y - 1]
        satirlar.append(dict(yil=y, istenen=yuvarla(S.gorev[y - 1] / gun), karsilanan=yuvarla((S.gorev[y - 1] - o["ort"]) / gun), durum=durum))
        if durum == "saglar" and son == y - 1:
            son = y
    return dict(plan=kod, yillar=satirlar, son_uygun_yil=son or None, lokomotif=sum(x["yil"] <= son for x in M["loklar"]) if son else None,
                gorev=satirlar[son - 1]["karsilanan"] if son else None)


def pencere_kaydi(M, S, kod):
    i = S.yollar[kod][0][0]
    satirlar = []
    for j, n in enumerate(PENCERE):
        v = [r[i][3][j] for r in S.ham]
        o = ortalama(len(v), sum(v), sum(x * x for x in v))
        satirlar.append(dict(gun=n, gorev=sum(sum((M["bas"].weekday() + d) % 7 in g["gunler"] and g["yil"] <= 1 for g in M["gorevler"]) for d in range(n)),
                             aksayan=dict(ort=o["ort"], aralik=o["aralik"])))
    return dict(plan=kod, satirlar=satirlar)


def sinamalar(M, veri, havuz, S, yollar, yalniz_iz=False):
    """Darboğaz: her kaynak ailesi bir birim artırılınca yıl başına kaç aksama kalkar? Kapatma: tek kaynak kapanınca son yıl kaç aksama eklenir?

    Karşılaştırılan ek kaynaksız yol ana koşudandır. Örnek iz de aynı anda üretilir. yalniz_iz: süre veya bütçe yetmediğinde diğerleri None kalır.
    """
    if yalniz_iz:
        is_ = iz_isi(M, veri, S, yollar)
        return None, None, iz_kaydi(M, S, is_[4], yollar, *havuz.kos([is_])[0])
    plan = {p["kod"]: p for p in M["planlar"]}
    dugumler, yol = agac(M, [plan[k] for k in yollar])
    n = min(M["duyarlilik"]["darbogaz"], S.n)
    aileler = [*M["islem"], "atolye"]
    olagan = [d for d in dugumler if not d["stres"]]  # Ortak kesinti yolu burada gerekmez, sıralar baştan kurulur.
    yeni = {id(d): i for i, d in enumerate(olagan)}
    olagan = [dict(d, ust=None if d["ust"] is None else yeni[id(dugumler[d["ust"]])]) for d in olagan]
    yol = {k: [yeni[id(dugumler[i])] for i in v[0]] for k, v in yol.items()}
    hatlar, ekipler, ufuk = M["temel"]["hatlar"], M["temel"]["ekipler"], M["temel"]["ufuk"]
    sinama = [((), (), 0)] + [(((h["id"], *ufuk),), (), 0) for h in hatlar] + [((), (e["id"],), 0) for e in ekipler] + [((), (), 1)]
    sonlar = [yol[k][-1] for k in yollar]
    parcalar = parcala(0, n)
    iz, *cikti = havuz.kos([iz_isi(M, veri, S, yollar)] + [("darbogaz", veri, ek, olagan, M["tohum"], r) for ek in aileler for r in parcalar]
                           + [("kapatma", veri, olagan, sonlar, sinama, M["tohum"], r) for r in parcalar])
    ham = {ek: [t for p in cikti[j * len(parcalar):(j + 1) * len(parcalar)] for t in p] for j, ek in enumerate(aileler)}
    kapali = [t for p in cikti[-len(parcalar):] for t in p]
    ana = [[0] * len(olagan) for _ in range(n)]
    for k in yollar:
        for i, j in zip(yol[k], S.yollar[k][0]):
            for r in range(n):
                ana[r][i] = S.ham[r][j][0][0]
    fark = lambda v: dict(zip(("ort", "aralik"), (lambda o: (o["ort"], o["aralik"]))(ortalama(len(v), sum(v), sum(x * x for x in v)))))
    darbogaz = []
    for k in yollar:
        satirlar = []
        for y, i in enumerate(yol[k], 1):
            azalan = {ek: fark([b[i] - x[i] for b, x in zip(ana, ham[ek])]) for ek in aileler}
            iyi = max(aileler, key=lambda ek: (azalan[ek]["ort"], -aileler.index(ek)))
            aksayan = yuvarla(sum(t[i] for t in ana) / n)
            satirlar.append(dict(yil=y, aksayan=aksayan, azalan=azalan, darbogaz=iyi if azalan[iyi]["ort"] > 0 else None))
        darbogaz.append(dict(plan=k, yillar=satirlar))
    adlar = [*((h["id"], h["ad"], "hat") for h in hatlar), *((e["id"], e["ad"], "ekip") for e in ekipler), ("ATL", M["atolye"]["ad"] + ", bir yer", "atolye")]
    return (dict(tekrar=n, aileler=aileler, planlar=darbogaz),
            dict(tekrar=n, gun=KAPATMA_GUN, yil=YIL, planlar=yollar, kaynaklar=[
                dict(id=no, ad=ad, tur=tur, ek={k: fark([t[p][j] - t[p][0] for t in kapali]) for p, k in enumerate(yollar)}) for j, (no, ad, tur) in enumerate(adlar, 1)]),
            iz_kaydi(M, S, iz_isi(M, veri, S, yollar)[4], yollar, *iz))


def iz_isi(M, veri, S, yollar):
    """Yatırımsız ve aday yolun toplam aksaması ortalamalara en yakın tekrar. Bütün düğümlerin izi aynı tekrardandır."""
    hedef = [sum(S.toplam[i][0] for i in S.yollar[k][0]) for k in (yollar[0], yollar[-1])]
    r = min(range(S.n), key=lambda j: (sum(abs(S.n * v - h) for v, h in zip(yol_aksamasi(S, j, yollar), hedef)), j))
    return "iz", veri, S.dugumler, M["tohum"], r, [S.yollar[k][0] for k in yollar]


def yol_aksamasi(S, r, yollar):
    return [sum(S.ham[r][i][0][0] for i in S.yollar[k][0]) for k in (yollar[0], yollar[-1])]


def iz_kaydi(M, S, r, yollar, iz, gunler, ayrinti):
    kod = "0123456789abcdefghijklmnopqrstuvwxyz"
    return dict(
        tekrar=r + 1, toplam=yol_aksamasi(S, r, yollar), harfler=dict(S="görevde", Y="yedek olarak görevde", H="hazır bekliyor", R="rutini bitmedi", K="atölye sırasında",
                                                  O="onarımda", B="periyodik bakımda", A="yolda arızalandı"),
        lokomotif=[x["id"] for x in M["loklar"]], hafta=[list(x) for x in M["haftalar"]],
        dugum=[dict(aksayan="".join(kod[v] for v in x["aksayan"]), ariza="".join(kod[v] for v in x["ariza"]), lok="".join(x["lok"]), gun=x["hafta_gun"][0])
               for _, x in sorted(iz.items())],
        gunler=[dict(gun=g, yil=y + 1, planlar={k: a[y] for k, a in zip(yollar, ayrinti)}) for y, g in enumerate(gunler)])


def alt_karar(M, S, a, ana):
    """Aynı tam sayım başka tohum veya koşulda. ana: ana deneyin seçimi, burada da uygun mu?"""
    D = degerlendir(M, S, a)
    k = sec(M, D)
    r = dict(tekrar=S.n, durum=k["durum"], secim=k["en_iyi"], npv=tl(D[k["en_iyi"]]["npv"]) if k["en_iyi"] else None, belirsiz_ucuz=k["belirsiz_ucuz"],
             aday=k["en_iyi"] or en_yakin(M, S, D), ana_durum=None, ana_npv=None, ana_fark=None, ayni=None)
    if ana and ana in S.yollar:
        r.update(ana_durum=D[ana]["durum"], ana_npv=tl(D[ana]["npv"]), ayni=k["en_iyi"] == ana)
        if k["en_iyi"] and k["en_iyi"] != ana:
            r["ana_fark"] = ozet(x - y for x, y in zip(tekrar_maliyeti(M, S, ana, a), tekrar_maliyeti(M, S, k["en_iyi"], a)))
    return r


def duyarlilik(M, S, D, karar, ham, dar, gorev):
    """Maliyet, iskonto, eşik ve bütçe aynı benzetimle yeniden değerlendirilir. Arıza, süre ve ortak kesinti yeniden benzetilir."""
    if M["eksik"]:
        return None
    tam_kume = len(S.yollar) == len(M["planlar"])

    def yeniden(**degis):
        a = ayar(M, **degis)
        d = degerlendir(M, S, a)
        k = sec(M, d)
        return dict(durum=k["durum"], secim=k["en_iyi"], npv=tl(d[k["en_iyi"]]["npv"]) if k["en_iyi"] else None, uygun=k["uygun"])

    iskonto = sorted({0, 400, M["iskonto"], 1200, 2000})
    esik = sorted({*M["duyarlilik"]["hizmet"], M["hizmet"]})
    kosul = []
    for k in M["duyarlilik"]["kosullar"]:
        if ("kosul", k["tur"], k["deger"]) not in ham:  # Bütçe veya süre yetmedi. Kipin kaydında eksik diye yazar.
            continue
        x = Ornek(*dar, ham["kosul", k["tur"], k["deger"]], gorev)
        kosul.append(dict(**k, **alt_karar(M, x, ayar(M), karar["en_iyi"])))
    return dict(
        iskonto=[dict(bp=bp, **yeniden(iskonto=bp)) for bp in iskonto], hizmet=[dict(bp=bp, **yeniden(hizmet=bp)) for bp in esik],
        butcesiz=yeniden(butcesiz=True) if tam_kume else None, stressiz=yeniden(stressiz=True), tutar=kat_esikleri(M, S, D, karar) if karar["en_iyi"] else [], kosul=kosul)

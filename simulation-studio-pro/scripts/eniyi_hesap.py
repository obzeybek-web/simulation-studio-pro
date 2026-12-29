"""Bütün planların karşılaştırılması ve tam bilginin değeri."""
from copy import deepcopy
from fractions import Fraction
from functools import lru_cache
from math import lcm, sqrt

import aralik
import arama
import dil
import motor
from canli import _beklenen_hizmet


def _ort(v):
    if not v or None in v:
        return None
    return v[0] if all(x == v[0] for x in v) else sum(v) / len(v)


def _sayi(x):
    if isinstance(x, Fraction):
        return int(x) if x.denominator == 1 else float(x)
    return x


@lru_cache(maxsize=None)
def _t(n, aile):
    return aralik.t_noktasi(n - 1, .025 / aile)


def aralik_kur(v, aile, ad):
    """Bonferroni düzeltmeli aralık. Üst uç None ise sınırsızdır."""
    if not v or None in v:
        return None
    n = len(v)
    if all(x == v[0] for x in v):
        q = (.025 / aile) ** (1 / n)
        alt = v[0] * q
        ust = alt + 1 - q if ad in ("asan_pay", "red_pay", "terk_pay") else None
        return [alt, ust]
    ort = sum(v) / n
    s = sqrt(sum((x - ort) ** 2 for x in v) / (n - 1))
    yari = _t(n, aile) * s / sqrt(n)
    return [ort - yari, ort + yari]


def _hedef(kisit, v, belirli, aile):
    ad = kisit["olcu"]["ad"]
    kesin = belirli or ad == "kaynak_adedi"
    ort = _ort(v)
    sinir = kisit["deger"]
    uclar = None if kesin else aralik_kur(v, aile, ad)
    karar = "belirsiz"
    if ort is not None:
        alt, ust = (ort, ort) if kesin else uclar
        alt, ust = (sinir if x is not None and abs(x - sinir) <= 1e-9 * max(1, abs(sinir)) else x for x in (alt, ust))
        if kisit["sinir"] == "en_cok":
            iyi = ust is not None and ust <= sinir
            kotu = alt > sinir
        else:
            iyi = alt >= sinir
            kotu = ust is not None and ust < sinir
        karar = "saglar" if iyi else "saglamaz" if kotu else "belirsiz"
    return dict(ort=ort, aralik=uclar, hukum=karar)


def hukum(kisit, v, belirli, aile):
    return _hedef(kisit, v, belirli, aile)["hukum"]


def _model(m, a, plan):
    pm = arama.uygula(m, a, plan)
    olculer = list(m["olculer"])
    if a["pareto"]:
        olculer.append(a["pareto"]["olcu"])
    if a["bilgi"]:
        olculer.append(a["bilgi"]["ceza"]["olcu"])
    pm.update(olculer=olculer, amac=None, kisitlar=a["hedefler"])
    return pm


def _kos(pm, j):
    if dil.belirli(pm):
        m = deepcopy(pm)
        alan = [(m, "ufuk"), (m, "isinma")] + [(o, "esik") for o in motor.olcu_listesi(m)]
        for t in m["turler"]:
            alan.append((t, "ilk"))
            alan.extend((d, "deger") for d in (t["gelis"], t["sabir"], *t["sure"]) if d)
        for x in m["isler"] or ():
            alan.append((x, "an"))
            alan.extend((x["sure"], i) for i, _ in enumerate(x["sure"] or ()))
        for v in (k["vardiya"] for k in m["kaynaklar"] if k["vardiya"]):
            alan.append((v, "dongu"))
            alan.extend((ab, i) for ab in v["acik"] for i in (0, 1))
        z = [(d, k, Fraction(repr(d[k]))) for d, k in alan if d[k] is not None]
        kat = lcm(*(x.denominator for _, _, x in z))
        if kat > 1 and max(x for _, _, x in z) * kat <= min(2**53, dil.ENCOK):
            for d, k, x in z:
                d[k] = int(x * kat)
            v = motor.kos(m, None, j)["olculer"]
            dk = ("bekleme_ort", "bekleme_en_uzun", "sistem_ort", "son_bitis")
            return [x / kat if x is not None and o["ad"] in dk else x for o, x in zip(motor.olcu_listesi(m), v)]
    return motor.kos(pm, None, j)["olculer"]


def _degistir(m, a, yol, deger):
    mm, aa = deepcopy(m), deepcopy(a)
    arama.yol_yaz(mm, aa, yol, deger)
    return mm, aa


def _degisimler(m, a):
    for d in a["duyarlilik"]:
        yol, yuzde = d["yol"], d["yuzde"]
        eski = arama.yol_oku(m, a, yol)
        for yon in ("azalt", "artir"):
            yield yol, yuzde, yon, arama.degis(eski, yuzde, yon)


def yuk(m, a):
    planlar = arama.planlar(m, a)
    r = 1 if dil.belirli(m) else m["tekrar"]

    def toplam(mm, aa):
        return sum(_beklenen_hizmet(arama.uygula(mm, aa, p)) for p in planlar) * r

    sonuc = toplam(m, a)
    for yol, _, _, deger in _degisimler(m, a):
        if not yol.startswith("/arama/"):
            sonuc += toplam(*_degistir(m, a, yol, deger))
    if a["bilgi"]:
        for deger in a["bilgi"]["degerler"]:
            sonuc += toplam(*_degistir(m, a, a["bilgi"]["yol"], deger))
    return sonuc


def _kademe(satirlar, sira, anahtarlar, hizmet, r, tamamla):
    en_iyi = next((anahtarlar[i] for i in sira if satirlar[i]["hukum"] == "saglar"), None)
    ek = 0
    for k in (2, 4):
        for i in sira:
            if en_iyi is not None and anahtarlar[i] >= en_iyi:
                break
            if satirlar[i]["hukum"] != "belirsiz":
                continue
            yeni = k * r
            artis = hizmet[i] * (yeni - satirlar[i]["tekrar"])
            if ek + artis > 6_000_000:
                return
            ek += artis
            tamamla(i, yeni)
            if satirlar[i]["hukum"] == "saglar":
                en_iyi = anahtarlar[i]


def _sonuc(satirlar, sira, anahtarlar, belirli):
    iyi = [i for i in sira if satirlar[i]["hukum"] == "saglar"]
    acik = sum(satirlar[i]["hukum"] == "belirsiz" and
               (not iyi or anahtarlar[i] < anahtarlar[iyi[0]]) for i in sira)
    tur = "kanitli" if belirli else "denemeyle"
    if not iyi:
        return dict(durum="belirsiz" if acik else "yok_" + tur, plan=None, acik=acik, es=[])
    secilen = iyi[0]
    es = [i + 1 for i in iyi[1:] if anahtarlar[i] == anahtarlar[secilen]]
    return dict(durum="aday" if acik else tur, plan=secilen + 1, acik=acik, es=es)


def _pareto(satirlar, maliyetler, pareto):
    if not pareto:
        return None
    isaret = 1 if pareto["yon"] == "kucult" else -1
    noktalar = [(s["no"], c, isaret * round(s["pareto_ort"], 9))
                for s, c in zip(satirlar, maliyetler) if s["pareto_ort"] is not None]
    return [no for no, c, x in noktalar
            if not any(d <= c and y <= x and (d < c or y < x) for _, d, y in noktalar)]


def _ara(m, a, onbellek, yol=None, deger=None):
    planlar = arama.planlar(m, a)
    belirli = dil.belirli(m)
    r = 1 if belirli else m["tekrar"]
    h = len(a["hedefler"])
    aile = len(planlar) * h * 3
    n_olcu = len(m["olculer"])
    anahtarlar = [arama.anahtar(a, p) for p in planlar]
    maliyetler = [arama.maliyet_kesri(a, p) if a["mod"] == "en_ucuz" else None
                  for p in planlar]
    sira = sorted(range(len(planlar)), key=lambda i: (anahtarlar[i], i))
    satirlar, hizmet = [], []

    def tamamla(i, n):
        p = planlar[i]
        pm = _model(m, a, p)
        tekrarlar = []
        for j in range(n):
            anahtar = (yol, deger, tuple(p), j)
            if anahtar not in onbellek:
                onbellek[anahtar] = _kos(pm, j)
            tekrarlar.append(onbellek[anahtar])
        # Hedefler, ek ölçüler bulunsa da daima son h sütundadır.
        hedefler = [_hedef(k, [t[j] for t in tekrarlar], belirli, aile)
                    for j, k in enumerate(a["hedefler"], -h)]
        kararlar = {x["hukum"] for x in hedefler}
        karar = ("saglamaz" if "saglamaz" in kararlar else
                 "saglar" if kararlar == {"saglar"} else "belirsiz")
        if n == r:
            hizmet.append(_beklenen_hizmet(pm))
            olculer = [_ort([t[j] for t in tekrarlar]) for j in range(n_olcu)]
            po = _ort([t[n_olcu] for t in tekrarlar]) if a["pareto"] else None
            satirlar.append(dict(no=i + 1, deger=[_sayi(x) for x in p],
                                maliyet=_sayi(maliyetler[i]), olculer=olculer, pareto_ort=po))
        satirlar[i].update(hukum=karar, tekrar=n, hedefler=hedefler)

    for i in range(len(planlar)):
        tamamla(i, r)
    if not belirli:
        _kademe(satirlar, sira, anahtarlar, hizmet, r, tamamla)
    return dict(belirli=belirli, planlar=satirlar,
                sonuc=_sonuc(satirlar, sira, anahtarlar, belirli),
                pareto=_pareto(satirlar, maliyetler, a["pareto"]))


def _ilk_minimum(v):
    sinir = min(v) + Fraction(1, 10**9)
    return next(i for i, x in enumerate(v, 1) if x <= sinir)


def _bilgi(m, a, belirli):
    b = a["bilgi"]
    if b is None:
        return None
    planlar = arama.planlar(m, a)
    r = 1 if belirli else m["tekrar"]
    aile = len(planlar) * len(b["degerler"])
    birim = Fraction(repr(b["ceza"]["birim"]))
    ad = b["ceza"]["olcu"]["ad"]
    agirlik = [Fraction(repr(x)) for x in b["olasilik"] or [1] * len(b["degerler"])]
    toplam = sum(agirlik)
    olasilik = [x / toplam for x in agirlik]
    maliyetler = [arama.maliyet_kesri(a, p) for p in planlar]
    tablo = []
    for deger in b["degerler"]:
        mm, aa = _degistir(m, a, b["yol"], deger)
        satir = []
        for p, maliyet in zip(planlar, maliyetler):
            pm = _model(mm, aa, p)
            j = len(pm["olculer"]) - 1
            v = [_kos(pm, k)[j] for k in range(r)]
            ort = _ort(v)
            uclar = None if belirli else aralik_kur(v, aile, ad)
            ham = (ort, *(uclar or (None, None)))
            satir.append(tuple(None if x is None else maliyet + birim * Fraction(x)
                               for x in ham))
        tablo.append(satir)

    def sutun(j):
        return [[x[j] for x in satir] for satir in tablo]

    def ozet(t):
        beklenen = [sum(p * x for p, x in zip(olasilik, v)) for v in zip(*t)]
        tam = sum(p * min(s) for p, s in zip(olasilik, t))
        return beklenen, tam

    orta = sutun(0)
    if any(None in s for s in orta):
        return dict(deger=None, bilgisiz=None, durumlar=None, aralik=None)
    beklenen, tam = ozet(orta)
    deger = float(max(0, min(beklenen) - tam))
    sinirlar = None
    if not belirli and all(None not in x for s in tablo for x in s):
        alt, alt_tam = ozet(sutun(1))
        ust, ust_tam = ozet(sutun(2))
        sinirlar = [float(max(0, min(alt) - ust_tam)), float(max(0, min(ust) - alt_tam))]
    return dict(deger=deger, bilgisiz=_ilk_minimum(beklenen),
                durumlar=[_ilk_minimum(s) for s in orta], aralik=sinirlar)


def coz(m, a):
    """Arama, duyarlılık ve tam bilgi hesabı. Girdiler korunur."""
    ortak = {}
    sonuc = _ara(m, a, ortak)
    asil = sonuc["sonuc"]
    duyarlilik = []
    for yol, yuzde, yon, deger in _degisimler(m, a):
        mm, aa = _degistir(m, a, yol, deger)
        aa.update(pareto=None, bilgi=None, duyarlilik=[])
        if yol.startswith("/arama/"):
            # Maliyet ve hedef sınırı ham ölçüleri değiştirmez.
            yeni = _ara(mm, aa, ortak)["sonuc"]
        else:
            yeni = _ara(mm, aa, {}, yol, deger)["sonuc"]
        ayni = yeni["plan"] == asil["plan"] and yeni["durum"] == asil["durum"]
        duyarlilik.append(dict(yol=yol, yuzde=yuzde, yon=yon, deger=deger,
                              durum=yeni["durum"], plan=yeni["plan"], ayni=ayni))
    sonuc.update(duyarlilik=duyarlilik, bilgi=_bilgi(m, a, sonuc["belirli"]))
    return sonuc

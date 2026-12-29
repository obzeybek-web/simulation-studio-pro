"""Atölye ayı modeli (atolye-1), olay motoru, kestirim, öneri, tanık ve yük hesabı."""
from bisect import bisect_left, bisect_right
import calendar
from datetime import date
from heapq import heappop, heappush
from itertools import accumulate
import math
import random

import motor

GUN = 1440
KUME = 40
IC = 25
YUK_SINIR = 5_000_000
TANIK_HATA = "TANIK · İki motor aynı girdide farklı sonuç verdi. Sonuç yazılmadı."
YUK_HATA = "ATOLYE · Koşu çok büyük. Seçenek veya araç sayısını azaltın."


def _aciklar(ac, kapa, gunler, bas, son_abs):
    """[bas, son_abs) penceresindeki açık aralıklar, bas'a göre birleşik."""
    sonuc = []
    for g in range(bas // GUN - 1, son_abs // GUN + 1):
        if (g - 1) % 7 not in gunler:
            continue
        a = max(g * GUN + ac, bas)
        b = min(g * GUN + (kapa if kapa > ac else kapa + GUN), son_abs)
        if a < b:
            ra, rb = a - bas, b - bas
            if sonuc and sonuc[-1][1] >= ra:
                sonuc[-1][1] = max(sonuc[-1][1], rb)
            else:
                sonuc.append([ra, rb])
    return sonuc


def _gerek(plan, tno, kesim, bas, son_abs):
    """Her tür için ay içindeki ayrı görev başlangıçlarında gereken adet."""
    fark = [{} for _ in tno]
    baslar = [set() for _ in tno]
    for p in plan:
        i = tno.get(p["tur"])
        if i is None:
            continue
        a, b = p["an"], p["an"] + p["sure"]
        if a >= son_abs or b <= bas:
            continue
        d = fark[i]
        d[a] = d.get(a, 0) + p["adet"]
        d[b] = d.get(b, 0) - p["adet"]
        if bas <= a < son_abs:
            baslar[i].add(a)
    gerek = []
    for d, bset in zip(fark, baslar):
        top, liste = 0, []
        for t in sorted(d):
            top += d[t]
            if t in bset:
                liste.append([t - kesim, top])
        gerek.append(liste)
    return gerek


def kur(veri, kesim, ay):
    """Kesim anında bilinen veriden atolye-1 modelini kurar."""
    yil, ay_no = ay
    gun = calendar.monthrange(yil, ay_no)[1]
    bas = date(yil, ay_no, 1).toordinal() * GUN
    if not 0 <= bas - kesim <= 31 * GUN:
        raise ValueError("FORM-DEGER · Kesim günü ay başından en çok 31 gün önce olabilir.")
    son_abs = bas + gun * GUN
    filo = [
        dict(f, son=None if f["son"] is not None and f["son"] > kesim else f["son"])
        for f in veri["filo"] if f["bas"] <= kesim
    ]
    turler = list(dict.fromkeys(f["tur"] for f in filo))
    tno = {t: i for i, t in enumerate(turler)}
    tur_arac = {f["arac"]: tno[f["tur"]] for f in filo}
    yerler = list(dict.fromkeys(y["yer"] for y in veri["yer"]))
    yno = {y: i for i, y in enumerate(yerler)}

    ariza = []
    for x in veri["ariza"]:
        if x["ariza"] < kesim and x["arac"] in tur_arac:
            g = x["giris"] if x["giris"] is not None and x["giris"] < kesim else None
            d = x["donus"] if g is not None and x["donus"] is not None and x["donus"] < kesim else None
            ariza.append((x["arac"], x["ariza"], g, d, yno[x["yer"]]))
    if not ariza:
        raise ValueError("FORM-VERI · Kayıt geçmişi 90 günden kısa.")
    kb = date.fromordinal(min(x[1] for x in ariza) // GUN).replace(day=1).toordinal() * GUN
    if kesim - kb < 90 * GUN:
        raise ValueError("FORM-VERI · Kayıt geçmişi 90 günden kısa.")
    if sum(1 for x in ariza if x[3] is not None) < 10:
        raise ValueError("FORM-VERI · Biten onarım sayısı 10'dan az.")

    bakim = [x for x in veri["bakim"] if x["arac"] in tur_arac]
    kapali = {}
    for ad, ar, _, d, _ in ariza:
        kapali.setdefault(ad, []).append((ar, kesim if d is None else d))
    for x in bakim:
        kapali.setdefault(x["arac"], []).append((x["giris"], x["giris"] + x["sure"]))
    for liste in kapali.values():
        liste.sort()

    maruz = [0] * len(turler)
    for f in filo:
        a = max(kb, f["bas"])
        b = kesim if f["son"] is None else min(kesim, f["son"])
        if a >= b:
            continue
        t, sure_top = a, 0
        for s, e in kapali.get(f["arac"], ()):
            if s >= b:
                break
            if e <= a:
                continue
            s, e = max(s, a), min(e, b)
            if s > t:
                sure_top += s - t
            if e > t:
                t = e
        maruz[tno[f["tur"]]] += sure_top + (b - t)

    ariza_say = [[0] * len(yerler) for _ in turler]
    sure = [[] for _ in yerler]
    for ad, _, g, d, y in ariza:
        ariza_say[tur_arac[ad]][y] += 1
        if g is not None:
            sure[y].append([d - g, 1] if d is not None else [kesim - g, 0])

    arac = [{"ad": f["arac"], "tur": tno[f["tur"]], "bakim": [], "is": None} for f in filo if f["son"] is None]
    filo_say = [0] * len(turler)
    for a in arac:
        filo_say[a["tur"]] += 1
    gorunur = [i for i, n in enumerate(filo_say) if n >= 5]
    if not gorunur:
        raise ValueError("FORM-VERI · En az 5 araçlı tür yok.")
    gerek = _gerek(veri["plan"], tno, kesim, bas, son_abs)
    if not any(gerek[i] for i in gorunur):
        raise ValueError("FORM-VERI · Görünür türlerin bu ayda görevi yok.")

    ano = {a["ad"]: a for a in arac}
    for x in sorted(bakim, key=lambda x: x["giris"]):
        a = ano.get(x["arac"])
        if a is None:
            continue
        g = x["giris"]
        if kesim <= g < son_abs:
            a["bakim"].append([g - kesim, x["sure"], yno[x["yer"]]])
        elif g < kesim < g + x["sure"]:
            a["is"] = {"yer": yno[x["yer"]], "giris": None, "gecen": None, "kalan": g + x["sure"] - kesim}
    for ad, ar, g, d, y in ariza:
        if d is None and ad in ano:
            ano[ad]["is"] = (
                {"yer": y, "giris": None, "gecen": kesim - g, "kalan": None}
                if g is not None else
                {"yer": y, "giris": ar - kesim, "gecen": None, "kalan": None}
            )

    temel = {y["yer"]: y for y in veri["yer"] if y["secenek"] == 1}
    secenekler = []
    for s in sorted({y["secenek"] for y in veri["yer"]}):
        sec = temel | {y["yer"]: y for y in veri["yer"] if y["secenek"] == s}
        secenekler.append([
            {"adet": sec[ad]["adet"], "acik": _aciklar(sec[ad]["ac"], sec[ad]["kapa"], sec[ad]["gunler"], kesim, son_abs)}
            for ad in yerler
        ])
    return {
        "sema": "atolye-1",
        "gun": gun,
        "kay": (bas - kesim) // GUN,
        "son": son_abs - kesim,
        "turler": turler,
        "yerler": yerler,
        "arac": arac,
        "secenekler": secenekler,
        "gerek": gerek,
        "maruz": maruz,
        "ariza": ariza_say,
        "sure": sure,
    }


def km(liste):
    """Kaplan–Meier birikimli süre dağılımı: [değerler, birikim]."""
    k = sorted(liste, key=lambda x: (x[0], not x[1]))
    n, pay, payda, deger, bir, i = len(k), 1, 1, [], [], 0  # S = pay / payda, tam sayı: eşitlikler kaymasın.
    while i < n:
        j, d = i, 0
        while j < n and k[j][0] == k[i][0]:
            d += k[j][1]
            j += 1
        if j == n and d == 0:
            d = j - i
        if d:
            pay, payda = pay * (n - i - d), payda * (n - i)
            deger.append(k[i][0])
            bir.append((payda - pay) / payda)
        i = j
    if bir:
        bir[-1] = 1.0
    return [deger, bir]


def kume(m, r):
    """Bir parametre kümesi çeker: yer bazlı arıza hızları ve süre dağılımları."""
    ariza, maruz = m["ariza"], m["maruz"]
    n_tur, n_yer = len(m["turler"]), len(m["yerler"])
    ny = [sum(ariza[i][y] for i in range(n_tur)) for y in range(n_yer)]
    toplam_n, toplam_t = sum(ny), sum(maruz)
    ek = toplam_t / toplam_n if toplam_n else 0.0
    hiz = [
        [
            r.gammavariate(ariza[i][y] + ny[y] / toplam_n, 1.0 / (maruz[i] + ek))
            if ny[y] and maruz[i] + ek > 0 else 0.0
            for y in range(n_yer)
        ]
        for i in range(n_tur)
    ]
    ortak = [x for h in m["sure"] for x in h]
    sure = []
    for h in m["sure"]:
        havuz = h if sum(e for _, e in h) >= 10 else ortak
        sure.append(km(r.choices(havuz, k=len(havuz))))
    return {"hiz": hiz, "sure": sure}


def sure_cek(dag, u):
    """Birikimli dağılımdan b[i] > u olan ilk değeri çeker."""
    d, b = dag
    return d[min(bisect_right(b, u), len(d) - 1)]


def kalan(dag, gecen, u):
    """Geçen süreden uzun olduğu bilinen işin kalan süresini çeker."""
    d, b = dag
    i = bisect_right(d, gecen)
    if i == len(d):
        return sure_cek(dag, u)
    alt = b[i - 1] if i else 0.0
    return sure_cek(dag, alt + u * (1 - alt)) - gecen


def cekici(m, kume, r):
    """Tek tekrar için başlangıç kalan sürelerini ve araç bazlı sonraki(v) çekicisini kurar."""
    hiz, sure = kume["hiz"], kume["sure"]
    son, arac = m["son"], m["arac"]
    topl = [sum(h) for h in hiz]
    bir = []
    for h, t in zip(hiz, topl):
        if t > 0:
            b = list(accumulate(x / t for x in h))
            son_y = max(i for i, x in enumerate(h) if x > 0)
            for i in range(son_y, len(b)):
                b[i] = 1.0
            bir.append(b)
        else:
            bir.append([1.0])
    kalanlar = {}
    for v, a in enumerate(arac):
        is_ = a["is"]
        if is_ is None:
            continue
        if is_["kalan"] is not None:
            kalanlar[v] = is_["kalan"]
        elif is_["gecen"] is not None:
            kalanlar[v] = kalan(sure[is_["yer"]], is_["gecen"], r.random())
        else:
            kalanlar[v] = sure_cek(sure[is_["yer"]], r.random())
    tohumlar = [r.getrandbits(64) for _ in arac]
    akislar = [None] * len(arac)
    arac_tur = [a["tur"] for a in arac]

    def sonraki(v):
        q = akislar[v]
        if q is None:
            q = akislar[v] = random.Random(tohumlar[v])
        t = arac_tur[v]
        h_top = topl[t]
        if h_top <= 0:
            return son + 1, 0, sure_cek(sure[0], q.random())
        dk = max(1, math.ceil(-math.log(1.0 - q.random()) / h_top))
        y = min(bisect_right(bir[t], q.random()), len(bir[t]) - 1)
        return dk, y, sure_cek(sure[y], q.random())

    return kalanlar, sonraki


def benzet(m, s, kalanlar, sonraki):
    """s. seçenek için atolye-1 olay benzetimini yürütür."""
    son, arac = m["son"], m["arac"]
    yerler = m["secenekler"][s]
    n_yer = len(yerler)
    adet = [y["adet"] for y in yerler]
    acik = [([a for a, _ in y["acik"]], y["acik"]) for y in yerler]
    dolu = [0] * n_yer
    kuyruk = [[] for _ in range(n_yer)]
    bekle = [None] * n_yer
    olay, isler = [], []
    serviste = [False] * len(arac)
    bakim_i = [0] * len(arac)
    bakimlar = [a["bakim"] for a in arac]
    ariza = [None] * len(arac)

    def servise(v, t):
        d, y, su = sonraki(v)
        serviste[v] = True
        ariza[v] = (t + d, y, su)
        b = bakimlar[v]
        if bakim_i[v] < len(b) and b[bakim_i[v]][0] <= t:
            heappush(olay, (t, 1, v))
        if t + d < son:
            heappush(olay, (t + d, 2, v))

    for v, a in enumerate(arac):
        for an, _, _ in a["bakim"]:
            if 0 < an < son:
                heappush(olay, (an, 1, v))
        is_ = a["is"]
        if is_ is None:
            servise(v, 0)
        else:
            y, su = is_["yer"], kalanlar[v]
            if is_["giris"] is None:
                dolu[y] += 1
                isler.append((v, y, None, 0, su))
                if su < son:
                    heappush(olay, (su, 0, v, y))
            else:
                kuyruk[y].append((is_["giris"], v, su))

    degisen = set(range(n_yer))
    t = 0
    while t < son:
        while olay and olay[0][0] == t:
            o = heappop(olay)
            tip, v = o[1], o[2]
            if tip == 0:
                y = o[3]
                dolu[y] -= 1
                degisen.add(y)
                servise(v, t)
            elif tip == 1:
                b = bakimlar[v]
                if serviste[v] and bakim_i[v] < len(b) and b[bakim_i[v]][0] <= t:
                    _, su, y = b[bakim_i[v]]
                    bakim_i[v] += 1
                    serviste[v] = False
                    kuyruk[y].append((t, v, su))
                    degisen.add(y)
            elif tip == 2:
                if serviste[v] and ariza[v][0] == t:
                    _, y, su = ariza[v]
                    serviste[v] = False
                    kuyruk[y].append((t, v, su))
                    degisen.add(y)
            else:
                bekle[v] = None
                degisen.add(v)

        for y in degisen:
            q = kuyruk[y]
            if not q:
                continue
            baslar, ar = acik[y]
            i = bisect_right(baslar, t) - 1
            if i >= 0 and t < ar[i][1]:
                bos = adet[y] - dolu[y]
                if bos > 0:
                    if len(q) > 1:
                        q.sort()
                    n = min(len(q), bos)
                    for g, v, su in q[:n]:
                        isler.append((v, y, g, t, t + su))
                        if t + su < son:
                            heappush(olay, (t + su, 0, v, y))
                    del q[:n]
                    dolu[y] += n
            elif bekle[y] is None and i + 1 < len(baslar):
                acilis = baslar[i + 1]
                if acilis < son:
                    bekle[y] = acilis
                    heappush(olay, (acilis, 3, y))
        degisen.clear()
        if not olay or olay[0][0] >= son:
            break
        t = olay[0][0]

    for y, q in enumerate(kuyruk):
        for g, v, _ in q:
            isler.append((v, y, g, None, None))
    return isler


def aksama(m, isler):
    """İş listesinden aksayan (gün, tür) kümesini (gün 1'den) hesaplar."""
    n_tur = len(m["turler"])
    filo = [0] * n_tur
    arac_tur = [a["tur"] for a in m["arac"]]
    for tur in arac_tur:
        filo[tur] += 1
    anlar, ger = [], []
    for g in m["gerek"]:
        if g:
            a, k = zip(*g)
            anlar.append(a)
            ger.append(k)
        else:
            anlar.append(())
            ger.append(())
    fark = {}
    for v, _, g, _, bi in isler:
        tur = arac_tur[v]
        a = anlar[tur]
        if not a:
            continue
        i = bisect_left(a, 0 if g is None else g)
        j = len(a) if bi is None else bisect_left(a, bi)
        if i < j:
            f = fark.get(tur)
            if f is None:
                f = fark[tur] = [0] * (len(a) + 1)
            f[i] += 1
            f[j] -= 1
    kay, sonuc = m["kay"], set()
    for tur in range(n_tur):
        a = anlar[tur]
        if not a:
            continue
        f_tur = filo[tur]
        f = fark.get(tur)
        if f is None:
            for an, req in zip(a, ger[tur]):
                if f_tur < req:
                    sonuc.add((an // GUN - kay + 1, tur))
        else:
            for an, req, k in zip(a, ger[tur], accumulate(f)):
                if f_tur - k < req:
                    sonuc.add((an // GUN - kay + 1, tur))
    return sonuc


def kestir(m, ilk=None):
    """40 küme × 25 tekrar ile olasılık, küme ortalaması, toplam ve doluluğu hesaplar. ilk listesine ilk tekrarın işleri eklenir (tanık için)."""
    n_sec, n_yer, n_tur = len(m["secenekler"]), len(m["yerler"]), len(m["turler"])
    n_arac = len(m["arac"])
    filo = [0] * n_tur
    for a in m["arac"]:
        filo[a["tur"]] += 1
    gorunur = {i for i, n in enumerate(filo) if n >= 5}
    ay_bas, ay_son = m["kay"] * GUN, m["son"]
    ay_dk = m["gun"] * GUN
    payda = [[y["adet"] * ay_dk for y in sec] for sec in m["secenekler"]]

    say = [{} for _ in range(n_sec)]
    kumeler = [[] for _ in range(n_sec)]
    toplam = [[] for _ in range(n_sec)]
    doluluk_top = [[0.0] * n_yer for _ in range(n_sec)]

    kr = random.Random("atolye-1|kume")
    for k in range(KUME):
        km_p = kume(m, kr)
        kume_top = [0] * n_sec
        for j in range(IC):
            tr = random.Random(f"atolye-1|{k}|{j}")
            kalanlar, ham = cekici(m, km_p, tr)
            defter = [[] for _ in range(n_arac)]
            for s in range(n_sec):
                kac = [0] * n_arac

                def sonraki(v, _kac=kac, _d=defter, _f=ham):
                    i = _kac[v]
                    _kac[v] = i + 1
                    dv = _d[v]
                    if i == len(dv):
                        dv.append(_f(v))
                    return dv[i]

                isler = benzet(m, s, kalanlar, sonraki)
                if ilk is not None and not k and not j:
                    ilk.append(isler)
                a = aksama(m, isler)
                say_s = say[s]
                gor = 0
                for x in a:
                    say_s[x] = say_s.get(x, 0) + 1
                    if x[1] in gorunur:
                        gor += 1
                kume_top[s] += gor
                toplam[s].append(gor)

                calisma = [0] * n_yer
                for _, y, _, b, bi in isler:
                    if b is not None:
                        o = min(bi, ay_son) - max(b, ay_bas)
                        if o > 0:
                            calisma[y] += o
                dt_s, p_s = doluluk_top[s], payda[s]
                for y in range(n_yer):
                    r_y = calisma[y] / p_s[y]
                    dt_s[y] += 1.0 if r_y > 1.0 else r_y
        for s in range(n_sec):
            kumeler[s].append(kume_top[s] / IC)

    kay, tekrar = m["kay"], KUME * IC
    hucreler = [
        (g, tur)
        for tur, liste in enumerate(m["gerek"])
        for g in dict.fromkeys(an // GUN - kay + 1 for an, _ in liste)
    ]
    p = [{h: c.get(h, 0) / tekrar for h in hucreler} for c in say]
    doluluk = [[x / tekrar for x in sat] for sat in doluluk_top]
    return {"p": p, "kume": kumeler, "toplam": toplam, "doluluk": doluluk}


def oner(kume):
    """Küme ortalamalarından en iyi seçeneği ve ikinciyle farkını döndürür."""
    if len(kume) < 2:
        return None
    ort = [round(sum(x) / len(x), 9) for x in kume]
    sira = sorted(range(len(ort)), key=lambda i: (ort[i], i))
    a, b = sira[0], sira[1]
    f = [round(y - x, 9) for x, y in zip(kume[a], kume[b])]
    o = round(sum(f) / len(f), 9)
    alt, ust = min(f), max(f)
    return {"no": a + 1, "rakip": b + 1, "fark": o, "aralik": [alt, ust], "kesin": alt > 0 and o >= 0.5}


def tanik(m, s, isler):
    """İlk tekrarın işlerini model-1 ile doğrular; fark varsa ValueError atar."""
    if not isler or len(isler) > 500:
        return False
    son, sec = m["son"], m["secenekler"][s]
    n_yer = len(sec)
    girmis = [[] for _ in range(n_yer)]
    obur = []
    for is_ in isler:
        v, y, g, bas, bi = is_
        if g is None:
            if bas != 0 or bi is None or bi < 1:
                raise ValueError(TANIK_HATA)
            girmis[y].append(is_)
        else:
            if (bas is None) != (bi is None) or g >= son:
                raise ValueError(TANIK_HATA)
            if bas is not None and (bas < max(0, g) or bi <= bas):
                raise ValueError(TANIK_HATA)
            obur.append(is_)

    cevrilen, beklenen = [], []
    for y in range(n_yer):
        liste = girmis[y]
        adet = sec[y]["adet"]
        if len(liste) > adet:
            liste = sorted(liste, key=lambda x: (x[4], x[0]))[-adet:]
        for _, _, _, _, bi in liste:
            cevrilen.append((0, bi + 1, y))
            beklenen.append(0)
    for _, y, g, bas, bi in sorted(obur, key=lambda x: (x[2], x[0])):
        cevrilen.append((max(0, g) + 1, 1 if bas is None else bi - bas, y))
        beklenen.append(None if bas is None else bas + 1)

    kaynaklar = [
        {
            "ad": f"Y{i}",
            "adet": y["adet"],
            "vardiya": {"dongu": None, "acik": [[0, 1]] + [[a + 1, b + 1] for a, b in y["acik"]]},
        }
        for i, y in enumerate(sec)
    ]
    m1 = {
        "sema": "model-1",
        "kaynaklar": kaynaklar,
        "asamalar": [{"ad": "A1", "kaynaklar": [k["ad"] for k in kaynaklar], "sinir": None}],
        "turler": [{"ad": "T1", "gelis": None, "ilk": None, "sure": [None], "oncelik": 1, "sabir": None}],
        "isler": [
            {"ad": f"I{k}", "tur": "T1", "an": an, "sure": [su], "kaynaklar": [f"Y{y}"]}
            for k, (an, su, y) in enumerate(cevrilen, 1)
        ],
        "kural": "sira",
        "esitlik": "satir",
        "tasma": True,
        "ufuk": son + 1,
        "isinma": 0,
        "tekrar": 1,
        "tohum": 0,
        "karar": None,
        "olculer": [{"ad": "biten", "tur": None, "kaynak": None, "esik": None}],
        "amac": None,
        "kisitlar": [],
    }
    iz = motor.kos(m1, iz=True)["iz"]
    if len(iz) != len(beklenen) or any(satir["baslangic"] != bek for satir, bek in zip(iz, beklenen)):
        raise ValueError(TANIK_HATA)
    return True


def yuk(m):
    """Modelin kestirim için tahmini toplam iş yükünü döndürür."""
    filo = [0] * len(m["turler"])
    for a in m["arac"]:
        filo[a["tur"]] += 1
    n_tur = [sum(satir) for satir in m["ariza"]]
    toplam_n, toplam_t = sum(n_tur), sum(m["maruz"])
    ariza = 0.0
    if toplam_n and toplam_t:
        ek = toplam_t / toplam_n
        ariza = sum(filo[i] * (n_tur[i] + 1) / (m["maruz"][i] + ek) for i in range(len(filo))) * m["son"]
    bakim = sum(len(a["bakim"]) for a in m["arac"])
    return (ariza + bakim) * KUME * IC * len(m["secenekler"])


def yuk_denetle(yuk):
    """Tahmini yük sınırı aşıyorsa koşuyu reddeder."""
    if yuk > YUK_SINIR:
        raise ValueError(YUK_HATA)

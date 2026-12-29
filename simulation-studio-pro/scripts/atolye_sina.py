"""Geri sınama: sınanacak aylar, üç basit yöntem, blok farkları ve hüküm."""
from bisect import bisect_left
import calendar
from datetime import date
from fractions import Fraction
from itertools import accumulate
import math

import aralik
import atolye

GUN = 1440


def _gorunur(m):
    filo = [0] * len(m["turler"])
    for a in m["arac"]:
        filo[a["tur"]] += 1
    return filo, {i for i, n in enumerate(filo) if n >= 5}


def _hucreler(m, gorunur, ay_bas_gun, olan):
    kay = m["kay"]
    return [
        (g, tur)
        for tur, liste in enumerate(m["gerek"]) if tur in gorunur
        for g in dict.fromkeys(an // GUN - kay + 1 for an, _ in liste)
        if (ay_bas_gun + g - 1, m["turler"][tur]) in olan
    ]


def _t_aralik(xs):
    n = len(xs)
    ort = sum(xs) / n
    s = math.sqrt(sum((x - ort) ** 2 for x in xs) / (n - 1))
    yari = aralik.t_noktasi(n - 1, 0.025) * s / math.sqrt(n)
    return [ort, ort - yari, ort + yari]


def aylar(veri):
    """Geri sınama koşullarını sağlayan en yeni en çok 12 ayı kronolojik döndürür."""
    if not veri["ariza"] or not veri["plan"] or not veri["kayit"]:
        return []
    kb = date.fromordinal(min(x["ariza"] for x in veri["ariza"]) // GUN).replace(day=1).toordinal() * GUN
    kayit_gun = sorted(k["gun"] for k in veri["kayit"])
    son_kayit = kayit_gun[-1]
    kayit_var = {(k["gun"], k["tur"]) for k in veri["kayit"]}
    adaylar = sorted({(d.year, d.month) for p in veri["plan"] for d in (date.fromordinal(p["an"] // GUN),)})
    uygun = []
    for ay in adaylar:
        yil, ay_no = ay
        ay_bas_gun = date(yil, ay_no, 1).toordinal()
        bas = ay_bas_gun * GUN
        if bas - kb < 90 * GUN or son_kayit < ay_bas_gun + calendar.monthrange(yil, ay_no)[1] - 1:
            continue
        if bisect_left(kayit_gun, ay_bas_gun) < 30:
            continue
        try:
            m = atolye.kur(veri, bas, ay)
        except ValueError as e:
            if str(e).startswith("FORM-VERI"):
                continue
            raise
        _, gorunur = _gorunur(m)
        if len(_hucreler(m, gorunur, ay_bas_gun, kayit_var)) >= 10:
            uygun.append(ay)
    return uygun[-12:]


def basit(veri, kesim, m):
    """Kesim anında bilinen veriden üç basit yöntemin (a, b, c) olasılıklarını döndürür."""
    turler = m["turler"]
    tno = {t: i for i, t in enumerate(turler)}
    n_tur = len(turler)
    ay_bas_gun = kesim // GUN + m["kay"]

    x_a, n_a, x_b, n_b = [0] * n_tur, [0] * n_tur, {}, {}
    for k in veri["kayit"]:
        if (k["gun"] + 1) * GUN > kesim:
            continue
        i = tno.get(k["tur"])
        if i is None:
            continue
        aks = k["karsilanan"] < k["istenen"]
        n_a[i] += 1
        x_a[i] += aks
        hg = (i, (k["gun"] - 1) % 7)
        n_b[hg] = n_b.get(hg, 0) + 1
        x_b[hg] = x_b.get(hg, 0) + aks

    filo = [
        dict(f, son=None if f["son"] is not None and f["son"] > kesim else f["son"])
        for f in veri["filo"] if f["bas"] <= kesim
    ]
    tur_arac, filo_arac, filo_tur = {}, {}, [[] for _ in range(n_tur)]
    for f in filo:
        i = tno.get(f["tur"])
        if i is None:
            continue
        tur_arac[f["arac"]] = i
        ar = (f["bas"], kesim if f["son"] is None else f["son"])
        filo_tur[i].append(ar)
        filo_arac.setdefault(f["arac"], []).append(ar)

    kapali, en_eski = {}, None
    for x in veri["ariza"]:
        if x["ariza"] < kesim and x["arac"] in tur_arac:
            if en_eski is None or x["ariza"] < en_eski:
                en_eski = x["ariza"]
            g = x["giris"] if x["giris"] is not None and x["giris"] < kesim else None
            d = x["donus"] if g is not None and x["donus"] is not None and x["donus"] < kesim else None
            kapali.setdefault(x["arac"], []).append((x["ariza"], kesim if d is None else d))
    for x in veri["bakim"]:
        if x["arac"] in tur_arac and x["giris"] < kesim:
            kapali.setdefault(x["arac"], []).append((x["giris"], min(kesim, x["giris"] + x["sure"])))

    dis_tur = [[] for _ in range(n_tur)]
    for arac, liste in kapali.items():
        birl = []
        for a, e in sorted(liste):
            if birl and a <= birl[-1][1]:
                if e > birl[-1][1]:
                    birl[-1][1] = e
            elif e > a:
                birl.append([a, e])
        i = tur_arac[arac]
        for fb, fe in filo_arac[arac]:
            for a, e in birl:
                if a >= fe:
                    break
                if e > fb:
                    s, b = max(a, fb), min(e, fe)
                    if s < b:
                        dis_tur[i].append((s, b))

    ilk = date.fromordinal(en_eski // GUN).replace(day=1).toordinal() if en_eski is not None else kesim // GUN
    n_gun = max(0, kesim // GUN - ilk)

    def say(liste, saat):
        d = [0] * (n_gun + 1)
        z = ilk * GUN + saat
        for a, e in liste:
            u, v = min(n_gun, max(0, -((z - a) // GUN))), min(n_gun, max(0, -((z - e) // GUN)))
            if u < v:
                d[u] += 1
                d[v] -= 1
        return list(accumulate(d[:n_gun]))

    filo_say, _ = _gorunur(m)
    kay = m["kay"]
    p_a, p_b, p_c, defter = {}, {}, {}, {}
    for i, liste in enumerate(m["gerek"]):
        gunler = {}
        for an, req in liste:
            gunler.setdefault(an // GUN - kay + 1, []).append((an % GUN, req))
        for g, gorevler in gunler.items():
            h = (g, i)
            p_a[h] = (x_a[i] + 0.5) / (n_a[i] + 1)
            hg = (i, (ay_bas_gun + g - 2) % 7)
            p_b[h] = (x_b.get(hg, 0) + 0.5) / (n_b.get(hg, 0) + 1)
            if not n_gun:
                p_c[h] = 0.5
                continue
            kotu, var = [False] * n_gun, [False] * n_gun
            for saat, req in gorevler:
                anahtar = (i, saat)
                if anahtar not in defter:
                    defter[anahtar] = [
                        (f - x) / f if f else None
                        for f, x in zip(say(filo_tur[i], saat), say(dis_tur[i], saat))
                    ]
                esik = req - 1e-9
                for k_g, o in enumerate(defter[anahtar]):
                    if o is not None:
                        var[k_g] = True
                        if o * filo_say[i] < esik:
                            kotu[k_g] = True
            n_var = sum(var)
            p_c[h] = sum(kotu) / n_var if n_var else 0.5
    return [p_a, p_b, p_c]


def hukum(aylar):
    """Ay ve blok farklarından geri sınama hükmünü verir."""
    bloklar = [b for a in aylar for b in a]
    if len(aylar) < 3 or len(bloklar) < 6:
        return "yetersiz-veri"
    ar = [_t_aralik([b[j] for b in bloklar]) for j in range(3)]
    if all(alt > 0 for _, alt, _ in ar):
        # Aylık fark toplamının işareti ondalık yazımların tam toplamıyla belirlenir.
        iyi = sum(all(sum(Fraction(repr(b[j])) for b in a) > 0 for j in range(3)) for a in aylar)
        return "daha-iyi" if 5 * iyi >= 4 * len(aylar) else "ayirt-edilemedi"
    return "daha-kotu" if any(ust < 0 for _, _, ust in ar) else "ayirt-edilemedi"


def sina(veri):
    """Sınanabilir geçmiş aylarda modeli üç basit yöntemle karşılaştırır."""
    secili = aylar(veri)
    bos = {"aylar": [], "n": 0, "puan": None, "farklar": None, "blok": 0, "hukum": "yetersiz-veri"}
    if len(secili) < 3:
        return bos
    olan = {(k["gun"], k["tur"]): k["karsilanan"] < k["istenen"] for k in veri["kayit"]}
    hazir, blok_say = [], 0
    for ay in secili:
        yil, ay_no = ay
        ay_bas_gun = date(yil, ay_no, 1).toordinal()
        bas = ay_bas_gun * GUN
        m = atolye.kur(veri, bas, ay)
        m["secenekler"] = m["secenekler"][:1]
        _, gorunur = _gorunur(m)
        hucre = _hucreler(m, gorunur, ay_bas_gun, olan)
        blok_say += len({min((g - 1) // 7, 3) for g, _ in hucre})
        hazir.append((ay, ay_bas_gun, bas, m, hucre))
    if blok_say < 6:
        return bos

    ay_sonuc, ay_blok, genel_top, genel_n = [], [], [0.0] * 4, 0
    for (yil, ay_no), ay_bas_gun, bas, m, hucre in hazir:
        hepsi = (atolye.kestir(m)["p"][0], *basit(veri, bas, m))
        top, bl = [0.0] * 4, {}
        for g, tur in hucre:
            o = olan[(ay_bas_gun + g - 1, m["turler"][tur])]
            s = [(u[(g, tur)] - o) ** 2 for u in hepsi]
            for j in range(4):
                top[j] += s[j]
            y = bl.setdefault(min((g - 1) // 7, 3), [0.0] * 3)
            for j in range(3):
                y[j] += s[j + 1] - s[0]
        h = len(hucre)
        ay_sonuc.append({"ay": f"{yil:04d}-{ay_no:02d}", "n": h, "puan": [x / h for x in top]})
        ay_blok.append([[round(x, 13) for x in bl[k]] for k in sorted(bl)])
        for j in range(4):
            genel_top[j] += top[j]
        genel_n += h

    tum_blok = [b for a in ay_blok for b in a]
    return {
        "aylar": ay_sonuc,
        "n": genel_n,
        "puan": [x / genel_n for x in genel_top],
        "farklar": [_t_aralik([b[j] for b in tum_blok]) for j in range(3)],
        "blok": len(tum_blok),
        "hukum": hukum(ay_blok),
    }

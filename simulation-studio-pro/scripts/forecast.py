"""F2. Bir günlük koşullu modelin sıralı sınaması. Python 3.12+."""
import argparse
import hashlib
import json
import math
import os
import sys
from datetime import date, timedelta
from pathlib import Path
from statistics import (NormalDist, correlation, fmean, linear_regression,
                        median, pstdev)

ORNEK = Path(__file__).resolve().parents[1] / "examples/series.json"
GUN = timedelta(days=1)
ALAN = set("tur birim kesim rejim isinma sansur esik etki tavan aile satir".split())


def kontrol(kosul, mesaj):
    if not kosul:
        raise ValueError(mesaj)


def nesne(ciftler):
    d = dict(ciftler)
    kontrol(len(d) == len(ciftler), "Tekrarlı anahtar")
    return d


def tarih(s):
    kontrol(isinstance(s, str), "Tarih metin olmalı")
    t = date.fromisoformat(s)
    kontrol(t.isoformat() == s, "ISO gün gerekli")
    return t


def sayi(x):
    return type(x) in (float, int) and (x == 0 or 1e-6 <= abs(x) <= 1e9)


def dogrula(d):
    kontrol(type(d) is dict and set(d) == ALAN, "Kapalı seri şeması gerekli")
    kontrol(d["tur"] in ("sentetik", "olcum") and d["birim"] in ("adet", "dk", "puan"),
            "Kaynak türü veya birim geçersiz")
    kontrol(d["sansur"] is False, "Sansürlü veya eksik seri desteklenmiyor")
    kontrol(sayi(d["esik"]) and sayi(d["etki"]) and sayi(d["tavan"])
            and 0 < d["etki"] < d["tavan"], "Eşik, asgari etki veya tavan geçersiz")
    kontrol(type(d["aile"]) is int and 1 <= d["aile"] <= 10000, "Sınama sayısı gerekli")
    w, rows = d["isinma"], d["satir"]
    kontrol(type(w) is int and 0 <= w <= 1000 and d["rejim"] in ("takvim", "denge")
            and (not w or d["rejim"] == "denge" and d["tur"] == "sentetik"),
            "Yalnız sentetik denge koşusunda başlangıç atılabilir")
    kontrol(type(rows) is list and 100 + w <= len(rows) <= 10000, "100–10000 gün gerekli")
    son = None
    for i, row in enumerate(rows, 1):
        kontrol(type(row) is list and len(row) == 4 and sayi(row[2])
                and type(row[3]) is bool, f"Satır {i} geçersiz")
        kontrol(d["birim"] == "puan" or row[2] >= 0, "Negatif adet veya süre")
        kontrol(d["birim"] != "adet" or float(row[2]).is_integer(), "Tam adet gerekli")
        gun = tarih(row[0])
        kontrol((son is None or (gun - son).days == 1) and tarih(row[1]) == gun,
                f"Satır {i} sırasız, boşluklu veya geç girilmiş")
        son = gun
    kontrol(son <= tarih(d["kesim"]) and son < date.max, "Geçersiz kesim")
    return son


def bag(x):
    if not pstdev(x[1:]) or not pstdev(x[:-1]):
        return None
    return correlation(x[1:], x[:-1])


def dagilim(egitim, kal):
    """Eğitim artığına uydur, kalibrasyonda karşılaştır."""
    mu, sd = fmean(egitim), pstdev(egitim)
    m = median(egitim)
    b = fmean(abs(x-m) for x in egitim)
    r = bag(kal)
    sonuc = {"aday": None, "r1": r, "puan": {}}
    if min(sd, b) < 1e-9:
        return sonuc

    def laplace(x):
        p = .5 * math.exp(-abs(x-m)/b)
        return p if x < m else 1-p

    for isim, cdf in [("normal", NormalDist(mu, sd).cdf), ("laplace", laplace)]:
        u = sorted(cdf(x) for x in kal)
        n = len(u)
        ks = max(max((j+1)/n-v, v-j/n) for j, v in enumerate(u))
        tail = sum(v < .025 or v > .975 for v in u)/n
        sonuc["puan"][isim] = {"KS": ks, "dis95": tail, "skor": ks + abs(tail-.05)}
    isim = min(sonuc["puan"], key=lambda k: sonuc["puan"][k]["skor"])
    if r is not None and abs(r) < .3 and sonuc["puan"][isim]["skor"] < .25:
        sonuc["aday"] = isim
    return sonuc


def sayim(tetik, olay):
    tp = sum(a and b for a, b in zip(tetik, olay))
    fp = sum(tetik) - tp
    neg = len(olay) - sum(olay)
    return dict(dogru=tp, yanlis=fp, kacirilan=sum(olay)-tp, sessiz=neg-fp,
                yanlis_oran=fp/neg if neg else None,
                duyarlilik=tp/sum(olay) if any(olay) else None,
                isabet=tp/sum(tetik) if any(tetik) else None)


def analiz(d):
    son = dogrula(d)
    w = d["isinma"]
    rows = d["satir"]
    x = [float(row[2]) for row in rows]
    n = len(x)-w
    a, t = w+n//2, w+3*n//4
    train = x[w:a]
    engel = []
    if son.isoformat() != d["kesim"]:
        engel.append("Kesime göre bayat veri")
    if d["tur"] == "olcum":
        engel.append("Bağımsız saha doğrulaması bekleniyor")
    out = dict(etiket="Geriye dönük sınama", engeller=engel, sonraki=None,
               tur=d["tur"], birim=d["birim"], kesim=d["kesim"],
               bolumler={k: [rows[i][0], rows[j-1][0]] for k, i, j in
                         [("egitim", w, a), ("kalibrasyon", a, t), ("test", t, len(x))]},
               isinma=dict(atilan=w, ham=fmean(x[:a]), kullanilan=fmean(train),
                           ilk=fmean(train[:10]), son=fmean(train[-10:])))
    if pstdev(train[:-1]) < 1e-9:
        engel.append("Eğim tanımlanamıyor")
        return out
    slope, base = linear_regression(train[:-1], train[1:])
    raw = [x[i] - (base+slope*x[i-1]) for i in range(w+1, t)]
    cal = raw[a-w-1:]
    out["dagilim"] = dagilim(raw[:a-w-1], cal)
    ranked = sorted(cal)
    lo, hi = ranked[(len(cal)-1)//2], ranked[len(cal)//2]
    bias = median(cal)
    radius = sorted(abs(v-bias) for v in cal)[math.ceil(.90*len(cal))-1]
    out["model"] = dict(egim=slope, sabit=base, duzeltme=bias, esdeger=[lo, hi],
                        yari_genislik=radius)

    pred = [base + slope*v + bias for v in x[t-1:-1]]
    y = x[t:]
    err = [v-p for v, p in zip(y, pred)]
    # Fix the baseline using only data already known before the test.
    candidates = {lag: fmean(abs(x[i]-x[i-lag]) for i in range(a, t)) for lag in (1, 2, 7)}
    chosen = min(candidates, key=candidates.get)
    ref = [x[i-chosen] for i in range(t, len(x))]
    naive = [abs(v-u) for v, u in zip(y, ref)]
    out["kiyas"] = dict(gecikme=chosen, kalibrasyon_mae={str(k): v for k, v in candidates.items()})
    loss = list(map(abs, err))
    cap = d["tavan"]
    gain = [min(cap, u)-min(cap, v) for u, v in zip(naive, loss)]
    alpha = .05/d["aile"]
    # Kaybı ayrı ayrı kırpınca eşlenmiş fark [-cap, cap] içinde kalır.
    lower = fmean(gain) - cap*math.sqrt(2*math.log(1/alpha)/len(y))
    out["etki"] = dict(n=len(y), basit_mae=fmean(naive), mae=fmean(loss),
                        fark=fmean(naive)-fmean(loss), tavan=cap, sinirli=fmean(gain),
                        r1=bag(gain), alfa=alpha, alt=lower, gereken=d["etki"])
    alarm = [v > radius for v in loss]
    olay = [v >= d["esik"] for v in y]
    warning = [v >= d["esik"] for v in pred]
    labels = [row[3] for row in rows[t:]]
    out["anomali"] = sayim(alarm, labels)
    out["uyari"] = sayim(warning, olay)
    out["basit_uyari"] = sayim([v >= d["esik"] for v in ref], olay)
    out["esik"] = d["esik"]
    out["iz"] = [dict(gun=rows[t+i][0], kaynak=rows[t+i-1][0], onceki=x[t+i-1],
                      basit_kaynak=rows[t+i-chosen][0], basit=ref[i], katki=slope*x[t+i-1], model=p, gozlem=y[i], anomali=alarm[i],
                      on_uyari=warning[i]) for i, p in enumerate(pred)]
    drift = abs(median(err[-10:]))
    coverage = 1-sum(alarm)/len(y)
    out["sapma"] = dict(son10_mutlak_medyan=drift, kapsama=coverage)
    if lower <= d["etki"] or fmean(naive)-fmean(loss) <= d["etki"]:
        engel.append("Eşlenmiş üstünlük kanıtı yetersiz")
    if radius < 1e-9 or coverage < .8 or drift > radius:
        engel.append("Bant veya sapma kontrolü başarısız")
    if not min(train[:-1]) <= x[-1] <= max(train[:-1]):
        engel.append("Son girdi eğitim aralığı dışında")
    z = base + slope*x[-1] + bias
    if d["birim"] != "puan" and z-radius < 0:
        engel.append("Bant fiziksel alt sınırın dışında")
    if not engel:
        out.update(etiket="Sentetik koşullu tahmin",
                   sonraki=dict(gun=(son+GUN).isoformat(), deger=z, bant=[z-radius, z+radius],
                                katki=slope*x[-1], esik_sinyali=z >= d["esik"]))
    return out


def ondalik(s):
    v = float(s)
    kontrol(v != 0 or not s.lower().split("e")[0].strip("-.0"), "Sayı aralık dışında")
    return v


def oku(p):
    s = str(p)
    kontrol(s and not s.replace("\\", "/").startswith("//") and ":" not in s[len(Path(s).drive):],
            "Yalnız yerel dosya")
    p = Path(p).absolute()
    if os.name == "nt":
        import ctypes
        kontrol(ctypes.windll.kernel32.GetDriveTypeW(p.anchor) == 3, "Sabit disk gerekli")
    for q in [*reversed(p.parents), p]:
        kontrol(not q.is_symlink() and not q.is_junction(), "Bağlantı yasak")
    kontrol(p.suffix.lower() == ".json" and not p.is_reserved() and p.is_file(), "Yerel JSON gerekli")
    with p.open("rb") as f:
        data = f.read(1000001)
    kontrol(len(data) <= 1000000, "En fazla 1 MB")
    d = json.loads(data.decode("utf-8-sig"), object_pairs_hook=nesne, parse_float=ondalik)
    return {**analiz(d), "sha256": hashlib.sha256(data).hexdigest()}


def calistir(argv):
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--dosya")
    parser.add_argument("--yerel-izin", action="store_true")
    args = parser.parse_args(argv)
    if args.dosya is None:
        return oku(ORNEK)
    kontrol(args.yerel_izin, "Özel dosya için --yerel-izin gerekli")
    return oku(args.dosya)


if __name__ == "__main__":
    try:
        print(json.dumps(calistir(sys.argv[1:]), ensure_ascii=False, allow_nan=False))
    except (ValueError, OSError, RecursionError) as exc:
        sys.exit(str(exc) if type(exc) is ValueError else "Yerel seri okunamadı")


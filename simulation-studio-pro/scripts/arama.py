"""arama-1: denetim, plan listesi, taslak ve geri okuma."""
from copy import deepcopy
from fractions import Fraction
from functools import lru_cache
from itertools import product
if __package__: from . import dil
else: import dil
_iste, _nesne, _tam, _sayi = dil._iste, dil._nesne, dil._tam, dil._sayi
def _kes(x): return Fraction(repr(x))
def _deger(x): return int(x) if x.denominator == 1 else float(x)
def _yer(m, a, yol):
    x, adlar = (a, yol.split("/")[2:]) if yol.startswith("/arama/") else (m, yol.split("/")[1:])
    for ad in adlar[:-1]: x = x[int(ad) if type(x) is list else ad]
    return x, int(adlar[-1]) if type(x) is list else adlar[-1]
def yol_oku(m, a, yol):
    x, ad = _yer(m, a, yol); return x[ad]
def yol_yaz(m, a, yol, deger):
    x, ad = _yer(m, a, yol); x[ad] = deger

def _boy(k): return (_kes(k["ust"]) - _kes(k["alt"])) // _kes(k.get("adim", 1)) + 1
def izgara(k):
    alt, adim = _kes(k["alt"]), _kes(k.get("adim", 1))
    return [alt + i * adim for i in range(_boy(k))]
def degerler(k): return ["sira", "kisa"] if k["tur"] == "kural" else list(map(_deger, izgara(k)))
def planlar(m, a): return list(product(*map(degerler, a["kararlar"])))
def _kur(m, kararlar, plan):
    for k, x in zip(kararlar, plan):
        if k["tur"] == "adet": next(r for r in m["kaynaklar"] if r["ad"] == k["kaynak"])["adet"] = x
        elif k["tur"] == "kural": m["kural"] = x
        else: yol_yaz(m, None, k["yol"], x)
    return m
def uygula(m, a, plan): return _kur(deepcopy(m), a["kararlar"], plan)

@lru_cache(maxsize=64)
def _esle(alt, ust, adim): return {_deger(v): v for v in izgara(dict(alt=alt, ust=ust, adim=adim))}
def _asil(k, x): return _esle(k["alt"], k["ust"], k["adim"])[x] if k["tur"] == "sayi" else x
def maliyet_kesri(a, plan):
    toplam = _kes(a["sabit_maliyet"])
    for k, x in zip(a["kararlar"], plan):
        c = k["maliyet"]
        toplam += _kes(c[x]) if k["tur"] == "kural" else _asil(k, x) * _kes(c)
    return toplam
def anahtar(a, plan):
    if a["mod"] == "en_ucuz": return maliyet_kesri(a, plan)
    x = _asil(a["kararlar"][0], plan[0])
    return x if a["yon"] == "en_kucuk" else -x
def degis(deger, yuzde, yon):
    return _deger(_kes(deger) * (1 + _kes(yuzde) / (-100 if yon == "azalt" else 100)))

def yol_sozu(m, yol, a=None):
    _, grup, i, *ek = yol.split("/")
    if grup == "arama":
        if i == "sabit_maliyet": return "sabit maliyet"
        if i == "hedefler": return f"{int(ek[0]) + 1}. hedefin sınırı"
        k = a["kararlar"][int(ek[0])]
        if k["tur"] == "kural": return dil.KURALLAR[ek[-1]] + " maliyeti"
        return (k.get("kaynak") or yol_sozu(m, k["yol"])) + " birim maliyeti"
    ad = m[grup][int(i)]["ad"]
    if grup == "asamalar": return ad + " bekleme yeri"
    if ek[0] == "sure": return ad + " " + m["asamalar"][int(ek[1])]["ad"] + " süresi"
    return ad + (" geliş aralığı" if ek[0] == "gelis" else " sabrı")

def varsayim_sozu(m, a, yol):
    _, grup, i, *ek = yol.split("/")
    if grup == "arama" and i == "kararlar":
        k = a["kararlar"][int(ek[0])]
        konu = f"{k['kaynak']} adedi" if k["tur"] == "adet" else yol_sozu(m, k["yol"], a)
        ad = {"alt": "alt sınır", "ust": "üst sınır", "adim": "adım"}[ek[1]]
        return f"{konu} için {ad} {dil._yaz(k[ek[1]])}"
    if grup == "arama" and i == "duyarlilik":
        d = a["duyarlilik"][int(ek[0])]
        return f"{yol_sozu(m, d['yol'], a)} için duyarlılık oranı yüzde {dil._yaz(d['yuzde'])}"
    if grup == "kaynaklar" and ek == ["adet"]:
        k = m["kaynaklar"][int(i)]
        return f"{k['ad']} için modeldeki adet {dil._yaz(k['adet'])}"
    yaz = dil._yaz if yol.endswith("/sinir") else dil._dk
    return f"{yol_sozu(m, yol, a)} {yaz(yol_oku(m, a, yol))}"

def _liste(x, lo, hi, p): _iste(type(x) is list and lo <= len(x) <= hi, "BOYUT", p)
def _para(x, p, geri=False): _iste(type(x) in (int, float) and 0 <= x <= (0 if geri else 10**9), "SAYI", p)
def denetle(m, a):
    dil.denetle(m)
    for ad, x in (("karar", None), ("amac", None), ("kisitlar", [])):
        _iste(m[ad] == x, "KURAL", "/" + ad)
    _liste(m["olculer"], 1, 8, "/olculer")
    if not dil.belirli(m): _tam(m["tekrar"], 30, 250, "/tekrar")
    _nesne(a, "mod para kararlar sabit_maliyet hedefler yon pareto duyarlilik bilgi", "/arama")
    _iste(a["mod"] in ("en_ucuz", "geri"), "SECENEK", "/arama/mod")
    _iste(a["para"] in ("TL", "USD", "EUR", "puan"), "SECENEK", "/arama/para")
    geri = a["mod"] == "geri"
    _iste(a["yon"] in (("en_kucuk", "en_buyuk") if geri else (None,)), "SECENEK", "/arama/yon")
    _para(a["sabit_maliyet"], "/arama/sabit_maliyet", geri)
    kaynak, tur = [r["ad"] for r in m["kaynaklar"]], [t["ad"] for t in m["turler"]]
    def olcu(o, p):
        try: dil._olcu(o, kaynak, tur, p)
        except dil.ModelHatasi as e: raise dil.ModelHatasi(e.kod, p if e.alan == p+"/ad" else e.alan) from None
    yollar, ek = set(), {"/arama/sabit_maliyet"}
    for i, t in enumerate(m["turler"]):
        for ad, d in [("gelis", t["gelis"]), ("sabir", t["sabir"])] + [(f"sure/{j}", s) for j, s in enumerate(t["sure"])]:
            yollar.update(f"/turler/{i}/{ad}/{v}" for v in ("deger","ortalama") if d and type(d.get(v)) in (int,float))
    sinir = {f"/asamalar/{i}/sinir" for i, s in enumerate(m["asamalar"]) if s["sinir"] is not None}
    ks, K, n, gor = a["kararlar"], "/arama/kararlar", 1, set()
    _liste(ks, 1, 1 if geri else 4, K)
    for i, k in enumerate(ks):
        p = f"{K}/{i}"
        _iste(type(k) is dict and "tur" in k, "SEMA", p); t = k["tur"]
        _iste(t in (("sayi",) if geri else ("adet","kural","sayi")), "SECENEK", p+"/tur")
        _nesne(k, "tur maliyet " + {"adet":"kaynak alt ust","kural":"","sayi":"yol alt ust adim"}[t], p)
        c, q = k["maliyet"], p+"/maliyet"
        if t == "kural":
            _iste(not any(o["tur"] == t for o in ks[:i]), "KURAL", p+"/tur")
            _nesne(c, "sira kisa", q)
            for r in c: _para(c[r], q+"/"+r); ek.add(q+"/"+r)
            n *= 2; continue
        if t == "adet":
            r = k["kaynak"]
            _iste(r in kaynak and r not in gor, "AD", p+"/kaynak")
            gor.add(r); _tam(k["alt"], 1, 1000, p+"/alt")
            _tam(k["ust"], k["alt"], 1000, p+"/ust")
        else:
            y = k["yol"]
            _iste(type(y) is str and y in yollar | sinir, "KURAL", p+"/yol")
            for ad in ("alt","ust","adim"): _sayi(k[ad], p+"/"+ad)
            if y in sinir:
                for ad in ("alt","adim"): _iste(type(k[ad]) is int, "SAYI", p+"/"+ad)
            (sinir if y in sinir else yollar).remove(y)
            _iste(k["alt"] <= k["ust"], "SAYI", p+"/ust")
            _iste(k["adim"] > 0, "SAYI", p+"/adim")
        _para(c, q, geri); ek.add(q)
        n *= _boy(k)
    _iste(n <= 500, "BOYUT", K)
    for i, k in enumerate(ks):
        if k["tur"] == "sayi": _iste(len(set(map(float, izgara(k)))) == _boy(k), "SAYI", f"{K}/{i}")
    _liste(a["hedefler"], 1, 3, "/arama/hedefler")
    for i, h in enumerate(a["hedefler"]):
        p = f"/arama/hedefler/{i}"
        _nesne(h, "olcu sinir deger", p)
        olcu(h["olcu"], p+"/olcu")
        _iste(h["sinir"] in ("en_az","en_cok"), "SECENEK", p+"/sinir")
        _sayi(h["deger"], p+"/deger"); ek.add(p+"/deger")
    if (r := a["pareto"]) is not None:
        p = "/arama/pareto"; _iste(not geri, "KURAL", p); _nesne(r, "yon olcu", p)
        _iste(r["yon"] in ("kucult","buyult"), "SECENEK", p+"/yon")
        olcu(r["olcu"], p+"/olcu")
    durum, izin = [(None, None, None)], yollar | ek
    _liste(a["duyarlilik"], 0, 4, "/arama/duyarlilik")
    for i, d in enumerate(a["duyarlilik"]):
        p = f"/arama/duyarlilik/{i}"
        _nesne(d, "yol yuzde", p); y = d["yol"]
        _iste(type(y) is str and y in izin, "KURAL", p+"/yol")
        izin.remove(y); _tam(d["yuzde"], 1, 50, p+"/yuzde")
        for yon in ("azalt", "artir"):
            x = degis(yol_oku(m,a,y), d["yuzde"], yon)
            if y in yollar: durum.append((y,x,p))
            else: (_sayi if y.endswith("/deger") else _para)(x,p)
    if (b := a["bilgi"]) is not None:
        p = "/arama/bilgi"; _iste(not geri, "KURAL", p)
        _nesne(b, "yol degerler olasilik ceza", p)
        y, v, w, c = b["yol"], b["degerler"], b["olasilik"], b["ceza"]
        _iste(type(y) is str and y in yollar, "KURAL", p+"/yol")
        _liste(v, 2, 5, p+"/degerler")
        for x in v: _sayi(x,p); durum.append((y,x,p))
        _iste(len(set(v)) == len(v), "KURAL", p+"/degerler")
        if w is not None:
            q = p+"/olasilik"; _liste(w,len(v),len(v),q)
            _iste(all(type(x) in (int,float) and 0 < x <= 1 for x in w) and abs(sum(map(_kes,w))-1) <= Fraction(1,10**9), "SAYI", q)
        _nesne(c, "olcu birim", p+"/ceza")
        olcu(c["olcu"], p+"/ceza/olcu")
        _para(c["birim"], p+"/ceza/birim")
    plans = planlar(m,a)
    for y, x, p in durum:
        mm = deepcopy(m)
        if y: yol_yaz(mm,None,y,x)
        for plan in plans:
            try: dil.denetle(_kur(mm, ks, plan))
            except dil.ModelHatasi as e:
                if p or len(ks) == 1: raise dil.ModelHatasi(e.kod, p or K+"/0") from None
                for i, (k,v) in enumerate(zip(ks,plan)):
                    try: dil.denetle(_kur(deepcopy(m), [k], [v]))
                    except dil.ModelHatasi: raise dil.ModelHatasi(e.kod, f"{K}/{i}") from None
                raise dil.ModelHatasi(e.kod, K) from None

def _arama_eki(m, a):
    alanlar = {p: x for p, x in dil._yapraklar(a, "/arama") if type(x) in (int, float)}
    varsayilir = {f"/arama/duyarlilik/{i}/yuzde" for i in range(len(a["duyarlilik"]))}
    kaynaklar = {k["ad"]: (f"/kaynaklar/{i}/adet", k["adet"]) for i, k in enumerate(m["kaynaklar"])}
    for i, k in enumerate(a["kararlar"]):
        if k["tur"] == "kural":
            continue
        varsayilir.update(f"/arama/kararlar/{i}/{ad}" for ad in ("alt", "ust", "adim") if ad in k)
        if k["tur"] == "adet":
            yol, deger = kaynaklar[k["kaynak"]]
        else:
            yol, deger = k["yol"], yol_oku(m, a, k["yol"])
        if deger == k["alt"]:
            varsayilir.add(yol)
    serbest = {p for p, x in alanlar.items() if x == 0 and (p == "/arama/sabit_maliyet" or "/maliyet" in p)}
    return {"alanlar": alanlar, "varsayilir": varsayilir, "dayanaksiz": serbest}

def taslak_denetle(t):
    if type(t) is not dict or set(t) != {"sema", "soru", "model", "arama", *dil.TASLAK}:
        return dil.taslak_denetle({})
    kalan = [(t, 1)]
    while kalan:
        x, kat = kalan.pop()
        if kat > 50:
            return dil.taslak_denetle({})
        degerler = x.values() if type(x) is dict else x
        kalan.extend((v, kat + 1) for v in degerler if type(v) in (dict, list))
    s = deepcopy(t)
    s["sema"] = "taslak-1" if t["sema"] == "arama-1" else None
    m, a = s["model"], s.pop("arama")
    ek = yol = None
    if s["eksik"]:
        yol = "/arama" if a is not None else None
    elif m is None or a is None:
        yol = "/arama"
    else:
        try:
            dil.denetle(m)
            denetle(m, a)
            ek = _arama_eki(m, a)
        except dil.ModelHatasi as e:
            yol = e.alan
            try:  # Geçerli dayanaklar da hatalı görünmesin.
                ek = _arama_eki(m, a)
            except (KeyError, IndexError, TypeError, ValueError, AttributeError):
                pass
    d = dil.taslak_denetle(s, ek)
    if yol:
        d["durum"] = "duzelt"
        hata = {"kod": "MODEL", "alan": yol}
        if hata not in d["hatalar"]:
            d["hatalar"].append(hata)
    return d

def oku(m, a):
    yaz, para = dil._yaz, a["para"]
    tercih = {None: "düşük maliyete", "en_kucuk": "düşük karar değerine", "en_buyuk": "yüksek karar değerine"}
    c = [f"Toplam {sum(1 for _ in planlar(m, a))} plan denenir.",
         f"Hedefleri sağlayan planlarda {tercih[a['yon']]} öncelik verilir."]
    for k in a["kararlar"]:
        if k["tur"] == "kural":
            for ad in ("sira", "kisa"):
                c.append(f"‘{dil.KURALLAR[ad]}’ kuralının maliyeti {yaz(k['maliyet'][ad])} {para}.")
            continue
        konu = f"{k['kaynak']} adedi" if k["tur"] == "adet" else yol_sozu(m, k["yol"], a)
        adim = yaz(k.get("adim", 1))
        c.append(f"{konu} için alt sınır {yaz(k['alt'])}, üst sınır {yaz(k['ust'])}, adım {adim}.")
        c.append(f"{konu} için birim maliyet {yaz(k['maliyet'])} {para}.")
    c.append(f"Sabit maliyet {yaz(a['sabit_maliyet'])} {para}.")
    for h in a["hedefler"]:
        sinir = "en çok" if h["sinir"] == "en_cok" else "en az"
        c.append(f"Hedef, {dil._olcu_sozu(h['olcu'])} için {sinir} {dil._kisit_degeri(h['olcu'], h['deger'])}.")
    if p := a["pareto"]:
        yon = "azaltılması" if p["yon"] == "kucult" else "artırılması"
        c.append(f"Pareto karşılaştırmasında maliyetle birlikte {dil._olcu_sozu(p['olcu'])} ölçüsünün {yon} gözetilir.")
    for d in a["duyarlilik"]:
        c.append(f"Duyarlılık için {yol_sozu(m, d['yol'], a)} yüzde {yaz(d['yuzde'])} azaltılıp artırılır.")
    if b := a["bilgi"]:
        konu = yol_sozu(m, b["yol"], a)
        for i, x in enumerate(b["degerler"]):
            p = yaz(b["olasilik"][i]) if b["olasilik"] is not None else f"1/{len(b['degerler'])}"
            c.append(f"Bilgi hesabında {konu} için {yaz(x)} değerinin olasılığı {p}.")
        ceza = b["ceza"]
        c.append(f"{dil._olcu_sozu(ceza['olcu'])} için birim ceza {yaz(ceza['birim'])} {para}.")
    return c

def takmali(m, a):
    n, b = dil.takmali(m), deepcopy(a)
    def esle(ad):
        return {x["ad"]: y["ad"] for x, y in zip(m[ad], n[ad])}
    kaynak, tur = esle("kaynaklar"), esle("turler")
    for k in b["kararlar"]:
        if k["tur"] == "adet":
            k["kaynak"] = kaynak[k["kaynak"]]
    for h in b["hedefler"] + [b["pareto"], b["bilgi"] and b["bilgi"]["ceza"]]:
        if h:
            o = h["olcu"]
            h["olcu"] = dict(o, kaynak=kaynak.get(o["kaynak"]), tur=tur.get(o["tur"]))
    return n, b

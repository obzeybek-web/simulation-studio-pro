"""Alan paketlerini denetler, şablondan bağımsız bir taslak üretir."""
from copy import deepcopy
from hashlib import sha256
import math
import re

import arama
import dil
import lab
import reader
from comparison import local_path

BOYUT = 1_000_000
AD = r"[a-z0-9-]{1,32}"
YER = re.compile(r"\{([a-z_]{1,24})\}")
HAZIR = "KUTUPHANE · Taslak koşmaya hazır değil."


class _Bozuk(ValueError):
    """Yalnız sabit alan adları ve liste sıraları taşır."""


def _iste(kosul, yol):
    if not kosul:
        raise _Bozuk(yol or "/")


def _nesne(x, alanlar, yol):
    adlar = alanlar.split()
    _iste(type(x) is dict and x.keys() <= set(adlar), yol)
    for ad in adlar:
        _iste(ad in x, yol + "/" + ad)


def _metin(x, n=120):
    return type(x) is str and 1 <= len(x) <= n and not ("{" in x or "}" in x)


def _liste(xs, n, yol):
    _iste(type(xs) is list and 1 <= len(xs) <= n, yol)
    return enumerate(xs)


def _ad(x, kalip, adlar, yol):
    ad = x["ad"]
    _iste(type(ad) is str and re.fullmatch(kalip, ad) and ad not in adlar, yol + "/ad")
    adlar.add(ad)


def _sayi(x, tur):
    return (type(x) in (int, float) and 0 <= x <= 1_000_000
            and (type(x) is int or tur == "ondalik" and round(x, 3) == x))


def _bicim(p):
    _iste(type(p) is dict, "/")
    if "sema" in p:
        _iste(p["sema"] == "alan-1", "/sema")
    _nesne(p, "sema ad baslik aciklama sablonlar", "")
    _ad(p, AD, set(), "")
    _iste(_metin(p["baslik"]), "/baslik")
    _iste(_metin(p["aciklama"], 400), "/aciklama")
    adlar = set()
    for i, s in _liste(p["sablonlar"], 20, "/sablonlar"):
        y = f"/sablonlar/{i}"
        _nesne(s, "ad baslik parametreler taslak", y)
        _ad(s, AD, adlar, y)
        _iste(_metin(s["baslik"]), y + "/baslik")
        isimler = set()
        for j, a in _liste(s["parametreler"], 12, y + "/parametreler"):
            z = f"{y}/parametreler/{j}"
            _nesne(a, "ad soz tur alt ust varsayilan", z)
            _ad(a, "[a-z_]{1,24}", isimler, z)
            _iste(_metin(a["soz"]), z + "/soz")
            _iste(a["tur"] in ("tam", "ondalik"), z + "/tur")
            for k in ("alt", "ust", "varsayilan"):
                _iste(_sayi(a[k], a["tur"]), z + "/" + k)
                if k == "ust":
                    _iste(a["alt"] <= a[k], z + "/ust")
            _iste(a["alt"] <= a["varsayilan"] <= a["ust"], z + "/varsayilan")


def _sade(x, kat=0):
    """Yer tutucuya kapalı bölümlerde derinliği ve süslü ayraçları denetler."""
    if kat > 50:
        return False
    if type(x) is dict:
        return all(_sade(k, kat + 1) and _sade(v, kat + 1) for k, v in x.items())
    if type(x) is list:
        return all(_sade(v, kat + 1) for v in x)
    if type(x) is str:
        return "{" not in x and "}" not in x
    return x is None or type(x) is bool or type(x) in (int, float) and math.isfinite(x)


def _yerler(s, y):
    t, ps = s["taslak"], s["parametreler"]
    adlar = {a["ad"] for a in ps}
    soruda, hesapta = set(), set()

    def indir(x, bulunan, yol):
        _iste(type(x) is str and _sade(YER.sub("", x)), yol)
        isimler = set(YER.findall(x))
        _iste(isimler <= adlar, yol)
        bulunan.update(isimler)
        return YER.sub("{}", x)

    z = y + "/taslak"
    _iste(type(t) is dict and t.get("sema") in ("taslak-1", "arama-1"), z)
    soru = indir(t.get("soru"), soruda, z + "/soru")
    _iste(_sade({k: v for k, v in t.items() if k not in ("soru", "dayanak")}), z)
    _iste(type(t.get("dayanak")) is list and type(t.get("kullanilmayan")) is list, z)
    for d in t["dayanak"]:
        _iste(_sade({k: v for k, v in d.items() if k not in ("soz", "hesap")}), z)
        indir(d["hesap"], hesapta, z)
    for d in (*t["dayanak"], *t["kullanilmayan"]):
        soz = indir(d["soz"], set(), z)
        i = soru.find(soz)
        _iste(soz[:1].isalpha() and d["sira"] == 1 and i >= 0 and soru.find(soz, i + 1) < 0, z)
    for j, a in enumerate(ps):
        _iste(a["ad"] in soruda & hesapta, f"{y}/parametreler/{j}/ad")


def doldur(sablon, degerler):
    """Sözü virgülle, işlemi noktayla yazar. Dayanağın sonucunu kesirle bulur."""
    try:
        t = deepcopy(sablon["taslak"])
        ps = {a["ad"]: a for a in sablon["parametreler"]}
        reader.check(degerler.keys() <= ps.keys(), HAZIR)
        yazim = {}
        for ad, a in ps.items():
            x = degerler.get(ad, a["varsayilan"])
            reader.check(_sayi(x, a["tur"]) and a["alt"] <= x <= a["ust"], HAZIR)
            yazim[ad] = dil._yaz(x)

        def yaz(m):
            return yazim[m[1]]

        t["soru"] = YER.sub(yaz, t["soru"])
        for d in t["dayanak"]:
            d["soz"] = YER.sub(yaz, d["soz"])
            d["hesap"] = YER.sub(lambda m: yaz(m).replace(",", "."), d["hesap"])
            hedef = t["model"], t.get("arama"), d["alan"]
            eski = arama.yol_oku(*hedef)
            reader.check(type(eski) in (int, float) and math.isfinite(eski), HAZIR)
            x = dil._hesapla(d["hesap"], kesin=True)[0]
            arama.yol_yaz(*hedef, int(x) if x.denominator == 1 else float(x))
        return t
    except Exception:
        raise ValueError(HAZIR) from None


def denetle(p):
    """İlk hatanın güvenli yolu, geçerliyse None."""
    yol = "/"
    try:
        _bicim(p)
        for i, s in enumerate(p["sablonlar"]):
            yol = f"/sablonlar/{i}/taslak"
            _yerler(s, f"/sablonlar/{i}")
        for i, s in enumerate(p["sablonlar"]):
            yol = f"/sablonlar/{i}/taslak"
            denetim = arama if s["taslak"]["sema"] == "arama-1" else dil
            for k in ("varsayilan", "alt", "ust"):
                t = doldur(s, {a["ad"]: a[k] for a in s["parametreler"]})
                _iste(denetim.taslak_denetle(t)["durum"] == "hazir", yol)
    except _Bozuk as e:
        return e.args[0]
    except Exception:
        return yol


def paketler():
    """Kilitli, geçerli paketler ve doğrulanamayan dosya sayısı."""
    try:
        kilit = reader.json_oku(reader.oku(local_path(lab.ROOT / "references/lock.json"), True))
        izler = reader.unique([(x["file"], x["sha256"]) for x in kilit["files"]])
    except Exception:
        izler = {}
    sonuc, kilitsiz = [], 0
    for f in sorted((lab.ROOT / "examples/alanlar").glob("*.json"), key=lambda p: p.name):
        iz = izler.get(f.relative_to(lab.ROOT).as_posix())
        try:
            if type(iz) is not str or not re.fullmatch("[0-9a-f]{64}", iz):
                kilitsiz += 1
                continue
            raw = reader.oku(local_path(f), True)
            if sha256(raw).hexdigest() != iz:
                kilitsiz += 1
                continue
        except Exception:
            kilitsiz += 1
            continue
        try:
            p = reader.json_oku(raw)
            if len(raw) <= BOYUT and denetle(p) is None and f.name == p["ad"] + ".json":
                sonuc.append(p)
        except ValueError:
            continue
    return sonuc, kilitsiz

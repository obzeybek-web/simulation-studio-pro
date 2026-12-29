"""`canli` komutu: taslağı okur, onay alır, koşar, çekim ve tabanı üretir ve canlı deney sayfasını kurar.

Hesap model.hesapla üzerinden yürür (onay.dogrula ve hizli.tanik_model dahil). Paylaşılabilir sayfa kapalı başarısız olan kapıdan geçer.
"""
import base64
import copy
import json
import math
from pathlib import Path
from types import SimpleNamespace

import dil
import kapi
import lab
import model
import motor
import onay
import reader
from comparison import local_path
from reader import check

ORNEK = "examples/canli.json"
H_SINIR, TOPLAM_SINIR, ENCOK_G = 20_000, 60_000, 100
BUYUK_ILETI = "CANLI · Sahne çok büyük. Ufku kısaltın."
GIZLI_ILETI = "CANLI · Sayfada gizlenmesi gereken bir değer var. Sonuç yazılmadı."
FARK_ALAN = ("kaynak", "birim", "baslangic", "bitis", "bekleme", "durum")


# --- Sınırlar ve kıyas ölçüsü ---

def _beklenen_hizmet(m):
    """Ufuktaki beklenen toplam hizmet (iş × kendi dolu aşaması); tekrar ve seçenekle çarpılmaz."""
    turler = {t["ad"]: sum(d is not None for d in t["sure"]) for t in m["turler"]}
    uretilen = sum(m["ufuk"] / model.ortalama(t["gelis"]) * turler[t["ad"]] for t in m["turler"] if t["gelis"])
    liste = sum(turler[x["tur"]] if x["sure"] is None else sum(s is not None for s in x["sure"]) for x in m["isler"] or [])
    return uretilen + liste


def _gelecek_sayisi(m):
    return max(1, min(m["tekrar"], ENCOK_G, TOPLAM_SINIR // max(1, math.ceil(_beklenen_hizmet(m)))))


def _gercek_hizmet(m, cekim):
    """Bir geleceğin gerçekleşen hizmeti (ufuktan önce gelen iş × kendi dolu aşaması)."""
    turler = {t["ad"]: sum(d is not None for d in t["sure"]) for t in m["turler"]}
    ufuk = m["ufuk"]
    toplam = sum(
        turler[x["tur"]] if x["sure"] is None else sum(s is not None for s in x["sure"])
        for x in m["isler"] or [] if ufuk is None or x["an"] < ufuk)
    for t, b64 in zip(m["turler"], cekim["uretilen"]):
        if not b64:
            continue
        dolu = turler[t["ad"]]
        adim = 1 + dolu + (dolu if t["sabir"] is not None else 0)
        toplam += (len(base64.b64decode(b64)) // (8 * adim)) * dolu
    return toplam


def _kiyas_amac(m):
    """(sayfadaki modelin amac alanı, asıl modelin amacı kıyas ölçüsünün kendisi mi)."""
    amac = m["amac"]
    if amac and amac["olcu"]["ad"] not in dil.KAYNAKLI:
        return copy.deepcopy(amac), True
    olcu = next((o for o in m["olculer"] if o["ad"] not in dil.KAYNAKLI), None)
    olcu = copy.deepcopy(olcu) if olcu else {"ad": "bekleme_ort", "tur": None, "kaynak": None, "esik": None}
    return {"yon": "buyult" if olcu["ad"] == "biten" else "kucult", "olcu": olcu}, False


def _ilk_baslangic(iz):
    bas = [s["baslangic"] for s in iz if s["baslangic"] is not None]
    return min(bas) if bas else 0


def _ilk_fark(iz_sol, iz_sag):
    """Gelecek 0'da iki tarafın ilk ayrıştığı an (yuvarlanmaz). Fark yoksa ilk hizmetin başlangıcı, o da yoksa 0."""
    a = {(s["no"], s["asama"]): s for s in iz_sol}
    b = {(s["no"], s["asama"]): s for s in iz_sag}
    farklar = []
    for anahtar in a.keys() | b.keys():
        sa, sb = a.get(anahtar), b.get(anahtar)
        if sa is None or sb is None or any(sa[k] != sb[k] for k in FARK_ALAN):
            for s in (sa, sb):
                if s is not None:
                    farklar.append(s["gelis"] if s["baslangic"] is None else s["baslangic"])
    return min(farklar) if farklar else _ilk_baslangic((*iz_sol, *iz_sag))


# --- Hazırlık ve hesap ---

def hazirla(args):
    """Seçenekleri ve taslağı okur, yük ve sahne sınırlarını onay penceresinden önce denetler."""
    import studio
    komut, s = args[0], model.ayikla(args)
    path = lab.ROOT / ORNEK if "--ornek" in s else local_path(s["--dosya"])
    raw = reader.oku(path, True)
    iz, t = studio.sha(raw), reader.json_oku(raw)
    denetim = dil.taslak_denetle(t)
    secenek = SimpleNamespace(out=Path(s["--cikti"]) if "--cikti" in s else None, local=lab.YEREL in s)
    h = dict(komut=komut, args=secenek, izler=[iz], yerlesik="--ornek" in s and studio.yerlesik(ORNEK, iz), taslak=None, path=path, icerik=t, denetim=denetim)
    check(denetim["durum"] == "hazir", "MODEL · Taslak koşmaya hazır değil. model-denetle ile eksikleri görün.")
    check(model.yuk(t["model"]) <= model.YUK, "MODEL · Koşu çok büyük. Ufku, tekrarı veya seçenek sayısını azaltın.")
    check(_beklenen_hizmet(t["model"]) <= H_SINIR, BUYUK_ILETI)
    if not h["yerlesik"]:
        h["taslak"] = dict(komut=komut, izler=[iz], yerel_sabit=secenek.local, yerel_klasor=str(secenek.out or studio.yerel_klasor()),
                           goster_ek=[], tablolar=[], okuma=model.okuma(t))
    return h


def hesapla(h, o=None):
    """model.hesapla üzerine açılışlar, çekimler, taban ölçüler, sol/sağ ve ilk farkı ekler."""
    ham = model.hesapla(h, o)
    m = ham["model"]
    acik = motor.acik(m)
    cekim, toplam = [], 0
    for r in range(_gelecek_sayisi(m)):
        c = motor.cekimler(m, r)
        hizmet = _gercek_hizmet(m, c)
        if r == 0:
            check(hizmet <= H_SINIR, BUYUK_ILETI)
        elif toplam + hizmet > TOPLAM_SINIR:
            break
        toplam += hizmet
        cekim.append(c)
    g = len(cekim)
    kiyas_amac, amac_kiyas = _kiyas_amac(m)
    m_kiyas = {**m, "amac": kiyas_amac}
    if m["karar"] is None:
        sol = sag = None
        secenekler = [None]
    else:
        if ham["oneri"] is None:
            sol, sag = 0, 1
        elif ham["fark"]:
            sol, sag = ham["fark"]["rakip"], ham["oneri"]
        else:
            sag = ham["oneri"]
            sol = 1 if sag == 0 else 0
        secenekler = list(range(len(m["karar"]["secenekler"])))
    taban, izler = [], {}
    for s in secenekler:
        satir = []
        for r in range(g):
            iz_al = r == 0 and (s is None or s in (sol, sag))
            kosu = motor.kos(m_kiyas, s, r, iz=iz_al)
            satir.append(kosu["olculer"])
            if iz_al:
                izler[s] = kosu["iz"]
        taban.append(satir)
    ilk_fark = _ilk_fark(izler[sol], izler[sag]) if m["karar"] else _ilk_baslangic(izler[None])
    return dict(ham, acik=acik, gelecek=g, cekim=cekim, taban=taban, sol=sol, sag=sag, ilk_fark=ilk_fark, amac_kiyas=amac_kiyas)


# --- Sayfa verisi ve çıkış ---

def _veri(ham, m, okuma):
    m_sayfa = copy.deepcopy(m)
    sonuc = model.tablo(ham, m_sayfa, 0)
    m_sayfa["amac"], amac_kiyas = _kiyas_amac(m_sayfa)
    m_sayfa.pop("tohum", None)
    return {
        "sema": "canli-1",
        "model": m_sayfa,
        "acik": ham["acik"],
        "okuma": okuma,
        "sonuc": sonuc,
        "gelecek": ham["gelecek"],
        "cekim": ham["cekim"],
        "taban": ham["taban"],
        "sol": ham["sol"],
        "sag": ham["sag"],
        "ilk_fark": ham["ilk_fark"],
        "amac_kiyas": amac_kiyas,
    }


def veri(ham, h):
    """Paylaşılabilir canli-1 verisi (takma adlı, tohumsuz)."""
    return _veri(ham, model.takma(h), model.takma_okuma(h))


def _json_gom(v):
    s = json.dumps(v, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return (s.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
            .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


def sayfa(v):
    """canli.html şablonuna betikleri ve en son gömülü veriyi yerleştirir."""
    lisans = "/*" + lab.read("assets/LICENSE-three.txt") + "*/\n"
    parcalar = (
        ("/*VENDOR*/", lisans + lab.read("assets/three.min.js")),
        ("/*MOTOR*/", lab.read("assets/motor.js")),
        ("/*SAHNE*/", lab.read("assets/canli-sahne.js")),
        ("/*CANLI*/", lab.read("assets/canli.js")),
        ("@@VERI@@", _json_gom(v)),
    )
    metin = lab.read("assets/canli.html")
    for yer, icerik in parcalar:
        check("</script" not in icerik.lower(), "CANLI · Betik sınırlayıcısı.")
        metin = metin.replace(yer, icerik, 1)
    return metin


def yerel_sayfa(ham):
    """Yalnız yerel kipin gerçek adlı canlı deney sayfası."""
    return sayfa(_veri(ham, ham["model"], ham["okuma"]))


def gizli(h, yanit=None):
    return model.gizli(h, yanit)


def cikis(komut, ham, h, yanit=None):
    """Paylaşılabilir sayfayı kapıdan geçirip ham['sayfa']'ya koyar, ekran yapısını döner."""
    check(not model.asiri(h["icerik"]), GIZLI_ILETI)
    v = veri(ham, h)
    denetlenecek = {**v, "cekim": [{"liste": c["liste"]} for c in v["cekim"]]}
    once = json.dumps(denetlenecek, ensure_ascii=False, allow_nan=False, sort_keys=True)
    sonra = kapi.son(denetlenecek, gizli(h, yanit))
    check(json.dumps(sonra, ensure_ascii=False, allow_nan=False, sort_keys=True) == once, GIZLI_ILETI)
    ham["sayfa"] = sayfa(v)
    return {**model.cikis(komut, ham, h, yanit), "sayfa": "canli.html", "gelecek": ham["gelecek"]}


def run(args):
    """Yerleşik örnekte ham kayıt. Kullanıcı taslağında hesap başlamaz, onay iç bölümden alınır."""
    h = hazirla(args)
    if h["taslak"] is not None:
        raise onay.OnayHatasi("SSP-ONAY-GEREKLI")
    return hesapla(h)

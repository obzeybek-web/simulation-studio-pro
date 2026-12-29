"""En iyi planı arama, taslak denetimi ve paylaşılabilir çıktı."""
import json
import re
from itertools import islice
from pathlib import Path
from types import SimpleNamespace

import aralik
import arama
import dil
import eniyi_hesap
import eniyi_sayfa
import hizli
import kapi
import lab
import model
import onay
import reader
from comparison import local_path
from reader import check

ORNEK = "examples/eniyi.json"
HAZIR = "ENIYI · Taslak koşmaya hazır değil. eniyi-denetle ile eksikleri görün."
BUYUK = "ENIYI · Arama çok büyük. Seçenek aralığını, süreyi veya tekrarı azaltın."
GIZLI = "ENIYI · Sonuçta gizlenmesi gereken bir değer var. Sonuç yazılmadı."
SAYI = re.compile(r"\d+(?:,\d+)?(?:e[+-]\d+)?")
ALANLAR = frozenset("""
sema soru model arama eksik dayanak varsayim kullanilmayan alan soz neden
ad ufuk isinma tekrar tohum kaynaklar adet kural vardiya vardiyalar
asamalar kaynak sinir turler gelis sure sabir dagilim deger ortalama
alt ust tepe isler tur an olculer olcu esik karar secenekler amac yon
kisitlar mudahale baslangic bitis mod para sabit_maliyet kararlar
yol adim maliyet sira kisa hedefler pareto duyarlilik yuzde bilgi
degerler olasilik ceza birim hedef islem kosul katsayi birim_maliyet
""".split())


def _alan(t, yol, kod=None):
    if not isinstance(yol, str):
        return None
    t = t if isinstance(t, dict) else {}
    adlar = yol.lstrip("/").split("/")
    ust = kod in ("SEMA", "SOZ-YOK", "VARSAYIM") and adlar[0] in dil.TASLAK
    x = t if ust or adlar[0] == "arama" else t.get("model", {})
    x = x if isinstance(x, dict) else {}  # Model null olsa da /sema, /soru, /model yazılır.
    parcalar, siralar = [], 0
    for p in adlar:
        if isinstance(x, list):
            if siralar == 2 or not re.fullmatch(r"0|[1-9][0-9]{0,2}", p) or int(p) >= len(x):
                break
            x, siralar = x[int(p)], siralar + 1
        elif isinstance(x, dict) and p in ALANLAR:
            x, siralar = x.get(p, {}), 0
        else:
            break
        parcalar.append(p)
    return "".join("/" + p for p in parcalar) or "/"


def _deger(t, yol):
    x = t if yol.startswith("/arama/") else t["model"]
    for p in yol.split("/")[1:]:
        x = x[int(p)] if isinstance(x, list) else x[p]
    return x


def _asiri(t):
    return model.asiri(t) or any(
        model._cok_basamak(_deger(t, v["alan"])) for v in t["varsayim"])


def _varsayilan(t, yol):
    if yol == "/ufuk":
        return model.varsayilan(t["model"], yol)
    return f"{yol} = {dil._yaz(_deger(t, yol))}"


def okuma(t):
    m, a = t["model"], t["arama"]
    return [*dil.oku(m), *arama.oku(m, a),
            *(f"Varsayım: {_varsayilan(t, v['alan'])}. Neden: {v['neden']}" for v in t["varsayim"]),
            *(f"Kullanılmayan sayı: “{k['soz']}”. Neden: {k['neden']}" for k in t["kullanilmayan"])]


def _satir(c):
    s = kapi.Okuma(c)
    s.sayilar = set(SAYI.findall(s))
    return s


def _oku(m, a):
    return [_satir(c) for c in (*dil.oku(m), *arama.oku(m, a))]


def takma_okuma(h):
    t, d = h["icerik"], h["denetim"]
    if d["durum"] == "eksik" or any(x["kod"] in ("SEMA", "MODEL") for x in d["hatalar"]):
        return []
    try:
        if _asiri(t) or d["durum"] != "hazir" and kapi.numara_yerleri(t["soru"]):
            return []
        return _oku(*arama.takmali(t["model"], t["arama"]))
    except (KeyError, IndexError, TypeError, ValueError, AttributeError, ArithmeticError):
        return []


def hazirla(args):
    import studio
    komut, s = args[0], model.ayikla(args)
    path = lab.ROOT / ORNEK if "--ornek" in s else local_path(s["--dosya"])
    raw = reader.oku(path, True)
    iz, t = studio.sha(raw), reader.json_oku(raw)
    d = arama.taslak_denetle(t)
    secenek = SimpleNamespace(out=Path(s["--cikti"]) if "--cikti" in s else None, local=lab.YEREL in s)
    h = dict(komut=komut, args=secenek, izler=[iz], yerlesik="--ornek" in s and studio.yerlesik(ORNEK, iz),
             taslak=None, path=path, icerik=t, denetim=d)
    if komut == "eniyi-denetle":
        return h
    check(d["durum"] == "hazir", HAZIR)
    m, a = t["model"], t["arama"]
    h["planlar"] = list(islice(arama.planlar(m, a), 501))
    check(1 <= len(h["planlar"]) <= 500, HAZIR)
    check(not _asiri(t), GIZLI)
    check(eniyi_hesap.yuk(m, a) <= 3_000_000, BUYUK)
    if not h["yerlesik"]:
        h["taslak"] = dict(komut=komut, izler=[iz], yerel_sabit=secenek.local,
                           yerel_klasor=str(secenek.out or studio.yerel_klasor()),
                           goster_ek=[], tablolar=[], okuma=okuma(t))
    return h


def hesapla(h, o=None):
    if h["komut"] == "eniyi-denetle":
        t, d = h["icerik"], h["denetim"]
        hatalar = [dict(x, alan=_alan(t, x["alan"], x["kod"])) if "alan" in x else x for x in d["hatalar"]]
        varsayim = [y for y in d["varsayim"] if _alan(t, y) == y]
        h["takma_okuma"] = takma_okuma(h)
        return dict(d, hatalar=hatalar, varsayim=varsayim, okuma=h["takma_okuma"])
    if h["taslak"] is not None:
        onay.dogrula(o, h["izler"])
    m, a = h["icerik"]["model"], h["icerik"]["arama"]
    ham = eniyi_hesap.coz(m, a)
    if ham["belirli"]:
        no = ham["sonuc"]["plan"] or 1
        hizli.tanik_model(arama.uygula(m, a, h["planlar"][no - 1]))
    return ham


def gizli(h, yanit=None):
    if h["yerlesik"]:
        return []
    adlar = list(model.metinler(h["icerik"]))
    for p in (h["path"], h["args"].out):
        if p:
            adlar.extend((str(p), p.as_posix(), p.name, p.stem))
    paket = ("\n".join(h.get("takma_okuma", ())), *kapi._kaynak())
    return [x for x in dict.fromkeys(adlar) if len(x.strip()) >= 5
            and (kapi.numaralar([x]) or not any(x.strip() in k for k in paket))]


def _kapidan(x, sakli):
    def yaz(v):
        return json.dumps(v, ensure_ascii=False, allow_nan=False, sort_keys=True)
    once = yaz(x)
    sonuc = kapi.son(x, sakli)
    check(yaz(sonuc) == once, GIZLI)
    return sonuc


def _yuvarla(x):
    if isinstance(x, dict):
        return {k: _yuvarla(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_yuvarla(v) for v in x]
    return aralik.yuvarla(x) if type(x) is float else x


def _sec(ham, h):
    a = h["icerik"]["arama"]
    def sira(p):
        no = p["no"]
        maliyet = arama.maliyet_kesri(a, h["planlar"][no - 1]) if a["mod"] == "en_ucuz" else 0
        return maliyet, no
    adaylar = [ham["sonuc"]["plan"], *(ham["pareto"] or ()),
                *(p["no"] for p in sorted(ham["planlar"], key=sira))]
    return set(list(dict.fromkeys(no for no in adaylar if no is not None))[:20])


def _tohumsuz(m):
    return {k: v for k, v in m.items() if k != "tohum"}


def cikis(komut, ham, h, yanit=None):
    if komut == "eniyi-denetle":
        return dict(ham, sema="eniyi-denetim-1", komut=komut)
    t = h["icerik"]
    check(not _asiri(t), GIZLI)
    m, a = arama.takmali(t["model"], t["arama"])
    h["takma_okuma"] = satirlar = _oku(m, a)
    m = _tohumsuz(m)
    sakli = gizli(h, yanit)
    v = _kapidan(eniyi_sayfa.veri(ham, m, a, satirlar), sakli)
    cumle = [_satir(c) for c in eniyi_sayfa.cumleler(ham, m, a)]
    tam = dict(sema="eniyi-sonuc-1", komut=komut, belirli=ham["belirli"], okuma=satirlar,
               varsayim=h["denetim"]["varsayim"], mod=a["mod"], para=a["para"],
               plan_sayisi=len(ham["planlar"]), sonuc=ham["sonuc"], planlar=ham["planlar"],
               plan_kalan=0, pareto=ham["pareto"], duyarlilik=ham["duyarlilik"],
               bilgi=ham["bilgi"], cumle=cumle, sinir=eniyi_sayfa.SINIR)
    yapi = _kapidan(_yuvarla(tam), sakli)
    secilen = _sec(ham, h)
    yapi["planlar"] = sorted((p for p in yapi["planlar"] if p["no"] in secilen), key=lambda p: p["no"])
    yapi["plan_kalan"] = yapi["plan_sayisi"] - len(yapi["planlar"])
    yapi = _kapidan(yapi, sakli)
    h["sayfa"] = eniyi_sayfa.sayfa_kur(v)
    return yapi


def belge(ham, h):
    t = h["icerik"]
    m, a = t["model"], t["arama"]
    return dict(ham, model=m, arama=a, okuma=okuma(t), varsayim=h["denetim"]["varsayim"],
                cumle=eniyi_sayfa.cumleler(ham, m, a), sinir=eniyi_sayfa.SINIR)


def yerel_sayfa(ham, h):
    t = h["icerik"]
    v = eniyi_sayfa.veri(ham, _tohumsuz(t["model"]), t["arama"], okuma(t))
    return eniyi_sayfa.sayfa_kur(v)


def run(args):
    h = hazirla(args)
    if h["taslak"] is not None:
        raise onay.OnayHatasi("SSP-ONAY-GEREKLI")
    return hesapla(h)

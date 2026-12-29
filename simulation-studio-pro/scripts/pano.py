"""Bir onayla, okunan içerikler üzerinden sıralı karar panosu."""
from collections import Counter
from copy import deepcopy
from html.parser import HTMLParser
from itertools import islice
import json
import re
from types import SimpleNamespace

import arama
import canli
import dil
import eniyi
import eniyi_hesap
import kapi
import lab
import model
import onay
import pano_sayfa
from comparison import local_path
from reader import check

BUYUK = "PANO · Kararların toplamı çok büyük. Taslak sayısını ya da tekrarı azaltın."
# Ham sonuçta hesabın kendi yazdığı sözcükler ve taslak yolları. Aynı yazılmış kullanıcı adı bunlarla karışmaz.
SOZCUK = frozenset(("saglar", "saglamaz", "belirsiz", "secildi", "uygun-yok", "amac-yok", "karar-yok", "kanitli",
                    "denemeyle", "aday", "yok_kanitli", "yok_denemeyle", "artir", "azalt",
                    "bitti", "islemde", "bekliyor", "red", "terk", *dil.KURALLAR))
YOL = re.compile(r"(?:/[a-z_]+|/\d+)+")
GIZLI = "PANO · Sonuçta gizlenmesi gereken bir değer var. Sonuç yazılmadı."
# tani.sabit_ileti yalnız kaynakta aynen bulunan iletileri gösterir.
HAZIR = (
    "PANO · 1. taslak koşmaya hazır değil. model-denetle ya da eniyi-denetle ile eksikleri görün.",
    "PANO · 2. taslak koşmaya hazır değil. model-denetle ya da eniyi-denetle ile eksikleri görün.",
    "PANO · 3. taslak koşmaya hazır değil. model-denetle ya da eniyi-denetle ile eksikleri görün.",
    "PANO · 4. taslak koşmaya hazır değil. model-denetle ya da eniyi-denetle ile eksikleri görün.",
    "PANO · 5. taslak koşmaya hazır değil. model-denetle ya da eniyi-denetle ile eksikleri görün.",
    "PANO · 6. taslak koşmaya hazır değil. model-denetle ya da eniyi-denetle ile eksikleri görün.",
    "PANO · 7. taslak koşmaya hazır değil. model-denetle ya da eniyi-denetle ile eksikleri görün.",
    "PANO · 8. taslak koşmaya hazır değil. model-denetle ya da eniyi-denetle ile eksikleri görün.",
)


def _ayikla(args):
    lab.onay_secenegi_yok(args)
    tek, yollar, kalan = ["model"], [], iter(args[1:])
    for ad in kalan:
        if ad == "--dosya":
            yol = next(kalan, "")
            check(yol and not yol.startswith("--"), "Seçeneğin değeri eksik.")
            yollar.append(yol)
        else:
            tek.append(ad)
            if ad == "--cikti":
                tek.append(next(kalan, ""))
    if yollar:
        tek.extend(("--dosya", yollar[0]))
    s = model.ayikla(tek)
    check(len(yollar) <= 8, "PANO · En çok sekiz taslak verin.")
    hedef = local_path(s["--cikti"]) if "--cikti" in s else None
    return SimpleNamespace(out=hedef, local=lab.YEREL in s), yollar


def _yuk(t):
    m = t["model"]
    if t["sema"] == "arama-1":
        x = eniyi_hesap.yuk(m, t["arama"])
        return x, x * (1 if dil.belirli(m) else 4)
    n = len(m["karar"]["secenekler"]) if m["karar"] else 1
    if m["ufuk"] is None:
        m = dict(m, ufuk=0)
    return model.yuk(m), canli._beklenen_hizmet(m) * m["tekrar"] * n


def yuk(taslaklar):
    """Doldurulmuş taslakların toplam beklenen hizmet sayısı."""
    return sum(_yuk(t)[1] for t in taslaklar)


def _oku(yol, i, sec):
    # Denetim kipi, türü önceden bilinmeyen dosyayı tek seferde okur.
    if yol is None:
        b = (model, eniyi)[i]
        h = b.hazirla([b.__name__, "--ornek"])
    else:
        h = model.hazirla(["model-denetle", "--dosya", yol, "--yerel-izin"])
        t = h["icerik"]
        b = {"taslak-1": model, "arama-1": eniyi}[t["sema"]]
        if b is eniyi:
            h["denetim"] = arama.taslak_denetle(t)
        check(h["denetim"]["durum"] == "hazir", HAZIR[i])
        if b is eniyi:
            h["planlar"] = list(islice(arama.planlar(t["model"], t["arama"]), 501))
            check(1 <= len(h["planlar"]) <= 500, HAZIR[i])
            check(not eniyi._asiri(t), GIZLI)
    h.update(komut=b.__name__, args=sec)
    return h


def _bolum(alt):
    return model if alt["komut"] == "model" else eniyi


def hazirla(args):
    import studio
    sec, yollar = _ayikla(list(map(str, args)))
    hedef = local_path(sec.out or studio.yerel_klasor())
    check(not hedef.exists(), "Çıktı zaten var. Yeni bir klasör seçin.")
    altlar, izler, okuma, toplam = [], [], [], 0
    for i, yol in enumerate(yollar or [None, None]):
        try:
            alt = _oku(yol, i, sec)
            t = alt["icerik"]
            tek, pay = _yuk(t)
            satirlar = _bolum(alt).okuma(t)
        except Exception as hata:
            if isinstance(hata, ValueError) and hata.args in ((GIZLI,), (eniyi.GIZLI,)):
                raise ValueError(GIZLI) from None
            raise ValueError(HAZIR[i]) from None
        check(tek <= (model.YUK if alt["komut"] == "model" else 3_000_000), BUYUK)
        iz = alt["izler"][0]
        check(iz not in izler and all(t != a["icerik"] for a in altlar), "PANO · Aynı taslak birden çok kez verilmiş.")
        toplam += pay
        check(toplam <= 8_000_000, BUYUK)
        izler.append(iz)
        altlar.append(alt)
        okuma.extend([f"Karar {i + 1}", *satirlar])
    taslak = None
    if not all(a["yerlesik"] for a in altlar):
        taslak = dict(komut="pano", izler=izler.copy(), yerel_sabit=sec.local,
                      yerel_klasor=str(hedef), tablolar=[], goster_ek=[], okuma=okuma)
    for a in altlar:
        a.update(izler=izler.copy(), taslak=taslak)
    return dict(komut="pano", args=SimpleNamespace(out=hedef, local=sec.local),
                izler=izler, taslak=taslak, altlar=altlar)


def hesapla(h, o=None):
    if h["taslak"] is not None:
        onay.dogrula(o, h["izler"])
    return dict(sonuclar=[_bolum(a).hesapla(a, o) for a in h["altlar"]])


def _ornek(kartlar, pano=pano_sayfa.pano, rapor=pano_sayfa.rapor):
    """Başlık, rozet ve tablo kalıpları. Taslaktan metin veya sonuç almaz."""
    y = dict(secenekler=[], planlar=[], cumle=[], varsayim=[], okuma=[])
    v = [dict(kart=dict(no=i, durum=k["durum"], cumle="", gosterge=[], sonuc=y),
              model=dict(olculer=[]), arama=dict(hedefler=[]) if k["tur"] == "eniyi" else None)
         for i, k in enumerate(kartlar, 1)]
    return pano(v), rapor(v)


def _ikiz(alt):
    t = deepcopy(alt["icerik"])
    t.update(soru="", dayanak=[], kullanilmayan=[],
             varsayim=[dict(alan=v["alan"], neden="") for v in t["varsayim"]])
    m, a = t["model"], t.get("arama")
    esleme, no = {}, 0
    for liste in ("kaynaklar", "asamalar", "turler", "isler"):
        adlar = esleme[liste] = {None: None}
        for x in m[liste] or []:
            no += 1
            adlar[x["ad"]] = x["ad"] = f"\ue000{no}\ue000"

    kaynak, tur = esleme["kaynaklar"], esleme["turler"]
    for x in m["asamalar"] + (m["isler"] or []):
        if x["kaynaklar"] is not None:
            x["kaynaklar"] = [kaynak[k] for k in x["kaynaklar"]]
    for x in m["isler"] or []:
        x["tur"] = tur[x["tur"]]
    if m["karar"]:
        m["karar"]["kaynak"] = kaynak[m["karar"]["kaynak"]]

    olculer = m["olculer"] + [k["olcu"] for k in m["kisitlar"]]
    if m["amac"]:
        olculer.append(m["amac"]["olcu"])
    if a:
        for k in a["kararlar"]:
            if k["tur"] == "adet":
                k["kaynak"] = kaynak[k["kaynak"]]
        for h in a["hedefler"] + [a["pareto"], a["bilgi"] and a["bilgi"]["ceza"]]:
            if h:
                olculer.append(h["olcu"])
    for o in olculer:
        if o:
            o["tur"], o["kaynak"] = tur[o["tur"]], kaynak[o["kaynak"]]

    ek = dict(planlar=list(islice(arama.planlar(m, a), 501))) if a else {}
    return dict(komut=alt["komut"],
                args=SimpleNamespace(out=None, local=alt["args"].local),
                izler=[], yerlesik=False, path=None, icerik=t,
                denetim=alt["denetim"], **ek)


def _ikiz_ham(ham, alt, ikiz):
    """Ham sonucun, kullanıcı adları ikizin adlarıyla değiştirilmiş hâli. Sayılar aynı kalır.

    Tanınmayan metin de değişir: ham sonuca eklenen yeni bir söz çıktıya yazılırsa pano durur."""
    asil, yeni = alt["icerik"]["model"], ikiz["icerik"]["model"]
    adlar = {alan: {a["ad"]: b["ad"] for a, b in zip(asil[liste] or [], yeni[liste] or [], strict=True)}
             for alan, liste in (("asama", "asamalar"), ("is", "isler"), ("tur", "turler"), ("kaynak", "kaynaklar"))}
    hepsi = {ad: y for d in adlar.values() for ad, y in d.items()}

    def gez(x, alan=None):
        if isinstance(x, str):
            if alan in adlar and x in adlar[alan]:
                return adlar[alan][x]
            return x if x in SOZCUK or YOL.fullmatch(x) else hepsi.get(x, "\ue000?")
        if isinstance(x, dict):
            return {k: gez(v, k) for k, v in x.items()}
        return [gez(v, alan) for v in x] if isinstance(x, (list, tuple)) else x

    ek = dict(model=yeni, okuma=model.okuma(ikiz["icerik"])) if alt["komut"] == "model" else {}
    return {**gez({k: v for k, v in ham.items() if k not in ek}), **ek}


def _ikiz_ciktisi(ham, h, yanit):
    """Aynı sayıların, adı, sorusu, gerekçesi ve dosya yolu değiştirilmiş taslaklarla yazılmış çıktısı."""
    altlar = [a if a["yerlesik"] else _ikiz(a) for a in h["altlar"]]
    sonuclar = [s if a["yerlesik"] else _ikiz_ham(s, a, b)
                for s, a, b in zip(ham["sonuclar"], h["altlar"], altlar, strict=True)]
    v, yapi = _veri(dict(sonuclar=sonuclar), dict(h, altlar=altlar, taslak=None, izler=[],
                                                 args=SimpleNamespace(out=None, local=h["args"].local)), False, yanit)
    return pano_sayfa.pano(v), pano_sayfa.rapor(v), _json(yapi)


def _ikiz_okuma(alt):
    return _bolum(alt).takma_okuma(alt if alt["yerlesik"] else _ikiz(alt))


def _ayir(h, yanit):
    altlar = h["altlar"]
    satirlar = [_ikiz_okuma(a) for a in altlar]
    aday = dict.fromkeys(x for a, o in zip(altlar, satirlar, strict=True)
                         for x in eniyi.gizli(dict(a, takma_okuma=o), yanit))
    okumalar = ["\n".join(o) for o in satirlar]
    sabit = _ornek([dict(durum=d, tur=t) for d in pano_sayfa.ROZET for t in ("model", "eniyi")])
    # Kaynakta aynen bulunan sabit cümleleri alt komutların gizli işlevleri zaten eler.
    sakli, ortak = [], []
    for x in aday:
        soz = x.strip()
        if kapi.numaralar([x]):
            sakli.append(x)
        elif any(soz in s for s in sabit):
            ortak.append(soz)
        elif not any(soz in s for s in okumalar):
            sakli.append(x)
    return sakli, ortak


def gizli(h, yanit=None):
    return _ayir(h, yanit)[0]


def _veri(ham, h, yerel, yanit=None):
    v = []
    for no, (alt, sonuc) in enumerate(zip(h["altlar"], ham["sonuclar"], strict=True), 1):
        b, t = _bolum(alt), alt["icerik"]
        m, a = t["model"], t.get("arama")
        if yerel:
            y = model.belge(sonuc) if b is model else eniyi.belge(sonuc, alt)
        else:
            y = b.cikis(alt["komut"], sonuc, alt, yanit)
            check(list(map(str, y["okuma"])) == list(map(str, _ikiz_okuma(alt))), GIZLI)
            if b is model:
                m = model.takma(alt)
                y = eniyi._kapidan(y, model.gizli(alt, yanit))
            else:
                m, a = arama.takmali(m, a)
        kart = dict(no=no, **pano_sayfa.kart(y, m, a))
        v.append(dict(kart=kart, model=m, arama=a, soru=t["soru"] if yerel else None))
    kartlar = [b["kart"] for b in v]
    yapi = dict(sema="pano-sonuc-1", komut="pano", ozet=pano_sayfa.ozet(kartlar),
                kartlar=kartlar, sinir=pano_sayfa.SINIR)
    return v, yapi


def _json(yapi):
    return json.dumps(yapi, ensure_ascii=False, allow_nan=False, indent=2) + "\n"


class _Yazi(HTMLParser):
    def __init__(self, sayfa):
        super().__init__()
        self.metinler = []
        self.feed(sayfa)
        self.close()

    def handle_data(self, data):
        self.metinler.append(data)

    def handle_starttag(self, tag, attrs):
        self.metinler.extend(v for _, v in attrs if v is not None)


def cikis(komut, ham, h, yanit=None):
    try:
        v, yapi = _veri(ham, h, False, yanit)
        pano, rapor = pano_sayfa.pano(v), pano_sayfa.rapor(v)
        ekran = _json(yapi)
        yazilar = [ekran, pano, rapor, *_Yazi(pano).metinler, *_Yazi(rapor).metinler]
        denetim = [yapi, [eniyi._satir(x) for x in yazilar]]
        once = _json(denetim)
        sakli, ortak = _ayir(h, yanit)
        if ortak:
            kartlar = _json(yapi["kartlar"])
            for asil, bos in zip((pano, rapor), _ornek(yapi["kartlar"])):
                fazla = Counter(_Yazi(asil).metinler) - Counter(_Yazi(bos).metinler)
                for soz in ortak:
                    check(soz not in kartlar and asil.count(soz) <= bos.count(soz), GIZLI)
                    check(not any(soz in x for x in fazla), GIZLI)
        check(_json(kapi.son(denetim, sakli)) == once, GIZLI)
        # Kalıp sözcüğüyle aynı ya da çok kısa ad yukarıda aranamaz. Çıktı adlara bağlı değilse ikizinkiyle aynıdır.
        check((pano, rapor, ekran) == _ikiz_ciktisi(ham, h, yanit), GIZLI)
    except ValueError:
        raise ValueError(GIZLI) from None
    h["dosyalar"] = {"pano.html": pano, "rapor.html": rapor, "pano.json": ekran}
    return yapi


def yerel_dosyalar(ham, h):
    v, yapi = _veri(ham, h, True)
    return {"pano.yerel.html": pano_sayfa.pano(v, "rapor.yerel.html"),
            "rapor.yerel.html": pano_sayfa.rapor(v), "sonuc.yerel.json": _json(yapi)}


def run(args):
    h = hazirla(args)
    if h["taslak"] is not None:
        raise onay.OnayHatasi("SSP-ONAY-GEREKLI")
    return hesapla(h)

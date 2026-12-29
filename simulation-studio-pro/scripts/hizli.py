"""Eski kuyruk çekirdekleri ile model-1 arasında çeviri ve tanıklık.

Eski çekirdekler (operations.queue, firsat_deney.kuyruk) değişmez, yeni motorun sonucunu onlar doğrular.
Kıyas tam eşitliktir, yakınlık payı yoktur.
"""
from graphlib import CycleError, TopologicalSorter

import firsat_deney
import motor
import operations

SON = 10**7  # queue-1'in en büyük anı
KURAL = {"fifo": "sira", "short": "kisa"}
AYRILIK = "TANIK · İki motor aynı girdide farklı sonuç verdi. Sonuç yazılmadı."


# --- Eski biçimden model-1'e ---

def _model(kaynaklar, isler, **ek):
    """Tek aşama, tek tür. isler: (ad, geliş, süre, uygun kaynaklar veya None)."""
    return {"sema": "model-1", "kaynaklar": kaynaklar,
            "asamalar": [{"ad": "Hizmet", "kaynaklar": [k["ad"] for k in kaynaklar], "sinir": None}],
            "turler": [{"ad": "İş", "gelis": None, "ilk": None, "sure": [None], "oncelik": 1, "sabir": None}],
            "isler": [{"ad": ad, "tur": "İş", "an": an, "sure": [sure], "kaynaklar": uygun} for ad, an, sure, uygun in isler],
            "tasma": False, "isinma": 0, "tekrar": 1, "tohum": 1, "karar": None,
            "olculer": [{"ad": ad, "tur": None, "kaynak": None, "esik": None} for ad in ("biten", "bekleme_ort", "bekleme_en_uzun")],
            "amac": None, "kisitlar": []} | ek


def kuyruktan(q, kural):
    """queue-1 → model-1. operations uygunlar içinden adı en küçük olanı seçer, listeler bu yüzden ada göre dizilir."""
    return _model([{"ad": ad, "adet": 1, "vardiya": {"dongu": None, "acik": [list(s) for s in q["shifts"][ad]]}} for ad in sorted(q["shifts"])],
                  [(j["id"], j["arrival"], j["duration"], sorted(j["eligible"])) for j in q["jobs"]],
                  kural=KURAL[kural], esitlik="satir", ufuk=q["horizon"])


def firsattan(isler, kapasite, acilis, kural):
    """firsat_deney.kuyruk girdisi → model-1."""
    vardiya = None if acilis is None else {"dongu": None, "acik": [[acilis, None]]}
    return _model([{"ad": "Kaynak", "adet": kapasite, "vardiya": vardiya}],
                  [(f"İş {i}", an, sure, None) for i, (an, sure) in enumerate(isler, 1)],
                  kural=kural, esitlik="kisa", ufuk=None)


# --- model-1'den eski çekirdeğe ---

def _isler(m):
    """[(an, süre, uygun kaynaklar)]. İki çekirdeğin ortak koşulu sağlanmıyorsa None."""
    turler = {t["ad"]: t for t in m["turler"]}
    if (len(m["asamalar"]) > 1 or m["asamalar"][0]["sinir"] is not None or len({t["oncelik"] for t in m["turler"]}) > 1
            or any(t["gelis"] or t["sabir"] for t in m["turler"])):
        return None
    isler = []
    for x in m["isler"]:
        d = turler[x["tur"]]["sure"][0]
        if x["sure"] is None and d["dagilim"] != "sabit":
            return None
        isler.append((x["an"], d["deger"] if x["sure"] is None else x["sure"][0], x["kaynaklar"] or m["asamalar"][0]["kaynaklar"]))
    return isler


class _Gelis(float):
    """firsat_deney.kuyruk yalnız `başlangıç − geliş` farkını verir. Bu gelişle fark yerine başlangıcın kendisi döner.

    Ufuktan önce başlayan iş yuvarlanmış farktan geri toplanarak kesin ayrılamaz.
    """
    def __sub__(self, _):
        return float(self)

    def __rsub__(self, baslangic):
        return baslangic


def _firsat(m, isler):
    vardiya = m["kaynaklar"][0]["vardiya"]
    if (len(m["kaynaklar"]) > 1 or "kisa" not in (m["kural"], m["esitlik"])
            or vardiya is not None and (len(vardiya["acik"]) > 1 or vardiya["acik"][0][1] is not None)):
        return None
    acilis = None if vardiya is None else vardiya["acik"][0][0]
    return firsat_deney.kuyruk([(_Gelis(an), sure) for an, sure, _ in isler], m["kaynaklar"][0]["adet"], acilis, m["kural"])


def _tam(x):
    """5.0 → 5. Kesirli sayı olduğu gibi kalır, onu operations.validate geri çevirir."""
    return int(x) if x == int(x) else x


def _takvim(vardiya, ufuk):
    """Ufuktan önce açılan aralıklar. Sonu olmayan aralık SON'da kapanır."""
    if vardiya is None:
        return [[0, SON]]
    acik = [[_tam(a), SON if b is None else _tam(b)] for a, b in vardiya["acik"]]
    if vardiya["dongu"] is None:
        return acik
    dongu, cikti, kay = _tam(vardiya["dongu"]), [], 0
    while kay < ufuk:
        cikti += [[a + kay, b + kay] for a, b in acik if a + kay < ufuk]
        kay += dongu
    return cikti or acik[:1]  # queue-1 boş takvim almaz; bu aralık ufuktan sonradır


def _kaynak_sirasi(isler):
    """Her işin tercih sırasını koruyan tek sıra. Listeler çelişiyorsa None."""
    sira = TopologicalSorter()
    for uygun in {tuple(u) for _, _, u in isler}:
        for once, sonra in zip((None,) + uygun, uygun):
            sira.add(sonra, *(() if once is None else (once,)))
    try:
        return list(sira.static_order())
    except CycleError:
        return None


def _operations(m, isler):
    kaynaklar, sira = {k["ad"]: k for k in m["kaynaklar"]}, _kaynak_sirasi(isler)
    if sira is None or m["tasma"] and any(k["vardiya"] for k in m["kaynaklar"]) or sum(k["adet"] for k in m["kaynaklar"]) > 50:
        return None
    ufuk = SON if m["ufuk"] is None else _tam(m["ufuk"])
    birimler, takvim = {}, {}
    for ad in sira:
        saatler = _takvim(kaynaklar[ad]["vardiya"], ufuk)
        birimler[ad] = [f"B{len(takvim) + i:02}" for i in range(1, kaynaklar[ad]["adet"] + 1)]
        takvim |= dict.fromkeys(birimler[ad], saatler)
    isler = [(_tam(an), _tam(sure), [b for ad in uygun for b in birimler[ad]]) for an, sure, uygun in isler]
    dizi = sorted(range(len(isler)), key=lambda i: isler[i][:2]) if m["esitlik"] == "kisa" else range(len(isler))
    q = {"schema": "queue-1", "unit": "dk", "horizon": ufuk, "shifts": takvim,
         "jobs": [{"id": f"{i}", "arrival": isler[i][0], "duration": isler[i][1], "eligible": isler[i][2]} for i in dizi]}
    try:
        operations.validate(q)
    except ValueError:
        return None
    # Sonu olmayan aralığı SON'da kapatmak, ancak hiçbir iş oraya varamıyorsa sonucu değiştirmez.
    if any(k["vardiya"] is None or k["vardiya"]["acik"][-1][1] is None for k in m["kaynaklar"]):
        sureler = [sure for _, sure, _ in isler]
        durgun = max([an for an, _, _ in isler] + [x for s in takvim.values() for a, b in s for x in (a, b) if x < SON])
        if min(ufuk + max(sureler), durgun + sum(sureler)) > SON:
            return None
    baslangic = [None] * len(isler)
    for s in operations.queue(q, "short" if m["kural"] == "kisa" else "fifo")["trace"]:
        baslangic[int(s["id"])] = s.get("start")
    return baslangic


CEKIRDEK = {"operations": _operations, "firsat": _firsat}


def eski(m, motor):
    """Modelin eski çekirdekteki beklemeleri, isler sırasıyla. Ufuktan önce başlamayan işte None. Model sığmıyorsa None."""
    cekirdek, isler = CEKIRDEK[motor], _isler(m)
    baslangic = isler and cekirdek(m, isler)
    if baslangic is None:
        return None
    return [None if b is None or m["ufuk"] is not None and b >= m["ufuk"] else b - an for b, (an, _, _) in zip(baslangic, isler)]


# --- Tanık ---

def _ayni(a, b):
    if a != b:
        raise ValueError(AYRILIK)


def _satir(s):
    """Yeni motorun iz satırı, operations biçiminde."""
    satir = dict(id=s["is"], row=s["no"], arrival=s["gelis"], wait=s["bekleme"], state=s["durum"])
    if s["baslangic"] is None:
        return satir
    return satir | dict(start=s["baslangic"], end=s["bitis"], resource=s["kaynak"], state={"bitti": "çıktı", "islemde": "işlemde"}[s["durum"]])


def tanik_kuyruk(q, secenekler):
    """operations.compare(...)["options"] içindeki her kuralı yeni motorla iz iz kıyaslar."""
    for s in secenekler:
        _ayni([_satir(x) for x in motor.kos(kuyruktan(q, s["rule"]), iz=True)["iz"]], s["trace"])


def tanik_model(m):
    """Her seçeneğin ilk tekrarını sığdığı eski çekirdeklerle kıyaslar. Bütün seçenekler kıyaslandıysa True."""
    karar, hepsi = m["karar"], True
    for i, deger in [(None, None)] if karar is None else enumerate(karar["secenekler"]):
        x = m
        if karar and karar["alan"] == "kural":
            x = m | {"kural": deger}
        elif karar:
            x = m | {"kaynaklar": [k | {"adet": deger} if k["ad"] == karar["kaynak"] else k for k in m["kaynaklar"]]}
        eskiler = [e for ad in CEKIRDEK if (e := eski(x, ad)) is not None]
        hepsi &= bool(eskiler)
        if eskiler:
            yeni = [None] * len(m["isler"])
            for s in motor.kos(m, i, iz=True)["iz"]:
                yeni[s["no"] - 1] = None if s["baslangic"] is None else s["bekleme"]
            for e in eskiler:
                _ayni(yeni, e)
    return hepsi

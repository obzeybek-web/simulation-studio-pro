"""Ortak model dili: model-1 denetimi ve geri okuması, taslak-1 denetimi, takma adlı kopya.

Hata iletisi ve denetim dönüşü kullanıcının yazdığı hiçbir metni taşımaz, yalnız modelin kendi yollarını yazar.
"""
import ast
from bisect import bisect_left
import copy
import math
import re
import unicodedata

from operations import label
from reader import folded

ENCOK = 10**9
ACILIS_SINIRI = 100_000
DAGILIMLAR = {"sabit": ("deger",), "ustel": ("ortalama",), "duzgun": ("alt", "ust"), "ucgen": ("alt", "tepe", "ust"), "erlang": ("k", "ortalama")}
KURALLAR = {"sira": "önce gelen önce", "kisa": "kısa iş önce"}
OLCULER = {
    "bekleme_ort": "ortalama bekleme", "bekleme_en_uzun": "en uzun bekleme", "asan_pay": "beklemesi eşiği aşanların payı",
    "sistem_ort": "gelişten çıkışa ortalama süre", "biten": "biten iş sayısı", "red_pay": "geri çevrilenlerin payı",
    "terk_pay": "beklemekten vazgeçenlerin payı", "kuyruk_ort": "kuyrukta bekleyen ortalama iş sayısı",
    "doluluk": "doluluk oranı", "son_bitis": "son işin bitiş anı", "kaynak_adedi": "kaynak adedi"}
KAYNAKLI, TURSUZ = ("doluluk", "kaynak_adedi"), ("doluluk", "kaynak_adedi", "son_bitis")
ILETI = {
    "SEMA": "Alanlar eksik, fazla veya tanınmıyor.", "BOYUT": "Liste boş ya da çok uzun.", "AD": "Ad geçersiz, yineleniyor ya da listede yok.",
    "SAYI": "Sayı geçersiz ya da sınır dışında.", "SECENEK": "Değer izin verilenlerden biri değil.",
    "VARDIYA": "Vardiya aralıkları geçersiz.", "KURAL": "Alan modelin öbür alanlarıyla çelişiyor.",
    "MUDAHALE": "Müdahale geçersiz."}


class ModelHatasi(ValueError):
    def __init__(self, kod, alan):
        super().__init__(f"MODEL · {ILETI[kod]} Yer: {alan or '/'}")
        self.kod, self.alan = kod, alan or "/"


# --- model-1 denetimi ---

def _iste(kosul, kod, alan):
    if not kosul:
        raise ModelHatasi(kod, alan)


def _nesne(x, anahtarlar, yol):
    _iste(type(x) is dict and set(x) == set(anahtarlar.split()), "SEMA", yol)


def _liste(x, alt, ust, yol):
    _iste(type(x) is list and alt <= len(x) <= ust, "BOYUT", yol)


def _sayi(x, yol):
    _iste(type(x) in (int, float) and 0 <= x <= ENCOK, "SAYI", yol)


def _tam(x, alt, ust, yol):
    _iste(type(x) is int and alt <= x <= ust, "SAYI", yol)


def _adlar(liste, yol):
    """Listedeki adlar. Ad kuralı operations.label ile aynıdır."""
    adlar = set()
    for i, x in enumerate(liste):
        _iste(label(x["ad"]) and x["ad"] not in adlar, "AD", f"{yol}/{i}/ad")
        adlar.add(x["ad"])
    return adlar


def _var(ad, adlar, yol):
    _iste(type(ad) is str and ad in adlar, "AD", yol)


def _kaynak_listesi(x, adlar, yol):
    _liste(x, 1, 50, yol)
    for i, ad in enumerate(x):
        _var(ad, adlar, f"{yol}/{i}")
        _iste(ad not in x[:i], "AD", f"{yol}/{i}")


def _dagilim(d, yol, gelis=False):
    _iste(type(d) is dict and type(d.get("dagilim")) is str and d["dagilim"] in DAGILIMLAR, "SEMA", yol)
    alanlar = DAGILIMLAR[d["dagilim"]]
    _nesne(d, " ".join(("dagilim", *alanlar)), yol)
    for k in alanlar:
        _sayi(d[k], f"{yol}/{k}")
    if "ortalama" in d:
        _iste(d["ortalama"] > 0, "SAYI", f"{yol}/ortalama")
    if "k" in d:
        _tam(d["k"], 2, 20, f"{yol}/k")
    if "alt" in d:
        _iste(d["alt"] < d["ust"], "SAYI", f"{yol}/ust")
        _iste(d["alt"] <= d.get("tepe", d["alt"]) <= d["ust"], "SAYI", f"{yol}/tepe")
    if gelis and "deger" in d:
        _iste(d["deger"] > 0, "SAYI", f"{yol}/deger")


def _vardiya(v, yol):
    _nesne(v, "dongu acik", yol)
    dongu = v["dongu"]
    if dongu is not None:
        _sayi(dongu, f"{yol}/dongu")
        _iste(dongu > 0, "SAYI", f"{yol}/dongu")
    _liste(v["acik"], 1, 366, f"{yol}/acik")
    onceki = 0
    for i, aralik in enumerate(v["acik"]):
        y = f"{yol}/acik/{i}"
        _iste(type(aralik) is list and len(aralik) == 2, "VARDIYA", y)
        a, b = aralik
        _sayi(a, f"{y}/0")
        _iste(onceki is not None and onceki <= a, "VARDIYA", f"{y}/0")  # Ucu açık aralıktan sonra aralık gelmez.
        if b is None:
            _iste(dongu is None, "VARDIYA", f"{y}/1")
        else:
            _sayi(b, f"{y}/1")
            _iste(a < b and (dongu is None or b <= dongu), "VARDIYA", f"{y}/1")
        onceki = b


def _acilis(v, ufuk):
    """Ufka kadar açılan aralık sayısı."""
    if v is None:
        return 0
    if v["dongu"] is None:
        return len(v["acik"])
    return sum(math.ceil(min((ufuk - a) / v["dongu"], 2 * ACILIS_SINIRI)) for a, _ in v["acik"] if a < ufuk)


def _olcu(o, kaynaklar, turler, yol):
    _nesne(o, "ad tur kaynak esik", yol)
    _iste(type(o["ad"]) is str and o["ad"] in OLCULER, "SECENEK", f"{yol}/ad")
    if o["ad"] in TURSUZ:
        _iste(o["tur"] is None, "KURAL", f"{yol}/tur")
    elif o["tur"] is not None:
        _var(o["tur"], turler, f"{yol}/tur")
    if o["ad"] in KAYNAKLI:
        _var(o["kaynak"], kaynaklar, f"{yol}/kaynak")
    else:
        _iste(o["kaynak"] is None, "KURAL", f"{yol}/kaynak")
    if o["ad"] == "asan_pay":
        _sayi(o["esik"], f"{yol}/esik")
    else:
        _iste(o["esik"] is None, "KURAL", f"{yol}/esik")


def denetle(m):
    """model-1'in bütün kuralları. İlk yanlışta ModelHatasi."""
    _nesne(m, "sema kaynaklar asamalar turler isler kural esitlik tasma ufuk isinma tekrar tohum karar olculer amac kisitlar", "")
    _iste(m["sema"] == "model-1", "SEMA", "/sema")

    _liste(m["kaynaklar"], 1, 50, "/kaynaklar")
    for i, k in enumerate(m["kaynaklar"]):
        y = f"/kaynaklar/{i}"
        _nesne(k, "ad adet vardiya", y)
        _tam(k["adet"], 1, 1000, f"{y}/adet")
        if k["vardiya"] is not None:
            _vardiya(k["vardiya"], f"{y}/vardiya")
    kaynaklar = _adlar(m["kaynaklar"], "/kaynaklar")

    _liste(m["asamalar"], 1, 5, "/asamalar")
    for i, a in enumerate(m["asamalar"]):
        y = f"/asamalar/{i}"
        _nesne(a, "ad kaynaklar sinir", y)
        _kaynak_listesi(a["kaynaklar"], kaynaklar, f"{y}/kaynaklar")
        if a["sinir"] is not None:
            _tam(a["sinir"], 0, ENCOK, f"{y}/sinir")
    _adlar(m["asamalar"], "/asamalar")
    asama = len(m["asamalar"])

    _liste(m["turler"], 1, 10, "/turler")
    for i, t in enumerate(m["turler"]):
        y = f"/turler/{i}"
        _nesne(t, "ad gelis ilk sure oncelik sabir", y)
        _liste(t["sure"], asama, asama, f"{y}/sure")
        for j, d in enumerate(t["sure"]):
            if d is not None:
                _dagilim(d, f"{y}/sure/{j}")
        if t["gelis"] is None:
            _iste(t["ilk"] is None, "KURAL", f"{y}/ilk")
        else:
            _dagilim(t["gelis"], f"{y}/gelis", gelis=True)
            _iste(any(t["sure"]), "KURAL", f"{y}/sure")
        if t["ilk"] is not None:
            _sayi(t["ilk"], f"{y}/ilk")
        _tam(t["oncelik"], 1, 9, f"{y}/oncelik")
        if t["sabir"] is not None:
            _dagilim(t["sabir"], f"{y}/sabir")
    _adlar(m["turler"], "/turler")
    turler = {t["ad"]: t for t in m["turler"]}

    gelisli = any(t["gelis"] for t in m["turler"])
    if m["isler"] is None:
        _iste(gelisli, "KURAL", "/isler")
    else:
        _liste(m["isler"], 1, 500, "/isler")
        for i, x in enumerate(m["isler"]):
            y = f"/isler/{i}"
            _nesne(x, "ad tur an sure kaynaklar", y)
            _var(x["tur"], turler, f"{y}/tur")
            _sayi(x["an"], f"{y}/an")
            sure = turler[x["tur"]]["sure"]
            if x["sure"] is not None:
                sure = x["sure"]
                _liste(sure, asama, asama, f"{y}/sure")
                for j, s in enumerate(sure):
                    if s is not None:
                        _sayi(s, f"{y}/sure/{j}")
            _iste(any(s is not None for s in sure), "KURAL", f"{y}/sure")
            if x["kaynaklar"] is not None:
                _iste(asama == 1, "KURAL", f"{y}/kaynaklar")
                _kaynak_listesi(x["kaynaklar"], kaynaklar, f"{y}/kaynaklar")
        _adlar(m["isler"], "/isler")

    for alan in ("kural", "esitlik"):
        _iste(m[alan] in (("sira", "kisa") if alan == "kural" else ("satir", "kisa")), "SECENEK", f"/{alan}")
    _iste(type(m["tasma"]) is bool, "SECENEK", "/tasma")

    ufuk = m["ufuk"]
    _sayi(m["isinma"], "/isinma")
    if ufuk is None:
        _iste(not gelisli and not any(k["vardiya"] and k["vardiya"]["dongu"] for k in m["kaynaklar"]), "KURAL", "/ufuk")
        _iste(m["isinma"] == 0, "KURAL", "/isinma")
    else:
        _sayi(ufuk, "/ufuk")
        _iste(ufuk > 0, "SAYI", "/ufuk")
        _iste(m["isinma"] < ufuk, "KURAL", "/isinma")
    _iste(sum(_acilis(k["vardiya"], ufuk) for k in m["kaynaklar"]) <= ACILIS_SINIRI, "BOYUT", "/kaynaklar")
    _tam(m["tekrar"], *((1, 1) if belirli(m) else (10, 1000)), "/tekrar")
    _tam(m["tohum"], 0, 10**15, "/tohum")

    if (karar := m["karar"]) is not None:
        _nesne(karar, "alan kaynak secenekler", "/karar")
        _iste(karar["alan"] in ("adet", "kural"), "SECENEK", "/karar/alan")
        _liste(karar["secenekler"], 2, 10, "/karar/secenekler")
        for i, s in enumerate(karar["secenekler"]):
            y = f"/karar/secenekler/{i}"
            if karar["alan"] == "adet":
                _tam(s, 1, 1000, y)
            else:
                _iste(s in ("sira", "kisa"), "SECENEK", y)
            _iste(s not in karar["secenekler"][:i], "SECENEK", y)
        if karar["alan"] == "adet":
            _var(karar["kaynak"], kaynaklar, "/karar/kaynak")
        else:
            _iste(karar["kaynak"] is None, "KURAL", "/karar/kaynak")
            _iste(m["kural"] in karar["secenekler"], "KURAL", "/kural")

    _liste(m["olculer"], 1, 10, "/olculer")
    for i, o in enumerate(m["olculer"]):
        _olcu(o, kaynaklar, turler, f"/olculer/{i}")
    if m["amac"] is not None:
        _nesne(m["amac"], "yon olcu", "/amac")
        _iste(m["amac"]["yon"] in ("kucult", "buyult"), "SECENEK", "/amac/yon")
        _olcu(m["amac"]["olcu"], kaynaklar, turler, "/amac/olcu")
    _liste(m["kisitlar"], 0, 3, "/kisitlar")
    for i, k in enumerate(m["kisitlar"]):
        y = f"/kisitlar/{i}"
        _nesne(k, "olcu sinir deger", y)
        _olcu(k["olcu"], kaynaklar, turler, f"{y}/olcu")
        _iste(k["sinir"] in ("en_cok", "en_az"), "SECENEK", f"{y}/sinir")
        _sayi(k["deger"], f"{y}/deger")


def belirli(m):
    """Modelde rastgele hiçbir şey yok mu: dolu bütün dağılımlar sabit. İş kendi süresini verse de türün dağılımı sayılır."""
    return all(d is None or d["dagilim"] == "sabit" for t in m["turler"] for d in (t["gelis"], t["sabir"], *t["sure"]))


# --- Geri okuma ---

def _yaz(x):
    return format(x + 0, ".12g").replace(".", ",")


def _yakin(x):
    """Okumayı kolaylaştıran türetilmiş sayı, dört anlamlı basamak."""
    y = float(f"{x:.4g}")
    return _yaz(y) if math.isclose(x, y, rel_tol=1e-12) else f"yaklaşık {_yaz(y)}"


def _dk(x):
    """Dakika ve yanında daha tanıdık birim: birim yanlışı burada göze çarpar."""
    ek = ""
    if x >= 1440:
        ek = f" ({_yakin(x / 1440)} gün)"
    elif x >= 60:
        ek = f" ({_yakin(x / 60)} saat)"
    elif 0 < x < 1:
        ek = f" ({_yakin(x * 60)} saniye)"
    return f"{_yaz(x)} dakika{ek}"


def _sirala(parcalar, bag="ve"):
    *bas, son = parcalar
    return f"{', '.join(bas)} {bag} {son}" if bas else son


def _sure_sozu(d):
    ad = d["dagilim"]
    if ad == "sabit":
        return f"tam {_dk(d['deger'])}"
    if ad == "ustel":
        return f"ortalama {_dk(d['ortalama'])}, üstel dağılır"
    if ad == "duzgun":
        return f"en az {_dk(d['alt'])}, en çok {_dk(d['ust'])}, aradaki her değer eşit olası"
    if ad == "ucgen":
        return f"en az {_dk(d['alt'])}, çoğu kez {_dk(d['tepe'])}, en çok {_dk(d['ust'])}, üçgen dağılır"
    return f"ortalama {_dk(d['ortalama'])}, Erlang dağılır (k = {_yaz(d['k'])})"


def _gelis_sozu(d):
    ad = d["dagilim"]
    if ad in ("duzgun", "ucgen"):
        ort = (d["alt"] + d["ust"]) / 2 if ad == "duzgun" else (d["alt"] + d["tepe"] + d["ust"]) / 3
    else:
        ort = d["deger"] if ad == "sabit" else d["ortalama"]
    hiz = f"saatte {_yakin(60 / ort)}" if ort <= 60 else f"günde {_yakin(1440 / ort)}" if ort <= 1440 else f"{_yakin(ort / 1440)} günde bir"
    if ad == "sabit":
        return f"Tam {_yaz(ort)} dakikada bir gelir ({hiz}), aralıklar sabit."
    if ad == "ustel":
        return f"Ortalama {_yaz(ort)} dakikada bir gelir ({hiz}), aralıklar üstel."
    if ad == "erlang":
        return f"Ortalama {_yaz(ort)} dakikada bir gelir ({hiz}), aralıklar Erlang (k = {_yaz(d['k'])})."
    return f"İki geliş arası {_sure_sozu(d)} (ortalama {hiz})."


def _vardiya_sozu(v):
    if v is None:
        return "hep açık."
    araliklar = [f"{_yaz(a)} ve sonrası" if b is None else f"{_yaz(a)}–{_yaz(b)}" for a, b in v["acik"]]
    toplam = "" if v["acik"][-1][1] is None else f", toplam {_yakin(sum(b - a for a, b in v['acik']) / 60)} saat"
    yineleme = f"{_dk(v['dongu']).replace('dakika', 'dakikada bir', 1)} yinelenir" if v["dongu"] else "yinelenmez"
    return f"açık olduğu dakikalar (koşunun başından) {'; '.join(araliklar)}{toplam}; {yineleme}."


def _olcu_sozu(o):
    soz = OLCULER[o["ad"]]
    if o["esik"] is not None:
        soz += f" (eşik {_dk(o['esik'])})"
    if o["kaynak"] is not None:
        soz += f", {o['kaynak']}"
    return soz + (f", yalnız {o['tur']}" if o["tur"] is not None else "")


def _kisit_degeri(o, x):
    if o["ad"] in ("bekleme_ort", "bekleme_en_uzun", "sistem_ort", "son_bitis"):
        return _dk(x)
    if o["ad"] in ("asan_pay", "red_pay", "terk_pay", "doluluk"):
        return f"{_yaz(x)} (yüzde {_yakin(100 * x)})"
    return f"{_yaz(x)} {'adet' if o['ad'] == 'kaynak_adedi' else 'iş'}"


def oku(m):
    """Modelin Türkçe geri okuması, alan başına bir cümle. Tohum dışındaki her sayı yazılır."""
    c = [f"{k['ad']}: {_yaz(k['adet'])} adet, {_vardiya_sozu(k['vardiya'])}" for k in m["kaynaklar"]]
    asamalar = [a["ad"] for a in m["asamalar"]]
    for i, a in enumerate(m["asamalar"], 1):
        c.append(f"{a['ad']} ({i}. aşama): işi {_sirala(a['kaynaklar'], 'ya da')} yapar" + (", biri yeter." if len(a["kaynaklar"]) > 1 else "."))
        c.append(f"{a['ad']} kuyruğu: " + ("bekleyen sayısı sınırsız." if a["sinir"] is None else
                 f"en çok {_yaz(a['sinir'])} iş bekler" + (", yer bulamayan geri çevrilir." if a["sinir"] else ", yani bekleme yeri yok, hemen başlayamayan geri çevrilir.")))
    for t in m["turler"]:
        c.append(f"{t['ad']}: " + (_gelis_sozu(t["gelis"]) if t["gelis"] else "Kendiliğinden gelmez, yalnız iş listesinde vardır."))
        if t["gelis"]:
            c.append(f"{t['ad']}: İlk geliş " + ("bir aralık sonradır." if t["ilk"] is None else f"koşunun başından {_dk(t['ilk'])} sonradır."))
        for ad, d in zip(asamalar, t["sure"]):
            c.append(f"{t['ad']}, {ad}: " + (f"iş süresi {_sure_sozu(d)}." if d else "bu aşamaya uğramaz." if t["gelis"] else "süresi iş listesinde yazar."))
        c.append(f"{t['ad']}: Önceliği {_yaz(t['oncelik'])}. Küçük sayı önce alınır, başlamış iş kesilmez.")
        c.append(f"{t['ad']}: " + ("Beklemekten vazgeçmez." if t["sabir"] is None else f"Her kuyrukta sabrı {_sure_sozu(t['sabir'])}; sabrı dolan ayrılır."))
    for x in m["isler"] or []:
        sure = "süresi türününki" if x["sure"] is None else "süresi " + ", ".join(f"{ad} {'yok' if s is None else _dk(s)}" for ad, s in zip(asamalar, x["sure"]))
        kaynak = f", yalnız {_sirala(x['kaynaklar'], 'ya da')} yapar" if x["kaynaklar"] else ""
        c.append(f"İş listesi, {x['ad']} ({x['tur']}): geliş anı {_dk(x['an'])}, {sure}{kaynak}.")
    c.append(f"Kuyruk kuralı: aynı öncelikte {KURALLAR[m['kural']]}.")
    c.append("Eşitlikte " + ("listede önce yazılan iş önce alınır." if m["esitlik"] == "satir" else "süresi kısa olan iş önce alınır."))
    c.append("Vardiya bitince başlanan iş tamamlanır." if m["tasma"] else "Vardiya bitmeden yetişmeyecek iş başlamaz.")
    c.append("Koşu son iş bitince durur." if m["ufuk"] is None else f"Koşu {_dk(m['ufuk'])} sürer.")
    c.append(f"Isınma {_dk(m['isinma'])}: " + ("bu sürede gelen işler sonuca sayılmaz." if m["isinma"] else "bütün işler sonuca sayılır."))
    c.append(f"Koşu {_yaz(m['tekrar'])} kez yapılır" + (", modelde rastgelelik yoktur." if belirli(m) else ", her birinde rastgele değerler değişir."))
    if karar := m["karar"]:
        if karar["alan"] == "adet":
            c.append(f"Karşılaştırılan seçenekler: {karar['kaynak']} adedi {_sirala([_yaz(s) for s in karar['secenekler']])}.")
        else:
            c.append(f"Karşılaştırılan seçenekler: {_sirala([KURALLAR[s] for s in karar['secenekler']])}.")
    c += [f"Ölçü: {_olcu_sozu(o)}." for o in m["olculer"]]
    if m["amac"]:
        c.append(f"Amaç, {'en küçük' if m['amac']['yon'] == 'kucult' else 'en büyük'} olması istenen: {_olcu_sozu(m['amac']['olcu'])}.")
    for k in m["kisitlar"]:
        c.append(f"Koşul: {_olcu_sozu(k['olcu'])}, {'en çok' if k['sinir'] == 'en_cok' else 'en az'} {_kisit_degeri(k['olcu'], k['deger'])}.")
    return c


def takmali(m):
    """Adları listedeki sıraya göre takma ada çevrilmiş kopya."""
    m = copy.deepcopy(m)
    esleme = {}
    for liste, ad, hane in (("kaynaklar", "Kaynak", 2), ("asamalar", "Aşama", 2), ("turler", "Tür", 2), ("isler", "İş", 3)):
        esleme[liste] = {}
        for i, x in enumerate(m[liste] or [], 1):
            esleme[liste][x["ad"]] = x["ad"] = f"{ad} {i:0{hane}d}"
    kaynak, tur = esleme["kaynaklar"], esleme["turler"]
    for x in m["asamalar"] + (m["isler"] or []):
        if x["kaynaklar"] is not None:
            x["kaynaklar"] = [kaynak[k] for k in x["kaynaklar"]]
    for x in m["isler"] or []:
        x["tur"] = tur[x["tur"]]
    if m["karar"]:
        m["karar"]["kaynak"] = kaynak.get(m["karar"]["kaynak"])
    for o in m["olculer"] + [k["olcu"] for k in m["kisitlar"]] + ([m["amac"]["olcu"]] if m["amac"] else []):
        o["tur"], o["kaynak"] = tur.get(o["tur"]), kaynak.get(o["kaynak"])
    return m


# --- Sorudaki sayılar ---

SOZLER = {"sıfır": 0, "iki": 2, "üç": 3, "dört": 4, "beş": 5, "altı": 6, "yedi": 7, "sekiz": 8, "dokuz": 9, "on": 10, "yirmi": 20, "otuz": 30,
          "kırk": 40, "elli": 50, "altmış": 60, "yetmiş": 70, "seksen": 80, "doksan": 90, "yüz": 100, "bin": 1000, "buçuk": .5, "bir": 1}
TEKIL = {"yarım": .5, "çeyrek": .25, "½": .5, "¼": .25, "¾": .75, "ikişer": 2, "üçer": 3, "dörder": 4, "beşer": 5, "altışar": 6, "yedişer": 7,
         "sekizer": 8, "dokuzar": 9, "onar": 10}
BIR = ("bir", "tek", "birer")  # Tanımlık olabilir: soruda aranmaz, sözün içinde 1 sayılır.
SADE = str.maketrans("çğıöşü", "cgiosu")


def _sade_ekle(sozluk):
    """Türkçe harfsiz yazım da tanınır: "uc", "dort". Tersi tanınmaz: "ön" on değildir."""
    return sozluk | {k.translate(SADE): v for k, v in sozluk.items()}


SOZLER, TEKIL = _sade_ekle(SOZLER), _sade_ekle(TEKIL)
_ATOM = "|".join(sorted(SOZLER, key=len, reverse=True))
BITISIK = re.compile(f"(?:{_ATOM})+")  # onbeş, ikiyüz
ATOM = re.compile(_ATOM)
# Ekli yazım soruda aranmaz (bilinen sınır), ama sözün içinde değer sayılır: "ikiden üçe", "sekiz buçukta". Zamir ve başka anlam olanlar (ondan, yüzde, binen) dışarıda.
EKLI = re.compile("(" + "|".join(k for k in SOZLER if k not in ("on", "yüz", "yuz", "bin", "bir")) + "|dörd|dord|buçuğ|bucug)"
                  "(?:y?[ae]|[dt][ae]n?|y?[ıiuü]|[ıiuü]n[ıiuü]?|n[ıiuü]n|s[ıiuü](?:n[ıiuüae])?)")
YUMUSAK = {"dörd": 4, "dord": 4, "buçuğ": .5, "bucug": .5}
PARCA = re.compile(
    r"(?P<binlik>[1-9]\d{0,2}(?:\.\d{3})+(?:,\d+)?(?![.,]?\d))"      # 1.250 ve 1.250,5
    r"|(?P<ondalik>\d+[.,]\d+(?![.,]?\d))"                           # 2,5 ve 17.30
    r"|(?P<dizi>\d+(?:[.,]\d+)+)"                                    # 26.12.2026 ve 2,3,4: her parçası ayrı sayı
    r"|(?P<tam>\d+)|(?P<soz>[^\W\d_]+)")


def _rakam(e):
    """Rakamla yazılmış bir sayının alabileceği değerler."""
    s = e.group()
    if e["binlik"]:
        return {float(s.replace(".", "").replace(",", "."))}
    degerler = {float(s.replace(",", "."))}
    if saat := re.fullmatch(r"(\d\d?)\.(\d\d)", s):
        a, b = map(int, saat.groups())
        if saat[1] != "0" and a <= 24 and b < 60:
            degerler |= {a, b}
    return degerler


def _birlesik(d):
    """Art arda sayı sözlerinin tek sayı olarak değeri, geçerli değilse None. "yüz elli" 150, "iki üç" None."""
    toplam, grup, tavan, binli = 0, 0, math.inf, False
    for x in d:
        if x == 1000 and not binli:
            toplam, grup, tavan, binli = (grup or 1) * 1000, 0, math.inf, True
        elif x == 100 and grup in range(10):
            grup, tavan = (grup or 1) * 100, 100
        elif x < tavan:
            grup, tavan = grup + x, 10 if x >= 10 and x % 10 == 0 else 1 if x >= 1 else 0
        else:
            return None
    return toplam + grup


def _sozcuk(s):
    """Bir sözcükteki sayılar: ([değer, …], soruda aranır mı). Sayı değilse None."""
    for w in (folded(s), s.lower()):  # İkincisi Türkçe harfsiz büyük yazım içindir: "IKI".
        if w in BIR:
            return [1], False
        if w in TEKIL:
            return [TEKIL[w]], True
        if BITISIK.fullmatch(w):
            return [SOZLER[a] for a in ATOM.findall(w)], True
        if e := EKLI.fullmatch(w):
            return [YUMUSAK.get(e[1], SOZLER.get(e[1]))], False
    return None


class _Sayilar:
    """Metindeki sayılar. Parça: [baş, son, değerler, küme, aranır mı]. Aynı kümedeki parçalar tek sayıdır ("yüz elli")."""

    def __init__(self, metin, numaralar=()):
        """numaralar: kişisel numaraların yerleri. İçlerindeki rakamlar sayılır ve aranır ama değer vermez."""
        self.metin, self.parca, self._bellek = metin, [], {}
        kume, onceki = 0, None  # onceki: son parçanın (sonu, sözcük mü, değeri)
        for e in PARCA.finditer(metin):
            if e["dizi"]:
                for r in re.finditer(r"\d+", e.group()):
                    kume += 1
                    self.parca.append([e.start() + r.start(), e.start() + r.end(), {int(r.group())}, kume, True])
                onceki = None
                continue
            if not e["soz"]:
                kume, degerler = kume + 1, _rakam(e)
                self.parca.append([*e.span(), degerler, kume, True])
                onceki = (e.end(), False, max(degerler))
                continue
            bulunan = _sozcuk(e.group())
            if not bulunan:
                onceki = None
                continue
            d, aranir = bulunan
            yapisik = onceki and not metin[onceki[0]:e.start()].strip() and folded(e.group()) not in ("tek", "birer")
            if yapisik and (onceki[1] or d[0] in (100, 1000, .5)):  # Rakamdan sonra yalnız "yüz", "bin", "buçuk" eklenir.
                if d == [1] and onceki[2] >= 10:
                    aranir = True  # yirmi bir
                elif d[0] == .5 and onceki[2] == 1:
                    self.parca[-1][4] = True  # bir buçuk
            else:
                kume += 1
            self.parca += [[*e.span(), {x}, kume, aranir] for x in d]
            onceki = (e.end(), True, d[-1])
        self._bas = [p[0] for p in self.parca]
        self._kapali = {i for bas, son, *_ in numaralar for i, p in enumerate(self.parca) if p[0] < son and p[1] > bas}

    def aralikta(self, bas, son):
        """Bütünüyle aralığın içindeki parçaların sıraları."""
        i = bisect_left(self._bas, bas)
        while i < len(self.parca) and self.parca[i][1] <= son:
            yield i
            i += 1

    def degerler(self, bas, son):
        """(Aralıktaki sayıların bütün değerleri, tanımlık olabilecek "bir" var mı)."""
        if (bas, son) not in self._bellek:
            kumeler, bir = {}, False
            for i in self.aralikta(bas, son):
                if i in self._kapali:
                    continue
                b, s, d, kume, _ = self.parca[i]
                kumeler.setdefault(kume, []).append((b, s, d, not self.metin[b].isdigit()))
            degerler = set()
            for parcalar in kumeler.values():
                gruplar, gid = [], []
                for i, (b, _, _, soz) in enumerate(parcalar):
                    if i and soz and parcalar[i - 1][3] and b <= parcalar[i - 1][1]:
                        gruplar[-1][1] = i + 1
                    else:
                        gruplar.append([i, i + 1])
                    gid.append(len(gruplar) - 1)
                tek = [max(d) for _, _, d, _ in parcalar]
                for gb, gs in gruplar:
                    if gs - gb > 1:
                        degerler.add(_birlesik(tek[gb:gs]))
                    elif parcalar[gb][2] == {1} and parcalar[gb][3]:
                        bir = True
                    else:
                        degerler |= parcalar[gb][2]
                for gb, _ in gruplar:
                    degerler |= {_birlesik(tek[gb:j]) for j in range(gb + 2, min(len(tek), gb + 8) + 1) if gid[gb] != gid[j - 1]}
            self._bellek[bas, son] = degerler - {None}, bir
        return self._bellek[bas, son]


# --- taslak-1 denetimi ---

SABITLER = {1, 7, 12, 24, 60, 100, 1000, 1440, 10080}
EKSIKLER = ("gelis", "sure", "kaynak_adedi", "vardiya", "ufuk", "sinir", "sabir", "oncelik", "karar", "amac", "diger")
TASLAK = {"dayanak": {"alan": str, "soz": str, "sira": int, "hesap": str}, "kullanilmayan": {"soz": str, "sira": int, "neden": str},
          "varsayim": {"alan": str, "neden": str}, "eksik": {"kod": str, "soru": str}}
DAYANAKSIZ = re.compile(r"/turler/\d+/oncelik|/tekrar|/tohum|/isinma")
SIFIR_BASI = re.compile(r"/kaynaklar/\d+/vardiya/acik/\d+/0")
DONGU = re.compile(r"/kaynaklar/\d+/vardiya/dongu")
ISLEM = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b, ast.Div: lambda a, b: a / b}


def _bicim(t):
    """Taslağın biçimindeki ilk yanlışın yolu, yoksa None."""
    if type(t) is not dict or set(t) != {"sema", "soru", "model", *TASLAK}:
        return "/"
    if t["sema"] != "taslak-1":
        return "/sema"
    if type(t["soru"]) is not str or not t["soru"].strip():
        return "/soru"
    for ad, alanlar in TASLAK.items():
        if type(t[ad]) is not list:
            return f"/{ad}"
        for i, x in enumerate(t[ad]):
            if type(x) is not dict or set(x) != set(alanlar):
                return f"/{ad}/{i}"
            for k, tip in alanlar.items():
                if type(x[k]) is not tip or tip is int and x[k] < 1 or k in ("neden", "soru") and not x[k].strip():
                    return f"/{ad}/{i}/{k}"
            if ad == "eksik" and x["kod"] not in EKSIKLER:
                return f"/{ad}/{i}/kod"
    if (t["model"] is None) != bool(t["eksik"]):
        return "/model"
    return next((f"/{ad}" for ad in ("dayanak", "varsayim") if t["eksik"] and t[ad]), None)


def _hesapla(hesap, kesin=False):
    """(sonuç, kullanılan sayılar). Yalnız sayı, dört işlem ve ayraç; başka her şey ValueError."""
    hesap = hesap.strip()
    if not re.fullmatch(r"[0-9.+\-*/() ]{1,60}", hesap):
        raise ValueError
    hesap = re.sub(r"(?<![\d.])0+(?=\d)", "", hesap)
    sayilar = set()

    def yuru(n):
        if type(n) is ast.Constant and type(n.value) in (int, float):
            sayilar.add(n.value)
            if kesin:
                from fractions import Fraction
                return Fraction(hesap[n.col_offset:n.end_col_offset])
            return n.value
        if type(n) is ast.BinOp and type(n.op) in ISLEM:
            return ISLEM[type(n.op)](yuru(n.left), yuru(n.right))
        raise ValueError

    return yuru(ast.parse(hesap, mode="eval").body), sayilar


def _hesap_tutar(hesap, deger, sozde, bir, kesin=False):
    """hesap alanın değerini, sözdeki sayılardan mı veriyor."""
    if deger == 0 and hesap.strip() == "0":
        return True
    try:
        sonuc, sayilar = _hesapla(hesap, kesin)
        uyuyor = float(sonuc) == float(deger) if kesin else math.isclose(sonuc, deger, rel_tol=1e-9)
    except (ValueError, SyntaxError, ArithmeticError):
        return False
    if not sayilar <= sozde | SABITLER or not uyuyor:
        return False
    # "10 dakikada bir" sözündeki "bir", yalnız sabitlerle yazılmış hesabı kurtarmaz.
    return bool(sayilar & sozde) or bir and 1 in sayilar and (not sozde or sonuc == 1)


def _yapraklar(x, yol=""):
    if type(x) in (dict, list):
        for k, v in x.items() if type(x) is dict else enumerate(x):
            yield from _yapraklar(v, f"{yol}/{k}")
    else:
        yield yol, x


def _dayanak_ister(yol, x):
    return not (DAYANAKSIZ.fullmatch(yol) or x == 0 and SIFIR_BASI.fullmatch(yol) or x in (1440, 10080) and DONGU.fullmatch(yol))


def _numaradan(degerler, numaralar):
    """Değerlerinin rakamları bir numaranın art arda en az sekiz hanesini birlikte örten alanlar. degerler: {alan: sayı}."""
    bulunan = set()
    for _, _, n in numaralar:
        yer = {}  # Numaradaki hane: o haneyi taşıyan alanlar
        for alan, x in degerler.items():
            r = re.sub(r"\D", "", _yaz(x).partition("e")[0]).lstrip("0")
            for e in re.finditer(f"(?={r})", n) if len(r) > 1 else ():
                for i in range(e.start(), e.start() + len(r)):
                    yer.setdefault(i, set()).add(alan)
        for i in range(len(n) - 7):
            if all(j in yer for j in range(i, i + 8)):
                bulunan.update(*(yer[j] for j in range(i, i + 8)))
    return bulunan


def taslak_denetle(t, ek=None):
    """Taslağın her sayısını soruyla karşılaştırır. Hata fırlatmaz, düzeltmez. Sorudaki telefon, TCKN veya IBAN'ın rakamları hesaba giremez."""
    from kapi import numara_yerleri  # Motor da bu dosyayı yükler, ona kapı gerekmez.

    def don(durum, hatalar, eksik=(), sayi=(0, 0, 0), varsayim=()):
        return {"durum": durum, "hatalar": hatalar, "eksik": list(eksik), "sayi": dict(zip(("soruda", "bagli", "kullanilmayan"), sayi)), "varsayim": list(varsayim)}

    if yol := _bicim(t):
        return don("duzelt", [{"kod": "SEMA", "alan": yol}])
    hatalar, alanlar = [], None
    if t["model"] is not None:
        try:
            denetle(t["model"])
            alanlar = dict(_yapraklar(t["model"]))
            alanlar.update(ek["alanlar"] if ek is not None else {})
        except ModelHatasi as e:
            hatalar.append({"kod": "MODEL", "alan": e.alan})
    soru = unicodedata.normalize("NFC", t["soru"])
    numaralar = numara_yerleri(soru)
    sayilar, yerler = _Sayilar(soru, numaralar), {}

    def bul(x):
        """Sözün soruda istenen geçişi: (baş, son) ya da None."""
        soz = unicodedata.normalize("NFC", x["soz"])
        if soz not in yerler:
            yerler[soz] = [e.start() for e in re.finditer(f"(?={re.escape(soz)})", soru)] if soz.strip() else []
        yer = yerler[soz][x["sira"] - 1:x["sira"]]
        return (yer[0], yer[0] + len(soz)) if yer else None

    bagli, bagli_alan = set(), set()
    for i, d in enumerate(t["dayanak"]):
        yer = bul(d)
        if yer is None:
            hatalar.append({"kod": "SOZ-YOK", "dayanak": i})
        else:
            bagli.update(sayilar.aralikta(*yer))
        if alanlar is None:
            continue
        deger = alanlar.get(d["alan"])
        tutar = type(deger) in (int, float) and d["alan"] not in bagli_alan
        if not tutar or yer and not _hesap_tutar(d["hesap"], deger, *sayilar.degerler(*yer), kesin=ek is not None and d["alan"].startswith("/arama/")):
            hatalar.append({"kod": "HESAP", "dayanak": i})
        bagli_alan.add(d["alan"])
    kullanilmayan = set()
    for i, d in enumerate(t["kullanilmayan"]):
        if yer := bul(d):
            kullanilmayan.update(sayilar.aralikta(*yer))
        else:
            hatalar.append({"kod": "SOZ-YOK", "alan": f"/kullanilmayan/{i}/soz"})

    varsayim = []
    if alanlar is not None:
        for i, v in enumerate(t["varsayim"]):
            alan = v["alan"]
            if alan not in bagli_alan and (alan == "/ufuk" or alan in alanlar and (alan.startswith("/karar/secenekler/") or ek is not None and alan in ek["varsayilir"])):
                varsayim.append(alan)
            else:  # Modelde olmayan alan kullanıcı metni olabilir, yazılmaz.
                hatalar.append({"kod": "VARSAYIM", "alan": alan if alan in alanlar else f"/varsayim/{i}/alan"})
        hatalar += [{"kod": "DAYANAK-YOK", "alan": yol} for yol, x in alanlar.items()
                    if type(x) in (int, float) and yol not in bagli_alan and yol not in varsayim and _dayanak_ister(yol, x) and (ek is None or yol not in ek["dayanaksiz"])]
        bos = {yol: x for yol, x in alanlar.items() if type(x) in (int, float) and yol not in bagli_alan and yol != "/tohum"}  # Tohum yazılmaz.
        hatalar += [{"kod": "VARSAYIM", "alan": yol} for yol in sorted(_numaradan(bos, numaralar))]

    kumeler = {}
    for i, p in enumerate(sayilar.parca):
        if p[4]:
            kumeler.setdefault(p[3], set()).add(i)
    if not t["eksik"]:  # Eksik taslakta model yoktur, sayıların bağlanacağı yer de yoktur.
        hatalar += [{"kod": "SAYI-KAYIP", "yer": n} for n, k in enumerate(kumeler.values(), 1) if not k <= bagli | kullanilmayan]
    sayi = (len(kumeler), sum(bool(k & bagli) for k in kumeler.values()), sum(k <= kullanilmayan and not k & bagli for k in kumeler.values()))
    eksik = list(dict.fromkeys(x["kod"] for x in t["eksik"]))
    return don("duzelt" if hatalar else "eksik" if eksik else "hazir", hatalar, eksik, sayi, varsayim)

"""Görev rotaları, vardiya ve yetkili ekip. Küçük, sentetik ve belirli olay modeli.

Zaman, gün başından dakikadır. Aralıklarda başlangıç dahil, bitiş hariçtir.
Aynı dakikada sıra: hat ve vardiya sınırları, biten adımlar, gelen lokomotifler,
öncelik sırasıyla başlayan adımlar, en son görev tahsisi.
"""
from heapq import heapify, heappop, heappush
from itertools import permutations, product
from math import inf
import re

from horizon import gerekli

SURUM = "rota-1.0"
KIMLIK = re.compile(r"[A-Z][1-9][0-9]?")
KOD = re.compile(r"[a-z][a-z0-9_]{0,19}")
SAAT = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]|24:00")
AZAMI = dict(islemler=6, ozellikler=8, hatlar=8, ekipler=10, lokomotifler=8, gorevler=8)
AZAMI_SENARYO = 96
SIRA_SINIRI = 6  # 6! = 720 öncelik sırası. Üstünde tam sayım yapılmaz.
AILE = dict(hat_kapali="hat", hat_yetmez="hat", yetki_yok="yetki",
            vardiya_disi="vardiya", vardiya_yetmez="vardiya", dolu="sira")
KURALLAR = [
    "Hazır adımlar öncelik sırasıyla başlatılır. Sıra, planlanan görevi erken kalkan lokomotiften başlar.",
    "Adım bölünmez. Hattın açık süresine ve ekibin kalan vardiyasına bütünüyle sığmıyorsa başlamaz.",
    "Her adım bir hat ve o işleme yetkili tek bir ekip kullanır. Önce en az yetkisi olan ekip seçilir.",
    "Boş ve uygun hat ile ekip varken adım bekletilmez. Sonraki iş için kaynak ayrılmaz.",
    "Zamanında hazır olan planlı lokomotif kendi görevinde kalır.",
    "Açık görevler uygun, hazır ve o saatlerde boş lokomotiflerle en çok görevi karşılayacak biçimde eşlenir. "
    "Eşitlikte önce erken kalkan görev, sonra en az özelliği olan lokomotif seçilir.",
    "Hazır olma anı ihtiyaç saatine eşitse görev zamanındadır. Bir dakika geç kalırsa aksar.",
]


def sirali(kimlik):
    return kimlik[0], int(kimlik[1:])


def saat(n):
    return f"{n // 60:02d}:{n % 60:02d}"


def kucuk(metin):
    return metin.replace("I", "ı").replace("İ", "i").lower()


# --- Girdi -----------------------------------------------------------------

def dakika(v):
    gerekli(type(v) is str and SAAT.fullmatch(v), "Saat SS:DD biçiminde olmalı.")
    return int(v[:2]) * 60 + int(v[3:])


def tam(v, alt, ust, ad):
    gerekli(type(v) is int and alt <= v <= ust, f"{ad} {alt}–{ust} arası tam sayı olmalı.")
    return v


def yazi(v):
    gerekli(type(v) is str and v == v.strip() and 1 <= len(v) <= 60 and v.isprintable(),
            "Ad 1–60 yazdırılabilir karakter olmalı.")
    return v


def alanlar(v, adlar):
    gerekli(type(v) is dict and set(v) == set(adlar.split()), "Alanlar eksik veya fazla.")
    return v


def dizi(v, alt, ust):
    gerekli(type(v) is list and alt <= len(v) <= ust, "Liste boyutu sınır dışında.")
    return v


def aralik(v, ufuk):
    dizi(v, 2, 2)
    a, b = map(dakika, v)
    gerekli(ufuk[0] <= a < b <= ufuk[1], "Aralık ufkun içinde ve artan olmalı.")
    return a, b


def sozluk(v, sinir):
    gerekli(type(v) is dict and 1 <= len(v) <= sinir, "Sözlük boyutu sınır dışında.")
    gerekli(all(KOD.fullmatch(k) for k in v), "Kod küçük ASCII harfle başlamalı.")
    return {k: yazi(ad) for k, ad in v.items()}


def secili(v, evren, bos=False):
    dizi(v, 0 if bos else 1, len(evren))
    gerekli(all(type(x) is str and x in evren for x in v) and len(set(v)) == len(v),
            "Tanımsız veya yinelenen kod.")
    return tuple(sorted(v))


def kimlikler(liste):
    adlar = [x["id"] for x in liste]
    gerekli(len(set(adlar)) == len(adlar), "Yinelenen kimlik.")
    return sorted(liste, key=lambda x: sirali(x["id"]))


def kimlik(v):
    gerekli(type(v) is str and KIMLIK.fullmatch(v), "Kimlik L1 biçiminde olmalı.")
    return v


def ekip_oku(v, islemler, ufuk):
    alanlar(v, "id ad yetki vardiya")
    return dict(id=kimlik(v["id"]), ad=yazi(v["ad"]), yetki=secili(v["yetki"], islemler, True),
                vardiya=aralik(v["vardiya"], ufuk))


def model(veri):
    """Ham JSON sözleşmesini doğrula ve dakika cinsinden iç modele çevir."""
    alanlar(veri, "sema kaynak birim ufuk gecis islemler ozellikler hatlar ekipler "
                  "lokomotifler gorevler eksenler tarama")
    gerekli((veri["sema"], veri["kaynak"], veri["birim"]) == ("rota-1", "sentetik", "dk"),
            "Yalnız sentetik rota-1 girdisi ve dakika birimi kabul edilir.")
    ufuk = aralik(veri["ufuk"], (0, 1440))
    islemler = sozluk(veri["islemler"], AZAMI["islemler"])
    ozellikler = sozluk(veri["ozellikler"], AZAMI["ozellikler"])
    hatlar = []
    for h in dizi(veri["hatlar"], 1, AZAMI["hatlar"]):
        alanlar(h, "id ad islem acik")
        gerekli(type(h["islem"]) is str and h["islem"] in islemler, "Hattın işlemi tanımsız.")
        hatlar.append(dict(id=kimlik(h["id"]), ad=yazi(h["ad"]), islem=h["islem"],
                           acik=(aralik(h["acik"], ufuk),)))
    ekipler = [ekip_oku(e, islemler, ufuk) for e in dizi(veri["ekipler"], 1, AZAMI["ekipler"])]
    loklar = []
    for lok in dizi(veri["lokomotifler"], 1, AZAMI["lokomotifler"]):
        alanlar(lok, "id ad ozellik gelis rota")
        gelis = dakika(lok["gelis"])
        gerekli(ufuk[0] <= gelis < ufuk[1], "Geliş ufkun dışında.")
        rota = []
        for adim in dizi(lok["rota"], 0, 6):
            dizi(adim, 2, 2)
            gerekli(type(adim[0]) is str and adim[0] in islemler, "Rota işlemi tanımsız.")
            rota.append((adim[0], tam(adim[1], 1, 1440, "Süre")))
        loklar.append(dict(id=kimlik(lok["id"]), ad=yazi(lok["ad"]), gelis=gelis, rota=tuple(rota),
                           ozellik=secili(lok["ozellik"], ozellikler, True), goreve=True))
    loklar = kimlikler(loklar)
    lok_adlari = {x["id"]: x for x in loklar}
    gorevler = []
    for g in dizi(veri["gorevler"], 1, AZAMI["gorevler"]):
        alanlar(g, "id ad kalkis donus hazirlik gerek plan")
        kalkis, donus = aralik([g["kalkis"], g["donus"]], ufuk)
        ihtiyac = kalkis - tam(g["hazirlik"], 0, 240, "Hazırlık")
        gerekli(ihtiyac >= ufuk[0], "Hazırlık ufuktan önce başlıyor.")
        gerek = secili(g["gerek"], ozellikler, True)
        gerekli(type(g["plan"]) is str and g["plan"] in lok_adlari, "Planlı lokomotif tanımsız.")
        gerekli(set(gerek) <= set(lok_adlari[g["plan"]]["ozellik"]), "Planlı lokomotif göreve uygun değil.")
        gorevler.append(dict(id=kimlik(g["id"]), ad=yazi(g["ad"]), kalkis=kalkis, donus=donus,
                             ihtiyac=ihtiyac, gerek=gerek, plan=g["plan"]))
    gorevler = sorted(kimlikler(gorevler), key=lambda g: g["kalkis"])
    for i, a in enumerate(gorevler):
        for b in gorevler[i + 1:]:
            gerekli(a["plan"] != b["plan"] or not kesisir(a, b), "Planda çifte tahsis var.")
    m = dict(ufuk=ufuk, gecis=tam(veri["gecis"], 0, 120, "Geçiş"), islemler=islemler,
             ozellikler=ozellikler, hatlar=kimlikler(hatlar), ekipler=kimlikler(ekipler),
             lokomotifler=loklar, gorevler=gorevler, one=())
    tekil = [x["id"] for ad in ("hatlar", "ekipler", "lokomotifler", "gorevler") for x in m[ad]]
    gerekli(len(set(tekil)) == len(tekil), "Kimlik türler arasında da tek olmalı.")
    eksenler = eksen_oku(veri["eksenler"])
    t = alanlar(veri["tarama"], "ekip alt ust")
    gerekli(t["ekip"] in [e["id"] for e in ekipler], "Taranan ekip tanımsız.")
    tam(t["alt"], -720, 0, "Alt kaydırma")
    tam(t["ust"], 0, 720, "Üst kaydırma")
    bas, son = next(e["vardiya"] for e in ekipler if e["id"] == t["ekip"])
    gerekli(ufuk[0] <= bas + t["alt"] and son + t["ust"] <= ufuk[1], "Kaydırma ufku aşıyor.")
    return m, eksenler, dict(t)


def eksen_oku(veri):
    eksenler, toplam = [], 1
    for e in dizi(veri, 2, 4):
        alanlar(e, "id ad rol secenekler")
        gerekli(type(e["id"]) is str and KOD.fullmatch(e["id"]) and type(e["rol"]) is str
                and e["rol"] in ("kosul", "mudahale"), "Eksen kimliği veya rolü geçersiz.")
        secenekler = []
        for s in dizi(e["secenekler"], 2, 8):
            alanlar(s, "id ad degisim")
            gerekli(type(s["id"]) is str and KOD.fullmatch(s["id"]), "Seçenek kodu geçersiz.")
            secenekler.append(dict(id=s["id"], ad=yazi(s["ad"]), degisim=dizi(s["degisim"], 0, 4)))
        gerekli(not secenekler[0]["degisim"] and all(s["degisim"] for s in secenekler[1:]),
                "İlk seçenek değişiklik içermez, diğerleri içerir.")
        gerekli(len({s["id"] for s in secenekler}) == len(secenekler), "Yinelenen seçenek.")
        eksenler.append(dict(id=e["id"], ad=yazi(e["ad"]), rol=e["rol"], secenekler=secenekler))
        toplam *= len(secenekler)
    gerekli(len({e["id"] for e in eksenler}) == len(eksenler), "Yinelenen eksen.")
    gerekli({e["rol"] for e in eksenler} == {"kosul", "mudahale"}, "En az bir koşul ve bir müdahale gerekli.")
    gerekli(toplam <= AZAMI_SENARYO, "Senaryo sayısı sınırı aşıyor.")
    return eksenler


# --- Müdahale --------------------------------------------------------------

def kes(pencereler, a, b):
    """Açık pencerelerden kapanma aralığını çıkar."""
    parcalar = []
    for x, y in pencereler:
        parcalar += [(x, min(y, a)), (max(x, b), y)]
    return tuple((x, y) for x, y in parcalar if x < y)


def degistir(m, tablo, kim, **yeni):
    gerekli(type(kim) is str and any(x["id"] == kim for x in m[tablo]), "Değişikliğin hedefi tanımsız.")
    return {**m, tablo: [{**x, **yeni} if x["id"] == kim else x for x in m[tablo]]}


def bul(m, tablo, kim):
    return next((x for x in m[tablo] if x["id"] == kim), None)


def uygula(m, degisimler):
    """Aynı temel modelin değiştirilmiş kopyası. Girdi modelini değiştirmez."""
    for d in degisimler:
        tur = d.get("tur") if type(d) is dict else None
        if tur == "kapat":
            alanlar(d, "tur hat bas son")
            a, b = aralik([d["bas"], d["son"]], m["ufuk"])
            hedef = bul(m, "hatlar", d["hat"])
            m = degistir(m, "hatlar", d["hat"], acik=kes(hedef["acik"] if hedef else (), a, b))
        elif tur == "vardiya":
            alanlar(d, "tur ekip bas son")
            m = degistir(m, "ekipler", d["ekip"], vardiya=aralik([d["bas"], d["son"]], m["ufuk"]))
        elif tur == "yetki":
            alanlar(d, "tur ekip islem")
            hedef = bul(m, "ekipler", d["ekip"])
            gerekli(hedef and type(d["islem"]) is str and d["islem"] in m["islemler"]
                    and d["islem"] not in hedef["yetki"], "Yetki değişikliği geçersiz.")
            m = degistir(m, "ekipler", d["ekip"], yetki=tuple(sorted((*hedef["yetki"], d["islem"]))))
        elif tur == "ekip_ekle":
            alanlar(d, "tur ekip")
            yeni = ekip_oku(d["ekip"], m["islemler"], m["ufuk"])
            gerekli(not any(bul(m, t, yeni["id"]) for t in ("hatlar", "ekipler", "lokomotifler", "gorevler")),
                    "Yeni ekip kimliği kullanılıyor.")
            m = {**m, "ekipler": kimlikler([*m["ekipler"], yeni])}
        elif tur == "goreve_verme":
            alanlar(d, "tur lokomotif")
            m = degistir(m, "lokomotifler", d["lokomotif"], goreve=False)
        elif tur == "one_al":
            alanlar(d, "tur lokomotif")
            gerekli(bul(m, "lokomotifler", d["lokomotif"]), "Öne alınan lokomotif tanımsız.")
            m = {**m, "one": (d["lokomotif"], *(x for x in m["one"] if x != d["lokomotif"]))}
        else:
            gerekli(False, "Değişiklik türü tanınmıyor.")
    return m


def oncelik(m):
    """Öne alınanlar, sonra planlı görevi erken kalkanlar, sonra görevi olmayanlar."""
    ilk = {}
    for g in m["gorevler"]:
        ilk.setdefault(g["plan"], g["kalkis"])
    kalan = [x["id"] for x in m["lokomotifler"] if x["id"] not in m["one"]]
    return (*m["one"], *sorted(kalan, key=lambda k: (ilk.get(k, 10**6), sirali(k))))


# --- Çizelge ---------------------------------------------------------------

def sigar(pencereler, a, b):
    for x, y in pencereler:
        if x <= a and b <= y:
            return True
    return False


def sevk_kaynagi(m):
    """İşlem başına hatlar ve seçim sırasıyla ekipler. Aynı kaynaklı günlerde bir kez hazırlanır."""
    hatlar = {k: [(h["id"], h["acik"]) for h in m["hatlar"] if h["islem"] == k] for k in m["islemler"]}
    ekipler = {k: [(e["id"], *e["vardiya"]) for e in sorted(m["ekipler"], key=lambda e: (len(e["yetki"]), sirali(e["id"])))
                   if k in e["yetki"]] for k in m["islemler"]}
    return hatlar, ekipler, [a for h in m["hatlar"] for a, _ in h["acik"]] + [e["vardiya"][0] for e in m["ekipler"]]


def cizelge(m, sira, kaynak=None):
    """Boşta bekletmeyen, bölünmez adımlı sevk. {(lok, no): (hazır, baş, bit, hat, ekip)}. kaynak: sevk_kaynagi(m)."""
    loklar = {x["id"]: x for x in m["lokomotifler"]}
    hatlar, ekipler, acilis = kaynak or sevk_kaynagi(m)
    bos = {x["id"]: 0 for tablo in ("hatlar", "ekipler") for x in m[tablo]}
    durum = {k: (0, loklar[k]["gelis"]) for k in sira}
    acik = [k for k in sira if loklar[k]["rota"]]  # Adımı kalan lokomotifler, öncelik sırasıyla.
    # Yeni başlangıç yalnız geliş, bitiş, pencere açılışı veya vardiya başında mümkün olur.
    olay = [loklar[k]["gelis"] for k in acik] + acilis
    heapify(olay)
    kayit, son = {}, -1
    while olay and acik:
        t = heappop(olay)
        if t == son:
            continue
        son = t
        for k in tuple(acik):
            no, hazir = durum[k]
            if hazir > t:
                continue
            rota = loklar[k]["rota"]
            islem, sure = rota[no]
            bit = t + sure
            for hat, pencereler in hatlar[islem]:
                if bos[hat] <= t and sigar(pencereler, t, bit):
                    break
            else:
                continue
            for ekip, bas, bitis in ekipler[islem]:
                if bos[ekip] <= t and bas <= t and bit <= bitis:
                    break
            else:
                continue
            bos[hat] = bos[ekip] = bit
            kayit[k, no] = (hazir, t, bit, hat, ekip)
            sonraki = bit + m["gecis"]
            durum[k] = (no + 1, sonraki)
            heappush(olay, bit)
            if no + 1 < len(rota):
                heappush(olay, sonraki)
            else:
                acik.remove(k)
    return kayit


def hazirlar(m, kayit):
    """Rotası biten lokomotifin hazır anı. Bitmeyen için None."""
    sonuc = {}
    for lok in m["lokomotifler"]:
        n = len(lok["rota"])
        son = kayit.get((lok["id"], n - 1))
        sonuc[lok["id"]] = lok["gelis"] if not n else son[2] if son else None
    return sonuc


def bekleme(m, kayit, k):
    """Bir lokomotifin her adımında dakika dakika bekleme nedeni."""
    lok = bul(m, "lokomotifler", k)
    hazir, adimlar = lok["gelis"], []
    for no, (islem, sure) in enumerate(lok["rota"]):
        satir = kayit.get((k, no))
        son = satir[1] if satir else m["ufuk"][1]
        parcalar = []
        for t in range(hazir, son):
            neden = engel(m, kayit, islem, sure, t)
            if parcalar and parcalar[-1][2:] == neden:
                parcalar[-1][1] = t + 1
            else:
                parcalar.append([t, t + 1, *neden])
        adimlar.append(dict(lok=k, no=no, islem=islem, sure=sure, hazir=hazir,
                            bas=satir[1] if satir else None, bit=satir[2] if satir else None,
                            hat=satir[3] if satir else None, ekip=satir[4] if satir else None,
                            bekleme=parcalar))
        if not satir:
            adimlar += [dict(lok=k, no=j, islem=i, sure=s, hazir=None, bas=None, bit=None, hat=None,
                             ekip=None, bekleme=[]) for j, (i, s) in enumerate(lok["rota"]) if j > no]
            break
        hazir = satir[2] + m["gecis"]
    return adimlar


def engel(m, kayit, islem, sure, t):
    """Önce hat, sonra yetki, sonra vardiya, en son doluluk. [kod, engelleyenler] döner."""
    hatlar = [h for h in m["hatlar"] if h["islem"] == islem]
    uygun = [h["id"] for h in hatlar if sigar(h["acik"], t, t + sure)]
    if not uygun:
        acik = [h["id"] for h in hatlar if sigar(h["acik"], t, t + 1)]
        return ["hat_yetmez", acik] if acik else ["hat_kapali", [h["id"] for h in hatlar]]
    yetkili = [e for e in m["ekipler"] if islem in e["yetki"]]
    if not yetkili:
        return ["yetki_yok", []]
    hazir = [e["id"] for e in yetkili if sigar([e["vardiya"]], t, t + sure)]
    if not hazir:
        gorevde = [e["id"] for e in yetkili if sigar([e["vardiya"]], t, t + 1)]
        return ["vardiya_yetmez", gorevde] if gorevde else ["vardiya_disi", [e["id"] for e in yetkili]]
    mesgul = {x: lok for (lok, _), (_, a, b, hat, ekip) in kayit.items() if a <= t < b for x in (hat, ekip)}
    for grup in (uygun, hazir):
        if all(x in mesgul for x in grup):
            return ["dolu", sorted({mesgul[x] for x in grup}, key=sirali)]
    raise RuntimeError("Boş kaynak varken bekleme oluştu.")


# --- Görev tahsisi ---------------------------------------------------------

def kesisir(a, b):
    return a["ihtiyac"] < b["donus"] and b["ihtiyac"] < a["donus"]


def tahsis(m, hazir, koru=True):
    """Zamanındaki planı koru, açık görevleri en çok karşılayan yedek eşlemesini bul."""
    loklar = {x["id"]: x for x in m["lokomotifler"]}
    sonuc, acik = {}, []
    for g in m["gorevler"]:
        k = g["plan"]
        if koru and loklar[k]["goreve"] and hazir[k] is not None and hazir[k] <= g["ihtiyac"]:
            sonuc[g["id"]] = k
        else:
            acik.append(g)
    if not acik:
        return sonuc
    dolu = {k: [g for g in m["gorevler"] if sonuc.get(g["id"]) == k] for k in loklar}
    adaylar = []
    for g in acik:
        uygun = [k for k, x in loklar.items() if x["goreve"] and set(g["gerek"]) <= set(x["ozellik"])
                 and hazir[k] is not None and hazir[k] <= g["ihtiyac"]
                 and not any(kesisir(g, d) for d in dolu[k])]
        adaylar.append(sorted(uygun, key=lambda k: (len(loklar[k]["ozellik"]), sirali(k))))
    en_iyi = [(-1,), {}]

    def ara(i, secim, puan):
        # Derinlik öncelikli sıra eşitlik kuralını verir. Yalnız kesin iyileşme kaydedilir.
        if i == len(acik):
            if (sum(puan), *puan) > en_iyi[0]:
                en_iyi[:] = [(sum(puan), *puan), dict(secim)]
            return
        if sum(puan) + len(acik) - i < en_iyi[0][0]:
            return
        for k in adaylar[i]:
            if not any(secim.get(d["id"]) == k and kesisir(acik[i], d) for d in acik[:i]):
                secim[acik[i]["id"]] = k
                ara(i + 1, secim, [*puan, 1])
                del secim[acik[i]["id"]]
        ara(i + 1, secim, [*puan, 0])

    ara(0, {}, [])
    return sonuc | en_iyi[1]


def alt_sinir(m):
    """Her lokomotif sahada yalnızmış gibi en erken hazır olsa bile aksayacak görev sayısı.

    Rakip iş hiçbir adımı öne çekemez. Bu nedenle sıra değiştirmek, iş bekletmek veya
    planlı tahsisi bozmak bu sayının altına inemez.
    """
    erken = {}
    for lok in m["lokomotifler"]:
        erken[lok["id"]] = hazirlar(m, cizelge(m, (lok["id"],)))[lok["id"]]
    return len(m["gorevler"]) - len(tahsis(m, erken, koru=False))


def aday_listesi(m, hazir, atama, g):
    """Planı tutmayan bir görevde her lokomotifin seçilme veya elenme nedeni."""
    satirlar = []
    for lok in m["lokomotifler"]:
        k, eksik = lok["id"], [m["ozellikler"][x] for x in g["gerek"] if x not in lok["ozellik"]]
        baska = next((d["id"] for d in m["gorevler"] if d is not g and atama.get(d["id"]) == k
                      and kesisir(g, d)), None)
        if atama.get(g["id"]) == k:
            kod, metin = "secildi", f"Görevi üstlendi. Hazır olma {saat(hazir[k])}."
        elif eksik:
            kod, metin = "uygun_degil", "Uygun değil. Eksik özellik: " + ", ".join(eksik) + "."
        elif not lok["goreve"]:
            kod, metin = "goreve_verilmez", "Bu senaryoda göreve verilmiyor."
        elif hazir[k] is None:
            kod, metin = "hazir_degil", "Gün içinde hazır olmuyor."
        elif hazir[k] > g["ihtiyac"]:
            kod, metin = "gec", f"Hazır olma {saat(hazir[k])}, {hazir[k] - g['ihtiyac']} dk geç."
        elif baska:
            kod, metin = "tahsisli", f"Aynı saatlerde {baska} görevine tahsisli."
        else:
            kod, metin = "gerek_kalmadi", "Uygun ve boş, gerek kalmadı."
        satirlar.append(dict(lok=k, kod=kod, metin=metin))
    return satirlar


def yalniz_bitis(m, k, no=0, t=None):
    """k sahada yalnızken, no numaralı adımı t anında hazırsa rotanın bitişi. Bitmezse sonsuz."""
    lok = bul(m, "lokomotifler", k)
    tek = degistir(m, "lokomotifler", k, gelis=lok["gelis"] if t is None else t, rota=lok["rota"][no:])
    son = hazirlar(tek, cizelge(tek, (k,)))[k]
    return inf if son is None else son


def kisitsiz(m, islem, aile):
    """Bir işleme bütün gün açık ek hat veya görevde ek ekip ver. Kimlik, girdideki kimliklerle çakışmaz."""
    ek = dict(id="Z100", islem=islem, acik=(m["ufuk"],), yetki=(islem,), vardiya=m["ufuk"])
    tablo = "hatlar" if aile == "hat" else "ekipler"
    return {**m, tablo: [*m[tablo], ek]}


def kalan_acik(m, kod, kim, a):
    """a anında açık olan hatların veya görevdeki ekiplerin en uzun kalan süresi."""
    pencereler = [p for x in kim for p in (bul(m, "hatlar", x)["acik"] if kod == "hat_yetmez"
                                           else (bul(m, "ekipler", x)["vardiya"],))]
    return max(y for x, y in pencereler if x <= a < y) - a


def gecikme_nedeni(m, kayit, g):
    """Planlı lokomotif neden yetişmedi? Beklemenin uzunluğuna değil, sonuca etkisine bak."""
    k, son = g["plan"], g["ihtiyac"]
    lok = bul(m, "lokomotifler", k)
    if not lok["goreve"]:
        return dict(tur="kosul", kod="goreve_verilmez", tek_basina=None,
                    metin=f"{k} bu senaryoda göreve verilmiyor.")
    erken = yalniz_bitis(m, k)
    if erken <= son:
        # Rakip olmasa yetişirdi. Yetişmek hâlâ mümkünken başlayan beklemelerden, kalan rotanın en erken
        # bitişini en çok iten seçilir. Görev kaçtıktan sonraki veya vardiyada eriyen bekleme neden değildir.
        etki = []
        for s in bekleme(m, kayit, k):
            for p in s["bekleme"]:
                if p[2] == "dolu" and (once := yalniz_bitis(m, k, s["no"], p[0])) <= son:
                    etki.append((yalniz_bitis(m, k, s["no"], p[1]) - once, -p[0], s, p))
        _, _, s, p = max(etki, key=lambda x: x[:2])
        return dict(tur="sira", kod="dolu", islem=s["islem"], bas=p[0], bit=p[1], tek_basina=erken,
                    metin=f"{m['islemler'][s['islem']]} için {p[1] - p[0]} dk sıra bekledi, "
                          f"önünde {', '.join(p[3])} vardı. Sahada yalnız olsa {saat(erken)} hazırdı.")
    tek_basina = None if erken == inf else erken
    # Bekleme başladığı anda adım başlasaydı yetişilecekse neden olabilir. Böylesi yoksa rota zaten sığmıyordur.
    gruplar = {}
    for s in bekleme(m, cizelge(m, (k,)), k):
        kalan = sum(sure for _, sure in lok["rota"][s["no"]:]) + m["gecis"] * (len(lok["rota"]) - s["no"] - 1)
        for a, b, kod, kim in s["bekleme"]:
            if a + kalan <= son:
                gruplar.setdefault((s["no"], AILE[kod]), (s, []))[1].append((a, min(b, son), kod, kim))
    if not gruplar:
        return dict(tur="kisit", kod="rota_suresi", tek_basina=tek_basina,
                    metin=f"{k} için geliş saati ve rota süresi ihtiyaç saatine sığmıyor.")
    # Kalkınca lokomotifi en erken bitiren engel. Eşitlikte en uzun, sonra en erken bekleme.
    (_, aile), (s, parcalar) = min(gruplar.items(), key=lambda x: (
        yalniz_bitis(kisitsiz(m, x[1][0]["islem"], x[0][1]), k), -sum(p[1] - p[0] for p in x[1][1]), x[1][1][0][0]))
    ad, sure = m["islemler"][s["islem"]], s["sure"]
    kisa = [p for p in parcalar if p[2] in ("hat_yetmez", "vardiya_yetmez")]
    yok = max((p for p in parcalar if p not in kisa), key=lambda p: (p[1] - p[0], -p[0]), default=None)
    # Kaynak oradaysa ama iş sığmadıysa asıl engel kısa kalan süredir. İşe en çok yaklaşan yazılır.
    a, b, kod, kim = max(kisa, key=lambda p: (kalan_acik(m, p[2], p[3], p[0]), -p[0])) if kisa else yok
    if kod == "hat_kapali":
        metin = f"{ad} hattı {saat(a)}–{saat(b)} arasında kapalı."
        if b == g["ihtiyac"]:
            metin = f"{ad} hattı kapalı. {k} ihtiyaç saatine kadar işe başlayamadı."
    elif kod == "hat_yetmez":
        metin = f"{ad} hattının açık kaldığı süre {sure} dk işe yetmiyor."
    elif kod == "yetki_yok":
        metin = f"{ad} yetkisi olan ekip yok."
    elif kod == "vardiya_disi":
        metin = f"{ad} hattı açık ama yetkili ekip {', '.join(kim)} {saat(a)}–{saat(b)} arasında vardiyada değil."
    else:
        kalan = kalan_acik(m, kod, kim, a)
        metin = (f"{ad} {sure} dk sürüyor, yetkili ekip {', '.join(kim)} için {kalan} dk vardiya kaldı. "
                 f"{sure - kalan} dk eksik.")
    if kisa and yok:
        metin += (f" Hat {saat(yok[0])}–{saat(yok[1])} arasında kapalı." if aile == "hat" else
                  f" {', '.join(yok[3])} {saat(yok[0])}–{saat(yok[1])} arasında vardiyada değil.")
    return dict(tur="kisit", kod=kod, islem=s["islem"], bas=a, bit=b, tek_basina=tek_basina, metin=metin)


# --- Tek senaryo -----------------------------------------------------------

def kos(m):
    """Çizelge, tahsis, neden, kaynak kullanımı ve sıralı olay kaydı."""
    sira = oncelik(m)
    kayit = cizelge(m, sira)
    hazir = hazirlar(m, kayit)
    atama = tahsis(m, hazir)
    adimlar = [s for x in m["lokomotifler"] for s in bekleme(m, kayit, x["id"])]
    gorevler = []
    for g in m["gorevler"]:
        k, p = atama.get(g["id"]), g["plan"]
        durum = "acik" if k is None else "plan" if k == p else "yedek"
        satir = dict(id=g["id"], durum=durum, lok=k, plan=p, ihtiyac=g["ihtiyac"],
                     hazir=hazir[k] if k else None, plan_hazir=hazir[p],
                     pay=g["ihtiyac"] - hazir[k] if k else None, neden=None, adaylar=[])
        if durum == "plan":
            satir["metin"] = f"Planlanan {p} zamanında. Hazır olma {saat(hazir[p])}, pay {satir['pay']} dk."
        else:
            satir["neden"] = gecikme_nedeni(m, kayit, g)
            satir["adaylar"] = aday_listesi(m, hazir, atama, g)
            satir["metin"] = satir["neden"]["metin"] + (
                f" Yedek {k} hazır ve boş olduğu için görev zamanında. Pay {satir['pay']} dk."
                if k else " Uygun ve boş yedek de yok.")
        gorevler.append(satir)
    dolu = {}
    for _, a, b, hat, ekip in kayit.values():
        for x in (hat, ekip):
            dolu[x] = dolu.get(x, 0) + b - a
    kaynaklar = []
    for tablo, tur in (("hatlar", "hat"), ("ekipler", "ekip")):
        for x in m[tablo]:
            pencere = x["acik"] if tur == "hat" else (x["vardiya"],)
            kaynaklar.append(dict(id=x["id"], ad=x["ad"], tur=tur,
                                  islem=[x["islem"]] if tur == "hat" else list(x["yetki"]),
                                  pencere=[list(p) for p in pencere], dolu=dolu.get(x["id"], 0),
                                  sunulan=sum(b - a for a, b in pencere)))
    return dict(sira=list(sira), adimlar=adimlar, hazir=hazir, gorevler=gorevler,
                kaynaklar=kaynaklar, olaylar=olaylar(m, kayit, sira, gorevler))


def olaylar(m, kayit, sira, gorevler):
    """[dakika, tür, kimlik, işlem, hat, ekip] satırları. Tür sırası aynı dakika kuralıdır."""
    basi, sonu = m["ufuk"]
    liste = []
    for h in m["hatlar"]:
        for a, b in h["acik"]:
            liste += [(a, 0, "hat_acildi", h["id"]), (b, 0, "hat_kapandi", h["id"])]
        if not h["acik"]:
            liste.append((basi, 0, "hat_kapandi", h["id"]))
    for e in m["ekipler"]:
        liste += [(e["vardiya"][0], 0, "vardiya_basladi", e["id"]), (e["vardiya"][1], 0, "vardiya_bitti", e["id"])]
    for x in m["lokomotifler"]:
        liste.append((x["gelis"], 2, "geldi", x["id"]))
    for (k, no), (_, a, b, hat, ekip) in kayit.items():
        islem = bul(m, "lokomotifler", k)["rota"][no][0]
        liste += [(a, 3, "basladi", k, islem, hat, ekip), (b, 1, "bitti", k, islem, hat, ekip)]
    for g in gorevler:
        liste.append((g["ihtiyac"], 4, "gorev_" + g["durum"], g["id"], g["lok"]))
    konum = {k: i for i, k in enumerate(sira)}
    liste.sort(key=lambda x: (x[0], x[1], konum.get(x[3], 0), x[3][0], sirali(x[3]), x[2]))
    return [[x[0], *x[2:]] for x in liste]


# --- Bağımsız kısıt denetimi -----------------------------------------------

def denetle(m, sonuc):
    """Çizelgeleyicinin kararlarını kullanmadan yalnız kısıtları sına. İhlal kodları döner."""
    ihlal = set()
    loklar = {x["id"]: x for x in m["lokomotifler"]}
    hatlar = {x["id"]: x for x in m["hatlar"]}
    ekipler = {x["id"]: x for x in m["ekipler"]}
    kullanim, bitis = {}, {k: x["gelis"] for k, x in loklar.items()}
    tamam = {k: 0 for k in loklar}
    beklenen = [(k, i, *adim) for k, x in loklar.items() for i, adim in enumerate(x["rota"])]
    if [(s["lok"], s["no"], s["islem"], s["sure"]) for s in sonuc["adimlar"]] != beklenen:
        ihlal.add("rota")
    for s in sonuc["adimlar"]:
        if s["bas"] is None:
            continue
        a, b, k = s["bas"], s["bit"], s["lok"]
        hat, ekip = hatlar.get(s["hat"]), ekipler.get(s["ekip"])
        if b - a != s["sure"]:
            ihlal.add("sure")
        if tamam[k] != s["no"] or a < bitis[k] + (m["gecis"] if s["no"] else 0):
            ihlal.add("sira")
        tamam[k], bitis[k] = s["no"] + 1, b
        if not hat or hat["islem"] != s["islem"]:
            ihlal.add("hat_islem")
        elif not any(x <= a and b <= y for x, y in hat["acik"]):
            ihlal.add("hat_kapali")
        if not ekip or s["islem"] not in ekip["yetki"]:
            ihlal.add("yetki")
        elif a < ekip["vardiya"][0] or b > ekip["vardiya"][1]:
            ihlal.add("vardiya")
        for x in (s["hat"], s["ekip"]):
            kullanim.setdefault(x, []).append((a, b))
    for araliklar in kullanim.values():
        araliklar.sort()
        if any(x[1] > y[0] for x, y in zip(araliklar, araliklar[1:])):
            ihlal.add("cakisma")
    for k, x in loklar.items():
        gercek = bitis[k] if tamam[k] == len(x["rota"]) else None
        if sonuc["hazir"][k] != gercek:
            ihlal.add("hazir")
    gorevler = {g["id"]: g for g in m["gorevler"]}
    if [g["id"] for g in sonuc["gorevler"]] != list(gorevler):
        ihlal.add("gorev")
    verilen = [(gorevler[g["id"]], g["lok"]) for g in sonuc["gorevler"] if g["lok"] and g["id"] in gorevler]
    for g, k in verilen:
        lok = loklar[k]
        if not lok["goreve"] or not set(g["gerek"]) <= set(lok["ozellik"]):
            ihlal.add("uygunluk")
        if tamam[k] != len(lok["rota"]) or bitis[k] > g["ihtiyac"]:
            ihlal.add("gec")
    for i, (g, k) in enumerate(verilen):
        for d, n in verilen[i + 1:]:
            if k == n and g["ihtiyac"] < d["donus"] and d["ihtiyac"] < g["donus"]:
                ihlal.add("cifte_tahsis")
    return sorted(ihlal)


# --- Deney -----------------------------------------------------------------

class Bellek:
    """Aynı hat, ekip ve sıra için çizelgeyi bir kez hesapla."""

    def __init__(self):
        self.kayit = {}

    @staticmethod
    def kaynak(m):
        return (tuple((h["id"], h["acik"]) for h in m["hatlar"]),
                tuple((e["id"], e["yetki"], e["vardiya"]) for e in m["ekipler"]))

    def ozet(self, m, sira):
        """Aksayan görevler ve yedekle karşılanan [görev, lokomotif] çiftleri."""
        no = self.kaynak(m), sira
        if no not in self.kayit:
            self.kayit[no] = hazirlar(m, cizelge(m, sira))
        atama = tahsis(m, self.kayit[no])
        return ([g["id"] for g in m["gorevler"] if g["id"] not in atama],
                [[g["id"], atama[g["id"]]] for g in m["gorevler"] if atama.get(g["id"], g["plan"]) != g["plan"]])


def sira_taramasi(m, bellek):
    """Bütün öncelik sıraları. Sevk ve tahsis kuralı sabit, yalnız sıra değişir.

    one_al, seçili sıranın başına tek başına alınınca en az aksamaya ulaşan lokomotiflerdir.
    """
    temel, simdi = oncelik({**m, "one": ()}), oncelik(m)
    if len(temel) > SIRA_SINIRI:
        return dict(denenen=0, en_az=None, en_cok=None, one_al=[], ornek=None)
    sonuc = {s: bellek.ozet(m, s)[0] for s in permutations(temel)}
    en_az = min(map(len, sonuc.values()))
    tek = [k for k in simdi if len(sonuc[(k, *(x for x in simdi if x != k))]) == en_az]
    return dict(denenen=len(sonuc), en_az=en_az, en_cok=max(map(len, sonuc.values())), one_al=tek,
                ornek=list(next(s for s, v in sonuc.items() if len(v) == en_az)))


def kaydirma(m, temel, tarama, bellek):
    """Taranan ekibin plandaki vardiyasını dakika dakika kaydır, aynı sonuçları birleştir."""
    bas, son = bul(temel, "ekipler", tarama["ekip"])["vardiya"]
    simdi = bul(m, "ekipler", tarama["ekip"])["vardiya"]
    sira, parcalar = oncelik(m), []
    for x in range(tarama["alt"], tarama["ust"] + 1):
        acik, yedek = bellek.ozet(degistir(m, "ekipler", tarama["ekip"], vardiya=(bas + x, son + x)), sira)
        if parcalar and (parcalar[-1]["aksayan"], parcalar[-1]["yedek"]) == (acik, yedek):
            parcalar[-1]["ust"] = x
        else:
            parcalar.append(dict(alt=x, ust=x, aksayan=acik, yedek=yedek))
    ayni = simdi[0] - bas == simdi[1] - son and tarama["alt"] <= simdi[0] - bas <= tarama["ust"]
    return dict(simdi=simdi[0] - bas if ayni else None, parcalar=parcalar)


def karsilastir(eksenler, sonuclar):
    """Her koşulda önce aksayan görev sayısı, sonra değişiklik sayısı en az olan müdahaleler.

    Bir seçenek birden çok değişiklik taşıyorsa her biri ayrı sayılır.
    """
    kosul = [i for i, e in enumerate(eksenler) if e["rol"] == "kosul"]
    gruplar = {}
    for secim in product(*(range(len(e["secenekler"])) for e in eksenler)):
        gruplar.setdefault(tuple(secim[i] for i in kosul), []).append(secim)
    cikti = []
    for grup in gruplar.values():
        def olcu(secim):
            return (len(sonuclar[anahtar(secim)]["aksayan"]),
                    sum(len(e["secenekler"][v]["degisim"]) for e, v in zip(eksenler, secim) if e["rol"] == "mudahale"))
        en_iyi = min(map(olcu, grup))
        secilen = [s for s in grup if olcu(s) == en_iyi]
        cikti.append(dict(kosul=anahtar(grup[0]), denenen=len(grup), mudahalesiz=olcu(grup[0])[0],
                          en_az=en_iyi[0], degisiklik=en_iyi[1],
                          secenekler=[dict(kod=anahtar(s), yeni_ekip=any(
                              d["tur"] == "ekip_ekle" for e, v in zip(eksenler, s)
                              for d in e["secenekler"][v]["degisim"])) for s in secilen]))
    return cikti


def anahtar(secim):
    return "-".join(map(str, secim))


def deney(veri):
    """Bütün senaryoları aynı temel girdiden üret. Kısıt ihlalinde kayıt üretme."""
    temel, eksenler, tarama = model(veri)
    bellek, sonuclar, taban, onbellek = Bellek(), {}, None, {}
    for secim in product(*(range(len(e["secenekler"])) for e in eksenler)):
        degisim = [d for e, v in zip(eksenler, secim) for d in e["secenekler"][v]["degisim"]]
        m = uygula(temel, degisim)
        r = kos(m)
        gerekli(not denetle(m, r), "Çizelge kısıt denetiminden geçmedi.")
        yerler = [(s["bas"], s["bit"]) for s in r["adimlar"]]
        taban = taban or yerler
        r["islemler"] = {k: dict(toplam=0, biten=0, ayni=0) for k in temel["islemler"]}
        for s, once, simdi in zip(r["adimlar"], taban, yerler, strict=True):
            sayac = r["islemler"][s["islem"]]
            sayac["toplam"] += 1
            sayac["biten"] += s["bas"] is not None
            sayac["ayni"] += s["bas"] is not None and once == simdi
        for durum, ad in (("acik", "aksayan"), ("yedek", "yedekle"), ("plan", "planla")):
            r[ad] = [g["id"] for g in r["gorevler"] if g["durum"] == durum]
        no = bellek.kaynak(m), tuple(x["goreve"] for x in m["lokomotifler"]), oncelik(m)
        if no not in onbellek:
            onbellek[no] = sira_taramasi(m, bellek)
        r["sira_denemesi"] = s = onbellek[no]
        r["alt_sinir"] = alt_sinir(m)
        r["serbest_tahsis"] = len(m["gorevler"]) - len(tahsis(m, r["hazir"], koru=False))
        gorulen = [len(r["aksayan"])] + ([s["en_az"]] if s["denenen"] else [])
        gerekli(r["alt_sinir"] <= min(gorulen), "Alt sınır sonuçla çelişiyor.")
        r["kaydirma"] = kaydirma(m, temel, tarama, bellek)
        sonuclar[anahtar(secim)] = r
    return dict(temel=anahtar([0] * len(eksenler)), sonuclar=sonuclar,
                karsilastirma=karsilastir(eksenler, sonuclar), kurallar=list(KURALLAR))

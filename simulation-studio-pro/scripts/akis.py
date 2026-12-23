"""Döner köprü, manevra, ambar, kritik parça ve serbest bırakma aynı saatte. Küçük, sentetik ve belirli ayrık olay modeli.

Zaman, gün başından dakikadır. Aralıklarda başlangıç dahil, bitiş hariçtir. Aynı dakikada sıra: pencereler, biten işler ve
boşalan yerler, gelen lokomotif ve ikmal, öncelik sırasıyla başlayan işler, en son görev ataması. Hazırlığı 0 olan görevde araç
atandığı dakikada kalkar: yeri boşalır, sıradaki hazır araç girer, kalan görevler yeniden bakılır. Yeni yer açılmayınca dakika biter.
Olay listesinin sırası bu sıradır.
Sevk yalnız o ana kadar olanı ve yayımlanmış görev planını bilir. Test sonucu, geliş ve ikmal gerçekleşince öğrenilir.
"""
from functools import lru_cache
from heapq import heappop, heappush
from itertools import count, product

from horizon import gerekli
from rota import (alanlar, aralik, bul, dakika, dizi, kes, kesisir, kimlik, kimlikler, oncelik, saat, secili, sigar,
                  sozluk, tam, yazi)

SURUM = "saha-akis-1.1"
GOMULU = {"test": "Son test", "serbest": "Serbest bırakma"}  # Motor her rotanın sonuna ekler. Girdi veya düzen bunları çıkaramaz.
ISTEK = ("hatta", "geliste", "once_parca")
TABLOLAR = ("kopruler", "manevra_ekipleri", "manevra_araclari", "hatlar", "ekipler", "gorevliler")
AZAMI = dict(kopruler=2, manevra_ekipleri=3, manevra_araclari=3, hatlar=8, ekipler=10, gorevliler=3, parcalar=6,
             lokomotifler=8, gorevler=8, kosullar=8, duzenler=12, ozellikler=8, islemler=4, pencere=4, ikmal=6, isler=5, es_gorev=4)
KOSUL_TURU = {"kapat", "gelis", "test", "sure", "stok", "ikmal", "hiz"}
DUZEN_TURU = {"pencere", "ekle", "yetki", "hat_islem", "stok", "ikmal", "istek", "one_al", "hiz"}
OGE = dict(giris="yer", cikis="yer", hat="hat", kopru="kopru", manevra_ekip="manevra", manevra_arac="manevra", ambar="ambar",
           parca="parca", ekip="ekip", test="test", serbest="test")
KURALLAR = [
    "Hareket bölünmez: manevra aracı ve ekibi park hattından köprüyle gelir, lokomotifi bağlar, köprüden geçirir, bırakır ve park hattına döner. Köprü, araç ve ekip bu sürenin tamamında tutulur.",
    "Köprü her harekete önceki hareketin bıraktığı açıdan başlar ve kısa yönden döner.",
    "Lokomotif her an tek bir yerdedir. Yeni yeri boş değilse eski yerinde kalır ve orayı doldurur. Giriş hatları doluysa saha dışında bekler. Giriş ve hazır hatlarında her yer ayrı koldur, öndeki araç arkadakini kapatmaz.",
    "İş bölünmez. Hat açık, yetkili ekip görevde ve boş, parça hatta değilse iş başlamaz. Bütün süre pencereye sığmalıdır. Kapalı hatta araç gönderilmez: hat, manevranın başından işin sonuna kadar açık olmalıdır.",
    "Ekip başka hatta geçerken yürüme süresi harcar. Ambar görevlisi teslimden sonra ambara döner.",
    "Parça önce ayrılır, sonra toplanır, hatta teslim edilir ve iş başlarken tüketilir. Ayrılan parça geri alınmaz. İkmal, görevli kabul edince rafa girer.",
    "Son test ve serbest bırakma her rotanın sonundadır, kaldırılamaz. Test kalırsa yeniden iş ve yeni test gerekir. Test hakkı biten lokomotif bloke olur ve hattı doldurur.",
    "Hazır olma, serbest bırakılmış lokomotifin çıkış manevrasıyla hazır hatlarına bırakıldığı andır.",
    "Sıra: önce öne alınanlar, sonra planlı görevi erken olanlar. Boş ve uygun kaynak varken iş bekletilmez, sonraki iş için kaynak ayrılmaz.",
    "Görev ihtiyaç anında atanır. Önce o anda en çok görev karşılanır, sonra bilinen sonraki görevler için uygun lokomotif elde tutulur, sonra plan korunur.",
    "Hazırlığı 0 olan görevde araç ihtiyaç dakikasında kalkar. Boşalan yere aynı dakikada sıradaki hazır araç girer ve kalan görevler ona da açılır. Görev, yeni yer açılmayınca aksamış sayılır.",
    "Görevden dönen araç hazır hattında yer yoksa saha dışında bekler ve göreve verilemez. Bu bekleme, hazır olana kadar beklemeden ayrı yazılır.",
    "Hazır olma ihtiyaç anına eşitse görev zamanındadır. Bir dakika geç kalırsa ve uygun yedek yoksa aksar.",
]


# --- Girdi -----------------------------------------------------------------

def pencereler(v, ufuk):
    sonuc = tuple(aralik(p, ufuk) for p in dizi(v, 1, AZAMI["pencere"]))
    gerekli(all(a[1] < b[0] for a, b in zip(sonuc, sonuc[1:])), "Pencereler sıralı ve ayrık olmalı.")
    return sonuc


def aci(v):
    return tam(v, 0, 359, "Açı")


def kaynak_oku(tablo, v, ufuk, islemler):
    """Tek kaynak kaydı. İç modelde her kaynağın penceresi 'acik' alanındadır."""
    ortak = lambda ek="": alanlar(v, "id ad acik " + ek) and dict(id=kimlik(v["id"]), ad=yazi(v["ad"]), acik=pencereler(v["acik"], ufuk))
    if tablo == "kopruler":
        return dict(ortak("aci derece_dk gecis"), aci=aci(v["aci"]), derece_dk=tam(v["derece_dk"], 1, 360, "Dönüş hızı"),
                    gecis=tam(v["gecis"], 1, 60, "Köprü geçişi"))
    if tablo == "manevra_araclari":
        return dict(ortak("aci baglama"), aci=aci(v["aci"]), baglama=tam(v["baglama"], 1, 60, "Bağlama"))
    if tablo == "hatlar":
        return dict(ortak("aci islem"), aci=aci(v["aci"]), islem=secili(v["islem"], {**islemler, "test": ""}))
    if tablo == "ekipler":
        return dict(ortak("yetki"), yetki=secili(v["yetki"], {**islemler, **GOMULU}))
    return ortak()


def adim_oku(v, islemler, parcalar):
    dizi(v, 2, 4)
    gerekli(len(v) != 3 and type(v[0]) is str and v[0] in islemler, "İş [işlem, süre] veya [işlem, süre, parça, adet] olmalı.")
    if len(v) == 4:
        gerekli(type(v[2]) is str and v[2] in parcalar, "İşin parçası tanımsız.")
    return dict(islem=v[0], sure=tam(v[1], 1, 720, "Süre"), parca=v[2] if len(v) == 4 else None,
                adet=tam(v[3], 1, 20, "Parça adedi") if len(v) == 4 else 0)


def ikmal_oku(v, ufuk):
    satirlar = []
    for s in dizi(v, 0, AZAMI["ikmal"]):
        dizi(s, 2, 2)
        t = dakika(s[0])
        gerekli(ufuk[0] <= t < ufuk[1], "İkmal ufkun dışında.")
        satirlar.append((t, tam(s[1], 1, 99, "İkmal adedi")))
    gerekli(all(a[0] < b[0] for a, b in zip(satirlar, satirlar[1:])), "İkmal saatleri artmalı.")
    return tuple(satirlar)


def testler_oku(v, azami):
    dizi(v, 1, azami)
    gerekli(all(x in ("gecti", "kaldi") for x in v if type(x) is str) and all(type(x) is str for x in v), "Test sonucu gecti veya kaldi olmalı.")
    gerekli("gecti" not in v[:-1] and (v[-1] == "gecti" or len(v) == azami), "Kalan testten sonra yeni test sonucu veya son hak yazılmalı.")
    return tuple(v)


def lok_oku(v, m):
    alanlar(v, "id ad ozellik gelis isler test yeniden")
    x = dict(id=kimlik(v["id"]), ad=yazi(v["ad"]), ozellik=secili(v["ozellik"], m["ozellikler"], True))
    parcalar = {p["id"] for p in m["parcalar"]}
    if v["gelis"] == "hazir":
        gerekli(v["isler"] == [] and v["test"] == [] and v["yeniden"] is None, "Hazır bekleyen lokomotife iş veya test yazılmaz.")
        return dict(x, gelis=None, isler=(), test=(), yeniden=None)
    gelis = dakika(v["gelis"])
    gerekli(m["ufuk"][0] <= gelis < m["ufuk"][1], "Geliş ufkun dışında.")
    isler = tuple(adim_oku(a, m["islemler"], parcalar) for a in dizi(v["isler"], 0, AZAMI["isler"]))
    yeniden = None if v["yeniden"] is None else adim_oku(v["yeniden"], m["islemler"], parcalar)
    test = testler_oku(v["test"], m["azami_test"])
    gerekli(yeniden or "kaldi" not in test, "Test kalabiliyorsa yeniden iş yazılmalı.")
    return dict(x, gelis=gelis, isler=isler, test=test, yeniden=yeniden)


def model(veri):
    """Ham JSON sözleşmesini doğrula ve dakika cinsinden iç modele çevir. Döner: model, koşullar, düzenler, tarama."""
    alanlar(veri, "sema kaynak birim ufuk ozellikler islemler saha ambar kopruler manevra_ekipleri manevra_araclari hatlar ekipler "
                  "parcalar lokomotifler gorevler kosullar duzenler tarama")
    gerekli((veri["sema"], veri["kaynak"], veri["birim"]) == ("saha-akis-1", "sentetik", "dk"),
            "Yalnız sentetik saha-akis-1 girdisi ve dakika birimi kabul edilir.")
    ufuk = aralik(veri["ufuk"], (0, 1440))
    islemler, ozellikler = sozluk(veri["islemler"], AZAMI["islemler"]), sozluk(veri["ozellikler"], AZAMI["ozellikler"])
    gerekli(not set(islemler) & set(GOMULU), "test ve serbest kodları motora aittir.")
    s = alanlar(veri["saha"], "giris cikis ekip_gecis azami_test test_sure serbest_sure")
    a = alanlar(veri["ambar"], "gorevliler toplama teslim kabul istek")
    gerekli(type(a["istek"]) is str and a["istek"] in ISTEK, "Parça isteği hatta, geliste veya once_parca olmalı.")
    m = dict(ufuk=ufuk, islemler=islemler, ozellikler=ozellikler, istek=a["istek"], one=(),
             ekip_gecis=tam(s["ekip_gecis"], 0, 60, "Yürüme"), azami_test=tam(s["azami_test"], 1, 4, "Test hakkı"),
             test_sure=tam(s["test_sure"], 1, 480, "Test süresi"), serbest_sure=tam(s["serbest_sure"], 1, 240, "Serbest bırakma süresi"),
             toplama=tam(a["toplama"], 1, 240, "Toplama"), teslim=tam(a["teslim"], 1, 120, "Teslim"), kabul=tam(a["kabul"], 1, 240, "Kabul"))
    for ad in ("giris", "cikis"):
        y = alanlar(s[ad], "ad aci yer")
        m[ad] = dict(ad=yazi(y["ad"]), aci=aci(y["aci"]), yer=tam(y["yer"], 1, 8, "Yer"))
    for tablo in TABLOLAR:
        ham = a["gorevliler"] if tablo == "gorevliler" else veri[tablo]
        m[tablo] = kimlikler([kaynak_oku(tablo, v, ufuk, islemler) for v in dizi(ham, 1, AZAMI[tablo])])
    parcalar = []
    for p in dizi(veri["parcalar"], 1, AZAMI["parcalar"]):
        alanlar(p, "id ad stok ikmal")
        parcalar.append(dict(id=kimlik(p["id"]), ad=yazi(p["ad"]), stok=tam(p["stok"], 0, 99, "Stok"), ikmal=ikmal_oku(p["ikmal"], ufuk)))
    m["parcalar"] = kimlikler(parcalar)
    m["lokomotifler"] = kimlikler([lok_oku(v, m) for v in dizi(veri["lokomotifler"], 1, AZAMI["lokomotifler"])])
    gerekli(sum(x["gelis"] is None for x in m["lokomotifler"]) <= m["cikis"]["yer"], "Hazır bekleyenler hazır hatlarına sığmıyor.")
    loklar, gorevler = {x["id"]: x for x in m["lokomotifler"]}, []
    for g in dizi(veri["gorevler"], 1, AZAMI["gorevler"]):
        alanlar(g, "id ad kalkis donus hazirlik gerek plan")
        kalkis, donus = aralik([g["kalkis"], g["donus"]], ufuk)
        ihtiyac = kalkis - tam(g["hazirlik"], 0, 240, "Hazırlık")
        gerekli(ihtiyac >= ufuk[0], "Hazırlık ufuktan önce başlıyor.")
        gerek = secili(g["gerek"], ozellikler, True)
        gerekli(type(g["plan"]) is str and g["plan"] in loklar, "Planlı lokomotif tanımsız.")
        gerekli(set(gerek) <= set(loklar[g["plan"]]["ozellik"]), "Planlı lokomotif göreve uygun değil.")
        gorevler.append(dict(id=kimlik(g["id"]), ad=yazi(g["ad"]), kalkis=kalkis, donus=donus, ihtiyac=ihtiyac, gerek=gerek, plan=g["plan"]))
    m["gorevler"] = sorted(kimlikler(gorevler), key=lambda g: g["ihtiyac"])
    for i, g in enumerate(m["gorevler"]):
        gerekli(not any(g["plan"] == d["plan"] and kesisir(g, d) for d in m["gorevler"][i + 1:]), "Planda çifte tahsis var.")
    anlar = [g["ihtiyac"] for g in m["gorevler"]]
    gerekli(all(anlar.count(t) <= AZAMI["es_gorev"] for t in anlar), "Aynı ihtiyaç anında en çok 4 görev sınanır.")
    denetle_model(m)
    kosullar = secenekler(veri["kosullar"], AZAMI["kosullar"], KOSUL_TURU)
    duzenler = secenekler(veri["duzenler"], AZAMI["duzenler"], DUZEN_TURU)
    t = alanlar(veri["tarama"], "lokomotif ust")
    gerekli(t["lokomotif"] in loklar and loklar[t["lokomotif"]]["gelis"] is not None, "Taranan lokomotif sahaya gelmiyor.")
    tam(t["ust"], 1, 240, "Tarama sınırı")
    gerekli(loklar[t["lokomotif"]]["gelis"] + t["ust"] < ufuk[1], "Tarama ufku aşıyor.")
    for k in kosullar:  # Her birleşim koşmadan önce denetlenir.
        for d in duzenler:
            uygula(m, (*d["degisim"], *k["degisim"]))
    return m, kosullar, duzenler, dict(t)


def denetle_model(m):
    """Kimlik, açı ve hat bütünlüğü. Düzen kaynak eklediğinde yeniden çağrılır."""
    tekil = [x["id"] for ad in (*TABLOLAR, "parcalar", "lokomotifler", "gorevler") for x in m[ad]]
    gerekli(len(set(tekil)) == len(tekil), "Kimlik türler arasında da tek olmalı.")
    acilar = sorted([m["giris"]["aci"], m["cikis"]["aci"], *(x["aci"] for x in (*m["hatlar"], *m["manevra_araclari"]))])
    gerekli(all(b - a >= 10 for a, b in zip(acilar, [*acilar[1:], acilar[0] + 360])), "Köprüye açılan hatlar arasında en az 10 derece olmalı.")
    gereken = {a["islem"] for x in m["lokomotifler"] for a in (*x["isler"], *([x["yeniden"]] if x["yeniden"] else []))} | {"test"}
    gerekli(gereken <= {i for h in m["hatlar"] for i in h["islem"]}, "Rotadaki işi yapabilen hat yok.")


def secenekler(v, sinir, turler):
    liste = []
    for s in dizi(v, 1, sinir):
        alanlar(s, "id ad degisim")
        gerekli(type(s["id"]) is str and s["id"].isascii() and s["id"].replace("_", "").isalnum() and len(s["id"]) <= 20, "Seçenek kodu geçersiz.")
        for d in dizi(s["degisim"], 0, 6):
            gerekli(type(d) is dict and type(d.get("tur")) is str and d["tur"] in turler, "Bu değişiklik türü burada kullanılamaz.")
        liste.append(dict(id=s["id"], ad=yazi(s["ad"]), degisim=s["degisim"]))
    gerekli(not liste[0]["degisim"] and all(s["degisim"] for s in liste[1:]), "İlk seçenek değişiklik içermez, diğerleri içerir.")
    gerekli(len({s["id"] for s in liste}) == len(liste), "Yinelenen seçenek.")
    return liste


# --- Düzen ve koşul ---------------------------------------------------------

def kaynak_tablosu(m, kim):
    return next((ad for ad in TABLOLAR if type(kim) is str and bul(m, ad, kim)), None)


def degistir(m, tablo, kim, **yeni):
    gerekli(tablo and type(kim) is str and bul(m, tablo, kim), "Değişikliğin hedefi tanımsız.")
    return {**m, tablo: [{**x, **yeni} if x["id"] == kim else x for x in m[tablo]]}


def uygula(m, degisimler):
    """Aynı temel modelin değiştirilmiş kopyası. Önce düzen, sonra dış koşul uygulanır, düzen koşulu silemez."""
    for d in degisimler:
        tur = d["tur"]
        if tur == "kapat":
            alanlar(d, "tur kaynak bas son")
            a, b = aralik([d["bas"], d["son"]], m["ufuk"])
            tablo = kaynak_tablosu(m, d["kaynak"])
            m = degistir(m, tablo, d["kaynak"], acik=kes(bul(m, tablo, d["kaynak"])["acik"] if tablo else (), a, b))
        elif tur == "pencere":
            alanlar(d, "tur kaynak acik")
            m = degistir(m, kaynak_tablosu(m, d["kaynak"]), d["kaynak"], acik=pencereler(d["acik"], m["ufuk"]))
        elif tur == "ekle":
            alanlar(d, "tur tablo kayit")
            gerekli(type(d["tablo"]) is str and d["tablo"] in TABLOLAR and len(m[d["tablo"]]) < AZAMI[d["tablo"]], "Kaynak türü tanımsız veya sınır dolu.")
            m = {**m, d["tablo"]: kimlikler([*m[d["tablo"]], kaynak_oku(d["tablo"], d["kayit"], m["ufuk"], m["islemler"])])}
            denetle_model(m)
        elif tur in ("yetki", "hat_islem"):
            tablo, kim, alan = ("ekipler", "ekip", "yetki") if tur == "yetki" else ("hatlar", "hat", "islem")
            alanlar(d, f"tur {kim} islem")
            hedef, izinli = bul(m, tablo, d[kim]), {*m["islemler"], *(GOMULU if tur == "yetki" else ("test",))}
            gerekli(hedef and type(d["islem"]) is str and d["islem"] in izinli and d["islem"] not in hedef[alan], "Yetki veya hat işi değişikliği geçersiz.")
            m = degistir(m, tablo, d[kim], **{alan: tuple(sorted((*hedef[alan], d["islem"])))})
        elif tur == "stok":
            alanlar(d, "tur parca fark")
            hedef = bul(m, "parcalar", d["parca"])
            gerekli(hedef and tam(d["fark"], -99, 99, "Stok farkı") and 0 <= hedef["stok"] + d["fark"] <= 99, "Stok 0–99 dışına çıkamaz.")
            m = degistir(m, "parcalar", d["parca"], stok=hedef["stok"] + d["fark"])
        elif tur == "ikmal":
            alanlar(d, "tur parca ikmal")
            m = degistir(m, "parcalar", d["parca"], ikmal=ikmal_oku(d["ikmal"], m["ufuk"]))
        elif tur == "hiz":
            alanlar(d, "tur kopru derece_dk")
            m = degistir(m, "kopruler", d["kopru"], derece_dk=tam(d["derece_dk"], 1, 360, "Dönüş hızı"))
        elif tur == "istek":
            alanlar(d, "tur deger")
            gerekli(type(d["deger"]) is str and d["deger"] in ISTEK and d["deger"] != m["istek"], "Parça isteği değişikliği geçersiz.")
            m = {**m, "istek": d["deger"]}
        elif tur == "one_al":
            alanlar(d, "tur lokomotif")
            gerekli(type(d["lokomotif"]) is str and bul(m, "lokomotifler", d["lokomotif"]), "Öne alınan lokomotif tanımsız.")
            m = {**m, "one": (d["lokomotif"], *(x for x in m["one"] if x != d["lokomotif"]))}
        else:
            hedef = bul(m, "lokomotifler", d.get("lokomotif"))
            gerekli(hedef and hedef["gelis"] is not None, "Koşulun lokomotifi sahaya gelmiyor.")
            if tur == "gelis":
                alanlar(d, "tur lokomotif saat")
                t = dakika(d["saat"])
                gerekli(m["ufuk"][0] <= t < m["ufuk"][1], "Geliş ufkun dışında.")
                yeni = dict(gelis=t)
            elif tur == "test":
                alanlar(d, "tur lokomotif sonuclar")
                yeni = dict(test=testler_oku(d["sonuclar"], m["azami_test"]))
                gerekli(hedef["yeniden"] or "kaldi" not in yeni["test"], "Test kalabiliyorsa yeniden iş yazılmalı.")
            else:
                alanlar(d, "tur lokomotif no sure")
                no = tam(d["no"], 1, max(1, len(hedef["isler"])), "İş sırası") - 1
                gerekli(no < len(hedef["isler"]), "Koşulun işi tanımsız.")
                yeni = dict(isler=tuple({**a, "sure": tam(d["sure"], 1, 720, "Süre")} if i == no else a for i, a in enumerate(hedef["isler"])))
            m = degistir(m, "lokomotifler", d["lokomotif"], **yeni)
    return m


# --- Ayrık olay motoru -------------------------------------------------------

@lru_cache(maxsize=4096)
def fazlar(kopru_aci, park, nereden, nereye, hiz, gecis, baglama):
    """Hareketin yedi sınırı, başlangıçtan dakika: hizalama, boş geçiş, bağlama, yüklü geçiş, çözme, park hattına dönüş."""
    don = lambda a, b: -(-min((a - b) % 360, (b - a) % 360) // hiz)
    b = [0]
    for sure in (don(kopru_aci, park), gecis + don(park, nereden), baglama, gecis + don(nereden, nereye), baglama, gecis + don(nereye, park)):
        b.append(b[-1] + sure)
    return tuple(b)


class Kosu:
    """Tek senaryo. Bütün kaynaklar aynı saatte ve aynı kayıtta tutulur."""

    def __init__(self, m):
        self.m, self.bitis = m, m["ufuk"][1]
        self.lok = {x["id"]: x for x in m["lokomotifler"]}
        self.hat = {x["id"]: x for x in m["hatlar"]}
        self.sira = oncelik(m)
        self.aci = {k["id"]: k["aci"] for k in m["kopruler"]}
        self.dolu = {x["id"]: (0, None) for t in TABLOLAR for x in m[t]}  # kaynak: (boşalma anı, son iş verilen lokomotif)
        self.ekip_yer = dict.fromkeys((e["id"] for e in m["ekipler"]))
        self.yer = {"giris": {}, "cikis": {}, **{h: {} for h in self.hat}}  # yer: {lokomotif: sıra no}
        self.stok = {p["id"]: dict(serbest=p["stok"], ayrilan=0, hatta=0, tuketilen=0) for p in m["parcalar"]}
        self.d, self.istek, self.kapida = {}, {}, []
        self.hareket, self.is_, self.ambar_is, self.defter, self.olay, self.atama = [], [], [], [], [], {}
        self.bekleme = {k: [] for k in self.lok}
        self.yerler = {k: [] for k in self.lok}
        self.kuyruk, self.no = [], count()
        bas = m["ufuk"][0]
        for t in TABLOLAR:
            for x in m[t]:
                for a, b in x["acik"]:
                    self.kur(a, 0, "acildi", x["id"])
                    self.kur(b, 0, "kapandi", x["id"])
        for p in m["parcalar"]:
            self.defter.append([bas, p["id"], "baslangic", p["stok"], None, p["stok"], 0, 0, 0])
            for t, n in p["ikmal"]:
                self.kur(t, 2, "ikmal", p["id"], n)
        for k, x in self.lok.items():
            adimlar = [*x["isler"], *self.son_adimlar()] if x["gelis"] is not None else []
            self.d[k] = dict(konum="yok", mesgul=False, no=0, adim=adimlar, hazir=None, gorev=None, test=0, bloke=False)
            if x["gelis"] is None:
                self.d[k].update(konum="cikis", hazir=bas)
                self.yerles(k, "cikis", bas)
            else:
                self.kur(x["gelis"], 2, "geldi", k)
        for g in m["gorevler"]:
            self.kur(g["ihtiyac"], 3, "ihtiyac", g["id"])

    def son_adimlar(self):
        return [dict(islem="test", sure=self.m["test_sure"], parca=None, adet=0), dict(islem="serbest", sure=self.m["serbest_sure"], parca=None, adet=0)]

    def kur(self, t, sinif, ad, *veri):
        heappush(self.kuyruk, (t, sinif, next(self.no), ad, veri))

    def yaz(self, t, sinif, kod, lok, *kaynak):
        self.olay.append([t, sinif, kod, lok, *kaynak])

    # Yer ve stok kayıtları

    def yerles(self, k, yer, t, konum=True):
        """Yeri tut. Hareket başlarken yalnız ayrılır, lokomotif oraya vardığında konumu da yazılır."""
        dolu = self.yer[yer]
        if k not in dolu:
            dolu[k] = next(i for i in count() if i not in dolu.values())
        if konum:
            self.konum(k, yer, dolu[k], t)

    def konum(self, k, yer, no, t):
        if self.yerler[k]:
            self.yerler[k][-1][3] = t
        self.yerler[k].append([yer, no, t, self.bitis])

    def yer_var(self, yer):
        return len(self.yer[yer]) < (self.m[yer]["yer"] if yer in ("giris", "cikis") else 1)

    def aci_(self, yer):
        return self.m[yer]["aci"] if yer in ("giris", "cikis") else self.hat[yer]["aci"]

    def stok_yaz(self, t, p, kod, adet, lok, **fark):
        s = self.stok[p]
        for ad, x in fark.items():
            s[ad] += x
        self.defter.append([t, p, kod, adet, lok, s["serbest"], s["ayrilan"], s["hatta"], s["tuketilen"]])

    # Biten işler ve gelenler

    def isle(self, t, ad, v):
        m = self.m
        if ad in ("acildi", "kapandi"):
            if m["ufuk"][0] < t < self.bitis:
                self.yaz(t, 0, ad, None, v[0])
        elif ad == "ihtiyac" or ad == "bak":
            return
        elif ad == "ikmal":
            self.kapida.append((v[0], v[1]))
            self.yaz(t, 2, "ikmal_geldi", None, v[0], v[1])
        elif ad == "kabul_bitti":
            g, p, n = v
            self.stok_yaz(t, p, "ikmal", n, None, serbest=n)
            self.yaz(t, 1, "ikmal_rafta", None, p, n, g)
        elif ad == "toplandi":
            g, k, no = v
            self.istek[k, no]["durum"] = "tezgahta"
            self.yaz(t, 1, "toplandi", k, self.istek[k, no]["parca"], g)
        elif ad == "teslim":
            g, k, no = v
            i = self.istek[k, no]
            i["durum"] = "hatta"
            self.stok_yaz(t, i["parca"], "teslim", i["adet"], k, ayrilan=-i["adet"], hatta=i["adet"])
            self.yaz(t, 1, "teslim_edildi", k, i["parca"], self.d[k]["konum"], g)
        else:
            k, *v = v
            d = self.d[k]
            if ad == "geldi":
                d["konum"] = "dis"
                self.konum(k, "dis", 0, t)
                self.yaz(t, 2, "geldi", k)
                if m["istek"] != "hatta":
                    for no in range(len(self.lok[k]["isler"])):
                        self.iste(k, no, t)
            elif ad == "koprude":
                del self.yer[v[0]][k]
                self.konum(k, "kopru", 0, t)
                self.yaz(t, 1, "koprude", k, v[1], v[0])
            elif ad == "hatta":
                self.konum(k, v[0], self.yer[v[0]][k], t)
            elif ad == "vardi":
                d.update(konum=v[0], mesgul=False)
                self.yaz(t, 1, "vardi", k, v[0])
                if v[0] == "cikis":
                    d["hazir"] = t
                    self.yaz(t, 1, "hazir", k)
            elif ad == "is_bitti":
                self.is_bitti(k, t, v[0])
            elif ad == "kalkti":
                del self.yer["cikis"][k]
                d["konum"] = "gorev"
                self.konum(k, "gorev", 0, t)
                self.yaz(t, 1, "kalkti", k, v[0])
            elif ad == "dondu":
                d.update(konum="dis", gorev=None)
                self.konum(k, "dis", 0, t)
                self.yaz(t, 1, "dondu", k, v[0])

    def is_bitti(self, k, t, ekip):
        d, a = self.d[k], self.d[k]["adim"][self.d[k]["no"]]
        d["mesgul"] = False
        satir = next(s for s in reversed(self.is_) if s["lok"] == k)
        if a["islem"] == "test":
            sonuc = self.lok[k]["test"][d["test"]]  # Sonuç ilk kez burada okunur.
            d["test"] += 1
            satir["sonuc"] = sonuc
            self.yaz(t, 1, "test_" + sonuc, k, d["konum"], ekip)
            if sonuc == "kaldi":
                if d["test"] == self.m["azami_test"]:
                    d["bloke"] = True
                    self.yaz(t, 1, "bloke", k, d["konum"])
                    return
                d["adim"] = [*d["adim"][:d["no"] + 1], self.lok[k]["yeniden"], *self.son_adimlar()]
                if self.m["istek"] != "hatta":
                    self.iste(k, d["no"] + 1, t)
        else:
            self.yaz(t, 1, "serbest_birakildi" if a["islem"] == "serbest" else "is_bitti", k, d["konum"], ekip, a["islem"])
        d["no"] += 1

    # Sevk

    def iste(self, k, no, t):
        a = self.d[k]["adim"][no]
        if a["parca"] and (k, no) not in self.istek:
            self.istek[k, no] = dict(parca=a["parca"], adet=a["adet"], durum="bekliyor")
            self.yaz(t, 3, "parca_istendi", k, a["parca"], a["adet"])
            return True
        return False

    def yerinde(self, k):
        """Lokomotif sıradaki işini bulunduğu hatta yapabilir mi? Serbest bırakma testin yapıldığı hattadır."""
        d = self.d[k]
        if d["no"] >= len(d["adim"]) or d["konum"] not in self.hat:
            return False
        islem = d["adim"][d["no"]]["islem"]
        return islem == "serbest" or islem in self.hat[d["konum"]]["islem"]

    def sevk(self, t):
        surdur = True
        while surdur:
            surdur = False
            for k in self.sira:  # Kendi gücüyle giriş ve parça isteği. Kaynak tutmaz.
                d = self.d[k]
                if d["konum"] == "dis":
                    yer = "cikis" if d["hazir"] is not None else "giris"
                    if self.yer_var(yer):
                        d["konum"] = yer
                        self.yerles(k, yer, t)
                        self.yaz(t, 3, "girdi", k, yer)
                        surdur = True
                elif not d["mesgul"] and not d["bloke"] and self.yerinde(k):
                    surdur |= self.iste(k, d["no"], t)
            for k in self.sira:
                for (x, no), i in self.istek.items():
                    if x == k and i["durum"] == "bekliyor" and self.stok[i["parca"]]["serbest"] >= i["adet"]:
                        i["durum"] = "ayrildi"
                        self.stok_yaz(t, i["parca"], "ayirma", i["adet"], k, serbest=-i["adet"], ayrilan=i["adet"])
                        self.yaz(t, 3, "parca_ayrildi", k, i["parca"], i["adet"])
                        surdur = True
            surdur |= self.ambar(t)
            for k in self.sira:
                _, eylem = self.sonraki(k, t)
                if eylem:
                    eylem[0](k, t, *eylem[1:])
                    surdur = True

    def ambar(self, t):
        m, oldu = self.m, False
        while self.kapida:
            g, _ = self.gorevli(t, m["kabul"])
            if not g:
                break
            p, n = self.kapida.pop(0)
            self.ambar_yaz(t, "kabul", g, t + m["kabul"], t + m["kabul"], p, n, None, None)
            self.kur(t + m["kabul"], 1, "kabul_bitti", g, p, n)
            oldu = True
        for k in self.sira:
            for (x, no), i in self.istek.items():
                if x != k or i["durum"] not in ("ayrildi", "tezgahta"):
                    continue
                teslim = i["durum"] == "tezgahta"
                if teslim and not (no == self.d[k]["no"] and not self.d[k]["mesgul"] and self.yerinde(k)):
                    continue
                g, _ = self.gorevli(t, 2 * m["teslim"] if teslim else m["toplama"])
                if not g:
                    continue
                if teslim:
                    i["durum"] = "yolda"
                    self.ambar_yaz(t, "teslim", g, t + 2 * m["teslim"], t + m["teslim"], i["parca"], i["adet"], k, self.d[k]["konum"])
                    self.kur(t + m["teslim"], 1, "teslim", g, k, no)
                else:
                    i["durum"] = "toplaniyor"
                    self.ambar_yaz(t, "toplama", g, t + m["toplama"], t + m["toplama"], i["parca"], i["adet"], k, None)
                    self.kur(t + m["toplama"], 1, "toplandi", g, k, no)
                oldu = True
        return oldu

    def ambar_yaz(self, t, tur, g, bit, varis, p, n, k, hat):
        self.dolu[g] = (bit, k)
        self.kur(bit, 1, "bak")
        self.ambar_is.append(dict(tur=tur, gorevli=g, bas=t, varis=varis, bit=bit, parca=p, adet=n, lok=k, hat=hat))
        self.yaz(t, 3, tur + "_basladi", k, p, n, g)

    def gorevli(self, t, sure):
        x, neden = self.sec("ambar", self.m["gorevliler"], t, t + sure)
        return x and x["id"], neden

    def sec(self, ad, adaylar, t, bit, yurume=None):
        """İlk uygun kaynak veya bekleme nedeni. Neden: hiç açık değil, kalan süre yetmiyor, meşgul."""
        acik = [x for x in adaylar if sigar(x["acik"], t, bit)]
        if not acik:
            simdi = [x["id"] for x in adaylar if sigar(x["acik"], t, t + 1)]
            return None, [ad + ("_yetmez" if simdi else "_kapali"), simdi or [x["id"] for x in adaylar]]
        for x in acik:
            if self.dolu[x["id"]][0] + (yurume(x["id"]) if yurume else 0) <= t:
                return x, None
        return None, [ad + "_mesgul", sorted({self.dolu[x["id"]][1] or x["id"] for x in acik})]

    def sonraki(self, k, t):
        """Lokomotifin sıradaki işi. Döner: sağlanmayan bütün koşullar ve hepsi sağlandıysa eylem."""
        d = self.d[k]
        if d["konum"] in ("yok", "gorev") or d["mesgul"] or (d["konum"] == "cikis" and d["hazir"] is not None):
            return [], None
        if d["bloke"]:
            return [["test_hakki_bitti", [d["konum"]]]], None
        if d["konum"] == "dis":
            yer = "giris" if d["hazir"] is None else "cikis"
            return [[yer + "_dolu", sorted(self.yer[yer])]], None
        return self.calis_(k, t) if self.yerinde(k) else self.tasi_(k, t)

    def parca_nedeni(self, k, t):
        """Sıradaki işin parçası hangi aşamada bekliyor? Ambar görevlisinin durumu ayrıca okunur."""
        d = self.d[k]
        i = self.istek[k, d["no"]]
        if i["durum"] == "bekliyor":
            return ["parca_yok", [i["parca"]]]
        if i["durum"] in ("toplaniyor", "yolda"):
            return ["parca_" + i["durum"], [i["parca"]]]
        sure = self.m["toplama"] if i["durum"] == "ayrildi" else 2 * self.m["teslim"]
        return self.gorevli(t, sure)[1] or ["ambar_mesgul", [x["id"] for x in self.m["gorevliler"]]]

    def calis_(self, k, t):
        d, nedenler = self.d[k], []
        a, h = d["adim"][d["no"]], self.hat[d["konum"]]
        if not sigar(h["acik"], t, t + a["sure"]):
            nedenler.append(self.sec(hat_adi(a), [h], t, t + a["sure"])[1])
        if a["parca"] and self.istek[k, d["no"]]["durum"] != "hatta":
            nedenler.append(self.parca_nedeni(k, t))
        ad = a["islem"] if a["islem"] in GOMULU else "ekip"
        yetkili = [e for e in self.m["ekipler"] if a["islem"] in e["yetki"]]
        if not yetkili:
            return [*nedenler, [ad + "_yetki_yok", []]], None
        yetkili.sort(key=lambda e: len(e["yetki"]))
        yurume = lambda e: self.m["ekip_gecis"] if self.ekip_yer[e] not in (None, h["id"]) else 0
        e, neden = self.sec(ad, yetkili, t, t + a["sure"], yurume)
        nedenler += [neden] if neden else []
        return nedenler, None if nedenler else (self.basla, e, a, h)

    def basla(self, k, t, e, a, h):
        d, bit = self.d[k], t + a["sure"]
        d["mesgul"] = True
        self.dolu[e["id"]], self.ekip_yer[e["id"]] = (bit, k), h["id"]
        self.is_.append(dict(lok=k, no=d["no"], islem=a["islem"], bas=t, bit=bit, hat=h["id"], ekip=e["id"], parca=a["parca"], adet=a["adet"], sonuc=None))
        self.yaz(t, 3, "is_basladi", k, h["id"], e["id"], a["islem"])
        if a["parca"]:
            self.istek[k, d["no"]]["durum"] = "tuketildi"
            self.stok_yaz(t, a["parca"], "tuketim", a["adet"], k, hatta=-a["adet"], tuketilen=a["adet"])
        self.kur(bit, 1, "is_bitti", k, e["id"])
        self.kur(bit + self.m["ekip_gecis"], 1, "bak")

    def tasi_(self, k, t):
        """Yeni yer, köprü, manevra aracı ve ekibi aynı anda bulunmalı. Her koşul ayrı yazılır, birlikte sağlanamayan da."""
        m, d, nedenler = self.m, self.d[k], []
        a = d["adim"][d["no"]] if d["no"] < len(d["adim"]) else None
        if a and a["parca"] and m["istek"] == "once_parca" and self.istek[k, d["no"]]["durum"] != "tezgahta":
            nedenler.append(self.parca_nedeni(k, t))
        hedefler = [h["id"] for h in m["hatlar"] if a["islem"] in h["islem"]] if a else ["cikis"]
        secim = []
        for kopru in m["kopruler"]:
            for arac in m["manevra_araclari"]:
                for y in hedefler:
                    f = fazlar(self.aci[kopru["id"]], arac["aci"], self.aci_(d["konum"]), self.aci_(y), kopru["derece_dk"], kopru["gecis"], arac["baglama"])
                    secim.append((kopru, arac, y, f))
        bos = {y for y in hedefler if self.yer_var(y)}
        acik = lambda y, f: y == "cikis" or sigar(self.hat[y]["acik"], t, t + f[5] + a["sure"])
        serbest = lambda x, f: self.dolu[x["id"]][0] <= t and sigar(x["acik"], t, t + f[6])
        if not bos:
            nedenler.append([hat_adi(a) + "_dolu", sorted({x for y in hedefler for x in self.yer[y]})])
        elif not any(y in bos and acik(y, f) for _, _, y, f in secim):
            simdi = [y for y in bos if sigar(self.hat[y]["acik"], t, t + 1)]
            nedenler.append([hat_adi(a) + ("_yetmez" if simdi else "_kapali"), sorted(simdi or bos)])
        kisa = min(f[6] for *_, f in secim)
        for ad, sira_, tablo in (("kopru", 0, "kopruler"), ("manevra_arac", 1, "manevra_araclari")):
            if not any(serbest(s[sira_], s[3]) for s in secim):
                nedenler.append(self.sec(ad, m[tablo], t, t + kisa)[1] or [ad + "_yetmez", [x["id"] for x in m[tablo]]])
        ekipler = lambda f: [e for e in m["manevra_ekipleri"] if serbest(e, f)]
        if not any(ekipler(s[3]) for s in secim):
            nedenler.append(self.sec("manevra_ekip", m["manevra_ekipleri"], t, t + kisa)[1] or ["manevra_ekip_yetmez", [x["id"] for x in m["manevra_ekipleri"]]])
        if nedenler:
            return nedenler, None
        uygun = [s for s in secim if s[2] in bos and acik(s[2], s[3]) and serbest(s[0], s[3]) and serbest(s[1], s[3]) and ekipler(s[3])]
        if not uygun:
            return [["birlikte_sigmaz", sorted({x["id"] for s in secim for x in s[:2]})]], None
        en_iyi = min(uygun, key=lambda s: (len(self.hat[s[2]]["islem"]) if a else 0, s[3][5]))
        return [], (self.tasi, en_iyi, ekipler(en_iyi[3])[0])

    def tasi(self, k, t, secim, ekip):
        kopru, arac, y, f = secim
        d, nereden, b = self.d[k], self.d[k]["konum"], [t + x for x in f]
        d["mesgul"] = True
        self.yerles(k, y, t, konum=False)
        for x in (kopru, arac, ekip):
            self.dolu[x["id"]] = (b[6], k)
        self.hareket.append(dict(lok=k, nereden=nereden, nereye=y, kopru=kopru["id"], arac=arac["id"], ekip=ekip["id"], aci=self.aci[kopru["id"]], faz=b))
        self.aci[kopru["id"]] = arac["aci"]
        self.yaz(t, 3, "manevra_basladi", k, nereden, y, kopru["id"], ekip["id"], arac["id"])
        self.kur(b[3], 1, "koprude", k, nereden, kopru["id"])
        self.kur(b[4], 1, "hatta", k, y)
        self.kur(b[5], 1, "vardi", k, y)
        self.kur(b[6], 1, "bak")

    # Görev ataması

    def ata(self, t, gorevler):
        """Aynı ihtiyaç dakikasındaki görevler birlikte atanır. Hazırlığı 0 olan görevde araç o dakikada kalkar, boşalan yere sıradaki
        hazır araç girer ve kalan görevler ona da açıktır. Önce bütün zincir seçilir, sonra tur tur oynatılır. Görev ancak son turda aksar."""
        hazir = [k for k, d in self.d.items() if d["konum"] == "cikis" and d["hazir"] is not None and d["gorev"] is None]
        sirada = [k for k in self.sira if self.d[k]["konum"] == "dis" and self.d[k]["hazir"] is not None]  # Görevden dönmüş, yer bekliyor.
        secim = self.esle(t, gorevler, hazir, sirada)
        kalan = list(zip(gorevler, secim))
        while tur := [(g, k) for g, k in kalan if k and self.d[k]["konum"] == "cikis"]:
            kalan = [(g, k) for g, k in kalan if (g, k) not in tur]
            for g, k in tur:
                self.d[k]["gorev"] = g["id"]
                self.yaz(t, 4, "gorev_plan" if k == g["plan"] else "gorev_yedek", k, g["id"], g["plan"])
                if g["kalkis"] > t:
                    self.kur(g["kalkis"], 1, "kalkti", k, g["id"])
                self.kur(g["donus"], 1, "dondu", k, g["id"])
            kalkan = [(g, k) for g, k in tur if g["kalkis"] == t]
            for g, k in kalkan:
                self.isle(t, "kalkti", (k, g["id"]))
            if kalkan:
                self.sevk(t)
        gerekli(not any(k for _, k in kalan), "Seçilen araç hazır hattına giremedi.")  # Zincir sınandı, buraya düşmek motor hatasıdır.
        for g, _ in kalan:
            self.yaz(t, 4, "gorev_acik", None, g["id"], g["plan"])
        hazirlar = [*hazir, *(k for k in sirada if self.d[k]["konum"] != "dis")]
        for g, k in zip(gorevler, secim):
            self.atama[g["id"]] = dict(lok=k, hazirlar=hazirlar)

    def esle(self, t, gorevler, hazir, sirada):
        """Oynatılabilen bütün eşlemeler arasından seçim: en çok görev, sonra bilinen sonraki görevler, sonra plan, sonra en az özellikli araç."""
        uyar = lambda k, g: set(g["gerek"]) <= set(self.lok[k]["ozellik"])
        gorevde = {k: g["donus"] for k, d in self.d.items() for g in self.m["gorevler"] if d["gorev"] == g["id"]}
        sonra = [g for g in self.m["gorevler"] if g["ihtiyac"] > t]
        adaylar_ = [[*(k for k in (*hazir, *sirada) if uyar(k, g)), None] for g in gorevler]
        tek = lambda s: len({k for k in s if k}) == len(s) - s.count(None)
        olur = [s for s in product(*adaylar_) if tek(s) and zincir_olur(t, gorevler, s, hazir, sirada)]
        az = min(s.count(None) for s in olur)

        def puan(s):
            verilen = {k: g["donus"] for g, k in zip(gorevler, s) if k}
            bos = {k: verilen.get(k, t) for k in (*hazir, *sirada)} | gorevde  # Yer bekleyen de hazırdır, ilk boşalan yere girer.
            return kapsam(sonra, bos, uyar), sum(g["plan"] == k for g, k in zip(gorevler, s)), -sum(len(self.lok[k]["ozellik"]) for k in verilen)

        return max((s for s in olur if s.count(None) == az), key=puan)

    # Zaman döngüsü ve bekleme kaydı

    def calis(self):
        while self.kuyruk and self.kuyruk[0][0] <= self.bitis:
            t, gorevler = self.kuyruk[0][0], []
            while self.kuyruk and self.kuyruk[0][0] == t:
                _, _, _, ad, veri = heappop(self.kuyruk)
                self.isle(t, ad, veri)
                gorevler += [bul(self.m, "gorevler", veri[0])] if ad == "ihtiyac" else []
            if t < self.bitis:
                self.sevk(t)
            if gorevler:
                self.ata(t, gorevler)
            sonraki = min(self.kuyruk[0][0], self.bitis) if self.kuyruk else self.bitis
            for k in self.lok:
                if t < sonraki:
                    self.bekle(k, t, sonraki)
        return self

    def bekle(self, k, a, b):
        """[a, b) içinde durum değişmez, yalnız kalan pencere kısalır. Uçları aynı olan aralığın içi de aynıdır."""
        if self.d[k]["konum"] == "gorev" or self.d[k]["mesgul"]:
            return
        ilk = self.sonraki(k, a)[0]
        if not ilk:
            return
        son = self.sonraki(k, b - 1)[0] if b - 1 > a else ilk
        if ilk != son:
            orta = (a + b) // 2
            self.bekle(k, a, orta)
            self.bekle(k, orta, b)
            return
        liste = self.bekleme[k]
        if liste and liste[-1]["bit"] == a and liste[-1]["neden"] == ilk:
            liste[-1]["bit"] = b
        else:
            liste.append(dict(bas=a, bit=b, neden=ilk))


def hat_adi(a):
    """Bekleme kodunun ön eki. Test hattı, son test ve serbest bırakma öğesine aittir."""
    return "cikis" if a is None else "test_hat" if a["islem"] in GOMULU else "hat"


def zincir_olur(t, gorevler, secim, hazir, sirada):
    """Seçilen her araç, sırası gelince hazır hattında mı? Yalnız bu dakikada kalkan araç yer açar, yeri sıradaki hazır araç alır."""
    burada, sirada, kalan = set(hazir), list(sirada), [(g, k) for g, k in zip(gorevler, secim) if k]
    while kalan:
        tur = [(g, k) for g, k in kalan if k in burada]
        if not tur:
            return False
        kalan = [(g, k) for g, k in kalan if k not in burada]
        bosalan = sum(g["kalkis"] == t for g, _ in tur)
        burada.update(sirada[:bosalan])
        del sirada[:bosalan]
    return True


def kapsam(gorevler, bos, uyar):
    """Eldeki lokomotiflerle sonradan karşılanabilecek en çok görev. Yalnız yayımlanmış plan ve bilinen dönüşler kullanılır."""
    loklar = sorted(bos)

    @lru_cache(maxsize=None)
    def en_cok(i, anlar):
        if i == len(gorevler):
            return 0
        g, sonuc = gorevler[i], en_cok(i + 1, anlar)
        for j, k in enumerate(loklar):
            if sonuc == len(gorevler) - i:
                break
            if anlar[j] <= g["ihtiyac"] and uyar(k, g):
                sonuc = max(sonuc, 1 + en_cok(i + 1, (*anlar[:j], g["donus"], *anlar[j + 1:])))
        return sonuc

    return en_cok(0, tuple(bos[k] for k in loklar))


# --- Sonuç kaydı -------------------------------------------------------------

def oge(kod):
    """Bekleme nedeninin ait olduğu öğe."""
    for ad in sorted(OGE, key=len, reverse=True):
        if kod.startswith(ad):
            return OGE[ad]
    return "birlikte"


def kos(m):
    """Bir senaryonun tam kaydı. Bütün özetler aynı olaylardan çıkarılır."""
    K = Kosu(m).calis()
    gorevler = []
    for g in m["gorevler"]:
        a, plan = K.atama[g["id"]], K.d[g["plan"]]["hazir"]
        k = a["lok"]
        durum = "acik" if k is None else "plan" if k == g["plan"] else "yedek"
        gorevler.append(dict(id=g["id"], durum=durum, lok=k, plan=g["plan"], ihtiyac=g["ihtiyac"], plan_hazir=plan,
                             pay=g["ihtiyac"] - max(K.d[k]["hazir"], *(b for y, _, b, _ in K.yerler[k] if y == "cikis" and b <= g["ihtiyac"])) if k else None,
                             gec=max(0, (m["ufuk"][1] if plan is None else plan) - g["ihtiyac"]), adaylar=[] if durum == "plan" else adaylar(m, K, g)))
    kilit = kilitlenme(K)
    loklar = []
    for k, d in K.d.items():
        bitti = d["hazir"] is not None
        son = K.bekleme[k][-1] if K.bekleme[k] and K.bekleme[k][-1]["bit"] == K.bitis and not bitti else None
        durum = "hazir" if bitti else "kilit" if k in kilit else "bloke" if d["bloke"] else "acik"
        once = sum(p["bit"] - p["bas"] for p in K.bekleme[k] if not bitti or p["bas"] < d["hazir"])  # Hazır olma, bekleme aralığını bölmez.
        loklar.append(dict(id=k, durum=durum, hazir=d["hazir"], test=d["test"], bekleme=K.bekleme[k], bekleme_dk=once,
                           donus_bekleme_dk=sum(p["bit"] - p["bas"] for p in K.bekleme[k]) - once, yerler=K.yerler[k],
                           kalan=[a["islem"] for a in d["adim"][d["no"]:]], son_neden=son["neden"] if son else []))
    dolu = {}
    for x, a, b in kullanim(K):
        dolu[x] = dolu.get(x, 0) + b - a
    kaynaklar = [dict(id=x["id"], ad=x["ad"], tablo=t, dolu=dolu.get(x["id"], 0), sunulan=sum(b - a for a, b in x["acik"]), acik=[list(p) for p in x["acik"]])
                 for t in TABLOLAR for x in m[t]]
    bekleme = {}
    for x in loklar:
        for p in (p for p in x["bekleme"] if x["hazir"] is None or p["bas"] < x["hazir"]):
            for ad in {oge(n[0]) for n in p["neden"]}:
                bekleme[ad] = bekleme.get(ad, 0) + p["bit"] - p["bas"]
    return dict(sira=list(K.sira), gorevler=gorevler, aksayan=[g["id"] for g in gorevler if g["durum"] == "acik"],
                yedekle=[g["id"] for g in gorevler if g["durum"] == "yedek"], gecikme=sum(g["gec"] for g in gorevler),
                sahada=sum((x["hazir"] if x["hazir"] is not None else m["ufuk"][1]) - K.lok[x["id"]]["gelis"] for x in loklar if K.lok[x["id"]]["gelis"] is not None), lokomotifler=loklar,
                hareketler=K.hareket, isler=K.is_, ambar=K.ambar_is, stok=K.defter, kapida=[list(x) for x in K.kapida], kaynaklar=kaynaklar,
                bekleme_ogesi=dict(sorted(bekleme.items())), bekleme_dk=sum(x["bekleme_dk"] for x in loklar),
                donus_bekleme_dk=sum(x["donus_bekleme_dk"] for x in loklar), kilit=kilit, olaylar=K.olay)


def kullanim(K):
    """Kaynakların dolu aralıkları: hat, üzerinde yer tutan lokomotifle; diğerleri işle dolar."""
    for h in K.hareket:
        for ad in ("kopru", "arac", "ekip"):
            yield h[ad], h["faz"][0], h["faz"][6]
        if h["nereye"] in K.hat:  # Yer, hareket başlarken ayrılır.
            yield h["nereye"], h["faz"][0], h["faz"][4]
    for s in K.is_:
        yield s["ekip"], s["bas"], s["bit"]
    for s in K.ambar_is:
        yield s["gorevli"], s["bas"], s["bit"]
    for satirlar in K.yerler.values():
        for yer, _, a, b in satirlar:
            if yer in K.hat:
                yield yer, a, b


def kilitlenme(K):
    """Ufuk sonunda birbirinin yerini bekleyenler. Çember dışında kalan bir araç ilerleyebilecekse kilitlenme sayılmaz."""
    bekleyen = {k: next((n[1] for n in K.bekleme[k][-1]["neden"] if n[0] in ("hat_dolu", "test_hat_dolu", "cikis_dolu")), None)
                for k in K.lok if K.bekleme[k] and K.bekleme[k][-1]["bit"] == K.bitis and K.d[k]["hazir"] is None and not K.d[k]["bloke"]}
    kume = {k for k, v in bekleyen.items() if v}
    while True:
        kalan = {k for k in kume if set(bekleyen[k]) <= kume}
        if kalan == kume:
            break
        kume = kalan
    # Yalnız çemberde olanlar: başkasının yolunu kapatmayan bekleyen çıkarılır.
    while kume and (uc := {k for k in kume if not any(k in bekleyen[j] for j in kume)}):
        kume -= uc
    return sorted(kume)


def adaylar(m, K, g):
    """Planı tutmayan görevde her lokomotif neden seçildi veya elendi?"""
    a, satirlar = K.atama[g["id"]], []
    for k, x in K.lok.items():
        eksik = [m["ozellikler"][o] for o in g["gerek"] if o not in x["ozellik"]]
        baska = next((n for n, s in K.atama.items() if s["lok"] == k and n != g["id"] and bul(m, "gorevler", n)["ihtiyac"] <= g["ihtiyac"] < bul(m, "gorevler", n)["donus"]), None)
        hazir = K.d[k]["hazir"]
        if a["lok"] == k:
            kod, metin = "secildi", f"Görevi üstlendi. {saat(hazir)} itibarıyla hazır."
        elif eksik:
            kod, metin = "uygun_degil", "Uygun değil. Eksik özellik: " + ", ".join(eksik) + "."
        elif hazir is None:
            kod, metin = "hazir_degil", "Ufuk içinde hazır olmuyor."
        elif hazir > g["ihtiyac"]:
            kod, metin = "gec", f"{saat(hazir)} hazır, {hazir - g['ihtiyac']} dk geç."
        elif baska:
            kod, metin = "gorevde", f"{baska} görevinde."
        elif k in a["hazirlar"]:
            sonraki = [n["id"] for n in m["gorevler"] if n["ihtiyac"] > g["ihtiyac"] and K.atama[n["id"]]["lok"] == k and kesisir(g, n)]
            kod, metin = ("tutuldu", f"{sonraki[0]} için elde tutuldu.") if sonraki else ("gerek_kalmadi", "Uygun ve boş, gerek kalmadı.")
        else:
            kod, metin = "yerinde_degil", "Hazır ama hazır hatlarında yer yok, saha dışında bekliyor."
        satirlar.append(dict(lok=k, kod=kod, metin=metin))
    return satirlar

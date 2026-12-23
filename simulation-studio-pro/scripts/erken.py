"""Erken uyarı: sınırlı haftalık inceleme kapasitesi için ileriye dönük arıza riski ve basit sıra kuralı kıyası.

Karar anı pazartesi 00.00'dır. O anda yalnız daha önceki bir günde kayda girmiş bilgi kullanılır. Model, ceza ve kıyas kuralı
dış dönemden önce dondurulur. Kesitteki hiçbir araç bu listelere göre incelenmemiştir: sonuç gölge değerlendirmedir,
bir uyarının arızayı önlediğini göstermez. Yalnız sentetik kesit kabul edilir.

Kıyas ile öneri ayrıdır. Kıyas iki sırayı aynı sabit kapasitede ölçer. Öneri ancak sıra, risk yüzdesi ve ayrılan yerin karşılığı
dış dönemde ayrı ayrı tuttuysa araç adı ve saat verir. Biri tutmazsa küme boş kalır ve nedeni yazılır.
"""
from bisect import bisect_left, bisect_right
from datetime import date, timedelta
from math import exp, fsum, log, log1p, sqrt
from random import Random
import re

import gecmis
import rota
from aralik import oran, yuvarla
from horizon import gerekli
from rota import alanlar, dizi, tam, yazi
from site_plan import digest

SURUM = "erken-1.1"
BIRIM = dict(tarih="gun", calisma="saat", onarim="saat", gozlem="puan")
KAYIT_NO = re.compile(r"[A-Z][A-Z0-9-]{0,15}")
OZET = re.compile(r"[0-9a-f]{64}")
OLAY = dict(ariza="id tur tarih teyit sayac is_emri", bakim="id tur tarih donus kayit sayac", gozlem="id tur tarih kayit deger",
            bildirim="id tur tarih kayit")
BEYAN = dict(yetki="Veri sahibinin yazılı izni", teknik_limit="Teknik limit ve bakım belgesi", maliyet="Doğrulanmış inceleme, arıza ve duruş maliyeti",
             esik="Yetkilinin onayladığı risk ve kayıp eşiği", uzman="Bakım uzmanı incelemesi", emniyet="Emniyet değerlendirmesi ve mevzuat")
ISARET = ["bildirim", "ariza", "bakim", "gozlem", "calisma"]
ISARET_AD = dict(bildirim="Son 28 günde bildirim", ariza="Son 13 haftada teyitli arıza", bakim="Son bakımdan beri çalışma, saat",
                 gozlem="Son gözlem puanı", calisma="Haftalık çalışma, saat")
KURAL = dict(ariza="En çok arıza", bakim="Bakımdan beri en çok çalışan", bildirim="En çok bildirim", gozlem="En yüksek gözlem puanı")
NEDEN = dict(yeni="28 günden kısa geçmiş", onarimda="Onarımda görünüyor", sayac="Sayaç okuması 14 günden eski", gozlem="Gözlem 42 günden eski")
ARSIV_NEDEN = dict(sinir="Dönem sınırında sayaç okuması yok", cok_kayit="Arıza ve bakım kaydı 60'ı aşıyor", hizmetsiz="İki arıza arasında sayaç artmamış",
                   kural="Yıllık güvenilirlik kesitinin kuralına uymuyor")
BILDIRIM_GUN, ARIZA_GUN, SAYAC_GUN, GOZLEM_GUN = 28, 91, 14, 42
CEZALAR = (1, 10, 100)
BLOK = 4  # Hafta bloğu. Komşu haftalar birbirinden bağımsız sayılmaz.
EGRI = 12
HAFTA_GUNU = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
SINIRLAR = [
    "Gölge değerlendirme: kesitteki araçlar bu listelere göre incelenmedi. Yakalanan arıza, listedeki aracın ufuk içinde arızalandığı anlamına gelir. İncelemenin arızayı bulacağını veya önleyeceğini göstermez.",
    "Risk ile işaretler arasındaki bağ ilişkidir, neden değildir. İşareti düşürmek arızayı düşürür denemez.",
    "Aynı araç ve komşu haftalar bağımlıdır. Aralık, araçları ve dört haftalık blokları ayrı ayrı yeniden örnekleyip geniş olanı kullanır. Varsayımın sahada geçerli olduğunu göstermez.",
    "Ufuk içinde filodan ayrılan aracın sonucu bilinmez, arızasız sayılmaz. Olgunlaşma süresi dolmayan haftalar puana girmez.",
    "Dış dönemde yapılan planlı bakım bazı arızaları kendiliğinden önlemiş olabilir. İki yöntem de aynı kesitte ölçüldüğü için kıyas eşittir, mutlak risk ise bu bakım düzenine bağlıdır.",
    "Yakalama değeri ve inceleme yükü varsayımdır, yetkili maliyet değildir. Öneri bu iki sayıya bağlıdır.",
    "Kapsam dışı: gerçek arşiv bağlantısı, parça stoku, incelemenin bulma başarısı, aracın o gün sahada olup olmadığı, maliyet, mevzuat ve emniyet uygunluğu.",
]


# --- Sözleşme ---------------------------------------------------------------

def gun_oku(v, bas=None):
    """ISO gün. bas verilirse başlangıçtan gün sayısı döner."""
    gerekli(type(v) is str and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", v), "Tarih YYYY-AA-GG biçiminde olmalı.")
    try:
        g = date.fromisoformat(v)
    except ValueError:
        gerekli(False, "Takvimde olmayan tarih.")
    return g if bas is None else (g - bas).days


def no_oku(v, gorulen):
    gerekli(type(v) is str and KAYIT_NO.fullmatch(v), "Kayıt kimliği geçersiz.")
    gerekli(v not in gorulen, "Mükerrer kayıt kimliği.")
    gorulen.add(v)
    return v


def olay_oku(e, bas, gir, cik, son, gorulen):
    """Bir kaydı doğrula. Kayıt günü olaydan önce olamaz: geriye yazılmış bilgi karar anına sızamaz."""
    tur = e.get("tur") if type(e) is dict else None
    gerekli(type(tur) is str and tur in OLAY, "Kayıt türü ariza, bakim, gozlem veya bildirim olmalı.")
    alanlar(e, OLAY[tur])
    r = dict(id=no_oku(e["id"], gorulen), gun=gun_oku(e["tarih"], bas))
    gerekli(gir <= r["gun"] < cik, "Olay aracın filoda olduğu dönemin dışında.")

    def kayit(v, en_az):
        g = gun_oku(v, bas)
        gerekli(en_az <= g, "Kayıt günü olaydan önce olamaz.")
        gerekli(g < son, "Kesit gününden sonraki kayıt kesitte bulunamaz.")
        return g

    if tur in ("gozlem", "bildirim"):
        r["kayit"] = kayit(e["kayit"], r["gun"])
        if tur == "gozlem":
            r["deger"] = tam(e["deger"], 0, 100, "Gözlem puanı")
        return tur, r
    r["sayac"] = tam(e["sayac"], 0, 10**6, "Sayaç")
    if tur == "bakim":
        r["donus"] = gun_oku(e["donus"], bas)
        gerekli(r["gun"] < r["donus"] <= cik, "Bakım dönüşü bakımdan sonra ve filo dönemi içinde olmalı.")
        r["kayit"] = kayit(e["kayit"], r["donus"] if r["donus"] < son else r["gun"])
        return tur, r
    if e["teyit"] is None:
        gerekli(e["is_emri"] is None, "Teyitsiz kayda iş emri bağlanamaz.")
        return "teyitsiz", r
    r["teyit"] = kayit(e["teyit"], r["gun"])
    gerekli(e["is_emri"] is not None, "Teyitli arızanın iş emri yok.")
    i = alanlar(e["is_emri"], "no acilis donus kapanis is_saati")
    r["is_emri"], r["acilis"] = no_oku(i["no"], gorulen), kayit(i["acilis"], r["gun"])
    acik = [i[ad] is None for ad in ("donus", "kapanis", "is_saati")]
    gerekli(all(acik) or not any(acik), "Açık iş emrinde dönüş, kapanış ve iş saati birlikte boş kalır.")
    r["donus"] = r["kapanis"] = r["is_saati"] = None
    if not all(acik):
        r["donus"] = gun_oku(i["donus"], bas)
        gerekli(max(r["gun"] + 1, r["acilis"]) <= r["donus"] <= cik, "Onarım dönüşü arızadan ve iş emri açılışından sonra olmalı.")
        r["kapanis"] = kayit(i["kapanis"], max(r["donus"], r["teyit"]))
        r["is_saati"] = tam(i["is_saati"], 1, 24 * (r["donus"] - r["gun"]), "Onarım iş saati")
    return tur, r


def arac_oku(a, bas, son, gruplar, gorulen):
    alanlar(a, "id grup giris cikis okumalar olaylar")
    gerekli(type(a["grup"]) is str and a["grup"] in gruplar, "Aracın grubu tanımsız.")
    r = dict(id=no_oku(a["id"], gorulen), grup=a["grup"], giris=gun_oku(a["giris"], bas), ariza=[], teyitsiz=[], bakim=[], gozlem=[], bildirim=[])
    r["ayrildi"] = a["cikis"] is not None
    r["cikis"] = gun_oku(a["cikis"], bas) if r["ayrildi"] else son
    gerekli(0 <= r["giris"] < r["cikis"] <= son, "Aracın filo dönemi geçersiz.")
    r["okuma"] = []
    for o in dizi(a["okumalar"], 2, 600):
        dizi(o, 2, 2)
        r["okuma"].append((gun_oku(o[0], bas), tam(o[1], 0, 10**6, "Sayaç")))
    gunler = [g for g, _ in r["okuma"]]
    gerekli(gunler[0] == r["giris"] - 1 and gunler[-1] < r["cikis"] and all(x < y for x, y in zip(gunler, gunler[1:])),
            "Sayaç, girişten önceki günden başlayıp artan tarihlerle okunmalı.")
    ayni = set()
    for e in dizi(a["olaylar"], 0, 400):
        tur, k = olay_oku(e, bas, r["giris"], r["cikis"], son, gorulen)
        gerekli((tur, k["gun"]) not in ayni, "Aynı araçta aynı gün aynı türden mükerrer kayıt.")
        ayni.add((tur, k["gun"]))
        r[tur].append(k)
    for tur in ("ariza", "teyitsiz", "bakim", "gozlem", "bildirim"):
        r[tur].sort(key=lambda x: x["gun"])
    # Okuma gün sonundadır, arıza ve bakım gün başında. Nokta: (saat, sayaç).
    durus = sorted((x["gun"], son + 1 if x["donus"] is None else x["donus"], x["sayac"]) for x in r["ariza"] + r["bakim"])
    gerekli(all(x[1] <= y[0] for x, y in zip(durus, durus[1:])), "Onarım ve bakım duruşları çakışıyor.")
    nokta = [(24 * (g + 1), s) for g, s in r["okuma"]] + [(24 * x["gun"], x["sayac"]) for x in r["teyitsiz"]]
    for g, d, s in durus:
        nokta += [(24 * g, s), (24 * min(d, r["cikis"]), s)]
    nokta.sort()
    gerekli(all(0 <= s2 - s1 <= t2 - t1 for (t1, s1), (t2, s2) in zip(nokta, nokta[1:])),
            "Sayaç geriye gidemez, duruşta artamaz ve günde 24 saati aşamaz.")
    return r


def olgun(k, H, bas, bit):
    """[bas, bit) içinde, ufku ve kayıt bekleme süresi bit gününden önce dolan karar sabahları."""
    return range(bas, bit - 7 * H - k["olgunluk"] + 1, 7)


def oku(veri):
    """Kesit ve deney sözleşmesi. Yanıltıcı olabilecek kaydı düzeltmez, reddeder. Buradan geçen kesit hesapta durmaz, yetmiyorsa öneri çıkmaz."""
    alanlar(veri, "sema veri birim kaynak donem ufuk_hafta ufuk_kontrol olgunluk_gun kapasite karar inceleme gunluk_plan senaryolar beyan gruplar araclar")
    gerekli(veri["sema"] == "erken-uyari-1", "Beklenen şema erken-uyari-1.")
    gerekli(veri["veri"] == "sentetik", "Yalnız sentetik kesit kabul edilir. Gerçek arşiv bu sürümde kapalıdır.")
    gerekli(veri["birim"] == BIRIM, "Birimler gün, saat, saat ve puan olmalı.")
    d = {ad: gun_oku(v) for ad, v in alanlar(veri["donem"], "bas ayar dis son").items()}
    gerekli(all(v.weekday() == 0 for v in d.values()) and d["bas"] < d["ayar"] < d["dis"] < d["son"],
            "Dönem sınırları artan pazartesiler olmalı.")
    bas = d["bas"]
    k = dict(tarih=bas, H=tam(veri["ufuk_hafta"], 1, 4, "Ufuk"), olgunluk=tam(veri["olgunluk_gun"], 0, 56, "Olgunlaşma"),
             **{ad: (d[ad] - bas).days for ad in ("ayar", "dis", "son")})
    gerekli(k["son"] <= 7 * 260, "Kesit en çok 260 hafta olabilir.")
    k["H2"] = None if veri["ufuk_kontrol"] is None else tam(veri["ufuk_kontrol"], 1, 4, "Kontrol ufku")
    gerekli(k["H2"] != k["H"], "Kontrol ufku ana ufuktan farklı olmalı.")
    gerekli(len(olgun(k, k["H"], k["ayar"], k["dis"])) >= 4, "Ayar dönemi olgunlaşma payından sonra en az dört hafta içermeli.")
    gerekli(len(olgun(k, k["H"], k["dis"], k["son"])) >= 8, "Dış dönemde olgunlaşmış en az sekiz hafta gerekli.")
    s = alanlar(veri["kaynak"], "ad surum kesit salt_okunur amac araclar_sha256")
    yazi(s["ad"]), yazi(s["surum"])
    gerekli(s["salt_okunur"] is True and s["amac"] == "inceleme-denemesi", "Kesit salt okunur ve amacı inceleme-denemesi olmalı.")
    gerekli(gun_oku(s["kesit"], bas) == k["son"], "Kesit günü dönem sonuyla aynı olmalı.")
    gerekli(type(s["araclar_sha256"]) is str and OZET.fullmatch(s["araclar_sha256"]) and digest(veri["araclar"]) == s["araclar_sha256"],
            "Araç kayıtları kaynak özetiyle eşleşmiyor.")
    c = alanlar(veri["kapasite"], "ana secenekler")
    k["secenekler"] = [tam(x, 1, EGRI, "Kapasite") for x in dizi(c["secenekler"], 1, EGRI)]  # Seçenek çoğaldıkça birlikte güvence için aralık genişler.
    gerekli(k["secenekler"] == sorted(set(k["secenekler"])) and type(c["ana"]) is int and c["ana"] in k["secenekler"], "Ana kapasite artan seçeneklerden biri olmalı.")
    k["K"] = c["ana"]
    q = alanlar(veri["karar"], "asgari_fark_100 yakalama_degeri inceleme_yuku asgari_olay_egitim asgari_olay_dis onyukleme tohum")
    k["karar"] = {ad: tam(q[ad], alt, ust, "Karar varsayımı") for ad, alt, ust in (
        ("asgari_fark_100", 0, 100), ("yakalama_degeri", 1, 1000), ("inceleme_yuku", 1, 1000), ("asgari_olay_egitim", 10, 1000),
        ("asgari_olay_dis", 10, 1000), ("onyukleme", 1000, 20000), ("tohum", 0, 2**31))}
    gerekli(q["inceleme_yuku"] < q["yakalama_degeri"], "Yakalama değeri inceleme yükünden büyük olmalı.")
    beyan = alanlar(veri["beyan"], " ".join(BEYAN))
    k["beyan"] = {ad: None if v is None else yazi(v) for ad, v in beyan.items()}
    k["gruplar"] = rota.sozluk(veri["gruplar"], 6)
    gorulen = set()
    k["araclar"] = [arac_oku(a, bas, k["son"], k["gruplar"], gorulen) for a in dizi(veri["araclar"], 3, 40)]
    k["araclar"].sort(key=lambda a: a["id"])
    plan_oku(veri, k)
    return k


def plan_oku(veri, k):
    m, _, _ = rota.model(veri["gunluk_plan"])
    i = alanlar(veri["inceleme"], "islem sure_dk gunler")
    gerekli(type(i["islem"]) is str and i["islem"] in m["islemler"], "İnceleme işlemi günlük planda tanımsız.")
    k["islem"], k["sure"] = i["islem"], tam(i["sure_dk"], 15, 480, "İnceleme süresi")
    k["gunler"] = [tam(x, 0, 6, "Hafta günü") for x in dizi(i["gunler"], 1, 7)]
    gerekli(k["gunler"] == sorted(set(k["gunler"])), "İnceleme günleri artan ve tekil olmalı.")
    k["senaryolar"] = []
    for s in dizi(veri["senaryolar"], 1, 6):
        alanlar(s, "id ad ekip_yok hat_kapali")
        gerekli(type(s["id"]) is str and rota.KOD.fullmatch(s["id"]) and s["id"] not in [x["id"] for x in k["senaryolar"]], "Senaryo kodu geçersiz.")
        ms = rota.uygula(m, [dict(tur="kapat", hat=h, bas=a, son=b) for h, a, b in (dizi(x, 3, 3) for x in dizi(s["hat_kapali"], 0, 4))])
        for e in dizi(s["ekip_yok"], 0, 4):
            ms = rota.degistir(ms, "ekipler", e, yetki=())
        k["senaryolar"].append(dict(id=s["id"], ad=yazi(s["ad"]), m=ms, taban=not s["ekip_yok"] and not s["hat_kapali"]))
    gerekli(k["senaryolar"][0]["taban"], "İlk senaryo planın kendisi olmalı.")


# --- Karar anı --------------------------------------------------------------

def isaret(a, t):
    """a aracının t sabahında bilinen işaretleri. Döner: uygun değilse nedeni, işaret değerleri ve dayandığı kayıtlar.

    Bilgi kuralı tektir: kayıt günü t'den küçük olmayan hiçbir satır okunmaz.
    """
    ariza = [e for e in a["ariza"] if e["teyit"] < t]
    acik = [e for e in ariza if e["kapanis"] is None or e["kapanis"] >= t]
    if acik:  # İş emri numarası ancak açıldığı günün ertesinde bilinir.
        return "onarimda", None, dict(ariza=[e["id"] for e in acik], is_emri=[e["is_emri"] for e in acik if e["acilis"] < t])
    if t - a["giris"] < 28:
        return "yeni", None, {}
    okuma = [o for o in a["okuma"] if o[0] < t]
    g1, s1 = okuma[-1]
    onceki = [o for o in okuma if o[0] <= g1 - 28]
    if t - 1 - g1 >= SAYAC_GUN or not onceki:
        return "sayac", None, {}
    gozlem = [e for e in a["gozlem"] if e["kayit"] < t]
    if not gozlem or t - gozlem[-1]["gun"] > GOZLEM_GUN:
        return "gozlem", None, {}
    bakim = [e for e in a["bakim"] if e["kayit"] < t]
    bildirim = [e for e in a["bildirim"] if e["kayit"] < t and e["gun"] >= t - BILDIRIM_GUN]
    yakin = [e for e in ariza if e["gun"] >= t - ARIZA_GUN]
    g0, s0 = onceki[-1]
    x = (len(bildirim), len(yakin), max(0, s1 - (bakim[-1]["sayac"] if bakim else a["okuma"][0][1])), gozlem[-1]["deger"], round(7 * (s1 - s0) / (g1 - g0), 1))
    return None, x, dict(bildirim=[e["id"] for e in bildirim], ariza=[e["id"] for e in yakin], bakim=[bakim[-1]["id"]] if bakim else [],
                         gozlem=[gozlem[-1]["id"]], gozlem_gun=gozlem[-1]["gun"], okuma_gun=g1)


def zehirle(a, t):
    """t gününden sonra öğrenilen her şeyi sahte kayıtla değiştir. İşaretler değişirse geleceğe bakılmış demektir."""
    def ariza(e):
        e = dict(e, acilis=t + 90, is_emri="SAHTE") if e["acilis"] >= t else e
        return dict(e, donus=t + 90, kapanis=t + 90) if e["kapanis"] is None or e["kapanis"] >= t else e
    sahte = dict(id="SAHTE", gun=t - 1, kayit=t, teyit=t, sayac=0, deger=100, acilis=t, donus=t, kapanis=t, is_emri="SAHTE")
    return dict(a, cikis=t + 1, ayrildi=True, okuma=[o for o in a["okuma"] if o[0] < t] + [(t, 10**6)],
                ariza=[ariza(e) for e in a["ariza"] if e["teyit"] < t] + [sahte],
                **{tur: [e for e in a[tur] if e["kayit"] < t] + [sahte] for tur in ("bakim", "gozlem", "bildirim")})


def tablo_kur(k):
    """Her karar sabahı filodaki araçların işaretleri. {gün: [(araç, neden, işaret, iz)]}"""
    return {t: [(a, *isaret(a, t)) for a in k["araclar"] if a["giris"] <= t < a["cikis"] or t == k["son"] and not a["ayrildi"]]
            for t in range(0, k["son"] + 1, 7)}


def gerceklesen(a, t, bit, bilgi):
    """[t, bit) içindeki teyitli arızalar. Araç ufuk dolmadan ayrıldıysa sonuç bilinmez (None)."""
    olay = [e for e in a["ariza"] if t <= e["gun"] < bit and e["teyit"] < bilgi]
    return olay if olay or a["cikis"] >= bit else None


# --- Model ------------------------------------------------------------------

def coz(M, v):
    """Kısmi pivotlu eleme."""
    n = len(v)
    M = [[*satir, x] for satir, x in zip(M, v)]
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(M[r][i]))
        gerekli(abs(M[p][i]) > 1e-12, "Model katsayıları belirlenemedi.")
        M[i], M[p] = M[p], M[i]
        for r in range(i + 1, n):
            c = M[r][i] / M[i][i]
            for j in range(i, n + 1):
                M[r][j] -= c * M[i][j]
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (M[i][n] - fsum(M[i][j] * x[j] for j in range(i + 1, n))) / M[i][i]
    return x


def olasilik(s):
    return 1 / (1 + exp(-s)) if s >= 0 else exp(s) / (1 + exp(s))


def uydur(satirlar, ceza):
    """Cezalı lojistik model. İşaretler eğitim ortalaması ve sapmasıyla ölçeklenir, sabit terim cezalanmaz."""
    n, p = len(satirlar), len(ISARET)
    pozitif = sum(y for _, y in satirlar)
    gerekli(0 < pozitif < n, "Eğitimde arızalı ve arızasız pencere birlikte gerekli.")
    ort = [fsum(x[j] for x, _ in satirlar) / n for j in range(p)]
    sapma = [sqrt(fsum((x[j] - ort[j]) ** 2 for x, _ in satirlar) / n) or 1.0 for j in range(p)]
    Z = [((1.0, *((x[j] - ort[j]) / sapma[j] for j in range(p))), y) for x, y in satirlar]
    w = [log(pozitif / (n - pozitif))] + [0.0] * p
    for _ in range(60):
        egim = [0.0] + [-ceza * c for c in w[1:]]
        egrilik = [[ceza if i == j and i else 0.0 for j in range(p + 1)] for i in range(p + 1)]
        for z, y in Z:
            m = olasilik(sum(a * b for a, b in zip(w, z)))
            v = m * (1 - m)
            for i, zi in enumerate(z):
                egim[i] += (y - m) * zi
                vz, satir = v * zi, egrilik[i]
                for j in range(i + 1):
                    satir[j] += vz * z[j]
        for i in range(p + 1):
            for j in range(i):
                egrilik[j][i] = egrilik[i][j]
        adim = coz(egrilik, egim)
        w = [a + b for a, b in zip(w, adim)]
        if max(map(abs, adim)) < 1e-9:
            return dict(sabit=w[0], agirlik=w[1:], ort=ort, sapma=sapma, ceza=ceza, satir=n, pozitif=pozitif)
    raise ValueError("Model yakınsamadı. İşaretlerin değişkenliğini denetleyin.")


def katkilar(model, x):
    """Her işaretin, eğitim ortalamasına göre risk puanına eklediği pay."""
    return [w * (v - o) / s for w, v, o, s in zip(model["agirlik"], x, model["ort"], model["sapma"])]


def risk(model, x):
    return round(olasilik(model["sabit"] + fsum(katkilar(model, x))), 9)


def log_kayip(p, y):
    p = min(max(p, 1e-9), 1 - 1e-9)
    return -(log(p) if y else log1p(-p))


def ornekler(k, tablo, H, donma, bas=0):
    """Donma gününden önce sonucu olgunlaşmış pencereler. Sonuç da yalnız donma gününe kadar teyitlenen arızadır."""
    satirlar, olay = [], set()
    for t in olgun(k, H, bas, donma):
        for a, neden, x, _ in tablo[t]:
            if neden is None and (r := gerceklesen(a, t, t + 7 * H, donma)) is not None:
                satirlar.append((x, int(bool(r))))
                olay.update(e["id"] for e in r)
    return satirlar, len(olay)


# --- Sıralama ve ölçüm ------------------------------------------------------

def kural_sirasi(kural, uygun):
    """Tek işarete bakan sıra. Eşitlikte bakımdan beri en çok çalışan, sonra küçük kimlik."""
    j, b = ISARET.index(kural), ISARET.index("bakim")
    return [a["id"] for a, x in sorted(uygun, key=lambda r: (-r[1][j], -r[1][b], r[0]["id"]))]


def model_sirasi(model, uygun):
    return [a["id"] for a, x in sorted(uygun, key=lambda r: (-risk(model, r[1]), r[0]["id"]))]


def uygunlar(tablo, t):
    return [(a, x) for a, neden, x, _ in tablo[t] if neden is None]


class Donem:
    """Ölçülen haftalar, pencere sonuçları ve tekil arızalar. Bir arıza çakışan pencerelerde birden çok kez görünür, bir kez sayılır."""

    def __init__(self, k, tablo, H, haftalar, bilgi):
        self.haftalar, self.H, self.pencere = list(haftalar), H, {}
        self.uygun = {t: {a["id"] for a, _ in uygunlar(tablo, t)} for t in self.haftalar}
        for t in self.haftalar:
            for a, _ in uygunlar(tablo, t):
                self.pencere[a["id"], t] = gerceklesen(a, t, t + 7 * H, bilgi)
        bas, bit = self.haftalar[0], self.haftalar[-1] + 7 * H
        self.araclar = [a["id"] for a in k["araclar"] if a["giris"] < bit and a["cikis"] > bas]
        self.olaylar = []
        for a in k["araclar"]:
            for e in a["ariza"]:
                if bas <= e["gun"] < bit and e["teyit"] < bilgi:
                    kapsayan = [t for t in self.haftalar if t <= e["gun"] < t + 7 * H]
                    self.olaylar.append(dict(id=e["id"], arac=a["id"], grup=a["grup"], gun=e["gun"], hafta=(e["gun"] - bas) // 7,
                                             kapsayan=[t for t in kapsayan if a["id"] in self.uygun[t]],
                                             neden=next((n for t in kapsayan for x, n, *_ in tablo[t] if x is a), "yeni")))
        # Karar sabahı zaten arızalı olan ama kaydı henüz girilmemiş araç uygun görünür. Sayısı ayrıca bildirilir.
        self.gizli_arizali = sum(any(e["gun"] < t < (e["donus"] or 10**6) and e["teyit"] >= t for e in a["ariza"])
                                 for t in self.haftalar for a, _ in uygunlar(tablo, t))
        self.gorulebilir = [e for e in self.olaylar if e["kapsayan"]]
        self.hafta_sayisi = (bit - bas) // 7

    def yakalanan(self, secim):
        return [e for e in self.gorulebilir if any(e["arac"] in secim[t] for t in e["kapsayan"])]

    def olc(self, secim):
        """secim: {karar günü: araç kümesi}. Arıza tekil olaydır, isabet ve boş inceleme araç-penceresidir."""
        sonuc = [self.pencere[a, t] for t in self.haftalar for a in secim[t]]
        yakalanan = self.yakalanan(secim)
        return dict(inceleme=len(sonuc), isabet=sum(bool(r) for r in sonuc), bos=sum(r == [] for r in sonuc), bilinmeyen=sum(r is None for r in sonuc),
                    yakalanan=len(yakalanan), kacan=len(self.gorulebilir) - len(yakalanan), farkli_arac=len({a for t in self.haftalar for a in secim[t]}))

    def rastgele(self, K):
        """Uygun araçlardan rastgele seçimin her arızayı listeye alma olasılığı. Örnekleme yok, doğrudan olasılık."""
        sans = {}
        for e in self.gorulebilir:
            kacis = 1.0
            for t in e["kapsayan"]:
                kacis *= 1 - min(1, K / len(self.uygun[t]))
            sans[e["id"]] = 1 - kacis
        return sans


def ilk(sira, K):
    """Her hafta sıranın ilk K aracı. Küme olduğu için araç bir haftada iki kez sayılamaz."""
    return {t: set(s[:K]) for t, s in sira.items()}


def onyukle(ciftler, blok, k, kuyruk, ad):
    """Σpay / Σpayda oranı için yüzdelik aralık. blok > 1 ise ardışık ve dairesel bloklar çekilir."""
    n, B, r = len(ciftler), k["karar"]["onyukleme"], Random(f"{k['karar']['tohum']}/{ad}/{blok}")
    topla = lambda uzun: [tuple(sum(ciftler[(i + j) % n][c] for j in range(uzun)) for c in (0, 1)) for i in range(n)]
    parca, artik = divmod(n, blok)
    tam_blok, kisa = topla(blok), topla(artik) if artik else None
    degerler = []
    for _ in range(B):
        pay = payda = 0.0
        for _ in range(parca):
            x = tam_blok[int(r.random() * n)]
            pay, payda = pay + x[0], payda + x[1]
        if kisa:
            x = kisa[int(r.random() * n)]
            pay, payda = pay + x[0], payda + x[1]
        if payda:
            degerler.append(pay / payda)
    if len(degerler) < B:  # Paydasız çekiliş, aralığın kurulamadığını gösterir.
        return None
    degerler.sort()
    i = int(B * kuyruk)
    return [degerler[i], degerler[B - 1 - i]]


def genis_aralik(haftalik, araclik, k, m, ad):
    """Araç ve hafta bloğu aralıklarının dıştaki uçları. m aralığın birlikte güvenci için kuyruk m'ye bölünür."""
    a, b = (onyukle(v, blok, k, .025 / m, ad) for v, blok in ((araclik, 1), (haftalik, min(BLOK, len(haftalik)))))
    return None if a is None or b is None else [min(a[0], b[0]), max(a[1], b[1])]


def say(olaylar, secili, D):
    """Olay başına değeri haftaya ve araca dağıt."""
    h, a = [0] * D.hafta_sayisi, dict.fromkeys(D.araclar, 0)
    for e in olaylar:
        h[e["hafta"]] += secili(e)
        a[e["arac"]] += secili(e)
    return h, list(a.values())


def kiyasla(k, D, model_s, kural_s, K, m):
    """İki yöntemin aynı kapasitede eşlenmiş farkı, 100 inceleme başına ek yakalanan arıza."""
    A, B = ilk(model_s, K), ilk(kural_s, K)
    a, b = D.olc(A), D.olc(B)
    ya, yb = ({e["id"] for e in D.yakalanan(s)} for s in (A, B))
    payda, sans = a["inceleme"], D.rastgele(K)

    def fark(deger, ad):
        h, v = say(D.gorulebilir, deger, D)
        return dict(fark_100=100 * fsum(h) / payda, aralik=genis_aralik([(100 * x, payda / len(h)) for x in h], [(100 * x, payda / len(v)) for x in v], k, m, f"{ad}-{D.H}-{K}"))

    ana, esik = fark(lambda e: (e["id"] in ya) - (e["id"] in yb), "fark"), k["karar"]["asgari_fark_100"]
    sansa = {ad: fark(lambda e: (e["id"] in y) - sans[e["id"]], ad) for ad, y in (("model", ya), ("kural", yb))}
    aralik = ana["aralik"]
    iyi = dict.fromkeys(sansa, False)  # Rastgele seçimi kesin geçmeyen sıra öne çıkarılmaz. Yetersiz dönemde hiçbir sıranın dayanağı yoktur.
    if len(D.gorulebilir) < k["karar"]["asgari_olay_dis"] or None in (aralik, sansa["model"]["aralik"], sansa["kural"]["aralik"]):
        durum = "yetersiz"
    else:
        iyi = {ad: s["aralik"][0] > 0 for ad, s in sansa.items()}
        if not any(iyi.values()):
            durum = "sinyalsiz"
        elif aralik[0] > esik and iyi["model"]:
            durum = "model"
        elif aralik[1] < -esik and iyi["kural"]:
            durum = "kural"
        else:
            durum = "esit" if aralik[0] >= -esik and aralik[1] <= esik else "belirsiz"
    c, y = k["karar"]["yakalama_degeri"], k["karar"]["inceleme_yuku"]
    return dict(kapasite=K, model=a, kural=b, rastgele=fsum(sans.values()), **ana, sansa_gore=sansa, durum=durum, destek=iyi,
                ortak=len(ya & yb), yalniz_model=len(ya - yb), yalniz_kural=len(yb - ya), hicbiri=len(D.gorulebilir) - len(ya | yb),
                puan=dict(model=c * a["yakalanan"] - y * a["inceleme"], kural=c * b["yakalanan"] - y * b["inceleme"]))


def karsilik(k, D, secim, m, ad, K):
    """Ayrılan yer varsayılan puanla karşılığını veriyor mu? 100 incelemede listeye giren tekil arıza, gereken sayıyla kıyaslanır.

    Sonucu bilinmeyen inceleme de yer harcar ve paydada kalır. Az incelemede yeniden örnekleme aralığı yapay olarak daralır, bu yüzden Wilson aralığı da aranır.
    """
    o, c, y = D.olc(secim), k["karar"]["yakalama_degeri"], k["karar"]["inceleme_yuku"]
    r = dict(o, puan=c * o["yakalanan"] - y * o["inceleme"], gereken_100=100 * y / c, yakalama_100=None, aralik=None, yeterli=False)
    if not o["inceleme"]:
        return r
    yakalanan = {e["id"] for e in D.yakalanan(secim)}
    h, v = say(D.gorulebilir, lambda e: e["id"] in yakalanan, D)
    hn, vn = [0] * D.hafta_sayisi, dict.fromkeys(D.araclar, 0)
    for i, t in enumerate(D.haftalar):
        hn[i] = len(secim[t])
        for a in secim[t]:
            vn[a] += 1
    r["yakalama_100"] = 100 * o["yakalanan"] / o["inceleme"]
    a = genis_aralik([(100 * x, n) for x, n in zip(h, hn)], [(100 * x, n) for x, n in zip(v, vn.values())], k, m, f"karsilik-{ad}-{D.H}-{K}")
    if a:
        w = oran(min(o["yakalanan"], o["inceleme"]), o["inceleme"])
        r["aralik"] = [min(a[0], 100 * w[0]), max(a[1], 100 * w[1])]
        r["yeterli"] = r["aralik"][0] > r["gereken_100"]
    return r


# --- Kurulum: eğitim, ayar, dondurma ---------------------------------------

def kur(k, tablo, H):
    """Ceza ve kıyas kuralı ayar döneminde seçilir. Son model yalnız dış dönemden önce olgunlaşan pencerelerle kurulur."""
    on, on_olay = ornekler(k, tablo, H, k["ayar"])
    haftalar = olgun(k, H, k["ayar"], k["dis"])
    A = Donem(k, tablo, H, haftalar, k["dis"])
    kurallar = {ad: A.olc(ilk({t: kural_sirasi(ad, uygunlar(tablo, t)) for t in haftalar}, k["K"]))["yakalanan"] for ad in KURAL}
    secilen = max(KURAL, key=lambda ad: (kurallar[ad], -list(KURAL).index(ad)))
    son, son_olay = ornekler(k, tablo, H, k["dis"])
    r = dict(kural=secilen, kurallar=kurallar, ayar_hafta=len(haftalar), ayar_olay=len(A.gorulebilir), on_satir=len(on), on_olay=on_olay,
             egitim_satir=len(son), egitim_olay=son_olay, cezalar={}, model=None, neden=None)
    if min(on_olay, son_olay) < k["karar"]["asgari_olay_egitim"]:
        return dict(r, neden="egitim_az")
    ayar = [(x, int(bool(A.pencere[a["id"], t]))) for t in haftalar for a, x in uygunlar(tablo, t) if A.pencere[a["id"], t] is not None]
    if not ayar:
        return dict(r, neden="ayar_bos")
    try:
        cezalar = {}
        for ceza in CEZALAR:
            m = uydur(on, ceza)
            cezalar[ceza] = fsum(log_kayip(risk(m, x), y) for x, y in ayar) / len(ayar)
        return dict(r, cezalar=cezalar, model=uydur(son, min(CEZALAR, key=lambda c: (cezalar[c], -c))))
    except (ValueError, ArithmeticError):  # Tek sonuçlu eğitim kümesi veya yakınsamayan hesap: model yoktur, öneri de yoktur.
        return dict(r, neden="cozulemedi")


def kalibrasyon(k, D, tablo, model, taban):
    """Dış dönemde risk düzeyi ile gerçekleşme. Sonucu bilinmeyen pencere girmez."""
    satir = [(a["id"], t, risk(model, x), int(bool(D.pencere[a["id"], t]))) for t in D.haftalar for a, x in uygunlar(tablo, t)
             if D.pencere[a["id"], t] is not None]
    n, y = len(satir), sum(s[3] for s in satir)
    p = fsum(s[2] for s in satir)
    brier, basit = fsum((s[2] - s[3]) ** 2 for s in satir) / n, fsum((taban - s[3]) ** 2 for s in satir) / n

    def dagit(f, g):
        h, v = {t: [0.0, 0.0] for t in D.haftalar}, {a: [0.0, 0.0] for a in D.araclar}
        for s in satir:
            for hucre in (h[s[1]], v[s[0]]):
                hucre[0] += f(s)
                hucre[1] += g(s)
        return [tuple(x) for x in h.values()], [tuple(x) for x in v.values()]

    oran_aralik = genis_aralik(*dagit(lambda s: s[3], lambda s: s[2]), k, 1, "gerceklesen-beklenen") if y else None
    kazanc = genis_aralik(*dagit(lambda s: (taban - s[3]) ** 2 - (s[2] - s[3]) ** 2, lambda s: (taban - s[3]) ** 2), k, 1, "brier")
    sirali, gruplar = sorted(satir, key=lambda s: (s[2], s[0], s[1])), []
    dilim = min(5, n)  # Beşten az araç-haftada boş dilim kurulmaz.
    for i in range(dilim):
        g = sirali[i * n // dilim:(i + 1) * n // dilim]
        o = sum(s[3] for s in g)
        gruplar.append(dict(pencere=len(g), arizali=o, beklenen=fsum(s[2] for s in g) / len(g), gerceklesen=o / len(g), aralik=oran(o, len(g)), en_cok=g[-1][2]))
    # Arızalı pencerenin riski arızasızınkinden yüksek mi? Eşitlik yarım sayılır.
    neg, poz = [s[2] for s in sirali if not s[3]], [s[2] for s in sirali if s[3]]
    ayrim = fsum((bisect_left(neg, v) + bisect_right(neg, v)) / 2 for v in poz) / (len(neg) * len(poz)) if neg and poz else None
    return dict(pencere=n, arizali=y, beklenen=p, oran=y / p if p else None, oran_aralik=oran_aralik, durum="belirsiz" if oran_aralik is None else
                "tutarli" if oran_aralik[0] <= 1 <= oran_aralik[1] else "sapma", brier=brier, basit_brier=basit, taban=taban,
                kazanc=1 - brier / basit, kazanc_aralik=kazanc, ayrim=ayrim, gruplar=gruplar)


# --- Vardiya ve hat ---------------------------------------------------------

def bos_yerler(m, islem, sure):
    """Günün rutin çizelgesi yerinde kalır. İnceleme yalnız boş hatta ve yetkili ekibin boş saatine sığarsa yazılır."""
    mesgul = {}
    for _, a, b, hat, ekip in rota.cizelge(m, rota.oncelik(m)).values():
        for x in (hat, ekip):
            mesgul.setdefault(x, []).append((a, b))
    bos = lambda x, a, b: all(b <= p or q <= a for p, q in mesgul.get(x, ()))
    yerler = []
    for t in range(*m["ufuk"]):
        for h in m["hatlar"]:
            if h["islem"] != islem or not rota.sigar(h["acik"], t, t + sure) or not bos(h["id"], t, t + sure):
                continue
            for e in sorted(m["ekipler"], key=lambda e: (len(e["yetki"]), rota.sirali(e["id"]))):
                if islem in e["yetki"] and rota.sigar((e["vardiya"],), t, t + sure) and bos(e["id"], t, t + sure):
                    yerler.append((t, t + sure, h["id"], e["id"]))
                    for x in (h["id"], e["id"]):
                        mesgul.setdefault(x, []).append((t, t + sure))
                    break
    return yerler


def hafta_yerleri(k):
    """Haftanın inceleme yerleri, erken gün ve saat önce. Listedeki i. araç i. yere yazılır, yeri olmayan araç yazılmaz."""
    m = k["senaryolar"][0]["m"]
    ad = {x["id"]: x["ad"] for x in m["hatlar"] + m["ekipler"]}
    return [dict(gun=HAFTA_GUNU[g], gun_no=g, bas=rota.saat(a), bit=rota.saat(b), hat=h, hat_ad=ad[h], ekip=e, ekip_ad=ad[e])
            for g in k["gunler"] for a, b, h, e in bos_yerler(m, k["islem"], k["sure"])]


def is_yuku(k, egri):
    """Her kaynak senaryosunda haftalık inceleme yeri ve o kapasitede dış dönem sonucu."""
    cikti = []
    for s in k["senaryolar"]:
        saatler = [rota.saat(y[0]) for y in bos_yerler(s["m"], k["islem"], k["sure"])]
        gunluk = len(saatler)
        toplam, r = gunluk * len(k["gunler"]), rota.kos(s["m"])
        etkin = min(k["K"], toplam)
        cikti.append(dict(id=s["id"], ad=s["ad"], gunluk_yer=gunluk, saatler=saatler, haftalik_yer=toplam, etkin=etkin, sigmayan=k["K"] - etkin,
                          ekip_saat=etkin * k["sure"] / 60, aksayan_gorev=[g["id"] for g in r["gorevler"] if g["durum"] == "acik"],
                          yakalanan=None if egri is None else {ad: egri[ad][etkin - 1] if etkin else 0 for ad in ("model", "kural")}))
    return cikti


# --- Arşiv özeti ------------------------------------------------------------

def arsiv_ozeti(k):
    """Maruziyet, sansür ve hız için yıllık güvenilirlik kesitinin (gecmis.py) aynı hesabı. Tarihler saate çevrilir.

    Yardımcı bilgidir, sıralamaya ve karara girmez. Kuralına uymayan araç özetten çıkar, kimliği ve nedeni yazılır. Hiç araç kalmazsa hız üretilmez.
    """
    birimler, disarida, saat = [], [], lambda g: None if g is None else 24 * g
    for no, a in enumerate(k["araclar"], 1):
        okuma, sayaclar = dict(a["okuma"]), [a["okuma"][0][1]] + [e["sayac"] for e in a["ariza"]]
        sinir = [a["giris"], *([k["dis"]] if a["giris"] < k["dis"] < a["cikis"] else []), a["cikis"]]
        neden = ("sinir" if any(g - 1 not in okuma for g in sinir) else  # Dönem sınırında sayaç yoksa maruziyet bölünemez, tahmin edilmez.
                 "cok_kayit" if len(a["ariza"]) + len(a["bakim"]) > 60 else "hizmetsiz" if any(y <= x for x, y in zip(sayaclar, sayaclar[1:])) else None)
        if neden is None:
            olaylar = [dict(tur="ariza", saat=saat(e["gun"]), sayac=e["sayac"], kayit=saat(e["teyit"] + 1),
                            onarim=None if e["donus"] is None else saat(min(e["acilis"], e["donus"] - 1)), donus=saat(e["donus"])) for e in a["ariza"]]
            olaylar += [dict(tur="bakim", saat=saat(e["gun"]), sayac=e["sayac"], donus=saat(e["donus"])) for e in a["bakim"]]
            # Kesitin 16 karakterlik kimliği yıllık kesite sığmaz. Sonuç grup düzeyindedir, sıra numarası yeter.
            b = dict(id=f"A{no}", grup=a["grup"], okumalar=[[saat(g), okuma[g - 1]] for g in sinir], olaylar=sorted(olaylar, key=lambda e: e["saat"]))
            try:
                birimler.append(gecmis.birim_oku(b, k["gruplar"], saat(k["dis"]), saat(k["son"])))
            except ValueError:
                neden = "kural"
        if neden:
            disarida.append(dict(arac=a["id"], neden=neden))
    egitim = dis = hiz = None
    if birimler:
        g = dict(asgari=5000, birimler=birimler)
        egitim, dis = (gecmis.donem(g, saat(x), saat(y), k["gruplar"]) for x, y in ((0, k["dis"]), (k["dis"], k["son"])))
        hiz = gecmis.kiyas(egitim, dis)
    al = "birim maruziyet ariza yinelenen sansur gec_kayit durum hiz hiz_aralik kullanilabilirlik onarim".split()
    sade = lambda d: d and {ad: {x: v[x] for x in al} for ad, v in d.items()}
    hepsi = lambda tur: sum(len(a[tur]) for a in k["araclar"])
    ariza = [e for a in k["araclar"] for e in a["ariza"]]
    beklenen = sum((a["cikis"] - a["giris"]) // 7 + 1 for a in k["araclar"])
    return dict(arac=len(k["araclar"]), sonradan_giren=sum(a["giris"] > 0 for a in k["araclar"]), ayrilan=sum(a["ayrildi"] for a in k["araclar"]),
                teyitli=len(ariza), teyitsiz=hepsi("teyitsiz"), bildirim=hepsi("bildirim"), gozlem=hepsi("gozlem"), bakim=hepsi("bakim"),
                is_emri_acik=sum(e["donus"] is None for e in ariza), gec_teyit=sum(e["teyit"] - e["gun"] >= 7 for e in ariza),
                okuma=hepsi("okuma"), okuma_eksik=max(0, beklenen - hepsi("okuma")),
                ozet=dict(durum="tam" if not disarida else "kismi" if birimler else "yok", alinan=len(birimler), disarida=disarida),
                egitim=sade(egitim), dis=sade(dis), sabit_hiz=hiz)


def on_kosul(k, arsiv):
    """PLAN §7 alanlarının dökümü. Alanlar dolu olsa bile sentetik kesit gerçek onay vermez."""
    n, o = arsiv["teyitli"], arsiv["ozet"]
    veri = [
        ("Tarihli arıza ve iş emri bağlantısı", "sentetik", f"{n} teyitli arızanın {n} tanesi iş emrine bağlı. {arsiv['teyitsiz']} teyitsiz kayıt arıza sayılmadı."),
        ("Çalışma maruziyeti", "sentetik" if o["durum"] == "tam" else "kismi",
         f"{arsiv['okuma']} sayaç okuması, haftalık düzene göre {arsiv['okuma_eksik']} eksik. {arsiv['arac']} aracın {o['alinan']} tanesinde dönem maruziyeti hesaplandı."),
        ("Onarım ve duruş", "sentetik", f"{n - arsiv['is_emri_acik']} kapalı, {arsiv['is_emri_acik']} açık iş emri."),
        ("Gözlem ve bildirim ayrımı", "sentetik", f"{arsiv['gozlem']} ölçülmüş gözlem, {arsiv['bildirim']} bildirim. Hiçbiri arıza sayılmaz."),
        ("Hat ve vardiya takvimi", "kismi", "Tek tip sentetik gün. Tatil, izin ve gerçek vardiya yok."),
        ("Tarihli görev, ihtiyaç saati ve uygunluk", "kismi", "Yalnız günlük örnek plan. Tarihe bağlı görev listesi yok."),
        ("Göreve tahsis ve gerçekleşme", "yok", "Hangi aracın hangi göreve çıktığı ve görevin sonucu yok."),
        ("Aracın hazır olma aralığı", "yok", "İnceleme gününde aracın sahada olduğu bilinmiyor."),
        ("İnceleme sonucu", "yok", "İncelenen araçta ne bulunduğu kaydı yok. Bulma başarısı ölçülemez."),
        ("Yatırım ön süresi ve yıllık bütçe", "yok", "Bu deney yatırım kararı vermez."),
    ]
    return dict(durum="acik", gercek_onay=False, neden="Veri sentetik. Bütün alanlar dolsa da gerçek onay yetkili gerçek kesit, saha ölçümü ve uzman kararı ister.",
                veri=[dict(alan=a, durum=d, bilgi=b) for a, d, b in veri],
                yetki=[dict(alan=BEYAN[ad], durum="yok" if v is None else "beyan", bilgi="Bekliyor" if v is None else v + " (doğrulanmadı)") for ad, v in k["beyan"].items()])


# --- Öneri: hangi araca, hangi saatte? --------------------------------------

DURUM = dict(model="model önde", kural="basit kural önde", esit="anlamlı fark yok", belirsiz="fark kesin değil", sinyalsiz="ikisi de rastgeleden ayrılmıyor", yetersiz="yeterli arıza yok")
KURULAMADI = dict(  # Model yoksa: başlık ve gerekçe.
    egitim_az=("model kurmaya yetecek arıza yok", "Eğitimde {n} teyitli arıza var, önceden konan alt sınır {alt}. Az olaydan kurulan risk sırası rastlantıyı ezberler."),
    ayar_bos=("ayar döneminde sıralanabilen araç yok", "Modelin cezası ve rakip kural ayar döneminde seçilir. O haftalarda işareti tam ve sonucu bilinen araç yok."),
    cozulemedi=("eğitim kayıtlarından risk modeli kurulamadı", "Eğitimde arızalı ve arızasız hafta birlikte yok veya hesap yakınsamadı."),
    dis_bos=("dış dönemde sınanabilen araç yok", "Kilitli dış dönemin hiçbir haftasında işareti tam ve sonucu bilinen araç yok. Model sınanamadı."))
BASLIK = dict(  # Araç önerilmediğinde: önce kıyas durumu, sonra eksik kalan dayanak.
    sinyalsiz="kayıtlar hangi aracın arızalanacağını göstermiyor", belirsiz="hangi sıranın daha iyi olduğu kesin değil",
    esit="iki sıra arasında anlamlı fark yok, basit kural rastgele seçimi kesin geçmiyor", yetersiz="dış dönemde yeterli arıza yok",
    yuzde="modelin sırası önde, ama risk yüzdesi dış dönemde tutmadı", puan="sıra rastgeleden iyi, ama ayrılan yerin karşılığı kesin değil",
    esik="bu hafta hiçbir araç risk eşiğini geçmiyor", arac="önümüzdeki hafta sıralanabilen araç yok")
INGILIZCE = dict(
    veri="the records cannot support a tested model", yer="the requested capacity does not fit the shifts", sinyalsiz="neither order clearly beats random choice",
    belirsiz="it is not conclusive which order is better", esit="the orders do not differ meaningfully and the simple rule does not clearly beat random choice",
    yetersiz="the later period holds too few failures", yuzde="the predicted risks did not match the later period", puan="the inspections do not clearly pay back under the assumed scores",
    esik="no vehicle exceeds the assumed risk threshold", arac="no vehicle can be ranked")


def yontem(s):
    """Hangi sıra denenebilir? Kıyas kesin sonuç vermeli ve o sıra rastgele seçimi kesin geçmeli. Belirsizlikte basit kurala da yönlendirilmez."""
    return s["durum"] if s["durum"] in ("model", "kural") else "kural" if s["durum"] == "esit" and s["destek"]["kural"] else None


def sec(k, kurulum, s, K, sira, riskler, kalibre, esik, yerler):
    """K kapasitede önümüzdeki haftanın inceleme kümesi ve saatleri. Basamaklardan biri tutmazsa küme boştur, kume_neden hangisi olduğunu yazar."""
    bos = lambda durum, neden, y=None: dict(durum=durum, yontem=y, kume=[], kume_neden=neden, atama=[])
    if kurulum["model"] is None:
        return bos("yetersiz", "veri")
    if K > len(yerler):
        return bos("sigmaz", "yer")
    d, y = s["durum"], yontem(s)
    if y is None:
        return bos(d, "sira")
    if y == "model" and kalibre != "tutarli":
        return bos(d, "yuzde", y)  # Yüzde tutmadıysa eşik kullanılamaz. Listenin tamamına yer yazmak da daha az dayanakla daha çok iş olurdu.
    if not s["karsilik"][y]["yeterli"]:
        return bos(d, "puan", y)
    aday = sira[y][:K]
    if not aday:
        return bos(d, "arac", y)
    kume = [a for a in aday if y == "kural" or riskler[a] >= esik]
    if not kume:
        return bos(d, "esik", y)
    return dict(durum=d, yontem=y, kume=kume, kume_neden=None, atama=[dict(arac=a, **yer) for a, yer in zip(kume, yerler)])


def tr(x, n=1):
    s = f"{abs(x):.{n}f}".replace(".", ",")
    return "−" + s if x < 0 and s.strip("0,") else s


def aralik_yaz(a, n=1):
    return "aralık kurulamadı" if a is None else f"{tr(a[0], n)} ile {tr(a[1], n)}"


def sirala_yaz(adlar):
    return adlar[0] if len(adlar) == 1 else ", ".join(adlar[:-1]) + " ve " + adlar[-1]


def hafta_metni(q, s, K, sigan, aday, riskler, esik, kal):
    """Önümüzdeki haftanın somut cümlesi. Küme boşsa araç adı geçmez, eksik kalan dayanak söylenir."""
    y, kume, yuzde = q["yontem"], q["kume"], lambda x: "%" + tr(100 * x)
    if kume:
        yer = [f"{x['arac']} ({x['gun']} {x['bas']}" + (f", risk {yuzde(riskler[x['arac']])})" if y == "model" else ")") for x in q["atama"]]
        metin, kalan, alti = f"Yer ayırmayı deneyin: {sirala_yaz(yer)}.", K - len(kume), [a for a in aday if a not in kume]
        if kalan:
            metin += f" Kapasitedeki diğer {kalan} yeri boş bırakın: " + (f"sıradaki araçların riski {yuzde(esik)} eşiğinin altında, en yükseği {yuzde(riskler[alti[0]])}." if alti else "sıralanabilen başka araç yok.")
        else:
            metin += f" Kapasitedeki {K} yerin hepsi dolu." if K > 1 else ""
        if y == "kural":
            r = s["karsilik"]["kural"]
            metin += f" Kural araç başına risk vermez. Dayanağı listenin bütünüdür: dış dönemde 100 incelemede {tr(r['yakalama_100'])} arıza ({aralik_yaz(r['aralik'])}), gereken {tr(r['gereken_100'])}."
        return metin
    metin = "Bu hafta hiçbir araca yer yazılmadı" + (f", haftadaki {sigan} inceleme yeri boş." if sigan else ".")
    if q["kume_neden"] == "yuzde":
        metin += f" Dış dönemde {tr(kal['beklenen'])} arızalı araç-hafta bekleniyordu, {kal['arizali']} gerçekleşti. " + ("Yüzde tutmadığı" if kal["durum"] == "sapma" else "Yüzdenin tuttuğu gösterilemediği") + " için risk eşiği kullanılamaz."
    elif q["kume_neden"] == "puan":
        r = s["karsilik"][y]
        metin += " Dış dönemde eşiği geçen araç hiç olmadı, eşik sınanamadı." if r["yakalama_100"] is None else (
            f" Bu yolla dış dönemde 100 incelemede {tr(r['yakalama_100'])} arıza yakalandı (aralık {aralik_yaz(r['aralik'])}). Varsayılan puan en az {tr(r['gereken_100'])} istiyor.")
    elif q["kume_neden"] == "esik":
        metin += f" En yüksek risk {yuzde(riskler[aday[0]])}, eşik {yuzde(esik)}."
    elif q["kume_neden"] == "arac":
        metin += " Araçlar onarımda, yeni gelmiş, filodan ayrılmış veya kaydı eksik."
    return metin


def alternatif(ad, s, y, kume):
    if y is None:
        return "Bu kayıt bugünkü planınızı değiştirmek için dayanak vermiyor. Yeni haftalar birikince aynı eşiklerle yeniden kıyaslayın."
    if not kume:  # Boş küme, öteki sıraya geçmek için gerekçe değildir.
        return f"Basit kurala geçmek de önerilmiyor: “{ad}” kuralı kıyasta modelin gerisinde kaldı." if y == "model" else "Modele geçmek de önerilmiyor: bu kuraldan iyi olduğu gösterilemedi."
    if y == "kural":
        return "Bu kural kullanılamazsa yerine önerilecek, ondan iyi olduğu gösterilmiş bir sıra yok."
    if not s["destek"]["kural"]:
        return f"Model kullanılamazsa yerine geçecek sınanmış bir sıra yok: “{ad}” kuralı rastgele seçimi kesin geçemedi."
    if not s["karsilik"]["kural"]["yeterli"]:  # Kendi başına önerilemeyen sıra yedek diye de gösterilmez.
        return f"Model kullanılamazsa öneri de kalkar: “{ad}” kuralı rastgele seçimi kesin geçti, ama doldurduğu yerlerin karşılığı varsayılan puanla kesin değil."
    return f"Model kullanılamazsa yedek sıra “{ad}” kuralıdır: rastgele seçimi kesin geçti, aynı kapasiteyle {s['kural']['yakalanan']} arıza listeledi ve ayrılan yerin karşılığını verdi."


def degistiren(k, s, q, K, secimler, kiyaslar, yuk, aday, riskler):
    """Kararı değiştiren eşikler, başka kapasiteler ve kaynak kayıpları. Yalnız kayıttaki sayılardan kurulur."""
    u, d, y, kume, satir = k["karar"], q["durum"], q["yontem"], q["kume"], []
    esik, alt, r = u["asgari_fark_100"], s["aralik"][0] if s["aralik"] else None, s["sansa_gore"]
    if d == "model":
        satir.append(f"Aranan en küçük fark 100 incelemede {esik} yerine {tr(alt)} arızayı aşarsa model artık önerilmez.")
    elif d == "belirsiz":
        satir.append("Fark eşiği sıfıra inse de model öne geçmez: aralık sıfırı içeriyor." if alt <= 0 else
                     f"Fark eşiği 100 incelemede {esik} yerine {tr(alt)} arızanın altına inerse model öne geçer." if s["destek"]["model"] else
                     "Modelin öne geçmesi için rastgele seçimi de kesin geçmesi gerekir.")
    elif d == "esit" and y is None:
        satir.append(f"Basit kural rastgele seçimi kesin geçerse onun sırası denenebilir. Şimdi 100 incelemede fark {aralik_yaz(r['kural']['aralik'])}.")
    elif d == "sinyalsiz":
        satir.append(f"Sıralardan biri rastgele seçimi kesin geçerse sonuç değişir. 100 incelemede şimdiki farklar: model {aralik_yaz(r['model']['aralik'])}, kural {aralik_yaz(r['kural']['aralik'])}.")
    elif d == "yetersiz":
        satir.append(f"Dış dönemde görülebilir arıza {u['asgari_olay_dis']} sınırını geçerse ve aralık kurulabilirse kıyas yapılır.")
    if y == "model" and q["kume_neden"] in (None, "esik"):  # Eşik yalnız dayanağı varken karar değiştirir.
        kat, alti = u["yakalama_degeri"] / u["inceleme_yuku"], [a for a in aday if a not in kume and riskler[a] > 0]
        parca = ([f"{tr(1 / riskler[alti[0]])} katını geçerse {alti[0]} da eşiği aşar"] if alti else []) + ([f"{tr(1 / riskler[kume[-1]])} katının altına inerse {kume[-1]} eşiğin altında kalır"] if kume else [])
        if parca:
            satir.append(f"Bir yakalamanın değeri bir incelemenin {tr(kat)} katı varsayıldı. {', '.join(parca)}.")
    for x in kiyaslar:
        if x["kapasite"] != K:
            n = len(secimler[x["kapasite"]]["kume"])
            satir.append(f"Kapasite haftada {x['kapasite']} olursa: " + ("vardiyaya sığmıyor." if x["durum"] is None else
                         f"{DURUM[x['durum']]} (model {x['model']['yakalanan']}, kural {x['kural']['yakalanan']} arıza), " + (f"öneri {n} araç." if n else "öneri yok.")))
    buyuk = next((x for x in kiyaslar if x["kapasite"] > K and x["durum"] is not None), None)
    if buyuk and d == "model":
        ek, pay = buyuk["model"]["yakalanan"] - s["model"]["yakalanan"], buyuk["model"]["inceleme"] - s["model"]["inceleme"]
        satir.append(f"Yerlerin tamamı modelle doldurulsaydı {K} yerine {buyuk['kapasite']} inceleme, {pay} ek incelemeyle {ek} ek arıza listelerdi. " + (
            "Ek kapasite bu dönemde karşılık vermiyor." if ek <= 0 else f"Karşılığını vermesi için bir yakalama bir incelemenin {tr(pay / ek)} katı değerli olmalı."))
    for x in yuk[1:]:
        if x["haftalik_yer"] < K:
            n, yer = len(kume), x["haftalik_yer"]
            satir.append(f"{x['ad']}: haftada {yer} inceleme yeri kalıyor" + ("." if not n else f", önerilen {n} aracın {n - yer} tanesi açıkta kalır." if yer < n else
                         f". Öneri sığıyor, ilk yer {HAFTA_GUNU[k['gunler'][0]]} {x['saatler'][0]}."))
    return satir


def metinler(k, kurulum, secimler, kiyaslar, yuk, K, sira, riskler, kal, esik):
    """Bir kapasitenin başlığı, haftası, gerekçesi, yedeği ve kararı değiştirenleri. Karar burada verilmez, sec() sonucunu anlatır."""
    q, u, ad, sigan = secimler[K], k["karar"], KURAL[kurulum["kural"]].lower(), yuk[0]["haftalik_yer"]
    s = next((x for x in kiyaslar if x["kapasite"] == K), None)
    ortak = dict(bos_yer=None if K > sigan else K - len(q["kume"]), saha_karari=None)
    if q["kume_neden"] == "veri":
        neden, gerekce = KURULAMADI[kurulum["neden"]]
        return dict(ortak, baslik="Öneri yok: " + neden, hafta=hafta_metni(q, s, K, sigan, [], riskler, esik, kal), gerekce=gerekce.format(n=min(kurulum["on_olay"], kurulum["egitim_olay"]), alt=u["asgari_olay_egitim"]),
                    alternatif=alternatif(ad, s, None, []), degistiren=[f"Teyitli arıza {u['asgari_olay_egitim']} sınırını geçerse deney yeniden kurulabilir. Bildirim bu sayıya girmez." if kurulum["neden"] == "egitim_az" else
                                                                    "Eksik gözlem ve sayaç kayıtları tamamlanırsa deney yeniden kurulabilir."])
    if q["kume_neden"] == "yer":
        return dict(ortak, baslik=f"Öneri yok: haftada {K} inceleme vardiyaya sığmıyor", hafta=hafta_metni(q, s, K, sigan, [], riskler, esik, kal),
                    gerekce=f"Günlük plandan sonra haftada {sigan} inceleme yeri kalıyor.", alternatif="Daha küçük bir kapasite seçin." if sigan else "Önce vardiya veya hatta yer açılmalı.", degistiren=[])
    a, b, n, aday = s["model"], s["kural"], len(q["kume"]), sira[q["yontem"] or "model"][:K]
    gerekce = (f"Sabit kapasite kıyası: kilitli dış dönemde iki sıra da haftada en çok {K}, toplam {a['inceleme']} inceleme kullandı. Görülebilir {a['yakalanan'] + a['kacan']} arızadan model {a['yakalanan']}, "
               f"“{ad}” kuralı {b['yakalanan']} tanesini listeye aldı, rastgele seçimden beklenen {tr(s['rastgele'])}. Sonucu bilinmeyen inceleme modelde {a['bilinmeyen']}, kuralda {b['bilinmeyen']}. "
               f"100 inceleme başına fark {tr(s['fark_100'])} arıza, aralık {aralik_yaz(s['aralik'])}.")
    if q["yontem"]:
        r = s["karsilik"][q["yontem"]]
        if r["yakalama_100"] is not None:
            gerekce += (f" Öneri yolu aynı dönemde {r['inceleme']} inceleme kullandı: 100 incelemede {tr(r['yakalama_100'])} arıza, aralık {aralik_yaz(r['aralik'])}, gereken {tr(r['gereken_100'])}.")
    baslik = ("Öneri yok: " + BASLIK[q["durum"] if q["kume_neden"] == "sira" else q["kume_neden"]] if not n else
              f"Önümüzdeki hafta {q['kume'][0]} için inceleme ayırmayı deneyin" if n == 1 else f"Önümüzdeki hafta {n} araca inceleme ayırmayı deneyin")
    if q["kume_neden"] == "yuzde" and kal["durum"] != "sapma":
        baslik = "Öneri yok: modelin sırası önde, ama risk yüzdesinin tuttuğu gösterilemedi"
    return dict(ortak, baslik=baslik, hafta=hafta_metni(q, s, K, sigan, aday, riskler, esik, kal), gerekce=gerekce, alternatif=alternatif(ad, s, q["yontem"], q["kume"]),
                degistiren=degistiren(k, s, q, K, secimler, kiyaslar, yuk, aday, riskler))


# --- Deney ------------------------------------------------------------------

def ufuk_sinamasi(k, tablo, H, m, sigan):
    """Bir ufuk için kurulum ve dış dönem. Son haftalar olgunlaşma süresi dolmadığı için ölçülmez."""
    kurulum, haftalar = kur(k, tablo, H), olgun(k, H, k["dis"], k["son"])
    D = Donem(k, tablo, H, haftalar, k["son"])
    if kurulum["model"] and all(r is None for r in D.pencere.values()):
        kurulum = dict(kurulum, model=None, neden="dis_bos")  # Sınanamayan model kullanılmaz.
    kural_s = {t: kural_sirasi(kurulum["kural"], uygunlar(tablo, t)) for t in range(k["dis"], k["son"] + 1, 7)}
    model_s = {t: model_sirasi(kurulum["model"], uygunlar(tablo, t)) for t in kural_s} if kurulum["model"] else None
    dar = lambda s: {t: s[t] for t in haftalar}
    kiyaslar = [kiyasla(k, D, dar(model_s), dar(kural_s), K, m) if K <= sigan else dict(kapasite=K, durum=None) for K in k["secenekler"]] if model_s else []
    return kurulum, D, model_s, kural_s, kiyaslar


def kontrol_ufku(k, tablo, m, sigan):
    """İkinci ufuk yalnız kıyas içindir, öneriye girmez. Yetersizse ana sonucu durdurmaz, nedeni yazılır."""
    H = k["H2"]
    r = dict(ufuk_gun=7 * H, neden="Bu ufukla ayar veya dış dönemde yeterli olgun hafta kalmıyor.", kural=None, hafta=0, olay=0, arizali_pencere=0, kiyas=None)
    if len(olgun(k, H, k["ayar"], k["dis"])) < 4 or len(olgun(k, H, k["dis"], k["son"])) < 8:
        return r
    kurulum, D, _, _, kiyaslar = ufuk_sinamasi(k, tablo, H, m, sigan)
    s = next((x for x in kiyaslar if x["kapasite"] == k["K"] and x["durum"]), None)
    return dict(r, neden=None if s else "Bu ufukla model kurulamadı veya kapasite sığmıyor.", kural=kurulum["kural"], hafta=len(D.haftalar), olay=len(D.gorulebilir),
                arizali_pencere=sum(bool(x) for x in D.pencere.values()), kiyas=s)


def deney(veri):
    """Bütün hesap. Girdiyi değiştirmez, saat ve makine bilgisi üretmez."""
    k = oku(veri)
    tablo = tablo_kur(k)
    gun = lambda g: (k["tarih"] + timedelta(days=g)).isoformat()
    yerler = hafta_yerleri(k)
    sigan = len(yerler)
    m = max(1, sum(K <= sigan for K in k["secenekler"]))
    kurulum, D, model_s, kural_s, kiyaslar = ufuk_sinamasi(k, tablo, k["H"], m, sigan)
    model, H, esik = kurulum["model"], k["H"], k["karar"]["inceleme_yuku"] / k["karar"]["yakalama_degeri"]
    dis = [t for t in kural_s if t < k["son"]]
    egri = None if not model else dict(kapasite=list(range(1, EGRI + 1)), rastgele=[fsum(D.rastgele(K).values()) for K in range(1, EGRI + 1)], **{
        ad: [len(D.yakalanan(ilk({t: s[t] for t in D.haftalar}, K))) for K in range(1, EGRI + 1)] for ad, s in (("model", model_s), ("kural", kural_s))})
    # Karar anı denetimi: gelecekte öğrenilen her kayıt sahteyle değiştirilir, işaretler aynı kalmalı.
    denenen = [(a, t, r) for t in kural_s for a, *r in tablo[t]]
    sizinti = sum(isaret(zehirle(a, t), t) != tuple(r) for a, t, r in denenen)
    gerekli(not sizinti, "Karar anında gelecek bilgisi kullanıldı.")
    # Sayfadaki bütün haftalar: karar anındaki bilgi ile sonradan gerçekleşen ayrı alanlardadır.
    haftalar = [hafta_kaydi(k, tablo[t], t, D, model, model_s and model_s[t], kural_s[t], gun) for t in kural_s]
    sira = dict(model=model_s[k["son"]] if model else [], kural=kural_s[k["son"]])
    riskler, kal, donemler, gruplar = {a["id"]: a["risk"] for a in haftalar[-1]["arac"]}, None, [], []
    if model:
        kal = kalibrasyon(k, D, tablo, model, model["pozitif"] / model["satir"])
        risk_t = {t: {a["id"]: risk(model, x) for a, x in uygunlar(tablo, t)} for t in D.haftalar}
        for s in kiyaslar:
            if s["durum"]:
                A, B = (ilk({t: x[t] for t in D.haftalar}, s["kapasite"]) for x in (model_s, kural_s))
                s["karsilik"] = dict(model=karsilik(k, D, {t: {a for a in v if risk_t[t][a] >= esik} for t, v in A.items()}, m, "model", s["kapasite"]), kural=karsilik(k, D, B, m, "kural", s["kapasite"]))
        A, B = ({e["id"] for e in D.yakalanan(ilk({t: x[t] for t in D.haftalar}, k["K"]))} for x in (model_s, kural_s))
        parca, n = lambda olay: dict(olay=len(olay), model=sum(e["id"] in A for e in olay), kural=sum(e["id"] in B for e in olay)), D.hafta_sayisi
        donemler = [dict(bas=gun(k["dis"] + 7 * (i * n // 4)), bit=gun(k["dis"] + 7 * ((i + 1) * n // 4) - 1), **parca([e for e in D.gorulebilir if i * n // 4 <= e["hafta"] < (i + 1) * n // 4])) for i in range(4)]
        gruplar = [dict(ad=ad, **parca([e for e in D.gorulebilir if e["grup"] == g])) for g, ad in k["gruplar"].items()]
    yuk, arsiv = is_yuku(k, egri), arsiv_ozeti(k)
    secimler = {K: sec(k, kurulum, next((s for s in kiyaslar if s["kapasite"] == K), None), K, sira, riskler, kal and kal["durum"], esik, yerler) for K in k["secenekler"]}
    kararlar = [dict(kapasite=K, **q, **metinler(k, kurulum, secimler, kiyaslar, yuk, K, sira, riskler, kal, esik)) for K, q in secimler.items()]
    sonuc = next(x for x in kararlar if x["kapasite"] == k["K"])
    atama_hatasi = sum(len(set(q["kume"])) != len(q["kume"]) or [x["arac"] for x in q["atama"]] != q["kume"] or len(q["kume"]) > min(q["kapasite"], sigan)
                       or len({(x["gun_no"], x["bas"], x["hat"]) for x in q["atama"]}) != len(q["kume"]) or bool(q["kume"]) == bool(q["kume_neden"]) for q in kararlar)
    gerekli(not atama_hatasi, "Önerinin yer ataması tutarsız.")
    listeler = [s[t][:min(K, sigan)] for s in (model_s, kural_s) if s for t in s for K in k["secenekler"]]
    out = dict(
        protokol=dict(donem={ad: gun(g) for ad, g in (("bas", 0), ("ayar", k["ayar"]), ("dis", k["dis"]), ("son", k["son"]))}, ufuk_gun=7 * H, olgunluk_gun=k["olgunluk"],
                      egitim_son_pencere=gun(k["dis"] - k["olgunluk"]), ayar_hafta=kurulum["ayar_hafta"], ayar_olay=kurulum["ayar_olay"], egitim_pencere=kurulum["egitim_satir"],
                      egitim_olay=kurulum["egitim_olay"], on_egitim_olay=kurulum["on_olay"], dis_hafta=len(D.haftalar), olgunlasmayan_hafta=len(dis) - len(D.haftalar),
                      cezalar=[dict(ceza=c, ayar_log_kayip=v) for c, v in kurulum["cezalar"].items()],
                      kurallar=[dict(id=ad, ad=KURAL[ad], ayar_yakalanan=v) for ad, v in kurulum["kurallar"].items()], secilen_kural=kurulum["kural"], esik_risk=esik, birlikte=m, blok_hafta=BLOK,
                      **k["karar"]),
        model=None if not model else dict(surum=SURUM, donma=gun(k["dis"]), ceza=model["ceza"], sabit=model["sabit"], pencere=model["satir"], arizali_pencere=model["pozitif"],
                                          isaretler=[dict(id=ad, ad=ISARET_AD[ad], agirlik=w, ort=o, sapma=s, kat=exp(w)) for ad, w, o, s in
                                                     zip(ISARET, model["agirlik"], model["ort"], model["sapma"])]),
        dis=dict(bas=gun(D.haftalar[0]), bit=gun(D.haftalar[-1] + 7 * H - 1), olay=len(D.olaylar), gorulebilir=len(D.gorulebilir),
                 kapsam_disi={ad: sum(not e["kapsayan"] and e["neden"] == ad for e in D.olaylar) for ad in NEDEN}, gizli_arizali=D.gizli_arizali, pencere=len(D.pencere),
                 arizali_pencere=sum(bool(r) for r in D.pencere.values()), sonucu_bilinmeyen=sum(r is None for r in D.pencere.values()),
                 degerlendirilemeyen={ad: sum(n == ad for t in D.haftalar for _, n, *_ in tablo[t]) for ad in NEDEN}),
        kiyas=kiyaslar, egri=egri, is_yuku=yuk, arsiv=arsiv, on_kosul=on_kosul(k, arsiv), karar=sonuc, kararlar=kararlar, kalibrasyon=kal, donemler=donemler, gruplar=gruplar,
        ufuk_kontrol=kontrol_ufku(k, tablo, m, sigan) if model and k["H2"] else None, haftalar=haftalar,
        gelecek=dict(bas=gun(k["son"]), bit=gun(k["son"] + 7 * H - 1), kapasite=k["K"], kiyas_sirasi=dict(oneri=False, **{ad: s[:k["K"]] for ad, s in sira.items()}), yerler=yerler, sure_dk=k["sure"]),
        denetim=dict(karar_ani_satiri=len(denenen), sizinti=sizinti, secim=len(listeler), kapasite_asimi=sum(len(x) > sigan for x in listeler),
                     cift_arac=sum(len(set(x)) != len(x) for x in listeler), atama=sum(len(q["atama"]) for q in kararlar), atama_hatasi=atama_hatasi, sigan_yer=sigan),
        emniyet="bekliyor", sinirlar=list(SINIRLAR), adlar=dict(isaret=ISARET_AD, neden=NEDEN, kural=KURAL, grup=k["gruplar"], durum=DURUM, arsiv=ARSIV_NEDEN), ozet_en=ozet_en(k, sonuc, kiyaslar, D))
    if model:
        out["model"]["kimlik"] = digest(yuvarla_derin(out["model"]))
    return yuvarla_derin(out)


def ozet_en(k, q, kiyaslar, D):
    s = next((x for x in kiyaslar if x["kapasite"] == k["K"] and x["durum"]), None)
    metin = "This offline synthetic trial compares an explainable risk model with a simple ordering rule at a fixed weekly inspection capacity, then decides separately whether any vehicle deserves a slot next week. "
    if s:
        metin += (f"In a locked later period of {len(D.haftalar)} weeks with up to {k['K']} inspections a week, the model listed {s['model']['yakalanan']} and the rule {s['kural']['yakalanan']} "
                  f"of {len(D.gorulebilir)} observable failures. ")
    n = len(q["kume"])
    metin += (f"Suggested trial for next week: {', '.join(q['kume'])}, leaving {k['K'] - n} of {k['K']} slots empty." if n else
              "No vehicle is suggested: " + INGILIZCE[q["durum"] if q["kume_neden"] == "sira" else q["kume_neden"]] + ".")
    return metin + " Nobody inspected these vehicles, so a listed failure is not a prevented failure. This is not a site, safety or maintenance approval."


def hafta_kaydi(k, satirlar, t, D, model, model_s, kural_s, gun):
    H = 7 * k["H"]
    durum = "gelecek" if t == k["son"] else "olculdu" if t in D.uygun else "olgunlasmadi"
    yer = lambda s, a: s.index(a) + 1 if s and a in s else None
    arac = []
    for a, neden, x, iz in satirlar:
        r = None if durum == "gelecek" else gerceklesen(a, t, t + H, k["son"])
        arac.append(dict(id=a["id"], grup=a["grup"], neden=neden, x=x and list(x), risk=risk(model, x) if model and x else None, katki=[round(c, 3) for c in katkilar(model, x)] if model and x else None,
                         model=yer(model_s, a["id"]), kural=yer(kural_s, a["id"]), iz={ad: gun(v) if ad.endswith("_gun") else v for ad, v in iz.items() if v != []},
                         sonuc=None if r is None else [[e["id"], gun(e["gun"]), gun(e["teyit"]), e["is_emri"]] for e in r]))
    return dict(tarih=gun(t), bit=gun(t + H - 1), durum=durum, arac=arac)


def yuvarla_derin(v):
    if isinstance(v, dict):
        return {k: yuvarla_derin(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [yuvarla_derin(x) for x in v]
    return yuvarla(v) if isinstance(v, float) else v

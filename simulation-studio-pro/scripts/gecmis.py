"""Sentetik arıza kesiti: çalışma maruziyeti, sansür, açık onarım ve ayrı dış dönem.

İki saat ayrı tutulur. Takvim saati duruş ve kullanılabilirlik içindir. Hizmet sayacı yalnız lokomotif
çalışırken artar ve arıza hızının tek paydasıdır. Bildirim adedi hiçbir hıza girmez.
Eğitim dönemi yalnız kesim saatine kadar kayda girmiş bilgiyi görür.
"""
from bisect import bisect_left
from collections import Counter
import re

from aralik import poisson, sonraki_aralik, sonraki_kayip, yuvarla
from horizon import gerekli
from rota import alanlar, dizi, tam

KIMLIK = re.compile(r"[A-Z][A-Z0-9-]{0,11}")
SAAT_SINIRI = 1_000_000
ALAN = dict(ariza="tur saat sayac kayit onarim donus", bakim="tur saat sayac donus", bildirim="tur saat")


def saat(v, alt=0, ust=SAAT_SINIRI):
    return tam(v, alt, ust, "Kesit saati")


def birim_oku(b, gruplar, kesim, son):
    alanlar(b, "id grup okumalar olaylar")
    gerekli(type(b["id"]) is str and KIMLIK.fullmatch(b["id"]), "Birim kimliği geçersiz.")
    gerekli(type(b["grup"]) is str and b["grup"] in gruplar, "Birimin grubu tanımsız.")
    okumalar = []
    for o in dizi(b["okumalar"], 2, 3):
        dizi(o, 2, 2)
        okumalar.append((saat(o[0], 0, son), saat(o[1])))
    gir, cik = okumalar[0][0], okumalar[-1][0]
    gerekli([t for t, _ in okumalar] == ([gir, kesim, cik] if gir < kesim < cik else [gir, cik]) and gir < cik,
            "Sayaç giriş, kesim ve çıkış anında okunmalı.")
    noktalar, olaylar, hazir, son_sayac = list(okumalar), [], gir, okumalar[0][1]
    for e in dizi(b["olaylar"], 0, 60):
        tur = e.get("tur") if type(e) is dict else None
        gerekli(type(tur) is str and tur in ALAN, "Olay türü ariza, bakim veya bildirim olmalı.")
        alanlar(e, ALAN[tur])
        t = saat(e["saat"], gir, cik - 1)
        if tur == "bildirim":
            olaylar.append(dict(tur=tur, saat=t))
            continue
        gerekli(t >= hazir, "Duruşlar sıralı olmalı ve çakışmamalı.")
        s = saat(e["sayac"])
        acik = e["donus"] is None
        gerekli(tur == "ariza" or not acik, "Planlı bakımın dönüş saati gerekli.")
        donus = None if acik else saat(e["donus"], t + 1, cik)
        satir = dict(tur=tur, saat=t, sayac=s, donus=donus)
        if tur == "ariza":
            gerekli(s > son_sayac, "Her arızadan önce pozitif hizmet gerekir.")
            satir["kayit"] = saat(e["kayit"], t)
            gerekli(e["onarim"] is not None or acik, "Biten onarımın başlangıcı gerekli.")
            satir["onarim"] = None if e["onarim"] is None else saat(e["onarim"], t, cik if acik else donus - 1)
            son_sayac = s
        olaylar.append(satir)
        noktalar += [(t, s), (cik if acik else donus, s)]
        hazir = cik + 1 if acik else donus
    noktalar.sort()
    gerekli(all(0 <= s2 - s1 <= t2 - t1 for (t1, s1), (t2, s2) in zip(noktalar, noktalar[1:])),
            "Sayaç geriye gidemez, duruşta artamaz ve takvimden hızlı ilerleyemez.")
    return dict(id=b["id"], grup=b["grup"], okumalar=okumalar, olaylar=olaylar)


def oku(veri, gruplar):
    """Kesit sözleşmesini doğrula. Yanıltıcı olabilecek kaydı düzeltmez, reddeder."""
    alanlar(veri, "kesim son asgari_maruziyet birimler")
    son = saat(veri["son"], 2)
    kesim = saat(veri["kesim"], 1, son - 1)
    birimler = [birim_oku(b, gruplar, kesim, son) for b in dizi(veri["birimler"], 1, 40)]
    gerekli(len({b["id"] for b in birimler}) == len(birimler), "Yinelenen birim.")
    return dict(kesim=kesim, son=son, asgari=saat(veri["asgari_maruziyet"], 1), birimler=birimler)


def birim_donemi(b, bas, son):
    """Bir birimin [bas, son) penceresi. son anında henüz bilinmeyen kayıt kullanılmaz."""
    okuma = dict(b["okumalar"])
    a, z = max(bas, b["okumalar"][0][0]), min(son, b["okumalar"][-1][0])
    if a >= z:
        return None
    r = dict(id=b["id"], grup=b["grup"], maruziyet=okuma[z] - okuma[a], takvim=z - a, ariza=0, bildirim=0,
             durus_ariza=0, durus_bakim=0, devreden=0, gec_kayit=0, aralar=[], onarimlar=[])
    yenileme = b["okumalar"][0][1]  # İlk arızaya kadar aralık gözlem başından sayılır.
    giris = lambda: max(0, okuma[a] - yenileme)  # Dönem başladığında aralığın yaşı.
    for e in b["olaylar"]:
        t, ariza = e["saat"], e["tur"] == "ariza"
        if e["tur"] == "bildirim":
            r["bildirim"] += a <= t < z
            continue
        if t >= z or ariza and e["kayit"] > son:
            continue  # Kaydı sonradan giren arıza kesim anında bilinmiyordu. Eğitim onu göremez.
        if ariza:
            r["gec_kayit"] += t < a < e["kayit"]
            if t >= a:
                r["ariza"] += 1
                r["aralar"].append((giris(), e["sayac"] - yenileme, True))
            yenileme = e["sayac"]
        bitti = e["donus"] is not None and e["donus"] <= z
        bit = e["donus"] if bitti else z
        if bit <= a:
            continue
        r["durus_" + e["tur"]] += bit - max(a, t)
        if ariza and t < a:
            r["devreden"] += 1  # Önceki dönemin arızası. Yeni arıza veya yeni onarım süresi sayılmaz.
        elif ariza:
            r["onarimlar"].append((bit - t, bitti))
    if okuma[z] > max(yenileme, okuma[a]):
        r["aralar"].append((giris(), okuma[z] - yenileme, False))
    return r


def tablo(araliklar):
    """Geç girişli yaşam tablosu. Aralık: (dönem başındaki yaş, bitiş yaşı, arızayla mı bitti).

    t yaşının risk kümesi, girişi t'den küçük ve bitişi t'den küçük olmayan aralıklardır. Aynı yaşta sansürlenen
    kümededir. Sayaç tam saattir: dönem başındaki okumayla arızalanan, o saatin kümesinde sayılır.
    """
    girisler = sorted(min(g, c - oldu) for g, c, oldu in araliklar)
    cikislar = sorted(c for _, c, _ in araliklar)
    arizali, hepsi = Counter(c for _, c, oldu in araliklar if oldu), Counter(cikislar)
    sagkalim, satirlar = 1.0, []
    for t in sorted(hepsi):
        risk = bisect_left(girisler, t) - bisect_left(cikislar, t)
        sagkalim *= (risk - arizali[t]) / risk
        satirlar.append(dict(saat=t, risk=risk, ariza=arizali[t], sansur=hepsi[t] - arizali[t], sagkalim=sagkalim))
    return satirlar


def medyan(yasam):
    return next((s["saat"] for s in yasam if s["sagkalim"] <= .5 + 1e-12), None)


def topla(satirlar, asgari):
    """Bir grubun dönem özeti. Payda eksikse hız üretmez."""
    t = {k: sum(r[k] for r in satirlar) for k in ("maruziyet", "takvim", "ariza", "bildirim", "durus_ariza",
                                                  "durus_bakim", "devreden", "gec_kayit")}
    n, h = t["ariza"], t["maruziyet"]
    onarim = [x for r in satirlar for x in r["onarimlar"]]
    kapali, acik = [s for s, bitti in onarim if bitti], [s for s, bitti in onarim if not bitti]
    yasam = tablo([x for r in satirlar for x in r["aralar"]])
    ayakta = t["takvim"] - t["durus_ariza"] - t["durus_bakim"]
    return dict(
        **t, birim=len(satirlar), arizali_birim=sum(r["ariza"] > 0 for r in satirlar),
        yinelenen=n - sum(r["ariza"] > 0 for r in satirlar), sansur=sum(not oldu for r in satirlar for *_, oldu in r["aralar"]),
        durum="yok" if not h else "yetersiz" if h < asgari else "yeterli",
        hiz=yuvarla(10000 * n / h) if h else None,
        hiz_aralik=yuvarla([10000 * v / h for v in poisson(n)]) if h else None,
        kullanilabilirlik=yuvarla(ayakta / t["takvim"]) if t["takvim"] else None,
        arizasiz_pay=yuvarla(ayakta / (ayakta + t["durus_ariza"])) if ayakta + t["durus_ariza"] else None,
        onarim=dict(kapali=len(kapali), acik=len(acik),
                    kapali_ortalama=yuvarla(sum(kapali) / len(kapali)) if kapali else None,
                    alt_ortalama=yuvarla(sum(kapali + acik) / len(onarim)) if onarim else None,
                    medyan=medyan(tablo([(0, s, bitti) for s, bitti in onarim])) if onarim else None),
        yasam=[dict(s, sagkalim=yuvarla(s["sagkalim"])) for s in yasam])


def donem(k, bas, son, gruplar):
    satirlar = [r for b in k["birimler"] if (r := birim_donemi(b, bas, son))]
    return {g: topla([r for r in satirlar if r["grup"] == g], k["asgari"]) for g in gruplar}


def kiyas(egitim, dis):
    """Eğitim hızından beklenen dış dönem sayısı. Basit kıyas, bütün gruplara tek ortak hızdır."""
    n, h = (sum(egitim[g][a] for g in egitim) for a in ("ariza", "maruziyet"))
    satirlar, kayip = {}, dict(grup=0.0, ortak=0.0)
    for g, e in egitim.items():
        d = dis[g]
        az, bos = e["durum"] != "yeterli", not d["maruziyet"]
        if az or bos:
            satirlar[g] = dict(durum="kiyaslanmadi", neden="ikisi" if az and bos else "egitim" if az else "dis_donem",
                               beklenen=None, aralik=None, gozlenen=d["ariza"])
            continue
        aralik = sonraki_aralik(e["ariza"], e["maruziyet"], d["maruziyet"])
        satirlar[g] = dict(durum="icinde" if aralik[0] <= d["ariza"] <= aralik[1] else "disinda", neden=None, aralik=aralik,
                           beklenen=yuvarla(e["ariza"] / e["maruziyet"] * d["maruziyet"]), gozlenen=d["ariza"])
        kayip["grup"] += sonraki_kayip(e["ariza"], e["maruziyet"], d["maruziyet"], d["ariza"])
        kayip["ortak"] += sonraki_kayip(n, h, d["maruziyet"], d["ariza"])
    sayi = sum(s["durum"] != "kiyaslanmadi" for s in satirlar.values())
    return dict(gruplar=satirlar, kiyaslanan=sayi, kayip={k: yuvarla(v) for k, v in kayip.items()} if sayi else None)


def incele(veri, varsayim):
    """varsayim: grup -> 10.000 hizmet saatinde varsayılan arıza. Kesit bu sayıyı değiştirmez, yalnız yanına yazılır."""
    k = oku(veri, varsayim)
    egitim, dis = donem(k, 0, k["kesim"], varsayim), donem(k, k["kesim"], k["son"], varsayim)
    destek = {}
    for g, v in varsayim.items():
        e = egitim[g]
        destek[g] = "kesit_yetersiz" if e["durum"] != "yeterli" else (
            "aralikta" if e["hiz_aralik"][0] <= v <= e["hiz_aralik"][1] else "aralik_disi")
    return dict(kesim=k["kesim"], son=k["son"], asgari_maruziyet=k["asgari"], egitim=egitim, dis_donem=dis,
                kiyas=kiyas(egitim, dis), varsayim=dict(varsayim), destek=destek)

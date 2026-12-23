"""Ortak kaynak deneyinin karar katmanı: eşlenmiş senaryolar, kaynak sınamaları, neden zinciri ve koşullu öneri.

Motor tek senaryoyu hesaplar (akis.py), olay izi ayrı kurallarla denetlenir (akis_denetim.py). Burada yalnız karşılaştırma yapılır.
"""
from akis import KURALLAR, OGE, TABLOLAR, kos, model, oge, uygula  # noqa: F401
from akis_denetim import denetle
from horizon import gerekli
from rota import bul, saat

OGE_ADI = dict(kopru="Döner köprü", manevra="Manevra", hat="Bakım ve onarım hattı", ekip="Bakım ekibi", ambar="Ambar", parca="Kritik parça",
               test="Test ve serbest bırakma", yer="Giriş ve hazır hatları", birlikte="Birlikte sığmama")
NEDEN = {
    "giris_dolu": "Giriş hatları dolu: {kim}", "cikis_dolu": "Hazır hatları dolu: {kim}",
    "hat_dolu": "Uygun hat dolu: {kim}", "hat_kapali": "Hat kapalı: {kim}", "hat_yetmez": "Hattın açık süresi yetmiyor: {kim}",
    "test_hat_dolu": "Test hattı dolu: {kim}", "test_hat_kapali": "Test hattı kapalı: {kim}", "test_hat_yetmez": "Test hattının açık süresi yetmiyor: {kim}",
    "kopru_mesgul": "Köprü meşgul: {kim}", "kopru_kapali": "Köprü kapalı: {kim}", "kopru_yetmez": "Köprünün açık süresi yetmiyor: {kim}",
    "manevra_ekip_mesgul": "Manevra ekibi meşgul: {kim}", "manevra_ekip_kapali": "Manevra ekibi görevde değil: {kim}", "manevra_ekip_yetmez": "Manevra ekibinin kalan süresi yetmiyor: {kim}",
    "manevra_arac_mesgul": "Manevra aracı meşgul: {kim}", "manevra_arac_kapali": "Manevra aracı kullanılamıyor: {kim}", "manevra_arac_yetmez": "Manevra aracının kalan süresi yetmiyor: {kim}",
    "ambar_mesgul": "Ambar görevlisi meşgul: {kim}", "ambar_kapali": "Ambar görevlisi yok: {kim}", "ambar_yetmez": "Ambar görevlisinin kalan süresi yetmiyor: {kim}",
    "parca_yok": "Serbest stok yok: {kim}", "parca_toplaniyor": "Parça toplanıyor: {kim}", "parca_yolda": "Parça hatta götürülüyor: {kim}",
    "ekip_mesgul": "Yetkili ekip meşgul: {kim}", "ekip_kapali": "Yetkili ekip vardiyada değil: {kim}", "ekip_yetmez": "Yetkili ekibin kalan süresi yetmiyor: {kim}", "ekip_yetki_yok": "Bu işe yetkili ekip yok",
    "test_mesgul": "Test ekibi meşgul: {kim}", "test_kapali": "Test ekibi vardiyada değil: {kim}", "test_yetmez": "Test ekibinin kalan süresi yetmiyor: {kim}", "test_yetki_yok": "Teste yetkili ekip yok",
    "serbest_mesgul": "Serbest bırakma yetkilisi meşgul: {kim}", "serbest_kapali": "Serbest bırakma yetkilisi görevde değil: {kim}", "serbest_yetmez": "Serbest bırakma yetkilisinin kalan süresi yetmiyor: {kim}", "serbest_yetki_yok": "Serbest bırakma yetkisi olan kimse yok",
    "test_hakki_bitti": "Test hakkı bitti, lokomotif bloke: {kim}", "birlikte_sigmaz": "Köprü ve manevra aracı aynı süreye birlikte sığmıyor: {kim}",
}
OLAY = {
    "acildi": "Açıldı: {0}.", "kapandi": "Kapandı: {0}.", "geldi": "{lok} sahaya geldi.", "girdi": "{lok} yerleşti: {0}.",
    "ikmal_geldi": "İkmal kapıya geldi: {0}, {1} adet.", "ikmal_rafta": "İkmal rafa girdi: {0}, {1} adet.", "kabul_basladi": "İkmal kabulü başladı: {0}, {1} adet. {2}.",
    "parca_istendi": "{lok} için parça istendi: {0}, {1} adet.", "parca_ayrildi": "{lok} için parça ayrıldı: {0}, {1} adet.",
    "toplama_basladi": "{lok} için toplama başladı: {0}. {2}.", "toplandi": "{lok} için parça toplandı: {0}.",
    "teslim_basladi": "{lok} için teslim başladı: {0}. {2}.", "teslim_edildi": "{lok} için parça hatta: {0}, {1}.",
    "manevra_basladi": "{lok} manevrası başladı: {0} → {1}. Tutulan: {2}, {3}, {4}.", "koprude": "{lok} köprüye çıktı: {0}. Boşalan yer: {1}.", "vardi": "{lok} bırakıldı: {0}.",
    "is_basladi": "{lok} işi başladı: {2}. {0}, {1}.", "is_bitti": "{lok} işi bitti: {2}. {0}, {1}.",
    "test_gecti": "{lok} son testi geçti. {0}, {1}.", "test_kaldi": "{lok} son testte kaldı. {0}, {1}.", "bloke": "{lok} bloke oldu, test hakkı bitti. {0}.",
    "serbest_birakildi": "{lok} serbest bırakıldı. {0}, {1}.", "hazir": "{lok} göreve hazır.", "kalkti": "{lok} göreve çıktı: {0}.", "dondu": "{lok} görevden döndü: {0}.",
    "gorev_plan": "{0} zamanında, planlanan {lok}.", "gorev_yedek": "{0} zamanında, yedek {lok}. Plandaki {1}.", "gorev_acik": "{0} aksadı. Plandaki {1} verilemedi, hazır hatlarında uygun ve boş yedek yok.",
}
AZAMI_KOSU = 2400  # B kipindeki toplam değerlendirme sınırı.


def neden_metni(n):
    return NEDEN[n[0]].format(kim=", ".join(n[1]))


# --- Neden zinciri ---------------------------------------------------------------

def birlestir(bekleme):
    """Asıl nedeni aynı kalan ardışık beklemeler tek aralıktır. Yan nedenler ayrıntı kaydında durur."""
    liste = []
    for p in bekleme:
        if liste and liste[-1]["bit"] == p["bas"] and liste[-1]["neden"] == p["neden"][0]:
            liste[-1]["bit"] = p["bit"]
        else:
            liste.append(dict(bas=p["bas"], bit=p["bit"], neden=p["neden"][0]))
    return liste


def zincir(r, k, bas, bit):
    """[bas, bit) içindeki en uzun iki beklemeden geriye giden dallar. Her halka: kim, ne zaman, hangi öğe yüzünden."""
    loklar = {x["id"]: x for x in r["lokomotifler"]}
    ortak = lambda p, a, b: min(b, p["bit"]) - max(a, p["bas"])

    def uzunlar(k, a, b, n):
        return sorted(sorted((p for p in birlestir(loklar[k]["bekleme"]) if ortak(p, a, b) > 0), key=lambda p: -ortak(p, a, b))[:n], key=lambda p: p["bas"])

    def halka(k, p, a, b):
        return dict(lok=k, tur="bekleme", bas=max(a, p["bas"]), bit=min(b, p["bit"]), oge=oge(p["neden"][0]), metin=neden_metni(p["neden"]) + ".")

    dallar = []
    for p in uzunlar(k, bas, bit, 2):
        dal, gorulen = [halka(k, p, bas, bit)], {k}
        while len(dal) < 6:
            a, b, kod, kim, bekleyen = dal[-1]["bas"], dal[-1]["bit"], *p["neden"], dal[-1]["lok"]
            if kod == "parca_yok":
                s = next((s for s in reversed(r["stok"]) if s[1] in kim and s[2] == "ayirma" and s[0] <= a and s[4] != bekleyen), None)
                if s:
                    dal.append(dict(lok=s[4], tur="stok", bas=s[0], bit=s[0], oge="parca", metin=f"Raftaki son {s[1]} bu lokomotife ayrılmıştı. Rafta kalan {s[5]}."))
                g = next((s for s in r["stok"] if s[1] in kim and s[2] == "ikmal" and s[0] >= a), None)
                dal.append(dict(lok=None, tur="stok", bas=g[0] if g else b, bit=g[0] if g else b, oge="parca",
                                metin=f"Yeni {kim[0]} ancak {saat(g[0])} itibarıyla rafa girdi." if g else f"Ufuk içinde rafa yeni {kim[0]} girmedi."))
                break
            engel = next((x for x in kim if x in loklar and x not in gorulen), None) if kod.endswith("_dolu") else None
            if not engel:
                break
            gorulen.add(engel)
            is_ = max((s for s in r["isler"] if s["lok"] == engel and ortak(s, a, b) > 0), key=lambda s: ortak(s, a, b), default=None)
            sonraki = uzunlar(engel, a, b, 1)
            if is_ and (not sonraki or ortak(is_, a, b) > ortak(sonraki[0], a, b) / 2):
                dal.append(dict(lok=engel, tur="is", bas=max(a, is_["bas"]), bit=min(b, is_["bit"]), oge="test" if is_["islem"] in ("test", "serbest") else "hat", islem=is_["islem"],
                                metin=f"{is_['hat']} üzerinde işi sürüyordu."))
            if not sonraki:
                break
            p = sonraki[0]
            dal.append(halka(engel, p, a, b))
        dallar.append(dal)
    return dallar


def yalniz(m, k):
    """Sahada yalnız olsa en erken hazır olma. Öteki lokomotifler ve görevleri çıkarılır, bütün pencereler ve stok aynı kalır."""
    lok = bul(m, "lokomotifler", k)
    tek = {**m, "lokomotifler": [lok], "gorevler": [g for g in m["gorevler"] if g["plan"] == k], "one": ()}
    return kos(tek)["lokomotifler"][0]["hazir"]


def acikla(m, r):
    """Her görevin sonucuna neden zinciri ve tek başına hazır olma anı ekle."""
    for g in r["gorevler"]:
        k = g["plan"]
        gelis = bul(m, "lokomotifler", k)["gelis"]
        g["yalniz"] = yalniz(m, k)
        g["zincir"] = []
        if g["durum"] == "plan":
            g["metin"] = f"Planlanan {k} zamanında. Pay {g['pay']} dk."
            continue
        if g["plan_hazir"] is not None and g["plan_hazir"] <= g["ihtiyac"]:
            disarida = any(a["lok"] == k and a["kod"] == "yerinde_degil" for a in g["adaylar"])
            neden = f"Plandaki {k} hazırdı ama hazır hatlarında yer olmadığı için saha dışında bekliyordu." if disarida else f"Plandaki {k} hazırdı, başka görev için kullanıldı veya tutuldu."
        else:
            neden = f"Plandaki {k} ufuk içinde hazır olmadı." if g["plan_hazir"] is None else f"Plandaki {k} {saat(g['plan_hazir'])} hazır oldu, {g['gec']} dk geç."
            g["zincir"] = zincir(r, k, gelis, g["ihtiyac"]) if gelis is not None and gelis < g["ihtiyac"] else []
        g["metin"] = neden + (f" Yedek {g['lok']} görevi zamanında üstlendi, görev aksamadı." if g["lok"] else " Uygun ve boş yedek yok, görev aksadı.")


# --- Kaynak sınamaları -------------------------------------------------------------

def envanter(m):
    """Sınanacak alt kaynaklar: [kimlik, ad, öğe]. Test ekibi ve serbest bırakma yetkilisi aynı öğedendir."""
    liste = []
    for t, ad in (("kopruler", "kopru"), ("manevra_ekipleri", "manevra"), ("manevra_araclari", "manevra")):
        liste += [(x["id"], x["ad"], ad) for x in m[t]]
    liste += [(x["id"], x["ad"], "test" if x["islem"] == ("test",) else "hat") for x in m["hatlar"]]
    liste += [(x["id"], x["ad"], "test" if set(x["yetki"]) <= {"test", "serbest"} else "ekip") for x in m["ekipler"]]
    liste += [(x["id"], x["ad"], "ambar") for x in m["gorevliler"]] + [(x["id"], x["ad"], "parca") for x in m["parcalar"]]
    return liste + [(k, m[k]["ad"], "yer") for k in ("giris", "cikis")]


def birlikte(m):
    """Aynı anda tutulan kaynaklar tek tek artırılınca etkisiz görünebilir. Bu yüzden birlikte de artırılır."""
    ilk = lambda satirlar: [x["id"] for x in satirlar][:1]
    return [("manevra", "Köprü, manevra ekibi ve aracı birlikte", ilk(m["kopruler"]) + ilk(m["manevra_ekipleri"]) + ilk(m["manevra_araclari"])),
            ("test", "Test hattı, test ekibi ve serbest bırakma birlikte", ilk([h for h in m["hatlar"] if "test" in h["islem"]])
             + list(dict.fromkeys(ilk([e for e in m["ekipler"] if "test" in e["yetki"]]) + ilk([e for e in m["ekipler"] if "serbest" in e["yetki"]]))))]


def sinama_modeli(m, kim, arti):
    """arti: aynı kaynaktan bir tane daha. Değilse kaynak bütün ufukta devre dışı, parçada stok ve ikmal yok."""
    if kim in ("giris", "cikis"):
        hazir = sum(x["gelis"] is None for x in m["lokomotifler"]) if kim == "cikis" else 0
        return {**m, kim: {**m[kim], "yer": m[kim]["yer"] + 1 if arti else hazir}}
    if p := bul(m, "parcalar", kim):
        return {**m, "parcalar": [x if x is not p else {**x, "stok": x["stok"] + 1} if arti else {**x, "stok": 0, "ikmal": ()} for x in m["parcalar"]]}
    tablo = next(t for t in TABLOLAR if bul(m, t, kim))
    x = bul(m, tablo, kim)
    return {**m, tablo: [*m[tablo], {**x, "id": kim + "+"}] if arti else [y if y is not x else {**y, "acik": ()} for y in m[tablo]]}


def olcu(r):
    """Aksayan görev, plandaki lokomotiflerin toplam gecikmesi, gelişten hazır olmaya kadar sahada geçen toplam süre."""
    return len(r["aksayan"]), r["gecikme"], r["sahada"]


def sinamalar(m, temel):
    """Her alt kaynak için bir kapasite ve bir devre dışı denemesi. Temel koşul, seçili düzen."""
    satirlar = []
    for kim, ad, ogesi in envanter(m):
        satir = dict(id=kim, ad=ad, oge=ogesi)
        for arti, alan in ((True, "arti"), (False, "yok")):
            n = sinama_modeli(m, kim, arti)
            r = kos(n)
            gerekli(not denetle(n, r), "Kaynak sınaması olay izi denetiminden geçmedi.")
            satir[alan] = dict(aksayan=r["aksayan"], gecikme=r["gecikme"], sahada=r["sahada"], kilit=r["kilit"])
        satirlar.append(satir)
    for kim, ad, uyeler in birlikte(m):
        n = m
        for x in uyeler:
            n = sinama_modeli(n, x, True)
        r = kos(n)
        gerekli(not denetle(n, r), "Kaynak sınaması olay izi denetiminden geçmedi.")
        satirlar.append(dict(id=kim, ad=ad, oge=kim, uyeler=uyeler, arti=dict(aksayan=r["aksayan"], gecikme=r["gecikme"], sahada=r["sahada"], kilit=r["kilit"]), yok=None))
    a, g, h = olcu(temel)
    kazanc = lambda s: (a - len(s["arti"]["aksayan"]), g - s["arti"]["gecikme"], h - s["arti"]["sahada"])
    en = max(map(kazanc, satirlar))
    dar = [s["id"] for s in satirlar if kazanc(s) == en] if en > (0, 0, 0) else []
    dar = [x for x in dar if x not in ("manevra", "test")] or dar  # Tek kaynak aynı kazancı veriyorsa birlikte artırma yazılmaz.
    return dict(satirlar=satirlar, darbogaz=dar, kazanc=list(en) if dar else [0, 0, 0], tek_basina_yeter=bool(dar) and a > 0 and a == en[0],
                ogeler=sorted({s["oge"] for s in satirlar if s["id"] in dar}))


# --- Bilgi sızıntısı -----------------------------------------------------------------

def sizinti(m, r):
    """Sonradan öğrenilen her bilgi değiştirilir. Öğrenilme anından önceki olaylar aynı kalmazsa sevk geleceği kullanmıştır."""
    denenen, sizan = 0, []
    once = lambda s, t: [o for o in s["olaylar"] if o[0] < t]

    def dene(ad, t, n):
        nonlocal denenen
        denenen += 1
        if once(kos(n), t) != once(r, t):
            sizan.append(ad)

    for i, x in enumerate(m["lokomotifler"]):
        if x["gelis"] is None:
            continue
        yeni = lambda **v: {**m, "lokomotifler": [*m["lokomotifler"][:i], {**x, **v}, *m["lokomotifler"][i + 1:]]}
        dene("gelis " + x["id"], x["gelis"], yeni(gelis=min(x["gelis"] + 45, m["ufuk"][1] - 1)))
        testler = [s for s in r["isler"] if s["lok"] == x["id"] and s["islem"] == "test"]
        if testler and x["yeniden"] and m["azami_test"] > 1:
            ters = ("kaldi", *["gecti"] * (m["azami_test"] > 1)) if x["test"][0] == "gecti" else ("gecti",)
            dene("test " + x["id"], testler[0]["bit"], yeni(test=ters))
    for i, p in enumerate(m["parcalar"]):
        for j, (t, _) in enumerate(p["ikmal"]):
            dene("ikmal " + p["id"], t, {**m, "parcalar": [*m["parcalar"][:i], {**p, "ikmal": p["ikmal"][:j]}, *m["parcalar"][i + 1:]]})
    return dict(denenen=denenen, sizan=sizan)


# --- Karşılaştırma ve karar -----------------------------------------------------------

def ilk_fark(a, b):
    """Aynı koşulda iki düzenin ilk ayrıştığı olay. Yalnız pencere açılışı farkı sayılmaz."""
    x, y = ([o for o in r["olaylar"] if o[1]] for r in (a, b))
    for i in range(max(len(x), len(y))):
        s, u = (z[i] if i < len(z) else None for z in (x, y))
        if s != u:
            return dict(t=min(o[0] for o in (s, u) if o), mevcut=s, duzen=u)
    return None


def tara(m, tarama):
    """Tek lokomotif her dakika biraz daha geç gelirse sonuç nerede değişir? Aynı sonuçlar birleştirilir."""
    parcalar, k = [], tarama["lokomotif"]
    gelis = bul(m, "lokomotifler", k)["gelis"]
    for x in range(tarama["ust"] + 1):
        if gelis + x >= m["ufuk"][1]:
            break
        n = {**m, "lokomotifler": [{**y, "gelis": gelis + x} if y["id"] == k else y for y in m["lokomotifler"]]}
        r = kos(n)
        gerekli(not denetle(n, r), "Gecikme taraması olay izi denetiminden geçmedi.")
        if parcalar and parcalar[-1]["aksayan"] == r["aksayan"]:
            parcalar[-1]["ust"] = x
        else:
            parcalar.append(dict(alt=x, ust=x, aksayan=r["aksayan"]))
    return parcalar


def tarama_metni(t):
    """Taramanın sonucu olduğu gibi yazılır: artış, azalış ve sayı aynıyken değişen görev. Gecikme arttıkça aksamanın artacağı varsayılmaz, denenen son dakika belirtilir."""
    k, parcalar = t["lokomotif"], t["oneri"]
    if len(parcalar) == 1:
        return f"{k} {t['ust']} dk geç kalsa bile önerilen düzenin sonucu değişmiyor."
    ilk = parcalar[0]["aksayan"]
    cok, az = ([p for p in parcalar if yon * (len(p["aksayan"]) - len(ilk)) > 0] for yon in (1, -1))
    baska = [p for p in parcalar if len(p["aksayan"]) == len(ilk) and p["aksayan"] != ilk]
    yaz = lambda satirlar: "; ".join((f"{p['alt']}–{p['ust']}" if p["alt"] < p["ust"] else str(p["alt"])) + f" dk ({', '.join(p['aksayan']) or 'aksayan görev yok'})" for p in satirlar)
    if not cok:
        cumle = [f"{k} geç kalınca önerilen düzende aksayan görev sayısı " + (f"artmıyor, şu gecikmelerde azalıyor: {yaz(az)}." if az else f"değişmiyor, ama hangi görevin aksadığı değişiyor: {yaz(baska)}.")]
    elif cok != parcalar[parcalar.index(cok[0]):]:
        cumle = [f"{k} şu gecikmelerde önerilen düzende de daha çok görev aksatır: {yaz(cok)}. Aradaki gecikmelerde artış yok, sonuç gecikmeyle düzenli değişmiyor."]
    else:
        ayni = all(set(cok[0]["aksayan"]) <= set(p["aksayan"]) for p in cok)
        cumle = [f"{k} en az {cok[0]['alt']} dk geç gelirse önerilen düzende {'daha çok' if ilk else 'de'} görev aksar" + (f": {', '.join(cok[0]['aksayan'])}." if ayni else f", hangi görevin aksadığı gecikmeyle değişiyor: {yaz(cok)}.")]
    if cok and az:
        cumle.append(f"Şu gecikmelerde daha az görev aksar: {yaz(az)}.")
    if baska and (cok or az):
        cumle.append(f"Şu gecikmelerde sayı aynı kalır, aksayan görev değişir: {yaz(baska)}.")
    return " ".join([*cumle, f"{t['ust']} dakikaya kadar her dakika denendi."])


def karar(kosullar, duzenler, sonuc):
    """Önce temel koşulda aksayan görev, sonra koşulların en kötüsü ve toplamı, sonra değişiklik sayısı. Her düzey kayıtta görünür."""
    say = lambda k, d: len(sonuc[k["id"], d["id"]]["aksayan"])
    temel, mevcut = kosullar[0], duzenler[0]
    puan = {d["id"]: [say(temel, d), max(say(k, d) for k in kosullar), sum(say(k, d) for k in kosullar), len(d["degisim"])] for d in duzenler}
    sira = sorted(duzenler, key=lambda d: puan[d["id"]])
    en = sira[0]
    esit = [d["id"] for d in duzenler if puan[d["id"]] == puan[en["id"]]]
    satirlar = []
    for k in kosullar:
        az = min(say(k, d) for d in duzenler)
        satirlar.append(dict(kosul=k["id"], en_az=az, en_iyi=[d["id"] for d in duzenler if say(k, d) == az], mevcut=say(k, mevcut), oneri=say(k, en)))
    yalin = min((d for d in duzenler if puan[d["id"]][0] == puan[en["id"]][0]), key=lambda d: (len(d["degisim"]), puan[d["id"]]))
    durum = "mudahalesiz" if en is mevcut else "kosullu" if puan[en["id"]][0] == 0 else "kismi"
    return dict(durum=durum, oneri=None if en is mevcut else en["id"], yalin=None if yalin is en else yalin["id"], esit=esit, puan=puan, kosullar=satirlar)


def metinler(m, kosullar, duzenler, sonuc, sinama, tarama, k_):
    """Gerekçe ve değişme koşulları. Bütün sayılar kayıttaki sonuçlardan yazılır."""
    ad, kosul_adi = {x["id"]: x["ad"] for x in duzenler}, {x["id"]: x["ad"] for x in kosullar}
    kaynak = {s["id"]: s["ad"] if s.get("uyeler") else f"{s['id']} {s['ad']}" if s["id"] not in ("giris", "cikis") else s["ad"] for d in sinama.values() for s in d["satirlar"]}
    temel, mevcut = kosullar[0]["id"], duzenler[0]["id"]
    oneri, r0 = k_["oneri"], sonuc[temel, mevcut]
    n, gerekce, degisen = len(m["gorevler"]), [], []
    liste = lambda x: ", ".join(x) or "yok"
    dar = lambda d: ", ".join(kaynak[x] for x in sinama[d]["darbogaz"]) or "yok"
    gerekce.append(f"Mevcut düzende {n} görevin {len(r0['aksayan'])} tanesi aksıyor: {liste(r0['aksayan'])}. Yedekle kurtulan: {liste(r0['yedekle'])}.")
    if oneri is None:
        gerekce.append("Denenen hiçbir düzen daha az aksama vermiyor. Müdahale önerilmiyor.")
    else:
        r1 = sonuc[temel, oneri]
        gerekce.append(f"Öneri: {ad[oneri]}. Aksayan görev: {liste(r1['aksayan'])}. Yedekle kurtulan: {liste(r1['yedekle'])}.")
        tekler = [d for d in duzenler[1:] if d["id"] != oneri and len(d["degisim"]) == 1 and any(x in next(y for y in duzenler if y["id"] == oneri)["degisim"] for x in d["degisim"])]
        yetmeyen = [d for d in tekler if len(sonuc[temel, d["id"]]["aksayan"]) > len(r1["aksayan"])]
        if yetmeyen:
            gerekce.append("Tek başına yetmeyen değişiklikler: " + "; ".join(f"{d['ad']} (aksayan {len(sonuc[temel, d['id']]['aksayan'])})" for d in yetmeyen) + ".")
        gerekce.append(f"Darboğaz kayıyor. Bir adet artırılınca en çok kazandıran kaynak mevcut düzende {dar(mevcut)}, önerilen düzende {dar(oneri)}.")
        if k_["yalin"]:
            iki, puan = k_["yalin"], k_["puan"]
            kotu = [kosul_adi[s["kosul"]] for s in k_["kosullar"] if len(sonuc[s["kosul"], iki]["aksayan"]) > s["oneri"]]
            gerekce.append(f"Temel koşulda aynı sonucu veren en yalın seçenek \"{ad[iki]}\": {puan[iki][3]} değişiklik (öneri {puan[oneri][3]})."
                           + (f" Şu koşulda daha çok görev aksatır: {'; '.join(kotu)}." if kotu else " Denenen koşullarda daha kötü değil."))
        for s in k_["kosullar"]:
            if s["oneri"] > s["en_az"]:
                degisen.append(f"{kosul_adi[s['kosul']]}: önerilen düzende {s['oneri']} görev aksar. Daha iyisi: {'; '.join(ad[x] for x in s['en_iyi'][:2])} ({s['en_az']}).")
            elif s["oneri"] > len(r1["aksayan"]):
                degisen.append(f"{kosul_adi[s['kosul']]}: önerilen düzende de {s['oneri']} görev aksar. Denenen hiçbir düzen daha iyi değil.")
        degisen.append(tarama_metni(tarama))
        paylar = [(g["pay"], g["id"], g["lok"]) for g in r1["gorevler"] if g["pay"] is not None]
        if paylar:
            p = min(paylar)
            degisen.append(f"En dar pay {p[1]} görevinde: {p[2]} ihtiyaç anından {p[0]} dk önce hazır.")
    return gerekce, degisen


def ozet_metni(m, duzenler, r0, k_):
    """Sayfa başlığı ve kısa İngilizce özet. Öneri yoksa bunu açıkça söyler."""
    n, a = len(m["gorevler"]), len(r0["aksayan"])
    ortak = (f"Offline synthetic trial. One event clock moves every locomotive through the turntable, shunting crew and vehicle, work tracks, parts store, final test and release. "
             f"In the current arrangement {a} of {n} missions are missed at the moment they are needed. ")
    son = " Times, stocks and authorities are synthetic. This is not a site, safety, staffing or investment approval."
    if k_["oneri"] is None:
        return f"Denenen düzenler {a} aksayan görevi azaltmıyor, müdahale önerilmiyor" if a else "Mevcut düzende aksayan görev yok, müdahale önerilmiyor", ortak + "No tested arrangement does better, so no change is suggested." + son
    b, tekler = k_["puan"][k_["oneri"]], [k_["puan"][d["id"]][0] for d in duzenler if len(d["degisim"]) == 1]
    baslik = f"Önerilen düzende aksayan görev {a} yerine {b[0]}." if b[0] < a else f"Öneri temel koşulda {a} aksamayı değiştirmiyor, zor koşullarda daha iyi."
    if b[0] < a and tekler and min(tekler) > b[0]:
        baslik += " Tek değişiklik yetmiyor."
    return baslik, ortak + f"The conditional suggestion misses {b[0]} in the base condition and up to {b[1]} in the tested disturbances. It changes when the listed conditions change." + son


def deney(veri):
    """Bütün birleşimler aynı girdiden. Her senaryo ve sınama bağımsız denetimden geçmezse kayıt üretilmez."""
    m, kosullar, duzenler, tarama = model(veri)
    ust = len(kosullar) * len(duzenler) * (1 + len(m["gorevler"])) + 2 * len(duzenler) * (len(envanter(m)) + 6) + 2 * (tarama["ust"] + 1) + 2 * 64
    gerekli(ust <= AZAMI_KOSU, "Değerlendirme sayısı B sınırını aşıyor. Koşul, düzen veya tarama azaltın.")
    sonuc, modeller = {}, {}
    for k in kosullar:
        for d in duzenler:
            n = uygula(m, (*d["degisim"], *k["degisim"]))
            r = kos(n)
            gerekli(not denetle(n, r), "Senaryo olay izi denetiminden geçmedi.")
            acikla(n, r)
            sonuc[k["id"], d["id"]], modeller[k["id"], d["id"]] = r, n
    temel, mevcut = kosullar[0]["id"], duzenler[0]["id"]
    sinama = {d["id"]: sinamalar(modeller[temel, d["id"]], sonuc[temel, d["id"]]) for d in duzenler}
    for d in duzenler:  # Hangi tek kaynak bu görevi kurtarırdı?
        for g in sonuc[temel, d["id"]]["gorevler"]:
            g["kurtaran"] = [s["id"] for s in sinama[d["id"]]["satirlar"] if g["id"] not in s["arti"]["aksayan"]] if g["durum"] == "acik" else []
    k_ = karar(kosullar, duzenler, sonuc)
    secili = k_["oneri"] or mevcut
    t = dict(tarama, mevcut=tara(modeller[temel, mevcut], tarama), oneri=tara(modeller[temel, secili], tarama))
    gizli = {d: sizinti(modeller[temel, d], sonuc[temel, d]) for d in dict.fromkeys((mevcut, secili))}
    gerekli(not any(x["sizan"] for x in gizli.values()), "Sevk sonradan öğrenilen bilgiyi kullandı.")
    k_["gerekce"], k_["degisen"] = metinler(m, kosullar, duzenler, sonuc, sinama, t, k_)
    k_["baslik"], k_["ingilizce"] = ozet_metni(m, duzenler, sonuc[temel, mevcut], k_)
    ayni = {k["id"]: {d["id"]: ilk_fark(sonuc[k["id"], mevcut], sonuc[k["id"], d["id"]]) for d in duzenler[1:]} for k in kosullar}
    adlar = {x["id"]: x["ad"] for d in duzenler for ad in (*TABLOLAR, "parcalar", "lokomotifler", "gorevler") for x in modeller[temel, d["id"]][ad]}
    return dict(karar=k_, sonuclar={k["id"]: {d["id"]: sonuc[k["id"], d["id"]] for d in duzenler} for k in kosullar}, sinama=sinama, tarama=t, ilk_fark=ayni,
                gelecek_bilgisi=gizli, adlar={**adlar, "giris": m["giris"]["ad"], "cikis": m["cikis"]["ad"], **m["islemler"], "test": "Son test", "serbest": "Serbest bırakma"},
                sozluk=dict(neden=NEDEN, olay=OLAY, oge=OGE_ADI, onek=OGE), kurallar=list(KURALLAR), kip=dict(ad="B", azami=AZAMI_KOSU, ust_sinir=ust))

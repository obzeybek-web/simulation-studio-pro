"""Bağımsız olay izi denetimi. Motorun hiçbir karar işlevini çağırmaz, yalnız model ile kaydı karşılaştırır.

Kısıtlar burada kayıttan yeniden kurulur: yer ve kaynak dolulukları, köprü açısı, yürüme, stok defteri, test kuralı, görev ataması,
aynı dakikada yer değişimi, olay listesinin sırası ve araca göre bekleme.
"""
from collections import Counter
from itertools import combinations, product


def _icinde(acik, a, b):
    return any(x <= a and b <= y for x, y in acik)


def _cakisir(araliklar):
    s = sorted(araliklar)
    return any(a[1] > b[0] for a, b in zip(s, s[1:]))


def _don(a, b, hiz):
    fark = abs(a - b) % 360
    fark = min(fark, 360 - fark)
    return fark // hiz + (fark % hiz > 0)


def _sira(m):
    """Yazılı kuraldan öncelik: öne alınanlar, sonra planlı ilk görevi erken kalkanlar, sonra görevi olmayanlar. Eşitlikte kimlik."""
    ilk = lambda k: min(((g["ihtiyac"], g["kalkis"]) for g in m["gorevler"] if g["plan"] == k), default=(0, 9999))[1]
    return [*m["one"], *sorted((x["id"] for x in m["lokomotifler"] if x["id"] not in m["one"]), key=lambda k: (ilk(k), k[0], int(k[1:])))]


def _tutan(yer_dolu, yer, t):
    """t dakikası bittiğinde yeri tutan veya yolda olup yer ayırtmış araçlar."""
    return sorted({k for a, b, k in yer_dolu.get(yer, []) if a <= t < b})


def denetle(m, r):
    """İhlal kodları. Boş liste, denetlenen kısıtlarda aykırılık bulunmadığını gösterir."""
    ihlal, bas, son = set(), *m["ufuk"]
    tablo = {ad: {x["id"]: x for x in m[ad]} for ad in ("kopruler", "manevra_ekipleri", "manevra_araclari", "hatlar", "ekipler", "gorevliler", "parcalar", "lokomotifler")}
    aci = {"giris": m["giris"]["aci"], "cikis": m["cikis"]["aci"], **{h: x["aci"] for h, x in tablo["hatlar"].items()}}
    loklar, kayit = tablo["lokomotifler"], {x["id"]: x for x in r["lokomotifler"]}
    if list(kayit) != list(loklar) or any(h["lok"] not in loklar for h in (*r["hareketler"], *r["isler"])):
        return ["kimlik"]
    dolu, yer_dolu = {}, {}

    # Hareketler: süreler açıdan yeniden hesaplanır, köprü her zaman bırakıldığı açıdan başlar.
    son_aci = {k: x["aci"] for k, x in tablo["kopruler"].items()}
    for h in sorted(r["hareketler"], key=lambda h: h["faz"][0]):
        K, V, E, b = tablo["kopruler"].get(h["kopru"]), tablo["manevra_araclari"].get(h["arac"]), tablo["manevra_ekipleri"].get(h["ekip"]), h["faz"]
        if not (K and V and E and h["nereden"] in aci and h["nereye"] in aci):
            ihlal.add("hareket_kaynagi")
            continue
        if h["aci"] != son_aci[h["kopru"]]:
            ihlal.add("kopru_acisi")
        A, B, P, hiz = aci[h["nereden"]], aci[h["nereye"]], V["aci"], K["derece_dk"]
        sureler = [_don(h["aci"], P, hiz), K["gecis"] + _don(P, A, hiz), V["baglama"], K["gecis"] + _don(A, B, hiz), V["baglama"], K["gecis"] + _don(B, P, hiz)]
        if [y - x for x, y in zip(b, b[1:])] != sureler:
            ihlal.add("hareket_suresi")
        son_aci[h["kopru"]] = P
        for x, ad in ((K, "kopru"), (V, "arac"), (E, "ekip")):
            dolu.setdefault(h[ad], []).append((b[0], b[6]))
            if not _icinde(x["acik"], b[0], b[6]):
                ihlal.add("kapali_kaynak")
        yer_dolu.setdefault(h["nereye"], []).append((b[0], b[4], h["lok"]))

    # Her lokomotif her an tek yerde ve kesintisiz.
    for k, x in loklar.items():
        y, hareket = kayit[k]["yerler"], [h for h in r["hareketler"] if h["lok"] == k]
        beklenen = bas if x["gelis"] is None else x["gelis"]
        if not y or y[0][2] != beklenen or y[-1][3] != son or any(a[3] != b[2] or a[2] > a[3] for a, b in zip(y, y[1:])) or y[0][0] != ("cikis" if x["gelis"] is None else "dis"):
            ihlal.add("konum_surekli")
        gecis = [(a[0], b[0], c[0], b[2], b[3]) for a, b, c in zip(y, y[1:], y[2:]) if b[0] == "kopru"]
        if gecis != [(h["nereden"], "kopru", h["nereye"], h["faz"][3], h["faz"][4]) for h in hareket]:
            ihlal.add("isinlanma")
        izinli = {("dis", "giris"), ("dis", "cikis"), ("cikis", "gorev"), ("gorev", "dis")}
        if any("kopru" not in (a[0], b[0]) and (a[0], b[0]) not in izinli for a, b in zip(y, y[1:])):
            ihlal.add("isinlanma")
        for ad, no, a, b in y:
            if ad in aci:  # Girdiği dakikada çıkanın duruşu sıfır dakikadır, yine de yazılır: gün başında hazır araç ilk dakikada böyle çıkar.
                yer_dolu.setdefault(ad, []).append((a, b, k))
            if ad in aci and not 0 <= no < (m[ad]["yer"] if ad in ("giris", "cikis") else 1):
                ihlal.add("yer_no")
    yuva = {}  # Aynı numaralı yerde iki araç olamaz. Manevrayla gelen, yerini hareket başında ayırır.
    for k, x in kayit.items():
        for i, (ad, no, a, b) in enumerate(x["yerler"]):
            if ad in ("giris", "cikis"):
                yuva.setdefault((ad, no), []).append((next((h["faz"][0] for h in r["hareketler"] if h["lok"] == k and h["faz"][4] == a and h["nereye"] == ad), a), b))
    if any(map(_cakisir, yuva.values())):
        ihlal.add("yer_no")
    for ad, satirlar in yer_dolu.items():
        sinir = m[ad]["yer"] if ad in ("giris", "cikis") else 1
        for t in {a for a, _, _ in satirlar}:
            if len({k for a, b, k in satirlar if a <= t < b}) > sinir:
                ihlal.add("yer_kapasitesi")

    # İşler: sıra, süre, hat, yetki, vardiya, yürüme ve parça.
    ekip_isi = {}
    for k, x in loklar.items():
        isler, gelen, test, serbest = [s for s in r["isler"] if s["lok"] == k], [(a["islem"], a["sure"], a["parca"], a["adet"]) for a in x["isler"]], 0, None
        gelen += [("test", m["test_sure"], None, 0), ("serbest", m["serbest_sure"], None, 0)] if x["gelis"] is not None else []
        for i, s in enumerate(isler):
            if i >= len(gelen) or (s["islem"], s["bit"] - s["bas"], s["parca"], s["adet"]) != gelen[i] or s["no"] != i:
                ihlal.add("is_sirasi")
                break
            if s["islem"] == "test":
                if s["sonuc"] != (x["test"][test] if test < len(x["test"]) else None):
                    ihlal.add("test_sonucu")
                test += 1
                if s["sonuc"] == "kaldi":
                    y = x["yeniden"]
                    gelen = gelen[:i + 1] + ([] if test >= m["azami_test"] else [(y["islem"], y["sure"], y["parca"], y["adet"]), ("test", m["test_sure"], None, 0), ("serbest", m["serbest_sure"], None, 0)])
            elif s["sonuc"] is not None:
                ihlal.add("test_sonucu")
            if s["islem"] == "serbest":
                serbest = s["bit"]
                if not i or isler[i - 1]["islem"] != "test" or isler[i - 1]["sonuc"] != "gecti" or isler[i - 1]["hat"] != s["hat"]:
                    ihlal.add("testsiz_serbest")
            hat, ekip = tablo["hatlar"].get(s["hat"]), tablo["ekipler"].get(s["ekip"])
            if not hat or not ekip:
                ihlal.add("is_kaynagi")
                continue
            if s["islem"] != "serbest" and s["islem"] not in hat["islem"]:
                ihlal.add("hat_isi")
            if s["islem"] not in ekip["yetki"]:
                ihlal.add("yetki")
            if not _icinde(hat["acik"], s["bas"], s["bit"]) or not _icinde(ekip["acik"], s["bas"], s["bit"]):
                ihlal.add("kapali_kaynak")
            if not any(ad == s["hat"] and a <= s["bas"] and s["bit"] <= b for ad, _, a, b in kayit[k]["yerler"]):
                ihlal.add("is_yeri")
            ekip_isi.setdefault(s["ekip"], []).append((s["bas"], s["bit"], s["hat"]))
        if _cakisir([(s["bas"], s["bit"]) for s in isler]):
            ihlal.add("arac_iki_iste")
        if test > m["azami_test"]:
            ihlal.add("test_hakki")
        cikis = [h["faz"][5] for h in r["hareketler"] if h["lok"] == k and h["nereye"] == "cikis"]
        if x["gelis"] is None:
            hazir = bas
        else:
            hazir = cikis[0] if cikis else None
            if len(cikis) > 1 or cikis and (serbest is None or min(h["faz"][0] for h in r["hareketler"] if h["lok"] == k and h["nereye"] == "cikis") < serbest):
                ihlal.add("testsiz_serbest")
        if kayit[k]["hazir"] != hazir:
            ihlal.add("hazir")
    for e, satirlar in ekip_isi.items():
        dolu.setdefault(e, []).extend((a, b) for a, b, _ in satirlar)
        satirlar.sort()
        if any(b[0] < a[1] + (m["ekip_gecis"] if a[2] != b[2] else 0) for a, b in zip(satirlar, satirlar[1:])):
            ihlal.add("yurume")

    ihlal |= _stok(m, r, tablo, kayit, dolu)
    if any(_cakisir(v) for v in dolu.values()):
        ihlal.add("cifte_tahsis")
    ihlal |= _gorevler(m, r, loklar, kayit, yer_dolu) | _beklemeler(m, r, loklar, kayit, son, yer_dolu) | _olaylar(m, r, loklar, kayit)
    # Bozuk izde erken başlama ve özet sayısı sorusu anlamsızdır.
    return sorted(ihlal or _haksiz(m, r, tablo, kayit, dolu, yer_dolu) or _ozet(m, r, loklar, kayit, dolu, yer_dolu))


def _stok(m, r, tablo, kayit, dolu):
    """Rafa giren, ayrılan, hattaki ve tüketilen miktar her satırda ayrı ayrı yürütülür."""
    ihlal, defter = set(), {p: [x["stok"], 0, 0, 0] for p, x in tablo["parcalar"].items()}
    if [s[:4] for s in r["stok"][:len(defter)]] != [[m["ufuk"][0], p, "baslangic", v[0]] for p, v in defter.items()]:
        ihlal.add("stok")
    giren = dict.fromkeys(defter, 0)
    fark = {"ikmal": (1, 0, 0, 0), "ayirma": (-1, 1, 0, 0), "teslim": (0, -1, 1, 0), "tuketim": (0, 0, -1, 1)}
    onceki = m["ufuk"][0]
    for t, p, kod, adet, lok, *durum in r["stok"][len(defter):]:
        if kod not in fark or p not in defter or t < onceki or adet < 1:
            return ihlal | {"stok"}
        onceki, defter[p] = t, [a + adet * b for a, b in zip(defter[p], fark[kod])]
        giren[p] += adet if kod == "ikmal" else 0
        if defter[p] != durum:
            ihlal.add("stok")
        if min(defter[p]) < 0:
            ihlal.add("eksi_stok")
        if sum(durum) != tablo["parcalar"][p]["stok"] + giren[p]:  # Kayıttaki satırın kendi toplamı.
            ihlal.add("stok_dengesi")
    hareket = lambda kod: sorted((s[1], s[3], s[4], s[0]) for s in r["stok"] if s[2] == kod)
    ambar = lambda tur: [s for s in r["ambar"] if s["tur"] == tur]
    if hareket("tuketim") != sorted((s["parca"], s["adet"], s["lok"], s["bas"]) for s in r["isler"] if s["parca"]):
        ihlal.add("tuketim")
    if hareket("teslim") != sorted((s["parca"], s["adet"], s["lok"], s["varis"]) for s in ambar("teslim")):
        ihlal.add("teslim")
    if hareket("ikmal") != sorted((s["parca"], s["adet"], s["lok"], s["bit"]) for s in ambar("kabul")):
        ihlal.add("ikmal")
    sure = dict(kabul=(m["kabul"], m["kabul"]), toplama=(m["toplama"], m["toplama"]), teslim=(m["teslim"], 2 * m["teslim"]))
    for s in r["ambar"]:
        g = tablo["gorevliler"].get(s["gorevli"])
        if not g or (s["varis"] - s["bas"], s["bit"] - s["bas"]) != sure.get(s["tur"]):
            return ihlal | {"ambar_suresi"}
        dolu.setdefault(s["gorevli"], []).append((s["bas"], s["bit"]))
        if not _icinde(g["acik"], s["bas"], s["bit"]):
            ihlal.add("kapali_kaynak")
        if s["tur"] == "teslim" and not any(ad == s["hat"] and a <= s["bas"] and s["varis"] <= b for ad, _, a, b in kayit[s["lok"]]["yerler"]):
            ihlal.add("teslim_yeri")
    # Kabul, ikmal kapıya gelmeden başlamaz. Adetler sırayla eşleşir, kabul edilmeyen kapıda görünür.
    for p, x in tablo["parcalar"].items():
        kabul = sorted((s["bas"], s["adet"]) for s in ambar("kabul") if s["parca"] == p)
        if [n for _, n in kabul] + [n for ad, n in r["kapida"] if ad == p] != [n for _, n in x["ikmal"]] or any(a < t for (a, _), (t, _) in zip(kabul, x["ikmal"])):
            ihlal.add("ikmal")
    # Her parça işi kendi içinde: ayırma ≤ toplama başı, toplama sonu ≤ teslim başı, teslim ≤ iş başı. Parça ve adedi farklı işler karıştırılmaz.
    for k, x in tablo["lokomotifler"].items():
        gereken = Counter((a["parca"], a["adet"]) for a in x["isler"] if a["parca"])
        if x["yeniden"] and x["yeniden"]["parca"]:
            kalan = sum(s["lok"] == k and s["sonuc"] == "kaldi" for s in r["isler"])
            gereken[x["yeniden"]["parca"], x["yeniden"]["adet"]] += min(kalan, m["azami_test"] - 1)
        asama = [{}, {}, {}, {}]
        for i, satirlar in enumerate(([(s[1], s[3], (s[0], s[0])) for s in r["stok"] if s[2] == "ayirma" and s[4] == k], [(s["parca"], s["adet"], (s["bas"], s["bit"])) for s in ambar("toplama") if s["lok"] == k],
                                      [(s["parca"], s["adet"], (s["bas"], s["varis"])) for s in ambar("teslim") if s["lok"] == k], [(s[1], s[3], (s[0], s[0])) for s in r["stok"] if s[2] == "tuketim" and s[4] == k])):
            for p, n, an in satirlar:
                asama[i].setdefault((p, n), []).append(an)
        for ad in {ad for a in asama for ad in a}:
            sirali = [sorted(a.get(ad, [])) for a in asama]
            if len(sirali[0]) > gereken[ad]:
                ihlal.add("fazla_ayirma")
            if any(len(b) > len(a) or any(u[1] > v[0] for u, v in zip(a, b)) for a, b in zip(sirali, sirali[1:])):
                ihlal.add("parca_sirasi")
    return ihlal


def _zincir(t, secim, burada, sirada):
    """Tek dakikanın adım adım oynatılması. Döner: seçilen bütün araçlar yerinde miydi, kalkanların yerine kaç araç girdi?"""
    burada, girdi, kalan = set(burada), 0, [(g, k) for g, k in secim if k]
    while x := next((x for x in kalan if x[1] in burada), None):
        kalan.remove(x)
        if x[0]["kalkis"] == t and girdi < len(sirada):
            burada.add(sirada[girdi])
            girdi += 1
    return not kalan, girdi


def _yer_degisimi(m, kayit, yer_dolu, gorevler, verilen, uyar, sinir):
    """Giriş ve hazır hatlarında her değişim dakikası yeniden kurulur: kim yerindeydi, kim bekliyordu, kim hangi sırayla girdi, kaç görev karşılanabilirdi?"""
    ihlal, bas, son = set(), *m["ufuk"]
    for yer in ("giris", "cikis"):
        tutus = []  # Çıkış manevrasında ayrılan yer ile varıştan sonraki duruş tek tutuştur.
        for k, a, b in sorted((k, a, b) for a, b, k in yer_dolu.get(yer, [])):
            if tutus and tutus[-1][0] == k and tutus[-1][2] == a:
                tutus[-1][2] = b
            else:
                tutus.append([k, a, b])
        disarida = [(k, a, b, i) for k, x in kayit.items() for i, (ad, _, a, b) in enumerate(x["yerler"]) if ad == "dis" and (yer == "giris") == (i == 0)]
        giren = {(k, b) for k, a, b, i in disarida if i + 1 < len(kayit[k]["yerler"]) and kayit[k]["yerler"][i + 1][0] == yer}
        ihtiyac = {g["ihtiyac"] for g in gorevler.values()} if yer == "cikis" else set()
        for t in sorted({a for _, a, _ in tutus} | {b for *_, b in tutus} | {a for _, a, _, _ in disarida} | {t for _, t in giren} | ihtiyac):
            if t >= son:
                continue
            ayni = [g for g in gorevler.values() if g["ihtiyac"] == t] if yer == "cikis" else []
            kalkan = {verilen[g["id"]] for g in ayni if g["kalkis"] == t}  # Atama anında hâlâ yerindedir.
            # t'de başlayan tutuş ya bu dakikada giren araçtır ya da bekleyen kalmayınca başlayan manevradır. Gün başında hazır duranlar yerindedir.
            tutan = [k for k, a, b in tutus if (a < t or a == t == bas and kayit[k]["hazir"] == bas) and (t < b or b == t and k in kalkan)]
            sirada = sorted({k for k, a, b, _ in disarida if a <= t <= b}, key=sinir.index)
            ilk = min(len(sirada), max(0, m[yer]["yer"] - len(tutan)))
            burada = [k for k in tutan if kayit[k]["hazir"] is not None and kayit[k]["hazir"] <= t and not any(verilen[g["id"]] == k and g["ihtiyac"] < t < g["donus"] for g in gorevler.values())] + sirada[:ilk]
            oldu, ek = _zincir(t, [(g, verilen[g["id"]]) for g in ayni], burada, sirada[ilk:])
            if not oldu or {k for k, b in giren if b == t} != set(sirada[:ilk + ek]):
                ihlal.add("dakika_sirasi")
            if ayni:  # Aynı dakikanın oynatılabilen bütün eşlemeleri tam sayılır.
                secenek = [[None, *(k for k in (*burada, *sirada[ilk:]) if uyar(k, g))] for g in ayni]
                en_cok = max(len(dolu) for s in product(*secenek) if len(dolu := [k for k in s if k]) == len(set(dolu)) and _zincir(t, zip(ayni, s), burada, sirada[ilk:])[0])
                if sum(verilen[g["id"]] is not None for g in ayni) != en_cok:
                    ihlal.add("bos_yedek")
    return ihlal


def _gorevler(m, r, loklar, kayit, yer_dolu):
    ihlal, gorevler = set(), {g["id"]: g for g in m["gorevler"]}
    if [g["id"] for g in r["gorevler"]] != list(gorevler):
        return {"gorev"}
    verilen = {g["id"]: g["lok"] for g in r["gorevler"]}
    uyar = lambda k, g: set(g["gerek"]) <= set(loklar[k]["ozellik"])
    # Hazırlığı 0 olan görevde araç ihtiyaç dakikasında yola çıkar. Yalnız o görev için o dakikada yerinde sayılır.
    cikan = {(g["lok"], gorevler[g["id"]]["kalkis"]) for g in r["gorevler"] if gorevler[g["id"]]["kalkis"] == gorevler[g["id"]]["ihtiyac"]}
    yerinde = lambda k, t: any(ad == "cikis" and (a <= t < b or a <= t == b and (k, t) in cikan) for ad, _, a, b in kayit[k]["yerler"]) and kayit[k]["hazir"] is not None and kayit[k]["hazir"] <= t
    for s in r["gorevler"]:
        g, k = gorevler[s["id"]], s["lok"]
        if s["durum"] != ("acik" if k is None else "plan" if k == g["plan"] else "yedek") or s["ihtiyac"] != g["ihtiyac"]:
            ihlal.add("gorev")
        if k is None:
            continue
        if k not in loklar or not uyar(k, g):
            ihlal.add("uygunluk")
        elif not yerinde(k, g["ihtiyac"]):
            ihlal.add("gec")
        elif g["kalkis"] < g["donus"] and [ad for ad, _, a, b in kayit[k]["yerler"] if a == g["kalkis"] and b == g["donus"] and ad == "gorev"] != ["gorev"]:
            ihlal.add("gorev_yeri")
    for a, b in combinations(gorevler.values(), 2):
        if verilen[a["id"]] and verilen[a["id"]] == verilen[b["id"]] and a["ihtiyac"] < b["donus"] and b["ihtiyac"] < a["donus"]:
            ihlal.add("cifte_gorev")
    gorevde = {(k, y[2]) for k, x in kayit.items() for y in x["yerler"] if y[0] == "gorev"}
    if gorevde != {(verilen[g["id"]], g["kalkis"]) for g in gorevler.values() if verilen[g["id"]]}:
        ihlal.add("gorev_yeri")
    # O dakikada yer değişimiyle birlikte karşılanabilecek görev açık bırakılamaz, yer bekleyenler sırayla girer.
    if list(r["sira"]) != _sira(m):
        ihlal.add("sira")
    ihlal |= _yer_degisimi(m, kayit, yer_dolu, gorevler, verilen, uyar, _sira(m))
    if r["aksayan"] != [g for g in gorevler if verilen[g] is None] or r["yedekle"] != [s["id"] for s in r["gorevler"] if s["durum"] == "yedek"]:
        ihlal.add("ozet")
    return ihlal


def _ozet(m, r, loklar, kayit, dolu, yer_dolu):
    """Sayfada gösterilen toplamlar, izden ikinci kez: hazır olma, gecikme, pay, sahada geçen süre, bekleme ve doluluk."""
    ihlal, son, ihtiyac = set(), m["ufuk"][1], {g["id"]: g["ihtiyac"] for g in m["gorevler"]}
    for s in r["gorevler"]:
        t, plan = ihtiyac[s["id"]], kayit[s["plan"]]["hazir"]
        bos = None  # Göreve verilen araç o hazır hattında ne zamandan beri boştu? Manevra aracı ayrılmadan araç boş sayılmaz.
        if s["lok"]:
            bos = max(kayit[s["lok"]]["hazir"], max(a for ad, _, a, b in kayit[s["lok"]]["yerler"] if ad == "cikis" and a <= t <= b))
        if (s["plan_hazir"], s["gec"], s["pay"]) != (plan, max(0, (son if plan is None else plan) - t), None if bos is None else t - bos):
            ihlal.add("gorev_sayisi")
    # Bekleme, satırlarından değil geri kalandan bulunur: hazır olana kadar süre eksi manevra ve iş. Dönüş beklemesi saha dışındaki süredir.
    sahada, once, donus, oge = 0, 0, 0, {}
    ad = dict(giris="yer", cikis="yer", test="test", serbest="test")
    for k, x in loklar.items():
        uc = son if kayit[k]["hazir"] is None else kayit[k]["hazir"]
        sure = uc - (x["gelis"] if x["gelis"] is not None else uc)
        bekle = sure - sum(h["faz"][5] - h["faz"][0] for h in r["hareketler"] if h["lok"] == k) - sum(s["bit"] - s["bas"] for s in r["isler"] if s["lok"] == k)
        dis = sum(b - a for yer, _, a, b in kayit[k]["yerler"] if yer == "dis" and kayit[k]["hazir"] is not None and a >= kayit[k]["hazir"])
        if (kayit[k]["bekleme_dk"], kayit[k]["donus_bekleme_dk"]) != (bekle, dis) or not 0 <= bekle <= sure:
            ihlal.add("arac_beklemesi")
        sahada, once, donus = sahada + sure, once + bekle, donus + dis
        for p in kayit[k]["bekleme"]:
            for o in {ad.get(n[0].split("_")[0], n[0].split("_")[0]) for n in p["neden"]} if p["bas"] < uc else ():
                oge[o] = oge.get(o, 0) + p["bit"] - p["bas"]
    if (r["gecikme"], r["sahada"], r["bekleme_dk"], r["donus_bekleme_dk"]) != (sum(s["gec"] for s in r["gorevler"]), sahada, once, donus) or r["bekleme_ogesi"] != oge:
        ihlal.add("toplam")
    for x in r["kaynaklar"]:
        tutulan = sum(p[1] - p[0] for p in (*dolu.get(x["id"], []), *yer_dolu.get(x["id"], [])))
        acik = next(y["acik"] for y in m[x["tablo"]] if y["id"] == x["id"])
        if (x["dolu"], x["sunulan"], [list(p) for p in x["acik"]]) != (tutulan, sum(b - a for a, b in acik), [list(p) for p in acik]):
            ihlal.add("doluluk")
    return ihlal


def _beklemeler(m, r, loklar, kayit, son, yer_dolu):
    """Hazır olana kadar her dakika ya hareket, ya iş, ya da nedenli beklemedir. Saha dışında bekleyenin yeri gerçekten doludur."""
    ihlal = set()
    for k, x in kayit.items():
        disarida = [(a, b, ("giris" if i == 0 else "cikis")) for i, (ad, _, a, b) in enumerate(x["yerler"]) if ad == "dis" and a < b]
        for a, b, yer in disarida:
            p = sorted((p for p in x["bekleme"] if a <= p["bas"] and p["bit"] <= b), key=lambda p: p["bas"])
            if not p or p[0]["bas"] != a or p[-1]["bit"] != b or any(u["bit"] != v["bas"] for u, v in zip(p, p[1:])) or any(q["neden"] != [[yer + "_dolu", _tutan(yer_dolu, yer, q["bas"])]] or len(q["neden"][0][1]) != m[yer]["yer"] for q in p):
                ihlal.add("disarida_bekleme")
        if x["hazir"] is not None and any(p["bas"] >= x["hazir"] and not any(a <= p["bas"] and p["bit"] <= b for a, b, _ in disarida) for p in x["bekleme"]):
            ihlal.add("disarida_bekleme")  # Hazır araç yalnız hazır hattında yer yokken bekler.
    for k, x in loklar.items():
        if x["gelis"] is None:
            continue
        hazir = kayit[k]["hazir"]
        parca = [(h["faz"][0], h["faz"][5]) for h in r["hareketler"] if h["lok"] == k] + [(s["bas"], s["bit"]) for s in r["isler"] if s["lok"] == k]
        bekleme = [p for p in kayit[k]["bekleme"] if hazir is None or p["bas"] < hazir]
        parca, uc = sorted(parca + [(p["bas"], p["bit"]) for p in bekleme]), son if hazir is None else hazir
        if (parca[0][0] if parca else uc) != x["gelis"] or (parca and parca[-1][1] != uc) or any(a[1] != b[0] for a, b in zip(parca, parca[1:])):
            ihlal.add("bekleme_boslugu")
        if any(not p["neden"] for p in bekleme):
            ihlal.add("nedensiz_bekleme")
    return ihlal


def _olaylar(m, r, loklar, kayit):
    """Olay listesi öteki kayıtlarla aynı olayları taşır ve yazıldığı sırayla oynatılabilir. Aynı dakikada da kimse dolu yere veya tutulan yer numarasına girmez, yerinde olmadan görev almaz."""
    beklenen, bas = [], m["ufuk"][0]
    for h in r["hareketler"]:
        b = h["faz"]
        beklenen += [(b[0], "manevra_basladi", h["lok"], h["nereden"], h["nereye"], h["kopru"], h["ekip"], h["arac"]), (b[3], "koprude", h["lok"], h["kopru"], h["nereden"]), (b[5], "vardi", h["lok"], h["nereye"])]
        beklenen += [(b[5], "hazir", h["lok"])] if h["nereye"] == "cikis" else []
    for s in r["isler"]:
        kod, ek = ("test_" + str(s["sonuc"]), ()) if s["islem"] == "test" else ("serbest_birakildi" if s["islem"] == "serbest" else "is_bitti", (s["islem"],))
        beklenen += [(s["bas"], "is_basladi", s["lok"], s["hat"], s["ekip"], s["islem"]), (s["bit"], kod, s["lok"], s["hat"], s["ekip"], *ek)]
    for s in r["ambar"]:
        beklenen += [(s["bas"], s["tur"] + "_basladi", s["lok"], s["parca"], s["adet"], s["gorevli"]), {"kabul": (s["bit"], "ikmal_rafta", None, s["parca"], s["adet"], s["gorevli"]), "toplama": (s["bit"], "toplandi", s["lok"], s["parca"], s["gorevli"]),
                     "teslim": (s["varis"], "teslim_edildi", s["lok"], s["parca"], s["hat"], s["gorevli"])}.get(s["tur"], ())]
    beklenen += [(s[0], "parca_ayrildi", s[4], s[1], s[3]) for s in r["stok"] if s[2] == "ayirma"]
    gorevler, verilen = {g["id"]: g for g in m["gorevler"]}, {g["id"]: g["lok"] for g in r["gorevler"]}
    for n, k in verilen.items():
        g = gorevler.get(n) or dict(plan=None, ihtiyac=-1, kalkis=-1, donus=-1)
        beklenen += [(g["ihtiyac"], "gorev_acik", None, n, g["plan"])] if k is None else [(g["ihtiyac"], "gorev_plan" if k == g["plan"] else "gorev_yedek", k, n, g["plan"]), (g["kalkis"], "kalkti", k, n), (g["donus"], "dondu", k, n)]
    for k, x in kayit.items():
        for i, (ad, _, a, _) in enumerate(x["yerler"]):
            if ad == "dis" and i == 0:
                beklenen.append((a, "geldi", k))
            elif i and x["yerler"][i - 1][0] == "dis":
                beklenen.append((a, "girdi", k, ad))
    diger = {"acildi", "kapandi", "ikmal_geldi", "parca_istendi", "bloke"}
    if Counter(beklenen) != Counter((o[0], *o[2:]) for o in r["olaylar"] if o[2] not in diger):
        return {"olay_izi"}
    uyar = lambda k, n: set(gorevler[n]["gerek"]) <= set(loklar[k]["ozellik"])
    konum = {k: "cikis" if x["gelis"] is None else "yok" for k, x in loklar.items()}
    no = lambda k, y, t: next((n for ad, n, a, _ in kayit[k]["yerler"] if ad == y and a >= t), None)  # t'de başlayan veya manevranın sonunda başlayacak duruşun yer numarası.
    hazir = {k for k, y in konum.items() if y == "cikis"}
    yer = {"giris": {}, "cikis": {k: no(k, "cikis", bas) for k in hazir}}  # yer: {araç: numara}. Sıfır dakikalık duruşlar da burada sırayla görülür.
    if len(set(yer["cikis"].values())) < len(hazir):
        return {"yer_no"}
    gorevde, acik, sira, an = {}, [], _sira(m), bas
    hedef = lambda k: "cikis" if k in hazir else "giris"
    dolu = lambda y: len(yer.setdefault(y, {})) >= (m[y]["yer"] if y in ("giris", "cikis") else 1)
    bosta = lambda: any(k not in gorevde and k in hazir and uyar(k, n) for k in yer["cikis"] if konum[k] == "cikis" for n in acik)
    for t, _, kod, k, *v in [*r["olaylar"], [m["ufuk"][1] + 1, 0, "son", None]]:
        if t < an:
            return {"olay_sirasi"}
        if t > an:  # Dakika bitti: yerinde uygun ve boş araç varken aksayan görev kalmış olamaz.
            if bosta():
                return {"olay_sirasi"}
            an, acik = t, []
        olur = True
        if kod == "geldi":
            konum[k] = "dis"
        elif kod == "girdi":
            olur = konum[k] == "dis" and v[0] == hedef(k) and not dolu(v[0]) and k == next(x for x in sira if konum[x] == "dis" and hedef(x) == v[0]) and not (acik and v[0] == "cikis")
            konum[k] = v[0]
        elif kod == "manevra_basladi":
            olur = konum[k] == v[0] and not dolu(v[1])
        elif kod == "koprude":
            olur, konum[k] = konum[k] == v[1], "kopru"
            yer[v[1]].pop(k, None)
        elif kod == "vardi":
            olur, konum[k] = konum[k] == "kopru" and k in yer[v[0]], v[0]
        elif kod == "hazir":
            hazir.add(k)
        elif kod in ("gorev_plan", "gorev_yedek"):
            olur = konum[k] == "cikis" and k in hazir and k not in gorevde and not acik  # Aksayan görev dakikanın en son satırıdır.
            gorevde[k] = v[0]
        elif kod == "gorev_acik":
            acik.append(v[0])
        elif kod == "kalkti":
            olur, konum[k] = konum[k] == "cikis" and gorevde.get(k) == v[0] and not acik, "gorev"
            yer["cikis"].pop(k, None)
        elif kod == "dondu":
            olur, konum[k] = konum[k] == "gorev" and gorevde.pop(k, None) == v[0], "dis"
        if not olur:
            return {"olay_sirasi"}
        if kod in ("girdi", "manevra_basladi"):  # Yer ve numarası burada ayrılır.
            y = v[0] if kod == "girdi" else v[1]
            if no(k, y, t) in yer[y].values():
                return {"yer_no"}
            yer[y][k] = no(k, y, t)
    return set()


def _haksiz(m, r, tablo, kayit, dolu, yer_dolu):
    """Başlayan her manevra, iş, ayırma, toplama ve teslim bir dakika önce başlayabilir miydi? Boş kaynak varken beklemeyi yakalar."""
    bos = lambda x, t: not any(a <= t < b for a, b in dolu.get(x, []))
    ekip_isi = {}
    for s in r["isler"]:
        ekip_isi.setdefault(s["ekip"], []).append((s["bas"], s["bit"], s["hat"]))

    def ekip_bos(e, hat, t):
        """Ekip t anında bu hatta işe başlayabilir miydi? Yürüme yalnız son işi başka hattaysa eklenir."""
        son = max((s for s in ekip_isi.get(e, []) if s[0] <= t), default=None)
        return son is None or son[1] + (m["ekip_gecis"] if son[2] != hat else 0) <= t

    def onceki(k, t):
        """Lokomotifin t anından önceki son işinin, varışının veya girişinin bitişi."""
        return max([s["bit"] for s in r["isler"] if s["lok"] == k and s["bit"] <= t] + [h["faz"][5] for h in r["hareketler"] if h["lok"] == k and h["faz"][5] <= t]
                   + [y[2] for y in kayit[k]["yerler"] if y[0] == "giris" and y[2] <= t])

    def gorevli_var(t, sure):
        return any(bos(g, t) and _icinde(x["acik"], t, t + sure) for g, x in tablo["gorevliler"].items())

    for h in r["hareketler"]:
        K, V, E, y, k = tablo["kopruler"][h["kopru"]], tablo["manevra_araclari"][h["arac"]], tablo["manevra_ekipleri"][h["ekip"]], h["nereye"], h["lok"]
        s = next((s for s in r["isler"] if s["lok"] == k and s["bas"] >= h["faz"][5]), None)
        if y not in ("giris", "cikis") and (s is None or s["parca"] and m["istek"] == "once_parca"):
            continue  # Hedefteki iş hiç başlamadı veya parça önceden istendi: erken hareket ayrıca kısıtlıdır.
        yuva = m[y]["yer"] if y == "cikis" else 1
        for t in range(onceki(k, h["faz"][0]), h["faz"][0]):
            a = next((tablo["manevra_araclari"][x["arac"]]["aci"] for x in reversed(r["hareketler"]) if x["kopru"] == h["kopru"] and x["faz"][0] <= t), K["aci"])
            varis = t + _don(a, V["aci"], K["derece_dk"]) + h["faz"][5] - h["faz"][1]
            bit = varis + h["faz"][6] - h["faz"][5]
            if (len({q for u, v, q in yer_dolu.get(y, []) if u <= t < v}) < yuva and all(bos(x["id"], t) and _icinde(x["acik"], t, bit) for x in (K, V, E))
                    and (y == "cikis" or _icinde(tablo["hatlar"][y]["acik"], t, varis + s["bit"] - s["bas"]))):
                return {"haksiz_bekleme"}
    for k in kayit:
        # Parçalar iş sırasından farklı sırada toplanabilir. Eşleme parça ve adetledir, aynı olanlarda oluş sırası geçerlidir.
        parcali, tes, top, ayir = {}, {}, {}, {}
        for hedef, satirlar in ((parcali, [(s["parca"], s["adet"], s) for s in r["isler"] if s["lok"] == k and s["parca"]]),
                                (tes, [(s["parca"], s["adet"], s) for s in r["ambar"] if s["lok"] == k and s["tur"] == "teslim"]),
                                (top, [(s["parca"], s["adet"], s) for s in r["ambar"] if s["lok"] == k and s["tur"] == "toplama"]),
                                (ayir, [(s[1], s[3], s[0]) for s in r["stok"] if s[2] == "ayirma" and s[4] == k])):
            for p, n, s in satirlar:
                hedef.setdefault((p, n), []).append(s)
        for s in (s for s in r["isler"] if s["lok"] == k):
            ilk = onceki(k, s["bas"])
            ad = (s["parca"], s["adet"]) if s["parca"] else None
            i = parcali[ad].index(s) if ad else None
            hat = tablo["hatlar"][s["hat"]]["acik"]
            for t in range(ilk if i is None else max(ilk, tes[ad][i]["varis"]), s["bas"]):
                bit = t + s["bit"] - s["bas"]
                if _icinde(hat, t, bit) and any(s["islem"] in e["yetki"] and _icinde(e["acik"], t, bit) and ekip_bos(e["id"], s["hat"], t) for e in m["ekipler"]):
                    return {"haksiz_bekleme"}
            if i is None:
                continue
            if any(gorevli_var(t, 2 * m["teslim"]) for t in range(max(ilk, top[ad][i]["bit"]), tes[ad][i]["bas"])):
                return {"haksiz_bekleme"}
            if m["istek"] == "hatta":
                raf = lambda t: next(x[5] for x in reversed(r["stok"]) if x[1] == s["parca"] and x[0] <= t)
                if any(raf(t) >= s["adet"] for t in range(ilk, ayir[ad][i])):
                    return {"haksiz_bekleme"}
        if any(gorevli_var(t, m["toplama"]) for ad in top for a, b in zip(ayir[ad], top[ad]) for t in range(a, b["bas"])):
            return {"haksiz_bekleme"}
    return set()

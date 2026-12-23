"""Saha akışı sınamalarının ortak küçük günleri. Hepsi sentetiktir."""
from itertools import combinations, combinations_with_replacement
import json
import random

GUN = [["06:00", "18:00"]]
saat = lambda t: f"{t // 60:02d}:{t % 60:02d}"


def gun(**yeni):
    """Elle hesaplanan küçük gün. Köprü 45 derece/dk döner, geçiş 1 dk, bağlama 1 dk, park açısı 270.

    Hareket süreleri: giriş→H1 varış 8, park 13. H1→H3 varış 11, park 13. H3→hazır varış 6, park 9. H3→H1 varış 8, park 13.
    """
    v = {
        "sema": "saha-akis-1", "kaynak": "sentetik", "birim": "dk", "ufuk": ["06:00", "18:00"],
        "ozellikler": {"yolcu": "Yolcu", "yuk": "Yük"}, "islemler": {"onarim": "Onarım", "ayar": "Ayar"},
        "saha": {"giris": {"ad": "Giriş", "aci": 180, "yer": 2}, "cikis": {"ad": "Hazır", "aci": 0, "yer": 4}, "ekip_gecis": 0, "azami_test": 2, "test_sure": 20, "serbest_sure": 10},
        "ambar": {"gorevliler": [{"id": "A1", "ad": "Görevli", "acik": GUN}], "toplama": 10, "teslim": 5, "kabul": 5, "istek": "hatta"},
        "kopruler": [{"id": "K1", "ad": "Köprü", "aci": 270, "derece_dk": 45, "gecis": 1, "acik": GUN}],
        "manevra_ekipleri": [{"id": "M1", "ad": "Ekip", "acik": GUN}],
        "manevra_araclari": [{"id": "V1", "ad": "Araç", "aci": 270, "baglama": 1, "acik": GUN}],
        "hatlar": [{"id": "H1", "ad": "Onarım", "aci": 90, "islem": ["onarim", "ayar"], "acik": GUN}, {"id": "H3", "ad": "Test", "aci": 315, "islem": ["test"], "acik": GUN}],
        "ekipler": [{"id": "E1", "ad": "Onarım", "yetki": ["onarim", "ayar"], "acik": GUN}, {"id": "T1", "ad": "Test", "yetki": ["test"], "acik": GUN},
                    {"id": "S1", "ad": "Serbest", "yetki": ["serbest"], "acik": GUN}],
        "parcalar": [{"id": "P1", "ad": "Valf", "stok": 1, "ikmal": []}],
        "lokomotifler": [lok("L1")],
        "gorevler": [gorev("G1", "L1", 460)],
        "kosullar": [{"id": "temel", "ad": "Temel", "degisim": []}], "duzenler": [{"id": "mevcut", "ad": "Mevcut", "degisim": []}],
        "tarama": {"lokomotif": "L1", "ust": 5},
    }
    return {**v, **yeni}


def lok(k, gelis=360, isler=(("onarim", 30, "P1", 1),), test=("gecti",), ozellik=("yolcu",)):
    return {"id": k, "ad": k, "ozellik": list(ozellik), "gelis": saat(gelis), "isler": [list(a) for a in isler], "test": list(test), "yeniden": ["ayar", 15]}


def yedek(k, ozellik=("yolcu",)):
    return {"id": k, "ad": k, "ozellik": list(ozellik), "gelis": "hazir", "isler": [], "test": [], "yeniden": None}


def gorev(k, plan, ihtiyac, donus=900, gerek=("yolcu",), hazirlik=10):
    return {"id": k, "ad": k, "kalkis": saat(ihtiyac + hazirlik), "donus": saat(donus), "hazirlik": hazirlik, "gerek": list(gerek), "plan": plan}


def rastgele(tohum):
    """Dar pencereli, kıt kaynaklı küçük gün. Her öğe bazı günlerde bağlayıcı olur."""
    z = random.Random(tohum)
    bas, son = 360, z.choice((840, 960, 1080))

    def pencere(alt=90):
        if z.random() < .45:
            return [[saat(bas), saat(son)]]
        a = z.randrange(bas, son - alt)
        b = z.randint(a + alt // 2, son)
        ek = [[saat(b + 10), saat(son)]] if b + 40 < son and z.random() < .6 else []
        return [[saat(a), saat(b)]] + ek

    acilar = z.sample(range(0, 360, 15), 9)
    hat = lambda i, islem: {"id": f"H{i}", "ad": f"Hat {i}", "aci": acilar[i + 3], "islem": islem, "acik": pencere(240)}
    hatlar = [hat(1, ["bakim"]), hat(2, z.choice((["onarim", "ayar"], ["onarim", "ayar", "bakim"]))), hat(3, z.choice((["test"], ["ayar", "test"])))]
    if z.random() < .3:
        hatlar.append(hat(4, z.choice((["test"], ["bakim", "onarim"]))))
    islem = lambda: z.choice((["bakim", z.randint(5, 70)], ["onarim", z.randint(5, 80), z.choice(("P1", "P2")), z.randint(1, 2)]))
    loklar = []
    for i in range(1, z.randint(2, 6) + 1):
        oz = z.choice((["yolcu"], ["yuk"], ["yolcu", "yuk"]))
        loklar.append(yedek(f"L{i}", oz) if i > 1 and z.random() < .2 else
                      {**lok(f"L{i}", z.randrange(bas, bas + 200), [islem() for _ in range(z.randint(0, 2))], z.choice((["gecti"], ["gecti"], ["kaldi", "gecti"], ["kaldi", "kaldi"])), oz),
                       "yeniden": z.choice((["ayar", z.randint(5, 40)], ["ayar", 20, "P2", 1]))})
    gorevler = []
    for i in range(1, z.randint(1, 5) + 1):
        ihtiyac = z.randrange(bas + 60, son - 120, 15)
        donus, x = z.randint(ihtiyac + 20, son), z.choice(loklar)
        if not any(g["plan"] == x["id"] for g in gorevler) and sum(g["_t"] == ihtiyac for g in gorevler) < 4:
            gorevler.append({**gorev(f"G{i}", x["id"], ihtiyac, donus, [z.choice(x["ozellik"])], z.choice((0, 10))), "_t": ihtiyac})
    ekip = lambda k, yetki: {"id": k, "ad": k, "yetki": yetki, "acik": pencere(150)}
    ekipler = [ekip("E1", z.choice((["bakim"], ["bakim", "onarim"]))), ekip("E2", ["ayar", "onarim"]), ekip("T1", z.choice((["test"], ["serbest", "test"]))), ekip("S1", ["serbest"])]
    ikmal = sorted({z.randrange(bas, son) for _ in range(z.randint(0, 2))})
    return gun(
        ufuk=[saat(bas), saat(son)], islemler={"bakim": "Bakım", "onarim": "Onarım", "ayar": "Ayar"},
        saha={"giris": {"ad": "Giriş", "aci": acilar[0], "yer": z.randint(1, 3)}, "cikis": {"ad": "Hazır", "aci": acilar[1], "yer": max(z.randint(1, 5), sum(x["gelis"] == "hazir" for x in loklar))},
              "ekip_gecis": z.choice((0, 5, 12)), "azami_test": 2, "test_sure": z.randint(5, 40), "serbest_sure": z.randint(3, 20)},
        ambar={"gorevliler": [{"id": f"A{i}", "ad": f"A{i}", "acik": pencere(150)} for i in range(1, z.randint(1, 2) + 1)], "toplama": z.randint(3, 30), "teslim": z.randint(1, 10), "kabul": z.randint(2, 20),
               "istek": z.choice(("hatta", "hatta", "geliste", "once_parca"))},
        kopruler=[{"id": f"K{i}", "ad": f"K{i}", "aci": z.randrange(360), "derece_dk": z.choice((15, 45, 90, 100)), "gecis": z.randint(1, 4), "acik": pencere(200)} for i in range(1, z.choice((1, 1, 2)) + 1)],
        manevra_ekipleri=[{"id": f"M{i}", "ad": f"M{i}", "acik": pencere(200)} for i in range(1, z.randint(1, 2) + 1)],
        manevra_araclari=[{"id": f"V{i}", "ad": f"V{i}", "aci": acilar[i + 1 if i == 1 else 8], "baglama": z.randint(1, 4), "acik": pencere(200)} for i in range(1, z.randint(1, 2) + 1)],
        hatlar=hatlar, ekipler=ekipler, lokomotifler=loklar,
        parcalar=[{"id": "P1", "ad": "Valf", "stok": z.randint(0, 3), "ikmal": [[saat(t), z.randint(1, 3)] for t in ikmal]}, {"id": "P2", "ad": "Kömür", "stok": z.randint(0, 4), "ikmal": []}],
        gorevler=[{k: v for k, v in g.items() if k != "_t"} for g in gorevler])


def tek_arac(tohum):
    """Tek lokomotif, tek kaynak takımı. Sonucu ayrı bir dakika taramasıyla hesaplanabilir."""
    v = rastgele(tohum)
    x = next(x for x in v["lokomotifler"] if x["gelis"] != "hazir")
    v["lokomotifler"], v["ambar"]["istek"] = [x], "hatta"
    v["gorevler"] = [gorev("G1", x["id"], 700, 800, [x["ozellik"][0]])]
    v["tarama"]["lokomotif"] = x["id"]
    for ad in ("kopruler", "manevra_ekipleri", "manevra_araclari"):
        v[ad] = v[ad][:1]
    v["ambar"]["gorevliler"] = v["ambar"]["gorevliler"][:1]
    return v


def dar_gun(bas, son, loklar, gorevler, yer, ust=1):
    """Başı ve sonu istenen dakikada olan küçük gün. Bütün kaynaklar gün boyu açıktır. Son araç sahaya gelen ve taranandır."""
    v = json.loads(json.dumps(gun()).replace("06:00", saat(bas)).replace("18:00", saat(son)))
    v["saha"]["cikis"]["yer"] = yer
    return {**v, "lokomotifler": loklar, "gorevler": gorevler, "tarama": {"lokomotif": loklar[-1]["id"], "ust": ust}}


def kucuk_gunler(kac, bas=360, sure=3):
    """Birkaç dakikalık günde görevlerin bütün birleşimleri. Her dakika günün başına veya sonuna bitişiktir. L9 gelir ama bu sürede hazır olamaz."""
    son = bas + sure
    secenek = [(t, h, d, plan, gerek) for t in range(bas, son) for h in (0, 1) for d in range(t + h + 1, son + 1)
               for plan, gerek in (("L1", "yolcu"), ("L2", "yolcu"), ("L2", "yuk"), ("L9", "yolcu"))]
    for hazir, yer in ((("L1",), 1), (("L1", "L2"), 2), (("L1", "L2"), 3))[:2 if kac > 2 else 3]:
        loklar = [*(yedek(k, ("yolcu",) if k == "L1" else ("yolcu", "yuk")) for k in hazir), lok("L9", bas, [])]
        ortak = dar_gun(bas, son, loklar, [], yer)
        for s in combinations_with_replacement([x for x in secenek if x[3] in (*hazir, "L9")], kac):
            if not any(a[3] == b[3] and a[0] < b[2] and b[0] < a[2] for a, b in combinations(s, 2)):  # Planda çifte tahsis girdide zaten yasaktır.
                yield {**ortak, "gorevler": [gorev(f"G{i}", plan, t, d, [gerek], h) for i, (t, h, d, plan, gerek) in enumerate(s, 1)]}


def dakika(tohum, ilk=False):
    """Az hazır yerli, eş saatli görevli gün. İhtiyaç, kalkış ve dönüş anları bilerek çakışır, hazırlık çoğunlukla 0'dır, bazı görevler günün son dakikasındadır.

    ilk: görevler günün ilk dakikasında ve hemen ardından da başlar, en az bir araç baştan hazırdır.
    """
    z = random.Random(f"{'ilk' if ilk else 'dakika'}-{tohum}")
    yer, son = z.choice((1, 1, 1, 2, 2, 3)), 1080
    oz = lambda: z.choice((["yolcu"], ["yolcu"], ["yuk"], ["yolcu", "yuk"]))
    hazir = z.randint(1 if ilk else 0, yer)
    loklar = [yedek(f"L{i}", oz()) if i <= hazir else lok(f"L{i}", z.randrange(360, 400), [], z.choice((["gecti"], ["gecti"], ["gecti"], ["kaldi", "gecti"])), oz()) for i in range(1, hazir + z.randint(2, 5) + 1)]
    anlar = sorted(z.sample(range(400, 760, 20), 4)) + [z.choice((son - 2, son - 1, 900))]
    if ilk:
        anlar[:2] = [360, z.choice((361, 362, 365))]
    gorevler = []
    for t in anlar:
        for _ in range(z.randint(1, 4)):
            x, hazirlik = z.choice(loklar), z.choice((0, 0, 0, 1, 20))
            kalkis = t + hazirlik
            donus = z.choice([u for u in (*anlar, kalkis + 1, kalkis + z.randint(5, 90), son) if kalkis < u <= son] or [son])
            if kalkis >= son or len(gorevler) == 8 or any(g["plan"] == x["id"] and t < g["_d"] and g["_t"] < donus for g in gorevler):
                continue
            gorevler.append({**gorev(f"G{len(gorevler) + 1}", x["id"], t, donus, [z.choice(x["ozellik"])], hazirlik), "_t": t, "_d": donus})
    v = gun(lokomotifler=loklar, gorevler=[{k: d for k, d in g.items() if k[0] != "_"} for g in gorevler], tarama={"lokomotif": loklar[-1]["id"], "ust": 1})
    v["saha"].update(cikis={"ad": "Hazır", "aci": 0, "yer": yer}, giris={"ad": "Giriş", "aci": 180, "yer": z.randint(1, 3)}, test_sure=z.randint(1, 4), serbest_sure=1)
    return v

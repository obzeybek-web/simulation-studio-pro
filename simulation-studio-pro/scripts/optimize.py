"""OPT2 · İki vardiyalı sentetik günlük deney. Yalnız küçük sonlu uzayda kesinlik."""
import json
import sys
from itertools import product
from math import sqrt
from pathlib import Path
from random import Random
from time import monotonic

if __package__:
    from .horizon import gerekli, oku as json_oku, Hata
else:
    from horizon import gerekli, oku as json_oku, Hata

ORNEK = Path(__file__).resolve().parents[1] / "examples" / "optimize.json"
SINIR = dict(butce_tl=(0, 10000), servis_yuzde=(1, 100), is_degeri_tl=(1, 1000),
             deneme=(1, 1000), sure_ms=(0, 60000), tohum=(0, 2**31 - 1))
BAZ = (1, 2, 0, 0, 0, 0)
ALAN = [range(1, 4), range(1, 4), range(3), range(2), range(2), range(3)]
UZAY = list(product(*ALAN))
YONTEM = ("sayim", "kisit", "komsu", "genetik", "bayes")


def oku(yol=None, izin=False):
    if yol is None:
        return json_oku(ORNEK, True)
    gerekli(izin is True, "Yerel dosya izni gerekli.")
    p = Path(yol)
    gerekli(not p.drive.startswith("\\") and ":" not in str(p)[len(p.drive):]
            and not any(d.is_symlink() or d.is_junction() for d in p.parents),
            "Doğrudan yerel yol gerekli.")
    return json_oku(p, izin)


def dogrula(v):
    sabit = dict(sema="opt-1", kaynak="sentetik", para="TL")
    gerekli(type(v) is dict and set(v) == set(sabit) | set(SINIR) | {"talep", "ek_yuk"}
            and all(v[k] == a for k, a in sabit.items()), "Şema veya alanlar geçersiz.")
    for k, (a, b) in SINIR.items():
        gerekli(type(v[k]) is int and a <= v[k] <= b, f"{k} aralık dışı veya türü yanlış.")
    for k in ("talep", "ek_yuk"):
        gerekli(type(v[k]) is list and len(v[k]) == 2
                and all(type(n) is int and int(k == "talep") <= n <= 500 for n in v[k]),
                "İki vardiya için tam iş sayıları gerekli.")


def gider(x):
    a, b, bakim, stok, rota, yat = x
    return max(0, a+b-3)*30 + bool(bakim)*15 + stok*10 + rota*12 + (0, 45, 55)[yat]


def olc(x, talep):
    a, b, bakim, stok, rota, yat = x
    kapasite, bekleme, dakika = [], 0, 0
    sure = 10 - rota - 2*(yat == 2)
    for i, (kisi, n) in enumerate(zip((a, b), talep), 1):
        durus = (9 if bakim else 22) + 10*(not stok) + 2*(i == bakim)
        dakika += 200-durus
        paralel = kisi + (yat == 1)
        kapasite.append(paralel*((200-durus)//sure))
        grup, kalan = divmod(n, paralel)
        bekleme += n*durus + sure*(paralel*grup*(grup-1)//2 + kalan*grup)
    hizmet = sum(map(min, kapasite, talep))
    return dict(karar=list(x), kisi=a+b, gider_tl=gider(x), yatirim_tl=(0,45,55)[yat],
                acik_dk=dakika, planli_dk=400, kullanilabilirlik=dakika/400,
                kapasite=kapasite, is_gun=sum(kapasite), hizmet=hizmet, talep=sum(talep),
                servis=hizmet/sum(talep), toplam_bekleme_dk=bekleme, ortalama_dk=bekleme/sum(talep))


def hedef(s, v):
    return s["acik_dk"] >= 380 and 100*s["hizmet"] >= v["servis_yuzde"]*s["talep"]


def denetle(s, v):
    """Arama puanından bağımsız fizibilite kontrolü."""
    gerekli(type(s.get("karar")) is list and all(type(z) is int for z in s["karar"])
            and tuple(s["karar"]) in UZAY, "Karar kümesi geçersiz.")
    a, b, m, k, r, y = s["karar"]
    maliyet = max(a+b-3, 0)*30 + (0,15,15)[m] + 10*k + 12*r + (0,45,55)[y]
    d = (22,9,9)[m] + (10,0)[k]
    kalan = [200-d-2*(m == i) for i in (1,2)]
    hiz = (10,10,8)[y]-r
    adet = [(p + (0,1,0)[y])*(t//hiz) for p,t in zip([a,b], kalan)]
    isler = sum(min(n,c) for n,c in zip(v["talep"], adet))
    gerekli(tuple(s["karar"]) in UZAY and maliyet == s["gider_tl"] <= v["butce_tl"]
            and s["kapasite"] == adet and s["is_gun"] == sum(adet)
            and s["talep"] == sum(v["talep"]) and s["planli_dk"] == 400
            and s["kisi"] == a+b and s["yatirim_tl"] == (0,45,55)[y]
            and s["kullanilabilirlik"] == sum(kalan)/400 and s["servis"] == isler/sum(v["talep"])
            and isler == s["hizmet"] and sum(kalan) == s["acik_dk"] >= 380
            and isler*100 >= v["servis_yuzde"]*sum(v["talep"]), "Kısıt denetimi başarısız.")


def kisitli(tavan, atama=()):
    # En ucuz tamamlama bile bütçeyi aşıyorsa dalı kes. Zorunlu bakım ve stok.
    if gider(atama + tuple(min(d) for d in ALAN[len(atama):])) > tavan:
        return
    i = len(atama)
    if i == len(ALAN):
        yield atama
    else:
        for a in ALAN[i]:
            if i in (2,3) and not a:
                continue
            yield from kisitli(tavan, atama+(a,))


class Bayes:
    """Doğrusal Gauss önseli, birim gözlem gürültüsü ve Thompson örnekleme."""
    def __init__(self):
        self.f = {x: [1] + [int(a == b) for a,d in zip(x, ALAN) for b in list(d)[1:]]
                  for x in UZAY}
        self.n = range(len(self.f[BAZ]))
        self.mu = [0.0 for i in self.n]
        self.c = [[float(i == j) for i in self.n] for j in self.n]

    def guncelle(self, x, puan):
        f = self.f[x]
        cf = [sum(a*b for a,b in zip(satir, f)) for satir in self.c]
        payda = 1 + sum(a*b for a,b in zip(cf, f))
        fark = puan - sum(a*b for a,b in zip(self.mu, f))
        for i in self.n:
            self.mu[i] += cf[i]*fark/payda
            for j in self.n:
                self.c[i][j] -= cf[i]*cf[j]/payda

    def sec(self, kalan, rng):
        l = [[0.0 for _ in self.n] for _ in self.n]
        z = [rng.gauss(0,1) for _ in self.n]
        ornek = []
        for i in self.n:
            for j in range(i+1):
                t = self.c[i][j] - sum(l[i][k]*l[j][k] for k in range(j))
                l[i][j] = sqrt(t) if i == j else t/l[j][j]
            ornek.append(self.mu[i] + sum(a*b for a,b in zip(l[i], z)))
        return min(kalan, key=lambda x: sum(a*b for a,b in zip(self.f[x], ornek)))


def ara(v, yontem, limit):
    dogrula(v)
    gerekli(yontem in YONTEM and type(limit) is int and 1 <= limit <= 1000, "Arama geçersiz.")
    bitis = monotonic()+v["sure_ms"]/1000
    rng = Random(v["tohum"])
    kalan = list(kisitli(v["butce_tl"])) if yontem == "kisit" else UZAY.copy()
    vekil = Bayes() if yontem == "bayes" else None
    puan, iyi, neden = {}, None, "tam"
    while kalan:
        if monotonic() >= bitis:
            neden = "süre"
            break
        if len(puan) >= limit:
            neden = "deneme"
            break
        if yontem == "komsu" and puan:
            lider = min(puan, key=puan.get)
            komsu = [x for x in kalan if sum(a != b for a,b in zip(x,lider)) == 1]
            x = rng.choice(komsu or kalan)
        elif yontem == "genetik":
            if len(puan) < 6:
                x = rng.choice(kalan)
            else:
                anne, baba = rng.sample(sorted(puan, key=puan.get)[:6], 2)
                i = rng.randrange(1,6)
                gen = list(anne[:i]+baba[i:])
                j = rng.randrange(6)
                gen[j] = rng.choice([a for a in ALAN[j] if a != gen[j]])
                x = tuple(gen) if tuple(gen) in kalan else rng.choice(kalan)
        elif vekil:
            x = vekil.sec(kalan, rng)
        else:
            x = kalan[0]
        kalan.remove(x)
        s = olc(x, v["talep"])
        fazla = max(0, gider(x)-v["butce_tl"])
        uygun = not fazla and hedef(s,v)
        puan[x] = (gider(x)/200 if uygun else 2 + fazla/100
                    + max(0,380-s["acik_dk"])/20
                    + max(0,v["servis_yuzde"]-100*s["servis"])/10)
        if vekil:
            vekil.guncelle(x, puan[x])
        if uygun and (iyi is None or (gider(x), x) < (iyi["gider_tl"], tuple(iyi["karar"]))):
            iyi = s
    if iyi:
        denetle(iyi,v)
    kesin = neden == "tam"
    alt = (iyi["gider_tl"] if iyi else None) if kesin else 25
    return dict(yontem=yontem, durum=("optimum" if iyi else "uygunsuz") if kesin else "kesildi",
                neden=neden, denenen=len(puan), limit=limit, alt_tl=alt, secim=iyi,
                ihlal=0 if iyi else None, tohum=v["tohum"], sure_ms=v["sure_ms"])


def surekli(tur, alt, ust, sure_ms):
    """Tek değişkenli doğrusal ve dışbükey karesel örnekler."""
    gerekli(tur in ("LP","NLP") and all(type(a) is int and 0 <= a <= 60000
            for a in (alt,ust,sure_ms)), "Sürekli örnek geçersiz.")
    son = monotonic()+sure_ms/1000
    if monotonic() >= son:
        return dict(durum="kesildi", alt=0, tur=tur)
    if alt > ust:
        return dict(durum="uygunsuz", alt=None, tur=tur)
    x = alt if tur == "LP" else min(ust, max(alt, 5.5))
    deger = 2*x if tur == "LP" else (x-5.5)**2
    return dict(durum="optimum", x=x, deger=deger, alt=deger, ihlal=0, tur=tur)

def cevap(aday, amac, puan):
    secim = min(aday, key=lambda s: (puan(s),s["gider_tl"],s["karar"]), default=None)
    return dict(amac=amac, secim=secim, uygun_sayisi=len(aday),
                durum="optimum" if secim else "uygunsuz",
                amac_alt=puan(secim) if secim else None)


def vektor(s):
    return s["gider_tl"], -s["hizmet"], s["toplam_bekleme_dk"]


def baskin(a, b):
    return a != b and all(x <= y for x,y in zip(a,b))


def plan(veri):
    v = veri.copy() if type(veri) is dict else veri
    dogrula(v)
    normal = v["talep"]
    yogun = [x+y for x,y in zip(normal, v["ek_yuk"])]
    baz = olc(BAZ, normal)
    tavan = v["butce_tl"]
    tum = []
    for x in UZAY:
        s, stres = olc(x, normal), olc(x, yogun)
        fark = s["hizmet"]-baz["hizmet"]
        brut = fark*v["is_degeri_tl"]
        net = brut-s["gider_tl"]
        s.update(ek_is=fark, brut_tl=brut, net_tl=net,
                 roi=net/s["yatirim_tl"] if s["yatirim_tl"] else None,
                 yogun_hizmet=stres["hizmet"], yogun_talep=sum(yogun),
                 yogun_hedef=hedef(stres,v))
        tum.append(s)
    uygun = [s for s in tum if s["gider_tl"] <= tavan]
    hedefli = [s for s in uygun if hedef(s,v)]
    for s in hedefli:
        denetle(s,v)
    personel = sorted([s for s in tum if s["karar"][2:] == [0]*4 and s["karar"][1] >= 2],
                      key=lambda s:s["kisi"])
    yari = [s for s in personel if s["gider_tl"] <= tavan and
            2*s["toplam_bekleme_dk"] <= baz["toplam_bekleme_dk"]]
    gideri = lambda s:s["gider_tl"]
    performans = lambda s:-s["hizmet"]
    q = {
        "191": cevap([s for s in uygun if s["acik_dk"] >= 380], "En az %95 açık süre, en az TL", gideri),
        "192": cevap(yari, "Baz ortalama beklemenin en çok yarısı, en az kişi", lambda s:s["kisi"]),
        "193": cevap(uygun, "En çok karşılanan iş", performans),
        "194": cevap(hedefli, "Açık süre ve servis hedefleri, en az TL", gideri),
        "195": cevap([s for s in uygun if not s["yatirim_tl"]],
                     "Mevcut tesiste en çok iş/gün, tam yük", lambda s:-s["is_gun"]),
        "196": cevap([s for s in uygun if s["yatirim_tl"]], "En yüksek net yatırım faydası",
                     lambda s:-s["net_tl"]),
        "197": cevap([s for s in uygun if not s["gider_tl"] and s["kisi"] == 3],
                     "Üç mevcut kişiyle en çok karşılanan iş", performans)}
    q["192"]["denemeler"] = [dict(ekip=s["karar"][:2], ortalama_dk=s["ortalama_dk"],
                                gider_tl=gideri(s), uygun=s in yari) for s in personel]
    q["193"]["ek_30_tl_is_farki"] = (max(s["hizmet"] for s in tum if gideri(s)<=tavan+30)
                                     -q["193"]["secim"]["hizmet"])
    pareto = [s for s in uygun if not any(baskin(vektor(t), vektor(s)) for t in uygun)]
    # Karar önce verilir. Her plan aynı iki dala uygulanır.
    agac = cevap(uygun, "Eş olasılıklı iki dalda en yüksek ortalama hizmet",
                 lambda s:-(s["hizmet"]+s["yogun_hizmet"])/2)
    saglam = cevap([s for s in hedefli if s["yogun_hedef"]], "İki dalda hedef, en az TL", gideri)
    if saglam["secim"]:
        denetle(olc(tuple(saglam["secim"]["karar"]),yogun),dict(v,talep=yogun))
    siralar = []
    for agirlik in (10,30):
        siralar.append(dict(is_agirligi=agirlik, tl_agirligi=1, dakika_agirligi=1,
                            **cevap(pareto,"TL + toplam dakika − ağırlık × hizmet",
                                    lambda s:gideri(s)+s["toplam_bekleme_dk"]-agirlik*s["hizmet"])))
    return dict(sema="opt-sonuc-1", kaynak="sentetik", girdi=v, uzay=len(tum), baz=baz,
                cevaplar=q, pareto=pareto, agac=agac, saglam=saglam, duyarlilik=siralar,
                aramalar=[ara(v,t,v["deneme"]) for t in YONTEM],
                surekli=[surekli(t,2,9,v["sure_ms"]) for t in ("LP","NLP")],
                karar_sirasi=["ilk kişi","ikinci kişi","bakım vardiyası","yedek","kısa rota","yatırım"],
                sinir="Bir sentetik gün. Deneme ve süre yalnız aramalara uygulanır. Cevaplar tam sayımdır.")


def calistir(args):
    if not args:
        return plan(oku())
    if len(args) == 3:
        if args[0] == "--yerel-izin":
            args = args[1:]+args[:1]
        if args[0] == "--dosya" and args[2] == "--yerel-izin" and not args[1].startswith("--"):
            return plan(oku(args[1],True))
    raise Hata("Kullanım · optimize.py [--dosya veri.json --yerel-izin]")


if __name__ == "__main__":
    try:
        print(json.dumps(calistir(sys.argv[1:]), ensure_ascii=False, allow_nan=False))
    except Hata as hata:
        print(f"Deney durdu · {hata}", file=sys.stderr)
        sys.exit(2)
    except (OSError, ValueError, ArithmeticError, RuntimeError, TypeError, KeyError):
        print("Deney durdu · Dosya veya biçim geçersiz.", file=sys.stderr)
        sys.exit(2)

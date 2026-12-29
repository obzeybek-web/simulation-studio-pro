"""model-1 için olay motoru: tek koşu (kos), tekrarlar, aralık, kısıt ve öneri (sonuc).

Aynı anda sıra: bitiş, geliş, atama, terk, sınır. Bu sırayı SimPy'nin olay önceliği sağlar; 0 ufuk durdurmasınındır.
An bir kez toplanır, fark alınıp yeniden toplanmaz.
"""
import base64
from bisect import bisect_left, bisect_right, insort
from fractions import Fraction
from functools import lru_cache
from heapq import heappop, heappush
from itertools import takewhile
from math import inf, log
import random
import struct

from simpy import Environment, Event

import aralik
import dil

BITIS, GELIS, ATAMA, TERK, SINIR = 1, 2, 3, 4, 5
DURUMLAR = "biten", "red", "terk", "bekleyen", "islemde"


class Olay(Event):
    """Timeout gibi kurulur, tek farkı önceliği seçmesidir."""
    _ok = True

    def __init__(self, env, oncelik, gecikme, islev, yuk=None):
        self.env, self.callbacks, self._value = env, [islev], yuk
        env.schedule(self, oncelik, gecikme)


class Is:
    """Sistemdeki tek iş. satir: (0, liste sırası) veya (tür sırası + 1, tür içindeki sıra)."""
    __slots__ = ("satir", "ad", "tur", "sure", "sabir", "kaynaklar", "gelis", "sayilir",
                 "asama", "giris", "anahtar", "bekliyor", "bekleme", "bitis", "iz")

    def __init__(self, satir, ad, tur, sure, sabir, kaynaklar=None):
        self.satir, self.ad, self.tur, self.sure, self.sabir, self.kaynaklar = satir, ad, tur, sure, sabir, kaynaklar
        self.bekliyor, self.bekleme = False, 0


def cek(d, r):
    """Dağılımdan tek değer. r: akışın random.Random nesnesi."""
    ad = d["dagilim"]
    if ad == "sabit":
        return d["deger"]
    if ad == "ustel":
        return -d["ortalama"] * log(1 - r.random())
    if ad == "duzgun":
        return d["alt"] + (d["ust"] - d["alt"]) * r.random()
    if ad == "ucgen":
        return r.triangular(d["alt"], d["ust"], d["tepe"])
    carpim = 1.0  # Erlang
    for _ in range(d["k"]):
        carpim *= 1 - r.random()
    return -d["ortalama"] / d["k"] * log(carpim)


@lru_cache(maxsize=256)
def _acilislar(dongu, acik, ufuk, tipler):
    if dongu is None:
        return [(a, inf if b is None else b) for a, b in acik if a < ufuk]
    dt = type(dongu) is int
    fd = Fraction(repr(dongu))
    hazir = [(a, None if dt and type(a) is int else Fraction(repr(a)),
              b, None if b is None or dt and type(b) is int else Fraction(repr(b))) for a, b in acik]
    kat = int(ufuk // dongu) + 1 if dt and type(ufuk) is int else int(Fraction(repr(ufuk)) // fd) + 1
    sonuc = []
    for j in range(kat):
        for a, fa, b, fb in hazir:
            bas = a + j * dongu if fa is None else float(fa + j * fd)
            if bas < ufuk:
                sonuc.append((bas, inf if b is None else b + j * dongu if fb is None else float(fb + j * fd)))
    return sonuc


def acilislar(vardiya, ufuk):
    """Ufuktan önce başlayan açık aralıklar, sırayla."""
    if vardiya is None:
        return [(0, inf)]
    dongu, acik = vardiya["dongu"], tuple(map(tuple, vardiya["acik"]))
    return _acilislar(dongu, acik, ufuk, (type(dongu) is int, *(type(x) is int for ab in acik for x in ab)))


def _yetisir(t, sure, b):
    """İşin kapanışa yetişip yetişmediğini ondalık sapmadan etkilenmeden denetler."""
    if type(t) is int and type(sure) is int and type(b) is int:
        return t + sure <= b
    x = t + sure
    if b == inf or abs(x - b) > 1e-9 * max(1, b):
        return x <= b
    if Fraction(repr(t)) + Fraction(repr(sure)) <= Fraction(repr(b)):
        return True
    return type(t) is float and len(repr(t)) > 16 and x <= b * (1 + 1e-15)


def olcu_listesi(m):
    """Koşuda hesaplanan ölçüler: istenenler, sonra amaç, sonra kısıtlar."""
    return m["olculer"] + ([m["amac"]["olcu"]] if m["amac"] else []) + [k["olcu"] for k in m["kisitlar"]]


def bol(pay, payda):
    return pay / payda if payda else None


class Kosu:
    def __init__(self, m, secenek, tekrar, iz, mudahale=()):
        karar = m["karar"]
        alan, deger = (None, None) if secenek is None else (karar["alan"], karar["secenekler"][secenek])
        self.m, self.tekrar, self.env = m, tekrar, Environment()
        self.kisa = (deger if alan == "kural" else m["kural"]) == "kisa"
        self.esit_kisa = m["esitlik"] == "kisa"
        self.adet = [deger if alan == "adet" and k["ad"] == karar["kaynak"] else k["adet"] for k in m["kaynaklar"]]
        self.isinma, self.ufuk = m["isinma"], inf if m["ufuk"] is None else m["ufuk"]
        self.kaynak_no = {k["ad"]: i for i, k in enumerate(m["kaynaklar"])}
        self.asama_kaynak = [[self.kaynak_no[ad] for ad in a["kaynaklar"]] for a in m["asamalar"]]
        ek = {self.kaynak_no[ad] for x in m["isler"] or () for ad in x["kaynaklar"] or ()}  # yalnız tek aşamalı modelde
        self.asama_kume = [{*liste, *ek} for liste in self.asama_kaynak]
        self.acik = [acilislar(k["vardiya"], self.ufuk) for k in m["kaynaklar"]]

        self.bos = [list(range(1, adet + 1)) for adet in self.adet]  # kaynak başına boş birimler, yığın
        self.kuyruk = [[] for _ in m["asamalar"]]                    # aşama başına (anahtar, iş), sıralı
        self.hizmette = {}  # Küme değil: gezinti sırası sabit kalmalı, yoksa toplam son basamakta koşudan koşuya değişir.
        self.atama_kurulu = False

        self.son, self.son_bitis = 0, None
        self.calisma = [0] * len(self.adet)
        self.sayim = dict.fromkeys(("gelen",) + DURUMLAR, 0)
        self.esikler = {o["esik"] for o in olcu_listesi(m) if o["ad"] == "asan_pay"}
        self.toplam = [dict.fromkeys(("gelen",) + DURUMLAR + ("bekleme", "en_uzun", "sistem", "kuyruk"), 0)
                       | {"asan": dict.fromkeys(self.esikler, 0)} for _ in m["turler"]]
        self.uretilen = [0] * len(m["turler"])
        self.izler = [] if iz else None
        self.kapali, self.ek, ust = [[] for _ in self.adet], [[] for _ in self.adet], list(self.adet)
        for x in mudahale:
            k, t0 = self.kaynak_no[x["kaynak"]], x["an"]
            t1 = inf if x["sure"] is None else t0 + x["sure"]
            if x["tur"] == "kapat":
                self.kapali[k].append((t0, t1))
            else:
                self.ek[k].append((ust[k] + 1, ust[k] + x["adet"], t0, t1))
                ust[k] += x["adet"]

    # Girdi

    def akis(self, tur, ad):
        return random.Random(f"{self.m['tohum']}|{self.tekrar}|{tur}|{ad}")

    def cekici(self, i, on=""):
        """i. türün süre ve sabırlarını çeken işlev. Yalnız dolu aşamalar çekilir. on: liste işlerinde "l"."""
        tur, n = self.m["turler"][i], len(self.kuyruk)
        sure_akis = [self.akis(i, f"{on}sure{a}") for a in range(n)]
        sabir_akis = [self.akis(i, f"{on}sabir{a}") for a in range(n)]

        def cek_is(sure=None):
            if sure is None:
                sure = [None if d is None else cek(d, r) for d, r in zip(tur["sure"], sure_akis)]
            if tur["sabir"] is None:
                return sure, None
            return sure, [None if s is None else cek(tur["sabir"], r) for s, r in zip(sure, sabir_akis)]
        return cek_is

    def _uretim(self, i):
        """i. türün gelişlerini (gecikme, an, süre, sabır) diye üretir."""
        tur, akis, cek_is = self.m["turler"][i], self.akis(i, "gelis"), self.cekici(i)
        g = cek(tur["gelis"], akis) if tur["ilk"] is None else tur["ilk"]
        an = 0
        while True:
            yield g, (an := an + g), *cek_is()
            g = cek(tur["gelis"], akis)

    def uretec(self, i):
        """i. türün sürekli gelişleri."""
        akis = self._uretim(i)
        def gelis(olay=None):
            if olay is not None:
                self.uretilen[i] += 1
                self.gelsin(Is((i + 1, self.uretilen[i]), None, i, *olay.value))
            g, _, sure, sabir = next(akis)
            Olay(self.env, GELIS, g, gelis, (sure, sabir))
        gelis()

    def kur(self):
        """Mutlak anlı olaylar saat 0 iken planlanır."""
        m = self.m
        tur_no = {t["ad"]: i for i, t in enumerate(m["turler"])}
        if m["isler"]:
            cekiciler = [self.cekici(i, "l") for i in range(len(m["turler"]))]
            for no, x in enumerate(m["isler"], 1):
                i = tur_no[x["tur"]]
                ozel = x["kaynaklar"] and [self.kaynak_no[ad] for ad in x["kaynaklar"]]
                j = Is((0, no), x["ad"], i, *cekiciler[i](x["sure"]), ozel)
                Olay(self.env, GELIS, x["an"], lambda olay: self.gelsin(olay.value), j)
        for i, tur in enumerate(m["turler"]):
            if tur["gelis"] is not None:
                self.uretec(i)
        for an in {a for acik in self.acik for a, _ in acik}:
            Olay(self.env, ATAMA, an, self.ata)
        for k, liste in enumerate(self.ek):
            for a, b, t0, t1 in liste:
                Olay(self.env, BITIS, t0, self.katil, (k, a, b))
                Olay(self.env, ATAMA, t0, self.ata)
                if t1 < inf:
                    Olay(self.env, BITIS, t1, self.ayrilsin, (k, a, b))
        for t1 in sorted({b for liste in self.kapali for _, b in liste if b < inf}):
            Olay(self.env, ATAMA, t1, self.ata)

    # Olaylar

    def gelsin(self, j):
        j.gelis = self.env.now
        j.sayilir = j.gelis >= self.isinma
        self.sayim["gelen"] += 1
        self.gir(j, 0)

    def gir(self, j, a):
        """İş, a veya sonraki ilk dolu aşamanın kuyruğuna girer. Yoksa sistemden çıkar."""
        t = self.son = self.env.now
        while a < len(j.sure) and j.sure[a] is None:
            a += 1
        if a == len(j.sure):
            return self.kapat(j, "biten", t)
        sure, kuyruk, sinir = j.sure[a], self.kuyruk[a], self.m["asamalar"][a]["sinir"]
        j.asama, j.giris, j.bekliyor = a, t, True
        j.anahtar = (self.m["turler"][j.tur]["oncelik"], sure if self.kisa else 0, t, sure if self.esit_kisa else 0, j.satir)
        insort(kuyruk, (j.anahtar, j))
        if self.izler is not None:
            j.iz = {"no": j.satir, "is": j.ad, "tur": self.m["turler"][j.tur]["ad"], "asama": a + 1, "kaynak": None,
                    "birim": None, "gelis": t, "baslangic": None, "bitis": None, "bekleme": None, "durum": None}
            self.izler.append(j.iz)
        if j.sabir is not None:
            Olay(self.env, TERK, j.sabir[a], self.terk, (j, a))
        if sinir is not None and len(kuyruk) > sinir:
            Olay(self.env, SINIR, 0, self.sinirla, a)
        self.atama_iste()

    def atama_iste(self):
        if not self.atama_kurulu:
            self.atama_kurulu = True
            Olay(self.env, ATAMA, 0, self.ata)

    def ata(self, _):
        """Bekleyenleri sıra anahtarıyla bir kez gezer. Boş ve açık kaynağı kalmayan aşamanın kuyruğu atlanır."""
        self.atama_kurulu = False
        t, tasma, kuyruk = self.env.now, self.m["tasma"], self.kuyruk
        kapanis = {k: b for k, bos in enumerate(self.bos) if bos and (b := self.kapanis(k, t)) is not None}
        imlec = [0] * len(kuyruk)
        while kapanis:
            adaylar = [(q[i], a) for a, (q, i) in enumerate(zip(kuyruk, imlec))
                       if i < len(q) and not self.asama_kume[a].isdisjoint(kapanis)]
            if not adaylar:
                return
            (_, j), a = min(adaylar)
            for k in j.kaynaklar or self.asama_kaynak[a]:
                if k in kapanis and (tasma or _yetisir(t, j.sure[a], kapanis[k])):
                    del kuyruk[a][imlec[a]]
                    self.basla(j, k, t)
                    if not self.bos[k]:
                        del kapanis[k]
                    break
            else:
                imlec[a] += 1

    def kapanis(self, k, t):
        """Kaynağın t anında içinde olduğu açık aralığın sonu. Kapalıysa None."""
        if any(a <= t < b for a, b in self.kapali[k]):
            return None
        i = bisect_right(self.acik[k], (t, inf)) - 1
        return self.acik[k][i][1] if i >= 0 and t < self.acik[k][i][1] else None

    def basla(self, j, k, t):
        sure = j.sure[j.asama]
        birim, j.bitis = heappop(self.bos[k]), t + sure
        self.ayril(j, t, "bitti" if j.bitis <= self.ufuk else "islemde")
        if self.izler is not None:
            j.iz.update(kaynak=self.m["kaynaklar"][k]["ad"], birim=birim, baslangic=t, bitis=j.bitis)
        self.calisma[k] += self.ortu(t, j.bitis)
        self.hizmette[j] = None
        Olay(self.env, BITIS, sure, self.bitir, (j, k, birim))

    def katil(self, olay):
        k, a, b = olay.value
        self.bos[k] = sorted((*self.bos[k], *range(a, b + 1)))

    def ayrilsin(self, olay):
        k, a, b = olay.value
        self.bos[k] = sorted(i for i in self.bos[k] if not a <= i <= b)

    def bitir(self, olay):
        j, k, birim = olay.value
        if not any(a <= birim <= b and self.env.now >= t1 for a, b, _, t1 in self.ek[k]):
            heappush(self.bos[k], birim)
        self.hizmette.pop(j, None)
        self.gir(j, j.asama + 1)
        self.atama_iste()

    def terk(self, olay):
        j, a = olay.value
        if j.bekliyor and j.asama == a:
            self.cikar(j, bisect_left(self.kuyruk[a], (j.anahtar,)), "terk")

    def sinirla(self, olay):
        """Fazlası, bu anda girenlerin sıradaki sonuncusundan başlanarak reddedilir."""
        a = olay.value
        kuyruk, i = self.kuyruk[a], len(self.kuyruk[a])
        while len(kuyruk) > self.m["asamalar"][a]["sinir"]:
            i -= 1
            if kuyruk[i][1].giris == self.env.now:
                self.cikar(kuyruk[i][1], i, "red")

    # Sayım

    def cikar(self, j, i, durum):
        """Hizmet almadan sistemden çıkış. i: kuyruktaki yeri."""
        t = self.son = self.env.now
        del self.kuyruk[j.asama][i]
        self.ayril(j, t, durum)
        self.kapat(j, durum, t)

    def ortu(self, a, b):
        """[a, b] ile ölçüm penceresinin ortak süresi."""
        return max(0, min(b, self.ufuk) - max(a, self.isinma))

    def ayril(self, j, t, durum):
        """Bekleme t anında biter."""
        j.bekliyor = False
        j.bekleme += t - j.giris
        self.toplam[j.tur]["kuyruk"] += self.ortu(j.giris, t)
        if self.izler is not None:
            j.iz.update(bekleme=t - j.giris, durum=durum)

    def kapat(self, j, durum, t):
        """İşin sistemdeki son durumu."""
        self.sayim[durum] += 1
        if durum == "biten":
            self.son_bitis = t
        if not j.sayilir:
            return
        x = self.toplam[j.tur]
        x["gelen"] += 1
        x[durum] += 1
        if durum == "biten":
            x["sistem"] += t - j.gelis
        if durum != "red":
            x["bekleme"] += j.bekleme
            x["en_uzun"] = max(x["en_uzun"], j.bekleme)
            for esik in self.esikler:
                x["asan"][esik] += j.bekleme > esik

    def kos(self):
        self.kur()
        self.env.run(self.m["ufuk"])
        son = self.son = self.son if self.ufuk == inf else self.ufuk
        for kuyruk in self.kuyruk:
            for _, j in kuyruk:
                self.ayril(j, son, "bekliyor")
                self.kapat(j, "bekleyen", son)
        for j in self.hizmette:  # tam ufukta biten son hizmetin olayı işlenmemiştir, iş yine bitmiştir
            bitti = j.bitis == son and all(s is None for s in j.sure[j.asama + 1:])
            self.kapat(j, "biten" if bitti else "islemde", son)
        return dict(olculer=[self.olc(o) for o in olcu_listesi(self.m)], iz=self.iz_satirlari(), son=son, sayim=self.sayim)

    def olc(self, o):
        ad, pencere = o["ad"], self.son - self.isinma
        if ad == "son_bitis":
            return self.son_bitis
        if ad in ("doluluk", "kaynak_adedi"):
            k = self.kaynak_no[o["kaynak"]]
            if ad == "kaynak_adedi":
                return self.adet[k]
            if not self.kapali[k] and not self.ek[k]:
                return bol(self.calisma[k], self.adet[k] * sum(self.ortu(a, min(b, self.son)) for a, b in self.acik[k]))
            araliklar = _acik_araliklar(self.acik[k], self.son, self.kapali[k])
            payda = self.adet[k] * sum(self.ortu(a, b) for a, b in araliklar)
            for a, b, t0, t1 in self.ek[k]:
                payda += (b - a + 1) * sum(self.ortu(max(x, t0), min(y, t1)) for x, y in araliklar)
            return bol(self.calisma[k], payda)
        turler = [x for t, x in zip(self.m["turler"], self.toplam) if o["tur"] in (None, t["ad"])]
        toplam = lambda alan: sum(x[alan] for x in turler)
        kalan = toplam("gelen") - toplam("red")
        if ad == "biten":
            return toplam("biten")
        if ad == "bekleme_ort":
            return bol(toplam("bekleme"), kalan)
        if ad == "bekleme_en_uzun":
            return max(x["en_uzun"] for x in turler) if kalan else None
        if ad == "asan_pay":
            return bol(sum(x["asan"][o["esik"]] for x in turler), kalan)
        if ad == "sistem_ort":
            return bol(toplam("sistem"), toplam("biten"))
        if ad == "kuyruk_ort":
            return bol(toplam("kuyruk"), pencere)
        return bol(toplam({"red_pay": "red", "terk_pay": "terk"}[ad]), toplam("gelen"))

    def iz_satirlari(self):
        if self.izler is None:
            return None
        taban = [0, len(self.m["isler"] or ())]
        for n in self.uretilen:
            taban.append(taban[-1] + n)
        for satir in self.izler:
            grup, sira = satir["no"]
            satir["no"] = taban[grup] + sira
        return sorted(self.izler, key=lambda s: (s["no"], s["asama"]))


def _acik_araliklar(acik, son, kapali):
    """Vardiya aralıklarını son ile kesip kapalı aralıkları çıkarır."""
    kap, sonuc = [], []
    for a, b in sorted(kapali):
        if kap and a <= kap[-1][1]:
            kap[-1] = (kap[-1][0], max(b, kap[-1][1]))
        else:
            kap.append((a, b))
    for a, b in acik:
        b = min(b, son)
        for x, y in kap:
            if x < b and y > a:
                sonuc += [(a, x)] if x > a else []
                a = max(a, y)
        sonuc += [(a, b)] if a < b else []
    return sonuc


def mudahale_denetle(m, liste):
    """Müdahale listesini denetler. İlk yanlışta ModelHatasi('MUDAHALE', ...)."""
    def iste(kosul, yol):
        if not kosul:
            raise dil.ModelHatasi("MUDAHALE", yol)
    iste(type(liste) in (list, tuple) and len(liste) <= 8, "/")
    kaynaklar, ufuk = {k["ad"] for k in m["kaynaklar"]}, m["ufuk"]
    for i, x in enumerate(liste):
        y = f"/{i}"
        iste(type(x) is dict and set(x) == {"tur", "kaynak", "an", "sure", "adet"}, y)
        tur, ad, an, sure, adet = x["tur"], x["kaynak"], x["an"], x["sure"], x["adet"]
        iste(type(tur) is str and tur in ("kapat", "ekle"), f"{y}/tur")
        iste(type(ad) is str and ad in kaynaklar, f"{y}/kaynak")
        iste(type(an) in (int, float) and 0 <= an <= dil.ENCOK and (ufuk is None or an < ufuk), f"{y}/an")
        iste(sure is None or type(sure) in (int, float) and 0 < sure <= dil.ENCOK, f"{y}/sure")
        iste(adet is None if tur == "kapat" else type(adet) is int and 1 <= adet <= 20, f"{y}/adet")


def acik(m):
    """Kaynak başına açık aralıklar; sonsuz uç None olur."""
    return [[[a, None if b == inf else b] for a, b in acilislar(k["vardiya"], inf if m["ufuk"] is None else m["ufuk"])] for k in m["kaynaklar"]]


def cekimler(m, tekrar):
    """Sayfa için gereken çekimler; seçenekten ve müdahaleden bağımsızdır."""
    dil.denetle(m)
    k = Kosu(m, None, tekrar, False)
    cek_l, no = [k.cekici(i, "l") for i in range(len(m["turler"]))], {t["ad"]: i for i, t in enumerate(m["turler"])}
    liste, uretilen = [list(cek_l[no[x["tur"]]](x["sure"])) for x in m["isler"] or ()], []
    for i, t in enumerate(m["turler"]):
        if t["gelis"] is None:
            uretilen.append(None)
        else:
            d = [v for _, an, s, b in takewhile(lambda x: x[1] < k.ufuk, k._uretim(i))
                 for v in (an, *(x for x in s if x is not None), *(x for x in b or () if x is not None))]
            uretilen.append(base64.b64encode(struct.pack(f"<{len(d)}d", *d)).decode())
    return {"liste": liste, "uretilen": uretilen}


def kos(m, secenek=None, tekrar=0, iz=False, mudahale=()):
    """Tek tekrar. secenek: karar seçeneğinin sırası, None ise model olduğu gibi."""
    dil.denetle(m)
    mudahale_denetle(m, mudahale)
    return Kosu(m, secenek, tekrar, iz, mudahale).kos()


def ozet(degerler):
    """Tekrar değerlerinin ortalaması ve %95 aralığı. Boş tekrar düşer."""
    dolu = [x for x in degerler if x is not None]
    ort, sinirlar = aralik.es_zamanli(dolu, 1) if dolu else (None, None)
    return dict(ort=ort, aralik=sinirlar, n=len(dolu))


def hukum(kisit, x, belirli):
    """Aralığın tamamı sınırın hangi yanında? Belirli modelde değerin kendisine bakılır."""
    uclar = x["aralik"] or ([x["ort"]] * 2 if belirli and x["ort"] is not None else None)
    if uclar is None:
        return "belirsiz"
    alt, ust = uclar
    iyi, kotu = (ust <= kisit["deger"], alt > kisit["deger"]) if kisit["sinir"] == "en_cok" else (
        alt >= kisit["deger"], ust < kisit["deger"])
    return "saglar" if iyi else "saglamaz" if kotu else "belirsiz"


def oner(m, secenekler, belirli):
    """Döner: öneri sırası, neden, ikinciyle eşlenmiş fark."""
    if m["karar"] is None or m["amac"] is None:
        return None, "karar-yok" if m["karar"] is None else "amac-yok", None
    yer, yon = len(m["olculer"]), 1 if m["amac"]["yon"] == "kucult" else -1
    amac = [[t[yer] for t in s["tekrarlar"]] for s in secenekler]
    ort = [ozet(x)["ort"] for x in amac]
    aday = [i for i, s in enumerate(secenekler) if ort[i] is not None and all(h == "saglar" for h in s["kisitlar"])]
    if not aday:
        return None, "uygun-yok" if all("saglamaz" in s["kisitlar"] for s in secenekler) else "belirsiz", None
    aday.sort(key=lambda i: (yon * ort[i], i))
    if len(aday) == 1:
        return aday[0], "secildi", None
    en_iyi, rakip = aday[:2]
    x = ozet([b - a for a, b in zip(amac[en_iyi], amac[rakip]) if a is not None and b is not None])
    if not x["n"]:
        return en_iyi, "secildi", None
    kesin = x["ort"] != 0 if belirli else x["aralik"] is not None and not x["aralik"][0] <= 0 <= x["aralik"][1]
    return en_iyi, "secildi", dict(rakip=rakip, ort=x["ort"], aralik=x["aralik"], kesin=kesin)


def sonuc(m):
    """Bütün seçenekler ve tekrarlar. Tekrar numarası aynı olan koşular aynı işleri görür."""
    dil.denetle(m)
    belirli, karar, n = dil.belirli(m), m["karar"], len(m["olculer"])
    secenekler, iz = [], None
    for i in [None] if karar is None else range(len(karar["secenekler"])):
        tekrarlar = []
        for r in range(m["tekrar"]):
            x = Kosu(m, i, r, belirli and karar is None).kos()
            tekrarlar.append(x["olculer"])
            iz = x["iz"]
        ozetler = [ozet(sutun) for sutun in zip(*tekrarlar)]
        kisitlar = [hukum(k, o, belirli) for k, o in zip(m["kisitlar"], ozetler[n + bool(m["amac"]):])]
        secenekler.append(dict(deger=None if i is None else karar["secenekler"][i], olculer=ozetler[:n],
                               kisitlar=kisitlar, tekrarlar=tekrarlar))
    oneri, neden, fark = oner(m, secenekler, belirli)
    return dict(belirli=belirli, secenekler=secenekler, oneri=oneri, neden=neden, fark=fark, iz=iz)

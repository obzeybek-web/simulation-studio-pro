"""Yatırım aramasının iki kipi, bütçesi, ek tekrarı ve bağımsız teyidi.

B varsayılandır: en çok 12 aday, 2.400 değerlendirme, 60 saniye, 2 işçi, 2 GiB hedef. Küme daha büyükse sonuç yalnız denenen adaylar içindir.
C bütün kümeyi tarar ve yalnız komuttaki açık seçimle başlar. Girdi dosyası, süre aşımı veya B'nin sonucu C'yi başlatamaz.

Aşamalar ve tekrarlar:
  taban   aynı ilk gelecekler, bütün adaylar. Yalnız eleme yapar.
  ek      kararı değiştirebilecek en çok 4 aday, sayısı baştan belli taze gelecekler. Karar yalnız bunlardan okunur, taban tekrarları katılmaz.
  teyit   yalnız C. Adaylar ve kural dondurulduktan sonra hiç kullanılmamış tohumla tek grup. Seçimi değiştirmez, doğrular veya açık bırakır.
Hiçbir aşamanın tekrar sayısı o aşamanın sonucuna bakılarak artırılmaz veya kesilmez. Yalnız saat ve bellek koruması kısaltabilir.
Planlanan işlerden biri bile bitmediyse kayıt yarımdır (hesap.kismi). Yarım kayıtta kesin seçim, ikinci, ek tekrar sonucu ve teyit yoktur.
O ana kadar görülen yalnız karar.on_iz altında durur. Bütün işler bittiyse süre son iş sırasında aşılmış olsa bile kayıt tamdır.
"""
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
import gc
import os
from random import SystemRandom
import time

import olcer
import tani
import yatirim
from aralik import EN_AZ, es_zamanli, yuvarla
from filo import SAYIM, YIL
from horizon import gerekli
from site_plan import digest

SINIR = dict(B=dict(saniye=60, isci=2, degerlendirme=2_400, teyit_payi=0, aday=12, tekrar=200, bellek_mib=2048),
             C=dict(saniye=600, isci=2, degerlendirme=20_000, teyit_payi=20, aday=yatirim.AZAMI_PLAN, tekrar=200, bellek_mib=2048))
SECILEBILIR = dict(B=dict(saniye=(5, 60), isci=(1, 2)),
                   C=dict(saniye=(60, 3600), isci=(1, 16), degerlendirme=(1_000, 40_000), teyit_payi=(5, 50), bellek_mib=(512, 16_384)))
EK = dict(B=32, C=64)  # Ek tekrar sayısı sonuçlardan önce bellidir.
EK_ADAY = 4
TEYIT_ADAY = 8  # Teyitte dondurulan en çok aday. Sığmayan rakip kayda yazılır ve "doğrulandı" sonucunu engeller.
KOMSU = 4  # B'nin 12 yerinden kaçı ilk sonucun yakınına ayrılır.
YAZMA = dict(B=5, C=20)  # Hesap, sayfa ve dosya için ayrılan saniye.
ANA_PAYI = dict(B=(.45, .62), C=(.70, .70))  # Taban ve komşu aşamasının süre sınırı.
ANA_SUREC_MIB = 250
KURALLAR = (
    "Planlanan işlerden biri süre veya bellek yüzünden bitmediyse kayıt yarımdır ve kesin seçim, ikinci, teyit sonucu veya değişim hesabı içermez. Görülen yalnız ön izdir.",
    "Seçimin yerini alabilecek plan (rakip): bütçeye sığar, hizmeti kesin yetmez değildir ve seçimle eşlenmiş maliyet farkının %95 aralığı bütünüyle pahalı tarafta değildir. Tam eşit maliyet elemez.",
    "Rakipler her aşamadan sonra o anki seçime göre baştan bulunur. Ek tekrarda sınananların durumu ve farkı taze geleceklerden, ötekilerin taban geleceklerinden okunur.",
    "Ek tekrar en çok 4, teyit en çok 8 aday alır. Sınanmayan rakip varsa karar açık kalır ve teyit doğrulandı yazılmaz. Sınanmayanlar için ikinci bir ek tekrar yapılmaz.",
    "Teyidin birlikte %95 güvencesi yalnız dondurulan adaylar içindir. Öteki planlar bütçeyle veya önceki aşamalarda tek tek %95 aralıkla elenmiştir, bu eleme o güvenceye girmez.",
    "Tutar, iskonto, eşik, bütçe ve koşul değişimleri taban geleceklerinde hesaplanır. Taban seçimi son seçimden farklıysa sonuçlar son seçimin değil, taban seçiminin değerlendirmesidir.",
)
YETERSIZ = "Değerlendirme bütçesi bu plan kümesine yetmiyor. C kipinde --degerlendirme değerini artırın veya girdideki plan sayısını azaltın."


class SinamaYarim(Exception):
    """Süre veya bellek, darboğaz ve kapatma sınamaları bitmeden doldu."""


class Uyusmazlik(Exception):
    """Önbellekten okunan sonuç yeniden hesaplananla aynı değil."""


def sinirlar(kip, **secilen):
    """Kipin sınırları. Yalnız kullanıcının komutta yazdığı ve o kipte seçilebilen değerler değişir."""
    gerekli(kip in SINIR, "Kip B veya C olmalı.")
    for ad, deger in secilen.items():
        gerekli(ad in SECILEBILIR[kip], "Bu sınır yalnız C kipinde seçilir.")
        alt, ust = SECILEBILIR[kip][ad]
        gerekli(type(deger) is int and alt <= deger <= ust, "Seçilen bütçe sınırı izin verilen aralığın dışında. Aralıklar references/yatirim.md içindedir.")
    return dict(kip=kip, **{**SINIR[kip], **secilen})


# --- Aday seçimi -----------------------------------------------------------

def temsil(M, siganlar, yer):
    """Sonuç görmeden seçilen adaylar: iki yatırımsız yol, sonra her yatırım bileşiminin bütçeye sığan en geç sipariş takvimi.

    En geç takvim, bugünkü değeri en düşük ve hizmeti en zor olandır. Önce yeniden dağıtımlı bileşimler, az yatırımlıdan çoğa.
    """
    secilen = [(p, "temel" if not p["dagitim"] else "aktarim") for p in M["planlar"] if p["kod"] in yatirim.tabanlar(M)]
    gruplar = {}
    for p in siganlar:
        bilesim = tuple(map(bool, p["siparis"]))
        if any(bilesim):
            gruplar.setdefault((not p["dagitim"], sum(bilesim), tuple(not x for x in bilesim)), []).append(p)
    for _, grup in sorted(gruplar.items()):
        secilen.append((max(grup, key=lambda p: (sum(p["siparis"]), p["siparis"])), "temsil"))
    return secilen[:yer]


def komsular(siganlar, merkez, denenen, yer):
    """İlk sonuçta en umutlu adayın çevresi: aynı dağıtımda en az değişen sipariş takvimleri. Bir siparişi kaldırmak beş yıllık kayma sayılır."""
    def uzaklik(p):
        fark = [(a, b) for a, b in zip(p["siparis"], merkez["siparis"]) if a != b]
        return len(fark), sum(abs(a - b) if a and b else YIL for a, b in fark), yatirim.sade(p)
    return [(p, "komsu") for p in sorted((p for p in siganlar if p["dagitim"] == merkez["dagitim"] and p["kod"] not in denenen), key=uzaklik)[:yer]]


def sinama_yuku(M, yol):
    """Darboğaz ve kapatma sınamalarının beş yıllık yol sayısı."""
    kapanan = 2 + len(M["temel"]["hatlar"]) + len(M["temel"]["ekipler"])  # Başlangıç durumu, her kaynak ve bir atölye yeri.
    return yol * M["duyarlilik"]["darbogaz"] * (len(M["islem"]) + 1 + kapanan)


def tasarla(M, s):
    """Koşudan önceki iş planı. Girdiye ve seçilen sınırlara bağlıdır, benzetim sonucuna bakmaz. Bütçe en kötü durumla ayrılır."""
    a, d, ek = yatirim.ayar(M), M["duyarlilik"], EK[s["kip"]]
    belli = [p for p in M["planlar"] if yatirim.kaynagi_belli(M, p)]
    siganlar = [p for p in belli if not yatirim.butce_durumu(M, p, a)[0]]
    tam = len(belli) <= s["aday"]
    ilk = [(p, "tam") for p in belli] if tam else temsil(M, siganlar, s["aday"] - KOMSU)
    plan = len(ilk) if tam else min(s["aday"], len(belli))
    teyit = s["degerlendirme"] * s["teyit_payi"] // 100
    sabit = dict(ek=2 * EK_ADAY * ek, teyit=teyit, sinama=sinama_yuku(M, 3), iz=4 * plan)
    kalan = s["degerlendirme"] - sum(sabit.values())
    n = min(M["tekrar"], s["tekrar"] - ek, kalan // (2 * plan))
    gerekli(n >= EN_AZ, YETERSIZ)
    kalan -= 2 * plan * n
    # Koşul ve ayrı tohum benzetimi ancak bütün küme sayılıyorsa anlamlıdır. Sığmayan sondan çıkar.
    dar, kosul, tohum = len(siganlar), [], []
    if tam and not M["eksik"]:
        for liste, adet, tekrar in ((kosul, len(d["kosullar"]), d["tekrar"]), (tohum, len(M["teyit"]["tohumlar"]), M["teyit"]["tekrar"])):
            for i in range(adet):
                if 2 * dar * tekrar <= kalan:
                    kalan -= 2 * dar * tekrar
                    liste.append(i)
    return dict(tam=tam, ilk=ilk, siganlar=siganlar, plan=plan, ana=n, ek=ek, teyit=teyit, kosul=kosul, tohum=tohum,
                yuk=dict(taban=2 * plan * n, **sabit, kosul=2 * dar * d["tekrar"] * len(kosul), tohum=2 * dar * M["teyit"]["tekrar"] * len(tohum)))


def butce_ozeti(veri, s):
    """Koşmadan önce gösterilen plan. Hiçbir benzetim yapmaz."""
    M = yatirim.model(veri)
    T = tasarla(M, s)
    return dict(mod=s["kip"], sinir={k: v for k, v in s.items() if k != "kip"}, plan_kumesi=len(M["planlar"]), denenecek_plan=T["plan"], tam_sayim=T["tam"],
                taban_tekrar=T["ana"], ek_tekrar_en_cok=T["ek"], en_cok_degerlendirme=T["yuk"] | dict(toplam=sum(T["yuk"].values())),
                benzetim_yapildi=False, not_=("Bütün küme sayılır." if T["tam"] else "Kümenin bir bölümü denenir, sonuç yalnız denenen adaylar içindir.")
                + " Süre ve bellek bu bilgisayarda ölçülür. Süre veya bellek dolarsa kayıt kısmi yazılır, tamamlanan gelecekler yalnız ön izdir ve kesin seçim verilmez.")


# --- Koşucu ----------------------------------------------------------------

def olculu(paket):
    """İşçide bir iş. Bellek payı aşılırsa yalnız hız için tutulan çözümler bırakılır, sonuç değişmez."""
    is_, pay = paket
    islemci, saat = olcer.islemci(), time.perf_counter()
    sonuc = yatirim.is_kos(is_)
    simdi, tepe = olcer.bellek()
    if simdi and simdi > pay:
        yatirim._BELLEK.clear()
        gc.collect()
        simdi, _ = olcer.bellek()
    return sonuc, dict(surec=os.getpid(), islemci=olcer.islemci() - islemci, saat=time.perf_counter() - saat, simdi=simdi or 0, tepe=tepe or 0)


def kapanis(dugumler, istenen):
    """İstenen düğümler ve bütün geçmişleri. Yıl sonu durumu saklanmadığı için eksik yıl, kendinden önceki yıllarla yeniden yürütülür."""
    tut = set()
    for i in istenen:
        while i is not None and i not in tut:
            tut.add(i)
            i = dugumler[i]["ust"]
    yeni = {i: j for j, i in enumerate(sorted(tut))}
    return [dict(dugumler[i], ust=None if dugumler[i]["ust"] is None else yeni[dugumler[i]["ust"]]) for i in yeni]


def bicimli(kayit):
    """Önbellekten gelen düğüm sonuçları beklenen biçimde mi?"""
    return type(kayit) is dict and all(
        type(k) is tuple and len(k) == 4 and type(v) is tuple and len(v) == 4 and type(v[0]) is tuple and len(v[0]) == len(SAYIM)
        and all(type(x) is int and x >= 0 for x in (*v[0], *v[1])) for k, v in kayit.items())


def bicimli_is(is_, sonuc):
    """Önbellekten gelen darboğaz, kapatma veya iz sonucu bu işin üreteceği biçimde mi? Boyutlar işin kendisinden bulunur."""
    ad, _, *geri = is_
    sayilar = lambda v, n: type(v) is list and len(v) == n and all(type(x) is int and x >= 0 for x in v)
    if ad == "darbogaz":
        _, dugumler, _, tekrarlar = geri
        return type(sonuc) is list and len(sonuc) == len(tekrarlar) and all(sayilar(t, len(dugumler)) for t in sonuc)
    if ad == "kapatma":
        _, sonlar, sinamalar, _, tekrarlar = geri
        return type(sonuc) is list and len(sonuc) == len(tekrarlar) and all(type(t) is list and len(t) == len(sonlar) and all(sayilar(x, len(sinamalar)) for x in t) for t in sonuc)
    dugumler, _, _, yollar = geri
    if type(sonuc) is not tuple or len(sonuc) != 3:
        return False
    iz, gunler, ayrinti = sonuc
    return (type(iz) is dict and set(iz) == set(range(len(dugumler))) and all(type(x) is dict and {"aksayan", "ariza", "lok", "hafta_gun"} <= set(x) for x in iz.values())
            and sayilar(gunler, YIL) and type(ayrinti) is list and [type(a) is list and len(a) for a in ayrinti] == [len(y) for y in yollar] and all(type(g) is dict for a in ayrinti for g in a))


class Kosucu:
    """İşleri işçilere dağıtır, süreyi ve belleği ölçer, düğüm sonuçlarını saklar. Sonuç işçi sayısına, önbelleğe ve iş sırasına bağlı değildir."""

    def __init__(self, veri, s, isci, cok, onbellek=None):
        self.veri, self.s, self.onbellek = veri, s, onbellek
        self.isci = min(isci, os.cpu_count() or 1) if cok else 1
        self.havuz = None
        self.pay = max(150, (s["bellek_mib"] - ANA_SUREC_MIB) / self.isci)
        self.bas, self.islemci, self.surecler, self.depo, self.yoklandi = time.perf_counter(), -olcer.islemci(), {}, {}, set()
        self.dugum_saat, self.dugum_say, self.hesaplanan, self.durduran = 0.0, 0, 0, None
        self.is_son, self.iz = None, None  # kos() için süre sınırı ve sınama yarım kalırsa saklanan örnek iz.

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self.havuz:
            self.havuz.shutdown(cancel_futures=True)

    def gecen(self):
        return time.perf_counter() - self.bas

    def tahmin(self, dugum):
        """Bu kadar düğüm yılının süresi, bu koşuda ölçülen hızla."""
        return dugum * self.dugum_saat / self.dugum_say / self.isci if self.dugum_say else 0.0

    def olc(self, m):
        self.surecler[m["surec"]] = m
        if m["surec"] != os.getpid():  # Kendi sürecinin payı olcum() içinde bir kez eklenir.
            self.islemci += m["islemci"]
        if (olcer.bellek()[0] or 0) + sum(x["simdi"] for k, x in self.surecler.items() if k != os.getpid()) > self.s["bellek_mib"]:
            self.durduran = "bellek"

    def yurut(self, isler, son=None, bitti=lambda i, sonuc, m: None):
        """İşleri sırayla verir. Süre veya bellek dolunca yeni iş verilmez, verilmiş olanlar biter. Döner: baştan kesintisiz tamamlanan sonuçlar."""
        sonuclar, bekleyen, uzun, i = {}, {}, 0.0, 0

        def var():
            if i >= len(isler):
                return False
            if son is not None:
                if self.durduran == "bellek":
                    return False
                if self.gecen() + uzun > son:
                    self.durduran = "sure"
                    return False
            return True

        while bekleyen or var():
            if self.isci == 1:
                sonuc, m = olculu((isler[i], self.pay))
                tamam = [(i, sonuc, m)]
                i += 1
            else:
                self.havuz = self.havuz or ProcessPoolExecutor(self.isci)
                while len(bekleyen) < self.isci and var():
                    bekleyen[self.havuz.submit(olculu, (isler[i], self.pay))] = i
                    i += 1
                biten = wait(bekleyen, return_when=FIRST_COMPLETED).done
                tamam = [(bekleyen.pop(f), *f.result()) for f in biten]
            for no, sonuc, m in tamam:
                self.olc(m)
                uzun = max(uzun, m["saat"])
                self.hesaplanan += 1
                sonuclar[no] = sonuc
                bitti(no, sonuc, m)
        return [sonuclar[j] for j in range(len(sonuclar))]

    def oku(self, kim):
        """(koşul, tohum, tekrar) için bilinen düğümler ve diskten mi geldiği."""
        if kim not in self.depo:
            kayit = self.onbellek.oku(self.onbellek.anahtar("dugum", *kim)) if self.onbellek else None
            if kayit is not None and not bicimli(kayit):
                self.onbellek.sayac["bozuk"] += 1
                kayit = None
            self.depo[kim] = [kayit or {}, kayit is not None]
        return self.depo[kim]

    def dugum(self, kollar, son=None):
        """kollar: (ad, koşul, düğümler, tohum, tekrarlar). Döner: ad -> tekrar başına düğüm sonuçları. Yalnız eksik düğümler hesaplanır.

        Aynı tohumu ve süreyi paylaşan kollar bir geleceği aynı işte yürütür. Süre dolarsa kolun baştan kesintisiz biten tekrarları döner.
        """
        gruplar, isler, hedef = {}, [], []
        for kol in kollar:
            gruplar.setdefault((kol[3], dict(kol[1]).get("sure", 100)), []).append(kol)
        diskten = [(kosul, tohum, r) for _, kosul, dugumler, tohum, tekrarlar in kollar for r in tekrarlar
                   if self.oku((kosul, tohum, r))[1] and all(x["no"] in self.oku((kosul, tohum, r))[0] for x in dugumler)]
        yokla = SystemRandom().choice(diskten) if diskten and "dugum" not in self.yoklandi else None  # Hangisinin sınanacağı önceden bilinmez.
        for (tohum, _), grup in gruplar.items():
            for r in sorted({r for kol in grup for r in kol[4]}):
                alt = []
                for _, kosul, dugumler, _, tekrarlar in grup:
                    if r in tekrarlar:
                        kayit = self.oku((kosul, tohum, r))[0]
                        eksik = [i for i, x in enumerate(dugumler) if x["no"] not in kayit or yokla == (kosul, tohum, r)]
                        if eksik:
                            alt.append((kosul, kapanis(dugumler, eksik)))
                if alt:
                    isler.append(("dugum", self.veri, alt, tohum, [r]))
                    hedef.append((tohum, r))

        def yerlestir(no, sonuc, m):
            (tohum, r), alt = hedef[no], isler[no][2]
            self.dugum_saat += m["saat"]
            self.dugum_say += sum(len(d) for _, d in alt)
            for (kosul, dugumler), satir in zip(alt, sonuc[0]):
                kim = kosul, tohum, r
                kayit, disk = self.depo[kim]
                for x, v in zip(dugumler, satir):
                    if kayit.setdefault(x["no"], v) != v:  # Ortak düğüm iki kez hesaplandıysa sonuç aynı olmalı.
                        gerekli(disk, "Benzetim aynı girdiyle aynı sonucu vermedi.")
                        raise Uyusmazlik
                if yokla == kim:
                    self.yoklandi.add("dugum")
                    self.onbellek.sayac["yoklanan"] += 1
                elif self.onbellek:
                    self.onbellek.yaz(self.onbellek.anahtar("dugum", *kim), kayit)

        self.yurut(isler, son, yerlestir)
        ham = {}
        for ad, kosul, dugumler, tohum, tekrarlar in kollar:
            ham[ad] = []
            for r in tekrarlar:
                kayit = self.oku((kosul, tohum, r))[0]
                if any(x["no"] not in kayit for x in dugumler):
                    break
                ham[ad].append([kayit[x["no"]] for x in dugumler])
        return ham

    def kos(self, isler):
        """Darboğaz, kapatma ve iz işleri. Önbellekte iş bütünüyle aranır. yatirim.sinamalar bunu Havuz gibi kullanır.

        is_son verildiyse süre veya bellek dolunca yeni iş başlamaz ve SinamaYarim fırlatılır. İlk iş örnek izdir, bittiyse saklanır.
        """
        if self.iz and isler == [self.iz[0]]:
            return [self.iz[1]]
        if not self.onbellek:
            return self.tamam(isler, self.yurut(isler, self.is_son))
        anahtar = [self.onbellek.anahtar("is", ad, *geri) for ad, _, *geri in isler]
        sonuc = [self.onbellek.oku(k) for k in anahtar]
        for i, x in enumerate(sonuc):
            if x is not None and not bicimli_is(isler[i], x):
                self.onbellek.sayac["bozuk"] += 1
                sonuc[i] = None
        bulunan = [i for i, x in enumerate(sonuc) if x is not None]
        yokla = [SystemRandom().choice(bulunan)] if bulunan and "is" not in self.yoklandi else []
        eksik = [i for i, x in enumerate(sonuc) if x is None] + yokla
        for i, yeni in zip(eksik, self.yurut([isler[i] for i in eksik], self.is_son)):
            if i in yokla:
                self.yoklandi.add("is")
                self.onbellek.sayac["yoklanan"] += 1
                if sonuc[i] != yeni:
                    raise Uyusmazlik
            else:
                self.onbellek.yaz(anahtar[i], yeni)
            sonuc[i] = yeni
        return self.tamam(isler, sonuc)

    def tamam(self, isler, sonuc):
        if len(sonuc) == len(isler) and all(x is not None for x in sonuc):
            return sonuc
        self.iz = (isler[0], sonuc[0]) if sonuc and sonuc[0] is not None else None
        raise SinamaYarim

    def olcum(self):
        simdi, tepe = olcer.bellek()
        isciler = [x["tepe"] for k, x in self.surecler.items() if k != os.getpid()]
        return dict(islemci_sn=round(self.islemci + olcer.islemci(), 1), bellek_tepe_mib=None if tepe is None else round(tepe + sum(isciler)),
                    surec=1 + len(isciler), hesaplanan_is=self.hesaplanan)


# --- Karar aşamaları -------------------------------------------------------

def rakipler(M, S, D, secim, ek=None):
    """Seçimin yerini alabilecek, eldeki sayımlarla elenemeyen planlar, ucuz görünenden pahalıya.

    D: planların o anki durumları. ek: ek tekrar kaydı, seçimi o yaptıysa sınanan planların farkı oradan gelir, ötekilerinki taban geleceklerinden.
    """
    a, taze = yatirim.ayar(M), {p["kod"]: p["fark"] for p in ek["planlar"]} if ek else {}
    iyi, son = yatirim.tekrar_maliyeti(M, S, secim, a), []
    for k, r in D.items():
        if k == secim or r["durum"] not in ("uygun", "belirsiz"):
            continue
        fark = taze[k] if k in taze else yatirim.ozet(x - y for x, y in zip(yatirim.tekrar_maliyeti(M, S, k, a), iyi))
        if fark["aralik"] is None or fark["aralik"][0] <= 0:
            son.append(dict(kod=k, durum=r["durum"], fark=fark, kaynak="ek" if k in taze else "taban"))
    return sorted(son, key=lambda x: (x["fark"]["ort"], x["kod"]))


def esit_mi(r):
    """Maliyeti her gelecekte tam eşit ve uygun olan plan. Tekrar artırmak ikisini ayıramaz."""
    return r["durum"] == "uygun" and r["fark"]["aralik"] == [0, 0]


def ek_adaylari(M, S, D, karar):
    """Taban sonucunda kararı değiştirebilecek adaylar. Seçilen plan ve yedeği de aynı taze geleceklerde yeniden sınanır."""
    if M["eksik"]:
        return [], "Eksik bilgi var, ek tekrar kararı değiştirmez."
    if S.n < EN_AZ:
        return [], "Taban geleceklerin onu bile bitmedi, aralık hesaplanamadığı için ek tekrara geçilmedi."
    iyi = karar["en_iyi"]
    if not iyi:
        belirsiz = sorted((k for k, r in D.items() if r["durum"] == "belirsiz"), key=lambda k: (D[k]["npv"], k))
        return belirsiz[:EK_ADAY], ("Kesin uygun plan yok, ama hizmeti kesin olmayan planlar var." if belirsiz
                                    else "Denenen planların hepsi kesin elendi, ek tekrar gerekmiyor.")
    R = [r for r in rakipler(M, S, D, iyi) if not esit_mi(r)]
    if not R:
        return [], "Daha ucuz ama belirsiz plan yok ve en yakın plan maliyette ayrışıyor, ek tekrar gerekmiyor."
    ucuz, uygun = [r["durum"] == "belirsiz" and r["fark"]["ort"] <= 0 for r in R], [r["durum"] == "uygun" for r in R]
    neden = " ".join(["Daha ucuz ama hizmeti kesin olmayan plan var."] * any(ucuz) + ["Maliyet farkı kesin olmayan uygun plan var."] * any(uygun)
                     + ["Maliyet farkı da hizmeti de kesin olmayan plan var."] * (not any(ucuz) and not any(uygun)))
    if len(R) > EK_ADAY - 1:
        neden += f" Seçimin yerini alabilecek {len(R)} planın en ucuz görünen {EK_ADAY - 1} tanesi alındı."
    return list(dict.fromkeys([iyi, *(r["kod"] for r in R), *([karar["ikinci"]] if karar["ikinci"] else [])]))[:EK_ADAY], neden


def kosul_satirlari(M, S, kod, m=None):
    """Beş olağan yıl ve ortak kesinti yılı. m verilirse aralıklar o kadar iddia için birlikte %95'tir. marj: aralığın kötü ucu ile sınır arasındaki aksama."""
    normal, stres = S.yollar[kod]
    satirlar = []
    for i, bp, kesinti in [(i, M["hizmet"], False) for i in normal] + [(stres[M["stres"]["yil"] - 1], M["stres_hizmet"], True)]:
        gorev = S.gorev[S.dugumler[i]["yil"] - 1]
        sinir = gorev * (10_000 - bp) / 10_000
        if m is None:
            durum, o = S.hizmet(i, bp)
            ort, aralik = o["ort"], o["aralik"]
        else:
            ort, aralik = es_zamanli([t[i][0][0] for t in S.ham], m)
            durum = "belirsiz" if aralik is None else "saglar" if aralik[1] <= sinir else "asar" if aralik[0] > sinir else "belirsiz"
        satirlar.append(dict(yil=S.dugumler[i]["yil"], kesinti=kesinti, esik_bp=bp, gorev=gorev, sinir=yuvarla(sinir), ort=yuvarla(ort), aralik=yuvarla(aralik),
                             marj=None if aralik is None else yuvarla(sinir - aralik[1]), durum=durum))
    return satirlar


def kritik(satirlar):
    """Sınıra en yakın koşul: görev başına marjı en küçük olan."""
    return min(range(len(satirlar)), key=lambda i: (-1e9 if satirlar[i]["marj"] is None else satirlar[i]["marj"] / satirlar[i]["gorev"], i))


def topluca(satirlar):
    d = [x["durum"] for x in satirlar]
    return "hizmet" if "asar" in d else "belirsiz" if "belirsiz" in d else "uygun"


def ek_degerlendir(M, E, ham, D, karar, neden, ilk, planlanan):
    """Kararı yalnız taze geleceklerden okur. Döner: kayıt bölümü, geçerli durumlar ve son karar."""
    a = yatirim.ayar(M)
    kayit = dict(gerek=True, neden=neden, adaylar=E, ilk_tekrar=ilk, planlanan=planlanan, tekrar=len(ham), taban_secim=karar["en_iyi"], secim=karar["en_iyi"],
                 sonuc="yetersiz", planlar=[])
    if len(ham) < EN_AZ:  # Aralık hesaplanamaz. Taban kararı durur, kayıt kısmi yazılır.
        return kayit, {}, None
    plan = {p["kod"]: p for p in M["planlar"]}
    S = yatirim.Ornek(*yatirim.agac(M, [plan[k] for k in E]), ham, yatirim.yillik_gorev(M))
    d = yatirim.degerlendir(M, S, a)
    k = yatirim.sec(M, d)
    olcu = k["en_iyi"] or karar["en_iyi"] or E[0]
    maliyet = {kod: yatirim.tekrar_maliyeti(M, S, kod, a) for kod in E}
    for kod in E:
        satirlar = kosul_satirlari(M, S, kod)
        kayit["planlar"].append(dict(kod=kod, taban_durum=D[kod]["durum"], durum=d[kod]["durum"], npv=yatirim.ozet(maliyet[kod]), kritik=kritik(satirlar), kosullar=satirlar,
                                     fark=None if kod == olcu else yatirim.ozet(x - y for x, y in zip(maliyet[kod], maliyet[olcu]))))
    kayit.update(secim=k["en_iyi"], olcu=olcu, sonuc="acik" if not k["en_iyi"] else "ayni" if k["en_iyi"] == karar["en_iyi"] else "degisti")
    return kayit, {kod: {ad: d[kod][ad] for ad in ("normal", "stres", "hizmet", "durum")} for kod in E}, k


def son_karar(M, S, D, karar, ek, ek_k):
    """Ek tekrar yapıldıysa seçim onundur. Tablodaki tutarlar taban geleceklerinden kalır, iki örneklem birbirine karıştırılmaz.

    Döner: karar ve bu seçime göre baştan bulunan rakipler. Taban seçiminin rakipleri yeni seçime taşınmaz.
    """
    if ek_k is None:
        return dict(karar), rakipler(M, S, D, karar["en_iyi"]) if karar["en_iyi"] else []
    if not ek_k["en_iyi"]:
        return dict(durum="belirsiz", en_iyi=None, ikinci=None, esitler=[], belirsiz_ucuz=[], uygun=sum(r["durum"] == "uygun" for r in D.values())), []
    iyi = ek_k["en_iyi"]
    uygun = sorted((k for k, r in D.items() if r["durum"] == "uygun" and k != iyi), key=lambda k: (D[k]["npv"], k))
    R = rakipler(M, S, D, iyi, ek)
    esit = [r["kod"] for r in R if esit_mi(r)]
    return dict(durum="esit" if esit else "secildi", en_iyi=iyi, ikinci=ek_k["ikinci"] or (uygun[0] if uygun else None), esitler=[iyi, *esit] if esit else [],
                belirsiz_ucuz=[r["kod"] for r in R if r["durum"] == "belirsiz" and r["fark"]["ort"] <= 0], uygun=1 + len(uygun)), R


def teyit_tohumu(M, veri):
    """Girdideki hiçbir tohumla çakışmayan, sonuçlardan önce belli tohum."""
    t = int(digest(dict(amac="bagimsiz-teyit", girdi=digest(veri)))[:12], 16)
    while t in (M["tohum"], *M["teyit"]["tohumlar"]):
        t += 1
    return t


def dondur(M, veri, karar, R, E, pay, tekrar_siniri):
    """Teyitten önce adaylar, kural ve tekrar sayısı sabitlenir. Özet kayda girer, sonuç görüldükten sonra değiştirilemez.

    Önce seçimin yerini alabilecek bütün planlar (R), sonra ek tekrarda elenenler ve ikinci girer. Pay, aday başına en az EN_AZ tekrara yetmelidir.
    """
    sira = list(dict.fromkeys([karar["en_iyi"], *(r["kod"] for r in R), *E, *([karar["ikinci"]] if karar["ikinci"] else [])]))
    adaylar = sira[:max(1, min(TEYIT_ADAY, pay // (2 * EN_AZ)))]
    d = dict(secim=adaylar[0], adaylar=adaylar, kapsam_disi=[r["kod"] for r in R if r["kod"] not in adaylar], tohum=teyit_tohumu(M, veri), tekrar=min(tekrar_siniri, pay // (2 * len(adaylar))),
             aralik_sayisi=len(adaylar) - 1 + len(adaylar) * (YIL + 1),
             kural="Aralıkların tamamı birlikte en az %95 (Bonferroni). Doğrulandı: seçim her koşulu sağlar ve her rakip ya daha pahalıdır ya da bir koşulu sağlamaz. "
                   "Doğrulanmadı: seçim bir koşulu sağlamaz ya da her koşulu sağlayan daha ucuz rakip vardır. Diğer her sonuç belirsizdir, karar açık kalır. "
                   "Yer yetmediği için dondurulamayan rakip varsa doğrulandı yazılmaz.")
    return dict(d, ozet=digest(d))


def teyit_degerlendir(M, donmus, ham):
    """Dondurulmuş adayların görülmemiş geleceklerdeki tek değerlendirmesi. Yeni aday eklemez, seçimi değiştirmez."""
    yarim = len(ham) < donmus.get("tekrar", 0)  # Dondurulan tekrar sayısına ulaşılmadı.
    kayit = dict(dondurma=donmus, tekrar=len(ham), sonuc="kismi" if yarim else "belirsiz", planlar=[])
    if len(ham) < EN_AZ:
        return kayit
    plan, F, m, a = {p["kod"]: p for p in M["planlar"]}, donmus["adaylar"], donmus["aralik_sayisi"], yatirim.ayar(M)
    S = yatirim.Ornek(*yatirim.agac(M, [plan[k] for k in F]), ham, yatirim.yillik_gorev(M))
    maliyet = {k: yatirim.tekrar_maliyeti(M, S, k, a) for k in F}
    for k in F:
        satirlar, fark = kosul_satirlari(M, S, k, m), None
        if k != F[0]:
            ort, aralik = es_zamanli([x - y for x, y in zip(maliyet[k], maliyet[F[0]])], m)
            fark = dict(ort=round(ort), aralik=[round(x) for x in aralik])
        kayit["planlar"].append(dict(kod=k, durum=topluca(satirlar), npv=round(sum(maliyet[k]) / len(ham)), fark=fark, kritik=kritik(satirlar), kosullar=satirlar))
    secim, *rakip = kayit["planlar"]
    if yarim:
        return kayit
    if secim["durum"] == "hizmet" or any(r["durum"] == "uygun" and r["fark"]["aralik"][1] < 0 for r in rakip):
        kayit["sonuc"] = "dogrulanmadi"
    elif secim["durum"] == "uygun" and all(r["durum"] == "hizmet" or r["fark"]["aralik"][0] > 0 for r in rakip) and not donmus.get("kapsam_disi"):
        kayit["sonuc"] = "dogrulandi"
    return kayit


# --- Koşu ------------------------------------------------------------------

def kos(veri, s, program=None, onbellek=None, isci=None):
    """Döner: kaydın sonuç bölümleri ve ölçüm. program: doğrulamada kayıttan gelen, saatle kesilmeden yinelenecek iş planı."""
    tani.asama("tasarim")
    M = yatirim.model(veri)
    T = tasarla(M, s)
    dugum = len(yatirim.agac(M, [p for p, _ in T["ilk"]])[0]) + 3 * KOMSU * (not T["tam"])
    cok = dugum * (T["ana"] + EK_ADAY) > yatirim.COK_IS
    for deneme in range(2):
        with Kosucu(veri, s, isci or s["isci"], cok, onbellek) as K:
            try:
                return asamalar(M, veri, s, T, K, program), K
            except Uyusmazlik:  # Önbellek güvenilmez: hiçbir kaydı okunmadan her şey baştan hesaplanır ve üstüne yazılır.
                onbellek.okur = False
                onbellek.sayac["uyusmayan"] += 1
    raise RuntimeError("Önbellek kapalıyken uyuşmazlık olamaz.")


def asamalar(M, veri, s, T, K, program):
    a, gorev, P = yatirim.ayar(M), yatirim.yillik_gorev(M), program
    kip, son = s["kip"], s["saniye"] - YAZMA[s["kip"]]
    sinir = lambda oran: None if P else oran * s["saniye"]
    plan = {p["kod"]: p for p in M["planlar"]}
    yapilan = dict(ana=0, komsu=True, ek=0, teyit=0, sinama=False, kosul=[], tohum=[])
    planlanan = dict(ana=T["ana"], komsu=True, ek=0, teyit=0, sinama=True, kosul=T["kosul"], tohum=T["tohum"])
    yuk = dict(taban=0, ek=0, teyit=0, sinama=0, iz=0, kosul=0, tohum=0)

    # Taban: bütün adaylar aynı geleceklerde.
    tani.asama("taban")
    adaylar = list(T["ilk"])
    genis = yatirim.agac(M, [p for p, _ in adaylar])
    ham = K.dugum([("ana", (), genis[0], M["tohum"], range(P["ana"] if P else T["ana"]))], sinir(ANA_PAYI[kip][0]))["ana"]
    gerekli(ham, "SÜRE · Süre sınırı içinde hiçbir gelecek tamamlanmadı. Kayıt yazılmadı.")
    n = yapilan["ana"] = len(ham)
    S = yatirim.Ornek(*genis, ham, gorev)
    D = yatirim.degerlendir(M, S, a)
    karar = yatirim.sec(M, D)
    if not T["tam"]:
        merkez = plan[(karar["belirsiz_ucuz"] or [karar["en_iyi"] or yatirim.en_yakin(M, S, D)])[0]]
        yeni = komsular(T["siganlar"], merkez, {p["kod"] for p, _ in adaylar}, s["aday"] - len(adaylar))
        if yeni:
            buyuk = yatirim.agac(M, [p for p, _ in adaylar + yeni])
            ek_dugum = len({x["no"] for x in buyuk[0]} - {x["no"] for x in genis[0]})
            sigar = P["komsu"] if P else n == T["ana"] and K.gecen() + 1.4 * K.tahmin(ek_dugum * n) < ANA_PAYI[kip][1] * s["saniye"]
            ham2 = K.dugum([("ana", (), buyuk[0], M["tohum"], range(n))], sinir(ANA_PAYI[kip][1]))["ana"] if sigar else []
            yapilan["komsu"] = len(ham2) == n
            if yapilan["komsu"]:
                adaylar, genis, ham = adaylar + yeni, buyuk, ham2
                S = yatirim.Ornek(*genis, ham, gorev)
                D = yatirim.degerlendir(M, S, a)
                karar = yatirim.sec(M, D)
    yuk["taban"], yuk["iz"] = 2 * len(adaylar) * n, 4 * len(adaylar)

    # Ek tekrar: sayısı baştan belli, gelecekleri tabanda kullanılmamış.
    bir_gelecek = K.tahmin(len(genis[0])) * K.isci
    E, neden = ek_adaylari(M, S, D, karar)
    ek, degisen, ek_k = dict(gerek=False, neden=neden, adaylar=[], taban_secim=karar["en_iyi"], secim=karar["en_iyi"], tekrar=0, planlar=[], sonuc="gereksiz"), {}, None
    if E:
        tani.asama("ek-tekrar")
        planlanan["ek"] = T["ek"]
        alt = yatirim.agac(M, [plan[k] for k in E])
        ek_ham = K.dugum([("ek", (), alt[0], M["tohum"], range(T["ana"], T["ana"] + (P["ek"] if P else T["ek"])))], None if P else son - 3 * bir_gelecek)["ek"]
        yapilan["ek"], yuk["ek"] = len(ek_ham), 2 * len(E) * len(ek_ham)
        ek, degisen, ek_k = ek_degerlendir(M, E, ek_ham, D, karar, neden, T["ana"] + 1, T["ek"])
    D_son = {k: {**r, **degisen.get(k, {})} for k, r in D.items()}
    for k, r in D_son.items():
        if k not in S.yollar and r["durum"] != "butce" and yatirim.kaynagi_belli(M, plan[k]):
            r["durum"] = "denenmedi"
    sonuc, R = son_karar(M, S, D_son, karar, ek, ek_k)
    aday, disarida = sonuc["en_iyi"] or yatirim.en_yakin(M, S, D_son), [r["kod"] for r in R if r["kod"] not in E and not esit_mi(r)]
    if ek_k and not sonuc["en_iyi"]:  # Ek tekrar seçemedi: sınanmamış uygun veya belirsiz planlar için bir şey söylenemez.
        disarida = [k for k, r in D_son.items() if r["durum"] in ("uygun", "belirsiz") and k not in E]

    # Teyit: yalnız C, aday ve kural dondurulduktan sonra.
    teyit = None
    if kip == "C" and sonuc["en_iyi"]:
        donmus = dondur(M, veri, sonuc, R, E, T["teyit"], s["tekrar"])
        planlanan["teyit"], disarida = donmus["tekrar"], donmus["kapsam_disi"]
    if planlanan["teyit"] and all(yapilan[k] == planlanan[k] for k in ("ana", "komsu", "ek")):  # Yarım aramanın ön izi dondurulup teyit edilmez.
        tani.asama("teyit")
        alt = yatirim.agac(M, [plan[k] for k in donmus["adaylar"]])
        t_ham = K.dugum([("teyit", (), alt[0], donmus["tohum"], range(P["teyit"] if P else donmus["tekrar"]))], None if P else son - 3 * bir_gelecek)["teyit"]
        yapilan["teyit"], yuk["teyit"] = len(t_ham), 2 * len(donmus["adaylar"]) * len(t_ham)
        teyit = teyit_degerlendir(M, donmus, t_ham)

    # İz zorunludur. Darboğaz ve kapatma ancak süre yeterse yapılır.
    tani.asama("sinama")
    yollar = [*dict.fromkeys([*yatirim.tabanlar(M), aday])]
    alt = sum(not x["stres"] for x in yatirim.agac(M, [plan[k] for k in yollar])[0])
    d = min(M["duyarlilik"]["darbogaz"], n)
    sinama_dugum = d * alt * (len(M["islem"]) + 2) + d * len(yollar) * (2 + len(M["temel"]["hatlar"]) + len(M["temel"]["ekipler"]))
    yapilan["sinama"] = P["sinama"] if P else K.durduran is None and K.gecen() + 1.3 * K.tahmin(sinama_dugum) + 1.5 * bir_gelecek < son
    K.is_son = son if yapilan["sinama"] and not P else None
    try:
        sinama = yatirim.sinamalar(M, veri, K, S, yollar, yalniz_iz=not yapilan["sinama"])
    except SinamaYarim:  # Yarım sınamadan sonuç okunmaz.
        K.is_son, yapilan["sinama"] = None, False
        sinama = yatirim.sinamalar(M, veri, K, S, yollar, yalniz_iz=True)
    yuk["sinama"] = sinama_yuku(M, len(yollar)) if yapilan["sinama"] else 0

    # Koşullar ve ayrı tohumlar: yalnız bütün küme sayılırken.
    dar = yatirim.agac(M, [p for p, _ in adaylar if not yatirim.butce_durumu(M, p, a)[0]])
    tani.asama("duyarlilik")
    duy, tey, ham = M["duyarlilik"], M["teyit"], {}
    adlar = [("kosul", i, ("kosul", k["tur"], k["deger"]), ((k["tur"], k["deger"]),), M["tohum"], duy["tekrar"]) for i, k in enumerate(duy["kosullar"])]
    adlar += [("tohum", i, ("teyit", t), (), t, tey["tekrar"]) for i, t in enumerate(tey["tohumlar"])]
    for grup in ("kosul", "tohum"):
        kollar = [x for x in adlar if x[0] == grup and x[1] in (P or T)[grup] and (P or K.durduran is None)]
        for (_, i, ad, *_, tekrar), cikti in zip(kollar, K.dugum([(ad, kosul, dar[0], tohum, range(tekrar)) for _, _, ad, kosul, tohum, tekrar in kollar], None if P else son).values()):
            if len(cikti) == tekrar:  # Yarım kalan koşul yazılmaz.
                ham[ad] = cikti
                yapilan[grup].append(i)
                yuk[grup] += 2 * len(dar[1]) * tekrar

    kismi, taban = yapilan != planlanan, {k: karar[k] for k in ("durum", "en_iyi", "ikinci", "belirsiz_ucuz")}
    dayanak, hassas, tohumlar = "ek" if ek_k else "taban", None, []
    on_iz = None
    if kismi and not M["eksik"]:
        sonuc, on_iz, ek, teyit = yarim_karar(sonuc, taban, dayanak, R, disarida, ek, teyit)
        R, disarida, taban = [], [], None
    out = yatirim.govde(M, S, D_son, sonuc, aday, sinama)
    if not kismi:  # Yarım kaydın değişim hesabı ve ayrı tohum kıyası yazılmaz, ikisi de bir seçimi ölçer.
        hassas = yatirim.duyarlilik(M, S, D, karar, ham, dar, gorev)
        tohumlar = yatirim.ayri_tohumlar(M, ham, dar, gorev, a, sonuc["en_iyi"])
    if hassas:  # Duyarlılık taban geleceklerinin hesabıdır, kıyas ölçüsü de taban seçimidir. kiyas bu ölçünün son seçim olup olmadığını söyler.
        temel, hedef = karar["en_iyi"], sonuc["en_iyi"]
        hassas.update(temel=temel, hedef=hedef, kiyas="yok" if not temel else "secim" if temel == hedef else "baska_plan", denenmeyen=[k["ad"] for i, k in enumerate(duy["kosullar"]) if i not in yapilan["kosul"]],
                      hedef_kosul=[dict(**k, **{ad: r[ad] for ad in ("tekrar", "ana_durum", "ana_npv", "secim", "ayni")}) for k in duy["kosullar"] if hedef and ("kosul", k["tur"], k["deger"]) in ham
                                   for r in [yatirim.alt_karar(M, yatirim.Ornek(*dar, ham["kosul", k["tur"], k["deger"]], gorev), a, hedef)]])
    out.update(duyarlilik=hassas, teyit=tohumlar, ek_tekrar=ek, teyit_grubu=teyit)
    out["karar"].update(taban=taban, dayanak=None if on_iz else dayanak, teyit=teyit and teyit["sonuc"], on_iz=on_iz, rakipler=R, sinanmayan=disarida)
    out["karar"]["acik"] = acik_nedenler(out, T["tam"], kismi)
    out["kurallar"]["arama"] = list(KURALLAR)
    out["arama"].update(adaylar=[dict(kod=p["kod"], neden=neden_) for p, neden_ in adaylar], denenmeyen=sum(p["durum"] == "denenmedi" for p in out["planlar"]))
    out["hesap"] = dict(kip=kip, sinir={k: v for k, v in s.items() if k != "kip"}, planlanan=planlanan, yapilan=yapilan, degerlendirme=yuk | dict(toplam=sum(yuk.values())),
                        kismi=kismi, kalan=kalanlar(M, planlanan, yapilan) if kismi else [])
    return out


def yarim_karar(sonuc, taban, dayanak, R, disarida, ek, teyit):
    """Yarım kalan hesabın kararı: kesin seçim yoktur. O ana kadar görülen, sonuç diye okunamayacak ayrı bir ön izde durur.

    Döner: karar, ön iz, ek tekrar kaydı ve teyit kaydı. Alt kayıtların sonucu da "kismi" olur, tamamlanmış aşamanın kendi bulgusu on_sonuc'tadır.
    """
    on_iz = dict(durum=sonuc["durum"], secim=sonuc["en_iyi"], ikinci=sonuc["ikinci"], esitler=sonuc["esitler"], belirsiz_ucuz=sonuc["belirsiz_ucuz"], uygun=sonuc["uygun"],
                 dayanak=dayanak, taban=taban, rakipler=R, sinanmayan=disarida)
    ek = dict(ek, sonuc="kismi", secim=None, taban_secim=None, on_sonuc=ek["sonuc"], on_secim=ek["secim"])
    if teyit:
        teyit = dict(teyit, sonuc="kismi", on_sonuc=None if teyit["sonuc"] == "kismi" else teyit["sonuc"])
    return dict(durum="kismi", en_iyi=None, ikinci=None, esitler=[], belirsiz_ucuz=[], uygun=None), on_iz, ek, teyit


def acik_nedenler(out, tam, kismi):
    """Kararın neden kesinleşmediği. Boş liste yalnız tam kümede, kısmi olmayan, bütün rakipleri teyide giren ve bağımsız teyidi geçen seçimdedir."""
    k, t = out["karar"], out["teyit_grubu"]
    if kismi:
        return ["Girdide bilinmeyen tutar veya kaynak var."] * (k["durum"] == "eksik") + ["Süre veya bellek sınırı dolduğu için sonuç kısmi, kesin seçim yapılmadı."] + ["Plan kümesinin tamamı denenmedi."] * (not tam)
    uygun = {p["kod"] for p in out["planlar"] if p["durum"] == "uygun"} & set(k["sinanmayan"])
    secim = {"eksik": "Girdide bilinmeyen tutar veya kaynak var.", "uygulanamaz": "Denenen planların hiçbiri bütün koşulları sağlamıyor.",
             "belirsiz": f"Taze geleceklerde sınanan planların hiçbiri koşulları kesin sağlamadı, tabanda sağlayan {len(uygun)} plan ise sınanmadı." if uygun
             else "Hiçbir planın bütün koşulları sağladığı kesin değil."}.get(k["durum"])
    teyit = ("Bağımsız teyit yapılmadı." if t is None else {"belirsiz": "Bağımsız teyit kesin sonuç vermedi.", "dogrulanmadi": "Bağımsız teyit seçimi doğrulamadı."}.get(t["sonuc"]))
    kalan = [r for r in k["rakipler"] if t is None and r["kaynak"] == "ek"]
    esit = sum(map(esit_mi, k["rakipler"]))
    return [x for x in (secim, None if tam else "Plan kümesinin tamamı denenmedi.", *([
        f"Daha iyi olabilecek {len(k['sinanmayan'])} plan {'teyide sığmadı' if t else 'taze geleceklerde sınanmadı'}." if k["sinanmayan"] else None,
        f"Seçimin yerini alabilecek {len(kalan)} plan taze geleceklerde de elenemedi." if kalan else None,
        f"Tam eşit maliyetli {esit} uygun plan daha var, seçim sadelik sırasıyla yapıldı." if esit else None, teyit] if k["en_iyi"] else [])) if x]


def kalanlar(M, planlanan, yapilan):
    """Süre veya bellek yüzünden yapılamayanlar, okunur biçimde."""
    say = lambda k, ad: [f"{ad}: planlanan {planlanan[k]} gelecekten {yapilan[k]} tanesi bitti."] if yapilan[k] < planlanan[k] else []
    return [*say("ana", "Taban"), *(["Yakın komşu adaylar denenmedi."] if not yapilan["komsu"] else []), *say("ek", "Ek tekrar"), *say("teyit", "Bağımsız teyit"),
            *(["Darboğaz ve kaynak kapatma sınamaları yapılmadı."] if not yapilan["sinama"] else []),
            *[f"Koşul denenmedi: {k['ad']}." for i, k in enumerate(M["duyarlilik"]["kosullar"]) if i in planlanan["kosul"] and i not in yapilan["kosul"]],
            *[f"Ayrı tohum denenmedi: {t}." for i, t in enumerate(M["teyit"]["tohumlar"]) if i in planlanan["tohum"] and i not in yapilan["tohum"]]]


def program_oku(v, s, M):
    """Kayıttan gelen iş planı komut değildir. Alanları, türleri ve kipin sınırlarını aşmadığı denetlenir."""
    T = tasarla(M, s)
    gerekli(type(v) is dict and set(v) == {"ana", "komsu", "ek", "teyit", "sinama", "kosul", "tohum"}, "Kayıttaki iş planı geçersiz.")
    ust = dict(ana=T["ana"], ek=T["ek"], teyit=s["tekrar"] if s["kip"] == "C" else 0)
    gerekli(all(type(v[k]) is int and 0 <= v[k] <= n for k, n in ust.items()) and v["ana"] > 0 and type(v["komsu"]) is bool and type(v["sinama"]) is bool
            and all(type(v[k]) is list and v[k] == [i for i in T[k] if i in v[k]] and all(type(i) is int for i in v[k]) for k in ("kosul", "tohum")), "Kayıttaki iş planı geçersiz.")
    return v

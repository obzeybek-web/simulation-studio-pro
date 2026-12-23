"""Rota gününü sentetik bir takvime yayar: arıza, onarım, süre ve kaynak belirsizliği altında iki politika.

Günün çizelgesi ve görev tahsisi rota.py'dedir, burada yeniden yazılmaz. Bu dosya günler arasında devreden
durumu (hizmet maruziyeti, onarım kuyruğu, planlı bakım) ve eşlenmiş tekrarları yönetir. Bir tekrarın dış
koşulları politikadan önce üretilir. İki politika aynı süreleri, kesintileri ve arıza eşiklerini okur.
"""
from datetime import date, timedelta
from math import inf, log
from random import Random

import rota
from aralik import eslenmis, oran, ortalama, yuvarla
from gecmis import incele
from horizon import gerekli
from rota import KOD, alanlar, aralik, dizi, tam, yazi

SURUM = "rams-1.1"
GUN_DK = 1440
AZAMI_GUN_HESABI = 600_000
DENETLENEN = 20  # Kısıtları ayrıca sınanan tekrar sayısı.
AYLAR = "Oca Şub Mar Nis May Haz Tem Ağu Eyl Eki Kas Ara".split()
HAFTA = "Pzt Sal Çar Per Cum Cmt Paz".split()
ETKENLER = ("bakim", "ariza", "kaynak", "sure")
KAPAT = ("yok", *ETKENLER, "hepsi")
RUTIN = ("her_gun", "sefer_sonrasi")
TAKVIM = dict(hat_kapali="ad tur kim gunler bas son", ekip_yok="ad tur kim gunler",
              planli_bakim="ad tur kim gunler", onarim_yok="ad tur gunler")
OLCULER = ("aksamali", "genis")  # Zamanında çıkış, bir de yolda kalan sefer dahil. Kararları ayrı yazılır.
KIYAS = dict(ikinci="az", ilk="cok", esit="esit", belirsiz="belirsiz")  # Alternatifin ana düzene göre aksamalı günü.
OLAY = dict(hat_kapali="ad tur kim binde bas son", ekip_yok="ad tur kim binde", onarim_yok="ad tur binde")
KURALLAR = [
    "Her gün aynı görev planı yinelenir. Günün çizelgesi, öncelik ve yedek seçimi rota deneyinin kurallarıdır.",
    "Yedek lokomotif zamanında hazırsa görev aksamış sayılmaz. İhtiyaç saatinden bir dakika sonra hazır olan aksar.",
    "Arıza yalnız seferde geçen hizmet süresinde oluşur. Depoda bekleyen lokomotif maruziyet biriktirmez.",
    "Seferde arızalanan lokomotif o gün yeniden göreve verilmez, onarım sırasına girer. Bu olay ayrı sayılır.",
    "Arızalanan lokomotifin o gün başka görevi varsa, ihtiyaç saati geçmemiş görevler aynı kuralla yeniden dağıtılır. "
    "Başlamış görev değişmez, seferdeki lokomotif dönüşüne kadar boş sayılmaz.",
    "Tek onarım yeri ve ekibi vardır. İşler giriş sırasıyla yapılır, gece bölünür ve ertesi gün kaldığı yerden sürer.",
    "Onarımdan dönen lokomotif o günkü rutin rotasını dönüş anından sonra yapar.",
    "Adım süresi, adım başlamadan önceki ölçümle bilinir. Kalan vardiyaya sığmayacak iş başlatılmaz.",
    "İki politika aynı tekrarda aynı süreleri, kesintileri, arıza eşiklerini ve onarım sürelerini görür. "
    "Arızanın günü politikaya göre değişebilir, çünkü eşik takvimle değil hizmet saatiyle dolar.",
]


# --- Girdi -----------------------------------------------------------------

def tarih(v):
    gerekli(type(v) is str and len(v) == 10, "Başlangıç YYYY-AA-GG olmalı.")
    t = date.fromisoformat(v)
    gerekli(t.isoformat() == v and 2000 <= t.year <= 2100, "Başlangıç tarihi geçersiz.")
    return t


def kod(v):
    gerekli(type(v) is str and KOD.fullmatch(v), "Kod küçük ASCII harfle başlamalı.")
    return v


def tekil(liste, ad):
    gerekli(len(set(liste)) == len(liste), f"Yinelenen {ad}.")
    return liste


def politika_oku(v, temel):
    alanlar(v, "id ad kisa degisim")
    m = rota.uygula(temel, dizi(v["degisim"], 0, 4))
    return dict(id=kod(v["id"]), ad=yazi(v["ad"]), kisa=yazi(v["kisa"]), degisiklik=len(v["degisim"]),
                m=m, sira=rota.oncelik(m), kaynak={})


def olay_oku(v, turler, temel, gun):
    """Takvimde bilinen veya günlük olasılığı verilen kaynak yokluğu."""
    tur = v.get("tur") if type(v) is dict else None
    gerekli(type(tur) is str and tur in turler, "Takvim türü tanınmıyor.")
    alanlar(v, turler[tur])
    r = dict(tur=tur, ad=yazi(v["ad"]), kim=v.get("kim"), pencere=None)
    if tur != "onarim_yok":
        tablo = dict(hat_kapali="hatlar", ekip_yok="ekipler", planli_bakim="lokomotifler")[tur]
        gerekli(type(r["kim"]) is str and rota.bul(temel, tablo, r["kim"]), "Takvimde tanımsız kaynak.")
    if tur == "hat_kapali":
        r["pencere"] = aralik([v["bas"], v["son"]], temel["ufuk"])
    if "gunler" in v:
        r["gunler"] = tekil([tam(g, 1, gun, "Takvim günü") for g in dizi(v["gunler"], 1, gun)], "takvim günü")
    else:
        r["binde"] = tam(v["binde"], 0, 1000, "Binde olasılık")
    return r


def tarama_oku(v, temel):
    """Tek ekseni değiştiren koşullar. Taban değeri listede bulunur ve ayrıca koşulmaz."""
    tur = v.get("tur") if type(v) is dict else None
    gerekli(type(tur) is str and tur in ("kapat", "gelis", "sure", "ariza", "rutin"), "Tarama türü tanınmıyor.")
    alanlar(v, "tur ad kim degerler" if tur in ("gelis", "sure") else "tur ad degerler")
    kim, d = v.get("kim"), dizi(v["degerler"], 2, 9)
    if tur in ("kapat", "rutin"):
        evren = KAPAT if tur == "kapat" else RUTIN
        gerekli(all(type(x) is str and x in evren for x in d), "Tarama değeri tanımsız.")
        taban = evren[0]
        d = [x for x in evren if x in tekil(d, "tarama değeri")]
    else:
        alt, ust, taban = dict(gelis=(-240, 240, 0), sure=(20, 300, 100), ariza=(0, 1000, 100))[tur]
        for x in d:
            tam(x, alt, ust, "Tarama değeri")
        d = sorted(tekil(d, "tarama değeri"))
        if tur == "gelis":
            hedef = rota.bul(temel, "lokomotifler", kim) if type(kim) is str else None
            gerekli(hedef and all(temel["ufuk"][0] <= hedef["gelis"] + x < temel["ufuk"][1] for x in d),
                    "Kaydırılan geliş geçersiz.")
        elif tur == "sure":
            gerekli(type(kim) is str and kim in temel["islemler"], "Taranan işlem tanımsız.")
    gerekli(taban in d, "Tarama taban değeri içermeli.")
    return dict(tur=tur, ad=yazi(v["ad"]), kim=kim, taban=taban, degerler=d)


def model(veri):
    """Ham JSON sözleşmesini doğrula. Gerçek veri etiketi, eksik alan ve aşırı hesap reddedilir."""
    alanlar(veri, "sema kaynak baslangic gun tohum tekrar tarama_tekrar gunluk_plan politikalar alternatifler "
                  "sure_yuzde gruplar onarim baslangic_onarim takvim gunluk_olay taramalar karar gecmis")
    gerekli((veri["sema"], veri["kaynak"]) == ("rams-1", "sentetik"), "Yalnız sentetik rams-1 girdisi kabul edilir.")
    gun = tam(veri["gun"], 1, 60, "Gün")
    tekrar = tam(veri["tekrar"], 50, 5000, "Tekrar")
    alt_tekrar = tam(veri["tarama_tekrar"], 50, tekrar, "Tarama tekrarı")
    temel, _, _ = rota.model(veri["gunluk_plan"])
    politikalar = [politika_oku(p, temel) for p in dizi(veri["politikalar"], 2, 2)]
    alternatifler = [politika_oku(p, temel) for p in dizi(veri["alternatifler"], 0, 6)]
    tekil([p["id"] for p in politikalar + alternatifler], "politika")
    gerekli(politikalar[0]["m"] != politikalar[1]["m"], "İki politika aynı.")

    loklar = [x["id"] for x in temel["lokomotifler"]]
    sure = veri["sure_yuzde"]
    gerekli(type(sure) is dict and set(sure) == set(temel["islemler"]), "Her işlem için süre dağılımı gerekli.")
    for v in sure.values():
        for x in dizi(v, 3, 3):
            tam(x, 10, 400, "Süre yüzdesi")
        gerekli(v[0] <= v[1] <= v[2], "Süre yüzdesi en az, en sık, en çok sırasında olmalı.")
    gruplar, hiz = {}, {}
    for g in dizi(veri["gruplar"], 1, 6):
        alanlar(g, "id ad lok ariza_10000_saat")
        gerekli(kod(g["id"]) not in gruplar, "Yinelenen grup.")
        uyeler = dizi(g["lok"], 1, len(loklar))
        gerekli(all(type(k) is str and k in loklar and k not in hiz for k in uyeler), "Grup üyesi geçersiz.")
        tekil(uyeler, "grup üyesi")
        v = tam(g["ariza_10000_saat"], 0, 5000, "Arıza varsayımı")
        gruplar[g["id"]] = dict(ad=yazi(g["ad"]), lok=list(uyeler), varsayim=v)
        hiz |= {k: v / 600_000 for k in uyeler}  # Hizmet dakikası başına.
    gerekli(set(hiz) == set(loklar), "Her lokomotif bir grupta olmalı.")

    o = alanlar(veri["onarim"], "ad vardiya cekme saat_yuzde")
    dagilim = []
    for x in dizi(o["saat_yuzde"], 1, 10):
        dizi(x, 2, 2)
        dagilim.append((tam(x[0], 1, 720, "Onarım saati"), tam(x[1], 1, 100, "Onarım yüzdesi")))
    gerekli(sum(p for _, p in dagilim) == 100 and tekil([s for s, _ in dagilim], "onarım saati") == sorted(s for s, _ in dagilim),
            "Onarım yüzdeleri 100 etmeli, saatler artmalı.")
    onarim = dict(ad=yazi(o["ad"]), vardiya=aralik(o["vardiya"], temel["ufuk"]), cekme=tam(o["cekme"], 0, 720, "Çekme"),
                  dagilim=dagilim)
    devreden = []
    for x in dizi(veri["baslangic_onarim"], 0, len(loklar)):
        alanlar(x, "lok saat")
        gerekli(type(x["lok"]) is str and x["lok"] in loklar, "Devreden onarımda tanımsız lokomotif.")
        devreden.append((x["lok"], 60 * tam(x["saat"], 1, 720, "Kalan onarım saati")))
    tekil([k for k, _ in devreden], "devreden onarım")

    bas = tarih(veri["baslangic"])
    takvim = [olay_oku(x, TAKVIM, temel, gun) for x in dizi(veri["takvim"], 0, 20)]
    olaylar = [olay_oku(x, OLAY, temel, gun) for x in dizi(veri["gunluk_olay"], 0, 8)]
    gunler = []
    for d in range(gun):
        t = bas + timedelta(d)
        bugun = [x for x in takvim if d + 1 in x["gunler"]]
        gunler.append(dict(no=d + 1, tarih=t.isoformat(), etiket=f"{t.day} {AYLAR[t.month - 1]} {HAFTA[t.weekday()]}",
                           hafta=t.weekday(), takvim=[x["ad"] for x in bugun], kaynak=kaynak_durumu(bugun),
                           bakimda=frozenset(x["kim"] for x in bugun if x["tur"] == "planli_bakim")))
    gunler[0]["takvim"] += [f"{k} onarımı devrediyor, {dk // 60} saat iş kaldı" for k, dk in devreden]
    taramalar = [tarama_oku(x, temel) for x in dizi(veri["taramalar"], 0, 8)]
    tekil([(t["tur"], t["kim"]) for t in taramalar], "tarama")
    k = alanlar(veri["karar"], "asgari_gun")
    kosul = sum(len(t["degerler"]) - 1 for t in taramalar)
    gerekli(gun * (2 * tekrar + alt_tekrar * (2 * kosul + len(alternatifler))) <= AZAMI_GUN_HESABI,
            "Hesap sınırı aşılıyor. Tekrar, gün veya tarama sayısını azaltın.")
    return dict(gun=gun, tohum=tam(veri["tohum"], 0, 2**53, "Tohum"), tekrar=tekrar, tarama_tekrar=alt_tekrar, temel=temel,
                politikalar=politikalar, alternatifler=alternatifler, sure=sure, gruplar=gruplar, hiz=hiz, onarim=onarim,
                devreden=devreden, olaylar=olaylar, gunler=gunler, taramalar=taramalar,
                asgari=tam(k["asgari_gun"], 0, gun, "Asgari fark"),
                kesit=incele(veri["gecmis"], {g: x["varsayim"] for g, x in gruplar.items()}))


def kaynak_durumu(olaylar):
    """(kapalı hat pencereleri, bulunmayan ekipler, onarım yeri kapalı mı)"""
    return (tuple((x["kim"], *x["pencere"]) for x in olaylar if x["tur"] == "hat_kapali"),
            tuple(x["kim"] for x in olaylar if x["tur"] == "ekip_yok"), any(x["tur"] == "onarim_yok" for x in olaylar))


def kosul(M, tur="kapat", kim=None, deger="yok"):
    """Tek bir varsayımı değiştirilmiş koşul. Politika bilgisi taşımaz."""
    return dict(
        gelis={x["id"]: x["gelis"] + (deger if tur == "gelis" and x["id"] == kim else 0) for x in M["temel"]["lokomotifler"]},
        sure={k: deger if tur == "sure" and k == kim else 100 for k in M["temel"]["islemler"]},
        ariza=deger if tur == "ariza" else 100, rutin=deger if tur == "rutin" else RUTIN[0],
        kapat=frozenset(ETKENLER if deger == "hepsi" else (deger,) if tur == "kapat" and deger != "yok" else ()), tam={})


# --- Dış koşullar ----------------------------------------------------------

class Dis:
    """Bir tekrarın dış koşulları. Politikayı bilmez, iki politika aynı nesneyi okur."""

    def __init__(self, M, tekrar):
        z = Random(f"{M['tohum']}:{tekrar}:gun")
        self.M, self.ek, self.bellek = M, {}, {}
        dagilim = {k: (v[0], v[2], v[1]) for k, v in M["sure"].items()}
        self.yuzde = [[[z.triangular(*dagilim[i]) for i, _ in x["rota"]] for x in M["temel"]["lokomotifler"]]
                      for _ in range(M["gun"])]
        self.olay = [[x for x in M["olaylar"] if 1000 * z.random() < x["binde"]] for _ in range(M["gun"])]
        self.kaynak = [tuple(a + b for a, b in zip(g["kaynak"], kaynak_durumu(o))) if o else g["kaynak"]
                       for g, o in zip(M["gunler"], self.olay)]
        self.arizalar = {k: (Random(f"{M['tohum']}:{tekrar}:{k}"), []) for k in M["hiz"]}

    def ariza(self, k, i):
        """k lokomotifinin i. arızası: birim üstel eşik ve onarım dakikası. Sıra politikadan bağımsızdır."""
        z, liste = self.arizalar[k]
        while len(liste) <= i:
            esik, u, sure = -log(1 - z.random()), 100 * z.random(), 0
            for saat, yuzde in self.M["onarim"]["dagilim"]:
                sure, u = saat, u - yuzde
                if u < 0:
                    break
            liste.append((esik, 60 * sure))
        return liste[i]

    def rotalar(self, K):
        """[gün][lokomotif] -> ((işlem, dakika), …). Süre sapması kapalıysa en sık değer değil, plan süresi kullanılır."""
        sabit = "sure" in K["kapat"]
        no = sabit, tuple(K["sure"].items())
        if no not in self.ek:
            self.ek[no] = [[tuple((i, max(1, int(s * K["sure"][i] * (100 if sabit else y) / 10000 + .5)))
                                  for (i, s), y in zip(x["rota"], yy))
                            for x, yy in zip(self.M["temel"]["lokomotifler"], gun)] for gun in self.yuzde]
        return self.ek[no]


# --- Bir gün ---------------------------------------------------------------

def gun_coz(P, kaynak, durumlar, bellek):
    """Rota motorunu o günün hatları, ekipleri ve lokomotifleriyle çalıştır. durumlar: (geliş, rota) veya None.

    bellek, bütün girdisi aynı olan günü yeniden çözmez. Anahtar girdinin tamamıdır, sonuç değiştirilmez.
    """
    kapali, yok, _ = kaynak
    no = P["id"], kapali, yok, tuple(durumlar)
    if no not in bellek:
        bellek[no] = _gun_coz(P, kapali, yok, durumlar)
    return bellek[no]


def _gun_coz(P, kapali, yok, durumlar):
    if (kapali, yok) not in P["kaynak"]:
        m = P["m"]
        for hat, a, b in kapali:
            m = rota.degistir(m, "hatlar", hat, acik=rota.kes(rota.bul(m, "hatlar", hat)["acik"], a, b))
        for ekip in yok:
            m = rota.degistir(m, "ekipler", ekip, yetki=())
        P["kaynak"][kapali, yok] = m
    m = P["kaynak"][kapali, yok]
    m = {**m, "lokomotifler": [{**x, "rota": (), "goreve": False} if d is None else {**x, "gelis": d[0], "rota": d[1]}
                               for x, d in zip(m["lokomotifler"], durumlar)]}
    kayit = rota.cizelge(m, P["sira"])
    hazir = rota.hazirlar(m, kayit)
    return m, kayit, hazir, rota.tahsis(m, hazir)


def yeniden_dagit(m, hazir, kalan, sefer, bozuk):
    """Gün içi arızadan sonra başlamamış görevler (kalan). Kural sabahkiyle aynıdır, zamanındaki plan korunur.

    Seferdeki lokomotif dönüşüne kadar boş değildir, arızalanan o gün hiç boş değildir.
    """
    bos = dict(hazir)
    for g in m["gorevler"]:
        if (k := sefer.get(g["id"])) is not None:
            bos[k] = max(bos[k], g["donus"])
    return rota.tahsis({**m, "gorevler": kalan}, bos | dict.fromkeys(bozuk))


def gunu_yurut(m, hazir, atama, kalan, oran):
    """Sabahki dağıtımı ihtiyaç saatlerine göre yürüt. Girdileri değiştirmez.

    kalan: lokomotif -> arıza eşiğine kalan birikim. Döner: giden görevler {görev: lokomotif},
    arızalar {lokomotif: (dakika, görev)}, toplam hizmet dakikası ve yeni kalan.
    """
    sefer, ariza, hizmet, kalan, bilinen = {}, {}, 0, dict(kalan), set()
    sirali = sorted(m["gorevler"], key=lambda g: g["ihtiyac"])
    for i, g in enumerate(sirali):
        yeni = {k for k, (t, _) in ariza.items() if t <= g["ihtiyac"]} - bilinen
        if yeni:
            bilinen |= yeni
            acik = {x["id"] for x in sirali[i:]}
            if any(atama.get(x) in yeni for x in acik):
                atama = yeniden_dagit(m, hazir, [x for x in m["gorevler"] if x["id"] in acik], sefer, bilinen)
        k = atama.get(g["id"])
        if k is None:
            continue
        sefer[g["id"]] = k
        sure, hiz = g["donus"] - g["kalkis"], oran[k]
        if hiz and kalan[k] <= hiz * sure:
            sure = min(sure, max(1, int(kalan[k] / hiz) + 1))
            ariza[k] = g["kalkis"] + sure, g["id"]
        else:
            kalan[k] -= hiz * sure
        hizmet += sure
    return sefer, ariza, hizmet, kalan


def onar(kuyruk, pencere, bos, donen, isler):
    """Tek onarım yeri, giriş sırası. Pencereye sığmayan iş kaldığı yerden sürer. [giriş, lokomotif, kalan dk]"""
    while kuyruk and pencere:
        bas = max(bos, kuyruk[0][0], pencere[0])
        sure = min(kuyruk[0][2], pencere[1] - bas)
        if sure <= 0:
            break
        bos = bas + sure
        kuyruk[0][2] -= sure
        isler.append((kuyruk[0][1], bas, bos))
        if kuyruk[0][2]:
            break
        donen[kuyruk.pop(0)[1]] = bos
    return bos


# --- Bir ay ----------------------------------------------------------------

class Ay:
    """Bir politikanın bir tekrardaki bütün günleri."""

    def __init__(self, M, P, D, K, ayrinti=False, iz=False):
        self.M, self.P, self.D, self.K = M, P, D, K
        self.loklar = [x["id"] for x in M["temel"]["lokomotifler"]]
        self.aksamali = self.aksayan = self.genis = 0  # Gün, görev, aksama veya yolda arıza olan gün.
        self.ariza = self.maruziyet = self.kapanan = 0
        self.gunler, self.duruslar, self.isler, self.denetim = [], [], [], []
        self.depo = {}  # Yalnız rutin sefer sonrası gerekiyorsa: depoda kalan lokomotifin biten adım sayısı.
        self.sayac = {k: 0 for k in self.loklar}
        self.kalan = {k: D.ariza(k, 0)[0] for k in self.loklar}
        self.kuyruk, self.acik, self.bos = [], {}, 0
        if "ariza" not in K["kapat"]:
            for k, sure in M["devreden"]:
                self.kuyruk.append([0, k, sure])
                self.acik[k] = 0
        self.oran = {k: 0 if "ariza" in K["kapat"] else v * K["ariza"] / 100 for k, v in M["hiz"].items()}
        rotalar = D.rotalar(K)
        for d in range(M["gun"]):
            self.gun(d, rotalar[d], ayrinti, iz)
        ufuk = GUN_DK * M["gun"]
        self.duruslar += [(k, a, ufuk) for k, a in self.acik.items()]

    def durum(self, d, rotalar, kaldir=()):
        """Her lokomotifin geliş dakikası ve rotası, hizmet dışıysa None. kaldir: yok sayılan etkenler."""
        onarimda, donen = ((), {}) if "ariza" in kaldir else (self.onarimda, self.donen)
        bakimda = () if "bakim" in kaldir else self.bakimda
        m, sonuc = self.M["temel"], []
        for k, r in zip(self.loklar, rotalar):
            if k in onarimda or k in bakimda:
                sonuc.append(None)
            elif k in donen:
                sonuc.append((max(self.K["gelis"][k], donen[k] - GUN_DK * d + m["gecis"]), r))
            elif self.depo.get(k) is not None:
                sonuc.append((m["ufuk"][0], r[self.depo[k]:]))
            else:
                sonuc.append((self.K["gelis"][k], r))
        return sonuc

    def gun(self, d, rotalar, ayrinti, iz):
        M, P, K, D = self.M, self.P, self.K, self.D
        bas = GUN_DK * d
        bilgi = M["gunler"][d]
        kaynak = ((), (), False) if "kaynak" in K["kapat"] else D.kaynak[d]
        self.bakimda = frozenset() if "bakim" in K["kapat"] else bilgi["bakimda"]
        sabah = [x[1] for x in self.kuyruk]
        pencere = () if kaynak[2] else tuple(bas + x for x in M["onarim"]["vardiya"])
        self.donen = {}
        self.onarim(pencere, self.donen)
        self.onarimda = frozenset(x[1] for x in self.kuyruk)
        m, kayit, hazir, atama = gun_coz(P, kaynak, self.durum(d, rotalar), D.bellek)

        once = self.kalan  # Günün başındaki eşikler. Karşı olgu günü de buradan başlar.
        sefer, ariza, hizmet, self.kalan = gunu_yurut(m, hazir, atama, once, self.oran)
        arizalar = []
        for k, (t, g) in ariza.items():
            arizalar.append((bas + t, k, g, D.ariza(k, self.sayac[k])[1]))
            self.sayac[k] += 1
            self.kalan[k] = D.ariza(k, self.sayac[k])[0]
            self.acik[k] = bas + t
        arizalar.sort()
        aksayan = [g["id"] for g in m["gorevler"] if g["id"] not in sefer]
        self.maruziyet += hizmet
        self.ariza += len(arizalar)
        self.kuyruk += [[an + M["onarim"]["cekme"], k, dk] for an, k, _, dk in arizalar]
        self.aksamali += bool(aksayan)
        self.aksayan += len(aksayan)
        self.genis += bool(aksayan or arizalar)
        if ayrinti:
            satir = dict(aksayan=aksayan, neden=self.nedenler(d, rotalar, kaynak, aksayan, once, ariza),
                         kesilen=[g for _, _, g, _ in arizalar], onarimda=sabah)
            if iz:
                satir |= dict(
                    gorev=[[g["id"], k, "acik" if k is None else "plan" if k == g["plan"] else "yedek",
                            hazir[k] if k else hazir[g["plan"]] if g["plan"] not in self.onarimda | self.bakimda else None]
                           for g in m["gorevler"] for k in (sefer.get(g["id"]),)],
                    plansiz={g["id"]: self.plan_kodu(g, hazir, ariza) for g in m["gorevler"] if sefer.get(g["id"]) != g["plan"]},
                    ariza=[[k, g, an - bas] for an, k, g, _ in arizalar],
                    donen={k: t - bas for k, t in self.donen.items()}, bakimda=sorted(self.bakimda))
            self.gunler.append(satir)
        if iz:
            self.denetim += [f"{d + 1}:{x}" for x in rota.denetle(m, gun_sonucu(m, kayit, hazir, sefer))]
            self.denetim += [f"{d + 1}:arizali" for g in m["gorevler"] if ariza.get(sefer.get(g["id"]), (inf,))[0] <= g["ihtiyac"]]
        if K["rutin"] == RUTIN[1]:
            for k in self.loklar:
                if k in self.onarimda or k in sefer.values():
                    self.depo[k] = None
                elif k not in self.bakimda:
                    self.depo[k] = (self.depo.get(k) or 0) + sum(x[0] == k for x in kayit)
        self.onarim(pencere, {})  # Bugün arızalananın onarımı aynı vardiyada başlayabilir.

    def onarim(self, pencere, donen):
        self.bos = onar(self.kuyruk, pencere, self.bos, donen, self.isler)
        for k, t in donen.items():
            self.duruslar.append((k, self.acik.pop(k), t))
            self.kapanan += 1

    def plan_kodu(self, g, hazir, ariza):
        """Planlı lokomotif bu görevi neden almadı?"""
        k = g["plan"]
        if not rota.bul(self.P["m"], "lokomotifler", k)["goreve"]:
            return "goreve_verilmez"
        if k in self.onarimda or k in self.bakimda:
            return "onarimda" if k in self.onarimda else "bakimda"
        if ariza.get(k, (inf,))[0] <= g["ihtiyac"]:
            return "arizalandi"
        return "bitmedi" if hazir[k] is None else "gec"

    def nedenler(self, d, rotalar, kaynak, aksayan, once, ariza):
        """Etken yalnız o gün tek başına kaldırılınca görevi kurtaran neden yazılır.

        Hepsi kaldırılsa da aksayan görev plan düzeninden, birden çok etkene bağlı olan 'coklu' sayılır. Etkeni
        kaldırılan gün aynı arıza eşikleriyle baştan yürütülür, gün içi arıza ve yeniden dağıtım orada da olur.
        """
        if not aksayan:
            return {}
        sabit = self.D.rotalar({**self.K, "kapat": frozenset(("sure",))})[d]
        bos_kaynak = ((), (), False)

        def eksik(*kaldir):
            m, _, hazir, a = gun_coz(self.P, bos_kaynak if "kaynak" in kaldir else kaynak,
                                     self.durum(d, sabit if "sure" in kaldir else rotalar, kaldir), self.D.bellek)
            if "ariza" not in kaldir and len(set(a.values())) < len(a):  # Tek görevli lokomotifin arızası başka görevi etkilemez.
                a = gunu_yurut(m, hazir, a, once, self.oran)[0]
            return {g["id"] for g in m["gorevler"]} - set(a)

        no = self.P["id"], tuple(sorted((k, v) for k, v in self.depo.items() if v is not None))
        if no not in self.K["tam"]:
            self.K["tam"][no] = eksik(*ETKENLER)
        var = [e for e, v in zip(ETKENLER, (self.bakimda, self.onarimda or self.donen or ariza, kaynak[0] or kaynak[1], rotalar != sabit)) if v]
        sonuc, onbellek = {}, {}
        for g in aksayan:
            if g in self.K["tam"][no]:
                sonuc[g] = "duzen"
                continue
            for e in var:
                if e not in onbellek:
                    onbellek[e] = eksik(e)
            kurtaran = [e for e in var if g not in onbellek[e]]
            sonuc[g] = kurtaran[0] if len(kurtaran) == 1 else "coklu"
        return sonuc

    def durus(self):
        """Arıza ve planlı bakım duruşu, dakika. Aynı an iki kez sayılmaz, çakışma arızaya yazılır."""
        ariza = sum(b - a for _, a, b in self.duruslar)
        bakim = 0
        for d, g in enumerate(self.M["gunler"]):
            for k in () if "bakim" in self.K["kapat"] else g["bakimda"]:
                a, b = GUN_DK * d, GUN_DK * (d + 1)
                bakim += GUN_DK - sum(max(0, min(b, y) - max(a, x)) for n, x, y in self.duruslar if n == k)
        return ariza, bakim


def gun_sonucu(m, kayit, hazir, atama):
    """rota.denetle için bağımsız kısıt denetiminin beklediği biçim."""
    adimlar = []
    for x in m["lokomotifler"]:
        for no, (islem, sure) in enumerate(x["rota"]):
            _, bas, bit, hat, ekip = kayit.get((x["id"], no), (None,) * 5)
            adimlar.append(dict(lok=x["id"], no=no, islem=islem, sure=sure, bas=bas, bit=bit, hat=hat, ekip=ekip))
    return dict(adimlar=adimlar, hazir=hazir, gorevler=[dict(id=g["id"], lok=atama.get(g["id"])) for g in m["gorevler"]])


# --- Deney -----------------------------------------------------------------

class Toplam:
    """Tekrar başına tam sayı ölçülerin toplamı ve karesi. Ondalık birikim hatası oluşmaz."""

    def __init__(self):
        self.n = self.s = self.k = 0

    def ekle(self, v):
        self.n, self.s, self.k = self.n + 1, self.s + v, self.k + v * v

    def ozet(self):
        return ortalama(self.n, self.s, self.k)


def ozetle(degerler):
    t = Toplam()
    for v in degerler:
        t.ekle(v)
    return t.ozet()


def tercih(fark, asgari):
    """Farkın aralığı, önceden yazılan asgari farkı bütünüyle aşıyorsa politika seçilir."""
    alt, ust = fark["aralik"]
    return "ikinci" if alt > asgari else "ilk" if ust < -asgari else "esit" if -asgari <= alt and ust <= asgari else "belirsiz"


def birlikte(zamaninda, genis):
    """İki ölçünün tercihleri tek öneriye ancak aynı yönde kesinse birleşir."""
    if zamaninda == genis:
        return zamaninda
    kesin = [t in ("ilk", "ikinci") for t in (zamaninda, genis)]
    return "celisik" if all(kesin) else "yalniz_zamaninda" if kesin[0] else "yalniz_yolda" if kesin[1] else "belirsiz"


def gun_ozeti(M, d, sayim, n):
    """Bir günün iki politikadaki olasılıkları ve eşlenmiş farkı."""
    p = []
    for s in sayim[d]["p"]:
        p.append(dict(aksama=s["aksama"], oran=yuvarla(s["aksama"] / n), aralik=yuvarla(oran(s["aksama"], n)),
                      genis=s["genis"], gorev=s["gorev"], neden=s["neden"], onarimda=s["onarimda"], kesilen=s["kesilen"]))
    a, b = sayim[d]["yalniz"]
    g = M["gunler"][d]
    return dict(no=g["no"], tarih=g["tarih"], etiket=g["etiket"], hafta=g["hafta"], takvim=g["takvim"], p=p,
                fark=dict(yalniz=[a, b], oran=yuvarla((a - b) / n), aralik=yuvarla(eslenmis(a, b, n))))


def kos(M):
    """Bütün tekrarlar. Aynı tekrarda bütün politika ve koşullar tek Dis nesnesini paylaşır."""
    N, n2, gun = M["tekrar"], M["tarama_tekrar"], M["gun"]
    gorevler, taban = [g["id"] for g in M["temel"]["gorevler"]], kosul(M)
    sayim = [dict(yalniz=[0, 0], p=[dict(aksama=0, genis=0, kesilen=0, gorev=dict.fromkeys(gorevler, 0),
                                         neden={g: {} for g in gorevler}, onarimda={k: 0 for k in M["hiz"]})
                                    for _ in range(2)]) for _ in range(gun)]
    olculer = ("aksamali", "aksayan", "genis", "ariza", "maruziyet", "kapanan", "acik", "durus_ariza", "durus_bakim", "onarim_is")
    ana = [{o: Toplam() for o in olculer} for _ in range(2)]
    fark = {o: Toplam() for o in ("aksamali", "aksayan", "genis")}
    dagilim, ustun, aylar = [{}, {}], [0, 0, 0], {o: [] for o in OLCULER}
    filo = [dict(ariza=0, yolda=0) for _ in range(2)]
    kosullar = [(i, v, kosul(M, t["tur"], t["kim"], v)) for i, t in enumerate(M["taramalar"]) for v in t["degerler"] if v != t["taban"]]
    tarama = {(i, v): {o: [] for o in OLCULER} for i, v, _ in kosullar}
    alternatif = [{o: [] for o in (*OLCULER, "aksayan")} for _ in M["alternatifler"]]
    denetlenen = 0

    for r in range(N):
        D = Dis(M, r)
        ikili = [Ay(M, P, D, taban, True, r < DENETLENEN) for P in M["politikalar"]]
        for j, x in enumerate(ikili):
            gerekli(not x.denetim, "Çizelge kısıt denetiminden geçmedi.")
            denetlenen += gun * (r < DENETLENEN)
            durus = x.durus()
            for o, v in zip(olculer, (x.aksamali, x.aksayan, x.genis, x.ariza, x.maruziyet, x.kapanan, len(x.acik), *durus,
                                      sum(b - a for _, a, b in x.isler))):
                ana[j][o].ekle(v)
            dagilim[j][x.aksamali] = dagilim[j].get(x.aksamali, 0) + 1
            filo[j]["ariza"] += x.ariza > 0
            for d, g in enumerate(x.gunler):
                s = sayim[d]["p"][j]
                s["aksama"] += bool(g["aksayan"])
                s["genis"] += bool(g["aksayan"] or g["kesilen"])
                s["kesilen"] += bool(g["kesilen"])
                for k in g["onarimda"]:
                    s["onarimda"][k] += 1
                for gorev in g["aksayan"]:
                    s["gorev"][gorev] += 1
                    e = g["neden"][gorev]
                    s["neden"][gorev][e] = s["neden"][gorev].get(e, 0) + 1
        a, b = ikili
        for d in range(gun):
            x, y = bool(a.gunler[d]["aksayan"]), bool(b.gunler[d]["aksayan"])
            sayim[d]["yalniz"][0] += x and not y
            sayim[d]["yalniz"][1] += y and not x
        for o in fark:
            fark[o].ekle(getattr(a, o) - getattr(b, o))
        ustun[0 if a.aksamali < b.aksamali else 1 if a.aksamali == b.aksamali else 2] += 1
        for o in OLCULER:
            aylar[o].append((getattr(a, o), getattr(b, o)))
        if r < n2:
            for liste, P in zip(alternatif, M["alternatifler"]):
                x = Ay(M, P, D, taban)
                for o in liste:
                    liste[o].append(getattr(x, o))
            for i, deger, K in kosullar:
                x, y = (Ay(M, P, D, K) for P in M["politikalar"])
                for o in OLCULER:
                    tarama[i, deger][o].append((getattr(x, o), getattr(y, o)))
    return dict(sayim=sayim, ana=ana, fark=fark, dagilim=dagilim, ustun=ustun, filo=filo, aylar=aylar, tarama=tarama,
                alternatif=alternatif, denetlenen=denetlenen, taban=taban)


def ram_ozeti(M, x, filo):
    """R, A ve M çıktıları. Paydalar ayrı: hizmet saati, takvim saati, biten onarım."""
    s = {k: t.s for k, t in x.items()}
    N = M["tekrar"]
    takvim = N * M["gun"] * GUN_DK * len(M["hiz"])
    toplam_ariza = s["ariza"]
    return dict(
        R=dict(ariza=x["ariza"].ozet(), maruziyet_saat=yuvarla(s["maruziyet"] / 60 / N),
               hiz_10000=yuvarla(600_000 * toplam_ariza / s["maruziyet"]) if s["maruziyet"] else None,
               ay_en_az_bir=yuvarla(filo["ariza"] / N)),
        A=dict(kullanilabilirlik=yuvarla(1 - (s["durus_ariza"] + s["durus_bakim"]) / takvim),
               ariza_payi=yuvarla(s["durus_ariza"] / takvim), bakim_payi=yuvarla(s["durus_bakim"] / takvim),
               takvim_saat=M["gun"] * 24 * len(M["hiz"])),
        M=dict(kapanan=yuvarla(s["kapanan"] / N), acik_ay_sonu=yuvarla(s["acik"] / N), is_saat=yuvarla(s["onarim_is"] / 60 / N),
               durus_saat=yuvarla(s["durus_ariza"] / 60 / N)))


def alternatif_ozetleri(M, S):
    """Alternatifler yalnız tarama tekrarlarında ve iki ana düzene karşı ayrı ayrı, aynı tekrar eşlenerek kıyaslanır.

    en_iyi, iki ana düzenden de zamanında çıkışta kesin iyi olanların en az aksayanıdır, yoksa boştur. ayrilmayan, aynı
    koşulu sağlayıp en iyiden farkı asgari günü kesin aşmayan seçeneklerdir.
    """
    n, satirlar = M["tarama_tekrar"], []

    def kiyasla(o, x):
        farklar = [ozetle(ana[j] - v for ana, v in zip(S["aylar"][o][:n], x[o], strict=True)) for j in (0, 1)]
        return dict(ilkten_az=farklar[0], ikinciden_az=farklar[1], kiyas=[KIYAS[tercih(f, M["asgari"])] for f in farklar])

    for P, x in zip(M["alternatifler"], S["alternatif"]):
        satirlar.append(dict(id=P["id"], ad=P["ad"], kisa=P["kisa"], aksamali_gun=ozetle(x["aksamali"]), aksayan_gorev=ozetle(x["aksayan"]),
                             genis_gun=ozetle(x["genis"]), **kiyasla("aksamali", x), genis=kiyasla("genis", x)))
    adaylar = [i for i, s in enumerate(satirlar) if s["kiyas"] == ["az", "az"]]
    if not adaylar:
        return satirlar, dict(tekrar=n, en_iyi=None, ayrilmayan=[])
    gun = [x["aksamali"] for x in S["alternatif"]]
    iyi = min(adaylar, key=lambda i: (sum(gun[i]), i))
    yakin = [i for i in adaylar if i != iyi and tercih(ozetle(a - b for a, b in zip(gun[i], gun[iyi])), M["asgari"]) != "ikinci"]
    return satirlar, dict(tekrar=n, en_iyi=satirlar[iyi]["id"], ayrilmayan=[satirlar[i]["id"] for i in yakin])


def ornek_iz(M, S):
    """Aksamalı gün sayıları iki ortalamaya en yakın tekrar. Eşitlikte küçük sıra numarası."""
    n, aylar, (ta, tb) = M["tekrar"], S["aylar"]["aksamali"], (x["aksamali"].s for x in S["ana"])
    r = min(range(n), key=lambda i: (abs(n * aylar[i][0] - ta) + abs(n * aylar[i][1] - tb), i))
    D = Dis(M, r)
    ikili = [Ay(M, P, D, S["taban"], True, True) for P in M["politikalar"]]
    gunler = []
    for d in range(M["gun"]):
        p = []
        for x in ikili:
            g = x.gunler[d]
            p.append(dict(gorev=[[*satir, g["neden"].get(satir[0])] for satir in g["gorev"]], plansiz=g["plansiz"], ariza=g["ariza"],
                          onarimda=g["onarimda"], donen=g["donen"], bakimda=g["bakimda"],
                          onarim=[[k, a - GUN_DK * d, b - GUN_DK * d] for k, a, b in x.isler if GUN_DK * d <= a < GUN_DK * (d + 1)]))
        gunler.append(dict(no=d + 1, olay=[o["ad"] for o in D.olay[d]], p=p))
    return dict(tekrar=r + 1, aksamali=list(aylar[r]), gunler=gunler)


def deney(veri):
    """Girdi doğrulaması, bütün tekrarlar ve ekranla aynı kaydın tek kaynağı."""
    M = model(veri)
    S = kos(M)
    N, gorev_sayisi = M["tekrar"], len(M["temel"]["gorevler"])
    gunler = [gun_ozeti(M, d, S["sayim"], N) for d in range(M["gun"])]
    politikalar = []
    for P, x, dag, filo in zip(M["politikalar"], S["ana"], S["dagilim"], S["filo"]):
        politikalar.append(dict(
            id=P["id"], ad=P["ad"], kisa=P["kisa"], degisiklik=P["degisiklik"],
            aksamali_gun=x["aksamali"].ozet(), aksayan_gorev=x["aksayan"].ozet(), genis_gun=x["genis"].ozet(),
            zamaninda=yuvarla(1 - x["aksayan"].s / (N * M["gun"] * gorev_sayisi)),
            dagilim=[[k, dag[k]] for k in sorted(dag)], ram=ram_ozeti(M, x, filo)))
    for j, p in enumerate(politikalar):
        sirali = sorted(gunler, key=lambda g: (-g["p"][j]["aksama"], -sum(g["p"][j]["gorev"].values()), g["no"]))
        p["kritik"] = [g["no"] for g in sirali[:5]]
    fark = {ad: t.ozet() for ad, t in zip(("aksamali_gun", "aksayan_gorev", "genis_gun"), S["fark"].values())}

    def hucre(olculer):
        ozet = {}
        for o, ciftler in olculer.items():
            f = ozetle(a - b for a, b in ciftler)
            ozet[o] = dict(p=[ozetle(x[j] for x in ciftler) for j in (0, 1)], fark=f, tercih=tercih(f, M["asgari"]))
        return dict(**ozet["aksamali"], genis=ozet["genis"])

    taban, taramalar = hucre({o: v[:M["tarama_tekrar"]] for o, v in S["aylar"].items()}), []
    for i, t in enumerate(M["taramalar"]):
        satirlar = [dict(deger=v, **(taban if v == t["taban"] else hucre(S["tarama"][i, v]))) for v in t["degerler"]]
        taramalar.append(dict(tur=t["tur"], ad=t["ad"], kim=t["kim"], taban=t["taban"], satirlar=satirlar,
                              degisen=[s["deger"] for s in satirlar if s["tercih"] != taban["tercih"]],
                              genis_degisen=[s["deger"] for s in satirlar if s["genis"]["tercih"] != taban["genis"]["tercih"]]))
    alternatifler, secenek = alternatif_ozetleri(M, S)
    zamaninda, genis = (tercih(fark[a], M["asgari"]) for a in ("aksamali_gun", "genis_gun"))
    return dict(
        politikalar=politikalar, gunler=gunler,
        fark=dict(**fark, tekrar=dict(ilk_az=S["ustun"][0], esit=S["ustun"][1], ikinci_az=S["ustun"][2])),
        karar=dict(olcu="aksamali_gun", asgari_gun=M["asgari"], tercih=zamaninda, genis_tercih=genis, birlikte=birlikte(zamaninda, genis),
                   saha_karari=None),
        alternatifler=alternatifler, secenek=secenek, tarama_tabani=taban, taramalar=taramalar, kesit=M["kesit"], iz=ornek_iz(M, S),
        emniyet=dict(durum="bekliyor", karar=None, gereken=[
            "Tehlike kaydı ve her tehlike için kabul edilebilir risk ölçütü",
            "Bakım ve arıza kayıtlarının yetkili kesiti ve kaynak doğrulaması",
            "Teknik limitlerin geçerli mevzuat ve imalatçı belgesindeki maddeleri",
            "Bağımsız emniyet uzmanının ve yetkili makamın değerlendirmesi"]),
        denetim=dict(gun=S["denetlenen"], ihlal=0), kurallar=list(KURALLAR))

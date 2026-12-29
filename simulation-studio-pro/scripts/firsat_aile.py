"""Sektörden bağımsız fırsat aileleri. Her aile önce ölçer, koşulları geçerse aynı veriyi küçük bir deneyde yeniden oynatır.

Karar sabit karttan değil KOSUL eşikleriyle karşılaştırılan ölçümden çıkar. Koşul tutmazsa deney önerilmez, ölçülen neden yazılır.
Durumlar: denendi (taban veriden geldi), kosullu (bilinmeyen bir varsayım gerekir), hazirlik (alan eksik), cekimser (veri desteklemiyor).
"""
from dataclasses import dataclass, field
from datetime import datetime
from itertools import permutations
from math import ceil, fsum
import re
from statistics import median

import firsat_deney as d
from profil import DUZEY, GUN, SAYISAL, kaba, sure_yaz, tr, yuzde, yuzdelik
from reader import check
from tablo import sade

SIFIR, EN_AZ = datetime(2000, 1, 1), 8
KOSUL = {  # kod: (ölçü, yön, eşik, biçim)
    "ornek": ("kullanılabilir kayıt", ">=", 20, "adet"),
    "sira": ("zaman sırası tutan kayıt payı", ">=", .95, "pay"),
    "tam": ("gereken anları dolu kayıt payı", ">=", .90, "pay"),
    "bekleyen": ("bekleyen iş payı", ">=", .10, "pay"),
    "taban": ("taban modelin gözlenen toplam beklemeden sapması", "<=", .15, "pay"),
    "eszaman": ("aynı anda en çok açık iş", ">=", 2, "adet"),
    "zirve_sure": ("zirvenin açık süre içindeki payı", "<=", .20, "pay"),
    "olay": ("kapanmış olay", ">=", 10, "adet"),
    "yayilim": ("en uzun %10'un eşiği / ortanca süre", ">=", 1.3, "kat"),
    "geciken": ("söz verilen günü aşan kayıt payı", ">=", .05, "pay"),
    "denklem": ("stok denklemini sağlayan ardışık kayıt payı", ">=", .95, "pay"),
    "giris": ("stok girişi olan gün", ">=", 2, "adet"),
    "stok_sorun": ("stoksuz gün payı ile hiç inilmeyen stok payının büyüğü", ">=", .03, "pay"),
    "donem": ("yükü bilinen dönem", ">=", 14, "adet"),
    "eksik": ("açık günler içinde kayıtsız gün payı", "<=", .20, "pay"),
    "oynak": ("zirve dönem / ortalama dönem", ">=", 1.3, "kat"),
    "siklik": ("kaydı bulunan kalem-gün payı", ">=", .60, "pay"),
    "etki": ("ilk deneyin azalttığı sorun payı", ">=", .10, "pay"),
    "atil": ("hiç inilmeyen stokun ortalama stoktaki payı", ">=", .10, "pay"),
}
AILE = dict(akis="Bekleme ve kapasite", eszaman="Aynı anda açık iş", ariza="Kapalı birim ve yedek", teslim="Teslim süresi", stok="Stok ve ikmal", talep="Değişken yük ve kapasite", iliski="Birlikte değişen sütunlar")
# Etki yüzdesinin neyi ölçtüğü. Aileler arasında aynı şeyi ölçmediği için birbiriyle kıyaslanmaz.
OLCUT = dict(akis="toplam bekleme azalması", eszaman="zirve kapasiteden eksilen pay", ariza="karşılanmayan birim-süre azalması", teslim="geciken kayıt azalması", stok="stoksuz gün azalması", talep="birikimli dönem azalması")
HEDEF = dict(akis="toplam beklemeyi kısaltmak", eszaman="aynı işi bir eksik kaynakla yapmak", ariza="kapalı birimlerin boşluğunu azaltmak", teslim="geciken kaydı azaltmak", stok="stoksuz günü azaltmak", talep="biriken yükü azaltmak")


@dataclass
class Baglam:
    """Kullanıcının seçtiği varsayımlar ve yasaklar. sayac: yapılan yeniden oynatma sayısı. karar: sütun yeri -> (haric veya gercek, hücre sayısı)."""
    var: dict = field(default_factory=dict)
    kaynak_yasak: bool = False
    stok_yasak: bool = False
    kullanilan: set = field(default_factory=set)
    sayac: int = 0
    karar: dict = field(default_factory=dict)

    def al(self, ad):
        if ad in self.var:
            self.kullanilan.add(ad)
        return self.var.get(ad)

    def artis(self, ad, taban):
        """Kullanıcının denediği kapasite veya yedek. Amaçtaki ekleme yasağını aşan değer reddedilir."""
        v = self.al(ad)
        check(not self.kaynak_yasak or v is None or v <= taban, "VARSAYIM · Amacınız kaynak eklemeyi yasaklıyor, bu değer bugünkü kapasiteyi artırıyor.")
        return v


def kapi(kod, deger):
    _, yon, esik, _ = KOSUL[kod]
    return dict(kod=kod, deger=round(deger, 4), esik=esik, gecti=deger >= esik - 1e-9 if yon == ">=" else deger <= esik + 1e-9)


def bicim(kod, v):
    b = KOSUL[kod][3]
    return yuzde(v) if b == "pay" else f"{tr(v, 2)} kat" if b == "kat" else tr(v, 0)


def kapi_yaz(k):
    ad, yon, _, _ = KOSUL[k["kod"]]
    return f"{ad} {bicim(k['kod'], k['deger'])} (gereken {'en az' if yon == '>=' else 'en çok'} {bicim(k['kod'], k['esik'])})"


def olcu(ad, deger, birim=None, payda=None):
    return dict(ad=ad, deger=round(deger, 3) if isinstance(deger, float) else deger, birim=birim, payda=payda)


def yaz(aile, p, durum, soru, kolonlar, neden, kosullar=(), **ek):
    return dict(aile=aile, baslik=AILE[aile], tablo=p.ad, durum=durum, soru=soru, neden=neden, kaynak=[f"{p.ad} · “{k.ad}”" for k in kolonlar], kosullar=list(kosullar),
                sutunlar=[k.adres for k in kolonlar], olcu_sutunlari=[k.adres for k in kolonlar if k.tur in SAYISAL], **ek)


def dk(v):
    return (v - SIFIR).total_seconds() / 60


def degisim(once, sonra):
    if not once:
        return "değişmedi" if not sonra else "sıfırdan doğdu"
    x = (sonra - once) / once
    return "değişmedi" if abs(x) < .005 else f"{'−' if x < 0 else '+'}%{tr(abs(x) * 100, 0)}"


def ciftle(p, *kolonlar):
    """Bütün sütunları dolu satırlar: [(satır, değerler...)]."""
    return [(i, *v) for i, v in enumerate(zip(*(k.deger for k in kolonlar))) if all(x is not None for x in v)]


def sira_payi(p, a, b):
    s = ciftle(p, a, b)
    return (sum(x <= y for _, x, y in s) / len(s), sum(x < y for _, x, y in s) / len(s)) if s else (0, 0)


def secenekler(deneme):
    """Gerçekten azaltan ilk iki müdahale, en etkilisi önce. Eşitlikte yazıldığı sıra kalır. Stres ve aralık satırı öneri olamaz."""
    s = sorted((x for x in deneme if x["tur"] == "mudahale" and x["azalma"] > 0), key=lambda x: -x["azalma"])
    return (*s, None, None)[:2]


def disarida(p, ham, kalan, neden="bir anı eksik (tamamlanmamış olabilir)"):
    """Hesaba girmeyen kayıt sessiz kalmaz, sayısıyla yazılır."""
    return ([f"{p.n} kaydın {p.n - ham} tanesinde {neden}, hesap dışında."] if p.n > ham else []) + ([f"{ham - kalan} kayıtta zaman sırası tutmuyor, hesap dışında."] if ham > kalan else [])


def kaynak_bul(p, sira, araliklar):
    """Aynı anda iki işe bakmadığı ölçülen sütun ve grupları. Başlık yalnız öne alır, ölçü karar verir."""
    genel, adaylar = d.zirve(araliklar), []
    for k in p.al("kategori", "kimlik"):
        grup = {}
        for i, a in zip(sira, araliklar):
            if k.deger[i] is not None:
                grup.setdefault(k.deger[i], []).append(a)
        dolu = sum(map(len, grup.values()))
        if genel < 2 or len(grup) < 2 or dolu < .95 * len(araliklar) or dolu < 5 * len(grup):
            continue
        cakisan = 0
        for g in grup.values():
            son = float("-inf")
            for a, z in sorted(g):
                cakisan, son = cakisan + (a < son - 1e-6), max(son, z)
        if cakisan <= .02 * dolu:
            adaylar.append(("kaynak" not in k.ipucu, len(grup), k.ad, k, grup))
    return min(adaylar, key=lambda x: x[:3])[3:] if adaylar else (None, None)


DAYANAK = dict(baslik="Rolleri başlıklar veya sizin seçiminiz söylüyor, zaman sırası değerlerde doğrulandı.", sira="Başlıklar rol söylemiyor. Roller yalnız değerlerin zaman sırasından çıkarıldı.")
ROL_SORU = lambda p, k, anlam, kod: (2, f"“{k.ad}” sütunu {anlam} olarak doğru mu anlaşıldı?", f"doğruysa --rol {p.ad}:{k.yer}={kod}, değilse aynı biçimde doğru rolü yazın")


def akis(p, gel, bas, bit, dayanak, b):
    """Geliş, başlama, bitiş: gözlenen bekleme, taban modelin bunu yeniden üretip üretmediği ve müdahaleler."""
    soru = "Aynı işler gelirken bekleme hangi küçük değişiklikle en çok kısalır?"
    ham = [(dk(x), dk(y), dk(z), i) for i, x, y, z in ciftle(p, gel, bas, bit)]
    isler = sorted(x for x in ham if x[0] <= x[1] <= x[2])
    kosul, kolon = [kapi("sira", len(isler) / max(1, len(ham))), kapi("ornek", len(isler))], [gel, bas, bit]
    if not kosul[0]["gecti"] or len(isler) < EN_AZ:
        return [yaz("akis", p, "hazirlik", soru, kolon, "Bekleme hesabı açılmadı.", kosul, eksik=["Her iş için geliş ≤ başlama ≤ bitiş sırası tutan en az 20 kayıt"])]
    n, obs = len(isler), [y - x for x, y, *_ in isler]
    toplam, hizmet = sum(obs), [(y, z) for _, y, z, _ in isler]
    kosul += [kapi("tam", len(ham) / p.n), kapi("bekleyen", sum(w > 0 for w in obs) / n)]
    olcum = [olcu("bekleyen iş", sum(w > 0 for w in obs), "iş", n), olcu("toplam bekleme", toplam, "dk", n), olcu("en uzun %10'un bekleme eşiği", yuzdelik(obs, 90), "dk", n),
             olcu("ortanca işlem süresi", median(z - y for y, z in hizmet), "dk", n)]
    if not kosul[-1]["gecti"]:
        return [yaz("akis", p, "cekimser", soru, kolon, f"{n} işin yalnız {yuzde(sum(w > 0 for w in obs), n)} kadarı beklemiş. Bekleme deneyi bilgi vermez.", kosul, olcumler=olcum)]
    kaynak, grup = kaynak_bul(p, [i for *_, i in isler], hizmet)
    kaynak_no = {id(a): g for g, v in (grup or {}).items() for a in v}
    gunluk = sum(x // GUN != z // GUN for x, _, z, _ in isler) <= .02 * n
    kume = {}
    for (x, y, z, i), a in zip(isler, hizmet):
        kume.setdefault(x // GUN if gunluk else 0, []).append((x, z - y, y, a))
    gruplar = []
    for g in kume.values():
        kap = len({kaynak.deger[i] for *_, i in isler if kaynak.deger[i] is not None}) if kaynak and not gunluk else len({kaynak_no.get(id(a)) for *_, a in g} - {None}) if kaynak else d.zirve([a for *_, a in g])
        gruplar.append(([(x, s) for x, s, *_ in g], max(1, kap), min(y for _, _, y, _ in g) if gunluk else None, [(x, y) for x, _, y, _ in g], [a for *_, a in g]))

    def oynat(ek=0, carpan=1.0, kural="sira", yayik=False, mutlak=None):
        b.sayac += 1
        cikti = []
        for isl, kap, acilis, *_ in gruplar:
            x = [(a, s * carpan) for a, s in isl]
            cikti += d.kuyruk(d.yay(x) if yayik else x, max(1, mutlak or kap + ek), acilis, kural)
        return cikti
    taban = oynat()
    sapma = abs(sum(taban) - toplam) / toplam
    doluyken = sum(d.dolu_pay(w, a, kap) * sum(y - x for x, y in w) for _, kap, _, w, a in gruplar) / toplam
    kosul.append(kapi("taban", sapma))
    kaplar = sorted({kap for _, kap, *_ in gruplar})
    kap_yazi = str(kaplar[0]) if len(kaplar) == 1 else f"güne göre {kaplar[0]}–{kaplar[-1]}"
    olcum += [olcu("bütün kapasite doluyken geçen bekleme payı", doluyken, "pay", "toplam bekleme"), olcu("gözlenen eşzamanlı kapasite", kap_yazi, "iş", "“" + kaynak.ad + "” sütununda çalışan kaynak" if kaynak else "aynı anda en çok işlenen iş"),
              olcu("taban modelin toplam beklemesi", sum(taban), "dk", n)]
    if kaynak:
        kolon = [*kolon, kaynak]
    if not kosul[-1]["gecti"]:
        return [yaz("akis", p, "hazirlik", soru, kolon, f"{sure_yaz(toplam)} bekleme var ama kapasite tek başına açıklamıyor: önce gelen önce kuralı {sure_yaz(sum(taban))} üretiyor, beklemenin {yuzde(doluyken)} kadarı bütün kapasite doluyken geçmiş. Ek kapasite denemesi bu veriyle güvenilmez.",
                    kosul, olcumler=olcum, eksik=["Mola, vardiya, öncelik veya çağırma kuralı (işin neden hemen başlamadığını gösteren alan)"])]

    def satir(ad, w, tur="mudahale", ek=""):
        t = sum(w)
        return dict(ad=ad, tur=tur, deger=round(t, 1), birim="dk toplam bekleme", azalma=round(1 - t / sum(taban), 4),
                    metin=f"toplam bekleme {sure_yaz(sum(taban))} → {sure_yaz(t, sum(taban))} ({degisim(sum(taban), t)}), bekleyen {sum(x > 1e-6 for x in taban)} → {sum(x > 1e-6 for x in w)} iş{ek}")
    kisa = oynat(kural="kisa")
    deneme = [] if b.kaynak_yasak else [satir("Eşzamanlı kapasite +1", oynat(ek=1))]
    deneme += [satir("İşlem süresi −%10", oynat(carpan=.9)), satir("Kısa işi önce al", kisa, ek=f", {sum(k > t + 1e-6 for k, t in zip(kisa, taban))} iş daha çok bekler")]
    if gunluk:
        deneme.append(satir("Gelişleri gün içine eşit yay", oynat(yayik=True)))
    deneme.sort(key=lambda x: (x["deger"], x["ad"]))
    stres = [satir("Eşzamanlı kapasite −1", oynat(ek=-1), "stres")] if kaplar[-1] > 1 else []
    stres.append(satir("İşlem süresi +%10", oynat(carpan=1.1), "stres"))
    siz = dict(kapasite=b.artis("kapasite", kaplar[-1]), sure=b.al("sure"))
    if any(v is not None for v in siz.values()):
        ad = ", ".join([f"kapasite {siz['kapasite']}"] * (siz["kapasite"] is not None) + [f"işlem süresi {siz['sure'] or 0:+d}%"] * (siz["sure"] is not None))
        deneme.append(satir("Sizin denemeniz: " + ad, oynat(carpan=1 + (siz["sure"] or 0) / 100, mutlak=siz["kapasite"]), "sizin"))
    ilk, ikinci = secenekler(deneme)
    if not ilk:
        return [yaz("akis", p, "cekimser", soru, kolon, "Denenen değişikliklerin hiçbiri toplam beklemeyi azaltmadı.", kosul, olcumler=olcum)]
    degistiren = [f"Bekleyen iş payı {yuzde(.10)} altına inerse öneri kalkar, şu an {yuzde(sum(w > 0 for w in obs), n)}."]
    if not b.kaynak_yasak:
        hedef = next(x["deger"] for x in deneme if x["ad"] == "Eşzamanlı kapasite +1")
        esit = next((s for s in range(5, 65, 5) if sum(oynat(carpan=1 - s / 100)) <= hedef + 1e-6), None)
        degistiren.insert(0, f"İşlem süresi en az %{esit} kısalabiliyorsa ek kapasite kadar bekleme azalır." if esit else "İşlem süresini %60 kısaltmak bile bir ek kapasite kadar beklemeyi azaltmıyor.")
    return [yaz("akis", p, "denendi", soru, kolon, f"{n} işin {yuzde(sum(w > 0 for w in obs), n)} kadarı beklemiş, toplam {sure_yaz(toplam)}. Basit kapasite modeli bu toplamı {yuzde(sapma)} sapmayla yeniden üretti.",
                kosul, olcumler=olcum, duzey=3 if dayanak == "baslik" else 2, dayanak=DAYANAK[dayanak], etki=ilk["azalma"], n=n, kazanc=(sum(taban) - ilk["deger"], ilk["birim"]),
                deney=dict(taban=f"Gözlenen gelişler ve işlem süreleri, eşzamanlı kapasite {kap_yazi}, önce gelen önce. Toplam bekleme {sure_yaz(sum(taban))}.", ilk=ilk["ad"], ikinci=ikinci and ikinci["ad"], satirlar=deneme + stres),
                degistirilebilir=["eşzamanlı kapasite", "işlem süresi", "iş sırası", "gelişlerin gün içindeki dağılımı"][b.kaynak_yasak:], sabit=["gelen işler ve sayısı", "gözlenen günlük başlama saati"] if gunluk else ["gelen işler ve sayısı"],
                olcu="toplam bekleme, bekleyen iş, daha çok bekleyen iş", varsayimlar=["Her iş tek kaynak tutar ve bölünmez.", "Kapasite aynı gün içinde sabittir." if gunluk else "Kapasite dönem boyunca sabittir.", "Bir iş her kaynakta aynı sürer."],
                guvenme=[*disarida(p, len(ham), n), "Vazgeçen veya kayda girmeyen iş görünmez.", "Maliyet veride yok, sıralama yatırım önerisi değildir.", "Yoğun saatte süre uzuyorsa azalma abartılıdır."], degistiren=degistiren,
                sor=None if dayanak == "baslik" else ROL_SORU(p, bas, "işin fiilen başladığı an", "basla"), dene="kapasite=N veya sure=-15")]


def gelis_sure(p, gel, sure, dayanak, b):
    """Geliş ve işlem süresi var, başlama yok: kapasite bilinmediği için koşullu."""
    soru = "Bu iş yükü aynı anda kaç işlik kapasite ister?"
    s = sorted((dk(x), y) for _, x, y in ciftle(p, gel, sure) if y > 0)
    kosul = [kapi("ornek", len(s))]
    if len(s) < EN_AZ or gel.cozunurluk == "gün":
        return [yaz("akis", p, "hazirlik", soru, [gel, sure], "Geliş saati gün çözünürlüğünde veya kayıt az.", kosul, eksik=["Gelişin saati ve dakikası", "İşin fiilen başladığı an"])]
    gun = {}
    for x, _ in s:
        g = gun.setdefault(x // GUN, [x, x])
        g[1] = x
    yuk = sum(y for _, y in s) / max(1, sum(max(z - a, 60) for a, z in gun.values()))
    taban_k = b.al("kapasite") or max(1, min(ceil(yuk), len(s)))  # İş sayısından fazla kapasite hiçbir şeyi değiştirmez.
    b.sayac += 3
    w = {k: d.kuyruk(s, k) for k in (taban_k, taban_k + 1)}
    kisalan = d.kuyruk([(x, y * .9) for x, y in s], taban_k)
    if not sum(w[taban_k]):
        return [yaz("akis", p, "cekimser", soru, [gel, sure], f"Kapasite {taban_k} iken bile bekleme oluşmuyor.", kosul)]
    satir = lambda ad, v: dict(ad=ad, tur="mudahale", deger=round(sum(v), 1), birim="dk toplam bekleme", azalma=round(1 - sum(v) / sum(w[taban_k]), 4), metin=f"toplam bekleme {sure_yaz(sum(w[taban_k]))} → {sure_yaz(sum(v), sum(w[taban_k]))} ({degisim(sum(w[taban_k]), sum(v))})")
    deneme = sorted(([] if b.kaynak_yasak else [satir(f"Kapasite {taban_k} yerine {taban_k + 1}", w[taban_k + 1])]) + [satir("İşlem süresi −%10", kisalan)], key=lambda x: x["deger"])
    kosul.append(kapi("tam", len(s) / p.n))
    return [yaz("akis", p, "kosullu", soru, [gel, sure], f"Gelişler ve işlem süreleri yaklaşık {tr(yuk)} işlik sürekli yük oluşturuyor. Gerçek kapasite ve gözlenen bekleme veride yok.", kosul, duzey=1, etki=deneme[0]["azalma"], n=len(s),
                olcumler=[olcu("ortalama yük", yuk, "eşzamanlı iş", "ilk ve son geliş arası"), olcu("iş", len(s), "kayıt", p.n)], dayanak="Kapasite varsayımdır. " + DAYANAK[dayanak],
                deney=dict(taban=f"Kapasite {taban_k} varsayımı, önce gelen önce.", ilk=deneme[0]["ad"], ikinci=deneme[1]["ad"] if len(deneme) > 1 else None, satirlar=deneme), degistirilebilir=["kapasite", "işlem süresi"][b.kaynak_yasak:], sabit=["gelişler"], olcu="toplam bekleme",
                varsayimlar=[f"Kapasite {taban_k}. Aralık: {max(1, taban_k - 1)}–{taban_k + 2}.", "Kaynak bütün saatlerde hazırdır."], guvenme=[*disarida(p, len(s), len(s), "geliş anı veya süre eksik ya da sıfır"), "Taban gözlenen beklemeyle sınanmadı."], degistiren=[f"Gerçek kapasite {taban_k + 1} veya üstüyse sorun büyük ölçüde kalkar."],
                sor=(3, "Aynı anda kaç iş yapılabiliyor?", "--varsayim kapasite=N"), dene="kapasite=N", eksik=["İşin fiilen başladığı an"])]


def birlesik(araliklar):
    """Çakışan aralıkları birleştirir. Aynı birimin iki açık kaydı iki birim sayılmaz."""
    cikti = []
    for a, z in sorted(araliklar):
        if cikti and a <= cikti[-1][1]:
            cikti[-1][1] = max(cikti[-1][1], z)
        else:
            cikti.append([a, z])
    return [tuple(x) for x in cikti]


def araliklar(p, bas, bit):
    """Zaman sırasında (satır, başlangıç, bitiş), iki anı dolu kayıt sayısı, gün düzeyinde mi. İki uçtan biri yalnız günse ikisi de güne indirilir, bitiş günü dolu sayılır. Saat uydurulmaz."""
    gunluk = "gün" in (bas.cozunurluk, bit.cozunurluk)
    an = lambda v: dk(v) // GUN * GUN if gunluk else dk(v)
    ham = [(i, an(x), an(y) + GUN * gunluk if isinstance(y, datetime) else an(x) + y) for i, x, y in ciftle(p, bas, bit)]
    return sorted((x for x in ham if x[2] > x[1]), key=lambda x: x[1:]), len(ham), gunluk


GUNLUK_NOT = "Saat bilinmiyor. Başlangıç ve bitiş günü tam gün dolu, aynı güne düşenler aynı anda sayıldı."


def eszaman(p, bas, bit, dayanak, b, not_=None):
    """Başlangıcı belli işler: zirve kapasite gerçekten gerekli mi, bir kaynak eksilirse ne olur."""
    soru = "Aynı işler bir eksik kaynakla, saatleri biraz kaydırılarak yetişir mi?"
    s, ham, gunluk = araliklar(p, bas, bit)
    kosul = [kapi("sira", len(s) / max(1, ham)), kapi("ornek", len(s))]
    if not kosul[0]["gecti"] or len(s) < EN_AZ:
        return [yaz("eszaman", p, "hazirlik", soru, [bas, bit], "Aynı anda açık iş hesabı açılmadı.", kosul, eksik=["Başlangıç ≤ bitiş sırası tutan en az 20 kayıt"])]
    ar = [(a, z) for _, a, z in s]
    m, acik = d.zirve(ar), d.en_az(ar, 1)
    pay = d.en_az(ar, m) / acik
    kosul += [kapi("eszaman", m), kapi("zirve_sure", pay)]
    kaynak, grup = kaynak_bul(p, [i for i, *_ in s], ar)
    olcum = [olcu("aynı anda en çok açık iş", m, "iş", len(s)), olcu("zirvenin süresi", d.en_az(ar, m), "dk", f"açık iş bulunan {sure_yaz(acik)}"), olcu("ortalama açık iş", sum(z - a for a, z in ar) / acik, "iş", "açık süre")]
    kolon = [bas, bit] + ([kaynak] if kaynak else [])
    if kaynak:
        yuk = sorted(sum(z - a for a, z in g) for g in grup.values())
        olcum.append(olcu(f"en yüklü “{kaynak.ad}” / ortalama", yuk[-1] * len(yuk) / sum(yuk), "kat", f"{len(yuk)} kaynak"))
    if not all(k["gecti"] for k in kosul[2:]):
        return [yaz("eszaman", p, "cekimser", soru, kolon, "İşler üst üste binmiyor." if m < 2 else f"Zirve kapasite açık sürenin {yuzde(pay)} kadarında kullanılıyor, kısa bir tepe değil.", kosul, olcumler=olcum)]
    deneme = []
    for k in range(m - 1, max(0, m - 4, ceil(sum(z - a for a, z in ar) / acik) - 1), -1):
        b.sayac += 1
        w = [x for x in d.kuyruk([(a, z - a) for a, z in ar], k) if x > 1e-6]
        deneme.append(dict(ad=f"Kapasite {m} yerine {k}, işleri kaydır", tur="mudahale", deger=round(sum(w), 1), birim="dk toplam kaydırma", azalma=round((m - k) / m, 4), en_uzun=max(w, default=0),
                           metin=f"{len(w)}/{len(s)} iş kayar, %90'ı en çok {sure_yaz(yuzdelik(w, 90) if w else 0)}, en uzunu {sure_yaz(max(w, default=0))}"))
    if not deneme:
        return [yaz("eszaman", p, "cekimser", soru, kolon, "Ortalama yük zirveye çok yakın, bir eksik kaynak denemesi anlamsız.", kosul, olcumler=olcum)]
    b.sayac += 2
    kayip, uzun = d.karsilanmayan(ar, m - 1), d.zirve([(a, a + 1.2 * (z - a)) for a, z in ar])
    stres = [dict(ad="Bir kaynak eksik, saat kaydırılamıyor", tur="stres", deger=kayip, birim="karşılanmayan iş", metin=f"{kayip}/{len(s)} iş başladığı an boş kaynak bulamaz"),
             dict(ad="Süreler +%20", tur="stres", deger=uzun, birim="iş", metin=f"zirve {m} → {uzun}")]
    kosul.append(kapi("tam", ham / p.n))
    if siz := b.artis("kapasite", m):
        w = [x for x in d.kuyruk([(a, z - a) for a, z in ar], siz) if x > 1e-6]
        deneme.append(dict(ad=f"Sizin denemeniz: kapasite {siz}", tur="sizin", deger=round(sum(w), 1), birim="dk toplam kaydırma", metin=f"{len(w)}/{len(s)} iş kayar, en uzunu {sure_yaz(max(w, default=0))}"))
    ilk = deneme[0]
    return [yaz("eszaman", p, "kosullu" if gunluk else "denendi", soru, kolon, f"Aynı anda {m} iş yalnız açık sürenin {yuzde(pay)} kadarında var. Geri kalan sürede bir kaynak boşta.", kosul, olcumler=olcum, duzey=1 if gunluk else 2, dayanak=DAYANAK[dayanak], etki=ilk["azalma"], n=len(s),
                deney=dict(taban=f"Gözlenen başlangıç ve süreler, zirve kapasite {m}, kaydırma yok.", ilk=ilk["ad"], ikinci=deneme[1]["ad"] if len(deneme) > 1 and deneme[1]["tur"] == "mudahale" else None, satirlar=deneme + stres),
                degistirilebilir=["kapasite", "işin başlama saati"], sabit=["işlerin süresi ve sayısı"], olcu="kayan iş, en uzun kaydırma, karşılanmayan iş", varsayimlar=["Her iş her kaynakta yapılabilir.", "İş yalnız ileri kaydırılır."] + ([not_] if not_ else []) + [GUNLUK_NOT] * gunluk,
                guvenme=[*disarida(p, ham, len(s)), "Uygunluk veya yetki kuralı veride yok.", "Kayıtlı başlangıç zaten gecikmiş olabilir."], degistiren=[f"En çok {sure_yaz(ilk['en_uzun'])} kaydırma kabul edilemiyorsa {m} kaynak gerekir."],
                sor=None if dayanak == "baslik" else ROL_SORU(p, bas, "başlangıç anı", "basla"), dene="kapasite=N", eksik=["İşin istendiği an (bekleme ancak onunla ölçülür)"])]


def ariza(p, bas, bit, dayanak, b):
    """Kapalı kalma aralıkları: yedek mi, kısa onarım mı. Arıza hızı üretmez."""
    soru = "Kapalı birimlerin boşluğunu bir yedek mi, daha kısa onarım mı daha çok kapatır?"
    s, ham, gunluk = araliklar(p, bas, bit)
    # Birim yalnız başlığı makine, cihaz, pompa gibi bir varlık söyleyen veya sizin seçtiğiniz sütundur. Arıza tipi gibi bir sınıf birim yerine konmaz.
    birim = min((k for k in p.al("kategori", "kimlik") if k.dolu >= .95 * p.n and "kaynak" in k.ipucu), key=lambda k: (not k.secildi, -k.farkli, k.ad), default=None)
    kosul = [kapi("sira", len(s) / max(1, ham)), kapi("olay", len(s))]
    hiz = yaz("ariza", p, "cekimser", "Arıza hızı veya sonraki arıza olasılığı nedir?", [bas], "Hız verilmedi. Olay listesi yalnız arızalananları gösterir, ne kadar çalışıldığı yok.", eksik=["Her birimin aynı dönemdeki çalışma saati veya sayacı, arızalanmayanlar dahil"])
    if not all(k["gecti"] for k in kosul):
        return [yaz("ariza", p, "hazirlik", soru, [bas, bit], "Kapalı kalma deneyi açılmadı.", kosul, eksik=["Kapanışı ve açılışı belli en az 10 olay"]), hiz]
    if gunluk and bit.tur == "sure":  # Saat 00:00 sayılırsa aynı günün arızaları hiç olmadığı hâlde çakışır.
        toplam = sum(z - a for _, a, z in s)
        return [yaz("ariza", p, "hazirlik", soru, [bas, bit], f"{len(s)} olayda toplam {sure_yaz(toplam)} kapalı kalınmış. Arızanın yalnız günü yazılı, aynı günkü arızaların aynı anda olup olmadığı bilinmiyor. Yedek denemesi açılmadı.",
                    kosul, olcumler=[olcu("toplam kapalı kalma", toplam, "dk", f"{len(s)} olay"), olcu("ortanca kapalı kalma", median(z - a for _, a, z in s), "dk", len(s))], eksik=["Arızanın başladığı saat"]), hiz]
    kosul.append(kapi("tam", ham / p.n))
    grup = {}
    for i, a, z in s:
        grup.setdefault(birim.deger[i] if birim else i, []).append((a, z))
    kapali = lambda carpan=1.0: [x for g in grup.values() for x in birlesik([(a, a + carpan * (z - a)) for a, z in g])]
    b.sayac += 4
    taban, m = d.ustunde(kapali(), 0), d.zirve(kapali())
    olaylar = sorted(map(len, grup.values()))
    satir = lambda ad, v, tur="mudahale": dict(ad=ad, tur=tur, deger=round(v, 1), birim="birim-dakika", azalma=round(1 - v / taban, 4), metin=f"karşılanmayan {sure_yaz(taban)} → {sure_yaz(v, taban)} birim-süre ({degisim(taban, v)})")
    bir = satir("Hazır yedek +1", d.ustunde(kapali(), 1))
    kisa = satir("Kapalı kalma süresi −%25", d.ustunde(kapali(.75), 0))
    deneme = sorted(([] if b.kaynak_yasak else [bir]) + [kisa], key=lambda x: (x["deger"], x["ad"]))
    if (siz := b.artis("yedek", 0)) is not None:
        deneme.append(satir(f"Sizin denemeniz: {siz} yedek", d.ustunde(kapali(), siz), "sizin"))
    if (siz := b.al("sure")) is not None:
        deneme.append(satir(f"Sizin denemeniz: süre {siz:+d}%", d.ustunde(kapali(1 + siz / 100), 0), "sizin"))
    esit = next((x for x in range(5, 100, 5) if d.ustunde(kapali(1 - x / 100), 0) <= bir["deger"] + 1e-6), None)
    diger = ([] if b.kaynak_yasak else [satir("Hazır yedek +2", d.ustunde(kapali(), 2), "aralik")]) + [satir("Kapalı kalma süresi +%25", d.ustunde(kapali(1.25), 0), "stres")]
    ilk, ikinci = secenekler(deneme)
    ic_ice = 1 - taban / sum(z - a for _, a, z in s)  # Aynı birimin üst üste binen kayıtları.
    belirsiz = ["Birim sütunu bilinmiyor. Aynı birimin çakışan iki kaydı iki ayrı birim sayıldı."] if not birim else [f"“{birim.ad}” içinde kayıtlar üst üste biniyor, kapalı sürenin {yuzde(ic_ice)} kadarı iki kez yazılmış. Bu sütun tek birimi değil bir grubu gösteriyor olabilir."] if ic_ice > .10 else []
    varsayimli = gunluk or bool(belirsiz) and (m > 1 or bool(birim))  # Çakışma yoksa birimin adı sonucu değiştirmez.
    return [yaz("ariza", p, "kosullu" if varsayimli else "denendi", soru, [bas, bit] + ([birim] if birim else []), f"{len(s)} olayda toplam {sure_yaz(taban)} birim-süre kapalı kalınmış, aynı anda en çok {m} birim kapalı.", kosul,
                olcumler=[olcu("kapalı kalma", taban, "birim-dakika", f"{len(s)} olay"), olcu("aynı anda en çok kapalı", m, "birim", len(grup) if birim else None), olcu("ortanca kapalı kalma", median(z - a for _, a, z in s), "dk", len(s)),
                          olcu("en çok olay yaşayan birimin payı", olaylar[-1] / len(s), "pay", "olay") if birim else olcu("birim sütunu", "yok")],
                duzey=1 if varsayimli else 3 if dayanak == "baslik" and birim else 2, dayanak=DAYANAK[dayanak], etki=ilk["azalma"], n=len(s), kazanc=(taban - ilk["deger"], ilk["birim"]),
                deney=dict(taban="Gözlenen kapanış ve dönüşler, yedek yok.", ilk=ilk["ad"], ikinci=ikinci and ikinci["ad"], satirlar=deneme + diger), degistirilebilir=["yedek sayısı", "kapalı kalma süresi"][b.kaynak_yasak:], sabit=["olayların anı ve sayısı"],
                olcu="karşılanmayan birim-süre", varsayimlar=["Kapalı her birimin yerine o an ihtiyaç vardır.", *([] if b.kaynak_yasak else ["Yedek her birimin yerine geçer ve hemen hazırdır."]), *belirsiz, *[GUNLUK_NOT] * gunluk],
                guvenme=["Olay sayısından arıza olasılığı çıkarılamaz.", *disarida(p, ham, len(s), "kapanış veya dönüş anı eksik (kapanmamış arızanın gerçek süresi daha uzundur)")],
                degistiren=["Onarım süresi kısaltılamıyorsa bu öneri düşer."] if b.kaynak_yasak else [f"Kapalı kalma en az %{esit} kısalabiliyorsa bir yedek kadar etki eder." if esit else "Süreyi %95 kısaltmak bile bir yedek kadar etki etmiyor."],
                sor=(3, f"{p.ad} tablosunda hangi sütun arızalanan tek birimi gösteriyor?", f"--rol {p.ad}:SÜTUN=kaynak") if belirsiz else None, dene="sure=-25" if b.kaynak_yasak else "yedek=N veya sure=-25"), hiz]


def teslim(p, bas, bit, soz, dayanak, b):
    """İstenen gün, gelen gün ve varsa söz verilen gün."""
    soru = "Kaç gün erken istemek geciken kayıtları belirgin azaltır?" if soz else "Hangi teslim süresine söz verilirse kaç kayıt gecikir?"
    kolon = [bas, bit] + ([soz] if soz else [])
    # Tarihlerden biri yalnız günse hepsi güne indirilir. Söz günü saat 14.00'te gelen kayıt geç sayılmaz.
    an = (lambda v: dk(v) // GUN) if any(k.cozunurluk == "gün" for k in kolon) else lambda v: dk(v) / GUN
    ham = [(an(x), an(y), an(z[0]) if z else None) for _, x, y, *z in ciftle(p, *kolon)]
    s = [x for x in ham if x[0] <= x[1]]
    kosul = [kapi("sira", len(s) / max(1, len(ham))), kapi("ornek", len(s))]
    if not kosul[0]["gecti"] or len(s) < EN_AZ:
        return [yaz("teslim", p, "hazirlik", soru, kolon, "Teslim süresi hesabı açılmadı.", kosul, eksik=["İstenen gün ≤ gelen gün sırası tutan en az 20 kayıt"])]
    sure = [y - x for x, y, _ in s]
    orta, p90 = median(sure), yuzdelik(sure, 90)
    olcum = [olcu("ortanca teslim süresi", float(orta), "gün", len(s)), olcu("en uzun %10'un eşiği", float(p90), "gün", len(s))]
    ortak = dict(olcumler=olcum, n=len(s), olcu="geciken kayıt")
    eksik = disarida(p, len(ham), len(s), "bir tarih eksik (henüz gelmemiş olabilir)")
    kosul.append(kapi("tam", len(ham) / p.n))
    if soz:
        gec = lambda erken=0, tavan=None: sum(x - erken + (v if tavan is None else min(v, tavan)) > z + 1e-9 for (x, _, z), v in zip(s, sure))
        taban, son = gec(), max(y for _, y, _ in s)
        acik = sum(x is not None and y is None and z is not None and an(z) < son for x, y, z in zip(bas.deger, bit.deger, soz.deger))
        if acik:
            eksik.append(f"Gelmemiş görünen {acik} kaydın söz günü, verideki son teslimden önce. Bunlar da gecikmiştir, geciken sayısı olduğundan az görünür.")
        kosul.append(kapi("geciken", taban / len(s)))
        olcum.append(olcu("söz verilen günü aşan", taban, "kayıt", len(s)))
        if not kosul[-1]["gecti"]:
            return [yaz("teslim", p, "cekimser", soru, kolon, f"Kayıtların yalnız {yuzde(taban, len(s))} kadarı söz verilen günü aşmış.", kosul, olcumler=olcum)]
        satir = lambda ad, v, tur="mudahale": dict(ad=ad, tur=tur, deger=v, birim="geciken kayıt", azalma=round(1 - v / taban, 4), metin=f"geciken {taban} → {v}/{len(s)} kayıt ({degisim(taban, v)})")
        b.sayac += 16
        erken = {k: gec(k) for k in range(1, 15)}
        k = next((k for k in erken if erken[k] <= taban / 2), min(erken, key=lambda k: (erken[k], k)))
        deneme = [satir(f"{k} gün erken iste", erken[k]), satir("En uzun teslimleri ortanca süreye indir", gec(0, orta))]
        ilk, ikinci = secenekler(deneme)
        if not ilk:
            return [yaz("teslim", p, "cekimser", soru, kolon, f"{taban}/{len(s)} kayıt söz verilen günü aşmış, ama 14 güne kadar erken istemek de en uzun teslimleri kısaltmak da geciken sayısını azaltmıyor.", kosul, olcumler=olcum)]
        diger = [satir(f"{x} gün erken iste", v, "aralik") for x, v in erken.items() if x != k and x in (1, 3, 7)]
        if (siz := b.al("gecikme")) is not None:
            diger.append(satir(f"Sizin denemeniz: teslim {siz:+d} gün", gec(-siz), "sizin"))
        else:
            diger.append(satir("Bütün teslimler 1 gün geç", gec(-1), "stres"))
        sifir = next((x for x in range(1, 61) if not gec(x)), None)
        return [yaz("teslim", p, "denendi", soru, kolon, f"{len(s)} kaydın {yuzde(taban, len(s))} kadarı söz verilen günü aşmış.", kosul, duzey=3 if dayanak == "baslik" else 2, dayanak=DAYANAK[dayanak], etki=ilk["azalma"], kazanc=(taban - ilk["deger"], ilk["birim"]), degistirilebilir=["isteme günü", "en uzun teslimlerin süresi"], sabit=["söz verilen gün", "kayıt sayısı"],
                    deney=dict(taban="Gözlenen isteme, söz ve teslim günleri.", ilk=ilk["ad"], ikinci=ikinci and ikinci["ad"], satirlar=[x for x in (ilk, ikinci) if x] + [x for x in deneme if x not in (ilk, ikinci)] + diger), varsayimlar=["Erken istenen kayıt aynı sürede gelir.", "Söz verilen gün değişmez.", "1–14 gün erken istemek denendi, gecikeni yarıya indiren en küçük değer yazıldı."],
                    guvenme=[*eksik, "Henüz gelmemiş kayıtlar listede yoksa gecikme düşük görünür.", "Erken gelen malın bekletme maliyeti veride yok."], degistiren=[f"Gecikme ancak {sifir} gün erken istenirse sıfırlanır." if sifir else "60 gün erken istemek bile gecikmeyi sıfırlamıyor."], dene="gecikme=2", **ortak)]
    kosul.append(kapi("yayilim", p90 / orta if orta else 0))
    if not kosul[-1]["gecti"]:
        return [yaz("teslim", p, "cekimser", soru, kolon, "Teslim süresi neredeyse sabit, söz süresi denemesi bilgi vermez.", kosul, olcumler=olcum)]
    b.sayac += 3
    plan = b.al("plan") or orta
    gec = lambda g: sum(v > g + 1e-9 for v in sure)
    satir = lambda g, tur="mudahale": dict(ad=f"{tr(g)} gün söz ver", tur=tur, deger=gec(g), birim="geciken kayıt", azalma=round(1 - gec(g) / gec(plan), 4) if gec(plan) else 0, metin=f"geciken {gec(plan)} → {gec(g)}/{len(s)} kayıt")
    deneme = [satir(g) for g in dict.fromkeys((p90, yuzdelik(sure, 75)))]
    ilk, ikinci = secenekler(deneme)
    if not ilk:
        return [yaz("teslim", p, "cekimser", soru, kolon, f"{tr(plan)} gün söz verilmişse {gec(plan)}/{len(s)} kayıt gecikir. Denenen söz süreleri bunu azaltmıyor.", kosul, olcumler=olcum)]
    return [yaz("teslim", p, "kosullu", soru, kolon, f"Teslim süresi oynak: ortanca {tr(orta)} gün, en uzun %10 için eşik {tr(p90)} gün. Söz verilen gün veride yok, {tr(plan)} gün söz verilmiş sayılırsa {gec(plan)}/{len(s)} kayıt gecikir.", kosul, duzey=1, dayanak=DAYANAK[dayanak], etki=ilk["azalma"], degistirilebilir=["söz verilen süre"], sabit=["gözlenen teslim süreleri"],
                deney=dict(taban=f"{tr(plan)} gün söz verildiği varsayımı: {gec(plan)}/{len(s)} kayıt gecikir.", ilk=ilk["ad"], ikinci=ikinci and ikinci["ad"], satirlar=deneme), varsayimlar=[f"Söz verilen süre {tr(plan)} gün. Aralık: {tr(min(sure))}–{tr(p90)} gün."], guvenme=[*eksik, "Gecikme tanımı varsayımdır.", "Henüz gelmemiş kayıtlar görünmez."],
                degistiren=["Kabul edilen geciken payı söylenirse tek süre seçilebilir."], sor=(3, "Bugün kaç gün söz veriyorsunuz?", "--varsayim plan=GÜN"), dene="plan=5", eksik=["Söz verilen veya ihtiyaç duyulan gün"], **ortak)]


def rol(k):
    """Zaman sütununun başlıktan okunan rolü. Değerlerle ayrıca sınanır."""
    i = k.ipucu
    if "soz" in i:
        return "soz"
    if "ariza" in i and not i & {"bitis", "donus"}:
        return "ariza"
    if "teslim" in i and "gelis" not in i and "bitis" not in i:
        return "teslim"
    return next((r for r in ("bitis", "donus", "basla", "gelis") if r in i), None)


def sure_sec(sureler):
    """İşin kendi süresi. Bekleme süresi işlem süresi yerine konmaz, birden çok aday kalırsa hepsi döner ve sorulur."""
    secilen = [k for k in sureler if k.secildi]
    kalan = [k for k in sureler if not re.search(r"bekle|wait|queue|kuyruk|gecik|delay", sade(k.ad))]
    islem = [k for k in kalan if re.search(r"islem|hizmet|servis|service|process|muayene|onarim|repair|tamir|durus|kapali|downtime|calisma|working", sade(k.ad))]
    return secilen[:1] or (islem if len(islem) == 1 else kalan)


def zaman(p, b):
    """Zaman sütunlarının yapısına uyan aileyi seçer. Döner: kayıtlar, tablo bu yapıyla açıklandı mı."""
    # Rolü belli ama yarısı boş sütun (henüz gelmemiş teslimler) da alınır. Eksik payı "tam" koşulunda ölçülür, sessizce atlanmaz.
    z = [k for k in p.al("zaman") if (k.dolu >= .5 * p.n or rol(k) and k.dolu >= EN_AZ) and k.farkli > 1]
    roller = {}
    for k in z:
        roller.setdefault(rol(k), []).append(k)
    for ad, k in [(ad, k) for ad, v in roller.items() for k in v if k.secildi]:
        roller[ad] = [k]  # Sizin seçtiğiniz sütun, aynı rolü başlığından alan sütunun önüne geçer.
    if len(roller.get("gelis", [])) == 2:  # Sipariş ve varış: ikincisi teslimdir.
        a, c = roller["gelis"]
        if ("siparis" in a.ipucu) != ("siparis" in c.ipucu):
            roller["gelis"], roller["teslim"] = [a if "siparis" in a.ipucu else c], [c if "siparis" in a.ipucu else a]
    tek = lambda *ad: next((roller[a][0] for a in ad if len(roller.get(a, [])) == 1), None)
    gel, bas, bit, ar, tes, soz = tek("gelis"), tek("basla"), tek("bitis", "donus"), tek("ariza"), tek("teslim"), tek("soz")
    arizali = any("ariza" in k.ipucu for k in p.kolonlar)
    sureler = sure_sec(p.al("sure") or [k for k in p.al("sayi") if "sure" in k.ipucu])

    def ters(a, c, kayitlar):
        """Başlıkların söylediği sıra değerlerde ters ise deney açılmaz."""
        pay = 1 - sira_payi(p, a, c)[0]
        if pay > .5:
            return [yaz("akis", p, "cekimser", "Başlıklar ile saatler uyuşuyor mu?", [a, c], f"Başlığa göre önce “{a.ad}” gelmeli, ama kayıtların {yuzde(pay)} kadarında sonra. Sütunlar karışmış olabilir.", [kapi("sira", 1 - pay)], eksik=["Doğru başlıklar"], sor=ROL_SORU(p, a, "sürecin önceki anı", "gelis"))]
        return kayitlar()
    gunluk = lambda *k: any(x.cozunurluk == "gün" for x in k)
    if gel and bas and bit:
        if gunluk(gel, bas, bit):
            return ters(gel, bit, lambda: teslim(p, gel, bit, None, "baslik", b)), True
        return ters(gel, bas, lambda: ters(bas, bit, lambda: akis(p, gel, bas, bit, "baslik", b))), True
    if arizali and (ar or bas) and bit:
        return ters(ar or bas, bit, lambda: ariza(p, ar or bas, bit, "baslik", b)), True
    if arizali and (ar or bas or len(z) == 1) and len(sureler) == 1 and sureler[0].tur == "sure":
        return ariza(p, ar or bas or z[0], sureler[0], "baslik", b), True
    if gel and tes:
        return ters(gel, tes, lambda: teslim(p, gel, tes, soz, "baslik", b)), True
    if bas and bit:
        return ters(bas, bit, lambda: eszaman(p, bas, bit, "baslik", b)), True
    if gel and bit:
        return ters(gel, bit, lambda: eszaman(p, gel, bit, "baslik", b, "Geliş ile bitiş arası tek parça sayıldı, bekleme ve işlem ayrılamaz.")), True
    if gel and bas:
        w = [dk(y) - dk(x) for _, x, y in ciftle(p, gel, bas) if y >= x]
        return ters(gel, bas, lambda: [yaz("akis", p, "hazirlik", "Bekleme hangi değişiklikle kısalır?", [gel, bas], f"Bekleme ölçüldü (kayıtların {yuzde(sum(x > 0 for x in w), max(1, len(w)))} kadarı beklemiş, toplam {sure_yaz(fsum(w))}) ama işin ne kadar sürdüğü yok.",
                                            olcumler=[olcu("toplam bekleme", fsum(w), "dk", len(w))], eksik=["İşin bitiş anı veya işlem süresi"])]), True
    if len(z) >= 2 and not soz:
        # Başlık yardım etmiyor: bütün çiftlerde tutan tek bir zaman sırası aranır.
        kazanc = {k.ad: sum(sira_payi(p, k, x)[0] >= .95 and sira_payi(p, k, x)[1] >= .05 for x in z if x is not k) for k in z}
        sirali = sorted(z, key=lambda k: -kazanc[k.ad])
        beklenen = {3: ("gelis", "basla", "bitis"), 2: ("basla", "bitis")}.get(len(z), ())
        celisen = [k for k, r in zip(sirali, beklenen) if rol(k) not in (None, r)] if len(z) == 3 else []
        if [kazanc[k.ad] for k in sirali] == list(range(len(z) - 1, -1, -1)) and not celisen:
            if len(z) == 3 and not gunluk(*z):
                return akis(p, *sirali, "baslik" if rol(sirali[1]) == "basla" else "sira", b), True
            if len(z) > 3 and not gunluk(*z):
                ara = [fsum(dk(y) - dk(x) for _, x, y in ciftle(p, a, c)) for a, c in zip(sirali, sirali[1:])]
                i = ara.index(max(ara))
                return [yaz("akis", p, "hazirlik", "Sürecin hangi adımı en çok zaman alıyor?", sirali, f"{len(z)} zaman adımı sıralı. Toplam sürenin {yuzde(max(ara), sum(ara) or 1)} kadarı “{sirali[i].ad}” ile “{sirali[i + 1].ad}” arasında geçiyor. Bunun bekleme mi işlem mi olduğu bilinmiyor.",
                            olcumler=[olcu("en uzun adımın payı", max(ara) / (sum(ara) or 1), "pay", "bütün adımlar")], eksik=["Hangi sütunun işin gelişi, başlaması ve bitişi olduğu"], sor=(2, "Hangi sütunlar geliş, başlama ve bitiş anıdır?", "--rol TABLO:SÜTUN=gelis, =basla, =bitis"))], True
            if gunluk(*z):
                return (ariza if arizali else eszaman)(p, sirali[0], sirali[-1], "sira", b), True
            return eszaman(p, sirali[0], sirali[-1], "baslik" if rol(sirali[0]) == "basla" else "sira", b), True
        return [yaz("akis", p, "cekimser", "Zaman sütunları bir süreç mi gösteriyor?", z, "Zaman sütunları kayıtların %95'inde tutan ortak bir sıra göstermiyor. Süreç deneyi açılmadı.", eksik=["Her zaman sütununun anlamı"], sor=(2, "Hangi sütunlar geliş, başlama ve bitiş anıdır?", "--rol TABLO:SÜTUN=gelis, =basla, =bitis"))], False
    if len(z) == 1 and sureler:
        if len(sureler) > 1:
            return [yaz("akis", p, "hazirlik", "Bu iş yükü aynı anda kaç işlik kapasite ister?", [z[0], *sureler], f"{len(sureler)} süre sütunu var, hangisinin işin kendi süresi olduğu başlıktan anlaşılmıyor. Rastgele biri seçilmedi.", eksik=["İşin kendi süresini gösteren sütun"],
                        sor=(2, "Hangi süre işin kendi süresidir?", " veya ".join(f"--rol {k.adres}=sure" for k in sureler[:4])))], True
        if sureler[0].tur != "sure":
            return [yaz("akis", p, "hazirlik", "Bu iş yükü aynı anda kaç işlik kapasite ister?", [z[0], sureler[0]], "Süre sütununun birimi belli değil, dakika sayılmadı.", eksik=["Sürenin birimi"], sor=sureler[0].soru)], True
        if gel:
            return gelis_sure(p, gel, sureler[0], "baslik", b), True
        if not gunluk(z[0]):
            return eszaman(p, z[0], sureler[0], "baslik" if bas else "sira", b), True
    return [], False


def denklem_tutar(gi, c, z, i, j):
    """Kuruşlu yazımda yuvarlama payı bırakır."""
    return abs(z.deger[j] - z.deger[i] - gi.deger[j] + c.deger[j]) <= 1e-6 * max(1, abs(z.deger[j])) + .006 * (z.deger[j] != int(z.deger[j]))


def denklem_payi(siralar, gi, c, z):
    """Ardışık kayıtların ne kadarında stok = önceki + giren − çıkan."""
    s = [denklem_tutar(gi, c, z, i, j) for x in siralar for i, j in zip(x, x[1:])]
    return sum(s) / len(s) if s else 0


def kalemlere_ayir(p, t, g):
    """Kalem kalem ve an an satırlar. Aynı ana yazılan satırlar tek kümede kalır, iç sıraları dosyadan değil stok zincirinden bulunur."""
    kume = {}
    for i, an in enumerate(t.deger):
        if an is not None and (g is None or g.deger[i] is not None):
            kume.setdefault(g.deger[i] if g else "", {}).setdefault(an, []).append(i)
    # Kalem adı numaraysa sıra addan değil kalemin kendi kayıtlarından gelir. Ön eleme ilk satırları okur, numara oraya hangi kalemin gireceğini seçemez.
    olcu_ = [k.deger for k in p.al("sayi", "sure")] if g and g.takma else []
    sira = (lambda x: [(a, sorted(tuple(repr(v[i]) for v in olcu_) for i in x[1][a])) for a in sorted(x[1])]) if g and g.takma else lambda x: x[0]
    return [[anlar[a] for a in sorted(anlar)] for _, anlar in sorted(kume.items(), key=sira)]


def sirala(kalemler, gi, c, z, sinir=None):
    """Her kalemin satırları zaman sırasında. sinir: ön elemede okunacak satır sayısı. Döner: [[satır, ...], ...]"""
    cikti, kac = [], 0
    for anlar in kalemler:
        s = []
        for es in anlar:
            es = [i for i in es if gi.deger[i] is not None and c.deger[i] is not None and z.deger[i] is not None]
            if len(es) > 1:
                kenar = [(round(z.deger[i] - gi.deger[i] + c.deger[i], 4), round(z.deger[i], 4), gi.deger[i], c.deger[i]) for i in es]
                yol = d.zincir(kenar, round(z.deger[s[-1]], 4) if s else None)
                es = [es[j] for j in yol] if yol else sorted(es, key=lambda i: (z.deger[i], gi.deger[i], c.deger[i]))
            s += es
            kac += len(es)
            if sinir and kac >= sinir:
                break
        if s:
            cikti.append(s)
        if sinir and kac >= sinir:
            break
    return cikti


def denklem_ara(sayilar, gruplar):
    """z(i) = z(i−1) + giren(i) − çıkan(i) tutan sütun üçlüsü. Başlığa bakmaz. Döner: (pay, ipucu sayısı, kalemsiz mi, giren, çıkan, stok, grup, sıralar)."""
    en, hareketli = None, {k.ad for k in sayilar if any(k.deger)}
    for g, kalemler in gruplar:
        for gi, c, z in permutations(sayilar, 3):
            if z.farkli < 3 or gi.ad not in hareketli or c.ad not in hareketli or denklem_payi(sirala(kalemler, gi, c, z, 120), gi, c, z) < .6:
                continue
            s = sirala(kalemler, gi, c, z)
            sonraki = [i for x in s for i in x[1:]]
            if len(sonraki) < 10 or sum(gi.deger[i] != 0 or c.deger[i] != 0 for i in sonraki) < .3 * len(sonraki) or not any(gi.deger[i] for i in sonraki) or not any(c.deger[i] for i in sonraki):
                continue
            x = (round(denklem_payi(s, gi, c, z), 4), ("giren" in gi.ipucu) + ("cikan" in c.ipucu) + ("stok" in z.ipucu), g is None, gi, c, z, g, s)
            if en is None or x[:3] > en[:3]:
                en = x
    return en


def stok(p, b):
    """Stok = önceki stok + giren − çıkan denklemi ölçülür, tutarsa girişler kaydırılarak yeniden oynatılır."""
    soru = "Girişler kaç gün kayarsa stok biter ve hiç kullanılmayan stok ne kadar?"
    zamanlar = sorted(p.al("zaman", "gun"), key=lambda k: (-k.dolu, "tarih" not in k.ipucu, k.ad))
    sayilar = sorted((k for k in p.al("sayi") if k.dolu >= .95 * p.n and "duzey" not in k.ipucu), key=lambda k: not k.ipucu & {"stok", "giren", "cikan"})[:8]
    ipuclu = {r: next((k for k in sorted(p.al("sayi"), key=lambda k: not k.secildi) if r in k.ipucu), None) for r in ("stok", "giren", "cikan")}
    if not zamanlar:
        return [], False
    t = zamanlar[0]
    gruplar = [(g, kalemlere_ayir(p, t, g)) for g in [None, *[k for k in p.al("kategori", "kimlik") if k.dolu >= .95 * p.n and 1 < k.farkli <= p.n / 5]]]
    en = denklem_ara(sayilar, gruplar) if len(sayilar) >= 3 else None
    if not en or en[0] < .95:
        if ipuclu["stok"] and (en or ipuclu["cikan"] or ipuclu["giren"]):
            uclu = [ipuclu[r] for r in ("giren", "cikan", "stok")]
            var = ipuclu["giren"] and ipuclu["cikan"]
            pay = max(denklem_payi(sirala(kalemler, *uclu), *uclu) for _, kalemler in gruplar) if var else 0
            bosluk = [k for k in uclu[:2] if k and k.dolu < .95 * p.n]
            return [yaz("stok", p, "hazirlik", soru, [k for k in ipuclu.values() if k], "Giriş veya çıkış hücrelerinin çoğu boş. Boş hücre sıfır mı eksik mi bilinmiyor, stok izi oynatılmadı." if var and bosluk else "Stok sütunu var ama önceki stok + giren − çıkan ile açıklanmıyor." if var else "Stok izi yeniden oynatılamaz, hareketlerin bir yanı eksik.",
                        [kapi("denklem", pay)] if var else [], eksik=["Hareket olmayan hücreye 0 yazılması"] if var and bosluk else [a for a, k in (("Günlük giren miktar", ipuclu["giren"]), ("Günlük çıkan miktar", ipuclu["cikan"])) if not k] or ["Sayım farkı, iade veya kayıp gibi eksik hareketler"])], False
        return [], False
    pay, ipucu, _, gi, c, z, g, siralar = en
    gun = lambda i: int(dk(t.deger[i]) // GUN)
    izler, okunan, duzeltilen, takvim = [], sum(map(len, siralar)), 0, 0
    for s in siralar:
        ilk_gun, onceki, hareket, duzeltme = gun(s[0]), None, {}, {}
        s0 = z.deger[s[0]] - gi.deger[s[0]] + c.deger[s[0]]
        for i in s:
            n = gun(i) - ilk_gun
            x, y = hareket.get(n, (0, 0))
            hareket[n] = (x + gi.deger[i], y + c.deger[i])
            if onceki is not None:  # Denklem dışı fark (sayım düzeltmesi) korunur, böylece taban gözlenen stokla aynıdır.
                duzeltme[n] = duzeltme.get(n, 0) + z.deger[i] - z.deger[onceki] - gi.deger[i] + c.deger[i]
                duzeltilen += not denklem_tutar(gi, c, z, onceki, i)
            onceki = i
        izler.append((s0, hareket, sorted(hareket), duzeltme))
        takvim += gun(s[-1]) - ilk_gun + 1

    def oynat(kaydir=0, kullanim=1.0, eksilt=False):
        """Stok yalnız kaydı bulunan günlerin sonunda okunur. Kayıtsız günün stoku bilinmez, sayılmaz."""
        b.sayac += 1
        return [[v - (max(0, dip) if eksilt else 0) for v in d.stok_izi(s0, h, gunler_, kaydir, kullanim, dz)] for (s0, h, gunler_, dz), dip in zip(izler, dipler)]
    dipler = [0] * len(izler)
    taban = oynat()
    dipler = [min(x) for x in taban]
    bos = lambda iz: sum(v <= 1e-6 for x in iz for v in x)
    gunler, ortalama = sum(map(len, taban)), sum(map(sum, taban))
    girisli, kullanim = sum(bool(x) for _, h, *_ in izler for x, _ in h.values()), sum(y for _, h, *_ in izler for _, y in h.values()) / takvim
    atil = sum(max(0, x) * len(iz) for x, iz in zip(dipler, taban)) / ortalama if ortalama > 0 else 0
    sorun = bos(taban)
    kosul = [kapi("denklem", pay), kapi("ornek", okunan), kapi("giris", girisli), kapi("stok_sorun", max(sorun / gunler, atil))]
    birim, yuvarla = z.birim or "birim", kaba(gi, c, z)
    olcum = [olcu("stoksuz gün", sorun, "gün", f"{gunler} kayıtlı kalem-gün"), olcu("günlük ortalama kullanım", yuvarla(kullanim), birim, f"{takvim} takvim kalem-günü"), olcu("hiç inilmeyen stokun payı", atil, "pay", "ortalama stok"), olcu("kalem", len(izler), "kalem")]
    kolon = [t, gi, c, z] + ([g] if g else [])
    if not all(k["gecti"] for k in kosul):
        return [yaz("stok", p, "cekimser" if kosul[1]["gecti"] and kosul[2]["gecti"] else "hazirlik", soru, kolon, "Stok hiç bitmiyor ve gereksiz taban stok da görünmüyor." if kosul[2]["gecti"] and kosul[1]["gecti"] else "Stok denklemi tutuyor ama kayıt veya giriş sayısı az.", kosul, olcumler=olcum, eksik=[] if kosul[1]["gecti"] else ["Daha uzun dönem"])], True
    kosul.append(kapi("siklik", gunler / takvim))

    def satir(ad, iz, tur="mudahale"):
        en_dusuk = min(map(min, iz))
        stok_yazi = f"en büyük açık {tr(yuvarla(-en_dusuk), 2)} {birim}" if en_dusuk < -1e-6 else f"ortalama stok {degisim(ortalama, sum(map(sum, iz)))}"
        return dict(ad=ad, tur=tur, deger=bos(iz), birim="stoksuz gün", azalma=round(1 - bos(iz) / sorun, 4) if sorun else 0, metin=f"stoksuz {sorun} → {bos(iz)} gün, {stok_yazi}")
    ilk_acik = next((k for k in range(1, 31) if bos(oynat(k)) > sorun), None)
    ek = {}
    if sorun:
        if b.stok_yasak:
            return [yaz("stok", p, "cekimser", soru, kolon, f"{gunler} kayıtlı kalem-günün {sorun} tanesinde stok sıfır. Girişleri öne almak ortalama stoku artırır, amacınız bunu yasaklıyor. İzinli başka deneme yok.", kosul, olcumler=olcum)], True
        erken = {k: oynat(-k) for k in range(1, 15)}
        en_iyi = min(erken, key=lambda k: (bos(erken[k]), k))
        k = next((k for k in erken if bos(erken[k]) <= sorun / 2), en_iyi)
        deneme = [satir(f"Girişler {x} gün erken", erken[x]) for x in dict.fromkeys((k, en_iyi)) if x == k or bos(erken[x]) < bos(erken[k])]
        if not secenekler(deneme)[0]:
            return [yaz("stok", p, "cekimser", soru, kolon, f"{gunler} kayıtlı kalem-günün {sorun} tanesinde stok sıfır, ama girişleri 1–14 gün öne almak bunu azaltmıyor.", kosul, olcumler=olcum)], True
        neden = f"{gunler} kayıtlı kalem-günün {sorun} tanesinde stok sıfır."
        degistiren = [f"Girişler {k} gün öne alınamıyorsa bu öneri düşer.", "Stok sıfırken istenen ama verilemeyen miktar kayıtta yoksa sorun daha büyüktür."]
        diger = [satir(f"Girişler {x} gün erken", v, "aralik") for x, v in erken.items() if x not in (k, en_iyi) and x in (1, 3, 7)][:2] + [satir("Kullanım −%10", oynat(kullanim=.9), "aralik")]
        ek["kazanc"] = (sorun - bos(erken[k]), "stoksuz gün")
    else:
        az = oynat(eksilt=True)
        # Stok tam sıfıra değer ama eksiye düşmez, bu yüzden azaltmada eksi gün sayılır.
        eksi = lambda iz: sum(v < -1e-6 for x in iz for v in x)
        deneme = [dict(ad="Hiç inilmeyen stoku çıkar", tur="mudahale", deger=eksi(az), birim="eksi gün", azalma=round(atil, 4), metin=f"ortalama stok {degisim(ortalama, sum(map(sum, az)))}, gözlenen dönemde eksiye düşen gün {eksi(az)}")]
        neden = f"{gunler} kayıtlı kalem-günde stok hiç bitmemiş. Ortalama stokun {yuzde(atil)} kadarına hiç inilmemiş."
        acikli = oynat(1, eksilt=True)
        diger = [dict(ad="Aynı azaltma + girişler 1 gün geç", tur="stres", deger=eksi(acikli), birim="eksi gün", metin=f"eksiye düşen gün {eksi(acikli)}/{gunler}")]
        degistiren = [f"Girişler {ilk_acik} gün gecikirse bugünkü stokla bile açık doğar." if ilk_acik else "Bugünkü stok 30 gün gecikmeye dayanıyor.", "Azaltılan stokla 1 günlük gecikme " + (f"{eksi(acikli)} günlük açık doğurur." if eksi(acikli) else "açık doğurmaz.")]
        ek.update(kazanc=(atil * ortalama / gunler, "hiç inilmeyen stok, " + birim), etki_kapisi="atil", olcut="ortalama stokta hiç inilmeyen pay", hedef="fazla stoku azaltmak")
    diger += [satir("Girişler 3 gün geç", oynat(3), "stres"), satir("Kullanım +%20", oynat(kullanim=1.2), "stres")]
    for ad, yazi, f in (("gecikme", "girişler {:+d} gün", lambda v: oynat(v)), ("talep", "kullanım {:+d}%", lambda v: oynat(kullanim=1 + v / 100))):
        if (siz := b.al(ad)) is not None:
            diger.append(satir("Sizin denemeniz: " + yazi.format(siz), f(siz), "sizin"))
    return [yaz("stok", p, "denendi", soru, kolon, neden, kosul, olcumler=olcum, duzey=3 if ipucu == 3 else 2, etki=deneme[0]["azalma"], n=okunan, **ek,
                dayanak=f"“{z.ad}” = önceki + “{gi.ad}” − “{c.ad}” denklemi kayıtların {yuzde(pay)} kadarında tuttu." + ("" if ipucu == 3 else " Roller başlıktan değil bu denklemden bulundu."),
                deney=dict(taban=f"Gözlenen hareketler, {len(izler)} kalem, {gunler} kayıtlı kalem-gün, stoksuz {sorun} gün.", ilk=deneme[0]["ad"], ikinci=deneme[1]["ad"] if len(deneme) > 1 else None, satirlar=deneme + diger), degistirilebilir=["giriş günü"] if sorun else ["tutulan stok"], sabit=["günlük kullanım", "giriş miktarları"],
                olcu="stoksuz gün, ortalama stok", varsayimlar=["Kullanım girişin gününe bağlı değildir."] + (["Öne alınan giriş aynı miktarda gelir.", "1–14 gün öne almak denendi. İlk deneme, stoksuz günü yarıya indiren en küçük kaydırmadır."] if sorun else []),
                guvenme=[*disarida(p, okunan, okunan, "tarih, kalem veya miktar eksik"), *([f"{takvim - gunler} takvim kalem-gününde kayıt yok. O günlerin stoku bilinmiyor, stoksuz sayılmadı."] if takvim > gunler else []), *([f"{duzeltilen} kayıtta stok denklemi tutmuyor. Fark sayım düzeltmesi sayıldı ve aynen korundu."] if duzeltilen else []),
                         "Stok sıfırken karşılanmayan istek görünmez.", "Raf ömrü ve sipariş maliyeti veride yok."],
                degistiren=degistiren, sor=None, dene="gecikme=4 veya talep=15")], True


def talep(p, b):
    """Dönemlik yük ile sabit kapasite: birikim. Mevcut kapasite bilinmediği için her zaman koşulludur."""
    soru = "Sabit kapasite bu dalgalı yükte ne kadar iş biriktirir?"
    zamanlar = sorted((k for k in p.al("zaman", "gun") if k.dolu >= .9 * p.n and "soz" not in k.ipucu), key=lambda k: ("tarih" not in k.ipucu and "gelis" not in k.ipucu, k.ad))
    if not zamanlar:
        return []
    t, sayilar = zamanlar[0], [k for k in p.al("sayi") if k.dolu >= .8 * p.n]
    toplanan = [k for k in sayilar if "duzey" not in k.ipucu and k.birim not in DUZEY and "stok" not in k.ipucu and "sayac" not in k.ipucu and min(x for x in k.deger if x is not None) >= 0]
    toplanan = [k for k in toplanan if k.secildi] or [k for k in toplanan if k.ipucu & {"miktar", "cikan"}] or [k for k in toplanan if "giren" not in k.ipucu]
    anlar = [dk(x) for x in t.deger if x]
    if len(set(anlar)) < 2:
        return []
    saatlik = t.cozunurluk != "gün" and max(anlar) - min(anlar) < 14 * GUN
    adim, birim_ad = (60, "saat") if saatlik else (GUN, "gün")
    donem_in, donem_de, donem_lik = ("saatin", "saatte", "saatlik") if saatlik else ("günün", "günde", "günlük")

    def dizi(k):
        s = {}
        for i, x in enumerate(t.deger):
            if x and (k is None or k.deger[i] is not None):
                s.setdefault(int(dk(x) // adim), []).append(1 if k is None else k.deger[i])
        # Satır sırası toplamın son hanesini bile değiştiremez. Tam sayılar tam kalır: ondalığa çevrilirse aşağıdaki sum() başka yuvarlar.
        s = {h: len(s[h]) if k is None else sum(s[h]) if all(type(x) is int for x in s[h]) else fsum(s[h]) for h in sorted(s)}
        if saatlik and k is None:  # Olay sayımında açık saatler içindeki kayıtsız saat sıfır geliştir.
            gun = {}
            for h in s:
                g = gun.setdefault(h // 24, [h, h])
                g[:] = min(g[0], h), max(g[1], h)
            s = {h: s.get(h, 0) for a, z in gun.values() for h in range(a, z + 1)}
        return s
    if not toplanan and sayilar:
        eksili = [k for k in sayilar if "duzey" not in k.ipucu and k.birim not in DUZEY and "stok" not in k.ipucu and "sayac" not in k.ipucu]
        return [yaz("talep", p, "cekimser", soru, [t, *(eksili or sayilar)[:2]], "Toplanabilir görünen sütunda eksi değerler var (iade, düzeltme veya fark olabilir). Kapasite yükü sayılmadı." if eksili else "Sayısal sütunlar düzey veya oran gösteriyor (sıcaklık, fiyat, stok gibi). Dönemler arasında toplanamaz, kapasite yükü sayılmadı.", eksik=["Toplanabilir bir yük: adet, miktar veya işlem süresi"])]
    aday = [(max(s.values()) * len(s) / sum(s.values()), k.ad if k else "", k, s) for k in (toplanan or [None]) if sum((s := dizi(k)).values()) > 0]
    if not aday:
        return []
    oran, _, k, s = max(aday, key=lambda x: (x[0], x[1]))
    if k is None and len(set(s.values())) == 1:
        return [yaz("talep", p, "cekimser", soru, [t], "Her dönemde aynı sayıda kayıt var. Bu bir olay akışı değil, düzenli tutulmuş liste.", eksik=["Dönemlik yük: adet, miktar veya işlem süresi"])]
    seri = [s[h] for h in sorted(s)]
    n, ort, haftalik = len(seri), sum(seri) / len(seri), {}
    if not saatlik:
        for h, v in s.items():
            haftalik.setdefault((h + SIFIR.weekday()) % 7, []).append(v)
        takvim = [h for h in range(min(s), max(s) + 1) if (h + SIFIR.weekday()) % 7 in haftalik]
        eksik = 1 - n / len(takvim)
    else:
        eksik = 0
    kosul = [kapi("donem", n), kapi("eksik", eksik), kapi("oynak", oran)]
    ad = f"“{k.ad}”" if k else "kayıt sayısı"
    yuvarla = kaba(k)
    yazilan_ort = yuvarla(ort)
    olcum = [olcu(f"ortalama {ad}", yazilan_ort, f"{k.birim or 'birim' if k else 'kayıt'}/{birim_ad}", f"{n} {birim_ad}"), olcu("zirve / ortalama", oran, "kat", f"{n} {birim_ad}")]
    if n >= 14 and haftalik and min(map(len, haftalik.values())) >= 2 and len(haftalik) > 1:
        g, v = max(((g, sum(v) / len(v)) for g, v in haftalik.items()), key=lambda x: (x[1], -x[0]))
        olcum.append(olcu("en yoğun hafta günü: " + "Pazartesi Salı Çarşamba Perşembe Cuma Cumartesi Pazar".split()[g], v / ort, "kat", "genel ortalama"))
    sapma = 1.4826 * median(abs(x - median(seri)) for x in seri)
    olcum.append(olcu("sıçrama", sum(x > median(seri) + 3 * sapma for x in seri) if sapma else 0, birim_ad, n))
    if n >= 14:
        olcum.append(olcu("ikinci yarı / ilk yarı", (sum(seri[n // 2:]) / (n - n // 2)) / (sum(seri[:n // 2]) / (n // 2) or 1), "kat", f"{n} {birim_ad}"))
    if not all(x["gecti"] for x in kosul):
        yetersiz = not kosul[0]["gecti"] or not kosul[1]["gecti"]
        return [yaz("talep", p, "hazirlik" if yetersiz else "cekimser", soru, [t] + ([k] if k else []), "Dönem az veya takvimde çok boşluk var." if yetersiz else "Yük neredeyse düz, kapasite denemesi bilgi vermez.", kosul, olcumler=olcum, eksik=["Boşluksuz en az 14 dönem"] if yetersiz else [])]
    b.sayac += 6
    taban_k, yazilan_k = b.al("kapasite") or ort, b.al("kapasite") or yazilan_ort
    taban = d.birikim(seri, taban_k)
    hafta = {}
    for h in sorted(s):
        hafta.setdefault((h + SIFIR.weekday()) // 7 if not saatlik else h // 24, []).append(s[h])
    duz = [sum(v) / len(v) for v in hafta.values() for _ in v]

    def satir(yazi, r, tur="mudahale"):
        return dict(ad=yazi, tur=tur, deger=r["birikimli"], birim=f"birikimli {birim_ad}", azalma=round(1 - r["birikimli"] / taban["birikimli"], 4) if taban["birikimli"] else 0,
                    metin=f"birikimli {taban['birikimli']} → {r['birikimli']}/{n} {birim_ad}, en büyük birikim {tr(taban['en'] / ort)} → {tr(r['en'] / ort)} {donem_lik} yük, boş kapasite {yuzde(r['bos'])}")
    deneme = [] if b.kaynak_yasak else [satir("Kapasite +%10", d.birikim(seri, 1.1 * taban_k))]
    deneme.append(satir("Yükü " + ("gün" if saatlik else "hafta") + " içinde eşitle", d.birikim(duz, taban_k)))
    deneme.sort(key=lambda x: (x["deger"], x["ad"]))
    ilk, ikinci = secenekler(deneme)
    if not ilk:
        return [yaz("talep", p, "cekimser", soru, [t] + ([k] if k else []), f"Kapasite {donem_de} {tr(yazilan_k)} iken {taban['birikimli']}/{n} {birim_ad} birikimli. İzinli denemelerin hiçbiri bunu azaltmıyor.", kosul, olcumler=olcum)]
    dis = [f"{p.n} kaydın {p.n - k.dolu} tanesinde miktar boş, toplama girmedi."] if k and k.dolu < p.n else []
    dis += [f"Toplanabilir {len(toplanan)} sütun var, en dalgalısı “{k.ad}” alındı. Başkası için {p.ad} tablosundaki sütuna --rol ile miktar rolü verin."] if len(toplanan) > 1 else []
    diger = ([] if b.kaynak_yasak else [satir("Kapasite +%20", d.birikim(seri, 1.2 * taban_k), "aralik")]) + [satir("Yük +%10", d.birikim([1.1 * x for x in seri], taban_k), "stres")]
    if (siz := b.al("talep")) is not None:
        diger.append(satir(f"Sizin denemeniz: yük {siz:+d}%", d.birikim([(1 + siz / 100) * x for x in seri], taban_k), "sizin"))
    asan = [x - taban_k for x in seri if x > taban_k + 1e-9]
    diger.append(dict(ad="Yük ertelenemiyorsa", tur="stres", deger=round(sum(asan) / sum(seri), 4), birim="aşan yük payı", metin=f"{len(asan)}/{n} {birim_ad} kapasiteyi aşar, yükün {yuzde(sum(asan) / sum(seri))} kadarı karşılanmaz"))
    yeter = next((x for x in range(0, 205, 5) if d.birikim(seri, (1 + x / 100) * ort)["birikimli"] <= .05 * n), None)
    return [yaz("talep", p, "kosullu", soru, [t] + ([k] if k else []), f"Zirve {birim_ad} ortalamanın {tr(oran)} katı. Ortalamaya göre kurulan kapasite {n} {donem_in} {taban['birikimli']} tanesinde iş biriktirir. Gerçek kapasite veride yok.", kosul, olcumler=olcum, duzey=1, etki=ilk["azalma"], n=n,
                dayanak="Yük doğrudan veriden toplandı, kapasite varsayımdır.", deney=dict(taban=f"Kapasite {donem_de} {tr(yazilan_k)}, işlenmeyen yük sonraki {birim_ad}e kalır.", ilk=ilk["ad"], ikinci=ikinci and ikinci["ad"], satirlar=deneme + diger), degistirilebilir=["kapasite", "yükün günlere dağılımı"][b.kaynak_yasak:], sabit=["toplam yük"], olcu=f"birikimli {birim_ad}, en büyük birikim, boş kapasite",
                varsayimlar=[f"Kapasite {donem_de} {tr(yazilan_k)}. Aralık: {tr(yuvarla(.9 * yazilan_ort))}–{tr(yuvarla(1.2 * yazilan_ort))}.", f"{ad} satırlar arasında toplanabilir.", "Yük sonraki döneme kalabilir, kaybolmaz. Ertelenemeyen yükte (enerji, yolcu, anlık çağrı) yalnız aşım satırı geçerlidir."], guvenme=[*dis, "Geçmiş dalga aynen yinelenmez, bu bir tahmin değildir.", "Kayıtsız günler hesaba girmedi." if eksik else "Yükün nedeni bilinmiyor."],
                degistiren=["Yük günlere yayılamıyorsa bu öneri düşer."] if b.kaynak_yasak else [f"Kapasite payı en az %{yeter} ise birikim dönemlerin %5'ine iner." if yeter is not None else "Kapasiteyi üç katına çıkarmak bile birikimi %5'e indirmiyor."], sor=(3, f"{birim_ad.capitalize()} başına kaç {k.birim or 'birim' if k else 'iş'} yapılabiliyor?", "--varsayim kapasite=N"), dene="kapasite=N veya talep=15", eksik=["Mevcut kapasite"])]


def iliski(p, haric):
    """Birlikte değişen sütunlar. Hiçbir zaman öneri olmaz: neden kanıtı değildir, ortak eğilim ayrıca sınanır."""
    sayilar = [k for k in p.al("sayi", "sure") if k.ad not in haric and k.farkli > 4 and k.dolu >= 12][:8]
    t = next(iter(p.al("zaman", "gun")), None)
    en = None
    for i, x in enumerate(sayilar):
        for y in sayilar[i + 1:]:
            s = sorted(ciftle(p, x, y, *([t] if t else [])), key=lambda v: v[1:3])  # Satır sırası ilişkinin son hanesini değiştiremez.
            r =d.sira_iliskisi([v[1] for v in s], [v[2] for v in s]) if len(s) >= 12 else None
            if r is None or abs(r) < .7 or en and abs(r) <= abs(en[0]):
                continue
            s = sorted(s, key=lambda v: (v[3], v[1], v[2])) if t else []
            f = d.sira_iliskisi([c[1] - a[1] for a, c in zip(s, s[1:])], [c[2] - a[2] for a, c in zip(s, s[1:])]) if t else None
            en = (r, f, x, y, len(ciftle(p, x, y)))
    if not en:
        return []
    r, f, x, y, n = en
    neden = f"Sıra ilişkisi {tr(r, 2)} ({n} kayıt)."
    neden += (" Zaman bilgisi yok, ortak eğilim sınanamadı." if f is None else f" Kayıttan kayda değişimde {tr(f, 2)} değerine düşüyor. Ortak eğilimden doğan sahte ilişki olabilir." if abs(f) < .5 else f" Kayıttan kayda değişimde de sürüyor ({tr(f, 2)}). Yine de hangisinin neden olduğu bilinmiyor.")
    return [yaz("iliski", p, "cekimser", f"“{x.ad}” değişince “{y.ad}” değişir mi?", [x, y], neden + " Müdahale deneyi önerilmedi.", olcumler=[olcu("sıra ilişkisi", float(r), None, n)], eksik=["Yalnız bir sütunun bilerek değiştirildiği karşılaştırmalı dönem"])]


def tara(p, b):
    """Bir tablonun bütün aileleri. Aynı veriden ikinci, zayıf bir fırsat uydurulmaz: süreç veya stok yapısı bulunduysa yük deneyi açılmaz."""
    if p.n < EN_AZ:
        return [yaz("akis", p, "hazirlik", "Bu tabloda deneye yetecek kayıt var mı?", [], f"Yalnız {p.n} kayıt var.", [kapi("ornek", p.n)], eksik=["En az 20 kayıt"])]
    kayitlar, acikladi = zaman(p, b)
    if not acikladi:
        s, acikladi = stok(p, b)
        kayitlar += s
    if p.genis and not acikladi:  # Her dönem ayrı sütunda: tek sütunu yük saymak dönemi yitirir.
        return kayitlar + [yaz("talep", p, "hazirlik", "Yük dönemden döneme nasıl değişiyor?", [], "Dönemler sütunlara yayılmış. Tek bir dönem sütununu yük saymak yanlış olur, deney açılmadı.", eksik=["Her satırda bir dönem olan düzen: dönem, kalem, miktar"])]
    if not acikladi:
        kayitlar += talep(p, b)
    kullanilan = {k for r in kayitlar if r["aile"] == "stok" for k in (x.split("“")[1].rstrip("”") for x in r["kaynak"])}
    kayitlar += iliski(p, kullanilan)
    eksikli = {k.adres for k in p.kolonlar if k.tur in SAYISAL and eksik_mi(k)}
    kayitlar = [olcu_eksik(r) if r["durum"] in ("denendi", "kosullu") and eksikli.intersection(r["olcu_sutunlari"]) else r for r in kayitlar]
    for r in kayitlar:
        r["karar_notlari"] = karar_notu(p, r, b)
        if r["durum"] in ("denendi", "kosullu"):
            r["olcut"], r["hedef"] = r.get("olcut", OLCUT[r["aile"]]), r.get("hedef", HEDEF[r["aile"]])
            r["guvenme"] = [*p.kayip, *r["guvenme"]]
            r["ilk"], r["ikinci"] = r["deney"]["ilk"], r["deney"]["ikinci"]
            # Bir eksik kaynak denemesi sorun azaltmaz, payı 1/zirvedir. Etki eşiği ona uygulanmaz.
            if r["aile"] != "eszaman":
                r["kosullar"].append(kapi(r.pop("etki_kapisi", "etki"), r["etki"]))
            if r["durum"] == "denendi" and not all(k["gecti"] for k in r["kosullar"]):
                r["durum"] = "kosullu"  # Az kayıt, eksik kayıt veya küçük etki: hesap gösterilir, öncelik verilmez.
    return kayitlar


def eksik_mi(k):
    """Sütunun boş, hariç veya okunamayan payı %5 veya üstünde mi. Pay, yinelenen satır düşmeden önceki tablodandır."""
    v = k.tek[1]
    return 20 * v.count(None) >= len(v)


def olcu_eksik(r):
    """Ölçüsü eksik deney aday olamaz: sonucu silinir, hazırlık kaydına döner."""
    return dict({a: r[a] for a in ("aile", "baslik", "tablo", "soru", "kaynak", "sutunlar", "olcu_sutunlari")}, durum="hazirlik", neden="Ölçü sütununun %5 veya daha çoğu eksik.", kosullar=[], eksik=["Ölçü sütunundaki boş hücrelerin değeri"])


def karar_notu(p, r, b):
    """Kaydın dayandığı sütunlarda uygulanan kararlarınız. Hesaptan ayrı durur: hücreleri baştan boş olan tabloda bu not doğmaz."""
    cikti = []
    for k in p.kolonlar:
        if k.adres in b.karar and k.adres in r["sutunlar"]:
            karar, n = b.karar[k.adres]
            if karar == "haric":  # "Yük düz" sonucu da çıkarılan hücrelerden gelebilir.
                cikti.append(f"“{k.ad}” sütununda {n} hücre hariç, şüphelileri siz çıkardınız. Toplam ve yük eksik, sonuç yanlı olabilir.")
            else:
                cikti.append(f"“{k.ad}” sütunundaki {n} şüpheli hücrenin gerçek miktar olduğu sizin beyanınızdır, veriden doğrulanmadı.")
    return cikti


def bos_neden(p):
    """Hiç kayıt üretmeyen tablo için en değerli eksik."""
    if not p.al("zaman", "gun"):
        belirsiz = [k for k in p.kolonlar if k.tur == "belirsiz" and k.soru]
        return ("Tarih sütunu belirsiz olduğu için kullanılmadı.", ["Tarih yazımının açıklığa kavuşması"]) if any("gün mü" in k.soru[1] for k in belirsiz) else ("Zaman sütunu yok. Akış, yük ve stok zaman olmadan denenemez.", ["Her kaydın tarihi, mümkünse saati"])
    return "Zaman var ama süreç, yük veya stok gösteren ikinci bir ölçü bulunamadı.", ["Süre, miktar veya ikinci bir zaman anı"]


def tarih_araligi(p):
    """Tablonun kapsadığı günler ve en ince çözünürlük."""
    z = p.al("zaman", "gun")
    anlar = [v for k in z for v in k.deger if v]
    if not anlar:
        return None
    ilk, son = min(anlar), max(anlar)
    return dict(ilk=f"{ilk:%Y-%m-%d}", son=f"{son:%Y-%m-%d}", gun=(son.date() - ilk.date()).days + 1, kayitli_gun=len({v.date() for v in next((k for k in z if k.dolu), z[0]).deger if v}), cozunurluk=max((k.cozunurluk or "gün" for k in z), key="gün saat dakika saniye".split().index))

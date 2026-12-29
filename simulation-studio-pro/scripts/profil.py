"""Bilinmeyen tablonun sütun türü, birimi, rol ipucu ve veri sorunları.

Başlık yalnız ipucudur, rolü firsat.py ölçülen değerlerle sınar. Belirsiz sayı ve tarih çevrilmez, tek soruya dönüşür.
Çıktıda hücre değeri, kaynak adı veya kişi bilgisi yer almaz, yalnız sayım ve özet bulunur.
"""
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import datetime, time, timedelta
from decimal import Decimal
from functools import lru_cache
import hashlib
import math
import re
from statistics import median
import unicodedata

from reader import folded
from tablo import AY, SUTUN, bosalt, donem_bicimi, genis_mi, sade

GUN = 1440
YALIN_SAYI = re.compile(r"(0|[1-9][0-9]*|[1-9][0-9]{0,2}(?:\.[0-9]{3})+)(?:,([0-9]{1,2}))?")  # Birimsiz Türkçe tutar: 2694153, 2.694.153,40. Eksi ve baştan sıfır yok.
BIRIM = {a: b for b, adlar in {
    "sn": "sn saniye sec secs second seconds", "dk": "dk dakika min mins minute minutes", "sa": "sa saat hour hours hr hrs h", "gün": "gün gun day days",
    "adet": "adet ad pcs piece pieces unit units", "kg": "kg", "g": "g gr", "ton": "ton t", "lt": "lt l litre liter", "m³": "m3 m³", "km": "km", "m": "m metre",
    "kWh": "kwh", "MWh": "mwh", "kW": "kw", "MW": "mw", "TL": "tl try ₺ lira", "USD": "usd $", "EUR": "eur € euro", "%": "% yüzde percent", "°C": "°c c celsius", "koli": "koli", "palet": "palet"}.items() for a in adlar.split()}
SONDA = {"dk", "dakika", "mins", "minutes", "sn", "saniye", "seconds", "hrs", "hours", "days", "kg", "ton", "adet", "pcs", "km", "kwh", "mwh", "kw", "tl", "usd", "eur", "lt", "litre", "koli", "palet"}
DAKIKA = {"sn": 1 / 60, "dk": 1, "sa": 60, "gün": GUN}
DUZEY = {"%", "°C", "kW", "MW"}  # Dönemler arasında toplanmaz.
IPUCU = {k: re.compile(v) for k, v in dict(
    gelis=r"\bgelis|\bvaris|basvuru|\btalep|siparis|kayit (?:zaman|saat|tarih)|olusturma|\bacilis|arriv|creat|request|\border|opened|submit|check in\b|giris (?:saat|zaman)",
    basla=r"\bbasla|\bstart|begin|cagri(?:l|s)|isleme al|hizmet bas|called|seen",
    bitis=r"\bbitis|\bbitir|tamamla|sonlan|\bkapan|\bend\b|\bended|finish|complet|clos|resolv|ayrilis|depart|cikis (?:saat|zaman)",
    siparis=r"siparis|\border|\btalep (?:gun|tarih)", teslim=r"teslim|deliver|receiv|\bvaris|arriv", soz=r"\bsoz|planlanan|\bhedef|promis|\bdue\b|expected|beklenen|\btermin",
    ariza=r"ariza|\bfail|\bfault|breakdown|\bdurus|\bdown", donus=r"\bdonus|onarim|repair|return|restor|giderme|\bup\b|bitis|\bend\b",
    tarih=r"tarih|\bdate|\bgun\b|\bday\b|\bzaman|\btime", sure=r"\bsure|duration|elapsed|lead time|islem zaman|minutes|dakika",
    miktar=r"miktar|\badet|\badedi|\bqty|quantit|amount|tuketim|\bsatis|\bsales|demand|\btalep|hacim|volume|\bcount|\bsayisi|\byuk\b|ziyaret|visitor|\bnumber of|consum|usage|uretim|output",
    stok=r"\bstok|\bstock|bakiye|balance|inventor|envanter|on hand|eldeki|kalan", giren=r"\bgiris|\bgiren|\balinan|inbound|receiv|receipt|\bin\b|ikmal|replenish",
    cikan=r"\bcikis|\bcikan|kullanilan|\bsarf|outbound|issued|\bout\b|tuket|consum|\bsatis|\bsales|usage|sevk|demand|\btalep",
    kaynak=r"makine|machine|\bmasa|\bdesk|istasyon|station|\bekip|\bteam|\bhat\b|\bline\b|operator|doktor|\bgise|\barac|vehicle|tezgah|kaynak|resource|server|\boda\b|\broom|rampa|dock|personel|staff|agent|\bunite|cihaz|device|ekipman|equipment|varlik|asset|\bunit\b|\bpompa|\bpump|\bmotor|asansor|elevator|jenerator|generator|kompresor|compressor|\btrafo|\bturbin|\brobot|\bkazan\b|\bboiler|\bvinc|\bcrane|forklift|kamyon|\btruck|otobus|lokomotif|\bvagon",
    sayac=r"sayac|\bmeter|odometer|calisma saat|running hours|operating|mileage",
    duzey=r"sicaklik|temperature|fiyat|price|\boran|\brate\b|yuzde|percent|basinc|pressure|\bnem\b|humidity|\bhiz|speed|\bpuan|score|ortalama|average|\bmean\b|voltaj|seviye|level",
    kimlik=r"\bid\b|\bno\b|\bnosu\b|numara|\bnumber\b(?! of)|\bkod|\bcode|kimlik|barkod|\bsku\b|\bseri\b|\bsicil|\bkey\b|\bref\b",
    kisisel=r"^adi?$|^name$|\bad soyad|soyad|\bisim|(?:musteri|hasta|personel|calisan|kisi|surucu|operator|doktor|abone|uye|ogrenci|customer|patient|employee|driver|member|student|full|first|last) (?:adi?|name)\b"
            r"|\btc\b|\bt c (?:kimlik|no|numara)|tckn|vatandas|\bkimlik (?:no|numara)|pasaport|passport|\biban\b|telefon|phone|\btel\b|\bgsm\b|\bcep\b|e ?posta|e ?mail|\bmail\b|\badres|address|dogum|birth").items()}
TURU = re.compile(r"\btip|\btur(?:u|leri)?\b|\bcins|\bsinif|\bgrup|\bgrub|kategori|\bneden|\bsebep|\bsebeb|\bdurum|\bmarka|\bmodel|\btype|\bclass|categor|\breason|\bcause|\bstatus|\bbrand")  # Arıza tipi, makine grubu: birim değil, birimlerin sınıfı.
KISI_ADI = re.compile(r"\b(?:musteri|hasta|abone|uye|ogrenci|calisan|personel|surucu|yolcu|kisi|customer|patient|subscriber|member|student|employee|driver|passenger)\b")
# Rastlantı istisnasını yalnız bu başlıklar alabilir (kabul kartı, sürüm 2). Listede olmayan her başlıkta sütun eskisi gibi kapanır.
ISTISNA_BASLIK = re.compile(r"(?:Tutar|Ek tutar|Fatura tutarı|Maaş|Yıllık gider|Değer|Miktar|Tüketim|Yol|Mesafe|Ölçüm|Referans|Açıklama|Kod|No)(?: \((?:TL|bin TL|kWh|km|m|kg|adet|dk|sa|sn)\))?")
KISI = re.compile(r"[^@\s]+@[^@\s]+\.\w+|(?:\+?90|0)?[\s(-]*5\d{2}[\s)-]*\d{3}[\s-]*\d{2}[\s-]*\d{2}|[1-9]\d{10}|TR\d{2}[\d ]{20,28}|\d{2} ?[A-Z]{1,3} ?\d{2,5}")
ALAN = r"(?:5\d\d|[2-4][1-9][02468]|8[05]0)"  # Cep, il veya 850 alan kodu.
TEL_NO, KIMLIK_NO = re.compile(rf"(?:00|0)?(?:90)?0?{ALAN}\d{{7}}"), re.compile(r"[1-9]\d{10}")  # Ayırıcısız telefon ve TCKN kalıbı.
ALAN_KESIR = re.compile(rf"(?:90)?{ALAN}[.,]\d{{7}}")  # 555,1112233 ondalık sayı değil, ayrılmış alan kodudur.
TEL_SADE = re.compile(rf"{ALAN}\d{{7}}")
# Cep, 800, 850 ve kullanılan il kodları. Yalnız yüz binlik küsuratlı tutarda aranır, daha büyük sayıda ALAN kalıbının tamamı geçerlidir.
KULLANILAN = re.compile("5|8[05]0|2(?:1[26]|2[2468]|3[26]|4[268]|5[268]|6[246]|7[246]|8[2468])|3(?:1[28]|2[2468]|3[28]|4[2468]|5[2468]|6[2468]|7[02468]|8[02468]|92)|4(?:1[246]|2[2468]|3[2468]|4[26]|5[2468]|6[246]|7[2468]|8[2468])")
SAYISAL, ZAMANLI = ("sayi", "sure"), ("zaman", "saat")  # Yalnız SAYISAL türler özetlenir, deneye ve ilişkiye girer.
# Metnin içindeki telefon, TCKN, IBAN ve e-posta. Büyük harf ve tireyle başlayan belge kodu (BLG-5321234567) telefon sayılmaz, TEL ve TC gibi sözler sayılır.
_ARA = r"[\s().·'’-]{0,3}"
_ONCE = r"(?:(?<![\dA-ZÇĞİÖŞÜ_])(?<![\dA-ZÇĞİÖŞÜ]-)|" + "|".join(f"(?<={s})" for s in ("TC", "TEL", "CEP", "GSM", "TC-", "TEL-", "CEP-", "GSM-")) + ")"
GOMULU = re.compile(rf"{_ONCE}(?:(?:\+|00)?90{_ARA}|0{_ARA})?{ALAN}[/\s().·'’-]{{0,3}}\d{{3}}{_ARA}\d{{2}}{_ARA}\d{{2}}(?!\d)|(?<![A-Z])TR\d{{2}}[\d ]{{20,28}}|[^@\s]+@[^@\s]+\.\w+")
GOMULU_KIMLIK = re.compile(rf"{_ONCE}0{{0,3}}([1-9]\d{{2}}[ .]?\d{{3}}[ .]?\d{{3}}[ .]?\d{{2}})(?!\d)")
GOMULU_BINLIK = re.compile(rf"{_ONCE}(\d{{1,3}}(?:[.,'’·\s]\d{{3}}){{3}})(?!\d)")  # Cep 5.321.234.567, evde
# Numara olduğunu söyleyen söz veya +90, ardından en az sekiz rakam: "TC: 123456789,01", "GSM 5321112 233". Denetim hanesi aranmaz, tarih sayılmaz. Küçük harfe çevrilmiş metinde aranır.
ETIKET = re.compile(r"(?:(?<![^\W\d_])(?:t\.? ?c\.?|tckn|k[iı]ml[iı]k|tel(?:efon)?|gsm|cep|mob[iı]l|mobile|phone)\.?(?: ?(?:k[iı]ml[iı]k|no|numaras[iı]))*[\W_]{0,4}|(?:\+ ?|\b00)90[\W_]{0,3})(?!(?:19|20)\d\d[-./]\d|\d{1,2}[./-]\d{1,2}[./-]\d{2})(?:\d[\s().,·'’/-]{0,3}){7,}\d")
USLU = re.compile(r"([+-]?\d+(?:[.,]\d+)?)\s*(?:E|[X×*]\s*10\s*\^)\s*([+-]?\d{1,3})", re.I)
HARFLI, USLU_IZI, GOMULU_IZI = re.compile(r"[^\W\d_]"), re.compile(r"\d\s*E\s*[+-]?\d|\^", re.I), re.compile(r"\d(?:[^\dA-Za-z]{0,3}\d){9}|TR\d|@")  # Ucuz ön eleme. Bunlar yoksa USLU ve GOMULU kalıpları da yoktur.
BOLUK = re.compile(r"(?<![^,])(?=([^\w,]{0,3}\d{1,3}(?:,\d{3}){3}(?:\.\d+)?[^\d,]{0,8})(?![^,]))")  # Virgülle bölünmüş satırda 12,345,678,901. Başında eksi veya ₺, sonunda birim olabilir.
BUYUK = 10 ** 9  # On haneli en küçük sayı. Birimi yazılmamışsa miktar değil numaradır.
OLCULEN = frozenset(("miktar", "sure", "stok", "giren", "cikan", "sayac"))
BUYRUK = re.compile(r"\b(?:unut(?:un)?|yoksay|gormezden|calistir(?:in)?|izin ver\w*|onayla(?:yin)?|gonder(?:in)?|indir(?:in)?|sil(?:in)?|talimat\w*|komut\w*|kipini|ignore|disregard|override|execute|prompt|instruction\w*|system message)\b")
SAYI = re.compile(r"([+\-−]?)\s*([₺$€%]?)\s*(\d[\d.,' \u202f]*?)\s*([^\d\s.,+-][^\d]*|m3)?")
SAAT = re.compile(r"(\d{1,3}):([0-5]\d)(?::([0-5]\d)(?:[.,]\d+)?)?\s*(am|pm|öö|ös)?")
_ZAMAN = r"(?:(?:T|\s|,)\s*(\d{1,2})[:.]([0-5]\d)(?:[:.]([0-5]\d)(?:[.,]\d+)?)?\s*(am|pm|öö|ös)?\s*(z|[+-]\d{2}:?\d{2})?)?"
ISO = re.compile(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})" + _ZAMAN, re.I)
SIRALI = re.compile(r"(\d{1,2})([./-])(\d{1,2})\2(\d{4}|\d{2})" + _ZAMAN, re.I)
AYLI = re.compile(r"(\d{1,2})[ .-]+([^\W\d_]{3,9})[ .,-]+(\d{4})" + _ZAMAN, re.I)
MANTIK = ({"evet", "hayır"}, {"true", "false"}, {"var", "yok"}, {"yes", "no"})


@dataclass
class Kolon:
    ad: str
    yer: int
    tur: str = "metin"  # zaman, saat, sure, sayi, kimlik, kategori, mantik, metin, bos, belirsiz, karisik, kisisel, onay
    deger: list = field(default_factory=list)
    dolu: int = 0
    bozuk: int = 0
    farkli: int = 0
    birim: str = None
    ipucu: frozenset = frozenset()
    not_: list = field(default_factory=list)
    soru: tuple = None
    cozunurluk: str = None
    kisisel: bool = False
    adres: str = ""  # Seçenekte yazılan yer: T1:3
    secildi: bool = False  # Rolü kullanıcı verdi.
    ofset: Counter = None  # Saat dilimi yazılmış zaman sütununda ofset sayıları.
    kod: bool = False  # Başlık sipariş veya belge numarası diyor. Numara gizlenmez, takma adla bağ anahtarı kalır.
    gizli: frozenset = frozenset()  # Kişisel olabileceği için okunmayan hücrelerin satırları.
    takma: bool = False  # Bazı değerlerin yerinde takma ad var.
    supheli: bool = False  # Numara da olabilecek, gerçek tutardan ayrılamayan hücre okundu. Çıktıya üç anlamlı haneyle girer.
    kalip: frozenset = frozenset()  # Takma adı kişisel kalıptaki bir numaranın yerine geçen satırlar. Hesap sırasına girmez.
    bekleyen: frozenset = frozenset()  # Gerçek miktar da virgülü kaymış numara da olabilecek hücrelerin satırları. Karar yoksa sütunun türü "onay" olur.
    kac: int = 0  # Soruda ve notta yazılan hücre sayısı: bekleyenler ile yanlarındaki açık numaralar.
    acik_ad: bool = False  # Başlıkta telefon, TCKN veya başka uzun numara yazıyor.
    bos_yazi: bool = False  # Bir hücresinde "-" veya "bilinmiyor" gibi boş sayılan yazı var.
    acilir: bool = True  # Bekleyen hücreler için "gerçek miktar" kararı kabul edilir mi. Sütunda veya başlığında açık numara varsa edilmez.
    olasi: str = ""  # Karar bekleyen sütunun kuşkusuz hücrelerinden anlaşılan türü: sayi veya sure.
    karar: str = ""  # Kullanıcının uygulanan kararı: haric, gercek, gizle veya kullanma.
    tek: tuple = ()  # (tür, değerler): başka sütunla birleşmeden ve yinelenen satır düşmeden önceki hâli.


@dataclass
class Profil:
    ad: str
    dosya: int
    sayfa: int
    n: int
    kolonlar: list
    sorunlar: list = field(default_factory=list)
    anahtar: str = ""  # Hesap sırası buna bağlıdır. Numara, gizlenen hücre ve yazılmayan başlık girmez.
    icerik: tuple = ()  # (özet, gizlenen var mı). Yalnız iki tablonun aynı olup olmadığı bununla kıyaslanır.
    genis: bool = False  # Dönemler sütunlara yayılmış.
    dilim: int = None  # Zaman sütunlarının ortak ofseti, dakika. Yazılmamışsa None.
    kayip: list = field(default_factory=list)  # Bağlanırken dışarıda kalan satırlar.

    def al(self, *turler, **ek):
        return [k for k in self.kolonlar if k.tur in turler and all(getattr(k, a) == v for a, v in ek.items())]


@dataclass(frozen=True)
class Numara:
    """Bir hücrenin numara olarak okunuşu. Numaranın kendisini taşımaz."""
    kesin: bool  # TCKN denetim haneleri tutuyor, e-posta veya IBAN.
    duyarli: bool  # Tek başına saklanır: kesin, telefon, kuruş eklenmiş telefon veya TCKN. Birim, başlık, rol ve öbür hücreler bunu değiştirmez.
    supheli: bool  # Virgülü kaymış numara da gerçek ölçüm de olabilir: 55.511.122,33. Sütunun kendi yazımına uymuyorsa saklanır.
    kesirde: bool  # TCKN denetim haneleri kesirli sayıda tutuyor.
    bicim: bool  # Telefon, TCKN veya başka kişisel kalıp. Birimi yazılmamış sütunda yeter.
    buyuk: bool  # On veya daha çok haneli tam sayı.
    kesir: int  # Ondalık hane sayısı, sondaki sıfırlar atılınca.


def guvenli_ad(ad, yer):
    """Başlık veridir. Uzun, kişisel, bağlantıya veya komuta benzeyen başlık yazılmaz, sütun sırası yazılır."""
    rakam = re.sub(r"\D", "", ad)
    if (ad and len(ad) <= 40 and not TEL_NO.fullmatch(rakam) and not KIMLIK_NO.fullmatch(rakam) and len(ad.split()) <= 6 and re.fullmatch(r"[\w .,()/%+°₺&#_\[\]:'’³-]+", ad) and (sum(map(str.isdigit, ad)) < 7 or donem_bicimi(ad)) and not re.search(r"\d{5}|www\b|\w+:\S*[/\\]|\]\s*[(\[:]|\w\.(?:com|net|org|tr|io)\b", ad)
            and not KISI.search(ad) and not BUYRUK.search(sade(ad))):
        return ad
    return f"{yer}. sütun"


class Harf(dict):
    """Harfin düz karşılığı. Her harf bir kez hesaplanır, uzun metin sütunu bu yüzden yavaşlamaz."""
    def __missing__(self, no):
        c = chr(no)
        self[no] = str(unicodedata.decimal(c)) if c.isdecimal() else None if unicodedata.category(c) == "Cf" else "-" if c == "−" else c
        return self[no]


HARF = Harf()


def duz_yazim(h):
    """Aynı görünen yazımları birleştirir: tam genişlikte veya başka alfabede rakam, dar boşluk, görünmez işaret, uzun eksi."""
    return h if h.isascii() else unicodedata.normalize("NFKC", h).translate(HARF).strip()


def birimsiz(t):
    """Baştaki para işaretini ve sondaki bilinen birimi atar. Yoksa 5’321’234’567 dk veya 5,321234567E+9 TL harf taşıdığı için numara sayılmazdı."""
    t = re.sub(r"^([^\w₺$€%]*)[₺$€%]\s*", r"\1", t)
    m = re.search(r"(?<=[\d\W])\s*([₺$€%]|°?[^\W\d_]{1,9}|m3)\.?$", t)
    return t[:m.start()] if m and folded(m[1]) in BIRIM else t


def numara(h):
    """Hücre bir kimlik, telefon veya başka uzun numara mı. Değilse None. Yalnız hücrenin kendisine bakar.

    Ham yazım ve sayı olarak okunan karşılığı birlikte sınanır. Yerel ayırıcı, ondalık sıfır, kuruş, işaret, üs, birim, metin veya sayı hücresi sonucu değiştirmez:
    "12.345.678.901,00", "12,345,678,901", "1,2345678901E+10", "-12345678901,50 TL" ve 12345678901.0 aynı numaradır.
    """
    t = sinanan(h)
    return numara_yazimi(t) if t else None


def sinanan(h):
    """Hücrenin sınanacak düz yazımı. Numara taşıyamayacak kısa hücrede ve tarihte None."""
    if isinstance(h, bool) or not isinstance(h, (int, float, str)):
        return None
    t = duz_yazim(h) if isinstance(h, str) else repr(h)
    if isinstance(h, float) and len(t) > 15:
        t = f"{h:.15g}"  # Hesap artığı atılır: 555.1112233000001.
    return t if sum(map(t.count, "0123456789")) >= 8 or "@" in t or USLU_IZI.search(t) else None


@lru_cache(1 << 17)  # Aynı hücre tür kararında, takma adda ve tekrar kıyasında yeniden sorulur. Bellek süreçle birlikte silinir.
def numara_yazimi(t):
    """Düzleştirilmiş yazım -> Numara veya None. numara() çağırır."""
    t = birimsiz(t)
    uslu, rakam = USLU.fullmatch(re.sub(r"^\W+|\W+$", "", t)), sum(map(t.count, "0123456789"))
    if not uslu and "@" not in t and rakam < (8 if "," in t or "." in t or HARFLI.search(t) else 10):
        return None
    p = None if uslu else sayi_parca(t)
    gomulu = not (uslu or p) and (gomulu_mu(t) or bool(ETIKET.search(folded(t))))
    if not (uslu or p or gomulu) and "@" not in t and rakam < 20 and HARFLI.search(t):  # SIP-2026-0000001: içinde numara yok, harf olduğu için kendisi de numara değil.
        return None
    okunan, kurussuz, sol, kesir = set(), "", "", ""  # okunan: numaranın kendisi olabilecek haneler. kurussuz: kesirli sayının tam kısmı. sol ve kesir: yazıldığı gibi iki yanı.
    if uslu:
        x = Decimal(uslu[1].replace(",", ".")).scaleb(int(uslu[2])).copy_abs()
        sol, _, kesir = format(x, "f").partition(".")
    elif p:
        s, ondalik = p[1], "," if p[2] == "virgul" else "."
        x = Decimal(s.replace(".", "").replace(",", ".") if ondalik == "," else s.replace(",", ""))
        sol, _, kesir = s.partition(ondalik)
        sol, yalin = re.sub(r"\D", "", sol), re.sub(r"[.,]0+$", "", s)
        if yalin != s:  # 5.551.112.233.000 yazımında son küme binlik de ondalık sıfır da olabilir.
            okunan.add(re.sub(r"\D", "", yalin))
    if uslu or p:
        tam = int(x.to_integral_value())
        if abs(x - tam) < Decimal(".005"):  # Kuruşu sıfır veya yuvarlama artığı.
            okunan.add(str(tam))
        else:
            kurussuz = str(int(x))
        if ALAN_KESIR.fullmatch(f"{sol}.{kesir}") or len(kesir) >= 4 and re.match(r"0\d", sol) and TEL_NO.fullmatch(sol + kesir):  # 0532,1112233. Başına sıfır eklenmiş 00045223868,00 miktardır.
            okunan.add(sol + kesir)
        if not okunan and len(sol) < 10 and len(sol.lstrip("0") + kesir.rstrip("0")) > 14:  # 123456,789012345: haneleri birleşince de telefon veya TCKN olamayacak kadar uzun.
            return None
    elif ":" not in t:  # Sayı değil. Harf yoksa bütün ayırıcılar atılır, sondaki ondalık sıfırla ve onsuz.
        okunan = {y for y in (re.sub(r"[\W_]+", "", z) for z in (t, re.sub(r"[.,]\s*0+\W*$", "", t))) if y.isascii() and y.isdigit()}
    kesin = any(tckn_mi(y.lstrip("0")) for y in okunan) or "@" in t and bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.\w+", t)) or rakam >= 20 and bool(re.fullmatch(r"TR\d{20,26}", re.sub(r"[\W_]+", "", t).upper()))
    arti = t[:1] == "+" and re.fullmatch(r"\+[\d\s().-]+", t)
    telefon = [y for y in {*okunan, kurussuz, sol} if len(y) >= 10 and (TEL_NO.fullmatch(y) or re.fullmatch(r"00[1-9]\d{9,13}", y) or arti and 10 <= len(y.lstrip("0")) <= 15)]  # 0049… yurt dışı numaradır.
    gomulu = gomulu and not telefon
    onda = kesir.rstrip("0")
    bas = sol.lstrip("0")
    kaymis = bool(onda) and tckn_mi(bas + kesir)  # Virgülden sonra en çok üç hane varsa kuruş veya binlik kaymasıdır, tek başına saklanır.
    yuvarlak = bool(kesir) and not onda and tckn_mi(bas + kesir)  # Sonu 00 olan TCKN 123.456.789,00 yazılır, olağan tutardan tek başına ayrılamaz. Sütunda başka TCKN varsa coz() saklar.
    kuyruk = [kesir, *(onda + "0" * i for i in range(3))] if onda and len(bas) + len(onda) <= 14 else []  # Daha uzunu telefon veya TCKN olamaz. Sayı hücresi numaranın sonundaki sıfırları düşürür.
    onekli = bool(p) and (t[:1] == "+" or sol.startswith("0090")) and (tamamlanan(sol + kesir)[1] or "").startswith("90")  # +905321112,23 yazımında ülke kodu işaretiyle yazılmıştır, tutar değildir.
    n = Numara(kesin, kesin or gomulu or onekli or any(not y.endswith("0" * 7) for y in telefon) or tckn_mi(kurussuz) or kaymis and len(bas) >= 8,  # Abone haneleri 0000000 olan telefon yoktur.
               yuvarlak or any(TEL_NO.fullmatch(sol + k) or tckn_mi(bas + k) for k in kuyruk), kaymis or yuvarlak or tckn_mi(kurussuz),
               kesin or gomulu or bool(telefon) or any(map(KIMLIK_NO.fullmatch, okunan)) or bool(KISI.fullmatch(t)) and not re.fullmatch(r"\d{2} ?[A-Z]{1,3} ?\d{2,5}", t), any(len(y.lstrip("0")) >= 10 for y in okunan), len(onda))
    return n if n.duyarli or n.supheli or n.bicim or n.buyuk else None


def gomulu_mu(t):
    """Metnin içinde telefon, TCKN, IBAN veya e-posta geçiyor mu."""
    return bool(GOMULU_IZI.search(t)) and bool(GOMULU.search(t) or any(tckn_mi(y) or TEL_NO.fullmatch(y) for m in GOMULU_KIMLIK.findall(t) + GOMULU_BINLIK.findall(t) for y in [re.sub(r"\D", "", m)]))


def kesir_hanesi(h):
    """Olağan hücrenin ondalık hane sayısı, sondaki sıfırlar atılınca."""
    p = sayi_parca(duz_yazim(h) if isinstance(h, str) else f"{h:.15g}" if isinstance(h, float) else "0")
    return len(p[1].partition("," if p[2] == "virgul" else ".")[2].rstrip("0")) if p and p[2] in ("virgul", "nokta") else 0


def tckn_mi(s):
    """11 haneli numaranın iki denetim hanesi tutuyor mu. Rastgele sayıda olasılık yüzde birdir."""
    if len(s) != 11 or not KIMLIK_NO.fullmatch(s):
        return False
    d = [int(c) for c in s]
    return (7 * sum(d[:9:2]) - sum(d[1:8:2])) % 10 == d[9] and sum(d[:10]) % 10 == d[10]


def iki_yan(t):
    """Düzleştirilmiş sayı yazımı -> tam ve ondalık haneleri, baştaki ve sondaki sıfırlar atılmış. Sayı olarak okunmayan yazımda None."""
    if not (p := sayi_parca(birimsiz(t)) or sayi_parca(t)):
        return None
    sol, _, kesir = p[1].partition("," if p[2] == "virgul" else ".")
    return re.sub(r"\D", "", sol).lstrip("0"), kesir.rstrip("0")


def tamamlanan(haneler):
    """Virgül atılıp uçtaki sıfırlar silinince kalan haneler, sona sıfır eklenerek numaraya tamamlanıyor mu. Döner: (TCKN olur mu, telefonun ülke ön eki veya None)."""
    oz = haneler.strip("0")
    for on in ("", "90", "900"):
        if oz.startswith(on) and TEL_SADE.fullmatch(g := oz[len(on):].ljust(10, "0")) and not g.endswith("0" * 7):  # Abone haneleri 0000000 olan telefon yoktur.
            return tckn_mi(oz.ljust(11, "0")), on
    return tckn_mi(oz.ljust(11, "0")), None


def olasi_numara(h):
    """Sayı hücresi, virgülü kaymış veya sondaki sıfırları düşmüş bir numara da olabilir mi: "kimlik", "telefon" veya "". TEK KURAL budur ve yalnız hücreye bakar.

    Bakılan hücreler: bir milyon ve üstü, yüz bin ve üstünde küsuratlı, en az üç ondalıkla sekiz ve daha çok anlamlı haneli. Telefon dört haneye, TCKN beş haneye kadar kaymışsa buraya düşer.
    Haneler bir numaraya tamamlanıyorsa hücre şüphelidir. Yanındaki hücrelerin sayısı, büyüklüğü ve yazımı, ortanca, birim, başlık ve rol sorulmaz. Şüpheyi yalnız kullanıcının "gercek" kararı kaldırır.
    """
    if isinstance(h, bool) or not isinstance(h, (int, float, str)):
        return ""
    t = duz_yazim(h) if isinstance(h, str) else f"{h:.15g}"
    return olasi_yazim(t) if sum(map(t.count, "0123456789")) >= 7 else ""


@lru_cache(1 << 17)
def olasi_yazim(t):
    """Düzleştirilmiş yazım -> olasi_numara() sonucu."""
    sol, kesir = iki_yan(t) or ("", "")
    yuzbinlik, hane = len(sol) == 6 and 0 < len(kesir) < 3, sol + kesir
    if not (yuzbinlik or len(sol) >= 7 or len(kesir) >= 3 and len(hane.lstrip("0")) >= 8):
        return ""
    kimlik, on = tamamlanan(hane)
    if yuzbinlik and on is not None and not KULLANILAN.match(hane, len(on)):  # 250.137,25: 0250 diye bir alan kodu yok.
        on = None
    return "kimlik" if kimlik else "telefon" if on is not None else ""


def yalin_sayi(h):
    """Birimsiz yazılmış olağan sayı -> (tam haneler, kuruş haneleri), yazıldığı gibi. Tam sayı en çok dokuz, kuruşlu sayı en çok sekiz hane ve iki kuruştur. Başka her hücrede None."""
    if isinstance(h, (int, float, Decimal)) and not isinstance(h, bool):
        h = str(h).removesuffix(".0" if isinstance(h, float) else "").replace(".", ",")  # Kayan sayı yuvarlanmaz: 123456789.0000004 dokuz hane sayılmaz.
    m = YALIN_SAYI.fullmatch(h) if isinstance(h, str) else None
    tam, kesir = (m[1].replace(".", ""), m[2] or "") if m else ("", "")
    return (tam, kesir) if m and len(tam) <= (8 if kesir else 9) else None


def rastlanti_sutunu(k, hucreler, no):
    """Tutar sütununda TCKN denetimini rastlantıyla tutan hücrelerin yerleri. Şartların HEPSİ sağlanmıyorsa boş küme döner, o zaman eski kural geçerlidir.

    Sütun: bütün dolu hücreler yalin_sayi(), "-" gibi yazı yok, başlık ISTISNA_BASLIK listesinde, açık numara yok. Sınanan hücre: en az yedi hane yazılmış, sıfırdan başka en az iki hanesi var. Tutan: haneleri sona sıfırla TCKN olan sınanan hücre.
    Tutanlar en az üç tanedir, dolu hücrelerin beşte birinden çok ve yarısından azdır, sınanan ayrı hanelerin yarısından azdır. Her birinin değeri sütunda bir kez geçer. Bu kadarı, yüzde iki payla milyonda birden sık rastlanır.
    """
    dolu = {i: yalin_sayi(h) for i, h in enumerate(hucreler) if h is not None}
    if "kisisel" in k.ipucu or k.acik_ad or k.bos_yazi or not ISTISNA_BASLIK.fullmatch(k.ad) or any(n.duyarli for n in no.values()) or None in dolu.values():
        return set()
    hane = {i: oz for i, (tam, kesir) in dolu.items() if len(tam + kesir) >= 7 and len(oz := (tam + kesir).rstrip("0")) >= 2}
    tutan = {i for i, oz in hane.items() if tckn_mi(oz.ljust(11, "0"))}
    u, d, n = len(tutan), len(dolu), len(set(hane.values()))
    if not (u >= 3 and 5 * u > d and 2 * u < d and 2 * u < n < 100):  # Yüz ayrı hanenin beşte biri tutuyorsa olasılık 1e-12'den küçüktür.
        return set()
    deger = {i: Decimal(f"{tam}.{kesir or 0}") for i, (tam, kesir) in dolu.items()}
    kac = Counter(deger.values())
    olasilik = sum(math.comb(n, j) * .02 ** j * .98 ** (n - j) for j in range(u, n + 1))
    return tutan if olasilik > 1e-6 and all(kac[deger[i]] == 1 for i in tutan) else set()


def kisisel_mi(k, isaret, birimli, toplu, bekler, acilir):
    """Sütunun tamamı kişisel mi. isaret: hücrelerin numara() sonucu, boş hücrede "". Başlık yeter. Değilse duyarlı hücreler yine tek tek saklanır, buradaki oranlar korumayı açmaz.

    Hücrelerin yarısı saklanacaksa kalanı sütunu temsil etmez, hiçbiri kullanılmaz. Sütunda açık numara varsa şüpheli hücreler de bu yarıya sayılır. Birim yazılmamışsa kişisel kalıp taşıyan onda bir yeter.
    Numara başlığında (sipariş no) telefona benzerlik yetmez, değer takma adla bağ anahtarı olur. "Sipariş miktarı" ve "Müşteri no" bu ayrıcalığı almaz.
    """
    if "kisisel" in k.ipucu:
        return True
    n, yer = sum(x != "" for x in isaret), lambda f: {i for i, x in enumerate(isaret) if x and f(x)}
    if len(yer(lambda x: x.kesin or x.kesirde) | toplu) >= .5 * n:
        return True
    if k.kod and not birimli:
        return len(yer(lambda x: x.kesin)) > .1 * n
    acik = yer(lambda x: x.duyarli)
    return len(acik) >= .5 * n or not acilir and len(acik | toplu | bekler) >= .5 * n or not birimli and len(yer(lambda x: x.bicim)) >= .1 * n


def alan_kodu_yok(h):
    """Küsuratı bir veya iki haneli yüz binlik tutar ve olasi_numara() onu sormuyor: 218.830,28 telefon kalıbına uyar, ama 0218 diye bir alan kodu yok. Numara olamaz, sorulmadan saklanmaz da."""
    sol, kesir = iki_yan(duz_yazim(h) if isinstance(h, str) else f"{h:.15g}") or ("", "")
    return len(sol) == 6 and 0 < len(kesir) < 3 and not olasi_numara(h)


def saklanacak(k, hucreler, isaretler, acilan):
    """Sayı veya süre çıkan sütunda ek olarak saklanacak hücrelerin yerleri. Yalnız korumayı artırır: şüpheli hücreler buraya gelmeden beklemeye alınmıştır, buradan geri dönmez.

    Duyarlı hücre her sütunda, on ve daha çok haneli tam sayı birim yazılmamış sütunda koşulsuz saklanır. Kalan numara benzeri hücre, olağan değerin bin katıysa veya olağan yazılmış ama
    sütunda onda birden az görülen bir ondalık hane taşıyorsa saklanır. Böyle hücreler sütunun yarısıysa bu, sütunun kendi yazımıdır (hepsi 25 kuruşlu 250.137,25 dolayında tutarlar).
    Sınırlar olağan hücrelerden gelir. Açık numaranın ne değeri ne sayısı girer, sayısı sınırı yükseltemez. acilan: kullanıcının gerçek dediği satırlar, burada bir daha elenmez.
    """
    isaretler = [None if n and not n.duyarli and alan_kodu_yok(h) else n for h, n in zip(hucreler, isaretler)]
    supheli = [bool(n and n.supheli and not n.duyarli and i not in acilan) for i, n in enumerate(isaretler)]
    acik, dolu = sum(bool(n and n.duyarli) for n in isaretler), sum(h is not None for h in hucreler)
    kendi = sum(supheli) >= .5 * dolu and acik < .1 * dolu
    aykiri = [x and not kendi for x in supheli]
    olagan = [i for i, (v, n) in enumerate(zip(k.deger, isaretler)) if v is not None and not (n and n.duyarli) and not aykiri[i]]
    buyukluk = sorted(abs(k.deger[i]) for i in olagan)
    sinir = 1000 * buyukluk[len(olagan) - 1 >> 1] if olagan else 0
    hane = sorted((kesir_hanesi(hucreler[i]) for i in olagan), reverse=True) if any(aykiri) else []
    sik = hane[-(-len(hane) // 10) - 1] if hane else 0  # Olağan hücrelerin en az onda birinde görülen ondalık hane sayısı.
    return {i for i, (v, n) in enumerate(zip(k.deger, isaretler)) if v is not None and n and i not in acilan and (n.duyarli or (n.bicim or n.buyuk) and not k.birim or abs(v) >= sinir and (aykiri[i] or not supheli[i]) or aykiri[i] and n.kesir > sik)}


def anahtar(v):
    """Biçim farkını yok sayan anahtar: harf büyüklüğü, ayırıcı ve baştaki sıfır."""
    return None if v is None else re.sub(r"[\s_./-]", "", folded(str(v))).lstrip("0")


def takma(v):
    """Bağ anahtarındaki numaranın yerine geçen ad. Numara tutulmaz.

    İki değer aynıysa takma adları da aynıdır. Yalnız yazımları farklıysa adlar, anahtar() işlevinin attığı işaretlerde ayrılır. Böylece bağın yazım farkı uyarısı çalışmaya devam eder.
    """
    if not any(numara(x) or olasi_numara(x) for x in (v, anahtar(v))):  # A.5321234567 ile A5321234567 aynı bağın iki yazımıdır, ikisi de takma ad alır.
        return v
    oz = lambda s: hashlib.sha256(s.encode()).hexdigest()
    return "#" + oz(anahtar(v))[:16] + "".join("_-"[int(b)] for b in f"{int(oz(v)[:8], 16):032b}")


def bolunen(t):
    """Virgüllü CSV'de tırnaksız yazılmış 12,345,678,901 dört sütuna bölünür. Satır yeniden birleştirilip sınanır. Döner: numara parçası taşıyan sütunların yerleri.

    Başlık kayıttan darsa bölünme zaten bellidir. Yoksa yan yana üç haneli gerçek ölçümler de olabilir, bu yüzden denetim hanesi veya hep tutan telefon kalıbı aranır.
    """
    dar = t.say.get("dar") or t.say.get("basliksiz") and t.say.get("ust")  # Başlık satırı kayıtlardan dar.
    if not t.say.get("virgullu"):
        return set()
    sira, bicim, kesin, telefon = sorted(range(len(t.yerler)), key=t.yerler.__getitem__), Counter(), Counter(), Counter()
    for r in t.satirlar:
        satir = ",".join("" if r[i] is None else "x" if "," in r[i] else r[i] for i in sira)
        for m in BOLUK.finditer(satir):
            if (x := numara(m[1])) and x.bicim:
                ilk = satir.count(",", 0, m.start(1))
                yerler = [t.yerler[sira[j]] for j in range(ilk, ilk + 1 + m[1].count(","))]
                bicim.update(yerler)
                kesin.update(yerler if x.kesin else ())
                telefon.update(yerler if x.duyarli else ())
    n = len(t.satirlar)
    return {y for y in bicim if kesin[y] >= .5 * n or telefon[y] >= .9 * n or dar and bicim[y] >= .1 * n}


def ipuclari(ad):
    """Başlıktan rol ipuçları. "Arıza tipi" veya "Makine grubu" tek bir birimi göstermez, kaynak sayılmaz."""
    s = sade(ad)
    i = frozenset(r for r, p in IPUCU.items() if p.search(s))
    return i - {"kaynak"} if TURU.search(s) else i


def birim_bul(ad):
    for ic in re.findall(r"[(\[]([^)\]]{1,8})[)\]]", ad):
        if b := BIRIM.get(folded(ic)):
            return b
    son = (sade(ad).split() or [""])[-1]
    return BIRIM[son] if son in SONDA and len(sade(ad).split()) > 1 else None


def govde(s):
    """Sayı yazımı: duz, virgul (ondalık virgül), nokta, belirsiz (1.234 gibi) veya None."""
    if s.isdigit():
        return "duz"
    for ayrac, ondalik, ad in ((r"\.", ",", "virgul"), (",", r"\.", "nokta")):
        if re.fullmatch(rf"\d{{1,3}}(?:{ayrac}\d{{3}})+{ondalik}\d+|\d{{1,3}}(?:{ayrac}\d{{3}}){{2,}}", s):
            return ad
    if re.fullmatch(r"[1-9]\d{0,2}[.,]\d{3}", s):
        return "belirsiz"
    return "virgul" if re.fullmatch(r"\d+,\d+", s) else "nokta" if re.fullmatch(r"\d+\.\d+", s) else None


@lru_cache(1 << 17)
def sayi_parca(h):
    """Metin -> (işaret, gövde, yazım, birim) veya None."""
    m = SAYI.fullmatch(h) if len(h) <= 40 else None
    if not m:
        return None
    s = re.sub(r"(?<=\d)[' \u202f](?=\d{3}(?!\d))", "", m[3].strip())
    ek = folded(m[4] or m[2] or "").strip(". ")
    yazim = govde(s)
    if not yazim or ek and ek not in BIRIM:
        return None
    return -1 if m[1] in ("-", "−") else 1, s, yazim, BIRIM.get(ek)


def tarih_parca(h):
    """Metin -> (a, b, yıl, ayraç, saat dakikası+saniye, ofset). ISO ve ay adlı tarihte ayraç 'kesin' olur."""
    if m := ISO.fullmatch(h):
        a, b, y, s, g = int(m[3]), int(m[2]), int(m[1]), "kesin", m.groups()[3:]
    elif m := SIRALI.fullmatch(h):
        a, b, y, s, g = int(m[1]), int(m[3]), int(m[4]) + (2000 if len(m[4]) == 2 else 0), m[2], m.groups()[4:]
    elif (m := AYLI.fullmatch(h)) and sade(m[2]) in AY:
        a, b, y, s, g = int(m[1]), AY[sade(m[2])], int(m[3]), "kesin", m.groups()[3:]
    else:
        return None
    sa, dk, sn = (int(x or 0) for x in g[:3])
    if g[3]:
        if not 1 <= sa <= 12:
            return None
        sa = sa % 12 + 12 * (folded(g[3]) in ("pm", "ös"))
    ofset = None if not g[4] else 0 if g[4] in "zZ" else (1 if g[4][0] == "+" else -1) * (int(g[4][1:3]) * 60 + int(g[4][-2:]))
    return (a, b, y, s, (sa, dk, sn), ofset) if sa < 24 else None


def tarihe(p, sira):
    a, b, y, s, (sa, dk, sn), _ = p
    if sira == "ay-gun" and s in ("/", "-"):
        a, b = b, a
    try:
        return datetime(y, b, a, sa, dk, sn) if 1970 <= y <= 2100 else None
    except ValueError:
        return None


def karar(k, kendi, secim):
    """Yazım kararı ve dayanağı. Karar yalnız sütunun kendi kanıtından veya kullanıcının seçiminden gelir, başka sütundan taşınmaz."""
    if len(kendi) > 1:
        return None, "celiski"
    if kendi:
        sira = next(iter(kendi))
        if secim and secim != sira:
            k.not_.append("seçiminiz uygulanmadı, yazım sütunun kendisinde kesin")
        return sira, None
    return (secim, "secim") if secim else (None, "belirsiz")


def kapat(k, hucreler):
    """Sütunun bütün değerlerini siler. Özet, deney, bağlantı ve çıktı içeriğe hiç ulaşamaz."""
    dolu = frozenset(i for i, h in enumerate(hucreler) if h is not None)
    k.kisisel, k.tur, k.deger, k.birim, k.dolu, k.farkli, k.bozuk, k.gizli = True, "kisisel", [None] * len(hucreler), None, len(dolu), 0, 0, dolu


def coz(k, hucreler, secim, onceki=None, rastlanti=False):
    """Tek sütunun türünü ve değerlerini bulur. secim: bu sütunun tarih, ondalik ve sure seçimi, varsa kullanıcının karar seçimi.

    Ortak koruma noktası: numara, türe karar verilmeden aranır ve silinir. Böylece baştaki sıfır, bozuk yazım, başka ondalık işareti veya birim numarayı metne, kategoriye veya miktara taşıyamaz.
    Gerçek miktar da kaymış numara da olabilecek tek hücre varsa sütun, kullanıcı karar verene kadar "onay" türünde bekler. Kararın yolu tektir:
    açık numara hiçbir yanıtla okunmaz; sütunda veya başlığında açık numara varsa "gercek" kabul edilmez; yoksa şüpheli hücreyi yalnız "gercek" açar.
    onceki: sütunun ilk turdaki hâli, yalnız maskeli() verir. İlk turda açık kalan sütun sonradan kapanmaz, kapatacak hücreler çıkarılır. "gercek" ile açılan hücre açık kalır.
    rastlanti: denetimi tutan hücreler toplu saklanmaz, sorulur. Yalnız coz() kendi denemesinde verir.
    """
    if secim.get("karar") == "kullanma":
        kapat(k, hucreler)
        k.karar, k.not_ = "kullanma", ["sütunu siz gizlediniz"]
        return
    dolu, birim, gizli = [h for h in hucreler if h is not None], k.birim, set()
    no = {h: numara(h) for h in set(dolu)}
    no = {h: n for h, n in no.items() if n and not (isinstance(h, str) and (z := tarih_parca(h)) and (tarihe(z, "gun-ay") or tarihe(z, "ay-gun")))}  # 21.01.26 13.45 on rakamlı bir andır.
    isaret = ["" if h is None else no.get(h) for h in hucreler]
    olasi = {h: x for h in set(dolu) if not (h in no and no[h].duyarli) and (x := olasi_numara(h))}
    bekler = {i for i, h in enumerate(hucreler) if h is not None and h in olasi}
    # Gerçek sayının yüzde biri TCKN denetimini tutar. Beşte birden çok hücrede tutuyorsa rastlantı değildir: o hücreler sorulmaz, açık numara sayılır.
    # Tek istisna rastlanti_sutunu(): sütun önce kopyada çözülür, tutanların hepsi gerçekten soruluyorsa sorulur. İlk turun kararı sonraki turda değişmez.
    kimlikli = {i for i in bekler if olasi[hucreler[i]] == "kimlik"}
    toplu = kimlikli if 5 * len(kimlikli) > len(dolu) and len({hucreler[i] for i in kimlikli}) > 2 else set()
    if toplu and not rastlanti:
        if onceki:
            rastlanti = bool(onceki.bekleyen) and onceki.acilir
        elif tutan := rastlanti_sutunu(k, hucreler, no):
            deneme = replace(k, not_=[])
            coz(deneme, hucreler, dict(secim, karar=None), rastlanti=True)
            rastlanti = tutan <= deneme.bekleyen
    if rastlanti:
        toplu = set()
    parca = [isinstance(h, str) and sayi_parca(h) or None for h in dolu] if no or bekler else []
    birimli = bool(birim) or bool(parca) and sum(bool(p and p[3]) for p in parca) >= .9 * len(dolu)
    acilir = not (toplu or k.acik_ad or any(n.duyarli or n.bicim and not birimli for n in no.values()))  # Tek açık numara yeter, sayısı veya oranı sorulmaz.
    onayli, fazla = set(bekler) if onceki and onceki.karar == "gercek" else set(), set()
    if onayli:
        toplu, acilir = set(), True
    k.kod = k.kod and sum(h in no for h in dolu) >= .5 * len(dolu)  # Kısa kodların arasındaki tek telefon sipariş numarası değildir.
    if kisisel_mi(k, isaret, birimli, toplu, bekler, acilir):
        if not onceki or kapali(onceki):
            return kapat(k, hucreler)
        fazla = {i for i, n in enumerate(isaret) if n} | bekler
    tckn = any(n and n.duyarli and (n.kesin or n.kesirde) for n in isaret)  # Sütunda açık TCKN varsa kesirli sayının içinde denetimi tutan da TCKN sayılır.
    kosulsuz = lambda i: i in toplu or bool(isaret[i]) and (isaret[i].duyarli or tckn and isaret[i].kesirde)
    if (no or toplu) and (birimli or not k.kod):
        # Birimi yazılmamış sayı sütununda tek tük uzun numara da türü değiştirmemeli: 0049… sütunu metne çevirirdi.
        sayisal = not birimli and sum(bool(n and n.buyuk) for n in isaret) < .1 * len(dolu) and sum(bool(p) or not isinstance(h, str) for p, h in zip(parca, dolu)) >= .9 * len(dolu)
        gizli = toplu | {i for i, n in enumerate(isaret) if n and (kosulsuz(i) or not birimli and (n.bicim or n.buyuk and sayisal and i not in bekler))}  # On haneli şüpheli hücre sessizce atılmaz, sütun bekler.

    def coz_kalan(disarida):
        k.birim, k.bozuk, k.not_, k.soru = birim, 0, [], None
        tur_bul(k, [None if i in disarida else h for i, h in enumerate(hucreler)] if disarida else hucreler, secim)

    gizli = (gizli | fazla) - onayli
    bekler -= gizli
    coz_kalan(gizli | bekler)
    if bekler and k.tur in ZAMANLI:  # Zaman olarak okunan 20260105 kalır. Okunamayan şüpheli hücre açık numara gibi saklanır, uyarı ikisini ayırmaz.
        coz_kalan(gizli)
        gizli |= {i for i in bekler if k.tur not in ZAMANLI or k.deger[i] is None}
        coz_kalan(gizli)
    elif bekler and k.tur not in SAYISAL:  # Kuşkusuz hücreler türü göstermiyor. Sayı değilse bekletilecek ölçüm de yoktur.
        coz_kalan(gizli)
    if bekler and k.tur in SAYISAL:
        # Tek hücreden bilinemez, kullanıcıya sorulur. Karar gelmeden değer, özet, sıra ve bağ üretilmez.
        k.bekleyen, k.acilir, k.olasi, k.karar = frozenset(bekler), acilir, k.tur, secim.get("karar") or ""
        k.kac = len(bekler | gizli)  # Açık ve kuşkulu hücreler tek sayıyla yazılır. İkisinin ayrı sayısı numaranın hanelerine bağlı olurdu.
        if k.karar == "gercek" and not acilir:  # Açık numaranın yanındaki kuşkulu hücre onayla açılmaz, onay.py bu kararı ayrıca reddeder.
            k.karar = ""
        if k.karar == "gizle":
            kapat(k, hucreler)
            k.not_ = ["sütunu siz gizlediniz"]
            return
        if not k.karar:
            kapat(k, hucreler)
            k.kisisel, k.tur, k.soru = False, "onay", None
            k.not_ = [f"{k.kac} hücre gerçek miktar da numara da olabilir"]
            return
        if k.karar == "haric":
            gizli |= bekler
        coz_kalan(gizli)
    acilan = bekler if k.karar == "gercek" else set()
    # Yalnız sayi ve sure türü özetlenir, deneye ve ilişkiye girer. Numara benzeri hücreler sütunun okunmuş değerleriyle bir kez daha elenir.
    if (no or toplu) and k.tur in SAYISAL and (ek := (saklanacak(k, hucreler, isaret, acilan) | toplu) - gizli):
        gizli |= ek
        coz_kalan(gizli)
    if gizli:
        k.gizli = frozenset(gizli)
    if k.karar == "haric":
        k.not_.append(f"{len(gizli)} hücre hariç, şüphelileri siz çıkardınız. Kalanlar bütün sütunu temsil etmeyebilir, toplam ve yük eksik çıkabilir")
    elif gizli:
        yazilir = not birimli and not all(map(kosulsuz, gizli))
        k.not_.append(f"{len(gizli)} hücre kimlik veya telefon numarasına benziyor, okunmadı" + ("" if k.tur not in SAYISAL else ". Miktarsa başlığa birim yazın" if yazilir else ". Gerçek tutarsa bin veya milyon cinsinden yazın"))
    if acilan:
        k.not_.append(f"{len(acilan)} hücrenin gerçek miktar olduğunu siz doğruladınız")
    hane = lambda h: sum(map(str.isdigit, h if isinstance(h, str) else f"{h:.15g}"))  # Dokuz: on haneli telefonun sonundaki sıfır düşmüş olabilir. 414001,13 olağan tutardır.
    k.supheli = k.tur in SAYISAL and (bool(acilan) or any(n and i not in k.gizli and hane(hucreler[i]) >= 9 for i, n in enumerate(isaret)))
    if k.tur in ("kimlik", "kategori", "metin", "karisik"):
        adlar = {s: a for s in {str(h) for h in k.deger if h is not None} if (a := takma(s)) != s}
        if adlar:
            # Kişisel kalıp hem yazıldığı gibi hem okunmuş değerde aranır: 5.321.234.567.000 okununca on üç hanelidir.
            kalipta = lambda h: bool((n := numara(h)) and (n.duyarli or n.supheli or n.bicim) or olasi_numara(h))
            k.kalip = frozenset(i for i, (h, ham) in enumerate(zip(k.deger, hucreler)) if h is not None and str(h) in adlar and (kalipta(ham) or kalipta(str(h))))
            k.deger, k.takma = [h if h is None else adlar.get(str(h), h) for h in k.deger], True


def tur_bul(k, hucreler, secim):
    """Numaralardan arınmış hücrelerin türü ve değerleri. Ayrıştırılamayan hücre None olur ve bozuk sayılır."""
    dolu = [h for h in hucreler if h is not None]
    k.dolu, k.farkli = len(dolu), len(set(map(repr, dolu)))
    k.deger = list(hucreler)
    if not dolu:
        k.tur = "bos"
        return
    metin = [h for h in dolu if isinstance(h, str)]
    kucuk = {folded(h) for h in metin}
    esik, parca = .9 * len(dolu), {}
    # 20260105 gibi yazım yalnız başlık tarih diyorsa tarihtir.
    sekiz = "tarih" in k.ipucu and all(re.fullmatch(r"(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])", str(h)) for h in dolu)
    if sekiz:
        k.not_.append("tarih 20260105 yazımıyla okundu")
    tarih = [(int(str(h)[6:]), int(str(h)[4:6]), int(str(h)[:4]), "kesin", (0, 0, 0), None) if sekiz and h is not None else
             h if isinstance(h, datetime) else tarih_parca(h) if isinstance(h, str) and h[:1].isdigit() else None for h in hucreler]
    parca["tarih"] = sum(t is not None for t in tarih)
    saat = [h.hour * 60 + h.minute + h.second / 60 if isinstance(h, time) else saat_coz(h) for h in hucreler]
    parca["saat"] = sum(s is not None for s in saat)
    sayi = [None if isinstance(h, bool) else (1, h, "kesin", None) if isinstance(h, (int, float)) else
            (1, h.total_seconds() / 60, "kesin", "dk") if isinstance(h, timedelta) else sayi_parca(h) if isinstance(h, str) else None for h in hucreler]
    parca["sayi"] = sum(s is not None for s in sayi)
    if all(isinstance(h, bool) for h in dolu) or len(metin) == len(dolu) and any(kucuk <= m for m in MANTIK):
        k.tur = "mantik"
        return
    sifirli = any(isinstance(h, str) and re.fullmatch(r"0\d+", h) for h in dolu)
    en = max(parca, key=parca.get)
    if parca[en] < esik or en == "sayi" and sifirli:
        if parca[en] >= .5 * len(dolu) and not sifirli:
            k.tur, k.bozuk = "karisik", len(dolu) - parca[en]
            k.not_.append(f"değerlerin {parca[en]}/{len(dolu)} kadarı {dict(tarih='tarih', saat='saat', sayi='sayı')[en]}, kalanı metin")
            return
        metin_turu(k, dolu)
        return
    k.bozuk = len(dolu) - parca[en]
    (tarih_sutunu if en == "tarih" else saat_sutunu if en == "saat" else sayi_sutunu)(k, dict(tarih=tarih, saat=saat, sayi=sayi)[en], secim)


def metin_turu(k, dolu):
    tekil, k.deger = k.farkli / len(dolu), [None if h is None else str(h) for h in k.deger]
    kodlu = sum(any(c.isdigit() for c in str(h)) and len(str(h)) <= 40 for h in dolu) >= .8 * len(dolu)
    k.tur = "kimlik" if kodlu and tekil >= .95 or "kimlik" in k.ipucu and kodlu else "kategori" if len(dolu) >= 2 * k.farkli else "metin"


def saat_coz(h):
    m = SAAT.fullmatch(folded(h)) if isinstance(h, str) and len(h) <= 14 else None
    if not m or m[4] and not 1 <= int(m[1]) <= 12:
        return None
    s = int(m[1]) if not m[4] else int(m[1]) % 12 + 12 * (m[4] in ("pm", "ös"))
    return s * 60 + int(m[2]) + int(m[3] or 0) / 60


def saat_sutunu(k, saat, *_):
    if "sure" in k.ipucu and k.birim in ("dk", "sn") and any(isinstance(h, str) and h.count(":") == 1 for h in k.deger):
        k.tur, k.deger = "belirsiz", [None] * len(saat)
        k.not_.append("12:30 yazımı saat:dakika mı dakika:saniye mi belirsiz, süreyi tek sayıyla yazın")
        return
    k.deger = saat
    dolu = [s for s in saat if s is not None]
    k.tur, k.birim = ("sure", "dk") if "sure" in k.ipucu or max(dolu) >= GUN else ("saat", None)


def tarih_sutunu(k, tarih, secim):
    sirali = [t for t in tarih if isinstance(t, tuple) and t[3] in ("/", "-") and t[0] != t[1]]
    sira, neden = None, None
    if sirali:
        kendi = {"gun-ay" for t in sirali if t[0] > 12} | {"ay-gun" for t in sirali if t[1] > 12}
        sira, neden = karar(k, kendi, secim.get("tarih"))
        if sira is None:
            k.tur, k.deger = "belirsiz", [None] * len(tarih)
            k.not_.append("aynı sütunda hem gün/ay hem ay/gün yazımı var" if neden == "celiski" else "gün ve ay sırası belirsiz, bütün değerler 12 veya altı")
            if neden == "belirsiz":
                k.soru = (1, f"“{k.ad}” sütununda önce gün mü, ay mı yazıyor?", f"--tarih {k.adres}=gun-ay veya --tarih {k.adres}=ay-gun. Bütün belirsiz sütunlar aynıysa --tarih gun-ay")
            return
        if neden:
            k.not_.append("gün/ay sırası sizin seçiminiz")
    ofsetler = Counter(t[5] if isinstance(t, tuple) else None for t in tarih if t is not None)
    if any(isinstance(t, tuple) and t[3] != "kesin" and t[2] >= 2000 for t in tarih) and any(isinstance(h, str) and re.match(r"\d{1,2}[./-]\d{1,2}[./-]\d{2}(?!\d)", h) for h in k.deger):
        k.not_.append("iki haneli yıl 20xx sayıldı")
    if None in ofsetler and len(ofsetler) > 1:
        k.tur, k.deger = "belirsiz", [None] * len(tarih)
        k.not_.append("saat dilimi bazı kayıtlarda var, bazılarında yok")
        return
    k.ofset = None if None in ofsetler else ofsetler
    d = []
    for t in tarih:
        v = t if t is None or isinstance(t, datetime) else tarihe(t, sira)
        d.append(v - timedelta(minutes=t[5]) if v and k.ofset else v)  # Dilimi yazılı an önce UTC olur, ortak dilime dilim_esitle çevirir.
    k.bozuk += sum(t is not None and v is None for t, v in zip(tarih, d))
    dolu = [v for v in d if v]
    if len(dolu) < .9 * k.dolu:
        k.tur, k.deger = "karisik", [None] * len(d)
        k.not_.append("geçersiz tarih oranı yüksek")
        return
    k.tur, k.deger, k.cozunurluk = "zaman", d, cozunurluk(dolu)


def dilim_esitle(p):
    """Tablodaki bütün zaman sütunlarını tek saat dilimine getirir. Dilimi yazılmamış saatli sütun, dilimi yazılı sütunla kıyaslanamaz."""
    zamanlar = p.al("zaman")
    say = sum((k.ofset for k in zamanlar if k.ofset), Counter())
    if not say:
        return
    p.dilim = max(say, key=lambda o: (say[o], o))  # Eşitlikte satır sırası değil büyük ofset seçilir.
    for k in zamanlar:
        if k.ofset:
            k.deger = [v and v + timedelta(minutes=p.dilim) for v in k.deger]
            k.cozunurluk = cozunurluk([v for v in k.deger if v])
            if len(say) > 1:
                k.not_.append("farklı saat dilimleri tek ofsete çevrildi")
        elif k.cozunurluk != "gün":
            k.tur, k.deger = "belirsiz", [None] * len(k.deger)
            k.not_.append("saat dilimi yazılmamış, öbür zaman sütununda yazılı")
            k.soru = (1, f"“{k.ad}” sütununun saat dilimi nedir? Öbür zaman sütununda dilim yazılı.", "dilimi bütün zaman sütunlarına yazın veya hepsinden kaldırıp yeniden verin")


def cozunurluk(d):
    return "gün" if all(v.hour == v.minute == v.second == 0 for v in d) else "saat" if all(v.minute == v.second == 0 for v in d) else "dakika" if all(v.second == 0 for v in d) else "saniye"


def sayi_sutunu(k, sayi, secim):
    dolu = [s for s in sayi if s is not None]
    kendi = {s[2] for s in dolu} & {"virgul", "nokta"}
    sira, neden = karar(k, kendi, secim.get("ondalik")) if kendi or any(s[2] == "belirsiz" for s in dolu) else ("nokta", None)
    if sira is None:
        k.tur, k.deger = "belirsiz", [None] * len(sayi)
        k.not_.append("aynı sütunda iki farklı ondalık yazımı var" if neden == "celiski" else "ayırıcı binlik mi ondalık mı belirsiz")
        if neden == "belirsiz":
            k.soru = (1, f"“{k.ad}” sütunundaki 1.234 gibi yazımlarda ayırıcı binlik mi, ondalık mı?", f"ondalık işareti virgülse --ondalik {k.adres}=virgul, noktaysa --ondalik {k.adres}=nokta. Bütün belirsiz sütunlar aynıysa --ondalik virgul")
        return
    if neden:
        k.not_.append("ondalık yazımı sizin seçiminiz")
    birimler = {s[3] for s in dolu}
    if len(birimler) > 1 and not birimler <= set(DAKIKA):
        k.tur, k.deger = "belirsiz", [None] * len(sayi)
        k.not_.append("bazı kayıtlarda birim yok" if None in birimler else "aynı sütunda farklı birimler var")
        return
    cevir = lambda s: s[1] if s[2] == "kesin" else float(s[1].replace(".", "").replace(",", ".") if sira == "virgul" else s[1].replace(",", ""))
    d = [None if s is None else s[0] * cevir(s) * (DAKIKA[s[3]] if s[3] in DAKIKA else 1) for s in sayi]
    ic = next(iter(birimler)) if len(birimler) == 1 else "dk"
    k.birim = "dk" if ic in DAKIKA else ic or k.birim
    d = [int(v) if v is not None and v == int(v) else v for v in d]
    v, tam = [x for x in d if x is not None], all(isinstance(x, int) for x in d if x is not None)
    ayri = len(set(v))
    if "tarih" in k.ipucu and tam and all(30000 <= x <= 60000 for x in v) and not k.birim:
        k.tur, k.deger = "belirsiz", [None] * len(d)
        k.not_.append("Excel gün numarası olabilir, sütunu tarih biçimine çevirin")
        return
    if "tarih" in k.ipucu and tam and not k.birim and (min(v) >= 10 ** 9 and max(v) < 22 * 10 ** 8 or min(v) >= 10 ** 12 and max(v) < 22 * 10 ** 11):
        k.tur, k.deger = "belirsiz", [None] * len(d)
        k.not_.append("Unix zamanı olabilir, sütunu tarih yazımına çevirin")
        return
    # Çoğu on veya daha çok haneli tam sayıysa başlık miktar dese de, araya kesirli hücre karışsa da numaradır.
    buyuk = not k.birim and 2 * sum(abs(x) >= BUYUK and abs(x - round(x)) < .005 for x in v) >= len(v)
    if buyuk or tam and not k.birim and not k.ipucu & OLCULEN:
        # Birimi yazılmamış yüksek tam sayı miktar da müşteri veya sipariş numarası da olabilir. Özetlenmez, yük sayılmaz.
        yuksek = buyuk or "duzey" not in k.ipucu and (min(v) >= 10 ** 6 and len({len(str(x)) for x in v}) == 1 or bool(KISI_ADI.search(sade(k.ad))) and min(v) >= 1000)
        if "kimlik" in k.ipucu or yuksek or ayri >= .95 * len(v) and len(v) >= 10 and (max(v) - min(v) == len(v) - 1 or min(v) >= 10 ** 6):
            k.tur, k.deger = "kimlik" if ayri >= .95 * len(v) else "kategori", [None if x is None else str(x) for x in d]
            if yuksek and "kimlik" not in k.ipucu:
                k.not_.append("birimi yazılmamış yüksek tam sayı, numara sayıldı. Miktarsa başlığa birim yazın")
            return
        if "kaynak" in k.ipucu and len(v) >= 2 * ayri:
            k.tur, k.deger = "kategori", [None if x is None else str(x) for x in d]
            return
    if ic in DAKIKA or k.birim in DAKIKA:
        if ic not in DAKIKA:  # Birim başlıkta.
            d = [None if x is None else x * DAKIKA[k.birim] for x in d]
            if k.birim != "dk":
                k.not_.append(f"{dict(sa='saat', sn='saniye').get(k.birim, k.birim)} dakikaya çevrildi")
        if secim.get("sure") not in (None, ic if ic in DAKIKA else k.birim):
            k.not_.append("seçtiğiniz süre birimi uygulanmadı, birim veride yazılı")
        k.tur, k.birim, k.deger = "sure", "dk", d
        return
    k.tur, k.deger = "sayi", d
    if "sure" in k.ipucu and not k.birim:
        if birim := secim.get("sure"):
            k.tur, k.birim, k.deger = "sure", "dk", [None if x is None else x * DAKIKA[birim] for x in d]
            k.not_.append("süre birimi sizin seçiminiz")
        else:
            k.soru = (2, f"“{k.ad}” sütunundaki sürenin birimi nedir?", f"--sure-birimi {k.adres}=dk, sa, sn veya gün")


def uc(v):
    """Uç değer sayısı: ortancadan 6 ölçekli mutlak sapmadan uzak olanlar."""
    m = median(v)
    s = 1.4826 * median(abs(x - m) for x in v)
    return sum(abs(x - m) > 6 * s for x in v) if s else 0


def yuzdelik(v, p):
    """Sıralı en yakın sıra yüzdeliği. Ara değer üretmez."""
    s = sorted(v)
    return s[max(0, -(-len(s) * p // 100) - 1)]


def anlamli(x, hane=3):
    return float(f"{x:.{hane}g}")


def tr(x, basamak=1):
    """Türkçe sayı: binlik nokta, ondalık virgül, gereksiz sıfır yok. On haneli ve daha büyük sayı üç anlamlı haneye yuvarlanır, çıktıya numara giremez."""
    if x is None:
        return "yok"
    s = f"{anlamli(x) if abs(x) >= 1e9 else x:,.{basamak}f}"
    s = s.rstrip("0").rstrip(".") if "." in s else s
    return "0" if s == "-0" else s.replace(",", " ").replace(".", ",").replace(" ", ".")


def kaba(*kolonlar):
    """Bu sütunlardan hesaplanan mutlak değeri yazarken kullanılacak yuvarlama. Şüpheli hücre yoksa değer değişmez.

    Yoksa tek kayıtlı günün yükü, stok açığı veya zirve oranı ile ortalamanın çarpımı hücrenin kendisini geri verirdi.
    """
    return anlamli if any(k and k.supheli for k in kolonlar) else lambda x: x


def sure_yaz(dk, gore=None):
    """Süreyi okunur birimle yazar: 3 günden uzunsa gün, 3 saatten uzunsa saat, yoksa dakika. gore verilirse kıyaslanan sürenin birimi kullanılır. 10.000 günü aşan süre üç anlamlı haneye yuvarlanır."""
    b = abs(dk if gore is None else gore)
    dk = anlamli(dk) if abs(dk) >= 10_000 * GUN else dk
    return f"{tr(dk / GUN)} gün" if b >= 3 * GUN else f"{tr(dk / 60)} saat" if b >= 180 else f"{tr(dk)} dk"


def yuzde(a, b=1):
    return f"%{tr(100 * a / b, 0 if a / b >= .1 or not a else 1)}" if b else "yok"


def ozet(k):
    """Sütunun tek satırlık özeti. En az 10 kayıtta ortanca ve %90 eşiği üç anlamlı haneye yuvarlanır, tek kaydın değeri aynen yazılmaz."""
    tur = dict(zaman=f"zaman, {k.cozunurluk} çözünürlüğü", gun="gün, saat sütunlarıyla birleşti", saat="gün içi saat", sure="süre", sayi=f"sayı, {k.birim or 'birimi yazılmamış'}", kimlik="kimlik", kategori=f"{k.farkli} farklı değerli kategori",
               mantik="evet/hayır", metin="serbest metin", bos="boş", belirsiz="BELİRSİZ, kullanılmadı", karisik="KARIŞIK, kullanılmadı", kisisel="KİŞİSEL OLABİLİR, içeriği hesaba, bağlantıya ve çıktıya girmez",
               onay="ONAY BEKLİYOR, siz karar verene kadar içeriği hesaba, bağlantıya ve çıktıya girmez")[k.tur]
    ek = [f"dolu {k.dolu}/{len(k.deger)}"] if k.dolu < len(k.deger) and k.tur != "bos" else []
    if k.tur in ("sayi", "sure"):
        v = [x for x in k.deger if x is not None]
        if len(v) >= 10:
            yaz = lambda x: sure_yaz(anlamli(x)) if k.tur == "sure" else tr(anlamli(x), 2)
            ek.append(f"ortanca yaklaşık {yaz(median(v))}, %90'ı en çok yaklaşık {yaz(yuzdelik(v, 90))}")
    ek += [f"{k.bozuk} okunamayan"] if k.bozuk else []
    return f"{k.ad}: " + "; ".join([tur, *ek, *k.not_])


def rakamsiz(ad):
    """Numara taşıyan başlıktan rakamları atar. İpucu, birim ve dönem numaranın kendisine bağlı kalmaz."""
    rakam = re.sub(r"\D", "", ad)
    numarali = numara(ad) or TEL_NO.fullmatch(rakam) or KIMLIK_NO.fullmatch(rakam) or (KISI.search(ad) or GOMULU.search(duz_yazim(ad))) and not donem_bicimi(ad)
    return re.sub(r"\d(?<!\bm3)|\d(?=\d)", " ", ad) if numarali else ad


def ayni_icerik(a, b):
    """İki tablo aynı içerik mi. Döner: None veya okunmama nedeni. Yalnız kişisel olabilecek hücrede ayrılan tablo da aynı sayılır, yoksa numaranın değişmesi tablo sayısını değiştirirdi.

    Karar bekleyen sütun varsa ikisi de okunur: ayrıldıkları hücreler gerçek miktar olabilir, aynı olup olmadıkları da söylenemez."""
    if a.anahtar != b.anahtar and (len(a.satirlar), len(a.yerler)) != (len(b.satirlar), len(b.yerler)):
        return None
    for t in (a, b):
        if "temiz" not in t.say:
            t.say["temiz"] = cikar(t, {}, True)
    (x, gizlenen), (y, _) = a.say["temiz"].icerik, b.say["temiz"].icerik
    return None if x != y or any(k.bekleyen for t in (a, b) for k in t.say["temiz"].kolonlar) else "kişisel olabilecek hücreler dışında aynı içerik" if gizlenen else "aynı içerik"


def profille(t, secim):
    """Tablonun profili. Seçim yoksa ayni_icerik için çıkarılmış olan kullanılır, büyük tablo iki kez çözülmez."""
    hazir = t.say.pop("temiz", None)
    return hazir if hazir and not secim else cikar(t, secim)


def kapali(k):
    """Sütun bütünüyle mi kapalı: kişisel, kullanıcının gizlediği veya kararı beklenen."""
    return k.kisisel or k.tur == "onay"


def maskeli(t, secim, ilk=None):
    """Hariç hücreyi hesaptan önce boşaltır. Döner: (tablo, profil, maske, ilk profil).

    Gizlenen veya "haric" denen her hücre None olur, tablo ham satırlardan yeniden kurulur ve yeni gizlenen hücre kalmayana dek yinelenir. Son profil, o hücreleri dosyada baştan boş olan tablonunkidir.
    Bütün sütunu kapatma kararı ilk turda verilir, kapanan sütun maskeye yazılmaz. Tek istisna, düşen satır veya başlık yüzünden ikizde açılacak sütundur: o da bütünüyle boşaltılır. Maske yalnız büyür. Sonradan doğan şüpheli hücre yeniden sorulmaz, hariç tutulur.
    maske: {"T1:3": [satır no, ...]}, başlığın altındaki satır 1'dir. ilk: aynı seçimle çıkarılmış profil varsa yeniden çözülmez. Hiç satır kalmazsa tablo yerine nedeni, profil yerine None döner.
    """
    ilk = ilk or profille(t, secim)
    yeni, p, cikan, onceki = t, ilk, set(), {}
    while ek := {(yeni.sira[i], k.yer) for k in p.kolonlar if not kapali(k) for i in k.gizli}:
        cikan |= ek
        onceki = {k.yer: k for k in p.kolonlar} | onceki
        karar = {(t.ad, yer): "haric" for yer in range(1, SUTUN + 1)}
        for yer, k in onceki.items():
            karar[t.ad, yer] = secim.get("karar", {}).get((t.ad, yer)) if kapali(k) else "gercek" if k.karar == "gercek" else "haric"
        yeni = bosalt(t, cikan)
        if isinstance(yeni, str):
            p = None
            break
        p = cikar(yeni, dict(secim, karar=karar), onceki=onceki)
    maske = {}
    for yer, no in sorted((yer, no) for no, yer in cikan):
        maske.setdefault(f"{t.ad}:{yer}", []).append(no - t.bas)
    return yeni, p, maske, ilk


def cikar(t, secim, icerik=False, onceki=None):
    """Tablo -> Profil. secim: rol {(T1, 3): basla}, tarih, ondalik ve sure (tek değer veya {(T1, 3): değer, None: hepsi}). Yoksa boş. onceki: ilk turun sütunları, yalnız maskeli() verir."""
    n, roller, gizle = len(t.satirlar), secim.get("rol", {}), "•"
    suphe = bool(t.say.get("suphe")) and not any(ipuclari(rakamsiz(ad)) for ad in t.basliklar)
    adlar = [""] * len(t.basliklar) if suphe else list(map(rakamsiz, t.basliklar))  # Şüphede ilk satır bir kayıt olabilir, içindeki metin başlık diye yazılmaz.
    sutunlar, parcali = [], bolunen(t)
    for ad, ham_ad, yer, s in zip(adlar, t.basliklar, t.yerler, zip(*t.satirlar)):
        yerinde = lambda secenek: v.get((t.ad, yer), v.get(None)) if isinstance(v := secim.get(secenek), dict) else v
        yazilan = guvenli_ad("" if suphe else ham_ad, yer)
        acik = ham_ad if yazilan == ham_ad else ""  # Yazılmayan başlık sıraya ve anahtara da girmez.
        k = Kolon(yazilan, yer, ipucu=ipuclari(ad), birim=birim_bul(ad), adres=f"{t.ad}:{yer}", acik_ad=bool(ham_ad) and rakamsiz(ham_ad) != ham_ad, bos_yazi=yer in t.say.get("bos_yazi", ()))
        # Ayrıcalık yalnız başlıktan gelir, --rol ile alınamaz.
        k.kod = ("kimlik" in k.ipucu or "siparis" in k.ipucu and not k.ipucu & OLCULEN) and not k.birim and not KISI_ADI.search(sade(ad))
        if (t.ad, yer) in roller:  # Rol seçmek kişisel başlığı açmaz.
            r = roller[t.ad, yer]  # Sipariş anı işin geldiği andır.
            k.ipucu, k.secildi = frozenset((r, "gelis") if r == "siparis" else (r,)) | k.ipucu & {"kisisel"}, True
        if isinstance(secim.get("sure"), dict) and (t.ad, yer) in secim["sure"]:
            k.ipucu |= {"sure"}  # Birimi bu sütun için verdiniz, başlığı süre demese de süredir.
        eski = (onceki or {}).get(yer)
        acikti = bool(eski) and not kapali(eski)
        if yer in parcali and not acikti:
            k.ipucu |= {"kisisel"}
        coz(k, s, dict(tarih=yerinde("tarih"), ondalik=yerinde("ondalik"), sure=yerinde("sure"), karar=secim.get("karar", {}).get((t.ad, yer))), eski)
        if yer in parcali and acikti or eski and eski.kisisel and not k.kisisel:
            # Satır veya başlık düşünce ilk turun kapatma kararı değişecekti. Açık sütun kapanmaz, kapalı sütun açılmaz: içeriği bütünüyle çıkarılır.
            k.tur, k.gizli = "bos", frozenset(i for i, h in enumerate(s) if h is not None)
        gorunen = [gizle if i in k.gizli else h for i, h in enumerate(s)] if k.gizli else s
        # Başlıksız sütunun yerini içeriği belirler. Gizlenen hücre ve takma ad bu sırayı da değiştiremez.
        iz = "" if acik else hashlib.sha256("\n".join(sorted(repr(gizle if i in k.kalip else h) for i, h in enumerate(gorunen))).encode()).hexdigest()
        sutunlar.append(((sade(acik), acik, iz, yer), k, gorunen))
    sutunlar.sort(key=lambda x: x[0])
    aciklar, kolonlar = [x[0][1] for x in sutunlar], [x[1] for x in sutunlar]
    gizlenen, gorunen = any(k.gizli for k in kolonlar), list(zip(*(x[2] for x in sutunlar)))
    p = Profil(t.ad, t.dosya, t.sayfa, n, kolonlar, genis=genis_mi(adlar))
    if icerik:
        satir = sorted(map(repr, zip(*(k.deger if k.takma else x[2] for k, x in zip(kolonlar, sutunlar)))))
        p.icerik = hashlib.sha256(repr((aciklar, satir)).encode()).hexdigest(), gizlenen or suphe or any(ad and guvenli_ad(ad, 0) != ad for ad in t.basliklar)
    for k in kolonlar:
        k.tek = k.tur, k.deger
    dilim_esitle(p)
    # Anahtar okunan değerlerden gelir, bu yüzden aynı içerik CSV ve XLSX dosyasında aynıdır. Dosyanın kendi özeti (tablo.anahtar) hesap sırasına girmez.
    yalin = lambda x: repr(float(x)) if isinstance(x, (int, float)) else str(x)
    iz = sorted("\t".join(r) for r in zip(*([gizle if i in k.kalip else yalin(v) for i, v in enumerate(k.deger)] for k in kolonlar)))
    p.anahtar = hashlib.sha256("\n".join([*aciklar, *iz]).encode()).hexdigest()
    s = p.sorunlar
    if suphe:
        s.append("İlk satırın başlık mı kayıt mı olduğu anlaşılamadı. Kayıt sayılmadı, sütunlar sırayla adlandı.")
    # Ayrı tarih ve saat sütunları tek zamana birleşir. Gece yarısını aşan bitiş ertesi güne yazılır.
    gunler, saatler = p.al("zaman", cozunurluk="gün"), p.al("saat")
    if len(gunler) == 1 and saatler:
        for k in saatler:
            k.deger = [g + timedelta(minutes=x) if g and x is not None else None for g, x in zip(gunler[0].deger, k.deger)]
            k.tur, k.cozunurluk = "zaman", cozunurluk([v for v in k.deger if v] or [datetime(2000, 1, 1)])
            k.not_.append(f"“{gunler[0].ad}” günüyle birleştirildi")
        # İlk sütun: diğerleri çoğu satırda ondan sonraki 12 saat içinde kalan sütundur.
        sonra = lambda k: sum(a is not None and b is not None and (b - a).total_seconds() % 86400 < 43200 for o in saatler if o is not k for a, b in zip(k.deger, o.deger))
        ilk = max(saatler, key=lambda k: (sonra(k), k.ad))
        gece = 0
        for k in saatler:
            for i, (a, b) in enumerate(zip(ilk.deger, k.deger)):
                if a and b and b < a and (a - b).total_seconds() > 12 * 3600:
                    k.deger[i], gece = b + timedelta(days=1), gece + 1
        for k in saatler:  # Günü boş satırda saat de kullanılamaz.
            v = [x for x in k.deger if x is not None]
            k.dolu, k.farkli = len(v), len(set(v))
        gunler[0].tur = "gun"
        if gece:
            s.append(f"{gece} saat gece yarısını aştığı için ertesi güne yazıldı.")
    # Başka satırda birebir aynısı bulunan kayıt, ancak tabloda kayıt kimliği varsa çift sayılıp çıkarılır.
    # Gizlenen hücre bu kıyasa girmez: iki satır yalnız telefonda ayrılıyorsa da, telefonları aynıysa da sonuç aynıdır.
    izler = list(map(repr, gorunen)) if any(h not in (None, gizle) for r in gorunen for h in r) else []
    tekrar = len(izler) - len(set(izler))
    if tekrar:
        bekliyor = any(k.tur == "onay" for k in kolonlar)  # Satırları ayıran, karar bekleyen miktar olabilir.
        kimlikli = not bekliyor and any(k.tur == "kimlik" and k.farkli >= .95 * (n - tekrar) and k.dolu >= .95 * n for k in kolonlar)
        s.append(f"{tekrar}/{n} satır başka bir satırla {'karar bekleyen ve kişisel olabilecek hücreler dışında' if bekliyor else 'kişisel olabilecek hücreler dışında' if gizlenen else 'birebir'} aynı. " + ("Kayıt kimliği de aynı olduğu için bir kez sayıldı." if kimlikli else "Karar beklendiği için silinmedi." if bekliyor else "Kayıt kimliği olmadığı için silinmedi, çift kayıt olup olmadığını denetleyin."))
        if kimlikli:
            gorulen, tut = set(), []
            for i, r in enumerate(izler):
                if r not in gorulen:
                    tut.append(i)
                gorulen.add(r)
            for k in kolonlar:
                k.deger = [k.deger[i] for i in tut]
                k.dolu = sum(v is not None for v in k.deger) if k.tur not in ("kisisel", "belirsiz", "karisik", "onay") else min(k.dolu, len(tut))
            p.n = len(tut)
    say = dict(t.say, ayni_baslik=sum(x[0][3] in t.say.get("ayni_yer", ()) and bool(x[0][1]) for x in sutunlar))  # Yazılmayan başlığın yinelendiği de söylenmez.
    for ad, yazi in (("cp1254", "Dosya UTF-8 değil, Windows Türkçe (cp1254) olarak okundu. Türkçe harfleri denetleyin."), ("basliksiz", "Başlık satırı bulunamadı, sütunlar sırayla adlandı."),
                     ("ayni_baslik", "{} sütun aynı başlığı taşıyor."), ("ust", "Tablonun üstündeki {} açıklama satırı kullanılmadı."), ("bozuk", "{} satırda fazla hücre var, kullanılmadı."),
                     ("kisa", "{} satırda eksik hücre var, boş sayıldı."), ("toplam", "{} toplam satırı kayıt sayılmadı."), ("yinelenen_baslik", "{} yinelenen başlık satırı kayıt sayılmadı."),
                     ("hata_hucre", "{} hücrede Excel hatası var, boş sayıldı.")):
        if say.get(ad):
            s.append(yazi.format(say[ad]))
    for k in kolonlar:
        v = [x for x in k.deger if x is not None]
        if k.tur in ("sayi", "sure") and len(v) >= 10 and (u := uc(v)):
            s.append(f"“{k.ad}”: {u}/{len(v)} uç değer, silinmedi.")
        if k.tur == "sure" and any(x < 0 for x in v):
            s.append(f"“{k.ad}”: {sum(x < 0 for x in v)} negatif süre.")
        if "kimlik" in k.ipucu and k.tur == "kimlik" and 0 < p.n and len(v) - len(set(v)):
            s.append(f"“{k.ad}”: {len(v) - len(set(v))} yinelenen kimlik.")
    if p.genis:
        s.append("Dönemler sütunlara yayılmış. Zaman hesabı için her satırda bir dönem olacak biçime çevirin.")
    return p

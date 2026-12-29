"""Çıkış kapısının ortak kuralları: sütun özeti, sayım, ay aralığı, takma ad, görünür ad, sabit metin ve son tarama.

Bütün komutların ekrana ve paylaşılan dosyaya yazdığı her şey bu kurallardan geçer. Ham hesap burada değişmez, yalnız yazılacak hâli kurulur.
"""
import ast
from collections import Counter
from functools import lru_cache
from itertools import accumulate
import math
from pathlib import Path
import re
from statistics import median

from profil import ALAN_KESIR, ETIKET, GOMULU, GOMULU_BINLIK, GOMULU_KIMLIK, TEL_NO, anlamli, duz_yazim, guvenli_ad, tckn_mi, yuzdelik
from reader import folded
from tablo import donem_bicimi

ROOT = Path(__file__).resolve().parent
ZIRVE = ((1, 2), (2, 5), (5, 10), (10, 20), (20, None))  # En büyük ÷ ortalama, yalnız aralık olarak yazılır.
SIRA = ("zirve", "toplam", "ortalama", "esik90", "ortanca")  # Sızıntıda kaldırma sırası. Önce zirve gider ki toplam ve ortalama kalsın.
EKSIK, TEK, AZ = "Sütunun %5 veya daha çoğu eksik, toplam yazılmadı.", "Tek kayıt korunuyor, toplam yazılmadı.", "10'dan az kayıt, özet yazılmadı."
TAKMA_AD = {"rail": ("Araç", "Görev"), "kuyruk": ("Kaynak", "İş")}
CUMLE = re.compile(r"(?<=[.!?])\s+")
KARMA = re.compile(r"(?<!\w)(?=\d*[a-f])[0-9a-f]{12,64}(?!\w)")
KALIP = re.compile(r"\w://|\bwww\.|\w\.(?:com|net|org|io|tr)\b|\bTR ?\d{2}[ \d]{12}|(?<!\d)(?:\d{10,11}|90\d{10}|\d{13,})(?!\d)", re.I)  # Bağlantı, IBAN, bitişik numara. Yalnız rakamdan oluşan 12 haneli karma numara sayılmaz.
DIZI = re.compile(r"[0-9]+(?:[\W_]{1,20}[0-9]+)*")  # Aralarında yalnız boşluk ve noktalama olan rakam grupları.
BASLIK = re.compile(r"(?<![^\W\d_])tr[\W_]{0,3}(?=[0-9]{2})|(?<![0-9])(?<![0-9] )\+(?=[0-9])|(?<![0-9])(?=00[1-9][0-9])")  # IBAN, +49, 0049.
LISTE = re.compile(r";|,\s")  # "250, 300, 45, 60" sayı listesidir.
PENCERE = 9
OLAGAN = re.compile(r"(?:Araç|Kaynak|Görev|İş|Sütun|Tür|Aşama|Yer|Gün|Seçenek) \d+|\d+\. (?:dosya|sayfa)|\d{4}-\d{2}")  # Kapının kendi yazdığı biçimler. Aynı yazılmış ham ad ayırt edilemez, aranmaz.


def sizar(a, v, satir):
    """Yazılacak yuvarlanmış sayılardan en büyük kayıt geri bulunabiliyor mu. v'nin hem değerce hem mutlak değerce en büyüğü korunur."""
    kayit = (len(v), satir)
    toplam = [a["toplam"]] if "toplam" in a else [n * a["ortalama"] for n in kayit if "ortalama" in a]
    ortalama = [a["ortalama"]] if "ortalama" in a else [a["toplam"] / n for n in kayit if "toplam" in a]
    alt, ust = a.get("zirve", (None, None))
    kat = [alt, (alt + ust) / 2, ust] if ust else [alt] if alt else []
    zirveden = [o * z for o in ortalama for z in kat]
    oburu = [a[k] for k in SIRA[1:] if k in a] + [t - (n - 1) * a[k] for t in toplam for n in kayit for k in ("ortanca", "esik90") if k in a]
    yakin = lambda adaylar, x, pay: any(abs(t - x) < pay * abs(x) for t in adaylar)
    for s in (sorted(v), sorted(v, key=abs)):
        uclu = abs(s[-1]) >= 1.5 * abs(s[-2]) or s[-1] * s[-2] < 0
        if yakin(zirveden + oburu, s[-1], .10) if uclu else yakin(zirveden, s[-1], .02):
            return True
    return False


def ozet(degerler, satir):
    """Bir sayı veya süre sütununun yazılabilecek özeti. degerler: dolu hücreler (None atlanır), satir: tablonun satır sayısı."""
    v = [x for x in degerler if x is not None]
    n, eksik = len(v), 20 * (satir - len(v)) >= satir
    if n < 10:
        return {"dolu": n, "toplam_notu": AZ}
    if 2 * max(map(abs, v)) > math.fsum(map(abs, v)):
        return {"dolu": n, "toplam_notu": EKSIK if eksik else TEK}
    ortalama = math.fsum(v) / n
    a = {"toplam": math.fsum(v), "ortalama": ortalama, "ortanca": median(v), "esik90": yuzdelik(v, 90)}
    a = {k: anlamli(x) for k, x in a.items() if not (eksik and k in ("toplam", "ortalama"))}  # Eksik sütunda dolu × ortalama toplamı geri verirdi.
    if ortalama > 0 and min(v) >= 0:
        a["zirve"] = next([alt, ust] for alt, ust in ZIRVE if not ust or max(v) / ortalama < ust)
    for alan in SIRA:
        if not sizar(a, v, satir):
            break
        a.pop(alan, None)
    return {"dolu": n, **a, **({} if "toplam" in a else {"toplam_notu": EKSIK if eksik else TEK})}


def sayim(x):
    """Kategori, uç değer ve yineleme sayımı. Küçük grup sayıyla yazılmaz, sıfır da."""
    return x if x >= 5 else "5'ten az"


def ay_araligi(tarihler):
    """Beşinci en küçük ve beşinci en büyük tarihin ayı. Uçtaki dört kayıt aralığı değiştiremez."""
    s = sorted(t for t in tarihler if t is not None)
    return [f"{t.year:04d}-{t.month:02d}" for t in (s[4], s[-5])] if len(s) >= 10 else None


def gorunur(ad, tur):
    """Kullanıcının "göster" dediği ad yazılabilir mi. tur: "baslik", "kaynak" veya "gorev". Kişisel sütunun başlığını çağıran sormaz."""
    ad = str(ad)
    rakam = sum(map(str.isdigit, ad))
    if guvenli_ad(ad, 0) != ad or rakam >= 5 and not donem_bicimi(ad):
        return False
    return tur == "baslik" or rakam > 0 or len(ad) <= 3


class Takma:
    """Kimlik -> takma ad. Sıra modeldeki listenin sırasıdır. Bilinmeyen kimlik hiçbir zaman olduğu gibi dönmez."""
    def __init__(self, kind, kaynaklar, gorevler, goster=()):
        adlar = TAKMA_AD.get(kind, ("Kaynak", "Görev"))
        self._kaynak, self._gorev = (self._esle(ad, tur, liste, tur in goster) for ad, tur, liste in zip(adlar, ("kaynak", "gorev"), (kaynaklar, gorevler)))

    @staticmethod
    def _esle(ad, tur, liste, goster):
        takma = {x: f"{ad} {i:02d}" for i, x in enumerate(dict.fromkeys(liste), 1)}
        if not goster:
            return takma
        dolu = set(takma.values())  # Başkasının takma adıyla aynı yazılmış kimlik kendi takma adıyla kalır, yoksa iki kayıt karışırdı.
        return {x: x if gorunur(x, tur) and x not in dolu else t for x, t in takma.items()}

    def kaynak(self, x):
        return self._kaynak.get(x, "Kaynak ?")

    def gorev(self, x):
        return self._gorev.get(x, "Görev ?")


@lru_cache(1)
def _kaynak():
    """Paket kaynağının düz metni, dosya dosya."""
    return tuple(p.read_text(encoding="utf-8") for p in sorted(ROOT.glob("*.py")))


@lru_cache(1)
def _cumleler():
    """Paket kaynağındaki sabit metinler ve bunların tek tek cümleleri."""
    sabitler = {x.value.strip() for k in _kaynak() for x in ast.walk(ast.parse(k)) if isinstance(x, ast.Constant) and isinstance(x.value, str)}
    return frozenset(c for s in sabitler for c in (s, *CUMLE.split(s)) if len(c.split()) >= 3)


def sabit(metin):
    """Serbest metnin tek yolu: paket kaynağında aynen yazılı metin geçer. Yoksa cümle cümle bakılır, eşleşmeyen düşer. En az üç söz istenir, sütun adı veya "evet" cümle sayılmaz."""
    if not metin:
        return ""
    metin, cumleler = metin.strip(), _cumleler()
    return metin if metin in cumleler else " ".join(c for c in CUMLE.split(metin) if c in cumleler)


def _yuvarlak(p):
    """466.6666667 veya 214.5000000: küçük paydalı bir oranın yedi haneli yazımı. Rastgele telefonda olasılık on binde ikidir."""
    x = float(".".join(p))
    return len(p[1].rstrip("0")) < 3 or p[1][-1] != "0" and any(abs(x * q - round(x * q)) < q * 6e-8 for q in range(1, 61))


def _numara_mi(p, ara, tam, alanli):
    """Art arda rakam grupları tek bir telefon, TCKN, IBAN veya bitişik uzun numara mı. Yalnız grupların boyu veya denetim hanesi tutuyorsa None döner.

    tam: ilk grup bir ondalığın kesriyse o sayının tam kısmı. alanli: ilk grup ayraç içinde veya önünde ayrı yazılmış 0 ya da 90 var.
    """
    s, boy = "".join(p), [*map(len, p)]
    tel = bool(TEL_NO.fullmatch(s))
    if len(p) == 1:
        if tam:
            return tel and s[0] == "0" and tam != "0"  # Oda 3,05321234567
        return len(s) >= 10 and (len(s.strip("0")) > 3 or tel and s[0] == "0")
    if ara == ["ondalik"]:
        return tel and (p[0][0] == "0" and boy[0] > 1 or bool(ALAN_KESIR.fullmatch(".".join(p))) and not _yuvarlak(p))
    if tel and (len(s) > 10 and boy[0] >= len(s) - 7 or alanli and boy[0] == 3):  # Baştaki 0 veya 90 alan koduna bitişik ya da ayrı yazılmış.
        return True
    if boy == [2, 4, 4, 4, 4, 4, 2] or tel and s[0] == "0" and boy == [2, 2, 3, 2, 2]:  # TR'siz yazılmış IBAN, 05 32 123 45 67.
        return True
    if tam or any(map(LISTE.search, ara)):
        return False
    if tel and len(s) == 10 and not all(x[-1] == "0" for x in p):  # Hepsi yuvarlaksa sayı listesidir: 240 480 60 40.
        if GOMULU.fullmatch(" ".join(p)) or boy == [3, 2, 2, 3] or len(p) == 2 and boy[0] > 2 or GOMULU_BINLIK.fullmatch(p[0] + "".join(a + x for a, x in zip(ara, p[1:]))) and " " not in ara:
            return None
    return None if tckn_mi(s) and len(p) < 6 and (len({*boy[1:]}) == 1 or boy[0] > 2 and len({*boy[:-1]}) == 1) else False  # 3-3-3-2, 3-2-2-2-2, 2-3-3-3. Tarih ve adet (2-2-4-3) değil.


def _basliktan(p, ara, iban):
    """TEL, TC, +90 gibi numara olduğunu söyleyen sözden sonra kaç grup numaranındır."""
    if iban:
        n = next((n for n in range(1, len(p) + 1) if len("".join(p[:n])) >= 24), len(p))
        return n if len("".join(p[:n])) >= 14 else 0
    for n in range(1, min(len(p), 12) + 1):
        s = "".join(p[:n])
        if TEL_NO.fullmatch(s) or tckn_mi(s):
            return n
    for n in range(1, len(p) + 1):
        uzunluk = len("".join(p[:n]))
        if uzunluk >= 10 or uzunluk >= 7 and (n == len(p) or LISTE.search(ara[n - 1])):
            return n
    return 0


def numara_yerleri(metin):
    """Metindeki kişisel numaralar: [(baş, son, rakamlar)]. Telefon, TCKN, IBAN ve ondalıklı olmayan bitişik on ve daha çok hane. Ayraç türü önemsizdir.

    Numaranın tek tanımı budur: taslakta hesaba sayı vermesin diye, çıkışta rakamları yazılmasın diye aynı yer sorulur.
    """
    if sum(map(str.isdigit, metin)) < 7:
        return []
    duz = [(d, i) for i, c in enumerate(metin) for d in (c if c.isascii() else " " if c.isspace() else duz_yazim(c))]
    t = "".join(d for d, _ in duz)
    kucuk = "".join(k if len(k := folded(d)) == 1 else d for d in t)
    basliklar = {}
    for kalip in (ETIKET, BASLIK):
        for m in kalip.finditer(kucuk):
            basliklar[re.compile("[0-9]").search(kucuk, m.start()).start()] = m[0].startswith("tr")
    yerler = []
    for dizi in DIZI.finditer(t):
        g = [(m.start(), m.end()) for m in re.compile("[0-9]+").finditer(t, *dizi.span())]
        p = [t[a:b] for a, b in g]
        ara = [t[a[1]:b[0]] for a, b in zip(g, g[1:])]
        nokta = [False, *(x in (".", ",") for x in ara), False]
        ondalik = [nokta[i] and not nokta[i - 1] and not nokta[i + 1] for i in range(1, len(p))]  # 12,5 ondalıktır, 0532.123.45.67 değildir.
        kesin, olasi = set(), set()
        for i in range(len(p)):
            tam = p[i - 1] if i and ondalik[i - 1] else ""
            if g[i][0] in basliklar:
                kesin.add((i, i + _basliktan(p[i:], ara[i:], basliklar[g[i][0]])))
            alanli = i > 0 and p[i - 1] in ("0", "90", "0090") and not LISTE.search(ara[i - 1]) or t[g[i][0] - 1:g[i][0]] + t[g[i][1]:g[i][1] + 1] == "()"
            for j in range(i + 1, min(len(p), i + 7) + 1):
                if (sonuc := _numara_mi(p[i:j], ["ondalik"] if j == i + 2 and ondalik[i] else ara[i:j - 1], tam, alanli)) is not False:
                    (kesin if sonuc else olasi).add((i, j))
        bolum = [*accumulate((bool(LISTE.search(a)) for a in ara), initial=0)]
        acik = Counter(bolum) - Counter(bolum[x] for x in {x for i, j in kesin | olasi for x in range(i, j)})
        kesin |= {(i, j) for i, j in olasi if acik[bolum[i]] <= 2}  # Çoğu grubu açıkta kalan bölüm sayı listesidir: 120 480 100 25 30 …
        yerler += [(duz[g[i][0]][1], duz[g[j - 1][1] - 1][1] + 1, "".join(p[i:j])) for i, j in sorted(kesin) if j > i]
    return yerler


def numaralar(ham):
    """Ham metinlerdeki numaraların dokuz hanelik pencereleri. TCKN'nin ilk dokuz hanesi kişiyi tek başına belirler. En çok üç anlamlı hanesi olan pencere aranmaz."""
    akis = {n.lstrip("0") for h in ham for _, _, n in numara_yerleri(str(h))}
    return {p for a in akis for i in range(len(a) - PENCERE + 1) if len((p := a[i:i + PENCERE]).strip("0")) > 3}


def numarali(x, pencereler):
    """Yazılacak sayının veya cümledeki bir sayının rakamları bir numarayı taşıyor mu. Ondalığın yeri, baştaki sıfırlar ve üs önemsizdir."""
    metin = f"{x!r} {x:.12g}" if type(x) is float else str(x)
    for n in re.findall(r"(\d+(?:[.,]\d+)?)(?:e[+-]?\d+)?", metin):
        r = re.sub(r"\D", "", n).lstrip("0") + "00"  # Ondalık yazımda numaranın sonundaki sıfırlar düşer.
        if any(r[i:i + PENCERE] in pencereler for i in range(len(r) - PENCERE + 1)):
            return True
    return False


def son(yapi, ham=()):
    """Yazmadan hemen önceki emniyet ağı: ham ad veya numara, e-posta, IBAN, bağlantı kalıbı taşıyan metin ve sözlük anahtarı "…" olur.

    Paketin kendi sözü olan ham ad ("toplam", "tablo") aranmaz: yoksa böyle bir başlık yapının anahtarlarını silerdi. Sayı ve Okuma cümlesi, yalnız ham metindeki bir numaranın rakamlarını taşıyorsa "…" olur.
    """
    pencereler = numaralar(h for h in ham if h is not None)
    adlar = {str(h).strip() for h in ham if h is not None}
    adlar = {h for h in adlar if len(h) >= 5 and not OLAGAN.fullmatch(h) and not (h.replace(" ", "").isalpha() and any(h in k and re.search(rf"\b{h}\b", k) for k in _kaynak()))}

    def metin(s):
        t = KARMA.sub(lambda m: m[0] if m[0] in adlar else " ", s)
        d = duz_yazim(sayisiz(s, t))
        return "…" if isinstance(s, Okuma) and pencereler and numarali(s, pencereler) or any(h in t for h in adlar) or any(k.search(d) for k in (KALIP, GOMULU, GOMULU_KIMLIK)) else s

    def gez(x):
        if isinstance(x, str):
            return metin(x)
        if pencereler and type(x) in (int, float) and numarali(x, pencereler):
            return "…"
        if isinstance(x, dict):
            return {gez(k): gez(v) for k, v in x.items()}
        return [gez(y) for y in x] if isinstance(x, (list, tuple)) else x
    return gez(yapi)


class Okuma(str):
    """Paketin takma adlı modelden kurduğu cümle. sayilar: o modelin sayıları, okumadaki yazımıyla."""
    sayilar = frozenset()


def sayisiz(s, t):
    """6,66666666667 gibi bir model sayısı telefon sanılmasın. Yalnız Okuma cümlesinde ve yalnız modeldeki sayının tam kendisi aranmaz."""
    return re.sub(r"\d+(?:,\d+)?(?:e[+-]\d+)?", lambda m: "#" if m[0] in s.sayilar else m[0], t) if isinstance(s, Okuma) else t

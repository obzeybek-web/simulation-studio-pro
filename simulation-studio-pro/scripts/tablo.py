"""Şeması bilinmeyen yerel CSV ve XLSX tablolarını okur. Hücre çalıştırmaz, bağlantı açmaz, değer yazdırmaz.

Tehlikeli dosya bütünüyle reddedilir. Okunamayan sayfa atlanmış sayılmaz, nedeni ve sırasıyla sonuca yazılır.
Sütunlar dosyadaki yerine göre değil başlığa göre dizilir. Böylece sütun sırası ve dosya adı sonucu değiştirmez.
"""
from collections import Counter
import csv
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
import hashlib
import io
import re
from statistics import median_low
import unicodedata
from xml.etree import ElementTree as ET
import zipfile
import zlib

from comparison import local_path
from reader import MAX_BYTES, check, folded, xml
import tani

DOSYA, SAYFA, SATIR, SUTUN, HUCRE, METIN = 8, 30, 50_000, 60, 1_000_000, 4000
BOS = frozenset(("", "-", "--", "—", "–", "?", "n/a", "#n/a", "#yok", "null", "none", "nan", "bilinmiyor", "unknown"))
TOPLAM = frozenset(("toplam", "genel toplam", "ara toplam", "total", "grand total", "subtotal", "sum"))
# Hesap tablosunda formül olarak çalışabilecek metin. İşaretli sayı ve +90 ile başlayan telefon formül değildir.
FORMUL = re.compile(r"[=@]\s*\S|[+-].*(?:\||\w!\$?[A-Za-z]|[A-Za-z]\()", re.S)
# Başlık olamayacak yazım: rakam içeren sayı, tutar, tarih veya saat. T1 ve % gibi başlıklar buraya girmez.
VERI_GIBI = re.compile(r"(?=.*\d)[\d\s.,:/+%₺$€()−-]+|\d{4}-\d{2}-\d{2}T[\d:.]+(?:Z|[+-]\d{2}:?\d{2})?|\d{1,2}[ .-]+[^\W\d_]{3,9}[ .,-]+\d{4}\b.*", re.S)
AY = {a: i % 12 + 1 for i, a in enumerate("ocak subat mart nisan mayis haziran temmuz agustos eylul ekim kasim aralik oca sub mar nis may haz tem agu eyl eki kas ara "
                                          "january february march april may june july august september october november december jan feb mar apr may jun jul aug sep oct nov dec".split())}
GUN_ADI = frozenset("pazartesi sali carsamba persembe cuma cumartesi pazar monday tuesday wednesday thursday friday saturday sunday pzt sal car per cum cmt paz mon tue wed thu fri sat sun".split())
DONEM_SOZU = frozenset("hafta ceyrek ay gun donem yil week quarter month day period year".split())
DONEM = (("yil", r"(?:19|20)\d\d"), ("ay", r"(?:19|20)\d\d[-/. ](?:0?[1-9]|1[0-2])|(?:0?[1-9]|1[0-2])[-/. ](?:19|20)\d\d"),
         ("tarih", r"(?:19|20)\d\d[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.](?:\d{4}|\d{2})|\d{1,2}[ .-]+[^\W\d_]{3,9}[ .,-]+(?:19|20)\d\d"), ("saat", r"\d{1,2}:\d{2}(?::\d{2})?(?:\s*[-–]\s*\d{1,2}:\d{2})?"))
UZUN_DONEM = re.compile(r"\b(?:(?:19|20)\d\d(?: (?:0?[1-9]|1[0-2]))?|q[1-4]|\d{1,2} (?:hafta|ceyrek|week|quarter)|(?:hafta|ceyrek|week|quarter) \d{1,2}|" + "|".join(sorted((a for a in {*AY, *GUN_ADI} if len(a) > 3), key=lambda a: (-len(a), a))) + r")\b")


@dataclass
class Tablo:
    dosya: int
    sayfa: int
    basliklar: list
    yerler: list  # Sütunun dosyadaki sırası, 1'den başlar.
    satirlar: list
    say: dict = field(default_factory=dict)
    anahtar: str = ""
    ad: str = ""
    ham: list = field(default_factory=list)  # kur() girdisi. Hücre çıkarılınca tablo bundan yeniden kurulur.
    sira: list = field(default_factory=list)  # Her satırın dosyadaki sırası.
    bas: int = 0  # Başlığın dosyadaki sırası, başlık yoksa 0.


def sade(metin):
    """Eşleştirme için: küçük harf, Türkçe harfsiz, tek boşluklu."""
    s = unicodedata.normalize("NFKD", folded(re.sub(r"(?<=[a-zçğıöşü])(?=[A-ZÇĞİÖŞÜ])", " ", metin))).replace("ı", "i")
    return " ".join(re.findall(r"[a-z0-9%]+", "".join(c for c in s if not unicodedata.combining(c))))


def hucre(h, **yer):
    """Metni kırpar, boş sayılan değeri None yapar, formülü reddeder. yer: hatada yazılacak satır ve sütun sırası."""
    s = re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", h).replace("\u00a0", " ").strip()
    if folded(s) in BOS:
        return None
    if yer and (len(s) > METIN or FORMUL.match(s)):
        tani.yer(**yer)
    check(len(s) <= METIN, "TABLO · Çok uzun hücre. Serbest metni ayrı tutun.")
    check(not FORMUL.match(s), "TABLO · Formül gibi başlayan hücre kabul edilmez.")
    return unicodedata.normalize("NFC", s)


def bos_yazi(say, ham, v, yer):
    """"-" veya "bilinmiyor" gibi boş sayılan yazının sütununu not eder. Hesaba girmez, yalnız profil.rastlanti_sutunu() sorar."""
    if v is None and ham and ham.strip():
        say.setdefault("bos_yazi", set()).add(yer)


def donem_ayir(ad):
    """Başlığı kalan ve dönem olarak ayırır: “Satış 2025” -> ("satis", "2025"), “2. hafta” -> ("", "2 hafta"), “Miktar” -> ("miktar", "")."""
    s = sade(ad)
    sozler = s.split()
    adli = [t in AY or t in GUN_ADI or bool(re.fullmatch(r"(?:19|20)\d\d|q[1-4]|w\d{1,2}", t)) for t in sozler]
    if sozler and all(a or t in DONEM_SOZU or re.fullmatch(r"\d{1,2}", t) for a, t in zip(adli, sozler)) and (any(adli) or any(t in DONEM_SOZU for t in sozler) and any(map(str.isdigit, sozler))):
        return "", s
    donem = UZUN_DONEM.findall(s)
    return " ".join(UZUN_DONEM.sub(" ", s).split()), " ".join(donem)


def donem_bicimi(h):
    """Dönem başlığı olabilen hücrenin biçimi: yil, ay, tarih, saat, ad (Ocak, Q1 2026, 2. hafta) veya None."""
    if isinstance(h, (datetime, time)):
        return "tarih" if isinstance(h, datetime) else "saat"
    if isinstance(h, (int, float)):
        return "yil" if not isinstance(h, bool) and h == int(h) and 1990 <= h <= 2100 else None
    if not isinstance(h, str) or len(h) > 40:
        return None
    kalan, donem = donem_ayir(h)
    return next((ad for ad, desen in DONEM if re.fullmatch(desen, h)), None) or ("ad" if donem and not kalan else None)


def genis_mi(basliklar):
    """Dönemler sütunlara mı yayılmış: 2024 | 2025, Ocak | Şubat, Satış 2024 | Satış 2025, 08:00 | 09:00 veya 1 | 2 | … | 31."""
    grup = {}
    for ad in basliklar:
        kalan, donem = donem_ayir(ad)
        if kalan and donem:
            grup.setdefault(kalan, set()).add(donem)
    return sum(donem_bicimi(ad) is not None for ad in basliklar) >= 2 or any(len(g) >= 2 for g in grup.values()) or sum(bool(re.fullmatch(r"\d{1,2}", ad)) for ad in basliklar) >= 5


def baslik_mi(aday, govde):
    """Aday satır başlık mı: "emin", "suphe" veya "" (veri).

    Sayı, tarih, iletişim bilgisi veya altındaki sütunda yinelenen değer veridir. Dönem başlığı ancak altındaki değerler aynı biçimde değilse başlıktır.
    Bütün tablo rakamsız metinse ilk satırın başlık olduğu ölçülemez, "suphe" döner. Karar profil.py içinde başlık ipucuna bakılarak verilir.
    """
    alt = lambda i: [r[i] for r in govde if i < len(r) and r[i] is not None and r != aday]
    cogu = lambda f, v: bool(v) and 2 * sum(map(f, v)) >= len(v)
    rakamli = lambda x: not isinstance(x, str) or "@" in x or any(c.isdigit() for c in x)
    dolu = [(i, h) for i, h in enumerate(aday) if h is not None]
    sayili = [int(h) for _, h in dolu if re.fullmatch(r"\d{1,2}(?:\.0)?", str(h)) for h in [float(h)]]
    sayili = len(sayili) >= 5 and sayili[0] in (0, 1) and sayili == list(range(sayili[0], sayili[0] + len(sayili)))  # Gün | 1 | 2 | … | 31
    donem = ayni = 0
    metin = emin = False
    for i, h in dolu:
        v = alt(i)
        if b := donem_bicimi(h):
            donem, ayni = donem + 1, ayni + cogu(lambda x: donem_bicimi(x) == b, v)
        elif sayili and re.fullmatch(r"\d{1,2}(?:\.0)?", str(h)):
            donem += 1
        elif not isinstance(h, str) or VERI_GIBI.fullmatch(h) or "@" in h:
            return ""
        else:
            kalip = re.sub(r"\d", "9", h)
            if h in v or "9" in kalip and cogu(lambda x: isinstance(x, str) and re.sub(r"\d", "9", x) == kalip, v):
                return ""
            metin, emin = True, emin or not rakamli(h) and cogu(rakamli, v) or cogu(lambda x: not isinstance(x, str) or bool(VERI_GIBI.fullmatch(x)), v)
    if donem and 2 * ayni >= donem or sayili and not metin:
        return ""
    return "emin" if emin or donem else "suphe"


def baslik_yaz(h):
    """Başlık hücresinin metni. Excel'de tarih veya sayı biçimli dönem başlığı da okunur."""
    if isinstance(h, datetime):
        return f"{h:%Y-%m-%d}" if h.time() == time(0) else f"{h:%Y-%m-%d %H:%M}"
    return f"{h:%H:%M}" if isinstance(h, time) else str(int(h)) if isinstance(h, (int, float)) else " ".join(h.split())


def kur(dosya, sayfa, satirlar, say):
    """Başlığı bulur, bozuk ve toplam satırlarını ayırır. satirlar: [(satır no, hücreler)]. Döner: Tablo veya neden."""
    dolu = [(no, r) for no, r in satirlar if any(h is not None for h in r)]
    if "virgullu" in say:  # CSV
        boylar = [len(r) for _, r in dolu]
        olagan = max(Counter(boylar).items(), key=lambda x: (x[1], x[0]))[0] if dolu else 0
        say["kisa"] = sum(n < olagan for n in boylar)
    if len(dolu) < 2:
        return "boş sayfa veya yalnız başlık"
    kac = lambda r: sum(h is not None for h in r)
    olagan = median_low([kac(r) for _, r in dolu])
    ilk = next(i for i, (_, r) in enumerate(dolu) if kac(r) >= .6 * olagan)
    aday = dolu[ilk][1]
    baslikli = baslik_mi(aday, [r for _, r in dolu[ilk + 1:ilk + 201]])
    govde = dolu[ilk + 1:] if baslikli else dolu[ilk:]
    if not govde:
        return "yalnız başlık"
    son = lambda r: max(i for i, h in enumerate(r) if h is not None) + 1
    genis = max(son(aday), median_low([son(r) for _, r in govde]))
    check(genis <= SUTUN, "BOYUT · Bir tabloda en çok 60 sütun okunur.")
    adlar, gorulen, ayni_yer = [], Counter(), []
    for i in range(genis):
        h = aday[i] if baslikli and i < len(aday) and aday[i] is not None else None
        ad = baslik_yaz(h) if h is not None else ""
        gorulen[ad] += bool(ad)
        ayni_yer += [i + 1] * (gorulen[ad] > 1)
        adlar.append(f"{ad} ({gorulen[ad]})" if gorulen[ad] > 1 else ad)
    say.update(ust=ilk, basliksiz=int(not baslikli), dar=int(bool(baslikli) and son(aday) < genis), suphe=int(baslikli == "suphe"), ayni_yer=ayni_yer, bozuk=0, toplam=0, yinelenen_baslik=0)
    temiz, nolar = [], []
    for no, r in govde:
        if son(r) > genis:
            say["bozuk"] += 1
        elif baslikli and [h for h in r if h is not None] == [h for h in aday if h is not None]:
            say["yinelenen_baslik"] += 1
        elif any(isinstance(h, str) and folded(h).rstrip(":") in TOPLAM for h in r[:3]):
            say["toplam"] += 1
        else:
            temiz.append(tuple(r[:genis]) + (None,) * (genis - len(r)))
            nolar.append(no)
    if not temiz:
        return "okunabilir satır yok"
    sutun = list(zip(*temiz))
    iz = [hashlib.sha256("\n".join(sorted(map(repr, s))).encode()).hexdigest() for s in sutun]
    sira = [i for i in sorted(range(genis), key=lambda i: (sade(adlar[i]), adlar[i], iz[i])) if adlar[i] or any(h is not None for h in sutun[i])]
    temiz = [tuple(r[i] for i in sira) for r in temiz]
    anahtar = hashlib.sha256(repr(([adlar[i] for i in sira], sorted(map(repr, temiz)))).encode()).hexdigest()
    return Tablo(dosya, sayfa, [adlar[i] for i in sira], [i + 1 for i in sira], temiz, say, anahtar, ham=satirlar, sira=nolar, bas=dolu[ilk][0] if baslikli else 0)


def bosalt(t, hucreler):
    """Tabloyu, hucreler {(satır no, sütun yeri)} dosyada baştan boşmuş gibi yeniden kurar. Döner: Tablo veya neden."""
    satir = {}
    for no, yer in hucreler:
        satir.setdefault(no, set()).add(yer)
    ham = [(no, [None if j in satir[no] else h for j, h in enumerate(r, 1)] if no in satir else r) for no, r in t.ham]
    yeni = kur(t.dosya, t.sayfa, ham, {a: v for a, v in t.say.items() if a != "temiz"})
    if not isinstance(yeni, str):
        yeni.ad = t.ad
    return yeni


def csv_oku(ham):
    say = {}
    try:
        if ham[:2] in (b"\xff\xfe", b"\xfe\xff"):
            metin = ham.decode("utf-16")
        else:
            try:
                metin = ham.decode("utf-8-sig")
            except UnicodeDecodeError:
                metin, say["cp1254"] = ham.decode("cp1254"), 1  # Excel'in Türkçe Windows'ta yazdığı eski CSV.
    except UnicodeDecodeError:
        raise ValueError("TABLO · Metin kodlaması tanınmadı. UTF-8 CSV olarak kaydedin.") from None
    check(not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", metin), "TABLO · Dosya düz metin değil.")
    if ilk := re.match(r"sep=(.)\r?\n", metin):
        metin = metin[ilk.end():]
    adaylar = []
    try:
        for sira, a in enumerate(";\t,|"):
            ornek = [len(r) for _, r in zip(range(200), csv.reader(io.StringIO(metin, newline=""), delimiter=a, strict=True)) if any(map(str.strip, r))]
            if ornek:
                genislik, kac = max(Counter(ornek).items(), key=lambda x: (x[1], x[0]))
                if genislik > 1:
                    adaylar.append((kac / len(ornek), -sira, a))
        ayrac = max(adaylar)[2] if adaylar else ";"
        satirlar = []
        okur = csv.reader(io.StringIO(metin, newline=""), delimiter=ayrac, strict=True)
        for r in okur:
            check(len(satirlar) <= SATIR and len(r) <= 4 * SUTUN, "BOYUT · Bir tabloda en çok 50.000 satır okunur.")
            for j, h in enumerate(r):
                r[j] = hucre(h, satir=okur.line_num, sutun=j + 1)
                bos_yazi(say, h, r[j], j + 1)
            satirlar.append((len(satirlar) + 1, r))
    except csv.Error:
        raise ValueError("TABLO · CSV tırnak yapısı bozuk.") from None
    check(not adaylar or max(adaylar)[0] >= .6, "TABLO · Satırların sütun sayısı tutarsız. Ayırıcıyı ve tırnakları denetleyin.")
    say["virgullu"] = int(ayrac == ",")
    return [(1, satirlar, None, say)]


def parca(z, ad):
    try:
        return xml(z.read(ad))
    except (ET.ParseError, UnicodeDecodeError, KeyError, zipfile.BadZipFile, zlib.error, EOFError, RuntimeError, NotImplementedError):
        raise ValueError("XLSX · İç yapı okunamadı. Dosyayı Excel'de yeniden kaydedin.") from None


def bicimler(z, adlar):
    """Hücre biçimi sırası -> tarih, saat, sure veya None. Excel tarihi yalnız biçiminden tanınır."""
    if "xl/styles.xml" not in adlar:
        return []
    kok = parca(z, "xl/styles.xml")
    ozel = {n.get("numFmtId"): n.get("formatCode", "") for n in kok.iterfind(".//{*}numFmts/{*}numFmt")}

    def tur(no):
        sabit = {**dict.fromkeys(("14", "15", "16", "17", "22"), "tarih"), **dict.fromkeys(("18", "19", "20", "21"), "saat"), **dict.fromkeys(("45", "46", "47"), "sure")}
        kod = ozel.get(no)
        if kod is None or folded(kod) == "general":
            return sabit.get(no)
        kod = re.sub(r'"[^"]*"|\\.|_.|\*.', "", kod.lower())
        if re.search(r"\[(?:h+|m+|s+)\]", kod):
            return "sure"
        kod = re.sub(r"\[[^\]]*\]", "", kod)
        return "tarih" if re.search(r"[yd]", kod) or "mmm" in kod else "saat" if re.search(r"[hs]", kod) else None
    return [tur(x.get("numFmtId", "0")) for x in kok.iterfind(".//{*}cellXfs/{*}xf")]


def deger(metin, tur, baslangic):
    """Sayısal Excel hücresi. Tarih biçimli hücre tarihe, diğerleri sayıya döner."""
    try:
        v = float(metin)
    except ValueError:
        raise ValueError("XLSX · Sayı hücresi okunamadı.") from None
    check(abs(v) < 1e300, "XLSX · Sayı hücresi sınır dışında.")
    if tur and re.fullmatch(r"(?:90)?[2-58]\d\d\.\d{6,7}", f"{v:.15g}"):
        return v  # 555,1112233 ayrılmış alan kodu olabilir. Tarihe veya dakikaya dönerse numara tanınmaz.
    if tur == "sure":
        return timedelta(seconds=round(v * 86400)) if 0 <= v < 1e6 else v
    if tur == "saat" and 0 <= v < 1:
        s = round(v * 86400) % 86400
        return time(s // 3600, s // 60 % 60, s % 60)
    if tur in ("tarih", "saat") and 61 <= v < 2_900_000:
        return baslangic + timedelta(seconds=round(v * 86400))
    return int(v) if v == int(v) and abs(v) < 1e15 else v


def xlsx_oku(ham):
    try:
        z = zipfile.ZipFile(io.BytesIO(ham))
    except zipfile.BadZipFile:
        raise ValueError("XLSX · Dosya açılamadı. Parolalı, eski veya bozuk olabilir.") from None
    with z:
        adlar = z.namelist()
        check(len(adlar) <= 120 and len(adlar) == len(set(adlar)) and sum(e.file_size for e in z.infolist()) <= 24 * 1024 * 1024
              and all(e.file_size < 400 * max(1, e.compress_size) and not e.flag_bits & 1 for e in z.infolist()), "XLSX · Arşiv sınırı aşıldı.")
        check(not any(re.search(r"printersettings\d*\.bin$", ad, re.I) for ad in adlar),
              "XLSX · Dosyada yazıcı ayarı var. Tabloyu yeni bir çalışma kitabına kopyalayıp kaydedin veya CSV verin.")
        for ad in adlar:  # reader.workbook ile aynı ret kuralı. tests/test_firsat_tablo.py iki okuyucuyu birlikte sınar.
            check(not re.search(r"vba|macro|activex|externallinks|embeddings|connections|\.bin$|\.\.|\\", ad, re.I), "XLSX · Etkin içerik veya bağlantı reddedildi.")
            if ad.endswith(".rels") or ad == "[Content_Types].xml":
                check(all(n.get("TargetMode", "").lower() != "external" and "macro" not in n.get("ContentType", "").lower() for n in parca(z, ad).iter()),
                      "XLSX · Dış bağlantı veya makro.")
        check({"xl/workbook.xml", "xl/_rels/workbook.xml.rels"} <= set(adlar), "XLSX · Çalışma kitabı bulunamadı.")
        kitap = parca(z, "xl/workbook.xml")
        hedef = {n.get("Id"): n.get("Target", "").removeprefix("/xl/") for n in parca(z, "xl/_rels/workbook.xml.rels").iter() if n.get("Id")}
        ayar = kitap.find("{*}workbookPr")
        baslangic = datetime(1904, 1, 1) if ayar is not None and ayar.get("date1904") in ("1", "true") else datetime(1899, 12, 30)
        yazi = lambda n: "".join(t.text or "" for t in n.iterfind(".//{*}t"))
        hamlar = [yazi(si) for si in parca(z, "xl/sharedStrings.xml")] if "xl/sharedStrings.xml" in adlar else []
        metinler = list(map(hucre, hamlar))
        stil, sayfalar = bicimler(z, set(adlar)), kitap.findall(".//{*}sheets/{*}sheet")
        check(0 < len(sayfalar) <= SAYFA, "BOYUT · Bir kitapta en çok 30 sayfa okunur.")
        for no, s in enumerate(sayfalar, 1):
            tani.yer(sayfa=no)
            yol = hedef.get(next((v for k, v in s.attrib.items() if k.endswith("}id")), None), "")
            if not re.fullmatch(r"worksheets/[\w.-]+\.xml", yol):
                yield no, None, "tablo sayfası değil", {}
                continue
            kok = parca(z, "xl/" + yol)
            check(kok.find(".//{*}f") is None, "XLSX · Formül var. Değer olarak yapıştırıp kaydedin.")
            acik = lambda n: n.get("hidden", "0") not in ("1", "true")
            neden = ("gizli sayfa, görünür yapıp yeniden verin" if s.get("state", "visible") != "visible" else
                     "birleştirilmiş hücre var, ayırıp yeniden verin" if kok.find(".//{*}mergeCell") is not None else
                     "gizli satır veya sütun var, filtreyi kaldırıp yeniden verin" if not all(map(acik, [*kok.iterfind(".//{*}row"), *kok.iterfind(".//{*}col")])) else None)
            if neden:
                yield no, None, neden, {}
                continue
            satirlar, son, say = [], 0, dict(hata_hucre=0)
            for row in kok.iterfind(".//{*}sheetData/{*}row"):
                sira = row.get("r", str(son + 1))
                check(sira.isdigit() and int(sira) > son, "XLSX · Satır sırası bozuk.")
                son, hucreler = int(sira), {}
                for c in row.findall("{*}c"):
                    m = re.fullmatch(r"([A-Z]{1,3})(\d+)", c.get("r", ""))
                    check(m and int(m[2]) == son, "XLSX · Hücre adresi bozuk.")
                    j = 0
                    for harf in m[1]:
                        j = j * 26 + ord(harf) - 64
                    check(j not in hucreler, "XLSX · Yinelenen hücre.")
                    tur, v = c.get("t", "n"), c.findtext("{*}v")
                    if tur == "s":
                        check(v is not None and v.isdigit() and int(v) < len(metinler), "XLSX · Metin dizini geçersiz.")
                        yazili, v = hamlar[int(v)], metinler[int(v)]
                        bos_yazi(say, yazili, v, j)
                    elif tur in ("inlineStr", "str", "d"):
                        yazili = yazi(c) if tur == "inlineStr" else v or ""
                        v = hucre(yazili, satir=son, sutun=j)
                        bos_yazi(say, yazili, v, j)
                    elif tur == "b":
                        v = None if v is None else v == "1"
                    elif tur == "e":
                        v, say["hata_hucre"] = None, say["hata_hucre"] + 1
                        bos_yazi(say, "#", v, j)
                    else:
                        check(tur == "n", "XLSX · Hücre türü tanınmadı.")
                        k = c.get("s", "0")
                        v = None if v is None else deger(v, stil[int(k)] if k.isdigit() and int(k) < len(stil) else None, baslangic)
                    if v is not None:
                        check(j <= SUTUN, "BOYUT · Bir tabloda en çok 60 sütun okunur.")
                        hucreler[j] = v
                if hucreler:
                    check(len(satirlar) <= SATIR, "BOYUT · Bir tabloda en çok 50.000 satır okunur.")
                    satirlar.append((son, [hucreler.get(i) for i in range(1, max(hucreler) + 1)]))
            yield no, satirlar, None, say


def oku(yollar, ayni=lambda a, b: "aynı içerik" if a.anahtar == b.anahtar else None, izler=None):
    """Dosyaları okur. Döner: tablolar ve okunmayan sayfaların kaydı. Yol ve dosya adı hiçbir çıktıya girmez.

    ayni: iki tablo bir kez sayılacaksa nedeni, yoksa None. Tablo.anahtar ham içeriğin özetidir, yalnız bu kıyas içindir.
    izler: verilirse okunan baytların özeti sırayla eklenir. Yalnız onay.py kullanır, kullanıcının kararını bu veriye bağlar.
    """
    check(0 < len(yollar) <= DOSYA, "BOYUT · Bir keşifte 1–8 dosya verin.")
    tablolar, okunmayan, toplam = [], [], 0
    for no, ad in enumerate(yollar, 1):
        tani.asama("okuma")
        tani.yer(dosya=no)
        yol = local_path(ad)
        uzanti = yol.suffix.lower()
        check(uzanti in (".csv", ".xlsx"), "BİÇİM · Fırsat keşfi CSV ve XLSX okur. Makrolu veya eski Excel dosyasını XLSX olarak kaydedin.")
        check(yol.is_file(), "DOSYA · Yerel dosya bulunamadı.")
        check(0 < yol.stat().st_size <= MAX_BYTES, "BOYUT · Dosya boş veya 8 MiB'den büyük.")
        ham = yol.read_bytes()
        if izler is not None:
            izler.append(hashlib.sha256(ham).hexdigest())
        for sayfa, satirlar, neden, say in (csv_oku(ham) if uzanti == ".csv" else xlsx_oku(ham)):
            t = neden or kur(no, sayfa, satirlar, say)
            if isinstance(t, str):
                okunmayan.append(dict(dosya=no, sayfa=sayfa, neden=t))
                continue
            toplam += len(t.satirlar) * len(t.basliklar)
            check(toplam <= HUCRE, "BOYUT · Bir keşifte en çok 1.000.000 hücre okunur. Dönemi daraltın.")
            t.ad = f"T{len(tablolar) + 1}"
            if es := next(((x.ad, y) for x in tablolar if (y := ayni(x, t))), None):
                okunmayan.append(dict(dosya=no, sayfa=sayfa, neden=f"{es[0]} ile {es[1]}, bir kez sayıldı"))
                continue
            tablolar.append(t)
    tani.asama("kesif")
    return tablolar, okunmayan

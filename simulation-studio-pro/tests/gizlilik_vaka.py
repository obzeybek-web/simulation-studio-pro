"""Numara gizliliği testlerinin sahte verisi ve gözlemcisi: numara üretir, yerel biçimlerle yazar, hangi çıkışa düştüğünü adıyla döndürür.

Numaralar deneme dizisidir, kimseye ait değildir. Gözlemci ve iletiler numara yazmaz. Koşular iç bölümden geçer: onay penceresinin yerine yanitla() yanıt verir, gerisi gerçek yoldur.
"""
import csv
from datetime import datetime, timedelta
import io
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import firsat_vaka as v
import ic
import onay

PZT = datetime(2026, 3, 2)


def denetimli(bas):
    """Dokuz haneye TCKN denetim hanelerini ekler."""
    d = [int(c) for c in str(bas)]
    d.append((7 * sum(d[::2]) - sum(d[1::2])) % 10)
    return int("".join(map(str, [*d, sum(d) % 10])))


# Her türden iki ayrı dizi: içerik değişince çıktı değişiyorsa numaradan bir şey türetilmiş demektir.
KIMLIK = [[denetimli(b + 1001 * i) for i in range(5)] for b in (100000001, 400000007)]
CEP = [[b + 1007 * i for i in range(5)] for b in (5550001101, 5010002202)]
SABIT = [[b + 1007 * i for i in range(5)] for b in (2120001101, 4480002202)]
TUR = dict(kimlik=KIMLIK, cep=CEP, sabit=SABIT)
binlik = lambda x, a: f"{x:,}".replace(",", a)
alfabe = lambda x, sifir: "".join(chr(ord(sifir) + int(c)) if c.isdigit() else c for c in x)
bol = lambda x, *yer: [str(x)[a:b] for a, b in zip((0, *yer), (*yer, None))]
us = lambda x, n, a=",": f"{str(x)[0]}{a}{str(x)[1:]}{n}{len(str(x)) - 1}"

# Hakemin iki yazımı başta. Hepsi sayı gibi okunabilen veya sayıya çok benzeyen yazımlardır.
YAZIM = {
    "TR binlik nokta, virgül ve iki sıfır": lambda x: binlik(x, ".") + ",00", "EN binlik virgül": lambda x: binlik(x, ","),
    "EN binlik virgül, nokta ve iki sıfır": lambda x: binlik(x, ",") + ".00", "TR binlik nokta": lambda x: binlik(x, "."), "düz": str, "düz, virgül ve sıfır": lambda x: f"{x},0", "düz, nokta ve altı sıfır": lambda x: f"{x}.000000",
    "boşluk binlik": lambda x: binlik(x, " "), "boşluk binlik, virgül ve sıfır": lambda x: binlik(x, " ") + ",00", "bölünmez boşluk": lambda x: binlik(x, "\u00a0") + ",00", "dar bölünmez boşluk": lambda x: binlik(x, "\u202f") + ",00",
    "ince boşluk": lambda x: binlik(x, "\u2009"), "ince boşluk, virgül ve sıfır": lambda x: binlik(x, "\u2009") + ",00", "kesme binlik": lambda x: binlik(x, "'"), "kesme binlik, nokta ve sıfır": lambda x: binlik(x, "'") + ".00", "eğik kesme binlik": lambda x: binlik(x, "’"), "alt çizgi binlik": lambda x: binlik(x, "_"),
    "eksi": lambda x: "-" + binlik(x, ".") + ",00", "uzun eksi": lambda x: f"−{x}", "artı": lambda x: f"+{x}", "ayraç içinde": lambda x: f"({binlik(x, '.')},00)", "sonda eksi": lambda x: f"{x}-", "sonda virgül tire": lambda x: binlik(x, ".") + ",-",
    "üs, virgül": lambda x: us(x, "E+"), "üs, nokta ve küçük e": lambda x: us(x, "e", "."), "üs, sıfır": lambda x: f"{x}E0", "üs, eksi": lambda x: f"{x}00E-2", "üs, on üzeri": lambda x: us(x, "×10^"),
    "tam genişlikte rakam": lambda x: alfabe(str(x), "０"), "tam genişlikte, TR binlik": lambda x: alfabe(binlik(x, ".") + ",00", "０"), "Arap rakamı": lambda x: alfabe(str(x), "٠"), "Arap rakamı, EN binlik": lambda x: alfabe(binlik(x, ","), "٠"),
    "yumuşak tire": lambda x: "\u00ad".join(bol(x, 3, 6)), "yön işareti": lambda x: f"\u202a{x}\u202c", "sıfır genişlik": lambda x: "\u200b".join(bol(x, 3, 6)) + ",00",
    "başta sıfır": lambda x: f"0{x}", "başta üç sıfır, ondalıklı": lambda x: f"000{x},00", "başta sıfır, TR binlik": lambda x: "0" + binlik(x, ".") + ",00", "çok uzun ondalık": lambda x: f"{x}," + "0" * 45, "metin işareti": lambda x: f"'{x}", "tırnak içinde": lambda x: f'"{x}"',
    "bozuk binlik": lambda x: ".".join(bol(x, -6, -3)) + ",00", "bozuk EN binlik": lambda x: ",".join(bol(x, 1, 4, 7)), "ikili binlik": lambda x: ".".join(bol(x, 2, 4, 6, 8)), "iki ondalık": lambda x: binlik(x, ".") + ".00", "TR binlik nokta ve üç sıfır": lambda x: binlik(x, ".") + ".000", "çift boşluk": lambda x: "  ".join(bol(x, 3, 6)), "yuvarlama artığı": lambda x: f"{x},0000019"}
# Birim yazılı olsa da denetim hanesi tutan numara ile bütün sütunu dolduran telefon kalıbı korunur.
BIRIMLI = {"TL sonda": lambda x: binlik(x, ".") + ",00 TL", "₺ başta": lambda x: f"₺{x}", "TL bitişik": lambda x: f"{x}TL", "adet": lambda x: binlik(x, ",") + " adet"}
# Kimlik numarasının içine düşmüş ondalık. Hanesi denetlenebildiği için sütunun çoğunda tutuyorsa rastlantı değildir.
KESIRLI = {"kuruşa kaymış": lambda x: ",".join(bol(x, -2)), "binde birine kaymış": lambda x: ".".join(bol(x, -3)), "altı haneli kesir": lambda x: ".".join(bol(x, -6)), "gerçek kesirli": lambda x: f"{x},50"}
TELEFON = {"alan kodu virgül": lambda x: ",".join(bol(x, 3)), "alan kodu nokta": lambda x: ".".join(bol(x, 3)), "sıfır, alan kodu, virgül": lambda x: "0" + ",".join(bol(x, 3)), "noktalı": lambda x: "0" + ".".join(bol(x, 3, 6, 8)), "ülke kodu": lambda x: f"90{x}",
           "ülke kodu, TR binlik": lambda x: binlik(int(f"90{x}"), ".") + ",00", "ülke kodu, EN binlik": lambda x: binlik(int(f"90{x}"), ","), "artı ülke": lambda x: "+90 " + " ".join(bol(x, 3, 6, 8)), "ayraçlı": lambda x: "0 ({}) {}-{}-{}".format(*bol(x, 3, 6, 8)), "çift sıfır": lambda x: f"0090{x}"}


def yinele(degerler, gunler=28):
    """(gün, numara, puan): beş numara döner, her cumartesi üç kayıt var. Yük, ilişki ve özet hesaplarının hepsi açılabilir."""
    return [(PZT + timedelta(days=g), degerler[(g + j) % 5], 10 + (g + j) % 5) for g in range(gunler) for j in range(3 if g % 7 == 5 else 1)]


def csv_yaz(yol, baslik, satirlar, ayrac=";", tirnak=csv.QUOTE_MINIMAL, kodlama="utf-8"):
    m = io.StringIO(newline="")
    csv.writer(m, delimiter=ayrac, quoting=tirnak).writerows([baslik, *[[v.tr_yaz(h) for h in r] for r in satirlar]])
    Path(yol).write_bytes(m.getvalue().encode(kodlama))
    return yol


def yanitla(*kararlar, **ek):
    """Onay penceresinin yerine geçen işlev. kararlar: "T1:2=haric". Verilmezse pencerenin ilk hâli onaylanır: şüpheli sütunun kararı boştur ve komut durmalıdır.
    ek: yanıtın öbür alanları, roller={"T1:3": "miktar"} gibi. Verilen sütunlar ilk hâlin üstüne yazılır."""
    def sor(taslak):
        y = onay.ilk_durum(taslak)
        y["supheli"].update(k.split("=") for k in kararlar)
        for alan, d in ek.items():
            y[alan] = {**y[alan], **d} if isinstance(d, dict) else d
        return y
    return sor


def cagir(hedef, *dosyalar, ek=(), sor=None):
    """İç bölüm. Döner: Sonuc ve yazılan her şey (ekran, hata, klasördeki dosyalar). Komut dursa da klasöre bakılır. Sonuc.hesap çıkış değildir, burada yer almaz."""
    s = ic.calistir(["firsat", *[x for d in dosyalar for x in ("--dosya", str(d))], "--yerel-izin", "--cikti", str(hedef), *ek], sor or yanitla())
    yazilan = {p.name: p.read_text(encoding="utf-8") for p in sorted(Path(hedef).iterdir())} if Path(hedef).is_dir() else {}
    return s, {"ekran": s.ekran, "hata": s.hata, **yazilan}


def uretildi(s, yazilan):
    """Koşu gerçekten sonuç üretti mi. Reddedilen veya boş dönen komutta "çıktıda yok" denetimi bir şey göstermez."""
    y = s.yapi or {}
    return (s.kod == 0 and not s.hata and set(yazilan) == {"ekran", "hata", "kesif.json", "kesif.md"} and bool(y.get("veri")) and all(t["satir"] and t["sutunlar"] for t in y["veri"])
            and json.loads(yazilan["kesif.json"])["icerik_ozeti"] == y["icerik_ozeti"] and y["icerik_ozeti"] in yazilan["kesif.md"])


def kos(hedef, *dosyalar, ek=(), sor=None):
    """Döner: çıkış kodu, kapıdan önceki tam kayıt veya None, yazılan her şey. Sıfırla biten koşu sonuç üretmemişse sınama boşa düşmüştür."""
    s, yazilan = cagir(hedef, *dosyalar, ek=ek, sor=sor)
    if s.kod == 0 and not uretildi(s, yazilan):
        raise AssertionError("koşu bitti ama sonuç üretmedi, sınama boşa düştü")
    return s.kod, s.hesap and json.loads(json.dumps(s.hesap, ensure_ascii=False)), yazilan


def duz(metin):
    """Rakamlar arasındaki ayırıcılar atılmış metin."""
    return re.sub(r"(?<=\d)[.,\s'](?=\d)", "", metin)


def cikislar(tam, yazilan, sutunlar, degerler):
    """Sütunların içeriğinin düştüğü çıkışların adları. Değer döndürmez."""
    adi = lambda r: any(f"“{s}" in json.dumps(r.get(alan, ""), ensure_ascii=False) for alan in ("kaynak", "neden", "olcumler", "soru") for s in sutunlar)
    s = [ad for ad, metin in yazilan.items() if any(str(d) in duz(metin) for d in degerler)]
    s = [f"ham numara: {x}" for x in s]
    if tam:
        satir = [x for t in tam["veri"] for x in t["sutunlar"] if x.split(":")[0] in sutunlar]
        s += ["özet: ortanca ve %90"] if any("ortanca" in x for x in satir) else []
        s += ["deney"] if any(map(adi, tam["deneyler"])) else []
        s += ["ilişki"] if any("değişince" in r["soru"] and adi(r) for r in tam["cekimser"]) else []
        s += ["hazırlık veya çekimser"] if any(adi(r) and "değişince" not in r["soru"] for r in tam["hazirlik"] + tam["cekimser"]) else []
        s += ["bağlantı"] if any(f"“{x}" in g["anahtar"] for g in tam["baglantilar"] for x in sutunlar) else []
    return s


def korunan(tam, sutunlar):
    """Bu sütunların hepsi kişisel sayılmış mı."""
    satir = [x for t in tam["veri"] for x in t["sutunlar"] if x.split(":")[0] in sutunlar]
    return bool(satir) and all("KİŞİSEL OLABİLİR" in x for x in satir)

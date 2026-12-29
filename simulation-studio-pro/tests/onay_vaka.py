"""Kullanıcı onayı testlerinin sahte tabloları: dördüncü incelemenin beş örneği ve eşdeğerleri. Hepsi 30 satırdır.

Numaralar üretilmiş deneme dizisidir, kimseye ait değildir. Her örnek iki ayrı diziyle kurulur: numara değişince çıktının tek harfi değişmemelidir. Dönen adlar numara taşımaz.
"""
from datetime import timedelta
import re

import gizlilik_vaka as g

ONAY, KISISEL, HUCRE = "onay", "kişisel", "hücre"  # Beklenen davranış: sütun karar bekler, bütünüyle gizlenir veya yalnız numaralı hücreler okunmaz.
gun = lambda i: g.PZT + timedelta(days=i)


def kimlikler(bas, kac=30, son="0"):
    """Son hanesi (veya son iki hanesi) sıfır olan, denetim haneleri tutan sahte TCKN dizisi. İlk hane 1'dir."""
    cikti, b = [], bas
    while len(cikti) < kac:
        x = str(g.denetimli(b))
        if x.endswith(son) and (son != "0" or not x.endswith("00")):
            cikti.append(int(x))
        b += 1
    return cikti


SIFIR = [kimlikler(100_200_301), kimlikler(170_400_511)]
CIFT = [kimlikler(100_200_301, son="00"), kimlikler(170_400_511, son="00")]
CEP = [[b + 1_007 * i + (i % 10 == 9 and 1) for i in range(30)] for b in (5_550_001_101, 5_320_002_202)]
CEP = [[x + 1 if x % 10 == 0 else x for x in d] for d in CEP]  # Son hane sıfır değil.
CEP_SIFIR = [[x // 10 * 10 for x in d] for d in CEP]
UZUN = lambda dizi: [g.denetimli(b + 1_001 * i) for b in ((120_300_457, 160_500_613)[dizi],) for i in range(30)]
ACIK = [[x for x in UZUN(d) if x % 10] for d in (0, 1)]  # Sonu sıfır olmayan açık TCKN.

tr = lambda x, hane=2: f"{x:,.{hane}f}".translate(str.maketrans(",.", ".,"))
kay = lambda x, k: (lambda s: (s[:-k], s[-k:].rstrip("0")))(str(x))  # Virgül k hane kayar, sondaki sıfırlar düşer.
yaz = lambda x, k, a=",": a.join(filter(None, kay(x, k)))
yazbin = lambda x, k: ",".join(filter(None, (g.binlik(int(kay(x, k)[0]), "."), kay(x, k)[1])))
excel = lambda x, k: float(yaz(x, k, "."))
tutar = lambda i: 250_000.25 + 37 * i  # 250–252 bin arası, hepsi 25 kuruşlu. 0250 ve 0251 kullanılan alan kodu değildir, eşlikçinin kendisi soru çıkarmaz.
kucuk = lambda i: 100.25 + i  # 100–114 lira.

# ad: (başlıklar, hücreler(dizi), beklenen, numaralı satırlar). Hücre metinse CSV, sayıysa Excel yazılır.
VAKA = {}


def ekle(ad, basliklar, hucre, beklenen, yerler=None):
    VAKA[ad] = (basliklar, hucre, beklenen, yerler)


IKI = ("Miktar", "Tutar (TL)")
TEK = lambda f: lambda d: [f(d) if i == 17 else tr(tutar(i)) for i in range(30)]
TEKX = lambda f: lambda d: [f(d) if i == 17 else tutar(i) for i in range(30)]
# 1a ve eşdeğerleri: 29 olağan tutar, tek kaymış TCKN.
for k in (2, 3):
    ekle(f"1a, bölü {10 ** k}, CSV", IKI, TEK(lambda d, k=k: yazbin(SIFIR[d][3], k)), ONAY, {17})
    ekle(f"1a, bölü {10 ** k}, düz CSV", IKI, TEK(lambda d, k=k: yaz(SIFIR[d][3], k)), ONAY, {17})
    ekle(f"1a, bölü {10 ** k}, Excel", IKI, TEKX(lambda d, k=k: excel(SIFIR[d][3], k)), ONAY, {17})
    ekle(f"1a, bölü {10 ** k}, iki sıfır, CSV", IKI, TEK(lambda d, k=k: yazbin(CIFT[d][3], k)), ONAY, {17})
    ekle(f"1a, bölü {10 ** k}, iki sıfır, Excel", IKI, TEKX(lambda d, k=k: excel(CIFT[d][3], k)), ONAY, {17})
ekle("1a, bölü 100, hücrede birim", ("Tutar", "Tutar (TL)"), lambda d: [(yazbin(SIFIR[d][3], 2) if i == 17 else tr(tutar(i))) + " TL" for i in range(30)], ONAY, {17})
ekle("1a, bölü 100, eksi", IKI, TEK(lambda d: "-" + yazbin(SIFIR[d][3], 2)), ONAY, {17})
ekle("1a, bölü 100, üs", IKI, TEK(lambda d: f"{str(SIFIR[d][3])[0]},{str(SIFIR[d][3])[1:-1]}E+8"), HUCRE, {17})  # Üslü yazım CSV'de sayı olarak okunmaz, hücre okunamayan sayılır.
ekle("1a, bölü 10, Excel", ("Tutar (TL)",), TEKX(lambda d: SIFIR[d][3] // 10), ONAY, {17})  # On haneli tam sayı da öbür kaymalar gibi sorulur.
ekle("1a, bölü 10.000, Excel", IKI, lambda d: [excel(SIFIR[d][3], 4) if i == 17 else 250_000 + 137 * i for i in range(30)], ONAY, {17})
# Aynı büyüklükte eşlikçi tutarlar şüpheli hücreye kefil olamaz.
ekle("1a, 28 tutar 9 haneli, Excel", IKI, lambda d: [excel(SIFIR[d][3], 2) if i == 17 else 200_300_400.3 + 1_000_004 * i for i in range(29)] + [300.5], ONAY, {17})
# 1b: açık ve kaymış TCKN birlikte.
ekle("1b, CSV", ("Tutar (TL)",), lambda d: [f"{ACIK[d][i]},50" if i < 14 else yaz(SIFIR[d][i], 2) if i < 29 else tr(1_000_000.25) for i in range(30)], KISISEL)
ekle("1b, Excel", IKI, lambda d: [ACIK[d][i] + .5 if i < 14 else excel(SIFIR[d][i], 2) if i < 29 else 1_000_000.25 for i in range(30)], KISISEL)
ekle("1b, bölü 1000", ("Tutar (TL)",), lambda d: [f"{ACIK[d][i]},50" if i < 14 else yaz(SIFIR[d][i], 3) if i < 29 else tr(1_000_000.25) for i in range(30)], KISISEL)
ekle("1b, sekiz açık yedi kaymış", ("Tutar (TL)",), lambda d: [f"{ACIK[d][i]},50" if i < 8 else yaz(SIFIR[d][i], 2) if i < 15 else tr(tutar(i)) for i in range(30)], KISISEL)
# 1c: bütün sütun aynı kaymış yazımla.
for k in (2, 3):
    ekle(f"1c, bölü {10 ** k}, CSV", IKI, lambda d, k=k: [yaz(x, k) for x in SIFIR[d]], KISISEL)
    ekle(f"1c, bölü {10 ** k}, Excel", IKI, lambda d, k=k: [excel(x, k) for x in SIFIR[d]], KISISEL)
ekle("1c, bölü 10, Excel", ("Tutar (TL)",), lambda d: [x // 10 for x in SIFIR[d]], KISISEL)
ekle("1c, iki sıfır, Excel", IKI, lambda d: [excel(x, 2) for x in CIFT[d]], KISISEL)
ekle("1c, on iki kaymış on sekiz tutar", IKI, lambda d: [yaz(SIFIR[d][i], 2) if i % 5 < 2 else tr(tutar(i)) for i in range(30)], HUCRE, {i for i in range(30) if i % 5 < 2})
# 2a: açık cepler eşiği yükseltiyordu, kaymış cep altında kalıyordu.
ekle("2a, CSV", ("Tutar (TL)",), lambda d: [g.binlik(CEP[d][i], ".") + ",00" if i < 14 else tr(kucuk(i - 14)) if i < 28 else tr(100_000.25) if i == 28 else yazbin(CEP[d][29], 2) for i in range(30)], KISISEL)
ekle("2a, Excel", IKI, lambda d: [CEP[d][i] if i < 14 else kucuk(i - 14) if i < 28 else 100_000.25 if i == 28 else excel(CEP[d][29], 2) for i in range(30)], KISISEL)
ekle("2a, dokuz açık cep", ("Tutar (TL)",), lambda d: [g.binlik(CEP[d][i], ".") + ",00" if i < 9 else tr(kucuk(i - 9)) if i < 28 else tr(100_000.25) if i == 28 else yazbin(CEP[d][29], 2) for i in range(30)], ONAY, {*range(9), 29})
ekle("2a, dokuz açık cep, sonu sıfır", ("Tutar (TL)",), lambda d: [g.binlik(CEP[d][i], ".") + ",00" if i < 9 else tr(kucuk(i - 9)) if i < 28 else tr(100_000.25) if i == 28 else yazbin(CEP_SIFIR[d][29], 2) for i in range(30)], ONAY, {*range(9), 29})
ekle("2a, dokuz açık cep, bölü 1000", ("Tutar (TL)",), lambda d: [g.binlik(CEP[d][i], ".") + ",00" if i < 9 else tr(kucuk(i - 9)) if i < 28 else tr(100_000.25) if i == 28 else yazbin(CEP[d][29], 3) for i in range(30)], ONAY, {*range(9), 29})
ekle("2a, açık cep yok", IKI, lambda d: [yazbin(CEP[d][29], 2) if i == 17 else tr(kucuk(i)) for i in range(30)], ONAY, {17})
# 2b: açık ve şüpheli çoğunluk.
ekle("2b, CSV", ("Tutar (TL)",), lambda d: [g.binlik(CEP[d][i], ".") + ",00" if i < 14 else yazbin(CEP[d][i], 2) if i < 29 else tr(100_000.25) for i in range(30)], KISISEL)
ekle("2b, Excel", IKI, lambda d: [CEP[d][i] if i < 14 else excel(CEP[d][i], 2) if i < 29 else 100_000.25 for i in range(30)], KISISEL)
ekle("2b, açık cep yok", IKI, lambda d: [yazbin(CEP[d][i], 2) if i < 29 else tr(100_000.25) for i in range(30)], ONAY, set(range(29)))
ekle("2b, ülke kodlu", ("Tutar (TL)",), lambda d: [f"90{CEP[d][i]}" if i < 14 else yaz(int(f"90{CEP[d][i]}"), 2) if i < 29 else tr(100_000.25) for i in range(30)], KISISEL)
# Karışık telefon ve TCKN.
ekle("karışık, açık cep ve kaymış TCKN", ("Tutar (TL)",), lambda d: [g.binlik(CEP[d][i], ".") + ",00" if i < 8 else yaz(SIFIR[d][i], 2) if i < 16 else tr(tutar(i)) for i in range(30)], KISISEL)
ekle("karışık, açık TCKN ve kaymış cep", ("Tutar (TL)",), lambda d: [f"{ACIK[d][i]},50" if i < 8 else yazbin(CEP[d][i], 2) if i < 16 else tr(tutar(i)) for i in range(30)], KISISEL)
ekle("karışık, tek açık TCKN ve tek kaymış cep", IKI, lambda d: [f"{ACIK[d][3]},50" if i == 5 else yazbin(CEP[d][3], 2) if i == 17 else tr(tutar(i)) for i in range(30)], ONAY, {5, 17})
ekle("karışık, tek açık cep ve tek kaymış TCKN", ("Tutar (TL)",), lambda d: [CEP[d][3] if i == 5 else excel(SIFIR[d][3], 2) if i == 17 else tutar(i) for i in range(30)], ONAY, {5, 17})
UC = [kimlikler(100_200_301, 6, "000"), kimlikler(170_400_511, 6, "000")]  # Sonu 000 olan sahte TCKN.
SABIT = [[b + 1_007 * i for i in range(30)] for b in (2_120_001_101, 4_480_002_202)]
sonla = lambda x, z: x // 10 ** z * 10 ** z  # Telefonun son z hanesi sıfır olur.
acikyaz = lambda x: "+90 {} {} {} {}".format(*g.bol(x, 3, 6, 8))
KULLANILAN = {*map(str, range(500, 600)), "800", "850", *"212 216 222 224 226 228 232 236 242 246 248 252 256 258 262 264 266 272 274 276 282 284 286 288 312 318 322 324 326 328 332 338 342 344 346 348 352 354 356 358 362 364 366 368 370 372 374 376 378 380 382 384 386 388 392 412 414 416 422 424 426 428 432 434 436 438 442 446 452 454 456 458 462 464 466 472 474 476 478 482 484 486 488".split()}
TEL_KALIP = re.compile(r"(?:5\d\d|[2-4][1-9][02468]|8[05]0)(?!0000000)\d{7}")


def olabilir(x):
    """Paketten bağımsız ölçüt: virgül ve uçtaki sıfırlar atılınca kalan haneler, sona sıfır eklenerek telefona veya denetimi tutan TCKN'ye tamamlanıyor mu."""
    ham = f"{x:.15g}" if isinstance(x, float) else str(x)
    s, yuzbinlik = re.sub(r"\D", "", ham).strip("0"), re.fullmatch(r"-?\d{6}\.\d\d?", ham)  # Yüz binlik küsuratlı tutarda yalnız kullanılan alan kodu aranır.
    t = s.ljust(11, "0")
    return bool(s) and (len(t) == 11 and str(g.denetimli(int(t[:9]))) == t or any(s.startswith(on) and TEL_KALIP.fullmatch(s[len(on):].ljust(10, "0")) and (not yuzbinlik or s[len(on):][:3] in KULLANILAN) for on in ("", "90", "900")))


def tutarlar(taban, adim, kac, hane=0):
    """Hiçbiri numaraya benzemeyen gerçek tutarlar. Eşlikçinin kendisi soru çıkarmaz, soru yalnız sınanan hücreden gelir."""
    cikti, i = [], 0
    while len(cikti) < kac:
        x = round(taban + adim * i, hane) if hane else taban + adim * i
        cikti += [] if olabilir(x) else [x]
        i += 1
    return cikti


# İkinci incelemede (1fd21a0a…) bulunan kaçışlar. Son alan: "gercek" yanıtı kabul edilir mi. Tür sütunu "onay" ise karar beklenir, "kişisel" ise hiçbir karar açmaz.
KACIS = {}


def kacis(ad, basliklar, hucre, beklenen, yerler, acilir=False):
    KACIS[ad] = (basliklar, hucre, beklenen, yerler, acilir)


_sekiz = lambda d, f: [f((5_551_000_001, 5_321_000_001)[d] + i) for i in range(8)]
kacis("H1, sekiz açık cep ve sonu 000 olan TCKN /1000, CSV", ("Tutar (TL)",), lambda d: [*_sekiz(d, str), *["100"] * 8, "100.000", "20.000.000", g.binlik(UC[d][1] // 1000, ".") + ",000"], ONAY, {*range(8), 18})
kacis("H1, sekiz açık cep ve sonu 000 olan TCKN /1000, Excel", ("Tutar (TL)",), lambda d: [*_sekiz(d, int), *[100] * 8, 100_000, 20_000_000, UC[d][1] // 1000], ONAY, {*range(8), 18})
kacis("H1, sekiz açık cep ve 9005XX /100, CSV", ("Tutar (TL)",), lambda d: [*_sekiz(d, str), *["100"] * 8, "100.000", "20.000.000", yaz(int(f"900{CEP[d][4]}"), 2)], ONAY, {*range(8), 18})
BUYUK = tutarlar(120_000_000_017, 1_000_000_019, 30)
_bicim = {"artı 90, boşluklu": lambda d, i: acikyaz(CEP[d][i]), "TC etiketi": lambda d, i: f"TC: {SIFIR[d][i]}", "Tel etiketi": lambda d, i: f"Tel. 0{CEP[d][i]}", "0090": lambda d, i: f"0090{CEP[d][i]}"}
for _ad, _f in _bicim.items():
    kacis(f"H2, üç {_ad}, üç kaymış cep, dört tutar", ("Tutar (TL)",), lambda d, f=_f: [f(d, i) if i < 3 else yaz(CEP[d][i], 2) if i < 6 else tr(tutar(i)) for i in range(10)], KISISEL, set(range(6)))
    # On iki haneli gerçek tutarlar açık numaraya "rastlantı" diye kefil oluyordu, "gercek" yanıtı kabul ediliyordu.
    kacis(f"H2, üç {_ad}, üç kaymış cep, dört on iki haneli tutar", ("Tutar (TL)",), lambda d, f=_f: [f(d, i) if i < 3 else yaz(CEP[d][i], 2) if i < 6 else str(BUYUK[i]) for i in range(10)], KISISEL, set(range(6)))
    kacis(f"H2, bir {_ad}, iki kaymış cep, 27 on iki haneli tutar", ("Tutar (TL)",), lambda d, f=_f: [f(d, 3) if i == 5 else yaz(CEP[d][i], 2) if i in (9, 17) else str(BUYUK[i]) for i in range(30)], ONAY, {5, 9, 17})
    kacis(f"H2, bir {_ad}, iki kaymış cep, 27 tutar", ("Tutar (TL)",), lambda d, f=_f: [f(d, 3) if i == 5 else yaz(CEP[d][i], 2) if i in (9, 17) else tr(tutar(i)) for i in range(30)], ONAY, {5, 9, 17})
kacis("H2, Excel, bir artı 90 metni, iki kaymış cep", ("Tutar (TL)",), lambda d: [acikyaz(CEP[d][3]) if i == 5 else excel(CEP[d][i], 2) if i in (9, 17) else tutar(i) for i in range(30)], ONAY, {5, 9, 17})
for _ad, _x, _k in (("5XX12345", lambda d: sonla(CEP[d][3], 2), 2), ("905XX12345", lambda d: int(f"90{sonla(CEP[d][3], 2)}"), 2), ("5XX1234,5", lambda d: sonla(CEP[d][3], 2), 3), ("5XX1234", lambda d: sonla(CEP[d][3], 3), 3)):
    kacis(f"H3, tek {_ad}, CSV", IKI, TEK(lambda d, x=_x, k=_k: yaz(x(d), k)), ONAY, {17}, True)
    kacis(f"H3, tek {_ad}, Excel", IKI, TEKX(lambda d, x=_x, k=_k: excel(x(d), k)), ONAY, {17}, True)
# Aynı bulgunun bir hane daha kaymış hâli: yüz binlik kuruşlu tutar gibi görünür.
for _ad, _x, _k in (("5XX123,45", lambda d: sonla(CEP[d][3], 2), 4), ("5XX123,4", lambda d: sonla(CEP[d][3], 3), 4), ("212123,45", lambda d: sonla(SABIT[0][3 + d], 2), 4), ("sonu 000 olan TCKN /100000", lambda d: UC[d][1], 5)):
    kacis(f"H3, tek {_ad}, CSV", IKI, TEK(lambda d, x=_x, k=_k: yazbin(x(d), k)), ONAY, {17}, True)
    kacis(f"H3, tek {_ad}, Excel", IKI, TEKX(lambda d, x=_x, k=_k: excel(x(d), k)), ONAY, {17}, True)
kacis("H3, üç açık cep ve üç 5XX123,45", ("Tutar (TL)",), lambda d: [CEP[d][i] if i < 3 else excel(sonla(CEP[d][i], 2), 4) if i < 6 else tutar(i) for i in range(30)], ONAY, set(range(6)))
kacis("H3, on 5XX1234,5 ve on 5XX1234,56, CSV", IKI, lambda d: [yaz(sonla(CEP[d][i], 2 if i < 10 else 1), 3) for i in range(20)], ONAY, set(range(20)), True)
kacis("H3, on 5XX1234,5 ve on 5XX1234,56, Excel", IKI, lambda d: [excel(sonla(CEP[d][i], 2 if i < 10 else 1), 3) for i in range(20)], ONAY, set(range(20)), True)
for _n in (29, 30, 199):
    kacis(f"H4, tek TCKN /100, {_n} dokuz haneli tutar, CSV", IKI, lambda d, n=_n: [yaz(SIFIR[d][3], 2), *(tr(x, 1).replace(".", "") for x in tutarlar(111_111_111.3, 1_000_003, n, 1))], ONAY, {0}, True)
    kacis(f"H4, tek TCKN /100, {_n} dokuz haneli tutar, Excel", IKI, lambda d, n=_n: [excel(SIFIR[d][3], 2), *tutarlar(111_111_111.3, 1_000_003, n, 1)], ONAY, {0}, True)
kacis("H4, sonu 00 olan TCKN /100, 199 dokuz haneli tam tutar", IKI, lambda d: [CIFT[d][3] // 100, *tutarlar(111_111_111, 1_000_003, 199)], ONAY, {0}, True)
kacis("H5, tek TCKN /10000, on 1,2345 ve 2.000.000, CSV", IKI, lambda d: [*["1,2345"] * 10, "2.000.000", yaz(ACIK[d][3], 4)], ONAY, {11}, True)
kacis("H5, tek TCKN /10000, on 1,2345 ve 2.000.000, Excel", IKI, lambda d: [*[1.2345] * 10, 2_000_000, excel(ACIK[d][3], 4)], ONAY, {11}, True)

BES = ("1a, bölü 100, CSV", "1a, bölü 1000, CSV", "1a, bölü 100, Excel", "1a, bölü 1000, Excel", "1b, CSV", "1b, Excel", "1c, bölü 100, CSV", "1c, bölü 100, Excel", "2a, CSV", "2a, Excel", "2b, CSV", "2b, Excel")  # Ret kaydındaki beş örnek, CSV ve Excel.


def tablo(baslik, hucreler):
    """Günlük kayıt ve etkilenmeyen bir puan sütunu. Özet, yük deneyi ve ilişki satırı açılabilir."""
    return ("Tarih", baslik, "Puan"), [(gun(i), h, 5 + i * 7 % 23) for i, h in enumerate(hucreler)]

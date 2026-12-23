"""Örneklem aralıkları. Yalnız sayımdan gelen belirsizliği verir, varsayımın doğruluğunu değil.

Bütün aralıklar iki yanlı %95'tir. Hesaplanamayan aralık None döner, sıfır genişlikle gösterilmez.
"""
from itertools import count
from math import exp, lgamma, log, log1p, sqrt
from statistics import NormalDist

Z = NormalDist().inv_cdf(.975)
EN_AZ = 10  # Ortalama aralığı için en az tekrar. Altında t yaklaşımı güvenilir değildir.
AZAMI_ADIM = 10_000  # Aşılırsa hesap açık hatayla durur, yaklaşık sonuç verilmez.


def yuvarla(x):
    return None if x is None else [yuvarla(v) for v in x] if isinstance(x, (list, tuple)) else round(x, 6)


def oran(x, n):
    """Wilson aralığı. x = 0 veya x = n iken de sıfır genişlik vermez."""
    if not n:
        return None
    p, k = x / n, Z * Z / n
    orta, yari = p + k / 2, Z * sqrt(p * (1 - p) / n + k / n / 4)
    return [0.0 if x == 0 else (orta - yari) / (1 + k), 1.0 if x == n else (orta + yari) / (1 + k)]


def eslenmis(yalniz_a, yalniz_b, n):
    """Aynı tekrarda iki oranın farkı (a − b). Agresti–Min: dört hücreye yarımşar gözlem eklenir."""
    if not n:
        return None
    b, c, t = yalniz_a + .5, yalniz_b + .5, n + 2
    d = (b - c) / t
    yari = Z * sqrt(b + c - (b - c) ** 2 / t) / t
    return [max(-1.0, d - yari), min(1.0, d + yari)]


def t_kritik(v):
    """Student t %97,5 noktası. v ≥ 9 için üç terimli açılım, hata 0,001'in altında."""
    z = Z
    return (z + (z**3 + z) / (4 * v) + (5 * z**5 + 16 * z**3 + 3 * z) / (96 * v**2)
            + (3 * z**7 + 19 * z**5 + 17 * z**3 - 15 * z) / (384 * v**3))


def t_kuyrugu(t, v):
    """P(T > t), t ≥ 0, v serbestlik derecesi. Tamamlanmamış beta fonksiyonundan kesin hesap."""
    a, b, x = v / 2, .5, v / (v + t * t)
    if not 0 < x < 1:
        return .5 if x >= 1 else 0.0
    on = exp(lgamma(a + b) - lgamma(a) - lgamma(b) + a * log(x) + b * log1p(-x))
    if x < (a + 1) / (a + b + 2):
        return on * surekli_kesir(a, b, x) / a / 2
    return (1 - on * surekli_kesir(b, a, 1 - x) / b) / 2


def t_noktasi(v, kuyruk):
    """Tek yanlı kuyruk payı verilen Student t noktası. Eşzamanlı aralıklarda çok küçük paylar için de kesindir."""
    ust = 1.0
    while t_kuyrugu(ust, v) > kuyruk:
        ust *= 2
    return ikiye_bol(lambda t: kuyruk - t_kuyrugu(t, v), 0.0, ust)


def es_zamanli(degerler, m):
    """m aralığın tamamı birlikte en az %95 (Bonferroni). Döner: ortalama ve aralık. Ondan az tekrarda aralık yoktur."""
    n = len(degerler)
    ort = sum(degerler) / n
    if n < EN_AZ:
        return ort, None
    sapma = sqrt(sum((x - ort) ** 2 for x in degerler) / (n - 1))
    yari = t_noktasi(n - 1, .025 / m) * sapma / sqrt(n)
    return ort, [ort - yari, ort + yari]


def ortalama(n, toplam, kareler):
    """Tam sayı toplamlarından ortalama, standart sapma ve aralık."""
    if not n:
        return dict(ort=None, sapma=None, aralik=None)
    ort = toplam / n
    if n < 2:
        return dict(ort=yuvarla(ort), sapma=None, aralik=None)
    sapma = sqrt(max(0, n * kareler - toplam * toplam) / (n * (n - 1)))
    yari = t_kritik(n - 1) * sapma / sqrt(n) if n >= EN_AZ else None
    return dict(ort=yuvarla(ort), sapma=yuvarla(sapma),
                aralik=None if yari is None else yuvarla([ort - yari, ort + yari]))


def ikiye_bol(f, alt, ust):
    """Artan f için f(x) = 0 kökü."""
    for _ in range(200):
        orta = (alt + ust) / 2
        if orta in (alt, ust):
            break
        alt, ust = (orta, ust) if f(orta) < 0 else (alt, orta)
    return (alt + ust) / 2


def poisson_altinda(k, m):
    """P(X ≤ k), X ~ Poisson(m)."""
    if k < 0:
        return 0.0
    if m <= 0:
        return 1.0
    return min(1.0, sum(exp(i * log(m) - m - lgamma(i + 1)) for i in range(k + 1)))


def poisson(n):
    """Gözlenen n olayın beklenen değeri için kesin (Garwood) aralık."""
    ust = n + 10 * sqrt(n + 1) + 10
    return [0.0 if n == 0 else ikiye_bol(lambda m: .975 - poisson_altinda(n - 1, m), 0.0, ust),
            ikiye_bol(lambda m: .025 - poisson_altinda(n, m), 0.0, ust)]


def lgamma_farki(x, d):
    """lnΓ(x + d) − lnΓ(x). Büyük x'te birbirine yakın iki dev sayı çıkarılmaz, basamak kaybı olmaz."""
    if x < 30:
        return lgamma(x + d) - lgamma(x)
    artik = lambda v: (1 / 12 - (1 / 360 - 1 / (1260 * v * v)) / (v * v)) / v  # Stirling serisinin kalanı.
    return (x - .5) * log1p(d / x) + d * (log(x + d) - 1) + artik(x + d) - artik(x)


def surekli_kesir(a, b, x):
    """Tamamlanmamış beta fonksiyonunun sürekli kesri. x, (a + 1) / (a + b + 2) değerini aşmamalı."""
    sifirsiz = lambda v: v if abs(v) > 1e-300 else 1e-300
    c, d = 1.0, 1 / sifirsiz(1 - (a + b) * x / (a + 1))
    h = d
    for m in range(1, AZAMI_ADIM):
        for pay in (m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)), -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))):
            c, d = sifirsiz(1 + pay / c), 1 / sifirsiz(1 + pay * d)
            h *= c * d
        if abs(c * d - 1) < 1e-15:
            return h
    raise ValueError("Olasılık hesabı yakınsamadı. Kesitin sürelerini denetleyin.")


# Gözlenen n olay ve sure sonrasında yeni_sure içindeki olay sayısı. Hız belirsizliği Gamma(n + 1/2, sure) ile
# taşınır, sayı negatif binom dağılır. Olasılıklar logaritma uzayında hesaplanır: çok uzun yeni dönemde k = 0'ın
# olasılığı sıfıra yuvarlansa da dağılımın geri kalanı kaybolmaz.

def sonraki_log(k, n, sure, yeni_sure):
    """Yeni dönemde tam k olay görme olasılığının doğal logaritması. Her zaman sonludur."""
    r = n + .5
    return lgamma_farki(k + 1, r - 1) - lgamma(r) - r * log1p(yeni_sure / sure) - k * log1p(sure / yeni_sure)


def sonraki(n, sure, yeni_sure):
    """(k, olasılık) çiftleri, k = 0, 1, …"""
    return ((k, exp(sonraki_log(k, n, sure, yeni_sure))) for k in count())


def sonraki_altinda(k, n, sure, yeni_sure):
    """Yeni dönemde en çok k olay görme olasılığı. Terim toplamadığı için süresi k ile büyümez."""
    a, b, t = n + .5, k + 1, sure + yeni_sure
    on = exp(lgamma_farki(b, a) - lgamma(a) - a * log1p(yeni_sure / sure) - b * log1p(sure / yeni_sure))
    if sure / t < (a + 1) / (a + b + 2):
        return on * surekli_kesir(a, b, sure / t) / a
    return max(0.0, 1 - on * surekli_kesir(b, a, yeni_sure / t) / b)


def sonraki_aralik(n, sure, yeni_sure):
    """Birikimli olasılığı %2,5 ve %97,5'e ilk ulaştıran iki sayı."""
    uclar = []
    for hedef in (.025, .975):
        alt, ust = -1, 0
        while sonraki_altinda(ust, n, sure, yeni_sure) < hedef:
            alt, ust = ust, 2 * ust + 1
        while ust - alt > 1:
            orta = (alt + ust) // 2
            alt, ust = (orta, ust) if sonraki_altinda(orta, n, sure, yeni_sure) < hedef else (alt, orta)
        uclar.append(ust)
    return uclar


def sonraki_kayip(n, sure, yeni_sure, gozlenen):
    """Gözlenen sayının eksi log olasılığı. Küçük olan dönemle daha uyumludur."""
    return -sonraki_log(gozlenen, n, sure, yeni_sure)

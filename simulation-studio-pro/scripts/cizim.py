"""Belgelerin grafikleri. Her grafik bir kez çizilir, HTML'de SVG, sunumda düzenlenebilir PowerPoint şekli olur.

Koordinatlar pikseldir. Yazının y değeri taban çizgisidir. Renk tek başına anlam taşımaz: her seri adıyla ve sayısıyla etiketlenir.
"""
from decimal import ROUND_HALF_UP, Decimal
from html import escape

INK, SOLUK, CIZGI, IZGARA, YUZEY = "16202B", "4C5A68", "CFD7DF", "E3E8EE", "FFFFFF"
MAVI, YESIL, TURUNCU, KIRMIZI, MOR, SARI, LACI = "17699C", "0B6E60", "A9480A", "B0122C", "5C3A9E", "7A5200", "12456B"
KALEM = [("isletme", "İşletme", "8796A3"), ("yatirim", "Yatırım", "0B8A77"), ("bakim", "Bakım ve onarım", "C08A2D"), ("kesinti", "Aksama ve yolda kalma", "C2412F"),
         ("kalinti", "Kalan yatırım değeri", "5C3A9E")]
YAZI = "'Segoe UI', system-ui, sans-serif"


def sayi(x, n=1):
    """Türkçe biçim, yarım yukarı. Sıfıra yuvarlanan eksi değer işaretsiz yazılır."""
    if x is None:
        return "yok"
    d = Decimal(abs(x)).quantize(Decimal(1).scaleb(-n), ROUND_HALF_UP)
    tam, _, kesir = f"{d:,.{n}f}".partition(".")
    return ("−" if x < 0 and d else "") + tam.replace(",", ".") + ("," + kesir if kesir else "")


class Cizim:
    def __init__(self, en, boy, baslik):
        self.en, self.boy, self.baslik, self.o = en, boy, baslik, []

    def kutu(self, x, y, w, h, renk=None, cerceve=None, kose=0, kesik=False):
        if w > 0 and h > 0:
            self.o.append(("kutu", x, y, w, h, renk, cerceve, kose, kesik))

    def cizgi(self, x1, y1, x2, y2, renk=CIZGI, kalin=1, kesik=False):
        self.o.append(("cizgi", x1, y1, x2, y2, renk, kalin, kesik))

    def yol(self, noktalar, renk, kalin=2):
        self.o.append(("yol", noktalar, renk, kalin))

    def daire(self, x, y, r, renk):
        self.o.append(("daire", x, y, r, renk))

    def yazi(self, x, y, metin, boy=14, renk=INK, kalin=False, hiza="sol"):
        self.o.append(("yazi", x, y, str(metin), boy, renk, kalin, hiza))

    def svg(self):
        s = [f'<svg viewBox="0 0 {self.en:g} {self.boy:g}" role="img" aria-label="{escape(self.baslik, True)}" font-family="{escape(YAZI, True)}">']
        f = lambda v: f"{v:.1f}".rstrip("0").rstrip(".")
        for tur, *a in self.o:
            if tur == "kutu":
                x, y, w, h, renk, cerceve, kose, kesik = a
                s.append(f'<rect x="{f(x)}" y="{f(y)}" width="{f(w)}" height="{f(h)}" rx="{f(kose)}" fill="{"#" + renk if renk else "none"}"'
                         + (f' stroke="#{cerceve}" stroke-width="1.6"' + (' stroke-dasharray="5 4"' if kesik else "") if cerceve else "") + "/>")
            elif tur == "cizgi":
                x1, y1, x2, y2, renk, kalin, kesik = a
                s.append(f'<path d="M{f(x1)} {f(y1)}L{f(x2)} {f(y2)}" stroke="#{renk}" stroke-width="{f(kalin)}" fill="none"' + (' stroke-dasharray="6 5"' if kesik else "") + "/>")
            elif tur == "yol":
                s.append(f'<path d="M{"L".join(f(x) + " " + f(y) for x, y in a[0])}" stroke="#{a[1]}" stroke-width="{f(a[2])}" fill="none" stroke-linejoin="round"/>')
            elif tur == "daire":
                s.append(f'<circle cx="{f(a[0])}" cy="{f(a[1])}" r="{f(a[2])}" fill="#{a[3]}"/>')
            else:
                x, y, metin, boy, renk, kalin, hiza = a
                s.append(f'<text x="{f(x)}" y="{f(y)}" font-size="{f(boy)}" fill="#{renk}"' + (' font-weight="600"' if kalin else "")
                         + {"sol": "", "orta": ' text-anchor="middle"', "sag": ' text-anchor="end"'}[hiza] + f">{escape(metin)}</text>")
        return "".join(s) + "</svg>"


def genislik(metin, boy):
    """Segoe UI için kaba yazı genişliği. Yalnız yerleşimde pay bırakmak içindir."""
    return boy * sum(.29 if c in "iıljtf.,:;'|İI ()" else .62 if c.isdigit() else .82 if c in "mMwW%" else .66 if c.isupper() else .55 for c in metin)


def ayir(yerler, en_az, alt, ust):
    """Üst üste binen etiketleri en az aralıkla ayırır, sırayı korur."""
    sira = sorted(range(len(yerler)), key=lambda i: yerler[i])
    y = [yerler[i] for i in sira]
    for i in range(1, len(y)):
        y[i] = max(y[i], y[i - 1] + en_az)
    if y and y[-1] > ust:
        y[-1] = ust
        for i in range(len(y) - 2, -1, -1):
            y[i] = min(y[i], y[i + 1] - en_az)
    sonuc = [0] * len(y)
    for i, v in zip(sira, y):
        sonuc[i] = max(alt, v)
    return sonuc


# --- Grafikler -------------------------------------------------------------

def hizmet(seriler, esik, yillar, en, boy, z=14):
    """seriler: (ad, renk, beş oran, beş yazı). Zamanında çıkan görev payı ve eşik."""
    c = Cizim(en, boy, "Yıllara göre zamanında çıkan görev payı. " + ". ".join(f"{ad}: {', '.join(y)}" for ad, _, _, y in seriler))
    etiket = max(genislik(ad, z) for ad, *_ in seriler) + 24
    sol, sag, ust, alt = 3.6 * z, en - min(etiket, en * .34), 1.6 * z, boy - 2.4 * z
    en_dusuk = min([esik] + [v for _, _, d, _ in seriler for v in d])
    adim = .02 if 1 - en_dusuk < .11 else .05 if 1 - en_dusuk < .3 else .1
    dip = max(0, (int(en_dusuk / adim + 1e-9)) * adim - (adim if en_dusuk % adim < adim * .3 else 0))
    x, y = (lambda i: sol + 14 + (sag - sol - 40) * i / 4), (lambda v: ust + (alt - ust) * (1 - v) / (1 - dip))
    v = 1.0
    while v >= dip - 1e-9:
        c.cizgi(sol, y(v), sag - 16, y(v), IZGARA)
        if abs(y(v) - y(esik)) > z * 1.05:
            c.yazi(sol - 8, y(v) + z * .35, "%" + sayi(100 * v, 0), z * .92, SOLUK, hiza="sag")
        v -= adim
    c.cizgi(sol, y(esik), sag - 16, y(esik), KIRMIZI, 2, True)
    c.yazi(sol - 8, y(esik) + z * .35, "%" + sayi(100 * esik, 1 if round(1000 * esik) % 10 else 0), z * .92, KIRMIZI, True, "sag")
    for i, ad in enumerate(yillar):
        c.yazi(x(i), boy - z * .5, ad, z, SOLUK, hiza="orta")
    yerler = ayir([y(d[4]) for _, _, d, _ in seriler], z * 2.35, ust + z * .5, alt - z)
    for (ad, renk, d, metin), ey in zip(seriler, yerler):
        c.yol([(x(i), y(v)) for i, v in enumerate(d)], renk, 3)
        for i, v in enumerate(d):
            c.daire(x(i), y(v), z * .34, renk)
        c.yazi(sag - 8, ey, metin[4], z * 1.08, renk, True)
        c.yazi(sag - 8, ey + z * 1.15, ad, z * .92, SOLUK)
    return c


def takvim(yillar, dagitim, yatirimlar, tutar, butce, en, boy, z=14, sol=None):
    """yatirimlar: (ad, alt yazı, sipariş yılı, giriş yılı, son hizmet yılı). Sipariş beyaz, devrede dolu çubuk."""
    c = Cizim(en, boy, "Beş yıllık yatırım takvimi. " + " ".join(f"{ad}: {o}. yılda sipariş, {g}. yılda devrede." for ad, _, o, g, _ in yatirimlar))
    sol = sol or en * .24
    k, satir = (en - sol) / 5, (boy - 5.2 * z) / max(1, len(yatirimlar) + bool(dagitim))
    for i, (ust, alt) in enumerate(yillar):
        c.yazi(sol + k * (i + .5), z * 1.05, ust, z, INK, True, "orta")
        c.yazi(sol + k * (i + .5), z * 2.2, alt, z * .88, SOLUK, hiza="orta")
        c.cizgi(sol + k * i, z * 2.8, sol + k * i, boy - z * 2.1, IZGARA)
    y = z * 3
    satirlar = [(dagitim[0], dagitim[1], None)] if dagitim else []
    for ad, alt, renk in satirlar + [(ad, alt, (o, g, s)) for ad, alt, o, g, s in yatirimlar]:
        orta, h = y + satir / 2, min(satir * .62, z * 2.9)
        c.yazi(0, orta - z * .1, ad, z, INK, True)
        c.yazi(0, orta + z * 1.1, alt, z * .88, SOLUK)
        if renk is None:
            c.kutu(sol + 2, orta - h / 2, 5 * k - 4, h, LACI, kose=4)
            c.yazi(sol + 2.5 * k, orta + z * .35, "Bugünden başlar, yeni kaynak yok", z * .92, YUZEY, hiza="orta")
        else:
            o, g, s = renk
            c.kutu(sol + k * (o - 1) + 2, orta - h / 2, k * (g - o) - 2, h, YUZEY, YESIL, 4)
            c.yazi(sol + k * (o + g - 2) / 2, orta + z * .35, "Sipariş, kurulum", z * .88, YESIL, hiza="orta")
            bit = min(5, s)
            c.kutu(sol + k * (g - 1), orta - h / 2, k * (bit - g + 1) - 2, h, YESIL, kose=4)
            c.yazi(sol + k * (g - 1 + bit) / 2, orta + z * .35, "Devrede", z * .92, YUZEY, True, "orta")
            if s < 5:
                c.kutu(sol + k * s + 2, orta - h / 2, k * (5 - s) - 4, h, None, SOLUK, 4, True)
                c.yazi(sol + k * (s + 5) / 2, orta + z * .35, "Ömrü doldu", z * .88, SOLUK, hiza="orta")
        y += satir
    c.cizgi(0, boy - z * 2.1, en, boy - z * 2.1, CIZGI)
    c.yazi(0, boy - z * .7, "Sipariş / bütçe, milyon TL", z * .88, SOLUK)
    for i, (a, b) in enumerate(zip(tutar, butce)):
        c.yazi(sol + k * (i + .5), boy - z * .7, f"{sayi(a / 1e6) if a is not None else '?'} / {sayi(b / 1e6) if b is not None else '?'}", z * .95, INK, bool(a), "orta")
    return c


def fark(satirlar, toplam, en, boy, z=14):
    """satirlar: (ad, TL fark, renk). Yatırımsız yola göre kalem kalem artış ve azalış, altta net fark."""
    c = Cizim(en, boy, "Yatırımsız yola göre bugünkü maliyet farkı, milyon TL. " + ", ".join(f"{ad} {sayi(v / 1e6)}" for ad, v, _ in satirlar) + f". Net {sayi(toplam / 1e6)}")
    sol, uc = max(genislik(ad, z) for ad, *_ in satirlar + [("Net fark", 0, 0)]) + 16, 5.2 * z
    enc, enk = max([0, toplam] + [v for _, v, _ in satirlar]), min([0, toplam] + [v for _, v, _ in satirlar])
    olcek = (en - sol - 2 * uc) / ((enc - enk) or 1)
    x0, h = sol + uc - enk * olcek, (boy - z) / (len(satirlar) + 1.25)
    for i, (ad, v, renk) in enumerate([*satirlar, ("Net fark", toplam, INK)]):
        son = i == len(satirlar)
        y = i * h + (h * .25 if son else 0)
        if son:
            c.cizgi(0, y - h * .06, en, y - h * .06, CIZGI, 1.5)
        c.yazi(0, y + h * .5 + z * .35, ad, z, INK, son)
        c.kutu(x0 + min(0, v * olcek), y + h * .2, abs(v) * olcek, h * .6, renk)
        c.yazi(x0 + v * olcek + (7 if v >= 0 else -7), y + h * .5 + z * .35, ("+" if v > 0 else "") + sayi(v / 1e6), z, INK, True, "sol" if v >= 0 else "sag")
    c.cizgi(x0, 0, x0, boy - z * .6, SOLUK, 1)
    return c


def yillik(akis, yillar, en, boy, z=14):
    """akis: yıl başına kalem -> TL, sabit fiyat. Kalan değer sıfırın altında çizilir."""
    top = [sum(v.values()) for v in akis]
    c = Cizim(en, boy, "Seçilen planın yıllık tutarları, milyon TL. " + ", ".join(f"{y} {sayi(t / 1e6)}" for y, t in zip(yillar, top)))
    pay = genislik("Aksama ve yolda kalma", z * .92) + 40
    ust, alt, sag = 2 * z, boy - 2 * z, en - pay
    enc, enk = max(sum(v for v in a.values() if v > 0) for a in akis), min(0, min(sum(v for v in a.values() if v < 0) for a in akis))
    olcek, k = (alt - ust) / ((enc - enk) or 1), sag / 5
    y0 = ust + enc * olcek
    for i, a in enumerate(akis):
        y, d, w = y0, y0, k * .56
        x = k * i + (k - w) / 2
        for ad, _, renk in KALEM:
            v = a[ad]
            if v >= 0:
                y -= v * olcek
                c.kutu(x, y, w, max(0, v * olcek - 1), renk)
            else:
                c.kutu(x, d + 1, w, -v * olcek - 1, renk)
                d -= v * olcek
        c.yazi(x + w / 2, y - z * .45, sayi(top[i] / 1e6), z * 1.05, INK, True, "orta")
        c.yazi(x + w / 2, boy - z * .4, yillar[i], z * .95, SOLUK, hiza="orta")
    c.cizgi(0, y0, sag, y0, SOLUK, 1)
    gorunen = [x for x in KALEM if any(a[x[0]] for a in akis)]
    for j, (_, ad, renk) in enumerate(gorunen):
        c.kutu(sag + 14, ust + j * z * 1.75, z * .8, z * .8, renk, kose=2)
        c.yazi(sag + 14 + z * 1.2, ust + j * z * 1.75 + z * .75, ad, z * .92, INK)
    c.yazi(sag + 14, ust + len(gorunen) * z * 1.75 + z, "Üstteki sayı yıl toplamı", z * .85, SOLUK)
    return c


def araliklar(satirlar, en, boy, z=14):
    """satirlar: (ad, koşul yazısı, sınır, [(aşama, ortalama, aralık, renk)]). Yatay eksen aksamanın sınıra oranıdır."""
    c = Cizim(en, boy, "Adayların kritik koşuldaki aksaması ve izin verilen sınır. " + " ".join(
        f"{ad}, {k}, sınır {sayi(s)}: " + ", ".join(f"{a} {sayi(o)}" for a, o, _, _ in v) + "." for ad, k, s, v in satirlar))
    tum = [q / s for _, _, s, v in satirlar for _, o, ar, _ in v for q in (ar or [o, o])]
    ust, alt, sol = max([1.05] + tum) * 1.02, min([.95] + tum) * .98, 8.2 * z
    x = lambda v: sol + (en - sol - 12) * (v - alt) / (ust - alt)
    pay = (boy - z * 1.6) / (sum(len(v) for *_, v in satirlar) + 2.35 * len(satirlar))
    y = 0
    for ad, kosul, sinir, v in satirlar:
        c.yazi(0, y + pay * .9, ad, z, INK, True)
        c.yazi(0, y + pay * 1.85, kosul, z * .88, SOLUK)
        bas = y = y + pay * 2.1
        for a, o, ar, renk in v:
            m, (p, q) = y + pay / 2, ar or (o, o)
            c.yazi(0, m + z * .33, a, z * .88, SOLUK)
            c.kutu(x(p / sinir), m - z * .24, max(2, x(q / sinir) - x(p / sinir)), z * .48, renk, kose=z * .24)
            c.daire(x(o / sinir), m, z * .4, INK)
            y += pay
        c.cizgi(x(1), bas - pay * .15, x(1), y + pay * .1, KIRMIZI, 2, True)
        y += pay * .25
        c.cizgi(0, y - pay * .02, en, y - pay * .02, IZGARA)
    c.yazi(min(en - 2, x(1) + genislik("izin verilen en çok aksama", z * .88) / 2), boy - z * .3, "izin verilen en çok aksama", z * .88, KIRMIZI, hiza="sag" if x(1) > en * .72 else "orta")
    return c


def donum(satirlar, en, boy, z=14, sinir=.6, ne="Kararın"):
    """satirlar: (ad, alt kat veya None, üst kat veya None). Kararın aynı kaldığı bölüm, bugünkü tutara göre yüzde değişimle. ne: ölçülen seçimin adı."""
    c = Cizim(en, boy, ne + " aynı kaldığı tutar aralığı. " + " ".join(
        f"{ad}: {'alt sınır yok' if a is None else '%' + sayi(100 * (1 - a)) + ' azalışa kadar'}, {'üst sınır yok' if u is None else '%' + sayi(100 * (u - 1)) + ' artışa kadar'}." for ad, a, u in satirlar))
    sol, h = max(genislik(ad, z) for ad, *_ in satirlar) + 18, (boy - 2.4 * z) / len(satirlar)
    x = lambda t: sol + (en - sol - 4) * (max(-sinir, min(sinir, t)) + sinir) / (2 * sinir)
    for t in (-.5, -.25, 0, .25, .5):
        c.cizgi(x(t), 0, x(t), boy - 1.8 * z, SOLUK if t == 0 else IZGARA, 1.5 if t == 0 else 1)
        c.yazi(x(t), boy - z * .4, "bugün" if t == 0 else ("+" if t > 0 else "−") + "%" + sayi(abs(100 * t), 0), z * .88, SOLUK, hiza="orta")
    for i, (ad, a, u) in enumerate(satirlar):
        m, l, r = h * (i + .5), -sinir if a is None else a - 1, sinir if u is None else u - 1
        c.yazi(0, m + z * .35, ad, z, INK)
        c.kutu(x(l), m - h * .2, max(3, x(r) - x(l)), h * .4, "9CC3DD", kose=3)
        for v, var in ((l, a is not None), (r, u is not None)):
            if var:
                ic = abs(v) <= sinir
                c.cizgi(x(v), m - h * .32, x(v), m + h * .32, KIRMIZI, 3)
                metin = ("+" if v > 0 else "−") + "%" + sayi(abs(100 * v), 1 if abs(v) < .1 else 0)
                saga = v > 0 and x(v) + genislik(metin, z) + 10 < en or v < 0 and not ic  # Ölçek dışı sınır çubuğun içine yazılır.
                c.yazi(x(v) + (8 if saga else -8), m + z * .35, metin if ic else metin + " ▸" if v > 0 else "◂ " + metin, z, KIRMIZI if (v > 0) == saga else INK, True, "sol" if saga else "sag")
    return c

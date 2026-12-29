"""Fırsat keşfinin küçük deneyleri. Hepsi veriyi yeniden oynatır, rastgelelik ve öğrenilmiş katsayı yoktur.

Süreler dakikadır. Aralıklar başlangıcı içerir, bitişi içermez. tests/test_firsat_deney.py her hesabı elle ve ayrı bir sayımla sınar.
"""
from bisect import bisect_right
from heapq import heapify, heappop, heappush, heapreplace

GUN = 1440


def adimlar(araliklar):
    """Aynı anda açık iş sayısı: [(an, sayı)] basamakları, son basamak 0."""
    fark = {}
    for a, b in araliklar:
        if b > a:
            fark[a], fark[b] = fark.get(a, 0) + 1, fark.get(b, 0) - 1
    say, cikti = 0, []
    for t in sorted(fark):
        say += fark[t]
        if not cikti or cikti[-1][1] != say:
            cikti.append((t, say))
    return cikti


def zirve(araliklar):
    return max((n for _, n in adimlar(araliklar)), default=0)


def ustunde(araliklar, k):
    """k'yı aşan eşzamanlı yükün toplam süresi: ∫ max(0, açık iş − k) dt. k yedek varken karşılanmayan birim-dakikadır."""
    s = adimlar(araliklar)
    return sum(max(0, n - k) * (t2 - t1) for (t1, n), (t2, _) in zip(s, s[1:]))


def en_az(araliklar, k):
    """Açık iş sayısının en az k olduğu toplam süre."""
    s = adimlar(araliklar)
    return sum(t2 - t1 for (t1, n), (t2, _) in zip(s, s[1:]) if n >= k)


def dolu_pay(pencereler, araliklar, k):
    """Pencerelerin (bekleme aralıkları) ne kadarı en az k iş açıkken geçti."""
    s = adimlar(araliklar)
    anlar, birikim = [t for t, _ in s], [0.0]
    for (t1, n), (t2, _) in zip(s, s[1:]):
        birikim.append(birikim[-1] + (t2 - t1) * (n >= k))

    def kadar(t):
        i = bisect_right(anlar, t) - 1
        return 0.0 if i < 0 else birikim[i] + (t - anlar[i]) * (s[i][1] >= k)
    toplam = sum(b - a for a, b in pencereler)
    return sum(kadar(b) - kadar(a) for a, b in pencereler) / toplam if toplam else 0.0


def kuyruk(isler, kapasite, acilis=None, kural="sira"):
    """isler: [(geliş, süre)]. Boş kaynak varken iş bekletilmez. Döner: isler sırasıyla beklemeler.

    kural sira: önce gelen önce. kural kisa: o anda bekleyenlerden süresi en kısa olan önce. Eşitlikte geliş, sonra süre.
    """
    sirali = sorted(range(len(isler)), key=lambda i: isler[i])
    kapasite = min(kapasite, max(1, len(isler)))  # Fazlası sonucu değiştirmez, yalnız bellek tutar.
    bos, bekleme = [acilis if acilis is not None else float("-inf")] * kapasite, [0.0] * len(isler)
    heapify(bos)
    if kural == "sira":
        for i in sirali:
            gelis, sure = isler[i]
            bas = max(gelis, bos[0])
            heapreplace(bos, bas + sure)
            bekleme[i] = bas - gelis
        return bekleme
    bekleyen, j, t = [], 0, float("-inf")
    while j < len(sirali) or bekleyen:
        t = max(t, bos[0]) if bekleyen else max(bos[0], isler[sirali[j]][0])
        while j < len(sirali) and isler[sirali[j]][0] <= t:
            gelis, sure = isler[sirali[j]]
            heappush(bekleyen, (sure, gelis, j))
            j += 1
        sure, gelis, s = heappop(bekleyen)
        heapreplace(bos, t + sure)
        bekleme[sirali[s]] = t - gelis
    return bekleme


def yay(isler):
    """Aynı işler, ilk ve son geliş sabit, aradakiler eşit aralıklı. Randevu düzeninin en yalın hâli."""
    sirali = sorted(isler)
    if len(sirali) < 3:
        return sirali
    ilk, son = sirali[0][0], sirali[-1][0]
    return [(ilk + i * (son - ilk) / (len(sirali) - 1), sure) for i, (_, sure) in enumerate(sirali)]


def karsilanmayan(araliklar, kapasite):
    """Saati kaydırılamayan işlerde, başladığı an boş kaynak bulamayan iş sayısı."""
    bos, kayip = [float("-inf")] * kapasite, 0
    if not kapasite:
        return len(araliklar)
    for a, b in sorted(araliklar):
        if bos[0] <= a:
            heapreplace(bos, b)
        else:
            kayip += 1
    return kayip


def birikim(seri, kapasite):
    """Dönem yükleri ve sabit kapasite. İşlenmeyen yük sonraki döneme kalır."""
    b, birikimli, en, bos = 0.0, 0, 0.0, 0.0
    for x in seri:
        b += x - kapasite
        if b < 0:
            bos, b = bos - b, 0.0
        birikimli += b > 1e-9 * max(1, kapasite)
        en = max(en, b)
    return dict(birikimli=birikimli, en=en, son=b, bos=bos / (kapasite * len(seri)) if kapasite and seri else 0.0)


def zincir(kenarlar, ilk=None):
    """Aynı ana yazılmış stok hareketlerini tek zincire dizer. kenarlar: [(önceki düzey, sonraki düzey, ...)]. Döner: sıra veya None.

    Her hareket düzeyler arasında bir oktur, aranan bütün okları bir kez geçen yoldur (Euler yolu). Satır sırasına bakmaz, kapanış düzeyi tektir.
    """
    cikan, fark = {}, {}
    for i in sorted(range(len(kenarlar)), key=lambda i: kenarlar[i], reverse=True):
        a, b = kenarlar[i][:2]
        cikan.setdefault(a, []).append(i)
        fark[a] = fark.get(a, 0) + 1
        fark[b] = fark.get(b, 0) - 1
    bas = [d for d, n in fark.items() if n > 0]
    if len(bas) > 1 or any(n > 1 for n in fark.values()):
        return None
    yigin, yol = [(bas[0] if bas else ilk if ilk in cikan else min(cikan), None)], []
    while yigin:
        d = yigin[-1][0]
        if cikan.get(d):
            i = cikan[d].pop()
            yigin.append((kenarlar[i][1], i))
        else:
            yol.append(yigin.pop()[1])
    return yol[-2::-1] if len(yol) == len(kenarlar) + 1 else None


def stok_izi(ilk, hareket, gunler, kaydir=0, kullanim=1.0, duzeltme=None):
    """Gün sonu stok izi. hareket: {gün: (giren, çıkan)}. kaydir gün kadar geç (eksi ise erken) giriş. Ufuk dışına çıkan giriş sayılmaz.

    gunler: gün sayısı veya stokun okunacağı sıralı günler. duzeltme: {gün: fark}, sayım düzeltmesi gibi kaydırılmayan hareket.
    """
    fark = dict(duzeltme or {})
    for g, (gir, cik) in hareket.items():
        yeni = max(0, g + kaydir)
        fark[yeni] = fark.get(yeni, 0) + gir
        fark[g] = fark.get(g, 0) - cik * kullanim
    olay, iz, s, j = sorted(fark), [], ilk, 0
    for g in range(gunler) if isinstance(gunler, int) else gunler:
        while j < len(olay) and olay[j] <= g:
            s, j = s + fark[olay[j]], j + 1
        iz.append(s)
    return iz


def siralar(v):
    """Eşitlikte ortalama sıra."""
    d = sorted(range(len(v)), key=lambda i: v[i])
    r, i = [0.0] * len(v), 0
    while i < len(d):
        j = i
        while j + 1 < len(d) and v[d[j + 1]] == v[d[i]]:
            j += 1
        for k in range(i, j + 1):
            r[d[k]] = (i + j) / 2
        i = j + 1
    return r


def sira_iliskisi(x, y):
    """Spearman sıra ilişkisi. Değişmeyen seride None."""
    a, b = siralar(x), siralar(y)
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    sa, sb = sum((v - ma) ** 2 for v in a), sum((v - mb) ** 2 for v in b)
    return sum((p - ma) * (q - mb) for p, q in zip(a, b)) / (sa * sb) ** .5 if sa and sb else None

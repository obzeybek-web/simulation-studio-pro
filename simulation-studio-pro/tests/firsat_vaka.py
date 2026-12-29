"""Fırsat keşfi testlerinin sentetik verisi. Üreticiler paketteki deney kodunu kullanmaz, beklenen değerler elle veya ayrı sayımla bulunur."""
from datetime import date, datetime, time, timedelta
import io
from pathlib import Path
import zipfile

PZT = datetime(2026, 3, 2)  # Pazartesi
# Bir günün işleri: geliş dakikası (09:00'dan) ve süre. İki masa, önce gelen önce.
GUN_ISI = ((0, 20), (4, 15), (6, 25), (10, 10), (15, 20), (22, 15), (28, 30), (60, 20), (62, 25), (66, 15), (70, 20), (80, 10), (85, 25), (95, 15))


def dakika_sayimi(isler, kapasite, acilis=0):
    """Kuyruğu dakika dakika sayan ayrı çözüm. isler tam dakikadır. Döner: beklemeler."""
    sirali = sorted(range(len(isler)), key=lambda i: isler[i])
    bekleme, calisan, t, bekleyen = [None] * len(isler), [], 0, []
    while len(bekleyen) + len(sirali) or calisan:
        calisan = [b for b in calisan if b > t]
        while sirali and isler[sirali[0]][0] <= t:
            bekleyen.append(sirali.pop(0))
        while bekleyen and len(calisan) < kapasite and t >= acilis:
            i = bekleyen.pop(0)
            bekleme[i] = t - isler[i][0]
            calisan.append(t + isler[i][1])
        t += 1
    return bekleme


def servis(gunler=5, masa=2, carpan=1.0):
    """Başvuru masası: No, Geliş, Başlama, Bitiş, Masa. Boş masa en küçük numaradan verilir."""
    satirlar, no = [], 1000
    for g in range(gunler):
        bas0, bos = PZT + timedelta(days=g, hours=9), [0] * masa
        for x, s in GUN_ISI:
            s = round(s * carpan)
            m = min(range(masa), key=lambda i: (max(bos[i], x), i))
            b = max(bos[m], x)
            bos[m] = b + s
            no += 1
            satirlar.append((f"B-{no}", bas0 + timedelta(minutes=x), bas0 + timedelta(minutes=b), bas0 + timedelta(minutes=b + s), f"Masa {m + 1}"))
    return satirlar


def stok(gunler=40, gecikme=0, tampon=0, kalemler=("U-1", "U-2")):
    """Günde 10 kullanılan kalemler, her 7 günde 70 giriş. İlk stok tampon. Döner: Tarih, Ürün, Giren, Çıkan, Kalan."""
    satirlar = []
    for no, ad in enumerate(kalemler):
        kalan = tampon + 10 * gecikme
        for g in range(gunler):
            giren = 70 if g % 7 == gecikme % 7 and g >= gecikme else 0
            cikan = min(10, kalan + giren)
            kalan += giren - cikan
            satirlar.append((PZT + timedelta(days=g), ad, giren, cikan, kalan))
    return sorted(satirlar)


def siparis(n=40):
    """Sipariş ve teslimat. Teslim süresi 3, 4, 5 veya 9 gün, söz her zaman 5 gün. Her dördüncü sipariş 4 gün gecikir."""
    a, b = [], []
    for i in range(n):
        g = PZT + timedelta(days=i)
        a.append((f"S{i + 1:04d}", g, g + timedelta(days=5), 10 + i % 7))
        b.append((f"S{i + 1:04d}", g + timedelta(days=(3, 4, 5, 9)[i % 4]), f"Taşıyıcı {'AB'[i % 2]}"))
    return a, b


def arizalar(n=24):
    """Üç birim, her olay 6 saat kapalı. Her üçüncü olayda ikinci birim 2 saat sonra kapanır."""
    satirlar = []
    for i in range(n // 2):
        t = PZT + timedelta(days=i, hours=8)
        satirlar.append((f"Asansör {i % 3 + 1}", t, t + timedelta(hours=6)))
        k = t + timedelta(hours=2 if i % 3 == 0 else 7)
        satirlar.append((f"Asansör {(i + 1) % 3 + 1}", k, k + timedelta(hours=6)))
    return satirlar


def oneri(taslak):
    """Pencereyi değiştirmeden onaylayan kullanıcı: programın önerileri, şüpheli hücreler hariç."""
    import onay
    y = onay.ilk_durum(taslak)
    y["supheli"] = {s["yer"]: "haric" for t in taslak["tablolar"] for s in t["sutunlar"] if s["supheli"]}
    return y


def ic_kos(args, sor=oneri):
    """Komutu iç bölümden koşar. İşlem durursa iletisiyle ValueError verir. Onay reddi ve beklenmeyen hata burada bir test hatasıdır, "reddedildi" sayılmaz."""
    import ic
    s = ic.calistir([str(x) for x in args], sor=sor)
    if s.kod == 2 and not s.hata_kodu.startswith("SSP-ONAY-"):
        raise ValueError(s.hata)
    assert s.kod == 0, s.hata
    return s


def ham(args, sor=oneri):
    """Kullanıcı dosyasında onaylı, kapıdan önceki ham hesap."""
    return ic_kos(args, sor).hesap


def kesfet(yollar, amac=None, var=None, bagla=None):
    """Keşfin ham kaydı, bütün kayıtlar ve sıralanan deneylerin yuvarlanmamış kaydı."""
    ek = [*(("--amac", amac) if amac else ()), *(x for a, d in (var or {}).items() for x in ("--varsayim", f"{a}={d}")), *(("--bagla", bagla) if bagla else ())]
    h = ham(["firsat", *(x for y in yollar for x in ("--dosya", y)), "--yerel-izin", *ek])
    y = h.yapisal
    return h, [*y["deneyler"], *y["hazirlik"], *y["cekimser"]], y["deneyler"]


def tr_yaz(h):
    if isinstance(h, datetime):
        return f"{h:%d.%m.%Y}" if h.time() == time(0) else f"{h:%d.%m.%Y %H:%M}"
    return "" if h is None else str(h).replace(".", ",") if isinstance(h, float) else str(h)


def csv_yaz(yol, baslik, satirlar, ayrac=";", yaz=tr_yaz, kodlama="utf-8"):
    Path(yol).write_bytes("\r\n".join(ayrac.join(map(yaz, r)) for r in [baslik, *satirlar]).encode(kodlama))
    return yol


def harf(j):
    return (chr(64 + (j - 1) // 26) if j > 26 else "") + chr(65 + (j - 1) % 26)


def xlsx(yol, sayfalar, durum=(), ek=None, sayfa_ek=None, tarih1904=False, ortak=False):
    """Küçük XLSX yazıcı: {sayfa adı: [satır, ...]}. Tarih hücresi biçimiyle yazılır. ek: arşive fazladan parça, sayfa_ek: sayfa XML'ine ek. ortak: metinler Excel'deki gibi sharedStrings dizininde, iki parçalı zengin metinle."""
    kacis = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    sifir = datetime(1904, 1, 1) if tarih1904 else datetime(1899, 12, 30)
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    r_ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

    metinler = {}

    def hucre(h, i, j):
        yer = f'r="{harf(j)}{i}"'
        if h is None:
            return ""
        if isinstance(h, bool):
            return f'<c {yer} t="b"><v>{int(h)}</v></c>'
        if isinstance(h, (datetime, date)):
            h = h if isinstance(h, datetime) else datetime(h.year, h.month, h.day)
            return f'<c {yer} s="{1 if h.time() == time(0) else 2}"><v>{(h - sifir) / timedelta(days=1)!r}</v></c>'
        if isinstance(h, timedelta):
            return f'<c {yer} s="3"><v>{h / timedelta(days=1)!r}</v></c>'
        if isinstance(h, (int, float)):
            return f'<c {yer}><v>{h!r}</v></c>'
        if ortak:
            return f'<c {yer} t="s"><v>{metinler.setdefault(h, len(metinler))}</v></c>'
        return f'<c {yer} t="inlineStr"><is><t>{kacis(h)}</t></is></c>'
    parca = {"[Content_Types].xml": '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/></Types>',
             "xl/styles.xml": f'<styleSheet {ns}><numFmts count="2"><numFmt numFmtId="164" formatCode="dd.mm.yyyy hh:mm"/><numFmt numFmtId="165" formatCode="[h]:mm"/></numFmts>'
                              '<cellXfs count="4"><xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="164"/><xf numFmtId="165"/></cellXfs></styleSheet>',
             "xl/workbook.xml": f'<workbook {ns} xmlns:r="{r_ns}"><workbookPr date1904="{int(tarih1904)}"/><sheets>' + "".join(f'<sheet name="{kacis(ad)}" sheetId="{i}" r:id="rId{i}"{" state=" + chr(34) + "hidden" + chr(34) if ad in durum else ""}/>' for i, ad in enumerate(sayfalar, 1)) + "</sheets></workbook>",
             "xl/_rels/workbook.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(f'<Relationship Id="rId{i}" Type="{r_ns}/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(sayfalar) + 1)) + "</Relationships>"}
    for no, satirlar in enumerate(sayfalar.values(), 1):
        govde = "".join(f'<row r="{i}">' + "".join(hucre(h, i, j) for j, h in enumerate(r, 1)) + "</row>" for i, r in enumerate(satirlar, 1))
        parca[f"xl/worksheets/sheet{no}.xml"] = f"<worksheet {ns}><sheetData>{govde}</sheetData>{(sayfa_ek or {}).get(no, '')}</worksheet>"
    if ortak:
        parca["xl/sharedStrings.xml"] = f'<sst {ns} uniqueCount="{len(metinler)}">' + "".join(f'<si><r><t xml:space="preserve">{kacis(m[:2])}</t></r><r><rPr><b/></rPr><t xml:space="preserve">{kacis(m[2:])}</t></r></si>' for m in metinler) + "</sst>"
    parca.update(ek or {})
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        for ad, icerik in parca.items():
            z.writestr(zipfile.ZipInfo(ad, (2026, 1, 1, 0, 0, 0)), icerik, zipfile.ZIP_DEFLATED)
    Path(yol).write_bytes(tampon.getvalue())
    return yol

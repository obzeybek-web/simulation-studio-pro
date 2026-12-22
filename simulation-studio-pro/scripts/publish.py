"""E2 • Tek sentetik deneyden düzenlenebilir karar belgeleri üretir."""
import json
import os
import sys
import stat
from tempfile import TemporaryDirectory
from datetime import date
from hashlib import sha256
from decimal import Decimal
from importlib import import_module
from pathlib import Path

if __package__:
    from . import horizon
else:
    import horizon


LAC, YES, MAVI = "132E47", "08755D", "174AA2"
SOLUK, ACIK, BEYAZ = "F0F5FA", "DDF5EE", "FFFFFF"
PAKET = dict(docx="python-docx", reportlab="reportlab", pptx="python-pptx",
             xlsxwriter="XlsxWriter", PIL="Pillow")
GIRDI = "d4c32e9a0737105cdb9ef2b70077a3f56bb8baa8ee4a3f5dfb28c484a2eb582f"
BASLIK = "Beş yıllık planların karşılaştırması"
SINIR = "Bilinen talep ve yedi seçenekle sınırlı bu örnek, tahmin veya yatırım tavsiyesi değildir."
NOT = "Net fark = baz maliyeti − seçenek maliyeti. Açık işler, beş yılda karşılanamayan toplam taleptir."


def etiket(d):
    yillar = d["secenekler"][0]["yillar"]
    bas = date.fromisoformat(yillar[0]["baslangic"])
    son = date.fromisoformat(yillar[-1]["bitis"])
    return (f"SENTETİK DENEY   /   {bas:%d.%m.%Y} – {son:%d.%m.%Y}   /   "
            f"{d['fiyat_yili']} {d['para']}   /   Girdi {d['birim']}")


def birim(d):
    return f"¹ Bugünkü değer, {d['fiyat_yili']} {d['para']}. Toplamlar yuvarlama öncesi hesaplanır."


def fontlar():
    windows = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    for dizin, duz, kalin in [
        (windows, "arial", "arialbd"),
        (Path("/Library/Fonts"), "Arial", "Arial Bold"),
        (Path("/System/Library/Fonts/Supplemental"), "Arial", "Arial Bold"),
        (Path("/usr/share/fonts/truetype/dejavu"), "DejaVuSans", "DejaVuSans-Bold"),
    ]:
        yollar = [dizin / (x + ".ttf") for x in (duz, kalin)]
        if all(x.is_file() for x in yollar):
            return yollar
    raise horizon.Hata("PDF için yerel Arial veya DejaVu Sans ve kalın kesiti gerekli.")


def para(x):
    metin = f"{Decimal(x):,.2f}".translate(str.maketrans(',.', '.,'))
    if len(metin) > 12:
        raise horizon.Hata("Tutar tek sayfalık tabloya sığmıyor. En çok 12 karakter gerekli.")
    return metin


def ad(kod):
    return {"baz": "Baz plan", "isletme": "İşletme değişikliği"}.get(kod, f"{kod[-1]}. yıl yatırımı")


def yuzde(bp):
    return "%" + f"{bp//100},{bp%100:02d}".rstrip("0").rstrip(",")


def ihlal(s):
    if len(s["ihlaller"]) < 2:
        return ", ".join(s["ihlaller"]) or "Yok"
    return " · ".join(kisa + " " + ",".join(yillar)
                      for tur, kisa in (("hizmet", "H"), ("bütçe", "B"))
                      if (yillar := [t[0] for t in s["ihlaller"] if t.endswith(tur)]))


def bolumler(d):
    kazanan = d["en_iyi"]
    if kazanan is None:
        raise horizon.Hata("Uygun seçenek yok. Yıllık döküm için en az bir uygun plan gerekli.")
    ilk_no = next(i for i, s in enumerate(d["secenekler"], 1) if s["ad"] == kazanan)
    ilk = d["secenekler"][ilk_no-1]
    for s in d["secenekler"]:
        for y in s["yillar"]:
            for alan in ("yil_basi_tl", "yil_sonu_net_tl", "kalinti_tl", "bugunku_tl"):
                para(y[alan])
    oran = d["iskonto_bp"]
    secim = "Eşit maliyette ilk sırada" if d["esitler"] else "En düşük uygun maliyet"
    ozet = (f"{yuzde(oran)} reel iskonto · {secim} {ad(kazanan)} · "
            f"Baza göre net fark {para(ilk['net_fark_tl'])} TL")
    ikinci = "Alternatif " + ad(d["alternatif"]) if d["alternatif"] else "Başka uygun seçenek yok"
    kisit = f"{ikinci}. Tüm seçenekler sınırlar içinde."
    if any(s["ihlaller"] for s in d["secenekler"]):
        satirlar = [y for s in d["secenekler"] for y in s["yillar"]]
        hizmet = max(0, max(y["acik"] - y["azami_acik"] for y in satirlar))
        butce = max(Decimal(0), max(Decimal(y["yil_basi_tl"]) - Decimal(y["butce_tl"]) for y in satirlar))
        tutar = para(butce).removesuffix(",00")
        kisit = f"{ikinci}. En büyük aşım · Hizmet (H) {hizmet} iş, bütçe (B) {tutar} TL."
    if d["esitler"]:
        kisit = f"{ikinci}. * Eşit en düşük maliyet. H hizmet, B bütçe aşımı."
    karsilastir = [["Seçenek", "Maliyet¹", "Net fark¹", "Açık işler", "Aşılan sınır"]]
    for s in d["secenekler"]:
        adi = ad(s["ad"]) + (" *" if s["ad"] in d["esitler"] else "")
        karsilastir.append([adi, para(s["maliyet_tl"]), para(s["net_fark_tl"]),
                            f"{s['acik']:,}".replace(",", "."), ihlal(s)])
    yillar = [["Dönem", "Talep", "Açık işler", "Yıl başı²", "Yıl sonu²", "Maliyet¹"]]
    for y in ilk["yillar"]:
        yillar.append([f"{y['yil']}. yıl", str(y["talep"]), str(y["acik"]), para(y["yil_basi_tl"]),
                       para(y["yil_sonu_net_tl"]), para(y["bugunku_tl"])])
    kalinti = para(ilk["yillar"][-1]["kalinti_tl"]).removesuffix(",00")
    yontem = f"Yatırımın fayda gecikmesi {d['gecikme_yil']} yıl. Seçilen planın son yıl kalıntı değeri {kalinti} TL."
    oranlar = [["Reel iskonto", "Seçilen uygun plan", "Baza göre net fark¹"]]
    for i, r in enumerate(d["duyarlilik"], 1):
        if r["iskonto_bp"] == oran:
            oran_no = i
        esit = f" (={len(r['esitler'])})" if r["esitler"] else ""
        oranlar.append([yuzde(r["iskonto_bp"]), ad(r["en_iyi"]) + esit,
                        para(r["net_fark_tl"][r["en_iyi"]])])
    farkli = next((r for r in d["duyarlilik"] if r["en_iyi"] != kazanan), None)
    kiyas = (f"{yuzde(farkli['iskonto_bp'])} reel iskontoda seçilen plan {ad(farkli['en_iyi'])}."
             if farkli else "İncelenen tüm oranlarda aynı plan seçildi.")
    dip = ("(=n) en düşük maliyeti paylaşan plan sayısıdır. Eşitlikte liste sırası kullanılır."
           if any(r["esitler"] for r in d["duyarlilik"]) else
           "Pozitif fark baz plana göre tasarrufu, negatif fark ek maliyeti gösterir.")
    return [
        ("Beş yıllık maliyetler", ozet, karsilastir, [26, 18, 16, 15, 25], ilk_no, kisit),
        (f"{ad(kazanan)} · Yıllık döküm", yontem, yillar, [13, 15, 16, 17, 19, 20], -1,
         "² Yatırım yıl başında ödenir. Yıl sonu net giderinden tasarruf ve kalıntı değeri düşülür."),
        ("İskonto duyarlılığı", kiyas, oranlar, [25, 41, 34], oran_no, dip),
    ]


def renk(i, vurgu):
    return LAC if i == 0 else ACIK if i == vurgu else SOLUK if i % 2 else BEYAZ


def sola(satir, j):
    return j == 0 or (len(satir) == 5 and j == 4) or (len(satir) == 3 and j == 1)


def word(yol, d, bolum, kimlik):
    from docx import Document
    from docx.shared import Pt, Mm, RGBColor
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    doc = Document()
    doc.core_properties.author = doc.core_properties.last_modified_by = ""
    doc.core_properties.comments = ""
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Mm(297), Mm(210)
    sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = Mm(16)
    style = doc.styles["Normal"]
    style.font.name, style.font.size = "Arial", Pt(10)
    pf = style.paragraph_format
    pf.space_after, pf.line_spacing = Pt(0), 1.05

    def yaz(t, boy=10, c=LAC, koyu=False, once=4, p=None):
        if p is None:
            p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(once)
        run = p.add_run(t)
        run.font.size, run.bold, run.font.color.rgb = Pt(boy), koyu, RGBColor.from_string(c)

    yaz(etiket(d), 9, MAVI, True, 0)
    yaz(BASLIK, 21, LAC, True)
    for i, (bas, yorum, tablo, pay, secili, aciklama) in enumerate(bolum):
        if i:
            yaz(bas, 13, LAC, True, 10)
        yaz(yorum, 10, YES, True)
        doc.paragraphs[-1].paragraph_format.space_after = Pt(5)
        t = doc.add_table(rows=0, cols=len(pay))
        t.autofit = False
        for col, w in zip(t.columns, pay):
            col.width = Mm(1.78*w)
        for k, row in enumerate(tablo):
            tr = t.add_row()
            tr.height = Pt(18)
            for j, (cell, val) in enumerate(zip(tr.cells, row)):
                bg = OxmlElement("w:shd")
                bg.set(qn("w:fill"), renk(k, secili))
                cell._tc.get_or_add_tcPr().append(bg)
                p = cell.paragraphs[0]
                p.alignment = 0 if sola(row, j) else 2
                yaz(val, 9.5, LAC if k else BEYAZ, k in (0, secili), 3, p)
        yaz(aciklama, 9.5)
        if not i:
            yaz(NOT, 9)
    yaz(birim(d), 9, MAVI, False, 9)
    yaz(SINIR, 9, YES, True)
    yaz("SHA-256   " + kimlik, 8)
    doc.save(str(yol))


def pdf(yol, d, bolum, kimlik, font):
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.colors import HexColor
    for tag, p in zip(("DuZ", "Koyu"), font):
        pdfmetrics.registerFont(TTFont(tag, str(p)))
    w, h = A4
    c = Canvas(str(yol), pagesize=A4)
    c.setAuthor("")
    c.setTitle(BASLIK)

    def kutu(y, boy, bg):
        c.setFillColor(HexColor("#" + bg))
        c.rect(32, h-y-boy, w-64, boy, fill=1, stroke=0)

    def yaz(y, metin, boy=10, renk=LAC, koyu=False, x=32, sag=False, en=w-64):
        f = "Koyu" if koyu else "DuZ"
        c.setFillColor(HexColor("#"+renk))
        punto = min(boy, boy*en/pdfmetrics.stringWidth(metin, f, boy))
        if punto < 8:
            raise horizon.Hata("Tablo tek sayfalık yayın alanına sığmıyor.")
        c.setFont(f, punto)
        (c.drawRightString if sag else c.drawString)(x, h-y, metin)

    yaz(38, etiket(d), 10, MAVI, True)
    yaz(72, BASLIK, 23, LAC, True)
    y = 81
    for i, (bas, yorum, tablo, pay, secili, aciklama) in enumerate(bolum):
        if i:
            yaz(y+22, bas, 15, LAC, True)
            y += 29
        yaz(y+13, yorum, 11, YES, True)
        y += 23
        for k, row in enumerate(tablo):
            kutu(y, 23, renk(k, secili))
            x = 32
            for j, (val, yuzde) in enumerate(zip(row, pay)):
                en = (w-64)*yuzde/100
                sol = sola(row, j)
                yaz(y+15, val, 10, LAC if k else BEYAZ, k in (0, secili),
                    x+7 if sol else x+en-7, not sol, en-14)
                x += en
            y += 23
        yaz(y+15, aciklama)
        y += 19
        if not i:
            yaz(y+10, NOT, 9)
            y += 15
    kutu(752, 1, YES)
    yaz(772, birim(d), 9, MAVI)
    yaz(790, SINIR, 10, YES, True)
    yaz(809, "SHA-256   " + kimlik, 8)
    c.save()


def sunum(yol, d, bolum, kimlik):
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from pptx import Presentation
    from pptx.util import Inches, Pt
    from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
    from pptx.dml.color import RGBColor
    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(13.333), Inches(7.5)
    deck.core_properties.author = deck.core_properties.last_modified_by = ""
    deck.core_properties.comments = ""
    for i, (bas, yorum, tablo, pay, secili, aciklama) in enumerate(bolum):
        slide = deck.slides.add_slide(deck.slide_layouts[6])

        def yaz(t, y=0, boy=15, c=LAC, koyu=False, frame=None, sol=True, genislik=100):
            frame_is_cell = frame is not None
            if frame is None:
                frame = slide.shapes.add_textbox(Inches(.65), Inches(y), Inches(12), Inches(.54)).text_frame
            frame.margin_top = frame.margin_bottom = 0
            frame.vertical_anchor = MSO_ANCHOR.MIDDLE
            frame.auto_size = None
            p = frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if sol else PP_ALIGN.RIGHT
            run = p.add_run()
            en = (11.8*genislik/100 if frame_is_cell else 12)*72 - 16
            boy = min(boy, boy*en/stringWidth(t, "Koyu" if koyu else "DuZ", boy))
            if boy < 10:
                raise horizon.Hata("Metin sunuma sığmıyor.")
            run.text = t
            f = run.font
            f.name, f.size, f.bold, f.color.rgb = "Arial", Pt(boy), koyu, RGBColor.from_string(c)

        yaz(etiket(d) + f"      /      0{i+1} / 03", .1, 13, MAVI, True)
        yaz(bas, .63, 31, LAC, True)
        yaz(yorum, 1.2, 18, YES, True)
        obj = slide.shapes.add_table(len(tablo), len(pay), Inches(.75), Inches(1.98),
                                     Inches(11.8), Inches(3.45))
        for j, a in enumerate(pay):
            obj.table.columns[j].width = Inches(11.8*a/100)
        for k, row in enumerate(tablo):
            for j, val in enumerate(row):
                cell = obj.table.cell(k, j)
                cell.fill.solid()
                cell.fill.fore_color.rgb = RGBColor.from_string(renk(k, secili))
                yaz(val, 0, 16 if i == 0 else 18, LAC if k else BEYAZ, k in (0, secili),
                    cell.text_frame, sola(row, j), pay[j])
        yaz(aciklama, 5.54, 16, LAC, True)
        yaz(NOT if not i else birim(d), 6.0, 13, MAVI)
        yaz(("¹ Bugünkü değer.  " if not i else "") + SINIR, 6.39, 12, YES)
        yaz("SHA-256   " + kimlik, 6.79, 10)
    deck.save(str(yol))


def excel(yol, d, bolum, kimlik):
    from xlsxwriter import Workbook
    with Workbook(str(yol)) as book:
        ana, detay = [book.add_worksheet(x) for x in ("Karar", "Yillar")]

        def stil(bg=BEYAZ, fg=LAC, boy=11, kalin=False, sayi="General"):
            return book.add_format(dict(font_name="Arial", font_size=boy, bold=kalin,
                                        bg_color="#"+bg, font_color="#"+fg,
                                        valign="vcenter", num_format=sayi))
        bas = stil(LAC, BEYAZ, 12, True)
        alt = stil(SOLUK, MAVI, 11, True)
        dip = stil(BEYAZ, LAC, 10)
        tl = stil(BEYAZ, YES, 11, True, "#,##0.00")
        oran = stil(ACIK, MAVI, 11, True, "0.00%" if d["iskonto_bp"] % 100 else "0%")
        secili = stil(ACIK, YES, 11, True)
        for ws, widths in ((ana, [28, 22, 20, 18, 26]), (detay, [25, 9, 14, 17, 17, 16, 16, 18])):
            ws.hide_gridlines(2)
            ws.set_paper(9)
            ws.set_default_row(21)
            ws.fit_to_pages(1, 1)
            ws.freeze_panes(5, 1)
            for j, width in enumerate(widths):
                ws.set_column(j, j, width)
            ws.merge_range(0, 0, 0, len(widths)-1, etiket(d), bas)
            ws.merge_range(1, 0, 1, len(widths)-1, "SHA-256   " + kimlik, dip)
        detay.set_landscape()
        detay.merge_range("A3:H3", "Yıl sonu net tutarı, tasarruf ve kalıntı değeri düşüldükten sonraki giderdir.", dip)
        detay.merge_range("A4:H4", "Kalıntı değeri bilgi amaçlıdır. Net tutardan ikinci kez düşmeyin.", dip)
        detay.write_row("A5", ["Seçenek", "Yıl", "Talep", "Açık işler", "Yıl başı", "Yıl sonu net", "Kalıntı", "Bugünkü TL"], bas)
        ana.write("A3", "Reel iskonto", alt)
        ana.write("B3", d["iskonto_bp"]/10000, oran)
        ana.merge_range("C3:E3", "Maliyet ve net fark bugünkü değerle gösterilir.", dip)
        ana.merge_range("A4:E4", bolum[0][1], stil(ACIK, YES, 11, True))
        ana.write_row("A5", ["Seçenek", "Maliyet", "Net fark", "Açık işler", "Aşılan sınır"], bas)
        def degerler(s):
            akis = [(int(Decimal(y["yil_basi_tl"])*100), int(Decimal(y["yil_sonu_net_tl"])*100))
                    for y in s["yillar"]]
            return horizon.bugun(akis, d["iskonto_bp"])

        baz = sum(degerler(d["secenekler"][0]))
        for i, s in enumerate(d["secenekler"]):
            a, r = 6+5*i, 6+i
            seri = degerler(s)
            toplam = sum(seri)
            for j, y in enumerate(s["yillar"]):
                k = a+j
                detay.write_row("A"+str(k), [ad(s["ad"]), j+1, y["talep"], y["acik"],
                    float(y["yil_basi_tl"]), float(y["yil_sonu_net_tl"]), float(y["kalinti_tl"])], alt if i%2 else dip)
                detay.write_formula(f"H{k}", f"=E{k}/(1+Karar!$B$3)^(B{k}-1)+F{k}/(1+Karar!$B$3)^B{k}",
                                    tl, float(seri[j]/100))
            ana.write(f"A{r}", bolum[0][2][i+1][0], secili if s["ad"] == d["en_iyi"] else alt)
            ana.write_formula(f"B{r}", f"=SUM(Yillar!H{a}:H{a+4})", tl, float(toplam/100))
            ana.write_formula(f"C{r}", f"=$B$6-B{r}", tl, float((baz-toplam)/100))
            ana.write_formula(f"D{r}", f"=SUM(Yillar!D{a}:D{a+4})", dip, s["acik"])
            ana.write(f"E{r}", ihlal(s), dip)
        ana.conditional_format("D6:D12", {"type": "data_bar", "bar_color": "#A7C8EE"})
        ana.merge_range("A14:E14", "Duyarlılık   /   Her oran için en düşük maliyetli uygun seçenek", bas)
        for i, x in enumerate(d["duyarlilik"], 15):
            ana.write(f"A{i}", x["iskonto_bp"]/10000, oran)
            ana.merge_range(f"B{i}:C{i}", bolum[2][2][i-14][1],
                            secili if x["iskonto_bp"] == d["iskonto_bp"] else alt)
            ana.write(f"D{i}", float(x["net_fark_tl"][x["en_iyi"]]), tl)
            ana.write(f"E{i}", "TL net fark", dip)
        for i, t in enumerate([NOT, bolum[0][5], bolum[1][1], SINIR, bolum[2][1], bolum[2][5],
                "Metinler, sınır durumları ve duyarlılık tablosu ilk sonuçtan alınır. Hücre değişikliklerini izlemez."], 21):
            ana.merge_range(f"A{i}:E{i}", t, dip)


def yerel(adres):
    ham = str(adres)
    yol = Path(adres)
    if (not ham.strip() or ham.replace("\\", "/").startswith(("-", "//")) or ".." in yol.parts
            or (yol.drive and not yol.is_absolute())):
        raise horizon.Hata("Yerel yol gerekli. UNC ve üst dizin geçişi desteklenmiyor.")
    yol = yol.absolute()
    for parca in (*reversed(yol.parents), yol):
        try:
            bilgi = parca.lstat()
        except FileNotFoundError:
            continue
        if (stat.S_ISLNK(bilgi.st_mode)
                or getattr(bilgi, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise horizon.Hata("Yolda simgesel bağlantı veya junction kullanılamaz.")
    return yol


def calistir(args):
    if not (len(args) == 1 or len(args) == 4 and args[1] == "--dosya" and args[3] == "--yerel-izin"):
        raise horizon.Hata("Kullanım · publish.py YENI_DIZIN [--dosya plan.json --yerel-izin]")
    yer = yerel(args[0])
    if yer.exists() or not yer.parent.is_dir():
        raise horizon.Hata("Mevcut bir yerel klasör altında yeni dizin adı gerekli.")
    try:
        dosya = yerel(args[2] if len(args) == 4 else horizon.ORNEK)
        d = horizon.plan(horizon.oku(dosya, True))
    except horizon.Hata:
        raise
    except (ValueError, OSError, ArithmeticError, RecursionError) as exc:
        raise horizon.Hata("Yerel yatırım JSON dosyası okunamadı veya geçersiz.") from exc
    if len(args) == 1 and d["girdi_sha256"] != GIRDI:
        raise horizon.Hata("Varsayılan sentetik örneğin kimliği değişmiş.")
    bolum = bolumler(d)
    for mod, isim in PAKET.items():
        try:
            import_module(mod)
        except ImportError as exc:
            raise horizon.Hata(f"Yayın bağımlılığı eksik veya yüklenemedi · {isim}") from exc
    font = fontlar()
    veri = (json.dumps(d, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)+"\n").encode()
    kimlik = sha256(veri).hexdigest()
    with TemporaryDirectory(dir=yer.parent) as gecici:
        yayin = Path(gecici) / "yayin"
        yayin.mkdir()
        pdf(yayin/"karar.pdf", d, bolum, kimlik, font)
        word(yayin/"karar.docx", d, bolum, kimlik)
        sunum(yayin/"karar.pptx", d, bolum, kimlik)
        excel(yayin/"karar.xlsx", d, bolum, kimlik)
        (yayin/"sonuc.json").write_bytes(veri)
        yayin.rename(yer)
    return {"sonuc_sha256": kimlik, "dosyalar": ["karar."+x for x in ("docx","pdf","pptx","xlsx")] + ["sonuc.json"]}


if __name__ == "__main__":
    try:
        print(json.dumps(calistir(sys.argv[1:]), ensure_ascii=False))
    except horizon.Hata as hata:
        sys.exit(str(hata))
    except (OSError, ValueError, RuntimeError, ImportError):
        sys.exit("Yayın tamamlanamadı. Hedefi, fontları ve yayın bağımlılıklarını kontrol edin.")

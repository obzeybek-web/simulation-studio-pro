"""Yalnız standart kitaplıkla PowerPoint (OOXML) sunumu. Başlıklar gerçek başlık yer tutucusu, tablolar gerçek tablo, grafikler düzenlenebilir şekildir.

Boyutlar 1280 × 720 pikseldir. Aynı içerik her makinede aynı baytı verir: dosyada tarih, kullanıcı veya bilgisayar adı yoktur.
"""
import io
from xml.sax.saxutils import escape, quoteattr
import zipfile

from cizim import CIZGI, INK, SOLUK, YUZEY, genislik

EMU, EN, BOY = 9525, 1280, 720
YAZI = "Segoe UI"
AD = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
ILISKI = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
BAS = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
ZAMAN = (1980, 1, 1, 0, 0, 0)

emu = lambda v: str(round(v * EMU))
xfrm = lambda x, y, w, h, ad="a": f'<{ad}:xfrm><a:off x="{emu(x)}" y="{emu(y)}"/><a:ext cx="{emu(max(0, w))}" cy="{emu(max(0, h))}"/></{ad}:xfrm>'
dolgu = lambda renk: f'<a:solidFill><a:srgbClr val="{renk}"/></a:solidFill>' if renk else "<a:noFill/>"


def ozellik(boy, renk, kalin):
    return f'<a:rPr lang="tr-TR" sz="{round(boy * 75)}" b="{int(kalin)}" dirty="0">{dolgu(renk)}</a:rPr>'


def paragraf(parcalar, hiza="l", arali=0, satir=100):
    """parcalar: (metin, piksel boy, renk, kalın) listesi."""
    ic = "".join(f"<a:r>{ozellik(b, r, k)}<a:t>{escape(m)}</a:t></a:r>" for m, b, r, k in parcalar)
    return f'<a:p><a:pPr algn="{hiza}"><a:lnSpc><a:spcPct val="{satir * 1000}"/></a:lnSpc><a:spcBef><a:spcPts val="{round(arali * 75)}"/></a:spcBef><a:buNone/></a:pPr>{ic}</a:p>'


class Slayt:
    def __init__(self, baslik, duzen=2):
        self.baslik, self.duzen, self.ogeler, self.no = baslik, duzen, [], 1

    def kimlik(self):
        self.no += 1
        return self.no

    def metin(self, x, y, w, h, paragraflar, zemin=None, cerceve=None, bosluk=0, dikey="t", ad="Metin"):
        """paragraflar: hazır <a:p> metinleri."""
        self.ogeler.append(
            f'<p:sp><p:nvSpPr><p:cNvPr id="{self.kimlik()}" name={quoteattr(ad)}/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr>{xfrm(x, y, w, h)}<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
            f'{dolgu(zemin)}' + (f'<a:ln w="12700">{dolgu(cerceve)}</a:ln>' if cerceve else "") +
            f'</p:spPr><p:txBody><a:bodyPr wrap="square" lIns="{emu(bosluk)}" tIns="{emu(bosluk * .7)}" rIns="{emu(bosluk)}" bIns="{emu(bosluk * .7)}" anchor="{dikey}"><a:noAutofit/></a:bodyPr><a:lstStyle/>'
            + "".join(paragraflar) + "</p:txBody></p:sp>")

    def kutu(self, x, y, w, h, renk, ad="Şerit"):
        self.ogeler.append(f'<p:sp><p:nvSpPr><p:cNvPr id="{self.kimlik()}" name={quoteattr(ad)}/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr>{xfrm(x, y, w, h)}<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
                           f'{dolgu(renk)}<a:ln><a:noFill/></a:ln></p:spPr><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:endParaRPr lang="tr-TR"/></a:p></p:txBody></p:sp>')

    def tablo(self, x, y, enler, satirlar, boy=16, satir_boyu=30, ad="Tablo"):
        """satirlar: hücre listeleri. Hücre: metin veya (metin, renk, kalın, zemin). İlk satır başlıktır. İlk sütun sola, diğerleri sağa yaslanır, metin sütunu '<' ile başlar."""
        no = self.kimlik()
        ic_pay = 8 if any(isinstance(r[0], tuple) and r[0][3] for r in satirlar) else 0  # Boyalı satır varsa ilk sütun hep aynı hizada başlar.
        ln = lambda k, renk: f'<a:{k} w="9525">{dolgu(renk)}</a:{k}>' if renk else f'<a:{k} w="0"><a:noFill/></a:{k}>'
        govde = []
        for i, satir in enumerate(satirlar):
            h = []
            for j, hucre in enumerate(satir):
                m, renk, kalin, zemin = hucre if isinstance(hucre, tuple) else (hucre, SOLUK if not i else INK, False, None)
                sol = j == 0 or m.startswith("<")
                h.append(f'<a:tc><a:txBody><a:bodyPr/><a:lstStyle/>{paragraf([(m.lstrip("<"), boy * (.88 if not i else 1), renk, kalin)], "l" if sol else "r")}</a:txBody>'
                         f'<a:tcPr marL="{emu(8 if j else ic_pay)}" marR="{emu(8)}" marT="{emu(4)}" marB="{emu(4)}" anchor="ctr">{ln("lnL", None)}{ln("lnR", None)}{ln("lnT", None)}{ln("lnB", CIZGI)}{dolgu(zemin)}</a:tcPr></a:tc>')
            govde.append(f'<a:tr h="{emu(satir_boyu)}">{"".join(h)}</a:tr>')
        self.ogeler.append(
            f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="{no}" name={quoteattr(ad)}/><p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr>'
            f'{xfrm(x, y, sum(enler), satir_boyu * len(satirlar), "p")}<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table"><a:tbl><a:tblPr firstRow="1"/>'
            f'<a:tblGrid>{"".join(f"""<a:gridCol w="{emu(w)}"/>""" for w in enler)}</a:tblGrid>{"".join(govde)}</a:tbl></a:graphicData></a:graphic></p:graphicFrame>')

    def cizim(self, c, x0, y0, olcek=1.0):
        """Cizim nesnesini tek grupta düzenlenebilir şekillere çevirir. Açıklaması ekran okuyucu metnidir."""
        ic, no = [], self.kimlik()
        cizgi = lambda renk, kalin, kesik=False: f'<a:ln w="{round(kalin * olcek * EMU)}">{dolgu(renk)}{"""<a:prstDash val="dash"/>""" if kesik else ""}<a:round/></a:ln>'
        sp = lambda ad, geo, bicim: (f'<p:sp><p:nvSpPr><p:cNvPr id="{self.kimlik()}" name="{ad}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr>{geo}{bicim}</p:spPr>'
                                     '<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:endParaRPr lang="tr-TR"/></a:p></p:txBody></p:sp>')
        X, Y = (lambda v: x0 + v * olcek), (lambda v: y0 + v * olcek)
        for tur, *a in c.o:
            if tur == "kutu":
                x, y, w, h, renk, cerceve, kose, kesik = a
                geo = f'<a:prstGeom prst="roundRect"><a:avLst><a:gd name="adj" fmla="val {min(50000, round(100000 * kose / min(w, h)))}"/></a:avLst></a:prstGeom>' if kose else '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
                ic.append(sp("Çubuk", xfrm(X(x), Y(y), w * olcek, h * olcek) + geo, dolgu(renk) + (cizgi(cerceve, 1.6, kesik) if cerceve else "<a:ln><a:noFill/></a:ln>")))
            elif tur == "daire":
                x, y, r, renk = a
                ic.append(sp("Nokta", xfrm(X(x - r), Y(y - r), 2 * r * olcek, 2 * r * olcek) + '<a:prstGeom prst="ellipse"><a:avLst/></a:prstGeom>', dolgu(renk) + "<a:ln><a:noFill/></a:ln>"))
            elif tur in ("cizgi", "yol"):
                nokta, renk, kalin, kesik = ([(a[0], a[1]), (a[2], a[3])], a[4], a[5], a[6]) if tur == "cizgi" else (a[0], a[1], a[2], False)
                x, y = min(p for p, _ in nokta), min(q for _, q in nokta)
                w, h = max(p for p, _ in nokta) - x, max(q for _, q in nokta) - y
                yol = "".join(f'<a:{"lnTo" if i else "moveTo"}><a:pt x="{emu(p - x)}" y="{emu(q - y)}"/></a:{"lnTo" if i else "moveTo"}>' for i, (p, q) in enumerate(nokta))
                ic.append(sp("Çizgi", xfrm(X(x), Y(y), w * olcek, h * olcek) + f'<a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/><a:rect l="0" t="0" r="r" b="b"/><a:pathLst><a:path w="{emu(w)}" h="{emu(h)}" fill="none">{yol}</a:path></a:pathLst></a:custGeom>',
                             "<a:noFill/>" + cizgi(renk, kalin, kesik)))
            else:
                x, y, metin, boy, renk, kalin, hiza = a
                w = genislik(metin, boy) * 1.2 + 12
                sol = {"sol": x, "orta": x - w / 2, "sag": x - w}[hiza]
                ic.append(f'<p:sp><p:nvSpPr><p:cNvPr id="{self.kimlik()}" name="Etiket"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr>{xfrm(X(sol), Y(y - boy * 1.08), w * olcek, boy * 1.35 * olcek)}'
                          '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr><p:txBody><a:bodyPr wrap="none" lIns="0" tIns="0" rIns="0" bIns="0" anchor="t"><a:noAutofit/></a:bodyPr><a:lstStyle/>'
                          + paragraf([(metin, boy * olcek, renk, kalin)], {"sol": "l", "orta": "ctr", "sag": "r"}[hiza]) + "</p:txBody></p:sp>")
        w, h = c.en * olcek, c.boy * olcek
        self.ogeler.append(f'<p:grpSp><p:nvGrpSpPr><p:cNvPr id="{no}" name="Grafik" descr={quoteattr(c.baslik)}/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="{emu(x0)}" y="{emu(y0)}"/>'
                           f'<a:ext cx="{emu(w)}" cy="{emu(h)}"/><a:chOff x="{emu(x0)}" y="{emu(y0)}"/><a:chExt cx="{emu(w)}" cy="{emu(h)}"/></a:xfrm></p:grpSpPr>{"".join(ic)}</p:grpSp>')

    def xml(self):
        bas = (f'<p:sp><p:nvSpPr><p:cNvPr id="{self.kimlik()}" name="Başlık"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="{"ctrTitle" if self.duzen == 1 else "title"}"/></p:nvPr></p:nvSpPr>'
               f'<p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="tr-TR" dirty="0"/><a:t>{escape(self.baslik)}</a:t></a:r></a:p></p:txBody></p:sp>')
        no = (f'<p:sp><p:nvSpPr><p:cNvPr id="{self.kimlik()}" name="Slayt numarası"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="sldNum" sz="quarter" idx="12"/></p:nvPr></p:nvSpPr>'
              '<p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:fld id="{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}" type="slidenum"><a:rPr lang="tr-TR"/><a:t>‹#›</a:t></a:fld></a:p></p:txBody></p:sp>') if self.duzen != 1 else ""
        return f'{BAS}<p:sld {AD}><p:cSld><p:spTree>{AGAC}{bas}{"".join(self.ogeler)}{no}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>'


AGAC = ('<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>')
TEMA = [("dk1", INK), ("lt1", YUZEY), ("dk2", "12456B"), ("lt2", "EEF1F5"), ("accent1", "17699C"), ("accent2", "0B6E60"), ("accent3", "A9480A"), ("accent4", "5C3A9E"),
        ("accent5", "C08A2D"), ("accent6", "B0122C"), ("hlink", "17699C"), ("folHlink", "5C3A9E")]


def tema():
    yazi = f'<a:latin typeface="{YAZI}"/><a:ea typeface=""/><a:cs typeface=""/>'
    d, l = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>', '<a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'
    return (f'{BAS}<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Simulation Studio Pro"><a:themeElements><a:clrScheme name="Studio">'
            + "".join(f'<a:{ad}><a:srgbClr val="{r}"/></a:{ad}>' for ad, r in TEMA)
            + f'</a:clrScheme><a:fontScheme name="Studio"><a:majorFont>{yazi}</a:majorFont><a:minorFont>{yazi}</a:minorFont></a:fontScheme><a:fmtScheme name="Studio"><a:fillStyleLst>{d * 3}</a:fillStyleLst>'
            f'<a:lnStyleLst>{l * 3}</a:lnStyleLst><a:effectStyleLst>{"<a:effectStyle><a:effectLst/></a:effectStyle>" * 3}</a:effectStyleLst><a:bgFillStyleLst>{d * 3}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>')


def yer_tutucu(no, ad, tur, x, y, w, h, boy, renk, kalin, dikey, ek="", metin="Başlık", hiza="l"):
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{no}" name="{ad}"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph {tur}/></p:nvPr></p:nvSpPr><p:spPr>{xfrm(x, y, w, h)}<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
            f'<p:txBody><a:bodyPr lIns="0" tIns="0" rIns="0" bIns="0" anchor="{dikey}"><a:normAutofit/></a:bodyPr><a:lstStyle><a:lvl1pPr algn="{hiza}"><a:lnSpc><a:spcPct val="95000"/></a:lnSpc><a:buNone/>'
            f'<a:defRPr sz="{round(boy * 75)}" b="{int(kalin)}">{dolgu(renk)}<a:latin typeface="+mj-lt"/></a:defRPr></a:lvl1pPr></a:lstStyle><a:p>{ek or f"""<a:r><a:rPr lang="tr-TR"/><a:t>{metin}</a:t></a:r>"""}</a:p></p:txBody></p:sp>')


def ana_sayfa(uyari):
    """Ana slayt: uyarı şeridi bütün slaytlarda görünür ve tek slayttan silinemez."""
    serit = (f'<p:sp><p:nvSpPr><p:cNvPr id="9" name="Uyarı"/><p:cNvSpPr txBox="1"/><p:nvPr userDrawn="1"/></p:nvSpPr><p:spPr>{xfrm(60, 678, 1000, 24)}<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr>'
             f'<p:txBody><a:bodyPr wrap="square" lIns="0" tIns="0" rIns="0" bIns="0" anchor="ctr"/><a:lstStyle/>{paragraf([(uyari, 14, "B0122C", True)])}</p:txBody></p:sp>')
    no = yer_tutucu(10, "Slayt numarası", 'type="sldNum" sz="quarter" idx="12"', 1140, 678, 80, 24, 14, SOLUK, False, "ctr", '<a:fld id="{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}" type="slidenum"><a:rPr lang="tr-TR"/><a:t>‹#›</a:t></a:fld>', hiza="r")
    duzey = "".join(f'<a:lvl{i}pPr marL="0" indent="0"><a:buNone/><a:defRPr sz="1600">{dolgu(INK)}<a:latin typeface="+mn-lt"/></a:defRPr></a:lvl{i}pPr>' for i in range(1, 10))
    return (f'{BAS}<p:sldMaster {AD}><p:cSld><p:bg><p:bgPr>{dolgu(YUZEY)}<a:effectLst/></p:bgPr></p:bg><p:spTree>{AGAC}'
            f'{yer_tutucu(2, "Başlık", """type="title\"""", 60, 36, 1160, 84, 34, INK, True, "ctr")}{serit}{no}</p:spTree></p:cSld>'
            '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
            '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/><p:sldLayoutId id="2147483650" r:id="rId2"/></p:sldLayoutIdLst>'
            f'<p:txStyles><p:titleStyle><a:lvl1pPr algn="l"><a:buNone/><a:defRPr sz="2550" b="1">{dolgu(INK)}<a:latin typeface="+mj-lt"/></a:defRPr></a:lvl1pPr></p:titleStyle><p:bodyStyle>{duzey}</p:bodyStyle><p:otherStyle>{duzey}</p:otherStyle></p:txStyles></p:sldMaster>')


def duzen(no):
    ad, tur = (("Kapak", "title"), ("Başlık ve içerik", "titleOnly"))[no - 1]
    bas = (yer_tutucu(2, "Başlık", 'type="ctrTitle"', 60, 170, 1000, 170, 50, INK, True, "b") if no == 1 else
           '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Başlık"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr><p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="tr-TR"/><a:t>Başlık</a:t></a:r></a:p></p:txBody></p:sp>'
           '<p:sp><p:nvSpPr><p:cNvPr id="3" name="Slayt numarası"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="sldNum" sz="quarter" idx="12"/></p:nvPr></p:nvSpPr><p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:fld id="{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}" type="slidenum"><a:rPr lang="tr-TR"/><a:t>‹#›</a:t></a:fld></a:p></p:txBody></p:sp>')
    return f'{BAS}<p:sldLayout {AD} type="{tur}" preserve="1"><p:cSld name="{ad}"><p:spTree>{AGAC}{bas}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>'


def iliskiler(*liste):
    return f'{BAS}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(
        f'<Relationship Id="rId{i}" Type="{tur if tur.startswith("http") else ILISKI + tur}" Target="{hedef}"/>' for i, (tur, hedef) in enumerate(liste, 1)) + "</Relationships>"


def yaz(slaytlar, baslik, uyari):
    """Döner: .pptx baytları."""
    n, tur = len(slaytlar), "application/vnd.openxmlformats-officedocument.presentationml."
    icerik = [("/ppt/presentation.xml", tur + "presentation.main+xml"), ("/ppt/slideMasters/slideMaster1.xml", tur + "slideMaster+xml"), ("/ppt/slideLayouts/slideLayout1.xml", tur + "slideLayout+xml"),
              ("/ppt/slideLayouts/slideLayout2.xml", tur + "slideLayout+xml"), ("/ppt/theme/theme1.xml", "application/vnd.openxmlformats-officedocument.theme+xml"), ("/ppt/presProps.xml", tur + "presProps+xml"),
              ("/ppt/viewProps.xml", tur + "viewProps+xml"), ("/ppt/tableStyles.xml", tur + "tableStyles+xml"), ("/docProps/core.xml", "application/vnd.openxmlformats-package.core-properties+xml"),
              ("/docProps/app.xml", "application/vnd.openxmlformats-officedocument.extended-properties+xml")] + [(f"/ppt/slides/slide{i}.xml", tur + "slide+xml") for i in range(1, n + 1)]
    dosyalar = {
        "[Content_Types].xml": f'{BAS}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                               + "".join(f'<Override PartName="{ad}" ContentType="{t}"/>' for ad, t in icerik) + "</Types>",
        "_rels/.rels": iliskiler(("officeDocument", "ppt/presentation.xml"), ("http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties", "docProps/core.xml"), ("extended-properties", "docProps/app.xml")),
        "docProps/core.xml": f'{BAS}<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
                             f'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><dc:title>{escape(baslik)}</dc:title><dc:creator>Simulation Studio Pro</dc:creator><dc:language>tr-TR</dc:language></cp:coreProperties>',
        "docProps/app.xml": f'{BAS}<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Application>Simulation Studio Pro</Application><Slides>{n}</Slides></Properties>',
        "ppt/presentation.xml": f'{BAS}<p:presentation {AD} saveSubsetFonts="1"><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst>'
                                + "".join(f'<p:sldId id="{255 + i}" r:id="rId{i + 1}"/>' for i in range(1, n + 1)) + f'</p:sldIdLst><p:sldSz cx="{emu(EN)}" cy="{emu(BOY)}"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>',
        "ppt/_rels/presentation.xml.rels": iliskiler(("slideMaster", "slideMasters/slideMaster1.xml"), *[("slide", f"slides/slide{i}.xml") for i in range(1, n + 1)],
                                                     ("presProps", "presProps.xml"), ("viewProps", "viewProps.xml"), ("theme", "theme/theme1.xml"), ("tableStyles", "tableStyles.xml")),
        "ppt/presProps.xml": f"{BAS}<p:presentationPr {AD}/>", "ppt/viewProps.xml": f"{BAS}<p:viewPr {AD}/>",
        "ppt/tableStyles.xml": f'{BAS}<a:tblStyleLst xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" def="{{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}}"/>',
        "ppt/theme/theme1.xml": tema(), "ppt/slideMasters/slideMaster1.xml": ana_sayfa(uyari),
        "ppt/slideMasters/_rels/slideMaster1.xml.rels": iliskiler(("slideLayout", "../slideLayouts/slideLayout1.xml"), ("slideLayout", "../slideLayouts/slideLayout2.xml"), ("theme", "../theme/theme1.xml")),
    }
    for i in (1, 2):
        dosyalar[f"ppt/slideLayouts/slideLayout{i}.xml"] = duzen(i)
        dosyalar[f"ppt/slideLayouts/_rels/slideLayout{i}.xml.rels"] = iliskiler(("slideMaster", "../slideMasters/slideMaster1.xml"))
    for i, s in enumerate(slaytlar, 1):
        dosyalar[f"ppt/slides/slide{i}.xml"] = s.xml()
        dosyalar[f"ppt/slides/_rels/slide{i}.xml.rels"] = iliskiler(("slideLayout", f"../slideLayouts/slideLayout{s.duzen}.xml"))
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for ad, metin in dosyalar.items():
            bilgi = zipfile.ZipInfo(ad, ZAMAN)
            bilgi.compress_type, bilgi.create_system = zipfile.ZIP_DEFLATED, 0
            z.writestr(bilgi, metin.encode("utf-8"))
    return b.getvalue()

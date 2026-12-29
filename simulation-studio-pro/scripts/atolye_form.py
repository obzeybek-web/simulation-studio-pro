"""Atölye ayı altı sayfalık XLSX formunu (form-6) üretir ve okur."""
from datetime import date, datetime, time, timedelta
import io
import math
import re
from xml.sax.saxutils import escape, quoteattr
import zipfile

from operations import label
from reader import MAX_BYTES, check, folded
import tablo
import tani

_NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
_BAS = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_P = "http://schemas.openxmlformats.org/package/2006/"
_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_M = "application/vnd.openxmlformats-officedocument.spreadsheetml."
_HARF = "ABCDEFGH"
_INF = 10**18

# biçim: 0 genel, 1 tarih-saat, 2 tarih, 3 saat, 4 başlık, 5 metin
_SAYFALAR = (
    ("plan", "Görev planı", (
        ("Tarih", "tarih", 2, 16, None, "GG.AA.YYYY veya YYYY-AA-GG (2000–2099)"),
        ("Saat", "saat", 3, 12, None, "SS:DD (ör. 06:30)"),
        ("Süre (dk)", "sure dk", 0, 14, ("whole", 1, 1440), "1 ile 1440 arası tam dakika"),
        ("Araç türü", "arac turu", 5, 22, None, "En çok 48 karakter; Filo durumu ile aynı"),
        ("Adet", "adet", 0, 12, ("whole", 1, 99), "1 ile 99 arası tam sayı"),
    )),
    ("filo", "Filo durumu", (
        ("Araç", "arac", 5, 20, None, "En çok 48 karakter; baştaki sıfır korunur"),
        ("Tür", "tur", 5, 22, None, "En çok 48 karakter; aynı araçta değişmez"),
        ("Başlangıç", "baslangic", 1, 20, None, "GG.AA.YYYY SS:DD (saat yoksa 00:00)"),
        ("Bitiş", "bitis", 1, 20, None, "Boşsa sürüyor; doluysa başlangıçtan sonra"),
    )),
    ("bakim", "Bakım takvimi", (
        ("Araç", "arac", 5, 20, None, "Filo durumu sayfasındaki araç kodu"),
        ("Giriş", "giris", 1, 20, None, "GG.AA.YYYY SS:DD (saat yoksa 00:00)"),
        ("Süre (saat)", "sure saat", 0, 14, ("decimal", 0.5, 2000), "0,5 ile 2000 arası saat"),
        ("Yer", "yer", 5, 22, None, "Atölye yeri sayfasındaki yer adı"),
    )),
    ("ariza", "Arıza", (
        ("Araç", "arac", 5, 20, None, "Filo durumu sayfasındaki araç kodu"),
        ("Arıza anı", "ariza ani", 1, 20, None, "GG.AA.YYYY SS:DD (saat yoksa 00:00)"),
        ("Giriş", "giris", 1, 20, None, "Atölye başlangıcı; boşsa bekliyor"),
        ("Dönüş", "donus", 1, 20, None, "Boşsa açık; doluysa girişten sonra"),
        ("Yer", "yer", 5, 22, None, "Atölye yeri sayfasındaki yer adı"),
    )),
    ("yer", "Atölye yeri", (
        ("Seçenek", "secenek", 0, 12, ("whole", 1, 4), "Boş veya 1: bugünkü düzen; 2–4: seçenek"),
        ("Yer", "yer", 5, 22, None, "En çok 48 karakter; 2–4 yalnız 1'dekileri yazar"),
        ("Adet", "adet", 0, 12, ("whole", 1, 99), "Aynı anda çalışılan iş sayısı (1–99)"),
        ("Açılış", "acilis", 3, 12, None, "SS:DD (ör. 08:00)"),
        ("Kapanış", "kapanis", 3, 12, None, "SS:DD (kapanış <= açılış ertesi gün)"),
        ("Günler", "gunler", 5, 22, None, "her gün, Pzt-Cum, Cmt-Pzt veya Pzt, Çar, Cmt"),
    )),
    ("kayit", "Gerçekleşen görev", (
        ("Tarih", "tarih", 2, 16, None, "GG.AA.YYYY veya YYYY-AA-GG (2000–2099)"),
        ("Araç türü", "arac turu", 5, 22, None, "Filo durumu sayfasındaki araç türü"),
        ("İstenen", "istenen", 0, 14, ("whole", 0, 999), "0 ile 999 arası tam sayı"),
        ("Karşılanan", "karsilanan", 0, 14, ("whole", 0, 999), "0 ile 999 arası, istenenden büyük olamaz"),
    )),
)

_ACIKLAMA = (
    ("Atölye ayı formu — doldurma kılavuzu", ""),
    ("Gizlilik uyarısı", "Buraya ad, telefon, TCKN yazmayın. Araç, tür ve yer adlarını en çok 48 karakterlik kısa kodlarla yazın; tarihlerde 2000–2099 aralığını, saatlerde SS:DD biçimini kullanın."),
    ("Görev planı", "Kestirilecek ayın ve geri sınanacak geçmiş ayların görev gereksinimini yazın. Süre 1–1440 dakika, adet 1–99 tam sayı olmalıdır. Örnek: 01.11.2026 | 06:30 | 90 | T1 | 3"),
    ("Filo durumu", "Her aracın filoda bulunduğu zaman aralığını yazın; bitiş boşsa araç hâlâ filodadır. Bir araç birden çok satırda olabilir ancak türü değişemez ve aralıkları örtüşemez. Örnek: 0012 | T1 | 01.01.2025 00:00 | (boş)"),
    ("Bakım takvimi", "Planlı bakımları geçmiş ve gelecek olarak yazın; satırsız bırakılabilir. Bakımı, ay başında planlandığı hâliyle yazın; sonradan çıkan işi Arıza sayfasına yazın. Örnek: 0012 | 05.11.2026 08:00 | 36,5 | Boya"),
    ("Arıza", "Plansız arızaları ve atölye giriş-dönüş anlarını yazın; giriş boşsa bekliyor, dönüş boşsa hâlâ açıktır. Sıra arıza <= giriş < dönüş olmalı ve aynı aracın kayıtları örtüşmemelidir. Örnek: 0012 | 01.10.2026 13:07 | 02.10.2026 09:00 | 03.10.2026 17:45 | Boya"),
    ("Atölye yeri", "Atölye yerlerini, aynı anda çalışılan iş adedini ve çalışma saatlerini yazın. Seçenek boş veya 1 bugünkü düzendir; 2–4 yalnız değişen yerleri yazar. Günler her gün, Pzt-Cum, Cmt-Pzt veya Pzt, Çar, Cmt olabilir. Örnek: 1 | Boya | 2 | 08:00 | 17:00 | Pzt-Cum"),
    ("Gerçekleşen görev", "Geçmiş günlerde istenen ve karşılanan görev adetlerini gün ve araç türü başına tek satırda yazın. İkisi de 0–999 tam sayı olmalı ve karşılanan istenenden büyük olmamalıdır. Örnek: 01.10.2026 | T1 | 3 | 2"),
)

_ILETI = {
    ("FORM-SAYFA", "plan"): "FORM-SAYFA · Görev planı sayfası eksik veya başlıkları değişmiş.",
    ("FORM-SAYFA", "filo"): "FORM-SAYFA · Filo durumu sayfası eksik veya başlıkları değişmiş.",
    ("FORM-SAYFA", "bakim"): "FORM-SAYFA · Bakım takvimi sayfası eksik veya başlıkları değişmiş.",
    ("FORM-SAYFA", "ariza"): "FORM-SAYFA · Arıza sayfası eksik veya başlıkları değişmiş.",
    ("FORM-SAYFA", "yer"): "FORM-SAYFA · Atölye yeri sayfası eksik veya başlıkları değişmiş.",
    ("FORM-SAYFA", "kayit"): "FORM-SAYFA · Gerçekleşen görev sayfası eksik veya başlıkları değişmiş.",
    ("FORM-CIFT", "plan"): "FORM-CIFT · Görev planı tanımına uyan birden çok sayfa var.",
    ("FORM-CIFT", "filo"): "FORM-CIFT · Filo durumu tanımına uyan birden çok sayfa var.",
    ("FORM-CIFT", "bakim"): "FORM-CIFT · Bakım takvimi tanımına uyan birden çok sayfa var.",
    ("FORM-CIFT", "ariza"): "FORM-CIFT · Arıza tanımına uyan birden çok sayfa var.",
    ("FORM-CIFT", "yer"): "FORM-CIFT · Atölye yeri tanımına uyan birden çok sayfa var.",
    ("FORM-CIFT", "kayit"): "FORM-CIFT · Gerçekleşen görev tanımına uyan birden çok sayfa var.",
    ("FORM-DEGER", "plan"): "FORM-DEGER · Görev planı sayfasında geçersiz hücre var.",
    ("FORM-DEGER", "filo"): "FORM-DEGER · Filo durumu sayfasında geçersiz hücre var.",
    ("FORM-DEGER", "bakim"): "FORM-DEGER · Bakım takvimi sayfasında geçersiz hücre var.",
    ("FORM-DEGER", "ariza"): "FORM-DEGER · Arıza sayfasında geçersiz hücre var.",
    ("FORM-DEGER", "yer"): "FORM-DEGER · Atölye yeri sayfasında geçersiz hücre var.",
    ("FORM-DEGER", "kayit"): "FORM-DEGER · Gerçekleşen görev sayfasında geçersiz hücre var.",
    ("FORM-SIRA", "filo"): "FORM-SIRA · Filo durumu sayfasında bitiş başlangıçtan sonra olmalı.",
    ("FORM-SIRA", "ariza"): "FORM-SIRA · Arıza sayfasında zaman sırası veya giriş-dönüş ilişkisi bozuk.",
    ("FORM-SIRA", "kayit"): "FORM-SIRA · Gerçekleşen görev sayfasında karşılanan istenenden büyük olamaz.",
    ("FORM-BAG", "plan"): "FORM-BAG · Görev planı sayfasında filoda olmayan araç türü var.",
    ("FORM-BAG", "bakim"): "FORM-BAG · Bakım takvimi sayfasında tanımsız araç veya yer var.",
    ("FORM-BAG", "ariza"): "FORM-BAG · Arıza sayfasında tanımsız araç veya yer var.",
    ("FORM-BAG", "yer"): "FORM-BAG · Atölye yeri sayfasında seçenek sırası kesintili veya birinci seçenekte olmayan yer var.",
    ("FORM-BAG", "kayit"): "FORM-BAG · Gerçekleşen görev sayfasında filoda olmayan araç türü var.",
    ("FORM-CAKISMA", "filo"): "FORM-CAKISMA · Filo durumu sayfasında örtüşen aralık veya türü değişen araç var.",
    ("FORM-CAKISMA", "bakim"): "FORM-CAKISMA · Bakım takvimi sayfasında aynı araç için örtüşen kayıt var.",
    ("FORM-CAKISMA", "ariza"): "FORM-CAKISMA · Arıza sayfasında aynı araç için örtüşen veya açık kayıttan sonra kayıt var.",
    ("FORM-CAKISMA", "yer"): "FORM-CAKISMA · Atölye yeri sayfasında aynı seçenek ve yer yinelenmiş.",
    ("FORM-CAKISMA", "kayit"): "FORM-CAKISMA · Gerçekleşen görev sayfasında aynı gün ve tür yinelenmiş.",
    ("FORM-BOYUT", "plan"): "FORM-BOYUT · Görev planı sayfasında araç türü sınırı aşıldı.",
    ("FORM-BOYUT", "filo"): "FORM-BOYUT · Filo durumu sayfasında araç veya tür sınırı aşıldı.",
    ("FORM-BOYUT", "bakim"): "FORM-BOYUT · Bakım takvimi sayfasında araç veya yer sınırı aşıldı.",
    ("FORM-BOYUT", "ariza"): "FORM-BOYUT · Arıza sayfasında araç veya yer sınırı aşıldı.",
    ("FORM-BOYUT", "yer"): "FORM-BOYUT · Atölye yeri sayfasında yer veya seçenek sınırı aşıldı.",
    ("FORM-BOYUT", "kayit"): "FORM-BOYUT · Gerçekleşen görev sayfasında araç türü sınırı aşıldı.",
}

_TARIH = re.compile(r"(?:(\d{2})\.(\d{2})\.(\d{4})|(\d{4})-(\d{2})-(\d{2}))")
_AN = re.compile(r"(?:(\d{2})\.(\d{2})\.(\d{4})|(\d{4})-(\d{2})-(\d{2}))(?:\s+(\d{2}):(\d{2})(?::(\d{2}))?)?")
_SAAT = re.compile(r"([01]?\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?")
_TAM = re.compile(r"[+-]?\d+")
_OND = re.compile(r"\d+(?:[.,]\d+)?")
_GUN = {"pzt": 0, "sal": 1, "çar": 2, "car": 2, "per": 3, "cum": 4, "cmt": 5, "paz": 6}
_ANAHTARLAR = {k for k, _, _ in _SAYFALAR}


def yaz():
    """Altı boş veri sayfası ve Açıklama sayfasından oluşan deterministik XLSX baytları üretir."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        def ekle(ad, metin):
            z.writestr(zipfile.ZipInfo(ad, (1980, 1, 1, 0, 0, 0)), _BAS + metin, zipfile.ZIP_DEFLATED)

        adlar = [ad for _, ad, _ in _SAYFALAR] + ["Açıklama"]
        ekle("[Content_Types].xml",
             f'<Types xmlns="{_P}content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             f'<Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="{_M}sheet.main+xml"/>'
             f'<Override PartName="/xl/styles.xml" ContentType="{_M}styles+xml"/>'
             + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="{_M}worksheet+xml"/>' for i in range(1, len(adlar) + 1)) + "</Types>")
        ekle("_rels/.rels", f'<Relationships xmlns="{_P}relationships"><Relationship Id="rId1" Type="{_R}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        ekle("xl/workbook.xml", f'<workbook {_NS} xmlns:r="{_R}"><sheets>'
             + "".join(f'<sheet name={quoteattr(a)} sheetId="{i}" r:id="rId{i}"/>' for i, a in enumerate(adlar, 1)) + "</sheets></workbook>")
        ekle("xl/_rels/workbook.xml.rels", f'<Relationships xmlns="{_P}relationships">'
             + "".join(f'<Relationship Id="rId{i}" Type="{_R}/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(adlar) + 1))
             + f'<Relationship Id="rId99" Type="{_R}/styles" Target="styles.xml"/></Relationships>')
        xf = lambda n, f=0: f'<xf numFmtId="{n}" fontId="{f}" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
        ekle("xl/styles.xml", f'<styleSheet {_NS}><numFmts count="3"><numFmt numFmtId="164" formatCode="dd\\.mm\\.yyyy\\ hh:mm"/>'
             '<numFmt numFmtId="165" formatCode="dd\\.mm\\.yyyy"/><numFmt numFmtId="166" formatCode="hh:mm"/></numFmts>'
             '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
             '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
             '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
             '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
             f'<cellXfs count="6">{xf(0)}{xf(164)}{xf(165)}{xf(166)}{xf(0, 1)}{xf(49)}</cellXfs>'
             '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')
        donuk = '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
        for i, (_, _, sutunlar) in enumerate(_SAYFALAR, 1):
            cols = "".join(f'<col min="{j}" max="{j}" width="{w}" style="{b}" customWidth="1"/>' for j, (_, _, b, w, _, _) in enumerate(sutunlar, 1))
            bas = "".join(f'<c r="{_HARF[j]}1" s="4" t="inlineStr"><is><t>{escape(ad)}</t></is></c>' for j, (ad, _, _, _, _, _) in enumerate(sutunlar))
            dv = []
            for j, (ad, _, _, _, aralik, ipucu) in enumerate(sutunlar):
                alan = f"{_HARF[j]}2:{_HARF[j]}50000"
                if aralik:
                    tur, alt, ust = aralik
                    dv.append(f'<dataValidation type="{tur}" operator="between" allowBlank="1" showInputMessage="1" showErrorMessage="1" promptTitle={quoteattr(ad)} prompt={quoteattr(ipucu)} sqref="{alan}"><formula1>{alt}</formula1><formula2>{ust}</formula2></dataValidation>')
                else:
                    dv.append(f'<dataValidation allowBlank="1" showInputMessage="1" promptTitle={quoteattr(ad)} prompt={quoteattr(ipucu)} sqref="{alan}"/>')
            ekle(f"xl/worksheets/sheet{i}.xml", f'<worksheet {_NS}>{donuk}<cols>{cols}</cols><sheetData><row r="1">{bas}</row></sheetData><dataValidations count="{len(dv)}">{"".join(dv)}</dataValidations></worksheet>')
        satirlar = []
        for r_no, (a, b) in enumerate(_ACIKLAMA, 1):
            s = 4 if r_no == 1 else 5
            h = f'<c r="A{r_no}" s="{s}" t="inlineStr"><is><t>{escape(a)}</t></is></c>'
            if b:
                h += f'<c r="B{r_no}" s="5" t="inlineStr"><is><t>{escape(b)}</t></is></c>'
            satirlar.append(f'<row r="{r_no}">{h}</row>')
        ekle(f"xl/worksheets/sheet{len(adlar)}.xml", f'<worksheet {_NS}>{donuk}<cols><col min="1" max="1" width="24" style="5" customWidth="1"/><col min="2" max="2" width="110" style="5" customWidth="1"/></cols><sheetData>{"".join(satirlar)}</sheetData></worksheet>')
    return buf.getvalue()


def _hata(kod, sayfa, s_no=None, satir=None, sutun=None):
    if s_no is None:
        for k in ("sayfa", "satir", "sutun"):
            tani._yer.pop(k, None)
    else:
        yer = {"sayfa": s_no}
        if satir is not None:
            yer["satir"] = satir
        if sutun is not None:
            yer["sutun"] = sutun
        tani.yer(**yer)
    raise ValueError(_ILETI[(kod, sayfa)])


def _ad(v, sayfa, s_no, satir, sutun, metinler):
    if (h := metinler.get((satir, sutun))) is not None:
        s = h  # Eşleşme harfi harfinedir: kırpılmış veya birleştirilmiş yazım kullanılmaz.
    elif type(v) in (int, float) and math.isfinite(v):
        s = str(int(v) if v == int(v) and "e" in str(v) else v)
    else:
        _hata("FORM-DEGER", sayfa, s_no, satir, sutun)
    if not label(s):
        _hata("FORM-DEGER", sayfa, s_no, satir, sutun)
    return s


def _tarih(v, sayfa, s_no, satir, sutun):
    if isinstance(v, datetime) and v.year < 2100:
        dt = (v + timedelta(seconds=30)).replace(second=0, microsecond=0)
        if not dt.hour and not dt.minute and 2000 <= dt.year <= 2099:
            return dt.date().toordinal()
    elif isinstance(v, str) and (m := _TARIH.fullmatch(v)):
        y, mo, d = (int(m[3]), int(m[2]), int(m[1])) if m[1] else (int(m[4]), int(m[5]), int(m[6]))
        if 2000 <= y <= 2099:
            try:
                return date(y, mo, d).toordinal()
            except ValueError:
                pass
    _hata("FORM-DEGER", sayfa, s_no, satir, sutun)


def _an(v, sayfa, s_no, satir, sutun, bos=False):
    if v is None:
        if bos:
            return None
        _hata("FORM-DEGER", sayfa, s_no, satir, sutun)
    if isinstance(v, datetime) and v.year < 2100:
        dt = (v + timedelta(seconds=30)).replace(second=0, microsecond=0)
        if 2000 <= dt.year <= 2099:
            return dt.date().toordinal() * 1440 + dt.hour * 60 + dt.minute
    elif isinstance(v, str) and (m := _AN.fullmatch(v)):
        y, mo, d = (int(m[3]), int(m[2]), int(m[1])) if m[1] else (int(m[4]), int(m[5]), int(m[6]))
        h, mi, s = (int(m[7]), int(m[8]), int(m[9] or 0)) if m[7] else (0, 0, 0)
        try:
            dt = (datetime(y, mo, d, h, mi, s) + timedelta(seconds=30)).replace(second=0, microsecond=0)
            if 2000 <= dt.year <= 2099:
                return dt.date().toordinal() * 1440 + dt.hour * 60 + dt.minute
        except (ValueError, OverflowError):
            pass
    _hata("FORM-DEGER", sayfa, s_no, satir, sutun)


class _Dakika(int):
    """Sayı saat hücresinden tek yuvarlamayla üretilen gün içi dakika (0–1440)."""


def _saat(v, sayfa, s_no, satir, sutun):  # 23:59:30 gibi saat 1440 verir, günü kullanan taşır.
    if type(v) is _Dakika:
        return int(v)
    if isinstance(v, time):
        return v.hour * 60 + v.minute + (v.second >= 30)
    if isinstance(v, str) and (m := _SAAT.fullmatch(v)):
        return int(m[1]) * 60 + int(m[2]) + (int(m[3] or 0) >= 30)
    _hata("FORM-DEGER", sayfa, s_no, satir, sutun)


def _tam_cevir(v):
    if type(v) is int:
        return v
    if type(v) is float and math.isfinite(v) and v == int(v):
        return int(v)
    if isinstance(v, str) and _TAM.fullmatch(v):
        return int(v)
    return None


def _tam(v, alt, ust, sayfa, s_no, satir, sutun):
    n = _tam_cevir(v)
    if n is None or not (alt <= n <= ust):
        _hata("FORM-DEGER", sayfa, s_no, satir, sutun)
    return n


def _secenek(v, sayfa, s_no, satir, sutun):
    if v is None:
        return 1
    n = _tam_cevir(v)
    if n is None or n < 1:
        _hata("FORM-DEGER", sayfa, s_no, satir, sutun)
    if n > 4:
        _hata("FORM-BOYUT", sayfa, s_no, satir, sutun)
    return n


def _sure_saat(v, sayfa, s_no, satir, sutun):
    if type(v) in (int, float) and math.isfinite(v):
        x = float(v)
    elif isinstance(v, str) and _OND.fullmatch(v):
        x = float(v.replace(",", "."))
    else:
        _hata("FORM-DEGER", sayfa, s_no, satir, sutun)
    if not (0.5 <= x <= 2000):
        _hata("FORM-DEGER", sayfa, s_no, satir, sutun)
    return round(60 * x)


def _gunler(v, sayfa, s_no, satir, sutun):
    if not isinstance(v, str):
        _hata("FORM-DEGER", sayfa, s_no, satir, sutun)
    s = " ".join(v.split())
    if re.fullmatch(r"her\s+g[uü]n", folded(s)):
        return frozenset(range(7))
    if any(c in s for c in "-–—"):
        if "," not in s and len(p := re.split(r"\s*[-–—]\s*", s)) == 2:
            a, b = _GUN.get(folded(p[0])), _GUN.get(folded(p[1]))
            if a is not None and b is not None:
                return frozenset(range(a, b + 1) if a <= b else (*range(a, 7), *range(b + 1)))
        _hata("FORM-DEGER", sayfa, s_no, satir, sutun)
    p = [x.strip() for x in s.split(",")]
    g = [_GUN.get(folded(x)) for x in p]
    if not p or any(x is None for x in g) or len(set(g)) != len(g):
        _hata("FORM-DEGER", sayfa, s_no, satir, sutun)
    return frozenset(g)


def _ortusme(gruplar, sayfa, s_no):
    for kayitlar in gruplar.values():
        kayitlar.sort()
        for i in range(1, len(kayitlar)):
            if kayitlar[i][0] < kayitlar[i - 1][1]:
                _hata("FORM-CAKISMA", sayfa, s_no, kayitlar[i][2])


def _ham_hucreler(ham, no):
    """Kitabın no'ncu sayfasındaki hata hücrelerini, ham metinleri ve sayı hücrelerini verir."""
    yazi = lambda n: "".join(t.text or "" for x in n if x.tag.rsplit("}", 1)[-1] != "rPh" for t in x.iter() if t.tag.rsplit("}", 1)[-1] == "t")  # rPh telaffuz yazısıdır.
    adres = re.compile(r"([A-Z]{1,3})(\d+)")
    hatalar, metinler, sayilar = [], {}, {}
    with zipfile.ZipFile(io.BytesIO(ham)) as z:
        adlar = set(z.namelist())
        kitap = tablo.parca(z, "xl/workbook.xml")
        hedef = {n.get("Id"): n.get("Target", "").removeprefix("/xl/") for n in tablo.parca(z, "xl/_rels/workbook.xml.rels").iter() if n.get("Id")}
        s = kitap.findall(".//{*}sheets/{*}sheet")[no - 1]
        yol = hedef.get(next((v for k, v in s.attrib.items() if k.endswith("}id")), None), "")
        kok = tablo.parca(z, "xl/" + yol)
        ortak = None
        for row in kok.iterfind(".//{*}sheetData/{*}row"):
            for c in row.findall("{*}c"):
                tur = c.get("t")
                if tur not in (None, "n", "e", "s", "inlineStr", "str"):
                    continue
                v = c.findtext("{*}v") if tur in (None, "n", "s", "str") else None
                if tur in (None, "n") and not v:
                    continue
                m = adres.fullmatch(c.get("r", ""))
                if not m:
                    continue
                j = 0
                for harf in m[1]:
                    j = j * 26 + ord(harf) - 64
                yer = (int(m[2]), j)
                if tur == "e":
                    hatalar.append(yer)
                elif tur == "s":
                    if ortak is None:
                        ortak = [yazi(si) for si in tablo.parca(z, "xl/sharedStrings.xml")] if "xl/sharedStrings.xml" in adlar else []
                    if v is not None and v.isdigit() and int(v) < len(ortak):
                        metinler[yer] = ortak[int(v)]
                elif tur == "inlineStr":
                    metinler[yer] = yazi(c.find("{*}is")) if c.find("{*}is") is not None else ""
                elif tur == "str":
                    metinler[yer] = v or ""
                else:
                    sayilar[yer] = float(v)
    return hatalar, metinler, sayilar


def _duzelt(satirlar, metinler, sayilar):
    """Sayfa satırlarında rPh yazısını ayıklar ve sayı tarih/saatlerinin çift yuvarlamasını giderir."""
    for r_no, r in satirlar:
        for j, v in enumerate(r):
            yer = (r_no, j + 1)
            if (h := metinler.get(yer)) is not None:
                r[j] = tablo.hucre(h, satir=r_no, sutun=j + 1)
            elif (x := sayilar.get(yer)) is not None:
                if isinstance(v, datetime):
                    s = x * 86400
                    r[j] = v + timedelta(seconds=round(s, 5) - round(s))
                elif isinstance(v, time):
                    r[j] = _Dakika(int((round(x * 86400, 5) + 30) // 60))


def oku(ham, gereken):
    """XLSX baytlarından istenen form-6 sayfalarını okur ve denetler. Döner: (veri, bilgi)."""
    check(isinstance(ham, (bytes, bytearray)) and 0 < len(ham) <= MAX_BYTES, "BOYUT · Dosya boş veya 8 MiB'den büyük.")
    istenen = set(gereken)
    check(istenen <= _ANAHTARLAR, "ŞEMA · Geçersiz sayfa anahtarı.")
    bulunan, fazla_sayfa, fazla_sutun = {}, 0, 0
    for no, satirlar, neden, _ in tablo.xlsx_oku(ham):
        if neden is not None or not satirlar:
            fazla_sayfa += 1
            continue
        hatalar, metinler, sayilar = _ham_hucreler(ham, no)
        _duzelt(satirlar, metinler, sayilar)
        baslik = satirlar[0][1]
        esle = {}
        for j, h in enumerate(baslik):
            if h is not None:
                esle.setdefault(tablo.sade(tablo.baslik_yaz(h)), j)
        anahtar = next((k for k, _, sut in _SAYFALAR if all(s in esle for _, s, *_ in sut)), None)
        if anahtar is None:
            fazla_sayfa += 1
            continue
        if anahtar not in istenen:
            continue
        if anahtar in bulunan:
            _hata("FORM-CIFT", anahtar, no)
        sut_map = {s: esle[s] for _, s, *_ in next(sut for k, _, sut in _SAYFALAR if k == anahtar)}
        for satir, sutun in hatalar:
            if sutun - 1 in sut_map.values():
                _hata("FORM-DEGER", anahtar, no, satir, sutun)
        okunan, adlar = {r for r, _ in satirlar}, {sut_map[s] + 1 for s in ("arac", "tur", "arac turu", "yer") if s in sut_map}
        for (satir, sutun), h in metinler.items():
            if satir not in okunan and sutun in adlar and label(h):  # Yalnız "NAN" gibi bir ad taşıyan satır boş sayılıp düşmesin.
                _hata("FORM-DEGER", anahtar, no, satir, sutun)
        bulunan[anahtar] = (no, sut_map, baslik, satirlar[1:], metinler)
    for k, _, _ in _SAYFALAR:
        if k in istenen and k not in bulunan:
            _hata("FORM-SAYFA", k)

    veri = {k: [] for k, _, _ in _SAYFALAR}
    meta = {k: [] for k, _, _ in _SAYFALAR}
    for k, _, _ in _SAYFALAR:
        if k not in bulunan:
            continue
        s_no, m, baslik, govde, metinler = bulunan[k]
        bilinen = set(m.values())
        fazla = {j for j, h in enumerate(baslik) if h is not None and j not in bilinen}
        al = lambda r, ad: r[m[ad]] if m[ad] < len(r) else None
        if k == "plan":
            turler = set()
            for r_no, r in govde:
                fazla.update(j for j, h in enumerate(r) if h is not None and j not in bilinen)
                gun = _tarih(al(r, "tarih"), k, s_no, r_no, m["tarih"] + 1)
                sa = _saat(al(r, "saat"), k, s_no, r_no, m["saat"] + 1)
                sure = _tam(al(r, "sure dk"), 1, 1440, k, s_no, r_no, m["sure dk"] + 1)
                tur = _ad(al(r, "arac turu"), k, s_no, r_no, m["arac turu"] + 1, metinler)
                adet = _tam(al(r, "adet"), 1, 99, k, s_no, r_no, m["adet"] + 1)
                turler.add(tur)
                if "filo" not in istenen and len(turler) > 20:
                    _hata("FORM-BOYUT", k, s_no, r_no, m["arac turu"] + 1)
                veri[k].append({"an": gun * 1440 + sa, "sure": sure, "tur": tur, "adet": adet})
                meta[k].append(r_no)
        elif k == "filo":
            arac_tur, turler, aralik = {}, set(), {}
            for r_no, r in govde:
                fazla.update(j for j, h in enumerate(r) if h is not None and j not in bilinen)
                arac = _ad(al(r, "arac"), k, s_no, r_no, m["arac"] + 1, metinler)
                tur = _ad(al(r, "tur"), k, s_no, r_no, m["tur"] + 1, metinler)
                bas = _an(al(r, "baslangic"), k, s_no, r_no, m["baslangic"] + 1)
                son = _an(al(r, "bitis"), k, s_no, r_no, m["bitis"] + 1, bos=True)
                if son is not None and son <= bas:
                    _hata("FORM-SIRA", k, s_no, r_no, m["bitis"] + 1)
                if arac in arac_tur and arac_tur[arac] != tur:
                    _hata("FORM-CAKISMA", k, s_no, r_no, m["tur"] + 1)
                arac_tur[arac] = tur
                turler.add(tur)
                if len(arac_tur) > 500:
                    _hata("FORM-BOYUT", k, s_no, r_no, m["arac"] + 1)
                if len(turler) > 20:
                    _hata("FORM-BOYUT", k, s_no, r_no, m["tur"] + 1)
                aralik.setdefault(arac, []).append((bas, _INF if son is None else son, r_no))
                veri[k].append({"arac": arac, "tur": tur, "bas": bas, "son": son})
            _ortusme(aralik, k, s_no)
        elif k == "bakim":
            araclar, yerler, aralik = set(), set(), {}
            for r_no, r in govde:
                fazla.update(j for j, h in enumerate(r) if h is not None and j not in bilinen)
                arac = _ad(al(r, "arac"), k, s_no, r_no, m["arac"] + 1, metinler)
                giris = _an(al(r, "giris"), k, s_no, r_no, m["giris"] + 1)
                sure = _sure_saat(al(r, "sure saat"), k, s_no, r_no, m["sure saat"] + 1)
                yer = _ad(al(r, "yer"), k, s_no, r_no, m["yer"] + 1, metinler)
                araclar.add(arac)
                yerler.add(yer)
                if "filo" not in istenen and len(araclar) > 500:
                    _hata("FORM-BOYUT", k, s_no, r_no, m["arac"] + 1)
                if "yer" not in istenen and len(yerler) > 10:
                    _hata("FORM-BOYUT", k, s_no, r_no, m["yer"] + 1)
                aralik.setdefault(arac, []).append((giris, giris + sure, r_no))
                veri[k].append({"arac": arac, "giris": giris, "sure": sure, "yer": yer})
                meta[k].append(r_no)
            _ortusme(aralik, k, s_no)
        elif k == "ariza":
            araclar, yerler, aralik = set(), set(), {}
            for r_no, r in govde:
                fazla.update(j for j, h in enumerate(r) if h is not None and j not in bilinen)
                arac = _ad(al(r, "arac"), k, s_no, r_no, m["arac"] + 1, metinler)
                ariza = _an(al(r, "ariza ani"), k, s_no, r_no, m["ariza ani"] + 1)
                giris = _an(al(r, "giris"), k, s_no, r_no, m["giris"] + 1, bos=True)
                donus = _an(al(r, "donus"), k, s_no, r_no, m["donus"] + 1, bos=True)
                yer = _ad(al(r, "yer"), k, s_no, r_no, m["yer"] + 1, metinler)
                if donus is not None and giris is None:
                    _hata("FORM-SIRA", k, s_no, r_no, m["giris"] + 1)
                if giris is not None and giris < ariza:
                    _hata("FORM-SIRA", k, s_no, r_no, m["giris"] + 1)
                if donus is not None and donus <= giris:
                    _hata("FORM-SIRA", k, s_no, r_no, m["donus"] + 1)
                araclar.add(arac)
                yerler.add(yer)
                if "filo" not in istenen and len(araclar) > 500:
                    _hata("FORM-BOYUT", k, s_no, r_no, m["arac"] + 1)
                if "yer" not in istenen and len(yerler) > 10:
                    _hata("FORM-BOYUT", k, s_no, r_no, m["yer"] + 1)
                aralik.setdefault(arac, []).append((ariza, _INF if donus is None else donus, r_no))
                veri[k].append({"arac": arac, "ariza": ariza, "giris": giris, "donus": donus, "yer": yer})
                meta[k].append(r_no)
            _ortusme(aralik, k, s_no)
        elif k == "yer":
            gorulen, yerler = set(), set()
            for r_no, r in govde:
                fazla.update(j for j, h in enumerate(r) if h is not None and j not in bilinen)
                sec = _secenek(al(r, "secenek"), k, s_no, r_no, m["secenek"] + 1)
                yer = _ad(al(r, "yer"), k, s_no, r_no, m["yer"] + 1, metinler)
                adet = _tam(al(r, "adet"), 1, 99, k, s_no, r_no, m["adet"] + 1)
                ac = _saat(al(r, "acilis"), k, s_no, r_no, m["acilis"] + 1) % 1440
                kapa = _saat(al(r, "kapanis"), k, s_no, r_no, m["kapanis"] + 1) % 1440
                gunler = _gunler(al(r, "gunler"), k, s_no, r_no, m["gunler"] + 1)
                if (sec, yer) in gorulen:
                    _hata("FORM-CAKISMA", k, s_no, r_no, m["yer"] + 1)
                gorulen.add((sec, yer))
                yerler.add(yer)
                if len(yerler) > 10:
                    _hata("FORM-BOYUT", k, s_no, r_no, m["yer"] + 1)
                veri[k].append({"secenek": sec, "yer": yer, "adet": adet, "ac": ac, "kapa": kapa, "gunler": gunler})
                meta[k].append(r_no)
            if veri[k]:
                secenekler = {x["secenek"] for x in veri[k]}
                if 1 not in secenekler or secenekler != set(range(1, max(secenekler) + 1)):
                    r_no = next(r_no for x, r_no in zip(veri[k], meta[k]) if x["secenek"] > 1 and x["secenek"] - 1 not in secenekler)
                    _hata("FORM-BAG", k, s_no, r_no, m["secenek"] + 1)
                birinci = {x["yer"] for x in veri[k] if x["secenek"] == 1}
                for x, r_no in zip(veri[k], meta[k]):
                    if x["yer"] not in birinci:
                        _hata("FORM-BAG", k, s_no, r_no, m["yer"] + 1)
        elif k == "kayit":
            gorulen, turler = set(), set()
            for r_no, r in govde:
                fazla.update(j for j, h in enumerate(r) if h is not None and j not in bilinen)
                gun = _tarih(al(r, "tarih"), k, s_no, r_no, m["tarih"] + 1)
                tur = _ad(al(r, "arac turu"), k, s_no, r_no, m["arac turu"] + 1, metinler)
                ist = _tam(al(r, "istenen"), 0, 999, k, s_no, r_no, m["istenen"] + 1)
                kar = _tam(al(r, "karsilanan"), 0, 999, k, s_no, r_no, m["karsilanan"] + 1)
                if kar > ist:
                    _hata("FORM-SIRA", k, s_no, r_no, m["karsilanan"] + 1)
                if (gun, tur) in gorulen:
                    _hata("FORM-CAKISMA", k, s_no, r_no)
                gorulen.add((gun, tur))
                turler.add(tur)
                if "filo" not in istenen and len(turler) > 20:
                    _hata("FORM-BOYUT", k, s_no, r_no, m["arac turu"] + 1)
                veri[k].append({"gun": gun, "tur": tur, "istenen": ist, "karsilanan": kar})
                meta[k].append(r_no)
        fazla_sutun += len(fazla)

    if "filo" in bulunan:
        filo_arac = {x["arac"] for x in veri["filo"]}
        filo_tur = {x["tur"] for x in veri["filo"]}
        for k, alan, sut in (("plan", "tur", "arac turu"), ("kayit", "tur", "arac turu"), ("bakim", "arac", "arac"), ("ariza", "arac", "arac")):
            if k in bulunan:
                s_no, m, *_ = bulunan[k]
                havuz = filo_tur if alan == "tur" else filo_arac
                for x, r_no in zip(veri[k], meta[k]):
                    if x[alan] not in havuz:
                        _hata("FORM-BAG", k, s_no, r_no, m[sut] + 1)
    if "yer" in bulunan:
        yerler = {x["yer"] for x in veri["yer"]}
        for k in ("bakim", "ariza"):
            if k in bulunan:
                s_no, m, *_ = bulunan[k]
                for x, r_no in zip(veri[k], meta[k]):
                    if x["yer"] not in yerler:
                        _hata("FORM-BAG", k, s_no, r_no, m["yer"] + 1)
    return veri, {"fazla_sutun": fazla_sutun, "fazla_sayfa": fazla_sayfa}

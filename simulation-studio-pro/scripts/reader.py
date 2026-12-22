"""Local, non-executing inputs. All engine times are integer minutes from origin."""
import csv
import hashlib
import io
import json
import re
import zipfile
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree as ET

MAX_BYTES = 8 * 1024 * 1024
COLUMNS = "tür kimlik zaman son süre uygun geçiş bilgi".split()
ALIASES = dict(zip("type id time latest duration eligible transfer known".split(), COLUMNS))


def check(ok, message):
    if not ok:
        raise ValueError(message)


def folded(s):
    return s.replace("İ", "i").replace("I", "ı").lower().strip()


# Durations have no thousands convention. A separated group of digits
# must never be matched as a second, independent time. Currency has its own grammar.
AMBIGUOUS_GROUP = re.compile(r"\d[.,]\d{3}(?!\d)|\d(?:[\s'‘’ʼ‛]+|[.,]\s+|\s+[.,])\d")


def minutes(s):
    if type(s) is int:
        return s
    check(isinstance(s, str), "SÜRE · Tam dakika veya 1,5 saat bekleniyor.")
    v = folded(s)
    check(not AMBIGUOUS_GROUP.search(v), "SÜRE · Süreyi binlik ayırıcı olmadan yazın.")
    if re.fullmatch(r"(?:[01]?\d|2[0-3]):[0-5]\d", v):
        h, m = v.split(":")
        return int(h)*60+int(m)
    match = re.fullmatch(r"(\d{1,8}(?:[.,]\d{1,4})?)\s*(sa|saat|dk|dakika)?", v)
    check(match, "BİRİM · Dakika, saat veya SS:DD bekleniyor.")
    n = Decimal(match[1].replace(",", ".")) * (60 if match[2] in ("sa", "saat") else 1)
    check(n == int(n), "BİRİM · Dakika altı hassasiyet desteklenmiyor.")
    return int(n)


def parse_money(s, year):
    check(type(year) is int and 1900 <= year <= 9999, "FİYAT · Yıl gerekli.")
    m = re.fullmatch(r"(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d\d?))?\s*(TL|TRY)", str(s))
    check(m, "FİYAT · Örnek 1.234,50 TL")
    return {"kurus": int(m[1].replace(".", ""))*100 + int((m[2] or "").ljust(2, "0")),
            "currency": "TRY", "year": year}


def unique(items):
    d = dict(items)
    check(len(d) == len(items), "ŞEMA · Yinelenen alan.")
    return d


def xml(data):
    # XLSX subset uses UTF-8 only. Block entity declarations even in unused XML.
    text = data.decode("utf-8-sig")
    check("\x00" not in text and not re.search(r"<!\s*(?:DOCTYPE|ENTITY)", text, re.I),
          "XLSX · DTD desteklenmiyor.")
    return ET.fromstring(text)


def workbook(raw):
    """One worksheet; read cell values without formula evaluation or path extraction."""
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = z.namelist()
        check(len(names) <= 120 and len(names) == len(set(names)) and
              sum(e.file_size for e in z.infolist()) <= 24*1024*1024 and
              all(e.file_size < 400 * max(1, e.compress_size) for e in z.infolist()),
              "XLSX · Arşiv sınırı aşıldı.")
        for name in names:
            check(not re.search(r"vba|macro|activex|externallinks|embeddings|connections|\.bin$|\.\.|\\", name, re.I),
                  "XLSX · Etkin içerik veya bağlantı reddedildi.")
            if name.endswith(".rels") or name == "[Content_Types].xml":
                root = xml(z.read(name))
                for n in root.iter():
                    check(n.get("TargetMode", "").lower() != "external" and
                          "macro" not in n.get("ContentType", "").lower(), "XLSX · Dış bağlantı veya makro.")
        check("xl/workbook.xml" in names and "xl/worksheets/sheet1.xml" in names and
              len([n for n in names if n.startswith("xl/worksheets/") and n.endswith(".xml")]) == 1,
              "XLSX · Tek çalışma sayfası kullanın.")
        sheets = xml(z.read("xl/workbook.xml")).findall(".//{*}sheet")
        check(len(sheets) == 1 and sheets[0].get("state", "visible") == "visible",
              "XLSX · Tek görünür sayfa gerekli.")
        def string(cell):
            return "".join(t.text or "" for t in cell.iterfind(".//{*}t"))
        strings = [string(si) for si in xml(z.read("xl/sharedStrings.xml"))] if "xl/sharedStrings.xml" in names else []
        sheet = xml(z.read("xl/worksheets/sheet1.xml"))
        check(sheet.find(".//{*}f") is None and sheet.find(".//{*}mergeCell") is None,
              "XLSX · Formül veya birleştirilmiş hücre.")
        last = 0
        for row in sheet.iterfind(".//{*}row"):
            index = int(row.get("r", "0"))
            check(index > last and row.get("hidden", "0") not in ("1", "true"), "XLSX · Satır sırası/görünürlüğü.")
            last = index
            cells = {}
            for cell in row.findall("{*}c"):
                address = cell.get("r", "")
                check(re.fullmatch("[A-Z]" + str(index), address), "XLSX · Hücre adresi veya sütun sınırı.")
                col = ord(address[0])-65
                check(col not in cells, "XLSX · Yinelenen hücre.")
                value = cell.findtext("{*}v", "")
                typ = cell.get("t", "n")
                check(typ in ("inlineStr", "s", "str", "n"), "XLSX · Metin ve tam dakika kullanın.")
                if typ == "s":
                    check(value.isdigit() and int(value) < len(strings), "XLSX · Metin dizini geçersiz.")
                    value = strings[int(value)]
                cells[col] = string(cell) if typ == "inlineStr" else value
            if cells:
                yield index, [cells.get(i, "") for i in range(max(cells)+1)]


def table(rows, origin, cutoff, kind):
    rows = iter(rows)
    _, header = next(rows, (0, []))
    # Türkçe İ ve İngilizce I başlıkta aynı harftir. Kimlik değerlerine dokunma.
    names = [x.strip().replace("İ", "i").lower() for x in header]
    header = [ALIASES.get(name, name) for name in names]
    check(len(set(header)) == len(header), "BAŞLIK · Yinelenen veya eş anlamlı sütun.")
    check(sorted(header) == sorted(COLUMNS), "BAŞLIK · " + " | ".join(COLUMNS))
    resources, tasks = [], []
    for i, values in rows:
        if not any(values):
            continue
        check(len(values) <= len(header) and len(tasks)+len(resources) < 10200, "TABLO · Satır/sütun sınırı.")
        r = dict(zip(header, [s.strip() for s in values]+[""]*len(header)))
        for col, value in r.items():
            if not value.startswith(("=", "+", "-", "@")):
                continue
            # Negatif sayı da reddedilir. Yalnız tanı sınıfını doğru göster.
            if col in ("zaman", "son", "süre", "geçiş", "bilgi") and re.fullmatch(
                    r"-\d+(?:[.,]\d+)?\s*(?:sa|saat|dk|dakika)?", folded(value)):
                source = folded(r["tür"]) in ("kaynak", "resource")
                category = "ARALIK" if source else "ZAMAN"
                if col == "bilgi":
                    category = "BİLGİ"
                raise ValueError(f"{category} · {i}. satırda {col} negatif olamaz.")
            raise ValueError(f"TABLO · {i}. satırda formül kabul edilmez.")
        item = dict(id=r["kimlik"], known=minutes(r["bilgi"]), row=i)
        if folded(r["tür"]) in ("kaynak", "resource"):
            check(not (r["süre"] or r["uygun"]), "TABLO · Kaynak sütunları hatalı.")
            resources.append(dict(item, ready=r["zaman"] or None, latest=r["son"] or None, transfer=r["geçiş"]))
        elif folded(r["tür"]) in ("görev", "task"):
            check(not (r["son"] or r["geçiş"]), "TABLO · Görev sütunları hatalı.")
            tasks.append(dict(item, at=r["zaman"], duration=r["süre"], eligible=[x.strip() for x in r["uygun"].split("|")]))
        else:
            raise ValueError(f"TABLO · {i}. satırda tür bilinmiyor.")
    return dict(schema=1, title="Görev ve kaynak planı", kind=kind, origin=origin,
                cutoff=cutoff, resources=resources, tasks=tasks, reserve=None)

def read(path, *, origin=None, cutoff=None, kind="general", missing=None, allow=False):
    path = Path(path)
    check(allow, "İZİN · Yerel veri kullanımı için açık izin gerekli.")
    check(path.is_file() and path.stat().st_size <= MAX_BYTES, "BOYUT · Yerel dosya ve en çok 8 MiB gerekli.")
    raw = path.read_bytes()
    ext = path.suffix.lower()
    if ext == ".json":
        data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique,
                          parse_constant=lambda _: check(False, "ŞEMA · Geçersiz sayı."))
    elif ext in (".xlsx", ".csv"):
        check(origin is not None and cutoff is not None, "TABLO · --baslangic ve --kesim gerekli.")
        if ext == ".xlsx":
            rows = workbook(raw)
        else:
            stream = io.StringIO(raw.decode("utf-8-sig"), newline="")
            delim = ";" if ";" in stream.readline() else ","
            stream.seek(0)
            parser = csv.reader(stream, delimiter=delim, strict=True)
            rows = ((parser.line_num, cells) for cells in parser)
        data = table(rows, origin, minutes(cutoff), kind)
    else:
        raise ValueError("BİÇİM · CSV, JSON veya XLSX bekleniyor.")
    check(isinstance(data, dict) and type(data.get("schema")) is int and data.get("schema") == 1, "ŞEMA · Sürüm 1 gerekli.")
    allowed = {"schema","title","origin","cutoff","kind","resources","tasks","reserve","source"}
    check(data.keys() <= allowed, "ŞEMA · Tanımsız üst alan.")
    check(data.get("kind") in ("rail", "depot", "general"), "ŞEMA · Geçersiz alan.")
    check(isinstance(data.get("title"), str) and 0 < len(data["title"]) <= 120, "ŞEMA · Başlık gerekli.")
    check(isinstance(data.get("origin"), str) and re.fullmatch(r"\d{4}-\d\d-\d\dT00:00(?::00)?(?:Z|[+-]\d\d:[0-5]\d)",data["origin"]),
          "ZAMAN · Saat dilimli gece yarısı bekleniyor.")
    start = datetime.fromisoformat(data["origin"])
    check(start.tzinfo and 1900 <= start.year <= 9900, "ZAMAN · Başlangıç aralık dışı.")
    check(type(data.get("cutoff")) is int and 0 <= data["cutoff"] <= 10**7, "KESİM · Negatif olmayan tam dakika gerekli.")
    warnings = []
    for group, limit in [("resources",200),("tasks",10000)]:
        arr = data.get(group)
        check(isinstance(arr, list) and 0 < len(arr) <= limit, f"BOYUT · {group} 1–{limit} aralığında olmalı.")
        seen = set()
        for i, r in enumerate(arr, 1):
            check(isinstance(r,dict), "ŞEMA · Satır nesnesi gerekli.")
            ident = r.get("id")
            check(isinstance(ident,str) and re.fullmatch(r"[\w][\w. /()-]{0,47}", ident) and ident==ident.strip()
                  and ident not in ("__proto__", "prototype", "constructor"), "KİMLİK · Geçersiz karakter veya uzunluk.")
            check(ident not in seen, "KİMLİK · Aynı kimlik birden fazla satırda.")
            seen.add(ident)
            if ext==".json":
                r["row"] = i
            check(type(r.get("known")) is int and 0 <= r["known"] <= data["cutoff"],
                  "BİLGİ · Karar kesiminden sonra öğrenilmiş veya tarihsiz satır. Önce tarihli kesit oluşturun.")
            fields = {"id","known","row"}
            if group == "resources":
                check(r.keys() <= fields | {"ready","latest","transfer"}, "ŞEMA · Tanımsız kaynak alanı.")
                if r.get("ready") is None:
                    check(r.get("latest") is None, "ARALIK · Tek taraflı aralık.")
                    if not missing:
                        raise ValueError(f"EKSİK · {ident} hazır saati bilinmiyor. Temsili deneme için --aralik {data['cutoff']} {data['cutoff']+60} seçip değiştirebilirsiniz. Bu değer ölçüm değildir.")
                    r["ready"],r["latest"] = missing
                    r["inferred"] = True
                    warnings.append(f"{ident} hazır olma saati eksik. Aralık kullanıcı varsayımı.")
                r["ready"] = minutes(r["ready"])
                r["latest"] = r["ready"] if r.get("latest") is None else minutes(r["latest"])
                r["transfer"] = minutes(r.get("transfer"))
                check(0 <= r["ready"] <= r["latest"] <= 10**7 and 0 <= r["transfer"] <= 10**6,
                      "ARALIK · Geçersiz kaynak aralığı.")
            else:
                check(r.keys() <= fields | {"duration","at","eligible"}, "ŞEMA · Tanımsız görev alanı.")
                r["at"],r["duration"] = minutes(r.get("at")),minutes(r.get("duration"))
                check(data["cutoff"] <= r["at"] <= 10**7 and 0 < r["duration"] <= 10**6, "ZAMAN · Görev zamanı veya süresi geçersiz.")
                ids=r.get("eligible")
                check(isinstance(ids,list) and 0<len(ids)<=200 and all(type(x) is str and x in resources for x in ids)
                      and len(ids)==len(set(ids)), "UYGUNLUK · İzinli kaynakları tek tek doğrulayın.")
        if group=="resources":
            resources=seen
    data.setdefault("reserve", None)
    data["source"] = "kullanıcı"
    return data, hashlib.sha256(raw).hexdigest(), warnings


def profile(model, goal):
    """Bounded Turkish intent recognition. No code or flags are read from cells."""
    txt=folded(goal)
    negative=bool(re.search(r"\b(?:ekleme|eklemeyin|artırma|arttırma|yapma|değiştirme|olmadan)\b",txt))
    task_times = [r["at"] for r in model["tasks"]]
    uncertain = sum(r["latest"] > r["ready"] for r in model["resources"])
    exclusive = sum(len(t["eligible"]) == 1 for t in model["tasks"])
    if model.get("reserve"):
        choices = ["Önceden tek veya çift rezervasyon", "Kararı tersine çeviren ücret ve ortak gecikme"]
    else:
        choices = []
        days = len({at // 1440 for at in task_times})
        if days > 1:
            choices.append(f"Görev bulunan {days} günde gün bazında açık taraması")
            choices.append("Ertesi güne devreden iş ve geçiş sürelerinin etkisi")
        if len(set(task_times)) < len(task_times):
            choices.append("Eş zamanlı görevlerde uygun ikame")
        if exclusive:
            choices.append("Tek kaynağa bağımlı görevlerde hazır olma eşiği")
        if uncertain:
            choices.append("En erken ve en geç hazır olma uçları")
        choices += ["Aynı kaynak sayısıyla daha erken hazırlık", "Geçiş süresi duyarlılığı"]
    intent = "koşullu"
    if any(word in txt for word in ["aksama","yığıl","gecik","ikame","görev","hazır","yetiş","rezerv","karşılaştır","rampa","kıyas"]):
        intent="görev karşılaştırması"
    if re.search(r"yatırım|optimum|en ucuz|kesin tahmin|arıza olasılığı|sefer emri|neden oldu|nedensel",txt):
        intent="uzmanlık gerekli"
    return dict(intent=intent, no_add=negative, opportunities=choices, uncertain=uncertain,
                tasks=len(task_times), resources=len(model["resources"]), exclusive=exclusive)

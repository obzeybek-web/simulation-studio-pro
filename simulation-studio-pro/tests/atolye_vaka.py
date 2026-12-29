"""Atölye ayı testleri için ortak uydurma veri ve XLSX form yazıcı."""
from datetime import date
import io
import re
from xml.sax.saxutils import escape
import zipfile

import atolye_form

GUN = 1440
EXCEL0 = date(1899, 12, 30).toordinal()
HARF = "ABCDEFGH"
G_AD = ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")
TUM = ("plan", "filo", "bakim", "ariza", "yer", "kayit")


def gun(y, a, g):
    return date(y, a, g).toordinal()


def an(y, a, g, s=0, d=0):
    return gun(y, a, g) * GUN + s * 60 + d


def veri_uret(kucuk=False, mayis_kayit=False):
    arac = [(f"ARK00{i}", "TUR_ANA") for i in range(1, 7)] + ([("ARK091", "TUR_KUCUK"), ("ARK092", "TUR_KUCUK")] if kucuk else [])
    filo = [{"arac": a, "tur": t, "bas": an(2025, 1, 1), "son": None} for a, t in arac]
    yer = [
        {"secenek": 1, "yer": "YER_ANA", "adet": 2, "ac": 480, "kapa": 1020, "gunler": frozenset(range(5))},
        {"secenek": 1, "yer": "YER_YAN", "adet": 1, "ac": 480, "kapa": 1200, "gunler": frozenset(range(7))},
        {"secenek": 2, "yer": "YER_ANA", "adet": 3, "ac": 480, "kapa": 1020, "gunler": frozenset(range(5))},
    ]
    bakim = [
        {"arac": "ARK001", "giris": an(2025, 10, 10, 8), "sure": 720, "yer": "YER_ANA"},
        {"arac": "ARK002", "giris": an(2026, 2, 10, 8), "sure": 720, "yer": "YER_ANA"},
        {"arac": "ARK003", "giris": an(2026, 5, 5, 8), "sure": 720, "yer": "YER_ANA"},
    ]
    ariza = [
        {"arac": f"ARK00{i % 6 + 1}", "ariza": an(2025, 8, 10, 9) + i * 11 * GUN, "giris": an(2025, 8, 10, 10) + i * 11 * GUN,
         "donus": an(2025, 8, 10, 10) + i * 11 * GUN + (12 + (i % 4) * 4) * 60, "yer": "YER_ANA" if i % 3 else "YER_YAN"}
        for i in range(12)
    ] + [{"arac": "ARK001", "ariza": an(2026, 4, 27, 10), "giris": an(2026, 4, 27, 12), "donus": None, "yer": "YER_ANA"}]
    plan = [{"an": g * GUN + 480, "sure": 240, "tur": "TUR_ANA", "adet": 5} for g in range(gun(2026, 1, 1), gun(2026, 5, 31) + 1)]
    if kucuk:
        plan += [{"an": g * GUN + 480, "sure": 180, "tur": "TUR_KUCUK", "adet": 2} for g in range(gun(2026, 5, 1), gun(2026, 5, 15) + 1)]
    k_son = gun(2026, 5, 31) if mayis_kayit else gun(2026, 4, 30)
    kayit = [{"gun": g, "tur": "TUR_ANA", "istenen": 5, "karsilanan": 4 if g % 5 == 0 else 5} for g in range(gun(2025, 11, 15), k_son + 1)]
    return {"plan": plan, "filo": filo, "bakim": bakim, "ariza": ariza, "yer": yer, "kayit": kayit}


def _ser(x):
    return str(x) if isinstance(x, int) else (f"{x:.10f}".rstrip("0").rstrip(".") or "0")


def _hucre(ref, v, b):
    if v is None:
        return ""
    if isinstance(v, tuple) and v[0] == "ham":
        return f'<c r="{ref}" s="{v[2]}"><v>{_ser(v[1])}</v></c>'
    if b == 5 or isinstance(v, str):
        return f'<c r="{ref}" s="{b}" t="inlineStr"><is><t>{escape(str(v))}</t></is></c>'
    val = ((v - EXCEL0 * GUN) // GUN if (v - EXCEL0 * GUN) % GUN == 0 else (v - EXCEL0 * GUN) / GUN) if b == 1 else (v - EXCEL0 if b == 2 else (0 if v == 0 else v / GUN) if b == 3 else v)
    return f'<c r="{ref}" s="{b}"><v>{_ser(val)}</v></c>'


def sayfalar_yaz(sayfalar, ham=None):
    esle = {f"xl/worksheets/sheet{i}.xml": s for i, s in enumerate(sayfalar, 1)}
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(ham or atolye_form.yaz()), "r") as zin, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            veri = zin.read(info.filename)
            if info.filename in esle:
                m = veri.decode("utf-8")
                bic = [int(x) for x in re.findall(r'<col [^>]*style="(\d+)"', m)]
                ek = "".join(f'<row r="{r}">' + "".join(_hucre(f"{HARF[j]}{r}", v, bic[j]) for j, v in enumerate(s)) + "</row>" for r, s in enumerate(esle[info.filename], 2))
                veri = m.replace("</sheetData>", ek + "</sheetData>", 1).encode("utf-8")
            zout.writestr(zipfile.ZipInfo(info.filename, (1980, 1, 1, 0, 0, 0)), veri, zipfile.ZIP_DEFLATED)
    return out.getvalue()


def form_yaz(veri):
    gun_yaz = lambda g: "her gün" if g == frozenset(range(7)) else ", ".join(G_AD[i] for i in sorted(g))
    return sayfalar_yaz([
        [(x["an"] // GUN, x["an"] % GUN, x["sure"], x["tur"], x["adet"]) for x in veri["plan"]],
        [(x["arac"], x["tur"], x["bas"], x["son"]) for x in veri["filo"]],
        [(x["arac"], x["giris"], x["sure"] / 60, x["yer"]) for x in veri["bakim"]],
        [(x["arac"], x["ariza"], x["giris"], x["donus"], x["yer"]) for x in veri["ariza"]],
        [(x["secenek"], x["yer"], x["adet"], x["ac"], x["kapa"], gun_yaz(x["gunler"])) for x in veri["yer"]],
        [(x["gun"], x["tur"], x["istenen"], x["karsilanan"]) for x in veri["kayit"]],
    ])

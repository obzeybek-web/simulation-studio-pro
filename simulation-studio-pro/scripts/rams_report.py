"""Aylık RAMS deneyini tek HTML ve JSON kaydına dönüştür. Ağ, gerçek veri ve saha onayı yok."""
import hashlib
import json
import tempfile
from pathlib import Path

from comparison import local_path, read_args
from horizon import gerekli, oku
from rams import SURUM, deney
from site_plan import digest

ROOT = Path(__file__).resolve().parents[1]
PAKET = "0.12.3-dev"
KOD = ("assets/rams.html", "scripts/aralik.py", "scripts/gecmis.py", "scripts/rams.py", "scripts/rams_report.py", "scripts/rota.py")


def kayit(veri):
    """Girdi, kod özeti ve bütün sonuçlar. Saat, süre veya makine bilgisi içermez."""
    sonuc = deney(veri)
    out = dict(sema="rams-sonuc-1", paket=PAKET, model=SURUM, veri="sentetik", saha_onayi=False,
               girdi=veri, girdi_sha256=digest(veri),
               kod_sha256={ad: hashlib.sha256((ROOT / ad).read_bytes()).hexdigest() for ad in KOD},
               **sonuc)
    out["deney"] = digest(out)
    return out


def dosyalar(veri):
    out = kayit(veri)
    metin = json.dumps(out, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    guvenli = metin.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    sayfa = (ROOT / "assets" / "rams.html").read_text(encoding="utf-8")
    gerekli(sayfa.count("@@VERI@@") == 1, "Şablon geçersiz.")
    return out, {"rams.html": sayfa.replace("@@VERI@@", guvenli).encode("utf-8"),
                 "rams.json": (metin + "\n").encode("utf-8")}


def run(args, verify=False):
    """KLASÖR [--dosya girdi.json --yerel-izin]. Doğrulama aynı girdiyle bütün tekrarları yeniden çözer."""
    gerekli(args and not args[0].startswith("--"), "Önce tek bir çıktı klasörü yazın.")
    veri = read_args(list(args[1:])) if args[1:] else oku(ROOT / "examples" / "rams.json", True)
    hedef = local_path(args[0])
    gerekli(hedef.is_dir() if verify else (hedef.parent.is_dir() and not hedef.exists()),
            "Çıktı klasörünü denetleyin.")
    if verify:  # Uzun hesaptan önce dosya kümesini denetle.
        gerekli({p.name for p in hedef.iterdir()} == {"rams.html", "rams.json"}, "Dosya kümesi değişti.")
    out, icerik = dosyalar(veri)
    if verify:
        for ad, bayt in icerik.items():
            p = local_path(hedef / ad)
            gerekli(p.is_file() and p.read_bytes() == bayt, "Kayıt yeniden üretilemedi.")
    else:
        with tempfile.TemporaryDirectory(dir=hedef.parent) as gecici:
            klasor = Path(gecici) / "sonuc"
            klasor.mkdir()
            for ad, bayt in icerik.items():
                (klasor / ad).write_bytes(bayt)
            klasor.rename(hedef)
    return dict(deney=out["deney"], girdi_sha256=out["girdi_sha256"], veri="sentetik", saha_onayi=False,
                islem="yeniden doğrulandı" if verify else "oluşturuldu", gun=len(out["gunler"]), tekrar=veri["tekrar"],
                aksamali_gun={p["id"]: {k: p["aksamali_gun"][k] for k in ("ort", "aralik")} for p in out["politikalar"]},
                sentetik_tercih=out["karar"]["tercih"], yolda_kalan_dahil_tercih=out["karar"]["genis_tercih"],
                birlikte=out["karar"]["birlikte"], emniyet=out["emniyet"]["durum"],
                dosyalar={ad: hashlib.sha256(b).hexdigest() for ad, b in icerik.items()})

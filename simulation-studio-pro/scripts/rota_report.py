"""Rota deneyini tek HTML ve JSON kaydına dönüştür. Ağ, gerçek veri ve saha onayı yok."""
import hashlib
import json
import tempfile
from pathlib import Path

from comparison import local_path, read_args
from horizon import gerekli, oku
from rota import SURUM, deney
from site_plan import digest

ROOT = Path(__file__).resolve().parents[1]
PAKET = "0.12.3-dev"
KOD = ("assets/rota.html", "scripts/rota.py", "scripts/rota_report.py")


def kayit(veri):
    """Girdi, kod özeti, bütün senaryolar ve karşılaştırma. Saat veya makine bilgisi içermez."""
    sonuc = deney(veri)
    out = dict(sema="rota-sonuc-1", paket=PAKET, model=SURUM, veri="sentetik", saha_onayi=False,
               girdi=veri, girdi_sha256=digest(veri),
               kod_sha256={ad: hashlib.sha256((ROOT / ad).read_bytes()).hexdigest() for ad in KOD},
               **sonuc)
    out["deney"] = digest(out)
    return out


def dosyalar(veri):
    out = kayit(veri)
    metin = json.dumps(out, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    guvenli = metin.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    sayfa = (ROOT / "assets" / "rota.html").read_text(encoding="utf-8")
    gerekli(sayfa.count("@@VERI@@") == 1, "Şablon geçersiz.")
    return out, {"rota.html": sayfa.replace("@@VERI@@", guvenli).encode("utf-8"),
                 "rota.json": (metin + "\n").encode("utf-8")}


def run(args, verify=False):
    """KLASÖR [--dosya girdi.json --yerel-izin]. Doğrulama aynı girdiyle yeniden üretir."""
    gerekli(args and not args[0].startswith("--"), "Önce tek bir çıktı klasörü yazın.")
    veri = read_args(list(args[1:])) if args[1:] else oku(ROOT / "examples" / "rota.json", True)
    hedef = local_path(args[0])
    gerekli(hedef.is_dir() if verify else (hedef.parent.is_dir() and not hedef.exists()),
            "Çıktı klasörünü denetleyin.")
    out, icerik = dosyalar(veri)
    if verify:
        gerekli({p.name for p in hedef.iterdir()} == set(icerik), "Dosya kümesi değişti.")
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
    temel = out["sonuclar"][out["temel"]]
    return dict(deney=out["deney"], girdi_sha256=out["girdi_sha256"], veri="sentetik", saha_onayi=False,
                islem="yeniden doğrulandı" if verify else "oluşturuldu", senaryo=len(out["sonuclar"]),
                baslangic={k: temel[k] for k in ("planla", "yedekle", "aksayan", "alt_sinir")},
                dosyalar={ad: hashlib.sha256(b).hexdigest() for ad, b in icerik.items()})

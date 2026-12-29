"""Saha akışı deneyini tek HTML ve JSON kaydına dönüştür. Ağ, gerçek veri, saha, emniyet ve yatırım onayı yok."""
import hashlib
import json
import tempfile
from pathlib import Path

from akis import SURUM
from akis_karar import deney
from comparison import local_path, read_args
from horizon import gerekli, oku
from site_plan import digest

ROOT = Path(__file__).resolve().parents[1]
PAKET = "0.12.3-dev"
KOD = ("assets/akis-sahne.js", "assets/akis.html", "assets/three.min.js", "scripts/akis.py", "scripts/akis_denetim.py", "scripts/akis_karar.py",
       "scripts/akis_report.py", "scripts/horizon.py", "scripts/rota.py")
IKI = {"saha-akis.html", "saha-akis.json"}
SINIRLAR = [
    "Bütün saatler, süreler, açılar, yetkiler ve stoklar sentetiktir. Saha ölçümü, talimat veya mevzuat kaynağı değildir.",
    "Süreler sabittir. Belirsizlik yalnız yazılı koşullarla sınanır, olasılık verilmez.",
    "Manevra aracı her hareketten sonra park hattına döner. Ardışık hareketleri birleştirme, iki araçla aynı lokomotifi taşıma ve köprü üstünde bekletme modelde yoktur.",
    "Park eden manevra aracının hat ağzını kapatması, makas, frenleme ve emniyet mesafesi hesaplanmaz.",
    "Görevden dönen lokomotif yeniden bakıma girmez. Görev sırasında arıza modellenmez.",
    "Düzenlerin maliyeti, iş sağlığı ve yetki belgesi değerlendirilmedi. Öneri yatırım, vardiya veya emniyet onayı değildir.",
]


def kayit(veri):
    """Girdi, kod özeti ve bütün sonuçlar. Süre, saat ve makine bilgisi içermez."""
    sonuc = deney(veri)
    out = dict(sema="saha-akis-sonuc-1", paket=PAKET, model=SURUM, veri="sentetik", saha_onayi=False, yatirim_onayi=False, emniyet="bekliyor",
               girdi=veri, girdi_sha256=digest(veri), kod_sha256={ad: hashlib.sha256((ROOT / ad).read_bytes()).hexdigest() for ad in KOD},
               sinirlar=SINIRLAR, **sonuc)
    out["deney"] = digest(out)
    return out


def sayfa(metin):
    """Kaydı ve yerel betikleri şablona göm. Girdi metni HTML veya betik olarak yorumlanamaz."""
    oku_ = lambda ad: (ROOT / "assets" / ad).read_text(encoding="utf-8")
    parcalar = {"/*VENDOR*/": "/*" + oku_("LICENSE-three.txt") + "*/\n" + oku_("three.min.js"), "/*SAHNE*/": oku_("akis-sahne.js"),
                "@@VERI@@": metin.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")}
    cikti = oku_("akis.html")
    gerekli(all(cikti.count(yer) == 1 for yer in parcalar) and not any("</script" in p.lower() for p in parcalar.values()), "Şablon geçersiz.")
    for yer, parca in parcalar.items():  # Girdi en son gömülür, içindeki yer adları değiştirilmez.
        cikti = cikti.replace(yer, parca)
    return cikti


def dosyalar(veri):
    out = kayit(veri)
    metin = json.dumps(out, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return out, {"saha-akis.html": sayfa(metin).encode("utf-8"), "saha-akis.json": (metin + "\n").encode("utf-8")}


def run(args, verify=False):
    """KLASÖR [--dosya girdi.json --yerel-izin]. Doğrulama aynı girdiyle bütün senaryoları yeniden çözer ve olay izini yeniden denetler."""
    gerekli(args and not args[0].startswith("--"), "Önce tek bir çıktı klasörü yazın.")
    veri = read_args(list(args[1:])) if args[1:] else oku(ROOT / "examples" / "saha-akis.json", True)
    hedef = local_path(args[0])
    gerekli(hedef.is_dir() if verify else (hedef.parent.is_dir() and not hedef.exists()), "Çıktı klasörünü denetleyin.")
    if verify:
        gerekli({p.name for p in hedef.iterdir()} == IKI, "Dosya kümesi değişti.")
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
    k, temel = out["karar"], next(iter(out["sonuclar"]))
    s = out["sonuclar"][temel]
    ozet = lambda d: dict(aksayan=s[d]["aksayan"], yedekle=s[d]["yedekle"], gecikme_dk=s[d]["gecikme"], sahada_dk=s[d]["sahada"], darbogaz=out["sinama"][d]["darbogaz"])
    ad = {d["id"]: d["ad"] for d in veri["duzenler"]}
    return dict(deney=out["deney"], girdi_sha256=out["girdi_sha256"], veri="sentetik", saha_onayi=False, yatirim_onayi=False, emniyet="bekliyor",
                islem="yeniden doğrulandı" if verify else "oluşturuldu", kip=out["kip"], durum=k["durum"], oneri=k["oneri"] and ad[k["oneri"]], en_yalin=k["yalin"] and ad[k["yalin"]],
                mevcut=ozet(veri["duzenler"][0]["id"]), onerilen=k["oneri"] and ozet(k["oneri"]), gerekce=k["gerekce"], karari_degistiren=k["degisen"],
                kilitlenen=[[a, b] for a, x in out["sonuclar"].items() for b, r in x.items() if r["kilit"]],
                gelecek_bilgisi={d: x["denenen"] for d, x in out["gelecek_bilgisi"].items()}, dosyalar={ad: hashlib.sha256(b).hexdigest() for ad, b in icerik.items()})

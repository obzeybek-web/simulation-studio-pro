"""Erken uyarı deneyini tek HTML ve JSON kaydına dönüştür. Ağ, gerçek arşiv ve saha onayı yok."""
import hashlib
import json
import tempfile
from pathlib import Path

from comparison import local_path
from erken import SURUM, deney
from horizon import gerekli, tekil
from site_plan import digest

ROOT = Path(__file__).resolve().parents[1]
PAKET = "0.12.3-dev"
KOD = ("assets/erken.html", "scripts/aralik.py", "scripts/erken.py", "scripts/erken_report.py", "scripts/gecmis.py", "scripts/rota.py")
SINIR = 4 * 1024 * 1024  # Üç yıllık, 40 araçlık kesit yaklaşık yarım MiB tutar.
ORNEKLER = ("sinyalli", "sinyalsiz", "seyrek")


def sabit_yok(_):
    raise ValueError("JSON içinde NaN veya sonsuz kullanılamaz.")


def kesit_oku(yol):
    """Yerel kesiti yalnız okur. Dosyaya, kilide veya klasöre dokunmaz."""
    p = local_path(yol)
    gerekli(p.suffix.lower() == ".json" and p.is_file(), "Yerel JSON kesiti gerekli.")
    with p.open("rb") as d:
        ham = d.read(SINIR + 1)
    gerekli(len(ham) <= SINIR, "Kesit 4 MiB sınırını aşıyor.")
    return json.loads(ham.decode("utf-8-sig"), object_pairs_hook=tekil, parse_constant=sabit_yok)


def girdi(args):
    """[--ornek AD] veya [--dosya kesit.json --yerel-izin], isteğe bağlı [--kapasite N]. Kısaltma ve yineleme kabul edilmez."""
    args, secim = list(args), {}
    while args:
        ad = args.pop(0)
        gerekli(ad in ("--ornek", "--dosya", "--kapasite", "--yerel-izin") and ad not in secim, "Seçenek tanınmadı veya yinelendi.")
        if ad == "--yerel-izin":
            secim[ad] = True
            continue
        gerekli(args and not args[0].startswith("--"), "Seçeneğin değeri eksik.")
        secim[ad] = args.pop(0)
    gerekli(("--dosya" in secim) == ("--yerel-izin" in secim), "Yerel girdi için tam izin zorunlu.")
    gerekli(not ("--dosya" in secim and "--ornek" in secim), "Örnek ile dosya birlikte verilemez.")
    if "--dosya" in secim:
        veri = kesit_oku(secim["--dosya"])
    else:
        ornek = secim.get("--ornek", ORNEKLER[0])
        gerekli(ornek in ORNEKLER, "Örnek sinyalli, sinyalsiz veya seyrek olmalı.")
        if ornek == ORNEKLER[0]:
            veri = kesit_oku(ROOT / "examples" / "erken-uyari.json")
        else:
            from erken_ornek import uret
            veri = json.loads(json.dumps(uret(ornek)))
    if "--kapasite" in secim:
        n = secim["--kapasite"]
        gerekli(n.isascii() and n.isdigit() and 1 <= int(n) <= 12, "Kapasite haftada 1–12 araç olmalı.")
        gerekli(type(veri) is dict and type(veri.get("kapasite")) is dict and type(veri["kapasite"].get("secenekler")) is list, "Kapasite alanı eksik.")
        secenekler = veri["kapasite"]["secenekler"]
        if int(n) not in secenekler:  # Yeni kapasite kümeye eklenir, birlikte güvence paydası da büyür.
            gerekli(all(type(x) is int for x in secenekler), "Kapasite seçenekleri tam sayı olmalı.")
            secenekler = sorted({*secenekler, int(n)})
        veri = dict(veri, kapasite=dict(veri["kapasite"], ana=int(n), secenekler=secenekler))
    return veri


def kayit(veri):
    """Kod özeti ve bütün sonuçlar. Ham kesit gömülmez, özeti ve kayıt kimlikleri yazılır. Saat ve makine bilgisi yoktur."""
    sonuc = deney(veri)
    out = dict(sema="erken-uyari-sonuc-2", paket=PAKET, surum=SURUM, veri="sentetik", saha_onayi=False, girdi_sha256=digest(veri),
               kaynak=veri["kaynak"], kod_sha256={ad: hashlib.sha256((ROOT / ad).read_bytes()).hexdigest() for ad in KOD}, **sonuc)
    out["deney"] = digest(out)
    return out


def dosyalar(veri):
    out = kayit(veri)
    metin = json.dumps(out, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    guvenli = metin.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    sayfa = (ROOT / "assets" / "erken.html").read_text(encoding="utf-8")
    gerekli(sayfa.count("@@VERI@@") == 1, "Şablon geçersiz.")
    return out, {"erken-uyari.html": sayfa.replace("@@VERI@@", guvenli).encode("utf-8"), "erken-uyari.json": (metin + "\n").encode("utf-8")}


def run(args, verify=False):
    """KLASÖR [seçenekler]. Doğrulama aynı girdiyle bütün hesabı yeniden yapar ve iki dosyayı bayt bayt karşılaştırır."""
    gerekli(args and not args[0].startswith("--"), "Önce tek bir çıktı klasörü yazın.")
    veri, hedef = girdi(args[1:]), local_path(args[0])
    gerekli(hedef.is_dir() if verify else (hedef.parent.is_dir() and not hedef.exists()), "Çıktı klasörünü denetleyin.")
    if verify:
        gerekli({p.name for p in hedef.iterdir()} == {"erken-uyari.html", "erken-uyari.json"}, "Dosya kümesi değişti.")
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
    q, g, kesit = out["karar"], out["gelecek"], out["arsiv"]["ozet"]
    s = next((x for x in out["kiyas"] if x["kapasite"] == q["kapasite"] and x["durum"]), None)
    olcu = lambda x: {ad: x[ad] for ad in ("inceleme", "yakalanan", "bos", "bilinmeyen")}
    yol = s and q["yontem"] and s["karsilik"][q["yontem"]]
    # Öneri ile kıyas ayrı alanlardadır. denenecek_araclar boşsa yer_atamalari da boştur, kiyas_sirasi hiçbir durumda öneri değildir.
    return dict(deney=out["deney"], girdi_sha256=out["girdi_sha256"], veri="sentetik", saha_onayi=False, t13b=out["on_kosul"]["durum"],
                islem="yeniden doğrulandı" if verify else "oluşturuldu", hafta=[g["bas"], g["bit"]], kapasite=q["kapasite"],
                durum=q["durum"], oneri=q["baslik"], bu_hafta=q["hafta"], gerekce=q["gerekce"], alternatif=q["alternatif"], karari_degistiren=q["degistiren"],
                denenecek_araclar=q["kume"], yer_atamalari=[{ad: x[ad] for ad in ("arac", "gun", "bas", "bit", "ekip_ad", "hat_ad")} for x in q["atama"]], oneri_yok_nedeni=q["kume_neden"], yontem=q["yontem"],
                bos_yer=dict(kapasitede=q["bos_yer"], haftada=len(g["yerler"]) - len(q["atama"]), saatler=[f"{y['gun']} {y['bas']}" for y in g["yerler"][len(q["atama"]):]]),
                oneri_dayanagi=yol and dict(olcu(yol), yakalama_100=yol["yakalama_100"], aralik=yol["aralik"], gereken_100=yol["gereken_100"], yuzde=out["kalibrasyon"]["durum"]),
                kiyas_sirasi=g["kiyas_sirasi"], kural=out["adlar"]["kural"][out["protokol"]["secilen_kural"]],
                dis_donem=None if s is None else dict(gorulebilir_ariza=out["dis"]["gorulebilir"], model=olcu(s["model"]), kural=olcu(s["kural"]), rastgele_beklenen=s["rastgele"],
                                                      fark_100_inceleme=s["fark_100"], aralik=s["aralik"]),
                arsiv_ozeti=dict(durum=kesit["durum"], arac=out["arsiv"]["arac"], alinan=kesit["alinan"], disarida=[dict(arac=x["arac"], neden=out["adlar"]["arsiv"][x["neden"]]) for x in kesit["disarida"]]),
                emniyet=out["emniyet"], dosyalar={ad: hashlib.sha256(b).hexdigest() for ad, b in icerik.items()})

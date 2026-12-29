"""Filo yatırım deneyini tek HTML ve JSON kaydına dönüştür. Ağ, gerçek veri, saha ve yatırım onayı yok.

B varsayılan kiptir. C yalnız komuttaki --mod C --kapsamli-onay ile başlar, girdi dosyası veya kayıt onu başlatamaz.
"""
import hashlib
import json
import os
import secrets
import shutil
import time
from pathlib import Path

import kip
import tani
import yatirim
from comparison import local_path, read_args
from horizon import gerekli, oku
from onbellek import Onbellek
from site_plan import digest
from yatirim import SURUM

ROOT = Path(__file__).resolve().parents[1]
PAKET = "0.12.3-dev"
KOD = ("assets/filo.js", "assets/three.min.js", "assets/yatirim.html", "scripts/aralik.py", "scripts/filo.py", "scripts/gecmis.py", "scripts/horizon.py",
       "scripts/kip.py", "scripts/rams.py", "scripts/rota.py", "scripts/site_plan.py", "scripts/yatirim.py", "scripts/yatirim_report.py")


SECENEK = {"--mod": "mod", "--saniye": "saniye", "--isci": "isci", "--degerlendirme": "degerlendirme", "--teyit-payi": "teyit_payi",
           "--bellek-mib": "bellek_mib", "--onbellek": "onbellek"}
AZAMI_KAYIT = 64 * 1024 * 1024


def kayit(veri, s=None, program=None, onbellek=None, isci=None):
    """Girdi, kod özeti ve bütün sonuçlar. Ölçülen süre, bellek veya makine bilgisi içermez, bunlar yalnız komut özetindedir. Döner: kayıt ve koşucu."""
    sonuc, K = kip.kos(veri, s or kip.sinirlar("B"), program, onbellek, isci)
    out = dict(sema="filo-yatirim-sonuc-3", paket=PAKET, model=SURUM, veri="sentetik", saha_onayi=False, yatirim_onayi=False,
               girdi=veri, girdi_sha256=digest(veri),
               kod_sha256={ad: hashlib.sha256((ROOT / ad).read_bytes()).hexdigest() for ad in KOD}, **sonuc)
    out["deney"] = digest(out)
    return out, K


def sayfa(metin):
    """Kaydı ve yerel betikleri şablona göm. Girdi metni HTML olarak yorumlanamaz."""
    oku_ = lambda ad: (ROOT / "assets" / ad).read_text(encoding="utf-8")
    parcalar = {"/*VENDOR*/": "/*" + oku_("LICENSE-three.txt") + "*/\n" + oku_("three.min.js"), "/*SAHNE*/": oku_("filo.js"),
                "@@VERI@@": metin.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")}
    cikti = oku_("yatirim.html")
    gerekli(all(cikti.count(yer) == 1 for yer in parcalar), "Şablon geçersiz.")
    gerekli(not any("</script" in p.lower() for p in parcalar.values()), "Betik sınırlayıcısı.")
    for yer, parca in parcalar.items():  # Girdi en son gömülür, içindeki yer adları değiştirilmez.
        cikti = cikti.replace(yer, parca)
    return cikti


def yaz(out):
    metin = json.dumps(out, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return {"yatirim.html": sayfa(metin).encode("utf-8"), "yatirim.json": (metin + "\n").encode("utf-8")}


def dosyalar(veri):
    """Varsayılan komutun (B) ürettiği dosyalar."""
    out, _ = kayit(veri)
    return out, yaz(out)


def secenekler(args):
    """Döner: girdi, kip sınırları için seçimler, önbellek yolu ve onay. Kısaltma, yineleme ve tanınmayan seçenek reddedilir."""
    secim, dosya, onay, i = {}, [], False, 0
    while i < len(args):
        ad = args[i]
        if ad == "--kapsamli-onay":
            gerekli(not onay, "Yinelenen seçenek.")
            onay, i = True, i + 1
        elif ad in SECENEK:
            gerekli(SECENEK[ad] not in secim and i + 1 < len(args) and not args[i + 1].startswith("--"), "Seçenek yinelendi veya değeri yok.")
            secim[SECENEK[ad]], i = args[i + 1], i + 2
        else:
            dosya.append(ad)
            i += 1
    veri = read_args(dosya) if dosya else oku(ROOT / "examples" / "yatirim.json", True)
    mod, onbellek = secim.pop("mod", "B"), secim.pop("onbellek", None)
    gerekli(mod in ("B", "C"), "Kip B veya C olmalı.")
    gerekli(all(v.isascii() and v.isdigit() and len(v) < 8 for v in secim.values()), "Bütçe sınırları tam sayı olmalı.")
    return veri, mod, {k: int(v) for k, v in secim.items()}, onbellek, onay


def butce(args):
    """[--mod C ve sınırlar] [--dosya girdi.json --yerel-izin]. Koşmadan önce iş planını ve bütçeyi gösterir, hiçbir benzetim yapmaz."""
    tani.asama("girdi")
    veri, mod, secim, onbellek, _ = secenekler(list(args))
    gerekli(onbellek is None, "Bütçe komutu önbellek kullanmaz.")
    ozet = kip.butce_ozeti(veri, kip.sinirlar(mod, **secim))
    ozet["not"] = ozet.pop("not_")
    return dict(ozet, baslatmak_icin="yatirim KLASÖR" + (" --mod C --kapsamli-onay" if mod == "C" else ""))


def onceki(hedef, veri, mod):
    """Doğrulanacak kaydın kipi ve iş planı. Uzun hesaptan önce kimlik, girdi ve kendi içindeki tutarlılık denetlenir."""
    p = local_path(hedef / "yatirim.json")
    gerekli(p.is_file() and p.stat().st_size <= AZAMI_KAYIT, "Kayıt dosyası okunamadı.")
    bayt = p.read_bytes()
    try:
        out = json.loads(bayt)
        govde = {k: v for k, v in out.items() if k != "deney"}
        gerekli(digest(govde) == out["deney"] and out["girdi_sha256"] == digest(veri) and out["girdi"] == veri, "Kayıt bu girdinin değil veya değişmiş.")
        gerekli(out["paket"] == PAKET and out["model"] == SURUM, "Kayıt başka sürümle üretilmiş.")
        h = out["hesap"]
        gerekli(h["kip"] == mod, "Kayıt başka kipte üretilmiş. C kaydı yalnız --mod C --kapsamli-onay ile doğrulanır.")
        s = kip.sinirlar(mod, **{k: h["sinir"][k] for k in kip.SECILEBILIR[mod]})
        gerekli({k: v for k, v in s.items() if k != "kip"} == h["sinir"], "Kayıttaki sınırlar geçersiz.")
        program = kip.program_oku(h["yapilan"], s, yatirim.model(veri))
        gerekli(yaz(out)["yatirim.json"] == bayt, "Kayıt biçimi değişmiş.")
        return s, program
    except (KeyError, TypeError, AttributeError, RecursionError, UnicodeError):
        raise ValueError("Kayıt biçimi tanınmıyor.") from None


def klasor_yaz(hedef, icerik):
    """Dosyalar önce yanındaki geçici klasöre yazılır, sonra klasör tek adımda adlandırılır. Yarım klasör kalmaz.

    Windows'ta virüs taraması yeni klasörü kısa süre tutabilir. Yalnız bu erişim hatasında adlandırma birkaç kez yinelenir.
    """
    gecici = hedef.with_name(f".{secrets.token_hex(6)}.tmp")
    gecici.mkdir()
    try:
        for ad, bayt in icerik.items():
            (gecici / ad).write_bytes(bayt)
        for bekle in (.1, .3, .9, 2, None):
            gerekli(not hedef.exists(), "Çıktı klasörünü denetleyin.")
            try:
                os.rename(gecici, hedef)
                return
            except PermissionError:
                if bekle is None:
                    raise
                time.sleep(bekle)
    finally:
        shutil.rmtree(gecici, ignore_errors=True)  # Başarıda bu ad artık yoktur.


def run(args, verify=False):
    """KLASÖR [--dosya girdi.json --yerel-izin] [--mod C --kapsamli-onay ve sınırlar] [--onbellek KLASÖR].

    Doğrulama kayıttaki iş planını baştan benzetir, bayt bayt karşılaştırır ve önbelleği okumaz.
    """
    bas = time.perf_counter()
    tani.asama("girdi")
    gerekli(args and not args[0].startswith("--"), "Önce tek bir çıktı klasörü yazın.")
    veri, mod, secim, onbellek, onay = secenekler(list(args[1:]))
    gerekli((mod == "C") == onay, "C kipi yalnız --mod C --kapsamli-onay birlikte yazılınca başlar. Onay yalnız C içindir.")
    gerekli(not verify or set(secim) <= {"isci"} and onbellek is None, "Doğrulama kayıttaki sınırları kullanır ve önbellek okumaz.")
    s, hedef = kip.sinirlar(mod, **secim), local_path(args[0])
    gerekli(hedef.is_dir() if verify else (hedef.parent.is_dir() and not hedef.exists()), "Çıktı klasörünü denetleyin.")
    if verify:  # Uzun hesaptan önce dosya kümesini denetle.
        gerekli({p.name for p in hedef.iterdir()} == {"yatirim.html", "yatirim.json"}, "Dosya kümesi değişti.")
    depo = program = None
    tani.asama("kayit" if verify else "onbellek")
    if verify:
        s, program = onceki(hedef, veri, mod)
    elif onbellek:
        yatirim.model(veri)  # Geçersiz girdi önbellek klasörü bile açmasın.
        yol = local_path(onbellek)
        gerekli(not any(a == b or a in b.parents for a, b in ((yol, hedef), (hedef, yol), (ROOT, yol))), "Önbellek, çıktı ve beceri klasöründen ayrı olmalı.")
        depo = Onbellek(yol, veri)
    out, K = kayit(veri, s, program, depo, secim.get("isci"))
    tani.asama("sayfa")
    icerik = yaz(out)
    tani.asama("karsilastirma" if verify else "yazma")
    if verify:
        for ad, bayt in icerik.items():
            p = local_path(hedef / ad)
            gerekli(p.is_file() and p.read_bytes() == bayt, "Kayıt yeniden üretilemedi.")
    else:
        klasor_yaz(hedef, icerik)
    k, h, e, t, iz = out["karar"], out["hesap"], out["ek_tekrar"], out["teyit_grubu"], out["karar"]["on_iz"]
    plan = next(p for p in out["planlar"] if p["kod"] == k["aday"])
    return dict(deney=out["deney"], girdi_sha256=out["girdi_sha256"], veri="sentetik", saha_onayi=False, yatirim_onayi=False,
                islem="yeniden doğrulandı" if verify else "oluşturuldu", mod=h["kip"], kismi=h["kismi"], kalan=h["kalan"],
                kapsam=f"{out['arama']['plan']} planın {out['arama']['benzetilen']} tanesi denendi" + (", kümenin tamamı" if out["arama"]["tam_sayim"] else ", tam arama değildir"),
                lokomotif=[y["lokomotif"] for y in out["yillar"]],
                plan=out["arama"]["plan"], tekrar=out["arama"]["tekrar"], karar=k["durum"], karar_acik=k["acik"], secim=k["en_iyi"], ikinci=k["ikinci"], eksik=k["eksik"],
                on_iz=None if iz is None else {"plan": iz["secim"], "durum": iz["durum"], "dayanak": iz["dayanak"], "not": "Hesap yarım kaldı. Bu bir seçim veya öneri değildir. Aynı --onbellek klasörüyle yeni bir kayıt klasörüne yineleyin."},
                sinanmayan_rakip=k["sinanmayan"], en_yakin=None if k["en_iyi"] or iz and iz["secim"] else k["aday"],
                siparis_yili={x["id"]: o or None for x, o in zip(veri["yatirimlar"], plan["siparis"])} if k["en_iyi"] else None,
                devreye_giris_yili={x["id"]: g or None for x, g in zip(veri["yatirimlar"], plan["giris"])} if k["en_iyi"] else None,
                son_hizmet_yili={x["id"]: s or None for x, s in zip(veri["yatirimlar"], plan["son_yil"])} if k["en_iyi"] else None,
                yeniden_dagitim=plan["dagitim"] if k["en_iyi"] else None, bugunku_maliyet_tl=plan["npv"] if k["en_iyi"] else None,
                maliyet_dayanagi=[dict(asama=ad, gelecek=n, tl=tl) for ad, n, tl in tutarlar(out, plan)] if k["en_iyi"] else None,
                ek_tekrar=dict(neden=e["neden"], adaylar=e["adaylar"], tekrar=e["tekrar"], sonuc=e["sonuc"]),
                bagimsiz_teyit=None if t is None else dict(sonuc=t["sonuc"], tekrar=t["tekrar"], adaylar=t["dondurma"]["adaylar"], dondurma=t["dondurma"]["ozet"]),
                teyit=[dict(tohum=x["tohum"], ayni=x["ayni"]) for x in out["teyit"]], emniyet=out["emniyet"]["durum"],
                degerlendirme=h["degerlendirme"]["toplam"], olcum=olcum(K, s, h, time.perf_counter() - bas, verify),
                **({} if depo is None else dict(onbellek=dict(depo.sayac, bayt=depo.bayt))),
                dosyalar={ad: hashlib.sha256(b).hexdigest() for ad, b in icerik.items()})


def tutarlar(D, p):
    """Aynı planın her aşamadaki ortalama bugünkü maliyeti: (aşama, gelecek sayısı, TL). Aşamaların gelecekleri ayrıdır, bu yüzden tutarlar biraz farklıdır."""
    bul = lambda b: next((q["npv"] for q in b["planlar"] if q["kod"] == p["kod"]), None) if b else None
    e, t = bul(D["ek_tekrar"]), bul(D["teyit_grubu"])
    return [("taban", D["arama"]["tekrar"], p["npv"]), *([("ek tekrar", D["ek_tekrar"]["tekrar"], e["ort"])] if e else []), *([("teyit", D["teyit_grubu"]["tekrar"], t)] if t is not None else [])]


def olcum(K, s, h, sure, verify):
    """Bu bilgisayarda ölçülen değerler ve sınırlar. Kayda girmez, çünkü aynı girdi her makinede aynı kaydı vermelidir.

    durduran yalnız kayıt yarımsa doludur. Son iş sınırda biterse kayıt tamdır, aşım sinir_icinde altında görünür.
    """
    o = dict(sure_sn=round(sure, 1), **K.olcum(), isci=K.isci)
    sinir = dict(saniye=None if verify else s["saniye"], isci=s["isci"], bellek_mib=s["bellek_mib"], degerlendirme=s["degerlendirme"])
    return dict(o, sinir=sinir, durduran=(K.durduran or "sure") if h["kismi"] and not verify else None, sinir_icinde=dict(
        sure=None if verify else o["sure_sn"] <= s["saniye"], isci=K.isci <= s["isci"], degerlendirme=h["degerlendirme"]["toplam"] <= s["degerlendirme"],
        bellek=None if o["bellek_tepe_mib"] is None else o["bellek_tepe_mib"] <= s["bellek_mib"]))

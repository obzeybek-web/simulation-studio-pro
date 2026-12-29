"""Yerel şablonlar ve yalnız sonuna eklenen kayıt dizini."""
from hashlib import file_digest, sha256
import json
import os
import re
from types import SimpleNamespace

import alan_paketi as alan
import arama
import dil
import eniyi
import lab
import model
import reader
from comparison import local_path
from reader import check

ALAN = "KUTUPHANE · Alan dosyası geçersiz."
SABLON = "KUTUPHANE · Şablon bulunamadı. kutuphane ile adları görün."
DEGER = "KUTUPHANE · Değer geçersiz ya da sınır dışında."
KAYIT = "KUTUPHANE · Kayıt klasörü okunamıyor ya da dolu."
HAZIR = "KUTUPHANE · Taslak koşmaya hazır değil."
LISTE, KUR, SAKLA = "kutuphane", "kutuphane-kur", "kutuphane-sakla"
SECENEK = {LISTE: ("--alan", "--klasor"), KUR: ("--alan", "--sablon", "--deger", "--cikti"),
           SAKLA: ("--dosya", "--klasor", "--onceki")}


def _ayikla(args):
    lab.onay_secenegi_yok(args)
    s, kalan, komut = {}, iter(args[1:]), args[0]
    check(komut in SECENEK, "Geçersiz komut.")
    for ad in kalan:
        bayrak = ad in ("--yerel-izin", lab.YEREL)
        check(bayrak or ad in SECENEK[komut], "Bilinmeyen seçenek. Tam seçenek adını yazın.")
        check(ad not in s or ad == "--deger", "Seçenek yinelenmiş.")
        x = True if bayrak else next(kalan, "")
        check(bayrak or x and not x.startswith("--"), "Seçeneğin değeri eksik.")
        if ad == "--deger":
            s.setdefault(ad, []).append(x)
        else:
            s[ad] = x
    check(not ("--alan" in s and "--klasor" in s), ALAN)
    if komut == KUR:
        check("--sablon" in s, SABLON)
        check("--cikti" in s, "Yeni çıktı klasörü gerekli.")
    if komut == SAKLA:
        check("--klasor" in s and "--dosya" in s, KAYIT)
        check(re.fullmatch("[0-9]{1,4}", s.get("--onceki", "1")), KAYIT)
    check(("--yerel-izin" in s) == ("--alan" in s or "--klasor" in s),
          "İZİN · Dosyayı yerelde okumak için --yerel-izin gerekli.")
    return s

def _degerler(s, sablon):
    ps = {p["ad"]: p for p in sablon["parametreler"]}
    sonuc = {}
    for soz in s.get("--deger", ()):
        ad, _, x = soz.partition("=")
        check(ad in ps and ad not in sonuc and re.fullmatch(r"[0-9]+(?:[.,][0-9]{1,3})?", x), DEGER)
        p, n = ps[ad], float(x.replace(",", "."))
        check(p["alt"] <= n <= p["ust"] and (p["tur"] != "tam" or n.is_integer()), DEGER)
        sonuc[ad] = int(n) if n.is_integer() else n
    return sonuc

def _tur(t):
    return "eniyi" if t["sema"] == "arama-1" else "model"

def _ozet(p):
    return dict(ad=p["ad"], baslik=p["baslik"], aciklama=p["aciklama"], sablonlar=[
        dict(ad=s["ad"], baslik=s["baslik"], tur=_tur(s["taslak"]), parametreler=s["parametreler"])
        for s in p["sablonlar"]])


def hazirla(args):
    """Girdiyi bir kez okur. Bu komutlar için onay penceresi açılmaz."""
    args = list(map(str, args))
    komut, s = args[0], _ayikla(args)
    sec = SimpleNamespace(out=None, local=lab.YEREL in s)
    h = dict(komut=komut, args=sec, taslak=None, yerlesik=False, path=None, dosyalar=[], metinler={})
    if "--cikti" in s:
        sec.out = local_path(s["--cikti"])
        check(not sec.out.exists(), "Çıktı zaten var. Yeni bir klasör seçin.")
    if "--klasor" in s:
        h["klasor"] = local_path(s["--klasor"])
    if komut == SAKLA:
        h["onceki"] = int(s["--onceki"]) if "--onceki" in s else None
    elif "--alan" in s:
        try:
            h["path"] = local_path(s["--alan"])
            raw = reader.oku(h["path"], True)
            p = reader.json_oku(raw)
        except Exception:
            raise ValueError(ALAN) from None
        yer = alan.denetle(p) if len(raw) <= alan.BOYUT else "/"
        if komut == LISTE:
            h["alan_dosyasi"] = dict(durum="bozuk" if yer else "gecerli", yer=yer,
                                      sablon=0 if yer else len(p["sablonlar"]))
            return h
        check(yer is None, ALAN)
        paketler = [p]
    else:
        paketler, h["kilitsiz"] = alan.paketler()
        if komut == LISTE:
            h["alanlar"] = [_ozet(p) for p in paketler]
            return h
    if komut == KUR:
        yerel = "--alan" in s
        sablon = next((a for p in paketler for a in p["sablonlar"]
                       if ("" if yerel else p["ad"] + "/") + a["ad"] == s["--sablon"]), None)
        check(sablon, SABLON)
        t = alan.doldur(sablon, _degerler(s, sablon))
    try:
        if komut == SAKLA:
            h["raw"] = reader.oku(local_path(s["--dosya"]), True)
            t = reader.json_oku(h["raw"])
        h["icerik"], h["tur"] = t, _tur(t)
        d = (arama if h["tur"] == "eniyi" else dil).taslak_denetle(t)
        check(d["durum"] == "hazir", HAZIR)
        if komut == KUR:
            h["denetim"] = d
            h["takma_okuma"] = (eniyi if h["tur"] == "eniyi" else model).takma_okuma(h)
            h["dosya"] = "taslak.yerel.json" if yerel else "taslak.json"
            metin = json.dumps(t, ensure_ascii=False, allow_nan=False, indent=1) + "\n"
            metin.encode("utf-8")
            h["metinler"][h["dosya"]] = metin
    except Exception:
        raise ValueError(HAZIR) from None
    return h

def _dosyalar(k):
    sonuc = {}
    for f in k.iterdir():
        if m := re.fullmatch(r"kayit-([0-9]{4})\.json", f.name, re.I):
            n = int(m[1])
            check(1 <= n <= 999 and n not in sonuc and local_path(f).is_file(), KAYIT)
            sonuc[n] = f
    return sonuc

def _kayitlar(k, ham):
    """Dizin satırlarını ve dosyaların gerçek karmalarını karşılaştırır."""
    dosyalar, satirlar = _dosyalar(k), {}
    for satir in ham.splitlines():
        x = reader.json_oku(satir)
        check(type(x) is dict and set(x) == {"no", "tur", "sha256", "surum", "onceki"}, KAYIT)
        n, onceki = x["no"], x["onceki"]
        check(type(n) is int and max(satirlar, default=0) < n <= 999, KAYIT)
        check(onceki is None or type(onceki) is int and onceki in satirlar, KAYIT)
        check(x["tur"] in ("model", "eniyi") and
              re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,3}){2}(?:-dev)?", x["surum"]), KAYIT)
        check(re.fullmatch("[0-9a-fA-F]{64}", x["sha256"]), KAYIT)
        x["durum"] = "yok"
        if n in dosyalar:
            with dosyalar.pop(n).open("rb") as f:
                x["durum"] = "saglam" if file_digest(f, "sha256").hexdigest() == x["sha256"].lower() else "degismis"
        satirlar[n] = x
    for n in dosyalar:
        satirlar[n] = dict(no=n, tur=None, surum=None, onceki=None, durum="dizinsiz")
    return [satirlar[n] for n in sorted(satirlar)]

def _kilitle(f):
    """Numara seçimi ve ekleme aynı kilit altında. Kapanınca kilit kalkar."""
    if os.name == "nt":
        import msvcrt
        f.seek(1 << 30)
        msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
    else:
        import fcntl
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
    f.seek(0)

def _sakla(h, k, dizin):
    onceki, raw = h["onceki"], h["raw"]
    if not dizin.exists():
        check(onceki is None and (not k.exists() or max(_dosyalar(k), default=0) < 999), KAYIT)
        k.mkdir(parents=True, exist_ok=True)
    with dizin.open("a+b", buffering=0) as f:
        _kilitle(f)
        eski = f.read()
        kayitlar = _kayitlar(k, eski)
        check(onceki is None or any(x["no"] == onceki and x["durum"] != "dizinsiz" for x in kayitlar), KAYIT)
        iz = sha256(raw).hexdigest()
        for x in kayitlar:
            if x["durum"] == "saglam" and x["sha256"].lower() == iz:
                return dict(no=x["no"], yeni=False)
        no = max((x["no"] for x in kayitlar), default=0) + 1
        check(no <= 999, KAYIT)
        yol = local_path(k / f"kayit-{no:04d}.json")
        satir = dict(no=no, tur=h["tur"], sha256=iz, surum=lab.VERSION, onceki=onceki)
        ayir = b"\n" if eski and not eski.endswith(b"\n") else b""
        ek = ayir + json.dumps(satir).encode("utf-8") + b"\n"
        with yol.open("xb") as hedef:
            check(hedef.write(raw) == len(raw), KAYIT)
            hedef.flush()
            os.fsync(hedef.fileno())
        try:
            check(f.write(ek) == len(ek), KAYIT)
            os.fsync(f.fileno())
        except Exception:
            if os.fstat(f.fileno()).st_size > len(eski):
                f.truncate(len(eski))  # Yalnız tamamlanamayan son eki geri alır.
            raise
        h["dosyalar"] = [str(p.absolute()) for p in (yol, dizin)]
        return dict(no=no, yeni=True)

def hesapla(h, o=None):
    """Kütüphane işlemleri motoru çağırmaz."""
    if "alan_dosyasi" in h:
        return dict(alan_dosyasi=h["alan_dosyasi"])
    if h["komut"] == KUR:
        return dict(tur=h["tur"], okuma=h["takma_okuma"], dosya=h["dosya"])
    kayitlar = None
    if "klasor" in h:
        try:
            k = h["klasor"]
            dizin = local_path(k / "dizin.jsonl")
            if h["komut"] == SAKLA:
                return _sakla(h, k, dizin)
            kayitlar = _kayitlar(k, dizin.read_bytes() if dizin.exists() else b"")
            for x in kayitlar:
                x.pop("sha256", None)
        except Exception:
            raise ValueError(KAYIT) from None
    return dict(alanlar=h["alanlar"], kilitsiz=h["kilitsiz"], kayitlar=kayitlar)

def cikis(komut, ham, h, yanit=None):
    return dict(sema=komut + "-1", komut=komut, **ham)

def gizli(h, yanit=None):
    if h["komut"] == KUR:
        return (eniyi if h["tur"] == "eniyi" else model).gizli(h)
    return []

def yerel_dosyalar(ham, h):
    return h["metinler"]

def run(args):
    import ic
    s = ic.calistir(args)
    check(s.kod == 0, "KUTUPHANE · İşlem tamamlanamadı.")
    return s.hesap

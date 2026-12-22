"""Kullanıcının yerel senaryoları için açık izinli, salt okunur giriş."""
import hashlib
import json
from pathlib import Path
from horizon import gerekli, oku


def local_path(name):
    p = Path(name)
    gerekli(not str(name).startswith(("//", "\\\\")) and not p.drive.startswith("\\")
            and ":" not in str(p)[len(p.drive):] and not p.is_reserved(),
            "Yerel dosya gerekli.")
    for part in [*reversed(p.parents), p]:
        gerekli(not part.is_symlink() and not part.is_junction(), "Bağlantı kabul edilmedi.")
    return p


def read_args(args):
    if args[:1] == ["--yerel-izin"]:
        args = [*args[1:], "--yerel-izin"]
    gerekli(len(args) == 3 and args[0] == "--dosya" and args[2] == "--yerel-izin"
            and not args[1].startswith("--"), "Yerel girdi için tam izin zorunlu.")
    return oku(local_path(args[1]), True)


def sector_comparison(args):
    import sectors
    record = read_args(args)
    gerekli(type(record) is dict and set(record)=={"sema","alan","kaynak","baz","aday"}
            and record["sema"]=="kiyas-1" and record["kaynak"]=="sentetik",
            "Beklenen şema kiyas-1.")
    field = record["alan"]
    base, alt = record["baz"], record["aday"]
    a, b = (sectors.hesapla(field, x) for x in (base,alt))
    diff = sorted(k for k in base if base[k]!=alt[k])
    gerekli(diff, "Değişen bir varsayım gerekli.")
    proof = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",",":"))
    return dict(sema="alan-sonuc-1", kaynak="sentetik", alan=field,
                girdi_sha256=hashlib.sha256(proof.encode()).hexdigest(),
                baz=a, aday=b, degisen=diff, karar_degisti=a["karar"]!=b["karar"],
                sinir="İki koşullu hesap. Ölçüm, neden veya uygulama yetkisi göstermez.")

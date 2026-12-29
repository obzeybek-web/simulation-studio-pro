"""Komut satırı hata tanısı: aşama, sınıf, kod, işlem kimliği ve paket içindeki konum.

Girdi değeri, dosya yolu, seçenek değeri, kullanıcı adı ve sır hiçbir zaman yazılmaz. Hata iletisi ancak paketin kendi kaynağında sabit metin olarak
geçiyorsa gösterilir. İçine değer eklenmiş ileti yerine yalnız kodu yazılır. Dosyaya kayıt yalnız kullanıcı --tani-kaydi ile yeni bir ad verirse yapılır.
"""
import ast
import codecs
from concurrent.futures.process import BrokenProcessPool
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import re
import secrets
import traceback

ROOT = Path(__file__).resolve().parent
ISLEM = secrets.token_hex(4)  # Bu çalıştırmanın kimliği. Kullanıcıya veya makineye bağlı değildir.
SECENEK = "--tani-kaydi"
ESKI = (ArithmeticError, RuntimeError, TypeError, KeyError, OSError, ValueError, IndexError)  # Bunlar her zaman 2 ile çıkar.
SINIF = [  # İlk eşleşen geçerlidir. Alt sınıf üst sınıftan önce yazılır.
    (BrokenProcessPool, "ISCI", "İşçi süreç beklenmedik biçimde kapandı. Bellek yetmemiş veya süreç dışarıdan durdurulmuş olabilir. Aynı komutu --isci 1 ile yineleyin."),
    (FileExistsError, "VAR", "Hedef zaten var. Yeni bir ad seçin."),
    (FileNotFoundError, "YOK", "Dosya veya klasör bulunamadı."),
    (PermissionError, "ERISIM", "Dosyaya erişilemedi. Başka bir program açık tutuyor olabilir, kapatıp yineleyin."),
    (OSError, "DOSYA", "Dosya işlemi tamamlanamadı. Boş yeri ve klasörü denetleyin."),
    (MemoryError, "BELLEK", "Bellek yetmedi. Daha az işçiyle yineleyin."),
    (ImportError, "PAKET", "İsteğe bağlı paket eksik."),
    (UnicodeError, "METIN", "Dosya UTF-8 değil."),
    (ValueError, "DEGER", None),
    (ArithmeticError, "SAYI", "Hesapta tanımsız bir işlem oluştu."),
    ((TypeError, KeyError, IndexError, AttributeError), "ALAN", "Beklenen alan veya tür bulunamadı."),
    (RuntimeError, "CALISMA", "Çalışma sırasında beklenmeyen durum oluştu."),
    (KeyboardInterrupt, "KESILDI", "İşlem kullanıcı tarafından durduruldu."),
]
_asama = ["komut"]
_yer = {}  # Girdideki sıra: dosya, sayfa, satır, sütun. Yalnız sayı tutulur.


def json_kacisi(hata):
    """Çıktı kodlamasının yazamadığı harf JSON'da geçerli \\uXXXX kaçışı olur. Python'un backslashreplace'i \\xfc yazar, JSON bunu okuyamaz."""
    ham = hata.object[hata.start:hata.end].encode("utf-16-be", "surrogatepass")
    return "".join(f"\\u{ham[i]:02x}{ham[i + 1]:02x}" for i in range(0, len(ham), 2)), hata.end


codecs.register_error("ssp-json", json_kacisi)


def asama(ad):
    """Şu an yürüyen aşama. Yalnız paketin kendi sabit adları yazılır."""
    _asama[0] = ad
    _yer.clear()


def yer(**no):
    """Girdide durulan yer. Yalnız sıra numarası alır. Üst sıra değişince alttakiler silinir."""
    adlar = ("dosya", "sayfa", "satir", "sutun")
    for ad in adlar[min(map(adlar.index, no)):]:
        _yer.pop(ad, None)
    _yer.update({ad: int(v) for ad, v in no.items() if int(v) <= 1_048_576})  # Excel'in satır sınırı. Daha uzun sayı sıra değildir, kimlik veya telefon olabilir.


def konumlar(hata):
    """Paket içindeki çağrı zinciri, dosya adı ve satır. Yol yazılmaz, paket dışındaki dosyalar atlanır."""
    adlar, zincir, h, gorulen = {p.name for p in ROOT.glob("*.py")}, [], hata, set()
    while h is not None and id(h) not in gorulen:
        gorulen.add(id(h))
        for k in traceback.extract_tb(h.__traceback__):
            if Path(k.filename).resolve().parent == ROOT:
                zincir.append((Path(k.filename).name, k.lineno))
        # İşçiden gelen hatanın izi yalnız metindir. İçinden sadece paket dosyalarının adı ve satırı alınır.
        if type(h).__name__ == "_RemoteTraceback":
            zincir += [(ad, int(no)) for ad, no in re.findall(r'[\\/]([A-Za-z_]+\.py)", line (\d+)', str(h)) if ad in adlar]
        h = h.__cause__ or (None if h.__suppress_context__ else h.__context__)
    return list(dict.fromkeys(zincir))[-6:]


def satirli_mi(metin):
    """reader.py iletisi mi: sabit metnin arasında yalnız sıra numarası veya o dosyanın kendi sözü var. Başka modülün biçimlendirilmiş iletisi kimlik taşıyabilir."""
    from reader import COLUMNS
    agac = ast.parse((ROOT / "reader.py").read_bytes())
    sozler = {s for x in ast.walk(agac) if isinstance(x, ast.Constant) and isinstance(x.value, str) for s in x.value.split() if s.isalpha()}
    deger = r"(?:\d{1,7}|" + "|".join(sorted(sozler, key=len, reverse=True)) + ")"
    kalip = ("".join(re.escape(p.value) if isinstance(p, ast.Constant) else deger for p in x.values) for x in ast.walk(agac) if isinstance(x, ast.JoinedStr))
    return metin == "BAŞLIK · " + " | ".join(COLUMNS) or any(re.fullmatch(k, metin) for k in kalip)


def sabit_ileti(hata, zincir):
    """İleti, zincirdeki dosyalardan birinde aynen yazılı sabit metinse döner. Biçimlendirilmiş ileti girdi taşıyabilir, yazılmaz. Yalnız reader.py'nin satır numaralı iletileri ayrıdır."""
    metin = str(hata.args[0]) if isinstance(hata, ValueError) and len(hata.args) == 1 and type(hata.args[0]) is str else None
    if not metin:
        return None
    for ad in {ad for ad, _ in zincir}:
        try:
            agac = ast.parse((ROOT / ad).read_bytes())
        except (OSError, SyntaxError, ValueError):
            continue
        if any(isinstance(x, ast.Constant) and x.value == metin for x in ast.walk(agac)):
            return metin
    return metin if any(ad == "reader.py" for ad, _ in zincir) and satirli_mi(metin) else None


def tani(hata, args, surum):
    """Güvenli tanı kaydı. args'tan yalnız bilinen komut adı ve seçenek adları alınır, değerleri alınmaz."""
    ad, yardim = next(((ad, yardim) for tur, ad, yardim in SINIF if isinstance(hata, tur)), ("DIGER", "Beklenmeyen hata."))
    from onay import OnayHatasi
    zincir, onay = konumlar(hata), isinstance(hata, OnayHatasi)
    kaynak = (ROOT / "lab.py").read_text(encoding="utf-8") + "".join((ROOT / x).read_text(encoding="utf-8") for x in ("comparison.py", "erken_report.py", "firsat.py", "studio.py", "yatirim_report.py"))
    bilinen = lambda x: f'"{x}"' in kaynak or f"'{x}'" in kaynak
    return dict(islem=ISLEM, kod=hata.kod if onay else f"SSP-{_asama[0].upper()}-{ad}", asama=_asama[0], sinif=type(hata).__name__ if type(hata).__module__ in (
        "builtins", "concurrent.futures.process", "json.decoder", "horizon", "onay") else "diğer", neden=str(hata) if onay else sabit_ileti(hata, zincir) or yardim,
        konum=[f"{ad}:{no}" for ad, no in zincir], komut=args[0] if args and re.fullmatch(r"[a-z-]{2,24}", args[0]) and bilinen(args[0]) else None,
        secenekler=sorted({x for x in args if re.fullmatch(r"--[a-z-]{2,24}", x) and bilinen(x)}), surum=surum,
        python=platform.python_version(), sistem=platform.system(), **({"yer": dict(_yer)} if _yer else {}))


def ayir(args):
    """--tani-kaydi YENI_DOSYA seçeneğini ayırır. Döner: kalan komut ve kayıt yolu."""
    args = list(args)
    if SECENEK not in args:
        return args, None
    i = args.index(SECENEK)
    if args.count(SECENEK) > 1 or i + 1 >= len(args) or args[i + 1].startswith("--"):
        raise ValueError("--tani-kaydi için tek bir yeni dosya adı gerekli.")
    return args[:i] + args[i + 2:], args[i + 1]


def yaz(t, yol):
    """Kaydı yalnız kullanıcının verdiği, daha önce olmayan yerel .json dosyasına yazar. Döner: yazıldı mı."""
    from comparison import local_path
    try:
        p = local_path(yol)
        if p.suffix.lower() != ".json":
            return False
        with p.open("x", encoding="utf-8", newline="\n") as d:
            d.write(json.dumps(dict(t, zaman=datetime.now(timezone.utc).isoformat(timespec="seconds")), ensure_ascii=False, indent=1) + "\n")
        return True
    except (OSError, ValueError):
        return False


def metin(t, kayit):
    """stderr'e yazılan özet. kayit: None (istenmedi), True (yazıldı) veya False (yazılamadı)."""
    satir = [f"Neden: {t['neden']}"] if t["neden"] else []
    if t.get("yer"):
        satir.append("Yer: " + ", ".join(f"{v}. {dict(satir='satır', sutun='sütun').get(k, k)}" for k, v in t["yer"].items()))
    satir.append(f"Tanı: {t['kod']} · aşama {t['asama']} · sınıf {t['sinif']} · işlem {t['islem']}" + (f" · konum {' > '.join(t['konum'])}" if t["konum"] else ""))
    satir.append({None: "Aynı tanıyı dosyaya almak için komuta --tani-kaydi YENI_DOSYA.json ekleyin. Girdi, yol ve seçenek değeri yazılmaz.",
                  True: "Tanı kaydı verdiğiniz dosyaya yazıldı.", False: "Tanı kaydı yazılamadı. Yeni bir yerel .json adı verin."}[kayit])
    return "\n".join(satir)


def rapor(hata, args, surum, kayit=None, yerel=False):
    """Döner: çıkış kodu, stderr metni ve hata kodu. Yalnız yerel kipte metin yalnız koddur. İstenen tanı dosyası burada yazılır."""
    if isinstance(hata, KeyboardInterrupt):
        kod = f"SSP-{_asama[0].upper()}-KESILDI"
        return 130, kod + "\n" if yerel else "İşlem kullanıcı tarafından durduruldu.\n", kod
    t = tani(hata, args, surum)
    ozet = metin(t, None if kayit is None else yaz(t, kayit))
    ilk = ("İsteğe bağlı paket eksik. Belge ve çözücü bağımlılıkları için references/yenilikler.md dosyasını denetleyin." if isinstance(hata, ImportError) else
           "İşlem durdu." if t["kod"].startswith("SSP-ONAY-") else
           "İşlem durdu. " + ("Girdi, paket veya çıktı adını doğrulayın." if type(hata) != ValueError else "Komutun birimlerini, yetkiyi, dosya türünü ve alanları doğrulayın."))
    return 2 if isinstance(hata, ESKI) else 1, t["kod"] + "\n" if yerel else ilk + "\n" + ozet + "\n", t["kod"]

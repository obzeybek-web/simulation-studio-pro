"""Benzetim sonuçlarının yerel önbelleği. Yalnız kullanıcının komutta yazdığı klasöre yazar, başka hiçbir yere iz bırakmaz.

Anahtar, sonucu etkileyen her şeyin özetidir: motor kodu, Python sürümü, fiziksel girdi, koşul, tohum ve tekrar. Tutar, bütçe, eşik,
iskonto ve adlar benzetimi değiştirmez, bu yüzden anahtarda yoktur ve değişince hesap yinelenmez. Dosyalar JSON'dur, kod çalıştırmaz.
Okunan dosyanın içerik özeti ve biçimi denetlenir. Uymayan dosya yok sayılır ve o iş baştan hesaplanır. Özet imza değildir: dosyayı bilerek
değiştiren biri özeti de değiştirebilir. Bu yüzden her koşuda rastgele seçilen kayıtlar baştan hesaplanıp karşılaştırılır (kip.py) ve
yatirim-dogrula önbelleği hiç okumaz.
"""
import hashlib
import json
import os
from pathlib import Path
import platform
import re

from horizon import gerekli
from site_plan import digest

SEMA = "yatirim-onbellek-1"
ISARET = "onbellek.json"
AZAMI_BAYT = 512 * 1024 * 1024  # Dolunca yeni kayıt yazılmaz. Eski kayıt sessizce silinmez.
AZAMI_DOSYA = 32 * 1024 * 1024
AD = re.compile(r"(dugum|is)-[0-9a-f]{32}\.json")
ROOT = Path(__file__).resolve().parent
MOTOR = ("aralik.py", "filo.py", "gecmis.py", "horizon.py", "rams.py", "rota.py", "site_plan.py", "yatirim.py")  # yatirim.py ve içe aktardığı bütün yerel dosyalar.
DISI = ("para", "fiyat_yili", "iskonto_bp", "tohum", "tekrar", "teyit", "duyarlilik", "butce", "hizmet", "maliyet")


def motor_ozeti():
    """Benzetimi üreten dosyaların ve yorumlayıcının özeti. Rapor, sayfa ve belge dosyaları burada yoktur."""
    return digest(dict(kod={ad: hashlib.sha256((ROOT / ad).read_bytes()).hexdigest() for ad in MOTOR},
                       python=[platform.python_implementation(), platform.python_version()]))


def fizik(veri):
    """Girdinin benzetimi etkileyen bölümü. Çıkarılan alanlar tek tek yazılıdır, tanınmayan her alan anahtarda kalır.

    Metin olarak döner: sözlüklerin yazılış sırası da anahtarın parçasıdır, çünkü işlemlerin sırası çekim sırasını belirler.
    """
    sil = lambda x, *adlar: {k: v for k, v in x.items() if k not in adlar}
    adsiz = lambda liste, *adlar: None if liste is None else [sil(x, "ad", *adlar) for x in liste]
    v = sil(veri, *DISI)
    v["rutinler"] = {k: sil(x, "ad") for k, x in v["rutinler"].items()}
    for ad in ("turler", "gorevler", "hatlar", "ekipler", "gunluk_olay"):
        v[ad] = adsiz(v[ad])
    for ad in ("atolye", "stres"):
        v[ad] = sil(v[ad], "ad")
    v["yeniden_dagitim"] = sil(v["yeniden_dagitim"], "ad", "kisa", "yillik_gider")
    v["yatirimlar"] = [dict(sil(x, "ad", "kisa", "tutar", "yillik_gider"), hatlar=adsiz(x["hatlar"]), ekipler=adsiz(x["ekipler"])) for x in v["yatirimlar"]]
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


def kodla(x):
    """Demet ve tam sayı anahtarlı sözlük JSON'dan aynen geri gelsin."""
    if isinstance(x, tuple):
        return {"t": [kodla(v) for v in x]}
    if isinstance(x, dict):
        return {"d": [[kodla(k), kodla(v)] for k, v in x.items()]}
    if isinstance(x, list):
        return [kodla(v) for v in x]
    if x is None or type(x) in (int, float, str, bool):
        return x
    raise TypeError("Önbelleğe yazılamayan tür.")


def coz(x):
    if type(x) is list:
        return [coz(v) for v in x]
    if type(x) is dict:
        (tur, icerik), = x.items()
        if tur == "t":
            return tuple(coz(v) for v in icerik)
        if tur == "d":
            return {coz(k): coz(v) for k, v in icerik}
        raise ValueError("Önbellek kodlaması tanınmıyor.")
    return x


class Onbellek:
    def __init__(self, klasor, veri):
        """klasor yeni, boş veya daha önce bu komutun açtığı bir klasör olmalıdır. Başka dosyaların arasına yazılmaz."""
        self.yol, isaret = Path(klasor), json.dumps(dict(sema=SEMA)) + "\n"
        gerekli(self.yol.is_dir() or self.yol.parent.is_dir() and not self.yol.exists(), "Önbellek klasörünün üst klasörü yok.")
        self.yol.mkdir(exist_ok=True)
        adlar = [p.name for p in self.yol.iterdir()]
        if adlar:
            gerekli(ISARET in adlar and (self.yol / ISARET).read_text(encoding="utf-8") == isaret, "Bu klasör bir önbellek klasörü değil. Yeni veya boş bir klasör seçin.")
        else:
            (self.yol / ISARET).write_text(isaret, encoding="utf-8", newline="\n")
        self.temel = dict(sema=SEMA, motor=motor_ozeti(), fizik=fizik(veri))
        self.bayt = sum(p.stat().st_size for p in self.yol.iterdir() if AD.fullmatch(p.name))
        self.okur = True
        self.sayac = dict(okunan=0, yazilan=0, bozuk=0, uyusmayan=0, yoklanan=0, dolu=False)

    def anahtar(self, tur, *kim):
        return tur, digest(dict(self.temel, tur=tur, kim=json.dumps(kodla(kim), ensure_ascii=False, separators=(",", ":"))))[:32]

    def dosya(self, anahtar):
        return self.yol / f"{anahtar[0]}-{anahtar[1]}.json"

    def oku(self, anahtar):
        """Kayıt yoksa, bozuksa veya başka bir anahtarınsa None. Şüpheli dosya hiçbir zaman kullanılmaz."""
        p = self.dosya(anahtar)
        if not self.okur or not p.is_file():
            return None
        try:
            gerekli(not p.is_symlink() and p.stat().st_size <= AZAMI_DOSYA, "Önbellek dosyası kabul edilmedi.")
            v = json.loads(p.read_bytes())
            gerekli(set(v) == {"anahtar", "ozet", "icerik"} and v["anahtar"] == list(anahtar) and v["ozet"] == digest(v["icerik"]), "Önbellek dosyası uymuyor.")
            icerik = coz(v["icerik"])
        except (OSError, ValueError, TypeError, KeyError, RecursionError):
            self.sayac["bozuk"] += 1
            return None
        self.sayac["okunan"] += 1
        return icerik

    def yaz(self, anahtar, icerik):
        ham = kodla(icerik)
        metin = json.dumps(dict(anahtar=list(anahtar), ozet=digest(ham), icerik=ham), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        p = self.dosya(anahtar)
        eski = p.stat().st_size if p.is_file() else 0
        if len(metin) > AZAMI_DOSYA or self.bayt - eski + len(metin) > AZAMI_BAYT:
            self.sayac["dolu"] = True
            return
        gecici = p.with_suffix(f".{os.getpid()}.tmp")
        gecici.write_bytes(metin)
        os.replace(gecici, p)  # Yarım kalan yazım okunabilir bir dosya bırakmaz.
        self.bayt += len(metin) - eski
        self.sayac["yazilan"] += 1

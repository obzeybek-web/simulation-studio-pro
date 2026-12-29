"""Kullanıcı onayı: pencereden gelen yanıtın denetimi ve yalnız bellekte duran imza.

Onay; dosyaların özetlerine, verildikleri sıraya, yanıta ve zamana bağlıdır. Biri değişirse hesap başlamaz.
Anahtar her süreçte yeniden üretilir. Diske, ekrana veya iletiye anahtar, kod ya da onay kaydı yazılmaz, onay komutla birlikte biter.
"""
from dataclasses import dataclass, field
import hashlib
import hmac
import json
import secrets
import time

ROLLER = ("gelis", "basla", "bitis", "siparis", "teslim", "soz", "ariza", "donus", "sure", "miktar", "stok", "giren", "cikan", "kaynak", "duzey")
BELIRSIZ = ("tarih", "ondalik", "sure")
ALANLAR = dict(kip=str, roller=dict, supheli=dict, tarih=dict, ondalik=dict, sure=dict, goster=list)
OMUR, ILERI = 24 * 3600, 5 * 60  # Saniye: onayın ömrü ve saat kayması payı.
ILETI = {
    "SSP-ONAY-RET": "Onay verilmedi. Hesap başlamadı.",
    "SSP-ONAY-SURE": "Onay penceresi 15 dakika yanıtsız kaldı. Hesap başlamadı, komutu yineleyin.",
    "SSP-ONAY-PENCERE": "Onay penceresi açılamadı. Komutu bu bilgisayarın masaüstü oturumunda çalıştırın.",
    "SSP-ONAY-EKSIK": "Onay yanıtı eksik veya geçersiz. Hesap başlamadı.",
    "SSP-ONAY-GECERSIZ": "Onay bu dosyalar için geçerli değil. Hesap başlamadı, komutu yineleyin.",
    "SSP-ONAY-SECENEK": "Onay komut satırından verilmez. Seçeneği kaldırın, onay açılan pencereden alınır.",
    "SSP-ONAY-GEREKLI": "Kullanıcı dosyası için onay gerekli. Komutu lab.py ile çalıştırın.",
}
_ANAHTAR = secrets.token_bytes(32)


class OnayHatasi(ValueError):
    """Yalnız kodla kurulur. İletisi sabittir, girdi taşımaz."""
    def __init__(self, kod):
        super().__init__(ILETI[kod])
        self.kod = kod


@dataclass(frozen=True)
class Onay:
    izler: tuple
    yanit: str = field(repr=False)  # Sıralı JSON
    zaman: float
    imza: str = field(repr=False)


def sart(ok):
    if not ok:
        raise OnayHatasi("SSP-ONAY-EKSIK")


def sutunlar(taslak):
    return {s["yer"]: s for t in taslak["tablolar"] for s in t["sutunlar"]}


def ilk_durum(taslak):
    """Pencerenin başlangıç hâli. Şüpheli sütunun kararı boştur, kullanıcı vermeden denetimden geçmez."""
    y = dict(kip="yerel" if taslak["yerel_sabit"] else "paylas", roller={}, supheli={}, tarih={}, ondalik={}, sure={}, goster=[])
    for yer, s in sutunlar(taslak).items():
        y["roller"][yer] = "oneri"
        if s["belirsiz"] and s.get("belirsiz_oneri") in s["belirsiz_secenekler"]:  # Komut satırındaki öneri, yoksa boş kalır.
            y[s["belirsiz"]][yer] = s["belirsiz_oneri"]
    return y


def denetle(taslak, yanit):
    """Yanıtın denetlenmiş kopyasını döner. Taslakta sorulmayan veya sunulmayan hiçbir şey kabul edilmez."""
    try:
        y = json.loads(json.dumps(yanit))  # Yalnız düz JSON türleri kalır, çağıranın sonraki değişikliği yanıta geçmez.
    except (TypeError, ValueError, RecursionError):
        raise OnayHatasi("SSP-ONAY-EKSIK") from None
    kolon, gorev = sutunlar(taslak), taslak["komut"] != "firsat"
    sart(type(y) is dict and y.keys() == ALANLAR.keys() and all(type(y[a]) is tur for a, tur in ALANLAR.items()))
    sart(y["kip"] in ("paylas", "yerel"))
    sart(all(y[a].keys() <= kolon.keys() for a in ("roller", "supheli", *BELIRSIZ)))
    for yer, s in kolon.items():
        rol = y["roller"].get(yer, "kullanma")
        sart(rol in ("oneri", "kullanma") or rol in ROLLER and not s["kisisel"])
        if yer in y["supheli"]:
            sart(s["supheli"] and y["supheli"][yer] in s["secenekler"])
        else:
            sart(not s["supheli"] or s["kisisel"] or rol == "kullanma")
        sart(not gorev or rol == "oneri" and y["supheli"].get(yer) != "kullanma")  # Görev planının bütün sütunları gereklidir.
        for alan in BELIRSIZ:
            sart(yer not in y[alan] or s["belirsiz"] == alan and y[alan][yer] in s["belirsiz_secenekler"])
    for ad in y["goster"]:
        s = kolon.get(ad) if type(ad) is str else None
        sart(ad in taslak["goster_ek"] or s and s["goster"] and not s["kisisel"])
    if taslak["yerel_sabit"]:
        y["kip"] = "yerel"
    return y


def imzala(izler, yanit, zaman):
    return hmac.new(_ANAHTAR, json.dumps([izler, yanit, zaman]).encode(), hashlib.sha256).hexdigest()


def ver(taslak, yanit):
    izler, metin, zaman = tuple(taslak["izler"]), json.dumps(denetle(taslak, yanit), ensure_ascii=False, sort_keys=True), time.time()
    return Onay(izler, metin, zaman, imzala(izler, metin, zaman))


def gecerli(o, izler, simdi):
    try:
        return (type(o) is Onay and hmac.compare_digest(o.imza, imzala(o.izler, o.yanit, o.zaman))
                and -ILERI <= (time.time() if simdi is None else simdi) - o.zaman <= OMUR
                and isinstance(izler, (list, tuple)) and list(izler) == list(o.izler))
    except Exception:  # Bozuk nesne ret sayılır, ayrıntısı dışarı çıkmaz.
        return False


def dogrula(o, izler, simdi=None):
    """Onay bu süreçte, bu dosyalar için ve son 24 saatte verilmişse yanıtı döner. simdi epoch saniyedir."""
    if not gecerli(o, izler, simdi):
        raise OnayHatasi("SSP-ONAY-GECERSIZ")
    return json.loads(o.yanit)

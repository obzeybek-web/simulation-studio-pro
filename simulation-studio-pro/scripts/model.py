"""`model` ve `model-denetle` komutları: taslağı okur, onaya sunar, koşar ve takma adla yazar.

Taslağı yapay zekâ yazar, sayılarını dil.taslak_denetle soruyla karşılaştırır, birim ve anlam yanlışını kullanıcı pencerede görür.
Hesap yalnız ic.calistir'in aldığı onayla başlar. Kullanıcının yazdığı ad, söz ve neden yalnız pencerede ve yerel dosyada görünür.
"""
from pathlib import Path
from types import SimpleNamespace

import aralik
import dil
import hizli
import kapi
import lab
import motor
import onay
import reader
from comparison import local_path
from reader import check

ORNEK = "examples/model.json"
YUK, IZ = 5_000_000, 50  # Koşudaki en çok beklenen geliş, çıktıdaki en çok iz satırı.
SINIR = ("Sonuç yalnız onaylanan modele aittir, sahadaki ölçümün yerine geçmez. Rastgele modelde aralıklar yalnız tekrar sayısından gelen "
         "%95 belirsizliği gösterir, girdilerin doğruluğunu göstermez.")
UYARI = "Karar açık. Daha iyi olabilecek bir seçenekte koşullar belirsiz kaldı."
METIN = ("ad", "soru", "soz", "neden")  # Taslakta kullanıcının sözünü taşıyan alanlar.


# --- Hazırlık ---

def ayikla(args):
    """Seçenekleri tam adıyla okur. Kısaltma, yineleme ve bilinmeyen seçenek reddedilir."""
    lab.onay_secenegi_yok(args)
    bayraklar, degerli = ("--yerel-izin",), ("--dosya",)
    if args[0] in ("model", "canli", "eniyi"):
        bayraklar, degerli = (*bayraklar, "--ornek", lab.YEREL), (*degerli, "--cikti")
    s, kalan = {}, iter(args[1:])
    for ad in kalan:
        check(ad in bayraklar or ad in degerli, "Bilinmeyen seçenek. Tam seçenek adını yazın.")
        check(ad not in s, "Seçenek yinelenmiş.")
        s[ad] = True if ad in bayraklar else next(kalan, "")
        check(s[ad] is True or s[ad] and not s[ad].startswith("--"), "Seçeneğin değeri eksik.")
    if "--ornek" in s:
        check("--dosya" not in s and "--yerel-izin" not in s, "Örnek kendi dosyasıyla çalışır, --dosya verilmez.")
    else:
        check("--dosya" in s, "Taslak için --dosya gerekli.")
        check("--yerel-izin" in s, "İZİN · Dosyayı yerelde okumak için --yerel-izin gerekli.")
    return s


def ortalama(d):
    """Dağılımın ortalaması."""
    ad = d["dagilim"]
    if ad == "duzgun":
        return (d["alt"] + d["ust"]) / 2
    if ad == "ucgen":
        return (d["alt"] + d["tepe"] + d["ust"]) / 3
    return d["deger"] if ad == "sabit" else d["ortalama"]


def yuk(m):
    """Bütün tekrar ve seçeneklerde beklenen geliş sayısı."""
    gelis = sum(m["ufuk"] / ortalama(t["gelis"]) for t in m["turler"] if t["gelis"]) + len(m["isler"] or [])
    return gelis * m["tekrar"] * (len(m["karar"]["secenekler"]) if m["karar"] else 1)


def varsayilan(m, alan):
    """Varsayılan alanın okunur hâli. Varsayılabilen iki alan vardır: ufuk ve karar seçeneği."""
    if alan == "/ufuk":
        return "koşu süresi " + ("verilmedi, son iş bitince durur" if m["ufuk"] is None else f"{dil._yaz(m['ufuk'])} dakika")
    sira = int(alan.rpartition("/")[2])
    deger = m["karar"]["secenekler"][sira]
    return f"{sira + 1}. seçenek, " + (dil.KURALLAR[deger] if m["karar"]["alan"] == "kural" else f"{dil._yaz(deger)} adet")


def okuma(t):
    """Pencerede görünen bütün satırlar, gerçek adlarla."""
    m = t["model"]
    return [*dil.oku(m), *(f"Varsayım: {varsayilan(m, v['alan'])}. Neden: {v['neden']}" for v in t["varsayim"]),
            *(f"Kullanılmayan sayı: “{k['soz']}”. Neden: {k['neden']}" for k in t["kullanilmayan"])]


def hazirla(args):
    """Seçenekleri ve taslağı bir kez okur, hesap yapmaz. taslak doluysa hesap için onay gerekir. model-denetle hesap yapmadığı için onay istemez."""
    import studio
    komut, s = args[0], ayikla(args)
    path = lab.ROOT / ORNEK if "--ornek" in s else local_path(s["--dosya"])
    raw = reader.oku(path, True)
    iz, t = studio.sha(raw), reader.json_oku(raw)
    denetim = dil.taslak_denetle(t)
    secenek = SimpleNamespace(out=Path(s["--cikti"]) if "--cikti" in s else None, local=lab.YEREL in s)
    h = dict(komut=komut, args=secenek, izler=[iz], yerlesik="--ornek" in s and studio.yerlesik(ORNEK, iz), taslak=None, path=path, icerik=t, denetim=denetim)
    if komut == "model-denetle":
        return h
    check(denetim["durum"] == "hazir", "MODEL · Taslak koşmaya hazır değil. model-denetle ile eksikleri görün.")
    check(yuk(t["model"]) <= YUK, "MODEL · Koşu çok büyük. Ufku, tekrarı veya seçenek sayısını azaltın.")
    if not h["yerlesik"]:
        h["taslak"] = dict(komut=komut, izler=[iz], yerel_sabit=secenek.local, yerel_klasor=str(secenek.out or studio.yerel_klasor()),
                           goster_ek=[], tablolar=[], okuma=okuma(t))
    return h


# --- Hesap ---

def hesapla(h, o=None):
    """Ham sonuç: motor.sonuc'un alanları, yanında gerçek adlı model ve okuması. Kullanıcı dosyasında o, bu dosya için bu süreçte verilmiş onaydır."""
    if h["komut"] == "model-denetle":
        return dict(h["denetim"], okuma=takma_okuma(h))
    if h["taslak"] is not None:
        onay.dogrula(o, h["izler"])
    m = h["icerik"]["model"]
    sonuc = motor.sonuc(m)
    hizli.tanik_model(m)
    return dict(model=m, okuma=okuma(h["icerik"]), varsayim=h["denetim"]["varsayim"], **sonuc)


# --- Çıkış ---

def takma(h):
    """Adları yazılabilen model. Yalnız değişmemiş yerleşik örneğin kendi adları görünür."""
    return h["icerik"]["model"] if h["yerlesik"] else dil.takmali(h["icerik"]["model"])


def _cok_basamak(x):
    """Altıdan çok anlamlı basamak ya da yazımında telefon uzunluğunda (on) rakam."""
    if type(x) not in (int, float):
        return False
    # Hesap tam sayıyı ondalığa çevirebilir: 532123000 çıktıda 532123000.0 olur. İkisi aynı kararı alır.
    rakam = "".join(c for c in repr(float(x) if abs(x) < 1e16 else x).lower().partition("e")[0] if c.isdigit())
    return len(rakam.strip("0")) > 6 or len(rakam.lstrip("0")) > 9


def asiri(taslak):
    """isinma ya da varsayim'da /ufuk varken ufuk altıdan çok anlamlı basamak taşıyor mu."""
    if type(taslak) is not dict or type(taslak.get("model")) is not dict:
        return False
    m = taslak["model"]
    varsayim_ufuk = any(type(v) is dict and v.get("alan") == "/ufuk" for v in taslak.get("varsayim") or ())
    return _cok_basamak(m.get("isinma")) or varsayim_ufuk and _cok_basamak(m.get("ufuk"))


def takma_okuma(h):
    """Modelin takma adlı okuması. Model yoksa veya geçersizse boştur. Soruda kişisel numara varken bir sayının kaynağı doğrulanmadıysa da boştur, o sayı numaradan gelmiş olabilir."""
    kodlar = {x["kod"] for x in h["denetim"]["hatalar"]}
    if h["denetim"]["durum"] == "eksik" or kodlar & {"SEMA", "MODEL"} or kodlar & {"HESAP", "DAYANAK-YOK", "VARSAYIM"} and kapi.numara_yerleri(h["icerik"]["soru"]) or asiri(h["icerik"]):
        return []
    m = takma(h)
    cumleler = [kapi.Okuma(c) for c in dil.oku(m)]
    sayilar = {dil._yaz(x) for yol, x in dil._yapraklar(m) if type(x) in (int, float) and yol != "/tohum"}  # Tohum okumada yazılmaz, on bir haneli olabilir.
    for c in cumleler:
        c.sayilar = sayilar
    return cumleler


def belirsiz_adaylar(m, neden, no, secenekler):
    """Önerilen dışında koşulları belirsiz kalmış, daha iyi olabilecek 1'den başlayan seçenek numaraları."""
    if neden != "secildi" or no is None:
        return []
    karar, amac = m.get("karar") or {}, m.get("amac") or {}
    olcu = amac.get("olcu") or {}
    adet = (karar.get("alan") == "adet" and olcu.get("ad") == "kaynak_adedi"
            and olcu.get("kaynak") == karar.get("kaynak"))
    yon = 1 if amac.get("yon") == "kucult" else -1
    secilen = secenekler[no - 1]["deger"]
    return [i for i, diger in enumerate(secenekler, 1)
            if i != no and "belirsiz" in diger.get("kisitlar", ()) and "saglamaz" not in diger.get("kisitlar", ())
            and (not adet or yon * diger["deger"] < yon * secilen)]


def tablo(ham, m, en_cok=None):
    """Sonucun yazılan hâli. Adlar m'den gelir: çıkışta takma adlı model, yerel raporda gerçek model."""
    y, asil = aralik.yuvarla, ham["model"]
    adlar = {alan: {a["ad"]: b["ad"] for a, b in zip(asil[liste] or [], m[liste] or [])} for alan, liste in (("is", "isler"), ("tur", "turler"), ("kaynak", "kaynaklar"))}
    iz, fark = ham["iz"] or [], ham["fark"]
    satirlar = [{k: adlar[k].get(v) if k in adlar else y(v) if type(v) in (int, float) else v for k, v in s.items()} for s in iz[:en_cok]]
    no = None if ham["oneri"] is None else ham["oneri"] + 1
    oneri = dict(no=no, neden=ham["neden"],
                 fark=fark and dict(rakip=fark["rakip"] + 1, ort=y(fark["ort"]), aralik=y(fark["aralik"]), kesin=fark["kesin"]))
    aday = belirsiz_adaylar(asil, ham["neden"], no, ham["secenekler"])
    if aday:
        oneri["belirsiz"] = aday
        oneri["uyari"] = UYARI
    return dict(belirli=ham["belirli"], varsayim=ham["varsayim"],
                secenekler=[dict(no=sira, deger=s["deger"], kisitlar=s["kisitlar"],
                                 olculer=[dict(o, ort=y(x["ort"]), aralik=y(x["aralik"])) for o, x in zip(m["olculer"], s["olculer"])])
                            for sira, s in enumerate(ham["secenekler"], 1)],
                oneri=oneri,
                iz=satirlar, iz_kalan=len(iz) - len(satirlar), sinir=SINIR)


def cikis(komut, ham, h, yanit=None):
    """Ekrana ve model.json'a yazılan yapı. Kullanıcı metni taşıyan alan yoktur."""
    if komut == "model-denetle":
        return dict(sema="model-denetim-1", komut=komut, **ham)
    check(not asiri(h["icerik"]), "MODEL · Sonuçta gizlenmesi gereken bir değer olabilir. Sonuç yazılmadı.")
    return dict(sema="model-sonuc-1", komut=komut, okuma=takma_okuma(h), **tablo(ham, takma(h), IZ))


def belge(ham):
    """Yerel raporun gerçek adlı içeriği."""
    return dict(okuma=ham["okuma"], **tablo(ham, ham["model"]))


def metinler(x):
    """Taslaktaki kullanıcı sözleri ve alan adları, biçimi bozuk olsa da."""
    kalan = [x]
    while kalan:  # Özyineleme yok: çok derin bozuk taslak da okunur.
        x = kalan.pop()
        if type(x) is dict:
            yield from x
            yield from (x[k] for k in METIN if type(x.get(k)) is str)
            kalan += x.values()
        elif type(x) is list:
            kalan += x


def gizli(h, yanit=None):
    """kapi.son için ham metinler. Paketin veya takma adlı okumanın kendi sözüyle aynı olan metin ("10 dakika") verilmez, yoksa çıktı kullanıcının sözüne göre değişirdi. Numara taşıyan söz her durumda verilir."""
    if h["yerlesik"]:
        return []
    adlar = [*metinler(h["icerik"])]
    for p in (h["path"], h["args"].out):
        adlar += [str(p), p.as_posix(), p.name, p.stem] if p else []
    paket = ("\n".join(takma_okuma(h)), *kapi._kaynak())
    return [x for x in dict.fromkeys(adlar) if len(x.strip()) >= 5 and (kapi.numaralar([x]) or not any(x.strip() in k for k in paket))]


def run(args):
    """Yerleşik örnekte ve model-denetle'de ham kayıt. Kullanıcı taslağında hesap başlamaz, onay iç bölümden alınır."""
    h = hazirla(args)
    if h["taslak"] is not None:
        raise onay.OnayHatasi("SSP-ONAY-GEREKLI")
    return hesapla(h)

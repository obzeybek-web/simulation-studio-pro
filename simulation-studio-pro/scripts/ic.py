"""İç bölüm: kapsamdaki bütün komutların tek yolu. Hazırlık, onay, hesap, çıkış kapısı ve dosya yazımı bu sırayla koşar.

Ekrana yazmaz ve istisna fırlatmaz, her durum Sonuc olur. Yazdırmak lab.yazdir'in işidir. Onay yalnız pencereden veya çağıranın verdiği işlevden gelir. Bunu değiştiren seçenek, ortam değişkeni veya dosya yoktur."""
from contextlib import contextmanager, redirect_stderr
import copy
from dataclasses import dataclass, field
import html
import io
import json
import os
from pathlib import Path
import warnings

import hizli
import kapi
import lab
import model
import onay
import pencere
import tani
from comparison import local_path
from reader import check

ATOLYE = ("atolye-form", "atolye", "atolye-sina", "karne")


@dataclass
class Sonuc:
    kod: int = 0
    ekran: str = ""
    hata: str = ""
    yapi: dict | None = None
    hesap: dict | None = None  # Kapıdan önceki ham sonuç. Hiçbir çıkışa yazılmaz.
    taslak: dict | None = None
    onay_ekrani: int = 0
    dosyalar: list = field(default_factory=list)
    hata_kodu: str | None = None


@contextmanager
def sessiz():
    """Kitaplık ve uyarı yazıları ekrana çıkmaz. İşçi süreç stderr'i sys.stderr'den değil 2 numaralı tanıtıcıdan alır, o da kapatılır."""
    try:
        eski = os.dup(2)
    except OSError:  # Konsolsuz süreçte tanıtıcı yoktur.
        eski = None
    try:
        if eski is not None:
            bos = os.open(os.devnull, os.O_WRONLY)
            os.dup2(bos, 2)
            os.close(bos)
        with warnings.catch_warnings(), redirect_stderr(io.StringIO()):
            warnings.simplefilter("ignore")
            yield
    finally:
        if eski is not None:
            os.dup2(eski, 2)
            os.close(eski)


def govde(x):
    """Ham sonucun iç içe HTML tablosu. Bütün metinler kaçışlıdır."""
    if isinstance(x, dict):
        return "<table>" + "".join(f"<tr><th>{html.escape(str(k).replace('_', ' '))}</th><td>{govde(v)}</td></tr>" for k, v in x.items()) + "</table>"
    if isinstance(x, (list, tuple)):
        if x and all(isinstance(y, dict) for y in x):
            alanlar = list(dict.fromkeys(k for y in x for k in y))
            return ("<table><tr>" + "".join(f"<th>{html.escape(str(k).replace('_', ' '))}</th>" for k in alanlar) + "</tr>"
                    + "".join("<tr>" + "".join(f"<td>{govde(y[k]) if k in y else ''}</td>" for k in alanlar) + "</tr>" for y in x) + "</table>")
        return "<ul>" + "".join(f"<li>{govde(y)}</li>" for y in x) + "</ul>" if x else "yok"
    return "yok" if x is None else "evet" if x is True else "hayır" if x is False else html.escape(str(x))


def yerel_dosyalar(komut, ham):
    """Yalnız yerel kipin iki dosyası: tam ham sonuç ve okunur sayfası."""
    if komut in ATOLYE:
        import atolye_komut
        ozet = atolye_komut.belge(ham)
    else:
        ozet = dict(ham["kisa"], ozetler=ham["ozetler"]) if komut == "firsat" else model.belge(ham) if komut in ("model", "canli") else ham
    sayfa = ('<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
             "<title>Yerel rapor</title><style>body{font:15px/1.5 system-ui,sans-serif;margin:2rem;color:#1d2329;background:#fff}table{border-collapse:collapse}"
             "th,td{border:1px solid #cbd2d9;padding:.3rem .6rem;text-align:left;vertical-align:top}th{background:#f1f4f6}ul{margin:0;padding-left:1.2rem}</style></head>"
             f"<body><h1>Yerel rapor · {komut}</h1><p>Bu dosya gerçek ad ve değer taşıyabilir, paylaşmayın.</p>{govde(ozet)}</body></html>\n")
    return {"rapor.yerel.html": sayfa, "sonuc.yerel.json": json.dumps(dict(sema="yerel-1", komut=komut, sonuc=ham), ensure_ascii=False, allow_nan=False, indent=1) + "\n"}


def yaz(klasor, metinler):
    """Dosyaları yeni klasöre tek adımda koyar. Döner: tam yollar."""
    from yatirim_report import klasor_yaz
    tani.asama("yazma")
    klasor = Path(klasor).absolute()
    klasor.parent.mkdir(parents=True, exist_ok=True)
    klasor_yaz(klasor, {ad: metin.encode("utf-8") for ad, metin in metinler.items()})
    return [str(klasor / ad) for ad in metinler]


def yazilanlar(h, ham):
    """Görev komutunun hesap sırasında kendisinin yazdığı dosyalar."""
    if h["komut"] == "atolye-form":
        return [ham["dosya"]]
    if h["komut"] == "atolye" and ham.get("karne"):
        return [str((h["karne_yol"] / f"kestirim-{ham['karne']['no']:04d}{ek}").absolute()) for ek in (".json", ".yerel.json")]
    import studio
    if h["komut"] == "dene":
        return sorted(str(p) for p in Path(ham["rapor"]).absolute().parent.iterdir())
    if h["komut"] == "yuk":
        return [str(h["args"].checkpoint.absolute())]
    return [str(max(studio.izleme(h["args"].folder).absolute().glob("*.json")))] if h["komut"] == "izle" else []


def yurut(args, sor, s, durum, studio_girisi):
    args, durum["kayit"] = tani.ayir(args)
    if args[:1] == [lab.YEREL] and len(args) > 1:
        args = [*args[1:], lab.YEREL]
    if not studio_girisi:
        if not args or args[0].startswith("-"):
            args = ["dene", *args]
        check(args[0] in (*lab.KAPSAM, "yonlendir"), "Geçersiz istek. Komut listesi için lab.py çalıştırın.")
    lab.izinler_tam(args)
    niyet, firsat = None, args[:1] == ["firsat"]
    if args[:1] and args[0] in ATOLYE:
        import atolye_komut as bolum
    elif args[:1] and args[0] in lab.KUTUPHANE:
        import kutuphane as bolum
    elif args[:1] == ["pano"]:
        import pano as bolum
    elif args[:1] == ["canli"]:
        import canli as bolum
    elif args[:1] in (["eniyi"], ["eniyi-denetle"]):
        import eniyi as bolum
    elif firsat or args[:1] in (["model"], ["model-denetle"]):
        import firsat as kesif
        bolum, args = (kesif, args[1:]) if firsat else (model, args)
    else:
        import studio as bolum
        if studio_girisi or args[0] == "form":
            args = lab.studio_secenekleri(args)  # form soruları burada sorulur, bu yüzden ekran daha kapalı değildir.
        else:
            args, niyet = lab.gorev_secenekleri(args)
    with sessiz():
        h = bolum.hazirla(args)
        komut, hedef = h["komut"], h["cikti"] if firsat else h["args"].out

        def hedef_yeni(yazilacak):
            check(not (yazilacak and hedef) or not local_path(hedef).exists(), "Çıktı zaten var. Yeni bir klasör seçin.")
        hedef_yeni(firsat or komut in ("dene", "model", "canli", "eniyi", "pano", "kutuphane-kur", *ATOLYE) or lab.YEREL in args)
        o = yanit = None
        if h["taslak"] is not None:
            tani.asama("onay")
            s.taslak, s.onay_ekrani = h["taslak"], 1
            cevap = (pencere.sor if sor is None else sor)(copy.deepcopy(h["taslak"]))  # Denetim, gösterilen kopyanın değil asıl taslağın üzerinden yapılır.
            if cevap is None:
                raise onay.OnayHatasi("SSP-ONAY-RET")
            if isinstance(cevap, dict) and cevap.get("kip") == "yerel":  # Yanıt aşağıda reddedilse de ekrana yalnız kod yazılır.
                durum["yerel"] = True
            o = onay.ver(h["taslak"], cevap)
            yanit = onay.dogrula(o, h["izler"])
            tani.asama("komut")
        yerel = yanit["kip"] == "yerel" if yanit else lab.YEREL in args
        durum["yerel"] |= yerel
        hedef_yeni(yerel)  # Kip pencerede seçildiyse klasör öbür komutlarda da kullanılır.
        ham = bolum.hesapla(h, o)
        if komut == "kuyruk":
            hizli.tanik_kuyruk(h["model"], ham["options"])  # Fark varsa sonuç yazılmadan durur.
        ham = lab.niyet_ekle(komut, ham, niyet) if niyet else ham
        if komut in lab.KUTUPHANE:
            s.dosyalar = list(h["dosyalar"])
        else:
            s.dosyalar = [] if firsat or komut == "pano" else yazilanlar(h, ham)
        if yerel:
            if komut in ("firsat", "model", "canli", "eniyi", "kesfet", "yuk", "butce", "kuyruk", *ATOLYE):  # dene kendi kaydını yazdı.
                import studio
                dosyalar = yerel_dosyalar(komut, bolum.belge(ham, h) if komut == "eniyi" else ham)
                if komut == "canli":
                    dosyalar["canli.yerel.html"] = bolum.yerel_sayfa(ham)
                elif komut == "eniyi":
                    dosyalar["eniyi.yerel.html"] = bolum.yerel_sayfa(ham, h)
                s.dosyalar += yaz(hedef or (h["taslak"]["yerel_klasor"] if h["taslak"] else studio.yerel_klasor()), dosyalar)
            s.ekran = "bitti\n"
        else:
            if firsat:
                yapi = kapi.son(bolum.cikis(ham, yanit), bolum.gizli(h, yanit))
                ekran = bolum.ekran_kisa(yapi)
            elif komut in ("eniyi", "pano"):
                ekran = bolum.cikis(komut, ham, h, yanit)
            else:
                yapi = bolum.cikis(komut, ham, h, yanit)
                gizli = bolum.gizli(h, yanit) if komut != "yonlendir" else ()  # yonlendir dosya okumaz, yalnız numara ve bağlantı kalıbı aranır.
                ekran = kapi.son(yapi, [x for x in gizli if x != yapi.get("run")])  # Varsayılan kayıt klasörünün adı koşu numarasıdır, kullanıcı metni değildir.
            s.ekran = json.dumps(ekran, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
            s.yapi = json.loads(s.ekran)
            if komut == "canli":
                import studio
                hedef_yol = hedef or (h["taslak"]["yerel_klasor"] if h["taslak"] else studio.yerel_klasor())
                model_json = json.dumps({k: v for k, v in ekran.items() if k not in ("sayfa", "gelecek")}, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
                s.dosyalar += yaz(hedef_yol, {"canli.html": ham["sayfa"], "model.json": model_json})
            elif komut == "eniyi":
                import studio
                hedef_yol = hedef or (h["taslak"]["yerel_klasor"] if h["taslak"] else studio.yerel_klasor())
                s.dosyalar += yaz(hedef_yol, {"eniyi.html": h["sayfa"], "eniyi.json": s.ekran})
            elif hedef and komut in ("firsat", "model", *ATOLYE):
                s.dosyalar += yaz(hedef, {"kesif.md": bolum.belge(yapi), "kesif.json": json.dumps(yapi, ensure_ascii=False, allow_nan=False, indent=1) + "\n"} if firsat else {f"{komut}.json": s.ekran})
        if komut in ("pano", "kutuphane-kur"):
            if komut == "pano" and not yerel:
                dosyalar = h["dosyalar"]
                check(dosyalar["pano.json"] == s.ekran, bolum.GIZLI)
            else:
                dosyalar = bolum.yerel_dosyalar(ham, h)
            s.dosyalar += yaz(hedef, dosyalar)
        s.hesap = ham


def calistir(args, sor=None, *, studio=False):
    """Komutu yürütür. args komut satırındakiyle aynıdır. sor(taslak) yanıtı veya None döner, verilmezse onay penceresi açılır. studio: istek studio.py'den geldi, seçenekler lab denetiminden geçmez. Onay ve kapı aynıdır."""
    s, durum = Sonuc(), dict(yerel=False, kayit=None)
    try:
        args = [str(x) for x in args]
        durum["yerel"] = lab.yerel_istendi(args)
        tani.asama("komut")
        yurut(args, sor, s, durum, studio)
        return s
    except BaseException as hata:  # SystemExit ve Ctrl+C dahil. Hiçbiri iz bırakıp çıkmaz.
        s.ekran, s.yapi, s.hesap = "", None, None
        try:
            s.kod, s.hata, s.hata_kodu = tani.rapor(hata, args, lab.VERSION, durum["kayit"], durum["yerel"])
        except BaseException:  # Tanı yazılırken bellek bitti veya yeniden Ctrl+C geldi.
            s.kod, s.hata_kodu = 130 if isinstance(hata, KeyboardInterrupt) else 1, "SSP-KOMUT-DIGER"
            s.hata = "SSP-KOMUT-DIGER\n" if durum["yerel"] else "İşlem durdu.\n"
        return s

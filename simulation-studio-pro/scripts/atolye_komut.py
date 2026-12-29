"""Atölye ayı komutları: atolye-form, atolye, atolye-sina ve karne.

Seçenekleri ve formu okur, yükü denetler, kullanıcı dosyasında onay taslağını kurar,
hesabı yürütür ve çıkışa yalnız sözleşmede izinli alanları takma adla yazar.
"""
from datetime import date
from functools import lru_cache
import hashlib
import io
import re
from types import SimpleNamespace
import zipfile

import atolye
import atolye_form
import atolye_sina
import kapi
import karne
import lab
import onay
import reader
from comparison import local_path
from reader import check

ORNEK = "examples/atolye.xlsx"
ORNEK_AY = "2026-11"
ORNEK_KESIM = "2026-10-28"
RISKLI_EN_COK = 40
DILIMLER = ("0,0–0,2", "0,2–0,4", "0,4–0,6", "0,6–0,8", "0,8–1,0")
YONTEMLER = ("tur_payi", "tur_hafta_gunu", "gecmis_serviste")
VARSAYIMLAR = (
    "Arıza hızı ay boyunca sabittir.",
    "Yerler, arıza ve bakım arasında geliş sırasıyla dolar.",
    "Planlı bakım takvimdeki saatte gelir.",
    "Tür içindeki araçlar birbirinin yerine geçer.",
    "Kesimden sonraki filo değişimi sayılmaz.",
)
SINIR_ATOLYE = (
    "Sonuç yalnız kesim gününde bilinen kayıtlara ve belirtilen varsayımlara dayanır, "
    "sahadaki gerçek sonucun yerine geçmez."
)
SINIR_SINA = (
    "Geri sınama, görev planının ve bakım takviminin ay başında bilindiği hâliyle yazıldığını "
    "ve atölye düzeninin değişmediğini varsayar. Bunlar sonradan değiştirildiyse sonuç olduğundan iyi görünebilir."
)
SINIR_KARNE = (
    "Karne zinciri sondan silinen kaydı, bütünüyle yeniden kurulmuş zinciri ve geri alınmış "
    "bilgisayar saatini tek başına yakalayamaz; ekrandaki karmayı ayrı saklayın."
)
_AY_RE = re.compile(r"(\d{4})-(\d{2})")
_TARIH_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")


# --- Yardımcılar ---

def _y20(x):
    return round(round(20 * x, 9)) / 20


def _y2(x):
    return round(round(2 * x, 9)) / 2


def _ay_oku(metin):
    m = _AY_RE.fullmatch(metin)
    check(m, "ATOLYE · Ay YYYY-AA biçiminde olmalıdır.")
    yil, ay = int(m[1]), int(m[2])
    check(2000 <= yil <= 2099 and 1 <= ay <= 12, "ATOLYE · Ay geçerli bir yıl ve ay olmalıdır.")
    return yil, ay


def _kesim_oku(metin):
    m = _TARIH_RE.fullmatch(metin)
    check(m, "ATOLYE · Kesim günü YYYY-AA-GG biçiminde olmalıdır.")
    yil, ay, gun = int(m[1]), int(m[2]), int(m[3])
    check(2000 <= yil <= 2099, "ATOLYE · Kesim günü 2000-2099 aralığında olmalıdır.")
    try:
        return date(yil, ay, gun).toordinal() * atolye.GUN
    except ValueError:
        raise ValueError("ATOLYE · Kesim günü geçersiz tarih.") from None


def _uygulanan_oku(metin):
    sonuc = {}
    for parca in metin.split(","):
        ay_s, esit, sec_s = parca.strip().partition("=")
        ay_s, sec_s = ay_s.strip(), sec_s.strip()
        check(esit == "=" and sec_s.isdigit(), "KARNE · --uygulanan AY=N biçiminde olmalıdır.")
        _ay_oku(ay_s)
        sec = int(sec_s)
        check(sec >= 1, "KARNE · Uygulanan seçenek en az 1 olmalıdır.")
        check(ay_s not in sonuc, "KARNE · --uygulanan içinde aynı ay yinelenmiş.")
        sonuc[ay_s] = sec
    return sonuc


def _filo_say(m):
    say = [0] * len(m["turler"])
    for a in m["arac"]:
        say[a["tur"]] += 1
    return say


def _kayit_basi(veri, kesim):
    filo_arac = {f["arac"] for f in veri["filo"] if f["bas"] <= kesim}
    en_eski = min((x["ariza"] for x in veri["ariza"] if x["ariza"] < kesim and x["arac"] in filo_arac), default=None)
    return None if en_eski is None else date.fromordinal(en_eski // atolye.GUN).replace(day=1).toordinal() * atolye.GUN


def _acik_saatler(veri, yerler):
    temel = {y["yer"]: y for y in veri["yer"] if y["secenek"] == 1}
    sonuc = []
    for s in sorted({y["secenek"] for y in veri["yer"]}):
        sec = temel | {y["yer"]: y for y in veri["yer"] if y["secenek"] == s}
        sonuc.append([
            round(len(sec[ad]["gunler"]) * ((sec[ad]["kapa"] - sec[ad]["ac"]) if sec[ad]["kapa"] > sec[ad]["ac"] else (sec[ad]["kapa"] + 1440 - sec[ad]["ac"])) / 60)
            for ad in yerler
        ])
    return sonuc


def _uyarilar_atolye(veri, bilgi, kesim, m, filo_say):
    kb = _kayit_basi(veri, kesim)
    liste = []
    if kb is not None and kesim - kb < 365 * atolye.GUN:
        liste.append("kisa-gecmis")
    if any(sum(e for _, e in h) < 10 for h in m["sure"]):
        liste.append("az-onarim")
    if any(n < 5 for n in filo_say):
        liste.append("kucuk-tur")
    if bilgi["fazla_sutun"] > 0:
        liste.append("fazla-sutun")
    biten = [dk for h in m["sure"] for dk, e in h if e]
    if biten:
        en_uzun = max(biten)
        if any(a["is"] and a["is"]["gecen"] is not None and a["is"]["gecen"] > en_uzun for a in m["arac"]):
            liste.append("eski-is")
    return liste


def _kayit_izleri(klasor):
    """Karne klasöründeki bütün dosyaların ad ve içerik karmaları, ad sırasıyla."""
    try:
        dosyalar = sorted((p for p in klasor.iterdir() if p.is_file()), key=lambda p: p.name)
        return [hashlib.sha256(p.read_bytes()).hexdigest() for p in dosyalar] + [hashlib.sha256("\0".join(p.name for p in dosyalar).encode("utf-8")).hexdigest()]
    except OSError:
        raise onay.OnayHatasi("SSP-ONAY-GECERSIZ") from None


def _gizli_yerler(m, kucuk):
    """Doluluğu gizlenecek yerlerin sıra numaraları."""
    gizli = {y for y, h in enumerate(m["sure"]) if sum(e for _, e in h) < 5}
    for i in kucuk:
        gizli.update(y for y, n in enumerate(m["ariza"][i]) if n > 0)
    for a in m["arac"]:
        if a["tur"] in kucuk:
            if a["is"] is not None:
                gizli.add(a["is"]["yer"])
            gizli.update(b[2] for b in a["bakim"])
    return gizli


def _gizli_satirlar(sayilar):
    """20'den az ama 0'dan çok hücreli satırları ve tekse en küçük açık satırı gizler."""
    gizli = {i for i, n in enumerate(sayilar) if 0 < n < 20}
    if len(gizli) == 1:
        acik = [i for i, n in enumerate(sayilar) if n >= 20]
        if acik:
            gizli.add(min(acik, key=lambda i: (sayilar[i], i)))
    return gizli


# --- Hazırlık ---

def ayikla(args):
    """Seçenekleri tam adıyla okur. Kısaltma, yineleme ve bilinmeyen seçenek reddedilir."""
    lab.onay_secenegi_yok(args)
    komut = args[0]
    if komut == "atolye-form":
        bayraklar, degerli = (), ("--cikti",)
    elif komut == "atolye":
        bayraklar, degerli = ("--yerel-izin", "--ornek", lab.YEREL), ("--dosya", "--ay", "--kesim", "--karne", "--cikti")
    elif komut == "atolye-sina":
        bayraklar, degerli = ("--yerel-izin", "--ornek", lab.YEREL), ("--dosya", "--cikti")
    else:
        bayraklar, degerli = ("--yerel-izin", lab.YEREL), ("--kayit", "--dosya", "--uygulanan")

    s, kalan = {}, iter(args[1:])
    for ad in kalan:
        check(ad in bayraklar or ad in degerli, "Bilinmeyen seçenek. Tam seçenek adını yazın.")
        check(ad not in s, "Seçenek yinelenmiş.")
        s[ad] = True if ad in bayraklar else next(kalan, "")
        check(s[ad] is True or s[ad] and not s[ad].startswith("--"), "Seçeneğin değeri eksik.")

    if komut == "atolye-form":
        check("--cikti" in s, "ATOLYE · Boş form için --cikti gerekli.")
        return s
    if "--ornek" in s:
        check("--dosya" not in s and "--yerel-izin" not in s, "Örnek kendi dosyasıyla çalışır, --dosya verilmez.")
        check("--ay" not in s and "--kesim" not in s, "Örnek ayı ve kesimi kendi getirir, --ay ve --kesim verilmez.")
    else:
        check("--dosya" in s, "ATOLYE · Girdi formu için --dosya gerekli.")
        check("--yerel-izin" in s, "İZİN · Dosyayı yerelde okumak için --yerel-izin gerekli.")
        if komut == "atolye":
            check("--ay" in s and "--kesim" in s, "ATOLYE · --ay ve --kesim gerekli.")
        elif komut == "karne":
            check("--kayit" in s, "KARNE · Kayıt klasörü için --kayit gerekli.")
    return s


def _okuma_atolye(ay_str, kesim_str, veri, bilgi, m, filo_say, saatler, uyarilar):
    acik = sum(1 for a in m["arac"] if a["is"] is not None)
    ariza = sum(sum(r) for r in m["ariza"])
    satirlar = [
        f"Ay: {ay_str}, kesim: {kesim_str} ({m['kay']} gün önce).",
        f"Sayfa satırları: görev planı {len(veri['plan'])}, filo {len(veri['filo'])}, bakım {len(veri['bakim'])}, arıza {len(veri['ariza'])}, atölye yeri {len(veri['yer'])}.",
        "Tür başına araç: " + ", ".join(f"{ad}: {n}" for ad, n in zip(m["turler"], filo_say)),
        f"Kesimde açık iş: {acik}, bilinen arıza: {ariza}.",
    ]
    for s_no, (sec, s_saat) in enumerate(zip(m["secenekler"], saatler), 1):
        parca = ", ".join(f"{ad} ({y['adet']} adet, haftada {st} saat)" for ad, y, st in zip(m["yerler"], sec, s_saat))
        satirlar.append(f"Seçenek {s_no}: {parca}.")
    if bilgi["fazla_sutun"] or bilgi["fazla_sayfa"]:
        satirlar.append(f"Okunmayan: {bilgi['fazla_sutun']} fazla sütun, {bilgi['fazla_sayfa']} fazla sayfa.")
    if uyarilar:
        satirlar.append("Uyarılar: " + ", ".join(uyarilar) + ".")
    satirlar.extend(f"Varsayım: {v}" for v in VARSAYIMLAR)
    return satirlar


def _okuma_sina(veri, bilgi, modeller, uyarilar):
    ay_metin = ", ".join(f"{y:04d}-{a:02d}" for (y, a), _, _ in modeller) if modeller else "yok"
    satirlar = [
        f"Sınanacak aylar ({len(modeller)}): {ay_metin}.",
        f"Sayfa satırları: görev planı {len(veri['plan'])}, filo {len(veri['filo'])}, bakım {len(veri['bakim'])}, arıza {len(veri['ariza'])}, atölye yeri {len(veri['yer'])}, gerçekleşen {len(veri['kayit'])}.",
    ]
    if modeller:
        m = modeller[-1][2]
        filo_say = _filo_say(m)
        satirlar.append("Son sınanan ayda tür başına araç: " + ", ".join(f"{ad}: {n}" for ad, n in zip(m["turler"], filo_say)))
        satirlar.append("Yerler: " + ", ".join(f"{ad} ({y['adet']} adet)" for ad, y in zip(m["yerler"], m["secenekler"][0])))
    if bilgi["fazla_sutun"] or bilgi["fazla_sayfa"]:
        satirlar.append(f"Okunmayan: {bilgi['fazla_sutun']} fazla sütun, {bilgi['fazla_sayfa']} fazla sayfa.")
    if uyarilar:
        satirlar.append("Uyarılar: " + ", ".join(uyarilar) + ".")
    satirlar.append(SINIR_SINA)
    return satirlar


def _okuma_karne(veri, bilgi, kayitlar, uygulanan):
    aylar = ", ".join(k["ay"] for k in kayitlar) if kayitlar else "yok"
    turler = list(dict.fromkeys(t for k in kayitlar for t in k["turler"]))
    satirlar = [
        f"Karne kayıtları: {len(kayitlar)} kayıt ({aylar}).",
        f"Gerçekleşen görev: {len(veri['kayit'])} satır.",
    ]
    if turler:
        satirlar.append("Kayıtlardaki türler: " + ", ".join(turler) + ".")
    if uygulanan:
        satirlar.append("Uygulanan seçenekler: " + ", ".join(f"{a}={n}" for a, n in sorted(uygulanan.items())) + ".")
    if bilgi["fazla_sutun"] or bilgi["fazla_sayfa"]:
        satirlar.append(f"Okunmayan: {bilgi['fazla_sutun']} fazla sütun, {bilgi['fazla_sayfa']} fazla sayfa.")
    satirlar.append(SINIR_KARNE)
    return satirlar


def hazirla(args):
    """Seçenekleri ve girdileri okur, yükü denetler, gerekirse onay taslağını kurar; hesap yapmaz."""
    import studio
    komut, s = args[0], ayikla(args)
    if komut == "atolye-form":
        yol = local_path(s["--cikti"])
        check(not yol.exists(), "Çıktı zaten var. Yeni bir dosya adı seçin.")
        secenek = SimpleNamespace(out=None, local=False)
        return dict(komut=komut, args=secenek, izler=[], yerlesik=False, taslak=None, yol=yol)

    path = lab.ROOT / ORNEK if "--ornek" in s else local_path(s["--dosya"])
    raw = reader.oku(path, True)
    iz = studio.sha(raw)
    yerlesik = "--ornek" in s and studio.yerlesik(ORNEK, iz)
    out = local_path(s["--cikti"]) if "--cikti" in s else None
    secenek = SimpleNamespace(out=out, local=lab.YEREL in s)
    h = dict(komut=komut, args=secenek, izler=[iz], yerlesik=yerlesik, taslak=None, path=path, raw=raw)

    if komut == "atolye":
        ay_str = ORNEK_AY if "--ornek" in s else s["--ay"]
        kesim_str = ORNEK_KESIM if "--ornek" in s else s["--kesim"]
        ay, kesim = _ay_oku(ay_str), _kesim_oku(kesim_str)
        veri, bilgi = atolye_form.oku(raw, ("plan", "filo", "bakim", "ariza", "yer"))
        m = atolye.kur(veri, kesim, ay)
        atolye.yuk_denetle(atolye.yuk(m))
        karne_yol = local_path(s["--karne"]) if "--karne" in s else None
        if karne_yol and karne_yol.exists():
            check(karne_yol.is_dir(), "KARNE · Kayıt klasörü bulunamadı.")
            karne.dogrula(karne_yol)
        filo_say = _filo_say(m)
        saatler = _acik_saatler(veri, m["yerler"])
        uyarilar = _uyarilar_atolye(veri, bilgi, kesim, m, filo_say)
        okuma = _okuma_atolye(ay_str, kesim_str, veri, bilgi, m, filo_say, saatler, uyarilar)
        h.update(ay_str=ay_str, kesim_str=kesim_str, model=m, saatler=saatler, uyarilar=uyarilar, karne_yol=karne_yol, okuma=okuma)
    elif komut == "atolye-sina":
        veri, bilgi = atolye_form.oku(raw, ("plan", "filo", "bakim", "ariza", "yer", "kayit"))
        secili = atolye_sina.aylar(veri)
        olan = {(k["gun"], k["tur"]) for k in veri["kayit"]}
        modeller, blok_say, top_yuk = [], 0, 0.0
        for ay in secili:
            ay_bas_gun = date(ay[0], ay[1], 1).toordinal()
            bas = ay_bas_gun * atolye.GUN
            m = atolye.kur(veri, bas, ay)
            m["secenekler"] = m["secenekler"][:1]
            modeller.append((ay, bas, m))
            gor = {i for i, n in enumerate(_filo_say(m)) if n >= 5}
            blok_say += len({min((an // atolye.GUN - m["kay"]) // 7, 3) for i, liste in enumerate(m["gerek"]) if i in gor for an, _ in liste if (ay_bas_gun + an // atolye.GUN - m["kay"], m["turler"][i]) in olan})
            top_yuk += atolye.yuk(m)
        if len(secili) >= 3 and blok_say >= 6:
            atolye.yuk_denetle(top_yuk)
        uyarilar = []
        if any((kb := _kayit_basi(veri, bas)) is not None and bas - kb < 365 * atolye.GUN for _, bas, _ in modeller):
            uyarilar.append("kisa-gecmis")
        if any(sum(e for _, e in hu) < 10 for _, _, m in modeller for hu in m["sure"]):
            uyarilar.append("az-onarim")
        if any(n < 5 for _, _, m in modeller for n in _filo_say(m)):
            uyarilar.append("kucuk-tur")
        if bilgi["fazla_sutun"] > 0:
            uyarilar.append("fazla-sutun")
        okuma = _okuma_sina(veri, bilgi, modeller, uyarilar)
        h.update(veri=veri, uyarilar=uyarilar, okuma=okuma)
    else:
        kayit_yol = local_path(s["--kayit"])
        check(kayit_yol.is_dir(), "KARNE · Kayıt klasörü bulunamadı.")
        uygulanan = _uygulanan_oku(s["--uygulanan"]) if "--uygulanan" in s else {}
        veri, bilgi = atolye_form.oku(raw, ("kayit",))
        kayit_iz = []
        kayitlar = karne.dogrula(kayit_yol, izler=kayit_iz)
        h["izler"] = [iz, *kayit_iz]
        okuma = _okuma_karne(veri, bilgi, kayitlar, uygulanan)
        h.update(veri=veri, kayit_yol=kayit_yol, kayitlar=kayitlar, uygulanan=uygulanan, okuma=okuma)

    if not h["yerlesik"]:
        h["taslak"] = dict(komut=komut, izler=list(h["izler"]), yerel_sabit=secenek.local,
                           yerel_klasor=str(out or studio.yerel_klasor()), goster_ek=[], tablolar=[], okuma=h["okuma"])
    return h


# --- Hesap ---

def hesapla(h, o=None):
    """Onayı doğrulayıp hesabı yürütür; gerçek adlı ve yuvarlanmamış ham sonucu döner."""
    komut = h["komut"]
    if komut == "atolye-form":
        yol = h["yol"]
        yol.parent.mkdir(parents=True, exist_ok=True)
        with yol.open("xb") as d:
            d.write(atolye_form.yaz())
        return {"sayfa": 6, "dosya": str(yol.absolute())}

    if h["taslak"] is not None:
        izler = [h["izler"][0], *_kayit_izleri(h["kayit_yol"])] if komut == "karne" else h["izler"]
        onay.dogrula(o, izler)

    if komut == "atolye":
        m = h["model"]
        ilk = []
        sonuc = atolye.kestir(m, ilk)
        tanik_ok = all([atolye.tanik(m, s, isler) for s, isler in enumerate(ilk)])  # Fark varsa hata verir, sonuç yazılmaz.
        oneri = atolye.oner(sonuc["kume"])
        filo_say = _filo_say(m)
        gorunur = {i for i, n in enumerate(filo_say) if n >= 5}
        karne_kayit = None
        if h["karne_yol"]:
            p_karne = [
                [None if i not in gorunur else [sonuc["p"][s].get((g, i)) for g in range(1, m["gun"] + 1)] for i in range(len(m["turler"]))]
                for s in range(len(m["secenekler"]))
            ]
            karne_kayit = karne.kaydet(h["karne_yol"], h["ay_str"], p_karne, oneri["no"] if oneri else None, bool(oneri["kesin"]) if oneri else False, m["turler"])
        olasilik = [
            {ad: [sonuc["p"][s].get((g, i)) for g in range(1, m["gun"] + 1)] for i, ad in enumerate(m["turler"])}
            for s in range(len(m["secenekler"]))
        ]
        secenekler = [
            {
                "no": s + 1,
                "beklenen": sum(sonuc["toplam"][s]) / len(sonuc["toplam"][s]),
                "yerler": [
                    {
                        "yer": ad,
                        "adet": sec[y]["adet"],
                        "adet_fark": sec[y]["adet"] - m["secenekler"][0][y]["adet"],
                        "acik_saat": h["saatler"][s][y],
                        "doluluk": sonuc["doluluk"][s][y],
                    }
                    for y, ad in enumerate(m["yerler"])
                ],
            }
            for s, sec in enumerate(m["secenekler"])
        ]
        return {
            "ay": h["ay_str"],
            "kesim": h["kesim_str"],
            "kesim_gun": m["kay"],
            "arac_say": len(m["arac"]),
            "ariza_say": sum(sum(r) for r in m["ariza"]),
            "acik_is_say": sum(1 for a in m["arac"] if a["is"] is not None),
            "turler": [{"tur": ad, "arac": n} for ad, n in zip(m["turler"], filo_say)],
            "olasilik": olasilik,
            "secenekler": secenekler,
            "oneri": oneri,
            "tanik": tanik_ok,
            "karne": karne_kayit,
            "uyarilar": list(h["uyarilar"]),
            "varsayimlar": list(VARSAYIMLAR),
            "sinir": SINIR_ATOLYE,
            "okuma": h["okuma"],
        }

    if komut == "atolye-sina":
        return dict(atolye_sina.sina(h["veri"]), uyarilar=list(h["uyarilar"]), sinir=SINIR_SINA, okuma=h["okuma"])

    return dict(karne.puanla(h["kayitlar"], h["veri"], h["uygulanan"]), sinir=SINIR_KARNE, okuma=h["okuma"])


# --- Çıkış ---

def cikis(komut, ham, h, yanit=None):
    """Ekrana ve paylaşılan JSON'a yazılan yapı. Yalnız izinli alanlar tek tek kurulur."""
    if komut == "atolye-form":
        return {"sema": "atolye-form-1", "komut": komut, "sayfa": 6}

    if komut == "atolye":
        m = h["model"]
        filo_say = _filo_say(m)
        gorunur = {i for i, n in enumerate(filo_say) if n >= 5}
        kucuk = {i for i, n in enumerate(filo_say) if n < 5}
        gizli_yer = _gizli_yerler(m, kucuk)
        p0 = ham["olasilik"][0]
        olasilik = {
            f"Tür {i + 1:02d}": [None if x is None else _y20(x) for x in p0[ad]]
            for i, ad in enumerate(m["turler"]) if i in gorunur
        }
        tum_riskli = sorted(
            ((_y20(x), g, i) for i, ad in enumerate(m["turler"]) if i in gorunur for g, x in enumerate(p0[ad], 1) if x is not None and _y20(x) >= 0.5),
            key=lambda r: (-r[0], r[1], r[2]),
        )
        riskli = [{"gun": f"Gün {g:02d}", "tur": f"Tür {i + 1:02d}", "p": p} for p, g, i in tum_riskli[:RISKLI_EN_COK]]
        secenekler = [
            {
                "no": s["no"],
                "beklenen": _y2(s["beklenen"]),
                "yerler": [
                    {
                        "yer": f"Yer {y + 1:02d}",
                        "adet": kapi.sayim(yr["adet"]),
                        "adet_fark": yr["adet_fark"],
                        "acik_saat": yr["acik_saat"],
                        "doluluk": None if y in gizli_yer else _y20(yr["doluluk"]),
                    }
                    for y, yr in enumerate(s["yerler"])
                ],
            }
            for s in ham["secenekler"]
        ]
        o = ham["oneri"]
        oneri = None if o is None else {"no": o["no"], "rakip": o["rakip"], "fark": _y2(o["fark"]), "aralik": [_y2(o["aralik"][0]), _y2(o["aralik"][1])], "kesin": bool(o["kesin"])}
        k = ham["karne"]
        karne_cikis = None if k is None else {"no": k["no"], "karma": k["karma"][:12], "gec": bool(k["gec"])}
        return {
            "sema": "atolye-sonuc-1",
            "komut": komut,
            "ay": ham["ay"],
            "kesim": ham["kesim_gun"],
            "arac": None if kucuk else kapi.sayim(ham["arac_say"]),
            "ariza": kapi.sayim(ham["ariza_say"]),
            "acik_is": None if kucuk and ham["acik_is_say"] >= sum(filo_say[i] for i in gorunur) else kapi.sayim(ham["acik_is_say"]),  # Kart G9: küçük türün açık işi çıkarmayla bulunmasın.
            "turler": [{"tur": f"Tür {i + 1:02d}", "arac": kapi.sayim(n)} for i, n in enumerate(filo_say)],
            "olasilik": olasilik,
            "riskli": riskli,
            "riskli_kalan": len(tum_riskli) - len(riskli),
            "secenekler": secenekler,
            "oneri": oneri,
            "tanik": bool(ham["tanik"]),
            "karne": karne_cikis,
            "uyarilar": [u for u in ham["uyarilar"] if u != "eski-is"],
            "varsayimlar": list(VARSAYIMLAR),
            "sinir": SINIR_ATOLYE,
        }

    if komut == "atolye-sina":
        gizli_ay = _gizli_satirlar([a["n"] for a in ham["aylar"]])
        aylar = [
            {
                "ay": a["ay"],
                "hucre": kapi.sayim(a["n"]),
                "model": None if i in gizli_ay else round(round(a["puan"][0], 12), 2),
                "tur_payi": None if i in gizli_ay else round(round(a["puan"][1], 12), 2),
                "tur_hafta_gunu": None if i in gizli_ay else round(round(a["puan"][2], 12), 2),
                "gecmis_serviste": None if i in gizli_ay else round(round(a["puan"][3], 12), 2),
            }
            for i, a in enumerate(ham["aylar"])
        ]
        tp = ham["puan"] if ham["puan"] is not None and ham["n"] >= 20 else None
        toplam = {
            "hucre": kapi.sayim(ham["n"]),
            "model": None if tp is None else round(round(tp[0], 12), 3),
            "tur_payi": None if tp is None else round(round(tp[1], 12), 3),
            "tur_hafta_gunu": None if tp is None else round(round(tp[2], 12), 3),
            "gecmis_serviste": None if tp is None else round(round(tp[3], 12), 3),
        }
        farklar = [
            {"yontem": ad, "fark": round(round(o, 12), 3), "aralik": [round(round(alt, 12), 3), round(round(ust, 12), 3)]}
            for ad, (o, alt, ust) in zip(YONTEMLER, ham["farklar"])
        ] if ham["farklar"] and ham["n"] >= 20 else []
        return {
            "sema": "atolye-sina-1",
            "komut": komut,
            "aylar": aylar,
            "toplam": toplam,
            "farklar": farklar,
            "hukum": ham["hukum"],
            "uyarilar": list(ham["uyarilar"]),
            "sinir": SINIR_SINA,
        }

    gizli_k = _gizli_satirlar([r["hucre"] for r in ham["kayitlar"]])
    kayitlar = [
        {
            "no": r["no"],
            "ay": r["ay"],
            "durum": r["durum"],
            "secenek": r["secenek"],
            "hucre": kapi.sayim(r["hucre"]),
            "puansiz": kapi.sayim(r["puansiz"]),
            "hakli": None if r["durum"] != "puanlandi" or i in gizli_k else _y20(r["hakli"] / r["hucre"]),
            "brier": None if r["durum"] != "puanlandi" or i in gizli_k else round(round(r["brier"], 12), 2),
        }
        for i, r in enumerate(ham["kayitlar"])
    ]
    t = ham["toplam"]
    t_acik = t["hucre"] >= 20 and t["brier"] is not None
    toplam = {"hucre": kapi.sayim(t["hucre"]), "hakli": _y20(t["hakli"] / t["hucre"]) if t_acik else None, "brier": round(round(t["brier"], 12), 2) if t_acik else None}
    gizli_d = _gizli_satirlar([d["hucre"] for d in ham["dilimler"]])
    dilimler = [
        {
            "dilim": etiket,
            "hucre": kapi.sayim(d["hucre"]),
            "gerceklesen": None if d["hucre"] == 0 or i in gizli_d else _y20(d["aksayan"] / d["hucre"]),
        }
        for i, (etiket, d) in enumerate(zip(DILIMLER, ham["dilimler"]))
    ]
    return {"sema": "karne-1", "komut": komut, "kayitlar": kayitlar, "toplam": toplam, "dilimler": dilimler, "sinir": SINIR_KARNE}


def belge(ham):
    """Yerel raporun gerçek adlı içeriği."""
    return dict(ham)


@lru_cache(1)
def _paket_indeks():
    metin = "\x00".join((*kapi._kaynak(), *sorted(kapi._cumleler()), *(f"{ad} {i:02d}" for ad in ("Tür", "Yer", "Gün") for i in range(1, 32))))  # Birleşik cümleler ve takma adlar dahil: ad bunların parçasıysa çıkış ada göre değişmesin.
    return metin, frozenset(metin[i:i + 5] for i in range(max(0, len(metin) - 4)))


def _xlsx_metinler(raw):
    """XLSX'teki okunan ve okunmayan bütün sayfa adları ve metin hücreleri."""
    metinler = set()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        adlar = set(z.namelist())
        if "xl/workbook.xml" in adlar:
            for s in reader.xml(z.read("xl/workbook.xml")).iterfind(".//{*}sheet"):
                if ad := s.get("name"):
                    metinler.add(ad)
        if "xl/sharedStrings.xml" in adlar:
            for si in reader.xml(z.read("xl/sharedStrings.xml")).iterfind(".//{*}si"):
                if m := "".join(t.text or "" for t in si.iterfind(".//{*}t")):
                    metinler.add(m)
        for ad in adlar:
            if not (ad.startswith("xl/worksheets/") and ad.endswith(".xml")):
                continue
            data = z.read(ad)
            if not (b"inlineStr" in data or b't="str"' in data or b"t='str'" in data or b't="d"' in data or b"t='d'" in data):
                continue
            for c in reader.xml(data).iterfind(".//{*}c"):
                tur = c.get("t", "n")
                if tur == "inlineStr":
                    if m := "".join(t.text or "" for t in c.iterfind(".//{*}t")):
                        metinler.add(m)
                elif tur in ("str", "d") and (v := c.findtext("{*}v")):
                    metinler.add(v)
    return metinler


def gizli(h, yanit=None):
    """kapi.son için ham metinler ve yollar; paketin kendi sözleriyle aynı olanlar elenir."""
    adlar = set()
    if not h["yerlesik"] and h.get("raw"):
        adlar |= _xlsx_metinler(h["raw"])
    for k in h.get("kayitlar", ()):
        adlar.update(k["turler"])
    yollar = (h["args"].out, h.get("yol"), h.get("karne_yol"), h.get("kayit_yol")) + (() if h["yerlesik"] else (h.get("path"),))
    for p in yollar:
        if p:
            adlar.update((str(p), p.as_posix(), p.name, p.stem))
    paket_metin, paket_on = _paket_indeks()
    return [s for s in {x.strip() for x in adlar if isinstance(x, str)} if len(s) >= 5 and not re.fullmatch(r"\d{0,4}-\d{0,2}", s) and (s[:5] not in paket_on or s not in paket_metin or kapi.numaralar([s]))]


def run(args):
    """Yerleşik örnekte ve atolye-form'da ham kayıt. Kullanıcı dosyasında hesap başlamaz, onay iç bölümden alınır."""
    h = hazirla(args)
    if h["taslak"] is not None:
        raise onay.OnayHatasi("SSP-ONAY-GEREKLI")
    return hesapla(h)

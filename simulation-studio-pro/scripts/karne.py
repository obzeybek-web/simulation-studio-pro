"""Karar karnesi: kestirim kaydı, zincir doğrulama ve gerçekleşen puanlama."""
import calendar
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import secrets

import tani

ZINCIR_HATA = "KARNE · Kayıt zinciri bozuk. Puan verilmedi."
YARIM_HATA = "KARNE · Klasörde yarım kalmış kayıt var."
AY_HATA = "KARNE · Uygulanan ay kayıtta yok."
SECENEK_HATA = "KARNE · Uygulanan seçenek kayıtta yok."
_KAYIT_RE = re.compile(r"^kestirim-(\d{4,})\.json$")
_YEREL_RE = re.compile(r"^kestirim-(\d{4,})\.yerel\.json$")
_AY_RE = re.compile(r"^(\d{4})-(\d{2})$")
_TARIH_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


def BUGUN():
    """Bugünün yerel tarihini YYYY-AA-GG metni olarak döndürür."""
    return date.today().isoformat()


def _ay_oku(s):
    m = isinstance(s, str) and _AY_RE.fullmatch(s)
    if not m or not 1 <= int(m.group(2)) <= 12:
        raise ValueError(ZINCIR_HATA)
    return int(m.group(1)), int(m.group(2))


def _tarih_oku(s):
    m = isinstance(s, str) and _TARIH_RE.fullmatch(s)
    if not m:
        raise ValueError(ZINCIR_HATA)
    return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))


def _karma(kayit):
    govde = {k: v for k, v in kayit.items() if k != "karma"}
    ham = json.dumps(govde, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(ham).hexdigest()


def _p_denetle(p, n_tur, gun_say):
    if not isinstance(p, list) or not p:
        return False
    for sec in p:
        if not isinstance(sec, list) or len(sec) != n_tur:
            return False
        for tur in sec:
            if tur is None:
                continue
            if not isinstance(tur, list) or len(tur) != gun_say:
                return False
            if any(x is not None and (isinstance(x, bool) or not isinstance(x, (int, float)) or not 0 <= x <= 1) for x in tur):
                return False
    return True


def dogrula(klasor, izler=None):
    """Klasördeki karne zincirini doğrular; izler verilirse okunan baytların karmalarını ekler."""
    dosyalar = sorted((yol for yol in Path(klasor).iterdir() if yol.is_file()), key=lambda p: p.name)
    kayit_dosya, yerel_dosya = {}, {}
    for yol in dosyalar:
        ad = yol.name
        for kalip, hedef, ek in ((_KAYIT_RE, kayit_dosya, ".json"), (_YEREL_RE, yerel_dosya, ".yerel.json")):
            m = kalip.fullmatch(ad)
            if m:
                no = int(m.group(1))
                if no < 1 or ad != f"kestirim-{no:04d}{ek}":
                    tani.yer(satir=max(no, 1))
                    raise ValueError(ZINCIR_HATA)
                hedef[no] = yol
                break

    son_no = max(kayit_dosya, default=0)
    for no in range(1, son_no + 1):
        if no not in kayit_dosya:
            tani.yer(satir=no)
            raise ValueError(ZINCIR_HATA)

    onceki, sonuc, karmalar = "", [], {}
    for no in range(1, son_no + 1):
        tani.yer(satir=no)
        yerel_yol = yerel_dosya.get(no)
        if yerel_yol is None:
            raise ValueError(ZINCIR_HATA)
        try:
            kayit_bayt = kayit_dosya[no].read_bytes()
            k = json.loads(kayit_bayt.decode("utf-8"))
            yerel_bayt = yerel_yol.read_bytes()
            y = json.loads(yerel_bayt.decode("utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            raise ValueError(ZINCIR_HATA)
        yerel_karma = hashlib.sha256(yerel_bayt).hexdigest()
        if (
            not isinstance(k, dict) or not isinstance(y, dict)
            or k.get("sema") != "kestirim-1"
            or type(k.get("no")) is not int or k["no"] != no
            or k.get("onceki") != onceki
            or not isinstance(k.get("karma"), str) or k["karma"] != _karma(k)
            or k.get("yerel") != yerel_karma
            or y.get("sema") != "kestirim-yerel-1"
            or not isinstance(y.get("tuz"), str) or not y["tuz"]
            or not isinstance(y.get("turler"), list) or not all(isinstance(t, str) for t in y["turler"]) or len(set(y["turler"])) != len(y["turler"])
            or type(k.get("kesin")) is not bool
            or (k.get("oneri") is not None and (type(k["oneri"]) is not int or k["oneri"] < 1))
        ):
            raise ValueError(ZINCIR_HATA)
        try:
            yil, ay_no = _ay_oku(k.get("ay"))
            _tarih_oku(k.get("yazildi"))
        except ValueError:
            raise ValueError(ZINCIR_HATA)
        if not _p_denetle(k.get("p"), len(y["turler"]), calendar.monthrange(yil, ay_no)[1]):
            raise ValueError(ZINCIR_HATA)
        if k["oneri"] is not None and k["oneri"] > len(k["p"]):
            raise ValueError(ZINCIR_HATA)
        if izler is not None:
            karmalar[kayit_dosya[no].name] = hashlib.sha256(kayit_bayt).hexdigest()
            karmalar[yerel_yol.name] = yerel_karma
        onceki = k["karma"]
        sonuc.append(dict(k, turler=y["turler"]))

    sahipsiz = sorted(set(yerel_dosya) - set(kayit_dosya))
    if sahipsiz:
        tani.yer(satir=sahipsiz[0])
        raise ValueError(YARIM_HATA)
    if izler is not None:
        # Okunan baytların ve diğer dosyaların karmaları _kayit_izleri ile aynı sırada eklenir.
        ek = [karmalar[yol.name] if yol.name in karmalar else hashlib.sha256(yol.read_bytes()).hexdigest() for yol in dosyalar]
        ek.append(hashlib.sha256("\0".join(yol.name for yol in dosyalar).encode("utf-8")).hexdigest())
        izler.extend(ek)
    return sonuc


def kaydet(klasor, ay, p, oneri, kesin, turler):
    """Yeni karne kaydını önce yerel, sonra kayıt dosyasıyla zincire ekler."""
    kok = Path(klasor)
    mevcut = dogrula(kok) if kok.exists() else []
    kok.mkdir(parents=True, exist_ok=True)
    yil, ay_no = _ay_oku(ay) if isinstance(ay, str) else ay
    ay_str = f"{yil:04d}-{ay_no:02d}"
    bugun = BUGUN()
    yazildi = bugun.isoformat() if isinstance(bugun, date) else str(bugun)
    gec = _tarih_oku(yazildi) >= date(yil, ay_no, 1)

    no = len(mevcut) + 1
    p_yuv = [
        [None if tur is None else [None if x is None else round(20 * x) / 20 for x in tur] for tur in sec]
        for sec in p
    ]
    yerel_obj = {"sema": "kestirim-yerel-1", "tuz": secrets.token_hex(16), "turler": list(turler)}
    yerel_bayt = (json.dumps(yerel_obj, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
    with (kok / f"kestirim-{no:04d}.yerel.json").open("xb") as d:
        d.write(yerel_bayt)

    kayit = {
        "sema": "kestirim-1",
        "no": no,
        "yazildi": yazildi,
        "ay": ay_str,
        "p": p_yuv,
        "oneri": oneri,
        "kesin": bool(kesin),
        "yerel": hashlib.sha256(yerel_bayt).hexdigest(),
        "onceki": mevcut[-1]["karma"] if mevcut else "",
    }
    kayit["karma"] = _karma(kayit)
    kayit_bayt = (json.dumps(kayit, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
    with (kok / f"kestirim-{no:04d}.json").open("xb") as d:
        d.write(kayit_bayt)
    return {"no": no, "karma": kayit["karma"], "gec": gec}


def puanla(kayitlar, veri, uygulanan=None):
    """Doğrulanmış karne kayıtlarını gerçekleşen görevlerle puanlar."""
    uyg = {} if uygulanan is None else dict(uygulanan)
    kayit_aylar = {k["ay"] for k in kayitlar}
    for ay_str, sec_no in uyg.items():
        if ay_str not in kayit_aylar:
            raise ValueError(AY_HATA)
        if type(sec_no) is not int or sec_no < 1:
            raise ValueError(SECENEK_HATA)

    gec_no, son_gecerli, son_ay = set(), {}, {}
    for k in kayitlar:
        yil, ay_no = _ay_oku(k["ay"])
        son_ay[k["ay"]] = k
        if _tarih_oku(k["yazildi"]) >= date(yil, ay_no, 1):
            gec_no.add(k["no"])
        else:
            son_gecerli[k["ay"]] = k["no"]
    for ay_str, sec_no in uyg.items():
        hedef = next((k for k in kayitlar if k["no"] == son_gecerli.get(ay_str)), son_ay[ay_str])
        if sec_no > len(hedef["p"]):
            raise ValueError(SECENEK_HATA)

    olan = {(x["gun"], x["tur"]): x["karsilanan"] < x["istenen"] for x in veri["kayit"]}
    en_son_gun = max((x["gun"] for x in veri["kayit"]), default=None)
    dilimler = [{"hucre": 0, "aksayan": 0} for _ in range(5)]
    satirlar, top_h, top_hakli, top_brier = [], 0, 0, 0.0

    for k in kayitlar:
        no, ay_str = k["no"], k["ay"]
        yil, ay_no = _ay_oku(ay_str)
        sec = uyg.get(ay_str, 1)
        if no in gec_no:
            durum = "gec"
        elif son_gecerli.get(ay_str) != no:
            durum = "yinelenen"
        else:
            ay_bas = date(yil, ay_no, 1).toordinal()
            ay_son = ay_bas + calendar.monthrange(yil, ay_no)[1] - 1
            if en_son_gun is None or en_son_gun < ay_son:
                durum = "ay-bitmedi"
            else:
                h = p_siz = hak = 0
                b_top, d_ek = 0.0, [[0, 0] for _ in range(5)]
                for tur_ad, gun_list in zip(k["turler"], k["p"][sec - 1]):
                    if gun_list is None:
                        continue
                    for g_idx, prob in enumerate(gun_list):
                        if prob is None:
                            continue
                        aks = olan.get((ay_bas + g_idx, tur_ad))
                        if aks is None:
                            p_siz += 1
                            continue
                        h += 1
                        kk = round(20 * prob)
                        hak += (kk >= 10) == aks
                        b_top += (prob - aks) ** 2
                        di = min(kk // 4, 4)
                        d_ek[di][0] += 1
                        d_ek[di][1] += aks
                if h:
                    top_h += h
                    top_hakli += hak
                    top_brier += b_top
                    for di in range(5):
                        dilimler[di]["hucre"] += d_ek[di][0]
                        dilimler[di]["aksayan"] += d_ek[di][1]
                    satirlar.append({"no": no, "ay": ay_str, "durum": "puanlandi", "secenek": sec,
                                     "hucre": h, "puansiz": p_siz, "hakli": hak, "brier": b_top / h})
                    continue
                durum = "gerceklesen-yok"
        satirlar.append({"no": no, "ay": ay_str, "durum": durum, "secenek": sec if sec <= len(k["p"]) else 1,
                         "hucre": 0, "puansiz": 0, "hakli": 0, "brier": None})

    return {
        "kayitlar": satirlar,
        "toplam": {"hucre": top_h, "hakli": top_hakli, "brier": top_brier / top_h if top_h else None},
        "dilimler": dilimler,
    }

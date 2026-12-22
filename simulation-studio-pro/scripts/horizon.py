"""T13a · Tek sentetik talep yolu üzerinde beş yıllık yedi planı karşılaştır."""
import json
import sys
from calendar import isleap
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from pathlib import Path

ORNEK = Path(__file__).resolve().parents[1] / "examples" / "five.json"
SINIR = 32 * 1024
SABIT = {"sema": "yatirim-1", "birim": "iş/gün", "para": "TL", "kaynak": "sentetik"}
TUTAR = "isletme bakim kesinti kayip_birim isletme_farki yatirim tasarruf kalinti".split()
DIZI = ("talep", "kapasite", "azami_acik", "butce")
ALANLAR = set(SABIT).union(TUTAR, DIZI, {
    "baslangic", "fiyat_yili", "gecikme_yil", "iskonto_bp", "isletme_ek", "yatirim_ek"
})


class Hata(ValueError):
    """Kullanıcı verisi içermeyen tanı."""


def gerekli(kosul, metin):
    if not kosul:
        raise Hata(metin)


def tekil(ciftler):
    nesne = dict(ciftler)
    gerekli(len(nesne) == len(ciftler), "Yinelenen JSON alanı.")
    return nesne


def oku(yol=None, izin=False):
    gerekli(yol is None or izin is True, "Dosya için --yerel-izin gerekli.")
    dosya = ORNEK if yol is None else Path(yol)
    gerekli(not str(dosya).startswith(("//", "\\\\")) and dosya.suffix.lower() == ".json"
            and not dosya.is_symlink() and dosya.is_file(), "Yerel JSON dosyası gerekli.")
    with dosya.open("rb") as kaynak:
        ham = kaynak.read(SINIR + 1)
    gerekli(len(ham) <= SINIR, "JSON dosyası 32 KiB sınırını aşıyor.")
    return json.loads(ham.decode("utf-8-sig"), object_pairs_hook=tekil, parse_float=Decimal,
                      parse_constant=Decimal)


def kurus(tutar):
    gerekli(type(tutar) in (int, Decimal), "TL tutarı sayı olmalı.")
    deger = Decimal(tutar)
    gerekli(deger.is_finite() and not deger.is_signed() and deger <= 10**9
            and deger.as_tuple().exponent >= -2, "Tutar 0–1 milyar TL, en çok iki ondalık olmalı.")
    return int(deger * 100)


def dogrula(veri):
    """Dış girdi TL. İç hesapta her parasal alan kuruşa dönüşür."""
    gerekli(type(veri) is dict and set(veri) == ALANLAR, "Plan alanları eksik veya fazla.")
    gerekli(all(veri[k] == v for k, v in SABIT.items()), "Şema, kaynak veya birim geçersiz.")
    m = veri.copy()
    bas = m["baslangic"]
    gerekli(type(bas) is str and len(bas) == 10, "Başlangıç tarihi YYYY-AA-GG olmalı.")
    tarih = date.fromisoformat(bas)
    gerekli(bas == tarih.isoformat() and 1900 <= tarih.year <= 9994, "Başlangıç tarihi geçersiz.")
    for ad, alt, ust in (("fiyat_yili", 1900, 9999), ("iskonto_bp", 0, 10000),
                         ("gecikme_yil", 0, 5), ("isletme_ek", 0, 10**6), ("yatirim_ek", 0, 10**6)):
        gerekli(type(m[ad]) is int and alt <= m[ad] <= ust, f"{ad} için {alt}–{ust} arası tam sayı gerekli.")
    for ad in DIZI:
        gerekli(type(m[ad]) is list and len(m[ad]) == 5, f"{ad} için beş yıllık değer gerekli.")
        if ad != "butce":
            ust = 366 * 10**6 if ad == "azami_acik" else 10**6
            gerekli(all(type(x) is int and 0 <= x <= ust for x in m[ad]), f"{ad} aralığı 0–{ust} tam sayıdır.")
    m["butce"] = list(map(kurus, m["butce"]))
    for ad in TUTAR:
        m[ad] = kurus(m[ad])
    gerekli(m["tasarruf"] <= m["isletme"] and m["kalinti"] <= m["yatirim"],
            "Tasarruf işletme giderini, kalıntı yatırımı aşamaz.")
    return m, tarih


def tl(deger):
    """Kuruşun kesrini yalnız sunumda en yakın kuruşa, yarımda çifte yuvarla."""
    n = round(deger)
    return f"{'-' if n < 0 else ''}{abs(n)//100}.{abs(n)%100:02d}"


def takvim(bas):
    # 29 Şubat'ın yıldönümü artık olmayan yılda 28 Şubat. Her sınırı ilk tarihten üret.
    sinirlar = []
    for yil in range(bas.year, bas.year + 6):
        gun = 28 if (bas.month, bas.day) == (2, 29) and not isleap(yil) else bas.day
        sinirlar.append(date(yil, bas.month, gun))
    return list(zip(sinirlar[:-1], sinirlar[1:], strict=True))


def fizik(bas, gun, talep, kapasite):
    return dict(baslangic=bas.isoformat(), bitis=(bas + timedelta(days=gun - 1)).isoformat(),
                gun=gun, gunluk_talep=talep, gunluk_kapasite=kapasite,
                talep=gun * talep, karsilanan=gun * min(talep, kapasite),
                acik=gun * max(0, talep - kapasite))


def secenek(m, donemler, ad, yatirim_yili=None):
    """Girişim türleri birbirini dışlar. Gecikme yalnız yatırımın yararlarına uygulanır."""
    degisim = ad == "isletme"
    etkin = yatirim_yili + m["gecikme_yil"] if yatirim_yili else None
    satirlar, akis, ihlal, sinirda = [], [], [], []
    for i, (bas, son) in enumerate(donemler):
        yil = i + 1
        aktif = etkin is not None and yil >= etkin
        ek = m["isletme_ek"] if degisim else m["yatirim_ek"] if aktif else 0
        satir = fizik(bas, (son - bas).days, m["talep"][i], m["kapasite"][i] + ek)
        pesin = m["yatirim"] if yil == yatirim_yili else 0
        kayip = satir["acik"] * m["kayip_birim"]
        fark = m["isletme_farki"] if degisim else 0
        tasarruf = m["tasarruf"] if aktif else 0
        kalinti = m["kalinti"] if aktif and yil == 5 else 0
        gider = m["isletme"] + fark + m["bakim"] + m["kesinti"] + kayip - tasarruf - kalinti
        akis.append((pesin, gider))
        for isim, miktar, tavan in (("hizmet", satir["acik"], m["azami_acik"][i]),
                                    ("bütçe", pesin, m["butce"][i])):
            if miktar > tavan:
                ihlal.append(f"{yil}. yıl {isim}")
            elif miktar == tavan:
                sinirda.append(f"{yil}. yıl {isim}")
        satir.update(yil=yil, azami_acik=m["azami_acik"][i], butce_tl=tl(m["butce"][i]),
                     yil_basi_tl=tl(pesin), isletme_tl=tl(m["isletme"]), isletme_farki_tl=tl(fark),
                     bakim_tl=tl(m["bakim"]), kesinti_tl=tl(m["kesinti"]), kayip_tl=tl(kayip),
                     tasarruf_tl=tl(tasarruf), kalinti_tl=tl(kalinti), yil_sonu_net_tl=tl(gider))
        satirlar.append(satir)
    pencereler = [fizik(donemler[0][0], n, m["talep"][0], satirlar[0]["gunluk_kapasite"])
                  for n in (30, 90, 365)]
    rapor = dict(ad=ad, yatirim_yili=yatirim_yili, etkin_yil=etkin,
                 yarar_ufuk_disinda=etkin is not None and etkin > 5,
                 uygun=not ihlal, ihlaller=ihlal, baglayici=sinirda,
                 acik=sum(s["acik"] for s in satirlar),
                 kayip_tl=tl(sum(s["acik"] for s in satirlar) * m["kayip_birim"]),
                 fizik=pencereler, yillar=satirlar)
    return rapor, akis


def bugun(akis, bp):
    carpan = Fraction(10000, 10000 + bp)
    return [basi * carpan**i + sonu * carpan**(i+1) for i, (basi, sonu) in enumerate(akis)]


def sirala(raporlar, maliyetler):
    sira = sorted((ad for ad, r in raporlar.items() if r["uygun"]), key=maliyetler.get)
    if not sira:
        return dict(en_iyi=None, alternatif=None, esitler=[], durum="Uygun seçenek yok.")
    ilk = sira[0]
    esit = [ad for ad in sira if maliyetler[ad] == maliyetler[ilk]]
    return dict(en_iyi=ilk, alternatif=sira[1] if len(sira) > 1 else None,
                esitler=esit if len(esit) > 1 else [],
                durum="Eşit maliyet. Liste sırası kullanıldı." if len(esit) > 1
                else "Kısıtları sağlayan en düşük bugünkü maliyet.")


def plan(veri):
    m, bas = dogrula(veri)
    donemler = takvim(bas)
    raporlar, akislar = {}, {}
    adaylar = [("baz", None), ("isletme", None)] + [(f"yatirim-{y}", y) for y in range(1, 6)]
    for ad, yil in adaylar:
        raporlar[ad], akislar[ad] = secenek(m, donemler, ad, yil)

    oran = m["iskonto_bp"]
    duyarlilik = []
    for bp in sorted({0, 1000, 2000, 10000, oran}):
        bugunku = {ad: bugun(akis, bp) for ad, akis in akislar.items()}
        toplam = {ad: sum(yillar) for ad, yillar in bugunku.items()}
        sira = sirala(raporlar, toplam)
        net = {ad: tl(toplam["baz"] - tutar) for ad, tutar in toplam.items()}
        duyarlilik.append(dict(iskonto_bp=bp, net_fark_tl=net, **sira))
        if bp == oran:
            karar, maliyet = sira, toplam
            for ad, rapor in raporlar.items():
                for satir, tutar in zip(rapor["yillar"], bugunku[ad], strict=True):
                    satir["bugunku_tl"] = tl(tutar)
                rapor.update(maliyet_tl=tl(toplam[ad]), net_fark_tl=net[ad])
                if not rapor["uygun"]:
                    rapor["gerekce"] = "Aşılan sınırlar " + ", ".join(rapor["ihlaller"])
                elif toplam[ad] == toplam[sira["en_iyi"]]:
                    rapor["gerekce"] = sira["durum"]
                else:
                    rapor["gerekce"] = "Uygun, en düşük bugünkü maliyetten daha pahalı."

    ilk, diger = karar["en_iyi"], karar["alternatif"]
    degisim = next((d for d in duyarlilik if d["en_iyi"] != ilk and not d["esitler"]), None)
    if degisim:
        kosul = f"Yıllık reel iskonto {degisim['iskonto_bp']} baz puan olursa {degisim['en_iyi']} öne çıkar."
    elif diger:
        gereken = (maliyet[diger] - maliyet[ilk]) // 1 + 1
        kosul = (f"Diğer koşullar aynıyken {ilk} bugünkü maliyeti {tl(gereken)} TL artarsa "
                 f"{diger} en düşük maliyetli seçenekler arasında yer alır, {ilk} elenir.")
    else:
        kosul = "Yeni bir seçenek ancak tüm yıllardaki ihlalleri giderilirse sıralamaya girebilir."
    kanit = json.dumps(m, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return dict(sema="yatirim-sonuc-1", model_surum="0.4.0", girdi_sha256=sha256(kanit).hexdigest(),
                kaynak="sentetik", para="TL", birim="iş/gün", fiyat_yili=m["fiyat_yili"],
                gecikme_yil=m["gecikme_yil"],
                iskonto_bp=oran, kayip_birim_tl=tl(m["kayip_birim"]), **karar, degisim_kosulu=kosul,
                sinir="Bilinen günlük talepte yedi seçenek. Saha tavsiyesi, tahmin veya genel optimum yok.",
                okuma="Net fark, baz maliyeti eksi seçenek maliyeti. İlk yılın gün pencereleri toplama eklenmez.",
                secenekler=list(raporlar.values()), duyarlilik=duyarlilik)


def calistir(args):
    if args == ["katalog"]:
        from catalog import katalog
        return katalog()
    if args == ["yatirim"]:
        return plan(oku())
    if len(args) == 4 and args[0] == "yatirim":
        if args[1] == "--yerel-izin":
            args = [args[0], args[2], args[3], args[1]]
        if args[1] == "--dosya" and args[3] == "--yerel-izin" and not args[2].startswith("--"):
            return plan(oku(args[2], True))
    raise Hata("Kullanım · yatirim [--dosya plan.json --yerel-izin] veya katalog")


if __name__ == "__main__":
    try:
        print(json.dumps(calistir(sys.argv[1:]), ensure_ascii=False, indent=2, allow_nan=False))
    except Hata as hata:
        print(f"Deney durdu · {hata}", file=sys.stderr)
        sys.exit(2)
    except (OSError, ValueError, ArithmeticError, RuntimeError, ImportError, TypeError,
            SyntaxError, KeyError, AttributeError, IndexError):
        print("Deney durdu · Dosya, veri biçimi veya bileşen doğrulanamadı.", file=sys.stderr)
        sys.exit(2)

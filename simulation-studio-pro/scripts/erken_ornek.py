"""Erken uyarı deneyi için sentetik kesit üretir. Araçlar, tarihler, puanlar ve arızalar kurgudur.

sinyalli  Gizli kusur bir süre sonra arızaya döner. Mekanik kusur gözlem puanını, elektrik kusuru bildirim sayısını artırır.
          Sinyal bilerek kuruldu: deneyin olumlu yolunu gösterir, sahada böyle bir ilişki olduğunu göstermez.
sinyalsiz Arıza bütün araçlarda aynı sabit olasılıkla gelir. Gözlem ve bildirim yalnız gürültüdür.
seyrek    Sinyalli ile aynı düzen, kusur ve ani arıza on beşte bir sıklıkta.
"""
from datetime import date, timedelta
import json
from math import exp
from pathlib import Path
from random import Random

from site_plan import digest

ROOT = Path(__file__).resolve().parents[1]
BAS = date(2024, 1, 1)
TOHUM = 20261228
TURLER = ("sinyalli", "sinyalsiz", "seyrek")
GRUPLAR = dict(elektrik="Elektrikli", dizel="Dizel", cift="Çift modlu")
GECIKME = (0, 0, 0, 0, 0, 1, 1, 1, 3, 9)  # Kayda giriş gecikmesi, gün.


def arac_uret(no, tur, tohum, hafta):
    """Gün gün yürür. Arıza ve bakım gün başında başlar, sayaç yalnız çalışırken artar."""
    r, son = Random(f"{tohum}/{tur}/{no}"), 7 * hafta
    sec = lambda dizi: dizi[int(r.random() * len(dizi))]
    arasi = lambda a, b: a + int(r.random() * (b - a + 1))
    sinyal, seyreklik = tur != "sinyalsiz", 15 if tur == "seyrek" else 1
    giris = {37: 7 * (hafta // 3), 38: 7 * (hafta // 2)}.get(no, 0)
    cikis = {5: son - 7 * 20 + 3, 17: son - 7 * 9 + 2}.get(no)
    bit, gun = son if cikis is None else cikis, lambda g: (BAS + timedelta(days=g)).isoformat()
    carpan = exp(r.gauss(0, .25)) if sinyal else 1.0
    gunluk, puan = arasi(9, 12), 34 + r.gauss(0, 4)
    sayac = arasi(2000, 9000)
    bakim_sayac, hedef, kusur, hazir, calisti, olculen = sayac - arasi(0, 400), arasi(620, 780), None, giris, False, giris + arasi(0, 13)
    basladi = 0  # Kusurun başladığı gün. Arızaya dönmesi en az 12 gün sürer.
    okumalar, olaylar, sayi = [[gun(giris - 1), sayac]], [], dict(F=0, B=0, G=0, S=0, X=0)

    def ekle(harf, **alan):
        sayi[harf] += 1
        olaylar.append(dict(id=f"{harf}{no:02d}-{sayi[harf]:03d}", **alan))

    def kaydet(g):
        return min(g + sec(GECIKME), son - 1)

    for g in range(giris, bit):
        if g >= hazir:
            aralik = sayac - bakim_sayac
            arizalanir = r.random() < 1 - exp(-(carpan * .0008 / seyreklik + (.12 if kusur and g - basladi >= 12 else 0) if sinyal else .0088))
            if calisti and arizalanir:
                sure, acilis = arasi(2, 7), arasi(0, 1)
                donus, teyit = g + sure, kaydet(g)
                kapanis = max(donus, teyit) + arasi(0, 2)
                kapali = donus <= bit and kapanis < son
                ekle("F", tur="ariza", tarih=gun(g), teyit=gun(teyit), sayac=sayac, is_emri=dict(
                    no=f"IE{no:02d}-{sayi['F'] + 1:03d}", acilis=gun(min(g + acilis, son - 1)), donus=gun(donus) if kapali else None, kapanis=gun(kapanis) if kapali else None,
                    is_saati=arasi(4, 10 * sure) if kapali else None))
                hazir, kusur, calisti = donus if kapali else son + 1, None, False
            elif calisti and aralik >= hedef and g + 2 <= bit:
                donus = g + arasi(1, 2)
                ekle("B", tur="bakim", tarih=gun(g), donus=gun(donus), kayit=gun(min(donus + arasi(0, 2), son - 1)), sayac=sayac)
                hazir, bakim_sayac, hedef, calisti = donus, sayac, arasi(620, 780), False
                kusur = kusur if r.random() < .3 else None
            else:
                if sinyal and not kusur and r.random() < carpan * .010 * (.4 + 1.2 * aralik / 700) / seyreklik:
                    kusur, basladi = sec(("mekanik", "elektrik")), g
                sabah = sayac
                sayac += max(1, gunluk + arasi(-2, 2) - (5 if g % 7 == 6 else 0))
                calisti = True
                if r.random() < (.30 if kusur == "elektrik" else .02):
                    ekle("S", tur="bildirim", tarih=gun(g), kayit=gun(kaydet(g)))
                if r.random() < .0006:
                    ekle("X", tur="ariza", tarih=gun(g), teyit=None, sayac=sabah, is_emri=None)
                if g >= olculen:
                    deger = puan + r.gauss(0, 6) + (30 if kusur == "mekanik" else 0)
                    ekle("G", tur="gozlem", tarih=gun(g), kayit=gun(min(g + arasi(1, 3), son - 1)), deger=max(0, min(100, round(deger))))
                    olculen = g + arasi(9, 13)
        sinirda = g + 1 in (bit, son, 7 * DIS)
        if sinirda or g % 7 == 6 and r.random() >= .03:
            okumalar.append([gun(g), sayac])
    return dict(id=f"A{no:02d}", grup=("elektrik", "dizel", "elektrik", "dizel", "cift")[no % 5], giris=gun(giris),
                cikis=None if cikis is None else gun(cikis), okumalar=okumalar, olaylar=olaylar)


HAFTA, AYAR, DIS = 156, 60, 78  # Üç yıllık kesit. Ayar ve dış dönemin ilk haftaları.


def uret(tur="sinyalli", tohum=TOHUM, hafta=HAFTA, arac=40):
    araclar = [arac_uret(no, tur, tohum, hafta) for no in range(1, arac + 1)]
    plan = json.loads((ROOT / "examples" / "rota.json").read_text(encoding="utf-8"))
    gun = lambda h: (BAS + timedelta(days=7 * h)).isoformat()
    return dict(
        sema="erken-uyari-1", veri="sentetik", birim=dict(tarih="gun", calisma="saat", onarim="saat", gozlem="puan"),
        kaynak=dict(ad="Sentetik filo kesiti, " + tur, surum="1", kesit=gun(hafta), salt_okunur=True, amac="inceleme-denemesi", araclar_sha256=digest(araclar)),
        donem=dict(bas=gun(0), ayar=gun(AYAR), dis=gun(DIS), son=gun(hafta)), ufuk_hafta=1, ufuk_kontrol=2, olgunluk_gun=14,
        kapasite=dict(ana=5, secenekler=[3, 5, 8, 12]),
        karar=dict(asgari_fark_100=1, yakalama_degeri=8, inceleme_yuku=1, asgari_olay_egitim=30, asgari_olay_dis=20, onyukleme=4000, tohum=7),
        inceleme=dict(islem="bakim", sure_dk=150, gunler=[1, 2, 3]), gunluk_plan=plan,
        senaryolar=[dict(id="plan", ad="Plandaki vardiya", ekip_yok=[], hat_kapali=[]),
                    dict(id="aksam_yok", ad="Akşam bakım ekibi yok", ekip_yok=["E4"], hat_kapali=[]),
                    dict(id="sabah_yok", ad="Sabah bakım ekibi yok", ekip_yok=["E2"], hat_kapali=[]),
                    dict(id="hat_yarim", ad="Bakım hattı 14:00'e kadar kapalı", ekip_yok=[], hat_kapali=[["H1", "06:00", "14:00"]])],
        beyan=dict.fromkeys(("yetki", "teknik_limit", "maliyet", "esik", "uzman", "emniyet")), gruplar=GRUPLAR, araclar=araclar)

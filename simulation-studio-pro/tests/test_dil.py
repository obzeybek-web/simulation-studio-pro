"""Ortak model dili: her kuralın bir ret örneği, geri okumada her sayı, takma adlar ve taslak denetimi.

Sorular uydurmadır. VAKALAR'daki her sağlam taslak "hazir" olmalı, her bozulmuş hâli geri çevrilmelidir.
"""
import copy
import json
from pathlib import Path
import re
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import dil


def S(x): return {"dagilim": "sabit", "deger": x}
def U(x): return {"dagilim": "ustel", "ortalama": x}
def D(a, b): return {"dagilim": "duzgun", "alt": a, "ust": b}
def G(a, t, b): return {"dagilim": "ucgen", "alt": a, "tepe": t, "ust": b}
def E(k, x): return {"dagilim": "erlang", "k": k, "ortalama": x}
def O(ad="bekleme_ort", tur=None, kaynak=None, esik=None): return {"ad": ad, "tur": tur, "kaynak": kaynak, "esik": esik}
def kaynak(ad, adet, acik=None, dongu=None): return {"ad": ad, "adet": adet, "vardiya": acik and {"dongu": dongu, "acik": acik}}
def asama(ad, *kaynaklar, sinir=None): return {"ad": ad, "kaynaklar": list(kaynaklar), "sinir": sinir}
def tur(ad, gelis, *sure, oncelik=1, sabir=None, ilk=None): return {"ad": ad, "gelis": gelis, "ilk": ilk, "sure": list(sure), "oncelik": oncelik, "sabir": sabir}
def is_(ad, an, sure=None, tur="Araç", kaynaklar=None): return {"ad": ad, "tur": tur, "an": an, "sure": sure, "kaynaklar": kaynaklar}
def adet_karari(*secenekler, kaynak="Usta"): return {"alan": "adet", "kaynak": kaynak, "secenekler": list(secenekler)}
def kisit(olcu, sinir, deger): return {"olcu": olcu, "sinir": sinir, "deger": deger}


def model(turler, kaynaklar=None, asamalar=None, **ek):
    """Tek tür, tek kaynak ve tek aşama varsayan kısa model yazımı."""
    m = {"sema": "model-1", "kaynaklar": kaynaklar or [kaynak("Usta", 1)], "asamalar": asamalar or [asama("Onarım", "Usta")], "turler": turler,
         "isler": None, "kural": "sira", "esitlik": "satir", "tasma": True, "ufuk": 110000, "isinma": 10000, "tekrar": 30, "tohum": 987654321,
         "karar": None, "olculer": [O()], "amac": None, "kisitlar": []}
    m.update(ek)
    return m


GUN = {"isinma": 0, "tekrar": 200}
LISTE = {"ufuk": None, "isinma": 0, "tekrar": 1}
KISA = O("bekleme_ort")
T, US = "/turler/0", "/kaynaklar/0"
AD, GEL, SUR = f"{US}/adet", f"{T}/gelis/ortalama", f"{T}/sure/0"

# (soru, model, dayanak [(alan, söz, hesap[, sıra])], kullanılmayan sözler). Varsayımlar ufuk 110000 ise ve VARSAYILAN'da yazılıysa eklenir.
VAKALAR = [
    ("3 numaralı atölyeye saatte 6 araç geliyor, onarım ortalama 8 dakika, 2 usta var. Ortalama ne kadar beklenir?",
     model([tur("Araç", U(10), U(8))], [kaynak("Usta", 2)]),
     [(GEL, "saatte 6 araç", "60/6"), (f"{SUR}/ortalama", "ortalama 8 dakika", "8"), (AD, "2 usta", "2")], ["3 numaralı"]),
    ("Ortalama on beş dakikada bir vagon gelir. Bakım on ile yirmi dakika arası sürer. Bir usta çalışıyor.",
     model([tur("Vagon", U(15), D(10, 20))]),
     [(GEL, "on beş dakikada bir", "15"), (f"{SUR}/alt", "on ile yirmi dakika", "10"), (f"{SUR}/ust", "on ile yirmi dakika", "20"), (AD, "Bir usta", "1")], []),
    ("Günde 40 araç gelir, bir buçuk saat sürer, dört usta var.",
     model([tur("Araç", U(36), S(90))], [kaynak("Usta", 4)]),
     [(GEL, "Günde 40 araç", "1440/40"), (f"{SUR}/deger", "bir buçuk saat", "1.5*60"), (AD, "dört usta", "4")], []),
    ("Atölye her gün 08.00–17.30 açık, saatte 4 lokomotif geliyor, muayene 12,5 dk sürer, 3 ekip var.",
     model([tur("Lokomotif", U(15), S(12.5))], [kaynak("Usta", 3, [[0, 570]], 1440)]),
     [(f"{US}/vardiya/acik/0/1", "08.00–17.30", "17*60+30-8*60"), (GEL, "saatte 4 lokomotif", "60/4"), (f"{SUR}/deger", "12,5 dk", "12.5"), (AD, "3 ekip", "3")], []),
    ("Mesai 08:30-12:00 ve 13:00-17:00. Haftada 7 gün. Tam 20 dakikada bir araç gelir, 15 dakika sürer, tek tamirci.",
     model([tur("Araç", S(20), S(15))], [kaynak("Usta", 1, [[0, 210], [270, 510]], 1440)], tekrar=1),
     [(f"{US}/vardiya/acik/0/1", "08:30-12:00", "12*60-(8*60+30)"), (f"{US}/vardiya/acik/1/0", "08:30-12:00 ve 13:00-17:00", "13*60-8*60-30"),
      (f"{US}/vardiya/acik/1/1", "08:30-12:00 ve 13:00-17:00", "17*60-8*60-30"), (f"{T}/gelis/deger", "20 dakikada bir", "20"),
      (f"{SUR}/deger", "15 dakika", "15"), (AD, "tek tamirci", "1")], ["7 gün"]),
    ("Usta sayısını ikiden üçe ya da dörde çıkarsak bekleme ne olur? Saatte 5 araç, ortalama 20 dk iş.",
     model([tur("Araç", U(12), U(20))], [kaynak("Usta", 2)], karar=adet_karari(2, 3, 4), amac={"yon": "kucult", "olcu": KISA}),
     [(AD, "ikiden", "2"), ("/karar/secenekler/0", "ikiden üçe", "2"), ("/karar/secenekler/1", "üçe", "3"), ("/karar/secenekler/2", "dörde", "4"),
      (GEL, "Saatte 5 araç", "60/5"), (f"{SUR}/ortalama", "20 dk", "20")], []),
    ("SAATTE İKİ ARAÇ GELİR, ALTI DAKİKA SÜRER, IKI USTA VAR.",
     model([tur("Araç", U(30), S(6))], [kaynak("Usta", 2)]),
     [(GEL, "SAATTE İKİ ARAÇ", "60/2"), (f"{SUR}/deger", "ALTI DAKİKA", "6"), (AD, "IKI USTA", "2")], []),
    ("gunde yirmi dort arac geliyor, onarim ucer saat degil kirk bes dakika surer, uc usta var",
     model([tur("Araç", U(60), S(45))], [kaynak("Usta", 3)]),
     [(GEL, "gunde yirmi dort arac", "1440/24"), (f"{SUR}/deger", "kirk bes dakika", "45"), (AD, "uc usta", "3")], ["ucer saat"]),
    ("Yılda 1.250 işlem yapan 2. hatta ortalama 1.000 dakikada bir arıza olur. Onarım en az 100, çoğu kez 150, en çok 300 dakika. 1 kişi bakar.",
     model([tur("Arıza", U(1000), G(100, 150, 300))]),
     [(GEL, "1.000 dakikada bir", "1000"), (f"{SUR}/alt", "en az 100", "100"), (f"{SUR}/tepe", "çoğu kez 150", "150"), (f"{SUR}/ust", "en çok 300", "300"), (AD, "1 kişi", "1")],
     ["1.250 işlem", "2. hatta"]),
    ("K2 kapısına onbeş dakikada bir (ortalama) kamyon gelir; tartı ikibuçuk dakika. 1 kantar.",
     model([tur("Kamyon", U(15), S(2.5))]),
     [(GEL, "onbeş dakikada bir", "15"), (f"{SUR}/deger", "ikibuçuk dakika", "2.5"), (AD, "1 kantar", "1")], ["K2"]),
    ("Önce yıkama (1 peron, 10 dk), sonra onarım (2 usta, ortalama 25 dk). Saatte 3 araç gelir.",
     model([tur("Araç", U(20), S(10), U(25))], [kaynak("Peron", 1), kaynak("Usta", 2)], [asama("Yıkama", "Peron"), asama("Onarım", "Usta")]),
     [(AD, "1 peron", "1"), (f"{SUR}/deger", "10 dk", "10"), ("/kaynaklar/1/adet", "2 usta", "2"), (f"{T}/sure/1/ortalama", "ortalama 25 dk", "25"), (GEL, "Saatte 3 araç", "60/3")], []),
    ("Acil araç saatte 1, normal araç saatte 4 gelir. Acil olan önce. İkisi de 10 dakika sürer, iki usta var.",
     model([tur("Acil", U(60), S(10)), tur("Normal", U(15), S(10), oncelik=2)], [kaynak("Usta", 2)]),
     [(GEL, "Acil araç saatte 1", "60/1"), ("/turler/1/gelis/ortalama", "saatte 4", "60/4"), (f"{SUR}/deger", "10 dakika", "10"), ("/turler/1/sure/0/deger", "10 dakika", "10"), (AD, "iki usta", "2")], []),
    ("Müşteri 15 dakikadan çok beklemez. Dakikada 1 müşteri, işlem ortalama 90 saniye, 4 kişilik bekleme yeri, 2 gişe.",
     model([tur("Müşteri", U(1), U(1.5), sabir=S(15))], [kaynak("Usta", 2)], [asama("Gişe", "Usta", sinir=4)], olculer=[O("red_pay"), O("terk_pay")]),
     [(f"{T}/sabir/deger", "15 dakikadan", "15"), (GEL, "Dakikada 1 müşteri", "1"), (f"{SUR}/ortalama", "90 saniye", "90/60"), ("/asamalar/0/sinir", "4 kişilik", "4"), (AD, "2 gişe", "2")], []),
    ("Bekleme yeri yok. Saatte on iki araç, üç peron, ortalama yarım saat iş.",
     model([tur("Araç", U(5), U(30))], [kaynak("Usta", 3)], [asama("Peron", "Usta", sinir=0)]),
     [("/asamalar/0/sinir", "Bekleme yeri yok", "0"), (GEL, "Saatte on iki araç", "60/12"), (AD, "üç peron", "3"), (f"{SUR}/ortalama", "yarım saat", "0.5*60")], []),
    ("Bugünkü işler: 08.00'de 30 dk, 08.10'da 20 dk, 08.45'te 15 dk. Bir usta var, kısa iş önce yapılırsa kim ne kadar bekler?",
     model([tur("Araç", None, None)], isler=[is_("İş 1", 0, [30]), is_("İş 2", 10, [20]), is_("İş 3", 45, [15])], kural="kisa", **LISTE),
     [("/isler/0/an", "08.00", "8*60-8*60"), ("/isler/0/sure/0", "30 dk", "30"), ("/isler/1/an", "08.00'de 30 dk, 08.10", "8*60+10-8*60"), ("/isler/1/sure/0", "20 dk", "20"),
      ("/isler/2/an", "08.45", "08*60+45-08*60"), ("/isler/2/sure/0", "15 dk", "15"), (AD, "Bir usta", "1")], []),
    ("8 saatte kaç araç biter? Ortalama yirmi beş dakikada bir gelir, bakım 35 dakika, 2 kanal.",
     model([tur("Araç", U(25), S(35))], [kaynak("Usta", 2)], ufuk=480, olculer=[O("biten")], **GUN),
     [("/ufuk", "8 saatte", "8*60"), (GEL, "yirmi beş dakikada bir", "25"), (f"{SUR}/deger", "35 dakika", "35"), (AD, "2 kanal", "2")], []),
    ("Bir günde ne olur? Tekneler ortalama 2 saatte bir yanaşır, boşaltma 3 saat 20 dakika sürer, 2 rıhtım var. 2026 yılı planı.",
     model([tur("Tekne", U(120), S(200))], [kaynak("Usta", 2)], ufuk=1440, **GUN),
     [("/ufuk", "Bir günde", "1*1440"), (GEL, "2 saatte bir", "2*60"), (f"{SUR}/deger", "3 saat 20 dakika", "3*60+20"), (AD, "2 rıhtım", "2")], ["2026 yılı"]),
    ("Bekleyenlerin %5'inden azı 20 dakikayı aşsın istiyorum. 2, 3 veya 4 usta denensin. Saatte 7,5 araç, ortalama 12 dk.",
     model([tur("Araç", U(8), U(12))], [kaynak("Usta", 2)], karar=adet_karari(2, 3, 4), amac={"yon": "kucult", "olcu": O("kaynak_adedi", kaynak="Usta")},
           kisitlar=[kisit(O("asan_pay", esik=20), "en_cok", .05)]),
     [("/kisitlar/0/deger", "%5", "5/100"), ("/kisitlar/0/olcu/esik", "20 dakikayı", "20"), (AD, "2, 3 veya 4 usta", "2"), ("/karar/secenekler/0", "2, 3 veya 4", "2"),
      ("/karar/secenekler/1", "2, 3 veya 4", "3"), ("/karar/secenekler/2", "2, 3 veya 4", "4"), (GEL, "Saatte 7,5 araç", "60/7.5"), (f"{SUR}/ortalama", "ortalama 12 dk", "12")], []),
    ("Yüzde on ret kabul. Saatte 30 çağrı, konuşma ortalama 3,5 dakika, 2 operatör, 5 kişi bekleyebilir.",
     model([tur("Çağrı", U(2), U(3.5))], [kaynak("Usta", 2)], [asama("Çağrı", "Usta", sinir=5)], kisitlar=[kisit(O("red_pay"), "en_cok", .1)]),
     [("/kisitlar/0/deger", "Yüzde on", "10/100"), (GEL, "30 çağrı", "60/30"), (f"{SUR}/ortalama", "3,5 dakika", "3.5"), (AD, "2 operatör", "2"), ("/asamalar/0/sinir", "5 kişi", "5")], []),
    ("Yüz elli dakikada bir tren (düzenli), boşaltma bin iki yüz saniye, 1 vinç. Usta 2 numaralı peronda.",
     model([tur("Tren", S(150), S(20))], tekrar=1),
     [(f"{T}/gelis/deger", "Yüz elli dakikada bir", "150"), (f"{SUR}/deger", "bin iki yüz saniye", "1200/60"), (AD, "1 vinç", "1")], ["2 numaralı"]),
    ("Ayda bir değil, haftada 21 parça gelir; işleme 4,5 saat, bir tezgâh.",
     model([tur("Parça", U(480), S(270))]),
     [(GEL, "haftada 21 parça", "10080/21"), (f"{SUR}/deger", "4,5 saat", "4.5*60"), (AD, "bir tezgâh", "1")], []),
    ("Beş altı değil tam yedi dakikada bir servis gelir, yolcu inişi çeyrek saat, 3 cep.",
     model([tur("Servis", S(7), S(15))], [kaynak("Usta", 3)], tekrar=1),
     [(f"{T}/gelis/deger", "yedi dakikada bir", "7"), (f"{SUR}/deger", "çeyrek saat", "0.25*60"), (AD, "3 cep", "3")], ["Beş altı"]),
    ("Atölye sekiz buçukta açılır on yediye kadar çalışır, her gün. Yetişmeyecek iş başlamaz. Saatte 2 araç, 25 dakika, 1 usta.",
     model([tur("Araç", U(30), S(25))], [kaynak("Usta", 1, [[0, 510]], 1440)], tasma=False),
     [(f"{US}/vardiya/acik/0/1", "sekiz buçukta açılır on yediye", "17*60-8.5*60"), (GEL, "Saatte 2 araç", "60/2"), (f"{SUR}/deger", "25 dakika", "25"), (AD, "1 usta", "1")], []),
    ("Ön kontrol 5 dk, asıl bakım 40 dk. Araçlar ortalama yarım saatte bir. 1 kontrolör, 2 usta. Uç birimde sorun yok.",
     model([tur("Araç", U(30), S(5), S(40))], [kaynak("Kontrolör", 1), kaynak("Usta", 2)], [asama("Kontrol", "Kontrolör"), asama("Bakım", "Usta")]),
     [(f"{SUR}/deger", "5 dk", "5"), (f"{T}/sure/1/deger", "40 dk", "40"), (GEL, "yarım saatte bir", "0.5*60"), (AD, "1 kontrolör", "1"), ("/kaynaklar/1/adet", "2 usta", "2")], []),
    ("Hasta sabrı ortalama 40 dakika. 6 dakikada bir hasta (ortalama), muayene 8-14 dk, 2 hekim, poliklinik 5.",
     model([tur("Hasta", U(6), D(8, 14), sabir=U(40))], [kaynak("Usta", 2)]),
     [(f"{T}/sabir/ortalama", "40 dakika", "40"), (GEL, "6 dakikada bir", "6"), (f"{SUR}/alt", "8-14 dk", "8"), (f"{SUR}/ust", "8-14 dk", "14"), (AD, "2 hekim", "2")], ["poliklinik 5"]),
    ("İki tür iş var: kısa iş 4 dk (saatte 6), uzun iş 12 dk (saatte 2). 1 makine. Kısa önce mi, sırayla mı daha iyi?",
     model([tur("Kısa", U(10), S(4)), tur("Uzun", U(30), S(12))], karar={"alan": "kural", "kaynak": None, "secenekler": ["sira", "kisa"]}, amac={"yon": "kucult", "olcu": KISA}),
     [(f"{SUR}/deger", "4 dk", "4"), (GEL, "saatte 6", "60/6"), ("/turler/1/sure/0/deger", "12 dk", "12"), ("/turler/1/gelis/ortalama", "saatte 2", "60/2"), (AD, "1 makine", "1")], ["İki tür"]),
    ("12.05.2026 tarihli plan: 10 000 dakikada bir büyük bakım (ortalama), 2 gün sürer, 1 ekip.",
     model([tur("Bakım", U(10000), S(2880))]),
     [(GEL, "10 000 dakikada", "10*1000"), (f"{SUR}/deger", "2 gün", "2*1440", 1), (AD, "1 ekip", "1")], ["12.05.2026"]),
    ("Usta sayısı 2,3,4 olsun, hangisi? Saatte 9 araç, tam 10 dakika.",
     model([tur("Araç", U(60 / 9), S(10))], [kaynak("Usta", 2)], karar=adet_karari(2, 3, 4), amac={"yon": "buyult", "olcu": O("biten")}),
     [(AD, "2,3,4", "2"), ("/karar/secenekler/0", "2", "2"), ("/karar/secenekler/1", "3", "3"), ("/karar/secenekler/2", "2,3,4", "4"), (GEL, "9 araç", "60/9"), (f"{SUR}/deger", "10 dakika", "10")], []),
    ("İki üç tamirci düşünüyorum. Bir saatte 3 araç gelir, onarım ort. 1½ saat değil 25 dk.",
     model([tur("Araç", U(20), U(25))], [kaynak("Usta", 2)], karar=adet_karari(2, 3)),
     [(AD, "İki", "2"), ("/karar/secenekler/0", "İki", "2"), ("/karar/secenekler/1", "üç tamirci", "3"), (GEL, "Bir saatte 3 araç", "60/3"), (f"{SUR}/ortalama", "25 dk", "25")], ["1½ saat"]),
    ("Kaç usta gerekir? Saatte 10 araç gelir, onarım ortalama 15 dakika. Bekleme 10 dakikayı geçmesin. Şimdi 3 usta var.",
     model([tur("Araç", U(6), U(15))], [kaynak("Usta", 3)], karar=adet_karari(3, 4, 5, 6), amac={"yon": "kucult", "olcu": O("kaynak_adedi", kaynak="Usta")}, kisitlar=[kisit(O(), "en_cok", 10)]),
     [(GEL, "10 araç", "60/10"), (f"{SUR}/ortalama", "15 dakika", "15"), ("/kisitlar/0/deger", "10", "10", 2), (AD, "3 usta", "3"), ("/karar/secenekler/0", "3 usta", "3")], []),
    ("Depoda ikişer kişilik üç ekip var. Kırk dakikada bir TIR, boşaltma 1 saat 10 dakika; on ikişer palet.",
     model([tur("TIR", U(40), S(70))], [kaynak("Usta", 3)]),
     [(AD, "üç ekip", "3"), (GEL, "Kırk dakikada bir", "40"), (f"{SUR}/deger", "1 saat 10 dakika", "1*60+10")], ["ikişer kişilik", "on ikişer palet"]),
    ("Günde 1.440 yolcu, turnike 0,5 dakika, yirmi bir turnike yerine 2 turnike.",
     model([tur("Yolcu", U(1), S(.5))], [kaynak("Usta", 2)]),
     [(GEL, "1.440 yolcu", "1440/1440"), (f"{SUR}/deger", "0,5 dakika", "0.5"), (AD, "2 turnike", "2")], ["yirmi bir turnike"]),
    ("İlk araç 15. dakikada gelir, sonra düzenli 30 dakikada bir. Süre 20 dk. 1 usta. 10 saat izleyelim.",
     model([tur("Araç", S(30), S(20), ilk=15)], ufuk=600, isinma=0, tekrar=1),
     [(f"{T}/ilk", "15. dakikada", "15"), (f"{T}/gelis/deger", "30 dakikada bir", "30"), (f"{SUR}/deger", "20 dk", "20"), (AD, "1 usta", "1"), ("/ufuk", "10 saat", "10*60")], []),
    ("Doluluk yüzde 85'i geçmesin. Yirmi dört saat açığız. On beşer dakikalık işler, saatte 5 iş, 2 tezgâh.",
     model([tur("İş", U(12), S(15))], [kaynak("Usta", 2)], olculer=[O("doluluk", kaynak="Usta")], kisitlar=[kisit(O("doluluk", kaynak="Usta"), "en_cok", .85)]),
     [("/kisitlar/0/deger", "yüzde 85", "85/100"), (f"{SUR}/deger", "On beşer dakikalık", "15"), (GEL, "saatte 5 iş", "60/5"), (AD, "2 tezgâh", "2")], ["Yirmi dört saat"]),
]
VARSAYILAN = {29: ["/karar/secenekler/1", "/karar/secenekler/2", "/karar/secenekler/3"]}


def taslak(no):
    soru, m, dayanak, kullanilmayan = VAKALAR[no]
    varsayim = VARSAYILAN.get(no, []) + (["/ufuk"] if m["ufuk"] == 110000 else [])
    return copy.deepcopy({
        "sema": "taslak-1", "soru": soru, "model": m,
        "dayanak": [{"alan": a, "soz": s, "sira": sira[0] if sira else 1, "hesap": h} for a, s, h, *sira in dayanak],
        "kullanilmayan": [{"soz": s, "sira": 1, "neden": "hesaba girmiyor"} for s in kullanilmayan],
        "varsayim": [{"alan": a, "neden": "söylenmedi"} for a in varsayim], "eksik": []})


def eksik_taslak(*kodlar, soru="Saatte 6 araç geliyor, kaç usta gerekir?"):
    return {"sema": "taslak-1", "soru": soru, "model": None, "dayanak": [], "kullanilmayan": [], "varsayim": [], "eksik": [{"kod": k, "soru": "Ne kadar sürüyor?"} for k in kodlar]}


def sayilar(x, yol=""):
    """Sınanan koddan bağımsız gezinti: (yol, sayı)."""
    if isinstance(x, dict):
        return [s for k, v in x.items() for s in sayilar(v, f"{yol}/{k}")]
    if isinstance(x, list):
        return [s for i, v in enumerate(x) for s in sayilar(v, f"{yol}/{i}")]
    return [] if isinstance(x, (bool, str)) or x is None else [(yol, x)]


def koy(m, yol, deger):
    """Yoldaki değeri değiştirir, "SIL" ise anahtarı çıkarır."""
    *bas, son = [int(p) if p.isdigit() else p for p in yol.split("/")[1:]]
    for p in bas:
        m = m[p]
    if deger == "SIL":
        m.pop(son)
    else:
        m[son] = deger


def genis():
    """Her alanı dolu model."""
    return model(
        [tur("Araç", U(10), S(5), U(20), sabir=E(3, 45), ilk=7), tur("Vagon", D(31, 33), None, G(11, 12, 13), oncelik=2), tur("Dış", None, S(6), None, oncelik=3)],
        [kaynak("Ayşe", 2, [[0, 541], [600, 700]], 1441), kaynak("Mehmet", 3, [[5, 50], [51, None]]), kaynak("Peron 9", 4)],
        [asama("Yıkama", "Peron 9", sinir=17), asama("Tamir", "Ayşe", "Mehmet")],
        isler=[is_("34 ABC", 19, None), is_("35 DEF", 21.25, [22, 23.5], "Dış")], karar=adet_karari(2, 8, 9, kaynak="Ayşe"),
        olculer=[O(), O("asan_pay", "Vagon", esik=26), O("doluluk", kaynak="Mehmet"), O("biten")], amac={"yon": "kucult", "olcu": O("bekleme_en_uzun", "Araç")},
        kisitlar=[kisit(O("red_pay"), "en_cok", .07), kisit(O("sistem_ort", "Araç"), "en_az", 28), kisit(O("kaynak_adedi", kaynak="Ayşe"), "en_cok", 29)])


def tek_is():
    return model([tur("Araç", None, S(5))], isler=[is_("İş 1", 3)], **LISTE)


class Denetle(unittest.TestCase):
    def ret(self, m, alan):
        with self.assertRaises(dil.ModelHatasi) as h:
            dil.denetle(m)
        self.assertEqual(h.exception.alan, alan, str(h.exception))
        self.assertIn(h.exception.kod, dil.ILETI)
        return str(h.exception)

    def test_saglam(self):
        for m in (genis(), tek_is(), *(v[1] for v in VAKALAR)):
            dil.denetle(m)

    def test_tek_alan(self):
        """Geniş modelde tek alanı bozar: (yol, değer[, beklenen alan])."""
        for yol, deger, *alan in [
            ("/sema", "model-2"), ("/tohum", "SIL", "/"), ("/fazla", 1, "/"), ("/kaynaklar/0/gizli ad", 1, "/kaynaklar/0"), ("/kaynaklar", []), ("/kaynaklar", None),
            ("/kaynaklar/0/adet", True), ("/kaynaklar/0/adet", 0), ("/kaynaklar/0/adet", 1001), ("/kaynaklar/0/adet", 2.0), ("/kaynaklar/0/ad", "Mehmet", "/kaynaklar/1/ad"),
            ("/kaynaklar/0/ad", "a" * 49), ("/kaynaklar/0/ad", "a@b"), ("/kaynaklar/0/ad", ["x"]), ("/kaynaklar/0/vardiya/dongu", 0), ("/kaynaklar/0/vardiya/dongu", 650, "/kaynaklar/0/vardiya/acik/1/1"),
            ("/kaynaklar/0/vardiya/acik", []), ("/kaynaklar/0/vardiya/acik/1/0", 540), ("/kaynaklar/0/vardiya/acik/1/1", 600), ("/kaynaklar/0/vardiya/acik/1/1", None),
            ("/kaynaklar/1/vardiya/acik/0/1", None, "/kaynaklar/1/vardiya/acik/1/0"), ("/kaynaklar/0/vardiya/dongu", .001, "/kaynaklar/0/vardiya/acik/0/1"), ("/kaynaklar/0/vardiya/acik/0", [1]),
            ("/asamalar/0/sinir", -1), ("/asamalar/0/sinir", 1.5), ("/asamalar/0/sinir", False), ("/asamalar/1/kaynaklar/0", "Yok"), ("/asamalar/1/kaynaklar", []), ("/asamalar/1/kaynaklar/1", "Ayşe"),
            ("/asamalar/1/ad", "Yıkama"), ("/turler/0/gelis/ortalama", 0), ("/turler/0/gelis/ortalama", float("nan")), ("/turler/0/gelis/ortalama", float("inf")), ("/turler/0/gelis/ortalama", 1e10),
            ("/turler/0/gelis/ortalama", 10**400), ("/turler/0/gelis/ortalama", "10"), ("/turler/0/gelis", S(0), "/turler/0/gelis/deger"), ("/turler/0/gelis/dagilim", "normal", "/turler/0/gelis"),
            ("/turler/0/gelis/dagilim", ["ustel"], "/turler/0/gelis"), ("/turler/0/gelis/k", 3, "/turler/0/gelis"), ("/turler/1/gelis/ust", 31), ("/turler/1/sure/1/tepe", 14), ("/turler/1/sure/1/tepe", 10),
            ("/turler/0/sabir/k", 1), ("/turler/0/sabir/k", 21), ("/turler/0/sabir/k", 3.0), ("/turler/2/ilk", 5), ("/turler/1/sure/1", None, "/turler/1/sure"), ("/turler/0/sure", [S(5)]),
            ("/turler/0/oncelik", 0), ("/turler/0/oncelik", 10), ("/turler/1/ad", "Araç"), ("/isler", []), ("/isler/0/tur", "Yok"), ("/isler/0/an", -1), ("/isler/1/sure", [None, None]), ("/isler/1/sure", [1]),
            ("/isler/1/sure/0", True), ("/isler/1/ad", "34 ABC"), ("/isler/0/kaynaklar", ["Ayşe"]), ("/kural", "hizli"), ("/esitlik", "sira"), ("/tasma", 1), ("/ufuk", None), ("/ufuk", 0), ("/isinma", 110000),
            ("/tekrar", 9), ("/tekrar", 1001), ("/tekrar", 1), ("/tohum", -1), ("/tohum", 10**15 + 1), ("/tohum", 1.0), ("/karar/alan", "sure"), ("/karar/kaynak", None), ("/karar/secenekler", [2]),
            ("/karar/secenekler/1", 2), ("/karar/secenekler/1", True), ("/karar/secenekler", list(range(1, 12))), ("/olculer", []), ("/olculer", [O()] * 11), ("/olculer/0/ad", "bekleme"), ("/olculer/0/kaynak", "Ayşe"),
            ("/olculer/0/esik", 5), ("/olculer/1/esik", None), ("/olculer/1/tur", "Yok"), ("/olculer/2/kaynak", None), ("/olculer/2/tur", "Araç"), ("/amac/yon", "en_az"), ("/amac/olcu/ad", None),
            ("/kisitlar", [kisit(O(), "en_az", 1)] * 4), ("/kisitlar/0/sinir", "kucuk"), ("/kisitlar/0/deger", None), ("/kisitlar", None),
        ]:
            with self.subTest(yol=yol, deger=str(deger)[:30]):
                m = genis()
                koy(m, yol, deger)
                self.ret(m, alan[0] if alan else yol)

    def test_capraz(self):
        self.ret(model([tur("Araç", None, S(5))]), "/isler")
        self.ret(model([tur("Araç", None, None)], isler=[is_("İş 1", 3)], **LISTE), "/isler/0/sure")
        m = tek_is()
        dil.denetle(m | {"isler": [is_("İş 1", 3, kaynaklar=["Usta"])]})
        self.ret(m | {"isler": [is_("İş 1", 3, kaynaklar=["Usta", "Usta"])]}, "/isler/0/kaynaklar/1")
        self.ret(m | {"isinma": 1}, "/isinma")
        self.ret(m | {"tekrar": 10}, "/tekrar")
        self.ret(m | {"kaynaklar": [kaynak("Usta", 1, [[0, 5]], 10)]}, "/ufuk")
        kural = {"alan": "kural", "kaynak": None, "secenekler": ["sira", "kisa"]}
        dil.denetle(m | {"karar": kural})
        self.ret(m | {"karar": kural | {"kaynak": "Usta"}}, "/karar/kaynak")
        self.ret(m | {"olculer": [O("son_bitis", "Araç")]}, "/olculer/0/tur")

    def test_acilis_siniri(self):
        """Açılan aralık toplamı 100.000: sınırda geçer, bir fazlasında durur."""
        def m(ufuk): return model([tur("Araç", U(10), S(1))], [kaynak("Usta", 1, [[0, 1]], 2), kaynak("Yedek", 9, [[1, 2]], 2)], ufuk=ufuk)
        dil.denetle(m(100_000))
        self.ret(m(100_001), "/kaynaklar")
        self.ret(model([tur("Araç", U(10), S(1))], [kaynak("Usta", 1, [[0, 5e-324]], 5e-324)]), "/kaynaklar")

    def test_kural_secenekte(self):
        """Seçenekler ayrı ve en az iki olduğundan geçerli "kural" her zaman içindedir; iki seçenek de yazılmalıdır."""
        kural = {"alan": "kural", "kaynak": None, "secenekler": ["sira", "sira"]}
        self.ret(tek_is() | {"karar": kural}, "/karar/secenekler/1")

    def test_ileti_metin_tasimaz(self):
        m = genis()
        m["turler"][0]["Ali Veli 5551234567"] = 1
        self.assertNotIn("Ali", self.ret(m, "/turler/0"))
        for bozuk in (None, [], 5, "x", {}, {"sema": "model-1"}):
            self.ret(bozuk, "/")

    def test_belirli(self):
        self.assertTrue(dil.belirli(tek_is()))
        self.assertFalse(dil.belirli(genis()))
        m = model([tur("Araç", None, U(5))], isler=[is_("İş 1", 3, [4])], **LISTE)
        self.assertFalse(dil.belirli(m))  # İşlerin süresi ezse bile.


class Oku(unittest.TestCase):
    def test_her_sayi(self):
        """Her sayı, onu taşıyan alan değiştirilince değişen okumada kendi yazımıyla durur."""
        for m in (genis(), tek_is(), *(v[1] for v in VAKALAR)):
            for okunan in (m, dil.takmali(m)):
                metin = "\n".join(dil.oku(okunan))
                yazili = re.findall(r"\d+(?:,\d+)?(?:e-?\d+)?", metin)
                for yol, x in sayilar(m):
                    if yol != "/tohum":
                        self.assertIn(format(x, ".12g").replace(".", ","), yazili, yol)
                self.assertNotIn("987654321", metin)
                self.assertNotIn("None", metin)

    def test_hicbir_alan_unutulmaz(self):
        """Tek bir sayı değişince okuma da değişir: aynı sayı başka yerde yazılı diye eksik kalmaz."""
        m = genis()
        once = dil.oku(m)
        for yol, x in sayilar(m):
            y = copy.deepcopy(m)
            koy(y, yol, x + 1)
            (self.assertEqual if yol == "/tohum" else self.assertNotEqual)(dil.oku(y), once, yol)

    def test_cumleler(self):
        c = dil.oku(genis())
        for beklenen in ("Araç: Ortalama 10 dakikada bir gelir (saatte 6), aralıklar üstel.", "Vardiya bitince başlanan iş tamamlanır.",
                         "Yıkama kuyruğu: en çok 17 iş bekler, yer bulamayan geri çevrilir.", "Vagon, Yıkama: bu aşamaya uğramaz.",
                         "Karşılaştırılan seçenekler: Ayşe adedi 2, 8 ve 9."):
            self.assertIn(beklenen, c)
        self.assertIn("Koşu 110000 dakika (yaklaşık 76,39 gün) sürer.", c)
        self.assertIn("Vardiya bitmeden yetişmeyecek iş başlamaz.", dil.oku(model([tur("Araç", U(600), S(1))], tasma=False)))
        self.assertIn("Araç: Ortalama 600 dakikada bir gelir (günde 2,4), aralıklar üstel.", dil.oku(model([tur("Araç", U(600), S(1))])))

    def test_takma_ad(self):
        m = genis()
        once = copy.deepcopy(m)
        t = dil.takmali(m)
        self.assertEqual(m, once)
        dil.denetle(t)
        self.assertEqual(dil.belirli(t), dil.belirli(m))
        self.assertEqual(sayilar(t), sayilar(m))
        cikti = json.dumps(t, ensure_ascii=False) + "\n".join(dil.oku(t))
        for ad in ("Ayşe", "Mehmet", "Peron", "Yıkama", "Tamir", "Araç", "Vagon", "Dış", "ABC", "DEF"):
            self.assertNotIn(ad, cikti)
        self.assertEqual([t["asamalar"][1]["kaynaklar"], t["isler"][1]["ad"], t["isler"][1]["tur"], t["karar"]["kaynak"]], [["Kaynak 01", "Kaynak 02"], "İş 002", "Tür 03", "Kaynak 01"])
        dil.denetle(dil.takmali(t))  # Takma adlı modelde de koşar.


class Taslak(unittest.TestCase):
    def ret(self, t, kod):
        s = dil.taslak_denetle(t)
        self.assertEqual(s["durum"], "duzelt")
        self.assertIn(kod, [h["kod"] for h in s["hatalar"]], s)
        return s

    def test_saglam(self):
        for no in range(len(VAKALAR)):
            with self.subTest(no=no, soru=VAKALAR[no][0]):
                s = dil.taslak_denetle(taslak(no))
                self.assertEqual((s["durum"], s["hatalar"]), ("hazir", []))
                self.assertEqual(s["sayi"]["soruda"], s["sayi"]["bagli"] + s["sayi"]["kullanilmayan"])

    def test_bozulmus(self):
        """Her sağlam taslağın her dayanağı, sözü ve varsayımı tek tek bozulur."""
        for no in range(len(VAKALAR)):
            for i, d in enumerate(taslak(no)["dayanak"]):
                with self.subTest(no=no, dayanak=i):
                    t = taslak(no)
                    t["dayanak"].pop(i)
                    x = dict(sayilar(t["model"]))[d["alan"]]
                    if not (x == 0 and "/acik/" in d["alan"]):
                        self.assertIn({"kod": "DAYANAK-YOK", "alan": d["alan"]}, self.ret(t, "DAYANAK-YOK")["hatalar"])
                    if d["alan"] not in ("/ufuk",) and "/secenekler/" not in d["alan"]:
                        t["varsayim"].append({"alan": d["alan"], "neden": "x"})
                        self.assertIn({"kod": "VARSAYIM", "alan": d["alan"]}, self.ret(t, "VARSAYIM")["hatalar"])
                    t = taslak(no)
                    koy(t["model"], d["alan"], x + 1)
                    self.assertEqual(dil.taslak_denetle(t)["durum"], "duzelt")
                    t = taslak(no)
                    t["dayanak"][i]["soz"] += " qx"
                    self.assertIn({"kod": "SOZ-YOK", "dayanak": i}, self.ret(t, "SOZ-YOK")["hatalar"])
                    if x == int(x) and 1 < x <= 30 and not re.search(r"(?<!\d)1(?!\d)", d["soz"]):
                        t = taslak(no)
                        t["dayanak"][i]["hesap"] = "+".join("1" * int(x))  # Doğru sonuç, ama yalnız sabitlerle.
                        self.assertIn({"kod": "HESAP", "dayanak": i}, self.ret(t, "HESAP")["hatalar"])
            for i in range(len(taslak(no)["kullanilmayan"])):
                t = taslak(no)
                t["kullanilmayan"].pop(i)
                self.ret(t, "SAYI-KAYIP")
            for i in range(len(taslak(no)["varsayim"])):
                t = taslak(no)
                t["varsayim"].pop(i)
                self.ret(t, "DAYANAK-YOK")
            for ek in (" Ayrıca 37 vagon var.", " Ayrıca kırk üç vagon var.", " Ayrıca bir buçuk vagon.", " B7", " 06:15", " OTUZ", " Onbir kişi", " 4'er"):
                t = taslak(no)
                t["soru"] += ek
                self.ret(t, "SAYI-KAYIP")

    def test_sayi_yer(self):
        t = taslak(0)
        t["kullanilmayan"] = []
        self.assertEqual(dil.taslak_denetle(t)["hatalar"], [{"kod": "SAYI-KAYIP", "yer": 1}])

    def test_sayilar(self):
        """Metindeki sayılar: kaç tane, hangi değerler."""
        for metin, adet, degerler in [
            ("12", 1, {12}), ("2,5", 1, {2.5}), ("1.250", 1, {1250}), ("1.250.000,5", 1, {1250000.5}), ("17.30", 1, {17.3, 17, 30}), ("08:30", 2, {8, 30}), ("08.00", 1, {8, 0}),
            ("K2", 1, {2}), ("3.5", 1, {3.5}), ("0,25", 1, {.25}), ("0.125", 1, {.125}), ("45.99", 1, {45.99}), ("yüz elli", 1, {100, 50, 150}), ("iki buçuk", 1, {2, .5, 2.5}), ("2 buçuk", 1, {2, .5, 2.5}),
            ("bin dokuz yüz seksen dört", 1, None), ("onbeş", 1, {15}), ("elliyedi", 1, {57}), ("üçyüzkırkbeş", 1, {345}), ("yüz elliyedi", 1, {100, 57, 157, 150}), ("elli yedi", 1, {50, 7, 57}), ("5yüz", 1, {5, 100, 500}), ("onbir", 1, {11}),
            ("on on beş", 1, {10, 5, 15}), ("iki üç", 1, {2, 3}), ("iki, üç", 2, {2, 3}), ("10 bin", 1, {10, 1000, 10000}),
            ("yarım", 1, {.5}), ("çeyrek", 1, {.25}), ("1½", 1, {1, .5, 1.5}), ("sıfır", 1, {0}), ("onar", 1, {10}), ("bir buçuk", 1, {.5, 1.5}), ("yirmi bir", 1, {20, 21}), ("BEŞ", 1, {5}), ("KIRK", 1, {40}),
            ("bes", 1, {5}), ("26.12.2026", 3, {26, 12, 2026}), ("7/24", 2, {7, 24}), ("5dk", 1, {5}), ("%5", 1, {5}), ("10-15", 2, {10, 15}), ("3’er", 1, {3}), ("10'ar", 1, {10}), ("2.", 1, {2}),
            ("bir", 0, set()), ("tek", 0, set()), ("onarım", 0, set()), ("ön", 0, set()), ("uç", 0, set()), ("yüzde", 0, set()), ("altında", 0, set()), ("binen", 0, set()), ("ondan", 0, set()), ("binbaşı", 0, set()),
            ("yedek", 0, set()), ("ikisi", 0, {2}), ("üçünü", 0, {3}), ("dörde", 0, {4}), ("altıya", 0, {6}), ("on yediye", 1, {10, 7, 17}),
        ]:
            with self.subTest(metin=metin):
                s = dil._Sayilar(metin)
                self.assertEqual(len({p[3] for p in s.parca if p[4]}), adet)
                if degerler is not None:
                    self.assertEqual(s.degerler(0, len(metin))[0], degerler)
        self.assertIn(1984, dil._Sayilar("bin dokuz yüz seksen dört").degerler(0, 25)[0])
        self.assertEqual(dil._Sayilar("onbir").degerler(0, 5), ({11}, False))

    def dayanak(self, soru, soz, hesap, deger, sira=1):
        """Tek dayanaklı küçük denemede dayanak hatası var mı."""
        t = taslak(0)
        t["soru"] = soru
        t["model"]["turler"][0]["gelis"]["ortalama"] = deger
        t["dayanak"] = [{"alan": GEL, "soz": soz, "sira": sira, "hesap": hesap}]
        t["kullanilmayan"] = []
        return [h["kod"] for h in dil.taslak_denetle(t)["hatalar"] if h.get("dayanak") == 0]

    def test_hesap(self):
        for soz, hesap, deger in [("saatte 6", "60/6", 10), ("8 araç", "1440/8", 180), ("saatte 6", " 60 / 6 ", 10), ("saatte 6", "(24*60)/(6*24)", 10), ("tek araç", "60/1", 60), ("7 saatte", "07*60", 420), ("3 araç", "60/3", 20.000000000001)]:
            self.assertEqual(self.dayanak(f"Soru: {soz} gelir", soz, hesap, deger), [], hesap)
        for hesap, deger in [("60/6", 11), ("10", 10), ("1000/100", 10), ("5*12/6", 10), ("60//6", 10), ("6**1", 6), ("-6", 6), ("abs(6)", 6), ("6 if 1 else 1", 6), ("0x6", 6), ("6/0", 6), ("", 6), ("6" + "+0" * 30, 6),
                             ("60/6\n", 11), ("...", 6), ("...+6", 6), ("6 6", 6), ("(6", 6), ("6e0", 6), ("0", 6), ("6,0", 6), ("9" * 60, 6), ("__import__('os')", 6)]:
            self.assertEqual(self.dayanak("Soru: saatte 6 gelir", "saatte 6", hesap, deger), ["HESAP"], hesap)
        self.assertEqual(self.dayanak("10 dakikada bir", "10 dakikada bir", "1*1000/100", 10), ["HESAP"])
        self.assertEqual(self.dayanak("16 araç", "6 araç", "6", 6), ["HESAP"])  # Sözün kestiği sayı.
        self.assertEqual(self.dayanak("6 araç, sonra 6 dakika", "6", "6", 6, sira=2), [])
        self.assertEqual(self.dayanak("6 araç, sonra 6 dakika", "6", "6", 6, sira=3), ["SOZ-YOK"])
        self.assertEqual(self.dayanak("6 araç", " ", "6", 6), ["SOZ-YOK"])
        self.assertEqual(self.dayanak("u\u0308c\u0327 arac", "üç", "3", 3), [])  # Ayrışık yazılmış harf aynı harftir.
        self.assertEqual(self.dayanak("akşam 5'e kadar", "akşam 5'e kadar", "(5+12)*60", 1020), [])
        self.assertEqual(self.dayanak("akşam 5'e kadar", "akşam 5'e kadar", "12*60", 720), ["HESAP"])
        self.assertEqual(self.dayanak("akşam", "akşam", "12*60", 720), ["HESAP"])
        self.assertEqual(self.dayanak("elliyedi dakika", "elliyedi dakika", "24+24+7+1+1", 57), ["HESAP"])
        self.assertEqual(self.dayanak("elliyedi dakika", "elliyedi dakika", "57", 57), [])
        t = taslak(0)
        t["dayanak"].append(t["dayanak"][0])
        self.assertIn({"kod": "HESAP", "dayanak": 3}, self.ret(t, "HESAP")["hatalar"])
        for alan in ("/kural", "/yok", "", "/turler/0/ad", "/tasma", "/turler/-1/gelis/ortalama"):
            t = taslak(0)
            t["dayanak"].append({"alan": alan, "soz": "3 numaralı", "sira": 1, "hesap": "3"})
            self.ret(t, "HESAP")

    def test_numara_deger_vermez(self):
        """Telefon, TCKN, IBAN ve bitişik on hanenin rakamı hesaba girmez, yanındaki sayı girer. Liste ve ondalık sayı numara değildir."""
        for soz, hesap, deger in [("05321234567", "05321234567/(1000*1000)", 5321.234567), ("0532 123 45 67", "123", 123), ("(0532) - 123 45 67", "67", 67), ("532,1234567", "532.1234567", 532.1234567), ("12345678332", "12345678332/(1000*1000*100)", 123.45678332),
                                  ("TR33 0006 1005 1978 6457 8413 26", "1978", 1978), ("1234567890", "1234567890/1000", 1234567.89), ("0532 123 45 67, 10 dakika", "45", 45), ("+49 170 1234567", "170", 170)]:
            self.assertEqual(self.dayanak(f"No {soz} yazar", soz, hesap, deger), ["HESAP"], soz)
        self.assertEqual(self.dayanak("No 0532 123 45 67 yazar", "123", "123", 123), ["HESAP"])  # Söz numaranın yalnız bir parçası.
        for soz, hesap, deger in [("0532 123 45 67, 10 dakika", "10", 10), ("10 20 30 40 50 60", "50", 50), ("6,66666666667", "6.66666666667", 6.66666666667), ("166.6666667", "166.6666667", 166.6666667),
                                  ("142.8571429", "142.8571429", 142.8571429), ("483.3333333", "483.3333333", 483.3333333), ("26.12.2026 08:30", "30", 30)]:
            self.assertEqual(self.dayanak(f"No {soz} yazar", soz, hesap, deger), [], soz)

    def test_numara_dayanaksiz_alanda(self):
        """Dayanak istemeyen veya varsayılan sayılar numaranın sekiz hanesini birlikte taşıyamaz. Olağan değer ve numarasız soru etkilenmez."""
        for no, ek, degis, beklenen in [
            (0, "TCKN: 29461873572", {"/isinma": 29.461873, "/tekrar": 572}, {"/isinma", "/tekrar"}), (0, "Tel 0532 123 45 67", {"/ufuk": 53212345}, {"/ufuk"}), (0, "Tel 0532 123 45 67", {"/ufuk": 532123.45}, {"/ufuk"}),
            (29, "Tel 0532 123 45 67", {f"/karar/secenekler/{i}": x for i, x in ((1, 53), (2, 212), (3, 345))}, {f"/karar/secenekler/{i}" for i in (1, 2, 3)}),
            (0, "Tel 0532 123 45 67", {}, set()), (0, "Tel 0532 123 45 67", {"/isinma": 5321, "/tekrar": 67}, set()), (0, "Tel 0532 123 45 67", {"/tohum": 5321234567}, set()), (0, "Kod 2946187", {"/isinma": 29.461873, "/tekrar": 572}, set())]:
            with self.subTest(ek=ek, degis=degis):
                t = taslak(no)
                t["soru"] += f" {ek}."
                t["kullanilmayan"].append({"soz": ek, "sira": 1, "neden": "x"})
                for alan, x in degis.items():
                    koy(t["model"], alan, x)
                s = dil.taslak_denetle(t)
                self.assertEqual((s["durum"], {h["alan"] for h in s["hatalar"]}, {h["kod"] for h in s["hatalar"]}), ("duzelt" if beklenen else "hazir", beklenen, {"VARSAYIM"} if beklenen else set()))

    def test_dayanaksiz_alanlar(self):
        t = taslak(3)  # dongu 1440 ve açılış 0 dayanak istemez, başka döngü ister.
        t["model"]["kaynaklar"][0]["vardiya"]["dongu"] = 10080
        self.assertEqual(dil.taslak_denetle(t)["durum"], "hazir")
        t["model"]["kaynaklar"][0]["vardiya"]["dongu"] = 2880
        self.ret(t, "DAYANAK-YOK")
        t = taslak(3)
        t["model"]["kaynaklar"][0]["vardiya"]["acik"][0][0] = 5
        self.ret(t, "DAYANAK-YOK")

    def test_model_hatasi(self):
        t = taslak(0)
        t["model"]["turler"][0]["oncelik"] = 0
        self.assertEqual(dil.taslak_denetle(t)["hatalar"], [{"kod": "MODEL", "alan": "/turler/0/oncelik"}])
        t["model"] = []
        self.ret(t, "MODEL")

    def test_varsayim(self):
        s = dil.taslak_denetle(taslak(29))
        self.assertEqual(s["varsayim"], ["/karar/secenekler/1", "/karar/secenekler/2", "/karar/secenekler/3", "/ufuk"])
        for alan in ("/isinma", "/tekrar", "/karar/secenekler/9", "Ali Veli", GEL):
            t = taslak(29)
            t["varsayim"].append({"alan": alan, "neden": "x"})
            self.assertNotIn("Ali", json.dumps(self.ret(t, "VARSAYIM")))

    def test_eksik(self):
        s = dil.taslak_denetle(eksik_taslak("sure", "kaynak_adedi", "sure"))
        self.assertEqual((s["durum"], s["eksik"], s["hatalar"], s["sayi"]["soruda"]), ("eksik", ["sure", "kaynak_adedi"], [], 1))
        t = eksik_taslak("sure")
        t["kullanilmayan"] = [{"soz": "9 usta", "sira": 1, "neden": "x"}]
        self.ret(t, "SOZ-YOK")

    def test_sema(self):
        def boz(yol, deger, t=None):
            t = t or taslak(0)
            koy(t, yol, deger)
            return self.ret(t, "SEMA")["hatalar"][0]["alan"]
        for yol, deger, *alan in [("/sema", "taslak-2"), ("/soru", ""), ("/soru", None), ("/onay", True, "/"), ("/soru", "SIL", "/"), ("/dayanak", None), ("/dayanak/0", "x"), ("/dayanak/0/sira", 0), ("/dayanak/0/sira", True),
                                  ("/dayanak/0/hesap", 10), ("/dayanak/0/gizli", 1, "/dayanak/0"), ("/kullanilmayan/0/neden", " "), ("/varsayim/0/alan", None), ("/model", None), ("/eksik", [{"kod": "sure", "soru": "?"}], "/model")]:
            self.assertEqual(boz(yol, deger), alan[0] if alan else yol)
        self.assertEqual(boz("/eksik/0/kod", "Ali", eksik_taslak("sure")), "/eksik/0/kod")
        self.assertEqual(boz("/dayanak", taslak(0)["dayanak"], eksik_taslak("sure")), "/dayanak")
        self.assertEqual(boz("/varsayim", taslak(0)["varsayim"], eksik_taslak("sure")), "/varsayim")
        for bozuk in (None, [], "x", 3, {}):
            self.ret(bozuk, "SEMA")

    def test_buyuk(self):
        """500 işlik listede dayanaklar tek tek: saniyenin altında."""
        parca = [f"İş {i}: {i * 7}. dakikada, {i % 90 + 2} dk" for i in range(1, 501)]
        soru = "1 usta var. " + "; ".join(parca)
        m = model([tur("Araç", None, None)], isler=[is_(f"İş {i}", i * 7, [i % 90 + 2]) for i in range(1, 501)], **LISTE)
        t = taslak(0) | {"soru": soru, "model": m, "kullanilmayan": [], "varsayim": []}
        t["dayanak"] = [{"alan": AD, "soz": "1 usta", "sira": 1, "hesap": "1"}]
        for i, p in enumerate(parca, 1):
            t["dayanak"] += [{"alan": f"/isler/{i - 1}/an", "soz": p, "sira": 1, "hesap": str(i * 7)}, {"alan": f"/isler/{i - 1}/sure/0", "soz": p, "sira": 1, "hesap": str(i % 90 + 2)}]
        bas = time.perf_counter()
        self.assertEqual(dil.taslak_denetle(t)["durum"], "hazir")
        dil.oku(m)
        dil.oku(dil.takmali(m))
        self.assertLess(time.perf_counter() - bas, 1)


if __name__ == "__main__":
    unittest.main()

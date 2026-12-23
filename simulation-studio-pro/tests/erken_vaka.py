"""Erken uyarı için sözleşmeye uyan karşı örnek kesitler. Hepsi sentetiktir, testler ve sayfa denetimi aynı kurucuları kullanır."""
import copy
from datetime import date, timedelta
import json
from pathlib import Path
from random import Random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import erken_ornek
from site_plan import digest

ORNEK = json.loads((ROOT / "examples" / "erken-uyari.json").read_text(encoding="utf-8"))
G = date.fromisoformat


def ekle(g, n):
    return (G(g) + timedelta(days=n)).isoformat()


def olaylar(v, tur):
    return [(a, e) for a in v["araclar"] for e in a["olaylar"] if e["tur"] == tur]


def gozlem_sil(v, bas, bit="9999"):
    for a in v["araclar"]:
        a["olaylar"] = [e for e in a["olaylar"] if e["tur"] != "gozlem" or not bas <= e["tarih"] < bit]


def calisma_dunyasi(tohum=5):
    """Arıza yalnız haftalık çalışmayla ilişkili. Basit kuralların hiçbiri çalışmaya bakmaz, bakım ve geçmiş arıza sırası ters yöne iter.

    Her araç 5 hafta yoğun, 10 hafta sakin çalışır. Yoğun haftanın pazartesisi bakım, perşembesi olası arıza günüdür.
    """
    araclar, son = [], 7 * erken_ornek.HAFTA
    gun = lambda g: (erken_ornek.BAS + timedelta(days=g)).isoformat()
    for no in range(1, 41):
        r, sayac, olay = Random(f"{tohum}/calisma/{no}"), 3000, []
        okuma = [[gun(-1), sayac]]
        for h in range(erken_ornek.HAFTA):
            d, yogun, calisan = 7 * h, (h + 3 * no) % 15 < 5, 7
            saat = 16 if yogun else 3
            if yogun:
                olay.append(dict(id=f"B{no:02d}-{h:03d}", tur="bakim", tarih=gun(d), donus=gun(d + 1), kayit=gun(d + 1), sayac=sayac))
                calisan -= 1
            if h % 2 == no % 2:
                olay.append(dict(id=f"G{no:02d}-{h:03d}", tur="gozlem", tarih=gun(d + 2), kayit=gun(d + 3), deger=20 + int(60 * r.random())))
            if r.random() < .05:
                olay.append(dict(id=f"S{no:02d}-{h:03d}", tur="bildirim", tarih=gun(d + 1), kayit=gun(d + 1)))
            if r.random() < (.30 if yogun else .01):
                olay.append(dict(id=f"F{no:02d}-{h:03d}", tur="ariza", tarih=gun(d + 3), teyit=gun(d + 3), sayac=sayac + saat * (calisan - 4),
                                 is_emri=dict(no=f"IE{no:02d}-{h:03d}", acilis=gun(d + 3), donus=gun(d + 5), kapanis=gun(d + 5), is_saati=10)))
                calisan -= 2
            sayac += saat * calisan
            okuma.append([gun(d + 6), sayac])
        araclar.append(dict(id=f"A{no:02d}", grup=("elektrik", "dizel")[no % 2], giris=gun(0), cikis=None, okumalar=okuma, olaylar=olay))
    v = erken_ornek.uret("sinyalsiz", arac=3)
    v.update(araclar=araclar)
    v["kaynak"].update(ad="Sentetik kesit, arıza yalnız çalışma yoğunluğuyla ilişkili")
    assert okuma[-1][0] == gun(son - 1)
    return v


def dis_kisa(v, hafta=12):
    v["donem"]["dis"] = ekle(v["donem"]["son"], -7 * hafta)


def esik_ustu_yok(v):
    """Önümüzdeki hafta tek yüksek riskli aracın son gözlem puanı ortalamaya çekilir. Dış dönemin geri kalanı değişmez."""
    a = next(a for a in v["araclar"] if a["id"] == "A06")
    max((e for e in a["olaylar"] if e["tur"] == "gozlem"), key=lambda e: e["tarih"])["deger"] = 34


def sapma(v):
    """Dış dönemde sonradan teyit edilen arızaların ikide biri kayıtta yok: sıra çalışır, yüzde tutmaz."""
    sil = {e["id"] for i, (_, e) in enumerate(sorted(((a, e) for a, e in olaylar(v, "ariza") if e["teyit"] and e["teyit"] >= v["donem"]["dis"]), key=lambda x: (x[1]["tarih"], x[1]["id"]))) if i % 2}
    for a in v["araclar"]:
        a["olaylar"] = [e for e in a["olaylar"] if e["id"] not in sil]


def sayac_cumartesi(v):
    """Haftalık sayaç pazar değil cumartesi akşamı okunuyor: dönem sınırında hiçbir aracın okuması yok."""
    for a in v["araclar"]:
        yeni = [a["okumalar"][0]]
        for g, s in a["okumalar"][1:]:
            once = max([yeni[-1][1]] + [e["sayac"] for e in a["olaylar"] if "sayac" in e and e["tarih"] <= g])
            yeni.append([ekle(g, -1), max(once, s - 14)])
        a["okumalar"] = yeni


def uzun_kimlik(v):
    for a in v["araclar"]:
        a["id"] = f"LOKO-ELEKTRIK-{a['id'][1:]}"  # 16 karakter, kesit sözleşmesinin üst sınırı.


def hizmetsiz_ariza(v):
    """Onarımdan dönen araç aynı gün, sayaç artmadan yeniden arızalanır."""
    for a in v["araclar"]:
        dolu = {x for e in a["olaylar"] for x in (e["tarih"],)} | {g for g, _ in a["okumalar"]}
        for e in a["olaylar"]:
            d = e["tur"] == "ariza" and e["is_emri"] and e["is_emri"]["donus"]
            if d and not dolu & {d, ekle(d, 1)}:
                a["olaylar"].append(dict(id="F99-999", tur="ariza", tarih=d, teyit=d, sayac=e["sayac"], is_emri=dict(no="IE99-999", acilis=d, donus=ekle(d, 1), kapanis=ekle(d, 1), is_saati=4)))
                return
    raise AssertionError("Uygun onarım bulunamadı.")


def dis_az_pencere(v):
    """Dış dönemde yalnız ilk sabah, en çok üç araç sıralanabilir."""
    g = ekle(v["donem"]["dis"], -42)
    gozlem_sil(v, g)
    for a in v["araclar"][:3]:
        a["olaylar"].append(dict(id=f"G{a['id'][1:]}-999", tur="gozlem", tarih=g, kayit=ekle(g, 1), deger=40))


def filo_bitti(v):
    """Bütün araçlar kesit bitmeden filodan ayrıldı: önümüzdeki hafta sıralanacak araç yok."""
    cikis = ekle(v["donem"]["son"], -14)
    for a in v["araclar"]:
        if a["cikis"] is not None and a["cikis"] <= cikis:
            continue
        a["cikis"], a["okumalar"] = cikis, [o for o in a["okumalar"] if o[0] < cikis]
        a["olaylar"] = [e for e in a["olaylar"] if e["tarih"] < cikis and not (e["tur"] == "bakim" and e["donus"] > cikis)]
        for e in a["olaylar"]:
            if e["tur"] == "ariza" and e["is_emri"] and e["is_emri"]["donus"] and e["is_emri"]["donus"] > cikis:
                e["is_emri"].update(donus=None, kapanis=None, is_saati=None)


KESIT = dict(  # ad: (başlangıç kesiti, değişiklik)
    kural_desteksiz_belirsiz=(calisma_dunyasi, lambda v: v["karar"].update(asgari_fark_100=12)),
    kural_desteksiz_esit=(calisma_dunyasi, lambda v: v["karar"].update(asgari_fark_100=100)),
    dis_yetersiz_gurultu=(lambda: erken_ornek.uret("sinyalsiz", arac=16), dis_kisa),
    esik_ustu_yok=(lambda: ORNEK, esik_ustu_yok),
    kalibrasyon_sapma=(lambda: ORNEK, lambda v: (sapma(v), v["kapasite"].update(ana=8), v["karar"].update(asgari_fark_100=0))),
    karsilik_kesin_degil=(lambda: ORNEK, lambda v: v["karar"].update(inceleme_yuku=5)),
    kural_destekli=(lambda: ORNEK, lambda v: v["karar"].update(asgari_fark_100=100, yakalama_degeri=20)),
    sayac_cumartesi=(lambda: ORNEK, sayac_cumartesi),
    uzun_kimlik=(lambda: ORNEK, uzun_kimlik),
    hizmetsiz_ariza=(lambda: ORNEK, hizmetsiz_ariza),
    dis_az_pencere=(lambda: ORNEK, dis_az_pencere),
    dis_uygun_yok=(lambda: ORNEK, lambda v: gozlem_sil(v, ekle(v["donem"]["dis"], -42))),
    ayar_bos=(lambda: ORNEK, lambda v: gozlem_sil(v, ekle(v["donem"]["ayar"], -42), ekle(v["donem"]["dis"], -14))),
    kontrol_ufku_uzun=(lambda: ORNEK, lambda v: (dis_kisa(v), v.update(ufuk_kontrol=4))),
    filo_bitti=(lambda: ORNEK, filo_bitti),
    bes_secenek=(lambda: ORNEK, lambda v: v["kapasite"].update(ana=5, secenekler=[2, 4, 5, 8, 12])),
)


def kesit(ad):
    temel, degistir = KESIT[ad]
    v = json.loads(json.dumps(copy.deepcopy(temel())))
    degistir(v)
    v["kaynak"]["araclar_sha256"] = digest(v["araclar"])
    return v

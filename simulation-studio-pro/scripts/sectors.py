"""S2 · Kapalı, sentetik alan sınamaları. Yalnız standart kütüphane."""
import argparse
import json
from pathlib import Path
from types import SimpleNamespace

ORNEK = Path(__file__).resolve().parents[1] / "examples" / "sectors.json"
# ? ikili, + pozitif, * dolu dizi. Diğerleri doğal sayı.
ALAN = {
    277: ("Demiryolu işletmeciliği", "donus_dk bekleme_dk kalkis_dk uygun? ikame_uygun? yetki?"),
    278: ("Lokomotif ve vagon bakım yönetimi", "lokomotif? loko_isi vagon_isi arac_sayisi parca_adet is_basina+"),
    280: ("Fabrika ve üretim hatları", "cevrim_dk+ bosalma_dk ara_stok kapasite+"),
    281: ("Depo ve lojistik yönetimi", "toplama_dk hazirlama_dk sevk_dk transfer_dk hedef_dk"),
    282: ("Tedarik zincirleri", "tedarik_gecikme_gun ara_gun ikinci_is_gun+ vade_gun"),
    283: ("Stok yönetimi", "stok_adet talep_adet kayit_adet iade_adet"),
    284: ("Limanlar ve terminaller", "yanasma_dk pencere_bas_dk pencere_son_dk vinc_adet is_dk kapi_kuyruk gecis_dk+"),
    285: ("Trafik ve ulaşım", "yolcu otobus? otobus_koltuk rayli_koltuk alternatif_koltuk"),
    286: ("İnşaat ve şantiye planlaması", "onceki_bitim_gun vinc_bos_gun sure_gun+ teslim_gun"),
    287: ("Enerji sistemleri", "uretim_kw tuketim_kw sure_saat+"),
    288: ("Personel ve iş gücü yönetimi", "yetki? mola_saat asgari_saat yuk_saat ek_saat tavan_saat diger_saat fark_sinir_saat"),
    289: ("Hastane ve hizmet süreçleri", "oncelik_a oncelik_b gelis_a_dk gelis_b_dk"),
    290: ("Finansal ve ekonomik modelleme", "para_yili+ kesim_yili+ iskonto_yuzde kayip_pb* esik_pb"),
    291: ("İhale ve satın alma süreçleri", "takvim_onay? baslangic_gun teslim_sure_gun iptal_ek_gun vade_gun"),
    292: ("Yazılım ve sunucu kapasite analizleri", "temel_rps+ yuk_rps+ temel_ms* yuk_ms* asim_ms+"),
    293: ("Çok ajanlı yapay zekâ sistemleri", "hata_adet* maliyet_pb* sure_ms* butce_pb hedef_ms"),
    294: ("Eğitim ve mühendislik animasyonları", "hiz_m_s sure_s+ konum_m aciklama_m temsili?"),
    295: ("Bilimsel araştırmalar", "kor_x kor_y"),
    296: ("Oyun ve sanal ortam simülasyonları", "adim_sayisi+ artis_birim islem_us butce_us+"),
    297: ("Afet ve acil durum senaryoları", "kosu+ olay ana_kapali? alternatif_acik? uzman?"),
}


def _iste(kosul):
    if not kosul:
        raise ValueError("Alan, birim veya senaryo sınırı uyuşmuyor")


def _girdi(alan, veri):
    _iste(type(alan) is int and alan in ALAN and type(veri) is dict)
    kurallar = ALAN[alan][1].split()
    _iste(set(veri) == {k.rstrip("+?*") for k in kurallar})
    for k in kurallar:
        v = veri[k.rstrip("+?*")]
        if k.endswith("*"):
            _iste(type(v) is list and 1 <= len(v) <= 1000)
            degerler = v
        else:
            degerler = [v]
        for n in degerler:
            _iste(type(n) is int and 0 <= n <= 10**9)
            _iste(not k.endswith("?") or n <= 1)
            _iste(not k.endswith("+") or n > 0)
    return SimpleNamespace(**veri)


def _p95(dizi):
    return sorted(dizi)[(95 * len(dizi) - 1) // 100]


def hesapla(alan, veri):
    x = _girdi(alan, veri)

    def sonuc(karar, **kanit):
        return dict(alan=alan, ad=ALAN[alan][0], karar=karar, kanit=kanit, sentetik=True)

    match alan:
        case 277:
            zaman = x.donus_dk + x.bekleme_dk
            asil = zaman <= x.kalkis_dk and x.uygun
            yedek = x.ikame_uygun and x.yetki
            return sonuc("asıl" if asil else "ikame" if yedek else "bekler", hazir_dk=zaman)
        case 278:
            isler = x.loko_isi if x.lokomotif else x.vagon_isi
            adet = min(isler, x.arac_sayisi, x.parca_adet // x.is_basina)
            return sonuc("iş kalır" if isler > adet else "tam", isler=isler, yapilan=adet)
        case 280:
            _iste(x.ara_stok <= x.kapasite)
            bekle = max(0, x.bosalma_dk - x.cevrim_dk) if x.ara_stok == x.kapasite else 0
            return sonuc("bloke" if bekle else "açık", bekleme_dk=bekle)
        case 281:
            sure = x.toplama_dk + x.hazirlama_dk + x.sevk_dk + x.transfer_dk
            return sonuc("geç" if sure > x.hedef_dk else "zamanında", toplam_dk=sure)
        case 282:
            gec = max(0, x.tedarik_gecikme_gun - x.ara_gun)
            bitis = gec + x.ikinci_is_gun
            return sonuc("sarktı" if bitis > x.vade_gun else "korundu", etki_gun=gec, son_gun=bitis)
        case 283:
            kayip = max(0, x.talep_adet - x.stok_adet)
            _iste(min(x.stok_adet, x.talep_adet) <= x.kayit_adet <= x.talep_adet)
            eksik = x.talep_adet - x.kayit_adet
            return sonuc("eksik kayıt" if eksik else "tam kayıt", eksik=eksik,
                         karsilanmayan=kayip, kalan=max(0, x.stok_adet-x.talep_adet)+x.iade_adet)
        case 284:
            _iste(x.pencere_bas_dk <= x.pencere_son_dk)
            if not x.vinc_adet:
                return sonuc("kaynak yok", vinc=0)
            bas = max(x.yanasma_dk, x.pencere_bas_dk)
            son = bas + x.is_dk + x.kapi_kuyruk * x.gecis_dk
            return sonuc("taşar" if son > x.pencere_son_dk else "sığar", kapi_dk=son)
        case 285:
            fazla = max(0, x.yolcu - (x.otobus_koltuk if x.otobus else x.rayli_koltuk))
            aktar = min(fazla, x.alternatif_koltuk)
            return sonuc("açık" if fazla > aktar else "yeterli", aktarim=aktar, kalan=fazla-aktar)
        case 286:
            son = max(x.onceki_bitim_gun, x.vinc_bos_gun) + x.sure_gun
            return sonuc("geç" if son > x.teslim_gun else "zamanında", son_gun=son)
        case 287:
            fark = x.uretim_kw - x.tuketim_kw
            return sonuc("açık" if fark < 0 else "fazla" if fark else "denge",
                         fark_kw=fark, enerji_kwh=fark*x.sure_saat)
        case 288:
            yuk = x.yuk_saat + x.ek_saat
            fark = abs(yuk - x.diger_saat)
            uygun = (x.yetki and x.mola_saat >= x.asgari_saat and
                     max(yuk, x.diger_saat) <= x.tavan_saat and fark <= x.fark_sinir_saat)
            return sonuc("uyumlu" if uygun else "kısıt ihlali", yuk_saat=yuk, fark_saat=fark)
        case 289:
            once = (-x.oncelik_a, x.gelis_a_dk) <= (-x.oncelik_b, x.gelis_b_dk)
            return sonuc("A" if once else "B", sira="AB" if once else "BA")
        case 290:
            _iste(x.para_yili == x.kesim_yili)
            pay = max(x.kayip_pb) * 100
            payda = 100 + x.iskonto_yuzde
            asim = pay > x.esik_pb * payda
            return sonuc("eşik üstü" if asim else "eşik içinde", en_kotu_pb=pay/payda)
        case 291:
            _iste(x.takvim_onay)
            ilk = x.baslangic_gun + x.teslim_sure_gun
            son = ilk + x.iptal_ek_gun
            karar = "geç" if ilk > x.vade_gun else "iptalde gecikir" if son > x.vade_gun else "sığar"
            return sonuc(karar, normal_gun=ilk, iptalli_gun=son)
        case 292:
            _iste(x.yuk_rps > x.temel_rps)
            adet = sum(t > x.asim_ms for t in x.yuk_ms)
            return sonuc("aşım" if adet else "sınır içinde", asim_adet=adet,
                         temel_p95_ms=_p95(x.temel_ms), yuk_p95_ms=_p95(x.yuk_ms))
        case 293:
            _iste(len(x.hata_adet) == len(x.maliyet_pb) == len(x.sure_ms))
            hata, pb, ms = sum(x.hata_adet), sum(x.maliyet_pb), sum(x.sure_ms)
            uygun = not hata and pb <= x.butce_pb and ms <= x.hedef_ms
            return sonuc("başarılı" if uygun else "başarısız", hata=hata, maliyet_pb=pb, sure_ms=ms)
        case 294:
            beklenen = x.hiz_m_s * x.sure_s
            uygun = x.temsili and x.konum_m == beklenen == x.aciklama_m
            return sonuc("tutarlı" if uygun else "tutarsız", beklenen_m=beklenen, temsili=bool(x.temsili))
        case 295:
            a, b = x.kor_x, x.kor_x**2
            aday = [ad for ad, y in (("doğrusal", a), ("kare", b)) if y == x.kor_y]
            return sonuc(aday[0] if len(aday) == 1 else "belirsiz" if aday else "ikisi de elendi",
                         x=a, kare=b, gozlem=x.kor_y)
        case 296:
            _iste(x.adim_sayisi <= 1000)
            iz = [i * x.artis_birim for i in range(x.adim_sayisi + 1)]
            return sonuc("bütçe aşıldı" if x.islem_us > x.butce_us else "bütçe içinde", iz=iz)
        case 297:
            _iste(x.olay <= x.kosu)
            yol = "ana" if not x.ana_kapali else "alternatif" if x.alternatif_acik else "kapalı"
            return sonuc(yol if x.uzman else "inceleme eksik", frekans=x.olay/x.kosu,
                         ust95_sifir_olay=1 - .05**(1/x.kosu) if not x.olay else None)


def calistir(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--alan", type=int, choices=sorted(ALAN))
    secim = parser.parse_args(argv).alan
    veri = json.loads(ORNEK.read_text(encoding="utf-8"))
    _iste(set(veri) == set(map(str, ALAN)))
    return {"sentetik": True, "alanlar": [hesapla(i, veri[str(i)]) for i in ALAN if secim in (None, i)]}


if __name__ == "__main__":
    print(json.dumps(calistir(None), ensure_ascii=False, allow_nan=False))

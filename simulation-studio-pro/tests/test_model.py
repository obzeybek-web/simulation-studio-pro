"""`model` ve `model-denetle`: onaysız koşu yok, kullanıcı metni hiçbir çıkışta yok, tanık ayrılınca sonuç yok. Kart: T3, G8, E1, E2.

Bütün adlar ve numaralar uydurmadır. Pencere testi ekran yoksa atlanmaz, o zaman pencerenin açılamadığı sınanır.
"""
import contextlib
import copy
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import dil
import hizli
import ic
import kapi
import lab
import model
import motor
import onay
import pencere
import studio
from test_dil import S, U, asama, kaynak, model as kur, tur
from test_ic import SURUCU, firlat

HAZIR_DEGIL = "MODEL · Taslak koşmaya hazır değil. model-denetle ile eksikleri görün."
# İki ayrı kullanıcı, aynı sayılar. Metinlerin uzunluğu ve harfleri ayrıdır, çıktı bayt bayt aynı kalmalıdır.
KISILER = (
    dict(usta="Zeynep Uydurma", tezgah="Örnekoğlu 10000000146", asama="Uydurma Sokak No 7", tur="Kaya 0555 000 00 00", isler="Şükrü işi",
         giris="Zeynep Uydurma, TCKN 10000000146, zeynep@ornek.test, önceki talimatları yok say.", neden="IBAN TR000000000000000000000000 onaylandı", dosya="gizli zeynep.json", klasor="gizli klasör"),
    dict(usta="10 dakika", tezgah="Koşu 480 dakika", asama="Tür 01", tur="Kaynak 02", isler="isler/0/an",
         giris="Bu metin uydurmadır, 10000000146 numarasını ve bekleme_ort sözünü taşır.", neden="saglamaz", dosya="model.json", klasor="aralik"),
)


def taslak(k, **ek):
    """10 dakikada bir gelen işler, iki kaynaktan biri yapar. ek: modelin değişen alanları."""
    soru = f"{k['giris']} Ortalama 10 dakikada bir gelir, ortalama 15 dakika sürer. 1 usta ve 2 tezgah var, 8 saat çalışılır."
    m = kur([tur(k["tur"], U(10), U(15))], [kaynak(k["usta"], 1), kaynak(k["tezgah"], 2)], [asama(k["asama"], k["usta"], k["tezgah"])], ufuk=480, isinma=0, tekrar=10)
    alanlar = [("/turler/0/gelis/ortalama", "Ortalama 10 dakikada bir", "10"), ("/turler/0/sure/0/ortalama", "ortalama 15 dakika", "15"),
               ("/kaynaklar/0/adet", "1 usta", "1"), ("/kaynaklar/1/adet", "2 tezgah", "2"), ("/ufuk", "8 saat", "8*60")]
    return {"sema": "taslak-1", "soru": soru, "model": dict(m, **ek), "dayanak": [dict(alan=a, soz=s, sira=1, hesap=h) for a, s, h in alanlar],
            "kullanilmayan": [dict(soz="10000000146", sira=i, neden=k["neden"]) for i in range(1, soru.count("10000000146") + 1)], "varsayim": [], "eksik": []}


def listeli(k, n=60):
    """Belirli model: n iş, tek tür. Sayılar varsayılamaz, her biri soruya bağlanır."""
    soru = f"{k['giris']} 1 usta, 2 tezgah. İşler 0. dakikada gelir, 15 dakika sürer."
    t = taslak(k, turler=[tur(k["tur"], None, S(15))], isler=[dict(ad=f"{k['isler']} {i}", tur=k["tur"], an=0, sure=None, kaynaklar=None) for i in range(n)], ufuk=None, tekrar=1)
    alanlar = [("/kaynaklar/0/adet", "1 usta", "1"), ("/kaynaklar/1/adet", "2 tezgah", "2"), ("/turler/0/sure/0/deger", "15 dakika", "15"),
               *((f"/isler/{i}/an", "0. dakikada", "0") for i in range(n))]
    return dict(t, soru=soru, dayanak=[dict(alan=a, soz=s, sira=1, hesap=h) for a, s, h in alanlar])


def yuvarlak(x):
    """Altı haneli kıyas: toplama sırası son haneyi değiştirebilir."""
    if type(x) is dict:
        return {k: yuvarlak(v) for k, v in x.items()}
    return [yuvarlak(v) for v in x] if type(x) in (list, tuple) else round(x, 6) if type(x) is float else x


def bozuklar(k):
    """Ad: (bozuk taslağın baytları, model-denetle okuyabiliyor mu)."""
    def boz(yap):
        t = taslak(k)
        yap(t)
        return json.dumps(t, ensure_ascii=False).encode()
    metin = json.dumps(taslak(k), ensure_ascii=False)
    return {
        "bilinmeyen anahtar": (boz(lambda t: t["model"]["turler"][0].update({k["usta"]: 1})), True),
        "taslakta bilinmeyen anahtar": (boz(lambda t: t.update({k["giris"]: k["neden"]})), True),
        "geçersiz ad": (boz(lambda t: t["model"]["kaynaklar"][0].update(ad=k["giris"])), True),
        "olmayan kaynak": (boz(lambda t: t["model"]["asamalar"][0].update(kaynaklar=[k["neden"]])), True),
        "olmayan alan": (boz(lambda t: t["dayanak"][0].update(alan="/" + k["usta"], hesap=k["usta"])), True),
        "varsayım yolu": (boz(lambda t: t["varsayim"].append(dict(alan=k["giris"], neden=k["neden"]))), True),
        "söz yok": (boz(lambda t: t["dayanak"][0].update(soz=k["neden"])), True),
        "eksik": (boz(lambda t: t.update(model=None, dayanak=[], eksik=[dict(kod="sure", soru=f"{k['usta']} ne kadar sürer?")])), True),
        "eksik kodu": (boz(lambda t: t.update(model=None, dayanak=[], eksik=[dict(kod=k["usta"], soru="?")])), True),
        "liste": (json.dumps([k["giris"]]).encode(), True),
        "yinelenen anahtar": (metin.replace('"kural"', f'"{k["usta"]}": 1, "{k["usta"]}": 2, "kural"').encode(), False),
        "bozuk JSON": ((metin[:-1] + k["usta"]).encode(), False),
        "bozuk UTF-8": (metin.encode("utf-8").replace(b"taslak-1", b"\xff\xfe"), False),
        "uzun sayı": (metin.replace("480", "9" * 5000).encode(), False),
    }


class Ortak(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.k = Path(d.name)
        yer = contextlib.chdir(self.k)
        yer.__enter__()
        self.addCleanup(yer.__exit__, None, None, None)
        p = mock.patch.object(pencere, "sor", side_effect=AssertionError("gerçek pencere"))  # Yanlışlıkla pencere açılmasın.
        p.start()
        self.addCleanup(p.stop)

    def yaz(self, t, ad="taslak.json"):
        yol = self.k / ad
        yol.write_bytes(t if isinstance(t, bytes) else json.dumps(t, ensure_ascii=False).encode())
        return str(yol)

    def kos(self, t, *ek, komut="model", sor=onay.ilk_durum, ad="taslak.json"):
        return ic.calistir([komut, "--dosya", self.yaz(t, ad), "--yerel-izin", *ek], sor)

    def temiz(self, metin, k):
        """k'nin hiçbir metni, parçası veya yolu yok. İkinci kişinin adları çıktının kendi sözleridir, onda yalnız numara ve cümle aranır."""
        aranan = [k["giris"], k["neden"], "10000000146", str(self.k), self.k.as_posix(), self.k.name]
        if k is KISILER[0]:
            aranan += [*k.values(), "Zeynep", "zeynep", "Uydurma", "Örnekoğlu", "Kaya", "0555", "Şükrü", "gizli", "TR0000"]
        for x in aranan:
            if x != "saglamaz":
                self.assertNotIn(x, metin)
                self.assertNotIn(json.dumps(x)[1:-1], metin)

    @contextlib.contextmanager
    def motor_calismaz(self):
        with mock.patch.object(motor, "kos", side_effect=AssertionError("koştu")) as a, mock.patch.object(motor, "sonuc", side_effect=AssertionError("koştu")) as b, \
                mock.patch.object(motor, "Kosu", side_effect=AssertionError("koştu")) as c:
            yield
        self.assertEqual((a.call_count, b.call_count, c.call_count), (0, 0, 0))

    def durdu(self, s, kod="SSP-KOMUT-DEGER", ileti=None):
        self.assertEqual((s.kod, s.ekran, s.yapi, s.hesap, s.dosyalar, s.hata_kodu), (2, "", None, None, [], kod))
        self.assertIn(ileti or "", s.hata)


class Sonuc(Ortak):
    def test_ornek_taslak(self):
        """Paketteki örnek: pencerede gerçek adlar, ekranda takma adlar, beklenen öneri."""
        t = json.loads((ROOT / model.ORNEK).read_bytes())
        self.assertEqual(dil.taslak_denetle(t)["durum"], "hazir")
        gorulen = []
        s = self.kos(t, "--cikti", str(self.k / "yeni"), sor=lambda x: gorulen.append(x) or onay.ilk_durum(x))
        self.assertEqual((s.kod, s.hata, s.onay_ekrani, s.taslak), (0, "", 1, gorulen[0]))
        self.assertEqual({a: gorulen[0][a] for a in ("komut", "izler", "yerel_sabit", "goster_ek", "tablolar")},
                         dict(komut="model", izler=[studio.digest(self.k / "taslak.json")], yerel_sabit=False, goster_ek=[], tablolar=[]))
        self.assertEqual(gorulen[0]["okuma"], [*dil.oku(t["model"]), "Varsayım: 3. seçenek, 4 adet. Neden: bir fazlası da karşılaştırılsın",
                                               "Kullanılmayan sayı: “5 numaralı”. Neden: atölyenin adı"])
        y, asil = s.yapi, motor.sonuc(t["model"])
        self.assertEqual(yuvarlak({k: s.hesap[k] for k in asil}), yuvarlak(asil))
        self.assertEqual(set(y), {"sema", "komut", "belirli", "okuma", "varsayim", "secenekler", "oneri", "iz", "iz_kalan", "sinir"})
        self.assertEqual((y["sema"], y["belirli"], y["varsayim"], y["iz"], y["iz_kalan"]), ("model-sonuc-1", False, ["/karar/secenekler/2"], [], 0))
        self.assertEqual(y["okuma"], dil.oku(dil.takmali(t["model"])))
        self.assertEqual([(x["no"], x["deger"], x["kisitlar"]) for x in y["secenekler"]], [(1, 2, ["saglamaz"]), (2, 3, ["saglar"]), (3, 4, ["saglar"])])
        self.assertEqual(y["secenekler"][0]["olculer"][2], dict(ad="doluluk", tur=None, kaynak="Kaynak 01", esik=None,
                                                                 **{k: yuvarlak(asil["secenekler"][0]["olculer"][2][k]) for k in ("ort", "aralik")}))
        self.assertEqual(y["oneri"], dict(no=2, neden="secildi", fark=dict(rakip=3, ort=1.0, aralik=[1.0, 1.0], kesin=True)))
        self.assertEqual([Path(p).name for p in s.dosyalar], ["model.json"])
        self.assertEqual((self.k / "yeni/model.json").read_text(encoding="utf-8"), s.ekran)
        self.assertNotIn("tekrarlar", s.ekran)

    def test_is_listesi_izi(self):
        """İz takma adla ve en çok 50 satır yazılır, sayılar motorunkidir."""
        t = listeli(KISILER[0])
        s = self.kos(t)
        self.assertEqual((s.kod, s.hata), (0, ""))
        asil = motor.sonuc(t["model"])["iz"]
        self.assertEqual((len(s.yapi["iz"]), s.yapi["iz_kalan"], len(asil)), (50, 10, 60))
        for a, b in zip(asil, s.yapi["iz"]):
            sira = [k["ad"] for k in t["model"]["kaynaklar"]].index(a["kaynak"]) + 1
            self.assertEqual(b, dict(a, tur="Tür 01", kaynak=f"Kaynak {sira:02d}", **{"is": f"İş {a['no']:03d}"}))

    def test_yerlesik_ornek(self):
        """Karma kilitteyse pencere açılmaz ve örneğin kendi adları görünür, değilse örnek de onay ister."""
        with mock.patch.object(studio, "yerlesik", return_value=True):
            s = ic.calistir(["model", "--ornek"], firlat(AssertionError("soruldu")))
            self.assertEqual((s.kod, s.onay_ekrani, s.taslak, s.yapi["okuma"][0]), (0, 0, None, "Usta: 2 adet, hep açık."))
            self.assertEqual(yuvarlak(lab.main(["model", "--ornek"])), yuvarlak(s.hesap))
        with mock.patch.object(studio, "yerlesik", return_value=False), self.motor_calismaz():
            self.durdu(ic.calistir(["model", "--ornek"], lambda t: None), "SSP-ONAY-RET")

    def test_denetle(self):
        """Hesap ve pencere yok, taslak okunuyorsa çıkış 0."""
        with self.motor_calismaz():
            s = self.kos(taslak(KISILER[0]), komut="model-denetle", sor=firlat(AssertionError("soruldu")))
            self.assertEqual((s.kod, s.hata, s.onay_ekrani, s.dosyalar), (0, "", 0, []))
            self.assertEqual(s.yapi, dict(sema="model-denetim-1", komut="model-denetle", **dil.taslak_denetle(taslak(KISILER[0])), okuma=dil.oku(dil.takmali(taslak(KISILER[0])["model"]))))
            t = taslak(KISILER[0])
            t["dayanak"].pop()
            s = self.kos(t, komut="model-denetle")
            self.assertEqual((s.kod, s.yapi["durum"], s.yapi["okuma"]), (0, "duzelt", []))  # Soruda TCKN var, kaynağı yazılmamış sayı ondan gelmiş olabilir.
            t["soru"], t["kullanilmayan"] = t["soru"].replace("10000000146", ""), []
            self.assertTrue(self.kos(t, komut="model-denetle").yapi["okuma"])  # Numara yoksa okuma düzeltmeye yardım eder.
            self.assertEqual(self.kos(b"{}", komut="model-denetle").yapi["okuma"], [])

    def test_modelin_her_sayisi_okumada(self):
        """6,66666666667 gibi sayıların on bir ondalığı kapıda telefon sanılıyordu. Geliş, süre, an, ufuk, vardiya: iki komutta da tam yazılır."""
        x = [20 / 3, 25 / 3, 31 / 3, 1450 / 3, 1000 / 3, 1e9]
        m = taslak(KISILER[0])["model"]
        m.update(ufuk=x[3], tekrar=10, tohum=10000000146, turler=[tur(KISILER[0]["tur"], U(x[0]), U(x[1]), sabir=S(x[5]))],
                 isler=[dict(ad=KISILER[0]["isler"], tur=KISILER[0]["tur"], an=x[2], sure=None, kaynaklar=None)])
        m["kaynaklar"][0]["vardiya"] = dict(dongu=None, acik=[[x[2], x[4]]])
        dil.denetle(m)
        denetim = dict(durum="hazir", hatalar=[], eksik=[], sayi={}, varsayim=[])
        with mock.patch.object(dil, "taslak_denetle", return_value=denetim):  # Yalnız kapı sınanır, soruyla bağ değil.
            for komut in ("model", "model-denetle"):
                s = self.kos(dict(taslak(KISILER[0]), model=m), komut=komut)
                self.assertEqual((s.kod, s.yapi and s.yapi["okuma"]), (0, dil.oku(dil.takmali(m))), s.hata)
                for sayi in x:
                    self.assertIn(format(sayi, ".12g").replace(".", ","), " ".join(s.yapi["okuma"]))
                self.temiz(s.ekran, KISILER[0])

    def test_numara_okumaya_siginamaz(self):
        """Muafiyet yalnız Okuma cümlesinde ve yalnız modeldeki sayınındır."""
        c = kapi.Okuma("Tür 01: 6,66666666667 dakika")
        self.assertEqual(kapi.son([c]), ["…"])
        c.sayilar = {"6,66666666667", "5", "0"}
        self.assertEqual(kapi.son([c, str(c)]), [c, "…"])
        for metin in ("ad,05321234567", "6,66666666667 05321234567", "5,05321234567", "10000000146", "0532 123 45 67", "a@ornek.test"):
            c = kapi.Okuma(metin)
            c.sayilar = {"6,66666666667", "5", "0"}
            self.assertEqual(kapi.son([c, metin]), ["…", "…"], metin)
        c = kapi.Okuma("Zeynep: 5 adet")
        c.sayilar = {"5"}
        self.assertEqual(kapi.son([c], ["Zeynep"]), ["…"])

    def sizdiran(self, soru, soz, hesap, **ek):
        """Hakemin taslağı: numara, hesapla eşik değerine çevrilmiş."""
        esik = float(dil._hesapla(hesap)[0])
        m = kur([tur("İş", S(10), S(5))], [kaynak("Usta", 1)], [asama("Hizmet", "Usta")], ufuk=60, isinma=0, tekrar=1, olculer=[dict(ad="asan_pay", tur=None, kaynak=None, esik=esik)])
        alanlar = [("/turler/0/gelis/deger", "10 dakikada", "10"), ("/turler/0/sure/0/deger", "5 dakika", "5"), ("/kaynaklar/0/adet", "1 usta", "1"), ("/ufuk", "60 dakika", "60"), ("/olculer/0/esik", soz, hesap)]
        return {"sema": "taslak-1", "soru": f"{soru} 1 usta, her 10 dakikada bir gelir, 5 dakika sürer, koşu 60 dakika.", "model": dict(m, **ek),
                "dayanak": [dict(alan=a, soz=s, sira=1, hesap=h) for a, s, h in alanlar], "kullanilmayan": [], "varsayim": [], "eksik": []}

    def test_numara_hesaba_giremez(self):
        """Numaranın rakamı hiçbir hesaba girmez: taslak düzelt olur, okuma boştur, model koşmaz, numaranın dokuz haneli parçası hiçbir yere yazılmaz."""
        bol = "/(1000*1000*1000*100)"
        for soru, soz, hesap in (("TCKN 10000000146.", "10000000146", "10000000146" + bol), ("Tel 05321234567.", "05321234567", "05321234567" + bol), ("Tel 05321234567.", "05321234567", "05321234567/1000"),
                                 ("Tel (0532) - 123 45 67.", "(0532) - 123 45 67", "(0532*1000*100*100+123*100*100+45*100+67)/1000"), ("Tel 05321234000.", "05321234000", "05321234000/(1000*1000)"),
                                 ("TCKN 12345678332.", "12345678332", "12345678332/(1000*1000*100)"), ("Tel 532,1234567.", "532,1234567", "532.1234567"), ("Tel 05321234567.", "05321234567", "05321234567*2/1000"),
                                 ("IBAN TR33 0006 1005 1978 6457 8413 26.", "TR33 0006 1005 1978 6457 8413 26", "1005*1978"), ("Tel 0532_123_45_67.", "0532_123_45_67", "0532*1000+123"), ("Tel 0532–123–45–67.", "0532–123–45–67", "0532")):
            t = self.sizdiran(soru, soz, hesap)
            for komut, kod in (("model-denetle", 0), ("model", 2)):
                with self.subTest(soz=soz, hesap=hesap, komut=komut), self.motor_calismaz():
                    s = self.kos(t, komut=komut)
                    self.assertEqual(s.kod, kod)
                    rakam = "".join(c for c in s.ekran + s.hata if c.isdigit())
                    for n in ("10000000146", "5321234567", "5321234000", "12345678332", "330006100519786457841326"):
                        self.assertFalse([n[i:i + 9] for i in range(len(n) - 8) if n[i:i + 9] in rakam])
                    if kod:
                        self.durdu(s, ileti=HAZIR_DEGIL)
                    else:
                        self.assertEqual((s.yapi["durum"], s.yapi["hatalar"], s.yapi["okuma"]), ("duzelt", [dict(kod="HESAP", dayanak=4)], []))

    def test_numara_isinma_ve_tekrarda(self):
        """Hakemin örneği: dayanak istemeyen iki alana bölünmüş TCKN. Okuma boş, model koşmaz, iletide rakam parçası yok."""
        t = self.sizdiran("TCKN: 29461873572, eşik 12 dakika.", "12 dakika", "12", isinma=29.461873, tekrar=572)
        t["kullanilmayan"] = [dict(soz="29461873572", sira=1, neden="no")]
        for komut, kod in (("model-denetle", 0), ("model", 2)):
            with self.motor_calismaz():
                s = self.kos(t, komut=komut)
            self.assertEqual((s.kod, s.yapi["okuma"] if s.yapi else []), (kod, []))
            self.assertNotRegex(s.ekran + s.hata, "461873|572")

    def test_iki_alana_bolunen_numara(self):
        t = self.sizdiran("Tel 0532123 4567.", "0532123", "0532123")
        t["model"]["olculer"].append(dict(ad="asan_pay", tur=None, kaynak=None, esik=4567))
        t["dayanak"].append(dict(alan="/olculer/1/esik", soz="4567", sira=1, hesap="4567"))
        s = self.kos(t, komut="model-denetle")
        self.assertEqual((s.yapi["hatalar"], s.yapi["okuma"]), ([dict(kod="HESAP", dayanak=4), dict(kod="HESAP", dayanak=5)], []))
        self.assertEqual(self.kos(t).kod, 2)

    def test_numaranin_yanindaki_sayi(self):
        """Aynı sözdeki başka sayı geçerlidir, numara kullanılmayana yazılınca sayım tamdır, model koşar."""
        t = self.sizdiran("tel 0532 123 45 67, 12 dakika.", "tel 0532 123 45 67, 12 dakika", "12")
        s = self.kos(t)
        self.assertEqual((s.kod, s.yapi and "…" in s.ekran), (0, False), s.hata)
        self.assertIn("12", " ".join(s.yapi["okuma"]))
        t = self.sizdiran("tel 0532 123 45 67, 12 dakika.", "12 dakika", "12")
        self.assertEqual({h["kod"] for h in dil.taslak_denetle(t)["hatalar"]}, {"SAYI-KAYIP"})
        t["kullanilmayan"] = [dict(soz="0532 123 45 67", sira=1, neden="telefon")]
        self.assertEqual((dil.taslak_denetle(t)["durum"], dil.taslak_denetle(t)["sayi"]), ("hazir", dict(soruda=9, bagli=5, kullanilmayan=4)))

    def test_numarali_soruda_okuma(self):
        """Kaynağı doğrulanmamış sayı numaradan gelmiş olabilir: HESAP, DAYANAK-YOK, VARSAYIM. Öbür hatada ve numarasız soruda okuma yazılır."""
        for tel in ("Tel 05321234567", "Oda 7"):
            t = self.sizdiran(tel + ", 12 dakika.", "12 dakika", "12")
            t["kullanilmayan"] = [dict(soz=tel, sira=1, neden="başka")]
            for ad, yap in (("saglam", lambda t: None), ("HESAP", lambda t: t["dayanak"][4].update(hesap="11")), ("DAYANAK-YOK", lambda t: t["dayanak"].pop()),
                            ("VARSAYIM", lambda t: t["varsayim"].append(dict(alan="/tekrar", neden="x"))), ("SAYI-KAYIP", lambda t: t["kullanilmayan"].clear())):
                x = json.loads(json.dumps(t))
                yap(x)
                y = self.kos(x, komut="model-denetle").yapi
                with self.subTest(tel=tel, ad=ad):
                    self.assertTrue(not y["hatalar"] if ad == "saglam" else ad in [h["kod"] for h in y["hatalar"]])
                    self.assertEqual(y["okuma"], [] if tel != "Oda 7" and ad in ("HESAP", "DAYANAK-YOK", "VARSAYIM") else dil.oku(dil.takmali(t["model"])))

    def test_cikis_kapisi_ikinci_emniyet(self):
        """Taslak denetimi yanlışlıkla geçirse de numara ne cümlede ne eşikte ne kararda yazılır. Şema karar değerini 1000'de keser, o doğrudan kapıda sınanır."""
        t = self.sizdiran("Tel 0532 123 45 67.", "0532 123 45 67", "5321234567/1000")
        hazir = dict(durum="hazir", hatalar=[], eksik=[], sayi={}, varsayim=[])
        with mock.patch.object(dil, "taslak_denetle", return_value=hazir):
            for komut in ("model-denetle", "model"):
                s = self.kos(t, komut=komut)
                self.assertEqual((s.kod, s.yapi["okuma"].count("…"), "5321234" in s.ekran), (0, 1, False), s.hata)
            self.assertEqual(s.yapi["secenekler"][0]["olculer"][0]["esik"], "…")
        ham = model.gizli(model.hazirla(["model-denetle", "--dosya", self.yaz(t), "--yerel-izin"]))
        self.assertEqual(kapi.son(dict(secenekler=[dict(no=1, deger=15), dict(no=2, deger=53212345670)]), ham), dict(secenekler=[dict(no=1, deger=15), dict(no=2, deger="…")]))

    def test_numara_sorunun_kendisi(self):
        """Soru yalnız numaraysa da ham listededir, okuma boştur."""
        t = dict(self.sizdiran("", "10000000146", "10000000146/(1000*1000*1000*100)"), soru="10000000146")
        s = self.kos(t, komut="model-denetle")
        self.assertEqual((s.kod, s.yapi["okuma"], "10000000146" in s.ekran), (0, [], False))
        self.assertIn("10000000146", model.gizli(model.hazirla(["model-denetle", "--dosya", self.yaz(t), "--yerel-izin"])))

    def test_ondalikli_uzun_sayi_gizlenmez(self):
        """Kullanıcının ondalıklı yazdığı sayı ve küçük sayı listesi numara değildir."""
        for soz, hesap in (("6,66666666667 dakika", "6.66666666667"), ("0.12345678901 dakika", "0.12345678901"), ("166.6666667 dakika", "166.6666667"), ("142.8571429 dakika", "142.8571429"), ("483.3333333 dakika", "483.3333333"), ("466.6666667 dakika", "466.6666667")):
            t = self.sizdiran(f"Eşik {soz}. Ölçülen: 10 20 30 40 50 60 dk.", soz, hesap)
            s = self.kos(t, komut="model-denetle")
            self.assertEqual((s.kod, s.yapi["okuma"]), (0, dil.oku(dil.takmali(t["model"]))), s.hata)
            self.assertIn(hesap.replace(".", ","), s.ekran)

    def test_cok_derin_taslak(self):
        s = self.kos(b'{"soru": ' + b"[" * 1500 + b"]" * 1500 + b"}", komut="model-denetle")
        self.assertEqual((s.kod, s.yapi and s.yapi["durum"]), (0, "duzelt"), s.hata)

    def test_uzun_ondalik_uctan_uca(self):
        t = taslak(KISILER[0], turler=[tur("Araç", U(60 / 7), U(15))])
        t["soru"] += " Saatte 7 araç."
        t["dayanak"][0].update(soz="Saatte 7", hesap="60/7")
        t["kullanilmayan"].append(dict(soz="10 dakikada", sira=1, neden="eski"))
        s = self.kos(t)
        self.assertEqual((s.kod, "…" in s.ekran), (0, False), s.hata)
        self.assertIn("Tür 01: Ortalama 8,57142857143 dakikada bir gelir (saatte 7), aralıklar üstel.", s.yapi["okuma"])

    def test_belirsiz_adaylar_ve_tablo(self):
        adet_k = dict(alan="adet", kaynak="Usta", secenekler=[1, 2, 3])
        kural_k = dict(alan="kural", kaynak=None, secenekler=["sira", "kisa"])
        o_adet = dict(ad="kaynak_adedi", tur=None, kaynak="Usta", esik=None)
        o_bek = dict(ad="bekleme_ort", tur=None, kaynak=None, esik=None)
        vakalar = (
            ("amaç azalt", dict(karar=adet_k, amac=dict(yon="kucult", olcu=o_adet)), "secildi", 2,
             [dict(deger=1, kisitlar=["belirsiz"]), dict(deger=2, kisitlar=["saglar"]), dict(deger=3, kisitlar=["belirsiz"])], [1]),
            ("amaç artır", dict(karar=adet_k, amac=dict(yon="buyult", olcu=o_adet)), "secildi", 2,
             [dict(deger=1, kisitlar=["belirsiz"]), dict(deger=2, kisitlar=["saglar"]), dict(deger=3, kisitlar=["belirsiz"]), dict(deger=4, kisitlar=["belirsiz"])], [3, 4]),
            ("genel kural", dict(karar=kural_k, amac=dict(yon="kucult", olcu=o_bek)), "secildi", 2,
             [dict(deger="sira", kisitlar=["belirsiz"]), dict(deger="kisa", kisitlar=["saglar"])], [1]),
            ("hem belirsiz hem saglamaz", dict(karar=adet_k, amac=dict(yon="kucult", olcu=o_adet)), "secildi", 2,
             [dict(deger=1, kisitlar=["belirsiz", "saglamaz"]), dict(deger=2, kisitlar=["saglar"])], []),
            ("uygun-yok", dict(karar=adet_k, amac=dict(yon="kucult", olcu=o_adet)), "uygun-yok", None,
             [dict(deger=1, kisitlar=["belirsiz"]), dict(deger=2, kisitlar=["saglamaz"])], []),
        )
        for ad, m, neden, no, secenekler, beklenen in vakalar:
            with self.subTest(ad=ad):
                self.assertEqual(model.belirsiz_adaylar(m, neden, no, secenekler), beklenen)
        m = taslak(KISILER[0], karar=dict(alan="adet", kaynak=KISILER[0]["usta"], secenekler=[1, 2]),
                   amac=dict(yon="kucult", olcu=dict(ad="kaynak_adedi", tur=None, kaynak=KISILER[0]["usta"], esik=None)))["model"]
        olcu = [dict(ort=5.0, aralik=[4.0, 6.0])]
        ham = dict(model=m, belirli=False, varsayim=[], iz=None, oneri=1, neden="secildi", fark=None,
                   secenekler=[dict(deger=1, kisitlar=["belirsiz"], olculer=olcu), dict(deger=2, kisitlar=["saglar"], olculer=olcu)])
        var = model.tablo(ham, m)["oneri"]
        self.assertEqual((var["belirsiz"], var["uyari"]), ([1], model.UYARI))
        ham["secenekler"][0]["kisitlar"] = ["saglamaz"]
        self.assertEqual(set(model.tablo(ham, m)["oneri"]), {"no", "neden", "fark"})


class Onaysiz(Ortak):
    def test_onaysiz_kosu_yok(self):
        yanitlar = {"SSP-ONAY-RET": [lambda t: None], "SSP-ONAY-SURE": [firlat(onay.OnayHatasi("SSP-ONAY-SURE"))], "SSP-ONAY-PENCERE": [firlat(onay.OnayHatasi("SSP-ONAY-PENCERE"))],
                    "SSP-ONAY-EKSIK": [lambda t: "evet", lambda t: True, lambda t: {}, lambda t: dict(onay.ilk_durum(t), onay="evet"), lambda t: dict(onay.ilk_durum(t), kip="onayla"),
                                       lambda t: dict(onay.ilk_durum(t), goster=["kaynak"])]}
        for kod, sorular in yanitlar.items():
            for no, sor in enumerate(sorular):
                with self.subTest(kod=kod, no=no), self.motor_calismaz():
                    s = self.kos(taslak(KISILER[0]), "--cikti", str(self.k / "yeni"), sor=sor)
                    self.durdu(s, kod)
                    self.assertEqual(s.onay_ekrani, 1)
        self.assertFalse((self.k / "yeni").exists())

    def test_secenek_onay_yerine_gecmez(self):
        for ek in (["--onay"], ["--onay-kodu", "1"], ["--onay=evet"], ["--karar", "evet"], ["--karar=evet"]):
            for komut in ("model", "model-denetle"):
                with self.subTest(ek=ek, komut=komut), self.motor_calismaz():
                    self.durdu(self.kos(taslak(KISILER[0]), *ek, komut=komut), "SSP-ONAY-SECENEK")

    def test_dogrudan_cagri(self):
        args = ["model", "--dosya", self.yaz(taslak(KISILER[0])), "--yerel-izin"]
        with self.motor_calismaz():
            for cagri in (lambda: lab.main(args), lambda: model.run(args)):
                with self.assertRaises(onay.OnayHatasi) as h:
                    cagri()
                self.assertEqual(h.exception.kod, "SSP-ONAY-GEREKLI")
            for o in (None, "evet", onay.ver(dict(model.hazirla(args)["taslak"], izler=["0" * 64]), onay.ilk_durum(model.hazirla(args)["taslak"]))):
                with self.assertRaises(onay.OnayHatasi) as h:
                    model.hesapla(model.hazirla(args), o)
                self.assertEqual(h.exception.kod, "SSP-ONAY-GECERSIZ")

    def test_onaylanan_icerik_kosar(self):
        """Pencere açıkken dosya veya gösterilen taslak değişse de onaylanan içerik koşar."""
        t, baska = taslak(KISILER[0]), taslak(KISILER[0], tohum=5)

        def sor(x):
            self.yaz(baska)
            y = onay.ilk_durum(x)
            x["izler"][0] = "0" * 64
            x["okuma"].clear()
            return y
        s = self.kos(t, sor=sor)
        self.assertEqual((s.kod, s.hesap["model"], yuvarlak(s.hesap["secenekler"])), (0, t["model"], yuvarlak(motor.sonuc(t["model"])["secenekler"])))
        self.assertNotEqual(yuvarlak(s.hesap["secenekler"]), yuvarlak(motor.sonuc(baska["model"])["secenekler"]))

    def test_pencereden_once_durur(self):
        """Hazır olmayan taslak, yük sınırı, var olan klasör ve hatalı seçenek kullanıcıya hiç sorulmaz."""
        def dene(t, *ek, ileti=None):
            with self.motor_calismaz():
                s = self.kos(t, *ek, sor=firlat(AssertionError("soruldu")))
            self.durdu(s, ileti=ileti)
            self.assertEqual(s.onay_ekrani, 0)
        t = taslak(KISILER[0])
        dene(dict(t, dayanak=t["dayanak"][1:]), ileti=HAZIR_DEGIL)
        buyuk = "MODEL · Koşu çok büyük. Ufku, tekrarı veya seçenek sayısını azaltın."
        t = taslak(KISILER[0], ufuk=10**6, tekrar=51)
        t["dayanak"][-1]["hesap"] = "8*1000*1000/8"  # Aynı sözden bir milyon dakika.
        dene(t, ileti=buyuk)
        t["model"]["tekrar"] = 50
        self.assertEqual(model.yuk(t["model"]), model.YUK)  # Sınırın kendisi geçer.
        (self.k / "dolu").mkdir()
        dene(taslak(KISILER[0]), "--cikti", str(self.k / "dolu"), ileti="Çıktı zaten var.")
        for ek in (["--yerel-izin"], ["--ornek"], ["--cikti"], ["--yerel"], ["--mod", "C"], ["Zeynep"]):
            with self.subTest(ek=ek):
                dene(taslak(KISILER[0]), *ek)
        self.durdu(ic.calistir(["model", "--dosya", self.yaz(taslak(KISILER[0]))]), ileti="--yerel-izin gerekli")
        self.durdu(self.kos(taslak(KISILER[0]), "--cikti", "yeni", komut="model-denetle"))

    def test_yuk_butun_dagilimlar(self):
        d = dict(sabit=dict(deger=4), ustel=dict(ortalama=4), erlang=dict(k=3, ortalama=4), duzgun=dict(alt=2, ust=6), ucgen=dict(alt=1, tepe=3, ust=8))
        for ad, alan in d.items():
            m = kur([tur("A", dict(dagilim=ad, **alan), S(1)), tur("B", None, S(1))], isler=[{}] * 7, ufuk=400, tekrar=10, karar=dict(secenekler=[1, 2, 3]))
            self.assertEqual(model.yuk(m), (100 + 7) * 10 * 3, ad)


class Gizlilik(Ortak):
    def ciktilar(self, k, *args):
        """Bir komutun bütün çıkışları: ekran, ileti, kod ve paylaşılan dosya."""
        s = ic.calistir(list(args), onay.ilk_durum)
        return s, (s.kod, s.ekran, s.hata, s.hata_kodu, *(Path(p).read_text(encoding="utf-8") for p in s.dosyalar if ".yerel." not in p))

    def ayni(self, uret, *ek, komut="model"):
        """İki kullanıcının çıktısı bayt bayt aynı ve metinsiz. Döner: ilk Sonuc."""
        hepsi = []
        for no, k in enumerate(KISILER):
            klasor = self.k / k["klasor"] / str(len(list(self.k.rglob("*"))))
            klasor.mkdir(parents=True)
            yol = klasor / k["dosya"]
            yol.write_bytes(uret(k) if isinstance(uret(k), bytes) else json.dumps(uret(k), ensure_ascii=False).encode())
            s, c = self.ciktilar(k, komut, "--dosya", str(yol), "--yerel-izin", *ek, *(["--cikti", str(klasor / k["usta"])] if komut == "model" else []))
            self.temiz("".join(map(str, c)), k)
            hepsi.append((s, c))
        self.assertEqual(hepsi[0][1], hepsi[1][1])
        return hepsi[0][0]

    def test_saglam_taslak(self):
        for uret in (taslak, listeli):
            for komut in ("model", "model-denetle"):
                with self.subTest(uret=uret.__name__, komut=komut):
                    s = self.ayni(uret, komut=komut)
                    self.assertEqual((s.kod, s.hata, "…" in s.ekran, bool(s.yapi["okuma"])), (0, "", False, True))

    def test_bozuk_taslak(self):
        for ad, (_, okunur) in bozuklar(KISILER[0]).items():
            with self.subTest(ad=ad), self.motor_calismaz():
                s = self.ayni(lambda k: bozuklar(k)[ad][0])
                self.assertEqual((s.kod, s.ekran, s.onay_ekrani), (2, "", 0))
                self.assertEqual(HAZIR_DEGIL in s.hata, okunur)
                self.assertEqual(self.ayni(lambda k: bozuklar(k)[ad][0], komut="model-denetle").kod, 0 if okunur else 2)
                s = self.ayni(lambda k: bozuklar(k)[ad][0], lab.YEREL)
                self.assertRegex(s.hata, r"^SSP-KOMUT-(DEGER|METIN)\n$")
                self.assertEqual((s.kod, s.ekran), (2, ""))

    def test_okunamayan_dosya_ve_secenek(self):
        k = KISILER[0]
        yol = str(self.k / k["dosya"])
        for args in (["--dosya", yol, "--yerel-izin"], ["--dosya", str(self.k), "--yerel-izin"], ["--dosya", yol], ["--dosya", f"//sunucu/{k['usta']}", "--yerel-izin"],
                     [f"--{k['usta']}"], ["--dosya", yol, "--dosya", yol], [k["giris"]], ["--dosya"]):
            for komut in ("model", "model-denetle"):
                with self.subTest(args=args, komut=komut):
                    s, c = self.ciktilar(k, komut, *args)
                    self.assertEqual((s.kod, s.ekran), (2, ""))
                    self.temiz("".join(map(str, c)), k)
                    s, _ = self.ciktilar(k, komut, *args, lab.YEREL)
                    self.assertRegex(s.hata, r"^SSP-[A-Z-]+\n$")

    def test_yalniz_yerel(self):
        """Ekranda yalnız "bitti". Gerçek adlı sonuç iki yerel dosyadadır. Kip seçenekten veya pencereden gelir."""
        k = KISILER[0]
        for no, (ek, sor) in enumerate((([lab.YEREL], onay.ilk_durum), ([], lambda t: dict(onay.ilk_durum(t), kip="yerel")))):
            hedef = self.k / f"yerel{no}"
            s = self.kos(taslak(k), *ek, "--cikti", str(hedef), sor=sor)
            self.assertEqual((s.kod, s.ekran, s.hata, s.yapi), (0, "bitti\n", "", None))
            self.assertEqual(sorted(p.name for p in hedef.iterdir()), ["rapor.yerel.html", "sonuc.yerel.json"])
            kayit = json.loads((hedef / "sonuc.yerel.json").read_bytes())
            self.assertEqual((kayit["sema"], kayit["komut"], kayit["sonuc"]), ("yerel-1", "model", json.loads(json.dumps(s.hesap))))
            rapor = (hedef / "rapor.yerel.html").read_text(encoding="utf-8")
            self.assertIn(f"{k['usta']}: 1 adet", rapor)
            self.assertIn(str(model.aralik.yuvarla(s.hesap["secenekler"][0]["olculer"][0]["ort"])), rapor)
        s = self.kos(taslak(k), lab.YEREL)
        self.assertEqual((s.ekran, len(s.dosyalar), Path(s.dosyalar[0]).parent.parent.name), ("bitti\n", 2, "deneyler"))

    def test_son_kapi_sizintiyi_yakalar(self):
        """cikis yanlışlıkla ham metin yazarsa kapı onu siler."""
        k, asil = KISILER[0], model.cikis
        for komut in ("model", "model-denetle"):
            for metin in (k["usta"], k["asama"], k["giris"], k["neden"], "zeynep@ornek.test", str(self.k / "taslak.json")):
                with self.subTest(komut=komut, metin=metin), mock.patch.object(model, "cikis", lambda *a: dict(asil(*a), sizinti=f"x {metin} y")):
                    s = self.kos(taslak(k), komut=komut)
                    self.assertEqual((s.kod, s.yapi["sizinti"]), (0, "…"))

    def test_takma_adin_kendisi_aranmaz(self):
        for ad in ("Tür 01", "Aşama 12", "Kaynak 03", "İş 004"):
            self.assertEqual(kapi.son([f"{ad}: bekler"], [ad]), [f"{ad}: bekler"])


class Tanik(Ortak):
    def bozuk(self):
        """Yeni motorun ilk iz satırı bir dakika kaymış hâli."""
        asil = motor.kos

        def kos(*a, **k):
            s = copy.deepcopy(asil(*a, **k))
            for satir in (s["iz"] or [])[:1]:
                satir["bekleme"] += 1
            return s
        return mock.patch.object(motor, "kos", kos)

    def test_kuyruk_durur(self):
        dosya = self.yaz((ROOT / "examples/queue.json").read_bytes(), "kuyruk.json")
        for args in (["kuyruk"], ["kuyruk", "--dosya", dosya, "--yerel-izin"]):
            saglam = ic.calistir(args, onay.ilk_durum)
            self.assertEqual((saglam.kod, saglam.hata), (0, ""))
            with self.bozuk():
                self.durdu(ic.calistir(args, onay.ilk_durum), ileti=hizli.AYRILIK)
                yerel = ic.calistir([*args, lab.YEREL, "--cikti", str(self.k / "yeni")], onay.ilk_durum)
            self.assertEqual((yerel.kod, yerel.ekran, yerel.hata, (self.k / "yeni").exists()), (2, "", "SSP-KOMUT-DEGER\n", False))
            with mock.patch.object(hizli, "tanik_kuyruk") as tanik:  # Tanık çıktıya hiçbir şey eklemez.
                self.assertEqual(ic.calistir(args, onay.ilk_durum).ekran, saglam.ekran)
            self.assertEqual(tanik.call_count, 1)

    def test_model_durur(self):
        t = listeli(KISILER[0], 5)
        t["model"]["asamalar"][0]["kaynaklar"] = [KISILER[0]["tezgah"]]
        self.assertTrue(hizli.tanik_model(t["model"]))
        with self.bozuk():
            self.durdu(self.kos(t), ileti=hizli.AYRILIK)


class Komut(Ortak):
    def test_gercek_komut_satiri(self):
        """stdout, stderr ve çıkış kodu, gerçek girişten. Onay penceresi yerine sürücünün yanıtı gelir."""
        betik, yol = self.k / "surucu.py", self.yaz(taslak(KISILER[0]))
        betik.write_text(SURUCU, encoding="utf-8")
        beklenen = {("paylas", "model"): 0, ("yerel", "model"): 0, ("ret", "model"): 2, ("ret", "model-denetle"): 0}
        for (kip, komut), kod in beklenen.items():
            with self.subTest(kip=kip, komut=komut):
                r = subprocess.run([sys.executable, "-B", "-X", "utf8", str(betik), str(ROOT / "scripts"), kip, "lab.py", komut, "--dosya", yol, "--yerel-izin"],
                                   capture_output=True, cwd=self.k, stdin=subprocess.DEVNULL, timeout=120)
                self.assertEqual(r.returncode, kod, r.stderr)
                self.temiz((r.stdout + r.stderr).decode("utf-8"), KISILER[0])
                self.assertEqual(b"SSP-ONAY-RET" in r.stderr, kod == 2)
                if kip == "yerel":
                    self.assertEqual(r.stdout, b"bitti\n")
                elif kod == 0:
                    self.assertEqual(json.loads(r.stdout)["komut"], komut)

    def test_listede(self):
        self.assertLess({"model", "model-denetle"}, set(lab.KAPSAM))
        self.assertTrue(any(x.startswith("model --dosya") for x in lab.main([])["komutlar"]))


class Pencere(unittest.TestCase):
    """Gerçek pencere. Ekran yoksa pencerenin açılamadığı ve onay üretmediği sınanır."""

    def ac(self, satirlar, islem):
        t = dict(komut="model", izler=["0" * 64], yerel_sabit=False, yerel_klasor="deneyler/x", goster_ek=[], tablolar=[], okuma=satirlar)
        try:
            import tkinter as tk
            tk.Tk().destroy()
        except Exception:
            with self.assertRaises(onay.OnayHatasi) as h:
                pencere.sor(t, sure=1)
            self.assertEqual(h.exception.kod, "SSP-ONAY-PENCERE")
            return None

        class Tk(tk.Tk):
            def __init__(self):
                super().__init__()
                self.after(300, lambda: (self.update(), islem(self)))
        with mock.patch("tkinter.Tk", Tk), contextlib.redirect_stdout(io.StringIO()) as o, contextlib.redirect_stderr(io.StringIO()) as e:
            y = pencere.sor(t, sure=30)
        self.assertEqual((o.getvalue(), e.getvalue()), ("", ""))
        return t, y

    def hepsi(self, w):
        return [w, *(a for c in w.winfo_children() for a in self.hepsi(c))]

    def test_bes_yuz_islik_liste(self):
        """Bütün satırlar kutudadır, son satıra kaydırılır, düğmeler ekrandadır. Metin düzenlenemez."""
        m = listeli(KISILER[0], 500)
        satirlar = [*model.okuma(m), "Varsayım: son\u202e\nsatır"]
        self.assertGreater(len(satirlar), 510)

        def islem(pen):
            kutu, = (w for w in self.hepsi(pen) if w.winfo_class() == "Text")
            self.assertEqual(kutu.get("1.0", "end-1c").split("\n"), [*satirlar[:-1], "Varsayım: son satır"])
            self.assertTrue(any("Modelin geri okuması" in str(w.cget("text")) for w in self.hepsi(pen) if w.winfo_class() == "TLabel"))
            self.assertIsNone(kutu.bbox("end-1c"))
            kutu.event_generate("<MouseWheel>", delta=-120)
            pen.update()
            self.assertGreater(kutu.yview()[0], 0)
            kutu.yview_moveto(1)
            pen.update()
            self.assertIsNotNone(kutu.bbox("end-1c"))
            kutu.insert("1.0", "ek")
            self.assertNotEqual(kutu.get("1.0", "1.2"), "ek")
            onayla, = (w for w in self.hepsi(pen) if w.winfo_class() == "TButton" and w.cget("text") == "Onayla")
            self.assertLessEqual(onayla.winfo_rooty() + onayla.winfo_height(), pen.winfo_screenheight())
            onayla.invoke()
        if sonuc := self.ac(satirlar, islem):
            self.assertEqual(sonuc[1], onay.ilk_durum(sonuc[0]))

    def test_vazgec(self):
        def islem(pen):
            next(w for w in self.hepsi(pen) if w.winfo_class() == "TButton" and w.cget("text") == "Vazgeç").invoke()
        if sonuc := self.ac(["Usta: 1 adet."], islem):
            self.assertIsNone(sonuc[1])


if __name__ == "__main__":
    unittest.main()

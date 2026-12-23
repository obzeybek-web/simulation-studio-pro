"""Yatırım kaydından yönetici özeti, fizibilite raporu ve sunum. Benzetim yapmaz, yeni sayı üretmez, yalnız kayıttaki sonucu anlatır.

Üç belge aynı Olgu nesnesini okur, bu yüzden aynı karar, tutar ve sınır üçünde de aynı yazılır. Ağ, dış dosya ve betik yoktur.
"""
import hashlib
from html import escape
import json
import re

import cizim
import sunum
import tani
from cizim import INK, KIRMIZI, LACI, MAVI, MOR, SARI, SOLUK, TURUNCU, YESIL, sayi
from comparison import local_path
from horizon import gerekli
from site_plan import digest

UYARI = "Sentetik deney. Yatırım, saha veya emniyet onayı değildir."
DURUM = dict(uygun="Uygun", hizmet="Hizmet yetmez", belirsiz="Hizmet kesin değil", butce="Bütçeyi aşar", bilinmiyor="Bilinmiyor", denenmedi="Denenmedi")
AZAMI_KAYIT = 64 * 1024 * 1024
Y5 = range(5)


def kucult(s):
    return s.replace("İ", "i").replace("I", "ı").lower()


def buyut(s):
    return {"i": "İ", "ı": "I"}.get(s[:1], s[:1].upper()) + s[1:]


def liste(a):
    a = list(a)
    return a[0] if len(a) == 1 else ", ".join(a[:-1]) + " ve " + a[-1] if a else ""


def yuz_bp(bp):
    return "%" + f"{bp / 100:g}".replace(".", ",")


def yuz_esik(x, bp):
    """Tek basamak eşiğin öte yanını gösterecekse basamak artar. Sayfadaki kuralla aynıdır."""
    for n in range(1, 5):
        m = sayi(100 * x, n)
        if (round(float(m.replace(".", "").replace(",", ".")) * 1e4) >= bp * 100) == (round(1e6 * x) >= bp * 100) or n == 4:
            return "%" + m


def ayri(a, sinir):
    """Ortalama ve sınır tek basamakta aynı görünüyorsa ayrışana kadar basamak artar."""
    n = next((n for n in (1, 2, 3) if sayi(a, n) != sayi(sinir, n)), 1)
    return sayi(a, n), sayi(sinir, n)


class Olgu:
    """Kaydın okunur anlatımı. Bütün belgeler sayılarını ve cümlelerini buradan alır."""

    def __init__(self, D):
        self.D, self.G, self.K, self.H = D, D["girdi"], D["karar"], D["hesap"]
        self.P = {p["kod"]: p for p in D["planlar"]}
        self.hic, self.dag, self.aday = self.P[D["kiyas"][0]], self.P[D["kiyas"][1]], self.P[self.K["aday"]]
        self.kazandi, self.acik, self.tam = self.K["en_iyi"] is not None, self.K["acik"], D["arama"]["tam_sayim"]
        self.curudu = self.K["teyit"] == "dogrulanmadi"  # Seçim kayıtta durur ama uygulanacak öneri gibi sunulmaz.
        self.yat, self.bp, self.sbp, self.sy = self.G["yatirimlar"], self.G["hizmet"]["asgari_zamaninda_bp"], self.G["hizmet"]["stres_asgari_bp"], self.G["stres"]["yil"]
        self.ilk = sum(x["yil"] == 0 for x in self.G["filo"]["lokomotifler"])
        self.son = D["yillar"][4]["lokomotif"]
        self.kismi, self.on_iz = self.H["kismi"], bool(self.K["on_iz"] and self.K["on_iz"]["secim"])  # Yarım hesapta görülen plan, seçim değildir.
        self.secili_ad = "Seçilen takvim" if self.kazandi else "Ön izdeki takvim" if self.on_iz else "En yakın takvim"
        self.kutu_ad = (("Geçici seçim" if self.acik else "Seçilen takvim") if self.kazandi else "Ön iz. Hesap yarım, kesin seçim değildir" if self.on_iz
                        else "Hesap yarım. En yakın plan, öneri değildir" if self.kismi else "En yakın plan, öneri değildir")
        self.fark_ad = "Seçilene fark" if self.kazandi else "Gösterilene fark"
        self.ek, self.teyit, self.U = D["ek_tekrar"], D["teyit_grubu"], D["duyarlilik"]
        self.kiyas = self.U and self.U["kiyas"]  # Değişim hesabının ölçtüğü plan: "secim", "baska_plan" veya "yok".
        self.yil_ad = [f"{y['yil']}. yıl" for y in D["yillar"]]
        self.takvim_yili = [y["bas"][:4] for y in D["yillar"]]

    # Adlar ve tutarlar
    def mtl(self, x):
        return "bilinmiyor" if x is None else sayi(x / 1e6) + " milyon TL"

    def m(self, x, isaret=False):
        return "?" if x is None else ("+" if isaret and x > 0 else "") + sayi(x / 1e6)

    def siparis(self, p):
        return sorted(((o, i, x, g, s) for i, (x, o, g, s) in enumerate(zip(self.yat, p["siparis"], p["giris"], p["son_yil"])) if o), key=lambda v: v[:2])

    def ad(self, p):
        p = self.P[p] if isinstance(p, str) else p
        s = [f"{kucult(x['kisa'])} {o}. yıl" for o, _, x, _, _ in self.siparis(p)]
        if not s:
            return "Yalnız yeniden dağıtım" if p["dagitim"] else "Hiçbir şey değişmez"
        return buyut(", ".join((["yeniden dağıtım"] if p["dagitim"] else []) + s))

    def dugum(self, p, y, stres=False):
        return self.D["dugumler"][p["dugum"]["stres" if stres else "normal"][y]]

    def zamaninda(self, p, y, stres=False):
        return yuz_esik(self.dugum(p, y, stres)["zamaninda"], self.sbp if stres else self.bp)

    def kusur(self, p):
        p = self.P[p] if isinstance(p, str) else p
        if p["durum"] == "denenmedi":
            return "bu kipte denenmedi"
        if p["durum"] == "butce":
            return liste(f"{y}." for y in p["butce_asan"]) + " yılın bütçesine sığmıyor"
        yil = lambda d: [f"{i + 1}." for i in Y5 if i < len(p["normal"]) and p["normal"][i] == d]
        stres = p["stres"][self.sy - 1] if p["stres"] else None
        if yil("asar"):
            return liste(yil("asar")) + " yılda hizmet eşiği sağlanmıyor" + (", " + liste(yil("belirsiz")) + " yılda kesin değil" if yil("belirsiz") else "")
        if stres == "asar":
            return "ortak kesinti yılında eşik sağlanmıyor"
        if yil("belirsiz"):
            return liste(yil("belirsiz")) + " yılda eşiğin sağlandığı kesin değil"
        return "ortak kesinti yılında eşiğin sağlandığı kesin değil" if stres == "belirsiz" else ""

    # Karar
    def adimlar(self):
        """Seçilen takvimin cümleleri."""
        p = self.aday
        c = ["Ekipler bugün yeniden dağıtılır."] if p["dagitim"] else []
        c += [f"{x['kisa']} {o}. yılda sipariş edilir, {g}. yılda devreye girer." for o, _, x, g, _ in self.siparis(p)]
        return c or ["Hiçbir değişiklik yapılmaz."]

    def baslik(self):
        return f"Filo {self.ilk} lokomotiften {self.son} lokomotife çıkarken yatırım takvimi"

    def sonuc(self):
        if not self.kazandi:
            return {"eksik": "Eksik bilgi var, plan seçilemiyor", "uygulanamaz": "Denenen hiçbir plan koşulları sağlamıyor", "kismi": "Hesap yarım kaldı, kesin seçim yok"}.get(
                self.K["durum"], "Sınanan planların hiçbiri koşulları kesin sağlamıyor, karar açık" if self.K["sinanmayan"] else "Hiçbir plan koşulları kesin sağlamıyor, karar açık")
        if self.curudu:
            return "Bağımsız teyit modelin seçimini doğrulamadı, karar açık"
        n = len(self.siparis(self.aday))
        ne = "yeni sipariş gerektirmeyen" if not n else {1: "tek", 2: "iki", 3: "üç"}[n] + " siparişli"
        return f"Model {ne} takvimi {'öne çıkarıyor, karar açık' if self.acik else 'seçti, bağımsız teyit doğruladı'}"

    def kapi(self):
        """Net git veya gitme. Gerçek karar her zaman kapalıdır, çünkü girdi sentetiktir."""
        gercek = ("Gerçek yatırım: GİTME", "Girdi sentetik. Maliyet belgesi, saha ölçümü ve emniyet değerlendirmesi bekliyor.")
        if not self.kazandi:
            return gercek, ("Model içinde: GİTME", " ".join(self.acik) + (" Önce hesabı tamamlayın." if self.kismi else "")), KIRMIZI
        if self.curudu:
            return gercek, ("Model içinde: GİTME", " ".join(self.acik) + " Görülmemiş geleceklerde ya seçim bir koşulu sağlamadı ya da bütün koşulları sağlayan daha ucuz bir plan çıktı."), KIRMIZI
        if self.acik:
            nerede = f"{self.ek['tekrar']} taze gelecekte" if self.K["dayanak"] == "ek" else f"{self.D['arama']['tekrar']} taban geleceğinde"
            return gercek, ("Model içinde: KOŞULLU", f"Koşulları {nerede} sağladı. " + " ".join(self.acik)), SARI
        return gercek, ("Model içinde: GİT", f"Bütün koşullar sağlanıyor ve bağımsız teyit geçti. Teyit yalnız dondurulan {len(self.teyit['dondurma']['adaylar'])} adayı kapsar."), YESIL

    def kapsam(self):
        A, t = self.D["arama"], self.teyit
        return (("Kısmi sonuç, hesap yarım kaldı. " if self.kismi else "") + f"Kip {self.H['kip']}, {'hızlı ön arama' if self.H['kip'] == 'B' else 'geniş tarama'}. {A['plan']} planın {'tamamı' if A['benzetilen'] == A['plan'] else str(A['benzetilen']) + ' tanesi'}, "
                f"aynı {A['tekrar']} gelecekte gün gün yürütüldü." + (f" {len(self.ek['adaylar'])} yakın aday {self.ek['tekrar']} taze gelecekte yeniden sınandı." if self.ek["planlar"] else "")
                + (f" Dondurulan {len(t['dondurma']['adaylar'])} aday hiç görülmemiş {t['tekrar']} gelecekte bir kez teyit edildi." if t and t["planlar"] and not self.kismi else " Bağımsız teyit başladı, hesap yarım kaldığı için sonucu kesin sayılmaz." if t else " Bağımsız teyit yapılmadı."))

    def yatirimsiz(self):
        k, n = self.D["kapasite"][0], self.dugum(self.hic, 4)
        son = f"5. yılda {sayi(n['aksayan']['ort'], 0)} görev aksıyor, zamanında çıkan pay {self.zamaninda(self.hic, 4)}."
        if k["son_uygun_yil"] == 5:
            return "Yatırım yapılmasa da eşik beş olağan yılda korunuyor", son + (f" Ancak {self.kusur(self.hic)}." if self.kusur(self.hic) else "")
        if k["son_uygun_yil"]:
            return f"Yatırım yapılmazsa hizmet eşiği {k['son_uygun_yil']}. yıldan sonra korunmuyor", son
        return "Yatırım yapılmazsa eşik ilk yılda bile kesin sağlanmıyor", son

    def dar(self):
        """Yatırımsız yolda yıl yıl en çok sıkışan kaynak."""
        if not self.D["darbogaz"]:
            return "Darboğaz sınaması bu koşuda yapılmadı."
        gr = []
        for y in self.D["darbogaz"]["planlar"][0]["yillar"]:
            if y["darbogaz"]:
                if gr and gr[-1][0] == y["darbogaz"]:
                    gr[-1][2] = y["yil"]
                else:
                    gr.append([y["darbogaz"], y["yil"], y["yil"]])
        aile = lambda k: "atölye yeri" if k == "atolye" else kucult(self.G["islemler"][k])
        return "En çok sıkışan kaynak: " + liste(f"{a}. yılda {aile(k)}" if a == b else f"{a}–{b}. yılda {aile(k)}" for k, a, b in gr) + "." if gr else "Belirgin bir darboğaz yok."

    def dagitim(self):
        if self.dag["npv"] is None or self.hic["npv"] is None:
            return "Yeniden dağıtımın maliyet etkisi bilinmiyor."
        f, k = self.dag["npv"] - self.hic["npv"], self.kusur(self.dag)
        return f"Yalnız yeniden dağıtım bugünkü maliyeti {self.mtl(abs(f))} {'düşürüyor' if f < 0 else 'artırıyor'}" + (f", ama {k}." if k else " ve koşulları tek başına sağlıyor.")

    def tutarlar(self, p):
        """(aşama, gelecek sayısı, TL). Aşamaların gelecekleri ayrıdır, aynı planın tutarı bu yüzden biraz farklıdır."""
        from yatirim_report import tutarlar
        return tutarlar(self.D, p)

    def dayanak(self):
        """Aynı takvimin taban, ek tekrar ve teyit tutarları, tek cümle."""
        t, tek = self.tutarlar(self.aday), any(q["kod"] == self.hic["kod"] for b in (self.ek, self.teyit) if b for q in b["planlar"])
        if len(t) == 1 or t[0][2] is None:
            return ""
        return f" Aynı takvim {liste(f'{n} {ad} geleceğinde {self.mtl(tl)}' for ad, n, tl in t[1:])}." + ("" if tek else " Yatırımsız yol yalnız tabanda koştu, fark oradan okunur.")

    def dayanak_tablosu(self):
        """Ek tekrar ve teyitte sınanan planların tutarı, her aşama kendi sütununda. Döner: başlık ve satırlar."""
        kod = list(dict.fromkeys([self.aday["kod"], *(q["kod"] for b in (self.teyit, self.ek) if b for q in b["planlar"])]))
        asama = [("taban", self.D["arama"]["tekrar"]), *([("ek tekrar", self.ek["tekrar"])] if self.ek["planlar"] else []), *([("teyit", self.teyit["tekrar"])] if self.teyit and self.teyit["planlar"] else [])]
        if len(asama) == 1:
            return None, []
        return ["Bugünkü maliyet, milyon TL", *(f"{buyut(ad)}, {n} gelecek" for ad, n in asama)], [[self.ad(k), *(next((self.m(tl) for a, _, tl in self.tutarlar(self.P[k]) if a == ad), "sınanmadı") for ad, _ in asama)] for k in kod]

    def maliyet(self):
        """Başlık ve cümle. Beklenen maliyettir, garanti edilmiş tasarruf değildir."""
        if self.aday["npv"] is None or self.hic["npv"] is None:
            return "Maliyet farkı hesaplanamıyor", "Girdide bilinmeyen tutar var, bilinmeyen tutar sıfır sayılmaz."
        f = self.aday["npv"] - self.hic["npv"]
        return (f"{self.secili_ad} yatırımsız yoldan {self.mtl(abs(f))} {'daha ucuz' if f < 0 else 'daha pahalı'}" if f else f"{self.secili_ad} yatırımsız yolla aynı maliyette",
                f"Beş yılın bugünkü maliyeti {self.mtl(self.aday['npv'])}, yatırımsız yolda {self.mtl(self.hic['npv'])}. {self.G['fiyat_yili']} fiyatıyla, yıllık reel iskonto {yuz_bp(self.G['iskonto_bp'])}. "
                f"Filo işletme gideri dahildir. İki tutar ve fark, {self.D['arama']['tekrar']} ortak taban geleceğinin ortalamasıdır." + self.dayanak())

    def farklar(self):
        if self.aday["kalem"] is None or self.hic["kalem"] is None:
            return []
        return [(ad, self.aday["kalem"][k] - self.hic["kalem"][k], renk) for k, ad, renk in cizim.KALEM]

    def neden(self):
        """Takvimin gerekçesi: her sipariş için bir yıl geç, bir yıl erken ve hiç."""
        c = []
        if not self.kazandi:
            return c
        for o, i, x, _, s in self.siparis(self.aday):
            def komsu(yil):
                return next((q for q in self.D["planlar"] if q["dagitim"] == self.aday["dagitim"] and q["siparis"] == [yil if j == i else v for j, v in enumerate(self.aday["siparis"])]), None)
            yaz = lambda q: ("sonuç bilinmiyor, bu kipte denenmedi" if q["durum"] == "denenmedi" else self.kusur(q) if q["durum"] != "uygun" else f"koşullar sağlanıyor ama maliyet {self.mtl(q['npv'] - self.aday['npv'])} artıyor"
                             if q["npv"] >= self.aday["npv"] else f"koşullar sağlanıyor, taban geleceklerinde maliyet {self.mtl(self.aday['npv'] - q['npv'])} daha düşük görünüyor")
            gec, erken, yok = komsu(o + 1) if o + x["devre_yil"] < 5 else None, komsu(o - 1) if o > 1 else None, komsu(0)
            c.append((f"{x['kisa']} neden {o}. yılda?", " ".join(([f"Bir yıl geç verilirse {yaz(gec)}."] if gec else ["Daha geç verilen sipariş beş yıl içinde devreye girmiyor."]) + ([f"Bir yıl erken verilirse {yaz(erken)}."] if erken else [])
                                                                  + ([f"Hiç verilmezse {'sonuç bilinmiyor, bu kipte denenmedi' if yok['durum'] == 'denenmedi' else self.kusur(yok) or 'koşullar yine sağlanıyor'}."] if yok else [])
                                                                  + ([f"Fiziksel ömrü {s}. yılın sonunda doluyor."] if s < 5 else []))))
        return c

    def secenekler(self, n=8):
        """Kıyas satırları: taban yolları, seçim, yakın rakipler, sonra bütçeye sığan en yakın planlar."""
        kod = [*self.D["kiyas"], *self.K["belirsiz_ucuz"], *self.K["sinanmayan"][:2]]
        kalan = sorted((p for p in self.D["planlar"] if p["dugum"] and p["durum"] in ("uygun", "belirsiz", "hizmet")), key=lambda p: (("uygun", "belirsiz", "hizmet").index(p["durum"]), p["npv"] or 0))
        return [self.P[k] for k in list(dict.fromkeys([*kod, *(p["kod"] for p in kalan)]))[:n]]

    def tutar_notu(self):
        """Tablodaki tutar ve sonucun hangi geleceklerden geldiği."""
        return (f" Tutarlar {self.D['arama']['tekrar']} taban geleceğinin ortalamasıdır" + (f", sınanan {len(self.ek['adaylar'])} adayın sonucu {self.ek['tekrar']} taze gelecektendir." if self.ek["planlar"] else ".")
                + (" Hesap yarım kaldığı için bütün durumlar ön izdir." if self.kismi else ""))

    def sonuc_yaz(self, p):
        return "Seçilen" if p is self.aday and self.kazandi else buyut(self.kusur(p) or DURUM[p["durum"]]) + (" (ön iz)" if self.kismi else "")

    # Belirsizlik
    def kosul_ad(self, c):
        return f"Ortak kesinti, {c['yil']}. yıl" if c["kesinti"] else f"{c['yil']}. yıl"

    def one_cikan(self, en_cok=None):
        """Son aşamanın adayları ve kaç aday dışarıda kaldı. en_cok verilirse teyitte sıra: seçim, seçimi çürüten, elenmemiş rakipler, ötekiler."""
        t = self.teyit if self.teyit and self.teyit["planlar"] else None
        ilk, *rakip = (t or self.ek)["planlar"] or [None]
        if t and en_cok:
            rakip.sort(key=lambda p: 0 if self.curuten(p) else 2 if p["durum"] == "hizmet" or p["fark"]["aralik"][0] > 0 else 1)
        yer = en_cok - 1 if en_cok else len(rakip)
        return [ilk, *rakip[:yer]] if ilk else [], max(0, len(rakip) - yer)

    def curuten(self, p):
        """Teyitte her koşulu sağlayan ve kesin daha ucuz rakip."""
        return p["durum"] == "uygun" and p["fark"] is not None and p["fark"]["aralik"][1] < 0

    def asamalar(self, en_cok=None):
        """Aynı kritik koşulun taban, ek ve teyit aralıkları. Aşamalar ayrı gelecekler kullanır."""
        son = self.teyit if self.teyit and self.teyit["planlar"] else self.ek
        cikti = []
        for p in self.one_cikan(en_cok)[0]:
            j = p["kritik"]
            c, n = p["kosullar"][j], self.dugum(self.P[p["kod"]], p["kosullar"][j]["yil"] - 1, p["kosullar"][j]["kesinti"])["aksayan"]
            v = [(f"Taban, {self.D['arama']['tekrar']}", n["ort"], n["aralik"], "B7C1CA")]
            e = next((q["kosullar"][j] for q in self.ek["planlar"] if q["kod"] == p["kod"]), None)
            if e:
                v.append((f"Ek, {self.ek['tekrar']}", e["ort"], e["aralik"], "9CC3DD"))
            if son is self.teyit:
                v.append((f"Teyit, {self.teyit['tekrar']}", c["ort"], c["aralik"], "C9BAE3"))
            cikti.append((self.ad(p["kod"]), f"{self.kosul_ad(c)}, izin verilen {sayi(c['sinir'])} aksama", c["sinir"], v))
        return cikti

    def ayrim(self):
        """Seçim ile teyidin güvencesi ayrı şeylerdir: teyide girmeyen planlar neye dayanarak elendi?"""
        ic = set(self.teyit["dondurma"]["adaylar"])
        dis = [p for p in self.D["planlar"] if p["kod"] not in ic]
        kapsam_disi, butce = self.teyit["dondurma"]["kapsam_disi"], sum(p["durum"] == "butce" for p in dis)
        elenen = len(dis) - butce - len(kapsam_disi) - sum(p["durum"] == "denenmedi" for p in dis)
        c = [f"{butce} tanesi bütçeyi aşıyor"] * bool(butce) + [f"{elenen} tanesi önceki aşamalarda tek tek %95 aralıkla elendi"] * bool(elenen) + [f"{len(kapsam_disi)} tanesi elenemedi ama teyide sığmadı"] * bool(kapsam_disi)
        return f"Teyidin birlikte %95 güvencesi yalnız dondurulan {len(ic)} aday içindir." + (f" Öteki {len(dis)} planın {liste(c)}. Bunlar güvenceye girmez." if c else "")

    def belirsizlik(self, en_cok=None):
        """Başlık ve cümleler. İlk cümle her zaman kaç gelecekte sınandığını söyler. en_cok: slaytta anlatılacak en çok aday."""
        t = self.teyit
        if self.kismi:
            return "Hesap yarım kaldı, seçim sınanmış sayılmaz", [
                f"Yalnız {self.D['arama']['tekrar']} taban geleceği" + (f", {self.ek['tekrar']} taze gelecek" if self.ek["tekrar"] else "") + (f", {t['tekrar']} teyit geleceği" if t and t["tekrar"] else "") + " tamamlandı.",
                *self.H["kalan"], "Varsa aşağıdaki aralıklar tamamlanan geleceklerin ön izidir. Hesap bitmeden seçim, sıralama veya teyit sonucu yazılmaz."]
        if t and t["planlar"]:
            bas = {"dogrulandi": "Görülmemiş geleceklerde seçim doğrulandı", "belirsiz": "Görülmemiş geleceklerde sonuç kesinleşmedi, karar açık",
                   "dogrulanmadi": "Görülmemiş gelecekler seçimi doğrulamadı, karar açık"}[t["sonuc"]]
            c = [f"{len(t['dondurma']['adaylar'])} aday ve karar kuralı dondurulduktan sonra {t['tekrar']} yeni gelecekte bir kez sınandı. {t['dondurma']['aralik_sayisi']} aralığın tamamı birlikte %95 güvenlidir."]
            (s, *rakip), disarida = self.one_cikan(en_cok)
            k = s["kosullar"][s["kritik"]]
            yer = lambda c_: "ortak kesinti yılında" if c_["kesinti"] else f"{c_['yil']}. yılda"
            c.append(f"Seçilen takvim her koşulu sağlıyor, en dar yer {yer(k)} {sayi(k['marj'])} aksamalık pay." if s["durum"] == "uygun" else
                     f"Seçilen takvimde {yer(k)} eşik {'sağlanmıyor' if k['durum'] == 'asar' else 'kesin değil'}.")
            for p in rakip:
                k, (a, b) = p["kosullar"][p["kritik"]], p["fark"]["aralik"]
                f = f"{self.ad(p['kod'])}: "
                c.append(f + (f"{yer(k)} eşiği sağlamıyor." if p["durum"] == "hizmet" else f"{self.mtl(p['fark']['ort'])} daha pahalı." if a > 0 else
                              f"{self.mtl(abs(p['fark']['ort']))} daha {'ucuz' if b < 0 else 'ucuz görünüyor ama maliyette ayrışmıyor' if p['fark']['ort'] < 0 else 'pahalı görünüyor ama maliyette ayrışmıyor'}"
                              + (f", ama {yer(k)} ortalama {ayri(k['ort'], k['sinir'])[0]} aksama var, izin verilen {ayri(k['ort'], k['sinir'])[1]}. Eşiği sağladığı kesin değil." if p["durum"] == "belirsiz" else " ve koşulları sağlıyor.")))
            return bas, c + [f"Dondurulan öteki {disarida} adayın sonucu fizibilite raporundadır."] * bool(disarida) + [self.ayrim()]
        if self.ek["planlar"]:
            bas = {"ayni": "Ek tekrar seçimi değiştirmedi", "degisti": "Ek tekrar seçimi değiştirdi" if self.ek["taban_secim"] else "Tabanda kesin seçim yoktu, seçim ek tekrardan geldi", "acik": "Ek tekrar kesin seçim vermedi"}[self.ek["sonuc"]]
            c = [f"{self.ek['neden']} Bu yüzden {len(self.ek['adaylar'])} aday {self.ek['tekrar']} taze gelecekte yeniden sınandı ve karar yalnız onlardan okundu."]
            for p in self.ek["planlar"]:
                k = p["kosullar"][p["kritik"]]
                if p["durum"] == "belirsiz":
                    c.append(f"{self.ad(p['kod'])}: {self.kosul_ad(k)} için ortalama {ayri(k['ort'], k['sinir'])[0]} aksama, izin verilen {ayri(k['ort'], k['sinir'])[1]}. Eşiği sağladığı kesin değil.")
            if self.K["sinanmayan"]:
                c.insert(1, f"Seçimin yerini alabilecek {len(self.K['sinanmayan'])} plan bu aşamada sınanmadı: {liste(self.ad(k) for k in self.K['sinanmayan'][:3])}.")
            return bas, c + ["Bu bağımsız bir teyit değildir. Teyit yalnız kullanıcının başlattığı C kipinde yapılır."]
        return "Ek tekrar gerekmedi", [self.ek["neden"]]

    # Kararı değiştirenler
    def degisim(self):
        """Değişim hesabının başlığı ve hangi planı, hangi geleceklerle ölçtüğü. Son seçim ölçülmediyse bu açıkça yazılır."""
        A, son = self.D["arama"], "" if self.tam else f" Yalnız denenen {self.D['arama']['benzetilen']} plan arasında geçerlidir."
        if not self.U:
            return "Değişim hesabı yapılmadı", ("Hesap yarım kaldığı için" if self.kismi else "Girdide eksik bilgi olduğu için") + " kararı neyin değiştireceği hesaplanmadı."
        if self.kiyas == "yok":
            if not self.kazandi:
                return "Kesin seçim olmadığı için değişim hesabı yok", "Değişim hesabı kesin bir seçime göre yapılır. Bu deneyde kesin seçim yok."
            return ("Değişim hesabı bu seçim için kullanılamaz", f"Değişim hesabı {A['tekrar']} taban geleceğinde yapılır ve orada kesin seçim yoktu. Seçim {self.ek['tekrar']} taze gelecekten geldi. "
                    "Bu yüzden seçilen takvim için dönüm noktası veya koşul kıyası yazılmadı.")
        if self.kiyas == "baska_plan":
            return ("Değişim hesabı seçilen takvimin değil, taban seçiminin", f"Aşağıdaki satırlar son seçimin değil, {A['tekrar']} taban geleceğindeki seçimin değerlendirmesidir: {self.ad(self.U['temel'])}. "
                    + (f"Ek tekrar bu planı bıraktı ve {self.ad(self.aday)} planını seçti. Seçilen takvim için dönüm noktası hesaplanmadı." if self.kazandi else "Ek tekrar bu seçimi kesinleştirmedi.") + son)
        etken = self.etkenler()
        return ("Kararı değiştirebilen etkenler: " + liste(etken[:3]) if etken else "Denenen koşullarda karar değişmiyor"), f"Bütün satırlar seçilen takvimi {A['tekrar']} taban geleceğinde ölçer." + son

    def kosullar(self):
        """(koşul, sonuç, karar aynı mı). Kıyas ölçüsü taban seçimidir, son seçimden farklıysa degisim() bunu yazar."""
        if not self.U or not self.U["temel"]:
            return []
        t, son = self.U["temel"], []
        yaz = lambda r: ("Karar aynı" if self.kiyas == "secim" else "Taban seçimi aynı") if r["secim"] == t else self.ad(r["secim"]) if r["secim"] else "Kesin uygun plan kalmıyor" if r["durum"] == "belirsiz" else "Uygun plan kalmıyor"
        son += [(k["ad"], yaz(k), k["secim"] == t) for k in self.U["kosul"]]
        for ad, alan in (("Hizmet eşiği", "hizmet"), ("Reel iskonto", "iskonto")):
            gr = []
            for r in self.U[alan]:
                if gr and gr[-1][0]["secim"] == r["secim"] and gr[-1][0]["durum"] == r["durum"]:
                    gr[-1].append(r)
                else:
                    gr.append([r])
            son += [(f"{ad} {liste(yuz_bp(r['bp']) for r in g)}", yaz(g[0]), g[0]["secim"] == t) for g in gr]
        for ad, alan in (("Yıllık bütçe sınırı yok", "butcesiz"), ("Ortak kesinti koşulu yok", "stressiz")):
            if self.U[alan]:
                son.append((ad, yaz(self.U[alan]), self.U[alan]["secim"] == t))
        return son

    def donumler(self):
        """(ad, alt kat, üst kat, cümle). Yalnız kararı 0–5 kat arasında değiştirebilen tutarlar."""
        son = []
        for t in self.U["tutar"] if self.U else []:
            if not t["alt"] and not t["ust"]:
                continue
            c = []
            for yon, x in (("altında", t["alt"]), ("üstünde", t["ust"])):
                if x:
                    c.append(f"{sayi(x['tl'], 0)} TL {yon}: " + (self.ad(x["secim"]) if x["secim"] else "kesin uygun plan yok" if x["durum"] == "belirsiz" else "uygun plan yok") + (" (bütçe sınırı)" if x["neden"] == "butce" else ""))
            son.append((t["ad"], t["alt"] and t["alt"]["kat"], t["ust"] and t["ust"]["kat"], ". ".join(c) + "."))
        return sorted(son, key=lambda x: min(abs((x[1] or 0) - 1), abs((x[2] or 9) - 1)))

    def etkenler(self):
        """Kararı değiştirebilen etkenlerin kısa adları. Tutarlardan yalnız payı %10'un altında olanlar sayılır. Yalnız son seçim ölçüldüyse anlamlıdır."""
        kos, a = self.kosullar(), []
        if any(ad.startswith("Hizmet eşiği") and not ayni for ad, _, ayni in kos):
            a.append("hizmet eşiği")
        if self.U:
            a += [dict(ariza="arıza hızı", sure="rutin süreleri", stres_genis="ortak kesintinin kapsamı")[k["tur"]] for k in self.U["kosul"] if self.U["temel"] and k["secim"] != self.U["temel"]]
        if any(ad.startswith("Reel iskonto") and not ayni for ad, _, ayni in kos):
            a.append("iskonto")
        a[1:1] = [kucult(ad) for ad, alt, ust, _ in self.donumler() if alt and 1 - alt < .1 or ust and ust - 1 < .1]
        return a

    def riskler(self):
        """(risk, etki, ne yapılmalı). Etkiler kayıttan gelir, önlem metinleri kaynak türüne göre sabittir."""
        r, son = [], self.teyit if self.teyit and self.teyit["planlar"] else self.ek
        if self.kismi:
            r.append(("Hesap yarım kaldı", "Kesin seçim yok. " + " ".join(self.H["kalan"][:2]), "Aynı --onbellek klasörüyle yeni bir kayıt klasörüne yineleyin. Biten işler yeniden koşmaz."))
        elif not self.kazandi:
            r.append(("Kesin uygun plan yok", " ".join(self.acik), "Eşiği, bütçeyi veya yatırım kümesini değiştirip deneyi yeniden kurun."))
        if self.K["sinanmayan"]:
            x = next((v for v in self.K["rakipler"] if v["kod"] in self.K["sinanmayan"]), None)
            r.append(("Sınanmayan rakip plan", f"{len(self.K['sinanmayan'])} plan {'teyide sığmadı' if self.teyit else 'ek tekrarda sınanmadı'}." + ("" if not x else f" {self.ad(x['kod'])}, taban geleceklerinde {self.mtl(abs(x['fark']['ort']))} daha {'ucuz' if x['fark']['ort'] < 0 else 'pahalı'}, hizmeti {'yeterli' if x['durum'] == 'uygun' else 'kesin değil'}."),
                      "C kipini daha büyük --degerlendirme ve --teyit-payi ile yeniden başlatın." if self.H["kip"] == "C" else "Karardan önce C kipini ayrıca başlatın."))
        if self.curudu:
            secim, *rakip = self.teyit["planlar"]
            k, iyi = secim["kosullar"][secim["kritik"]], next((p for p in rakip if self.curuten(p)), None)
            etki = [f"Seçilen takvim {self.teyit['tekrar']} teyit geleceğinde koşulu sağlamadı. {self.kosul_ad(k)} için ortalama {ayri(k['ort'], k['sinir'])[0]} aksama, izin verilen {ayri(k['ort'], k['sinir'])[1]}."] * (secim["durum"] == "hizmet")
            etki += [f"{self.ad(iyi['kod'])}, {self.teyit['tekrar']} teyit geleceğinde {self.mtl(-iyi['fark']['ort'])} daha ucuz ve her koşulu sağlıyor."] if iyi else []
            r.append(("Teyit seçimi doğrulamadı", " ".join(etki), "Seçilen takvimi sipariş etmeyin. " + ("Daha iyi çıkan planı" if iyi else "Kümeyi veya eşiği gözden geçirip deneyi") + " yeni tohumla yeniden sınayın."))
        for p in son["planlar"]:
            if self.kazandi and p["durum"] == "belirsiz" and p["fark"] and p["fark"]["ort"] < 0:
                k = p["kosullar"][p["kritik"]]
                r.append(("Eşiğin tam sınırında daha ucuz seçenek", f"{self.ad(p['kod'])}, {son['tekrar']} {'teyit geleceğinde' if son is self.teyit else 'taze gelecekte'} {self.mtl(-p['fark']['ort'])} daha ucuz. {self.kosul_ad(k)} için ortalama {ayri(k['ort'], k['sinir'])[0]} aksama, izin verilen {ayri(k['ort'], k['sinir'])[1]}.",
                          "Eşik değişmezse seçilen takvimde kalın. " * (not self.curudu) + "Eşiğin gerçekten bu düzeyde gerekip gerekmediğini siparişten önce karara bağlayın."))
                break
        onlem = dict(ariza="Siparişten önce arıza hızını ölçün ve bu sayıyla modeli yeniden koşturun.", sure="Rutin sürelerini yerinde ölçün, uzun çıkan işlem için takvimi yeniden hesaplayın.",
                     stres_genis="Yeni kaynağın ortak kesintiden etkilenmemesini şartnameye koyun, örneğin ayrı besleme.")
        for k in (self.U or {}).get("hedef_kosul", []):  # Son seçimin o koşuldaki durumu. Bırakılan taban seçimi burada anlatılmaz.
            if not k["ayni"]:
                r.append((k["ad"], f"Seçilen takvim: {kucult(DURUM[k['ana_durum']])}. " + (f"Uygun olan: {self.ad(k['secim'])}." if k["secim"] else "Kesin uygun plan kalmıyor."), onlem[k["tur"]]))
        if self.U and self.U["denenmeyen"]:
            r.append(("Denenmeyen koşullar", buyut(liste(kucult(x) for x in self.U["denenmeyen"])) + ".", "Karardan önce C kipini ayrıca başlatın, bu koşullar orada benzetilir."))
        if self.kazandi:
            pay = sorted((t["butce_kati"], t) for t in (self.U or {}).get("tutar", []) if t["butce_tl"] is not None) if self.U and self.U["temel"] == self.K["en_iyi"] else []
            if pay:
                kat, t = min(pay, key=lambda x: x[0])
                r.append(("Bütçe payı dar", f"{t['ad']} %{sayi(100 * (kat - 1))} artarsa sipariş yılının bütçesine sığmıyor. En çok {self.mtl(t['butce_tl'])}.", "Siparişten önce bağlayıcı teklif alın ve bütçeye pay ekleyin."))
            for o, i, x, _, _ in self.siparis(self.aday):
                q = next((q for q in self.D["planlar"] if q["dagitim"] == self.aday["dagitim"] and q["siparis"] == [o + 1 if j == i else v for j, v in enumerate(self.aday["siparis"])]), None)
                if q and q["durum"] in ("hizmet", "belirsiz", "butce"):
                    r.append((f"{x['kisa']} siparişi gecikirse", f"Bir yıl gecikirse {self.kusur(q)}.", "Şartname, yer ve bütçe onayını sipariş yılından önce tamamlayın."))
                    break
        if self.D["kapatma"]:
            kod = self.aday["kod"]
            x = max(self.D["kapatma"]["kaynaklar"], key=lambda x: x["ek"][kod]["ort"])
            if x["ek"][kod]["ort"] > 0:
                r.append((f"{x['ad']} uzun süre kapanırsa", f"{self.D['kapatma']['gun']} gün kapanınca {self.D['kapatma']['yil']}. yılda {sayi(x['ek'][kod]['ort'], 0)} ek aksama.", "Bu kaynak için yedek ekip, dış hizmet veya geçici hat planı yapın."))
        r.append(("Modelin dışında kalanlar", "Parça stoku, eğitim, kur, enflasyon, vergi, finansman, manevra ve hat trafiği yok.", "Gerçek fizibilitede her birini ayrıca hesaplayın."))
        return r

    def kapilar(self):
        """Karar noktaları: ne zaman, ne yapılır, önce neye bakılır. Kesin seçim yoksa uygulama takvimi verilmez."""
        c = []
        if not self.kazandi:
            return [("Önce", "Kesin seçim", "Kesin seçim olmadan sipariş takvimi uygulanmaz.", "Hesabı aynı önbellekle tamamlayın" if self.kismi else "Eksik tutar ve kaynaklar" if self.K["durum"] == "eksik" else "Eşik, bütçe ve yatırım kümesi")]
        if self.curudu:
            return [("Önce", "Seçimi yenileyin", "Bağımsız teyit bu takvimi doğrulamadı, sipariş takvimi uygulanmaz.", "Teyitte daha iyi çıkan plan ve sağlanmayan koşul")]
        if self.aday["dagitim"]:
            d = [f"{x['ekip']} vardiyası {x['bas']}–{x['son']}" if x["tur"] == "vardiya" else f"{x['ekip']} {kucult(self.G['islemler'][x['islem']])} yetkisi alır" if x["tur"] == "yetki" else f"{x['lokomotif']} öne alınır"
                 for x in self.G["yeniden_dagitim"]["degisim"]]
            c.append(("Bugün", self.G["yeniden_dagitim"]["kisa"], buyut(", ".join(d)) + ".", "Yetki belgeleri ve vardiya onayı"))
        for o, _, x, g, _ in self.siparis(self.aday):
            bak = (["işlem süresi ve hat doluluğu"] if x["hatlar"] or x["ekipler"] else []) + (["arıza hızı, onarım süresi ve atölye beklemesi"] if x["atolye_yer"] else [])
            c.append((f"{o}. yıl başı", f"{x['kisa']} siparişi", f"{self.mtl(x['tutar'])}, {g}. yılda devreye girer. Kurulum {x['kurulum']['gun']} gün.", buyut(liste(bak)) + " ölçümü" if bak else "Kaynak kapsamı"))
        return c + [("Her yıl sonu", "Yeniden hesap", "Ölçülen arıza, süre ve aksama girdiye yazılır, takvim yeniden sınanır.", "Seçimin hâlâ aynı olup olmadığı")]

    def varsayimlar(self):
        G, tl = self.G, lambda x: "bilinmiyor" if x is None else sayi(x, 0) + " TL"
        ariza = [v for t in G["turler"] for v in t["ariza_10000_saat"]]
        c = [("Filo", f"{self.ilk} lokomotiften {self.son} lokomotife, beş yılda toplam %{G['filo']['artis_yuzde']} artış"), ("Yıllık görev", f"{sayi(self.D['yillar'][0]['gorev'], 0)} görevden {sayi(self.D['yillar'][4]['gorev'], 0)} göreve"),
             ("Hizmet eşiği", f"Her yıl {yuz_bp(self.bp)}, {self.sy}. yıldaki ortak kesintide {yuz_bp(self.sbp)}"), ("Arıza varsayımı", f"10.000 hizmet saatinde {min(ariza)}–{max(ariza)}, türe ve yıla göre"),
             ("Fiyat ve iskonto", f"{G['fiyat_yili']} fiyatı, yıllık reel {yuz_bp(G['iskonto_bp'])}"), ("Yıllık sipariş bütçesi", " / ".join(self.m(b) for b in G["butce"]) + " milyon TL"),
             ("Filo işletme gideri", tl(G["maliyet"]["isletme"]) + " / yıl"), ("Yeniden dağıtım", tl(G["yeniden_dagitim"]["yillik_gider"]) + " / yıl")]
        c += [(x["kisa"], f"{tl(x['tutar'])}, yıllık gider {tl(x['yillik_gider'])}, ömür {x['omur_yil']} yıl, {x['devre_yil']} yıl sonra devreye girer") for x in self.yat]
        return c + [("Aksayan görev", tl(G["maliyet"]["aksayan_gorev"])), ("Yolda kalan sefer", tl(G["maliyet"]["yolda_kalma"])), ("Onarım", tl(G["maliyet"]["onarim_saat"]) + " / saat"), ("Periyodik bakım", tl(G["maliyet"]["periyodik_bakim"]) + " / bakım")]

    def kimlik(self):
        s = self.H["sinir"]
        return [("Deney", self.D["deney"]), ("Girdi özeti", self.D["girdi_sha256"]), ("Paket ve model", f"{self.D['paket']}, {self.D['model']}"), ("Ana tohum", str(self.G["tohum"])),
                ("Kip ve bütçe", f"{self.H['kip']}: en çok {s['aday']} aday, {sayi(s['degerlendirme'], 0)} değerlendirme, {s['saniye']} sn, {s['isci']} işçi. Kullanılan {sayi(self.H['degerlendirme']['toplam'], 0)} değerlendirme."),
                *([("Dondurma özeti", self.teyit["dondurma"]["ozet"])] if self.teyit else []),
                ("Yeniden üretme", "python scripts/lab.py yatirim-dogrula KAYIT_KLASÖRÜ" + (" --mod C --kapsamli-onay" if self.H["kip"] == "C" else "") + ". Hazır örnek dışındaki girdide --dosya GİRDİ --yerel-izin eklenir."), ("Emniyet ve onay", self.D["emniyet"]["durum"])]

    def ingilizce(self):
        """Kısa İngilizce özet, cümle listesi."""
        s = lambda x, n=1: f"{x:,.{n}f}"
        m = lambda x: f"TRY {s(x / 1e6)} million"
        A, k = self.D["arama"], self.D["kapasite"][0]["son_uygun_yil"]
        c = ["Synthetic model study. It is not an investment, site or safety approval.",
             f"The fleet grows from {self.ilk} to {self.son} locomotives over five years. {A['benzetilen']} of {A['plan']} plans were simulated day by day on the same {A['tekrar']} futures"
             + ("." if self.tam else ", so this is a quick screening and not a full search."),
             (f"Without investment the {self.bp / 100:g}% on-time target holds in all five regular years." if k == 5 else f"Without investment the {self.bp / 100:g}% on-time target is met only until year {k}." if k else f"Without investment the {self.bp / 100:g}% on-time target is not met even in year 1.")]
        if self.kazandi:
            adim = (["crews are reallocated today"] if self.aday["dagitim"] else []) + [f"“{x['kisa']}” is ordered in year {o} and enters service in year {g}" for o, _, x, g, _ in self.siparis(self.aday)]
            c.append("Selected schedule: " + ("; ".join(adim) or "no change") + ".")
            if self.hic["npv"] is not None:
                f = self.aday["npv"] - self.hic["npv"]
                c.append(f"Five-year present cost is {m(self.aday['npv'])} including fleet operating cost, {m(abs(f))} {'below' if f < 0 else 'above'} the no-investment path. Both figures are averages over the {A['tekrar']} screening futures.")
        else:
            c.append("The run stopped at its time or memory limit, so no plan is selected. Every figure here is a partial preview." if self.kismi else "No plan can be selected on this input.")
        t = self.teyit
        c.append({"dogrulandi": "An independent frozen test on {} unseen futures confirmed the selection.", "belirsiz": "An independent frozen test on {} unseen futures was inconclusive, so the decision stays open.",
                  "dogrulanmadi": "An independent frozen test on {} unseen futures did not confirm the selection.", "kismi": "The independent test does not count, because the run is incomplete."}[t["sonuc"]].format(t["tekrar"]) if t else "No independent confirmation was run in this mode.")
        return c + ["Go / no-go for real spending: no-go until real costs, site measurements and a safety review are available."]

    # Grafikler
    def g_hizmet(self, en, boy, z):
        s = [(self.hic, "Hiçbir şey değişmez", TURUNCU), (self.dag, "Yalnız yeniden dağıtım", SOLUK)] + ([(self.aday, self.secili_ad, MAVI)] if self.aday not in (self.hic, self.dag) else [])
        return cizim.hizmet([(ad, renk, [self.dugum(p, y)["zamaninda"] for y in Y5], [self.zamaninda(p, y) for y in Y5]) for p, ad, renk in s], self.bp / 10_000, self.yil_ad, en, boy, z)

    def g_takvim(self, en, boy, z, sol=None):
        p, G = self.aday, self.G
        return cizim.takvim(list(zip(self.yil_ad, self.takvim_yili)), (G["yeniden_dagitim"]["kisa"], self.mtl(G["yeniden_dagitim"]["yillik_gider"]) + " her yıl") if p["dagitim"] else None,
                            [(x["kisa"], self.mtl(x["tutar"]), o, g, s) for o, _, x, g, s in self.siparis(p)], p["siparis_tutari"], G["butce"], en, boy, z, sol)


# --- HTML belgeleri --------------------------------------------------------

BICIM = """
:root{color-scheme:light}*{box-sizing:border-box}
html{background:#dfe4ea}body{margin:0;color:#16202b;font:10.6pt/1.5 'Segoe UI',system-ui,sans-serif;font-variant-numeric:tabular-nums}
main{background:#fff;max-width:210mm;margin:8mm auto;padding:15mm 16mm}
h1,h2,h3{font-family:Bahnschrift,'Segoe UI Semibold','Segoe UI',system-ui,sans-serif;font-weight:600;line-height:1.2;margin:0;text-wrap:balance;break-after:avoid}
h1{font-size:25pt;letter-spacing:-.01em}h2{font-size:15.5pt;margin:9mm 0 2.5mm}h3{font-size:11.5pt;margin:4mm 0 1mm}
p{margin:0 0 2.4mm;max-width:80ch}ul{margin:0 0 3mm;padding-left:5mm}li{margin-bottom:1mm}
svg{display:block;width:100%;height:auto}figure{margin:3mm 0 4mm;break-inside:avoid}figcaption{color:#4c5a68;font-size:9.4pt;margin-top:1.5mm}
table{border-collapse:collapse;width:100%;margin:2mm 0 4mm;font-size:9.6pt}thead{display:table-header-group}tr{break-inside:avoid}
th,td{border-bottom:1px solid #cfd7df;padding:1.5mm 3mm 1.5mm 0;text-align:left;vertical-align:top;font-weight:400}thead th{color:#4c5a68;font-size:9pt;vertical-align:bottom}
th.s,td.s{text-align:right;padding-right:0;padding-left:3mm}td.s{white-space:nowrap}tr.sec>:first-child{padding-left:2mm}tr.sec>:last-child{padding-right:2mm}tbody th{font-weight:600}tr.sec{background:#e6eff6}
.uyari{color:#b0122c;font-weight:600}.soluk{color:#4c5a68}.kucuk{font-size:9pt;color:#4c5a68}
.karar{border-left:2mm solid #0b6e60;padding:1mm 0 1mm 5mm;margin:4mm 0}.karar.acik{border-color:#a87400}.karar.yok{border-color:#b0122c}
.karar strong{display:block;font-size:13.5pt;line-height:1.35;font-weight:600}
.sayilar{display:grid;grid-template-columns:repeat(3,1fr);gap:0 7mm;margin:4mm 0}.sayilar div{border-top:1px solid #16202b;padding-top:1.5mm}
.sayilar b{display:block;font:600 19pt/1.15 Bahnschrift,'Segoe UI',sans-serif;letter-spacing:-.01em}.sayilar span{color:#4c5a68;font-size:9.4pt}
.s+td:not(.s),.s+th:not(.s){padding-left:5mm}.genis tbody th{min-width:52mm}.kisa{break-inside:avoid}.tek{break-inside:avoid}
.kapi{display:grid;grid-template-columns:1fr 1fr;gap:5mm;margin:4mm 0}.kapi div{border:1px solid #cfd7df;border-radius:1.5mm;padding:2.5mm 3.5mm}.kapi b{display:block;font-size:11.5pt}
.mono{font-family:Consolas,monospace;font-size:8.6pt;overflow-wrap:anywhere}.iki{display:grid;grid-template-columns:1fr 1fr;gap:0 8mm}
.kaydir{overflow-x:auto}nav ol{columns:2;padding-left:6mm}nav a{color:#12456b}
:focus-visible{outline:3px solid #12456b;outline-offset:2px}
@media(max-width:700px){main{margin:0;padding:6mm 5mm}.sayilar,.kapi,.iki{grid-template-columns:minmax(0,1fr)}.sayilar{gap:4mm}nav ol{columns:1}h1{font-size:20pt}figure{overflow-x:auto}figure svg{min-width:560px}.kaydir table{min-width:560px}}
@media screen and (max-width:700px){figure::before{content:"Grafik yana kayar";display:block;position:sticky;left:0;width:max-content;color:#4c5a68;font-size:8.6pt}}
@media print{html{background:none}main{margin:0;padding:0;max-width:none}*{print-color-adjust:exact;-webkit-print-color-adjust:exact}.kaydir,figure{overflow:visible}nav a{color:inherit;text-decoration:none}}
@page{size:A4;margin:15mm 15mm 16mm}
"""
OZET_BICIM = """
body{font-size:9pt;line-height:1.28}h1{font-size:18pt}h2{font-size:11.5pt;margin:1.9mm 0 .5mm}p{margin-bottom:.9mm;max-width:none}figure{margin:.8mm 0}.karar{margin:1.8mm 0}.karar strong{font-size:11.5pt}
.sayilar{margin:1.8mm 0}.sayilar b{font-size:16pt}.sayilar span{display:block;font-size:8.6pt}.kapi{margin:1.8mm 0}.kapi div{padding:1.5mm 3mm}li{margin-bottom:.3mm}ul{margin-bottom:1mm}.en{font-size:8.3pt}
@media screen and (min-width:701px){main{padding:10mm 13mm}}@page{margin:8mm 13mm 7mm}
"""


def h(*x):
    return "".join(escape(str(v)) for v in x)


def html(baslik, govde, ek=""):
    return ('<!doctype html>\n<html lang="tr">\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width,initial-scale=1">\n'
            "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'\">\n"
            f"<title>{h(baslik)}</title>\n<style>{BICIM}{ek}</style>\n<body><main>\n{govde}\n</main></body></html>\n").encode("utf-8")


def tablo(bas, satirlar, sayisal=(), secili=None, etiket="Tablo", sinif=""):
    """satirlar metin listesi. sayisal: sağa yaslanan sütunlar."""
    s = lambda j: ' class="s"' if j in sayisal else ""
    govde = "".join(f"<tr{' class=\"sec\"' if i == secili else ''}>" + "".join((f'<th scope="row"{s(j)}>{h(v)}</th>' if not j else f"<td{s(j)}>{h(v)}</td>") for j, v in enumerate(r)) + "</tr>" for i, r in enumerate(satirlar))
    ust = "<thead><tr>" + "".join(f'<th scope="col"{s(j)}>{h(v)}</th>' for j, v in enumerate(bas)) + "</tr></thead>" if bas else ""
    sinif = (sinif + " kisa" * (len(satirlar) <= 6)).strip()
    return f'<div class="kaydir {sinif}" tabindex="0" role="region" aria-label="{h(etiket)}"><table>{ust}<tbody>{govde}</tbody></table></div>'


def sekil(c, yazi=""):
    return f'<figure tabindex="0">{c.svg()}' + (f"<figcaption>{h(yazi)}</figcaption>" if yazi else "") + "</figure>"


def karar_kutusu(o):
    sinif = "" if o.kazandi and not o.acik else " acik" if o.kazandi else " yok"
    return f'<div class="karar{sinif}"><span class="soluk">{h(o.kutu_ad)}</span>' + "".join(f"<strong>{h(c)}</strong>" for c in o.adimlar()) + "</div>"


def anahtar_sayilar(o):
    f = None if None in (o.aday["npv"], o.hic["npv"]) else o.aday["npv"] - o.hic["npv"]
    k = min(range(5), key=lambda y: o.dugum(o.aday, y)["zamaninda"])
    n = o.D["arama"]["tekrar"]
    return [(o.mtl(o.aday["npv"]), f"beş yılın bugünkü maliyeti, işletme dahil, {n} taban geleceği"), (("−" if f < 0 else "+") + o.mtl(abs(f)) if f is not None else "bilinmiyor", f"yatırım yapmamaya göre fark, aynı {n} gelecek"),
            (o.zamaninda(o.aday, k), f"en düşük zamanında çıkış, {k + 1}. yıl, eşik {yuz_bp(o.bp)}")]


def sayilar(o):
    return '<div class="sayilar">' + "".join(f"<div><b>{h(a)}</b><span>{h(b)}</span></div>" for a, b in anahtar_sayilar(o)) + "</div>"


def kapi_kutusu(o):
    gercek, model, renk = o.kapi()
    return '<div class="kapi">' + "".join(f'<div><b style="color:#{r}">{h(a)}</b>{h(b)}</div>' for (a, b), r in ((gercek, KIRMIZI), (model, renk))) + "</div>"


def ozet_html(o):
    bas, cumle = o.yatirimsiz()
    b_bas, b_cumle = o.belirsizlik(4)  # Özette yalnız ilk cümleler var, seçimi çürüten rakip önce gelir.
    maliyet = o.maliyet()
    govde = [f'<p class="uyari">{h(UYARI)}</p><h1>{h(o.baslik())}</h1><p class="soluk">Yönetici özeti, deney {h(o.D["deney"][:16])}. {h(o.kapsam())}</p>', karar_kutusu(o), sayilar(o), kapi_kutusu(o),
             f"<h2>{h(bas)}</h2><p>{h(cumle, ' ', o.dar(), ' ', o.dagitim())}</p>", sekil(o.g_hizmet(720, 128, 12.5)),
             "<h2>Takvim ve bütçe</h2>" + sekil(o.g_takvim(720, 64 + 34 * max(1, len(o.siparis(o.aday)) + o.aday["dagitim"]), 12.5)),
             f'<div class="iki"><div><h2>{h(maliyet[0])}</h2><p>{h(maliyet[1])}</p></div><div><h2>{h(b_bas)}</h2><p>{h(" ".join(b_cumle[:3]))}</p></div></div>',
             "<h2>Karar vermeden önce</h2><ul>" + "".join(f"<li><b>{h(a)}.</b> {h(c)}</li>" for a, _, c in o.riskler()[:3]) + "</ul>",
             f'<h2 lang="en">English summary</h2><p lang="en" class="en">{h(" ".join(o.ingilizce()))}</p>']
    return html("Yönetici özeti · " + o.baslik(), "\n".join(govde), OZET_BICIM)


def rapor_html(o):
    bolum, cizelge = [], []

    def ekle(ad, *ic):
        no = len(bolum) + 1
        cizelge.append(f'<li><a href="#b{no}">{h(ad)}</a></li>')
        bolum.append(f'<section aria-labelledby="b{no}"><h2 id="b{no}">{no}. {h(ad)}</h2>{"".join(ic)}</section>')

    p = lambda *x: f"<p>{h(*x)}</p>"
    ekle("Sonuç", karar_kutusu(o), sayilar(o), kapi_kutusu(o), p(o.kapsam()), "" if not o.H["kismi"] else f'<p class="uyari">Kısmi sonuç, kesin seçim yok. {h(" ".join(o.H["kalan"]))} Aşağıdaki sayılar ve durumlar yalnız tamamlanan geleceklerin ön izidir.</p>')
    ekle("Soru ve karar kuralı", p(f"Filo beş yılda {o.ilk} lokomotiften {o.son} lokomotife çıkıyor. Soru, hangi yatırımın hangi yıl sipariş edilmesi gerektiğidir. Kiralama, dış hizmet ve başka yatırımlar kümede yoktur."),
         p("Her plan beş yılın her günü için benzetildi. Aynı gelecekte bütün planlar aynı görevleri ve aynı arıza çekilişlerini görür, bu yüzden aradaki fark plandan gelir. Kararın kuralı şudur:"),
         "<ul>" + "".join(f"<li>{h(x)}</li>" for x in (f"Her olağan yılda görevlerin en az {yuz_bp(o.bp)} kadarı zamanında çıkmalı.", f"{o.sy}. yılda {o.G['stres']['gun']} günlük ortak kesinti yaşanırsa en az {yuz_bp(o.sbp)} kadarı zamanında çıkmalı.",
                                                          "Bir yılın siparişleri o yılın bütçesini aşmamalı. Kullanılmayan bütçe devretmez.", "Bu koşulları sağlayan planlar arasında beş yılın bugünkü maliyeti en düşük olan seçilir.",
                                                          "Koşul, yıllık aksamanın %95 aralığı bütünüyle sınırın içindeyse sağlanmış sayılır.")) + "</ul>")
    bas, cumle = o.yatirimsiz()
    ekle("Yatırım yapılmazsa ne olur?", p(bas + ". " + cumle), p(o.dar()), sekil(o.g_hizmet(720, 270, 13), f"Zamanında çıkan görev payı. {o.D['arama']['tekrar']} ortak geleceğin ortalaması, kesik çizgi hizmet eşiği."), p(o.dagitim()),
         tablo(["", *o.yil_ad], [["Lokomotif", *(str(y["lokomotif"]) for y in o.D["yillar"])], ["Yıllık görev", *(sayi(y["gorev"], 0) for y in o.D["yillar"])],
                                 *([ad, *(sayi(o.dugum(q, y)["aksayan"]["ort"], 0) for y in Y5)] for ad, q in (("Aksayan, hiçbir şey değişmezse", o.hic), ("Aksayan, yalnız yeniden dağıtım", o.dag), (f"Aksayan, {kucult(o.secili_ad)}", o.aday)))],
               range(1, 6), etiket="Yıllara göre yük ve aksama"))
    ekle("Yatırım takvimi ve gerekçesi", sekil(o.g_takvim(720, 250, 13), "Beyaz çubuk sipariş ve kurulum yılını, dolu çubuk hizmet yıllarını gösterir. Alt satır o yılın siparişi ve bütçesidir."),
         "".join(f"<h3>{h(a)}</h3><p>{h(b)}</p>" for a, b in o.neden()) or p("Kesin seçim olmadığı için gerekçe yazılmaz. Çizim yalnız gösterilen planındır, öneri değildir."))
    maliyet = o.maliyet()
    kalem = o.farklar()
    d_bas, d_satir = o.dayanak_tablosu()
    ekle("Maliyet ve bugünkü değer", p(maliyet[0] + ". " + maliyet[1]),
         tablo(d_bas, d_satir, range(1, len(d_bas)), 0 if o.kazandi else None, "Aşamalara göre bugünkü maliyet", "genis") + p("Aşamalar ayrı gelecekler kullanır. Sütunlar birbirinden çıkarılmaz, plan farkı aynı sütunun içinde okunur.") if d_satir else "",
         sekil(cizim.fark(kalem, sum(v for _, v, _ in kalem), 720, 235, 13), "Yatırımsız yola göre bugünkü değer farkı, milyon TL. Eksi değer tasarruftur. Kalan yatırım değeri 5. yıl sonunda bir kez düşülür.") if kalem else "",
         sekil(cizim.yillik(o.aday["yillik"], o.yil_ad, 720, 280, 13), f"{o.secili_ad}: yıllık tutarlar, iskontosuz, milyon TL, {o.G['fiyat_yili']} fiyatı.") if o.aday["yillik"] else "",
         tablo(["Milyon TL, iskontosuz", *o.yil_ad], [[ad, *(o.m(y[k]) for y in o.aday["yillik"])] for k, ad, _ in cizim.KALEM] + [["Yıl toplamı", *(o.m(sum(y.values())) for y in o.aday["yillik"])]], range(1, 6), len(cizim.KALEM), "Yıllık nakit akışı") if o.aday["yillik"] else "")
    sec = o.secenekler()
    A = o.D["arama"]
    ekle("Alternatifler", p(f"Kümede {A['plan']} plan var. {A['butce_disi']} tanesi bütçeyi aşıyor" + (f", {A['denenmeyen']} tanesi bu kipte denenmedi. Denenmeyen planlar daha iyi olabilir." if A["denenmeyen"] else ".") + " Aşağıda taban yolları, seçim ve en yakın rakipler var." + o.tutar_notu()),
         tablo(["Seçenek", "Bugünkü maliyet, milyon TL", o.fark_ad, "5. yıl zamanında", f"Ortak kesinti, {o.sy}. yıl", "Sonuç"],
               [[o.ad(q), o.m(q["npv"]), "–" if q is o.aday or None in (q["npv"], o.aday["npv"]) else o.m(q["npv"] - o.aday["npv"], True), o.zamaninda(q, 4), o.zamaninda(q, o.sy - 1, True), o.sonuc_yaz(q)] for q in sec],
               range(1, 5), next((i for i, q in enumerate(sec) if q is o.aday and o.kazandi), None), "Seçeneklerin kıyası", "genis"))
    b_bas, b_cumle = o.belirsizlik()
    v = o.asamalar()
    ekle("Belirsizlik", f"<h3>{h(b_bas)}</h3>", "".join(p(c) for c in b_cumle),
         sekil(cizim.araliklar(v, 720, 66 * len(v) + 24 * sum(len(x[3]) for x in v) + 10, 13), "Her adayda sınıra en yakın koşul. Çubuk örneklem aralığı, nokta ortalamadır. Aşamalar ayrı gelecekler kullanır ve birbirine eklenmez.") if v else "",
         p("Aralıklar yalnız rastlantının payını gösterir, varsayımların doğruluğunu göstermez."))
    don, kos, asil = o.donumler(), o.kosullar(), o.kiyas == "secim"
    ekle("Kararı ne değiştirir?", p(o.degisim()[1]), tablo(["Koşul", "Sonuç"], [[a, b] for a, b, _ in kos], etiket="Koşullara göre karar" if asil else "Koşullara göre taban seçimi") if kos else "",
         (sekil(cizim.donum([x[:3] for x in don], 720, 34 * len(don) + 32, 13, ne="Kararın" if asil else "Taban seçiminin"), ("Mavi bölümde karar aynı kalır. Kırmızı çizgi kararın değiştiği tutardır." if asil else "Mavi bölümde taban seçimi aynı kalır. Kırmızı çizgi taban seçiminin değiştiği tutardır.") + " Her satırda yalnız o tutar değişir.") + tablo(["Tutar", "Karar ne zaman değişir?" if asil else "Taban seçimi ne zaman değişir?"], [[a, d] for a, _, _, d in don], etiket="Tutar dönüm noktaları")) if don else "")
    ekle("Riskler ve önlemler", tablo(["Risk", "Etki", "Ne yapılmalı?"], [list(x) for x in o.riskler()], etiket="Riskler"))
    ekle("Uygulama adımları", tablo(["Ne zaman", "Adım", "Kapsam", "Önce bakılacak"], [list(x) for x in o.kapilar()], etiket="Uygulama adımları"))
    ekle("Varsayımlar ve veri", p("Bütün lokomotifler, görevler, arızalar ve tutarlar kurgudur. Kaynak, kayıttaki tek girdi dosyasıdır."), tablo(None, [list(x) for x in o.varsayimlar()], etiket="Varsayımlar"),
         "<h3>Kararın kuralları</h3><ul>" + "".join(f"<li>{h(x)}</li>" for x in o.D["kurallar"]["karar"]) + "</ul><h3>Aramanın ve teyidin kuralları</h3><ul>" + "".join(f"<li>{h(x)}</li>" for x in o.D["kurallar"]["arama"]) + "</ul>")
    ekle("Kaynak ve deney kimliği", "<table><tbody>" + "".join(f'<tr><th scope="row">{h(a)}</th><td class="mono">{h(b)}</td></tr>' for a, b in o.kimlik()) + "</tbody></table>",
         p("Bu belge kayıttan otomatik üretildi, benzetim yapmadı. Kaydın yeniden üretilebilirliği ayrı doğrulama komutuyla sınanır. Aynı kayıt her zaman aynı belgeyi verir."))
    ekle("Gerçek karar için eksik olanlar", "<ul>" + "".join(f"<li>{h(x)}</li>" for x in [*o.D["emniyet"]["gereken"], *o.acik]) + "</ul>")
    bas = (f'<p class="uyari">{h(UYARI)}</p><h1>{h(o.baslik())}</h1><p class="soluk">Beş yıllık fizibilite raporu, {o.takvim_yili[0]}–{o.takvim_yili[4]}</p><nav aria-label="İçindekiler"><ol>{"".join(cizelge)}</ol></nav>')
    son = f'<section class="tek" aria-labelledby="en"><h2 id="en" lang="en">English summary</h2><p lang="en">{h(" ".join(o.ingilizce()))}</p></section>'
    return html("Fizibilite raporu · " + o.baslik(), bas + "\n" + "\n".join(bolum) + "\n" + son)


# --- Sunum -----------------------------------------------------------------

def sunum_pptx(o):
    S, par = [], sunum.paragraf

    def slayt(baslik):
        s = sunum.Slayt(baslik)
        S.append(s)
        return s

    govde = lambda metinler, boy=20, renk=INK, arali=10: [par([(m, boy, renk, False)], arali=arali if i else 0) for i, m in enumerate(metinler)]

    k = sunum.Slayt(o.baslik(), 1)
    k.kutu(0, 0, 24, 720, LACI)
    k.metin(60, 364, 1000, 90, govde([f"Beş yıllık fizibilite sunumu, {o.takvim_yili[0]}–{o.takvim_yili[4]}", o.kapsam()], 19, SOLUK), ad="Alt başlık")
    k.metin(60, 600, 1100, 50, govde([f"Deney {o.D['deney'][:16]} · Paket {o.D['paket']} · Kip {o.H['kip']}"], 15, SOLUK), ad="Kimlik")
    S.append(k)

    s = slayt(o.sonuc())
    satir = sum(1 + int(cizim.genislik(c, 24) / 700) for c in o.adimlar())
    s.kutu(60, 146, 8, 28 + 40 * satir, KIRMIZI if not o.kazandi or o.curudu else SARI if o.acik else YESIL)
    s.metin(84, 142, 700, 34 + 42 * satir, [par([(o.kutu_ad, 17, SOLUK, False)])] + [par([(c, 24, INK, True)], arali=8) for c in o.adimlar()], ad="Seçim")
    s.metin(84, 204 + 42 * satir, 700, 300 - 42 * satir, govde([o.yatirimsiz()[0] + ".", o.maliyet()[0] + ".", o.belirsizlik()[0] + "."], 18, SOLUK, 7), ad="Dayanak")
    for i, (a, b) in enumerate(anahtar_sayilar(o)):
        s.metin(800, 138 + 118 * i, 420, 112, [par([(a, 38, INK, True)]), par([(b, 16, SOLUK, False)], arali=2)], ad="Anahtar sayı")
    gercek, model, renk = o.kapi()
    for i, ((a, b), r) in enumerate(((gercek, KIRMIZI), (model, renk))):
        s.metin(60 + 590 * i, 520, 570, 124, [par([(a, 22, r, True)]), par([(b, 16, INK, False)], arali=4)], None, r, 16, "ctr", "Git veya gitme")

    bas, cumle = o.yatirimsiz()
    s = slayt(bas)
    s.cizim(o.g_hizmet(1160, 400, 18), 60, 136)
    s.metin(60, 556, 1160, 96, govde([cumle + " " + o.dar(), o.dagitim()], 19, arali=6))

    s = slayt("Sipariş yılları ve bütçe" if not o.siparis(o.aday) else f"{'Siparişler' if len(o.siparis(o.aday)) > 1 else 'Sipariş'} bütçeye sığıyor ve ihtiyaçtan bir adım önce veriliyor" if o.kazandi else "Ön izdeki planın takvimi, kesin seçim değildir" if o.on_iz else "En yakın planın takvimi")
    s.cizim(o.g_takvim(1160, 318, 18, 270), 60, 140)
    s.metin(60, 482, 1160, 170, [par([(a + " ", 18, INK, True), (b, 18, INK, False)], arali=8 if i else 0) for i, (a, b) in enumerate(o.neden())] or govde(["Kesin seçim olmadığı için gerekçe yazılmaz."]))

    maliyet, kalem = o.maliyet(), o.farklar()
    s = slayt(maliyet[0])
    if kalem:
        s.cizim(cizim.fark(kalem, sum(v for _, v, _ in kalem), 760, 420, 18), 60, 150)
        s.tablo(870, 160, [220, 130], [["Bugünkü değer, milyon TL", ""], ["Yatırımsız yol", o.m(o.hic["npv"])], ["Yalnız yeniden dağıtım", o.m(o.dag["npv"])], (lambda r: [(o.secili_ad, INK, True, "E6EFF6"), (r, INK, True, "E6EFF6")])(o.m(o.aday["npv"]))], 18, 44, "Bugünkü değerler")
        s.metin(870, 360, 350, 210, govde(["Soldaki çubuklar yatırımsız yola göre farktır. Eksi değer tasarruftur.", "Kalan yatırım değeri 5. yıl sonunda bir kez düşülür."], 17, SOLUK))
    s.metin(60, 578, 1160, 80, govde([maliyet[1]], 15, SOLUK))

    if o.aday["yillik"]:
        en_cok = max(Y5, key=lambda y: sum(o.aday["yillik"][y].values()))
        s = slayt(f"En yüksek yıllık tutar {en_cok + 1}. yılda: {o.mtl(sum(o.aday['yillik'][en_cok].values()))}")
        s.cizim(cizim.yillik(o.aday["yillik"], o.yil_ad, 1160, 440, 18), 60, 140)
        s.metin(60, 604, 1160, 50, govde([f"{o.secili_ad}. İskontosuz tutarlar, {o.G['fiyat_yili']} fiyatı, filo işletme gideri dahil. 5. yılda kalan yatırım değeri düşülür."], 17, SOLUK))

    sec = o.secenekler(7)
    s = slayt(f"Denenen {o.D['arama']['benzetilen']} plan içinde {sum(q['durum'] == 'uygun' for q in o.D['planlar'])} plan koşulları sağlıyor" if o.kazandi else "Hesap yarım kaldı, seçeneklerin durumu ön izdir" if o.kismi else "Eksik bilgi yüzünden seçenekler sıralanamıyor" if o.K["durum"] == "eksik"
               else "Sınanan seçeneklerin hiçbiri koşulları kesin sağlamıyor" if o.K["durum"] == "belirsiz" else "Yakın seçeneklerin hiçbiri bütün koşulları sağlamıyor")
    renkli = lambda q, m: (m, INK, q is o.aday and o.kazandi, "E6EFF6" if q is o.aday and o.kazandi else None)
    s.tablo(60, 140, [480, 140, 120, 120, 130, 170], [["Seçenek", "Bugünkü maliyet, milyon TL", o.fark_ad, "5. yıl zamanında", f"Ortak kesinti, {o.sy}. yıl", "<Sonuç"]] + [
        [renkli(q, x) for x in (o.ad(q), o.m(q["npv"]), "–" if q is o.aday or None in (q["npv"], o.aday["npv"]) else o.m(q["npv"] - o.aday["npv"], True), o.zamaninda(q, 4), o.zamaninda(q, o.sy - 1, True), "<" + (DURUM[q["durum"]] if q is not o.aday or not o.kazandi else "Seçilen"))] for q in sec], 16, 52, "Seçenekler")
    A = o.D["arama"]
    s.metin(60, 604, 1160, 50, govde([f"Kümede {A['plan']} plan var, {A['butce_disi']} tanesi bütçeyi aşıyor" + (f", {A['denenmeyen']} tanesi bu kipte denenmedi. Denenmeyen planlar daha iyi olabilir." if A["denenmeyen"] else ". Kümenin tamamı denendi.") + o.tutar_notu()], 16, SOLUK))

    b_bas, b_cumle = o.belirsizlik(4)
    s, v = slayt(b_bas), o.asamalar(4)
    if v:
        s.cizim(cizim.araliklar(v, 700, 500, 17), 60, 142)
        b_cumle = [*b_cumle, "Her aşama ayrı gelecekler kullanır, sayılar birbirine eklenmez."]
        satir_say = lambda c, boy: 1 + int(cizim.genislik(c, boy) / 395)  # Kutunun iç genişliği, sözcük bölünmesi için paylı.
        boy = next((b for b in (17, 16, 15, 14) if sum(satir_say(c, b) for c in b_cumle) * b * 1.24 + 10 * (len(b_cumle) - 1) <= 500), 13)
        s.metin(800, 142, 420, 510, govde(b_cumle, boy, arali=12 if boy == 17 else 10))
    else:
        s.metin(60, 150, 1100, 300, govde(b_cumle, 22))

    don, kos = o.donumler()[:6], o.kosullar()
    d_bas, d_not = o.degisim()
    s = slayt(d_bas)
    if don:
        s.metin(60, 136, 560, 30, govde(["Kararın aynı kaldığı tutar aralığı" if o.kiyas == "secim" else "Taban seçiminin aynı kaldığı tutar aralığı"], 18, SOLUK))
        s.cizim(cizim.donum([x[:3] for x in don], 560, min(430, 74 * len(don) + 44), 16, ne="Kararın" if o.kiyas == "secim" else "Taban seçiminin"), 60, 176)
    degisen = sorted(kos, key=lambda x: x[2])[:8]
    if degisen:
        s.tablo(660, 136, [220, 340], [["Koşul", "<Sonuç"]] + [[a, ("<" + b, SOLUK if ayni else INK, False, None)] for a, b, ayni in degisen], 15, 50, "Koşullar")

    d_not += " Denenmeyen koşullar: " + liste(kucult(x) for x in o.U["denenmeyen"]) + "." if o.U and o.U["denenmeyen"] else ""
    if kos:
        s.metin(60, 604, 1160, 56, govde([d_not], 14 if o.kiyas != "secim" else 15, SOLUK))
    else:
        s.metin(60, 150, 1100, 300, govde([d_not], 22))

    s = slayt("Siparişten önce kapatılması gereken riskler")
    s.tablo(60, 134, [240, 470, 450], [["Risk", "<Etki", "<Ne yapılmalı?"]] + [[(a, INK, True, None), "<" + b, "<" + c] for a, b, c in o.riskler()[:8]], 15, 56, "Riskler")

    s = slayt("Uygulama adımları ve her adımdan önce bakılacaklar")
    s.tablo(60, 150, [150, 260, 430, 320], [["Ne zaman", "<Adım", "<Kapsam", "<Önce bakılacak"]] + [[(a, INK, True, None), "<" + b, "<" + c, "<" + d] for a, b, c, d in o.kapilar()], 18, 74, "Adımlar")

    s = slayt("Varsayımlar, kapsam ve kaynak")
    v = o.varsayimlar()
    yari = (len(v) + 1) // 2
    for i, bolum in enumerate((v[:yari], v[yari:])):
        s.tablo(60 + 590 * i, 134, [170, 400], [["Varsayım", "<Değer"]] + [[(a, INK, True, None), "<" + b] for a, b in bolum], 14, 40, "Varsayımlar")
    s.metin(60, 548, 1160, 110, govde([f"Deney {o.D['deney']}", f"Girdi {o.D['girdi_sha256']}", o.kimlik()[4][1], "Kaynak, kayıttaki tek sentetik girdidir. Gerçek karar için: " + kucult(o.D["emniyet"]["gereken"][0]) + ", saha ölçümü ve emniyet değerlendirmesi."], 14, SOLUK, 3))

    s = slayt("English summary")
    s.metin(60, 150, 1100, 490, govde(o.ingilizce(), 21, arali=14))
    return sunum.yaz(S, o.baslik(), UYARI)


# --- Komut -----------------------------------------------------------------

def oku(yol):
    """yatirim.json veya onu içeren klasör. Kaydın kendi içinde tutarlı olduğu denetlenir, benzetim yinelenmez."""
    p = local_path(yol)
    p = local_path(p / "yatirim.json") if p.is_dir() else p
    gerekli(p.is_file() and p.suffix == ".json" and p.stat().st_size <= AZAMI_KAYIT, "Kayıt dosyası okunamadı.")
    D = json.loads(p.read_bytes())
    gerekli(type(D) is dict and D.get("sema") == "filo-yatirim-sonuc-3" and type(D.get("deney")) is str, "Bu kayıt bu sürümün yatırım kaydı değil. Kaydı bu sürümle yeniden üretin.")
    gerekli(digest({k: v for k, v in D.items() if k != "deney"}) == D["deney"], "Kaydın özeti içeriğiyle uyuşmuyor. Belge üretilmedi.")
    gerekli((D["veri"], D["saha_onayi"], D["yatirim_onayi"], D["emniyet"]["durum"]) == ("sentetik", False, False, "bekliyor"), "Kaydın etiketleri beklenen gibi değil.")
    k, yarim = D["karar"], D["hesap"]["yapilan"] != D["hesap"]["planlanan"]
    gerekli(D["hesap"]["kismi"] is yarim and (not yarim or k["en_iyi"] is None and k["durum"] in ("kismi", "eksik")), "Yarım kalan kayıtta kesin seçim olamaz.")
    return D


def belgeler(D):
    """Dosya adı -> bayt. Aynı kayıt her zaman aynı baytları verir."""
    o = Olgu(D)
    cikti = {"ozet.html": ozet_html(o), "fizibilite.html": rapor_html(o), "sunum.pptx": sunum_pptx(o)}
    for ad in ("ozet.html", "fizibilite.html"):
        gerekli(not re.search(r"<script|https?:|\bundefined\b|\bNone\b|\bnan\b", cikti[ad].decode("utf-8")), "Belge denetimi geçilemedi.")
    return cikti


def run(args):
    """KAYIT YENİ_KLASÖR. KAYIT, yatirim komutunun klasörü veya yatirim.json dosyasıdır."""
    from yatirim_report import klasor_yaz
    tani.asama("girdi")
    gerekli(len(args) == 2 and not any(x.startswith("--") for x in args), "Kayıt ve yeni klasör adı gerekli.")
    hedef = local_path(args[1])
    gerekli(hedef.parent.is_dir() and not hedef.exists(), "Çıktı klasörünü denetleyin.")
    tani.asama("kayit")
    D = oku(args[0])
    tani.asama("belge")
    cikti = belgeler(D)
    tani.asama("yazma")
    klasor_yaz(hedef, cikti)
    return dict(deney=D["deney"], veri="sentetik", saha_onayi=False, yatirim_onayi=False, mod=D["hesap"]["kip"], kismi=D["hesap"]["kismi"], karar=D["karar"]["durum"], secim=D["karar"]["en_iyi"], karar_acik=D["karar"]["acik"],
                benzetim_yapildi=False, dosyalar={ad: hashlib.sha256(b).hexdigest() for ad, b in cikti.items()})

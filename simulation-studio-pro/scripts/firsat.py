"""Genel fırsat keşfi: bilinmeyen tablolardan hangi deneyin denenebileceğini ölçümle bulur.

firsat --dosya A.csv [--dosya B.xlsx] --yerel-izin [--amac METİN] [seçenekler]   veya   firsat --ornek
Yalnız B kipi vardır. Dosyadaki metin komut, izin veya seçim sayılmaz. Çıktıda dosya adı, yol, hücre değeri ve kaynak adı yer almaz.
hazirla dosyayı bir kez okur ve onay penceresinin taslağını kurar, hesapla onaylanan yanıtla maskeli tablodan ham hesabı yapar.
cikis ham hesabı kapıdan geçirir. Ekran, kesif.json ve kesif.md yalnız onun yapısından yazılır.
"""
from bisect import bisect_left
from collections import Counter
from dataclasses import replace
import hashlib
from heapq import nlargest
from itertools import combinations
import json
from math import floor, fsum, log10
from pathlib import Path
import re
from statistics import median

from comparison import local_path
from firsat_aile import AILE, HEDEF, KOSUL, Baglam, bos_neden, eksik_mi, kapi_yaz, rol, tara, tarih_araligi
import kapi
import onay
from profil import DAKIKA, SAYISAL, Profil, anahtar, ayni_icerik, cikar, kapali, maskeli, ozet, tr, uc, yuzde, yuzdelik
from reader import check, folded
from tablo import bosalt, oku, sade
import tani

ROOT = Path(__file__).resolve().parents[1]
ORNEK = ("examples/firsat-servis.csv", "examples/firsat-stok.csv")
ROLLER = onay.ROLLER
VARSAYIM = dict(kapasite=(1, 1_000_000), sure=(-90, 300), yedek=(0, 500), gecikme=(-60, 60), talep=(-90, 300), plan=(1, 3650))
ZAMAN_ROLU = frozenset(("gelis", "basla", "bitis", "siparis", "teslim", "soz", "ariza", "donus"))
# Rolün gerektirdiği sütun türü. Belirsiz sütun da kabul edilir, önce onun sorusu yanıtlanır.
ROL_TURU = {**dict.fromkeys(ZAMAN_ROLU, ("zaman", "gun", "saat")), "sure": ("sure", "sayi"), "kaynak": ("kategori", "kimlik"), **dict.fromkeys(("miktar", "stok", "giren", "cikan", "duzey"), ("sayi",))}
KARARLAR = dict(haric="yalnız şüpheli hücreler hariç tutuldu", gercek="şüpheli hücrelerin gerçek miktar olduğu doğrulandı", kullanma="bütün sütun gizlendi")
YAZIM = dict(tarih=("--tarih", ("gun-ay", "ay-gun")), ondalik=("--ondalik", ("virgul", "nokta")), sure=("--sure-birimi", ("sn", "dk", "sa", "gun")))  # Belirsiz sütunun sorusundaki seçenek ve pencerede sunulan yanıtlar.
SECIM_TURU = dict(tarih=("zaman", "gun", "belirsiz", "karisik"), ondalik=("sayi", "sure", "kimlik", "kategori", "belirsiz", "karisik"), sure=("sure", "sayi", "belirsiz"))
# Amaç sözü ve gösterdiği aileler. Kapasite sorusunu bekleme, aynı anda açık iş ve yük deneyleri yanıtlayabilir.
AMAC = tuple((re.compile(p), a) for p, a in (
    (r"kapasite|\bkac (?:kisi|eleman|personel|ekip|masa|makine|hat|operator|gise|arac)\w* (?:gerek|lazim|yeter)", ("akis", "eszaman", "talep")),
    (r"bekle(?!nen|nti|nme)|kuyru[kg]|yigil|\bsira(?!sinda|li\b|yla)|queue|\bwait", ("akis",)), (r"\bsto[kg]|tedarik|envanter|ikmal|tuken", ("stok",)),
    (r"teslim|gecik|termin|\blead\b|siparis|tedarik suresi", ("teslim",)), (r"ariza|yede[kg]|durus|bakim(?!dan|indan)|onarim|kapali", ("ariza",)),
    (r"talep|satis|yogun|\bpik\b|zirve|dalga|birik|\byuk(?:u|un|ler\w*)?\b", ("talep",)), (r"doluluk|es zaman|ayni anda|vardiya|makine|kaynak", ("eszaman",))))
KAYNAK = r"\b(?:ekip|kaynak|kaynag|personel|eleman|isci|kapasite|makine|tezgah|gise|masa|yede[kg]|arac|operator|cihaz)\w*"
_OLUMSUZ = r"(?:m[ae]d[ae]n(?! once)|m[ae](?:sin|yin|yiniz|yalim|yelim)|(?:y?[ae])?m(?:ayiz|eyiz|am|em|az|ez|[iu]yoruz|[iu]yorum)|m[ae]k (?:yok|istemi\w+|olmasin|mumkun degil)|m[ae]$)(?!\w)"
KAYNAK_YASAK = re.compile(rf"{KAYNAK}(?: \w+){{0,2}} (?:eklen?|art+[iu]?r?(?:il)?|al(?:in)?|ol){_OLUMSUZ}|{KAYNAK} (?:art|ekle|ilave)\w* yapm[ae]d[ae]n|yatirim\w* (?:yap|ol)m[ae]d[ae]n|yatirimsiz|\bmevcut (?:\w+ )?{KAYNAK[2:]}(?<=l[ae])(?<!personele)\b|\bmevcut {KAYNAK[2:]} ile\b")
STOK_YASAK = re.compile(rf"\bsto[kg]\w*(?: \w+){{0,2}} (?:art+[iu]?r?(?:il)?|yukselt|buyut|cogalt){_OLUMSUZ}|\b(?:ek|fazla|ilave|yeni) stok\w* (?:tut|al|ol|yap){_OLUMSUZ}")
ILGISIZ = re.compile(r"ilgilendirm|onemli degil|onemsiz|konu\w* degil|gerek yok(?! m)|gerekm(?:ez|iyor)(?! m)|\b(?:bakma|karistirma|karisma|girme|atla)(?:yin|yiniz)?$")
HARIC = re.compile(r"^(.*?)\b(?:disinda\w*|haric|yerine|degil)\b")
OKUMA_YASAK = re.compile(r"\b(?:dosya|veri|tablo|belge|excel|csv)\w*(?: \w+){0,2} (?:okuma|acma)(?:yin|yiniz)?$|\bokuma(?:yin|yiniz)\b|\b(?:dosya|veri|tablo|belge|excel|csv)\w* (?:oku|ac)(?:madan|nmasin|ilmasin)\b|^(?:sakin |lutfen |hic )?okuma$")
SINIR = ("Geçmiş kaydın küçük bir yeniden oynatmasıdır. Tahmin, optimum, neden kanıtı veya uygulama onayı değildir.")


def cumlecikler(amac):
    """Amacı küçük cümleciklere böler: [(sade metin, başındaki "X ve Y" listesinin söz sayısı)]. Yasak ve dışlama yalnız kendi cümleciğini etkiler."""
    cikti = []
    for c in re.split(r"[.,](?!\d)|[;:!?\n]|\b(?:ama|fakat|ancak|but)\b", folded(amac or "")):
        liste = 0
        for x in map(sade, re.split(r"\b(?:ve|and)\b", c)):
            if cikti and liste and x:  # "stok ve teslim dışında": tek sözlü başlangıç sonrakiyle birlikte okunur.
                cikti[-1] = (cikti[-1][0] + " " + x, liste)
                liste = 0
            elif x:
                liste = int(" " not in x)
                cikti.append((x, liste))
    return cikti


def amac_oku(amac):
    """Kullanıcının amacı: istenen konular (söz başına bir küme), dışlanan aileler, kaynak ve stok artırma yasağı. Yalnız öncelik ve deneme kapsamını etkiler, izin vermez."""
    konu = lambda s: [frozenset(a) for p, a in AMAC if p.search(s)]
    istenen, disi, kaynak, stok = [], set(), False, False
    for s, liste in cumlecikler(amac):
        # Yasak sözü konu sayılmadan önce çıkarılır: "kapasite artırmadan beklemeyi azalt" bir kapasite sorusu değildir.
        for desen in (STOK_YASAK, KAYNAK_YASAK):
            if desen.search(s):
                stok, kaynak = stok or desen is STOK_YASAK, kaynak or desen is KAYNAK_YASAK
                s = desen.sub(" ", s)
        if m := HARIC.search(s):
            sozler = m[1].split()
            # "Bekleme süresi dışında" iki sözle okunur. "Bekleme normal değil" ise dışlama değil yakınmadır.
            iki = liste or not konu(" ".join(sozler[-1:])) and (not m[0].endswith("degil") or sozler[-1:] and sozler[-1] in ("suresi", "konusu", "kismi", "tarafi", "sorunu"))
            hedef = " ".join(sozler[-2 if iki else -1:])
            # "Kapasite dışında ne yapılabilir" kapasite artırma istemiyor demektir.
            kaynak |= bool(re.search(KAYNAK, hedef))
            if konu(hedef):
                disi |= {a for k in konu(hedef) if len(k) == 1 for a in k} - ({"eszaman"} if re.search(KAYNAK, hedef) else set())
                s = " ".join(sozler[:len(sozler) - len(hedef.split())]) + " " + s[m.end():]
        if ILGISIZ.search(s):
            disi |= {a for k in konu(s) for a in k}
        else:
            istenen += konu(s)
    return [k - disi for k in dict.fromkeys(istenen) if k - disi], disi, kaynak, stok


def birlestir(cok, tek, kc, kt):
    """Her satırı en çok bir kayda bağlar, satır sayısı değişmez. Eşi bulunmayan satırlar kayip alanında sayılır. Yalnız kullanıcı --bagla ile seçince sonuca girer."""
    dizin = {v: i for i, v in enumerate(kt.deger) if v is not None}
    esler, adlar = [dizin.get(v) for v in kc.deger], {k.ad for k in cok.kolonlar}
    kolonlar, bos, artan = list(cok.kolonlar), esler.count(None), tek.n - len(set(esler) - {None})
    for k in tek.kolonlar:
        if k is kt:
            continue
        v = [None if i is None else k.deger[i] for i in esler]
        kolonlar.append(replace(k, ad=f"{k.ad} (bağlanan)" if k.ad in adlar else k.ad, deger=v, tek=(k.tur, max(k.tek[1], v, key=lambda x: x.count(None) / len(x))), dolu=sum(x is not None for x in v), farkli=len(set(v) - {None}), not_=list(k.not_), soru=None))
    kayip = [f"Bağlantıda {cok.n} satırın {bos} tanesinin karşılığı yok, bağlanan sütunları boş."] * bool(bos) + [f"Bağlanan tablonun {tek.n} satırından {artan} tanesi hiçbir satırla eşleşmedi, hesap dışında."] * bool(artan)
    return Profil(f"{cok.ad}+{tek.ad}", cok.dosya, cok.sayfa, cok.n, sorted(kolonlar, key=lambda k: (sade(k.ad), k.ad)), anahtar=hashlib.sha256((cok.anahtar + tek.anahtar).encode()).hexdigest(), genis=cok.genis or tek.genis, dilim=cok.dilim, kayip=kayip)


def bag_olc(a, b, ka, kb):
    """İki sütunun anahtar olarak doluluğu, tekilliği, kapsaması ve birleşince satırın çoğalması."""
    ca, cb = Counter(v for v in ka.deger if v is not None), Counter(v for v in kb.deger if v is not None)
    ortak = ca.keys() & cb.keys()
    if len(ca) < 3 or len(cb) < 3:
        return None
    na, nb = Counter(map(anahtar, ca.elements())), Counter(map(anahtar, cb.elements()))
    gevsek = sum(na[v] for v in na.keys() & nb.keys())
    if max(gevsek / na.total(), sum(nb[v] for v in na.keys() & nb.keys()) / nb.total()) < .5:
        return None
    return dict(dolu=(ca.total() / a.n, cb.total() / b.n), tekil=(len(ca) / ca.total(), len(cb) / cb.total()), kapsama=(sum(ca[v] for v in ortak) / ca.total(), sum(cb[v] for v in ortak) / cb.total()),
                gevsek=gevsek / na.total(), satir=sum(ca[v] * cb[v] for v in ortak), farkli=min(len(ca), len(cb)))


def genel_ad(k):
    return sade(re.sub(r"[(\[].*?[)\]]", "", k.ad))


def baglar(profiller):
    """Tablolar arası aday anahtarlar. Güvenli olan bile kendiliğinden birleştirilmez."""
    cikti = []
    uygun = lambda p: [k for k in p.kolonlar if k.tur in ("kimlik", "kategori", "metin") and k.farkli >= 3]
    for i, a in enumerate(profiller):
        for b in profiller[i + 1:]:
            adaylar = []
            for ka in uygun(a):
                for kb in uygun(b):
                    if o := bag_olc(a, b, ka, kb):
                        adaylar.append((a, b, ka, kb, o))
            for a_, b_, ka, kb, o in sorted(adaylar, key=lambda x: (-(genel_ad(x[2]) == genel_ad(x[3])), -max(x[4]["kapsama"]), x[2].ad, x[3].ad))[:2]:
                cikti.append(bag_yaz(a_, b_, ka, kb, o))
    return cikti


def bag_yaz(a, b, ka, kb, o):
    risk, not_ = [], []
    tekler = [t >= 1 for t in o["tekil"]]
    # Çok taraf: anahtarı yinelenen tablo. İkisi de tekilse karşılığı daha az bulunan taraf satırlarını korur, böylece eksik kalan satır görünür.
    ters = tekler[0] and (not tekler[1] or o["kapsama"][1] < o["kapsama"][0])
    cok, tek, kc, kt = (b, a, kb, ka) if ters else (a, b, ka, kb)
    (kapsama, karsi), dolu = o["kapsama"][::-1] if ters else o["kapsama"], min(o["dolu"])
    eksik = lambda p, pay, k: f"{p.ad} satırlarının {yuzde(1 - pay)} kadarının ({round((1 - pay) * k.dolu)}/{k.dolu}) karşılığı yok"
    if not any(tekler):
        risk.append(("cogalma", f"iki tabloda da anahtar yineleniyor, birleşim {o['satir']} satıra çıkar (tablolar {a.n} ve {b.n} satır)"))
    if o["gevsek"] >= .95 > max(o["kapsama"]):
        risk.append(("yazim", "anahtarların yazımı farklı (büyük harf, ayırıcı veya baştaki sıfır), düzeltmeden eşleşmez"))
    else:
        if kapsama < .95:
            risk.append(("karsiliksiz", eksik(cok, kapsama, kc)))
        if karsi < 1:
            # Bire bir bağda veya zamanı olan bir tabloda eşi bulunmayan satır bir olaydır, sessizce düşemez. Özellik listesinde kullanılmayan satır olağandır.
            (risk if karsi < .95 and (all(tekler) or tek.al("zaman", "gun")) else not_).append(("karsiliksiz", eksik(tek, karsi, kt)))
    if dolu < .95:
        risk.append(("doluluk", f"anahtar sütununun doluluğu {yuzde(dolu)}"))
    sayisal = all(re.fullmatch(r"\d{1,6}", str(v)) for k in (ka, kb) for v in k.deger if v is not None)
    ayni_ad = genel_ad(ka) == genel_ad(kb)
    if sayisal and (not ayni_ad or genel_ad(ka) in ("no", "id", "sira", "sira no", "numara", "kayit no", "row")) and min(int(v) for v in kc.deger if v is not None) <= 10:
        risk.append(("sira_no", "iki sütun da küçük sıra numarası olabilir, eşleşme rastlantı sayılmalı"))
    if o["farkli"] < 5 and not ayni_ad:
        risk.append(("az_deger", "ortak değer sayısı 5'ten az, eşleşme rastlantı olabilir"))
    za, zb = tarih_araligi(a), tarih_araligi(b)
    if za and zb and (za["son"] < zb["ilk"] or zb["son"] < za["ilk"]):
        risk.append(("donem", "iki tablonun dönemleri çakışmıyor"))
    saatli = [any(k.cozunurluk != "gün" for k in p.al("zaman")) for p in (a, b)]
    if all(saatli) and a.dilim != b.dilim:
        risk.append(("dilim", "iki tablonun saat dilimi farklı veya yalnız birinde yazılı, anlar kıyaslanamaz"))
    birim = [("birim", f"“{genel_ad(x)}” bir tabloda {x.birim}, diğerinde {y.birim}") for x in a.kolonlar for y in b.kolonlar if x.birim and y.birim and x.birim != y.birim and genel_ad(x) == genel_ad(y)]
    guvenli = not risk
    return dict(uclar=(cok, tek, kc, kt), durum="guvenli" if guvenli else "guvenilmez", anahtar=f"{cok.ad} · “{kc.ad}” → {tek.ad} · “{kt.ad}”", tur="bire bir" if all(tekler) else "çoktan bire" if any(tekler) else "çoktan çoğa",
                olcu=f"karşılığı bulunan {cok.ad} satırı {yuzde(kapsama)}, anahtar doluluğu {yuzde(dolu)}, birleşim " + (f"{cok.n} satır" if any(tekler) else f"{o['satir']} satır"), riskler=[m for _, m in risk + not_ + birim], risk_kod=[k for k, _ in risk + not_ + birim])


def kazanim(bag, kayitlar, b):
    """Güvenli bağ kurulursa tek tek tablolarda olmayan hangi deney açılır. Sayı verilmez, seçim kullanıcınındır."""
    cok, tek, *_ = bag["uclar"]
    acik = lambda r: r["durum"] in ("denendi", "kosullu")
    var = {r["aile"] for r in kayitlar if r["tablo"] in (cok.ad, tek.ad) and acik(r)}
    return sorted({r["aile"] for r in tara(birlestir(*bag["uclar"]), Baglam({}, b.kaynak_yasak, b.stok_yasak)) if acik(r) and r["aile"] not in var}, key=AILE.get)


def sec(kayitlar, amac, disi=frozenset()):
    """Öncelik kuralı: amaç, sonra kanıt düzeyi. Yalnız denenmiş ve bütün koşulları geçmiş kayıtlar yarışır.

    Etki yüzdeleri her ailede başka bir şeyi ölçer (bekleme süresi, geciken kayıt, stoksuz gün). Aileler arasında kıyaslanmaz, eşitse durum "esit" olur.
    """
    uyar = lambda r: r["aile"] in amac
    for r in kayitlar:
        if r["aile"] in disi:
            r["dislandi"] = "Amacınızda bu konuyu dışladınız, öncelik verilmedi."
    # Kıyaslanmayan kayıtlar arasında sıra etkiye değil sabit aile sırasına bağlıdır.
    sira = lambda r: ("dislandi" in r, not uyar(r), -r["duzey"], list(AILE).index(r["aile"]), -r["n"], r["iz"])
    denenen, kosullu = (sorted((r for r in kayitlar if r["durum"] == d), key=sira) for d in ("denendi", "kosullu"))
    aday = [r for r in denenen if "dislandi" not in r]
    ust = [r for r in aday if (uyar(r), r["duzey"]) == (uyar(aday[0]), aday[0]["duzey"])]
    durum, neden = "secildi", ""
    if not denenen and not kosullu:
        return "yok", [], "Hiçbir tabloda deneyi destekleyen ölçü bulunmadı. Öneri uydurulmadı."
    if any(map(uyar, kosullu)) and not any(map(uyar, aday)):
        durum, neden = "kosullu", "Amacınıza uyan hesap var ama mevcut kapasite gibi bir varsayıma dayanıyor veya bir koşul tutmuyor. Başka konudaki deney öne alınmadı."
        denenen, kosullu = [], [r for r in kosullu if uyar(r)] + denenen + [r for r in kosullu if not uyar(r)]
    elif not aday:
        durum, neden = "kosullu", ("Koşulları geçen deney yalnız amacınızda dışladığınız konuda. Öncelik verilmedi." if denenen else "Denenebilir hesap var ama mevcut kapasite gibi bir varsayıma dayanıyor veya bir koşul tutmuyor." + (" Birden çok olduğu için sıralanmadı." if len(kosullu) > 1 else ""))
    elif len(ust) == 1:
        ikinci = aday[1] if len(aday) > 1 else None
        neden = ("Bütün koşulları geçen tek deney bu. İkinci güçlü fırsat uydurulmadı." if len(denenen) == 1 else "Dışladığınız konu bir yana, bütün koşulları geçen tek deney bu.") if not ikinci else "Birinci deney öne alındı, çünkü " + ("amacınıza uyuyor." if uyar(ust[0]) != uyar(ikinci) else f"kanıt düzeyi daha yüksek ({ust[0]['duzey']} ve {ikinci['duzey']}). Etki yüzdeleri kıyaslanmadı.")
    elif len({r["aile"] for r in ust}) > 1:
        durum, neden = "esit", f"{len(ust)} deney aynı kanıt düzeyinde ve farklı şeyleri ölçüyor. Yüzdeler birbiriyle kıyaslanmaz, sıra verilmedi. Sizin için önemli olanı seçin."
    else:
        # Aynı konu, başka tablo: aynı ilk deneme hem kendi payında hem toplamda açıkça daha çok azaltıyorsa kıyaslanabilir.
        en = max(ust, key=lambda r: (r["etki"], r["iz"]))
        ustun = lambda r: r["deney"]["ilk"] == en["deney"]["ilk"] and "kazanc" in r and r["kazanc"][1] == en["kazanc"][1] and en["etki"] - r["etki"] >= .10 and en["kazanc"][0] > r["kazanc"][0]
        if "kazanc" in en and all(ustun(r) for r in ust if r is not en):
            denenen.sort(key=lambda r: r is not en)
            digeri = max(r["etki"] for r in ust if r is not en)
            neden = f"Aynı konu birden çok tabloda açıldı. Birinci deney aynı denemeyle hem daha büyük payı ({yuzde(en['etki'])} ve {yuzde(digeri)}) hem daha büyük toplamı azaltıyor. Bu, para veya önem karşılaştırması değildir."
        else:
            durum, neden = "esit", f"{len(ust)} tabloda aynı konu aynı kanıt düzeyinde. Fark hem pay hem toplam olarak açık olmadığı için sıra verilmedi. Hangi tablonun önemli olduğunu seçin."
    if amac and durum in ("secildi", "esit") and not any(map(uyar, aday)):
        neden = "Amacınızdaki konuda deney açılamadı, bu verinin açtığı deneyler gösteriliyor. " + neden
    sirali = [*denenen, *kosullu]
    for no, r in enumerate(sirali, 1):
        r["no"] = no
    return durum, sirali, neden


def goster(r):
    """Kaydın ham hesaba giren hâli. İç alanlar (iz, n, sor, sütun yerleri ve seçim ölçüleri) ayrılır, çıkış kapısı onları ham kayıttan okur."""
    c = {k: v for k, v in r.items() if k not in ("iz", "sor", "n", "dene", "aile", "tablo", "kazanc", "olcut", "hedef", "etki_kapisi", "sutunlar", "olcu_sutunlari", "ilk", "ikinci") and v not in ([], None)}
    c["kosullar"] = [("✓ " if k["gecti"] else "✗ ") + kapi_yaz(k) for k in r["kosullar"]]
    if "olcumler" in r:
        c["olcumler"] = [f"{o['ad']}: {yuzde(o['deger']) if o['birim'] == 'pay' else tr(o['deger'], 2) if isinstance(o['deger'], (int, float)) else o['deger']}"
                         + (f" {o['birim']}" if o["birim"] and o["birim"] != "pay" else "") + (f" (payda: {tr(o['payda']) if isinstance(o['payda'], (int, float)) else o['payda']})" if o["payda"] is not None else "") for o in r["olcumler"]]
    if "deney" in r:
        c["deney"] = {k: v for k, v in dict(r["deney"], satirlar=[f"{x['ad']}{' [stres]' if x['tur'] == 'stres' else ''}: {x['metin']}" for x in r["deney"]["satirlar"]]).items() if v is not None}
        c["duzey"] = {3: "3 · taban veriden ve başlıkla doğrulandı", 2: "2 · taban veriden, bazı roller ölçümden çıkarıldı", 1: "1 · bilinmeyen bir varsayıma dayanıyor"}[r["duzey"]]
        c["etki"] = f"{yuzde(r['etki'])} ({r['olcut']})"
        c["sonraki"] = f"--varsayim ile kendi değerinizi ekleyin: {r['dene']}" if r.get("dene") else None
    return c


def kisa(r):
    """Tek satırlık kayıt."""
    ek = f" Eksik: {', '.join(r['eksik'])}." if r.get("eksik") else ""
    ilk = f" İlk deney: {r['deney']['ilk']}: {next(x['metin'] for x in r['deney']['satirlar'] if x['ad'] == r['deney']['ilk'])}." if "deney" in r else ""
    kalan = [kapi_yaz(k) for k in r["kosullar"] if not k["gecti"]] if r["durum"] != "denendi" else []
    return (f"{r['no']}. " if "no" in r else "") + f"{r['tablo']} · {r['baslik']}: {r['neden']}" + (f" Tutmayan koşul: {'; '.join(kalan)}." if kalan else "") + ilk + ek


def iz_kaydi(r):
    """Karşılaştırma için sayısal iz. Metin taşımaz."""
    return dict(aile=r["aile"], tablo=r["iz"], durum=r["durum"], etki=round(r.get("etki", 0), 4), kosullar={k["kod"]: [k["deger"], k["gecti"]] for k in r["kosullar"]})


def onceki_oku(ad):
    yol = local_path(ad)
    yol = yol / "kesif.json" if yol.is_dir() else yol
    check(yol.is_file() and yol.stat().st_size <= 4 * 1024 * 1024, "ÖNCEKİ · Önceki keşfin kesif.json kaydı bulunamadı.")
    try:
        k = json.loads(yol.read_bytes())
        izler, sira = k["izler"], k["sira"]
        iz = lambda x: isinstance(x, str) and re.fullmatch(r"[0-9a-f]{8}", x)
        gecerli = (k["sema"] == "firsat-2" and k["oncelik_durumu"] in ONCELIK and isinstance(izler, list) and isinstance(sira, list) and (bool(sira) or k["oncelik_durumu"] != "secildi") and all(len(x) == 2 and x[0] in AILE and iz(x[1]) for x in sira)
                   and all(x["aile"] in AILE and x["durum"] in DURUM_ADI and iz(x["tablo"]) and type(x.get("etki", 0)) is int and all(c in KOSUL and type(v) is bool for c, v in x["kosullar"].items()) for x in izler))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError):
        gecerli = False
    check(gecerli, "ÖNCEKİ · Önceki kayıt bu sürümle okunamaz.")
    return k


ONCELIK = dict(secildi=None, esit="eşit seçenekler, öncelik yok", kosullu="yalnız koşullu hesap, öncelik yok", yok="öncelik yok")
DURUM_ADI = dict(denendi="denendi", kosullu="koşullu", hazirlik="hazırlık gerekiyor", cekimser="desteklenmiyor")


def fark(once, yapi):
    """Önceki keşfe göre öncelik, durum ve koşul değişimi. İkisi de kapıdan geçmiş yapıdır, ölçü değeri taşımaz."""
    if once.get("icerik_ozeti") == yapi["icerik_ozeti"]:
        return ["Değişen yok, içerik özeti aynı."]
    ilk = lambda k: ONCELIK[k["oncelik_durumu"]] or AILE[k["sira"][0][0]]
    a, z = ilk(once), ilk(yapi)
    cikti = [f"Öncelik değişti: {a} → {z}." if a != z else f"Öncelik aynı kaldı: {z}." if yapi["oncelik_durumu"] != "secildi" or once["sira"][0] == yapi["sira"][0] else f"Öncelik aynı konuda kaldı ({z}), ama sütunları farklı bir tabloya geçti."]

    def topla(izler):
        """(tablo, aile) -> kayıt. Koşulu ölçülmüş kayıt öne geçer. Aynı yapıdaki iki tablonun kaydı ayırt edilemez, None olur."""
        s = {}
        for x in izler:
            s.setdefault((x["tablo"], x["aile"]), []).append(x)
        for k, v in s.items():
            olculen = [x for x in v if x["kosullar"]] or v
            s[k] = olculen[0] if len(olculen) == 1 else None
        return s
    eski, yeni = topla(once["izler"]), topla(yapi["izler"])
    ayrilmayan = False
    for a in sorted(eski.keys() | yeni.keys()):
        e, y = eski.get(a), yeni.get(a)
        if a in eski and e is None or a in yeni and y is None:
            ayrilmayan = True
        elif not e or not y:
            cikti.append(f"{AILE[a[1]]}: {'yeni açıldı, ' + DURUM_ADI[y['durum']] if y else 'artık görünmüyor (sütunların türü veya zaman sırası değişti)'}.")
        else:
            parca = [f"{KOSUL[k][0]}: {'artık geçiyor' if v else 'artık geçmiyor'}" for k, v in y["kosullar"].items() if e["kosullar"].get(k, v) != v]
            if parca or e["durum"] != y["durum"]:
                cikti.append(f"{AILE[a[1]]}: " + (f"{DURUM_ADI[e['durum']]} → {DURUM_ADI[y['durum']]}" if e["durum"] != y["durum"] else DURUM_ADI[y["durum"]]) + ". " + "; ".join(parca) + ("." if parca else ""))
    if ayrilmayan:
        cikti.append("Aynı sütun düzeninde birden çok tablo var. Hangisinin değiştiği ayırt edilemediği için kıyaslanmadı.")
    return [x.strip() for x in cikti]


SECIMLER = {"--tarih": ("tarih", dict.fromkeys(("gun-ay", "ay-gun")), "--tarih yalnız gun-ay veya ay-gun olabilir. Tek sütun için T1:3=gun-ay yazın."), "--ondalik": ("ondalik", dict.fromkeys(("virgul", "nokta")), "--ondalik yalnız virgul veya nokta olabilir. Tek sütun için T1:3=virgul yazın."),
            "--sure-birimi": ("sure", dict.fromkeys((*DAKIKA, "gun")), "--sure-birimi yalnız sn, dk, sa veya gün olabilir. Tek sütun için T1:3=dk yazın.")}


def ayikla(args):
    """Seçenekleri tam adıyla okur. Kısaltma, yineleme ve bilinmeyen seçenek reddedilir."""
    if any(x.startswith("--onay") or x.partition("=")[0] == "--karar" for x in args):
        raise onay.OnayHatasi("SSP-ONAY-SECENEK")
    tekil = {"--amac": None, "--cikti": None, "--onceki": None, "--bagla": None, "--sec": None}
    s, dosya, bayrak, rol, var, secim, i = dict(tekil), [], set(), {}, {}, dict(tarih={}, ondalik={}, sure={}), 0
    while i < len(args):
        ad = args[i]
        check(ad not in ("--mod", "--kapsamli-onay"), "Fırsat keşfi yalnız B kipinde çalışır. C yalnız kullanıcı açıkça isterse, onu destekleyen komutlarda seçilir.")
        if ad in ("--yerel-izin", "--ornek", "--yalniz-yerel"):
            check(ad not in bayrak, "Seçenek yinelenmiş.")
            bayrak.add(ad)
            i += 1
            continue
        check(ad in tekil or ad in SECIMLER or ad in ("--dosya", "--rol", "--varsayim"), "Bilinmeyen seçenek. Tam seçenek adını yazın.")
        check(i + 1 < len(args) and not args[i + 1].startswith("--"), "Seçeneğin değeri eksik.")
        deger = args[i + 1]
        i += 2
        if ad == "--dosya":
            dosya.append(deger)
        elif ad == "--rol":
            m = re.fullmatch(r"(T\d{1,2}):(\d{1,2})=([a-z]+)", deger)
            check(m and m[3] in ROLLER and (m[1], int(m[2])) not in rol, "--rol için T1:3=basla gibi tablo, sütun sırası ve rol yazın.")
            rol[m[1], int(m[2])] = m[3]
        elif ad in SECIMLER:  # Bütün belirsiz sütunlara veya T1:3 gibi tek sütuna verilir.
            kod, izinli, ileti = SECIMLER[ad]
            m = re.fullmatch(r"(?:(T\d{1,2}):(\d{1,2})=)?([\w-]+)", deger)
            check(m and m[3] in izinli, ileti)
            yer = (m[1], int(m[2])) if m[1] else None
            check(yer not in secim[kod], "Seçenek yinelenmiş.")
            secim[kod][yer] = "gün" if m[3] == "gun" else m[3]
        elif ad == "--varsayim":
            m = re.fullmatch(r"([a-z]+)=([+-]?\d{1,7})", deger)
            check(m and m[1] in VARSAYIM and m[1] not in var, "--varsayim için kapasite=3, sure=-15, yedek=1, gecikme=2, talep=10 veya plan=5 gibi tam sayı yazın.")
            var[m[1]] = int(m[2])
            check(VARSAYIM[m[1]][0] <= var[m[1]] <= VARSAYIM[m[1]][1], "Varsayım değeri sınır dışında.")
        else:
            check(s[ad] is None, "Seçenek yinelenmiş.")
            s[ad] = deger
    for ad in ("--bagla", "--sec"):
        check(s[ad] is None or re.fullmatch(r"[1-9]\d?", s[ad]), "Sıra numarası gerekli.")
        s[ad] = s[ad] and int(s[ad])
    return s, dosya, bayrak, dict(secim, rol=rol), var


def secimi_dene(secim, tablolar, profiller=()):
    """Seçeneğin veya pencerede seçilen rolün gösterdiği tablo ve sütun var mı, sütunun türüne uyuyor mu. Uymayan seçim sessizce yok sayılmaz."""
    rol = secim["rol"]
    yerler = {t.ad: set(t.yerler) for t in tablolar}
    for t, yer in rol:
        check(t in yerler, "--rol olmayan bir tabloyu gösteriyor.")
        check(yer in yerler[t], "--rol olmayan bir sütunu gösteriyor. Sütun sırası dosyadaki sıradır.")
    check(len({(t, r) for (t, _), r in rol.items()}) == len(rol), "Aynı rol bir tabloda iki sütuna verilemez.")
    hedefli = [(ad, yer) for ad in SECIM_TURU for yer in secim[ad] if yer]
    for _, (t, yer) in hedefli:
        check(yer in yerler.get(t, ()), "Seçenek olmayan bir tabloyu veya sütunu gösteriyor. Sütun sırası dosyadaki sıradır.")
    if not profiller:
        return
    kolon = {(p.ad, k.yer): k for p in profiller for k in p.kolonlar}
    for yer, r in rol.items():
        check(not kolon[yer].kisisel, "Kişisel olabilecek bir sütuna rol verilemez. İçeriği hesaba girmez.")
        check(kolon[yer].tur in (*ROL_TURU[r], "belirsiz"), "Rol sütunun türüne uymuyor. Zaman rolü tarih veya saat, miktar rolü sayı, kaynak rolü yinelenen ad ister.")
    for ad, yer in hedefli:
        check(kolon[yer].tur in SECIM_TURU[ad] or ad != "tarih" and bool(kolon[yer].bekleyen), "Seçenek sütunun türüne uymuyor.")


def tablo_secimi(t, secim, karar=None):
    """Seçimin bu tabloya düşen bölümü. Pencerede kararı verilmeyen şüpheli hücre hariç tutulur, ikinci soru sorulmaz."""
    s = {a: {yer: v for yer, v in secim[a].items() if yer is None or yer[0] == t.ad} for a in ("rol", *SECIM_TURU)}
    return dict(s, karar={(t.ad, yer): "haric" for yer in t.yerler} | {yer: v for yer, v in (karar or {}).items() if yer[0] == t.ad})


def onerilen(k, belirsiz):
    """Sütunun başlıktan okunan rolü, yalnız pencerede gösterilir."""
    if belirsiz == "tarih" or k.tur in ROL_TURU["gelis"]:
        return "siparis" if "siparis" in k.ipucu and rol(k) == "gelis" else rol(k)
    return next((r for r in ("sure", "stok", "giren", "cikan", "miktar", "duzey", "kaynak") if r in k.ipucu and k.tur in ROL_TURU[r]), None)


def taslak_tablosu(t, dosya_adi, ilk, profiller, secim):
    """Bir tablonun penceredeki hâli. ilk: maskeden önceki profil. profiller: şüpheli hücreler hariçken ve gerçekken okunan profiller."""
    kolon, okunan = {k.yer: k for k in ilk.kolonlar}, [{k.yer: k for k in p.kolonlar} for p in profiller if p]
    sutunlar = []
    for ad, yer, hucreler in sorted(zip(t.basliklar, t.yerler, zip(*t.satirlar)), key=lambda x: x[1]):
        k = kolon[yer]
        son = [x[yer] for x in okunan if yer in x and not kapali(x[yer])] or [k]
        oneri = {a: secim[a].get((t.ad, yer), secim[a].get(None)) for a in SECIM_TURU}
        belirsiz = None if k.kisisel else next((a for x in son for a, (secenek, _) in YAZIM.items() if x.soru and secenek in x.soru[2]), None)
        if not belirsiz and (t.ad, yer) in secim["sure"] and son[0].tur == "sayi" and not son[0].birim:
            belirsiz = "sure"  # Birimi bu sütun için verdiniz, başlığı süre demese de sorulur.
        s = dict(yer=k.adres, baslik=ad, rol=secim["rol"].get((t.ad, yer)) or onerilen(son[0], belirsiz), tur=k.olasi if k.bekleyen else k.tur, birim=son[0].birim, dolu=sum(h is not None for h in hucreler),
                 kisisel=k.kisisel, supheli=len(k.bekleyen), secenekler=(["haric", "gercek", "kullanma"] if k.acilir else ["haric", "kullanma"]) if k.bekleyen else [],
                 belirsiz=belirsiz, belirsiz_secenekler=list(YAZIM[belirsiz][1]) if belirsiz else [], goster=not k.kisisel and k.ad == ad and kapi.gorunur(ad, "baslik"))
        if belirsiz and oneri[belirsiz]:
            s["belirsiz_oneri"] = "gun" if oneri[belirsiz] == "gün" else oneri[belirsiz]
        sutunlar.append(s)
    # Sayfa adı okunmuyor, sırası yazılır.
    return dict(ad=t.ad, dosya=t.dosya, dosya_adi=dosya_adi, sayfa=t.sayfa, sayfa_adi=f"{t.sayfa}. sayfa" if dosya_adi.lower().endswith(".xlsx") else "", satir=len(t.satirlar), sutunlar=sutunlar)


def tekrarsiz(kayitlar, okunmayan, tablo=lambda x: x):
    """Aynı içerikli tabloların yalnız ilkini bırakır, öbürünü okunmayanlara yazar."""
    cikti = []
    for x in kayitlar:
        t = tablo(x)
        if es := next(((tablo(y).ad, neden) for y in cikti if (neden := ayni_icerik(tablo(y), t))), None):
            okunmayan.append(dict(dosya=t.dosya, sayfa=t.sayfa, neden=f"{es[0]} ile {es[1]}, bir kez sayıldı"))
        else:
            cikti.append(x)
    return cikti


def hazirla(args):
    """Seçenekleri ve dosyaları bir kez okur, hesap yapmaz. taslak doluysa hesap için onay gerekir. Yerleşik örnekte ve okunabilir tablo yoksa None'dır."""
    s, dosya, bayrak, secim, var = ayikla(args)
    amac = (s["--amac"] or "").strip() or None
    check(amac is None or len(amac) <= 500, "Amaç en çok 500 karakter olabilir.")
    if "--ornek" in bayrak:
        check(not dosya and "--yerel-izin" not in bayrak, "Örnek kendi dosyalarıyla çalışır, --dosya verilmez.")
        dosya = [str(ROOT / x) for x in ORNEK]
    else:
        check(dosya, "En az bir --dosya gerekli. Denemek için firsat --ornek yazın.")
        check("--yerel-izin" in bayrak, "İZİN · Dosyayı yerelde okumak için --yerel-izin gerekli.")
        check(not any(OKUMA_YASAK.search(x) for x, _ in cumlecikler(amac)), "Dosya izni ile amaç çelişiyor.")
    hedef = None
    if s["--cikti"]:
        hedef = local_path(s["--cikti"])
        check(not hedef.exists() and hedef.absolute().parent.is_dir(), "Yeni bir çıktı klasörü adı verin.")
    once = onceki_oku(s["--onceki"]) if s["--onceki"] else None
    from studio import yerel_klasor, yerlesik
    izler = []
    # Her tablo okunduğu sırayla ad alır, aynı içerikli tablo da. Böylece bir tablo sonradan elenince öbürlerinin adı değişmez.
    tablolar, okunmayan = oku(dosya, lambda *_: None, izler)
    tablolar = tekrarsiz(tablolar, okunmayan)
    ornek = "--ornek" in bayrak and all(map(yerlesik, ORNEK, izler))
    tani.asama("profil")
    secimi_dene(secim, tablolar)
    onerili = secim if ornek else dict(secim, tarih={}, ondalik={}, sure={})  # Yazım seçimi ancak pencerede onaylanınca uygulanır.
    hazir, kayitlar = {}, []
    for t in tablolar:
        haric = tablo_secimi(t, onerili)
        hazir[t.ad] = haric, maskeli(t, haric)
        _, p, _, ilk = hazir[t.ad][1]
        gercek = None
        if acik := {k.yer: "gercek" for k in ilk.kolonlar if k.bekleyen and k.acilir}:  # Sütunun türü yalnız kendi hücrelerine bağlıdır, öbür sütunlar yeniden çözülmez.
            sira = [t.yerler.index(yer) for yer in acik]
            dar = replace(t, basliklar=[t.basliklar[i] for i in sira], yerler=list(acik), satirlar=[tuple(r[i] for i in sira) for r in t.satirlar])
            gercek = cikar(dar, tablo_secimi(t, onerili, {(t.ad, yer): k for yer, k in acik.items()}))
        kayitlar.append(taslak_tablosu(t, Path(dosya[t.dosya - 1]).name, ilk, [p, gercek], secim))
    secimi_dene(secim, tablolar, [x[3] for _, x in hazir.values()])
    yerel = "--yalniz-yerel" in bayrak
    taslak = None if ornek or not tablolar else dict(komut="firsat", izler=izler, yerel_sabit=yerel, yerel_klasor=str(hedef or yerel_klasor()), goster_ek=[], tablolar=kayitlar)
    return dict(komut="firsat", izler=izler, yerlesik=ornek, taslak=taslak, yerel=yerel, cikti=hedef, amac=amac, var=var, bagla=s["--bagla"], sec=s["--sec"], once=once,
                secim=onerili, tablolar=tablolar, okunmayan=okunmayan, hazir=hazir)


def yanit_secimi(h, yanit):
    """Onaylanan yanıtın hesap seçimi ve sütun kararları. "oneri" komut satırındaki rolü, yoksa programın kendi rolünü korur, sütunu kullanıcı seçimi saymaz."""
    secim, karar = dict(h["secim"], rol={}), {}
    for t in h["tablolar"]:
        for no in t.yerler:
            yer, ad = (t.ad, no), f"{t.ad}:{no}"
            r = yanit["roller"].get(ad, "kullanma")
            if r == "kullanma" or yanit["supheli"].get(ad) == "kullanma":
                karar[yer] = "kullanma"
                continue
            if ad in yanit["supheli"]:
                karar[yer] = yanit["supheli"][ad]
            if r != "oneri":
                secim["rol"][yer] = r
            elif yer in h["secim"]["rol"]:
                secim["rol"][yer] = h["secim"]["rol"][yer]
    for a in SECIM_TURU:
        secim[a] = {(ad.split(":")[0], int(ad.split(":")[1])): "gün" if v == "gun" else v for ad, v in yanit[a].items()}
    return secim, karar


def sutun_ozeti(k, dolu, satir, haric):
    """Bir sütunun yuvarlanmamış özeti. Yinelenen satır düşmeden ve başka sütunla birleşmeden önceki değerlerden gelir, öbür sütunlara bağlı değildir."""
    c = dict(yer=k.adres, tur=k.tek[0], birim=k.birim, satir=satir, dolu=dolu - k.bozuk, bozuk=k.bozuk, toplam=None, ortalama=None, ortanca=None, p90=None, en_buyuk=None, haric=haric, kapali=False)
    if kapali(k):
        return dict(c, satir=None, dolu=None, bozuk=None, haric=None, kapali=True)
    v = [x for x in k.tek[1] if x is not None]
    if c["tur"] in SAYISAL and v:
        c.update(ortalama=fsum(v) / len(v), ortanca=median(v), p90=yuzdelik(v, 90), en_buyuk=max(v))
        if not eksik_mi(k):  # Eksik sütunda ortalama da toplamı verir. Onu çıkıştan kapi.ozet kaldırır, burası ham kayıttır.
            c.update(toplam=fsum(v))
    return c


class Ham(dict):
    """Kapıdan önceki tam kayıt. yapisal: çıkış kapısının kullandığı iç alanlar, kayda ve dosyaya girmez."""
    yapisal = None


def hesapla(h, o=None):
    """Ham hesap: firsat-1 tam kaydı, kisa, ozetler ve maske. Kullanıcı dosyasında o, bu dosyalar için bu süreçte verilmiş onaydır. Hazırlığı değiştirmez."""
    secim, karar = h["secim"], {}
    if h["taslak"] is not None:
        secim, karar = yanit_secimi(h, onay.dogrula(o, h["izler"]))
    tani.asama("profil")
    okunmayan, kayitlar, maske = list(h["okunmayan"]), [], {}
    for t in h["tablolar"]:
        s = tablo_secimi(t, secim, karar)
        eski, haric = h["hazir"][t.ad]
        # Kapatılan sütunun şüpheli hücreleri de boşalır. Öbür sütunların özeti "haric" yanıtındakiyle aynı satırlardan çıkar.
        bos = {(no + t.bas, yer) for (ad, yer), k in karar.items() if ad == t.ad and k == "kullanma" for no in haric[2].get(f"{ad}:{yer}", ())}
        kalan = bosalt(t, bos) if bos else t
        yeni, p, m, ilk = haric if s == eski else (kalan, None, {}, haric[3]) if isinstance(kalan, str) else maskeli(kalan, s)
        maske |= m
        kayitlar.append(dict(tablo=yeni, profil=p, ilk=ilk, maske=m, asil=t))
    secimi_dene(secim, h["tablolar"], [x["ilk"] for x in kayitlar])
    okunmayan += [dict(dosya=x["asil"].dosya, sayfa=x["asil"].sayfa, neden=x["tablo"]) for x in kayitlar if x["profil"] is None]
    kayitlar = [x for x in kayitlar if x["profil"]]
    if any(x["tablo"] is not x["asil"] for x in kayitlar):  # Şüpheli hücreler boşalınca iki tablo aynı çıkabilir.
        kayitlar = tekrarsiz(kayitlar, okunmayan, lambda x: x["tablo"])
    okunmayan.sort(key=lambda x: (x["dosya"], x["sayfa"]))
    ham = kesfet(h, kayitlar, okunmayan, maske)
    ham.yapisal["secim"] = secim
    return ham


def kesfet(h, kayitlar, okunmayan, maske):
    """Bütün hesap. kayitlar: hesaba giren tabloların maskeli hâli ve ilk profili."""
    from turkce import intent
    amac = h["amac"]
    niyet = sade(amac or "")
    istek = intent(amac) if amac else {}
    konular, disi, kaynak_yasak, stok_yasak = amac_oku(amac)
    ailesi = {a for k in konular for a in k}
    dolu = lambda t: dict(zip(t.yerler, (sum(v is not None for v in s) for s in zip(*t.satirlar))))
    hucre = lambda k, t: len(k.bekleyen) if k.karar == "gercek" else dolu(t)[k.yer] if k.karar == "kullanma" else len(maske.get(k.adres, ()))
    kararli = [(k, hucre(k, x["asil"])) for x in kayitlar for k in x["ilk"].kolonlar if k.karar]
    b = Baglam(h["var"], bool(istek.get("yeni_kaynak_yasak")) or kaynak_yasak, stok_yasak, karar={k.adres: (k.karar, n) for k, n in kararli if k.karar != "kullanma"})
    tani.asama("deney")
    profiller = [x["profil"] for x in kayitlar]
    # Hesap sırası dosya sırasına değil okunan içeriğe bağlıdır. İki tablo yalnız gizlenen değerlerde ayrılıyorsa verildikleri sırada kalır.
    sirali = sorted(profiller, key=lambda p: p.anahtar)
    baglantilar = baglar(sirali)
    for no, g in enumerate(baglantilar, 1):
        g["no"] = no
    if h["bagla"]:
        check(h["bagla"] <= len(baglantilar), "BAĞ · Bu numarada bağlantı yok.")
        g = baglantilar[h["bagla"] - 1]
        check(g["durum"] == "guvenli", "BAĞ · Bu bağlantı güvenli değil, tablolar birleştirilmedi. Riskleri giderip yeniden verin.")
        g["durum"] = "kullanildi"
        incelenen = [birlestir(*g["uclar"])] + [p for p in sirali if all(p is not u for u in g["uclar"][:2])]
    else:
        incelenen = sirali
    bulunanlar = []
    for p in incelenen:
        bulunan = tara(p, b)
        if not bulunan:
            neden, eksik = bos_neden(p)
            bulunan = [dict(aile="iliski", baslik="Zaman ve ölçü", tablo=p.ad, durum="hazirlik", soru="Bu tablodan hangi deney çıkar?", neden=neden, kaynak=[p.ad], kosullar=[], eksik=eksik, sutunlar=[], olcu_sutunlari=[])]
        # Kimlik, tablonun değerinden değil başlıklarından gelir. Değer değişince aynı tablo karşılaştırılabilir.
        iz = hashlib.sha256("|".join(sorted(sade(k.ad) for k in p.kolonlar)).encode()).hexdigest()[:8]
        bulunanlar += [dict(r, iz=iz) for r in bulunan]
    check(not b.var.keys() - b.kullanilan, "Bu varsayım bulunan deneylerin hiçbirinde kullanılmıyor.")
    durum, siralanan, neden = sec(bulunanlar, ailesi, disi)
    for g in baglantilar:
        if g["durum"] == "guvenli":
            g["acar"] = kazanim(g, bulunanlar, b)
            g["kazanim"] = [AILE[a] for a in g["acar"]]
    sorular = sorted([(o, m, n) for p in sirali for k in p.kolonlar if k.soru for o, m, n in [k.soru]] + [r["sor"] for r in siralanan if r.get("sor")] + [r["sor"] for r in bulunanlar if r.get("sor") and r not in siralanan], key=lambda x: x[0])
    hedef = esit_sorusu(siralanan, ailesi, bool(amac)) if durum == "esit" else None
    if hedef:
        sorular.insert(0, hedef)
    # Güvenli bağ yeni bir deney açıyorsa sıradaki seçim odur, ama birleştirmeye yalnız kullanıcı karar verir.
    acan = next((g for g in baglantilar if g.get("kazanim")), None)
    if acan:
        sorular.insert(dict(secildi=len(sorular), esit=1).get(durum, 0), (0, f"{acan['anahtar']} bağlansın mı? Bağlanırsa şu deney açılır: {', '.join(acan['kazanim'])}.", f"--bagla {acan['no']}"))
        if durum == "yok":
            neden = f"Tablolar tek tek deney açmıyor. {acan['no']} numaralı güvenli bağlantıyı seçerseniz açılan deney: {', '.join(acan['kazanim'])}."
    diger = lambda d: [r for r in bulunanlar if r["durum"] == d]
    veri = []
    for x in kayitlar:  # Okunan verinin tanıtımı: hariç hücre notlarını ilk profil taşır.
        p = x["ilk"]
        t = tarih_araligi(p)
        veri.append(dict(tablo=p.ad, dosya=p.dosya, sayfa=p.sayfa, satir=p.n, zaman=f"{t['ilk']} – {t['son']}, {t['gun']} günün {t['kayitli_gun']} tanesinde kayıt, en ince çözünürlük {t['cozunurluk']}" if t else "zaman sütunu yok", sutunlar=[ozet(k) for k in p.kolonlar], sorunlar=p.sorunlar))
    cekirdek = dict(oncelik_durumu=durum, oncelik_nedeni=neden, deneyler=[goster(r) for r in siralanan], hazirlik=[goster(r) for r in diger("hazirlik")], cekimser=[goster(r) for r in diger("cekimser")],
                    baglantilar=[{k: v for k, v in g.items() if k not in ("uclar", "risk_kod", "acar")} for g in baglantilar], soru=dict(soru=sorular[0][1], yanit=sorular[0][2], kalan=len({s[1] for s in sorular}) - 1) if sorular else None)
    # İçerik özeti dosya sırasına bağlı T numarasını içerik anahtarıyla değiştirir.
    kod = {p.ad: p.anahtar[:12] for p in profiller}
    # Yanıt yolu sütunun dosyadaki yerini söyler, içerik değildir.
    durumlar = sorted(f"{k.adres.split(':')[0]} “{k.ad}” {k.karar}" for k, _ in kararli)
    metin = json.dumps(dict(cekirdek, soru=sorular and sorular[0][1], **({"onay": durumlar} if durumlar else {})), ensure_ascii=False, sort_keys=True)
    # Tırnak içi sütun adıdır, T1 adlı bir sütun tablo numarası sanılmaz. Başlıksız sütunun sırası da dosya düzenine bağlıdır.
    metin = "".join(re.sub(r"\d+\. sütun", "başlıksız sütun", x) if x[:1] == "“" else re.sub(r"\b\d+\. sütun\b", "başlıksız sütun", re.sub(r"\bT\d+\b", lambda m: kod.get(m[0], m[0]), x)) for x in re.split(r"(“[^”]*”)", metin))
    uyum = amac_uyumu(konular, durum, siralanan, bulunanlar)
    if disi:
        uyum = (uyum + " " if uyum else "") + f"Dışladığınız konu: {', '.join(AILE[a] for a in AILE if a in disi)}. Öncelik almaz."
    if re.search(r"neden|sebep|tahmin|optimum|en iyi|kesin", niyet) and not re.search(r"hangi simulasyon", niyet):
        uyum = (uyum + " " if uyum else "") + "Neden kanıtı, kesin tahmin veya optimum verilmez."
    if b.kaynak_yasak:
        uyum = (uyum + " " if uyum else "") + "Kaynak ekleme yasağı uygulandı, kapasite veya yedek artıran denemeler çıkarıldı."
    if b.stok_yasak:
        uyum = (uyum + " " if uyum else "") + "Stok artırma yasağı uygulandı, ortalama stoku artıran denemeler çıkarıldı."
    tam = Ham(sema="firsat-1", mod="B", amac_uyumu=uyum, onay_bekleyen=[], kararlariniz=[dict(yer=k.adres, baslik=k.ad, karar=KARARLAR[k.karar], hucre=f"{n} hücre") for k, n in kararli], veri=veri, okunmayan=okunmayan, **cekirdek,
              sinir=SINIR, yeniden_oynatma=b.sayac, icerik_ozeti=hashlib.sha256(metin.encode()).hexdigest(),
              izler=[iz_kaydi(r) for r in bulunanlar], sira=[[r["aile"], r["iz"]] for r in siralanan if r["durum"] == "denendi" and durum == "secildi"])
    if h["sec"]:
        secilen = next((x for x in tam["deneyler"] if x["no"] == h["sec"]), None)
        check(secilen, "Bu numarada denenmiş bir deney yok.")
        kisa_ = dict(sema=tam["sema"], mod="B", secilen=secilen, sinir=tam["sinir"], icerik_ozeti=tam["icerik_ozeti"])
    else:
        kisa_ = ekran(tam, bulunanlar, siralanan)
    ozetler = []
    for x in kayitlar:
        say = dolu(x["tablo"])
        ozetler += [sutun_ozeti(k, say[k.yer], len(x["tablo"].satirlar), len(maske.get(k.adres, ()))) for k in sorted(x["profil"].kolonlar, key=lambda k: k.yer)]
    tam.update(kisa=kisa_, ozetler=ozetler, maske=maske)
    tam.yapisal = dict(deneyler=siralanan, hazirlik=diger("hazirlik"), cekimser=diger("cekimser"), baglantilar=baglantilar, tablolar=kayitlar, hedef_sorusu=hedef and dict(soru=hedef[1], yanit=hedef[2]),
                       kararlar=[dict(yer=k.adres, karar=k.karar, hucre=n) for k, n in kararli], amac_aileleri=ailesi, disi=disi, hazirlama=h)
    return tam


def esit_sorusu(siralanan, ailesi, amacli):
    """Eşit seçeneklerde tek anlamlı soru: hangi hedef önemli. Yalnız eşit kalan deneyler sorulur, yanıt gerçekten o deneyi öne alır."""
    yer = lambda r: (r["durum"], "dislandi" in r, r["aile"] in ailesi, r["duzey"])
    ust = [r for r in siralanan if yer(r) == yer(siralanan[0])]
    hedef = list(dict.fromkeys(r["hedef"] for r in ust))
    if len(hedef) == 1:
        return 0, f"{hedef[0][0].upper() + hedef[0][1:]} için önce hangi tablo önemli: " + ", ".join(dict.fromkeys(r["tablo"] for r in ust[:3])) + "?", " veya ".join(f"--sec {r['no']}" for r in ust[:3])
    iki = [next(r for r in ust if r["hedef"] == h) for h in hedef[:3]]
    # Yazılmış amaç silinmesin diye amaç varken numarayla seçilir.
    return 0, f"Önce hangisi sizin için önemli: {', '.join(r['hedef'] for r in iki)}?", " veya ".join(f"--sec {r['no']}" if amacli else f'--amac "{r["hedef"]}"' for r in iki)


def amac_uyumu(konular, durum, siralanan, kayitlar):
    """Amaçtaki her konu için bu veride ne olduğu. Aynı sözün gösterdiği ailelerden biri açıldıysa ötekiler eksik sayılmaz."""
    cumle = []
    for konu in konular:
        ad = lambda k: ", ".join(AILE[a] for a in AILE if a in k)
        acik = [r for r in siralanan if r["aile"] in konu]
        if acik:
            nerede = "önce gelen deneyle eşleşiyor" if durum == "secildi" and siralanan[0]["aile"] in konu else "koşullu bir hesapla eşleşiyor" if all(r["durum"] == "kosullu" for r in acik) else "eşit seçeneklerden biriyle eşleşiyor" if durum == "esit" else "listedeki bir deneyle eşleşiyor"
            cumle.append(f"Amacınızdaki {ad({r['aile'] for r in acik})} konusu {nerede}.")
        elif any(r["aile"] in konu for r in kayitlar):
            cumle.append(f"Amacınızdaki {ad({r['aile'] for r in kayitlar} & konu)} konusu için bu veride deney açılamadı, nedeni hazırlık veya çekimser listesindedir.")
        else:
            cumle.append(f"Amacınızdaki {ad(konu)} konusu için bu veride deney açılamadı, konuyu gösteren sütun bulunamadı.")
    return " ".join(dict.fromkeys(cumle)) or None


def ekran(tam, kayitlar, siralanan):
    """Düşük bağlamlı çıktı: en çok iki deney ayrıntılı, kalanlar tek satır."""
    tekli = lambda d, n: [kisa(r) for r in kayitlar if r["durum"] == d][:n]
    durum, deney = tam["oncelik_durumu"], tam["deneyler"]
    c = dict(sema=tam["sema"], mod=tam["mod"], onay_bekleyen=tam["onay_bekleyen"], kararlariniz=tam["kararlariniz"], amac_uyumu=tam["amac_uyumu"], oncelik_durumu=durum, oncelik_nedeni=tam["oncelik_nedeni"])
    if durum == "secildi":
        ikinci = next((i for i, r in enumerate(siralanan) if i and "dislandi" not in r), None)
        gosterilen = {0, ikinci}
        c.update(oncelik=deney[0], alternatif=deney[ikinci] if ikinci else f"Aynı deneyin ikinci denemesi: {deney[0]['deney']['ikinci']}. Başka güçlü fırsat yok." if deney[0]["deney"].get("ikinci") else None)
    else:
        gosterilen = {0, 1}
        c["siralanmamis_secenekler"] = deney[:2]
    c.update(diger_deneyler=[kisa(r) for i, r in enumerate(siralanan) if i not in gosterilen][:6], hazirlik_gerekenler=tekli("hazirlik", 5), desteklenmeyenler=tekli("cekimser", 5), baglantilar=tam["baglantilar"][:5], tek_soru=tam["soru"],
             veri=[dict(v, sutunlar=v["sutunlar"][:12] + ([f"… {len(v['sutunlar']) - 12} sütun daha"] if len(v["sutunlar"]) > 12 else []), sorunlar=v["sorunlar"][:8]) for v in tam["veri"]], okunmayan=tam["okunmayan"], sinir=tam["sinir"], icerik_ozeti=tam["icerik_ozeti"])
    return {k: v for k, v in c.items() if v not in (None, [], "")}


# Çıkış: aşağısı ham hesabı değiştirmez. Ekran, kesif.json ve kesif.md yalnız cikis() yapısından yazılır.
SAYI_ALANI = ("toplam", "ortalama", "ortanca", "esik90")
TUR_ADI = dict(gun="gün", sure="süre (dk)", sayi="sayı", mantik="evet/hayır", bos="boş", belirsiz="belirsiz, kullanılmadı", karisik="karışık, kullanılmadı", kisisel="kişisel olabilir, kapalı", kapali="siz kapattınız")
DUZEY_ADI = {3: "taban veriden ve başlıkla doğrulandı", 2: "taban veriden, bazı roller ölçümden çıkarıldı", 1: "bilinmeyen bir varsayıma dayanıyor"}
RISK_ADI = dict(cogalma="anahtar iki tabloda da yineleniyor, satırlar çoğalır", yazim="anahtarların yazımı farklı", karsiliksiz="karşılığı olmayan satırlar var", doluluk="anahtar sütununda boş hücre var", sira_no="küçük sıra numarası olabilir, eşleşme rastlantı sayılmalı",
                az_deger="ortak değer az, eşleşme rastlantı olabilir", donem="dönemler çakışmıyor", dilim="saat dilimleri farklı", birim="aynı adlı sütunların birimi farklı")
KARAR_ADI = dict(KARARLAR, kullanma="sütun kapatıldı")
# Ham deneme adındaki kapasite ve süre bir kaydın değerini taşıyabilir, adı burada yeniden yazılır. (kalıp, ilk deneme, ikinci deneme)
DENEME = ((r"Kapasite \+%10", "Kapasite +%10", "Kapasite +%10"), (r"Kapasite \d+ yerine \d+", "Kapasite +1", "Kapasite +1"),
          (r"Kapasite \d+ yerine \d+, işleri kaydır", "Bir kaynak eksilt, işleri ileri kaydır", "İki kaynak eksilt, işleri ileri kaydır"), (r"Yükü gün içinde eşitle", "Yükü gün içinde eşitle", "Yükü gün içinde eşitle"),
          (r"Yükü hafta içinde eşitle", "Yükü hafta içinde eşitle", "Yükü hafta içinde eşitle"), (r"[\d.,]+ gün söz ver", "Teslimlerin %90'ını karşılayan süreyi söz ver", "Teslimlerin %75'ini karşılayan süreyi söz ver"))
SAYIM_SORUNU = dict(ust="Tablonun üstündeki açıklama satırları kullanılmadı.", bozuk="Fazla hücreli satırlar var, kullanılmadı.", kisa="Eksik hücreli satırlar var, boş sayıldı.", toplam="Toplam satırları kayıt sayılmadı.",
                    yinelenen_baslik="Yeniden yazılmış başlık satırları kayıt sayılmadı.", hata_hucre="Excel hatası olan hücreler boş sayıldı.")


def gosterilen(h, yanit):
    """Adıyla yazılan sütunlar: yer -> başlık. Yerleşik örnekte hepsi, kullanıcı dosyasında yalnız pencerede seçilenler. Kişisel sütunun adı hiçbir zaman yazılmaz."""
    cikti = {}
    for t in h["tablolar"]:
        kolon = {k.yer: k for k in h["hazir"][t.ad][1][3].kolonlar}
        for ad, no in zip(t.basliklar, t.yerler):
            if (h["yerlesik"] or f"{t.ad}:{no}" in (yanit or {}).get("goster", ())) and not kolon[no].kisisel and kolon[no].ad == ad and kapi.gorunur(ad, "baslik"):
                cikti[f"{t.ad}:{no}"] = ad
    return cikti


def gizli(h, yanit=None):
    """kapi.son için ham metinler: takma adla yazılan başlıklar, dosya ve klasör adları, amaç. Görünen bir adın içinde geçen başlık aranmaz, yoksa o adı da silerdi."""
    if h["taslak"] is None:
        return []
    acik = gosterilen(h, yanit).values()
    adlar = [h["amac"], *([str(h["cikti"]), h["cikti"].name] if h["cikti"] else [])]
    for t in h["taslak"]["tablolar"]:
        adlar += [t["dosya_adi"], Path(t["dosya_adi"]).stem, *(s["baslik"] for s in t["sutunlar"])]
    return [x for x in dict.fromkeys(adlar) if x and not any(x in ad for ad in acik)]


def ayrik(v):
    """Sütunda öbür kayıtlardan açıkça büyük duran tek kaydın mutlak değeri. Ölçü kapi.sizar ile aynıdır: ikincinin en az 1,5 katı."""
    return {abs(s[0]) for s in (nlargest(2, v), nlargest(2, v, key=abs)) if s and s[0] and (len(s) < 2 or abs(s[0]) >= 1.5 * abs(s[1]) or s[0] * s[1] < 0)}


def toplam_yollari(k):
    """Yazılacak özetten bulunabilen toplamlar: [(değer, dayandığı alan)]. Toplam yazılmasa da ortalama × kayıt sayısı onu verir."""
    o = k["ozet"]
    return [(n * o[a], a) for a, sayilar in (("toplam", (1,)), ("ortalama", {o["dolu"], k["satir"]})) if a in o for n in sayilar]


def yakin(x, korunan):
    """x, korunan kayıtlardan birine %6 veya daha yakın mı. korunan sıralıdır."""
    i = bisect_left(korunan, abs(x) / 1.06)
    return i < len(korunan) and korunan[i] <= abs(x) / .94


def sizintilar(kolonlar, korunan):
    """Bütün sütunların yazılacak sayıları birlikte kullanılınca bir ayrık kayda %6 veya daha yakın çıkan yollar. Her yol, dayandığı (sütun, alan) parçalarıdır. Bir parça kalkınca yol kapanır, ilk parça önerilendir.

    Yollar: her sayının kendisi, kapının toplam ve zirve yolları (bir sütunun toplamı öbürünün ortancasıyla da), iki ve üç toplamın farkı (brüt − net).
    """
    toplam = []
    for k in kolonlar if korunan else ():
        yield from (((k, a),) for a in SAYI_ALANI if a in k["ozet"] and yakin(k["ozet"][a], korunan))
        toplam += [(t, (k, a)) for t, a in toplam_yollari(k)]
    for t, x in toplam:
        if yakin(t, korunan):  # Toplam kalkınca kayıt sayısı × ortalama aynı sayıyı verirdi.
            yield x,
        for k in kolonlar:  # Bağıntılı sütunda birinin toplamı öbürünün ortancasıyla da işe yarar.
            o, (alt, ust) = k["ozet"], k["ozet"].get("zirve", (0, 0))
            for n in {o["dolu"], k["satir"]}:
                yield from ((x, (k, q)) for q in ("ortanca", "esik90") if q in o and yakin(t - (n - 1) * o[q], korunan))
                if alt and any(yakin(t / n * z, korunan) for z in (alt, (alt + (ust or alt)) / 2, ust or alt)):
                    yield (k, "zirve"), x
    uclu = len({id(x[0]) for _, x in toplam}) <= 8  # Daha çok sütunda üçlüler hem anlamsız hem yavaştır.
    for (a, x), (b, y) in combinations(toplam, 2):
        if x[0] is not y[0]:
            if yakin(a - b, korunan):
                yield y, x
            yield from ((y, x, z) for c, z in toplam if uclu and z[0] is not x[0] and z[0] is not y[0] and (yakin(abs(a - b) - c, korunan) or yakin(a + b - c, korunan)))


def kaldir(k, alan=None):
    k["ozet"].pop(alan, None)
    while kapi.sizar(k["ozet"], k["deger"], k["satir"]):  # Bir sayı kalkınca tek sütunun yolları da değişir.
        k["ozet"].pop(next(a for a in kapi.SIRA if a in k["ozet"]))


def benzer(a, b):
    """b, a sütununun birkaç kaydı eksik veya değişik hâli mi (bir satırı eksik dosya, kesintili tutar): iki toplamın farkı o birkaç kaydı verir. Farkı %1 altındaysa üç haneli toplamda görünmez."""
    fark = abs(a["tutar"] - b["tutar"])
    if sum(x not in b["kume"] for x in a["ornek"]) > 4 or fark <= .01 * max(a["tutar"], b["tutar"]):  # Örnek, büyük tabloda ayrı sütunları ucuza eler.
        return False
    if abs(len(a["deger"]) - len(b["deger"])) > 4 or not any(abs(abs(p - q) - fark) < .1 * fark for p, _ in toplam_yollari(a) for q, _ in toplam_yollari(b)):
        return False
    x, y = Counter(a["deger"]), Counter(b["deger"])
    return max((x - y).total(), (y - x).total()) < 5


def olcu_kaydi(k, satir, kendi=0):
    """satir: yazılan satır sayısı. kendi: sütunun orada sayılmayan satırları, eksik payına girer. Kapı iki kayıt sayısını da dener: dolu ve yazılan satır."""
    v = [x for x in k.tek[1] if x is not None]
    sira = sorted(v)  # Örnek, satır sırasına bağlı olmasın.
    c = dict(yer=k.adres, ozet=kapi.ozet(v, satir + kendi), deger=v, satir=satir, ayrik=ayrik(v), kume=set(v), ornek=sira[::len(v) // 9 + 1], tutar=abs(fsum(v)))
    if kendi and len(v) > 1:
        kaldir(c)
    return c


def olculenler(ham):
    """Sayı ve süre sütunlarının yazılacak özetleri ve korunan ayrık kayıtlar. Döner: ({yer: sütun}, korunan, {tablo: yazılan satır sayısı}).

    Tek tek güvenli özetler yan yana gelince de tek kayıt geri bulunamamalıdır, ama bir sütunun özeti öbürü için verilen kararı, hiçbir özet de hariç hücrenin değerini belli etmemelidir. Bu yüzden iki adım vardır:
    1. Taban: şüpheli hücreler her sütunda boş, kapatılan sütun da içinde, kullanıcının seçtiği roller yok. Bütün sütunlar birlikte denenir.
    2. "gercek" denen veya seçilen rolle değeri değişen sütun, öbürlerinin taban hâline karşı denenir. Sızıntıda yalnız kendi sayısı kalkar.
    Yazılan satır sayısı da tabandandır: tek dolu hücresi şüpheli olan satır, hücre için ne karar verilirse verilsin sayılmaz. Yoksa bir sütunun kararı, öbürünün toplam − (n − 1) × ortanca yolundaki n sayısını değiştirirdi.
    """
    y = ham.yapisal
    h, sayisal, taban, satir = y["hazirlama"], lambda p: [k for k in p.kolonlar if not kapali(k) and k.tek[0] in SAYISAL], [], {}
    kendi = {}
    for t in h["tablolar"]:
        eski, (yeni, p, _, ilk) = h["hazir"][t.ad]
        s = tablo_secimi(t, dict(y["secim"], rol=h["secim"]["rol"]))
        if s != eski:
            yeni, p, *_ = maskeli(t, s)
        kalan = set(yeni.sira if p else t.sira)
        satir[t.ad] = len(kalan)
        kendi |= {k.adres: sum(t.sira[i] not in kalan for i in k.bekleyen) for k in ilk.kolonlar}
        taban += [dict(tablo=yeni, profil=p, asil=t)] if p else []
    if any(x["tablo"] is not x["asil"] for x in taban):
        taban = tekrarsiz(taban, [], lambda x: x["tablo"])
    kolonlar = [olcu_kaydi(k, satir[x["profil"].ad]) for x in taban for k in sayisal(x["profil"])]  # Başlık sırası. Deneyler de ölçüyü bu sırayla arar, iki sütundan biri azalacaksa sondaki azalır.
    korunan = sorted({x for k in kolonlar for x in k["ayrik"]})
    for a, b in combinations(kolonlar, 2):
        if benzer(a, b):
            kaldir(b, "toplam")
            kaldir(b, "ortalama")
    while yol := next(sizintilar(kolonlar, korunan), None):
        kaldir(*yol[0])
    cikti, tabanda = {}, {k["yer"]: k for k in kolonlar}
    for x in y["tablolar"]:
        for k in sayisal(x["profil"]):
            b = tabanda.get(k.adres)
            if k.karar == "gercek" or not b or b["deger"] != [v for v in k.tek[1] if v is not None]:
                b, oburleri = olcu_kaydi(k, satir[x["profil"].ad], kendi[k.adres] if k.karar == "gercek" else 0), [c for c in kolonlar if c["yer"] != k.adres]
                if any(benzer(a, b) for a in oburleri):
                    kaldir(b, "toplam")
                    kaldir(b, "ortalama")
                sinir = sorted({v for c in (*oburleri, b) for v in c["ayrik"]})
                while parca := next((z for yol in sizintilar([*oburleri, b], sinir) for z in yol if z[0] is b), None):
                    kaldir(*parca)
            cikti[k.adres] = b
            if "toplam" not in b["ozet"]:
                b["ozet"].setdefault("toplam_notu", kapi.TEK)
    return cikti, sorted({v for k in cikti.values() for v in k["ayrik"]}.union(korunan)), satir


def paylari_ele(paylar, kolonlar, korunan):
    """Yazılan yüzde, yazılan toplamlarla ayrık bir kaydı veriyorsa yalnız yüzde kalkar. Paylar karara bağlıdır, bu yüzden sütun özetini değiştiremez."""
    toplam = [t for k in kolonlar for t, _ in toplam_yollari(k)]
    for p in paylar:
        if yakin(p["pay"], korunan) or any(yakin(t * pay / 100, korunan) for t in toplam for pay in (p["pay"], 100 - p["pay"])):
            p["pay"] = None



def deneme_adi(r, sira):
    """İlk veya ikinci denemenin yazılan adı. Kaç gün öne alınacağı, sorun beşten az kayıttaysa o kayıtların gecikmesi olurdu, yazılmaz."""
    ad = r[sira]
    if not ad:
        return None
    if m := re.fullmatch(r"(\d\d?) gün erken iste|Girişler (\d\d?) gün erken", ad):
        az = r["kazanc"][0] < 4.5 * r["etki"]  # Sorunlu kayıt sayısı = azalan ÷ azalma payı.
        return ("Daha erken iste" if az else f"{m[1]} gün erken iste") if m[1] else "Girişleri öne al" if az else f"Girişleri {m[2]} gün öne al"
    return next((x[1 + (sira == "ikinci")] for x in DENEME if re.fullmatch(x[0], ad)), None) or kapi.sabit(ad)


def neden_yaz(r, etiket):
    """Hazırlık veya çekimser kaydının nedeni: sabit cümleler ve tutmayan koşulların adı. Ölçülen değer yazılmaz."""
    cumle = [" ile ".join(map(etiket, r["sutunlar"])) + " birlikte değişiyor."] if r["aile"] == "iliski" and r["durum"] == "cekimser" else []
    cumle += [kapi.sabit(r["neden"])]
    kalan = [KOSUL[k["kod"]][0] for k in r["kosullar"] if not k["gecti"]]
    cumle += [f"Tutmayan koşul: {', '.join(kalan)}."] if kalan else []
    return " ".join(filter(None, cumle)) or ("Hesap için gereken bir bilgi eksik." if r["durum"] == "hazirlik" else "Denenen değişiklikler bu tabloda sorunu azaltmadı.")


def oncelik_yaz(ham, siralanan, uyan):
    """Öncelik kararının sabit cümleleri. Düzey, yüzde ve tablo sayısı yazılmaz."""
    durum, aday = ham["oncelik_durumu"], [r for r in siralanan if r["durum"] == "denendi" and "dislandi" not in r]
    bas = ""
    if durum == "secildi" and len(aday) > 1:
        a, b = aday[:2]
        bas = ("Birinci deney amacınıza uyduğu için öne alındı." if (a["aile"] in uyan) != (b["aile"] in uyan) else "Birinci deneyin kanıt düzeyi daha yüksek. Etki yüzdeleri kıyaslanmadı." if a["duzey"] != b["duzey"]
               else "Birinci deney aynı denemeyle hem payı hem toplamı daha çok azaltıyor.")
    elif durum == "esit":
        bas = "Birden çok deney aynı kanıt düzeyinde ve farklı şeyleri ölçüyor." if len({r["aile"] for r in aday}) > 1 else "Birden çok tabloda aynı konu aynı kanıt düzeyinde."
    return " ".join(filter(None, (bas, kapi.sabit(ham["oncelik_nedeni"]), kapi.sabit(ham["amac_uyumu"]))))


def sorun_yaz(x, ad):
    """Bir tablonun veri sorunları. Beşten küçük sayım sayıyla yazılmaz."""
    cikti = []
    for s in x["ilk"].sorunlar:
        cikti.append(("Birbirinin aynı satırlar var. " if "satır başka bir satırla" in s else "") + kapi.sabit(s))
    cikti += [metin for a, metin in SAYIM_SORUNU.items() if x["asil"].say.get(a)]
    for k in sorted(x["profil"].kolonlar, key=lambda k: k.yer):
        v = [d for d in k.deger if d is not None]
        if kapali(k) or not v:
            continue
        if k.tur in SAYISAL and len(v) >= 10 and (n := uc(v)):
            cikti.append(f"{ad(k.adres)}: {kapi.sayim(n)} uç değer var, silinmedi.")
        if k.tur == "sure" and min(v) < 0:
            cikti.append(f"{ad(k.adres)}: eksi süreler var.")
        if k.tur == "kimlik" and "kimlik" in k.ipucu and len(set(v)) < len(v):
            cikti.append(f"{ad(k.adres)}: {kapi.sayim(len(v) - len(set(v)))} yinelenen kimlik var.")
    return list(filter(None, cikti))


def okunmama(neden):
    m = re.match(r"T\d{1,3} ile ", neden)
    return m[0] + "aynı içerik, bir kez sayıldı." if m else kapi.sabit(neden) or "Tablo olarak okunamadı."


def cikis(ham, yanit=None):
    """Ham hesabın yazılan hâli (firsat-2): beyaz liste. Başlık yerine sütun sırası, ölçü yerine kapıdan geçmiş özet, koşul yerine geçti veya geçmedi yazılır. yanit: onay.dogrula'nın döndüğü."""
    y = ham.yapisal
    h, siralanan = y["hazirlama"], y["deneyler"]
    adlar = gosterilen(h, yanit)
    ad = lambda yer: adlar.get(yer) or f"Sütun {yer.split(':')[1]}"
    etiket = lambda yer: f"{yer.split(':')[0]} · {ad(yer)}"
    ozetler = {o["yer"]: o for o in ham["ozetler"]}
    olculen, korunan, satir = olculenler(ham)
    pay = {r["no"]: dict(pay=round(100 * r["etki"])) for r in siralanan}
    sizin = [dict(no=r["no"], olcut=r["olcut"], pay=round(100 * s["azalma"])) for r in siralanan for s in r["deney"]["satirlar"] if s["tur"] == "sizin" and "azalma" in s]
    sayisiz = lambda r: any("toplam" not in olculen[yer]["ozet"] for yer in r["olcu_sutunlari"] if yer in olculen)
    paylari_ele([*pay.values(), *sizin], olculen.values(), korunan)
    for r in siralanan:
        if sayisiz(r):
            pay[r["no"]]["pay"] = None

    def deney(r):
        etki = pay[r["no"]]["pay"]
        return dolular(no=r["no"], aile=r["aile"], baslik=AILE[r["aile"]], durum=r["durum"], duzey=r["duzey"], tablo=r["tablo"], sutunlar=[etiket(yer) for yer in r["sutunlar"]], soru=kapi.sabit(r["soru"]), etki=None if etki is None else f"%{etki}",
                       etki_olcusu=r["olcut"], ilk=deneme_adi(r, "ilk"), ikinci=deneme_adi(r, "ikinci"), kosullar=[dict(ad=KOSUL[k["kod"]][0], gecti=k["gecti"]) for k in r["kosullar"]], sayisiz=etki is None)
    kisa_kayit = lambda r: dict(aile=r["aile"], tablo=r["tablo"], neden=neden_yaz(r, etiket), eksik=[x for e in r.get("eksik") or [] if (x := e if e in ("Doğru başlıklar", "Sürenin birimi") else kapi.sabit(e))])

    veri, istek, iz = [], [], {}
    for x in y["tablolar"]:
        p, sutunlar = x["profil"], []
        for k in sorted(p.kolonlar, key=lambda k: k.yer):
            o = ozetler[k.adres]
            s = dict(yer=k.adres, ad=ad(k.adres), tur=("kapali" if k.karar == "kullanma" else "kisisel") if o["kapali"] else o["tur"])
            if not o["kapali"]:
                s.update(birim="dk" if o["tur"] == "sure" else o["birim"], bozuk=o["bozuk"] or None, haric=o["haric"] or None, dolu=o["dolu"], farkli=kapi.sayim(len(set(k.tek[1]) - {None})) if o["tur"] in ("kategori", "mantik") else None)
                s.update((a, int(d) if isinstance(d, float) and d.is_integer() else d) for a, d in olculen.get(k.adres, {}).get("ozet", {}).items())
            sutunlar.append(dolular(**s))
            if k.soru:
                istek.append(f"{etiket(k.adres)}: yazımı veya birimi belirsiz, onay penceresinde seçilebilir.")
        aralik = [a for k in p.al("zaman", "gun") if (a := kapi.ay_araligi(k.deger))]  # Sütun sütun bakılır: bir kaydın üç tarihi üç kayıt sayılmaz.
        veri.append(dolular(tablo=p.ad, dosya=p.dosya, sayfa=p.sayfa, satir=satir[p.ad], donem=[min(a[0] for a in aralik), max(a[1] for a in aralik)] if aralik else None, sutunlar=sutunlar, sorunlar=sorun_yaz(x, etiket)))
        iz[p.ad] = kisa_iz("|".join(sorted(f"{k.yer}:{k.tek[0]}" for k in p.kolonlar)))
    tablo_izi = lambda t: iz.get(t) or kisa_iz("+".join(iz[a] for a in t.split("+")))

    bag = [dict(no=g["no"], uclar=[etiket(k.adres) for k in g["uclar"][2:]], durum=g["durum"], tur=g["tur"], riskler=list(dict.fromkeys(g["risk_kod"])), acar=g.get("acar", [])) for g in y["baglantilar"]]
    baglar_ = [f"--bagla {g['no']}: {' ile '.join(g['uclar'])} bağlanırsa açılır: {', '.join(AILE[a] for a in g['acar'])}." for g in bag if g["acar"]]
    sonuc = []
    for s in sizin:
        if s["pay"] is not None and pay[s["no"]]["pay"] is not None:
            sonuc.append(f"Sizin denemeniz, {s['no']}. deney: {s['olcut']} " + (f"%{s['pay']}." if s["pay"] >= 0 else f"yok, %{-s['pay']} artış."))
    istek = sonuc + baglar_ + istek + [f"--varsayim ile {r['no']}. deneyi kendi değerinizle yineleyin, örnek: {r['dene']}." for r in siralanan[:2] if re.fullmatch(r"[a-z]+=(?:N|-?\d+)(?: veya [a-z]+=(?:N|-?\d+))?", r.get("dene") or "")]
    if any(r.get("sor") and r["duzey"] == 2 for r in siralanan):
        istek.append("Bazı roller başlıktan değil ölçümden çıkarıldı. Yanlışsa onay penceresinde doğru rolü seçin.")

    deneyler, durum = [deney(r) for r in siralanan], ham["oncelik_durumu"]
    one = [d for d, r in zip(deneyler, siralanan) if "dislandi" not in r][:2] if durum in ("secildi", "kosullu") else []
    yapi = dolular(sema="firsat-2", komut="firsat", mod="B", oncelik_durumu=durum, oncelik_nedeni=oncelik_yaz(ham, siralanan, y["amac_aileleri"]), oncelik=one[0] if one else None, alternatif=one[1] if one[1:] else None,
                   secenekler=[d for d in deneyler if d not in one], hazirlik=[kisa_kayit(r) for r in y["hazirlik"]], cekimser=[kisa_kayit(r) for r in y["cekimser"]], baglantilar=bag, soru=y["hedef_sorusu"] and dict(tur="hedef", **y["hedef_sorusu"]),
                   istege_bagli=istek, veri=veri, kararlar=[dict(k) for k in y["kararlar"]], okunmayan=[dict(o, neden=okunmama(o["neden"])) for o in ham["okunmayan"]], sinir=SINIR,
                   izler=[dolular(aile=r["aile"], tablo=tablo_izi(r["tablo"]), durum=r["durum"], etki=pay[r["no"]]["pay"] if "no" in r else None, kosullar={k["kod"]: k["gecti"] for k in r["kosullar"]}) for r in (*siralanan, *y["hazirlik"], *y["cekimser"])],
                   sira=[[r["aile"], tablo_izi(r["tablo"])] for r in siralanan if r["durum"] == "denendi" and durum == "secildi"])
    yapi["icerik_ozeti"] = hashlib.sha256(json.dumps(yapi, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    if h["sec"]:
        yapi["secilen"] = next(d for d in deneyler if d["no"] == h["sec"])
    if h["once"]:
        yapi["degisim"] = fark(h["once"], yapi)
    if h["cikti"]:
        yapi["yazilan"] = ["kesif.md", "kesif.json"]
    return yapi


def dolular(**alanlar):
    """Değeri olmayan alan yazılmaz. Boş liste ve False kalır."""
    return {a: d for a, d in alanlar.items() if d is not None}


def kisa_iz(metin):
    return hashlib.sha256(metin.encode()).hexdigest()[:8]


def ekran_kisa(yapi):
    """Ekrana yazılan kısa hâl: aynı alan adları, kesik listeler. Seçilen deney varsa yalnız o."""
    if "secilen" in yapi:
        return {a: yapi[a] for a in ("sema", "komut", "mod", "secilen", "sinir", "icerik_ozeti", "degisim", "yazilan") if a in yapi}
    c = {a: d for a, d in yapi.items() if a not in ("izler", "sira")}  # Yalnız --onceki kıyası içindir, kesif.json taşır.
    for a, n in dict(secenekler=3, hazirlik=5, cekimser=5, baglantilar=5, istege_bagli=6).items():
        c[a] = c[a][:n]
    c["veri"] = [dict(v, sutunlar=v["sutunlar"][:12], sorunlar=v["sorunlar"][:8]) for v in c["veri"]]
    kesik = any(len(c[a]) < len(yapi[a]) for a in ("secenekler", "hazirlik", "cekimser", "baglantilar", "istege_bagli")) or any(len(a[k]) < len(b[k]) for a, b in zip(c["veri"], yapi["veri"]) for k in ("sutunlar", "sorunlar"))
    return dict(c, sinir=c["sinir"] + " Ekranda uzun listeler kısaltıldı, tamamı --cikti ile yazılan kesif.json dosyasındadır.") if kesik else c


def kacir(x):
    """Metindeki Markdown işaretlerini düz yazıya çevirir. Başlık veridir, belgede biçim veya bağlantı üretemez. Yanıt komutu ve özet kod biçiminde yazılır, değişmez."""
    if isinstance(x, str):
        return re.sub(r"([\\`*_\[\]<>|#])", r"\\\1", x)
    return [kacir(v) for v in x] if isinstance(x, list) else {k: v if k in ("yanit", "icerik_ozeti", "tur", "riskler", "karar") else kacir(v) for k, v in x.items()} if isinstance(x, dict) else x


def madde(baslik, satirlar):
    return [f"## {baslik}", "", *[f"- {s}" for s in satirlar], ""] if satirlar else []


def sayi_yaz(x):
    """kesif.json'daki üç anlamlı haneli sayının Türkçe yazımı. Hane eklemez, atmaz."""
    return "" if x is None else tr(x, max(0, 2 - floor(log10(abs(x)))) if x else 0)


def belge_deney(d, baslik):
    kosul = lambda gecti: ", ".join(k["ad"] for k in d["kosullar"] if k["gecti"] is gecti)
    return [f"### {baslik}{d['no']}. {d['baslik']}{' (koşullu)' if d['durum'] == 'kosullu' else ''}", "", f"**{d['soru']}**", "",
            f"- İlk deneme: {d['ilk']}" + (f", etkisi **{d['etki']}** ({d['etki_olcusu']})." if "etki" in d else ". Etkisi yazılmadı, tek kayıt korunuyor."), *([f"- İkinci deneme: {d['ikinci']}."] if "ikinci" in d else []),
            f"- Kanıt düzeyi: {d['duzey']}, {DUZEY_ADI[d['duzey']]}.", *([f"- Dayandığı sütunlar: {', '.join(d['sutunlar'])}."] if d["sutunlar"] else []), *([f"- Geçen koşullar: {kosul(True)}."] if kosul(True) else []), *([f"- **Tutmayan koşullar:** {kosul(False)}."] if kosul(False) else []), ""]


def belge(yapi):
    """cikis() yapısının okunur Markdown hâli. Yapıda olmayan hiçbir şeyi yazmaz."""
    y = kacir(yapi)
    s = ["# Fırsat keşfi", "", y["sinir"], "", "## Önce ne denenebilir?", "", y["oncelik_nedeni"], ""]
    for a, baslik in (("oncelik", "Öncelik: " if y["oncelik_durumu"] == "secildi" else "İlk seçenek: "), ("alternatif", "Alternatif: ")):
        s += belge_deney(y[a], baslik) if a in y else []
    for d in y["secenekler"]:
        s += belge_deney(d, "")
    if "soru" in y:
        s += ["## Tek soru", "", f"{y['soru']['soru']} Yanıt: `{y['soru']['yanit']}`", ""]
    for baslik, a in (("Hazırlık gerekenler", "hazirlik"), ("Verinin desteklemediği sorular", "cekimser")):
        s += madde(baslik, [f"{r['tablo']} · {AILE[r['aile']]}: {r['neden']}" + (f" Eksik: {', '.join(r['eksik'])}." if r["eksik"] else "") for r in y[a]])
    s += madde("Tablolar arası bağlantı", [f"{g['no']}. {' → '.join(g['uclar'])}: **{dict(guvenli='güvenli', guvenilmez='güvenilmez', kullanildi='seçiminizle kullanıldı')[g['durum']]}**, {g['tur']}." + (f" Risk: {'; '.join(RISK_ADI[k] for k in g['riskler'])}." if g["riskler"] else "") for g in y["baglantilar"]])
    s += madde("İsteğe bağlı", y["istege_bagli"]) + madde("Önceki keşfe göre", y.get("degisim", [])) + madde("Uygulanan kararlarınız", [f"{k['yer']}: {KARAR_ADI[k['karar']]} ({k['hucre']} hücre)." for k in y["kararlar"]])
    s += ["## Okunan veri", ""]
    for v in y["veri"]:
        s += [f"**{v['tablo']}** · {v['dosya']}. dosya, {v['sayfa']}. sayfa · {v['satir']} kayıt" + (f" · {v['donem'][0]} – {v['donem'][1]}" if "donem" in v else ""), "", "| Sütun | Tür | Dolu | Toplam | Ortalama | Ortanca | %90'ı en çok | En büyük ÷ ortalama | Not |", "|---|---|---|---|---|---|---|---|---|"]
        for k in v["sutunlar"]:
            alt, ust = k.get("zirve", (None, None))
            tur = TUR_ADI.get(k["tur"], k["tur"]) + (f", {k['birim']}" if "birim" in k and k["tur"] != "sure" else "")
            not_ = [*([f"{k['farkli']} farklı değer"] if "farkli" in k else []), *([f"{k['bozuk']} okunamayan"] if "bozuk" in k else []), *([f"{k['haric']} hariç"] if "haric" in k else []), *([k["toplam_notu"].rstrip(".")] if "toplam_notu" in k else [])]
            s.append("| " + " | ".join([k["ad"], tur, str(k.get("dolu", "")), *(sayi_yaz(k.get(a)) for a in SAYI_ALANI), f"{alt}–{ust} kat" if ust else f"{alt} kattan çok" if alt else "", "; ".join(not_)]) + " |")
        s += ["", *[f"- Sorun: {x}" for x in v["sorunlar"]], ""]
    s += [f"- {o['dosya']}. dosya, {o['sayfa']}. sayfa okunmadı: {o['neden']}" for o in y["okunmayan"]]
    return "\n".join(s).rstrip() + f"\n\nİçerik özeti: `{y['icerik_ozeti']}`\n"


def run(args):
    """Yerleşik örnekte ekran kaydının ham hâli. Kullanıcı dosyasında hesap başlamaz, onay iç bölümden alınır. Dosya yazmaz."""
    h = hazirla(args)
    if not h["yerlesik"]:
        raise onay.OnayHatasi("SSP-ONAY-GEREKLI")
    return hesapla(h)["kisa"]

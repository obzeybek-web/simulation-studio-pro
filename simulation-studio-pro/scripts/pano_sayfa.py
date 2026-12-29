"""Karar kartları, bağımsız yönetici panosu ve A4 karar raporu.

pano ve rapor, dosya sırasıyla kart, model, arama ve soru alanlarını alır.
Kart numarasını çağıran ekler. Paylaşımda adlar takmadır ve soru verilmez.
"""

from collections import Counter
from html import escape
from math import floor, isclose, log10

import aralik
import arama
import dil
import eniyi_sayfa
import lab
import model


SINIR = (
    "Sonuçlar yalnız onaylanan modellere aittir, sahadaki ölçümün yerine geçmez. "
    "Rastgele modelde sonuç kanıt değil istatistiktir. Her kararın güveni ayrıdır, "
    "kararların hepsinin birden doğru olma güveni daha düşüktür. "
    "Kararların birbirine etkisi hesaplanmadı."
)
YUVARLAMA = "Kartlardaki sayılar yuvarlanmıştır. Tam değerler ayrıntılı rapordadır."
_DAKIKA = ("bekleme_ort", "bekleme_en_uzun", "sistem_ort", "son_bitis")
_PAY = ("asan_pay", "red_pay", "terk_pay", "doluluk")
ROZET = {"hazir": "Karar hazır", "acik": "Karar açık",
         "yok": "Hedefi tutan yok", "olcum": "Yalnız ölçüm"}
_METIN = eniyi_sayfa._metin


def _e(x):
    return escape(str(x), quote=True)


def _deger(o, x):
    return "hesaplanamadı" if x is None else dil._kisit_degeri(o, aralik.yuvarla(x))


def _olcum(o, x):
    soz = _deger(o, x["ort"])
    if x["aralik"] is not None:
        alt, ust = x["aralik"]
        if ust is None:
            soz += f" (en az {_deger(o, alt)})"
        else:
            soz += f" (aralık {_deger(o, alt)} ile {_deger(o, ust)})"
    return _METIN(soz)


def _yuvarla(x, ek=0):
    """Bir ondalık, 1'den küçükte iki anlamlı basamak. ek, gerekirse hane artırır."""
    hane = 1 if not x or abs(x) >= 1 else 1 - floor(log10(abs(x)))
    return round(x, min(6, hane + ek))


def _yon(a, b):
    return (a > b) - (a < b)


def _kisalt(sayilar, sinirlar):
    """Hiçbir sayı sınırın öbür yanına geçmez veya üstüne oturmaz, farklı sayılar eşitlenmez."""
    for ek in range(6):
        kisa = [_yuvarla(x, ek) for x in sayilar]
        ciftler = list(zip(sayilar, kisa))
        if (all(_yon(x, s) == _yon(y, s) for x, y in ciftler for s in sinirlar)
                and all(_yon(x, z) == _yon(y, t) for x, y in ciftler for z, t in ciftler)):
            return kisa
    return sayilar


def _duz(x):
    """En çok altı ondalık, üslü yazım (8,7e-05) yok."""
    s = f"{x + 0:.6f}".rstrip("0").rstrip(".")
    return s.replace(".", ",")


def _tanidik(x, yazilan, sinirlar):
    """Dakikanın yanına daha tanıdık birimi ekler. Altı ondalıkta bile sınırdan ayrışmıyorsa eklemez."""
    if x >= 1440:
        bol, birim = 1440, "gün"
    elif x >= 60:
        bol, birim = 60, "saat"
    elif 0 < x < 1 and yazilan < 1:
        bol, birim = 1 / 60, "saniye"
    else:
        return ""
    y = x / bol
    for ek in range(6):
        z = _yuvarla(y, ek)
        if all(_yon(x, s) == _yon(z, round(s / bol, 6)) for s in sinirlar):
            return f" ({'' if isclose(y, z, rel_tol=1e-12) else 'yaklaşık '}{_duz(z)} {birim})"
    return ""


def _kisa_olcum(o, x, kosullar):
    """Kart yazısı: (yalnız ortalama, aralıkla birlikte). Tam değerler raporda ve sonuc alanındadır."""
    pay = o["ad"] in _PAY
    kat = 100 if pay else 1

    def olcek(v):
        return round(kat * aralik.yuvarla(v), 6)

    sinirlar = [olcek(k["deger"]) for k in kosullar or () if k["olcu"] == o] + [0, *([100] if pay else [])]
    ham = [x["ort"], *(x["aralik"] or ())]
    tam = [olcek(v) for v in ham if v is not None]
    yazilan = _kisalt(tam, sinirlar)
    kisa = iter(yazilan)
    ort, *uclar = [None if v is None else _duz(next(kisa)) for v in ham]
    on, son = "yüzde " if pay else "", ""
    if ort is None:
        soz = "hesaplanamadı"
    elif pay:
        soz = on + ort
    elif o["ad"] in _DAKIKA:
        ek = _tanidik(tam[0], yazilan[0], sinirlar)
        soz = f"{ort} dakika{ek}"
        son = " dakika" if ek else ""  # Araya başka birim girdi, uçların birimi yeniden yazılır.
    else:
        soz = f"{ort} {'adet' if o['ad'] == 'kaynak_adedi' else 'iş'}"
    if not uclar:
        return soz, soz
    alt, ust = uclar
    alt = "hesaplanamadı" if alt is None else on + alt
    return soz, soz + (f" (en az {alt}{son})" if ust is None else f" (aralık {alt} ile {ust}{son})")


def _secenek(m, s):
    k = m["karar"]
    if k is None:
        return "1"
    if k["alan"] == "adet":
        return _METIN(f"{k['kaynak']} {s['deger']} adet")
    return _METIN(f"kural {dil.KURALLAR[s['deger']]}")


def _maliyet(p, a):
    if a["mod"] == "geri":
        return "-"
    return _METIN(f"{dil._yaz(p['maliyet'])} {a['para']}")


def _model_sozu(y, m, s):
    oneri = y["oneri"]
    neden, fark = oneri["neden"], oneri["fark"]
    if neden == "secildi":
        bas = f"Önerilen seçenek: {_secenek(m, s)}. "
        if model.belirsiz_adaylar(m, neden, oneri["no"], y["secenekler"]):
            return "acik", bas + "Daha iyi olabilecek bir seçenekte koşullar belirsiz kaldı."
        if fark is None:
            return "hazir", bas + "İkinci bir uygun seçenekle karşılaştırma yapılamadı."
        if not fark["kesin"]:
            return "acik", bas + "En yakın uygun seçenekten farkı kesin değil."
        son = ("En yakın uygun seçenekten farkı hesapla açık." if y["belirli"] else
               "En yakın uygun seçenekten farkı denemelerde açık (yaklaşık yüzde 95 güven).")
        return "hazir", bas + son
    if neden == "uygun-yok":
        return "yok", ("Koşulları tutan seçenek yok." if y["belirli"] else
                       "Denemelerde koşulları tutan seçenek yok.")
    if neden == "belirsiz":
        return "acik", "Karar verilemedi. Koşulları tuttuğu gösterilen seçenek yok."
    if neden == "amac-yok":
        return "olcum", "Seçenekler ölçüldü. Amaç verilmediği için öneri yok."
    if neden == "karar-yok":
        o = m["olculer"][0]
        deger = _kisa_olcum(o, s["olculer"][0], m.get("kisitlar"))[0]
        return "olcum", f"Ölçüm: {dil._olcu_sozu(o)} {deger}."
    raise ValueError("Tanınmayan öneri nedeni.")


def _gosterge(ad, deger):
    return {"ad": _METIN(ad), "deger": _METIN(deger)}


def kart(yapi, m, a):
    """Sonucu değiştirmeden kartın no dışındaki alanlarını kurar."""
    y, ek = yapi, {}
    if a is None:
        tur = "model"
        no = y["oneri"]["no"]
        s = y["secenekler"][0 if no is None else no - 1]
        durum, cumle = _model_sozu(y, m, s)
        if no is None and m["karar"]:
            ek["ait"] = _METIN(f"Öneri yok. Aşağıdaki ölçüler yalnız ilk seçeneğe ait: {_secenek(m, s)}.")
        g = [_gosterge(dil._olcu_sozu(o), _kisa_olcum(o, x, m.get("kisitlar"))[1])
             for o, x in zip(m["olculer"][:3], s["olculer"][:3], strict=True)]
    else:
        tur = "eniyi"
        sonuc = y["sonuc"]
        d = sonuc["durum"]
        durum = "yok" if d.startswith("yok_") else {
            "kanitli": "hazir", "denemeyle": "hazir",
            "aday": "acik", "belirsiz": "acik"}[d]
        cumle = y["cumle"][0]
        if sonuc["plan"] is None:
            n = y.get("plan_sayisi", len(y["planlar"]) + y.get("plan_kalan", 0))
            g = [_gosterge("denenen seçenek", n)]
        else:
            p = next(p for p in y["planlar"] if p["no"] == sonuc["plan"])
            g = [_gosterge("maliyet", _maliyet(p, a))] if a["mod"] == "en_ucuz" else []
            for h, x in zip(a["hedefler"], p["hedefler"], strict=True):
                if len(g) == 3:
                    break
                o = h["olcu"]
                g.append(_gosterge(dil._olcu_sozu(o), _kisa_olcum(o, x, a["hedefler"])[1]))
    return dict(tur=tur, durum=durum, cumle=_METIN(cumle), **ek, gosterge=g, sonuc=y)


def ozet(kartlar):
    say = Counter(k["durum"] for k in kartlar)
    parcalar = [f"{say[d]} {ad}" for d, ad in (
        ("hazir", "hazır"), ("acik", "açık"),
        ("yok", "hedefi tutan yok"), ("olcum", "yalnız ölçüm")) if say[d]]
    son = f": {', '.join(parcalar)}" if parcalar else ""
    return _METIN(f"{sum(say.values())} karar incelendi{son}.")


_ORTAK = """
*{box-sizing:border-box}
body{margin:0;background:#f2f5f7;color:#172b3b;font:1rem/1.52 system-ui,sans-serif}
main{max-width:94rem;margin:auto;padding:clamp(14px,3vw,40px);overflow-wrap:anywhere}
h1,h2,h3,p,dl,dd{margin:0}
h1{font-size:1.2rem;margin-bottom:1rem}
h2{font-size:1.15rem}h3{font-size:1.06rem;margin:1.5rem 0 .4rem}
#ozet{display:block;margin:0 0 1.4rem;padding:clamp(16px,2.5vw,32px);
background:#fff;border-left:6px solid #164b63;font-size:clamp(1.4rem,2.3vw,2.1rem);
font-weight:750;line-height:1.28;letter-spacing:-.02em}
.soru{margin:.65rem 0;color:#344b60;white-space:pre-wrap}
.cumle{margin:1rem 0;font-weight:600}
#sinir{margin-top:1.5rem;padding:1rem 1.2rem;background:#e1eaf0;
color:#233c50;border-left:4px solid #526d80;font-size:15px}
[data-durum="hazir"]{--renk:#075343;--zemin:#ddf3ea}
[data-durum="acik"]{--renk:#714000;--zemin:#fff0cb}
[data-durum="yok"]{--renk:#8a2330;--zemin:#fce5e8}
[data-durum="olcum"]{--renk:#294c78;--zemin:#e3edf9}
"""

_PANO = """
.izgara{display:grid;gap:1.1rem;grid-template-columns:repeat(auto-fit,minmax(min(100%,20rem),1fr))}
.kart{min-width:0;background:#fff;border:1px solid #cbd6df;border-top:5px solid var(--renk);
border-radius:8px;padding:clamp(16px,1.5vw,24px);display:flex;flex-direction:column}
.kart header{display:flex;flex-wrap:wrap;gap:.6rem;align-items:center;justify-content:space-between}
.rozet{display:inline-block;color:var(--renk);background:var(--zemin);
border-radius:5px;padding:.3rem .65rem;font-size:15px;font-weight:750}
.gosterge{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.3fr)}
.gosterge>*{min-width:0;padding:.65rem 0;border-top:1px solid #d8e1e8}
dt{color:#344b60;font-size:15px}dd{font-weight:650;font-variant-numeric:tabular-nums;padding-left:.75rem}
.ait{margin:0 0 .8rem;color:#344b60;font-size:15px}
.gosterge dd{padding-left:.75rem}
#yuvarlama{margin:1rem 0 0;color:#344b60;font-size:15px}
#yuvarlama a{color:#164b63}
@media(max-width:480px){.izgara{grid-template-columns:minmax(0,1fr)}
.gosterge{grid-template-columns:minmax(0,1fr)}.gosterge dt{padding-bottom:.15rem}
.gosterge dd{border:0;padding:.1rem 0 .7rem}}
"""

_RAPOR = """
main{max-width:82rem}
.karar{margin-top:1.7rem;background:#fff;padding:clamp(14px,2.5vw,30px);border:1px solid #ccd8e0}
.karar p{margin:.55rem 0}.karar .cumle{font-size:1.08rem;margin:1rem 0}
.kutu{max-width:100%;margin:1rem 0;background:#fff}
table{width:100%;border-collapse:collapse;table-layout:fixed;font-variant-numeric:tabular-nums}
th,td{vertical-align:top;text-align:left;padding:.7rem;border:1px solid #bacbd7;
white-space:normal;overflow-wrap:anywhere;word-break:normal}
th{background:#e0eaf1;color:#16344a;font-weight:750}
tbody tr:nth-child(even){background:#f5f8fa}
.secilen td{background:#ddf3ea;color:#075343;font-weight:700;print-color-adjust:exact}
#kararlar th:first-child{width:15%}#kararlar th:nth-child(2){width:23%}
#kararlar td:nth-child(2){color:var(--renk);background:var(--zemin);font-weight:700}
.model th:first-child{width:20%}
.eniyi th:first-child{width:6%}.eniyi th:nth-child(2){width:24%}
.eniyi th:nth-child(3){width:11%}.eniyi th:nth-child(4){width:11%}
.surum{margin-top:.8rem;color:#344b60;font-size:15px}
@media screen and (min-width:641px){.karar .kutu{max-height:70vh;overflow:auto}
thead th{position:sticky;top:0}}
@media screen and (max-width:640px){
table,thead,tbody,tr,th,td{display:block}
thead th{width:auto!important}thead tr{display:flex;flex-wrap:wrap}thead th{padding:.3rem .5rem;font-size:15px}
tbody tr{border-top:3px solid #7793a6}td{border-top:0;padding:.45rem .7rem}
td::before{content:attr(data-ad) ": ";font-weight:750}}
@page{size:A4;margin:15mm}
@media print{
body{background:#fff;color:#172b3b;font-size:10pt}
main{width:100%;max-width:180mm;padding:0;margin:0}
h1{font-size:14pt}h2{font-size:13pt}h3{font-size:11pt}
#ozet{font-size:16pt;padding:4mm;margin-bottom:5mm}
.karar{break-before:page;page-break-before:always;padding:0;margin:0;border:0}
.karar .cumle{font-size:11pt}
h1,h2,h3,.soru{break-after:avoid;page-break-after:avoid}
.cumle,#sinir{break-inside:avoid;page-break-inside:avoid}
.kutu{overflow:visible;max-height:none;width:100%;margin:4mm 0}
table{width:100%;min-width:0;table-layout:fixed;font-size:8pt;line-height:1.28}
thead{display:table-header-group}
tr,thead{break-inside:avoid;page-break-inside:avoid}
th,td{padding:1.1mm .8mm;overflow-wrap:anywhere;white-space:normal}
.eniyi th:first-child{width:5%}.eniyi th:nth-child(2){width:21%}
.eniyi th:nth-child(3),.eniyi th:nth-child(4){width:9%}
#kararlar{font-size:9pt}#sinir,.surum{font-size:9pt}
}
"""


def _sayfa(baslik, stil, govde):
    return ('<!doctype html><html lang="tr"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">"""
            f'<title>{_e(baslik)}</title><style>{_ORTAK}{stil}</style></head>'
            f'<body><main>{govde}</main></body></html>')


def _soru(b):
    return f'<p class="soru">{_e(b["soru"])}</p>' if b.get("soru") else ""


def pano(v, rapor_adi="rapor.html"):
    html = [f'<h1 id="ozet">{_e(ozet([b["kart"] for b in v]))}</h1>', '<div class="izgara">']
    for b in v:
        k = b["kart"]
        no, d = _e(k["no"]), k["durum"]
        ait = f'<p class="ait">{_e(k["ait"])}</p>' if k.get("ait") else ""
        html.extend([f'<section class="kart" id="karar-{no}" data-durum="{_e(d)}">',
                     f'<header><h2>Karar {no}</h2><span class="rozet">{_e(ROZET[d])}</span></header>',
                     _soru(b), f'<p class="cumle">{_e(k["cumle"])}</p>', ait, '<dl class="gosterge">'])
        html.extend(f'<dt>{_e(g["ad"])}</dt><dd>{_e(g["deger"])}</dd>' for g in k["gosterge"])
        html.append("</dl></section>")
    bag = f'<a href="{_e(rapor_adi)}">ayrıntılı rapordadır</a>'
    yuvarlama = _e(YUVARLAMA).replace("ayrıntılı rapordadır", bag, 1)
    html.append(f'</div><p id="yuvarlama">{yuvarlama}</p><footer id="sinir">{_e(SINIR)}</footer>')
    return _sayfa("Karar panosu", _PANO, "".join(html))


def _tablo(tur, baslik, satirlar, durumlar=None, secilen=None):
    ozellik = 'id="kararlar"' if tur == "kararlar" else f'class="{_e(tur)}"'
    html = [f'<div class="kutu" tabindex="0"><table {ozellik}><thead><tr>']
    html.extend(f'<th scope="col">{_e(ad)}</th>' for ad in baslik)
    html.append("</tr></thead><tbody>")
    adlar = [_e(ad) for ad in baslik]
    for i, satir in enumerate(satirlar):
        ek = f' data-durum="{_e(durumlar[i])}"' if durumlar is not None else ""
        if secilen is not None and satir[0] == secilen:
            ek += ' class="secilen"'
        html.append(f"<tr{ek}>" + "".join(f'<td data-ad="{ad}">{_e(x)}</td>' for x, ad in zip(satir, adlar, strict=True)) + "</tr>")
    return "".join(html) + "</tbody></table></div>"


def _sonuc_tablosu(b):
    m, a, y = b["model"], b["arama"], b["kart"]["sonuc"]
    if a is None:
        olculer = m["olculer"]
        bas = ["Seçenek", *map(dil._olcu_sozu, olculer)]
        satirlar = ([_secenek(m, s), *(_olcum(o, x) for o, x in
                     zip(olculer, s["olculer"], strict=True))] for s in y["secenekler"])
        return _tablo("model", bas, satirlar)
    sonuc = y.get("sonuc") or {}
    secilen = sonuc.get("plan")
    etiket = " · aday" if sonuc.get("durum") == "aday" else " · önerilen"
    olculer = [h["olcu"] for h in a["hedefler"]]
    bas = ["No", "Plan", "Hüküm", "Maliyet", *map(dil._olcu_sozu, olculer)]
    satirlar = ([p["no"],
                 eniyi_sayfa.plan_sozu(p["deger"], m, a) + (etiket if p["no"] == secilen else ""),
                 eniyi_sayfa._HUKUM[p["hukum"]], _maliyet(p, a),
                 *(_olcum(o, x) for o, x in zip(olculer, p["hedefler"], strict=True))]
                for p in y["planlar"])
    return _tablo("eniyi", bas, satirlar, secilen=secilen)


def _paragraflar(liste):
    return "".join(f"<p>{_e(x)}</p>" for x in liste)


def _varsayim(m, a, yol):
    soz = (model.varsayilan(m, yol) if yol == "/ufuk" or yol.startswith("/karar/secenekler/")
           else arama.varsayim_sozu(m, a, yol))
    return f"{soz}."


def rapor(v):
    kartlar = [b["kart"] for b in v]
    satirlar = ((f"Karar {k['no']}", ROZET[k["durum"]], k["cumle"]) for k in kartlar)
    html = ["<h1>Karar raporu</h1>", f'<p id="ozet">{_e(ozet(kartlar))}</p>',
            _tablo("kararlar", ["Karar", "Durum", "Yanıt"], satirlar,
                   [k["durum"] for k in kartlar])]
    for b in v:
        k = b["kart"]
        y = k["sonuc"]
        html.extend([f'<section class="karar"><h2>Karar {_e(k["no"])}</h2>', _soru(b),
                     f'<p class="cumle">{_e(k["cumle"])}</p>', _sonuc_tablosu(b)])
        if b["arama"] is not None:
            if y.get("plan_kalan", 0) > 0:
                html.append(f'<p>{_e(y["plan_kalan"])} plan daha var.</p>')
            html.append(_paragraflar(y["cumle"][1:]))
        varsayimlar = [_varsayim(b["model"], b["arama"], yol) for yol in y["varsayim"]]
        html.extend(["<h3>Varsayımlar</h3>", _paragraflar(varsayimlar or ["Yok."]),
                     "<h3>Model okuması</h3>", _paragraflar(y["okuma"]), "</section>"])
    html.extend([f'<footer id="sinir">{_e(SINIR)}</footer>',
                 f'<p class="surum">Simulation Studio Pro {_e(lab.VERSION)}</p>'])
    return _sayfa("Karar raporu", _RAPOR, "".join(html))

"""Arama sonuçlarının cümleleri ve bağımsız HTML sayfası."""

import re
from html import escape

import dil
import kapi
from aralik import yuvarla
from arama import yol_sozu


SINIR = (
    "Sonuç yalnız onaylanan modele ve denenen seçeneklere aittir, sahadaki ölçümün yerine geçmez. "
    "Denenmeyen bir seçenek daha iyi olabilir. Rastgele modelde sonuç kanıt değil istatistiktir; "
    "denemelerde hiç görülmeyen seyrek ve uzun bir iş sonucu değiştirebilir. "
    "Duyarlılık satırlarının güveni ayrı ayrıdır."
)
_HUKUM = {"saglar": "Sağlar", "saglamaz": "Sağlamaz", "belirsiz": "Belirsiz"}


def _metin(s):
    t = kapi.Okuma(str(s))
    t.sayilar = frozenset(re.findall(r"\d+(?:,\d+)?(?:e[+-]\d+)?", t))
    return t


def _yaz(x):
    return "-" if x is None else dil._yaz(yuvarla(x))


def plan_sozu(deger, m, a):
    parcalar = []
    for karar, x in zip(a["kararlar"], deger):
        if karar["tur"] == "adet":
            parcalar.append(f"{karar['kaynak']} {x} adet")
        elif karar["tur"] == "kural":
            parcalar.append(f"kural {dil.KURALLAR[x]}")
        else:
            yol = karar["yol"]
            yaz = dil._yaz if yol.endswith("/sinir") else dil._dk
            parcalar.append(f"{yol_sozu(m, yol, a)} {yaz(x)}")
    return _metin(", ".join(parcalar))


def _cevap(s, planlar, m, a):
    geri = a["mod"] == "geri"
    ad, tam, yer = ("değer", "değerin", "değerde") if geri else ("plan", "planın", "planda")
    iyi, iyisi = ("iyi", "iyisi") if geri else ("ucuz", "ucuzu")
    en = "en ucuz plan"
    if geri:
        en = "en küçük değer" if a["yon"] == "en_kucuk" else "en büyük değer"
    n, k = len(planlar), s["acik"]
    teklif = ""
    if s["plan"] is not None:
        p = planlar[s["plan"]]
        teklif = f": {plan_sozu(p['deger'], m, a)}."
        if not geri:
            teklif += f" Maliyeti {_yaz(p['maliyet'])} {a['para']}."
    return _metin({
        "kanitli": f"Hedefi tutan {en}{teklif} {n} {tam} hepsi tek tek hesaplandı, bu modelde daha {iyisi} yok.",
        "denemeyle": f"Denemelerde hedefi tutan {en}{teklif} {n} {ad} denendi, daha {iyi} olanların hiçbiri hedefi tutmadı (yaklaşık yüzde 95 güven, kanıt değil).",
        "aday": f"Hedefi tuttuğu görülen {ad}{teklif} Daha {iyi} {k} {yer} karar verilemedi, en {iyi} olduğu söylenemez.",
        "yok_kanitli": f"Hedefi tutan {ad} yok. {n} {tam} hepsi tek tek hesaplandı.",
        "yok_denemeyle": f"Denemelerde hedefi tutan {ad} yok. {n} {ad} denendi (yaklaşık yüzde 95 güven, kanıt değil).",
        "belirsiz": f"Karar verilemedi. Hedefi tuttuğu gösterilen {ad} yok, {k} {yer} sonuç belirsiz.",
    }[s["durum"]])


def _duyar(d, eski, planlar, m, a):
    yon = "azalınca" if d["yon"] == "azalt" else "artınca"
    bas = f"{yol_sozu(m, d['yol'], a)} yüzde {d['yuzde']} {yon} "
    yeni = d["plan"]
    geri = a["mod"] == "geri"
    if d["ayni"]:
        son = "sonuç değişmez."
    elif yeni is not None and yeni == eski:
        son = "öneri aynı kalır, kesinliği değişir."
    elif yeni is not None:
        son = f"öneri değişir: {plan_sozu(planlar[yeni]['deger'], m, a)}."
        if d["durum"] == "aday":
            son += " En iyi olduğu söylenemez." if geri else " En ucuz olduğu söylenemez."
    elif d["durum"].startswith("yok_"):
        son = "hedefi tutan değer kalmaz." if geri else "hedefi tutan plan kalmaz."
    else:
        son = "karar verilemez."
    return _metin(bas + son)


def _bilgi(ham, m, a):
    b = ham["bilgi"]
    if b is None:
        return []
    if b["deger"] is None:
        soz = "Bilginin değeri hesaplanamadı."
    else:
        konu = yol_sozu(m, a["bilgi"]["yol"], a)
        deger = _yaz(b["deger"])
        bas = f"{konu} önceden bilinse beklenen toplam maliyet "
        tutar = f"{deger} {a['para']}"
        if ham["belirli"]:
            soz = f"{bas}{tutar} azalır; bu bilgiye bundan çok ödemeyin."
        elif b["aralik"] is None:
            soz = f"{bas}yaklaşık {tutar} azalır, üst sınırı hesaplanamadı."
        else:
            alt, ust = map(_yaz, b["aralik"])
            ek = "Aralık hesabın belirsizliğini gösterir, ödenecek tutar değildir."
            if deger == "0":
                soz = (f"{konu} önceden bilinse beklenen toplam maliyette azalma görülmedi "
                       f"(yaklaşık 0 {a['para']}, aralık {alt} ile {ust}). {ek}")
            else:
                soz = f"{bas}yaklaşık {tutar} azalır (aralık {alt} ile {ust}). {ek}"
    return [_metin(soz), "Bu hesap hedeflere değil, bekleme ya da kayıp başına yazdığınız maliyete bakar."]


def cumle_bolumleri(ham, m, a):
    s = ham["sonuc"]
    planlar = {p["no"]: p for p in ham["planlar"]}
    ek = []
    if s["es"]:
        ek.append(_metin(f"Aynı maliyetle hedefi tutan {len(s['es'])} plan daha var."))
    return {"cevap": _cevap(s, planlar, m, a), "ek": ek,
            "duyarlilik": [_duyar(d, s["plan"], planlar, m, a) for d in ham["duyarlilik"]],
            "bilgi": _bilgi(ham, m, a)}


def cumleler(ham, m, a):
    b = cumle_bolumleri(ham, m, a)
    return [b["cevap"], *b["ek"], *b["duyarlilik"], *b["bilgi"]]


def _hedef(h):
    soz = _yaz(h["ort"])
    if h["aralik"] is not None:
        alt, ust = h["aralik"]
        soz += f" ({_yaz(alt)} – {'∞' if ust is None else _yaz(ust)})"
    return _metin(soz)


def _birim(ad):
    if ad in ("bekleme_ort", "bekleme_en_uzun", "sistem_ort", "son_bitis"):
        return "dakika"
    if ad in ("asan_pay", "red_pay", "terk_pay", "doluluk"):
        return "oran"
    return "adet" if ad == "kaynak_adedi" else "iş"


def _hedef_baslik(i, h):
    o = h["olcu"]
    sinir, iyi = ("en çok", "düşük") if h["sinir"] == "en_cok" else ("en az", "yüksek")
    return _metin(
        f"{i}. hedef: {dil._olcu_sozu(o)} ({_birim(o['ad'])}), "
        f"{sinir} {dil._kisit_degeri(o, h['deger'])}, hedef için {iyi} olan iyi"
    )


def _pareto(ham, m, a):
    sinir = set(ham["pareto"] or ())
    if not sinir:
        return None
    pr = a["pareto"]
    o = pr["olcu"]
    birim = _birim(o["ad"])
    hedef_ek = "".join(
        f", hedef {'en çok' if h['sinir'] == 'en_cok' else 'en az'} {dil._kisit_degeri(o, h['deger'])}"
        for h in a["hedefler"] if h["olcu"] == o
    )
    iyi = "düşük" if pr["yon"] == "kucult" else "yüksek"
    olcu_baslik = _metin(f"{dil._olcu_sozu(o)} ({birim}){hedef_ek}, Pareto kıyasında {iyi} olan iyi")
    baslik = "Pareto sınırı" + ("" if ham["belirli"] else " (ortalamalara göre)")
    sutun = ["No", f"Maliyet ({a['para']})", olcu_baslik, "Pareto sınırında"]
    secilen = ham["sonuc"]["plan"]
    noktalar, secili_var, fazla_tekrar = [], False, False
    r = m["tekrar"]
    for p in ham["planlar"]:
        if p["pareto_ort"] is None:
            continue
        x, y = yuvarla(p["maliyet"]), yuvarla(p["pareto_ort"])
        no, sinirda = _metin(p["no"]), p["no"] in sinir
        secili = secilen is not None and p["no"] == secilen
        secili_var |= secili
        fazla_tekrar |= p["tekrar"] > r
        satir = [no, _metin(_yaz(x)), _metin(_yaz(y)), "Evet" if sinirda else "Hayır"]
        noktalar.append({"x": x, "y": y, "sinir": sinirda, "secili": secili,
                         "etiket": no if sinirda or secili else None, "satir": satir})
    eksen = []
    for alan, ad in (("x", sutun[1]), ("y", f"{dil.OLCULER[o['ad']]} ({birim})")):
        z = [n[alan] for n in noktalar]
        aralik = _yaz(min(z)) if min(z) == max(z) else f"{_yaz(min(z))} – {_yaz(max(z))}"
        eksen.append(_metin(f"{ad} · {aralik}"))
    notlar = []
    if secili_var:
        rol = "aday" if ham["sonuc"]["durum"] == "aday" else "önerilen"
        notlar.append(f"Halkalı nokta {rol} plandır (No {secilen}).")
    if not ham["belirli"] and fazla_tekrar:
        notlar.append(
            f"Pareto ortalamaları her planın ilk {r} tekrarından hesaplanır. "
            "Üstteki tabloda daha çok tekrar denenen planların ortalaması bu yüzden farklı görünebilir."
        )
    return {"baslik": baslik, "sutun": sutun, "noktalar": noktalar, "eksen": eksen,
            "secilen": secilen if secili_var else None,
            "not": _metin(" ".join(notlar)) if notlar else None}


def veri(ham, m, a, okuma):
    sutun = ["No", "Kararlar", f"Maliyet ({a['para']})", "Hüküm", "Tekrar",
             *(_hedef_baslik(i, h) for i, h in enumerate(a["hedefler"], 1))]
    satirlar = []
    for p in ham["planlar"]:
        satirlar.append([_metin(p["no"]), plan_sozu(p["deger"], m, a),
                         _metin(_yaz(p["maliyet"])), _HUKUM[p["hukum"]], _metin(p["tekrar"]),
                         *(_hedef(h) for h in p["hedefler"])])
    if isinstance(okuma, str):
        okuma = [okuma]
    return {"baslik": "Arama sonucu", "bolumler": cumle_bolumleri(ham, m, a),
            "sutun": sutun, "satirlar": satirlar, "secilen": ham["sonuc"]["plan"],
            "pareto": _pareto(ham, m, a), "duyarlilik_baslik": "Duyarlılık",
            "bilgi_baslik": "Bilginin değeri", "okuma_baslik": "Model ve arama",
            "okuma": [_metin(s) for s in okuma if "tohum" not in s.casefold()], "sinir": SINIR}


def _tablo(sutun, satirlar, ana=False, secilen=None):
    kimlik = ' id="planlar"' if ana else ""
    bas = "".join(f'<th scope="col">{escape(s)}</th>' for s in sutun)
    html = [f'<div class="kutu" tabindex="0"><table{kimlik}><thead><tr>{bas}</tr></thead><tbody>']
    for satir in satirlar:
        sinif = ' class="secilen"' if secilen is not None and satir[0] == str(secilen) else ""
        html.append(f"<tr{sinif}>" + "".join(f"<td>{escape(s)}</td>" for s in satir) + "</tr>")
    return "".join(html) + "</tbody></table></div>"


def _svg(p):
    noktalar = p["noktalar"]
    def olcek(alan, bas, son):
        z = [n[alan] for n in noktalar]
        alt, ust = min(z), max(z)
        if alt == ust:
            return lambda n: (bas + son) / 2
        return lambda n: bas + (son - bas) * ((n[alan] - alt) / (ust - alt))

    yatay, dikey = olcek("x", 80, 824), olcek("y", 488, 40)
    xad, yad = map(escape, p["eksen"])
    html = [f'<div class="grafik"><svg id="pareto" viewBox="0 0 880 560" role="img" aria-label="{escape(p["baslik"])}">',
            '<path d="M58 20V510H852" fill="none" stroke="#34495e" stroke-width="2"/>',
            f'<text x="455" y="544">{xad}</text>',
            f'<text transform="translate(23 265) rotate(-90)">{yad}</text>']
    bos = [(x, y) for x in range(76, 855, 34) for y in range(18, 507, 20)]
    etiketler, dolu = [], []
    for n in sorted(noktalar, key=lambda v: (v["secili"], v["sinir"])):
        x, y = yatay(n), dikey(n)
        renk = "#075b51" if n["sinir"] else "none"
        html.append(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="5" fill="{renk}" stroke="#075b51" stroke-width="2"/>')
        if n["secili"]:
            html.append(f'<circle class="secili" cx="{x:.3f}" cy="{y:.3f}" r="10" fill="none" stroke="#b42318" stroke-width="3"/>')
        etiket = n["etiket"]
        if etiket is not None:
            yer = [(x, y - 13), *bos]  # Önce noktanın tam üstü, doluysa en yakın boş yer.
            yer = [t for t in yer if all(abs(t[0] - u) >= 34 or abs(t[1] - v) >= 20 for u, v in dolu)] or yer
            u, v = min(yer, key=lambda t: (t[0] - x) ** 2 + (t[1] - y + 13) ** 2)
            dolu.append((u, v))
            etiketler.append(f'<text class="no" x="{u:.1f}" y="{v:.1f}">{escape(etiket)}</text>')
    return "".join(html + etiketler) + "</svg></div>"


_STIL = """
*{box-sizing:border-box}body{margin:0;background:#f2f5f6;color:#172d40;font:1rem/1.55 system-ui,sans-serif}
main{max-width:76rem;margin:auto;padding:clamp(12px,3vw,36px);overflow-wrap:anywhere}
h1{margin:0;padding:clamp(14px,2.5vw,28px);background:#fff;border-left:5px solid #075b51;
font-size:clamp(1.15rem,2.25vw,2rem);line-height:1.35;letter-spacing:-.015em}
h2,summary{font-size:1.1rem;font-weight:700}h2{margin:1.5rem 0 .6rem}
p{margin:.65rem 0}#ek{font-weight:600}.kutu,.grafik{overflow-x:auto;max-width:100%;background:#fff;margin:1rem 0}
.kutu{max-height:36rem;border:1px solid #b9c9cd}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
th,td{padding:.7rem .9rem;text-align:left;vertical-align:top;border-bottom:1px solid #cedadd;white-space:nowrap}
th{position:sticky;top:0;background:#203e50;color:#fff;white-space:normal;overflow-wrap:break-word;min-width:4.5rem}
#planlar th:nth-child(n+6),table:not(#planlar) th:nth-child(3){min-width:14rem}
#planlar td:nth-child(2){white-space:normal;min-width:15rem}
.secilen{background:#d8f0e9;color:#073f39;font-weight:700}.secilen td:first-child{border-left:5px solid #075b51}
svg{display:block;width:100%;min-width:48rem;max-width:64rem;margin:auto;background:#fff}
svg text{fill:#172d40;text-anchor:middle;font:15px system-ui,sans-serif}
svg .no{font-weight:700;paint-order:stroke;stroke:#fff;stroke-width:3px}
details,#sinir{margin-top:1.4rem;padding:1rem;background:#fff}summary{cursor:pointer}
#sinir{background:#e0e9ef;color:#172d40;border-left:4px solid #34495e}
@media(max-width:480px){h1{font-size:1.15rem}th,td{padding:.6rem}h2,summary{font-size:1.05rem}}
"""


def sayfa_kur(v):
    def paragraflar(liste):
        return "".join(f"<p>{escape(s)}</p>" for s in liste)

    b = v["bolumler"]
    html = ['<!doctype html><html lang="tr"><head><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width,initial-scale=1">',
            """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">""",
            f'<title>{escape(v["baslik"])}</title><style>{_STIL}</style></head><body><main>',
            f'<h1 id="cevap">{escape(b["cevap"])}</h1><div id="ek">{paragraflar(b["ek"])}</div>',
            _tablo(v["sutun"], v["satirlar"], True, v["secilen"])]
    p = v["pareto"]
    if p:
        html.append(f'<h2>{escape(p["baslik"])}</h2>')
        if p["not"]:
            html.append(f'<p id="pareto-not">{escape(p["not"])}</p>')
        html.extend([_svg(p), _tablo(p["sutun"], (n["satir"] for n in p["noktalar"]), secilen=p["secilen"])])
    for ad in ("duyarlilik", "bilgi"):
        bas = f'<h2>{escape(v[ad + "_baslik"])}</h2>' if b[ad] else ""
        html.append(f'<section id="{ad}">{bas}{paragraflar(b[ad])}</section>')
    html.extend([f'<details id="okuma"><summary>{escape(v["okuma_baslik"])}</summary>',
                 paragraflar(v["okuma"]), "</details>",
                 f'<footer id="sinir">{escape(v["sinir"])}</footer></main></body></html>'])
    return "".join(html)


def sayfa(ham, m, a, okuma):
    return sayfa_kur(veri(ham, m, a, okuma))

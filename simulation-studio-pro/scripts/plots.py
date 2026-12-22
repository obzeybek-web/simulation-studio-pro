"""V2 · Sabit, tekrar üretilebilir grafik kontrol takımı."""
import json
from math import exp, log
from statistics import linear_regression
if __package__:
    from . import horizon
else:
    import horizon


def _samples(result=None):
    specs = {}

    def put(code, title, columns, rows, note):
        key = "129" if code == 0 else f"149.{code}"
        spec = dict(title=title, cols=columns.split("|"), rows=rows, note=note)
        spec["source"] = json.dumps([key, title, spec["cols"], rows, note], ensure_ascii=False, allow_nan=False)
        specs[key] = spec

    p = horizon.plan(horizon.oku()) if result is None else result
    origin = "five.json" if result is None else "Yerel girdi " + p["girdi_sha256"][:16]
    rows = []
    for s in p["secenekler"]:
        y = s["yillar"]
        margin = min(float(a["butce_tl"])-float(a["yil_basi_tl"]) for a in y)
        gap = min(a["azami_acik"]-a["acik"] for a in y)
        rows.append([s["ad"], float(s["maliyet_tl"]), float(s["net_fark_tl"]),
                     margin, gap, "Uygun" if s["uygun"] else "İhlal"])
    put(0, "Yatırım · Bugünkü maliyet",
        "Plan|Maliyet TL|Baza göre kazanç TL|Bütçe payı TL|Hizmet payı iş|Durum", rows,
        f'{origin} · {p["fiyat_yili"]} TL, yıllık reel %{p["iskonto_bp"]/100:g} iskonto. '
        'Beş yılın en düşük bütçe ve hizmet paylarından biri sıfırın altındaysa turuncu. '
        'Paylar yıllık tavan eksi peşin harcama veya karşılanamayan iş.')
    put(1, "Sankey · Tek havuz", "Kaynak|Hedef|İş",
        [["A","Havuz",65],["B","Havuz",35],["Havuz","C",40],["Havuz","D",60]],
        "Soldan sağa 100 iş. Giriş ve çıkış aynı işleri sayar.")
    for k, title in [(2,"Sunburst"),(3,"Treemap")]:
        put(k, title+" · İş dağılımı", "Grup|Alt grup|İş",
            [["A","A1",35],["A","A2",25],["B","B1",15],["B","B2",25]],
            "A grubunda 60, B grubunda 40 iş. Alt gruplar ayrık.")
    put(6,"Waterfall · Stok", "Adım|Adet",
        [["İlk",50],["Alım",30],["Çıkış",-40],["İade",10],["Son",50]],
        "İlk stok ve üç değişim son stoku verir.")
    t = [2,4,6,7,9,11,14,18,20,26]
    x = [log(i) for i in t]
    y = [log(-log(1-(i+.7)/(len(t)+.4))) for i in range(len(t))]
    b, a = linear_regression(x,y)
    scale = exp(-a/b)
    fit = [[v,round(1-exp(-exp(u)),5),round(1-exp(-(v/scale)**b),5)] for v,u in zip(t,y)]
    error = max(abs(r[1]-r[2]) for r in fit)
    put(8,"Weibull · Birikimli olasılık", "Ömür sa|Sıra F|Model F", fit,
        f"Sansür yok. Log doğrusu β {b:.3f}, η {scale:.2f} sa. Noktalarda en büyük fark {error:.3f}. "
        "Çizgi model, noktalar sıra. Uyum tanısal.")
    km, survival = [], 1
    for i,v in enumerate(t):
        risk = len(t)-i
        event = int(i not in (2,5,9))
        survival *= 1-event/risk
        km.append([v,risk,event,1-event,round(survival,5)])
    put(9,"Kaplan–Meier · Sağkalım", "Saat|Riskte|Olay|Sansür|S",km,
        "Sağdan sansür turuncu. Risk kümesi olayın hemen öncesinde sayılır.")
    put(10,"Radar · Performans", "Ölçüt|Puan",
        [["Hız",80],["Kalite",95],["Erişim",70],["Esneklik",55],["Uyum",75]],
        "0–100 puan. Dışa doğru iyileşir, ters gösterge yok.")
    for k, title in [(11,"Box Plot"),(12,"Violin Plot")]:
        put(k,title+" · Süre", "Kayıt|Süre dk",
            [[i+1,v] for i,v in enumerate([2,4,5,5,6,7,7,8,10,13,14,16,18])],
            "13 örnek. " + ("Çeyrekler doğrusal, bıyıklar en küçük ve en büyük değer."
                            if k==11 else "Gauss yoğunluğu, bant genişliği 2 dk. Negatif kuyruk gösterilmez."))
    put(13,"Tornado · Gider", "Girdi|Baz TL|−%10 TL|+%10 TL",
        [["Ücret",1000,940,1060],["Enerji",1000,970,1030],["Kira",1000,990,1010]],
        "Tek tek ±%10 değişim. Baz gider 1.000 TL. Paylar %60, %30 ve %10.")
    put(14,"Fan Chart · Talep", "Ay|P10 iş|P25|P50|P75|P90",
        [[i,50-i,50+i,50+3*i,50+5*i,50+7*i] for i in range(1,7)],
        "6 aylık örnek. Dış bant nominal %80, iç bant %50. Gerçekleşen kapsama sınanmadı.")
    put(16,"Control Chart · Süre", "Sıra|Süre dk",
        [[i+1,v] for i,v in enumerate([10,9,12,10,11,8,9,14,12,10])],
        "Varsayılan süreç ortalaması 10 dk, σ 1 dk. ±3σ dışı özel neden sinyali, tanı gerektirir.")
    pts = [[3,9],[4,6],[5,8],[6,4],[7,5],[9,3]]
    put(17,"Pareto Frontier · İki amaç", "Enerji kWh|Süre dk|Durum",
        [[x,y,"Baskılanan" if any(u<=x and v<=y and (u<x or v<y) for u,v in pts)
          else "Sınır"] for x,y in pts], "İki eksende de azı iyi. Çizgi yalnız adaylar arasında görsel bağ.")
    put(18,"Harita · Koordinat ağı", "Boylam °D|Enlem °K|Nokta",
        [[27,38,"A"],[31,39,"B"],[33,37,"C"],[37,40,"D"]],
        "Kurgusal noktalar. Eş uzaklıklı silindirik izdüşüm, özgün ızgara, dış katman yok. Mesafe ölçülmez.")
    put(19,"3B · Yükseklik", "X m|Y m|Z m",
        [[i,j,1+(i*j+i)%4] for i in range(1,5) for j in range(1,5)],
        "Yatay açı değişir. Z ≥ 3 m yeşil, altı mavi. Örtüşen noktalar tabloda seçilir.")
    put(20,"Özel · Hedef aralığı", "Hat|Gerçek iş|Hedef iş",
        [["A",42,60],["B",63,55],["C",50,70],["D",80,75]],
        "Dolu nokta gerçekleşen, boş nokta hedef. Hat başına iki iş sayısını karşılaştırın.")
    return specs


def validate(key, spec):
    """Yalnız bu sürümün özgün, kaynakla birebir eşleşen kontrol verisini kabul et."""
    expected = _samples().get(key)
    if not expected or not _same(spec, expected):
        raise ValueError("Grafik türü, birim veya değer kaynakla uyuşmuyor.")
    return True


def _same(a, b):
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_same(a[k],v) for k,v in b.items())
    if isinstance(a, list):
        return len(a)==len(b) and all(_same(x,y) for x,y in zip(a,b))
    return a == b


def bundle(result=None):
    return _samples(result)


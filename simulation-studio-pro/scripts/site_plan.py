"""Y3. Finite capacity-envelope experiment on a synthetic site, not dispatch."""
from datetime import date, timedelta
from hashlib import sha256
from itertools import combinations
import json
from horizon import takvim, bugun, gerekli as check

LABELS = {
    "hat": "Ana bakım hattı", "diger_hat": "Destek hattı", "torna": "Tekerlek tornası",
    "yikama": "Yıkama", "kopru": "Döner köprü", "manevra": "Manevra",
    "vardiya": "Vardiya", "ekip": "Yetkili ekip", "ambar": "Ambar",
    "parca": "Kritik parça", "bakim": "Bakım türü", "ariza": "Arıza giderimi",
    "sure": "Süre bütçesi", "serbest": "Test ve serbest bırakma", "transfer": "Transfer"
}
VECTORS = "gorev bakim ariza butce kademe".split()
NUMBERS = ("toplam sinir ortak_gun devre ekip_gider isletme bakim_gider kademe_gider "
           "durus kayip kalinti_yuzde iskonto_bp fiyat_yili").split()


def digest(obj):
    return sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False,
                             separators=(",", ":")).encode()).hexdigest()


def require_number(x, low=0, high=10**8):
    check(type(x) is int and low <= x <= high, "Aralık dışı veya eksik birim.")


def validate(d):
    check(type(d) is dict and set(d) == set(NUMBERS + VECTORS + [
        "sema","kaynak","baslangic","para","filo","kaynaklar"]), "Alanlar uyuşmuyor.")
    check((d["sema"],d["kaynak"],d["para"]) == ("saha-1","sentetik","TL"), "Sentetik TL gerekli.")
    for k in NUMBERS:
        require_number(d[k])
    require_number(d["fiyat_yili"], 2000, 2090)
    check(d["baslangic"] == str(d["fiyat_yili"])+"-01-01", "Fiyat yılı veya başlangıç hatalı.")
    require_number(d["iskonto_bp"], 0, 5000)
    require_number(d["devre"], 1, 3)
    require_number(d["ortak_gun"], 0, 365)
    require_number(d["kalinti_yuzde"], 0, 100)
    for key in VECTORS:
        seq = d[key]
        check(type(seq) is list and len(seq) == (2 if key=="kademe" else 5), "Dönem eksik.")
        for x in seq:
            require_number(x, int(key=="kademe"), 10**8 if key in ("kademe","butce") else 10000)
    for key, fields in (("filo",["L1","L2","L3","L4","L5","D1"]), ("kaynaklar",LABELS)):
        check(type(d[key]) is dict and set(d[key])==set(fields), "Envanter eksik.")
        for x in d[key].values():
            require_number(x, 0, 10000)
    check(sum(d["filo"].values()) == d["toplam"] > d["filo"]["D1"], "Filo toplamı hatalı.")


def capacity(d, level, moved):
    resources = d["kaynaklar"].copy()
    resources["hat"] += 2 * level
    resources["ekip"] += 2 * (int(moved) + int(level == 2))
    return resources


def loss(need, cap, days, shock):
    return (days-shock)*max(0,need-cap) + shock*max(0,need-max(0,cap-1))


def loads(d):
    return [sum(t) for t in zip(d["gorev"],d["bakim"],d["ariza"],strict=True)]


def windows(d):
    # Independent daily enumeration before evaluating any five-year path.
    a = date.fromisoformat(d["baslangic"])
    cap = min(d["kaynaklar"].values())
    n = loads(d)[0]
    result = []
    for length in (30,90,365):
        for case, shock in (("normal",0),("ortak",min(length,d["ortak_gun"]))):
            miss = sum(max(0,n-max(0,cap-int(t<shock))) for t in range(length))
            check(miss == loss(n,cap,length,shock), "T13 farkı.")
            result.append(dict(gun=length, yol=case, bitis=str(a+timedelta(days=length-1)),
                               talep=length*n, karsilanan=length*n-miss, acik=miss))
    return result


def fleet(d, i):
    # Linear absolute additions. Round the total once, halves upward.
    base = d["toplam"] - d["filo"]["D1"]
    return (base*(100+6*i)+50)//100


def options(d):
    years = range(1,6-d["devre"])
    for moved in (False,True):
        for count in (0,1,2):
            for orders in combinations(years,count):
                yield moved,orders


def simulate(d, periods, moved, orders):
    name = ("D" if moved else "Y") + "".join(map(str,orders))
    rows, cash = [], []
    for i, ((start,end), need) in enumerate(zip(periods,loads(d)),1):
        days = (end-start).days
        n = sum(t+d["devre"]<=i for t in orders)
        inv = d["kademe"][orders.index(i)] if i in orders else 0
        r = capacity(d,n,moved)
        cap = min(r.values())
        normal = loss(need,cap,days,0)
        common = loss(need,cap,days,d["ortak_gun"])
        fixed = d["isletme"] + n*d["kademe_gider"] + moved*d["ekip_gider"]
        # Annual capex is at start. Ordinary, planned outage & shortage costs are disjoint.
        downtime = d["durus"] if i-d["devre"] in orders else 0
        residual = sum(d["kademe"][:n])*d["kalinti_yuzde"] if i==5 else 0
        penalty = (normal+common)*d["kayip"]*50
        net = 100*(fixed+d["bakim_gider"]+downtime)+penalty-residual
        cash.append((inv*100,net))
        rows.append(dict(yil=start.year,gun=days,loko=fleet(d,i),diger=d["filo"]["D1"],
                         talep=need,kapasite=cap,dar=[k for k,v in r.items() if v==cap],
                         kademe=n,yatirim=inv,butce=d["butce"][i-1],
                         normal=normal,ortak=common,isletme=fixed,bakim=d["bakim_gider"],
                         durus=downtime,kayip_kr=penalty,kalinti_kr=residual,net_kr=net,
                         butce_ok=inv<=d["butce"][i-1],hizmet_ok=common<=d["sinir"]))
    ok=all(t["hizmet_ok"] and t["butce_ok"] for t in rows)
    return dict(kod=name,dagitim=moved,siparis=list(orders),yillar=rows,uygun=ok),cash


def calculate(d):
    validate(d)
    proof=windows(d)
    periods=takvim(date.fromisoformat(d["baslangic"]))
    plans, costs, sensitivity = {}, {}, {}
    for moved,orders in options(d):
        row,cash=simulate(d,periods,moved,orders)
        key=row["kod"]
        plans[key]=row
        for rate in sorted({0,d["iskonto_bp"],1000,2000}):
            sensitivity.setdefault(rate,{})[key]=sum(bugun(cash,rate))
        costs[key]=sensitivity[d["iskonto_bp"]][key]
        row["npv_kr"]=round(costs[key])
    def ranking(values):
        return sorted((k for k,v in plans.items() if v["uygun"]),key=lambda x:(values[x],x))
    rank=ranking(costs)
    best=rank[0] if rank else None
    pivot=rank[1] if len(rank)>1 else None
    threshold=None
    if best:
        threshold=dict(ilk_gecis_kr=int(costs[pivot]-costs[best])+1 if pivot else None,
                       ek_maliyet_kr=round(costs[pivot]-costs[best]) if pivot else None,
                       asgari_limit=max(t["ortak"] for t in plans[best]["yillar"]),
                       yatirimsiz_limit=max(t["ortak"] for t in plans["Y"]["yillar"]))
    # Each normalized resource is independently withdrawn, all other capacities fixed.
    resources=d["kaynaklar"]
    probe=max(loads(d))
    out=[]
    for k,v in resources.items():
        cut=resources.copy()
        cut[k]=0
        out.append(dict(kod=k,ad=LABELS[k],kapasite=v,tek_basina=min(probe,v),
                        devre_disi=min(probe,min(cut.values()))))
    return dict(planlar=plans,sira=rank,en_iyi=best,alternatif=pivot,
                esit=[k for k in rank if costs[k]==costs[best]],esik=threshold,
                duyarlilik=[dict(bp=bp,secim=ranking(values)[0] if rank else None,
                            npv_kr=round(min(values[k] for k in rank)) if rank else None)
                            for bp,values in sorted(sensitivity.items())],
                pencereler=proof,kaynak_testi=out,baslangic_loko=fleet(d,0),saha_onayi=False)

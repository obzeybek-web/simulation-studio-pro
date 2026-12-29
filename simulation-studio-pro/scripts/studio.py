"""Simulation Studio Pro | Yerel görev, kaynak ve rezervasyon deneyleri."""
import os
import sys

if __name__=="__main__":  # Aşağıdaki içe aktarmalar sürerken gelen Ctrl+C iz yazmasın. Yalnız kod yazılır, iki kipte de geçerlidir.
    sys.excepthook=lambda tur,hata,iz: (sys.stderr.write("SSP-KOMUT-KESILDI\n"),sys.stderr.flush(),os._exit(130)) if tur is KeyboardInterrupt else sys.__excepthook__(tur,hata,iz)

import argparse
import copy
import hashlib
import itertools
import json
import math
import random
import re
import secrets
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import NormalDist

import engine
import kapi
import onay
import operations
import routing
import reader
from reader import check

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
VERSION = "0.3.0"
KALKAN = ("--onay", "--onay-iste", "--onay-kodu", "--karar")  # Onay komut satırından verilmez.
TUR = dict(zip(reader.COLUMNS, ("kategori", "kimlik", "saat", "saat", "sure", "metin", "sure", "saat")))
YEREL = ("rapor.yerel.html", "deney.yerel.json", "olaylar.yerel.jsonl", "karar.yerel.json")  # Ham kimlik yalnız bu dosyalarda kalır.
PAYLASIM = "paylasim.html"


def dump(d):
    return json.dumps(d, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(path):
    return sha(path.read_bytes())


def engine_key():
    return sha((digest(Path(__file__)) + digest(Path(engine.__file__)) +
                digest(Path(reader.__file__)) + digest(Path(operations.__file__)) +
                digest(Path(routing.__file__)) + digest(routing.GUIDE) + sys.version).encode())


def render(data):
    # Substitute the data last. Escape HTML parser delimiters even inside strings.
    template = (ASSETS / "report.html").read_text(encoding="utf8")
    vendor = (ASSETS / "three.min.js").read_text(encoding="utf8")
    source = (ASSETS / "scene.js").read_text(encoding="utf8")
    info = (ASSETS / "LICENSE-three.txt").read_text(encoding="utf8")
    safe = dump(data).replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    return (template.replace("/*VENDOR*/", "/*"+info+"*/\n"+vendor)
            .replace("/*SCENE*/", source).replace("@@RESULT@@",safe))


def validate_pair(m, scenes):
    """Check assignments from emitted events, without invoking matching code."""
    tasks={t["id"]:t for t in m["tasks"]}
    transfer={r["id"]:r["transfer"] for r in m["resources"]}
    check(len(scenes) == 2, "Sahne çifti bekleniyor.")
    for scene in scenes:
        available={k:v+transfer[k] for k,v in scene["ready"].items()}
        left=set(tasks)
        last=-1
        for e in scene["events"]:
            t=tasks[e["task"]]
            check(t["id"] in left and e["at"] == t["at"] >= last and t["row"] == e["row"]
                  and e["end"] == e["at"] + t["duration"], "Olay izi uyuşmadı.")
            left.remove(t["id"])
            last=e["at"]
            k=e["resource"]
            if k is not None:
                check(k in t["eligible"] and k in scene.get("reserved", available)
                      and available[k] <= last, "Kaynak kullanım hatası.")
                available[k]=e["end"]+transfer[k]
        check(not left and scene["missed"]==sum(e["resource"] is None for e in scene["events"]),
              "Açık sayısı uyuşmadı.")


def check_days(model, report):
    """Cross-check both boundary traces and the selected candidate's daily ledger."""
    from collections import Counter
    if model.get("reserve"):
        return
    stats = report["stats"]
    rows = stats["daily"]
    n = stats["trials"]
    late = report["late_scenarios"]
    check(bool(late) == (n >= 2 and stats["uncertain"]), "Geç sınır kaydı uyuşmadı.")
    if late:
        validate_pair(model, late)
    origin = datetime.fromisoformat(model["origin"]).date()
    counts = Counter(t["at"] // 1440 for t in model["tasks"])
    check([r["day"] for r in rows] == sorted(counts), "Takvim eksik veya yinelenmiş.")
    for row in rows:
        day = row["day"]
        check(row["tasks"] == counts[day] and
              row["date"] == (origin + timedelta(days=day)).isoformat(), "Takvim tarihi veya görev adedi hatalı.")
    chosen = stats.get("chosen_index")
    if chosen is None:
        chosen = next(i for i, c in enumerate(stats["candidates"]) if c["target"] == stats["selected"])
    policy=stats["candidates"][chosen]
    check(policy["target"] == stats["selected"] and policy.get("shift", stats["shift"]) == stats["shift"],
          "Seçili müdahale günlük kayıtla tutarsız.")
    for i, (name, column) in enumerate((("base", 0), ("policy", chosen))):
        first = report["scenarios"][i]
        last = late[i] if late else first
        def losses(s):
            return Counter(e["at"] // 1440 for e in s["events"] if e["resource"] is None)
        early_count, late_count = losses(first), losses(last)
        for row in rows:
            day, r = row["day"], row[name]
            ends = [early_count[day]]
            if n >= 2:
                ends.append(late_count[day])
            check(r["early"] == ends[0] and r["late"] == (ends[1] if n >= 2 else None)
                  and 0 <= r["sample_hits"] <= max(0, n-2)
                  and r["sample_hits"] <= r["sample_total"] <= row["tasks"] * r["sample_hits"]
                  and r["hits"] == r["sample_hits"] + sum(x > 0 for x in ends)
                  and r["total"] == r["sample_total"] + sum(ends), "Günlük açıklarla olaylar uyuşmadı.")
        check(sum(r[name]["total"] for r in rows) == sum(r[column] for r in stats["records"]),
              "Takvim ve tarama toplamları farklı.")


def validate_result(m, report):
    validate_pair(m, report["scenarios"])
    check_days(m, report)


def yerlesik(ad, iz):
    """Paketin kilidindeki değişmemiş örnek mi. Karma tutmazsa dosya kullanıcı dosyası sayılır."""
    return dict(file=ad, sha256=iz) in json.loads((ROOT/"references"/"lock.json").read_bytes())["files"]


def sutunlar(path, raw, model):
    """Döner: sayfa adı, satır sayısı ve pencerede görünen (başlık, tür, dolu hücre) listesi."""
    ext = path.suffix.lower()
    if "jobs" in model:
        n = len(model["jobs"])
        return "", n, [("kimlik","kimlik",n), ("geliş","saat",n), ("süre","sure",n), ("uygun","metin",n),
                       ("vardiya","metin",len(model["shifts"]))]
    if ext == ".json":
        data = reader.json_oku(raw)
        rows = data["resources"]+data["tasks"]
        fields = dict(kimlik=("id",), zaman=("ready","at"), son=("latest",), süre=("duration",), uygun=("eligible",),
                      geçiş=("transfer",), bilgi=("known",))
        cols = [(ad, TUR[ad], sum(r.get(k) is not None for r in rows for k in keys)) for ad,keys in fields.items()]
        return "", len(rows), cols+[("rezervasyon","metin",1)]*(data.get("reserve") is not None)
    header, *rows = [cells for _,cells in (reader.workbook if ext == ".xlsx" else reader.csv_rows)(raw)]
    cols = [(ad, TUR[tur], sum(len(r) > i and r[i].strip() != "" for r in rows))
            for i,(ad,tur) in enumerate(zip(header, reader.canonical(header)))]
    return reader.sheet_name(raw) if ext == ".xlsx" else "", len(model["resources"])+len(model["tasks"]), cols


def yerel_klasor():
    return Path("deneyler")/f"yerel-{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}"


def taslak(args, path, raw, model, iz):
    """Onay penceresinin içeriği. Ham başlık, dosya ve sayfa adı taşır, ekrana veya dosyaya yazılmaz."""
    sayfa, n, cols = sutunlar(path, raw, model)
    return dict(komut=args.action, izler=[iz], yerel_sabit=args.local, yerel_klasor=str(args.out or yerel_klasor()), goster_ek=["kaynak","gorev"],
                tablolar=[dict(ad="T1", dosya=1, dosya_adi=path.name, sayfa=1, sayfa_adi=sayfa, satir=n,
                               sutunlar=[dict(yer=f"T1:{i}", baslik=ad, rol=None, tur=tur, birim="dk" if tur=="sure" else None,
                                              dolu=dolu, kisisel=False, supheli=0, secenekler=[], belirsiz=None,
                                              belirsiz_secenekler=[], goster=False) for i,(ad,tur,dolu) in enumerate(cols,1)])])


def uyari_kodlari(args, model):
    """Çıkışa yazılabilen uyarılar. Kimlik yerine satır numarası taşır, ham uyarı metni yalnız yerel kayıtta kalır."""
    satir = {r["id"]:r["row"] for r in model["resources"]}
    return ([f"SSP-UYARI-ARALIK · {r['row']}. satırda hazır olma saati eksik. Aralık kullanıcı varsayımı."
             for r in model["resources"] if r.get("inferred")] +
            [f"SSP-UYARI-HAZIR · {satir[k]}. satırda hazır olma varsayımı değiştirildi." for k,_,_ in args.ready or [] if k in satir])


def get_model(args, model, warnings):
    """Kullanıcının --hazir varsayımlarını modele işler."""
    if args.ready:
        check(not model.get("reserve"), "Rezervasyon için worlds alanını düzenleyin.")
        for name,start,end in args.ready:
            match=next((r for r in model["resources"] if r["id"]==name),None)
            check(match is not None,"Bilinmeyen kaynak.")
            a,b=reader.minutes(start),reader.minutes(end)
            check(0 <= a <= b <= 10**7, "Aralık ters veya sınır dışında.")
            match.update(ready=a,latest=b,inferred=a!=b)
            warnings.append(f"{name} için hazır olma varsayımı değiştirildi.")
    engine.validate(model)
    return model, warnings


def sec(d, alanlar):
    """Beyaz liste. Adı yazılmayan alan geçmez."""
    return {k:d[k] for k in alanlar.split() if k in d}


def takma_ad(h, yanit):
    """Bu koşunun takma adları. Yerleşik örnekte kimlikler görünür, rezervasyonun A, B ve A+B adları sabittir."""
    m=h["model"]
    goster={"kaynak","gorev"} if h["yerlesik"] else set((yanit or {}).get("goster",()))
    if "jobs" in m:
        return kapi.Takma("kuyruk",m["shifts"],[j["id"] for j in m["jobs"]],goster)
    gorevler=[t["id"] for t in m["tasks"]]
    if m.get("reserve"):
        return kapi.Takma(m["kind"],("A","B","A+B"),gorevler,goster|{"kaynak"})
    return kapi.Takma(m["kind"],[r["id"] for r in m["resources"]],gorevler,goster)


def gizli(h, yanit=None):
    """kapi.son için ham metinler: takma adla yazılan kimlikler, başlık, amaç, not, dosya ve klasör adları."""
    if h["yerlesik"]:
        return []
    args,m=h["args"],h.get("model")
    adlar=[args.goal,args.note]
    for p in (h.get("path"),args.out,args.folder,args.checkpoint):
        if p:
            adlar+=[str(p),p.as_posix(),p.name,p.stem]
    if m:
        takma=takma_ad(h,yanit)
        kaynaklar,gorevler=(m["shifts"],m["jobs"]) if "jobs" in m else ([r["id"] for r in m["resources"]],m["tasks"])
        adlar+=[m.get("title"),*(k for k in kaynaklar if takma.kaynak(k)!=k),*(t["id"] for t in gorevler if takma.gorev(t["id"])!=t["id"])]
    return [x for x in adlar if x]


def takma_veri(data, takma):
    """deney.yerel.json yapısının takma adlı kopyası. Kimlik alan alan eşlenir, kimlikli cümleler yeniden kurulur, listede olmayan alan geçmez."""
    m,st=data["model"],data["stats"]
    rez=m.get("reserve")
    gorev=takma.gorev
    def kaynak(k):
        return None if k is None else takma.kaynak(k)
    def hazir(d):
        return {kaynak(k):v for k,v in d.items()}
    def fark(f):
        return f and dict(f,task=gorev(f["task"]),base=kaynak(f["base"]),policy=kaynak(f["policy"]))
    def olay(e):
        k=kaynak(e["resource"])
        return dict(e,task=gorev(e["task"]),resource=k,reason=f"{k} uygun ve geçişi tamamladı." if k else e["reason"])
    def sahne(s):
        ad=s["name"] if rez or s["id"]=="base" else f"{kaynak(st['selected'])} en çok {st['shift']} dk erken"
        return dict(s,name=ad,ready=hazir(s["ready"]),events=[olay(e) for e in s["events"]])
    def aday(c):
        k=c["target"]
        return dict(c,target=kaynak(k),id=c["id"] if k is None else "advance/"+kaynak(k)+c["id"].removeprefix("advance/"+k))
    model=dict(sec(m,"schema kind source origin cutoff"),title="Görev ve kaynak planı",
               resources=[dict(r,id=kaynak(r["id"])) for r in m["resources"]],
               tasks=[dict(t,id=gorev(t["id"]),eligible=[kaynak(k) for k in t["eligible"]]) for t in m["tasks"]],
               reserve=rez and dict(sec(rez,"fee loss dual worlds"),task=gorev(rez["task"])))
    stats=dict(st,recommendation=kaynak(st["recommendation"]))
    if not rez:
        stats.update(selected=kaynak(st["selected"]),inferred=[kaynak(k) for k in st["inferred"]],
                     candidates=[aday(c) for c in st["candidates"]],runner_up=st["runner_up"] and aday(st["runner_up"]))
    karsi=data["counterexample"]
    v=dict(sec(data,"mode version engine information_cost decision"),run=data["run"][:12],model=model,stats=stats,warnings=[],
           options=dict(data["options"],target=kaynak(data["options"]["target"])),provenance=sec(data["provenance"],"unit clock validity rng currency"),
           scenarios=[sahne(s) for s in data["scenarios"]],first_diff=fark(data["first_diff"]),
           late_scenarios=data.get("late_scenarios") and [sahne(s) for s in data["late_scenarios"]],
           late_diff=fark(data.get("late_diff")),counterexample=karsi and dict(karsi,ready=hazir(karsi["ready"])))
    if not rez:  # Rezervasyon cümleleri yalnız sabit A ve B adlarını taşır. Sınır metni hiçbir zaman kimlik taşımaz.
        v["decision"]=dict(text="",alternative="",switch="",limit="")
        explain(model,v)
        v["decision"]["limit"]=data["decision"]["limit"]
    return v


def paylasim(h, yanit, data):
    """Paylaşım kopyasının verisi. Son tarama her ayrı metne bir kez bakar, 10.000 görevde de kısa sürer."""
    v=dict(takma_veri(data,takma_ad(h,yanit)),warnings=h["uyarilar"])
    metinler=set()
    def gez(x, f):
        if isinstance(x,str):
            return f(x)
        if isinstance(x,dict):
            return {gez(k,f):gez(y,f) for k,y in x.items()}
        return [gez(y,f) for y in x] if isinstance(x,(list,tuple)) else x
    gez(v,metinler.add)
    metinler-={v["model"]["origin"],*(g["date"] for g in v["stats"].get("daily",()))}  # Biçimi denetlenmiş tarih. "11-02" gibi bir kimlik takvimi bozmasın.
    metinler=[s for s in metinler if not kapi.OLAGAN.fullmatch(s)]
    degisen={a:b for a,b in zip(metinler,kapi.son(metinler,gizli(h,yanit))) if a!=b}
    return gez(v,lambda s: degisen.get(s,s))


def save(args, data, kopya=None):
    """Yerel kayıt dosyaları ve verilirse paylaşım kopyası. kopya, paylasim() çıktısıdır."""
    dest=args.out
    if dest is None:
        dest=next(p for i in itertools.count(1) if not (p:=Path("deneyler")/(data["run"][:12]+f"-{i}"*(i>1))).exists())
    dest.parent.mkdir(parents=True,exist_ok=True)
    check(not dest.exists(), "Çıktı zaten var. Yeni bir klasör seçin.")
    with tempfile.TemporaryDirectory(prefix=".hazirlik-",dir=dest.parent) as temp:
        folder=Path(temp)/"run"
        folder.mkdir()
        def write(name, text):
            (folder/name).write_text(text,encoding="utf8",newline="\n")
        rapor,deney_adi,olaylar,karar=YEREL
        write(rapor,render(data))
        write(deney_adi,dump(data))
        write(olaylar,"".join(dump(dict(e,scenario=s["id"],seq=i,run=data["run"]))+"\n"
                                   for s in data["scenarios"] for i,e in enumerate(s["events"],1)))
        write(karar,dump(dict(initial=data["decision"],created=now(),state="sonucu bilinmiyor",
                                run=data["run"],cutoff=data["model"]["cutoff"])))
        if kopya is not None:
            write(PAYLASIM,render(kopya))
        write("manifest.json",dump({"schema":4,"run":data["run"],"files":{f.name:digest(f) for f in folder.iterdir()}}))
        folder.rename(dest)
    return dest


def check_saved(dest):
    check((dest/"manifest.json").is_file(), "Kayıt bulunamadı.")
    manifest=reader.json_oku((dest/"manifest.json").read_bytes())
    check(type(manifest) is dict and type(manifest.get("schema")) is int and manifest["schema"] in (1, 2, 3, 4) and type(manifest.get("files")) is dict,
          "Kayıt şeması tanınmıyor.")
    eski=manifest["schema"]<4
    adlar=[ad.replace(".yerel","") for ad in YEREL] if eski else YEREL
    check(set(manifest["files"])-({PAYLASIM} if not eski else set())==set(adlar), "Kayıt şeması tanınmıyor.")
    for name,h in manifest["files"].items():
        check((dest/name).is_file() and digest(dest/name)==h,"Bütünlük farkı · "+name)
    data=reader.json_oku((dest/adlar[1]).read_bytes())
    check(manifest["run"]==data["run"] and re.fullmatch("[0-9a-f]{64}",str(data["run"])) and data["model"]["schema"]==1, "Deney eşleşmedi.")
    if manifest["schema"] == 1:
        check(data.get("version", "").startswith("0.1."), "Eski kayıt sürümü tanınmıyor.")
        validate_pair(data["model"], data["scenarios"])
    else:
        check(data.get("version") == {2:"0.2.0",3:"0.3.0",4:VERSION}[manifest["schema"]], "Bu kayıt için doğru sürümü kullanın.")
        validate_result(data["model"], data)
    return data


def izleme(dest):
    """İzleme notlarının klasörü. Eski kayıt kendi klasöründe sürer, yoksa önceki kararlar görülmezdi."""
    return dest/("izleme.yerel" if (dest/YEREL[0]).exists() else "izleme")


def feedback(args):
    data=check_saved(args.folder)
    if args.state:
        check(args.note and len(args.note)<=400,"1–400 karakterlik gerekçe yazın.")
        folder=izleme(args.folder)
        folder.mkdir(exist_ok=True)
        history=[json.loads(p.read_bytes()) for p in sorted(folder.glob("*.json"))]
        states=[i["state"] for i in history]
        if args.state in ("uygulandı","kısmi","ret","seçildi"):
            check(not states or states == ["seçildi"] and args.state!="seçildi","Kararı değiştirmek için yeni deney açın.")
        if args.state=="gözlem":
            check(any(x in ("uygulandı","kısmi") for x in states),"Uygulanmayan plana sonuç yazılamaz.")
        with (folder/f"{len(states)+1:06d}.json").open("x",encoding="utf8") as f:
            f.write(dump(dict(state=args.state,note=args.note,at=now(),run=data["run"])))
    return {"run":data["run"],"ok":True,"record":args.state}


def _block(payload):
    m, seed, first, last = payload
    resources=sorted(m["resources"],key=lambda r:r["id"])
    digests=[]
    total=any_loss=0
    for i in range(first,last):
        rng=random.Random(seed*1000001+i)
        world={r["id"]:rng.randint(r["ready"],r["latest"]) for r in resources}
        events=engine.simulate(m,world)
        misses=sum(e["resource"] is None for e in events)
        digests.append(hashlib.sha256(dump([i,events,misses]).encode()).digest())
        total+=misses
        any_loss+=int(misses>0)
    return total,any_loss,digests


def batch(args,m,raw_hash):
    """Reproducible, resumable Monte Carlo sample of one fixed base policy."""
    check(m.get("reserve") is None and 1 <= args.count <= 1000000 and 0<=args.seed<=2**53-1, "Yük testi kapsamı geçersiz.")
    path=args.checkpoint
    settings=dict(engine=engine_key(),model=m,raw=raw_hash,count=args.count,seed=args.seed)
    key=sha(dump(settings).encode())
    path.parent.mkdir(exist_ok=True,parents=True)
    total=any_loss=done=0
    chain=bytes(32)
    check(path.suffix.lower()==".json" and not path.is_symlink(),"Kontrol noktası normal bir JSON dosyası olmalı.")
    if path.exists():
        state=reader.json_oku(path.read_bytes())
        check(sha(dump(state["body"]).encode())==state["hash"] and state["body"]["key"]==key,"Kontrol noktası farklı veya bozuk.")
        done,total,any_loss=(state["body"][k] for k in ("done","total","any_loss"))
        chain=bytes.fromhex(state["body"]["events"])
        check(len(chain)==32 and 0<=any_loss<=done<=args.count, "Kontrol sayacı geçersiz.")
    start=time.monotonic()
    stop=min(args.count,done+args.chunk)
    workers=getattr(args,"workers",1)
    check(workers in (1,2), "Yük testinde bir veya iki işçi kullanılabilir.")
    pool=None
    try:
        if workers==2:
            from concurrent.futures import ProcessPoolExecutor
            pool=ProcessPoolExecutor(max_workers=2)
        while done<stop:
            end=min(stop,done+1000*workers)
            blocks=[(m,args.seed,i,min(end,i+1000)) for i in range(done,end,1000)]
            for missed,hit,digests in (pool.map(_block,blocks) if pool else map(_block,blocks)):
                total+=missed
                any_loss+=hit
                for value in digests:
                    chain=hashlib.sha256(chain+value).digest()
            done=end
            body=dict(key=key,done=done,total=total,any_loss=any_loss,events=chain.hex())
            with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,mode="w",encoding="utf8") as f:
                f.write(dump(dict(body=body,hash=sha(dump(body).encode()))))
            os.replace(f.name,path)
    finally:
        if pool:
            pool.shutdown(cancel_futures=True)
    state=dict(complete=done==args.count,events=chain.hex(),done=done,count=args.count,elapsed=round(time.monotonic()-start,3),key=key)
    if state["complete"]:
        z=NormalDist().inv_cdf(.975)
        p=any_loss/done
        center=p+z*z/(2*done)
        radius=z*math.sqrt(p*(1-p)/done+z*z/(4*done**2))
        state.update(total_missed=total,mean_missed=total/done,any_miss=p,
                     wilson95=[max(0,(center-radius)/(1+z*z/done)), min(1,(center+radius)/(1+z*z/done))],
                     limit="Bağımsız ayrık eşit olasılıklı varsayım altında en az bir açık. Saha tahmini değildir.")
    return state

def explain(m,result):
    """Separate the displayed realization from the sampled decision. Sınır dışındaki bütün cümleleri kurar, takma adlı modelle de koşar."""
    stats=result["stats"]
    decision=result["decision"]
    if m.get("reserve"):
        spec=m["reserve"]
        first=stats["worlds"][:2]
        if spec["dual"]:
            fee, loss=spec["fee"],spec["loss"]
            for w in stats["worlds"]:
                w["worst"]=max(w["cost"].values())
            if loss and first[0]["cost"]["A"]==0 and first[0]["cost"]["B"]==loss and first[1]["cost"]["A"]==loss and first[1]["cost"]["B"]==0 and 0<fee<loss/2:
                decision["switch"]=(f"H1 olasılığı %{100*fee/loss:g} altındaysa B, "
                    f"%{100*(1-fee/loss):g} üstündeyse A daha ucuz. İki sınırda çiftle eşitlik var. "
                    f"İki rampa da gecikebiliyorsa en kötü maliyetleri yeniden karşılaştır.")
            decision["limit"]+=f" Eşit ağırlıkta çift rezervasyon ücretinin başa baş değeri {stats['threshold']:g}."
        return
    gain=f"{stats['mean_gain']:.6g}".replace(".",",")
    name=stats["selected"]
    want=stats["recommendation"] is not None
    confirm=stats.get("confirmation")
    if want:
        decision["text"]=f"{name} için hazırlığı en çok {stats['shift']} dakika öne almayı dene. Tarama ortalamasında {gain} görev daha az açık kaldı."
    else:
        decision["text"]="Mevcut planı koru. Tarama kazancı belirlenen eşiği aşmadı."
        if confirm and confirm["interval"][0] <= stats["delta"]:
            def tr(x):
                return f"{x:.4g}".replace(".",",")
            decision["text"]=(f"Mevcut planı koru. Teyit ortalaması {tr(confirm['mean_gain'])} görev. "
                              f"%95 alt sınır {tr(confirm['interval'][0])} olduğu için "
                              f"{tr(stats['delta'])} eşiğinin aşıldığı doğrulanamadı.")
    decision["alternative"]="Mevcut düzeni koru." if want else f"{name} kaynağını en çok {stats['shift']} dakika erkene al."
    alt=stats["runner_up"]
    if want and alt and alt["mean_missed"] < stats["candidates"][0]["mean_missed"]:
        decision["alternative"]=(f"{alt['target']} için {alt['shift']} dakika öne alma. "
                                 f"Ortalama açık {alt['mean_missed']:.4g} görev.")
    diff=result.get("first_diff")
    if diff:
        task=next(t for t in m["tasks"] if t["id"]==diff["task"])
        r=next(r for r in m["resources"] if r["id"]==name)
        if task["eligible"]==[name] and diff["base"] is None and diff["policy"]==name:
            latest=task["at"]-r["transfer"]
            bound=latest+stats["shift"]
            stamp = datetime.fromisoformat(m["origin"]) + timedelta(minutes=bound)
            moment = stamp.strftime("%d.%m.%Y %H:%M" if bound >= 1440 else "%H:%M")
            decision["switch"]=(f"{name} başlangıçta en geç {moment} hazır olmalı. "
                f"Daha geçse {stats['shift']} dakikalık kazanç {task['id']} için yetmez. "
                "Daha önceki bir iş kaynağı bağlarsa bu sınır da yetmeyebilir.")
    if not confirm:
        threshold = str(stats["delta"]).removesuffix(".0").replace(".", ",")
        condition = decision["switch"] if diff and "hazır olmalı" in decision["switch"] else ""
        decision["switch"] = (f"Ortalama kazanç {threshold} görevi aşarsa değiştir. " + condition).strip()
    if confirm:
        decision["limit"]+=" Teyit alt sınırı ve tarama kazancı, karar eşiğini birlikte geçmelidir."
    if confirm:
        threshold=str(stats["delta"]).removesuffix(".0").replace(".",",")
        decision["switch"]=(f"Tarama kazancı ve %95 alt sınır birlikte {threshold} görevi aşmalı. "
                            + (decision["switch"] if diff and "hazır olmalı" in decision["switch"] else
                               "Tek bir gerçekleşme bu kararı belirlemez."))
    stats["break_even"]=min(stats["mean_gain"],confirm["interval"][0]) if confirm else stats["mean_gain"]


def guided(yerel=False):
    """Soruları sorar, komutun seçeneklerini döner. Yalnız yerel kipte soru metni de yazılmaz."""
    def soru(text):
        try:
            return input("" if yerel else text).strip()
        except EOFError:
            raise ValueError("FORM · Yanıt alınamadı.") from None
    name=soru("Dosya yolu veya örnek [rail / depot / ay] ") or "rail"
    if name in ("rail","depot","ay"):
        args=["--ornek",name]
    else:
        check(soru("Dosyanın yalnız bu cihazda işlenmesine izin var mı? [evet] ")=="evet","İzin alınmadı.")
        args=["--dosya",name,"--yerel-izin"]
        if Path(name).suffix.lower()!=".json":
            args+=["--baslangic",soru("Başlangıç [2027-01-04T00:00:00+03:00] "),
                   "--kesim",soru("Karar saati [09:00] ")]
    args+=["--amac",soru("Amaç [Görevleri karşılaştır] ") or "Görevleri karşılaştır"]
    check(soru("B deneyi çalışsın mı? [evet] ")=="evet","Deney başlatılmadı.")
    if name!="depot":
        args+=["--erken",soru("Hazırlık kazancı, dakika [10] ") or "10"]
    return ["dene",*args]+["--yalniz-yerel"]*yerel


def day_summary(stats):
    rows = stats.get("daily", [])
    if not rows:
        return None
    ranked = sorted(rows, key=lambda r: (-r["base"]["hits"], -r["base"]["total"], r["day"]))
    return dict(planli=len(rows), kayitsiz=rows[-1]["day"]-rows[0]["day"]+1-len(rows),
                kapsam="İlk ve son görev arası. Uçlar dahil tarama, saha tahmini değildir.",
                tekrar=stats["trials"],
                ilk_bes=[dict(tarih=r["date"], mevcut=r["base"]["hits"], alternatif=r["policy"]["hits"])
                         for r in ranked if r["base"]["hits"] or r["policy"]["hits"]][:5])


class Secenekler(argparse.ArgumentParser):
    """Kendisi yazmaz ve çıkmaz. argparse'ın iletisi seçenek değerini taşıdığı için kullanılmaz."""
    def error(self, message=None):
        raise ValueError("KOMUT · Seçenekler okunamadı. Tam seçenek adını, değer türünü ve değer sayısını denetleyin.") from None

    def exit(self, status=0, message=None):
        self.error()


def ayristirici():
    cli=Secenekler(prog="lab.py",allow_abbrev=False,add_help=False,description="Simulation Studio Pro · Yerel görev ve kaynak deneyleri")
    cli.add_argument("-h","--help",dest="help",action="store_true")
    cli.add_argument("--yalniz-yerel",dest="local",action="store_true")
    cli.add_argument("action",choices=("kesfet","dene","yuk","dogrula","izle","kuyruk","yonlendir","butce"),nargs="?",default="dene")
    src=cli.add_mutually_exclusive_group()
    src.add_argument("--dosya",dest="file",type=Path)
    src.add_argument("--ornek",dest="example",choices=("rail","depot","ay"),default="rail")
    cli.add_argument("--yerel-izin",dest="allow",action="store_true")
    cli.add_argument("--amac",dest="goal",default="Görevleri karşılaştır")
    cli.add_argument("--baslangic",dest="origin")
    cli.add_argument("--kesim",dest="cutoff")
    cli.add_argument("--alan",dest="kind",choices=("rail","depot","general"),default="general")
    cli.add_argument("--aralik",dest="interval",nargs=2,metavar=("EN_ERKEN","EN_GEC"))
    cli.add_argument("--hazir",dest="ready",nargs=3,action="append",metavar=("KAYNAK","ALT","UST"))
    cli.add_argument("--mod",dest="mode",choices=("B","C"),default="B")
    cli.add_argument("--kapsamli-onay",dest="confirm",action="store_true")
    cli.add_argument("--kaynak",dest="target")
    cli.add_argument("--erken",dest="shift",type=int)
    cli.add_argument("--esik",dest="delta",type=float,default=0)
    cli.add_argument("--tekrar",dest="trials",type=int)
    cli.add_argument("--saniye",dest="seconds",type=float)
    cli.add_argument("--tohum",dest="seed",type=int,default=42)
    cli.add_argument("--cikti",dest="out",type=Path)
    cli.add_argument("--kayit",dest="folder",type=Path)
    cli.add_argument("--durum",dest="state",choices=("seçildi","uygulandı","kısmi","ret","gözlem","bilinmiyor"))
    cli.add_argument("--not",dest="note")
    cli.add_argument("--adet",dest="count",type=int,default=100000)
    cli.add_argument("--parca",dest="chunk",type=int,default=1000000)
    cli.add_argument("--nokta",dest="checkpoint",type=Path,default=Path("ssp-kontrol.json"))
    cli.add_argument("--isci", dest="workers",type=int,choices=(1,2),default=1)
    cli.add_argument("--izgara",dest="grid",type=int,nargs="+")
    cli.add_argument("--ortak-gecikme",dest="common",type=int)
    cli.add_argument("--butce",dest="budget",type=int)
    cli.add_argument("--teyit-payi",dest="holdout",type=float)
    cli.add_argument("--kayip",dest="loss",type=int)
    cli.add_argument("--bilgi-bedeli",dest="price",type=float)
    return cli


def tasarim(args):
    return {key:getattr(args,key) for key in ("grid","common","budget","holdout","loss")
            if getattr(args,key) is not None}


def denetle(args):
    """Yalnız seçeneklere bakan denetimler. Dosya okunmadan ve pencere açılmadan koşar."""
    design=tasarim(args)
    check(not design or (args.mode=="C" and args.action in ("dene","butce")),
          "Izgara ve teyit ayarları yalnız açık C deneyi içindir.")
    if args.action=="kuyruk":
        check(args.mode=="B" and not args.confirm and not args.ready and args.price is None
              and args.target is None and args.shift is None and (args.out is None or args.local),
              "Kuyruk ayrı bir yerel karşılaştırmadır. Sonuç konsola yazılır.")
        return
    check(args.state is None and args.folder is None, "İzleme ayrı komut ister.")
    check(0<len(args.goal)<=500, "Amaç 1–500 karakter olmalı.")
    check(args.workers==1 or args.action=="yuk", "İki işçi yalnız yük deneyinde kullanılabilir.")
    if args.action=="kesfet":
        return
    check(not args.confirm or args.mode=="C","C onayı yalnız --mod C ile geçerli.")
    check(args.mode!="C" or ((args.confirm and args.action=="dene") or args.action=="butce"), "C · --mod C --kapsamli-onay birlikte gerekli.")
    if args.action=="yuk":
        check(args.file is None or args.checkpoint.resolve()!=args.file.resolve(), "Girdi üzerine yazılamaz.")
        check(args.chunk>0, "Pozitif parça boyutu gerekli.")


def hazirla(argv):
    """Seçenekleri ve dosyayı bir kez okur, hesap yapmaz. taslak doluysa hesap için onay gerekir, yoksa None'dır."""
    argv=list(argv)
    if argv[:1]==["form"]:
        check(argv[1:] in ([],["--yalniz-yerel"]), "FORM · Yalnız --yalniz-yerel seçeneği kullanılabilir.")
        argv=guided(len(argv)>1)
    if any(x.partition("=")[0] in KALKAN for x in argv):
        raise onay.OnayHatasi("SSP-ONAY-SECENEK")
    args=ayristirici().parse_args(argv)
    h=dict(komut="yardim" if args.help else args.action, args=args, izler=[], yerlesik=False, taslak=None, uyarilar=[])
    if h["komut"] in ("yardim","yonlendir"):
        return h
    if h["komut"] in ("dogrula","izle"):
        check(args.folder and (args.state is None)==(args.action=="dogrula"),"Kayıt dizini veya durum eksik.")
        return h
    denetle(args)
    ad="examples/"+("queue" if args.action=="kuyruk" else args.example)+".json"
    path=args.file or ROOT/ad
    allow=args.allow or args.file is None
    raw=reader.oku(path, allow)
    iz=sha(raw)
    ornek=args.file is None and yerlesik(ad, iz)
    warnings=[]
    if args.action=="kuyruk":
        model,_=operations.read(path, allow, raw)
    else:
        model,_,warnings=reader.read(path, origin=args.origin, cutoff=args.cutoff, kind=args.kind,
                                     missing=args.interval, allow=allow, raw=raw)
        if ornek:
            model["source"]="sentetik"
        engine.validate(model)
        h["uyarilar"]=uyari_kodlari(args, model)
    return dict(h, izler=[iz], yerlesik=ornek, path=path, raw=raw, model=model, warnings=warnings,
                taslak=None if ornek else taslak(args, path, raw, model, iz))


def hesapla(hazirlik, o=None):
    """Ham sonuç. Kullanıcı dosyasında o, bu dosya için bu süreçte verilmiş onaydır. Hazırlığı değiştirmez."""
    h=hazirlik
    yanit=onay.dogrula(o, h["izler"]) if h["taslak"] is not None else {}
    args=copy.copy(h["args"])
    yerel=args.local or yanit.get("kip")=="yerel"
    if yerel and args.out is None:
        args.out=Path(h["taslak"]["yerel_klasor"]) if h["taslak"] else yerel_klasor()
    if h["komut"]=="yardim":
        return dict(yardim=ayristirici().format_help())
    if args.action=="yonlendir":
        return dict(route=routing.route(args.goal), intent=routing.intent(args.goal))
    if args.action in ("dogrula","izle"):
        return feedback(args)
    if args.action=="kuyruk":
        return operations.compare(h["path"], True, h["yerlesik"], h["raw"])
    return deney(args, *get_model(args, copy.deepcopy(h["model"]), list(h["warnings"])), h["izler"][0],
                 None if yerel else lambda data: paylasim(h, yanit, data))


def cikis(komut, ham, hazirlik, yanit=None):
    """Ham sonucun ekrana yazılan hâli: beyaz liste, takma ad ve kodlu uyarı. yanit, onay.dogrula'nın döndüğüdür, yerleşik örnekte None."""
    h=hazirlik
    if komut=="yonlendir":  # Dosya okumaz, kapının dışındadır.
        return dict(ham)
    y=dict(sema="gorev-1",komut=komut)
    if komut=="yardim":
        return dict(y,yardim=ham["yardim"])
    if komut in ("dogrula","izle"):
        y.update(ok=ham["ok"],run=ham["run"][:12],durum=ham["record"])
        return dict(y,sira=len(list(izleme(h["args"].folder).glob("*.json")))) if komut=="izle" else y
    if komut=="butce":
        return dict(y,**sec(ham,"preview simulation mode trials_per_candidate candidates confirmation_pairs stress_evaluations evaluations seconds "
                                "workers max_evaluations shift_grid common_minutes holdout points_per_miss minimum_gain condition"))
    if komut=="yuk":
        return dict(y,**sec(ham,"complete count done elapsed total_missed mean_missed any_miss wilson95 limit"),events=ham["events"][:12],key=ham["key"][:12])
    takma=takma_ad(h,yanit)
    if komut=="kuyruk":
        def satir(r):
            return dict(sec(r,"row arrival start end wait state"),id=takma.gorev(r["id"]),**({"resource":takma.kaynak(r["resource"])} if "resource" in r else {}))
        return dict(y,**sec(ham,"horizon unit recommendation alternative rule switch limit"),longer_wait=[takma.gorev(x) for x in ham["longer_wait"]],
                    options=[dict(sec(o,"rule arrivals completed active waiting not_yet wait_sum max_wait"),trace=[satir(r) for r in o["trace"]]) for o in ham["options"]])
    if komut=="kesfet":
        p=ham["profile"]
        def olcu(d):
            return {k:v for k,v in d.items() if type(v) in (bool,int,float)}
        profil=dict(olcu(p),intent=p["intent"],opportunities=p["opportunities"],route=sec(p["route"],"code boundary automatic action"))
        for alan,hedef in (("parsed","target"),("taslak","hedef")):  # Hedef, amaç metninden gelir. Modelde yoksa "Kaynak ?" yazılır.
            if alan in p:
                profil[alan]=dict(olcu(p[alan]),**({hedef:takma.kaynak(p[alan][hedef])} if p[alan].get(hedef) else {}))
        return dict(y,profile=profil,warnings=h["uyarilar"],action=ham["action"])
    rapor=Path(ham["rapor"])
    v=takma_veri(json.loads(rapor.with_name(YEREL[1]).read_bytes()),takma)
    y.update(run=ham["run"][:12],karar=v["decision"],ilk_fark=v["first_diff"],**sec(ham,"degerlendirme gun_ozeti bilgi ortak_stres"),
             uyari=h["uyarilar"],yazilan=[PAYLASIM,*YEREL,"manifest.json"])
    if h["args"].out is None:
        y["klasor"]="deneyler/"+rapor.parent.name
    return y


def main(argv=None):
    """Yerleşik örnekte ham sonucu döner. Kullanıcı dosyasında hesap başlamaz, onay iç bölümden alınır."""
    h=hazirla(sys.argv[1:] if argv is None else argv)
    if h["taslak"] is not None:
        raise onay.OnayHatasi("SSP-ONAY-GEREKLI")
    return hesapla(h)


def deney(args, model, warnings, h, kopya=None):
    """kesfet, yuk, butce ve dene gövdesi. h dosyanın özetidir. kopya, kayıttan paylaşım verisini kurar, yalnız yerel kipte None'dır."""
    design=tasarim(args)
    profile=reader.profile(model,args.goal)
    profile["route"]=routing.route(args.goal)
    command=routing.intent(args.goal)
    profile["parsed"]=command
    if args.action not in ("kesfet","yuk"):
        code=profile["route"]["code"]
        if code:
            check((code=="S11") == bool(model.get("reserve")), "AMAÇ · Deney ailesi ve model çelişiyor.")
        check(not command["review"], "AMAÇ · Olumsuz veya birden çok hazırlık ifadesi. Kararı netleştirin.")
        check(not profile["route"]["code"] or profile["route"].get("action")=="dene",
              "AMAÇ · Bu deney uygun değil. Önce yonlendir kullanın.")
        if command["shift"] is not None:
            check(args.shift in (None,command["shift"]) and not args.grid, "AMAÇ · Hazırlık çelişkisi.")
            args.shift=command["shift"]
            if command["target"]:
                check(args.target in (None,command["target"]), "AMAÇ · Kaynak çelişkisi.")
                args.target=command["target"]
        check(args.shift is None or not args.grid,"Tekil hazırlık ve ızgara çakışıyor.")
    args.shift=10 if args.shift is None else args.shift
    check(args.price is None or model.get("reserve") and args.action=="dene","Bilgi değeri yalnız rezervasyon deneyinde.")
    if args.action=="kesfet":
        return dict(profile=profile,source=model["source"],warnings=warnings,action="Deneyi seçin. B varsayılan, C ayrı izinli.")
    check(profile["intent"]=="görev karşılaştırması" or profile["route"].get("action")=="dene" or (command["shift"] is not None and profile["intent"]!="uzmanlık gerekli"), "AMAÇ · Bu sürüm görev karşılaştırmasını destekliyor. Önce kesfet kullanın.")
    if args.action=="yuk":
        return batch(args,model,h)
    extensive=args.mode=="C"
    options=dict(mode=args.mode,seed=args.seed,shift=args.shift,target=args.target,delta=args.delta,
                 trials=args.trials if args.trials is not None else (2000 if extensive else 100),
                 seconds=args.seconds if args.seconds is not None else (600 if extensive else 60))
    check(0 < options["seconds"] <= (600 if extensive else 60), "Süre bütçesi dışında.")
    check(0 <= args.shift <= 100000, "Erken hazırlık aralık dışında.")
    if model.get("reserve"):
        check(not args.ready and not args.target and not extensive and args.trials is None and
              args.shift == 10 and not args.delta, "Rezervasyon yalnız kendi ücret ve durumlarıyla çalışır.")
    options["design"]=design
    if args.action=="butce":
        grid, common, budget, holdout, loss = engine._design(args.mode,design,args.shift)
        resources={r["id"]:r for r in model["resources"]}
        check(args.target is None or args.target in resources, "Hedef kaynak tanımsız.")
        check(1<=options["trials"]<=(20000 if extensive else 200) and args.seed>=0 and
              engine._amount(args.delta), "Geçersiz deneme, tohum veya eşik.")
        count=1+len(grid)*(1 if args.target else min(11,len(resources)))
        reserve=4 if common else 0
        usable=budget-reserve
        scan=usable-max(2,round(usable*holdout)) if extensive else 2400
        n=min(options["trials"],scan//count)
        check(n>0, "Bütçe tüm adaylar ve teyit için yetersiz. Aday sayısını azaltın.")
        applied=0
        if model.get("reserve"):
            count=3 if model["reserve"]["dual"] else 2
            n=max(3,len(model["reserve"]["worlds"]))
        elif not extensive:
            n=engine._exact_size(resources,n) or n
        else:
            applied=min((usable-count*n)//2,max(1,round(count*n*(holdout/(2*(1-holdout))))))
        return dict(preview=True, simulation=False, mode=args.mode, trials_per_candidate=n,
                    candidates=count, confirmation_pairs=applied, stress_evaluations=reserve,
                    evaluations=n*count+2*applied+reserve,
                    seconds=options["seconds"], workers=1, max_evaluations=budget if extensive else 2400,
                    shift_grid=grid, common_minutes=common, holdout=holdout if extensive else 0,
                    points_per_miss=loss, minimum_gain=args.delta,
                    condition="C için dene --mod C --kapsamli-onay gerekir." if extensive else "B önizlemesi.")
    info=dict(model=model,sourceHash=h,options=options,version=VERSION,engine=engine_key(),goal=args.goal,
              permission="yerel",profile=profile,warnings=warnings,information_cost=args.price,
              provenance=dict(unit="dk", clock="sabit UTC ofseti", validity="Bu plan ve bu kesim",
                              rng="Python random.Random", currency="örnek maliyet birimi" if model.get("reserve") else None,
                              changes=[dict(resource=k,start=a,end=b,reason="Kullanıcı deneyi") for k,a,b in args.ready or []]))
    run_id=sha(dump(info).encode())
    result=engine.run(model,**options)
    validate_result(model,result)
    explain(model,result)
    stats=result["stats"]
    if model.get("reserve"):
        stats["information"]=operations.information(stats, args.price if args.price is not None else 0)
        stats["minimax"]={k:max(w["cost"][k] for w in stats["worlds"]) for k in stats["mean_cost"]}
    data=dict(info,run=run_id,**result)
    dest=save(args,data,kopya and kopya(data))
    return dict(run=run_id,rapor=str(dest/YEREL[0]),degerlendirme=result["stats"]["evaluations"],
                karar=result["decision"],ilk_fark=result["first_diff"],uyari=warnings,
                gun_ozeti=day_summary(stats),bilgi=stats.get("information"),ortak_stres=stats.get("stress"))


if __name__=="__main__":
    import lab
    sys.exit(lab.calistir(sys.argv[1:], True))

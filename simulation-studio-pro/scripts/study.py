"""Recomputable local P3 study. No database connection, write-back or real-site mode."""
import json
from pathlib import Path
import tempfile
import hashlib
from comparison import local_path
from horizon import gerekli as check, oku
from site_plan import calculate, digest
from reliability import analyze

ROOT=Path(__file__).resolve().parents[1]
FILES=("sonuc.json","karsilastirma.html","yerlesim.svg")
LAYOUT={"birim":"m","boy":96,"en":56,"aralik":8,"hat_boyu":82,"ilk_hat":4,"ilave":2,
        "lokomotif_boy":17,"lokomotif_en":3,"lokomotif_yukseklik":4.2}


def bind(site,archive):
    check(type(archive) is dict and archive.get("veri")=="sentetik","Sentetik kesit gerekli.")
    reliability=analyze(archive)
    model=calculate(site)
    out=dict(sema="p3-1",surum="0.6.0",girdi=site,arsiv_sha=digest(archive),
             guvenilirlik=reliability,karar=model,olcu=LAYOUT,saha_onayi=False)
    out["deney"]=digest(out)
    return out


def document(data):
    def read(name):
        return (ROOT/"assets"/name).read_text(encoding="utf8")
    payload=json.dumps(data,ensure_ascii=False,separators=(",",":"),allow_nan=False)
    payload=payload.replace("<",r"\u003c").replace(">",r"\u003e").replace("&",r"\u0026")
    vendor="/*"+read("LICENSE-three.txt")+"*/\n"+read("three.min.js")
    return (read("site.html").replace("/*VENDOR*/",vendor)
            .replace("/*YARD*/",read("yard.js")).replace("@@P3@@",payload))


def drawing(data):
    g=data["olcu"]
    lanes=g["ilk_hat"]+g["ilave"]
    lines=[]
    for i in range(lanes):
        y=150+80*i
        color="#154c64" if i<g["ilk_hat"] else "#b85625"
        lines.append(f'<g stroke="{color}"><path d="M180 {y}h820" stroke-width="4"/>'
                     f'<path d="M180 {y-10}v20m820 -20v20" stroke-width="2"/></g>'
                     f'<text x="125" y="{y+6}" fill="{color}">H{i+1}</text>')
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 830" width="1200" height="830">
<rect width="1200" height="830" fill="#faf9f6"/>
<g font-family="Segoe UI, sans-serif" font-size="18" fill="#152d3b">
<text x="70" y="48" font-size="26" font-weight="bold">01    Bakım sahası    /    Eksen planı</text>
<text x="1130" y="48" text-anchor="end">SENTETİK    ·    UYGULAMA DIŞI</text>
<rect x="110" y="70" width="960" height="560" fill="#eaf0f1" stroke="#152d3b"/>
<path stroke="#152d3b" fill="none" d="M180 119V95h820v24 M1090 150h14v80h-14 M110 640v22h960v-22"/>
<text x="590" y="120" text-anchor="middle">82 m hat ekseni</text>
<text x="1112" y="197">8 m</text><text x="590" y="687" text-anchor="middle">96 m</text>
<text x="98" y="350" transform="rotate(-90 98 350)" text-anchor="middle">56 m</text>
{''.join(lines)}
<path d="M180 177v-12h240v12" stroke="#325e55" fill="none" />
<text x="200" y="201" fill="#325e55">24 m kapalı bölüm</text>
<text x="180" y="598" fill="#b85625">H5 ve H6    /    Sırasıyla birinci ve ikinci kademe seçenekleri</text>
<path stroke="#152d3b" stroke-width="5" d="M110 707h100"/><text x="221" y="713">10 m</text>
<text x="110" y="752">Örnek çizim    ·    10 çizim birimi / m    ·    Ölçüler varsayımdır. Saha projesinde kullanmayın.</text>
<text x="110" y="790" font-size="15">Deney     {data["deney"]}</text></g></svg>"""


def bundle(site,archive):
    data=bind(site,archive)
    outputs=(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n",document(data),drawing(data))
    return data, {n:s.encode("utf8") for n,s in zip(FILES,outputs,strict=True)}


def run(args,verify=False):
    check(bool(args) and not args[0].startswith("--"), "Yeni klasör seçin.")
    dest=local_path(args[0])
    rest=args[1:]
    allowed={"--dosya":"site","--arsiv":"archive"}
    paths={}
    if rest:
        check(rest[-1]=="--yerel-izin" and len(rest) in (3,5),"Yerel izin gerekli.")
        for i in range(0,len(rest)-1,2):
            flag=rest[i]
            check(flag in allowed and flag not in paths and not rest[i+1].startswith("--"),"Tam seçenek bekleniyor.")
            paths[flag]=local_path(rest[i+1])
    data,files=bundle(*(oku(paths.get(k,ROOT/"examples"/(n+".json")),True) for k,n in allowed.items()))
    if verify:
        check(dest.is_dir() and {p.name for p in dest.iterdir()}==set(FILES),"Çıktı kümesi farklı.")
        for n,raw in files.items():
            p=local_path(dest/n)
            check(p.is_file() and p.stat().st_size==len(raw) and p.read_bytes()==raw,
                  "Kayıt özgün girdiden yeniden üretilemedi.")
    else:
        check(not dest.exists() and dest.parent.is_dir(),"Yeni bir dizin gerekli.")
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            source=Path(tmp)/"set"
            source.mkdir()
            for n,raw in files.items():
                (source/n).write_bytes(raw)
            source.rename(dest)
    return dict(deney=data["deney"],karar=data["karar"]["en_iyi"],saha_onayi=False,
                islem="yeniden doğrulandı" if verify else "oluşturuldu",
                dosyalar={n:hashlib.sha256(raw).hexdigest() for n,raw in files.items()})

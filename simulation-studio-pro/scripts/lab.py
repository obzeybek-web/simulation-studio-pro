"""Simulation Studio Pro. Local entry point, adapters load only when requested."""
import json
from pathlib import Path
import re
import sys
import hashlib

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.12.3-dev"
ATOLYE = ("atolye-form", "atolye", "atolye-sina", "karne")
ATOLYE_SECENEK = ("--ay", "--karne", "--uygulanan", "--cikti", "--kayit", "--ornek")
KUTUPHANE = ("kutuphane", "kutuphane-kur", "kutuphane-sakla")
KAPSAM = ("firsat", "model", "model-denetle", "canli", "eniyi", "eniyi-denetle", "pano", *KUTUPHANE, *ATOLYE, "kesfet", "dene", "yuk", "butce", "kuyruk", "form", "dogrula", "izle")  # Çıktısı kapıdan geçen komutlar. Yalnız ic.calistir ile koşar.
YEREL = "--yalniz-yerel"


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def require(value, reason):
    if not value:
        raise ValueError(reason)


def intent(text):
    from turkce import intent as parse
    return parse(text)


def ask(case, text):
    """Only a closed vocabulary, applied to an embedded synthetic task plan."""
    import reader, engine
    require(case in ('ay','rail'),'Yerleşik görev örneği seçin.')
    model, source, warnings=reader.read(ROOT/'examples'/(case+'.json'),allow=True)
    clean=" ".join(text.split()).rstrip('?.')
    p=intent(clean)
    label=reader.folded(clean)
    if label in ('kaç görev var','kaç kaynak var','ilk görev ne zaman'):
        value={'kaç görev var':len(model['tasks']),'kaç kaynak var':len(model['resources']),
               'ilk görev ne zaman':min(t['at'] for t in model['tasks'])}[label]
        return dict(soru=clean,yanit=value,birim='başlangıçtan dakika' if 'zaman' in label else 'adet', kaynak=source)
    allowed=r"([a-z])(?:['’]y?[ıiuü])? \d+(?:[,.]\d+)? (?:dakika|dk|saat) erkene al ve görevleri karşılaştır"
    require(re.fullmatch(allowed,label) and p['hedef'] in {r['id'] for r in model['resources']}
            and p['onerilen_erken_dk'] and not p['inceleme'],'Bu doğal dil eşlemesi kapsam dışında.')
    out=engine.run(model,shift=p['onerilen_erken_dk'],target=p['hedef'])
    return dict(model_farki=p,senaryo=case,kaynak=source,karar=out['decision'],
                ayrisma=out['first_diff'],uyarilar=warnings)


def build(target, args=()):
    import plots
    from comparison import local_path, read_args
    local_path(target)
    result = None
    if args:
        import horizon
        result = horizon.plan(read_args(list(args)))
        money = [float(row["maliyet_tl"]) for row in result["secenekler"]]
        require(min(money)>=0 and 0 < max(money) < 100000000, "Grafik ölçeği aşıldı.")
    data = json.dumps(plots.bundle(result), ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    parts = {"DATA": "const plotData=" + data.replace("<", "\\u003c") + ";",
             "PLOTS": read("assets/plots.js"), "LAB": read("assets/lab.js")}
    if result is not None:
        parts["PLOTS"] = parts["PLOTS"].replace("five.json → horizon.plan","yerel girdi → horizon.plan")
    page = read("assets/lab.html")
    for name, script in parts.items():
        require("</script" not in script.lower(), "Betik sınırlayıcısı.")
        page = page.replace("/*"+name+"*/",script)
    require(target.suffix.lower()==".html" and not str(target).startswith(("//","\\\\")),
            "Yeni yerel .html adı gerekli.")
    with target.open("xb") as dest:
        binary = page.encode("utf-8")
        dest.write(binary)
    return dict(surum=VERSION,sha256=hashlib.sha256(binary).hexdigest(),bayt=len(binary),
                yatirim_girdisi=result["girdi_sha256"] if result else None)


def verify():
    lock=json.loads(read("references/lock.json"))
    require(lock["version"]==VERSION,"Paket sürümü uyumsuz.")
    names=[item["file"] for item in lock["files"]]
    actual={p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*")
            if (p==ROOT/"SKILL.md" or p.relative_to(ROOT).parts[0] in
                {"agents","assets","examples","references","scripts","tests"})
            and p.is_file() and "__pycache__" not in p.parts and p.suffix!=".pyc"
            and p != ROOT/"references/lock.json"}
    require(len(names)==len(set(names)) and actual==set(names), "Kilit listesi eksik veya farklı.")
    for item in lock["files"]:
        p=ROOT/item["file"]
        require(p.is_file() and not p.is_symlink() and ROOT in p.resolve().parents and
                hashlib.sha256(p.read_bytes()).hexdigest()==item["sha256"],"Paket dosyaları eşleşmiyor.")
    return {"surum":VERSION,"eslesen":len(lock["files"]),"gozlem":"Yerel kilit doğrulandı. Yayın imzası değildir."}



def yerel_istendi(args):
    """Yalnız yerel seçeneği herhangi bir yerde, yanlış yazılmış olsa bile var mı. Varsa ekrana en çok hata kodu çıkar."""
    return any(re.fullmatch(r"[-–—]+yaln[ıi]z[-_]?yerel\S*", x.replace("I", "ı").replace("İ", "i").lower()) for x in args)


def onay_secenegi_yok(args):
    import onay
    import studio
    if any(x.startswith("--onay") or x.partition("=")[0] in studio.KALKAN for x in args):
        raise onay.OnayHatasi("SSP-ONAY-SECENEK")


def studio_secenekleri(args):
    """studio.py girişinin ve form'un seçenekleri. Aşağıdaki lab denetimleri (amaç, süre yazımı, tek seçenek) burada hiç olmadı. Yalnız kaldırılan onay seçeneklerine ve dosya yoluna bakılır."""
    import studio
    from comparison import local_path
    onay_secenegi_yok(args)
    if args[:1] == ["form"]:
        require(args[1:] in ([], [YEREL]), "FORM · Yalnız --yalniz-yerel seçeneği kullanılabilir.")
        args = studio.guided(len(args) > 1)
    dosya = studio.ayristirici().parse_args(args).file
    if dosya:
        local_path(dosya)
    return args


def gorev_secenekleri(args):
    """Normalize the supported flags without modifying the historical engine. Döner: studio seçenekleri ve ayrıştırılan amaç."""
    from comparison import local_path
    onay_secenegi_yok(args)
    items, parsed = [], None
    singles = {"--kesim","--saniye","--mod","--amac","--yerel-izin","--kapsamli-onay","--dosya",YEREL}
    seen = {}
    # argparse accepts long option abbreviations. Refuse these at the new boundary.
    names = set(("--dosya --ornek --yerel-izin --amac --baslangic --kesim --alan --aralik "
                 "--hazir --mod --kapsamli-onay --kaynak --erken --esik --tekrar --saniye "
                 "--tohum --cikti --kayit --durum --not --adet --parca --nokta --isci "
                 "--izgara --ortak-gecikme --butce --teyit-payi --kayip --bilgi-bedeli --help --yalniz-yerel").split())
    for token in args:
        if token.startswith("--"):
            name,sep,value = token.partition("=")
            require(name in names, "Tam seçenek adı gerekli.")
            if name in singles:
                require(name not in seen, "Tek seçenek gerekli.")
                seen[name] = len(items)
            if sep and name in ("--kesim","--saniye","--mod","--amac","--dosya"):
                require(value and not value.startswith("--"),"Geçersiz değer.")
                items.extend((name,value))
                continue
        items.append(token)
    def param(key, default):
        if key not in seen:
            return default
        ix=seen[key]+1
        require(ix < len(items) and not items[ix].startswith("--"), "Değer gerekli.")
        return items[ix]
    from reader import AMBIGUOUS_GROUP
    for i, token in enumerate(items):
        if token in ("--hazir", "--aralik", "--saniye"):
            start = i + (2 if token == "--hazir" else 1)
            for raw in items[start:start + (1 if token == "--saniye" else 2)]:
                require(not AMBIGUOUS_GROUP.search(raw), "Belirsiz süre. Binlik ayırıcı kullanmayın.")
    if "--kesim" in seen:
        from reader import minutes
        minutes(param("--kesim",""))
    goal = param("--amac","").strip()
    mode = param("--mod","B")
    if "--dosya" in seen:
        require("--yerel-izin" in seen and not re.search(r"\bokuma\w*", goal, re.I),
                "Dosya izni eksik veya çelişkili.")
    if "--amac" in seen:
        require(args[0] not in ("kuyruk", "dogrula", "izle"), "Bu komutta serbest amaç kullanılmaz.")
        require(goal,"Boş amaç.")
        items[seen["--amac"]+1] = goal
        parsed = intent(goal)
        if args[0] in ("dene","yuk","butce"):
            require(not (mode=="C" and parsed["kapsamli_yasak"]), "C reddedildi.")
            require(parsed["kaynak_istegi"] not in ("ekle","çelişki"),
                    "Görev motoru yeni kaynak eklemez.")
            # A negative or unrecognised suffix must not be reinterpreted by
            # the older task engine. Only allow full dictionary matches.
            from routing import route
            known = route(goal).get("action")=="dene"
            require(known or (parsed["amac"]=="görev" and not parsed["inceleme"]),
                    "Bu komut için önce amacı ve kısıtları doğrulayın.")
            if parsed["hedef"]:
                # Preserve the exact ID and normalize its Turkish suffix.
                require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,47}",parsed["hedef"]), "Hedefi açık parametre ile seçin.")
                items[seen["--amac"]+1] = (
                    f'{parsed["hedef"]} {parsed["onerilen_erken_dk"]} dakika erkene al ve görevleri karşılaştır'
                    + (". Ekip ekleme" if parsed["yeni_kaynak_yasak"] else ""))
    if "--saniye" in seen:
        from decimal import Decimal, InvalidOperation
        try:
            seconds = Decimal(param("--saniye",""))
        except InvalidOperation:
            raise ValueError("Süre geçersiz.") from None
        require(seconds.is_finite() and 0<seconds<=(600 if mode=="C" else 60), "Geçersiz süre.")
        if seconds==(600 if mode=="C" else 60):
            ix=seen["--saniye"]
            del items[ix:ix+2]
    if "--dosya" in seen:
        # Removing a default time option can move the file flag.
        local_path(items[items.index("--dosya")+1])
    return items, parsed


def niyet_ekle(komut, result, parsed):
    """Ayrıştırılan amacı ham sonuca yazar."""
    if komut in ("yonlendir","kesfet"):
        holder, key = (result, "intent") if komut=="yonlendir" else (result["profile"],"parsed")
        if komut=="kesfet":
            holder["no_add"]=parsed["yeni_kaynak_yasak"]
        holder["taslak"] = parsed
        holder[key].update(no_add=parsed["yeni_kaynak_yasak"],target=parsed["hedef"],
                           shift=parsed["onerilen_erken_dk"],review=parsed["inceleme"],
                           explicit_permission=False)
    return result


def task(args):
    import studio
    if args[0] == "form":
        return studio.main(studio_secenekleri(args))
    items, parsed = gorev_secenekleri(args)
    result = studio.main(items)
    return niyet_ekle(args[0], result, parsed) if parsed else result


def izinler_tam(args):
    for name in args[1:]:
        if name.startswith('--') and any(k.startswith(name) and k!=name for k in ('--yerel-izin','--kapsamli-onay')):
            raise ValueError("İzinler kısaltılamaz.")


def main(args):
    """Ham sonuç. Kullanıcı dosyası isteyen kapsam komutları burada başlamaz, onay ic.calistir'den alınır."""
    izinler_tam(args)
    if len(args)==1 and args[0]=="kontrol":
        return verify()
    if len(args)==2 and args[0]=="yorumla":
        return intent(args[1])
    if len(args)==3 and args[0]=="sor":
        return ask(args[1], args[2])
    if len(args)>=2 and args[0]=="panel":
        return build(Path(args[1]),args[2:])
    if not args:
        return {"surum":VERSION,"komutlar":["firsat --dosya TABLO.csv --yerel-izin","firsat --ornek","model-denetle --dosya TASLAK.json --yerel-izin","model --dosya TASLAK.json --yerel-izin","model --ornek","atolye-form --cikti FORM.xlsx","atolye --dosya FORM.xlsx --yerel-izin --ay YYYY-AA --kesim YYYY-AA-GG","atolye --ornek","atolye-sina --dosya FORM.xlsx --yerel-izin","atolye-sina --ornek","karne --kayit KLASÖR --dosya FORM.xlsx --yerel-izin","saha-akis akis1","saha-akis-dogrula akis1","erken-uyari uyari1","erken-uyari-dogrula uyari1","yatirim yatirim1","yatirim-dogrula yatirim1","yatirim-butce","yatirim-belge KAYIT belge1","rams rams1","rams-dogrula rams1","rota rota1","rota-dogrula rota1","kaynak kesinti1","kaynak-dogrula kesinti1","saha deney1","saha-dogrula deney1","panel yeni.html","kiyas --dosya girdi.json --yerel-izin","coz cp-sat","coz highs","yorumla METİN","sor rail METİN","kontrol","yatirim","katalog","optimizasyon","tahmin","alan","yayin","dene","kuyruk","kesfet"]}
    if args[0] in ("firsat", "model", "model-denetle"):
        import firsat, model
        return firsat.run(args[1:]) if args[0]=="firsat" else model.run(args)
    if args[0] in KUTUPHANE:
        import kutuphane
        return kutuphane.run(args)
    if args[0] == "pano":
        import pano
        return pano.run(args)
    if args[0] == "canli":
        import canli
        return canli.run(args)
    if args[0] in ("eniyi", "eniyi-denetle"):
        import eniyi
        return eniyi.run(args)
    if args[0] in ATOLYE:
        import atolye_komut
        return atolye_komut.run(args)
    if args[0] in ("saha-akis", "saha-akis-dogrula"):
        from akis_report import run
        return run(args[1:], verify=args[0]=="saha-akis-dogrula")
    if args[0] in ("erken-uyari", "erken-uyari-dogrula"):
        from erken_report import run
        return run(args[1:], verify=args[0]=="erken-uyari-dogrula")
    # Klasör adı verilirse filo yatırım deneyi açılır. Seçenekle veya tek başına gelen yatirim eski ufuk hesabıdır.
    if args[0]=="yatirim-dogrula" or args[0]=="yatirim" and len(args)>1 and not args[1].startswith("--"):
        from yatirim_report import run
        return run(args[1:], verify=args[0]=="yatirim-dogrula")
    if args[0]=="yatirim-butce":
        from yatirim_report import butce
        return butce(args[1:])
    if args[0]=="yatirim-belge":
        from yatirim_belge import run
        return run(args[1:])
    if args[0] in ("rams", "rams-dogrula"):
        from rams_report import run
        return run(args[1:], verify=args[0]=="rams-dogrula")
    if args[0] in ("rota", "rota-dogrula"):
        from rota_report import run
        return run(args[1:], verify=args[0]=="rota-dogrula")
    if args[0] in ("kaynak", "kaynak-dogrula"):
        from outage_report import run
        return run(args[1:], verify=args[0]=="kaynak-dogrula")
    if args[0] in ("saha", "saha-dogrula"):
        from study import run
        return run(args[1:], verify=args[0]=="saha-dogrula")
    if args[0]=="kiyas":
        from comparison import sector_comparison
        return sector_comparison(args[1:])
    if args[0]=="coz":
        import solvers
        return solvers.calistir(args[1:])
    if args[0] in ("yatirim","katalog"):
        import horizon
        if len(args)>1 and args[0]=="yatirim":
            from comparison import read_args
            return horizon.plan(read_args(args[1:]))
        return horizon.calistir(args)
    if args[0]=="optimizasyon":
        import optimize
        return optimize.calistir(args[1:])
    if args[0]=="tahmin":
        import forecast
        return forecast.calistir(args[1:])
    if args[0]=="alan":
        import sectors
        return sectors.calistir(args[1:])
    if args[0]=="yayin":
        import publish
        return publish.calistir(args[1:])
    if args[0] in ("kesfet","dene","yuk","dogrula","izle","kuyruk","yonlendir","butce","form"):
        return task(args)
    raise ValueError("Geçersiz istek. Komut listesi için lab.py çalıştırın.")


def yazdir(sonuc):
    """İç bölümün sonucunu ekrana yazan tek yer. Satır sonu her sistemde aynıdır."""
    for akis, metin, hata in ((sys.stdout, sonuc.ekran, "ssp-json"), (sys.stderr, sonuc.hata, "backslashreplace")):
        if metin:
            if hasattr(akis, "reconfigure"):
                akis.reconfigure(errors=hata, newline="\n")
            akis.write(metin)
            akis.flush()
    return sonuc.kod


def calistir(args, icten=False):
    """Komutu yürütür, çıkış kodunu döner. icten: studio.py girişi, komut ne olursa olsun iç bölümden geçer ve lab seçenek denetimi koşmaz. Kodlar eskisiyle aynıdır: 0 tamam, 1 eksik paket veya sınıflanmamış hata, 2 durdurulan işlem."""
    yerel, kayit = yerel_istendi(args), None
    try:
        import tani
        komut = args[2:3] if args[:1]==[tani.SECENEK] else args[:1]
        # Yönlendirilen çıktının kodlaması bir harfi yazamazsa iş bittikten sonra hata verilmez, harf JSON kaçışıyla yazılır.
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(errors="ssp-json")
        if icten or yerel or komut and komut[0] in KAPSAM:
            import ic
            return yazdir(ic.calistir(args, studio=icten))
        args, kayit = tani.ayir(args)
        print(json.dumps(main(args), ensure_ascii=False, allow_nan=False,indent=2))
        return 0
    except (Exception, KeyboardInterrupt) as error:
        import tani  # Ctrl+C yukarıdaki içe aktarma sırasında da gelebilir.
        kod, metin, _ = tani.rapor(error, args, VERSION, kayit, yerel)
        sys.stderr.write(metin)
        return kod


if __name__=="__main__":
    sys.exit(calistir(sys.argv[1:]))

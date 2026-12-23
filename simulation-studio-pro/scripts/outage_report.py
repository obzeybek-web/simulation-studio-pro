"""Standalone, synthetic Y3 sensitivity exercise. No user data or network I/O."""
import hashlib
import json
import tempfile
from pathlib import Path

from comparison import local_path
from horizon import gerekli as check, oku
from outage import evaluate, matrix
from site_plan import digest
from study import bind

ROOT = Path(__file__).resolve().parents[1]
LOSSES = (0, 1, 2, 3, 4, None)


def curves(data, code, row, key):
    """Compress two constant daily increments, not sampled yearly totals."""
    output = []
    year = row["yil"]
    for loss in LOSSES:
        pair = []
        for common in (False, True):
            def run(n):
                return evaluate(data, code, year, key, n, loss, common)

            first, last = run(1), run(row["gun"])
            crossing = first["ortak_kesisim"] and data["ortak_gun"]
            rest = row["gun"] - crossing
            extra = last["ek"] - crossing * first["ek"]
            check((not rest and not extra) or (rest and extra % rest == 0),
                  "Kesinti hesabı uzlaşmadı.")
            pair.append([first["ek"], extra // rest if rest else 0, last["azami_gun"]])
        output.append(pair)
    return output


def experiment():
    sample = ROOT / "examples"
    site = oku(sample / "site.json", True)
    origin = bind(site, oku(sample / "archive.json", True))
    data = matrix(site)
    check(data["secim"] and "Y" in data["planlar"], "Örnek plan eksik.")
    # Python computes the daily slopes and the threshold for each combination.
    indexed = {code: [{k: curves(data, code, r, k) for k in data["kaynaklar"]}
                      for r in rows] for code, rows in data["planlar"].items()}
    out = dict(sema="y3-kesinti-1", kaynak_deney=origin["deney"], veri="sentetik",
               saha_onayi=False, matris=data, kayiplar=LOSSES, egri=indexed)
    out["deney"] = digest(out)
    return out


def bundle():
    payload = experiment()
    doc = (ROOT / "assets" / "outage.html").read_text(encoding="utf8")
    content = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    safe = content.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    check(doc.count("@@DATA@@") == 1, "Şablon geçersiz.")
    return payload["deney"], {"kesinti.json": (content+"\n").encode(),
                             "kesinti.html": doc.replace("@@DATA@@", safe).encode()}


def run(args, verify=False):
    check(len(args) == 1 and not args[0].startswith("--"), "Tek bir klasör seçin.")
    dest = local_path(args[0])
    check(dest.is_dir() if verify else (dest.parent.is_dir() and not dest.exists()),
          "Çıktı klasörünü denetleyin.")
    signature, files = bundle()
    if verify:
        check({p.name for p in dest.iterdir()} == set(files), "Dosya kümesi değişti.")
        for name, blob in files.items():
            p = local_path(dest / name)
            check(p.is_file() and p.stat().st_size == len(blob) and p.read_bytes() == blob,
                  "Kayıt yeniden üretilemedi.")
    else:
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            folder = Path(tmp) / "results"
            folder.mkdir()
            for name, blob in files.items():
                (folder / name).write_bytes(blob)
            folder.rename(dest)
    return dict(deney=signature, saha_onayi=False, veri="sentetik",
                islem="yeniden doğrulandı" if verify else "oluşturuldu",
                dosyalar={n: hashlib.sha256(b).hexdigest() for n, b in files.items()})

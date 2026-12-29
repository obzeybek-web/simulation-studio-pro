"""three.min.js dosyasini r187 tabani, cekirdek.js ve modeller.glb ile kurar."""
import base64, json, struct, sys
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
ISARET_CEKIRDEK = b"\n/*SSP-CEKIRDEK*/\n"
ISARET_MODELLER = b"\n/*SSP-MODELLER*/\n"
MODELLER = frozenset(("lokomotif", "vagon", "bina", "hat", "kopru", "usta", "vinc", "raf"))

def _yollar(kok=None):
    d = (Path(kok) if kok is not None else KOK) / "assets"
    return d / "three.min.js", d / "cekirdek.js", d / "modeller.glb"

def _model_eki(glb):
    return b'SSP3B.yukle("' + base64.b64encode(glb) + b'");\n'

def kur(kok=None):
    three_y, cekirdek_y, glb_y = _yollar(kok)
    taban = three_y.read_bytes().split(ISARET_CEKIRDEK, 1)[0]
    cekirdek = cekirdek_y.read_bytes()
    if not taban or ISARET_CEKIRDEK in cekirdek or ISARET_MODELLER in cekirdek:
        raise ValueError("Gecersiz taban veya cekirdek icerigi")
    three_y.write_bytes(taban + ISARET_CEKIRDEK + cekirdek + ISARET_MODELLER + _model_eki(glb_y.read_bytes()))
    return three_y

def denetle(kok=None):
    three_y, cekirdek_y, glb_y = _yollar(kok)
    mevcut, cekirdek, glb = three_y.read_bytes(), cekirdek_y.read_bytes(), glb_y.read_bytes()
    if mevcut.count(ISARET_CEKIRDEK) != 1:
        raise ValueError("SSP-CEKIRDEK isareti eksik veya yinelenmis")
    taban, kalan = mevcut.split(ISARET_CEKIRDEK, 1)
    if not taban or kalan.count(ISARET_MODELLER) != 1:
        raise ValueError("Taban bos veya SSP-MODELLER isareti bozuk")
    cekirdek_p, model_p = kalan.split(ISARET_MODELLER, 1)
    if cekirdek_p != cekirdek or model_p != _model_eki(glb):
        raise ValueError("three.min.js parcalari kaynak dosyalarla uyusmuyor")
    if len(glb) < 28 or glb[:4] != b"glTF" or struct.unpack_from("<I", glb, 4)[0] != 2 or glb[16:20] != b"JSON":
        raise ValueError("modeller.glb basligi gecersiz")
    bin_bas = 20 + struct.unpack_from("<I", glb, 12)[0]
    if bin_bas + 8 > len(glb) or glb[bin_bas + 4:bin_bas + 8] != b"BIN\x00" or bin_bas + 8 + struct.unpack_from("<I", glb, bin_bas)[0] > len(glb):
        raise ValueError("modeller.glb BIN parcasi gecersiz")
    adlar = {d.get("name") for d in json.loads(glb[20:bin_bas]).get("nodes", [])}
    if not MODELLER.issubset(adlar):
        raise ValueError("modeller.glb eksik model: " + ", ".join(sorted(MODELLER - adlar)))
    return {"taban": len(taban), "cekirdek": len(cekirdek_p), "glb": len(glb), "toplam": len(mevcut)}

if __name__ == "__main__":
    if "--denetle" not in sys.argv[1:]:
        kur()
    denetle()

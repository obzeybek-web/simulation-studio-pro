"""Müdahale denetimi, boş müdahale eşitliği, çekim çözümü ve motor.js Node eşitliği."""
import base64, json, random, shutil, struct, subprocess, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import dil, motor
from test_dil import S, U, asama, kaynak, model as kur, tur

TEMEL = kur([tur("T1", S(5), S(3))], [kaynak("K1", 1)], [asama("A1", "K1")], ufuk=40, isinma=0, tekrar=1)
VK, VE, VO = TEMEL["kural"], TEMEL["esitlik"], TEMEL["turler"][0]["oncelik"]
OLCU = lambda ad, t=None, k=None, e=None: {"ad": ad, "tur": t, "kaynak": k, "esik": e}
MUD = lambda t="kapat", k="K1", an=5, s=4, a=None: {"tur": t, "kaynak": k, "an": an, "sure": s, "adet": a}

def rastgele_ornek(rng, no):
    dag = lambda: rng.choice([S(rng.choice([2, 3, 4.5, 6])), U(rng.choice([3, 5, 7.5])),
                              {"dagilim": "duzgun", "alt": 1, "ust": rng.choice([3, 5, 6.5])},
                              {"dagilim": "ucgen", "alt": 1, "tepe": 2.5, "ust": rng.choice([4, 6])},
                              {"dagilim": "erlang", "k": rng.choice([2, 3]), "ortalama": rng.choice([3, 5])}])
    nk, na, nt = rng.choice([1, 2]), rng.choice([1, 2]), rng.choice([1, 2])
    ufuk = None if no % 5 == 0 else rng.choice([30, 45, 60])
    isinma = 0 if ufuk is None else rng.choice([0, 0, 5, 10])
    kaynaklar = [{**kaynak(f"K{j + 1}", rng.choice([1, 2])), "vardiya": None if ufuk is None else rng.choice(
        [None, None, {"dongu": None, "acik": [[0, 12], [18, ufuk]]}, {"dongu": 24, "acik": [[0, 16]]}])} for j in range(nk)]
    ham_asama = [asama("A1", *(k["ad"] for k in kaynaklar))] if na == 1 else [asama("A1", "K1"), asama("A2", "K2" if nk == 2 else "K1")]
    asamalar = [{**a, "sinir": rng.choice([None, None, 1, 2])} for a in ham_asama]
    turler = [dict(tur(f"T{j + 1}", gelis := (None if ufuk is None else dag()), s0 := dag(), sabir=rng.choice([None, None, S(4), U(5)])),
                   sure=[s0] if na == 1 else [s0, None if (nt == 2 and j == 1 and rng.random() < 0.4) else dag()],
                   oncelik=VO + (j if rng.random() < 0.5 else 0), ilk=None if gelis is None else rng.choice([None, 0, 1.5])) for j in range(nt)]
    isler = None if (ufuk is not None and rng.random() >= 0.4) else [
        {"ad": f"J{n + 1}", "tur": turler[n % nt]["ad"], "an": round(rng.uniform(0, 20 if ufuk is None else ufuk - 5), 1),
         "sure": None if rng.random() < 0.7 else [None if d is None else round(rng.uniform(1, 5), 1) for d in turler[n % nt]["sure"]],
         "kaynaklar": [kaynaklar[0]["ad"]] if (na == 1 and nk == 2 and rng.random() < 0.3) else None}
        for n in range(rng.randint(4, 8))]
    k0 = kaynaklar[0]["ad"]
    olculer = ([OLCU("bekleme_ort"), OLCU("bekleme_en_uzun", t=turler[0]["ad"]), OLCU("biten"), OLCU("sistem_ort"),
                OLCU("kuyruk_ort"), OLCU("doluluk", k=k0), OLCU("kaynak_adedi", k=k0), OLCU("asan_pay", e=3)]
               + [OLCU("red_pay")] * any(a["sinir"] is not None for a in asamalar)
               + [OLCU("terk_pay")] * any(t["sabir"] is not None for t in turler) + [OLCU("son_bitis")] * (ufuk is None))
    olculer = rng.sample(olculer, 6)
    sec = rng.choice(["yok", "adet", "kural"])
    karar = None if sec == "yok" else ({"alan": "adet", "kaynak": k0, "secenekler": [1, 2]} if sec == "adet" else {"alan": "kural", "kaynak": None, "secenekler": [VK, "kisa"]})
    m = kur(turler, kaynaklar, asamalar, isler=isler, ufuk=ufuk, isinma=isinma, tekrar=1, olculer=olculer)
    m.update(kural=rng.choice([VK, "kisa"]), esitlik=rng.choice([VE, "kisa"]), tasma=rng.choice([True, False]), karar=karar,
             amac=None if karar is None else {"yon": "kucult", "olcu": OLCU("bekleme_ort")},
             kisitlar=[] if no % 2 else [{"olcu": OLCU("doluluk", k=k0), "sinir": "en_cok", "deger": 0.9}], tohum=100 + no)
    m["tekrar"] = 1 if dil.belirli(m) else 10
    mud = [MUD(mt, rng.choice(kaynaklar)["ad"], rng.choice([0, 5, 10, 15, 20]), rng.choice([None, 5, 8.5]), None if mt == "kapat" else rng.choice([1, 2]))
           for mt in (rng.choice(["kapat", "ekle"]) for _ in range(rng.randint(0, 3)))]
    return m, (None if karar is None else rng.choice([0, 1])), mud

class Mudahale(unittest.TestCase):
    def test_denetim(self):
        motor.mudahale_denetle(TEMEL, [MUD("kapat", an=0, s=None), MUD("ekle", an=10, s=5, a=20)] * 4)
        hatali = [(None, "/"), ([MUD()] * 9, "/"), (["x"], "/0"), ([{}], "/0"), ([{**MUD(), "ek": 1}], "/0"),
                  ([MUD(t="sil")], "/0/tur"), ([MUD(k="Yok")], "/0/kaynak"), ([MUD(an=-1)], "/0/an"), ([MUD(an=40)], "/0/an"),
                  ([MUD(an=True)], "/0/an"), ([MUD(an=float("nan"))], "/0/an"), ([MUD(s=0)], "/0/sure"), ([MUD(s=-2)], "/0/sure"),
                  ([MUD(s=True)], "/0/sure"), ([MUD("kapat", a=1)], "/0/adet"), ([MUD("ekle", a=None)], "/0/adet"),
                  ([MUD("ekle", a=0)], "/0/adet"), ([MUD("ekle", a=21)], "/0/adet"), ([MUD("ekle", a=1.0)], "/0/adet")]
        for liste, yol in hatali:
            with self.subTest(yol=yol, liste=liste):
                with self.assertRaises(dil.ModelHatasi) as h:
                    motor.kos(TEMEL, mudahale=liste)
                self.assertIn("MUDAHALE", f"{h.exception} {getattr(h.exception, 'kod', '')}")
                self.assertIn(yol, f"{h.exception} {getattr(h.exception, 'yol', '')}")

    def test_bos_ve_etki(self):
        taban = motor.kos(TEMEL, iz=True)
        self.assertEqual(motor.kos(TEMEL, iz=True, mudahale=[]), taban)
        self.assertEqual(motor.kos(TEMEL, iz=True, mudahale=()), taban)
        self.assertGreaterEqual(motor.kos(TEMEL, iz=True, mudahale=[MUD("kapat", an=0, s=12)])["iz"][0]["baslangic"], 12)
        m = kur([tur("T1", None, S(10))], [kaynak("K1", 1)], [asama("A1", "K1")],
                isler=[{"ad": f"J{i}", "tur": "T1", "an": 0, "sure": None, "kaynaklar": None} for i in range(2)], ufuk=None, isinma=0, tekrar=1)
        ekli = motor.kos(m, iz=True, mudahale=[MUD("ekle", an=0, s=5, a=1)])
        self.assertEqual(([s["birim"] for s in ekli["iz"]], ekli["son"]), ([1, 2], 10))

    def test_cekim_cozum(self):
        t = {**tur("T1", U(6), U(4)), "ilk": 0}
        m = {**kur([t], [kaynak("K1", 1)], [asama("A1", "K1")], ufuk=40, isinma=0, tekrar=10), "tohum": 7}
        ham_b = base64.b64decode(motor.cekimler(m, 0)["uretilen"][0])
        ham = struct.unpack(f"<{len(ham_b) // 8}d", ham_b)
        isler = [{"ad": f"G{i + 1}", "tur": "T1", "an": ham[2 * i], "sure": [ham[2 * i + 1]], "kaynaklar": None} for i in range(len(ham) // 2)]
        coz = kur([tur("T1", None, S(1))], [kaynak("K1", 1)], [asama("A1", "K1")], isler=isler, ufuk=40, isinma=0, tekrar=1)
        a, b = motor.kos(m, iz=True), motor.kos(coz, iz=True)
        self.assertEqual((a["olculer"], a["son"], a["sayim"]), (b["olculer"], b["son"], b["sayim"]))
        self.assertEqual([{k: v for k, v in s.items() if k != "is"} for s in a["iz"]], [{k: v for k, v in s.items() if k != "is"} for s in b["iz"]])

    def test_node_esitlik(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node bulunamadı")
        rng, girdi, beklenen = random.Random(2026), [], []
        for i in range(50):
            m, sec, mud = rastgele_ornek(rng, i)
            girdi.append({"model": m, "acik": motor.acik(m), "cekim": motor.cekimler(m, 0), "secenek": sec, "mudahale": mud})
            beklenen.append(motor.kos(m, secenek=sec, tekrar=0, iz=True, mudahale=mud))
        js = ('const fs=require("fs"),vm=require("vm");vm.runInThisContext(fs.readFileSync(process.argv[2],"utf8"));'
              'const d=JSON.parse(fs.readFileSync(process.argv[3],"utf8"));'
              'process.stdout.write(JSON.stringify(d.map(x=>globalThis.SSPMotor.kos(x.model,x.acik,globalThis.SSPMotor.hazirla(x.cekim),x.secenek,x.mudahale,true))));')
        with tempfile.TemporaryDirectory() as td:
            yol, betik = Path(td) / "modeller.json", Path(td) / "kos.cjs"
            yol.write_text(json.dumps(girdi, ensure_ascii=False), encoding="utf-8")
            betik.write_text(js, encoding="utf-8")
            r = subprocess.run([node, str(betik), str(ROOT / "assets/motor.js"), str(yol)], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        js_sonuc, py_sonuc = json.loads(r.stdout), json.loads(json.dumps(beklenen))
        self.assertEqual(len(js_sonuc), 50)
        for i, (a, b) in enumerate(zip(py_sonuc, js_sonuc)):
            self.assertEqual(b, a, f"model {i}")

if __name__ == "__main__":
    unittest.main()

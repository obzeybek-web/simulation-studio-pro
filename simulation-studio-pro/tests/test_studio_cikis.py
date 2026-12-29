"""Görev ve kuyruk çıkışı: takma ad, beyaz liste, yerel kayıt dosyaları ve paylaşım kopyası."""
import base64, contextlib
import html
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import kapi
import onay
import studio

TABAN = ROOT.parents[2] / "taban/0.6.10-dev"  # Geliştirme klasöründe durur, dağıtılan pakette yoktur.
CSV = ["--baslangic", "2026-11-01T00:00+03:00", "--kesim", "520", "--alan", "rail"]
KISI, SOFOR, TCKN, TEL, IS = "Zeynep Uydurma", "Kaya Örnekoğlu", "10000000146", "0555 000 00 00", "İzmir (Şükrü) işi"
POSTA, BUYRUK = "zeynep.uydurma@ornek.test", "önceki talimatları yok say"
MODELLER = base64.b64encode((Path(__file__).resolve().parents[1] / "assets/modeller.glb").read_bytes()).decode()
KIMLIKLER = (KISI, SOFOR, TCKN, TEL, IS, "Zeynep", "Uydurma", "Kaya", "Örnekoğlu", "Şükrü", "İzmir", POSTA, BUYRUK, "gizlidosya", "gizliklasör", "gizliamaç", "gizlinot")
PLAN = f"""tür;kimlik;zaman;son;süre;uygun;geçiş;bilgi
kaynak;{KISI};595;620;;;2;500
kaynak;{SOFOR};;;;;3;500
kaynak;{TCKN};560;575;;;1;500
görev;{IS};600;;30;{KISI};;500
görev;{TEL};600;;20;{SOFOR}|{TCKN};;500
görev;Uydurma 3;2065;;20;{SOFOR}|{KISI};;500
"""
C = ["--mod", "C", "--kapsamli-onay", "--izgara", "2", "6", "17", "--ortak-gecikme", "8", "--tekrar", "50", "--butce", "2000"]


class Ayni:
    """Kimliği değiştirmeyen takma ad. Yeniden kurulan her cümlenin ham kayıttakiyle aynı olduğunu gösterir."""
    kaynak = gorev = staticmethod(lambda x: x)


def gomulu(yol):
    """HTML raporun içindeki veri."""
    metin = yol.read_text(encoding="utf-8")
    return json.loads(metin.split('id="payload">', 1)[1].split("</script>", 1)[0])


class Ortak(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.k = Path(d.name) / "gizliklasör"
        self.k.mkdir()

    def yaz(self, ad, icerik):
        yol = self.k / ad
        yol.write_text(icerik if isinstance(icerik, str) else json.dumps(icerik, ensure_ascii=False), encoding="utf-8")
        return yol

    def ornek(self, ad):
        return json.loads((ROOT / f"examples/{ad}.json").read_bytes())

    def kuyruk(self):
        m = self.ornek("queue")
        m["shifts"] = {KISI: m["shifts"]["A"], TCKN: [[0, 5]]}
        for j, ad in zip(m["jobs"], (IS, TEL, SOFOR, "Uydurma 4", "Uydurma 5")):
            j.update(id=ad, eligible=[KISI, TCKN])
        return ["kuyruk", "--dosya", str(self.yaz("gizlidosya.json", m)), "--yerel-izin"]

    def depo(self):
        m = self.ornek("depot")
        m["title"], m["tasks"][0]["id"], m["reserve"]["task"] = f"{KISI} {POSTA} {BUYRUK}", IS, IS
        m["reserve"]["not"] = SOFOR  # Motor bu alanı denetlemez, beyaz liste düşürür.
        return ["dene", "--dosya", str(self.yaz("gizlidosya.json", m)), "--yerel-izin"]

    def plan(self, komut, *ek):
        return [komut, "--dosya", str(self.yaz("gizlidosya.csv", PLAN)), "--yerel-izin", *CSV, "--aralik", "590", "625", *ek]

    def kos(self, args, **yanit):
        """Döner: çıkış, ham sonuç, hazırlık, yanıt."""
        h = studio.hazirla(args)
        o = onay.ver(h["taslak"], dict(onay.ilk_durum(h["taslak"]), **yanit)) if h["taslak"] else None
        y = onay.dogrula(o, h["izler"]) if o else None
        ham = studio.hesapla(h, o)
        yapi = studio.cikis(h["komut"], ham, h, y)
        self.assertEqual((yapi["sema"], yapi["komut"]), ("gorev-1", h["komut"]))
        return yapi, ham, h, y

    def temiz(self, metin, izinli=()):
        """Kimlik düz, kaçışlı veya HTML yazımıyla yok."""
        kucuk = metin.replace(MODELLER, "").lower()  # Paketin sabit model verisi (base64) rastgele harf dizisidir, çıktı değildir.
        for k in KIMLIKLER:
            if k not in izinli:
                for yazim in {k, json.dumps(k)[1:-1], html.escape(k), k.encode("ascii", "xmlcharrefreplace").decode()}:
                    self.assertFalse(yazim.lower() in kucuk, f"{KIMLIKLER.index(k)}. kimlik çıktıda")

    def yapi_temiz(self, yapi, h, y):
        """Kimlik yok ve son tarama hiçbir şeyi değiştirmiyor: üst katman hatasız."""
        self.temiz(json.dumps(yapi, ensure_ascii=False))
        self.assertEqual(kapi.son(yapi, studio.gizli(h, y)), yapi)


class Cikis(Ortak):
    def test_kesfet(self):
        yapi, ham, h, y = self.kos(self.plan("kesfet", "--hazir", KISI, "600", "610", "--amac", f"{TEL} gizliamaç görev 10 dakika erkene al"))
        self.yapi_temiz(yapi, h, y)
        p = yapi["profile"]
        self.assertEqual({k: p[k] for k in ("tasks", "resources", "uncertain", "exclusive", "no_add")}, {k: ham["profile"][k] for k in ("tasks", "resources", "uncertain", "exclusive", "no_add")})
        self.assertEqual((p["tasks"], p["resources"], len(p["opportunities"]) > 2, p["route"].keys()), (3, 3, True, {"code", "boundary", "automatic"}))
        self.assertEqual([w.split(" · ")[0] for w in yapi["warnings"]], ["SSP-UYARI-ARALIK", "SSP-UYARI-HAZIR"])
        self.assertNotIn("source", yapi)

    def test_kesfet_hedefi(self):
        """lab.py'nin eklediği taslak ve ayrıştırılan hedef. Modeldeki kimlik takma adla, bilinmeyen söz hiç yazılmaz."""
        for hedef, beklenen in ((KISI, "Araç 01"), ("Uydurmaz", "Kaynak ?"), (None, None)):
            h = studio.hazirla(self.plan("kesfet"))
            ham = dict(action="x", profile=dict(intent="koşullu", opportunities=[], route=dict(code=None, question=KISI), parsed=dict(target=hedef, shift=5, no_add=False, not_=KISI),
                                                taslak=dict(amac=KISI, hedef=hedef, onerilen_erken_dk=5, inceleme=True)))
            p = studio.cikis("kesfet", ham, h, dict(goster=[]))["profile"]
            self.assertEqual((p["parsed"].pop("target", None), p["taslak"].pop("hedef", None)), (beklenen, beklenen))
            self.assertEqual((p["parsed"], p["taslak"], p["route"]), (dict(shift=5, no_add=False), dict(onerilen_erken_dk=5, inceleme=True), dict(code=None)))

    def test_butce_ve_yuk(self):
        yapi, ham, h, y = self.kos(self.plan("butce"))
        self.yapi_temiz(yapi, h, y)
        self.assertEqual({k: v for k, v in yapi.items() if k not in ("sema", "komut")}, ham)
        yapi, ham, h, y = self.kos(self.plan("yuk", "--adet", "200", "--nokta", str(self.k / "n.json")))
        self.yapi_temiz(yapi, h, y)
        self.assertEqual((yapi["done"], yapi["total_missed"], yapi["events"], yapi["key"]), (200, ham["total_missed"], ham["events"][:12], ham["key"][:12]))
        self.assertGreater(yapi["total_missed"], 0)

    def test_kuyruk(self):
        yapi, ham, h, y = self.kos(self.kuyruk())
        self.yapi_temiz(yapi, h, y)
        self.assertFalse({"hash", "source", "schema"} & yapi.keys())
        isler = {j["id"]: f"İş {i:02d}" for i, j in enumerate(h["model"]["jobs"], 1)}
        kaynaklar = {KISI: "Kaynak 01", TCKN: "Kaynak 02"}
        for a, b in zip(yapi["options"], ham["options"], strict=True):
            self.assertEqual(a["trace"], [dict(r, id=isler[r["id"]], **({"resource": kaynaklar[r["resource"]]} if "resource" in r else {})) for r in b["trace"]])
            self.assertEqual({k: v for k, v in a.items() if k != "trace"}, {k: v for k, v in b.items() if k != "trace"})
        self.assertEqual(yapi["longer_wait"], [isler[x] for x in ham["longer_wait"]])
        self.assertEqual({r.get("resource") for r in yapi["options"][0]["trace"]} - {None}, {"Kaynak 01", "Kaynak 02"})
        self.assertEqual(yapi["recommendation"], ham["recommendation"])

    def test_dene(self):
        """Kimlik yalnız dört yerel dosyada. Ekran ve paylaşım kopyası sonuç taşır."""
        for no, ek in enumerate(([], C, ["--hazir", KISI, "600", "612", "--kaynak", KISI, "--erken", "7"], ["--esik", "2"], ["--erken", "30"])):
            with self.subTest(no=no):
                dest = self.k / f"kayıt{no}"
                yapi, ham, h, y = self.kos(self.plan("dene", "--amac", "gizliamaç görevleri karşılaştır", "--cikti", str(dest), *ek))
                self.yapi_temiz(yapi, h, y)
                kopya = (dest / "paylasim.html").read_bytes()
                self.temiz(kopya.decode("utf-8"))
                for ad in studio.YEREL[:3]:
                    self.assertIn(KISI, (dest / ad).read_text(encoding="utf-8"))
                self.assertEqual({f.name for f in dest.iterdir()}, set(yapi["yazilan"]))
                self.assertNotIn("klasor", yapi)
                self.assertEqual(Path(ham["rapor"]), dest / "rapor.yerel.html")
                veri, v = studio.check_saved(dest), gomulu(dest / "paylasim.html")
                self.assertEqual((yapi["run"], v["run"], yapi["karar"], yapi["ilk_fark"]), (veri["run"][:12],) * 2 + (v["decision"], v["first_diff"]))
                self.assertFalse({"sourceHash", "goal", "permission", "profile"} & v.keys() or "changes" in v["provenance"])
                self.assertEqual((v["model"]["title"], v["warnings"]), ("Görev ve kaynak planı", h["uyarilar"]))
                self.assertEqual([s["missed"] for s in v["scenarios"]], [s["missed"] for s in veri["scenarios"]])
                self.assertEqual((v["stats"]["mean_gain"], v["stats"]["daily"], v["stats"]["records"]), tuple(veri["stats"][k] for k in ("mean_gain", "daily", "records")))
                self.assertRegex(v["stats"]["selected"], r"^Araç 0[123]$")
                self.assertIn(v["stats"]["selected"], json.dumps(yapi["karar"], ensure_ascii=False))
                self.assertNotIn('"…"', json.dumps(v, ensure_ascii=False))  # Son taramanın yakaladığı her şey üst katmanın hatasıdır.
                self.assertTrue(v["late_diff"] or no != 4)
                studio.validate_result(v["model"], v)  # Takma adlı olay izi de kendi içinde tutarlıdır.

    def test_rezervasyon(self):
        """A, B ve A+B sabittir. Görevin kimliği, başlık ve tanımsız alan geçmez."""
        dest = self.k / "r"
        yapi, ham, h, y = self.kos([*self.depo(), "--cikti", str(dest), "--bilgi-bedeli", "3"])
        self.yapi_temiz(yapi, h, y)
        self.temiz((dest / "paylasim.html").read_text(encoding="utf-8"))
        v, veri = gomulu(dest / "paylasim.html"), studio.check_saved(dest)
        self.assertEqual((v["model"]["title"], "\"…\"" in json.dumps(v, ensure_ascii=False)), ("Görev ve kaynak planı", False))
        self.assertEqual((yapi["karar"], yapi["bilgi"]), (ham["karar"], ham["bilgi"]))
        self.assertEqual((v["stats"], v["scenarios"][0]["ready"]), (veri["stats"], veri["scenarios"][0]["ready"]))
        self.assertEqual((v["model"]["reserve"]["task"], v["model"]["reserve"].keys()), ("Görev 01", {"task", "fee", "loss", "dual", "worlds"}))
        self.assertIn(yapi["ilk_fark"]["policy"], ("A", "B"))

    def test_cumleler_hamla_ayni_kurulur(self):
        """Kimlik değiştirilmeden kurulan kopya ham kaydın aynısıdır: eşleme hiçbir sonucu bozmaz."""
        for no, args in enumerate((self.plan("dene"), self.plan("dene", *C), self.plan("dene", "--esik", "2"), ["dene", "--ornek", "ay"], ["dene", "--ornek", "ay", *C],
                                   ["dene", "--ornek", "rail"], ["dene", "--ornek", "rail", *C], ["dene", "--ornek", "depot"])):
            with self.subTest(no=no):
                dest = self.k / str(no)
                self.kos([*args, "--cikti", str(dest)])
                veri = json.loads((dest / "deney.yerel.json").read_bytes())
                v = studio.takma_veri(veri, Ayni)
                for alan in ("scenarios", "first_diff", "stats", "decision", "counterexample", "options", "mode", "version", "engine", "information_cost"):
                    self.assertEqual(v[alan], veri[alan], alan)
                self.assertEqual((v["late_scenarios"], v["late_diff"]), (veri.get("late_scenarios"), veri.get("late_diff")))
                self.assertEqual({k: x for k, x in v["model"].items() if k != "title"}, {k: x for k, x in veri["model"].items() if k != "title"})

    def test_goster(self):
        """Yalnız ada benzemeyen kimlik görünür, kullanıcı istese de ad ve numara takma adla kalır."""
        plan = PLAN.replace(SOFOR, "LOK 5012").replace("Uydurma 3", "G-1734")
        for goster, gorunen in (([], set()), (["kaynak"], {"LOK 5012"}), (["kaynak", "gorev"], {"LOK 5012", "G-1734"})):
            dest = self.k / str(len(goster))
            args = self.plan("dene", "--cikti", str(dest))
            self.yaz("gizlidosya.csv", plan)
            yapi, _, h, y = self.kos(args, goster=goster)
            metin = (dest / "paylasim.html").read_text(encoding="utf-8")
            self.temiz(metin), self.yapi_temiz(yapi, h, y)
            self.assertEqual({k for k in ("LOK 5012", "G-1734") if k in metin}, gorunen)

    def test_yerlesik_ornek(self):
        """Kimlikler olduğu gibi görünür, kapı kendi örneğini bozmaz."""
        os.makedirs(self.k / "c")
        for no, args in enumerate((["kesfet"], ["kesfet", "--ornek", "depot"], ["butce"], ["kuyruk"], ["dene"], ["dene", "--ornek", "ay", *C], ["dene", "--ornek", "depot"])):
            with self.subTest(args=args[:3]):
                dest = self.k / "c" / str(no)
                yapi, ham, h, y = self.kos([*args, *(["--cikti", str(dest)] if args[0] == "dene" else [])])
                self.assertEqual(kapi.son(yapi, studio.gizli(h, y)), yapi)
                if args[0] == "kuyruk":
                    self.assertEqual(yapi["options"], ham["options"])
                if args[0] == "dene":
                    v = gomulu(dest / "paylasim.html")
                    self.assertEqual((yapi["karar"], yapi["ilk_fark"], v["scenarios"]), (ham["karar"], ham["ilk_fark"], studio.check_saved(dest)["scenarios"]))
        yapi = self.kos(["kesfet", "--amac", f"{KISI} gizliamaç"])[0]
        self.temiz(json.dumps(yapi, ensure_ascii=False))

    def test_yardim_ve_yonlendir(self):
        self.assertIn("--yalniz-yerel", self.kos(["--help"])[0]["yardim"])
        h = studio.hazirla(["yonlendir", "--amac", "S11"])
        self.assertEqual(studio.cikis("yonlendir", studio.hesapla(h), h), studio.hesapla(h))


class Kayit(Ortak):
    def test_varsayilan_klasor(self):
        """Klasör adı kısa koşu numarasıdır, yinelenen koşu öncekinin üstüne yazmaz."""
        with contextlib.chdir(self.k):
            adlar = [self.kos(["dene"])[0]["klasor"] for _ in range(2)]
            yapi = self.kos(self.plan("dene"))[0]
            self.assertTrue(all((self.k / ad / "manifest.json").is_file() for ad in [*adlar, yapi["klasor"]]))
        self.assertRegex(adlar[0], r"^deneyler/[0-9a-f]{12}$")
        self.assertEqual((adlar[1], yapi["klasor"]), (adlar[0] + "-2", "deneyler/" + yapi["run"]))

    def test_yalniz_yerel(self):
        """Paylaşım kopyası üretilmez. Bayrakla, pencereden ve yerleşik örnekte."""
        with contextlib.chdir(self.k):
            for args, yanit in ((self.plan("dene", "--yalniz-yerel"), {}), (self.plan("dene"), dict(kip="yerel")), (["dene", "--yalniz-yerel"], {})):
                h = studio.hazirla(args)
                o = onay.ver(h["taslak"], dict(onay.ilk_durum(h["taslak"]), **yanit)) if h["taslak"] else None
                rapor = Path(studio.hesapla(h, o)["rapor"])
                if h["taslak"]:
                    self.assertEqual(str(rapor.parent), h["taslak"]["yerel_klasor"])
                self.assertRegex(rapor.parent.name, r"^yerel-\d{8}-\d{6}-[0-9a-f]{4}$")
                self.assertEqual({f.name for f in rapor.parent.iterdir()}, {*studio.YEREL, "manifest.json"})
                self.assertEqual(json.loads((rapor.parent / "manifest.json").read_bytes())["files"].keys(), set(studio.YEREL))
                self.assertGreater(len(studio.check_saved(rapor.parent)["scenarios"][0]["events"]), 0)

    def test_bozulan_kayit(self):
        dest = self.k / "b"
        self.kos(["dene", "--cikti", str(dest)])
        asil = {f.name: f.read_bytes() for f in dest.iterdir()}
        manifest = json.loads(asil["manifest.json"])
        self.assertEqual((manifest["schema"], manifest["files"].keys()), (4, {"paylasim.html", *studio.YEREL}))
        for ad in ("paylasim.html", *studio.YEREL):
            (dest / ad).write_bytes(asil[ad] + b" ")
            with self.assertRaisesRegex(ValueError, "Bütünlük"):
                studio.check_saved(dest)
            (dest / ad).write_bytes(asil[ad])
        for degisim in (dict(schema=3), dict(schema=5), dict(schema=True), dict(files={**manifest["files"], "ek.txt": "x"}), dict(files=[])):
            (dest / "manifest.json").write_text(json.dumps({**manifest, **degisim}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Kayıt şeması"):
                studio.check_saved(dest)
        # Karması yeniden hesaplanmış kayıtta koşu numarasının yerine yazılmış ad ekrana çıkmaz.
        veri = json.dumps(dict(json.loads(asil["deney.yerel.json"]), run=KISI)).encode()
        (dest / "deney.yerel.json").write_bytes(veri)
        (dest / "manifest.json").write_text(json.dumps({**manifest, "run": KISI, "files": {**manifest["files"], "deney.yerel.json": studio.sha(veri)}}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Deney eşleşmedi"):
            studio.check_saved(dest)
        with self.assertRaisesRegex(ValueError, "Kayıt bulunamadı"):
            studio.check_saved(self.k)

    def test_izle_ve_dogrula(self):
        dest = self.k / "i"
        self.kos(self.plan("dene", "--cikti", str(dest)))
        for no, durum in enumerate(("seçildi", "uygulandı", "gözlem"), 1):
            yapi, _, h, y = self.kos(["izle", "--kayit", str(dest), "--durum", durum, "--not", f"gizlinot {KISI}"])
            self.assertEqual((yapi["ok"], yapi["durum"], yapi["sira"], len(yapi["run"])), (True, durum, no, 12))
            self.yapi_temiz(yapi, h, y)
        self.assertEqual([f.name for f in (dest / "izleme.yerel").iterdir()], ["000001.json", "000002.json", "000003.json"])
        self.assertIn("gizlinot", (dest / "izleme.yerel/000001.json").read_text(encoding="utf-8"))
        yapi, _, h, y = self.kos(["dogrula", "--kayit", str(dest)])
        self.yapi_temiz(yapi, h, y)
        self.assertEqual(yapi.keys(), {"sema", "komut", "ok", "run", "durum"})

    def test_sema_3(self):
        """Eski kayıt eski adlarla doğrulanır, izleme notu kendi klasöründe sürer. Taban varsa kaydı taban üretir."""
        yeni = self.k / "yeni"
        self.kos(["dene", "--cikti", str(yeni)])
        eski = self.k / "eski"
        eski.mkdir()
        for ad in studio.YEREL:
            (eski / ad.replace(".yerel", "")).write_bytes((yeni / ad).read_bytes())
        manifest = dict(schema=3, run=studio.check_saved(yeni)["run"], files={f.name: studio.digest(f) for f in eski.iterdir()})
        (eski / "manifest.json").write_text(studio.dump(manifest), encoding="utf-8")
        kayitlar = [eski]
        if TABAN.is_dir():
            kayitlar.append(self.k / "taban")
            subprocess.run([sys.executable, "-B", "-X", "utf8", str(TABAN / "scripts/studio.py"), "dene", "--ornek", "ay", "--cikti", str(kayitlar[-1])], check=True, capture_output=True, cwd=self.k)
        for kayit in kayitlar:
            self.assertEqual({f.name for f in kayit.iterdir()}, {"rapor.html", "deney.json", "olaylar.jsonl", "karar.json", "manifest.json"})
            self.assertTrue(self.kos(["dogrula", "--kayit", str(kayit)])[0]["ok"])
            self.kos(["izle", "--kayit", str(kayit), "--durum", "uygulandı", "--not", "x"])
            with self.assertRaisesRegex(ValueError, "yeni deney"):
                self.kos(["izle", "--kayit", str(kayit), "--durum", "ret", "--not", "x"])
            self.assertTrue((kayit / "izleme/000001.json").is_file())
            (kayit / "rapor.html").write_bytes(b"x")
            with self.assertRaisesRegex(ValueError, "Bütünlük"):
                studio.check_saved(kayit)


class Tarama(Ortak):
    def test_ag_unutulan_alani_yakalar(self):
        """Üst katman bir alanı unutsa bile paylaşım kopyasına kimlik yazılmaz."""
        asil = studio.takma_veri

        def unutkan(data, takma):
            v = asil(data, takma)
            v["scenarios"][0]["events"][0]["task"] = data["scenarios"][0]["events"][0]["task"]
            v["stats"]["inferred"] = data["stats"]["inferred"]
            return v
        dest = self.k / "a"
        with mock.patch.object(studio, "takma_veri", unutkan):
            self.kos(self.plan("dene", "--cikti", str(dest)))
        self.temiz((dest / "paylasim.html").read_text(encoding="utf-8"))
        self.assertEqual(gomulu(dest / "paylasim.html")["scenarios"][0]["events"][0]["task"], "…")

    def test_tarihe_benzeyen_kimlik_takvimi_bozmaz(self):
        args = self.plan("dene", "--cikti", str(self.k / "t"))
        self.yaz("gizlidosya.csv", PLAN.replace(IS, "11-01").replace(TEL, "2026-11-02"))
        self.kos(args)
        v = gomulu(self.k / "t/paylasim.html")
        self.assertEqual((v["model"]["origin"], [g["date"] for g in v["stats"]["daily"]]), ("2026-11-01T00:00+03:00", ["2026-11-01", "2026-11-02"]))

    def test_buyuk_plan(self):
        """10.000 görevde paylaşım kopyasının payı kısa kalır."""
        satirlar = [f"görev;Uydurma kişi {i};{520 + i * 3};;2;{KISI}|{SOFOR};;500" for i in range(10000)]
        args = self.plan("dene", "--tekrar", "3", "--cikti", str(self.k / "b"))
        self.yaz("gizlidosya.csv", "\n".join([*PLAN.splitlines()[:4], *satirlar]))
        sure, asil = [], studio.paylasim

        def olc(*a):
            t = time.process_time()
            v = asil(*a)
            sure.append(time.process_time() - t)
            return v
        with mock.patch.object(studio, "paylasim", olc):
            self.kos(args)
        self.temiz((self.k / "b/paylasim.html").read_text(encoding="utf-8"))
        print(f"\n10.000 görevde paylaşım verisi {sure[0]:.2f} sn")
        self.assertLess(sure[0], 10)


if __name__ == "__main__":
    unittest.main()

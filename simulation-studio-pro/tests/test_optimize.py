import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import optimize as o


class Opt(unittest.TestCase):
    def setUp(self):
        self.v = o.oku()

    def test_yontemler(self):
        for ad in o.YONTEM:
            with self.subTest(ad=ad):
                tam = o.ara(dict(self.v,sure_ms=60000),ad,324)
                self.assertEqual((tam["durum"],tam["ihlal"],tam["alt_tl"]),("optimum",0,37))
                bos = o.ara(dict(self.v,talep=[500,500],sure_ms=60000),ad,324)
                self.assertEqual((bos["durum"],bos["secim"],bos["alt_tl"]),("uygunsuz",None,None))
                for sure,neden in [(0,"süre"),(60000,"deneme")]:
                    r = o.ara(dict(self.v,sure_ms=sure),ad,8)
                    self.assertEqual((r["durum"],r["neden"],r["alt_tl"]),("kesildi",neden,25))
                    self.assertLessEqual(r["denenen"],8)

    def test_tie_and_report(self):
        v = dict(self.v, sure_ms=60000)
        s = o.plan(v)["cevaplar"]["194"]["secim"]
        for method in o.YONTEM:
            self.assertEqual(o.ara(v,method,324)["secim"]["karar"],s["karar"])
        for k,value in [("kapasite",[0,0]), ("is_gun",0), ("servis",0),("kullanilabilirlik",0)]:
            with self.assertRaises(ValueError):
                o.denetle(dict(s, **{k:value}),v)

    def test_surekli(self):
        for t,d in [("LP",4),("NLP",0)]:
            self.assertEqual(o.surekli(t,2,9,500)["alt"],d)
            self.assertEqual(o.surekli(t,10,9,500)["durum"],"uygunsuz")
            self.assertEqual(o.surekli(t,2,9,0)["durum"],"kesildi")

    def test_cevap(self):
        r = o.plan(self.v)
        q = r["cevaplar"]
        self.assertEqual([q[str(i)]["amac_alt"] for i in range(191,198)],
                         [25,5,-60,37,-117,-195,-48])
        self.assertEqual(q["197"]["secim"]["ek_is"],12)
        self.assertEqual(r["saglam"]["amac_alt"],67)
        self.assertEqual(r["baz"]["ortalama_dk"],177)
        self.assertEqual(q["192"]["secim"]["toplam_bekleme_dk"],5290)
        self.assertEqual(q["196"]["secim"]["roi"],195/45)
        self.assertNotEqual(q["191"]["secim"]["kullanilabilirlik"],q["191"]["secim"]["servis"])
        with self.assertRaises(o.Hata):
            o.denetle(dict(q["194"]["secim"],gider_tl=0),self.v)
        self.assertIsNone(o.plan(dict(self.v,butce_tl=36))["cevaplar"]["194"]["secim"])

    def test_pareto(self):
        r = o.plan(self.v)
        tum = [o.olc(x,[40,20]) for x in o.UZAY if o.gider(x)<=120]
        def bastirir(a,b):
            fark = (a["gider_tl"]-b["gider_tl"], b["hizmet"]-a["hizmet"],
                    a["ortalama_dk"]-b["ortalama_dk"])
            return max(fark)<=0 and min(fark)<0
        self.assertEqual([s["karar"] for s in r["pareto"]],
                         [s["karar"] for s in tum if not any(bastirir(t,s) for t in tum)])

    def test_girdi(self):
        for deg in [dict(x=1),dict(deneme=True),dict(talep=[0,2]),dict(para="EUR"),dict(tohum=-2)]:
            with self.assertRaises(o.Hata):
                o.plan(dict(self.v,**deg))
        with self.assertRaises(o.Hata):
            o.oku(o.ORNEK)


if __name__ == "__main__":
    unittest.main()

"""Independent arithmetic, held inputs and end-to-end reproduction."""
import copy
import json
import sys
import tempfile
import unittest
from decimal import Decimal, localcontext
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import site_plan
import lab


class SiteTests(unittest.TestCase):
    def setUp(self):
        self.d=json.loads((ROOT/"examples/site.json").read_bytes())

    def test_enumeration(self):
        x=site_plan.calculate(self.d)
        self.assertEqual(x["sira"],["D13","D12"])
        self.assertEqual(len(x["planlar"]),22)
        self.assertEqual({k for k in x["planlar"]},
                         {p+s for p in "DY" for s in ("","1","2","3","4","12","13","14","23","24","34")})
        self.assertEqual(x["esik"]["ilk_gecis_kr"],745988)
        self.assertEqual(x["planlar"]["D13"]["npv_kr"],26478027)
        self.assertEqual(x["planlar"]["D12"]["npv_kr"],27224015)
        for code,plan in x["planlar"].items():
            with self.subTest(code=code),localcontext() as ctx:
                ctx.prec=32
                years=plan["yillar"]
                self.assertEqual([v["loko"] for v in years],[106,112,118,124,130])
                self.assertEqual([v["diger"] for v in years],[12]*5)
                ok=True
                present=Decimal(0)
                for j in range(5,0,-1):
                    row=years[j-1]
                    active=sum(int(i)<j for i in code[1:])
                    length=[365,366,365,365,365][j-1]
                    jobs=[7,9,10,11,12][j-1]
                    cap=min(8+2*active,8+2*(code[0]=='D')+2*(active==2))
                    missed=[sum(max(0,jobs-cap+int(t<shock)) for t in range(length))
                            for shock in (0,10)]
                    self.assertEqual((row["gun"],row["talep"],row["kapasite"],row["kademe"],
                                      row["normal"],row["ortak"]),(length,jobs,cap,active,*missed))
                    ok=ok and max(missed)<=12
                    capex=0 if str(j) not in code else [54000,72000][code.index(str(j))-1]
                    self.assertEqual(row["yatirim"],capex)
                    expense=(34000+2600*active+5400*(code[0]=='D')+1200*(str(j-1) in code)
                             +70*sum(missed)-(0,8100,18900)[active]*(j==5))
                    self.assertEqual(expense*100,row["net_kr"])
                    present=(present+expense)/Decimal("1.10")+capex
                self.assertEqual(plan["uygun"],ok)
                self.assertEqual(plan["npv_kr"],round(present*100))

    def test_limit(self):
        self.d["sinir"]=9
        r=site_plan.calculate(self.d)
        self.assertEqual(r["sira"],[])
        self.assertIsNone(r["en_iyi"])
        self.d["sinir"]=12
        self.d["butce"]=[0]*5
        self.assertIsNone(site_plan.calculate(self.d)["en_iyi"])
        self.d["sinir"]=1470
        self.assertEqual(site_plan.calculate(self.d)["en_iyi"],"Y")

    def test_inventory(self):
        for key in site_plan.LABELS:
            for amount in [0,1]:
                d=copy.deepcopy(self.d)
                d["kaynaklar"][key]=amount
                x=site_plan.calculate(d)
                self.assertEqual(x["planlar"]["Y"]["yillar"][0]["kapasite"],amount)
                self.assertEqual(x["planlar"]["Y"]["yillar"][0]["normal"],365*(7-amount))
        for change in ({"toplam":113},{"kaynak":"saha"},{"para":"USD"},{"iskonto_bp":True},
                       {"fiyat_yili":2029},{"devre":0},{"maliyet":0},{"butce":[1000]*4},
                       {"kademe":[0,0]},{"ortak_gun":366}):
            with self.assertRaises(ValueError):
                site_plan.calculate(self.d|change)

    def test_independent_load(self):
        self.d["gorev"][0]=7
        r=site_plan.calculate(self.d)
        self.assertEqual([w["acik"] for w in r["pencereler"]],[30,40,90,100,365,375])
        self.d["filo"]["L1"]+=7
        self.d["toplam"]+=7
        t=site_plan.calculate(self.d)
        self.assertEqual(t["pencereler"],r["pencereler"])
        self.assertEqual(t["planlar"]["Y"]["yillar"][-1]["loko"],139)

    def test_replay(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            dest=root/"ilk"
            args=["--dosya",str(ROOT/"examples/site.json"),"--arsiv",
                  str(ROOT/"examples/archive.json")]
            for extra in (args,args+["--yerel-i"],args+args+["--yerel-izin"]):
                with self.assertRaises(ValueError):
                    lab.main(["saha",str(dest),*extra])
                self.assertFalse(dest.exists())
            x=lab.main(["saha",str(dest),*args,"--yerel-izin"])
            y=lab.main(["saha-dogrula",str(dest)])
            self.assertFalse(y["saha_onayi"])
            self.assertEqual(x["dosyalar"],y["dosyalar"])
            for p in dest.iterdir():
                self.assertIn(x["deney"],p.read_text("utf8"))
            with self.assertRaises(ValueError):
                lab.main(["saha",str(dest)])
            (dest/"yerlesim.svg").write_bytes(b'bad')
            with self.assertRaises(ValueError):
                lab.main(["saha-dogrula",str(dest)])
            changed=root/"baska.json"
            changed.write_text(json.dumps(self.d|{"sinir":9}),encoding="utf8")
            z=lab.main(["saha",str(root/"ikinci"),"--dosya",str(changed),"--yerel-izin"])
            self.assertNotEqual(z["deney"],x["deney"])
            self.assertIsNone(z["karar"])
            self.assertEqual(site_plan.digest(self.d),site_plan.digest(copy.deepcopy(self.d)))

if __name__=="__main__":
    unittest.main()

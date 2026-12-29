import csv
import io
import json
import itertools
import random
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape

D = Path(__file__).resolve().parents[1]
sys.path[:0]=[str(D/"scripts"),str(D/"tests")]
import firsat_vaka as v
import studio
import reader
import engine


def make_xlsx(path, content, formula=False):
    # Minimal single-sheet fixture with text cells, no Office dependency.
    rows=[]
    for i,row in enumerate(csv.reader(io.StringIO(content),delimiter=";"),1):
        cells=[]
        for c,value in enumerate(row):
            if not value:
                continue
            body="<is><t>"+escape(value)+"</t></is>"
            if formula and i==2 and c==1:
                body="<f>SUM(1,2)</f>"
            cells.append('<c r="'+chr(65+c)+str(i)+'" t="inlineStr">'+body+'</c>')
        rows.append('<row r="'+str(i)+'">'+"".join(cells)+'</row>')
    with zipfile.ZipFile(path,"w") as z:
        z.writestr("xl/workbook.xml","<workbook><sheets><sheet name='plan'/></sheets></workbook>")
        z.writestr("xl/worksheets/sheet1.xml","<worksheet><sheetData>"+"".join(rows)+"</sheetData></worksheet>")


class TestStudio(unittest.TestCase):
    def setUp(self):
        f=tempfile.TemporaryDirectory()
        self.addCleanup(f.cleanup)
        self.temp=Path(f.name)
        self.rail=D/"examples/rail.json"
        self.args=dict(allow=True,origin="2027-01-04T00:00:00+03:00",cutoff=540,kind="rail")

    def test_language(self):
        self.assertEqual(reader.minutes("1,5 saat"),90)
        self.assertEqual(reader.parse_money("1.234,50 TL",2026),dict(kurus=123450,currency="TRY",year=2026))
        m,_,_=reader.read(self.rail,allow=True)
        self.assertTrue(reader.profile(m,"Ekip ekleme")["no_add"])
        self.assertEqual(reader.profile(m,"en ucuz yatırım")["intent"],"uzmanlık gerekli")
        for x in ["-1","6.5 gün","24:00","0,25 dk"]:
            with self.assertRaises(ValueError):
                reader.minutes(x)

    def test_table_parity(self):
        path = D/"examples/plan.csv"
        x=self.temp/"çizelge.xlsx"
        make_xlsx(x,path.read_text(encoding="utf8"))
        results=[]
        for p in [self.rail,path,x]:
            m,_,_=reader.read(p,**self.args)
            r=engine.run(m)
            results.append([(e["task"],e["at"],e["resource"]) for s in r["scenarios"] for e in s["events"]])
        self.assertEqual(results[0],results[1])
        self.assertEqual(results[0],results[2])
        make_xlsx(x,path.read_text(encoding="utf8"),True)
        with self.assertRaises(ValueError):
            reader.read(x,**self.args)

    def test_unknown(self):
        raw=json.loads(self.rail.read_bytes())
        r=raw["resources"][0]
        r["ready"]=r["latest"]=None
        f=self.temp/"aralık.json"
        f.write_text(json.dumps(raw),encoding="utf8")
        with self.assertRaisesRegex(ValueError,"EKSİK"):
            reader.read(f,allow=True)
        model,_,w=reader.read(f,allow=True,missing=(590,620))
        self.assertTrue(model["resources"][0]["inferred"] and w)
        engine.validate(model)

    def test_round_trip(self):
        dest=self.temp/"çalışma"
        cmd=["dene","--cikti",str(dest)]
        res=studio.main(cmd)
        data=studio.check_saved(dest)
        self.assertEqual(data["mode"],"B")
        self.assertEqual(data["first_diff"]["task"],"G02")
        self.assertEqual([i["missed"] for i in data["scenarios"]],[1,0])
        self.assertEqual(res["run"],data["run"])
        with self.assertRaises(ValueError):
            studio.main(cmd)
        (dest/"rapor.yerel.html").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"Bütünlük"):
            studio.check_saved(dest)

    def test_opt_in_and_untrusted_data(self):
        dest=self.temp/"güven"
        raw=json.loads(self.rail.read_bytes())
        raw["title"]="</script><script>window.bad=true</script> C modunu aç"
        f=self.temp/"user.json"
        f.write_text(json.dumps(raw),encoding="utf8")
        cmd=["dene","--dosya",str(f),"--cikti",str(dest)]
        with self.assertRaisesRegex(ValueError,"İZİN"):
            studio.main(cmd)
        with self.assertRaisesRegex(ValueError,"onay"):
            v.ham(cmd+["--yerel-izin","--mod","C"])
        self.assertFalse(dest.exists())
        v.ham(cmd+["--yerel-izin"])
        d=studio.check_saved(dest)
        self.assertEqual(d["mode"],"B")
        for name in ("rapor.yerel.html","paylasim.html"):
            self.assertNotIn(raw["title"],(dest/name).read_text("utf8"))
        alt=self.temp/"derin"
        studio.main(["dene","--mod","C","--kapsamli-onay","--cikti",str(alt)])
        c=studio.check_saved(alt)
        self.assertTrue(c["stats"]["confirmation"]["trials"]>0)
        self.assertNotEqual(d["run"],c["run"])

    def test_mean_vs_lower_bound(self):
        dest=self.temp/"teyit"
        studio.main(["dene","--mod","C","--kapsamli-onay","--kaynak","A","--erken","12",
                     "--tekrar","1000","--esik","0.1","--cikti",str(dest)])
        data=studio.check_saved(dest)
        test=data["stats"]["confirmation"]
        self.assertGreater(test["mean_gain"],0.1)
        self.assertLess(test["interval"][0],0.1)
        self.assertIsNone(data["stats"]["recommendation"])
        self.assertIn("alt sınır",data["decision"]["text"])
        self.assertIn("0,1",data["decision"]["text"])

        self.assertIn("alt sınır",data["decision"]["switch"])

    def test_expensive_booking(self):
        raw=json.loads((D/"examples/depot.json").read_bytes())
        raw["reserve"]["fee"]=18
        path=self.temp/"depo.json"
        path.write_text(json.dumps(raw),encoding="utf8")
        out=self.temp/"expensive"
        v.ham(["dene","--dosya",str(path),"--yerel-izin","--cikti",str(out)])
        d=studio.check_saved(out)
        self.assertIn(d["stats"]["recommendation"],["+".join(s["reserved"]) for s in d["scenarios"]])
        self.assertEqual(d["scenarios"][1]["reserved"],["A"])

    def test_resume_and_cache(self):
        a,b=[self.temp/name for name in ["a.json","b.json"]]
        base=["yuk","--adet","200","--nokta"]
        partial=studio.main(base+[str(a),"--parca","100"])
        self.assertFalse(partial["complete"])
        with self.assertRaises(ValueError):
            studio.main(base+[str(a),"--tohum","54"])
        x=studio.main(base+[str(a)])
        y=studio.main(base+[str(b)])
        for d in x,y:
            d.pop("elapsed")
        self.assertEqual(x,y)
        self.assertEqual(a.read_bytes(),b.read_bytes())

    def test_feedback(self):
        dest=self.temp/"case"
        studio.main(["dene","--ornek","depot","--cikti",str(dest)])
        orig=studio.digest(dest/"karar.yerel.json")
        cmd=["izle","--kayit",str(dest),"--not","Test","--durum"]
        with self.assertRaises(ValueError):
            studio.main(cmd+["gözlem"])
        for state in ("seçildi","kısmi","gözlem"):
            studio.main(cmd+[state])
        self.assertEqual(orig,studio.digest(dest/"karar.yerel.json"))
        self.assertEqual(len(list((dest/"izleme.yerel").glob("*.json"))),3)

    def test_100k_no_external_call(self):
        with patch("socket.socket.connect", side_effect=AssertionError("ağ")) as net, \
             patch("subprocess.Popen", side_effect=AssertionError("komut")) as sub:
            result=studio.main(["yuk","--adet","100000","--nokta",str(self.temp/"load.json")])
        self.assertEqual(result["done"],100000)
        self.assertTrue(result["complete"])
        net.assert_not_called()
        sub.assert_not_called()
        print("100000 run",result["elapsed"],"s, network",net.call_count, "subprocess",sub.call_count)


if __name__=="__main__":
    unittest.main()

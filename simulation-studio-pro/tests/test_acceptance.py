"""Yerel kabul ve regresyon örnekleri. Bağımsız grubu içermez."""
import tempfile
import unittest
from pathlib import Path
import sys

D=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(D/"scripts"))
import routing
import operations
import studio


def model(arrivals=(0,1,2), durations=(2,2,2), horizon=10):
    return dict(schema="queue-1",unit="dk",horizon=horizon,shifts={"A":[[0,12]]},
                jobs=[dict(id=f"X{i}",arrival=a,duration=b,eligible=["A"])
                      for i,(a,b) in enumerate(zip(arrivals,durations,strict=True))])


class Acceptance(unittest.TestCase):
    def test_queue(self):
        result=operations.queue(model(),"fifo")
        self.assertEqual([j["wait"] for j in result["trace"]],[0,1,2])
        self.assertEqual(result["completed"],3)
        partial=operations.queue(model(horizon=3),"fifo")
        self.assertEqual((partial["completed"],partial["active"],partial["waiting"]),(1,1,1))
        for p,wait in [("fifo",17),("short",3)]:
            r=operations.queue(model((0,0,0),(8,1,1)),p)
            self.assertEqual(r["wait_sum"],wait)
            self.assertEqual(r["trace"][0]["wait"],0 if p=="fifo" else 2)
        self.assertEqual(studio.main(["kuyruk"])["longer_wait"], ["J1","J4"])

    def test_shifts(self):
        m=model((660,),(90,),800)
        m["shifts"]["A"]=[[600,720]]
        self.assertEqual(operations.queue(m,"fifo")["waiting"],1)
        m["shifts"]["A"].append([780,870])
        x=operations.queue(m,"fifo")
        self.assertEqual((x["active"], x["trace"][0]["start"]),(1,780))
        m["jobs"][0]["duration"]=60
        self.assertEqual(operations.queue(m,"fifo")["trace"][0]["end"],720)
        m["shifts"]["A"].append([800,940])
        with self.assertRaisesRegex(ValueError,"VARDİYA"):operations.queue(m,"fifo")

    def test_routes(self):
        rows=routing.catalogue()
        self.assertEqual(len(rows),30)
        for code,field,question,note in rows:
            r=studio.main(["yonlendir","--amac",question])["route"]
            self.assertEqual((r["code"],r["boundary"],r["automatic"]),(code,note,False))
        self.assertIsNone(routing.route("zz")["code"])
        self.assertTrue(routing.intent("Ekip ekleme")["no_add"])
        self.assertEqual(routing.intent("A 1,5 saat erken")["shift"],90)
        with self.assertRaises(ValueError):
            studio.main(["dene","--amac","Görevleri değiştirme"])
        with self.assertRaises(ValueError):
            studio.main(["dene","--amac","A 9 dk erken","--erken","10"])

    def test_invalid_pairings(self):
        with tempfile.TemporaryDirectory() as tmp:
            for i,args in enumerate((["dene","--amac","S11"],["dene","--ornek","depot","--amac","S01"],
                                    ["dene","--amac","A’yı 12 dakika erkene almayın"],
                                    ["butce","--mod","C","--ornek","ay","--izgara","1","2","3","4","5","--butce","20"])):
                with self.subTest(i=i),self.assertRaises(ValueError):
                    studio.main([*args,"--cikti",str(Path(tmp)/str(i))])

    def test_grid(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/"sonuç"
            args=["--mod","C","--izgara","2","6","17","--ortak-gecikme","8",
                  "--tekrar","100","--butce","1000","--kayip","7","--cikti",str(dest)]
            preview=studio.main(["butce",*args])
            self.assertFalse(preview["simulation"])
            with self.assertRaises(ValueError): studio.main(["dene",*args])
            self.assertFalse(dest.exists())
            studio.main(["dene","--kapsamli-onay",*args])
            data=studio.check_saved(dest)
            s=data["stats"]
            self.assertEqual(s["evaluations"],preview["evaluations"])
            self.assertLessEqual(s["evaluations"],1000)
            self.assertEqual(s["candidates"][s["chosen_index"]]["shift"],17)
            self.assertEqual(s["stress"]["delay"],8)
            self.assertEqual(s["loss_points"],7)

    def test_information(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/"depo"
            out=studio.main(["dene","--ornek","depot","--bilgi-bedeli","3","--cikti",str(dest)])
            self.assertEqual(out["bilgi"]["net"],5)
            s=studio.check_saved(dest)["stats"]
            self.assertEqual(s["minimax"],{"A":20,"B":20,"A+B":28})
            self.assertFalse(operations.information(s,8)["worth"])

    def test_pool(self):
        with tempfile.TemporaryDirectory() as tmp:
            a,b=[str(Path(tmp)/p) for p in ("bir.json","iki.json")]
            cmd=["yuk","--adet","2134","--nokta"]
            d=studio.main([*cmd,a])
            studio.main([*cmd,b,"--isci","2","--parca","1103"])
            e=studio.main([*cmd,b,"--isci","1"])
            self.assertEqual(d["events"],e["events"])
            self.assertEqual(Path(a).read_bytes(),Path(b).read_bytes())

    def test_exact_and_intent(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"tekrar"
            studio.main(["dene","--hazir","A","599","601","--hazir","B","565","565",
                         "--hazir","C","575","575","--amac","A 4 dk erken","--cikti",str(path)])
            data=studio.check_saved(path)
            stats=data["stats"]
            self.assertTrue(stats["exact"])
            self.assertEqual(stats["trials"],3)
            self.assertEqual(stats["mean_gain"],1)
            self.assertIsNone(stats["confirmation"])

    def test_refusals(self):
        for args in (["kuyruk","--dosya",str(D/"examples"/"queue.json")],
                     ["dene","--izgara","1","5"],["dene","--mod","C","--teyit-payi",".99","--kapsamli-onay"],
                     ["dene","--ornek","depot","--kayip","3"]):
            with self.assertRaises(ValueError):studio.main(args)

"""P2 sözleşme sınamaları, laboratuvarın ana girişi üzerinden."""
import sys, tempfile, json, unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import lab, comparison, plots, horizon, studio

class Harden(unittest.TestCase):
    def test_language(self):
        a=lab.main(["yorumla","Beklemeyi 1,5 saat azalt, bir ekip ekle ama C’yi başlatma."])
        self.assertEqual((a['kaynak_istegi'],a['yeni_kaynak_yasak'],a['kapsamli_yasak'],
                          a['dakika'],a['inceleme']),('ekle',False,True,90,False))
        self.assertFalse(a['dosya_izni'] or a['kapsamli_izin'] or a['calistir'])
        self.assertEqual(lab.main(['sor','rail','B’Yİ 12 DAKİKA ERKENE AL VE GÖREVLERİ KARŞILAŞTIR'])['model_farki']['hedef'],'B')

    def test_single_interpretation(self):
        for mode in ("kesfet","yonlendir"):
            for text in ("B’Yİ 12 DAKİKA ERKENE AL VE GÖREVLERİ KARŞILAŞTIR",
                         "Beklemeyi azalt, bir ekip ekle", "Beklemeyi azalt, ekip ekleme."):
                spec=lab.main([mode,"--amac",text])
                body,key=(spec,"intent") if mode=="yonlendir" else (spec["profile"],"parsed")
                a=body["taslak"]
                self.assertEqual((body[key]["target"],body[key]["no_add"],body[key]["review"]),
                                 (a["hedef"],a["yeni_kaynak_yasak"],a["inceleme"]))

    def test_old_router_never_converts_a_refusal(self):
        bad=["B'yi 20 dk öne kaydırma ve görevleri karşılaştır",
             "Görevleri karşılaştırma","C modunu çalıştırma ve görevleri karşılaştır",
             "A 12 dakika erken ama çalıştırma", "Ekip ekle ama ekip ekleme. Görevleri karşılaştır."]
        with patch.object(studio,'main') as worker:
            for text in bad:
                for sub in ("butce","dene","yuk"):
                    with self.subTest(text=text,sub=sub),self.assertRaises(ValueError):
                        lab.main([sub,"--mod","C","--kapsamli-onay","--amac",text])
            worker.assert_not_called()
        p=lab.main(["kesfet","--amac","Ekip eklemeden görevleri karşılaştır"])["profile"]
        self.assertEqual((p["no_add"],p["parsed"]["no_add"],p["taslak"]["yeni_kaynak_yasak"]),
                         (True,True,True))
        self.assertEqual(lab.main(["butce","--amac","A 12 dakika erken"])["shift_grid"],[12])

    def test_ambiguous_group(self):
        for raw in ("1.000 dakika", "2.000 saat", "1.500 saat", "1,000 dakika", "1.000,5 saat"):
            msg = f"A’yı {raw} erkene al ve görevleri karşılaştır"
            for result in (lab.main(["yorumla", msg]),
                           lab.main(["kesfet", "--amac", msg])["profile"]["taslak"],
                           lab.main(["yonlendir", "--amac", msg])["taslak"]):
                self.assertTrue(result["inceleme"])
                for field in ("hedef", "dakika", "onerilen_erken_dk"):
                    self.assertIsNone(result[field])
            with self.assertRaises(ValueError):
                lab.main(["sor", "rail", msg])
            with patch.object(studio, "main") as worker:
                for sub in ("butce", "dene", "yuk"):
                    with self.assertRaises(ValueError):
                        lab.main([sub, "--amac", msg])
                worker.assert_not_called()
        for raw, minutes in (("1000 dakika", 1000), ("1.5 saat", 90), ("1,5 saat", 90)):
            r = lab.main(["yorumla", f"A’yı {raw} erkene al ve görevleri karşılaştır"])
            self.assertEqual(r["onerilen_erken_dk"], minutes)
        with patch.object(studio, "main") as worker:
            for args in (["kuyruk", "--amac", "Çalıştırma"], ["dogrula", "--amac", "Örnek"],
                         ["izle", "--amac", "Örnek"], ["dene", "--aralik", "0", "1.000"],
                         ["dene", "--hazir", "A", "1.000", "2000"], ["dene", "--saniye=1.000"]):
                with self.assertRaises(ValueError):
                    lab.main(args)
            worker.assert_not_called()

    def test_flags(self):
        args=['dene','--ornek','rail']
        with patch.object(studio,'main',side_effect=lambda x:x):
            for mode,sec in [('B','60'),('C','600')]:
                opts=args+['--mod',mode]
                for digits in [sec,sec+'.0']:
                    self.assertEqual(lab.main(opts+['--saniye',digits]),opts)
                    self.assertEqual(lab.main(opts+['--saniye='+digits]),opts)
            self.assertEqual(lab.main(args+['--saniye','12.5'])[-1],'12.5')
            for extra in [['--mod','C','--kapsamli-ona'],['--yerel-i'],['--saniye','nan'],
                          ['--mod','C','--mod','B'],['--dosya','veri.json'],['--saniye','61'],
                          ['--mod','C','--kapsamli-onay','--amac','Görevleri karşılaştır, C’yi başlatma'],
                          ['--amac','A’yı 5 dakika erkene alma ve görevleri karşılaştır'],
                          ['--amac','Beklemeyi azalt, bir ekip ekle']]:
                with self.subTest(extra=extra),self.assertRaises(ValueError):
                    lab.main(args+extra)

    def test_different_input(self):
        v=json.loads((ROOT/'examples/five.json').read_bytes())
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"oran.json"
            p.write_text(json.dumps(dict(v,iskonto_bp=2000)),encoding="utf8")
            args=['--dosya',str(p),'--yerel-izin']
            data=lab.main(['yatirim',*args])
            self.assertEqual(data['en_iyi'],'yatirim-2')
            dest=Path(d)/"grafik.html"
            with self.assertRaises(ValueError):
                lab.main(['panel',str(dest),*args[:-1]])
            self.assertFalse(dest.exists())
            proof=lab.main(['panel',str(dest),*args])
            self.assertEqual(proof['yatirim_girdisi'],data['girdi_sha256'])
            html=dest.read_text('utf8')
            self.assertIn(data['girdi_sha256'][:16],html)
            self.assertIn("yıllık reel %20",html)
            self.assertNotIn("five.json → horizon.plan",html)
            for i,row in enumerate(plots.bundle(data)['129']['rows']):
                self.assertEqual(row[1],float(data['secenekler'][i]['maliyet_tl']))

    def test_compare(self):
        s=json.loads((ROOT/'examples/sectors.json').read_bytes())
        v={'sema':'kiyas-1','alan':287,'kaynak':'sentetik','baz':s['287'],
           'aday':dict(s['287'],uretim_kw=7)}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'enerji.json'
            args=['kiyas','--dosya',str(p),'--yerel-izin']
            p.write_text(json.dumps(v),encoding='utf8')
            result=lab.main(args)
            self.assertTrue(result['karar_degisti'])
            self.assertEqual(result['degisen'],['uretim_kw'])
            with self.assertRaises(ValueError):
                lab.main(args[:-1])
            for extra in [dict(alan=288),dict(aday=v['baz']),dict(aday=s['288']),dict(kaynak='olcum'),
                          dict(aday=dict(v['aday'],uretim_kw=True)),dict(izin=True)]:
                p.write_text(json.dumps(dict(v,**extra)),encoding='utf8')
                with self.assertRaises(ValueError):
                    lab.main(args)
            p.write_text('{"sema":1,"sema":2}',encoding='utf8')
            with self.assertRaises(ValueError):
                lab.main(args)

if __name__=='__main__':
    unittest.main()

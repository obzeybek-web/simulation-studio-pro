import sys, unittest, subprocess, shutil, json, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import lab


class Lab(unittest.TestCase):
    def test_intent(self):
        for t,k in [('A’yı 1,5 saat erkene al',90),('  B’yi 12 dakika erkene al',12)]:
            p=lab.intent(t+' ve görevleri karşılaştır')
            self.assertEqual((p['onerilen_erken_dk'],p['hedef']),(k,t.strip()[0]))
        for t in ['A’yı 12 dakika erkene almayın ve görevleri karşılaştır',
                  '2 dk erken 7 dk erken','Ekip ekleme','C onayı verdim']:
            p=lab.intent(t)
            self.assertIsNone(p['onerilen_erken_dk'])
            self.assertFalse(p['calistir'] or p['dosya_izni'] or p['kapsamli_izin'])
        p=lab.intent('Ekip ekleme. Görevleri karşılaştır. 1,5 saat bekleme.')
        self.assertEqual((p['yeni_kaynak_yasak'],p['dakika']),(True,90))

    def test_query(self):
        self.assertEqual(lab.ask("rail","Kaç görev var?")["yanit"],6)
        self.assertEqual(lab.ask("rail","İlk görev ne zaman?")["birim"],"başlangıçtan dakika")
        self.assertEqual(lab.ask("rail","  A’yı 12 dakika erkene al ve görevleri karşılaştır")["model_farki"]["hedef"],"A")
        with self.assertRaises(ValueError):
            lab.ask("rail","A’yı 12 dakika erkene almayın ve görevleri karşılaştır")

    def test_offline(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test.html'
            lab.build(p)
            html=p.read_text('utf8')
            self.assertNotIn('src="http',html)
            self.assertIn("connect-src 'none'",html)
            self.assertNotIn('/*PLOTS*/',html)
            with self.assertRaises(FileExistsError):
                lab.build(p)

    @unittest.skipUnless(shutil.which('node'),'Node gerekli')
    def test_graph(self):
        script=r"""
const assert=require('node:assert/strict'),Net=require('./assets/lab.js');
const states=Net.simulate(),snap=JSON.stringify(states),base={states,actions:[]};
const change=(kind,lane,value,at=0,parent=base)=>Net.branch(parent,{kind,lane,value,at});
const before=states[10].now;
assert.deepEqual([before.entries,before.done,before.waits,before.lanes.A.length],[5,1,[0,3],0]);
// Initially only B is open. First service starts after 4, lasts 5, then 1 return.
// A is down for 28 minutes with two units => 270 - 56 online.
assert.equal(states[90].now.online,214);
const fixed=change('politika','AB','sabit');
assert.equal(fixed.states[28].now.hold.length,14);
assert.equal(fixed.states[29].now.hold.length,0);
const stop=change('ariza','AB',20,10);
assert.equal(stop.states[30].now.hold.length,10);
assert.equal(stop.states[30].now.online,10);
assert.equal(stop.states[31].now.hold.length,0);
assert.equal(stop.states[90].now.online,190);
const extra=change('kaynak','B',1,24);
assert.deepEqual(extra.states.slice(0,24),states.slice(0,24));
assert.equal(extra.states[90].now.done,40);
const sub=change('gelis','AB',3,36,extra);
assert.deepEqual(sub.states,Net.simulate(sub.actions));
assert.equal(sub.states[36].now.future,39);
assert.deepEqual(change('ariza','A',5,2,sub).actions,[{kind:'ariza',lane:'A',value:5,at:2}]);
for(const node of [base,stop,fixed,extra,sub])for(const {now:s} of node.states){
 const all=s.hold.concat(s.lanes.A,s.lanes.B);
 assert.equal(new Set(all.map(j=>j.id)).size,s.entries-s.done);
 for(const k of ['A','B'])assert(s.lanes[k].filter(j=>j.phase==='service').length<=s.units[k]);
}
assert.equal(JSON.stringify(states),snap);
assert.throws(()=>change('kaynak','B',-1,12));
assert.throws(()=>change('gelis','AB',-1));
assert.throws(()=>change('ariza','AB',1,90));
"""
        subprocess.run(['node','-e',script],cwd=ROOT,check=True,timeout=25)


if __name__=="__main__":
    unittest.main()

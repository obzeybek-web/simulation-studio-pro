const {chromium}=require('playwright-core'),path=require('path'),fs=require('fs'),url=require('url'),assert=require('assert')
assert(process.argv.length===5&&process.argv[4]==='--yerel-izin', 'deney klasörü, yeni kare klasörü ve --yerel-izin gerekli')
for(const raw of process.argv.slice(2,4))assert(!/^[\\/]{2}/.test(raw))
const src=path.resolve(process.argv[2]),out=path.resolve(process.argv[3]),film=true
const {execFileSync}=require('child_process')
execFileSync('python',['-B','-X','utf8',path.join(__dirname,'lab.py'),'saha-dogrula',src],{windowsHide:true})
const file=url.pathToFileURL(path.join(src,'karsilastirma.html')).href
const r=JSON.parse(fs.readFileSync(path.join(src,'sonuc.json')))
;(async()=>{
 fs.mkdirSync(out)
 const b=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking']})
 try{
 const page=await b.newPage({viewport:{width:film?1920:1512,height:film?1080:915},deviceScaleFactor:film?2:1,offline:true})
 const errors=[]
 page.on('pageerror',e=>errors.push(e.message))
 page.on('console',m=>{if(m.type()==='error')errors.push(m.text())})
 page.on('request',q=>{if(q.url()!==file&&!q.url().endsWith('/yerlesim.svg'))errors.push('network '+q.url().slice(0,55))})
 await page.goto(file)
 const stats=await page.evaluate(()=>window.__THREE_DIRECTOR__?.getStats())
 console.log(b.version(),stats,errors)
 assert(stats&&stats.views.length===2 && stats.deney===r.deney)
 if(film){
 await page.addStyleTag({content:'body{width:1920px;height:1080px;overflow:hidden}main{max-width:none;padding:32px 48px}header{height:74px;padding:0 48px}header b{font-size:24px}header span{font-size:19px}section,footer,.toolbar,#choice,label[for=choice]{display:none}.cap,.foot{padding:18px 22px}.cap h3{font-size:24px}.count{font-size:24px}.foot b{font-size:24px}.tag,.foot small,.sub{font-size:18px}.view{aspect-ratio:1.73}#detail{font-size:22px}#filmYear{font-weight:700;font-size:43px;color:#075b57}'})
 await page.evaluate(()=>{const y=document.createElement('b');y.id='filmYear';document.querySelector('main>.flex').appendChild(y)})
 for(let i=0;i<240;i++){
 const ys=await page.evaluate(j=>{const a=window.__THREE_DIRECTOR__;a.setTime(j/24);const s=a.getStats();document.getElementById('filmYear').textContent=s.year;return s.year},i)
 assert.equal(+ys,r.karar.planlar.Y.yillar[Math.floor(i/48)].yil)
 await page.screenshot({path:path.join(out,'f'+String(i).padStart(4,'0')+'.jpg'),type:'jpeg',quality:95})
 if(i%24===0) console.log(i,ys)
 }
 }
 assert.deepStrictEqual(errors,[])
 fs.writeFileSync(path.join(out,'deney.txt'),r.deney+'\n',{flag:'wx'})
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})

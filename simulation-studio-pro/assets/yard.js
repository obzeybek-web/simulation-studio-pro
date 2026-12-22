'use strict';
const el=id=>document.getElementById(id), model=data.karar, site=data.girdi, plans=model.planlar;
const fmt=(v,d=0)=>v==null?'—':v.toLocaleString('tr-TR',{minimumFractionDigits:d,maximumFractionDigits:d});
const money=x=>fmt(x/100,2)+' TL';
const names=Object.fromEntries(model.kaynak_testi.map(r=>[r.kod,r.ad]));
const title=p=>p.kod==='Y'?'Yatırımsız':p.kod==='D'?'Ekip aktarımı':
  p.kod+' · '+p.siparis.map(n=>n+'. yıl').join(' + ');
const best=plans[model.en_iyi],alt=plans[model.alternatif],risk=data.guvenilirlik;
function table(head,rows,now=-1){
 return '<table><thead><tr>'+head.map(h=>'<th scope="col">'+h+'</th>').join('')+'</tr></thead><tbody>'+
 rows.map((row,i)=>'<tr class="'+(i===now?'now':'')+'">'+row.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
}
for(const p of Object.values(plans).sort((a,b)=>Number(b.uygun)-Number(a.uygun)||a.npv_kr-b.npv_kr)){
 el('choice').add(new Option(title(p)+(p.uygun?'':' · sınır dışı'),p.kod));
}
el('choice').value=(best||plans.D).kod;
el('pair').innerHTML=[0,1].map(i=>'<article><div class="cap"><h3 id="label'+i+'"></h3><span class="count" id="gap'+i+'"></span></div><div class="view"><canvas id="canvas'+i+'" aria-label="Temsili bakım hatları"></canvas><span class="tag" id="tag'+i+'"></span></div><div class="foot" id="foot'+i+'"></div></article>').join('');
const stat=(k,v)=>'<div><small>'+k+'</small><b>'+v+'</b></div>';
el('stats').innerHTML=stat('Hizmet saati',fmt(risk.maruziyet_saat))+stat('Teyitli arıza',risk.ariza)+stat('Tekrar',risk.tekrar)+stat('Sağ sansür',risk.sansur);
el('exposure').textContent=risk.bildirim+' bildirim arıza sayılmadı. 1.000 hizmet saatine düşen arıza ilk dönemde '+fmt(risk.ariza_1000_saat,2)+', ayrı kontrol grubunda '+fmt(risk.dis_donem.ariza_1000_saat,2)+'. Kullanılabilirlik %'+fmt(risk.kullanilabilirlik*100,1)+'. Ortalama etkin onarım süresi '+fmt(risk.mttr_saat,2)+' saat. Bu oranlar yatırım talebini belirlemiyor.';
el('survival').innerHTML=table(['Saat','Riskte','İlk arıza','Sansür','Sağkalım'],risk.yasam.map(r=>[r.saat,r.risk,r.ariza,r.sansur,fmt(r.sagkalim,3)]));
el('hash').textContent=data.deney;
el('limits').textContent='Başlangıçta '+model.baslangic_loko+' lokomotif, '+site.filo.D1+' diğer araç. Lokomotif sayısına beş yılda toplam %30 doğrusal artış uygulandı. Her yıl en yakın tamsayıya yuvarlanır. Diğer araçlar sabit. Yerleşim 96 × 56 m, hat eksenleri arası 8 m. Tüm ölçüler temsili.';
el('probes').innerHTML=table(['Gün','Durum','Bitiş','Talep','Karşılanan','Açık'],model.pencereler.map(r=>[r.gun,r.yol,r.bitis,r.talep,r.karsilanan,r.acik]))+
 table(['Kaynak','Kapasite / gün','Tek başına','Kapanırsa çıktı'],model.kaynak_testi.map(r=>[r.ad,r.kapasite,r.tek_basina,r.devre_disi]));
el('all').innerHTML=table(['Plan','Ekip aktarımı','Bugünkü maliyet','Bütçe','Hizmet'],Object.values(plans).map(p=>[title(p),p.dagitim?'Var':'Yok',money(p.npv_kr),p.yillar.every(t=>t.butce_ok)?'Uygun':'Aşıldı',p.yillar.every(t=>t.hizmet_ok)?'Uygun':'Aşıldı']))+
 table(['Reel iskonto','Seçim','Maliyet'],model.duyarlilik.map(r=>['%'+fmt(r.bp/100,2),r.secim||'Yok',r.secim?money(r.npv_kr):'—']));
el('rec').textContent=best?(model.esit.length>1?'Eşit maliyet · ':'Öneri · ')+title(best)+' / '+money(best.npv_kr):'Hizmet ve bütçe sınırlarını birlikte sağlayan plan yok';
el('reason').textContent='Tanımlı '+Object.keys(plans).length+' takvimden '+model.sira.length+' tanesi iki koşulda da uygun. '+
 (best?(best.dagitim?'Ekip aktarımı gerekli. ':'')+'Seçilen planda ortak kesintide en yüksek yıllık açık '+fmt(model.esik.asgari_limit)+'. ':'')+
 (alt?'İkinci seçenek '+title(alt)+' ('+money(alt.npv_kr)+'). Yalnız önerinin bugünkü maliyeti '+money(model.esik.ilk_gecis_kr)+' artarsa bu seçenek öne geçer.':'');
el('terms').textContent='Yıllık izin verilen açık '+fmt(site.sinir)+' iş. Ortak kesinti ilk '+site.ortak_gun+' gün kapasiteyi günde bir iş azaltır. İki yol eşit ağırlıklı varsayıldı. Seçim ikisinde de geçerli olmak zorunda. Yatırım yıl başında, diğer akışlar yıl sonunda. '+site.fiyat_yili+' TL, yıllık reel iskonto %'+fmt(site.iskonto_bp/100,2)+'. Devreye giriş '+site.devre+' yıl sonra.';
let sec=6.2,topView=false,paused=true,frame=0,stamp=0,lastKey='',views=[];
function createAsset(canvas){
 const T=window.THREE, scene=new T.Scene(),camera=new T.OrthographicCamera(-60,60,32,-32,.1,500);
 const renderer=new T.WebGLRenderer({canvas,antialias:true,preserveDrawingBuffer:true,powerPreference:'high-performance'});
 renderer.setPixelRatio(Math.min(2,window.devicePixelRatio||1));renderer.setClearColor(0xd6e1e2);
 renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFShadowMap;renderer.shadowMap.autoUpdate=false;
 const sun=new T.DirectionalLight(0xfff1d6,2.35);
 sun.position.set(40,75,38);sun.castShadow=true;
 Object.assign(sun.shadow.camera,{left:-70,right:70,bottom:-64,top:64,near:1,far:215});
 sun.shadow.mapSize.set(1024,1024);sun.shadow.bias=-.0004;sun.shadow.normalBias=.025;
 scene.add(sun,new T.HemisphereLight(0xe5f3ff,0xb6b2a2,1.8));
 const fill=new T.DirectionalLight(0xc1deff,1);fill.position.set(-60,20,-32);scene.add(fill);
 const sky=new Uint8Array(64*32*4);
 for(let i=0;i<64*32;i++){
  const h=Math.floor(i/64)/31,shine=Math.abs(i%64-23)<4&&h>.51;
  sky.set(shine?[255,245,218,255]:[65+h*114,76+h*132,82+h*148,255],4*i);
 }
 const env=new T.DataTexture(sky,64,32);env.mapping=T.EquirectangularReflectionMapping;
 env.colorSpace=T.SRGBColorSpace;env.needsUpdate=true;scene.environment=env;scene.environmentIntensity=.42;
 const groups=[new T.Group(),new T.Group(),new T.Group()];groups.forEach(g=>scene.add(g));
 const boxGeo=new T.BoxGeometry(1,1,1), wheelGeo=new T.CylinderGeometry(.5,.5,1,16);
 const batches=new Map(),materials=new Map();let phase=0;
 function part(color,x,y,z,l,h,w,tyre=false,metal=0.14){
  const key=phase+'-'+color+'-'+tyre+'-'+metal;
  if(!batches.has(key))batches.set(key,{color,tyre,metal,phase,list:[]});
  const transform=new T.Object3D();transform.position.set(x,y,z);
  if(tyre){transform.rotation.x=Math.PI/2;transform.scale.set(l,w,h)}else transform.scale.set(l,h,w);
  transform.updateMatrix();batches.get(key).list.push(transform.matrix);
 }
 const iron=0x40535c,navy=0x17496b,glass=0x123446,white=0xe4e9df,yellow=0xffba35,teal=0x008779;
 const g=data.olcu;
 part(0xb6cbd3,0,-.7,0,450,1,450);part(0x829396,0,-.1,0,g.boy,.2,g.en);
 for(let i=-5;i<6;i++)part(0x94a2a3,i*8,.01,0,.07,.02,56);
 for(let i=0;i<=6;i++)part(0xf1e5b7,0,.04,i*8-24,88,.03,.13);
 for(let j=0;j<6;j++){
  phase=Math.max(0,j-3); const z=(j-2.5)*g.aralik,c=phase?teal:navy;
  part(0x637273,0,.06,z,g.hat_boyu,.1,3.7);
  for(let k=-40;k<=40;k+=1.12)part(0x4a5352,k,.14,z,.24,.12,2.7);
  for(const side of [-1,1]){
   part(0xabb6bb,0,.24,z+.78*side,82,.16,.12,false,.56);
   part(white,-29,3,z+side*3.22,24,5.95,.22);
   part(c,-29,4.75,z+side*3.37,24,.95,.12);
   for(let x=-41;x<=-17;x+=6)part(iron,x,3,z+side*3.38,.21,6,.2);
  }
  part(0xd5dedd,-29,6.2,z,24,.45,7.25);
  for(let dx=-40;dx<-17;dx+=2)part(0xb2c2c7,dx,6.46,z,.12,.08,7.24);
  for(let dx of [-36,-25])part(0x638496,dx,6.54,z,6,.17,2.1);
  part(c,-16.91,5.62,z,.34,.92,7);part(0x263f4c,-40.95,3,z,.22,6,6.45);
  part(yellow,-16.7,5.94,z,.15,.12,6.8);
  for(let l=0;l<=j;l++)part(white,-16.705,5.52,z-1.1+.38*l,.13,.36,.19);
  for(let x=-12;x<40;x+=3.4)part(phase?0x00c7ae:0xf5d377,x,.085,z+3.25,2.5,.065,.26);
  for(let a=-1;a<=1;a+=2)for(let x=-39;x<-17;x+=2){
   part(0x577484,x,3.35,z+a*3.35,1.52,1.1,.1,false,.48);
  }
  function loco(cx,base){
   const coat=base?c:0xb55029,roof=0x637783;
   part(0x263944,cx,1.28,z,17,.42,3);part(coat,cx,2.5,z,16.5,2.18,2.92);
   part(yellow,cx,1.95,z,16.58,.31,3);
   part(roof,cx,3.75,z,13,.32,2.8);
   for(const s of [-1,1]){
    part(coat,cx+s*6.89,3.55,z,2.76,1.46,2.96);
    part(glass,cx+s*6.97,3.64,z,2.26,.88,3,false,.42);
    part(glass,cx+s*8.29,3.56,z,.1,.94,2.67,false,.42);
    part(white,cx+s*8.36,3.58,z,.08,1,.12);part(white,cx+s*6.93,4.39,z,2.98,.26,3);
    part(0x263439,cx+s*5,.9,z,4.42,.64,2.43);
    for(const dz of [-1,1]){
     for(const off of [-1.5,0,1.5])part(iron,cx+s*5+off,.8,z+dz*.78,1,1,.38,true,.45);
     part(0xffe1aa,cx+s*8.32,2.35,z+dz,.21,.38,.36);
     part(0x273a44,cx+s*8.34,1.3,z+dz,.32,.24,.43);
     for(let k=0;k<8;k++)part(0x244052,cx+s*(1.5+k*.39),3,z+dz*1.48,.23,.86,.065);
    }
    part(0x344953,cx+s*2.94,3.99,z,3.1,.22,1.9);
    for(let k=0;k<5;k++)part(0x8094a0,cx+s*(1.8+k*.56),4.14,z,.22,.1,1.72);
   }
  }
  loco([5,0,9,-3,5,5][j],j!==2);
  for(const x of [-12,26]){
   part(0x586670,x,.37,z+2.6,2.4,.7,.92);part(yellow,x,.81,z+2.6,2.45,.2,.97);
  }
  part(iron,40,.9,z,.6,1.5,2.4);part(yellow,39.5,1.41,z,.42,.42,2.4);
 }
 phase=0;
 for(let s of [-1,1])for(let i=-40;i<=40;i+=20){
  part(iron,i,4,s*26,.21,8,.21);part(0xfcf4d8,i,8,s*25.2,1.1,.24,2.1);
  part(yellow,i,.6,s*26,.38,1.18,.38);
 }
 for(const b of batches.values()){
  const key=b.color+'-'+b.metal;
  if(!materials.has(key))materials.set(key,new T.MeshStandardMaterial({color:b.color,metalness:b.metal,roughness:b.metal>.3?.32:.78}));
  const mesh=new T.InstancedMesh(b.tyre?wheelGeo:boxGeo,materials.get(key),b.list.length);
  b.list.forEach((matrix,i)=>mesh.setMatrixAt(i,matrix));mesh.castShadow=mesh.receiveShadow=true;groups[b.phase].add(mesh);
 }
 let prior=-1;
 function render(level,t){
  if(level!==prior){prior=level;groups[1].visible=level>=1;groups[2].visible=level>=2;renderer.shadowMap.needsUpdate=true}
  const w=canvas.clientWidth,h=canvas.clientHeight,aspect=w/h;
  if(canvas.width!==Math.floor(w*renderer.getPixelRatio())||canvas.height!==Math.floor(h*renderer.getPixelRatio()))renderer.setSize(w,h,false);
  const angle=.42-.22*Math.cos(Math.PI*t/10);
  const half=topView?Math.max(30,51/aspect):Math.max(35,57/aspect);
  Object.assign(camera,{left:-half*aspect,right:half*aspect,bottom:-half,top:half});
  camera.position.set(...(topView?[0,120,.01]:[110*Math.sin(angle),83,110*Math.cos(angle)]));
  camera.lookAt(0,1,0);camera.updateProjectionMatrix();renderer.render(scene,camera);
 }
 return {render,stats:()=>({stage:prior,draws:renderer.info.render.calls,triangles:renderer.info.render.triangles}),
  dispose(){scene.traverse(o=>{if(o.isInstancedMesh)o.dispose()});materials.forEach(m=>m.dispose());boxGeo.dispose();wheelGeo.dispose();env.dispose();sun.shadow.dispose();renderer.dispose()}};
}
function update(t){
 sec=Math.max(0,Math.min(10,t));
 const i=Math.min(4,Math.floor(sec/2)),p=plans[el('choice').value],row=p.yillar[i],yr=row.yil;
 const shock=el('shock').checked,field=shock?'ortak':'normal',key=i+p.kod+field;
 el('time').value=sec;
 if(lastKey!==key){
  lastKey=key;el('year').textContent=yr;el('time').setAttribute('aria-valuetext',String(yr));
  [...el('years').children].forEach((e,j)=>e.setAttribute('aria-pressed',String(i===j)));
  [plans.Y,p].forEach((s,k)=>{
   const r=s.yillar[i],gap=r[field];
   el('label'+k).textContent=title(s);
   el('gap'+k).className='count '+(gap>site.sinir?'loss':'fine');
   el('gap'+k).textContent=fmt(gap)+' açık';
   const opened=r.kademe-(s.yillar[i-1]?.kademe||0);
   const label=el('tag'+k);label.textContent=(4+r.kademe)+' hat  ·  '+r.kapasite+' iş/gün'+(opened?'  ·  H'+(4+r.kademe)+' açıldı':'');
   label.classList.toggle('opened',opened>0);
   el('foot'+k).innerHTML=stat('Yıllık talep',fmt(r.talep*r.gun))+stat('Karşılanan',fmt(r.talep*r.gun-gap))+stat('Yıl başı yatırımı',fmt(r.yatirim)+' TL');
   el('canvas'+k).setAttribute('aria-label',yr+' '+title(s)+', '+(4+r.kademe)+' hat, '+gap+' açık');
  });
  const saved=plans.Y.yillar[i][field]-row[field];
  el('detail').textContent=yr+' yılında '+fmt(row.loko)+ ' lokomotif var. Günlük plan yükü '+row.talep+' iş. '+(saved?'Yatırımsız yola göre '+fmt(saved)+' daha az açık var. ':'Hizmet açığı aynı. ')+'Sağda kapasiteyi '+row.dar.map(k=>names[k].toLocaleLowerCase('tr')).join(' ve ')+' sınırlıyor.';
  el('comparison').innerHTML=table(['Yıl','Lokomotif','Diğer','İş / gün','Hat','Yatırım / bütçe (TL)','Yatırımsız açık','Seçili açık','İki koşulda uygunluk'],p.yillar.map((r,j)=>[r.yil,r.loko,r.diger,r.talep,r.kademe+4,fmt(r.yatirim)+' / '+fmt(r.butce),fmt(plans.Y.yillar[j][field]),fmt(r[field]),!r.butce_ok?'Bütçe aşıldı':!r.hizmet_ok?'Açık fazla':'Uygun']),i);
  el('annual').innerHTML=table(['Yıl','İşletme TL','Bakım TL','Duruş TL','Kayıp TL','Kalan değer TL','Net yıl sonu TL','Normal açık','Ortak açık'],p.yillar.map(r=>[r.yil,fmt(r.isletme),fmt(r.bakim),fmt(r.durus),fmt(r.kayip_kr/100,2),fmt(r.kalinti_kr/100,2),fmt(r.net_kr/100,2),r.normal,r.ortak]),i);
 }
 views.forEach((v,k)=>v.render(k?row.kademe:0,sec));
}
function pause(flag){
 paused=flag;el('play').textContent=paused?'Oynat':'Duraklat';cancelAnimationFrame(frame);
 if(!paused){if(sec>=10)update(0);stamp=performance.now();frame=requestAnimationFrame(tick)}
}
function tick(now){if(paused)return;update(sec+Math.min(.12,(now-stamp)/1000));stamp=now;if(sec>=10)pause(true);else frame=requestAnimationFrame(tick)}
function jump(t){pause(true);update(t)}
plans.Y.yillar.forEach((r,i)=>{const btn=document.createElement('button');btn.textContent=r.yil;btn.onclick=()=>jump(i*2+.1);el('years').append(btn)});
el('time').oninput=e=>jump(+e.target.value);el('choice').onchange=el('shock').onchange=()=>jump(sec);
el('camera').onclick=()=>{topView=!topView;el('camera').textContent=topView?'Eğik görünüm':'Üstten görünüm';update(sec)};
el('play').onclick=()=>pause(!paused);
try{views=[createAsset(el('canvas0')),createAsset(el('canvas1'))]}catch(e){el('warning').hidden=false;document.querySelectorAll('.view').forEach(v=>v.hidden=true);el('camera').disabled=true}
window.addEventListener('resize',()=>update(sec));
window.addEventListener('pagehide',event=>{pause(true);if(!event.persisted)views.forEach(v=>v.dispose())});
update(sec);
window.__THREE_DIRECTOR__={ready:views.length===2,duration:10,fps:24,setTime:jump,step:dt=>jump(sec+dt),setPaused:pause,
 setState:s=>{if('hudVisible' in s)document.querySelectorAll('.tag').forEach(e=>e.hidden=!s.hudVisible)},
 getStats:()=>({t:sec,year:el('year').textContent,deney:data.deney,views:views.map(v=>v.stats())})};

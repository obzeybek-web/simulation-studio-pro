/* Temsili döner köprü sahası. Kayıt okumaz, yalnız verilen anlık durumu çizer. Ölçüler ölçekli değildir.
   saha: {hatlar:[{id,ad,aci,tur}], giris:{ad,aci,yer}, cikis:{ad,aci,yer}, araclar:[{id,aci}], loklar:[id], parcalar:[id], ekipler:[{id,tur}], gorevliler:[id], manevra:[id]}
   bilgi(): son çizilen durumun kayıtla karşılaştırılabilen özeti.
   durum: {kopru:açı, lok:{id:{yer,no,etiket,renk,hareket}}, arac:{id:hareket|null}, kisi:{id:{nerede,hat,oran}}, hat:{id:açık mı}, stok:{id:[raf,ayrılan]}, kapida:adet}
   hareket: {faz:[b0..b6], t, aci, park, nereden:[yer,no], nereye:[yer,no], gecis} */
function akisSahnesi(tuval,saha){
 const T=window.THREE,D=Math.PI/180,R=13,YAN=6,OLCEK=1.25,ARA=8.6,sinir=(x,a,b)=>Math.max(a,Math.min(b,x));
 const ciz3=new T.WebGLRenderer({canvas:tuval,antialias:true,preserveDrawingBuffer:true});
 ciz3.setPixelRatio(Math.min(2,window.devicePixelRatio||1));ciz3.shadowMap.enabled=true;ciz3.shadowMap.type=T.PCFShadowMap;ciz3.shadowMap.autoUpdate=false;
 const sahne=new T.Scene(),kam=new T.OrthographicCamera(-1,1,1,-1,.1,600),gunes=new T.DirectionalLight(0xfff3dc,2.3);
 gunes.position.set(-45,85,50);gunes.castShadow=true;Object.assign(gunes.shadow.camera,{left:-75,right:75,top:62,bottom:-62,near:1,far:240});
 gunes.shadow.mapSize.set(1536,1536);gunes.shadow.bias=-.0005;gunes.shadow.normalBias=.04;
 sahne.add(gunes,new T.HemisphereLight(0xeaf3ff,0xb3ad9c,1.9));
 const kutu=new T.BoxGeometry(1,1,1),silindir=new T.CylinderGeometry(.5,.5,1,18),kure=new T.SphereGeometry(.5,12,8),atilacak=[kutu,silindir,kure],malzeme={},yazilar=[];
 const boya=(renk,metal=.12)=>malzeme[renk+'-'+metal]||(malzeme[renk+'-'+metal]=new T.MeshStandardMaterial({color:renk,metalness:metal,roughness:metal>.3?.35:.8}));
 function toplu(liste,mat,geo=kutu){ // [x,y,z, boy,yükseklik,en, y ekseni açısı]
  const m=new T.InstancedMesh(geo,mat,liste.length),o=new T.Object3D();
  liste.forEach(([x,y,z,l,h,w,a=0],i)=>{o.position.set(x,y,z);o.rotation.set(0,a,0);o.scale.set(l,h,w);o.updateMatrix();m.setMatrixAt(i,o.matrix)});
  m.castShadow=m.receiveShadow=true;m.frustumCulled=false;return m;
 }
 const nokta=(aci,r,yan=0)=>{const x=Math.cos(aci*D),z=-Math.sin(aci*D);return [x*r-z*yan,z*r+x*yan]};
 function yazi(metin,zemin,ink,boy=32){
  const c=document.createElement('canvas'),g=c.getContext('2d'),f='600 '+boy+'px Bahnschrift, "Segoe UI", sans-serif';
  g.font=f;c.width=Math.ceil(g.measureText(metin).width)+boy;c.height=Math.ceil(boy*1.5);g.font=f;g.textAlign='center';g.textBaseline='middle';
  if(zemin){g.fillStyle=zemin;g.beginPath();g.roundRect(1,1,c.width-2,c.height-2,boy*.35);g.fill()}
  g.fillStyle=ink;g.fillText(metin,c.width/2,c.height/2+boy*.06);
  const t=new T.CanvasTexture(c);t.colorSpace=T.SRGBColorSpace;t.anisotropy=4;yazilar.push(t);return {t,oran:c.width/c.height};
 }
 const levhalar=[];
 function levha(metin,zemin,ink,sira=4,olcek=1){
  const e=yazi(metin,zemin,ink),s=new T.Sprite(new T.SpriteMaterial({map:e.t,depthTest:false,transparent:true}));
  s.renderOrder=sira;s.userData={oran:e.oran,olcek};atilacak.push(s.material);sahne.add(s);levhalar.push(s);return s;
 }

 /* Zemin, çukur, köprü ve hatlar */
 sahne.add(toplu([[2,-.35,0,420,.5,420]],boya(0xa4b1b1)),toplu([[0,-.05,0,2*R+3,.12,2*R+3]],boya(0x8d9a9b),silindir),toplu([[0,.02,0,2*R+.6,.1,2*R+.6]],boya(0x5b676b),silindir));
 const ray=[],travers=[];
 function hat(aci,r0,r1,yan0=0,yan1=0){
  const n=Math.max(1,Math.ceil((r1-r0)/1.5)),[ax,az]=nokta(aci,r0,yan0),[bx,bz]=nokta(aci,r1,yan1),a=Math.atan2(-(bz-az),bx-ax),l=Math.hypot(bx-ax,bz-az);
  for(const s of [-.78,.78])ray.push([(ax+bx)/2+Math.sin(a)*s,.2,(az+bz)/2+Math.cos(a)*s,l,.16,.14,a]);
  for(let i=0;i<n;i++){const u=(i+.5)/n;travers.push([ax+(bx-ax)*u,.05,az+(bz-az)*u,.34,.1,2.7,a])}
 }
 const yanlar=y=>i=>(i-(saha[y].yer-1)/2)*YAN,yan={giris:yanlar('giris'),cikis:yanlar('cikis')};
 for(const y of ['giris','cikis']){
  hat(saha[y].aci,R+.6,R+3);
  for(let i=0;i<saha[y].yer;i++){hat(saha[y].aci,R+3,R+9,0,yan[y](i));hat(saha[y].aci,R+9,R+24,yan[y](i),yan[y](i))}
 }
 const TUR={hat:0x2f6d8f,onarim:0x8a5a2b,test:0x6a4a9c},bina={};
 for(const h of saha.hatlar){
  hat(h.aci,R+.6,R+25);const a=h.aci*D,p=(r,y,s,l,yuk,w)=>{const [x,z]=nokta(h.aci,r,s);return [x,y,z,l,yuk,w,a]};
  sahne.add(toplu([p(R+16,.03,0,19,.1,7)],boya(0xd8d6c8)),toplu([p(R+25.6,2.3,0,.4,4.6,7.2),p(R+16,.7,-3.6,19,1.4,.3),p(R+16,.7,3.6,19,1.4,.3)],boya(0xe9ebe4)),
   toplu([p(R+25.6,4.9,0,.6,.7,7.4),p(R+16,1.5,-3.6,19.2,.35,.5),p(R+16,1.5,3.6,19.2,.35,.5)],boya(TUR[h.tur]||TUR.hat)));
  const kapi=toplu([p(R+6.4,1.1,0,.3,.35,7.2),p(R+6.4,.55,-3.4,.35,1.1,.35),p(R+6.4,.55,3.4,.35,1.1,.35)],boya(0xb0122c));sahne.add(kapi);bina[h.id]=kapi;
  const [x,z]=nokta(h.aci,R+30);levha(h.id+' '+h.ad,'#f4f6f4','#1c2830').position.set(x,3.4,z);
 }
 for(const v of saha.araclar){hat(v.aci,R+.6,R+10);const [x,z]=nokta(v.aci,R+12.5);levha(v.id+' park','#f4f6f4','#1c2830',4,.86).position.set(x,1.4,z)}
 for(const [y,r,ek] of [['giris',R+28.5,''],['cikis',R+28.5,'']]){const [x,z]=nokta(saha[y].aci,r,(saha[y].yer/2+.5)*YAN*(Math.cos(saha[y].aci*D)<0?-1:1));levha(saha[y].ad+ek,'#f4f6f4','#1c2830').position.set(x,1.6,z)}
 const DISARI=R+34;
 for(const [y,ad,renk] of [['giris','SAHA DIŞI',0xc2b9a4],['cikis','GÖREVDE',0x9fc0b0]]){
  const [x,z]=nokta(saha[y].aci,DISARI),[ux,uz]=nokta(saha[y].aci,DISARI,(saha[y].yer/2+1.6)*YAN*(Math.cos(saha[y].aci*D)<0?1:-1));
  sahne.add(toplu([[x,-.02,z,12,.1,Math.max(3,saha[y].yer)*YAN+3,saha[y].aci*D]],boya(renk)));levha(ad,'#24323d','#ffffff',4,.86).position.set(ux,1,uz);
 }
 sahne.add(toplu(ray,boya(0x77858c,.55)),toplu(travers,boya(0x5d625c)));
 const kopru=new T.Group();
 kopru.add(toplu([[0,.16,0,2*R,.3,4.6]],boya(0x6f7f86)),toplu([[0,.42,-.78,2*R,.16,.14],[0,.42,.78,2*R,.16,.14]],boya(0xc3ccd1,.55)),toplu([[0,.8,-2.4,2*R,.16,.16],[0,.8,2.4,2*R,.16,.16],...[-12,-6,0,6,12].flatMap(x=>[[x,.55,-2.4,.16,.6,.16],[x,.55,2.4,.16,.6,.16]])],boya(0xf0b429)),
  toplu([[R-1.4,1.2,3.4,2,1.8,1.6]],boya(0xc8501e)));sahne.add(kopru);
 const kopruAd=levha('Döner köprü','#c8501e','#ffffff',4,.86);kopruAd.position.set(0,1,R+3.4);

 /* Ambar: en geniş açı boşluğuna yerleşir. Raftaki kutu serbest, tezgâhtaki kutu ayrılmış parçadır. */
 const acilar=[saha.giris.aci,saha.cikis.aci,...saha.hatlar.map(h=>h.aci),...saha.araclar.map(v=>v.aci)].sort((a,b)=>a-b);
 const bosluk=acilar.map((a,i)=>[(i+1<acilar.length?acilar[i+1]:acilar[0]+360)-a,a]).sort((a,b)=>b[0]-a[0]||Math.abs(a[1]+a[0]/2-270)-Math.abs(b[1]+b[0]/2-270))[0],AMBAR=nokta(bosluk[1]+bosluk[0]/2,R+17);
 sahne.add(toplu([[AMBAR[0],.05,AMBAR[1],17,.12,9]],boya(0xd8d6c8)),toplu([[AMBAR[0],1.7,AMBAR[1]+4.4,17,.18,.3],[AMBAR[0]-8.4,1.5,AMBAR[1]+.6,.3,3,8],[AMBAR[0],.9,AMBAR[1]+4.4,17,1.6,.3]],boya(0xb98a4a)));
 levha('Ambar','#7a5416','#ffffff',4,.86).position.set(AMBAR[0]+12.4,1,AMBAR[1]+3);
 const AZAMI=8,raf=new T.InstancedMesh(kutu,boya(0xffffff),saha.parcalar.length*AZAMI*2);raf.castShadow=raf.receiveShadow=true;raf.frustumCulled=false;sahne.add(raf);
 const parcaYeri=i=>AMBAR[0]-6+i*(13/Math.max(1,saha.parcalar.length)),stokAd=saha.parcalar.map(()=>null);
 const kasa=toplu([[AMBAR[0]+10.4,.8,AMBAR[1]-1.5,2.4,1.5,2.4]],boya(0xb5803a));kasa.visible=false;sahne.add(kasa);

 /* Lokomotif, manevra aracı ve kişiler */
 function govde(renk){
  const g=new T.Group();
  g.add(toplu([[0,1.05,0,9,.5,2.5]],boya(0x26323a)),toplu([[0,2.35,0,8.9,2.1,2.7],[-3.55,3.6,0,1.9,.8,2.6],[3.55,3.6,0,1.9,.8,2.6]],boya(renk,.18)),toplu([[0,1.6,0,8.96,.3,2.76],[-3.6,4.05,0,2,.14,2.66],[3.6,4.05,0,2,.14,2.66]],boya(0xe9ecdf)),
   toplu([[-4.5,3.15,0,.12,.8,2.2],[4.5,3.15,0,.12,.8,2.2],[-3.5,3.25,0,1.5,.6,2.74],[3.5,3.25,0,1.5,.6,2.74]],boya(0x16384a,.45)),toplu([[0,3.6,0,4.6,.4,1.7],[-1.2,3.9,0,.9,.3,1.2],[1.2,3.9,0,.9,.3,1.2]],boya(0x6a7982,.3)),
   toplu([-3.3,-2,2,3.3].flatMap(x=>[-.95,.95].map(z=>[x,.62,z,1.05,1.05,.3])),boya(0x3a464d,.5)));
  g.scale.setScalar(OLCEK);sahne.add(g);return g;
 }
 const RENK=[0xb0402a,0x1f6f8b,0x3f7d3a,0x8a5fa8,0xb07d18,0x4a5a68,0xa04a72,0x2f7f74],lok={},etiket={},onbellek={};
 saha.loklar.forEach((k,i)=>{lok[k]=govde(RENK[i%RENK.length]);etiket[k]=levha(k,'#24323d','#ffffff',6)});
 const arac={};for(const v of saha.araclar){const g=new T.Group();g.add(toplu([[0,.9,0,4.6,.6,2.4]],boya(0x26323a)),toplu([[-.6,1.8,0,3.2,1.3,2.3],[1.5,2.3,0,1.4,2.3,2.3]],boya(0xf0b429)),toplu([[1.5,2.75,0,1.45,.7,2.34]],boya(0x16384a,.45)),toplu([-1.4,1.4].flatMap(x=>[-.95,.95].map(z=>[x,.5,z,.9,.9,.3])),boya(0x3a464d,.5)));g.scale.setScalar(OLCEK);sahne.add(g);arac[v.id]=g}
 const KISI={manevra:0xf0b429,ekip:0x2f6d8f,test:0x6a4a9c,serbest:0x1b7a43,ambar:0xb5651d},kisi={};
 const kisiler=[...saha.manevra.map(id=>[id,'manevra']),...saha.ekipler.map(e=>[e.id,e.tur]),...saha.gorevliler.map(id=>[id,'ambar'])];
 kisiler.forEach(([id,tur],i)=>{const g=new T.Group();g.add(toplu([[0,1.05,0,1,2.1,.8]],boya(KISI[tur]),silindir),toplu([[0,2.55,0,.95,.95,.95]],boya(0xe8c39e),kure),toplu([[0,2.95,0,1.1,.35,1.1]],boya(tur==='serbest'?0xffffff:0xf0b429),silindir));sahne.add(g);
  kisi[id]={g,ev:[AMBAR[0]-7+(i%8)*2.1,AMBAR[1]-6.2-Math.floor(i/8)*2]};const s=levha(id,'#ffffff','#1c2830',5,.72);kisi[id].ad=s});

 /* Hareketin ara pozu: yalnız kayıttaki yedi zaman sınırından hesaplanır, yeni olay üretmez. */
 const fark=(a,b)=>((b-a+540)%360)-180,aci=y=>y in saha&&saha[y].aci!==undefined?saha[y].aci:saha.hatlar.find(h=>h.id===y).aci;
 const yuva=(y,no)=>y==='giris'||y==='cikis'?[aci(y),R+16.5,yan[y](no)]:[aci(y),R+16,0];
 const yanda=(y,r)=>y*sinir((r-R-3)/6,0,1),koy=(g,a,r,s=0,y=0)=>{const [x,z]=nokta(a,r,yanda(s,r));g.position.set(x,y,z);g.rotation.y=a*D};
 const egri=x=>x*x*(3-2*x);
 function kesit(h){ // Hangi fazda, fazın neresinde ve köprü hangi açıda?
  const b=h.faz,t=h.t;let i=0;while(i<5&&t>=b[i+1])i++;
  const L=b[i+1]-b[i],u=L?sinir((t-b[i])/L,0,1):1,A=aci(h.nereden[0]),B=aci(h.nereye[0]),[x,y]=[[h.aci,h.park],[h.park,A],[A,A],[A,B],[B,B],[B,h.park]][i];
  if(i%2===0)return {i,bin:0,in_:0,aci:i===0?x+fark(x,y)*egri(u):x};
  const yarim=h.gecis/2/L;return {i,bin:egri(sinir(u/yarim,0,1)),in_:egri(sinir((u-1+yarim)/yarim,0,1)),aci:x+fark(x,y)*(L>h.gecis?egri(sinir((u-yarim)/(1-2*yarim),0,1)):1),x,y};
 }
 function tasi(h,k,v){
  const s=kesit(h),[A,ra,ya]=yuva(...h.nereden),[B,rb,yb]=yuva(...h.nereye),P=R+6,ara=(a,b,u)=>a+(b-a)*u;
  const yol=(r0,s0,orta,r1,s1)=>s.in_>0?[s.y,ara(orta,r1,s.in_),s1]:s.bin<1?[s.x,ara(r0,orta,s.bin),s0]:[s.aci,orta,0];
  if(k)koy(k,...(s.i<3?[A,ra,ya]:s.i>3?[B,rb,yb]:yol(ra,ya,4.6,rb,yb)),s.i===3&&s.bin>.5&&s.in_<.5?.25:0);
  if(v)koy(v,...(s.i===0?[h.park,P,0]:s.i===1?yol(P,0,0,ra-ARA,ya):s.i===2?[A,ra-ARA,ya]:s.i===3?yol(ra-ARA,ya,-4,rb-ARA,yb):s.i===4?[B,rb-ARA,yb]:yol(rb-ARA,yb,0,P,0)));
  return s.aci;
 }
 let ustten=false,cizilen={};
 function ayarla(d){
  let koprude=d.kopru;const yerde={dis:0,gorev:0};cizilen={};
  for(const v of saha.araclar){const h=d.arac[v.id];if(h)koprude=tasi(h,null,arac[v.id]);else koy(arac[v.id],v.aci,R+6);arac[v.id].visible=d.arac[v.id]!==undefined}
  for(const k of saha.loklar){
   const s=d.lok[k],g=lok[k];g.visible=etiket[k].visible=!!s.yer;if(!s.yer)continue;
   if(s.hareket)tasi(s.hareket,g,null);
   else if(s.yer==='dis'||s.yer==='gorev'){const y=s.yer==='dis'?'giris':'cikis',i=saha.loklar.indexOf(k)%Math.max(3,saha[y].yer);const [x,z]=nokta(saha[y].aci,DISARI,(i-(Math.max(3,saha[y].yer)-1)/2)*YAN);g.position.set(x,0,z);g.rotation.y=saha[y].aci*D;yerde[s.yer]++}
   else koy(g,...yuva(s.yer,s.no));
   const no=s.etiket+s.renk;if(etiket[k].userData.no!==no){const e=onbellek[no]||(onbellek[no]=yazi(s.etiket,s.renk,'#ffffff',34));etiket[k].material.map=e.t;etiket[k].material.needsUpdate=true;Object.assign(etiket[k].userData,{oran:e.oran,no})}
   etiket[k].position.set(g.position.x,8.4,g.position.z);cizilen[k]=[s.yer,s.no,s.etiket];
  }
  kopru.rotation.y=koprude*D;
  for(const h of saha.hatlar)bina[h.id].visible=!d.hat[h.id];
  for(const [id] of kisiler){
   const s=d.kisi[id],k=kisi[id];k.g.visible=k.ad.visible=!!s;if(!s)continue;let [x,z]=k.ev;
   if(s.nerede==='hat'){[x,z]=nokta(aci(s.hat),R+14+(s.sira||0)*3,4.9)}
   else if(s.nerede==='arac'){const p=arac[s.arac].position;[x,z]=[p.x+Math.sin(arac[s.arac].rotation.y)*2.5,p.z+Math.cos(arac[s.arac].rotation.y)*2.5]}
   else if(s.nerede==='yol'){const [hx,hz]=nokta(aci(s.hat),R+9,-4.9),u=s.oran;x=AMBAR[0]+(hx-AMBAR[0])*u;z=AMBAR[1]-5+(hz-AMBAR[1]+5)*u}
   else if(s.nerede==='raf'){x=parcaYeri(Math.max(0,saha.parcalar.indexOf(s.parca)))+1;z=AMBAR[1]-2.6}
   k.g.position.set(x,.1,z);k.ad.position.set(x,4.3,z);
  }
  const o=new T.Object3D(),gizli=new T.Matrix4().makeScale(0,0,0),yesil=new T.Color(0x2f9e63),sari=new T.Color(0xf0b429);
  saha.parcalar.forEach((p,i)=>{
   const [r,a]=d.stok[p];
   for(let j=0;j<AZAMI*2;j++){const ayri=j>=AZAMI,n=j%AZAMI,no=i*AZAMI*2+j;if(n<(ayri?a:r)){o.position.set(parcaYeri(i)+(n%2)*1.25,.65+Math.floor(n/2)*1.15,AMBAR[1]+(ayri?-1.6:2.4));o.scale.set(1.1,1.05,1.3);o.updateMatrix();raf.setMatrixAt(no,o.matrix)}else raf.setMatrixAt(no,gizli);raf.setColorAt(no,ayri?sari:yesil)}
   const m=p+' raf '+r+(a?' · ayrılan '+a:'');if(!stokAd[i]||stokAd[i].userData.no!==m){if(stokAd[i]){const e=onbellek[m]||(onbellek[m]=yazi(m,'#ffffff','#1c2830'));stokAd[i].material.map=e.t;stokAd[i].material.needsUpdate=true;stokAd[i].userData.oran=e.oran}else stokAd[i]=levha(m,'#ffffff','#1c2830',5,.8);stokAd[i].userData.no=m;stokAd[i].position.set(parcaYeri(i)+1,.4,AMBAR[1]+7+(i%2)*3)}
  });
  raf.instanceMatrix.needsUpdate=true;if(raf.instanceColor)raf.instanceColor.needsUpdate=true;kasa.visible=d.kapida>0;ciz3.shadowMap.needsUpdate=true;
 }
 const kose=[];for(const x of [-55,57])for(const [y,z] of [[0,42],[5,-43]])kose.push(new T.Vector3(x,y,z));
 function goster(zemin){
  const w=tuval.clientWidth,h=tuval.clientHeight;if(!w||!h)return;
  const pr=ciz3.getPixelRatio();if(tuval.width!==Math.floor(w*pr)||tuval.height!==Math.floor(h*pr))ciz3.setSize(w,h,false);
  ciz3.setClearColor(zemin);kam.position.set(...(ustten?[2,150,.01]:[2,96,96]));kam.lookAt(2,0,0);kam.updateMatrixWorld();
  const p=kose.map(v=>v.clone().applyMatrix4(kam.matrixWorldInverse)),en=[Math.min(...p.map(v=>v.x)),Math.max(...p.map(v=>v.x))],boy=[Math.min(...p.map(v=>v.y)),Math.max(...p.map(v=>v.y))];
  const yari=1.01*Math.max((boy[1]-boy[0])/2,(en[1]-en[0])/2*h/w),mx=(en[0]+en[1])/2,my=(boy[0]+boy[1])/2;
  Object.assign(kam,{left:mx-yari*w/h,right:mx+yari*w/h,bottom:my-yari,top:my+yari});kam.updateProjectionMatrix();
  const e=(w<460?12.5:17)*2*yari/h;for(const s of levhalar)s.scale.set(e*s.userData.olcek*s.userData.oran,e*s.userData.olcek,1);
  for(const [id] of kisiler)kisi[id].ad.visible=kisi[id].g.visible&&w>=460;
  ciz3.render(sahne,kam);
 }
 return {ayarla,goster,ustten:v=>{ustten=v},bilgi:()=>({lok:cizilen,konum:Object.fromEntries([...Object.entries(lok),...Object.entries(arac)].filter(x=>x[1].visible).map(([k,g])=>[k,[g.position.x,g.position.z]])),kopru:Math.round(((kopru.rotation.y/D)%360+360)%360),cizim:ciz3.info.render.calls,ucgen:ciz3.info.render.triangles}),
  kapat(){sahne.traverse(x=>{if(x.isInstancedMesh)x.dispose()});atilacak.forEach(x=>x.dispose());Object.values(malzeme).forEach(m=>m.dispose());yazilar.forEach(t=>t.dispose());gunes.shadow.dispose();ciz3.dispose()}};
}

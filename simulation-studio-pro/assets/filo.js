/* Temsili bakım sahası. Kayıt okumaz, yalnız kendisine verilen haftanın durumunu çizer. Ölçüler ölçekli değildir.
   saha: {yerler:[{ad,kisa,tur}], lok:[{id,tur}], renk:{tür:sayı}, durum:{harf:renk}}
   durum: {harfler:'SSH…', acik:[yer başına 'var' | 'yapim' | 'yok'], yeni:[yer başına doğru/yanlış], doluluk:[0–1 veya null]} */
function filoSahnesi(tuval,saha){
 const T=window.THREE,N=saha.lok.length,YER=saha.yerler.length,ARALIK=8,SATIR=Math.ceil(N/2),SIK=6.6;
 const Z=Math.max(YER*ARALIK,SATIR*SIK)/2+2,X0=-55,X1=52,yerZ=i=>(i-(YER-1)/2)*ARALIK,satirZ=i=>(Math.floor(i/2)-(SATIR-1)/2)*SIK;
 const ciz3=new T.WebGLRenderer({canvas:tuval,antialias:true,preserveDrawingBuffer:true});
 ciz3.setPixelRatio(Math.min(2,window.devicePixelRatio||1));
 ciz3.shadowMap.enabled=true;ciz3.shadowMap.type=T.PCFShadowMap;ciz3.shadowMap.autoUpdate=false;
 const sahne=new T.Scene(),kam=new T.OrthographicCamera(-1,1,1,-1,.1,600);
 const gunes=new T.DirectionalLight(0xfff3dc,2.3);gunes.position.set(-45,85,50);gunes.castShadow=true;
 Object.assign(gunes.shadow.camera,{left:-75,right:75,top:60,bottom:-60,near:1,far:240});
 gunes.shadow.mapSize.set(1536,1536);gunes.shadow.bias=-.0005;gunes.shadow.normalBias=.04;
 sahne.add(gunes,new T.HemisphereLight(0xeaf3ff,0xb3ad9c,1.9));
 const kutu=new T.BoxGeometry(1,1,1),teker=new T.CylinderGeometry(.5,.5,1,14),atilacak=[kutu,teker],malzeme={};
 const boya=(renk,metal=.12)=>malzeme[renk+'-'+metal]||(malzeme[renk+'-'+metal]=new T.MeshStandardMaterial({color:renk,metalness:metal,roughness:metal>.3?.35:.8}));
 function toplu(liste,mat,geo=kutu){
  const m=new T.InstancedMesh(geo,mat,liste.length),o=new T.Object3D();
  liste.forEach(([x,y,z,l,h,w],i)=>{o.position.set(x,y,z);o.scale.set(l,h,w);o.updateMatrix();m.setMatrixAt(i,o.matrix)});
  m.castShadow=m.receiveShadow=true;m.frustumCulled=false;return m;
 }
 const yazilar=[],adlar=[];
 function yazi(metin,zemin,ink,boy=30){
  const c=document.createElement('canvas'),g=c.getContext('2d'),f='600 '+boy+'px Bahnschrift, "Segoe UI", sans-serif';
  g.font=f;c.width=Math.ceil(g.measureText(metin).width)+boy;c.height=Math.ceil(boy*1.5);
  g.font=f;g.textAlign='center';g.textBaseline='middle';
  if(zemin){g.fillStyle=zemin;g.beginPath();g.roundRect(1,1,c.width-2,c.height-2,boy*.35);g.fill()}
  g.fillStyle=ink;g.fillText(metin,c.width/2,c.height/2+boy*.06);
  const t=new T.CanvasTexture(c);t.colorSpace=T.SRGBColorSpace;t.anisotropy=4;yazilar.push(t);return {t,oran:c.width/c.height};
 }
 function yerYazisi(metin,x,z,yuk,ink='#24323d'){
  const y=yazi(metin,null,ink,44),m=new T.Mesh(new T.PlaneGeometry(yuk*y.oran,yuk),new T.MeshBasicMaterial({map:y.t,transparent:true,depthWrite:false}));
  atilacak.push(m.geometry,m.material);m.rotation.x=-Math.PI/2;m.position.set(x,.2,z);return m;
 }

 /* Zemin, bölgeler ve raylar */
 sahne.add(toplu([[(X0+X1)/2,-.35,0,X1-X0,.5,2*Z]],boya(0x9fadae)));
 const bolge=[[-22,17,'BEKLEYEN'],[1.5,24,'HAZIR'],[27.5,24,'GÖREVDE'],[46,9,'ARIZA']];
 sahne.add(toplu(bolge.map(([x,l])=>[x,-.06,0,l,.08,2*Z-2]),boya(0xb9c4c2)));
 bolge.forEach(([x,,ad])=>sahne.add(yerYazisi(ad,x,Z-1.9,2.5)));
 const ray=[],travers=[];
 function hat(x0,x1,z){for(const s of [-.78,.78])ray.push([(x0+x1)/2,.16,z+s,x1-x0,.16,.14]);for(let x=x0+.6;x<x1;x+=1.5)travers.push([x,.03,z,.34,.1,2.7])}
 for(let i=0;i<YER;i++)hat(X0+2,-14,yerZ(i));
 for(let i=0;i<SATIR;i++)hat(-10,50,satirZ(2*i));
 sahne.add(toplu(ray,boya(0x77858c,.55)),toplu(travers,boya(0x5d625c)));

 /* Bakım hatları ve atölye yerleri: önü açık kesit bina, yapım iskelesi veya boş yer */
 const yerler=saha.yerler.map((y,i)=>{
  const z=yerZ(i),g={},grup=(ad,...ic)=>{g[ad]=new T.Group();g[ad].add(...ic);sahne.add(g[ad])};
  const bina=renk=>[toplu([[-45,.02,z,19,.1,6.6]],boya(0xd8d6c8)),toplu([[-54.3,2.6,z,.4,5.2,6.9],[-45,2.6,z-3.35,19,5.2,.3]],boya(0xe9ebe4)),
   toplu([[-45,5.05,z-3.3,19.2,.7,.5],[-54.2,5.05,z,.6,.7,7],[-45,.35,z+3.3,19,.5,.3]],boya(renk)),
   toplu([[-36,2.6,z-3.3,.35,5.2,.35],[-36,2.6,z+3.3,.35,5.2,.35],[-36,5.05,z,.45,.6,7]],boya(renk))];
  grup('var',...bina(y.tur==='atolye'?0x8a5a2b:0x35607c));grup('yeni',...bina(0x0b8a77));
  const isk=[];for(const x of [-53,-49,-45,-41,-37])for(const s of [-3.2,3.2])isk.push([x,2.4,z+s,.22,4.8,.22]);
  for(const h of [2,4.6])for(const s of [-3.2,3.2])isk.push([-45,h,z+s,16.2,.2,.2]);
  grup('yapim',toplu(isk,boya(0xd99a12)),toplu([[-35.5,.7,z,.3,1,6]],boya(0xf0b429)));
  grup('yok',toplu([[-45,.02,z-3.2,18,.06,.22],[-45,.02,z+3.2,18,.06,.22],[-54,.02,z,.22,.06,6.4],[-36,.02,z,.22,.06,6.4]],boya(0xe8ecea)));
  [y.ad,y.kisa].forEach((metin,dar)=>{
   const e=yazi(metin,'#f4f6f4','#1c2830',30),ad=new T.Sprite(new T.SpriteMaterial({map:e.t,depthTest:false,transparent:true}));
   ad.center.set(1,.5);ad.position.set(X0-1,2.6,z);ad.userData={oran:e.oran,dar:!!dar};ad.renderOrder=4;atilacak.push(ad.material);sahne.add(ad);adlar.push(ad);
  });
  // Direk: yılın ortalama doluluğu.
  const govde=toplu([[-33.6,2.6,z-3,.9,5.2,.9]],new T.MeshStandardMaterial({color:0xffffff,transparent:true,opacity:.35}));govde.castShadow=false;atilacak.push(govde.material);
  const dolu=new T.Mesh(kutu,boya(0xc8501e));dolu.position.set(-33.6,0,z-3);sahne.add(govde,dolu);
  return {g,govde,dolu};
 });

 /* Lokomotifler: her parça türü tek çizim çağrısı */
 const PARCA=[[0x26323a,.12,[[0,1.05,0,9,.5,2.5]]],['tur',.18,[[0,2.35,0,8.9,2.1,2.7],[-3.55,3.6,0,1.9,.8,2.6],[3.55,3.6,0,1.9,.8,2.6]]],[0xe9ecdf,.1,[[0,1.6,0,8.96,.3,2.76],[-3.6,4.05,0,2,.14,2.66],[3.6,4.05,0,2,.14,2.66]]],
  [0x16384a,.45,[[-4.5,3.15,0,.12,.8,2.2],[4.5,3.15,0,.12,.8,2.2],[-3.5,3.25,0,1.5,.6,2.74],[3.5,3.25,0,1.5,.6,2.74]]],[0x6a7982,.3,[[0,3.6,0,4.6,.4,1.7],[-1.2,3.9,0,.9,.3,1.2],[1.2,3.9,0,.9,.3,1.2]]]];
 const TEKER=[];for(const x of [-3.3,-2,2,3.3])for(const z of [-.8,.8])TEKER.push([x,.62,z]);
 const parcalar=PARCA.map(([renk,metal,liste])=>{
  const m=new T.InstancedMesh(kutu,boya(renk==='tur'?0xffffff:renk,metal),N*liste.length);
  if(renk==='tur')saha.lok.forEach((k,i)=>liste.forEach((_,j)=>m.setColorAt(i*liste.length+j,new T.Color(saha.renk[k.tur]))));
  return {m,liste};
 });
 const tekerler=new T.InstancedMesh(teker,boya(0x3a464d,.5),N*TEKER.length);
 [...parcalar.map(p=>p.m),tekerler].forEach(m=>{m.castShadow=m.receiveShadow=true;m.frustumCulled=false;sahne.add(m)});
 const etiket={},levha=saha.lok.map(()=>{const s=new T.Sprite(new T.SpriteMaterial({depthTest:false,transparent:true}));s.renderOrder=5;atilacak.push(s.material);sahne.add(s);return s});
 const etiketi=(k,h)=>etiket[k+h]||(etiket[k+h]=yazi(k,saha.durum[h],'#ffffff',34));

 /* Her durumun yeri. Görevde ve hazır bölgelerinde her lokomotifin yeri sabittir, eksik olan kolay görülür. */
 function yerlestir(harfler){
  const say={R:0,K:0,O:0},at=saha.yerler.map((y,i)=>y.tur==='atolye'?i:-1).filter(i=>i>=0),rutin=saha.yerler.map((y,i)=>y.tur==='atolye'?-1:i).filter(i=>i>=0);
  return [...harfler].map((h,i)=>{
   if(h==='.')return null;
   if(h==='S'||h==='Y')return [i%2?33.2:21.8,satirZ(i)];
   if(h==='H')return [i%2?7.2:-4.2,satirZ(i)];
   if(h==='A')return [46,satirZ(i)];
   if(h==='O'||h==='B')return [-45,yerZ(at[say.O++%at.length])];
   const s=h==='K'?at:rutin,n=say[h]++;return [n<s.length?-27:-17.3,yerZ(s[n%s.length])];
  });
 }
 const yer=saha.lok.map(()=>null);let hedef=yer.slice(),ustten=false,sonHarf='',sonAlt='';
 const o=new T.Object3D();
 function koy(){
  const gizli=new T.Matrix4().makeScale(0,0,0);
  saha.lok.forEach((_,i)=>{
   const p=yer[i];
   parcalar.forEach(({m,liste})=>liste.forEach(([x,y,z,l,h,w],j)=>{if(p){o.rotation.set(0,0,0);o.position.set(p[0]+x,y,p[1]+z);o.scale.set(l,h,w);o.updateMatrix()}m.setMatrixAt(i*liste.length+j,p?o.matrix:gizli)}));
   TEKER.forEach(([x,y,z],j)=>{if(p){o.rotation.set(Math.PI/2,0,0);o.position.set(p[0]+x,y,p[1]+z);o.scale.set(1.05,.34,1.05);o.updateMatrix()}tekerler.setMatrixAt(i*TEKER.length+j,p?o.matrix:gizli)});
   levha[i].visible=!!p;if(p)levha[i].position.set(p[0],6.4,p[1]);
  });
  [...parcalar.map(p=>p.m),tekerler].forEach(m=>{m.instanceMatrix.needsUpdate=true});ciz3.shadowMap.needsUpdate=true;
 }
 function ayarla(d,aniden){
  const alt=JSON.stringify([d.acik,d.yeni,d.doluluk]);
  if(alt!==sonAlt){
   sonAlt=alt;
   yerler.forEach((y,i)=>{
    y.g.var.visible=d.acik[i]==='var'&&!d.yeni[i];y.g.yeni.visible=d.acik[i]==='var'&&d.yeni[i];y.g.yapim.visible=d.acik[i]==='yapim';y.g.yok.visible=d.acik[i]!=='var';
    const v=d.acik[i]==='var'?d.doluluk[i]:null;y.govde.visible=y.dolu.visible=v!==null;
    if(v!==null){const h=Math.max(.05,5.2*Math.min(1,v));y.dolu.scale.set(.92,h,.92);y.dolu.position.y=h/2}
   });ciz3.shadowMap.needsUpdate=true;
  }
  if(d.harfler!==sonHarf){
   hedef=yerlestir(d.harfler);
   [...d.harfler].forEach((h,i)=>{if(h!=='.'){const e=etiketi(saha.lok[i].id,h);levha[i].material.map=e.t;levha[i].material.needsUpdate=true;levha[i].userData.oran=e.oran}});
   hedef.forEach((h,i)=>{if(!h||!yer[i]||aniden)yer[i]=h&&h.slice()});
   sonHarf=d.harfler;koy();
  }
 }
 /* Bir kare ilerlet. Bütün lokomotifler yerine vardıysa yanlış döner. */
 function ilerle(dt){
  let suren=false;const k=Math.min(1,dt*9);
  hedef.forEach((h,i)=>{const p=yer[i];if(h&&p&&(p[0]!==h[0]||p[1]!==h[1])){for(const j of [0,1]){p[j]+=(h[j]-p[j])*k;if(Math.abs(h[j]-p[j])<.05)p[j]=h[j]}suren=suren||p[0]!==h[0]||p[1]!==h[1]}});
  koy();return suren;
 }
 const kose=[];for(const x of [X0,X1])for(const y of [0,6])for(const z of [-Z,Z])kose.push(new T.Vector3(x,y,z));
 function goster(zemin){
  const w=tuval.clientWidth,h=tuval.clientHeight;if(!w||!h)return;
  const pr=ciz3.getPixelRatio();if(tuval.width!==Math.floor(w*pr)||tuval.height!==Math.floor(h*pr))ciz3.setSize(w,h,false);
  ciz3.setClearColor(zemin);
  const cx=(X0+X1)/2;kam.position.set(...(ustten?[cx,150,.01]:[cx+17,112,88]));kam.lookAt(cx,0,0);kam.updateMatrixWorld();
  const p=kose.map(v=>v.clone().applyMatrix4(kam.matrixWorldInverse)),pay=w<460?9:Math.min(26,118*(X1-X0)/w),en=[Math.min(...p.map(v=>v.x))-pay,Math.max(...p.map(v=>v.x))],boy=[Math.min(...p.map(v=>v.y)),Math.max(...p.map(v=>v.y))];
  const yari=1.01*Math.max((boy[1]-boy[0])/2,(en[1]-en[0])/2*h/w),mx=(en[0]+en[1])/2,my=(boy[0]+boy[1])/2;
  Object.assign(kam,{left:mx-yari*w/h,right:mx+yari*w/h,bottom:my-yari,top:my+yari});kam.updateProjectionMatrix();
  const e=Math.max(2.7,12.5*2*yari/h);levha.forEach(s=>s.scale.set(e*(s.userData.oran||1),e,1));
  const k=(w<460?15:17)*2*yari/h;adlar.forEach(s=>{s.visible=s.userData.dar===w<460;s.scale.set(k*s.userData.oran,k,1)});
  ciz3.render(sahne,kam);
 }
 return {ayarla,ilerle,goster,ustten:v=>{ustten=v},bilgi:()=>({harfler:sonHarf,cizim:ciz3.info.render.calls,ucgen:ciz3.info.render.triangles}),
  kapat(){sahne.traverse(x=>{if(x.isInstancedMesh)x.dispose()});atilacak.forEach(x=>x.dispose());Object.values(malzeme).forEach(m=>m.dispose());yazilar.forEach(t=>t.dispose());gunes.shadow.dispose();ciz3.dispose()}};
}

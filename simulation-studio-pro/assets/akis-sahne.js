/* Temsili döner köprü sahası. Kayıt okumaz, yalnız verilen anlık durumu çizer. Ölçüler ölçekli değildir.
   saha: {hatlar:[{id,ad,aci,tur}], giris:{ad,aci,yer}, cikis:{ad,aci,yer}, araclar:[{id,aci}], loklar:[id], parcalar:[id], ekipler:[{id,tur}], gorevliler:[id], manevra:[id]}
   bilgi(): son çizilen durumun kayıtla karşılaştırılabilen özeti.
   durum: {t:dakika, kopru:açı, lok:{id:{yer,no,etiket,renk,hareket}}, arac:{id:hareket|null}, kisi:{id:{nerede,hat,oran}}, hat:{id:açık mı}, stok:{id:[raf,ayrılan]}, kapida:adet}
   gorunum({kip:'genel'|'birinci'|'ucuncu', kim, isik:'saat'|'sabit', hava, ustten, bakis:açı, kenar}): yalnız kamera, ışık ve hava. Durumu değiştirmez.
   hareket: {faz:[b0..b6], t, aci, park, nereden:[yer,no], nereye:[yer,no], gecis} */
/* Işık ve hava yalnız görüntüdür: kayda, süreye ve karara girmez. Her değer yalnız saatten ve seçimden hesaplanır, geri sarınca aynı görüntü çıkar.
   Temsili gün: 40° enlem, gün doğumu 06.00, gün batımı 18.00. Tarih, konum ve hava ölçümü yoktur. */
const akisGecis=(a,b,x)=>{x=Math.max(0,Math.min(1,(x-a)/(b-a)));return x*x*(3-2*x)};
const AKIS_HAVA={acik:()=>[0,0],yagmur:()=>[1,0],sis:()=>[0,1],degisen:t=>[akisGecis(780,815,t)*(1-akisGecis(940,985,t)),1-akisGecis(450,540,t)]}; // [yağmur, sis]
const AKIS_PARLAK=.35,akisPuruz=yagmur=>.8-.62*yagmur; // Metal yüzeyin ve zeminin pürüzü. Zemin ıslandıkça parlar.
function akisIsik(t,hava){
 const H=(t-720)*Math.PI/720,f=40*Math.PI/180,yon=[-Math.sin(H),Math.cos(f)*Math.cos(H),Math.sin(f)*Math.cos(H)],el=Math.asin(yon[1])*180/Math.PI,[yagmur,sis]=AKIS_HAVA[hava](t); // x doğu, z güney
 return {yon,el,yagmur,sis,kapali:Math.max(yagmur,sis*.92),gun:akisGecis(-8,14,el),alaca:Math.exp(-(((el-1)/7)**2)),gece:1-akisGecis(-5,7,el)};
}
/* Gök: fotoğraf veya ölçüm değil, saatten hesaplanan doğrusal ışıma. Renkler ve güneş burada bir kez yazılır, hem aşağıdaki işlev hem gölgelendirici bunları kullanır.
   Güneşin tepesi 62 + 3'tür, yani 1'in çok üstünde. Gece, yağmur ve siste gökte böyle bir kaynak yoktur, saha lambaları ayrı nokta ışıktır. Kalibre değildir. */
const AKIS_RENK={ZEN:[.36,.47,.72],UFUK:[.84,.90,.97],GECE:[.034,.047,.086],BULUT:[.60,.64,.69],BGECE:[.050,.058,.074],YER:[.27,.28,.27],KIZIL:[1.5,.6,.2]},AKIS_GUNES={disk:62,hale:3,ic:3,dis:5,sonum:6};
function akisGokAni(i){ // Bir anın gök katsayıları
 const sari=akisGecis(0,25,i.el),gorunen=akisGecis(-2,3,i.el)*(1-.985*i.kapali);
 return {yon:i.yon,gun:i.gun,koyu:1-i.gun,alaca:i.alaca,kapali:i.kapali,yagmur:i.yagmur,isik:[1,.55+.4*sari,.28+.58*sari].map(x=>x*gorunen)};
}
const akisPerde=g=>[0,1,2].map(k=>AKIS_RENK.BULUT[k]*.8*g.gun*(1-.3*g.yagmur)+g.koyu*AKIS_RENK.BGECE[k]+.12*g.alaca*AKIS_RENK.KIZIL[k]); // Sisin rengi
const akisGunesi=aci=>AKIS_GUNES.disk*(1-akisGecis(AKIS_GUNES.ic,AKIS_GUNES.dis,aci))+AKIS_GUNES.hale*Math.exp(-aci/AKIS_GUNES.sonum); // Güneşe açı, derece
function akisIsima(g,x,y,z,r,gunesli=true){ // Birim yönden gelen ışıma. Gölgelendiricideki GOK ile aynı formül, denetim ikisini karşılaştırır.
 const R=AKIS_RENK,[sx,sy,sz]=g.yon,ust=Math.max(0,y),ufuk=(1-ust)**4,yer=akisGecis(.02,-.06,y),yakin=Math.max(0,(x*sx+z*sz)/Math.max(1e-6,Math.sqrt((x*x+z*z)*(sx*sx+sz*sz)))),kizil=g.alaca*Math.exp(-ust*6)*(.22+.78*yakin**3);
 const gunes=gunesli?akisGunesi(Math.acos(Math.max(-1,Math.min(1,x*sx+y*sy+z*sz)))*180/Math.PI):0;
 for(let k=0;k<3;k++){
  const acik=(R.ZEN[k]+(R.UFUK[k]-R.ZEN[k])*ufuk)*g.gun+g.koyu*R.GECE[k]*(.7+.5*ufuk)+kizil*R.KIZIL[k],bulut=R.BULUT[k]*(.8+.2*ust)*g.gun*(1-.3*g.yagmur)+g.koyu*R.BGECE[k]+.12*kizil*R.KIZIL[k];
  const gok=acik+(bulut-acik)*g.kapali,alt=R.YER[k]*(g.gun*(1-.35*g.kapali)*.9+.1);r[k]=gok+(alt-gok)*yer+gunes*g.isik[k];
 }
 return r;
}
const AKIS_GOK_GLSL=(()=>{const v=a=>'vec3('+a.map(x=>x.toFixed(4)).join(',')+')',s=x=>x.toFixed(4),R=AKIS_RENK,G=AKIS_GUNES;return `
varying vec3 vYon;uniform vec3 gYon,gIsik;uniform float gGun,gKoyu,gAlaca,gKapali,gYagmur;
float gecis(float a,float b,float x){x=clamp((x-a)/(b-a),0.,1.);return x*x*(3.-2.*x);}
void main(){
 vec3 y=normalize(vYon);float ust=max(0.,y.y),ufuk=pow(1.-ust,4.),yer=gecis(.02,-.06,y.y),yakin=max(0.,dot(y.xz,gYon.xz)/max(1e-6,length(y.xz)*length(gYon.xz)));
 float kizil=gAlaca*exp(-ust*6.)*(.22+.78*yakin*yakin*yakin),aci=degrees(acos(clamp(dot(y,gYon),-1.,1.))),gunes=${s(G.disk)}*(1.-gecis(${s(G.ic)},${s(G.dis)},aci))+${s(G.hale)}*exp(-aci/${s(G.sonum)});
 vec3 acik=mix(${v(R.ZEN)},${v(R.UFUK)},ufuk)*gGun+gKoyu*${v(R.GECE)}*(.7+.5*ufuk)+kizil*${v(R.KIZIL)};
 vec3 bulut=${v(R.BULUT)}*(.8+.2*ust)*gGun*(1.-.3*gYagmur)+gKoyu*${v(R.BGECE)}+.12*kizil*${v(R.KIZIL)};
 gl_FragColor=vec4(mix(mix(acik,bulut,gKapali),${v(R.YER)}*(gGun*(1.-.35*gKapali)*.9+.1),yer)+gunes*gIsik,1.);
}`})();

/* İki sahnenin ortak çizicisi: tek WebGL bağlamı, tek gök ve tek çevre haritası. Görüntü her çizimden sonra sahnenin 2B tuvaline kopyalanır.
   Çevre ışığı yalnız Three.js'in belgeli yordamlarıyla kurulur: CubeCamera, PMREMGenerator.fromCubemap, ShaderMaterial ve LightProbe.
   Süzülmüş harita pahalıdır, bu yüzden ADIM dakikalık anahtar saatlerde üretilir ve iki komşu anahtar her karede kesin saate göre karıştırılır. Süzme doğrusal olduğu için
   karışım da süzülmüş bir haritadır ve anahtar değişirken basamak kalmaz. Karışım ile o anın göğü arasında kalan yaygın ışık farkı ışık sondasına yazılır. Sonuç yalnız saate bağlıdır.
   Yalnız okunacak olan çizilir: kameranın görmediği gök yüzü ve hiçbir yüzeyin okumadığı harita düzeyi atlanır, sonuç değişmez. */
function akisCizici(){
 const T=window.THREE,D=Math.PI/180,ADIM=20,AZAMI_HARITA=8,GOK_BOY=256,ciz3=window.SSP3B.cizici({canvas:document.createElement('canvas'),antialias:true});
 ciz3.shadowMap.enabled=true;ciz3.shadowMap.type=T.PCFShadowMap;
 const destek=ciz3.extensions.has('EXT_color_buffer_float')||ciz3.extensions.has('EXT_color_buffer_half_float'),haritalar=new Map();
 let ariza=null,kup=null,kamera=null,gokSahne=null,gokMat=null,pmrem=null,kutu=null,kupta='',kuptaYuz=0,son='',ornekler=null,cevre=null,karisim=null,karisKamera=null,karisSahne=null,karisMat=null;
 /* Katsayılar: 16×32 yönde dokuz temel işlev. Güneş bu ızgaraya sığmaz, ekseni çevresindeki toplamı ayrıca alınır. */
 const yonler=[],eksen=[0,0,0],basis=(x,y,z)=>{const b=new Array(9).fill(0);T.SphericalHarmonics3.getBasisAt(new T.Vector3(x,y,z),b);return b};
 for(let j=0;j<16;j++){const e=((j+.5)/16-.5)*Math.PI,c=Math.cos(e);for(let k=0;k<32;k++){const a=(k+.5)/32*2*Math.PI,x=c*Math.cos(a),y=Math.sin(e),z=c*Math.sin(a);yonler.push([x,y,z,basis(x,y,z).map(b=>b*c*Math.PI/16*Math.PI/16)])}}
 for(let d=.05;d<90;d+=.1){const c=Math.cos(d*D),p=2*Math.PI*Math.sin(d*D)*.1*D*akisGunesi(d);eksen[0]+=p;eksen[1]+=p*c;eksen[2]+=p*(3*c*c-1)/2}
 function katsayi(g){
  const c=new Float64Array(27),r=[0,0,0],t=basis(...g.yon);
  for(const [x,y,z,b] of yonler){akisIsima(g,x,y,z,r,false);for(let n=0;n<9;n++)for(let k=0;k<3;k++)c[n*3+k]+=b[n]*r[k]}
  for(let n=0;n<9;n++)for(let k=0;k<3;k++)c[n*3+k]+=eksen[n?n<4?1:2:0]*t[n]*g.isik[k];return c;
 }
 const kapla=f=>{const e=ciz3.autoClear;ciz3.autoClear=false;try{f()}finally{ciz3.autoClear=e}}; // Küpün her pikseli yazılır, önce temizlemek boş iştir.
 const EKSEN=[[1,0,0],[-1,0,0],[0,1,0],[0,-1,0],[0,0,1],[0,0,-1]],ic=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2],carp=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
 function gorunenYuz(k){ // Kameranın görebileceği küp yüzleri, bit maskesi. Yalnız kesin görünmeyen yüz elenir, kenarda iki teksellik pay vardır.
  const kose=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([x,y])=>new T.Vector3(x,y,.5).unproject(k).sub(k.position).toArray()),yan=kose.map((c,i)=>carp(c,kose[(i+1)%4])),orta=[0,1,2].map(n=>kose.reduce((a,c)=>a+c[n],0));let m=0;
  EKSEN.forEach((e,i)=>{
   const [u,v]=EKSEN.filter((_,n)=>!(n%2)&&n>>1!==i>>1),pay=1+4/GOK_BOY,uc=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([a,b])=>e.map((x,n)=>x+pay*(a*u[n]+b*v[n])));
   const disi=[u,v].some(w=>[-1,1].some(s=>kose.every(c=>ic(c,e)*pay<s*ic(c,w)))),otesi=yan.some(n=>{const s=Math.sign(ic(n,orta));return uc.every(c=>s*ic(n,c)<0)});if(!disi&&!otesi)m|=1<<i;
  });
  return m;
 }
 function gokCiz(g,ad,yuzler=63){ // Göğü doğrusal RGBA16F küpe çizer, yalnız istenen ve henüz çizilmemiş yüzleri.
  if(kupta!==ad){kupta='';kuptaYuz=0}const eksik=yuzler&~kuptaYuz;if(!eksik)return;
  if(!kup){
   kup=new T.WebGLCubeRenderTarget(GOK_BOY,{type:T.HalfFloatType,depthBuffer:false});kamera=new T.CubeCamera(.1,10,kup);gokSahne=new T.Scene();kutu=new T.BoxGeometry(2,2,2);pmrem=new T.PMREMGenerator(ciz3);
   gokMat=new T.ShaderMaterial({uniforms:Object.fromEntries(['gYon','gIsik'].map(k=>[k,{value:new T.Vector3()}]).concat(['gGun','gKoyu','gAlaca','gKapali','gYagmur'].map(k=>[k,{value:0}]))),vertexShader:'varying vec3 vYon;void main(){vYon=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',fragmentShader:AKIS_GOK_GLSL,side:T.BackSide,depthTest:false,depthWrite:false,toneMapped:false});
   gokSahne.add(new T.Mesh(kutu,gokMat));
  }
  const u=gokMat.uniforms;u.gYon.value.set(...g.yon);u.gIsik.value.set(...g.isik);u.gGun.value=g.gun;u.gKoyu.value=g.koyu;u.gAlaca.value=g.alaca;u.gKapali.value=g.kapali;u.gYagmur.value=g.yagmur;
  kapla(()=>{if(eksik===63||kamera.coordinateSystem===null){kamera.update(ciz3,gokSahne);kuptaYuz=63}else{for(let i=0;i<6;i++)if(eksik>>i&1){ciz3.setRenderTarget(kup,i);ciz3.render(gokSahne,kamera.children[i])}ciz3.setRenderTarget(null);kuptaYuz|=eksik}});kupta=ad;
 }
 function dene(f){ // Desteksiz aygıt önceden bellidir ve hata değildir. Buradaki her hata beklenmeyendir: saklanmaz, sayfada ve konsolda görünür, düz ışıkla sürülür.
  if(!destek||ariza)return null;
  try{return f()}catch(e){ariza=String(e&&e.message||e);cevre=null;son='';console.error('Çevre ışığı beklenmeyen bir hatayla kapandı:',e);return null}
 }
 function anahtarHarita(an,hava){ // Bir anahtar saatin süzülmüş haritası. En eski harita yeniden kullanılır.
  const ad=an+' '+hava;let h=haritalar.get(ad);if(h)haritalar.delete(ad);
  else{const g=akisGokAni(akisIsik(an,hava));let eski=null;if(haritalar.size>=AZAMI_HARITA){const [k,x]=haritalar.entries().next().value;haritalar.delete(k);eski=x.hedef}gokCiz(g,ad);h={hedef:pmrem.fromCubemap(kup.texture,eski),sh:katsayi(g)}}
  haritalar.set(ad,h);return h;
 }
 function karistir(a,b,u,ilk=1){ // İki haritanın her pürüz düzeyi aynı doğrultuda okunur ve doğrusal karıştırılır. Yüzeylerin okuduğu en keskin düzeyin altındakiler çizilmez, hepsini yalnız denetim ister.
  if(!karisim){
   karisim=pmrem.fromCubemap(kup.texture);karisKamera=new T.CubeCamera(.1,10,karisim);karisSahne=new T.Scene();
   karisMat=new T.ShaderMaterial({uniforms:{a:{value:null},b:{value:null},u:{value:0},duzey:{value:0}},vertexShader:'varying vec3 vYon;void main(){vYon=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',fragmentShader:'varying vec3 vYon;uniform samplerCube a,b;uniform float u,duzey;void main(){vec3 y=normalize(vYon);gl_FragColor=vec4(mix(textureLod(a,y,duzey).rgb,textureLod(b,y,duzey).rgb,u),1.);}',side:T.BackSide,depthTest:false,depthWrite:false,toneMapped:false});
   karisSahne.add(new T.Mesh(kutu,karisMat));
  }
  const k=karisMat.uniforms,boy=karisim.width;k.a.value=a.hedef.texture;k.b.value=b.hedef.texture;k.u.value=u;
  kapla(()=>{for(let m=ilk;m<karisim.texture.mipmaps.length;m++){karisim.viewport.set(0,0,boy>>m,boy>>m);karisKamera.activeMipmapLevel=m;k.duzey.value=m;karisKamera.update(ciz3,karisSahne)}});
  karisim.viewport.set(0,0,boy,boy);
 }
 const ilkDuzey=yagmur=>{const r=Math.min(AKIS_PARLAK,akisPuruz(yagmur));return Math.max(0,Math.floor((a=>a*r*(2-r))(Math.log2(GOK_BOY)-3)-.001))}; // Three.js pürüzü r olan yüzeyde son düzey × r(2−r) düzeyini okur.
 return {ciz3,destek,ariza:()=>ariza,
  onDerle(nesneler,k,sahne,birlesimler){ // Işık sayısı değişince Three.js her nesnenin programını yeniden seçer. Bütün birleşimler baştan ve arka planda derlenir, oynatırken kare uzamaz. Örnekler çizicinindir: düzen değişip sahne yeniden kurulsa da programlar kalır.
   if(ornekler||!karisim)return;ornekler=nesneler.map(n=>{const y=n.clone();y.material=n.material.clone();return y});const golge=new T.InstancedMesh(kutu,new T.MeshDepthMaterial({side:T.BackSide}),1);
   for(const kur of birlesimler){kur();for(const n of ornekler)ciz3.compile(n,k,sahne);ciz3.setRenderTarget(karisim);ciz3.compile(golge,k,sahne);ciz3.setRenderTarget(null)} // Gölge ekrana değil hedefe çizilir, programı da öyle seçilir.
   ornekler.push(golge);
  },
  cevre(an,hava){return dene(()=>{
   const ad=an+' '+hava;if(son===ad)return cevre;const bas=Math.floor(an/ADIM)*ADIM,u=(an-bas)/ADIM,a=anahtarHarita(bas,hava),b=u?anahtarHarita(bas+ADIM,hava):a;karistir(a,b,u,ilkDuzey(akisIsik(an,hava).yagmur));
   cevre={harita:karisim.texture,anahtar:bas,pay:u,a,b,fark:katsayi(akisGokAni(akisIsik(an,hava))).map((x,n)=>x-(1-u)*a.sh[n]-u*b.sh[n])};son=ad;return cevre;
  })},
  gok:(an,hava,k=null)=>dene(()=>{gokCiz(akisGokAni(akisIsik(an,hava)),an+' '+hava,k?gorunenYuz(k):63);return kup.texture}),
  oku(an,hava){return dene(()=>{ // Yalnız denetim: göğün ve süzülmüş haritanın GPU'daki değerleri, altı yüz.
   const c=this.cevre(an,hava);karistir(c.a,c.b,c.pay,0);const yuz=h=>Array.from({length:6},(_,f)=>{const b=new Uint16Array(h.width*h.width*4);ciz3.readRenderTargetPixels(h,0,0,h.width,h.width,b,f);return b});this.gok(an,hava);return {boy:kup.width,gok:yuz(kup),harita_boy:karisim.width,harita:yuz(karisim),tur:c.harita.type===T.HalfFloatType&&kup.texture.type===T.HalfFloatType?'RGBA16F':'başka',anahtar:c.anahtar,pay:c.pay};
  })},
  kapat(){for(const h of haritalar.values())h.hedef.dispose();for(const n of ornekler||[])n.material.dispose();for(const x of [kup,karisim,pmrem,gokMat,karisMat,kutu])if(x)x.dispose();ciz3.dispose()}};
}

function akisSahnesi(cizici,tuval,saha){
 const T=window.THREE,ciz3=cizici.ciz3,cikti2=tuval.getContext('2d',{alpha:false}),D=Math.PI/180,R=13,YAN=6,OLCEK=1.25,ARA=8.6,sinir=(x,a,b)=>Math.max(a,Math.min(b,x));
 const sahne=new T.Scene(),kam=new T.OrthographicCamera(-1,1,1,-1,.1,600),gunes=new T.DirectionalLight(0xfff3dc,2.3);
 gunes.position.set(-45,85,50);gunes.castShadow=true;Object.assign(gunes.shadow.camera,{left:-75,right:75,top:62,bottom:-62,near:1,far:240});
 gunes.shadow.mapSize.set(1536,1536);gunes.shadow.bias=-.0005;gunes.shadow.normalBias=.04;
 const yarimKure=new T.HemisphereLight(0xeaf3ff,0xb3ad9c,1.9),gok=new T.Color();gunes.shadow.autoUpdate=false;const gunesler=[gunes,gunes.clone()];gunesler[1].visible=false;sahne.add(...gunesler,yarimKure);
 const kutu=new T.BoxGeometry(1,1,1),silindir=new T.CylinderGeometry(.5,.5,1,18),kure=new T.SphereGeometry(.5,12,8),atilacak=[kutu,silindir,kure],malzeme={},yazilar=[];
 const boya=(renk,metal=.12)=>malzeme[renk+'-'+metal]||(malzeme[renk+'-'+metal]=new T.MeshStandardMaterial({color:renk,metalness:metal,roughness:metal>.3?AKIS_PARLAK:akisPuruz(0)}));
 const KAYNAK=1,YIGIN=2,GOLGE=3; // Çizim katmanları, yiginKur'da açıklanır.
 function toplu(liste,mat,geo=kutu){ // [x,y,z, boy,yükseklik,en, y ekseni açısı]
  const m=new T.InstancedMesh(geo,mat,liste.length),o=new T.Object3D();
  liste.forEach(([x,y,z,l,h,w,a=0],i)=>{o.position.set(x,y,z);o.rotation.set(0,a,0);o.scale.set(l,h,w);o.updateMatrix();m.setMatrixAt(i,o.matrix)});
  m.castShadow=m.receiveShadow=true;m.frustumCulled=m.matrixAutoUpdate=false;m.layers.set(KAYNAK);return m;
 }
 const mKutu={};
 function modelEkle(g,ad,olcu,renk,y=0){
  const parcalar=window.SSP3B.model(ad);let b=mKutu[ad];
  if(!b){b=new T.Box3();const v=new T.Vector3();for(const p of parcalar){const a=p.geometry.attributes.position;for(let i=0;i<a.count;i++)b.expandByPoint(v.fromBufferAttribute(a,i))}mKutu[ad]=b}
  const dx=Math.max(1e-3,b.max.x-b.min.x),dy=Math.max(1e-3,b.max.y-b.min.y),dz=Math.max(1e-3,b.max.z-b.min.z),[sx,sy,sz]=olcu(dx,dy,dz),cx=(b.min.x+b.max.x)/2,cz=(b.min.z+b.max.z)/2;
  for(const p of parcalar)g.add(toplu([[-cx*sx,y-b.min.y*sy,-cz*sz,sx,sy,sz]],renk!=null&&p.boya?boya(renk,p.material.metalness):p.material,p.geometry));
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
  const e=yazi(metin,zemin,ink),s=new T.Sprite(new T.SpriteMaterial({map:e.t,depthTest:false,transparent:true,toneMapped:false,fog:false}));
  s.renderOrder=sira;s.userData={oran:e.oran,olcek};atilacak.push(s.material);sahne.add(s);levhalar.push(s);return s;
 }

 /* Zemin, çukur, köprü ve hatlar */
 const zeminAgi=toplu([[2,-.35,0,420,.5,420]],boya(0xa4b1b1));zeminAgi.castShadow=false; // Altında bir şey yoktur, gölge haritasını boşuna doldurmasın.
 sahne.add(zeminAgi,toplu([[0,-.05,0,2*R+3,.12,2*R+3]],boya(0x8d9a9b),silindir),toplu([[0,.02,0,2*R+.6,.1,2*R+.6]],boya(0x5b676b),silindir));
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
 modelEkle(kopru,'kopru',(x,y,z)=>[2*R/x,Math.min(1,2.2/y),Math.min(7/z,Math.max(1,4.6/z))],0x6f7f86,.08);sahne.add(kopru);
 const kopruAd=levha('Döner köprü','#c8501e','#ffffff',4,.86);kopruAd.position.set(0,1,R+3.4);

 /* Ambar: en geniş açı boşluğuna yerleşir. Raftaki kutu serbest, tezgâhtaki kutu ayrılmış parçadır. */
 const acilar=[saha.giris.aci,saha.cikis.aci,...saha.hatlar.map(h=>h.aci),...saha.araclar.map(v=>v.aci)].sort((a,b)=>a-b);
 const bosluklar=acilar.map((a,i)=>[(i+1<acilar.length?acilar[i+1]:acilar[0]+360)-a,a]).sort((a,b)=>b[0]-a[0]||Math.abs(a[1]+a[0]/2-270)-Math.abs(b[1]+b[0]/2-270)),bosluk=bosluklar[0],AMBAR=nokta(bosluk[1]+bosluk[0]/2,R+17);
 sahne.add(toplu([[AMBAR[0],.05,AMBAR[1],17,.12,9]],boya(0xd8d6c8)),toplu([[AMBAR[0],1.7,AMBAR[1]+4.4,17,.18,.3],[AMBAR[0]-8.4,1.5,AMBAR[1]+.6,.3,3,8],[AMBAR[0],.9,AMBAR[1]+4.4,17,1.6,.3]],boya(0xb98a4a)));
 levha('Ambar','#7a5416','#ffffff',4,.86).position.set(AMBAR[0]+12.4,1,AMBAR[1]+3);
 const AZAMI=8,raf=new T.InstancedMesh(kutu,boya(0xffffff),saha.parcalar.length*AZAMI*2);raf.castShadow=raf.receiveShadow=true;raf.frustumCulled=false;sahne.add(raf);
 const parcaYeri=i=>AMBAR[0]-6+i*(13/Math.max(1,saha.parcalar.length)),stokAd=saha.parcalar.map(()=>null);
 const kasa=toplu([[AMBAR[0]+10.4,.8,AMBAR[1]-1.5,2.4,1.5,2.4]],boya(0xb5803a));kasa.visible=false;sahne.add(kasa);

 /* Lokomotif, manevra aracı ve kişiler */
 function govde(renk){
  const g=new T.Group();
  modelEkle(g,'lokomotif',(x,y,z)=>[9/x,3.5/y,2.6/z],renk,.22);
  g.scale.setScalar(OLCEK);sahne.add(g);return g;
 }
 const RENK=[0xb0402a,0x1f6f8b,0x3f7d3a,0x8a5fa8,0xb07d18,0x4a5a68,0xa04a72,0x2f7f74],lok={},etiket={},onbellek={};
 saha.loklar.forEach((k,i)=>{lok[k]=govde(RENK[i%RENK.length]);etiket[k]=levha(k,'#24323d','#ffffff',6)});
 const arac={};for(const v of saha.araclar){const g=new T.Group();g.add(toplu([[0,.9,0,4.6,.6,2.4]],boya(0x26323a)),toplu([[-.6,1.8,0,3.2,1.3,2.3],[1.5,2.3,0,1.4,2.3,2.3]],boya(0xf0b429)),toplu([[1.5,2.75,0,1.45,.7,2.34]],boya(0x16384a,.45)),toplu([-1.4,1.4].flatMap(x=>[-.95,.95].map(z=>[x,.5,z,.9,.9,.3])),boya(0x3a464d,.5)));g.scale.setScalar(OLCEK);sahne.add(g);arac[v.id]=g}
 const KISI={manevra:0xf0b429,ekip:0x2f6d8f,test:0x6a4a9c,serbest:0x1b7a43,ambar:0xb5651d},kisi={};
 const kisiler=[...saha.manevra.map(id=>[id,'manevra']),...saha.ekipler.map(e=>[e.id,e.tur]),...saha.gorevliler.map(id=>[id,'ambar'])];
 const ustaOlcu=(x,y)=>{const s=3.1/y;return [s,s,s]};
 kisiler.forEach(([id,tur],i)=>{const g=new T.Group();modelEkle(g,'usta',ustaOlcu,KISI[tur]);sahne.add(g);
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
 /* Saatlik ışık, HDR çevre, hava ve şahıs kamerası. Sabit ışıkta ve açık havada 0.6.8 görünümü aynen kalır. */
 const saatlik=[],lambaMat=new T.MeshStandardMaterial({color:0x4a4a44,emissive:0xffd9a0,emissiveIntensity:0}),farMat=new T.MeshStandardMaterial({color:0xd8dcd6,emissive:0xfff0cf,emissiveIntensity:0});atilacak.push(lambaMat,farMat);
 const direkler=bosluklar.slice(0,4).map(([g,a])=>nokta(a+g/2,R+2.6)),lambalar=direkler.map(([x,z])=>{const p=new T.PointLight(0xffd9a0,0,70,2);p.position.set(x,11.4,z);return p});
 saatlik.push(toplu(direkler.map(([x,z])=>[x,6,z,.28,12,.28]),boya(0x3f4a50,.4)),toplu(direkler.map(([x,z])=>[x,12,z,1.5,.3,1.5]),lambaMat),...lambalar);saatlik[1].castShadow=false;
 for(const g of Object.values(lok)){const f=toplu([-4.57,4.57].flatMap(x=>[-.85,.85].map(z=>[x,1.95,z,.1,.34,.34])),farMat);f.castShadow=false;g.add(f);saatlik.push(f)}
 sahne.add(...saatlik.slice(0,2+lambalar.length));saatlik.forEach(x=>{x.visible=false});
 const DAMLA=2600,tohum=(()=>{let s=20261223;return Float32Array.from({length:DAMLA*4},()=>{s=(s+0x6D2B79F5)|0;let x=Math.imul(s^s>>>15,1|s);x=x+Math.imul(x^x>>>7,61|x)^x;return ((x^x>>>14)>>>0)/4294967296})})();
 const damla=new T.LineSegments(new T.BufferGeometry().setAttribute('position',new T.BufferAttribute(Float32Array.from({length:DAMLA*6},(_,n)=>tohum[(n/6|0)*4+n%3]),3)).setAttribute('ek',new T.BufferAttribute(Float32Array.from({length:DAMLA*4},(_,n)=>n%2?(n>>1)%2:tohum[(n>>2)*4+3]),2)), // Her damlanın yeri kesin saatten ekran kartında hesaplanır.
  new T.ShaderMaterial({uniforms:{an:{value:0},saydam:{value:.5},merkez:{value:new T.Vector2()},alan:{value:new T.Vector3()},renk:{value:new T.Color(0xe3edf4)}},transparent:true,depthWrite:false,toneMapped:false,
   vertexShader:'attribute vec2 ek;uniform float an;uniform vec2 merkez;uniform vec3 alan;void main(){vec2 p=merkez-.5*alan.x+mod(position.xy*alan.x-merkez+.5*alan.x,alan.x);float y=alan.y-mod(position.z*alan.y+(5.+2.*ek.x)*an,alan.y);gl_Position=projectionMatrix*viewMatrix*vec4(vec3(p.x,y,p.y)+ek.y*alan.z*vec3(.12,1.,.05),1.);}',
   fragmentShader:'uniform vec3 renk;uniform float saydam;void main(){gl_FragColor=vec4(renk,saydam);\n#include <colorspace_fragment>\n}'}));
 damla.frustumCulled=false;damla.visible=false;damla.renderOrder=2;atilacak.push(damla.geometry,damla.material);sahne.add(damla);
 const islak=[0xa4b1b1,0x8d9a9b,0x5b676b,0xd8d6c8].map(r=>[boya(r),new T.Color(r)]),perde=new T.Fog(0xffffff,1,2),goz=new T.PerspectiveCamera(50,1,.2,700),AY=[-.42,.76,.5],GOLGE_ADIM=6;
 const gozlemci=new T.Group();modelEkle(gozlemci,'usta',ustaOlcu,0x24323d);gozlemci.visible=false;sahne.add(gozlemci);
 /* Aynı yüzeyli parçalar tek çağrıda çizilir. Kaynak ağlar (KAYNAK katmanı) yerinde kalır ve 0.6.8 ile piksel piksel aynı olan sabit gündüz genel bakışını çizer. Öteki görünümlerde aynı parçalar,
    aynı biçim, yer, renk ve yüzeyle yığınlardan (YIGIN) çizilir. Gölge yalnız derinliktir, bu yüzden gölge atan parçalar yüzeye bakılmadan biçim başına tek yığındadır (GOLGE). */
 const rafGolge=new T.InstancedMesh(kutu,boya(0xffffff),raf.count),sahipler=[],yiginlar=[],M4=new T.Matrix4(),SIFIR=new T.Matrix4().makeScale(0,0,0);
 function yiginKur(){
  const ozel=new Set([...islak.map(x=>x[0]),lambaMat,farMat]),beyaz=new T.Color(1,1,1),sinif=new Map(),sahip=new Map(),sabitler=[],oynayan=[];sahne.updateMatrixWorld(true);
  sahne.traverse(m=>{if(!m.isInstancedMesh||m===raf)return;(m.parent!==sahne||m===kasa||saatlik.includes(m)||Object.values(bina).includes(m)?oynayan:sabitler).push(m)});
  const ekle=(ad,m,i,mat,renk,katman)=>{let y=sinif.get(ad);if(!y)sinif.set(ad,y={geo:m.geometry,mat,katman,oge:[],sabit:0});const o={renk,yerel:new T.Matrix4()};m.getMatrixAt(i,o.yerel);y.oge.push(o);return [y,y.oge.length-1,o.yerel]};
  for(const [liste,oynar] of [[sabitler,false],[oynayan,true]])for(const m of liste){ // Önce yerinde duranlar: yalnız sondaki oynayan bölüm yeniden yüklenir.
   const s=m.material,o=ozel.has(s),mat=o?s:boya(0xffffff,s.metalness),parca=[];
   for(let i=0;i<m.count;i++){parca.push(ekle(m.geometry.uuid+mat.uuid,m,i,mat,o?beyaz:s.color,YIGIN));if(m.castShadow)parca.push(ekle(m.geometry.uuid,m,i,mat,null,GOLGE))}
   if(oynar){const g=m.parent===sahne?m:m.parent,ad=g.uuid+(saatlik.includes(m)?m.uuid:'');if(!sahip.has(ad))sahip.set(ad,{g,ek:m,parca:[],yer:[]});sahip.get(ad).parca.push(...parca)}else for(const [y] of parca)y.sabit=y.oge.length;
  }
  Object.assign(boya(0xffffff,.18),{polygonOffset:true,polygonOffsetUnits:-4}); // Kabinin yan yüzü ile tavanı 0,02 birimlik şeritte aynı düzlemdedir: orada hep kabin görünür, çizgi titremez.
  for(const y of sinif.values()){
   const n=y.ag=new T.InstancedMesh(y.geo,y.mat,y.oge.length);y.oge.forEach((o,i)=>{n.setMatrixAt(i,o.yerel);if(o.renk)n.setColorAt(i,o.renk)});n.instanceMatrix.setUsage(T.DynamicDrawUsage);n.layers.set(y.katman);
   n.castShadow=y.katman===GOLGE;n.receiveShadow=true;n.frustumCulled=n.matrixAutoUpdate=false;n.renderOrder=[islak[2][0],islak[1][0],islak[0][0]].indexOf(y.mat)+1;sahne.add(n);yiginlar.push(y); // Altta kalan zemin en son boyanır, örtülen pikseli hesaplanmaz.
  }
  sahipler.push(...sahip.values());
  rafGolge.instanceMatrix=raf.instanceMatrix;rafGolge.castShadow=true;rafGolge.frustumCulled=false;rafGolge.layers.set(GOLGE);sahne.add(rafGolge); // Rafın gölgesi renksiz ikizindendir: gölge geçişi tek programla çizilir.
 }
 function yiginla(){ // Yalnız yeri veya görünürlüğü değişenin parçaları yeniden yazılır.
  for(const s of sahipler){
   const g=s.g,var_=g.visible&&s.ek.visible,yer=var_?[...g.position,g.rotation.y,g.scale.x]:[];if(s.var===var_&&yer.every((x,i)=>x===s.yer[i]))continue;
   s.var=var_;s.yer=yer;if(var_)g.updateMatrix();for(const [y,no,yerel] of s.parca){y.ag.setMatrixAt(no,var_?M4.multiplyMatrices(g.matrix,yerel):SIFIR);y.kirli=true}
  }
  for(const y of yiginlar)if(y.kirli){const q=y.ag.instanceMatrix;y.kirli=false;q.clearUpdateRanges();q.addUpdateRange(16*y.sabit,16*(y.ag.count-y.sabit));q.needsUpdate=true}
 }
 let gor={kip:'genel',kim:'gozlemci',isik:'sabit',hava:'acik',bakis:270,kenar:0,ustten:false},isik=akisIsik(720,'acik'),an=720,cevre=null,bakan={kip:'genel',var:true},pozlama=1,sis=[.6,.64,.69];
 const sonda=new T.LightProbe();sonda.visible=false;sahne.add(sonda);
 function isikla(){
  const saatli=gor.isik==='saat',i=isik=akisIsik(an,gor.hava),ac=1-.9*i.kapali;cevre=saatli?cizici.cevre(an,gor.hava):null;sis=saatli?akisPerde(akisGokAni(i)):[.6,.64,.69];
  sahne.environment=cevre?cevre.harita:null;sonda.visible=!!cevre;if(cevre)sonda.sh.coefficients.forEach((v,n)=>v.set(cevre.fark[n*3],cevre.fark[n*3+1],cevre.fark[n*3+2]));pozlama=1+.5*i.gece;
  saatlik.forEach(x=>{x.visible=saatli});lambalar.forEach(p=>{p.intensity=300*i.gece;p.visible=saatli&&i.gece>0/* Sönük ışık görüntüye bir şey katmaz ama her pikselde hesaplanır. */});lambaMat.emissiveIntensity=7*i.gece;farMat.emissiveIntensity=5*Math.max(i.gece,.5*i.kapali);
  if(saatli){ // Renk ve toplam şiddet kesin saattendir. Yön, GOLGE_ADIM dakikalık iki komşu anahtardadır: gölge kenarı teksel teksel atlamaz, aralığın son üçte birinde iki gölge arasında geçer.
   const gunduz=i.el>-2.5,sari=akisGecis(0,25,i.el),siddet=(gunduz?2.4*akisGecis(-2,6,i.el):.5*akisGecis(-3,-8,i.el))*ac,k=Math.floor(an/GOLGE_ADIM),u=Math.max(0,3*(an/GOLGE_ADIM-k)-2);
   gunesler.forEach((g,n)=>{
    const m=k+(k+n)%2,a=akisIsik(m*GOLGE_ADIM,'acik'),y=a.el>-2.5?[a.yon[0],Math.max(.09,a.yon[1]),a.yon[2]]:AY,l=110/Math.hypot(...y);
    g.position.set(y[0]*l,y[1]*l,y[2]*l);if(gunduz)g.color.setRGB(1,.55+.4*sari,.28+.58*sari);else g.color.setRGB(.55,.68,1);g.intensity=siddet*(m===k?1-u:u);g.visible=m===k||u>0;
   });
   yarimKure.intensity=cevre?0:.4+1.5*i.gun;
  }else{gunesler.forEach((g,n)=>{g.visible=!n});gunes.position.set(-45,85,50);gunes.color.set(0xfff3dc);gunes.intensity=2.3*(1-.6*i.kapali);yarimKure.intensity=1.9}
  for(const {shadow:{camera:s}} of gunesler){const k=saatli?75:62;if(s.top!==k){s.top=k;s.bottom=-k;s.updateProjectionMatrix()}}
  for(const [m,r] of islak){m.roughness=akisPuruz(i.yagmur);m.color.copy(r).multiplyScalar(1-.42*i.yagmur)}
 }
 function havaCiz(sahis){
  const i=isik,saatli=gor.isik==='saat',var_=saatli||i.yagmur>0||i.sis>0,o=Math.max(1e-4,i.sis+.3*i.yagmur);sahne.fog=var_?perde:null;
  if(var_){
   const p=saatli?pozlama:1;perde.color.setRGB(...sis.map(x=>Math.min(1,x*p)**(1/2.2))); // Sis, renk dönüşümünden sonra karışır.
   [perde.near,perde.far]=sahis?[6,45+90/o]:[88,130+95/o];
  }
  damla.visible=i.yagmur>0;if(!damla.visible)return;
  const u=damla.material.uniforms;u.an.value=an;u.merkez.value.set(sahis?goz.position.x:2,sahis?goz.position.z:0);u.alan.value.set(...(sahis?[56,24,.8]:[150,46,2.6]));u.saydam.value=.5*(.6+.4*i.gun);damla.geometry.setDrawRange(0,2*Math.round(DAMLA*i.yagmur));
 }
 let sakli=null;
 function sahisKamerasi(oran){ // Kişi, kabin veya sabit gözlemci. Konum yalnız çizilen kayıttan gelir. Seçilen sahada değilse genel bakış kalır.
  const birinci=gor.kip==='birinci',arka=(g,y)=>[g.position.x,g.position.y,g.position.z,...y];let p,arac_=false;gozlemci.visible=false;
  if(gor.kim==='gozlemci'){const [x,z]=nokta(gor.bakis,R+7,gor.kenar),l=Math.hypot(x,z);p=[x,0,z,-x/l,-z/l];gozlemci.position.set(x,.1,z);gozlemci.visible=!birinci}
  else if(lok[gor.kim]&&lok[gor.kim].visible){const g=lok[gor.kim],a=g.rotation.y;arac_=true;p=arka(g,[-Math.cos(a),Math.sin(a)])}
  else if(kisi[gor.kim]&&kisi[gor.kim].g.visible){p=arka(kisi[gor.kim].g,kisi[gor.kim].yon);if(birinci){sakli=kisi[gor.kim].g;sakli.visible=false}}
  bakan={kip:p?gor.kip:'genel',istenen:gor.kip,kim:gor.kim,var:!!p};if(!p)return false;
  const [x,y,z,fx,fz]=p,[ileri,yan_,boy,hx,hy]=arac_?(birinci?[5.9,0,5.35,22,2.6]:[-15,6.5,10.5,8,1.6]):birinci?[.6,0,2.7,20,1.9]:gor.kim==='gozlemci'?[-8.5,2.6,7.6,9,1.4]:[-7.5,2.6,5.4,9,1.6];
  goz.aspect=oran;goz.position.set(x+fx*ileri-fz*yan_,y+boy,z+fz*ileri+fx*yan_);goz.lookAt(x+fx*hx,y+hy,z+fz*hx);goz.updateProjectionMatrix();goz.updateMatrixWorld();return true;
 }

 let cizilen={},rafImza='';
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
  kopru.rotation.y=koprude*D;an=d.t;isikla();
  for(const h of saha.hatlar)bina[h.id].visible=!d.hat[h.id];
  for(const [id] of kisiler){
   const s=d.kisi[id],k=kisi[id];k.g.visible=k.ad.visible=!!s;if(!s)continue;let [x,z]=k.ev,yon=null;
   if(s.nerede==='hat'){[x,z]=nokta(aci(s.hat),R+14+(s.sira||0)*3,4.9)}
   else if(s.nerede==='arac'){const p=arac[s.arac].position;const a=arac[s.arac].rotation.y;[x,z]=[p.x+Math.sin(a)*2.5,p.z+Math.cos(a)*2.5];yon=[-Math.cos(a),Math.sin(a)]}
   else if(s.nerede==='yol'){const [hx,hz]=nokta(aci(s.hat),R+9,-4.9),u=s.oran;x=AMBAR[0]+(hx-AMBAR[0])*u;z=AMBAR[1]-5+(hz-AMBAR[1]+5)*u;const a=Math.PI*s.donus,p=hx-AMBAR[0],q=hz-AMBAR[1]+5;yon=[p*Math.cos(a)-q*Math.sin(a),p*Math.sin(a)+q*Math.cos(a)]} // Teslimden sonra geldiği yöne döner.
   else if(s.nerede==='raf'){x=parcaYeri(Math.max(0,saha.parcalar.indexOf(s.parca)))+1;z=AMBAR[1]-2.6}
   yon=yon||[-x,-z];const l=Math.hypot(...yon)||1;k.yon=[yon[0]/l,yon[1]/l];k.g.position.set(x,.1,z);k.ad.position.set(x,s.nerede==='arac'&&(gor.isik==='saat'||gor.kip!=='genel')?6.8:4.3,z);
  }
  kasa.visible=d.kapida>0;const stok=JSON.stringify(d.stok);if(stok===rafImza)return;rafImza=stok; // Raf yalnız stok değişince yeniden yazılır.
  const o=new T.Object3D(),yesil=new T.Color(0x2f9e63),sari=new T.Color(0xf0b429);
  saha.parcalar.forEach((p,i)=>{
   const [r,a]=d.stok[p];
   for(let j=0;j<AZAMI*2;j++){const ayri=j>=AZAMI,n=j%AZAMI,no=i*AZAMI*2+j;if(n<(ayri?a:r)){o.position.set(parcaYeri(i)+(n%2)*1.25,.65+Math.floor(n/2)*1.15,AMBAR[1]+(ayri?-1.6:2.4));o.scale.set(1.1,1.05,1.3);o.updateMatrix();raf.setMatrixAt(no,o.matrix)}else raf.setMatrixAt(no,SIFIR);raf.setColorAt(no,ayri?sari:yesil)}
   const m=p+' raf '+r+(a?' · ayrılan '+a:'');if(!stokAd[i]||stokAd[i].userData.no!==m){if(stokAd[i]){const e=onbellek[m]||(onbellek[m]=yazi(m,'#ffffff','#1c2830'));stokAd[i].material.map=e.t;stokAd[i].material.needsUpdate=true;stokAd[i].userData.oran=e.oran}else stokAd[i]=levha(m,'#ffffff','#1c2830',5,.8);stokAd[i].userData.no=m;stokAd[i].position.set(parcaYeri(i)+1,.4,AMBAR[1]+7+(i%2)*3)}
  });
  raf.instanceMatrix.needsUpdate=true;if(raf.instanceColor)raf.instanceColor.needsUpdate=true;
 }
 /* Adlar üst üste gelirse sıradaki ad en az kayacağı yöne çekilir. Önce lokomotifler yerleşir, sonra yer adları, sonra kişiler ve stok. Sabit gündüz genel bakışta 0.6.8 yerleri korunur. */
 const oncelik=[6,4,5],iz=new T.Vector3();
 function adlariAyir(kamera,w,h,ayir){
  const yer=[],sirali=[];
  for(const s of levhalar){
   s.center.set(.5,.5);if(!ayir||!s.visible)continue;
   iz.copy(s.position).project(kamera);if(Math.abs(iz.z)<=1&&Math.abs(iz.x)<=1.2&&Math.abs(iz.y)<=1.2&&s.userData.boy>=2)sirali.push([oncelik.indexOf(s.renderOrder),(iz.x+1)/2*w,(iz.y+1)/2*h,s]);
  }
  for(const [sinif,x,y,s] of sirali.sort((a,b)=>a[0]-b[0]||a[1]-b[1])){ // Aynı sınıftakiler soldan sağa. Yan yana duran kişilerin adı önce yana kayar.
   const H=s.userData.boy,W=H*s.userData.oran;let dx=0,dy=0,yon=0;
   for(let n=0;n<16;n++){
    const o=yer.find(o=>Math.abs(o[0]-x-dx)<(o[2]+W)/2+1&&Math.abs(o[1]-y-dy)<(o[3]+H)/2+1);if(!o)break;
    const p=(o[2]+W)/2+1.5-Math.abs(x+dx-o[0]),q=(o[3]+H)/2+1.5-Math.abs(y+dy-o[1]);if(n<6&&(p<=q||sinif===2&&Math.abs(dx)<2*W))dx+=x>=o[0]||sinif===2&&o[4]===2?p:-p;else{yon=yon||(y+dy>=o[1]?1:-1);dy=o[1]-y+yon*((o[3]+H)/2+1.5)} // Altı denemeden sonra yalnız tek yöne gider, sarkaç olmaz.
   }
   s.center.set(.5-dx/W,.5-dy/H);yer.push([x+dx,y+dy,W,H,sinif]);
  }
 }
 const kose=[];for(const x of [-55,57])for(const [y,z] of [[0,42],[5,-43]])kose.push(new T.Vector3(x,y,z));
 function goster(zemin){
  const w=tuval.clientWidth,h=tuval.clientHeight,pr=Math.min(2,window.devicePixelRatio||1);if(!w||!h)return;
  if(ciz3.getPixelRatio()!==pr)ciz3.setPixelRatio(pr);const W=Math.floor(w*pr),H=Math.floor(h*pr),cikti=ciz3.domElement;if(cikti.width!==W||cikti.height!==H)ciz3.setSize(w,h,false);if(tuval.width!==W||tuval.height!==H){tuval.width=W;tuval.height=H}
  const saatli=gor.isik==='saat';ciz3.toneMapping=saatli?T.NeutralToneMapping:T.NoToneMapping;ciz3.toneMappingExposure=saatli?pozlama:1;
  ciz3.setClearColor(zemin);kam.position.set(...(gor.ustten?[2,150,.01]:[2,96,96]));kam.lookAt(2,0,0);kam.updateMatrixWorld();
  const p=kose.map(v=>v.clone().applyMatrix4(kam.matrixWorldInverse)),en=[Math.min(...p.map(v=>v.x)),Math.max(...p.map(v=>v.x))],boy=[Math.min(...p.map(v=>v.y)),Math.max(...p.map(v=>v.y))];
  const yari=1.01*Math.max((boy[1]-boy[0])/2,(en[1]-en[0])/2*h/w),mx=(en[0]+en[1])/2,my=(boy[0]+boy[1])/2;
  Object.assign(kam,{left:mx-yari*w/h,right:mx+yari*w/h,bottom:my-yari,top:my+yari});kam.updateProjectionMatrix();
  const boyu=(w<460?12.5:17),e=boyu*2*yari/h,sahis=gor.kip!=='genel'&&sahisKamerasi(w/h);if(gor.kip==='genel'){bakan={kip:'genel',istenen:'genel',kim:gor.kim,var:true};gozlemci.visible=false}
  const yon=new T.Vector3(),ara=new T.Vector3(),pb=w<460?11.5:16,pay=pb*2*Math.tan(goz.fov*D/2)/h;if(sahis)goz.getWorldDirection(yon);
  for(const [id] of kisiler)kisi[id].ad.visible=kisi[id].g.visible&&w>=460;
  for(const s of levhalar){let q=e,b=boyu;if(sahis){const u=ara.copy(s.position).sub(goz.position).dot(yon),f=1-.28*akisGecis(52,72,u);q=u<2?1e-6:pay*u*f;b=u<2?0:pb*f}s.userData.boy=b*s.userData.olcek;s.scale.set(q*s.userData.olcek*s.userData.oran,q*s.userData.olcek,1)}
  adlariAyir(sahis?goz:kam,w,h,saatli||sahis);
  const yigin=saatli||sahis||gor.hava!=='acik',kamera=sahis?goz:kam;for(const c of [kam,goz]){c.layers.set(0);c.layers.enable(yigin?YIGIN:KAYNAK)}for(const g of gunesler){const c=g.shadow.camera;c.layers.set(0);if(yigin)c.layers.enable(GOLGE)}for(const y of yiginlar)y.ag.visible=yigin;raf.castShadow=!yigin;if(yigin)yiginla();
  sahne.background=sahis?(cevre&&cizici.gok(an,gor.hava,goz)||gok.set(0xc9dbe6).multiplyScalar(saatli?.06+.94*isik.gun:1)):null;havaCiz(sahis);
  /* Gölge yalnız ışığı yanan güneş için, gölge atan bir şey veya güneşin anahtar yönü değişince çizilir. */
  const nesneler=[...Object.values(lok),...Object.values(arac),...kisiler.map(([id])=>kisi[id].g),gozlemci].flatMap(g=>g.visible?[g.position.x,g.position.z,g.rotation.y]:[0]).concat(kopru.rotation.y,kasa.visible,saha.hatlar.map(h=>bina[h.id].visible),saatli,yigin,rafImza).join();
  for(const g of gunesler){const imza=[nesneler,...g.position,g.shadow.camera.top].join();if(g.visible&&g.intensity&&g.userData.imza!==imza){g.userData.imza=imza;g.shadow.needsUpdate=true}}
  ciz3.render(sahne,kamera);cikti2.drawImage(cikti,0,0);
  if(saatli){const isiklar=[...gunesler,...lambalar],simdi=isiklar.map(x=>x.visible);cizici.onDerle([yiginlar.find(y=>y.katman===YIGIN).ag,levhalar[0],damla],kamera,sahne,[[1,0],[2,0],[1,1],[2,1]].map(([n,l])=>()=>isiklar.forEach((x,i)=>{x.visible=i<2?i<n:!!l})));isiklar.forEach((x,i)=>{x.visible=simdi[i]})}
  if(sakli){sakli.visible=true;sakli=null} // Birinci şahısta kişi yalnız kendi çiziminde görünmez.
 }
 yiginKur();
 return {ayarla,goster,gorunum:v=>{Object.assign(gor,v)},
  gorunen:()=>({...bakan,destek:cizici.destek,ariza:cizici.ariza(),konum:bakan.kip==='genel'?null:goz.position.toArray(),yon:bakan.kip==='genel'?null:goz.quaternion.toArray(),isik:gor.isik,hava:gor.hava,ustten:gor.ustten,gunes:isik.el,siddet:gunesler.reduce((a,g)=>a+(g.visible?g.intensity:0),0),lamba:lambalar[0].intensity,yagmur:isik.yagmur,sis:isik.sis,cevre:cevre?cevre.anahtar:null,damla:damla.visible?damla.geometry.drawRange.count/2:0,
   kisi:Object.fromEntries(kisiler.filter(([id])=>kisi[id].g.visible).map(([id])=>[id,[kisi[id].g.position.x,kisi[id].g.position.z,...kisi[id].yon]]))}),
  bilgi:()=>({lok:cizilen,konum:Object.fromEntries([...Object.entries(lok),...Object.entries(arac)].filter(x=>x[1].visible).map(([k,g])=>[k,[g.position.x,g.position.z]])),kopru:Math.round(((kopru.rotation.y/D)%360+360)%360)}),
  kapat(){sahne.traverse(x=>{if(x.isInstancedMesh)x.dispose()});atilacak.forEach(x=>x.dispose());Object.values(malzeme).forEach(m=>m.dispose());yazilar.forEach(t=>t.dispose());gunesler.forEach(g=>g.shadow.dispose())}};
}

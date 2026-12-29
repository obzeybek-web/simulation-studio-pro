/* scripts/motor.py'nin tarayıcı eşi. Rastgele sayı üretmez, çekimleri hazır alır. */
(function(kok){
'use strict';
const BITIS=1,GELIS=2,ATAMA=3,TERK=4,SINIR=5,INF=Infinity;
function coz(b64){const s=atob(b64),u=new Uint8Array(s.length);for(let i=0;i<s.length;i++)u[i]=s.charCodeAt(i);return new Float64Array(u.buffer)}
/* Python 3.12 sum(): kesirli sayılarda Neumaier düzeltmesi */
function topla(d){let s=0,c=0;for(const x of d){const t=s+x;c+=Math.abs(s)>=Math.abs(x)?(s-t)+x:(x-t)+s;s=t}return c&&isFinite(c)?s+c:s}
const kars=(a,b)=>{for(let i=0;i<6;i++)if(a[i]!==b[i])return a[i]-b[i];return 0};
/* motor._yetisir: kapanışa yetişme. Yakınken sayıların ondalık yazımı kesirle toplanır. */
function kesir(x){const [t,u]=String(x).split('e'),[a,b='']=t.split('.');return [BigInt(a+b),(u?+u:0)-b.length]}
function yetisir(t,s,b){const x=t+s;if(b===INF||Math.abs(x-b)>1e-9*Math.max(1,b))return x<=b;
 const l=[t,s,b].map(kesir),e=Math.min(...l.map(q=>q[1])),[p,q,r]=l.map(([m,u])=>m*10n**BigInt(u-e));if(p+q<=r)return true;
 return pyUzun(t)>16&&x<=b*(1+1e-15)}
/* Python repr uzunluğu; tam sayı değerinde 16'yı aşmaz */
function pyUzun(t){if(Number.isInteger(t))return 0;if(t>=1e-4)return String(t).length;const n=String(kesir(t)[0]).length;return n+(n>1?1:0)+(t<1e-99?5:4)}
function hazirla(c){return {liste:c.liste,uretilen:c.uretilen.map(x=>x===null?null:coz(x))}}
function kos(m,acikVeri,cek,secenek,mudahale,izli){
 const karar=m.karar,deger=secenek===null||secenek===undefined?null:karar.secenekler[secenek],alan=deger===null?null:karar.alan;
 const kisa=(alan==='kural'?deger:m.kural)==='kisa',esitKisa=m.esitlik==='kisa',ufuk=m.ufuk===null?INF:m.ufuk,isinma=m.isinma,tasma=m.tasma;
 const K=m.kaynaklar.length,A=m.asamalar.length,kno=Object.create(null),tno=Object.create(null);
 m.kaynaklar.forEach((k,i)=>kno[k.ad]=i);m.turler.forEach((t,i)=>tno[t.ad]=i);
 const adet=m.kaynaklar.map(k=>alan==='adet'&&k.ad===karar.kaynak?deger:k.adet);
 const akay=m.asamalar.map(a=>a.kaynaklar.map(x=>kno[x])),ekk=new Set();
 for(const x of m.isler||[])for(const a of x.kaynaklar||[])ekk.add(kno[a]);
 const akume=akay.map(l=>[...new Set([...l,...ekk])]),acik=acikVeri.map(l=>l.map(([a,b])=>[a,b===null?INF:b]));
 const imlecAcik=new Int32Array(K),kapali=adet.map(()=>[]),ek=adet.map(()=>[]),ust=[...adet];
 for(const x of mudahale||[]){const k=kno[x.kaynak],t1=x.sure===null?INF:x.an+x.sure;
  if(x.tur==='kapat')kapali[k].push([x.an,t1]);else{ek[k].push([ust[k]+1,ust[k]+x.adet,x.an,t1]);ust[k]+=x.adet}}
 /* Boş birim: küçük sıralı dizi yeter */
 const bos=adet.map(n=>Array.from({length:n},(_,i)=>n-i));                     // azalan; pop en küçüğü verir
 const birak=(k,b)=>{const q=bos[k];let i=q.length;q.push(b);while(i>0&&q[i-1]<b){q[i]=q[i-1];i--}q[i]=b};
 /* Olay yığını: an, öncelik, sıra */
 const hT=[],hP=[],hS=[],hF=[],hY=[];let sira=0,simdi=0;
 const once=(i,j)=>hT[i]!==hT[j]?hT[i]<hT[j]:hP[i]!==hP[j]?hP[i]<hP[j]:hS[i]<hS[j];
 const degis=(i,j)=>{for(const h of [hT,hP,hS,hF,hY]){const x=h[i];h[i]=h[j];h[j]=x}};
 function kur(p,an,f,y){let i=hT.length;hT.push(an);hP.push(p);hS.push(sira++);hF.push(f);hY.push(y);
  while(i){const j=(i-1)>>1;if(!once(i,j))break;degis(i,j);i=j}}
 function al(){const f=hF[0],y=hY[0];simdi=hT[0];const n=hT.length-1;degis(0,n);hT.pop();hP.pop();hS.pop();hF.pop();hY.pop();
  let i=0;for(;;){let e=i,l=2*i+1;if(l<n&&once(l,e))e=l;if(l+1<n&&once(l+1,e))e=l+1;if(e===i)break;degis(i,e);i=e}f(y)}
 const kuyruk=m.asamalar.map(()=>[]),enAz=new Array(A).fill(INF), /* sıradaki en kısa sürenin alt sınırı */
  hizmette=new Set(),calisma=new Array(K).fill(0),iz=izli?[]:null;
 let atamaKurulu=false,son=0,sonBitis=null;
 const sayim={gelen:0,biten:0,red:0,terk:0,bekleyen:0,islemde:0};
 const olculer=[...m.olculer,...(m.amac?[m.amac.olcu]:[]),...m.kisitlar.map(k=>k.olcu)],esikler=[...new Set(olculer.filter(o=>o.ad==='asan_pay').map(o=>o.esik))];
 const top=m.turler.map(()=>({gelen:0,biten:0,red:0,terk:0,bekleyen:0,islemde:0,bekleme:0,en_uzun:0,sistem:0,kuyruk:0,asan:esikler.map(()=>0)}));
 const uretilenSay=m.turler.map(()=>0),ortu=(a,b)=>Math.max(0,Math.min(b,ufuk)-Math.max(a,isinma));
 const kapanis=(k,t)=>{for(const [a,b] of kapali[k])if(a<=t&&t<b)return null;const q=acik[k];let i=imlecAcik[k];while(i<q.length&&q[i][1]<=t)i++;imlecAcik[k]=i;
  return i<q.length&&q[i][0]<=t?q[i][1]:null};
 function yer(q,h){let a=0,b=q.length;while(a<b){const o=(a+b)>>1;if(kars(q[o].anahtar,h)<0)a=o+1;else b=o}return a}
 function ayril(j,t,d){j.bekliyor=false;j.bekleme+=t-j.giris;top[j.tur].kuyruk+=ortu(j.giris,t);if(iz){j.iz.bekleme=t-j.giris;j.iz.durum=d}}
 function kapat(j,d,t){sayim[d]++;if(d==='biten')sonBitis=t;if(!j.sayilir)return;const x=top[j.tur];x.gelen++;x[d]++;if(d==='biten')x.sistem+=t-j.gelis;
  if(d!=='red'){x.bekleme+=j.bekleme;if(j.bekleme>x.en_uzun)x.en_uzun=j.bekleme;esikler.forEach((e,i)=>{if(j.bekleme>e)x.asan[i]++})}}
 function cikar(j,i,d){const t=son=simdi;kuyruk[j.asama].splice(i,1);ayril(j,t,d);kapat(j,d,t)}
 function iste(){if(!atamaKurulu){atamaKurulu=true;kur(ATAMA,simdi,ata)}}
 function gir(j,a){const t=son=simdi;while(a<A&&j.sure[a]===null)a++;if(a===A)return kapat(j,'biten',t);
  const s=j.sure[a],q=kuyruk[a],sinir=m.asamalar[a].sinir;j.asama=a;j.giris=t;j.bekliyor=true;
  j.anahtar=[m.turler[j.tur].oncelik,kisa?s:0,t,esitKisa?s:0,j.g,j.s];q.splice(yer(q,j.anahtar),0,j);if(s<enAz[a])enAz[a]=s;
  if(iz){j.iz={g:j.g,no:j.s,is:j.ad,tur:m.turler[j.tur].ad,asama:a+1,kaynak:null,birim:null,gelis:t,baslangic:null,bitis:null,bekleme:null,durum:null};iz.push(j.iz)}
  if(j.sabir)kur(TERK,t+j.sabir[a],terk,[j,a]);if(sinir!==null&&q.length>sinir)kur(SINIR,t,sinirla,a);iste()}
 function gelsin(j){j.gelis=simdi;j.sayilir=simdi>=isinma;sayim.gelen++;gir(j,0)}
 function ata(){atamaKurulu=false;const t=simdi,kap=new Array(K).fill(null),im=new Array(A).fill(0);let var_=0;
  for(let k=0;k<K;k++)if(bos[k].length){kap[k]=kapanis(k,t);if(kap[k]!==null)var_++}
  /* Açık hiçbir kaynağın kapanışına yetişemeyecek işler sıraya bakmadan atlanır; sonuç değişmez. */
  while(var_){let a=-1,j=null;if(!tasma)for(let i=0;i<A;i++){let en=0;for(const k of akume[i])if(kap[k]!==null&&kap[k]>en)en=kap[k];if(en>0&&en<INF){const pay=1e-9*Math.max(1,en),q=kuyruk[i],n=q.length;let c=im[i],az=INF;if(t+enAz[i]-en>pay){im[i]=n;continue}
    const bas=c;while(c<n){const s=q[c].sure[i];if(!(t+s-en>pay))break;if(s<az)az=s;c++}im[i]=c;if(!bas&&c===n)enAz[i]=az}}
   for(let i=0;i<A;i++){const x=kuyruk[i][im[i]];if(x&&akume[i].some(k=>kap[k]!==null)&&(!j||kars(x.anahtar,j.anahtar)<0)){j=x;a=i}}
   if(!j)return;let bulundu=false;for(const k of j.kaynaklar||akay[a])if(kap[k]!==null&&(tasma||yetisir(t,j.sure[a],kap[k]))){kuyruk[a].splice(im[a],1);basla(j,k,t);if(!bos[k].length){kap[k]=null;var_--}bulundu=true;break}
   if(!bulundu)im[a]++}}
 function basla(j,k,t){const birim=bos[k].pop();j.bitis=t+j.sure[j.asama];ayril(j,t,j.bitis<=ufuk?'bitti':'islemde');
  if(iz){j.iz.kaynak=m.kaynaklar[k].ad;j.iz.birim=birim;j.iz.baslangic=t;j.iz.bitis=j.bitis}
  calisma[k]+=ortu(t,j.bitis);hizmette.add(j);kur(BITIS,j.bitis,bitir,[j,k,birim])}
 function bitir([j,k,birim]){if(!ek[k].some(e=>birim>=e[0]&&birim<=e[1]&&simdi>=e[3]))birak(k,birim);hizmette.delete(j);gir(j,j.asama+1);iste()}
 function terk([j,a]){if(j.bekliyor&&j.asama===a)cikar(j,yer(kuyruk[a],j.anahtar),'terk')}
 function sinirla(a){const q=kuyruk[a];let i=q.length;while(q.length>m.asamalar[a].sinir){i--;if(q[i].giris===simdi)cikar(q[i],i,'red')}}
 /* Girdi */
 (m.isler||[]).forEach((x,n)=>{const [s,b]=cek.liste[n];kur(GELIS,x.an,gelsin,{g:0,s:n+1,ad:x.ad,tur:tno[x.tur],sure:s,sabir:b,kaynaklar:x.kaynaklar&&x.kaynaklar.map(a=>kno[a]),bekliyor:false,bekleme:0})});
 m.turler.forEach((t,i)=>{const d=cek.uretilen[i];if(!d||!d.length)return;const dolu=t.sure.map(x=>x!==null),n=dolu.filter(Boolean).length,adim=1+n*(t.sabir?2:1);let p=0;if(d.length%adim||!d.every(isFinite))throw new Error('cekim');
  const g=()=>{uretilenSay[i]++;let q=p+1;const s=dolu.map(x=>x?d[q++]:null),b=t.sabir?dolu.map(x=>x?d[q++]:null):null;p+=adim;
   gelsin({g:i+1,s:uretilenSay[i],ad:null,tur:i,sure:s,sabir:b,kaynaklar:null,bekliyor:false,bekleme:0});if(p<d.length)kur(GELIS,d[p],g)};kur(GELIS,d[0],g)});
 const anlar=new Set();for(const q of acik)for(const [a] of q)anlar.add(a);for(const a of anlar)kur(ATAMA,a,ata);
 ek.forEach((l,k)=>l.forEach(([a,b,t0,t1])=>{kur(BITIS,t0,()=>{for(let i=a;i<=b;i++)birak(k,i)});kur(ATAMA,t0,ata);if(t1<INF)kur(BITIS,t1,()=>{bos[k]=bos[k].filter(i=>i<a||i>b)})}));
 for(const l of kapali)for(const [,b] of l)if(b<INF)kur(ATAMA,b,ata);
 while(hT.length&&hT[0]<ufuk)al();
 if(ufuk!==INF)son=ufuk;
 for(const q of kuyruk)for(const j of q){ayril(j,son,'bekliyor');kapat(j,'bekleyen',son)}
 for(const j of hizmette){let b=j.bitis===son;for(let a=j.asama+1;a<A;a++)if(j.sure[a]!==null)b=false;kapat(j,b?'biten':'islemde',son)}
 const bol=(a,b)=>b?a/b:null;
 function olc(o){
  if(o.ad==='son_bitis')return sonBitis;
  if(o.ad==='doluluk'||o.ad==='kaynak_adedi'){const k=kno[o.kaynak];if(o.ad==='kaynak_adedi')return adet[k];
   const kp=[];for(const [a,b] of [...kapali[k]].sort((x,y)=>x[0]-y[0]||x[1]-y[1])){const s=kp[kp.length-1];if(s&&a<=s[1])s[1]=Math.max(s[1],b);else kp.push([a,b])}
   const ac=[];for(let [a,b] of acik[k]){b=Math.min(b,son);for(const [x,y] of kp){if(y<=a||x>=b)continue;if(x>a)ac.push([a,x]);a=Math.max(a,y)}if(a<b)ac.push([a,b])}
   let p=adet[k]*topla(ac.map(([a,b])=>ortu(a,b)));for(const [a,b,t0,t1] of ek[k])p+=(b-a+1)*topla(ac.map(([x,y])=>ortu(Math.max(x,t0),Math.min(y,t1))));return bol(calisma[k],p)}
  const l=top.filter((_,i)=>o.tur===null||m.turler[i].ad===o.tur),t=a=>topla(l.map(x=>x[a])),kalan=t('gelen')-t('red');
  switch(o.ad){case'biten':return t('biten');case'bekleme_ort':return bol(t('bekleme'),kalan);case'bekleme_en_uzun':return kalan?Math.max(...l.map(x=>x.en_uzun)):null;
   case'asan_pay':return bol(topla(l.map(x=>x.asan[esikler.indexOf(o.esik)])),kalan);case'sistem_ort':return bol(t('sistem'),t('biten'));case'kuyruk_ort':return bol(t('kuyruk'),son-isinma)}
  return bol(t(o.ad==='red_pay'?'red':'terk'),t('gelen'))}
 if(iz){const taban=[0,(m.isler||[]).length];for(const n of uretilenSay)taban.push(taban[taban.length-1]+n);for(const s of iz){s.no+=taban[s.g];delete s.g}iz.sort((a,b)=>a.no-b.no||a.asama-b.asama)}
 return {olculer:olculer.map(olc),iz,son,sayim};
}
kok.SSPMotor={kos,hazirla};
})(typeof window==='undefined'?globalThis:window);

'use strict';
const Net=(()=>{
  const duration=90, check=(ok,reason)=>{if(!ok)throw new Error(reason)};
  const paths={A:{time:2,finish:2},B:{time:4,finish:1}};
  function random(s,n){s.seed=(Math.imul(1664525,s.seed)+1013904223)>>>0;return Math.floor(n*s.seed/4294967296)}
  function start(seed=143){
    check(Number.isSafeInteger(seed)&&seed>=0&&seed<4294967296,'Tohum geçersiz');
    return {seed,t:0,inflow:2,policy:'uyarla',outages:{A:28,B:0},units:{A:2,B:1}, lanes:{A:[],B:[]},hold:[],future:0,entries:0,done:0,waits:[],online:0,capacity:0,events:[]}
  }
  function available(s,k){return s.outages[k]<=s.t}
  function note(s,v){s.events.push([s.t,v])}
  function change(s,e){
    check(e&&Object.keys(e).sort().join()==='at,kind,lane,value'&&e.at===s.t&&Number.isInteger(e.at)&&e.at>=0&&e.at<duration,'Değişiklik zamanı hatalı');
    const {lane:k,value:v,kind:a}=e;
    check(['A','B','AB'].includes(k),'İzinli bağlantı bulunamadı');
    if(a==='ariza'){
      check(Number.isInteger(v)&&v>=1&&v<=30,'Süre 1–30 dakika olmalı');
      for(const l of k)s.outages[l]=Math.max(s.outages[l],s.t+v);
      note(s,k+' duruşu · '+v+' dk')
    }else if(a==='kaynak'){
      check(k!=='AB'&&[-1,1].includes(v)&&s.units[k]+v>=1&&s.units[k]+v<=4,'Her hatta 1–4 kaynak gerekir');
      check(s.units[k]+v>=s.lanes[k].filter(x=>x.phase==='service').length,'Meşgul kaynak çıkarılamaz. Sonraki dakikayı deneyin.');
      s.units[k]+=v;note(s,k+' · kaynak sayısı '+s.units[k])
    }else if(a==='gelis'){
      check(k==='AB'&&Number.isInteger(v)&&v>=1&&v<=6,'Geliş aralığı 1–6 dk');
      s.inflow=v;s.future=s.t+v;note(s,'Sonraki geliş '+v+' dk sonra')
    }else {
      check(k==='AB'&&a==='politika'&&['uyarla','sabit'].includes(v),'Geçersiz karar kuralı');
      s.policy=v;note(s,'Rota · '+(v==='uyarla'?'uyarlamalı':'yalnız A'))
    }
  }
  function step(s){
    check(s.t<duration,'Deney sonu');
    const t=s.t;
    for(const k of ['A','B']){
      s.capacity+=s.units[k]; if(available(s,k))s.online+=s.units[k];
      if(s.outages[k]===t&&t>0)note(s,k+' yeniden açık')
    }
    if(t===s.future){
      const item={id:++s.entries,born:t,work:4+random(s,5)};
      s.hold.push(item);s.future=t+s.inflow;
      note(s,'İş '+item.id+' · giriş')
    }
    const score=k=>paths[k].time+paths[k].finish+s.lanes[k].reduce((a,j)=>a+(j.phase==='depart'?0:j.work),0)/s.units[k];
    while(s.hold.length){
      const choices=(s.policy==='sabit'?['A']:['A','B']).filter(k=>available(s,k)).sort((a,b)=>score(a)-score(b));
      if(!choices.length)break;
      const k=choices[0],j=s.hold.shift();
      s.lanes[k].push({...j,arrives:t+paths[k].time,phase:'travel'});
      note(s,'İş '+j.id+' → '+k);
    }
    for(const k of ['A','B']){
      const line=s.lanes[k], ok=available(s,k);
      let free=s.units[k]-line.filter(j=>j.phase==='service').length;
      for(const j of line){
        if(j.phase==='travel'&&j.arrives<=t)j.phase='queue';
        if(j.phase==='queue'&&ok&&free>0){
          j.phase='service';j.begin=t;free--;
          s.waits.push(t-j.born-paths[k].time);note(s,k+' · iş '+j.id+' başladı')
        }
        if(j.phase==='service'&&ok&&--j.work===0){
          j.phase='depart';j.end=t+1+paths[k].finish
        }
        if(j.phase==='depart'&&j.end===t+1){
          s.done++;note(s,k+' · iş '+j.id+' çıkışı '+(t+1)+'. dk')
        }
      }
      s.lanes[k]=line.filter(j=>j.end!==t+1)
    }
    s.t++;
    check(s.entries===s.hold.length+s.lanes.A.length+s.lanes.B.length+s.done,'İş dengesi ihlali')
  }
  function simulate(actions=[],seed=143,prefix=null,split=0){
    check(Array.isArray(actions)&&actions.length<=80,'Bir dalda en çok 80 müdahale');
    let s=prefix?structuredClone(prefix[split].before):start(seed);
    const states=prefix?prefix.slice(0,split):[];
    let i=0;
    while(i<actions.length&&actions[i].at<split)i++;
    for(let t=split;t<=duration;t++){
      let before=structuredClone(s);
      while(i<actions.length&&actions[i].at===t)change(s,actions[i++]);
      states.push({before,now:structuredClone(s)});
      if(t<duration)step(s)
    }
    check(i===actions.length,'Sırasız veya hatalı olay');
    return states
  }
  function branch(parent,e){
    const edits=[...parent.actions.filter(x=>x.at<=e.at),e];
    return {actions:edits, states:simulate(edits,143,parent.states,e.at)}
  }
  function metrics(s){
    const waiting=s.hold.length+['A','B'].reduce((n,k)=>n+s.lanes[k].filter(j=>j.phase==='queue').length,0);
    return {waiting,done:s.done,entries:s.entries,work:s.entries-s.done,mean:s.waits.length?s.waits.reduce((a,b)=>a+b,0)/s.waits.length:null,online:s.capacity?100*s.online/s.capacity:null}
  }
  return {simulate,branch,metrics,duration,available}
})();
if(typeof module!=='undefined')module.exports=Net;

if(typeof document!=='undefined')(()=>{
const $=s=>document.getElementById(s),num=x=>x==null?'—':x.toLocaleString('tr-TR',{maximumFractionDigits:1});
const label=['Gelen iş','Çıkış','Bekleyen','Bekleme · dk','Hazır kapasite · %'],keys=['entries','done','waiting','mean','online'];
const base=()=>({actions:[],states:Net.simulate(),parent:null,label:'Başlangıç'});
let nodes=[base()],index=0,again=[],cur=24,clock=null,display=null,order=[0,1,2,3,4],hidden=[],drag=null;
function tell(v,err=false){$('message').textContent=v;$('message').className=err?'error':''}
function stop(){clearInterval(clock);clock=null;$('play').textContent='▶ Oynat'}
function move(t){cur=Math.max(0,Math.min(90,Math.round(t)));render()}
function select(id){stop();index=id;again=[];render();tell(nodes[index].label+' açıldı. Diğer dallar korunuyor.')}
function action(kind,lane,value){
  try{
    if(nodes.length>=32)throw Error('32 dal sınırı. Dalı kaydedip yeni bir oturumda açın.');
    const parent=nodes[index],event={at:cur,kind,lane,value};
    const b=Net.branch(parent,event);
    nodes.push({...b,label:'Dal '+nodes.length,parent:index});
    select(nodes.length-1);
    tell(nodes[index].label+' · '+cur+'. dakika · '+nodes[index].states[cur].now.events.at(-1)[1]+' · Gelecek yeniden hesaplandı.')
  }catch(e){tell(e.message,true)}
}
function turn(val){
 const node=nodes[index];const state=node.states[cur].now;
 if(val==='undo'&&node.parent!==null){stop();again.push(index);index=node.parent;render();tell(nodes[index].label+' geri yüklendi.')}
 if(val==='redo'&&again.length){stop();index=again.pop();render();tell(nodes[index].label+' yeniden açıldı.')}
}
function scenarioMap(s){
 const met=Net.metrics(s);
 function depot(x,y,id,a,b,c,color,fill){
   return '<g transform="translate('+x+','+y+')" '+(id?'data-place="'+id+'"':'')+'><rect x="0" y="4" width="188" height="110" rx="12" fill="#dce6ec"/><rect class="face" width="188" height="110" rx="12" fill="'+fill+'" stroke="'+color+'" stroke-width="1.4"/><text x="16" y="29" fill="'+color+'" font-size="17">'+a+'</text><text x="16" y="62" font-size="24" fill="#142e46">'+b+'</text><text x="16" y="92" font-size="15" fill="'+color+'">'+c+'</text></g>'
 }
 let lanes='',blocks='';
 for(const k of ['A','B']){
   const y=k==='A'?91:261,up=Net.available(s,k),c=!up?'#a33d14':k==='A'?'#174aa2':'#06705a',line=s.lanes[k];
   const count=phase=>line.filter(j=>j.phase===phase).length;
   for(const [start,end,sy,ey,p] of [[216,382,176,y,'travel'],[570,736,y,176,'depart']]){
     const path='M '+start+' '+sy+' C '+(start+86)+' '+sy+' '+(end-86)+' '+ey+' '+end+' '+ey;
     lanes+='<path d="'+path+'" fill="none" stroke="#d7e3ea" stroke-width="17"/><path d="'+path+'" fill="none" stroke="'+c+'" stroke-width="2.5" stroke-dasharray="'+(up?'0':'7 6')+'"/>';
     const list=line.filter(j=>j.phase===p);
     list.forEach((j,i)=>{
       const u=(i+1)/(list.length+1),x=start+(end-start)*u,h=sy+(ey-sy)*u*u*(3-2*u);
       lanes+='<rect x="'+(x-8)+'" y="'+(h-8)+'" width="16" height="16" rx="4" fill="'+c+'" stroke="white" stroke-width="2"><title>İş '+j.id+'</title></rect>'
     });
     lanes+='<path d="M '+(end-17)+' '+(ey-7)+' l 12 7 -12 7 Z" fill="'+c+'"/>';
   }
   blocks+=depot(382,y-55,k,k==='A'?'A · Kuzey':'B · Güney',count('queue')+' sırada',up?count('service')+' / '+s.units[k]+' işlemde':'Duruş · '+s.outages[k]+'. dk’ya dek',c,!up?'#fff2e6':k==='A'?'#eef4ff':'#e1f6ee');
   blocks+='<text x="284" y="'+(y===91?61:299)+'" font-size="15" text-anchor="middle" fill="'+c+'">'+count('travel')+' yolda</text><text x="667" y="'+(y===91?61:299)+'" font-size="15" text-anchor="middle" fill="'+c+'">'+count('depart')+' dönüşte</text>';
 }
 return '<svg role="img" aria-label="'+s.entries+' giriş, '+met.waiting+' bekleyen, '+s.done+' tamamlanan" viewBox="0 0 952 352"><defs><pattern id="pattern" width="22" height="22" patternUnits="userSpaceOnUse"><circle cx="7" cy="7" r="1" fill="#ccdae3"/></pattern></defs><rect width="952" height="352" fill="url(#pattern)"/>'+lanes+depot(28,121,null,'Giriş · '+s.inflow+' dk',s.entries+' iş',s.hold.length+' rota bekliyor','#3b5770','white')+depot(736,121,null,'Çıkış',s.done+' iş',met.work+' sistemde','#3b5770','white')+blocks+'</svg>';
}
function graph(){
 const values=i=>nodes[i].states.map(q=>Net.metrics(q.now).waiting),a=values(0),b=values(index);
 const max=Math.max(1,...a,...b),y=v=>105-v/max*89;
 const poly=d=>d.map((v,i)=>(i*10)+','+y(v)).join(' ');
 return '<svg role="img" aria-label="Bekleyen iş sayısı, tepe '+max+' iş" viewBox="0 0 900 138">'+
 '<path d="M0 16H900 M0 60H900 M0 105H900" stroke="#cfdae3"/><polygon points="0,105 '+poly(b)+' 900,105" fill="#c9e9e3" opacity=".8"/><polyline fill="none" stroke="#00785b" stroke-width="3" points="'+poly(b)+'"/><polyline fill="none" stroke="#3b526c" stroke-dasharray="5 4" stroke-width="2.2" points="'+poly(a)+'"/>'+
 '<path d="M'+cur*10+' 7V109" stroke="#164da4" stroke-width="2"/><circle cx="'+cur*10+'" cy="'+y(b[cur])+'" r="6" fill="#164da4"/><g fill="#394f64" font-size="16"><text x="2" y="14">'+max+'</text>'+[0,15,30,45,60,75,90].map(i=>'<text x="'+(i*10)+'" y="128" text-anchor="'+(i===90?'end':i?'middle':'start')+'">'+i+'</text>').join('')+'</g></svg>'
}
function logs(){
 const normalize=s=>s.toLocaleLowerCase('tr-TR').normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/ı/g,'i');
 const words=normalize($('search').value).trim().split(/\s+/);
 const events=nodes[index].states[cur].now.events.slice().reverse().filter(([minute,message])=>{
   const text=normalize(message);
   return words.every(word=>/^\d+$/.test(word)?String(minute)===word||text.split(/\D+/).includes(word):text.includes(word))
 });
 $('log').innerHTML=events.map(([t,n])=>'<button data-time="'+Math.min(cur,t+1)+'"><b>'+t+'. dk</b>'+n+'</button>').join('')||'<p class="pad">Bu ana kadar eşleşen olay yok.</p>'
}
function panel(){
 $('config').innerHTML=order.map((k,i)=>'<div class="row"><label><input type="checkbox" data-visible="'+k+'" '+(hidden.includes(k)?'':'checked')+'> '+label[k]+'</label><button aria-label="'+label[k]+' önce" data-back="'+i+'" '+(i?'':'disabled')+'>↑</button></div>').join('')
}
function render(){
 const b=nodes[index],s=b.states[cur].now,m=Net.metrics(s),start=Net.metrics(nodes[0].states[cur].now);
 $('timeline').value=cur;$('clock').textContent=cur+' / 90 dk';
 $('undo').disabled=b.parent===null;$('redo').disabled=!again.length;
 $('policy').textContent=s.policy==='sabit'?'Uyarlamalı rotaya geç':'Yalnız A hattını kullan';
 $('active').textContent=b.label+' · '+(s.policy==='sabit'?'Sabit rota':'Uyarlamalı rota');
 $('archive').innerHTML=nodes.map((n,i)=>'<button data-node="'+i+'" aria-pressed="'+(i===index)+'">'+n.label+(n.actions.length?' · '+n.actions.at(-1).at+' dk':'')+'</button>').join('');
 $('strip').innerHTML=order.filter(k=>!hidden.includes(k)).map(k=>{
   let key=keys[k],d=m[key]==null||start[key]==null?null:m[key]-start[key];
   return '<div draggable="true" data-k="'+k+'"><small>'+label[k]+'</small><strong>'+num(m[key])+'</strong><em>'+(d==null?'—':d===0?'Aynı':(d>0?'+':'')+num(d)+(k===4?' puan':''))+'</em></div>'
 }).join('');
 $('map').innerHTML=scenarioMap(s);$('trend').innerHTML=graph();
 $('compare').innerHTML=[...new Set([0,index])].map(i=>{
   let m=Net.metrics(nodes[i].states[90].now);
   return '<tr><td>'+nodes[i].label+'</td><td>'+m.done+'</td><td>'+m.waiting+'</td><td>'+num(m.mean)+' dk</td><td>%'+num(m.online)+'</td></tr>'
 }).join('');
 logs();
 if(display&&!display.closed){
   try{display.document.body.innerHTML='<h2 style="font:24px Segoe UI">'+b.label+' · '+cur+'. dk</h2>'+$('map').innerHTML+$('trend').innerHTML}catch{display=null}
 }
}

$('play').onclick=()=>{if(clock){stop();return}if(cur===90)move(0);$('play').textContent='Ⅱ Duraklat';clock=setInterval(()=>{move(cur+1);if(cur===90)stop()},Number($('speed').value))};
$('speed').onchange=()=>{if(clock){stop();$('play').click()}};
$('timeline').oninput=e=>{stop();move(+e.target.value)};
$('prev').onclick=()=>{stop();move(cur-1)};$('next').onclick=()=>{stop();move(cur+1)};
$('trend').onclick=e=>{const box=$('trend').getBoundingClientRect();stop();move(90*(e.clientX-box.left)/box.width)};
$('undo').onclick=()=>turn('undo');$('redo').onclick=()=>turn('redo');
$('add').onclick=()=>action('kaynak',$('lane').value,1);
$('remove').onclick=()=>action('kaynak',$('lane').value,-1);
$('fail').onclick=()=>action('ariza',$('lane').value,+$('break').value);
$('change').onclick=()=>action('gelis','AB',+$('period').value);
$('policy').onclick=()=>action('politika','AB',nodes[index].states[cur].now.policy==='sabit'?'uyarla':'sabit');
$('archive').onclick=e=>{if(e.target.dataset.node)select(+e.target.dataset.node)};
$('log').onclick=e=>{const b=e.target.closest('button');if(b){stop();move(+b.dataset.time)}};
$('search').oninput=logs;
$('add').ondragstart=e=>{stop();drag='source';e.dataTransfer.setData('text/plain','kaynak')};
$('map').ondragover=e=>{if(drag==='source')e.preventDefault()};
$('map').ondrop=e=>{e.preventDefault();const lane=e.target.closest('[data-place]');if(drag==='source'&&lane)action('kaynak',lane.dataset.place,1);drag=null};
$('strip').ondragstart=e=>{stop();drag=+e.target.closest('[data-k]').dataset.k;e.dataTransfer.setData('text/plain','panel')};
$('strip').ondragover=e=>{if(typeof drag==='number')e.preventDefault()};
function reorder(from,to){if(from>=0&&to>=0){order.splice(to,0,...order.splice(from,1));panel();render()}}
$('strip').ondrop=e=>{e.preventDefault();const item=e.target.closest('[data-k]');if(typeof drag==='number'&&item)reorder(order.indexOf(drag),order.indexOf(+item.dataset.k));drag=null};
document.ondragend=()=>drag=null;
$('config').onclick=e=>{
  if(e.target.dataset.back){const i=+e.target.dataset.back;reorder(i,i-1);$('config').querySelectorAll('input')[i-1].focus()}
  if(e.target.dataset.visible){
    const k=+e.target.dataset.visible;
    if(!e.target.checked&&hidden.length===4){e.target.checked=true;tell('En az bir gösterge seçin.',true);return}
    hidden=e.target.checked?hidden.filter(x=>x!==k):[...hidden,k];render()
  }
};
$('save').onclick=()=>{
 const data={schema:'dagitim-1',model:'0.5.1',seed:143,instant:cur,actions:nodes[index].actions,order,hidden};
 const link=document.createElement('a');link.href=URL.createObjectURL(new Blob([JSON.stringify(data)],{type:'application/json'}));link.download='ag-143-dal-'+index+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),5000);tell('Seçili dal ve görünüm yerel dosyaya kaydedildi. Paylaşmadan önce yetkiyi doğrulayın.')
};
$('load').onclick=()=>$('upload').click();
$('upload').onchange=async e=>{
 stop();let f=e.target.files[0];if(!f)return;
 try{
   if(f.size>16000||nodes.length>=32)throw Error();
   const bytes=await f.text(),p=JSON.parse(bytes);
   const list=x=>Array.isArray(x)&&new Set(x).size===x.length&&x.every(k=>Number.isInteger(k)&&k>=0&&k<=4);
   if(JSON.stringify(p)!==bytes||Object.keys(p).sort().join()!=='actions,hidden,instant,model,order,schema,seed'||p.schema!=='dagitim-1'||!['0.5.0','0.5.1'].includes(p.model)||p.seed!==143||!Number.isInteger(p.instant)||p.instant<0||p.instant>90||!list(p.hidden)||p.hidden.length>=5||!list(p.order)||p.order.length!==5)throw Error();
   const states=Net.simulate(p.actions);
   nodes.push({actions:p.actions,states,parent:index,label:'Kayıt '+nodes.length});
   order=p.order;hidden=p.hidden;cur=p.instant;panel();select(nodes.length-1);
   tell('İşlemler sabit tohumla yeniden hesaplandı. Kaynağın güvenilirliğini doğrulayın.')
 }catch{tell('Dosya biçimi, sürüm, sınır veya müdahale geçersiz. Açık dal korundu.',true)}finally{e.target.value=''}
};
$('second').onclick=()=>{display=window.open('about:blank','_blank','popup,width=960,height=630');if(!display){tell('Yeni pencere izni yok. Aynı ekranda devam edebilirsiniz.',true);return}display.document.title='Akış izleyicisi';render()};
function interpret(raw){
 const t=raw.trim().toLocaleLowerCase('tr-TR').replace(/[.!?]$/,'').replace(/\s+/g,' ');
 const m=t.match(/^([ab]) (kaynak ekle|kaynak çıkar|arıza (5|10|20))$/);
 if(m){action(m[3]?'ariza':'kaynak',m[1].toUpperCase(),m[3]?+m[3]:m[2].endsWith('ekle')?1:-1);return}
 const c={'geri al':'undo','yinele':'redo','oynat':'play','duraklat':'play'};
 if(!Object.hasOwn(c,t)){tell('Komut uygulanmadı. Belirsiz, olumsuz ve birden fazla komut kabul edilmez.',true);return}
 if((t==='oynat'&&clock)||(t==='duraklat'&&!clock))return;$(c[t]).click()
}
$('apply').onclick=()=>interpret($('cmd').value);
let rec=null, voiceEpoch=0, suggested=null;
function silence(){
 voiceEpoch++;
 const previous=rec;rec=null;
 if(previous)previous.abort();
 if(suggested!==null&&$('cmd').value===suggested)$('cmd').value='';
 suggested=null;
 window.speechSynthesis?.cancel();
}
$('cmd').oninput=()=>{suggested=null;if(rec)silence()};
$('consent').onchange=()=>{if(!$('consent').checked)silence()};
window.addEventListener('pagehide',silence);
$('listen').onclick=async()=>{
 silence();
 const epoch=voiceEpoch;
 try{
   const R=window.SpeechRecognition||window.webkitSpeechRecognition;
   if(!$('consent').checked||!R||!('processLocally' in R.prototype)||!R.available)throw Error();
   const state=await R.available({langs:['tr-TR'],processLocally:true});
   if(epoch!==voiceEpoch||!$('consent').checked)return;
   if(state!=='available')throw Error();
   const v=new R();v.processLocally=true;v.lang='tr-TR';v.maxAlternatives=1;
   if(v.processLocally!==true)throw Error();
   rec=v;
   v.onresult=ev=>{
     if(epoch!==voiceEpoch||rec!==v||!$('consent').checked)return;
     const hit=ev.results?.[0]?.[0];
     if(!hit||!Number.isFinite(hit.confidence)||hit.confidence<.9||hit.confidence>1||
        typeof hit.transcript!=='string'||hit.transcript.length>160){
       tell('Ses yeterince açık değil. Komutu yazın.',true);return
     }
     suggested=hit.transcript;$('cmd').value=suggested;
     tell('Metni kontrol edip Komutu uygula düğmesine basın.')
   };
   v.onerror=()=>{if(epoch===voiceEpoch&&rec===v)tell('Kayıt alınamadı. Metin kutusunu kullanın.',true)};
   v.onend=()=>{if(rec===v)rec=null};
   v.start()
 }catch{if(epoch===voiceEpoch)tell('İzin veya çevrimdışı Türkçe tanıma yok. Metinle devam edin.',true)}
};
$('read').onclick=()=>{
 const voice=window.speechSynthesis?.getVoices().find(v=>v.localService&&v.lang.toLowerCase().startsWith('tr'));
 if(!$('consent').checked||!voice){tell('Ses izni veya yerel Türkçe ses yok. Özet ekranda.',true);return}
 let u=new SpeechSynthesisUtterance($('active').textContent+' '+cur+'. dakika. '+$('strip').innerText);u.voice=voice;u.lang='tr-TR';window.speechSynthesis.speak(u)
};
let mounted=false;
function view(plot){
 stop();$('sim').hidden=plot;$('plots').hidden=!plot;
 $('liveTab').setAttribute('aria-pressed',String(!plot));$('chartTab').setAttribute('aria-pressed',String(plot));
 if(plot&&!mounted){window.mountStudioPlots($('plots'),plotData);mounted=true}
}
$('liveTab').onclick=()=>view(false);$('chartTab').onclick=()=>view(true);
panel();render()
})();

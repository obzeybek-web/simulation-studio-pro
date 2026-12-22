(function(){
"use strict";
window.mountStudioPlots=function(root,data){
  root.replaceChildren();
  function tag(p,k,v,c){
    const e=document.createElement(k);
    if(c)e.className="viz-"+c;
    if(v!=null)e.textContent=v;
    p.append(e);
    return e;
  }
  tag(root,"style",`
  .viz-shell{font:15px/1.5 'Segoe UI',sans-serif;color:#132e47;background:white;min-width:0;max-width:100%}
  .viz-shell :is(button,select){font:inherit;color:#174aa2;border:1px solid #b3c6dc;border-radius:7px;padding:6px 11px;background:white;max-width:100%;cursor:pointer}
  .viz-shell label{display:block;font-weight:600}
  .viz-shell select{margin:6px 0 0;display:block;width:min(100%,420px)}
  .viz-shell p{margin:12px 0}
  .viz-box{max-width:100%;overflow:auto}
  .viz-box svg{display:block;min-width:570px;width:100%;max-width:900px;margin:auto;background:#f7fafc;border-radius:10px;font:14px 'Segoe UI',sans-serif}
  .viz-box table{font:14px 'Segoe UI',sans-serif;font-variant-numeric:tabular-nums;border-collapse:collapse;width:100%;white-space:nowrap;text-align:right}
  .viz-box :is(td,th){padding:7px 10px;border-bottom:1px solid #dbe6ee;text-align:right}
  .viz-box th{color:white;background:#132e47}
  .viz-box tr.viz-on td{background:#ddf5ec;color:#084538}
  .viz-box [data-i]{cursor:pointer}
  .viz-box svg .viz-on{stroke:#132e47;stroke-width:3}
  .viz-box text{pointer-events:none;fill:#132e47;stroke:none}
  .viz-read{background:#eef5ff;padding:10px 14px;margin:12px 0;border-left:4px solid #174aa2}
  .viz-angle{width:200px;vertical-align:middle}
  `);
  const shell=tag(root,"div",null,"shell"), pick=tag(tag(shell,"label","Görünüm"),"select",null,"pick");
  const body=tag(shell,"div"), ids=[0,1,2,3,6,8,9,10,11,12,13,14,16,17,18,19,20];
  for(const k of ids){
    const id=k?"149."+k:"129";
    tag(pick,"option",data?.[id]?.title||id).value=id;
  }
  let select=()=>{}, angle=35;
  function show(id,confirmed=false){
    pick.value=id;
    body.replaceChildren();
    select=()=>{};
    const s=data?.[id], k=ids[pick.selectedIndex];
    try{
      const a=[id,s.title,s.cols,s.rows,s.note];
      if(k==null||!s.rows.length||JSON.stringify(a)!==JSON.stringify(JSON.parse(s.source)))throw Error();
    }catch{
      tag(body,"p","Kaynakla uyuşmayan veri. Grafik çizilmedi.").role="alert";
      return;
    }
    const R=s.rows, n=R.length;
    tag(body,"p",s.note);
    const origin="Sentetik · "+(k?"plots.py":"five.json → horizon.plan")+" / "+id;
    tag(body,"small",origin+" · Tek örnek. Belirsizlik ayrıca belirtilmedikçe hesaplanmadı.");
    if(k===20&&!confirmed){
      tag(body,"p",s.cols.join(" / ")+" — "+R.map(r=>r.join(" / ")).join(" • "));
      tag(body,"button","Kaynağı ve hedef karşılaştırmasını doğruladım", "confirm").onclick=()=>show(id,true);
      return;
    }
    let slider,display;
    if(k===19){
      const lab=tag(body,"label","Bakış açısı ");
      slider=tag(lab,"input",null,"angle");
      slider.type="range"; slider.max=360; slider.value=angle;
      display=tag(lab,"span");
    }
    const canvas=tag(body,"div",null,"box"), read=tag(body,"div",null,"read");
    read.role="status";
    const table=tag(tag(body,"div",null,"box"),"table");
    const head=tag(tag(table,"thead"),"tr"), list=tag(table,"tbody"), fmt=v=>v.toLocaleString("tr-TR",{maximumFractionDigits:5});
    ["Kayıt",...s.cols].forEach(c=>tag(head,"th",c));
    R.forEach((r,i)=>{
      const tr=tag(list,"tr");
      tr.dataset.i=i;tr.onclick=()=>select(i);
      tag(tag(tr,"td"),"button","#"+(i+1));
      r.forEach(v=>tag(tr,"td",fmt(v)));
    });
    let chosen=0;
    select=i=>{
      if(!Number.isInteger(i)||!R[i])return;
      chosen=i;
      body.querySelectorAll("[data-i]").forEach(e=>e.classList.toggle("viz-on",+e.dataset.i===i));
      read.textContent="#"+(i+1)+"  ·  "+R[i].map((v,j)=>s.cols[j]+" "+fmt(v)).join("   /   ")+"  ";
      tag(read,"button","Kaynak satırına git").onclick=()=>list.children[i].querySelector("button").focus();
    };
    const blue="#174aa2",green="#08755d",red="#ad4016",grid="#c7d7e4";
    function draw(){
      canvas.replaceChildren();
      function el(p,key,attrs,i){
        const e=document.createElementNS("http://www.w3.org/2000/svg",key);
        for(const a in attrs)e.setAttribute(a,attrs[a]);
        p.append(e);
        if(i!=null){
          e.dataset.i=i;e.onclick=()=>select(i);
          el(e,"title",{}).textContent=R[i].join(" / ");
        }
        return e;
      }
      const svg=el(canvas,"svg",{viewBox:"0 0 720 326","aria-label":s.title,role:"img"});
      const txt=(x,y,v,anchor="middle")=>el(svg,"text",{x,y,"text-anchor":anchor}).textContent=v;
      const box=(x,y,width,height,fill,i)=>el(svg,"rect",{x,y,width,height,fill},i);
      const line=(x1,y1,x2,y2,stroke=grid,w=1,i)=>el(svg,"line",{x1,x2,y1,y2,stroke,"stroke-width":w},i);
      const dot=(x,y,i,fill=blue,r=6)=>el(svg,"circle",{cx:x,cy:y,r,fill,stroke:blue,"stroke-width":1},i);
      const path=(points,fill="none",stroke=blue)=>el(svg,"polyline",{points:points.join(" "),fill,stroke,"stroke-width":2});
      const axis=(x0,x1,y0,y1,xlabel,ylabel)=>{
        const X=v=>74+580*(v-x0)/(x1-x0),Y=v=>266-220*(v-y0)/(y1-y0);
        for(let i=0;i<=4;i++){
          let x=x0+(x1-x0)*i/4,y=y0+(y1-y0)*i/4;
          line(74,Y(y),654,Y(y));line(X(x),46,X(x),266);
          txt(65,Y(y)+5,fmt(y),"end");txt(X(x),287,fmt(x));
        }
        txt(74,27,ylabel,"start");txt(360,311,xlabel);
        return [X,Y];
      };
      const polar=(r,a)=>[360+r*Math.sin(a),160-r*Math.cos(a)];
      const tau=2*Math.PI;
      if(k===0){
        const max=Math.ceil(Math.max(...R.map(r=>r[1]))/10000)*10000;
        for(let j=0;j<=5;j++){
          line(120+j*94,38,120+j*94,310);
          txt(120+j*94,26,fmt(j*max/5));
        }
        txt(650,26,"TL");
        R.forEach(([name,v,,,,ok],i)=>{
          let y=42+i*39;
          txt(105,y+16,name,"end");
          box(120,y,470*v/max,22,ok==="Uygun"?green:red,i);
          txt(687,y+16,fmt(v),"end");
        });
      }else if(k===1){
        box(349,60,22,200,"#132e47");
        txt(360,40,"Havuz · 100 iş");
        let h=0;
        R.forEach(([a,b,v],i)=>{
          if(i===2)h=0;
          const l=i<2, x=l?120:600, z=l?349:371,y=60+2*h+v,t=y+(i%2?16:-16);
          el(svg,"path",{d:`M${x} ${t} C${(x+z)/2} ${t} ${(x+z)/2} ${y} ${z} ${y}`,
            fill:"none",stroke:i%2?green:blue,"stroke-width":v*2,style:"stroke-width:"+v*2+"px"},i);
          txt(l?75:645,t+5,(l?a:b)+" · "+v);
          h+=v;
        });
      }else if(k===2||k===3){
        function sector(h,v,l,r,c,i){
          const a=tau*h/100,b=a+tau*v/100,d=+(v>50);
          el(svg,"path",{d:`M${polar(r,a)} A${r} ${r} 0 ${d} 1 ${polar(r,b)} L${polar(l,b)} A${l} ${l} 0 ${d} 0 ${polar(l,a)}Z`,fill:c,stroke:"white"},i);
        }
        let h=0;
        for(const group of ["A","B"]){
          const total=R.filter(r=>r[0]===group).reduce((a,r)=>a+r[2],0);
          if(k===2){
            sector(h,total,24,85,group==="A"?"#96bbee":"#8ad1bb");
            const [x,y]=polar(55,tau*(h+total/2)/100);txt(x,y,group+" "+total);
          }else txt(60+(h+total/2)*6,38,group+" · "+total+" iş");
          let y=60;
          R.forEach(([g,name,v],i)=>{
            if(g!==group)return;
            const c=["#c0dafd","#def0ff","#b2e7d6","#d3f3ea"][i];
            if(k===2){
              sector(h,v,85,147,c,i);
              const [a,b]=polar(114,tau*(h+v/2)/100);
              txt(a,b,name+" · "+v);h+=v;
            }else{
              box(60+h*6,y,total*6,230*v/total,c,i);
              txt(60+(h+total/2)*6,y+115*v/total,name+" · "+v);
              y+=230*v/total;
            }
          });
          if(k===3)h+=total;
        }
        if(k===2)txt(120,35,"100 iş");
      }else if(k===6){
        let z=0;line(50,270,670,270);txt(50,30,"Adet");
        R.forEach(([name,d],i)=>{
          const end=i===n-1, x=65+124*i,u=end?0:z;
          z=u+d;
          box(x,270-2.6*Math.max(u,z),90,2.6*Math.abs(d),end||!i?blue:d<0?red:green,i);
          if(!end)line(x+90,270-z*2.6,x+124,270-z*2.6,blue);
          txt(x+45,260-2.6*Math.max(u,z),d);txt(x+45,295,name);
        });
      }else if(k===8||k===9){
        const [X,Y]=axis(0,28,0,1,"Ömür (sa)",k===8?"Birikimli olasılık":"Sağkalım");
        if(k===8)path(R.map(r=>[X(r[0]),Y(r[2])]));
        else{
          let z=1;
          const pts=[[X(0),Y(z)]];
          for(const r of R){pts.push([X(r[0]),Y(z)],[X(r[0]),Y(r[4])]);z=r[4]}
          path(pts);
        }
        R.forEach((r,i)=>dot(X(r[0]),Y(k===8?r[1]:r[4]),i,r[3]?red:green));
      }else if(k===10){
        for(let a=25;a<=100;a+=25)
          path(Array.from({length:n+1},(_,i)=>polar(a*1.13,i*tau/n)),"none",grid);
        R.forEach(([name,v],i)=>{
          const a=tau*i/n;line(360,160,...polar(113,a));txt(...polar(140,a),name+" "+v);
        });
        const pts=R.map((r,i)=>polar(1.13*r[1],tau*i/n));
        path([...pts,pts[0]],"#c6e6e9");pts.forEach((p,i)=>dot(...p,i));
      }else if(k===11||k===12){
        const X=x=>70+24*x, values=R.map(r=>r[1]);
        line(70,259,646,259);
        for(let i=0;i<=24;i+=4)txt(X(i),280,i);
        txt(360,305,"Süre (dk)");
        if(k===11){
          line(X(values[0]),136,X(values.at(-1)),136,blue,3);
          box(X(values[3]),90,X(values[9])-X(values[3]),92,"#b1dddf");
          for(const i of [0,3,6,9,12]){
            const x=X(values[i]);line(x,90,x,182,blue,3);txt(x,79,values[i]);
          }
        }else{
          const density=Array.from({length:121},(_,i)=>[X(i/5),values.reduce((a,v)=>a+Math.exp(-((i/5-v)**2)/8),0)*18]);
          const pts=density.map(([x,y])=>[x,136-y]);
          path([...pts,...density.reverse().map(([x,y])=>[x,136+y]),pts[0]],"#cdebe4");
        }
        values.forEach((v,i)=>dot(X(v),219+14*(i%2),i));
      }else if(k===13||k===20){
        const tornado=k===13,X=v=>tornado?395+4*(v-1000):135+5.2*v;
        for(let i=0;i<=4;i++){
          const v=tornado?940+i*30:i*25;
          line(X(v),48,X(v),287);txt(X(v),33,v);
        }
        txt(395,308,tornado?"Gider (TL)":"İş sayısı");
        R.forEach((r,i)=>{
          const y=78+i*(tornado?88:61);
          txt(97,y+4,r[0],"end");
          if(tornado){
            box(X(r[2]),y-15,395-X(r[2]),30,blue,i);
            box(395,y-15,X(r[3])-395,30,green,i);
          }else{
            line(X(r[1]),y,X(r[2]),y,green,4);
            dot(X(r[1]),y,i,blue,9);dot(X(r[2]),y,i,"white",9);
          }
        });
      }else if(k===14){
        const [X,Y]=axis(0,8,40,100,"Ay","Talep (iş)");
        const pts=j=>R.map(r=>[X(r[0]),Y(r[j])]);
        for(let j=1;j<=2;j++)path([...pts(j),...pts(6-j).reverse(),pts(j)[0]],j===1?"#d8eafb":"#a1cbf1","none");
        path(pts(3));pts(3).forEach((p,i)=>dot(...p,i));
      }else if(k===16||k===17||k===18){
        const [X,Y]=k===16?axis(0,12,6,14,"Sıra","Süre (dk)"):k===17?
          axis(2,10,2,10,"Enerji (kWh)","Süre (dk)"):axis(24,40,36,42,"Boylam (°D)","Enlem (°K)");
        const pts=R.map(([a,b])=>[X(a),Y(b)]);
        if(k===16){
          for(const v of [7,10,13])line(74,Y(v),654,Y(v),v===10?green:red,2);
          path(pts);
        }else if(k===17)path(pts.filter((p,i)=>R[i][2]==="Sınır"));
        pts.forEach(([x,y],i)=>{
          if(k===18)txt(x,y-14,R[i][2]);
          dot(x,y,i,(k===16&&Math.abs(R[i][1]-10)>3)||R[i][2]==="Baskılanan"?red:green,8);
        });
      }else if(k===19){
        display.textContent=angle+"°";
        const a=angle*tau/360,c=Math.cos(a),s=Math.sin(a);
        function project(x,y,z){
          x-=2;y-=2;
          return [360+36*(c*x-s*y),220+18*(s*x+c*y)-31.18*z];
        }
        for(const [x,y,z,name] of [[5,0,0,"X"],[0,5,0,"Y"],[0,0,5,"Z"]]){
          const [u,v]=project(x,y,z);
          line(...project(0,0,0),u,v,blue,2);txt(u+12,v,name+" m");
        }
        R.map(([x,y,z],i)=>({x,y,z,i,d:s*x+c*y+z/Math.sqrt(3)}))
          .sort((p,q)=>p.d-q.d).forEach(({x,y,z,i})=>{
            const p=project(x,y,z);line(...project(x,y,0),...p);
            dot(...p,i,z>=3?green:blue,8);
          });
      }
      select(chosen);
    }
    if(slider)slider.oninput=()=>{angle=+slider.value;draw()};
    draw();
  }
  pick.onchange=()=>show(pick.value);show("129");
  return {show,select:i=>select(i)};
};
})();

(function(){
'use strict';
// Probe once for large scenes. Keep the normal renderer when the driver is hidden.
let cpuRaster;
 function softwareRenderer(){
   const probe=document.createElement('canvas').getContext('webgl2',{powerPreference:'low-power'});
   if(!probe)return false;
   const debug=probe.getExtension('WEBGL_debug_renderer_info');
   const name=debug?probe.getParameter(debug.UNMASKED_RENDERER_WEBGL):'';
   probe.getExtension('WEBGL_lose_context')?.loseContext();
   return /swiftshader|llvmpipe|softpipe|software rasterizer/i.test(name);
 }
window.makeScene=function(canvas,model,scenario,onPick,onCamera){
 const T=window.THREE,rail=model.kind==='rail',depot=model.kind==='depot',n=model.resources.length,dense=n>6,tiny=n>28;
 const simple=tiny&&(cpuRaster??=softwareRenderer());
 const renderer=new T.WebGLRenderer({canvas,antialias:!simple,powerPreference:'low-power'}),scene=new T.Scene(),camera=new T.OrthographicCamera(-20,20,10,-10,.1,1600);
 const controls=new T.OrbitControls(camera,canvas),vec=(...v)=>new T.Vector3(...v);
 controls.minZoom=.63; controls.maxZoom=Math.max(5,Math.sqrt(n)*1.45);
 controls.minPolarAngle=.003; controls.maxPolarAngle=Math.PI*.49;
 scene.background=new T.Color(0xe7eff4);
 const sky=new T.HemisphereLight(0xf6fcff,0xb8cbdd,1.92),sun=new T.DirectionalLight(0xfff4e3,2.23);
 sun.position.set(9,22,12);scene.add(sky,sun);
 const cols=dense?Math.max(1,Math.round(Math.sqrt(n/2.5))):1,rows=Math.ceil(n/cols),gap=5.35;
 const W=dense?cols*17:34,Z=gap*(rows-1)/2,D=Z+3;
 if(!dense){
   renderer.shadowMap.enabled=true; renderer.shadowMap.type=T.PCFShadowMap; sun.castShadow=true;
   Object.assign(sun.shadow.camera,{left:-24,right:24,top:24,bottom:-24,near:.1,far:65});
   sun.shadow.camera.updateProjectionMatrix();sun.shadow.mapSize.set(1024,1024);sun.shadow.normalBias=.027;sun.shadow.bias=-.00022;
 }
 const colors=[0xf18819,0x10946e,0x167ae2],ink=0x21394b,steel=0x526d81,pale=0xd4e2e9,white=0xfafcfd,yellow=0xffbd37,glass=0x153346;
 // Tiny vehicles and track use only axis-aligned boxes. Their planar faces
 // have constant diffuse illumination under the fixed hemisphere and sun.
 const mat=simple?new T.ShaderMaterial({
   vertexShader:`varying vec3 lit;
     void main(){
       vec3 sky=mix(vec3(.48,.60,.72),vec3(.92,.97,1.),normal.y*.5+.5);
       float sun=max(0.,dot(normal,normalize(vec3(9.,22.,12.))));
       vec3 color=instanceColor*(sky*.61+vec3(.71,.64,.55)*sun);
       lit=mix(1.055*pow(color,vec3(1./2.4))-.055,12.92*color,lessThanEqual(color,vec3(.0031308)));
       gl_Position=projectionMatrix*modelViewMatrix*instanceMatrix*vec4(position,1.);
     }`,
   fragmentShader:`varying vec3 lit;
     void main(){gl_FragColor=vec4(lit,1.);}`
 }):new T.MeshStandardMaterial({roughness:.73,metalness:.09});
 const cube=new T.BoxGeometry(),cyl=new T.CylinderGeometry(.5,.5,1,14),tree=new T.IcosahedronGeometry(.5,0);
 const groups=new Map(),obj=new T.Object3D(),tint=new T.Color(),batches=[],pickables=[],sprites=[],textures=[],states=[];
 let owner=null;
 function add(g,c){
   obj.updateMatrix();if(!groups.has(g))groups.set(g,[]);
   const p={m:obj.matrix.clone(),c,owner};groups.get(g).push(p);if(owner)owner.parts.push(p);
 }
 function part(g,x,y,z,w,h,d,c,rx=0,ry=0,rz=0){
   obj.position.set(x,y,z);obj.rotation.set(rx,ry,rz);obj.scale.set(w,h,d);add(g,c);
 }
 function b(...args){part(cube,...args)}
 function rod(...args){part(cyl,...args)}
 function beam(a,v,s,c){
   const u=vec(...a),t=vec(...v);obj.position.copy(u).lerp(t,.5);obj.scale.set(s,u.distanceTo(t),s);
   obj.quaternion.setFromUnitVectors(vec(0,1,0),t.sub(u).normalize());add(cube,c);
 }
 function stamp(w,h,paint){
   const img=document.createElement('canvas');img.width=w;img.height=h;
   paint(img.getContext('2d'),w,h);
   const map=new T.CanvasTexture(img);map.colorSpace=T.SRGBColorSpace;textures.push(map);return map;
 }
 const shadowMap=stamp(128,128,ctx=>{
   const g=ctx.createRadialGradient(64,64,0,64,64,64);
   g.addColorStop(0,'rgba(19,44,66,.42)');g.addColorStop(.65,'rgba(19,44,66,.26)');g.addColorStop(1,'rgba(19,44,66,0)');
   ctx.fillStyle=g;ctx.fillRect(0,0,128,128);
 });
 const plane=new T.PlaneGeometry(),shade=new T.MeshBasicMaterial({map:shadowMap,transparent:true,depthWrite:false});
 function shadow(x,y,z,w,d){part(plane,x,y,z,w,d,1,white,-Math.PI/2)}
 function batch(geo,list){
   const mesh=new T.InstancedMesh(geo,geo===plane?shade:mat,list.length);
   mesh.frustumCulled=false;mesh.receiveShadow=mesh.castShadow=geo!==plane&&!dense;
   mesh.userData.list=list;
   list.forEach((p,i)=>{
     p.mesh=mesh;p.i=i;mesh.setMatrixAt(i,p.m);
     if(geo!==plane)mesh.setColorAt(i,tint.setHex(p.c===null?colors[0]:p.c));
   });
   if(geo!==plane)pickables.push(mesh);scene.add(mesh);batches.push(mesh);
 }
 shadow(0,-.72,0,W*1.42,D*2.95);
 b(0,-.42,0,W,.55,D*2,0x94adbf);b(0,-.09,0,W+.04,.16,D*2+.04,0xd0dce2);
 for(const s of [-1,1]){
   b(0,.02,s*(D-.2),W,.10,.25,white);b(0,-.35,s*(D+.01),W,.072,.038,0x657e94);
 }
 if(!dense){
   const z=-D-1.25,x=8.5;
   b(0,-.34,z,W,.65,2.65,0xbfcfd8);shadow(x,.02,z,13,5.7);
   b(x,1.47,z,8.3,2.9,3.1,0xa6bdc9);b(x,2.96,z,8.65,.22,3.5,steel);b(x,3.09,z,8.45,.08,3.32,pale);
   for(let i=-3.5;i<=3.5;i+=.5)b(x+i,3.15,z,.07,.07,3.3,0xb3c5d1);
   b(x,2.6,z+1.58,8.3,.23,.09,0x167cb3);
   for(let i=-1;i<=1;i++){
     const ox=x+i*2.68;
     b(ox,1.15,z+1.58,2.3,2.3,.1,ink);b(ox,1.12,z+1.65,2.09,2.17,.08,i===0?steel:pale);
     for(let k=0;k<6;k++)b(ox,.33+k*.31,z+1.7,2.04,.03,.02,0x7792a5);
     b(ox,1.76,z+1.73,1.91,.4,.04,glass);
     for(let j=-1;j<2;j++)b(ox+j*.52,1.76,z+1.76,.045,.4,.04,pale);
     b(ox+1.17,.42,z+1.8,.13,.84,.13,yellow);
   }
   for(let j=0;j<4;j++)b(x+4.17,1.86,z-1.05+j*.7,.08,.84,.52,glass);
   for(let j=0;j<2;j++){
     b(x+2-j*1.4,3.39,z,1.01,.48,1.08,white);rod(x+2-j*1.4,3.64,z,.84,.05,.84,steel);
   }
   for(let i=0;i<12;i++){
     const a=-16.5+i*1.66;b(a,.57,z-.93,.079,1.24,.08,steel);
     for(let j=1;j<4;j++)b(a+.83,j*.32,z-.93,1.66,.051,.051,steel);
   }
   for(const [a,k] of [[-14,.85],[-12,1.2],[-10,.77],[1.9,1.06],[15,1.15]]){
     shadow(a,.03,z,3,2);rod(a,.52,z,.2,1,.2,0x846958);
     part(tree,a,1.52*k,z,1.62*k,2.18*k,1.59*k,k>1?0x629c88:0x83b392,.16,.4);
     part(tree,a+.52,1.05*k,z+.23,.95*k,1.4*k,1.15*k,0x87b38c);
   }
   for(let j=0;j<4;j++){
     const a=-14+j*1.46;b(a,.47,D-.94,1.32,.93,1.12,j===2?0xca7846:0x7796a9);
     for(let i=-2;i<=2;i++)b(a+i*.23,.48,D-.36,.054,.82,.042,0xb7cbd4);
   }
   for(let j=0;j<22;j++)b(-16+j*1.49,.025,D-1.71,.81,.023,.085,white);
   for(const side of [-1,1]){
     const a=14.55*side;
     for(const s of [-1,1]){
       const q=s*(Z+1.7);
       b(a,.19,q,.6,.38,.59,steel);b(a,2.43,q,.15,4.83,.16,steel);b(a,.94,q,.19,1.16,.19,yellow);
       beam([a,3.62,q],[a,4.66,q-s*1.21],.089,steel);
       b(a,4.43,q-s*.78,.54,.13,.46,ink);b(a,4.33,q-s*.78,.5,.06,.4,white);
     }
     b(a,4.74,0,.13,.14,2*Z+3.52,steel);
     if(rail)b(a,4.48,0,.07,.07,2*Z+3.36,steel);
   }
 }
 for(let r=0;r<rows;r++){
   const z=r*gap-Z;
   if(rail){
     b(0,.02,z,W-.2,.079,2.76,0xa9bdc7);
     if(!tiny)for(let i=0;i<Math.floor(W/.68);i++)b(-W/2+.48+i*.68,.107,z,.23,.095,2.21,0x727f87);
     for(const s of [-1,1]){
       b(0,.184,z+s*.77,W,.145,.104,0x435664);b(0,.265,z+s*.77,W,.027,.127,0xc8d5dd);
       if(!dense){
         b(14.55*s,4.33,z,.27,.47,.25,ink);b(14.55*s,4.15,z,.39,.07,.4,steel);
         beam([10.3*s,.24,z-s*.77],[16.92*s,.24,z+s*1.43],.092,steel);
       }
     }
     if(!dense)b(0,4.1,z,33.81,.023,.023,steel);
   }else{
     b(0,.02,z,W-.14,.08,3.51,depot?0x8497a4:0xa8bac6);
     for(const s of [-1,1])b(0,.075,z+s*1.65,W,.03,.094,yellow);
     if(!dense)for(let i=-16;i<=16;i+=2)b(i,.08,z,1.25,.025,.103,white);
   }
 }
 const shape=new T.Shape();
 shape.moveTo(-5,0);shape.lineTo(5,0);shape.lineTo(5,.83);shape.lineTo(4.47,1.94);shape.lineTo(-4.47,1.94);shape.lineTo(-5,.83);shape.closePath();
 const body=new T.ExtrudeGeometry(shape,{depth:2.04,bevelSegments:2,bevelSize:.085,bevelThickness:.085});
 body.translate(0,0,-1.02);
 function train(){
   shadow(0,.286,0,13.23,3.99);b(0,.76,0,9.94,.43,2.07,ink);
   part(body,0,1,0,1,1,1,null);b(0,3.02,0,8.86,.15,2.14,white);b(0,.58,0,3.7,.47,1.79,steel);
   for(const s of [-1,1]){
     b(0,1.54,s*1.113,9.98,.279,.026,white);b(0,1.27,s*1.115,9.98,.068,.026,yellow);
     b(0,2.37,s*1.113,5.66,.8,.024,ink);
     for(let i=-2;i<=2;i++)b(i*1.1,2.37,s*1.14,.91,.6,.032,0x38596c);
     b(4.86*s,2.39,0,.076,.96,1.97,glass,0,0,s*.443);
     b(4.91*s,2.38,0,.047,.98,.072,pale,0,0,s*.443);
     b(5.098*s,1.54,0,.075,.295,2.08,white);b(5.06*s,.86,0,.16,.36,2.05,steel);b(5.29*s,.74,0,.48,.24,.51,ink);
     for(const j of [-1,1]){
       b(s*3.89,2.38,1.122*j,1.13,.86,.052,glass);
       b(s*3.11,2.03,1.119*j,.08,1.76,.05,pale);b(s*3.53,2.48,1.155*j,.061,.64,.035,steel);
       b(s*5.14,1.57,.721*j,.071,.194,.375,0xffefb7);b(s*5.16,.92,.741*j,.113,.23,.39,ink);
       b(s*3.09,.69,j*1.019,2.52,.43,.18,steel);
       for(let k=0;k<3;k++){
         rod(s*(2.31+k*.798),.59,j*.95,.667,.259,.667,0x1c2a35,Math.PI/2);
         rod(s*(2.31+k*.798),.59,j*1.095,.307,.073,.307,0x8094a1,Math.PI/2);
       }
     }
   }
   b(-.21,3.19,0,3.22,.22,1.54,steel);
   for(let i=0;i<12;i++)b(-1.6+.255*i,3.31,0,.091,.048,1.39,pale);
   for(const j of [-1,1]){
     b(2.9,3.16,j*.54,1.9,.14,.16,ink);
     beam([3.51,3.22,.49*j],[2.33,3.65,.49*j],.086,ink);
     beam([2.33,3.65,.49*j],[3.37,4.02,.49*j],.074,0xb6432e);
   }
   b(3.37,4.04,0,.15,.081,1.55,ink);b(-3.32,3.17,0,1.46,.18,1.51,0xb6c6cf);
 }

 function other(){
   shadow(0,.09,0,13,4);
   if(depot){
     b(.14,.79,0,9.77,.45,2.02,ink);b(-1.12,2.28,0,6.85,2.65,2.38,pale);
     b(3.7,1.88,0,2.46,2.48,2.24,null);b(3.78,2.47,0,2.39,.87,2.29,glass);
     b(4.94,1.43,0,.15,.32,2.14,white);b(-5.69,.59,0,2.59,.16,2.33,steel,0,0,.34);
     for(const s of [-1,1]){
       b(-1.12,2.04,s*1.2,6.82,.69,.035,null);
       for(const x of [-3.5,-2.25,1.42,3.7]){
         rod(x,.62,s*1.03,1.04,.32,1.04,ink,Math.PI/2);rod(x,.62,s*1.22,.53,.08,.53,steel,Math.PI/2);
       }
       for(let i=0;i<12;i++)b(-4.3+i*.57,2.29,s*1.23,.04,2.53,.03,white);
     }
   }else{
     b(0,.86,0,10,.43,2.23,ink);
     for(let i=-4;i<=4;i++)b(i,.44,0,.26,.81,1.95,steel);
     for(let j=-2;j<=2;j++){
       b(j*1.88,1.61,0,1.43,1.07,1.49,j===0?yellow:0xbc9161);b(j*1.88,1.61,0,.18,1.1,1.52,white);
     }
     for(const s of [-1,1]){
       b(0,1.88,s*1.18,2,3.71,.36,null);b(0,2.34,s*1.39,1.64,.99,.086,glass);
       b(0,.88,s*1.13,10,.19,.12,yellow);
     }
     b(0,3.73,0,2.06,.42,2.71,null);
   }
 }
 const events=new Map(model.resources.map(r=>[r.id,[]]));
 function useScenario(next){
   for(const entries of events.values())entries.length=0;
   for(const e of next.events){
     const ids=new Set([e.resource,...(Array.isArray(e.reserved)?e.reserved:[])]);
     for(const id of ids)events.get(id)?.push(e);
   }
   for(const state of states)state.ready=next.ready[state.id]+state.transfer;
 }
 useScenario(scenario);
 model.resources.forEach((r,i)=>{
   const z=gap*Math.floor(i/cols)-Z,x=dense?(i%cols-(cols-1)/2)*17+1:Math.max(-4,Math.min(4,z*.46));
   owner={id:r.id,x,z,parts:[],events:events.get(r.id),ready:(scenario.ready?.[r.id]??r.ready)+(r.transfer||0),transfer:r.transfer||0};
   states.push(owner);
   if(tiny){
     b(0,1.32,0,9,2.37,2.2,null);b(0,2.58,0,8.68,.19,2.26,pale);
     b(0,1.81,0,8.43,.7,2.24,ink);b(0,.61,0,9.21,.52,2.23,steel);
   }else if(rail)train();else other();
   if(!dense){
     for(const s of [-1,1])b(0,.13,s*1.51,9.94,.073,.105,null);
   }
   const label=String(r.id),width=label.length>1?Math.min(428,84+label.length*47):132;
   const map=stamp(width,112,()=>{}),sprite=new T.Sprite(new T.SpriteMaterial({map,depthTest:false,depthWrite:false,transparent:true}));
   sprite.userData.state=owner;sprite.renderOrder=3;sprites.push(sprite);owner.sprite=sprite;scene.add(sprite);
 });
 owner=null;
 groups.forEach((list,g)=>batch(g,list));
 const offset=new T.Matrix4(),placed=new T.Matrix4();
 let sel,dead=false,muted=false,ww=0,hh=0,draws=0;
 function labelFor(st,status,chosen){
   const sp=st.sprite,map=sp.material.map,img=map.image,ctx=img.getContext('2d'),w=img.width;
   ctx.clearRect(0,0,w,112);ctx.beginPath();ctx.roundRect(6,6,w-12,98,35);
   ctx.fillStyle=chosen?'#17314a':'#ffffff';ctx.fill();
   ctx.strokeStyle=['#e67d12','#0e906b','#1678da'][status];ctx.lineWidth=8;ctx.stroke();
   ctx.fillStyle=chosen?'white':'#17314a';ctx.textAlign='center';ctx.textBaseline='middle';ctx.font='bold 58px Segoe UI, Arial';
   ctx.fillText(String(st.id),w/2,54,w-32);map.needsUpdate=true;
   sp.renderOrder=chosen?5:3;
 }
 function draw(minute,selected){
   if(dead)return;
   sel=selected;
   let changed=false,recolor=false;
   for(const st of states){
     let next=st.ready,active;
     for(const e of st.events){
       if(e.at>minute)break;
       if(minute<e.end){active=e;break;}
       next=Math.max(next,e.available_again??(e.end+st.transfer));
     }
     const index=active?2:minute>=next?1:0,chosen=sel===st.id;
     const dx=(dense?.43:1)*(active?1.53+2.03*(minute-active.at)/(active.end-active.at):index?0:-1.24);
     if(index!==st.index||chosen!==st.chosen)labelFor(st,index,chosen);
     st.chosen=chosen;
     if(st.dx===dx&&st.index===index)continue;
     const colorChanged=st.index!==index;recolor||=colorChanged;changed=true;st.dx=dx;st.index=index;
     offset.makeTranslation(st.x+dx,0,st.z);
     for(const p of st.parts){
       p.mesh.setMatrixAt(p.i,placed.multiplyMatrices(offset,p.m));
       if(colorChanged&&p.c===null)p.mesh.setColorAt(p.i,tint.setHex(colors[index]));
     }
     st.sprite.position.set(st.x+dx-(depot?7.91:7.02),1.83,st.z);
   }
   if(changed)for(const m of batches){
     m.instanceMatrix.needsUpdate=true;if(recolor&&m.instanceColor)m.instanceColor.needsUpdate=true;m.boundingSphere=null;
   }
   paint();
 }
 function paint(){
   if(dead)return;
   const w=canvas.clientWidth||canvas.parentElement?.clientWidth||540,h=canvas.clientHeight||270;
   if(w!==ww||h!==hh){
     ww=w;hh=h;renderer.setPixelRatio(Math.min(2,window.devicePixelRatio||1));renderer.setSize(w,h,false);
   }
   const dir=camera.position.clone().sub(controls.target).normalize(),right=vec(dir.z,0,-dir.x).normalize(),up=dir.clone().cross(right);
   const width=Math.abs(right.x)*W+Math.abs(right.z)*(D*2+(dense?0:2.6));
   const height=Math.abs(up.x)*W+Math.abs(up.z)*(D*2+(dense?0:2.6))+Math.abs(up.y)*5.8;
   const view=Math.max(width*1.045,height*w/h*1.032);
   camera.left=-view/2;camera.right=view/2;camera.top=view*h/(2*w);camera.bottom=-camera.top;camera.updateProjectionMatrix();
   const scale=view/(w*camera.zoom);
   for(const st of states){
     const sp=st.sprite,H=Math.max(1.2,Math.min(3.2,scale*(st.chosen?32:26)));
     sp.scale.set(H*sp.material.map.image.width/112,H,1);sp.visible=st.chosen||!dense||H/scale>12;
   }
   renderer.render(scene,camera);draws++;
 }
 function getCamera(){return {position:camera.position.toArray(),target:controls.target.toArray(),zoom:camera.zoom}}
 function setCamera(s){
   if(dead||!s)return;muted=true;
   try{
     camera.position.fromArray(s.position);controls.target.fromArray(s.target);camera.zoom=s.zoom;controls.update();
   }finally{muted=false}
   paint();
 }
 function preset(name){
   const st=states.find(a=>a.id===sel)||states[0],focus=name==='focus'&&st;
   const target=focus?vec(st.x+st.dx,1.67,st.z):vec(0,1.64,dense?0:-.88);
   const direction=name==='top'?vec(0,1,.004):name==='side'?vec(0,.16,1):vec(dense?.19:.38,dense?.93:.64,1);
   const position=direction.normalize().multiplyScalar(Math.max(65,W+D*2)).add(target);
   setCamera({position:position.toArray(),target:target.toArray(),zoom:focus?Math.min(controls.maxZoom,Math.max(2,W/17)):1});
   if(!dead)onCamera?.(getCamera());
 }
 function sync(){if(!dead&&!muted){paint();onCamera?.(getCamera())}}
 let start;
 function down(e){start=[e.clientX,e.clientY]}
 function up(e){
   if(!start||Math.hypot(e.clientX-start[0],e.clientY-start[1])>5)return;
   start=null;
   const r=canvas.getBoundingClientRect(),ray=new T.Raycaster();
   ray.setFromCamera(new T.Vector2(2*(e.clientX-r.left)/r.width-1,1-2*(e.clientY-r.top)/r.height),camera);
   const label=ray.intersectObjects(sprites.filter(s=>s.visible),false)[0];
   if(label){onPick?.(label.object.userData.state.id);return}
   for(const hit of ray.intersectObjects(pickables,false)){
     const st=hit.object.userData.list[hit.instanceId]?.owner;
     if(st){onPick?.(st.id);return}
   }
 }
 const observer=new ResizeObserver(()=>{if(!dead&&draws)paint()});
 observer.observe(canvas);
 controls.target.set(0,1.64,dense?0:-.88);
 camera.position.copy(vec(dense?.19:.38,dense?.93:.64,1).normalize().multiplyScalar(Math.max(65,W+D*2)).add(controls.target));
 controls.update();controls.addEventListener('change',sync);
 canvas.addEventListener('pointerdown',down);canvas.addEventListener('pointerup',up);
 function stats(){const a=renderer.info.render;return {calls:a.calls,triangles:a.triangles,instances:states.length,draws,material:simple?"compact":"standard"}}
 function dispose(){
   if(dead)return;dead=true;observer.disconnect();controls.removeEventListener('change',sync);controls.dispose();
   canvas.removeEventListener('pointerdown',down);canvas.removeEventListener('pointerup',up);
   batches.forEach(m=>m.dispose());sprites.forEach(s=>s.material.dispose());
   [mat,shade,cube,cyl,tree,body,plane,...textures].forEach(a=>a.dispose());
   sun.shadow.dispose();renderer.dispose();
 }
 return {draw,useScenario,preset,getCamera,setCamera,stats,dispose};
};
})();

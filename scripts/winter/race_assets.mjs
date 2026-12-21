// Winter race. X spans lanes, Y is up, -Z is forward. All measures in metres.
const PI=Math.PI,TAU=2*PI;
export const bounded=x=>Math.min(1,Math.max(0,x));
export const ease=x=>{x=bounded(x);return x*x*(3-2*x)};
export function stream(seed){let n=seed>>>0;return ()=>((n=(Math.imul(n,1664525)+1013904223)>>>0)/4294967296)}
export function art(T,w,h,paint){
 const canvas=document.createElement('canvas');canvas.width=w;canvas.height=h;
 const ctx=canvas.getContext('2d');
 paint(ctx,w,h);
 const map=new T.CanvasTexture(canvas);map.colorSpace=T.SRGBColorSpace;map.anisotropy=8;
 return map;
}
export function poster(k,g,map,w,h,x,y,z,yaw=0,tilt=0,transparent=false){
 const {T}=k;
 const p=new T.Mesh(new T.PlaneGeometry(w,h),new T.MeshBasicMaterial({map,side:T.DoubleSide,alphaTest:transparent?.22:0,toneMapped:false}));
 p.position.set(x,y,z);p.rotation.set(tilt,yaw,0,'YXZ');g.add(p);p.name='SilkScreen';return p;
}
function snowflake(c,x,y,r){
 c.save();c.translate(x,y);c.lineWidth=r*.117;c.strokeStyle='#f6f5ff';
 for(let j=0;j<6;j++){
  c.rotate(PI/3);c.beginPath();c.moveTo(0,0);c.lineTo(0,-r);c.moveTo(-r*.25,-r*.74);c.lineTo(0,-r*.53);c.lineTo(r*.25,-r*.74);c.stroke();
 }
 c.restore();
}
function icon(c,x,y,w){
 c.save();c.translate(x,y);c.scale(w/305,w/305);c.beginPath();
 c.moveTo(110,-16);c.bezierCurveTo(163,-15,191,4,150,26);
 c.bezierCurveTo(126,40,93,45,57,45);c.lineTo(-24,81);c.lineTo(12,40);
 c.bezierCurveTo(-95,26,-70,-10,-156,5);c.lineTo(-114,-23);c.lineTo(-135,-61);c.lineTo(-82,-22);
 c.bezierCurveTo(-20,-21,-9,-14,6,-45);c.lineTo(20,-25);c.closePath();c.fill();
 c.fillStyle='#23375d';c.beginPath();c.arc(139,3,3.4,0,TAU);c.fill();c.restore();
}
export function flag(k,parent,x,y,z,colour=0xad1b24,size=1){
 const {rod,box}=k;
 rod(parent,0xa3947f,[x,y,z],[x,y+size*1.39,z],.018*size,5);
 box(parent,colour,x+.169*size,y+1.23*size,z,.37*size,.273*size,.024*size);
}
export function bunting(k,parent,a,b,count,sag=.65){
 const {T,rod}=k;
 const palette=[0xb42629,0xdaa027,0x385f9b,0x248451,0xe8dbac];
 const p=u=>[a[0]+(b[0]-a[0])*u,a[1]+(b[1]-a[1])*u-4*u*(1-u)*sag,a[2]+(b[2]-a[2])*u];
 const length=new T.Vector3(...a).distanceTo(new T.Vector3(...b)),w=Math.min(.29,.33*length/count);
 const angle=Math.atan2(a[2]-b[2],b[0]-a[0]);
 for(let j=0;j<Math.min(count,8);j++)rod(parent,0x46332a,p(j/Math.min(count,8)),p((j+1)/Math.min(count,8)),.009,5);
 for(let i=0;i<count;i++){
  const v=p((i+.5)/count),geo=new T.BufferGeometry();
  geo.setAttribute('position',new T.Float32BufferAttribute([-w,0,0,w,0,0,0,-w*2.9,w*.24],3));geo.computeVertexNormals();
  const tri=new T.Mesh(geo,new T.MeshBasicMaterial({side:T.DoubleSide,color:palette[(i*7)%5]}));parent.add(tri);tri.position.fromArray(v);tri.rotation.y=angle;
 }
}
export function barricade(k,g,x,z,yaw=0){
 const {box,group}=k,a=group(g,x,0,z);a.rotation.y=yaw;
 for(const p of [-1.4,1.4]){
  box(a,0x69503a,p,.596,0,.093,1.192,.125);
  box(a,0x564031,p,.09,0,.108,.18,1.14);
 }
 for(const py of [.55,1.07])for(let i=-5;i<6;i++)box(a,i%2?0xd2303c:0xf4f0de,i*.32,py,.09,.32,.172,.105);
 return a;
}
export function tower(k,g,x,z){
 const {box,rod,group,T}=k,o=group(g,x,0,z);
 box(o,0x193e72,0,1.68,0,3,3.36,3);
 for(const yy of [.2,3.16])box(o,0xe8cd8c,0,yy,0,3.05,.133,3.04);
 for(let j=0;j<4;j++){
  const s=group(o);s.rotation.y=j*PI*.5;
  box(s,0x68452f,-1.19,7.4,1.19,.23,8.3,.23);
  for(let d=0;d<3;d++){
   const h=3.35+d*2.54;
   box(s,0x785438,0,h,1.19,2.45,.165,.15);
   rod(s,0x51382b,[-1.12,h,1.19],[1.12,h+2.56,1.19],.094,6);
   rod(s,0x956849,[1.12,h,1.16],[-1.12,h+2.56,1.16],.092,6);
  }
 }
 box(o,0x674233,0,11.15,0,3.2,.23,3.2);
 const roof=new T.Mesh(new T.ConeGeometry(2.47,2.13,4),new T.MeshStandardMaterial({color:0xfaf9ff}));roof.position.y=12.36;roof.rotation.y=PI/4;o.add(roof);
 flag(k,o,0,13.05,0,0xc93635,1.4);
 return o;
}
export function raceGate(k,{red=false,finish=false}={}){
 const {scene,T,box,group,batch}=k;
 const g=group(scene);g.name=finish?'FinishArc':'StartArc';
 const map=art(T,3072,456,(c,w,h)=>{
  const grad=c.createLinearGradient(0,0,0,h);grad.addColorStop(0,red?'#c86367':'#4e7cad');grad.addColorStop(.63,red?'#d5686b':'#416c9f');grad.addColorStop(1,red?'#b74748':'#375d8a');c.fillStyle=grad;c.fillRect(0,0,w,h);
  c.fillStyle=red?'#ffcf94':'#b9cdea';c.fillRect(0,10,w,6);c.fillRect(0,h-16,w,6);
  if(finish){
   for(let i=0;i<w/38;i++)for(let j=0;j<2;j++){
    c.fillStyle=(i+j)%2?'#eeeaea':'#171a28';
    c.fillRect(i*38,j*38,38,38);c.fillRect(i*38,h-76+j*38,38,38)
   }
  }
  c.textAlign='center';c.font=(finish?'bold 318px':'bold 257px')+' Georgia, serif';c.fillStyle='#253049';
  const name=finish?'FINISH':'WINTER RACE',base=finish?339:258;
  c.fillText(name,1545,base+9);c.fillStyle='#f7f5f0';c.fillText(name,1536,base);
  if(!finish){c.fillStyle='#f5e7ca';c.font='bold 60px Arial';c.fillText('TO LANTERN ISLAND   ·   10 MILES',1536,377);c.fillStyle='#e9f1fa';icon(c,346,196,532)}
  snowflake(c,2678,209,69);snowflake(c,2813,126,41);snowflake(c,2844,259,83);
  for(let j=0;j<11;j++)snowflake(c,246+233*j,43+17*Math.sin(j*2.61),13+(j%3)*6);
  if(finish)snowflake(c,515,245,115);
 });
 const w=finish?28:40,h=finish?4.15:5.93,y=finish?7.5:8.45;
 for(const side of [1,-1])poster(k,g,map,w,h,0,y,side*.009,side<0?PI:0);
 const strip=art(T,2048,64,(c,w,h)=>{
  c.fillStyle='#fffdf8';c.fillRect(0,0,w,h);
  if(!finish){c.fillStyle='#e44744';c.fillRect(0,9,w,h-18)}
  else for(let i=0;i<64;i++)c.fillStyle='#141725',c.fillRect(i*32,(i%2)*32,32,32);
 });
 if(!red)poster(k,g,strip,finish?27:42,.526,0,.018,0,0,-PI/2);
 if(!finish&&!red){
  const mark=art(T,1536,360,(c,w,h)=>{c.fillStyle='#f9f9f6';c.textAlign='center';c.font='1000 307px Arial';c.fillText('S T A R T',w/2,302,w-8)});
  poster(k,g,mark,13,3.5,0,.021,-3.8,0,-PI/2,true);
 }
 for(const dir of [-1,1]){
  tower(k,g,dir*(w*.5+1),0);
  bunting(k,g,[dir*(w*.5+1),10.42,0],[dir*(w*.5+4),6.64,29],31,2.3);
  if(!finish)for(let j=0;j<4;j++)barricade(k,g,dir*(18+j*.53),4+j*5,PI/2);
 }
 // Leave the two-sided ribbon and line independently addressable.
 for(const s of [...g.children])if(s.isGroup)batch(s);
 return g;
}
const para=[0xbe343e,0x813647,0x345888,0x285a72,0xf0e4d3,0xd1a034,0x335d4b,0x589d87,0xda6843,0xa14578,0x63447a,0x65aeca,0x3354a7,0x8bc6d4,0x598c49,0x4e3443];
const skins=[0x864230,0xf8d8ae,0xf6bf86,0x9c563a,0x643928,0xefc8a8,0xe6a667,0xdd9063];
// All clothing and masks use a bounded number of draw calls. Individual bib UVs are baked.
export function racePack(k,{count=500,startZ=2,rows=30,face=-1,width=1.64,gap=1.55,firstBib=1,prone=false,cheer=false,finish=false}={}){
 const {T,scene,group}=k;
 if(!Number.isInteger(count)||count<1||count>500||!Number.isInteger(rows)||rows<1)throw Error('Use 1–500 race entries in one or more rows');
 const seed=stream(1733+firstBib),cols=Math.ceil(count/rows),g=group(scene);
 g.name='NumberedSkaters_'+firstBib;
 const glossy=new T.MeshStandardMaterial({roughness:.58}),matte=new T.MeshStandardMaterial({roughness:.89});
 const parts=[],cube=new T.BoxGeometry(),skinGeo=new T.CylinderGeometry(.282,.282,.51,10),hatGeo=new T.SphereGeometry(.5,8,6);
 const bibMap=art(T,2048,1536,(c,w,h)=>{
  c.textAlign='center';c.fillStyle='#e6e5e0';c.fillRect(0,0,w,h);
  for(let i=0;i<count;i++){
   const x=(i%25)*80,y=Math.floor(i/25)*76;
   c.fillStyle='#8a1425';c.fillRect(x,y,80,12);c.fillStyle='#1c1d28';c.font='bold 39px Arial';c.fillText(firstBib+i,x+40,y+58,77);
  }
 });
 const badge=()=>{
  const geometry=new T.PlaneGeometry(.58,.52);
  geometry.setAttribute('lot',new T.InstancedBufferAttribute(Float32Array.from({length:count},(_,i)=>i),1));
  const shirt=new T.MeshBasicMaterial({map:bibMap});
  shirt.onBeforeCompile=s=>{s.vertexShader='attribute float lot;\n'+s.vertexShader.replace('#include <uv_vertex>', '#include <uv_vertex>\n vMapUv=vec2((mod(lot,25.0)*80.+2.+76.*uv.x)/2048.,1.-(floor(lot/25.)*76.+74.-72.*uv.y)/1536.);')};
  return [geometry,shirt];
 };
 function inst(name,geometry=cube,material=glossy){
  const mesh=new T.InstancedMesh(geometry,material,count);
  mesh.castShadow=mesh.receiveShadow=true;mesh.name=g.name+'_'+name;mesh.frustumCulled=false;
  mesh.instanceMatrix.setUsage(T.DynamicDrawUsage);parts.push(mesh);g.add(mesh);return mesh;
 }
 const torso=inst('Parka'),head=inst('Face',skinGeo,matte),cap=inst('Beanie',hatGeo,matte),brim=inst('Cuff',new T.CylinderGeometry(.31,.31,.106,10)),pom=inst('Pom',hatGeo,matte);
 const bib=inst('BibFront',...badge()),back=inst('BibBack',...badge());bib.castShadow=back.castShadow=false;
 const arms=[inst('ArmA'),inst('ArmB')],gloves=[inst('HandA'),inst('HandB')],legs=[inst('LegA'),inst('LegB')],shoes=[inst('BladeA'),inst('BladeB')],dots=[inst('IrisA'),inst('IrisB')];
 const scarf=inst('Neckband');
 const pick=a=>a[Math.floor(seed()*a.length)];
 const people=Array.from({length:count},(_,i)=>{
  const row=Math.floor(i/cols),column=i%cols;
  const a=(column-(cols-1)*.5)*width,b=startZ+row*gap;
  const jacket=pick(para),skin=pick(skins),hat=pick(para),pants=pick([0x29242b,0x1e354d,0x342930,0x414451,jacket]),stripe=pick([0xcccccb,0x36374c,hat,jacket]),skinT=new T.Color(skin);
  head.setColorAt(i,skinT);torso.setColorAt(i,new T.Color(jacket));brim.setColorAt(i,new T.Color(stripe));pom.setColorAt(i,new T.Color(pick([hat,0xf4f5f4])));
  cap.setColorAt(i,new T.Color(hat));scarf.setColorAt(i,new T.Color(stripe));
  for(let j=0;j<2;j++){
   legs[j].setColorAt(i,new T.Color(pants));shoes[j].setColorAt(i,new T.Color(0x211d29));arms[j].setColorAt(i,new T.Color(jacket));
   gloves[j].setColorAt(i,new T.Color(pick([pants,hat,skin])));dots[j].setColorAt(i,new T.Color(0x23181d));
  }
  return {a:a+(.5-seed())*.22,b:b+(.5-seed())*.46,size:.86+seed()*.175,h:seed(),phase:TAU*seed(),speed:13.4+seed()*.7,delay:row*.044+seed()*.083,turn:(seed()-.5)*.25,style:seed()};
 });
 const root=new T.Object3D(),node=new T.Object3D(),mat=new T.Matrix4();
 function add(i,m,x,y,z,sx=1,sy=1,sz=1,rx=0,ry=0,rz=0){
  node.position.set(x,y,z);node.scale.set(sx,sy,sz);node.rotation.set(rx,ry,rz,'YXZ');node.updateMatrix();
  mat.multiplyMatrices(root.matrix,node.matrix);m.setMatrixAt(i,mat);
 }
 function update(t=0,release=-1){
  for(let i=0;i<count;i++){
   const {a,b,size,h,phase,speed,delay,turn,style}=people[i];
   const elapsed=Math.max(0,release-delay),run=ease(elapsed/.63),cycle=Math.sin(elapsed*(5.9+.83*h)+phase),beat=Math.sin(t*(1.86+1.22*style)+phase),wave=Math.sin(t*(4.1+2.5*h)+phase);
   const slide=Math.max(elapsed-.35,0)+.13*run;
   const x=a+.059*beat+.093*cycle*run,z=b+face*speed*slide;
   const applause=cheer?ease((t-.12-.34*h-.45*style)/.35):0;
   const lift=applause*Math.max(0,wave)*Math.max(0,h-.41)*.32;
   const glance=prone?0:Math.sin(t*(1.1+h)+phase)*.15*(1.-run);
   const breathing=.013*Math.sin(2.3*t+phase);
   const sign=face<0?Math.PI:0;
   root.position.set(x,prone?.35*size:lift,z);
   root.rotation.set(prone?PI*.5:0,sign+turn+.053*beat+run*cycle*.115,prone?0:.025*beat,'YXZ');
   root.scale.setScalar(size);root.updateMatrix();
   const lean=.07+.08*beat+.24*run,shift=run*.19,top=1.68-.061*run+breathing;
   add(i,torso,0,1.07,.053+shift*.57,.723,.707,.408,lean);
   add(i,scarf,0,1.422,.063+shift,.63,.11,.469,lean);
   add(i,head,0,top,.101+shift,1,1,1,.057*beat,glance);
   add(i,cap,0,top+.229,.106+shift,.643,.405,.651);
   add(i,brim,0,top+.146,.104+shift,1,1,1);
   add(i,pom,0,top+.447,.106+shift,style<.63?.178:.0001,.185,style<.63?.178:.0001);
   add(i,bib,0,1.082,.277+shift*.57,1,1,1,lean);
   add(i,back,0,1.116,-.169+shift*.57,1,1,1,-lean,PI);
   for(let j=0;j<2;j++){
    const d=2*j-1,raised=applause*(h>.25&&((style>.56)||(j===Number(style>.28)))?1:0);
    const down=prone?0:(-2.85+.22*wave)*raised+(-.11+cycle*d*run*.95+.13*beat)*(1-raised);
    const roll=prone?0:d*(.086+raised*(.22+.21*wave));
    const armX=(r)=>d*.534+r*Math.sin(roll);
    const armY=(r)=>1.29-r*Math.cos(down)*Math.cos(roll);
    const armZ=(r)=>.059+shift-r*Math.sin(down);
    add(i,arms[j],armX(.283),armY(.283),armZ(.283),.316,.63,.365,down,0,roll);
    add(i,gloves[j],armX(.647),armY(.647),armZ(.647),.307,.2,.364,down,0,roll);
    add(i,dots[j],.069*d+.274*Math.sin(glance),top+.012,.376+shift,.049,.067,.045);
    const reach=.34*run*d*cycle;
    add(i,legs[j],d*.18,.408,reach*.5,.324,.64,.349,-reach*1.49);
    add(i,shoes[j],d*.18,.08,reach+.055,.322,.16,.441);
   }
  }
  for(const m of parts)m.instanceMatrix.needsUpdate=true;
 }
 update(0);update.root=g;update.actors=people;return update;
}

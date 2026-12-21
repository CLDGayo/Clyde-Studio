// Editable metre-scale athlete. Rig faces local +Z, blade contacts are in local Y=0.
import {RoundedBoxGeometry} from 'three/addons/geometries/RoundedBoxGeometry.js';
import {field,randomStream,paintedMap,clamp} from './landscape.mjs';
const colors=[0xb53030,0x2c9faf,0xc38b27,0x683c8e,0x32478b,0xf47754,0x466553,0xd6439d,0x911828,0x557caa,0xa49152,0x58508a,0x076f90,0xbeced3,0xbe8125,0x62b2a5];
const skin=[0x8c5740,0xffc98f,0xfff8f4,0xbc805e,0xf8e1c5,0x743422];
const fabric=[0x30313c,0x262633,0x444047,0x19315d];
const P=Math.PI;
export function skaters(k){
 const {T,group,box,ball,make,batch}=k, tex=new Map(),shapes=new Map();
 function draw(key,w,h,fn){
  if(tex.has(key))return tex.get(key);
  const c=document.createElement('canvas');c.width=w;c.height=h;fn(c.getContext('2d'),w,h);
  const m=new T.CanvasTexture(c);m.anisotropy=8;m.colorSpace=T.SRGBColorSpace;tex.set(key,m);return m;
 }
 const n=field(312),r=randomStream(71);
 const weave=paintedMap(T,384,384,(u,v)=>{
  const l=224+17*n(5*u,7*v)+11*r()+4*Math.cos(v*820)+4*Math.sin(u*690)-51*Math.pow(Math.abs(Math.sin(3.142*(v+.17*n(6*u,2*v)))),18);
  return [l,l,l];
 });weave.colorSpace=T.NoColorSpace;
 const jackets=new Map();
 function cloth(color,puff=false){
   const key=color+'-'+puff;
   if(!jackets.has(key))jackets.set(key,new T.MeshStandardMaterial({color,map:weave,roughness:puff?.35:.77,bumpMap:weave,bumpScale:puff?.009:.003}));
   return jackets.get(key);
 }
 function faceMap(state,granny){
  return draw('expression'+state+granny,512,354,(a,w,h)=>{
   a.lineCap='round';a.strokeStyle=a.fillStyle='#130f16';a.lineWidth=7;
   function stroke(x,y,b,c,d,e){a.beginPath();a.moveTo(x,y);a.quadraticCurveTo(b,c,d,e);a.stroke()}
   function ellipse(x,y,w,h,f=false){a.beginPath();a.ellipse(x,y,w,h,0,0,P*2);f?a.fill():a.stroke()}
   for(const s of [-1,1]){
    const x=256+s*(granny?78:88),y=granny?165:141;
    if(state==='blink'||state==='sleep'||state==='laugh')stroke(x-46,y+7,x,y+(state==='sleep'?35:-38),x+46,y+7);
    else{
     const rx=granny?39:state==='angry'?59:62,ry=granny?36:state==='angry'?46:state==='shock'?78:61;
     if(!granny){a.fillStyle='#eeeef0';ellipse(x,y,rx,ry,true);a.fillStyle='#100e15'}
     ellipse(x,y,rx,ry);ellipse(x-s*4,y+(granny?6:2),granny?7:10,granny?8:11,true);
     a.fillStyle='#fefefe';ellipse(x-s*4-2,y+(granny?4:-1),3,3,true);a.fillStyle='#100e15';
     if(granny){
      a.lineWidth=8;ellipse(x,y,59,54);
      stroke(x+58*s,y-7,x+103*s,y-22,x+160*s,y-26);
      if(s>0)stroke(237,y-8,256,y-20,275,y-8);
      a.fillStyle='rgba(171,213,227,.36)';ellipse(x,y,54,49,true);
      a.fillStyle='rgba(255,255,255,.7)';ellipse(x-23,y-19,14,9,true);
      a.fillStyle='#100e15';
     }
    }
    a.lineWidth=11;
    if(['angry','sad','shock','shout'].includes(state)){
      const z=state==='angry'?-1:1;
      const h=granny?78:45;
      stroke(x-66*s,h-z*19,x+6*s,h-6,x+68*s,h+23*z);
    }a.lineWidth=8;
   }
   if(state==='shout'||state==='laugh'){
     if(state==='laugh'){
       a.beginPath();a.moveTo(210,221);a.quadraticCurveTo(254,228,256,251);a.quadraticCurveTo(270,228,302,221);
       a.quadraticCurveTo(297,297,256,313);a.quadraticCurveTo(215,300,210,221);a.fill();
     }else{
       a.beginPath();a.ellipse(256,276,56,51,0,0,P*2);a.fill();a.fillStyle='#cb646d';ellipse(256,300,34,14,true);
     }
   }else if(state==='shock')ellipse(256,278,22,27,true);
   else stroke(224,274,256,274+(state==='happy'?39:state==='sad' ||state==='angry'?-20:4),288,274);
  });
 }
 function bibFace(number){
  return new T.MeshStandardMaterial({map:draw('bib'+number,384,304,(a,w,h)=>{
    a.fillStyle='#fafafa';a.fillRect(0,0,w,h);a.fillStyle='#c31f29';a.fillRect(0,0,w,69);
    a.fillStyle='#fff';a.textAlign='center';a.font='900 24px Arial';a.fillText('WINTER RACE',w/2,46);
    a.fillStyle='#18181d';a.font='900 129px Arial';a.fillText(String(number),w/2,222);
    for(const x of [11,w-11])for(const y of [12,h-14]){a.beginPath();a.arc(x,y,5,0,6.29);a.fill()}
  }),side:T.DoubleSide});
 }
 return function actor(parent,style,x,y,z,yaw=0,scale=1,bib=null){
  const hero=style==='hero',sis=style==='sister',gram=style==='grandma',lead=hero||sis||gram;
  const i=Number.isFinite(style)?Math.abs(style)%16:3, white=0xfffdfa,red=0xd61f28,black=0x151621;
  const tone=hero?white:sis?0xffefde:gram?0xfff2df:skin[i%6];
  const shirt=hero?0x548be0:sis?red:gram?0x373541:colors[i],pant=sis?red:gram?0x46454d:fabric[i%4],coat=cloth(shirt,true);
  const root=group(parent,x,y,z);root.scale.setScalar(scale);root.rotation.y=yaw;
  root.name='Athlete_'+style+'_'+parent.children.length;
  const body=group(root,0,.74,0),head=group(body,0,.983,0),left=group(body,.529,.565,0),right=group(body,-.529,.565,0),legL=group(root,.179,.74,0),legR=group(root,-.179,.74,0);
  const named={body,head,left,right,legL,legR};for(const [name,node] of Object.entries(named))node.name=root.name+'_'+name;
  function bevel(g,c,x,y,z,w,h,d,rad=.021){
   if(!lead)return box(g,c,x,y,z,w,h,d);
   const key=[w,h,d,rad].join();if(!shapes.has(key))shapes.set(key,new RoundedBoxGeometry(w,h,d,2,rad));
   return make(g,shapes.get(key),c,x,y,z);
  }
  const torso=group(body);
  bevel(torso,coat,0,.354,0,.707,.705,.369,.023);
  box(torso,hero?white:0x42404c,0,.343,.189,hero?.315:.011,.663,.014);
  if(hero){
   for(const s of [-1,1]){
    box(torso,0x16294a,s*.178,.353,.204,.022,.7,.02);
    box(torso,0x294171,s*.246,.21,.198,.151,.014,.021,0,0,.29*s);
    for(const dy of [.014,.063])box(torso,0x1e3561,s*.261,dy,.193,.17,.027,.018);
   }
   bevel(torso,0x355893,0,.624,-.203,.681,.18,.163,.045);
  }
  if(hero||(!lead&&i%3===1)){
   const wool=cloth(hero?0xe9b451:colors[(i+4)%16]);
   const wrap=make(torso,new T.TorusGeometry(.315,.073,9,39),wool,0,.712,0,1,.92,1.36,P/2);
   bevel(torso,wool,.23,.498,.232,.145,.386,.087,.032).rotation.z=.11;
   const tail=group(body,-.23,.67,-.264);
   bevel(tail,wool,0,-.284,0,.125,.575,.066);
   tail.rotation.x=.32;body.userData.tail=tail;
  }
  if(sis){
   bevel(torso,white,0,.622,.197,.704,.127,.035,.011);
   bevel(torso,cloth(red),0,.701,0,.533,.097,.39);
   for(const d of [-1,1])box(torso,0x790e21,d*.317,.249,.185,.014,.362,.012);
  }
  if(gram){
   for(let s of [-1,1])box(torso,cloth(0x307055),s*.188,.54,.241,.533,.198,.05,0,0,s*.53);
   bevel(torso,cloth(0x39845d),0,.605,0,1.35,.229,.49,.066);
   for(const y of [.25,.425])ball(torso,0xc58737,0,y,.28,.076,.076,.037);
  }
  const feet=[];
  for(const s of [-1,1]){
   const arm=s>0?left:right,leg=s>0?legL:legR;
   bevel(arm,coat,0,-.24,0,.353,.719,.36,.032);
   const glove=gram?cloth(0xad5f68):sis?black:hero?white:i%4===2?tone:colors[(i+7)%16];
   bevel(arm,glove,0,-.57,0,.357,.189,.367,.035);
   for(let j=0;j<2;j++)box(arm,hero?0x233f70:shirt,0,-.446+.045*j,0,.357,.024,.367);
   if(!lead){
    for(let i=0;i<4;i++)box(arm,new T.Color(shirt).multiplyScalar(.75).getHex(),0,-.338+i*.118,0,.356,.011,.366);
   }
   if(gram)bevel(arm,0x347850,0,-.003,0,.379,.321,.399,.05);
   bevel(leg,cloth(pant),0,-.302,0,.35,.6,.361);
   if(hero){
    bevel(leg,white,0,-.465,0,.35,.26,.365);
    for(const x of [.122,.15])box(leg,white,x*s,-.16,.182,.011,.305,.009);
   }
   const boot=hero?0x96598c:gram?0xdcd4bc:0x1a1c26;
   bevel(leg,boot,0,-.609,.01,.351,.135,.398);
   if(hero)ball(leg,0x884782,0,-.608,.186,.282,.091,.049);
   if(sis)for(let j=0;j<2;j++)box(leg,white,0,-.531-j*.026,.203,.125,.011,.009,0,0,j?.18:-.18);
   box(leg,gram?0xf1e7d4:0x212330,0,-.679,.01,.348,.029,.398);
   box(leg,0x828b9c,0,-.716,0,.024,.048,.415);
   feet.push(leg);
  }
  if(bib!=null){
   const mat=bibFace(bib);
   for(const s of [-1,1]){
    const panel=make(torso,new T.PlaneGeometry(sis?.451:.56,sis?.336:.431),mat,0,.346,s*(sis?.222:s>0?.292:.316));
    panel.rotation.y=s===1?0:P;
   }
  }
  batch(torso);
  if(!shapes.has('head'))shapes.set('head',new T.LatheGeometry([[.001,-.288],[.224,-.288],[.254,-.28],[.277,-.246],[.286,-.203],[.286,.216],[.274,.254],[.238,.286],[.001,.29]].map(v=>new T.Vector2(...v)),36));
  const scaleXZ=lead?.946:1;
  make(head,shapes.get('head'),tone,0,0,0,scaleXZ,.977,scaleXZ);
  const decal=make(head,new T.CylinderGeometry(.2874,.2874,.394,32,1,true,-.986,1.972),new T.MeshBasicMaterial({map:faceMap('neutral',gram),alphaTest:.34}),0,-.002,0);
  decal.scale.set(scaleXZ,.954,scaleXZ);decal.castShadow=false;
  let expression='neutral';function face(s){if(expression!==s){decal.material.map=faceMap(s,gram);expression=s}}
  if(sis||gram||!lead){
   const cap=gram?0x994151:sis?0xf1ddd3:colors[(i+9)%16],hair=sis?0x361c1c:gram?0xa6a5a6:0x512f24;
   ball(head,hair,0,.026,-.148,.636,.635,.389);
   for(const s of [-1,1])ball(head,hair,s*.256,.049,-.014,.092,.451,.204);
   if(sis)for(const s of [-1,1]){
    bevel(head,hair,s*.166,-.089,-.243,.242,.449,.178,.076);
    for(let i=0;i<6;i++)ball(head,hair,s*(.184+.033*Math.cos(i*P)),-.166-i*.064,-.309-.023*i,.132-.009*i,.106,.106);
    bevel(head,cloth(red),s*.186,-.533,-.421,.115,.041,.078,.015);
   }
   make(head,new T.CylinderGeometry(.303,.329,.15,28),cloth(cap),0,.238,0);
   if(sis||gram){
    ball(head,cloth(cap),0,.291,0,.605,gram?.237:.093,.604);
    const thread=cloth(gram?0xb4777d:0xd3beb5);
    for(let j=0;j<3;j++)make(head,new T.TorusGeometry(.328-.007*j,.003,4,36),thread,0,.173+j*.042,0,1,1,1,P/2);
   }
   if(sis)make(head,new T.CylinderGeometry(.33,.331,.034,32),red,0,.19,0);
   else if(!gram&&i%3===0)ball(head,white,0,.349,0,.148,.132,.148);
  }
  // Alternating loaded edges and a lifted recovery blade.
  function skate(t,rate=1){
   const f=t*rate*5.82,cycle=Math.sin(f);
   body.rotation.z=-.098*cycle;body.rotation.x=.187+.054*Math.cos(2*f);
   body.rotation.y=-.136*cycle;head.rotation.x=-.133;head.rotation.y=.083*cycle;
   for(const s of [-1,1]){
    const leg=s>0?legL:legR,arm=s>0?left:right;
    const lift=Math.max(0,s*cycle);
    leg.rotation.set(.67*lift,.16*s,s*.405*lift);
    leg.position.y=.74+.122*lift;
    arm.rotation.set(s*cycle*.88-.22,0,s*(.46+.2*lift));
   }
   if(body.userData.tail)body.userData.tail.rotation.x=.72+.28*Math.cos(f);
  }
  return {root,...named,face,skate,walk:skate,feet};
 };
}

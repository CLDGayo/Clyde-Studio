// Procedural, Y-up cliff street. All measured offsets are relative to the rail.
// Change the lift spacing, rock height and seed to adapt the same topology.
import {coastBackdrop} from './littoral_detail.mjs';
import {field,patch,randomStream,paintedMap,sceneryBatch,mesh,ease} from './landscape.mjs';

export function coastalEscarpment(T,parent,{height=39,spacing=19,first=-10.8,seed=888,works=true,water=true,
    night=true,origin=[0,0,0],prefix='Quay'}={}){
 if(![height,spacing,first,seed,...origin].every(Number.isFinite)||height<8||height>100||spacing<8||origin.length!==3)throw Error('Invalid coastal scale');
 const root=new T.Group();parent.add(root);root.position.fromArray(origin);root.name=prefix;
 const n=field(seed),r=randomStream(seed),p=Math.PI;
 const col=h=>new T.Color(h);
 const material=(name,props)=>{const m=new T.MeshStandardMaterial(props);m.name=prefix+name;return m};
 function panel(label,geometry,mat,cast=true){
   const m=mesh(T,root,prefix+label,geometry,mat);m.receiveShadow=true;m.castShadow=cast;return m;
 }
 const rock=paintedMap(T,1024,1024,(u,v)=>{
  const q=n(24*u,9*v),w=v+.008*q+.019*n(5*u,3*v);
  const layer=n(3*u,128*w),grain=n(540*u,370*v);
  const seam=Math.pow(1-Math.abs(Math.sin(95*w+q*.48)),4),split=ease(1-60*Math.abs(n(u*14+w,6*v)-.5));
  const b=164+55*layer+23*q+40*grain-46*seam-41*split+22*(r()-.5);
  return [b,b-5,b-10];
 });
 const surf=material('FossilRock',{map:rock,bumpMap:rock,bumpScale:.058,side:T.DoubleSide,vertexColors:true,roughness:.74});
 coastBackdrop(T,root,{height,seed:seed+1});
 // Smooth bays alternate with sharp undercuts. At ladders recess the face
 // to leave a clear climbing corridor for the entire height of the rock.
 const heightX=(z,d)=>{
  const a=Math.max(d,0),phase=(z-first)/spacing;
  const margin=ease((Math.abs(phase-Math.round(phase))*spacing-1.4)/2.5);
  const b=1.18+5.4*a/height;
  const shift=n(z*.12,a*.047),strata=.13*Math.cos(a*2.43+shift)+.26*Math.sin(a*.91+shift)+.66*n(z*.24,a*.88)+.171*n(z*1.79,a*1.67);
  const fault=Math.sin(z*.263+.36)+.61*Math.cos(z*.74-1.24)+.32*n(.88*z,.27*a);
  return -b-margin*(strata+.28+fault*.75)*ease(a/1.12)-ease((-z-234)/130)*23;
 };
 function wall(start,end,steps,levels,label){
   const g=patch(T,steps,levels,(u,v)=>{
    const z=start+u*(end-start),d=v*(height+1.37),x=heightX(z,d);
    const a=n(.36*z+.14*d,.093*d),b=n(.068*z,1.04*d+.34*a);
    const c=col(0xb49170).lerp(col(0xfce0bd),.26+.58*n(.054*z,d*.27+.55*a))
     .lerp(col(0xb59a79),.38*(Math.sin(.91*d+.17*a)+1)*.5)
     .lerp(col(0x738341),ease(1-d/2+a*.36))
     .multiplyScalar(.69+.29*a+.43*b-.18*ease((d-height+3)*.8));
    return [x,-d,z,c,z/26,d/17];
   });panel(label,g,surf);
 }
 wall(60,-190,733,130,'Cliff');wall(-190,-490,216,64,'Headland');
 const turf=paintedMap(T,512,512,(u,v)=>{
   const m=47*r()+37*n(18*u,16*v)+28*n(5*u,5*v);return [68+m,89+m,42+m*.71];
 });
 panel('Lip',patch(T,520,10,(u,v)=>{
   const z=60-u*550;return [v*heightX(z,0),.001+v*.018*n(z*9,v*3),z,undefined,z/3.5,v*.66];
 }),material('Sod',{map:turf,side:T.DoubleSide}));
 // Irregular Voronoi flagstones and a finer aggregate field share metric UVs.
 const floor=paintedMap(T,1024,1024,(u,v)=>{
   const x=u*8+.26*n(19*u,13*v)+.055*n(140*u,170*v),y=v*8+.31*n(16*u,19*v)+.05*n(124*u,149*v);
   let d=9,e=10,cell=0;
   const ix=Math.floor(x),iy=Math.floor(y);
   for(let i=ix-1;i<=ix+1;i++)for(let j=iy-1;j<=iy+1;j++){
    const xx=i&7,yy=j&7,a=i+.07+.86*n(xx,yy),b=j+.07+.86*n(xx+50,yy+10),k=(a-x)**2+(b-y)**2;
    if(k<d){e=d;d=k;cell=n(xx+42,yy+7)}else e=Math.min(k,e);
   }
   const edge=e-d,b=119+cell*19+n(20*u,v*19)*19+n(68*u,v*88)*20+r()*19+(edge<.011?-17:edge<.037?18:0);
   return [b+1,b+1,b];
 });
 panel('Promenade',patch(T,1,1,(u,v)=>[7*u,-.001,60-360*v,undefined,u,360*v/7]),material('Flagstones',{map:floor,bumpMap:floor,bumpScale:.012,roughness:.72}),false);
 panel('Hinterland',patch(T,60,30,(u,v)=>[heightX(-300-190*v,0)+u*310,-.02,-300-190*v,undefined,u*18,v*20]),material('Meadow',{map:turf,side:T.DoubleSide}));
 const kit=sceneryBatch(T,root,prefix+'Iron'),glow=sceneryBatch(T,root,prefix+'Glow',{emissive:0xffdb91,emissiveIntensity:night?2.7:.85});
 const cube=new T.BoxGeometry(),pole=new T.CylinderGeometry(.5,.5,1,9),bulb=new T.SphereGeometry(.5,9,6);
 const block=(...args)=>kit.place(cube,...args),post=(c,x,y,z,s,h)=>kit.place(pole,c,x,y,z,s,h,s);
 const cream=0xf5f3e7,bronze=0x372620,wood=0x885436;
 const rope=0x967451;
 const lights=[];
 function lantern(x,y,z,near=false){
   post(bronze,x,y+.023,z,.202,.046);
   glow.place(pole,0xffdda5,x,y+.166,z,.144,.255,.144);
   post(0x392d27,x,y+.303,z,.188,.055);
   for(const s of [-1,1])block(bronze,x+s*.077,y+.16,z,.012,.297,.016);
   if(near){
    kit.place(new T.TorusGeometry(.067,.007,4,14),bronze,x,y+.38,z,1,1,1);
    kit.place(new T.ConeGeometry(.118,.107,10),bronze,x,y+.354,z,1,1,1);
    const lamp=new T.PointLight(0xff8e46,1.56,2.55,1.86);lamp.name=prefix+'Practical'+lights.length;lamp.position.set(x,y+.219,z+.14);root.add(lamp);lights.push(lamp);
   }
 }
 if(works){
   lantern(1.32,0,-3.95,true);lantern(1.27,0,-7.25,true);lantern(5.5,0,-5.7,true);
 }
 // Rails have openings at the actual access points. Each gantry has its own
 // working line and staggered landing lights from the cap to the water.
 const anchors=[];
 const ladderX=d=>-1.89-5.4*Math.max(d,0)/height;
 for(let bay=-3;bay<15;bay++){
  const z=first-spacing*bay,close=bay>=-1&&bay<6;
  const spans=Math.round((spacing-1.6)/2.9),length=(spacing-1.6)/spans;
  for(let j=0;j<=spans;j++){
    const zz=z+.8+j*length;
    block(0xcdbda7,0,.585,zz,.244,1.17,.244);block(0xe2d7c7,0,1.206,zz,.331,.089,.331);
    if(j===spans)continue;
    for(const y of [.115,1.04])block(cream,0,y,zz+length/2,.071,.066,length);
    for(let s=1;s<(close?19:10);s++)block(cream,0,.577,zz+length*s/(close?19:10),.021,.913,.029);
  }
  if(bay<0||bay>10)continue;
  anchors.push({z,top:ladderX(0),foot:ladderX(height)});
  if(works){
   block(wood,.21,1.58,z,.196,3.16,.181);block(0x64402c,-.486,3.14,z,1.617,.164,.145);
   block(wood,-.03,2.75,z,.095,.82,.115,0,0,-.76);
   kit.place(pole,0x241c1e,-1.2,3.04,z,.26,.12,.26,p/2,0,0);
   block(rope,-1.2,1.4,z,.019,3.3,.022);
   block(0x3e2c2a,.447,2.792,z,.248,.503,.228);
   glow.place(cube,0xfff6d3,.447,2.795,z+.014,.195,.369,.234);
  }
  for(const s of [-1,1]){
    const angle=Math.atan(5.4/height),length=Math.hypot(5.4,height);
    block(bay%2?0x483931:0x828f92,ladderX(height/2),-height/2,z+s*.632,.089,length+.3,.083,0,0,-angle);
    block(works?0xb42f25:0xb1b8bb,-.047,.649,z+s*.617,.119,1.29,.115);
    kit.place(bulb,works?0xb31d1d:0x56748d,-.047,1.36,z+s*.617,.203,.198,.203);
    block(0x805837,-.916,.028,z+s*.632,1.996,.096,.084);
  }
  for(let d=.18;d<=height;d+=close?.36:.585)block(works?0xbb9166:0x96a0a6,ladderX(d),-d,z,.104,.077,1.31);
  for(let j=0;j<7;j++)block(0x936541,-.16-j*.268,.014,z,.253,.051,1.21);
  for(let i=1;i*6<height;i++){
   const d=i*6,x=ladderX(d);
   block(0x453126,x,-d-.077,z-.876,1.24,.145,.615);
   block(0x2c2c2a,x-.5,-d+.58,z-1.03,.057,1.18,.058);
   if(night)lantern(x-.5,-d+1.15,z-1.03);
  }
 }
 const hardware=kit.flush();hardware.castShadow=hardware.receiveShadow=true;
 if(lights.length||works||night)glow.flush();
 if(water){
   const ripples=paintedMap(T,512,512,(u,v)=>{const a=163+28*n(12*u,42*v)+32*n(33*u,140*v)+29*r();return [a,a+7,a+13]});
   const ocean=patch(T,164,190,(u,v)=>{
     const x=2-820*u*u,z=510-v*1050,ds=Math.max(0,heightX(z,height)-x);
     const k=n(x*.3,z*.26),edge=ease(1-ds/12);
     const c=col(night?0x074c5b:0x136e88).lerp(col(night?0x707e88:0x7aaba6),ease(v*1.71+u*.1-.31)).lerp(col(0xb09975),edge*(.64*k+.21));
     return [x,-height+.067*Math.sin(.81*z+3*x)+.074*k,z,c,x/25,z/25];
   });
   panel('Water',ocean,material('Sound',{map:ripples,bumpMap:ripples,bumpScale:.043,vertexColors:true,roughness:.29,metalness:.18,side:T.DoubleSide}),false);
 }
 return {root,anchors,heightX,ladderX,lights};
}

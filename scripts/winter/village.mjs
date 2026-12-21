// Hillside fishing settlement. The local waterline runs along X, land extends into -Z.
// Snow, contrasting eaves, recessed glazing and trim are separate editable instances.
export function stream(seed){
 let a=seed>>>0;return ()=>((a=(Math.imul(1664525,a)+1013904223)>>>0)/4294967296);
}
export function surface(T,kind){
 const c=document.createElement('canvas'),s=512,r=stream(709);
 c.width=c.height=s;const g=c.getContext('2d');const buf=g.createImageData(s,s);
 const hash=Float32Array.from({length:65536},()=>r()-.5);
 const n=(x,y,m)=>{
  const a=Math.floor(x),b=Math.floor(y),u=x-a,v=y-b;
  const p=(i,j)=>hash[(i%m)+256*(j%m)];
  return (p(a,b)*(1-u)+p(a+1,b)*u)*(1-v)+(p(a,b+1)*(1-u)+p(a+1,b+1)*u)*v;
 };
 for(let j=0;j<s;j++)for(let i=0;i<s;i++){
  const u=i/s,v=j/s,a=n(8*u,8*v,8),b=n(64*u,64*v,64);
  const f=kind==='snow'?228+26*a+19*b+r()*22:
    187+45*a+24*b+r()*32+27*Math.sin(357*u+4*Math.cos(v*6.28)+5*b+7*a);
  const p=4*(j*s+i);buf.data.set([f,f,f,255],p)
 }
 g.putImageData(buf,0,0);
 const t=new T.CanvasTexture(c);t.colorSpace=T.SRGBColorSpace;t.wrapS=t.wrapT=T.RepeatWrapping;t.anisotropy=4;return t;
}
export function village(T,scene,{origin=[0,0,0],night=false,seed=24,rows=6,columns=19,heading=0,bakery=true}={}){
 if(!Number.isInteger(rows)||rows<1||rows>16||!Number.isInteger(columns)||columns<3||columns>47||!Array.isArray(origin)||origin.length!==3||![...origin,seed,heading].every(Number.isFinite))throw Error('Invalid village placement');
 const s=new T.Group();s.name='FishingVillage';scene.add(s);s.position.fromArray(origin);s.rotation.y=heading;
 const r=stream(seed),snow=0xf9fcff,cream=0xf6f3ee,timber=0x503e33,dark=0x333744;
 const colors=[0x8d3437,0x647b69,0xd9bc83,0x7b8ca6,0xf3edd7,0x407965,0x9d905a,0x8c8e93,0x4f728a];
 const pick=arr=>arr[Math.floor(r()*arr.length)];
 const cube=new T.BoxGeometry(),cone=new T.ConeGeometry(.5,1,7),drift=new T.IcosahedronGeometry(.5,1);
 const gable=new T.ConeGeometry(.58,1,4);gable.rotateY(Math.PI/4);
 const mats={
   siding:new T.MeshStandardMaterial({map:surface(T,'wood'),roughness:.88}),trim:new T.MeshStandardMaterial({roughness:.77}),
   glazing:new T.MeshStandardMaterial({color:night?0x292e37:0x45566d,metalness:.24,roughness:.22}),
   glow:new T.MeshBasicMaterial({color:0xffe4b0}),
   ice:new T.MeshStandardMaterial({roughness:.65}),
   snow:new T.MeshStandardMaterial({map:surface(T,'snow'),roughness:.85})
 };
 const bins=new Map(),temp=new T.Object3D();
 function set(type,color,x,y,z,a,b,c,pitch=0,yaw=0,roll=0,geo=cube){
  const key=type+geo.id;
  if(!bins.has(key))bins.set(key,{type,geo,records:[]});
  temp.position.set(x,y,z);temp.scale.set(a,b,c);temp.rotation.set(pitch,yaw,roll,'YXZ');temp.updateMatrix();
  bins.get(key).records.push([temp.matrix.clone(),new T.Color(color)]);
 }
 const plank=(...args)=>set('trim',...args);
 const snowbank=(x,y,z,w,h,d)=>set('ice',snow,x,y,z,w,h,d,0,0,0,drift);
 const w=columns*13+32;
 const stats={houses:0,windows:0,trees:0,draws:0};
 // Flat quay with a recessed stone breakwater.
 set('snow',snow,0,.198,-5.12,w,.325,10.36);
 plank(0xa4adba,0,.04,0,w,.18,.26);
 for(let i=-w/2;i<w/2;i+=1+r()*3)snowbank(i,.185,-.08,4+r()*3,.22+r()*.14,.56+r()*.8);
 set('snow',0xe3e7ec,0,.371,-7,w,.035,3.75);
 for(let x=-w*.49;x<w*.49;x+=3.8)snowbank(x,.44,-9.35,3.8,.68,1.7);
 const roof=(x,y,z,width,depth,ang,along=false)=>{
   const dy=Math.sin(ang)*width*.25/Math.cos(ang),L=width*.5/Math.cos(ang);
   for(const side of [-1,1]){
    for(const [type,color,b,t] of [['trim',timber,-.05,.16],['ice',snow,.165,.32]]){
     set(type,color,x+(along?0:side*width*.25),y+dy+b,z+(along?side*width*.25:0),along?depth:L+.085,t,along?L+.085:depth,along?side*ang:0,0,along?0:-side*ang)
    }
   }
 };
 function house(x,y,z,row,index){
   const shop=bakery&&row===0&&index===0;
   const two=shop||r()<.41,height=two?6.07:3.42,width=shop?10.3:6.7+r()*2.55,depth=6.4+r()*2.27;
   const col=shop?0xafb5b6:pick(colors),win=shop?5:3,along=shop||r()<.5;
   const front=z+depth*.5,ang=along?.52:.81;
   set('siding',col,x,y+height/2,z,width,height,depth);
   plank(0x7d756e,x,y+.18,z,width+.22,.39,depth+.25);
   roof(x,y+height,z,(along?depth:width)+1.17,(along?width:depth)+.88,ang,along);
   // Fill each gable with stacked wooden courses to keep the façade solid.
   const span=along?depth:width,level=span*.5*Math.tan(ang),N=row>1?4:13;
   for(let j=0;j<N;j++){
     const run=span*(1-j/N);
     set('siding',col,x,y+height+level*(j+.5)/N,z,along?width:run,level/N+.065,along?run:depth);
   }
   plank(0x795b52,x+width*.28,y+height+.76,z-1.52,.66,3.3,.71);
   for(const side of [-1,1]){
    plank(cream,x+side*width*.49,y+height*.5,z,.19,height+.1,depth+.09);
    plank(cream,x+side*(width/2-.13),y+height*.5,front,.28,height+.1,.15)
   }
   if(row<2)for(let j=1;j<height/.242;j++)plank(new T.Color(col).multiplyScalar(.61),x,y+j*.242,front+.005,width-.47,.018,.021);
   const window=(cx,cy,cz,small=1,side=false)=>{
     const b=side?.13:1.24*small,d=side?1.24*small:.13;
     plank(cream,cx,cy,cz,b+.29,1.71*small,d+.29);
     const xx=side?.18:0,zz=side?0:.18;
     set(night&&r()<.49?'glow':'glazing',0xffffff,cx+xx,cy,cz+zz,b,1.37*small,d);
     if(row<3){
      plank(cream,cx+xx*1.52,cy,cz+zz*1.52,.045,1.42*small,.045);
      for(const h of [-.19,.23])plank(cream,cx+xx*1.52,cy+h*small,cz+zz*1.52,b,.044,d);
      plank(snow,cx+xx*.9,cy-.79*small,cz+zz*.9,b+.3,.12,d+.36);
     }
     stats.windows++;
   };
   for(let j=0;j<win;j++){
    const dx=(j-(win-1)/2)*(width-.56)/win;
    if(dx)window(x+dx,y+1.74,front);
    if(two)window(x+dx,y+4.56,front);
   }
   if(!along)for(const d of [-1,1])window(x+d*.82,y+height+1.08,front,.68);
   for(let j=-1;j<2;j+=2)window(x+width/2,y+1.76,z+j*1.51,.82,true);
   plank(cream,x,y+1.44,front+.14,1.58,2.83,.18);
   plank(shop?0x3e5867:pick(colors),x,y+1.42,front+.248,1.3,2.48,.11);
   set(night?'glow':'glazing',0xffffff,x,y+2.08,front+.33,1.04,.76,.06);
   if(row<3){
    roof(x,y+2.79,front+.59,2.02,1.68,.49);
    for(const d of [-1,1])plank(cream,x+d*.83,y+1.38,front+.92,.122,2.78,.121);
    for(let i=0;i<3;i++)plank(0xc1c2c6,x,y+.07+i*.103,front+1.11-i*.36,2.33,.176,1.49);
    set(night?'glow':'trim',0xe9cf99,x+.97,y+2.35,front+.31,.18,.32,.25);
   }
   if(shop)plank(0x273e33,x-2.87,y+3.12,front+.18,3.14,.49,.16);
   stats.houses++;
 }
 for(let row=0;row<rows;row++){
  const y=3+row*2.92,z=-23-15*row;
  set('snow',snow,0,y-2.3,z,w,4.6,15.15);
  set('ice',snow,0,y-1.64,z+10,w,1,7.6,.408);
  for(let j=-Math.floor(columns/2);j<=Math.floor(columns/2);j++){
   const x=j*13+(row%2?-5.9:0)+(j?2*r()-1:0);
   if(r()>.129||row<1)house(x,y,z+r()*2,row,j);
   if(row<3&&j%3===-1){
    for(let i=0;i<15;i++)plank(0xb9bec9,x+6.5,y-2.71+i*.193,z+13.05-i*.43,2,.18,.47);
    for(const d of [-1,1])plank(dark,x+6.5+d*1.03,y-.62,z+10.08,.067,.075,7.3,.414);
   }
  }
 }
 for(let i=0;i<columns*rows*3;i++){
  const row=Math.floor(r()*rows),y=3+row*2.92,z=-23-15*row+(r()-.5)*9;
  const x=13*(Math.floor(r()*columns)-Math.floor(columns/2))+(row%2?-5.9:0)+6.32;
  const h=2+r()*6.8;
  for(let j=0;j<5;j++){
   const d=(1-j*.16)*h*.395,base=y+h*(.31+.137*j);
   set('ice',0x234436,x,base,z,d,h*.53,d,0,0,0,cone);
   set('ice',snow,x,base+h*.058,z,d*.9,h*.47,d*.9,0,j*.56,0,cone);
  }
  stats.trees++;
 }
 // An elevated timber bell tower breaks the repeated roofline.
 if(rows>=5){
  const z=-23-15*(rows-1),y=3+(rows-1)*2.92,x=-14;
  set('siding',cream,x,y+8,z,4.25,16,4.25);
  plank(dark,x,y+14.96,z,4.66,.24,4.66);
  for(let j=-1;j<=1;j++)set('glazing',0x414853,x+j*.86,y+13.34,z+2.14,.46,2.24,.07);
  set('trim',0x364557,x,y+21,z,7.1,10.8,7.1,0,.7854,0,gable);
  plank(0xc3aa77,x,y+27.2,z,.11,2.41,.11);
  plank(0xc3aa77,x,y+27.5,z,1.16,.1,.1);
 }
 // Low lamps and festoon lighting form the horizontal waterfront anchor.
 for(let i=-7;i<=7;i++){
   const x=16*i+9;
   plank(dark,x,2.23,-6.7,.092,3.72,.092);
   plank(dark,x,4.52,-6.7,.41,.13,.41);
   set(night?'glow':'trim',0xffecd6,x,4.23,-6.7,.26,.48,.26);
   if(night)for(let j=0;j<19;j++)set('glow',0xffedc8,x+16*j/19,3.89-.62*Math.sin(Math.PI*j/19),-6.69,.075,.085,.075);
 }
 for(const {type,geo,records} of bins.values()){
  const obj=new T.InstancedMesh(geo,mats[type],records.length);obj.name='Village_'+type;
  records.forEach(([m,c],i)=>{obj.setMatrixAt(i,m);obj.setColorAt(i,c)});
  obj.castShadow=type!=='glow';obj.receiveShadow=true;s.add(obj);stats.draws++;
 }
 return {root:s,stats};
}

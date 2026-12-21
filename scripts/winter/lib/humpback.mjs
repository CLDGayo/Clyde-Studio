import {field,patch,randomStream,paintedMap,mesh,ease} from './landscape.mjs';
const P=Math.PI,S=Math.sin,C=Math.cos;
export function humpbacks(k){
 const {T,ball,group}=k;
 let form;const fieldIris=field(33);
 function build(){
  const n=field(993),r=randomStream(324);
  const tex=paintedMap(T,768,512,(u,v)=>{
    const scars=Math.pow(Math.max(0.,1-Math.abs(n(u*109,v*16)-.51)*27),3);
    const b=129+58*n(u*18,v*9)+35*n(u*110,v*64)+15*r()+29*scars;
    return [b,b+8,b+17];
  });
  const skin=new T.MeshStandardMaterial({color:0x253544,map:tex,roughness:.285,side:T.DoubleSide});
  const g=patch(T,64,80,(u,v)=>{
    const a=u*2*P,z=-9+18*v;
    const girth=(.34+1.77*ease(v*1.96))*Math.pow(Math.max(.00001,1-Math.pow(Math.abs(v-.5)*2,7)),.35);
    const ribs=S(92*a)*.014*ease(v*3-1)*ease(-C(a)*3);
    const w=(girth+ribs)*(1+.03*n(18*u,11*v));
    const belly=ease((-C(a)-.15)*1.45)*ease((v-.06)*3);
    const c=new T.Color(0x122735).lerp(new T.Color(0xc0dce4),belly);
    c.lerp(new T.Color(0x8cb7c8),.16*ease((n(8*u,15*v)-.63)*4.1));
    c.multiplyScalar(.65+.52*n(u*13,v*18)+.27*belly*C(a*31)+.22*n(u*77,v*71));
    return [w*S(a),w*C(a)*.886-.1,z,c,u,v];
  });
  const fin=patch(T,24,26,(u,v)=>{const a=2*u*P,w=Math.pow(S(P*v),.49);
    return [1.41+4.84*v,.159*w*S(a)-.83*v,.94-2.8*v+C(a)*w*(.55+.07*S(v*57))];
  });
  const fluke=patch(T,28,17,(u,v)=>[3.35*v,.085*S(2*P*u)*(1-v)-.02*v,-7.84-v*1.51+C(2*P*u)*(.86+.51*S(v*P))*(1-v**3)]);
  return {g,skin,fin,fluke,white:new T.MeshStandardMaterial({color:0x8ad6e2,roughness:.37,side:T.DoubleSide}),coat:new T.MeshStandardMaterial({vertexColors:true,map:tex,bumpMap:tex,bumpScale:.022,roughness:.32,side:T.DoubleSide})};
 }
 return function whale(parent,x,y,z,yaw=0,scale=1,detail=true){
  if(!form)form=build();
  const {g,skin,fin,fluke,white,coat}=form;
  const root=group(parent,x,y,z);root.name='Humpback_'+parent.children.length;root.rotation.y=yaw;root.scale.setScalar(scale);
  const body=group(root);mesh(T,body,'Pleated skin',g,coat);
  if(detail){
   const dorsal=new T.Mesh(new T.ConeGeometry(.49,.82,12),skin);dorsal.scale.x=.39;dorsal.rotation.x=-.41;dorsal.position.set(0,.95,-4.37);body.add(dorsal);
   const mouth=[];
   for(let j=0;j<=36;j++){const t=j/36,w=1.96*Math.cos(P*t);mouth.push(new T.Vector3(w,-.12+.04*S(P*t),3.19+5.68*Math.sin(P*t)**.5))}
   const seam=new T.Mesh(new T.TubeGeometry(new T.CatmullRomCurve3(mouth),60,.044,6),new T.MeshStandardMaterial({color:0x062532}));body.add(seam);
  }
  const fins=[],flukes=[],eyes=[];
  for(const s of [-1,1]){
    const f=mesh(T,body,'Flipper'+s,fin,white),tail=mesh(T,body,'Tail'+s,fluke,skin);
    f.scale.x=s;tail.scale.x=s;fins.push(f);flukes.push(tail);
    if(!detail)continue;
    for(let j=0;j<16;j++){
      const a=j/15;
      ball(body,skin,s*(1.61-a*.52),.71+.46*a,3.48+a*4.62,.14,.19,.18);
    }
    const eye=group(body,s*2.085,-.084,3.59);eye.rotation.y=s*P/2;
    ball(eye,0x172128,0,0,0,.54,.422,.16);
    ball(eye,0xf1f0df,0,0,.053,.454,.342,.09);
    const iris=paintedMap(T,256,128,(u,v)=>{
      const hue=fieldIris(35*u,18*v)*48;
      return [166+hue,115+hue,49+hue*.68];
    });
    const ring=ball(eye,new T.MeshStandardMaterial({color:0xfff0d2,map:iris,roughness:.22}),0,0,.086,.272,.265,.088);
    ring.geometry=new T.SphereGeometry(.5,42,22);
    ball(eye,0x07090a,0,0,.128,.17,.126,.038);
    ball(eye,0xe0fffd,-.042,.054,.143,.042,.035,.014);
    const lids=[-1,1].map(sign=>ball(eye,skin,0,sign*.235,.054,.638,.233,.185));
    for(const side of [-1,1]){
      const rim=[];for(let i=0;i<=22;i++){
       const a=i/22*P;
       rim.push(new T.Vector3(.31*C(a),side*(.18*S(a)+.016),.087-.018*Math.abs(C(a))));
      }
      const fold=new T.Mesh(new T.TubeGeometry(new T.CatmullRomCurve3(rim),30,.031,8),skin);eye.add(fold);
    }
    eyes.push({eye,lids});
  }
  return {root,body,eyes,swim(t){
    const phase=1.52*t;body.rotation.x=.034*S(phase);body.position.y=.13*S(phase+.95);
    fins.forEach((f,i)=>{f.rotation.z=(i?1:-1)*(.087*S(phase+.2*i)+.03);flukes[i].rotation.x=.09*S(phase-.55)});
  }};
 };
}

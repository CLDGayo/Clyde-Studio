// Seeded, jittered floe boundaries, animated opening and a separately pivoted load-bearing slab.
import {randomStream,field,mesh,patch,ease,clamp} from './landscape.mjs';
const P=Math.PI,S=Math.sin,C=Math.cos;
export function fracture(k,{seed=58,center=-20,spacing=11,corridor=false}={}){
 const {T,scene,group,surface}=k;
 if(!surface?.isReflector||!Number.isFinite(center)||!(spacing>4&&spacing<=50))throw Error('Need an ice sheet with 4–50 metre floes');
 const n=field(seed),r=randomStream(seed),arr=[],atlas=document.createElement('canvas');atlas.width=atlas.height=2048;
 const a=atlas.getContext('2d');a.fillStyle='#000';a.fillRect(0,0,2048,2048);
 function line(x,z,X,Z,w){
   const points=[];for(let i=0;i<=42;i++){
    const f=i/42,h=4*f*(1-f),bend=h*((n(x*.15+f*7,Z*.32)-.5)*1.54+.56*(r()-.5));
    points.push([(x+(X-x)*f+bend*(Z-z)/spacing+64)*16,(z+(Z-z)*f-bend*(X-x)/spacing+64)*16]);
   }
   a.beginPath();points.forEach(([x,z],i)=>i?a.lineTo(x,z):a.moveTo(x,z));
   a.lineJoin=a.lineCap='round';
   for(const [d,b] of [[17,11],[12,31],[8,78],[6,155],[4,255]]){
    a.lineWidth=d*w;a.strokeStyle='rgb('+b+','+b+','+b+')';a.stroke();
   }
 }
 const point=(i,j)=>[i*spacing+(n(i,j)-.55)*6,j*spacing+(n(j+19,i)-.5)*6];
 for(let i=-18;i<=18;i++)for(let j=-18;j<=18;j++){
   const q=point(i,j);
   if(Math.abs(q[0])>64+spacing*2||Math.abs(q[1])>64+spacing*2)continue;
   for(const [u,v] of [[1,0],[0,1],[1,1]])if(v*u===0||r()<.46)line(...q,...point(i+u,j+v),.48+r()*1.8);
 }
 const map=new T.CanvasTexture(atlas);map.wrapS=map.wrapT=T.MirroredRepeatWrapping;
 const m=surface.material,U=m.uniforms;
 Object.assign(U,{faults:{value:map},breaks:{value:0},timeSec:{value:0},mainFault:{value:center},bridge:{value:corridor?1:0}});
 m.fragmentShader='uniform sampler2D faults;uniform float timeSec,breaks,mainFault,bridge;\n'+m.fragmentShader.replace('#include <tonemapping_fragment>',`
 vec2 cell=vec2(x.x,-(x.y-mainFault))/128.+.5;
 float open=texture2D(faults,cell).r;
 float channel=abs(x.x)-7.8+1.5*q.r;
 float clearway=mix(0.,1.-smoothstep(-.5,.7,channel),bridge);
 float wave=sin(x.x*2.7+q.r*9.)*.26+x.y-mainFault+6.;
 float edge=abs(wave);
 float arc=1.-smoothstep(.032,.22,edge);
 float pass=1.-smoothstep(-.9,1.,x.x+26.-timeSec*21.);
 float first=pass*arc;
 float width=breaks*(.4+.64*q.r);
 float split=max(first,open*width*(1.-clearway*.81));
 float shine=pow(abs(sin(2.77*channel+q.r*11.-.27*timeSec)),9.)*q.b;
 float side=bridge*exp(-pow(abs(channel-3.)*.153,2.))*shine;
 gl_FragColor.a=mix(gl_FragColor.a,.19,clearway*(1.-grazing)*.81);
 gl_FragColor.rgb+=vec3(.39,.51,.59)*side;
 if(bridge<.5&&breaks>.01){
   vec2 focus=x-vec2(0.,mainFault);
   float angle=atan(focus.y,focus.x);
   float radius=5.52+.31*sin(5.*angle)+.45*sin(9.*angle)+.21*sin(21.*angle);
   if(length(focus)<radius*min(1.,breaks*1.2))discard;
 }
 float rim=smoothstep(.09,.37,split);
 float trench=smoothstep(.38,.61,split)*smoothstep(.05,.6,breaks);
 gl_FragColor.rgb=mix(gl_FragColor.rgb,vec3(.81,.91,1.),rim);
 gl_FragColor.rgb=mix(gl_FragColor.rgb,vec3(.002,.014,.028)+q.b*vec3(.01,.032,.057),trench);
 gl_FragColor.a=max(gl_FragColor.a,rim*.96);
 #include <tonemapping_fragment>`);
 m.needsUpdate=true;
 const slab=group(scene,0,0,center);slab.name='JUNO_LoadSupport';
 if(!corridor){
  function profile(u,v){
   const h=2*P*u,rad=(5.52+.31*S(5*h)+.45*S(9*h)+.21*S(21*h))*.934*v;
   const c=new T.Color(0x213855).lerp(new T.Color(0x93d0e5),n(rad*C(h),rad*S(h))*.56+ease((v-.939)*16)*.44);
   return [rad*C(h),0,rad*S(h),c];
  }
  const roof=patch(T,174,27,profile);
  const side=patch(T,174,1,(u,v)=>{const [x,y,z]=profile(u,1);return[x,-.39*v,z,new T.Color(v?0x064867:0xb3e8f2)]});
  mesh(T,slab,'Brittle edge',side,new T.MeshStandardMaterial({vertexColors:true,side:T.DoubleSide}));
  const ice=mesh(T,slab,'Load surface',roof,new T.MeshPhysicalMaterial({vertexColors:true,roughness:.235,metalness:.08,side:T.DoubleSide,transparent:true,opacity:.81}));
  const uv=roof.getAttribute('uv'),pos=roof.getAttribute('position');
  for(let i=0;i<pos.count;i++)uv.setXY(i,pos.getX(i)/12+.5,pos.getZ(i)/12+.5);
  ice.material.bumpMap=U.scuffs.value;ice.material.bumpScale=.019;
  ice.material.emissiveMap=U.scuffs.value;ice.material.emissive.set(0x9cb7cd);
  ice.receiveShadow=true;ice.renderOrder=1;
  const spray=new T.IcosahedronGeometry(1,0),mt=new T.MeshBasicMaterial({color:0xcef0ff});
  for(let i=0;i<95;i++){
   const pos=profile(r(),1);const o=mesh(T,slab,'Ice chip',spray,mt);
   o.position.set(pos[0],-.051,pos[2]);o.scale.set(.065+r()*.17,.094,r()*.27);
  }
  const core=mesh(T,scene,'Subsurface current',new T.CircleGeometry(6.14,66),new T.MeshBasicMaterial({color:0x062436,side:T.DoubleSide}));
  core.rotation.x=-P/2;core.position.set(0,-1.36,center);
 }
 return {slab,update(t,amount,tilt=0,lift=0){
  U.timeSec.value=t;U.breaks.value=clamp(amount);slab.rotation.x=tilt;slab.position.y=lift;
  slab.visible=amount>.04;slab.scale.setScalar(Math.min(1,amount*1.25));
 }};
}

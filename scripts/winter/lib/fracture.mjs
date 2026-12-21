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
 Object.assign(U,{faults:{value:map},breaks:{value:0},timeSec:{value:0},advance:{value:0},mainFault:{value:center},bridge:{value:corridor?1:0}});
 m.fragmentShader='uniform sampler2D faults;uniform float timeSec,breaks,mainFault,bridge,advance;\n'+m.fragmentShader.replace('#include <tonemapping_fragment>',`
 vec2 cell=vec2(x.x,-(x.y-mainFault))/128.+.5;
 cell+=(texture2D(grain,x*.039).gr-.5)*.008;
 float open=texture2D(faults,cell).r;
 float channel=abs(x.x)-7.8+1.5*q.r;
 float clearway=mix(0.,1.-smoothstep(-.5,.7,channel),bridge);
 float wave=sin(x.x*2.7+q.r*9.)*.26+x.y-mainFault+6.;
 float edge=abs(wave);
 float arc=1.-smoothstep(.032,.22,edge);
 float pass=1.-smoothstep(-.9,1.,x.x+26.-timeSec*21.);
 float first=pass*arc;
 float width=breaks*(.35+.76*q.r);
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
 // Slush pushed into banks on both sides of the moving pod.
 float delta=(x.y-advance-41.)/4.17;
 float crest=pow(.5+.5*cos(delta*6.283+q.g*1.8+sin(x.x*2.3)*.24),4.);
 float wet=bridge*exp(-pow(abs(channel-1.)*.21,2.))*smoothstep(-50.,-48.,delta)*(1.-smoothstep(.2,1.,delta));
 float sheet=texture2D(grain,x*.16+vec2(.0,timeSec*.14)).r;
 gl_FragColor.rgb+=vec3(.69,.87,.98)*(.48*crest+.24)*wet*sheet;
 gl_FragColor.a=max(gl_FragColor.a,wet*(.39+crest*.46));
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
   
 }
 // Elliptic wave packets rise in the open annulus as the whale thrusts
 // and the slab rocks. The contact slab and deck stay on their true planes.
 const pool=corridor?null:patch(T,143,22,(u,v)=>{
    const angle=2*P*u,rad=3.92+v*2.91;
    return [rad*C(angle),0,rad*S(angle),new T.Color(0x0a3550)];
 });
 if(pool){
   const wake=mesh(T,scene,'Moving water in fracture',pool,new T.MeshStandardMaterial({
     vertexColors:true,side:T.DoubleSide,roughness:.18,transparent:true,opacity:.81,depthWrite:false
   }));
   wake.position.z=center;wake.renderOrder=0;wake.frustumCulled=false;
 }
 function surge(t,amount,tilt,lift){
   if(!pool)return;
   const pos=pool.getAttribute('position'),c=pool.getAttribute('color');
   for(let i=0;i<pos.count;i++){
     const x=pos.getX(i),z=pos.getZ(i),r=Math.sqrt(x*x+z*z);
     const phase=(r-5.2)*8.3-t*7.2+.74*S(x*2.8)+.62*C(z*3.1);
     const heave=Math.exp(-1.65*Math.abs(r-5.15));
     const amp=(.077+Math.abs(tilt)*.22+lift*.34)*heave;
     const wave=S(phase)*.66+.34*C(phase*1.8+t*.67);
     const foam=heave*(.21+ease((wave-.15)*1.8)*.79)*(.63+.36*S(x*23+z*8+t));
     pos.setY(i,-.19-.62*(1-amount)+wave*amp+.54*lift*heave);
     c.setXYZ(i,.009+.65*foam,.079+.74*foam,.128+.8*foam);
   }
   pos.needsUpdate=c.needsUpdate=true;pool.computeVertexNormals();
 }
 return {slab,update(t,amount,tilt=0,lift=0,advance=0){
  U.advance.value=advance;
  surge(t,amount,tilt,lift);
  U.timeSec.value=t;U.breaks.value=clamp(amount);slab.rotation.x=tilt;slab.position.y=lift;
  slab.visible=amount>.04;slab.scale.setScalar(Math.min(1,amount*1.25));
 }};
}

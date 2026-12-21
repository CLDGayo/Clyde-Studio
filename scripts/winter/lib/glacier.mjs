// Ice has independent reflection, transmission and frost. A below-ice camera uses a separate underside.
import {Reflector} from 'three/addons/objects/Reflector.js';
import {randomStream,field,patch,paintedMap,clamp,ease,mesh} from './landscape.mjs';
const p=Math.PI;
function scratches(T,r){
 const c=document.createElement('canvas');c.width=c.height=2048;
 const a=c.getContext('2d');a.fillStyle='#000';a.fillRect(0,0,2048,2048);
 for(let i=0;i<318;i++){
  a.beginPath();a.strokeStyle='rgba(240,252,255,'+(.08+r()*.45)+')';a.lineWidth=.6+r()*1.48;
  const ang=r()*p*2;a.arc(r()*2048,r()*2048,29+r()*490,ang,ang+.18+r()*2.6);a.stroke();
 }
 for(let i=0;i<26600;i++){
  a.fillStyle='rgba(255,255,255,'+r()+')';const rad=r()**5*2.25+.45;
  a.beginPath();a.arc(r()*2048,r()*2048,rad,0,2*p);a.fill();
 }
 const tx=new T.CanvasTexture(c);tx.wrapS=tx.wrapT=T.RepeatWrapping;tx.anisotropy=8;return tx;
}
export function iceSheet(T,scene,{radius=990,seed=54,night=false}={}){
 const r=randomStream(seed),n=field(seed);
 const tex=paintedMap(T,512,512,(u,v)=>{
  const v1=99*n(6*u,7*v)+77*n(8*u,22*v)+53*n(31*u,44*v)+24*r();
  return [v1,230*n(16*u,11*v)+25*r(),r()*255];
 });tex.colorSpace=T.NoColorSpace;
 const vs=Reflector.ReflectorShader.vertexShader.replace('void main() {','varying vec3 world; void main(){ world=(modelMatrix*vec4(position,1.)).xyz;');
 const fs=`uniform sampler2D tDiffuse,scuffs,grain;
 uniform float sunlit; varying vec4 vUv; varying vec3 world;
 void main(){
  vec2 x=world.xz;
  vec3 q=texture2D(grain,x*.024).rgb;
  vec3 v=normalize(cameraPosition-world);
  float grazing=pow(max(0.,1.-abs(v.y)),1.23);
  vec3 fine=texture2D(grain,x*.171+q.gr*.058).rgb;
  float milky=smoothstep(.42,.85,.53*q.r+.26*fine.r+.21*q.g);
  float frost=texture2D(scuffs,x/16.).r*(.59+.45*fine.g);
  float fleck=pow(max(0.,fine.b),16.); 
  vec3 lit=texture2D(tDiffuse,vUv.xy/vUv.w+(q.rg-.5)*(.0011+.0019*milky)+(fine.gr-.5)*.0006).rgb;
  vec3 base=mix(vec3(.009,.026,.045),vec3(.054,.155,.204),q.r*q.r);
  float ref=mix(.104,.76,grazing)*(1.-.28*milky);
  vec3 tone=mix(base*sunlit,lit,ref);
  tone+=sunlit*vec3(.79,.91,1.)*(frost*.78+milky*(.043+.041*fine.g)+fleck*.021)*(1.-grazing*.65);
  gl_FragColor=vec4(tone,clamp(.319+.58*grazing+frost*.88+.188*milky,.34,.96));
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
 }`;
 const surf=new Reflector(new T.PlaneGeometry(radius*2,radius*2),{textureWidth:570,textureHeight:760,multisample:0,
  shader:{uniforms:{...Reflector.ReflectorShader.uniforms,grain:{value:null},scuffs:{value:null},sunlit:{value:night?.088:1}},vertexShader:vs,fragmentShader:fs}});
 surf.material.uniforms.scuffs.value=scratches(T,r);surf.material.uniforms.grain.value=tex;
 surf.material.transparent=true;surf.material.depthWrite=false;surf.renderOrder=-2;surf.rotation.x=-p/2;surf.name='IceReflection';scene.add(surf);
 const water=patch(T,172,173,(u,v)=>{
   const x=radius*(2*u-1),z=radius*(1-2*v);
   const col=new T.Color(night?0x02121a:0x043147).lerp(new T.Color(night?0x043646:0x0882a3),ease(n(x*.021,z*.024)*1.33-.21));
   return [x,-13.1+.51*n(x,z),z,col,x/135,z/131];
 });
 mesh(T,scene,'Deep sound',water,new T.MeshBasicMaterial({vertexColors:true,map:tex}));return surf;
}
export function winterWorld(k,mode='day',{ice=true,seed=158,mountains=true}={}){
 const {T,scene}=k,n=field(seed),r=randomStream(seed+4),night=mode==='night',dusk=mode==='dusk';
 const skyMap=paintedMap(T,2048,1024,(u,v)=>{
  const h=(.5-v)*p,el=Math.max(.018,h),a=ease((el+.08)*1.45);
  const rad=9*Math.cos(el)/(el+.15),x=Math.cos(u*2*p)*rad,z=Math.sin(u*2*p)*rad;
  let raw=0;for(let i=1;i<=32;i*=2)raw+=(n(x*i*.31,z*i*.31)-.5)/i**.78;
  const cloud=ease((raw+.075)*2.5),l=clamp(.74+.44*raw+.35*(n(x*.34,z*.34)-.47));
  const sun=Math.exp(-5.7*Math.hypot((u-.75)*5.8,el-.117));
  const star=night&&h>.045&&r()<.002?96*r():0;
  return [0,1,2].map(j=>{
   const color=night?[20,30,51]:dusk?[222,174,151]:[175,186,211];
   const zen=night?[5,9,24]:dusk?[74,83,116]:[83,117,168];
   let b=color[j]*(1-a)+zen[j]*a;
   b+=(night?[30,41,58][j]:[223,234,249][j]*l+12-b)*cloud*(night?.24:.71);
   return b+(night?star:sun*(dusk?140:68));
  });
 },false);
 const dome=new T.SphereGeometry(924,72,46);dome.scale(-1,1,1);
 mesh(T,scene,'Sky',dome,new T.MeshBasicMaterial({map:skyMap,fog:false}));
 const fog=night?0x111a2a:dusk?0xffdfc1:0xdfebf7;
 scene.background=new T.Color(fog);scene.fog=new T.FogExp2(fog,night?.0056:.0031);
 if(mountains)for(let i=0;i<2;i++){
  const rad=475+97*i;
  const g=patch(T,528,12,(u,v)=>{
   const a=2*p*u,x=Math.sin(a),z=Math.cos(a);
   const h=(.3+1.5*n(3*x,3*z))*(5+12*n(x*14,z*14)+4*n(x*65,z*65)+2*n(x*171,z*171));
   const l=rad-54*v+6*n(v*7,u*100),col=new T.Color(night?0x465368:0xe5effa);
   col.multiplyScalar(.46+.32*v+.54*n(71*x+3*v,61*z+1.2*v));
   return [l*x,-8+(1-v)*(h*.86+12*i+5),l*z,col];
  });
  mesh(T,scene,'Remote snow ridge '+i,g,new T.MeshBasicMaterial({vertexColors:true,side:T.DoubleSide}));
 }
 const sky=new T.HemisphereLight(night?0xa3bdea:0xf5f8ff,night?0x364767:0xd7d9e1,night?.315:1.81);scene.add(sky);
 const key=new T.DirectionalLight(night?0x9ebaff:dusk?0xffc185:0xfff7ed,night?.34:dusk?2.16:2.29);
 key.name='Key';key.userData.dir=dusk?[-18,7,-37]:[-22,32,19];key.position.fromArray(key.userData.dir);key.castShadow=true;
 key.shadow.mapSize.set(2048,2048);Object.assign(key.shadow.camera,{left:-17,right:17,bottom:-17,top:17,near:.05,far:120});
 key.shadow.normalBias=.006;key.shadow.bias=-.00012;scene.add(key,key.target);
 if(ice)k.surface=iceSheet(T,scene,{night,seed});return {key,sky,ice:k.surface};
}

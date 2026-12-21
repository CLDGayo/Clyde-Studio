// Wet sand has a clipped water surface and corrugated geometry, in metres, Y up.
// UV texture, grain, roughness and normals are baked at generation for GLB export.
import {field,randomStream,paintedMap,patch,ease,mesh} from './landscape.mjs';
export function intertidal(T,scene,{seed=824,extent=730,scale=1,prefix='Sand',resolution=1024}={}){
 if(![seed,extent,scale].every(Number.isFinite)||extent<=80||scale<=0||![512,1024,2048].includes(resolution))throw Error('Bad intertidal area');
 const n=field(seed),r=randomStream(seed),size=scale*22;
 function ridge(x,z){
   const ripple=2*Math.PI*(z*1.13+.23*Math.sin(x*.92+z*.18)+1.4*n(.36*x,.21*z)+.155*n(x*1.63,z*1.97));
   const bank=n(.22*x,.21*z)*.037+n(.153*x,.084*z)*.048-.034;
   return [.016*Math.sin(ripple)+bank,ripple];
 }
 const map=paintedMap(T,resolution,resolution,(u,v)=>{
   const x=u*size,z=v*size;
   const [h,a]=ridge(x,z),b=n(5*x,4*z),f=.58*n(1.1*x,1.33*z)+.42*n(21*x,19*z);
   const grain=78*r()+13*b+18*f+9*Math.cos(a)+6*Math.sin(a*2);
   const wet=ease((-h+.004)*39);
   return [111+grain,79+grain,42+grain].map((c,i)=>c*(1-wet)+[107+22*b,117+21*b,132+25*f][i]*wet);
 });
 const grain=paintedMap(T,512,512,(u,v)=>{
   const [h,a]=ridge(u*size,v*size);
   const s=62+138*ease((h+.014)*44)+48*r()+5*Math.sin(a);return [s,s,s];
 });grain.colorSpace=T.NoColorSpace;
 const material=new T.MeshStandardMaterial({map,roughnessMap:grain,bumpMap:grain,bumpScale:.045,roughness:.86});
 material.name=prefix+'Troughs';
 const floor=mesh(T,scene,prefix+'Ground',new T.PlaneGeometry(extent,extent),material);
 floor.rotation.x=-Math.PI/2;floor.position.y=-.017;floor.receiveShadow=true;
 map.repeat.setScalar(extent/size);grain.repeat.setScalar(extent/size);
 // Geometry is a single-valued surface in the central playing area. Anchor actors
 // to the authored floor and keep the water layer below their contact plane.
 const bed=patch(T,192,336,(u,v)=>{
   const x=(u-.5)*80,z=(.5-v)*80;
   const [h]=ridge(x,z);
   const m=ease((n(x*.125,z*.113)+.24*n(.6*x,.71*z)-.52)*4.8);
   const ch=-.016+h*.74-.012*m+.003;
   return [x,ch,z,undefined,.5*extent/size+x/size,.5*extent/size-z/size];
 });
 const ripples=mesh(T,floor,prefix+'Ridges',bed,material);ripples.rotation.x=Math.PI/2;ripples.position.z=.002;ripples.receiveShadow=true;
 const water=patch(T,170,256,(u,v)=>{
   const x=(u-.5)*80,z=(.5-v)*80,shore=.036*(n(.165*x,.116*z)-.46)+.007*n(x*1.17,z*1.64);
   const tint=new T.Color(0x6687a8).lerp(new T.Color(0xf0f2fc),ease((n(.165*x,.23*z)+.24*n(.66*x,.58*z)-.35)*1.45)*.84);
   return [x,-.015+shore-.0017*Math.cos(z*14),z,tint,x/size,z/size];
 });
 const pool=mesh(T,floor,prefix+'Runnels',water,new T.MeshStandardMaterial({vertexColors:true,roughness:.19,metalness:.16,side:T.DoubleSide}));
 pool.rotation.x=Math.PI/2;pool.material.name=prefix+'Pools';pool.receiveShadow=true;
 return floor;
}

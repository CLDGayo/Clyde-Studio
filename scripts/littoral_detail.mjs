// All coordinates are in metres and Y is up. Times are absolute shot seconds.
// The body and pool solvers are independent, so visiting a frame out of order is safe.
import {field,randomStream,paintedMap,mesh,patch,ease,sceneryBatch} from './landscape.mjs';

export function tidalDetail(T, floor, actors, {prefix='Sand'}={}){
 const pools=floor.getObjectByName(prefix+'Runnels'), tide={value:0};
 if(!pools||!Array.isArray(actors))throw Error('A runnel mesh and actor list are required');
 const markers=Array.from({length:8},()=>new T.Vector4(0,0,0,0));
 const p=new T.Vector3(), ankle=new T.Vector3();
 const material=pools.material;
 // Fine, view-dependent glints and capillary waves. The normal and surface tint
 // respond to measured foot height, including loss of contact during a stride.
 material.onBeforeCompile=shader=>{
   shader.uniforms.littoralTime=tide;shader.uniforms.footSites={value:markers};
   shader.vertexShader='varying vec3 poolWorld;\n'+shader.vertexShader.replace('#include <project_vertex>',`
     poolWorld=(modelMatrix*vec4(transformed,1.)).xyz;
     #include <project_vertex>`);
   shader.fragmentShader='uniform float littoralTime; uniform vec4 footSites[8]; varying vec3 poolWorld;\n'+shader.fragmentShader.replace('#include <normal_fragment_maps>',`
     #include <normal_fragment_maps>
     vec2 pointXZ=poolWorld.xz;
     float angle=dot(pointXZ,vec2(4.29,16.8))-.95*littoralTime+sin(pointXZ.x*2.45);
     vec2 slope=vec2(.016*cos(angle)+.019*cos(3.7*angle+littoralTime),.034*cos(angle));
     float spray=0.;
     for(int i=0;i<8;i++){
       vec4 contact=footSites[i];vec2 delta=pointXZ-contact.xy;
       float d=length(delta);
       float nearFoot=contact.z*(1.-smoothstep(.16,.76,d));
       float ripple=cos(43.*d-11.*littoralTime+contact.w);
       slope+=delta/(.0001+d)*ripple*.079*nearFoot;
       spray+=nearFoot*smoothstep(.83,1.,ripple)*smoothstep(.10,.18,d);
     }
     normal=normalize(normal+mat3(viewMatrix)*vec3(slope.x,0.,slope.y));
     float reflection=pow(1.-clamp(dot(normal,normalize(vViewPosition)),0.,1.),3.);
     diffuseColor.rgb=mix(diffuseColor.rgb,vec3(.40,.58,.75),.59*reflection);
     diffuseColor.rgb+=.16*spray;
   `);
 };
 material.customProgramCacheKey=()=> 'Kreelux-Runoff-1';
 material.roughness=.135;material.metalness=.28;
 return (seconds,camera)=>{
   tide.value=seconds;
   const level=floor.getWorldPosition(p).y;
   const eligible=[];
   for(const a of actors) {
     if(!a.root.visible)continue;
     a.root.getWorldPosition(p);
     if(Math.abs(p.y-level)<.32)eligible.push({a,d:p.distanceToSquared(camera.position)});
   }
   eligible.sort((a,b)=>a.d-b.d);
   let k=0;
   for(const {a} of eligible.slice(0,4)){
     for(const leg of [a.legL,a.legR]){
       ankle.set(0,-.738,.025);
       leg.localToWorld(ankle);
       markers[k].set(ankle.x,ankle.z,1-ease((Math.abs(ankle.y-level)-.02)/.10),k*.81);
       k++;
     }
   }
   while(k<8)markers[k++].z=0;
 };
}

export function wardrobe(T,seed=392){
 const n=field(seed),r=randomStream(seed),catalog=new Map();
 const weave=paintedMap(T,512,512,(u,v)=>{
   const fold=5.6*u+1.55*v+.53*n(u*4,v*4);
   const seam=Math.min(u,v,1-u,1-v)<.018;
   const l=233+12*n(u*6,v*21)+10*r()-21*Math.pow(Math.sin(fold*Math.PI),16)
     +4*Math.sin(677*v)+4*Math.sin(631*u)-(seam?22:0);
   return [l,l,l];
 });
 weave.colorSpace=T.NoColorSpace;
 return (color,style='cotton')=>{
   const id=style+color;
   if(!catalog.has(id)){
     const skin=style==='skin',metal=style==='brass';
     const m=new T.MeshStandardMaterial({color,roughness:skin?.48:metal?.31:.77,
       metalness:metal?.73:0,...(!skin&&!metal?{map:weave,bumpMap:weave,bumpScale:.002}: {})});
     m.name='Coastal_'+id;catalog.set(id,m);
   }
   return catalog.get(id);
 };
}

// Fill the far coastline beyond the detailed construction. Keep its faces
// outside the occupied deck and close the vertical gap under the town.
export function coastBackdrop(T,parent,{firstZ=60,lastZ=540,width=486,height=39,seed=371}={}){
 if(!(lastZ>firstZ&&width>10&&height>0))throw Error('Bad headland dimensions');
 const n=field(seed),r=randomStream(seed),out=new T.Group();parent.add(out);out.name='OuterPromontory';
 function ledge(z){
   const q=ease((z-firstZ)/102);
   return -1.18+q*(12+35*n(.022*z,9)+16*Math.sin(z*.032)-.24*(z-firstZ));
 }
 const rock=patch(T,526,30,(u,v)=>{
   const z=firstZ+(lastZ-firstZ)*u,depth=height*v;
   const x=ledge(z)-v*5.4-2.5*ease(u*22)*n(z*.16,depth*.42);
   const color=new T.Color(0xc8a27f).lerp(new T.Color(0x684f43),.41*n(z*.26,depth*1.26)+.26*v)
     .lerp(new T.Color(0x586837),1-ease(v*14));
   return [x,-depth-v,z,color];
 });
 const grass=patch(T,526,12,(u,v)=>{
   const z=firstZ+(lastZ-firstZ)*u,x=ledge(z);
   const hill=ease(u*4)*ease(v*9)*n(z*.011,v*7)*14;
   return [x+v*(width-x),hill,z,new T.Color(0x727345).multiplyScalar(.54+.65*n(u*52,v*8))];
 });
 const mat=new T.MeshStandardMaterial({vertexColors:true,roughness:.94,side:T.DoubleSide});
 for(const [g,name]of [[rock,'SeaWall'],[grass,'Headland']]){
    const o=mesh(T,out,name,g,mat);o.receiveShadow=true;
 }
 const distance=sceneryBatch(T,out,'Far inland'),cube=new T.BoxGeometry();
 // A low relief backstop just below the graded roads, extending past the fog.
 distance.place(cube,0x83865d,width/2,-1.12,(firstZ-490)*.5,width,2,490+firstZ);
 for(let i=0;i<278;i++){
   const x=165+r()*270,z=firstZ-474*r(),h=3+r()*13;
   distance.place(cube,[0xe7d9c4,0xac7964,0xe3c18c,0xaccaaa][i%4],x,h*.5,z,7,h,7);
   distance.place(cube,0x964532,x,h,z,7.4,.58,7.4);
 }
 distance.flush();
 return out;
}

// Background-only skinned-colour crowd. The two lanes flank the walkable queue.
export function promenadeQueue(T,parent,{spans,seed=513,lanes=3,laneStart=.83,spacing=1.57}={}){
 if(!Number.isInteger(lanes)||lanes<1||spacing<1.25||!spans?.length)throw Error('Bad promenade');
 const r=randomStream(seed),rows=[],tau=Math.PI*2;
 for(const [first,last] of spans){
   if(!Number.isFinite(first)||!Number.isFinite(last)||!(last>first))throw Error('Bad lane span');
   for(let z=first;z<last;z+=spacing)for(let j=0;j<lanes;j++){
     if(j>0&&r()<.25)continue;
     rows.push({z:z+.14*r(),x:laneStart+j*1.35+r()*.13,size:.78+.20*r(),phase:tau*r(),wave:r(),rate:1.3+r()*1.7});
   }
 }
 const nodes=new T.InstancedMesh(new T.BoxGeometry(),new T.MeshStandardMaterial({roughness:.77}),rows.length*9);
 nodes.name='QuaySpectators';nodes.frustumCulled=false;nodes.castShadow=nodes.receiveShadow=true;parent.add(nodes);
 const coat=[0x9f4039,0x44779e,0xe8b957,0x59436a,0x45644f,0x8cbbba,0xf2e2d1,0x33576f,0xb9786d];
 const skin=[0xe9b38b,0x9a6344,0xfdcb93,0xffebd4,0xd5a171];
 const hair=[0x694c31,0x342a27,0x241e20,0xcca76d,0xdbc5b2];
 const pick=a=>a[Math.floor(r()*a.length)];
 rows.forEach((_,i)=>{
   const h=pick(hair),b=pick(coat),s=pick(skin),legs=pick([0x303945,0x53483e,0x242739]);
   [b,s,h,legs,legs,b,b,s,s].forEach((c,j)=>nodes.setColorAt(9*i+j,new T.Color(c)));
 });
 const pivot=new T.Object3D(),part=new T.Object3D(),m=new T.Matrix4();
 let index=0;
 function block(x,y,z,w,h,d,rx=0,ry=0){
   part.position.set(x,y,z);part.scale.set(w,h,d);part.rotation.set(rx,ry,0);
   part.updateMatrix();nodes.setMatrixAt(index++,m.multiplyMatrices(pivot.matrix,part.matrix));
 }
 function update(t,cheer=false){
   index=0;
   for(const a of rows){
     const p=t*a.rate+a.phase,lean=.03*Math.sin(p);
     pivot.position.set(a.x,0,a.z);pivot.rotation.y=-Math.PI/2+.26*Math.cos(.68*p);
     pivot.scale.setScalar(a.size);pivot.updateMatrix();
     block(0,1.06,lean,.71,.71,.37);
     block(0,1.68,lean,.55,.53,.56,.07*Math.sin(p),.37*Math.cos(p));
     block(0,1.96,lean,.59,.18,.59,0,.37*Math.cos(p));
     for(const s of [-1,1])block(.177*s,.359,0,.337,.718,.36);
     for(const glove of [false,true])for(const s of [-1,1]){
       const lift=-.18-.22*Math.cos(p+s)-(cheer&&a.wave>.37?1.91+.72*Math.sin(2*p+s):.20*a.wave);
       const d=glove?.705:.307;
       block(.535*s,1.35-d*Math.cos(lift),lean-d*Math.sin(lift),.321,glove?.19:.61,.35,lift);
     }
   }
   nodes.instanceMatrix.needsUpdate=true;
 }
 update(0);
 return {update,count:rows.length,nodes};
}

// Kreelux 1.2 · Three.js R6 movement. Metres, Y up, +Z forward. Pass THREE from the host.
import {bank,poseKey} from './r6_bank.mjs';
export const parts=['torso','head','armL','armR','legL','legR'];
const R=Math.PI/180;
const clamp=x=>Math.max(0,Math.min(1,x));
const ease=x=>x*x*(3-2*x);
export function describe(){
 return [...bank.values()].map(({id,kind,duration,loop,group,note})=>({
  id,kind,duration,loop,group,note,label:id.replace(/_R$/,' • Right').replace(/_L$/,' • Left')
   .replace('_Action','').replaceAll('_',' ').toLowerCase().replace(/\b[a-z]/g,s=>s.toUpperCase())
 }));
}
function definition(id){
 const item=bank.get(id);
 if(!item)throw Error('Unknown Kreelux R6 entry '+id);
 return item;
}
function channels(def,u){
 let j=1;
 while(j<def.keys.length-1&&def.keys[j][0]<u)j++;
 const [start,a]=def.keys[j-1],[end,b]=def.keys[j],s=ease(clamp((u-start)/(end-start)));
 const lerp=(x=0,y=0)=>x+(y-x)*s;
 const row={};
 for(const k of ['H','T','L','R','l','r'])row[k]=[0,1,2].map(i=>lerp(a[k][i],b[k][i]));
 for(const k of ['A','P','Y'])row[k]=lerp(a[k],b[k]);
 return row;
}
function flatHull(rows){
 const v=Float64Array.from(rows.flat());
 if(v.length<12||v.length%3||!v.every(Number.isFinite))throw Error('Invalid R6 support hull');
 return v;
}
function lowest(v,m){
 const e=m.elements;
 let min=Infinity;
 for(let i=0;i<v.length;i+=3)min=Math.min(min,e[1]*v[i]+e[5]*v[i+1]+e[9]*v[i+2]);
 return min+e[13];
}
// Create fresh unmeshed motion controls. An episode can retarget the baked tracks by exact node name.
// The user's placement pivot belongs OUTSIDE root and is never keyed here.
export function controller(T,body,prefix='CLYDE'){
 if(!/^[A-Za-z][A-Za-z0-9_]*$/.test(prefix))throw Error('Invalid actor prefix');
 const root=new T.Group(),nodes={root},hulls={};
 root.name=prefix+'_ROOT';
 for(const k of parts){
  const item=body[k],node=nodes[k]=new T.Group();
  if(!item||item.position?.length!==3||!item.position.every(Number.isFinite))throw Error('Invalid R6 binding '+k);
  node.name=prefix+'_'+k;
  node.position.fromArray(item.position);
  (k==='head'||k.startsWith('arm')?nodes.torso:root).add(node);
  hulls[k]=flatHull(item.hull);
 }
 const hip=body.torso.position[1],half=body.legL.position[0];
 if(!(hip>0&&half>0))throw Error('Expect a grounded Y-up body');
 const angles=new T.Euler(),pelvis=new T.Quaternion(),tilt=new T.Quaternion();
 const pivot=new T.Vector3(0,hip,0);
 const axisX=new T.Vector3(1,0,0),axisZ=new T.Vector3(0,0,1);
 function rotate(obj,[x=0,y=0,z=0],sign=0){
  if(sign)angles.set(-x*R,z*R,sign*y*R,'XZY');
  else angles.set(x*R,y*R,z*R,'YXZ');
  obj.quaternion.setFromEuler(angles);
 }
 const toCarrier=new T.Matrix4(),localMatrix=new T.Matrix4();
 function support(){
  root.updateWorldMatrix(true,true);
  if(root.parent){
   if(Math.abs(root.parent.matrixWorld.determinant())<1e-12)throw Error('Singular R6 placement');
   toCarrier.copy(root.parent.matrixWorld).invert();
  }
  let low=Infinity;
  for(const k of parts)low=Math.min(low,lowest(hulls[k],root.parent?localMatrix.multiplyMatrices(toCarrier,nodes[k].matrixWorld):nodes[k].matrixWorld));
  return low;
 }
 function sample(id,u,cycle=0){
  if(!Number.isFinite(u)||u<0||u>1||!Number.isSafeInteger(cycle)||cycle<0)throw Error('Invalid R6 phase');
  const def=definition(id);
  if(cycle&&!def.loop)throw Error('One-shot action cannot cycle');
  const v=channels(def,u);
  const travel=def.travel??[0,0,0],progress=cycle+u;
  let x=travel[0]*progress,y=travel[1]*progress,z=travel[2]*progress;
  let loaded=null,clearance=0;
  if(def.gait){
   const {angle,speed,rise=0,hands}=def.gait, left=u<.5,phase=left?u*2:2*u-1;
   const arc=Math.sin(angle*R)*speed,step=2*hip*arc;
   const stance=Math.asin((1-2*phase)*arc)/R;
   const swing=Math.asin((2*ease(phase)-1)*arc)/R;
   const s=left?1:-1,weight=Math.sin(phase*Math.PI)**2;
   loaded=left?'L':'R';
   // Roll the hip line to clear the passing foot. Preserve the fixed distance between hips.
   clearance=s*.032*weight;
   z=2*step*progress;
   y=rise*progress;
   v.l=[left?stance:swing,0];v.r=[left?swing:stance,0];
   const drive=angle>32?1.23:.92,lean=def.id==='Cautious_Walk'?13:angle>32?15:5;
   v.T=[lean,0,-s*2*weight];v.H=[-lean*.8,0,s*1.6*weight];
   v.L=[-v.l[0]*drive,8];v.R=[-v.r[0]*drive,8];
   if(hands){const pose=poseKey(hands);v.L=pose.L;v.R=pose.R;v.T=pose.T}
  }
  if(def.jump){
   const t=clamp((u-.2)/.51);
   v.A=4*def.jump.height*t*(1-t);z=def.jump.distance*t;
  }
  root.position.set(0,0,0);
  root.rotation.set(0,v.Y*R,0);
  pelvis.setFromAxisAngle(axisX,v.P*R);
  tilt.identity();
  rotate(nodes.torso,v.T);nodes.torso.quaternion.premultiply(pelvis);
  rotate(nodes.head,v.H);
  for(const side of ['L','R']){
   rotate(nodes['arm'+side],v[side],side==='L'?1:-1);
   const leg=nodes['leg'+side];
   leg.position.fromArray(body['leg'+side].position).sub(pivot).applyQuaternion(tilt).add(pivot);
   rotate(leg,v[side.toLowerCase()],side==='L'?1:-1);
   leg.quaternion.premultiply(pelvis);
  }
  if(loaded){
   const legLow=k=>{
    const limb=nodes[k];limb.updateMatrix();
    return lowest(hulls[k],limb.matrix);
   };
   // Account for unequal heel/toe shapes. Match the actual loaded shoe while the opposite
   // leg clears the surface. Both feet share the same plane at a weight transfer.
   const sine=(legLow('legR')-legLow('legL')-clearance)/(2*half);
   if(Math.abs(sine)>.44)throw Error('Unsupported stance on this actor');
   const angle=Math.asin(sine);
   tilt.setFromAxisAngle(axisZ,angle);
   // Keep the supporting hip on its starting X line. Ease the correction
   // only around double support so X is continuous at each handoff.
   const transfer=ease(clamp(Math.abs(clearance)/.002));
   x=(loaded==='L'?1:-1)*half*(1-Math.cos(angle))*transfer;
   for(const k of ['legL','legR'])nodes[k].position.fromArray(body[k].position).sub(pivot).applyQuaternion(tilt).add(pivot);
  }
  const low=support();
  root.position.set(x,y+v.A-low,z);
  root.updateMatrixWorld(true);
  return {loaded,datum:y,flight:v.A};
 }
 function applyGrid(angles){
  root.position.set(0,0,0);root.quaternion.identity();
  for(const k of parts){
   const a=angles[k];
   if(!Array.isArray(a)||a.length!==3||!a.every(Number.isFinite))throw Error('Invalid grid angles for '+k);
   nodes[k].position.fromArray(body[k].position);
   nodes[k].rotation.set(a[0]*R,a[1]*R,a[2]*R,'XYZ');
  }
  root.position.y=-support();root.updateMatrixWorld(true);
 }
 function bake(id,fps=30){
  const item=definition(id);
  if(!(Number.isFinite(fps)&&fps>=1&&fps<=240))throw Error('Invalid sampling rate');
  const n=item.kind==='pose'?1:Math.max(2,Math.round(item.duration*fps)),times=[],tracks=[];
  const channels=Object.values(nodes).flatMap(obj=>['position','quaternion'].map(key=>({obj,key,a:[]})));
  for(let f=0;f<=n;f++){
   sample(id,f/n);
   times.push(f*item.duration/n);
   for(const {obj,key,a} of channels){
    const values=obj[key].toArray(),j=a.length-4;
    if(key==='quaternion'&&j>=0&&values.reduce((dot,v,i)=>dot+v*a[j+i],0)<0)
      for(let i=0;i<4;i++)values[i]*=-1;
    a.push(...values);
   }
  }
  for(const {obj,key,a} of channels){
   const Track=key==='position'?T.VectorKeyframeTrack:T.QuaternionKeyframeTrack;
   tracks.push(new Track(obj.name+'.'+key,times,a));
  }
  sample('REST',0);
  return new T.AnimationClip(id,item.duration,tracks);
 }
 return {nodes,root,hulls,sample,applyGrid,bake,support};
}

// Construct a reusable local blend between two named endpoints. Start the next clip under
// the outgoing carrier's final world transform. Keep the same ground datum during the blend.
export function bridge(rig,from,to){
 const nodes=Object.values(rig.nodes);
 const snap=()=>nodes.map(o=>({p:o.position.clone(),q:o.quaternion.clone()}));
 const start=rig.sample(from,1),a=snap(),end=rig.sample(to,0),b=snap();
 return function apply(phase){
  if(!Number.isFinite(phase)||phase<0||phase>1)throw Error('Invalid blend phase');
  const t=ease(phase);
  for(let i=1;i<nodes.length;i++){
   nodes[i].position.lerpVectors(a[i].p,b[i].p,t);
   nodes[i].quaternion.slerpQuaternions(a[i].q,b[i].q,t);
  }
  rig.root.position.copy(a[0].p);
  rig.root.quaternion.copy(a[0].q);
  const datum=start.datum+start.flight+(end.flight-start.flight)*t;
  rig.root.position.y+=datum-rig.support();
  rig.root.updateMatrixWorld(true);
  return datum;
 };
}

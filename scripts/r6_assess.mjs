// Mesh-derived non-adjacent hull checks on samples. Excludes connected torso seams and environmental contacts.
import {parts,controller,describe} from './r6_motion.mjs';
import {overlapHull} from './r6_sweep.mjs';
import {bank} from './r6_bank.mjs';
const pairs=parts.slice(1).flatMap((a,i)=>parts.slice(i+2).map(b=>[a,b]));
export function examiner(rig){
 const buffers={},boxes={};
 for(const k of parts){
  buffers[k]=new Float64Array(rig.hulls[k].length);
  boxes[k]=Array(6);
 }
 return function inspect(){
  rig.root.updateMatrixWorld(true);
  let lowest=Infinity;
  for(const k of parts){
   const e=rig.nodes[k].matrixWorld.elements,v=rig.hulls[k],out=buffers[k];
   let xmin=Infinity,ymin=Infinity,zmin=Infinity,xmax=-Infinity,ymax=-Infinity,zmax=-Infinity;
   for(let i=0;i<v.length;i+=3){
    const x=v[i],y=v[i+1],z=v[i+2];
    const a=out[i]=e[0]*x+e[4]*y+e[8]*z+e[12];
    const b=out[i+1]=e[1]*x+e[5]*y+e[9]*z+e[13];
    const c=out[i+2]=e[2]*x+e[6]*y+e[10]*z+e[14];
    xmin=Math.min(xmin,a);ymin=Math.min(ymin,b);zmin=Math.min(zmin,c);
    xmax=Math.max(xmax,a);ymax=Math.max(ymax,b);zmax=Math.max(zmax,c);
   }
   if(!Number.isFinite(xmin+ymin+zmin+xmax+ymax+zmax))throw Error('Nonfinite R6 geometry');
   boxes[k]=[xmin,ymin,zmin,xmax,ymax,zmax];
   lowest=Math.min(lowest,ymin);
  }
  const hits=[];
  for(const [a,b] of pairs){
   const x=boxes[a],y=boxes[b];
   if([0,1,2].some(i=>x[i+3]<=y[i]||y[i+3]<=x[i]))continue;
   if(overlapHull(buffers[a],buffers[b]))hits.push(a+'/'+b);
  }
  return {hits,lowest,legL:boxes.legL[1],legR:boxes.legR[1]};
 };
}
export function assess(T,body,only){
 const rig=controller(T,body), inspect=examiner(rig),nodes=Object.values(rig.nodes);
 const list=[],fpsList=[24,30,60],sole=new T.Vector3();
 let total=0;
 for(const item of describe()){
  if(only&&!only.includes(item.id))continue;
  const def=bank.get(item.id),result={...item,hits:{},samples:0,largestRotationDeg:0,groundError:0,loadedGap:0,stanceDriftXZ:0,cycleError:0};
  const gap=(p,q)=>p.distanceTo(q);
  for(const fps of fpsList){
   const count=Math.round(item.duration*fps);
   let before=null,leg='',anchor,initial;
   const repeats=item.loop?6:1;
   for(let f=0;f<=count*repeats;f++){
    const last=f===count*repeats;
    const phase=last?1:(f%count)/count,cycle=last?repeats-1:Math.floor(f/count);
    const {loaded,datum,flight}=rig.sample(item.id,phase,cycle);
    // Each cycle is a rigid translation. Validate repeated transforms and seam speed,
    // explicitly sample pair clearance once per unique phase and at the last endpoint.
    if(f<=count||last){
      const check=inspect(),{hits,lowest}=check;
      if(loaded)result.loadedGap=Math.max(result.loadedGap,Math.abs(check['leg'+loaded]-datum));
      for(const pair of hits)result.hits[pair]??={fps,frame:f};
      result.groundError=Math.max(result.groundError,Math.abs(lowest-datum-flight));
    }
    if(loaded){
     const node=rig.nodes['leg'+loaded];
     sole.set(0,-body.torso.position[1],0).applyMatrix4(node.matrixWorld);
     if(loaded!==leg){leg=loaded;anchor=sole.clone()}
     result.stanceDriftXZ=Math.max(result.stanceDriftXZ,Math.hypot(sole.x-anchor.x,sole.z-anchor.z));
    }
    if(before){
     for(const [i,obj] of nodes.entries()){
      const angle=obj.quaternion.angleTo(before[i])*180/Math.PI;
      result.largestRotationDeg=Math.max(result.largestRotationDeg,angle);
      before[i].copy(obj.quaternion);
     }
    }else before=nodes.map(n=>n.quaternion.clone());
    if(!initial)initial=nodes.map(n=>[n.quaternion.clone(),n.position.clone()]);
    if(last&&item.loop)for(const [i,obj] of nodes.entries()){
      result.cycleError=Math.max(result.cycleError,obj.quaternion.angleTo(initial[i][0]),i?gap(obj.position,initial[i][1]):0);
    }
    if(nodes.some(n=>!n.position.toArray().every(Number.isFinite)||Math.abs(n.quaternion.length()-1)>1e-6||n.scale.x!==1||n.scale.y!==1||n.scale.z!==1))throw Error('Invalid rigid pose '+item.id);
    total++;result.samples++;
   }
  }
  if(result.cycleError>1e-5||result.groundError>1e-5||result.loadedGap>.001||result.stanceDriftXZ>.002)throw Error('Failed R6 kinematics '+JSON.stringify(result));
  const reasons=[];
  if(item.note)reasons.push(item.note);
  if(Object.keys(result.hits).length)reasons.push('Check possible overlap at '+Object.keys(result.hits).join(', ')+'.');
  if(result.largestRotationDeg>19)reasons.push('Check fast rotation at the delivery frame rate.');
  result.status=reasons.length?'study':'ready';result.note=reasons.join(' ');
  list.push(result);
 }
 return {version:'1.2',fps:fpsList,cycles:6,total,list};
}

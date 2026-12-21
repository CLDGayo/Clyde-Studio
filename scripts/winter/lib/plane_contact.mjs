// Signed separation from a rigid, arbitrarily tilted contact plane. In support-local units.
// Compute against the rendered vertices, since origins and broad-phase boxes can miss a gap.
export function contact(T,root,support,{underside=false,offset=0,radius=Infinity}={}){
 if(!root?.parent ||!support?.isObject3D||!(radius>0)||!Number.isFinite(offset))throw Error('Invalid contact pair');
 const basis=new T.Matrix4(),point=new T.Vector3(),sample=new T.Vector3(),parentFromPlane=new T.Matrix4(),direction=new T.Vector3();
 const weight=underside?-1:1;
 function measure(){
  support.updateWorldMatrix(true,false);root.updateWorldMatrix(true,true);
  const inv=support.matrixWorld.clone().invert();
  let best=Infinity,part=null,count=0;
  root.traverseVisible(o=>{
   if(!o.isMesh||o.userData.ignoreContact)return;
   if(o.isSkinnedMesh||o.isInstancedMesh||o.morphTargetInfluences?.length)throw Error('Use baked rigid contact geometry');
   const a=o.geometry.getAttribute('position');
   basis.multiplyMatrices(inv,o.matrixWorld);
   for(let i=0;i<a.count;i++){
    point.fromBufferAttribute(a,i).applyMatrix4(basis);
    if(point.x*point.x+point.z*point.z>radius*radius)continue;
    count++;
    const d=weight*(point.y-offset);
    if(d<best){best=d;part=o.name||o.parent.name||'mesh';sample.copy(point)}
   }
  });
  if(!Number.isFinite(best))return {supported:false,points:count,gap:null};
  return {supported:true,points:count,gap:best,point:sample.toArray(),part};
 }
 function place(){
  const before=measure();
  if(!before.supported)throw Error('No support under the selected mesh');
  parentFromPlane.copy(root.parent.matrixWorld).invert().multiply(support.matrixWorld);
  direction.set(0,-weight*before.gap,0).applyMatrix3(new T.Matrix3().setFromMatrix4(parentFromPlane));
  root.position.add(direction);root.updateMatrix();
  return {before,after:measure()};
 }
 return {measure,place};
}
export function cameraAudit(samples,{threshold=12}={}){
 if(!Array.isArray(samples)||samples.length<2||!Number.isFinite(threshold)||threshold<=0)throw Error('Expected a shot and angle limit');
 const issues=[];let max=0,at=null,previous=null;
 for(const {index,orientation:q} of samples){
  if(!Number.isInteger(index)||q.length!==4||!q.every(Number.isFinite)||Math.abs(Math.hypot(...q)-1)>.0001)throw Error('Invalid camera quaternion');
  if(previous){
   if(previous.index!==index-1)throw Error('Missing frame');
   const dot=Math.abs(q.reduce((s,a,i)=>s+a*previous.orientation[i],0));
   const degrees=360/Math.PI*Math.acos(Math.min(1,dot));
   if(degrees>max){max=degrees;at=index}
   if(degrees>threshold)issues.push({index,degrees});
  }
  previous={index,orientation:q};
 }
 return {at,max_degrees_per_frame:max,threshold,issues};
}

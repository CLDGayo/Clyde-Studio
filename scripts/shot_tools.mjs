// Aspect-safe camera placement and per-frame pose baking. Import THREE from the take.
export function compose(T,camera,eye,aim,{sourceAspect=.75,aspect=camera.aspect,margin=.065,points=[],fixedPull,collect}={}){
  if(!(aspect>0&&sourceAspect>0&&margin>=0&&margin<.5))throw Error('Invalid camera gate');
  const target=new T.Vector3(...aim),delta=new T.Vector3(...eye).sub(target);
  if(!delta.lengthSq())throw Error('Degenerate view');
  camera.aspect=aspect;camera.updateProjectionMatrix();
  camera.position.copy(target).addScaledVector(delta,Math.max(1,sourceAspect/aspect));
  camera.lookAt(target);camera.updateMatrixWorld(true);
  const edge=1-2*margin,tan=Math.tan(camera.fov*Math.PI/360)/camera.zoom;
  let pull=0;
  for(const p of points){
    const v=new T.Vector3(...p).applyMatrix4(camera.matrixWorldInverse);
    pull=Math.max(pull,v.z+Math.max(camera.near,Math.abs(v.x)/(edge*tan*aspect),Math.abs(v.y)/(edge*tan)));
  }
  if(collect)collect(pull);
  if(fixedPull!==undefined){
    if(!Number.isFinite(fixedPull)||fixedPull<0||fixedPull+.00001<pull)throw Error('Recompute the shot fit after a pose change');
    pull=fixedPull;
  }
  if(pull>0)camera.translateZ(pull+.0001);
  camera.updateMatrixWorld(true);
  return points.map(p=>{
    const q=new T.Vector3(...p).project(camera);
    if(![q.x,q.y,q.z].every(Number.isFinite)||Math.max(Math.abs(q.x),Math.abs(q.y))>edge+1e-5||Math.abs(q.z)>1)
      throw Error('Action outside camera frustum');
    return q.toArray();
  });
}

export function bakeAction(T,objects,frameCount,fps,sample){
  if(!(Number.isSafeInteger(frameCount)&&frameCount>1&&Number.isFinite(fps)&&fps>0))throw Error('Invalid sample range');
  if(new Set(objects.map(o=>o.name)).size!==objects.length||objects.some(o=>!o.name))
    throw Error('Animated nodes need unique nonempty names');
  const times=new Float32Array(frameCount), tracks=[];
  for(const o of objects) for(const channel of ['position','quaternion','scale']){
    const quat=channel==='quaternion',d=quat?4:3;
    tracks.push({o,channel,quat,d,values:new Float32Array(frameCount*d)});
  }
  for(let i=0;i<frameCount;i++){
    sample(i/fps,i);times[i]=i/fps;
    for(const {o,channel,quat,d,values:a} of tracks){
      const k=i*d;
      if(quat)o.quaternion.normalize();
      o[channel].toArray(a,k);
      for(let j=0;j<d;j++)if(!Number.isFinite(a[k+j]))throw Error('Invalid pose '+o.name+' sample '+i);
      if(i&&quat&&a[k]*a[k-4]+a[k+1]*a[k-3]+a[k+2]*a[k-2]+a[k+3]*a[k-1]<0)
        for(let j=0;j<4;j++)a[k+j]*=-1;
    }
  }
  const keys=[];
  for(const {o,channel,quat,d,values} of tracks){
    if(!values.some((a,i)=>a!==values[i%d]))continue;
    const Key=quat?T.QuaternionKeyframeTrack:T.VectorKeyframeTrack;
    keys.push(new Key(o.uuid+'.'+channel,times,values));
  }
  if(!keys.length)throw Error('Empty timeline');
  return new T.AnimationClip('Action',(frameCount-1)/fps,keys);
}

// Pass the same setup for each frame on both passes. A single pull per shot prevents
// the camera from chasing an oscillating head, hand or carried prop.
export function fitShot(T,camera,frames,view){
  if(!Number.isSafeInteger(frames)||frames<1)throw Error('Invalid shot length');
  let fixedPull=0;
  for(let i=0;i<frames;i++){
    const {eye,aim,...setup}=view(i);
    compose(T,camera,eye,aim,{...setup,collect:d=>{fixedPull=Math.max(fixedPull,d)}});
  }
  return fixedPull;
}

// Use the eight transformed corners of each rigid part, including costume and props.
// For skinning or morph targets the caller must supply evaluated bounds separately.
export function rigidBounds(T,root){
  root.updateWorldMatrix(true,true);
  const points=[],v=new T.Vector3();
  root.traverseVisible(o=>{
    if(!o.isMesh)return;
    if(o.isSkinnedMesh||o.isInstancedMesh||o.morphTargetInfluences)
      throw Error('Use per-frame deformed or instance bounds for '+o.name);
    if(!o.geometry.boundingBox)o.geometry.computeBoundingBox();
    const {min,max}=o.geometry.boundingBox;
    for(let i=0;i<8;i++)points.push(v.set(i&1?max.x:min.x,i&2?max.y:min.y,i&4?max.z:min.z)
      .applyMatrix4(o.matrixWorld).toArray());
  });
  if(!points.length)throw Error('No rigid geometry');
  return points;
}

// Projection uses GL clip coordinates, captions use normalized top-left coordinates.
export function captionBounds(frame,shot,ndc){
  if(!Number.isSafeInteger(frame)||frame<1||!shot||!ndc.length)throw Error('Missing caption framing');
  const lo=[1,1],hi=[0,0];
  for(const [x,y] of ndc){
    if(!(Math.abs(x)<=1&&Math.abs(y)<=1))throw Error('Protected action clipped');
    const uv=[(1+x)/2,(1-y)/2];
    for(let i=0;i<2;i++){lo[i]=Math.min(lo[i],uv[i]);hi[i]=Math.max(hi[i],uv[i]);}
  }
  return {f:frame,shot,actorAndProp:[...lo,...hi]};
}

import {captureMask} from './shape_mask.mjs';
// Shot-local diagnostics only. Do not mutate a camera, a take or a repair ledger.
function raster(size){
  if(!Array.isArray(size)||size.length!==2||!size.every(x=>Number.isSafeInteger(x)&&x>0)
    ||size[0]*size[1]>67108864)throw Error('Invalid measurement raster');
  return size;
}
function point(p){
  if(!Array.isArray(p)||p.length!==2||!p.every(Number.isFinite))throw Error('Expected pixel coordinates');
  return p;
}

// One closed, visible contour in top-left pixel coordinates, sampled at pixel centers.
export function traceMask(size,vertices){
  const [w,h]=raster(size);
  if(!Array.isArray(vertices)||vertices.length<3)throw Error('Need an outline');
  for(const p of vertices){
    const [x,y]=point(p);
    if(x<0||x>w||y<0||y>h)throw Error('Outline outside frame');
  }
  const out=new Uint8Array(w*h);
  for(let y=0;y<h;y++){
    const hits=[];
    let [x0,y0]=vertices.at(-1);
    for(const [x1,y1] of vertices){
      if((y0>y+.5)!==(y1>y+.5))hits.push(x0+(x1-x0)*(y+.5-y0)/(y1-y0));
      x0=x1;y0=y1;
    }
    hits.sort((a,b)=>a-b);
    for(let i=0;i<hits.length;i+=2)out.fill(1,y*w+Math.ceil(hits[i]-.5),y*w+Math.ceil(hits[i+1]-.5));
  }
  if(!out.includes(1))throw Error('Empty outline');
  return out;
}
function cameraRaster(camera,size){
  const [w,h]=raster(size);
  if(!camera?.isPerspectiveCamera||Math.abs(camera.aspect-w/h)>1e-6)throw Error('Perspective camera/raster mismatch');
  return [w,h];
}
export function projectPixel(camera,world,size){
  const [w,h]=cameraRaster(camera,size);
  const v=world.clone().applyMatrix4(camera.matrixWorldInverse);
  if(-v.z<camera.near||-v.z>camera.far)return null;
  v.applyMatrix4(camera.projectionMatrix);
  return point([(v.x+1)*w/2,(1-v.y)*h/2]);
}
// A single local rotation suggestion for a blocked shot. Check other anchors before using it.
export function aimOffset(T,camera,from,to,size){
  const [w,h]=cameraRaster(camera,size);
  function ray(p){
    const [x,y]=point(p);
    return new T.Vector3(2*x/w-1,1-2*y/h,0).applyMatrix4(camera.projectionMatrixInverse).normalize();
  }
  return new T.Quaternion().setFromUnitVectors(ray(to),ray(from));
}

function bounds(mask,w,h){
  if(!(mask instanceof Uint8Array)||mask.length!==w*h)throw Error('Expected 0/1 mask at locked size');
  let l=w,t=h,r=-1,b=-1,area=0;
  for(let i=0;i<mask.length;i++)if(mask[i]){
    if(mask[i]!==1)throw Error('Mask must be binary');
    const x=i%w,y=Math.floor(i/w);
    l=Math.min(l,x);t=Math.min(t,y);r=Math.max(r,x);b=Math.max(b,y);area++;
  }
  return area?{center:[(l+r+1)/2,(t+b+1)/2],width:r+1-l,height:b+1-t,area}:null;
}
function overlap(a,b){
  let both=0,union=0;
  for(let i=0;i<a.length;i++){both+=a[i]&b[i];union+=a[i]|b[i];}
  return union?both/union:0;
}
// Preserve aspect when comparing outlines independently of camera centering and scale.
function centered(mask,box,w,h){
  const side=128,step=Math.max(box.width,box.height)/side,[cx,cy]=box.center;
  const out=new Uint8Array(side*side);
  // When reducing, project each occupied pixel so a narrow mast or handle survives.
  if(step>1){
    for(let i=0;i<mask.length;i++)if(mask[i]){
      const x=Math.floor((i%w+.5-cx)/step+side/2);
      const y=Math.floor((Math.floor(i/w)+.5-cy)/step+side/2);
      out[y*side+x]=1;
    }
    return out;
  }
  for(let i=0;i<out.length;i++){
    const x=Math.floor(cx+((i%side)+.5-side/2)*step);
    const y=Math.floor(cy+(Math.floor(i/side)+.5-side/2)*step);
    if(x>=0&&x<w&&y>=0&&y<h)out[i]=mask[y*w+x];
  }
  return out;
}

const defaults={length:.05,outline:.8,overlap:.7,center:.035,span:.1,landmark:.03,water:.04,peak:.08};
const order=['geometry','silhouette','framing','water'];
function measure(goal,view,limits){
  const [w,h]=raster(goal.size);
  raster(view.size);
  if(goal.shot!==view.shot||goal.frame!==view.frame||view.size[0]!==w||view.size[1]!==h)
    throw Error('Mismatched shot, frame or raster');
  const missing=[],issues=[],metrics=[];
  const measurements={lengths:{},masks:{},landmarks:{},water:{}};
  const check=(category,id,key,value,budget,slack)=>{
    if(!Number.isFinite(value))throw Error('Nonfinite result');
    const row={category,id,key,value,budget,slack};
    metrics.push(row);
    if(value>budget+1e-10)issues.push(row);
  };
  for(const [id,want] of Object.entries(goal.lengths??{})){
    const got=view.lengths?.[id];
    if(!Number.isFinite(want)||want<=0)throw Error('Nonpositive design length');
    if(got==null){missing.push('geometry/'+id);continue;}
    if(!Number.isFinite(got)||got<0)throw Error('Invalid actual length');
    const relative=(got-want)/want;
    measurements.lengths[id]={want,got,relative};
    check('geometry',id,'lengthError',Math.abs(relative),limits.length,.005);
  }
  for(const [id,a] of Object.entries(goal.masks??{})){
    const b=view.masks?.[id],target=bounds(a,w,h);
    if(!target)throw Error('Empty target mask');
    const actual=b==null?null:bounds(b,w,h);
    if(!actual){missing.push('silhouette/'+id);continue;}
    const dx=actual.center[0]-target.center[0],dy=actual.center[1]-target.center[1];
    const span=Math.max(actual.width,actual.height)/Math.max(target.width,target.height)-1;
    const outline=overlap(centered(a,target,w,h),centered(b,actual,w,h)),raw=overlap(a,b);
    measurements.masks[id]={target,actual,dx,dy,span,outline,overlap:raw};
    check('silhouette',id,'outlineLoss',1-outline,1-limits.outline,.015);
    check('framing',id,'centerError',Math.hypot(dx/w,dy/h),limits.center,.005);
    check('framing',id,'spanError',Math.abs(span),limits.span,.01);
    check('framing',id,'overlapLoss',1-raw,1-limits.overlap,.015);
  }
  for(const [id,p] of Object.entries(goal.landmarks??{})){
    const [x,y]=point(p),q=view.landmarks?.[id];
    if(q==null){missing.push('framing/'+id);continue;}
    const [u,v]=point(q);
    measurements.landmarks[id]={dx:u-x,dy:v-y,distancePx:Math.hypot(u-x,v-y)};
    check('framing',id,'anchorError',Math.hypot((u-x)/w,(v-y)/h),limits.landmark,.005);
  }
  for(const [id,{points,edge='top'}] of Object.entries(goal.water??{})){
    if(!Array.isArray(points)||points.length<3||!['top','bottom'].includes(edge))throw Error('Need at least three edge samples');
    const mask=view.masks?.[id],ys=[],seen=new Set();
    if(mask!=null)bounds(mask,w,h);
    for(const p of points){
      const [x,y]=point(p);
      if(!Number.isInteger(x)||x<0||x>=w||seen.has(x)||y<0||y>=h)throw Error('Invalid water sample');
      seen.add(x);
      let row=edge==='top'?0:h-1;
      while(mask&&row>=0&&row<h&&!mask[row*w+x])row+=edge==='top'?1:-1;
      ys.push(mask&&row>=0&&row<h?row:null);
    }
    if(ys.includes(null)){missing.push('water/'+id);continue;}
    const errors=ys.map((y,i)=>y-points[i][1]),mean=a=>a.reduce((x,y)=>x+y,0)/a.length;
    const meanAbsPx=mean(errors.map(Math.abs)),peakPx=errors.reduce((n,y)=>Math.max(n,Math.abs(y)),0);
    measurements.water[id]={ys,meanAbsPx,peakPx,signedPx:mean(errors)};
    check('water',id,'meanEdgeError',meanAbsPx/h,limits.water,.005);
    check('water',id,'peakEdgeError',peakPx/h,limits.peak,.01);
  }
  if(!metrics.length&&!missing.length)throw Error('No planned measurements');
  return {measurements,issues,metrics,missing};
}

// Compare both samples against the same target. Missing evidence takes precedence over polish.
export function checkLayout(goal,blocking,detail){
  if(!((typeof goal.shot==='string'&&goal.shot.trim())||Number.isSafeInteger(goal.shot))
    ||!Number.isSafeInteger(goal.frame)||goal.frame<0)throw Error('Need shot and absolute frame');
  const limits={...defaults,...goal.limits};
  for(const [key,x] of Object.entries(limits))
    if(!Object.hasOwn(defaults,key)||!Number.isFinite(x)||x<0||x>1)throw Error('Invalid limit '+key);
  const base=measure(goal,blocking,limits),current=detail===undefined?base:measure(goal,detail,limits);
  const missing=[...new Set([...base.missing,...current.missing])],regressions=[];
  if(detail!==undefined&&!missing.length){
    for(const [i,row] of current.metrics.entries()){
      const previous=base.metrics[i].value;
      if(row.value>previous+row.slack+1e-10)regressions.push({...row,previous});
    }
  }
  const priority=missing.length?'unverified':
    order.find(name=>[...current.issues,...regressions].some(row=>row.category===name))??'detail';
  return {shot:goal.shot,frame:goal.frame,size:goal.size,limits,priority,missing,regressions,
    issues:current.issues,measurements:current.measurements};
}

// Use evaluated scene points or explicit world-space Vector3s, never an undeformed AABB.
export function captureLayout(T,renderer,scene,camera,{shot,frame,size},bindings){
  const [width,height]=cameraRaster(camera,size);
  scene.updateMatrixWorld(true);
  camera.updateWorldMatrix(true,false);
  function world(obj){
    if(obj==null)return null;
    if(obj.isVector3)return obj;
    if(!obj.isObject3D)throw Error('Expected a world vector or a named scene node');
    let parent=obj;
    while(parent&&parent!==scene)parent=parent.parent;
    if(!parent)throw Error('Detached marker');
    return obj.getWorldPosition(new T.Vector3());
  }
  const collect=(rows,fn)=>Object.fromEntries(Object.entries(rows??{}).map(([id,v])=>[id,fn(v)]));
  const lengths=collect(bindings.spans,([a,b])=>{
    const start=world(a),end=world(b);
    return start&&end?start.distanceTo(end):null;
  });
  const landmarks=collect(bindings.landmarks,node=>{
    const v=world(node);
    return v?projectPixel(camera,v,size):null;
  });
  const masks=collect(bindings.roots,root=>root==null?null:captureMask(T,renderer,scene,camera,root,width,height));
  return {shot,frame,size,lengths,landmarks,masks};
}

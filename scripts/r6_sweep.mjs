// Kreelux 1.2. A finite posture index, never a substitute for posed mesh or motion checks.
// const index=buildSweep(THREE, body); save JSON.stringify(index) and reload it for the next shot.
// const {angles,clear,overlaps}=lookupSweep(index,[13,13,4,4,4,4]); // anatomical zero
// const firstClearId=clearPoses(index).next().value;
const ORDER=['torso','head','armL','armR','legL','legR'];
const PAIRS=ORDER.slice(1).flatMap((a,i)=>ORDER.slice(i+2).map(b=>[a,b]));
const FORMAT='kreelux-r6-hull-2';
const EPS=1e-7;  // metre tolerance for touching planes
const RAD=Math.PI/180;
const degrees={
  head:{pitch:[-20,0,25],yaw:[-60,0,60],roll:[-20,0,20]},
  torso:{pitch:[-25,0,35],yaw:[-35,0,35],roll:[-20,0,20]},
  arm:{forward:[-60,0,30,60,90,135,180],outward:[-20,0,45]},
  leg:{forward:[-45,0,30,60,90],outward:[-15,0,30]}
};
const upper=k=>k==='head'||k.startsWith('arm');
export function r6Grid(){
  function axial({pitch,yaw,roll}){
    return pitch.flatMap(x=>yaw.flatMap(y=>roll.map(z=>[x,y,z])));
  }
  function limb({forward,outward},sign){
    return forward.flatMap(x=>outward.map(z=>[-x||0,0,sign*z||0]));
  }
  return {torso:axial(degrees.torso),head:axial(degrees.head),armL:limb(degrees.arm,1),
    armR:limb(degrees.arm,-1),legL:limb(degrees.leg,1),legR:limb(degrees.leg,-1)};
}

function vec(values){
  if(!Array.isArray(values)||values.length!==3||![values[0],values[1],values[2]].every(Number.isFinite))
    throw Error('Expected a finite XYZ triple');
  return values;
}
function geometry(body){
  return Object.fromEntries(ORDER.map(k=>{
    const part=body[k],min=vec(part.min),max=vec(part.max);
    if(min.some((x,i)=>x>=max[i]))throw Error('Invalid local bounds for '+k);
    const result={position:vec(part.position).slice(),min:min.slice(),max:max.slice()};
    if(part.hull!=null){
      if(!Array.isArray(part.hull)||part.hull.length<4)throw Error('Missing hull vertices for '+k);
      result.hull=part.hull.map(row=>{
        if(vec(row).some((x,i)=>x<min[i]-EPS||x>max[i]+EPS))throw Error('Hull outside bounds for '+k);
        return row;
      });
    }
    return [k,result];
  }));
}
function rotation(T,angles){
  const [x,y,z]=vec(angles);
  return new T.Quaternion().setFromEuler(new T.Euler(x*RAD,y*RAD,z*RAD,'XYZ'));
}
function box(T,body,k,angles,parentQ){
  const {min,max,position}=body[k], pivot=new T.Vector3(...position),q=rotation(T,angles);
  if(upper(k)){
    pivot.applyQuaternion(parentQ).add(new T.Vector3(...body.torso.position));
    q.premultiply(parentQ);
  }
  const center=new T.Vector3(...min).add(new T.Vector3(...max)).multiplyScalar(.5).applyQuaternion(q).add(pivot);
  const axes=[new T.Vector3(1,0,0),new T.Vector3(0,1,0),new T.Vector3(0,0,1)];
  for(const axis of axes)axis.applyQuaternion(q);
  const local=body[k].hull;
  let hull;
  if(local){
    hull=new Float64Array(3*local.length);
    const v=new T.Vector3();
    for(let i=0;i<local.length;i++)v.fromArray(local[i]).applyQuaternion(q).add(pivot).toArray(hull,3*i);
  }
  return {center,axes,half:min.map((v,i)=>(max[i]-v)/2),hull};
}
function radius(b,axis){
  return b.half[0]*Math.abs(axis.dot(b.axes[0]))+b.half[1]*Math.abs(axis.dot(b.axes[1]))
    +b.half[2]*Math.abs(axis.dot(b.axes[2]));
}
// Three face normals of each box and all nine cross products of edges.
// A separating plane or contact within EPS means no penetration on this pair.
function boxHit(a,b){
  const d=b.center.clone().sub(a.center);
  function separates(n){
    return Math.abs(n.dot(d))+EPS>=radius(a,n)+radius(b,n);
  }
  if(a.axes.some(separates)||b.axes.some(separates))return false;
  const n=d.clone();
  for(const x of a.axes)for(const y of b.axes){
    n.crossVectors(x,y);
    if(n.lengthSq()>1e-20&&separates(n.normalize()))return false;
  }
  return true;
}
const sub=(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]];
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const neg=a=>[-a[0],-a[1],-a[2]];
function furthest(points,d){
  let best=-Infinity,j=-1;
  const x=d[0],y=d[1],z=d[2];
  for(let i=0;i<points.length;i+=3){
    const v=points[i]*x+points[i+1]*y+points[i+2]*z;
    if(!Number.isFinite(v))throw Error('Nonfinite hull projection');
    if(v>best){best=v;j=i;}
  }
  return [points[j],points[j+1],points[j+2]];
}
// GJK search directions for the Minkowski difference. Newest point A comes first.
// The simplex only chooses the next direction. It never declares separation by itself.
function line(s,a,b,ao,ab){
  s.length=1;
  if(dot(ab,ao)<=0)return ao;
  s.push(b);
  return cross(cross(ab,ao),ab);
}
function triangle(s,a,b,c,ao){
  const ab=sub(b,a),ac=sub(c,a),normal=cross(ab,ac);
  if(dot(cross(normal,ac),ao)>0){
    if(dot(ac,ao)>0)return line(s,a,c,ao,ac);
    return line(s,a,b,ao,ab);
  }
  if(dot(cross(ab,normal),ao)>0)return line(s,a,b,ao,ab);
  s.length=3;s[1]=b;s[2]=c;
  return dot(normal,ao)>=0?normal:neg(normal);
}
function search(s){
  const [a,b,c,d]=s,ao=neg(a);
  if(s.length===1)return ao;
  if(s.length===2)return line(s,a,b,ao,sub(b,a));
  if(s.length===3)return triangle(s,a,b,c,ao);
  for(const [p,q,r] of [[b,c,d],[c,d,b],[d,b,c]]){
    const normal=cross(sub(p,a),sub(q,a));
    if(dot(normal,ao)*dot(normal,sub(r,a))<0)return triangle(s,a,p,q,ao);
  }
  return null;
}

// Input is two flat buffers of transformed convex-hull vertices in metres.
// False requires a verified separating direction (or contact within EPS).
// Degeneracy, containment and iteration exhaustion conservatively return true.
export function overlapHull(a,b){
  if(!(a instanceof Float64Array&&b instanceof Float64Array)||!a.length||!b.length||a.length%3||b.length%3)
    throw Error('Expected nonempty Float64Array XYZ triples');
  const simplex=[];
  let d=sub(b,a);
  if(dot(d,d)<1e-26)d=[1,0,0];
  for(let step=0;step<32;step++){
    const support=sub(furthest(a,d),furthest(b,neg(d)));
    if(dot(support,d)<=EPS*Math.sqrt(dot(d,d)))return false;
    simplex.unshift(support);
    d=search(simplex);
    if(!d||dot(d,d)<1e-26)return true;
  }
  return true;
}
function penetrates(a,b,stats){
  if(!boxHit(a,b))return false;
  if(!a.hull||!b.hull)return true;
  if(stats)stats.hullTests++;
  if(overlapHull(a.hull,b.hull))return true;
  if(stats)stats.hullClears++;
  return false;
}
function intersections(T,body,angles){
  const torso=rotation(T,angles.torso),boxes={};
  for(const k of ORDER.slice(1))boxes[k]=box(T,body,k,angles[k],torso);
  return PAIRS.filter(([a,b])=>penetrates(boxes[a],boxes[b])).map(pair=>pair.join('/'));
}
// Continuous inputs, no rounding to a grid index. Each named value is a local XYZ degree triple.
export function directCheck(T,body,angles){
  return intersections(T,geometry(body),angles);
}

function table(T,body,grid){
  const pairs={};
  const stats={satTests:0,hullTests:0,hullClears:0};
  // Upper/upper relations cancel torso rotation, lower/lower relations are independent of it.
  // Cross-group relations require one table for each torso orientation.
  const legs={};
  for(const k of ['legL','legR'])legs[k]=grid[k].map(row=>box(T,body,k,row));
  for(const [t,angles] of grid.torso.entries()){
    const torso=rotation(T,angles),boxes={...legs};
    for(const k of ['head','armL','armR'])boxes[k]=grid[k].map(row=>box(T,body,k,row,torso));
    for(const [a,b] of PAIRS){
      const dependent=upper(a)!==upper(b);
      if(t&&!dependent)continue;
      const item=pairs[a+'/'+b]??={dependent,rows:[]};
      item.rows.push(boxes[a].map(left=>{
        let mask=0;
        for(const [j,right] of boxes[b].entries()){
          stats.satTests++;
          if(!penetrates(left,right,stats))mask|=1<<j;
        }
        return mask;
      }));
    }
  }
  return {pairs,...stats};
}
function popcount(x){
  let count=0;
  for(;x;x&=x-1)count++;
  return count;
}
// For each partial posture, intersect the masks of compatible right legs. The mask's
// population counts that complete row exactly once, including angle choices that alias visually.
function* rows({grid:g,pairs:p}){
  const pair=(a,b,t=0)=>p[a+'/'+b].rows[t];
  const aHead=pair('head','armL'),bHead=pair('head','armR'),armPair=pair('armL','armR'),legPair=pair('legL','legR');
  const H=g.head.length,A=g.armL.length,B=g.armR.length,L=g.legL.length,R=g.legR.length;
  for(let t=0;t<g.torso.length;t++){
    const hl=pair('head','legL',t),hr=pair('head','legR',t);
    const al=pair('armL','legL',t),ar=pair('armL','legR',t);
    const bl=pair('armR','legL',t),br=pair('armR','legR',t);
    for(let h=0;h<H;h++)for(let a=0;a<A;a++){
      if(!(aHead[h]&(1<<a)))continue;
      const validB=bHead[h]&armPair[a];
      for(let b=0;b<B;b++){
        if(!(validB&(1<<b)))continue;
        const left=hl[h]&al[a]&bl[b],right=hr[h]&ar[a]&br[b];
        if(!left||!right)continue;
        const offset=(((t*H+h)*A+a)*B+b)*L;
        for(let l=0;l<L;l++){
          const mask=right&legPair[l];
          if((left&(1<<l))&&mask)yield [(offset+l)*R,mask];
        }
      }
    }
  }
}
function validateIndex(index){
  if(index?.format!==FORMAT||!Number.isSafeInteger(index.summary?.total))throw Error('Wrong R6 index');
}
export function* clearPoses(index){
  validateIndex(index);
  for(const [base,mask] of rows(index)){
    for(let v=mask;v;v&=v-1)yield base+31-Math.clz32(v&-v);
  }
}

export function lookupSweep(index,key){
  validateIndex(index);
  const {grid,pairs}=index;
  let indices=key;
  if(!Array.isArray(key)){
    if(!Number.isSafeInteger(key)||key<0||key>=index.summary.total)throw Error('Pose ID outside grid');
    let remaining=key;
    indices=Array(ORDER.length);
    for(let i=ORDER.length-1;i>=0;i--){
      const radix=grid[ORDER[i]].length;
      indices[i]=remaining%radix;remaining=Math.floor(remaining/radix);
    }
  }
  if(indices.length!==ORDER.length)throw Error('Expected six indices');
  const angles={},ids={};
  let id=0;
  for(const [i,k] of ORDER.entries()){
    const j=indices[i];
    if(!Number.isSafeInteger(j)||j<0||j>=grid[k].length)throw Error('Out-of-range index for '+k);
    id=id*grid[k].length+j;ids[k]=j;angles[k]=grid[k][j].slice();
  }
  const overlaps=[];
  for(const [a,b] of PAIRS){
    const name=a+'/'+b,item=pairs[name],mask=item.rows[item.dependent?ids.torso:0][ids[a]];
    if(!Number.isSafeInteger(mask)||mask<0||mask>=2**grid[b].length)throw Error('Invalid bitset for '+name);
    if(!(mask&(1<<ids[b])))overlaps.push(name);
  }
  return {id,indices:indices.slice(),angles,clear:!overlaps.length,overlaps};
}

// Independent five-degree sweeps about neutral include limb twist. These samples are
// diagnostic stress tests, with repeated neutral samples excluded from the Cartesian count.
function axisProbes(T,body){
  const limits={head:[[-35,35],[-90,90],[-30,30]],torso:[[-45,60],[-60,60],[-40,40]],
    arm:[[-180,90],[-90,90],[-45,135]],leg:[[-110,55],[-40,40],[-25,75]]};
  const angles=Object.fromEntries(ORDER.map(k=>[k,[0,0,0]])),axes={};
  let samples=0;
  for(const k of ORDER){
    const ranges=limits[k]??limits[k.slice(0,3)];
    for(const [i,[low,high]] of ranges.entries()){
      const [start,end]=i===2&&k.endsWith('R')?[-high,-low]:[low,high],overlapBits=[];
      for(let angle=start;angle<=end;angle+=5){
        angles[k][i]=angle;samples++;
        const hits=intersections(T,body,angles);
        overlapBits.push(PAIRS.reduce((bits,p,j)=>hits.includes(p.join('/'))?bits|1<<j:bits,0));
      }
      angles[k][i]=0;
      axes[k+'.'+'XYZ'[i]]={start,end,overlapBits};
    }
  }
  return {step:5,samples,pairOrder:PAIRS.map(pair=>pair.join('/')),axes};
}

export function buildSweep(T,source,customGrid){
  const body=geometry(source),grid={};
  const input=customGrid??r6Grid();
  let total=1;
  for(const k of ORDER){
    const choices=input[k];
    if(!Array.isArray(choices)||choices.length<1||choices.length>30)throw Error('Need 1 to 30 choices for '+k);
    grid[k]=Array.from(choices,triple=>vec(triple).slice());
    if(new Set(grid[k].map(q=>q.join(','))).size!==choices.length)throw Error('Repeated angles for '+k);
    total*=choices.length;
  }
  const {pairs,satTests,hullTests,hullClears}=table(T,body,grid);
  const bounds=Object.fromEntries(ORDER.map(k=>{
    const {min,max,position,hull}=body[k];
    return [k,{min,max,position,hullVertices:hull?.length??0}];
  }));
  const index={version:'1.2',format:FORMAT,body:bounds,order:ORDER.slice(),grid,pairs,
    units:'Metres. Local Three.js XYZ degrees. +X pitches head and torso down. Limb forward is -X, outward is left +Z or right -Z.',
    scope:'Ten nonadjacent pairs. OBB SAT plus convex-hull separation where both hulls are supplied. Possible overlap includes inconclusive searches. No seams, exact surfaces, contact, balance, timing, props or environment validation.',
    encoding:'Zero-based mixed-radix IDs with legR fastest. Each pair row stores the compatible second-part indices as set bits. Only cross-group pairs depend on torso orientation.',
    toleranceMetres:EPS};
  if(!customGrid){
    index.axisChoices=JSON.parse(JSON.stringify(degrees));
    index.singleAxis=axisProbes(T,body);
  }
  let clear=0;
  for(const [,mask] of rows(index))clear+=popcount(mask);
  const byPair={};
  for(const [name,item] of Object.entries(pairs)){
    const [a,b]=name.split('/');
    const combinations=grid[a].length*grid[b].length*item.rows.length;
    const ok=item.rows.flat().reduce((n,v)=>n+popcount(v),0);
    byPair[name]=(combinations-ok)*(total/combinations);
  }
  index.summary={total,clear,overlapping:total-clear,byPair,satTests,hullTests,hullClears,
    neutralOverlaps:intersections(T,body,Object.fromEntries(ORDER.map(k=>[k,[0,0,0]])))};
  return index;
}

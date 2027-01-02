// node tests/test_quay_town.mjs /path/to/project-with-three
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {resolve} from 'node:path';
import {quayTown} from '../scripts/quay_town.mjs';
import {fov} from '../scripts/film_camera.mjs';
const T=createRequire(resolve(process.argv[2]||'.','package.json'))('three');

// The flat town of older videos stays the same to the last corner and colour.
const flat=quayTown(T,new T.Scene()),sum=createHash('sha256');
flat.root.traverse(o=>{if(o.isMesh){
  sum.update(o.name+JSON.stringify([o.material.roughness,o.material.metalness,o.material.emissiveIntensity,o.castShadow,o.receiveShadow]));
  for(const a of [...Object.values(o.geometry.attributes),o.geometry.index])sum.update(Array.from(a.array,v=>Math.round(v*1e3)).join());
  if(o.material.map)sum.update(o.material.map.image.data);
}});
assert.equal(sum.digest('hex').slice(0,16),'5280c7ce5dbdcbf3');
assert.deepEqual(Object.keys(flat),['root','animated','update','stats']);

const eye=[1,1.6,-120],scene=new T.Scene(),town=quayTown(T,scene,{hill:true,eyes:[eye]}),{stats}=town;
scene.updateMatrixWorld(true);
const named=(root,kind)=>{const found=[];root.traverse(o=>{if(o.name.startsWith(kind))found.push(o);});return found;};
const houses=named(scene,'HOUSE_'),triangles=o=>o.geometry.index.count/3,at=o=>o.getWorldPosition(new T.Vector3());
assert.equal(new Set(houses.map(o=>o.name)).size,stats.houses);
assert.deepEqual(quayTown(T,new T.Scene(),{hill:true,eyes:[eye]}).stats,stats);
assert.throws(()=>quayTown(T,new T.Scene(),{hill:true,eyes:[]}),RangeError);
assert.throws(()=>quayTown(T,new T.Scene(),{hill:true,eyes:[[0,NaN,0]]}),RangeError);

// Eight shapes, each in three versions by distance, and copies share one mesh.
const kinds=new Map();
for(const o of houses){
  const {shape,version,windows}=o.userData,away=at(o).distanceTo(new T.Vector3(...eye));
  assert.equal(version,away<30?'near':away<90?'middle':'far');
  assert.ok(triangles(o)<={near:20000,middle:4000,far:800}[version],`${o.name} ${shape} ${version} has ${triangles(o)} triangles`);
  assert.ok(windows>0,o.name+' has no windows');
  kinds.set(shape,(kinds.get(shape)??new Set()).add(version));
}
assert.ok(kinds.size>=8);assert.equal(kinds.size,stats.shapes);
assert.ok([...kinds.values()].filter(v=>v.size===3).length>=3);
assert.ok(new Set(houses.map(o=>o.geometry)).size<houses.length/3);

// Every corner has a direction of its own, or the scene file and Blender shade it wrong.
scene.traverse(o=>{const n=o.geometry?.attributes.normal;for(const i of new Set(o.geometry?.index.array))assert.ok(Math.abs(Math.hypot(n.getX(i),n.getY(i),n.getZ(i))-1)<1e-3,`${o.name} ${o.userData.shape} corner ${i} has no normal`);});

// Everything stands on the one height function, and a person can walk from the quay to the top street.
for(const o of houses){const p=at(o);assert.ok(Math.abs(p.y-town.height(p.x,p.z))<1e-6,o.name+' floats');}
for(const o of named(scene,'TREE_')){const p=at(o),up=p.y-town.height(p.x,p.z);assert.ok(up<.3*o.scale.y&&up>-.35,o.name+' floats');}   // a trunk goes .3 m down
assert.equal(town.height(5,-40),0);
for(const {foot,head} of town.stairs){
  let last=town.height(...foot),climbed=last;
  for(let i=1;i<=400;i++){
    const y=town.height(foot[0]+(head[0]-foot[0])*i/400,foot[1]+(head[1]-foot[1])*i/400);
    assert.ok(y>=last-1e-9&&y-last<.2,`a step of ${(y-last).toFixed(2)} m`);last=y;
  }
  assert.ok(last-climbed>3);
}
assert.equal(new Set(town.stairs.map(s=>town.height(...s.foot).toFixed(3))).size,11);   // one flight or more between any two streets
const top=houses.reduce((a,o)=>at(o).y>at(a).y?o:a),climb=o=>Math.atan((at(o).y-eye[1])/(at(o).x-eye[0]))*180/Math.PI;
assert.ok(climb(top)>=15,'the land rises '+climb(top).toFixed(1)+' degrees');
const moved=quayTown(T,new T.Scene(),{hill:true,origin:[10,2,5],eyes:[[11,3.6,-115]]});
assert.deepEqual(moved.stats,stats);assert.ok(Math.abs(moved.height(70,-95)-town.height(60,-100)-2)<1e-9);

// In the wood height() is the ground that is drawn, on all three sides of the town.
const verge=scene.getObjectByName('TownVerge'),ray=new T.Raycaster();let tried=0;
for(let x=0;x<240;x+=7.3)for(let z=-410;z<175;z+=11.7){
  ray.set(new T.Vector3(x,400,z),new T.Vector3(0,-1,0));
  const hit=ray.intersectObject(verge)[0];
  if(hit){tried++;assert.ok(Math.abs(hit.point.y-town.height(x,z))<.02,`${(town.height(x,z)-hit.point.y).toFixed(2)} m off the ground at ${x}, ${z}`);}
}
assert.ok(tried>500,tried+' places');

// Which thing owns each dot of a 270 x 480 picture. A thing counts from 40 dots, as in the world scan.
function seen(scene,eye,aim,lens=18){
  const W=270,H=480,camera=new T.PerspectiveCamera(fov(lens),W/H,.1,900),depth=new Float32Array(W*H).fill(Infinity),own=new Int32Array(W*H).fill(-1),things=[];
  camera.position.set(...eye);camera.lookAt(...aim);camera.updateMatrixWorld(true);scene.updateMatrixWorld(true);
  const v=new T.Vector3(),m=new T.Matrix4(),f=H/2/Math.tan(camera.fov*Math.PI/360);
  scene.traverse(o=>{
    if(!o.isMesh)return;
    const id=things.push(o)-1,pos=o.geometry.attributes.position,index=o.geometry.index.array,xyz=new Float32Array(pos.count*3);
    m.multiplyMatrices(camera.matrixWorldInverse,o.matrixWorld);
    for(let i=0;i<pos.count;i++){v.fromBufferAttribute(pos,i).applyMatrix4(m);const z=-v.z;xyz.set(z>.1?[W/2+v.x*f/z,H/2-v.y*f/z,1/z]:[0,0,-1],i*3);}
    for(let t=0;t<index.length;t+=3){
      const [a,b,c]=[index[t]*3,index[t+1]*3,index[t+2]*3];
      if(xyz[a+2]<0||xyz[b+2]<0||xyz[c+2]<0)continue;   // what crosses the lens plane lies at the edge of these views
      const [ax,ay,bx,by,cx,cy]=[xyz[a],xyz[a+1],xyz[b],xyz[b+1],xyz[c],xyz[c+1]],area=(bx-ax)*(cy-ay)-(cx-ax)*(by-ay);
      if(!area)continue;
      const x0=Math.max(0,Math.ceil(Math.min(ax,bx,cx)-.5)),x1=Math.min(W-1,Math.floor(Math.max(ax,bx,cx)-.5));
      const y0=Math.max(0,Math.ceil(Math.min(ay,by,cy)-.5)),y1=Math.min(H-1,Math.floor(Math.max(ay,by,cy)-.5));
      for(let y=y0;y<=y1;y++)for(let x=x0;x<=x1;x++){
        const q=((x+.5-ax)*(cy-ay)-(cx-ax)*(y+.5-ay))/area,r=((bx-ax)*(y+.5-ay)-(x+.5-ax)*(by-ay))/area;
        if(q<0||r<0||q+r>1)continue;
        const z=1/(xyz[a+2]*(1-q-r)+xyz[b+2]*q+xyz[c+2]*r);
        if(z<depth[y*W+x]){depth[y*W+x]=z;own[y*W+x]=id;}
      }
    }
  });
  const dots=new Map();own.forEach((id,i)=>{if(id>=0){const d=dots.get(id)??[0,Infinity];dots.set(id,[d[0]+1,Math.min(d[1],depth[i])]);}});
  const found=[...dots].filter(([id,[n]])=>n>=40&&/^(HOUSE|TREE|LAMP)_/.test(things[id].name)).map(([id,[,z]])=>[things[id].name,z]);
  return {houses:found.filter(([n])=>n.startsWith('HOUSE_')).length,things:found.length,
    rings:[[0,30],[30,90],[90,200]].map(([a,b])=>found.filter(([,z])=>z>=a&&z<b).length)};
}
// The same small picture from eight places along the quay, at eye height and from 6 m.
const views=[0,-30,-60,-90,-120,-150,-180,-210].map(z=>{
  const place=new T.Scene();quayTown(T,place,{hill:true,eyes:[[1,1.6,z]]});
  return {z,quay:seen(place,[1,1.6,z],[60,24,z]),high:seen(place,[1,6,z],[60,26,z])};
});
for(const v of views)assert.ok(v.quay.houses>=60&&v.high.houses>=80,JSON.stringify(v));
const fullest=views.map(v=>v.high).reduce((a,v)=>v.things>a.things?v:a);
assert.ok(fullest.things>=30&&fullest.rings.every(n=>n>=5),JSON.stringify(fullest));
const small=new T.Scene();quayTown(T,small,{hill:true,blocks:3,eyes:[eye]});   // three streets are not a town
const few=seen(small,[1,6,-120],[60,26,-120]);assert.ok(few.houses<60&&few.rings[2]<5,JSON.stringify(few));
console.log(JSON.stringify({flat:flat.stats,hill:stats,rise:+climb(top).toFixed(1),views,threeStreets:few}));

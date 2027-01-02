import {createRequire} from 'node:module';
import {resolve} from 'node:path';
import assert from 'node:assert/strict';
import {shoreModel,overtop,swell,ride} from '../scripts/tidal_surface.mjs';
const T=createRequire(resolve(process.argv[2]||'.','package.json'))('three');
const sea=shoreModel({start:-5,crest:7,returnTime:4.1});
assert.throws(()=>shoreModel({retreat:0}));
assert.equal(sea.at(0).line,-38);
assert.equal(sea.at(7).line,-6);
for(const depth of [.08,.6,2.6]){
  const root=new T.Group();
  const wall={z:-15,height:2.24,depth,span:20};
  const overflow=overtop(T,root,wall);
  const drain=root.getObjectByName('Drain'), bounds=new T.Box3();
  let peak=0,after=0;
  for(let i=0;i<=840;i++){
    const a=sea.at(i/120);
    const s=overflow.update({...a,top:a.level+a.height});
    for(const piece of overflow.animated)assert.ok(piece.scale.toArray().every(v=>v>0&&Number.isFinite(v)));
    if(s.spill===0){
      bounds.setFromObject(drain);
      assert.ok(bounds.min.z>=wall.z-depth/2 && bounds.max.z<=wall.z+depth/2);
    }
    peak=Math.max(peak,s.spill);
    if(i===840)after=s.spill;
  }
  assert.ok(peak>.95);
  assert.equal(after,0);
  const small=overflow.update({front:-14,level:-1,top:1.99});
  assert.equal(small.spill+small.spread+small.hit,0);
  console.log('PASS',depth,'m wall, dry and active states, positive scale, 841 samples');
}

// Water with a job. P is a person, 1.7 m. The limits are LIMITS['waves'] of targets.py and plan 06.
const P=1.7,gap=.03*P,still=()=>new T.Group(),times=Array.from({length:240},(_,i)=>i/24);
const range=a=>[Math.min(...a),Math.max(...a)];
const rise=water=>{const [low,high]=range(times.map(t=>water.sea(0,0,t)));return high-low;};
assert.ok(rise(swell(T,still(),{height:.9}))>=.85);
assert.ok(rise(swell(T,still(),{height:.6}))<.85,'a low swell misses the story wave');
assert.throws(()=>swell(T,still(),{height:0}));
assert.throws(()=>swell(T,still(),{hull:[[1,1],[2,1],[2,2]]}),/round the middle/);

// The world points of a mesh with its moving shapes, as Blender gets them.
function points(o){
  o.updateMatrixWorld(true);
  return Array.from({length:o.geometry.attributes.position.count},(_,i)=>o.getVertexPosition(i,new T.Vector3()).applyMatrix4(o.matrixWorld));
}
const triangles=o=>Array.from({length:o.geometry.index.count/3},(_,i)=>[0,1,2].map(k=>o.geometry.index.getX(3*i+k)));
const boat=[[-.6,-1.1],[.6,-1.1],[.6,.7],[0,1.3],[-.6,.7]],size={length:2.4,width:1.2};
const inside=(x,z,shape)=>shape.every(([a,b],i)=>{const [c,d]=shape[(i+1)%shape.length];return (c-a)*(z-b)-(d-b)*(x-a)>0;});
const path=t=>[.8*t,3-.5*t];
for(const height of [.9,P]){
  const water=swell(T,still(),{height,heading:.6,hull:boat,path}),hull=new T.Group();
  const heights=times.map(t=>water.sea(...path(t),t)),[low,high]=range(heights);
  for(const t of [times[heights.indexOf(low)],times[heights.indexOf(high)],3.1]){
    water.update(t);
    const p=points(water.sheet),[cx,cz]=path(t);
    p.forEach(v=>assert.ok(Math.abs(v.y-water.sea(v.x,v.z,t))<1e-4,'the sheet is the height function'));
    // no water inside the hull: the boat has a hole of its own shape, a wall's thickness small
    const smaller=boat.map(([x,z])=>[cx+x*.9,cz+z*.9]);
    assert.ok(!triangles(water.sheet).some(f=>{const m=f.reduce((s,i)=>s.add(p[i]),new T.Vector3()).divideScalar(3);return inside(m.x,m.z,smaller);}));
  }
  const off=t=>{hull.updateMatrixWorld(true);return Math.max(...[[0,0],...boat].map(([x,z])=>{
    const v=new T.Vector3(x,.3,z).applyMatrix4(hull.matrixWorld);return Math.abs(v.y-water.sea(v.x,v.z,t));}));};
  const worst=Math.max(...times.map(t=>{ride(T,hull,water,t,{...size,waterline:.3});return off(t);}));
  assert.ok(worst<gap,`${worst} m between the hull and the water`);
  hull.quaternion.identity();
  assert.ok(Math.max(...times.map(t=>{const [x,z]=path(t);hull.position.set(x,water.sea(x,z,t)-.3,z);return off(t);}))>gap,'a hull that only bobs misses');
  console.log('PASS',height,'m swell: at most',worst.toFixed(3),'m between a 2.4 m hull and the water');
}
const whole=swell(T,still(),{height:.9});whole.update(0);
const wp=points(whole.sheet);
assert.ok(triangles(whole.sheet).some(f=>f.every(i=>inside(wp[i].x,wp[i].z,boat))),'without a hull the water goes on inside');

// A hit: a mound, then foam that spreads, breaks up and is gone.
const calm={height:.05,length:8},hit={at:[.5,-1],t:1};
assert.throws(()=>swell(T,still(),{hits:[{at:[0,0]}]}),/Invalid hit/);
const sail=swell(T,still(),{...calm,path:t=>[2*t,0],hits:[hit]}),spray=sail.root.getObjectByName('SwellDrops0');
assert.deepEqual([1.2,1.8].map(t=>{sail.update(t);return spray.position.x;}),[2.5,2.5],'drops do not sail along');
const top=water=>Math.max(...times.map(t=>water.sea(.5,-1,t)));
assert.ok(top(swell(T,still(),{...calm,hits:[hit]}))>=.2*P+.02);
assert.ok(top(swell(T,still(),{...calm,hits:[{...hit,height:.2}]}))<.2*P,'a small hit misses');
const pond=swell(T,still(),{...calm,hits:[hit]}),foam=pond.root.getObjectByName('SwellFoam0');
const seen=t=>{pond.update(t);const v=points(foam).filter(v=>v.y>pond.sea(v.x,v.z,t));return [v.length,Math.max(0,...v.map(v=>Math.hypot(v.x-.5,v.z+1)))];};
const foamed=times.filter(t=>seen(t)[0]>40);
assert.ok(foamed.at(-1)-foamed[0]>=1,'foam lives for a second');
assert.ok(seen(1.9)[1]>1.5*seen(1.2)[1],'foam spreads');
assert.ok(seen(2.9)[0]<.6*seen(1.9)[0],'foam breaks up');
assert.equal(seen(.95)[0]+seen(6)[0],0);
const again=seen(1.9);seen(4);assert.deepEqual(seen(1.9),again,'the same at any frame, in any order');
const tracks=pond.tracks(48,24,t=>pond.update(t));
assert.ok(tracks.length===3&&tracks.every(k=>k.validate()&&k.times.length===48));
// Blender takes a shape's range from its first key and cuts off what goes beyond 0 to 1 later.
assert.ok(tracks.every(k=>k.values.every(v=>v>=0&&v<=1)));
console.log('PASS swell height, sheet, hull at the highest and lowest point, no water inside, mound and foam');

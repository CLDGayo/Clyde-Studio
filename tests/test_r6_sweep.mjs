// node tests/test_r6_sweep.mjs /path/to/three-project /path/to/body.json
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import {resolve} from 'node:path';
import {buildSweep, clearPoses, directCheck, lookupSweep, overlapHull, r6Grid} from '../scripts/r6_sweep.mjs';

const T=createRequire(resolve(process.argv[2]||'.','package.json'))('three');
const body=JSON.parse(readFileSync(process.argv[3]||'body.json','utf8'));
const grid=r6Grid(), keys=Object.keys(grid);
assert.deepEqual(keys,['torso','head','armL','armR','legL','legR']);
assert.deepEqual(Object.values(grid).map(g=>g.length),[27,27,21,21,15,15]);
const neutral=Object.fromEntries(keys.map(key=>[key,[0,0,0]]));
// Opposite tetrahedra share their entire AABB. Their actual convex volumes are disjoint.
const tetra=new Float64Array([0,0,0, 1,0,0, 0,1,0, 0,0,1]);
const opposite=tetra.map(x=>1-x);
assert(!overlapHull(tetra,opposite));
assert(!overlapHull(opposite,tetra));
assert(overlapHull(tetra,tetra));
assert(overlapHull(tetra,opposite.map(x=>x-.4)));
assert(overlapHull(tetra,tetra.map((x,i)=>x+(i%3===0?.999:0))));
assert.throws(()=>overlapHull(new Float64Array(4),tetra));
assert.throws(()=>overlapHull(tetra,tetra.map((x,i)=>i===2?NaN:x)));
const simple=Object.fromEntries(keys.map((k,i)=>[k,{min:[-.5,-.5,-.5],max:[.5,.5,.5],position:[i*3,0,0]}]));
simple.armL.position=[4,0,0]; // Just touches the head.
assert.deepEqual(directCheck(T,simple,neutral),[]);
assert.deepEqual(directCheck(T,simple,{...neutral,armL:[0,0,45]}),['head/armL']);
simple.armL.position=[3.8,0,0];
assert.deepEqual(directCheck(T,simple,neutral),['head/armL']);
// Torso rotates the head and shoulders as one group. Legs are attached to the root.
simple.legL.position=[0,0,-3];
assert.deepEqual(directCheck(T,simple,{...neutral,torso:[0,90,0]}),['head/armL','head/legL','armL/legL']);
const tiny=Object.fromEntries(keys.map(k=>[k,[neutral[k],grid[k][0],grid[k].at(-1)]]));
function verify(rig,subgrid){
  const index=JSON.parse(JSON.stringify(buildSweep(T,rig,subgrid)));
  const clear=[],overlaps=Object.fromEntries(Object.keys(index.pairs).map(k=>[k,0]));
  let count=0;
  function visit(ids,angles){
    if(ids.length<keys.length){
      const key=keys[ids.length];
      subgrid[key].forEach((q,i)=>visit([...ids,i],{...angles,[key]:q}));return;
    }
    const expected=directCheck(T,rig,angles),found=lookupSweep(index,count);
    assert.deepEqual(found,lookupSweep(index,ids));
    assert.equal(found.id,count);
    assert.deepEqual(found.indices,ids);
    assert.deepEqual(found.angles,angles);
    assert.deepEqual(found.overlaps,expected);
    assert.equal(found.clear,expected.length===0);
    for(const name of expected)overlaps[name]++;
    if(!expected.length)clear.push(count);
    count++;
  }
  visit([],{});
  assert.deepEqual([...clearPoses(index)],clear);
  assert.equal(index.summary.total,count);
  assert.equal(index.summary.clear,clear.length);
  assert.equal(index.summary.overlapping,count-clear.length);
  assert.deepEqual(index.summary.byPair,overlaps);
  assert.throws(()=>lookupSweep(index,-1));
  assert.throws(()=>lookupSweep(index,count));
  assert.throws(()=>lookupSweep(index,[1]));
  assert.throws(()=>lookupSweep(index,[0,0,0,0,0,3]));
  return index.summary;
}
simple.armL.position=[4.05,0,0];
const measured=verify(body,tiny),controlled=verify(simple,tiny);
assert.deepEqual(measured.neutralOverlaps,[]);
assert(measured.hullTests>0&&measured.hullClears>0);
assert.equal(controlled.hullTests,0);
const boxOnly=Object.fromEntries(keys.map(k=>[k,{...body[k],hull:undefined}]));
assert(directCheck(T,boxOnly,neutral).length>0);
assert.deepEqual(directCheck(T,body,neutral),[]);
// Test rigid-transform invariance of separation including genuinely intersecting volumes.
for(let i=1;i<=10;i++){
  const q=new T.Quaternion().setFromEuler(new T.Euler(.31*i,-.19*i,.62*i,'XYZ'));
  function transform(points){
    const out=new Float64Array(points.length);
    for(let k=0;k<points.length;k+=3){
      new T.Vector3().fromArray(points,k).applyQuaternion(q).addScalar(8*i).toArray(out,k);
    }
    return out;
  }
  assert(!overlapHull(transform(tetra),transform(opposite)));
  assert(overlapHull(transform(tetra),transform(opposite.map(x=>x-.4))));
}
assert.throws(()=>directCheck(T,{...body,head:{...body.head,hull:[[3,4,5]]}},neutral));
assert(controlled.clear>0&&controlled.overlapping>0);
assert.throws(()=>buildSweep(T,body,{...tiny,armL:[[0,0,NaN]]}));
assert.throws(()=>buildSweep(T,body,{...tiny,armL:[[0,0,1],[0,0,1]]}));
assert.throws(()=>directCheck(T,body,{...neutral,torso:[NaN,0,0]}));
assert.throws(()=>directCheck(T,{...body,legL:{...body.legL,max:body.legL.min}},neutral));
console.log('PASS R6 mixed-radix lookup, exact totals vs direct SAT, known intersections, touch and malformed inputs', {measured,controlled});

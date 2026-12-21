import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {resolve} from 'node:path';
import {quayTown} from '../scripts/quay_town.mjs';
import {workCrew} from '../scripts/work_crew.mjs';
const T=createRequire(resolve(process.argv[2]||'.','package.json'))('three');
const scene=new T.Scene();
const crew=workCrew(T,scene);
const town=quayTown(T,scene);
assert.throws(()=>workCrew(T,scene,{spacing:8}));
assert.throws(()=>workCrew(T,scene,{groups:0}));
assert.throws(()=>quayTown(T,scene,{lampSpacing:0}));
assert.throws(()=>crew.update(Infinity));
assert.equal(crew.actors.length,46);
assert.ok(town.stats.windows>town.stats.houses && town.stats.trees>0);
assert.deepEqual(quayTown(T,new T.Scene()).stats,town.stats);
assert.equal(new Set(crew.animated.map(o=>o.name)).size,crew.animated.length);
let minCenter=Infinity,peakGrip=0,peakSole=0;
const snapshot=()=>crew.animated.map(o=>o.matrixWorld.toArray().join(','));
crew.measure();
const start=snapshot(),changes=new Set();
for(let frame=0;frame<224;frame++){
  crew.update(frame/60);
  const {grips,gripError,soleError,minCenter:d}=crew.measure();
  assert.equal(grips,18);
  assert.ok(d>1.8 && gripError<.001 && soleError<.001);
  minCenter=Math.min(d,minCenter);
  peakGrip=Math.max(peakGrip,gripError);
  peakSole=Math.max(peakSole,soleError);
  snapshot().forEach((v,i)=>{if(v!==start[i])changes.add(i)});
}
assert.ok(changes.size>=crew.actors.length);
crew.update(0);crew.measure();assert.deepEqual(snapshot(),start);
const shifted=workCrew(T,new T.Scene(),{origin:[5,-1,23],groups:3,spacing:21});
shifted.update(.43);
assert.ok(shifted.measure().gripError<.001);
console.log(JSON.stringify({town:town.stats,actors:crew.actors.length,frames:224,
  changedControls:changes.size,controls:crew.animated.length,minCenter,peakGrip,peakSole},null,2));

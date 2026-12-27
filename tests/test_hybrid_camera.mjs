import assert from 'node:assert/strict';
import {hybridShots, hybridMix} from '../scripts/hybrid_camera.mjs';

const track = f => ['dolly', f];
const reaction = f => ['face', f];
const spec = {
  id:'Scene', start:51, end:150, track, protect:[[88,98]],
  inserts:[
    {start:72,end:82,reason:'looks up',at:reaction,locked:true},
    {start:134,end:150,reason:'smile',at:reaction}
  ]
};
const shots = hybridShots(spec);
assert.deepEqual(shots.map(s=>[s.start,s.end]),[[51,71],[72,82],[83,133],[134,150]]);
assert.deepEqual(shots[2].at(83),['dolly',83]);
assert.deepEqual(shots[1].at(76),['face',76]);
assert.equal(shots[1].locked,true);
assert.equal(new Set(shots.map(s=>s.camera)).size,4);
const rows = JSON.parse(JSON.stringify(shots));
assert.deepEqual(hybridMix(rows),{trackingFrames:72,insertFrames:28,trackingFraction:.72});
assert.equal(hybridMix(hybridShots({...spec,inserts:[]})).trackingFraction,1);
const change = edit=>hybridShots({...spec,inserts:[{...spec.inserts[0],...edit}]});
assert.throws(()=>change({end:90}),/protected/);
assert.throws(()=>change({start:47}),/range/);
assert.throws(()=>change({reason:' '}),/reason/);
assert.throws(()=>hybridShots({...spec,inserts:[...spec.inserts].reverse()}),/range/);
assert.throws(()=>hybridMix([{...rows[0],locked:true}]),/locked/);
assert.throws(()=>hybridMix([rows[0],rows[2]]),/contiguous/);
console.log('PASS hybrid camera timings, returns, protected actions, end insert and frame counts');

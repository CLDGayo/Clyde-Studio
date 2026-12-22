// node tests/test_r6_motion.mjs /path/to/project-with-three
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createRequire} from 'node:module';
import {resolve} from 'node:path';
import {describe,controller,bridge} from '../scripts/r6_motion.mjs';
import {assess} from '../scripts/r6_assess.mjs';
import {assessPairs,pairStatus} from '../scripts/r6_pairs.mjs';
import {buildSweep,lookupSweep} from '../scripts/r6_sweep.mjs';
const require=createRequire(resolve(process.argv[2]||'.','package.json')),T=require('three');
const read=f=>fs.readFileSync(new URL('../assets/r6/'+f,import.meta.url)),json=f=>JSON.parse(read(f));
const body=json('clyde-hulls.json'),rig=controller(T,body),records=json('library.json');
const lib=describe(),names=lib.map(r=>r.id);
assert.equal(new Set(names).size,names.length);
assert.equal(lib.filter(x=>x.kind==='pose').length,92);
assert.equal(lib.filter(x=>x.kind==='action').length,121);
for(const id of 'Walk_Clean Climb_Stairs Turn_InPlace Sit_Bench Counter_Handoff Eat_Scoop Talk_Gesture Idle_Breathe Skate_Glide Fall_Hold Flail Cheer Crawl REST KNEEL SEATED HOLD_CARD POINT'.split(' '))assert(names.includes(id));
assert.throws(()=>rig.sample('wrong',0));assert.throws(()=>rig.sample('Walk_Clean',-1));assert.throws(()=>rig.sample('REST',0,2));
for(const {id} of lib){
 const clip=rig.bake(id,60);
 assert.equal(clip.tracks.length,14);assert(clip.validate());
 for(const track of clip.tracks)assert(!track.name.includes('scale'));
 const mixer=new T.AnimationMixer(rig.root),act=mixer.clipAction(clip);
 act.setLoop(T.LoopOnce,1);act.clampWhenFinished=true;act.play();
 for(const u of [.05,.25,.5,.75,.95]){
  act.time=u*clip.duration;mixer.update(0);
  const low=rig.support();const {flight,datum}=rig.sample(id,u);
  assert(Math.abs(low-flight-datum)<.012,id+' interpolation check');
 }
 mixer.stopAllAction();mixer.uncacheRoot(rig.root);
}
const g=json('sweep.json'),s=buildSweep(T,body);
assert.deepEqual(s,g);assert.equal(g.summary.total,72335025);
rig.applyGrid(lookupSweep(g,[13,13,4,4,4,4]).angles);
assert(Math.abs(rig.support())<1e-6);
const verify=assess(T,body);assert.equal(verify.total,records.total);
for(const [i,entry] of verify.list.entries()){
 const saved=records.list[i];
 assert.equal(entry.id,saved.id);
 assert.equal(entry.status,saved.status);
 assert.deepEqual(entry.hits,saved.hits);
 assert(!Object.keys(entry.hits).length,'Check '+entry.id);
}
const pairs=json('pairs.json');
assert.equal(pairs.ordered,names.length**2);
assert.equal(pairs.flagged+pairs.study+pairs.clean,pairs.ordered);
assert.equal(pairs.alternatives.length,pairs.flagged);
for(const [from,via,to] of pairs.alternatives){
 assert.match(pairStatus(pairs,from,to),/Possible/);
 assert.doesNotMatch(pairStatus(pairs,from,via),/Possible/);
 assert.doesNotMatch(pairStatus(pairs,via,to),/Possible/);
}
assert.throws(()=>pairStatus(pairs,'invalid','REST'));
const blend=bridge(rig,'Walk_Clean','Greet_L');
for(const a of [0,.25,.5,.75,1])assert(Math.abs(blend(a)-rig.support())<1e-6);
if(process.argv.includes('--pairs'))assert.deepEqual(assessPairs(T,body,verify),pairs);
const carrier=new T.Group();
carrier.add(rig.root);carrier.position.set(5,2,-4);carrier.scale.setScalar(1.2);carrier.rotation.set(.1,1.4,.05);
rig.sample('REST',0);
assert(Math.abs(rig.root.position.y)<1e-6,'Carrier moved a planted foot');
rig.applyGrid(lookupSweep(g,[13,13,4,4,4,4]).angles);
assert(Math.abs(rig.root.position.y)<1e-6);
const parentBlend=bridge(rig,'REST','Greet_L');
assert(Math.abs(parentBlend(.6)-rig.support())<1e-6);
carrier.scale.y=0;assert.throws(()=>rig.sample('REST',0));
carrier.remove(rig.root);
const b=read('R6-Motions.glb');assert.equal(b.readUInt32LE(8),b.length);
const gltf=JSON.parse(b.toString('utf8',20,20+b.readUInt32LE(12)));
assert.deepEqual(gltf.animations.map(a=>a.name),names);assert(!gltf.meshes);
assert(gltf.animations.every(a=>a.channels.length===14));
console.log('PASS',names.length,'entries',verify.total,'sampled poses,',s.summary.total,'grid combinations,',pairs.ordered,'transition index entries');
// Compare actual binary channel data with every sampled Three.js key, including the
// optional dressed GLB with its own node indices, buffer views and accessors.
function checkKeys(data){
 const end=20+data.readUInt32LE(12);
 const json=JSON.parse(data.toString('utf8',20,end));
 const bytes=data.subarray(end+8);
 assert.deepEqual(json.animations.map(item=>item.name),names);
 function compare(accessor,array,what){
   const a=json.accessors[accessor],v=json.bufferViews[a.bufferView];
   const start=(a.byteOffset||0)+(v.byteOffset||0);
   assert.equal(a.componentType,5126);
   assert.equal(v.byteStride,undefined);
   assert.equal(a.count*({SCALAR:1,VEC3:3,VEC4:4})[a.type],array.length);
   assert(bytes.subarray(start,start+array.byteLength).equals(Buffer.from(array.buffer,array.byteOffset,array.byteLength)),what);
 }
 for(const anim of json.animations){
   const clip=rig.bake(anim.name,60);
   const tracks=new Map(clip.tracks.map(t=>[t.name,t]));
   for(const {sampler,target} of anim.channels){
    const name=json.nodes[target.node].name+'.'+({translation:'position',rotation:'quaternion'})[target.path];
    const track=tracks.get(name),s=anim.samplers[sampler];
    assert(track,anim.name+' '+name);
    assert.equal(s.interpolation||'LINEAR','LINEAR');
    compare(s.input,track.times,anim.name+' times');
    compare(s.output,track.values,anim.name+' '+name);
    tracks.delete(name);
   }
   assert.equal(tracks.size,0);
 }
 console.log('PASS all exported times and keys',json.animations.length*14,'channels');
}
checkKeys(b);
const extra=process.argv.indexOf('--dressed');
if(extra>0)checkKeys(fs.readFileSync(process.argv[extra+1]));

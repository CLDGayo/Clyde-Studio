import {createRequire} from 'node:module';
import {resolve} from 'node:path';
import assert from 'node:assert/strict';
import {compose,fitShot,bakeAction,rigidBounds,captionBounds} from '../scripts/shot_tools.mjs';
import {shoreModel} from '../scripts/tidal_surface.mjs';
const T=createRequire(resolve(process.argv[2]||'.','package.json'))('three');
const shore=shoreModel();
assert.throws(()=>shoreModel({slope:0}));
assert.equal(shore.at(0).line,-6);
assert.equal(shore.at(5).line,-38);
assert.equal(shore.bed(-4),0);
assert.ok(shore.at(9).line>-38);
for(const aspect of [.5625,.75,1]){
 const cam=new T.PerspectiveCamera(45,aspect,.04,400);cam.name='Follow';
 const obj=new T.Mesh(new T.BoxGeometry(1,2,.4));obj.name='Actor';
 function view(i){
   obj.position.set(i/60,1,0);obj.rotation.y=i*.2;
   return {eye:[i/60,1,1],aim:[i/60,1,0],points:rigidBounds(T,obj)};
 }
 const pull=fitShot(T,cam,60,view);
 let last;
 const clip=bakeAction(T,[cam,obj],60,60,(t,i)=>{
   const {eye,aim,points}=view(i);
   const projected=compose(T,cam,eye,aim,{points,fixedPull:pull});
   const bounds=captionBounds(i+1,'S1',projected);
   assert.ok(bounds.actorAndProp.every(n=>n>=.065&&n<=.935));
   if(last)assert.ok(Math.abs(cam.position.distanceTo(last)-1/60)<1e-7);
   last=cam.position.clone();
 });
 assert.ok(clip.validate());
 assert.throws(()=>compose(T,cam,[0,1,1],[0,1,0],{points:[[60,1,0]],fixedPull:pull}));
 assert.throws(()=>bakeAction(T,[cam,cam],2,24,()=>{}));
}
console.log('PASS shoreline, square and portrait framing, steady speed, rig bounds, time sampling and invalid targets');

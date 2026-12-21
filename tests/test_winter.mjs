import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {resolve} from 'node:path';
import {contact,cameraAudit} from '../scripts/winter/lib/plane_contact.mjs';
import {path} from '../scripts/winter/lib/camera_curve.mjs';
const T=createRequire(resolve(process.argv[2]||'.','package.json'))('three');
const group=new T.Group(),surface=new T.Group(),stage=new T.Group();
group.add(surface,stage);stage.rotation.y=.3;
const child=new T.Mesh(new T.BoxGeometry(1,.75,.8)),under=new T.Mesh(new T.SphereGeometry(1.21,24,16));
stage.add(child,under);
const top=contact(T,child,surface,{radius:5}),lift=contact(T,under,surface,{radius:5,underside:true,offset:-.39});
let worst=0;
for(let f=0;f<=360;f++){
 surface.position.y=.33*Math.cos(f/60);surface.rotation.x=.36*Math.sin(f/60);
 child.position.set(0,.81,.16);child.rotation.z=f*.007;
 under.position.set(0,-1.72,.04);
 for(const pair of [top,lift]){
  const res=pair.place();assert.ok(res.after.supported);worst=Math.max(worst,Math.abs(res.after.gap));
 }
}
assert.ok(worst<1e-6);
child.position.x=60;assert.equal(top.measure().supported,false);assert.throws(top.place);
const q=[[0,0,0,1],[0,0,0,-1],[0,1,0,0]].map((orientation,index)=>({index,orientation}));
assert.deepEqual(cameraAudit(q).issues,[{index:2,degrees:180}]);assert.throws(()=>cameraAudit([q[0],q[2]]));
const move=path([[0,0,3,2,0,0,0,55],[1,2,3,4,0,0,0,72],[2,5,1,0,0,0,-1,61]]);
assert.deepEqual(move(1),[[2,3,4],[0,0,0],72,0]);
assert.ok(move(.5)[0][0]>0&&move(.5)[0][0]<2);
console.log(JSON.stringify({synthetic_tilted_plane_frames:361,highest_error:worst,abrupt_rotation_and_missing_sample_detected:true}));

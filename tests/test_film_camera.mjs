// node tests/test_film_camera.mjs
import assert from 'node:assert/strict';
import {SIZE,aperture,checkPlan,focusRows,fov,move,place,pull,shot} from '../scripts/film_camera.mjs';

const near=(a,b,by=1e-6,note='')=>assert.ok(Math.abs(a-b)<by,`${note} ${a} is not ${b}`);
const sub=(a,b)=>a.map((v,i)=>v-b[i]),dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0),len=a=>Math.hypot(...a);
// Where a point lands in the picture, -1..1, by plain projection.
function seen(v,p){
  const l=sub(v.aim,v.eye).map(x=>x/len(sub(v.aim,v.eye))),r=[-l[2],0,l[0]].map(x=>x/Math.hypot(l[0],l[2])),
    o=[r[1]*l[2]-r[2]*l[1],r[2]*l[0]-r[0]*l[2],r[0]*l[1]-r[1]*l[0]],d=sub(p,v.eye),t=Math.tan(v.fov*Math.PI/360);
  return [dot(d,r)/dot(d,l)/t/v.aspect,dot(d,o)/dot(d,l)/t];
}
const head=[1,1.4,-2];
for(const aspect of [9/16,16/9])for(const size of ['close','medium','wide'])for(const side of [-50,0,28]){
  const v=shot({on:head,width:.6,faces:20,side,size,lens:35,height:1.2,at:[.2,.1],aspect}),[x,y]=seen(v,head);
  near(x,.2,.02,'across');near(y,.1,.02,'up');near(v.eye[1],1.2);
  const shortSide=2*len(sub(head,v.eye))*Math.tan(v.fov*Math.PI/360)*Math.min(1,aspect);
  near(.6/shortSide,SIZE[size],1e-6,'size');
  near(len(sub(v.face,v.on)),.3);
}
near(Math.tan(fov(35,9/16)*Math.PI/360),Math.tan(fov(35,16/9)*Math.PI/360)*16/9,1e-9,'one lens, same long side');
assert.throws(()=>shot({on:head,size:'huge'}));
assert.throws(()=>shot({on:head,size:'extreme',lens:14,height:3}),/too near/);
near(len(sub(shot({on:head,side:330}).face,head)),.3,1e-9,'330 is -30');assert.deepEqual(shot({on:head,deep:0}).face,head);

const a=shot({on:head,size:'medium',side:20}),b=shot({on:head,size:'close',side:20}),go=move(a,b,{start:10,frames:40,ease:'steady'});
assert.deepEqual(go(10).eye.map(n=>+n.toFixed(9)),a.eye.map(n=>+n.toFixed(9)));
assert.deepEqual(go(99).eye.map(n=>+n.toFixed(9)),b.eye.map(n=>+n.toFixed(9)));
const far=[11,12,13].map(f=>len(sub(go(f).eye,head)));near(far[0]/far[1],far[1]/far[2],1e-9,'even growth');
assert.throws(()=>move(a,shot({on:head,side:200}),{frames:9}),/face each other/);
assert.throws(()=>move(a,shot({on:head,side:20,lens:50}),{frames:9}),/one lens/);
const cam={position:{set(...p){cam.eye=p;}},up:{set(){}},lookAt(...p){cam.aim=p;},updateProjectionMatrix(){},updateMatrixWorld(){}};
place(cam,b);assert.deepEqual([cam.eye,cam.aim,cam.fov,cam.aspect],[b.eye,b.aim,b.fov,9/16]);
assert.throws(()=>move(a,b,{frames:9,ease:'bounce'}));
const p=pull(head,[0,0,0],5,10);assert.deepEqual(p(5),head);assert.deepEqual(p(15).map(Math.abs),[0,0,0]);assert.deepEqual(p(40).map(Math.abs),[0,0,0]);

// The blur really comes out at the asked size: circle = opening * |d-s|/d * (picture short side at s)/s.
const wall=[1,1.4,-6],open=aperture(b,b.face,wall,.05),look=sub(b.aim,b.eye).map(x=>x/len(sub(b.aim,b.eye))),
  s=dot(sub(b.face,b.eye),look),d=dot(sub(wall,b.eye),look);
near(open*(d-s)/d/(2*s*Math.tan(b.fov*Math.PI/360)*9/16),.05,1e-9,'blur');
assert.throws(()=>aperture(b,b.face,b.face),/too near the sharp one/);
assert.throws(()=>aperture(b,b.face,[1,1.4,-2.4]),/too near the sharp one/);   // a wall right behind the head
assert.ok(aperture(shot({on:head,size:'wide',lens:18}),head,[1,1.4,-3.5])>0);
assert.equal(focusRows(1,30,()=>b,()=>b.face,open).length,1);
assert.equal(focusRows(1,30,()=>b,pull(b.face,wall,5,10),open).length,30);
assert.throws(()=>focusRows(1,2,()=>b,()=>b.eye.map((v,i)=>v*2-head[i]),open),/behind/);

const row=(id,start,end,view,more={})=>({id,start,end,place:'HALL',view,near:'cup',far:'wall',key:[1,-.3,0],...more});
const says=(rows,o)=>checkPlan(rows,o).problems.join('\n');
assert.equal(says([row('A',1,48,a),row('B',49,96,b)]),'');
assert.match(says([row('A',1,48,a),row('B',50,96,b)]),/starts 1 frames after/);
assert.match(says([row('A',1,48,a),row('B',49,96,{...a})]),/same shot again/);
assert.equal(says([row('A',1,48,a),row('B',49,96,a,{again:true})]),'');
assert.match(says([row('A',1,48,a,{key:sub(a.aim,a.eye)})]),/face goes flat/);
assert.match(says([row('A',1,48,a,{far:''})]),/name what is near/);assert.match(says([row('A',1,48,a,{key:null})]),/main light travels/);
assert.throws(()=>checkPlan([row('A',1,48,a,{move:'push'})]),/the view it ends on/);assert.throws(()=>checkPlan([row('A',1,48,go)]),/view from shot/);
// The next shot is compared with where a move ended, and by what the picture really shows.
const push={move:'push',to:b};
assert.match(says([row('A',1,48,a,push),row('B',49,96,b)]),/same shot again/);assert.equal(says([row('A',1,48,a,push),row('B',49,96,a)]),'');
assert.equal(says([row('A',1,48,b),row('B',49,96,shot({on:[1.1,1.1,-1.8],width:.12,size:'close',side:20}))]),'');
assert.match(says([row('A',1,48,a,{move:'round',to:shot({on:head,side:200})})]),/A: The two views face each other/);
assert.match(says([row('A',1,48,a)],{rooms:{HALL:[[-9,0,-9],[9,3,-1.9]]}}),/outside the room/);
assert.match(says([row('A',1,48,a)],{rooms:{YARD:[[-9,0,-9],[9,3,9]]}}),/no box for HALL/);
const mid=move(a,b,{frames:40,ease:'steady'})(20).eye,post=[mid.map(x=>x-.05),mid.map(x=>x+.05)];
assert.match(says([row('A',1,48,a,push)],{solids:{HALL:[[post[1],post[0]]]}}),/inside furniture/);assert.match(says([row('A',1,48,a)],{solids:{hall:[post]}}),/no shot uses/);assert.equal(says([row('A',1,48,a)],{solids:{HALL:[post]}}),'');
const line=[[0,1.4,0],[2,1.4,0]],east=shot({on:line[0],side:30}),west=shot({on:line[1],faces:180,side:30});
assert.match(says([row('A',1,48,east,{line}),row('B',49,96,west,{line})]),/swap sides/);
assert.equal(says([row('A',1,48,east,{line,move:'walk round',to:shot({on:line[0],side:89})}),row('B',49,96,east,{line,again:true})]),'');
const many=k=>Array.from({length:10},(_,i)=>row('S'+i,i*48+1,i*48+48,i%2?a:b,{...(i<k?{move:'follow',to:i%2?a:b}:{})}));
assert.match(says(many(10)),/0% of the shots are still/);assert.match(says(many(5)),/about as long/);
assert.doesNotMatch(says(many(7).map(r=>({...r,start:r.start*3-2,end:r.end*3})),{long:true}),/middle shot/);
console.log('PASS film camera: size, place, lens, moves, focus, blur and plan checks');

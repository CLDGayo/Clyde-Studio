import {createRequire} from 'node:module';
import {resolve} from 'node:path';
import assert from 'node:assert/strict';
import {shoreModel,overtop} from '../scripts/tidal_surface.mjs';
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

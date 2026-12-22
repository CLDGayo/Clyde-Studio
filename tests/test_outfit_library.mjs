// node tests/test_outfit_library.mjs /path/to/project-with-three
import assert from 'node:assert/strict'
import {createRequire} from 'node:module'
import {resolve} from 'node:path'
import fs from 'node:fs'
import {controller} from '../scripts/r6_motion.mjs'
import {outfits,createOutfit,attachOutfit,releaseOutfit} from '../scripts/outfit_library.mjs'
const T=createRequire(resolve(process.argv[2]||'.','package.json'))('three')
const body=JSON.parse(fs.readFileSync(new URL('../assets/r6/clyde-hulls.json',import.meta.url)))
const rig=controller(T,body,'EXTRA')
const originalChildren=Object.values(rig.nodes).map(o=>o.children.slice())
const keys=['torso','armL','armR','legL','legR']
assert.equal(new Set(outfits.map(s=>s.id)).size,12)
assert.equal(new Set(outfits.map(s=>s.category)).size,4)
assert.throws(()=>createOutfit(T,'missing'))
assert.throws(()=>createOutfit(T,'hoodie',{actor:'*'}))
assert.throws(()=>createOutfit(T,'hoodie',{color:'not a color'}))
for(const {id,color} of outfits){
  const parts=createOutfit(T,id,{actor:'EXTRA'}),alt=createOutfit(T,id,{color:'#fd115f'})
  assert.deepEqual(Object.keys(parts),keys)
  assert.throws(()=>attachOutfit({...rig.nodes,legR:null},parts))
  assert.throws(()=>attachOutfit({...rig.nodes,armR:rig.nodes.armL},parts))
  assert.ok(keys.every(k=>parts[k].parent===null))
  const fitted=attachOutfit(rig.nodes,parts)
  assert.throws(()=>attachOutfit(rig.nodes,alt))
  const colorArray=p=>p.children[0].geometry.attributes.color.array
  assert.notDeepEqual(colorArray(parts.torso),colorArray(alt.torso))
  for(const k of keys){
    const part=parts[k], mesh=part.children[0], g=mesh.geometry
    assert.equal(part.userData.kreeluxOutfit.color,color)
    assert.equal(part.parent,rig.nodes[k])
    assert(mesh.material.vertexColors)
    for(const a of Object.values(g.attributes))assert(a.array.every(Number.isFinite))
    assert(g.index.array.every(n=>n<g.attributes.position.count))
    assert(g.attributes.color.array.every(n=>n>=0&&n<=1))
    assert(g.index.count<30000)
    if(k.startsWith('leg'))assert(Math.abs(g.boundingBox.min.y+body[k].position[1])<1e-6)
    if(k.startsWith('arm'))assert(g.boundingBox.min.y>-.39&&g.boundingBox.min.y<-.36)
  }
  for(const action of ['REST','Talk_Gesture','Walk_Clean','Climb_Stairs','Sit_Bench']){
    for(const phase of [0,.25,.5,.75,1]){
      rig.sample(action,phase)
      rig.root.updateMatrixWorld(true)
      for(const k of keys)assert(parts[k].children[0].matrixWorld.equals(rig.nodes[k].matrixWorld))
    }
  }
  fitted.restore()
  assert.deepEqual(Object.values(rig.nodes).map(o=>o.children.slice()),originalChildren)
  attachOutfit(rig.nodes,alt)
  releaseOutfit(alt)
  releaseOutfit(parts)
  assert.deepEqual(Object.values(rig.nodes).map(o=>o.children.slice()),originalChildren)
}
console.log('PASS 12 original outfits, color overrides, sole and wrist offsets, five R6 pivot bindings for 300 pose samples and clean detach')

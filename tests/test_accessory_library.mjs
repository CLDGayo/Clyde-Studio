// node tests/test_accessory_library.mjs /path/to/project-with-three
import assert from 'node:assert/strict'
import {createRequire} from 'node:module'
import {resolve} from 'node:path'
import fs from 'node:fs'
import {controller} from '../scripts/r6_motion.mjs'
import {accessories,createAccessory,attachAccessory,releaseAccessory} from '../scripts/accessory_library.mjs'
const T=createRequire(resolve(process.argv[2]||'.','package.json'))('three')
const body=JSON.parse(fs.readFileSync(new URL('../assets/r6/clyde-hulls.json',import.meta.url)))
const rig=controller(T,body,'EXTRA')
const {nodes}=rig
const initial=Object.values(nodes).map(o=>o.children.slice())
assert.equal(new Set(accessories.map(s=>s.id)).size,16)
assert.equal(new Set(accessories.map(s=>s.category)).size,4)
assert.throws(()=>createAccessory(T,'bad'))
for(const bad of [{scale:0},{offset:[1,2,NaN]},{offset:[]},{actor:'!!!'},{color:'invalid'}])
  assert.throws(()=>createAccessory(T,'cap',bad))
for(const {id,pivot,color,slot} of accessories){
  const item=createAccessory(T,id,{actor:'EXTRA'})
  const alt=createAccessory(T,id,{color:'#e76743',offset:[.02,.01,0],scale:1.1})
  assert.equal(item.userData.kreeluxAccessory.color,color)
  assert.equal(item.userData.kreeluxAccessory.slot,slot)
  assert.deepEqual(alt.position.toArray(),[.02,.01,0])
  assert.deepEqual(alt.scale.toArray(),[1.1,1.1,1.1])
  assert.deepEqual(item.position.toArray(),[0,0,0])
  assert.equal(item.children.length,1)
  const mesh=item.children[0],geo=mesh.geometry
  assert.notDeepEqual(geo.attributes.color.array,alt.children[0].geometry.attributes.color.array)
  for(const a of Object.values(geo.attributes))assert(a.array.every(Number.isFinite))
  assert(geo.attributes.color.array.every(x=>x>=0&&x<=1))
  assert(geo.index.count>0&&geo.index.count<28800)
  assert(geo.index.array.every(i=>i<geo.attributes.position.count))
  assert(geo.boundingBox.max.y<(pivot==='head'?.745:.55))
  assert.throws(()=>attachAccessory({},item))
  assert.throws(()=>attachAccessory({[pivot]:mesh},item))
  const binding=attachAccessory(nodes,item)
  assert.equal(item.parent,nodes[pivot])
  assert.throws(()=>attachAccessory(nodes,item))
  assert.throws(()=>attachAccessory(nodes,alt))
  assert.equal(alt.parent,null)
  for(const action of ['REST','Talk_Gesture','Walk_Clean','Climb_Stairs','Sit_Bench']){
    for(const phase of [0,.25,.5,.75,1]){
      rig.sample(action,phase)
      rig.root.updateMatrixWorld(true)
      assert(mesh.matrixWorld.equals(nodes[pivot].matrixWorld))
    }
  }
  binding.restore()
  attachAccessory(nodes,alt)
  binding.restore()
  assert.equal(alt.parent,nodes[pivot])
  releaseAccessory(item)
  releaseAccessory(alt)
  assert.deepEqual(Object.values(nodes).map(o=>o.children.slice()),initial)
}
const set=['headphones','round','school','bow'].map(id=>createAccessory(T,id))
for(const g of set)attachAccessory(nodes,g)
for(const id of ['cap','square','hiking','scarf']){
  const conflict=createAccessory(T,id)
  assert.throws(()=>attachAccessory(nodes,conflict),/Occupied/)
  releaseAccessory(conflict)
}
set.forEach(releaseAccessory)
assert.deepEqual(Object.values(nodes).map(o=>o.children.slice()),initial)
console.log('PASS 16 accessory styles, color and fit overrides, 400 rigid pivot samples, four-slot coexistence, conflict rejection and cleanup')

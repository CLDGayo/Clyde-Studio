// node test_ensemble.mjs /path/to/take/with/node_modules > measured-contacts.json
import { createRequire } from 'node:module'
import { resolve } from 'node:path'
import assert from 'node:assert/strict'
import { beachLanes, createEnsemble, solveTwoLink } from '../scripts/ensemble.mjs'

const T = createRequire(resolve(process.argv[2] || '.', 'package.json'))('three')
const action=createEnsemble(T)
const {root,update,measure}=action
assert.throws(()=>createEnsemble(T,{lanes:[beachLanes[0],beachLanes[0]]}), /unique/)
assert.throws(()=>update(NaN), /seconds/)
assert.throws(()=>solveTwoLink(0,1,0,1), /positive/)
assert.ok(solveTwoLink(0,2,1,.5).error === .5)
assert.ok(solveTwoLink(0,.3,1,.5).error > .19)
const nodes=new Set(), faces={}, triangles={}, shoeBounds=new T.Box3()
let meshes=0, motions=0
const cast=root.children.map(actor=>{
  const name=actor.name.split('_')[0]
  const parts=[]
  triangles[name]=0
  actor.traverse(node=>{
    assert.ok(!nodes.has(node.name),node.name)
    nodes.add(node.name)
    if(node.userData.animated) ++motions
    if(!node.isMesh)return
    ++meshes
    node.geometry.computeBoundingBox()
    triangles[name]+=(node.geometry.index?.count || node.geometry.attributes.position.count)/3
    parts.push({node,box:new T.Box3()})
  })
  assert.ok(triangles[name] <= 40000)
  faces[name]={eyeMin:1,eyeMax:1,mouthMin:Infinity,mouthMax:0}
  return {name, parts,box:new T.Box3(), eye:actor.getObjectByName(name+'_Lid_R'),mouth:actor.getObjectByName(name+'_Mouth')}
})
const ring = root.getObjectByName('RescueRing'), ringBounds = new T.Box3()
function sweep(fps) {
  let minSoleY=Infinity, minRingY=Infinity, maxGripError=0, maxStrideSlip=0,
    maxReachMiss=0, maxFootError=0, minActorDistance=Infinity, minRingCenter=Infinity,
    maxRingCenter=-Infinity, samples=0, broadPhase=0, partOverlaps=0
  const plants={}, hold=new Map()
  for(let frame=0;frame<=fps*10;frame++) {
    update(frame/fps)
    const m=measure()
    ++samples
    minSoleY=Math.min(minSoleY,m.minSoleHeight)
    maxReachMiss=Math.max(maxReachMiss,m.maxReachMiss)
    maxGripError=Math.max(maxGripError,m.gripError)
    minActorDistance=Math.min(minActorDistance,m.minCenterDistance)
    minRingCenter=Math.min(minRingCenter,m.ringCenter[1])
    maxRingCenter=Math.max(maxRingCenter,m.ringCenter[1])
    minRingY=Math.min(minRingY,ringBounds.setFromObject(ring).min.y)
    const live=new Set()
    for(const {name,actual,error} of m.contacts){
      live.add(name)
      maxFootError=Math.max(maxFootError,error)
      if(!hold.has(name)){
        hold.set(name,actual)
        plants[name]=(plants[name]||0)+1
      }
      const origin=hold.get(name)
      maxStrideSlip=Math.max(maxStrideSlip,Math.hypot(...actual.map((x,i)=>x-origin[i])))
    }
    for(const name of hold.keys())if(!live.has(name))hold.delete(name)
    for (const {name,box,parts,eye,mouth} of cast){
      box.makeEmpty()
      for(const p of parts) {
        p.box.copy(p.node.geometry.boundingBox).applyMatrix4(p.node.matrixWorld)
        box.union(p.box)
        if (p.node.name.includes('_Outsole_')) {
          shoeBounds.copy(p.box)
          minSoleY=Math.min(minSoleY,shoeBounds.min.y)
        }
      }
      const f=faces[name]
      f.eyeMin=Math.min(f.eyeMin,eye.scale.y)
      f.eyeMax=Math.max(f.eyeMax,eye.scale.y)
      f.mouthMin=Math.min(f.mouthMin,mouth.scale.y)
      f.mouthMax=Math.max(f.mouthMax,mouth.scale.y)
    }
    for(let a=0;a<cast.length;++a) for(let b=a+1;b<cast.length;++b) {
      if(!cast[a].box.intersectsBox(cast[b].box)) continue
      ++broadPhase
      for(const p of cast[a].parts) for(const q of cast[b].parts)
        if(p.box.intersectsBox(q.box)) ++partOverlaps
    }
  }
  assert.ok(maxReachMiss < 1e-6)
  assert.ok(maxGripError < 1e-6)
  assert.ok(maxFootError < 1e-6)
  assert.ok(maxStrideSlip < 1e-6)
  assert.ok(minSoleY>=-1e-6)
  assert.ok(minActorDistance>1.32)
  assert.ok(minRingY>0)
  assert.ok(maxRingCenter-minRingCenter>.7)
  assert.equal(Object.keys(plants).length,10)
  assert.ok(Object.values(plants).every(n=>n>=8))
  assert.equal(partOverlaps,0)
  for (const f of Object.values(faces)){
    assert.ok(f.mouthMax-f.mouthMin>.09)
    assert.ok(f.eyeMax-f.eyeMin>.6)
  }
  return {fps,samples,plants,minSoleY,maxFootError,maxStrideSlip,maxGripError,maxReachMiss,minActorDistance,
    minRingY,minRingCenter,maxRingCenter,actorAabbOverlaps:broadPhase,interActorPartAabbOverlaps:partOverlaps}
}
const sweeps=[24,60,120].map(sweep)
update(6.3)
const peak=measure()
update(.15)
update(6.3)
assert.deepStrictEqual(measure(),peak,'scrubbing must be deterministic')
console.log(JSON.stringify({
  revision:T.REVISION, durationSeconds:10, meshes, motions, triangles, faces, sweeps,
  limits:'Sampled source transforms. Flat ground, sole witnesses and sole bounds, one carried grip. Independent actor AABBs only. Excludes intra-actor intersections, occlusion, audio, exported interpolation and Blender.'
},null,2))

// Run with a take directory containing Three.js already installed.
import { createRequire } from 'node:module'
import { resolve } from 'node:path'
import assert from 'node:assert/strict'
import {createLadderMotion} from '../scripts/ladder_motion.mjs'
const T=createRequire(resolve(process.argv[2]||'.','package.json'))('three')
assert.throws(()=>createLadderMotion(T,{steps:0}),/Invalid/)
assert.throws(()=>createLadderMotion(T,{actor:'Missing'}),/unencumbered/)
const routeA=createLadderMotion(T,{actor:'Nia',first:'R'})
const routeB=createLadderMotion(T,{actor:'Pax',first:'L',steps:11,beat:.43})
routeA.root.position.z=-.86
routeB.root.position.z=.86
const results=[]
for (const [motion,actor,offset] of [[routeA,'Nia',0],[routeB,'Pax',.325],
    [createLadderMotion(T,{actor:'Reef'}),'Reef',0],
    [createLadderMotion(T,{actor:'Marin'}),'Marin',0]]) {
  let maxPin={hand:0,foot:0},maxReachMiss=0,minimumContacts=4,maxRungOverlap=0
  const changes={},lastPin={}
  const meshes=[]
  const person=motion.root.getObjectByName(actor+'_Root')
  person.traverse(o=>{if(o.isMesh)meshes.push(o)})
  motion.update(offset);const start=motion.measure()
  const rungs=motion.rungs.map(o=>new T.Box3().setFromObject(o))
  const overlap=new T.Box3(),bounds=new T.Box3(),size=new T.Vector3()
  for(let k=0;k<=480;k++){
    motion.update(k/120+offset)
    const m=motion.measure()
    minimumContacts=Math.min(minimumContacts,m.contacts.length)
    maxReachMiss=Math.max(maxReachMiss,m.reachMiss)
    for(const c of m.contacts) {
      maxPin[c.kind]=Math.max(maxPin[c.kind],c.error)
      if(lastPin[c.marker]&&lastPin[c.marker]!==c.rung) changes[c.marker]=(changes[c.marker]||0)+1
      lastPin[c.marker]=c.rung
    }
    for(const part of meshes){
      bounds.setFromObject(part,true)
      for(const box of rungs)if(bounds.intersectsBox(box)){
        overlap.copy(bounds).intersect(box).getSize(size)
        maxRungOverlap=Math.max(maxRungOverlap,Math.min(size.x,size.y,size.z))
      }
    }
  }
  const yGain=motion.measure().hips[1]-start.hips[1]
  const result={actor,offset,yGain,changes,maxPin,minimumContacts,maxReachMiss,maxRungOverlap}
  assert.ok(minimumContacts>=3&&maxPin.hand<1e-6&&maxPin.foot<1e-6,JSON.stringify(result))
  assert.ok(maxReachMiss<1e-6 && yGain>2.2,JSON.stringify(result))
  assert.ok(Object.keys(changes).length===4&&Object.values(changes).every(k=>k>=3))
  assert.ok(maxRungOverlap<1e-5,JSON.stringify(result))
  motion.update(offset)
  assert.deepEqual(motion.measure(),start)
  results.push(result)
}
// A deliberately out-of-reach route must report the miss.
const impossible=createLadderMotion(T,{rise:1})
assert.ok(impossible.measure().reachMiss>.1)
console.log(JSON.stringify({duration:4,samplesPerActor:481,hz:120,units:'meters',coverage:'Planar IK, three or more anchors, rung AABBs against precise per-mesh world bounds. Excludes self-contact, rails, walls and export.',results},null,2))

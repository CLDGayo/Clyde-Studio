import {createRequire} from 'node:module'
import {resolve} from 'node:path'
import assert from 'node:assert/strict'
import {createRescueMotion} from '../scripts/rescue_motion.mjs'
const T=createRequire(resolve(process.argv[2]||'.','package.json'))('three')
const scene=createRescueMotion(T)
const seen=new Map(),supports=new Set()
let loaded=0, held=0, maxReach=0,maxGrip=0,maxSlide=0,maxPin=0,maxOverlap=0,peak=0,settle=0
let last
const surfaces=['RescueDeck','RescueStep'].map(n=>scene.root.getObjectByName(n))
const bounds=surfaces.map(o=>new T.Box3().setFromObject(o))
const check=[]
scene.root.traverse(o=>{if(o.isMesh && /^(Pax|Nia)_/.test(o.name))check.push(o)})
const helperBoxes=check.filter(o=>o.name.startsWith('Pax_')).map(o=>[o,new T.Box3()])
const box=new T.Box3(),overlap=new T.Box3(),size=new T.Vector3()
for(let i=0;i<=480;i++) {
  const t=i/120
  scene.update(t)
  const m=scene.measure()
  assert.equal(m.feet.filter(c=>c.foot.startsWith('Pax_')).length,2)
  const feet=m.feet.filter(c=>c.foot.startsWith('Nia_'))
  if(!feet.length){assert.ok(m.engaged);++loaded}
  for(const c of feet)supports.add(c.surface)
  for(const c of m.feet){
    const key=c.foot+c.surface
    if(!seen.has(key))seen.set(key,c.position)
    maxSlide=Math.max(maxSlide,Math.hypot(...c.position.map((x,j)=>x-seen.get(key)[j])))
    maxPin=Math.max(maxPin,c.error)
  }
  if(m.engaged){++held;maxGrip=Math.max(maxGrip,m.gripGap)}
  maxReach=Math.max(maxReach,m.reachMiss)
  const y=scene.root.getObjectByName('Nia_Hips').position.y
  peak=Math.max(peak,y)
  if(t>3.6)settle=Math.max(settle,Math.abs(last-y))
  last=y
  for(const [o,b] of helperBoxes)b.setFromObject(o,true)
  for(const o of check){
    box.setFromObject(o,true)
    const peers=o.name.startsWith('Nia_')?helperBoxes.map(pair=>pair[1]):[]
    for(const b of [...bounds,...peers])if(box.intersectsBox(b)){
      overlap.copy(box).intersect(b).getSize(size)
      maxOverlap=Math.max(maxOverlap,Math.min(size.x,size.y,size.z))
    }
  }
}
assert.deepEqual([...supports],['RescueStep','RescueDeck'])
assert.ok(loaded>100&&held>loaded&&peak>last&&settle<1e-6)
assert.ok(Math.max(maxPin,maxSlide,maxGrip,maxOverlap,maxReach)<1e-6)
assert.ok(!scene.measure().engaged&&scene.measure().feet.every(c=>c.surface==='RescueDeck'))
scene.update(0)
assert.ok(scene.measure().gripGap>.5)
console.log(JSON.stringify({hz:120,samples:481,held,loaded,units:'meters',maxGrip,maxReach,maxSlide,maxPin,maxOverlap,peak,settledY:last,settle,supports:[...supports],limits:'Planar palm sockets and nominal sole contacts on two fixed supports. Overlap measures opposing actor mesh boxes and the two horizontal supports. No force, finger, cloth or wrist articulation validation.'},null,2))

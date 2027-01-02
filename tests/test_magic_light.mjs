// node tests/test_magic_light.mjs "/path/to/Kreelux Fidelity Lab"
import assert from 'node:assert/strict'
import {createRequire} from 'node:module'
import {resolve} from 'node:path'
import {magicLight} from '../scripts/magic_light.mjs'

const T=createRequire(resolve(process.argv[2]||'.','package.json'))('three')
const START=48,FPS=24,SPARKS=60,LIFE=.8 // the limits magic-sparks and spark-life of targets.py
const make=options=>magicLight(T,{name:'Knot',at:[1,2,3],color:0xff2036,start:START,size:.1,...options})
const fx=make({star:true})
assert.deepEqual(fx.group.position.toArray(),[1,2,3])
const particles=fx.group.children.filter(o=>o.isMesh)
assert.ok(particles.every(o=>o.userData.kreeluxParticle&&o.geometry===particles[0].geometry&&o.material===particles[0].material))
assert.equal(new Set(particles.map(o=>o.name)).size,particles.length)
assert.ok(fx.controls.every(name=>fx.group.getObjectByName(name)))

const lit=o=>o.scale.x>.3
const burst=thing=>{
  const sparks=thing.group.children.filter(o=>o.isMesh),shown=[]
  for(let f=START-2;f<=START+30;f++){thing.sample(f);if(sparks.some(lit))shown.push([f,sparks.filter(lit).length])}
  return {most:Math.max(...shown.map(s=>s[1])),life:(shown.at(-1)[0]-shown[0][0]+1)/FPS,first:shown[0][0]}
}
const good=burst(fx)
assert.ok(good.most>=SPARKS&&good.life<=LIFE&&good.first>=START,JSON.stringify(good))
assert.ok(burst(make({sparks:20})).most<SPARKS) // a poor burst misses the same number

// Up in 0.1 s, hold 0.1, down in 0.4, dark on every other frame.
const at=(thing,s)=>{thing.sample(START+s*FPS);return thing.lamp.intensity}
const top=at(fx,.15)
assert.ok(top>0&&!fx.lamp.castShadow)
for(const [s,share] of [[-1,0],[0,0],[.05,.5],[.1,1],[.2,1],[.4,.5],[.6,0],[9,0]])
  assert.ok(Math.abs(at(fx,s)/top-share)<1e-9,`${s} s`)
assert.ok(at(make({times:[.1,2,.4]}),2)===top)

// Any frame, in any order, gives the same picture. The sparks start inside the thing and stay within reach.
const look=f=>{fx.sample(f);return [fx.lamp.intensity,...particles.flatMap(o=>[...o.position,...o.scale])]}
const early=look(START+5)
look(START+14);look(0)
assert.deepEqual(look(START+5),early)
for(let f=START-3;f<START+30;f++){
  assert.ok(look(f).every(Number.isFinite)&&particles.every(o=>o.scale.x>1e-5))
  for(const o of particles)assert.ok(o.position.length()<(f<=START?.05:.4)+1e-6,`${o.name} at ${f}`)
}

// Keys only where something happens, on whole frames, and one at each end of the take: three_handoff.py lays every
// clip from the first frame of the take, and shorter ones lost all their sparks.
const tracks=fx.tracks(24,120)
assert.equal(tracks.length,2*particles.length)
for(const t of tracks){
  assert.ok(t.times.length<=LIFE*FPS+4)
  assert.ok(t.times.every(s=>Math.abs(s*FPS-Math.round(s*FPS))<1e-4))
  assert.equal(t.times[0],0)
  assert.equal(t.times.at(-1),4)
  assert.equal(Math.round(t.times[1]*FPS),START-24)
}
const scene=new T.Scene()
scene.add(fx.group)
const mixer=new T.AnimationMixer(scene)
mixer.clipAction(new T.AnimationClip('Take',4,tracks)).play()
const wanted=look(START+7).slice(1)
look(0)
mixer.setTime((START+7-24)/FPS)
particles.flatMap(o=>[...o.position,...o.scale]).forEach((v,i)=>assert.ok(Math.abs(v-wanted[i])<1e-5))
assert.equal(fx.tracks(START,START+90)[0].times[1],Math.fround(1/FPS))
assert.throws(()=>fx.tracks(START+1,120))
assert.throws(()=>fx.tracks(24,START+5)) // the take ends while sparks still fly

const note=fx.lamp.userData.kreeluxMagic
assert.deepEqual({...note,power:undefined},{start:START,fps:FPS,up:.1,hold:.1,down:.4,size:.1,star:true,power:undefined})
assert.equal(note.power,top)
for(const bad of [{name:'a b'},{at:[1,2]},{at:[0,0,NaN]},{color:undefined},{start:1.5},{start:-1},{size:0},{times:[.1,.1]},
    {times:[0,.1,.4]},{strength:-1},{sparks:2000},{star:'yes'},{fps:0}])assert.throws(()=>make(bad),JSON.stringify(bad))
assert.throws(()=>fx.sample(NaN))
fx.dispose()
assert.equal(scene.children.length,0)
console.log('PASS lamp times, burst, scrubbing, sparse keys and notes for the finish',good)

// node tests/test_weather.mjs "/path/to/folder with node_modules/three"
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {createRequire} from 'node:module'
import {resolve} from 'node:path'
import {LOOKS,snowCover,wetMaterial,puddles,umbrella,snowman,seasonRun,weather,lightLook} from '../scripts/weather.mjs'
const T=createRequire(resolve(process.argv[2]||'.','package.json'))('three')
const limits=readFileSync(new URL('../scripts/targets.py',import.meta.url),'utf8')
const least=name=>Number(limits.match(new RegExp(`"${name}": \\("[^"]*", ([\\d.]+)`))[1])
const presets=readFileSync(new URL('../scripts/build_sky.py',import.meta.url),'utf8')
for(const {sky} of Object.values(LOOKS))assert.match(presets,new RegExp(`^    "${sky}": dict\\(`,'m'))

// A camera that pushes in on a head: the picture stays full and the face stays clear, however it is scrubbed.
const camera=z=>{
  const c=new T.PerspectiveCamera(50,9/16,.1,200)
  c.position.set(.3,1.5,z);c.lookAt(0,1.4,-4);c.updateMatrixWorld();return c
}
const head=[0,1.45,0],eyes=[6,5,4].map(camera)
const views=eyes.map(c=>({camera:c,faces:[head]}))
const blocks=(c,p)=>{
  const ray=new T.Vector3(...head).sub(c.position),k=p.clone().sub(c.position).dot(ray)/ray.lengthSq()
  return k>0&&k<1&&p.distanceTo(c.position.clone().addScaledVector(ray,k))<.4*k
}
const fewest=(fx,to=12)=>{
  let low=Infinity
  for(let t=0;t<to;t+=1/6)for(const c of eyes)low=Math.min(low,fx.inPicture(c,t).length)
  return low
}
const report={}
for(const look of ['rain','storm','snow'])for(const cubes of [false,true]){
  const fx=weather(T,{look,views,cubes,seed:7}),need=least(look==='snow'?'snow':'rain')
  report[look]=[fewest(fx),fx.triangles,fx.controls.length]
  assert.ok(report[look][0]>=need,look+' '+report[look])
  assert.ok(fewest(weather(T,{look,views,cubes,seed:7,count:need/3}),2)<need)   // too few must show
  assert.ok(fx.controls.length<=12&&fx.triangles<40000)
  const covered=f=>{
    let n=0
    for(let t=0;t<6;t+=.1)for(const c of eyes)n+=f.inPicture(c,t).filter(p=>blocks(c,p)).length
    return n
  }
  assert.equal(covered(fx),0)
  assert.ok(covered(weather(T,{look,views:views.map(v=>({camera:v.camera})),cubes,seed:7}))>0)
  // Same picture at the same time, and a part only jumps back up while it is shrunk away.
  const state=t=>{fx.sample(t);return fx.group.children.map(o=>[...o.position,...o.scale])}
  const first=state(3.25);state(9);assert.deepEqual(state(3.25),first)
  for(let f=1,was=state(0);f<24*30;f++){
    const now=state(f/24)
    now.forEach((row,i)=>assert.ok(row[1]<=was[i][1]||(row[3]<.001&&was[i][3]<.001),look+' jumps in sight at '+f))
    was=now
  }
}
for(const bad of [{look:'fog'},{look:'clear'},{views:[]},{seed:.5},{count:0},{name:'a b'}])
  assert.throws(()=>weather(T,{look:'rain',views,...bad}))

// Ground: darker and shinier when wet; snow lies on what faces up, closed down to the edge it lies on.
const sand=new T.MeshStandardMaterial({color:0xd8b98a,roughness:.9}),wet=wetMaterial(sand)
assert.ok(wet.color.r<.6*sand.color.r&&wet.roughness<.6*sand.roughness&&sand.roughness===.9)
const step=new T.Mesh(new T.BoxGeometry(2,1,2),sand)
step.position.y=.5;step.rotation.y=.4
const cap=snowCover(T,step,{depth:.1})
step.add(cap);step.updateMatrixWorld(true)
const box=new T.Box3().setFromObject(cap)
assert.ok(Math.abs(box.min.y-1)<1e-6&&box.max.y>1.05&&box.max.y<1.16,JSON.stringify(box))
const edges=new Map(),spots=new Map(),{index}=cap.geometry,at=cap.geometry.attributes.position
const spot=i=>{const k=[at.getX(i),at.getY(i),at.getZ(i)].map(v=>v.toFixed(5)).join();if(!spots.has(k))spots.set(k,spots.size);return spots.get(k)}
for(let i=0;i<index.count;i+=3)for(let k=0;k<3;k++){
  const e=[spot(index.getX(i+k)),spot(index.getX(i+(k+1)%3))].sort((a,b)=>a-b).join()
  edges.set(e,(edges.get(e)||0)+1)
}
assert.equal([...edges.values()].filter(n=>n===1).length,4)          // open only underneath, along the box's own top edge
const wall=new T.Mesh(new T.PlaneGeometry(1,1),sand)
assert.throws(()=>snowCover(T,wall),/faces up/)
assert.throws(()=>snowCover(T,new T.InstancedMesh(step.geometry,sand,2)),/InstancedMesh/)
const pools=puddles(T,{spots:[[0,1,.6],[2,1,.4]],height:(x)=>x*.01})
pools.geometry.computeBoundingBox()
assert.ok(pools.geometry.boundingBox.max.y<.05&&pools.material.roughness<.1)
const [i,j,k]=[0,1,2].map(n=>new T.Vector3().fromBufferAttribute(pools.geometry.attributes.position,pools.geometry.index.getX(56*6+n)))
assert.ok(j.sub(i).cross(k.sub(i)).y>0)                              // seen from above
for(const state of ['open','flipped','folded'])assert.ok(new T.Box3().setFromObject(umbrella(T,{state})).getSize(new T.Vector3()).y>1)
assert.throws(()=>umbrella(T,{state:'lost'}))
assert.ok(new T.Box3().setFromObject(snowman(T)).max.y>1.2)

// Four looks of one place within three seconds, switched the way the handoff wants it.
const parts=Object.fromEntries(['clear','rain','snow','sunset'].map(name=>[name,[Object.assign(new T.Group(),{name:'Look_'+name})]]))
const dry=Object.assign(new T.Group(),{name:'Dry'})
parts.clear.push(dry);parts.sunset.push(dry)
const run=seasonRun({parts,start:1})
const names=new Set(),shown=t=>{run.sample(t);return Object.values(parts).flat().filter(o=>o.scale.x).map(o=>o.name)}
for(let f=24;f<24+72;f++)names.add(run.at(f/24))
assert.equal(names.size,least('seasons'))
assert.deepEqual(shown(0),['Look_clear','Dry','Dry']);assert.deepEqual(shown(1.7),['Look_rain']);assert.deepEqual(shown(99),['Dry','Look_sunset','Dry'])
const events=run.events(101,101+95,24)
assert.deepEqual(events.filter(e=>e.node==='Dry').map(e=>[e.frame,e.visible]),[[101,true],[140,false],[169,true]])
assert.ok(events.every(e=>e.type==='switch'&&run.controls.includes(e.node)))
// A rock that stands there in every look never switches, and the transfer to Blender refuses a switch that isn't one.
const rock=Object.assign(new T.Group(),{name:'Rock'})
const still=seasonRun({parts:Object.fromEntries(Object.entries(parts).map(([look,list])=>[look,[...list,rock]])),start:1})
assert.deepEqual(still.events(101,101+95,24),events);assert.ok(still.controls.includes('Rock'))
assert.throws(()=>seasonRun({parts:{clear:[]}}))
// Two things with one name would switch each other. The umbrellas of two looks have names of their own.
assert.deepEqual(seasonRun({parts:{clear:[umbrella(T)],storm:[umbrella(T,{state:'flipped'})]}}).controls,['Umbrella_open','Umbrella_flipped'])
assert.throws(()=>seasonRun({parts:{clear:[umbrella(T)],rain:[umbrella(T)]}}),/share the name Umbrella_open/)
// start is seconds of the take. A film frame there would never switch.
assert.throws(()=>seasonRun({parts,start:684}).events(601,840,24),/sunset.*685\.80 s.*ends at 9\.96 s.*longer.*seconds from the first frame/s)
assert.throws(()=>run.events(101,167,24),/sunset/);assert.equal(run.events(101,169,24).at(-1).frame,169)
const scene=new T.Scene(),sun=new T.DirectionalLight(),fill=new T.HemisphereLight()
lightLook(T,scene,'storm',{sun,fill,heading:90})
assert.ok(sun.position.x>0&&Math.abs(sun.position.z)<1e-6&&scene.fog.far<LOOKS.clear.air[1])
console.log('PASS weather: fewest in the picture, triangles, parts',JSON.stringify(report))

// node tests/test_villager_motion.mjs "/path/to/Kreelux Fidelity Lab"
// Check the real SP2 rigid GLBs. Strip only material references in memory so
// the Node loader needs no browser image decoder. Pixel review stays in shots.
import {strict as assert} from 'node:assert'
import {createRequire} from 'node:module'
import {resolve} from 'node:path'
import {readFileSync} from 'node:fs'
import {villagerMotion} from '../scripts/villager_motion.mjs'
import {watchTarget} from '../scripts/villager_gaze.mjs'

const require=createRequire(resolve(process.argv[2]||'.','package.json'))
const T=await import(require.resolve('three').replace(/three\.cjs$/,'three.module.js'))
const {GLTFLoader}=await import(require.resolve('three/addons/loaders/GLTFLoader.js'))
const loader=new GLTFLoader()
async function load(id){
  const data=readFileSync(new URL('../assets/actions-and-stuff/1.13-full/models/'+id+'.glb',import.meta.url))
  const n=data.readUInt32LE(12)
  const gltf=JSON.parse(data.subarray(20,20+n))
  if(id==='villager_v2_variant_23'){
    const source=name=>gltf.animations.find(a=>a.name===name)?.extras.source
    assert.equal(source('dszpta'),'animation.oreville_ans.rdhlqf')
    assert.equal(source('dqgmsi'),'animation.oreville_ans.wxtfql')
  }
  for(const mesh of gltf.meshes)for(const p of mesh.primitives)delete p.material
  const plain=Buffer.from(JSON.stringify(gltf))
  assert(plain.length<=n)
  data.fill(32,20,20+n)
  plain.copy(data,20)
  const {scene,animations}=await loader.parseAsync(data.buffer.slice(data.byteOffset,data.byteOffset+data.length),'')
  scene.animations=animations
  return scene
}
function transform(rig,name){
  const node=rig.getObjectByName(name)
  node.updateWorldMatrix(true,false)
  return node.matrixWorld.toArray()
}
function near(actual,expected,label){
  assert(Math.abs(actual-expected)<1e-5,label+' expected '+expected+', got '+actual)
}
function testAvoidance(source){
  const get=(rig,name)=>rig.getObjectByName(name)
  const brow=get(source,'egfg3jgo')
  // Independent playback of the two GLB aliases selected by controller ekeawm.
  // Compare every keyed channel with no look offset, even constant tracks at t=0.
  function reference(time){
    const rig=source.clone(), mixer=new T.AnimationMixer(rig)
    for(const name of ['dszpta','dqgmsi']){
      const action=mixer.clipAction(rig.animations.find(c=>c.name===name))
      action.clampWhenFinished=true
      action.setLoop(T.LoopOnce,1).setEffectiveWeight(Math.min(time/.12,1)).play()
    }
    mixer.setTime(time)
    return rig
  }
  function sample(time,yaw=0,pitch=0,blink=false){
    const rig=source.clone(), native=reference(time)
    const root=get(native,'root'), eye=root.worldToLocal(get(native,'head').getWorldPosition(new T.Vector3()))
    eye.y+=get(native,'ja89l_6q6').position.y
    const angle=T.MathUtils.degToRad(yaw)
    const target=root.localToWorld(eye.add(new T.Vector3(Math.sin(angle),-Math.tan(T.MathUtils.degToRad(pitch)),-Math.cos(angle))))
    const result=watchTarget(T,rig,target,{avoidSeconds:time,blink})
    near(result.yaw,yaw,'entity yaw')
    near(result.pitch,pitch,'entity pitch')
    if(!yaw&&!pitch&&!blink){
      for(const bone of ['root','waist','head','2jek','egfg3jgo','6q6da5k','d67l_6q6','ja89l_6q6','fgk6']){
        const expected=transform(native,bone)
        transform(rig,bone).forEach((v,i)=>near(v,expected[i],bone+' at '+time))
      }
    }
    assert.equal(get(rig,'egfg3jgo').geometry,brow.geometry)
    assert.deepEqual(get(rig,'head').children.map(o=>o.name),get(source,'head').children.map(o=>o.name))
    assert.equal(get(rig,'6q6da5k').children.length,2)
    return name=>get(rig,name)
  }
  const held=sample(9.5)
  near(held('egfg3jgo').position.y*16,5.3,'single raised brow')
  near(held('6q6da5k').scale.y,.3,'wide eyes')
  for(const pupil of ['ja89l_6q6','d67l_6q6']){
    near(held(pupil).position.y*16,3.7,'pupil height')
    held(pupil).scale.toArray().forEach(v=>near(v,.7,'pupil scale'))
  }
  for(const time of [0,.06,.125,.1875,.25,.625,7,7.04])sample(time)
  const recoil=sample(.1875)
  near(recoil('root').scale.y,.98,'recoil squash')
  near(recoil('head').position.y*16,-1,'recoil head')
  near(recoil('waist').position.y*16,12-1.7,'recoil waist')
  // animations/luw.json wreqkw. GLB conversion mirrors X, keeps Z roll.
  for(const side of [-1,1]){
    const pose=sample(1,side*30,-20)
    const euler=new T.Euler().setFromQuaternion(pose('head').quaternion,'ZYX')
    near(T.MathUtils.radToDeg(euler.y),-side*23.1,'head yaw')
    near(T.MathUtils.radToDeg(euler.x),10,'head pitch')
    near(T.MathUtils.radToDeg(pose('egfg3jgo').rotation.z),side*1.5,'brow roll')
    near(pose('egfg3jgo').position.y*16,5.83,'brow lift')
    near(pose('ja89l_6q6').position.x*16,side>0?1.875:1.35,'positive X pupil')
    near(pose('d67l_6q6').position.x*16,side>0?-1.35:-1.875,'negative X pupil')
    near(pose('d67l_6q6').position.y*16,3.95,'pupil pitch')
    near(pose('6q6da5k').scale.y,.21,'lid pitch')
  }
  near(sample(1,30,-20,true)('6q6da5k').scale.y,2.02,'zqijur override')
  sample(9.5) // A fresh seek must not retain a blink, glance or recoil.
}
for(const id of ['villager_v2_variant_23','villager_v2_variant_14','wandering_trader']){
  const source=await load(id), child=id.endsWith('_14'),trader=id==='wandering_trader'
  const gesture=trader?null:'ciducd'
  const head=source.getObjectByName('head')
  head.material=new T.MeshBasicMaterial({map:new T.CanvasTexture(child?{width:68,height:82}:{width:64,height:64})})
  source.rotation.y=Math.PI
  if(id==='villager_v2_variant_23')testAvoidance(source)
  source.getObjectByName('2jek').rotation.x=1.32
  const sample=(time,options={})=>{
    const rig=source.clone()
    villagerMotion(T,rig,time,{child,trader,gesture,...options})
    return rig
  }
  const open=sample(.81),shut=sample(2.17)
  assert.equal(open.getObjectByName('6q6da5k').children.length,2)
  assert.equal(open.getObjectByName('6q6da5k').scale.y,1)
  assert.equal(shut.getObjectByName('6q6da5k').scale.y,2.02)
  assert.equal(source.getObjectByName('6q6da5k').children.length,0)
  assert.deepEqual(transform(open,'head'),transform(sample(.81),'head'),'seek order')
  const held=sample(.81,{phase:.33,travelWeight:1,bodyWeight:0})
  for(const name of ['leftleg','rightleg','waist','body','2jek','rightitem'])
    assert.deepEqual(transform(held,name),transform(source,name),id+' '+name)
  for(const name of ['leftleg','rightleg'])
    assert.deepEqual(transform(sample(.75,{phase:.21,running:true,travelWeight:.85}),name),transform(source,name))
  if(!trader){
    const plain=sample(.81,{gesture:null})
    for(const name of ['head','egfg3jgo','2jek'])
      assert.notDeepEqual(transform(open,name),transform(plain,name),name+' source animation')
    for(const action of ['ciducd','tculwn','hyopyb','lsswib','vmmadd','qofebb']){
      for(const t of [0,.41,.92,1.4,2.48,3.1]){
        const rig=sample(t,{gesture:action})
        for(const bone of ['head','2jek','body'])assert(transform(rig,bone).every(Number.isFinite))
      }
    }
  }
  assert.throws(()=>sample(.5,{gesture:'unknown'}),/incompatible/)
  assert.throws(()=>sample(NaN),RangeError)
}
console.log('PASS: SP2 avoidance, recoil, gaze, six gestures, deterministic seek, protected contacts, foot plants and eyelids')

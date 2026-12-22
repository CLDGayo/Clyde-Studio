// node tests/test_talking_faces.mjs /path/to/project-with-three
import assert from 'node:assert/strict'
import {createRequire} from 'node:module'
import {resolve} from 'node:path'
import {bakeSpeech} from '../scripts/talking_faces.mjs'
const T=createRequire(resolve(process.argv[2]||'.','package.json'))('three')
const parent=new T.Group(),face=new T.Mesh(new T.BoxGeometry()),other=face.clone(),hair=face.clone()
face.userData.selector=other.userData.selector=true
other.scale.setScalar(.00001)
parent.add(face,other,hair)
const materials=new Map()
const bank={actor:'JUNE',get(id,mouth){
  const key=id+mouth
  if(!materials.has(key)){
    const mat=new T.MeshBasicMaterial()
    mat.userData.expression={mouthOpen:mouth!==3}
    materials.set(key,mat)
  }
  return materials.get(key)
}}
for(const fps of [24,30,60]){
 const opts={fps,firstFrame:51,endFrame:81,visibleRanges:[[53,57],[61,70],[71,79]],
   cues:[{frame:51,mouth:3},{frame:54,mouth:6},{frame:59,mouth:9},{frame:70,mouth:3}],
   expressions:[{frame:51,id:'smile',emotion:'happy'},{frame:60,id:'worried',emotion:'concerned'}]}
 assert.throws(()=>bakeSpeech(T,other,bank,opts))
 assert.throws(()=>bakeSpeech(T,face,bank,{...opts,visibleRanges:[[55,61],[61,74]]}))
 assert.throws(()=>bakeSpeech(T,face,bank,{...opts,cues:[{frame:51,mouth:11}]}))
 const speech=bakeSpeech(T,face,bank,opts)
 assert.equal(other.parent,null)
 assert.equal(hair.parent,parent)
 assert.deepEqual(speech.events.map(x=>[x.frame,x.type]),[[53,'face'],[54,'face'],[58,'switch'],[61,'face'],[70,'face'],[80,'switch']])
 assert.equal(speech.events[3].id,'worried')
 const clip=new T.AnimationClip('test',-1,speech.tracks)
 const mix=new T.AnimationMixer(parent),action=mix.clipAction(clip)
 action.setLoop(T.LoopOnce,1);action.clampWhenFinished=true;action.play()
 for(let frame=51;frame<=81;frame++){
  action.time=Math.fround((frame-51)/fps);mix.update(0)
  const shown=speech.nodes.filter(x=>x.scale.x>.5)
  const event=speech.events.filter(e=>e.frame<=frame).at(-1)
  assert.deepEqual(shown.map(x=>x.name),event?.type==='face'?[event.layer]:[])
 }
 speech.restore()
 assert.equal(face.parent,parent);assert.equal(other.parent,parent);assert.equal(parent.children.length,3)
}
console.log('PASS speaking face keys, actor absences, re-entry, closed holds, selector isolation and restoration at 24/30/60 fps')

// Exercise the complete verified pack catalog and the actual cue scheduling API.
import assert from 'node:assert/strict'
import {soundIndex} from '../scripts/actions_sounds.mjs'
import {schedule} from '../scripts/actions_sound_sync.mjs'

const db=soundIndex()
const base={fps:24,frames:240,profile:'SP2'}
const go=(events,options={})=>schedule(db,{...base,...options,events},new Set(['chest_open','gravel1']))
assert.deepEqual(db.counts,{files:958,definitions:479,localDefinitions:400,timelineFiles:238,stateFiles:510,motion:737,event:207,definition:11,unbound:3,routed:944})
assert.equal(new Set(db.sounds.map(r=>r.sha256)).size,958)
assert.deepEqual(db.sounds.filter(r=>r.status==='unbound').map(r=>r.id).sort(),['ans:mfv','ans:mfw','ans:nif'])
const routes=db.routes.filter(r=>r.kind!=='event')
assert.equal(routes.length,3677)
assert.equal(routes.filter(r=>r.kind==='timeline').length,549)
for(const s of db.sounds){
  assert(s.onset>=0&&s.onset<s.samples)
  assert(s.routes.every(i=>s.definitions.includes(db.routes[i].id)))
}
const bow={kind:'timeline',client:'minecraft:bow',alias:'xltraw',frame:25,gain_db:-12}
const [c]=go([bow]).cues
assert.equal(c.time,1.7917)
assert.equal(c.origin.definition,'oreville_ans:cuagqk_2d')
assert.equal(go([{...bow,speed:2}]).cues[0].time,1+.7917/2)
assert.equal(go([{...bow,duration:.5}]).cues.length,0)
assert.equal(go([{...bow,frame:240}]).cues.length,0)
const loop={...bow,client:'minecraft:trapped_chest',alias:'xgscmn',time:0,plays:3}
delete loop.frame
assert.deepEqual(go([loop]).cues.map(q=>q.time),[.75,1.75,2.75])
assert.throws(()=>go([{...bow,plays:2}]))
const step={kind:'state',client:'minecraft:villager_v2',alias:'sfbfzz',state:'lalsxc',frame:47,gain_db:0}
const hits=[step,{...step,state:'yvzior',frame:56}]
const result=go(hits)
assert.deepEqual(result,go(hits))
assert.deepEqual(result.cues.map(q=>q.time),[46/24,55/24])
assert.notEqual(result.cues[0].id,result.cues[1].id)
assert.equal(result.cues[0].origin.definition,'oreville_ans:mobnvn')
assert.equal(result.cues[0].trim_samples,db.sounds.find(x=>x.id===result.cues[0].id).onset)
assert(Math.abs(result.cues[0].gain_db-20*Math.log10(.05))<.00001)
assert.equal(go([{...step,wiki:'gravel1'}]).cues[0].id,result.cues[0].id)
assert.equal(go([{...step,align:'start'}]).cues[0].trim_samples,0)
const missing={kind:'event',client:'minecraft:chest',event:'open',frame:1,wiki:'chest_open',gain_db:-8}
assert.equal(go([missing]).cues[0].origin.library,'wiki')
assert.equal(go([{...missing,wiki:undefined}]).unresolved.length,1)
assert.equal(go([{...missing,client:step.client,event:'step'}]).cues.length,0)
for(const mob of ['donkey','mule','skeleton_horse','zombie_horse']){
  for(const event of ['gallop','heavy.step'])for(const variant of [undefined,'gravel']){
    const silent=go([{...missing,client:'minecraft:'+mob,event,variant,wiki:'gravel1'}])
    assert.equal(silent.cues.length,0)
    assert.equal(silent.unresolved.length,0)
    assert.deepEqual(silent.skipped.map(s=>s.reason),['pack silence'])
  }
}
assert.equal(go([{...step,muted:true,wiki:'gravel1'}]).cues.length,0)
assert.throws(()=>go([{...step,frame:0}]))
assert.throws(()=>go([{...bow,speed:0}]))
assert.throws(()=>go([{...step,file:'ans:nif'}]))
const layered={...step,client:'minecraft:player',alias:'wqrfcb',state:'lightning_rod'}
assert.deepEqual(go([layered]).cues.map(q=>q.origin.effect),['urnoit','sszzil'])
const bolt={...missing,client:'minecraft:lightning_bolt',event:'thunder'}
const [thunder]=go([bolt]).cues
assert.equal(thunder.origin.sourceLevel,1000)
assert(thunder.gain_db<=bolt.gain_db)
const hit={...missing,client:'minecraft:drowned',event:'attack',variant:'wooden_sword'}
assert.equal(go([hit]).cues[0].origin.definition,'oreville_ans:akeqtm_3d')
const shiver={...loop,client:'minecraft:warden',alias:'shiver',plays:2}
assert.throws(()=>go([shiver]),/measured length/)
assert.deepEqual(go([{...shiver,clipLength:.6}]).unresolved.map(r=>r.time),[0,.6])
assert.throws(()=>go([{...step,client:'minecraft:rabbit'}]),/clientFile/)
// Every independently evidenced file can produce a cue at its original trigger.
const events=[]
for(const sound of db.sounds.filter(s=>s.routes.length)){
  const r=db.routes[sound.routes[0]]
  events.push({kind:r.kind,client:r.client,profile:r.profile,clientFile:r.clientFile,
    alias:r.alias,state:r.state,event:r.event,variant:r.variant,effect:r.effect,
    file:sound.id,actor:sound.id,time:0,gain_db:-10})
}
const all=go(events,{frames:24*600})
assert.equal(all.unresolved.length,0)
assert.deepEqual(new Set(all.cues.map(c=>c.id)),new Set(events.map(e=>e.file)))
console.log('PASS: 944 source-linked files scheduled, 14 preserved without triggers, timeline timing, states, events, priority, silence and retiming.')

// Offline regression against the user's verified three-profile pack.
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {join} from 'node:path'
import {execFileSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'
import {dest,openPack} from '../scripts/actions_motion.mjs'

const tool=fileURLToPath(new URL('../scripts/actions_trace.mjs',import.meta.url))
const run=(...args)=>execFileSync(process.execPath,[tool,...args],{encoding:'utf8'})
const pack=openPack()
const db=JSON.parse(readFileSync(join(dest,'trace-v1/index.json')))
const {definitions,clients,effects,counts}=db
assert.equal(JSON.parse(run('verify')).added,0)
assert.equal(clients.length,pack.resources.bindings.length)
assert.equal(definitions.length,3654+1052+1352)
assert.equal(counts.states,4966)
assert.equal(counts.transitions,7707)
assert.equal(counts.timelineDefinitions,300)
assert.equal(counts.uvControllers,36)
assert.equal(counts.animatedClients,2207)
assert.equal(effects.flipbooks.length,152)
assert.equal(effects.particles.length,530)
assert.equal(effects.particles.filter(e=>e.flipbook).length,183)
assert.equal(effects.particles.filter(e=>Object.values(e.textures).includes(null)).length,43)
const named=new Set(),routed=new Set(),unknown=new Set()
for(const c of clients){
  const data=JSON.parse(pack.raw(c.source))
  const desc=(data['minecraft:client_entity']??data['minecraft:attachable']).description
  assert.deepEqual(c.aliases,desc.animations??{})
  assert.deepEqual(c.roots,(desc.scripts?.animate??[]).flatMap(r=>typeof r==='string'?[[r,null]]:Object.entries(r)))
  assert.deepEqual(Object.keys(c.profiles),pack.active(c.source))
  for(const [p,l] of Object.entries(c.profiles)){
    for(const [alias,{id,refs}] of Object.entries(l.links)){
      for(const i of refs){
        const d=definitions[i]
        assert.equal(d.id,id)
        assert(d.profiles.includes(p))
        if(Object.hasOwn(c.aliases,alias))named.add(i)
        if(l.reachable.includes(alias))routed.add(i)
      }
    }
    for(const [a] of c.roots)assert(l.reachable.includes(a))
    for(const a of l.unresolved){
      assert.equal(l.links[a].refs.length,0)
      unknown.add(l.links[a].id)
    }
    for(const a of l.reachable)for(const i of l.links[a].refs){
      const def=definitions[i]
      for(const name of def.reachableStates??[])for(const next of def.states[name].animations??[]){
        for(const name of typeof next==='string'?[next]:Object.keys(next))assert(l.reachable.includes(name))
      }
    }
  }
}
assert.equal([...named].filter(i=>definitions[i].kind==='animations').length,3622)
assert.equal([...routed].filter(i=>definitions[i].kind==='animations').length,3512)
assert.equal(counts.unreachableStates,7)
assert.equal(counts.missingControllerEntries,2)
for(const d of definitions.filter(d=>d.states)){
  const pending=[d.initial], seen=new Set()
  while(pending.length){
    const name=pending.pop()
    if(seen.has(name)||!Object.hasOwn(d.states,name))continue
    seen.add(name)
    for(const next of d.states[name].transitions??[])pending.push(...Object.keys(next))
  }
  assert.deepEqual(new Set(d.reachableStates),seen)
}
assert.equal(unknown.size,39)
assert.match(run('trace','minecraft:player','SP2','attack'),/v\.attack_time/)
assert.match(run('trace','minecraft:iron_chestplate','SP2'),/attachables\//)
assert.match(run('trace','minecraft:villager_v2','SP2','is_avoiding_mobs'),/scgkpf .*dszpta/)
assert.match(run('trace','minecraft:villager_v2','SP2','dszpta'),/rdhlqf/)
assert.match(run('trace','minecraft:villager_v2','SP2','raise_arms'),/unresolved in pack/)
assert.match(run('trace','minecraft:bow','SP2','shoot'),/GLB bow\n/)
assert.match(run('trace','minecraft:bow','SP1','shoot'),/GLB bow_sp1\n/)
assert.match(run('trace','minecraft:player','SP0'),/scripts\.animate/)
assert.match(run('find','rain_splash_particle'),/particles\//)
console.log('PASS all source clients, nested state edges, unresolved aliases, profiles, effects and representative lookups')

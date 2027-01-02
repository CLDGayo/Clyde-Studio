// Read-only regression for the private 1.13 animation library.
import {strict as assert} from 'node:assert'
import {spawnSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'

const tool=fileURLToPath(new URL('../scripts/actions_motion.mjs',import.meta.url))
function run(...args){
  const job=spawnSync(process.execPath,[tool,...args],{encoding:'utf8'})
  assert.equal(job.status,0,job.stderr)
  return job.stdout.trim().split('\n')
}
const report=JSON.parse(run('verify')[0])
assert.equal(report.added,0)
assert.equal(report.verified,true)
const aliases=run('aliases','minecraft:villager_v2','SP2')
assert.equal(aliases.length,82)
assert.ok(aliases.every(row=>row.startsWith('minecraft:villager_v2 | SP2 |')))
assert.equal(aliases.filter(row=>row.includes(' | external | ')).length,2)
assert.equal(aliases.filter(row=>row.includes(' | animation_controllers | ')).length,24)
assert.equal(run('list','villager_v2','SP2').length,56)
const clips=run('clips','villager_v2')
assert.equal(clips.length,13)
assert.ok(clips.some(row=>row.startsWith('sleep | animation.oreville_ans.shaveh | animations/luw.json')))
assert.ok(run('list','animations/luw.json sleep','SP2').some(row=>row.includes('villager_v2/sleep')))

// The same ID resolves to different source files and converted GLBs by profile.
const id='animation.oreville_ans.mpfjhd'
const base=JSON.parse(run('show',id,'SP2')[0]),alternate=JSON.parse(run('show',id,'SP1')[0])
assert.equal(base.source,'animations/mao.json')
assert.equal(alternate.source,'subpacks/SP1/animations/mao.json')
assert.ok(base.glb.some(g=>g.model==='beetroot_seeds'&&g.clip==='attack'))
assert.ok(alternate.glb.some(g=>g.model==='beetroot_seeds_sp1'&&g.clip==='attack'))
assert.ok(alternate.glb.every(g=>g.profile==='SP1'))
assert.equal(run('show',id).length,2)
assert.equal(run('controllers','controller.render.oreville_ans.dbbdnu','SP1').length,2)
console.log('PASS source hashes, villager references, GLB matches, profile precedence and controller variants')

// Index only exact references in the verified Actions & Stuff 1.13 resources.
// No alias inference by filename. Game queries remain inert data.
import assert from 'node:assert/strict'
import {dirname,join,resolve,sep} from 'node:path'
import {existsSync,readFileSync,realpathSync,writeFileSync} from 'node:fs'
import {fileURLToPath} from 'node:url'
import {read,sha,openPack,dest,installFiles} from './actions_motion.mjs'
import {soundPage} from './actions_sounds_view.mjs'
import {schedule} from './actions_sound_sync.mjs'

export const root=join(dest,'sounds-v1')
const traceHash='70fe0b754a2095acaae602cc443c47f1839913fc4a7eb5a60e59c5625caa8c7d'
function checkedFile(folder,list,name){
  const row=read(join(folder,list)).toString().split('\n').find(x=>x.slice(66)===name)
  assert(row,'Missing checksum for '+name)
  return read(join(folder,name),row.slice(0,64))
}
export function soundIndex(){
  return JSON.parse(checkedFile(root,'SHA256SUMS','index.json'))
}

function traceMotion(trace,add){
  for(const client of trace.clients)for(const [profile,layer] of Object.entries(client.profiles)){
    for(const alias of layer.reachable)for(const ref of layer.links[alias].refs){
      const d=trace.definitions[ref]
      const common={client:client.id,clientFile:client.source,profile,alias,animation:d.id,source:d.source,ref}
      function route(effect,trigger){
        const id=client.sounds[effect]
        assert(id,'Missing alias '+effect+' in '+client.source)
        add({...common,...trigger,effect,id})
      }
      for(const [time,values] of Object.entries(d.timing?.sound_effects??{})){
        const at=Number(time)
        assert(Number.isFinite(at)&&at>=0)
        for(const {effect} of [values].flat())route(effect,{kind:'timeline',at,
          length:d.timing.animation_length,loop:d.timing.loop===true})
      }
      for(const state of d.reachableStates??[]){
        const block=d.states[state]
        if(!block.sound_effects)continue
        const incoming=[]
        for(const from of d.reachableStates)for(const edge of d.states[from].transitions??[]){
          if(Object.hasOwn(edge,state))incoming.push({from,when:edge[state]})
        }
        for(const {effect} of block.sound_effects)route(effect,{kind:'state',state,initial:d.initial===state,incoming})
      }
    }
  }
}

function traceEvents(game,add){
  function collect(client,events,parent={},variant,branch={}){
    for(const [event,value] of Object.entries(events??{})){
      const config=typeof value==='string'?{sound:value}:value
      // A volume-only override can deliberately suppress an engine sound.
      const volume=config.volume??branch.volume??parent.volume??1
      const pitch=config.pitch??branch.pitch??parent.pitch??1
      add({kind:'event',source:'sounds.json',client,event,variant,
        condition:variant?parent.variants.key:undefined,id:config.sound??null,volume,pitch,
        muted:volume===0||config.sound==='',config})
    }
  }
  for(const [name,entity] of Object.entries(game.entity_sounds.entities)){
    const client='minecraft:'+name
    collect(client,entity.events,entity)
    for(const [key,branch] of Object.entries(entity.variants?.map??{})){
      collect(client,branch.events,entity,key,branch)
    }
  }
  collect('global',game.individual_event_sounds.events)
  collect('named',game.individual_named_sounds)
  // The interactive table in this version is suppression-only.
  for(const [name,entity] of Object.entries(game.interactive_sounds.entity_sounds.entities)){
    for(const [event,variants] of Object.entries(entity.events))for(const [surface,sound] of Object.entries(variants)){
      assert.equal(sound,'')
      add({kind:'event',source:'sounds.json',client:'minecraft:'+name,event,variant:surface,
        interactive:true,id:null,muted:true})
    }
  }
  for(const [block,entity] of Object.entries(game.interactive_sounds.block_sounds)){
    collect('block:'+block,entity.events)
  }
}

export function assemble(){
  const {pack,raw,resources}=openPack()
  const trace=JSON.parse(read(join(dest,'trace-v1/index.json'),traceHash))
  const bank=JSON.parse(checkedFile(root,'bank.sha256','bank.json'))
  assert.equal(trace.pack.sha256,pack.sha256)
  assert.equal(bank.pack.sha256,pack.sha256)
  assert.equal(bank.rate,48000)
  const originals=resources.files.filter(f=>f.path.endsWith('.ogg'))
  assert.equal(originals.length,958)
  assert.equal(bank.sounds.length,originals.length)
  const files=new Map()
  bank.sounds.forEach((sound,i)=>{
    const name=originals[i].path
    const stem=name.split('/').at(-1).slice(0,-4)
    assert.equal(name,sound.source)
    assert.equal(sound.id,'ans:'+stem)
    assert.equal(sound.file,'files/'+stem+'.ogg')
    assert.equal(originals[i].sha256,sound.sha256)
    assert(Number.isInteger(sound.onset)&&sound.onset>=0&&sound.onset<sound.samples)
    read(join(root,sound.file),sound.sha256)
    files.set(name.slice(0,-4),sound)
    Object.assign(sound,{definitions:[],routes:[]})
  })
  const definitions=JSON.parse(raw('sounds/sound_definitions.json')).sound_definitions
  const routes=[]
  for(const [id,definition] of Object.entries(definitions)){
    const list=definition.sounds??definition['rp/sound_definition:sounds']?.sounds??[]
    // Retain the original order, repeated entries, pitch, volume and flags.
    definition.local=[]
    for(const [slot,item] of list.entries()){
      const name=typeof item==='string'?item:item.name
      const file=files.get(name)
      if(!file)continue
      definition.local.push({slot,file:file.id})
      if(!file.definitions.includes(id))file.definitions.push(id)
    }
    definition.muted=list.length>0&&list.every(item=>(typeof item==='string'?item:item.name)==='')
  }
  traceMotion(trace,r=>routes.push(r))
  traceEvents(JSON.parse(raw('sounds.json')),r=>routes.push(r))
  const reverse=new Map()
  for(const [i,r] of routes.entries()){
    if(!r.id||r.muted)continue
    if(!reverse.has(r.id))reverse.set(r.id,[])
    reverse.get(r.id).push(i)
  }
  const counts={files:files.size,definitions:Object.keys(definitions).length,
    localDefinitions:Object.values(definitions).filter(x=>x.local.length).length,
    timelineFiles:0,stateFiles:0,motion:0,event:0,definition:0,unbound:0}
  for(const sound of bank.sounds){
    sound.routes=[...new Set(sound.definitions.flatMap(id=>reverse.get(id)??[]))]
    const kinds=new Set(sound.routes.map(i=>routes[i].kind))
    if(kinds.has('timeline'))counts.timelineFiles++
    if(kinds.has('state'))counts.stateFiles++
    sound.status=kinds.has('timeline')||kinds.has('state')?'motion':
      kinds.has('event')?'event':sound.definitions.length?'definition':'unbound'
    counts[sound.status]++
  }
  counts.routed=counts.motion+counts.event
  return {...bank,schema:'kreelux-actions-sound-trace-v1',traceHash,counts,definitions,routes}
}

function install(build){
  const data=assemble()
  const files=new Map([['index.json',Buffer.from(JSON.stringify(data)+'\n')],
    ['counts.json',Buffer.from(JSON.stringify(data.counts,null,2)+'\n')],['Library.html',soundPage(data)]])
  files.set('SHA256SUMS',Buffer.from([...files].map(([path,b])=>sha(b)+'  '+path+'\n').join('')))
  const added=installFiles(new Map([...files].map(([path,bytes])=>['sounds-v1/'+path,bytes])),build)
  console.log(JSON.stringify({verified:true,added,...data.counts}))
}

function find(query,profile){
  const db=soundIndex(),terms=query.toLowerCase().split(/\s+/)
  let hits=0
  for(const s of db.sounds){
    const rows=s.routes.map(i=>db.routes[i]).filter(r=>!profile||!r.profile||r.profile===profile)
    if(profile&&!rows.length)continue
    for(const row of rows.length?rows:[null]){
      const line=[s.id,s.source,s.status,row?.profile??'*',row?.client,row?.clientFile,row?.alias,row?.animation,
        row?.state??row?.event??(row?.at!=null?row.at+'s':''),row?.variant,row?.effect,row?.id??s.definitions.join(',')].join(' | ')
      if(terms.every(t=>line.toLowerCase().includes(t))){console.log(line);hits++}
    }
  }
  if(!hits)throw Error('No local effect matches')
}
function sync(input,output){
  const folder=realpathSync(dirname(resolve(output)))
  const assets=resolve(dest,'../..')
  assert(folder!==assets&&!folder.startsWith(assets+sep),'Save cues outside the permanent libraries')
  const plan=JSON.parse(readFileSync(input,'utf8'))
  const wiki=new Set()
  if(plan.events?.some(e=>e.wiki)){
    const file=join(assets,'minecraft-sounds','index.json')
    if(existsSync(file))for(const {id} of JSON.parse(read(file)).sounds)wiki.add(id)
  }
  const sheet=schedule(soundIndex(),plan,wiki)
  writeFileSync(output,JSON.stringify(sheet,null,2)+'\n',{flag:'wx'})
  console.log(JSON.stringify({cues:sheet.cues.length,unresolved:sheet.unresolved.length,skipped:sheet.skipped.length,output}))
}
if(process.argv[1]&&existsSync(process.argv[1])&&realpathSync(process.argv[1])===realpathSync(fileURLToPath(import.meta.url))){
  try{
    const [op='verify',query,profile,...extra]=process.argv.slice(2)
    if((op==='build'||op==='verify')&&!query)install(op==='build')
    else if(op==='find'&&query&&!extra.length&&[undefined,'SP2','SP1','SP0'].includes(profile))find(query,profile)
    else if(op==='sync'&&query&&profile&&!extra.length)sync(query,profile)
    else throw Error('Use build, verify, find TERM [SP2|SP1|SP0] or sync EVENTS.json CUES.json')
  }catch(e){console.error(e.message);process.exitCode=1}
}

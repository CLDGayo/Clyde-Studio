// Offline trace of Actions & Stuff 1.13. Preserve source expressions as data.
// A structural path means a state is addressable, not that the game fired it.
import assert from 'node:assert/strict'
import {join} from 'node:path'
import {openPack,indexPack,installFiles,sha,dest,profiles,read} from './actions_motion.mjs'
import {traceEffects} from './actions_effects_trace.mjs'
import {catalogPage} from './actions_trace_view.mjs'

const folder='trace-v1'
const entries=(items=[])=>items.flatMap(item=>typeof item==='string'?[[item,null]]:Object.entries(item))
function add(map,key,value){
  if(!map.has(key))map.set(key,[])
  map.get(key).push(value)
}
function definitionIndex(rows){
  const byId=new Map()
  rows.forEach((row,i)=>{
    for(const p of row.profiles)add(byId,p+'/'+row.id,i)
  })
  return (p,id)=>byId.get(p+'/'+id)??[]
}

// A declared state can be disconnected. Preserve it in the source table but
// follow only the named entry and its possible outgoing transitions.
function fromEntry(states,entry){
  const seen=new Set()
  function follow(name){
    if(seen.has(name)||!Object.hasOwn(states,name))return
    seen.add(name)
    for(const [next] of entries(states[name].transitions))follow(next)
  }
  follow(entry)
  return [...seen]
}

function trace(pack,base){
  const {resources,catalog,active,raw}=pack
  const manifest=JSON.parse(base.rawFiles.get('manifest.json'))
  const files=new Map(),documents=new Map()
  // Keep the exact clients (including empty profile overrides), rigs, particle
  // simulations, UI and event tables beside the original motion and controller files.
  for(const {path} of resources.files){
    const key=path.replace(/^subpacks\/SP[012]\//,'')
    if(!/^(entity|attachables|models|particles|ui)\//.test(key)&&
       !['textures/flipbook_textures.json','textures/terrain_texture.json','textures/ui/realmsStoriesIconAnimated.png',
         'sounds/sound_definitions.json','sounds.json'].includes(key))continue
    assert(/^[\w./-]+$/.test(path)&&!path.split('/').includes('..'))
    files.set('source/'+path,raw(path))
  }
  const doc=path=>{
    if(!documents.has(path))documents.set(path,JSON.parse(files.get('source/'+path)??base.rawFiles.get(path)))
    return documents.get(path)
  }
  const effects=traceEffects(pack)
  const particles=definitionIndex(effects.particles)
  const geometry=resources.geometry.map(({id,source})=>({id,source,profiles:active(source)}))
  const rigs=definitionIndex(geometry)
  const definitions=[...manifest.animations,...manifest.controllers].map(({id,source,profiles,kind='animations',glb})=>{
    const body=doc(source)[kind][id]
    const row={id,source,profiles,kind}
    if(kind==='animation_controllers'){
      row.initial=body.initial_state??'default'
      row.states=body.states
      row.reachableStates=fromEntry(body.states,row.initial)
    }else if(kind==='render_controllers'){
      row.render=body
    }else{
      const {bones,...timing}=body
      row.bones=Object.keys(bones??{})
      row.timing=timing
      row.bindings=glb
    }
    row.queries=[...new Set(JSON.stringify(body).match(/\b(?:q|query)\.\w+/gi)??[])]
    return row
  })
  const resolve=definitionIndex(definitions)
  const models=new Map()
  for(const model of catalog.models)add(models,model.source,model.id)
  const used=new Set(),referenced=new Set()
  // Walk each profile independently. Every state and condition is preserved
  // in the controller table. A visited set breaks cycles between aliases.
  function routes(p,desc,roots){
    const links=Object.create(null),reachable=new Set(),unknown=new Set()
    const paths=(alias,id)=>links[alias]={id,refs:resolve(p,id)}
    for(const [alias,id] of Object.entries(desc.animations??{})){
      for(const ref of paths(alias,id).refs)referenced.add(ref)
    }
    function visit(alias){
      if(reachable.has(alias))return
      reachable.add(alias)
      const link=links[alias]??paths(alias,alias)
      if(!link.refs.length)unknown.add(alias)
      for(const ref of link.refs){
        used.add(ref)
        const controller=definitions[ref]
        for(const name of controller.reachableStates??[]){
          const state=controller.states[name]
          for(const [next] of entries(state.animations))visit(next)
        }
      }
    }
    for(const [alias] of roots)visit(alias)
    const renders=entries(desc.render_controllers).map(([id,condition])=>{
      const refs=resolve(p,id)
      for(const ref of refs){used.add(ref);referenced.add(ref)}
      return {id,condition,refs}
    })
    const match=(items,lookup)=>Object.fromEntries(Object.entries(items??{}).map(([key,id])=>[key,{id,refs:lookup(p,id)}]))
    return {links,reachable:[...reachable],unresolved:[...unknown],renders,
      geometry:match(desc.geometry,rigs),particles:match(desc.particle_effects,particles)}
  }
  const clients=resources.bindings.map(({id,source})=>{
    const data=doc(source)
    const entity=data['minecraft:client_entity']
    const desc=(entity??data['minecraft:attachable']).description
    assert.equal(desc.identifier,id,source)
    const roots=entries(desc.scripts?.animate)
    return {id,source,kind:entity?'entity':'attachable',roots,models:models.get(source)??[],
      aliases:desc.animations??{},sounds:desc.sound_effects??{},
      profiles:Object.fromEntries(active(source).map(p=>[p,routes(p,desc,roots)]))}
  })
  const layers=clients.flatMap(c=>Object.values(c.profiles))
  const states=definitions.flatMap(d=>Object.values(d.states??{}))
  const {animatedModels:animatedTextureModels,...effectCounts}=effects.counts
  const counts={...manifest.counts,...effectCounts,animatedTextureModels,
    clients:clients.length,animatedClients:clients.filter(c=>c.roots.length).length,
    entityFiles:clients.filter(c=>c.kind==='entity').length,attachableFiles:clients.filter(c=>c.kind==='attachable').length,
    aliases:clients.reduce((n,c)=>n+Object.keys(c.aliases).length,0),
    roots:clients.reduce((n,c)=>n+c.roots.length,0),states:states.length,
    transitions:states.reduce((n,s)=>n+entries(s.transitions).length,0),
    controllerCalls:states.reduce((n,s)=>n+entries(s.animations).length,0),
    uvControllers:definitions.filter(d=>d.render?.uv_anim).length,
    timelineDefinitions:definitions.filter(d=>d.timing?.timeline).length,
    mappedDefinitions:manifest.animations.filter((_,i)=>referenced.has(i)).length,
    reachableDefinitions:manifest.animations.filter((_,i)=>used.has(i)).length,
    unresolvedProfileCalls:layers.reduce((n,l)=>n+l.unresolved.length,0),
    unresolvedNames:new Set(layers.flatMap(l=>l.unresolved.map(a=>l.links[a].id))).size,
    unresolvedRenderCalls:layers.flatMap(l=>l.renders).filter(r=>!r.refs.length).length,
    unreachableStates:states.length-definitions.flatMap(d=>d.reachableStates??[]).length,
    missingControllerEntries:definitions.filter(d=>d.states&&!d.reachableStates.length).length,
    rigDefinitions:geometry.length,supplementalFiles:files.size}
  const index={schema:'kreelux-actions-trace-v1',pack:manifest.pack,manifestSha:base.manifestSha,
    counts,definitions,clients,geometry,effects}
  files.set('index.json',Buffer.from(JSON.stringify(index)+'\n'))
  files.set('counts.json',Buffer.from(JSON.stringify(counts,null,2)+'\n'))
  files.set('SHA256SUMS',Buffer.from([...files].map(([p,b])=>sha(b)+'  '+p+'\n').join('')))
  return {index,files}
}
function build(write){
  const pack=openPack(),base=indexPack(pack)
  const {index,files}=trace(pack,base)
  const all=new Map(base.rawFiles)
  for(const [path,bytes] of files)all.set(folder+'/'+path,bytes)
  const page=catalogPage(index,JSON.parse(base.rawFiles.get('manifest.json')))
  all.set(folder+'/Library.html',page)
  all.set(folder+'/Library.sha256',Buffer.from(sha(page)+'  Library.html\n'))
  const added=installFiles(all,write)
  console.log(JSON.stringify({verified:true,added,indexSha:sha(files.get('index.json')),...index.counts}))
}

function lookup(mode,term,profile='SP2',filter=''){
  assert(term&&profiles.includes(profile),'Specify a client, source or action and SP2, SP1 or SP0')
  const dir=join(dest,folder)
  const sum=/^([0-9a-f]{64})  index\.json$/m.exec(read(join(dir,'SHA256SUMS')).toString())
  assert(sum,'Missing trace checksum')
  const {clients,definitions,effects,manifestSha}=JSON.parse(read(join(dir,'index.json'),sum[1]))
  const {inputs}=JSON.parse(read(join(dest,'manifest.json'),manifestSha))
  const catalog=JSON.parse(read(join(dest,'../../actions-and-stuff/1.13-full/library.json'),inputs['library.json']))
  const modelProfiles=new Map(catalog.models.map(m=>[m.id,m.profile]))
  const modelProfile=id=>modelProfiles.get(id)
  let hits=0
  const emit=(...parts)=>{
    const line=parts.join(' | ')
    if(!line.toLowerCase().includes(filter.toLowerCase()))return
    console.log(line)
    hits++
  }
  const matches=(...parts)=>parts.join(' ').toLowerCase().includes(term.toLowerCase())
  if(mode==='find'){
    for(const c of clients)if(c.profiles[profile]){
      const names=c.models.filter(m=>!modelProfile(m)||modelProfile(m)===profile)
      if(matches(c.id,c.source,...names))emit(c.id,c.source,c.roots.length+' roots',names.join(','))
    }
    for(const e of [...effects.particles,...effects.flipbooks])if(e.profiles.includes(profile)&&matches(e.id,e.texture))
      emit(e.id??e.entry.atlas_tile,e.source,e.texture)
    for(const m of effects.animatedModels)if(m.profile===profile&&matches(m.model,m.source))emit(m.model,m.file,m.source)
    for(const d of definitions)if(d.profiles.includes(profile)&&matches(d.id,d.source,...d.queries))emit(d.kind,d.id,d.source)
  }else{
    for(const c of clients){
      const layer=c.profiles[profile]
      if(!layer||!(c.id===term||c.id==='minecraft:'+term||c.source===term||
        (c.models.includes(term)&&(!modelProfile(term)||modelProfile(term)===profile))))continue
      const show=(alias,origin,condition)=>{
        const link=layer.links[alias]
        const path=origin+' -> '+alias+(condition==null?'':' if '+condition)
        if(!link?.refs.length){emit(c.source,path,link?.id??alias,'unresolved in pack');return}
        for(const ref of link.refs){
          const d=definitions[ref]
          const clips=d.bindings?.filter(b=>modelProfile(b.model)===profile&&c.models.includes(b.model)&&b.clip===alias)
          emit(c.source,path,d.id,d.source,clips?.length?'GLB '+clips.map(x=>x.model).join(','):d.kind)
        }
      }
      for(const [alias,condition] of c.roots)show(alias,'scripts.animate',condition)
      for(const alias of layer.reachable){
        for(const ref of layer.links[alias].refs){
          const def=definitions[ref]
          if(def.states&&!Object.hasOwn(def.states,def.initial))emit(c.source,alias,def.id,'no defined entry state')
          for(const [name,state] of Object.entries(def.states??{})){
            if(!def.reachableStates.includes(name)){
              emit(c.source,alias,def.id,name,'no path from entry')
              continue
            }
            const label=alias+' / '+name+(def.initial===name?' [entry]':'')
            for(const [next,when] of entries(state.transitions))emit(c.source,label+' -> state '+next,when)
            for(const [next,when] of entries(state.animations))show(next,label,when)
          }
        }
      }
      for(const alias of Object.keys(c.aliases))if(!layer.reachable.includes(alias))show(alias,'declared only')
      for(const {id,condition,refs} of layer.renders)emit(c.source,'render',id,condition,refs.map(i=>definitions[i].source).join(',')||'unresolved in pack')
    }
  }
  if(!hits)throw Error('No match in '+profile)
}

try{
  const [mode='verify',...args]=process.argv.slice(2)
  if((mode==='verify'||mode==='build')&&!args.length)build(mode==='build')
  else if((mode==='find'||mode==='trace')&&args.length<=3)lookup(mode,...args)
  else throw Error('Use build, verify, find TERM [PROFILE] or trace CLIENT [PROFILE] [FILTER]')
}catch(e){
  console.error(e.message)
  process.exitCode=1
}

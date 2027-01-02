// Actions & Stuff 1.13. Only parse the verified pack as data. Never evaluate MoLang.
import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'
import {existsSync,lstatSync,mkdirSync,readFileSync,realpathSync,writeFileSync} from 'node:fs'
import {dirname,join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {inflateRawSync} from 'node:zlib'

const assets=resolve(dirname(fileURLToPath(import.meta.url)),'../assets')
const source=join(assets,'actions-and-stuff','1.13-full')
const dest=join(assets,'actions-motion','1.13')
const packSha='dc20b2e8a57680a1057278df45912b0a7c29cc8c0884be089a592f53a9987edd'
const inputs={
  'resources.json':'b059dbc3c6b2ff385d291b6690303b1adc25b71ca38e2eb1b85a83fe250f109f',
  'library.json':'09d3ebd11503fc70efd177d32fdf5157759d90db3300f0a11ef0923b0a44252b'
}
const profiles=['SP2','SP1','SP0']
const sha=bytes=>createHash('sha256').update(bytes).digest('hex')
function read(path,hash){
  assert(realpathSync(path)===path&&lstatSync(path).isFile(),'Expected a regular file: '+path)
  const bytes=readFileSync(path)
  if(hash)assert.equal(sha(bytes),hash,'Checksum mismatch: '+path)
  return bytes
}
function original({offset,length,method,size,sha256,path},archive){
  assert(method===0||method===8)
  const bytes=archive.subarray(offset,offset+length)
  const raw=method===0?bytes:inflateRawSync(bytes,{maxOutputLength:size})
  assert.equal(raw.length,size,path)
  assert.equal(sha(raw),sha256,path)
  return raw
}

// Use the converter's subpack override order. An ID alone does not identify a
// motion. The same ID may have different bone tracks in separate JSON files.
export function openPack(){
  const catalog=JSON.parse(read(join(source,'library.json'),inputs['library.json']))
  const resources=JSON.parse(read(join(source,'resources.json'),inputs['resources.json']))
  const pack=catalog.pack
  assert.equal(pack.sha256,packSha)
  assert.deepEqual(pack,resources.pack)
  const archive=read(join(source,'original',pack.file),packSha)
  const byPath=new Map(resources.files.map(f=>[f.path,f]))
  function active(path){
    if(path.startsWith('subpacks/'))return [path.split('/')[1]]
    return profiles.filter(p=>!byPath.has('subpacks/'+p+'/'+path))
  }
  return {catalog,resources,pack,active,raw:path=>original(byPath.get(path),archive)}
}

export function indexPack({catalog,resources,pack,active,raw}=openPack()){
  const rawFiles=new Map(), files=[], animations=[], controllers=[], clients=[]
  for(const entry of resources.files){
    const {path,size,sha256}=entry
    const match=/^(?:subpacks\/SP[012]\/)?(animations|animation_controllers|render_controllers)\/[a-z0-9_]+\.json$/i.exec(path)
    if(!match)continue
    const kind=match[1],data=raw(path)
    files.push({path,size,sha256})
    rawFiles.set(path,data)
    for(const [id,body] of Object.entries(JSON.parse(data)[kind])){
      const row={id,source:path,profiles:active(path)}
      if(kind==='animations'){
        animations.push({...row,duration:body.animation_length,targets:Object.keys(body.bones||{}),glb:[]})
      }else controllers.push({...row,kind})
    }
  }
  assert.deepEqual(animations.map(({id,source})=>[id,source]),resources.animations.map(a=>[a.id,a.source]))
  // Direct aliases here. actions_trace resolves nested states and conditions.
  for(const {id,source:path} of resources.bindings){
    const doc=JSON.parse(raw(path))
    const desc=(doc['minecraft:client_entity']??doc['minecraft:attachable']).description
    const aliases=desc.animations??{}
    const render=(desc.render_controllers??[]).flatMap(v=>typeof v==='string'?[v]:Object.keys(v))
    if(Object.keys(aliases).length||render.length)clients.push({id,source:path,profiles:active(path),aliases,render})
  }
  const models={},lookup=new Map(),converted=new Set()
  for(const row of animations)for(const p of row.profiles){
    const key=p+'/'+row.id
    assert(!lookup.has(key),'Ambiguous animation '+key)
    lookup.set(key,row)
  }
  let bindings=0
  for(const m of catalog.models){
    if(!m.clips.length)continue
    const bytes=read(join(source,m.file),m.sha256)
    assert.equal(bytes.readUInt32LE(8),bytes.length)
    const gltf=JSON.parse(bytes.subarray(20,20+bytes.readUInt32LE(12)))
    assert.deepEqual(gltf.animations.map(c=>c.name),m.clips.map(c=>c.name),m.id)
    models[m.id]={file:m.file,sha256:m.sha256,profile:m.profile,identifier:m.identifier}
    m.clips.forEach((clip,index)=>{
      const entry=lookup.get(m.profile+'/'+clip.source)
      assert(entry,'Missing source for '+m.id+'/'+clip.name)
      entry.glb.push({model:m.id,clip:clip.name,index})
      converted.add(entry.id)
      bindings++
    })
  }
  const ids=rows=>new Set(rows.map(row=>row.id)).size
  const ac=controllers.filter(c=>c.kind==='animation_controllers')
  const rc=controllers.filter(c=>c.kind==='render_controllers')
  const counts={files:files.length,animations:animations.length,animationIds:ids(animations),
    animationControllers:ac.length,animationControllerIds:ids(ac),
    renderControllers:rc.length,renderControllerIds:ids(rc),
    animatedModels:Object.keys(models).length,glbBindings:bindings,glbAnimationIds:converted.size,
    sourceOnlyAnimationIds:ids(animations)-converted.size}
  assert.deepEqual(counts,{files:280,animations:3654,animationIds:3501,
    animationControllers:1052,animationControllerIds:948,renderControllers:1352,renderControllerIds:1109,
    animatedModels:1891,glbBindings:15337,glbAnimationIds:1216,sourceOnlyAnimationIds:2285})
  const manifest={schema:'kreelux-actions-motion-v1',pack,inputs,counts,files,animations,controllers,
    modelRoot:'actions-and-stuff/1.13-full',models,clients}
  const bytes=Buffer.from(JSON.stringify(manifest)+'\n')
  rawFiles.set('manifest.json',bytes)
  const manifestSha=sha(bytes)
  rawFiles.set('SHA256SUMS',Buffer.from([...rawFiles].map(([k,v])=>sha(v)+'  '+k+'\n').join('')))
  return {rawFiles,counts,manifestSha}
}

export {dest,profiles,sha,read}
export function installFiles(rawFiles,build){
  // Preflight every path before writing. Rebuild only missing files and never
  // replace a changed file or follow a link outside the version directory.
  const missing=[]
  for(const [relative,data] of rawFiles){
    const path=join(dest,relative)
    for(let dir=dirname(path);dir!==assets;dir=dirname(dir)){
      if(existsSync(dir))assert(lstatSync(dir).isDirectory()&&realpathSync(dir)===dir,'Bad directory '+dir)
    }
    if(build&&!existsSync(path))missing.push([path,data])
    else read(path,sha(data))
  }
  for(const [path,data] of missing){
    mkdirSync(dirname(path),{recursive:true})
    assert.equal(realpathSync(dirname(path)),dirname(path))
    writeFileSync(path,data,{flag:'wx',mode:0o444})
    read(path,sha(data))
  }
  return missing.length
}
function install(build){
  const {rawFiles,counts,manifestSha}=indexPack()
  const added=installFiles(rawFiles,build)
  console.log(JSON.stringify({verified:true,added,manifestSha,...counts}))
}

const norm=s=>String(s).toLowerCase().replace(/[.:_\s/-]+/g,' ').trim()
function search(op,query='',profile){
  if(profile)assert(profiles.includes(profile),'Choose SP2, SP1 or SP0')
  const sums=read(join(dest,'SHA256SUMS')).toString()
  const digest=/^([0-9a-f]{64})  manifest\.json$/m.exec(sums)
  assert(digest,'Missing manifest checksum')
  const db=JSON.parse(read(join(dest,'manifest.json'),digest[1]))
  assert.equal(db.pack.sha256,packSha)
  const terms=norm(query).split(' ')
  const matches=(...values)=>{
    const text=norm(values.join(' '))
    return terms.every(term=>text.includes(term))
  }
  const include=row=>!profile||row.profiles.includes(profile)
  const entries=db.animations.filter(include),controllers=db.controllers.filter(include)
  if(op==='clips'){
    const m=db.models[query]
    assert(Object.hasOwn(db.models,query)&&(!profile||m.profile===profile),'Expected an animated model ID')
    const refs=entries.flatMap(a=>a.glb.filter(g=>g.model===query).map(g=>({...g,id:a.id,path:a.source})))
    for(const r of refs.sort((a,b)=>a.index-b.index))
      console.log([r.clip,r.id,r.path,m.profile,m.file].join(' | '))
    return
  }
  const names=new Map()
  const known=new Map()
  for(const row of [...entries,...controllers]){
    for(const p of row.profiles)known.set(p+'/'+row.id,row.kind??'animations')
  }
  // A complete client ID selects one rig. A fuzzy "villager" search may also
  // find zombie villagers, spawn eggs and other similarly named resources.
  const client=db.clients.find(o=>o.id===query||o.id==='minecraft:'+query)?.id
  let aliasesShown=0
  for(const owner of db.clients.filter(include)){
    if(client&&owner.id!==client)continue
    const match=op==='aliases'&&matches(owner.id,owner.source)
    for(const [alias,id] of Object.entries(owner.aliases).concat(owner.render.map(id=>['',id]))){
      for(const p of owner.profiles){
        if(profile&&p!==profile)continue
        const key=p+'/'+id
        if(match&&alias){
          console.log([owner.id,p,alias,id,known.get(key)??'external',owner.source].join(' | '))
          aliasesShown++
        }
        if(!names.has(key))names.set(key,new Set())
        names.get(key).add(owner.id+' '+alias)
      }
    }
  }
  if(op==='aliases'){
    if(!aliasesShown)throw Error('No matching client aliases')
    return
  }
  const pool=op==='controllers'?controllers:op==='list'?entries:[...entries,...controllers]
  let hits=0
  for(const row of pool){
    const active=row.profiles.filter(p=>!profile||p===profile)
    const aliases=[...new Set(active.flatMap(p=>[...(names.get(p+'/'+row.id)??[])]))]
    const refs=(row.glb??[]).filter(g=>!profile||db.models[g.model].profile===profile)
    if(op==='show'){
      if(row.id!==query)continue
      console.log(JSON.stringify({...row,aliases,...(row.glb?{glb:refs.map(g=>({...g,...db.models[g.model]}))}:{})}))
    }else{
      if(client?!aliases.length:!matches(row.id,row.source,active,...aliases,...refs.map(g=>g.model+' '+g.clip)))continue
      const example=refs[0]
      console.log([row.id,row.source,active.join(','),row.kind??(example?
        refs.length+' GLB bindings incl. '+example.model+'/'+example.clip:'source only')].join(' | '))
    }
    hits++
  }
  if(!hits)throw Error('No matching source entries')
}

if(process.argv[1]&&existsSync(process.argv[1])&&realpathSync(process.argv[1])===realpathSync(fileURLToPath(import.meta.url)))try{
  const [op='verify',query,profile,...extra]=process.argv.slice(2)
  if((op==='build'||op==='verify')&&query===undefined)install(op==='build')
  else if((['list','controllers'].includes(op)||(['clips','aliases','show'].includes(op)&&query))&&!extra.length)search(op,query,profile)
  else throw Error('Use build, verify, list [terms], controllers [terms], aliases ENTITY, clips MODEL or show ID. Optional final profile SP2, SP1 or SP0.')
}catch(error){
  console.error(error.message)
  process.exitCode=1
}

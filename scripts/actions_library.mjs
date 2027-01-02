// Installed at Kreelux/scripts. All outputs are independent files in an existing working folder.
import {readFileSync,realpathSync,writeFileSync,statSync,lstatSync,existsSync} from 'node:fs'
import {createHash} from 'node:crypto'
import {inflateRawSync} from 'node:zlib'
import {dirname,join,resolve,sep,basename} from 'node:path'
import {fileURLToPath} from 'node:url'
import {strict as assert} from 'node:assert'
const skill=dirname(dirname(fileURLToPath(import.meta.url)))
const home=join(skill,'assets','actions-and-stuff')
const root=join(home,'1.13-full')
const digest=buf=>createHash('sha256').update(buf).digest('hex')
const expected='dc20b2e8a57680a1057278df45912b0a7c29cc8c0884be089a592f53a9987edd'
function read(name,sha,folder=root){
  const path=resolve(folder,name)
  assert(path.startsWith(folder+sep)&&realpathSync(path)===path&&lstatSync(path).isFile(),'Invalid library path')
  const bytes=readFileSync(path)
  if(sha)assert.equal(digest(bytes),sha,'Checksum mismatch in '+name)
  return bytes
}
function raw(source,entry){
  const bytes=source.subarray(entry.offset,entry.offset+entry.length)
  const result=entry.method===0?bytes:inflateRawSync(bytes,{maxOutputLength:Math.max(1,entry.size)})
  assert.equal(result.length,entry.size)
  assert.equal(digest(result),entry.sha256,'Original resource failed verification')
  return result
}
function copy(target,leaf,data){
  const dir=realpathSync(target)
  if(dir===skill||dir.startsWith(skill+sep)||!statSync(dir).isDirectory()||basename(leaf)!==leaf)
    throw Error('Choose an episode directory outside the skill.')
  const path=join(dir,leaf),sha256=digest(data)
  if(existsSync(path)){
    if(!lstatSync(path).isFile()||digest(readFileSync(path))!==sha256)throw Error('Different file exists. Choose a new destination.')
  }else writeFileSync(path,data,{flag:'wx'})
  assert.equal(digest(readFileSync(path)),sha256)
  return {file:path,sha256}
}
function run([op='list',id,to,...other]){
  if(!existsSync(join(root,'library.json')))throw Error('Restore the separate 1.13-full recovery copy. Episode backups exclude this collection.')
  const lib=JSON.parse(read('library.json'))
  const resources=()=>JSON.parse(read('resources.json'))
  const original=()=>read('original/'+lib.pack.file,expected)
  const norm=s=>String(s).toLowerCase().replace(/[.:_\s/-]+/g,' ').trim()
  const terms=norm(id||'').split(' ')
  const match=(...fields)=>terms.every(t=>norm(fields.join(' ')).includes(t))
  if(['list','items','images','sources'].includes(op)){
    let text=''
    if(op==='sources'){
      const index=resources()
      for(const e of index.files)if(match(e.path,e.alias))text+=e.path+' | '+(e.alias||'')+'\n'
      for(const type of ['animations','geometry','effects'])for(const e of index[type])if(match(e.id))text+=e.source+' | '+e.id+'\n'
    }else if(op==='images'){
      for(const m of lib.images)if(match(m.id,m.name,m.source,m.category))text+=m.id+' | '+m.source+' | '+m.width+'×'+m.height+'\n'
    }else{
      for(const m of lib.models){
        if(op==='items'&&!(m.source?.includes('attachables/')||['Items','Tools','Equipment','Weapons','Food','Item icons'].includes(m.category)))continue
        const clips=m.clips.map(c=>c.name)
        if(match(m.id,m.name,m.category,m.identifier,...m.aliases||[],...clips))
          text+=m.id+' | '+m.category+' | '+m.name+' | '+m.method+' | '+(clips.join(', ')|| (m.flipbook?'animated texture':'rest pose'))+'\n'
      }
    }
    process.stdout.write(text)
    return
  }
  if(op==='verify'){
    const entries=read('SHA256SUMS').toString().trim().split('\n')
    const verified=new Set()
    for(const line of entries){
      const match=/^([a-f0-9]{64})  (.+)$/.exec(line)
      assert(match,'Invalid checksum record')
      read(match[2],match[1]);verified.add(match[2])
    }
    const ids=new Set()
    let clips=0
    for(const m of lib.models){
      assert(!ids.has(m.id)&&/^[a-z0-9_]+$/.test(m.id),m.id)
      ids.add(m.id)
      assert(verified.has(m.file)&&verified.has(m.texture))
      const glb=read(m.file,m.sha256),png=read(m.texture,m.textureSha256)
      assert(glb.includes(png)&&glb.readUInt32LE(8)===glb.length,m.id)
      const g=JSON.parse(glb.subarray(20,20+glb.readUInt32LE(12)))
      assert.deepEqual((g.animations||[]).map(a=>a.name),m.clips.map(a=>a.name))
      clips+=m.clips.length
    }
    for(const m of lib.images)assert(verified.has(m.file))
    const source=original(),index=resources()
    for(const f of index.files)raw(source,f)
    assert.equal(index.files.length,20574)
    console.log('Verified '+entries.length+' files, '+ids.size+' GLBs, '+clips+' clip bindings and '+index.files.length+' original resources.')
    return
  }
  if(!id||!to||other.length)throw Error('Use list, items, images or sources [query], verify, or copy / image / raw ID EXISTING_DIRECTORY.')
  if(op==='raw'){
    const entry=resources().files.find(e=>e.path===id)
    if(!entry)throw Error('Use sources to find the exact original path.')
    console.log(JSON.stringify(copy(to,basename(entry.path),raw(original(),entry))))
    return
  }
  if(op==='image'){
    const m=lib.images.find(m=>m.id===id)
    if(!m)throw Error('Use images to find a valid image ID.')
    console.log(JSON.stringify(copy(to,m.id+'.png',read(m.file))))
    return
  }
  if(op!=='copy')throw Error('Expected copy, image or raw.')
  const m=lib.models.find(m=>m.id===id)||lib.models.find(m=>m.aliases?.includes(id))
  if(!m)throw Error('Use list to find the exact model ID.')
  console.log(JSON.stringify({...copy(to,m.id+'.glb',read(m.file,m.sha256)),pack:lib.title,id:m.id,method:m.method,
    source:m.source,clips:m.clips.map(c=>c.name),flipbook:m.flipbook}))
}
try{run(process.argv.slice(2))}catch(error){console.error(error.message);process.exitCode=1}

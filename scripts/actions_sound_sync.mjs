// Three.js take clock -> minecraft_sfx_mix.py plan. Runs in Node or in a
// browser with data, never evaluates pack scripts. Supply one actual activation
// per clip, one entry per controller state and one event per game action.
function check(ok,message){if(!ok)throw Error(message)}
const positive=n=>Number.isFinite(n)&&n>0
const profiles=['SP2','SP1','SP0']
function clock(e,fps){
  check((e.frame!=null)!==(e.time!=null),'Supply one of frame or time')
  if(e.time!=null){
    check(Number.isFinite(e.time)&&e.time>=0,'Invalid time')
    return e.time
  }
  check(Number.isSafeInteger(e.frame)&&e.frame>0,'Frame numbers begin at one')
  return (e.frame-1)/fps
}

// Stable selection within each actor and sound group. Preserve all source
// alternatives. A repeated footfall rotates files before reusing a take.
function pick(list,key,turn){
  let n=0
  for(let i=0;i<key.length;i++)n=(Math.imul(n,31)+key.charCodeAt(i))>>>0
  return list[(n+turn)%list.length]
}
function choose(definition,requested,key,turn){
  const ids=[...new Set(definition.local.map(o=>o.file))]
  const id=requested??pick(ids,key,turn)
  const list=definition.local.filter(o=>o.file===id)
  check(list.length,'File does not belong to this trigger: '+id)
  return pick(list,key+id,Math.floor(turn/ids.length))
}
function indexRoutes(routes){
  const byClient=new Map()
  for(const [index,r] of routes.entries()){
    if(!byClient.has(r.client))byClient.set(r.client,[])
    byClient.get(r.client).push({...r,index})
  }
  return byClient
}
function match(rows,e,profile){
  if(e.kind==='event'){
    check(e.event,'Missing event name')
    const candidates=rows.filter(r=>r.kind==='event'&&r.event===e.event)
    const chosen=candidates.filter(r=>r.variant!=null&&r.variant===e.variant)
    if(chosen.length)return chosen
    // Interactive surface defaults can explicitly silence otherwise missing sounds.
    const defaults=candidates.filter(r=>r.interactive&&r.variant==='default')
    if(defaults.length)return defaults
    // Inherit the unconditional mapping when a variant has no override.
    return candidates.filter(r=>r.variant==null)
  }
  check(e.kind==='timeline'||e.kind==='state','Unknown trigger kind')
  check(e.alias&&(e.kind!=='state'||e.state),'Specify the active alias and state')
  const hits=rows.filter(r=>r.profile===profile&&r.kind===e.kind&&r.alias===e.alias&&
    (!e.clientFile||r.clientFile===e.clientFile)&&(e.kind==='timeline'||r.state===e.state)&&
    (!e.effect||r.effect===e.effect))
  check(new Set(hits.map(r=>r.clientFile)).size<=1,'Ambiguous client. Specify clientFile for '+e.client)
  return hits
}

function occurrences(e,r,start,end){
  if(r.kind!=='timeline')return [start]
  const speed=e.speed??1, plays=e.plays??1, from=e.from??0
  check(positive(speed)&&Number.isFinite(from)&&from>=0,'Invalid speed or source in-point')
  check(e.duration==null||positive(e.duration),'Expected a positive activation duration')
  check(Number.isSafeInteger(plays)&&plays>0&&plays<=100000,'Invalid play count')
  const period=r.length??e.clipLength
  if(plays>1)check(r.loop&&positive(period)&&from<period,'Repeats require a looping clip and a measured length')
  const times=[]
  for(let i=0;i<plays;i++){
    const offset=r.at+(i?i*period:0)-from
    if(offset<0)continue
    const time=start+offset/speed
    if(time>=end||offset/speed>=e.duration)break
    times.push(time)
  }
  return times
}

export function schedule(db,plan,wiki=new Set()){
  const {fps,frames,events}=plan
  check(db.rate===48000&&positive(fps)&&Number.isSafeInteger(frames)&&frames>0&&Array.isArray(events),'Invalid take clock')
  const end=frames/fps
  const files=new Map(db.sounds.map(s=>[s.id,s]))
  const routes=indexRoutes(db.routes)
  const cues=[],unresolved=[],skipped=[],jobs=[],turns=new Map()
  for(const e of events){
    const start=clock(e,fps),profile=e.profile??plan.profile??'SP2'
    check(profiles.includes(profile)&&e.client&&start<end,'Invalid client, profile or trigger outside the take')
    check([undefined,'start','onset'].includes(e.align),'Expected onset or start')
    const hits=match(routes.get(e.client)??[],e,profile)
    const origin={client:e.client,actor:e.actor,profile,kind:e.kind,alias:e.alias,state:e.state,event:e.event,variant:e.variant}
    if(e.muted){skipped.push({...origin,time:start,reason:'explicit silence'});continue}
    if(!hits.length){
      jobs.push({e,time:start,origin})
      continue
    }
    for(const r of hits){
      const times=occurrences(e,r,start,end)
      for(const time of times)jobs.push({e,r,time,origin:{...origin,route:r.index,definition:r.id,source:r.source,
        animation:r.animation,clientFile:r.clientFile,effect:r.effect,offset:r.at,sourceVariant:r.variant}})
    }
  }
  for(const {e,r,time,origin} of jobs.sort((a,b)=>a.time-b.time)){
    if(Math.round(time*db.rate)>=Math.round(end*db.rate))continue
    const def=db.definitions[r?.id]
    const gain=e.gain_db,pan=e.pan??0
    check(Number.isFinite(gain)&&gain>=-120&&gain<=24&&Number.isFinite(pan)&&Math.abs(pan)<=1,'Invalid gain_db or pan')
    if(r?.muted||def?.muted){
      skipped.push({...origin,time,reason:'pack silence'})
      continue
    }
    if(!def?.local.length){
      // No guessing by a similar filename. A per-effect Wiki ID can be supplied
      // for missing game audio. Do not mask an invalid controller or clip name.
      const fallback=typeof e.wiki==='string'?e.wiki:e.wiki?.[r?.effect]
      if(fallback&&wiki.has(fallback)&&(r||e.kind==='event')){
        cues.push({id:fallback,time,gain_db:gain,pan,origin:{...origin,library:'wiki'}})
      }else unresolved.push({...origin,time,reason:!r?'no matching trigger':'source audio absent',wiki:fallback})
      continue
    }
    const key=JSON.stringify([plan.seed??'',e.actor??e.client,r.id])
    const turn=turns.get(key)??0
    turns.set(key,turn+1)
    const {slot,file:id}=choose(def,e.file,key,turn)
    const file=files.get(id),option=def.sounds[slot]
    check(file&&!file.silent&&file.source===option.name+'.ogg','Invalid source clip '+id)
    const level=(option.volume??1)*Math.min(1,r.volume??1)
    // Use the middle of an event range for reproducible offline edits. Keep
    // the actual range in the index and avoid game distance boosts in a stem.
    const multiplier=Array.isArray(r.pitch)?(r.pitch[0]+r.pitch[1])/2:(r.pitch??1)
    const pitch=(option.pitch??1)*multiplier
    check(positive(level)&&pitch>=.1&&pitch<=4,'Invalid pack volume or pitch')
    cues.push({id,time,gain_db:Math.max(-120,gain+20*Math.log10(level)),pan,pitch,
      trim_samples:e.align==='start'?0:file.onset,
      origin:{...origin,library:'actions-and-stuff',slot,pack:db.pack.sha256,sourceLevel:r.volume}})
  }
  return {fps,frames,cues,unresolved,skipped}
}

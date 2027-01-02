// Build an entirely local searchable index. Original expressions are text only.
export function catalogPage(index,manifest) {
  const {definitions,clients,effects,counts}=index
  const owners=definitions.map(()=>new Map())
  for(const c of clients)for(const [profile,layer] of Object.entries(c.profiles)){
    const reachable=new Set(layer.reachable)
    for(const [alias,{refs}] of Object.entries(layer.links))for(const i of refs){
      const key=c.id+' · '+alias+' · '+(reachable.has(alias)?'linked':'declared only')
      owners[i].set(key,[...owners[i].get(key)??[],profile])
    }
    for(const r of layer.renders)for(const i of r.refs){
      const key=c.id+' · render'
      owners[i].set(key,[...new Set([...(owners[i].get(key)??[]),profile])])
    }
  }
  const rows=[]
  function add(kind,id,source,profiles,info){
    rows.push({kind,id,source,profiles,info})
  }
  definitions.forEach((d,i)=>{
    const kind=({animations:'Animation',animation_controllers:'State controller',render_controllers:'Render controller'})[d.kind]
    const info={uses:[...owners[i]].map(([name,p])=>p.join('/')+' · '+name)}
    if(d.bindings){
      info.clips=d.bindings.map(b=>manifest.models[b.model].profile+' · '+b.model+' / '+b.clip)
      info.bones=d.bones
      info.timing=d.timing
    }
    if(d.queries.length)info.queries=d.queries
    if(d.states){
      info.entry=Object.hasOwn(d.states,d.initial)?d.initial:'Entry absent in pack'
      info.disconnected=Object.keys(d.states).filter(name=>!d.reachableStates.includes(name))
      info.states=d.states
    }
    if(d.render)info.render=d.render
    add(kind,d.id,'../'+d.source,d.profiles,info)
  })
  for(const c of clients){
    const info={models:c.models,entry:c.roots,aliases:c.aliases}
    for(const [p,l] of Object.entries(c.profiles))info[p]={unresolved:l.unresolved,render:l.renders.map(r=>r.id)}
    add(c.kind==='entity'?'Entity':'Attachable',c.id,'source/'+c.source,Object.keys(c.profiles),info)
  }
  for(const p of effects.particles)add('Particle',p.id,'source/'+p.source,p.profiles,p)
  for(const f of effects.flipbooks)add('Atlas flipbook',f.entry.atlas_tile,'source/'+f.source,f.profiles,f)
  for(const m of effects.animatedModels)add('Animated material',m.model,'',[m.profile],m)
  const page=`<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Actions &amp; Stuff 1.13 · Kreelux motion library</title>
<style>
*{box-sizing:border-box}body{margin:auto;max-width:1200px;background:#f6f5ef;color:#1a2926;padding:24px 4vw 80px;font:16px/1.5 system-ui,sans-serif}header{font-size:13px;letter-spacing:.12em;font-weight:700;color:#235e4e}h1{font-size:clamp(26px,4vw,43px);letter-spacing:-.04em;margin:14px 0 6px}p{margin:6px 0 16px}nav{display:flex;flex-wrap:wrap;gap:10px;margin:16px 0}input,select,button{padding:11px 13px;font:inherit;border:1px solid #acbcb6;background:white;border-radius:6px;color:inherit}input{flex:auto;min-width:185px}a{color:#116049}details{background:white;border-bottom:1px solid #e1e4dc}summary{padding:13px;overflow-wrap:anywhere;cursor:pointer}summary span{color:#396755;font-size:13px;display:inline-block;min-width:155px}summary small{float:right;color:#58685e}details[open]{padding-bottom:8px}pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:52vh;overflow:auto;background:#f1f4ef;padding:12px;font:14px/1.45 ui-monospace,monospace}details a,pre{margin:0 13px 10px}button{cursor:pointer;margin:12px 0}#total{color:#3d594f}footer{font-size:14px;margin-top:16px}@media(max-width:700px){summary span,summary small{display:block;float:none}body{padding:18px}}
</style>
<header>KREELUX &nbsp; / &nbsp; ACTIONS &amp; STUFF 1.13</header>
<h1>Animation library</h1>
<p>${counts.animations.toLocaleString('en-US')} animation definitions · ${counts.animationControllerIds} distinct state controllers · ${counts.glbAnimationIds.toLocaleString('en-US')} animation IDs with GLB clips</p>
<nav><input type=search id="term" aria-label="Search" placeholder="Search villager_v2, is_avoiding_mobs, bow, rain…"><select id="type" aria-label="Category"><option value="">All categories</option></select><select id="profile" aria-label="Profile"><option value="">All profiles</option><option>SP2</option><option>SP1</option><option>SP0</option></select></nav>
<p id="total" role=status></p><main></main><button id="more">Show more</button>
<footer>Open a record to see its original identifiers, bindings and conditions. Linked records have a structural path from a client script. Playback still depends on the game state and rig. Source-only records can have an empty clip list. Profile filters select records and retain their cross-profile details.<p><a href="../../../actions-and-stuff/1.13-full/Viewer.html">Browse 3D models</a> &nbsp; <a href="counts.json">Counts</a> &nbsp; <a href="index.json">Trace data</a></p></footer>
<script type="application/json" id="data">${JSON.stringify(rows).replaceAll('<','\\u003c')}</script>
<script>
'use strict'
const $=id=>document.getElementById(id), rows=JSON.parse($('data').textContent),list=document.querySelector('main')
for(const kind of new Set(rows.map(r=>r.kind)))$('type').add(new Option(kind,kind))
for(const r of rows)r.words=JSON.stringify(r).toLowerCase()
let filtered=[],offset=0
function append(){
 for(const r of filtered.slice(offset,offset+60)){
  const item=document.createElement('details'),title=document.createElement('summary')
  const kind=document.createElement('span'),profiles=document.createElement('small')
  kind.textContent=r.kind
  profiles.textContent=r.profiles.join(' · ')||'Overridden'
  title.append(kind,profiles,document.createTextNode(r.id))
  item.append(title)
  item.ontoggle=()=>{
   if(!item.open||item.childElementCount>1)return
   if(r.source){const a=document.createElement('a');a.href=r.source;a.textContent=r.source;item.append(a)}
   const pre=document.createElement('pre');pre.textContent=JSON.stringify(r.info,null,2);item.append(pre)
  }
  list.append(item);offset++
 }
 $('total').textContent=offset.toLocaleString()+' shown of '+filtered.length.toLocaleString()+' matching records'
 $('more').hidden=offset>=filtered.length
}
function filter(){
 const terms=$('term').value.toLowerCase().trim().split(/\\s+/)
 filtered=rows.filter(r=>(!$('type').value||$('type').value===r.kind)&&(!$('profile').value||r.profiles.includes($('profile').value))&&terms.every(t=>r.words.includes(t)))
 list.replaceChildren();offset=0;append()
}
$('term').oninput=$('profile').onchange=$('type').onchange=filter
$('more').onclick=append
filter()
</script></html>`
  return Buffer.from(page)
}

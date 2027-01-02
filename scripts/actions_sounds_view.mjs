// Manual previews stay local. Only validated relative file paths become audio URLs.
import assert from 'node:assert/strict'

export function soundPage(index){
  const {routes}=index
  const sounds=index.sounds.map(s=>{
    assert(/^files\/[a-z0-9_]+\.ogg$/.test(s.file),'Invalid local sound path')
    for(const n of s.routes)assert(Number.isInteger(n)&&routes[n],'Invalid sound route')
    const categories=s.categories??s.definitions.map(id=>index.definitions?.[id]?.category)
    return {...s,categories:[...new Set(categories.filter(Boolean))]}
  })
  const data=JSON.stringify({sounds,routes}).replaceAll('<','\\u003c')
  return Buffer.from(`<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Actions &amp; Stuff 1.13 · Kreelux sound library</title>
<style>
*{box-sizing:border-box}
body{max-width:1180px;margin:auto;padding:32px 4vw 60px;background:#f6f5ef;color:#192c25;font:16px/1.5 system-ui,sans-serif}
header,.badge{font-size:12px;letter-spacing:.12em;font-weight:700;color:#225d4e;text-transform:uppercase}
header{display:flex;gap:1em;flex-wrap:wrap;justify-content:space-between}
a{color:#21634e}h1{letter-spacing:-.04em;font-size:clamp(32px,4.2vw,48px);margin:14px 0 0}
p{margin:6px 0 14px}#stats{font-variant-numeric:tabular-nums;color:#265746}
nav{display:flex;gap:10px;flex-wrap:wrap;margin:18px 0 10px}
input,select,button{border:1px solid #abbdb5;border-radius:7px;background:#fff;padding:10px 12px;font:inherit;color:inherit}
input{flex:2 1 300px;min-width:0}button,summary,select{cursor:pointer}
button{margin-top:15px}button:hover,summary:hover{background:#ebf3ed}
#total,small,footer{font-size:14px;color:#476457}
article{background:#fff;border:1px solid #dde4dc;border-radius:9px;margin-bottom:10px;padding:14px 18px;overflow-wrap:anywhere}
.row{display:grid;grid-template-columns:minmax(150px,.9fr) minmax(220px,1.4fr) minmax(260px,1fr);align-items:center;gap:16px}
strong,small{display:block}.badge{font-size:11px;letter-spacing:.08em}
audio{width:100%;height:38px;min-width:0}
summary{font-size:14px;color:#21634e;margin:7px 0 0}
pre{max-height:24em;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.5 ui-monospace,monospace;background:#f4f6f1;padding:14px}
footer{margin-top:20px}
@media(max-width:760px){body{padding:20px 14px}.row{grid-template-columns:1fr;gap:8px}select{flex:auto}}
</style></head>
<body><header><span>Kreelux &nbsp;/&nbsp; Actions &amp; Stuff 1.13</span><a href="../trace-v1/Library.html">Animation library</a></header>
<h1>Sound library</h1>
<p id="stats"></p>
<p>Play any original Ogg. Timeline offsets are relative to the clip. Controller states and game events need a trigger in the scene. The onset estimate measures the lead-in before the sound reaches 1% of its peak.</p>
<nav aria-label="Library filters">
<input type="search" id="term" aria-label="Search sounds" placeholder="Search villager_v2, step, kn.ogg…">
<select id="category" aria-label="Category"><option value="">All categories</option></select>
<select id="type" aria-label="Trigger"><option value="">All triggers</option><option value="timeline">Timeline</option><option value="state">Controller state</option><option value="event">Game event</option><option value="definition">Definition only</option><option value="unbound">Unbound</option></select>
<select id="profile" aria-label="Profile"><option value="">All profiles</option><option>SP2</option><option>SP1</option><option>SP0</option></select>
</nav><p id="total" role="status"></p>
<main></main><button id="more">Show more</button>
<footer>Only matching routes appear under each file. Routes without a profile remain visible across profiles. <a href="index.json">Full source index</a> · <a href="bank.json">Audio measurements</a></footer>
<script type="application/json" id="data">${data}</script>
<script>
'use strict'
const $=id=>document.getElementById(id), list=document.querySelector('main')
const {sounds,routes}=JSON.parse($('data').textContent)
const title={motion:'Animation',timeline:'Timeline',state:'Controller state',event:'Game event',definition:'Definition only',unbound:'Unbound'}
const count=status=>sounds.filter(s=>s.status===status).length
$('stats').textContent=[sounds.length+' originals',count('motion')+' linked to motion',count('event')+' event only',count('definition')+' definition only',count('unbound')+' unbound'].join('   ·   ')
for(const c of [...new Set(sounds.flatMap(s=>s.categories))].sort())$('category').add(new Option(c,c))
const words=routes.map(r=>JSON.stringify(r).toLowerCase())
for(const s of sounds)s.words=[s.id,s.source,s.file,title[s.status],...s.categories,...s.definitions].join(' ').toLowerCase()
const make=(tag,text)=>{const el=document.createElement(tag);el.textContent=text;return el}
let filtered=[],offset=0,playing
function row(s,hits){
  const article=document.createElement('article'),head=document.createElement('div')
  head.className='row'
  const name=document.createElement('div'),info=document.createElement('div')
  name.append(make('strong',s.file.slice(6)),make('small',(s.samples/48000).toFixed(3)+' s · onset '+(s.onset/48).toFixed(1)+' ms'))
  const names=[...new Set(hits.map(r=>r.client).filter(Boolean))]
  const label=make('span',[...new Set(hits.map(r=>title[r.kind]))].join(' · ')||title[s.status])
  label.className='badge'
  info.append(label,make('div',names.slice(0,2).join(', ')+(names.length>2?' +'+(names.length-2):'')),make('small',s.categories.join(' · ')))
  const player=document.createElement('audio')
  player.controls=true;player.preload='none';player.src=s.file
  player.setAttribute('aria-label','Play '+s.file.slice(6))
  player.onplay=()=>{if(playing&&playing!==player)playing.pause();playing=player}
  head.append(name,info,player)
  const detail=document.createElement('details')
  detail.append(make('summary',s.id+' · Source and triggers ('+hits.length+')'))
  detail.ontoggle=()=>{
    if(!detail.open||detail.childElementCount>1)return
    const record={source:s.source,sha256:s.sha256,definitions:s.definitions,routes:hits}
    detail.append(make('pre',JSON.stringify(record,null,2)))
  }
  article.append(head,detail)
  return article
}
function append(){
  for(const [s,hits] of filtered.slice(offset,offset+32)){
    list.append(row(s,hits))
    offset++
  }
  $('total').textContent=offset+' shown of '+filtered.length+' matching files'
  $('more').hidden=offset>=filtered.length
}
function filter(){
  if(playing)playing.pause()
  const profile=$('profile').value,kind=$('type').value,category=$('category').value
  const terms=$('term').value.toLowerCase().trim().split(/\\s+/)
  filtered=[]
  for(const s of sounds){
    if(category&&!s.categories.includes(category))continue
    const rest=terms.filter(t=>!s.words.includes(t))
    const hits=[]
    for(const n of s.routes){
      const r=routes[n]
      if(profile&&r.profile&&r.profile!==profile)continue
      if(kind&&r.kind!==kind)continue
      if(rest.every(t=>words[n].includes(t)))hits.push(r)
    }
    if(hits.length||(!s.routes.length&&(!kind||kind===s.status)&&!rest.length))filtered.push([s,hits])
  }
  offset=0;list.replaceChildren();append()
}
$('term').oninput=$('type').onchange=$('profile').onchange=$('category').onchange=filter
$('more').onclick=append
filter()
</script></body></html>`)
}

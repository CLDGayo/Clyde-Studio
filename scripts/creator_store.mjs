// Read-only fallback for Codex sessions that do not expose Studio MCP tools directly.
// node scripts/creator_store.mjs --type Model "snow plow truck" "R6 rig"
import { execFileSync, spawn } from 'node:child_process'
import { createInterface } from 'node:readline'
import { setTimeout as delay } from 'node:timers/promises'
import { pathToFileURL } from 'node:url'
import { parseArgs } from 'node:util'

const types = ['Model','Mesh','MeshPart','Package','Image','Decal','Audio','Video']
const text = s => typeof s === 'string' ? s.replace(/[\u0000-\u001f\u007f]/g,' ').trim().slice(0,160) : ''

function candidates(reply, type) {
  // Studio may report image search hits as Decals and packages as their underlying Model.
  const acceptable = {Image:['Image','Decal'],Decal:['Decal','Image'],Package:['Package','Model']}[type] ?? [type]
  if (reply?.status !== 'success' || reply.scope !== 'creator_store' || !Array.isArray(reply.results))
    throw Error('Invalid store response')
  const found = new Map()
  for (const row of reply.results) {
    const id = String(row?.assetId)
    if (!/^[1-9]\d*$/.test(id) || (typeof row.assetId !== 'string' && !Number.isSafeInteger(row.assetId))) continue
    if (!acceptable.includes(row.assetType) || row.source !== 'creator_store' || row.isFree !== true || !text(row.name)) continue
    found.set(id, {id, name:text(row.name), creator:text(row.creatorName), type:text(row.assetType),
      url:'https://create.roblox.com/store/asset/'+id})
  }
  if ((reply.results.length || reply.resultCount > 0) && !found.size) throw Error('No verifiable listings')
  return [...found.values()].slice(0,5)
}

export async function searchStore(call, queries, {studio, type='Model', pause=delay}={}) {
  if (!types.includes(type)) throw Error('Unsupported asset type')
  const batch = new Map()
  for (const input of queries) {
    const query = input.trim().replace(/\s+/g,' ')
    if (!query || query.length > 120) throw Error('Use a short asset query')
    if (!batch.has(query.toLowerCase())) batch.set(query.toLowerCase(),query)
  }
  if (!batch.size) throw Error('Provide an asset query')
  // Studio registers with the local proxy asynchronously after initialization.
  let studios
  for (let i=0;i<8;i++) {
    if (i) await pause(750)
    studios = (await call('list_roblox_studios',{})).studios
    if (!Array.isArray(studios)) throw Error('Invalid Studio list')
    if (studios.length) break
  }
  if (!studio && studios.length>1)
    throw Error('Multiple Studio sessions. Specify --studio with a matching ID: '+JSON.stringify(studios.map(s=>[text(s.id),text(s.name)])))
  const target = studio ? studios.find(s=>s.id===studio) : studios[0]
  if (!target?.id) throw Error('No matching Studio session. Check MCP Ready in an open place.')
  const rows = []
  for (const query of batch.values()) {
    try {
      const reply = await call('search_asset',{studio_id:target.id, query, scope:'creator_store',
        assetType:type, priceFilter:'free', maxResults:5})
      const items = candidates(reply,type)
      rows.push({query,type,status:items.length?'candidates':'no_matches',candidates:items})
    } catch {
      rows.push({query,type,status:'unavailable'})
    }
  }
  return rows
}

// Use only the configured, built-in Mac server. No packages, shell or arbitrary commands.
function connect() {
  const config = JSON.parse(execFileSync('codex',['mcp','get','roblox-studio','--json'],
    {timeout:8000,stdio:['ignore','pipe','ignore'],encoding:'utf8'}))
  const t = config.transport
  if (!config.enabled || t?.type!=='stdio' || t.command!=='/Applications/RobloxStudio.app/Contents/MacOS/StudioMCP' ||
      t.args?.length || config.enabled_tools!=null || config.disabled_tools?.length)
    throw Error('Use the approved host tools for this Studio configuration')
  const child = spawn(t.command,[],{stdio:['pipe','pipe','ignore']})
  let next=0, pending, closed=false
  function fail() {
    closed=true
    pending?.reject(Error('Studio MCP disconnected'))
  }
  child.on('error',fail)
  child.on('exit',fail)
  child.stdin.on('error',fail)
  const write = payload => child.stdin.write(JSON.stringify({jsonrpc:'2.0',...payload})+'\n')
  createInterface({input:child.stdout}).on('line',line=>{
    let msg
    try { msg=JSON.parse(line) } catch { return }
    if (msg?.method==='ping') return write({id:msg.id,result:{}})
    if (!pending || msg?.method || msg?.id!==pending.id) return
    if (msg.error) pending.reject(Error('MCP request failed'))
    else pending.resolve(msg.result)
  })
  async function request(method,params) {
    if (closed) throw Error('Studio MCP disconnected')
    const id=++next
    let timer
    try {
      return await new Promise((resolve,reject)=>{
        pending={id,resolve,reject}
        timer=setTimeout(()=>{fail();child.kill()},15000)
        write({id,method,params})
      })
    } finally {clearTimeout(timer);pending=undefined}
  }
  return {
    async init() {
      await request('initialize',{protocolVersion:'2025-06-18',capabilities:{},clientInfo:{name:'Kreelux asset lookup',version:'1.2'}})
      write({method:'notifications/initialized',params:{}})
    },
    async call(name,args) {
      if (!['list_roblox_studios','search_asset'].includes(name)) throw Error('Read-only search')
      const r=await request('tools/call',{name,arguments:args})
      if (!r || r.isError) throw Error('Studio tool unavailable')
      return r.structuredContent ?? JSON.parse(r.content.find(c=>c.type==='text').text)
    },
    close() {
      child.stdin.end()
      const timer=setTimeout(()=>{ if (!closed) child.kill() },1500)
      timer.unref()
    }
  }
}

if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  try {
    const {values,positionals}=parseArgs({allowPositionals:true,options:{type:{type:'string'},studio:{type:'string'}}})
    const server=connect()
    try {
      await server.init()
      const rows=await searchStore(server.call,positionals,values)
      console.log(JSON.stringify(rows,null,2))
      if (rows.some(row=>row.status==='unavailable')) process.exitCode=2
    } finally {server.close()}
  } catch (err) {
    const reason=err.message.startsWith('Command failed')?'Check the Codex roblox-studio configuration':err.message
    console.error(JSON.stringify({status:'unavailable',reason}))
    process.exitCode=2
  }
}

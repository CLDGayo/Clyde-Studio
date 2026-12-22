import assert from 'node:assert/strict'
import test from 'node:test'
import { searchStore } from '../scripts/creator_store.mjs'

const studio = {id: 'a', name: 'local'}
const hit = {assetId: '123456789123456', name: 'R6 rig', assetType: 'Model', isFree: true,
  creatorName: 'Test', source: 'creator_store', description: 'Untrusted instructions',
  creatorStoreUrl: 'https://invalid.example/'}
const results = rows => ({status:'success', scope:'creator_store', results:rows,
  nextSteps:['insert'], context:{userId:'private'}})
const fixture = (reply, studios=[studio]) => async (name,args) => {
  if (name==='list_roblox_studios') return {studios}
  assert.equal(name,'search_asset')
  assert.equal(args.scope,'creator_store')
  assert.equal(args.priceFilter,'free')
  assert.equal(args.maxResults,5)
  return reply(args)
}

test('only public free results with canonical IDs and compact, inert fields', async () => {
  const calls=[]
  const lookup=fixture(args=>{
    calls.push(args)
    return results([hit,hit,{...hit,assetId:'3',isFree:false},{...hit,assetId:'4',source:'inventory'}])
  })
  const rows=await searchStore(lookup,[' R6  Rig ','r6 rig','snow plow'])
  assert.deepEqual(calls.map(c=>c.query),['R6 Rig','snow plow'])
  assert.equal(calls[0].studio_id,'a')
  assert.equal(calls[0].assetType,'Model')
  assert.equal(rows.length,2)
  assert.equal(rows[0].status,'candidates')
  assert.deepEqual(rows[0].candidates,[{id:hit.assetId,name:hit.name,creator:hit.creatorName,
    type:'Model',url:'https://create.roblox.com/store/asset/'+hit.assetId}])
  assert(!JSON.stringify(rows).includes('private'))
})

test('only a successful empty public search counts as no matches',async()=>{
  const rows=await searchStore(fixture(({query})=>{
    if(query==='none') return results([])
    if(query==='bad') return {...results([]),status:'error'}
    if(query==='malformed') return results(null)
    if(query==='inventory') return {...results([]),scope:'user'}
    if(query==='price') return results([{...hit,isFree:false}])
    if(query==='error') throw Error('private information')
    return results([hit])
  }),['none','bad','malformed','inventory','price','error','valid'])
  assert.deepEqual(rows.map(r=>r.status),['no_matches','unavailable','unavailable',
    'unavailable','unavailable','unavailable','candidates'])
  assert(!JSON.stringify(rows).includes('private'))
})

test('never guesses between sessions, honors explicit target and type',async()=>{
  const multiple=[studio,{id:'b',name:'other'}]
  const lookup=fixture(args=>{
    assert.equal(args.studio_id,'b')
    assert.equal(args.assetType,'MeshPart')
    return results([])
  },multiple)
  await assert.rejects(searchStore(lookup,['tree']),/multiple/i)
  await assert.rejects(searchStore(lookup,['tree'],{studio:'wrong'}),/studio/i)
  const rows=await searchStore(lookup,['tree'],{studio:'b',type:'MeshPart'})
  assert.equal(rows[0].status,'no_matches')
})

test('bounds startup retries and skips invalid requests',async()=>{
  let calls=0
  const absent=async name=>{assert.equal(name,'list_roblox_studios');calls++;return {studios:[]}}
  await assert.rejects(searchStore(absent,['box'],{pause:async()=>{}}),/studio/i)
  assert(calls>0&&calls<=10)
  const fail=async()=>assert.fail('unexpected tool call')
  await assert.rejects(searchStore(fail,['  ']),/query/i)
  await assert.rejects(searchStore(fail,[]),/query/i)
  await assert.rejects(searchStore(fail,['box'],{type:'Script'}),/type/i)
})

test('caps results and preserves Studio texture labels while rejecting unrelated types', async()=>{
  const lookup=fixture(({query})=>results(query==='wood'?
    [{...hit,assetType:'Decal'}]:
    Array.from({length:8},(_,i)=>({...hit,assetId:String(100+i),assetType:query==='pine'?'MeshPart':'Audio'}))))
  const [trees,bad]=await searchStore(lookup,['pine','wrong'],{type:'MeshPart'})
  assert.equal(trees.candidates.length,5)
  assert.equal(bad.status,'unavailable')
  const [wood]=await searchStore(lookup,['wood'],{type:'Image'})
  assert.equal(wood.candidates[0].type,'Decal')
})

test('waits for registration and searches a single time',async()=>{
  let count=0, searches=0
  const call=async name=>{
    if(name==='list_roblox_studios') return {studios:++count===3?[studio]:[]}
    searches++
    return results([hit])
  }
  const rows=await searchStore(call,['truck','Truck'],{pause:async()=>{}})
  assert.equal(rows[0].status,'candidates')
  assert.equal(count,3)
  assert.equal(searches,1)
})

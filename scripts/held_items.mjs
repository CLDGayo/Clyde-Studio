// Held items sit in the hand the way Minecraft holds them. The item never turns in the fist. Only the arm moves.
// Every pose is the third-person pose of Actions & Stuff 1.13 (attachables/*.json): degrees and sixteenths of a block,
// written for a hand bone with -Y down the arm and -Z to the front. Checked against the wiki's pictures of both editions.
//
//   import {holdLikeGame,heldError,ARM} from './held_items.mjs'
//   holdLikeGame(T, rig.getObjectByName('rightitem'), sword, 'sword')                 a library mob
//   holdLikeGame(T, a.sockets.palmR, sword, 'sword', {front:1, size:.58})             an R6 actor, whose front is +Z
//   heldError(T, hand, sword, 'sword')                                                degrees away from the game, 0 is right
//
// Self-check: node held_items.mjs <folder that has node_modules/three>
const tool={turn:[90,0,-90],at:[0,-2,4]}                                       // straight ahead from the fist, its edge up and down
export const HELD={sword:tool,pickaxe:tool,axe:tool,hoe:tool,
  shovel:{turn:[90,0,0],at:[0,-2,5]}, stick:{turn:[90,0,0],at:[.5,-1.5,-1]}, bone:{turn:[90,0,0],at:[.5,-1,3.75]}, blaze_rod:{turn:[90,0,180],at:[.5,-1.6,-3]},
  rod:{turn:[-20,0,0],at:[.5,-1,-1.25]},                                       // fishing rod and fungus on a stick: ahead and 20 degrees up
  bow:{turn:[0,0,0],at:[1.5,1,-1]}, crossbow:{turn:[90,0,0],at:[0,0,0]},       // a crossbow points along the arm; place its grip with "at"
  flint_and_steel:{turn:[90,0,0],at:[0,-1.5,-.15]},                            // flat, its top ahead. The pack draws it at size .6
  block:{turn:[20.75,-43.08,-14.51],at:[0,0,-6.7]}}                            // upright, a corner ahead, tipped 15 degrees: Java's block model, 75/45/0. Use size .375
// How far the right arm is lifted to the front, in degrees. Calm: the hand hangs a little forward. Attack: a piglin or vindicator charges with the weapon up.
export const ARM={calm:18,attack:103,crossbow:84}
const D=Math.PI/180
export const kindOf=id=>{const n=String(id).replace(/^.*[/:]/,'');if(/fishing_rod|on_a_stick/.test(n))return 'rod';const k=Object.keys(HELD).sort((a,b)=>b.length-a.length).find(k=>n.includes(k));if(!k)throw Error('No game pose for '+id);return k}
const pose=(T,kind,front,left)=>{
  const h=HELD[kind]??HELD[kindOf(kind)],[x,y,z]=h.turn,m=left?-1:1
  const q=new T.Quaternion().setFromEuler(new T.Euler(-x*D,-y*D*m,z*D*m,'ZYX')),p=new T.Vector3(-h.at[0]*m,h.at[1],h.at[2]).divideScalar(16)
  if(front>0){const r=new T.Quaternion().setFromAxisAngle(new T.Vector3(0,1,0),Math.PI);q.premultiply(r);p.applyQuaternion(r)}
  return {q,p}}
// size scales the item and its grip together. at replaces the pack's grip, in the hand's own metres.
export function holdLikeGame(T,hand,item,kind,{front=-1,left=false,size=1,at}={}){
  const {q,p}=pose(T,kind,front,left);hand.add(item);item.quaternion.copy(q);item.scale.setScalar(size);at?item.position.set(...at):item.position.copy(p).multiplyScalar(size);item.updateMatrixWorld(true);return item}
export function heldError(T,hand,item,kind,{front=-1,left=false}={}){
  hand.updateWorldMatrix(true,false);item.updateWorldMatrix(true,false)
  return hand.getWorldQuaternion(new T.Quaternion()).multiply(pose(T,kind,front,left).q).angleTo(item.getWorldQuaternion(new T.Quaternion()))/D}

if(globalThis.process?.argv?.[1]&&import.meta.url.endsWith('/'+process.argv[1].split('/').pop())){
  const {createRequire}=await import('node:module'),{pathToFileURL}=await import('node:url'),{resolve}=await import('node:path'),{default:ok}=await import('node:assert/strict')
  const T=await import(pathToFileURL(createRequire(resolve(process.argv[2]??'.','x.js')).resolve('three')).href),near=(v,a,why)=>ok(v.distanceTo(new T.Vector3(...a))<1e-6,why+' '+v.toArray())
  for(const front of [-1,1])for(const left of [false,true])for(const kind of ['sword','pickaxe','axe','hoe','shovel','stick']){
    const hand=new T.Group(),item=new T.Group();holdLikeGame(T,hand,item,kind,{front,left});near(new T.Vector3(0,1,0).applyQuaternion(item.quaternion),[0,0,front],kind+' must point ahead')
    if(HELD[kind]===tool)near(new T.Vector3(1,0,0).applyQuaternion(item.quaternion),[0,left?1:-1,0].map((v,i)=>i===1?v:0),kind+' must keep its edge up and down')
    hand.rotation.set(-1.8,.2,.1);ok(heldError(T,hand,item,kind,{front,left})<1e-3,'the arm may move');item.rotateX(.3);ok(heldError(T,hand,item,kind,{front,left})>15,'a turned item must be found')}
  const r=new T.Group(),h=new T.Group();holdLikeGame(T,h,r,'rod');const tip=new T.Vector3(0,0,-1).applyQuaternion(r.quaternion);ok(tip.z<-.9&&tip.y>.3,'a rod points ahead and up')
  ok.equal(kindOf('minecraft:golden_sword'),'sword');ok.equal(kindOf('warped_fungus_on_a_stick'),'rod');ok.equal(kindOf('diamond_pickaxe'),'pickaxe');ok.equal(kindOf('crossbow'),'crossbow');ok.equal(kindOf('flint_and_steel'),'flint_and_steel');{const h=new T.Group(),b=new T.Group();holdLikeGame(T,h,b,'block');const up=new T.Vector3(0,1,0).applyQuaternion(b.quaternion);ok(up.y>.96&&up.z<-.25&&Math.abs(up.x)<1e-3,'a block stands upright, tipped ahead')}ok.throws(()=>kindOf('apple'))
  console.log('held items: ok')}

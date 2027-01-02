// node tests/test_shelf_kit.mjs "/path/to/Kreelux Fidelity Lab"
import assert from 'node:assert/strict'
import {createRequire} from 'node:module'
import {readFileSync} from 'node:fs'
import {resolve} from 'node:path'
import {bookKit,roomDust} from '../scripts/shelf_kit.mjs'

const T=createRequire(resolve(process.argv[2]||'.','package.json'))('three')
const limits=readFileSync(new URL('../scripts/targets.py',import.meta.url),'utf8')
const [SHELF,DUST]=['shelf','dust'].map(name=>Number(limits.match(RegExp(`"${name}": \\("[^"]*", (\\d+)`))[1]))

const kit=bookKit(T,{seed:4})
const unit=kit.bookcase({name:'Library',width:1.3,height:2.2})
const books=unit.children.filter(o=>o.name.startsWith('BOOK_'))
assert.equal(new Set(unit.children.map(o=>o.name)).size,unit.children.length)
assert.equal(new Set(books.map(o=>o.geometry)).size,1)
assert.equal(new Set(books.map(o=>o.scale.toArray().map(v=>v.toFixed(5)).join())).size,8)
assert.equal(new Set(books.map(o=>o.material[0])).size,7)
assert.ok(books.some(o=>o.material[2]!==o.material[0])&&books.some(o=>o.material[2]===o.material[0]))
assert.ok(books.some(o=>o.rotation.z>.1)&&books.some(o=>o.position.z<-.05))
const poses=list=>list.map(o=>[o.name,...o.position,o.rotation.z,...o.scale])
const again=options=>poses(bookKit(T,options).bookcase({name:'Library',width:1.3,height:2.2}).children)
assert.deepEqual(again({seed:4}),poses(unit.children))
assert.notDeepEqual(again({seed:5}),poses(unit.children))

const board=kit.books({name:'Desk',width:.6,height:.34,depth:.3}).children
assert.ok(board.length>10&&board.every(o=>o.name.startsWith('BOOK_Desk_')&&o.geometry===books[0].geometry&&o.scale.y<.34))

// A lower bookcase gets fewer boards, not tinier books. Sizes that hold no book are refused, and the message says which.
const tallest=height=>Math.max(...kit.bookcase({name:'Low',width:1.3,height}).children.filter(o=>o.name.startsWith('BOOK_')).map(o=>o.scale.y))
for(const height of [.5,.9,1.2,1.7,2.2,3])assert.ok(tallest(height)>.25,`the tallest book at ${height} m is ${tallest(height)} m`)
for(const [size,word] of [[{height:undefined},'height'],[{height:.2},'height'],[{height:.9,boards:6},'height'],[{depth:.05},'depth'],
  [{width:undefined},'width'],[{width:.1},'width'],[{width:Infinity},'width']])
  assert.throws(()=>kit.bookcase({name:'Bad',width:1.3,height:2.2,...size}),RegExp(`^Error: Bad0: the free ${word} `),JSON.stringify(size))
assert.throws(()=>kit.books({name:'Desk',width:.6,height:.34}),/Desk: the free depth is missing/)

// Nothing cuts through a neighbour, a board or a side.
const slab=o=>{
  const [w,h]=o.scale,c=Math.cos(o.rotation.z),s=Math.sin(o.rotation.z)
  return [[0,0],[w,0],[w,h],[0,h]].map(([x,y])=>[o.position.x+c*x-s*y,o.position.y+s*x+c*y])
}
const apart=(a,b)=>[a,b].some(p=>[0,1].some(i=>{
  const n=[p[i+1][1]-p[i][1],p[i][0]-p[i+1][0]],on=q=>q.map(v=>v[0]*n[0]+v[1]*n[1]),A=on(a),B=on(b)
  return Math.max(...A)<=Math.min(...B)+1e-6||Math.max(...B)<=Math.min(...A)+1e-6
}))
for(const seed of [4,5,6,7])for(const height of [2.2,1.4]){
  const set=bookKit(T,{seed}).bookcase({name:'Set',width:1.3,height,boards:5}).children.filter(o=>o.name.startsWith('BOOK_'))
  for(let i=0;i<set.length;i++){
    const a=slab(set[i]),za=set[i].position.z
    assert.ok(a.every(p=>Math.abs(p[0])<.65))
    for(let j=i+1;j<set.length;j++){
      const zb=set[j].position.z
      if(za>zb-set[j].scale.z&&zb>za-set[i].scale.z)assert.ok(apart(a,slab(set[j])),`${set[i].name} cuts ${set[j].name}`)
    }
  }
}

// Things of 40 dots or more on a 270 x 480 picture that the shelf fills for a quarter.
function counted(object){
  const camera=new T.PerspectiveCamera(40,9/16,.1,50),ray=new T.Raycaster(),dots=new Map()
  object.updateMatrixWorld(true)
  const box=new T.Box3().setFromObject(object),size=box.getSize(new T.Vector3()),middle=box.getCenter(new T.Vector3())
  const high=Math.sqrt(size.x*size.y*4*16/9)
  camera.position.set(middle.x,middle.y,box.max.z+high/2/Math.tan(Math.PI/9))
  camera.updateMatrixWorld()
  for(let y=0;y<480;y+=2)for(let x=0;x<270;x+=2){
    ray.setFromCamera(new T.Vector2((x+.5)/135-1,1-(y+.5)/240),camera)
    const hit=ray.intersectObject(object)[0]?.object.name
    if(/^(BOOK|SHELF)_/.test(hit))dots.set(hit,(dots.get(hit)||0)+4)
  }
  return [...dots.values()].filter(n=>n>=40).length
}
const full=counted(unit),thin=counted(kit.bookcase({name:'Small',width:.7,height:.9,boards:2}))
assert.ok(full>=SHELF,`${full} things on the full shelf`)
assert.ok(thin<SHELF,`${thin} things on the small shelf`)

// A slow push through a room: enough specks at every step, all sinking, none on a face or a caption.
const view=(z,seconds)=>{
  const camera=new T.PerspectiveCamera(40,9/16,.05,50)
  camera.position.set(0,1.4,z)
  return {camera,seconds,keepOff:[[.1,.2,.4,.25]]}
}
const specks=cloud=>cloud.group.children.flatMap(o=>o.children)
const views=Array.from({length:9},(_,i)=>view(3.4-.1*i,i/2))
const room={min:[-.9,.4,-1],max:[.9,2.4,1.6],views,seed:3}
const dust=roomDust(T,room),all=specks(dust)
const where=(o,camera)=>{const p=o.position.clone().project(camera);return [(p.x+1)/2,(1-p.y)/2]}
const inside=([x,y],[a,b,w,h])=>x>a&&x<a+w&&y>b&&y<b+h
for(const {camera,seconds,keepOff} of views){
  dust.sample(seconds)
  const points=all.filter(o=>o.scale.x>.5).map(o=>where(o,camera)).filter(p=>inside(p,[0,0,1,1]))
  assert.ok(points.length>=DUST,`${points.length} specks at ${seconds} s`)
  for(const o of all)for(const box of [...keepOff,[.2,.6,.6,.16]])assert.ok(!inside(where(o,camera),box))
}
assert.deepEqual(dust.controls,all.map(o=>o.name))
dust.sample(1)
const before=all.map(o=>o.position.y)
dust.sample(1.05)
const falls=all.filter((o,i)=>o.position.y<before[i]).length
assert.ok(falls>=.95*before.length,`${falls} of ${before.length} sink`)
assert.throws(()=>roomDust(T,{...room,min:[2,.4,-1],max:[3,2.4,1.6]}),/at least 30/)
console.log(`PASS ${books.length} books, ${full} counted on a big shelf and ${thin} on a small one, ${dust.controls.length} specks`)

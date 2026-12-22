// node tests/test_hair_library.mjs /path/to/project-with-three
import fs from 'node:fs'
import {resolve} from 'node:path'
import {createRequire} from 'node:module'
import {pathToFileURL} from 'node:url'
import assert from 'node:assert/strict'
import {styles,colors,createHair,fitHair,releaseHair} from '../scripts/hair_library.mjs'
const require=createRequire(resolve(process.argv[2]||'.','package.json'))
const T=await import(pathToFileURL(resolve(require.resolve('three'),'../three.module.js')).href)
const {GLTFLoader}=await import(pathToFileURL(require.resolve('three/addons/loaders/GLTFLoader.js')).href)
const read=file=>fs.readFileSync(new URL('../assets/hair/'+file,import.meta.url))
const index=JSON.parse(read('index.json'))
assert.deepEqual(index.colors,colors)
assert.equal(styles.length,16)
assert.equal(index.styles.length,styles.length)
assert.equal(new Set(styles.map(s=>s.id)).size,styles.length)
const ids=new Set(index.discovery.listings.map(r=>r.id))
assert.equal(ids.size,index.discovery.listings.length)
for(const r of index.discovery.listings)assert.equal(r.url,'https://create.roblox.com/store/asset/'+r.id)
const face=new T.Mesh(new T.BoxGeometry(.4456078112,.4455913175,.4308574647))
face.position.y=.2027043765
const head=new T.Group()
head.add(face)
const loader=new GLTFLoader()
for(const [i,s] of styles.entries()){
  assert(s.studioIds.every(id=>ids.has(id)))
  const {file,triangles,...details}=index.styles[i]
  assert.deepEqual(details,s)
  assert.equal(file,s.id+'.glb')
  const bytes=read(file)
  const glb=await loader.parseAsync(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.length),'')
  assert.equal(glb.scene.children.length,1)
  const asset=glb.scene.children[0],source=createHair(T,s.id)
  assert.equal(asset.userData.kreeluxHair.id,s.id)
  assert.equal(asset.children.length,source.children.length)
  assert.equal(source.children.reduce((n,m)=>n+m.geometry.index.count/3,0),triangles)
  const hair=fitHair(T,source,face)
  head.add(hair)
  assert(hair.position.length()<1e-6&&hair.scale.distanceTo(new T.Vector3(1,1,1))<1e-6)
  for(const [j,m] of hair.children.entries()){
    const g=m.geometry, reload=asset.children[j].geometry
    assert(g.index.count<=28800)
    assert(g.index.array.every(n=>n<g.attributes.position.count))
    for(const name of ['position','normal','color']){
      const a=g.attributes[name].array
      assert(a.every(Number.isFinite))
      assert.deepEqual(reload.attributes[name].array,a)
    }
    assert.deepEqual(reload.index.array,g.index.array)
    assert(g.attributes.color.array.every(n=>n>=0&&n<=1))
    const p=g.attributes.position
    for(let k=0;k<p.count;k++){
      assert(!(Math.abs(p.getX(k))<.125&&p.getZ(k)>.165&&p.getY(k)<.275),'central eye and mouth clearance '+s.id)
    }
  }
  releaseHair(hair)
  assert.deepEqual(head.children,[face])
  for(const [tone,hex] of Object.entries(colors)){
    const v=createHair(T,s.id,{color:tone,actor:'NEW'})
    assert.equal('#'+v.children[0].material.color.getHexString(),hex)
    releaseHair(v)
  }
}
assert.throws(()=>createHair(T,'unknown'))
assert.throws(()=>createHair(T,'crop',{color:'bogus'}))
face.scale.setScalar(.00001)
assert.throws(()=>fitHair(T,createHair(T,'crop'),face))
console.log('PASS 16 GLB round-trips, central face clearance, neutral pivot fit, 192 color variants and Studio references')

// node tests/test_surface_fx.mjs "/path/to/Kreelux Fidelity Lab"
import assert from 'node:assert/strict'
import {createRequire} from 'node:module'
import {readFileSync} from 'node:fs'
import {resolve} from 'node:path'
import {surfaceDetail, meshParticles} from '../scripts/surface_fx.mjs'

const require=createRequire(resolve(process.argv[2]||'.','package.json'))
const T=require('three')
const source=new T.MeshStandardMaterial({map:new T.Texture(),roughness:.79,metalness:.08})
const opts={seed:5,size:64,repeat:[2,3]}
const a=surfaceDetail(T,source,opts), b=surfaceDetail(T,source,opts)
assert.notEqual(source,a)
assert.equal(source.normalMap,null)
assert.equal(a.map,source.map)
assert.equal(a.roughness,source.roughness)
assert.equal(a.metalness,source.metalness)
assert.equal(a.aoMap,a.roughnessMap)
assert.equal(a.metalnessMap,a.roughnessMap)
for(const key of ['normalMap','roughnessMap','aoMap']){
  const tex=a[key]
  assert.equal(tex.colorSpace,T.NoColorSpace)
  assert.equal(tex.wrapS,T.RepeatWrapping)
  assert.equal(tex.wrapT,T.RepeatWrapping)
  assert.deepEqual(tex.repeat.toArray(),[2,3])
  assert.deepEqual(tex.image.data,b[key].image.data)
  assert.notDeepEqual(tex.image.data,surfaceDetail(T,source,{...opts,seed:6})[key].image.data)
}
const n=a.normalMap.image.data, orm=a.aoMap.image.data
for(let i=0;i<n.length;i+=4){
  const normal=[n[i],n[i+1],n[i+2]].map(c=>2*c/255-1)
  assert.ok(normal[2]>0 && Math.abs(Math.hypot(...normal)-1)<.008)
  assert.equal(orm[i+2],255)
}
assert.ok(orm.some((v,i)=>i%4===0&&v<240))
assert.ok(new Set(orm.filter((_,i)=>i%4===1)).size>8)
// The cross-edge change should match the normal variation inside this tile.
for(const [step,line] of [[1,64],[64,1]]){
  let edge=0,interior=0
  for(let x=0;x<64;x++)for(let y=0;y<64;y++){
    const green=i=>orm[4*(i*step+y*line)+1]
    const diff=Math.abs(green(x)-green((x+1)%64))
    if(x===63)edge+=diff
    else interior+=diff
  }
  assert.ok(edge<2*interior/63)
}
const mapped=surfaceDetail(T,a,{roughness:.15})
for(const key of ['normalMap','roughnessMap','aoMap','metalnessMap','map','roughness'])assert.equal(mapped[key],a[key])
const custom=new T.MeshPhysicalMaterial({bumpMap:new T.Texture(),aoMap:new T.Texture()})
custom.onBeforeCompile=()=>{}
custom.customProgramCacheKey=()=>'owned'
const detailed=surfaceDetail(T,custom,opts)
for(const key of ['normalMap','aoMap','bumpMap','onBeforeCompile','customProgramCacheKey'])assert.equal(detailed[key],custom[key])
for(const bad of [{size:4096},{size:0},{strength:NaN},{roughness:2},{occlusion:-1},{repeat:[0,1]},{seed:1.5}])
  assert.throws(()=>surfaceDetail(T,source,bad))

const fx=meshParticles(T,{count:6,name:'Motes',seed:17})
function snapshot(t){
  fx.sample(t)
  return fx.group.children.map(o=>[...o.position,...o.scale])
}
const initial=snapshot(0)
assert.equal(initial.length,6)
assert.equal(new Set(fx.group.children.map(o=>o.name)).size,6)
assert.deepEqual(fx.controls,fx.group.children.map(o=>o.name))
assert.notDeepEqual(snapshot(.4),initial)
assert.deepEqual(snapshot(0),initial)
for(let i=-12;i<144;i++)for(const row of snapshot(i/24))
  assert.ok(row.every(Number.isFinite)&&row.slice(3).every(v=>v>0))
for(const bad of [{count:10000},{count:0},{radius:-.001},{gravity:NaN},{lifetime:0},{origin:[1]},{velocity:[1,0,NaN]}])
  assert.throws(()=>meshParticles(T,bad))
assert.throws(()=>fx.sample(NaN))
fx.dispose()

// Use the installed, offline Three.js exporter and loader. Both generated textures
// need to survive as embedded PNGs, including the packed ORM channels.
const modules=resolve(require.resolve('three'),'../..')
const uri=src=>'data:text/javascript;base64,'+Buffer.from(src).toString('base64')
const mod=path=>readFileSync(resolve(modules,path),'utf8')
const imports={
  core:uri(mod('build/three.core.min.js')),
  three:uri(mod('build/three.module.min.js').replaceAll('./three.core.min.js','core')),
  utils:uri(mod('examples/jsm/utils/BufferGeometryUtils.js')),
  loader:uri(mod('examples/jsm/loaders/GLTFLoader.js').replace('../utils/BufferGeometryUtils.js','utils')),
  exporter:uri(mod('examples/jsm/exporters/GLTFExporter.js')),
  fx:uri(readFileSync(new URL('../scripts/surface_fx.mjs',import.meta.url),'utf8'))
}
const browser=await require('playwright').chromium.launch()
try {
  const page=await browser.newPage({offline:true})
  await page.setContent('<script type="importmap">'+JSON.stringify({imports})+'</script>')
  const check=await page.evaluate(async()=>{
    const T=await import('three')
    const {GLTFExporter}=await import('exporter'), {GLTFLoader}=await import('loader')
    const {surfaceDetail,meshParticles}=await import('fx')
    const scene=new T.Scene(),cloud=meshParticles(T,{name:'Motes',count:4})
    const tile=new T.Mesh(new T.BoxGeometry(),surfaceDetail(T,new T.MeshStandardMaterial(),{size:64}))
    tile.name='Stone'
    scene.add(tile,cloud.group)
    const particles=cloud.group.children
    const frames=[0,.25,.5].map(t=>{
      cloud.sample(t)
      return particles.map(o=>[...o.position,...o.scale])
    })
    const tracks=particles.flatMap((o,i)=>['position','scale'].map((path,k)=>
      new T.VectorKeyframeTrack(o.name+'.'+path,[0,.25,.5],frames.flatMap(row=>row[i].slice(3*k,3*k+3)))))
    const glb=await new GLTFExporter().parseAsync(scene,{binary:true,trs:true,animations:[new T.AnimationClip('Motion',.5,tracks)]})
    const asset=await new GLTFLoader().parseAsync(glb,'')
    const material=asset.scene.getObjectByName('Stone').material
    const mixer=new T.AnimationMixer(asset.scene)
    mixer.clipAction(asset.animations[0]).play()
    mixer.setTime(.25)
    const errors=particles.flatMap((o,i)=>{
      const clone=asset.scene.getObjectByName(o.name)
      if(!clone.userData.kreeluxParticle||clone.userData.voxel!==false)throw Error('Lost particle markers')
      return [...clone.position,...clone.scale].map((v,j)=>Math.abs(v-frames[1][i][j]))
    })
    return {
      images:asset.parser.json.images.map(im=>im.mimeType),
      width:['normalMap','roughnessMap','aoMap','metalnessMap'].map(key=>material[key]?.image.width),
      drift:Math.max(...errors)
    }
  })
  assert.deepEqual(check.images,['image/png','image/png'])
  assert.deepEqual(check.width,[64,64,64,64])
  assert.ok(check.drift<1e-6)
  console.log('PASS seeded PBR maps, authored inputs, particle scrubbing, offline GLB round trip',check)
} finally {await browser.close()}

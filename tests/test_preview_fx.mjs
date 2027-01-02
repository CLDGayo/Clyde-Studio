// node tests/test_preview_fx.mjs <lab with node_modules> <working panorama.exr>
// Outputs a fresh offline fixture. Never reuse an approved production folder.
import assert from 'node:assert/strict'
import {createRequire} from 'node:module'
import {createHash} from 'node:crypto'
import {readFileSync,writeFileSync,mkdtempSync,copyFileSync} from 'node:fs'
import {resolve,extname,join} from 'node:path'
import {fileURLToPath,pathToFileURL} from 'node:url'
import {spawnSync} from 'node:child_process'
const base=resolve(process.argv[2]),sky=resolve(process.argv[3])
const out=mkdtempSync(join(base,'study-'))
console.log(out)
const require=createRequire(join(base,'package.json'))
const root=resolve(require.resolve('three'),'../..')
const uri=src=>'data:text/javascript;base64,'+Buffer.from(src).toString('base64')
const mod=f=>readFileSync(join(root,f),'utf8')
const imports={core:uri(mod('build/three.core.min.js')),
    three:uri(mod('build/three.module.min.js').replaceAll('./three.core.min.js','core')),
    exporter:uri(mod('examples/jsm/exporters/GLTFExporter.js')),
    fx:uri(readFileSync(new URL('../scripts/surface_fx.mjs',import.meta.url)))}
const browser=await require('playwright').chromium.launch({args:['--use-angle=metal','--enable-unsafe-swiftshader']})
try {
    const page=await browser.newPage({offline:true})
    const errors=[]
    page.on('pageerror',err=>errors.push(err.message.slice(0,500)))
    page.on('console',msg=>{if(msg.type()==='error')errors.push(msg.text().slice(0,500))})
    await page.setContent('<script type="importmap">'+JSON.stringify({imports})+'</script>')
    const {glb,controls}=await page.evaluate(async()=>{
        const T=await import('three'),{GLTFExporter}=await import('exporter')
        const {surfaceDetail,meshParticles}=await import('fx')
        const scene=new T.Scene(),cam=new T.PerspectiveCamera(37,16/9,.04,140)
        cam.name='Track';scene.add(cam)
        const sun=new T.DirectionalLight(0xffe4b7,3.1)
        sun.name='Key';sun.position.set(-4,6,3);sun.lookAt(0,0,0);scene.add(sun)
        const basic=(color,roughness,metalness=0)=>new T.MeshStandardMaterial({color,roughness,metalness})
        const stone=surfaceDetail(T,basic(0x244051,.55),{seed:71,size:128,strength:.55,repeat:[2,2]})
        const gold=basic(0xe5ad56,.21,.88)
        const jade=basic(0x52bcad,.26)
        function put(name,geo,mat,x,y,z){
            const o=new T.Mesh(geo,mat);o.name=name;o.position.set(x,y,z);scene.add(o);return o
        }
        const box=(...s)=>new T.BoxGeometry(...s)
        const drum=(r,h)=>new T.CylinderGeometry(r,r,h,80)
        const plane=put('Mirror',new T.PlaneGeometry(36,28),basic(0xafbfca,.065,.83),0,0,0)
        plane.rotation.x=-Math.PI/2
        put('Plinth',drum(1.12,.44),stone,0,.22,0)
        put('Lip',drum(1.14,.036),gold,0,.44,0)
        put('Step',drum(.94,.09),stone,0,.5,0)
        put('Ring',drum(.72,.04),gold,0,.55,0)
        put('Orb',new T.SphereGeometry(.53,64,40),jade,0,1.6,0)
        const orbit=put('Orbit',new T.TorusGeometry(.9,.037,10,96),gold,0,1.6,0)
        const ring=put('Axis',new T.TorusGeometry(1.03,.017,12,88),gold,0,1.6,0)
        ring.rotation.y=.56;ring.rotation.x=.57
        const bead=put('Bead',new T.SphereGeometry(.095,24,16),gold,0,0,0)
        orbit.add(bead);bead.position.set(.9,0,0)
        for(const sign of [-1,1])for(let i=0;i<4;i++){
            const x=sign*(3.25+i*.08),z=-1.5*i
            put('Pillar'+sign+'_'+i,box(.56,7,.65),stone,x,3.5,z)
            put('Trim'+sign+'_'+i,box(.57,.065,.66),gold,x,.33,z)
        }
        put('Shaft',box(1.3,5,1.3),basic(0xffffff,1),-1.83,2.45,-1.25).rotation.z=-.22
        const dust=meshParticles(T,{count:32,seed:228,origin:[0,.65,0],spread:[2.7,.14,1.3],
            velocity:[.05,.77,.02],gravity:-.035,lifetime:3.85,radius:.021,color:0xffbc4e})
        dust.group.children[0].material.emissive.setHex(0xff9d26)
        scene.add(dust.group)
        const clocks=[], tracks=[]
        for(const [obj,key] of [[cam,'position'],[cam,'quaternion'],[orbit,'quaternion'],
            ...dust.group.children.flatMap(m=>[[m,'position'],[m,'scale']])]){
            tracks.push({obj,key,data:[]})
        }
        for(let f=0;f<96;f++){
            const u=f/95,t=f/24
            clocks.push(t)
            cam.position.set(-1.78+3.4*u,1.8+.48*Math.sin(u*2.7),6.18-.62*u)
            cam.lookAt(0,1.27,0)
            orbit.rotation.set(.6,2.4*u-.73,2.5*u)
            dust.sample(t)
            for(const {obj,key,data} of tracks)data.push(...obj[key].toArray())
        }
        const keys=tracks.map(({obj,key,data})=>{
            const Track=key==='quaternion'?T.QuaternionKeyframeTrack:T.VectorKeyframeTrack
            return new Track(obj.name+'.'+key,clocks,data)
        })
        const clip=new T.AnimationClip('Study',-1,keys)
        const bytes=new Uint8Array(await new GLTFExporter().parseAsync(scene,{binary:true,trs:true,animations:[clip]}))
        let raw=''
        for(let i=0;i<bytes.length;i+=8192)raw+=String.fromCharCode(...bytes.subarray(i,i+8192))
        return {glb:btoa(raw),controls:['Orb','Orbit','Bead',...dust.controls]}
    })
    writeFileSync(join(out,'study.glb'),Buffer.from(glb,'base64'))
    const hdri='sky'+extname(sky)
    copyFileSync(sky,join(out,hdri))
    const hdriSha256=createHash('sha256').update(readFileSync(sky)).digest('hex')
    const visualEffects={hdri,hdriSha256,visibleSky:true,strength:.69,rotation:.32,softness:2.1,exposure:0,
        mirror:'Mirror',subsurface:[['Orb',.28]],volumes:[['Shaft',.095]]}
    const take={title:'Orbit',glb:'study.glb',start:1,end:96,fps:24,width:1280,height:720,
        profile:'continuous',shots:[{id:'S01',camera:'Track',start:1,end:96}],controls,
        shadowKeys:['Key'],shadowSpan:12,visualEffects}
    function build(data){
        writeFileSync(join(out,'take.json'),JSON.stringify(data,null,2))
        const script=fileURLToPath(new URL('../scripts/three_review.mjs',import.meta.url))
        return spawnSync(process.execPath,[script,'take.json','study.html','--design'],{cwd:out,encoding:'utf8'})
    }
    assert.match(build({...take,visualEffects:{...visualEffects,hdriSha256:'bad'}}).stderr,/Sky changed/)
    const review=build(take)
    assert.equal(review.status,0,review.stderr)
    await page.goto(pathToFileURL(join(out,'study.html')).href+'#capture')
    await page.waitForFunction(()=>window.kreeluxReview||document.querySelector('#status').dataset.error)
    assert.equal(await page.locator('#status').textContent(),'')
    const diagnostics=await page.evaluate(()=>{
        const api=window.kreeluxReview
        api.png(1)
        const panel=api.resolve('Mirror').children.find(o=>o.isReflector)
        const env=api.scene.parent.environment
        return {lit:api.lit,shadow:api.resolve('Key').shadow.radius,particle:api.resolve('Dust_000').castShadow,
            sky:env?.isDataTexture,reflection:panel?.getRenderTarget().width,
            volume:api.resolve('Shaft').material.isShaderMaterial,
            normal:!!api.resolve('Plinth').material.normalMap}
    })
    assert.deepEqual(diagnostics,{lit:true,shadow:2.1,particle:false,sky:true,reflection:1024,volume:true,normal:true})
    assert.deepEqual(errors,[])
    const frames=process.argv.includes('--movie')?Array.from({length:96},(_,i)=>1+i):[1,48,96]
    const hashes=new Set()
    for(const f of frames){
        const png=Buffer.from(await page.evaluate(f=>window.kreeluxReview.png(f),f),'base64')
        assert.equal(png.readUInt32BE(16),1280);assert.equal(png.readUInt32BE(20),720)
        hashes.add(createHash('sha256').update(png).digest('hex'))
        writeFileSync(join(out,'frame'+String(f).padStart(3,'0')+'.png'),png)
    }
    assert.equal(hashes.size,frames.length)
    assert.deepEqual(errors,[])
    console.log('PASS',diagnostics,frames.length,'unique frames')
} finally {await browser.close()}

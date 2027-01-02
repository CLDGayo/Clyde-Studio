// Kreelux HRR3-inspired lighting, for Three.js r180 previews. No Minecraft runtime required.
import {voxelField} from './minecraft_voxels.mjs'
import {filmPass} from './minecraft_film.mjs'
import {lakeOptics,waterHeader,waterLight,combinedWaterHeader,combinedWaterLight} from './minecraft_lake.mjs'

// Resolve SP2's cyclic Bedrock keys once per lighting setup, in linear scene space.
// Solar phase and sky access are independent. An underground scene can be set at noon.
const mix=(a,b,t)=>a+(b-a)*t
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x))

// Sample only the current cut. Hold both endpoints, just like three_handoff.key_focus.
export function focusAtFrame(rows,frame){
  if(rows==null)return null
  if(!Number.isFinite(frame)||!Array.isArray(rows)||!rows.length)
    throw Error('Expected a frame and focus rows for this shot')
  let prev=null
  for(const row of rows){
    if(!Array.isArray(row)||row.length!==3||!row.every(Number.isFinite)||
       !(row[1]>0&&row[2]>0)||prev&&row[0]<=prev[0])throw Error('Invalid shot focus row')
    if(frame<=row[0]){
      if(!prev||frame===row[0])return {distance:row[1],opening:row[2]}
      const t=(frame-prev[0])/(row[0]-prev[0])
      // Blender keys f-stop linearly. For a fixed lens that means inverse opening.
      return {distance:mix(prev[1],row[1],t),opening:1/mix(1/prev[2],1/row[2],t)}
    }
    prev=row
  }
  return {distance:prev[1],opening:prev[2]}
}

export function sampleCurve(curve,t){
  if(Array.isArray(curve)||typeof curve!=='object')return curve
  const keys=Object.entries(curve).map(([k,v])=>[+k,v]).sort((a,b)=>a[0]-b[0])
  const i=keys.findIndex(([k])=>k>t)
  const [a,x]=keys[i<=0?keys.length-1:i-1]
  const [b,y]=keys[i===-1?0:i]
  const w=(t-a+(i===0?1:0))/(b-a+(i<=0?1:0))
  return Array.isArray(x)?x.map((v,j)=>mix(v,y[j],w)):mix(x,y,w)
}

export function resolveEnvironment(T,source,day,biome=day<.5?'lush_caves':'plains',solarTime=.188,moonPhase=0){
  if(!Number.isFinite(solarTime)||solarTime<0||solarTime>=1)throw Error('Solar time must be in [0,1)')
  if(!Number.isInteger(moonPhase)||moonPhase<0||moonPhase>7)throw Error('Expected moonPhase from 0 to 7')
  if(!source||!Object.hasOwn(source.biomes,biome))throw Error('Unknown SP2 biome: '+biome)
  const ids=source.biomes[biome]
  const light=source.lighting[ids.lighting], atmosphere=source.atmosphere[ids.atmosphere]
  const mist=source.fog[ids.fog],air=mist.distance.air
  const grade=source.grading[ids.grading].color_grading
  const at=v=>sampleCurve(v,solarTime)
  const rgb=v=>Array.isArray(v)?new T.Color().fromArray(v.map(x=>x/255)).convertSRGBToLinear():new T.Color(v)
  const orb=light.directional_lights.orbital
  const sun=at(orb.sun.illuminance),moon=at(orb.moon.illuminance)
  // Constant lights in the Nether and End are environmental keys, not celestial bodies.
  const lunar=moon>sun
  const openSky=source.celestial?.revision===1 && day>0 &&
    typeof orb.sun.illuminance==='object' && !biome.endsWith('_caves') && biome!=='deep_dark'
  const celestial=openSky && Math.max(sun,moon)>0
  // One world unit per block. Keep the whole exterior clear, even beyond the
  // required radius, so a mountain never fades away as the camera travels.
  const clearBlocks=openSky && day>=.5 ? 60 : 0
  const phaseLight=.5+.5*Math.cos(moonPhase*Math.PI/4)
  const solarGain=clamp(Math.sqrt(sun/80),0,1.15)
  const lunarGain=clamp(moon,0,1.5)*phaseLight
  const disc=celestial?{
    lunar,moonPhase,halfWidth:lunar ? .049 : .042,
    gain:day*(lunar?lunarGain:solarGain),
    glare:clamp(at(atmosphere.sun_glare_shape),.5,8),
    scatter:clamp(at(lunar?atmosphere.moon_mie_strength:atmosphere.sun_mie_strength),0,60)
  }:null
  const key=rgb(at(sun>=moon?orb.sun.color:orb.moon.color))
  const power=Math.max(key.r,key.g,key.b,.001)
  key.multiplyScalar(1/power)
  const skyIntensity=at(light.sky.intensity)
  const sky=rgb(ids.sky)
  const ambient=rgb(light.ambient.color)
  const density=mist.volumetric.density.air.max_density
  const span=clamp(air.fog_end-air.fog_start,.2,1)
  const sunlit=clamp((sun+moon*.55)/80,0,1.25)
  const daylight=clamp(Math.sqrt(sunlit),0,1)
  const fogColor=rgb(air.fog_color).lerp(sky,.18)
    .multiplyScalar(mix(.095,.66,day)*mix(.26,1,daylight))
  const airDensity=(.005+Math.sqrt(density)*.06)/span
  const skyScale=skyIntensity*mix(.12,1.0,daylight)
  const warm=clamp((6500-grade.temperature.temperature)/4500,-.85,.85)
  return {
    biome,solarTime,ids,disc,water:source.water[ids.water],surface:rgb(ids.surface),atlas:source.atlas,
    key,ambient,sky,skyScale,skyIntensity,daylight,
    sunScale:mix(.8,.08+.95*sunlit,day),
    skyFill:sky.clone().lerp(ambient,.52*(1-day)).lerp(rgb('#dbedff'),.15*day),
    fillScale:mix(1.92,1.25*skyIntensity,day)*clamp(.97+light.ambient.illuminance*1.5,1,1.5),
    clearBlocks,fogColor,density:clearBlocks?0:clamp(airDensity*mix(2.55,1.05,day),.004,.073),
    zenith:rgb(at(atmosphere.sky_zenith_color)).lerp(sky,.33).multiplyScalar(skyScale),
    horizon:rgb(at(atmosphere.sky_horizon_color)).multiplyScalar(skyScale),
    rayleigh:at(atmosphere.rayleigh_strength),mie:disc?.scatter??at(atmosphere.sun_mie_strength),
    shadowTexels:source.shadows.shadow_style==='blocky_shadows'?source.shadows.texel_size:0,
    contrast:grade.midtones.contrast[0],saturation:grade.midtones.saturation[0],warm,
    volume:clamp(1+Math.sqrt(density)*2.4,1,1.6)
  }
}

function celestialTexture(T,source,disc){
  const bytes=Uint8Array.from(atob(disc.lunar?source.moon:source.sun),c=>c.charCodeAt(0))
  const height=disc.lunar?64:128
  if(bytes.length!==128*height*4)throw Error('Invalid SP2 sky texture')
  const texture=new T.DataTexture(bytes,128,height,T.RGBAFormat,T.UnsignedByteType)
  texture.magFilter=texture.minFilter=T.LinearFilter
  texture.colorSpace=T.SRGBColorSpace
  texture.needsUpdate=true
  return texture
}

const declarations=`
uniform highp sampler3D kVolume;
uniform vec3 kOrigin,kExtent,kSun,kDir;
uniform float kCell,kTime,kDay;
`
const diffuse=`
vec3 kWorld=cameraPosition-vViewPosition*mat3(viewMatrix);
vec3 kN=normalize(normal*mat3(viewMatrix));
vec3 kCoord=(kWorld+kN*.67*kCell-kOrigin)/kExtent;
vec4 kGI=texture(kVolume,clamp(kCoord,vec3(.001),vec3(.999)));
vec3 kDist=min(kCoord,1.-kCoord)*kExtent;
float kWeight=smoothstep(0.,2.*kCell,min(kDist.x,min(kDist.y,kDist.z)));
float kAmbient=mix(1.,mix(.29,1.,kGI.a),kWeight);
reflectedLight.indirectDiffuse*=kAmbient;
reflectedLight.indirectDiffuse+=kWeight*kGI.rgb*material.diffuseColor*RECIPROCAL_PI;
`
const skyFragment=`varying vec3 ray;
uniform vec3 kDir;
uniform float kTime,kClouds,kCirrus;
#ifdef SP2
uniform vec3 horizon,zenith,solarColor;
uniform float rayleigh,mie,solarScale;
#ifdef CELESTIAL
uniform sampler2D luminary;
uniform float halfWidth,glareShape,bodyGain,phaseIndex,sourceOn;
vec3 skyBody(vec3 d,float facing,float cover){
  if(facing<=.7||d.y<=0.||bodyGain<=0.||sourceOn<=0.)return vec3(0.);
  vec3 pole=abs(kDir.y)>.999?vec3(0.,0.,1.):vec3(0.,1.,0.);
  vec3 right=normalize(cross(kDir,pole)),up=cross(right,kDir);
  vec2 tangent=vec2(dot(d,right),-dot(d,up))/facing;
  // The drawn disc spans a quarter of its padded tile in both SP2 textures.
  vec2 coords=clamp(.5+tangent/(8.*halfWidth),0.,1.);
  float r=length(tangent)/halfWidth;
  float clearSky=1.-.83*clamp(cover,0.,1.);
  float flux=sourceOn*bodyGain*smoothstep(.0,.015,d.y);
  #ifdef MOON
    vec2 cell=vec2(mod(phaseIndex,4.),floor(phaseIndex*.25));
    vec2 uv=(cell+clamp(coords,.016,.984))/vec2(4.,2.);
    vec3 moon=texture2D(luminary,uv).rgb;
    // Keep the atlas' blue craters legible through highlight compression.
    moon*=mix(.56,1.,smoothstep(.42,.96,moon.r));
    float halo=(.10+mie*.009)*exp(-.62*r)+.027*exp(-.17*r);
    return flux*(moon*1.12*clearSky*clearSky+vec3(.29,.55,1.)*halo*clearSky);
  #else
    vec3 sun=texture2D(luminary,coords).rgb;
    vec3 tint=mix(solarColor,vec3(1.,.79,.41),.52);
    float halo=(.50+.022*mie)*exp(-r*.29)+2.6/(1.+pow(.84*r,glareShape));
    return flux*(sun*14.*clearSky*clearSky+tint*halo*clearSky);
  #endif
}
#endif
#endif
float h21(vec2 p){vec3 v=fract(p.xyx*.1031);v+=dot(v,v.yzx+33.33);return fract((v.x+v.y)*v.z);}
float field(vec2 p){
  vec2 a=floor(p),b=fract(p);b=b*b*(3.-2.*b);
  return mix(mix(h21(a),h21(a+vec2(1,0)),b.x),mix(h21(a+vec2(0,1)),h21(a+1.),b.x),b.y);
}
void main(){
  vec3 d=normalize(ray);
  float elev=clamp(d.y,0.,1.);
  float mu=max(dot(d,kDir),0.);
  vec3 sky=mix(vec3(.83,.84,.87),vec3(.055,.36,.91),1.-exp(-elev*9.5));
  #ifdef SP2
    sky=mix(horizon,zenith,1.-exp(-elev*(6.+rayleigh*2.7)));
  #endif
  vec2 st=d.xz/(.12+elev)*1.7+vec2(kTime*.011,0.);
  float n=field(st)*.59+field(2.1*st)*.27+field(st*6.3)*.14;
  float cloud=smoothstep(.53,.71,n)*kClouds+.14*field(st*vec2(1.,10.))*kCirrus;
  #ifdef SP2
    vec3 cloudColor=mix(vec3(.62,.71,.84),vec3(1.85,1.65,1.38),smoothstep(.4,.78,n+.16*mu));
    #ifdef MOON
      cloudColor*=vec3(.30,.48,.81);
    #endif
    sky=mix(sky,cloudColor*solarScale,cloud*smoothstep(0.,.13,elev));
    #ifdef CELESTIAL
      sky+=skyBody(d,mu,cloud*smoothstep(0.,.13,elev));
    #elif !defined(SP2_SKY)
      sky+=solarColor*solarScale*(pow(mu,10.)*(.57+.032*mie)+pow(mu,700.)*6.+smoothstep(.9996,.9998,mu)*12.);
    #endif
  #else
    sky=mix(sky,vec3(1.6,1.53,1.4),cloud*smoothstep(0.,.13,elev));
    sky+=vec3(1.,.71,.35)*(pow(mu,10.)*.88+pow(mu,700.)*6.+smoothstep(.9996,.9998,mu)*12.);
  #endif
  gl_FragColor=vec4(sky,1.);
  #include <colorspace_fragment>
}`

// Stage a fresh preview rig once, before sampling. Never restage an approved take.
// Callers can keep their existing artistic key instead and just use cinematicLook.
export function stageMinecraft(T,{scene,sun,style}){
  if(!['grotto','afternoon'].includes(style)||!scene?.isScene||!sun?.isDirectionalLight)
    throw Error('Expected an afternoon or grotto setup with a key')
  const dark=style==='grotto'
  scene.traverse(o=>{
    if(o.isHemisphereLight){
      o.intensity=dark ? .22 : .94
      o.color.setHex(dark?0x7d9ac7:0xa9d2ff)
      o.groundColor.setHex(dark?0xb57b4a:0xffcf92)
    }else if(o.isDirectionalLight&&o!==sun)o.intensity=.61
  })
  if(dark){
    sun.intensity=.11
    scene.fog=new T.FogExp2(0x1a1115,.039)
  }else{
    // Offset relative to a staged shot target, leaving the action and lens intact.
    sun.position.copy(sun.target.position).add(new T.Vector3(-16.4,11,-2))
    sun.color.setHex(0xffdfb0)
    sun.intensity=5.15
    sun.shadow.mapSize.set(4096,4096)
    Object.assign(sun.shadow.camera,{left:-24,right:24,top:22,bottom:-22,near:.08,far:70})
    sun.shadow.camera.updateProjectionMatrix()
    scene.fog=new T.FogExp2(0x87b7d1,.012)
  }
}

export function cinematicLook(T,profile,{renderer,scene,sun,lamps=[],skyMesh=null,
    water=[],lake=null,day=1,exposure=1,center,size,cell=.5,biome,solarTime,moonPhase=0,lensStrength=1,quality='standard'}){
  const combined=profile?.id==='kreelux-minecraft-hrr3-sp2-x64-v3'
  const filmQuality=quality==='film'
  if(quality!=='standard'&&!(combined&&filmQuality))throw Error('Use standard quality or film quality with v3')
  if((!combined&&profile?.id!=='kreelux-minecraft-hrr3-x64-v2')||profile.tilePixels!==64 ||
     profile.native!==false || !sun?.isDirectionalLight || !scene?.isScene)
    throw Error('Provide the verified Kreelux x64 v2 or v3 preset and a staged directional key')
  if(!renderer.extensions.has('EXT_color_buffer_float'))throw Error('HDR preview requires WebGL2 float color buffers')
  if(!(day>=0 && day<=1 && Number.isFinite(day))||!Number.isFinite(exposure)||exposure<=0)
    throw Error('Invalid daylight fraction or exposure')
  if(lake&&(!water.length||!Number.isFinite(lake.height)))throw Error('Supply the lake materials and surface height')
  if(new Set(lamps.map(e=>e.light)).size!==lamps.length)throw Error('Duplicate light in cues')
  for(const {role,light} of lamps){
    if(!Object.hasOwn(profile.lampLinear,role)||!light?.isObject3D || !light.color?.isColor || (role==='berry' && light.isLight) ||
      !Number.isFinite(light.intensity) || (role!=='berry' && !(light.isPointLight||light.isSpotLight)))
      throw Error('Expected staged lantern, candle, soul or berry cluster')
  }
  const p=profile.packDefaults
  if(!Number.isFinite(lensStrength)||lensStrength<0||lensStrength>2)throw Error('Expected lensStrength from 0 to 2')
  const env=combined?resolveEnvironment(T,profile.environment,day,biome,solarTime,moonPhase):null
  const revised=combined&&profile.environment.celestial?.revision===1
  const disc=skyMesh?env?.disc:null
  const saved=[]
  let field,film,optics
  let released=false
  function dispose(){
    if(released)return
    released=true
    for(const restore of saved.reverse())restore()
    for(const {light} of lamps)light.shadow?.camera.updateProjectionMatrix()
    optics?.dispose()
    field?.dispose()
    film?.dispose()
  }
  try{
    function set(o,key,value){const prior=o[key];saved.push(()=>{o[key]=prior});o[key]=value}
    function saveColor(o,rgb){const prior=o.color.clone();saved.push(()=>o.color.copy(prior));o.color.fromArray(rgb)}
    const state={kTime:{value:0},kDay:{value:day},kSun:{value:new T.Color()},kDir:{value:new T.Vector3()}}
    const wet=new Set(water)
    optics=lake?lakeOptics(T,{renderer,scene,water,...lake,environment:env}):null
    set(renderer.shadowMap,'enabled',true)
    // r180's interpolated PCF filter ignores radius. Keep the pack's fixed taps for standard.
    set(renderer.shadowMap,'type',env?.shadowTexels&&!filmQuality?T.PCFShadowMap:T.PCFSoftShadowMap)
    set(sun,'castShadow',true)
    set(sun,'intensity',sun.intensity*p.SUNLIGHT_BRIGHTNESS*(env?.sunScale??1))
    if(env){
      saveColor(sun,sun.color.clone().lerp(env.key,.75*day).toArray())
      if(env.shadowTexels&&!filmQuality)set(sun.shadow,'radius',Math.min(1.5,16/env.shadowTexels))
      set(scene,'fog',env.clearBlocks?null:new T.FogExp2(env.fogColor,env.density))
      scene.traverse(o=>{
        if(!o.isHemisphereLight)return
        set(o,'intensity',o.intensity*env.fillScale)
        saveColor(o,o.color.clone().lerp(env.skyFill,.60).toArray())
        set(o,'groundColor',o.groundColor.clone().lerp(env.ambient,.48*(1-day)))
      })
    }
    let count=0
    for(const {light,role,mesh} of lamps){
      const lantern=combined&&role==='torch'&&/lantern/i.test((mesh?.name||'')+' '+light.name)
      saveColor(light,profile.lampLinear[lantern?'lantern':role])
      if(mesh)set(mesh,'castShadow',false)
      if(!light.isLight)continue
      const shadow=role!=='berry'&&count++<3
      set(light,'castShadow',shadow)
      if(!shadow)continue
      const s=light.shadow
      set(s,'normalBias',.018)
      set(s,'radius',3.5)
      set(s,'bias',-.00035)
      set(s.camera,'near',.065)
      s.camera.updateProjectionMatrix()
    }
    field=voxelField(T,{scene,sun,lamps,center,size,cell})
    film=filmPass(T,renderer,field,profile,env,disc,lensStrength,filmQuality)
    Object.assign(state,{kVolume:{value:field.texture},kOrigin:{value:field.origin},
      kExtent:{value:field.extent},kCell:{value:cell}})
    const sourceOn={value:0}
    if(skyMesh){
      const flags=combined?{SP2:1}:{}
      if(revised)flags.SP2_SKY=1
      if(disc){
        flags.CELESTIAL=1
        if(disc.lunar)flags.MOON=1
        const map=celestialTexture(T,profile.environment.celestial,disc)
        saved.push(()=>map.dispose())
        Object.assign(state,{luminary:{value:map},halfWidth:{value:disc.halfWidth},
          phaseIndex:{value:disc.moonPhase},glareShape:{value:disc.glare},bodyGain:{value:disc.gain},sourceOn})
      }
      const sky=new T.ShaderMaterial({side:T.BackSide,depthWrite:false,
        defines:flags,
        uniforms:{...state,kClouds:{value:+p.CUMULUS_CLOUDS},kCirrus:{value:+p.CIRRUS_CLOUDS},
          ...(env?{horizon:{value:env.horizon},zenith:{value:env.zenith},solarColor:{value:env.key},
            solarScale:{value:env.skyScale},rayleigh:{value:env.rayleigh},mie:{value:env.mie}}:{})},
        vertexShader:`varying vec3 ray;
        void main(){
          #ifdef SP2_SKY
            ray=(modelMatrix*vec4(position,1.)).xyz-cameraPosition;
          #else
            ray=mat3(modelMatrix)*position;
          #endif
          gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
        }`,
        fragmentShader:skyFragment})
      set(skyMesh,'material',sky)
      saved.push(()=>sky.dispose())
    }
    const touched=new Set()
    scene.traverse(o=>{
      if(!o.isMesh)return
      const label=(o.name+' '+(o.material?.name||'')).toLowerCase()
      if(o.isInstancedMesh&&o.name.includes(' × ')&&!wet.has(o.material)){
        set(o,'receiveShadow',true)
        set(o,'castShadow',!label.includes('lantern'))
      }
      for(const mat of Array.isArray(o.material)?o.material:[o.material]){
        if(!mat?.isMeshStandardMaterial||touched.has(mat)||mat.onBeforeCompile!==T.Material.prototype.onBeforeCompile)continue
        touched.add(mat)
        const liquid=wet.has(mat)&&!!optics
        const berry=label.includes('berries')
        const leaf=/leaves|vines|fern|tallgrass/.test(label)
        if(mat.emissiveMap&&(berry||label.includes('lantern'))){
          // SP2 x64 maps peak around sRGB 6–8/255. Scale these dim masks into HDR.
          set(mat,'emissiveIntensity',combined?(berry?900:860):(berry?1450:1240))
        }
        if(liquid){
          set(mat,'roughness',combined ? .085 : .13)
          if(mat.isMeshPhysicalMaterial)set(mat,'ior',1.333)
        }
        saved.push(()=>{mat.needsUpdate=true})
        set(mat,'customProgramCacheKey',()=>[profile.id,liquid,berry,leaf,label.includes('lantern')].join('|'))
        set(mat,'onBeforeCompile',shader=>{
          Object.assign(shader.uniforms,state,liquid?optics.uniforms:{})
          let indirect=diffuse
          if(env){
            shader.uniforms.kMineralFill={value:env.ambient}
            indirect+=`
              // Open crevices to the biome's ambient light, leaving bright faces untouched.
              vec3 ambientBounce=mix(vec3(.19,.27,.43),kMineralFill,.40);
              reflectedLight.indirectDiffuse+=material.diffuseColor*ambientBounce*
                mix(.088,.019,kDay)*(.48+.52*kAmbient);
            `
          }
          if(berry&&mat.emissiveMap)indirect+=`
            totalEmissiveRadiance*=.92+.22*sin(kTime*1.93+dot(floor(kWorld),vec3(1.6,.82,.41)));
            totalEmissiveRadiance*=vec3(1.,.87,.42);\n          totalEmissiveRadiance=min(totalEmissiveRadiance,vec3(5.));`
          if(label.includes('lantern')&&mat.emissiveMap)indirect+='\n totalEmissiveRadiance=min(totalEmissiveRadiance,vec3(5.));'
          if(leaf&&p.GI_LEAF_TRANSPARENCY)indirect+=`
            reflectedLight.indirectDiffuse+=material.diffuseColor*vec3(.8,1.,.52)*kSun*
               max(0.,-dot(kN,kDir))*.124*mix(1.,kGI.a,kWeight);`
          const wetHeader=env?combinedWaterHeader:waterHeader
          const wetLight=env?combinedWaterLight:waterLight
          shader.fragmentShader=declarations+(env?'uniform vec3 kMineralFill;\n':'')+(liquid?wetHeader:'')+shader.fragmentShader
            .replace('#include <aomap_fragment>','#include <aomap_fragment>\n'+indirect)
            .replace('#include <opaque_fragment>',(liquid?wetLight:'')+'\n#include <opaque_fragment>')
        })
        mat.needsUpdate=true
      }
    })
    const target=new T.Vector3(),eye=new T.Vector3(),skyBounds=new T.Sphere()
    const projection=new T.Matrix4(),inverse=new T.Matrix4()
    function draw(camera,time,cut,showDisc,focus){
      // Include the distant skyline and any enclosing sky dome in both passes.
      // A wide shot may already have a longer range. Never shorten it.
      const far=camera.far
      let range=env?.clearBlocks ? env.clearBlocks*1.6 : 0
      if(range && skyMesh?.geometry){
        if(!skyMesh.geometry.boundingSphere)skyMesh.geometry.computeBoundingSphere()
        skyMesh.updateWorldMatrix(true,false)
        skyBounds.copy(skyMesh.geometry.boundingSphere).applyMatrix4(skyMesh.matrixWorld)
        range=Math.max(range,skyBounds.center.distanceTo(camera.getWorldPosition(eye))+skyBounds.radius+1)
      }
      const extend=far<range
      if(extend){
        projection.copy(camera.projectionMatrix)
        inverse.copy(camera.projectionMatrixInverse)
      }
      try{
        if(extend){
          camera.far=range
          camera.updateProjectionMatrix()
          // Preserve the original lens, film shift and any off-axis framing.
          const m=camera.projectionMatrix.elements
          const depth=m[10],offset=m[14]
          camera.projectionMatrix.copy(projection)
          m[10]=depth
          m[14]=offset
          camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert()
        }
        optics?.reflect(camera)
        film.render(scene,camera,{time,day,exposure,cut,key:state.kSun.value,lightDir:state.kDir.value,showDisc,focus})
      }finally{
        if(extend){
          camera.far=far
          camera.projectionMatrix.copy(projection)
          camera.projectionMatrixInverse.copy(inverse)
        }
      }
    }
    return {
      diagnostics:{profile:profile.id,quality,shadows:Math.min(count,3),emitters:lamps.length,
        ...(revised?{clearBlocks:env.clearBlocks,celestial:disc?(disc.lunar?'moon':'sun'):'none',moonPhase,
          lensStrength:disc&&disc.gain>0?lensStrength:0}:{}),
        ...(env?{biome:env.biome,solarTime:env.solarTime,settings:env.ids,
          fogDensity:env.density,shadowTexels:env.shadowTexels,caustics:!!optics&&env.water.caustics.enabled}:{}),
        volume:field.texture.image.data.length/4,materials:touched.size,estimatedDepth:optics?.estimated??false},
      render(camera,time,{cut=false,frame,focus}={}){
        if(released||!camera?.isPerspectiveCamera||!Number.isFinite(time))throw Error('Invalid lighting sample')
        const lens=filmQuality?focusAtFrame(focus,frame):null
        state.kTime.value=time
        sun.getWorldPosition(state.kDir.value).sub(sun.target.getWorldPosition(target)).normalize()
        state.kSun.value.copy(sun.color).multiplyScalar(sun.visible?sun.intensity:0)
        let active=sun.intensity>0&&state.kDir.value.y>0&&sun.layers.test(camera.layers)
        for(let o=sun;active&&o;o=o.parent)active=o.visible
        sourceOn.value=+active
        field.update()
        let showDisc=!!(disc&&active&&skyMesh.material.visible&&skyMesh.layers.test(camera.layers))
        for(let o=skyMesh;showDisc&&o;o=o.parent)showDisc=o.visible
        draw(camera,time,cut,showDisc,lens)
      },
      dispose
    }
  }catch(error){
    dispose()
    throw error
  }
}

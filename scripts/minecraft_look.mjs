// Independent Three.js preview. Accept explicit world materials and already staged lights.
// Import the episode's own Three.js instance, including when using an offline import map.
export function minecraftLook(T, settings, {renderer, sun, lamps=[], water=[], terrain=[]}) {
  if (settings.id!=='kreelux-minecraft-hrr3-x64-v1' || settings.tilePixels!==64 ||
      settings.native!==false || !sun?.isDirectionalLight) {
    throw Error('Expected the verified x64 preview profile and staged directional key')
  }
  const p=settings.packDefaults
  const mats=new Set([...water,...terrain])
  const wet=new Set(water)
  if (mats.size!==water.length+terrain.length ||
      [...mats].some(m=>!m?.isMeshStandardMaterial || m.onBeforeCompile!==T.Material.prototype.onBeforeCompile)) {
    throw Error('Use distinct standard world materials without prior shader overrides')
  }
  for (const {light,role} of lamps) {
    if (!(light?.isPointLight || light?.isSpotLight) || !['torch','candle'].includes(role)) {
      throw Error('Select a staged point or spot light and its torch or candle role')
    }
  }
  const clock={value:0}, sunlight={value:new T.Vector3()}
  const sky={value:0}, keyColor={value:new T.Color()}
  const target=new T.Vector3()
  const reflection={value:null}, projection={value:new T.Matrix4()}, level={value:0}, active={value:false}
  const mirror=new T.PerspectiveCamera(), normal=new T.Vector3(0,1,0)
  const view=new T.Vector3(), viewport=new T.Vector2()
  let buffer
  // Optional single, half-size reflection pass for a visible horizontal lake.
  // Reflect the view, never the actual camera, actors or their animation tracks.
  function lakePass({scene,camera,height}) {
    if (!camera?.isPerspectiveCamera || !scene?.isScene || !Number.isFinite(height))
      throw Error('Expected scene, perspective camera and world-space lake height')
    camera.getWorldPosition(mirror.position)
    if (mirror.position.y<=height+.01 || wet.size===0) return
    mirror.position.y=2*height-mirror.position.y
    camera.getWorldDirection(view).reflect(normal)
    mirror.up.set(0,1,0).transformDirection(camera.matrixWorld).reflect(normal)
    mirror.lookAt(view.add(mirror.position))
    mirror.near=camera.near
    mirror.far=camera.far
    mirror.layers.mask=camera.layers.mask
    mirror.projectionMatrix.copy(camera.projectionMatrix)
    mirror.projectionMatrixInverse.copy(camera.projectionMatrixInverse)
    mirror.updateMatrixWorld()
    projection.value.multiplyMatrices(mirror.projectionMatrix, mirror.matrixWorldInverse)
    renderer.getDrawingBufferSize(viewport)
    const scale=Math.min(.5,960/Math.max(viewport.x,viewport.y))
    buffer??=new T.WebGLRenderTarget(1,1)
    buffer.setSize(Math.max(1,Math.round(viewport.x*scale)),Math.max(1,Math.round(viewport.y*scale)))
    const oldTarget=renderer.getRenderTarget(), oldClip=renderer.clippingPlanes
    const visibility=water.map(m=>m.visible)
    try {
      for(const m of water) m.visible=false
      renderer.clippingPlanes=[...oldClip,new T.Plane(normal,-height-.002)]
      renderer.setRenderTarget(buffer)
      renderer.clear()
      renderer.render(scene,mirror)
      reflection.value=buffer.texture
      level.value=height
      active.value=true
    } finally {
      renderer.setRenderTarget(oldTarget)
      renderer.clippingPlanes=oldClip
      water.forEach((m,i)=>{m.visible=visibility[i]})
    }
  }
  const update=(seconds,skyVisibility=0,lake=null)=>{
    if (!Number.isFinite(skyVisibility) || skyVisibility<0 || skyVisibility>1)
      throw Error('Sky visibility must be between zero and one')
    sky.value=skyVisibility
    keyColor.value.copy(sun.color).multiplyScalar(sun.visible ? Math.min(1,sun.intensity/2) : 0)
    if (!Number.isFinite(seconds)) throw Error('Expected absolute shot time')
    clock.value=seconds
    sun.getWorldPosition(sunlight.value).sub(sun.target.getWorldPosition(target)).normalize()
    active.value=false
    if (lake) lakePass(lake)
  }
  update.dispose=()=>{active.value=false;reflection.value=null;buffer?.dispose();buffer=undefined}
  update(0)
  renderer.toneMapping=T.ACESFilmicToneMapping
  renderer.toneMappingExposure=1.05*p.EXPOSURE
  renderer.shadowMap.enabled=true
  renderer.shadowMap.type=T.PCFSoftShadowMap
  sun.castShadow=true
  sun.intensity*=p.SUNLIGHT_BRIGHTNESS
  for (const {light,role} of lamps) {
    light.color.fromArray(settings.lampLinear[role])
    light.castShadow=false
  }
  for (const m of mats) {
    const isWater=wet.has(m)
    if (isWater) {
      m.userData.kreelux_water=true
      if (!m.roughnessMap) m.roughness=.115
      if (m.isMeshPhysicalMaterial) m.ior=1.333
    }
    // These preview hooks only affect lighting. Do not move vertices or alter frame/atlas UVs.
    m.customProgramCacheKey=()=>settings.id+(isWater?'-lake':'-land')
    m.onBeforeCompile=shader=>{
      shader.uniforms.kSat={value:p.SATURATION}
      shader.fragmentShader='uniform float kSat;\n'+shader.fragmentShader.replace(
        '#include <color_fragment>',`#include <color_fragment>
          float kLuma=dot(diffuseColor.rgb,vec3(.2126,.7152,.0722));
          diffuseColor.rgb=max(vec3(0.),mix(vec3(kLuma),diffuseColor.rgb,kSat));`)
      if (!isWater || !p.WATER_PARALLAX) return
      shader.uniforms.kTime=clock
      shader.uniforms.kLight=sunlight
      shader.uniforms.kSkyMix=sky
      shader.uniforms.kKey=keyColor
      Object.assign(shader.uniforms,{kLake:reflection,kProjection:projection,kHeight:level,kActive:active})
      shader.fragmentShader='uniform sampler2D kLake; uniform mat4 kProjection; uniform float kHeight; uniform bool kActive;\n'+shader.fragmentShader
      // Reconstruct world position from the view vector, also for instanced water cells.
      shader.fragmentShader='uniform float kTime; uniform vec3 kLight; uniform float kSkyMix; uniform vec3 kKey;\n'+shader.fragmentShader.replace(
        '#include <opaque_fragment>',`
        vec3 kEye=normalize(vViewPosition*mat3(viewMatrix));
        vec3 kWorld=cameraPosition-vViewPosition*mat3(viewMatrix);
        vec2 kPos=kWorld.xz;
        vec3 kNorm=normalize(normal*mat3(viewMatrix));
        float kTop=smoothstep(.52,.98,kNorm.y);
        vec2 kRipple=vec2(sin(dot(kPos,vec2(2.6,4.9))+1.9*kTime),
                          cos(dot(kPos,vec2(-4.1,2.4))-1.6*kTime));
        kRipple=.42*kRipple+.34*sin(kPos.yx*10.2+kRipple*1.8-kTime*1.3)
                +.24*cos(kPos*vec2(23.,14.)+kTime*2.6);
        kNorm=normalize(kNorm+vec3(kRipple.x,0.,kRipple.y)*.076);
        vec3 kRay=reflect(-kEye,kNorm);
        float kEdge=.055+.67*pow(1.-clamp(dot(kNorm,kEye),0.,1.),4.);
        vec3 kSky=mix(vec3(.32,.54,.73),vec3(.06,.26,.63),max(0.,kRay.y));
        float kGlint=pow(max(dot(kRay,kLight),0.),160.);
        float kMix=kSkyMix*.56;
        if(kActive && abs(kWorld.y-kHeight)<.018){
          vec4 kScreen=kProjection*vec4(kWorld,1.);
          vec2 kUV=.5+.5*kScreen.xy/max(.001,kScreen.w)+kRipple*vec2(.004,.014);
          if(all(greaterThan(kUV,vec2(0.)))&&all(lessThan(kUV,vec2(1.)))){
            kSky=texture2D(kLake,kUV).rgb;
            kMix=1.;
          }
        }
        outgoingLight=mix(outgoingLight,kSky,kMix*kTop*kEdge)
                      +kSkyMix*kTop*kGlint*kKey*1.8*smoothstep(0.,.25,kLight.y);
        #include <opaque_fragment>`)
    }
    m.needsUpdate=true
  }
  return update
}

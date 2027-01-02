// Kreelux surface optics. The depth map describes the water column in world units.
// Author measured depths when available. For shells, use distance to the nearest shore.
function bathymetry(T,scene,water,height,depthAt){
  const cells=[],m=new T.Matrix4(),box=new T.Box3(),bounds=new T.Box3()
  scene.updateMatrixWorld(true)
  scene.traverseVisible(o=>{
    if(!o.isMesh||!water.includes(o.material))return
    if(!o.geometry.boundingBox)o.geometry.computeBoundingBox()
    for(let i=0;i<(o.isInstancedMesh?o.count:1);i++){
      if(o.isInstancedMesh){o.getMatrixAt(i,m);m.premultiply(o.matrixWorld)}
      else m.copy(o.matrixWorld)
      box.copy(o.geometry.boundingBox).applyMatrix4(m)
      if(Math.abs(box.max.y-height)>.06)continue
      bounds.union(box)
      cells.push(box.clone())
    }
  })
  if(!cells.length)throw Error('Check the world-space height of the lake surface')
  const lo=bounds.min
  const scale=Math.max(.5,(bounds.max.x-lo.x)/512,(bounds.max.z-lo.z)/512)
  const w=Math.ceil((bounds.max.x-lo.x)/scale)+2,h=Math.ceil((bounds.max.z-lo.z)/scale)+2
  const d=new Uint8Array(w*h)
  const at=(v,min)=>Math.round((v-min)/scale)+1
  for(const b of cells){
    for(let j=at(b.min.z,lo.z);j<at(b.max.z,lo.z);j++)
      d.fill(255,j*w+at(b.min.x,lo.x),j*w+at(b.max.x,lo.x))
  }
  for(let step=0;step<10;step++){
    const copy=d.slice()
    for(let i=w;i<d.length-w;i++)if(d[i])d[i]=Math.min(255,24+Math.min(copy[i-1],copy[i+1],copy[i-w],copy[i+w]))
  }
  if(depthAt)for(let i=0;i<d.length;i++)if(d[i]){
    const depth=depthAt(lo.x+(i%w-.5)*scale,lo.z+(Math.floor(i/w)-.5)*scale)
    if(!Number.isFinite(depth)||depth<0)throw Error('Expected nonnegative lake depth')
    d[i]=Math.min(255,Math.round(depth*51))
  }
  const tex=new T.DataTexture(d,w,h,T.RedFormat,T.UnsignedByteType)
  tex.magFilter=tex.minFilter=T.LinearFilter
  tex.needsUpdate=true
  return {tex,rect:new T.Vector4(lo.x-scale,lo.z-scale,w*scale,h*scale),estimated:!depthAt}
}

function sp2Water(T,{water,surface,atlas}){
  const {waves:w,caustics:c,particle_concentrations:p}=water
  if(!surface?.isColor || !(c.frame_length>0) || !(w.octaves>=1 && w.octaves<=16))
    throw Error('Invalid Actions & Stuff water settings')
  const pixels=Uint8Array.from(atob(atlas),ch=>ch.charCodeAt(0))
  if(pixels.length!==64*64*32)throw Error('Expected a 32-frame SP2 caustic atlas')
  const tex=new T.DataTexture(pixels,64,2048,T.RedFormat,T.UnsignedByteType)
  tex.magFilter=tex.minFilter=T.LinearFilter
  tex.needsUpdate=true
  return {
    kCausticAtlas:{value:tex},kSurface:{value:surface},
    kCaustic:{value:new T.Vector3(c.scale,1/c.frame_length,c.enabled?c.power:0)},
    kWave:{value:new T.Vector4(w.frequency,w.speed,w.enabled?w.depth:0,w.shape)},
    kScale:{value:new T.Vector4(w.frequency_scaling,w.speed_scaling,w.pull,w.mix)},
    kBands:{value:new T.Vector3(w.octaves,w.direction_increment,w.sampleWidth)},
    kParticles:{value:new T.Vector3(p.chlorophyll,p.suspended_sediment,p.cdom)}
  }
}

export function lakeOptics(T,{renderer,scene,water,height,depthAt,environment=null}){
  const {tex,rect,estimated}=bathymetry(T,scene,water,height,depthAt)
  const mirror=new T.PerspectiveCamera(),normal=new T.Vector3(0,1,0)
  const projection=new T.Matrix4(),view=new T.Vector3(),viewport=new T.Vector2()
  const buffer=new T.WebGLRenderTarget(1,1,{type:T.HalfFloatType})
  const active={value:false}
  const uniforms={kBed:{value:tex},kRect:{value:rect},kLake:{value:buffer.texture},
    kProjection:{value:projection},kHeight:{value:height},kActive:active}
  if(environment)Object.assign(uniforms,sp2Water(T,environment))
  function reflect(camera){
    active.value=false
    camera.getWorldPosition(mirror.position)
    if(mirror.position.y<=height+.01)return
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
    projection.multiplyMatrices(mirror.projectionMatrix,mirror.matrixWorldInverse)
    renderer.getDrawingBufferSize(viewport)
    const scale=Math.min(.6,1080/Math.max(viewport.x,viewport.y))
    buffer.setSize(Math.max(1,Math.round(viewport.x*scale)),Math.max(1,Math.round(viewport.y*scale)))
    const target=renderer.getRenderTarget(),clip=renderer.clippingPlanes
    const was=water.map(m=>m.visible)
    try{
      for(const m of water)m.visible=false
      renderer.clippingPlanes=[...clip,new T.Plane(normal,-height-.002)]
      renderer.setRenderTarget(buffer)
      renderer.clear()
      renderer.render(scene,mirror)
      active.value=true
    }finally{
      renderer.setRenderTarget(target)
      renderer.clippingPlanes=clip
      water.forEach((m,i)=>m.visible=was[i])
    }
  }
  return {uniforms,reflect,estimated,dispose(){tex.dispose();buffer.dispose();uniforms.kCausticAtlas?.value.dispose()}}
}

export const waterHeader=`
uniform sampler2D kLake,kBed;
uniform mat4 kProjection;
uniform float kHeight;
uniform vec4 kRect;
uniform bool kActive;
`
export const waterLight=`
if(abs(kWorld.y-kHeight)<.045 && kN.y>.6){
  vec3 eyeDir=normalize(cameraPosition-kWorld);
  vec2 pos=kWorld.xz;
  vec2 st=pos*vec2(1.3,2.9);
  vec2 a=sin(st+st.yx*.8+kTime*.94);
  vec2 b=sin(st.yx*2.4-2.1*a-kTime*1.52);
  vec2 ripple=.46*a+.31*b+.23*sin(8.*st+3.*b+kTime*2.);
  vec3 n=normalize(vec3(.065*ripple.x,1.,.054*ripple.y));
  vec3 ray=reflect(-eyeDir,n);
  vec3 sky=mix(vec3(.5,.8,1.),vec3(.055,.23,.48),max(0.,ray.y))*kDay;
  vec4 screen=kProjection*vec4(kWorld,1.);
  vec2 uv=.5+.5*screen.xy/max(screen.w,.001)+ripple*vec2(.006,.023);
  if(kActive && min(uv.x,uv.y)>0. && max(uv.x,uv.y)<1.)sky=texture2D(kLake,uv).rgb;
  float depth=texture2D(kBed,(pos+.16*ripple-kRect.xy)/kRect.zw).r*5.;
  float angle=max(0.,dot(n,eyeDir));
  float fresnel=.022+.90*pow(1.-angle,4.);
  vec3 transmission=exp(-depth*vec3(1.45,.52,.37)/max(.44,angle));
  float caustic=pow(max(.0,1.-abs(sin(st.x*3.+b.y+kTime)+sin(st.y*2.+a.x-kTime))),7.);
  vec3 bed=vec3(.39,.57,.38)*(.7+.72*caustic);
  vec3 column=mix(vec3(.006,.105,.138),bed,transmission)*kDay;
  vec3 liquid=column+.10*outgoingLight;
  float sparkle=pow(max(dot(kDir,ray),0.),460.);
  outgoingLight=mix(liquid,sky,fresnel)+kSun*sparkle*2.2;
}
`

// V3 only. Vary the optical normal, never the vertices or the collision surface.
export const combinedWaterHeader=waterHeader+`
uniform sampler2D kCausticAtlas;
uniform vec4 kWave,kScale;
uniform vec3 kBands,kSurface,kCaustic,kParticles;
vec2 kWaveSlope(vec2 p,float t,float footprint){
  vec2 slope=vec2(0.);
  float weight=1.,sum=0.,freq=kWave.x*3.6,speed=kWave.y;
  for(int i=0;i<16;i++){
    if(float(i)>=kBands.x)break;
    float theta=.76+float(i)*(2.39996+kBands.y);
    vec2 d=vec2(cos(theta),sin(theta));
    float phase=freq*dot(d,p)+speed*t+float(i)*4.31;
    float crest=exp(kWave.w*(sin(phase)-1.));
    float dd=crest*kWave.w*cos(phase);
    // Ease out frequencies near the pixel footprint to prevent distant sparkle crawl.
    float visibleBand=1.-smoothstep(1.,3.1,freq*footprint);
    slope+=weight*visibleBand*d*dd;
    sum+=weight;
    p-=d*(kScale.z*dd*weight/max(freq,.01));
    weight*=1.-kScale.w;
    freq*=kScale.x;
    speed*=kScale.y;
  }
  return slope*(kWave.z*1.62/max(sum,.001));
}
float kPoolLight(vec2 p,float t){
  float frame=mod(t*kCaustic.y,32.);
  vec2 cell=(fract(p*kCaustic.x)*63.+.5)/64.;
  vec2 uv0=vec2(cell.x,(cell.y+floor(frame))/32.);
  vec2 uv1=vec2(cell.x,(cell.y+mod(floor(frame)+1.,32.))/32.);
  return mix(texture2D(kCausticAtlas,uv0).r,texture2D(kCausticAtlas,uv1).r,fract(frame))*kCaustic.z;
}
`

export const combinedWaterLight=`
if(abs(kWorld.y-kHeight)<.045 && kN.y>.6){
  vec3 viewWater=normalize(cameraPosition-kWorld);
  vec2 pos=kWorld.xz;
  float footprint=max(length(dFdx(pos)),length(dFdy(pos)));
  vec2 slope=kWaveSlope(pos,kTime,max(kBands.z*.3,footprint));
  float depth=texture2D(kBed,(pos-slope*1.3-kRect.xy)/kRect.zw).r*5.;
  slope*=.45+.55*smoothstep(0.,.85,depth);
  vec3 n=normalize(vec3(-slope.x,1.,-slope.y));
  vec3 ray=reflect(-viewWater,n);
  float angle=clamp(dot(n,viewWater),.0,1.);
  float fresnel=.035+.92*pow(1.-angle,3.65);
  vec4 screen=kProjection*vec4(kWorld,1.);
  vec2 uv=.5+.5*screen.xy/max(screen.w,.001);
  // Taper only the distortion at the viewport boundary. A sky crossfade here
  // replaces the reflected bank with a bright strip as it reaches frame left.
  vec2 margin=max(vec2(0.),min(uv,1.-uv));
  vec2 delta=slope*vec2(.085,.205);
  uv-=clamp(delta,-.88*margin,.88*margin);
  vec3 reflection=mix(vec3(.55,.82,1.),kSurface,max(0.,ray.y))*kDay;
  if(kActive)reflection=texture2D(kLake,clamp(uv,0.,1.)).rgb;
  float path=depth/max(.46,angle);
  vec3 extinction=vec3(1.35,.47,.38)+kParticles.x*vec3(.45,.04,.21)
    +kParticles.y*.015+kParticles.z*vec3(.003,.045,.105);
  vec3 transmission=exp(-path*extinction);
  float caustic=kPoolLight(pos-depth*slope*2.,kTime)*(1.-smoothstep(.055,.25,footprint));
  vec3 bed=vec3(.43,.63,.44)*(.68+1.24*caustic);
  vec3 deep=mix(vec3(.002,.086,.115),kSurface*vec3(.06,.255,.21),.42);
  vec3 column=mix(deep,bed,transmission)*kDay;
  float sparkle=pow(clamp(dot(kDir,ray),0.,1.),380.);
  outgoingLight=mix(column+.065*outgoingLight,reflection,fresnel)+kSun*sparkle*1.55;
}
`

// Linear HDR film pass for Kreelux Three.js previews. Only the atmosphere and meter
// use history. The primary image always comes from the current animation sample.
const vertexShader=`varying vec2 uv0;
void main(){uv0=uv;gl_Position=vec4(position.xy,0.,1.);}`
const prelude=`varying vec2 uv0;
uniform sampler2D source;
const vec3 luma=vec3(.2126,.7152,.0722);
float Y(vec3 rgb){return max(0.,dot(rgb,luma));}
`
const scatter=`
uniform sampler2D zBuf, history;
uniform highp sampler3D grid;
uniform vec3 base,extent,eye,prevEye,key,lightDir;
uniform mat4 worldFromClip,prevVP;
uniform float day,seed,reuse,rays;
#ifdef SP2
uniform float mistGain,forwardGain;
uniform vec3 mistTint;
#endif
float hash(vec2 p){return fract(52.982*fract(dot(p,vec2(.06711056,.00583715)))+seed);}
void main(){
  float z=texture2D(zBuf,uv0).x;
  vec4 hit=worldFromClip*vec4(uv0*2.-1.,z*2.-1.,1.);
  vec3 end=hit.xyz/hit.w;
  vec3 dir=normalize(end-eye);
  float dist=min(length(end-eye),mix(26.,78.,day));
  vec3 sum=vec3(0.);
  float c=max(0.,dot(dir,lightDir));
  float phase=.042+.44*pow(c,8.)+1.28*pow(c,40.);
  float dither=hash(gl_FragCoord.xy);
  float stepLen=dist/14.;
  for(int i=0;i<14;i++){
    vec3 p=eye+dir*((float(i)+dither)*stepLen);
    vec3 q=(p-base)/extent;
    vec4 v=texture(grid,clamp(q,vec3(.001),vec3(.999)));
    float edge=smoothstep(0.,.06,min(min(min(q.x,q.y),q.z),min(min(1.-q.x,1.-q.y),1.-q.z)));
    float lit=mix(1.,v.a,edge);
    vec3 sun=key*day*phase*pow(lit,3.)*rays;
    vec3 dust=v.rgb*edge*mix(.42,.04,day);
    #ifdef SP2
      sun*=forwardGain;
      // Separate light scattered by a lantern from cool air lit by the opening.
      dust*=mix(.72,1.,day);
      #ifdef CLEAR_DISTANCE
        // Keep local light shafts inside the lit set. No uniform mist or
        // accumulating veil over distant geometry outside the voxel grid.
        sun*=edge*.12;
      #else
        dust+=mistTint*mistGain*mix(.28,.04,day)*(.25+.75*lit);
      #endif
    #endif
    sum+=(sun+dust)*exp(-.018*float(i)*stepLen);
  }
  vec3 col=sum*stepLen*mix(.013,.0045,day);
  vec3 anchor=eye+dir*dist;
  vec4 prev=prevVP*vec4(anchor,1.);
  vec2 xy=prev.xy/max(prev.w,.001)*.5+.5;
  if(reuse>.5 && prev.w>0. && min(xy.x,xy.y)>0. && max(xy.x,xy.y)<1.){
    vec4 old=texture2D(history,xy);
    float keep=1.-smoothstep(.06,.45,abs(old.a-length(anchor-prevEye)));
    col=mix(col,clamp(old.rgb,col*.60-.004,col*1.45+.004),.69*keep);
  }
  gl_FragColor=vec4(col,dist);
}`
const meter=`uniform sampler2D previous;
uniform float smoothing,day,baseEV;
void main(){
  float total=0.;
  for(int y=0;y<10;y++) for(int x=0;x<16;x++){
    vec2 uv=(vec2(float(x),float(y))+.5)/vec2(16.,10.);
    total+=log(.015+min(2.,Y(texture2D(source,uv).rgb)));
  }
  float avg=exp(total/160.);
  float gain=pow(mix(.070,.24,day)/max(.015,avg),.34);
  float goal=baseEV*clamp(gain,.74,1.48);
  float cur=mix(goal,texture2D(previous,vec2(.5)).r,smoothing);
  gl_FragColor=vec4(cur,avg,0.,1.);
}`
const blur=`uniform vec2 stepUV;
uniform float bright;
vec3 sampleLight(vec2 d){
  vec3 s=max(texture2D(source,uv0+stepUV*d).rgb,vec3(0.));
  float m=max(max(s.r,s.g),s.b);
  return min(s,vec3(10.))*mix(1.,smoothstep(.52,1.6,m),bright);
}
void main(){
  vec3 s=4.*sampleLight(vec2(0.));
  s+=sampleLight(vec2(-1.,-1.))+sampleLight(vec2(1.,-1.));
  s+=sampleLight(vec2(-1.,1.))+sampleLight(vec2(1.,1.));
  s+=sampleLight(vec2(1.6,0.))+sampleLight(vec2(-1.6,0.));
  s+=sampleLight(vec2(0.,1.6))+sampleLight(vec2(0.,-1.6));
  gl_FragColor=vec4(s/12.,1.);
}`
// A one-pixel meter for just the projected disc. Reject solid geometry even if
// it's emissive. Sample the actual HDR sky so clouds and dark lunar phases count.
const discMeter=`
uniform sampler2D zBuf;
uniform vec2 origin,span;
uniform float strength,moon;
void main(){
  float seen=0.;
  if(strength>0.){
    for(int i=0;i<121;i++){
      vec2 p=(vec2(float(i%11),float(i/11))-5.)/5.5;
      vec2 uv=origin+p*span;
      if(any(lessThanEqual(uv,vec2(0.)))||any(greaterThanEqual(uv,vec2(1.))))continue;
      if(texture2D(zBuf,uv).x<1.)continue;
      float lum=Y(texture2D(source,uv).rgb);
      seen+=smoothstep(mix(2.0,.16,moon),mix(9.,1.15,moon),lum);
    }
  }
  gl_FragColor=vec4(seen*(strength/121.),0.,0.,1.);
}`

// Downsample only the defocused background. Premultiply by its coverage so bilinear
// filtering cannot drag a sharp foreground silhouette into the blur.
const prepareFocus=`
uniform sampler2D depthMap;
uniform vec2 pixel,planes;
uniform vec3 focusLens;
void main(){
  vec4 sum=vec4(0.);
  for(int j=0;j<4;j++){
    vec2 at=uv0+(vec2(float(j%2),float(j/2))-.5)*pixel;
    float z=texture2D(depthMap,at).r;
    float invD=mix(1./planes.x,1./planes.y,z);
    float w=smoothstep(.5,1.5,focusLens.y*(focusLens.x-invD));
    sum+=w*vec4(texture2D(source,at).rgb,1.);
  }
  gl_FragColor=sum*.25;
}`

const finish=`uniform sampler2D shafts,exposure,b0,b1,b2,b3,b4;
uniform float bloom,day,sat,gammaOut;
#ifdef DISC_LENS
uniform sampler2D visibility;
uniform vec2 origin;
uniform float aspect,moon;
float aperture(vec2 p,float radius){
  float a=atan(p.y,p.x+.000001);
  float d=length(p)*cos(mod(a+.392699,.785398)-.392699)/radius;
  return (1.-smoothstep(.90,1.06,d))*(.32+.68*smoothstep(.6,.96,d));
}
vec3 lensLight(){
  float flux=texture2D(visibility,vec2(.5)).r;
  if(flux<.00001)return vec3(0.);
  vec2 scale=vec2(aspect,1.);
  vec2 p=(uv0-.5)*scale,s=(origin-.5)*scale,d=p-s;
  float radius=length(d);
  float a=atan(d.y,d.x+.000001);
  float spokes=pow(abs(cos(4.*a)),48.)*exp(-radius*13.);
  vec3 tint=mix(vec3(1.,.69,.33),vec3(.38,.63,1.),moon);
  vec3 veil=tint*(.38*exp(-radius*6.5)+.85*spokes+.085*exp(-abs(d.y)*300.-abs(d.x)*4.));
  vec3 ghosts=vec3(.20,.65,.94)*aperture(p+.52*s,.044)
             +vec3(.86,.34,.17)*aperture(p+.97*s,.092)
             +vec3(.26,.85,.59)*aperture(p+1.24*s,.019)
             +vec3(.96,.52,.16)*aperture(p-.40*s,.015);
  float halo=exp(-abs(length(p+.72*s)-.147)*125.);
  return flux*(veil+smoothstep(.04,.29,length(s))*(.17*ghosts+.052*halo*tint));
}
#endif
#ifdef SP2
uniform float midContrast,warmth;
uniform sampler2D depthMap;
uniform vec2 pixel,planes;
float eyeDepth(vec2 at){
  float z=texture2D(depthMap,at).r;
  return planes.x*planes.y/(planes.y-z*(planes.y-planes.x));
}
// Opposite taps cancel flat slopes. Exclude unrelated foreground silhouettes.
float contact(vec2 delta,float d){
  float a=d-eyeDepth(uv0+delta),b=d-eyeDepth(uv0-delta);
  return smoothstep(.009,.12,a+b)*(1.-smoothstep(.22,.76,max(abs(a),abs(b))));
}
vec3 hable(vec3 v){
  return (v*(.15*v+.05)+.004)/(v*(.15*v+.5)+.06)-.02/.3;
}
#ifdef FILM_QUALITY
// Inverse focus distance, projected opening and maximum background radius in pixels.
uniform vec3 focusLens;
uniform sampler2D backgroundMap;
vec3 backgroundFocus(vec3 center,float radius){
  if(radius<.5)return center;
  // Fixed disk in linear HDR. The pattern does not change between frames.
  vec4 sum=vec4(0.);
  vec2 axis=vec2(1.,0.);
  for(int i=0;i<32;i++){
    vec2 at=uv0+pixel*axis*radius*sqrt((float(i)+.5)/32.);
    sum+=texture2D(backgroundMap,at);
    axis=mat2(-.737369,.67549,-.67549,-.737369)*axis;
  }
  if(sum.a<.01)return center;
  return mix(center,sum.rgb/sum.a,smoothstep(.5,1.6,radius));
}
// Preserve luminance and hue while easing saturated highlights into the display gamut.
vec3 rollChroma(vec3 c){
  float y=clamp(Y(c),0.,1.);
  vec3 diff=c-y;
  float hi=max(max(diff.r,diff.g),diff.b)/max(1.-y,.001);
  float lo=-min(min(diff.r,diff.g),diff.b)/max(y,.001);
  float reach=max(hi,lo), excess=max(0.,reach-.80);
  return y+diff*((.80+.20*excess/(excess+.20))/max(.80,reach));
}
#endif
#endif
void main(){
  vec3 src=max(vec3(0.),texture2D(source,uv0).rgb);
  #ifdef SP2
    float d=eyeDepth(uv0);
    vec2 r=pixel*clamp(44./max(.1,d),1.5,9.);
    src*=1.-.070*(contact(vec2(r.x,0.),d)+contact(vec2(0.,r.y),d)+
                  contact(r*.72,d)+contact(vec2(r.x,-r.y)*.72,d));
    #ifdef FILM_QUALITY
      src=backgroundFocus(src,min(focusLens.z,focusLens.y*(focusLens.x-1./d)));
    #endif
  #endif
  vec3 glow=.16*texture2D(b0,uv0).rgb+.25*texture2D(b1,uv0).rgb+
   .26*texture2D(b2,uv0).rgb+.21*texture2D(b3,uv0).rgb+.12*texture2D(b4,uv0).rgb;
  vec3 c=src+texture2D(shafts,uv0).rgb+glow*bloom*mix(.33,.113,day);
  #ifdef DISC_LENS
    c+=lensLight();
  #endif
  c*=texture2D(exposure,vec2(.5)).r;
  vec2 q=uv0*(1.-uv0);
  c*=.76+.24*pow(max(.0,16.*q.x*q.y),.39);
  // Shoulder compression with a gentle hue-preserving contribution on saturated light.
  vec3 film=c*(2.51*c+.03)/(c*(2.43*c+.59)+.14);
  film=mix(film,clamp(c/(.42+Y(c)),0.,1.),.08);
  #ifdef SP2
    // Retain the HRR shoulder and blend in the SP2 Hable response.
    vec3 rolled=hable(c*5.)/hable(vec3(11.2));
    film=mix(film,rolled,mix(.32,.47,day));
    film*=vec3(1.+warmth*.14,1.,1.-warmth*.19);
    vec3 mid=clamp(film,0.,1.);
    film+=(midContrast-1.)*.57*mid*(1.-mid)*(2.*mid-.78);
  #endif
  film=mix(vec3(Y(film)),film,sat);
  #ifdef FILM_QUALITY
    film=rollChroma(film);
  #endif
  film=pow(clamp(film,0.,1.),vec3(1./gammaOut));
  gl_FragColor=vec4(film,1.);
  #include <colorspace_fragment>
}`

// The GLB records zoom as camera XY scale. Use the same world Y axis as three_handoff.key_zoom.
export function setFocusLens(lens,camera,size,focus){
  if(!focus)return lens.set(0,0,0)
  const m=camera.matrixWorld.elements
  const scale=Math.hypot(m[4],m[5],m[6])
  if(!(scale>0&&Number.isFinite(scale)))throw Error('Invalid focus camera scale')
  // Aperture is a diameter in metres. NDC spans two units over the buffer height.
  const projected=.25*focus.opening*size.y*Math.abs(camera.projectionMatrix.elements[5])/scale
  return lens.set(1/focus.distance,projected,.009*Math.min(size.x,size.y))
}

export function filmPass(T,renderer,field,settings,env=null,disc=null,lensStrength=1,filmQuality=false){
  const p=settings.packDefaults
  const size=new T.Vector2()
  const targets=[],materials=[]
  function target(depth=false){
    const rt=new T.WebGLRenderTarget(1,1,{type:T.HalfFloatType,depthBuffer:depth,
      depthTexture:depth?new T.DepthTexture(1,1,T.UnsignedIntType):null,
      samples:depth?Math.min(4,renderer.capabilities.maxSamples):0})
    targets.push(rt)
    return rt
  }
  const hdr=target(true),fog=[target(),target()],ev=[target(),target()]
  const levels=Array.from({length:5},()=>target())
  const visibility=disc&&disc.gain>0&&lensStrength>0?target():null
  const stage=new T.Scene(), lens=new T.OrthographicCamera(-1,1,1,-1,0,2)
  const quad=new T.Mesh(new T.PlaneGeometry(2,2),null)
  quad.frustumCulled=false
  stage.add(quad)
  function pass(code,values){
    const uniforms=Object.fromEntries(Object.entries(values).map(([key,value])=>[key,{value}]))
    const defines=env?{SP2:1}:{}
    if(env?.clearBlocks&&code===scatter)defines.CLEAR_DISTANCE=1
    if(visibility&&code===finish)defines.DISC_LENS=1
    if(env&&filmQuality&&code===finish)defines.FILM_QUALITY=1
    const mat=new T.ShaderMaterial({uniforms,defines,vertexShader,fragmentShader:prelude+code,
      depthTest:false,depthWrite:false,toneMapped:false})
    materials.push(mat)
    return (to,changes)=>{
      for(const key in changes)uniforms[key].value=changes[key]
      quad.material=mat
      renderer.setRenderTarget(to)
      renderer.render(stage,lens)
    }
  }
  const lastVP=new T.Matrix4(),worldFromClip=new T.Matrix4(),eye=new T.Vector3(),lastEye=eye.clone()
  const shafts=pass(scatter,{zBuf:hdr.depthTexture,grid:field.texture,base:field.origin,extent:field.extent,
    ...(env?{mistTint:env.fogColor,mistGain:env.volume,forwardGain:.64+Math.min(.8,env.mie*.046)}:{}),
    worldFromClip,prevVP:lastVP,eye,prevEye:lastEye,history:null,day:0,key:null,lightDir:null,seed:0,reuse:0,rays:+p.GODRAYS})
  const adapt=pass(meter,{source:hdr.texture,previous:null,day:0,baseEV:1,smoothing:0})
  const reduce=pass(blur,{source:null,stepUV:new T.Vector2(),bright:0})
  const pixel=new T.Vector2(),planes=new T.Vector2()
  const focusLens=filmQuality?new T.Vector3():null
  const background=filmQuality?target():null
  const prefilter=background?pass(prepareFocus,{source:hdr.texture,depthMap:hdr.depthTexture,pixel,planes,focusLens}):null
  const origin=new T.Vector2(),span=new T.Vector2(),clip=new T.Vector4()
  const moon=disc?.lunar?1:0
  const measure=visibility?pass(discMeter,{source:hdr.texture,zBuf:hdr.depthTexture,origin,span,moon,strength:0}):null
  const output=pass(finish,{source:hdr.texture,shafts:null,exposure:null,bloom:p.BLOOM_AMOUNT*(env ? .88 : 1),day:0,
    ...(visibility?{visibility:visibility.texture,origin,aspect:1,moon}:{}),
    ...(env?{warmth:env.warm,midContrast:env.contrast,depthMap:hdr.depthTexture,pixel,planes}:{}),
    ...(background?{focusLens,backgroundMap:background.texture}:{}),
    sat:env ? .36*p.SATURATION+.64*env.saturation : p.SATURATION,
    gammaOut:p.GAMMA,...Object.fromEntries(levels.map((v,i)=>['b'+i,v.texture]))})
  let index=0,last=-1
  const stepUV=new T.Vector2()
  return {
    render(scene,camera,{time,day,key,lightDir,exposure,cut=false,showDisc=false,focus=null}){
      const dst=renderer.getRenderTarget()
      renderer.getDrawingBufferSize(size)
      if(hdr.width!==size.x||hdr.height!==size.y){
        hdr.setSize(size.x,size.y)
        background?.setSize(Math.ceil(size.x/2),Math.ceil(size.y/2))
        fog.forEach(f=>f.setSize(Math.ceil(size.x/3),Math.ceil(size.y/3)))
        levels.forEach((f,i)=>f.setSize(Math.ceil(size.x/2**(1+i)),Math.ceil(size.y/2**(1+i))))
        last=-1
      }
      const dt=time-last, use=last>=0 && dt>0 && dt<.2 && !cut
      try{
        renderer.setRenderTarget(hdr)
        renderer.clear()
        renderer.render(scene,camera)
        if(measure){
          // Directional source at infinity. Translation must never shift a lens ghost.
          clip.set(lightDir.x,lightDir.y,lightDir.z,0)
            .applyMatrix4(camera.matrixWorldInverse).applyMatrix4(camera.projectionMatrix)
          const invW=.5/Math.max(clip.w,.001)
          origin.set(.5+clip.x*invW,.5+clip.y*invW)
          const m=camera.projectionMatrix.elements
          span.set(m[0],m[5]).multiplyScalar(invW*disc.halfWidth)
          const edge=Math.min(origin.x,1-origin.x,origin.y,1-origin.y)
          const fade=T.MathUtils.smoothstep(edge,0,.064)
          const strength=showDisc&&clip.w>0 ? fade*lensStrength*disc.gain*(moon ? .24 : 1) : 0
          measure(visibility,{strength})
        }
        camera.getWorldPosition(eye)
        worldFromClip.multiplyMatrices(camera.matrixWorld,camera.projectionMatrixInverse)
        shafts(fog[index],{key,lightDir,day,history:fog[1-index].texture,reuse:+use,
          seed:use?(time*14.832)%1:0,zBuf:hdr.depthTexture})
        adapt(ev[index],{day,previous:ev[1-index].texture,smoothing:use?Math.exp(-dt*2.2):0,
          baseEV:exposure*p.EXPOSURE})
        let source=hdr
        for(const next of levels){
          stepUV.set(1/source.width,1/source.height)
          reduce(next,{source:source.texture,stepUV,bright:+(source===hdr)})
          source=next
        }
        pixel.set(1/size.x,1/size.y)
        planes.set(camera.near,camera.far)
        if(focusLens){
          setFocusLens(focusLens,camera,size,focus)
          if(focus&&focusLens.x*focusLens.y>.5)prefilter(background,{})
        }
        output(dst,{day,shafts:fog[index].texture,exposure:ev[index].texture,
          ...(visibility?{aspect:size.x/size.y}:{})})
        lastVP.multiplyMatrices(camera.projectionMatrix,camera.matrixWorldInverse)
        lastEye.copy(eye)
        index=1-index
        last=time
      }finally{renderer.setRenderTarget(dst)}
    },
    dispose(){
      quad.geometry.dispose()
      for(const resource of [...materials,...targets])resource.dispose()
    }
  }
}

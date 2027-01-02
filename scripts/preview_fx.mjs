// Step 7. Non-destructive Three.js look for an authored scene or a loaded GLB.
// Supply Three and its Reflector from the same installation as the scene.
function check(ok,message){ if(!ok)throw Error(message) }
function bounded(value,min,max,field){
    check(Number.isFinite(value)&&value>=min&&value<=max,'Invalid '+field)
    return value
}

// Convert a freshly decoded, linear RGBA32F equirectangular map to half float.
// Clamp solar peaks before PMREM so a staged directional key stays dominant.
export function skyTexture(T,decoded,flipY=false){
    const {data,width,height}=decoded
    check(width===2*height && data instanceof Float32Array && data.length===4*width*height,
        'Use a 2:1 linear RGBA panorama')
    const half=new Uint16Array(data.length)
    for(let i=0;i<data.length;i++){
        const x=data[i]
        if(!Number.isFinite(x))throw Error('Invalid sky pixel')
        half[i]=T.DataUtils.toHalfFloat(Math.min(8,Math.max(0,x)))
    }
    const sky=new T.DataTexture(half,width,height,T.RGBAFormat,T.HalfFloatType)
    sky.colorSpace=T.LinearSRGBColorSpace
    sky.mapping=T.EquirectangularReflectionMapping
    sky.magFilter=sky.minFilter=T.LinearFilter
    sky.flipY=flipY
    sky.needsUpdate=true
    return sky
}

// Local, camera-dependent preview of an illuminated dust column in a box.
// The final EEVEE volume uses the actual lamp, blockers and medium.
function shaft(T,obj,density,tint){
    const geo=obj.geometry
    if(!geo.boundingBox)geo.computeBoundingBox()
    const bounds=geo.boundingBox, size=bounds.getSize(new T.Vector3())
    check(Math.min(...size.toArray())>0,'Volume requires a closed box with thickness')
    return new T.ShaderMaterial({
        uniforms:{low:{value:bounds.min.clone()},extent:{value:size},
            dye:{value:new T.Color(tint)},density:{value:density}},
        depthWrite:false, side:T.DoubleSide, transparent:true, forceSinglePass:true,
        blending:T.AdditiveBlending,
        vertexShader:`
          uniform vec3 low,extent;
          varying vec3 eye,point;
          void main(){
            eye=((inverse(modelMatrix)*vec4(cameraPosition,1.)).xyz-low)/extent;
            point=(position-low)/extent;
            gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
          }`,
        fragmentShader:`
          uniform vec3 extent,dye;
          uniform mat4 modelMatrix;
          uniform float density;
          varying vec3 eye,point;
          void main(){
            bool insideBox=all(greaterThanEqual(eye,vec3(0.)))&&all(lessThanEqual(eye,vec3(1.)));
            if(gl_FrontFacing==insideBox)discard;
            vec3 dir=normalize(point-eye);
            vec3 p=insideBox?eye:clamp(point,0.,1.);
            vec3 ends=(step(vec3(0.),dir)-p)/(dir+mix(vec3(-1e-6),vec3(1e-6),step(vec3(0.),dir)));
            vec3 stepRay=dir*min(min(ends.x,ends.y),ends.z)/16.;
            float tau=0.;
            for(int j=0;j<16;j++){
              vec3 q=p+stepRay*(float(j)+.5);
              float radius=length(q.xz-.5);
              tau+=(1.-smoothstep(.08,.5,radius))*smoothstep(0.,.08,min(q.y,1.-q.y));
            }
            float distanceStep=length(mat3(modelMatrix)*(extent*stepRay));
            gl_FragColor=vec4(dye,1.-exp(-density*distanceStep*tau));
            #include <tonemapping_fragment>
            #include <colorspace_fragment>
          }`
    })
}

// Keep PBR maps and add a directional backlight estimate for explicitly named
// translucent props only. Native subsurface scattering is applied in Blender.
function translucent(T,source,weight){
    check(source.isMeshStandardMaterial && source.onBeforeCompile===T.Material.prototype.onBeforeCompile,
        'Select a standard material without a custom shader for the scattering preview')
    const mat=source.clone()
    mat.customProgramCacheKey=()=> 'kreelux-backlight-v1'
    mat.onBeforeCompile=shader=>{
        shader.uniforms.kTranslucency={value:weight}
        shader.fragmentShader='uniform float kTranslucency;\n'+shader.fragmentShader.replace(
            '#include <lights_fragment_end>',`#include <lights_fragment_end>
            #if NUM_DIR_LIGHTS > 0
              float behind=max(0.,-dot(normal,directionalLights[0].direction));
              reflectedLight.indirectDiffuse+=diffuseColor.rgb*directionalLights[0].color*behind*kTranslucency*.35;
            #endif`)
    }
    return mat
}

export function previewFX(T,{scene,renderer,resolve,settings,sky,Reflector}){
    const {visibleSky=false,strength=.35,rotation=0,exposure=0,softness=2,
           subsurface=[],volumes=[],mirror}=settings
    check(typeof visibleSky==='boolean' && (!visibleSky||sky),'Visible sky requires an HDRI')
    bounded(strength,0,4,'HDRI strength')
    bounded(rotation,-2*Math.PI,2*Math.PI,'HDRI rotation')
    bounded(exposure,-4,4,'exposure')
    bounded(softness,0,8,'soft shadow radius')
    const saved=[],used=new Set()
    function set(target,key,value){
        const prev=target[key]
        saved.push(()=>{target[key]=prev})
        target[key]=value
    }
    function mesh(name){
        const obj=resolve(name)
        check(obj?.isMesh&&!obj.isInstancedMesh&&!obj.isSkinnedMesh&&!Array.isArray(obj.material)
            &&!used.has(obj),'Choose one distinct single-material mesh for each effect: '+name)
        used.add(obj)
        return obj
    }
    function dispose(){while(saved.length)saved.pop()()}
    function shadowType(type){
        renderer.shadowMap.type=type
        // r180 bakes the filter into the program. Recompile each shared
        // material once when a running preview enters or leaves this look.
        const touched=new Set()
        scene.traverse(o=>{
            if(o.isMesh)for(const m of [].concat(o.material))touched.add(m)
        })
        for(const m of touched)m.needsUpdate=true
    }
    try{
        if(sky){
            set(scene,'environment',sky)
            set(scene,'environmentIntensity',strength)
            set(scene.environmentRotation,'y',rotation)
            if(visibleSky){
                set(scene,'background',sky)
                set(scene,'backgroundIntensity',strength)
                set(scene.backgroundRotation,'y',rotation)
            }
        }
        set(renderer,'toneMappingExposure',renderer.toneMappingExposure*2**exposure)
        if(softness>0){
            // PCFSoftShadowMap ignores radius. PCFShadowMap supports variable taps.
            const before=renderer.shadowMap.type
            if(before!==T.PCFShadowMap){
                saved.push(()=>shadowType(before))
                shadowType(T.PCFShadowMap)
            }
            scene.traverse(o=>{if(o.isLight&&o.castShadow&&o.shadow)set(o.shadow,'radius',softness)})
        }
        for(const [name,weight] of subsurface){
            const obj=mesh(name)
            const mat=translucent(T,obj.material,bounded(weight,0,1,'subsurface weight'))
            saved.push(()=>mat.dispose())
            set(obj,'material',mat)
        }
        for(const [name,density,tint=0xffe4ba] of volumes){
            const obj=mesh(name)
            const mat=shaft(T,obj,bounded(density,0,1,'volume density'),tint)
            saved.push(()=>mat.dispose())
            set(obj,'material',mat)
            set(obj,'castShadow',false)
        }
        if(mirror){
            const obj=mesh(mirror)
            const m=new Reflector(obj.geometry,{textureWidth:1024,textureHeight:1024,
                clipBias:.002,color:0xbcbcbc,multisample:0})
            saved.push(()=>{obj.remove(m);m.dispose()})
            // Keep the real node, transforms, children and motion witnesses.
            const invisible=new T.MeshBasicMaterial({visible:false})
            saved.push(()=>invisible.dispose())
            set(obj,'material',invisible)
            obj.add(m)
        }
        return {dispose}
    }catch(error){dispose();throw error}
}

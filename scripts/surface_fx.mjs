// Three.js production helpers. Work in linear data space, metres and seconds.
function stream(seed){
  if(!Number.isSafeInteger(seed))throw Error('Expected an integer seed')
  let x=seed>>>0
  return ()=>((x=(Math.imul(1664525,x)+1013904223)>>>0)/4294967296)
}
const saturate=x=>Math.min(1,Math.max(0,x))
const smooth=x=>x*x*(3-2*x)

// Interpolate a periodic lattice at each octave. Wrapping the finite differences
// as well as the noise keeps the tangent normals continuous across UV seams.
function heightField(random,size){
  const h=new Float32Array(size*size)
  let weight=1,total=0
  for(let cells=4;cells<=Math.min(size/2,64);cells*=2){
    const grid=Float32Array.from({length:cells*cells},random)
    for(let y=0;y<size;y++){
      const fy=y*cells/size,j=Math.floor(fy),v=smooth(fy-j)
      const top=j*cells,bottom=((j+1)%cells)*cells
      for(let x=0;x<size;x++){
        const fx=x*cells/size,i=Math.floor(fx),u=smooth(fx-i),next=(i+1)%cells
        const a=grid[top+i]*(1-u)+grid[top+next]*u
        const b=grid[bottom+i]*(1-u)+grid[bottom+next]*u
        h[y*size+x]+=weight*(a*(1-v)+b*v)
      }
    }
    total+=weight
    weight*=.59
  }
  return (x,y)=>h[(y+size)%size*size+(x+size)%size]/total
}

// Explicit opt-in on a selected environment/prop material with UV0. Keep the
// original on any shared cast mesh. Apply before lighting installs shader hooks.
export function surfaceDetail(T,original,{seed=1,size=128,strength=.45,
    roughness=original?.roughness,occlusion=.36,repeat=[1,1]}={}){
  if(!original?.isMeshStandardMaterial)throw Error('Select a standard or physical material')
  if(!Number.isInteger(size)||size<16||size>1024||!Array.isArray(repeat)||repeat.length!==2||
     !repeat.every(v=>Number.isFinite(v)&&v>0)||![roughness,occlusion].every(v=>Number.isFinite(v)&&v>=0&&v<=1)||
     !Number.isFinite(strength)||strength<0||strength>4)throw Error('Invalid detail tile or surface settings')
  const random=stream(seed)
  const mat=original.clone()
  mat.onBeforeCompile=original.onBeforeCompile
  mat.customProgramCacheKey=original.customProgramCacheKey
  const normal=!mat.normalMap&&!mat.bumpMap&&strength>0
  const ambient=!mat.aoMap&&occlusion>0
  // glTF uses one packed metallic-roughness texture and a shared UV transform.
  // Preserve the pair together when a source artist authored either channel.
  const rough=!mat.roughnessMap&&!mat.metalnessMap
  if(!normal&&!ambient&&!rough)return mat
  const at=heightField(random,size)
  const normals=normal?new Uint8Array(size*size*4):null
  const packed=ambient||rough?new Uint8Array(size*size*4):null
  const slope=strength*size/12,r=Math.max(2,Math.round(size/24))
  for(let y=0;y<size;y++)for(let x=0;x<size;x++){
    const i=4*(y*size+x)
    if(normals){
      const nx=(at(x-1,y)-at(x+1,y))*slope,ny=(at(x,y-1)-at(x,y+1))*slope
      const scale=127.5/Math.hypot(nx,ny,1)
      normals[i]=Math.round(127.5+nx*scale)
      normals[i+1]=Math.round(127.5+ny*scale)
      normals[i+2]=Math.round(127.5+scale)
      normals[i+3]=255
    }
    if(packed){
      const h=at(x,y)
      // Cavity AO on the material only. Geometry contact shadows stay separate.
      const rim=.25*(at(x-r,y)+at(x+r,y)+at(x,y-r)+at(x,y+r))
      packed[i]=Math.round(255*(1-occlusion*saturate((rim-h)*7)))
      packed[i+1]=Math.round(255*(.68+.32*h))
      packed[i+2]=packed[i+3]=255
    }
  }
  function texture(data,name){
    const map=new T.DataTexture(data,size,size,T.RGBAFormat,T.UnsignedByteType)
    map.name=name
    map.colorSpace=T.NoColorSpace
    map.wrapS=map.wrapT=T.RepeatWrapping
    map.repeat.set(...repeat)
    map.generateMipmaps=true
    map.minFilter=T.LinearMipmapLinearFilter
    map.magFilter=T.LinearFilter
    map.needsUpdate=true
    return map
  }
  if(normals)mat.normalMap=texture(normals,'KreeluxNormal')
  if(packed){
    const orm=texture(packed,'KreeluxORM')
    if(ambient)mat.aoMap=orm
    if(rough){
      mat.roughness=roughness
      mat.roughnessMap=mat.metalnessMap=orm
    }
  }
  return mat
}

// Y-up, local ballistic motion. Sample from absolute time before baking each
// particle's position and scale into standard vector tracks for GLB transfer.
export function meshParticles(T,{name='Dust',count=24,seed=1,color=0xffdc9a,origin=[0,0,0],
    spread=[1,.1,1],velocity=[0,1,0],jitter=[.25,.4,.25],gravity=-.2,lifetime=2,radius=.025}={}){
  const random=stream(seed)
  if(typeof name!=='string'||!/^[-A-Za-z0-9_]{1,50}$/.test(name)||!Number.isInteger(count)||count<1||count>256||
     ![origin,spread,velocity,jitter].every(a=>Array.isArray(a)&&a.length===3&&a.every(Number.isFinite))||
     [...spread,...jitter].some(v=>v<0)||!Number.isFinite(gravity)||
     ![lifetime,radius].every(v=>Number.isFinite(v)&&v>0))throw Error('Invalid particle settings')
  const group=new T.Group()
  group.name=name
  const geometry=new T.OctahedronGeometry(radius)
  const material=new T.MeshStandardMaterial({color,roughness:.8})
  const vector=(base,range)=>new T.Vector3(...base.map((x,i)=>x+(2*random()-1)*range[i]))
  const particles=Array.from({length:count},(_,i)=>{
    const mesh=new T.Mesh(geometry,material)
    mesh.name=name+'_'+String(i).padStart(3,'0')
    mesh.userData.kreeluxParticle=true
    mesh.userData.voxel=false
    group.add(mesh)
    return {mesh,p:vector(origin,spread),v:vector(velocity,jitter),phase:random(),size:.55+.45*random()}
  })
  function sample(seconds){
    if(!Number.isFinite(seconds))throw Error('Invalid particle sample time')
    for(const {mesh,p,v,phase,size} of particles){
      const cycles=seconds/lifetime+phase,u=cycles-Math.floor(cycles),age=u*lifetime
      mesh.position.copy(p).addScaledVector(v,age)
      mesh.position.y+=.5*gravity*age*age
      // Ease to a subpixel size on both sides of the cycle boundary. Positive
      // scales avoid singular matrices and hidden-object switches at export.
      mesh.scale.setScalar(.0001+size*smooth(saturate((Math.min(u,1-u)-.04)*6)))
    }
  }
  sample(0)
  return {group,controls:particles.map(({mesh})=>mesh.name),sample,dispose(){
    group.removeFromParent()
    geometry.dispose()
    material.dispose()
  }}
}

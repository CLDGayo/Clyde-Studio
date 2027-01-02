// Kreelux static block GI. RGB = indirect diffuse irradiance plus berry proxy emission.
// A = sky access. Rebuild on terrain edits. Pass moving light cues to update() before drawing.
const palette = [
  [/leaves|moss|grass_block/, [.24,.47,.095]],
  [/log|dirt|barrel|crafting|grass_path/, [.34,.19,.085]],
  [/plank|hay|chest|wood/, [.56,.32,.12]],
  [/sand|snow|wool/, [.73,.69,.56]],
  [/deepslate|basalt|obsidian/, [.17,.18,.22]],
  [/stone|brick|ore|rock|andesite|gravel|clay|target|calcite/, [.46,.45,.44]]
]
const axes = [[1,0,0],[-1,0,0],[0,1,0],[0,-1,0],[0,0,1],[0,0,-1]]
const clamp = (n,max) => Math.max(0, Math.min(max,n))

export function voxelField(T,{scene,sun,lamps=[],center=[0,4,0],size=[40,20,40],cell=.5}){
  if(!(cell>0) || !Number.isFinite(cell) || size.length!==3 || center.length!==3 ||
     !center.every(Number.isFinite) || !size.every(v=>Number.isFinite(v)&&v>0)) throw Error('Invalid voxel bounds')
  const [nx,ny,nz]=size.map(v=>Math.ceil(v/cell))
  const xy=nx*ny, count=xy*nz
  if(count>2000000 || Math.max(nx,ny,nz)>256) throw Error('Increase cell size or tighten the voxel volume')
  const extent=new T.Vector3(nx,ny,nz).multiplyScalar(cell)
  const origin=new T.Vector3(...center).addScaledVector(extent,-.5)
  const index=(x,y,z)=>x+y*nx+z*xy
  const dirs=[1,-1,nx,-nx,xy,-xy]
  const solid=new Uint8Array(count),albedo=new Float32Array(3*count)
  const boxes=new T.Box3(), matrix=new T.Matrix4(), tint=new T.Color(), unit=new T.Color()
  scene.updateMatrixWorld(true)
  scene.traverseVisible(obj=>{
    if(!obj.isMesh || obj.userData.voxel===false)return
    const name=obj.name.toLowerCase().split(' × ')[0]
    const proxy=palette.find(([test])=>test.test(name))?.[1]
    if(!obj.userData.voxel && (!proxy || (!obj.isInstancedMesh && !obj.geometry.isBoxGeometry && obj.geometry.type!=='BoxGeometry')))return
    const leaf=name.includes('leaves')
    if(!obj.geometry.boundingBox)obj.geometry.computeBoundingBox()
    for(let j=0;j<(obj.isInstancedMesh?obj.count:1);j++){
      if(obj.isInstancedMesh){
        obj.getMatrixAt(j,matrix)
        matrix.premultiply(obj.matrixWorld)
      }else matrix.copy(obj.matrixWorld)
      boxes.copy(obj.geometry.boundingBox).applyMatrix4(matrix)
      const min=boxes.min.sub(origin).divideScalar(cell)
      const max=boxes.max.sub(origin).divideScalar(cell)
      const lo=v=>Math.max(0,Math.ceil(v-.50001))
      const x0=lo(min.x),y0=lo(min.y),z0=lo(min.z)
      const x1=Math.min(nx,lo(max.x)),y1=Math.min(ny,lo(max.y)),z1=Math.min(nz,lo(max.z))
      if(x0>=x1 || y0>=y1 || z0>=z1)continue
      tint.copy(obj.material?.color || unit)
      if(obj.instanceColor){obj.getColorAt(j,unit);tint.multiply(unit);unit.set(0xffffff)}
      if(proxy)tint.multiply(new T.Color(...proxy))
      for(let z=z0;z<z1;z++)for(let y=y0;y<y1;y++)for(let x=x0;x<x1;x++){
        const i=index(x,y,z)
        if(leaf && solid[i]===1)continue
        solid[i]=leaf?2:1
        tint.toArray(albedo,i*3)
      }
    }
  })
  // Traverse exact grid boundaries, starting at a receiver cell center. Foliage transmits.
  function trace(x,y,z,dx,dy,dz){
    const sx=Math.sign(dx),sy=Math.sign(dy),sz=Math.sign(dz)
    const ix=1/Math.abs(dx),iy=1/Math.abs(dy),iz=1/Math.abs(dz)
    let tx=.5*ix,ty=.5*iy,tz=.5*iz,visibility=1
    while(true){
      const t=Math.min(tx,ty,tz)
      if(t>=1)return visibility
      if(tx===t){x+=sx;tx+=ix}
      if(ty===t){y+=sy;ty+=iy}
      if(tz===t){z+=sz;tz+=iz}
      if(x<0||x>=nx||y<0||y>=ny||z<0||z>=nz)return visibility
      const hit=solid[index(x,y,z)]
      if(hit===1)return 0
      if(hit===2)visibility*=.74
    }
  }
  // Broad hemispherical sky visibility, blurred into openings without crossing walls.
  let sky=new Float32Array(count),next=new Float32Array(count)
  for(let z=0;z<nz;z++)for(let x=0;x<nx;x++){
    let open=1
    for(let y=ny-1;y>=0;y--){
      const i=index(x,y,z)
      if(solid[i]===1)open=0
      else if(solid[i]===2)open*=.74
      sky[i]=open
    }
  }
  for(let pass=0;pass<5;pass++){
    next.set(sky)
    for(let z=1;z<nz-1;z++)for(let y=1;y<ny-1;y++)for(let x=1;x<nx-1;x++){
      const i=index(x,y,z)
      if(solid[i]===1)continue
      next[i]=.36*sky[i]+.24*sky[i+nx]+.10*(sky[i-1]+sky[i+1]+sky[i-xy]+sky[i+xy])
    }
    ;[next,sky]=[sky,next]
  }
  const volume=new Uint16Array(count*4),energy=new Float64Array(count*3)
  const half=T.DataUtils.toHalfFloat
  for(let i=0;i<count;i++)volume[i*4+3]=half(sky[i])
  const texture=new T.Data3DTexture(volume,nx,ny,nz)
  texture.type=T.HalfFloatType
  texture.format=T.RGBAFormat
  texture.minFilter=texture.magFilter=T.LinearFilter
  texture.needsUpdate=true

  // Solve a compact field per light. Seed lit faces, then diffuse through six connected
  // open neighbors. Retain the solution while its position/direction is unchanged.
  function solve(pos,solar,berry,range){
    const r=range/cell+2
    const lo=(v,n)=>solar?0:clamp(Math.floor(v-r),n)
    const hi=(v,n)=>solar?n:clamp(Math.ceil(v+r),n)
    const x0=lo(pos.x,nx),y0=lo(pos.y,ny),z0=lo(pos.z,nz)
    const x1=hi(pos.x,nx),y1=hi(pos.y,ny),z1=hi(pos.z,nz)
    const w=x1-x0,h=y1-y0,d=z1-z0,l=w*h*d
    const field=new Float32Array(3*l)
    let a=new Float32Array(3*l),b=new Float32Array(3*l)
    const steps=[3,-3,w*3,-w*3,w*h*3,-w*h*3]
    const edge=new Uint8Array(l)
    let k=0
    for(let z=z0;z<z1;z++)for(let y=y0;y<y1;y++)for(let x=x0;x<x1;x++,k++){
      const i=index(x,y,z)
      if(solid[i]===1)continue
      const mask=(x<x1-1?1:0)|(x>x0?2:0)|(y<y1-1?4:0)|(y>y0?8:0)|(z<z1-1?16:0)|(z>z0?32:0)
      edge[k]=mask
      const dx=solar?pos.x:pos.x-x-.5,dy=solar?pos.y:pos.y-y-.5,dz=solar?pos.z:pos.z-z-.5
      const len=solar?1:Math.sqrt(dx*dx+dy*dy+dz*dz)
      const distance=len*cell
      if(!solar && distance>=range)continue
      const p=3*k
      for(let f=0;f<6;f++){
        if(!(mask & 1<<f))continue
        const j=i+dirs[f]
        if(!solid[j])continue
        const axis=axes[f]
        const cosine=-(axis[0]*dx+axis[1]*dy+axis[2]*dz)/Math.max(.25,len)
        if(cosine<=0)continue
        const factor=cosine*(solid[j]===2?.22:1)
        for(let c=0;c<3;c++)a[p+c]+=albedo[j*3+c]*factor
      }
      if(!berry && !(a[p]+a[p+1]+a[p+2]))continue
      const scale=solar?512:1
      const visible=trace(x,y,z,dx*scale,dy*scale,dz*scale)
      const power=solar?visible:visible*(1-(distance/range)**4)**2/(distance*distance+.28)
      for(let c=0;c<3;c++){
        a[p+c]*=power
        if(berry)field[p+c]=.65*power
      }
    }
    for(let pass=1;pass<=9;pass++){
      b.fill(0)
      for(let j=0;j<l;j++){
        const mask=edge[j],p=j*3
        if(!mask || !(a[p]+a[p+1]+a[p+2]))continue
        const red=a[p]*.153,green=a[p+1]*.153,blue=a[p+2]*.153
        for(let f=0;f<6;f++){
          if(!(mask & 1<<f))continue
          const q=p+steps[f]
          if(!edge[q/3])continue
          b[q]+=red;b[q+1]+=green;b[q+2]+=blue
        }
      }
      if(pass===2||pass===5||pass===9){
        const gain=pass===2?.28:.4
        for(let j=0;j<field.length;j++)field[j]+=b[j]*gain
      }
      ;[a,b]=[b,a]
    }
    return {x0,y0,z0,x1,y1,z1,field}
  }

  function add({x0,y0,z0,x1,y1,z1,field},color){
    let p=0
    for(let z=z0;z<z1;z++)for(let y=y0;y<y1;y++)for(let x=x0;x<x1;x++){
      const i=index(x,y,z),j=i*3
      energy[j]+=field[p++]*color.r
      energy[j+1]+=field[p++]*color.g
      energy[j+2]+=field[p++]*color.b
      for(let c=0;c<3;c++)volume[i*4+c]=half(clamp(energy[j+c],128))
    }
  }
  const lights=lamps.map(({light,role})=>({light,berry:role==='berry'}))
  if(sun)lights.unshift({light:sun,solar:true})
  function update(){
    let changed=false
    for(const state of lights){
      const {light,solar,berry}=state
      const pos=light.getWorldPosition(new T.Vector3())
      if(solar)pos.sub(light.target.getWorldPosition(new T.Vector3())).normalize()
      else pos.sub(origin).divideScalar(cell)
      const range=solar?Infinity:Math.min(light.distance || (berry?4:7),10)
      let visible=light.visible
      for(let p=light.parent;visible && p;p=p.parent)visible=p.visible
      const color=light.color.clone().multiplyScalar(visible?light.intensity:0)
      const moved=!state.pos?.equals(pos) || state.range!==range
      if(!moved && state.color?.equals(color))continue
      if(moved){
        if(state.bake)add(state.bake,state.color.clone().multiplyScalar(-1))
        state.bake=solve(pos,solar,berry,range)
        state.pos=pos;state.range=range
      }
      add(state.bake,moved?color:color.clone().add(state.color.clone().multiplyScalar(-1)))
      state.color=color
      changed=true
    }
    if(changed)texture.needsUpdate=true
    return changed
  }
  update()
  return {texture,origin,extent,update,dispose(){texture.dispose();lights.length=0}}
}

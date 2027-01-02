// Weather and seasons for one place under one camera. Metres, seconds, Y up. Everything is a named mesh, so it
// goes through the GLB. build_sky.py holds the sky, sun and haze under the names in `sky`.
import {field,patch,randomStream,sceneryBatch} from './landscape.mjs'

// falls: what weather() drops. ground: dry, wet (wetMaterial and puddles) or white (snowCover). prop: one thing that
// changes with the weather. light: preview only, for lightLook: sky, sun, its strength and height, fill strength.
// air: metres where the haze starts and is full.
export const LOOKS={
  clear:{sky:'day',falls:null,ground:'dry',prop:'open',light:[0x8fc0ee,0xfff2e0,3.5,30,1.2],air:[80,900]},
  rain:{sky:'rain',falls:'rain',ground:'wet',prop:'open',light:[0x6f7c89,0xcfdcec,.6,55,1.3],air:[15,190]},
  storm:{sky:'storm',falls:'storm',ground:'wet',prop:'flipped',light:[0x48525e,0xb4c6dc,.45,50,.9],air:[10,130]},
  snow:{sky:'snow',falls:'snow',ground:'white',prop:'snowman',light:[0xbcc6d2,0xf2f4ff,1.1,25,1.9],air:[15,170]},
  sunset:{sky:'golden',falls:null,ground:'dry',prop:'folded',light:[0xe39a6c,0xff8a4a,3.2,5,.7],air:[60,600]},
}
// speed m/s, drift metres sideways for each metre down, sway metres, count in the picture, thick and long as shares of
// the distance (1/900 is about one dot of a 960-high picture).
const FALLS={
  rain:{speeds:[9],drift:[.07,.02],sway:0,count:170,thick:[.0010,.0017],long:[.03,.08],color:0xc9d2db,glow:.2},
  storm:{speeds:[12],drift:[.15,.03],sway:0,count:220,thick:[.0010,.0015],long:[.025,.065],color:0xc2ccd6,glow:.05},
  snow:{speeds:[.9,1.3],drift:[.12,.05],sway:.12,count:190,thick:[.0036,.0070],color:0xffffff,glow:.5},
}
const PARTS=4,NEAR=2.2,FAR=13,GONE=1e-4

// views: camera snapshots along the shot, each with the faces to keep clear: [x, y, z] or [x, y, z, radius]. Use a
// larger radius for a roof or an umbrella over somebody. The drops hang in a few parts that fall one behind the other,
// so controls stays short; a part goes back up while it is out of the picture and shrunk away.
export function weather(T,{look='rain',views=[],floor=0,seed=1,cubes=false,count,name='Weather_'+look}={}){
  const fall=FALLS[LOOKS[look]?.falls]
  count??=fall?.count
  if(!fall||!views.length||!views.every(v=>v.camera?.isPerspectiveCamera)||!Number.isFinite(floor)||
     !Number.isInteger(seed)||!(count>0&&count<=1000)||!/^[A-Za-z][-A-Za-z0-9_]*$/.test(name))
    throw Error('Weather needs a falling look (rain, storm, snow), camera snapshots, a floor, a whole seed, a count and a name')
  const random=randomStream(seed),within=([a,b])=>a+random()*(b-a)
  const [dx,dz]=fall.drift,point=new T.Vector3()
  const eyes=views.map(({camera,faces=[]})=>{
    camera.updateMatrixWorld()
    return {camera,faces,eye:camera.getWorldPosition(new T.Vector3())}
  })
  const at=({camera,eye},u,v,far)=>{
    const ray=new T.Vector3(u,v,.5).unproject(camera).sub(eye)
    return ray.multiplyScalar(far/ray.dot(camera.getWorldDirection(point))).add(eye)
  }
  const top=Math.max(floor+3,...eyes.flatMap(e=>[-1,1].flatMap(u=>[-1,1].map(v=>at(e,u,v,FAR).y))))
  const seen=(camera,p)=>{
    if(p.y<floor)return false
    point.copy(p).project(camera)
    return point.z<1&&Math.abs(point.x)<1&&Math.abs(point.y)<1
  }
  // A drop is one slanted line. Compare lines where they cross the level `top`.
  const line=p=>[p.x-dx*(top-p.y),p.z-dz*(top-p.y)]
  const hides=(x,z,{eye,faces})=>faces.some(([a,b,c,r=.5])=>{
    const [ex,ez]=line(eye),[hx,hz]=line({x:a,y:b,z:c}),lx=hx-ex,lz=hz-ez
    const k=Math.min(1,Math.max(0,((x-ex)*lx+(z-ez)*lz)/(lx*lx+lz*lz||1)))
    return Math.hypot(x-ex-k*lx,z-ez-k*lz)<r*k+fall.sway+.03
  })

  const group=new T.Group()
  group.name=name
  // Blended, so EEVEE leaves the drops out of its depth picture. Solid ones cut dark holes in distance_haze.
  const material=new T.MeshStandardMaterial({name,color:fall.color,roughness:.6,emissive:fall.color,emissiveIntensity:fall.glow,
    transparent:true,opacity:.9})
  const down=new T.Vector3(-dx,1,-dz).normalize()
  const lean=new T.Euler().setFromQuaternion(new T.Quaternion().setFromUnitVectors(new T.Vector3(0,1,0),down),'YXZ')
  const shape=cubes?new T.BoxGeometry():fall.long?new T.OctahedronGeometry(.5):new T.IcosahedronGeometry(.5)
  const trains=fall.speeds.map(speed=>{
    const spare=speed/20,tall=(top-floor+2*spare)/(PARTS-1)   // spare is over one frame of falling at 24 fps
    return {speed,spare,tall,loop:tall*PARTS,phase:random(),drops:[]}
  })
  // Add drops until every view holds `count` of them on average over the loop.
  const held=eyes.map(()=>0)
  for(let i=0;Math.min(...held)<count;i++){
    if(i>40000)throw Error('No room for the weather: move the faces, the floor or the camera')
    const view=eyes[held.indexOf(Math.min(...held))],far=NEAR+random()*(FAR-NEAR)
    const [x,z]=line(at(view,2*random()-1,2*random()-1,far))
    if(eyes.some(e=>hides(x,z,e)))continue
    const train=trains[i%trains.length],size=far*within(fall.thick)
    train.drops.push({x,z,y:random()*train.loop,size,long:fall.long?far*within(fall.long):size})
    const steps=24,p=new T.Vector3()
    for(let k=0;k<steps;k++){
      const y=floor+(k+.5)/steps*(top-floor)
      p.set(x+dx*(top-y),y,z+dz*(top-y))
      eyes.forEach(({camera},n)=>{if(seen(camera,p))held[n]+=(top-floor)/train.loop/steps})
    }
  }
  const parts=trains.flatMap((train,k)=>Array.from({length:PARTS},(_,i)=>{
    const {tall,spare}=train,batch=sceneryBatch(T,group,`${name}_${k}${i}`)
    const drops=train.drops.filter(d=>Math.floor(d.y/tall)===i).map(d=>{
      const y=d.y-i*tall
      return {...d,x:d.x-dx*(y+spare),y,z:d.z-dz*(y+spare)}
    })
    for(const d of drops)batch.place(shape,0xffffff,d.x,d.y,d.z,d.size,d.long,d.size,...(fall.long?[lean.x,lean.y,lean.z]:[0,0,0]))
    const node=batch.flush()
    node.geometry.deleteAttribute('color')
    node.material.dispose();node.material=material
    node.userData.kreeluxParticle=true;node.userData.voxel=false
    return {node,drops,train,i}
  }))
  shape.dispose()

  function sample(seconds){
    if(!Number.isFinite(seconds))throw Error('Invalid weather time')
    parts.forEach(({node,train:{speed,spare,tall,loop,phase},i},n)=>{
      const turns=(speed*seconds+i*tall)/loop+phase,fallen=(turns-Math.floor(turns))*loop
      const swing=2*Math.PI*(seconds/(3.1+.37*n)+n*.29)
      node.position.set(dx*fallen+fall.sway*Math.sin(swing),top+spare-fallen,dz*fallen+fall.sway*Math.cos(.8*swing))
      node.scale.setScalar(fallen<spare||fallen>loop-spare?GONE:1)
    })
  }
  sample(0)
  return {
    group,sample,controls:parts.map(p=>p.node.name),
    triangles:parts.reduce((n,p)=>n+p.node.geometry.index.count/3,0),
    // The drops inside the picture at that moment. What stands in front of them is not known here.
    inPicture(camera,seconds){
      sample(seconds)
      return parts.flatMap(({node,drops})=>node.scale.x<1?[]:drops.map(d=>new T.Vector3(d.x,d.y,d.z).add(node.position)))
        .filter(p=>seen(camera,p))
    },
  }
}

export function wetMaterial(material){
  const wet=material.clone()
  wet.name=(material.name||'Ground')+'Wet'
  wet.color.multiplyScalar(.4)
  wet.roughness=material.roughness*.42
  return wet
}

// A layer of snow on everything that faces up: ground, roofs, rocks, a hat. Made in the mesh's own space, so add it to
// the mesh. It thins out on slopes and closes down to the edge it lies on. cubes: flat, with hard edges.
export function snowCover(T,source,{depth=.1,seed=5,cubes=false}={}){
  if(source.isInstancedMesh)throw Error('Merge the InstancedMesh before it gets snow')
  if(!(depth>0))throw Error('Snow needs a depth in metres')
  source.updateWorldMatrix(true,false)
  const geo=source.geometry.clone().applyMatrix4(source.matrixWorld),pos=geo.attributes.position
  const index=geo.index?.array??Array.from({length:pos.count},(_,i)=>i)
  const noise=field(seed),spots=new Map(),points=[],up=[],slopes=[]
  const spot=p=>{
    const key=p.map(v=>Math.round(v*1e4)).join()
    if(!spots.has(key)){spots.set(key,points.length);points.push(p);up.push(new T.Vector3())}
    return spots.get(key)
  }
  const a=new T.Vector3(),b=new T.Vector3(),c=new T.Vector3()
  for(let i=0;i<index.length;i+=3){
    const corners=[0,1,2].map(k=>index[i+k])
    ;[a,b,c].forEach((v,k)=>v.fromBufferAttribute(pos,corners[k]))
    b.sub(a).cross(c.sub(a))
    if(!(b.y>.1*b.length()))continue             // a wall under an edge must not thin the snow on top of it
    const face=corners.map(k=>spot([pos.getX(k),pos.getY(k),pos.getZ(k)]))
    for(const k of face)up[k].add(b)
    slopes.push(face)
  }
  geo.dispose()
  // Cut each triangle where it gets too steep, so the snow ends in a clean line and not in teeth.
  const flat=up.map(v=>v.normalize().y-.6),faces=[]
  for(const face of slopes){
    const kept=face.flatMap((i,k)=>{
      const j=face[(k+1)%3],own=flat[i]>0?[i]:[]
      if(flat[i]>0===flat[j]>0)return own
      const s=flat[i]/(flat[i]-flat[j]),cut=spot(points[i].map((v,n)=>v+s*(points[j][n]-v)))
      flat[cut]??=0
      return [...own,cut]
    })
    for(let k=2;k<kept.length;k++)faces.push([kept[0],kept[k-1],kept[k]])
  }
  if(!faces.length)throw Error(`Nothing on ${source.name||'this mesh'} faces up`)
  const raised=points.map(([x,y,z],i)=>
    [x,y+depth*(cubes?1:Math.min(1,Math.max(.04,flat[i]/.25))*(.7+.6*noise(x*1.4,z*1.4))),z])
  const sides=new Set(faces.flatMap(([i,j,k])=>[[i,j],[j,k],[k,i]].map(e=>e.join())))
  const rim=[...sides].map(e=>e.split(',').map(Number)).filter(([i,j])=>!sides.has(j+','+i))
  const xyz=[...raised,...points].flat(),n=points.length,all=[...faces.flat(),...rim.flatMap(([i,j])=>[i,i+n,j,j,i+n,j+n])]
  let shell=new T.BufferGeometry()
  shell.setAttribute('position',new T.Float32BufferAttribute(xyz,3))
  shell.setIndex(all)
  if(cubes){
    shell=shell.toNonIndexed()
    shell.setIndex(Array.from({length:shell.attributes.position.count},(_,i)=>i))
  }
  shell.computeVertexNormals()
  shell.applyMatrix4(source.matrixWorld.clone().invert())
  const snow=new T.Mesh(shell,new T.MeshStandardMaterial({name:'SnowCover',color:0xeef3fa,roughness:.82}))
  snow.name=(source.name||'Ground')+'_Snow'
  snow.castShadow=snow.receiveShadow=true
  return snow
}

// Pools that mirror, lying on the ground like a film of water. spots: [x, z, radius]; height(x, z) is the ground.
export function puddles(T,{spots,height=()=>0,seed=3,name='Puddles'}){
  const noise=field(seed),batch=sceneryBatch(T,new T.Group(),name)
  for(const [x,z,r] of spots){
    const pool=patch(T,56,8,(u,v)=>{
      const c=Math.cos(2*Math.PI*u),s=Math.sin(2*Math.PI*u),k=v*r*(.6+.8*noise(9+x+1.7*c,9+z+1.7*s))
      return [x+1.25*k*c,height(x+1.25*k*c,z+.8*k*s)+.015,z+.8*k*s]
    })
    // Straight-up normals: the picture in the water stays calm where the ground under it is not.
    pool.attributes.normal.array.forEach((_,i,n)=>{n[i]=i%3===1?1:0})
    batch.place(pool,0x1b2228,0,0,0,1,1,1)
  }
  const pools=batch.flush()
  pools.material.roughness=.05
  pools.removeFromParent()
  return pools
}

// A beach umbrella with its foot at the origin: open, flipped by the wind, or folded.
export function umbrella(T,{state='open',colors=[0xf2b21c,0xf4efe4],name='Umbrella_'+state}={}){
  // [share of the way out, radius, height] from the middle to the edge
  const cut={open:[[0,2.12],[.38,2.08],[.72,1.94],[1,1.70]],flipped:[[0,1.96],[.34,2.04],[.66,2.26],[.84,2.56]],
    folded:[[.02,2.12],[.075,1.86],[.10,1.45],[.055,1.16]]}[state]
  if(!cut)throw Error('An umbrella is open, flipped or folded')
  const batch=sceneryBatch(T,new T.Group(),name,{side:T.DoubleSide,roughness:.7}),curve=new T.CatmullRomCurve3(cut.map(([r,y])=>new T.Vector3(r,y,0)))
  const rod=new T.CylinderGeometry(.5,.5,1,8),steel=0x4a4f57,q=new T.Quaternion(),e=new T.Euler(),v=new T.Vector3()
  const bar=(a,b,w,color)=>{
    v.subVectors(b,a);e.setFromQuaternion(q.setFromUnitVectors(new T.Vector3(0,1,0),v.clone().normalize()),'YXZ')
    batch.place(rod,color,(a.x+b.x)/2,(a.y+b.y)/2,(a.z+b.z)/2,w,v.length(),w,e.x,e.y,e.z)
  }
  const turn=(p,t)=>new T.Vector3(p.x*Math.cos(t),p.y,p.x*Math.sin(t))
  for(let i=0;i<8;i++){
    const t=i*Math.PI/4
    // The cloth hangs slack between two ribs, more so when the wind has it.
    const cloth=patch(T,8,10,(u,k)=>{
      const p=curve.getPoint(k),slack=Math.sin(u*Math.PI)*k*(state==='open'?.07:state==='flipped'?.13:.3)
      p.x*=1-slack;if(state!=='folded')p.y+=(state==='flipped'?-.5:-.35)*slack
      const o=turn(p,t+u*Math.PI/4);return [o.x,o.y,o.z]
    })
    batch.place(cloth,colors[i%colors.length],0,0,0,1,1,1)
    for(let k=0;k<6;k++){
      const [a,b]=[k/6,(k+1)/6].map(s=>{const p=curve.getPoint(s);p.y-=.012;return turn(p,t)})
      bar(a,b,.012,steel)
    }
  }
  bar(new T.Vector3(0,-.25,0),new T.Vector3(0,cut[0][1]+.1,0),.036,0xe9e4da)
  const tip=batch.flush()
  tip.removeFromParent();tip.castShadow=tip.receiveShadow=true
  return tip
}

export function snowman(T,{name='Snowman',scarf=0xc8322b}={}){
  const batch=sceneryBatch(T,new T.Group(),name,{roughness:.82}),white=0xeef3fa
  const round=new T.LatheGeometry(Array.from({length:13},(_,i)=>{
    const t=i/12*Math.PI,s=Math.sin(t),c=-Math.cos(t)
    return new T.Vector2(.5*s**.55,.5*Math.sign(c)*Math.abs(c)**.7)          // a ball with flat sides
  }),28)
  const ball=new T.SphereGeometry(.5,12,8),stick=new T.CylinderGeometry(.5,.7,1,6),cone=new T.ConeGeometry(.5,1,10)
  for(const [y,w,h] of [[.27,.86,.62],[.77,.66,.52],[1.19,.48,.42]])batch.place(round,white,0,y,0,w,h,w)
  for(const x of [-.095,.095])batch.place(ball,0x17181b,x,1.25,.222,.05,.05,.04)
  for(let i=-2;i<3;i++)batch.place(ball,0x17181b,i*.045,1.115+.012*i*i,.232,.028,.028,.02)
  batch.place(cone,0xf0761c,0,1.185,.32,.065,.2,.065,Math.PI/2)
  for(const y of [.66,.82])batch.place(ball,0x17181b,0,y,.33,.05,.05,.035)
  for(const s of [-1,1]){
    batch.place(stick,0x4b3323,s*.5,.94,.02,.028,.5,.028,0,0,-s*1.05)
    batch.place(stick,0x4b3323,s*.68,1.12,.02,.018,.17,.018,0,0,-s*.3)
  }
  batch.place(new T.TorusGeometry(.2,.05,8,24),scarf,0,1.005,0,1,1,1,Math.PI/2)
  batch.place(new T.BoxGeometry(),scarf,.12,.86,.31,.1,.28,.035,-.12,0,.08)
  const man=batch.flush()
  man.removeFromParent();man.castShadow=man.receiveShadow=true
  return man
}

// Several looks of one place in one shot. parts: {look: [objects that show only then]}; an object may be in several.
// start and each are seconds from the first frame of the take. Put start on a frame. Sample before baking, list controls
// in the take and add events(...) to its sidecar.
export function seasonRun({parts,start=0,each=.6}){
  const looks=Object.keys(parts),objects=[...new Set(Object.values(parts).flat())]
  if(looks.length<2||looks.some(l=>!LOOKS[l])||!objects.length||objects.some(o=>!o.name)||!(each>0))
    throw Error('A season run needs two or more looks and named objects')
  const twin=objects.find((o,i)=>objects.findIndex(p=>p.name===o.name)<i)
  if(twin)throw Error(`Two objects of the season run share the name ${twin.name}. Give each its own name`)
  const size=new Map(objects.map(o=>[o,o.scale.clone()]))
  const at=seconds=>looks[Math.min(looks.length-1,Math.max(0,Math.floor((seconds-start)/each+1e-6)))]
  return {
    at,controls:objects.map(o=>o.name),
    sample(seconds){
      const now=parts[at(seconds)]
      for(const o of objects)now.includes(o)?o.scale.copy(size.get(o)):o.scale.setScalar(0)
    },
    events(first,last,fps){
      const end=(last-first)/fps,final=looks.at(-1)
      if(at(end)!==final)
        throw Error(`The look ${final} comes at ${(start+(looks.length-1)*each).toFixed(2)} s, but the take ends at ${end.toFixed(2)} s. `+
          'Start earlier or make the take longer. start and each are seconds from the first frame of the take, not frames of the film')
      const rows=[],was=new Map()
      for(let frame=first;frame<=last;frame++)for(const o of objects){
        const visible=parts[at((frame-first)/fps)].includes(o)
        if(was.get(o)!==visible)rows.push({frame,type:'switch',node:o.name,visible})
        was.set(o,visible)
      }
      // three_handoff.py refuses a switch for what stays there, or stays away, for the whole take
      const switching=new Set(rows.filter(r=>r.frame>first).map(r=>r.node))
      return rows.filter(r=>switching.has(r.node))
    },
  }
}

// The look in the authored WebGL view. heading: compass degrees of the sun as in build_sky.py, where north is -Z here.
export function lightLook(T,scene,look,{sun,fill,heading=0}){
  const {light:[sky,color,power,height,soft],air}=LOOKS[look],h=heading*Math.PI/180,e=height*Math.PI/180
  scene.background=new T.Color(sky)
  scene.fog=new T.Fog(sky,...air)
  sun.color.set(color);sun.intensity=power
  sun.position.set(Math.sin(h)*Math.cos(e),Math.sin(e),-Math.cos(h)*Math.cos(e)).multiplyScalar(60)
  fill.color.set(sky);fill.intensity=soft
}

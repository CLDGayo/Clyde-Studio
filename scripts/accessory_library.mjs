// Kreelux original rigid R6 accessories. All dimensions in millimetres until final bake.
// Host T is Three.js. Pivots use Y up and +Z facing the camera.
export const accessories = [
  ['cap','Ballpark cap','Hats','head','hat','#cf3948'],
  ['bucket','Bucket hat','Hats','head','hat','#537b9d'],
  ['cowboy','Trail hat','Hats','head','hat','#a76737'],
  ['beanie','Pom beanie','Hats','head','hat','#468b78'],
  ['straw','Sun hat','Hats','head','hat','#eebf70'],
  ['crown','Jewel crown','Hats','head','hat','#f9b547'],
  ['round','Round spectacles','Glasses','head','eyewear','#71442f'],
  ['square','Book club frames','Glasses','head','eyewear','#244a68'],
  ['shades','Sun shades','Glasses','head','eyewear','#242539'],
  ['goggles','Snow goggles','Glasses','head','eyewear','#f77f32'],
  ['school','School pack','Bags','torso','bag','#346dba'],
  ['hiking','Trail pack','Bags','torso','bag','#49846c'],
  ['satchel','Crossbody satchel','Bags','torso','bag','#ac5b39'],
  ['headphones','Studio headphones','Extras','head','hat','#72499d'],
  ['bow','Bow tie','Extras','torso','neck','#bd2448'],
  ['scarf','Winter scarf','Extras','torso','neck','#df4940']
].map(([id,name,category,pivot,slot,color])=>Object.freeze({id,name,category,pivot,slot,color}))

const {sin,cos,PI}=Math, tau=PI*2, both=[-1,1]
const chalk='#ffefcd', ink='#262638', brass='#ecae50', trim='#6d3b2b', steel='#a9c8de'

// Merge indexed parts into one rigid mesh and transfer the colors through glTF.
function builder(T,root){
  const points=[],normals=[],colors=[],indices=[]
  function add(g,color,x=0,y=0,z=0,rx=0,ry=0,rz=0){
    if(rx)g.rotateX(rx)
    if(ry)g.rotateY(ry)
    if(rz)g.rotateZ(rz)
    g.translate(x,y,z)
    const c=new T.Color(color),off=points.length/3
    const {position:p,normal:n}=g.attributes
    for(let i=0;i<p.count;i++){
      points.push(p.getX(i)/1000,p.getY(i)/1000,p.getZ(i)/1000)
      normals.push(n.getX(i),n.getY(i),n.getZ(i))
      colors.push(c.r,c.g,c.b)
    }
    for(const i of g.index.array)indices.push(i+off)
    g.dispose()
  }
  function oval(color,x,y,z,w,h,d,rz=0,segments=12){
    add(new T.SphereGeometry(1,segments,Math.ceil(segments*.66)).scale(w,h,d),color,x,y,z,0,0,rz)
  }
  function box(c,x,y,z,w,h,d,r=4,rz=0,rx=0){
    const g=new T.BoxGeometry(2,2,2,3,3,3)
    const {position:p,normal:n}=g.attributes
    const q=new T.Vector3(),m=new T.Vector3()
    r=Math.min(w*.47,h*.47,d*.47,r)
    for(let i=0;i<p.count;i++){
      q.fromBufferAttribute(p,i)
      m.set(Math.sign(q.x)*(w/2-r),Math.sign(q.y)*(h/2-r),Math.sign(q.z)*(d/2-r))
      for(const key of ['x','y','z'])if(Math.abs(q[key])<.5)q[key]=0
      q.normalize()
      n.setXYZ(i,q.x,q.y,q.z)
      m.addScaledVector(q,r)
      p.setXYZ(i,m.x,m.y,m.z)
    }
    add(g,c,x,y,z,rx,0,rz)
  }
  function cord(c,pts,r,closed=false,steps=pts.length*2){
    const path=new T.CatmullRomCurve3(pts.map(p=>new T.Vector3(...p)),closed)
    add(new T.TubeGeometry(path,steps,r,8,closed),c)
  }
  // A closed lathe profile. The optional modifier shapes raised sides and peaks.
  function lathe(c,profile,warp,steps=36){
    const pos=[],idx=[]
    const rows=profile.length
    for(let i=0;i<steps;i++){
      const a=i*tau/steps
      for(let j=0;j<rows;j++){
        const [r,y]=profile[j],u=i*rows+j,v=((i+1)%steps)*rows+j
        const delta=(j+1)%rows-j
        pos.push(r*sin(a),y+(warp?.(a,r,y)??0),r*cos(a))
        idx.push(u,v,u+delta,v,v+delta,u+delta)
      }
    }
    const g=new T.BufferGeometry()
    g.setIndex(idx)
    g.setAttribute('position',new T.Float32BufferAttribute(pos,3))
    g.computeVertexNormals()
    add(g,c)
  }
  function finish(){
    const geo=new T.BufferGeometry()
    for(const [k,a] of [['position',points],['normal',normals],['color',colors]])
      geo.setAttribute(k,new T.Float32BufferAttribute(a,3))
    geo.setIndex(indices)
    geo.computeBoundingBox()
    const mat=new T.MeshStandardMaterial({vertexColors:true,roughness:.49})
    mat.name=root.name+'_Finish'
    const mesh=new T.Mesh(geo,mat)
    mesh.name=root.name+'_Geometry'
    mesh.castShadow=mesh.receiveShadow=true
    root.add(mesh)
  }
  return {oval,box,cord,lathe,finish}
}

function hat(b,id,c,low,hi){
  const {oval,box,cord,lathe}=b
  const band=(color,r,y,h)=>lathe(color,[[r-14,y],[r-2,y],[r,y+3],[r,y+h-3],[r-2,y+h],[r-14,y+h]])
  if(id==='crown'){
    const peaks=(a,r,y)=>y>500?98*(.5+.5*cos(8*a)):0
    lathe(c,[[221,380],[239,380],[249,390],[252,465],[265,504],[265,513],[250,517],[232,460]],peaks,80)
    band(hi,252,382,23);band(low,254,413,8)
    for(let i=0;i<8;i++){
      const a=i*tau/8
      oval(hi,257*sin(a),610,257*cos(a),22,22,22)
      oval(low,252*sin(a),479,252*cos(a),42,51,42)
      oval(i%2?'#219ca2':'#ce2452',268*sin(a),479,268*cos(a),32,43,32)
    }
    return
  }
  if(id==='beanie'){
    oval(c,0,423,0,255,181,252,0,28)
    band(low,260,316,110)
    for(let j=0;j<38;j++){
      const a=j*tau/38
      cord(j%2?c:hi,[[259*sin(a),324,259*cos(a)],[264*sin(a),366,264*cos(a)],[259*sin(a),418,259*cos(a)]],8)
    }
    for(let j=0;j<16;j++){
      const a=j*tau/16
      cord(low,[0,.35,.70,1,1.34].map(q=>[253*cos(q)*sin(a),422+180*sin(q),250*cos(q)*cos(a)]),4)
    }
    oval(chalk,0,636,0,75,68,75)
    for(let j=0;j<8;j++)oval(chalk,58*sin(j*tau/8),639+12*sin(j*3),58*cos(j*tau/8),27,31,27)
    box(trim,0,364,269,88,55,14,6);box(brass,0,364,278,43,10,6)
    return
  }
  if(id==='cap'){
    oval(c,0,389,0,260,182,255,0,28)
    band(low,258,323,42)
    oval(low,0,322,223,237,20,173,0,32)
    oval(c,0,330,224,237,18,173,0,32)
    for(let i=0;i<6;i++){
      const a=(i+.5)*tau/6
      cord(low,[0,.28,.56,.84,1.12,1.4,1.57].map(q=>[259*cos(q)*sin(a),388+182*sin(q),254*cos(q)*cos(a)]),3)
    }
    oval(low,0,570,0,28,13,28)
    oval(chalk,0,426,250,62,56,11)
    box(brass,0,426,263,48,48,8,4,PI/4)
    return
  }
  const western=id==='cowboy',wide=id==='straw'
  const rim=western?387:wide?406:323
  const lift=(a,r)=>(r-232)/(rim-232)*(western?94*sin(a)**4-14:wide?-30+9*cos(5*a):-62)
  lathe(c,[[201,363],[rim-8,363],[rim,369],[rim,382],[rim-6,386],[201,386]],lift,64)
  lathe(low,[[rim-5,364],[rim+3,366],[rim+3,378],[rim-5,380]],lift,64)
  const peak=western?575:wide?537:536
  lathe(c,[[218,351],[246,351],[250,370],[229,peak-35],[211,peak-7],[187,peak],[5,peak],[5,peak-28],[177,peak-28],[202,peak-43]],(a,r,y)=>western&&y>492?21*sin(a)**2*Math.min(1,r/155):0)
  oval(c,0,peak-13,0,75,14,75)
  band(wide?'#a74439':western?trim:low,251,385,46)
  if(western){
    box(brass,0,410,251,69,53,19,8)
    box(trim,0,410,263,39,24,9)
  }else if(wide){
    for(let j=0;j<5;j++){
      const r=272+j*26
      lathe(hi,[[r,383],[r+5,383],[r+5,389],[r,389]],lift,50)
    }
    for(const s of both)oval('#a74439',s*42,409,258,49,31,21,s*.42)
    oval('#e2755a',0,408,275,22,25,21)
  }else{
    band(hi,252,397,10)
    box(chalk,0,460,246,80,39,11)
    for(const s of both)oval(brass,s*141,469,189,12,12,13)
  }
}

function eyewear(b,id,c,low,hi){
  const {box,oval,cord}=b
  const ski=id==='goggles', dark=id==='shades', round=id==='round'
  const y=235,sep=ski?94:round?78:86,r=ski?13:dark?10:8
  for(const s of both){
    const x=s*sep
    if(round)cord(c,Array.from({length:20},(_,j)=>[x+63*cos(j*tau/20),y+63*sin(j*tau/20),231]),r,true,32)
    else{
      const w=ski?88:72,h=ski?59:50
      const points=[[-w+17,h],[w-17,h],[w,h-16],[w,-h+22],[w-20,-h],[-w+20,-h],[-w,-h+22],[-w,h-16]]
      cord(c,points.map(([u,v])=>[x+u,y+v,232]),r,true,36)
      if(dark||ski){
        box(ski?'#316589':'#1f3148',x,y,229,w*2,h*2,18,9)
        box(ski?'#8fdde9':'#587789',x-20,y+21,240,13,h+14,4,2,-.62)
        box(ski?'#6ebace':'#3c5677',x+6,y+32,240,6,h-18,4,2,-.62)
      }
    }
    const hinge=s*(ski?182:round?139:156)
    cord(c,[[hinge,y+19,229],[s*211,y+19,154],[s*226,y+17,45],[s*221,y-10,-38]],ski?17:8)
    oval(ski?hi:brass,hinge,y+19,234,10,10,10)
    if(ski)box(low,s*223,y+14,10,27,64,157,9)
  }
  cord(c,[[-16,y,233],[0,y+12,237],[16,y,233]],r)
  if(ski)cord(low,Array.from({length:13},(_,j)=>[224*cos(j*PI/12),y+16,-225*sin(j*PI/12)]),22)
}

function bag(b,id,c,low,hi){
  const {box,cord,oval}=b
  if(id==='satchel'){
    // Both strap ends meet the side bag at the left hip.
    box(trim,-30,259,162,54,531,19,8,.76)
    box(trim,-30,259,-162,54,531,19,8,.76)
    box(trim,-198,463,0,53,50,337,19)
    box(low,153,98,0,62,142,330,16)
    box(c,116,123,204,236,182,112,24)
    box(low,116,159,253,241,105,24,11)
    box(hi,116,119,269,215,6,5,2)
    box(brass,116,113,276,40,47,14,6)
    box(trim,116,113,285,17,18,7,2)
    return
  }
  const trail=id==='hiking'
  for(const s of both){
    box(low,s*166,274,150,52,379,44,19)
    box(c,s*166,473,0,58,55,322,24)
    box(hi,s*166,284,174,47,65,14,5)
    box(ink,s*166,281,184,49,16,10,4)
    box(low,s*166,83,0,51,46,327,18)
  }
  box(low,0,254,-216,381,trail?444:397,164,43)
  box(c,0,257,-266,391,trail?431:389,141,45)
  box(hi,0,trail?387:351,-325,370,103,39,18)
  box(low,0,trail?350:305,-347,319,10,9,4)
  box(brass,108,trail?338:293,-356,14,36,8,3)
  if(trail){
    box(c,0,183,-342,320,182,66,22)
    for(const s of both){
      box(ink,s*115,216,-377,32,277,15)
      box(brass,s*115,241,-391,55,51,18,6)
      box(low,s*115,241,-403,32,24,10,3)
    }
    box(brass,0,466,-270,419,103,113,47)
    for(const s of both)box(trim,s*127,466,-270,30,109,122,13)
    for(const s of both){
      box(low,s*208,169,-239,58,176,103,18)
      box(steel,s*209,255,-239,51,85,70,14)
      box(ink,s*209,304,-239,39,17,41,7)
    }
  }else{
    box(c,0,160,-343,323,167,62,26)
    box(chalk,0,205,-376,287,9,8,4)
    oval(brass,-102,187,-382,8,19,6)
    box(trim,0,133,-378,91,48,11,4)
    box(chalk,0,133,-386,59,16,7,3)
    cord(low,[[-65,421,-236],[-52,490,-236],[52,490,-236],[65,421,-236]],16)
  }
}

function extra(b,id,c,low,hi){
  const {box,oval,cord}=b
  if(id==='headphones'){
    const path=Array.from({length:19},(_,j)=>[264*cos(j*PI/18),219+313*sin(j*PI/18),0])
    cord(ink,path,26,false,44)
    cord(c,path.map(([x,y])=>[1.058*x,y+(y-219)*.056,0]),19,false,44)
    for(const s of both){
      oval(ink,s*236,213,0,46,122,108)
      oval(c,s*278,215,0,48,111,99)
      oval(low,s*306,215,0,24,78,73)
      oval(hi,s*323,215,0,12,48,43)
      box(steel,s*260,319,0,26,94,37,11)
    }
  }else if(id==='bow'){
    for(const s of both){
      box(chalk,s*55,424,151,130,60,29,9,s*.53)
      box(c,s*62,409,196,109,91,47,21,s*.19)
      for(const d of both)box(low,s*50,409+d*12,219,45,9,7,4,d*s*.29)
    }
    box(hi,0,409,216,60,80,59,17)
  }else{
    box(low,0,425,0,413,104,355,50)
    box(c,0,433,158,398,94,72,34,-.075)
    box(c,80,274,181,103,294,39,15,-.124)
    box(low,156,307,172,92,196,34,14,.29)
    for(const j of [0,1]){
      box(chalk,67+3*j,159+25*j,202,102,12,8,3,-.124)
      box(chalk,175-5*j,230+22*j,191,91,11,7,3,.29)
    }
    for(let i=-3;i<=3;i++)box(c,61+i*13,121-i*1.6,181,8,34,12,3,-.12)
    box(hi,93,410,184,139,114,56,28,.15)
  }
}

export function createAccessory(T,id,{actor='R6',color,offset=[0,0,0],scale=1}={}){
  const spec=accessories.find(o=>o.id===id)
  if(!spec)throw Error('Unknown accessory '+id)
  if(typeof actor!=='string'||!/^[A-Za-z][A-Za-z0-9_]{0,29}$/.test(actor))throw Error('Use a short actor ID')
  const c=color??spec.color
  if(typeof c!=='string'||!/^#[0-9a-f]{6}$/i.test(c))throw Error('Use #rrggbb')
  if(!Array.isArray(offset)||offset.length!==3||![...offset].every(Number.isFinite)||!Number.isFinite(scale)||scale<=0)
    throw Error('Expected XYZ local offset in metres and positive scale')
  const group=new T.Group()
  group.name=actor+'_Accessory_'+id
  group.userData.kreeluxAccessory={id,pivot:spec.pivot,slot:spec.slot,color:c,actor}
  const low=new T.Color(c).multiplyScalar(.55),hi=new T.Color(c).lerp(new T.Color(chalk),.2)
  const b=builder(T,group)
  const build={Hats:hat,Glasses:eyewear,Bags:bag,Extras:extra}[spec.category]
  build(b,id,c,low,hi)
  b.finish()
  group.position.fromArray(offset)
  group.scale.setScalar(scale)
  return group
}

function identify(group){
  const info=group?.userData?.kreeluxAccessory
  const spec=accessories.find(s=>s.id===info?.id)
  // GLTFLoader reconstructs the exported non-mesh pivot as an Object3D.
  if(!spec||!group.isObject3D||group.isMesh||info.pivot!==spec.pivot||info.slot!==spec.slot||
     !group.children.some(child=>child.isMesh&&child.name===group.name+'_Geometry'))
    throw Error('Invalid accessory')
  return spec
}

// Check mutually exclusive mounts without hiding any existing cast assets.
export function attachAccessory(nodes,group){
  const spec=identify(group)
  const node=nodes?.[spec.pivot]
  if(!node?.isObject3D||group.parent||node===group||group.getObjectById(node.id))
    throw Error('Use a free accessory and its matching R6 pivot')
  if(node.children.some(o=>o.userData.kreeluxAccessory?.slot===spec.slot))throw Error('Occupied '+spec.slot+' slot')
  node.add(group)
  let attached=true
  return {restore(){
    if(attached&&group.parent===node)node.remove(group)
    attached=false
  }}
}

export function releaseAccessory(group){
  identify(group)
  group.removeFromParent()
  for(const child of group.children){
    if(child.name!==group.name+'_Geometry'||!child.isMesh)continue
    child.geometry.dispose()
    child.material.dispose()
  }
}

// Kreelux rigid R6 wardrobe. Original Three.js geometry in metres, +Y up and +Z forward.
// Pieces are in the local spaces of the five pivots in scripts/r6_motion.mjs.
export const outfits = [
  ['hoodie','Weekend hoodie','Casual','#1a897f'],
  ['denim','Denim trucker','Casual','#476ca1'],
  ['flannel','Lakeside flannel','Casual','#b63e40'],
  ['blazer','Academy blazer','School','#253858'],
  ['sailor','Sailor collar','School','#f1efe5'],
  ['varsity','Varsity jacket','School','#893547'],
  ['track','Relay tracksuit','Sport','#2953ad'],
  ['puffer','Alpine puffer','Sport','#eb6c28'],
  ['rugby','Rugby stripes','Sport','#2e7151'],
  ['baker','Bakery apron','Work','#739695'],
  ['mechanic','Workshop coveralls','Work','#355e75'],
  ['rescue','Rescue crew','Work','#e34934']
].map(([id,name,category,color])=>Object.freeze({id,name,category,color}))

const keys=['torso','armL','armR','legL','legR']
const white='#fff4dd', dark='#202939', brass='#f1b451', silver='#cad6df'
const trim='#e1d4bd', brown='#734433', denim='#384a65'
const shapeUnit=.001

// Round just the edges of each panel. Concentrate subdivisions in the bevels.
function panel(T,w,h,d,r) {
  const dims=[w/2,h/2,d/2], radius=Math.min(...dims,r)
  if(radius<=0)return new T.BoxGeometry(w,h,d)
  const g=new T.BoxGeometry(2,2,2,5,5,5)
  const {position,normal}=g.attributes
  const v=new T.Vector3(),center=new T.Vector3()
  for(let i=0;i<position.count;i++){
    v.fromBufferAttribute(position,i)
    center.set(Math.sign(v.x)*(dims[0]-radius),Math.sign(v.y)*(dims[1]-radius),Math.sign(v.z)*(dims[2]-radius))
    for(const n of ['x','y','z'])v[n]=Math.sign(v[n])*Math.max(0,Math.abs(v[n])-.21)
    v.normalize()
    normal.setXYZ(i,v.x,v.y,v.z)
    center.addScaledVector(v,radius)
    position.setXYZ(i,center.x,center.y,center.z)
  }
  return g
}

// One draw per rigid part. Preserve the material colors in glTF vertex attributes.
function tailor(T,target){
  const positions=[],normals=[],rgb=[],indices=[]
  function add(g,c,x=0,y=0,z=0,rz=0,rx=0,ry=0){
    if(rx)g.rotateX(rx)
    if(ry)g.rotateY(ry)
    if(rz)g.rotateZ(rz)
    g.translate(x,y,z)
    const color=new T.Color(c),offset=positions.length/3
    const {position,normal}=g.attributes
    for(let i=0;i<position.count;i++){
      positions.push(position.getX(i)*shapeUnit,position.getY(i)*shapeUnit,position.getZ(i)*shapeUnit)
      normals.push(normal.getX(i),normal.getY(i),normal.getZ(i))
      rgb.push(color.r,color.g,color.b)
    }
    for(const i of g.index.array)indices.push(offset+i)
    g.dispose()
  }
  function box(c,x,y,z,w,h,d,r=3,rz=0,rx=0,ry=0){
    add(panel(T,w,h,d,r),c,x,y,z,rz,rx,ry)
  }
  function button(c,x,y,z,r=7){
    add(new T.CylinderGeometry(r,r,6,12),c,x,y,z,0,Math.PI/2)
  }
  function cord(c,points,r=4){
    const line=new T.CatmullRomCurve3(points.map(p=>new T.Vector3(...p)))
    add(new T.TubeGeometry(line,points.length*3,r,7,false),c)
    for(const p of [points[0],points.at(-1)])add(new T.SphereGeometry(r,7,4),c,...p)
  }
  function finish(){
    const g=new T.BufferGeometry()
    for(const [key,array] of [['position',positions],['normal',normals],['color',rgb]])
      g.setAttribute(key,new T.Float32BufferAttribute(array,3))
    g.setIndex(indices)
    g.computeBoundingBox()
    const material=new T.MeshStandardMaterial({vertexColors:true,roughness:.66})
    material.name=target.name+'_Fabric'
    const mesh=new T.Mesh(g,material)
    mesh.name=target.name+'_Panels'
    mesh.castShadow=mesh.receiveShadow=true
    target.add(mesh)
  }
  return {box,button,cord,finish}
}

function jacket(t,id,c,low,hi){
  const {box,button,cord}=t, both=[-1,1]
  const base=id==='baker'?white:c
  const front=id==='puffer'?22:0
  box(base,0,239,0,468,488,258,25)
  box(id==='baker'?white:low,0,17,0,469,41,261,11)
  function stripe(y,h,tone){
    const lift=h<16||tone===silver?4:0
    box(tone,0,y,0,472+lift,h,264+lift,7)
  }
  function zipper(tone,top=457){
    box(tone,0,top/2,136+front,13,top,10,3)
    box(silver,0,top-38,148+front,18,31,9,4)
    box(dark,0,top-43,153+front,7,11,3,0)
  }
  function collar(tone=white){
    for(const s of both)box(tone,s*62,425,141,136,60,23,9,s*.52)
  }
  function pocket(s,y,tone,flap){
    box(tone,126*s,y,135,128,98,17,11)
    box(flap,126*s,y+39,147,130,33,14,6)
    button(brass,126*s,y+31,157,6)
  }
  function slash(s,tone){
    box(tone,s*145,104,141+front,23,116,13,6,-s*.45)
  }
  if(id==='hoodie'){
    box(low,0,418,-117,392,117,115,55)
    box(hi,0,434,-169,305,50,33,16)
    for(const s of both){
      box(low,s*87,438,101,179,64,85,27,s*.34)
      box(c,s*82,452,106,160,45,85,20,s*.34)
      box(hi,s*73,117,136,132,133,19,12)
      box(low,s*133,140,149,16,90,9,3,s*.5)
      button(brass,s*55,410,148,10)
      cord(white,[[s*55,410,153],[s*46,363,163],[s*49,282+s*14,158]],5)
      box(brass,s*49,276+s*14,158,12,25,12,5)
    }
    zipper(low,411)
  }else if(id==='denim'||id==='flannel'){
    if(id==='flannel'){
      for(let j=-3;j<=3;j++){
        box(low,65*j,243,130,19,453,5,0)
        box(low,65*j,243,-130,19,453,5,0)
        box(hi,65*j+14,243,133,4,453,3,0)
      }
      for(let j=0;j<7;j++)stripe(60+j*63,16,low)
    }else{
      stripe(321,14,hi)
      for(const s of both)box(trim,75*s,161,131,4,252,5,0)
    }
    box(white,0,248,136,104,465,10)
    for(const s of both){
      box(low,s*58,237,145,24,466,13,5)
      pocket(s,258,c,hi)
    }
    collar(id==='denim'?trim:low)
    for(let y=56;y<=362;y+=61)button(id==='denim'?brass:white,59,y,154)
  }else if(id==='blazer'||id==='sailor'){
    const sailor=id==='sailor',edge=sailor?'#214269':hi
    box(white,0,401,131,146,141,9)
    for(const s of both){
      box(edge,s*83,386,144,74,229,14,5,-s*.71)
      box(sailor?white:low,s*93,379,153,7,216,6,1,-s*.71)
      if(!sailor)box(hi,s*142,109,140,116,20,14,4)
    }
    box('#b43246',0,364,163,31,111,9,5)
    box('#da4955',0,419,165,48,39,14,6)
    if(sailor){
      box(edge,0,379,-133,391,175,11,6)
      box(white,0,313,-141,371,8,6,1)
      for(const s of both)box('#b43246',s*24,304,165,35,87,11,4,s*.44)
      stripe(32,36,edge)
    }else{
      box(low,0,147,133,12,282,8,2)
      for(const y of [78,157,236])button(brass,0,y,142,10)
      box(white,140,286,140,75,24,9,3,.1)
      box(hi,140,267,143,96,22,12,3)
    }
  }else if(id==='varsity'||id==='track'||id==='rugby'){
    if(id==='rugby'){
      for(const y of [101,239,377])stripe(y,60,white)
      box(low,0,391,141,29,126,11,4)
      collar()
      for(const y of [350,386])button(white,0,y,151,6)
    }else{
      stripe(23,11,white)
      stripe(456,33,low)
      stripe(448,9,white)
      if(id==='track'){
        for(const s of both){
          box(white,s*106,300,139,246,34,12,5,s*.44)
          box(hi,s*106,259,139,246,14,11,5,s*.44)
          slash(s,low)
        }
        zipper(white)
      }else{
        box(low,0,232,135,26,457,12,5)
        for(let y=63;y<438;y+=67)button(white,0,y,145,9)
        for(const s of both)slash(s,white)
        button(white,127,313,135,43)
        button(brass,127,313,140,32)
        box(low,127,313,145,24,35,10,3,.65)
      }
    }
  }else if(id==='puffer'){
    for(let j=0;j<5;j++)box(j===4?dark:c,0,61+90*j,0,478,97,301,32)
    for(const s of both)slash(s,dark)
    zipper(dark,463)
    box(white,118,317,155,70,24,13)
  }else if(id==='baker'){
    for(const s of both)box(low,s*98,405,142,37,133,17,6,-s*.16)
    box(c,0,272,146,267,182,20,10)
    box(c,0,106,139,449,207,27,12)
    stripe(208,40,low)
    box(low,0,208,158,431,35,15,6)
    box(hi,0,98,160,255,107,19,8)
    box(low,0,98,172,7,102,6,1)
    for(const s of both)button(brass,s*104,343,159)
    box(low,0,202,-150,106,39,23,9,.26)
  }else{
    if(id==='rescue'){
      for(const y of [81,327]){stripe(y,48,'#ffdb50');stripe(y,22,silver)}
    }else collar(hi)
    stripe(43,41,dark)
    zipper(low,417)
    for(const s of both)pocket(s,228,low,hi)
    box(silver,0,46,150,69,40,14,7)
    box(dark,0,46,160,40,19,7,3)
  }
  t.finish()
}

function sleeve(t,id,c,low,hi,s){
  const {box,button}=t
  const plain=['varsity','baker'].includes(id)
  const hem=id==='puffer'?dark:plain?trim:low
  const band=(tone,y,h)=>{
    const lift=h<23?4:0
    box(tone,0,-y,0,223+lift,h,250+lift,9)
  }
  box(plain?white:c,0,-175,0,218,371,239,21)
  if(id==='track'){
    for(const z of [-21,21])box(white,s*109,-164,z,9,334,19)
  }else if(id==='rugby'){
    for(const y of [102,240])band(white,y,60)
  }else if(id==='puffer'){
    for(let j=0;j<4;j++)box(j===0?dark:c,0,-39-j*90,0,224,95,254,29)
  }else if(id==='rescue'){
    band('#ffdb50',153,50);band(silver,153,21)
  }else if(id==='flannel'){
    for(const z of [-59,0,59])box(low,s*109,-175,z,6,340,17,0)
    for(const x of [-60,0,60])box(low,x,-175,120,17,340,4,0)
    for(const y of [41,104,167,230,293])band(low,y,16)
  }else if(id==='baker'){
    band(white,305,75);band(trim,277,15)
  }else if(id==='mechanic'){
    box(hi,s*110,-122,0,12,133,132,5)
    box(low,s*119,-82,0,12,39,135,5)
  }
  band(hem,358,46)
  if(id==='varsity'||id==='sailor'){
    band(id==='varsity'?c:'#214269',347,14)
    band(id==='varsity'?c:'#214269',370,8)
  }else if(['blazer','denim','flannel'].includes(id))button(brass,s*67,-358,127,7)
  t.finish()
}

function trousers(t,id,c,low,s){
  const {box,cord,button}=t
  const utility=['mechanic','rescue'].includes(id)
  const casual=['hoodie','flannel','denim'].includes(id)
  const formal=['sailor','blazer'].includes(id)
  const pants=utility||id==='track'?low:id==='denim'?'#a37953':casual?denim:dark
  const shoe=formal?brown:utility?'#453331':id==='hoodie'||id==='rugby'?white:c
  const sole=utility||formal?'#2c2424':white
  box(pants,-s*7,-231,0,242,497,246,18)
  box(pants,-s*7,-426,0,246,57,251,10)
  if(utility){
    box(c,s*115,-184,1,17,150,142,7)
    box(pants,s*126,-135,1,16,43,143,6)
    if(id==='rescue')box(silver,-s*7,-338,0,245,34,251,6)
  }else if(id==='track'||id==='rugby'){
    for(const z of [-20,20])box(white,s*115,-206,z,9,414,17)
  }else if(casual){
    box(pants,-s*7,-118,-124,144,140,12,7)
    box(trim,-s*7,-71,-131,122,6,5,0)
    box(trim,s*68,-54,124,90,5,6,1,-s*.65)
    button(brass,s*105,-88,128,5)
  }
  // Match the 608 mm hip height with the bottom of the sole.
  box(shoe,0,-510,22,251,163,291,26)
  box(shoe,0,-535,98,250,105,211,31)
  box(sole,0,-585,23,253,46,365,17)
  if(!formal){
    box(utility?brown:low,0,-452,4,256,38,263,13)
    box(utility?dark:low,s*125,-520,23,9,29,123,4,0,-.28)
    for(let j=0;j<3;j++){
      const z=138+j*17
      cord(utility?trim:shoe===white?low:white,[[-64,-482,z],[0,-480,z+4],[64,-482,z]],4)
    }
  }else{
    box(brown,0,-480,144,192,20,43,8)
    box(brass,0,-477,162,40,21,14,4)
  }
  t.finish()
}

export function createOutfit(T,id,{actor='R6',color}={}){
  const style=outfits.find(o=>o.id===id)
  if(!style)throw Error('Unknown outfit '+id)
  if(typeof actor!=='string'||!/^[A-Za-z][A-Za-z0-9_]{0,29}$/.test(actor))throw Error('Use a short actor ID')
  const c=color??style.color
  if(typeof c!=='string'||!/^#[0-9a-f]{6}$/i.test(c))throw Error('Use #rrggbb')
  const low=new T.Color(c).multiplyScalar(.49)
  const hi=new T.Color(c).lerp(new T.Color(white),.16)
  const parts={}
  for(const key of keys){
    const part=parts[key]=new T.Group()
    part.name=actor+'_Outfit_'+id+'_'+key
    part.userData.kreeluxOutfit={id,color:c,part:key,actor}
    const t=tailor(T,part),s=key.endsWith('L')?1:-1
    if(key==='torso')jacket(t,id,c,low,hi)
    else if(key.startsWith('arm'))sleeve(t,id,c,low,hi,s)
    else trousers(t,id,c,low,s)
  }
  return parts
}

function validate(parts){
  if(!keys.every(k=>parts?.[k]?.isGroup&&parts[k].userData.kreeluxOutfit?.part===k))
    throw Error('Expected a complete Kreelux outfit')
}

// Supply bare rigid pivots. Never delete or modify a previous cast or clothing mesh.
export function attachOutfit(nodes,parts){
  validate(parts)
  if(new Set(keys.map(k=>nodes?.[k])).size!==5||!keys.every(k=>
    nodes[k]?.isObject3D&&!parts[k].parent&&nodes[k]!==parts[k]&&
    !nodes[k].children.some(child=>child.userData.kreeluxOutfit)))
    throw Error('Use five distinct bare R6 pivots and an unattached outfit')
  for(const key of keys)nodes[key].add(parts[key])
  return {restore(){
    for(const key of keys)if(parts[key].parent===nodes[key])parts[key].removeFromParent()
  }}
}

export function releaseOutfit(parts){
  validate(parts)
  for(const key of keys){
    const part=parts[key]
    part.removeFromParent()
    for(const mesh of part.children){mesh.geometry.dispose();mesh.material.dispose()}
  }
}

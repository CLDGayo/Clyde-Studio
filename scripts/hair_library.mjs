// Original, editable hair for new R6 characters. Studio IDs are discovery links only.
export const colors = Object.freeze({
  ink:'#25212c', espresso:'#422a28', chestnut:'#824736', copper:'#bb522a',
  honey:'#e1a550', linen:'#efdaae', silver:'#acb3c0', snow:'#f5f3eb',
  plum:'#71427e', rose:'#e87892', ocean:'#315c97', sage:'#3e887f'
})

export const styles = [
  ['crop','Choppy crop','Short','espresso','10094989162','9996714001'],
  ['quiff','Wavy quiff','Short','honey','512836565','4940351889'],
  ['peaks','Wind spikes','Short','ocean','92964907898187','13270156881'],
  ['curtains','Soft curtains','Short','chestnut','495160578','5097979137'],
  ['coils','Short coils','Textured','espresso','14631075225','9996838556'],
  ['cloud','Round afro','Textured','ink','9996541863','488906801'],
  ['locs','Banded locs','Textured','espresso','14162467551','445956075'],
  ['hawk','Ridge hawk','Short','copper','14281010851','10924260692'],
  ['bob','Blunt bob','Long','plum','9547622257','2283903158'],
  ['waves','Long waves','Long','copper','9641717954','14678818170'],
  ['pony','High pony','Tied','chestnut','4894844248','8876809636'],
  ['space-buns','Double buns','Tied','rose','430086402','564057044'],
  ['braids','Twin braids','Tied','honey','136897455','2056936042'],
  ['puff','High puff','Textured','ink','9996541863','531192576'],
  ['sweep','Silver sweep','Short','silver','4940351889','512836565'],
  ['knot','Top knot','Tied','espresso','17109425345','11679162340']
].map(([id,name,category,tone,...studioIds])=>({id,name,category,color:colors[tone],studioIds}))

// All design coordinates use thousandths of a scene unit, relative to the
// reference head pivot. +Y is up and +Z looks out through the face.
const {sin,cos,PI}=Math, turn=2*PI
const clamp=x=>Math.min(1,Math.max(0,x))
const ease=x=>clamp(x)**2*(3-2*clamp(x))
const polar=(a,r,y)=>[sin(a)*r,y,cos(a)*r]
const hex=value=>{
  const c=Object.hasOwn(colors,value)?colors[value]:value
  if(typeof c!=='string'||!/^#[0-9a-f]{6}$/i.test(c))throw Error('Use a palette name or #rrggbb')
  return c
}

// Merge pieces per material for efficient crowds. Each primitive is closed,
// with vertex shading retained by Three.js and glTF.
function surface(T,group,color,part,metalness=0) {
  let positions=[], normals=[], rgb=[],indices=[],chunk=0
  function flush(){
    if(!indices.length)return
    const geo=new T.BufferGeometry()
    for(const [key,data] of [['position',positions],['normal',normals],['color',rgb]])
      geo.setAttribute(key,new T.Float32BufferAttribute(data,3))
    geo.setIndex(indices)
    geo.computeBoundingBox()
    geo.computeBoundingSphere()
    const mat=new T.MeshStandardMaterial({color,metalness,roughness:metalness?.31:.49,vertexColors:true})
    mat.name=group.name+'_'+part
    const mesh=new T.Mesh(geo,mat)
    mesh.name=mat.name+'_'+(++chunk)
    mesh.castShadow=true
    mesh.receiveShadow=true
    group.add(mesh)
    positions=[];normals=[];rgb=[];indices=[]
  }
  function add(geometry,shade=1) {
    const {position,normal,color:brightness}=geometry.attributes
    if(indices.length+geometry.index.count>28800)flush()
    const offset=positions.length/3
    for(let i=0;i<position.count;i++){
      positions.push(position.getX(i)/1000,position.getY(i)/1000,position.getZ(i)/1000)
      normals.push(normal.getX(i),normal.getY(i),normal.getZ(i))
      const lum=Math.min(1,shade*(brightness?.getX(i)??1))
      rgb.push(lum,lum,lum)
    }
    for(const n of geometry.index.array)indices.push(offset+n)
    geometry.dispose()
  }
  function oval(x,y,z,w,h,d,shade=1,rz=0,rx=0,segments=12){
    const geo=new T.SphereGeometry(1,segments,Math.ceil(segments*.65))
    geo.scale(w,h,d).rotateX(rx).rotateZ(rz).translate(x,y,z)
    add(geo,shade)
  }
  // Connect closed rings with a single vertex at each end to avoid pinched quads.
  function loft(loops,start,finish,shade){
    const coords=[...start], triangles=[], light=[.8],n=loops[0].length
    for(const row of loops)for(const [x,y,z,l=1] of row){coords.push(x,y,z);light.push(l)}
    const end=coords.length/3
    coords.push(...finish);light.push(1)
    for(let j=0;j<n;j++){
      const next=(j+1)%n
      triangles.push(0,1+next,1+j,end-n+j,end-n+next,end)
      for(let r=0;r<loops.length-1;r++){
        const a=1+r*n+j,b=1+r*n+next
        triangles.push(a,b,a+n,b,b+n,a+n)
      }
    }
    const geo=new T.BufferGeometry()
    geo.setIndex(triangles)
    geo.setAttribute('position',new T.Float32BufferAttribute(coords,3))
    geo.setAttribute('color',new T.Float32BufferAttribute(light,1))
    geo.computeVertexNormals()
    add(geo,shade)
  }
  // Sweep a tapered, softly fluted lock. Each control stores x, y, z, width.
  function lock(controls,depth=.65,shade=1,ref=[0,0,1],segments=12,sides=10){
    const curve=new T.CatmullRomCurve3(controls.map(([x,y,z])=>new T.Vector3(x,y,z)))
    const loops=[], axis=new T.Vector3(...ref)
    let last
    for(let r=1;r<segments;r++){
      const t=r/segments,p=curve.getPoint(t),tan=curve.getTangent(t)
      const u=axis.clone().cross(tan)
      if(u.lengthSq()<1e-5)u.copy(last??new T.Vector3(1,0,0)).projectOnPlane(tan)
      if(u.lengthSq()<1e-5)u.set(0,1,0).projectOnPlane(tan)
      u.normalize()
      if(last&&last.dot(u)<0)u.negate()
      last=u
      const v=tan.clone().cross(u).normalize()
      const k=t*(controls.length-1),i=Math.floor(k)
      const w=T.MathUtils.lerp(controls[i][3],controls[i+1][3],k-i)
      loops.push(Array.from({length:sides},(_,j)=>{
        const a=j*turn/sides
        const point=p.clone().addScaledVector(u,w*cos(a)).addScaledVector(v,w*depth*sin(a))
        return [...point.toArray(),(.84+.22*sin(PI*t))*(.96+.04*cos(3*a))]
      }))
    }
    loft(loops,controls[0].slice(0,3),controls.at(-1).slice(0,3),shade)
  }
  return {oval,loft,lock,flush}
}

function scalp(hair,{front=360,back=98,side=164,top=477,radius=235,ripple=2}={}){
  const rings=[]
  for(let step=-1;step<16;step++){
    const row=[]
    for(let j=0;j<56;j++){
      const a=j*turn/56
      const brow=ease((cos(a)-.01)/.60)
      const y0=side+(front-side)*brow-(side-back)*Math.max(0,-cos(a))
      const lo=y0+6*sin(3*a)+2*sin(7*a)
      const t=Math.max(0,step)/16
      const y=lo+(top-lo)*sin(t*PI/2)
      const f=clamp((y-321)/(top-321))
      const r=(radius+ripple*cos(13*a+t*3))*Math.sqrt(1-f**3)*(step<0?.86:1)
      row.push([sin(a)*r,y+(step<0?9:0),cos(a)*r*.98,.68+.34*ease(t*2)+.038*cos(13*a+t*3)])
    }
    rings.push(row)
  }
  hair.loft(rings,[0,244,0],[0,top,0],.93)
}

function shape(style,hair,trim) {
  const {lock,oval}=hair
  const both=[-1,1]
  const bob=style==='bob', waveHair=style==='waves'
  const close=['sweep','hawk','knot','crop'].includes(style)
  const puff=style==='puff',fro=style==='cloud'
  scalp(hair,{top:close?461:478,radius:close?230:237,side:close?213:165,
    back:close?143:86,front:style==='sweep'?392:style==='coils'?367:356,
    ripple:close?1:3})
  function temples(y=136){
    for(const s of both)lock([[s*148,414,56,16],[s*210,340,92,54],
      [s*220,237,86,36],[s*201,y,108,0]],.58,.9,[s,0,.28])
  }
  function split(span=1){
    for(const s of both){
      for(let j=0;j<3;j++){
        const d=15*j
        lock([[s*6,441+d*.32,40,18],[s*(60+d*.64),456-d*.33,146,43],
          [s*(119+d),409-d*.25,199-d,54-j*4],[s*(178+d*.68),360-d*.34,168-d,42-j*4],
          [s*(204+d*.35),span*(271-j*19),111-d,0]],.68,.93+.06*j)
      }
      lock([[s*19,458,97,13],[s*51,430,194,34],[s*99,384,221,31],[s*177,323,186,0]],.59,1.08)
    }
  }
  function swoop(){
    for(let i=0;i<4;i++){
      const d=i*13
      lock([[-157,389,95,26],[-105,441+d,169-d,49],[26,417+d,212-d,56],
        [135,384+d,187-d,45],[208,299+d,111-d,0]],.61,.91+.045*i)
    }
    lock([[-146,406,123,5],[-169,352,177,33],[-218,278,111,0]],.62,1.04)
  }
  function bun(x,y,z,r){
    oval(x,y,z,r,r*.94,r,.86)
    for(let j=0;j<7;j++){
      const a=turn*j/7
      const pt=(d,h,w,b)=>[x+r*d*sin(a+b),y+r*h,z+r*d*cos(a+b),w*r]
      lock([pt(.36,-.8,.18,-.45),pt(.84,-.4,.42,-.14),pt(.88,.26,.45,.28),
        pt(.52,.8,.33,.72),pt(0,.91,0,1)],.56,.9+.06*(j%4),[sin(a),0,cos(a)],10,8)
    }
  }
  if(style==='crop'){
    for(let row=0;row<3;row++)for(let i=0;i<8;i++){
      const a=(i-3.5)*.29+row*.065, y=334+13*cos(i*3)+row*35
      lock([[...polar(a-.34,44,428),12],[...polar(a-.18,146-row*23,445+row*5),42],
        [...polar(a,213-row*15,402+row*29),51],
        [...polar(a+.15,240-row*4,y),0]],.72,.86+.07*((i+row)%4),[sin(a),.36,cos(a)],10,8)
    }
  }else if(style==='quiff'||style==='sweep'){
    const tall=style==='quiff'
    for(let j=0;j<7;j++){
      const z=197-45*j,y=(tall?521:460)-j*j*1.65
      lock([[-173,364,z*.7,14],[-137,y-41,z*.92,43],[-5,y,z,59],
        [143,y-24,z*.88,52],[211,378,z*.57,34],[228,tall?286:237,z*.41,0]],
        .62,1.08-j*.033,[0,0,1],16)
    }
    lock([[-184,378,112,4],[-98,tall?456:418,222,37],[27,tall?463:407,241,43],
      [164,391,173,24],[224,301,88,0]],.62,1.13)
    if(tall){
      temples(202)
      lock([[-134,415,171,21],[-187,504,156,48],[-112,558,94,38],[0,568,20,0]],.66,1.03)
    }else for(const s of both){
      for(let j=0;j<3;j++)lock([[s*188,361,106,6],[s*223,330-j*22,91,33],
        [s*237,285-j*26,6,34],[s*214,176-j*15,-112,0]],.44,1.22-j*.17,[s,0,0])
    }
  }else if(style==='peaks'||style==='hawk'){
    const h=style==='hawk'
    for(let row=0;row<(h?1:3);row++){
      for(let i=0;i<(h?9:7);i++){
        const q=i-3, x=h?0:q*60, z=h?193-i*47:153-row*117
        const y=439-(x*x+z*z)*.0012
        const tip=h?644-2.96*(i-3)**2:564-11*q*q+35*cos(i*4+row)
        lock([[x*.7,y-60,z*.8,34],[x,y,z,h?83:67],
          [x*1.26+row*12,(y+tip)/2,z-18,h?62:45],[x*1.6+row*21,tip,z-(h?86:54),0]],
          h?.53:.83,.90+.09*((i+row)%3),[0,0,1],10)
      }
    }
    if(!h)for(let i=-2;i<=2;i++)
      lock([[i*48,453,92,12],[i*61,429,189,56],[i*77+20,356-23*cos(i*2),221,0]],.75,1.08)
  }else if(style==='curtains'){
    temples(145)
    split()
    for(const s of both)for(let i=0;i<4;i++) {
      const z=49-i*57
      lock([[s*42,454,z,13],[s*158,441,z,65],[s*(225-i*7),344,z-22,51],
        [s*(257-i*14),213,z-58,23],[s*236,172,z-82,0]],.77,1.07-i*.056,[s,.2,0])
    }
  }else if(style==='coils'||fro||puff){
    if(puff){
      trim.oval(0,462,-56,99,36,99)
      oval(0,559,-72,164,129,158,.84)
    }else if(fro) oval(0,374,-52,291,209,253,.83)
    const rows=puff?[14,13,10,5,1]:fro?[17,18,15,12,8,3]:[19,19,16,11,5,1]
    for(const [row,count] of rows.entries())for(let j=0;j<count;j++){
      const a=(j+row*.46)/count*turn, f=row/(rows.length-1)
      const r=puff?[109,139,120,68,0][row]:fro?[223,256,248,202,129,50][row]:[211,211,186,144,75,0][row]
      const w=(puff?54:fro?75:48)*(1+.12*sin(j*24+row*7))
      const y=puff?507+f*150:fro?287+f*265+119*Math.max(0,cos(a))*(1-f):341+f*141+49*cos(a)*(1-f)
      oval(sin(a)*r,y+8*cos(31*j+row),cos(a)*r-(puff?74:fro?28:0),w*1.09,w*1.06,w,
        .85+.08*((j+row)%4),0,0,10)
    }
    if(puff)temples(191)
  }else if(style==='locs'){
    for(let j=0;j<26;j++){
      const a=j*turn/26, f=ease((cos(a)-.04)/.55)
      const y=103+229*f+26*sin(73*j)
      lock([[...polar(a-.49,35,464),14],[...polar(a-.16,166,445),39],
        [...polar(a,233,385),37],[...polar(a+.065,247,(y+390)*.5),31],
        [...polar(a+.125,250,y+16),24],[...polar(a+.132,247,y),0]],
        .89,.9+.06*(j%4),[cos(a),0,-sin(a)],16)
      if([4,7,14,21,23].includes(j))trim.oval(...polar(a+.1,249,y+39),32,15,32,1)
    }
    bun(0,511,-81,88)
  }else if(bob||waveHair){
    for(let j=0;j<=16;j++){
      const a=1.01+j*(turn-2.02)/16, s=Math.sign(sin(a))
      const c=cos(a), fall=ease((-c-.45)/.38)
      const y=bob?115+4*cos(j*2):128+6*sin(5*a)-204*fall
      const pt=(r,h,w,off=0)=>{
        const back=waveHair?ease((208-h)/135)*ease((-c-.24)/.43):0
        const rear=c*r+Math.min(0,h-210)*.24
        return [sin(a)*r*(1-back*.27)+off,h,rear+(Math.min(rear,-348)-rear)*back,w]
      }
      lock([pt(28,454,16),pt(173,426,56),pt(235,344,58),pt(246,230,51,waveHair?14:0),
        pt(bob?247:267,171-(bob?0:44*fall),50,waveHair?-14:0),pt(bob?227:272,y+20,bob?42:31,waveHair?16:0),
        pt(bob?213:249,y,0,bob?0:s*18)],.72,.87+.062*(j%4),[sin(a),.2,c],18)
    }
    if(bob){
      for(let j=-5;j<=5;j++){
        const a=j*.174
        lock([[...polar(a,68,447),18],[...polar(a,171,422),48],
          [...polar(a,216,375),35],[...polar(a,232,340+3*cos(j*5)),26],
          [...polar(a,227,329+4*cos(j*5)),0]],.54,1+.06*sin(j*6),[sin(a),.2,cos(a)])
      }
    }else split(.87)
  }else if(style==='pony'){
    swoop();temples(147)
    trim.oval(0,431,-195,79,70,44,1,0,.45)
    for(let j=-3;j<4;j++){
      const x=j*29
      lock([[x*.32,424,-196,14],[x*.72,473,-283,46],[x,407,-357,64],
        [x*.93,239,-368,62],[x*.65+24,122,-341,46],[x*.43+88,54,-396,0]],
        .78,1.09-.032*j*j,[0,0,-1],18)
    }
  }else if(style==='space-buns'||style==='braids'){
    split(.93)
    for(const s of both){
      if(style==='space-buns'){
        trim.oval(s*155,437,-40,88,38,90,1,-s*.65)
        bun(s*203,502,-51,110)
      }else{
        for(let strand=0;strand<3;strand++){
          const knots=[]
          for(let k=0;k<=24;k++){
            const f=k/24,a=k*.5+strand*turn/3
            knots.push([s*(211+45*sin(f*2.8)+29*sin(a)),320-f*171,67+55*f+14*sin(2*a),25-f*6])
          }
          lock(knots,.94,.9+.105*strand,[0,0,1],40,8)
        }
        trim.oval(s*232,151,122,44,16,40)
        lock([[s*232,156,122,12],[s*236,132,129,38],[s*261,108,140,0]],.8,.96)
      }
    }
  }else if(style==='knot'){
    for(let j=0;j<14;j++){
      const a=j/14*turn
      lock([[...polar(a,212,360),6],[...polar(a,184,411),39],
        [sin(a)*97,452,cos(a)*99-18,40],[0,466,-58,8]],.38,.92+.08*(j%3),[sin(a),.65,cos(a)])
    }
    trim.oval(0,465,-64,85,34,83)
    bun(0,536,-76,98)
  }
}

export function createHair(T,id,{color,accent='#eaa64e',actor='R6'}={}){
  const style=styles.find(s=>s.id===id)
  if(!style)throw Error('Unknown hairstyle '+id)
  if(!/^[A-Za-z][A-Za-z0-9_]{0,29}$/.test(actor))throw Error('Use a short actor ID')
  const tone=hex(color??style.color)
  const group=new T.Group()
  group.name=actor+'_Hair_'+style.id.replaceAll('-','_')
  group.userData.kreeluxHair={id,color:tone,accent:hex(accent),source:'Kreelux original'}
  const hair=surface(T,group,tone,'Locks'),trim=surface(T,group,hex(accent),'Band',.25)
  shape(style.id,hair,trim)
  hair.flush();trim.flush()
  return group
}

// Use a clean, single rigid face under an upright, +Z-facing head pivot.
// Fit in pivot space. Face scale can be animated by the visibility selector,
// so measure the full-sized layer before baking speech.
export function fitHair(T,group,face) {
  if(!group?.userData?.kreeluxHair || !face?.isMesh || face.isSkinnedMesh ||
     !face.geometry?.attributes?.position)throw Error('Use a rigid, full-size face mesh')
  face.updateMatrix()
  const box=new T.Box3().setFromBufferAttribute(face.geometry.attributes.position).applyMatrix4(face.matrix)
  const extent=box.getSize(new T.Vector3())
  if(!extent.toArray().every(x=>Number.isFinite(x)&&x>.0001))throw Error('Face is hidden or degenerate')
  group.scale.copy(extent).divide(new T.Vector3(.4456078112,.4455913175,.4308574647))
  group.position.copy(box.getCenter(new T.Vector3()))
  group.position.y-=.2027043765*group.scale.y
  group.updateMatrix()
  return group
}

export function releaseHair(group){
  if(!group?.userData?.kreeluxHair)throw Error('Expected an original hair instance')
  group.removeFromParent()
  for(const part of group.children){
    part.geometry.dispose()
    part.material.dispose()
  }
}

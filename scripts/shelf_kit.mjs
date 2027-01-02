// Step 6. Books, a bookcase and dust for rooms. Metres, Y up, a shelf's front towards +Z.
import {meshParticles} from './surface_fx.mjs'

// Height, thickness and depth of the eight kinds of books.
const SIZES=[[.3,.054,.2],[.285,.036,.19],[.265,.046,.18],[.25,.028,.175],
  [.24,.05,.17],[.225,.022,.155],[.205,.031,.145],[.185,.018,.13]]
const COVERS=[0x1b2a49,0x1d5059,0x1f3b2a,0x5d6238,0x54301f,0x5a1d22,0xc4ae84]
const BANDS=[[.07,.016],[.1,.007],[.3,.008],[.62,.016],[.655,.007],[.9,.007],[.925,.016]] // from the bottom, height
const CAPTION=[.2,.6,.6,.16]
const LEAST=30 // specks in every view
const FREE={width:.1,height:.12,depth:.08} // the least free space on a board, in metres

function chance(seed){ // mulberry32
  let a=seed>>>0
  return ()=>{
    a=(a+0x6d2b79f5)>>>0
    let t=Math.imul(a^a>>>15,1|a)
    t=t+Math.imul(t^t>>>7,61|t)^t
    return ((t^t>>>14)>>>0)/4294967296
  }
}

// One upright book in a unit cube. Its round back is at z=0, the open side at z=-1.
function bookShape(T){
  const at=[],turn=[],groups=[[],[],[]]
  const round=Array.from({length:5},(_,i)=>{
    const a=Math.PI*(1-i/4)
    return {p:[.5+.5*Math.cos(a),-.07+.07*Math.sin(a)],n:[Math.cos(a),Math.sin(a)]}
  })
  const outer=[{p:[0,-1],n:[-1,0]},...round,{p:[1,-1],n:[1,0]}]
  const inner=[[.1,-1],[.1,-.12],[.9,-.12],[.9,-1]]
  const face=(part,points,normals)=>{
    for(const i of points.length===4?[0,1,2,0,2,3]:[0,1,2])groups[part].push(at.push(points[i])-1),turn.push(normals[i])
  }
  const wall=(part,a,b,low,high,na,nb)=>face(part,[[a[0],low,a[1]],[b[0],low,b[1]],[b[0],high,b[1]],[a[0],high,a[1]]],
    [na,nb,nb,na].map(n=>[n[0],0,n[1]]))
  for(let i=0;i<outer.length-1;i++){
    const [a,b]=[outer[i],outer[i+1]],flat=i===0?a.n:i===outer.length-2?b.n:null
    wall(0,a.p,b.p,0,1,flat||a.n,flat||b.n)
    const [c,d]=[a,b].map(o=>[o.p[0]+.012*o.n[0],o.p[1]+.005*o.n[1]])
    if(!flat)for(const [low,tall] of BANDS)wall(2,c,d,low,low+tall,a.n,b.n)
  }
  const top=(part,y,...points)=>face(part,points.map(([x,z])=>[x,y,z]),points.map(()=>[0,1,0]))
  top(0,1,[0,-1],[0,-.07],inner[1],inner[0])
  top(0,1,inner[3],inner[2],[1,-.07],[1,-1])
  for(let i=0;i<round.length-1;i++)top(0,1,inner[1],round[i].p,round[i+1].p)
  top(0,1,inner[1],round[4].p,inner[2])
  top(1,.985,...inner)
  wall(1,[.9,-.99],[.1,-.99],0,.985,[0,-1],[0,-1])
  const shape=new T.BufferGeometry(),order=groups.flat()
  shape.setAttribute('position',new T.Float32BufferAttribute(order.flatMap(i=>at[i]),3))
  shape.setAttribute('normal',new T.Float32BufferAttribute(order.flatMap(i=>turn[i]),3))
  groups.reduce((start,g,i)=>(shape.addGroup(start,g.length,i),start+g.length),0)
  return shape
}

// All shelves of one kit share one book shape, one box and the same few materials.
export function bookKit(T,{seed=1,covers=COVERS,
    wood=new T.MeshStandardMaterial({name:'ShelfWood',color:0x4a2617,roughness:.55})}={}){
  const random=chance(seed),pick=list=>list[Math.floor(random()*list.length)]
  const shape=bookShape(T),box=new T.BoxGeometry()
  const page=new T.MeshStandardMaterial({name:'BookPages',color:0xd8c9a6,roughness:.9})
  const gold=new T.MeshStandardMaterial({name:'BookGold',color:0xd0a040,roughness:.38,metalness:.55})
  const looks=covers.map((color,i)=>{
    const cover=new T.MeshStandardMaterial({name:'BookCover'+i,color,roughness:.62})
    return [[cover,page,gold],[cover,page,cover]]
  })

  // Fill one board from x=0 to `width`. Books stand in short sets, with gaps and leaning books in the front row only.
  function row(group,name,{x:left=0,y=0,z=0,width,height,depth}){
    for(const [size,value] of Object.entries({width,height,depth}))if(!(Number.isFinite(value)&&value>=FREE[size]))
      throw Error(`${name}: the free ${size} ${Number.isFinite(value)?`is ${value.toFixed(3)} m`:'is missing'}, and books need ${FREE[size]} m. `+
        'Give width, height and depth in metres, or fewer boards')
    const scale=Math.min(1.25,height*.92/SIZES[0][0])
    for(const back of [false,true]){
      let x=.004,stands=0,set=0,size,look,n=0
      for(;;){
        if(!set--){
          set=Math.floor(4*random())
          size=pick(SIZES).map(v=>v*scale)
          look=pick(looks)[random()<.8?0:1]
        }
        const [tall,thick]=size,luck=back?1:random(),lean=luck<.09?.12+.2*random():0
        if(luck>.09&&luck<.14)x+=.03+.07*random(),stands=0
        const tilted=lean&&stands>=tall*Math.cos(lean)
        const start=x+(tilted?tall*Math.sin(lean):0),end=start+thick*(tilted?Math.cos(lean):1)
        if(end>width-.004)break
        const book=new T.Mesh(shape,look)
        book.name=`BOOK_${name}_${back?'back':'front'}_${String(n++).padStart(3,'0')}`
        book.position.set(left+start,y,z-(back?depth/2:.012*random()))
        book.rotation.z=tilted?lean:0
        book.scale.set(thick,tall,Math.min(size[2],depth/2-.014))
        group.add(book)
        x=end+.0015
        stands=tilted?0:tall
      }
    }
  }

  // Books alone, for the board of a shelf that is there already. `width`, `height` and `depth` are the free space.
  function books({name,width,height,depth}){
    const group=new T.Group()
    group.name=name
    row(group,name,{width,height,depth})
    return group
  }

  // Without `boards` it gets one for about every .42 m of height, so the books keep their size.
  function bookcase({name,width,height,depth=.36,boards=Math.max(1,Math.round((height-.09)/.42)||1)}){
    const group=new T.Group(),side=.035,foot=.09,clear=(height-foot-side*(boards+1))/boards
    group.name=name
    const plank=(part,w,h,d,x,y,z)=>{
      const mesh=new T.Mesh(box,wood)
      mesh.name=`SHELF_${name}_${part}`
      mesh.scale.set(w,h,d)
      mesh.position.set(x,y,z)
      group.add(mesh)
    }
    for(const s of [-1,1])plank(s<0?'left':'right',side,height,depth,s*(width-side)/2,height/2,-depth/2)
    plank('wall',width-2*side,height,.012,0,height/2,.006-depth)
    plank('foot',width-2*side,foot,.02,0,foot/2,-.03)
    plank('top',width+.05,.04,depth+.03,0,height+.02,.01-depth/2)
    for(let i=0;i<=boards;i++){
      const y=foot+i*(clear+side)
      plank('board'+i,width-2*side,side,depth-.02,0,y+side/2,-.005-depth/2)
      if(i<boards)row(group,`${name}${i}`,{x:side-width/2,y:y+side,z:-.025,width:width-2*side,height:clear,depth:depth-.045})
    }
    return group
  }
  return {books,bookcase}
}

// Dust that sinks through a box of air. `views` are the camera about twice a second of the shot: {camera, seconds,
// keepOff: [[x, y, width, height]]} with faces as shares of the picture. The caption band is always kept clear.
export function roomDust(T,{name='WindowDust',min,max,views,seen=80,seed=1,color=0xffe3b5}={}){
  const origin=min.map((v,i)=>(v+max[i])/2),spread=min.map((v,i)=>(max[i]-v)/2)
  const far=views.reduce((sum,v)=>sum+v.camera.position.distanceTo(new T.Vector3(...origin)),0)/views.length
  // In the middle of the box a speck is about .002 of the picture height wide.
  const radius=.0024*far/views[0].camera.projectionMatrix.elements[5]
  const group=new T.Group(),clouds=[],shown=views.map(()=>0),point=new T.Vector3()
  group.name=name
  // A speck that ever crosses a face or the captions is left out, so more are drawn until every view has enough.
  for(let n=0;n<8&&shown.some(v=>v<seen);n++){
    const cloud=meshParticles(T,{name:name+n,seed:seed*8+n,color,count:256,radius,lifetime:9,gravity:0,
      origin,spread,velocity:[.008,-.05,0],jitter:[.014,.02,.012]})
    const {material}=cloud.group.children[0]
    material.emissive.set(color) // a speck catches window light that the dark thing behind it does not
    material.emissiveIntensity=1
    const inView=new Map(cloud.group.children.map(o=>[o,[]]))
    views.forEach(({camera,seconds,keepOff=[]},i)=>{
      cloud.sample(seconds)
      camera.updateMatrixWorld()
      for(const speck of inView.keys()){
        point.copy(speck.position).applyMatrix4(camera.matrixWorldInverse)
        const wide=radius*speck.scale.x*camera.projectionMatrix.elements[5]/-point.z // of the picture height
        point.applyMatrix4(camera.projectionMatrix)
        const x=(point.x+1)/2,y=(1-point.y)/2
        if(!(wide>0&&x>0&&x<1&&y>0&&y<1))continue
        if(wide>.0045||[CAPTION,...keepOff].some(([a,b,w,h])=>x>a-.01&&x<a+w+.01&&y>b-.01&&y<b+h+.01))inView.delete(speck)
        else if(wide>.0012)inView.get(speck).push(i)
      }
    })
    for(const speck of [...cloud.group.children]){
      const at=inView.get(speck)
      if(at?.some(i=>shown[i]<seen))at.forEach(i=>shown[i]++)
      else speck.removeFromParent()
    }
    clouds.push(cloud)
    group.add(cloud.group)
  }
  const poor=shown.findIndex(n=>n<LEAST)
  if(poor>=0)throw Error(`${name}: ${shown[poor]} specks in the picture at ${views[poor].seconds} s, at least ${LEAST}. `+
    'Put the box between the camera and the dark part of the room')
  const sample=seconds=>clouds.forEach(cloud=>cloud.sample(seconds))
  sample(views[0].seconds)
  return {group,controls:clouds.flatMap(cloud=>cloud.group.children.map(o=>o.name)),shown,sample}
}

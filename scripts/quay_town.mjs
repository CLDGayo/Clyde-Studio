// Static Mediterranean street. Metres, +Y up. The open promenade ends at x=roadX.
// Seeded batches preserve depth through the full move and use ordinary glTF materials.
// hill: true builds a town that climbs behind the quay, street above street, as named things: HOUSE_, TREE_ and LAMP_.
// eyes: where the cameras stand, in the scene. Each house and tree is near, middle or far (from 30 and 90 m) by its distance
// to the nearest one. The result also has height(x, z), the ground anywhere, and stairs: [{foot, head}], both as [x, z].
export function quayTown(T, scene, {
  seed=136, roadX=7, endZ=60, startZ=-300, hill=false, blocks=hill?12:9, lightOffset=-11.5,
  lampSpacing=17, origin=[0,0,0], prefix='Town',
  eyes=[[origin[0]+roadX-6,origin[1]+1.6,origin[2]+(startZ+endZ)/2]]
}={}) {
  if (![seed,roadX,endZ,startZ,lightOffset,lampSpacing,...origin].every(Number.isFinite)
    ||origin.length!==3||startZ>=endZ||lampSpacing<6||!Number.isInteger(blocks)||blocks<1)
    throw new RangeError('Invalid street dimensions')
  if(hill&&!(eyes.length&&eyes.every(p=>p.length===3&&p.every(Number.isFinite))))
    throw new RangeError('eyes needs the camera places as [x, y, z]')
  let state=seed>>>0
  const random=()=>((state=(1664525*state+1013904223)>>>0)/4294967296)
  const pick=items=>items[Math.floor(random()*items.length)]
  const root=new T.Group()
  root.name=prefix+'Street'
  root.position.fromArray(origin)
  scene.add(root)
  const stats={houses:0,lamps:0,benches:0,trees:0,planters:0,windows:0,triangles:0,draws:0,
    ...(hill&&{shapes:0,stairs:0,near:0,middle:0,far:0})}
  const texture=(data,n,style)=>{
    let map
    if (typeof document==='undefined') map=new T.DataTexture(new Uint8Array(data.buffer),n,n)
    else {
      const canvas=document.createElement('canvas')
      canvas.width=canvas.height=n
      canvas.getContext('2d').putImageData(new ImageData(data,n,n),0,0)
      map=new T.CanvasTexture(canvas)
    }
    map.name=prefix+style+'Map'
    map.anisotropy=4
    map.colorSpace=T.SRGBColorSpace
    map.wrapS=map.wrapT=T.RepeatWrapping
    map.needsUpdate=true
    return map
  }
  const tile=(style)=>{
    const n=512, data=new Uint8ClampedArray(n*n*4)
    // Build colour relief at constant physical scale, including irregular joint widths.
    const colors=Array.from({length:1024},()=>random())
    const blotch=(x,y,n)=>{   // soft patches that repeat after n cells
      const i=Math.floor(x),j=Math.floor(y),u=x-i,v=y-j,at=(a,b)=>colors[((a%n)*37+(b%n)*101+n)%1024]
      const [a,b]=[u*u*(3-2*u),v*v*(3-2*v)]
      return (at(i,j)*(1-a)+at(i+1,j)*a)*(1-b)+(at(i,j+1)*(1-a)+at(i+1,j+1)*a)*b
    }
    for (let j=0;j<n;j++) for (let i=0;i<n;i++){
      const grain=random()-.5, row=Math.floor(j/32)
      const x=(i+row%2*16+512)%512
      const u=x%32, v=j%32, tone=colors[(row*16+Math.floor(x/32))%256]
      const joint=Math.min(u,v,32-u,32-v)+grain*2
      let val
      if(style==='Tile') val=177+tone*35+21*Math.sin(u*.19635)+grain*12+(v<3?-47:v>29?18:0)
      else if(style==='Setts') val=joint<1.4?92+grain*24:176+tone*54+grain*68+(joint<3?16:0)
      else if(style==='Meadow') val=193+grain*100+tone*7+12*Math.sin(i*.098+j*.17)
      else if(style==='Stucco') val=214+grain*20+38*(blotch(i/64,j/64,8)-.5)+30*(blotch(i/16,j/128,32)-.5)+22*(blotch(i/21.34,j/21.34,24)-.5)
      else val=234+grain*31+5*Math.sin(i*.049)*Math.cos(j*.049)
      const k=(j*n+i)*4
      data[k]=data[k+1]=data[k+2]=val
      data[k+3]=255
    }
    return texture(data,n,style)
  }
  // A sprig of leaves on a clear ground, for the crowns of the hill town.
  const leafMap=()=>{
    const n=128,data=new Uint8ClampedArray(n*n*4).fill(150)
    for(let k=3;k<data.length;k+=4)data[k]=0
    for(let l=0;l<46;l++){
      const a=random()*6.283,away=Math.sqrt(random())*47,x=64+away*Math.cos(a),y=64+away*Math.sin(a),turn=a+random()*1.6-.8,tone=165+random()*90
      for(let j=-14;j<=14;j++)for(let i=-14;i<=14;i++){
        const p=i*Math.cos(turn)+j*Math.sin(turn),t=-i*Math.sin(turn)+j*Math.cos(turn)
        if((p/13)**2+(t/(5.2-p*.12))**2>1)continue
        const k=(Math.floor(y+j)*n+Math.floor(x+i))*4
        data[k]=data[k+1]=data[k+2]=tone-(Math.abs(t)<.8?28:0)
        data[k+3]=255
      }
    }
    return texture(data,n,'Leaf')
  }
  const batches=[]
  function batch(name,options={}){
    const data={name,options,p:[],c:[],uv:[],index:[]}
    batches.push(data)
    return data
  }
  const solid=batch('Trim'),tileRoof=batch('Clay',{map:tile('Tile'),roughness:.73})
  const walls=batch('Plaster',{map:tile('Plaster'),roughness:.89})
  const paving=batch('Setts',{map:tile('Setts'),roughness:.84})
  const meadow=batch('Verge',{map:tile('Meadow'),roughness:.96})
  const glass=batch('Glass',{roughness:.16,metalness:.22})
  const iron=batch('Iron',{roughness:.48,metalness:.46})
  const lamps=batch('Light',{emissive:0xfff3dc,emissiveIntensity:3.7})
  const lit=batch('Homes',{emissive:0xffc68a,emissiveIntensity:.48})
  const skin=b=>{
    if(!b.material){
      b.material=new T.MeshStandardMaterial({side:T.DoubleSide,vertexColors:true,roughness:.79,...b.options})
      b.material.name=prefix+b.name
    }
    return b.material
  }
  const paint=new T.Color()
  function polygon(b,col,points,s=1,t=1,shade=1){
    const first=b.p.length/3
    paint.set(col).multiplyScalar(shade)
    for(let i=0;i<points.length;i++){
      b.p.push(...points[i])
      b.c.push(paint.r,paint.g,paint.b)
      b.uv.push((i===1||i===2)?s:0,i>=2?t:0)
    }
    b.index.push(first,first+1,first+2)
    if(points.length===4)b.index.push(first,first+2,first+3)
  }
  // Compact primitive cache. Add transformed vertices directly to each material family.
  const cube=new T.BoxGeometry(),pole=new T.CylinderGeometry(.5,.5,1,8)
  const melon=new T.IcosahedronGeometry(.5,0),globe=new T.SphereGeometry(.5,10,7)
  const vector=new T.Vector3(),matrix=new T.Matrix4(),scale=new T.Vector3(),q=new T.Quaternion()
  function object(b,g,col,x,y,z,w,h,d,rx=0,ry=0,rz=0){
    const originIndex=b.p.length/3
    const pos=g.attributes.position,uv=g.attributes.uv
    paint.set(col)
    matrix.compose(vector.set(x,y,z),q.setFromEuler(new T.Euler(rx,ry,rz)),scale.set(w,h,d))
    for(let i=0;i<pos.count;i++){
      vector.fromBufferAttribute(pos,i).applyMatrix4(matrix)
      b.p.push(vector.x,vector.y,vector.z)
      b.c.push(paint.r,paint.g,paint.b)
      b.uv.push(uv.getX(i),uv.getY(i))
    }
    if(g.index)for (const i of g.index.array)b.index.push(originIndex+i)
    else for(let i=0;i<pos.count;i++)b.index.push(originIndex+i)
  }
  const box=(color,...args)=>object(solid,cube,color,...args)
  const shaft=(c,x,y,z,w,h)=>object(iron,pole,c,x,y,z,w,h,w)
  const cream=0xfff4e5,dark=0x302b29,metal=0x192232
  const colors=[0xdee5ca,0xdda586,0xe0a992,0xeadaa7,0xeeeeeb,0xe7b6bc,0xc7ddcf,0xc8c5d2,0xfff8ee]
  const roofColors=[0xc97755,0xb76246,0xac5843,0xc66d55,0xbd6b53]
  const trimColors=[0x285677,0x57433e,0x355740,0x444867,0x772d33,0x43577a]
  const ground=(batch,c,x,d,y,size)=>{
    polygon(batch,c,[[x,y,endZ],[x+d,y,endZ],[x+d,y,startZ],[x,y,startZ]],d/size,(endZ-startZ)/size)
  }
  ground(paving,hill?0xb8a795:0x9e9998,roadX,7,-.023,3.84)
  if(!hill)ground(meadow,0x86a758,roadX+7,19+17*blocks,-.029,2.8)
  for (const offset of [.093,6.91]) {
    for(let z=startZ;z<endZ;z+=1.6){
      const l=Math.min(1.6,endZ-z)
      box(pick([0xd3cabf,0xc1bcb2,0xbab8ae]),roadX+offset,.006,z+l/2,.17,.078,l-.008)
    }
  }
  function panel(b,color,x,y,z,w,h){
    polygon(b,color,[[x,y-h/2,z-w/2],[x,y-h/2,z+w/2],[x,y+h/2,z+w/2],[x,y+h/2,z-w/2]],w/3.2,h/3.2)
  }
  function building(row,index,x,z,length){
    stats.houses++
    const near=row===0&&z>-162, street=row===0, mid=row<3
    const tint=pick(colors),roof=pick(roofColors),shutter=pick(trimColors)
    const floors=random()<.19?3:2
    const h=floors*2.86+random()*.5
    const w=8+random()*2, peak=h+w*.172, x1=x+w, midX=x+w/2
    const z1=z-length*.5,z2=z+length*.5
    panel(walls,tint,x,h/2-.04,z,length,h+.08)
    // Gabled end walls, closed backs and projecting eaves.
    for (const [edge,sign] of [[z2,1],[z1,-1]]){
      const pts=[[x,-.08,edge],[x1,-.08,edge],[x1,h,edge],[x,h,edge]]
      const tri=[[x,h,edge],[x1,h,edge],[midX,peak,edge]]
      polygon(walls,tint,sign>0?pts:pts.reverse(),w/3,h/3,.88)
      polygon(walls,tint,sign>0?tri:tri.reverse(),w/3,(peak-h)/3,.81)
    }
    polygon(walls,tint,[[x1,-.08,z2],[x1,-.08,z1],[x1,h,z1],[x1,h,z2]],length/3,h/3)
    const eave=h-.07,over=.23
    for(const sign of [-1,1]){
      const outer=midX+sign*(w/2+over)
      const pts=[[outer,eave,z1-over],[outer,eave,z2+over],[midX,peak+.032,z2+over],[midX,peak+.032,z1-over]]
      polygon(tileRoof,roof,sign<0?pts:pts.reverse(),length/3.4,w/8)
      if(mid)box(0x613228,outer,eave-.071,z,.13,.15,length+.48)
    }
    if(mid){
      box(0x824636,midX,peak+.075,z,.23,.156,length+.52)
      box(0xb89877,midX+1.8,peak+.1,z-length*.24,.48,1.8,.58)
      box(0x853f30,midX+1.8,peak+.98,z-length*.24,.62,.137,.74)
      if(near)for (const dz of [-.14,.14])shaft(0x904838,midX+1.8,peak+1.23,z-length*.24+dz,.21,.42)
    }
    if(!mid)return
    const count=Math.max(3,Math.round(length/2.7))
    if(street){
      box(0xada398,x-.035,.22,z,.098,.46,length)
      box(cream,x-.07,h-.14,z,.21,.17,length+.12)
      if(near)for(const s of [-1,1])box(0xbab7af,x-.07,h*.48,z+s*(length/2-.2),.125,h*.95,.1)
    }
    for(let f=0;f<floors;f++){
      for(let j=0;j<count;j++){
        const cz=z1+(j+.5)*length/count, y=1.715+2.83*f
        if(f===0&&j===Math.floor(count/2)){
          panel(solid,cream,x-.105,1.24,cz,1.43,2.48)
          panel(solid,shutter,x-.115,1.17,cz,1.18,2.34)
          if(near){
            box(0xc4bbac,x-.24,.055,cz,.45,.15,1.52)
            for(const sy of [.71,1.69])box(shutter,x-.127,sy,cz,.07,.72,.86)
            object(iron,melon,0xc4974a,x-.182,1.02,cz+.435,.108,.108,.108)
          }
          continue
        }
        const on=random()<.057
        stats.windows++
        panel(solid,cream,x-.047,y,cz,1.24,1.68)
        panel(on?lit:glass,on?0xd6af74:pick([0x253441,0x283645,0x1e3137]),x-.068,y,cz,1.01,1.47)
        if(street){
          box(cream,x-.125,y-.847,cz,.31,.107,1.39)
          box(cream,x-.083,y,cz,.034,1.51,.037)
          if(near)box(cream,x-.084,y+.176,cz,.042,.041,1.06)
          for(const side of [-1,1]){
            box(shutter,x-.104,y,cz+side*.822,.087,1.54,.42)
            if(near)for(const dy of [-.57,.02,.59])box(shutter,x-.164,y+dy,cz+side*.822,.05,.08,.42)
          }
        }
        if(f===1&&j===0&&near&&index%3!==0){
          box(cream,x-.46,y-.947,cz,.97,.15,1.97)
          for(const yy of [y-.809,y-.104])box(metal,x-.91,yy,cz,.061,.066,1.91)
          for(let k=0;k<10;k++)box(metal,x-.91,y-.48,cz-.898+k*.2,.029,.8,.029)
          for(const side of [-1,1])box(metal,x-.455,y-.104,cz+.91*side,.95,.058,.047)
        }
      }
    }
    if(!near)return
    for(const side of [-1,1]){
      const end=z+side*(length/2+.044)
      for(const dx of [1.99,5.97])for(let floor=0;floor<floors;floor++){
        const y=1.64+floor*2.83
        box(cream,x+dx,y,end,1.2,1.63,.109)
        object(glass,cube,0x243344,x+dx,y,end+.059*side,1,1.41,.043)
      }
    }
  }
  // The hill town. Everything stands on one height function: u is the distance from the quay counted along the bending
  // hillside, each street is a level terrace, and the wooded land climbs on behind the last one.
  const FLOOR=2.86,FLIGHT=10.4,first=roadX+17.8,uAt=row=>row?first+(row-1)*14:roadX
  const bend=(u,z)=>Math.min(1,Math.max(0,(u-first)/70))*(5*Math.sin(z/33+u/60)+2.2*Math.sin(z/14.5))
  const land=u=>{
    const s=u-first,end=(blocks-1)*14,t=Math.min(90,Math.max(0,s-end)),k=.4+.0038*end
    if(s<=0)return 5+s/10.8*5
    return 5+.4*Math.min(s,end)+.0019*Math.min(s,end)**2+k*(t-t*t/180)
  }
  const levels=Array.from({length:blocks+1},(_,row)=>row?land(uAt(row)):0)
  const alongHill=(x,z)=>{let u=x;for(let i=0;i<12;i++)u=x-bend(u,z);return u}
  const wood=(u,z)=>land(u)+Math.min(1,Math.max(0,(u-uAt(blocks))/12))*2*Math.sin(u/11+z/17)*Math.cos(z/13-u/29)
  const flights=[],slopes=[]
  // The wood is drawn in flat triangles of about 7 m, so the ground somebody walks on is read from those.
  function drawn(x,z){
    let y
    for(const {start,n,m,z0,z1} of slopes){
      const v=(z0-z)/(z0-z1)*m,j=Math.min(m-1,Math.floor(v))
      for(let i=0,last;v>=0&&v<=m&&i<=2*n;i++){   // along x, from one side or diagonal of a triangle to the next
        const a=3*(start+j*(n+1)+Math.ceil(i/2)),b=3*(start+(j+1)*(n+1)+Math.floor(i/2))
        const here=[0,1].map(k=>meadow.p[a+k]+(meadow.p[b+k]-meadow.p[a+k])*(v-j))
        if(last&&x>last[0]&&x<=here[0])y=Math.max(y??-Infinity,last[1]+(here[1]-last[1])*(x-last[0])/(here[0]-last[0]))
        last=here
      }
    }
    return y
  }
  function height(x,z,seen){
    const u=alongHill(x,z)
    if(z>endZ||z<startZ||u>=uAt(blocks))return (seen?drawn(x,z):null)??wood(u,z)
    if(u<=roadX+7)return 0
    const flight=flights.find(f=>Math.abs(z-f.z)<1.2&&x>f.x&&x<=f.x+FLIGHT)
    if(flight)return levels[flight.row]+Math.ceil((x-flight.x)/FLIGHT*flight.steps)*flight.rise
    return levels[u<first?0:Math.floor((u-first)/14)+1]
  }
  function hillside(){
    const stucco=batch('Stucco',{map:tile('Stucco'),roughness:.9}),stone=batch('Stone',{map:paving.options.map,roughness:.92})
    const leaves=batch('Leaves',{map:leafMap(),alphaTest:.5,roughness:.75})
    // What `draw` adds to the shared lists, turned and moved, or taken out as a mesh of its own around its own origin.
    const marks=()=>batches.map(b=>[b.p.length,b.index.length])
    function placed(x,y,z,turn,draw){
      const from=marks()
      draw()
      matrix.makeRotationY(turn).setPosition(x,y,z)
      batches.forEach((b,i)=>{for(let k=from[i][0];k<b.p.length;k+=3)vector.fromArray(b.p,k).applyMatrix4(matrix).toArray(b.p,k)})
    }
    function cut(name,draw){
      const from=marks(),p=[],c=[],uv=[],index=[],skins=[],geo=new T.BufferGeometry(),soft=[]
      draw()
      batches.forEach((b,i)=>{
        const [at,start]=from[i],shift=(p.length-at)/3
        if(b.index.length===start)return
        geo.addGroup(index.length,b.index.length-start,skins.length)
        skins.push(skin(b))
        if(b===leaves)soft.push(p.length/3)
        for(const k of b.index.splice(start))index.push(k+shift)
        for(const v of b.c.splice(at))c.push(v)
        for(const v of b.uv.splice(at/3*2))uv.push(v)
        for(const v of b.p.splice(at))p.push(v)
        if(b===leaves)soft.push(p.length/3)
      })
      for(const [id,array,size] of [['position',p,3],['color',c,3],['uv',uv,2]])
        geo.setAttribute(id,new T.Float32BufferAttribute(array,size))
      geo.setIndex(index)
      geo.computeVertexNormals()
      geo.name=prefix+name
      if(soft.length){   // a crown catches the light as one round thing, not leaf by leaf
        const at=geo.attributes.position,normal=geo.attributes.normal,box=new T.Box3()
        for(let i=soft[0];i<soft[1];i++)box.expandByPoint(vector.fromBufferAttribute(at,i))
        const middle=box.getCenter(new T.Vector3()),size=box.getSize(new T.Vector3())
        for(let i=soft[0];i<soft[1];i++){
          vector.fromBufferAttribute(at,i).sub(middle).divide(size).normalize()
          normal.setXYZ(i,vector.x,vector.y,vector.z)
        }
      }
      return {geo,skins,triangles:index.length/3}
    }
    const parts=new Map()
    function stand(kind,key,draw,x,z,turn=0,y=height(x,z)){
      if(!parts.has(key))parts.set(key,cut(key,draw))
      const {geo,skins,triangles}=parts.get(key),o=new T.Mesh(geo,skins)
      const n=count[kind]=(count[kind]??0)+1
      o.name=`${kind}_${prefix}_${String(n).padStart(3,'0')}`
      o.position.set(x,y,z)
      o.rotation.y=turn
      o.castShadow=o.receiveShadow=true
      root.add(o)
      stats.triangles+=triangles
      stats.draws+=skins.length
      return o
    }
    const count={},ways=eyes.map(p=>p.map((v,i)=>v-origin[i]))
    const version=(x,y,z)=>{
      const away=Math.min(...ways.map(p=>Math.hypot(p[0]-x,p[1]-y,p[2]-z)))
      return away<30?'near':away<90?'middle':'far'
    }
    // A flat piece with its texture in metres. `shade` holds one tone, or one for each corner.
    function sheet(b,col,points,at,shade=1){
      const start=b.p.length/3
      points.forEach((point,i)=>{
        paint.set(col).multiplyScalar(shade[i]??shade)
        b.p.push(...point)
        b.c.push(paint.r,paint.g,paint.b)
        b.uv.push(...at[i])
      })
      for(let i=2;i<points.length;i++)b.index.push(start,start+i-1,start+i)
    }
    function bar(b,col,from,to,wide,shape=pole){
      const a=new T.Vector3(...from),way=new T.Vector3(...to).sub(a),long=way.length()
      matrix.compose(a.addScaledVector(way,.5),q.setFromUnitVectors(new T.Vector3(0,1,0),way.normalize()),scale.set(wide,long,wide))
      const place=matrix.clone(),start=b.p.length
      object(b,shape,col,0,0,0,1,1,1)
      for(let k=start;k<b.p.length;k+=3)vector.fromArray(b.p,k).applyMatrix4(place).toArray(b.p,k)
    }
    // A wall in the plane x=0 that looks to -x, with real openings. floors: [bottom, top, [{z,y,w,h}]].
    function wall(col,w,floors){
      const rect=(z0,y0,z1,y1)=>{
        if(z1-z0<.01||y1-y0<.01)return
        const tone=y=>y<.05?.78:y<1?.93:1
        sheet(stucco,col,[[0,y0,z0],[0,y0,z1],[0,y1,z1],[0,y1,z0]],[[z0/5,y0/5],[z1/5,y0/5],[z1/5,y1/5],[z0/5,y1/5]],[tone(y0),tone(y0),tone(y1),tone(y1)])
      }
      for(const [y0,y1,holes] of floors){
        let z=-w/2
        for(const o of holes){
          rect(z,y0,o.z-o.w/2,y1)
          rect(o.z-o.w/2,y0,o.z+o.w/2,o.y-o.h/2)
          rect(o.z-o.w/2,o.y+o.h/2,o.z+o.w/2,y1)
          z=o.z+o.w/2
        }
        rect(z,y0,w/2,y1)
      }
    }
    const pane=(b,col,x,z,y,w,h)=>sheet(b,col,[[x,y-h/2,z-w/2],[x,y-h/2,z+w/2],[x,y+h/2,z+w/2],[x,y+h/2,z-w/2]],[[0,0],[1,0],[1,1],[0,1]])
    function flowers(v,z,y,w){
      box(0xa9553a,-.17,y,z,.24,.2,w)
      const n=v==='near'?Math.round(w*7):3
      for(let i=0;i<n;i++){
        const at=z+((i+.5)/n-.5)*w*.94,big=v==='near'?1:1.7
        object(solid,melon,pick([0x3f6a34,0x55803f]),-.18+random()*.05,y+.15,at,.2*big,.2,.22*big,random()*3,random()*3)
        for(let k=0;k<(v==='near'?2:1);k++)
          object(solid,melon,pick([0xc8323f,0xe0607a,0xf3ead8]),-.2-random()*.07,y+.22+random()*.07,at+random()*.12-.06,.09*big,.08*big,.09*big,random()*3)
      }
    }
    function opening(v,o,look){
      const {z,y,w,h,kind}=o,deep=kind==='shop'?.3:.17,near=v==='near',far=v==='far'
      if(!far)for(const [a,b] of [[[-1,-1],[-1,1]],[[1,-1],[1,1]],[[-1,1],[1,1]],[[-1,-1],[1,-1]]])   // the thickness of the wall
        sheet(stucco,look.wall,[[0,y+a[1]*h/2,z+a[0]*w/2],[0,y+b[1]*h/2,z+b[0]*w/2],[deep,y+b[1]*h/2,z+b[0]*w/2],[deep,y+a[1]*h/2,z+a[0]*w/2]],[[0,0],[.3,0],[.3,.05],[0,.05]],.86)
      if(kind==='door'){
        pane(solid,look.door,deep,z,y,w,h)
        if(!far){
          for(const dy of [-.27,.2])box(look.door,deep-.02,y+dy*h,z,.05,h*.34,w*.72)
          box(0xb9ab97,-.16,.08,z,.36,.17,w+.3)
          object(iron,melon,0xb68d45,deep-.07,y-.06,z+w*.36,.08,.08,.08)
        }
        return
      }
      const glow=random()<.07,curtain=random()<.45,dark=pick([0x2a3a45,0x31434d,0x26343a]),frame=0xf1e9da
      pane(solid,frame,deep,z,y,w,h)
      const across=kind==='shop'?3:2,down=kind==='small'||far?1:kind==='shop'?1:3,gap=kind==='shop'?.07:.055
      for(let i=0;i<across;i++)for(let j=0;j<down;j++){
        const pw=(w-.08)/across-gap,ph=(h-.08)/down-gap
        pane(glow?lit:glass,glow?0xe0b577:dark,deep-.012,z+((i+.5)/across-.5)*(w-.08),y+((j+.5)/down-.5)*(h-.08),pw,ph)
      }
      if(curtain&&!far&&kind!=='shop')for(const s of [-1,1])pane(solid,0xe9dfca,deep-.02,z+s*w*.35,y+.02,w*.19,h*.88)
      if(near){   // glazing bars stand proud of the glass
        for(const s of [-1,1]){
          box(frame,deep-.03,y,z+s*(w/2-.03),.07,h,.06)
          box(frame,deep-.03,y+s*(h/2-.03),z,.07,.06,w)
        }
        box(frame,deep-.035,y,z,.06,h,.06)
      }
      if(kind==='shop'){
        box(0xb3a58f,-.03,y-h/2-.05,z,.16,.12,w+.16)
        return
      }
      if(!far)box(0xe6dac4,-.07,y-h/2-.05,z,.24,.1,w+.24)
      if(near)box(0xe6dac4,-.02,y+h/2+.09,z,.08,.15,w+.2)
      if(kind==='small')return
      const shut=random()<.14&&kind!=='french'
      for(const s of [-1,1]){
        const sz=z+s*(shut?w/4:w*.75+.05),sw=w/2-.02
        if(far)pane(solid,look.shutter,-.09,sz,y,sw,h)
        else{
          box(look.shutter,-.045,y,sz,.05,h,sw)
          const n=near?Math.round(h/.13):0
          for(let i=0;i<n;i++)box(look.shutter,-.082,y+((i+.5)/n-.5)*(h-.14),sz,.035,.045,sw-.1,0,0,.5)
        }
      }
      if(!far&&kind!=='french'&&random()<.5)flowers(v,z,y-h/2+.02,w+.05)
    }
    // One roof face from its left eave corner: `way` along the eave, `up` along the slope. hip cuts both sides to a ridge.
    function roofFace(v,col,corner,way,up,w,long,hip=0){
      const a=new T.Vector3(...corner),e=new T.Vector3(...way),s=new T.Vector3(...up),n=e.clone().cross(s)
      if(n.y<0){   // count from the other corner, so that every face looks up
        a.addScaledVector(e,w)
        e.negate()
        n.negate()
      }
      const at=(i,j,k=0)=>[0,1,2].map(d=>a.getComponent(d)+e.getComponent(d)*i+s.getComponent(d)*j+n.getComponent(d)*k)
      const face=k=>[at(0,0,k),at(w,0,k),at(w-hip,long,k),at(hip,long,k)].slice(0,w-2*hip>.01?4:3)   // four corners, or a point
      sheet(tileRoof,col,face(0),[[0,0],[w/5.76,0],[(w-hip)/5.76,long/5.76],[hip/5.76,long/5.76]],v==='far'?1:.72)
      if(v==='far')return
      sheet(solid,0x6b4a35,face(-.1),[[0,0],[1,0],[1,1],[0,1]])
      bar(solid,0x5b3f2e,at(0,0,-.05),at(w,0,-.05),.13,cube)
      const wide=v==='near'?.3:.42,step=v==='near'?.4:long,n1=Math.floor(w/wide)
      for(let c=0;c<n1;c++){
        const i=(c+.5)*w/n1,end=hip?Math.min(long,i/hip*long,(w-i)/hip*long):long
        for(let j=-.05;j<end-.05;j+=step){
          const to=Math.min(end+.04,j+step*1.1),r=w/n1*.5,tone=.8+random()*.38,lift=v==='near'?.045:.01
          const arch=(where,high)=>[[-r,0],[-r*.55,r*.62],[r*.55,r*.62],[r,0]].map(([x,y])=>at(i+x,where,y+high))
          const low=arch(j,lift),top=arch(to,0),uv=[[c*.0625,j/5.76],[c*.0625+.02,j/5.76],[c*.0625+.02,to/5.76],[c*.0625,to/5.76]]
          for(let k=0;k<3;k++)sheet(tileRoof,col,[low[k],low[k+1],top[k+1],top[k]],uv,tone)
          sheet(tileRoof,col,low,uv,tone*.55)
        }
      }
    }
    const ridge=(v,col,a,b)=>{
      if(v!=='near')return bar(solid,col,a,b,.26)
      const n=Math.round(Math.hypot(...a.map((x,i)=>x-b[i]))/.42),at=t=>a.map((x,i)=>x+(b[i]-x)*t)
      for(let i=0;i<n;i++){paint.set(col).multiplyScalar(.85+random()*.3);bar(solid,paint.getHex(),at(i/n),at((i+1.12)/n),.25+i%2*.02)}
    }
    function roof(v,kind,look,w,d,h){
      const o=.38,p=.4,col=look.roof
      if(kind==='flat'){
        sheet(paving,0xc79b7f,[[0,h,-w/2],[0,h,w/2],[d,h,w/2],[d,h,-w/2]],[[0,0],[w/4,0],[w/4,d/4],[0,d/4]])
        for(const [x,z,a,b] of [[.14,0,.24,w-.04],[d-.14,0,.24,w-.04],[d/2,w/2-.14,d-.5,.24],[d/2,.14-w/2,d-.5,.24]]){
          box(look.wall,x,h+.36,z,a,.74,b)
          if(v!=='far')box(0xd9cbb3,x,h+.76,z,a+.1,.08,b+.1)
        }
        return
      }
      const across=kind==='front'?w:d,run=across/2+o,rise=run*p,long=Math.hypot(run,rise),low=h-o*p,cos=run/long,sin=rise/long,top=low+rise
      if(kind==='front'){
        for(const s of [-1,1])roofFace(v,col,[-o,low,s*(w/2+o)],[1,0,0],[0,sin,-s*cos],d+2*o,long)
        ridge(v,col,[-o,top+.03,0],[d+o,top+.03,0])
        for(const x of [0,d])sheet(stucco,look.wall,[[x,h,x?w/2:-w/2],[x,h,x?-w/2:w/2],[x,top,0]],[[-w/10,h/5],[w/10,h/5],[0,top/5]])
        return
      }
      const hip=kind==='hip'?run:0
      roofFace(v,col,[-o,low,-w/2-o],[0,0,1],[cos,sin,0],w+2*o,long,hip)
      roofFace(v,col,[d+o,low,-w/2-o],[0,0,1],[-cos,sin,0],w+2*o,long,hip)
      ridge(v,col,[d/2,top+.03,-w/2-o+hip],[d/2,top+.03,w/2+o-hip])
      for(const s of [-1,1]){
        if(!hip){
          sheet(stucco,look.wall,[[s>0?0:d,h,s*w/2],[s>0?d:0,h,s*w/2],[d/2,top-.05,s*w/2]],[[-d/10,h/5],[d/10,h/5],[0,top/5]])
          continue
        }
        roofFace(v,col,[-o,low,s*(w/2+o)],[1,0,0],[0,sin,-s*cos],d+2*o,long,hip)
        if(v!=='far')for(const x of [-o,d+o])ridge(v,col,[x,low+.05,s*(w/2+o)],[d/2,top+.03,s*(w/2+o-hip)])
      }
    }
    function chimney(v,look,x,y,z){
      box(look.wall,x,y,z,.62,1.9,.5)
      if(v==='far')return
      box(0xcdbda3,x,y+.98,z,.8,.12,.68)
      for(const s of [-1,1])object(solid,pole,0xb0603f,x,y+1.22,z+s*.13,.19,.4,.19)
    }
    function balcony(v,z,y,w){
      const near=v==='near',out=.95
      box(0xd6c8b0,-out/2,y-.07,z,out,.14,w)
      if(v==='far')return pane(solid,0x4b4a4c,-out,z,y+.45,w,.9)
      for(const s of [-1,1]){
        box(0xc6b79d,-.3,y-.24,z+s*w*.36,.6,.2,.16)
        box(0x23262a,-out/2,y+.98,z+s*(w/2-.03),out,.05,.05)
      }
      box(0x23262a,-out+.03,y+.98,z,.05,.05,w)
      box(0x23262a,-out+.03,y+.08,z,.04,.04,w)
      const gap=near?.12:.3
      for(let k=-w/2+.03;k<w/2;k+=gap)box(0x23262a,-out+.03,y+.5,z+k,.022,.95,.022)
      for(const s of [-1,1])for(let k=gap;k<out;k+=gap)box(0x23262a,-out+k,y+.5,z+s*(w/2-.03),.022,.95,.022)
      if(near)flowers(v,z,y+.14,w*.7)
    }
    function awning(v,cloth,z,y,w){
      const n=Math.round(w/.28)
      for(let i=0;i<n;i++){
        const z0=z-w/2+i*w/n,z1=z0+w/n,col=i%2?0xf6eedd:cloth
        sheet(solid,col,[[-1.35,y-.52,z0],[-1.35,y-.52,z1],[-.03,y,z1],[-.03,y,z0]],[[0,0],[1,0],[1,1],[0,1]])
        sheet(solid,col,[[-1.36,y-.74,z0+.03],[-1.36,y-.74,z1-.03],[-1.35,y-.52,z1],[-1.35,y-.52,z0]],[[0,0],[1,0],[1,1],[0,1]])
      }
      if(v!=='far')for(const s of [-1,1])bar(iron,0x2b2b2d,[-.02,y-.75,z+s*(w/2-.05)],[-1.3,y-.53,z+s*(w/2-.05)],.04)
    }
    // Shapes seen in hill towns by the sea. w, d in metres, cols: windows on each floor, small: top windows are small,
    // out: [floor, column] with a balcony, side: a lower wing beside it.
    const SHAPES={
      shop:{w:9.4,d:8,floors:3,cols:3,roof:'side',shop:true,small:true,smoke:[4.6,-2.8]},
      pair:{w:7.6,d:8,floors:3,cols:2,roof:'side',shop:true,out:[1,1],smoke:[3.2,2.4]},
      low:{w:8.8,d:7.4,floors:2,cols:3,roof:'side',shop:true,smoke:[4.4,3]},
      gable:{w:6.8,d:8.8,floors:2,cols:2,roof:'front',smoke:[5.6,1.7]},
      tall:{w:5.6,d:7.6,floors:4,cols:2,roof:'side',out:[2,0],smoke:[4.4,1.6]},
      flat:{w:8.2,d:7.8,floors:2,cols:3,roof:'flat',small:true},
      long:{w:12.6,d:7.2,floors:2,cols:4,roof:'side',out:[1,3],smoke:[4.2,-3.6]},
      wing:{w:10.4,d:7.6,floors:3,cols:2,roof:'front',side:4.2,smoke:[5,1.2]},
      hip:{w:9,d:8.4,floors:2,cols:3,roof:'hip',out:[1,1],smoke:[4.2,3]}
    }
    const TINTS=[0xe6b78d,0xe9c46f,0xdc9c80,0xf0e6d2,0xc4cba4,0xe6b4a0,0xf0d39a,0xd8c3a2]
    const looks=(name,n)=>{
      const k=Object.keys(SHAPES).indexOf(name)
      return {wall:TINTS[(k*3+n*2+(n>1))%8],roof:[0xd9997a,0xcf8a68,0xe0a886,0xc27f62,0xd49272][(k+n)%5],shutter:[0x3f6f8c,0x6e4634,0x3d7058,0x5b7f8f,0x7a3a32][(k+2*n)%5],
        door:[0x2f5a4c,0x5a3a2a,0x2f4f68][(k+n)%3],cloth:[0xd59a2c,0x2c7f6d,0x2f58a0,0xb8403a][(k+n)%4]}
    }
    function house(v,name,look){
      const {w,d,floors,cols,roof:kind,shop,small,out,side=0,smoke}=SHAPES[name],main=w-side,h=floors*FLOOR+.25
      const block=(w,floors,cols,kind,open)=>{
        const h=floors*FLOOR+.25,brim=kind==='flat'?h+.74:h,bands=[]
        for(let f=0;f<floors;f++){
          const holes=[],y=f*FLOOR
          for(let j=0;j<cols;j++){
            const z=((j+.5)/cols-.5)*(w-.5),door=j===Math.floor(cols/2)
            if(!f&&shop)holes.push({z,y:1.28,w:door?1.25:Math.min(2.1,w/cols-.6),h:door?2.5:2.05,kind:door?'door':'shop'})
            else if(!f&&door)holes.push({z,y:1.16,w:1.15,h:2.3,kind:'door'})
            else if(open&&out?.[0]===f&&out[1]===j)holes.push({z,y:y+1.2,w:1.15,h:2.25,kind:'french'})
            else if(small&&f===floors-1&&(f+j)%2)holes.push({z,y:y+1.7,w:.75,h:.85,kind:'small'})
            else holes.push({z,y:y+1.6,w:1,h:1.45,kind:'window'})
          }
          bands.push([y,f===floors-1?brim:y+FLOOR,holes])
          for(const o of holes)opening(v,o,look)
          for(const o of holes)if(o.kind==='french')balcony(v,o.z,y+.06,2.3)
        }
        wall(look.wall,w,bands)
        for(const s of [-1,1])placed(d/2,0,s*w/2,s*Math.PI/2,()=>{   // the end walls, each with a window under the roof
          const o={z:s*d*.12,y:(floors-1)*FLOOR+1.6,w:.85,h:1.2,kind:v==='near'?'window':'small'}
          wall(look.wall,d,[[0,(floors-1)*FLOOR,[]],[(floors-1)*FLOOR,brim,[o]]])
          opening(v,o,look)
        })
        placed(d,0,0,Math.PI,()=>wall(look.wall,w,[[0,brim,[]]]))
        box(0xa99a84,d/2,-.59,0,d+.1,1.5,w+.1)
        if(v!=='far'){
          box(0xe4d6bd,-.05,h-.12,0,.16,.16,w)
          for(const s of [-1,1])if(kind!=='flat')bar(iron,0x4c3f36,[-.09,.2,s*(w/2-.16)],[-.09,h-.15,s*(w/2-.16)],.1)
        }
        roof(v,kind,look,w,d,h)
      }
      placed(0,0,-side/2,0,()=>{
        block(main,floors,cols,kind,true)
        if(shop)for(let j=0;j<cols;j++)awning(v,look.cloth,((j+.5)/cols-.5)*(main-.5),2.85,main/cols-.35)
        if(smoke)chimney(v,look,smoke[0],h+1.35,smoke[1])
      })
      if(side)placed(.6,0,main/2,0,()=>block(side,1,1,'flat',false))
    }
    // Crowns of leaf cards over a dark core, on a trunk with branches.
    function tree(v,kind){
      const tight=kind==='cypress',pot=kind==='potted',low=kind==='wood'?1.8:0,tall=tight?9:pot?1.9:6.4-low,[cards,size]=pot?[v==='near'?170:60,.4]:{near:[900,.62],middle:[210,1.05],far:[70,1.7]}[v]
      const lobes=tight?[[0,4.9,0,1.05,4.4]]:pot?[[0,1.6,0,.48,.5]]:Array.from({length:5},(_,i)=>[Math.cos(i*2.4)*1.15*(i>0),4.1-low+random()*1.3+(i?0:.5),Math.sin(i*2.4)*1.15*(i>0),1.5+random()*.35,1.25+random()*.3])
      bar(solid,0x5d4a3a,[0,-.3,0],[0,tall*.6,0],tight?.22:pot?.07:.34)
      if(pot)for(const [y,wide,high] of [[.25,.5,.5],[.5,.6,.1]])object(solid,pole,0xb5694a,0,y,0,wide,high,wide)
      if(!tight&&!pot&&v!=='far')for(const [x,y,z] of lobes.slice(1))bar(solid,0x5d4a3a,[0,2,0],[x,y,z],.14)
      for(const [x,y,z,wide,high] of lobes)object(solid,melon,0x3a4a2a,x,y,z,wide*1.15,high*1.25,wide*1.15)
      for(let i=0;i<cards;i++){
        const [x,y,z,wide,high]=lobes[i%lobes.length],h=1-2*random(),a=random()*6.283,r=Math.sqrt(1-h*h),far=.82+random()*.28
        const out=new T.Vector3(r*Math.cos(a),h,r*Math.sin(a)),near=out.clone().multiply(vector.set(wide,high,wide)).multiplyScalar(far).add(vector.set(x,y,z))
        out.x+=random()-.5;out.y+=random()*.8-.2;out.z+=random()-.5
        const side=new T.Vector3(random()-.5,random()-.5,random()-.5).cross(out).normalize(),up=out.cross(side).normalize(),s=size*(.75+random()*.5)*(tight?.8:1)/2
        const corner=(i,j)=>near.clone().addScaledVector(side,i*s).addScaledVector(up,j*s).toArray()
        sheet(leaves,pick(tight?[0x3f5a35,0x4a6640,0x35502f]:[0x6b8246,0x7b9150,0x587340,0x85965c]),[corner(-1,-1),corner(1,-1),corner(1,1),corner(-1,1)],[[0,0],[1,0],[1,1],[0,1]],.62+.42*Math.min(1,Math.max(0,(near.y-tall*.35)/(tall*.6))))
      }
    }
    const plant=(x,z,kind=random()<.3?'cypress':'round',size=.8+random()*.55)=>{
      const y=height(x,z),v=version(x,y,z),n=Math.floor(random()*2)
      stand('TREE',`${kind}_${v}_${n}`,()=>tree(v,kind),x,z,random()*6.28,y).scale.setScalar(size)
      stats.trees++
    }
    // Pieces that follow the hill: a strip between two lines, in lengths of 6 m.
    const at=(u,z,y)=>[u+bend(u,z),y,z]
    function strip(b,col,u0,y0,u1,y1,size){
      const across=Math.hypot(u1-u0,y1-y0)/size
      for(let z=endZ;z>startZ;z-=6){
        const e=Math.max(startZ,z-6)
        sheet(b,col,[at(u0,e,y0),at(u0,z,y0),at(u1,z,y1),at(u1,e,y1)],[[e/size,0],[z/size,0],[z/size,across],[e/size,across]])
      }
    }
    const spans=row=>{   // between the flights of one street
      const cuts=flights.filter(f=>f.row===row).flatMap(f=>[f.z+1.7,f.z-1.7])
      const ends=[endZ-.5,...cuts,startZ+.5]
      return Array.from({length:ends.length/2},(_,i)=>[ends[2*i],ends[2*i+1]])
    }
    for(let row=0;row<blocks-1;row++)for(let z=endZ-9-(row*13)%34;z>startZ+6;z-=38){
      const climb=levels[row+1]-levels[row],steps=Math.ceil(climb/.19)
      flights.push({row,z,x:at(uAt(row+1),z)[0]-FLIGHT,steps,rise:climb/steps})
    }
    for(let row=0;row<blocks;row++){
      const y=levels[row],u=uAt(row+1)
      strip(paving,pick([0xd8c8b2,0xcdbda8,0xe0d1ba]),row?uAt(row):roadX+7,y,u,y,3.84)
      const next=levels[row+1]
      strip(stone,0xe4d3b8,u,y,u,next,5.4)
      if(row===blocks-1)break
      for(const [from,to] of spans(row))for(let z=from;z>to;z-=6){   // the low wall along the street above
        const e=Math.max(to,z-6),mid=(z+e)/2,long=z-e
        if(long>.3)placed(at(u,mid)[0]+.14,next,mid,Math.atan2(at(u,z)[0]-at(u,e)[0],long),()=>{
          object(stone,cube,0xe4d3b8,0,.36,0,.28,.84,long+.03)
          box(0xd8cab2,0,.82,0,.36,.09,long+.03)
        })
      }
    }
    for(const {row,z,x,steps,rise} of flights){
      const run=FLIGHT/steps,y=levels[row],climb=steps*rise
      for(let i=0;i<steps;i++){
        const x0=x+i*run,y0=y+i*rise,y1=y0+rise
        sheet(stone,0xeadcc4,[[x0,y0,z-1.25],[x0,y0,z+1.25],[x0,y1,z+1.25],[x0,y1,z-1.25]],[[0,0],[.5,0],[.5,.05],[0,.05]],.8)
        sheet(stone,0xeadcc4,[[x0,y1,z-1.25],[x0,y1,z+1.25],[x0+run,y1,z+1.25],[x0+run,y1,z-1.25]],[[0,.05],[.5,.05],[.5,.1],[0,.1]])
      }
      for(const s of [-1,1]){
        const side=z+s*1.4
        for(const dz of [-.15,.15])sheet(stone,0xe4d3b8,[[x,y-.1,side+dz],[x+FLIGHT,y-.1,side+dz],[x+FLIGHT,y+climb+.8,side+dz],[x,y+.8,side+dz]],[[0,0],[FLIGHT/5.4,0],[FLIGHT/5.4,(climb+.8)/5.4],[0,.8/5.4]])
        bar(solid,0xd8cab2,[x-.1,y+.8,side],[x+FLIGHT,y+climb+.8,side],.36,cube)
        box(0xc4b49b,x-.06,y+.42,side,.42,.98,.42)
      }
      stats.stairs++
      if(row<6)lamp(at(uAt(row+1),z)[0]+.7,z-2.2)
    }
    // Houses side by side between the flights. What is left over becomes the gaps, and a tree where one fits.
    const names=Object.keys(SHAPES)
    for(let row=0;row<blocks;row++)for(const [from,to] of spans(row)){
      const line=[]
      let room=from-to,last
      for(;;){
        const fits=names.filter(n=>n!==last&&SHAPES[n].w+.3<=room&&(row||SHAPES[n].floors<3)&&(!SHAPES[n].shop||row<2||random()<.35))
        if(!fits.length)break
        line.push(last=pick(fits))
        room-=SHAPES[last].w+.3
      }
      const gap=room/Math.max(1,line.length)
      let z=from
      for(const name of line){
        const {w}=SHAPES[name],mid=z-gap/2-w/2-.15,u=row?uAt(row)+3.7:roadX+7.5,[x]=at(u,mid),y=levels[row],v=version(x,y,mid),n=Math.floor(random()*3)
        const turn=Math.atan2(at(u,mid+w/2)[0]-at(u,mid-w/2)[0],w)
        const windows=SHAPES[name].floors*SHAPES[name].cols-1   // one is the door
        stand('HOUSE',`${name}_${v}_${n}`,()=>house(v,name,looks(name,n)),x,mid,turn,y).userData={shape:name,version:v,windows}
        stats.houses++
        stats[v]++
        stats.windows+=windows
        z-=w+.3+gap
        if(!row)plant(roadX+6.3,z+gap/2,'potted',.85+random()*.3)
        if(gap>2.4)plant(at(u+2,z+gap/2)[0],z+gap/2)
      }
      if(!row&&to>startZ+1)plant(roadX+6.2,to+1.4,'round',.62)
    }
    // The hillside round and behind the town.
    function slope(u0,u1,z0,z1,trees,grove=u0){
      const n=Math.ceil((u1-u0)/7),m=Math.ceil((z0-z1)/7),start=meadow.p.length/3
      slopes.push({start,n,m,z0,z1})
      for(let j=0;j<=m;j++)for(let i=0;i<=n;i++){
        const u=u0+(u1-u0)*i/n,z=z0+(z1-z0)*j/m
        meadow.p.push(...at(u,z,wood(u,z)))
        paint.set(0x46552f).lerp(new T.Color(0x75703f),random()*.7)
        meadow.c.push(paint.r,paint.g,paint.b)
        meadow.uv.push(u/5,z/5)
        const k=start+j*(n+1)+i
        if(i<n&&j<m)meadow.index.push(k,k+1,k+n+1,k+1,k+n+2,k+n+1)
      }
      for(let i=0;i<trees;i++){
        const u=grove+2+(u1-grove-5)*random()**1.8,z=z1+(z0-z1)*random()
        plant(at(u,z)[0],z,random()<.2?'cypress':'wood',1.1+random()*.8)
      }
    }
    const crest=uAt(blocks)+92
    slope(uAt(blocks),crest,endZ+120,startZ-120,Math.round((endZ-startZ+240)*.9))
    slope(roadX-14,uAt(blocks),endZ+120,endZ,170,roadX+8)   // down into the sea
    slope(roadX-14,uAt(blocks),startZ,startZ-120,170,roadX+8)
    for(let row=0;row<blocks;row++)for(const z of [endZ,startZ]){   // the hill is cut open at both ends of each street
      const a=row?at(uAt(row),z)[0]:roadX+7,b=at(uAt(row+1),z)[0]
      sheet(stone,0xe4d3b8,[[a,levels[row]-1,z],[b,levels[row]-1,z],[b,levels[row+1]+.6,z],[a,levels[row]+.6,z]],[[0,0],[2.6,0],[2.6,1.4],[0,.3]],.9)
    }
    stats.shapes=new Set(root.children.map(o=>o.userData.shape).filter(Boolean)).size
    function lamp(x,z){
      stand('LAMP','lamp',()=>lampPost(0,0),x,z)
      stats.lamps++
    }
    return lamp
  }
  for(let row=0;row<blocks&&!hill;row++){
    for(let i=0,z=endZ;z>startZ+6;i++){
      const length=Math.min(z-startZ,8.8+random()*4.27)
      const x=roadX+10.55+row*17+random()*.94
      building(row,i,x,z-length/2,length)
      z-=length+(i%6===4?3.65:1.15)
    }
  }
  for(let row=0;row<Math.min(blocks,5)&&!hill;row++){
    for(let i=0;i<25;i++){
      const x=roadX+23+17*row,z=startZ+random()*(endZ-startZ)
      const h=4+4.22*random()
      shaft(0x655341,x,h/2,z,.45,h)
      for(let n=0;n<5;n++)object(solid,melon,pick([0x284c36,0x2b5d45,0x517747,0x304e32]),x+random()*2.9-1.45,h+random()*1.7,z+random()*2.5-1.25,4.7,2.66,4.1,.25*random(),4*random(),0)
      stats.trees++
    }
  }
  const lampPost=(x,z)=>{
    const h=3.81
    shaft(metal,x,h/2,z,.091,h)
    shaft(metal,x,.096,z,.35,.195)
    shaft(metal,x,.364,z,.19,.61)
    shaft(metal,x,h-.052,z,.22,.25)
    object(lamps,globe,0xfff6dd,x,h+.221,z,.32,.49,.32)
    shaft(metal,x,h+.462,z,.108,.085)
  }
  const lamp=hill&&hillside()
  const lampX=roadX-.26
  for(let i=Math.ceil((lightOffset-endZ)/lampSpacing);;i++){
    const z=lightOffset-i*lampSpacing
    if(z<startZ)break
    if(hill)lamp(lampX,z)
    else{
      stats.lamps++
      lampPost(lampX,z)
    }
    if(z<startZ+lampSpacing)continue
    // Painted slats, curved bench arms simplified as overlapping sections.
    const cz=z-1.73,x=lampX-.158,blue=0x295781
    for(const sign of [-1,1]){
      box(metal,x,.445,cz+sign*.79,.65,.071,.071)
      box(metal,x,.688,cz+sign*.79,.629,.071,.071)
      for(const offset of [-.245,.245])box(metal,x+offset,.34,cz+sign*.79,.063,.68,.077)
      box(metal,x+.307,.773,cz+sign*.79,.052,.62,.077,0,0,-.156)
    }
    for(let n=0;n<4;n++){
      box(blue,x-.225+n*.145,.505,cz,.136,.044,1.85)
      box(blue,x+.259+n*.017,.604+n*.125,cz,.058,.104,1.85,0,0,-.156)
    }
    stats.benches++
    for(const dz of [-4.76,-12.95]){
      const center=z+dz
      box(0x554339,x,.261,center,.66,.531,1.33)
      box(0x3f352b,x,.53,center,.618,.061,1.28)
      for(let n=0;n<10;n++)box(pick([0x8f775b,0x857057,0x94745a]),x-.35,.267,center-.6+n*.133,.06,.525,.124)
      for(let n=0;n<17;n++){
        const px=x+random()*.41-.22,pz=center+random()*1.13-.56
        object(solid,melon,0x325b29,px,.563,pz,.28,.25,.29)
        object(solid,melon,pick([0xc82f40,0xec92a6,0xfffbeb]),px,.66+.069*random(),pz,.176,.144,.162)
      }
      stats.planters++
    }
    shaft(0x3b4a52,x,.42,z-8,.52,.84)
    shaft(metal,x,.853,z-8,.57,.088)
    if(hill||i<0||i>6)continue
    const points=[]
    for(let j=0;j<=36;j++){
      const a=j/36
      points.push([lampX+11.2*a,3.697+1.17*a-.83*Math.sin(Math.PI*a),z-5*a])
    }
    for(let j=0;j<36;j++){
      const [ax,ay,az]=points[j],[bx,by,bz]=points[j+1]
      polygon(solid,dark,[[ax,ay,az],[bx,by,bz],[bx,by+.022,bz],[ax,ay+.022,az]])
      polygon(solid,[0xfff4df,0x3069a1,0xcb5a4b][j%3],[[ax,ay,az],[bx-.046,by,bz],[(ax+bx)*.5,(ay+by)*.5-.36-random()*.12,(az+bz)*.5+.098]])
    }
  }
  for(const b of batches){
    const {name,p,c,uv,index}=b
    if(!index.length)continue
    const geo=new T.BufferGeometry()
    for(const [id,array,size] of [['position',p,3],['color',c,3],['uv',uv,2]])
      geo.setAttribute(id,new T.Float32BufferAttribute(array,size))
    geo.setIndex(index)
    geo.computeVertexNormals()
    const obj=new T.Mesh(geo,skin(b))
    obj.name=prefix+name
    obj.receiveShadow=true
    obj.castShadow=name!=='Light'
    root.add(obj)
    stats.triangles+=index.length/3
    stats.draws++
  }
  return {root,animated:[],update(){},stats,...(hill&&{
    height:(x,z)=>height(x-origin[0],z-origin[2],true)+origin[1],
    stairs:flights.map(f=>({foot:[f.x+origin[0],f.z+origin[2]],head:[f.x+FLIGHT+origin[0],f.z+origin[2]]}))
  })}
}

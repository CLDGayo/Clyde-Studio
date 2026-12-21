// Static Mediterranean street. Metres, +Y up. The open promenade ends at x=roadX.
// Seeded batches preserve depth through the full move and use ordinary glTF materials.
export function quayTown(T, scene, {
  seed=136, roadX=7, endZ=60, startZ=-300, blocks=9, lightOffset=-11.5,
  lampSpacing=17, origin=[0,0,0], prefix='Town'
}={}) {
  if (![seed,roadX,endZ,startZ,lightOffset,lampSpacing,...origin].every(Number.isFinite)
    ||origin.length!==3||startZ>=endZ||lampSpacing<6||!Number.isInteger(blocks)||blocks<1)
    throw new RangeError('Invalid street dimensions')
  let state=seed>>>0
  const random=()=>((state=(1664525*state+1013904223)>>>0)/4294967296)
  const pick=items=>items[Math.floor(random()*items.length)]
  const root=new T.Group()
  root.name=prefix+'Street'
  root.position.fromArray(origin)
  scene.add(root)
  const stats={houses:0,lamps:0,benches:0,trees:0,planters:0,windows:0,triangles:0,draws:0}
  const tile=(style)=>{
    const n=512, data=new Uint8ClampedArray(n*n*4)
    // Build colour relief at constant physical scale, including irregular joint widths.
    const colors=Array.from({length:1024},()=>random())
    for (let j=0;j<n;j++) for (let i=0;i<n;i++){
      const grain=random()-.5, row=Math.floor(j/32)
      const x=(i+row%2*16+512)%512
      const u=x%32, v=j%32, tone=colors[(row*16+Math.floor(x/32))%256]
      const joint=Math.min(u,v,32-u,32-v)+grain*2
      let val
      if(style==='Tile') val=177+tone*35+21*Math.sin(u*.19635)+grain*12+(v<3?-47:v>29?18:0)
      else if(style==='Setts') val=joint<1.4?92+grain*24:176+tone*54+grain*68+(joint<3?16:0)
      else if(style==='Meadow') val=193+grain*100+tone*7+12*Math.sin(i*.098+j*.17)
      else val=234+grain*31+5*Math.sin(i*.049)*Math.cos(j*.049)
      const k=(j*n+i)*4
      data[k]=data[k+1]=data[k+2]=val
      data[k+3]=255
    }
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
  ground(paving,0x9e9998,roadX,7,-.023,3.84)
  ground(meadow,0x86a758,roadX+7,19+17*blocks,-.029,2.8)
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
  for(let row=0;row<blocks;row++){
    for(let i=0,z=endZ;z>startZ+6;i++){
      const length=Math.min(z-startZ,8.8+random()*4.27)
      const x=roadX+10.55+row*17+random()*.94
      building(row,i,x,z-length/2,length)
      z-=length+(i%6===4?3.65:1.15)
    }
  }
  for(let row=0;row<Math.min(blocks,5);row++){
    for(let i=0;i<25;i++){
      const x=roadX+23+17*row,z=startZ+random()*(endZ-startZ)
      const h=4+4.22*random()
      shaft(0x655341,x,h/2,z,.45,h)
      for(let n=0;n<5;n++)object(solid,melon,pick([0x284c36,0x2b5d45,0x517747,0x304e32]),x+random()*2.9-1.45,h+random()*1.7,z+random()*2.5-1.25,4.7,2.66,4.1,.25*random(),4*random(),0)
      stats.trees++
    }
  }
  const lampX=roadX-.26
  for(let i=Math.ceil((lightOffset-endZ)/lampSpacing);;i++){
    const z=lightOffset-i*lampSpacing
    if(z<startZ)break
    stats.lamps++
    const h=3.81
    shaft(metal,lampX,h/2,z,.091,h)
    shaft(metal,lampX,.096,z,.35,.195)
    shaft(metal,lampX,.364,z,.19,.61)
    shaft(metal,lampX,h-.052,z,.22,.25)
    object(lamps,globe,0xfff6dd,lampX,h+.221,z,.32,.49,.32)
    shaft(metal,lampX,h+.462,z,.108,.085)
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
    if(i<0||i>6)continue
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
  for(const {name,options,p,c,uv,index} of batches){
    if(!index.length)continue
    const geo=new T.BufferGeometry()
    for(const [id,array,size] of [['position',p,3],['color',c,3],['uv',uv,2]])
      geo.setAttribute(id,new T.Float32BufferAttribute(array,size))
    geo.setIndex(index)
    geo.computeVertexNormals()
    const material=new T.MeshStandardMaterial({side:T.DoubleSide,vertexColors:true,roughness:.79,...options})
    material.name=prefix+name
    const obj=new T.Mesh(geo,material)
    obj.name=material.name
    obj.receiveShadow=true
    obj.castShadow=name!=='Light'
    root.add(obj)
    stats.triangles+=index.length/3
    stats.draws++
  }
  return {root,animated:[],update(){},stats}
}

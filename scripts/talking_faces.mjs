// Talking textures use the approved portrait above the mouth on a 1000-unit face UV square.
// The original bank retains 0, 1 and 2. Generate the new textures only when requested.
export const mouths = Object.freeze({closed:3, ah:4, ee:5, oh:6, oo:7, fv:8, tongue:9, small:10})
export const emotions = ['neutral','happy','sad','angry','fearful','surprised','focused','urgent','panicked','concerned','excited','determined']

function paint(ctx, face, glasses, mouth) {
  const sad = face.speech==='concern' || ['Sadness','Worry'].includes(face.category)
  const cheerful = ['Joy','Mischief','Comedy'].includes(face.category) || face.id==='popular/classic-roblox-face'
  const center = Math.max(675,Math.min(775,face.mouthY+(glasses?(face.mouthShift??48):0)),
    (face.freckleY??0)+613,face.cheeks||face.nose||glasses?753:0)
  const ink='#29171b'
  ctx.save()
  ctx.translate(500,center)
  ctx.strokeStyle=ink
  ctx.lineWidth=17
  ctx.lineCap='round'
  ctx.lineJoin='round'
  if (mouth===mouths.closed) {
    const arc=sad?-42:cheerful?64:16
    ctx.beginPath()
    ctx.moveTo(-117,-arc*.4)
    ctx.quadraticCurveTo(0,arc,117,-arc*.4)
    ctx.stroke()
    ctx.restore()
    return
  }
  const [w,h]=({4:[135,99],5:[163,52],6:[83,99],7:[61,60],8:[121,37],9:[131,66],10:[104,45]})[mouth]
  const arc=sad?-22:cheerful?26:6
  ctx.beginPath()
  if (mouth===6 || mouth===7) ctx.ellipse(0,0,w,h,0,0,2*Math.PI)
  else {
    ctx.moveTo(-w,-arc)
    ctx.bezierCurveTo(-w,-h*1.26+arc*.4,w,-h*1.26+arc*.4,w,-arc)
    ctx.bezierCurveTo(w,h*1.36+arc*.4,-w,h*1.36+arc*.4,-w,-arc)
  }
  ctx.fillStyle='#401f29'
  ctx.fill()
  ctx.stroke()
  ctx.clip()
  // Tongue and upper teeth stay inside the lip contour, even for the small consonant poses.
  if (mouth!==7 && mouth!==8) {
    ctx.fillStyle='#de797a'
    ctx.beginPath()
    ctx.ellipse(0,mouth===9?h*.60:h*1.13,w*.76,mouth===9?h*.89:h*.62,0,0,Math.PI*2)
    ctx.fill()
  }
  if (![6,7,10].includes(mouth)) {
    const bottom=mouth===8?h*.23:mouth===5?-h*.05:-h*.53
    ctx.fillStyle='#fff4dc'
    ctx.beginPath()
    ctx.moveTo(-w,-h*2)
    ctx.lineTo(w,-h*2)
    ctx.lineTo(w,bottom-arc)
    ctx.quadraticCurveTo(0,bottom+arc*.7,-w,bottom-arc)
    ctx.fill()
  }
  ctx.restore()
}

// Import from the folder produced by face_library.mjs stage, once per speaking actor.
export async function prepareTalkingFaces(T, original, options) {
  const {prepareFaces,loadPack,picture,drawFace,skin}=await import('./popular-faces.mjs')
  const {actor,ids,color,freckles=actor==='CLYDE',glasses=actor==='GRANDPA'}=options
  if (typeof actor!=='string'||!/^[A-Za-z][A-Za-z0-9_]{0,29}$/.test(actor)) throw Error('Use a short actor ID')
  const legacy=await prepareFaces(T,original,options)
  const plates=new Map(),cache=new Map()
  const selected=new Set(ids)
  const pack=await loadPack()
  const dots=freckles?await picture(pack.overlays.freckles):null
  const tone=color==null?new T.Color(...skin[actor]):new T.Color(color)
  for(const face of pack.faces) {
    if (!selected.has(face.id)) continue
    const plate=document.createElement('canvas')
    plate.width=plate.height=512
    const ctx=plate.getContext('2d')
    ctx.scale(.512,.512)
    ctx.fillStyle='#'+tone.getHexString()
    ctx.fillRect(0,0,1000,1000)
    drawFace(ctx,face,await picture(face.file),dots,null,glasses,-1)
    plates.set(face.id,{plate,face})
  }
  function get(id,mouth=0) {
    if(mouth===0||mouth===1||mouth===2) return legacy.get(id,mouth)
    if(!plates.has(id)||!Number.isInteger(mouth)||mouth<3||mouth>10) throw RangeError('Invalid talking face or mouth')
    const key=actor+'/'+id+'/'+mouth
    if(!cache.has(key)){
      const {plate,face}=plates.get(id)
      const canvas=document.createElement('canvas')
      canvas.width=canvas.height=512
      const ctx=canvas.getContext('2d')
      ctx.drawImage(plate,0,0)
      ctx.scale(.512,.512)
      paint(ctx,face,glasses,mouth)
      const mat=legacy.get(id,0).clone()
      mat.map=new T.CanvasTexture(canvas)
      mat.map.colorSpace=T.SRGBColorSpace
      mat.map.name=mat.name=key
      mat.userData.expression={...mat.userData.expression,mouth,mouthOpen:mouth!==mouths.closed}
      cache.set(key,mat)
    }
    return cache.get(key)
  }
  return {actor,get,dispose(){
    for(const mat of cache.values()){mat.map.dispose();mat.dispose()}
    cache.clear()
    plates.clear()
    legacy.dispose()
  }}
}

// Replace one leaf mesh on a working copy. The head pivot and accessories remain untouched.
export function bakeSpeech(T, mesh, bank, {cues,expressions,fps=24,firstFrame=1,endFrame,
  visibleRanges=[[firstFrame,endFrame]]}) {
  const {actor}=bank
  if (!mesh?.parent||!mesh.isMesh||mesh.isSkinnedMesh||mesh.children.length||!mesh.geometry.attributes.uv||
      !mesh.visible||Array.isArray(mesh.material)||mesh.scale.toArray().some(n=>!Number.isFinite(n)||n<=1e-4))
    throw Error('Expected one visible, rigid face-UV mesh under the head pivot')
  if(!Number.isInteger(fps)||fps<=0||!Number.isSafeInteger(firstFrame)||firstFrame<0||!Number.isSafeInteger(endFrame)||endFrame<=firstFrame)
    throw Error('Expected an inclusive frame range')
  for(const rows of [cues,expressions]){
    if(!Array.isArray(rows)||rows[0]?.frame!==firstFrame||rows.some(({frame},i)=>
      !Number.isSafeInteger(frame)||frame>endFrame||(i>0&&frame<=rows[i-1].frame))) throw Error('Need ordered keys starting at firstFrame')
  }
  if(expressions.some(x=>!emotions.includes(x.emotion)||!x.id)) throw Error('Use planned expression IDs and manifest emotions')
  if(cues.some(x=>!Number.isInteger(x.mouth)||x.mouth<0||x.mouth>10)) throw Error('Invalid speech key')
  if(!Array.isArray(visibleRanges)||!visibleRanges.length||visibleRanges.some((r,i)=>
    !Array.isArray(r)||r.length!==2||!r.every(Number.isSafeInteger)||r[0]<firstFrame||
    r[1]<r[0]||r[1]>endFrame||(i>0&&r[0]<=visibleRanges[i-1][1]))) throw Error('Invalid visible ranges')
  const boundaries=visibleRanges.flatMap(([start,end])=>end===endFrame?[start]:[start,end+1])
  const frames=[...new Set([...cues.map(x=>x.frame),...expressions.map(x=>x.frame),...boundaries])].sort((a,b)=>a-b)
  const layers=new Map(), events=[], keys=[]
  let ei=0, ci=0, ri=0
  for(const frame of frames) {
    if(expressions[ei+1]?.frame===frame)ei++
    if(cues[ci+1]?.frame===frame)ci++
    if(frame>visibleRanges[ri]?.[1])ri++
    if(!visibleRanges[ri]||frame<visibleRanges[ri][0]){
      const previous=keys.at(-1)
      if(previous?.layer)events.push({type:'switch',frame,node:previous.layer,visible:false})
      if(!previous||previous.layer)keys.push({frame,layer:null})
      continue
    }
    const {id,emotion}=expressions[ei],{mouth}=cues[ci]
    const material=bank.get(id,mouth)
    if(!layers.has(material)){
      const layer=mesh.clone(false)
      layer.name=actor+'_Speech_'+layers.size
      layer.material=material
      layer.userData={...mesh.userData,selector:true,id,mouth}
      layers.set(material,layer)
    }
    const layer=layers.get(material).name
    const previous=events.at(-1)
    if(previous?.layer===layer && previous.emotion===emotion)continue
    events.push({type:'face',frame,actor,layer,id,emotion,mouth,open:material.userData.expression.mouthOpen})
    keys.push({frame,layer})
  }
  const nodes=[...layers.values()],names=nodes.map(n=>n.name)
  const parent=mesh.parent
  let root=parent
  while(root.parent)root=root.parent
  if(names.some(name=>root.getObjectByName(name))) throw Error('Duplicate speech layer name')
  const tracks=nodes.map(n=>{
    const times=[],values=[],scale=mesh.scale.toArray()
    let active
    for(const ev of keys){
      if(active===(ev.layer===n.name))continue
      active=ev.layer===n.name
      times.push((ev.frame-firstFrame)/fps)
      values.push(...(active?scale:[0,0,0]))
    }
    const duration=(endFrame-firstFrame)/fps
    if(times.at(-1)<duration){times.push(duration);values.push(...(active?scale:[0,0,0]))}
    n.scale.fromArray(values)
    n.updateMatrix()
    return new T.VectorKeyframeTrack(n.name+'.scale',times,values,T.InterpolateDiscrete)
  })
  // The previous R6 bank may keep sibling portraits at a tiny scale. Isolate them
  // on this working copy and restore them together after export.
  const old=parent.children.filter(n=>n===mesh||(n.isMesh&&n.userData.selector===true))
  if(old.some(n=>n.children.length))throw Error('Keep accessories on the head pivot')
  parent.remove(...old)
  parent.add(...nodes)
  return {tracks,events,names,nodes,restore(){parent.remove(...nodes);parent.add(...old)}}
}

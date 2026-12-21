// Capture world-space transforms, shared indexed geometry, source maps and time-varying GPU buffers.
import * as T from 'three';
import {open} from './stage.mjs';

// Sample an authored parametric surface directly on its UV vertices via WebGL 2.
// Two float attachments hold local xyz and the authored RGBA field. No source imagery is involved.
function fieldSampler(){
 let renderer;
 const programs=new Map();
 const cam=new T.OrthographicCamera(-1,1,1,-1,.01,2);
 function evaluate(o){
  if(!renderer){
   renderer=new T.WebGLRenderer({antialias:false});
   if(!renderer.extensions.has('EXT_color_buffer_float'))throw Error('Float color buffers unavailable');
   renderer.debug.onShaderError=(gl,program,vs,fs)=>{throw Error(gl.getShaderInfoLog(vs)+' '+gl.getShaderInfoLog(fs))};
  }
  const m=o.material,n=o.geometry.attributes.position.count,w=512,h=Math.ceil(n/w);
  let item=programs.get(o);
  if(!item){
   const vertex=m.vertexShader.replace(/gl_Position\s*=\s*projectionMatrix\s*\*\s*modelViewMatrix\s*\*\s*vec4\(\s*p\s*,\s*1\.?0*\s*\)\s*;/,
    'outPos=p;gl_Position=vec4(((vec2(gl_VertexID%512,gl_VertexID/512)+.5)/vec2(512.,'+h+'.))*2.-1.,0.,1.);gl_PointSize=1.;');
   if(!vertex.includes('outPos=p;'))throw Error('Unsupported parametric surface');
   const fragment=m.fragmentShader.replace(/gl_FragColor/g,'outShade').replace(/}\s*$/,'outCoord=vec4(outPos,1.);}');
   const mat=new T.ShaderMaterial({uniforms:m.uniforms,glslVersion:T.GLSL3,depthTest:false,depthWrite:false,
     vertexShader:'out vec3 outPos;\n'+vertex,
     fragmentShader:'in vec3 outPos;layout(location=0) out vec4 outCoord; layout(location=1) out vec4 outShade;\n'+fragment});
   const geo=o.geometry.clone();geo.setIndex(null);
   const obj=new T.Points(geo,mat);obj.frustumCulled=false;
   const rt=new T.WebGLRenderTarget(w,h,{count:2,type:T.FloatType,depthBuffer:false,minFilter:T.NearestFilter,magFilter:T.NearestFilter});
   item={rt,obj};programs.set(o,item);
  }
  const {rt,obj}=item;
  renderer.setRenderTarget(rt);renderer.render(obj,cam);
  const data=new Float32Array(w*h*4),pos=new Float32Array(3*n);
  renderer.readRenderTargetPixels(rt,0,0,w,h,data,0,0);
  for(let i=0;i<n;i++){
   if(data[4*i+3]!==1)throw Error('Invalid displacement sample '+i);
   pos.set(data.subarray(4*i,4*i+3),i*3);
  }
  renderer.readRenderTargetPixels(rt,0,0,w,h,data,0,1);
  renderer.setRenderTarget(null);
  return {pos,rgb:data.slice(0,n*4)};
 }
 return evaluate;
}

export async function capture(id,offset,count){
 const {scene,camera,entry,update,key,fps=60,width=720,height=960}=await open(id);
 if(![fps,width,height].every(n=>Number.isInteger(n)&&n>0)||Math.abs(width/height-camera.aspect)>1e-6)throw Error('Inconsistent raster or timebase');
 const N=entry.end-entry.start;
 if(offset+count>N)throw Error('Sample crosses shot end');
 const stats={meshes:0,instances:0,instanceTracks:0,particles:0,lines:0,fieldSamples:0,proxies:[],lights:0,images:0};
 const objects=new Map(),shapes=new Map(),maps=new Map(),materials=new Map(),samples=[],lights=new Map();
 let bytes=0;
 const buf=new Uint8Array(1024*1024);
 let used=0,pending=[];
 function flush(){
   if(!used)return;
   let s='';for(let i=0;i<used;i+=16384)s+=String.fromCharCode(...buf.subarray(i,Math.min(i+16384,used)));
   pending.push(btoa(s));used=0;
 }
 async function drain(){for(const s of pending)await window.storeScene(s);pending=[]}
 function save(a){
   if(!a)return null;
   const b=new Uint8Array(a.buffer,a.byteOffset,a.byteLength),where=[bytes,a.length];
   for(let i=0;i<b.length;){
    const n=Math.min(b.length-i,buf.length-used);buf.set(b.subarray(i,i+n),used);used+=n;i+=n;bytes+=n;
    if(used===buf.length)flush();
   }
   return where;
 }
 function texture(tex){
   if(!tex)return null;
   if(!maps.has(tex)){
    if(!tex.image?.toDataURL)throw Error('Expected canvas data for '+tex.name);
    const b=atob(tex.image.toDataURL('image/png').split(',')[1]);
    const data=Uint8Array.from(b,x=>x.charCodeAt(0));
    maps.set(tex,{png:save(data),repeat:tex.repeat.toArray(),offset:tex.offset.toArray(),linear:tex.colorSpace!==T.SRGBColorSpace});
    stats.images++;
   }
   return maps.get(tex);
 }
 function material(o,field){
   const m=o.material;
   if(Array.isArray(m)||o.isSkinnedMesh||o.isBatchedMesh)throw Error('Use single-material rigid meshes in transfer');
   const proxy=m.isShaderMaterial&&!field;
   const mdata={name:m.name||m.type,color:proxy?[.076,.223,.31]:m.color?.toArray()||[1,1,1],
    rough:m.roughness??(proxy?.15:.6),metal:m.metalness??(proxy?.25:0),opacity:proxy?.54:m.opacity,
    unlit:!!(m.isMeshBasicMaterial||field),vertex:!!(m.vertexColors||o.instanceColor||field),
    alpha:!!(m.alphaTest||m.transparent||proxy||field),map:texture(m.map),
    emission:m.emissive?.clone().multiplyScalar(m.emissiveIntensity).toArray()||[0,0,0]};
   const k=JSON.stringify(mdata);
   if(!materials.has(k))materials.set(k,{...mdata,id:materials.size});
   return materials.get(k).id;
 }
 const sample=fieldSampler(),aim=new T.Vector3();
 for(let local=0;local<offset+count;local++){
  update(local/(N-1),local/fps);
  if(local<offset)continue;
  if(key){
   camera.getWorldDirection(aim);aim.multiplyScalar(6).add(camera.position);
   key.target.position.set(Math.round(aim.x),Math.round(aim.y),Math.round(aim.z));
   key.position.fromArray(key.userData.dir).add(key.target.position);
  }
  scene.updateMatrixWorld(true);camera.updateMatrixWorld(true);
  const frame=local-offset;
  samples.push({index:entry.start+local,camera:camera.matrixWorld.toArray(),yfov:camera.getEffectiveFOV(),
    near:camera.near,far:camera.far,background:scene.background?.isColor?scene.background.toArray():[.15,.2,.3]});
  const visible=[];
  scene.traverseVisible(o=>{if(o.isMesh||o.isPoints||o.isLine||o.isLight)visible.push(o)});
  for(const o of visible){
   const name=o.name||o.parent?.name||o.type;
   if(o.isLight){
    if(!lights.has(o)){lights.set(o,{name,type:o.type,times:{}});stats.lights++}
    lights.get(o).times[frame]={p:o.getWorldPosition(new T.Vector3()).toArray(),intensity:o.intensity,color:o.color.toArray(),target:o.target?.getWorldPosition(new T.Vector3()).toArray()};
    continue;
   }
   const g=o.geometry,m=o.material;
   const field=m.isShaderMaterial&&m.vertexShader.includes('vec3 p;')&&m.vertexShader.includes('st=uv');
   if(!objects.has(o)){
    const type=o.isPoints?'points':o.isLineSegments?'lines':o.isLine?'line':'mesh';
    objects.set(o,{name,type,times:{},size:m.size??0});
    stats.meshes++;if(o.isInstancedMesh){stats.instances+=o.count;stats.instanceTracks++}
    if(o.isPoints)stats.particles+=g.attributes.position.count;
    if(o.isLine)stats.lines+=g.attributes.position.count;
    if(m.isShaderMaterial&&!field)stats.proxies.push(name+' shader approximated as surface');
   }
   const skey=[g.uuid,g.attributes.position.version,g.attributes.color?.version].join('-');
   if(!shapes.has(skey)){
    const attr=(a)=>a?save(Float32Array.from(a.array)):null;
    shapes.set(skey,{id:shapes.size,positions:attr(g.attributes.position),uv:attr(g.attributes.uv),rgb:attr(g.attributes.color),
      rgba:g.attributes.color?.itemSize===4,index:g.index?save(Uint32Array.from(g.index.array)):null});
   }
   const row={shape:shapes.get(skey).id,material:material(o,field),matrix:o.matrixWorld.toArray()};
   if(field){
    const {pos,rgb}=sample(o);row.pos=save(pos);row.rgba=save(rgb);stats.fieldSamples+=pos.length/3;
   }
   if(o.isInstancedMesh){
    row.instances=save(o.instanceMatrix.array.subarray(0,o.count*16));
    row.rgb=save(o.instanceColor?.array.subarray(0,o.count*3));
    row.bibs=!!g.attributes.lot;
   }
   objects.get(o).times[frame]=row;
   if(pending.length)await drain();
  }
  await drain();
 }
 flush();await drain();
 return {version:1,id,offset,count,fps,width,height,entry,stats,samples,lights:[...lights.values()],
  objects:[...objects.values()],materials:[...materials.values()],shapes:[...shapes.values()],bytes};
}

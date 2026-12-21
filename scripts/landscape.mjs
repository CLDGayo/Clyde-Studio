// Metres, Y up. Seeded fields keep topography and dressing stable across edits and cameras.
export function randomStream(seed) {
  let n=seed>>>0;
  return ()=> ((n=(Math.imul(n,1664525)+1013904223)>>>0)/4294967296);
}
export const clamp=x=>Math.max(0, Math.min(1,x));
export const ease=x=>clamp(x)**2*(3-2*clamp(x));
export function field(seed=43) {
  const rnd=randomStream(seed), samples=Float32Array.from({length:65536},rnd);
  const at=(x,y)=>samples[(x&255)+256*(y&255)];
  return function noise(x,y){
    const i=Math.floor(x),j=Math.floor(y),u=ease(x-i),v=ease(y-j);
    return (1-v)*((1-u)*at(i,j)+u*at(i+1,j))+v*((1-u)*at(i,j+1)+u*at(i+1,j+1));
  };
}
// Parametric grid with optional colour and UV fields. Winding follows du cross dv.
export function patch(T,n,m,sample) {
  const xyz=[],rgb=[],uv=[],indices=[];
  for(let j=0;j<=m;j++) for(let i=0;i<=n;i++){
    const u=i/n,v=j/m,[x,y,z,c,a=u,b=v]=sample(u,v);
    xyz.push(x,y,z); if(c) rgb.push(c.r,c.g,c.b); uv.push(a,b);
    const k=j*(n+1)+i;
    if(i<n&&j<m) indices.push(k,k+1,k+n+1,k+1,k+n+2,k+n+1);
  }
  const g=new T.BufferGeometry();
  for(const [name,data,size] of [['position',xyz,3],['color',rgb,3],['uv',uv,2]])
    if(data.length) g.setAttribute(name,new T.Float32BufferAttribute(data,size));
  g.setIndex(indices); g.computeVertexNormals(); return g;
}
export function mesh(T,parent,name,geo,mat){
  const o=new T.Mesh(geo,mat);o.name=name;parent.add(o);return o;
}
// Bake a repeatable RGB field to a portable map. Canvas needed at build time only.
export function paintedMap(T,w,h,sample,repeat=true){
  const canvas=document.createElement('canvas');canvas.width=w;canvas.height=h;
  const ctx=canvas.getContext('2d'),pix=ctx.createImageData(w,h);
  for(let j=0;j<h;j++)for(let i=0;i<w;i++){
    const k=4*(j*w+i),p=sample(i/w,j/h);
    pix.data[k]=p[0];pix.data[k+1]=p[1];pix.data[k+2]=p[2];pix.data[k+3]=255;
  }
  ctx.putImageData(pix,0,0);
  const map=new T.CanvasTexture(canvas);map.colorSpace=T.SRGBColorSpace;
  if(repeat)map.wrapS=map.wrapT=T.RepeatWrapping;
  map.anisotropy=4;return map;
}
export function skyline(T,parent,{seed=3,radius=420,relief=26,base=-6,sunU=.69}={}){
  const noise=field(seed), sky=paintedMap(T,2048,1024,(u,v)=>{
    const h=(.5-v)*Math.PI, a=clamp(h*1.8),sun=Math.hypot((u-sunU)*6.28,h-.22);
    const x=u*28,y=1/(.12+Math.max(h,0));
    let n=0;
    for(let i=1;i<=32;i*=2)n+=(noise(x*i,y*i)-.5)/Math.pow(i,.84);
    const cloud=ease((n+.02)*3.3)*clamp(h*12);
    const g=Math.exp(-sun*3),flare=130*Math.exp(-sun*19)+(sun<.031?215:0);
    return [222-a*155+40*g,225-a*88+13*g,213-a*19-40*g].map((c,i)=>
      c*(1-cloud)+cloud*(231+20*n-i*6+17*g)+flare*(1-i*.14));
  },false);
  const sphere=new T.SphereGeometry(radius,96,64);sphere.scale(-1,1,1);
  const dome=mesh(T,parent,'SkyDome',sphere,new T.MeshBasicMaterial({map:sky}));
  dome.material.name='DaySky';
  for(let j=0;j<3;j++){
    const r=radius*(.81-.17*j),c=new T.Color(['#b4c8cc','#819eac','#527782'][j]);
    const geo=patch(T,600,18,(u,v)=>{
      const a=u*2*Math.PI, theta=Math.cos(a),s=Math.sin(a);
      const peak=(.13+noise(theta*6+j,s*6)*.9+noise(theta*38,s*38)*.21+noise(theta*150,s*150)*.06);
      const height=relief*(1.45-.33*j)*peak*ease((Math.abs(theta)-.08-.14*j)*3.5);
      const d=r+noise(u*88,v*2)*13;
      return [d*theta,base+v*height,d*s,c.clone().multiplyScalar(.76+.32*noise(200*u,v*7)+.13*v)];
    });
    const mat=new T.MeshBasicMaterial({vertexColors:true,side:T.DoubleSide});
    mat.name='Haze'+j;mesh(T,parent,'Ridge'+j,geo,mat);
  }
  return dome;
}
// Batch opaque detail in material families to keep draw calls independent of instance count.
export function sceneryBatch(T,parent,name,material={}){
  const p=[],n=[],c=[],idx=[],v=new T.Vector3(),normal=new T.Matrix3();
  function place(g,color,x,y,z,w,h,d,rx=0,ry=0,rz=0){
    const q=new T.Quaternion().setFromEuler(new T.Euler(rx,ry,rz,'YXZ'));
    const a=new T.Matrix4().compose(new T.Vector3(x,y,z),q,new T.Vector3(w,h,d));
    normal.getNormalMatrix(a);
    const co=new T.Color(color),offset=p.length/3;
    const {position,normal:ns}=g.attributes;
    for(let i=0;i<position.count;i++){
      v.fromBufferAttribute(position,i).applyMatrix4(a);p.push(v.x,v.y,v.z);
      v.fromBufferAttribute(ns,i).applyNormalMatrix(normal);n.push(v.x,v.y,v.z);
      c.push(co.r,co.g,co.b);
    }
    if(g.index)for(const i of g.index.array)idx.push(i+offset);
    else for(let i=0;i<position.count;i++)idx.push(i+offset);
  }
  function flush(){
    const g=new T.BufferGeometry();
    for(const [key,values] of [['position',p],['normal',n],['color',c]])g.setAttribute(key,new T.Float32BufferAttribute(values,3));
    g.setIndex(idx);
    const mat=new T.MeshStandardMaterial({vertexColors:true,roughness:.75,...material});mat.name=name;
    return mesh(T,parent,name,g,mat);
  }
  return {place,flush};
}

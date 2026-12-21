import {RoundedBoxGeometry} from 'three/addons/geometries/RoundedBoxGeometry.js';
import {mergeGeometries} from 'three/addons/utils/BufferGeometryUtils.js';
import {field,randomStream,paintedMap,patch,mesh,sceneryBatch,ease,clamp} from './lib/landscape.mjs';
export function kit(T,scene,camera,seed=22){
 const rnd=randomStream(seed), n=field(34), cube=new T.BoxGeometry(),sphere=new T.SphereGeometry(.5,14,10),M=new Map(),p=Math.PI;
 function material(c){if(c?.isMaterial)return c;if(!M.has(c))M.set(c,new T.MeshStandardMaterial({color:c,roughness:.69}));return M.get(c)}
 function make(parent,geo,col,x,y,z,w=1,h=1,d=1,rx=0,ry=0,rz=0){
  const o=new T.Mesh(geo,material(col));o.position.set(x,y,z);o.scale.set(w,h,d);o.rotation.set(rx,ry,rz);o.castShadow=o.receiveShadow=true;parent.add(o);return o;
 }
 const box=(g,c,...a)=>make(g,cube,c,...a),ball=(g,c,...a)=>make(g,sphere,c,...a);
 const group=(g,x=0,y=0,z=0)=>{const o=new T.Group();g.add(o);o.position.set(x,y,z);return o};
 function rod(g,c,a,b,r,segments=8){
   const v=new T.Vector3(...b).sub(new T.Vector3(...a)),o=make(g,new T.CylinderGeometry(r,r,v.length(),segments),c,...a);
   o.position.addScaledVector(v,.5);o.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),v.normalize());return o;
 }
 function batch(g){
  g.updateWorldMatrix(true,true);const inv=g.matrixWorld.clone().invert(),parts=[],bins=new Map();
  g.traverseVisible(o=>{if(!o.isMesh||o.isInstancedMesh||Array.isArray(o.material)||o.morphTargetInfluences||o.material.transparent)return;
   const geo=o.geometry.index?o.geometry.toNonIndexed():o.geometry.clone();
   geo.applyMatrix4(new T.Matrix4().multiplyMatrices(inv,o.matrixWorld));const key=o.material.uuid+Object.keys(geo.attributes).sort().join();
   if(!bins.has(key))bins.set(key,{mat:o.material,gs:[],items:[]});
   const b=bins.get(key);b.gs.push(geo);b.items.push(o);
  });
  for(const b of bins.values()){
   if(b.gs.length<2)continue;
   const geo=mergeGeometries(b.gs,false);if(!geo)continue;
   for(const i of b.items)i.removeFromParent();const o=new T.Mesh(geo,b.mat);g.add(o);o.castShadow=o.receiveShadow=true;
   for(const v of b.gs)v.dispose();
  }return g;
 }
 function cam(eye,target,fov=62,roll=0){
  camera.position.fromArray(eye);camera.fov=fov;camera.up.set(0,1,0);camera.lookAt(...target);camera.rotateZ(roll);camera.updateProjectionMatrix();camera.updateMatrixWorld();
 }
 const k={T,scene,camera,seed,make,box,ball,group,rod,batch,cam};
 k.actor=skaters(k);k.whale=humpbacks(k);k.world=(mode,opt)=>winterWorld(k,mode,opt);
 return k;
}
import {skaters} from './lib/skater.mjs';
import {humpbacks} from './lib/humpback.mjs';
import {winterWorld} from './lib/glacier.mjs';

// The moment a magic thing appears: a lamp that lights what is round it, and a burst of sparks.
// Y up, metres, frames of the film.
import {clamp,ease,randomStream} from './landscape.mjs'

const LIFE=.75 // seconds until the last spark is gone

// size is the width of the thing, reach how far the sparks fly. strength is the light (W/m2) on a surface one size away.
// star marks one of the one or two biggest moments: finish_fx.apply adds its glow and star, and keys the lamp, because
// glTF cannot carry a lamp that changes.
export function magicLight(T,{name='Magic',at,color,start,fps=24,size=.15,reach=4*size,times=[.1,.1,.4],strength=36,
    sparks=160,star=false,seed=1}={}){
  const [up,hold,down]=Array.isArray(times)&&times.length===3?times:[]
  if(typeof name!=='string'||!/^[-A-Za-z0-9_]{1,50}$/.test(name)||!Array.isArray(at)||at.length!==3||!at.every(Number.isFinite)||
     color===undefined||!Number.isSafeInteger(start)||start<0||![fps,size,reach,up,down,strength].every(v=>Number.isFinite(v)&&v>0)||
     !(Number.isFinite(hold)&&hold>=0)||!Number.isInteger(sparks)||sparks<1||sparks>256||typeof star!=='boolean')
    throw Error('Invalid magic light settings')
  const random=randomStream(seed),power=strength*size*size
  const group=new T.Group()
  group.name=name
  group.position.set(...at)
  const lamp=new T.PointLight(color,0)
  lamp.name=name+'_Lamp'
  lamp.userData.kreeluxMagic={start,fps,up,hold,down,power,size,star}
  group.add(lamp)
  const geometry=new T.OctahedronGeometry(.0085*reach,1)
  const hot=new T.Color(color).lerp(new T.Color(1,1,1),.35)
  const material=new T.MeshStandardMaterial({color:0,emissive:hot,emissiveIntensity:30})
  const within=radius=>new T.Vector3().setFromSphericalCoords(radius,Math.acos(2*random()-1),2*Math.PI*random())
  const burst=Array.from({length:sparks},(_,i)=>{
    const mesh=new T.Mesh(geometry,material)
    mesh.name=name+'_Spark'+String(i).padStart(3,'0')
    mesh.userData.kreeluxParticle=true
    group.add(mesh)
    const born=.1*random()
    return {mesh,born,life:(LIFE-born)*(.6+.4*random()),from:within(.5*size*random()),
      way:within((reach-.5*size)*(.25+.75*random())),big:.6+.8*random()}
  })
  function sample(frame){
    if(!Number.isFinite(frame))throw Error('Invalid magic light frame')
    const t=(frame-start)/fps
    lamp.intensity=power*Math.min(clamp(t/up),clamp((up+hold+down-t)/down))
    for(const {mesh,born,life,from,way,big} of burst){
      const age=clamp((t-born)/life)
      // Fast out of the thing, then hanging in the air. A tiny size instead of zero keeps the matrix whole for the export.
      mesh.position.copy(from).addScaledVector(way,1-(1-age)**7)
      mesh.scale.setScalar(.0001+big*ease(10*age)*ease(2.5*(1-age)))
    }
  }
  sample(start)
  return {group,lamp,sample,controls:[lamp.name,burst[0].mesh.name],
    // Keys for its own frames and both ends of the take, first and last. A key on every frame of the film for every
    // spark makes a slow import.
    tracks(first,last){
      const own=Array.from({length:Math.ceil(LIFE*fps)+1},(_,i)=>start+i),keys=burst.map(()=>[[],[]])
      if(![first,last].every(Number.isSafeInteger)||first<0||first>start||last<own.at(-1))
        throw Error('The take must hold the whole magic light')
      const frames=[...new Set([first,...own,last])]
      for(const f of frames){
        sample(f)
        burst.forEach(({mesh},i)=>{keys[i][0].push(...mesh.position);keys[i][1].push(...mesh.scale)})
      }
      sample(start)
      return burst.flatMap(({mesh},i)=>['position','scale'].map((path,k)=>
        new T.VectorKeyframeTrack(mesh.uuid+'.'+path,frames.map(f=>(f-first)/fps),keys[i][k])))
    },
    dispose(){group.removeFromParent();geometry.dispose();material.dispose()}}
}

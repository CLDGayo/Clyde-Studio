// Actions & Stuff 1.13 SP2, minecraft:villager_v2. Fresh posed clone per sample.
// entity/dsn.json -> scgkpf/ekeawm, hzmfhl/oxxoiq. See animations/luw.json.
// dszpta and dqgmsi are real GLB tracks. The target alias uses queries, so
// supply the world target as Bedrock angles instead of inventing an eye clip.
import {restoreLids} from './villager_idle.mjs'

const samplers=new WeakMap()
function channels(clip){
  if(!samplers.has(clip))samplers.set(clip,clip.tracks.map(track=>{
    const [bone,key]=track.name.split('.')
    return {bone,key,sampler:track.createInterpolant()}
  }))
  return samplers.get(clip)
}

export function watchTarget(T,rig,target,{avoidSeconds=-1,blink=false,maxTargetYaw=180}={}){
  if(![target.x,target.y,target.z,avoidSeconds,maxTargetYaw].every(Number.isFinite)||maxTargetYaw<0)throw RangeError('Invalid villager target or time')
  const node=name=>{
    const bone=rig.getObjectByName(name)
    if(!bone)throw Error('Missing SP2 villager joint '+name)
    return bone
  }
  const root=node('root'),head=node('head'),lid=node('6q6da5k'),brow=node('egfg3jgo')
  restoreLids(T,head,lid,false,false)
  const {clamp,degToRad,radToDeg}=T.MathUtils
  const recoil=new T.Quaternion()
  if(avoidSeconds>=0){
    // ekeawm enters on q.is_avoiding_mobs. Replace random idle gestures.
    const blend=clamp(avoidSeconds/.12,0,1)
    for(const name of ['dszpta','dqgmsi']){
      const clip=rig.animations.find(c=>c.name===name)
      if(!clip)throw Error('Missing SP2 villager animation '+name)
      // rdhlqf holds its last frame. wxtfql ends at the bind pose.
      const time=Math.min(avoidSeconds,clip.duration)
      for(const {bone,key,sampler} of channels(clip)){
        const value=sampler.evaluate(time),part=node(bone)
        if(key==='quaternion'){
          const q=new T.Quaternion().slerp(new T.Quaternion().fromArray(value),blend)
          if(part===head)recoil.copy(q)
          else part.quaternion.multiply(q)
        }else if(key==='position'||key==='scale'){
          // Pupil offsets, lid scale and pupil scale are constant even at t=0.
          // Preserve these absolute tracks as well as the brow and recoil curves.
          part[key].lerp(new T.Vector3().fromArray(value),blend)
        }else throw Error('Unexpected SP2 channel '+bone+'.'+key)
      }
    }
  }
  // wreqkw is relative to the entity, not the already rotated head.
  const eye=root.worldToLocal(head.getWorldPosition(new T.Vector3()))
  eye.y+=node('ja89l_6q6').position.y
  const delta=root.worldToLocal(target.clone()).sub(eye)
  const yaw=clamp(radToDeg(Math.atan2(delta.x,-delta.z)),-maxTargetYaw,maxTargetYaw)
  const pitch=-radToDeg(Math.atan2(delta.y,Math.hypot(delta.x,delta.z)))
  const aim=new T.Quaternion().setFromEuler(new T.Euler(-degToRad(pitch*.5),-degToRad(yaw*.77),0,'ZYX'))
  // Cancel the torso turn for entity-relative aiming. Keep the source recoil.
  const parents=new T.Quaternion()
  for(let p=head.parent;p!==root;p=p.parent){
    if(!p)throw Error('Expected SP2 head under root')
    parents.premultiply(p.quaternion)
  }
  head.quaternion.copy(parents).invert().multiply(aim).multiply(recoil)
  for(const [bone,lo,hi] of [['ja89l_6q6',-1,.15],['d67l_6q6',-.15,1]]){
    const pupil=node(bone)
    // The library converter mirrors the Bedrock X translation.
    pupil.position.x-=clamp(yaw*-.0125,lo,hi)/16
    pupil.position.y-=.0125*clamp(pitch,-90,30)/16
  }
  brow.rotation.z+=degToRad(yaw*.05)
  brow.position.y+=(-.025*clamp(pitch,-45,0)+Math.abs(yaw*.001))/16
  lid.scale.y*=1-clamp(pitch*-.015,0,1)
  if(blink)lid.scale.y=2.02 // zqijur overrides previous eyelid tracks.
  return {pitch,yaw}
}

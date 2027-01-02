// Actions & Stuff 1.13, Full Experience. Apply to a fresh posed clone at each
// sample, before recording the shot. Never advance a second mixer at playback.
import {idle} from './villager_idle.mjs'

const cache = new WeakMap()
const actions = new Set(['ciducd','tculwn','hyopyb','vmmadd','lsswib','qofebb'])
const facial = new Set(['egfg3jgo','ja89l_6q6','d67l_6q6','fgk6'])
// The six SP2 idle gestures start and finish at rest. Keep the existing leg
// solver, placements and held items. The lid adapter handles the empty pivot.
function channels(T, clip) {
  if (!cache.has(clip)) {
    const result = []
    for (const track of clip.tracks) {
      const [bone, key] = track.name.split('.')
      if (!facial.has(bone) && !['head','body','waist','2jek'].includes(bone)) continue
      if (!['position','quaternion'].includes(key)) continue
      const interp = track.createInterpolant()
      const value = key === 'quaternion' ? new T.Quaternion() : new T.Vector3()
      const rest = value.clone().fromArray(interp.evaluate(0))
      if (key === 'quaternion') rest.invert()
      result.push({bone, key, interp, value, rest})
    }
    if (!result.length) throw Error('No compatible gesture tracks for '+clip.name)
    cache.set(clip, result)
  }
  return cache.get(clip)
}

// Upper-body terms from animations/luw.json, tucnmh and knxxkg.
// Retiming to the episode's planted steps replaces the game movement query.
// The legs are siblings of the waist. Their placement stays with the solver.
export function stride(rig, phase, run, blend, arms) {
  const r = Math.PI/180, a = phase*2*Math.PI
  const s = Math.sin(a), c = Math.cos(a), bob = Math.sin(2*a-22.5*r)
  const head = rig.getObjectByName('head'), body = rig.getObjectByName('body')
  head.rotation.x -= r * (run ? 1 : 6) * bob * blend
  head.rotation.z -= r * (run ? 7.25 : 5) * s * blend
  const waist = rig.getObjectByName('waist')
  if (run) waist.rotation.x += 9*r*blend
  const twist = run ? body : waist
  twist.rotation.y += r * (run ? 12 : 8) * Math.sin(a-12*r) * blend
  waist.rotation.z -= r * (run ? 3.25 : 3) * c * blend
  const rise = Math.cos(2*a)
  body.position.y += (run ? -2*rise : -1.9*rise+Math.min(0,1.25*rise))*blend/16
  if (!arms) return
  const cuff = rig.getObjectByName('2jek')
  cuff.rotation.x -= (run ? 17.5*Math.sin(2*a)-7.5 : 6.25*Math.sin(2*a-12.5*r))*r*blend
  if (!run) cuff.rotation.y -= 8*Math.sin(a-12*r)*r*blend
  cuff.position.y += (run ? .25-.5*Math.sin(2*a) : .13-.375*Math.sin(2*a))*blend/16
}

export function villagerMotion(T, rig, time, {
  gesture, localTime=time, weight=1, bodyWeight=1, armWeight=1, child=false,
  trader=false, phase, running=false, travelWeight=0
}={}) {
  if (![time,localTime,weight,bodyWeight,armWeight,travelWeight,phase??0].every(Number.isFinite) ||
      [weight,bodyWeight,armWeight,travelWeight].some(w=>w<0||w>1))
    throw RangeError('Invalid villager time or weight')
  const split = !!rig.getObjectByName('palmR')
  const arms = !split && armWeight>0
  if (!arms) bodyWeight=0
  // During approach/release the cinematic pose owns torso/cuffs. Keep the
  // ambient layer off those channels until a completely unrestrained shot.
  idle(T,rig,time,{protectBody:bodyWeight<1,protectArms:!arms||armWeight<1,child,trader})
  if (phase!=null && travelWeight && bodyWeight)
    stride(rig, phase, running, travelWeight*bodyWeight, arms && armWeight===1)
  if (!gesture) return
  const clip = rig.animations.find(c=>c.name===gesture)
  if (!clip || !actions.has(gesture)) throw Error('Missing or incompatible SP2 gesture '+gesture)
  if (localTime<0 || localTime>clip.duration) return
  for (const {bone,key,interp,value,rest} of channels(T,clip)) {
    const node = rig.getObjectByName(bone)
    if (!node) throw Error('Missing SP2 joint '+bone)
    let k = weight
    if (bone==='body'||bone==='waist') k *= bodyWeight
    if (bone==='2jek') k *= arms ? armWeight*bodyWeight : 0
    if (!k) continue
    value.fromArray(interp.evaluate(localTime))
    if (key==='quaternion') {
      value.premultiply(rest).normalize()
      node.quaternion.multiply(new T.Quaternion().slerp(value,k))
    } else node.position.addScaledVector(value.sub(rest),k)
  }
}

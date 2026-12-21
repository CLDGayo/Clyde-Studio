// +X faces the wall, +Y climbs. Mount the returned root in a static local frame.
// Pass a fresh ensemble root created with {carrier:null}. The chosen actor is
// reparented and directed by this action, independently of the walk cycle.
import {createEnsemble,solveTwoLink} from './ensemble.mjs'
const ease=x=>{x=Math.min(1,Math.max(0,x));return x*x*x*(10+x*(-15+6*x))}
const wave=(s,a,b)=>ease((s-a)/(b-a))
const {abs,sin,cos,PI}=Math

export function createLadderMotion(T, {ensemble, actor='Marin', steps=8, beat=.5, rise=.286, first='R'}={}) {
  if(!Number.isSafeInteger(steps)||steps<1||steps>1000||!(beat>0)||!Number.isFinite(beat)||
      !Number.isFinite(rise)||rise<=0||!['R','L'].includes(first)) throw new RangeError('Invalid climbing route')
  const cast=ensemble||createEnsemble(T,{carrier:null})
  const person=cast.root.getObjectByName(actor+'_Root')
  if(!person||person.getObjectByName('Ring_Hanger'))throw Error('Choose an unencumbered actor')
  const rig=n=>person.getObjectByName(actor+'_'+n)
  const root=new T.Group()
  root.name=actor+'_LadderRoute'
  root.add(person)
  const chest=rig('Chest'), hips=rig('Hips'), head=rig('Head')
  // Leave room for the overhanging cap during the upward glance.
  if (rig('Visor')) head.position.x -= .05
  const materials={}
  function box(id,color,x,y,z,w,h,d) {
    materials[color]??=new T.MeshStandardMaterial({color,roughness:.57})
    const mesh=new T.Mesh(new T.BoxGeometry(w,h,d),materials[color])
    mesh.name=actor+'_'+id
    mesh.position.set(x,y,z)
    mesh.castShadow=mesh.receiveShadow=true
    root.add(mesh)
    return mesh
  }
  const n=steps+9
  const rungs=Array.from({length:n},(_,i)=>box('Rung_'+i,'#bd905d',0,(i-1)*rise,0,.076,.08,1.54))
  for(const s of [-1,1]){
    box('Rail_'+s,'#a7442b',0,(n-3)*rise/2,s*.753,.14,n*rise,.091)
    for(let k=0;k<n;k+=3){
      box('Bracket_'+s+'_'+k,'#545867',.255,(k-1)*rise,s*.753,.488,.084,.086)
      box('Bolt_'+s+'_'+k,'#f0ce91',-.077,(k-1)*rise,s*.753,.029,.046,.048)
    }
  }
  const chains=[]
  for(const side of ['R','L']) for(const arm of [true,false]){
    const part=n=>rig(n+'_'+side)
    const base=part(arm?'Shoulder':'Hip'), mid=part(arm?'Elbow':'Knee'), end=part(arm?'Hand':'Ankle')
    if (arm) part('Thumb').position.y=.101
    const contact=new T.Group()
    contact.name=actor+'_'+(arm?'PalmPin_':'ShoePin_')+side
    // Witness at the palm front or in the flat contact patch beneath the toe.
    contact.position.set(arm?.108:.205,arm?0:-.120,0)
    end.add(contact)
    chains.push({side,arm,base,mid,end,contact,upper:mid.position.length(),lower:end.position.length()})
  }
  const lean=-.158
  function update(time) {
    if(!Number.isFinite(time))throw TypeError('Expected absolute seconds')
    const phase=Math.max(0,Math.min(steps,time/beat))
    const step=Math.min(Math.floor(phase),steps-1), u=phase-step
    const leading=(step%2===0)?first:(first==='R'?'L':'R')
    const body=wave(u,.49,.895)
    person.position.set(-.681+.013*sin(PI*body),0,0)
    hips.position.set(0,.85+(step+body)*rise,0)
    chest.rotation.set(0,0,lean)
    head.rotation.set(0,-.19+.078*sin(phase*PI),-.072+.073*cos((phase-.09)*2*PI))
    rig('HairSwing').rotation.z=.085*sin((phase-.3)*2*PI)
    for(const l of chains) {
      const active=l.side===leading
      const f=active?(l.arm?(u-.015)/.391:(u-.427)/.548):0
      const available=f>0&&f<1
      const stride=wave(f,.15,.81)
      const arc=wave(f,0,.22)-wave(f,.78,1)
      const firstIndex=step+(active?0:1)+(l.arm?4:0)
      const reach=firstIndex+2*stride
      const x=l.arm?-.146-.169*arc:-.205-.14*arc
      const y=reach*rise+(l.arm?0:.16+.024*arc)
      const baseX=person.position.x+(l.arm?-sin(lean)*l.base.position.y:0)
      const baseY=hips.position.y+(l.arm?cos(lean)*l.base.position.y:0)
      const ik=solveTwoLink(x-baseX,y-baseY,l.upper,l.lower,l.arm?-1:1)
      l.base.rotation.z=ik.a-(l.arm?lean:0)
      l.mid.rotation.z=ik.b
      l.end.rotation.z=-ik.a-ik.b
      l.error=ik.error
      l.rung=available?null:rungs[1+firstIndex+(f>=1?2:0)]
    }
    return root
  }
  function measure() {
    root.updateWorldMatrix(true,true)
    const contacts=[]
    let reachMiss=0
    for(const l of chains) {
      reachMiss=Math.max(reachMiss,l.error)
      if(!l.rung)continue
      const actual=l.contact.getWorldPosition(new T.Vector3())
      const pin=l.rung.localToWorld(new T.Vector3(l.arm?-.038:0,l.arm?0:.04,l.base.position.z))
      contacts.push({marker:l.contact.name,kind:l.arm?'hand':'foot',rung:l.rung.name,
        actual:actual.toArray(),anchor:pin.toArray(),error:actual.distanceTo(pin)})
    }
    return {contacts,reachMiss,hips:hips.getWorldPosition(new T.Vector3()).toArray()}
  }
  update(0)
  return {root,update,measure,duration:steps*beat,rungs}
}

// Two block rigs, +Y up. Both soles leave the lower support while the
// rescuer remains planted. The two contact chains are solved independently.
import {createEnsemble,solveTwoLink} from './ensemble.mjs'
const smooth=x=>{x=Math.max(0,Math.min(1,x));return x*x*x*(10+x*(-15+6*x))}
export function createRescueMotion(T,{helper='Pax',climber='Nia',height=.48,seconds=4}={}){
  if(helper===climber||![height,seconds].every(n=>Number.isFinite(n)&&n>0)) throw RangeError('Invalid support change')
  const root=new T.Group()
  root.name='RescuePair'
  function block(name,x,y,w,h,c){
    const b=new T.Mesh(new T.BoxGeometry(w,h,2.08),new T.MeshStandardMaterial({color:c,roughness:.72}))
    b.name=name;b.position.set(x,y,0);b.receiveShadow=b.castShadow=true;root.add(b);return b
  }
  const deck=block('RescueDeck',-.76,height-.11,2.49,.22,0xa16c45)
  block('FrontEdge',-.76,height-.12,2.49,.074,0x633c2e).position.z=.009
  block('PierWall',-.82,height-1.1,2.38,1.76,0xb8865d)
  const low=block('RescueStep',1.092,-.07,.61,.14,0xd19960)
  block('StepBase',1.127,-.85,.47,1.56,0x73452b)
  const cast=createEnsemble(T,{carrier:null})
  const players=[helper,climber].map((name,i)=>{
    const get=k=>cast.root.getObjectByName(name+'_'+k)
    const obj=get('Root')
    if(!obj)throw Error('Unknown rig '+name)
    const person={obj,hips:get('Hips'),chest:get('Chest'),head:get('Head'),brows:[get('Brow_L'),get('Brow_R')],mouth:get('Mouth'),eyes:[get('Lid_L'),get('Lid_R')]}
    obj.rotation.y=i?Math.PI:0
    person.chest.rotation.set(0,0,0)
    person.legs=[]
    for(const side of ['R','L']){
      const part=s=>get(s+'_'+side)
      person.legs.push({hip:part('Hip'),knee:part('Knee'),ankle:part('Ankle'),sole:part('Sole')})
      const arm={top:part('Shoulder'),mid:part('Elbow'),end:part('Hand')}
      if(side===(i?'L':'R')){
        const pin=new T.Group()
        pin.name=name+'_GripFace';pin.position.set(.108,0,0)
        arm.end.add(pin)
        // Keep the raised thumb clear of the palm contact plane.
        person.thumb=part('Thumb')
        person.thumb.userData.animated=true
        person.contact={...arm,pin}
      } else person.free=arm
    }
    root.add(obj)
    return person
  })
  let engaged=false, reachMiss=0
  function update(t){
    if(!Number.isFinite(t))throw TypeError('Expected finite time')
    const s=t*4/seconds, e=(a,b)=>smooth((s-a)/(b-a))
    const approach=e(.12,.84),release=e(2.72,3.35),hold=approach-release
    const brace=e(.55,1.05)-e(1.05,1.89),lift=e(1.11,1.86),cross=e(1.89,2.34)
    const land=e(2.25,2.53)-e(2.53,2.91),easeOut=e(2.62,3.58)
    const xs=[-.56,1.035-.733*cross]
    const ys=[height+.96-.126*brace-.042*land,.948-.096*brace+height*lift+.054*(lift-e(2.3,2.57))-.091*land]
    const gripX=(xs[0]+xs[1])/2,gripY=(ys[0]+ys[1])/2+.55+.079*lift-.095*cross
    engaged=s>=.84&&s<=2.72;reachMiss=0
    for(const [i,p] of players.entries()){
      p.obj.position.set(xs[i],0,0);p.hips.position.set(0,ys[i],0)
      const dir=i?-1:1
      const lean=.26*hold*(1-cross)
      p.chest.rotation.z=-lean
      const x=.19*(1-hold)+((gripX-xs[i])*dir-.108)*hold-.566*Math.sin(lean)
      const y=-.566*(1-hold)+(gripY-ys[i]-.566)*hold+.566*(1-Math.cos(lean))
      p.thumb.position.set(i ? .066+.012*hold : .062+.052*hold, i ? .015 : .157, i ? -.144 : -.03)
      p.thumb.scale.x=i ? 1.12 : 1+1.1*hold
      const a=p.contact,arm=solveTwoLink(x,y,-a.mid.position.y,-a.end.position.y,-1)
      a.top.rotation.z=arm.a+lean;a.mid.rotation.z=arm.b;a.end.rotation.z=-arm.a-arm.b
      reachMiss=Math.max(reachMiss,arm.error)
      p.free.top.rotation.z=-.44-(i?.72:.41)*brace+.2*(lift-e(2,2.63))
      p.free.mid.rotation.z=.59+.22*land;p.free.end.rotation.z=-.22
      p.head.rotation.set(.016*land,dir*(-.32-.47*easeOut),dir*(-.27+.18*lift+.11*easeOut)-.122*land)
      p.mouth.scale.y=.088-.064*easeOut+.018*brace
      for(const [j,brow]of p.brows.entries()){
        brow.rotation.x=(j?-1:1)*(.31-.29*easeOut)
        p.eyes[j].scale.y=1-.9*(e(2.51+.16*i,2.59+.16*i)-e(2.59+.16*i,2.7+.16*i))
      }
      for(const [j,l] of p.legs.entries()){
        const leave=1.13+j*.12,arrive=2.49+j*.11
        const up=e(leave,1.83+j*.045)
        const foot=i?(height+.09)*up-.09*e(2.34,arrive):height
        l.support=!i||s>=arrive?deck:s<=leave?low:null
        const leg=solveTwoLink(0,foot+.12-ys[i],-l.knee.position.y,-l.ankle.position.y)
        l.hip.rotation.z=leg.a;l.knee.rotation.z=leg.b;l.ankle.rotation.z=-leg.a-leg.b
        reachMiss=Math.max(reachMiss,leg.error)
      }
    }
    return root
  }
  function measure(){
    root.updateWorldMatrix(true,true)
    const world=o=>o.getWorldPosition(new T.Vector3())
    const gripGap=world(players[0].contact.pin).distanceTo(world(players[1].contact.pin))
    const feet=[]
    for(const p of players)for(const l of p.legs)if(l.support){
      const local=l.support.worldToLocal(world(l.sole))
      const {width,height:h,depth}=l.support.geometry.parameters
      feet.push({foot:l.sole.name,surface:l.support.name,error:Math.hypot(local.y-h/2,Math.max(0,Math.abs(local.x)-width/2),Math.max(0,Math.abs(local.z)-depth/2)),position:local.toArray()})
    }
    return {engaged,gripGap,feet,reachMiss}
  }
  update(0)
  return {root,update,measure,duration:seconds}
}

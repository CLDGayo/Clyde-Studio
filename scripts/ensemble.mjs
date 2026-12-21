// Three.js, +Y up, +X travel. All motion is in transforms so it can be baked
// to GLB without runtime solvers, per-frame geometry edits or video textures.
const { sin, cos, PI, acos, hypot, atan2 } = Math
const TAU = PI * 2
const clamp = (x, a, b) => Math.min(b, Math.max(a, x))
const ease = x => x*x*x*(10 + x*(-15 + 6*x))
const fade = (t, a, b) => ease(clamp((t-a)/(b-a), 0, 1))

// Local -Y is the rest axis. Keep both links at their authored lengths,
// including a bounded, inspectable result when the target is unreachable.
export function solveTwoLink(x, y, upper, lower, pole = 1) {
  if (![x, y, upper, lower].every(Number.isFinite) || upper <= 0 || lower <= 0)
    throw new RangeError('Expected finite target and positive link lengths')
  const r = hypot(x, y)
  const reach = clamp(r, Math.max(1e-9, Math.abs(upper-lower)), upper+lower)
  const a = atan2(x, -y) + pole * acos(clamp((reach*reach + upper*upper - lower*lower)/(2*reach*upper), -1, 1))
  const b = -pole * acos(clamp((reach*reach-upper*upper-lower*lower)/(2*upper*lower), -1, 1))
  return {a, b, error: Math.abs(r - reach)}
}

// A stance owns exactly one ground coordinate until its toe leaves.
// The opposite foot uses the same clock shifted by one half-cycle.
export function stepTarget(t, lane, offset) {
  const {period, phase, x0, speed, run} = lane
  const duty = run ? .435 : .584
  const cycle = t/period + phase + offset
  const p = cycle - Math.floor(cycle)
  const stride = period * speed
  const pin = x0 + (Math.floor(cycle) - phase - offset + duty/2)*stride
  const a = clamp((p-duty)/(1-duty), 0, 1), lift = sin(PI*a)**2
  const pitch = -.21 * sin(TAU*a) * lift
  return {
    phase: p, planted: p <= duty, pitch,
    pin, x: pin + ease(a)*stride,
    y: .12 + (run ? .19 : .102)*lift + .27*Math.abs(sin(pitch))
  }
}

export const beachLanes = [
  {name:'Marin', x0:-5, z:0, speed:1, period:1.01, phase:.03, run:false},
  {name:'Pax', x0:-7.1, z:-1.48, speed:1.14, period:.89, phase:.63, run:false},
  {name:'Nia', x0:-1.65, z:-1.48, speed:.85, period:1.11, phase:.24, run:false},
  {name:'Kit', x0:-10.9, z:-3.45, speed:1.33, period:.667, phase:.72, run:true},
  {name:'Reef', x0:-5.53, z:-3.45, speed:1.62, period:.71, phase:.11, run:true}
]
const palettes = [
  // Skin, hair, outer fabric, contrast, shorts, shoes.
  ['#f4b182','#552739','#f14426','#ffd741','#1d3950','#ea472e'],
  ['#99533e','#2d1925','#008994','#e0faff','#153553','#008994'],
  ['#ffd1a6','#9e522a','#7054ce','#ffbed5','#483a79','#d04881'],
  ['#c98451','#31253a','#f5ac25','#035062','#2b4351','#ec632a'],
  ['#e3a16f','#30202a','#17427d','#f9f3e0','#4a8395','#143654']
]

export function createEnsemble(T, {lanes = beachLanes, liftAt = 5.5, carrier = 'Marin'} = {}) {
  if (!Number.isFinite(liftAt) || !lanes.length || new Set(lanes.map(l=>l.name)).size !== lanes.length)
    throw new RangeError('Expected a finite lift time and unique actor names')
  const geom = new Map(), materials = new Map()
  function cached(bank, id, factory) {
    if (!bank.has(id)) bank.set(id, factory())
    return bank.get(id)
  }
  function group(parent, name, x=0,y=0,z=0, moving=false) {
    const o = new T.Group()
    o.name = name
    o.position.set(x,y,z)
    if (moving) o.userData.animated = true
    parent?.add(o)
    return o
  }
  function mesh(parent, name, shape, color, x,y,z, roughness=.49) {
    const mat = cached(materials, color+'_'+roughness, () => {
      const m = new T.MeshStandardMaterial({color,roughness})
      m.name = 'Ensemble_'+color.slice(1)+'_'+Math.round(100*roughness)
      return m
    })
    const o = new T.Mesh(shape, mat)
    o.name = name
    o.position.set(x,y,z)
    o.castShadow = o.receiveShadow = true
    parent.add(o)
    return o
  }
  // Rounded corners made with the core package alone. The central faces stay flat.
  function block(p,name,c,x,y,z,w,h,d,bevel=.013) {
    const shape = cached(geom, [w,h,d,bevel].join('_'), () => {
      if (!bevel) return new T.BoxGeometry(w,h,d)
      const b = Math.min(w*.44,h*.44,d*.44,bevel)
      const g = new T.BoxGeometry(w,h,d,3,3,3)
      const {position,normal} = g.attributes
      const v = new T.Vector3(), n = new T.Vector3()
      for(let i=0; i<position.count; ++i) {
        v.fromBufferAttribute(position,i)
        n.set(0,0,0)
        for(const [axis,size] of [['x',w],['y',h],['z',d]]) {
          if (Math.abs(v[axis]) > size*.4) n[axis] = Math.sign(v[axis])
          v[axis] = Math.sign(v[axis]) * (size/2-b)
        }
        n.normalize()
        v.addScaledVector(n,b)
        position.setXYZ(i,v.x,v.y,v.z)
        normal.setXYZ(i,n.x,n.y,n.z)
      }
      return g
    })
    return mesh(p,name,shape,c,x,y,z)
  }
  function oval(p,name,c,x,y,z,w,h,d) {
    const o = mesh(p,name,cached(geom,'orb',()=>new T.SphereGeometry(.5,12,8)),c,x,y,z)
    o.scale.set(w,h,d)
    return o
  }
  const cream='#fff5e4', dark='#201829', white='#fffdf5'
  const root = group(null,'KRE_Ensemble')
  const players = []
  let buoy
  function ring(chest, socket) {
    const hanger=group(chest,'Ring_Hanger',0,0,0,true)
    const grip=block(hanger,'Ring_Grip','#293b48',0,0,0,.32,.055,.06)
    for(const s of [-1,1]){
      const arm=block(hanger,'Ring_Lug_'+s,'#3b4850',s*.138,-.057,.085,.043,.046,.22)
      arm.rotation.x=.59
    }
    const center=group(hanger,'RescueRing',0,-.431,.155)
    for (let i=0;i<8;++i) {
      const arc= (i%2===0 ? .318 : .182)*PI
      const shape=cached(geom,'band'+arc,()=>new T.TorusGeometry(.304,.097,14,14,arc+.003))
      const band=mesh(center,'Ring_Band_'+i,shape,i%2===0?'#fc3d14':white,0,0,0,.28)
      band.rotation.z=i*PI/4-arc/2
      if (i%2===1) {
        const a=i*PI/4
        const knot=block(center,'Ring_Knot_'+i,'#26374b',cos(a)*.398,sin(a)*.398,0,.074,.056,.055)
        knot.rotation.z=a
      }
    }
    mesh(center,'Ring_Line',new T.TorusGeometry(.422,.011,6,64),cream,0,0,0)
    buoy={hanger,grip,socket,center}
  }
  function actor(lane,index) {
    const {name,x0,z,speed,phase,period,run}=lane
    if (!/^[a-zA-Z][a-zA-Z0-9_]*$/.test(name) ||
        ![x0,z,speed,phase,period].every(Number.isFinite) || period <= 0)
      throw new RangeError('Each lane needs a stable node name and finite timing and positions')
    const role=index%palettes.length
    const [skin,hair,coat,trim,pants,shoe]=palettes[role]
    const id=s=>name+'_'+s
    const lead=name===carrier
    const base=group(root,id('Root'),x0,0,z,true)
    const pelvis=group(base,id('Hips'),0,.93,0,true)
    const chest=group(pelvis,id('Chest'),0,0,0,true)
    block(chest,id('Torso'),coat,0,.323,0,.397,.67,.697,.036)
    block(chest,id('Collar'),trim,0,.646,0,.342,.045,.391)
    block(chest,id('Hem'),pants,0,.037,0,.405,.079,.692)
    block(chest,id('Zip'),dark,.207,.348,0,.022,.588,.035,.004)
    block(chest,id('ZipPull'),cream,.222,.562,0,.026,.058,.031,.004)
    if(lead) {
      // Raised flotation panels, zipper, and reflective bands on both sides.
      for (const sign of [-1,1]) {
        const q=sign===1?'R':'L'
        block(chest,id('Vest_'+q),trim,.216,.378,sign*.17,.068,.524,.265,.027)
        block(chest,id('Reflect_'+q),white,.253,.441,sign*.17,.011,.075,.252,.003)
        block(chest,id('Strap_'+q),'#293b48',.252,.265,sign*.17,.022,.064,.272,.004)
      }
      block(chest,id('Buckle'),dark,.268,.265,0,.03,.09,.121)
      block(chest,id('BackTab'),trim,-.205,.42,0,.024,.129,.65)
    } else {
      for (let i=0;i<2;++i) {
        const tag=id('Chevron_'+i)
        block(chest,tag,trim,.206,.386-i*.099,0,.015,.058,.655,.005).rotation.x=role%2?.16:0
      }
    }
    const head=group(chest,id('Head'),.002,.937,0,true)
    block(head,id('Face'),skin,0,0,0,.53,.555,.594,.075)
    const eyes=[],brows=[],limbs=[]
    const mouth=oval(head,id('Mouth'),dark,.267,-.112,0,.014,.057,.12)
    mouth.userData.animated=true
    const lip=oval(head,id('Tongue'),'#e76363',.273,-.126,0,.007,.023,.061)
    lip.userData.animated=true
    for (const sign of [-1,1]) {
      const side=sign===1?'R':'L'
      const tag=s=>id(s+'_'+side)
      oval(head,tag('Ear'),skin,.005,-.02,sign*.296,.09,.123,.068)
      const pivot=group(head,tag('Lid'),.266,.005,sign*.124,true)
      oval(pivot,tag('Eye'),dark,0,0,0,.018,.094,.05)
      oval(pivot,tag('Glint'),white,.009,.02,.006,.005,.019,.015)
      eyes.push(pivot)
      const brow=block(head,tag('Brow'),hair,.267,.092,sign*.124,.014,.025,.102)
      brow.userData.animated=true
      brows.push(brow)
      if(lead || role===2){
        oval(head,tag('Blush'),'#e99073',.265,-.077,sign*.169,.008,.031,.062)
        for(let i=0;i<3;i++) oval(head,tag('Freckle'+i),'#ae624c',.269,-.073+.011*(i%2),sign*(.147+i*.022),.007,.01,.01)
      }
      block(head,tag('Temple'),hair,-.042,.113,sign*.284,.334,.203,.088,.032)
      // Shoulder, elbow, wrist and knuckle. Spine yaw takes the arm with it.
      const shoulder=group(chest,tag('Shoulder'),0,.566,sign*.505,true)
      const elbow=group(shoulder,tag('Elbow'),0,-.337,0,true)
      const hand=group(elbow,tag('Hand'),0,-.34,0,true)
      block(shoulder,tag('Sleeve'),coat,0,-.119,0,.265,.407,.264,.03)
      block(shoulder,tag('SleeveTape'),trim,0,-.218,0,.272,.071,.269)
      block(elbow,tag('Arm'),skin,0,-.102,0,.214,.316,.222,.033)
      block(elbow,tag('Wristband'),role%2?trim:pants,0,-.227,0,.228,.063,.234)
      block(hand,tag('Palm'),skin,0,0,0,.216,.201,.212,.038)
      block(hand,tag('Thumb'),skin,.095,.018,-sign*.054,.069,.113,.076,.026)
      const thigh=group(pelvis,tag('Hip'),0,0,sign*.184,true)
      const knee=group(thigh,tag('Knee'),0,-.461,0,true)
      const ankle=group(knee,tag('Ankle'),0,-.454,0,true)
      block(thigh,tag('Shorts'),pants,0,-.187,0,.343,.47,.325,.027)
      block(thigh,tag('SideTape'),trim,0,-.205,sign*.164,.046,.395,.011,.003)
      block(thigh,tag('Cuff'),pants,0,-.394,0,.349,.063,.329,.012)
      block(knee,tag('Shin'),role===2?pants:skin,0,-.169,0,.281,.462,.279,.027)
      block(knee,tag('Sock'),cream,0,-.339,0,.29,.159,.29)
      block(knee,tag('SockStripe'),shoe,0,-.29,0,.295,.027,.295,.007)
      block(ankle,tag('Sneaker'),shoe,.029,-.011,0,.428,.141,.312,.028)
      block(ankle,tag('Toe'),cream,.181,-.025,0,.133,.104,.309,.024)
      block(ankle,tag('Outsole'),cream,.04,-.095,0,.434,.05,.315,.013)
      const sole=group(ankle,tag('Sole'),0,-.120,0)
      const corners = [-.177,.257].map((x,i)=>group(sole,tag('OutsolePoint'+i),x,0,0))
      if(lead&&sign===1) ring(chest,hand)
      limbs.push({sign,shoulder,elbow,hand,thigh,knee,ankle,sole,corners,leadHand:lead&&sign===1})
    }
    block(head,id('Hair'),hair,-.048,.22,0,.505,.209,.642,.07)
    block(head,id('Nape'),hair,-.245,.083,0,.117,.342,.59,.049)
    const follow=group(head,id('HairSwing'),-.255,.127,0,true)
    if (lead||role===4) {
      const peak=lead?coat:trim
      block(head,id('Cap'),peak,-.017,.304,0,.586,.179,.675,.071)
      block(head,id('Visor'),peak,.252,.222,0,.322,.043,.656,.018).rotation.z=-.09
      oval(head,id('Stud'),peak,0,.395,0,.057,.029,.057)
      block(head,id('Patch'),cream,.276,.316,0,.022,.1,.113)
      if (lead) {
        block(head,id('CrossH'),coat,.289,.316,0,.008,.024,.082,.003)
        block(head,id('CrossV'),coat,.289,.316,0,.008,.078,.022,.003)
        oval(follow,id('Tie'),trim,-.058,.016,0,.15,.179,.174)
        block(follow,id('Pony'),hair,-.156,-.112,0,.192,.399,.244,.079).rotation.z=-.26
      }
    } else if (role===2) {
      for(const s of [-1,1]) oval(head,id(s===1?'BunR':'BunL'),hair,-.129,.302,s*.269,.262,.28,.243)
      block(head,id('Band'),trim,.091,.302,0,.102,.064,.64)
    } else {
      for(let j=0;j<9;j++) oval(head,id('Curl'+j),hair,.16-(j%3)*.2,.268+.034*sin(j),.203-.203*Math.floor(j/3),.261,.224,.265)
      if (role===3) block(head,id('Headband'),trim,.001,.156,0,.563,.05,.64)
    }
    players.push({lane,base,pelvis,chest,head,eyes,brows,mouth,lip,follow,limbs,lead})
  }
  lanes.forEach(actor)
  function update(t) {
    if (!Number.isFinite(t)) throw new TypeError('Time is absolute seconds')
    for (const p of players) {
      const {base,pelvis,chest,head,eyes,brows,mouth,lip,follow,limbs,lead,lane}=p
      const {speed,x0,period,phase,run}=lane
      const angle = TAU*(t/period+phase), cue=t-liftAt-.38*phase
      const alert = fade(cue,-.88,-.5) - fade(cue,2.4,3.22)
      const dip = fade(cue,-.25,.01) - fade(cue,.01,.23)
      const lift = fade(cue,.005,.77) - fade(cue,1.74,2.57)
      const settle = fade(cue,.54,.79) - fade(cue,.79,1.15)
      const bob = (run ? .039 : .02)*sin(2*angle-PI*.5)
      base.position.x=x0+t*speed
      pelvis.position.y=.977 + bob - .032*dip
      chest.rotation.set(.036*sin(angle),-.145+.078*sin(angle)+.29*lift,run? .136 : .042+.051*dip-.05*lift,'YZX')
      const gaze=fade(cue,-1.41,-.82)-fade(cue,1.91,3.47)
      head.rotation.set(.032*sin(angle)-.08*alert,-.265-.65*gaze-.29*lift+.08*cos(.67*t+phase*4),
        -.04-.021*sin(2*angle)-.18*dip+.115*lift,'YZX')
      follow.rotation.z=.09*sin(2*angle-.8)+.22*dip-.09*settle
      const blink = Math.max(0, 1-Math.abs(((t+.73*phase+.43)%3.43)-1.44)/.073)
      const shout = alert*(.7+.3*sin(22*t+phase))
      for(let i=0;i<2;++i) {
        eyes[i].scale.y=(1-.89*blink)*(1+.194*alert)
        brows[i].rotation.x=(i===0?-1:1)*(.08+.27*alert)
        brows[i].position.y=.091+.027*alert
      }
      mouth.scale.set(.014,.03+.096*shout,.105-.012*shout)
      lip.scale.set(.008,.006+.024*shout,.054)
      lip.position.y=-.121-.027*shout
      for (const l of limbs) {
        const f=l.target=stepTarget(t,lane,l.sign>0?0:.5)
        const leg=solveTwoLink(f.x-base.position.x,f.y-pelvis.position.y,.461,.454)
        l.thigh.rotation.z=leg.a
        l.knee.rotation.z=leg.b
        l.ankle.rotation.z=f.pitch-leg.a-leg.b
        const sway=cos(f.phase*TAU - (run?.435:.584)*PI)
        let swing=-(run?.61:.43)*sway
        let bend=run?1.1+.147*sway:.305-.105*sway
        let wrist=-swing-bend*.84
        l.miss=leg.error
        if (l.leadHand) {
          // A short dip before the call, sweep up and forward, then absorb the load.
          const x=.329+.172*lift+.057*sin(PI*lift)-.018*dip+.024*sway
          const y=-.474+.818*lift+.031*settle-.042*dip+.017*sin(angle)
          const arm=solveTwoLink(x,y,.337,.34,-1)
          swing=arm.a
          bend=arm.b
          wrist=-.25*bend-.32*lift+.045*sin(angle)
          l.miss=Math.max(l.miss,arm.error)
          buoy.hanger.position.set(x,.566+y,.505)
          buoy.hanger.rotation.z=.058*sin(angle-.51)+.16*lift+.093*settle
        } else {
          // Contralateral swing, then a short directional call on the reaction.
          swing-=.46*bend
          const point = lead ? .36*lift : ((phase>.35 && l.sign>0)?lift:0)
          swing=swing*(1-point)+1.44*point
          bend=bend*(1-point)+.34*point
          wrist=-.28*bend
        }
        l.shoulder.rotation.z=swing
        l.elbow.rotation.z=bend
        l.hand.rotation.z=wrist
      }
    }
    return root
  }
  function measure() {
    root.updateMatrixWorld(true)
    const point=o=>new T.Vector3().setFromMatrixPosition(o.matrixWorld)
    const contacts=[]
    let maxReachMiss=0, minSoleHeight=Infinity, minCenterDistance=Infinity
    for (const [i,p] of players.entries()) {
      for(const q of players.slice(i+1)) {
        minCenterDistance=Math.min(minCenterDistance,point(p.base).distanceTo(point(q.base)))
      }
      for(const l of p.limbs){
        const foot=point(l.sole)
        minSoleHeight=Math.min(minSoleHeight,...l.corners.map(o=>point(o).y))
        maxReachMiss=Math.max(maxReachMiss,l.miss)
        if(l.target.planted) {
          const anchor=new T.Vector3(l.target.pin,0,p.lane.z+l.sign*.184).applyMatrix4(root.matrixWorld)
          contacts.push({name:l.sole.name,actual:foot.toArray(),target:anchor.toArray(),error:foot.distanceTo(anchor)})
        }
      }
    }
    return {contacts, maxReachMiss, minSoleHeight, minCenterDistance,
            gripError:buoy?point(buoy.grip).distanceTo(point(buoy.socket)):null,
            ringCenter:buoy?point(buoy.center).toArray():null}
  }
  update(0)
  return {root,update,measure}
}

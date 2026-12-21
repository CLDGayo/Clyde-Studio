// Timber crews staged in local coordinates on a level promenade. Y up and -Z
// down the works. Each group shares a pull clock. Bake the returned controls.
import {sceneryBatch} from './landscape.mjs';

const {PI, sin, cos, atan2} = Math;
const palettes = [
  [0xbb7743,0x241d21,0xf1a4c2,0x624953,0x423437],
  [0x704932,0xd6d6d1,0x6bb2b2,0x314773,0xe8f3f4],
  [0xdaad78,0xe3ded7,0x94322c,0x653d3c,0x36323b],
  [0xc97743,0x412a22,0x7fcfcd,0xf16b84,0xb04e20],
  [0x9b5531,0x6b3d29,0x4b668c,0x453e4f,0x322632],
  [0x925631,0x7b4733,0xeee6db,0x2e4b68,0x48292a],
  [0xc0885b,0xa4632b,0x547747,0x352c4b,0x754727],
  [0xd99952,0xd6ae55,0xedac49,0x345466,0xb1573e],
  [0x7a4a37,0x291724,0x385675,0x765b43,0x624039],
  [0xe9ad72,0x4d302b,0xb6b1a3,0x3e4e47,0x251d1e],
];
const black=0x201a20,white=0xfff6ef,bronze=0x936337,iron=0x394055;
const smooth=x=>{const s=Math.max(0,Math.min(1,x));return s*s*(3-2*s)};
const pull=(t,i)=>.5-.5*cos((t+i*.213)*2*PI/(1.45+.072*(i%4)));

export function workCrew(T,scene,{prefix='Crew',origin=[0,0,0],groups=9,spacing=19}={}){
  if(!/^[A-Za-z][A-Za-z0-9_]*$/.test(prefix)||!Number.isInteger(groups)||groups<1||groups>80||
    !Number.isFinite(spacing)||spacing<15||!Array.isArray(origin)||origin.length!==3||!origin.every(Number.isFinite))
    throw new RangeError('Expected a node prefix, finite origin and separated work bays');
  const root=new T.Group(); root.name=prefix; root.position.fromArray(origin); scene.add(root);
  const animated=[],actors=[],actions=[],contacts=[],anchors=[];
  const box=new T.BoxGeometry(), ball=new T.SphereGeometry(.5,14,9);
  const drum=new T.CylinderGeometry(.5,.5,1,24),pole=new T.CylinderGeometry(.5,.5,1,8);
  const nub=new T.IcosahedronGeometry(.5,1),point=new T.ConeGeometry(.5,1,7);
  const ring=new T.TorusGeometry(.5,.035,6,30);
  const all=sceneryBatch(T,root,prefix+'_Kit');
  const place=(b,...args)=>b.place(box,...args);
  const base=(...args)=>place(all,...args);
  function control(obj){animated.push(obj);return obj;}
  function coil(x,z,r){
    for(let i=0;i<4;i++)all.place(ring, [0x714b2d,0xc39265,0x835833,0xa88861][i],x+.007*i,.016+i*.022,z,r,r,r,PI/2,0,0);
  }
  function ladder(x,z,close){
    const o=sceneryBatch(T,root,prefix+'_Steps'+ladders++);
    for(const side of [-1,1]){
      place(o,0x795133,x+side*.315,.042,z,.07,.084,3.4);
      if(close)place(o,0xb28a61,x+side*.327,.085,z,.013,.002,3.34);
    }
    for(let i=0;i<12;i++){
      const a=z+1.53-i*.276;
      place(o,0x967b56,x,.054,a,.57,.067,.077);
      if(close)for(const side of [-1,1])o.place(pole,iron,x+side*.315,.089,a,.036,.012,.036);
    }
    o.flush();
  }
  let ladders=0;
  ladder(3.35,-5.5,true);
  coil(2.03,-3.15,.5);coil(2.39,-7.51,.42);coil(3.56,-2.1,.55);
  // Hammer and nails awaiting assembly on the paving.
  base(0x9e6f44,3.706,.022,-3.03,.39,.038,.04,0,-.25);
  base(iron,3.884,.037,-2.988,.082,.074,.164,0,-.25);
  for(let i=0;i<6;i++)base(iron,3.725+.015*i,.009,-3.191-.027*i,.079,.017,.015,0,(i%3)*.24);
  function rope(z,i){
    base(0xb68a58,2.68,1.169,z,4.94,.026,.026);
    // Diagonal bridle from the post to the tip. The descending cable belongs to the hoist.
    const dx=1.41,dy=3.14-1.169;
    all.place(pole,0x714828,.21-dx/2,1.169+dy/2,z,.025,Math.hypot(dx,dy),.025,0,0,atan2(dx,dy));
    for(let j=0;j<4;j++)all.place(pole,0x644629,.21,1.124+j*.035,z,.264,.029,.257);
    const tail=sceneryBatch(T,root,prefix+'_Leader'+i);
    for(let j=0;j<5;j++)place(tail,0x764023,j*.02,0,0,.014,.043,.043);
    const lead=control(tail.flush());
    actions.push(t=>lead.position.set(2.38+.204*pull(t,i),1.169,z));
  }
  function worker(job,style,x,z,dir,index,phase,scale=1){
    const close=index===0, seated=job==='fix', haul=job==='haul',child=job==='signal';
    const [skin,hair,shirt,pants,shoe]=palettes[style];
    const key=prefix+'_'+actors.length+'_';
    const group=new T.Group();group.name=key+job;group.position.set(x,0,z);
    group.rotation.y=dir;group.scale.setScalar(scale);root.add(group);
    const shape=(name,parent=group)=>sceneryBatch(T,parent,key+name);
    const record={root:group,job,style,index,x,z,scale};
    actors.push(record);
    const legs=shape('Boots');
    const hipY=seated?.345:.705;
    const dark=new T.Color(shoe).multiplyScalar(.52).getHex();
    for(const side of [-1,1]){
      const w=side*.166, stagger=haul?side*.17:side*.025;
      if(seated){
        place(legs,pants,.052,.224,w,.47,.403,.313,0,0,-.08);
        place(legs,shoe,.249,.113,w,.241,.225,.316);
        place(legs,style===1?0xc93f40:dark,.292,.037,w,.17,.074,.319);
      }else{
        const run=haul?.105*side:0;
        place(legs,pants,stagger*.5,.403,w,.315,.628,.311,0,0,-run*2.25);
        place(legs,child?skin:shoe,stagger,.08,w,.368,.16,.312);
        if(close)place(legs,style===5?0xf1eadf:dark,stagger,.019,w,.37,.038,.313);
      }
    }
    const boots=legs.flush();
    anchors.push(boots);
    const body=shape('Body');
    place(body,shirt,0,.336,0,.347,.676,.652);
    if(style===2){
      place(body,0xf1dbd3,.178,.433,0,.013,.486,.27);
      for(const side of [-1,1]){
        place(body,0x703135,.187,.504,side*.146,.018,.376,.061,side*.32,0,0);
        body.place(ring,black,.194,.478,side*.051,.082,.082,.082,0,PI/2);
      }
    }
    if(style===1)for(const side of [-1,1])place(body,0x1a3946,.185,.471,side*.069,.018,.377,.024,side*.25,0,0);
    if(style===5)for(let n=0;n<5;n++)place(body,black,0,.081+n*.131,0,.353,.068,.657);
    if(child)place(body,pants,0,.073,0,.357,.15,.668);
    const spine=control(body.flush());spine.position.y=hipY;
    const head=shape('Head',spine);
    head.place(close?drum:pole,skin,0,0,0,.557,.436,.557);
    head.place(close?drum:pole,skin,0,0,0,.524,.492,.524);
    if(close){
      head.place(drum,skin,0,-.225,0,.496,.078,.496);
      if(style===0){
        head.place(ball,hair,-.034,.22,0,.613,.264,.625);
        for(let k=0;k<15;k++){
          const angle=k*2.3999,d=.265*Math.sqrt(k/15);
          head.place(point,hair,cos(angle)*d-.067,.367+.039*sin(k),sin(angle)*d,.193,.287+.13*cos(k*33),.178,.38*sin(angle),0,.49-.48*cos(angle));
        }
      }else if(style!==4){
        head.place(ball,hair,-.031,.184,0,.599,.375,.611);
        head.place(drum,hair,-.05,.128,0,.542,.161,.582);
        for(const side of [-1,1]){
          head.place(ball,hair,-.078,.029,side*.231,.264,.397,.148);
          if(child)head.place(ball,hair,-.118,.137,side*.289,.214,.485,.226,side*.57);
        }
        if(style===2){
          head.place(ball,hair,-.089,.37,0,.287,.25,.298);
          head.place(drum,0xb1abab,-.089,.33,0,.253,.047,.257);
        }
      }
      if(style===1||style===5){
        head.place(drum,style===1?0x4f403b:hair,.001,-.171,0,.568,.144,.568);
        head.place(ball,style===1?0x453635:hair,.252,-.086,.001,.077,.06,.239);
      }
      for(const side of [-1,1]){
        head.place(ball,black,.247,.018,side*.104,.064,.145,.15,0,-side*.43);
        head.place(ball,white,.251,.016,side*.104,.067,.12,.132,0,-side*.43);
        head.place(ball,black,.28,.014,side*.096,.031,.065,.048,0,-side*.38);
        head.place(ball,white,.295,.033,side*.096,.008,.015,.012);
        place(head,hair===0xe3ded7?0x675357:black,.256,.116,side*.109,.029,.022,.139,side*-.29,-side*.39);
      }
      head.place(ball,black,.276,-.121,0,.018,.024,.101);
    }else{
      head.place(pole,hair,-.005,.174,0,.582,.172,.581);
      if(style%3===2)head.place(nub,hair,-.18,.214,0,.249,.23,.25);
      for(const side of [-1,1])place(head,black,.263,.022,side*.089,.013,.075,.036);
    }
    const face=head.flush();face.position.y=.949;
    if(close)control(face);
    const lids=close?shape('Lids',face):null;
    if(close)for(const side of [-1,1])lids.place(ball,skin,.269,0,side*.093,.093,.168,.169,0,-side*.38);
    const blink=close?control(lids.flush()):null;
    const arms=[];
    for(const side of [-1,1]){
      const arm=shape(side>0?'Right':'Left',spine);
      const sleeve=style===0||child?.265:.481;
      place(arm,shirt,0,.117-sleeve/2,0,.301,sleeve,.295);
      place(arm,skin,0,-.234-sleeve*.5,0,.291,.702-sleeve,.286);
      const grip=haul && side===(phase>1?-1:1);
      const hammer=seated&&side===(dir>2?1:-1);
      if(style===5)for(let k=0;k<4;k++)place(arm,black,0,.078-.128*k,0,.307,.063,.299);
      if(hammer){
        place(arm,0x804423,.181,-.482,0,.391,.044,.047);
        place(arm,iron,.375,-.482,0,.089,.21,.104);
      }
      const node=arm.flush();
      node.position.set(0,.516,.479*side);
      if(close||grip||hammer||child&&side>0)control(node);
      arms.push({node,grip,hammer,side});
      if(grip)contacts.push({node,grip:true,target:new T.Vector3(0,1.169,-10.8-spacing*index),pin:new T.Vector3(0,-.515,0)});
    }
    actions.push(t=>{
      const swing=sin(phase+t*(2.5+style*.094)),r=pull(t,index);
      const hit=(1-cos((t+phase)*2*PI/(.91+style*.095)))/2;
      const bend=seated?-.723+.082*hit:haul?-.095+.309*r:child?-.08-.064*swing:-.13+.085*swing;
      spine.rotation.z=bend;
      face.rotation.y=seated?(style===1?.36:-.45)+.105*swing:haul?-.163+.197*swing:child?.46*swing:.285*swing;
      face.rotation.z=seated?.131-.116*hit:haul?-.235*r:child?-.25+.16*swing:-.27-.092*swing;
      if(!close){face.rotation.y=-.065;face.rotation.z=-.097}
      if(blink){
        const dt=Math.abs(((t+phase*1.73+.24)%2.89)-1.47);
        const closure=1-smooth((dt-.026)/.055);
        blink.scale.setScalar(.001+.999*closure);
        blink.position.set((1-closure)*.049,.019,0);
      }
      for(const {node,grip,hammer,side} of arms){
        if(grip){
          const reachY=(1.169/scale-hipY-.516*cos(bend));
          node.rotation.z=Math.acos(Math.min(1,Math.max(-1,-reachY/.515)))-bend;
        }else if(hammer){
          node.rotation.z=-bend-.061+.94*hit;
        }else if(seated){
          node.rotation.z=-bend+.299;
        }else if(haul){
          node.rotation.z=close?.94+.32*r:.96;
        }else if(child){
          node.rotation.z=side>0?1.38+.24*swing:1.43;
        }else{
          node.rotation.z=close?.41+.15*side*swing:.21*side;
        }
      }
    });
  }
  for(let i=0;i<groups;i++){
    const bay=-10.8-spacing*i;
    rope(bay,i);
    if(!i){
      worker('fix',0,2.18,-4.088,-.145,0,.22);
      worker('fix',1,4.63,-5.435,PI+.17,0,.81);
      worker('inspect',2,3.55,-7.59,-PI/2,0,1.25);
      worker('signal',3,.675,-8.05,PI,0,1.84,.82);
    }else{
      ladder(3.35,bay+5.3,false);
      worker('fix',(2*i+4)%10,2.45,bay+6.757,0,i,.138*i);
      worker('fix',(2*i+1)%10,4.19,bay+5.377,PI,i,.31*i);
      worker('signal',(i+4)%10,.72,bay+2.6,PI,i,1.68+i*.67,.84);
    }
    worker('haul',i?(i+2)%10:4,2.05,bay+.479,PI,i,.31);
    worker('haul',i?(i+7)%10:5,3.72,bay-.479,PI,i,2.43);
  }
  all.flush();
  function update(t){
    if(!Number.isFinite(t))throw new TypeError('Finite time required');
    for(const action of actions)action(t);
    return root;
  }
  const worldPt=new T.Vector3(),localPt=new T.Vector3();
  function measure(){
    root.updateWorldMatrix(true,true);
    let gripError=0,minCenter=Infinity,soleError=0;
    const positions=actors.map(o=>o.root.getWorldPosition(new T.Vector3()));
    for(let i=0;i<positions.length;i++)for(let j=i+1;j<positions.length;j++)
      minCenter=Math.min(minCenter,positions[i].distanceTo(positions[j]));
    for(const {node,target,pin} of contacts){
      worldPt.copy(pin).applyMatrix4(node.matrixWorld);
      localPt.copy(worldPt);root.worldToLocal(localPt);
      gripError=Math.max(gripError, Math.hypot(localPt.y-target.y,localPt.z-target.z,
        Math.max(0,.21-localPt.x,localPt.x-5.15)));
    }
    for(const boots of anchors){
      if(!boots.geometry.boundingBox)boots.geometry.computeBoundingBox();
      soleError=Math.max(soleError,Math.abs(boots.geometry.boundingBox.min.y));
    }
    return {gripError,minCenter,soleError,actors:actors.length,grips:contacts.length};
  }
  update(0);
  return {animated,actors,root,measure,update};
}

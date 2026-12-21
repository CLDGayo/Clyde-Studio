// Kinematic shallow-shore effect. Retreat and swell are independent. No fluid solver.
import {clamp,ease,field,mesh,paintedMap,patch,randomStream,sceneryBatch} from './landscape.mjs';

export function shoreModel({start=0, retreat=5, hold=1.8, returnTime=3.7,
    runout=32, lip=5, slope=.055, crest=13}={}){
  if(![start,retreat,hold,returnTime,runout,lip,slope,crest].every(Number.isFinite)
     ||Math.min(retreat,returnTime,runout,slope,crest)<=0||hold<0)throw Error('Invalid shore parameters');
  const bed=z=>Math.min(0,z+lip)*slope;
  function at(t){
    const ebb=ease((t-start)/retreat),rise=ease((t-start-retreat-hold)/returnTime);
    const line=-lip-1-runout*ebb*(1-rise);
    const height=.18+crest*ease((t-start-retreat+.3)/3)*(1-ease((rise-.85)/.15));
    const front=line-3-42*(1-ease((t-start-retreat+1)/4.4));
    return {line,level:bed(line),height,front};
  }
  return {bed,at,slope,lip};
}

export function coast(T,parent,{seed=77,width=320,depth=330,barrier=null,...settings}={}){
  if(barrier && (!Number.isFinite(barrier.z)||!(barrier.height>0)||!Number.isFinite(barrier.height)
      ||!(barrier.depth>0)||!Number.isFinite(barrier.depth)))throw Error('Invalid barrier profile');
  const model=shoreModel(settings),rnd=randomStream(seed),noise=field(seed);
  const root=new T.Group();root.name='Shoal';parent.add(root);
  const sand=paintedMap(T,768,768,(u,v)=>{
    const shift=.09*Math.sin(6.283*u)+.04*Math.cos(12.566*v+12.566*u);
    const k=2*Math.PI*(27*v+shift*4+.24*Math.sin(u*18.85));
    const m=188+14*Math.sin(k)+6*Math.cos(k*2)+(rnd()-.5)*53+24*noise(25*u,30*v);
    return [m,m*.846,m*.633];
  });
  const bedGeo=patch(T,200,288,(u,v)=>{
    const x=width*(u-.5),z=50-v*120;
    const f=noise(x*.29,z*.44);
    const damp=clamp((-z-4)/3);
    const c=new T.Color(0xffefd7).lerp(new T.Color(0x9ebac1),damp*ease((f-.37)*4));
    return [x,model.bed(z)-.004*damp+damp*(.031*(f-.5)+.007*Math.sin(x*3+z*9)),z,c,x/6,z/6];
  });
  const floor=mesh(T,root,'RippleBed',bedGeo,new T.MeshStandardMaterial({
    map:sand,vertexColors:true,roughness:.58}));
  floor.material.name='TidalSand';
  const shells=sceneryBatch(T,root,'Shingle'),stone=new T.IcosahedronGeometry(1,0);
  for(let i=0;i<1650;i++){
    const x=(rnd()-.5)*85,z=-5.4-rnd()*39,r=.025+rnd()**5*.24;
    shells.place(stone,[0x635545,0xffeac4,0xb48259,0x634a46,0x869395][i%5],x,model.bed(z),z,r,r*.46,r*.68,0,rnd()*6,0);
  }
  shells.flush();
  // Thin irregular tide pools sit on the graded bed below the initial waterline.
  const pools=patch(T,260,175,(u,v)=>{
    const x=95*(u-.5),z=-6.8-39*v;
    const y=.021*Math.sin(z*3.4+Math.sin(x*.76)+2*noise(x*.47,z*.66))+.021*noise(x,z)-.015;
    return [x,model.bed(z)+y,z,new T.Color(0x84b6c8).lerp(new T.Color(0xfbe9b2),noise(x*.45,z*.71))];
  });
  const pool=mesh(T,root,'Pools',pools,new T.MeshStandardMaterial({vertexColors:true,roughness:.18,metalness:.17}));
  pool.material.name='TidalPools';
  const ripple=paintedMap(T,512,512,(u,v)=>{
    const f=noise(u*28,v*83)+.5*noise(u*52,v*151)+.25*noise(u*138,v*200);
    const p=157+48*f+(f>1.41?80:0);
    return [p*.95,p,p*1.03];
  });
  const water=new T.Group();water.name='Waterline';root.add(water);
  const lip=x=>.29*Math.sin(x*.93)+.14*Math.cos(2.73*x);
  const sea=patch(T,256,124,(u,v)=>{
    const x=width*(u-.5),z=-depth*v*v;
    const h=(.065*Math.sin(x*1.7+z*2)+.075*Math.cos(.72*x-z*1.15)+.1*noise(x,z))*clamp(-z/3);
    const c=new T.Color(0x88d7ce).lerp(new T.Color(0x0a898f),ease(-z/11))
      .lerp(new T.Color(0x154566),ease(-z/52)).lerp(new T.Color(0xb8d9e1),ease((-z-80)/195));
    return [x,h,z+lip(x),c,x/11,z/10];
  });
  const ocean=mesh(T,water,'TidalSheet',sea,new T.MeshStandardMaterial({
    map:ripple,vertexColors:true,roughness:.23,transparent:true,opacity:.9}));
  ocean.material.name='SeaGlass';
  const foam=patch(T,720,6,(u,v)=>{
    const x=width*(u-.5);
    return [x,.049+.04*Math.sin(v*Math.PI),lip(x)+.16-v*(.32+noise(x*2,4)*.89),
      new T.Color(0xeaffff).multiplyScalar(.7+.6*noise(8*x,8*v)),x/6,v];
  });
  const white=new T.MeshStandardMaterial({vertexColors:true,map:ripple,roughness:.71,side:T.DoubleSide});
  white.name='Whitewater';mesh(T,water,'Wash',foam,white);
  const breaker=new T.Group();breaker.name='Breaker';root.add(breaker);
  // Curled leading edge, common coordinates for streaks and the foam cap.
  function curl(x,v){
    const n=noise(x*.33,v*3);
    return [(1+.087*Math.sin(x*.29)+.078*(n-.5))*v-.035,
            1.92*v**9-2.35*Math.sin(v*2.4)+Math.sin(x*.37)*.54+.3*n];
  }
  const wave=patch(T,500,64,(u,v)=>{
    const x=(u-.5)*Math.min(178,width),[y,z]=curl(x,v);
    const warp=noise(x*.38,v*3),fine=noise(x*1.7+warp,v*6);
    const aeration=ease((v+.2*fine+.094*warp-.97)*13);
    const c=new T.Color(0x10334a).lerp(new T.Color(0x067573),ease((v-.12)*1.43))
      .lerp(new T.Color(0x50edb2),ease((v-.51+warp*.17)*2.5))
      .lerp(new T.Color(0xe3fffd),aeration).multiplyScalar(.84+.27*fine);
    return [x,y,z+.18*(fine-.5),c,x/14,v];
  });
  // Bake caustic filaments and turbulent lace to glTF-safe maps. Curved flow
  // coordinates avoid stretching a straight ripple texture up the face.
  const comb=paintedMap(T,1024,1024,(u,v)=>{
    const bend=.042*noise(u*9,v*5)+.024*Math.sin(12*v+u*15);
    const n=noise((u+bend)*24,v*13),grain=noise((u+bend)*227,v*157);
    const stream=noise((u+bend)*57,v*4);
    const filaments=1-ease(Math.abs(stream-.49)*26);
    const shade=174+44*n+35*grain+31*filaments;
    return [shade*.84,shade,shade*.99];
  });
  const wall=mesh(T,breaker,'Curl',wave,new T.MeshStandardMaterial({
    map:comb,vertexColors:true,emissive:0x03574c,emissiveMap:comb,emissiveIntensity:.30,roughness:.44,side:T.DoubleSide}));
  wall.material.name='BreakerFace';
  const foamTint=new T.MeshStandardMaterial({vertexColors:true,roughness:.61,
    side:T.DoubleSide,emissive:0xc7e6eb,emissiveIntensity:.54});
  foamTint.name='Spindrift';
  const crest=patch(T,860,21,(u,v)=>{
    const x=(u-.5)*Math.min(width,178);
    const churn=noise(x*1.21,v*4)+.37*noise(x*6,v*13);
    const depth=.075+.158*noise(x*.46,4)+.12*noise(x*2.8,6);
    const [y,z]=curl(x,1-v*depth);
    const tint=new T.Color(0x7dccc5).lerp(new T.Color(0xffffff),ease(churn+.23-v*.57));
    return [x,y+.095*(1-v)+.04*(churn-.41),z+.32+.29*churn+.07*(1-v),tint];
  });
  mesh(T,breaker,'Spindrift',crest,foamTint);
  const plumes=[];
  for(let j=0;j<7;j++){
    const spray=sceneryBatch(T,breaker,'Spray'+j,{emissive:0xc8faff,emissiveIntensity:.55});
    for(let k=0;k<285;k++){
      const x=(rnd()-.5)*72,[y,z]=curl(x,1),r=.009+rnd()**2*.069;
      spray.place(stone,0xf0ffff,x,y+.03+rnd()**2*.12,z+rnd()*1.4,r,r*.08,r,0,0,0);
    }
    plumes.push(spray.flush());
  }
  const froth=patch(T,480,24,(u,v)=>{
    const x=(u-.5)*Math.min(width,178),n=noise(x*1.56,v*7),[y,z]=curl(x,0);
    return [x,.012+.044*n+.02*Math.cos(v*20+x),z+3.6-v*4.6,
      new T.Color(0x289fa3).lerp(new T.Color(0xf1ffff),ease((n-.3)*2.5)),x/5,v];
  });
  mesh(T,breaker,'Swash',froth,white);
  const animated=[water,breaker,...plumes];
  function update(t){
    const state=model.at(t);
    water.position.set(0,state.level,state.line);
    // A continuous wall arrests the crest on its seaward face. For local
    // obstacles use a separately bounded front. This is a kinematic envelope.
    if(barrier){
      const face=barrier.z-barrier.depth/2;
      const advance=state.front-face;
      state.front=Math.min(state.front,face);
      state.height*=1-.994*ease(advance/3.6);
      state.advance=advance;
    }
    breaker.position.set(0,state.level,state.front);
    breaker.scale.y=state.height;
    plumes.forEach((o,i)=>{
      const a=t*5.8+i;
      o.position.set(.4*Math.sin(a),.045*Math.cos(a),.57*Math.sin(a));
    });
    return state;
  }
  update(0);
  return {root,animated,model,update};
}

// Attach to a straight breakwater spanning the shot. Heights are world-space.
// Any upstream water model can supply the incident front and crest elevation.
export function overtop(T,parent,{z,height,depth,x=0,span=18,seed=93,throwDistance=5}){
  if(![z,height,depth,x,span,seed,throwDistance].every(Number.isFinite)
    ||Math.min(height,depth,span,throwDistance)<=0)throw Error('Invalid wall envelope');
  const rnd=randomStream(seed),noise=field(seed),root=new T.Group();
  root.name='Overflow';parent.add(root);
  const cap=new T.MeshStandardMaterial({vertexColors:true,roughness:.56,side:T.DoubleSide,emissive:0xa3d1dc,emissiveIntensity:.37});
  cap.name='Overfall';
  const white=new T.Color(0xf3ffff),deep=new T.Color(0x368d94);
  const cloth=patch(T,190,44,(u,v)=>{
    const dx=(u-.5)*span,f=noise(u*49,v*9),lobe=noise(u*16,v*4);
    const distance=depth+.36+throwDistance*(.47+.5*lobe+.27*f);
    const h=Math.sin(v*Math.PI)*(.55+lobe*.5+f*.21);
    return [dx,h,v*distance,deep.clone().lerp(white,ease(.14+.77*f+.6*v))];
  });
  const sheet=mesh(T,root,'Spill',cloth,cap);
  const mist=[],pellet=new T.IcosahedronGeometry(1,0);
  for(let j=0;j<10;j++){
    const batch=sceneryBatch(T,root,'Jet'+j,{emissive:0xcde5eb,emissiveIntensity:.65});
    for(let i=0;i<260;i++){
      const pos=rnd(),r=.008+.089*rnd()**3;
      batch.place(pellet,0xf2fffd,(pos-.5)*span,(.2+1.4*rnd())*noise(pos*29,j),rnd()*1.8,r,r*1.38,r,0,0,0);
    }
    mist.push(batch.flush());
  }
  const fall=mesh(T,root,'Drain',patch(T,178,20,(u,v)=>{
    const n=noise(62*u,v*4);
    return [(u-.5)*span,-v,.24*v+.48*v*v*n,deep.clone().lerp(white,ease(n+.26*v))];
  }),cap);
  const fan=mesh(T,root,'FoamFan',patch(T,160,36,(u,v)=>{
    const n=noise(19*u,v*8);
    return [(u-.5)*span,.093*n+.074*Math.cos(19*v+u*8),v*(.57+.59*noise(u*21,0)+.17*n),
      deep.clone().lerp(white,ease(.62*n+.59*v))];
  }),cap);
  return {animated:[sheet,fall,fan,...mist],update({front,top,level}){
    if(![front,top,level].every(Number.isFinite))throw Error('Missing incident front');
    const face=z-depth/2,back=z+depth/2,d=front-face;
    const excess=Math.max(0,top-height),hit=ease((d+1)/1.7)*ease(excess);
    const pulse=hit*(1-ease((d-1)/3.1));
    const spill=hit*(1-ease((d-2.3)/3.7));
    const floor=level+.072;
    sheet.position.set(x,height+.047-.22*(1-pulse),face-.22);
    sheet.scale.set(1,.001+pulse*excess,.0001+pulse);
    fall.position.set(x,height+.03,back+.05-Math.min(1.13,.05+depth*.5)*(1-spill));
    // At rest, park the sheet inside the wall. Never export a singular scale.
    fall.scale.set(1,Math.max(.001,(height-floor)*ease(d/1.3)),spill+Math.min(.001,depth/4));
    const spread=ease((d-.7)/2.77)*ease(excess)*(1-ease((d-5)/4.5));
    fan.position.set(x,level+.101-.76*(1-spread),back);
    fan.scale.set(Math.max(.0001,spread),spread+.001,.001+spread*throwDistance);
    mist.forEach((o,i)=>{
      const t=clamp((d+1-i*.21)/5.6),speed=hit*4*t*(1-t);
      o.position.set(x,height+speed*(excess*.92+i*.13),face+t*(depth+throwDistance));
      o.scale.set(Math.max(.0001,speed),Math.max(.0001,speed),Math.max(.0001,speed));
    });
    return {distance:d,hit,pulse,spill,spread};
  }};
}

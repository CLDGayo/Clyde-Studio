// Film-style cameras: a size, a lens, a height, a side and, only when it has a job, one move. Guide: references/film-camera.md
// Three.js space: metres, Y up, plain [x,y,z] arrays in and out. A face with faces=0 looks along +Z.
const GATE=24.89,RAD=Math.PI/180;   // mm on the long side of the picture, so one lens feels the same upright and wide
// Share of the frame's SHORT side that one head fills. A block body is about 2 heads wide and 2.5 tall.
export const SIZE={extreme:1.3,close:.55,mediumClose:.42,medium:.32,full:.24,wide:.12,veryWide:.05};
// How far the background smears at each size, as a share of the short side.
export const BLUR={extreme:.06,close:.045,mediumClose:.03,medium:.018,full:.01,wide:.004,veryWide:.002};
export const EASE={steady:u=>u,rest:u=>u*u*(3-2*u),settle:u=>1-(1-u)**3};

const add=(a,b,k=1)=>a.map((v,i)=>v+b[i]*k),sub=(a,b)=>add(a,b,-1),dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0),len=a=>Math.hypot(...a);
const unit=a=>{const l=len(a);if(!(l>1e-6))throw Error('Two points of a view are in the same place');return a.map(v=>v/l);};
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],mix=(a,b,u)=>a.map((v,i)=>v+(b[i]-v)*u);
export const fov=(lens,aspect=9/16)=>2*Math.atan(GATE*Math.min(1,1/aspect)/2/lens)/RAD;   // vertical degrees
const half=(view)=>Math.tan(view.fov*RAD/2)*Math.min(1,view.aspect);                      // short side, at 1 m
const depth=(view,p)=>dot(sub(p,view.eye),unit(sub(view.aim,view.eye)));

// One framed view of a head (or of any thing `width` metres wide). side: degrees round from where it faces, + toward its left.
// height: camera height in metres, its own height when left out. at: where it sits, -1..1 from the middle, up is + (rough above
// 30 degrees of tilt). share: a size between two named ones. deep: 0 for a flat page, sign or screen, so focus lands on it.
// The view also carries `face`, the front of the head: focus there, because the middle of a block head leaves the eyes soft.
export function shot({on,width=.6,faces=0,side=30,size='close',share=SIZE[size],lens=35,height=on[1],at=[0,.2],aspect=9/16,roll=0,deep=width}){
  if(!(share>0&&width>0&&lens>0))throw Error('Unknown shot size, width or lens');
  const front=Math.cos(side*RAD)>0?deep/2:0,face=add(on,[Math.sin(faces*RAD),0,Math.cos(faces*RAD)],front);
  const view={on,face,size,share,side,aspect,roll,lens,fov:fov(lens,aspect)},away=width/share/2/half(view),up=height-on[1];
  if(Math.abs(up)>.98*away)throw Error(`A ${size} on ${lens} mm is ${away.toFixed(2)} m away, too near for a camera ${up.toFixed(2)} m above it. Place a straight-down camera by hand`);
  const flat=Math.sqrt(away*away-up*up),turn=(faces+side)*RAD;
  view.eye=[on[0]+flat*Math.sin(turn),height,on[2]+flat*Math.cos(turn)];
  const look=unit(sub(on,view.eye)),right=unit(cross(look,[0,1,0])),over=cross(right,look),tall=Math.tan(view.fov*RAD/2)*away;
  view.aim=add(add(on,right,-at[0]*tall*aspect),over,-at[1]*tall);
  return view;
}

// Slide between two views, frame by frame. Distance changes by the same share every frame, so things grow or shrink evenly.
export function move(a,b,{start=0,frames,ease='rest'}){
  if(!(frames>0&&EASE[ease]))throw Error('A move needs its frames and one of '+Object.keys(EASE));
  const A=sub(a.eye,a.on),B=sub(b.eye,b.on),la=len(A),lb=len(B);
  if(dot(A,B)<=0)throw Error('The two views face each other: cut, or go through a third view');
  if(Math.abs(a.fov-b.fov)>1e-6)throw Error('A move keeps one lens, because the GLB stores one per camera. Use the same lens for both views');
  return f=>{
    const u=EASE[ease](Math.min(1,Math.max(0,(f-start)/frames))),on=mix(a.on,b.on,u),face=mix(a.face,b.face,u),away=la*(lb/la)**u;
    return {...b,on,face,roll:a.roll+(b.roll-a.roll)*u,eye:add(on,unit(mix(A.map(v=>v/la),B.map(v=>v/lb),u)),away),
      aim:add(on,mix(sub(a.aim,a.on).map(v=>v/la),sub(b.aim,b.on).map(v=>v/lb),u),away)};
  };
}

// Focus slides from one point to the next, lands once and stays. Points may be functions of the frame.
export const pull=(from,to,start,frames=12)=>f=>{const at=p=>typeof p==='function'?p(f):p;return mix(at(from),at(to),EASE.rest(Math.min(1,Math.max(0,(f-start)/frames))));};

// Lens opening in metres that smears `other` by `blur` of the short side while `sharp` stays sharp. Goes to take.json as "aperture".
export function aperture(view,sharp,other,blur=BLUR[view.size]){
  const s=depth(view,sharp),d=depth(view,other);
  if(!(s>0&&d>0))throw Error('Focus points must be in front of the lens');
  const open=blur*2*s*half(view)*d/Math.abs(d-s),deep=2*len(sub(view.face,view.on));   // deep: front to back of the head
  if(Math.abs(d-s)<.05*s||open*deep/(s+deep)/(2*s*half(view))>.035)
    throw Error('That point is too near the sharp one to blur without blurring the person too. Pick one farther away, or ask for less blur');
  return open;
}

// Focus for one shot in take.json: one [frame, metres, opening] row when nothing changes, else one per frame.
// viewAt and sharpAt are functions of the frame. Blender reads it when the take is staged (three_handoff.py).
export function focusRows(start,end,viewAt,sharpAt,opening){
  const rows=[];
  for(let f=start;f<=end;f++){
    const d=depth(viewAt(f),sharpAt(f));
    if(!(d>0))throw Error('The focus point is behind the camera at frame '+f);
    rows.push([f,+d.toFixed(4),+opening.toFixed(5)]);
  }
  return rows.every(r=>Math.abs(r[1]-rows[0][1])<.002)?[rows[0]]:rows;
}

// Put a view on a Three.js camera.
export function place(camera,view){
  camera.position.set(...view.eye);camera.fov=view.fov;camera.aspect=view.aspect;camera.up.set(0,1,0);
  camera.lookAt(...view.aim);if(view.roll)camera.rotateZ(view.roll*RAD);
  camera.updateProjectionMatrix();camera.updateMatrixWorld(true);
}

// Read a whole plan before building it. Rows: {id,start,end,place,view,to,move,near,far,key,line,again}
// view: from shot(). move: '' for a still camera, else its job, with `to`, the view it ends on. near, far: what is in front and
// behind, or 'none: why'. key: direction the main light travels. line: the two people talking, as points, in the same order all
// through the scene. again: true for a setup used before. rooms: {place:[[low x,y,z],[high x,y,z]]}, one box per place, outdoors
// too. solids: {place:[box,...]}, furniture and people the camera must not pass through. long: true for a long-form film.
// rules: 'new' for a video that follows references/targets.md: the picture never stops, so a still shot says why in `still`,
// a moving shot over 2 s says in `also` what else moves. In a long-form film these come back as `notes`, not as problems.
export function checkPlan(rows,{fps=24,rooms={},solids={},long=false,rules='old'}={}){
  if(!['old','new'].includes(rules))throw Error("rules is 'old' or 'new'");
  if(!rows.length)throw Error('The plan has no shots');
  for(const r of rows)if(!r.view?.eye||!(r.end>=r.start)||r.move&&!r.to?.eye)
    throw Error(`${r.id} needs start, end and a view from shot(), and a move also needs "to", the view it ends on`);
  const fresh=rules==='new',bad=[],notes=[],miss=long?notes:bad,say=(r,t)=>bad.push(`${r.id}: ${t}`),time=rows.map(r=>(r.end-r.start+1)/fps),sorted=[...time].sort((a,b)=>a-b),n=rows.length;
  const median=n%2?sorted[n>>1]:(sorted[n/2-1]+sorted[n/2])/2,still=rows.filter(r=>!r.move).length/n,sideOf=new Map();
  const inside=(e,[a,b])=>e.every((x,k)=>x>=Math.min(a[k],b[k])&&x<=Math.max(a[k],b[k])),wide=v=>len(sub(v.on,v.eye))*half(v),[quick,slow]=long?[3,9]:fresh?[1.4,3.2]:[1.7,3.4],rate=(n-1)/time.reduce((s,t)=>s+t,0)*60;
  for(const k in solids)if(!rows.some(r=>r.place===k))bad.push('solids names a place no shot uses: '+k);
  rows.forEach((r,i)=>{
    const p=rows[i-1],v=r.view,look=unit(sub(v.aim,v.eye)),room=rooms[r.place];let path=[v.eye];
    if(r.move)try{const at=move(v,r.to,{frames:40,ease:'steady'});path=Array.from({length:41},(_,k)=>at(k).eye);}catch(e){say(r,e.message);}
    if(p&&r.start!==p.end+1)say(r,'starts '+(r.start-p.end-1)+' frames after the last shot ends');
    if(!room&&Object.keys(rooms).length)say(r,'rooms has no box for '+r.place);
    const out=room&&path.find(e=>!inside(e,room));
    if(out)say(r,'the camera stands outside the room at '+out.map(e=>e.toFixed(1)).join(', ')+'. Use a wider lens, a larger share or come round the side');
    if((solids[r.place]??[]).some(box=>path.some(e=>inside(e,box))))say(r,'the camera is inside furniture or a person');
    if(!r.near||!r.far||!r.key)say(r,'name what is near the lens, what is behind and which way the main light travels');
    if(r.key&&dot(unit(r.key),look)>Math.cos(30*RAD))say(r,'the main light comes from the camera, so the face goes flat. Film from the other side');
    if(fresh&&!r.move&&!r.still)miss.push(`${r.id}: stands still without a reason. Give it a move, or say why in still: '...'`);
    if(fresh&&r.move&&time[i]>2&&!r.also)miss.push(`${r.id}: lasts ${time[i].toFixed(1)} s with one move. Say in also: '...' what else moves, and start it before the first move ends`);
    if(p&&p.place===r.place&&!r.again){   // compare with where the last shot ended, by the real width of the picture
      const q=p.move?p.to:p.view,grow=Math.max(wide(v),wide(q))/Math.min(wide(v),wide(q));
      const turn=Math.acos(Math.min(1,dot(look,unit(sub(q.aim,q.eye)))))/RAD;
      if(len(sub(v.on,q.on))<Math.min(.4,wide(v))&&grow<1.25&&turn<30)say(r,'looks like the same shot again. Change the size or go 30 degrees round');
    }
    if(p&&p.place!==r.place)sideOf.delete(r.place);
    if(r.line){   // stay on one side of the people talking, unless a centred shot or a visible move takes us over
      const [a,b]=r.line,side=e=>{const x=cross(sub(b,a),sub(e,a))[1]/len(sub(b,a));return Math.abs(x)<.35?0:Math.sign(x);};
      const was=sideOf.get(r.place),now=side(v.eye);
      if(was&&now&&was!==now)say(r,'crosses the line, so the two people swap sides');
      sideOf.set(r.place,side((r.move?r.to:v).eye));
    }
  });
  if(n>=8){   // too few shots say nothing about pace
    if(fresh){
      if(still>.1)miss.push(`${+(still*100).toFixed(1)}% of the shots are still. At most 10% may be, each with a reason`);
      if(rate>36)miss.push(`${+rate.toFixed(1)} cuts a minute. At most 36`);
    }else if(still<.2||still>.6)bad.push(`${Math.round(still*100)}% of the shots are still. The film style keeps about a third still, 20-60%`);
    if(median<quick||median>slow)bad.push(`The middle shot is ${median.toFixed(1)} s long. Aim between ${quick} and ${slow} s`);
    if(sorted[n-1]<2*median)bad.push('Every shot is about as long as the next. Mix quick ones with some long ones');
  }
  return {problems:bad,shots:n,still:+still.toFixed(2),median:+median.toFixed(2),longest:+sorted[n-1].toFixed(2),cutsPerMinute:+rate.toFixed(1),...(fresh&&{notes})};
}

// Kreelux 1.2. R6 FK channels in degrees. +Z is forward. L/R arms, l/r legs.
// Limb tuple = forward swing, outward spread, twist. H/T = pitch, yaw, roll.
// P = whole-body pitch about pelvis. A = rise above the lowest posed vertex (metres).
const points=new Map(),entries=new Map();
const lead=[0,5],neutral={H:[0,0,0],T:[0,0,0],L:lead,R:lead,l:[0,0],r:[0,0],P:0,A:0,Y:0};
function reflect(v){
 const flip=([x,y=0,z=0])=>[x,-y,-z];
 return {...v,H:flip(v.H),T:flip(v.T),L:v.R,R:v.L,l:v.r,r:v.l,Y:-v.Y};
}
function put(row){
 if(entries.has(row.id))throw Error('Duplicate R6 motion '+row.id);
 entries.set(row.id,row);
}
let group='Essentials';
function pose(id,v={},note=''){
 const p={...neutral,...v};
 points.set(id,p);
 put({id,kind:'pose',group,duration:1,loop:false,keys:[[0,p],[1,p]],note});
}
function pair(id,v,note=''){
 pose(id+'_R',v,note);pose(id+'_L',reflect(points.get(id+'_R')),note);
}
const prop='Fit the object, hand socket and clearance in the shot.';
const partner='Bind the second actor and solve shared contact in the scene.';
const floor='Fit the support plane and test the entire transfer on the dressed rig.';
const seat='Rigid legs extend forward. Fit hip height and seat depth to the actual support.';
const wet='Author depth, buoyancy and the moving surface in the shot.';
const climb='Fit rungs, grips and sole contacts to the actual climb.';
const air='Set the flight path, takeoff and landing for the shot.';
const slide='Requires an intentional glide and a verified surface.';
const at=id=>{if(!points.has(id))throw Error('No R6 key '+id);return points.get(id)};
pose('REST');
pose('T_Pose',{L:[0,90],R:[0,90]});
pose('A_Pose',{L:[0,38],R:[0,38]});
pose('Attention',{L:[-4,4],R:[-4,4],H:[-5]});
pose('Relaxed',{H:[4,8,-4],T:[3],L:[8,7],R:[-9,5]});
pose('Ready',{H:[-6],T:[12],L:[37,13],R:[-12,14]});
pose('Brace',{H:[-1],T:[14],l:[9,12],r:[-9,12],L:[69,14],R:[72,14]},floor);
pose('Wide_Stance',{l:[0,20],r:[0,20],L:[0,16],R:[0,16]},floor);
pair('Balance',{R:[10,84],L:[-12,70],r:[38,15],T:[9,0,7],H:[-5,0,-9]},floor);
pose('Look_Up',{H:[-30]});pose('Look_Down',{H:[26]});
pair('Look',{H:[0,-48]});pair('Tilt',{H:[0,0,21]});
pair('Turn',{T:[2,-29,0],H:[-3,-35],R:[-17,13],L:[28,9]});
pair('Lean',{T:[0,0,13],H:[0,0,-8],R:[0,22],L:[15,10]},floor);
group='Acting';
pose('Surprise',{T:[-12],H:[-7],L:[66,31],R:[77,24]});
pose('Delight',{T:[-4],H:[-8],L:[151,26],R:[151,26]});
pose('Sad',{T:[9],H:[19],L:[-9,5],R:[-11,5]});
pose('Fear',{T:[-14],H:[7,13,-7],L:[90,14],R:[104,16]});
pose('Angry',{H:[4],T:[12],L:[-6,14],R:[-13,14]});
pose('Shrug',{H:[1,0,-13],L:[32,60],R:[39,60]});
pose('Plead',{T:[14],H:[-18],L:[76,-11],R:[76,-11]});
pose('Proud',{T:[-9],H:[-7,9,0],L:[-12,14],R:[-12,14]});
pose('Exhausted',{H:[16],T:[28],L:[-27,10],R:[-28,10]});
pose('Bow',{H:[7],T:[38],L:[-34,18],R:[-34,18]});
pose('Defend',{H:[7],T:[6],L:[123,9],R:[129,14]});
pose('Hands_Up',{H:[-12],L:[167,16],R:[167,16]});
pair('Listen',{H:[1,-24,12],T:[6,-10],R:[98,48]});
pair('Greet',{R:[141,41],L:[-5,6],H:[0,-8,5]});
pair('Salute',{R:[131,5],H:[-6,-5]});
pair('Stop',{R:[90,6],H:[0,-14],L:[-15,10]});
pair('Signal',{R:[6,137],L:[-5,14],H:[-13,-21]});
group='Hands & props';
pose('POINT',{R:[84,5],L:[-9,6],H:[0,-17]});
pose('Point_Left',{L:[84,5],R:[-9,6],H:[0,17]});
pair('Point_Side',{R:[3,92],T:[0,-12],H:[-3,-38]});
pair('Point_Down',{R:[42,26],T:[12,-8],H:[19,-21]});
pair('Reach',{T:[14,-10],R:[111,8],L:[-29,13],H:[-13,-14]},prop);
pair('Reach_High',{T:[-5],R:[158,18],H:[-27,-18]},prop);
pair('Reach_Low',{T:[39,-4],R:[43,10],L:[-50,17],H:[18,-14]},prop);
pair('Offer',{R:[74,8],L:[-7,10],T:[9],H:[-2,-13]},prop);
pose('HOLD_CARD',{L:[106,-10],R:[106,-10],H:[12]},prop);
pose('Cradle',{L:[71,-16],R:[71,-16],H:[18]},prop);
pose('Lift',{L:[137,5],R:[137,5],T:[-8],H:[-19]},prop);
pose('Carry',{L:[63,0],R:[63,0],T:[-5],H:[4]},prop);
pose('Push',{L:[102,1],R:[102,1],T:[18],H:[-15]},prop);
pose('Pull',{L:[67,10],R:[67,10],T:[-16],H:[5]},prop);
pose('Catch',{L:[91,-8],R:[91,-8],T:[4],H:[-5]},prop);
pose('Open_Arms',{L:[41,65],R:[41,65],H:[-4]});
pair('Wind_Up',{R:[-59,41],L:[87,18],T:[-5,26],H:[-3,-33]},prop);
pair('Follow_Through',{R:[69,5],L:[-36,19],T:[21,-24],H:[-19,20]},prop);
group='Levels & support';
pose('SEATED',{l:[86,3],r:[86,3],L:[-3,11],R:[-3,11],A:.31},seat);
pose('Sit_Floor',{l:[88,10],r:[88,10],L:[-20,19],R:[-20,19]},floor);
pose('Crouch',{l:[31,24],r:[31,24],T:[38],H:[-18],L:[50,19],R:[52,19]},floor);
pose('KNEEL',{l:[-65,8],r:[51,6],T:[14],H:[-12],L:[20,15],R:[46,8]},'Rigid R6 lunge approximation. No independent knee flexion.');
pose('Kneel_Other',reflect(at('KNEEL')),'Rigid R6 lunge approximation. No independent knee flexion.');
pose('Floor_Reach',{l:[0,29],r:[0,29],T:[54],H:[-10],L:[-54,20],R:[54,21]},floor);
pose('Prone',{P:90,H:[-15],L:[158,16],R:[158,16]},floor);
pose('Supine',{P:-90,H:[9],L:[7,19],R:[7,19]},floor);
pose('Landing',{T:[31],H:[-7],L:[64,37],R:[66,36],l:[8,20],r:[-9,20]},floor);
pose('Takeoff',{T:[26],H:[-18],L:[-42,16],R:[-42,16],l:[0,12],r:[0,12]},floor);
pose('Jump_Apex',{T:[-4],H:[5],L:[149,24],R:[142,29],l:[45,9],r:[-24,10],A:.38},air);
pose('Hang',{L:[170,14],R:[170,14],l:[12,8],r:[-11,8],A:.19},climb);
pair('Climb',{L:[110,8],R:[153,14],l:[45,4],r:[-8,4],T:[6],H:[-17]},climb);
pair('Stride',{L:[26,8],R:[-26,8],l:[-24,3],r:[24,3],T:[5],H:[-4]},floor);
pair('Sprint',{L:[63,10],R:[-49,12],l:[-47,4],r:[48,5],T:[19],H:[-16]},floor);
pair('Kick',{L:[58,32],R:[-23,37],l:[0,0],r:[79,6],T:[-14],H:[14]},floor);
pair('Glide',{L:[-9,60],R:[29,70],r:[-29,22],T:[18],H:[-13]},slide);
pose('Float',{P:-85,L:[7,60],R:[7,60],l:[0,9],r:[0,9],A:.2},wet);
pose('Dive',{P:55,L:[164,6],R:[164,6],H:[-9],A:.4},wet);

function action(id,duration,loop,keys,note='',extra={}){
 const list=keys.map((item,i)=>{
   const [u,p]=Array.isArray(item)?item:[i/(keys.length-1),item];
   return [u,typeof p==='string'?at(p):{...neutral,...p}];
 });
 put({id,group,kind:'action',duration,loop,keys:list,note,...extra});
}
function once(id,d,...keys){action(id,d,false,['REST',...keys,'REST'])}
function cycle(id,d,...keys){action(id,d,true,[...keys,keys[0]])}
function withPose(p,v){return {...at(p),...v}}
function both(id,d,keys,note='',loop=false){
 action(id+'_R',d,loop,keys,note);
 action(id+'_L',d,loop,keys.map(k=>reflect(typeof k==='string'?at(k):{...neutral,...k})),note);
}
group='Acting';
cycle('Idle_Breathe',3,'Relaxed',withPose('Relaxed',{T:[-1],H:[1,5,0],R:[-5,9],L:[12,10]}));
cycle('Idle_Alert',2.5,'Ready',withPose('Ready',{H:[-1,16],T:[8],R:[-16,16]}));
cycle('Idle_Nervous',2.2,'Attention','Look_R','Relaxed','Look_L');
once('Turn_InPlace',1.8,'Turn_R',withPose('Turn_R',{H:[-2,-45]}));
once('Scan',2.6,'Look_L','Look_R','Look_Up');
once('Nod_Yes',1.1,{H:[-8]},{H:[19]},{H:[-4]},{H:[14]});
once('Shake_No',1.15,{H:[0,-22]},{H:[0,26]},{H:[0,-19]},{H:[0,11]});
once('Listen',1.7,'Tilt_R','Listen_R','Listen_L');
once('Think',2.1,'Look_Down',{H:[9,13,3],R:[88,-8]},'Look_Up');
once('Talk_Gesture',2.65,'Offer_R','Shrug','Point_Left','Relaxed');
once('Explain',2.25,'Open_Arms','POINT','Offer_L');
once('Ask',1.8,'Tilt_L','Plead','Shrug');
once('Agree',1.35,'Proud',{H:[15],L:[45,6]});
once('Refuse',1.9,'Fear','Stop_L','Look_R');
action('Wave_R',2.2,false,[[0,'REST'],[.23,'Greet_R'],[.36,{R:[119,64]}],[.5,'Greet_R'],[.64,{R:[119,64]}],[.77,'Greet_R'],[1,'REST']]);
action('Wave_L',2.2,false,entries.get('Wave_R').keys.map(([t,v])=>[t,reflect(v)]))
both('Salute_Action',1.5,['REST',{R:[87,14]},'Salute_R','Attention']);
both('Point',1.6,['REST','Ready','POINT',withPose('POINT',{H:[-9,-25]}),'REST']);
both('Direct',1.7,['REST','POINT','Point_Side_R','Point_Down_R','REST']);
both('Warn',1.35,['REST','Surprise','Stop_R','Stop_R','REST']);
both('Signal_Action',1.85,['REST','Signal_R','Point_Side_R','Signal_R','REST']);
once('Thank',1.8,'Plead','Bow','Relaxed');
once('Startle',1.45,[.21,'Surprise'],[.41,'Fear'],[.7,'Ready']);
once('Duck',1.65,[.28,'Defend'],[.51,'Crouch'],[.63,'Crouch']);
once('Recoil',1.65,'Ready','Fear','Surprise');
once('Sigh',2.2,'Proud','Exhausted','Sad');
once('Grieve',2.5,'Sad',{T:[19],H:[23,0,-11],L:[-22,12],R:[111,2]},'Sad');
once('Plead_Twice',1.8,'Plead','Sad','Plead');
once('Get_Angry',1.7,'Turn_L','Angry','POINT');
cycle('Laugh',1.15,'Proud','Exhausted','Proud',{H:[-18],T:[-9],L:[42,18],R:[48,21]});
cycle('Cheer',1,'Delight',{L:[93,29],R:[103,31],T:[9]},'Hands_Up',{L:[104,32],R:[94,28],T:[8]});
cycle('Flail',1.05,'Signal_R','Balance_L','Signal_L','Balance_R');
cycle('Dance_Sway',2,'Lean_L','Delight','Lean_R','A_Pose');
cycle('Dance_Disco',1.85,'Point_Side_L','Signal_R','Point_Side_R','Signal_L');
cycle('Dance_Bounce',1.4,'Wide_Stance','Shrug','Crouch','Open_Arms');
cycle('Clap',.9,'Open_Arms',{L:[86,-15],R:[86,-15]});
group='Hands & props';
both('Reach_Action',1.7,['REST','Reach_R','Offer_R','REST'],prop);
both('Grab_Overhead',2.2,['REST','Look_Up','Reach_High_R','Offer_R','REST'],prop);
both('Throw',2.15,['REST','Wind_Up_R',{R:[93,17],L:[13,17],T:[0,-5]},'Follow_Through_R','REST'],prop);
both('Pull_Lever',2.2,['REST','Reach_High_R','Reach_R','Reach_Low_R','REST'],prop);
both('Knock',2,['REST','Reach_R','Offer_R','Reach_R','Offer_R','REST'],prop);
both('Open_Door',2,['REST','Reach_R','Offer_R','Turn_R','REST'],prop);
both('Close_Door',1.75,['REST','Turn_R','Offer_R','Reach_R','REST'],prop);
const task=(id,d,keys,note=prop)=>action(id,d,false,keys,note);
task('Counter_Handoff',2.2,['REST','Cradle','Offer_R','Reach_R','Offer_R','REST'],partner);
task('Eat_Scoop',2.5,['REST','Offer_R',{R:[106,-5],H:[9,-10]},'Look_Down','REST']);
task('Drink',2.2,['REST','Offer_L',{L:[123,-14],H:[-18,14]},'Offer_L','REST']);
task('Pick_Up',2,['REST','Crouch','Floor_Reach',withPose('Ready',{L:[24,30],R:[44,30]}),'Cradle','Carry']);
task('Put_Down',1.8,['Carry','Cradle','Crouch','Floor_Reach','REST']);
task('Floor_Tap',1.7,['REST','Crouch','Floor_Reach','Crouch','REST'],floor);
task('Lift_Box',1.9,['Crouch','Cradle','Carry','Lift']);
task('Lower_Box',1.9,['Lift','Carry','Cradle','Crouch']);
task('Catch_Ball',1.35,['Ready','Catch','Plead','Cradle']);
task('Toss_Up',1.9,['Cradle','Crouch','Lift','Look_Up','REST']);
task('Drop_Object',1.65,['Carry','Cradle','Open_Arms','Look_Down']);
task('Receive',1.5,['REST','Catch','Cradle','Carry'],partner);
task('Give',1.55,['Carry','Plead','Open_Arms','REST'],partner);
task('Show_Card',2,['REST','Cradle','HOLD_CARD','HOLD_CARD','REST']);
task('Read_Map',3,['Carry','HOLD_CARD',withPose('HOLD_CARD',{H:[10,9]}),withPose('HOLD_CARD',{H:[10,-9]}),'Carry']);
task('Push_Away',1.6,['Ready','Brace','Push','Ready']);
task('Pull_Rope',2.1,['Brace','Catch','Pull','Brace']);
task('Work_Tool',1.7,['Offer_R','Reach_High_R','Reach_Low_R','Reach_High_R','Offer_R']);
task('Steer',2.4,['Catch',{L:[115,9],R:[55,9]},'Catch',{L:[52,9],R:[113,9]},'Catch']);
task('High_Five',1.75,['REST','Greet_R','Reach_High_R','REST'],partner);
task('Hug',2.4,['REST','Open_Arms','Cradle','Open_Arms','REST'],partner);
task('Rescue_Assist',2.6,['Ready','Crouch','Reach_Low_R','Pull','Plead','Ready'],partner);
group='Levels & support';
task('Sit_Bench',2.1,['REST','Ready',withPose('Crouch',{A:.06}),'SEATED'],seat);
task('Stand_Up',1.9,['SEATED',withPose('Crouch',{A:.06}),'Ready','REST'],seat);
task('Sit_Down',2.25,['REST','Crouch','Sit_Floor'],floor);
task('Get_Up',2.1,['Sit_Floor','KNEEL','Crouch','REST'],floor);
task('Kneel_Down',1.85,['REST','Ready','KNEEL'],floor);
task('Rise_From_Kneel',1.55,['KNEEL','Ready','REST'],floor);
task('Take_Cover',1.1,['REST','Defend','Crouch'],floor);
task('Trip',1.35,['Stride_R','Balance_L','Signal_R','Landing'],floor);
task('Fall_Hold',2.25,[[0,'Ready'],[.19,'Balance_R'],[.43,withPose('Defend',{P:52,T:[0]})],[.54,'Prone'],[.92,'Prone'],[1,'Prone']],floor);
task('Fall_Back',1.7,['REST','Fear',{P:-45,L:[83,20],R:[92,20]},'Supine'],floor);
task('Roll_Over',2.4,['Supine',{P:-155,L:[158,20],R:[160,20],A:.19},{P:-225,L:[158,21],R:[160,21],A:.14},{...at('Prone'),P:-270}],floor);
task('Recover',2.25,['Prone',{P:43,L:[92,15],R:[92,15]},'KNEEL','Ready','REST'],floor);
both('Kick_Action',1.3,['REST','Balance_R','Kick_R','Ready','REST'],floor);
both('Step_Over',1.75,['REST','Balance_R','Stride_R','REST'],floor);
group='Travel';
for(const [id,d,angle,speed,extra] of [
 ['Walk_Clean',1,23,1,{}],['Run',.7,36,1,{}],['Sprint_Run',0.7,42,1,{}],['Walk_Backwards',1.25,19,-1,{}],
 ['Tiptoe',1.5,12,1,{}],['Cautious_Walk',1.8,15,1,{}],['March',1.1,32,1,{}],
 ['Carry_Walk',1.4,18,1,{hands:'Carry'}],['Push_Walk',1.5,17,1,{hands:'Push'}],['Pull_Backwards',1.5,15,-1,{hands:'Pull'}],
 ['Climb_Stairs',1.5,22,1,{rise:.28}],['Descend_Stairs',1.65,21,1,{rise:-.28}]]){
 action(id,d,true,['REST','REST'],extra.hands?prop:extra.rise?climb:'',{gait:{angle,speed,...extra}});
}
for(const [id,keys,d,z,y,note] of [
 ['Skate_Glide',['Glide_L','Ready','Glide_R','Ready'],2,2.34,0,slide],
 ['Crawl',['Prone',withPose('Prone',{L:[109,38],r:[-21,13]}),'Prone',withPose('Prone',{R:[110,38],l:[-21,13]})],2.5,.68,0,slide],
 ['Climb_Ladder',['Climb_R','Hang','Climb_L','Hang'],1.8,0,.62,climb],
 ['Descend_Ladder',['Climb_L','Hang','Climb_R','Hang'],2.1,0,-.62,climb],
 ['Swim_Front',[{P:78,L:[154,17],R:[-23,31],l:[-16],A:.39},{P:78,L:[54,67],R:[51,60],A:.39},{P:78,L:[-22,34],R:[156,19],r:[-16],A:.39},{P:78,L:[66,51],R:[63,51],A:.39}],1.6,1.35,0,wet],
 ['Backstroke',['Float',withPose('Float',{L:[140,17]}),'Float',withPose('Float',{R:[140,17]})],2.1,1.3,0,wet],
 ['Tread_Water',[{L:[36,65],R:[36,65],l:[32],r:[-11],A:.23},{L:[24,23],R:[24,23],l:[-11],r:[32],A:.33}],1.6,0,0,wet]
]){
 action(id,d,true,[...keys,keys[0]],note,{travel:[0,y,z]});
}
both('Side_Step',1.4,['REST',{r:[0,26],L:[35,10],R:[-21,12]},'Wide_Stance',{l:[0,24],R:[20,15]},'REST'],floor);
for(const id of ['Side_Step_L','Side_Step_R'])entries.get(id).travel=[id.endsWith('L')?.49:-.49,0,0];
for(const [id,d,distance,height] of [['Jump',1.8,0,.42],['Long_Jump',1.95,1.05,.54],['Hop',1.65,0.32,.21]]){
 action(id,d,false,[[0,'REST'],[.17,'Takeoff'],[.51,withPose('Jump_Apex',{L:[113,46],R:[122,35]})],[.77,'Landing'],[1,'REST']],air,{jump:{height,distance}});
}
task('Dive_In',2.25,['Ready','Takeoff','Dive',{P:82,L:[161,9],R:[161,9],A:.18}],wet);
for(const [id,yaw] of [['Pivot_Left',90],['Pivot_Right',-90],['Turn_Around',180]]){
 action(id,1.45,false,['REST',{l:[21,6],R:[23,7],Y:yaw*.25},{r:[21,6],L:[23,7],Y:yaw*.74},{Y:yaw}],floor);
}
export const bank=entries;
export const poseKey=at;

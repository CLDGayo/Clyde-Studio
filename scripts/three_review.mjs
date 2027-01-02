// Build an offline GLB player. Keep design stills separate from full motion captures.
import {createHash} from 'node:crypto';
import {existsSync, mkdirSync, readFileSync, realpathSync, writeFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import {dirname, resolve, sep} from 'node:path';
import {pathToFileURL} from 'node:url';
import {parseArgs} from 'node:util';

function need(test, message) {
    if (!test) throw Error(message);
}
const {positionals, values} = parseArgs({allowPositionals:true,
    options:{frames:{type:'string'}, native:{type:'boolean'}, final:{type:'boolean'}, reference:{type:'string'}, camera:{type:'string'}, only:{type:'string'}, design:{type:'boolean'}, views:{type:'string'}}});
need(positionals.length === 2, 'Usage: three_review.mjs TAKE.json REVIEW.html [--design [--views NEW_DIR] | [--frames NEW_DIR [--native | --final] [--only F,F]] [--reference NEW.ndjson] [--camera NEW.json]]');
const design = !!values.design;
need(!design || !(values.frames || values.reference || values.camera),'Use --views for design only. Motion capture requires an animated take');
need(!values.views || design,'--views requires --design');
need(!values.final || values.frames && !values.native && !design,'--final draws the finished film: give it --frames and no --native');
values.native ||= values.final;   // the same pictures, drawn on the graphics chip
need(!values.native || values.frames,'--native requires --frames for a separate full-resolution comparison');
need(!values.only || values.frames && !design,'--only picks frames of --frames');
const [takePath, output] = positionals.map(path=>resolve(path));
const images = (values.frames || values.views) && resolve(values.frames || values.views);
const reference = values.reference && resolve(values.reference);
const cameraCheck = values.camera && resolve(values.camera);
const outputs = [output,images,reference,cameraCheck].filter(Boolean);
need(new Set(outputs).size === outputs.length && outputs.every(path=>!existsSync(path)), 'Choose fresh, distinct destinations');
const takeBytes = readFileSync(takePath);
const take = JSON.parse(takeBytes);
const {title,start,end,fps,width,height,shots,marks=[]} = take;
const word = s=>typeof s === 'string' && s.trim();
const integer = Number.isSafeInteger;
need(word(title) && word(take.glb), 'Supply a title and a local GLB path');
need(integer(start) && integer(end) && start>=0 && (design ? end>=start : end>start) && end<=999999, 'Expected an inclusive six-digit frame range');
need(integer(fps) && fps>0 && [width,height].every(v=>integer(v)&&v>=8&&v%8===0), 'Invalid fps or raster');
if (Object.hasOwn(take,'delivery')) {
    const presets = JSON.parse(readFileSync(new URL('./delivery_formats.json',import.meta.url),'utf8'));
    const raster = presets[take.delivery];
    need(typeof take.delivery==='string' && Array.isArray(raster) &&
        width===raster[0] && height===raster[1] && [24,60].includes(fps), 'Delivery raster or fps mismatch');
}
const only = values.only && new Set(values.only.split(',').map(Number));   // stills to look at, never a film
need(!only || [...only].every(f=>integer(f) && f>=start && f<=end),'--only needs frames of this take, as in 120,1320');
const divisor = design || values.native ? 1 : 4;
const captureWidth = width/divisor, captureHeight = height/divisor;
need(Array.isArray(marks) && marks.every(m=>integer(m.frame) && m.frame>=start && m.frame<=end && word(m.label)), 'Invalid review mark');
const glbPath = resolve(dirname(takePath),take.glb);
const glb = readFileSync(glbPath);
need(glb.length>=20 && glb.readUInt32LE(0)===0x46546c67 && glb.readUInt32LE(4)===2 &&
    glb.readUInt32LE(8)===glb.length && glb.readUInt32LE(16)===0x4e4f534a,'Expected a complete binary glTF 2.0 file');
const manifest = JSON.parse(glb.toString('utf8',20,20 + glb.readUInt32LE(12)));
for (const item of [...manifest.buffers || [], ...manifest.images || []])
    need(item.uri == null || item.uri.startsWith('data:'), 'Embed all buffers and textures in the GLB');
const still = design && !manifest.animations?.length;
const animated = new Set(), changing = new Set();   // has movement keys; keys that really change
const continuous = take.profile === 'continuous' || take.profile === 'long';
const parent = new Map(manifest.nodes.flatMap((n,i)=>(n.children||[]).map(child=>[child,i])));
const cameraTracks = new Map();
if (continuous && !design) manifest.nodes.forEach((node,i)=>{
    if (node.camera == null) return;
    for (let n=i; n!=null && !cameraTracks.has(n); n=parent.get(n)) cameraTracks.set(n,[]);
});
// Check the pose intervals that overlap the shot. The full cut still measures
// how often the camera moves and whether a move is readable on screen.
function movesDuring(index, shot) {
    // Match Float32 GLB key times and the Three.js playback sampler at cuts.
    const lo=Math.fround((shot.start-start)/fps), hi=Math.fround((shot.end-start)/fps);
    for (let n=index; n!=null; n=parent.get(n)) {
        for (const {times,keys,step} of cameraTracks.get(n)) {
            // Unpacked or cubic tracks are checked by the actual playback review.
            if (!times || !keys) return true;
            const {size,data}=keys;
            for (let i=1; i<times.count; i++) {
                const t=times.data[i];
                if (t<=lo+1e-6) continue;
                if (times.data[i-1]>=hi-1e-6 || (step && t>hi+1e-6)) break;
                let delta=0, opposite=0;
                for (let j=i*size; j<(i+1)*size; j++) {
                    delta=Math.max(delta,Math.abs(data[j]-data[j-size]));
                    opposite=Math.max(opposite,Math.abs(data[j]+data[j-size]));
                }
                // Opposite quaternion signs describe the same rotation.
                if (delta>1e-5 && (size!==4 || opposite>1e-5)) return true;
            }
        }
    }
    return false;
}
if (!still) {
    need(manifest.animations?.length === 1,'Export one full timeline as a single animation clip');
    const clip = manifest.animations[0];
    const clocks = clip.samplers.map(s=>manifest.accessors[s.input]);
    const duration = (end-start)/fps;
    need(Math.min(...clocks.map(a=>a.min[0]))===0 &&
         Math.abs(Math.max(...clocks.map(a=>a.max[0]))-duration) < .01/fps,
         'Clip duration mismatch. Include time zero and the last held frame');
    for (const {target} of clip.channels)
        if (['translation','rotation'].includes(target.path)) animated.add(target.node);
    refuseImportFaults(clip);
}
// Blender stops on these three only after the long capture, so name them before it starts.
function refuseImportFaults(clip) {
    const {accessors,bufferViews,nodes,meshes=[]} = manifest;
    const bin = 28 + glb.readUInt32LE(12);
    const floats = index=>{
        const a = accessors[index], view = bufferViews[a.bufferView];
        const size = {SCALAR:1,VEC2:2,VEC3:3,VEC4:4,MAT4:16}[a.type];
        // ponytail: tightly packed 32-bit floats only, which is what GLTFExporter writes. Others are left to Blender.
        if (!view || a.sparse || a.componentType!==5126 || (view.byteStride ?? 4*size)!==4*size) return null;
        const at = bin + (view.byteOffset||0) + (a.byteOffset||0);
        return {size,count:a.count,data:new Float32Array(glb.buffer.slice(glb.byteOffset+at,glb.byteOffset+at+4*size*a.count))};
    };
    const called = index=>nodes[index].name || 'node '+index;
    const listed = names=>[...new Set(names)].slice(0,8).join(', ');
    const finite = index=>index==null || (floats(index)?.data.every(Number.isFinite) ?? true);
    const broken = nodes.filter(n=>n.mesh!=null && !meshes[n.mesh].primitives.every(p=>
        finite(p.attributes.POSITION) && finite(p.attributes.NORMAL)));
    need(!broken.length,'Not a number in the points or normals of '+listed(broken.map(n=>n.name)));
    const turned = [], hidden = new Map();
    for (const {sampler,target} of clip.channels) {
        const {input,output,interpolation} = clip.samplers[sampler];
        const keys = interpolation!=='CUBICSPLINE' && floats(output), times = keys && floats(input);
        if (target.path==='translation' || target.path==='rotation')
            cameraTracks.get(target.node)?.push({times,keys,step:interpolation==='STEP'});
        if (!keys || keys.data.some((v,i)=>Math.abs(v-keys.data[i%keys.size])>1e-5)) changing.add(target.node);
        if (!keys || !times) continue;
        if (target.path==='rotation') for (let i=0;i<keys.data.length;i+=4)
            if (!(Math.abs(Math.hypot(...keys.data.subarray(i,i+4))-1)<1e-4)) { turned.push(called(target.node)); break; }
        if (target.path==='scale') {
            // Frames where this part itself is scaled away. A held key lasts until the next one.
            const off = new Uint8Array(end-start+1);
            for (let k=0;k<keys.count;k++) if (keys.data.subarray(3*k,3*k+3).every(v=>Math.abs(v)<1e-6))
                off.fill(1,Math.round(times.data[k]*fps),k+1<keys.count ? Math.round(times.data[k+1]*fps) : off.length);
            if (off.includes(1)) hidden.set(target.node,off);
        }
    }
    need(!turned.length,'Turns that are not unit length on '+listed(turned)+'. Normalize the axis or quaternion');
    const controls = new Set(take.controls || []), unlisted = [];
    for (const [index,off] of hidden) {
        const above = [];
        for (let up=parent.get(index); up!=null; up=parent.get(up)) if (hidden.has(up)) above.push(hidden.get(up));
        const own = off.map((v,f)=>+(v && !above.some(o=>o[f])));
        if (own.includes(1) && own.includes(0) && !controls.has(nodes[index].name)) unlisted.push(called(index));
    }
    need(!unlisted.length,unlisted.length+' parts switch on or off while their parent shows. List them in controls: '+listed(unlisted));
}
const {shadowKeys=[],shadowSpan=24} = take;
need(Array.isArray(shadowKeys) && shadowKeys.every(word) && new Set(shadowKeys).size===shadowKeys.length &&
     Number.isFinite(shadowSpan) && shadowSpan>0,'Expected unique shadowKeys and a positive shadowSpan in metres');
const shadowNodes = new Map();
const cameras = new Map();
function visit(index,moving,changes) {
    const n = manifest.nodes[index];
    if (shadowKeys.includes(n.name)) {
        const light = n.extensions?.KHR_lights_punctual?.light;
        const type = manifest.extensions?.KHR_lights_punctual?.lights?.[light]?.type;
        need(!shadowNodes.has(n.name) && ['directional','spot'].includes(type),
             'Shadow key must name one directional or spot node: '+n.name);
        shadowNodes.set(n.name,index);
    }
    moving ||= animated.has(index);
    changes ||= changing.has(index);
    if (n.camera != null) {
        need(word(n.name) && !cameras.has(n.name), 'Use unique named camera nodes');
        cameras.set(n.name,{index,moving,changes});
    }
    for (const child of n.children || []) visit(child,moving,changes);
}
for (const root of manifest.scenes[manifest.scene ?? 0].nodes) visit(root,false,false);
for (const name of shadowKeys) need(shadowNodes.has(name),'Missing shadow key: '+name);
let next=start;
const ids=new Set();
need(Array.isArray(shots) && shots.length,'Supply the shot routes');
const routes=shots.map(s=>{
    need(word(s.id) && !ids.has(s.id),'Supply unique shot IDs');
    ids.add(s.id);
    need(s.start===next && integer(s.end) && s.end>=s.start && s.end<=end,'Shots must be contiguous and in range');
    need(cameras.has(s.camera),'Missing camera for '+s.id);
    need(s.locked===undefined || typeof s.locked==='boolean','locked must be true or false for '+s.id);
    const cam = cameras.get(s.camera);
    // New plans name their profile. Keep legacy unlabelled takes playable.
    if (continuous) {
        need(s.cameraMode !== 'insert' && !s.locked && (design || movesDuring(cam.index,s)),
            'Keep '+s.id+' on the continuous path. Move into the reaction within the take.');
    }
    need(design || (s.locked ? !cam.changes : cam.moving || cam.changes),s.locked
        ? 'Moving camera for '+s.id+', which the plan says stands still. Drop locked or hold the camera'
        : 'Unanimated camera for '+s.id+'. Add "locked": true if it should stand still');
    // Preserve the same focus rows for lighting adapters and the Blender handoff.
    need(s.focus===undefined || Array.isArray(s.focus) && s.focus.length && s.focus.every((r,i)=>
        Array.isArray(r) && r.length===3 && integer(r[0]) && r[0]>=s.start && r[0]<=s.end &&
        (!i || r[0]>s.focus[i-1][0]) && r[1]>0 && r[2]>0 && Number.isFinite(r[1]+r[2])),
        'Expected focus rows of [frame, metres, opening] in order inside '+s.id);
    const camera = manifest.nodes[cameras.get(s.camera).index].camera;
    need(manifest.cameras[camera]?.type==='perspective','Expected a perspective camera for '+s.id);
    const ratio = manifest.cameras[camera].perspective.aspectRatio;
    if (take.delivery && ratio !== undefined)
        need(Number.isFinite(ratio) && Math.abs(ratio-width/height)<1e-5,
            'Recompose '+s.id+' in Three.js for the selected aspect before exporting the GLB');
    next=s.end+1;
    return {id:s.id,end:s.end,node:cameras.get(s.camera).index,...(s.focus ? {focus:s.focus} : {})};
});
need(next===end+1,'Incomplete shot coverage');
if (['hybrid','long-hybrid'].includes(take.profile)) {
    const {hybridMix} = await import('./hybrid_camera.mjs');
    const mix = hybridMix(shots);
    console.log('Hybrid camera:', JSON.stringify(mix));
    if (mix.trackingFraction <= 0.5)
        console.warn('Inserts occupy at least half the running time. Review the cutaways in the full edit.');
}
const escape = s=>s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const require = createRequire(takePath);
const threeRoot = resolve(dirname(require.resolve('three')),'..');
const three = path=>readFileSync(resolve(threeRoot,path),'utf8');
need(JSON.parse(three('package.json')).version==='0.180.0','Use three@0.180.0 beside the take JSON');
const starts=shots.map(s=>({frame:s.start,label:s.id}));
const beats=(design ? [...starts,...marks] : marks.length ? marks : starts)
    .map(m=>[m.frame,escape(m.label)]).sort((a,b)=>a[0]-b[0]);
const embed = text => 'data:text/javascript;base64,' + Buffer.from(text).toString('base64');
const imports = {
    'three-core': embed(three('build/three.core.min.js')),
    three: embed(three('build/three.module.min.js').replaceAll('./three.core.min.js', 'three-core')),
    utils: embed(three('examples/jsm/utils/BufferGeometryUtils.js')),
    loader: embed(three('examples/jsm/loaders/GLTFLoader.js').replace('../utils/BufferGeometryUtils.js', 'utils')),
    orbit: embed(three('examples/jsm/controls/OrbitControls.js')),
    environment: embed(three('examples/jsm/environments/RoomEnvironment.js')),
};
// Optional, episode-owned sky. Bind its bytes to the take that is hashed for
// the workprint. No network loads or file paths from inside the browser.
const fx=take.visualEffects;
let skyBytes, skyLoader;
if (fx !== undefined) {
    need(fx && typeof fx==='object' && !Array.isArray(fx),'Expected a visualEffects object');
    imports['preview-fx']=embed(readFileSync(new URL('./preview_fx.mjs',import.meta.url),'utf8'));
    if (fx.mirror) imports.reflector=embed(three('examples/jsm/objects/Reflector.js'));
    if (fx.hdri !== undefined) {
        need(word(fx.hdri) && /\.(hdr|exr)$/i.test(fx.hdri),'Expected a local HDR or EXR sky');
        const base=realpathSync(dirname(takePath));
        const file=realpathSync(resolve(base,fx.hdri));
        need(file.startsWith(base+sep),'Keep the working HDRI beside or below the take');
        skyBytes=readFileSync(file);
        need(createHash('sha256').update(skyBytes).digest('hex')===fx.hdriSha256,
            'Sky changed or hdriSha256 is missing. Match the approved sky to the take');
        skyLoader=/\.exr$/i.test(fx.hdri)?'EXRLoader':'HDRLoader';
        if (skyLoader==='EXRLoader') imports.fflate=embed(three('examples/jsm/libs/fflate.module.js'));
        imports.panorama=embed(three('examples/jsm/loaders/'+skyLoader+'.js')
            .replace('../libs/fflate.module.js','fflate'));
    }
}
const html = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#0c141e">
<link rel="icon" href="data:,">
<title>${escape(title)} · Kreelux</title>
<!-- ${three('LICENSE')} -->
<style>
:root {
    color-scheme: dark;
    --white: #f7f6f2; --dim: #a2b4c6; --line: #ffffff24; --amber: #ffc577;
    --mono: ui-monospace, "SFMono-Regular", Consolas, monospace;
    font: 15px/1.4 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    color: var(--white); background: #0b131e;
}
* { box-sizing: border-box }
body {
    margin: 0; display: grid; place-items: center; min-height: 100svh;
    padding: clamp(18px, 3.5svh, 54px) 24px;
    background: radial-gradient(ellipse at 28% 26%, #26384c 0%, #111f2e 34%, #0a121d 75%);
}
main {
    display: grid; align-items: center; gap: clamp(28px, 5vw, 86px);
    grid-template-columns: minmax(0, min(${Math.min(112,90*width/height)}svh, 710px)) minmax(315px, 372px);
    max-width: 100%;
}
#stage {
    position: relative; width: 100%; aspect-ratio: ${width}/${height}; border-radius: 12px;
    background: #131c29; overflow: hidden; box-shadow: 0 24px 80px #02091160, 0 0 0 1px #ffffff24;
}
#stage canvas { width: 100%; height: 100%; display: block; touch-action: pan-y }
#stage.orbit canvas { cursor: grab; touch-action: none }
#stage.orbit canvas:active { cursor: grabbing }
#status {
    position: absolute; inset: 0; display: grid; place-items: center;
    margin: 0; padding: 2rem; text-align: center; color: var(--dim); background: #101a28;
}
#status:empty { display: none }
aside { display: grid; gap: clamp(22px, 4svh, 40px); align-content: center }
header { display: grid; gap: 10px }
.brand, .caption, .meta { font: 11px/1.4 var(--mono); text-transform: uppercase; letter-spacing: .12em }
.brand { display:flex; gap:10px; align-items:center; color:var(--amber); font-weight:600; letter-spacing:.17em }
.brand span { color: var(--dim); letter-spacing:.1em; font-weight:400 }
.brand svg { width: 22px; height: 22px }
h1 { overflow-wrap:anywhere; margin: 7px 0 2px; font: normal clamp(37px, 5svh, 48px)/1.04 Georgia, serif; letter-spacing: -.035em }
header p { margin: 0; color: var(--dim); font-size: 15px }
button, input { font: inherit; color: inherit; cursor: pointer; touch-action: manipulation }
button {
    display: inline-flex; border: none; border-radius: 7px; background: transparent;
    padding: 0; align-items: center; justify-content: center; line-height: 1.2; gap: 7px;
    transition: background .12s, color .12s;
}
button:hover { color: var(--amber); background: #ffffff09 }
button:focus-visible, input:focus-visible { outline: 2px solid var(--amber); outline-offset: 4px }
svg { display: block; width: 20px; height: 20px; fill: none; stroke: currentColor; stroke-width: 1.65; stroke-linecap: round; stroke-linejoin: round }
button[aria-pressed=true] { color: var(--amber) }
.pills { display:flex; gap: 2px; border-radius: 10px; background: #050b136e; box-shadow: inset 0 0 0 1px #ffffff18; padding: 4px }
.pills button { flex: 1; min-height: 34px; font-size: 13px; color: var(--dim); font-weight: 500 }
.pills button[aria-pressed=true] { color:var(--white); background: #324255; box-shadow: 0 1px 3px #0003 }
.views { margin-top: 12px }
.views svg { width: 16px; height: 16px }
.row { display: flex; align-items: center; justify-content: space-between }
.meta { letter-spacing:.08em; color:var(--dim) }
output { font: 600 14px/1.5 var(--mono); letter-spacing:.05em; color:var(--amber) }
input[type=range] {
    display:block; -webkit-appearance: none; appearance: none; margin: 4px 0 14px; width: 100%;
    height: 24px; background: linear-gradient(to right,var(--amber) var(--p,0%),#506073 var(--p,0%)) center/100% 3px no-repeat;
}
input::-webkit-slider-thumb { -webkit-appearance: none; background: var(--amber); width: 13px; height: 13px; border-radius: 100% }
input::-moz-range-thumb { background: var(--amber); width: 13px; height: 13px; border: none; border-radius: 100% }
.transport { display: flex; gap: 4px; align-items: center }
.transport button, #loop { width: 34px; height: 40px }
#toggle { width: 42px; height: 42px; color: #241705; background:var(--amber); border-radius: 100% }
#toggle:hover { background:#ffda99 }
#toggle[aria-label=Play] .pause, #toggle[aria-label=Pause] .play { display:none }
#toggle svg { width: 21px; height: 21px; fill: currentColor; stroke:none }
.speed { width: 42% }
.speed button { font: 12px var(--mono); min-height: 30px; letter-spacing:-.04em; padding: 0 2px }
#loop { color: var(--dim) }
#loop[aria-pressed=true] { color: var(--amber) }
.caption { margin-bottom: 10px; color:var(--dim) }
.beats { max-height:34svh; overflow:auto; }
.beats button {
    border-top: 1px solid var(--line); border-radius: 0; font-size: 14px; min-height: 42px;
    width:100%; justify-content:flex-start; gap:12px;
}
.beats button::before { content:""; width: 6px; height:6px; border-radius:100%; background:#587084 }
.beats button[aria-current=true] { color:var(--amber) }
.beats button[aria-current=true]::before { background:var(--amber); box-shadow:0 0 9px #ffc57777 }
.beats span { margin-left: auto; color:var(--dim); font: 12px var(--mono) }
.beats button[aria-current=true] span { color:inherit }
.hint { margin:12px 0 0; color:var(--dim); font-size:12px }
@media(min-width:721px) and (max-height:700px) {
    aside { gap: 15px } .beats button { min-height: 34px } .views { margin-top:6px } h1 { font-size: 33px; margin:0 }
}
@media(max-width:720px) {
    body { padding: 16px; align-items:start }
    main { grid-template-columns: minmax(0, 405px); gap: 18px; justify-items:center }
    #stage { width: min(100%,35svh) }
    aside { width:100%; gap:20px }
    .transport { gap:0 }
    header { gap: 6px; text-align:center }
    header p, .brand { display:none }
    h1 { margin:0; font-size:26px }
    h1 br { display:none }
    .views { margin-top:8px }
    .hint { display:none }
}
</style>
</head>
<body>
<main>
  <div id="stage"><p id="status" role="status">Loading the scene…</p></div>
  <aside>
    <header>
      <div class="brand">
        Kreelux <span id="route"></span>
      </div>
      <h1>${escape(title)}</h1>
      <p>Three.js ${design?'design':'motion'} review</p>
      <div class="pills views" role="group" aria-label="View">
        <button id="shot" aria-pressed="true"><svg viewBox="0 0 24 24" aria-hidden="true"><rect x="2" y="5" width="14" height="14" rx="2"/><path d="m16 10 6-4v12l-6-4"/></svg>Shot camera</button>
        <button id="inspect" aria-pressed="false"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 2 9 5v10l-9 5-9-5V7zM3 7l9 5 9-5m-9 5v10"/></svg>Inspect 3D</button>
      </div>
    </header>
    <section aria-label="Playback" ${still?'hidden':''}>
      <div class="row"><output id="count" for="scrub">F${start}</output><span class="meta">${fps} fps &nbsp; / &nbsp; ${start}–${end}</span></div>
      <input id="scrub" type="range" min="${start}" max="${end}" value="${start}" aria-label="Source frame">
      <div class="row">
        <div class="transport">
          <button id="prev" title="Previous frame (←)" aria-label="Previous frame"><svg viewBox="0 0 24 24"><path d="M5 5v14M19 5 8 12l11 7z"/></svg></button>
          <button id="toggle" aria-label="Play" title="Play or pause (Space)"><svg viewBox="0 0 24 24"><path class="play" d="M6 3v18l15-9z"/><path class="pause" d="M5 4h5v16H5zM14 4h5v16h-5z"/></svg></button>
          <button id="next" title="Next frame (→)" aria-label="Next frame"><svg viewBox="0 0 24 24"><path d="M19 5v14M5 5l11 7-11 7z"/></svg></button>
        </div>
        <div class="pills speed" role="group" aria-label="Playback speed">
          <button data-rate=".25" aria-pressed="false">0.25×</button>
          <button data-rate=".5" aria-pressed="false">0.5×</button>
          <button data-rate="1" aria-pressed="true">1×</button>
        </div>
        <button id="loop" aria-pressed="true" title="Repeat" aria-label="Repeat"><svg viewBox="0 0 24 24"><path d="M3 11V9a3 3 0 0 1 3-3h14l-4-4m4 4-4 4M21 13v2a3 3 0 0 1-3 3H4l4 4m-4-4 4-4"/></svg></button>
      </div>
    </section>
    <section class="beats" aria-label="${design?'Design views':'Contact frames'}">
      <div class="caption">${design?'Design views':marks.length?'Contact frames':'Shots'}</div>
      ${beats.map(([frame, text]) => '<button data-frame="' + frame + '">' + text + '<span>F' + frame + '</span></button>').join('\n      ')}
      <p id="hint" class="hint">Jump to a frame. Use ← and → to step.</p>
    </section>
  </aside>
</main>
<script type="importmap">${JSON.stringify({imports})}</script>
<script type="module">
import * as T from 'three';
import { GLTFLoader } from 'loader';
import { OrbitControls } from 'orbit';
import { RoomEnvironment } from 'environment';
const byId = id => document.getElementById(id);
const stage = byId('stage');
const status = byId('status');
const scrub = byId('scrub');
const first = +scrub.min, last = +scrub.max, fps = ${fps}, aspect = ${width/height};
const capture = location.hash === "#capture";
const still = ${still};
const marks = Array.from(document.querySelectorAll('[data-frame]'));
const rates = Array.from(document.querySelectorAll('[data-rate]'));
const pressed = (element, value) => element.setAttribute('aria-pressed', String(value));

async function init() {
    const renderer = new T.WebGLRenderer({antialias:true});
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = T.PCFSoftShadowMap;
    renderer.toneMapping = T.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.05;
    renderer.setPixelRatio(capture?1:Math.min(devicePixelRatio, 2));
    renderer.domElement.setAttribute('aria-label','Three.js scene');
    stage.append(renderer.domElement);
    const scene = new T.Scene();
    scene.background = new T.Color(0xa2bed9);
    const raw = atob('${glb.toString('base64')}');
    const bytes = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
    const asset = await new GLTFLoader().parseAsync(bytes.buffer, '');
    scene.add(asset.scene);
    const clip = asset.animations[0];
    const mixer = still ? null : new T.AnimationMixer(asset.scene);
    const action = mixer?.clipAction(clip);
    if (action) {
        action.clampWhenFinished = true;
        action.setLoop(T.LoopOnce, 1).play();
    }

    // Preserve authored lights. Add neutral review lighting for a bare motion export.
    let lit=false;
    asset.scene.traverse(node=>{ if(node.isLight) lit=true; });
    // glTF keeps the lamp and its aim, but omits Three.js shadow settings.
    const shadowNodes = ${JSON.stringify([...shadowNodes.values()])};
    const span = ${shadowSpan}, suns=[];
    asset.scene.traverse(node=>{
        if (!shadowNodes.includes(asset.parser.associations.get(node)?.nodes)) return;
        const lamp=node.isLight ? node : node.children.find(o=>o.isLight);
        if (!lamp?.shadow) throw Error('Unavailable shadow key '+node.name);
        lamp.castShadow=true;
        lamp.shadow.mapSize.set(1024,1024);
        lamp.shadow.normalBias=.006;
        if (lamp.isDirectionalLight) suns.push(lamp);
        else {
            const c=lamp.shadow.camera;
            c.near=.01; c.far=lamp.distance || span*2;
            c.updateProjectionMatrix();
        }
    });
    if (!lit) {
        const room = new RoomEnvironment();
        const pmrem = new T.PMREMGenerator(renderer);
        scene.environment = pmrem.fromScene(room, .03).texture;
        scene.environmentIntensity = .35;
        pmrem.dispose();
        room.dispose();
        scene.add(new T.HemisphereLight(0xe4f0ff, 0xbbcfe5, 1.55));
        const sun = new T.DirectionalLight(0xffe1bb, 2.6);
        sun.position.set(-4,7,4);
        sun.castShadow = true;
        sun.shadow.normalBias = .006;
        scene.add(sun);
        const rim = new T.DirectionalLight(0xc9e4ff, 1.45);
        rim.position.set(2,4,-6);
        scene.add(rim);
    }
    asset.scene.traverse(node => {
        if (!node.isMesh) return;
        if (shadowNodes.length && !node.geometry.hasAttribute('normal')) node.geometry.computeVertexNormals();
        const mats = Array.isArray(node.material) ? node.material : [node.material];
        node.castShadow = !node.userData.kreeluxParticle && !mats.every(m => m.transparent && m.opacity < 0.6);
        node.receiveShadow = true;
    });

    // GLTFLoader may sanitize a name. Route by the original node index.
    const cuts = ${JSON.stringify(routes).replaceAll('<','\\u003c')};
    const cameraNodes = new Map();
    asset.scene.traverse(node=>{
        if (node.isCamera) cameraNodes.set(asset.parser.associations.get(node)?.nodes,node);
    });
    for (const cut of cuts) {
        cut.camera = cameraNodes.get(cut.node);
        if (!cut.camera) throw Error('Camera unavailable for '+cut.id);
    }
    if (!still && (!clip.tracks.length || Math.abs(clip.duration-(last-first)/fps)>=.01/fps))
        throw Error('The loaded clip does not span the timeline');
    function sample(index) {
        if (!Number.isInteger(index) || index<first || index>last) throw Error('Frame outside the approved take');
        const cut = cuts.find(c=>index<=c.end);
        if (action) {
            action.paused = false;
            // glTF clocks use float32. Hit stepped keys on their authored frame.
            mixer.setTime(index===last ? clip.duration : Math.fround((index-first)/fps));
        }
        asset.scene.updateMatrixWorld(true);
        // Fit the directional shadow box around the shot, even far from the world origin.
        for (const sun of suns) {
            const c=sun.shadow.camera;
            sun.shadow.updateMatrices(sun);
            const p=new T.Vector3(0,0,-span/3).applyMatrix4(cut.camera.matrixWorld).applyMatrix4(c.matrixWorldInverse);
            c.left=p.x-span/2; c.right=p.x+span/2;
            c.bottom=p.y-span/2; c.top=p.y+span/2;
            c.near=-p.z-span; c.far=-p.z+span;
            c.updateProjectionMatrix();
        }
        return cut.camera;
    }
    const free = new T.PerspectiveCamera(45,aspect,0.01,1000);
    let shot;
    let inspect = false, dirty = true, playing = false, loop = true;
    let frame = -1, cursor = first, speed = 1, prior = 0;
    const orbit = new OrbitControls(free,renderer.domElement);
    orbit.enabled = false;
    orbit.minDistance = 0.04;
    orbit.addEventListener('change', () => { dirty = true; });
    function resize() {
        const w = capture ? ${captureWidth} : stage.clientWidth;
        const h = capture ? ${captureHeight} : stage.clientHeight;
        renderer.setSize(w, h, false);
        for (const cam of cameraNodes.values()) {
            if (cam.isPerspectiveCamera) cam.aspect = aspect;
            cam.updateProjectionMatrix();
        }
        dirty = true;
    }
    if (!capture) new ResizeObserver(resize).observe(stage);
    resize();
    function setView(enabled) {
        if(enabled && shot) {
            const ray = new T.Raycaster();
            ray.setFromCamera(new T.Vector2(),shot);
            const hit = ray.intersectObject(asset.scene,true).find(h=>h.object.isMesh && h.object.visible);
            ray.ray.at(hit?.distance || 5,orbit.target);
            shot.getWorldPosition(free.position);
            free.far = Math.max(1000,shot.far);
            orbit.update();
        }
        inspect = enabled;
        orbit.enabled = enabled;
        renderer.domElement.style.touchAction = enabled ? 'none' : 'pan-y';
        stage.classList.toggle('orbit',enabled);
        pressed(byId('shot'),!enabled);
        pressed(byId('inspect'),enabled);
        byId('hint').textContent = enabled ? 'Drag to orbit. Scroll to zoom. Right-drag to pan.' :
            still ? 'Choose a camera view or inspect the scene in 3D.' : 'Jump to a frame. Use ← and → to step.';
        dirty = true;
    }
    function play(enable) {
        if (enable && frame === last) cursor = first;
        playing = enable;
        prior = 0;
        byId('toggle').setAttribute('aria-label', enable ? 'Pause' : 'Play');
    }
    function seek(value) {
        play(false);
        cursor = Math.max(first, Math.min(last, value));
        draw();
    }
    function draw() {
        const index = Math.floor(cursor);
        if (frame !== index) {
            frame = index;
            scrub.value = frame;
            scrub.style.setProperty('--p', (100 * (frame-first) / Math.max(1,last-first)) + '%');
            byId('count').value = 'F' + frame;
            const active = marks.filter(mark => +mark.dataset.frame <= frame).at(-1);
            for (const mark of marks) mark.setAttribute('aria-current', String(mark === active));
            shot = sample(frame);
            byId("route").textContent = cuts.find(c=>frame<=c.end).id;
            dirty = true;
        }
        if (dirty) {
            renderer.render(scene, inspect ? free : shot);
            dirty = false;
        }
    }
    function tick(now) {
        if (playing) {
            if (prior) cursor += (now - prior) * fps * speed / 1000;
            prior = now;
            if (cursor >= last + 1) {
                if (loop) cursor = first + (cursor - first) % (last-first+1);
                else { cursor = last; play(false); }
            }
        }
        draw();
        requestAnimationFrame(tick);
    }
    byId('shot').onclick = () => setView(false);
    byId('inspect').onclick = () => setView(true);
    byId('toggle').onclick = () => play(!playing);
    byId('loop').onclick = () => { loop = !loop; pressed(byId('loop'),loop); };
    byId('prev').onclick = () => seek(frame-1);
    byId('next').onclick = () => seek(frame+1);
    scrub.oninput = () => seek(+scrub.value);
    for (const rate of rates) rate.onclick = () => {
        speed = +rate.dataset.rate;
        for (const el of rates) pressed(el, el === rate);
    };
    for (const mark of marks) mark.onclick = () => {
        if (still) setView(false);
        seek(+mark.dataset.frame);
    };
    document.addEventListener('visibilitychange', () => { prior = 0; });
    document.addEventListener('keydown', event => {
        if (event.altKey || event.metaKey || event.ctrlKey) return;
        if (!still && event.code === 'Space' && event.target.tagName !== 'BUTTON') play(!playing);
        else if (event.code === 'ArrowLeft') seek(frame-1);
        else if (event.code === 'ArrowRight') seek(frame+1);
        else return;
        event.preventDefault();
    });
    setView(false);
    if (still || capture || matchMedia('(prefers-reduced-motion: reduce)').matches) seek(first);
    else play(true);
    draw();
    const byName = new Map();
    asset.scene.traverse(node=>{
        const idx = asset.parser.associations.get(node)?.nodes;
        const name = asset.parser.json.nodes[idx]?.name;
        if (name) byName.set(name, byName.has(name) ? null : node);
    });
    function resolve(name) {
        const obj = byName.get(name);
        if (!obj) throw Error('Missing or ambiguous GLB node '+name);
        return obj;
    }
    ${fx ? `
    const {previewFX,skyTexture}=await import('preview-fx');
    const settings=${JSON.stringify(fx).replaceAll('<','\\u003c')};
    let sky;
    ${skyBytes ? `
    const {${skyLoader}:Loader}=await import('panorama');
    const buffer=Uint8Array.from(atob('${skyBytes.toString('base64')}'), c=>c.charCodeAt(0)).buffer;
    const decoded=new Loader().setDataType(T.FloatType).parse(buffer);
    sky=skyTexture(T,decoded,${skyLoader==='HDRLoader'});
    ` : ''}
    previewFX(T,{scene,renderer,resolve,settings,sky,
        Reflector:settings.mirror ? (await import('reflector')).Reflector : null});
    ` : ''}
    window.kreeluxReview = {scene:asset.scene,clip,sample,resolve,lit};
    if (capture) window.kreeluxReview.png = index=>{
        renderer.render(scene, sample(index));
        if (renderer.getContext().isContextLost()) throw Error('Lost WebGL context');
        return renderer.domElement.toDataURL('image/png').split(',')[1];
    };
    status.textContent = '';
    if (!capture) requestAnimationFrame(tick);
}
init().catch(error => {
    console.error(error);
    status.dataset.error = "true";
    status.textContent = 'The preview could not start. Open this file in a browser with WebGL 2 enabled. ' + error.message;
});
</script>
</body>
</html>`;
const sha = bytes=>createHash('sha256').update(bytes).digest('hex');
const take_sha256 = sha(takeBytes), glb_sha256 = sha(glb);
function verifySources() {
    need(sha(readFileSync(takePath))===take_sha256 && sha(readFileSync(glbPath))===glb_sha256,
        'The take or GLB changed during review. Discard the stale output');
}
async function checkFinal(page) {
    const gpu = await page.evaluate(()=>{
        const gl = document.createElement('canvas').getContext('webgl2'), info = gl?.getExtension('WEBGL_debug_renderer_info');
        return info ? gl.getParameter(info.UNMASKED_RENDERER_WEBGL) : 'unknown';
    });
    need(!/swiftshader|software|unknown/i.test(gpu),'The final film needs the graphics chip. The browser offers '+gpu);
    console.log('Drawing '+captureWidth+' x '+captureHeight+' at '+fps+' fps on '+gpu);
}
if (cameraCheck) mkdirSync(dirname(cameraCheck),{recursive:true});
writeFileSync(output, html, {flag:'wx'});
if (images || reference || cameraCheck) {
    const {chromium} = require('playwright');
    const browser = await chromium.launch(values.final ?
        {args:['--use-angle=metal','--enable-gpu','--ignore-gpu-blocklist','--js-flags=--max-old-space-size=8192']} :
        {args:['--use-angle=swiftshader','--enable-unsafe-swiftshader']});
    try {
        const page = await browser.newPage({offline:true});
        await page.goto(pathToFileURL(output).href+'#capture');
        await page.waitForFunction(()=>window.kreeluxReview !== undefined || document.getElementById('status').dataset.error,
                                  null,{timeout:120000});
        const error = await page.locator('#status').textContent();
        if (error) throw Error(error);
        if (values.final) await checkFinal(page);
        // Motion first: it is quick, and it stops on parts Blender would refuse before the long picture capture.
        if (reference) {
            const {saveReference} = await import('./three_reference.mjs');
            verifySources();
            await saveReference(page,takePath,reference);
        }
        if (cameraCheck) {
            const {saveCamera} = await import('./three_camera.mjs');
            await saveCamera(page,{start,end,shots,hashes:{take_sha256,glb_sha256}},cameraCheck);
            verifySources();
        }
        if (images) {
            mkdirSync(images);
            const hashes = {};
            const begun = Date.now();
            const selected = design ? new Set(beats.map(([frame])=>frame)) : null;
            for(let frame=start;frame<=end;frame++){
                if (selected && !selected.has(frame) || only && !only.has(frame)) continue;
                const data = await page.evaluate(f=>window.kreeluxReview.png(f),frame);
                const bytes = Buffer.from(data,'base64');
                need(bytes.readUInt32BE(16)===captureWidth && bytes.readUInt32BE(20)===captureHeight,
                    'Unexpected capture size at frame '+frame);
                const name=String(frame).padStart(6,'0')+'.png';
                hashes[name]=sha(bytes);
                writeFileSync(resolve(images,name),bytes,{flag:'wx'});
                const drawn = Object.keys(hashes).length, total = (only || selected)?.size ?? end-start+1;
                if (values.final && drawn%240===0) {
                    const whole = (Date.now()-begun)/drawn*total/1000;
                    console.log(drawn+' of '+total+' pictures, about '+Math.round(whole/60)+' minutes in all');
                    need(whole<=14400,'This film would take '+(whole/3600).toFixed(1)+' hours. The limit is 4. Lighten it or ask the user');
                }
            }
            verifySources();
            const record={take_sha256,glb_sha256};
            if (values.final) record.final=true;
            if (values.native) record.raster=[captureWidth,captureHeight];
            if (design) {
                record.authored_lights=await page.evaluate(()=>window.kreeluxReview.lit);
                record.shadowKeys=shadowKeys;
                record.shadowSpan=shadowSpan;
                record.views=Object.entries(hashes).map(([file,sha256])=>{
                    const frame=parseInt(file,10);
                    const {id,camera}=shots.find(s=>frame<=s.end);
                    return {frame,id,camera,file,sha256};
                });
            } else record.frames=hashes;
            writeFileSync(resolve(images,design?'views.json':'capture.json'),JSON.stringify(record),{flag:'wx'});
        }
    } finally {
        await browser.close();
    }
}
verifySources();
console.log('Offline review:', output, start+'–'+end, fps+' fps');

// Live Three.js preview. Serves the newest exported GLB under a folder (or one GLB) on
// 127.0.0.1 and reloads every open page whenever a complete new export lands.
// Usage: node three_live.mjs TARGET [--port 5174] [--fps 24]
import {createServer} from 'node:http';
import {existsSync, readFileSync, readdirSync, statSync, watch} from 'node:fs';
import {createRequire} from 'node:module';
import {basename, dirname, extname, join, relative, resolve, sep} from 'node:path';
import {parseArgs} from 'node:util';

const {positionals, values} = parseArgs({allowPositionals: true,
    options: {port: {type: 'string', default: '5174'}, fps: {type: 'string', default: '24'}}});
if (positionals.length !== 1) throw Error('Usage: three_live.mjs TARGET [--port 5174] [--fps 24]');
const target = resolve(positionals[0]);
if (!existsSync(target)) throw Error('No such file or folder: ' + target);
const folder = statSync(target).isDirectory() ? target : dirname(target);
const port = Number(values.port), fps = Number(values.fps);
if (!Number.isInteger(port) || !(fps > 0)) throw Error('Invalid --port or --fps');
const threeRoot = resolve(dirname(createRequire(join(folder, 'x.js')).resolve('three')), '..');

// A GLB is complete when its header length equals the file size.
function completeGlb(bytes) {
    return bytes.length >= 20 && bytes.readUInt32LE(0) === 0x46546c67 && bytes.readUInt32LE(8) === bytes.length;
}
function newestGlb() {
    if (target.endsWith('.glb')) return target;
    let best = null;
    const walk = dir => {
        let entries;
        try { entries = readdirSync(dir, {withFileTypes: true}); } catch { return; }
        for (const e of entries) {
            if (e.name === 'node_modules' || e.name.startsWith('.')) continue;
            const p = join(dir, e.name);
            const st = statSync(p, {throwIfNoEntry: false});  // gone or dangling: skip
            if (st?.isDirectory()) walk(p);
            else if (st?.isFile() && e.name.endsWith('.glb') && (!best || st.mtimeMs > best.t)) best = {p, t: st.mtimeMs};
        }
    };
    walk(folder);
    return best?.p ?? null;
}

let current = null;  // {path, bytes, size, mtime, version, at}
const clients = new Set();
function refresh() {
    let path, st, bytes;
    try {
        path = newestGlb();
        if (!path) return;
        st = statSync(path);
        if (current && current.path === path && current.size === st.size && current.mtime === st.mtimeMs) return;
        bytes = readFileSync(path);
    } catch { return; }
    if (!completeGlb(bytes)) return;  // still being written; the next event retries
    if (current && current.path === path && current.bytes.equals(bytes)) return void (current.mtime = st.mtimeMs);
    current = {path, bytes, size: bytes.length, mtime: st.mtimeMs, version: (current?.version ?? 0) + 1, at: new Date().toISOString()};
    const msg = `data: ${JSON.stringify(info())}\n\n`;
    for (const res of clients) res.write(msg);
    console.log(`[live] v${current.version} ${relative(folder, path)} ${(bytes.length / 1e6).toFixed(1)} MB`);
}
const info = () => current && {file: relative(folder, current.path), version: current.version, at: current.at, fps};
let timer;
watch(folder, {recursive: true}, (_, name) => {
    if (name && !String(name).endsWith('.glb')) return;
    clearTimeout(timer); timer = setTimeout(refresh, 400);
}).on('error', e => console.error('[live] watch:', e.message));  // the poll below still covers changes
setInterval(refresh, 3000);  // ponytail: polling backstop for missed fs events; cheap at this size
refresh();

const TYPES = {'.js': 'text/javascript', '.json': 'application/json'};
const hosts = new Set([`127.0.0.1:${port}`, `localhost:${port}`]);
const server = createServer((req, res) => {
    if (!hosts.has(req.headers.host)) return res.writeHead(403).end();  // blocks DNS rebinding
    let url, file;
    try { url = new URL(req.url, 'http://x'); } catch { return res.writeHead(400).end(); }
    if (url.pathname === '/') return res.writeHead(200, {'content-type': 'text/html'}).end(PAGE);
    if (url.pathname === '/events') {
        res.writeHead(200, {'content-type': 'text/event-stream', 'cache-control': 'no-store'});
        clients.add(res); req.on('close', () => clients.delete(res));
        if (current) res.write(`data: ${JSON.stringify(info())}\n\n`);
        return;
    }
    if (url.pathname === '/model.glb') {
        if (!current) return res.writeHead(404).end('No complete GLB yet');
        return res.writeHead(200, {'content-type': 'model/gltf-binary', 'cache-control': 'no-store'}).end(current.bytes);
    }
    if (url.pathname.startsWith('/three/')) {
        try { file = resolve(threeRoot, '.' + decodeURIComponent(url.pathname.slice(6))); } catch { return res.writeHead(404).end(); }
        if (!file.startsWith(threeRoot + sep) || !statSync(file, {throwIfNoEntry: false})?.isFile()) return res.writeHead(404).end();
        return res.writeHead(200, {'content-type': TYPES[extname(file)] || 'application/octet-stream'}).end(readFileSync(file));
    }
    res.writeHead(404).end();
});
server.on('error', e => { console.error(`[live] ${e.message}. Choose another --port.`); process.exit(1); });
server.listen(port, '127.0.0.1', () => console.log(`[live] http://127.0.0.1:${port}  watching ${folder}`));

const PAGE = `<!doctype html><meta charset="utf-8"><title>Kreelux live</title>
<style>
*{box-sizing:border-box}:root{--side:300px}
html,body{margin:0;height:100%;overflow:hidden;background:#0b1628;color:#e8eef8;font:14px/1.3 system-ui,-apple-system,sans-serif}
#top{position:fixed;left:0;right:0;top:0;height:58px;display:flex;align-items:center;gap:22px;padding:0 18px;background:#0b1628;border-bottom:1px solid #1f3558}
.dots{white-space:nowrap;flex:none}.dots i{display:inline-block;width:12px;height:12px;border-radius:50%;margin-right:7px}
#title{font:500 18px ui-monospace,Menlo,monospace;color:#cfd8e6;max-width:320px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#modes{display:flex;gap:4px;background:#12223d;border-radius:9px;padding:4px}
#modes button{all:unset;cursor:pointer;padding:6px 15px;border-radius:7px;font:800 18px system-ui;letter-spacing:.04em;color:#c9d6ea}
#modes button:hover{color:#fff}#modes button.on{background:#f4c430;color:#12223d}
#status{margin-left:auto;border:1.5px solid #3a5480;border-radius:7px;padding:7px 13px;font:600 13px system-ui;letter-spacing:.06em;color:#dfe7f3;display:flex;align-items:center;gap:9px;white-space:nowrap}
#pulse{width:9px;height:9px;border-radius:50%;background:#4ade80}#pulse.fresh{animation:p 1.1s ease-out 3}
@keyframes p{0%{box-shadow:0 0 0 0 #4ade80bb}100%{box-shadow:0 0 0 11px #4ade8000}}
#side{position:fixed;left:0;top:58px;bottom:0;width:var(--side);background:#14284a;padding:20px 14px;overflow:auto}
#side h2{margin:2px 10px 16px;font:800 17px system-ui;letter-spacing:.14em;color:#a9c0e0}
.row{display:flex;align-items:center;gap:11px;padding:11px 12px;margin-bottom:7px;border-radius:7px;background:#1a3058;cursor:pointer;font:500 15px ui-monospace,Menlo,monospace;color:#eef3fb}
.row:hover{background:#21406f}.row.sel{box-shadow:inset 0 0 0 2px #3fc1c9}
.row svg{flex:none}.row .t{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.row .n{margin-left:auto;color:#a9bbd6;font-size:13px}
.row .in{margin-left:auto;color:#3fc1c9;font:800 18px system-ui;padding:0 4px}
.row .n+.in{margin-left:6px}.row.back{background:none;color:#a9c0e0;padding-left:6px}
#view{position:fixed;left:var(--side);top:58px;right:0;bottom:48px;background:#ebe9e4}
#view.shot{background:#0b1628}#view canvas{display:block;margin:auto}
#chips{position:absolute;top:18px;left:18px;display:flex;gap:12px;pointer-events:none}
.chip{white-space:nowrap;background:#fff;border:2px solid #d3d6dc;border-radius:9px;padding:8px 17px;font:900 24px system-ui;color:#c4c8cf;box-shadow:0 2px 8px #0002}
.chip.done{color:#646d7b;border-color:#a3abb8}.chip.now{color:#0d1b33;border-color:#0d1b33}
#gizmo{position:absolute;left:14px;bottom:14px;width:112px;height:112px;pointer-events:none}
#err{position:absolute;top:84px;left:18px;color:#c62828;white-space:pre-wrap;font-weight:600}
#empty{position:absolute;inset:0;display:grid;place-items:center;color:#6b7280;font:600 16px system-ui}
#bar{position:fixed;left:var(--side);right:0;bottom:0;height:48px;display:flex;gap:10px;align-items:center;padding:0 14px;background:#0b1628;border-top:1px solid #1f3558}
#bar select,#bar button{background:#12223d;color:#e8eef8;border:1px solid #2c4672;border-radius:6px;padding:5px 10px;font:13px system-ui}
#bar input[type=range]{flex:1;accent-color:#f4c430}
#frame{min-width:130px;text-align:right;color:#a9bbd6;font:13px ui-monospace,Menlo,monospace}
@media (max-width:1150px){:root{--side:220px}#top{gap:12px;padding:0 12px}#title{font-size:14px;max-width:150px}#modes button{font-size:14px;padding:5px 9px}#status{font-size:11px;padding:5px 9px}.row{font-size:13px;padding:9px 10px}.chip{font-size:16px;padding:6px 11px}#chips{gap:8px}#gizmo{width:90px;height:90px}}
</style>
<div id="top"><span class="dots"><i style="background:#ff5f57"></i><i style="background:#febc2e"></i><i style="background:#28c840"></i></span>
<span id="title">waiting.scene</span>
<div id="modes"><button data-m="wire">WIRE</button><button data-m="clay" class="on">CLAY</button><button data-m="material">MATERIAL</button><button data-m="light">LIGHT</button></div>
<div id="status"><span id="pulse"></span><span id="stat">LIVE · waiting for an export</span></div></div>
<div id="side"><h2>SCENE</h2><div id="tree"></div></div>
<div id="view"><div id="empty">Waiting for the first exported GLB…</div>
<div id="chips"><span class="chip" data-s="1">1 SHAPES</span><span class="chip" data-s="2">2 MATERIALS</span><span class="chip" data-s="3">3 LIGHT</span><span class="chip" data-s="4">4 MOTION</span></div>
<svg id="gizmo" viewBox="-56 -56 112 112"></svg><div id="err"></div></div>
<div id="bar"><select id="cam"><option value="">Free orbit</option></select><button id="play">▶</button><input id="scrub" type="range" min="0" value="0"><span id="frame"></span></div>
<script type="importmap">{"imports":{"three":"/three/build/three.module.js","three/addons/":"/three/examples/jsm/"}}</script>
<script type="module">
import * as THREE from 'three';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';
const $ = id => document.getElementById(id), view = $('view');
const renderer = new THREE.WebGLRenderer({antialias: true});
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.shadowMap.autoUpdate = false; renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.05; renderer.autoClear = false;
view.prepend(renderer.domElement);
const env = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), .03).texture;
const free = new THREE.PerspectiveCamera(40, 1, 0.01, 5000); free.position.set(4, 3, 6);
const orbit = new OrbitControls(free, renderer.domElement); orbit.enableDamping = true;
const STUDIO = new THREE.Color(0xebe9e4), NIGHT = new THREE.Color(0x2b2f36);
const wire = new THREE.MeshBasicMaterial({color: 0x1f3b66, wireframe: true, side: THREE.DoubleSide});
const clay = new THREE.MeshStandardMaterial({color: 0xdcc09e, roughness: .9, metalness: 0, side: THREE.DoubleSide});
const hemi = new THREE.HemisphereLight(0xffffff, 0xb9b2a6, 1.3);
const key = new THREE.DirectionalLight(0xfff4e6, 2.4);
key.castShadow = true; key.shadow.mapSize.set(2048, 2048); 
const helpers = new THREE.Scene();  // drawn after the model, outside any override material
let grid = new THREE.GridHelper(1, 1);
const box = new THREE.Box3Helper(new THREE.Box3(), 0x3fc1c9);
box.material.depthTest = false; box.visible = false; helpers.add(grid, box);
let scene = null, model = null, mixer = null, clip = null, action = null, cams = [], authored = [];
let playing = false, frame = 0, fps = 24, placed = false, want = 0, mode = 'clay', auto = true, stage = 1, level = null;
const live = window.__live = {};
const ICON = '<svg width="20" height="20" viewBox="0 0 20 20"><path d="M10 2 18.5 17H1.5Z M10 7.5 14 14.5H6Z" fill="none" stroke="#3fc1c9" stroke-width="1.8" stroke-linejoin="round"/></svg>';

function dispose(root) {
    root.traverse(o => {
        o.geometry?.dispose(); o.skeleton?.dispose();
        if (o.isInstancedMesh || o.isBatchedMesh) o.dispose();
        for (const m of [].concat(o.material || [])) {
            for (const v of Object.values(m)) if (v?.isTexture) v.dispose();
            m.dispose();
        }
    });
}
// Robust extent: median of mesh centres and 90th-percentile reach. With a camera, "set" keeps what lies within
// its far range (Kreelux parks off-set story blocks 6 km away, beyond it) and "view" keeps what it frames.
function extent(root, cam) {
    root.updateMatrixWorld(true);
    const pts = [], b = new THREE.Box3(), v = new THREE.Vector3();
    root.traverse(o => {
        if (!o.isMesh || Math.abs(o.matrixWorld.determinant()) < 1e-12) return;
        if (!o.geometry.boundingBox) o.geometry.computeBoundingBox();
        b.copy(o.geometry.boundingBox).applyMatrix4(o.matrixWorld);
        pts.push({c: b.getCenter(new THREE.Vector3()), r: b.getSize(v).length() / 2, y: b.min.y});
    });
    const sum = list => {
        if (!list.length) return null;
        const med = k => list.map(p => p.c[k]).sort((a, b) => a - b)[list.length >> 1];
        const c = new THREE.Vector3(med('x'), med('y'), med('z'));
        const d = list.map(p => p.c.distanceTo(c) + p.r).sort((a, b) => a - b);
        const r = Math.max(d[Math.floor((d.length - 1) * .9)], .05);
        return {c, r, y: list.reduce((m, p) => p.c.distanceTo(c) <= r && p.y < m ? p.y : m, c.y)};
    };
    const all = sum(pts) || {c: new THREE.Vector3(), r: 1, y: 0};
    if (!cam) return {set: all, view: all};
    const eye = cam.getWorldPosition(new THREE.Vector3());
    const fr = new THREE.Frustum().setFromProjectionMatrix(new THREE.Matrix4().multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse));
    const set = sum(pts.filter(p => p.c.distanceTo(eye) <= cam.far)) || all;
    return {set, view: sum(pts.filter(p => fr.containsPoint(p.c))) || set};
}
function fit(E) {  // grid, studio key light and camera range follow the model's size
    helpers.remove(grid); grid.geometry.dispose(); grid.material.dispose();
    const x = E.r / 8, f = Math.pow(10, Math.floor(Math.log10(x))), cell = f * (x / f >= 5 ? 5 : x / f >= 2 ? 2 : 1);
    let n = Math.min(400, Math.max(10, Math.ceil(E.r * 6 / cell))); n += n & 1;  // even, so the gold centre line shows
    grid = new THREE.GridHelper(n * cell, n, 0xd9a93a, 0xc9c5bd);
    grid.material.transparent = true; grid.material.opacity = .85;
    grid.position.set(Math.round(E.c.x / cell) * cell, E.y - E.r * 1e-3, Math.round(E.c.z / cell) * cell);
    helpers.add(grid);
    key.position.copy(E.c).add(new THREE.Vector3(E.r * .7, E.r * 1.3, E.r * .5)); key.target.position.copy(E.c);
    Object.assign(key.shadow.camera, {left: -E.r, right: E.r, top: E.r, bottom: -E.r, near: E.r * .05, far: E.r * 4});
    key.shadow.camera.updateProjectionMatrix();
    key.shadow.normalBias = 3 * E.r / key.shadow.mapSize.x;  // about 1.5 shadow texels at any scale
    renderer.shadowMap.needsUpdate = true;
}
function range(E) {  // camera clip range covers the set and wherever the viewer starts
    free.near = Math.max(.005, E.r / 2000); free.far = Math.max(E.r * 40, free.position.distanceTo(E.c) * 4);
    orbit.maxDistance = free.far / 2; free.updateProjectionMatrix();
}
function stageOf(gltf) {
    const named = {shapes: 1, materials: 2, light: 3, motion: 4}[String(gltf.scene.userData.stage || '').toLowerCase()];
    if (named) return named;
    if (gltf.animations.length) return 4;
    if (authored.length) return 3;
    let painted = false;
    gltf.scene.traverse(o => { for (const m of [].concat(o.material || [])) if (m.map || (m.color && m.color.getHex() !== 0xffffff)) painted = true; });
    return painted ? 2 : 1;
}
function apply() {
    if (!scene) return;
    const own = mode === 'light' && authored.length > 0;
    scene.overrideMaterial = mode === 'wire' ? wire : mode === 'clay' ? clay : null;
    for (const l of authored) l.visible = own;
    hemi.visible = key.visible = !own && mode !== 'wire';
    scene.environment = own ? null : env;
    scene.environmentIntensity = mode === 'clay' ? .3 : .6;
    renderer.setClearColor(own ? NIGHT : STUDIO);
    grid.visible = !own;
    for (const b of document.querySelectorAll('#modes button')) b.classList.toggle('on', b.dataset.m === mode);
    live.mode = mode;
    renderer.shadowMap.needsUpdate = true;
}
for (const b of document.querySelectorAll('#modes button')) b.onclick = () => { mode = b.dataset.m; auto = false; apply(); };

// Sidebar: one level of the scene. Repeats share a row (Gull_1..Gull_5 → Gull ×5).
const label = o => o.userData.builder || (o.name || o.type).replace(/[\\s._-]*\\d+$/, '') || o.type;
const solid = o => { let m = false; o.traverse(c => { m ||= !!c.isMesh; }); return m; };  // has something to see
const parts = n => n.children.filter(c => !c.isLight && !c.isCamera && solid(c));
function inner(node) { for (let k = parts(node); k.length === 1 && parts(k[0]).length; k = parts(node)) node = k[0]; return node; }
function up(node) { for (let a = node.parent; a; a = a.parent) { if (a === model.parent) return null; if (inner(a) !== node) return a; } return null; }
function show(node) {
    level = inner(node);
    const tree = $('tree'), groups = new Map();
    tree.textContent = '';
    for (const c of parts(level)) {
        const k = label(c);
        if (!groups.has(k)) groups.set(k, []);
        groups.get(k).push(c);
    }
    const back = up(level);
    if (back) row('‹ ' + label(back), [], null, 'back').onclick = () => show(back);
    for (const [k, members] of groups) {
        const d = row(k, members, members.length === 1 && parts(members[0]).length ? members[0] : null);
        d.onclick = () => focus(members, d);
    }
    live.level = level.name;
}
function row(text, members, open, kind) {
    const d = document.createElement('div'), t = document.createElement('span');
    d.className = 'row' + (kind ? ' ' + kind : '');
    if (!kind) d.innerHTML = ICON;
    t.className = 't'; t.textContent = text; d.append(t);
    if (members.length > 1) { const n = document.createElement('span'); n.className = 'n'; n.textContent = '×' + members.length; d.append(n); }
    if (open) {
        const i = document.createElement('span'); i.className = 'in'; i.textContent = '›'; i.title = 'Open';
        i.onclick = e => { e.stopPropagation(); show(open); }; d.append(i);
    }
    $('tree').append(d);
    return d;
}
function focus(members, el) {
    const b = new THREE.Box3();
    for (const m of members) b.expandByObject(m);
    if (b.isEmpty()) return;
    for (const r of document.querySelectorAll('.row')) r.classList.toggle('sel', r === el);
    box.box.copy(b); box.visible = true;
    const c = b.getCenter(new THREE.Vector3()), r = Math.max(b.getSize(new THREE.Vector3()).length() / 2, .05);
    const dir = free.position.clone().sub(orbit.target).normalize();
    orbit.target.copy(c); free.position.copy(c).addScaledVector(dir, r * 2.4);
    $('cam').value = ''; size();
    live.selected = members.map(m => m.name);
}

function size() {
    const shot = $('cam').value ? cams[+$('cam').value] : null;
    let w = view.clientWidth, h = view.clientHeight;
    if (shot) w = Math.min(w, Math.round(h * 9 / 16)), h = Math.round(w * 16 / 9);
    renderer.setSize(w, h); const cam = shot || free; cam.aspect = w / h; cam.updateProjectionMatrix();
    view.classList.toggle('shot', !!shot);
}
addEventListener('resize', size); $('cam').onchange = size;
$('play').onclick = () => { playing = !playing; $('play').textContent = playing ? '⏸' : '▶'; };
$('scrub').oninput = () => { frame = +$('scrub').value; playing = false; $('play').textContent = '▶'; };

const AXES = [['X', new THREE.Vector3(1, 0, 0), '#e53935'], ['Y', new THREE.Vector3(0, 1, 0), '#3fc1c9'], ['Z', new THREE.Vector3(0, 0, 1), '#f4c430']];
const q = new THREE.Quaternion();
const seenQ = new THREE.Quaternion(0, 0, 0, 0);
function gizmo(cam) {
    cam.getWorldQuaternion(q).invert();
    if (q.angleTo(seenQ) < 1e-4) return;
    seenQ.copy(q);
    const parts = AXES.map(([n, v, c]) => { const p = v.clone().applyQuaternion(q); return {n, c, x: p.x * 34, y: -p.y * 34, z: p.z}; })
        .sort((a, b) => a.z - b.z);
    let s = '<circle r="54" fill="#d8d4cc" opacity=".6"/>';
    for (const a of parts) s += '<line x2="' + a.x + '" y2="' + a.y + '" stroke="' + a.c + '" stroke-width="4" stroke-linecap="round"/>' +
        '<circle cx="' + a.x + '" cy="' + a.y + '" r="13" fill="' + a.c + '"/>' +
        '<text x="' + a.x + '" y="' + (a.y + 6) + '" text-anchor="middle" font-family="system-ui" font-weight="800" font-size="17" fill="#0d1b33">' + a.n + '</text>';
    $('gizmo').innerHTML = s;
}

async function load(meta) {
    try {
        want = meta.version;
        const gltf = await new GLTFLoader().loadAsync('/model.glb?v=' + meta.version);
        if (meta.version !== want) return dispose(gltf.scene);  // a newer export arrived while parsing
        if (scene) { mixer?.stopAllAction(); dispose(model); }
        const keepLevel = level?.name;
        model = gltf.scene;
        scene = new THREE.Scene(); scene.add(model, hemi, key, key.target);
        authored = [];
        model.traverse(o => { if (o.isLight) authored.push(o); if (o.isMesh) o.castShadow = o.receiveShadow = true; });
        fps = meta.fps; clip = gltf.animations[0] || null; mixer = clip && new THREE.AnimationMixer(model);
        if (clip) { action = mixer.clipAction(clip); action.setLoop(THREE.LoopOnce, 1); action.clampWhenFinished = true; action.play(); }
        const last = clip ? Math.round(clip.duration * fps) : 0;
        $('scrub').max = last; frame = Math.min(frame, last);
        if (clip) mixer.setTime(frame >= last ? clip.duration : Math.fround(Math.round(frame) / fps));
        const keepCam = $('cam').value; cams = gltf.cameras;
        $('cam').innerHTML = '<option value="">Free orbit</option>';
        cams.forEach((c, i) => $('cam').add(new Option(c.name || 'Camera ' + (i + 1), String(i))));
        $('cam').value = keepCam && cams[+keepCam] ? keepCam : '';
        const {set, view: E} = extent(model, cams[0]); fit(set);
        if (!placed) {  // frame the model once, from the first camera when there is one; later reloads keep the viewer's angle
            orbit.target.copy(E.c);
            if (cams[0]) cams[0].getWorldPosition(free.position);
            else free.position.copy(E.c).add(new THREE.Vector3(E.r * 1.1, E.r * .7, E.r * 1.5));
            placed = true;
        }
        range(set);
        stage = stageOf(gltf);
        for (const c of document.querySelectorAll('.chip')) {
            c.classList.toggle('done', +c.dataset.s < stage); c.classList.toggle('now', +c.dataset.s === stage);
        }
        if (auto) mode = stage === 1 ? 'clay' : stage === 2 ? 'material' : 'light';
        apply();
        box.visible = false;
        const kept = keepLevel && model.getObjectByName(keepLevel);
        show(kept && parts(inner(kept)).length ? kept : model);
        let tris = 0;
        model.traverse(o => { if (o.isMesh) tris += (o.geometry.index ? o.geometry.index.count : o.geometry.attributes.position.count) / 3; });
        const name = model.name || meta.file.split('/').pop().replace(/\\.glb$/, '');
        $('title').textContent = name + '.scene';
        Object.assign(live, {file: meta.file, version: meta.version, loadedAt: new Date().toLocaleTimeString(), triangles: Math.round(tris),
            cameras: cams.map(c => c.name), frames: last + 1, stage: ['', 'shapes', 'materials', 'light', 'motion'][stage]});
        $('stat').textContent = 'LIVE · v' + meta.version + ' · ' + live.loadedAt + ' · ' + (tris >= 1e6 ? (tris / 1e6).toFixed(1) + ' M' : Math.round(tris).toLocaleString()) + ' triangles';
        const pulse = $('pulse'); pulse.classList.remove('fresh'); void pulse.offsetWidth; pulse.classList.add('fresh');
        $('empty').style.display = 'none'; $('err').textContent = ''; size();
    } catch (e) { $('err').textContent = 'Could not load ' + meta.file + ':\\n' + e.message; }
}
new EventSource('/events').onmessage = e => load(JSON.parse(e.data));
let then = performance.now(), shown = -1;
renderer.setAnimationLoop(now => {
    const dt = (now - then) / 1000; then = now;
    if (!scene) return;
    if (clip) {
        const last = +$('scrub').max;
        if (playing) frame = (frame + dt * fps) % (last + 1);
        const f = playing ? frame : Math.round(frame);
        action.paused = false;  // Frame 1 is time 0; the last frame is the clip end. Float32 times match glTF keys.
        mixer.setTime(playing ? Math.min(f, last) / fps : f >= last ? clip.duration : Math.fround(f / fps));
        if (playing || f !== shown) renderer.shadowMap.needsUpdate = true;
        shown = f;
        $('scrub').value = Math.floor(frame);
    }
    const shot = $('cam').value ? cams[+$('cam').value] : null, cam = shot || free;
    orbit.enabled = !shot; orbit.update();
    renderer.clear(); renderer.render(scene, cam); renderer.render(helpers, cam);
    gizmo(cam);
    live.frame = Math.floor(frame) + 1; live.camera = shot ? shot.name : 'Free orbit';
    $('frame').textContent = clip ? 'frame ' + live.frame + ' / ' + (+$('scrub').max + 1) : 'still · ' + live.camera;
});
</script>`;

// Live Three.js preview. Serves the newest exported GLB under a folder (or one GLB) on
// 127.0.0.1 and reloads every open page whenever a complete new export lands.
// Usage: node three_live.mjs TARGET [--port 5174] [--fps 24]
// The page also checks each load for glitches, and window.__look() renders the contact sheet three_look.mjs saves.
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
const info = () => current && {file: relative(folder, current.path), root: folder, version: current.version, at: current.at, fps};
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
let caught = new Set(), lastParts = null, lastFile = null;  // console warnings since the last load; part boxes of the previous load
for (const k of ['warn', 'error']) {
    const f = console[k];
    console[k] = (...a) => { if (caught.size < 20) caught.add(a.join(' ').slice(0, 240)); f.apply(console, a); };
}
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
// World box of a mesh. An instanced mesh's box covers all its instances, not the one shared shape.
const _m = new THREE.Matrix4(), _b = new THREE.Box3();
function worldBox(o, b) {
    if (o.isInstancedMesh) {  // finite, visible instances only: a zero-scale instance exports with a NaN rotation
        if (!o.geometry.boundingBox) o.geometry.computeBoundingBox();
        b.makeEmpty();
        for (let i = 0; i < o.count; i++) {
            o.getMatrixAt(i, _m);
            if (_m.elements.every(Number.isFinite) && Math.abs(_m.determinant()) > 1e-12) b.union(_b.copy(o.geometry.boundingBox).applyMatrix4(_m));
        }
        return b.isEmpty() ? b : b.applyMatrix4(o.matrixWorld);
    }
    if (!o.geometry.boundingBox) o.geometry.computeBoundingBox();
    return b.copy(o.geometry.boundingBox).applyMatrix4(o.matrixWorld);
}
// Box of what is actually visible under some objects: no switched-off meshes, no NaN, instanced boxes from good instances.
function visibleBox(list) {
    const b = new THREE.Box3(), t = new THREE.Box3();
    for (const p of list) {
        p.updateWorldMatrix(true, true);
        p.traverse(m => {
            if (!m.isMesh || Math.abs(m.matrixWorld.determinant()) <= 1e-12 || worldBox(m, t).isEmpty()) return;
            if ([t.min.x, t.min.y, t.min.z, t.max.x, t.max.y, t.max.z].every(Number.isFinite)) b.union(t);
        });
    }
    return b.isEmpty() ? null : b;
}
// Robust extent: median of mesh centres and 90th-percentile reach. With a camera, "set" keeps what lies within
// its far range (Kreelux parks off-set story blocks 6 km away, beyond it) and "view" keeps what it frames.
function extent(root, cam) {
    root.updateMatrixWorld(true);
    const pts = [], b = new THREE.Box3(), v = new THREE.Vector3();
    root.traverse(o => {
        if (!o.isMesh || Math.abs(o.matrixWorld.determinant()) < 1e-12) return;
        if (worldBox(o, b).isEmpty() || !finite(b)) return;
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
    const b = visibleBox(members);
    if (!b) return;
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

// Glitch checks: what a code mistake leaves in the export, before anyone has to spot it by eye.
const nm = o => (o.parent && o.parent !== model && o.parent.name ? o.parent.name + '/' : '') + (o.name || o.type);
const finite = b => [b.min.x, b.min.y, b.min.z, b.max.x, b.max.y, b.max.z].every(Number.isFinite);
const own = o => o.userData.name || o.name;  // the name the code gave it, before GLTFLoader cleans and numbers it
const leaf = k => k.slice(k.lastIndexOf('/') + 1).replace(/#\\d+$/, '');
function checks() {
    const out = [], seen = new Map(), b = new THREE.Box3(), v3 = new THREE.Vector3(), m4 = new THREE.Matrix4();
    model.updateMatrixWorld(true);
    // Blocks parked off-set (beyond every camera's range) may overlap each other unseen: only doubles a camera can reach count.
    const eyes = cams.map(c => [c.getWorldPosition(new THREE.Vector3()), c.far]);
    const reachable = p => !eyes.length || eyes.some(([e, far]) => e.distanceTo(p) <= far);
    model.traverse(o => {
        if (!o.isMesh) return;
        if (!o.matrixWorld.elements.every(Number.isFinite)) return out.push('non-finite transform (NaN): ' + nm(o));
        const g = o.geometry;
        if (!g.boundingBox) g.computeBoundingBox();
        if (!finite(g.boundingBox)) return out.push('empty or non-finite geometry: ' + nm(o));
        for (const m of [].concat(o.material || []))
            for (const [slot, t] of Object.entries(m)) if (t?.isTexture && !(t.image?.width > 0)) out.push('empty texture in ' + slot + ': ' + nm(o));
        if (o.isInstancedMesh) {  // a slot written twice, or left unfilled (identity, at the origin), stacks copies
            const keys = new Set();
            let twice = 0, nan = 0;
            for (let i = 0; i < o.count; i++) {
                o.getMatrixAt(i, m4);
                if (!m4.elements.every(Number.isFinite)) { nan++; continue; }
                if (Math.abs(m4.determinant()) < 1e-12) continue;  // switched off
                const k = m4.elements.map(x => x.toFixed(3)).join();
                if (keys.has(k)) twice++; else keys.add(k);
            }
            if (twice) out.push('doubled instances, same place: ' + nm(o) + ' (' + twice + ' of ' + o.count + ')');
            if (nan) out.push('NaN transform in ' + nan + ' of ' + o.count + ' instances: ' + nm(o) + ' (a zero-scale instance exports with a NaN rotation; scale it to 1e-4 or leave it out)');
        }
        if (Math.abs(o.matrixWorld.determinant()) < 1e-12) return;  // switched off by scale
        if (worldBox(o, b).isEmpty()) return;  // every instance switched off
        if (!finite(b)) return out.push('non-finite transform: ' + nm(o));
        if (b.getSize(v3).length() < 1e-3 || !reachable(b.getCenter(v3))) return;  // shrunk out of sight, or parked
        const ix = g.index, tri = ix ? [ix.count, ix.getX(0), ix.getX(1), ix.getX(2), ix.getX(ix.count - 1), ix.getX(ix.count >> 1)] : [];
        const k = g.attributes.position.count + '|' + tri + '|' + (o.isInstancedMesh ? o.count : '') + '|' + [b.min, b.max].map(v => v.toArray().map(x => x.toFixed(3))).join('|');
        if (seen.has(k)) out.push('doubled mesh, same shape in the same place: ' + nm(o) + ' and ' + nm(seen.get(k)));
        else seen.set(k, o);
    });
    for (const w of caught) out.push('console: ' + w);
    return out.length > 200 ? [...out.slice(0, 200), '… and ' + (out.length - 200) + ' more'] : out;
}
// Parts the code named, with something visible: world-box centre and size in metres. Keys are paths of the code's own
// names, so an addition elsewhere does not renumber them; identical siblings get #2, #3 in file order.
function summary() {
    const out = {}, used = new Set(), r = v => v.toArray().map(x => +x.toFixed(3));
    model.updateMatrixWorld(true);
    const walk = (o, parent) => {
        const named = o !== model && !o.isBone && !!o.userData.name;
        let key = parent;
        if (named) {
            const base = (parent ? parent + '/' : '') + o.userData.name;
            key = base;
            for (let i = 2; used.has(key); i++) key = base + '#' + i;
            used.add(key);
        }
        const b = new THREE.Box3();
        if (o.isMesh && Math.abs(o.matrixWorld.determinant()) > 1e-12 && !finite(worldBox(o, b))) b.makeEmpty();
        for (const c of o.children) b.union(walk(c, key));
        if (named && !b.isEmpty()) out[key] = {c: r(b.getCenter(new THREE.Vector3())), s: r(b.getSize(new THREE.Vector3())), p: parent, n: o.name};
        return b;
    };
    walk(model, '');
    return out;
}
// Parts are compared at frame 1, whatever frame is being looked at, so a pose never reads as a move.
function atStart(fn) {
    if (!clip) return fn();
    const t = mixer.time;
    action.paused = false; mixer.setTime(0);
    const v = fn();
    action.paused = false; mixer.setTime(t);
    return v;
}
// What changed since the previous export of the same file. Identical siblings (Window, Window#2…) pair by nearest
// centre, so adding one does not read as the others moving. A group is listed as moved only when it moved whole;
// otherwise the parts inside it that changed are listed.
function diff(prev, now, radius) {
    if (!prev) return null;
    const tol = Math.max(.02, radius * .005), pair = new Map(), groups = new Map();
    for (const [side, list] of [[0, prev], [1, now]])
        for (const k in list) {
            const g = k.replace(/#\\d+/g, '');
            if (!groups.has(g)) groups.set(g, [[], []]);
            groups.get(g)[side].push(k);
        }
    // Parents pair first. A child is compared both in place and after taking away its nearest paired ancestor's shift,
    // so identical parts that moved with their group pair with themselves, and so do parts whose group only grew.
    const carry = n => {
        for (let a = now[n].p; a; a = now[a]?.p) if (pair.has(a)) return now[a].c.map((v, i) => v - prev[pair.get(a)].c[i]);
        return [0, 0, 0];
    };
    const gap = (n, q, t) => Math.hypot(...now[n].c.map((v, i) => v - t[i] - prev[q].c[i]));
    const depth = g => g.split('/').length;
    for (const [P, N] of [...groups.entries()].sort((a, b) => depth(a[0]) - depth(b[0])).map(e => e[1])) {
        if (P.length * N.length > 250000) { for (const n of N) if (n in prev) pair.set(n, n); continue; }  // ponytail: nearest pairing is quadratic; huge groups pair by key
        const cand = [];
        for (const n of N) { const t = carry(n); for (const q of P) cand.push([Math.min(gap(n, q, t), gap(n, q, [0, 0, 0])), n, q]); }
        cand.sort((a, b) => a[0] - b[0]);
        const taken = new Set();
        for (const [, n, q] of cand) if (!pair.has(n) && !taken.has(q)) { pair.set(n, q); taken.add(q); }
    }
    const d = {added: [], removed: [], moved: [], resized: [], by: {}, was: {}}, back = new Set(pair.values());
    const shift = n => now[n].c.map((v, i) => v - prev[pair.get(n)].c[i]);
    const kids = {}, pkids = {};
    for (const n in now) (kids[now[n].p] ??= []).push(n);
    for (const q in prev) (pkids[prev[q].p] ??= []).push(q);
    for (const n in now) {
        if (!pair.has(n)) { d.added.push(n); continue; }
        const q = pair.get(n), by = Math.hypot(...shift(n));
        if (by > tol) { d.moved.push(n); d.by[n] = by; }
        else if (now[n].s.some((v, i) => Math.abs(v - prev[q].s[i]) > tol)) { d.resized.push(n); d.was[n] = prev[q].s; }
    }
    for (const q in prev) if (!back.has(q)) d.removed.push(q);
    const added = new Set(d.added), removed = new Set(d.removed), moved = new Set(d.moved), resized = new Set(d.resized);
    const same = (a, b) => { const x = shift(a), y = shift(b); return Math.hypot(x[0] - y[0], x[1] - y[1], x[2] - y[2]) <= tol; };
    const sized = n => now[n].s.every((v, i) => Math.abs(v - prev[pair.get(n)].s[i]) <= tol);
    const whole = n => (kids[n] || []).every(k => pair.has(k) && same(k, n) && sized(k)) && (pkids[pair.get(n)] || []).every(q => back.has(q));
    const touched = n => (kids[n] || []).some(k => added.has(k) || moved.has(k) || resized.has(k)) || (pkids[pair.get(n)] || []).some(q => removed.has(q));
    d.added = d.added.filter(n => !added.has(now[n].p));
    d.removed = d.removed.filter(q => !removed.has(prev[q].p));
    d.moved = d.moved.filter(n => {
        const p = now[n].p;
        if (moved.has(p) && whole(p) && same(n, p)) return false;  // carried by its group
        return !(kids[n] || []).length || whole(n);                  // a group's own move only when it moved whole
    });
    d.resized = d.resized.filter(n => !touched(n));
    return d;
}
function brief(d, now) {
    if (!d) return 'nothing to compare (first look at this file)';
    const dims = s => s.map(v => v < 10 ? v.toFixed(2) : v.toFixed(0)).join('×') + ' m';
    const list = (k, f) => d[k].length ? d[k].length + ' ' + k + ' (' + d[k].slice(0, 8).map(f).join(', ') + (d[k].length > 8 ? ', …' : '') + ')' : '';
    return [list('added', n => leaf(n) + ' ' + dims(now[n].s)), list('removed', leaf), list('moved', n => leaf(n) + ' ' + d.by[n].toFixed(2) + ' m'),
        list('resized', n => leaf(n) + ' ' + dims(d.was[n]) + ' → ' + dims(now[n].s))].filter(Boolean).join('; ') || 'no part changed';
}
// The agent's eyes: one labelled sheet. Top row: the new or changed parts alone in CLAY, from four sides.
// Bottom row: the same parts in place, through the shot cameras that see them (or wide views), in the stage's own view.
window.__look = (o = {}) => {
    if (!scene) throw Error($('err').textContent || 'No model loaded yet');
    const W = 360, H = 640, TOP = 46, sheet = document.createElement('canvas'), ctx = sheet.getContext('2d');
    sheet.width = W * 4; sheet.height = TOP + H * 2;
    const saved = {mode, frame, playing, pr: renderer.getPixelRatio()};
    if (clip && o.frame) {
        const last = +$('scrub').max;
        frame = Math.max(0, Math.min(last, o.frame - 1)); playing = false;
        action.paused = false; mixer.setTime(frame >= last ? clip.duration : Math.fround(frame / fps));
    }
    const now = atStart(summary), set = extent(model, cams[0]).set, d = diff(o.prev, now, set.r);
    const missing = [], asked = o.focus || [];
    const named = (list, n) => list.filter(x => x !== model && (x.name === n || x.userData.name === n));
    const all = [];
    model.traverse(x => all.push(x));
    let picked = [];
    for (const n of asked) {
        const hit = named(all, n);
        const vis = hit.filter(x => visibleBox([x]));  // switched off at this frame, or only lights and cameras: nothing to look at
        if (vis.length) picked.push(...vis);
        else missing.push(hit.length ? n + ' (nothing visible)' : n);
    }
    if (!asked.length && d) picked = [...d.added, ...d.moved, ...d.resized].map(k => model.getObjectByName(now[k].n)).filter(Boolean);
    const inside = (a, p) => { for (let x = p.parent; x; x = x.parent) if (x === a) return true; return false; };
    picked = [...new Set(picked)].filter(p => !picked.some(a => a !== p && inside(a, p)));
    const names = picked.map(own);
    const boxOf = list => {
        const b = visibleBox(list);
        return !b ? null : {c: b.getCenter(new THREE.Vector3()), r: Math.max(b.getSize(new THREE.Vector3()).length() / 2, .05)};
    };
    const F = boxOf(picked) || set, alone = F !== set;
    const half = Math.atan(Math.tan(THREE.MathUtils.degToRad(25)) * W / H);
    const orbitCam = (E, [x, y, z], k = 1) => {
        const c = new THREE.PerspectiveCamera(50, W / H, .005, 1), dir = new THREE.Vector3(x, y, z).normalize(), dist = E.r / Math.sin(half) * 1.1 * k;
        c.position.copy(E.c).addScaledVector(dir, dist);
        if (!x && !z) c.up.set(0, 0, -1);
        c.lookAt(E.c); c.near = Math.max(dist - E.r * 1.05, dist / 1000, .005); c.far = dist + set.r * 4; c.updateProjectionMatrix();
        return c;
    };
    const tag = (text, x, y, w) => {
        ctx.font = '600 15px system-ui,sans-serif';
        ctx.fillStyle = '#0b1628cc'; ctx.fillRect(x, y, Math.min(w, ctx.measureText(text).width + 16), 26);
        ctx.fillStyle = '#fff'; ctx.fillText(text, x + 8, y + 18);
    };
    renderer.setPixelRatio(1); renderer.setSize(W, H);
    const shoot = (cam, text, i, withGrid) => {
        const x = (i % 4) * W, y = TOP + Math.floor(i / 4) * H;
        renderer.shadowMap.needsUpdate = true;
        renderer.clear(); renderer.render(scene, cam);
        if (withGrid) renderer.render(helpers, cam);
        ctx.drawImage(renderer.domElement, x, y, W, H);
        tag(text, x + 6, y + 6, W - 12);
    };
    const hidden = [];
    if (alone) {
        const keep = new Set(picked), kept = m => { for (let a = m; a; a = a.parent) if (keep.has(a)) return true; return false; };
        model.traverse(m => { if (m.isMesh && m.visible && !kept(m)) { m.visible = false; hidden.push(m); } });
    }
    mode = 'clay'; apply();
    const who = alone ? (names.length > 3 ? names.slice(0, 3).join(', ') + ' +' + (names.length - 3) : names.join(', ')) : 'whole set';
    // One changed part: four sides. Two: front and 3/4 of each. Three or four: 3/4 of each. Then sides of them all.
    const SIDES = {FRONT: [0, .15, 1], RIGHT: [1, .15, 0], BACK: [0, .15, -1], '3/4': [1, .6, 1]}, tiles = [];
    if (alone && picked.length <= 4) {
        const per = picked.length === 1 ? ['FRONT', 'RIGHT', 'BACK', '3/4'] : picked.length === 2 ? ['FRONT', '3/4'] : ['3/4'];
        for (const p of picked) { const E = boxOf([p]); if (E) for (const n of per) tiles.push([E, n, own(p)]); }
    }
    for (const n of ['FRONT', 'BACK', 'RIGHT', '3/4']) if (tiles.length < 4) tiles.push([F, n, who]);
    tiles.forEach(([E, n, w], i) => shoot(orbitCam(E, SIDES[n]), n + ' · clay · ' + w, i, !alone));
    for (const m of hidden) m.visible = true;
    mode = stage === 1 ? 'clay' : stage === 2 ? 'material' : 'light'; apply();
    let wanted = [];
    if (o.cams?.length) for (const n of o.cams) { const hit = named(cams, n); if (hit.length) wanted.push(...hit); else missing.push('camera ' + n); }
    else {  // the shot cameras that see the most of the focused parts (or of the set) at this frame
        model.updateMatrixWorld(true);
        const parts = [], tv = new THREE.Vector3();
        for (const root of alone ? picked : [model]) root.traverse(m => {
            const tb = new THREE.Box3();
            if (m.isMesh && Math.abs(m.matrixWorld.determinant()) > 1e-12 && !worldBox(m, tb).isEmpty() && finite(tb) && tb.getSize(tv).length() > 1e-3) parts.push(tb);
        });
        const score = c => {  // parts whose box the camera's view reaches, so a wall filling a close shot counts
            const fr = new THREE.Frustum().setFromProjectionMatrix(new THREE.Matrix4().multiplyMatrices(c.projectionMatrix, c.matrixWorldInverse));
            const e = c.getWorldPosition(new THREE.Vector3());
            return parts.reduce((s, b) => s + (fr.intersectsBox(b) && b.distanceToPoint(e) <= c.far ? 1 : 0), 0);
        };
        wanted = cams.map((c, i) => [score(c), i]).filter(([s]) => s > 0).sort((a, b) => b[0] - a[0] || a[1] - b[1])
            .slice(0, 4).sort((a, b) => a[1] - b[1]).map(([, i]) => cams[i]);
    }
    const views = [...new Set(wanted)].slice(0, 4).map(c => [c, own(c) || 'camera']);
    const around = alone ? {c: F.c, r: Math.min(set.r, Math.max(F.r * 3, set.r * .25))} : set;  // the changed parts with their surroundings
    for (const [n, dir] of [['WIDE 3/4', [1, .8, 1]], ['TOP', [0, 1, 0]], ['WIDE FRONT', [0, .5, 1]], ['WIDE RIGHT', [1, .5, 0]]])
        if (views.length < 4) views.push([orbitCam(around, dir), n]);
    views.forEach(([cam, n], i) => {
        const aspect = cam.aspect; cam.aspect = W / H; cam.updateProjectionMatrix();
        shoot(cam, n + ' · ' + mode + (clip ? ' · frame ' + (Math.round(frame) + 1) : ''), 4 + i, mode !== 'light');
        cam.aspect = aspect; cam.updateProjectionMatrix();
    });
    const issues = checks(), changes = brief(d, now);
    ctx.fillStyle = issues.length ? '#7f1d1d' : '#0b1628'; ctx.fillRect(0, 0, sheet.width, TOP);
    ctx.fillStyle = '#fff'; ctx.font = '700 18px system-ui,sans-serif';
    ctx.fillText((model.name || live.file) + ' · v' + live.version + ' · ' + live.stage + ' · ' + (issues.length ? issues.length + ' ISSUES' : 'no issues found') +
        ' · ' + (alone ? (asked.length ? 'focus: ' : 'changed: ') + who : 'whole set'), 14, 29, sheet.width - 28);
    const png = sheet.toDataURL('image/png'), seen = clip ? Math.round(frame) + 1 : null;
    mode = saved.mode; frame = saved.frame; playing = saved.playing; apply();
    renderer.setPixelRatio(saved.pr); size();
    return {png, report: {file: live.file, root: live.root, at: live.at, version: live.version, stage: live.stage, triangles: live.triangles,
        frame: seen, focus: alone ? names : 'whole set', notFound: missing, issues, changes, diff: d, parts: now}};
};

async function load(meta) {
    try {
        want = meta.version; caught = new Set();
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
        const issues = checks(), parts = atStart(summary), base = lastFile === meta.file ? lastParts : null;
        Object.assign(live, {file: meta.file, root: meta.root, at: meta.at, version: meta.version, loadedAt: new Date().toLocaleTimeString(), triangles: Math.round(tris),
            cameras: cams.map(c => c.name), frames: last + 1, stage: ['', 'shapes', 'materials', 'light', 'motion'][stage],
            issues, changes: brief(diff(base, parts, set.r), parts)});
        lastParts = parts; lastFile = meta.file;
        $('stat').textContent = 'LIVE · v' + meta.version + ' · ' + live.loadedAt + ' · ' + (tris >= 1e6 ? (tris / 1e6).toFixed(1) + ' M' : Math.round(tris).toLocaleString()) + ' triangles' +
            (issues.length ? ' · ⚠ ' + issues.length : '');
        $('status').title = issues.join('\\n');
        $('status').style.borderColor = issues.length ? '#ef4444' : '';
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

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
<style>html,body{margin:0;height:100%;background:#111;color:#ddd;font:13px system-ui;overflow:hidden}
#bar{position:fixed;left:0;right:0;bottom:0;display:flex;gap:8px;align-items:center;padding:6px 10px;background:#000c}
#bar input[type=range]{flex:1}#info{position:fixed;top:6px;left:10px;text-shadow:0 1px 2px #000}
#err{position:fixed;top:30px;left:10px;color:#f66;white-space:pre-wrap}canvas{display:block;margin:auto}</style>
<div id="info">Waiting for an exported GLB…</div><div id="err"></div>
<div id="bar"><select id="cam"><option value="">Free orbit</option></select>
<button id="play">▶</button><input id="scrub" type="range" min="0" value="0"><span id="frame"></span></div>
<script type="importmap">{"imports":{"three":"/three/build/three.module.js","three/addons/":"/three/examples/jsm/"}}</script>
<script type="module">
import * as THREE from 'three';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';
const $ = id => document.getElementById(id);
const renderer = new THREE.WebGLRenderer({antialias: true});
renderer.shadowMap.enabled = true; renderer.toneMapping = THREE.ACESFilmicToneMapping;
document.body.prepend(renderer.domElement);
const env = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment()).texture;
const free = new THREE.PerspectiveCamera(40, 1, 0.01, 5000); free.position.set(4, 3, 6);
const orbit = new OrbitControls(free, renderer.domElement);
let scene = null, mixer = null, clip = null, action = null, cams = [], playing = false, frame = 0, fps = 24, placed = false, want = 0;
function dispose(root) {
    root.traverse(o => {
        o.geometry?.dispose();
        for (const m of [].concat(o.material || [])) {
            for (const v of Object.values(m)) if (v?.isTexture) v.dispose();
            m.dispose();
        }
    });
}
const live = window.__live = {};
function size() {
    const view = $('cam').value ? cams[+$('cam').value] : null;
    let w = innerWidth, h = innerHeight - 40;
    if (view) w = Math.min(w, Math.round(h * 9 / 16)), h = Math.round(w * 16 / 9);
    renderer.setSize(w, h); const cam = view || free; cam.aspect = w / h; cam.updateProjectionMatrix();
}
addEventListener('resize', size); $('cam').onchange = size;
$('play').onclick = () => { playing = !playing; $('play').textContent = playing ? '⏸' : '▶'; };
$('scrub').oninput = () => { frame = +$('scrub').value; playing = false; $('play').textContent = '▶'; };
async function load(meta) {
    try {
        want = meta.version;
        const gltf = await new GLTFLoader().loadAsync('/model.glb?v=' + meta.version);
        if (meta.version !== want) return dispose(gltf.scene);  // a newer export arrived while parsing
        if (scene) { mixer?.stopAllAction(); dispose(scene); }
        scene = new THREE.Scene(); scene.add(gltf.scene); scene.environment = env; scene.background = new THREE.Color(0x30343a);
        if (!scene.getObjectByProperty('isLight', true)) scene.add(new THREE.HemisphereLight(0xffffff, 0x444444, 1.5));
        fps = meta.fps; clip = gltf.animations[0] || null; mixer = clip && new THREE.AnimationMixer(scene);
        if (clip) { action = mixer.clipAction(clip); action.setLoop(THREE.LoopOnce, 1); action.clampWhenFinished = true; action.play(); }
        const last = clip ? Math.round(clip.duration * fps) : 0;
        $('scrub').max = last; frame = Math.min(frame, last);
        const keep = $('cam').value; cams = gltf.cameras;
        $('cam').innerHTML = '<option value="">Free orbit</option>' + cams.map((c, i) => '<option value="' + i + '">' + (c.name || 'Camera ' + i) + '</option>').join('');
        $('cam').value = keep && cams[+keep] ? keep : '';
        if (!placed) {  // frame the model once; later reloads keep the user's view
            const box = new THREE.Box3(); scene.traverse(o => { if (o.isMesh) box.expandByObject(o); }); const c = box.getCenter(new THREE.Vector3());
            const r = box.getSize(new THREE.Vector3()).length() / 2 || 1;
            orbit.target.copy(c); free.position.copy(c).add(new THREE.Vector3(r, r * 0.6, r * 1.4)); placed = true;
        }
        let tris = 0; scene.traverse(o => { if (o.isMesh) tris += (o.geometry.index ? o.geometry.index.count : o.geometry.attributes.position.count) / 3; });
        Object.assign(live, {file: meta.file, version: meta.version, loadedAt: new Date().toLocaleTimeString(), triangles: Math.round(tris), cameras: cams.map(c => c.name), frames: last + 1});
        $('err').textContent = ''; size();
    } catch (e) { $('err').textContent = 'Could not load ' + meta.file + ':\\n' + e.message; }
}
new EventSource('/events').onmessage = e => load(JSON.parse(e.data));
let then = performance.now();
renderer.setAnimationLoop(now => {
    const dt = (now - then) / 1000; then = now;
    if (!scene) return;
    if (clip) {
        if (playing) frame = (frame + dt * fps) % (+$('scrub').max + 1);
        // Frame 1 is time 0; the last frame is the clip end. Float32 times match glTF keys exactly.
        const last = +$('scrub').max, f = playing ? frame : Math.round(frame);
        action.paused = false;
        mixer.setTime(playing ? Math.min(f, last) / fps : f >= last ? clip.duration : Math.fround(f / fps)); $('scrub').value = Math.floor(frame);
    }
    const view = $('cam').value ? cams[+$('cam').value] : free;
    orbit.enabled = view === free; orbit.update();
    renderer.render(scene, view);
    live.frame = Math.floor(frame) + 1; live.camera = view === free ? 'Free orbit' : view.name;
    $('frame').textContent = clip ? 'frame ' + live.frame + ' / ' + (+$('scrub').max + 1) : 'still';
    $('info').textContent = live.file + ' · v' + live.version + ' · updated ' + live.loadedAt + ' · ' + live.triangles.toLocaleString() + ' triangles · ' + live.camera;
});
</script>`;

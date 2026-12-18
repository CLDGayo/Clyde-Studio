// Run with node tests/test_three_look.mjs /path/to/folder-with-node_modules (three and playwright installed).
import assert from 'node:assert/strict';
import {execFileSync, spawn} from 'node:child_process';
import {mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join, resolve} from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';

const modules = resolve(process.argv[2] ?? '.', 'node_modules');
const T = await import(pathToFileURL(join(modules, 'three/build/three.module.js')).href);
const {GLTFExporter} = await import(pathToFileURL(join(modules, 'three/examples/jsm/exporters/GLTFExporter.js')).href);
globalThis.FileReader ??= class { readAsArrayBuffer(b) { b.arrayBuffer().then(r => { this.result = r; this.onloadend?.(); }); } };
const root = mkdtempSync(join(tmpdir(), 'kreelux-look-'));
symlinkSync(modules, join(root, 'node_modules'));
mkdirSync(join(root, 'live'));
const scripts = fileURLToPath(new URL('../scripts/', import.meta.url));
const port = 5500 + (process.pid % 100), url = `http://127.0.0.1:${port}`, out = join(root, 'qa/look');
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function exportScene(later) {
    const s = new T.Scene(), m = new T.MeshStandardMaterial();
    s.name = 'LookTest';
    const box = (name, w, h, d, x, y, z) => { const o = new T.Mesh(new T.BoxGeometry(w, h, d), m); o.name = name; o.position.set(x, y, z); return o; };
    const group = (name, ...kids) => { const g = new T.Group(); g.name = name; g.add(...kids); return g; };
    s.add(box('Floor', 20, .2, 20, 0, -.1, 0), box('Crate', 1, 1, 1, later ? 4 : 3, .5, 0));
    // Only Lamp_B moves: the street must not be blamed for it.
    s.add(group('Street', box('Lamp_A', .2, 3, .2, -8, 1.5, 6), box('Bench', 2, .5, .6, -3, .25, 6), box('Lamp_B', .2, 3, .2, later ? 6 : 2, 1.5, 6)));
    // Identical names: a new window in front must not read as the others moving.
    const windows = [0, 2, 4].map(x => box('Window', 1, 1, .1, x, 2, -6));
    if (later) windows.unshift(box('Window', 1, 1, .1, -2, 2, -6));
    s.add(group('Facade', ...windows));
    const mover = box('Mover', .5, .5, .5, -6, .25, -2);
    // A row of identical posts that moves as one reads as the row moving, not as posts swapping places.
    const row = group('Row', ...[10, 11, 12].map(x => box('Post', .1, 1, .1, x, .5, 8)));
    if (later) row.position.x = 2;
    s.add(row);
    s.add(mover);
    const clips = [];
    if (later) {
        s.add(group('Clyde', box('Clyde_Body', .6, 1.8, .4, 0, .9, 0)), box('Barrel', 1, 1, 1, -5, .5, -5), box('Barrel_Copy', 1, 1, 1, -5, .5, -5));
        s.getObjectByName('Clyde').position.set(-2, 0, 1);
        const fence = new T.InstancedMesh(new T.BoxGeometry(.1, 1, 2), m, 5);  // slot 2 switched off by zero scale; slots 3 and 4 never set
        fence.name = 'Fence';
        fence.setMatrixAt(0, new T.Matrix4().makeTranslation(8, .5, -8)); fence.setMatrixAt(1, new T.Matrix4().makeTranslation(8, .5, -5)); fence.setMatrixAt(2, new T.Matrix4().makeScale(0, 0, 0));
        s.add(fence);
        const door = box('Door', 1, 2, .1, 0, 1, -6.2); door.scale.set(0, 0, 0); s.add(door);  // switched off
        clips.push(new T.AnimationClip('Take', 2, [new T.VectorKeyframeTrack('Mover.position', [0, 2], [-6, .25, -2, 2, .25, -2])]));
    }
    const cam = new T.PerspectiveCamera(35, 9 / 16, .1, 200); cam.name = 'CAM_Wide'; cam.position.set(0, 6, 18); cam.lookAt(0, 1, 0); s.add(cam);
    const buf = await new GLTFExporter().parseAsync(s, {binary: true, trs: true, onlyVisible: false, animations: clips});
    writeFileSync(join(root, 'live/design.glb'), new Uint8Array(buf));
}
const look = (...extra) => execFileSync(process.execPath, [join(scripts, 'three_look.mjs'), url, out, ...extra], {encoding: 'utf8', timeout: 240000, stdio: 'pipe'});

const server = spawn(process.execPath, [join(scripts, 'three_live.mjs'), root, '--port', String(port)], {stdio: ['ignore', 'ignore', 'inherit']});
try {
    await sleep(800);
    assert.throws(() => look(), /no complete GLB yet/, 'an empty preview fails at once');
    await exportScene(false);
    await sleep(1500);
    let text = look('--frame', '1');
    assert.match(text, /LOOK v1 · \/.+\/live\/design\.glb · /, 'the full served path, to tell episodes apart');
    assert.match(text, /nothing to compare \(first look at this file\)/);
    assert.match(text, /Issues: none/);
    const png = readFileSync(join(out, 'look.png'));
    assert.equal(png.readUInt32BE(16), 1440); assert.equal(png.readUInt32BE(20), 46 + 1280);

    await exportScene(true);
    await sleep(1500);
    text = look('--frame', '40');  // Mover is posed elsewhere at frame 40, yet unchanged at frame 1
    assert.match(text, /LOOK v2 .* · frame 40/);
    assert.match(text, /Clyde 0\.60×1\.80×0\.40 m/, 'a new part, with its size');
    assert.doesNotMatch(text, /Clyde_Body/, 'parts inside a new group are not listed');
    assert.match(text, /5 added \(Window 1\.00×1\.00×0\.10 m, Clyde .*, Barrel .*, Barrel_Copy .*, Fence /, 'one new window, not four renumbered ones');
    assert.match(text, /3 moved \(Crate 1\.00 m, Lamp_B 4\.00 m, Row 2\.00 m\)/, 'only what moved: not the street, the windows, the posts or the posed Mover');
    assert.match(text, /doubled mesh, same shape in the same place: Barrel_Copy and Barrel/);
    assert.match(text, /doubled instances, same place: Fence \(1 of 5\)/);
    assert.match(text, /NaN transform in 1 of 5 instances: Fence/);
    assert.match(text, /Fence 8\.10×1\.50×10 m/, 'the fence keeps its box from its finite instances');
    assert.match(text, /Focus: Window, Clyde, Barrel, Barrel_Copy, Fence, Crate, Lamp_B, Row/);
    const again = look('--frame', '40');
    assert.match(again, /Same export as the last look/);
    assert.equal(again.replace(/Same export[^\n]*\n/, ''), text, 'a second look at the same export compares with the export before it');
    assert.match(look('--focus', 'Clyde,Nope,CAM_Wide,Door', '--cams', 'CAM_Nope'), /Not found \(use the names from the code\): Nope, CAM_Wide \(nothing visible\), Door \(nothing visible\), camera CAM_Nope\nChanges/);
    const other = spawn(process.execPath, ['-e', "require('http').createServer((q, r) => r.end('<html>')).listen(5398, '127.0.0.1')"]);
    await sleep(500);
    try {
        assert.throws(() => execFileSync(process.execPath, [join(scripts, 'three_look.mjs'), 'http://127.0.0.1:5398', out], {stdio: 'pipe'}), /is not a three_live\.mjs preview/);
    } finally { other.kill(); }
    assert.throws(() => execFileSync(process.execPath, [join(scripts, 'three_look.mjs'), 'http://127.0.0.1:5399', out], {stdio: 'pipe'}), /No live preview answers/);
    console.log('PASS three_look');
} finally {
    server.kill();
    rmSync(root, {recursive: true, force: true});
}

// Run with node tests/test_three_live.mjs /path/to/folder-with-node_modules (three installed).
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdirSync, mkdtempSync, rmSync, symlinkSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const modules = resolve(process.argv[2] ?? '.', 'node_modules');
const root = mkdtempSync(join(tmpdir(), 'kreelux-live-'));
symlinkSync(modules, join(root, 'node_modules'));
mkdirSync(join(root, 'live'));
symlinkSync(join(root, 'missing.glb'), join(root, 'live/dangling.glb'));  // must not crash the server
const script = fileURLToPath(new URL('../scripts/three_live.mjs', import.meta.url));
const port = 5400 + (process.pid % 100);

function glb(name) {  // a valid JSON-only binary glTF holding one named node
    let json = Buffer.from(JSON.stringify({asset: {version: '2.0'}, scene: 0, scenes: [{nodes: [0]}], nodes: [{name}]}));
    json = Buffer.concat([json, Buffer.alloc((4 - json.length % 4) % 4, 0x20)]);
    const head = Buffer.alloc(20);
    head.writeUInt32LE(0x46546c67, 0); head.writeUInt32LE(2, 4); head.writeUInt32LE(20 + json.length, 8);
    head.writeUInt32LE(json.length, 12); head.writeUInt32LE(0x4e4f534a, 16);
    return Buffer.concat([head, json]);
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
const url = path => `http://127.0.0.1:${port}${path}`;

const server = spawn(process.execPath, [script, root, '--port', String(port)], {stdio: ['ignore', 'pipe', 'inherit']});
try {
    writeFileSync(join(root, 'live/design.glb'), glb('First'));
    await sleep(1500);
    const events = [];
    const stream = await fetch(url('/events'));
    const reader = stream.body.getReader();
    (async () => { for (;;) { const {value, done} = await reader.read(); if (done) break;
        for (const m of new TextDecoder().decode(value).matchAll(/data: (.*)\n/g)) events.push(JSON.parse(m[1])); } })();
    await sleep(300);
    assert.equal(events.at(-1).version, 1);
    assert.equal(events.at(-1).file, join('live', 'design.glb'));
    assert.match(await (await fetch(url('/'))).text(), /Kreelux live/);
    assert.ok((await (await fetch(url('/model.glb'))).text()).includes('First'));

    const full = glb('Second');  // a half-written export must not reach the page
    writeFileSync(join(root, 'live/design.glb'), full.subarray(0, full.length - 8));
    await sleep(1200);
    assert.equal(events.at(-1).version, 1, 'partial GLB was published');
    writeFileSync(join(root, 'live/design.glb'), full);
    await sleep(1200);
    assert.equal(events.at(-1).version, 2, 'complete GLB was not published');
    assert.ok((await (await fetch(url('/model.glb'))).text()).includes('Second'));

    assert.equal((await fetch(url('/three/build/three.module.js'))).status, 200);
    assert.equal((await fetch(url('/three/..%2F..%2F..%2Fpackage.json'))).status, 404);
    assert.equal((await fetch(url('/live/design.glb'))).status, 404);
    for (const bad of ['/three/%', '/three/build', '/three/build/']) assert.equal((await fetch(url(bad))).status, 404, bad);
    const {request} = await import('node:http');  // a foreign Host header is refused
    const status = await new Promise(ok => request({port, host: '127.0.0.1', path: '/model.glb', headers: {host: 'evil.test'}},
        r => ok(r.statusCode)).end());
    assert.equal(status, 403);
    assert.equal((await fetch(url('/model.glb'))).status, 200, 'server died');
    reader.cancel();
    console.log('PASS three_live');
} finally {
    server.kill();
    rmSync(root, {recursive: true, force: true});
}

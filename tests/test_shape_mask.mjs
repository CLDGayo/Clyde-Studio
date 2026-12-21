// Run node tests/test_shape_mask.mjs /path/to/project-with-playwright-and-three
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {resolve, dirname} from 'node:path';
const modules = createRequire(resolve(process.argv[2] || '.', 'package.json'));
const {chromium} = modules('playwright');
const build = dirname(modules.resolve('three'));
const files = new Map([
  ['/three.module.js', resolve(build, 'three.module.js')],
  ['/three.core.js', resolve(build, 'three.core.js')],
  ['/shape_mask.mjs', fileURLToPath(new URL('../scripts/shape_mask.mjs', import.meta.url))]
]);
const browser = await chromium.launch({args: ['--enable-gpu', '--ignore-gpu-blocklist']});
try {
  const page = await browser.newPage(), errors = [];
  page.on('console', msg => { if (msg.type() === 'error') errors.push(msg.text()); });
  await page.route('**/*', route => {
    const url = new URL(route.request().url());
    if (url.origin !== 'http://localhost') return route.abort();
    if (url.pathname === '/') return route.fulfill({contentType:'text/html', body:'<!doctype html><title>Mask test</title>'});
    const path = files.get(url.pathname);
    return path ? route.fulfill({path, contentType:'text/javascript'}) : route.abort();
  });
  await page.goto('http://localhost/');
  const stats = await page.evaluate(async () => {
    const T = await import('/three.module.js');
    const {captureMask} = await import('/shape_mask.mjs');
    const scene = new T.Scene(), camera = new T.OrthographicCamera(-2, 2, 2, -2, .1, 10);
    camera.position.z = 4;
    const render = new T.WebGLRenderer(), old = new T.WebGLRenderTarget(16, 16);
    render.setRenderTarget(old);
    render.autoClearColor = false;
    render.setClearColor(0x123456, .25);
    const rig = new T.Group(), mat = new T.MeshStandardMaterial({color:0});
    const actor = new T.Mesh(new T.BoxGeometry(2, 2, .2), Array(6).fill(mat));
    rig.add(actor);
    rig.position.y = .5;
    const block = new T.Mesh(new T.PlaneGeometry(1, 2), mat);
    block.position.set(.5, .5, 1);
    const mist = new T.Mesh(new T.PlaneGeometry(4, 4), new T.MeshBasicMaterial({transparent:true, opacity:.15}));
    mist.position.z = 2;
    const crowd = new T.InstancedMesh(new T.PlaneGeometry(.5,.5), mat, 1);
    crowd.setMatrixAt(0, new T.Matrix4().makeTranslation(-1.5, -1.5, 0));
    crowd.setColorAt(0, new T.Color(0));
    scene.add(rig, block, mist, crowd);
    const mask = roots => captureMask(T,render,scene,camera,roots,80,80);
    const size = a => a.reduce((s,n) => s+n,0);
    const a = mask([rig, crowd]);
    const field = new T.Mesh(new T.PlaneGeometry(.5,.5), new T.ShaderMaterial({
      vertexShader:'void main(){gl_Position=projectionMatrix*modelViewMatrix*vec4(position+vec3(1.5,1.5,0.),1.);}',
      fragmentShader:'void main(){gl_FragColor=vec4(0.);}'
    }));
    scene.add(field);
    let unsupported = false, recovered = false;
    try { mask(field); } catch (e) { unsupported = /Unsupported/.test(e.message); }
    field.userData.kreeluxField = true;
    const b = mask(field);
    const original = render.readRenderTargetPixels;
    render.readRenderTargetPixels = () => { throw Error('forced read error'); };
    try { mask(rig); } catch (e) { recovered = e.message === 'forced read error'; }
    finally { render.readRenderTargetPixels = original; }
    const restored = render.getRenderTarget() === old && !render.autoClearColor &&
      render.getClearAlpha() === .25 && render.getClearColor(new T.Color()).getHex() === 0x123456 &&
      actor.material.every(m => m === mat) && actor.parent === rig && block.material === mat;
    return [size(a), a[15*80+25], a[15*80+45], a[65*80+25], size(b), b[10*80+70], unsupported, recovered, restored];
  });
  assert.deepEqual(errors, []);
  assert.deepEqual(stats, [900, 1, 0, 0, 100, 1, true, true, true]);
  console.log('PASS cropped visibility, multi-material and instanced meshes, shader displacement, error cleanup');
} finally { await browser.close(); }

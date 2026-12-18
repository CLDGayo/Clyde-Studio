// The agent's eyes on the live preview. Opens the running three_live.mjs page headlessly, saves one labelled
// contact sheet (look.png) and the automatic glitch checks (look.json), and prints what changed since the last look.
// Usage: node three_look.mjs URL OUT_DIR [--frame N] [--focus NAME,...] [--cams NAME,...]
import {existsSync, mkdirSync, readFileSync, writeFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import {join, resolve} from 'node:path';
import {parseArgs} from 'node:util';

const {positionals, values} = parseArgs({allowPositionals: true,
    options: {frame: {type: 'string'}, focus: {type: 'string'}, cams: {type: 'string'}}});
if (positionals.length !== 2) throw Error('Usage: three_look.mjs URL OUT_DIR [--frame N] [--focus NAME,...] [--cams NAME,...]');
const url = positionals[0], out = resolve(positionals[1]);
if (!/^http:\/\/(127\.0\.0\.1|localhost):\d+\/?$/.test(url)) throw Error('Expected the live preview address, such as http://127.0.0.1:5174');
const frame = values.frame === undefined ? 0 : Number(values.frame);
if (!Number.isInteger(frame) || frame < 0) throw Error('--frame takes a whole frame number, counted from 1');
const list = s => (s || '').split(',').map(x => x.trim()).filter(Boolean);
mkdirSync(out, {recursive: true});
const jsonPath = join(out, 'look.json'), pngPath = join(out, 'look.png');
let prev = null;
try { prev = existsSync(jsonPath) ? JSON.parse(readFileSync(jsonPath, 'utf8')) : null; } catch { /* unreadable: compare with nothing */ }

// Fail fast, with a reason, when no preview answers or it has nothing to show yet.
const probe = await fetch(new URL('/model.glb', url), {method: 'HEAD'}).catch(() => null);
if (!probe) throw Error(`No live preview answers at ${url}. Start three_live.mjs with the same --port first.`);
if (probe.status === 404) throw Error('The live preview has no complete GLB yet. Export to the watched folder first.');
if (!probe.ok || probe.headers.get('content-type') !== 'model/gltf-binary')
    throw Error(`${url} is not a three_live.mjs preview (got ${probe.status} ${probe.headers.get('content-type')}). Check the port.`);
const {chromium} = createRequire(join(out, 'x.js'))('playwright');  // the episode's own install, as for three_review.mjs
const browser = await chromium.launch({args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader']});
try {
    const page = await browser.newPage({viewport: {width: 1440, height: 900}});
    await page.goto(url);
    await page.waitForFunction(() => window.__live?.version || document.getElementById('err')?.textContent, null, {timeout: 300000});
    const id = await page.evaluate(() => [window.__live.root + '/' + window.__live.file, window.__live.at]);
    // Compare with the previous export of the same file. Looking again at the same export (another frame or camera)
    // keeps comparing with the export before it.
    const same = prev && prev.path === id[0] && prev.at === id[1];
    const base = same ? prev.base : prev && prev.path === id[0] ? prev.parts : null;
    const {png, report} = await page.evaluate(o => window.__look(o), {frame, focus: list(values.focus), cams: list(values.cams), prev: base});
    writeFileSync(pngPath, Buffer.from(png.split(',')[1], 'base64'));
    writeFileSync(jsonPath, JSON.stringify({...report, path: id[0], base}, null, 1));
    console.log(`LOOK v${report.version} · ${id[0]} · ${report.stage} · ${report.triangles.toLocaleString()} triangles` + (report.frame ? ` · frame ${report.frame}` : ''));
    console.log('Focus: ' + (Array.isArray(report.focus) ? report.focus.join(', ') : report.focus));
    if (same) console.log('Same export as the last look: no new export has reached the preview since then.');
    if (report.notFound.length) console.log('Not found (use the names from the code): ' + report.notFound.join(', '));
    console.log('Changes: ' + report.changes);
    const n = report.issues.length, shown = report.issues.slice(0, 20);
    console.log(n ? `ISSUES (${n}${n > 20 ? ', first 20 shown; all in look.json' : ''}):\n- ` + shown.join('\n- ') : 'Issues: none found by the checks');
    console.log('Sheet: ' + pngPath);
} finally {
    await browser.close();
}

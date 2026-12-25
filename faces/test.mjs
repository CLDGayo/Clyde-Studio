// node test.mjs — no browser, no libraries.
import assert from 'node:assert/strict'
import { draw } from './shapes.mjs'
import { emotions, speech, pose, voice } from './emotions.mjs'
import { perform, loudness } from './perform.mjs'
import { compress } from './mesh.mjs'

// Every feeling, still and talking, keeps one layout and stays on the front of the head.
const layout = p => Object.values(draw(p)).flat().map(s => s.xy.length).join()
for (const name of Object.keys(emotions)) for (const m of [0, ...Object.keys(speech)]) {
  const p = pose(name); if (m) p.mouth = { ...p.mouth, ...speech[m] }
  assert.equal(layout(p), layout(pose('neutral')))
  for (const s of Object.values(draw(p)).flat()) for (const v of s.xy) assert(Number.isFinite(v) && Math.abs(v) < .94, `${name} ${m} leaves the face: ${v}`)
}
for (const name of Object.keys(voice)) assert(emotions[name], name)
// Closed mouths hide the teeth, cavity and tongue under the skin.
const shut = draw(pose('neutral')); for (const k of ['cavity', 'teeth', 'tongue']) assert(shut[k].every(s => s.rise === 0))
assert.throws(() => pose('hapy'), /Unknown feeling/)

const cues = [[0, 3], [10, 6], [22, 4], [26, 3], [28, 5], [40, 3]].map(([frame, mouth]) => ({ frame, mouth }))
const play = o => perform({ frames: 96, cues, lines: [[10, 40]], seed: 'test', feelings: [{ frame: 0, feel: 'happy' }, { frame: 60, feel: 'sad' }], ...o }), a = play()
assert.equal(a.poses.length, 96); assert.equal(a.head.length, 96); assert.deepEqual(a, play()); assert.notDeepEqual(a.poses, play({ seed: 'other' }).poses)
const size = f => a.poses[f].mouth.h * a.poses[f].mouth.w
// Jump to a new shape in one frame, a frame early, then ease inside it.
assert.equal(size(8), 0); assert(size(9) > .01)
for (let f = 10; f < 20; f++) assert(size(f) < size(f - 1) && size(f) > size(f - 1) * .8, 'O should ease down at ' + f)
assert(size(21) > size(20) * 2, 'AH should pop'); assert.equal(a.poses[26].mouth.h, 0)
assert(a.poses[95].mouth.smile < 0 && a.poses[50].mouth.smile > .4); assert(a.blinks.includes(60)); assert(a.head.every(h => Math.abs(h.x) + Math.abs(h.y) + Math.abs(h.z) < .25))
// Lips meet on M, B and P in every feeling, even one with an open smile.
for (const feel of Object.keys(emotions)) { const p = perform({ frames: 40, cues: [[0, 4], [20, 3], [23, 4]].map(([frame, mouth]) => ({ frame, mouth })), lines: [[0, 39]], feelings: [{ frame: 0, feel }], lead: 0 }); for (const f of [20, 21, 22]) assert.equal(p.poses[f].mouth.h, 0, feel) }
// Blinks never land on top of each other, and the first change blinks too.
for (let i = 0; i < 200; i++) { const b = perform({ frames: 400, seed: 's' + i, feelings: [40, 90, 130, 190, 260].map((frame, k) => ({ frame, feel: k % 2 ? 'sad' : 'happy' })) }).blinks; assert(b.includes(40)); b.forEach((f, k) => assert(!k || f - b[k - 1] > 6, `blinks ${b}`)) }
// A silent face jumps from shut to open. A held "oo" moves again when the voice swells. The last shape stays while the voice fades.
const gasp = perform({ frames: 20, feelings: [{ frame: 0, feel: 'worried' }, { frame: 10, feel: 'surprised' }] }).poses.map(p => p.mouth.h); assert(gasp[9] === 0 && gasp[10] > .09)
const oo = perform({ frames: 24, lead: 0, cues: [{ frame: 0, mouth: 7 }, { frame: 16, mouth: 3 }], lines: [[0, 23]], loud: Float32Array.from({ length: 24 }, (_, f) => f < 16 ? .6 + .3 * Math.cos(f) : Math.max(0, .36 - (f - 16) * .03)) })
assert(new Set(oo.poses.slice(0, 16).map(p => p.mouth.w > .12)).size === 2); assert(oo.poses[17].mouth.h > 0 && oo.poses[22].mouth.h === 0)
const sure = Float32Array.from({ length: 60 }, () => .8), talk = o => perform({ frames: 60, lead: 0, loud: sure, ...o }).mouths
// A held shape that starts again stays changed until the next swell, not for one frame.
const again = perform({ frames: 24, lead: 0, cues: [{ frame: 0, mouth: 7 }], lines: [[0, 23]], loud: Float32Array.from({ length: 24 }, (_, f) => f % 8 < 5 ? .3 : .9) }).poses.map(p => p.mouth.h)
const top = again.indexOf(Math.max(...again)); assert(again[top + 1] > again[top] * .75 && again[top + 2] > again[top] * .6)
// The hold covers a line that ends on one closed frame, never runs into another speaker's word, and leaves M alone.
const cuesAB = [{ frame: 0, mouth: 5 }, { frame: 20, mouth: 3 }, { frame: 30, mouth: 4 }]
assert.deepEqual(talk({ cues: cuesAB, lines: [[0, 20]] }).slice(19, 26), [5, 5, 5, 5, 5, 0, 0])
assert.equal(talk({ cues: [{ frame: 0, mouth: 5 }, { frame: 21, mouth: 4 }], lines: [[0, 20]] })[21], 0)
assert.deepEqual(talk({ cues: [{ frame: 0, mouth: 5 }, { frame: 20, mouth: 3 }, { frame: 22, mouth: 4 }], lines: [[0, 59]] }).slice(19, 23), [5, 3, 3, 4])
// A loud "ts" after the timing has ended opens a little. A change of feeling in a pause jumps as well.
const ts = sure.slice().fill(.04); ts.fill(.7, 23, 25); assert.deepEqual(talk({ cues: cuesAB, lines: [[0, 28]], loud: ts }).slice(20, 27), [3, 3, 3, 10, 10, 3, 3])
const pause = perform({ frames: 40, cues: [{ frame: 0, mouth: 3 }], lines: [[0, 39]], feelings: [{ frame: 0, feel: 'worried' }, { frame: 20, feel: 'surprised' }] }).poses.map(p => p.mouth.h); assert(pause[19] === 0 && pause[20] > .09)
// Only the speaker's lips move.
const quiet = perform({ frames: 96, cues, lines: [], seed: 'test' }); assert(quiet.poses.every(p => p.mouth.h === 0))
for (const bad of [{ frames: 0 }, { feelings: [{ frame: 99, feel: 'sad' }] }, { feelings: [{ frame: 5, feel: 'sad' }, { frame: 5, feel: 'happy' }] }, { cues: [{ frame: 0, mouth: 1 }] }, { lines: [[10, 40], [30, 50]] }, { loud: new Float32Array(3) }]) assert.throws(() => play(bad))
const tone = Float32Array.from({ length: 24000 }, (_, i) => Math.sin(i / 9) * (i < 12000 ? .05 : .5)), l = loudness(tone, 24000, 24); assert(l[2] < .2 && l[20] > .9)

// The stored shapes rebuild every frame to within the tolerance, with weights from 0 to 1.
const rows = a.poses.map(p => Object.values(draw(p)).flat().flatMap(s => { const o = []; for (let i = 0; i < s.xy.length; i += 2) o.push(s.xy[i] * .22, s.xy[i + 1] * .22, 0); return o }))
const { base, axes, weights } = compress(rows, 1e-4); let worst = 0
rows.forEach((r, f) => { for (let i = 0; i < r.length; i += 3) worst = Math.max(worst, Math.hypot(...[0, 1, 2].map(k => base[i + k] + axes.reduce((s, x, j) => s + x[i + k] * weights[f][j], 0) - r[i + k]))) })
assert(worst <= 1.01e-4, 'worst ' + worst); assert(weights.flat().every(w => w >= -1e-9 && w <= 1 + 1e-9))
console.log(`PASS ${Object.keys(emotions).length} feelings, ${Object.keys(speech).length} mouths, jump then ease, repeatable, ${axes.length} stored shapes for 96 frames`)

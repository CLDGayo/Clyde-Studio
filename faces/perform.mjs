// Turn timing into a performance: one full pose per frame plus small head moves.
// The film this follows never cross-fades between mouth shapes. The mouth jumps to a new shape
// in one frame, then eases inside that shape until the next one. Everything here runs on every frame.
import { rest } from './shapes.mjs'
import { emotions, pose, blend, speech, voice } from './emotions.mjs'

const clamp = (v, a, b) => Math.min(b, Math.max(a, v))
// Repeatable "random" number from 0 to 1, so a rerender gives the same face.
function dice(seed, ...n) { let h = 2166136261; for (const c of [seed, ...n].join('|')) h = Math.imul(h ^ c.charCodeAt(0), 16777619); h ^= h >>> 15; h = Math.imul(h, 2246822507); h ^= h >>> 13; return (h >>> 0) / 4294967296 }
const open = m => m.h < .02 ? 'shut' : m.round > .8 ? 'round' : 'teeth'
const kind = m => m === 3 ? 'shut' : m === 6 || m === 7 ? 'round' : 'teeth'

// Voice level per frame, 0 to 1, against the loud parts of the same voice. Use the dry voice, never the music mix.
export function loudness(samples, rate, frames, fps = 24, first = 0) {
  const out = Float32Array.from({ length: frames }, (_, f) => {
    const a = Math.floor((f + first) * rate / fps), b = Math.min(samples.length, Math.floor((f + first + 1) * rate / fps)); let s = 0
    for (let i = a; i < b; i++) s += samples[i] * samples[i]
    return b > a ? Math.sqrt(s / (b - a)) : 0
  }), loud = [...out].filter(v => v > .002).sort((a, b) => a - b), top = loud[Math.floor(loud.length * .92)] || 1
  return out.map(v => clamp(v / top, 0, 1.15))
}

function ordered(rows, frames, name) {
  let last = -1
  for (const r of rows) { if (!Number.isInteger(r.frame) || r.frame <= last || r.frame >= frames) throw RangeError(`${name}: frames must rise and stay inside the clip (${r.frame})`); last = r.frame }
}

// frames: clip length. cues: [{frame, mouth}] from speech_cues.mjs, counted from the clip's first frame.
// lines: [[first, last]] spoken by this actor. feelings: [{frame, feel, amount}]. gaze: [{frame, x, y}] from -1 to 1.
export function perform({ frames, cues = [], lines = [], loud, feelings = [], gaze = [], seed = 'face', lead = 1, acting = 1 }) {
  if (!Number.isInteger(frames) || frames < 1) throw RangeError('Give the number of frames')
  ordered(cues, Infinity, 'cues'); ordered(feelings, frames, 'feelings'); ordered(gaze, frames, 'gaze')
  for (const c of cues) if (!speech[c.mouth]) throw RangeError('Unknown mouth ' + c.mouth)
  let past = -1; for (const [a, b] of lines) { if (!(a > past && b >= a)) throw RangeError('lines must be in order and not overlap'); past = b }
  for (const f of feelings) pose(f.feel)
  if (loud && loud.length !== frames) throw RangeError('loud needs one value per frame')
  const said = f => lines.some(([a, b]) => f + lead >= a && f <= b)
  // One shape per frame, a frame ahead of the sound, because lips form a word before it is heard.
  const heard = f => cues.findLast(c => c.frame <= f + lead)?.mouth ?? 3
  const mouths = Array.from({ length: frames }, (_, f) => said(f) ? heard(f) : 0)
  const run = f => { let n = f; while (mouths[n + 1] === mouths[f]) n++; return n }
  if (loud) {
    // Word timing often ends before the sound does. Keep the last shape while the voice fades, 4 frames at most,
    // unless the shared voice is already on somebody else's word. Short closures are M, B or P and stay shut.
    const shut = f => { let n = f; while (n < frames && !(mouths[n] > 3)) n++; return n - f }
    for (let f = 1, held = 0; f < frames; f++) {
      const over = mouths[f - 1] > 3 && !(mouths[f] > 3) && shut(f) > 4 && !(heard(f) > 3 && !mouths[f]) && loud[f] > .22 && loud[f] <= loud[f - 1] * 1.05
      if (over && held < 4) { mouths[f] = mouths[f - 1]; held++ } else held = 0
    }
    // A long pause that is still loud is the end or start of a word, such as "ts": a small open shape.
    for (let f = 0; f < frames; f++) if (mouths[f] === 3) { const end = run(f); if (end - f > 2) for (let i = f; i <= end; i++) if (loud[i] > .5) mouths[i] = 10; f = end }
    // One open frame between two closed ones in near silence is a flicker, not a word.
    for (let f = 1; f < frames - 1; f++) if (mouths[f] > 3 && mouths[f - 1] === 3 && mouths[f + 1] === 3 && loud[f] < .22) mouths[f] = 3
  }

  // Stressed syllables: the loudest open mouths, at least 9 frames apart.
  const beats = []
  mouths.forEach((m, f) => { if (m < 4 || m === mouths[f - 1]) return; const end = run(f); let v = 0; for (let i = f; i <= end; i++) v = Math.max(v, loud?.[i] ?? .7); if (v > .62 && f - (beats.at(-1)?.frame ?? -99) >= 9) beats.push({ frame: f, power: v }) })
  // Blinks: with a change of feeling, after a line, and now and then in between.
  const blinks = new Set(feelings.filter(e => e.frame).map(e => e.frame)); let quiet = 20 + dice(seed, 'b') * 50
  for (let f = 0; f < frames; f++) { if (blinks.has(f)) quiet = f + 40 + dice(seed, 'b', f) * 70; if (f >= quiet && !feelings.some(e => e.frame > f && e.frame - f < 14)) { blinks.add(f); quiet = f + 45 + dice(seed, 'b', f) * 75 } }
  const shutter = [.35, 0, 0, .6]

  const poses = [], head = []; let now = pose(feelings[0]?.frame === 0 ? feelings[0].feel : 'neutral', feelings[0]?.frame === 0 ? feelings[0].amount ?? 1 : 1), feel = 'neutral', amount = 1, since = 0
  let mouth = { ...now.mouth }, was = 0, from = 0, look = { x: 0, y: 0 }, aim = { x: 0, y: 0 }, nod = { x: 0, y: 0, z: 0 }, twitch = { x: 0, y: 0 }, vary, low = 1, other = false
  for (let f = 0; f < frames; f++) {
    const change = feelings.find(e => e.frame === f)
    const before = open(now.mouth)
    if (change) { feel = change.feel; amount = change.amount ?? 1; since = f }
    // The feeling lands with a small overshoot and settles.
    const goal = pose(feel, amount * (1 + .16 * Math.exp(-(f - since) / 3)))
    now = f === 0 ? goal : blend(now, goal, .48)
    // A silent face jumps between open, closed and round mouths too; only the same kind eases.
    const swap = change && f > 0 && before !== open(goal.mouth); if (swap) now.mouth = { ...goal.mouth }

    const g = gaze.find(e => e.frame === f); if (g) aim = { x: clamp(g.x ?? 0, -1, 1) * .12, y: clamp(g.y ?? 0, -1, 1) * .07 }
    if (f && f % 7 === 0 && dice(seed, 'eye', f) > .72) twitch = { x: (dice(seed, 'ex', f) - .5) * .03, y: (dice(seed, 'ey', f) - .5) * .014 }
    look = f === 0 ? { ...aim } : { x: look.x + (aim.x + twitch.x - look.x) * .7, y: look.y + (aim.y + twitch.y - look.y) * .7 }

    // The same shape across several words starts again on each new swell of the voice, and round ones alternate in size.
    const m = mouths[f], tone = { h: 1, w: 1, bite: 0, ...voice[feel] }, swell = m > 3 && m === was && loud && f - from > 3 && (loud[f] - low > .12 || f - from > 5 && loud[f] > .35)
    const fresh = m !== was || swell; if (fresh) other = swell && !other
    low = fresh || !loud ? loud?.[f] ?? 1 : Math.min(low, loud[f])
    if (fresh) {
      from = f; const r = k => dice(seed, k, f) - .5
      vary = { x: r('x') * .07, tilt: r('t') * .2, lean: r('l') * .5, w: 1 + r('w') * .2, share: r('s') * .1 }
    }
    const still = m === 3 && run(f) - from > 3, key = other && m === 7 ? 6 : other && m === 6 ? 7 : m
    let want
    if (!m || still) want = { ...now.mouth }
    else {
      const s = { ...rest.mouth, ...speech[key] }, level = loud ? Math.max(loud[f], loud[Math.min(frames - 1, f + lead)]) : .75, age = f - from
      const drive = m === 8 || m === 10 ? .85 + .2 * level : .55 + .6 * level, relax = 1 - .35 * (1 - Math.exp(-age / 4))
      want = {
        ...s, w: s.w * tone.w * vary.w * (.93 + .1 * level), h: s.h * tone.h * drive * relax, low: s.h ? Math.min(.45, s.low + (kind(m) === 'teeth' ? tone.bite : 0)) : 0,
        share: s.share + (s.h ? vary.share : 0), x: now.mouth.x + vary.x, y: 0, smile: now.mouth.smile * (m === 3 ? .8 : .62), tilt: now.mouth.tilt * .8 + vary.tilt * (m === 3 ? .4 : 1),
        lean: s.h ? vary.lean + now.mouth.tilt * .6 : 0, dimple: kind(m) === 'round' ? 0 : now.mouth.dimple * .7
      }
    }
    want.x += look.x * .9
    // Jump when the kind of shape changes, a little past the target; otherwise ease.
    const jump = fresh && kind(m) !== kind(was) || (!m !== !was) || swell && kind(m) === 'round' || swap && (!m || still)
    if (jump) { mouth = { ...want, h: want.h * 1.1, w: want.w * (kind(m) === 'round' ? .94 : 1.05) } } else mouth = blend(mouth, want, m && !still ? .55 : .4)
    was = m

    // Head: a nod and a tilt on stressed words, quick in and slow out, held off the body's own motion.
    const hit = beats.findLast(b => b.frame <= f), t = hit ? f - hit.frame : 99, i = beats.indexOf(hit), push = t < 14 ? hit.power * (t < 2 ? (t + 1) / 2 : Math.exp(-(t - 1) / 5)) : 0
    const lean = (i % 2 ? 1 : -1) * (.6 + .4 * dice(seed, 'lean', i))
    nod = { x: nod.x + (push * .07 - nod.x) * .75, y: nod.y + (push * lean * .035 + look.x * .5 - nod.y) * .5, z: nod.z + (push * lean * .055 - nod.z) * .6 }
    head.push({ x: nod.x * acting, y: nod.y * acting, z: nod.z * acting })

    const p = blend(now, {}), b = [0, 1, 2, 3].find(k => blinks.has(f - k))
    for (const e of [p.eyeL, p.eyeR]) if (b !== undefined && e.open > .22) { e.arc = -.55; e.open *= shutter[b] }
    p.gaze = { x: now.gaze.x + look.x, y: now.gaze.y + look.y }
    p.browL.up += push * (lean < 0 ? .05 : .025); p.browR.up += push * (lean < 0 ? .025 : .05)
    p.mouth = { ...mouth }
    poses.push(p)
  }
  return { poses, head, beats, blinks: [...blinks].filter(f => f < frames).sort((a, b) => a - b), mouths }
}

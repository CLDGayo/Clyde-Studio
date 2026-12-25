// The face as printed ink. Every feature is a small grid of vertices whose layout never changes,
// so any pose can turn into any other. Units: 1 = half the head's width, +x = right of the picture, y up,
// (0,0) = middle of the face. No Three.js here, so the shapes can be tested in Node.

export const look = { // one actor's fixed features; override per actor
  eyeX: .23, eyeY: .2, eyeW: .066, eyeH: .112, browY: .4, browW: .145, brow: .027,
  mouthY: -.42, line: .026, glint: 0
}
const side = { open: 1, low: 0, wide: 1, lid: 0, arc: 0, pinch: 0 }, brow = { up: 0, tilt: 0, bend: .3, in: 0 }
export const rest = {
  eyeL: side, eyeR: side, browL: brow, browR: brow, gaze: { x: 0, y: 0 }, furrow: 0,
  // w half width, h half height, share = how much of the opening is above the corners,
  // round 0 box..1 oval, smile = corner lift, lean = which side opens more, tilt = whole mouth turned
  mouth: { x: 0, y: 0, w: .3, h: 0, share: .3, round: .3, smile: .2, lean: 0, tilt: 0, teeth: 0, low: 0, tongue: 0, dimple: 0, ink: 1 }
}
const mix = (a, b, k) => a + (b - a) * k, clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v))
const dome = (t, p) => Math.pow(Math.max(0, 1 - Math.pow(Math.abs(t), p)), 1 / p)

// n columns by m rows between two curves. swap draws the same thing lying on its side.
// rise 0 sinks a part under the skin, so a closed or unused part can never show as a sliver.
function sheet(n, m, x, top, bottom, swap, rise = 1) {
  const out = []
  for (let i = 0; i <= n; i++) {
    const t = -Math.cos(Math.PI * i / n), a = top(t), b = Math.min(a, bottom(t))
    for (let j = 0; j <= m; j++) out.push(...(swap ? [mix(a, b, j / m), x(t)] : [x(t), mix(a, b, j / m)]))
  }
  return { n, m, xy: out, rise: clamp(rise) }
}
// Triangles for a sheet; the winding faces the viewer.
export function faces(n, m, swap) {
  const out = []
  for (let i = 0; i < n; i++) for (let j = 0; j < m; j++) {
    const a = i * (m + 1) + j, b = a + 1, c = a + m + 1, d = c + 1
    out.push(...(swap ? [a, c, b, b, c, d] : [a, b, c, b, d, c]))
  }
  return out
}

function eye(L, e, gaze, s) {
  const o = clamp(e.open / .22), w = L.eyeW * mix(1.45, mix(1, e.wide, .6), o) * (1 - e.pinch), H = L.eyeH * e.wide
  const cx = s * L.eyeX + gaze.x, cy = L.eyeY + gaze.y, half = .021
  const lid = t => cy - H + 2 * H * e.open + e.lid * s * t * L.eyeH, cheek = t => cy - H + 2 * H * e.low + e.low * H * .5 * (1 - t * t)
  const shut = t => cy - H * .25 + e.arc * L.eyeH * (.75 * (1 - t * t) - .3)
  return [
    sheet(16, 4, t => cx + t * w,
      t => mix(shut(t) + half * dome(t, 2.4), Math.max(Math.min(cy + H * dome(t, 2), lid(t)), cheek(t)), o),
      t => mix(shut(t) - half * dome(t, 2.4), Math.max(cy - H * dome(t, 2), Math.min(cheek(t), cy + H * dome(t, 2))), o)),
    // The squeezed-shut ">" of a wince: an arrow lying on its side, no width until it is needed.
    sheet(12, 1, t => cy + t * .068 * e.pinch, t => cx + s * (Math.abs(t) * .1 - .05) * e.pinch + .019 * e.pinch * dome(t, 6),
      t => cx + s * (Math.abs(t) * .1 - .05) * e.pinch - .019 * e.pinch * dome(t, 6), true, e.pinch * 20)
  ]
}

export function draw(p, L = look) {
  const M = p.mouth, cx = M.x, cy = L.mouthY + M.y, pw = mix(3.4, 2, M.round), ink = L.line * M.ink, curl = M.smile * (1 - .85 * M.round * M.round)
  // u is the place along the mouth, -1 to 1. Ink is measured across the line, so steep corners stay as thick as the middle.
  const bend = u => M.w * (curl * (u * u - .42) + M.tilt * u), thick = u => ink * Math.hypot(1, 2 * curl * u + M.tilt), gape = t => 2 * M.h * (1 + M.lean * t)
  const top = t => cy + bend(t) + gape(t) * M.share * dome(t, pw), bottom = t => cy + bend(t) - gape(t) * (1 - M.share) * dome(t, pw)
  const open = clamp(M.h / .012), W = M.w + ink, edge = t => t * W / M.w
  const outerTop = t => cy + bend(edge(t)) + (gape(t) * M.share + thick(t)) * dome(t, pw), outerLow = t => cy + bend(edge(t)) - (gape(t) * (1 - M.share) + thick(t)) * dome(t, pw)
  const upper = t => cy + bend(t) + 2 * M.h * (M.share - M.teeth), lower = t => cy + bend(t) + 2 * M.h * (M.share - 1 + M.low)
  const teeth = t => clamp(upper(t), bottom(t), top(t)), gum = t => clamp(lower(t), bottom(t), teeth(t))
  const hump = t => clamp(cy + bend(t) + 2 * M.h * (M.share - 1 + M.tongue * (1 - .55 * t * t)), gum(t), teeth(t))
  const X = t => cx + t * M.w, corner = s => cy + bend(s)
  const crease = s => { const at = t => cx + s * (M.w + .07 + .024 * (1 - t * t)), half = t => .014 * M.dimple * dome(t, 2); return sheet(10, 1, t => corner(s) + t * .07 * M.dimple + .015, t => at(t) + half(t), t => at(t) - half(t), true, M.dimple * 12) }
  const stroke = (s, b) => sheet(18, 3, t => s * (L.eyeX - b.in) + p.gaze.x * .35 + t * L.browW,
    t => browLine(s, b, t) + browHalf(s, b, t), t => browLine(s, b, t) - browHalf(s, b, t))
  const browHalf = (s, b, t) => L.brow * (1 - .4 * s * t) * dome(t, 3) * Math.hypot(1, b.tilt * s + 2 * b.bend * t)
  const browLine = (s, b, t) => L.browY + b.up + p.gaze.y * .3 - b.tilt * s * t * L.browW + b.bend * L.browW * (.6 - t * t)
  const glint = (e, s) => { const g = L.glint * clamp((e.open - .8 + e.lid * s * .1) * 8) * (1 - e.pinch); return sheet(10, 2, t => s * L.eyeX + p.gaze.x - .016 + t * .017 * g, t => L.eyeY + p.gaze.y + .036 + .024 * g * dome(t, 2), t => L.eyeY + p.gaze.y + .036 - .024 * g * dome(t, 2), false, g * 20) }
  const frown = s => sheet(8, 1, t => L.browY - .045 + t * .035, t => s * .045 + s * t * .012 + .01 * p.furrow * dome(t, 2), t => s * .045 + s * t * .012 - .01 * p.furrow * dome(t, 2), true, p.furrow * 12)
  return {
    brows: [stroke(-1, p.browL), stroke(1, p.browR)],
    eyes: [...eye(L, p.eyeL, p.gaze, -1), ...eye(L, p.eyeR, p.gaze, 1)],
    glint: [glint(p.eyeL, -1), glint(p.eyeR, 1)],
    lines: [crease(-1), crease(1), frown(-1), frown(1)],
    lips: [sheet(40, 5, t => cx + t * W, outerTop, outerLow)],
    cavity: [sheet(40, 5, X, top, bottom, false, open)],
    teeth: [sheet(40, 3, X, top, teeth, false, open * M.teeth * 20), sheet(40, 3, X, gum, bottom, false, open * M.low * 20)],
    tongue: [sheet(40, 3, X, hump, gum, false, open * M.tongue * 20)]
  }
}
// Which sheets lie on their side, in the same order as draw().
export const swapped = { eyes: [0, 1, 0, 1], lines: [1, 1, 1, 1] }
// Height above the skin in head units, and the ink colour. Later layers print over earlier ones.
export const inks = {
  brows: [.007, '#140d0c'], eyes: [.006, '#0a0808'], glint: [.009, '#ffffff'], lines: [.005, '#3b1b14'],
  lips: [.005, '#140a0a'], cavity: [.0075, '#2c090d'], tongue: [.01, '#c9423f'], teeth: [.0125, '#f5f1e8']
}

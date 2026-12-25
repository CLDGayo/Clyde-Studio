// Lay the ink on a head and turn a performance into morph targets, so GLB and Blender play it without extra code.
import { draw, faces, inks, swapped, look as standard } from './shapes.mjs'

// Depth of the front of the head, read once from the real mesh.
export function skinDepth(T, head, face, n = 72) {
  face.geometry.computeBoundingBox(); head.updateWorldMatrix(true, true)
  const box = face.geometry.boundingBox.clone().applyMatrix4(new T.Matrix4().copy(head.matrixWorld).invert().multiply(face.matrixWorld)), c = box.getCenter(new T.Vector3()), u = (box.max.x - box.min.x) / 2
  const ray = new T.Raycaster(), z = new Float32Array((n + 1) ** 2), way = new T.Vector3(0, 0, -1).transformDirection(head.matrixWorld), was = face.material.side
  for (let j = 0; j <= n; j++) for (let i = 0; i <= n; i++) {
    const at = new T.Vector3(c.x + (i / n * 2 - 1) * u * .94 + u * 1e-3 /* off any seam down the middle */, c.y + (j / n * 2 - 1) * u * .94, box.max.z + 1).applyMatrix4(head.matrixWorld)
    ray.set(at, way); const hit = ray.intersectObject(face, false)[0]
    z[j * (n + 1) + i] = hit ? head.worldToLocal(hit.point).z : NaN
  }
  for (let j = 0; j <= n; j++) for (const [from, to, d] of [[n >> 1, -1, -1], [n >> 1, n + 1, 1]])
    for (let i = from, last = NaN; i !== to; i += d) { const k = j * (n + 1) + i; if (Number.isNaN(z[k])) z[k] = last; last = z[k] }
  // Heads can be shorter than they are wide: rows past the chin or crown copy the nearest row that hit.
  for (const [from, to, d] of [[(n >> 1) - 1, -1, -1], [(n >> 1) + 1, n + 1, 1]])
    for (let j = from; j !== to; j += d) for (let i = 0; i <= n; i++) if (Number.isNaN(z[j * (n + 1) + i])) z[j * (n + 1) + i] = z[(j - d) * (n + 1) + i]
  if (z.some(Number.isNaN)) throw Error('Cannot find the front of the head. face must be the head mesh, facing +Z inside head')
  const depth = (x, y) => {
    const a = Math.min(n - 1e-4, Math.max(0, (x / .94 + 1) / 2 * n)), b = Math.min(n - 1e-4, Math.max(0, (y / .94 + 1) / 2 * n)), i = a | 0, j = b | 0, s = a - i, t = b - j, w = n + 1
    return (z[j * w + i] * (1 - s) + z[j * w + i + 1] * s) * (1 - t) + (z[(j + 1) * w + i] * (1 - s) + z[(j + 1) * w + i + 1] * s) * t
  }
  return { x: c.x, y: c.y, u, depth }
}

function place(sheets, skin, lift) {
  const { x, y, u, depth } = skin, out = [], e = .02
  for (const { xy, rise } of sheets) for (let i = 0, up = lift * rise - .012 * (1 - rise); i < xy.length; i += 2) {
    const a = xy[i], b = xy[i + 1], z = depth(a, b)
    let nx = -(depth(a + e, b) - depth(a - e, b)) / (2 * e * u), ny = -(depth(a, b + e) - depth(a, b - e)) / (2 * e * u); const l = Math.hypot(nx, ny, 1)
    out.push(x + a * u + nx / l * up * u, y + b * u + ny / l * up * u, z + up * u / l)
  }
  return out
}

// Every frame is rebuilt from as few stored shapes as keep each vertex within tolerance.
export function compress(rows, tolerance = 1e-4) {
  const D = rows[0].length, base = Float64Array.from(rows[0]), left = rows.map(r => Float64Array.from(r, (v, i) => v - base[i])), axes = [], w = rows.map(() => [])
  for (;;) {
    let worst = 0, at = -1
    left.forEach((r, f) => { for (let i = 0; i < D; i += 3) { const d = Math.hypot(r[i], r[i + 1], r[i + 2]); if (d > worst) { worst = d; at = f } } })
    if (worst <= tolerance) break
    const axis = Float64Array.from(left[at]), size = Math.sqrt(axis.reduce((s, v) => s + v * v, 0)); axis.forEach((v, i) => { axis[i] = v / size }); axes.push(axis)
    left.forEach((r, f) => { let k = 0; for (let i = 0; i < D; i++) k += r[i] * axis[i]; w[f].push(k); for (let i = 0; i < D; i++) r[i] -= k * axis[i] })
  }
  // Weights run 0 to 1, which is the range Blender's shape keys expect.
  axes.forEach((axis, k) => {
    let lo = Infinity, hi = -Infinity; for (const r of w) { lo = Math.min(lo, r[k]); hi = Math.max(hi, r[k]) }
    const span = hi - lo || 1; for (const r of w) r[k] = (r[k] - lo) / span
    for (let i = 0; i < D; i++) { base[i] += axis[i] * lo; axis[i] *= span }
  })
  return { base, axes, weights: w }
}

// poses: one per frame. Adds the ink meshes under the head and returns their animation tracks.
export function printFace(T, { head, face, poses, fps = 24, start = 0, actor, look = {}, colors = {}, tolerance = 1e-4 /* metres */ }) {
  if (!/^[A-Za-z]\w{0,29}$/.test(actor ?? '')) throw Error('Give a short actor name')
  if (!poses?.length) throw Error('No poses')
  for (const k of Object.keys(look)) if (!(k in standard)) throw Error('Unknown look setting ' + k)
  for (const k of Object.keys(colors)) if (!(k in inks)) throw Error('Unknown ink ' + k)
  const L = { ...standard, ...look }, skin = skinDepth(T, head, face), fine = tolerance / head.getWorldScale(new T.Vector3()).x, drawn = poses.map(p => draw(p, L)), nodes = [], tracks = [], proof = {}, checked = [...new Set(Array.from({ length: 32 }, (_, i) => Math.round(i / 31 * (poses.length - 1))))], times = poses.map((_, i) => start + i / fps), used = {}
  for (const [ink, [lift, color]] of Object.entries(inks)) {
    if (ink === 'glint' && !L.glint) continue
    const rows = drawn.map(d => place(d[ink], skin, lift)), { base, axes, weights } = compress(rows, fine), geo = new T.BufferGeometry(), index = []
    let first = 0; drawn[0][ink].forEach((s, i) => { for (const v of faces(s.n, s.m, swapped[ink]?.[i])) index.push(first + v); first += (s.n + 1) * (s.m + 1) })
    // No stored normals: Three.js and Blender then work them out from the shape of each frame.
    geo.setAttribute('position', new T.Float32BufferAttribute(base, 3)); geo.setIndex(index)
    geo.morphTargetsRelative = true; if (axes.length) geo.morphAttributes.position = axes.map(a => new T.Float32BufferAttribute(a, 3))
    const mesh = new T.Mesh(geo, Object.assign(new T.MeshPhysicalMaterial({ color: colors[ink] ?? color, roughness: ink === 'teeth' ? .5 : .85, specularIntensity: ink === 'teeth' ? .4 : 0, flatShading: true }), { name: actor + '_ink_' + ink }))
    mesh.name = actor + '_ink_' + ink; mesh.frustumCulled = false; mesh.receiveShadow = true; head.add(mesh); nodes.push(mesh); used[ink] = axes.length
    proof[mesh.name] = Object.fromEntries(checked.map(f => [f, rows[f].flatMap((v, i) => i % 21 < 3 ? [+v.toFixed(6)] : [])]))
    if (axes.length) { mesh.morphTargetInfluences.splice(0, Infinity, ...weights[0]); tracks.push(new T.NumberKeyframeTrack(mesh.name + '.morphTargetInfluences', times, weights.flat(), T.InterpolateDiscrete)) }
  }
  return { nodes, tracks, proof, shapes: used, remove() { for (const n of nodes) { n.removeFromParent(); n.geometry.dispose(); n.material.dispose() } } }
}

// The bare head: skin plus freckles or other marks, with no painted eyes or mouth.
export function bareSkin(T, material, color, marks) {
  const c = Object.assign(document.createElement('canvas'), { width: 1024, height: 1024 }), x = c.getContext('2d'); x.fillStyle = '#' + new T.Color(color).getHexString(); x.fillRect(0, 0, 1024, 1024); marks?.(x, 1024)
  const m = material.clone(); m.map = new T.CanvasTexture(c); m.map.colorSpace = T.SRGBColorSpace; m.map.flipY = material.map?.flipY ?? true; m.color.set('#fff'); m.name = 'Bare skin'; return m
}

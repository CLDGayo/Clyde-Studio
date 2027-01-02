// Actions & Stuff 1.13 SP2. Apply once to a fresh, already posed rig per sample.
// The GLB converter retains the eyelid pivot but drops the zero-depth planes.
const planes = new WeakMap()

export function restoreLids(T, head, pivot, child, trader) {
  const material = head.material
  const image = material?.map?.image
  const unit = (child ? 1.2 : 1) / 16
  if (!image || image.width !== (child ? 68 : 64) || image.height !== (child ? 82 : 64)
      || Math.abs(pivot.position.z + 4 * unit) > 1e-5 || pivot.isMesh || pivot.children.length) return
  // SP2 villager GLBs alone contain transparent clothing overlays. The caller must
  // first composite the skin, as in the village and profession render controllers.
  if (!trader && !material.map.isCanvasTexture) return
  const u = trader || child ? 0 : 11
  const v = trader ? 3 : child ? 6 : 14
  let pair = planes.get(material)
  if (!pair) {
    pair = [-1, 1].map(side => {
      const row = v + Number(child && side === 1)
      const plane = new T.PlaneGeometry((trader ? 2.025 : 2.05) * unit, 1.025 * unit)
      const uv = plane.attributes.uv
      for (let i = 0; i < uv.count; i++) {
        uv.setXY(i, (u + 2 * uv.getX(i)) / image.width, (row + 1 - uv.getY(i)) / image.height)
      }
      // The nose faces -Z. Bias forward slightly to avoid coplanar skin flicker.
      return plane.rotateY(Math.PI).translate(side * 2.0125 * unit, -.4875 * unit, -.0008)
    })
    planes.set(material, pair)
  }
  pair.forEach((geometry, i) => {
    const lid = new T.Mesh(geometry, material)
    lid.name = 'SP2_lid_' + i
    pivot.add(lid)
  })
}

export function idle(T, rig, t, {protectBody = false, protectArms = false, child = false, trader = false} = {}) {
  const head = rig.getObjectByName('head')
  if (!head) return
  const phase = t * Math.PI / 180
  const breath = Math.cos(300 * phase)
  const nose = head.getObjectByName('fgk6')
  // Approximate the reactive nose sway without running the source Molang controller.
  if (nose) nose.rotation.x += Math.sin(300 * phase - .4) * .025
  const pivot = head.getObjectByName('6q6da5k')
  if (pivot) {
    restoreLids(T, head, pivot, child, trader)
    // zqijur holds 2.02 for 150 ms. Fixed delay within the source range keeps
    // nonsequential frame requests deterministic, with phase seeded by the caller.
    pivot.scale.y = ((t % 2.25 + 2.25) % 2.25 >= 2.10) ? 2.02 : 1
  }
  if (protectBody) return
  // Relative motion from baerfv. Keep the base arm pose, root and feet intact.
  head.rotation.z += Math.cos(50 * phase) * T.MathUtils.degToRad(2)
  const body = rig.getObjectByName('body')
  if (body && !protectArms) body.position.y -= Math.sin(300 * phase) * .3 / 16
  const arms = rig.getObjectByName('2jek')
  if (!protectArms && arms?.isMesh) arms.rotation.x += breath * T.MathUtils.degToRad(2)
}

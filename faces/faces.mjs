// Faces: living, drawn faces for R6 heads. See README.md. Separate from the picture-swap face maker in ../scripts.
import { perform, loudness } from './perform.mjs'
import { printFace, bareSkin } from './mesh.mjs'
export { perform, loudness, printFace, bareSkin }
export { emotions, speech, pose } from './emotions.mjs'

// One call per actor. Returns the ink meshes (already on the head), their tracks for the clip, and head[f], small turns to add.
export function animateFace(T, { actor, head, face, skin, marks, look, colors, tolerance, fps = 24, ...acting }) {
  const played = perform({ seed: actor, ...acting })
  if (skin !== undefined) face.material = bareSkin(T, face.material, skin, marks)
  return { ...printFace(T, { head, face, poses: played.poses, fps, actor, look, colors, tolerance }), head: played.head, mouths: played.mouths, blinks: played.blinks }
}

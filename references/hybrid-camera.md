# Hybrid camera

Use only for explicit hybrid requests and previously approved hybrid episodes. New videos and delegated goals default to [continuous tracking](animation-and-collisions.md#move-the-camera-in-every-shot). Use `hybrid` for Shorts and `long-hybrid` for long form. Keep explicit requests, existing approvals and source-matched camera choices.

## Plan the edit

In Steps 1–3, identify the action the viewer must follow and the expression or detail that changes its meaning. In the joint Steps 4–8 plan, draw one [continuous path](animation-and-collisions.md#move-the-camera-in-every-shot) through each scene. Keep that path running even during inserts. Protect the approach, contact and release of a handoff or other essential interaction.

Aim for roughly **72% tracking and 28% inserts by screen time** across the episode. Tracking carries most of the story. The split is a starting point. Leave a passage uninterrupted when the tracking view already communicates the beat. In the approved game-night example, 207 of 289 frames follow the moving camera. Three inserts cover Dad’s surprise, Grandpa’s wave and June’s reaction. All three controller transfers stay on the moving path.

- Cut just before an expression changes, a choice becomes visible or a small detail explains the result. Hold until the viewer can read it. About a second worked for those reactions. Let the actual performance determine duration.
- Use [film framing](film-camera.md#plan-every-shot) for the insert. Pick a quiet push or a steady frame. In a [new video](targets.md#which-videos) the camera moves at least 85% of the time, so give most inserts the push. Keep the eyes, relevant gesture or prop readable at phone size. Preserve screen direction, lighting, action timing and eyelines.
- Return to the original path at the current absolute frame. An ending reaction can carry the last frame. Never cut around an animation error. Keep the existing world, delivery, voice and review requirements.

## Build in Three.js

Use [hybrid_camera.mjs](../scripts/hybrid_camera.mjs) for each planned take. List inserts in timeline order. Expand their ranges in the approved shot table before building. Each segment has a distinct camera and shot ID. Give the manifest and take identical `id`, `start`, `end` and `camera` values. Preserve the manifest’s `block`, `location` and cue bindings. Set the top-level `profile` in both files.

```js
// Example at 24 fps. Use the project's actual frame range and subject positions.
import {hybridShots, hybridMix} from './hybrid_camera.mjs'
import {shot, place, focusRows} from './film_camera.mjs'

const view = shot({on: eyeCentre, width: headWidth, lens: 40, size: 'close', side: 12, aspect})
const shots = hybridShots({
  id: 'S01', start: 1, end: 144, track: trackingViewAt,
  protect: [[86, 101]],
  inserts: [{start: 56, end: 80, reason: 'She recognizes the key', locked: true, at: () => view}]
})
for (const s of shots) {
  const camera = new THREE.PerspectiveCamera()
  camera.name = s.camera
  scene.add(camera)
  if (s.cameraMode === 'insert') {
    s.focus = focusRows(s.start, s.end, s.at, eyesAt, lensOpeningMetres)
  }
  for (let f = s.start; f <= s.end; f++) {
    place(camera, s.at(f))
    // Use the episode's normal GLB exporter to sample the pose at frame f.
    if (!s.locked || f === s.start) recordCamera(camera, f)
  }
}
console.log(hybridMix(shots))
```

Bind `trackingViewAt`, `eyesAt` and `recordCamera` to the scene’s existing callbacks. View functions use the [film camera view format](film-camera.md#build-it). Use `move` for a moving insert and leave `locked` false. A locked camera needs a stationary parent. Bake each segment to its own camera data. Serialize the shot rows to `take.shots` after sampling. JSON drops the `at` functions and retains the routes, reasons and focus rows.

## Check the result

- Steps 7–8 check the cut boundaries and protected interactions in the actual lenses. [Three.js review](three-animation.md#checkpoint-1-in-threejs) reports the mix from `cameraMode` and frame counts. Moving inserts still count as inserts. Sum frame counts before calculating a multi-chapter percentage. Film-only timing and still-shot limits apply only to a full film-style edit.
- Steps 9–10 review the complete rough cut and repair in Three.js within the existing limit. Check each return for a missed cue, time jump or reversed direction. Keep the original review and approval schedule.
- Step 11 verifies the Blender camera markers, motion, framing and staged focus at the same frames. Step 13 uses `measure_short.py --profile hybrid` or `--profile long-hybrid`. The optical motion warning below 70% is a visual diagnostic. Use the shot rows to determine tracking time. Record the mix in the usual review log.

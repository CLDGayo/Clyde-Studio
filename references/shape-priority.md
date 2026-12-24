# Geometry and framing before detail

Use this order for new designs, requested revisions and reference comparisons. Keep every production review in its existing step. The measurements direct work within a step. They never start another approval, certification test, repair round or render loop.

## Decide what must read

During the single planning session after Step 3, tag the existing rows for important contact, reveal, reaction, scale change and water cues. Reuse shot ID, locked frame, delivery size and asset IDs. In an original story use the approved staging, character design and intended landmarks. In a supplied reconstruction trace the actual frame and label estimated measurements. Keep the source outside Three.js. Record the target origin, uncertainty, and reference or plan revision in the existing project notes. An approved actor's proportions stay fixed.

| Order | Establish in Three.js | What to check before adding optional detail |
|---|---|---|
| 1 | Main volumes, set scale, prop dimensions, support surfaces, distant land | World lengths between evaluated markers. A projected size cannot establish physical scale. |
| 2 | Dressed silhouette, gesture, contact and negative space | Pose and outfit from the planned view. Keep face, gripping hand and critical prop readable. Check the real occluders. If a big prop covers a face or a chaser, give them [their own lane beside it](production-blueprints.md#07_lighting_camera_fx_planmd), because a higher camera shows only the tops of heads. |
| 3 | Eye position, lens, horizon, subject size and camera path | Separate subject position from static landmarks. A misplaced actor with correct landmarks calls for staging work. Preserve the framing of other actors. |
| 4 | Water shape where applicable | Place the shoreline or ice boundary, wave face, crest and contact timing before adding spray. Compare multiple columns and neighboring frames with the camera fixed. |
| 5 | Required materials, light and secondary detail | Add textures, crowd variation, small props, foam and atmosphere. Compare the same shot again. Preserve the stronger underlying geometry and staging wherever the added detail degrades them. |

Use the approved provisional shot camera for internal blocking during Steps 5–6. Step 7 owns the actual camera path and verification. The internal flat masks never replace photorealistic Three.js design views, the cast review or Checkpoint 1. Keep City Crossing and Glacial Shore as the primary look references. Preserve purposeful occlusion and framing by specifying the intended visible outline at that instant.

## Capture the actual view

Copy [shape_priority.mjs](../scripts/shape_priority.mjs) and [shape_mask.mjs](../scripts/shape_mask.mjs) together alongside the editable shot. Use the same Three.js release and local WebGL renderer as the take. Evaluate its absolute pose, LOD, exposure-independent geometry, shader clock and camera first. Keep stamps from the real take. Convert a one-based production frame once to a zero-based movie index. Use top-left native pixels throughout. Sample entry, key action and exit plus adjacent frames around risky changes from the existing views. Do not derive the target from the take being tested.

The following example uses an illustrative shot with one actor and a breaker. Supply a trace of the visible actor, two world markers, a landmark and the actual wave from that shot. Omit channels that do not apply in the plan. Use the same target in both comparisons.

```js
import {captureLayout, checkLayout, traceMask} from './shape_priority.mjs';
const size = [720, 960];
const goal = {
  shot: 6, frame: 340, size,
  lengths: {rail: 2.5},
  masks: {actor: traceMask(size, tracedActorPixels)},
  landmarks: {lamp: [138, 260]},
  water: {crest: {points: [[50, 372], [280, 321], [680, 355]]}}
};
function sample(stamp, rig, breaker) {
  return captureLayout(THREE, renderer, scene, camera, stamp, {
    spans: {rail: [railStart, railEnd]},
    roots: {actor: rig, crest: breaker.children[0]},
    landmarks: {lamp: lampTip}
  });
}
const block = sample(timelineStamp, actorRoot, waveRoot);
const findings = checkLayout(goal, block);
// After the normal design work, evaluate the same frame and reuse the target.
const change = checkLayout(goal, block, sample(updatedStamp, actorRoot, waveRoot));
```

Use named Object3D markers on evaluated geometry or actual world-space Vector3 points. Projection checks the lens and clip depth. Verify landmark visibility separately. A root can be a single object or a list. Each label measures one visible solid mask including normal opaque occluders. Group disjoint selected parts under the same label. For an irregular target use a top-left row-major Uint8Array of zeros and ones. A polygon is a single closed contour. Mark estimated or obscured areas. Never count captions as part of a body. Measure intentional crops against the intended crop.

The mask pass ignores transparent overlays, reflections, sprites and points. It supports whole instanced meshes, standard skinned and rigid meshes, alpha cutouts and marked opaque vertex fields. An instance needs a separate evaluated proxy if measured alone. Custom displacement, alpha effects and fragment-only edges require evaluated geometry or separate picture inspection. Only mark a field with userData.kreeluxField when its opaque extent is entirely represented by the vertex shader. For unsupported data mark the check unverified. Never substitute the undeformed plane or a bounding rectangle for a silhouette.

## Read and act on the result

- The first priority is the earliest problem among geometry, silhouette, framing and water. Missing observations are unverified. Detail means the specified channels are within the chosen guidance at that sample. Check all planned views. A sample cannot establish unmeasured properties or certify a take.
- Default guidance is configurable in goal.limits. Length error is relative (length 0.05). Outline overlap after centering and uniform scale uses a 128 × 128 mask (outline 0.80). In-frame intersection over union includes placement and scale (overlap 0.70). The largest projected span can differ by 10% (span 0.10). Center and landmark errors are Euclidean distances after dividing x by width and y by height (center 0.035, landmark 0.03).
- For water, sample at least three distinct pixel columns. Use edge 'top' for the first occupied pixel or 'bottom' for the last. Measure the surface that actually defines the edge. The default mean and peak absolute errors are 4% and 8% of frame height (water 0.04, peak 0.08). Negative signed displacement means too high on screen. Report missing columns explicitly.
- Compare the same shot, frame, raster, target and limits before and after detail. The regressions list catches worsening even within tolerance, allowing 0.015 overlap variation, 0.01 span or peak variation, and 0.005 on the other normalized errors. Preserve the clean blocking and remove the conflicting optional addition or reposition it within the authorized design work. A better color match, aggregate similarity score or denser crowd cannot override a regression.
- The limits are working defaults for triage. Set any shot-specific tolerance from the target uncertainty and shot purpose before comparing versions. Record shot, frame, revision, limits, reason and measured error alongside existing findings. Keep scorecards, contact tests, full playback and visual decisions independent.

## Adjust the right control

Use aimOffset(THREE, camera, fromPixel, toPixel, size) to propose one local rotation at a key view. Multiply a copy of the original camera quaternion by that offset. Inspect the other landmarks, margin, horizon and motion before authoring a smooth shot-level move. Avoid following an oscillating subject every frame. Use [camera calibration](reference-calibration.md) for tracked landmarks.

For [breaking_wave.mjs](../scripts/breaking_wave.mjs), wave({T}, {height, relief, lip, curl}) controls mean height in local units, ripple amplitude, spray extension and curl multiplier. Defaults are 17.8, 1, 1 and 1. Use group.userData.setProfile with a partial object for a new static profile or absolute keys with all animated parameters. Call group.userData.update(seconds) as usual. Check the opaque wave face first and inspect the translucent lip and wash in the actual picture. This is procedural deformation. Validate shore contact and the physical action separately.

In Step 8 log open defects, finish the whole animation and deliver Step 9. In Step 10 combine the user's feedback and related defects in the existing whole-film batch. If the limit is exhausted, preserve the findings for direction. For Step 11 use the same views to detect transfer differences. Keep all corrections in Three.js.

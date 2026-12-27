# Model, direct and animate in Three.js

[Workflow](#choose-the-workflow) · [Setup](#plan-and-measure-once) · [Models](#build-and-show-the-design) · [Checkpoint 1](#checkpoint-1-in-threejs) · [Motion](#animate-the-whole-cut) · [Review](#show-the-movie-first) · [Repairs](#repair-in-threejs) · [Finish](#transfer-and-finish-in-blender)

## Choose the workflow

**New videos.** Keep the editable project, diagnostics, corrections and previews in Three.js through Step 10. Before Step 11 the only allowed Blender operation is read-only extraction of a previously approved asset when necessary. Use Blender for Step 11 photorealistic finishing, rendering and verification. This rule applies to workers, jumps and resumes.

**Already approved videos.** Match milestones by deliverable, preserve completed work, user feedback, approvals and the existing repair ledger. Keep any signed native setup requirements. For a hybrid episode, resume from its matching Three.js source for repairs. Never edit the old Blender baseline to fix a shot. If only a Blender source exists, preserve it and obtain explicit direction before [migrating](production-blueprints.md#apply-revisions).

## Plan and measure once

Use the [reusable Three.js modules](production-fidelity.md#build-from-the-plan) for shorelines, distant terrain, camera fitting, gait and climbs. Carry the delivery preset and frame rate into both manifests.

During the single planning session after Step 3, put the source, review evidence and timing in the existing five plans. In Step 4 record **Three.js through Step 10 → Blender finish in Step 11** in the project review log. Each worker follows the same route. Keep one editable project such as `04_three/` and a separate finishing destination. Create the production `.blend` at handoff.

| Step | Source and observable result |
| --- | --- |
| 4 | Create the local JS entry point, `THREE.Scene`, named groups, scene routes, package lock, timeline and draft manifest. Verify local WebGL 2 capture. |
| 5 | Build the dressed cast, rigs, joints, faces, expressions and wardrobe in JS. Record the limits and offsets. Show three WebGL views per character. |
| 6 | Model settings, structures, props, sky, terrain, water, signs and background life in JS. Show wide views, object close-ups and story sightlines with the approved cast present. |
| 7 | Author the shot cameras, lens, lighting and effects cues in JS. Reuse the same geometry and camera tracks through Checkpoint 1 and animation. |
| 8 | Animate one complete timeline with the existing shot and cue IDs, story actions, supports, expression events, background activity and cut handoffs. Export one packed GLB. |

Use a local Node workspace with `three@0.180.0` and Playwright with Chromium/WebGL 2 (tested with Playwright 1.62.1). Resolve packages from the take folder or an ancestor. Use Python 3.9+, FFmpeg, FFprobe and uv for the movie. Keep the player offline. Preserve the build command and lockfile. Exclude `node_modules` from deliverables.

Use the locked audio, raster, FPS, full inclusive range and [five linked tables](production-blueprints.md#link-the-five-tables). Create `world_state.json` with stable scene, group, entity, zone, anchor and transition IDs. Give the workprint manifest `fps`, `full_start`, `full_end`, identical `range_start` and `range_end`, ordered `shots` with `id,start,end,camera,block,location`, and `source` paths for `script,narration,words,blueprint_approval`. Use absolute or manifest-relative paths. Carry cue inventory and world-state IDs forward. Fill the native scene and layer bindings only during finishing. Never create a dummy Blender scene to satisfy a draft manifest.

## Build and show the design

- Read the [asset decisions](creator-store.md) before constructing new assets. Reuse authorized sources that fit. Search uncovered families through Roblox Studio MCP first, including later replacements. Leave store-only files in Studio.
- For R6, [bind the six rigid parts](r6-motion.md) and compare the planned extremes with the actual dressed actor. Preserve the approved expression controls.

- [Block the important shapes](shape-priority.md) in the planned camera before adding fine detail. Use captureLayout and checkLayout from shape_priority.mjs with shape_mask.mjs on high-risk views. The first public design review still needs the full required appearance.
- [Choose the R6 outfit](outfit-library.md) for new wardrobe. Fit one garment group per body pivot, retain the hands and check shoes, sleeves and neck openings on the dressed actor.
- [Fit R6 accessories](accessory-library.md#fit-in-threejs) on the head or torso pivot. Keep them attached across face changes. Check the silhouette, action clearance and dressed bounds with every intended combination.
- [Fit the hairstyle](hair-library.md) on a new actor before baking face layers. Preserve the approved hair on returning cast. Keep the hairstyle independent of the face selector.
- [Choose and stage face IDs](#choose-and-stage-faces) from the Kreelux Cast Library. Inspect them on the actual actor under the planned light. Keep the actor’s defining features and approved resting face.
- Use project-local modules such as `cast.mjs`, `world.mjs`, `props.mjs` and `cameras.mjs`. Construct new assets with Three.js geometry, profiles, curves, UVs, groups, skeletons, materials and transforms. Keep real cutouts, bevels, fitted pieces, windows and interiors where visible. Share repeated geometry. Use instancing for distant detail and keep contact surfaces individually addressable. Use measured joints and sockets rather than scaling limbs to reach.
- Prefer existing approved portable assets. If an approved character, rig, Action or setting exists only in a Blender file, read that source in an isolated process and export only reusable asset data. Record provenance. Do not modify the original, design the episode there, or render any views during extraction. Load the copy into Three.js. Preserve Clyde’s silhouette, scale, toy-plastic colors, faces and costume. Use the [cast reference](blender.md#default-character-look) for appearance. Design and fit new items in JS. Keep a mapping of original names, rest transforms, parent spaces, limits, sockets, selectors and motion owners for final binding.
- Inspect the clothed pose extremes. Check seat and walking clearances, steps, grab points, ownership and occluders. Preserve the complete active Scene Block across views. Use the [world and asset standards](world-backgrounds.md#primary-visual-references) from the first review. Use physically based maps at real scale, reflection detail, a motivated key, fill and contact shadows. Only the motion copy may simplify distant surface detail.
- Save an editable scene and export the visible review geometry, cameras and lights with Three.js `GLTFExporter` and `onlyVisible: false`. Use embedded textures. Stage front, three-quarter, rear, wide and detail views with named perspective cameras where applicable. Use the same take JSON as below. For static design views use one slot per camera with `start=end` for each shot. These are view indices, separate from the approved story timeline. Do not manufacture an animation to review a model.

Run from each new design take directory using fresh paths.

```sh
K="$HOME/.codex/skills/kreelux/scripts"
node "$K/three_review.mjs" design.json design.html --design --views views
```

This accepts a static packed GLB or a single animated clip. It saves a standalone orbit viewer, full-resolution PNGs at shot starts and marked frames, and `views/views.json`. Open and inspect the actual views. At each review link the editable JS, player and relevant WebGL captures, with the revision and any reused asset provenance. Design views cannot count as a full movie or motion transfer.

### Choose and stage faces

Use the 120 expressions in `Roblox Second Brain/raw/models/Kreelux/Character Faces/` for returning and supporting actors. See `Roblox Second Brain/wiki/concepts/Kreelux Cast Library.md` and the offline `Popular Faces.html`. During planning match the character’s reaction to the aligned words. Choose by emotion and readability. Prefer a familiar face when several fit. Reuse the actor’s existing selector when available.

In Step 5, run the [face helper](../scripts/face_library.mjs) from the Roblox workspace. Search before staging. Replace the example episode path and IDs with those in the plan. Use a fresh destination for each revised selection.

```sh
helper="$HOME/.codex/skills/kreelux/scripts/face_library.mjs"
node "$helper" list nervous
node "$helper" stage "EPISODE/04_three/faces" popular/nervous popular/epic-face
```

The staged folder contains a local selector, speech helpers, the selected index entries and the required PNGs. Serve it alongside the offline Three.js take. Use [talking faces](talking-faces.md) for visible speakers. For silent reactions on a head with one face material, prepare the chosen states once before playback.

```js
import { prepareFaces } from './faces/popular-faces.mjs'
const resting = head.material
const bank = await prepareFaces(THREE, resting, {
  actor: 'CLYDE', ids: ['popular/nervous', 'popular/epic-face']
})
const reaction = bank.get('popular/nervous', 0)
```

Use a separate bank for each actor. Clyde, June and Grandpa use `CLYDE`, `JUNE` and `GRANDPA`. For new characters pass their own actor ID, skin `color`, and appropriate `freckles` and `glasses` flags. Check hair, brows, cheek marks, glasses and mouth placement in the actor’s actual views.

In Step 8, [bake the speaker’s mouth cues](talking-faces.md) and record visible changes in the [event sidecar](#event-sidecar). The original selector still supports 0 for the original expression, 1 for small and 2 for wide. Some originals have open mouths. Use the talking bank’s closed shape for pauses. Restore the actor’s resting face between reactions. Set a face from the first frame in which any part of it shows, such as under a lifting visor, and compare the first frame of every shot between the live scene and the export. Two Shorts showed the wrong face there. Check the exported player before, on and after each change, including adjacent cuts and the return to rest. Preserve the same frames and textures through Step 11.

## Checkpoint 1 in Three.js

Reuse the Step 5–6 dimensions and outlines. Compare the same frames in the final camera with the planned gesture, landmarks and waterline. Record both shape and framing errors. Keep the stronger layout when optional details introduce occlusion.

Use the actual episode range and named `PerspectiveCamera` paths. Animate position and quaternion in JS with the approved move, subject, lens, near and far clipping planes and cut timing. Check coverage through the tightest contacts, reveals and extreme poses. Record focus intent and any effects the GLB cannot carry. Include portable directional or spot keys and appropriate fill lights. glTF drops Three.js shadow flags. Specify the actual light node names and coverage in the take, e.g. `"shadowKeys": ["Sun"], "shadowSpan": 24` for a 24 m region. Keep the settings with the take for motion playback. Mark difficult frames and inspect the exported clip with `--design --views`. For [hybrid](hybrid-camera.md) use `hybridShots` to split the tracking path at planned inserts, with a distinct camera and route for each segment. Check the sampled tracking path from cut to cut, including between cues. Keep `locked` false or omitted. Actor movement and camera shake do not count as a camera move. Only a deliberately stationary hybrid insert or film shot uses [`"locked": true`](film-camera.md#build-it). Verify `authored_lights` is true. Fallback viewer lights cannot establish cinematic approval. Check shadow direction, grounding, material response, subject separation and readable faces at phone size.

**Test the key actions small.** Look at the climax action, the last joke and every action that teaches a rule on its cue frame at 270 × 480. If someone who has not read the script cannot name the action, reframe it now. On My Family Has Never Played three such actions were too small here, and two rounds of repairs could not fully fix them. Compare each rule-teaching prop with what is right behind it too, and again after any change of season, weather or theme: a white fence vanished once the ground was snow.

Run the [full camera path check](world-backgrounds.md#check-the-entire-camera-path) on the exported camera animation in the existing design player. Use **Shot camera**. Add the most revealing frames to `marks` for the same review. The saved views cover shot starts and marks. Play the intervening motion too. Keep the far plane beyond the most distant intended geometry throughout each move, including any sky shell, while preserving near detail and depth precision. Check the exported result for missing instances or sudden changes in detail. Export portable geometry for the visible horizon. The player's flat background cannot stand in for distant scenery. For nonportable sky or atmosphere also inspect the matching authored WebGL view.

Show the wide environment, asset crops, signs and three cast angles under the intended lighting. Show the film’s first frame too, and say what the audience sees first. Dad Dives Into Lava opened on a close-up, and the opening was rebuilt after the full movie because the user expected the whole volcano. Preserve the passing source, views and hashes. Reuse matching Step 5–6 evidence only if the geometry, view and light still match. Resolve failed checks before Step 8. No Blender stills or new planning session.

## Animate the whole cut

Use the [R6 catalog](r6-catalog.md) and [local transition checks](r6-motion.md#read-the-statuses) for compatible rigs. Accumulate travel across cycles. Solve scene contacts and facial acting separately. Preserve the existing full-cut schedule.

After Checkpoint 1, verify the receipt, complete shot and cue coverage, named JS nodes, camera routes, world state, contacts, timing and rig limits against the saved Three.js source. Save an incremental copy. Use the [three passes](animation-and-collisions.md#animate-in-three-passes) in the editable Three.js source. Motion comes from one set of controls. Reuse the same keys and controls during transfer.

1. **Support and weight.** Block every shot through the ending. Use the actual dressed proportions. Sample verified Actions and idle once before solving IK. Pin loaded feet and hands in the support’s coordinate space. Drive a held prop from its owner until release. Keep limb lengths fixed. For a cab exit, follow the door arc, handhold, seat lift, first boot on the step, trailing boot over the sill, weight on snow, hand release and settle.
2. **Acting and timing.** Fix one turning side for a look at something straight behind an actor, and bring each arm solver in on its own ramp, or the body turns in one frame. List any chest, head or root that turns more than about 20° between two frames of a shot. Add eye lines, anticipation, reactions, speech, expressions, secondary movement, effects cues and background activity. Keep discrete selectors and state changes on exact frames. Store events that glTF cannot encode in the [event sidecar](#event-sidecar). Show the equivalent visible result in the preview. Never depend on a live browser callback to make exported motion work. The GLB also drops cloth bent by code and changes in lamp strength. Export bent cloth as morph targets. Fade a lamp by moving only its light away from the set, never the visible lamp or the shadow key. Make splashes alpha-cut, because see-through spray vanished against a lake. Compare every payoff frame live and exported: the blanket lumps that set up the last joke were missing from the first movie (We Woke Up in Steal An Egg).
3. **Camera and export.** Check the shot camera, framing, contact points, penetrations, body reach and support-relative drift on either side of transfers and cuts. Use the same measured geometry and limits as the approved design. Log issues once by shot, frame and code. Continue through the ending. A playable story takes priority over polishing a fragment.

Use metres and one axis conversion. For Blender Z-up coordinates under a Three.js group, rotate that group by −π/2 around X once. Native Three.js Y-up data needs no extra rotation. Use unique stable node names, unit scale on controls, positive transforms and perspective cameras. Use a separate named camera for a lens change at a cut. Bake camera constraints to transforms. Keep perspective, aspect and film gate consistent, with no unrepresented lens shifts.

Evaluate the authored pose at each inclusive frame `f`. Sample local position and normalized quaternion into `VectorKeyframeTrack` and `QuaternionKeyframeTrack` at `(f - start) / fps` seconds. Keep quaternion signs continuous. Bake constraints, parenting changes and procedural motion into a stable hierarchy. Use discrete keys for switches. Finish with one `AnimationClip` and export via `GLTFExporter.parseAsync(scene, {binary: true, trs: true, onlyVisible: false, animations: [clip]})` with embedded buffers and images. Hide switched objects with scale keys, never `visible = false`. Use a local browser for textured export when Node lacks canvas APIs. Include both time zero and the last held frame. A 3,600-frame movie has 3,600 samples and its last key is at 3,599 / FPS. Preserve JS source, input snapshots and the builder command.

Save `take.json` beside the GLB. Derive `shots` from the whole approved manifest in order. Example values below illustrate a short two-shot test. Use the episode’s actual limits and full roster. List named object nodes in `controls`, including each critical root, limb endpoint, grip target, prop and moving support. For every bone of a skinned rig, export a named object marker as a child of that bone and list it with the rig object. List every face, wardrobe and other switched layer. Stage fails on a missing witness or a bone name. Cameras are included automatically. Use `marks` for the planned contacts and payoffs. `faces` lists each actor's face layers with resting first, all under one parent. `limits` copies the manifest's Blocky limit roles per actor root. Both are required when the cast has them.

```json
{
  "title": "Cab exit", "glb": "motion.glb",
  "start": 1, "end": 72, "fps": 24, "width": 1080, "height": 1920,
  "shots": [
    {"id":"S01","start":1,"end":36,"camera":"Cab"},
    {"id":"S02","start":37,"end":72,"camera":"Ground"}
  ],
  "controls": ["Root","HipsMk","SpineMk","BootL","BootR","Palm","FaceRest","FaceNervous","Rail","Door","Step"],
  "faces": [["FaceRest","FaceNervous"]], "events": "events.json",
  "limits": {"Root": {"torso_bend": {"owner":"Root","bone":"Spine","constraint":"Limit torso_bend",
                                     "axis":"x","min_deg":-20,"max_deg":60}}},
  "marks": [{"frame":22,"label":"Grip rail"},{"frame":58,"label":"Boot on snow"}]
}
```

### Event sidecar

`events.json` beside the take holds `{"events": [...]}`. Each item has an integer `frame` and a `type`: `switch` with `node` and `visible`, `face` with `layer`, `actor`, `id`, `emotion`, integer `mouth` and `open`, or `sound` with `text`. Declare every visibility change and face swap on its exact frame, plus the starting faces. Stage rejects a missing, extra or mistimed switch.

## Show the movie first

In Step 9 play the exported GLB in Three.js. Use fresh paths per revision. Run these commands from the take directory with the real manifest path.

```sh
K="$HOME/.codex/skills/kreelux/scripts"
MANIFEST="/project/qa/shot_manifest.json"
node "$K/three_review.mjs" take.json review.html --frames frames
python3 "$K/three_workprint.py" take.json "$MANIFEST" frames review
```

[The player](../scripts/three_review.mjs) embeds the clip and Three.js. Capture samples each absolute frame at quarter resolution through the assigned camera, without playback controls. [Assembly](../scripts/three_workprint.py) uses ordinary Python and FFmpeg, without Blender. It checks the route, hashes, coverage, approval, narration and captions. Append `--sfx /path/to/sfx.json` for planned sounds. Keep `frames/capture.json` and `review/workprint.json`.

Open and check `review/rough-cut.mp4` through the ending. **Show that movie first**, with approved narration and burned draft captions. Then link the silent offline `review.html` for frame stepping, slow motion, cue jumps and orbit inspection. Return to the shot camera to judge framing. Label the simplified materials and lighting. Record the [delegated full-cut review](goal-review.md#make-each-decision) in `qa/review_log.md` before repairs. In interactive runs or at a reserved checkpoint, wait for and record the actual user assessment instead. Reuse that feedback on resume. Only correct technical problems that prevent a usable first movie. A separate transfer check must never delay this review.

**Find words on faces.** Captions over a face are Kreelux's most repeated mistake, recorded in three films. On My Family Has Never Played it was noticed only after the final render. After showing the movie, record the motion once and list them from the take's own numbers. The list takes under a minute:

```sh
node "$K/three_review.mjs" take.json transfer-player.html --reference world.ndjson
uv run "$K/caption_faces.py" take.json review/rough-cut.mp4.captions.json
```

Look at every frame it names. Fix real ones in Step 10 by reframing, or give that span its own lane with [`--protect`](production-fidelity.md#build-from-the-plan) in the final burn. There the `shot` label in the boxes may name any span, so the lane can change inside a shot, at the start of a sentence. Name the moved words and their times in the Step 13 question. Run the list again on `final.mp4.captions.json` after the final burn.

## Repair in Three.js

1. Preserve the Step 9 movie, source, hashes and review decision. Review every shot in the player against the Step 8 log, cues and [picture and motion checks](prepreview-audit.md#run-the-gates). Check the editable JS scene for contacts, collisions, movement, framing and timing. Keep the original findings.
2. If repairs are needed, [reserve one grouped round](prepreview-audit.md#scoped-re-audits-and-the-repair-limit) before edits. Within that round prioritize incorrect volumes, silhouettes, framing and water motion before cosmetic changes. Recheck the same measured cues after the grouped edits. Correct the JS source, including geometry, rigging, faces, props, camera, world, visibility, effects or timing. Export the revised GLB and inspect the affected shots, dependencies and cuts in Three.js. Check each reported issue against its original frame or interval. A reviewer's finding is evidence, but the suggested fix is not: before the full capture look through the shot camera at the start, middle and end of each edited span, and check that everyone who speaks or acts is still in the picture. Step through all the other lines spoken in that shot too: the hands and props they name must still be in frame, and the light must not jump. On We Woke Up in Steal An Egg half of the visible faults in round two came from round-one repairs. Run `measure_short.py` with the episode profile on the Step 9 movie and on each repaired cut: its camera-motion, pop and hold checks catch camera and pace mistakes before the final render (Secrets Are Heavy first showed `camera_moving` 0.916 < 0.95 only at Step 13). Never use Blender to test a repair. [Repair only what a viewer can see](finish-line.md#sort-what-was-found). Stop at two automated rounds across the entire video, including later regressions.
3. Once the source checks pass, reuse the matching unchanged review package or [capture the complete corrected cut](#show-the-movie-first) once in a fresh directory. Verify playback through the ending with narration and captions. Record the chosen revision in the review log. Keep the original feedback and use it for this handoff without repeating the initial review. Never transfer a cut with a visible problem that is neither fixed nor [accepted under the review policy](finish-line.md#after-round-two-ask-once).

## Transfer and finish in Blender

Only in Step 11, stage the final verified Three.js cut once. Run the commands from the verified take directory. Generate the reference from that take and supply its matching workprint.

```sh
K="$HOME/.codex/skills/kreelux/scripts"
BLENDER="/Applications/Blender.app/Contents/MacOS/Blender"
node "$K/three_review.mjs" take.json transfer-player.html --reference world.ndjson
"$BLENDER" -b --factory-startup --python-exit-code 1 -P "$K/three_handoff.py" -- \
  stage take.json world.ndjson stage --workprint review/workprint.json
```

If the caption list already recorded `world.ndjson` for this unchanged take, skip the `three_review.mjs` line. `--workprint` is required. It checks the matching movie, take and GLB hashes. If any input is stale, regenerate it from the verified Three.js revision.

1. [Record world transforms](../scripts/three_reference.mjs) from the same Three.js player. Stage imports the GLB into an isolated background file, rounds keys to whole frames, aligns animation strips to absolute frames, assigns camera cuts and checks witnesses and events. It keys `hide_render` wherever a node is scaled to zero, and also `hide_viewport` except on face layers. It adds each declared rotation limit and fails if one changes any frame. It gives each face group one material whose `Face Selector` Value node is driven by a constant-keyed selector on the layers' parent, so the visible layer and image are unchanged. Then it packs, saves and reopens `stage/transfer.blend`. `transfer.json` records the selector bindings for the manifest's `expressions`. Require a matching `stage/transfer.json`. It checks every listed node and camera on every frame, including active vertical FOV. Three.js zooms ride on camera object scale, which Blender's projection ignores, so stage keys each shot camera's `lens` from the effective FOV, 2·atan(tan(yfov/2)·scale), and verify compares that effective FOV (Our Beds Drive Us: every zoom was lost until this check). Limits are 0.1 mm in position, 0.01° in rotation and FOV, and 0.0002 per basis component. Where a Scene Block is hidden for a stretch (its frame list has a gap), export a hold key at each gap edge so the last pose repeats until the frame before it returns: Three.js slerps and Blender lerps quaternions, so a long interpolated gap diverges (Secrets Are Heavy stage r2: up to 7.8°). An incomplete stage is diagnostic only. Investigate the first divergent frame, pivot, axes, action offset or interpolation before using it.
2. **Preserve the performance.** Save the verified import as a fresh finishing file. Reproduce the exported controls, timeline, shot assignments, sidecar events and world state exactly. Keep one motion owner and the authored camera, pose, geometry, visibility, pivots, clothing and face swaps unchanged. Use only faithful import mappings for native audit controls. Never compensate for a mismatch with offsets, retiming, keyframes or constraints in Blender. The only allowed additions are the selectors, hide keys and limits from stage. Apply high-resolution textures, physically based materials, reflections, atmosphere and cinematic lighting. Preserve silhouettes, contacts, landmarks, depth and the direction of light. The camera sees the imported sky dome (camera-only emission), not the Blender world, which only lights and reflects: put clouds on the dome material. Render each shot's last frame without motion blur so a character that jumps across the cut cannot smear, and split renders into runs by the lit shadow key when a shot changes key light. Verify the [full camera path](world-backgrounds.md#check-the-entire-camera-path).
3. **Verify the resulting performance.** Run `verify` on the saved finishing file. It checks the transfer hashes, compares every listed node and camera to `world.ndjson` again and records unmapped controls in the binding evidence.

```sh
"$BLENDER" -b finishing.blend --factory-startup --python-exit-code 1 -P "$K/three_handoff.py" -- \
  verify take.json world.ndjson stage/transfer.json binding.json
```

A matching import proves the motion was carried over, not that it looks good. Keep the editable JS modules, source snapshot, take, GLB, `events.json`, reference, `transfer.json` and `binding.json` together. Rerun `verify` after any change to the saved file.
**Check these on the first finished stills** (We Woke Up in Steal An Egg, 2026-12-23). Each looked right in Three.js and wrong in EEVEE:

- A daylight HDR holds a real sun. With a sun lamp in the scene, clamp the HDR to about 8, or everything casts two shadows.
- Use dithered transparency for glass, ground and back layers. Blended layers flicker as the camera moves.
- Make printed faces matt. Let floating signs and prices cast no shadow. Flip normals on two-sided leaves.
- Turn reflections off (`specular_factor = 0`) on helper lights near a window or mirror. The glass shows them as pale discs from metres away.
- List every lamp switch in the take's `controls` and normalize every exported quaternion. `three_review.mjs` refuses a GLB with an unlisted switch, a turn that is not unit length or a point that is not a number, before the long capture. It also stops when a listed part is over 2 km from the origin, because Blender cannot store that place exactly. Fade distant preview lamps out instead (Our Couch Is in GTA 6, 2026-12-25). Run the import once on a scratch copy as well.
- Set the sun's `angle` to 0. The renderer turns shadow jitter off, so an angle softens nothing, and EEVEE can lose part of a shadow (My Family Has Never Played, 2026-12-24). A shadow that blinks the same way in every render is this fault, and a redraw does not cure it.
- Set specular to 0 on every drawn face, or an eye turns grey in strong light. Let a flame or bulb mesh round its own lamp cast no shadow. The same goes for falling snow, sparks and dust, whose shadows look like stains on a face.
- Look for a hard shadow edge across the face in every speaking close-up. Turn off the shadow of the one object that throws it, for that shot only, then check the same frames for new glare where the shadow was.
- Motion blur wipes out writing, tally marks and other thin lines while the camera slides along them. If the story needs them, key the scene's `motion_blur_shutter` to 0.001 with constant keys for that span, and back to its usual value after it. The renderer resets the plain setting but keeps the keys.
- Give a prop matt paint if its color matters to the story. A low sun turned a glossy yellow door white.
- Point the faces of a sky dome inward, or the camera check reads every frame as inside a solid. If a thin upright line shows in an imported sky, bypass the math node on the U coordinate of its picture.
- Keep floors, each outer wall and hidden backings as separate meshes. One open shell can make the camera check read a hall as solid.
- Keep every haze, fog and glow sheet behind the whole body, far arm included, wherever a character is the subject. In Blender a sheet in front turns silver and dark glass pink (Dad Dives Into Lava, 2026-12-22).
- Match very bright surfaces such as lava to the approved Three.js picture. AgX fades strong orange toward pink or white.
- Texture relief is measured in metres. Scale it down with anything shown as a miniature.
- A thin bright line on a face is sun slipping between two parts of the set. Ray cast from the face toward the sun, turn the sun a few degrees for that whole shot, and test the new angle over every frame of it.

- For an open sky dome, compare views through gaps at the highest and lowest camera angles on the first finished stills. A ray below the horizon can miss the dome and expose the world's fill colour. Where the player shows a background colour, match that cue for camera rays while retaining the world bounce for indirect light. Check a second angle that actually sees the ground or a passing actor. Keep those surfaces visible. In Four Beds the lower door openings looked white at night from one angle and correctly showed grass from another.

Stage refuses a GLB mesh that has points but no triangle: Blender 5.2 crashes on it. Leave the named scrap out of the Three.js export.

4. If transfer, playback or delivery exposes a defect, identify the first affected frame. [Return to Three.js](#repair-in-threejs) for any correction, including export mapping. Keep the same ledger. Invalidate stale evidence and import the newly verified revision into a clean finishing file. Never patch a shot in Blender or transfer every intermediate repair attempt.
5. Take the saved file through the [finish line](finish-line.md#step-11-prove-one-saved-file). Keep the cinematic, photorealistic world, props and lighting, original Roblox cast, approved renderer and EEVEE production defaults. Show a synchronized side-by-side for complex or repaired actions at normal speed and one-third speed using matching Three.js and Blender preview frames. Align the same frame numbers, camera and take. Use clean frames already available, capturing the updated Three.js take if needed. The comparison supplements the full preview movie and Checkpoint 3. Only the file that passed the finish line proceeds through Step 12 to final export.

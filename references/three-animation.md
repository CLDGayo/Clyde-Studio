# Model, direct and animate in Three.js

[Workflow](#choose-the-workflow) · [Setup](#plan-and-measure-once) · [Live preview](#live-preview) · [Models](#build-and-show-the-design) · [Checkpoint 1](#checkpoint-1-in-threejs) · [Motion](#animate-the-whole-cut) · [Review](#show-the-movie-first) · [Repairs](#repair-in-threejs) · [Finish](#transfer-and-finish-in-blender)

## Choose the workflow

**New videos.** Keep the editable project, diagnostics, corrections and previews in Three.js through Step 10. Before Step 11 the only allowed Blender operation is read-only extraction of a previously approved asset when necessary. Use Blender for Step 11 photorealistic finishing, rendering and verification. This rule applies to workers, jumps and resumes.

**Already approved videos.** Match milestones by deliverable, preserve completed work, user feedback, approvals and the existing repair ledger. Keep any signed native setup requirements. For a hybrid episode, resume from its matching Three.js source for repairs. Never edit the old Blender baseline to fix a shot. If only a Blender source exists, preserve it and obtain explicit direction before [migrating](production-blueprints.md#apply-revisions).

## Plan and measure once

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

## Live preview

From Step 4 through Step 10, keep a live view open. It is first your own eyes: look at every export and fix your own glitches before building on them, while they are cheap (user, 2026-12-18). The user watches the same view and can correct it in chat. [`three_live.mjs`](../scripts/three_live.mjs) serves the newest complete `.glb` under the project folder on 127.0.0.1. Every open page reloads within a second of each export and keeps the viewer's orbit, camera and frame. The page has a **SCENE** list of the parts on screen, **WIRE / CLAY / MATERIAL / LIGHT** view buttons, **1 SHAPES · 2 MATERIALS · 3 LIGHT · 4 MOTION** progress chips, a ground grid and an X/Y/Z axis badge. The top bar shows the version, update time and triangle count, and a red ⚠ count when the automatic checks find something (hover for the list). The bottom bar has a shot-camera menu in 9:16, play and a frame scrubber.

```sh
K="$HOME/.codex/skills/kreelux/scripts"
node "$K/three_live.mjs" "EPISODE/04_three" --port 5174 --fps 24   # background; one per episode; the approved FPS; three must be installed there
node "$K/three_look.mjs" http://127.0.0.1:5174 "EPISODE/04_three/qa/look"   # after each live export; same port; playwright installed there too
```

- In the Claude desktop app, open `http://127.0.0.1:5174` in the browser pane (for example `preview_start` with that URL) and bring it forward so the user sees it. Elsewhere, including Codex, give the user the link.
- Label the build so the list reads like the code. Set `group.userData.builder = 'buildDeck()'` on each group a build function makes; repeats such as `Gull_1`…`Gull_5` show as one row `×5`. Set `scene.userData.stage` to `shapes`, `materials`, `light` or `motion` as the step moves on; without it the chips guess from the content. The view follows the stage — CLAY for shapes, MATERIAL for materials, LIGHT after that — until the user picks a view. Clicking a row outlines and frames that part; `›` opens a group.
- **Export as you go, never at the end of a step** (user, 2026-12-18). Export the whole scene built so far, not the new piece alone, to `live/design.glb` as soon as each piece exists: each character as soon as it is loaded or built (reused approved characters too), each costume, location, prop group, camera pass and light pass. Do it before that piece's design views, turnarounds, judging or the next piece. A plan that leaves the live export as its last item is wrong: put an export after each item. Step 5 begins by exporting the Step 4 layout with the first character. Use the usual settings (binary, `onlyVisible: false`, embedded textures). In Step 8 only the coordinator exports, to `live/anim.glb`, after each finished shot block, or after each integrated wave when writers work in parallel. Writers never export or look. Both files are views only, separate from the review takes and the one complete GLB.
- **Look after every live export in Steps 5–8. In Steps 5–7 fix your own glitches before the next piece; in Step 8 fix only what blocks playback** (user, 2026-12-18). Run `three_look.mjs`; it works in any host. Use the same port as the server; if `three_live.mjs` says the port is taken, pick another for both. The first line gives the version and the full path of the served file. Before judging, check that the version went up since your last look and that the path is the file you just exported (`live/design.glb` or `live/anim.glb` in this episode); if not, the export did not land, so fix the export first. The tool prints what changed since the last export of the same file (always compared at frame 1) and the automatic checks, and saves `look.png`: the new or changed parts alone in CLAY from four sides, then in place through the shot cameras that see them at that frame, or wide views. Open the sheet and read the summary. A glitch is anything your code did that you did not mean: what the checks flag (load or console errors, empty textures, non-finite transforms, doubled meshes or instances) and what the sheet shows (a missing, extra, moved or wrongly sized part, wrong facing, floating or sunk, gaps, holes, inside-out faces, flicker from overlaps, or an earlier part changed in the list). In Steps 5–7, fix it, re-export and look again, at most three tries per piece; then log what is left in `qa/review_log.md` and move on. Say in one line what changed and what you fixed.
- Glitches are code mistakes, not taste. Keep story, look and polish notes for the checkpoints and Step 10.
- In Step 8, look at the block's key frames with `--frame`. Fix now only what blocks playback: a load error, a non-finite (NaN) transform, or a part the block's shots need that is missing. These are technical blockers, whichever step built the part. Log everything else, by shot, frame and code, for Step 10, and keep animating: the other checks (empty textures, doubled meshes or instances, console warnings) and what you see (poses, pops, slides, collisions, framing). Reopen a Step 5–7 module only to remove a blocker. Log a repeated finding once. The coordinator fixes a wave's blockers itself before the next wave.
- In Step 9, look and log only. In Step 10, a look after a repair export is part of verifying the current round: record what it finds in the ledger under the round rules, with no extra tries.
- Options: `--focus NAME,...` frames parts by the names the code gave them, `--cams NAME,...` picks shot cameras, `--frame N` picks a frame in motion, counted from 1 at the export's first frame. Export `live/anim.glb` as the whole cut so far from the episode's first frame (`full_start`), so frame N is episode frame `full_start + N - 1`. Names that match nothing are listed as not found. In the Claude desktop app you may also screenshot the pane; `window.__live.issues` and `window.__live.changes` hold the same checks.
- Treat a correction the user types while watching as direction for the current step. In Steps 5–7 apply it before moving on. In Step 8 log it by shot, frame and code and keep animating, unless the user asks for it now. In Step 9 record it as part of the user's assessment. In Step 10 add it to the current round's repair ledger; it does not start a new round. Record each one in `qa/review_log.md`.
- The live view uses simplified studio lighting when the scene has none. The checks catch only mechanical mistakes; passing them does not make a piece right. The live view is no substitute for the design views, Checkpoint 1, the Step 9 movie or any certification.
- Stop the server at the end of Step 10 or when the session ends.

## Build and show the design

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

The staged folder contains a local selector, a subset of the index and only its required PNGs. Serve it alongside the offline Three.js take. For an actor with a single face-UV head material, prepare the chosen states once before playback.

```js
import { prepareFaces } from './faces/popular-faces.mjs'
const resting = head.material
const bank = await prepareFaces(THREE, resting, {
  actor: 'CLYDE', ids: ['popular/nervous', 'popular/epic-face']
})
const reaction = bank.get('popular/nervous', 0)
```

Use a separate bank for each actor. Clyde, June and Grandpa use `CLYDE`, `JUNE` and `GRANDPA`. For new characters pass their own actor ID, skin `color`, and appropriate `freckles` and `glasses` flags. Check hair, brows, cheek marks, glasses and mouth placement in the actor’s actual views.

In Step 8, use `bank.get(id, mouth)` with 0 for the original expression, 1 for small speech and 2 for wide speech. Check `material.userData.expression.mouthOpen` before a silent hold because some originals already have open mouths. Restore the actor’s resting material between reactions. Key changes discretely and record them in the [event sidecar](#event-sidecar). Bake visible changes into the GLB, for example with one shared-geometry head layer per used state and discrete visibility via scale keys on those layers. Keep the actor’s transform on the parent. Verify before, on and after the cue in the exported player, including adjacent cuts and the return to rest. Keep the same frames and textures through the Step 11 handoff. Release the bank only after export and playback are done.

## Checkpoint 1 in Three.js

Use the actual episode range and named `PerspectiveCamera` paths. Animate position and quaternion in JS with the approved move, subject, lens, near and far clipping planes and cut timing. Check coverage through the tightest contacts, reveals and extreme poses. Record focus intent and any effects the GLB cannot carry. Include portable directional or spot keys and appropriate fill lights. glTF drops Three.js shadow flags. Specify the actual light node names and coverage in the take, e.g. `"shadowKeys": ["Sun"], "shadowSpan": 24` for a 24 m region. Keep the settings with the take for motion playback. Mark difficult frames and inspect the exported clip with `--design --views`. Verify the camera actually moves through each shot and `authored_lights` is true. Fallback viewer lights cannot establish cinematic approval. Check shadow direction, grounding, material response, subject separation and readable faces at phone size.

Run the [full camera path check](world-backgrounds.md#check-the-entire-camera-path) on the exported camera animation in the existing design player. Use **Shot camera**. Add the most revealing frames to `marks` for the same review. The saved views cover shot starts and marks. Play the intervening motion too. Keep the far plane beyond the most distant intended geometry throughout each move, including any sky shell, while preserving near detail and depth precision. Check the exported result for missing instances or sudden changes in detail. Export portable geometry for the visible horizon. The player's flat background cannot stand in for distant scenery. For nonportable sky or atmosphere also inspect the matching authored WebGL view.

Show the wide environment, asset crops, signs and three cast angles under the intended lighting. Preserve the passing source, views and hashes. Reuse matching Step 5–6 evidence only if the geometry, view and light still match. Resolve failed checks before Step 8. No Blender stills or new planning session.

## Animate the whole cut

After Checkpoint 1, verify the receipt, complete shot and cue coverage, named JS nodes, camera routes, world state, contacts, timing and rig limits against the saved Three.js source. Save an incremental copy. Run Blender’s native `preexecution` when the finishing file exists in Step 11. Use the [three passes](animation-and-collisions.md#animate-in-three-passes) in the editable Three.js source. Motion comes from one set of controls. Reuse the same keys and controls during transfer.

1. **Support and weight.** Block every shot through the ending. Use the actual dressed proportions. Sample verified Actions and idle once before solving IK. Pin loaded feet and hands in the support’s coordinate space. Drive a held prop from its owner until release. Keep limb lengths fixed. For a cab exit, follow the door arc, handhold, seat lift, first boot on the step, trailing boot over the sill, weight on snow, hand release and settle.
2. **Acting and timing.** Add eye lines, anticipation, reactions, speech, expressions, secondary movement, effects cues and background activity. Keep discrete selectors and state changes on exact frames. Store events that glTF cannot encode in the [event sidecar](#event-sidecar). Show the equivalent visible result in the preview. Never depend on a live browser callback to make exported motion work.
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

Open and check `review/rough-cut.mp4` through the ending. **Show that movie first**, with approved narration and burned draft captions. Then link the silent offline `review.html` for frame stepping, slow motion, cue jumps and orbit inspection. Return to the shot camera to judge framing. Label the simplified materials and lighting. Save the user’s actual assessment in `qa/review_log.md` and wait for it before repairs. Reuse that feedback on resume. Only correct technical problems that prevent a usable first movie. A separate transfer check must never delay this review.

## Repair in Three.js

1. Preserve the Step 9 movie, source, hashes and human response. Review every shot in the player against the Step 8 log, cues and [picture and motion checks](prepreview-audit.md#run-the-gates). Check the editable JS scene for contacts, collisions, movement, framing and timing. Keep the original findings.
2. If repairs are needed, [reserve one grouped round](prepreview-audit.md#scoped-re-audits-and-the-repair-limit) before edits. Correct the JS source, including geometry, rigging, faces, props, camera, world, visibility, effects or timing. Export the revised GLB and inspect the affected shots, dependencies and cuts in Three.js. Check each reported issue against its original frame or interval. Run `measure_short.py` with the episode profile on the Step 9 movie and on each repaired cut: its camera-motion, pop and hold checks catch locked-off spans before the final render (Secrets Are Heavy first showed `camera_moving` 0.916 < 0.95 only at Step 13). Never use Blender to test a repair. Stop at two automated rounds across the entire video, including later regressions.
3. Once the source checks pass, reuse the matching unchanged review package or [capture the complete corrected cut](#show-the-movie-first) once in a fresh directory. Verify playback through the ending with narration and captions. Record the chosen revision in the review log. Keep the original feedback and use it for this handoff without repeating the initial review. Never transfer an unresolved cut.

## Transfer and finish in Blender

Only in Step 11, stage the final verified Three.js cut once. Run the commands from the verified take directory. Generate the reference from that take and supply its matching workprint.

```sh
K="$HOME/.codex/skills/kreelux/scripts"
BLENDER="/Applications/Blender.app/Contents/MacOS/Blender"
node "$K/three_review.mjs" take.json transfer-player.html --reference world.ndjson
"$BLENDER" -b --factory-startup --python-exit-code 1 -P "$K/three_handoff.py" -- \
  stage take.json world.ndjson stage --workprint review/workprint.json
```

`--workprint` is required. It checks the matching movie, take and GLB hashes. If any input is stale, regenerate it from the verified Three.js revision.

1. [Record world transforms](../scripts/three_reference.mjs) from the same Three.js player. Stage imports the GLB into an isolated background file, rounds keys to whole frames, aligns animation strips to absolute frames, assigns camera cuts and checks witnesses and events. It keys `hide_render` wherever a node is scaled to zero, and also `hide_viewport` except on face layers. It adds each declared rotation limit and fails if one changes any frame. It gives each face group one material whose `Face Selector` Value node is driven by a constant-keyed selector on the layers' parent, so the visible layer and image are unchanged. Then it packs, saves and reopens `stage/transfer.blend`. `transfer.json` records the selector bindings for the manifest's `expressions`. Require a matching `stage/transfer.json`. It checks every listed node and camera on every frame, including active vertical FOV. Three.js zooms ride on camera object scale, which Blender's projection ignores, so stage keys each shot camera's `lens` from the effective FOV, 2·atan(tan(yfov/2)·scale), and verify compares that effective FOV (Our Beds Drive Us: every zoom was lost until this check). Limits are 0.1 mm in position, 0.01° in rotation and FOV, and 0.0002 per basis component. Where a Scene Block is hidden for a stretch (its frame list has a gap), export a hold key at each gap edge so the last pose repeats until the frame before it returns: Three.js slerps and Blender lerps quaternions, so a long interpolated gap diverges (Secrets Are Heavy stage r2: up to 7.8°). An incomplete stage is diagnostic only. Investigate the first divergent frame, pivot, axes, action offset or interpolation before using it.
2. **Preserve the performance.** Save the verified import as a fresh finishing file. Reproduce the exported controls, timeline, shot assignments, sidecar events and world state exactly. Keep one motion owner and the authored camera, pose, geometry, visibility, pivots, clothing and face swaps unchanged. Use only faithful import mappings for native audit controls. Never compensate for a mismatch with offsets, retiming, keyframes or constraints in Blender. The only allowed additions are the selectors, hide keys and limits from stage. Apply high-resolution textures, physically based materials, reflections, atmosphere and cinematic lighting. Preserve silhouettes, contacts, landmarks, depth and the direction of light. The camera sees the imported sky dome (camera-only emission), not the Blender world, which only lights and reflects: put clouds on the dome material. Render each shot's last frame without motion blur so a character that jumps across the cut cannot smear, and split renders into runs by the lit shadow key when a shot changes key light. Verify the [full camera path](world-backgrounds.md#check-the-entire-camera-path).
3. **Verify the resulting performance.** [Scaffold the finishing manifest](prepreview-audit.md#scaffold-the-shot-manifest) from the imported file. Reconcile it with the verified Three.js manifest for this revision. Run native `preexecution` before diagnostics. Reopen the saved production scene and compare evaluated native contact markers and camera projections against the source at every frame, including cut boundaries. Check against recorded offsets and approved contact tolerances. Run `verify` on the saved finishing file. It checks the transfer hashes, compares every listed node and camera to `world.ndjson` again and records unmapped controls in the binding evidence.

```sh
"$BLENDER" -b finishing.blend --factory-startup --python-exit-code 1 -P "$K/three_handoff.py" -- \
  verify take.json world.ndjson stage/transfer.json binding.json
```

A matching GLB import alone proves neither native binding nor good motion. Use the actual finishing scene for `source.blend`. Include the editable JS modules, source snapshot, take, GLB, `events.json`, reference, `transfer.json` and `binding.json` in `source.dependencies`. Invalidate affected evidence and rerun `verify` on any change.
4. If transfer, playback or delivery exposes a defect, identify the first affected frame. [Return to Three.js](#repair-in-threejs) for any correction, including export mapping. Keep the same ledger. Invalidate stale evidence and import the newly verified revision into a clean finishing file. Never patch a shot in Blender or transfer every intermediate repair attempt.
5. In Step 11 use the native scene for final technical verification and [strict Blender playback review](prepreview-audit.md#step-11-contact-sheet-and-playback-gate). Keep the cinematic, photorealistic world, props and lighting, original Roblox cast, approved renderer and EEVEE production defaults. Show a synchronized side-by-side for complex or repaired actions at normal speed and one-third speed using matching Three.js and guarded Blender frames. Align the same frame numbers, camera and take. Use clean frames already available, capturing the updated Three.js take if needed. The comparison supplements the full guarded movie and Checkpoint 3. Only the certified Blender revision proceeds through Step 12 to final export.

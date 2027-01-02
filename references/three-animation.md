# Model, direct and animate in Three.js

[Workflow](#choose-the-workflow) · [Setup](#plan-and-measure-once) · [Models](#build-and-show-the-design) · [Checkpoint 1](#checkpoint-1-in-threejs) · [Motion](#animate-the-whole-cut) · [Review](#show-the-movie-first) · [Repairs](#repair-in-threejs) · [Finish](#transfer-and-finish-in-blender)

## Choose the workflow

**Videos without approved plans.** Everything happens in Three.js, also the finish, the checks and the final render: [the Three.js finish](three-finish.md). Don't open Blender. This rule applies to workers, jumps and resumes.

**Already approved videos.** Match milestones by deliverable, preserve completed work, user feedback, approvals and the existing repair ledger. Keep any signed native setup requirements. For a hybrid episode, resume from its matching Three.js source for repairs. Never edit the old Blender baseline to fix a shot. If only a Blender source exists, preserve it and obtain explicit direction before [migrating](production-blueprints.md#apply-revisions).

## Plan and measure once

Use the [reusable Three.js modules](production-fidelity.md#build-from-the-plan) for shorelines, distant terrain, camera fitting, gait and climbs. Carry the delivery preset and frame rate into both manifests.

During the single planning session after Step 3, put the source, review evidence and timing in the existing five plans. In Step 4 record **Three.js from Step 4 to Step 13, no Blender** in the project review log. Each worker follows the same route. Keep one editable project such as `04_three/`.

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
- Inspect the clothed pose extremes. For an over-the-shoulder or rear view, check the actual camera elevation with the head neutral and tilted. Compare the visible scalp between the crown, tied hair and collar to the approved style. Keep intended parts and exposed neck. Check seat and walking clearances, steps, grab points, ownership and occluders. Preserve the complete active Scene Block across views. Use the [world and asset standards](world-backgrounds.md#primary-visual-references) from the first review. Use physically based maps at real scale, reflection detail, a motivated key, fill and contact shadows. Only the motion copy may simplify distant surface detail.
- Save an editable scene and export the visible review geometry, cameras and lights with Three.js `GLTFExporter` and `onlyVisible: false`. Use embedded textures. Stage front, three-quarter, rear, wide and detail views with named perspective cameras where applicable. Use the same take JSON as below. For static design views use one slot per camera with `start=end` for each shot. These are view indices, separate from the approved story timeline. Do not manufacture an animation to review a model.

Run from each new design take directory using fresh paths.

```sh
K="$HOME/.codex/skills/kreelux/scripts"
node "$K/three_review.mjs" design.json design.html --design --views views
```

This accepts a static packed GLB or a single animated clip. It saves a standalone orbit viewer, full-resolution PNGs at shot starts and marked frames, and `views/views.json`. Open and inspect the actual views. At each review link the editable JS, player and relevant WebGL captures, with the revision and any reused asset provenance. Design views cannot count as a full movie or motion transfer.

### Give the water a job

Water in a story lifts, carries, hides or mirrors something. The water table of plan 06 says which. A sea that only lies there looks painted. For a [new video](targets.md#which-videos):

- **It lifts things.** A wave that the story talks about is 0.9 m from trough to crest, a storm wave 1.7 m. The boat, sofa or crate stays in the water: under 5 cm between them, and no water inside. For about a second after something falls in right beside it, more is fine.
- **It answers.** What falls into it raises a mound, then foam that spreads for two seconds.
- **It mirrors.** A wet floor, a pool or calm water beside a person shows that person. Reflections hold only what is in the picture, so keep both in the shot.

```js
import {swell, ride} from './tidal_surface.mjs'   // copy landscape.mjs beside it
import {bakeAction} from './shot_tools.mjs'
const hull = [[.6, -1.2], [.6, .6], [0, 1.2], [-.6, .6], [-.6, -1.2]]   // at the waterline, counterclockwise
const water = swell(THREE, scene, {height: .9, heading: .9, hull, path: t => [.5 * t, 0], hits: [{at: [2.2, .4], t: 3.5}]})
const sample = t => {
  water.update(t)
  ride(THREE, boat, water, t, {length: 2.4, width: 1.2, waterline: .15})   // bow towards +Z
}
const clip = bakeAction(THREE, [boat, ...water.animated], frames, fps, sample)
clip.tracks.push(...water.tracks(frames, fps, sample))   // the shapes of the waves
```

- Without the last line the sea stands still in Blender, because `bakeAction` carries only places, turns and sizes.
- `path` is where the boat goes. The hole for the hull travels along and keeps one direction in a shot. A boat that turns gets a floor above the water and no `hull`.
- A hull longer than about a sixth of a wave lifts off it. The default wave is 18 times as long as it is high.
- The sheet has about 62,000 triangles, each hit about 29,000 more.
- **Keep every morph weight between 0 and 1** in anything you animate this way. Blender 5.2 takes the range from the first key and cuts off later values beyond it without a message.

Without Blender, make the mirror in the episode's own player, and draw the reflection a little wider than the picture so that its edge stays outside. With a planned Blender finish, make it in Step 11, after `apply_relief` and before `configure_scene`:

```python
from surface_effects import mirror_water
mirror_water(material)            # a wet floor, a pool, calm water beside a person
mirror_water(material, 0, .35)    # a swell or rough sea: only ripples that move
scene.eevee.use_overscan, scene.eevee.overscan_size = True, 5   # wide water: draws 5% more all round and trims it
```

Overscan removes the pale strip at the edge of wide water. Switch it off again if the next shot shares the scene. Together the two add 0.1 to 0.4 s a frame. Mark one finished frame for `mirror` and one for `edge`.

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

Use the actual episode range and named `PerspectiveCamera` paths. Animate position and quaternion in JS with the approved move, subject, lens, near and far clipping planes and cut timing. Check coverage through the tightest contacts, reveals and extreme poses. Record focus intent and any effects the GLB cannot carry. Include portable directional or spot keys and appropriate fill lights. glTF drops Three.js shadow flags. Specify the actual light node names and coverage in the take, e.g. `"shadowKeys": ["Sun"], "shadowSpan": 24` for a 24 m region. Keep the settings with the take for motion playback. Mark difficult frames and inspect the exported clip with `--design --views`. For new work set the top-level `profile` in the take and manifest to `continuous` for Shorts or `long` for chapters. Use one animated route through each scene and reframe on the move. Omit insert rows. Only for approved [hybrid](hybrid-camera.md) edits use `hybridShots` to split the tracking path at planned inserts, with a distinct camera and route for each segment. Check the sampled tracking path from cut to cut, including between cues. Keep `locked` false or omitted. Actor movement and camera shake do not count as a camera move. Only a deliberately stationary hybrid insert or film shot uses [`"locked": true`](film-camera.md#build-it). Verify `authored_lights` is true. Fallback viewer lights cannot establish cinematic approval. Check shadow direction, grounding, material response, subject separation and readable faces at phone size.

**Test the key actions small.** Look at the climax action, the last joke and every action that teaches a rule on its cue frame at 270 × 480. If someone who has not read the script cannot name the action, reframe it now. On My Family Has Never Played three such actions were too small here, and two rounds of repairs could not fully fix them. Compare each rule-teaching prop with what is right behind it too, and again after any change of season, weather or theme: a white fence vanished once the ground was snow.

Run the [full camera path check](world-backgrounds.md#check-the-entire-camera-path) on the exported camera animation in the existing design player. Use **Shot camera**. Add the most revealing frames to `marks` for the same review. The saved views cover shot starts and marks. Play the intervening motion too. Keep the far plane beyond the most distant intended geometry throughout each move, including any sky shell, while preserving near detail and depth precision. Check the exported result for missing instances or sudden changes in detail. Export portable geometry for the visible horizon. The player's flat background cannot stand in for distant scenery. For nonportable sky or atmosphere also inspect the matching authored WebGL view.

**Count the world.** For a [new video](targets.md#which-videos) run the world scan as soon as the take has its camera paths. It needs neither a browser nor Blender and takes under a minute:

```sh
uv run "$HOME/.codex/skills/kreelux/scripts/world_scan.py" take.json --json EPISODE/qa/world_scan.json
```

Twice a second it counts the houses, trees, boats and rocks in the picture by their [names](world-backgrounds.md#names-that-can-be-counted) and measures how far we see. It says which view is the fullest. Fill what is missing now, because every later step looks at the same world. Then try the marked spots of plan 07 on the saved views with [`frame_checks.py`](rendering-effects.md#mark-test-frames). The finished stills in Step 11 decide.

Show the wide environment, asset crops, signs and three cast angles under the intended lighting. Show the film’s first frame too, and say what the audience sees first. Dad Dives Into Lava opened on a close-up, and the opening was rebuilt after the full movie because the user expected the whole volcano. Preserve the passing source, views and hashes. Reuse matching Step 5–6 evidence only if the geometry, view and light still match. Resolve failed checks before Step 8. No Blender stills or new planning session.

## Animate the whole cut

Use the [R6 catalog](r6-catalog.md) and [local transition checks](r6-motion.md#read-the-statuses) for compatible rigs. Accumulate travel across cycles. Solve scene contacts and facial acting separately. Preserve the existing full-cut schedule.

After Checkpoint 1, verify the receipt, complete shot and cue coverage, named JS nodes, camera routes, world state, contacts, timing and rig limits against the saved Three.js source. Save an incremental copy. Use the [three passes](animation-and-collisions.md#animate-in-three-passes) in the editable Three.js source. Motion comes from one set of controls. Reuse the same keys and controls during transfer.

1. **Support and weight.** Block every shot through the ending. Use the actual dressed proportions. Sample verified Actions and idle once before solving IK. Pin loaded feet and hands in the support’s coordinate space. Drive a held prop from its owner until release. Keep limb lengths fixed. For a cab exit, follow the door arc, handhold, seat lift, first boot on the step, trailing boot over the sill, weight on snow, hand release and settle.
2. **Acting and timing.** Fix one turning side for a look at something straight behind an actor, and bring each arm solver in on its own ramp, or the body turns in one frame. List any chest, head or root that turns more than about 20° between two frames of a shot. Add eye lines, anticipation, reactions, speech, expressions, secondary movement, effects cues and background activity. Keep discrete selectors and state changes on exact frames. Store events that glTF cannot encode in the [event sidecar](#event-sidecar). Show the equivalent visible result in the preview. Never depend on a live browser callback to make exported motion work. The GLB also drops cloth bent by code and changes in lamp strength. Export bent cloth as morph targets. Fade a lamp by moving only its light away from the set, never the visible lamp or the shadow key. Make splashes alpha-cut, because see-through spray vanished against a lake. Compare every payoff frame live and exported: the blanket lumps that set up the last joke were missing from the first movie (We Woke Up in Steal An Egg).
3. **Camera and export.** Check the shot camera, framing, contact points, penetrations, body reach and support-relative drift on either side of transfers and cuts. Use the same measured geometry and limits as the approved design. Log issues once by shot, frame and code. Continue through the ending. A playable story takes priority over polishing a fragment.

**Check walk direction during blocking.** For each forward stride, compare the rig’s authored pelvis forward axis with its local direction of travel over the planted support. Project both into the support plane in the same coordinate space. Ignore stationary holds and separate turns. Check a sustained angle in the shot camera, even with grounded feet. Let the chest and gaze address a side target while the hips follow the path. Preserve planned sidesteps and backward steps.

**Decision check.** For a forward walk on a straight 204° path, hips held at 150° warrant a second look. Hips at 204° with the head turned to 150° pass the direction check. With no displacement there is no travel angle. For an intentional sidestep, judge the lateral foot plants against the plan.

Use metres and one axis conversion. For Blender Z-up coordinates under a Three.js group, rotate that group by −π/2 around X once. Native Three.js Y-up data needs no extra rotation. Use unique stable node names, unit scale on controls, positive transforms and perspective cameras. Use a separate named camera for a lens change at a cut. Bake camera constraints to transforms. Keep perspective, aspect and film gate consistent, with no unrepresented lens shifts.

Evaluate the authored pose at each inclusive frame `f`. Sample local position and normalized quaternion into `VectorKeyframeTrack` and `QuaternionKeyframeTrack` at `(f - start) / fps` seconds. Keep quaternion signs continuous. Bake constraints, parenting changes and procedural motion into a stable hierarchy. Use discrete keys for switches. Finish with one `AnimationClip` and export via `GLTFExporter.parseAsync(scene, {binary: true, trs: true, onlyVisible: false, animations: [clip]})` with embedded buffers and images. Hide switched objects with scale keys, never `visible = false`. Use a local browser for textured export when Node lacks canvas APIs. Include both time zero and the last held frame. A 3,600-frame movie has 3,600 samples and its last key is at 3,599 / FPS. Preserve JS source, input snapshots and the builder command.

Save `take.json` beside the GLB. Derive `shots` from the whole approved manifest in order. Example values below illustrate one short continuous movement test. The Three.js reviewer checks the camera and its parents for translation or rotation during the assigned frames on standard baked tracks. Check actual movement and timing in the full playback and final profile measurements. Use the episode’s actual limits and full roster. List named object nodes in `controls`, including each critical root, limb endpoint, grip target, prop and moving support. For every bone of a skinned rig, export a named object marker as a child of that bone and list it with the rig object. List every face, wardrobe and other switched layer. Stage fails on a missing witness or a bone name. Cameras are included automatically. Use `marks` for the planned contacts and payoffs. `faces` lists each actor's face layers with resting first, all under one parent. `limits` copies the manifest's Blocky limit roles per actor root. Both are required when the cast has them.

```json
{
  "title": "Cab exit", "glb": "motion.glb", "profile": "continuous",
  "start": 1, "end": 72, "fps": 24, "width": 1080, "height": 1920,
  "shots": [
    {"id":"S01","start":1,"end":72,"camera":"CabToGround"}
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

Open and check `review/rough-cut.mp4` through the ending. **Show that movie first**, with approved narration and burned draft captions. Then link the silent offline `review.html` for frame stepping, slow motion, cue jumps and orbit inspection. Return to the shot camera to judge framing. Before a planned Blender finish, label the simplified materials and lighting. Record the [delegated full-cut review](goal-review.md#make-each-decision) in `qa/review_log.md` before repairs. In interactive runs or at a reserved checkpoint, wait for and record the actual user assessment instead. Reuse that feedback on resume. Only correct technical problems that prevent a usable first movie. A separate transfer check must never delay this review.

**See if the picture ever stops.** Measure the movie before anyone repairs it, with the profile of the episode:

```sh
uv run "$K/measure_short.py" review/rough-cut.mp4 --words EPISODE/03_audio/take-words.json \
  --profile continuous --preview --out EPISODE/qa/preview-measure.json
```

`--preview` leaves out the sound and caption checks. For a new video it finds stretches in which the camera and everybody stand still, too many or too long pauses and a film that goes on after its last word. Give the one hold that plan 08 names in seconds, `--hold 61.0-62.5`. A hold that has no row there stops the work. Run the world scan again on this take too. Each miss joins the repair list, or gets its [reason](targets.md#target-stop-line-and-reason).

**Find words on faces.** Captions over a face are Kreelux's most repeated mistake, recorded in three films. On My Family Has Never Played it was noticed only after the final render. After showing the movie, record the motion once and list them from the take's own numbers. The list takes under a minute:

```sh
node "$K/three_review.mjs" take.json transfer-player.html --reference world.ndjson
uv run "$K/caption_faces.py" take.json review/rough-cut.mp4.captions.json
```

Look at every frame it names. Fix real ones in Step 10 by reframing, or give that span its own lane with [`--protect`](production-fidelity.md#build-from-the-plan) in the final burn. There the `shot` label in the boxes may name any span, so the lane can change inside a shot, at the start of a sentence. Name the moved words and their times in the Step 13 question. Run the list again on `final.mp4.captions.json` after the final burn.

### Compare at native resolution

For a quality comparison, render the same take at its authored delivery dimensions. A 1080 × 1920 Short needs a 1080 × 1920 drawing buffer. Resizing a quarter-size movie or the HTML viewport cannot recover detail. Keep comparison files separate from the Step 9 movie, capture and transfer reference.

```sh
K="$HOME/.codex/skills/kreelux/scripts"
node "$K/three_review.mjs" take.json native.html --frames native-frames --native
```

This command captures the plain GLB and records `raster` in `native-frames/capture.json`. For an episode with custom lighting, run the equivalent native capture through its own player. Keep its materials, cues and [Minecraft film pass](minecraft-lighting.md#film-quality-in-threejs) in both the interactive draw and the PNG draw. Carry `cut.focus` into the lighting call. Check actual PNG dimensions and source hashes. The Step 9 assembler still expects quarter-size frames.

Match the GLB revision, absolute frames, fps, camera, lens and time of day. Compare the same overlays and export color space. Inspect faces, fine props, moving shadow edges and distant scenery at 100% and in motion. Label each renderer and any differences in lighting or finishing. Use representative shots for a spot check and verify decoded frame count and duration for a full movie comparison.

## Repair in Three.js

1. Preserve the Step 9 movie, source, hashes and review decision. Review every shot in the player against the Step 8 log, cues and [picture and motion checks](prepreview-audit.md#run-the-gates). Check the editable JS scene for contacts, collisions, movement, framing and timing. Keep the original findings.
2. If repairs are needed, [reserve one grouped round](prepreview-audit.md#scoped-re-audits-and-the-repair-limit) before edits. Within that round prioritize incorrect volumes, silhouettes, framing and water motion before cosmetic changes. Recheck the same measured cues after the grouped edits. Correct the JS source, including geometry, rigging, faces, props, camera, world, visibility, effects or timing. Export the revised GLB and inspect the affected shots, dependencies and cuts in Three.js. Check each reported issue against its original frame or interval. A reviewer's finding is evidence, but the suggested fix is not: before the full capture look through the shot camera at the start, middle and end of each edited span, and check that everyone who speaks or acts is still in the picture. Step through all the other lines spoken in that shot too: the hands and props they name must still be in frame, and the light must not jump. On We Woke Up in Steal An Egg half of the visible faults in round two came from round-one repairs. Run `measure_short.py --preview` with the episode profile on the Step 9 movie and on each repaired cut: its camera-motion, stop, pop and hold checks catch camera and pace mistakes before the final render (Secrets Are Heavy first showed `camera_moving` 0.916 < 0.95 only at Step 13). Repeat the world scan after a change to the world or a camera. Never use Blender to test a repair. [Repair only what a viewer can see](finish-line.md#sort-what-was-found). Stop at two automated rounds across the entire video, including later regressions.
3. Once the source checks pass, reuse the matching unchanged review package or [capture the complete corrected cut](#show-the-movie-first) once in a fresh directory. Verify playback through the ending with narration and captions. Record the chosen revision in the review log. Keep the original feedback and use it for this handoff without repeating the initial review. Never transfer a cut with a visible problem that is neither fixed nor [accepted under the review policy](finish-line.md#after-round-two-ask-once).

## Transfer and finish in Blender

Only for an episode whose approved plans name a Blender finish. Every other video uses [the Three.js finish](three-finish.md).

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
2. **Preserve the performance.** Save the verified import as a fresh finishing file. Reproduce the exported controls, timeline, shot assignments, sidecar events and world state exactly. Keep one motion owner and the authored camera, pose, geometry, visibility, pivots, clothing and face swaps unchanged. Use only faithful import mappings for native audit controls. Never compensate for a mismatch with offsets, retiming, keyframes or constraints in Blender. Stage owns the selectors, hide keys and limits. [Finishing](rendering-effects.md#blender-finish) may add static reflection probes and change surface and lighting settings on existing geometry. Apply high-resolution textures, physically based materials, reflections, atmosphere and cinematic lighting. Preserve silhouettes, contacts, landmarks, depth and the direction of light. When an imported sky dome is present, retain its camera-only emission and clouds. Use the world for lighting and reflections. Only show the HDRI background where it was staged as the visible sky. Render each shot's last frame without motion blur so a character that jumps across the cut cannot smear, and split renders into runs by the lit shadow key when a shot changes key light. Verify the [full camera path](world-backgrounds.md#check-the-entire-camera-path).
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
- Use the [soft key setting](rendering-effects.md#blender-finish) for soft daylight shadows. Keep `angle` at 0 on hard keys. A nonzero angle without jitter can lose part of a shadow (My Family Has Never Played, 2026-12-24). A shadow that blinks the same way in every render is this fault, and a redraw does not cure it.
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

# Animation and collision workflow

**New episodes are made in [Three.js](three-animation.md) from start to [finish](three-finish.md).** Apply the motion rules, numeric limits and physical tests there. Blender APIs, helper names and NLA examples describe how to verify the final import or interpret historical native plans. Author all repairs in Three.js.

**Native phase only.** Load `blender-director`, `rigging`, and `animation` from the installed Blender Skills pack. Use `collision-proxy` for collider setup and `physics-sim` only for genuine free fall, tumbles, or unscripted impacts. Limit Blender operations to faithful import, photorealistic finishing, rendering and verification. Confirm the bridge exposes the active scene; if it does not, report the blocker. [Blender Skills MCP setup](https://github.com/arjun988/blender-skills/blob/904f095d8f36a6e72adaebb08d07f884a074743d/docs/BLENDER_MCP_SETUP.md)

**Native phase only.** Import the helpers from the skill's `scripts/` folder: [apply_verified_action.py](../scripts/apply_verified_action.py), [motion_helpers.py](../scripts/motion_helpers.py), and [camera_moves.py](../scripts/camera_moves.py). Every threshold below is per second and uses the scene FPS. Raster, FPS, runtime, and shot targets come from the [settings table](story-and-voice.md#reference-channel-and-settings).

## Verify the approved shots before animation

Begin Step 8 in execution mode after Checkpoint 1 passes. Use the [verified blueprint](production-blueprints.md#execute-and-hand-off) and actual scene measurements. Keep the full-cut handoff. Apply native checks when the finishing scene exists.

1. Check the saved Three.js graph, actors, controls, joints, constraints, camera paths, units, FPS, shot coverage, support surfaces and obstacles. Resolve actual names and bounds from the scene. In a Blender-only episode query the active scene and layer.
2. Check each approved shot against the narration, word timestamps and scene. Verify its spoken cue, actor, set and props, timed motion, camera move, sound, first readable frame, contact witness, and starting, changing, and ending expressions. Mark where Clyde's goal, decisive action, and outcome read.
3. Verify the complete cue and shot mapping before animating. Back up the editable source and relative dependencies. Keep geometry, materials, rest transforms and bindings intact. Run native `preexecution` only for existing approved Blender plans, as scheduled.

## Validate the rig and action templates

Use one body hierarchy per actor. Verify the dressed rig at the actual reach, turn, seated and stride extremes it needs. Inspect the evaluated shoulder, hip, knee or rigid pivot, ankle, wrist and attachment seams that exist on this rig. The body, shoes, clothing and accessories must follow the same joints or sockets through those poses. Keep approved proportions and articulation. A rigid Blocky leg pivots at its real joint. Never add a fake bend, key a trouser or boot independently to disguise a gap, or bake a detached copy over the original.

Give each keyed channel and interval one authoritative Action or control. Inspect inherited NLA strips, drivers and constraints before writing keys. Record which shot script owns a shared move and its entry and exit states. Other shot groups consume that motion. Preserve deliberate additive idle and contact layers. Rebuild an edited interval from its clean source with the same boundary transforms, avoiding accumulated offsets or duplicate keys on resume.

- Bind and measure six Blocky limits on the working rig with named local `LIMIT_ROTATION` constraints on the controls the chosen Actions key: torso bend, hip crouch, both shoulder swings, and both leg lifts. The stock walk keys leg IK, not FK swings. Check both bounds and combined extremes with the outfit on, and tighten any bound that pierces or folds a mesh. Check collars and hoods as the head turns.
- For a crouch, kneel, floor tap, or pickup, declare the verified template Action, its slot, floor surface, hand witness, and leg and shoe keep-out meshes. The hand path stays outside the keep-out bounds and reaches the surface in the contact frames.
- Put replacements and habitual clothing on identifiable meshes. Record the original’s last visible frame and the replacement’s first. Only one alternative per wardrobe slot renders on any frame.

## Reuse and save Actions

For Three.js R6 shots, check the [named catalog](r6-catalog.md) and [motion guide](r6-motion.md) alongside the vault index. Match the exact actor, contacts, control spaces and planned timing. Screen the incoming and outgoing transitions. The native Blender starter Actions, constraints and NLA examples below apply to legacy inspection and verification only. Never author new episode motion in Blender.

- During integrated planning after Step 3, read `Roblox Second Brain/raw/animations/Kreelux/Kreelux Animation Index.md`. Match the movement to the rig, controls, duration, and contacts, and record the chosen Action and frame range in the shot plan. During Step 8, verify those choices against the actual rig and contacts, then apply them. The [starter library](../assets/Animations.blend) has `Walk_Clean`, `Climb_Stairs`, `Turn_InPlace`, `Sit_Bench`, `Counter_Handoff`, `Eat_Scoop`, `Talk_Gesture`, `Skate_Glide`, `Fall_Hold`, `Flail`, `Cheer`, `Crawl`, and the `Idle_Breathe` layer. Every body Action keys `Fancy Feet` on, whatever the rig's default; on a rig without it the applier skips that curve and says so. Key new motion only for beats the library cannot cover.
- **Stepped stop-motion Actions are style experiments.** Never retime a CONSTANT or on-twos Action into a production scene. The applier refuses them.
- **Self-clearance.** `tests/test_verified_actions.py` fails a starter Action when, on any frame on the stock rig, non-adjacent parts overlap, a limb sits inside the torso or head, or a sole sinks below the floor (not `Climb_Stairs`), by over 1 mm. No clip is allowlisted. It also audits each in place, 6 cycles at 24, 30 and 60 fps, on a floor unless it travels, and any audit fail fails it. Gate new library Actions the same way.
- Apply library motion with `apply_verified_action(rig, "Walk_Clean", frame_start=F, fps=60, repeat=4)`, using the shot's frame and approved FPS. It appends a local copy, checks the slot and curves, and places an NLA strip. For vault Actions pass `library=` and, when the Action lacks FPS metadata, `source_fps=` from the index.
  - It refuses Actions that key the armature object's location, rotation, scale, or `delta_*`, which replace the shot placement and crab-slide; travel uses `travel_root` on the placement pivot. Object custom properties such as face selectors apply.
  - Strips hold their last pose (`extrapolation="HOLD_FORWARD"`, the default). Pass `"NOTHING"` only when a later strip or key covers the tail; an uncovered tail snaps to rest and fails `REST_POSE`.
  - `blend_out > 0` raises unless you pass `successor=True` for a following strip or pose. Locomotion uses `blend_in=0`.
  - Order: body Actions in shot order, then `apply_idle`, then the IK helpers, then the audit. A held strip raises when another unmuted strip on the same channels runs past its end, and while an active Action keys the same channels; stash that Action in NLA first. The guard ignores COMBINE and ADD layers, and a body Action applied after the idle goes below it.
  - `repeat > 1` makes the loop seams cycle-aware, so a closed cycle keeps its speed across each seam.
  - Chain a fall as `Flail` (`blend_in` 0.5 s), then `Fall_Hold` from any `Flail` frame (`blend_in` ≥ 0.5 s; shorter pops), its held lying pose (`allow_holds`, never `apply_idle`), then `Crawl`. `Skate_Glide` and `Crawl` move the pivot with `travel_root` at `cycle_speed`; declare them with `allow_glides`. Before an older Action, end a story strip with `"NOTHING"` or a blend-out, or its `IkFeet` rotation leaks.
- Face the story target with `aim_forward_y(root, target, frame=…)` on the shot pivot. It turns the pivot's local `+Y` by the shortest turn on the ground plane. `Turn_InPlace` supplies a planted, knee-bent look-and-return: chest 30°, head 48°, pelvis 10°. Arm Actions ease short of full reach.
- Fit poses to the real geometry. Match seat, counter, and tread heights, the scoop grip on the actual prop, and the fitted costume and neighbors.
- Save new reusable motion only after it passes review. Add its Action datablocks to the vault `Animations.blend`, keyed BEZIER with AUTO_CLAMPED handles at the production FPS, CONSTANT only on face selectors and IK/FK switches. Close loops at their endpoints. Library Actions never key the armature object's transforms. In the index, record the name, rig, frame range, native FPS, motion, and whether it loops or travels. Fix or retire any index entry that breaks these rules.

## Locomotion, contacts, and rotations

One rule each:

- **Body motion** is BEZIER at the scene FPS. **Legs** stay on IK during locomotion. **Planted-foot drift** stays at 2 mm or less. `Walk_Clean` and `Climb_Stairs` meet it. The climb's eased step clears treads built from its metadata by 19 mm only when they line up with its plants; review it on screen.
- **Constraints only pin contacts.** Motion comes from Actions and root travel, never from constraints or computed world offsets.

Where the story calls for it, travel without planted feet: glide, slide, fall, crawl, or ride, by root translation with the feet posed for it. The shot plan names each story glide by rig and frames; pass it as `--allow-glide START-END:RIG_REGEX` or `FOOT_SLIDE` fails it. When feet must walk on screen:

- **No glides between marks.** Use `Turn_InPlace` or a shuffle for moves under 0.3 m, and `Walk_Clean` with root travel for longer moves.
- **Match the root to the cycle.** Start on a contact pose. `cycle_speed(strip, rig_scale)` returns the speed in m/s from `kreelux_cycle_travel_y`, the strip scale, and the FPS. Pass the fitted rig's scale. `travel_root(pivot, f0, f1, start, end)` keys constant-speed LINEAR travel; set the distance to speed × seconds. Keep `ease_frames=0` under a cycle. Ramp speed only with dedicated start and stop Actions, or start and stop off screen or at a cut.
- **Pin a contact the cycle does not hold**, such as a stop or a reach: `pin_bone_world(rig, "IkFeet.L", f0, f1)`. It keys its own top NLA track over exactly that range and raises above 0.5 mm. Pin after the Actions it overrides. Stash an active Action that keys that bone's location first.
- **Uneven floors and stairs.** `support_height(xy, supports, from_z=…)` returns the support's top under a point. Build stair treads from the stair Action's cycle metadata, not hand-keyed feet.
- **Staging keys never leak into a cut.** Put a placement or yaw key for the next shot on the cut frame, with a CONSTANT hold or a duplicate key on cut − 1. `CUT_LEAK` fails the drift.
- **IK/FK switches.** Switch only at a cut, or key the limb's `IK/FK Switch` (1 on the switch frame, 0 where it returns to FK) and then call `match_ik_to_fk(rig, "Arm.R", frame)` (`Arm.L/R`, `Leg.L/R`). It keys the IK control and pole onto the evaluated FK pose up to the next FK switch or cut, and raises if the hand or foot still moves 2 mm.
- **IK reach.** `place_ik_target(rig, limb, point, frame)` clamps the target to 95% of chain length. It refuses a target within 12° of the shoulder-to-pole line or 30% of the chain from the shoulder, or a straight move from the previous key through either zone. The stock arm pole sits 0.78 chain beside `IkArm`, so restage a sideways reach toward it. Both IK helpers refuse an NLA-animated control (`match_ik_to_fk` also its pole); switch at a cut or bake the strip into the active Action. Each arm key logs its frame in `kreelux_ik_keyed`; `apply_idle` refuses a span holding one.

**Rotations.** Key every rotation through `key_rotation(owner, frame, rotation)` and headings through `key_yaw(pivot, frame, degrees)`. They keep Euler and quaternion continuity. Repair imported keys with `unwrap_rotation_keys(owner)`.

**Props use custody.** `attach_prop(prop, rig, "Hand.R", frame)` hands the prop to a bone, and `release_prop(prop, frame, support=table)` gives it to a support, or to the world without `support`. Each keeps the world transform, gives the prop one owner at a time, and raises on a jump of 2 mm or more.

**Faces.** Face and talk selectors are CONSTANT. Any other interpolation blanks the face between decals and fails `FACE_SELECTOR_INTERP`.

**Background actors and idles.** Give at most two or three background actors bespoke motion per take. Build large crowds from instances varied by color, hat, and number. Give every visible Blocky rig `apply_idle(rig, f0, f1)`: `Idle_Breathe` on Head and Uppertorso (3 s loop; shoulders follow the chest), a COMBINE strip on its own top NLA track covering exactly the span, faded over up to 0.5 s. Its phase comes from the rig name; `strength=` scales it. It refuses a rig whose active Action keys Head or Uppertorso rotation; stash that Action first. Other rigs loop a vault idle at an offset phase.

## Timing card and beat recipes

Frames at 24 fps; scale by FPS ÷ 24.

| Beat | Timing |
| --- | --- |
| Fall | Tip over 3–7 frames, then hold the flat pose at least 4 frames with no rebound. Spray and the impact sound land on the contact frame. Loose pieces settle. |
| Worry before a fall | Worried face 2–3 frames before the tip. |
| Emoting face | Change expression on the reaction beat and hold while calm. Time [mouth shapes](talking-faces.md) to the visible speaker’s sounds and close the lips during pauses. |
| Gesture | One sweep with a hold, on its word: a wave is about 7 frames out, 3–4 held, 6 back. |
| Overlap | Arms trail the body by 1–2 frames. |
| Any pose | Nobody we look at keeps one pose for over 2.5 s. Shift the weight, turn the head, move a hand or react. |

- **Walk to a mark.** `Walk_Clean` with `repeat=`, root travel at `cycle_speed`, then `Turn_InPlace` toward the partner.
- **Climb.** `Climb_Stairs` on treads built from its metadata and lined up with its plants.
- **Sit.** `Sit_Bench`. The seat holds through `kreelux_sit_hold_start`–`kreelux_sit_hold_end`.
- **Hand over or pay.** `Counter_Handoff`. Call `attach_prop` at `kreelux_parcel_grip_local` and `release_prop` at `kreelux_parcel_release_local`, converted to scene frames through the strip start and scale.
- **Eat.** `Eat_Scoop`: the right hand holds beside the face, elbow bent, through `kreelux_eat_hold_start`–`kreelux_eat_hold_end`; stage the spoon to reach the mouth from there.
- **Talk.** `Talk_Gesture` with CONSTANT face swaps on the words.
- **Pick up.** The rig's verified crouch template, then `attach_prop` on the grip frame.

## Move the camera in every shot

**Use the SensBlox continuous long take by default.** Keep one smooth path through each scene. Anticipate who reacts next, ease toward the face as the expression changes and widen again while the action continues. Keep the approach, contact and release in view. Use [hybrid inserts](hybrid-camera.md) or [film framing](film-camera.md) only for a requested or previously approved alternate edit. Ocean and fast-cut follow their own timing.

**Never let the picture stop.** This holds for every style. In a shot or stretch over 2 s plan a main move and a second one, and start the second before the first ends: another person, an animal, cloth, water or the camera. Write both in plan 08. In a new video the camera and everything on screen may rest together for 0.5 s at most, except in one hold that the plan names. [Measure it on the moving preview](three-animation.md#show-the-movie-first), before Blender. Move the camera slowly, 3 to 7% of the picture's height a second outside a planned fast move, and show one thing at a time, so that faces and signs stay readable.

The camera supplies most of the motion. Build each camera and its paths in Three.js from the Step 7 source, then sample at the locked FPS. Reuse the approved paths at import. For legacy native camera authoring only, use [camera_moves.py](../scripts/camera_moves.py). It keys location, rotation, and lens on every frame with LINEAR keys, keeps motion outside the range, turns depth of field off (call `set_focus` after the last move), and adds no shake.

- **Push in by default** with `push_in(camera, f0, f1, targets)`. Use `pull_back` for scale, and `orbit`, `crane`, or `follow` to carry a long take past things as the narration names them.
- **Long takes.** `path_ride(camera, f0, f1, waypoints, intensity=…)` flies one take through waypoints, its speed following the intensity curve. It refuses an aim that meets the eye, or a turn over 1,800°/s.
- **Roll only on impacts and falls** with `roll_kick`. A 4° kick needs `frames` of at least 0.3 s × FPS (8 at 24 fps) to stay under the audit's 900 deg/s² camera limit.
- **Whips.** `whip` pans 3–4 frames into or out of a cut. Its acceleration fails `CAMERA_JERK` by design, so the Step 11 motion check blocks it. Raise that with the user before keying one.
- **Key cut to cut.** Easing defaults to linear because the camera is still moving at each cut. A move that ends inside a shot meets the kept motion with a jump; put a cut there or key the gap. `camera_report(camera, f0, f1)` shows the jump and gives `moving_fraction`, which should reach 0.95 for a continuous Short. The [long-form](long-form.md) target is 0.70 across the video.
- **Keep contacts and reactions in the take.** Move the camera to recover a missed gesture. Cut only for a change of place, story time or height, on the first syllable of a new sentence.
- **No hidden cuts.** Each planned transition gets its own camera and timeline marker. Never switch a camera's constraint, lens, or focus with CONSTANT keys inside a shot.
- **Time-lapse ellipses** need a visible device: a foreground wipe across the lens, or a change of angle or shot size.
- **Favor wides with crowds in camera** over close-ups.
- The moves refuse parented, constrained, quaternion, and NLA-driven cameras. Bake or mute first.

## Check what changes on screen

Use the existing camera probes and contact sheets at the setup, action and result. Start with the hardest beat while blocking, then repeat on the animated take with the actual caption words. Play at normal speed in the phone crop. State what a viewer can identify before relying on the narration.

- **Movement.** Compare the subject against a visible landmark. A camera descending with a falling character can erase the drop. Ease the follow or move across the action so the subject passes a recognizable edge. Keep the approved camera profile. For a slip or release, follow a distinct mark on the moving prop past the hand, then show separation or the stop.
- **Interaction.** Keep the target, contact point and result readable through the action. Check the source and end of a spray, the crossing of a rim or the closing of a grip. Watch thin items for a misleading silhouette, detached ends, clipping and tangencies with faces. Inspect actual caption overlap on the face, target and hand, including the two-frame default lead. The default baseline is 70.9% down the image. Restage the sightline if the word hides the action. When someone appears or vanishes inside a shot without a planned magic effect, look at the frames just before and after the switch. If any part of them can be seen on either, make the switch while the whole picture is black, have them come from or go behind something, or move the switch to the cut. Three such pops reached the first movie of We Woke Up in Steal An Egg.
- **Reaction.** Count the visible responders on the spoken cue. When the line says a number, count those things on the shot camera's frames while it is spoken: all of them must be in frame, separate and readable. Counting jokes failed four times on We Woke Up in Steal An Egg. Check faces, gesture direction and timing against the plan. End outdated crowd loops when the mood changes. Check the adjoining cut and the next appearance of a moved shared asset, including views through windows and reflections.

When tracking could hide an action, call `action_trace(scene, camera, subject, reference, frames, view_layer=layer)` from [frame_camera.py](../scripts/frame_camera.py) on increasing frames inside one shot. Pass evaluated targets via their original Blender objects or attached witness empties. Inspect `samples`, `subject_delta` and `relative_delta` in fractions of the frame, positive right and down. For example, a stationary screen position during a planned drop calls for checking what the fixed landmark shows. Inspect `outside` frames for cropping. These are projected origins. Keep the visibility rays and rendered playback checks for occlusion, silhouette and captions.

## Build the collision system

- **Kinematic contacts are the default.** Create or reuse `COLLIDERS` with `hide_render = True` and `display_type = 'WIRE'`. Align proxies to evaluated geometry and check fitted meshes with BVH at tight clearances.
- **Rig guards.** Shot-only `FLOOR` constraints on root and foot IK controls keep them above the floor proxy. Keep root capsules at least the sum of their radii plus `0.05 m` apart.
- **Attachments** use the custody helpers above.

### Opt in to rigid-body simulation for genuine dynamics

Use Bullet with a 20-substep Rigid Body World only for physics-driven motion such as dropped coins, free-falling props, or an uncontrolled tumble. Scope it to the interacting objects.

- Use `PASSIVE` `BOX` proxies for flat walls and floors, and `MESH` with `mesh_source = 'FINAL'` for a required concave surface.
- A driving actor gets an `ACTIVE` kinematic `CAPSULE` parented to the root or pelvis, plus limb proxies for close contact.
- Use `CONVEX_HULL` for tumbling objects and `BOX` for crates, with friction `0.5`–`0.8`, a `0.02 m` margin, `substeps_per_frame = 20`, and `solver_iterations = 20`. Bake or replay from the cache start after changes.

## Animate in three passes

Work across **the whole episode in each pass**. Handle a continuous take as one timeline with cue windows. On resume, keep proven work and complete missing coverage first.

1. **Block the full story from contacts.** Mark supports, grips, hinge paths, clearances and release times first. Block Start, Anticipation, Apex, Impact and Settle through the ending. Build root and hip travel from reachable plants and the space available to the dressed body. Use verified movement curves. Include one idle pass per visible Blocky rig before IK, then solve limbs and pin contacts. Reuse sampled motion and idle data where available. Use support-local targets on moving carriers, world pins on stationary supports. Keep the loaded foot fixed until weight transfers. Match pose, support, ownership and travel direction through cuts. Once the whole cut is blocked, [sample the moving scene](#sample-the-moving-scene) once for risks.
2. **Timing, weight and performance.** Use the timing card at the approved FPS. Shape anticipation, balance shifts, arcs, grips and releases. Add the character's gaze, reaction, expressions, speech, secondary motion, prop response and background action. Preserve the contact keys and approved cue times. Check movement through the intervals, including frames between poses.
3. **Moving camera and handoff.** Follow each actual animated subject through the planned camera move. Check face, action, contact and outcome against a landmark, including the tightest view, cut boundaries and caption space. Reuse earlier samples where nothing moved. Sample changed paths and newly visible risks. Log findings and proceed to the whole movie. Do not turn these passes into repeated test renders.

**Example · Leaving a vehicle.** Mark the seat, handhold, door sweep, running board and ground. Block a turn toward the opening, transfer weight off the seat onto the first planted boot, clear the sill with the trailing leg, then release the hand after balance returns. Fit the hips and torso through the opening using the actual rig limits. Check the seat against the thigh and coat, the sill against the boot and the door against the moving camera. Keep the boot tied to its leg and the clothing tied to the body throughout.

### Sample the moving scene

During Three.js blocking, evaluate the matching frame windows and world-space contact markers, support footprints, clearance proxies and moving camera projection in the source. Carry findings forward. Use the Blender helper below once the performance is bound to the native rig.

From the Blender shot script, use [blocking_check.py](../scripts/blocking_check.py) on the active scene and layer with the approved collection exclusions. Pass the shot row and the high-risk frames, including either side of transfers, tight clearances and fast changes of direction. Use each shot's own range on adjoining cuts. This example assumes the shot includes frames 120–142.

```python
from blocking_check import probe_shot

result = probe_shot(
    shot, [120, 121, 130, 137, 138, 142],
    contacts=[
        dict(point="Boot.L.Sole", anchor="Board.Plant", sole="Boot.L.Proxy",
             support="Board.Proxy", start=121, end=137),
        dict(point="Hand.R.Palm", anchor="Rail.Grip", start=120, end=138),
    ],
    clearances=[("Coat.Proxy", "Seat.Proxy"), ("Boot.R.Proxy", "Sill.Proxy")],
)
```

Use real names. Attach independent witness empties to the contacting body part and the intended surface or grip. Use a sole mesh or fitted foot proxy for each plant. Name only pairs that should stay clear. Supply the shot's existing `geometry.camera_checks` with surface witnesses that follow the subject. For simulations use the valid baked cache or replay from the required start before evaluating samples.

The helper evaluates each unique sample once, adding shot and contact or view window endpoints and midpoints. It checks target drift, support, proxy penetration and camera visibility without rendering. Read `frames` and `findings`. Missing bindings, errors and unsampled motion are unverified. Record the shot, frame, code and affected control once in the review log, then continue. These samples cannot certify motion between frames, fitted clothing, rendered occlusion or the final picture. Keep all Step 11 checks.

### Full-cut handoff

After Checkpoint 1, work through the complete approved timeline. Give every shot its planned acting, locomotion, expressions, camera action, prop interaction and background motion. Check off shot ID, range, active camera and visible cue result as each is keyed. Save progress at shot boundaries. A static placeholder, missing ending or repeated test clip cannot stand in for an unanimated beat.

For a Three.js take, [export one full clip and show the movie](three-animation.md#show-the-movie-first) before staging any motion in Blender. Keep the original JS, clip, player, manifest, frames and the personal or [delegated review](goal-review.md) together.

Apply the shot guards below while creating the motion. Record observed defects once and continue. Only restore prerequisites needed to animate or generate a playable movie, such as a broken rig binding, missing camera route or render crash. A visible slide, grip miss, collision, framing problem or failed quality diagnostic goes to Step 10. Continue independent shots even when a technical blocker affects one.

On a legacy resume, preserve the approved story, timing, poses, assets and previous evidence. The user’s 2026-12-14 workflow revision moves the former short test to [full-cut human review](prepreview-audit.md#first-human-review). When an old plan explicitly requires the earlier test, apply the [revision procedure](production-blueprints.md#apply-revisions) to that scheduling change on the authorized resume, retaining the action checks for Step 10. Do not revise unrelated approvals or open a new repair cycle. Hand off the saved full animation, matching manifest and accumulated findings to Step 9.

## Mandatory shot guards

- **Physical staging.** Animate the weight shift, grasp, transfer, and follow-through. A floor pickup starts with the item on the floor. Vehicle entry reaches the handle, opens the door on its hinge, ducks through, sits, and draws both feet in. Riders and props move with whatever carries them.
- **Featured props.** Finish readable detail before the first readable frame and check it at delivery resolution in the phone crop.
- **Camera contact and foreground limbs.** Keep the hero and contact visible. Log obstructions for Step 10. Claps and POV crops follow the [foreground limb review](prepreview-audit.md#foreground-limb-coverage).
- **Living world.** Stagger background gestures and give them clear routes. Animals get species behavior, such as grazing, scratching, or fleeing along an open route, with real ground contact.
- **Optical response.** Where the camera meets a sun shaft, record the first light, strongest alignment, and exit, and check the flare across consecutive frames.
- **Prop support.** Every hero prop has contiguous support states: grounded within 0.02 m of its named support, held by custody, or in a declared airborne or thrown interval.
- **Apertures.** Declare entry, crossing, and exit through the real rim and base, and sample between frames.
- **Seats and groups.** Use seat anchors, seat and backrest colliders, staggered idles, and stable seat assignments across reverse angles. A collective cue needs a measured aim change on the named controls.
- **Expressions.** Check the selector value and visible decal at each cue, including speaking decals through every audible shout.

## Run the intersection audit and review

1. **Picture and motion checks.** Show the complete Step 9 movie first. After feedback, examine the full original Three.js cut, including every shot and cut boundary, and preserve all findings.
2. **Repairs.** Follow [Three.js repairs](three-animation.md#repair-in-threejs). Reserve one [whole-cut round](prepreview-audit.md#scoped-re-audits-and-the-repair-limit) before editing. Check the grouped corrections, planned contacts and neighboring intervals in the Three.js player. Transfer the verified cut only in Step 11.
3. **Captures.** Take shot-camera screenshots of Start, Anticipation, Apex, Impact, Settle, and the tightest clearances, plus a wireframe view with proxies visible. Report the backup path, range, checked pairs, fixes, and remaining issues.
4. **Playback.** Play the range with narration at normal speed through at least one cut and key interaction. Step through contacts and reveals from the saved shot camera.
5. **Finish** the full approved range at the [finish line](finish-line.md) in Step 11. An episode animated in Blender uses the strict [prepreview audit](prepreview-audit.md#run-the-gates).

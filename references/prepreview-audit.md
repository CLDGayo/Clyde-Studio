# Pre-preview and contact-sheet gates

For new goals [delegated review](goal-review.md) supplies the decisions below unless the user reserves them. Keep the independent checks and evidence.

Use a fresh take directory for each revision. Keep earlier scenes, diagnostic results, movies and the user's comments. The first movie lets the user judge the story. Only the final verified cut can pass Step 11.

**A cut built in Three.js passes Steps 10, 11 and 13 at the [finish line](finish-line.md).** It shares the motion audit, repair limit, playback checks and Checkpoint 3 below. The strict `preexecution`, `prepreview` and `review` reports are for episodes animated in Blender.

## Run the gates

1. **Step 8.** On new videos verify the approved cues, IDs, model dimensions, contacts, scene state and camera routes against the saved [Three.js scene](three-animation.md#animate-the-whole-cut). Resolve technical mapping blockers. [Block the whole episode from contacts](animation-and-collisions.md#animate-in-three-passes), sample without rendering and finish every performance through the ending. Save editable JS, the complete take and the workprint manifest. Log defects for Step 10. For an existing plan with native Step 8 preflight, retain that check.
2. **Step 9.** Show the [full rough cut](#first-human-review) before any picture or motion fixes. Preserve it unchanged. A failed quality check does not prevent this handoff.
3. **Step 10.** After Checkpoint 2, [check and repair in Three.js only](three-animation.md#repair-in-threejs). Combine their feedback, original diagnostics, Step 8 findings and shot-camera playback over the whole take. Preserve failures, frame runs and incomplete coverage. [Reserve a whole-video round](#scoped-re-audits-and-the-repair-limit) before editing. [Repair only what a viewer can see](finish-line.md#sort-what-was-found) and log the rest. If no repair is needed, keep the reviewed take. Verify the completed cut in Three.js before transfer.
4. **Step 11.** Do [the Three.js finish](three-finish.md#step-11-prove-the-movie). Only with a planned Blender finish, [transfer the verified cut and apply the photorealistic finish](three-animation.md#transfer-and-finish-in-blender) and pass the [finish line](finish-line.md#step-11-prove-one-saved-file). For a defect return to Three.js under the same repair limit.
5. **Episodes animated in Blender** skip item 4. Run native `preexecution`, full [motion](#motion-audit) checks and diagnostic prepreview. Require passing picture and motion checks on the corrected revision. Render face probes and require a strict full-range `prepreview` in background Blender. This checks the saved scene, cameras, meshes, constraints, Actions, collection state and [render-graph picture](#render-graph-picture-checks). Run `render_checked_preview(manifest_file, output_dir)` on the passing revision. It validates all routes and writes `preview_frames/`. Assemble the complete guarded preview with approved audio and draft captions. Never submit diagnostic frames or a composite of different revisions as certified evidence. Watch the guarded preview at normal speed. Complete [shot and playback checks](#step-11-contact-sheet-and-playback-gate) including Checkpoint 3. Run `review` and require `require_pass(..., stage="review")` on the same saved revision before presenting the verified result, Step 12 or export. Further changes consume the remaining repair budget and require fresh matching reports. Check details such as faces, signs and ray-traced water at production settings. Keep the existing Step 12 and Step 13 gates.

**Editorial review alongside the existing checks.** In Step 9 put the complete movie first. Invite timestamped feedback on when the premise clicked, where the next choice became predictable or confusing, and whether the ending landed. After the response, merge supported issues into the Step 10 batch. During Step 11 use the [retention scorecard](retention-scorecard.md) on the actual reviewed cut, including the planned long passages, three decisive cues, any unexplained gap and the ending. Recheck the script assumptions against the visible action. Cite the evidence in `qa/review_log.md`. Draft captions or an unfinished mix can leave audio unrated until delivery. A low score by itself never opens a repair round or changes a gate.

## First human review

**Checkpoint 2 now covers the entire approved duration.** Verify the shot list against the plan and actual animated actions, including the ending. Use the approved FPS and inclusive range. For example, 2:30 at 24 fps is 3,600 frames. Keep the actual runtime of the locked take.

**Three.js default.** [Capture all frames and assemble the narrated movie](three-animation.md#show-the-movie-first) with `three_review.mjs` and `python3 three_workprint.py`. Use ordinary Python without Blender. Use the exact camera routes and active Scene Blocks. Check the full movie opens and plays through the ending with synced audio. Show it before the interactive player. Leave the full-size pictures for Step 13. Use the same human response requirement below.

**Existing Blender-only productions.** Use [rough_cut.py](../scripts/rough_cut.py) with Blender, FFmpeg, FFprobe and uv available.

```sh
blender -b --factory-startup --python-exit-code 1 \
  --python "$HOME/.codex/skills/kreelux/scripts/rough_cut.py" -- \
  /project/qa/shot_manifest.json /project/qa/rough-01
```

This calls `render_rough_cut`, checks the approved timeline, camera, layer and culling routes, and writes `rough_frames/` at 25% resolution. It burns aligned captions and then adds the approved narration to `rough-cut.mp4`. Add `--sfx /path/to/sfx.json` for planned captioned sounds. Check the movie opens and plays through the ending with synced audio. Use a technical retry only for an unusable file or missing coverage. The Blender preview modes omit ray tracing, so water reflections and submerged details can differ from production.

Lead with the playable movie link. Label it **rough cut for review** in chat, summarize known issues and assess story, pacing, acting, camera work and music with timestamps. Do not cover the picture with debug overlays or hold the movie for a clean audit. Save the movie path, scene revision and full-cut assessment in `qa/review_log.md`. A delegated goal requires actual playback review. For personal decisions ask for feedback and await the user’s answer. Silence and sample approvals cannot replace either review. On resume, reuse the existing first movie and feedback for the same cut.

## Audit commands

For final finishing or an existing approved native phase, from Blender MCP call `prepreview_audit.run(manifest_file, output_dir, stage="preexecution")`. The stage name follows the manifest and output directory, before any flags. `blender` in commands means the [full binary path](blender.md#locate-the-materials) or an exec wrapper, never a symlink.

```sh
blender -b shot-work.blend --python-exit-code 1 \
  --python /path/to/kreelux/scripts/prepreview_audit.py \
  -- /project/qa/shot_manifest.json /project/qa/take-02 prepreview
```

Reports are named `preexecution_diagnostic.json`, `prepreview_diagnostic.json`, or `review_diagnostic.json`; a scoped run writes `scoped_prepreview_diagnostic.json`. Each records pass or fail, the range, SHA-256 hashes for audited inputs and evidence, and findings with shot IDs, object names, and inclusive frame runs. Missing data or evaluation errors block the gate. Group persistent findings by control or asset for Step 10. Report blockers that require changing approved assets, story intent, or scope.

## Motion audit

[`motion_audit.py`](../scripts/motion_audit.py) samples every frame of each shot and checks motion over time. History resets at each cut, so a cut never counts as a pop. It is read-only: it never saves the file, and it restores each scene's current frame.

```sh
blender -b shot-work.blend --python-exit-code 1 --python /path/to/kreelux/scripts/motion_audit.py -- \
  --out /project/qa/take-02/motion_S04.json --shots /project/qa/shot_manifest.json --shot-ids '^S04$'
```

- Shots come from `--shots` (a manifest or scaffold `shots` array) or from timeline markers bound to cameras. `--shot-ids` is a regex on shot IDs, and `--start`/`--end` clip the range. `--rigs` is a regex on armature names; it also scopes curve findings.
- `--allow-snap START-END`, repeatable, exempts a crash-in, snap or dead stop named in the approved plan from `CAMERA_JERK` and the lens speed limit.
- `--allow-hold START-END`, repeatable, exempts a planned freeze from `DEAD_HOLD`, `RIG_FROZEN`, `STOPPED_PICTURE` and `LONG_POSE`.
- `--hero REGEX` says whose moving time is reported, in capitals or not. Without it that is the person who is on screen longest. If the audit prints that nobody has that name, correct it and run again.
- `--allow-glide START-END[:RIG_REGEX]`, repeatable, exempts a story glide (skating, ice, riding) from `FOOT_SLIDE` for matching rigs, or all rigs without a regex. `FOOT_FLOAT` and `FOOT_SINK` still apply. Pass only glides and freezes the approved shot plan names.
- `--step N` is for quick looks; scope by shot and rig for speed.
- It writes the report, prints `MOTION_AUDIT <status> <summary>`, and exits 1 when `status` is `fail`. Import `audit_motion(scene=…, shots=…, rigs=…, thresholds=…, shot_ids=…, allow_holds=[(s, e)], allow_glides=[(s, e, regex_or_None)])` for the same check in a live session.

The report (`tool: "kreelux.motion_audit"`, `version: 1`) has `blend`, `blend_sha256`, `scene`, `fps`, `range`, `step`, `thresholds`, `shots`, `findings`, `summary {fail, warn, by_code}`, `status`, `allowed {holds, glides}`, the windows used, and for a [new video](targets.md#which-videos) `hero`, the share of the time on screen in which the hero moves. Each finding has `code`, `severity`, `frame`, `shot`, `object`, `bone`, `value`, `limit`, `unit`, `on_screen`, and `detail`. The top-level scene is the first shot's, so write one report per scene.

A finding is on screen when the object renders on that frame and projects into the frame with a 5% margin. A rig renders while a mesh it owns renders, whatever its armature's `hide_render`; one owning no mesh in a render collection goes by its own. Off-screen findings drop to `warn`.

| Code | Finding |
| --- | --- |
| `POSE_POP` | A bone, root, or animated prop moves over 3× its median speed within ±0.1 s, with acceleration over 60 m/s² or a jump over 2 cm. Same-frame pops on a rig and its meshes, or one prop tree no rig owns, are one finding, with the worst value and count in `detail`; consecutive frames merge per rig or prop. |
| `ROT_FLIP` | Turns faster than 1800 deg/s on limbs and props, or 900 deg/s on root, head, and torso. A flip whose bone head also jumps over 2 cm reports `POSE_POP` too. |
| `KEY_WRAP` | Adjacent Euler keys more than 180° apart, or quaternion keys with a negative dot, reported at the first key. Key a spin in steps under 180°. |
| `FOOT_SLIDE` | A planted sole (within 10 mm of the support, vertical speed under 0.05 m/s, for 50 ms) drifts over 5 mm on its support. Warn over 2 mm. Use one fixed local origin per foot and shot and zero displacement for identical support transforms to avoid accumulating round-off on distant sets. Root-carried drift counts, as does a sole hovering up to 80 mm that its rig carries at 0.25 m/s or more. |
| `FOOT_FLOAT` | A still foot's median gap to the support is over 10 mm. |
| `FOOT_SINK` | The lowest sole point sits over 10 mm below its support: fail when it lasts 50 ms on screen, else warn. `value` is the deepest sink in m. |
| `STEPPED_MOTION` | At least 30% of a moving shot's frames are exact holds with jumps between them, or body keys are CONSTANT. |
| `REST_POSE` | A snap toward the rest pose at 0.5 m/s or more, or an NLA tail with `NOTHING` extrapolation inside a shot that no strip covers. |
| `FACE_SELECTOR_INTERP` | A face, expression, talk, mouth, or viseme selector that is not CONSTANT, at its first key. |
| `CAMERA_STEP` | CONSTANT camera transform, constraint, or lens keys, or a lens rate over 60 mm/s. |
| `CAMERA_JERK` | Camera acceleration over 6 m/s² or 900 deg/s². |
| `CAMERA_JITTER` | Three or more acceleration samples over 2 m/s² or 50 deg/s² alternating in sign. |
| `STATIC_CAMERA` | Warn: the camera moves in less than 80% of a shot's frames. The continuous Short profile wants 95%. A planned locked [hybrid insert](hybrid-camera.md) or [film shot](film-camera.md#still-or-moving) can trigger this warning. Check the acting and keep dead-hold checks active. A [new video](targets.md#film-and-sound) wants the camera to move 85% of the whole time, and a still shot needs its reason in plan 08. |
| `DEAD_HOLD` | The camera and every on-screen rig and prop are exactly still: warn at 0.4 s, fail at 1.0 s. Keyed face swaps count as motion. |
| `STOPPED_PICTURE` | New videos: the same for over 0.5 s, a fail. It takes the place of `DEAD_HOLD` there. With a written reason it is only a `DEAD_HOLD` warning. In a film over 240 s it is a warning too, and `DEAD_HOLD` still fails from 1 s on. A part that turns or changes its shape counts as motion. Rain, water and cloth without keys of their own don't, so look at the clip. |
| `LONG_POSE` | New videos: a person on screen keeps one pose for over 2.5 s. Warn. |
| `HERO_STILL` | New videos: the hero moves in less than 60% of the time on screen. Warn, once for the whole cut. |
| `RIG_FROZEN` | A rig's body is exactly still, even under a moving camera: warn at 0.4 s, fail at 1.0 s, at the run's first frame. Face swaps do not count; `DEAD_HOLD` runs are not repeated. Add `apply_idle`, then redo that span's IK matches. |
| `CUT_LEAK` | In an active Action (not NLA), a location or rotation key on cut C follows a non-CONSTANT key before C − 1, so the outgoing tail drifts. Reported at C − 1; fails on screen over 5 mm or 1°. Steady waypoints and cameras not cut to are skipped. Fix: a CONSTANT hold key on C − 1. |

Soles come from foot meshes that render on the frame (bone-parented, else the evaluated skin's foot-weighted vertices), else the bone; a foot whose sole meshes all hide is skipped that frame. Support is the walkable face (up to 60° steep) the sole stands on or sinks into, never an underside but a flipped-normal floor. A skinned foot also plants while its bone head holds still and its sole touches or sinks; its slide is judged on the head.

For Step 11 evidence, the report must audit the saved revision (`blend_sha256` matches the reviewed file), name the shot's scene, use step 1 and cover the shot's range. In a Three.js cut each on-screen `fail` needs a [judgement](finish-line.md#sort-what-was-found); strict certification allows none inside the shot's frames.

## Read-only diagnostics on incomplete plans

Pass `--diagnostic-only` after the `prepreview` stage to inspect a saved scene before cue mappings are complete. It still evaluates mapped geometry, continuity, camera rays, and available face probes, and reports missing inputs. Add `--shots` for one shot. It records `FPS_MISMATCH` when a scene's FPS differs from the manifest's Step 1 value.

The mode writes `diagnostic_only_prepreview_diagnostic.json`, or `diagnostic_only_scoped_prepreview_diagnostic.json` with a scope. It cannot satisfy the render or review gate.

A strict `prepreview` run on a draft manifest or bookkeeping error records `audit_input_or_execution_error` and `*_INPUT` findings, evaluates every frame on the diagnostic path, and writes a `fail` report. Certification needs a complete manifest.

## Scoped re-audits and the repair limit

Check the original full take in Three.js after human review. Keep the motion audit and the finish line in Step 11. The full audit checks every approved frame and samples halfway between frames during aperture passes.

For an episode animated in Blender, to diagnose a finishing discrepancy without editing the scene, add `--shots S01 S02` or `--frame-range 125 160`. The audit adds neighboring cut frames and any context stateful cues need, and may evaluate earlier physics frames. A scoped report is diagnostic. Certify the same saved revision over the whole range before the guarded Step 11 preview.

For a camera trial, add `--camera-trial S01 'Balcony Camera'` instead of the other scopes. The camera must exist in the same scene and view layer. The trial keeps the Scene Block, culling, and occupancy, checks occupancy, framing, signage, and overlays over the shot, and writes `camera_trial_prepreview_diagnostic.json`. It is diagnostic evidence.

Keep one `qa/repair-attempts.sqlite3` per video across takes, revisions, restarts and steps. Read `repair_rounds` to resume a reserved batch. Legacy per-shot rows remain history. Preserve any known full-cut rounds on migration. Never switch ledgers for the same cut.

After the full-cut assessment, prioritize story comprehension, timing, visible failures and mandatory checks. Merge duplicate reports across all shots. Identify the common cause and all dependent shots. The coordinator calls [reserve_round](../scripts/prepreview_repair.py) **once per round before editing**, including every planned shot and code. Reference the actual logged response.

```python
from prepreview_repair import reserve_round

number = reserve_round(
    "/project/qa/repair-attempts.sqlite3",
    {"S04": ["FOOT_SLIDE", "CONTACT"], "S12": ["CAMERA_OBSTRUCTION"]},
    review="qa/review_log.md#rough-01-human-feedback",
)
```

- One round is one planned batch followed by verification. Apply each planned correction once. Another edit after verification, a newly found issue or a regression needs the next round. Resume interrupted work on unfinished items only. No nested attempts, fresh budgets per code or shot, or automatic resets after user feedback. Pure bookkeeping (`*_INPUT`, `DRAFT`) is free. Always count picture edits.
- **Repair only in Three.js.** Edit the responsible source module, preserve the original take and match both ends of the affected interval. Include shared controls and dependent shots. Avoid corrective layers on top of faulty motion.
- **Verify before handoff.** Check dressed meshes, contacts, custody, collisions, camera visibility and movement across adjoining cuts against the original concerns in Three.js. Consolidate regressions once per round. Failed verification consumes the reserved round. Transfer a full cut whose visible problems are fixed or [accepted by the authorized reviewer](finish-line.md#after-round-two-ask-once). If checks in Blender later expose a defect, return to the Three.js source with the remaining budget.
- Use [interim comparisons](#interim-comparisons) to check changes. Keep unresolved evidence. Missing checks and partial coverage cannot finish a cut.
- **Two automated rounds total per video.** If visible problems remain after round two or `RepairLimitReached` occurs, stop automated edits. For delegated decisions apply [minor acceptance and blocker reporting](goal-review.md#after-two-rounds). For personal decisions show the latest complete movie and [a clip of each remaining problem, and ask once: fix or ship](finish-line.md#after-round-two-ask-once). Findings that only a measurement shows are logged, not asked about. Additional work must be explicitly directed and scoped by the user. Log it separately and verify it. No new automatic rounds.

### Interim comparisons

Inspect changed motion, adjacent cuts and shared dependencies in the Three.js player. Compare the same frames with the original review. Keep the original movie and WebGL captures separate from Blender caches. A changed GLB invalidates prior transfer evidence. Only the full current Blender preview can finish the cut.

### Close shot review and repair

- The coordinator starts from the current audit and rendered evidence. Merge duplicate critic reports of the same defect. Record the shot, failure code or review check ID, affected frames, and control or object when known. Use the specific problem code across review rounds, never a whole review batch as one code. Distinguish a proposed edit, a saved rebuild and a verified fix. Use that same code on retries; keep separate defects visible even when they share a code.
- After the repair, save and rerun the relevant checks on the affected shots. Compare the result with the original frame or interval. Include the adjoining shot when the edit changes a cut, shared control, camera, contact state, or prop custody across the boundary. If the change affects common controls across several shots, include all affected shots.
- When a critic round finds no new actionable defects, close the round and use the latest audit or targeted visual evidence to verify the remaining items. Close the shot only once its blocking items have passed or have a waiver permitted by the approved workflow. If the same failure persists at the ledger limit, follow the stop rule above.

**Carry evidence into [Step 12](production-review.md).** Log the cause and before/after references once per distinct repair. Flag a repair class seen twice across this or earlier cuts for a tested helper or check. Duplicate reports and retries of one incident do not establish independent recurrence. Keep the two-attempt limit above.

## Scaffold the shot manifest

Before Step 4, use the [Post-Step-3 blueprint gate](production-blueprints.md#validate-plans-and-record-approval) to verify approval and the locked timeline. The scaffolder also verifies the receipt before it reads scene state or writes drafts.

**New episodes.** In Step 4 write the [workprint manifest](three-animation.md#plan-and-measure-once) and world ledger directly from the plans. Fill the actual JS camera and object names in Steps 5–8. The reviewed Step 9 manifest has no native scene requirement. Preserve it. The [finish line](finish-line.md) needs no native manifest, so do not scaffold one. Never overwrite the original ledger or workprint inputs.

**Existing plans with native setup.** Generate the inventory in Step 4 after scene and camera markers exist. Refresh in Step 8 if needed.

```sh
blender -b shot-work.blend --python-exit-code 1 \
  --python /path/to/kreelux/scripts/scaffold_manifest.py \
  -- /project/qa/shot_manifest.draft.json --world-state /project/world_state.json \
  --blueprint-approval /project/03_plans/blueprint_approval.json
```

For a multi-scene plan, add `--shot-breakdown /project/qa/shot-breakdown.json`, whose `shots` array has `id`, `start`, `end`, and optional `scene`, `view_layer`, `camera`, `block`, `location`, `scene_block_id`, and `time_block`. It can supply the frame bounds and FPS. The scaffolder records collections, rig and mesh candidates, cameras, and markers. It creates a draft ledger when none exists; otherwise it keeps the ledger's bytes and records questions in the manifest's `world_state_review`. Tag collections with `kreelux_location` and `kreelux_crowd`, and props with `kreelux_persistent_prop` or `kreelux_hero_prop`. Review the inventory for untagged residents and props, and resolve the questions before clearing the `draft` flags. A scaffold never stands in for preexecution or prepreview.

## World-state continuity ledger

Keep one project-level `world_state.json` across takes, previews, and edits. It has `schema_version: 1`, a `draft` flag, `collection_locations` mapping exact collection names to location IDs, and `scene_blocks`. Each block has a unique `scene_block_id`, `location`, `time_block`, and inclusive `start_frame` and `end_frame`. Assign each shot to the block covering its whole range. Keep one block across cuts that share the setting and story time, including a cut away and back; blocks may overlap in time. Framing never justifies a new block or occupant list.

- Define `anchors` by ID: `{"point": [x, y, z], "tolerance": 0.05}` for a seat or anchor, or `{"min": [...], "max": [...]}` for a zone, in saved world-space units.
- List `occupants` with stable `entity_id`, `kind` (`character`, `crowd`, or `prop`), initial `state`, `anchor`, and `bindings` keyed by scene name. `state.presence` is `present`, `hidden`, or `absent`. Characters add `state.wardrobe` and `neighbors`; props add `state.support` (`grounded`, `attached`, or `free`).
- Bind each character or prop to its positioning `object`, with `required_objects` for parts that must render and a `wardrobe` map from labels to mesh lists. Crowds record `expected_count` and bind a `collection` and its `members`, one renderable object or instancer each. Count named characters apart from the crowd.
- Log changes in the block's `transitions` with `entity_id`, `from_frame`, `to_frame`, `from_state`, `to_state`, `from_anchor`, `to_anchor`, and a story `reason`. A relocating occupant stays visible while traveling. An entrant uses its destination state from its first visible frame; an exiting one leaves on the final endpoint. Each transition starts from the prior recorded state.

The camera is a viewport into this state. The ledger sets the occupants of every cut, including those outside the crop. Only approved other-location culling is allowed. The gate checks every audited frame against the render dependency graph for missing or hidden bindings, holdouts, layer exclusion, crowd shortfalls, and off-anchor movement, and ends the occupancy pass at the first failure. Collision waivers do not waive occupancy. The ledger hash is part of certification.

## Plan and source records

The complete native finishing manifest is JSON. Its `source` record has `blend`, `narration`, `words`, `script`, `cue_inventory`, `world_map`, `world_state`, `blueprint_approval`, and `dependencies` (external geometry, textures, linked rigs, caches and [Three.js transfer dependencies](three-animation.md#transfer-and-finish-in-blender) for the bound scene). Paths are relative to the manifest or absolute; evidence paths are relative to the take directory.

The blueprint receipt binds the five plans, script, narration, word timing, approved FPS, and frame count. Strict certification and camera trials require it, and the audit fingerprints it. Diagnostics can report blueprint errors while checking other evidence.

- At the top level, supply `fps`, `full_start`, `full_end`, `range_start`, `range_end`, and ordered `shots`, as inclusive timeline frames that tile the range exactly. `fps` is the Step 1 value, and each scene's `fps / fps_base` must match it. Each shot supplies `id`, `start`, `end`, `scene`, `view_layer`, `camera`, `block`, `location`, and `scene_block_id`. The camera must match the active timeline marker.
- The word JSON is an array of `{word, start, end}` in seconds. The cue inventory carries `reviewer`, `reviewed_complete`, `narration_sha256`, `words_sha256`, `script_sha256`, and `cues`. Each cue has `id`, exact `phrase`, inclusive zero-based `words` indices, a timeline `frame`, and a `kind`: `literal`, `floor`, `aperture`, `swap`, `collective`, `magic`, `shout`, or `emotion`. Emotion and shout cues add `emotion`; collective cues add `count`.
- Each shot's `cue_map` maps every in-range cue once with `{cue, assets, witnesses}`, plus `actor` for emotion and shout. Witnesses are surface points with a camera clearance check at the cue frame. List every mapped frame in `review_cue_frames`, with the cue's measured event data.
- The world map has `locations` with `biome`, `architecture`, `exterior_features`, `doors` (`function`, `zone`, and any `story_exception`), and `blocks` (`persistent_ids`, `min_audience`). Each shot declares `audience_in_shot`, `min_audience_in_camera` (positive on crowd and wide views), `exterior_visible`, `exterior_views`, and `doors`, mapping each `asset` to a `map_feature`. Check `kreelux_map_feature`, `kreelux_biome`, `kreelux_architecture`, and `kreelux_door_zone` on the assets.
- Declare `cast`, `props`, `geometry`, and `state` per shot. Tag non-armature actor roots with `kreelux_actor_root` and hero props with `kreelux_hero_prop`. The sweep also catches untagged Empty-root hierarchies with face controls or character meshes. List every rendered mesh of each actor and prop, including clothing and footwear, and record `foreground_pov` where limbs need an anchor review.

## Geometry and scene checks

Ranges are inclusive. Names are exact scene datablocks. Use an empty list only when the shot plan rules a check out. Distances are meters in the scene's unit scale.

| `geometry` field | Records and required checks |
| --- | --- |
| `obstacles` | Walls, railings, floors, seats, backrests, next-row obstacles, and other solids in reach. The checker pairs cast, self, and props against them. |
| `camera_checks` | `{point, subject, start, end}`. Parent the witness empty to the evaluated surface. The check tests crop, near plane, and a ray to each witness. |
| `foreground` | `{limbs, anchor, start, end}`. Rendered limb meshes and their connected torso or shoulder. See [foreground limb coverage](#foreground-limb-coverage). |
| `contacts` | `{objects, anchor, radius_m, start, end}` for named surface contacts. An optional `rigid_seam` covers only fixed pieces of one actor's rigid attachment, within 0.05 m of the witness. |
| `crouches` | `{owner, action, hand, ground, keepout, start, end, contact_start, contact_end}`. The Action carries `kreelux_role` `crouch` or `kneel`. Optional `contact_surface` lets a pickup touch its item. |
| `apertures` | `{moving, solids, guide, point, shape, width_m, height_m, half_depth_m, direction, cross_frame, start, end}`. A rectangle or ellipse in guide-local XY with local Z as the normal. Checked on and between frames. |

Each `props` record has `object`, `meshes`, and contiguous `states`. `{mode:"grounded", base, support, start, end}` fails above a **0.02 m** gap from the lowest evaluated vertices; optional `push:{target, subtarget, grip, socket}` covers a rolling prop. `{mode:"constrained", constraint, target, subtarget, grip, socket, start, end}` names the Child Of (such as `attach_prop`'s `Kreelux custody | …`), armature, and hand bone, or `constraint:null` with bone parenting. Grip distance uses **1 mm**. A gap above 0.02 m needs a parent or Child Of over **0.5** influence; the custody helpers key 0 or 1. `support` and `base` on a held row measure clearance separately. `{mode:"airborne"|"thrown", start, end}` declares scripted flight; collisions still apply.

Mesh checks use evaluated world-space bounds, BVH intersections, and containment probes at **1 mm**. Separate body meshes are paired, and deforming meshes are checked for self-crossing. Keep the visual checks for hairline contacts and motion between samples.

## Render-graph picture checks

The checker uses the shot's evaluated camera, view layer, meshes, and instances after approved culling, on every audited frame, including scoped repairs and camera trials.

- **Signage.** Build every piece of visible text with [build_signage.py](../scripts/build_signage.py). The checker finds render-visible `FONT` objects and sign meshes in the frustum, including unlisted lettering, and measures them in the board's space against the centered 85% of width and 80% of height. Bind a legacy sign by parenting or `kreelux_sign_board`. Overflow reports `SIGN_TEXT_OVERFLOW`; a missing board reports `SIGN_BOARD_MISSING`.
- **Hero framing.** Frame with [frame_camera.py](../scripts/frame_camera.py). In speaking, reacting, or eating shots, hero eyes and mouth stay within 18%–82% of frame height and inside the width. The checker uses feature meshes or Empty witnesses named or tagged `kreelux_face_feature` (`left_eye`, `right_eye`, `mouth`). Add `face_actions` rows (`actor`, `kind`, `start`, `end`) when the interval is not evident. Mark the hero by cast role or `kreelux_hero`. Missing witnesses or cropped features fail.
- **Lens clearance.** The checker scans render-visible meshes within **0.6 m** of the lens. It fails a lens inside geometry, a blocker on a hero face or contact ray, and near-lens coverage over **20%** of the frame. A user-approved `near_plane_exemptions` entry (`object`, `start`, `end`, `reason`, `approved_by: "user"`) removes an intentional foreground element from coverage only. Clear glass is left out of coverage and witness occlusion but still counts for a lens inside geometry: alpha 0.1 or lower always, and transmission 0.9 or higher only when the scene renders it clear, with EEVEE ray tracing (look `reference`) and the material's raytraced refraction on. Tagged sun cards pass when their shader is clear emission with no volume or displacement.
- **Workprint overlays.** Keep slates, HUDs, and debug overlays out of full-cut renders and trials. The audit checks visible objects in the crop and the compositor output; tag debug objects `kreelux_workprint` or `kreelux_debug_overlay`. Excerpt slates use the [partial-preview path](#partial-preview-slates).

## Foreground limb coverage

1. Mark every shot with foreground hands, cuffs, or arms. Map the visible meshes and same-actor shoulder or torso in `geometry.foreground` for every applicable frame. For on-screen claps, map head, torso, and hands as witnesses at contact. Carry the mappings into replays and reused shots.
2. Check effective render visibility after reloading: collections, view-layer exclusions, visibility keys, drivers, modifiers, and the near plane. Follow each hand through cuff and arm to the shoulder, or to the matching edge for an intentional crop. A hand that appears detached fails even if bounds touch the crop edge.
3. Resolve the scene, camera, view layer, and range the render actually uses, including a scene strip's camera override. Rerun the gates after isolation, rebinding, or visibility changes. A missing, stale, or failed report, including `FLOATING_LIMB`, blocks preview and export.

## Intentional overlap waivers

`rigid_seam` stays limited to fixed meshes on one actor's rigid attachment. For a rare intended intersection, show the user the objects, shot, frames, reason, and depth cap. Add the top-level `approved_waivers` entry only after explicit approval in chat; `approved_by` records it.

```json
{
  "objects": ["Clyde hand mesh", "Hoop grip mesh"],
  "shot_id": "S18",
  "start": 514,
  "end": 522,
  "max_depth_mm": 3,
  "reason": "Approved stylized grip at the hoop handle",
  "approved_by": "user"
}
```

A waiver covers only that pair in that interval. Depth is bounded by the smallest axis displacement that separates the two AABBs; a bound above the cap fails. Other checks still apply. The report lists each waiver, its frames, and the largest bound. Overlapping approvals for one pair in one shot are invalid.

## Rig and continuity records

Each `cast` entry has `id`, `root`, `rig`, `meshes`, `kind` (`blocky` or `creature`), `role`, and `expressions`. Use `background` for extras and seated cast, with `variation:{hair,outfit,accessory}` and `idle:{owner,action}`. Blocky entries add `limits` for `torso_bend`, `hip_crouch`, `shoulder_swing_l`, `shoulder_swing_r`, `leg_lift_l`, and `leg_lift_r`, each `{owner,bone,constraint,axis,min_deg,max_deg}` (`bone:null` for object controls). `RIG_POSE` also fails a key more than 1° outside its limit.

A decal expression declares `owner`, `property`, face `mesh`, `material_slot`, and `selector_node`. Each `keys` item has `frame`, `value`, `emotion`, `decal_node`, and `mouth_open`, including the shot start and end. `shouts` lists frame pairs that need an open-mouth decal. Creatures can use `mode:"pose"` with `controls` of `{owner,bone,axis,min_deg,max_deg}`.

| `state` field | Records and required checks |
| --- | --- |
| `persistent` | `{id, collection, members, member_ids, audience_roots}`. Members and roots must be present and render-visible. Mark occupied blocks with `occupied_audience`. |
| `seating` | `{root, anchor, chair, backrest, row, seat, max_gap_m}`. Anchor gap at most 0.02 m. |
| `crowd_pairs` | Neighboring background roots. Checks look signatures and active idles. `CROWD_FROZEN` fails a crowd with no motion in the shot, and any on-screen span over 2 s with less than 1° of bone motion. |
| `collective` | `{roots, controls, target, baseline, cue, end, min_turn_deg, max_error_deg}`, controls `{owner,bone,forward}`. A turn passes with 0.25° on the cue frame, or an eased 2° within 100 ms. |
| `wardrobe_slots` | `{root, slot, items}`. Two alternatives rendering on one frame fail. |
| `swaps` | `{old,new,hide_by,show_from}`. The old piece hides before the new one shows. |
| `templates` | `{root,owner,action,kind,start,end}`. The crouch or kneel Action is active through the contact. |
| `teleport`, `magic` | `teleport` maps each root to a limit in m/frame, at most 0.25. The check also caps travel at 7.5 m/s, and a relocation exactly on a cut is allowed. A `magic` spawn `{root,anticipation,spawn,end,driver}` lasts 160–250 ms (4–6 frames at 24 fps, 5–7 at 30, 10–15 at 60) with a hop, scale motion, and staggered timing; use `group` for related spawns and `ear:{owner,bone}` for creatures. |

## Lighting probes

Render an sRGB PNG with the approved lighting, camera, and view transform at each shot's start, midpoint, and end, plus any `light_probe_frames` for dark interiors or moving light. Each `light_probes` item is `{frame,path,roi}`, with the ROI `[x0,y0,x1,y1]` in bottom-left normalized coordinates cropped to the face. The median display-linear Rec. 709 luminance must reach **0.050** over at least 25 opaque samples. If no hero face is visible by design, record an approved `face_offscreen_reason` and leave `light_probes` empty.

## Blender regression fixtures

Run from the skill folder with FFmpeg, FFprobe and uv on the PATH. Set `BLENDER` to the Blender 5.2.5 binary or an exec wrapper, never a symlink. Blender fixtures run under Blender, the caption, measurement, and audio tests under `uv`, and the blueprint tests under system Python.

```sh
BLENDER=/Applications/Blender.app/Contents/MacOS/Blender
for fixture in tests/test_*.py; do
  case "$fixture" in
    tests/test_production_blueprints.py|tests/test_retime_plans.py|tests/test_captions.py|\
    tests/test_measure_short.py|tests/test_master_audio.py|tests/test_scene_music.py|\
    tests/test_frame_faults.py|tests/test_caption_faces.py|tests/test_join_chapters.py|\
    tests/test_targets.py|tests/test_plan_counts.py|tests/test_frame_checks.py|tests/test_world_scan.py) continue ;;
  esac
  "$BLENDER" -t 2 -b --factory-startup --python-exit-code 1 --python "$fixture" || exit 1
done
uv run --with pillow python tests/test_captions.py
uv run --with numpy --with opencv-python-headless python tests/test_measure_short.py
uv run --with numpy python tests/test_master_audio.py
uv run --with numpy python tests/test_scene_music.py
uv run --no-project --with numpy --with pillow python tests/test_frame_faults.py
uv run --no-project --with numpy --with pillow python tests/test_caption_faces.py
uv run --with numpy python tests/test_join_chapters.py
uv run --no-project --with numpy --with pillow --with opencv-python-headless python tests/test_frame_checks.py
uv run --no-project --with numpy python tests/test_world_scan.py
python3 tests/test_production_blueprints.py
python3 tests/test_retime_plans.py
python3 tests/test_targets.py
python3 tests/test_plan_counts.py
```

`test_verified_actions.py`, `test_motion_helpers.py`, `test_motion_controls.py`, and `test_render_format.py` take an optional `-- --rig PATH` to the stock Blocky rig and otherwise extract it from the starter-rigs archive in `~/Downloads/Content`. `test_motion_controls.py` runs the audit, library, and IK helpers together. The other fixtures build tiny scenes.

## Step 11 contact-sheet and playback gate

Apply this checklist in Step 11. For a Three.js cut it is the reviewer's watch list, and the result goes in [`finish_review.json`](finish-line.md#step-11-prove-one-saved-file). The `review_evidence.json` format below is for episodes animated in Blender. Use it for finding issues in Step 10 without withholding the first movie in Step 9.

Review the [animated cue against its planned result](animation-and-collisions.md#check-what-changes-on-screen). Reuse matching frames and evidence links across the eleven checks. For a repair, give reviewers the original finding, the affected interval and the relevant adjacent or dependent shots. Preserve the complete strict review and normal-speed playback. Avoid repeating unrelated investigations.

The certified review directory holds `review_evidence.json` with a `preview` MP4, a `contact_sheet` PNG, and `shots` keyed by shot ID. Each shot has `samples` keyed `start`, `mid`, and `end`, each `{frame,path}`, and `cues` with the same fields for every `review_cue_frames` entry. Each shot's `checks` holds all eleven IDs below as `{status:"pass", note, evidence:[paths]}`, set only after inspecting the sheet and playback. Every check needs a source-backed note, even when it does not apply. The checker verifies evidence and media; the reviewer judges acting, story, and what reads in the crop.

1. `limb_clipping`: limbs, sleeves, cuffs, shoes, chairs, rails, and wardrobe swaps are clean.
2. `prop_support`: bases, grips, handoffs, rolling contact, and aperture passage read correctly.
3. `continuity`: background and audience stay populated, varied, and moving.
4. `expressions`: faces match the beat, and shouts show speaking decals.
5. `camera_clearance`: foreground hands connect to the performer and the contact or clue stays clear. See [foreground limb coverage](#foreground-limb-coverage).
6. `stray_rigs`: only intended cast and props appear, including at frame edges.
7. `collective_motion`: the called-out group reacts on cue toward the target.
8. `script_and_setting`: objects, actions, settings, and exterior views match the cues and map. Check moving or newly revealed assets against the [Step 6 review](world-backgrounds.md#review-the-built-assets). Repeat the [full camera path check](world-backgrounds.md#check-the-entire-camera-path) on finished playback. Cite the most revealing frame and the distant feature or natural obstruction in the shot note. Withhold certification for any exposed set edge, clipped scenery or missing coverage, even between sampled frames. Flag placeholders, lost detail or unintended cast changes in Step 10. For reflections missing in the preview, use a production still for a fixed view. If the reflected scenery changes, inspect the affected interval at production settings and link that playback.
9. `light_readability`: faces and story detail read at phone size, including dark interiors. In Step 10 compare the moving shot with its [Checkpoint 1 lighting](three-animation.md#checkpoint-1-in-threejs). Check for lost depth, flickering reflections and shadows sliding away from contacts. Confirm suspected preview artifacts at production settings in Step 11.
10. `playback_and_slates`: the span plays with synced audio and a readable ending; a slate preview shows both slates.
11. `motion`: evidence includes at least one [motion audit](#motion-audit) report JSON that meets the Step 11 rules there, plus a dense contact sheet (every 1–2 frames over each action beat) and a real-time playback note.

### Checkpoint 3 climax contact sheet

**For a Three.js cut**, build the sheet from preview frames of the payoff verbs. Check every image for readable hero faces and stray overlays, show the sheet to the user and name the PNG as `climax` in [`finish_review.json`](finish-line.md#step-11-prove-one-saved-file). The JSON, `review_cue_frames` and recertify rules below are for episodes animated in Blender.

For a full-cut review, render a climax contact sheet from the actual shot cameras on the planned payoff verbs and add a `climax` object to `review_evidence.json`. Inspect every image for readable hero faces and for workprint, HUD, or debug overlays before setting the two booleans. Each shot and frame pair must be a manifest `review_cue_frames` entry and a `cues` entry with its decoded preview frame. Use the story's exact payoff verb. Check the neighboring frames first. Choose the actual visible event, such as the object crossing the rim, rather than a nearby anticipation frame. A correct timestamp alone cannot prove that the action reads. If the right frame is missing from the manifest, update the cue mapping under the revision rules and recertify before using the tile. Show the sheet to the user.

```json
{
  "climax": {
    "contact_sheet": "review/climax-contact-sheet.png",
    "hero_faces_readable": true,
    "no_workprint": true,
    "samples": [
      {"shot": "S042", "frame": 2716, "payoff_verb": "turned", "tile": [0, 36]}
    ]
  }
}
```

Place each cue PNG at its original preview resolution, with labels outside the tiles, and record `tile` as the `[left, top]` pixel offset. The review compares tiles with cue PNGs and PNGs with the decoded preview. After the finish line, or both strict certificates for an episode animated in Blender, complete [Step 12](production-review.md) in the same folder. Step 13 export verifies them and the matching retrospective. Keep the retrospective separate from the audited manifest and evidence.

### Partial preview slates

To slate an approved excerpt, use an excerpt manifest whose `range_start` or `range_end` differs from the full cut. A scoped selection from the full-cut manifest is diagnostic and cannot approve an excerpt.

1. Run the saved-scene audit with the excerpt manifest and a fresh directory.

   ```sh
   blender -b shot-work.blend --python-exit-code 1 \
     --python /path/to/kreelux/scripts/prepreview_audit.py \
     -- /project/qa/excerpt_manifest.json /project/qa/excerpt-01 prepreview --partial-preview
   ```

2. Use `render_checked_preview(manifest_file, output_dir, partial_preview=True)` with the same manifest and directory. Assemble the excerpt with its audio and add `slates.header` and `slates.end` to `review_evidence.json`, each with `path`, `text`, and positive integer `frames`. The text includes "Preview" or "End" and both excerpt frame numbers.
3. Run `review --partial-preview` with the same arguments and check it with `require_pass(manifest_file, output_dir, stage="review", partial_preview=True)`.

The excerpt writes `partial_preview_prepreview_diagnostic.json` and `partial_preview_review_diagnostic.json`. Keep the partial-preview option out of full-cut review, camera trials, and production renders.

# Finish line for cuts built in Three.js

Steps 10, 11 and 13 use this page. Strict certification in [the audit guide](prepreview-audit.md#run-the-gates) stays for episodes animated in Blender: a Three.js cut has no hand bones, per-location collections or cue witnesses for it to read. Where an approved plan for a Three.js cut asks for strict certification or `prepreview_audit.py`, this page replaces it.

**One question decides: can a viewer see it on a phone at normal speed?** A visible problem needs a fix or a recorded decision under the applicable review policy. Everything else is written down and never costs a repair round.

## Sort what was found

- **Visible.** Fix it in Three.js within the [two rounds](prepreview-audit.md#scoped-re-audits-and-the-repair-limit).
- **Not visible.** Log the finding with one reason. One entry can cover a family, such as sparks restarting their loop. A character's part is never part of a family: judge it on its own. Never edit motion only to satisfy a number.
- **Always counted as visible:** the camera inside a wall, prop or body (`CAMERA_INSIDE_BODY`), anything on screen that the take did not put there (`STRAY_OBJECT`, `WORLD_OCCUPANCY`) and debug overlays (`WORKPRINT_OVERLAY`). These caught real mistakes that nobody had noticed.

A reviewer who did not animate the cut decides. They watch the whole movie at normal speed with sound, at quarter size, then look at each flagged moment in it. Use the [eleven playback checks](prepreview-audit.md#step-11-contact-sheet-and-playback-gate) as the watch list. When unsure, call it visible.

## After round two, ask once

**New goals.** Use [delegated review](goal-review.md#after-two-rounds) unless this decision was reserved. Preserve a clip and timecode for each remaining issue. After both rounds accept only documented minor issues, disclose them and continue. Stop for blockers. Record [the delegated evidence](goal-review.md#record-the-decision) on the current preview. No third pass.

**Personal decisions.** Cut a short clip of every visible problem left, about two seconds either side, from the current movie. Show all the clips in one message, each with its timecode and one plain sentence, and ask for each: **fix or ship?** Save the user's words in `qa/review_log.md`.

- **Ship** closes it. Never raise it again unless a later version makes it look worse.
- **Fix** is a pass the user directed. Log it separately, repair only what they named and return here.

Findings nobody can see are never a question for the user.

## Step 11: prove one saved file

Keep every script and command that builds the film in the episode's `11_finish/rebuild/` as you run it, through Step 13, with a `README.md` that gives the order. Add the motion and sound commands from the earlier steps. On two films they were only in a temporary folder when the archive was made, and a restart would have lost them.

Finish the look on stills first, because every new save of the finishing file needs steps 1–4 again. Create a fresh folder for each saved version in the episode's `04_three/qa/`: `step11/`, then `step11-r2/` and so on. The samples run from `04_three/` and assume the take is directly in it. For a take in a subfolder keep the evidence in `04_three/qa/`, and point `blend`, `take`, `transfer` and the command paths at that subfolder.

1. Run [`three_handoff.py verify`](three-animation.md#transfer-and-finish-in-blender) on the saved file, with `qa/step11/binding.json` as its last argument. It proves the motion still matches the approved movie.
2. Run the [motion audit](prepreview-audit.md#motion-audit) at step 1 over every shot, with `--shots take.json`. Split long cuts with `--shot-ids` and run two at a time.
3. Write `plan.json` and render the preview: the whole cut at a quarter of its size with the production look and 2 samples, which nobody can tell from 8 at phone size. The run also checks every frame for camera, picture, sign and stray-object problems and the triangle limit, and lists what it found.

```json
{"source": {"blend": "../../finishing.blend", "take": "../../take.json", "binding": "binding.json",
            "transfer": "../../stage/transfer.json", "blueprint_approval": "../../../03_plans/blueprint_approval.json",
            "finish_review": "finish_review.json"},
 "delivery": "9:16", "fps": 24, "resolution": [1080, 1920], "look": "photoreal", "samples": 8,
 "range_start": 1, "range_end": 3360, "benchmark_shot": "S06", "added_objects": [],
 "shots": [{"id": "S01", "start": 1, "end": 216, "camera": "CAM_S01", "scene": "Scene", "view_layer": "ViewLayer",
            "shadow_key": "Sun", "cull_collections": []}]}
```

```sh
"$BLENDER" -b finishing.blend --factory-startup --python-exit-code 1 -P "$K/render_fast_eevee_shots.py" -- \
  --plan qa/step11/plan.json --output qa/step11/preview --mode preview --audio mix.wav
```

   Keep `delivery` only if `take.json` has it, with the same value. Split a take shot into parts where its key light changes. List approved dressing in `added_objects`, by name or `*` pattern. Add `source.world_state` only when the ledger names the Blender objects; it then checks who is on stage and allows culling.
4. The coordinator records the reviewer's judgements in `finish_review.json`: a line on every shot, a judgement on every finding and the [Checkpoint 3 sheet](prepreview-audit.md#checkpoint-3-climax-contact-sheet). The format is at the top of [`finish_gate.py`](../scripts/finish_gate.py), which checks that all the evidence belongs to the same saved file and lists what is still open: `python3 "$K/finish_gate.py" qa/step11/finish_review.json`.

The cut is finished when it prints `READY`. Then record [Step 12](production-review.md#record-the-result) in the same folder.

## Step 13: render

Run the same plan with `--mode export`. It repeats the finish line and the Step 12 record, checks every frame again and keeps motion blur from smearing across a cut. A plan or file that changed after the review is refused. The two-hour limit still applies. Then [compare the export with the reviewed preview](youtube-packaging.md#find-and-redraw-broken-frames) and redraw any frames that Blender drew wrong.

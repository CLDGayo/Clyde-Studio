# Finish line for cuts built in Three.js

Steps 10, 11 and 13 use this page. **A film that Three.js draws itself** follows [the Three.js finish](three-finish.md) for Steps 11 and 13. That is every video whose approved plan 04 does not name a Blender finish. From here it needs only the next two sections and the check for planned effects. Strict certification in [the audit guide](prepreview-audit.md#run-the-gates) stays for episodes animated in Blender: a Three.js cut has no hand bones, per-location collections or cue witnesses for it to read. Where an approved plan for a Three.js cut asks for strict certification or `prepreview_audit.py`, this page replaces it.

**One question decides: can a viewer see it on a phone at normal speed?** A visible problem needs a fix or a recorded decision under the applicable review policy. Everything else is written down and never costs a repair round.

## Sort what was found

- **Visible.** Fix it in Three.js within the [two rounds](prepreview-audit.md#scoped-re-audits-and-the-repair-limit).
- **Not visible.** Log the finding with one reason. One entry can cover a family, such as sparks restarting their loop. A character's part is never part of a family: judge it on its own. Never edit motion only to satisfy a number.
- **Always counted as visible:** the camera inside a wall, prop or body (`CAMERA_INSIDE_BODY`), anything on screen that the take did not put there (`STRAY_OBJECT`, `WORLD_OCCUPANCY`) and debug overlays (`WORKPRINT_OVERLAY`). These caught real mistakes that nobody had noticed.

A reviewer who did not animate the cut decides. They watch the whole movie at normal speed with sound, at quarter size, then look at each flagged moment in it. Use the [eleven playback checks](prepreview-audit.md#step-11-contact-sheet-and-playback-gate) as the watch list. When unsure, call it visible. In a new video they also look for [what no script measures](targets.md#when-to-count).

## After round two, ask once

**New goals.** Use [delegated review](goal-review.md#after-two-rounds) unless this decision was reserved. Preserve a clip and timecode for each remaining issue. After both rounds accept only documented minor issues, disclose them and continue. Stop for blockers. Record [the delegated evidence](goal-review.md#record-the-decision) on the current preview. No third pass.

**Personal decisions.** Cut a short clip of every visible problem left, about two seconds either side, from the current movie. Show all the clips in one message, each with its timecode and one plain sentence, and ask for each: **fix or ship?** Save the user's words in `qa/review_log.md`.

- **Ship** closes it. Never raise it again unless a later version makes it look worse.
- **Fix** is a pass the user directed. Log it separately, repair only what they named and return here.

Findings nobody can see are never a question for the user.

## Step 11: prove one saved file

Keep every script and command that builds the film in the episode's `11_finish/rebuild/` as you run it, through Step 13, with a `README.md` that gives the order. Add the motion and sound commands from the earlier steps. On two films they were only in a temporary folder when the archive was made, and a restart would have lost them.

Finish the look on stills first, because every new save of the finishing file needs steps 1–4 again. Create a fresh folder for each saved version in the episode's `04_three/qa/`: `step11/`, then `step11-r2/` and so on. The samples run from `04_three/` and assume the take is directly in it. For a take in a subfolder keep the evidence in `04_three/qa/`, and point `blend`, `take`, `transfer` and the command paths at that subfolder.

**Check first that nothing planned got lost.** Run this for every video, before the finish and again when its script is written:

```sh
python3 "$HOME/.codex/skills/kreelux/scripts/finish_gate.py" planned EPISODE
```

It lists each effect and each tool that plans 06 and 07 name and no code of the video uses. As tools it knows files that end in `.mjs` and Kreelux's own picture scripts, but not what lies in the video's `qa/` folder. In a chapter each file in the film's `shared/` folder counts too, once the chapter's own code names it, itself or through another shared file. A command in the README of the finish counts as code. Build it, or write one line into `qa/review_log.md`: `Left out: dust in the window. Why: the window stays shut.` When nothing is missing it prints every effect and, for a new video, every test frame it understood from the plans. If one you planned is not among them, look for it in the film yourself. Don't add it to an approved plan now, because that makes the approval stale and stops the render.

**It only finds words, not pictures.** Code taken over from an earlier part already holds a word for most effects, built or not. So an older or calm video also gets every row of plan 07's table with the columns `Effect` and `Where`. Look for each of them in the film. Without such a table, go through the effects in plan 07 yourself. For a [new video](targets.md#which-videos) run [`frame_checks.py`](rendering-effects.md#mark-test-frames) on the finished stills and a few short test clips, and repeat the [world scan](three-animation.md#show-the-movie-first) when the scene was exported again.

1. Run [`three_handoff.py verify`](three-animation.md#transfer-and-finish-in-blender) on the saved file, with `qa/step11/binding.json` as its last argument. It proves the motion still matches the approved movie.
2. Run the [motion audit](prepreview-audit.md#motion-audit) at step 1 over every shot, with `--shots take.json`. Split long cuts with `--shot-ids` and run two at a time. For a new video name the hero with `--hero`, and pass each hold of plan 08 as `--allow-hold`.
3. Write `plan.json` and render the preview: the whole cut at a quarter of its size with the production look and 2 samples, which nobody can tell from 8 at phone size. The run also checks every frame for camera, picture, sign and stray-object problems and the triangle limit, and lists what it found.

```json
{"source": {"blend": "../../finishing.blend", "take": "../../take.json", "binding": "binding.json",
            "transfer": "../../stage/transfer.json", "blueprint_approval": "../../../03_plans/blueprint_approval.json",
            "finish_review": "finish_review.json"},
 "delivery": "9:16", "fps": 24, "resolution": [1080, 1920], "look": "photoreal", "samples": 8,
 "range_start": 1, "range_end": 3360, "benchmark_shot": "S06", "benchmark_start": 1180, "added_objects": [],
 "shots": [{"id": "S01", "start": 1, "end": 216, "camera": "CAM_S01", "scene": "Scene", "view_layer": "ViewLayer",
            "shadow_key": "Sun", "cull_collections": []}]}
```

```sh
"$BLENDER" -b finishing.blend --factory-startup --python-exit-code 1 -P "$K/render_fast_eevee_shots.py" -- \
  --plan qa/step11/plan.json --output qa/step11/preview --mode preview --audio mix.wav
```

   `benchmark_start` is the busiest moment of the heaviest shot. Without it only the first 11 frames of that shot are timed, and a long take can turn out much slower than its forecast. Keep `delivery` only if `take.json` has it, with the same value. Split a take shot into parts where its key light changes. List approved dressing in `added_objects`, by name or `*` pattern. Add `source.world_state` only when the ledger names the Blender objects; it then checks who is on stage and allows culling.
4. The coordinator records the reviewer's judgements in `finish_review.json`: a line on every shot, a judgement on every finding and the [Checkpoint 3 sheet](prepreview-audit.md#checkpoint-3-climax-contact-sheet). The format is at the top of [`finish_gate.py`](../scripts/finish_gate.py), which checks that all the evidence belongs to the same saved file and that no planned effect is missing by name, and lists what is still open. For a new video it also wants `EPISODE/qa/world_scan.json` of this take and `EPISODE/qa/frame_checks.json` with a [mark for everything the plans promise](rendering-effects.md#mark-test-frames): `python3 "$K/finish_gate.py" qa/step11/finish_review.json`.

The cut is finished when it prints `READY`. Then record [Step 12](production-review.md#record-the-result) in the same folder.

## Step 13: render

Run the same plan with `--mode export`. It repeats the finish line and the Step 12 record, checks every frame again and keeps motion blur from smearing across a cut. A plan or file that changed after the review is refused. The four-hour limit still applies. Then [compare the export with the reviewed preview](youtube-packaging.md#find-and-redraw-broken-frames) and redraw any frames that Blender drew wrong.

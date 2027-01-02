# Finish and render in Three.js, without Blender

The user decided on 2027-01-02 to skip Blender and let Three.js draw the finished film at **1080 × 1920 and 24 fps**. Part 4 of the Minecraft series (*Nobody Chases Dad*) was made this way first: 3,662 pictures in about 12 minutes.

## Which videos

The approved plan 04 decides, not the day the video began and not what `targets.py` calls new or old.

- **No approved plans yet, or plans that name Three.js:** this page. Don't open Blender for it, not for the finish, the render or a check. Where another page says that Blender finishes, lights, measures or renders, this page replaces it. Write **Three.js from Step 4 to Step 13, no Blender** into the review log and plans 04 and 07. The one thing Blender may still do is read an approved asset that exists only in a `.blend`, as in [plan and measure once](three-animation.md#plan-and-measure-once).
- **Approved plans that name a Blender finish:** look in `qa/review_log.md` for an answer. If there is none, ask once before Step 11 and wait: *Skip Blender, or keep the Blender finish? Please answer Skip or Keep.* Show a few [full-size stills](#steps-4-to-10-the-preview-is-the-finished-look) with the question, because this movie was made for a later finish. Write the answer down as `Skip Blender: "their words"` or `Keep Blender: "their words"`. Only the user answers this. A delegated goal without an answer keeps the plan. `finish_gate.py` stays closed without the `Skip Blender` line. Don't edit a signed plan, because that makes its approval stale.
- **After "skip":** only the renderer changes. Build each planned Blender effect in Three.js, or write `Left out: ... Why: ...`. A change to the picture needs a new take and a new movie that the user approves. It is a pass the user directed, so log it on its own and don't count it as a repair round.
- **Made in Blender from the start, or already rendered there:** stays there.

## Steps 4 to 10: the preview is the finished look

Nothing gets prettier later, so build the look in Three.js and judge it at full size.

- **Light and surfaces** belong to the scene: color, normal and roughness pictures, a sky, one shadow key and lamps, as in [rendering effects](rendering-effects.md). Minecraft uses [film quality](minecraft-lighting.md#film-quality-in-threejs).
- **Photoreal places** need the most care, because this renderer has no traced reflections or bounced light of its own. Bake soft contact shadows into the surfaces or add an ambient occlusion pass in the episode's player, add a mirror or reflection picture where wet ground or glass matters, and turn warm bounce into small lamps without shadows.
- **Dark shade:** lower the sky's `strength` in `visualEffects`, not the sun, until the [shade check](targets.md#test-frames) passes.
- **What only exists as a Blender script** (`build_sky.py`, `finish_fx.py`, `finish_surfaces.py`, `surface_effects.py`, `far_detail.py`, and `minecraft_look.py` apart from its `--export`): don't plan it. Use a ready HDR or EXR sky, paint wear into the color pictures, and use `magic_light.mjs`, `weather.mjs`, `shelf_kit.mjs` and the other `.mjs` tools. A glow or a star needs a pass in the episode's own player. Motion blur and AgX are not required.
- **Full-size stills in Step 7 and before Step 9:** draw the riskiest frames, and the [test frames](targets.md#test-frames), with `--frames NEW_DIR --final --only 120,1320`. Open them at 100%. Look for stair-stepped shadows, shimmer on thin lines and flat faces. The quarter-size movie hides all three.

**Every film with [Minecraft lighting](minecraft-lighting.md) or its own passes has its own player**, because the plain `three_review.mjs` draws only the GLB. `window.kreeluxReview.png(frame)` must draw the full look, at a quarter size for the movie and at full size here. If the player is a patched copy of `three_review.mjs`, put `three_camera.mjs` beside that copy, pass `--final`, `--only` and `--camera` through, and use the copy in every command below.

## Step 11: prove the movie

Run in the take's folder, on the take of the movie that passed Step 10. Here that is `04_three/take-01/`. Keep the results in `04_three/qa/step11/`, and after a repair in a fresh `step11-r2/` and so on, because nothing there is written over.

```sh
K="$HOME/.codex/skills/kreelux/scripts"
python3 "$K/finish_gate.py" planned EPISODE
node "$K/three_review.mjs" take.json camera.html --camera ../qa/step11/camera.json
```

1. The first line names planned effects that no code makes. [How to answer it](finish-line.md#step-11-prove-one-saved-file).
2. The second tests on every frame whether the camera is inside a closed shape, and makes the folder for its answer. An open shape, such as a hill without a bottom, it cannot know. A room made of one box whose faces look outward counts as a closed shape: turn its faces inward. Hide a first-person character's own head and hair from that camera.
3. Blender's motion audit is gone, so the reviewer carries more. Someone who did not animate the cut watches the whole movie at normal speed with sound, using the [eleven playback checks](prepreview-audit.md#step-11-contact-sheet-and-playback-gate). They look on purpose for sliding feet, hands that miss what they hold, parts that jump, bodies inside each other and things that don't belong in the picture. Also run the episode's own contact and movement checks from Step 8. If nobody can play the movie with sound, look at every shot in closely spaced stills, say so in the line for each shot, and ask the user to watch it at Checkpoint 3.
4. A [new video](targets.md#which-videos) also needs `qa/world_scan.json` of this take and `qa/frame_checks.json`, made from full-size stills.
5. Make the [Checkpoint 3 sheet](prepreview-audit.md#checkpoint-3-climax-contact-sheet), then write `finish_review.json` with a line on every shot:

```json
{"take": "../../take-01/take.json", "movie": "../../take-01/review/workprint.json", "camera": "camera.json",
 "watched": "movie_sha256 from workprint.json", "climax": "climax-contact-sheet.png",
 "shots": {"S01": "what the reviewer saw"}, "findings": []}
```

`python3 "$K/finish_gate.py" ../qa/step11/finish_review.json` must print `READY`. Judge findings as on the [finish line](finish-line.md#sort-what-was-found). Then show the sheet as Checkpoint 3. Any repair goes back to Step 10 and needs a new take, a new approved movie and a new review. Then record [Step 12](production-review.md#record-the-result) in the same folder.

## Step 13: draw the film

Use the mix that the user heard last, and check its file name against the review log, because older mixes have the same length. Only a requested change needs a new one. It must come from [master_audio.py](youtube-packaging.md#master-and-gate-the-short), pass, and last as long as the film. Make it with [`--video`](scene-music.md#let-the-user-hear-it), and the `--room` plan, so that the sound reaches the last picture. A full film needs about 4 MB a picture, so about 13 GB free for 3,400 pictures. Then, still in the take's folder:

```sh
caffeinate -i node "$K/three_review.mjs" take.json final.html --frames final --final
uv run "$K/three_film.py" take.json final "../../05_output/TITLE.mp4" --audio ../../03_audio/MIX.wav \
  --words ../../03_audio/WORDS.json --finish ../qa/step11/finish_review.json
```

- `--final` draws every picture at the take's own size on the graphics chip. It prints how long the film will take, and stops above the 4-hour limit.
- [three_film.py](../scripts/three_film.py) refuses a film that is not `READY` or has no Step 12 record. It compares every picture with the approved movie, checks the words and the length of the sound, burns the captions at full size and checks the result.
- **Extra options:** `--protect BOXES.json` when the Step 9 movie used [protected captions](production-fidelity.md#delivery). `--until SECONDS` ends the captions, and allows a mix that ends after them, for a planned silent ending. `--sfx` adds spelled-out sounds.
- **Not the approved picture at frames …** means that a picture is black, frozen, broken or different. Open it beside the small one. If it is wrong, delete nothing and draw the film again into a fresh folder. If it is right, and only fine detail differs, add `--looked-at` with those frames.
- **A chapter of a long film** leaves out `--audio` and `--words`. It gets its silent picture, and [the join](long-form.md#join) adds captions and sound for the whole film.
- Gate the result with `measure_short.py` as for [every Short](youtube-packaging.md#master-and-gate-the-short). Watch it once from start to end.
- Ask before you delete the full-size pictures.

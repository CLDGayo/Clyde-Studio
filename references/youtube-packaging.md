# YouTube Shorts title and tags

## Render and encode the Short

**Step 13.** Before the production benchmark and render, verify the [Step 12 record](production-review.md#record-the-result) beside the finish review, or in `source.audit_directory` for an episode animated in Blender. Handle stale or missing records there. A standalone diagnostic, camera trial or timing probe does not count as an export.

1. **Format and look.** Use the [settings table](story-and-voice.md#reference-channel-and-settings) and the Step 7 look on [Fast EEVEE](blender.md#set-lighting-and-render). In-flight episodes keep their approved raster, frame rate and range. Use Cycles only when the user asks for Cycles video, which still needs the budget gate. Each output frame is one render: constant frame rate, never frame-blend filters (`minterpolate`, `tblend`, `framerate`).
2. **Render by shot.** Use the [direct-by-shot helper](../scripts/render_fast_eevee_shots.py). It renders each approved scene and camera range with the VSE off and the compositor’s File Output nodes muted, checks picture routes against the take (or the audit manifest and world-state ledger), runs the [render-graph picture checks](prepreview-audit.md#render-graph-picture-checks), and blocks any checked frame above **1,500,000 evaluated triangles**. Frames are 8-bit RGB **PNG**. On macOS run any render longer than a few minutes under `caffeinate -i -w <pid>` and keep the lid open: idle sleep stalled the Secrets Are Heavy render for two hours. Quote project paths, which may contain spaces, in render and encode scripts. Three.js tracks interpolate linearly across an in-shot camera cut, so motion blur on the last frame before each cut samples the camera and crowd moving toward the next shot. That frame shows a ghost crowd or an in-between view, whatever the blur position. Render those cut frames with motion blur off: the helper does this at every cut of a Three.js take. For other scripts get the cut list from `measure_short.py` or a camera-jump scan, then check that each one matches its own shot. Secrets Are Heavy v2 had this at frames 1125, 1400, 1801, 2481 and 3224.
3. **Benchmark before export.** On a representative heavy shot, render one warm-up frame and **ten consecutive timed frames** at production settings to the production destination. Project the local time from seconds per frame, PNG writes included, times the inclusive frame count (`end - start + 1`). The cap is **2 hours (7,200 s)** for the full frame count. Over the cap, stop. Diagnose with the reported probe times, triangle totals and shadow key, comparing a render copy with a suspect collection culled or the key’s shadows off. Show the findings and offer 720 × 1280 upscaled by the caption pass (re-save the raster, set the plan `resolution`, repeat the Step 11 checks), fewer samples (6 or 4), or the `reference` or `fast` look. Expect the default `photoreal` look to exceed the cap on a heavy set. Ask before rendering over the cap. Rerun it after any scene, settings or destination change. After the heavy-shot benchmark, export times up to six frames in every shot, adds each shot at its own speed and stops before drawing if the total is over the cap. It rechecks at shot boundaries, stretching the rest when finished shots ran slower than measured, and saves progress if it stops.
4. **Encode.** Write a contiguous six-digit PNG sequence, check for missing or unreadable frames, and encode BT.709 H.264 at the approved constant frame rate. `--audio` muxes the [master](#master-and-gate-the-short), made before export and starting on the first exported frame.
5. **Check every frame for render faults** with the steps below. Then [burn the captions](#burn-the-captions) and run the gate.

The shot renderer clears temporary camera bindings before setting the approved camera. It checks scene and camera at render and write time for each drawn frame, including the benchmark. A mismatch blocks acceptance of that span. Keep the same checks in episode-specific paths. Compare the rendered picture with the approved view if a shot looks frozen. Resolve the camera route before changing the animation.

Let the approved picture count determine the output length. Pad a short audio tail and avoid `-shortest`. The helper checks the decoded frame count with FFprobe before promoting the partial file. Match the captioned delivery count to the approved range too.

### Find and redraw broken frames

Blender sometimes draws a face blank or speckled for a few frames, and the same file comes out clean the next time. It happened five times on Dad Dives Into Lava, twice of them in the final export. A second render of the cut shows it, and the reviewed Step 11 preview is one. Do this after every full export of a Three.js cut, before burning captions. The comparison takes about a minute.

1. Compare the export with its reviewed preview.

   ```sh
   uv run "$HOME/.codex/skills/kreelux/scripts/frame_faults.py" 05_output/export 04_three/qa/step11/preview \
     --out 05_output/check
   ```

2. Look at every close-up on the sheets, worst first. The export is above the preview. Different blur, grain, sparks and thin ropes are normal: Lava had 339 moments and two faults, both among the first seven. A face or object that is blank, speckled or missing in the top picture is a fault. If only the bottom picture is broken, the fault was in the preview and nothing needs redrawing. The same fault can fill several close-ups.
3. Redraw only the frames you confirmed, with the saved file that the plan names in `source.blend`. The tool repeats the finish review and picture checks, draws up to two good frames on each side as proof, and builds a corrected copy with its own `video.mp4`. It never changes the export. Do not edit a PNG in the corrected copy: unchanged frames are links to the export. If a frame beside the span does not match, nothing is replaced. Look at both pictures, widen the span if the fault is longer, and use a new `--output`.

   ```sh
   "$BLENDER" -b 04_three/finishing.blend --factory-startup --python-exit-code 1 \
     -P "$HOME/.codex/skills/kreelux/scripts/redraw_frames.py" -- --plan 04_three/qa/step11/plan.json \
     --export 05_output/export --spans 1306-1309 2051-2054 --audio 05_output/master.wav --output 05_output/corrected
   ```

4. Compare `05_output/corrected` with the preview again, into a fresh folder, because a redraw can go wrong too. Burn the captions on the corrected `video.mp4`. Log the frames, the result and the lesson code `EEVEE_FACE_FAULT` with the Step 13 incidents.

A fault that is there again after a redraw is not a render fault. It is in the cut: treat it as a [visible problem](finish-line.md#sort-what-was-found).

### Prepare the render plan

For a [named delivery preset](production-fidelity.md#delivery) carry the same delivery, resolution and fps into the review manifest and render plan. Recheck protected caption lanes after reframing. Use the matching format and fps flags when measuring the master.

Keep a JSON render plan beside the cut, with exact scene, view layer, camera, key-light and excluded collection names from the saved `.blend`. Bind each shot to its `scene_block_id` in the [world-state ledger](prepreview-audit.md#world-state-continuity-ledger). Shots have inclusive `start` and `end` frames and together cover the export range without gaps or overlaps. `fps` must equal the approved, saved frame rate. Choose `benchmark_shot` from the heavier shots; `benchmark_start` defaults to its first frame, and the warm-up and timed frames stay inside it. `geometry_frames` adds frames where geometry or visibility peaks.

Every plan names `"resolution"`, `"look"` and `"samples"`. The defaults are `[1080, 1920]`, `"photoreal"` and `8`; an in-flight episode names its approved values. The resolution must equal each scene’s audited, saved raster, or the helper stops. The looks are `"photoreal"`, `"reference"` and `"fast"`, as in the [look tiers](blender.md#set-lighting-and-render). A two-shot example:

```json
{
  "source": {
    "blend": "cut.blend",
    "world_state": "../world_state.json",
    "audit_manifest": "shot_manifest.json",
    "audit_directory": "qa/take-02"
  },
  "fps": 24,
  "resolution": [1080, 1920],
  "look": "photoreal",
  "range_start": 1,
  "range_end": 120,
  "samples": 8,
  "benchmark_shot": "S002",
  "benchmark_start": 81,
  "shots": [
    {
      "id": "S001", "start": 1, "end": 60, "scene_block_id": "auditorium-show",
      "scene": "School", "view_layer": "ViewLayer", "camera": "S001 Camera",
      "shadow_key": "Auditorium Key", "cull_collections": ["Courtyard Trees"]
    },
    {
      "id": "S002", "start": 61, "end": 120, "scene_block_id": "courtyard-exit",
      "scene": "School", "view_layer": "ViewLayer", "camera": "S002 Camera",
      "shadow_key": "Courtyard Sun", "cull_collections": ["Auditorium", "Audience"],
      "geometry_frames": [107]
    }
  ]
}
```

`inspect` checks mappings and evaluated geometry without writing frames; `benchmark`, the default, checks timing only.

Run the full-quality frame sequence through `export` after the [finish line](finish-line.md) with [Checkpoint 3](prepreview-audit.md#checkpoint-3-climax-contact-sheet) and the Step 12 record pass on the same saved revision. An episode animated in Blender needs strict `prepreview` and `review` in `source.audit_directory` instead of the finish line. Apply this order to rerenders and episode-specific render scripts as well. Use the reviewed range, shot order, cameras and culling. A partial-preview receipt is valid only for its excerpt. The export helper benchmarks and writes `video.mp4` to a fresh take folder after the gate passes.

For a camera-trial still, run `--mode trial --camera-trial S001 'Balcony Camera'` with the same plan and a fresh output directory. The still is the shot midpoint unless `--trial-frame` names another. The trial keeps the shot’s scene, layer, Scene Block and culling, and checks occupancy, framing, sign fit and overlays. No slates.

```sh
blender -b '/path/to/cut.blend' --python-exit-code 1 \
  --python "$HOME/.codex/skills/kreelux/scripts/render_fast_eevee_shots.py" -- \
  --plan '/path/to/render_plan.json' --output '/path/to/new_take' \
  --mode export --audio '/path/to/master.wav'
```

### Burn the captions

Burn single-word captions from the locked words with [burn_captions.py](../scripts/burn_captions.py), on every workprint and on the master. Its style matches the reference. Each word appears `--lead-frames` (default 2) before it is spoken and holds until the next, so pauses never blank. `--sfx` takes `{"text", "start"}` rows so spoken sound words are captioned too. It keeps the rendered size; `--size` upscales with Lanczos. Audio is copied unchanged. It refuses an existing output and writes `<output>.captions.json`.

```sh
uv run "$HOME/.codex/skills/kreelux/scripts/burn_captions.py" take-03/video.mp4 \
  --words 03_audio/take-02-words.json --sfx 03_audio/sfx-captions.json \
  --output 05_output/final.mp4
```

### Master and gate the Short

1. **Mix and master the sound** with [master_audio.py](../scripts/master_audio.py) before export. New Shorts pass `--music 03_audio/music.json` from [scene music](scene-music.md), which sets every level, silence and lift. `--bed`, `--bed-under` (default 8 dB) and `--bed-dip START-END[:DB]` are for an approved existing mix or a recreation. Keep SFX sparse: a frame-0 boom (ocean: a stereo whoosh under the first second), the signature sound in the longest pause, fall impacts, rumbles under ominous lines. [Place sounds](scene-music.md#build-it-at-the-start-of-step-4) such as crickets or wind stay quietly under these and are not extra effects. Output runs to the end of the voice or SFX, or to the film’s end with `--music`, with no fade; a shorter bed or song is refused. The 4×-oversampled limiter starts 0.5 dB below `--true-peak` (default −1.0). The helper measures a temporary stereo AAC encode at the renderer’s 192 kb/s and adjusts headroom for measured overshoot within four total passes. Check `result` and `aac_192k` in `<output>.master.json`. Stop on a failed peak or WAV loudness outside ±0.5 LU of `--target-lufs` (default −10.5). The actual mux, especially at another bitrate, still needs the final measurement.

   ```sh
   uv run "$HOME/.codex/skills/kreelux/scripts/master_audio.py" --voice 03_audio/take-02-pitch.wav \
     --music 03_audio/music.json --sfx 03_audio/sfx.wav --words 03_audio/take-02-words.json \
     --output 05_output/master.wav
   ```

2. **Export** the picture with `--audio` set to that master, [check its frames](#find-and-redraw-broken-frames), then burn the captions at the rendered size.
3. **Gate the master.** It must exit 0; review warns with the user. The one exception is voice checks the user [accepted when the take was locked](story-and-voice.md#voice-and-alignment): if those are the only failures and their values are the same, report them and don't ask again. Measure our master, never a re-encode; it takes minutes.

   ```sh
   uv run "$HOME/.codex/skills/kreelux/scripts/measure_short.py" 05_output/final.mp4 \
     --words 03_audio/take-02-words.json --captions 05_output/final.mp4.captions.json \
     --profile reference --out qa/final-measure.json
   ```

   The reference profile checks the [settings table](story-and-voice.md#reference-channel-and-settings) targets, unique frames (at least 99%) and audio; each check passes, warns or fails. `colour_label` warns when the file does not say BT.709, which makes some players show other colours. Correct the label without encoding again: `ffmpeg -i in.mp4 -c copy -color_trc bt709 -bsf:v h264_metadata=transfer_characteristics=1 -movflags +faststart out.mp4`. An episode on the fast-cut or ocean profile passes `--profile fast-cut` or `--profile ocean` instead. Episodes started before this profile use their approved profile or `--profile none`.

   **Delivery scorecard.** With the final master, captioned encode and existing measurements, confirm speech intelligibility, accent timing, true peak, phone readability and synchronization. Reuse unchanged Step 11 evidence and update affected or pending [scorecard rows](retention-scorecard.md#when-to-score) against the delivery revision. Append the result and evidence to `qa/review_log.md` before preservation. Show the user the editorial score out of 100 and its verdict when complete, otherwise state the assessed points and missing evidence. This does not modify the bound Step 12 record, replace encode checks or require an extra render.

4. **Refresh the records.** Run [`--preserve`](production-review.md#keep-records-outside-the-video-project) on the reviewed take to keep the latest log and saved final measurements available after archiving. If export revealed a confirmed problem, include the cumulative list of Step 13 incidents using the [mistake fields](production-review.md#record-the-result) with `detected_step` set to 13 for new export findings. From the skill folder run `python3 scripts/production_review.py "/project/qa/take-02" --preserve --post-export < /path/to/export-issues.json`. The input is a JSON array. Retain previous codes for that take, including any historical Step 11 export entries exactly as saved. The command saves observations in the independent lesson annotations and refreshes Graphify and the report. These findings count for recurrence across titles. The earlier Step 11 performance measures stay unchanged.

## Write the title

1. Identify the Short’s main viewer interest and one or two search phrases for its story, genre and language. Compare wording with authorized channel search insights when available, labeling any data you cite.
2. Refine the Step 2 title against the finished cut. Lead with the unusual rule, the problem or the prop that matters, with the important words early. Kreelux’s usual title is three to six words with one fitting emoji; the reference profile favors about three that compress the first spoken line. If the title is open, show a recommended title and one distinct alternate. Keep an approved title unless the user asks for a revision.
3. Write no description (user, 2026-12-12). Library music never needs a credit, because only “No attribution required” songs are used. If another asset or a song the user supplied needs one, ask the user how to give it before uploading. Do the same when a [game or brand owner's rules](story-and-voice.md#script-and-cue-inventory) ask for a notice, such as “not an official product”. A yes covers that Short only.

## Choose YouTube tags

- **No hashtags (user, 2026-12-12).** Put no `#` terms in the title, description or captions.
- **YouTube tags.** Show a separate comma-separated list of plain keyword phrases for the Tags field: relevant names, topics or genuine spelling variants. Save the approved tags with the title. [YouTube video tags](https://support.google.com/youtube/answer/146402)

## Release the approved Short

**Collect the release choices.** First ask the user to play the master once, with sound. On Dad Dives Into Lava nobody had, and the upload was stopped halfway, made private and replaced with new music. Use the approved title and target channel in the first question; resolve an open channel first. Ask unanswered questions in order with the host’s choice tool or numbered options. An explicit choice for this Short is the answer. Wait for a submitted choice for visibility and audience. Show the answers you plan to give in the user's name in the same message, such as YouTube's AI-use and paid-promotion questions, not after posting. For a schedule, get the date and time first, using Asia/Tokyo when the time zone is open. [YouTube audience settings](https://support.google.com/youtube/answer/9527654) · [YouTube visibility settings](https://support.google.com/youtube/answer/157177)

**Upload the approved master.** Start when the YouTube action is authorized, visibility and audience are resolved, and `final.mp4` is verified. Use the signed-in YouTube Studio session through supported browser tools and verify the channel. Check for an existing draft or release of this master first, and link the observed video ID to the channel and the master’s checksum. After an uncertain upload or save, find that ID or draft before retrying. Enter the agreed title and tags, with no hashtags; leave the description empty. Set the confirmed audience and complete applicable disclosures. Let YouTube’s copyright check finish before making it public. If it names a song, [swap the music](scene-music.md#swap-the-music-on-a-finished-video) and upload that version instead. Resolve other blocking processing or checks results within the authorized scope.

**Big files need the user’s hand.** Claude in Chrome adds files up to 10 MB, and the Google Drive connection up to about 7 MB (both seen in December 2026). For a master or a ZIP, open the upload window on the right channel or folder, select the file in Finder, and ask the user to drag it in. Give the file's full path in the same message. If the upload needs a different file name, copy the file with `cp -c`, because the Claude desktop app refuses to show a hard link in Finder. For two sites, open both upload windows first and ask once. Then do the rest. If two versions share a file name, compare the uploaded sound with both before saving.

**Add no cover or description (user, 2026-12-12).** Do not upload a custom thumbnail or pick a cover frame; leave the platform's default and an empty description.

**Set and verify visibility.** Save Private for “Keep it private” and Public for “Publish it now.” For a schedule, count the channel’s scheduled releases in the selected time zone and use a future slot under the limit of two per local date. If the date is full, use the next date with room when the user allowed flexibility, or ask which slot to use. Recheck the count before saving, excluding this Short if it is being moved. Reopen the entry and verify visibility, audience and any schedule date, time and time zone. Verify playback for a public release. Share the observed link and status. [YouTube scheduling controls](https://support.google.com/youtube/answer/1270709)

## Cross-post the approved Short

The brand name everywhere is **This Town Makes No Sense**. Post only to accounts with a verified URL below. If the URL says "not set up", skip that platform and say so.

| Platform | Account URL |
|---|---|
| Facebook Page | https://www.facebook.com/thistownmakesnosense (verified 2026-12-11) |
| Instagram | Skipped by the user (2026-12-11); not set up |
| X | Skipped by the user (2026-12-11); not set up |
| TikTok | Skipped by the user (2026-12-11); not set up |

**Facebook and Instagram post together (user, 2026-12-11).** Upload the video once as a reel on the Facebook Page, through the Page composer or Meta Business Suite, with sharing to the linked Instagram account turned on. Before posting, check that the selected Instagram is the This Town Makes No Sense account and never Replay Radar or a personal profile. While the table marks Instagram skipped, post to Facebook alone without asking about Instagram. Once it is set up, if it isn't linked or verified, post nothing and ask. Afterward verify both posts. If Instagram fails, report it and don't upload Facebook again.

After the YouTube release, ask which of the verified accounts should get this Short, then show each caption. If it carries a library song, say in that same question that YouTube does not state whether the licence covers other sites. Post only with the user's approval. Check the signed-in account against the table and look for an existing post of this master first. Reuse the newest approved version (`final.mp4`, or the [swapped copy](scene-music.md#swap-the-music-on-a-finished-video) such as `final-02.mp4`), use the title as the caption, and add no cover, and use each platform's own visibility, audience and AI-content controls. Reopen each post, verify it, and record its link in the project note. Facebook turns on automatic captions and remixing by itself. Our captions are already in the picture, so turn the automatic ones off on every reel without asking (user, 2026-12-24). Say with the caption that remixing is on. For a scheduled reel the caption switch is in Meta Business Suite > Content > Scheduled, under the reel's CC icon > Manage captions. Translated subtitles are a separate switch. Afterward reopen the reel and check that its date, time and text are unchanged.

**Say where the scheduled reel shows.** Link Meta Business Suite > Content > Scheduled, or the Page dashboard's Planner. The dashboard's Content Library > Scheduled said “No scheduled posts” for a reel that was scheduled correctly (2026-12-24). Warn the user not to schedule it again from there.

## Archive the editable project

**Package and verify.** After the approved master and the confirmed release or schedule, archive only with authorization. Verify the Drive account, destination and sharing. Preserve relative paths and include the editable scene and dependencies, rebuild scripts, narration and stems, captions, master, review takes, YouTube package, and production records and credits. For Three.js episodes include editable motion source, snapshot inputs, package lock, build command, take JSON, packed GLB, event data, interactive review, world samples, mapping scripts, binding evidence and the finished Blender file. Verify that paths resolve after restore. Record how to restore shared dependencies. Keep credentials out. Include downloaded songs only in a private archive. If anyone else can open it, keep `music.json` and leave the songs out. Make a manifest of relative paths, byte sizes and SHA-256 checksums. Check the package locally, then verify the remote copy against the checksums, downloading to compare bytes when Drive has no matching checksum. Reconcile uploads by Drive ID after an uncertain result.

**Keep the package small.** Leave out superseded takes, preview and final PNG frames, test stills and `node_modules`, and list them with their sizes in the manifest. Keep the final take, everything it was built from, the finished `.blend`, every approved master and a copy of this skill, which keeps changing. Search the final scripts for any older take they still read. Dad Dives Into Lava went from 33 GB to 2.6 GB, in five ZIPs that unpack into one folder.

**Prove the restore on a copy.** Unpack every ZIP into a fresh folder, compare all checksums, run `npm ci` and the episode’s own `verify.mjs` there, and open the `.blend` to confirm that every picture is packed. Never run `verify.mjs` in the original for this, because it can rewrite review files. For the upload, show the user a folder that holds only the files to drag. On Lava two small files that were already on Drive went up twice.

**Record the restore path and the lessons.** Refresh and verify the [independent review copy](production-review.md#keep-records-outside-the-video-project) before cleanup, including when resuming an older archive step. Keep `~/Documents/ChatGPT/Kreelux Records/` outside the package and all removal paths. Read back a project note or receipt with the independent review path, YouTube and Drive links, release status, verification date, manifest and restore instructions, outside the cleanup paths. In Roblox Second Brain, save it in the project note. Before any local deletion, copy `qa/*.md`, the Step 12 findings from the matching `production_review.json` and a summary of the repair ledger (attempts per shot and failure code) into that note.

**Clean up if authorized.** If anything is missing, modified or unverified, keep the full local project until it is resolved. Reverify the archive, then recheck the exact project-owned paths against the manifest before moving local copies to Trash. Keep shared files in place, and use local-only removal for synced files so the cloud copy stays. Update the receipt, refresh the project’s Graphify index when applicable, and report the archive link, verification and cleanup result.

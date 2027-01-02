# YouTube Shorts title and tags

## Render and encode the Short

**Videos without a planned Blender finish** are [drawn by Three.js](three-finish.md#step-13-draw-the-film), captions and sound included. Continue at item 3 of [the master and the gate](#master-and-gate-the-short), and use items 1 and 2 only to make or change the mix. The rest of this section is for episodes with a Blender finish.

**Step 13.** Before the production benchmark and render, verify the [Step 12 record](production-review.md#record-the-result) beside the finish review, or in `source.audit_directory` for an episode animated in Blender. Handle stale or missing records there. A standalone diagnostic, camera trial or timing probe does not count as an export.

1. **Format and look.** Use the [settings table](story-and-voice.md#reference-channel-and-settings) and the Step 7 look on [Fast EEVEE](blender.md#set-lighting-and-render). In-flight episodes keep their approved raster, frame rate and range. Use Cycles only when the user asks for Cycles video, which still needs the budget gate. Each output frame is one render: constant frame rate, never frame-blend filters (`minterpolate`, `tblend`, `framerate`).
2. **Render by shot.** Use the [direct-by-shot helper](../scripts/render_fast_eevee_shots.py). It renders each approved scene and camera range with the VSE off and the compositor’s File Output nodes muted, checks picture routes against the take (or the audit manifest and world-state ledger), runs the [render-graph picture checks](prepreview-audit.md#render-graph-picture-checks), and blocks any checked frame above **4,500,000 evaluated triangles**. Frames are 8-bit RGB **PNG**. On macOS run any render longer than a few minutes under `caffeinate -i -w <pid>` and keep the lid open: idle sleep stalled the Secrets Are Heavy render for two hours. Quote project paths, which may contain spaces, in render and encode scripts. Three.js tracks interpolate linearly across an in-shot camera cut, so motion blur on the last frame before each cut samples the camera and crowd moving toward the next shot. That frame shows a ghost crowd or an in-between view, whatever the blur position. Render those cut frames with motion blur off: the helper does this at every cut of a Three.js take. For other scripts get the cut list from `measure_short.py` or a camera-jump scan, then check that each one matches its own shot. Secrets Are Heavy v2 had this at frames 1125, 1400, 1801, 2481 and 3224.
3. **Benchmark before export.** On a representative heavy shot, render one warm-up frame and **ten consecutive timed frames** at production settings to the production destination, PNG writes included. The helper then times up to six frames in every shot and adds up all shots, each at its own speed and with its loading. The cap is **4 hours (14,400 s)** for this sum (user, 2027-01-01), and the heavy shot alone never stops a film. Over the cap, stop. Read the `Speed` lines and lighten the slowest shot first. The benchmark shot counts at least at its benchmark speed, which can be slower than its `Speed` line. Diagnose with the reported probe times, triangle totals and shadow key, comparing a render copy with a suspect collection culled or the key’s shadows off. Show the findings and offer 720 × 1280 upscaled by the caption pass (re-save the raster, set the plan `resolution`, repeat the Step 11 checks), fewer samples (6 or 4), or the `reference` or `fast` look. A heavy set at the default `photoreal` look fits when the Mac does nothing else: Part 3 of the Minecraft family series was forecast at 2.6 hours. With other work on the Mac it took 5.5 hours, and the recheck would have stopped it with about three quarters of the pictures done, had its cap not been lifted. Ask before rendering over the cap. Rerun it after any scene, settings or destination change. Preview and export make the same forecast before they draw. They recheck it at shot boundaries, stretching the rest when finished shots ran slower than measured, and save progress if they stop. The `Triangles` lines also say how many of them lie inside the picture. That number stops nothing.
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
3. Redraw only the frames you confirmed, with the saved file that the plan names in `source.blend`. The tool repeats the finish review and picture checks, draws up to two good frames on each side as proof, and builds a corrected copy with its own `video.mp4`. It never changes the export. Do not edit a PNG in the corrected copy: unchanged frames are links to the export. If a frame beside the span does not match, nothing is replaced. Look at both pictures, widen the span if the fault is longer, and use a new `--output`. A finished Step 11 preview is repaired the same way: pass its folder as `--export`, with the preview's plan and audio.

   ```sh
   "$BLENDER" -b 04_three/finishing.blend --factory-startup --python-exit-code 1 \
     -P "$HOME/.codex/skills/kreelux/scripts/redraw_frames.py" -- --plan 04_three/qa/step11/plan.json \
     --export 05_output/export --spans 1306-1309 2051-2054 --audio 05_output/master.wav --output 05_output/corrected
   ```

4. Compare `05_output/corrected` with the preview again, into a fresh folder, because a redraw can go wrong too. Burn the captions on the corrected `video.mp4`. Log the frames, the result and the lesson code `EEVEE_FACE_FAULT` with the Step 13 incidents.

A fault that is there again after a redraw is not a render fault. It is in the cut: treat it as a [visible problem](finish-line.md#sort-what-was-found).

### Prepare the render plan

For a [named delivery preset](production-fidelity.md#delivery) carry the same delivery, resolution and fps into the review manifest and render plan. Recheck protected caption lanes after reframing. Use the matching format and fps flags when measuring the master.

Keep a JSON render plan beside the cut, with exact scene, view layer, camera, key-light and excluded collection names from the saved `.blend`. Bind each shot to its `scene_block_id` in the [world-state ledger](prepreview-audit.md#world-state-continuity-ledger). Shots have inclusive `start` and `end` frames and together cover the export range without gaps or overlaps. `fps` must equal the approved, saved frame rate. Choose `benchmark_shot` from the heavier shots; `benchmark_start` defaults to its first frame, and the warm-up and timed frames stay inside it. Set `benchmark_start` to the busiest moment of that shot, because its speed there counts for the whole shot. If only a part of a long take is that slow, give the part its own shot in this plan. `geometry_frames` adds frames where geometry or visibility peaks.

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

Burn single-word captions from the locked words with [burn_captions.py](../scripts/burn_captions.py), on every workprint and on the master. Its style matches the reference. Each word appears `--lead-frames` (default 2) before it is spoken and holds until the next, so pauses never blank. `--sfx` takes `{"text", "start"}` rows so spoken sound words are captioned too. It keeps the rendered size; `--size` upscales with Lanczos. Audio is copied unchanged. For a silent ending, `--until SECONDS` takes the last word off the screen at that time. It refuses an existing output and writes `<output>.captions.json`.

```sh
uv run "$HOME/.codex/skills/kreelux/scripts/burn_captions.py" take-03/video.mp4 \
  --words 03_audio/take-02-words.json --sfx 03_audio/sfx-captions.json \
  --output 05_output/final.mp4
```

### Master and gate the Short

1. **Mix and master the sound** with [master_audio.py](../scripts/master_audio.py) before export. New Shorts pass `--music 03_audio/music.json` and `--room 03_audio/room.json` from [scene music](scene-music.md): the music plan sets every level, silence and lift, and the room plan puts the sound of each place under the whole film. A [new video](targets.md#film-and-sound) stops here when a second lies empty under the voice. `--bed`, `--bed-under` (default 8 dB) and `--bed-dip START-END[:DB]` are for an approved existing mix or a recreation. Keep SFX sparse: a frame-0 boom (ocean: a stereo whoosh under the first second), the signature sound in the longest pause, fall impacts, rumbles under ominous lines. [Place sounds](scene-music.md#build-it-at-the-start-of-step-4) such as crickets or wind stay quietly under these and are not extra effects. Output runs to the end of the voice or SFX, or to the film’s end with `--music`, with no fade; a shorter bed or song is refused. The 4×-oversampled limiter starts 0.5 dB below `--true-peak` (default −1.0). The helper measures a temporary stereo AAC encode at the renderer’s 192 kb/s and adjusts headroom for measured overshoot within four total passes. Check `result` and `aac_192k` in `<output>.master.json`. Stop on a failed peak or WAV loudness outside ±0.5 LU of `--target-lufs` (default −10.5). The actual mux, especially at another bitrate, still needs the final measurement.

   ```sh
   uv run "$HOME/.codex/skills/kreelux/scripts/master_audio.py" --voice 03_audio/take-02-pitch.wav \
     --music 03_audio/music.json --room 03_audio/room.json --sfx 03_audio/sfx.wav \
     --words 03_audio/take-02-words.json --output 05_output/master.wav
   ```

2. **Export** the picture with `--audio` set to that master, [check its frames](#find-and-redraw-broken-frames), then burn the captions at the rendered size.
3. **Gate the master.** It must exit 0; review warns with the user. The one exception is voice checks the user [accepted when the take was locked](story-and-voice.md#voice-and-alignment): if those are the only failures and their values are the same, report them and don't ask again. Measure our master, never a re-encode; it takes minutes.

   ```sh
   uv run "$HOME/.codex/skills/kreelux/scripts/measure_short.py" 05_output/final.mp4 \
     --words 03_audio/take-02-words.json --captions 05_output/final.mp4.captions.json \
     --profile continuous --out qa/final-measure.json
   ```

   The profile checks the [settings table](story-and-voice.md#reference-channel-and-settings) targets, unique frames (at least 99%) and audio; each check passes, warns or fails. `colour_label` warns when the file does not say BT.709, which makes some players show other colours. Correct the label without encoding again: `ffmpeg -i in.mp4 -c copy -color_trc bt709 -bsf:v h264_metadata=transfer_characteristics=1 -movflags +faststart out.mp4`. For the default continuous edit, verify uninterrupted movement through reactions and the timed reasons for cuts. Only for an approved [hybrid](hybrid-camera.md) edit use `--profile hybrid` and verify the tracking and insert frame totals. Select `--profile film`, `--profile fast-cut` or `--profile ocean` for the corresponding alternate styles. Keep `--profile reference` for an episode approved with the original narrator-only long-take settings. Episodes started before this profile use their approved profile or `--profile none`.

   Always pass `--words`, because without it nobody checks the pauses and the ending. In every video a film that stops before its last word fails, and no reason excuses that. For a [new video](targets.md#film-and-sound) it also checks how long the picture stands still, how much the camera moves, the pauses and how soon the film ends. `camera-moves` decides whether the camera moves enough, so `camera_moving` only warns here. `--hold 61.0-62.5` names the one freeze of plan 08. It repeats its picture, so 96 to 99% unique frames only warn. A written [reason](targets.md#target-stop-line-and-reason) lets a miss pass. A file that lies outside its episode counts as new, so add `--rules old` for an older one or a calm Short.

   **Delivery scorecard.** With the final master, captioned encode and existing measurements, confirm speech intelligibility, accent timing, true peak, phone readability and synchronization. Reuse unchanged Step 11 evidence and update affected or pending [scorecard rows](retention-scorecard.md#when-to-score) against the delivery revision. Append the result and evidence to `qa/review_log.md` before preservation. Show the user the editorial score out of 100 and its verdict when complete, otherwise state the assessed points and missing evidence. This does not modify the bound Step 12 record, replace encode checks or require an extra render.

4. **Refresh the records.** Run [`--preserve`](production-review.md#keep-records-outside-the-video-project) on the reviewed take to keep the latest log and saved final measurements available after archiving. If export revealed a confirmed problem, include the cumulative list of Step 13 incidents using the [mistake fields](production-review.md#record-the-result) with `detected_step` set to 13 for new export findings. From the skill folder run `python3 scripts/production_review.py "/project/qa/take-02" --preserve --post-export < /path/to/export-issues.json`. The input is a JSON array. Retain previous codes for that take, including any historical Step 11 export entries exactly as saved. The command saves observations in the independent lesson annotations and refreshes Graphify and the report. These findings count for recurrence across titles. The earlier Step 11 performance measures stay unchanged.

## Write the title

1. Identify the Short’s main viewer interest and one or two search phrases for its story, genre and language. Compare wording with authorized channel search insights when available, labeling any data you cite.
2. Refine the Step 2 title against the finished cut. Lead with the unusual rule, the problem or the prop that matters, with the important words early. Kreelux’s usual title is three to six words with one fitting emoji; the film and long-take profiles favor about three that compress the first spoken line. If the title is open, show a recommended title and one distinct alternate. Keep an approved title unless the user asks for a revision.
3. **Write a description for every Short (user, 2026-12-25).** Open with the premise as a hook, then name two to four of its wildest moments. Ask for a one-word comment, using a word viewers hear in the film. Add about five hashtags. Put any required notice last. Use only what happens in the film, and tease its secret without giving it away. Show it with the title and tags. A long-form video gets one only when the user asks.
4. **Credits and notices.** Library music never needs a credit, because only “No attribution required” songs are used. If another asset or a song the user supplied needs one, ask the user how to give it before uploading. Do the same when a [game or brand owner's rules](story-and-voice.md#script-and-cue-inventory) ask for a notice, such as “not an official product”. A yes covers that Short only.

## Choose YouTube tags

- **Hashtags go only in the [description](#write-the-title).** Put no `#` terms in the title or in the captions burned into the picture.
- **YouTube tags.** Show a separate comma-separated list of plain keyword phrases for the Tags field: relevant names, topics or genuine spelling variants. Save the approved tags with the title. [YouTube video tags](https://support.google.com/youtube/answer/146402)

## Release the approved Short

**Collect the release choices.** First ask the user to play the master once, with sound. On Dad Dives Into Lava nobody had, and the upload was stopped halfway, made private and replaced with new music. Use the approved title and target channel in the first question; resolve an open channel first. Ask unanswered questions in order with the host’s choice tool or numbered options. An explicit choice for this Short is the answer. Wait for a submitted choice for visibility and audience. Show the answers you plan to give in the user's name in the same message, such as YouTube's AI-use and paid-promotion questions, not after posting. For a schedule, get the date and time first, using Asia/Tokyo when the time zone is open. [YouTube audience settings](https://support.google.com/youtube/answer/9527654) · [YouTube visibility settings](https://support.google.com/youtube/answer/157177)

**Upload the approved master.** Start when the YouTube action is authorized, visibility and audience are resolved, and `final.mp4` is verified. Use the signed-in YouTube Studio session through supported browser tools and verify the channel. Check for an existing draft or release of this master first, and link the observed video ID to the channel and the master’s checksum. After an uncertain upload or save, find that ID or draft before retrying. Enter the agreed title, [description](#write-the-title) and tags. Set the confirmed audience and complete applicable disclosures. Let YouTube’s copyright check finish before making it public. If it names a song, [swap the music](scene-music.md#swap-the-music-on-a-finished-video) and upload that version instead. Resolve other blocking processing or checks results within the authorized scope.

**Big files need the user’s hand.** Claude in Chrome adds files up to 10 MB, and the Google Drive connection up to about 7 MB (both seen in December 2026). For a master or a ZIP, open the upload window on the right channel or folder, select the file in Finder, and ask the user to drag it in. Give the file's full path in the same message. If the upload needs a different file name, copy the file with `cp -c`, because the Claude desktop app refuses to show a hard link in Finder. For two sites, open both upload windows first and ask once. Then do the rest. If two versions share a file name, compare the uploaded sound with both before saving.

**Add no cover (user, 2026-12-12).** Do not upload a custom thumbnail or pick a cover frame; leave the platform's default.

**Change the text of a live post.** Replace only the text the user approved. Typing a hashtag can leave a list of suggestions open, so close it and read the whole text again before saving. Then reload the post on each site and check the text, title and visibility.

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

After the YouTube release, ask which of the verified accounts should get this Short, then show each caption. If it carries a library song, say in that same question that YouTube does not state whether the licence covers other sites. Post only with the user's approval. Check the signed-in account against the table and look for an existing post of this master first. Reuse the newest approved version (`final.mp4`, or the [swapped copy](scene-music.md#swap-the-music-on-a-finished-video) such as `final-02.mp4`), use the approved [description](#write-the-title) as the caption, add no cover, and use each platform's own visibility, audience and AI-content controls. On Facebook the title goes in the Title field and the description in the description box. A public reel shows only the description, so a reel with that box empty showed viewers no words at all (checked 2026-12-25). For a video without a description, type the title in that box too. Reopen each post, verify it, and record its link in the project note. For a scheduled reel do this again once it is live. Open it with View reel on Facebook and read the link from the address bar. The post ID in Business Suite does not work as a reel link, and Copy link replaces what the user had copied. Facebook turns on automatic captions and remixing by itself. Our captions are already in the picture, so turn the automatic ones off on every reel without asking (user, 2026-12-24). Say with the caption that remixing is on. For a scheduled reel the caption switch is in Meta Business Suite > Content > Scheduled, under the reel's CC icon > Manage captions. Translated subtitles are a separate switch. Afterward reopen the reel and check that its date, time and text are unchanged.

**Say where the scheduled reel shows.** Link Meta Business Suite > Content > Scheduled, or the Page dashboard's Planner. The dashboard's Content Library > Scheduled said “No scheduled posts” for a reel that was scheduled correctly (2026-12-24). Warn the user not to schedule it again from there.

## Archive the editable project

**What belongs in it.** After the approved master and the confirmed release or schedule, archive only with authorization. Verify the Drive account, destination and sharing before packing, because the answer decides about the songs: include downloaded songs only in a private archive. If anyone else can open it, keep `music.json` and leave the songs out. Preserve relative paths and include the editable scene and dependencies, rebuild scripts ([`11_finish/rebuild/`](finish-line.md#step-11-prove-one-saved-file)), narration and stems, captions, master, the final take and its review records, YouTube package, and production records and credits. For Three.js episodes include editable motion source, snapshot inputs, package lock, build command, take JSON, packed GLB, event data, interactive review, world samples, mapping scripts, binding evidence and the finished Blender file. Record how to restore shared dependencies. Keep credentials out.

**Keep the package small.** Leave out superseded takes, even reviewed ones, preview and final PNG frames, test stills and `node_modules`. Keep the final take, everything it was built from, the finished `.blend`, every approved master and a copy of this skill, which keeps changing. Dad Dives Into Lava went from 33 GB to 2.6 GB, in five ZIPs that unpack into one folder.

The [Actions & Stuff library](actions-library.md) has its own recovery copy. The skill snapshot excludes `assets/actions-and-stuff/` and `assets/actions-motion/`, including the sound bank, controller traces and catalogs. The shared Minecraft Wiki fallback library also stays out. Keep the episode sound event log, cue sheet, rendered effects stem and source receipt. Preserve only the working copies needed to restore the episode. Never move, archive, link or delete the shared originals during episode packaging or cleanup.

[`archive_project.py`](../scripts/archive_project.py) does the packing. It replaces the scripts written by hand for the first three archives. The receipt below is the project note in Roblox Second Brain, or a file outside the project if there is no vault.

```sh
K="$HOME/.codex/skills/kreelux/scripts"; A="/path/Video Title - Drive archive"
BLENDER="/Applications/Blender.app/Contents/MacOS/Blender"
python3 "$K/archive_project.py" list "/path/Video Title"
python3 "$K/archive_project.py" pack "/path/Video Title"
mkdir "/path/unpacked copy"
for z in "$A/Drag these to Google Drive/"*.zip; do ditto -x -k "$z" "/path/unpacked copy"; done
python3 "$K/archive_project.py" compare "/path/unpacked copy" "$A"
```

1. **Write the two lists** in the episode's `qa/archive.json`: which ZIP takes which folder, and what stays out and why. The format and good default ZIP names are at the top of the script. If others can open the archive, leave out the songs folder too.
2. **Run `list` until you can explain every line.** Read the folders under each reason to stay out. Then check who names each left-out folder: old plans and logs are normal, a script or note about the final film is not. On My Family Has Never Played, `snd-r2` looked like a test folder, but the final sound effects were made from it. Names built inside code and text files over 3 MB are not searched, so also search the final scripts for older takes. `list` finds common API keys but no passwords, so look for those yourself.
3. **Pack.** `pack` stops if a key is found, a folder cannot be read or the project changes meanwhile. It reads every file back, adds the skill, and writes `Archive Manifest.json` with the size and SHA-256 of every file that went in and the path of every file that stayed out. To pack again, move the old or unfinished archive folder aside.
4. **Prove the restore on the copy.** Run `compare` on the folder that holds the unpacked episode. In its folder with `package-lock.json`, normally `04_three`, run `npm ci`, then the episode's own check, such as `node verify.mjs` or `node check.mjs`. Never run that check in the original for this, because it can rewrite review files. If there is none, say so in the receipt. Then open the copy's `.blend`. Both lists must be empty:

```sh
"$BLENDER" -b finishing.blend --factory-startup --python-exit-code 1 --python-expr "import bpy; print('NOT PACKED:', [i.name for i in bpy.data.images if i.source in {'FILE','TILED','SEQUENCE','MOVIE'} and not i.packed_file], 'LINKED:', [l.filepath for l in bpy.data.libraries])"
```

5. **Write `Restore Instructions.md`** beside the manifest: how to unpack, `compare`, `npm ci`, the program versions, shared dependencies, where the main files are and any songs to get again from `music.json`. Delete your unpacked copy.
6. **Upload.** Upload the manifest and the instructions yourself, as plain files and not as Google Docs. Then show the user `Drag these to Google Drive`, which holds only the ZIPs. On Lava two small files that were already on Drive went up twice. The user's upload of 1.6 to 1.8 GB can take an hour, so ask them to keep the Mac awake and the Drive tab open until Drive says it is complete.
7. **Check the upload.** List the Drive folder, look for duplicates, and compare every size with the local file. After an uncertain upload, find the file by its Drive ID before trying again. Drive's connector shows sizes and no checksum, and equal sizes only prove that nothing was cut short. Ask the user once whether that is enough for now or whether to download the ZIPs and compare every byte. Write in the receipt which one was done. Sizes alone never allow deleting the local copy of an archived file.

**Record the restore path and the lessons.** Refresh and verify the [independent review copy](production-review.md#keep-records-outside-the-video-project) before cleanup, including when resuming an older archive step. Keep `~/Documents/ChatGPT/Kreelux Records/` outside the package and all removal paths. Read back a project note or receipt with the independent review path, YouTube and Drive links, release status, verification date, manifest and restore instructions, outside the cleanup paths. In Roblox Second Brain, save it in the project note. Before any local deletion, copy `qa/*.md`, the Step 12 findings from the matching `production_review.json` and a summary of the repair ledger (attempts per shot and failure code) into that note.

**Clean up if authorized.** If anything is missing, modified or unverified, keep the full local project until it is resolved. Before moving archived files to Trash, compare the downloaded ZIPs byte for byte, then run `compare` with the folder that holds the original project and its archive folder, to see what changed since. Left-out files are on no other disk: show the user that list from the manifest, with sizes and what it takes to make them again, before moving any. Keep shared files in place, and use local-only removal for synced files so the cloud copy stays. Update the receipt, refresh the project’s Graphify index when applicable, and report the archive link, verification and cleanup result.

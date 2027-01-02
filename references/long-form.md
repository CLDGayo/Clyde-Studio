# Long form

For [delegated goals](goal-review.md) keep the same film-wide checkpoints. Review the joined movie, sound and captions, log one film decision and continue without a personal reply unless reserved. Bind each chapter to its own validated hashes using the same goal reference. Never attribute these decisions to the user.

Only for a run whose Step 1 answer is long form. The user's standing choices still apply: Three.js builds, animates, fixes, [finishes and renders](three-finish.md); Clyde leads; music by taste; title and tags only; no live preview. A supplied source is [followed as given](story-and-voice.md#follow-what-the-user-gives-you) and may keep more of its own length.

A long film is made as Short-sized chapters and joined without re-encoding. A failure or a fix then costs one chapter, not the film.

## Settings

| Setting | Long form |
|---|---|
| Length | 5 minutes unless the user names another. Never pad. Over 15 minutes needs a phone-verified YouTube account |
| Picture | `16:9`, 1920 × 1080, 24 fps, drawn by Three.js. Write `delivery` and `resolution` in every plan |
| Chapters | 60–90 s each, except that a heavy chapter (crowds, water, lava) stays at 50 s, because wide pictures took 15–18% longer to render than upright ones |
| Words | 140–150 a minute including pauses: about 700–750 for 5 minutes, 1,120–1,200 for 8. Keep Clyde's normal reading speed, about 182–190, and add about 14 s of pauses a minute before timing the words |
| Cuts | Use 6–14 cuts a minute as a guide, slower in calm scenes and faster in comedy and action. Keep reactions on the continuous path. |
| Camera | Default to continuous tracking in each chapter (`--profile long`). Aim for movement in at least 70% of frames. Ease into a hold for dialogue or emotion within the take. Use `long-hybrid` or `long-film` only when explicitly selected or previously approved. |
| Sound | −14 LUFS. Music and place sounds as far under the voice as in [scene music](scene-music.md) |
| Captions | Current style. The user judges them in Step 9 |

The pace numbers come from one 9-minute video without audience data. They are choices, so they only warn. The [targets for new Shorts](targets.md) are only notes here too, in the whole film and in each chapter.

## Story

Show one chapter table with the beat table: length, place, what Clyde wants, what goes wrong, what is different afterwards, last line. Put the premise in the first sentence and the main goal by 0:30. The mission changes near the middle, a real loss comes at 65–78% and the climax at 80–87%. Then show what changed.

Try three filler tests on the table and the script:

- Remove a chapter. If the ending still works, cut it.
- Chapters must connect with “so” or “but”, never “and then”.
- Swap two chapters. If nothing breaks, raise the stakes in the later one.

For a supplied source, its events, order and ending win. The tests only report.

The user gave two standing yeses on 24 December 2026, for long form only. Don't ask again:

- Once a chapter's final video is finished and checked, delete that chapter's loose pictures.
- Once a newer version replaces a draft, delete the old draft's pictures.

Deleting is permanent, and getting pictures back means rendering again. Give the free space from `df -h` with the beat table.

## Folders

`Film Name/` holds the script, `03_audio/` (one `music.json` with its songs, one `room.json` with its place sounds), `shared/` (cast, places and the look), `qa/` and `05_output/` (each join, with the joined voice and words). Also directly in `Film Name/`, `Film Name - Chapter 1/` and so on are normal project folders. Keep the film name in each folder name, because the review library files records by folder name.

**Once for the film:** story and chapter table with the voice and its credit limit, the [whole film plan](whole-story-plan.md), cast, places, Checkpoint 1, the rough film, the final-look film with one climax sheet, captions, sound, upload and archive. Never add an approval per chapter.

**Once per chapter:** its own `02_script/spoken.txt`, `02_script/Cue inventory.md` and `01_formula/beat-table.md`, with words and times counted from the start of the chapter, narration file and word times, five plans and receipt, take, GLB under 380 MB, finish file, Step 12 record and render. A chapter counts as its own cut with its own repair ledger. The film gets two repair rounds. Record a round in the ledger of every chapter it touches. For new goals first reserve the batch once in the film’s `qa/repair-attempts.sqlite3` with chapter-qualified shots. The film ledger sets the cap even if the two rounds touch different chapters. Preserve previous consumption on resume.

## Steps

- **2–3.** Check the whole script, filler tests included, then record the draft voice, one file per chapter with the same voice and settings. State the credits for the whole film in Step 1. End each chapter on a cut to a new shot inside a pause. Measure each voice with `measure_short.py --profile long` by default. [Join the voices](#join) so the user can listen straight through.
- **Plans.** Write one page per chapter and validate every chapter's plans. Show the script, the joined voice and all the pages in one message and ask for one yes that names every chapter. Save those words in each receipt. Plan the songs for the whole film. Songs never loop, so no cue is longer than its song.
- **4–8.** Build cast and places once in `shared/`. Each chapter exports only what it uses.
- **9.** Make each chapter's rough cut, join them, add the film's music and show one movie. Ask for timestamped comments, where it got boring, and whether the captions suit a wide film. Wait for the answer.
- **10.** Repair and capture again only the chapters that need it.
- **11.** Finish Chapter 1 first and reuse its materials, light and colour settings. Compare the last picture of each chapter with the first of the next. Join the previews and show the film once. Put every fix-or-ship choice in that message.
- **12.** Save each chapter's record. Put `performance` only in the last one, for the whole film, so the film counts as one video. Change Kreelux itself only after the last chapter is rendered.
- **13.** [Render one chapter at a time](#render-and-clean-up-each-chapter), then join and master. Judge it at full-screen size.
- **14–15.** Unchanged, once for the film. Call it a video, not a Short.

Give the 100-point score once for the film and say that it was made for Shorts.

## Join

Run from the film folder. Every list names the chapters in film order.

```sh
K="$HOME/.codex/skills/kreelux/scripts"
# Step 3: voice only. Steps 9, 11 and 13: add --video, and use a new folder each time.
uv run "$K/join_chapters.py" 05_output/join-01 --voice C1.wav C2.wav --words C1.json C2.json \
  --sfx C1-sfx.wav C2-sfx.wav --video C1.mp4 C2.mp4
# Steps 9 and 13. In Step 9, join each chapter's review/video.mp4, which has no captions yet.
uv run "$K/burn_captions.py" 05_output/join-01/picture.mp4 --words 05_output/join-01/words.json \
  --output 05_output/captioned.mp4
uv run "$K/master_audio.py" --voice 05_output/join-01/voice.wav --words 05_output/join-01/words.json \
  --music 03_audio/music.json --room 03_audio/room.json --sfx 05_output/join-01/sfx.wav \
  --video 05_output/captioned.mp4 --output 05_output/final.wav --target-lufs -14
uv run "$K/measure_short.py" 05_output/final.mp4 --words 05_output/join-01/words.json \
  --captions 05_output/captioned.mp4.captions.json --format 16:9 --profile long --out qa/final-measure.json
```

For an approved hybrid or film edit, use `--profile long-hybrid` or `--profile long-film` respectively. Leave out `--sfx` when there are none. Run `caption_faces.py` on each chapter's own rough cut, because it refuses the joined film. A `--protect` file for the film lists every chapter's boxes, numbered from the film's first frame. Record a chapter again if its reported `voice_lufs` is over 1 LU from the others. For the final-look film, give `master_audio.py` the joined `picture.mp4`.

## Render and clean up each chapter

1. Run `df -h`. Start only with room for this chapter's pictures (about 6 GB a minute in Three.js, 3.4 GB in Blender) plus 10 GB. Otherwise stop and tell the user.
2. Draw the chapter and make its silent picture with [`three_film.py` without sound and words](three-finish.md#step-13-draw-the-film), which checks every picture. Save the record with `--preserve`. Only a planned Blender finish exports, runs the broken-frame check and redraws.
3. Only when every check in step 2 passed, list and then delete that chapter's numbered PNGs in the export folder and in any corrected copy, and its older capture and preview pictures. The [standing yes](#story) covers this and step 5. A corrected copy is made of links, so deleting only one of the two frees nothing.
4. Keep every video, GLB, Blender file, sound, plan and report. Keep the small Step 11 preview pictures until the film is delivered.
5. Before that point, list and then delete an older draft's capture and preview pictures once a newer version is accepted. Keep the old draft's video. Never delete the newest set, because the broken-frame check compares the final pictures with it.

If a check fails, delete nothing. Stop and tell the user when space runs short. A fault found after clean-up means rendering that chapter again. If the forecast refuses a chapter, find the heavy shot, then lighten it or ask.

## Swap the music

Change a copy of `music.json` and run the `master_audio.py` command again on `captioned.mp4` with a new output name. No render is needed. The [notice rules](scene-music.md#swap-the-music-on-a-finished-video) stay the same, except that a claim does not block a long video automatically, as it does a Short over one minute. The song's owner can still choose to block it.

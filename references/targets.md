# Targets for a new video

These numbers say what a new Short should reach in its story, its plans, the moving preview and the finished file. They were measured in one SensBlox Short, *String To The Sea*, and tried on two more: *The Ocean Freezes*, with 11 long shots, and *The Ocean Pulls Back*, with 40 shots. They describe what his pictures and sound do. Nobody knows which of them keep people watching, so none of them predicts views.

## Which videos

```sh
python3 "$HOME/.codex/skills/kreelux/scripts/targets.py" EPISODE
```

It prints `new` or `old` and why. A video begun after these targets came in is new. An older one keeps [its own numbers](#older-videos), and only three of the new checks can stop it. A chapter follows its film.

One line in `01_formula/beat-table.md` settles it either way: `Rules: new` or `Rules: old`. A part of a running series whose folder was made earlier counts as old until its story table says `Rules: new`. The other way round, a copy of an older video's folder has today's date and would count as new. Write `Rules: old` into the story table of the copy before you rebuild anything in it.

**A new Short in our calm style keeps the [older numbers](#older-videos)** (user, 2027-01-01). That is the style of our one Short that kept spreading: led by [talk between characters](story-and-voice.md#reference-channel-and-settings), told slowly, with silences where someone reacts. Settle it in Step 1: write `Rules: old` on a line of its own in `01_formula/beat-table.md`, and when you confirm that table, tell the user that this Short is calm and keeps the older numbers. If only the line was forgotten, add it when you notice, and say so. Every other new Short follows these targets: never write `Rules: old` just to get past a miss.

## Target, stop line and reason

Every number has a target. The column **Stops at** says when a miss stops the work:

- **target**: every miss. All three videos reach this number, or it only asks whether something was planned.
- **a number**: only a miss beyond it, because one of his videos misses the target too. Before that line a miss prints as a note. `world-300p`, `world-rise`, `spark-life` and `edge` have such a number for another reason: all his videos reach the target, but only just, and they could only be measured roughly.
- **never**: only one of his videos reaches it, or it could be measured only roughly. A miss is always a note.

A note asks you to look, not to change something. When the work stops, change the story, the shot or the mix. If this video is better as it is, write down why, in the story table, a plan or `qa/review_log.md`:

| Exception | Reason |
| --- | --- |
| places | The whole story happens in one lift |

The first cell is the name of the check. The reason is one honest sentence of at least three words. Show it to whoever approves the video, on the [whole story page](whole-story-plan.md#5-show-it-once) under **Not reached** or with the finished video.

- **Never pad a story to reach a number.** When it follows a source or uses real facts, add no place, creature or action for the count. Write the reason.
- **A calm story led by talk** needs no reasons, because it [keeps the older numbers](#which-videos).
- **Over 240 seconds** every number is only a note, because all three videos are Shorts.

## The numbers

The last three columns are his videos: *String To The Sea*, *The Ocean Freezes* and *The Ocean Pulls Back*. A dash means that the video has nothing of the kind or that it could not be measured from outside. Things counted by eye are close, not exact. P is the height of a person, 1.7 m.

### Story, after Step 2

| Check | What is counted | Target | Stops at | String | Freezes | Pulls |
|---|---|---:|---:|---:|---:|---:|
| `seen` | Words whose thing is in the picture while we hear them, % | ≥ 85 | target | 94 | 91 | 89 |
| `places` | Places. The same place seen again is not a new one | ≥ 8 | target | 14 | 10 | 16 |
| `places-early` | Places that start before 0:30 | ≥ 5 | 4 | 11 | 4 | 8 |
| `places-wide` | Of these, wide and outdoors | ≥ 3 | target | 7 | 4 | 7 |
| `actions` | Sentences in which somebody does something with the body, a minute | ≥ 12 | 7 | 13.8 | 7.3 | 11 |
| `hero-actions` | Of these, done by the hero, in the whole video | ≥ 10 | 7 | 12 | 7 | 9 |
| `action-run` | The longest row of such sentences without talk | ≥ 8 | 3 | 15 | 3 | 8 |
| `talk` | Words somebody says aloud, % | ≤ 20 | target | 11 | 3 | 2 |
| `light-kinds` | Kinds of light and weather | ≥ 12 | 8 | 24 | 8 | 13 |
| `light-changes` | Changes of light a minute | ≥ 6 | 4 | 15.9 | 4.3 | 6.6 |
| `light-longest` | The longest time in one light, seconds | ≤ 25 | 62 | 25 | 37 | 61 |
| `seasons` | Looks of one place within 3 seconds | ≥ 4 | never | 5 | 0 | 0 |
| `last-question` | Seconds before the end at which the last question opens | ≤ 10 | never | 4.5 | none | none |
| `last-thing` | Seconds before the end at which the last new thing is in view | ≥ 3 | target | 5.8 | 7.3 | 4.4 |

### Plans, after Step 3

| Check | What is counted | Target | Stops at | String | Freezes | Pulls |
|---|---|---:|---:|---:|---:|---:|
| `pauses-named` | Pauses over 0.8 seconds with nothing planned in them | ≤ 0 | target | – | – | – |
| `still-shots` | Still shots, % | ≤ 10 | target | 5 | 0 | 0 |
| `second-move` | Moving shots over 2 seconds without a main and a second move | ≤ 0 | target | – | 0 | 0 |
| `views` | Kinds of view, of the 8 that are not `middle` | ≥ 7 | target | 8 | 8 | 8 |
| `middle-views` | Plain middle views, % of all views. In a shot with two views each counts half | ≤ 40 | target | 31 | 23 | 25 |
| `cut-move` | Cuts over which a movement goes on, %, from 8 cuts on | ≥ 25 | never | 34 | 0 | 26 |
| `cut-nothing` | Cuts over which nothing goes on, %, from 8 cuts on | ≤ 15 | never | 14 | 70 | 46 |
| `star-things` | Places without a star thing whose row is full | ≤ 0 | target | – | – | – |
| `star-parts` | Kinds of parts on the plainest star thing | ≥ 9 | 6 | 9 | 6 | 6 |
| `water-rows` | Water without a job: no wave with height, time and load, and no mirror | ≤ 0 | target | – | – | – |
| `waves` | The lowest wave the story talks about, metres. A storm is about 1.7 | ≥ 0.85 | target | 1.7 | – | 10+ |
| `sunny-spots` | Sunny places without two marked spots | ≤ 0 | target | – | – | – |
| `magic-rows` | Magic lights without place, colour and three times | ≤ 0 | target | – | – | – |
| `magic-sparks` | Sparks of the biggest magic light | ≥ 60 | target | 139 | – | 900 |
| `magic-stars` | Moments with a soft glow or a star | ≤ 2 | target | – | – | – |
| `effects` | Effects listed with the name to look for | ≥ 1 | target | – | – | – |

### World, from the scene

| Check | What is counted | Target | Stops at | String | Freezes | Pulls |
|---|---|---:|---:|---:|---:|---:|
| `world-fullest` | Things people know in the fullest view: houses, trees, boats, rocks | ≥ 30 | target | 119 | 205 | 140 |
| `world-rings` | Of these, in each of near, middle and far (0–30, 30–90, 90–200 m) | ≥ 5 | target | 5+ | 8 | 7 |
| `world-wide` | Such things in the emptiest other wide view | ≥ 20 | target | 21 | 35 | 20 |
| `world-far-views` | Views of 2 seconds that open far | ≥ 2 | target | 4 | 7 | 8 |
| `world-50p` | Time with something we know more than 85 m away, % | ≥ 55 | 50 | 67 | 60 | 52 |
| `world-300p` | Time with something more than 510 m away, or the open sea, % | ≥ 35 | 25 | 44 | 37 | 40 |
| `world-rise` | Degrees the land rises behind the people | ≥ 15 | 9 | – | 17 | 23 |
| `world-high` | Seconds of one view from 6 m or higher | ≥ 1.5 | target | 2 | 12 | 4 |
| `shelf` | Things on a shelf that fills a quarter of the picture | ≥ 60 | target | 194 | – | 250 |

### Test frames

| Check | What is counted | Target | Stops at | String | Freezes | Pulls |
|---|---|---:|---:|---:|---:|---:|
| `shade` | Light on a sunny spot against a shaded spot of the same material, times. The middle of all spots | ≥ 4 | 2 | 5.4 | 2.1 | 3.8 |
| `shade-sunset` | The same on the ground at sunset or sunrise, times | ≥ 4 | 2 | 5.2 | – | 2.3 |
| `shade-room` | The best-lit against the darkest part of a room, times | ≥ 8 | target | 52 | – | 31 |
| `magic-light` | Light on what is beside the magic thing, against just before, times | ≥ 2 | target | 2.2 | – | 2.7 |
| `spark-life` | Seconds after which nine in ten sparks are gone | ≤ 0.8 | 1 | 0.4 | – | 0.8 |
| `glow` | Width of the soft glow, times the thing | ≥ 3 | target | 5 | – | 5.3 |
| `star` | Width of the four-armed star, picture heights | ≥ 0.12 | never | 0.15 | – | none |
| `mirror` | How clear and strong a mirror in the water is, 0 to 1 | ≥ 0.6 | 0.2 | 0.66 | 0.38 | 0.27 |
| `edge` | Colour steps between the water at the edge of the picture and further in | ≤ 5 | 7 | 4.2 | 3.8 | 4.7 |
| `wear` | How much the lightness changes over the main side of a star thing | ≥ 2 | never | 2.3 | 1.4 | 1.2 |
| `dust` | Dust specks in front of dark things in a room | ≥ 30 | never | 45 | – | 0 |
| `rain` | Rain streaks in the picture | ≥ 45 | target | 47 | – | 270 |
| `snow` | Flakes in the picture above the captions | ≥ 60 | 30 | 73 | 31–71 | – |
| `wet-ground` | Change of the same ground from dry to wet or white, of 255 | ≥ 30 | 25 | 52 | – | 27 |

### Film and sound

| Check | What is counted | Target | Stops at | String | Freezes | Pulls |
|---|---|---:|---:|---:|---:|---:|
| `camera-moves` | Time the camera moves, % | ≥ 85 | target | 93 | 99 | 99 |
| `stopped` | Time the whole picture stands still, % | ≤ 2 | target | 0.1 | 0.1 | 0 |
| `longest-stop` | The longest such stop, seconds | ≤ 0.5 | target | 0.2 | 0.2 | 0 |
| `all-still` | Seconds in which voice, people and camera all rest, in the whole video | ≤ 0.5 | target | 0 | 0 | 0 |
| `hero-moves` | Time the hero moves while on screen, % | ≥ 60 | never | 71 | 79 | 92 |
| `pose` | The longest time somebody keeps one pose, seconds | ≤ 2.5 | never | 2.3 | 1.5 | 1.5 |
| `pauses` | Pauses over 0.4 seconds | ≤ 23 | target | 3 | 13 | 14 |
| `pause-seconds` | Seconds of pause in all | ≤ 14 | target | 2.9 | 6.3 | 7.6 |
| `long-pauses` | Pauses over 1 second | ≤ 2 | target | 1 | 0 | 1 |
| `ending` | Seconds after the last word | ≤ 1.1 | 2.2 | 0.7 | 2.2 | 1.1 |
| `end-moves` | Seconds in which the last second stands still | ≤ 0 | target | 0 | 0 | 0 |
| `sound-empty` | Seconds with nothing under the voice | ≤ 0 | target | 0 | 0 | 0 |
| `swell` | How much the music rises in the first second of the biggest moment, dB | ≥ 10 | never | 12 | 3.5 | 2.7 |

Only *String To The Sea* reaches the targets for `actions`, `hero-actions`, `light-longest`, `seasons`, `last-question`, `cut-nothing`, `star-parts`, `shade`, `shade-sunset`, `star`, `mirror`, `wear`, `dust`, `wet-ground` and `swell`. Take these fifteen as something to try. None of them stops the work at the target: they stop later or never.

## Tables to fill in

The counts read these tables by their headings. Order and extra columns are free. A table with only dashes says that the video has nothing of the kind, and a missing one is a miss. A time is `C12` (the start of that cue), `C12+1.5`, `0:12.5` or `12.5`. A silent cue can't be used as a time. Once there is a voice, write cues: they move along with a new recording, and seconds have to be corrected by hand.

**Cue list**, `02_script/Cue inventory.md`. It points at the words in `02_script/spoken.txt`, the script with nothing but the spoken words:

| ID | Words | Spoken phrase | Seen | Acts |
| --- | --- | --- | --- | --- |
| C01 | 0-5 | I ran after the red string. | 2 | Clyde |
| C02 | 6-9 | It wouldn't stop pulling. | 2 | - |
| C03 | silent | The gate slams. | - | - |

- `Words` holds the numbers of its first and last word. **The first word of the script is 0.** Every word belongs to a cue, and each sentence in which somebody acts gets a cue of its own.
- `Seen` and `Acts` are explained on the [script page](story-and-voice.md#give-the-camera-enough-to-show). `Acts` holds only names, with commas between them.
- Put what somebody says aloud in “double quotes”. That is how talk is counted.

**Story table**, `01_formula/beat-table.md`:

| Place | Starts | Where | Wide and outdoors |
| --- | --- | --- | --- |
| 1 | C01 | Harbour | yes |

| Light | Starts | Kind | Where | What changes |
| --- | --- | --- | --- | --- |
| 1 | C01 | clear morning | Harbour | - |
| 2 | C09 | rain | Harbour | wet stones, puddles, umbrellas |

| Last question | Opens | New thing we see | On screen from |
| --- | --- | --- | --- |
| Who pulls the string? | C58 | the hand under the sea | C58+0.5 |

`Where` names the place, with the same words in every table. Two lights in a row of the same `Kind` count as one. `seasons` counts the kinds of light in one place that start within 3 seconds, if at least three things stand under `What changes`. A story with a closed ending writes `-` for the question and when it opens, and still names the last new thing.

**Plan 06**, the world:

| Star thing | Where | Story mark | Wear | Shiny part | Stands on | Kinds of parts | Found on Poly Haven and Sketchfab |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Red boat | Harbour | the knot of the string | chipped bow, rust | brass bell | trailer | 11 | two hulls, both too smooth |

| Water | Shot | Wave height | When | What it lifts | Mirror |
| --- | --- | --- | --- | --- | --- |
| Storm wave | S31 | 1.7 m | C40 | the red boat | - |
| Evening pool | S44 | - | - | - | 0.6 |

Every place gets a star thing with every cell filled. `nothing` is an answer to what the search found. A place that we only see from afar says `far`. `Kinds of parts` starts with a number. The water table is asked for when a place, prop or light names a sea, ocean, river, lake, pool, flood or water. Each row has a wave with its height, its time and what it lifts, or a number for the mirror. A wave height is `0.9 m` or `0.5 P`.

**Plan 07**, camera and light. The shot table gets `View` and `Over the cut`, and the light table comes over from the story table with its final times.

- `View`, one or more: `below`, `above`, `straight down`, `through`, `far`, `close`, `shoulder`, `riding`, `middle`.
- `Over the cut` says what goes on from the shot before: `body` when the same person goes on with what they do, `move` when a movement runs through the cut, `thing` when the same object leads the eye or the camera goes on the same way, or `nothing`. The first shot has `-`.

| Sunny place | Sunny spot | Shady spot | Frame |
| --- | --- | --- | --- |
| Harbour | quay wall by the steps | the same wall under the roof | S04+12 |
| Night market | none: the sun is down | - | - |

| Magic light | Shot | At | Colour | Up, hold, down | Sparks | Glow or star |
| --- | --- | --- | --- | --- | --- | --- |
| The string wakes | S05 | his hand | red | 0.1, 0.1, 0.4 | 80 | both |

| Effect | Look for |
| --- | --- |
| Dust in the library window | roomDust |

Every wide outdoor place gets a row in the sunny table. The light on the biggest magic moment gets the sparks, and one or two moments get a glow or a star. Under `Look for` write the name that this video's own code uses, because the [finish gate](finish-line.md#step-11-prove-one-saved-file) looks for it there.

**Plan 08**, movement. The shot table gets `Main move` and `Second move`.

| Pause after | Seconds | What we see in it |
| --- | --- | --- |
| he let go. | 1.1 | The door opens on its own |

| Still shot or hold | Frames | Why |
| --- | --- | --- |
| S17 | all | He finally understands |

Every pause over 0.8 seconds gets a row. `Pause after` holds the last spoken words before it. Each still shot or hold gets a row of its own, with its ID from the shot table and why. It counts as still. A shot that is still from start to end says `all` and needs no moves in the shot table. A hold inside a shot has its film frames, such as 800-812.

## When to count

```sh
K="$HOME/.codex/skills/kreelux/scripts"
python3 "$K/plan_counts.py" story EPISODE --seconds 140
python3 "$K/plan_counts.py" plans EPISODE --words EPISODE/03_audio/take-words.json
```

| When | What counts |
| --- | --- |
| Step 2, with the script | `plan_counts.py story`, with the planned length |
| Step 3, with the draft voice | `measure_short.py --words` for the pauses, and `plan_counts.py story --words` with the real times |
| Before the approval | [`validate_continuity.py`](production-blueprints.md#validate-plans-and-record-approval) runs the count of the plans by itself |
| [Checkpoint 1](three-animation.md#checkpoint-1-in-threejs) | `frame_checks.py` on test frames, `world_scan.py` as soon as a take can be saved |
| Step 9, on the moving preview | [`measure_short.py --preview` and `world_scan.py`](three-animation.md#show-the-movie-first) |
| Step 11 | [`finish_gate.py planned`, `frame_checks.py`, the camera check and the finish gate](three-finish.md#step-11-prove-the-movie) |
| Step 13 | [`master_audio.py` and `measure_short.py`](youtube-packaging.md#master-and-gate-the-short) |

Each prints `pass`, `note`, `miss` or `excused` with the number and its limit, and stops with exit code 1 on a miss. Hand the printed misses on with the review. Never change a limit to make a video pass. The counts look for `Clyde` as the hero. For somebody else add `--hero NAME`, also to `validate_continuity.py`, `world_scan.py` and the motion audit.

**No script measures these.** Plan them, and let the [reviewer of Step 11](finish-line.md#step-11-prove-one-saved-file) look for them:

- The wave in the picture is as high as the plan says. What floats sits in the water, with no gap to see. What falls in raises a mound of about 0.3 m, and its foam stays for at least a second.
- No more than three exact copies stand side by side.
- Each outdoor place is seen once from above its roofs or trees.
- When the weather changes, at least three things on the ground or on people change with it.

## Older videos

A video that began before these targets keeps the numbers it was planned with, and a [calm new Short](#which-videos) is planned with the same ones. That also holds where another page asks a new video for a number, a table or a written reason:

- **Story and world:** no number of words in the picture, talk, places, actions, kinds of light, views or things behind the people.
- **[Film style](film-camera.md) only:** a third of the shots completely still (20–60%), 14–24 cuts a minute, a middle shot of 1.9–3.2 s, a camera that moves 35–85% of the time.
- **Voice:** 145–195 words a minute, up to about 60 pauses over 0.4 s, none longer than 2.5 s.
- **Sound:** music 16 LU under the voice, place sounds in `sfx.wav` or `room.json`, never in both, a planned silence that may be completely empty (with `room.json` for at most 1.5 s), about two seconds of music after the last word, −11 to −10 LUFS.
- **Finish gate:** no world scan or test frames.

**Three checks are for every video**, older and calm ones too, because they have nothing to do with style (user, 2027-01-01):

- The code has a word for every [planned effect](finish-line.md#step-11-prove-one-saved-file), or the review log says why it was left out. Words are not pictures, so look for each effect in the film too.
- The [render forecast](youtube-packaging.md#render-and-encode-the-short) adds up all shots. The heavy shot alone never stops a film.
- The film [does not end before its last word](youtube-packaging.md#master-and-gate-the-short).

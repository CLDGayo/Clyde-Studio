# Scene music

Every new Short gets songs chosen for its story, and the music changes when the story turns. Under them runs the recorded sound of each place, from the first frame to the last, so the film is never empty. Approved episodes and 1:1 recreations keep their sound. Never synthesise, generate or loop music.

**Choosing is your judgement. Measuring only places what you chose.** A matching beat, mood tag or popularity rank is never the reason for a song (user, 2026-12-23).

## Decide what the music should say

Do this after Step 3, before opening the library.

1. Read `~/Documents/ChatGPT/Kreelux Records/music-taste.md` if it exists. The user's own words outrank your taste.
2. **Read the story.** Write one sentence on what it is about under the plot and whose side the music is on. Divide it where the story turns, even inside one long scene, but not at every cut or joke. If a song plays through a turn, say in `music_says` how it changes there, and make it change with another passage or a `shape`.
3. **Say what the music adds.** For each part name whose feeling it carries, usually Clyde's even when he is wrong, and what it tells us that the picture and his words don't. "Danger, so scary music" only repeats the picture. Never announce a twist, laugh at Clyde or ask for tears before the scene has earned them. If there is nothing to add, use no music.
4. **Describe the place.** Name the instruments that belong in this world and the ones that don't. The songs should belong to one film, but need not share an artist or style.
5. **Choose the silences.** Keep the script's own silences from their first moment. Clear the music for a sound viewers must learn or the line that matters most, name what we hear instead, and bring the music back once that lands. Use few. A silence takes away only the music: the sound of the place goes on. Once in a film the place may fall silent too, for at most 1.5 s.
6. **Bring a song back** only when an event has changed what it means, and start it on that event. If the link feels forced, use another song. Two to four songs suit most 2:20 stories.
7. **Find the biggest moment.** In the last third, on the first frame of the biggest thing we show, the music rises together with a deep low sound. Do it once.
8. **Name the sound of each place.** Waves, wind, a street, the hum of a shop. Choose a steady recording, because a gust that dies away leaves a hole. It may repeat. Music never does.

## Choose the songs

In the user's signed-in Chrome open YouTube Studio > Audio library > Music. If that page has no Popular sort or Instrumentals filter, it is the old one: use Creator Music in the same Studio, which has both. Never tell the user a control is missing before checking both pages. Set "No attribution required" and "Instrumentals only", and sort by Popular because the user asked for popular songs. Search past the first page when a less-known song says more, and tell the user. Choose only songs you found there with those terms. Say "popular in YouTube's library". It has no trending list.

For each song compare three different ideas, such as pride, longing and everyday calm, not three similar tunes. Then test your favourite:

- **Strip test.** Remove the beat, mood tag, genre, title, popularity and length from your reason. If nothing is left, you have not chosen yet.
- **Swap test.** If the reason would suit another story, choose again. Question the stock answer, such as whistling for fun or trailer drums for danger.
- **Rival test.** Turn down at least two songs, one of which fits technically. Keep the best of them as the runner-up, and write in plan 07 why it could work and what you expect of it. If none is right, search again.

**Good:** "A plain, stubborn tune plays while everyone laughs at his missing shadow, because Clyde insists he is fine. It stops when he waves and nothing waves back. It returns on the last walk home, when he really is fine. I turned down a brighter song with a perfect stop for the wave, because it made his problem a joke. That this tune feels stubborn is a guess."

**Bad:** "A dark, slow song tagged Dramatic. It suits the empty school and builds for the rescue." This fits any rescue and says nothing about a boy who misses his shadow.

## Say what you know

You cannot hear. Start each song's `basis` with what backs the feeling, not the genre: `heard by the user` and their words, `published` and a link about this recording, `measured`, or `guess`. A title, artist or memory is a guess. Loudness, density and brightness cannot show hope, loneliness or warmth.

Write in `expect` what the song's shape should do, for example "starts bare and fills out in the second half". Check it after the download. If it is wrong, use the runner-up. The measurements cannot hear a singer, so also run speech recognition (faster-whisper) on every downloaded song and use the runner-up if it finds sung words. One approved lullaby was sung from start to finish.

## Write the plan and ask once

Save `03_audio/music.json`. Copy this format, not its story shape:

```json
{
  "point_of_view": "<what the story is about, and whose side the music takes>",
  "least_sure": "<one moment, and what may be wrong with it>",
  "end": 140.0,
  "swell": {"at": 118.0},
  "songs": {
    "home": {
      "title": "Example Song A", "artist": "Example Artist A",
      "file": "music/Example Artist A - Example Song A.mp3",
      "licence": "YouTube Audio Library License - Attribution not required",
      "why": "Small and a little stubborn, like a boy insisting he is fine.",
      "basis": "guess: <what the feeling rests on>",
      "expect": "<what its shape must do in these scenes>",
      "turned_down": [
        {"title": "Example Song B", "why": "Fits every cut, but treats the shadow as a joke."},
        {"title": "Example Song C", "why": "Sad from its first bar, so it gives away that he is lonely."}
      ]
    },
    "search": {
      "title": "Example Song D", "artist": "Example Artist D",
      "file": "music/Example Artist D - Example Song D.mp3",
      "licence": "YouTube Audio Library License - Attribution not required",
      "why": "He is looking, not running, and will not say why. It leaves room for him to admit it.",
      "basis": "guess: the feeling; measured: few notes in the first half",
      "expect": "Starts bare and fills out in the second half.",
      "turned_down": [
        {"title": "Example Song E", "why": "A chase. It would say the school is dangerous, and it is not."},
        {"title": "Example Song F", "why": "Big from the start, so finding the shadow could not grow."}
      ]
    }
  },
  "cues": [
    {"start": 0.0, "song": "home", "line": "my shadow stayed at", "hit": [6.0, 0.0], "fade": [0.01, 0.4],
     "scene": "He pretends losing his shadow is funny.", "music_says": "He is fine. Too fine."},
    {"start": 41.2, "song": null, "line": "nothing waved back", "hear": "wind and one flag rope",
     "scene": "He waves at the wall.", "music_says": "<what losing the music tells us>"},
    {"start": 43.0, "song": "search", "line": "so I went looking", "hit": [71.5, 84.6], "fade": [0.8, 0.3],
     "scene": "He searches the empty school.", "music_says": "He wants it back more than he admits."},
    {"start": 123.1, "song": "home", "line": "we walked home together", "hit": [6.0, 123.1], "fade": [0.03, 0.01],
     "shape": [[138.9, 0], [139.1, 6]], "changed": "He was pretending the first time. Now it is true.",
     "scene": "The same walk home, now with two of them.", "music_says": "He really is fine."}
  ]
}
```

- A cue ends where the next one starts, and the last ends at `end`, the film's length. `song: null` is a planned silence and needs `hear`. A returning song needs `changed`.
- `line` quotes three or more words spoken in that scene, as the word times have them. For a scene with only a word or two, or none, quote the line around or beside it.
- `hit` is [second in the song, second in the video]. The builder slides the song so they meet. Add it after measuring.
- Optional in a cue: `fade` [in, out] in seconds (default [0.03, 0.5]; the last cue needs [0.03, 0.01] for its hard cut) and `shape` as [video second, dB] points. The level holds before the first point and after the last, so one louder moment needs four: `[[44.5, 0], [45, 3], [49, 3], [49.5, 0]]`.
- Optional for the whole film, beside `end`: `under`, how far the music sits below the voice. The default is 12 LU, and 16 LU in an [older video](targets.md#older-videos).
- `swell`, for new videos: `at` is the first frame of the biggest thing, not its loudest point. Add `"file": "sfx/Low thunder.wav"` for a recorded low hit, such as thunder or a deep drum. It is put on that frame, as loud as the voice. Where nobody speaks it rings to its end. Otherwise it fades out before the first word that is spoken later than 1.5 s after that frame. A song of the plan is refused as a hit. Without a hit the song must rise there by itself, or with about 11 dB of `shape` for one second. It may build up to that frame for two seconds, but a rise that is over before it does not count.
- `hole`, only if the place falls silent once: `[95.0, 96.2]`.
- `user_choice` quotes the user when they name a song. It waives the rivals and allows one song throughout.

```sh
K="$HOME/.codex/skills/kreelux/scripts"
uv run "$K/scene_music.py" 03_audio/music.json 03_audio/take-words.json
```

Name the recorded sounds of the places in `03_audio/room.json`, in seconds of the film, the first one at 0:

```json
[{"start": 0, "place": "beach", "file": "room/Waves on sand.ogg"},
 {"start": 41.2, "place": "cave", "file": "room/Cave drip.ogg", "under": 22}]
```

Each sound starts where its place starts and melts into the next. `under` is how far it sits below the voice, 24 LU when left out and never less than 8. The mix checks that over every two seconds of speech, so a place with a quiet scene may need a larger number. Keep the files in `03_audio/room/`, because one from a folder named `music` is refused. Take the recordings from the Sound effects tab of the same YouTube library, from the [Minecraft library](minecraft-sounds.md) for a Minecraft place, or from the user. Never generate one.

The plan check refuses missing or repeated reasons and any that lean on numbers, tags or popularity. Fix a refused choice by choosing again, never by rewording it, unless the flagged word belongs to the story and not the song, as in "Clyde beat him home".

Put the printed scenes in plan 07 with each song's reason and rivals. In the [whole story plan](whole-story-plan.md#5-show-it-once) give every song and runner-up one plain line: why, file name, YouTube Audio Library, and size (about 2.4 MB per minute). List the room sounds and the low hit in one line. Say that approving the plans approves those downloads.

## Build it at the start of Step 4

Download only the approved files into `03_audio/music/`, measure them, check each `expect`, [listen for a singer](#say-what-you-know), then add the `hit` times and mix:

```sh
K="$HOME/.codex/skills/kreelux/scripts"
uv run "$K/scene_music.py" 03_audio/music/*.mp3 03_audio/room/*
uv run "$K/master_audio.py" --voice 03_audio/take.wav --words 03_audio/take-words.json \
  --music 03_audio/music.json --room 03_audio/room.json --output 03_audio/mix-01.wav
```

This first mix has no effects, and the sound of the last place ends with it. Once there is a video, `--video` carries that sound to the last frame. For Minecraft scenes, follow the [Actions & Stuff sound sync guide](minecraft-sounds.md) for selection and frame timing. When the Step 8 action is final, make `03_audio/sfx.wav` and mix again for Step 9. Effects are what somebody or something does: a step, a door, a bird that takes off. The steady sound of the place comes from `--room`. In a silent cue the room goes on and `sfx.wav` keeps only what `hear` names. An older video without `room.json` has its crickets, wind, birds or street hum in `sfx.wav`. `--music` replaces any old bed, so nothing else carries them.

Put a song's own stop, swell or drop on the word or action that earns it. Change songs in a silence, under an action sound or at the end of a sentence. After the final word lift the last cue about 6 dB, then cut hard within a second. In an older video the lift may last about two. Skip the lift in the ocean profile or when the story ends quietly.

Read `mix.music` in `mix-01.wav.master.json`. Move any song stop, big change or silent word that lands in the wrong place. In a new video the command also prints how many seconds have [nothing under the voice](targets.md#the-numbers) and how much the music rises at the `swell`. `Empty at 19.7-23.4 s` names each hole: choose a steadier room sound there or a smaller `under`. If a song is refused for being less than 8 dB under the words, take about 1 dB off that cue with `shape`. Songs often open with a second of nothing, which shows up as a stop at the start of a cue. While someone is talking the music barely moves the loudness range. If it is above 4, mix once without `--music`. Still above 4 means the voice is the cause, so say that and leave the music alone. Otherwise a long stretch without words is the cause, so lift the music there with `shape` or leave it silent.

## Let the user hear it

In Step 9 add `--video` to that second mix and show the copy it makes. `rough-cut.mp4` stays unchanged, because the Blender transfer checks it. Run from the episode folder, with the current take:

```sh
K="$HOME/.codex/skills/kreelux/scripts"
uv run "$K/master_audio.py" --voice 03_audio/take.wav --words 03_audio/take-words.json \
  --music 03_audio/music.json --room 03_audio/room.json --sfx 03_audio/sfx.wav \
  --video 04_three/take-01/review/rough-cut.mp4 --output 03_audio/mix-02.wav
```

List the songs by time with their reasons. Say that you could not listen, and point out your least certain moment. Music changes join the Step 10 batch and use no picture repair round. Save a changed mix and copy under the next number and send that copy with your next message. Use the newest mix in Steps 11 and 13.

For a [delegated goal](goal-review.md), assess the authorized mix and continue. Keep that assessment in the review log. Never use it as personal taste, listening history or permission to download. Only after the user responds, add to `music-taste.md`: date, episode, song, scene, their exact words and what they may mean. One reaction is a clue about one song in one scene, not a rule. No comment is not approval. Never copy that file into this skill, which is public.

## Swap the music on a finished video

The render makes only pictures and the sound is joined on afterwards, so new music never needs a render (user, 2026-12-24). Swap when YouTube or Facebook flags a song or the user wants another one. YouTube [blocks any Short over one minute](https://support.google.com/youtube/answer/15424877) while it has an active copyright claim, so a claim is urgent.

1. Read the notice with the user: which site, which song, which seconds. Never dispute, accept or delete anything without their yes.
2. Copy `music.json` to `music-02.json` and replace only that song, runner-up first. The same tests, check and download approval apply.
3. Mix it onto the finished, captioned video:

   ```sh
   K="$HOME/.codex/skills/kreelux/scripts"
   uv run "$K/master_audio.py" --voice 03_audio/take.wav --words 03_audio/take-words.json \
     --music 03_audio/music-02.json --room 03_audio/room.json --sfx 03_audio/sfx.wav \
     --video 05_output/final.mp4 --output 05_output/final-02.wav
   ```

   This saves `final-02.mp4` only if its picture is bit for bit the same as `final.mp4`. Leave out `--room` if the video was mixed without one. Without `--music` it makes a version with voice, room sound and effects only. For one site, use a name like `final-facebook.wav`.
4. [Gate the new copy](youtube-packaging.md#master-and-gate-the-short) with that section’s step 3 command. Keep `--captions 05_output/final.mp4.captions.json`, because the captions did not change, and use `--out qa/final-02-measure.json`. Then let the user hear it.
5. YouTube [can't replace an uploaded file](https://support.google.com/youtube/answer/55770), so the new version is a new upload with a new link, and views and comments stay behind. If the post already has viewers, first offer YouTube Studio's own [song removal or replacement](https://support.google.com/youtube/answer/2902117), which edits the same post but can’t be undone. YouTube says [Audio Library songs won’t be claimed](https://support.google.com/youtube/answer/3376882), so a claim on one may be a mistake the user can dispute. On Facebook use what the notice offers. Upload, hide or delete only with the user's yes.

Keep the voice, words, `sfx.wav`, `room.json` with its recordings, every `music*.json` and its songs until the user archives the episode.

## When songs are not available

1. Reuse a song already on this Mac whose `music.json` records the licence, if it passes the same tests.
2. In the next message that needs a reply, ask the user to sign in to YouTube Studio in Chrome or put named songs in `03_audio/music/`.
3. Keep working and try again before Step 9. With no music by then, show voice, room sound and effects and say so.

If the plans are already signed, leave plan 07 and its receipt alone and keep the choices in `03_audio/music.json`. Ask once, in the next message that needs a reply, to approve each song and runner-up with its reason, file, source and size.

If the user declines music, record their words and mix without it. Keep `--room`. For a song they supply, check whether its licence needs a credit, because uploads carry none.

The library licence covers monetised YouTube videos but not sharing the music files by themselves. Keep songs in the episode folder and the private archive, never in the skill.

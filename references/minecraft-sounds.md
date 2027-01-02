# Minecraft sound effects

Use Actions & Stuff 1.13 (local file `assets/actions-motion/1.13/sounds-v1/Library.html`) first for new Minecraft videos and missing effects on direct starts and resumes. Keep accepted mixes and explicit silence. Use the installed [Minecraft Wiki library](https://minecraft.wiki/w/Category:Sound_files) for missing effects only. Keep sources local and separate from music, dialogue and release files.

## Select in the existing Steps 4–8 plan

After Step 3, record the audible actions and their contact points in plan 07. Use the [animation trace](actions-library.md#apply-and-check-motion) to identify each active client, variant, controller and alias. Match it to the sound index (local file `assets/actions-motion/1.13/sounds-v1/index.json`). Plan only the sounds needed for the scene. Keep intentional silence and leave room for speech.

```sh
K="$HOME/.codex/skills/kreelux/scripts"
node "$K/actions_sounds.mjs" find 'minecraft:villager_v2 step' SP2
node "$K/actions_sounds.mjs" find 'minecraft:bow xltraw' SP2
node "$K/actions_sounds.mjs" find 'minecraft:drowned wooden_sword' SP2
```

The bank contains 958 original Ogg files. Of these, 238 have timeline cues and 510 have controller cues. Eleven appear in both groups, yielding 737 distinct files linked directly to motion. Another 207 depend on game events. Keep the 11 definition-only and three unbound files searchable. Do not guess their actions. The counts (local file `assets/actions-motion/1.13/sounds-v1/counts.json`) and measurements (local file `assets/actions-motion/1.13/sounds-v1/bank.json`) distinguish recorded evidence from playback decisions.

## Time and mix

At the end of Step 8 use the completed Three.js take clock. Save actual activations and contacts in `03_audio/minecraft-events.json`. A frame is one-based. Convert a zero-based GLB frame by adding one, or use `time` in seconds from zero instead of `frame`. Use one event per activation per actor. The example uses a 24 fps clock.

```json
{
  "fps": 24,
  "frames": 120,
  "profile": "SP2",
  "seed": "market",
  "events": [
    {"actor":"farmer","client":"minecraft:villager_v2","kind":"state","alias":"sfbfzz","state":"lalsxc","frame":10,"gain_db":-3},
    {"actor":"farmer","client":"minecraft:villager_v2","kind":"state","alias":"sfbfzz","state":"yvzior","frame":19,"gain_db":-3},
    {"actor":"archer","client":"minecraft:bow","kind":"timeline","alias":"xltraw","frame":25,"gain_db":-10,"pan":-0.2},
    {"actor":"guard","client":"global","kind":"event","event":"item.iron_spear.attack_hit","frame":65,"gain_db":-10},
    {"actor":"chest","client":"minecraft:chest","kind":"event","event":"open","frame":87,"wiki":"chest_open","gain_db":-12}
  ]
}
```

- **Timeline** — Use the pack’s active animation alias at clip start. Original sound keys are relative seconds. Supply `speed` for constant retiming, `from` for the source in-point, `duration` for an active window in take seconds and `plays` for actual loop passes. If a looping definition omits its period, specify the measured `clipLength`. For variable retiming split the playback into constant-rate spans or record exact event crossings on the take clock.
- **Controller** — Supply the alias and actual state on entry. For an ordinary grounded SP2 villager with the `sfbfzz` branch active, the two alternating states above use `oreville_ans:mobnvn`. Check the selected branch, visibility and distance condition. Use a landing once, even when the held state spans many frames. Preserve distinct simultaneous effects. Set `effect` only when isolating one alias. For duplicate client IDs supply `clientFile` from the trace.
- **Game event** — Use the real action and its exact `variant` when specified by the game. Resolve active conditions in the Three.js production logic. The scheduler consumes explicit activations and does not run the game’s AI or evaluate source expressions. A muted engine event must stay silent. Check for a separate controller replacement before adding a second sound.
- **Selection** — Use per-actor deterministic variation or pin a verified member with `file`, for example `ans:kn`. Levels in `gain_db` are relative to the pack. A game distance multiplier above unity is capped at unity for the offline stem. Event pitch ranges use their midpoint. The original range and variants remain in the index. Pan runs from −1 to 1. Default trim uses the first sample reaching 1% of the clip peak before pitch adjustment. For ambience or intentional lead-in use `"align":"start"`. Use `"muted":true` for intentional silence.
- **Missing sound** — Search `python3 "$K/minecraft_sounds.py" search chest open` or another matching term. Supply a reviewed local Wiki ID in `wiki` or map individual missing effect aliases to IDs in a `wiki` object. Local pack audio wins. An unknown animation or controller needs its binding checked first. Never replace muted, corrupt or unverified audio silently. Leave unavailable cues on the unresolved list and continue independent work.

```sh
node "$K/actions_sounds.mjs" sync 03_audio/minecraft-events.json 03_audio/minecraft-cues.json
python3 "$K/minecraft_sfx_mix.py" 03_audio/minecraft-cues.json --output 03_audio/sfx.wav
```

The [scheduler](../scripts/actions_sound_sync.mjs) can also run in a Three.js build via `schedule(index, plan, wikiIds)` with a set of installed Wiki IDs. Check `unresolved` and `skipped` in the cue sheet. If all cues are silent or missing, skip rendering an empty effects stem. Preserve existing reviewed cue sheets, including Wiki-only projects. Use new numbered filenames for revisions.

The mixer produces a stereo 48 kHz WAV and a `.sources.json` receipt with hashes, source paths or URLs, sample positions, levels, pan and peak adjustment. Pack cues include the source definition, route, actor, pitch and trim. Check onset against picture and listen to the full mix. The mixer trims tails at the film boundary.

- **Step 9.** Use the matching WAV with `master_audio.py --sfx` in the [review mix](scene-music.md#let-the-user-hear-it). Mux to a copy and retain the original rough cut. The caption tools' `--sfx` argument takes text cue JSON. Keep that separate. Check speech clarity, source direction, repeated sounds, contacts and the ending.
- **Step 10.** Retime changed cues against the repaired Three.js take in the same repair batch. Reuse untouched cues and keep voice, songs and effects separate. Preserve review decisions and the two-batch limit.
- **Steps 11 and 13.** Use the reviewed mix for the finish and export. Check the final sync and existing loudness requirements. A music change can reuse the same effects stem.
- **Steps 14 and 15.** Keep source information with the episode. Check applicable use and attribution terms during existing release checks. A Wiki link alone establishes provenance and does not grant a reuse license. Archive the event log, cue sheet, stem and receipt with the episode. Keep the shared library private and out of publication, episode archives and cleanup.

## Maintain the library

The permanent bank is `~/.codex/skills/kreelux/assets/actions-motion/1.13/sounds-v1/`. Step 15 excludes it with the motion library. A same-drive recovery copy lives in `~/.codex/skill-backups/`.

```sh
node "$K/actions_sound_bank.mjs" verify
node "$K/actions_sounds.mjs" verify
```

For missing files only, run the same commands with `build` in place of `verify` in the order shown. These use the verified original pack, installed FFmpeg and the matching animation trace. Preserve changed originals separately. Check the playback catalog (local file `assets/actions-motion/1.13/sounds-v1/Library.html`) and run `node "$K/../tests/test_actions_sounds.mjs"` after recovery.

## Wiki fallback maintenance

The [downloader](../scripts/minecraft_sounds.py) follows the [sound effects](https://minecraft.wiki/w/Category:Sound_effects) branches for mobs, blocks, items, entities, ambience, miscellaneous effects, enchantments and UI. It selects local original Ogg and WAV files. Music, records, note blocks, goat horns, soundtracks, voice-over categories, event packs, spinoffs and historical collections are outside the selection.

```sh
python3 "$K/minecraft_sounds.py" verify
```

Verify uses local hashes. Refresh only for a requested update or a missing effect. Run `scan` to rebuild the list of candidates, check `catalog.json` for scope and exclusions, then run `sync` to fetch missing originals. Resume an interrupted download with `sync`. Run `verify` afterward and check `pending.json` for unresolved entries. The tools use Python 3.9+, FFprobe and FFmpeg on the production Mac.

`index.json` maps stable IDs to file paths, categories, Wiki pages, original URLs, retrieval times, sizes, hashes and audio properties. The [mixer](../scripts/minecraft_sfx_mix.py) checks the source hash before decoding. If a local file or Wiki revision differs, preserve the pinned version and recover a matching original from backup. Never clear the shared folder as part of a retry.

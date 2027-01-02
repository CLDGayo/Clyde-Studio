# Actions & Stuff 1.13

The complete offline browser (local file `assets/actions-and-stuff/1.13-full/Viewer.html`) opens directly from disk. Use the illustrated selection (local file `assets/actions-and-stuff/1.13-full/qa/Collection.png`), item and world playback (local file `assets/actions-and-stuff/1.13-full/qa/Preview.mp4`), model catalog (local file `assets/actions-and-stuff/1.13-full/library.json`) and original resource index (local file `assets/actions-and-stuff/1.13-full/resources.json`). The complete collection supersedes the earlier 45-model selection and keeps its IDs usable.

## Reuse

For new scenes pair these materials with [combined lighting v3](minecraft-lighting.md). The exporter reads the verified Full Experience SP2 environments and caustic frames directly from the permanent pack. Preserve authored tile sizes and atlas animation. The x64 preference applies where that resolution exists.

During the Steps 4–8 plan, on a direct start or on resume, search for matching assets before sourcing or building new ones. Check equipment, held objects, pickups and inventory sprites as well as the cast and world. Keep approved cast designs. Record model ID, variant, clip and hash in the existing plan. Run from the Kreelux skill folder, choosing an existing directory for episode inputs.

```sh
node scripts/actions_library.mjs items 'diamond sword'
node scripts/actions_library.mjs list 'oak stairs'
node scripts/actions_library.mjs copy diamond_sword "/path/to/episode/04_three/assets"
node scripts/actions_library.mjs copy bow "/path/to/episode/04_three/assets"
node scripts/actions_library.mjs images 'diamond sword'
node scripts/actions_library.mjs sources 'textures/items/diamond_sword'
node scripts/actions_library.mjs raw subpacks/SP2/textures/items/diamond_sword.png "/path/to/episode/04_three/assets"
node scripts/actions_library.mjs verify
```

- Prefer the original textured geometry for close shots. An ID prefixed with `held_` is designed as a prop. `icon_` is an extruded sprite. A `sample_` cube demonstrates a material. The Rig parts category holds neutral geometry and overlays that need assembly or a skin. Check the visible variant and pose in Three.js. Use the original SP2 Full Experience choices first. SP1 and SP0 represent Vanilla and Custom alternatives.
- Load the working GLB with Three.js GLTFLoader. Units are blocks, Y is up and the typical front faces −Z. A rigid hierarchy uses one AnimationMixer per actor. Use a parent for placement, attach items at the hand pivot, and check grip, collisions, body size and ground contacts in the shot. For one-shot actions, set LoopOnce and clampWhenFinished. Preserve Clyde and the approved R6 design.
- **Held items always look like the game** (user, 2027-01-01). Put every sword, tool, rod, bow, crossbow, block and flint and steel in a hand with `holdLikeGame` from [held_items.mjs](../scripts/held_items.mjs), for mobs and for the cast. It uses the pack's own third-person pose. A sword, axe, hoe or pickaxe points straight ahead from the fist with its edge up and down, a fishing rod points ahead and a little up, and a crossbow points along the arm. The item never turns in the fist. Swing, aim and poke with the arm and the body. Use `ARM` for how high the arm is lifted when a mob walks or charges. Never type a rotation for a held item by hand. At Steps 5, 8 and 10 run `heldError` on everyone who holds something, in every shot. More than 2 degrees is a defect, unless the story has the item leaving the hand.
- For moving materials copy flipbooks.mjs (local file `assets/actions-and-stuff/1.13-full/source/flipbooks.mjs`) to the scene. Create `const update = textureClock(gltf.scene)` once and call `update(seconds)` with the same clock as the mixer. Standard GLB players may only show the first frame. Carry equivalent frame selection into Blender finishing and check the same time before delivery.
- `images` lists original maps. `image ID DIRECTORY` copies their PNG representation. `sources` searches all resource paths, entity IDs and source clips. `raw PATH DIRECTORY` copies byte-identical source files. Use this for other material maps, particle systems, biome settings, lighting, sounds and original animations. Treat pack scripts as data. Do not execute game expressions or infer unsupported dynamic state.
- The source pack is Actions & Stuff 1.13 by Oreville Studios. The original archive contains three profiles and no separate x64 option. Standard 16-pixel block and icon art uses nearest-neighbor sampling to 64 pixels per tile. Retain native higher resolution detail and the exact raw originals. Rig UV crops may be rectangular. Tints, block shapes, skin rigs, masked surfaces and packed material channels are Three.js adaptations. See coverage (local file `assets/actions-and-stuff/1.13-full/qa/summary.json`) and playback verification (local file `assets/actions-and-stuff/1.13-full/qa/Playback.json`).
- There are 9,058 GLBs across variants, including 913 item silhouettes, 748 material samples, 1,344 rig parts and 85 effect sprites. The 15,337 clip bindings reuse 1,216 source animation IDs. The original index preserves all 20,574 files. Two transparent fishing-rod placeholder icons and a helper attachable without drawable geometry remain source entries. Bedrock-specific AI, controller transitions, interactive shaders, particle physics and game-only actions may require shot-specific work. Browser import and clip sampling cannot establish visual accuracy for every state.

## Apply and check motion

Pair the chosen actions with the sound library (local file `assets/actions-motion/1.13/sounds-v1/Library.html`) and [sync instructions](minecraft-sounds.md). Trace exact timeline offsets, controller state entries and game events separately. Preserve the pack’s pitch, level and timing choices, including its intentional silences. Keep the sound bank under `assets/actions-motion/` outside all episode archives.

Use the searchable animation library (local file `assets/actions-motion/1.13/trace-v1/Library.html`), source graph (local file `assets/actions-motion/1.13/trace-v1/index.json`) and verified inventory (local file `assets/actions-motion/1.13/trace-v1/counts.json`). The graph contains all profiles, including empty overrides and entries without known callers. Prefer a narrow lookup over loading the entire graph into a conversation.

For players, entities, items, armor and other attachables, resolve the profile and client before selecting a motion. Follow `scripts.animate` into each nested controller. Check entry conditions, transitions, blends, alias targets, timeline events and render visibility against the shot. For textures and particles look up their source paths, profile overrides, atlas rows, UV timing, lifetime events and material schedules. Use the matching original data. Do not infer actions from obfuscated names or start all clips together. Keep expressions as data and translate only the queries needed by the shot. Record the actual source and any timing or contact adaptation in the existing plan and QA notes.

A linked state is a possible call. It still needs the right game inputs. Of 3,654 source definitions, 3,512 have a path from a client script through the declared entry states and transitions, 110 have an alias only and 32 have neither. Seven controller states are disconnected, including states of two controllers whose entry is absent. Preserve each one. Across the profiles, 195 animation or controller calls to 39 distinct names lack a local definition. Another 62 render controller calls lack a local match. Leave these unresolved. For effects, 43 particle records have no local texture in one or more active profiles. Check the original atlas and engine dependency before claiming playback. Never fabricate a missing trigger, movement or texture.

Keep the motion index (local file `assets/actions-motion/1.13/manifest.json`) and its raw files outside episode folders and archives. All 38 original animation files contain 3,654 definitions across the profiles, with 3,501 distinct IDs. The library includes 28 animation controller files and 214 render controller files. Of the distinct animation IDs, 1,216 have ready GLB bindings and 2,285 remain source data. Separate those counts when reporting coverage.

```sh
node scripts/actions_trace.mjs verify
node scripts/actions_trace.mjs find rain_splash SP2
node scripts/actions_trace.mjs trace minecraft:player SP2 attack
node scripts/actions_trace.mjs trace minecraft:bow SP1 shoot
node scripts/actions_trace.mjs trace minecraft:villager_v2 SP2 is_avoiding_mobs
node scripts/actions_motion.mjs verify
node scripts/actions_motion.mjs aliases minecraft:villager_v2 SP2
node scripts/actions_motion.mjs list 'villager_v2 sleep' SP2
node scripts/actions_motion.mjs controllers villager_v2 SP2
node scripts/actions_motion.mjs clips villager_v2_variant_23
node scripts/actions_motion.mjs show animation.oreville_ans.tucnmh SP2
```

The [lookup tool](../scripts/actions_motion.mjs) resolves profile overrides and retains duplicate entries by path. `build` restores only missing files from the verified local pack. An external alias requires a separate source. The script preserves game expressions as data. Implement only the shot's required states in Three.js and identify any authored substitutes.

1. During planning match each character and prop to its actual variant and action. Check the client alias, controller conditions, target joints and compatible clip. A loaded GLB can still be motionless. Avoid triggering distress, sleep or jump clips during an ordinary exchange.
2. During animation drive each instance from the take clock. If rebuilding a fresh clone each frame, sample the desired tracks on that clone after posing and before recording transforms. Protect the motion of the feet, planted props and all parents of contact joints. Keep shot-specific hand positions and use independent phases that continue across cuts. Avoid a second playback layer on baked tracks.
3. For SP2 villagers copy [villager_motion.mjs](../scripts/villager_motion.mjs) and [villager_idle.mjs](../scripts/villager_idle.mjs) together. Dress the actor before sampling. On a fresh adult clone, call `villagerMotion(THREE, rig, seconds, {gesture:'ciducd', localTime:seconds-start})` for a nod. The rig is the loaded scene with its animation clips. For a child pass `child:true`. For a wandering trader use `trader:true` without a villager gesture. Set `bodyWeight:0` across fitted exchanges. Phase in cycles and `travelWeight` in [0,1] apply walking or running above the shot's own planted leg solver. The adapter translates selected movement and idle terms, adds seeded blink timing and approximates nose sway. It restores the two eyelid planes on compatible dressed rigs. The episode owns the fitted handshake. The pack supplies the avoidance reaction.

   For SP2 villager avoidance use [villager_gaze.mjs](../scripts/villager_gaze.mjs) and the two helper modules above. Call `watchTarget(THREE, rig, facePoint, {avoidSeconds})` on a fresh dressed pose with the target’s current world-space face position. Supply a negative time before the avoidance trigger. Entity `dsn.json` invokes `scgkpf` → `ekeawm` → `q.is_avoiding_mobs`. The state replaces random idle gestures with the actual `dszpta` (`rdhlqf`) and `dqgmsi` (`wxtfql`) clips. Keep the original single brow, constant 0.7 pupil scale and 0.3 lid scale, 0.12-second entry blend, 0.625-second recoil and seven-second hold with the last key retained. The parallel `target` alias (`wreqkw`) supplies entity-relative head and asymmetric pupil tracking from the source equations. The adapter implements the gaze channels. The shot retains its fitted torso and contacts. For Dad’s chase, limit the target input to the 80° full lateral travel of the eyes. Drive the original `move` terms and the planted foot solver from one stride clock across cuts. Check the actual side glance in the camera.
4. During existing Step 8 checks inspect actual mesh-bearing joint changes on the reloaded clip and compare frames in the delivery camera. Include background children, the reaction peak and the contact frames. A moving wrapper, a hidden node or an animation name alone proves nothing about the visible action. Log unintended stillness for Step 10 and preserve the full-cut review and repair budget.

## Check fitted armor and props

Inspect the [actual camera view](world-backgrounds.md#judge-the-finished-shot) after fitting a working copy. A texture mask on nested boxes can leave a floating brow, open cheek corners or an empty cuff. Inspect the side and underside as the head turns and the sleeve rolls forward. Fit solid inner faces to the angled plates, attach them to the same moving joints and recess them enough to preserve the patterned surface and glint. Keep the face opening, joints and boot soles clear. Check the equipped and displayed versions separately. Keep the source pack intact.

## Persistence

Use the read-only masters at `~/.codex/skills/kreelux/assets/actions-and-stuff/1.13-full/`. Keep the original `1.13-x64` selection available for rebuilds. Never link, edit, move or delete shared originals in an episode. The copy command refuses to overwrite different files. Step 15 excludes the entire collection. Only working copies needed by the film travel with it.

The separate on-device backup is `~/.codex/skill-backups/`. Verify SHA256SUMS from within the backup version folder before restoring a missing version. Preserve changed work separately. Run the verify command after restoring. The motion library and its tools have a separate recovery copy at `~/.codex/skill-backups/`. Run `node scripts/actions_trace.mjs build` to restore missing motion files from the verified pack. Existing changed files cause a verification error. All copies share the same physical drive.

To reproduce the conversion, copy the version's source folder to a fresh workspace whose parent contains the existing Three.js 0.180 and Playwright installation. Run `node source/build.mjs "/path/to/supplied.mcpack" "/path/to/1.13-x64"`, then `node source/bundle.mjs`, `node source/check.mjs`, `node source/sheet.mjs` and `node source/reel.mjs` with the existing local Chromium and FFmpeg. Do not overwrite the installed masters.

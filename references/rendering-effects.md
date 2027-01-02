# Rendering effects

Plan these choices once per location in the existing Steps 4–8 tables. Reuse them on every view and transfer. Select effects that match the material, practical lighting and story. Use the existing checkpoints. Keep approved episodes, the cast, the [continuous camera](animation-and-collisions.md#move-the-camera-in-every-shot) and [Minecraft v3](minecraft-lighting.md) intact.

## Surfaces and motion

Use [surface_fx.mjs](../scripts/surface_fx.mjs) before shader hooks. Keep authored maps first. Add missing channels to selected UV-mapped environment or prop materials, sharing one cloned material per matching surface. Keep faces, clothing, signs and intentional flat colors intact.

```js
import {surfaceDetail} from './surface_fx.mjs'
import {roomDust} from './shelf_kit.mjs'
rock.material = surfaceDetail(THREE, rock.material, {
  seed: 17, size: 128, repeat: [2, 2], strength: .45, roughness: .65, occlusion: .36
})
const dust = roomDust(THREE, {
  min: [-1.1, .2, .15], max: [1.1, 2.6, 2.3], seed: 9,
  views: [{camera, seconds: 0, keepOff: [[.1, .2, .4, .25]]}, {camera: later, seconds: .5}]
})
scene.add(dust.group)
take.controls.push(...dust.controls)
```

- Procedural noise tiles seamlessly. Use a fixed seed and physically consistent UV scale. The tangent normal map adds surface relief. The packed linear map supplies ambient occlusion in red, roughness in green and a neutral metalness multiplier in blue. Preserve existing normal, bump and packed channels. For block tiles use the original pack maps first, then 64 px where appropriate. Inspect seams and grazing highlights.
- **Dust in a room** hangs between the camera and something dark, at least 30 specks in every view with a window or a lamp. `min` and `max` are that box of air. `views` holds a copy of the shot camera for about every half second. `keepOff` holds the faces as shares of the picture, `[x, y, width, height]` from the top left. The specks sink slowly and stay off the faces and the captions. If a view gets too few, the tool stops and says where to put the box. Other particles come from `meshParticles` in [surface_fx.mjs](../scripts/surface_fx.mjs).
- At each animation frame call `dust.sample((frame-start)/fps)` before rendering and baking. Record every named child's position and scale in Three.js vector tracks. The particles use positive scales and reproducible motion. Place them at an actual source and keep them clear of faces and captions. Confirm dust and sparks cast no shadows. Dispose the group after export. Use the same motion for Blender.

## Three.js preview

Set `take.visualEffects` when building a new [offline player](../scripts/three_review.mjs). Select actual GLB node names and omit unused fields. The example shows the [validation scene](../tests/test_preview_fx.mjs). Use the same settings and [previewFX](../scripts/preview_fx.mjs) for direct views. Apply preview-only shaders after exporting the standard GLB. Legacy takes without these settings keep their existing look.

```js
const hdri = 'sky.exr' // local copy next to the take
take.visualEffects = {
  hdri, hdriSha256: createHash('sha256').update(readFileSync(join(takeDir, hdri))).digest('hex'),
  visibleSky: true, strength: .69, rotation: .32, softness: 2.1, exposure: 0,
  mirror: 'Mirror', subsurface: [['Orb', .28]], volumes: [['Shaft', .095]]
}
```

- Use a local 2:1 EXR or HDR panorama. Blender's installed world studio lights include CC0 forest, sunset, city, courtyard and night EXRs. The working file and its SHA-256 bind to the take. Both renderers cap highlights at 8 and keep one shadow key. Match orientation and exposure to the time of day. Use `visibleSky: false` with a staged sky dome or v3 sky. Keep distant scenery as actual geometry, including the 60-block clear range in Minecraft.
- For direct scenes supply `previewFX(THREE, {scene, renderer, resolve, settings, sky, Reflector})`. Resolve names to objects. Use the matching Three.js Reflector addon for a mirror. Decode with EXRLoader or HDRLoader at FloatType, then use `skyTexture(THREE, decoded, isHDR)`. Dispose the returned effects, then the caller-owned sky. For Minecraft keep v3's existing lake, local shafts, grade and sky in charge. Apply selected surface maps before `cinematicLook` and use the HDRI for indirect light. Avoid double grading and duplicate reflection passes.
- Soft shadows use a PCF sample radius. Verify ground contacts at shot scale. A mirror uses a dedicated flat local XY mesh at z=0 with its +Z normal toward the scene. Rotate the mesh into place. A lake uses the v3 water pass. Use a separate named single-material mesh for each preview effect.
- Subsurface scattering is useful for wax, translucent leaves and similar surfaces. Three.js estimates backlighting. Select a closed box oriented along local Y for a light shaft, with its density and optional tint. The preview integrates a soft column within that volume. Blender evaluates actual light scattering. Avoid whole-world fog and check foreground crossings.

## Magic light

When something magic wakes up, everything round it shows it: the hand behind it gets brighter, sparks fly, and in one or two moments of the film a soft glow and a star stand over it. [magic_light.mjs](../scripts/magic_light.mjs) makes the lamp and the sparks. Copy `landscape.mjs` beside it.

```js
import {magicLight} from './magic_light.mjs'
const magic = magicLight(THREE, {name: 'Knot_Magic', at: [x, y, z], color: 0xff3048,
  start: 684, fps: 24, size: .1, reach: .42, star: true})
scene.add(magic.group)
take.controls.push(...magic.controls)
clip.tracks.push(...magic.tracks(take.start, take.end))
magic.sample(take.start) // before the GLB is saved, so the lamp leaves dark
```

- **Place.** `at` lies on the side of the thing that faces the camera. Add the group to the scene, not to a moving hand, or the sparks travel along.
- **Size.** `size` is the width of the thing in metres, about .1 for a knot in a hand. A very thin one lights almost nothing, so raise `strength`. `reach` is how far the sparks fly. `times` are the seconds up, hold and down of plan 07, `[.1, .1, .4]` when left out.
- **Star.** `star: true` adds the glow and the star. They stop at the next cut and while the lamp is behind the camera, so leave the whole moment, about 15 frames, before the cut. More than two in a film look cheap.
- **Frames.** `start` and `magic.sample(frame)` count frames of the film. Don't pass the sparks to `bakeAction`, which would key each of them on every frame.
- **In Blender** `finish_fx.apply` finds every magic light by itself. In its report `behind` names a thing that covers the light and should be `None`. The moving preview of Step 9 shows only the sparks.
- [Mark](#mark-test-frames) skin or cloth that lies in the shade before the moment. Sunny skin has little room to get brighter.

## Mark test frames

For a [new video](targets.md#which-videos) one small file, `EPISODE/qa/marks.json`, says where to look, and a script judges the light, the magic, the water, the weather, the dust and the wear there. Try it on the views of Checkpoint 1. The finished stills or test clips of Step 11 decide.

```json
[{"check": "shade", "for": "Harbour", "picture": "stills/harbour.png",
  "boxes": {"light": [0.72, 0.86, 0.10, 0.03], "shade": [0.28, 0.87, 0.10, 0.03]}},
 {"check": "magic-light", "for": "The string wakes", "video": "stills/string.mp4", "before": 1.20, "at": 1.37,
  "boxes": {"patch": [0.23, 0.60, 0.07, 0.06]}}]
```

```sh
uv run "$HOME/.codex/skills/kreelux/scripts/frame_checks.py" EPISODE/qa/marks.json \
  --json EPISODE/qa/frame_checks.json --sheet EPISODE/qa/marks.jpg
```

- `for` is the first cell of its row in the plan. Every row of the sunny and the magic table needs a mark, and so does every row under **Effect** that names dust. The light with the most sparks also needs `magic-sparks`, and every row that names a glow or a star needs a mark for it.
- One mark in the whole film is enough for the others: `rain` or `snow` with `wet-ground` when the light table has such weather, `wear` when plan 06 has a star thing, `mirror` and `edge` when a water row has a mirror, and `shade-room` when the story table has a place that is not wide and outdoors. The finish gate asks for each. If one makes no sense in this film, write the reason under that check in an [Exception table](targets.md#target-stop-line-and-reason).
- A box is `[x, y, width, height]` as shares of the picture, from the top left, and at least 0.01 wide and high. **Look at the sheet:** a box on the wrong wall gives a fine number for nothing.
- Use pictures without captions, and a short clip for sparks and dust.

| Check | What to mark |
| --- | --- |
| `shade`, `shade-sunset`, `shade-room` | `light` and `shade`: the same material in the sun and in the shadow. For a room its best-lit and its darkest part. Not in rain, snow or dusk |
| `magic-light` | `patch`: skin or cloth beside the thing, `before` and `at` its brightest moment. If it moved, also `patch before` |
| `magic-sparks`, `spark-life` | Only the clip of the biggest magic moment. `at` is when the burst starts, `until` comes before the next cut |
| `glow`, `star` | `thing`: close round the glowing thing. For a string, a short piece of it |
| `mirror` | `thing`: what stands over the water. The box ends at the waterline |
| `edge` | `water`: a strip of plain water that reaches the edge of the picture |
| `wear` | `side`: the main painted or metal side of the star thing |
| `dust` | Only the clip, half a second around `at` |
| `rain`, `snow` | Only the picture. Take a moment in which they fall in front of the sky or something else smooth. Glittering water, planks and block patterns look like flakes to the script, so look at the picture yourself |
| `wet-ground` | `ground`: the same patch, with the dry picture as `before` |

The worst mark counts, except for `shade`, where the middle one does. Run it again after a changed still, because the finish gate compares the pictures.

## Blender finish

Only for an episode whose approved plans name it. New videos use [the Three.js finish](three-finish.md).

In Step 11 use [finish_fx.apply](../scripts/finish_fx.py) once on a fresh verified transfer after any Minecraft adapter and before [configure_scene](../scripts/fast_eevee_scene.py). Set the sky, the haze and the lens glare before it. Glare that comes later spreads over the star of a [magic light](#magic-light). Use the approved inputs and Blender coordinates. For [dark shade](blender.md#design-lighting-around-story-time) lower `strength`. Verify the sky orientation at a landmark. A Three.js Y rotation of +0.32 matched a Blender texture rotation of −0.32 around Z in the test.

```python
o = scene.objects
report = finish_fx.apply(
    scene, hdri=take_dir / "sky.exr", visible_sky=True, strength=.69, rotation=-.32,
    soft_key=o["Key"], subsurface=[(o["Orb"], 0, .28, .04)],
    occlusion=[(o["Plinth"], 0, .35)], planes=[((0, 0, 0), (0, 0, 1), 12)],
    volumes=[(o["Shaft"], .095)], exposure=0)
```

- Keep imported normal and roughness links. Apply mapped AO only where glTF has parked the Occlusion input. Use restrained strength alongside Fast GI. Set scattering weight and scale in metres on the chosen slot. Retain linked shaders and the approved cast.
- Use the selected Sun for soft shadows at 0.53° with jitter in photoreal EEVEE. Keep hard keys at 0°. Match each planar probe to the actual reflective surface point, normal and half extent. Keep shadows and reflections stable through the move. Use a dedicated closed volume mesh from Three.js for local volumetric light.
- Use AgX Medium High Contrast with exposure in stops. Match skin, sky and lamp highlights across cuts. Preserve the 180° shutter for continuous shots, the cut-end blur guard and any approved film exceptions. Check action edges, subtitles, contact, flare, horizon and reflected animation during existing full-cut review and at production resolution. Repair animation only in Three.js.

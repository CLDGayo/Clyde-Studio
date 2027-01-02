# Minecraft lighting v3

Use **combined v3** for new Minecraft sets, direct previews and episodes. Kreelux combines the supplied Actions & Stuff 1.13 Full Experience (SP2) environmental settings and textures with its own SEUS PTGI HRR 3-inspired lighting. This is a Three.js implementation with a Blender finishing adapter. Preserve existing approved takes and their local settings. Other series keep their established lighting.

## Plan and prepare

At the joint Steps 4–8 plan or a direct start, identify the key direction, sky visibility, colored lights and cues, solid terrain coverage, lake level and depths, shot cuts and mood. Record the preset ID, HRR source hash, SP2 source hash, biome, solar time, moon phase, sky access and distant landmarks in the lighting plan. Use the existing scene and motion for every comparison. Use the existing reviews. Keep Clyde, textures, camera and timing locked for lighting comparisons.

From the installed skill, export a fresh settings path to the private working episode. The [exporter](../scripts/minecraft_look.py) verifies the original HRR ZIP and base preset (local file `assets/shader-packs/seus-ptgi-hrr-3/profile.json`). Its [SP2 reader](../scripts/minecraft_sp2.py) checks the original local mcpack and resolves 89 biome definitions against lighting, atmosphere, fog, grading and water tables. FFmpeg decodes the 32-frame grayscale caustic atlas and the pack’s sun and eight-phase moon textures. Fresh v3 exports include `environment.celestial.revision` equal to `1`. Earlier v3 exports retain their original fog and sky. The exporter checks the resulting digest and rejects changed files at existing paths. Keep the derived JSON private. Only rendered pictures travel to the release.

```sh
K="$HOME/.codex/skills/kreelux"
python3 "$K/scripts/minecraft_look.py" --export "$EPISODE/04_three/minecraft-look.json"
```

The default ID is `kreelux-minecraft-hrr3-sp2-x64-v3`. To reproduce prior lighting, use `--version v2` and a separate output file. Preserve matched local modules on existing projects. If either source fails verification, use the intact private recovery copy and verify before proceeding.

For v3 and v2, copy [minecraft_cinematic.mjs](../scripts/minecraft_cinematic.mjs), [minecraft_voxels.mjs](../scripts/minecraft_voxels.mjs), [minecraft_lake.mjs](../scripts/minecraft_lake.mjs) and [minecraft_film.mjs](../scripts/minecraft_film.mjs) together to the episode's Three.js module folder. Resolve their sibling imports in offline bundles. Prefer 64 px tiles when present. Preserve native texture resolutions, atlas layouts, material channels, texture clocks and source animation. Keep the original [v1 renderer](../scripts/minecraft_look.mjs) paired with v1 JSON only for prior episodes or the previous side of an A/B test. Never silently fall back to v1.

## Steps 6 through 10 in Three.js

Use the episode's Three.js instance. Tested with r180 and WebGL2 float render targets. Stage the key, sky fill and lights first. For a fresh set choose `afternoon` or `grotto` as a starting point. Aim the key target and fit the shadow camera to the action. For a custom key position omit `stageMinecraft`. V3 clears outdoor distance fog, preserves cave fog and adjusts the key color, key energy and hemisphere during the pass. Use the pinned renderer and scene for approved earlier takes. Assign one directional key, then up to three priority shadowed point or spot lights. Align each lamp with its flame and exclude the luminous housing from its own shadow. Keep animated cues in the original timeline.

```js
import { cinematicLook, stageMinecraft } from './minecraft_cinematic.mjs'

// Example for a new cave with a staged sun, hemisphere, two lanterns and berry clusters.
stageMinecraft(THREE, { scene, sun, style: 'grotto' })
const lighting = cinematicLook(THREE, profile, {
  renderer, scene, sun, quality: 'film', biome: 'lush_caves', solarTime: 0.188,
  day: 0, exposure: 0.86,
  center: [0, 3, 2], size: [21, 16, 27], cell: 0.375,
  lamps: [
    { light: warm, role: 'lantern', mesh: lantern },
    { light: cyan, role: 'soul', mesh: soulLantern },
    ...clusters.map(light => ({ light, role: 'berry' }))
  ]
})
// After all cues, texture clocks and transforms, once per frame.
lighting.render(camera, seconds, { frame, focus: shot.focus, cut: firstFrameOfShot || seeked })
// On scene teardown only, call lighting.dispose().
```

- **Biome and time.** Choose a key from `profile.environment.biomes`. The defaults are `plains` outdoors and `lush_caves` below 0.5 sky access. `day` controls sky access. `solarTime` samples the pack's cyclic curves once at setup from 0 inclusive to 1 exclusive. Zero is noon, 0.188 is the default afternoon, 0.25 is dusk and 0.5 is midnight. Stage the directional angle to the plan. Choose a new setup at a lighting cut and dispose the previous one. The water, prop motion, exposure and volumetric history then use the actual shot time.
- **Light sources.** For v3 select `lantern`, `torch`, `candle`, `soul` or `berry` to mix the SP2 block color with the established linear source palette. In v2 select `torch` for standard lanterns. Use one non-light `Object3D` per berry cluster with a Color, intensity and position. The field supplies its light. Use the x64 emissive maps for lanterns and glow berries. Keep recognizable asset names including `lantern` and `berries`. The boost is calibrated for SP2's very dim maps. Inspect other packs separately. Change cue intensities or positions before each draw. Keep emissive surfaces synchronized with visible or extinguished props.
- **Bounce and shadows.** The grid traces visibility through stationary block bounds, attenuates light through leaves and spreads reflected color into neighboring open cells. Match named block instances to the [voxel palette](../scripts/minecraft_voxels.mjs). Use `mesh.userData.voxel` to include other static solid boxes or exclude moving pieces. Rebuild after terrain changes. Moving lamps refresh their fields. Dynamic cast shadows use shadow maps. Size the grid in world units to cover the action and nearby occluders, with a margin of several cells. Keep each axis within 256 cells and total cells at or below two million. Materials with prior custom shader hooks keep those hooks. Check the reported material and light counts in `lighting.diagnostics`.
- **Daylight and water.** Use `day: 1` outdoors, `day: 0` underground, intermediate values for partial exposure. Arrow Lake uses exposure 0.84, cell 0.5, center [0, 5, -9], size [52, 22, 44]. Supply the sky sphere as `skyMesh` for outdoor clouds, sun, moon and lens effects. For a lake supply `water` as a list of its standard materials and `lake: { height, depthAt }`. The function `depthAt(x, z)` supplies the vertical water column in world units up to 5. Without a bed, the shader estimates depth from shoreline distance and flags it in diagnostics. This controls absorption and caustic patterns. V3 uses the biome water tint, particle concentrations, wave settings and private animated caustic texture. Only the optical normal changes. The surface geometry, height and contact timing stay fixed. The mirror camera is for reflection only. Never transfer it. Omit the lake pass for standalone falls.
- **Film pass.** Call `lighting.render` for the final draw. A second ordinary renderer draw overwrites it. Use the actual drawing-buffer size, a perspective camera, sequential time and a cut flag on the first sample after a cut or seek. The HDR pass integrates haze through the voxel field, reprojects atmosphere with depth rejection, adapts exposure, filters bloom at five scales and tone maps. Temporal history affects atmosphere and exposure only. Check for haze obscuring distant detail, flicker, color leaks behind walls and clipped lantern cores. Inspect motion in the complete cut before the existing repair phase.
- **Comparisons.** Use the same scene, seed, assets, animation, time samples, lens and framing for both renders. Change lighting only. Compare camera transforms and moving meshes frame by frame. Verify the final decoded frame counts. The local validation project is `Kreelux Fidelity Lab/Combined Lighting`. Its `capture.mjs` reuses the Lantern Study cave and the original Arrow Lake bundle. Its `comparison.mjs` checks every motion sample and decoded length. Read `qa/comparison.json` and both videos. The earlier v1/v2 comparison remains in Lantern Study.

### Film quality in Three.js

Select `quality: 'film'` explicitly for new v3 previews and [native comparisons](three-animation.md#compare-at-native-resolution). Confirm `lighting.diagnostics.quality` is `film`. For approved revisions keep their original modules and settings. Omission selects `standard`, which also supports v2.

- **Focus.** Carry each shot’s [focus rows](film-camera.md) through the player into both playback and PNG capture. Pass the absolute frame and only that shot’s `focus` array. Mark cuts and seeks. Hold the first and last keys inside the shot. For changing zoom or aperture, sample every frame. For a free camera or an unkeyed shot omit focus to keep the view sharp.
- **Depth.** Check eyes, helmet edges and fine props at 100%. The pass uses the camera’s effective zoom, axial distance and lens opening to soften only the background. The maximum radius is 0.9% of the short side. Keep captions and screen graphics after this pass. Objects in the scene follow their depth. Check foreground blur in full-size stills, or in Blender when it makes the finish.
- **Shadows.** Fit the directional shadow camera tightly around the moving subjects, their ground contacts and every relevant caster. Keep the key aligned with the sky. Film mode uses interpolated soft PCF in Three.js r180. Check moving cheek shadows, feet and thin edges for bands, leaks and flicker before increasing the shadow map size. Radius has no effect with this filter.
- **Color.** Film mode eases saturated colors toward the display gamut before output conversion. Compare bright armor against skin, paper whites, foliage and practical lights at dusk. Preserve the biome grade and use one display transform. Check for clipped highlights and dull colors without adding another tone mapper or LUT.

### Outdoor distance and sky

Use one world unit per block. Build the terrain, trees, structures and mountain silhouettes for a **minimum of 60 blocks from every point along the camera route**. Continue past the visible skyline. In a [new video](targets.md#which-videos) the world scan also wants something people know beyond 85 blocks for over half of the film, and something beyond 510 blocks or the open sea for a third of it. Check the opening, highest view, turns and water reflections for missing geometry or a visible boundary. Use overlapping shapes, surface texture and parallax to separate distances. Keep the bounce grid local to the action.

On current v3 exteriors with open sky and `day >= 0.5`, the renderer removes distance fog and uniform aerial mist. It retains local shafts, cloud cover and water absorption. In diagnostics expect `clearBlocks: 60` and `fogDensity: 0`. Stage the actual production camera's far plane at 96 blocks or more, beyond the furthest visible geometry and the enclosing sky sphere. Rendering temporarily extends a short far plane for the main and reflected views and restores it afterward. It cannot create missing terrain or fix a custom culling radius. Use the same range on export. Preserve cave lighting underground.

For an outdoor shot pass the enclosing sky mesh and the staged directional key. The vector from its target to the light locates the visible sun or moon. Choose the direction to match the shadows. Keep the continuous camera path and the shot's planned sightline. Leave an offscreen source offscreen.

```js
// Example for a fresh lake view. Substitute the actual bounds and key direction.
stageMinecraft(THREE, { scene, sun, style: 'afternoon' })
sun.position.copy(sun.target.position).add(new THREE.Vector3(-1.75, 6.12, -20))
const lighting = cinematicLook(THREE, profile, {
  renderer, scene, skyMesh, sun, quality: 'film', day: 1, solarTime: 0.195, moonPhase: 0,
  lensStrength: 1, center: [0, 5, -9], size: [52, 22, 44], cell: 0.5,
  water, lake: { height: -1.275 }, exposure: 0.84
})
```

Outdoors at midnight use `day: 1` and `solarTime: 0.5`. The stronger orbital light determines the visible body. Use `moonPhase` from 0 to 7 in atlas order. Phase 0 is full and 4 is new. The pack supplies textures, glare shape and scattering curves. Kreelux supplies the camera effect. Its aperture reflections and streaks respond to the projected source, cloud brightness, depth and screen edges. Use `lensStrength` from 0 to 2, default 1. Zero disables camera flare while retaining the sky halo and bloom. Check that mountains and opaque props suppress flare, lunar detail survives exposure, and faces stay readable. Use the existing view checks and repairs.

The private `Kreelux Fidelity Lab/Sky Optics` study uses matched Arrow Lake views. Run `node optics-test.mjs` and `node distance-test.mjs` there against a fresh `qa/v3.json`. The first compares lens on and off in portrait and landscape. The second compares a block at 10 and 60 units with short and long far planes. `node sky-demo.mjs full` renders the matched views using the saved earlier v3 preset and the current one.

## Step 11 in Blender

Use [minecraft_look.py](../scripts/minecraft_look.py) on a fresh verified transfer. Stage matching lights and keyframes in Three.js and carry the cues into Blender. Reapply materials after import. Use the verified JSON and run the adapter before [EEVEE configuration](blender.md#set-lighting-and-render). Omit absent roles.

```python
report = minecraft_look.finish(
    scene, profile, biome="lush_caves", lamps=[(warm, "lantern"), (cyan, "soul")],
    water_slots=[(lake, water_material_index)],
    emitter_slots=[(berry, emissive_slot, "berry", 2.5)])
```

Use real Blender point or spot lights for transferred practicals. Pass the same biome used in Three.js. V3 records its identifiers and applies the biome surface color to unlinked water base colors. Use the transferred key direction, colors and exposure. On v2 and v3 the first three non-berry lamps can cast shadows in addition to the one key. Use emitter slots only for separate plain emitting materials. Keep linked x64 masks on mixed surfaces. Review the preserved animated data and skipped slots in the report. The adapter adds Fog Glow only to a new compositor. Keep an existing graph intact. Use the normal photoreal EEVEE tier with Fast GI, screen tracing and AgX.

Three.js shader hooks, atmospheric history, the voxel field, the film curve and the water pass do not survive GLB transfer. Match the appearance with native materials, lighting, approved light shafts and compositing. Verify darkness, bounce, reflections and exposure against the actual paired frames. No additional approval or repair rounds.

Check the imported camera clip end against the entire clear outdoor route. Keep distance haze and full-world mist off for clear exteriors. Recreate the reviewed sky source and glow where visible. For a fresh outdoor compositor with the revised profile and bloom enabled, `finish(..., sky_lens=True)` optionally adds a low-strength Ghosts pass after Fog Glow. It responds to all bright pixels, including lamps. Use only when the frames match the reviewed sky, and leave it off for enclosed scenes and false reflections. Existing compositor graphs stay untouched. Verify the finish separately against the Three.js reference.

## Original pack and release

The user's private master (local file `assets/shader-packs/seus-ptgi-hrr-3/`) contains Sonic Ether's original SEUS PTGI HRR 3 ZIP with LICENSE.txt inside, plus a separate x64 settings override. Keep both outside episodes, HTML bundles, archives, publication and cleanup. The recovery folder is `~/.codex/skill-backups/` on the same drive.

Use the actual ZIP only for a separately requested compatible Minecraft capture. Apply the matching override only to a consistent x64 resource pack. Verify shader selection and actual rendered output before labeling footage native SEUS. For such footage, check the bundled license and include the [creator's Minecraft Forum thread](https://www.minecraftforum.net/forums/mapping-and-modding/minecraft-mods/1280299-sonic-ethers-unbelievable-shaders-v10-1) in the first installment featuring SEUS and each video centered on it. Follow the usual credits workflow. Keep shader source, textures and excerpts private.

For Three.js and EEVEE, describe the result as a Kreelux lighting profile based on [Sonic Ether's SEUS PTGI HRR 3](https://www.sonicether.com/seus/). These renderers do not execute the Minecraft shader passes, path tracer or temporal reconstruction. Use the approved pipeline for all animation and finishing.

# Blender setup and source files

**Scope.** Use this guide for appearance targets, read-only extraction of approved assets and final photorealistic finishing. [Three.js](three-animation.md#repair-in-threejs) owns all design, animation, previews and repairs through Step 10. Earlier Blender construction and animation examples describe legacy projects. Never use them for repairs. In Step 11 verify that the import preserves the geometry, controls, cameras, timing and motion. Apply textures, materials and cinematic lighting, then render and verify. Route scene defects back to Three.js.

## Locate the materials

Use the user’s supplied paths first; on this Mac the sources were here. Read them in place and keep third-party rigs, textures, and models outside the installed skill.

| Source | Local location | What to use |
| --- | --- | --- |
| Kreelux companion kit | `~/Downloads/roblox-animated-shorts-claude-blender/` | `prompts/` for production steps, `templates/` for voice, story, lighting, and shot columns, `checklists/` for visual and export QA. |
| Blender 5.2.5 | `/Applications/Blender.app/Contents/MacOS/Blender` | Not on the PATH. `blender` in commands means this binary or an exec wrapper; a symlink breaks its Python. |
| Roblox Starter Rigs v1.2 | `~/Downloads/Content/Roblox Starter Rigs v1.2.zip` | Seven Blender rigs and the optional import add-on. The tutorial uses `Roblox Starter Rigs/Rigs/Starter_Blocky_Rig.blend`. |
| Roblox HD Faces | `~/Downloads/Content/Roblox HD Faces.zip` | 382 named PNG expressions under `Roblox HD Faces/`. |

If a source moves, use the supplied archive or locate it by filename. Resolve the actual narration, shot-table and render paths and quote paths with spaces. The script and camera breakdown can be separate files. [Kreelux’s video](https://www.youtube.com/watch?v=Aghs7MBdv6M) · [Companion guide](https://kreelux.com/resources/roblox-animated-shorts-claude-blender)

## Cast and expressions

- Open a working copy of the Blocky blend or append its rig collection. The v1.2 armature is named `Blocky Rig`, has 57 pose bones, and faces +Y. Acting poses use 13 FK controls; locomotion keeps the legs on IK (`IkFeet.L/R`). Check the limb settings’ `IK/FK Switch` and the `Settings` bone’s `Head Type`, which chooses the head mesh.
- `dress` gives each rig its own head material with the look’s face PNG in its `Face Texture` node. On undressed rigs, copy the `Starter Blocky Rig` material per independently expressive actor and assign the PNG there, keeping the alpha mix and face UVs.
- For keyed expressions, add a texture node on the existing face UVs for each named face the actor needs. Key an integer expression index on the actor with constant interpolation. Drive a shader selector from it and switch the PNG’s color **and** alpha together into the existing face mix. Record each index’s filename. Render a frame before the cue, the cue frame, and a later one to confirm the expression changes, holds, and leaves other actors’ faces alone.
- Dress new characters in the [default look](#default-character-look). Only where no kit fits, fall back to catalog items: inspect the thumbnails, map the rest mesh to the 585 × 559 Roblox template with a separate face UV, layer skin, pants and shirt in that order on the torso, and fit hair by the handle and head attachment transforms.
- Rotate each approved model through 360° and save labeled front, both three-quarter, and rear views. Check the crown, back of the head, side seams, accessories, and collar or neckline overlap. The rear must show the complete hairstyle and head.

**Maintain character profiles.** Give each new character, including individually designed extras, a first and family name, profession or everyday role, short backstory, and named family or other ties where established. Show these in cast review; save approved facts to the vault. Backfill confirmed facts from prior scripts and cast sheets. Mark unresolved facts open and proposals pending review. Use first names in stories; keep surnames in the cast records.

**Reuse the cast first.** Open `Roblox Second Brain/wiki/concepts/Kreelux Cast Library.md` and check earlier cast sheets for characters it lacks. Match returning characters to supporting and featured background roles by story history, profession, and relationships. Reuse their approved rigs, appearance, and performance traits. Create a character only when no existing one can fill a role the story needs. Mark roles returning or new in the cast sheet.

**Save old and new cast in the vault.** Use the project-local `.agents/skills/obsidian-second-brain/SKILL.md` workflow. When someone returns, update their entry with the new appearance or story link; never duplicate the character. Save reusable approved Blender collections and required textures under `Roblox Second Brain/raw/models/Kreelux/`, beside or linked from their profiles. Record the source episode, collection name, visual reference, credits, and any restore location. Before reusing a saved collection, check that it appends and its rigs and materials resolve.

**Design the cast.** Give each character a signature accessory, worn or carried, that fits their role, interests, or habits, and a distinct attitude from the script, shown in usual posture, expressions, and one recognizable gesture or movement habit. Tell the cast apart at phone size by silhouette, hair, clothing, and accessory placement.

**Populate the world.** Give extras everyday activities that fit the place and time, under the [world rules](world-backgrounds.md#build-along-the-camera-sightline), except in deliberately quiet shots. Record them in the cast sheet and Step 8 shot plan.

**Validate Blocky pose limits and floor Actions** on each approved rig with its outfit fitted, and save the verified limits and crouch or kneel Action with the cast profile. [Rig and floor-action checks](animation-and-collisions.md#validate-the-rig-and-action-templates)

**Test the dressed pose.** Compare the neutral rig with the widest planned reach, grip, seat and lean while holding the real props. Check soles, sleeve and chin clearance, the grip silhouette and any pose inherited from an earlier prop. Separate existing joint seams from new body, wardrobe and prop intersections. Keep the cast in the manifest and use the [existing waiver process](prepreview-audit.md) for exceptions. Verify expression and wardrobe switches after reopening the saved copy.

## Default character look

[`dress_cast.dress(rig, look, label, face_dir=…)`](../scripts/dress_cast.py) dresses a Blocky rig. Keep the look dict in the 05 cast plan; `face_dir` is the unpacked HD Faces folder.

- **The body is the outfit.** Torso, arms and legs take the garments’ colors; kits model only trim, hair and hats, keeping the block outline.
- **Kits.** Hair `curls`, `buns`, `crop`; tops `chore_jacket`, `argyle_sweater`, `quilted_vest`; `rolled_jeans`; `sneaker`; `flat_cap`, which picks under-hat hair. Start from `LOOKS`: `jacket_curls`, `argyle_cap`, `vest_crop`.
- **Outfits.** Dress each under its own label, then key `wear(rig, label, frame)`. All share the first one’s head and face. The manifest scaffold reads the records.
- **Clearance.** Trim sits 2 mm off the body against the audit’s 1 mm tolerance; cuffs are open tubes. Keep the `Kreelux body` and `Kreelux trim` modifiers, which hold trim to the bending body. Keep main characters within 40,000 triangles.
- **Finish.** Set with `finish(material, tag)`:

| Tag | Roughness | Coat, roughness | Sheen, roughness |
| --- | --- | --- | --- |
| `plastic`: default; `decal`: face | 0.35 | 0.15, 0.15 | |
| `fabric`: trousers, knits | 0.75 | | 0.35, 0.5 |
| `gloss`: raincoats | 0.12 | 0.7, 0.03 | |

## Clyde, the series lead

- **Source.** Append the `Clyde` collection from the file in the vault’s Kreelux Cast Library. The original collection is named `Narrator` under `Family cast` in `~/Documents/ChatGPT/Roblox/My Map Only Shows Lost Things/04_blender/My Map Only Shows Lost Things.blend`. Both have the `Narrator | Blocky Rig` armature with expression controls and packed face textures. Work on the appended copy, clear episode-specific animation, and check the rig, expression controls, and materials in the new scene. Carry forward the source project’s asset credits.
- **Visual reference.** Keep his dark brown curls, freckled face, cobalt jacket over a pale shirt, slate trousers, dark shoes, and Blocky proportions. Check against `04_blender/cast/Approved family - camera check.png` in the source project. The folding harbor map, red locator dot, and shoe splash belong to the original episode; use them when the new scene calls for them.
- **If the source moves.** Find the archived `.blend` and cast sheet through the project’s restore receipt. If they are unavailable, ask for the approved Clyde rig or Blender project before building a substitute.

## Cinematic 3D rendering

Translate the [primary references](world-backgrounds.md#primary-visual-references) to EEVEE according to what the camera sees.

- **Buildings and cities — [City Crossing](../assets/city-crossing-cinematic.png).** Match the angled light on the café and taxi, cool fill on shaded façades, warm window light and varying reflections across pavement and brick.
- **Nature — [Glacial Shore](../assets/glacial-shore-cinematic.png).** Match the way light passes through ice, breaks across ripples, models rocks and foliage, and softens distant forest and mountain layers.
- **Mixed views.** Use both references with one coherent light setup. Check shared shadows and reflections where structures meet the landscape, such as a pier over water.

Indoors or at night, let a window, lamp or moon motivate the key. Keep shadows rich enough to shape objects and open enough to read the action. For an example with Clyde, see `05_output/final/YouTube/Custom Cover.jpg` in *My Map Only Shows Lost Things*. The map stays sharp against warm ferry lights and a cool shoreline.

- **Character modeling and materials.** Use the [finish table](#default-character-look). Use small bevels and smooth normals on rounded surfaces, keeping the Blocky rig’s flat planes and silhouette. Shape curls and close-up accessories to catch light from several angles. Add fine normal or bump detail only at the material’s scale. Check that Clyde’s face stays crisp and his shape, outfit, and expressions read under new lighting. [Blender Principled BSDF](https://docs.blender.org/manual/en/latest/render/shader_nodes/shader/principled.html)
- **Set and props.** Follow [photoreal assets and protected cast](world-backgrounds.md#photoreal-assets-and-protected-cast) for every non-character object. Use a few recognizable foreground objects, clear middle-distance shapes, and a background that gives scale and context. Show how a place is built and used through materials, such as dry wood grain, smoother varnish, or sculpted joins on a prop near the camera. Keep the story clue legible from its first shot.
- **Lighting and color.** Film style sets where the light comes from, how dark the shade is and the warm and cool split in its [light section](film-camera.md#light). Read the approved [lighting and camera blueprint](production-blueprints.md) before lighting. Use one shadow-casting key per setting, with a warm daytime Sun and [controlled softness](rendering-effects.md#blender-finish) and cool sky fill where the story calls for daylight. Match night or practical lighting to the approved sky and story time. The [Minecraft lighting finish](minecraft-lighting.md#step-11-in-blender) also allows shadows on up to three explicitly staged local lights alongside the single key. Check hero-face luminance against 0.050. Use lightweight sun-aligned additive cards for visible shafts. Keep silhouettes readable and the subject clear of near-plane obstruction. [Blender light objects](https://docs.blender.org/manual/en/latest/render/lights/light_object.html) · [Blender color management](https://docs.blender.org/manual/en/latest/render/color_management/displays_views.html)
- **Color script.** Film style uses the warm and cool split of its [light section](film-camera.md#light). In the other styles give each shot one dominant palette over a cool baseline grade. Save warmth for one or two emotional beats and peak saturation for the moment of wonder. One or two night or dark passages give the eye a rest. Keep clipped pixels under 1%, even on snow.
- **Camera and review.** Keep the hero sharp, with the background soft but readable. Render a representative still with the intended renderer, color, and camera settings. Check rounded highlights, material scale, shadow contact, and depth in the crop, then review the look in motion for flicker or lost texture. Camera moves are keyed in Step 8 with [camera_moves.py](animation-and-collisions.md#move-the-camera-in-every-shot). [Blender cameras](https://docs.blender.org/manual/en/latest/render/cameras.html)

## Toy plastic micro-roughness

- **Reuse the group.** Append `Toy Plastic Micro-Roughness` from [the Blender asset](<../assets/Toy Plastic Micro-Roughness.blend>) for approved character plastic only. Keep existing character assignments intact. Use independent, object-specific materials on props, including those held by a rig. It layers faint fingerprint ridges, handling smudges, and fine play scuffs over the approved finish.
- **Wire only roughness.** Feed the existing roughness value or connected socket into `Base Roughness`, then connect the group's `Roughness` output to the Principled BSDF's `Roughness`. Preserve base color, normal and bump connections, coat, opacity, and decal UVs. Use `Exposed Plastic` to gate the effect. On a shared face shader, reuse an inverted mask of the active and any fallback decal coverage. Keep separate face-decal materials, paper, and fabric outside the group.
- **Set miniature scale.** Feed the Texture Coordinate node's `Object` output into `Object Coordinates`. Convert scene units to toy millimeters from a shared reference, such as the approved head width. Multiply by the piece's evaluated Object-to-world scale on each axis and enter it in `Toy Millimeters Per Unit`. Use separate material instances where piece scales need different mapping. Check that mark size holds when the piece is posed or turned. [Blender Texture Coordinate node](https://docs.blender.org/manual/en/latest/render/shader_nodes/input/texture_coordinate.html)
- **Review in two lighting conditions.** Render an approved character plastic close-up under flat and grazing rim light from the same camera, adding a temporary rim if the plan has none and a `Strength = 0` baseline when needed. Flat light reads as the approved finish; rim light shows faint highlight variation along the bevels. During initial character creation, lower `Strength` if the marks read as grime or gloss. Keep approved values fixed during asset work. Check face decals at full size and in the phone crop.

## Set, lighting, and render

- Use the [world-building reference](world-backgrounds.md#build-and-reuse-mapped-sets) for licensed assets, tree scattering, credits, and the Step 6 stills.
- **EEVEE for video.** Take the raster, FPS, and runtime from the [settings table](story-and-voice.md#reference-channel-and-settings). [`configure_scene`](../scripts/fast_eevee_scene.py) defaults to 1080 × 1920, 24 fps, 8 samples, `photoreal`, and PNG frames. A plan resolution must match the raster saved in the audited scene.
  - **Look tiers.** `photoreal`, the default, turns on screen-space ray tracing (half resolution, denoised), fast GI, full-resolution shadows with 2 rays and 8 steps, and 180° motion blur. `reference` keeps only the ray tracing and full-resolution shadows. `fast` halves shadow resolution and ray traces only where there is [water](world-backgrounds.md#build-and-reuse-mapped-sets). Use a lighter tier when the approved plan or the render budget calls for it.
  - **Render savers.** Each shot leaves out or simplifies what hardly shows; [far_detail.py](../scripts/far_detail.py) holds the cut-offs (0 turns one off). Give far dressed extras the manifest role `background` to qualify. In a [new video](targets.md#which-videos) from Three.js, list the palms of the cast, such as `CLYDE_palmL` and `CLYDE_palmR`, in the take's `controls`, and leave out those of background people. The cast and what it holds then stay whole, and what is far away gets lighter. If nothing gets lighter, the tool says so.
  - **Depth of field.** Follow the approved continuous route through reactions and details. For alternate edits preserve staged focus rows on [hybrid](hybrid-camera.md) inserts and [film shots](film-camera.md#build-it). Keep the normal scene blur for hybrid. Only film-only videos pass `motion_blur=False` to `configure_scene`. For cameras without staged focus call `set_focus(camera, f0, f1, target)` from [camera_moves.py](../scripts/camera_moves.py) after the shot's last move, because moves turn it off. It keeps the target sharp at f/8 for 24 mm or wider and f/4 for longer lenses.
  - All tiers use `BLENDER_EEVEE` and AgX Medium High Contrast. Use the [rendering effects adapter](rendering-effects.md#blender-finish) for bounded light scattering. Keep world mist, unrelated material volumes and simulation domains off.
- **Set shadows and render simplification.** Verify exactly one key or Sun casts shadows in each active setting. Set `use_shadow` only on that light. `configure_scene` sets the look's shadow rays, steps, and resolution, and enables jitter only on the selected soft key in the photoreal tier. It also sets render simplification, stock rigs' `Subdivs. Render` to 0, and the 1024 px GPU texture clamp. Check legibility, texture seams, silhouettes, and facial expressions at native resolution.
- Preview timing in EEVEE at 25% scale and two samples; review lighting at production settings. Follow the [YouTube export reference](youtube-packaging.md#render-and-encode-the-short) for direct-by-shot output, the ten-frame benchmark, and the 4-hour gate. Keep each take in its own output folder.
- In projects using the companion layout, preserve rebuildable scene scripts in `04_blender/scripts/`, decisions and feedback in `PROCESS.md`, and asset credits in `CREDITS.md`. Use the existing project equivalents when present.

## Per-shot location culling and triangle budget

- In Step 6, group interior sets, exterior sets, Geometry Nodes foliage, audience rigs, and their dependent objects by location. Record collection ownership in `world_state.json` and set the `kreelux_location` collection property when scaffolding it from Blender. In Step 8, name the exact collections owned by other locations in the [render plan](youtube-packaging.md#prepare-the-render-plan). Cull only approved other-location collections. Check windows, silhouettes, reflections, shadows, animation dependencies, and Geometry Nodes inputs before culling.
- Camera trials, scoped repairs, previews, and exports inherit the full active Scene Block. Reframe while keeping every current-location occupant, even outside the frame or behind other objects. A per-shot collection exclusion, unlink, or render-hide toggle that removes a resident fails the [world-state occupancy gate](prepreview-audit.md#world-state-continuity-ledger). Use a reviewed transition for a story-driven visibility or placement change.
- Run the **4,500,000 evaluated triangle cap** after production simplification and approved other-location culling. Check representative setup shots in Step 6 and each audited frame in Step 8. Count every visible instance, including Geometry Nodes foliage. The render layer may still hold off-camera residents and geometry the picture needs. If a checked frame exceeds the cap, stop, simplify costly objects or use lighter instance sources and LODs, and recheck occupancy and the budget. A set at the cap takes 1.0 s a picture before any actor if its copies [share one mesh](production-blueprints.md#06_location_world_planmd), and 1.8 s if they don't.

## Design lighting around story time

**Set the sun from the story clock.** For each world and time of day, record the sun’s compass direction and height above or below the horizon, from the story’s location and date when given. Otherwise use these defaults:

- **12 p.m. noon:** Sun high. On a clear day, very bright light with short, crisp shadows.
- **5:30 p.m. sunset:** Sun low near the western horizon, with warm, grazing light and long shadows. In a [new video](targets.md#which-videos) it stands at most 5° up, ahead of the camera or nearly so, and the sky gives half its light.

Give the sky’s sun disk, HDRI or procedural, and the direct sunlight one direction, shared by window light, underwater shafts, and reflections. Render the disk when the camera can see it above the horizon. Keep the sun consistent across cuts at the same story time, and update sky, light, shadows, and reflections together as time advances.

**Make the shade dark.** In a [new video](targets.md#test-frames) a sunny spot gets at least four times the light of a shaded spot of the same material, also at sunset, and the best-lit part of a room at least eight times the light of its darkest part. Our usual sky gives a little over two.

- **Turn down the light that comes from everywhere, not the sun.** That is `fill` in [build_sky.sky](../scripts/build_sky.py), `strength` in [finish_fx.apply](rendering-effects.md#blender-finish) and any sky lamp that came with the take. In our test `sky(scene, "day", fill=.5)` raised the ground from 2.3 to 4.4 times and `sky(scene, "sunset", fill=.5)` from 3 to 5. The sky in the picture stays the same.
- **Place the sun for the picture.** When a shot looks at the ground, the sun stands 10–25° high and to the side. A very low sun from the side lights the ground too little, only two to three times the shade, so at sunset look towards it.
- **Keep the hero's face on the lit side** and above the [face light of 0.050](prepreview-audit.md#lighting-probes).
- Plan 07 names a sunny and a shady spot for each sunny place. [Mark both](rendering-effects.md#mark-test-frames) on a test frame. Rain, snow and dusk are soft and need no spots.

**Light visible sun rays.** In Step 7, use the approved lighting plan to check each camera path for visible shafts. Align the cards or composited shaft with the sun, openings and occlusion. Keep the subject readable and show a planned example in the test stills where applicable.

**Set the moon for night scenes.** For each night, record local time, moon phase, compass direction, and height, from the story's date and place or matching adjacent shots. Render the lit side when the camera sees it, and aim a small directional moonlight from the visible disk. Match brightness and diffusion to phase, height, and clouds, dimming it when the moon sets or is covered. Faces, window light, and shadows agree with its direction.

**Stage reflections and bounce.** Align specular lights and highlights with the visible sun, moon, or practical source. Let roughness and ripple normals shape highlights on water and damp surfaces. Suggest bounced color with local fill. Check from the approved camera as it moves.

**Legacy Blender Step 7 or final technical checks.** Render test stills from the planned camera with the final renderer and shadow settings, including a frame with the hard key's crisp shadows, material separation, and depth. Check sun or moon, shadow direction and length, and reflections against the plan. At phone size, faces and key props read in shadow, contact shadows ground feet and props, and reflections read clearly. Check adjacent frames where a moving light, shadow, or reflection matters, and fix noise, flicker, or lost detail before review. Get the user's feedback before carrying the look across the sequence, and record the approved renderer, sun or moon, lighting, materials, exposure, and color. Plan face-only luminance probes for visible hero faces, including dark-interior transitions. [Exposure gate](prepreview-audit.md#lighting-probes)

## Modular exteriors, signs, and cameras

- On an approved incremental working copy, run [`build_modular_set.py`](../scripts/build_modular_set.py) with an exact camera and a new location collection. It creates a blue sky, layered 3D cloud banks, steep terrain silhouettes, a hard warm Sun and cool non-shadowing fill, sun-aligned additive cards, AgX, camera depth of field (camera moves turn it off; call `set_focus` again after them), and GPU compositor glare, keeping the existing Image path. Use this kit for layout. Replace or refine its simplified terrain, sky and construction, and finish its flat materials before any location review. Inspect reused kits the same way.
- Choose road, stairs, or both. The builder projects the selected camera's actual far corners along the run direction and extends both ends beyond that range. Stairs have separate treads and risers. For a traveling camera, use the approved views at the widest positions and increase the minimum run until neither end enters any shot. Frame terrain with the original town map and keep backdrop roads, transit and occupants tied to the Scene Block.
- Review the existing shadow-casting lights in the working view layer and name each approved replacement with `--disable-shadow "Exact Light"`. Use the generated shadow key in the render plan. Review the real preview for shafts, flare, shadows, and silhouettes.
- Build all visible text with [`build_signage.py`](../scripts/build_signage.py), including incidental signs, labels, and banners. It fits lettering within 85% of the backing width and 80% of its height, and tags both for legacy and copied-asset checks. Check the type at phone size, then place the sign in its approved location.
- Use [`frame_camera.py`](../scripts/frame_camera.py) to fit evaluated subject bounds from the chosen view direction. Add the exact contact or clue when the framing depends on it. Check cuts and the animation range with the [automatic picture checks](prepreview-audit.md#render-graph-picture-checks).

```sh
blender -b working.blend --python-exit-code 1 --python scripts/build_modular_set.py -- \
  --name "Market Street" --camera "Street Wide" --kind both --minimum-run 45 --output street-setup.blend
blender -b street-setup.blend --python-exit-code 1 --python scripts/build_signage.py -- \
  --name "Market Sign" --text "Harbor Market" --width 2 --height 0.6 --output street-sign.blend
blender -b street-sign.blend --python-exit-code 1 --python scripts/frame_camera.py -- \
  --camera "Street Wide" --target "Clyde" --target "Market Sign" --view-from 2 -6 1 --output framed.blend
```

**Blocky facing.** Verify the rig's stock local +Y forward. Face the story target with `aim_forward_y` or `key_yaw` on the shot pivot before keying the approach or dialogue. [Locomotion and rotation helpers](animation-and-collisions.md#locomotion-contacts-and-rotations) Record control axes and grip alignment with the approved clothes on.

## Checkpoint 1: world and cast

**New videos use [Checkpoint 1 in Three.js](three-animation.md#checkpoint-1-in-threejs).** The remaining native procedure applies to existing approved Blender setups. Apply the same visual criteria when verifying final renders.

For cast turns and other temporary views, save marker bindings and the active camera. Set the frame, clear camera bindings on the render copy, then select the intended camera last. Check the camera at render time and confirm the first tile actually shows its subject before batching. Restore bindings and the original camera on exit. Keep the authored markers in the production file.

Before Step 8, compare the saved production EEVEE views with the [applicable Cycles stills](world-backgrounds.md#primary-visual-references) or the episode’s approved override. In mixed shots assess both the built and natural elements in the same frame. In the existing review, point to the visible light direction, grounded shadows, distinct material responses and depth in the wide view and close crops. Check that faces, silhouettes and clues remain legible at phone size. Flag flat lighting, washed-out surfaces or lost shadow detail even if technical probes pass. Adjust the affected lighting or materials and recheck those views.

Repeat the [world, asset and cast checks](world-backgrounds.md#review-the-built-assets) for changed views and details revealed by the planned camera and lighting. Save a wide view showing the setting’s silhouette, scale and everyday activity. Check sky, terrain, roads and stairs where visible. In an enclosed room, use openings and furnishings to show scale and depth. Show a tight render crop of every readable sign from its intended view. Lay out each cast member's front, three-quarter and rear renders and inspect the full turn, including hair and wardrobe. Record each exact camera, frame and saved revision, and resolve missing or failing views before advancing.

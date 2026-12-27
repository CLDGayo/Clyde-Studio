# Map-led world backgrounds

**New episodes.** [Model in Three.js](three-animation.md#build-and-show-the-design). Build every new environment, asset, sign and camera in editable JS, including the geometry and material layers described here. Show WebGL views. Any named Blender builder, Geometry Nodes, EEVEE or Blender-specific instruction on this page applies only to the final finish or an existing approved Blender workflow. During finishing use the transferred geometry and designed light direction. Do not rebuild the location.

## Block the view first

[Check the main shapes](shape-priority.md) from the planned camera, including outdoor continuity, size of the active prop, visible occupant spacing and any waterline. Establish the breaker height, relief and curl before shading foam. Add optional dressing and crowd variation after these decisions. Check the same view again for occlusion, exposed boundaries and drift. Preserve full asset and location reviews.

## Populated coastlines

During Steps 5–8, stage the modules below from the installed scripts folder with `landscape.mjs`. World units are metres. Y points up. All four constructors take Three.js, a parent object and an optional settings object. Generate canvas textures in the existing offline browser. Keep the normal primary references for all scenes.

| Module and constructor | Use |
|---|---|
| `quay_town.mjs` · `quayTown` | Seeded facades, roofs, windows, lamps, trees and furniture grouped by material. Set the block count, depth, street width and seed for this location. |
| `coastal_escarpment.mjs` · `coastalEscarpment` | Layered cliffs, paths, ladders and landing lights. Check the returned ladder and rock positions at each contact. Use water only where it should be visible. |
| `intertidal.mjs` · `intertidal` | Uneven ridges, grain, changing roughness and shallow channels. Place on the exposed bed. Animate the advancing water with the separate tidal tools. |
| `work_crew.mjs` · `workCrew` | Independent teams coordinate hauling, fixing, inspecting and signaling while standing or sitting on a level deck. Use the same origin, first bay at local Z −10.8 and spacing as the cliff. Keep crew groups within the built promenade. |

Use `crew.update(seconds)` before every rendered frame. Bake the returned animated controls. Test the grip offsets against the line, the ground under the shoes, and actual mesh clearance. The built-in `measure()` checks local shoe bounds, distance to the rope segment and center spacing. Inspect the moving scene for collisions and screen occlusion too. Match crowd density, distinct silhouettes, tasks, street detail and horizon depth in at least two wide views. Count what is visible separately from what is instantiated. Check terrain boundaries on the whole route, especially after a camera turn. Run `node tests/test_work_crew.mjs TAKE_DIRECTORY` from the skill folder.

### Coastal detail and action

Copy littoral_detail.mjs and landscape.mjs alongside coastal_escarpment.mjs. The cliff calls coastBackdrop for continuous distant land. Check both ends through the moving camera. From littoral_detail use promenadeQueue(T,parent,{spans,seed}) with local Z interval pairs. Call the result’s update(seconds,cheer) each frame. Count visible people and inspect lane separation. Its count describes instantiated figures. Use wardrobe(T,seed) to obtain a material factory taking a color and cotton, skin or brass.

Call tidalDetail(T,floor,actors) once on an intertidal floor. Run its callback with seconds and camera after posing the nearest supporting actors. The default SandRunnels mesh and root, legL, legR rig convention use foot markers 0.738 m below the leg pivots. Adapt for other proportions. Up to eight feet influence surface ripples. For a crest use wave({T}) from breaking_wave.mjs. Add the group, scale its 200 m span to the shot, animate the group path and call group.userData.update(seconds). The four surfaces model the face, lip, foam and wash. Verify contact and shore timing separately. This is procedural water.

## Primary visual references

The user approved two primary Cycles stills on 2026-12-14. Open the relevant image when planning the setting or entering set building or lighting directly. Use both in mixed scenes. For a lakeside town, match the buildings, dock and boats to City Crossing and the lake, shore, trees and distant mountains to Glacial Shore. Light the whole view with one consistent sky, key direction, exposure and story time.

The skill bundles exact copies of both images. Each original is in `World Studies/<study>/<study>.png` beside its EEVEE comparison and editable Blender scene. Keep the approved video renderer, raster and budget. Follow the [asset and cast rules](#photoreal-assets-and-protected-cast) and [cinematic lighting guidance](blender.md#cinematic-3d-rendering). Preserve the story’s geography, season, weather and approved choices. Apply this guidance to pending work on resume.

### City Crossing visual standard

[City Crossing.png](../assets/city-crossing-cinematic.png) is primary for buildings, streets, interiors, vehicles and manufactured props. Match the visible construction, scale, lived-in detail and separation of nearby activity from distant architecture. Choose the level of activity for the story.

### Glacial Shore world style

[Glacial Shore.png](../assets/glacial-shore-cinematic.png), the lake with floating ice, is primary for nature at every scale. Match the landscape composition, natural light and atmospheric depth as well as the detail in water, ice, sand, rock and vegetation. Follow the transition from wet pebbles to shoreline grasses, layers of trees and hazy peaks. Adapt the same depth and material realism to the actual biome, including warm climates.

## Photoreal assets and protected cast

**Separate assets by role before building.** Use Step 5 cast IDs, approved turns and wardrobe assignments. Keep all characters, including extras and animal cast, in their approved style. Preserve their shapes, scale, faces, decals, hair, clothing, worn character accessories, rigs and shaders. A prop stays a prop while held, worn for an action, moving or parented to a character. A pilot’s headset can belong to the approved outfit while the aircraft, controls and rescue basket belong to the set. Preserve interaction anchors. Fit the asset to the cast.

Work on copies. Isolate shared mesh data, material slots, node groups and images before changing them so edits cannot spread to the cast or library originals. Avoid global shader replacements. Retain the approved character finish under scene lighting.

**Build for the closest view.** Start with real proportions, silhouette, thickness, connected parts and working clearances. Then match the actual substance with scale-correct grain, roughness, reflections, transmission and relief where visible. Keep clean items clean. Show contact and weight. A naturally simple object can stay simple when the real object would look that way. Use physically plausible plastic for objects actually made from it. Reserve the cast's toy finish for the cast.

- **Buildings and interiors.** Give openings depth, glazing, frames and believable rooms beyond. Show how roofs, walls, doors, shelves and trim meet. Avoid repeated blank façades.
- **Vehicles, furniture and equipment.** Match profiles, structural supports, joints and hardware. Model the visible cabin, wheel or seat construction before adding surface detail. A texture cannot correct a box-shaped stand-in.
- **Food, signs, tools and dressing.** Show how each object is made. For example, distinguish crust from crumb, give icing thickness, and show the backing and mounting of a readable sign. Include incidental objects at the detail the camera can resolve. Vary naturally irregular repeats such as baked goods, planks and foliage while preserving manufactured matches and continuity between shots.
- **Landscape and atmosphere.** Match the Glacial Shore reference for terrain, water, vegetation, sky and physical effects. Choose shapes, species and light for the actual location.

Use the same criteria for existing models, kit parts and replacements. Treat procedural layout geometry as a starting point. Preserve story-specific forms, colors, readable clues, collider clearances and motion. Spend geometry on the silhouette and visible construction first. Use instancing and lower detail for distant repeats within the existing budget.

## Review the built assets

Use the existing Step 6 review and Checkpoint 1. Before presenting the first result, inspect saved Three.js renders against the reference. For existing native setup, inspect the approved EEVEE views. Review the actual build, including set dressing outside the prop list. Check each distinct model or visibly different variant at its largest planned screen size. Combine crops from existing camera frames into a labeled sheet. One frame can cover several items. Use the intended camera or identify a provisional view and recheck it in Step 7.

Record three separate findings in the existing review.

1. **World.** Show one wide view per location. Compare its foreground, action, distant layers and lighting with the [applicable primary references](#primary-visual-references). In mixed views check the built and natural elements separately, then check that they share convincing shadows and reflections. Identify lighting differences to resolve in Step 7.
2. **Assets.** Link each visible family and key prop ID to a shot, frame or sheet tile. Identify what the shape, construction and material look like there. Check both phone scale and detail crops. A realistic background, a clean geometry report and one polished prop cannot pass the other objects.
3. **Cast unchanged.** Compare the reopened scene against the approved Step 5 baseline in matching poses and light. Check cast geometry, bindings, wardrobe, faces and materials for unintended edits. Preserve planned performance and wardrobe changes.

If an item looks like a placeholder or the evidence is missing, flag it in the review. Correct the affected set pieces together and recheck their views and contacts. Report unresolved items explicitly. Never mark the build complete on technical checks alone. Reuse passing evidence, avoid repeating unaffected renders and keep the existing Step 10 repair limit.

## Build along the camera sightline

- Locate the camera on the map and note its compass direction. Trace what the lens reveals at the center and edges of the frame through the whole move, including door and window reveals. Each long take is one camera path through the set: place the things the narration names along it so each enters the frame on its word. Use established buildings, routes, and landmarks in the order the camera meets them; new details beyond the map are proposed geography.
- Trace the [five depth layers](#five-layers-of-depth) through each exterior sightline. Blend groundcover across terrain sections so a meadow reads as a continuous field.
- Place movement where it belongs and at a distance where viewers can recognize it. Keep small animals near their habitat and larger wildlife or vehicles farther back. Animate actors and crowds under the [background actor rules](animation-and-collisions.md#locomotion-contacts-and-rotations). Carry timed background action into the shot plan and check it at phone size from the camera path.

### Five layers of depth

For each outdoor location, including reused sets, plan these layers once across the camera routes. Follow the map, weather and time of day. A close-up, a wall or a bend can hide layers. For an enclosed room, build the exterior visible through openings or reflections.

| Layer | What the viewer sees |
| --- | --- |
| Foreground | Nearby detail such as a curb, reeds or dock posts moves across the frame as the camera travels. |
| Action area | The cast, props and contact surfaces stay clear and correctly scaled. |
| Midground | A street continues around a bend, a shoreline runs past the dock or a trail enters a forest. Smaller figures and activity give scale. |
| Background | Distant roofs, mountain ridges, islands or open water remain recognizable beyond the action. Landmarks keep their bearings across cuts. |
| Horizon | The ocean meets the sky, successive ridges soften with distance or a skyline closes the view. Haze preserves visible depth in the approved weather. |

Close the full 360° perimeter with mapped terrain, water or surrounding architecture. Extend surfaces beyond the furthest view of every route, including elevated pullbacks and reflections. An open sea can run uninterrupted to the horizon. Keep the water plane’s outer edge out of sight. Use overlapping terrain, instanced trees and progressively simpler distant geometry within the location budget. Preserve silhouettes and parallax as detail changes. Never hide a short set with dense fog or an invented mountain range.

### Check the entire camera path

- **Step 6.** Show the layers and what closes each open sightline in the existing wide views. Check the planned opening, widest reveal and end. Flag any route that still needs coverage.
- **Step 7, Checkpoint 1.** Watch every move in the actual shot camera at the planned aspect ratio and lens. Scan the center, corners and edges, including views revealed by moving past cover, through glass or in reflections. Step through fast turns, changes of height, cut boundaries and any skipped or uncertain intervals. Stills and free orbit alone cannot establish a pass. Measure every spark, cinder and mote against the lens along the whole path, including those merged into one mesh: a single one can fill the frame.
- **Pass only with continuous scenery.** Fail exposed terrain or water edges, gaps to the sky, visible seams, abrupt far clipping, disappearing landmarks or distracting jumps in detail. A natural cliff, shoreline or story-driven disappearance must have a visible continuation or cause consistent with the map. In the existing world review, record each shot’s range, camera, most revealing frame and what continues beyond the action. Link the playback and marked view. If evidence is missing, leave the check open. Resolve failures before Step 8 and replay affected routes sharing that scenery.
- **Steps 8–11.** Log newly exposed defects by shot, frame range and cause. Finish the whole cut and show Step 9 first. After feedback, group fixes into the existing Step 10 rounds in Three.js. Preserve world geometry, object placement and camera paths in the Blender finish. Recheck the full finished playback under [script and setting](prepreview-audit.md#step-11-contact-sheet-and-playback-gate) in Step 11.

## Long-take world rules

Use these rules for the moving path in hybrid, long-take and ocean styles. Hybrid inserts keep the same world, staging and lighting. [Film style](film-camera.md) sets its own sizes and shots, and keeps only the haze, one light direction per story time and the reuse of sets.

Targets come from the World checklist of the study named in the [settings](story-and-voice.md#reference-channel-and-settings).
- **One axis.** Run the world from home to the destination, each with a beacon of its own shape, and never show both. Reverse heading only looking straight down. Keep the light direction consistent at each story time. Place low daylight on the destination side when the story clock supports it. Follow the [scene’s light sources](blender.md#design-lighting-around-story-time) indoors and at night.
- **Scale.** Keep main characters near 20% of frame height and extras at 1–5%, change scale inside takes, and put eye-level horizons 35–43% from the top.
- **Haze.** Far land fades to the horizon sky; only the destination stays near-black.
- **Life.** A rule-born prop is in frame 70% of seconds, life never leaves for over 4 s, and a vignette passes every 1.5 s.
- **Reuse.** Revisit few sets, changing the light, side, or dressing each time.

## Verify sightlines and persistent scene contents

- Tag every camera-visible exterior through a window, open door, or loading bay with its map feature, biome, and architectural setting. Compare the actual asset against the approved world map from the planned camera path, including the widest opening. Check the identity of the revealed terrain and buildings visually. The audit checks the exact tags against the map.
- Put functional loading doors on the mapped side or backstage wing. For a script-required exception, record the story reason and approved map position in the location record before planning the shot. Confirm the position and framing from the camera.
- At the beginning of each continuous time/location block, declare persistent collections and expected occupancy. Keep logical member identities stable even when a cut switches to shot-local copies of a crowd, stage prop, or background group. Keep the full occupied assembly present across cuts. Where a tight shot crops out the audience, record that framing and maintain the occupied state in the scene.
- Give seated characters exact anchors, colliders for the chair and backrest, stable row and seat IDs, and clearance from the row ahead. Establish adjacent variants and believable staggered idles before Step 8. Carry the mapped collection identities, actor mappings, and world-context tags into the [prepreview manifest](prepreview-audit.md).

## Harbor Inlet forest reference

![Harbor Inlet school garden opening onto a wooded meadow with deer, snowcapped mountains, clouds, and a flying flock](../assets/harbor-inlet-background-example.png)

The camera faces south from the school into the greenway. The foreground has a paved approach edged with grass, flowers with butterflies, fallen leaves, and stones around a damp patch where frogs sit away from the rabbit enclosure. Beyond the fence, deer stand between textured broadleaf trees and firs. Two snowcapped peaks about five kilometres inland, a few clouds, and a V-shaped flock where its silhouette can read give the view distance.

Use the sequence of layers and the relationship between the details as the reference. Choose habitat, wildlife, skyline, and distance from the geography and story of each shot.

## Apply the same approach in town

Follow the mapped block, intersection, or rail line from the near curb through the middle distance. Near the camera, entrances, curb ramps, bike racks, and worn paving explain how people use the street; farther back, continue storefronts, side streets, yards, or service access where they belong. Give visible people a plausible task, such as a commuter walking to a stop or a shopkeeper opening an awning. Let traffic follow the lanes and crossings. Extend the view with the neighborhood’s roofs, trees, a street bend, or a landmark that fits the sightline.

At the widest reveal, check that the ground and routes continue past the action and that each visible layer has a clear role. Preserve open sky and quiet stretches when they fit the place or help the foreground action read.


## Build and reuse mapped sets

**Reuse past locations first.** Start with `Roblox Second Brain/wiki/concepts/Kreelux Location Library.md` and check older projects for approved sets the library has yet to capture. Reuse the existing place and its buildings, houses, interiors, streets, and landmarks whenever they fit the story. Append the approved location to a working copy. Keep its established layout and map position, and record episode-specific dressing or repairs as variants.

**Lock setting and occupied-room continuity** per time/location block, as in [map and continuity verification](#verify-sightlines-and-persistent-scene-contents), carrying the exact world-map feature IDs and shot-local object names into the audit manifest. Build a new location only when the story needs a setting the existing ones cannot support.

**Put new places on the world map.** Give each new location a unique, stable ID, an in-story name, a fictional address (a named trail, shoreline, or route stop where there is no street number), and east/north coordinates on the shared fictional map. Record the district or town and nearby landmarks so routes and neighboring places stay consistent. Add a labeled pin linked to the location entry. Keep confirmed pins stable across episodes, place old ones from approved story geography, and mark unresolved legacy positions as open. Pins use world-map coordinates. Keep local Three.js coordinates and the Blender axis conversion with the scene. An on-screen map uses the same name and pin, readable from its first intended shot.

**Draw the map down to street level.** Follow the location library's map detail standard. Town and regional views show districts, terrain, waterways, and main routes. Street level shows named roads, junctions, footprints, entrances, address pins, transit stops, and landmarks, with a north indicator, legend, and scale where they fit. Verify that routes connect and places line up across views. Interactive maps pan, zoom, search, and show pin details. An in-story map uses the same geography with readable labels and pin.

**Build the set.** After mapped-set reuse, [search the Creator Store with Roblox Studio MCP](creator-store.md) for missing world assets before building. For remaining needs consider CC0 assets from Poly Haven and CC BY models from Sketchfab before original Three.js construction. Check the license on each selected asset page before import and exclude any license with a NonCommercial (NC) restriction. For authenticated Sketchfab requests, read the token from the project’s `.sketchfab_token` inside the process making the request. Never print the token, log it, or include it in chat or generated files. If the file is missing, ask the user to place it in the project folder.

For locations with trees use Three.js instancing, seeded placement and varied silhouettes. Preserve their placement through transfer. Credit every CC BY model in the project’s `CREDITS.md` with its title, creator, source URL, license name and link, and any modifications.

**Check fit in the set.** Pose the approved Blocky rig at story-important doorways, seats, handles, and held props. Build stairs a character climbs from the stair Action's `kreelux_cycle_rise_z` and `kreelux_cycle_travel_y`, scaled to the fitted rig, with the treads lined up with its plants. Correct scale or placement, keep the character's proportions, and recheck from the planned camera. Show one such check in the character-scale still.

**Dress the whole location** along each planned camera's sightline, through the foreground, middle distance, and horizon. Dress the views through open doors and windows as part of the same place. Use terrain, routes, habitat, and the time of day to decide where features and everyday activity belong. Give ordinary details a place even when the script never mentions them.

- **Forests and green spaces.** Use trees with recognizable bark, branches, and foliage at distances where those details read. Vary tree age, spacing, and grass height with the habitat and maintenance. Place flowers, rocks, and leaf litter where they accumulate or grow, and put wildlife where it can feed, shelter, or cross.
- **Cities and streets.** Follow [the town approach](#apply-the-same-approach-in-town), with signs, benches, curb markings, and planting where the street calls for them.
- **Buildings and homes.** Furnish rooms for their everyday use. Add details such as coats by the door, family photos, books on shelves, dishes in a kitchen, or tools beside a workbench. Dress corners and adjoining spaces the camera can see so the room feels occupied even when the action centers on one prop.
- **Beaches and shorelines.** Use white sand by default, with a darker wet edge at the waterline. Scatter colorful starfish and varied seashells in small groups along the shore and around tide pools. Dress the coast with driftwood, rocks, dune grass, or other coastal plants where they fit. On an inhabited beach, add signs of use such as footprints, towels, boardwalk steps, or fishing gear.
- **Underwater.** Match the scene to its depth and habitat. Use varied features such as rippled sand, rocks, seagrass, kelp, sponges, or coral where they belong. Stage fish or other sea life at different distances where appropriate and carry their movements into the animation plan. Use the water's color and visibility to give the scene depth.

**Design the environment in Three.js.** Build sky, haze, reflective water, ice, submerged geometry, timed effects and crowd placements in the JS scene. Model the visible depth, materials and fixtures before review. Keep any required final ray tracing for the Blender finish.

**Native finish and older Blender builds.** Match the approved Three.js surfaces with the following renderer settings. Reuse imported geometry on new videos. For legacy native construction use `build_sky.sky` skies (day, golden, sunset, night, aurora) with `distance_haze`, and mirror-like water and ice with life beneath and `underwater_view` below. **Ray trace all water, from sea to puddle:** build it with `build_world.water_surface`, listing the bed, shore, posts, and hulls in `beneath`; give hand-built shapes `water_material`, or keep their own material and call `ray_trace_water` on it. Use `ripple` 0.2–0.5, and `depth` 1.5–2 for sea or harbor, 3 or more for clear shallows seen from above. End posts and rocks 0.3–0.5 m under the surface, keep submerged rocks away from a waterline camera, and make everything under water opaque. Reflections hold only what is in frame, so keep what should reflect in shot. Use `surface_effects` and sprite puffs for explicitly planned graphic cues. Match physical effects to the surrounding light and material. Fill crowds with `build_crowd`. Model the visible thickness, bevels, seams, and fixtures. Use realistic PBR materials unless the project specifies another look, with CC0 Poly Haven textures for stone, timber, and plaster: base color, roughness, and normal or bump maps as needed, scaled to the set and characters. Give each surface its real material response, including paper fibers, woven fabric, painted metal and glazing. For a rainy street, keep dry stones rough, lower roughness in wet patches to catch reflections, and give the joints visible depth. Use the [cinematic rendering guide](blender.md#cinematic-3d-rendering) so the foreground, middle distance, and background read as distinct layers in the test stills.

**Build natural surfaces at camera scale.** Keep the environment photoreal around the toy-plastic cast. Apply these details where they read in the shot.

- **Water and sand.** Shape a sloping bed through the waterline. Let the changing depth reveal submerged pebbles and soften their contrast farther out. Scale sand color, roughness and normal maps together. Vary the wet edge with the terrain, darken the grains and lower roughness there. Check for floating stones and abrupt seams in grazing light.
- **Ice.** Use `clear_surface` for a sheet. Build close broken ice as closed, irregular pieces with chipped edges, varying thickness and a transmissive material (IOR about 1.31). Break up fine fractures, cloudy layers and trapped air so the ice has clear areas. Check the silhouette against the water and the shadow where it rests on sand.
- **Trees.** Vary crown shape, spacing and height in clusters. Give foreground trunks roots, bark and branching depth. For distant stands, use lighter instances or silhouettes derived from the same trees where the camera move permits. Check for repeated profiles, black gaps in overlapping foliage and flat edges as the camera moves.

Judge these details in the Three.js design views at the planned framing. Verify them again in the final render. Label the renderer when comparing stills.

**Show the result.** Use the approved style reference without asking again. Show it beside one background still per distinct location route, including every set a character travels through. Include the character-scale still and [asset review sheet](#review-the-built-assets) with the closest views of key props. Check the opening, widest reveal, and end of each camera path for repetition, bare surfaces, exposed edges, and broken routes, and check every visible sign crop. Show the stills in the Step 6 result and ask what to keep or adjust before lighting.

**Save old and new locations in the vault.** Use the project-local `.agents/skills/obsidian-second-brain/SKILL.md` workflow. Backfill prior sets as you find them and update an existing entry when the same location returns. Save the approved editable Three.js modules, packed assets, dependency list and design views. Keep native finish copies or prior approved Blender collections under `Roblox Second Brain/raw/worlds/Kreelux/` with the original buildings, houses, modeled interiors and exteriors, materials, and required dependencies intact. Record the collection, source episode, reference images, credits, and map entry. Verify the set, buildings and interiors load in a fresh scene with the matching tool. Save the updated map and show where the location sits when its pin is established.

Model modular exteriors and signs in Three.js. Keep wide views and legible crops for [Checkpoint 1](three-animation.md#checkpoint-1-in-threejs). Retain the [native helpers](blender.md#modular-exteriors-signs-and-cameras) for prior Blender plans.

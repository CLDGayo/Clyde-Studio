# Winter worlds and physical contact

Use the normal 15 production steps. During the existing planning session, record the reference frame bounds, camera anchors, material palette, actor proportions, action beats and contact changes. Preserve the approved cast in original stories. Only use reference-specific actors when recreating supplied material.

[Check the dressed pose and composition](shape-priority.md) against supports and stable landmarks. Keep the skater silhouette separate from reflected pixels and ice spray. Match the slab outline and water boundary before adding fractures and reflections. Verify contacts on the evaluated meshes.

## Steps 4–8

Copy the complete scripts/winter directory with its internal paths into the editable take. Use the existing Three.js browser import map with the core and addons from the same revision. Generate procedural maps in a browser canvas. Keep all setup, camera, modeling, movement and repairs in Three.js.

- Import kit from kit.mjs and call kit(THREE, scene, camera, seed). Use Y up, metres and absolute seconds. The supporting skater rigs have independently poseable head, trunk, limbs, blades, jacket, scarf, race number and expression controls. Style numbers 0 through 15 are supporting cast. Use the approved lead rig for Clyde.
- Call k.world('day'), k.world('night') or k.world('dusk') once. The ice uses planar reflection, surface scratches and light transmission. For underwater shots pass {ice:false} as the second argument and build a separate underside. Set the mountain radius and relief to fit the route and verify no horizon clipping.
- Place a seeded fishing village with village from village.mjs. Use racePack from race_assets.mjs for instanced background skaters. Inspect screen occupancy, clearance and sightlines. A count of instantiated figures cannot establish how many are visible.
- k.whale(parent,x,y,z,yaw,scale) creates a whale facing local +Z. Call swim(seconds) for flipper, body and fluke motion. Use the returned body for the actual moving support test. The fracture function in lib/fracture.mjs adds a movable slab and shaded fissures to k.surface. Background cracks are a surface effect. The slab has geometry. Neither model solves fluid or ice mechanics.
- The path helper in lib/camera_curve.mjs interpolates eye, target, field of view and roll with bounded slopes. Store one row per keyed time. Prevent a target from crossing the camera or the up vector. Check overhead moves using continuous orientation or a separate roll path. Run cameraAudit from lib/plane_contact.mjs on each shot's samples with index and orientation fields. Its 12-degree review threshold is diagnostic. Compare warnings to source motion instead of automatically smoothing intentional cuts.
- For rigid, posed contact against a planar support instantiate contact(THREE, actorRoot, support, {radius}) after setting the pose. The support object's origin defines the surface at local Y=0. Use a footprint radius entirely inside the real support. For a lifter beneath a slab use {underside:true, offset:-thickness, radius}. Inspect measure().gap at every loaded frame and between keys. Positive means a gap. Negative means penetration. A missing support is a separate failure. The place() method translates along the plane normal and returns measured before and after results. Recheck contact and screen position. Do not solve away intentional flight. Check pressure points, grip, tangential slip, curved edges and other collisions separately. This helper accepts rigid, non-instanced mesh hierarchies only.

Coordinate fracture.update(seconds,amount,tilt,lift,advance) on the returned fracture object with the crossing. The animated water mesh and spray follow the motion of the slab. Test feet on the moving support plane independently. Inspect the skater clothing, eyes, race numbers and whale silhouette under the actual lens. At the existing handoff use the [scene transfer diagnostic](scene-transfer.md) to check crowd motion and water deformation. Check ice reflections by eye.

## Review and finishing

Present the full rough cut first. Keep the existing user feedback checkpoint. Report the exact time of large camera changes, occlusions or misses. Each subsequent authorized repair batch uses the same ledger. Compare edited data to the previously reviewed revision.

A browser reflection, material shader, GPU instance, procedural particle field or frame-swapped face does not automatically survive transfer. Bake portable controls and geometry and validate reopened Blender frames and timing at the existing finishing step before making a fidelity claim. Keep Blender limited to approved extraction, finishing, rendering and verification.

Run node tests/test_winter.mjs TAKE_DIRECTORY from the installed skill folder. These tests cover a synthetic moving plane and the camera diagnostics. Report actual shot measurements separately.

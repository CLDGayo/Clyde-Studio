# R6 motion in Kreelux 1.2

Use the [catalog](r6-catalog.md) to choose a starting pose, action and exit. For scripted lookup use [library.json](../assets/r6/library.json). Load only the relevant entries. Use the [transition index](../assets/r6/pairs.json) and [angle grid](../assets/r6/sweep.json) when needed. Keep the motion in Three.js.

## Apply to a shot

- In the single Steps 4–8 plan, record the actor, move ID or custom motion, frame range, support, travel, prop or partner, and exit in the existing rows. Keep approved timing and the vault lookup. If the catalog lacks a needed rig or movement asset, [search Creator Store through Studio MCP](creator-store.md) first. Author the performance in Three.js when no authorized source fits the beat.
- At Step 5 verify the dressed actor, pivot directions and scale. The supplied [hulls](../assets/r6/clyde-hulls.json) are from the approved blue-jacket Clyde. They are a measurement fixture only. A different outfit, hairstyle or skeleton needs its own measured local positions, bounds and hull vertices. Keep the actual face, accessories and six rigid parts. No artificial elbows, knees or independent boot keys.
- At Step 8 load the clip on a matching rig or retarget the channels on a copy. Fit timing, anticipation, moving supports, contact, balance, sight lines, facial acting and release to the actual shot. Use a single owner per channel. Check the camera, dressed meshes, torso seams, sole and hand witnesses, props, other actors, support and continuity at delivery FPS. A clean grid cell or clip result cannot clear a shot.
- Finish the whole animation and show the Step 9 movie. Carry issues into the existing Step 10 two-batch repair budget. Keep Blender for approved extraction and final finishing and verification. Keep the existing approvals and Graphify record. Record the actual workflow fingerprint as before. Include 1.2 and motion IDs in the existing implementation notes when relevant.

## Read the statuses

**Ready** means a body motion candidate on the tested fixture. **Study** means a starting performance with an explicit fit requirement. Read its note. A reach needs a hand target, stairs need real treads and climbing needs rungs. A swimming clip carries no water simulation. A rigid kneel or crouch expresses intent within R6 limits. Plan these around the support and camera. Face reactions are separate from these body tracks.

The [motion GLB](../assets/r6/R6-Motions.glb) contains controls and clips only. One clip per ID, including one-second pose holds. The 13 familiar starter names are Three.js interpretations. The historical Blender Actions and their native tests remain separate. Keep face selectors, geometry and appearance on the approved actor.

## Three.js example

Import the modules from a project-local copy with their relative paths intact. Pass the episode's existing Three.js instance. Read JSON once. This example runs from the skill directory with the project Three.js package available.

```js
import * as THREE from 'three'
import fs from 'node:fs'
import { controller, bridge } from './scripts/r6_motion.mjs'
import { lookupSweep } from './scripts/r6_sweep.mjs'
import { pairStatus } from './scripts/r6_pairs.mjs'
const load = file => JSON.parse(fs.readFileSync('assets/r6/' + file, 'utf8'))
const rig = controller(THREE, load('clyde-hulls.json'), 'CLYDE')
const clip = rig.bake('Walk_Clean', 60)
const placement = new THREE.Group()
placement.add(rig.root)
rig.sample('Walk_Clean', 0.25, 2)
const index = load('pairs.json')
console.log(pairStatus(index, 'Walk_Clean', 'Greet_L'))
const blend = bridge(rig, 'Walk_Clean', 'Greet_L')
blend(0.5)
const pose = lookupSweep(load('sweep.json'), [13,13,4,4,4,4])
if (pose.clear) rig.applyGrid(pose.angles)
```

The controls are empty until bound. Attach each mesh in its verified local rest space or bind the baked clip with AnimationMixer to exactly matching actor nodes. Use separate placements for different actors. Never attach a character twice. The seven names are PREFIX_ROOT, PREFIX_torso, PREFIX_head, PREFIX_armL, PREFIX_armR, PREFIX_legL and PREFIX_legR. The torso, legs and head/arm parent spaces matter. Torso and legs are children of ROOT. Head and arms are children of torso. Metres, Y up, +Z forward. Preserve local scale. The controls own position and quaternion tracks. Keep a separate parent for shot placement.

Sample phase from 0 through 1, with a zero-based cycle number only for loops. Sampling is absolute. Baking returns a Three.js AnimationClip and resets controls to REST. A traveling GLB contains one cycle. Accumulate cycle travel with sample or on the outer placement, once only. Repeating the GLB alone will snap back. Anchor the next clip at the previous endpoint. A bridge is a local shape preview, with outgoing root direction and datum held. Reconcile the incoming heading, momentum, height and contact in the shot.

## Coverage and limits

- The library contains 92 named poses and 121 named actions. The controller checks use 24, 30 and 60 samples per second with rounded interval counts and exact endpoints. Looping entries run for six cycles. Of 62,350 time samples, 36,007 explicitly check nonadjacent convex hulls. Subsequent cycles repeat the same relative transforms. Loaded shoe height uses the leg hull. Horizontal drift uses a fixed witness. It does not establish rolling sole contact.
- Every ordered pair has a result across 17 evenly spaced phases, using equivalent endpoints once. In pairs.json, a dot means no sampled overlap, S includes a study and X flags a possible overlap. The alternatives array gives two separately screened edges via REST for each X. Use only if rest makes physical and narrative sense. Otherwise reblock, preserve a held object or fit a custom transition. Never insert an automatic stop or treat a pair as an approved handoff.
- Pose IDs 0 through 72,335,024 cover 27 torso × 27 head × 21 choices per arm × 15 per leg. Each cell is addressable using lookupSweep with an ID or six indices. The grid uses local XYZ Euler degrees. Pairwise compatibility masks encode the full Cartesian product without storing millions of duplicate files. A separate set of 531 single-axis samples uses 5° increments. These finite sets exclude infinitely many intermediate rotations and action sequences.
- The grid checks ten pairs among the head and four limbs using oriented boxes and convex hulls. It conservatively flags inconclusive cases. It excludes seams to the torso, exact surfaces, prop and partner contacts, balance, world collisions and changes between samples. For new geometry run buildSweep and assess again. Never reuse results from the wrong actor.

## Recheck the installed release

From the skill folder, set PROJECT to a local production project whose dependencies already include Three.js. These commands read the release fixtures and require no Blender edits.

```sh
node tests/test_r6_motion.mjs "$PROJECT" --pairs
node tests/test_r6_sweep.mjs "$PROJECT" assets/r6/clyde-hulls.json
```

The first test recomputes the motion and transition screens and compares the actual exported binary keys. Append --dressed and the path to the matching Clyde-Motions.glb to check the full demonstration asset as well. The second compares a small exhaustive grid against direct geometry checks and exercises boundary and invalid input cases.

## Close the shoulder on raised arms

An R6 arm turns about the middle of its top edge, so an arm raised or spread beyond about 45 degrees leaves daylight at the shoulder. Slide it toward the body until it touches, then check the pose from its shot camera. The motion audit does not see this gap (We Woke Up in Steal An Egg, T04 and T05).

For a prop that is thrown, carried or handed over, look at every second frame from the shot camera. Checking only the throw and the catch misses a path that crosses a face (same episode, T12).

## Keep several heads on one body apart

When heads on one body move against each other, measure two things on every frame of the shot: how much of each head is inside another, and how much of each the shot camera sees. Heads that pull toward the middle merge, so let them argue by pulling apart, and turn the middle face instead of swinging its neck. Do this for the whole shot. A fix on the counted line alone left the same overlap two seconds later (same episode, T12).

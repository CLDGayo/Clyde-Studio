# R6 outfit library

Preserve Clyde’s established look and approved wardrobe on every returning role. Choose an outfit for a new actor or explicitly requested costume change. Record the ID, color, actor and any fit adjustments in the existing Step 5 cast plan. Use the [Creator Store procedure](creator-store.md) for a missing family.

## Fit in Three.js

The [production lookbook](../assets/outfits/lookbook.jpg), [outfit index](../assets/outfits/index.json) and [editable wardrobe module](../scripts/outfit_library.mjs) contain original geometry for the Kreelux video workflow. Each preset includes the top, sleeves, trousers and shoes. The local fitting room (local folder, not included) previews color, hair and skin combinations and exports the outfit alone.

| Family | IDs |
|---|---|
| Casual | `hoodie`, `denim`, `flannel` |
| School | `blazer`, `sailor`, `varsity` |
| Sport | `track`, `puffer`, `rugby` |
| Work | `baker`, `mechanic`, `rescue` |

Copy the module into the episode. Provide an actor-specific set of bare rigid pivots from the [R6 motion guide](r6-motion.md) in the reference scale with +Y up and +Z forward. Keep the head, hair, hands and face controls. Hide or remove old clothing on the working copy only. Do not stack two outfits or leave full limb meshes poking through fitted fabric.

```js
import { createOutfit, attachOutfit, releaseOutfit } from './outfit_library.mjs'

const clothes = createOutfit(THREE, 'denim', { actor: 'EXTRA_01', color: '#476ca1' })
const fitting = attachOutfit(rig.nodes, clothes)
// When retiring this preview after export
// fitting.restore()
// releaseOutfit(clothes)
```

Use distinct actor IDs. Omit color to keep the preset. Each group moves with its own `torso`, `armL`, `armR`, `legL` or `legR` pivot. For a standalone preview, load the corresponding `assets/outfits/<id>.glb` with its neutral pivots. Keep vertex colors through export and finishing.

At the existing cast review, check hair against the collar, underarms, sleeve ends, hands, hip seams and soles in the actual action. Lift each leg to its largest planned swing: a gap under the belt shows only there. Recompute dressed bounds and movement limits. Check the full performance in the normal review and keep all repairs in Three.js.

## Roblox Studio collection

Open the local Studio wardrobe (local folder, not included) to view 18 R6 mannequins. In Explorer, `ServerStorage > Kreelux Outfits` contains the reusable numbered pairs. The clothing folder (local folder, not included) can be inserted separately into a Studio project. Each pair contains only a Shirt and Pants, with source ID and creator attributes on the folder. Parent the two clothing instances directly under the target R6 character for display in Studio. Roblox resolves the template IDs online.

Use the [Studio source index](../assets/outfits/studio-sources.json) to look up each numbered pair. The display labels are local descriptions. The Creator Store items are for Studio use under the [Creator Store terms](https://en.help.roblox.com/hc/en-us/articles/21308223046932-Creator-Store-Terms). Keep their templates out of the Three.js and Blender libraries. The production designs have separate IDs and geometry.

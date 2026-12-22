# R6 accessories

Use optional pieces for new roles and requested costume changes. Keep Clyde and returning cast members as approved. Choose once in the existing Steps 4–8 plan or a direct Step 5 request. Record actor, accessory ID, color, pivot, offset, scale and any intentional on-screen changes with the cast. Use the [Creator Store procedure](creator-store.md) for missing families.

## Fit in Three.js

Open the interactive fitting room (local folder, not included) to rotate, recolor and download individual pieces. The [lookbook](../assets/accessories/lookbook.jpg), [GLB index](../assets/accessories/index.json) and [editable module](../scripts/accessory_library.mjs) use original Kreelux geometry. Use one piece per slot.

| Slot | R6 pivot | Production IDs |
|---|---|---|
| Hat or headphones | head | `cap`, `bucket`, `cowboy`, `beanie`, `straw`, `crown`, `headphones` |
| Eyewear | head | `round`, `square`, `shades`, `goggles` |
| Bag | torso | `school`, `hiking`, `satchel` |
| Neckwear | torso | `bow`, `scarf` |

Copy the module into the episode. Use the [R6 motion guide](r6-motion.md) pivots in metres with +Y up and +Z forward. Provide the actor’s ID to keep object names distinct. Omit fit options for the preset.

```js
import { createAccessory, attachAccessory, releaseAccessory } from './accessory_library.mjs'

const pack = createAccessory(THREE, 'school', {
  actor: 'EXTRA_01', color: '#346dba', offset: [0, 0, 0], scale: 1
})
const mount = attachAccessory(rig.nodes, pack)
// When retiring this piece after export
// mount.restore()
// releaseAccessory(pack)
```

Each original GLB contains one accessory at its local pivot. For a single loaded instance, use `const piece = gltf.scene.children[0].removeFromParent()` and `attachAccessory(rig.nodes, piece)`. For multiple actors prefer fresh module instances. Keep vertex colors and local transforms through Blender finishing.

At the existing three-angle cast review, check headwear against hair, lenses against eyes and talking faces, shoulders against straps, and neckwear against the collar. Use opaque eyewear only when the acting still reads. Recompute dressed bounds. Check backpack clearance during sitting, climbing and turns. Keep accessories on the body pivots through expression changes. Use the full-cut review for movement issues and make repairs in Three.js within the existing limit.

## Roblox Studio collection

The Studio showroom (local folder, not included) contains 24 numbered R6 displays. In Explorer use the unanchored copies in `ServerStorage > Kreelux Accessories`, or insert the Studio model folder (local folder, not included) under ServerStorage. Clone an item before using it on an R6 character with the matching attachment.

```lua
local library = game:GetService("ServerStorage")["Kreelux Accessories"]
local pack = library["17   School bag"]:Clone()
character:WaitForChild("Humanoid"):AddAccessory(pack)
```

See the [Studio source index](../assets/accessories/studio-sources.json) for original titles, creators, listing URLs and attachment names. Display names describe the fitted items. Roblox resolves the referenced meshes and textures online. Keep these downloads in Roblox Studio under the [Creator Store terms](https://en.help.roblox.com/hc/en-us/articles/21308223046932-Creator-Store-Terms). The Studio catalog numbers and the original video designs are independent.

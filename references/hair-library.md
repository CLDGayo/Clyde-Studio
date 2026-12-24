# R6 hair for new cast

Use the [16-style lookbook](../assets/hair/lookbook.jpg) and [index of original meshes, colors and Studio links](../assets/hair/index.json). Preserve Clyde’s curls, approved cast identities and the original rigs. Fit new characters or an explicitly requested restyle on a working copy.

| Family | Style IDs |
|---|---|
| Short | `crop`, `quiff`, `peaks`, `curtains`, `hawk`, `sweep` |
| Textured | `coils`, `cloud`, `locs`, `puff` |
| Long | `bob`, `waves` |
| Tied | `pony`, `space-buns`, `braids`, `knot` |

The local assets are original Three.js geometry. Each style includes two related listings found with Roblox Studio MCP. The index records the query, creator, type, ID and URL. Treat these as leads for Studio use. [Creator Store terms](https://en.help.roblox.com/hc/en-us/articles/21308223046932-Creator-Store-Terms) restrict the purpose of acquisition to Studio. Keep external files and scripts out of the episode unless an independent authorized source is verified. [Search for missing families](creator-store.md) as usual.

## Fit in Three.js

Record the style, color, accent, actor and any offsets in the existing cast plan. Consider silhouette at the shot size, headwear and the intended performance. Copy the [module](../scripts/hair_library.mjs) into the episode. Use the existing Three.js instance. Each style accepts any of the twelve palette keys or a six-digit hex color.

```js
import { createHair, fitHair } from './hair_library.mjs'

const hair = createHair(THREE, 'braids', {
  actor: 'EXTRA_03', color: 'chestnut', accent: '#89d3c3'
})
fitHair(THREE, hair, bareHead)
bareHead.parent.add(hair)
```

Use a rigid, full-size mesh covering the whole bare head, in the head pivot’s local space with +Y up and +Z facing forward. For another orientation, align a working pivot first. Keep the hair and visible face as siblings. A flat decal, hidden layer or bounds including old hair will give an incorrect fit. Use unique actor IDs. To change a preview, call `releaseHair(hair)` on the generated instance after use. Do not dispose shared copies that other actors still need.

Alternatively load the selected `assets/hair/<id>.glb` and fit its first scene child. Each file contains a single hairstyle with its default materials and vertex shading. For multiple instances rename the root and all mesh nodes uniquely before export. Keep the head pivot, colors and rigid attachment intact during transfer. For Studio use, the original GLBs can be [imported as meshes](https://create.roblox.com/docs/art/modeling/3d-importer). Fit the scale and attachment in Studio before treating one as an avatar accessory.

## Check in the existing reviews

- **Step 5.** Verify front, three-quarter and rear views. Check eyebrows, eyes, mouth, glasses, hats, collars and shoulders through the planned head turns. Under a helmet or hat that comes off, measure the hair against the lining. If it clears, keep it on throughout, because switching it on as the hat lifts shows as a pop. Measure new dressed bounds and hulls. The stock Clyde hull describes his own hair.
- **Steps 8–11.** Keep one hair instance under the pivot when baking [speech](talking-faces.md). Check the actual poses and camera paths, including raised arms, leans and cuts, within the normal full-cut workflow. These are rigid styles. Author any needed secondary movement in Three.js. Preserve it through the existing handoff.

<h1 align="center">Clyde Studio</h1>

<p align="center">
  <strong>A Three.js toolkit for making original Roblox-style animated stories.</strong><br>
  Plan a Short or a long-form film with an agent, then direct the cast, cameras and final cut.
</p>

<p align="center">
  <a href="SKILL.md"><img alt="Skill version 1.2" src="https://img.shields.io/badge/skill-1.2-F59E42?style=flat-square&amp;labelColor=243244"></a>
  <a href="references/three-animation.md"><img alt="Three.js r180" src="https://img.shields.io/badge/Three.js-r180-0284C7?style=flat-square&amp;labelColor=243244"></a>
  <a href="references/r6-catalog.md"><img alt="213 R6 clips" src="https://img.shields.io/badge/R6-213%20clips-0D9488?style=flat-square&amp;labelColor=243244"></a>
  <a href="references/three-finish.md"><img alt="24 frames per second" src="https://img.shields.io/badge/fps-24-9B6DD6?style=flat-square&amp;labelColor=243244"></a>
</p>

<p align="center">
  <a href="#quick-start"><strong>Quick start</strong></a> &nbsp;·&nbsp;
  <a href="#direct-a-story">Story</a> &nbsp;·&nbsp;
  <a href="#cast-library">Cast</a> &nbsp;·&nbsp;
  <a href="#production-guide">Production</a>
</p>

<p align="center">
  <a href="assets/city-crossing-cinematic.png"><img width="71%" alt="City Crossing, a street full of block characters, yellow taxis and café storefronts" src="assets/city-crossing-cinematic.png"></a>
  <a href="assets/one-scoop-above-earth-cover-reference.png"><img width="25%" alt="One Scoop Above Earth cover study, with Clyde holding a spoon above the clouds" src="assets/one-scoop-above-earth-cover-reference.png"></a>
  <br>
  <sub><a href="references/world-backgrounds.md#city-crossing-visual-standard">City Crossing</a> · World study &nbsp; / &nbsp; <em>One Scoop Above Earth</em> · Cover</sub>
</p>

## Quick start

Try the motion library with **Git and Node.js** in a Bash or Zsh terminal. This example runs offline after cloning, with no package install or external assets.

```sh
git clone https://github.com/CLDGayo/Clyde-Studio.git
cd Clyde-Studio
node --input-type=module <<'JS'
import { describe } from './scripts/r6_motion.mjs'
const jumps = describe().filter(move => move.id.includes('Jump'))
console.table(jumps, ['id', 'duration', 'loop'])
JS
```

You’ll see three choices for a jump. Hold `Jump_Apex` for a freeze frame, use `Jump` for a 1.8-second action, or choose `Long_Jump` for a 1.95-second leap. Browse the [full catalog](references/r6-catalog.md) or [bind a clip to a rig](references/r6-motion.md#threejs-example).

## Direct a story

Clyde Studio ships as the **`kreelux` agent skill** for Codex and Claude Code. Open the cloned folder in your agent and point it to [SKILL.md](SKILL.md). Try this prompt to start with a story choice.

> Read SKILL.md and start Step 1 for a Short. Every time Clyde crosses the street, the same taxi drops off an older version of him. Give me three possible endings and wait for my choice.

Once you choose a direction, the skill maps spoken words to actions and camera moves. You can review the whole story plan before building the sets, then watch the cut with sound before rendering.

| Format | Frame | Direction |
| --- | --- | --- |
| [Short](references/story-and-voice.md) | 1080 × 1920 · 24 fps | Follow Clyde through one vertical story. |
| [Long form](references/long-form.md) | 1920 × 1080 · 24 fps | Render chapters separately and join them into one film. |

## Cast library

Choose a look, then pair it with one of **92 poses** or **121 actions** for a six-part R6 character. Select a lookbook to see the full collection.

| [16 hairstyles](references/hair-library.md) | [12 outfits](references/outfit-library.md) | [16 accessories](references/accessory-library.md) |
| :---: | :---: | :---: |
| [![Hair lookbook with curls, braids and short cuts](assets/hair/lookbook.jpg)](assets/hair/lookbook.jpg) | [![Outfit lookbook with school, sport and work clothes](assets/outfits/lookbook.jpg)](assets/outfits/lookbook.jpg) | [![Accessory lookbook with hats, glasses and bags](assets/accessories/lookbook.jpg)](assets/accessories/lookbook.jpg) |

<details>
<summary><strong>Explore the optional drawn faces</strong> · 21 expressions and 8 mouth shapes</summary>

[![Expressions from neutral and delighted to worried and suspicious](faces/feelings.png)](faces/README.md)

Run `node faces/test.mjs` to check the bundled [drawn faces](faces/README.md). The default [talking faces](references/talking-faces.md) use a separate local cast library.

</details>

## Production guide

New films use **Three.js from scene setup through final render**. Older projects with an approved Blender finish follow the [existing project guide](references/three-finish.md#which-videos).

| Steps | What you make | Guides |
| :--- | :--- | :--- |
| 1–3 | A premise, timed voice track and shot plan | [Story formats](references/story-formats.md) · [Whole story plan](references/whole-story-plan.md) |
| 4–8 | An editable 3D world with a dressed cast, camera paths and animation | [Scene setup](references/three-animation.md) · [Worlds](references/world-backgrounds.md) · [Camera](references/film-camera.md) |
| 9–12 | A full cut with sound, followed by playback and frame checks | [Review](references/prepreview-audit.md) · [Visual targets](references/targets.md) |
| 13 | A captioned MP4 checked against the approved cut | [Final render](references/three-finish.md#step-13-draw-the-film) |
| 14–15 | Optional publishing and an editable archive, each on request | [Release and archive](references/youtube-packaging.md) |

### What you need for a film

- **Rendering** uses Node.js, `three@0.180.0`, Playwright with Chromium and WebGL 2, Python 3.10+, uv, FFmpeg and FFprobe. Follow the [project setup](references/three-animation.md#plan-and-measure-once) in your episode folder.
- **Asset discovery** uses [Roblox Studio MCP](references/creator-store.md) when a scene needs something outside the available libraries.
- **Local resources** include the private cast library, Roblox Starter Rigs, Roblox HD Faces and third-party packs. Supply your own authorized copies for the scenes that use them. The [Minecraft motion](references/actions-library.md), [lighting](references/minecraft-lighting.md) and [sound](references/minecraft-sounds.md) guides describe integrations with separately installed assets.

---

<sub>Clyde Studio is an independent project with no affiliation to or endorsement from Kreelux, SensBlox or Roblox.</sub>

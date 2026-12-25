# Faces

Living, drawn faces for R6 heads. The eyes, brows and mouth are ink shapes that can take any size, so characters can talk smoothly and show feelings while they talk.

**This is separate from the working face maker.** `scripts/talking_faces.mjs`, `scripts/face_library.mjs`, `scripts/speech_cues.mjs` and `references/talking-faces.md` stay the default. Use Faces only when the user asks for it for a video, and use one system per video. Never change the default files to suit Faces.

![Feelings](feelings.png)

## The movement

Measured frame by frame from a film clip the user supplied. No picture or artwork from it is in this folder.

- **Jump, then ease.** A mouth changes to a new kind of shape in one frame, then keeps easing inside that shape until the next one. Never cross-fade between shapes.
- **Every frame counts.** Faces run on all 24 frames each second. They do not step on twos.
- **Hold 2 to 4 frames** for most talking shapes. Loudness sets how wide each one opens, and no two are the same.
- **The mouth follows the look.** Eyes, brows and mouth slide together toward what he looks at, and the mouth can sit off centre.
- **Two brows, two jobs.** Uneven brows read as thinking, teasing or doubting.
- **Change a feeling during a head turn or a blink.** Every change brings its own blink.
- **Mouth changes never smear.** They hold for a whole frame. The final render's normal motion blur still softens the ink when the head or camera moves fast. If a shot needs it sharp, key `motion_blur_shutter` as [the animation guide](../references/three-animation.md) describes.

## Use it (Steps 5 to 8)

1. Copy this folder to `04_three/faces-ink/` and `scripts/speech_cues.mjs` beside it. The default face maker already uses `04_three/faces/`.
2. Fit the cameras first. `rigidBounds` in `shot_tools.mjs` stops at ink meshes. The ink lies on the face, so the head's own bounds already cover it.
3. Call `animateFace` once per actor for the whole clip. Add its tracks to the one clip you export, and set the head turn from `head[f]` on every frame.

```js
import {speechCues} from './speech_cues.mjs';
import {animateFace, loudness} from './faces-ink/faces.mjs';

// words: [{word, start, end}] in seconds from the clip's first frame, in order, no overlaps.
// samples: mono Float32Array of the dry voice. lines: [first, last] in frames, the last one included.
// Frame 0 is the clip's first frame everywhere. speechCues counts from 1 unless you say firstFrame: 0.
const cues = speechCues(words, {fps: 24, firstFrame: 0, endFrame: frames - 1, samples, sampleRate});
const loud = loudness(samples, sampleRate, frames, 24);      // the dry voice, never the music mix
const face = animateFace(T, {
  actor: 'CLYDE', head: a.head, face: a.face,                // face is the head mesh inside head, looking along +Z
  skin: a.skin, marks: (c, n) => drawFreckles(c, n),         // plain skin plus freckles, drawn on an n × n canvas
  frames, cues, lines: [[40, 56], [113, 147]], loud,
  feelings: [{frame: 0, feel: 'neutral'}, {frame: 34, feel: 'smug'}, {frame: 112, feel: 'grin'}, {frame: 182, feel: 'ashamed', amount: .8}],
  gaze: [{frame: 0, x: -.8}, {frame: 66, x: .8, y: .3}],     // -1 to 1, + is the right of the picture when he faces us
  look: {eyeY: .17, browY: .36}, colors: {eyes: '#0a0808'}
});
tracks.push(...face.tracks);
a.head.rotation.set(body.x + face.head[f].x, body.y + face.head[f].y, body.z + face.head[f].z);  // set fresh, never add to the last frame
```

- **To show frame f** use `mixer.setTime((f + .25) / 24)`. Plain `f / 24` can show the frame before.
- **One voice file for everybody:** make the cues once and pass them to every actor. `lines` decides whose lips move. **Separate files:** give each actor only their own cues. Joined lists fail when two people talk at once.
- **Leave `skin` out** when the head already has a bare material. Never leave the painted face underneath.
- **`colors`** changes one ink: brows, eyes, glint, lines, lips, cavity, tongue, teeth.
- **`acting`** scales the head nods. Use 0 when the body motion already covers them.
- **`seed`** changes the small variations. The same seed always gives the same performance.

## Fit the face to the head

`look` places the features. Units are half the head's width, from the middle of the head. Defaults:

`eyeX .23, eyeY .2, eyeW .066, eyeH .112, browY .4, browW .145, brow .027, mouthY -.42, line .026, glint 0`

- `brow` is the brow's weight, `line` is the mouth's outline, and `glint: 1` adds a highlight to each eye.
- Keep brows below the hair or hat. Check `surprised`, `laughing` and `curious`, which lift them most, with the head turned both ways.
- **Glasses:** put `eyeX` at the lens centres (lens centre minus head centre, divided by half the head's width). With a hat as well, the brows go inside the lenses: `{eyeX: .337, eyeY: .1, eyeW: .06, eyeH: .09, browY: .26, browW: .11, brow: .022, glint: 1}` fits round glasses. Look at gaze x -1 and 1 too.
- Give each actor their own brow weight and eye height so the family does not look alike.

## Direct the face

- Give a feeling for each **thought**, not each line. Listeners need them too, and they often react before the speaker finishes.
- Say one thing and feel another: `bluffing` under a proud line, `hopeful` under a worried one.
- Let the big faces land on their own. Hold `surprised`, `scared` or `delighted` for at least 12 frames with no words.
- Leave a feeling alone for at least 10 frames.
- **Stay off the cuts.** Change a feeling or gaze at least 4 frames before a cut or 6 after it. Otherwise the new shot opens on shut eyes.
- Look before you move: change `gaze`, then turn the head 2 to 4 frames later.
- Keep shoulders and other people's shadows off a talking mouth.

## Export and check

The ink is ordinary mesh with stored shapes, under the head. It travels in the GLB, and `three_handoff.py` accepts it unchanged.

- Keep every `ACTOR_ink_…` mesh name. A recorder that copies the scene must add `face.tracks` itself.
- Put each `ACTOR_head` in the take's `controls`. Do not list ink or heads in `take.faces`, and write no face events. Turn off the default selector layers for these actors.
- Save the proof beside the take: `ink-proof.json` is `Object.assign({}, ...everyFace.map(f => f.proof))`.
- Hide a head by hiding the head, not the ink.
- The dark ink leaves here with specular 0, so it stays black in strong light. Final-look tools must not change `_ink_` materials.

Three checks take the place of ones that cannot see ink. Run them every time:

```bash
F="$HOME/.codex/skills/kreelux/faces"
node "$F/test.mjs"
# Steps 9 and 13, instead of caption_faces.py. It lists places to look at.
uv run "$F/check_captions.py" take.json review/rough-cut.mp4.captions.json ink-proof.json
# Step 11, on transfer.blend and after every save of the finishing file. three_handoff.py cannot see a frozen face.
blender -b finishing.blend --factory-startup --python-exit-code 1 -P "$F/check_ink.py" -- ink-proof.json
```

If the clip does not start at frame 0 in Blender, add its first frame after `ink-proof.json`.

Then look at real pictures from the front, from the side and in Blender.

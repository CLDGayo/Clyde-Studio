# Talking faces in Three.js

## Choose who speaks

In the existing Steps 4–8 plan, give each visible speaker their own dialogue intervals and expression beats. Keep a listener’s reactions independent. Narration drives a mouth only when the shot shows that actor saying the words. Never drive the cast from a mixed soundtrack.

In Step 5 [stage the selected IDs](three-animation.md#choose-and-stage-faces) into a fresh folder. This includes [speech timing](../scripts/speech_cues.mjs) and [face animation](../scripts/talking_faces.mjs). All 120 faces support speech. Use a separate bank per actor. Inspect the eyes, freckles, glasses and mouth against the dressed head. For a new actor supply a short unique `actor`, Three.js `color`, and any `freckles` or `glasses` flags.

## Animate a line

In Step 8 use the approved take’s integer FPS and inclusive frame range. Times below are seconds from the start of the take. Supply one actor’s sorted, non-overlapping word intervals as `{word,start,end}`. Optional mono `Float32Array` samples and `sampleRate` from the same isolated voice suppress motion in quiet gaps. Keep the same time origin. English spelling and word timing estimate the sounds. For known sounds pass timed ARPAbet rows such as `{phone:'IY1',start:0.2,end:0.37}` in `phones`. These override estimates on the covered frames. Use `SIL` for explicit silence. There is no automatic phoneme transcription.

Use a working copy with a single visible, rigid face mesh with UVs, one material and no children. Keep motion, hair and glasses on the head pivot. Remove tracks targeting old selectors from the working clip. The helper temporarily detaches the old selector meshes under that pivot. Both key lists must start on the first frame and run in ascending order.

```js
import { speechCues } from './faces/speech_cues.mjs'
import { prepareTalkingFaces, bakeSpeech } from './faces/talking_faces.mjs'

const range = { fps: 24, firstFrame: 1, endFrame: 96 }
const expressions = [
  { frame: 1, id: 'popular/nervous', emotion: 'concerned' },
  { frame: 49, id: 'popular/epic-face', emotion: 'excited' }
]
const bank = await prepareTalkingFaces(THREE, faceMesh.material, {
  actor: 'CLYDE', ids: expressions.map(e => e.id)
})
const cues = speechCues(words, { ...range, phones, samples, sampleRate })
const speech = bakeSpeech(THREE, faceMesh, bank, {
  ...range, expressions, cues, visibleRanges: [[1, 96]]
})
tracks.push(...speech.tracks)
take.controls.push(...speech.names)
take.faces.push(speech.names)
events.push(...speech.events)
```

Use the actual episode range, cast, approved emotions and staged IDs. Omit unused optional inputs. List inclusive `visibleRanges` for actor exits and returns, including any time the parent is hidden. Omit the field for continuous visibility. A pause while visible stays in range. Keep expression choices independent of pronunciation.

| Mouth | Use |
|---|---|
| 3 | Closed lips for M, B, P and pauses |
| 4 | Open AH |
| 5 | Spread EE |
| 6 | Round OH |
| 7 | Narrow OO or W |
| 8 | Upper teeth against lower lip for F and V |
| 9 | Tongue for L and TH |
| 10 | Small opening for other consonants and transitions |

For a deliberate reaction, insert or replace a key in the sorted cues and restore the next intended shape. State 0 restores the original artwork, which can already have an open mouth. States 1 and 2 preserve earlier small and wide selectors. Ensure sustained shouts show an open mouth over the specified shout frames.

## Export and check

Merge all tracks into the [single take](three-animation.md#animate-the-whole-cut) and sort the combined [events](three-animation.md#event-sidecar) by frame. Keep discrete scale keys, export all layers with `onlyVisible: false` and `trs: true`, and keep each actor’s layer order. After export and playback, call `speech.restore()` and `bank.dispose()` on the working copy. Retain the original rig and editable cue data.

Check the full rough cut in Step 9. Look for the first spoken sound, closed pauses, handoffs between speakers, changes across cuts and the last word. Apply corrections in Three.js within Step 10’s existing budget. In Step 11 compare the reopened Blender selector with the exported layer on the same frames. The selector value is the layer’s zero-based index in the actor’s group. Map event `open` to `mouth_open` and include the held expression at both shot boundaries in the audit manifest.

**Check the moving hand against the speaking mouth.** When a hand or held prop passes close to a speaker's lips, inspect the shot camera from approach through release, including every frame of the short crossing. Check the lip shapes against the audible syllable at normal speed. A clear prop and correct facial animation can still leave the wrist hiding the word. In Four Beds the wool cleared the mouth before the fist did. A hand passing beside the speaker's cheek with the lips readable is fine.

## Repeat face touch-ups on every mouth

A talking face is a copy of the still one, and the copy keeps its "already touched up" mark. Red heart eyes and freckles then vanish while the actor speaks. Record touch-ups per mouth picture, run them on all eight speaking mouths, and compare still and talking versions side by side (We Woke Up in Steal An Egg, Dad's hearts).

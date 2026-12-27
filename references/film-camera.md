# Film camera

For [hybrid](hybrid-camera.md) videos, use the framing, lens, movement and focus guidance here for individual inserts. The whole-film timing, still-shot quota, lighting and blur settings below apply only to film-only projects. It copies three film clips the user supplied, measured shot by shot (about 85 shots). For a film-style video this page wins wherever another page disagrees about shots, cuts, lens, focus, blur or light. Story, voice, sound, captions, faces, assets and every check stay as they are.

New videos default to [hybrid](hybrid-camera.md). Continuous, film, fast-cut and ocean remain available by request. An episode already in production keeps the style it was approved with, and a 1:1 recreation keeps its source's own shots, cuts, lenses and light.

**The idea: aim the camera at one thing and let the acting happen.** The shot ends when that thing is done. The camera stands still unless a move has a job, and it never moves just to look alive.

## Plan every shot

Fill these into the existing shot rows of `07_lighting_camera_fx_plan.md`, then read the whole list with `checkPlan`.

1. **One thing.** The look, action, object or joke this shot is for.
2. **Size, lens, side and height** from the table below.
3. **Near, middle, far.** Something soft at one edge close to the lens, the sharp subject, and a readable place behind. Where it fits, let the near thing cross or enter during the shot: a car, a head, a leaf. Write `none: why` when a layer is missing, as in a page or sign that fills the frame.
4. **Still, or a move with a job:** follow, reveal, press in or arrive.
5. **How it ends:** a look, a hand action, a finished pose, a hit or a light change.

Use a setup again whenever the scene comes back to it, for example after an insert.

| Size | Head fills, of the frame's short side | Lens | For |
| --- | --- | --- | --- |
| `extreme` | 1.3 | 50–85 | Eyes, only while something new keeps happening in them. Otherwise under 2 s |
| `close` | 0.55 | 35–50 | A feeling or a decision |
| `mediumClose` | 0.42 | 30–50 | Talking |
| `medium` | 0.32 | 24–35 | Talking with hands |
| `full` | 0.24 | 18–24 | Body jokes. The bigger the joke, the wider, longer and stiller |
| `wide` | 0.12 | 14–24 | Where we are |
| `veryWide` | 0.05 | 14–18 | How big the world is |

In a small room a `wide` may not fit. Keep the size and add a number between two sizes, such as `size: 'wide', share: .15`.

- **Height.** Eyes to chest of the character, about 1.0–1.4 m, never an adult's eye level. Go low for someone powerful. Go high, or straight down, to show a place, a pattern of people or someone beaten. Change the height often between shots.
- **Level and centred** by default, square to the room for ceremony and jokes. Tilt the horizon only for a threat, for a hero making a stand, or when someone is off balance or up high.
- **Inserts.** In comedy and how-to scenes about every second or third shot is a hand, a page, a button or a prop, filling the frame with a strip of blurred room. Show the instruction, then cut straight to the deed. A serious talk stays on the people.

## Still or moving

- **Keep about a third of the shots completely still** (20–60%): more in a room or a joke, fewer on a journey or in a big place. In a still shot the acting must be clear: a quick move into a pose, then a short hold while the face keeps acting.
- **Moves run on one straight line at one speed.** A move is either already travelling at both cuts, or it eases for about 2 s to open or close a scene. It stops dead, without bouncing.
- **Push in** very slowly across a whole shot for a turning point, or crash in within 6–10 frames, land and hold for the line. Use a crash at most twice in a Short, and name it in the plan.
- **Snap** from one thing to the next on a page, a sign or a reveal: 5–8 frames, stop dead, hold. Name it in the plan too.
- **Pull back or rise** to show more: a crowd, a place, a surprise.
- **Follow** a walker or a car from in front at the same speed, so they stay the same size while things pass close to the lens.
- **Shake** only for a camera fixed to a vehicle, about 0.5% of the width, once or twice a second, or for one short impact.
- Let actors lean or walk into a still lens to make their own close-up. An empty frame that waits for someone is a strong joke.

## Talk

Use a single, the matching single, and one deep two-shot with one person big in front and one small behind. Skip matched over-the-shoulder pairs. Eyes go just past the lens. Each person keeps their side of the picture. `side` counts from where each person faces, so two people facing each other need opposite signs: `side: 28` for one, `side: -28` for the other. Cross that line only through a centred shot or a visible move. A long speech is one slow push while something changes about every 3 s.

## Cut

- About 17 cuts a minute: about 40 shots in 2:20. The middle shot lasts 2–3 s, but lengths must vary. Mix runs of 0.6–2 s with about one shot in six of 5–10 s. In a long one something new enters, passes or changes every 2–3 s. Long form uses its [own pace](long-form.md).
- Cut on a look, a hand action, a hit, a light change, the start of a movement or a finished pose. An action line may span several shots. Nothing has to land on the first word of a sentence or on the music's beat.
- Change the size by at least a quarter or go 30° round. Jump sizes boldly. The exception is a planned time-skip joke from the same camera, marked `again: true`.
- Still true: a cut never hides a missing contact, and the hero and the action named in the line stay visible.

## Focus

- Focus on the **front of the face**, which is `view.face`, not the middle of the head. On a block head the middle leaves the eyes soft. Give a flat page, sign or screen `deep: 0`, or the focus lands in front of it.
- The tighter the shot, the softer the background. Wide shots stay readable. `aperture` turns that into a lens opening.
- Pull focus only to someone who has just arrived or while something moves: 8–20 frames, land once, stop.
- Keep soft foreground more than 0.6 m from the lens, on one edge or along the bottom, off faces and off the caption.

## Light

- **One warm main light from the side or behind**, never from the camera, through something the viewer can see or guess: a window, a door, a lamp, the sun. It is the setting's one shadow light. Choose the camera's side so that it falls across the cheek.
- **Cool, weaker shade.** Warm and cool belong in the same frame, with the subject in the warm part. Swap them only for danger.
- **Lower the overall light first.** In a test living room, half the sky light and an eighth of the bounce, plus one warm shadowless area lamp at the window and one weak cool lamp opposite, turned a flat picture into this look. Add an extra warm lamp per shot when needed.
- Patches and stripes on the floor and wall: window bars, leaves, a door edge.
- **Daytime** leads with the side light and has a small bright edge on hair and shoulders. Outdoors the sun may also sit behind the people, and far buildings fade paler and bluer. **Night, danger and entrances** lead with light from behind, haze behind the person, and the outline before the face.
- Faces stay among the brighter things and keep passing the [face light check](prepreview-audit.md#lighting-probes). Keep highlights off the eyes and mouth.
- Give each place its own colours, and let one bright lamp, sign or flame in the background mark the depth.

## Upright and wide

Compose for the real shape and never add black bars. In 9:16 the width runs out first, so stack people in depth: look down the couch, table or queue instead of at it. Prefer push, pull, rise and tilt. Sideways travel suits 16:9. Use what fills the top and bottom: a lit floor, a lamp, a ceiling line.

## Build it

[`film_camera.mjs`](../scripts/film_camera.mjs) works in the Step 7 scene and needs no packages. Lens numbers mean the same picture in 9:16 and 16:9. `shot` assumes 9:16: for long form pass `aspect: 16/9` every time.

```js
import {shot, move, pull, aperture, focusRows, checkPlan, place, fov} from '.../film_camera.mjs'
const a = shot({on: head, width: headWidth, faces: 0, side: 28, size: 'mediumClose', lens: 30, height: 1.36})
const b = shot({on: head, width: headWidth, faces: 0, side: 28, size: 'close', lens: 30, height: 1.42})
const view = move(a, b, {start: 100, frames: 48, ease: 'steady'})      // a still shot is just () => a
place(camera, view(frame))      // in the export's frame loop: every camera on every frame, one camera per moving shot
const focus = focusRows(100, 148, view, f => view(f).face, aperture(a, a.face, pointOnTheWall))
const rows = [{id: 'S07', start: 100, end: 148, place: 'KITCHEN', view: a, to: b, move: 'push: he understands',
  near: 'box lid, soft', far: 'wall pictures', key: [-.9, -.4, 0], line: [head, dadHead]}]   // key: the way the main light travels
console.log(checkPlan(rows, {rooms: {KITCHEN: [[-4, .1, -2], [4, 2.6, 3]]}, solids: {KITCHEN: [tableBox, dadBox]}}))
```

- **Eases:** `steady` keeps one speed, `settle` slows to a stop, `rest` eases in and out. A move keeps one lens from start to end. `frames` is the length of the move, so a 2 s ease is `frames: 48` and then it holds.
- `shot` also takes `at` (off centre) and `roll` (degrees of tilt). For a focus pull give `focusRows` the function `pull(from, to, start, frames)`.
- `shot` cannot look straight down. Give `place` your own view for that: `{on, face, eye, aim, size: 'wide', fov: fov(24), aspect: 9 / 16}`.
- `rooms` is the box between the walls, one per place, outdoors too. `solids` are the boxes of furniture and people. Without them the plan check cannot see a camera behind a wall, in a table or passing through a head. Give `line` on every shot of a talk, always the same two people in the same order.
- Read the whole video with `checkPlan`, not one scene: it judges pace and stillness from 8 shots up. Pass `long: true` for long form.
- In the take JSON, mark each still shot `"locked": true` and save its rows as `"focus"`. Give every moving shot its own camera. Still shots may share one when the setup is the same. The review refuses a marked camera that moves, and an unmarked one without movement keys.
- Staging in Step 11 puts the focus on the Blender cameras, so don't call `set_focus` on them. The Three.js movie shows everything sharp. Tell the user that the soft backgrounds appear in Step 11.
- Render with `configure_scene(..., motion_blur=False)`. Outside a planned snap or crash-in, if something crosses more than a tenth of the width in a frame, cut or let a near object pass.
- Pass a crash-in, a snap, or the frame where a steady move stops inside a shot to the motion audit as `--allow-snap START-END`, and a planned empty or frozen frame as `--allow-hold START-END`.
- Measure with `measure_short.py --profile film`, or `--profile long-film` for long form.

**Cost.** Steps 6–8 take about two to three times the work of a long-take Short, and each shot adds a scene setup to the render. Reuse setups, keep shots of one place together, and work out benchmark seconds per frame × frames + warm-up seconds × shots. It must stay under 7,200 s.

Left out on purpose: camera sway, overshoot and black bars, which the clips don't use, and stepped animation, which Kreelux's checks refuse.

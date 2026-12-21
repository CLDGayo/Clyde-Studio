# Matching a supplied camera and grade

Use the existing Steps 4–8 plan. For a reconstruction, identify fixed, recognizable landmarks in the supplied pictures. Build the actual scale, people, terrain and camera route in Three.js first. Use the approved cast and original story in original episodes. Any later creative adjustment stays in the normal Three.js repair budget.

[Measure the blocked composition](shape-priority.md) first. Resolve scale and posed outline errors before adjusting the lens. Use static landmarks to separate actor placement from camera error. Verify the projected water profile after camera changes and before exposure tuning.

## Camera

Keep the uncorrected per-shot JSON. Put the zero-based shot start and exclusive end under `entry` with an `id`. Write one `meta` row per absolute frame containing integer `index`, world `position` in metres, quaternion `orientation` in x, y, z, w order and vertical `fov` in degrees. Use Y up and a camera with an identity parent. The marks file contains the source `size` as [width, height], `fps`, `holdout` as a list of shot-local frame numbers, optional tracking `radius` in frames (default 14), and `samples`. Each sample has a local `frame`, unique landmark name in `point`, fixed XYZ `world` and top-left origin pixel pair `reference`. Label fit frames and at least one other evaluation frame. Avoid spray, cuts, captions and moving people.

Run in the existing OpenCV and NumPy environment with fresh destinations.

```sh
python scripts/track_camera.py source.mp4 shot.json marks.json camera.json
python scripts/shot_palette.py shots.json source.mp4 earlier-cut.mp4 palette.json --fps 60
```

Call `fitCamera(T,camera,solution.offsets,localFrame)` from `reference_camera.mjs` after evaluating the absolute authored pose on each frame. Never compound offsets. Recheck projected landmarks from rendered metadata, angular changes and subject clearance. Compare median and 90th percentile error. A lower median can hide a worse tail. The fit omits reserved labels while optical flow can traverse those frames. Treat the result as calibration. For independent evidence evaluate different shots or unseen landmarks outside the tuning process.

## Exposure

Use contiguous [start,end) shots with an id and matching constant-rate movies with identical frame counts. Set the actual frame rate. The palette tool uses bounded shot statistics from reduced samples and skips a fixed caption band. Check the band against the take. Initialize `displayGrade(T,renderer)` once at delivery size, call its `apply(palette[shotId],localFrame)` after the scene draw and before titles, and dispose it at shutdown. Preserve the approved lighting and review skin, highlights and sky visually. No source picture is a texture or plate.

## Comparison

Keep the prior cut. Align by first displayed frame and verify native raster, rate and every timestamp. Calculate full-frame SSIM including captions using the same pixel format and shot bounds for both cuts. Report increases and regressions in the context of actual pictures. SSIM measures picture structure. Score production tests separately under [production fidelity](production-fidelity.md). Retention is a separate editorial assessment.

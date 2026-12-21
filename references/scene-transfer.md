# Three.js scene transfer to Blender

Use this diagnostic at the existing transfer checkpoint on an approved Three.js project. It carries the visible geometry, GPU instances, effects geometry, camera and lights of consecutive frames from one shot. Keep the verified full-cut handoff and existing review requirements. The cache can expose failures in features a plain GLB may omit. It cannot certify a movie.

## Run in a fresh location

Keep portable.mjs, portable-browser.mjs and portable.py together. The take must resolve its original Three.js and Playwright packages. Its stage.mjs exports open(id) with scene, camera, entry, key and update. The entry uses zero-based start and exclusive end. The stage returns fps, width and height for the locked take in metres, Y up. Existing ocean lab stages omit those fields and use 60 fps at 720 × 960. Always specify the approved settings in new projects. Use a locked take. The runtime evaluates its JS locally in the existing Chromium environment, with network requests limited to the intercepted local module routes.

```sh
node scripts/portable.mjs pull 38 144 3 pull-wave
node scripts/portable.mjs ice 5 113 3 ice-crowd
node scripts/portable.mjs ice 7 660 3 ice-rescue
"$BLENDER" -b --factory-startup --python-exit-code 1 -P scripts/portable.py -- pull-wave
```

The arguments after the Node script are the path to the project, shot ID, zero-based frame offset in that shot, sample count and a new output directory. The importer accepts that directory. Repeat the Blender command for each independent cache. The Blender executable must support the Principled BSDF and modern mesh color attributes. Do not open the transfer script inside a working Blender scene. The importer requires an isolated background process and creates a new scene. On a retry use a fresh directory with a new capture. Keep both scene.bin and scene.json. The latter records module fingerprints, frame indices, camera samples, scene counts and the binary checksum.

## Check the result

Read portable-check.json for visible geometry and camera errors from reopening portable.blend. Each sample uses the original absolute movie index. The importer compares up to 21 vertices per visible mesh against coordinates transformed from the captured buffers. It checks sampled visibility, camera basis and position, and the vertical FOV. Its tolerances are 0.1 mm per sampled vertex axis, 0.0002 on camera matrix entries and 0.01° on lens angle. Check the actual pictures before drawing conclusions about lighting, expression or material appearance. Cross-check camera matrices against the rendered take metadata separately when the stage changes.

## Coverage and limitations

- Rigid single-material meshes and indexed instances are baked in world coordinates. Instance colors and crowd bib UVs are preserved for the winter-race atlas. Changed geometry or materials become switched meshes. Other motion uses shape keys. The source retains the editable rigs and grouping.
- The parametric UV field shader contract uses a local vec3 p and st=uv. The browser samples position and shade into two float attachments on the original mesh grid. Hardware needs WebGL 2 with EXT_color_buffer_float. Field color is approximated at vertices and can lose fine foam detail. Other custom shaders, including planar reflection, use a translucent material proxy listed in stats.proxies.
- Visible point and line buffers become camera-facing triangles and ribbons. The diagnostic retains their centers and approximates sizes, additive blending and sprites. Texture support targets canvas maps. Fog, realtime reflection, normal maps, procedural fragment discard, and exact light and shadow response require separate visual verification. Hemisphere light is approximated by world fill. The color check is visual.
- Keep caches short. Dense mesh switches and animated crowd buffers scale with sample count. Split longer runs by shot and chunk. Only captured samples carry evidence. No original movie is used inside this transfer and it creates no sound or caption track.

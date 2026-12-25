// Sample the exported GLB as played by the offline reviewer, in Three.js world space.
import { createHash } from 'node:crypto';
import { open, readFile } from 'node:fs/promises';
import { dirname, resolve } from 'node:path';

const digest = bytes => createHash('sha256').update(bytes).digest('hex');

export async function saveReference(page, takePath, destination) {
  const bytes = await readFile(takePath);
  const take = JSON.parse(bytes);
  const controls = take.controls;
  if (!Array.isArray(controls) || !controls.length || controls.some(n => typeof n !== 'string' || !n.trim())
      || new Set(controls).size !== controls.length) {
    throw Error('List unique named motion witnesses in take.controls');
  }
  const cameras = [...new Set(take.shots.map(s => s.camera))];
  const names = [...new Set([...controls, ...cameras])];
  const header = {
    format: 'three-world-v1', names, take_sha256: digest(bytes),
    glb_sha256: digest(await readFile(resolve(dirname(takePath), take.glb))),
  };
  // Stream bounded batches. A long take should not need a second scene or playthrough.
  const stream = await open(destination, 'wx');
  try {
    await stream.writeFile(JSON.stringify(header) + '\n');
    for (let start = take.start; start <= take.end; start += 64) {
      const lines = await page.evaluate(({ names, start, end }) => {
        const api = window.kreeluxReview;
        const objects = names.map(n => api.resolve(n));
        let result = '';
        for (let f = start; f <= end; ++f) {
          const camera = api.sample(f);
          const matrices = objects.map(o => o.matrixWorld.toArray());
          if (!camera.isPerspectiveCamera || !objects.includes(camera)
              || matrices.some(row => row.some(n => !Number.isFinite(n)))) {
            throw Error('Invalid transform or unsupported camera at frame ' + f);
          }
          // Blender's 32-bit import misses its 0.1 mm limit out there.
          const far = matrices.findIndex(m => Math.hypot(m[12], m[13], m[14]) > 2000);
          if (far >= 0) throw Error(names[far] + ' is over 2 km from the origin at frame ' + f);
          const record = { f, camera: names[objects.indexOf(camera)], yfov: camera.getEffectiveFOV(), matrices };
          result += JSON.stringify(record) + '\n';
        }
        return result;
      }, { names, start, end: Math.min(take.end, start + 63) });
      await stream.writeFile(lines);
    }
  } finally {
    await stream.close();
  }
}

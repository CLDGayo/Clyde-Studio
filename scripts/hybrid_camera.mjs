// One continuous Three.js path with short, motivated cutaways. All frames are
// inclusive and in the episode's original clock, including the return to track.
const frame = n => Number.isSafeInteger(n) && n >= 0;
const text = s => typeof s === 'string' && s.trim().length > 0;

export function hybridShots({id, start, end, track, inserts = [], protect = []}) {
  if (!text(id) || !frame(start) || !frame(end) || end < start || typeof track !== 'function')
    throw Error('Give the take an ID, frame range and tracking function');
  for (const [a, b] of protect) {
    if (!frame(a) || !frame(b) || a > b || a < start || b > end)
      throw Error('Invalid protected interval in ' + id);
  }
  const shots = [];
  let next = start;
  function append(last, cameraMode, at, extra = {}) {
    const name = id + '_' + String(shots.length + 1).padStart(2, '0');
    shots.push({id:name, camera:'cam_' + name, start:next, end:last, cameraMode, at, ...extra});
    next = last + 1;
  }
  for (const cut of inserts) {
    if (!frame(cut.start) || !frame(cut.end) || cut.start <= next || cut.end < cut.start || cut.end > end)
      throw Error('Check insert range and leave tracking before each insert in ' + id);
    if (!text(cut.reason) || typeof cut.at !== 'function')
      throw Error('Each insert needs a story reason and a camera function');
    if (protect.some(([a,b]) => cut.start <= b && cut.end >= a))
      throw Error('Insert overlaps protected action in ' + id);
    append(cut.start - 1, 'tracking', track);
    append(cut.end, 'insert', cut.at, {reason:cut.reason, locked:cut.locked ?? false});
  }
  if (next <= end) append(end, 'tracking', track);
  return shots;
}

// Time on screen is independent of optical flow. A moving close-up is still an insert.
export function hybridMix(shots) {
  if (!shots.length) throw Error('Missing hybrid shot routes');
  let next = shots[0].start, trackingFrames = 0, insertFrames = 0;
  for (const s of shots) {
    if (!frame(s.start) || !frame(s.end) || s.start !== next || s.end < s.start)
      throw Error('Expected contiguous hybrid shots at frame ' + next);
    const frames = s.end - s.start + 1;
    if (s.cameraMode === 'tracking') {
      if (s.locked) throw Error('Tracking shot cannot be locked: ' + s.id);
      trackingFrames += frames;
    } else if (s.cameraMode === 'insert' && text(s.reason)) {
      insertFrames += frames;
    } else throw Error('Supply cameraMode and a reason for each insert: ' + s.id);
    next = s.end + 1;
  }
  return {trackingFrames, insertFrames, trackingFraction:trackingFrames/(trackingFrames + insertFrames)};
}

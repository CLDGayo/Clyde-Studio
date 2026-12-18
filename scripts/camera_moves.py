"""Key continuously moving Blender cameras and measure their motion.

Every move keys location, rotation_euler and, when given, lens on every frame with
LINEAR interpolation. Moves keep their speed at both ends unless eased on purpose,
because the reference camera is still moving at its cuts. No shake. Moves turn depth of field off;
set_focus, called after the last move, turns it on.
Keying a range keeps the camera's motion outside it: the frames between the range and
the nearest outside keys are keyed with their old values first.
"""

import bisect
import math
from pathlib import Path
import sys

import bpy
from mathutils import Euler, Matrix, Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from apply_verified_action import action_curves
from frame_camera import framed_transform, target_bounds


EASINGS = {"linear", "in", "out", "inout"}
# ponytail: absolute thresholds assume Roblox-scale sets; scale them if a set is far larger.
MOVING_SPEED = 0.01  # m/s
MOVING_TURN = 0.1  # deg/s
MOVING_ZOOM = 0.01  # mm/s of focal length
FLIP_TURN = 1800.0  # deg/s; faster than any intended move, so it reads as a snap
# ponytail: judgement call; 5/s is a doubling of focal length in about 0.14 s. A crash zoom slower than that passes.
LENS_STEP = 5.0  # per second, |ln(lens ratio)|; faster zooms read as a hidden cut


def _fps(scene=None):
    scene = scene or bpy.context.scene
    return scene.render.fps / scene.render.fps_base


def _span(frame_start, frame_end):
    if int(frame_start) != frame_start or int(frame_end) != frame_end or frame_end <= frame_start:
        raise ValueError("Give whole frames with frame_end after frame_start.")
    return int(frame_start), int(frame_end)


def _curves(idb, paths):
    data = idb.animation_data
    if data is None or data.action is None:
        return []
    return [curve for curve in action_curves(data.action, data.action_slot) if curve.data_path in paths]


def _check_free(camera, lens=False):
    """Refuse cameras whose keys would be overridden or would override other animation."""
    if camera.type != "CAMERA" or camera.data.type != "PERSP":
        raise ValueError("Camera moves need a perspective camera object.")
    if camera.parent is not None or any(constraint.enabled for constraint in camera.constraints):
        raise ValueError(f"{camera.name} has a parent or enabled constraints that would override its keys; "
                         "clear them or key a free camera.")
    if camera.rotation_mode in {"QUATERNION", "AXIS_ANGLE"}:
        raise ValueError(f"{camera.name} must use an Euler rotation mode; set rotation_mode to 'XYZ'.")
    if lens and camera.data.users > 1:
        raise ValueError(f"{camera.name} shares camera data; give it its own copy before keying lens.")
    # ponytail: NLA is refused outright, tweak mode included; bake it to an action to key moves on top.
    for idb in (camera, camera.data) if lens else (camera,):
        if idb.animation_data and any(not track.mute for track in idb.animation_data.nla_tracks):
            raise ValueError(f"{idb.name} is animated by NLA strips; a new action would override them outside the "
                             "range. Bake the NLA into the active action (or mute the tracks) before keying a move.")


def _hold_outside(idb, paths, frame_start, frame_end):
    """Key the old values between the range and its nearest outside keys and freeze those keys' handles,
    so new keys inside the range do not reshape the motion outside it."""
    for curve in _curves(idb, paths):
        points = curve.keyframe_points
        before = max((p for p in points if p.co.x < frame_start), key=lambda p: p.co.x, default=None)
        after = min((p for p in points if p.co.x > frame_end), key=lambda p: p.co.x, default=None)
        frames = list(range(math.floor(before.co.x) + 1, frame_start)) if before else []
        frames += list(range(frame_end + 1, math.ceil(after.co.x))) if after else []
        values = [curve.evaluate(frame) for frame in frames]
        for point in (before, after):
            if point:
                point.handle_left_type = point.handle_right_type = "FREE"
        for frame, value in zip(frames, values):
            points.insert(frame, value).interpolation = "LINEAR"


def _progress(frame_start, frame_end, easing, ease_frames):
    """Return the move fraction for each frame: constant speed, cosine ramps on eased ends."""
    frame_start, frame_end = _span(frame_start, frame_end)
    if easing not in EASINGS:
        raise ValueError(f"easing must be one of {sorted(EASINGS)}; linear keeps the camera moving at the cut.")
    count = frame_end - frame_start
    if ease_frames is None:
        ease_frames = min(round(_fps() / 2), count // (2 if easing == "inout" else 1))
    head = ease_frames / count if easing in {"in", "inout"} else 0
    tail = ease_frames / count if easing in {"out", "inout"} else 0
    if ease_frames < 0 or head + tail > 1:
        raise ValueError("ease_frames must be 0 or more and fit inside the move.")
    speed = 1 / (1 - (head + tail) / 2)

    def fraction(u):
        x = min(u, head)
        value = speed * (x / 2 - head / (2 * math.pi) * math.sin(math.pi * x / head)) if head else 0
        value += speed * max(0, min(u, 1 - tail) - head)
        if tail and u > 1 - tail:
            x = u - (1 - tail)
            value += speed * (x / 2 + tail / (2 * math.pi) * math.sin(math.pi * x / tail))
        return value

    return [fraction(i / count) for i in range(count + 1)]


def _ramp(pair, progress):
    start, end = pair
    return [start + (end - start) * t for t in progress]


def _lenses(lens, progress):
    if lens is None:
        return None
    return _ramp(lens if isinstance(lens, (tuple, list)) else (lens, lens), progress)


def _points(pair, progress):
    start, end = (Vector(point) for point in pair)
    return [start.lerp(end, t) for t in progress]


def _pan(eye, pair, progress):
    """Turn the view about a fixed eye at the eased angular rate, instead of sliding the aim point."""
    eye = Vector(eye)
    start, end = (Vector(point) - eye for point in pair)
    if min(start.length, end.length) < 1e-6:
        raise ValueError("The camera eye meets its aim; move the aim.")
    if start.angle(end) > math.radians(179):
        raise ValueError("A pan of 180 degrees or more has no single direction; split it into two moves.")
    return [eye + start.normalized().slerp(end.normalized(), t) * (start.length + (end.length - start.length) * t)
            for t in progress]


def _world_track(obj, frame_start, frame_end):
    scene = bpy.context.scene
    current, track = scene.frame_current, []
    for frame in range(frame_start, frame_end + 1):
        scene.frame_set(frame)
        track.append(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.translation.copy())
    scene.frame_set(current)
    return track


def _key_path(camera, frame_start, eyes, aims, lenses, rolls):
    _check_free(camera, lenses is not None)
    frame_end = frame_start + len(eyes) - 1
    curves = {(curve.data_path, curve.array_index): curve for curve in _curves(camera, {"rotation_euler"})}
    previous = Euler([curves[("rotation_euler", i)].evaluate(frame_start - 1) if ("rotation_euler", i) in curves
                      else camera.rotation_euler[i] for i in range(3)], camera.rotation_mode)
    keyed = [(camera, {"location", "rotation_euler"})] + ([(camera.data, {"lens"})] if lenses is not None else [])
    for idb, paths in keyed:
        _hold_outside(idb, paths, frame_start, frame_end)
        for curve in _curves(idb, paths):
            points = curve.keyframe_points
            for index in reversed(range(len(points))):
                if frame_start <= points[index].co.x <= frame_end:
                    points.remove(points[index])
    camera.data.dof.use_dof = False
    for offset, (eye, aim, roll) in enumerate(zip(eyes, aims, rolls)):
        if (aim - eye).length < 1e-6:
            raise ValueError(f"The camera eye meets its aim at frame {frame_start + offset}; move the aim.")
        # ponytail: an aim straight down leaves yaw undefined; tilt a hair off vertical for top-down shots.
        quaternion = (aim - eye).to_track_quat("-Z", "Y") @ Quaternion((0, 0, 1), math.radians(roll))
        previous = quaternion.to_euler(camera.rotation_mode, previous)
        camera.location, camera.rotation_euler = eye, previous
        camera.keyframe_insert("location", frame=frame_start + offset)
        camera.keyframe_insert("rotation_euler", frame=frame_start + offset)
        if lenses is not None:
            camera.data.lens = lenses[offset]
            camera.data.keyframe_insert("lens", frame=frame_start + offset)
    for idb, paths in keyed:
        for curve in _curves(idb, paths):
            for point in curve.keyframe_points:
                if frame_start <= point.co.x <= frame_end:
                    point.interpolation = "LINEAR"
    bpy.context.scene.frame_set(bpy.context.scene.frame_current)
    return camera


def set_focus(camera, frame_start, frame_end, target, *, fstop=None):
    """Depth of field with `target` (an Object or world point) sharp on every frame: f/8 at 24 mm or wider, else f/4.

    Call it after the shot's last camera move, because moves turn depth of field off.
    """
    frame_start, frame_end = _span(frame_start, frame_end)
    _check_free(camera, lens=True)  # focus lives on the camera data, as lens does
    scene = bpy.context.scene
    current, depths, lens = scene.frame_current, [], math.inf
    for frame in range(frame_start, frame_end + 1):
        scene.frame_set(frame)
        graph = bpy.context.evaluated_depsgraph_get()
        point = (target.evaluated_get(graph).matrix_world.translation if isinstance(target, bpy.types.Object)
                 else Vector(target))
        depths.append(-(camera.evaluated_get(graph).matrix_world.inverted() @ point).z)
        lens = min(lens, camera.data.lens)
    scene.frame_set(current)
    if min(depths) <= 0:
        raise ValueError(f"{camera.name}: the focus target is behind the camera at frame "
                         f"{frame_start + depths.index(min(depths))}.")
    dof = camera.data.dof
    dof.use_dof, dof.focus_object = True, None
    dof.aperture_fstop = fstop or (8.0 if lens <= 24 else 4.0)
    for offset, depth in enumerate(depths):
        dof.focus_distance = depth
        camera.data.keyframe_insert("dof.focus_distance", frame=frame_start + offset)
    for curve in _curves(camera.data, {"dof.focus_distance"}):
        for point in curve.keyframe_points:
            if frame_start <= point.co.x <= frame_end:
                point.interpolation = "LINEAR"
    return camera


def key_move(camera, frame_start, frame_end, *, eye, aim, lens=None, roll=(0, 0), easing="linear", ease_frames=None):
    """Key eye (start, end) and aim (start, end) or a tracked Object on every frame of the range.

    With a fixed eye the view turns at the eased angular rate (a pan); otherwise the aim point
    travels in a straight line. lens is None (left alone), a focal length or a (start, end) pair
    in mm; roll is (start, end) degrees. Keys inside the range are replaced; motion outside is kept.
    """
    frame_start, frame_end = _span(frame_start, frame_end)
    progress = _progress(frame_start, frame_end, easing, ease_frames)
    if isinstance(aim, bpy.types.Object):
        aims = _world_track(aim, frame_start, frame_end)
    elif Vector(eye[0]) == Vector(eye[1]):
        aims = _pan(eye[0], aim, progress)
    else:
        aims = _points(aim, progress)
    lenses = _lenses(lens, progress)
    return _key_path(camera, frame_start, _points(eye, progress), aims, lenses, _ramp(roll, progress))


def _fit(camera, targets, frame, view_from, margin, lens):
    scene = bpy.context.scene
    current, old_lens = scene.frame_current, camera.data.lens
    scene.frame_set(frame)
    if lens is not None:
        camera.data.lens = lens
    points = target_bounds(bpy.context.evaluated_depsgraph_get(), targets)
    matrix, _ = framed_transform(scene, camera, points, view_from, margin=margin)
    camera.data.lens = old_lens
    scene.frame_set(current)
    eye, forward = matrix.translation, matrix.to_3x3() @ Vector((0, 0, -1))
    return eye, eye + forward * (sum(points, Vector()) / len(points) - eye).dot(forward)


def _dolly(camera, frame_start, frame_end, targets, view_from, margin, rate, push, move):
    """Fit the tight framing with frame_camera at the keyed lens, then start (push) or end (pull) farther out."""
    if rate <= 0:
        raise ValueError("rate is the fraction of the fitted distance travelled per second; give a positive value.")
    lens = move.get("lens")
    lens0, lens1 = lens if isinstance(lens, (tuple, list)) else (lens, lens)
    eye0, aim0 = _fit(camera, targets, frame_start, view_from, margin, lens0)
    eye1, aim1 = _fit(camera, targets, frame_end, view_from, margin, lens1)
    grow = 1 + rate * (frame_end - frame_start) / _fps()
    if push:
        eye0 = aim0 + (eye0 - aim0) * grow
    else:
        eye1 = aim1 + (eye1 - aim1) * grow
    return key_move(camera, frame_start, frame_end, eye=(eye0, eye1), aim=(aim0, aim1), **move)


def push_in(camera, frame_start, frame_end, targets, *, view_from=(0, -1, 0.2), margin=0.10, rate=0.08, **move):
    """Dolly in to a frame_camera fit of targets; rate is fitted distances per second (0.08: 10 s ends 1.8x closer)."""
    return _dolly(camera, frame_start, frame_end, targets, view_from, margin, rate, True, move)


def pull_back(camera, frame_start, frame_end, targets, *, view_from=(0, -1, 0.2), margin=0.10, rate=0.10, **move):
    """Start on a frame_camera fit of targets and dolly out to show scale."""
    return _dolly(camera, frame_start, frame_end, targets, view_from, margin, rate, False, move)


def orbit(camera, frame_start, frame_end, center, *, eye, degrees_per_second=12.0, lens=None, roll=(0, 0),
          easing="linear", ease_frames=None):
    """Circle eye about the vertical axis through center while aiming at it; negative speed turns clockwise."""
    progress = _progress(frame_start, frame_end, easing, ease_frames)
    total = math.radians(degrees_per_second * (frame_end - frame_start) / _fps())
    center, radius = Vector(center), Vector(eye) - Vector(center)
    eyes = [center + Matrix.Rotation(total * t, 3, "Z") @ radius for t in progress]
    lenses = _lenses(lens, progress)
    return _key_path(camera, int(frame_start), eyes, [center] * len(eyes), lenses, _ramp(roll, progress))


def crane(camera, frame_start, frame_end, *, eye, aim, rise, **move):
    """Raise (or lower, with negative rise in m) the eye while it keeps aiming at a point or Object."""
    eye = Vector(eye)
    aim = aim if isinstance(aim, bpy.types.Object) else (aim, aim)
    return key_move(camera, frame_start, frame_end, eye=(eye, eye + Vector((0, 0, rise))), aim=aim, **move)


def follow(camera, frame_start, frame_end, subject, *, offset, aim_offset=(0, 0, 0), smooth=0.5, lens=None,
           roll=(0, 0)):
    """Ride at a world offset from a moving subject, smoothed by a centred moving average of smooth seconds."""
    frame_start, frame_end = _span(frame_start, frame_end)
    track = _world_track(subject, frame_start, frame_end)
    half, last = max(0, round(smooth * _fps() / 2)), len(track) - 1
    # Shrinking the window symmetrically at the ends keeps straight-line travel exact.
    smoothed = [sum(track[i - k:i + k + 1], Vector()) / (2 * k + 1)
                for i in range(len(track)) for k in [min(half, i, last - i)]]
    progress = _progress(frame_start, frame_end, "linear", 0)
    lenses = _lenses(lens, progress)
    return _key_path(camera, frame_start, [p + Vector(offset) for p in smoothed],
                     [p + Vector(aim_offset) for p in smoothed], lenses, _ramp(roll, progress))


def whip(camera, frame_start, *, eye, aim, frames=8, lens=None, easing="in"):
    """Fast pan from aim[0] to aim[1] about a fixed eye over 6-10 frames; 'in' is fastest at the cut."""
    if not 6 <= frames <= 10:
        raise ValueError("A whip lasts 6-10 frames; use key_move for a slower pan.")
    progress = _progress(frame_start, frame_start + frames, easing, frames // 2)
    turn = (Vector(aim[0]) - Vector(eye)).angle(Vector(aim[1]) - Vector(eye), 0)
    peak = math.degrees(turn) * max(b - a for a, b in zip(progress, progress[1:])) * _fps()
    if peak >= FLIP_TURN:
        raise ValueError(f"This whip peaks at {peak:.0f} deg/s, which reads as a snap (over {FLIP_TURN:.0f}); "
                         "use more frames, a smaller turn or easing='linear'.")
    return key_move(camera, frame_start, frame_start + frames, eye=(eye, eye), aim=aim, lens=lens,
                    easing=easing, ease_frames=frames // 2)


def roll_kick(camera, frame, *, degrees=4.0, frames=8):
    """Add an eased roll bump about the view axis that returns to the camera's own path, for impacts."""
    frame, end = _span(frame, frame + frames)
    _check_free(camera)
    _hold_outside(camera, {"rotation_euler"}, frame, end)
    scene = bpy.context.scene
    current, rotations = scene.frame_current, []
    for f in range(frame, end + 1):
        scene.frame_set(f)
        rotations.append(camera.rotation_euler.copy())
    previous = rotations[0]
    for i, rotation in enumerate(rotations):
        bump = math.radians(degrees) * (1 - math.cos(2 * math.pi * i / frames)) / 2
        previous = (rotation.to_quaternion() @ Quaternion((0, 0, 1), bump)).to_euler(camera.rotation_mode, previous)
        camera.rotation_euler = previous
        camera.keyframe_insert("rotation_euler", frame=frame + i)
    for curve in _curves(camera, {"rotation_euler"}):
        for point in curve.keyframe_points:
            if frame <= point.co.x <= end:
                point.interpolation = "LINEAR"
    scene.frame_set(current)
    return camera


def camera_report(camera, frame_start, frame_end):
    """Measure the evaluated camera per frame in SI units: speeds in m/s and deg/s, accelerations per second."""
    frame_start, frame_end = _span(frame_start, frame_end)
    scene = bpy.context.scene
    fps, current = _fps(scene), scene.frame_current
    locations, turns, lenses, eulers = [], [], [], []
    for frame in range(frame_start, frame_end + 1):
        scene.frame_set(frame)
        matrix = camera.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world
        locations.append(matrix.translation.copy())
        turns.append(matrix.to_quaternion())
        lenses.append(camera.data.lens)
        eulers.append(camera.rotation_euler.copy())
    scene.frame_set(current)
    speeds = [(b - a).length * fps for a, b in zip(locations, locations[1:])]
    spins = []
    for a, b in zip(turns, turns[1:]):
        delta = b @ a.inverted()
        if delta.w < 0:
            delta.negate()
        # atan2 keeps slow turns exact; to_axis_angle loses them to float32 noise.
        axis = Vector(delta[1:])
        spins.append(axis.normalized() * math.degrees(2 * math.atan2(axis.length, delta.w)) * fps)
    zooms = [(b - a) * fps for a, b in zip(lenses, lenses[1:])]
    accels = [(c - 2 * b + a).length * fps * fps for a, b, c in zip(locations, locations[1:], locations[2:])]
    euler_jumps = camera.rotation_mode not in {"QUATERNION", "AXIS_ANGLE"}
    flips = sum(1 for i, spin in enumerate(spins) if spin.length > FLIP_TURN or euler_jumps and any(
        abs(eulers[i + 1][k] - eulers[i][k]) > math.pi for k in range(3)))
    # A lens step is a run of frames zooming faster than LENS_STEP, so a snap keyed over 2-3 frames counts once.
    fast = [abs(math.log(b / a)) * fps > LENS_STEP for a, b in zip(lenses, lenses[1:])]
    steps = sum(1 for i, hit in enumerate(fast) if hit and (i == 0 or not fast[i - 1]))
    moving = sum(1 for speed, spin, zoom in zip(speeds, spins, zooms)
                 if speed > MOVING_SPEED or spin.length > MOVING_TURN or abs(zoom) > MOVING_ZOOM)
    return {
        "moving_fraction": moving / len(speeds),
        "peak_speed": max(speeds),
        "peak_accel": max(accels, default=0.0),
        "peak_angular_accel": max(((b - a).length * fps for a, b in zip(spins, spins[1:])), default=0.0),
        "lens_steps": steps,
        "flips": flips,
    }


def _spline(points):
    """Return eye(u), u in [0, len(points) - 1]: the centripetal Catmull-Rom spline through points (Barry-Goldman),
    with mirrored end points. Centripetal knots give no cusps or self-intersections inside a segment."""
    p = [2 * points[0] - points[1], *points, 2 * points[-1] - points[-2]]
    t = [0.0]
    for a, b in zip(p, p[1:]):
        t.append(t[-1] + (b - a).length ** 0.5)

    def eye(u):
        i = min(int(u), len(points) - 2)
        x = t[i + 1] + (u - i) * (t[i + 2] - t[i + 1])
        a = [p[i + k].lerp(p[i + k + 1], (x - t[i + k]) / (t[i + k + 1] - t[i + k])) for k in range(3)]
        b = [a[k].lerp(a[k + 1], (x - t[i + k]) / (t[i + k + 2] - t[i + k])) for k in range(2)]
        return b[0].lerp(b[1], (x - t[i + 1]) / (t[i + 2] - t[i + 1]))
    return eye


def _monotone(xs, ys):
    """Monotone cubic through strictly increasing xs and ys: C1, and its slope never reaches 0. Each slope is the
    harmonic mean of its neighbouring secants (Fritsch-Butland), at most twice the smaller, so no Fritsch-Carlson
    limiter is needed; that limiter rescales slopes one stretch away and can nearly stop a stretch beside a rush."""
    d = [(y1 - y0) / (x1 - x0) for x0, x1, y0, y1 in zip(xs, xs[1:], ys, ys[1:])]
    m = [d[0]] + [2 * a * b / (a + b) for a, b in zip(d, d[1:])] + [d[-1]]

    def warp(x):
        k = min(max(bisect.bisect_right(xs, x), 1), len(xs) - 1) - 1
        h = xs[k + 1] - xs[k]
        t = (x - xs[k]) / h
        return (ys[k] * (1 + 2 * t) * (1 - t) ** 2 + h * m[k] * t * (1 - t) ** 2
                + ys[k + 1] * t * t * (3 - 2 * t) - h * m[k + 1] * t * t * (1 - t))
    return warp


def path_ride(camera, frame_start, frame_end, waypoints, *, intensity=None):
    """Key one continuous ride through waypoints that never stops: a long take past several staged moments.

    waypoints: at least 2 dicts {"eye": xyz, "aim": xyz or Object} with optional "frame", "lens" (mm) and "roll" (deg).
    The first waypoint sits on frame_start and the last on frame_end; interior frames are optional, strictly increasing,
    and hit exactly. The eye rides a centripetal Catmull-Rom spline through the eyes. Aim, lens and roll blend from
    waypoint to waypoint with a smoothstep on the arc-length fraction of each segment; Object aims are tracked per
    frame. A waypoint without lens takes the one before it (the first set one at the start); no lens anywhere leaves
    lens alone. Roll defaults to 0. intensity: None for constant speed, or (frame, value) keys with values above 0,
    linear and held at the ends. Speed along the path follows intensity, warped by a monotone cubic from cumulative
    intensity to arc length so timed waypoints land on their frames while speed stays continuous and above 0.
    """
    frame_start, frame_end = _span(frame_start, frame_end)
    fields = {"eye", "aim", "frame", "lens", "roll"}
    if len(waypoints) < 2 or not all(isinstance(w, dict) and {"eye", "aim"} <= set(w) <= fields for w in waypoints):
        raise ValueError("A ride needs at least 2 waypoint dicts with 'eye' and 'aim' and optional 'frame', 'lens' "
                         "and 'roll'.")
    last = len(waypoints) - 1
    anchors = [(0, frame_start)] + [(i, w["frame"]) for i, w in enumerate(waypoints)
                                    if 0 < i < last and w.get("frame") is not None]
    anchors.append((last, frame_end))
    frames = [f for _, f in anchors]
    if (waypoints[0].get("frame") not in (None, frame_start) or waypoints[-1].get("frame") not in (None, frame_end)
            or not all(float(f).is_integer() for f in frames) or any(b <= a for a, b in zip(frames, frames[1:]))):
        raise ValueError(f"Waypoint frames must be whole and strictly increasing inside {frame_start}-{frame_end}; "
                         "the first and last waypoints sit on frame_start and frame_end.")
    keys = [(float(f), float(v)) for f, v in intensity] if intensity is not None else [(frame_start, 1.0)]
    if (not keys or not all(math.isfinite(f) and math.isfinite(v) and v > 0 for f, v in keys)
            or any(b[0] <= a[0] for a, b in zip(keys, keys[1:]))):
        raise ValueError("intensity takes (frame, value) keys with increasing frames and finite values above 0.")
    def xyz(value):
        try:
            return len(value) == 3 and finite(*value)
        except TypeError:
            return False

    def finite(*values):
        return all(isinstance(v, (int, float)) and math.isfinite(v) for v in values)
    for i, w in enumerate(waypoints):
        lens, roll = w.get("lens"), w.get("roll")
        if not (xyz(w["eye"]) and (isinstance(w["aim"], bpy.types.Object) or xyz(w["aim"]))
                and (lens is None or finite(lens) and lens > 0) and (roll is None or finite(roll))):
            raise ValueError(f"Waypoint {i} needs a finite xyz eye, a finite xyz or Object aim, and, when set, a finite "
                             "lens above 0 and a finite roll.")
    eyes = [Vector(w["eye"]) for w in waypoints]
    if any((b - a).length < 1e-3 for a, b in zip(eyes, eyes[1:])):
        raise ValueError("Consecutive waypoint eyes must be at least 1 mm apart; drop the repeated waypoint.")
    for i, w in enumerate(waypoints):
        if not isinstance(w["aim"], bpy.types.Object) and (Vector(w["aim"]) - eyes[i]).length < 1e-6:
            raise ValueError(f"Waypoint {i} aims at its own eye; move the aim.")

    # Arc-length table: 1000 spline samples per segment; marks[i] is the arc length at waypoint i.
    eye, per = _spline(eyes), 1000
    points = [eye(k / per) for k in range(per * last + 1)]
    arc = [0.0]
    for a, b in zip(points, points[1:]):
        arc.append(arc[-1] + (b - a).length)
    marks = arc[::per]

    def level(f):
        for (f0, v0), (f1, v1) in zip(keys, keys[1:]):
            if f0 <= f <= f1:
                return v0 + (v1 - v0) * (f - f0) / (f1 - f0)
        return keys[0][1] if f < keys[0][0] else keys[-1][1]
    spent = [0.0]  # cumulative intensity per frame (trapezoid rule)
    for f in range(frame_start + 1, frame_end + 1):
        spent.append(spent[-1] + (level(f - 1) + level(f)) / 2)
    warp = _monotone([spent[int(f) - frame_start] for f in frames], [marks[i] for i, _ in anchors])

    # ponytail: one frame pass per distinct Object aim over the ride; track them all in one pass if rides get slow.
    track = {aim: _world_track(aim, frame_start, frame_end)
             for aim in {w["aim"] for w in waypoints if isinstance(w["aim"], bpy.types.Object)}}
    tracks = [track[w["aim"]] if isinstance(w["aim"], bpy.types.Object) else [Vector(w["aim"])] * len(spent)
              for w in waypoints]
    lens = [w.get("lens") for w in waypoints]
    held = next((v for v in lens if v is not None), None)
    for i, v in enumerate(lens):
        held = lens[i] = held if v is None else v
    roll = [w.get("roll") or 0.0 for w in waypoints]
    ride, aims, lenses, rolls = [], [], [], []
    for k, budget in enumerate(spent):
        s = warp(budget)
        j = min(max(bisect.bisect_right(arc, s), 1), len(arc) - 1)
        width = arc[j] - arc[j - 1]  # 0 only at the end, where float32 samples of a short last segment far out coincide
        ride.append(eye((j - 1 + ((s - arc[j - 1]) / width if width else 1.0)) / per))
        i = min(max(bisect.bisect_right(marks, s), 1), last) - 1
        u = (s - marks[i]) / (marks[i + 1] - marks[i])
        blend = u * u * (3 - 2 * u)
        aims.append(tracks[i][k].lerp(tracks[i + 1][k], blend))
        lenses.append(None if held is None else lens[i] + (lens[i + 1] - lens[i]) * blend)
        rolls.append(roll[i] + (roll[i + 1] - roll[i]) * blend)

    # Refuse before _key_path un-keys the range: an aim that meets or passes the eye, or passes straight above or
    # below it, snaps the view between frames. FLIP_TURN is whip's snap rule; abs(dot) is the shorter way round.
    views = [(a - e).to_track_quat("-Z", "Y") for e, a in zip(ride, aims)]
    for k, (e, a) in enumerate(zip(ride, aims)):
        turn = math.degrees(2 * math.acos(min(1.0, abs(views[k - 1].dot(views[k]))))) * _fps() if k else 0.0
        if (a - e).length < 1e-6 or turn > FLIP_TURN:
            raise ValueError(f"At frame {frame_start + k} the aim meets or passes the eye, passes straight above or "
                             f"below it, or swings over {FLIP_TURN:.0f} deg/s, which snaps the view; move the aim, "
                             "give the turn more frames, or add a waypoint whose aim turns the view through the side.")
    return _key_path(camera, frame_start, ride, aims, None if held is None else lenses, rolls)

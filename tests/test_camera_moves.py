"""Blender 5.2 regression for camera_moves.py on a tiny procedural scene.

blender -t 2 -b --factory-startup --python-exit-code 1 --python tests/test_camera_moves.py
"""

import math
from pathlib import Path
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from camera_moves import (
    camera_report, crane, follow, key_move, orbit, pull_back, push_in, roll_kick, set_focus, whip,
)
from camera_moves import MOVING_SPEED, path_ride  # noqa: E402

FPS = 60


def fixture():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = FPS, 1
    scene.render.resolution_x, scene.render.resolution_y = 1080, 1440
    scene.frame_start, scene.frame_end = 1, 400
    camera = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    scene.collection.objects.link(camera)
    camera.data.dof.use_dof = True
    scene.camera = camera
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.5))
    subject = bpy.context.object
    walker = bpy.data.objects.new("Walker", None)
    scene.collection.objects.link(walker)
    for frame, x in ((1, 0.0), (400, 10.0)):
        walker.location = (x, 0, 1)
        walker.keyframe_insert("location", frame=frame)
    for curve in walker.animation_data.action.layers[0].strips[0].channelbag(walker.animation_data.action_slot).fcurves:
        for point in curve.keyframe_points:
            point.interpolation = "LINEAR"
    return scene, camera, subject, walker


def yaw(camera, frame):
    bpy.context.scene.frame_set(frame)
    return camera.rotation_euler.z


def roll_of(camera, frame):
    """Signed roll: angle of camera +X from the horizontal plane."""
    bpy.context.scene.frame_set(frame)
    return math.degrees(math.asin(max(-1, min(1, (camera.matrix_world.to_3x3() @ Vector((1, 0, 0))).z))))


def assert_moving(camera, start, end, label):
    report = camera_report(camera, start, end)
    assert report["moving_fraction"] == 1.0, (label, report)
    assert report["flips"] == 0 and report["lens_steps"] == 0, (label, report)
    return report


def main():
    scene, camera, subject, walker = fixture()

    # Continuity: a pre-existing yaw of 540 degrees is honoured, and an orbit across +-180 never wraps.
    camera.rotation_euler = (math.radians(80), 0, math.radians(540))
    camera.keyframe_insert("rotation_euler", frame=9)
    orbit(camera, 10, 70, (0, 0, 1), eye=(0.5, 6, 2), degrees_per_second=60)
    assert abs(yaw(camera, 10) - yaw(camera, 9)) < math.radians(10), (yaw(camera, 9), yaw(camera, 10))
    jumps = [abs(yaw(camera, f + 1) - yaw(camera, f)) for f in range(10, 70)]
    assert max(jumps) < math.radians(2), max(jumps)
    assert_moving(camera, 10, 70, "orbit")
    assert not camera.data.dof.use_dof, "moves turn depth of field off"
    set_focus(camera, 10, 70, (0, 0, 1))
    assert camera.data.dof.use_dof and camera.data.dof.aperture_fstop == (8 if camera.data.lens <= 24 else 4)
    for f in (10, 40, 70):
        bpy.context.scene.frame_set(f)
        sharp = -(camera.matrix_world.inverted() @ Vector((0, 0, 1))).z
        assert abs(camera.data.dof.focus_distance - sharp) < 1e-3, (f, camera.data.dof.focus_distance, sharp)
    try:
        set_focus(camera, 10, 70, (0, 600, 2))
        raise AssertionError("set_focus accepted a target behind the camera")
    except ValueError as error:
        assert "behind the camera" in str(error), error

    # Linear moves do not slam to a stop: speed at the last frame equals the mean, and no acceleration.
    push_in(camera, 100, 160, [subject])
    report = assert_moving(camera, 100, 160, "push_in")
    assert report["peak_accel"] < 0.01, report  # float32 noise
    scene.frame_set(100)
    start = camera.location.copy()
    scene.frame_set(160)
    end = camera.location.copy()
    scene.frame_set(159)
    last = (end - camera.location).length * FPS
    assert abs(last - (end - start).length) < 1e-3, (last, (end - start).length)
    assert (end - Vector((0, 0, 0.5))).length < (start - Vector((0, 0, 0.5))).length, "push_in moves closer"

    pull_back(camera, 170, 230, [subject])
    assert_moving(camera, 170, 230, "pull_back")
    crane(camera, 240, 300, eye=(0, -8, 1), aim=(0, 0, 1), rise=3)
    assert_moving(camera, 240, 300, "crane")
    follow(camera, 310, 370, walker, offset=(0, -6, 1))
    assert_moving(camera, 310, 370, "follow")
    for frame in (310, 340, 370):
        scene.frame_set(frame)
        assert (camera.location - walker.matrix_world.translation - Vector((0, -6, 1))).length < 1e-4, frame

    # Eased ends decelerate gradually: peak deceleration stays near pi/2 * speed / ease time.
    key_move(camera, 380, 440, eye=((0, -8, 1), (6, -8, 1)), aim=((0, 0, 1), (6, 0, 1)), easing="out", ease_frames=30)
    report = camera_report(camera, 380, 440)
    speed = 6 / (1 - 0.25) / 1.0
    assert report["peak_accel"] < math.pi / 2 * speed / 0.5 * 1.05, report
    assert report["peak_speed"] <= speed * 1.01, report
    scene.frame_set(439)
    near_end = camera.location.x
    scene.frame_set(440)
    assert (camera.location.x - near_end) * FPS < 0.2, "eased end comes to rest"

    whip(camera, 450, eye=(0, -8, 1), aim=((0, 0, 1), (8, -8, 1)))
    assert_moving(camera, 450, 458, "whip")
    try:
        whip(camera, 450, eye=(0, -8, 1), aim=((0, 0, 1), (8, -8, 1)), frames=20)
        raise AssertionError("a 20-frame whip must be rejected")
    except ValueError:
        pass

    # Roll kick on top of a push: peaks near its size, returns level, leaves location alone.
    push_in(camera, 500, 560, [subject])
    scene.frame_set(530)
    location = camera.location.copy()
    assert abs(roll_of(camera, 520)) < 1e-4
    roll_kick(camera, 520, degrees=4, frames=8)
    assert abs(abs(roll_of(camera, 524)) - 4) < 0.2, roll_of(camera, 524)
    assert abs(roll_of(camera, 528)) < 1e-4 and abs(roll_of(camera, 519)) < 1e-4
    scene.frame_set(530)
    assert (camera.location - location).length < 1e-6
    assert_moving(camera, 520, 528, "roll_kick")

    # Lens changes only inside its range; later moves without lens leave it alone,
    # and a second move never touches keys outside its own range.
    key_move(camera, 600, 630, eye=((0, -8, 1), (0, -6, 1)), aim=((0, 0, 1), (0, 0, 1)), lens=(35, 50))
    lens_at = {}
    for frame in (590, 600, 615, 630, 700):
        scene.frame_set(frame)
        lens_at[frame] = camera.data.lens
    assert lens_at[590] == lens_at[600] == 35 and lens_at[630] == lens_at[700] == 50, lens_at
    assert abs(lens_at[615] - 42.5) < 1e-4, lens_at
    assert_moving(camera, 600, 630, "zoom")
    for idb in (camera, camera.data):
        data = idb.animation_data
        for curve in data.action.layers[0].strips[0].channelbag(data.action_slot).fcurves:
            assert all(p.interpolation == "LINEAR" for p in curve.keyframe_points if p.co.x >= 10), curve.data_path
    scene.frame_set(615)
    before = camera.matrix_world.copy()
    key_move(camera, 640, 660, eye=((0, -8, 1), (2, -8, 1)), aim=((0, 0, 1), (2, 0, 1)))
    scene.frame_set(615)
    assert camera.data.lens == 42.5 and camera.matrix_world == before

    # Report math on hand-keyed curves: 6 m in 1 s, 90 deg/s, one lens step, one Euler wrap, half static.
    probe = bpy.data.objects.new("Probe", bpy.data.cameras.new("Probe"))
    scene.collection.objects.link(probe)
    for frame, x, z, lens in ((1, 0, 0, 30), (61, 6, 90, 30), (62, 6, 90, 40), (121, 6, 90, 40)):
        probe.location, probe.rotation_euler, probe.data.lens = (x, 0, 0), (0, 0, math.radians(z)), lens
        probe.keyframe_insert("location", frame=frame)
        probe.keyframe_insert("rotation_euler", frame=frame)
        probe.data.keyframe_insert("lens", frame=frame)
    for idb in (probe, probe.data):
        data = idb.animation_data
        for curve in data.action.layers[0].strips[0].channelbag(data.action_slot).fcurves:
            for point in curve.keyframe_points:
                point.interpolation = "CONSTANT" if curve.data_path == "lens" else "LINEAR"
    report = camera_report(probe, 1, 121)
    assert abs(report["peak_speed"] - 6.0) < 1e-4, report
    assert report["lens_steps"] == 1 and report["flips"] == 0, report
    assert abs(report["moving_fraction"] - 61 / 120) < 1e-9, report
    report = camera_report(probe, 2, 60)
    assert report["peak_accel"] < 0.01 and report["peak_angular_accel"] < 1.0, report
    assert report["moving_fraction"] == 1.0 and report["lens_steps"] == 0, report
    # A stop from 6 m/s to rest in one frame shows as 360 m/s^2.
    assert abs(camera_report(probe, 58, 64)["peak_accel"] - 360.0) < 1e-3
    wrap = bpy.data.objects.new("Wrap", bpy.data.cameras.new("Wrap"))
    scene.collection.objects.link(wrap)
    for frame, z in ((1, 170), (2, -170)):
        wrap.rotation_euler = (0, 0, math.radians(z))
        wrap.keyframe_insert("rotation_euler", frame=frame)
    assert camera_report(wrap, 1, 2)["flips"] == 1
    # A hidden zoom cut keyed over 2 frames counts as one lens step.
    snap = new_camera("Snap")
    for frame, lens in ((1, 35), (60, 35), (62, 70), (120, 70)):
        snap.data.lens = lens
        snap.data.keyframe_insert("lens", frame=frame)
    linear(snap.data)
    assert camera_report(snap, 1, 120)["lens_steps"] == 1

    # Pans turn at a uniform angle: a linear 120-degree pan holds its rate, a whip 'in' is fastest at the cut.
    pan = new_camera("Pan")
    key_move(pan, 1, 241, eye=((0, 0, 1), (0, 0, 1)), aim=((0, 5, 1), (5 * math.sin(2.0944), 5 * math.cos(2.0944), 1)))
    rates = turn_steps(pan, 1, 241)
    assert max(rates) - min(rates) < 0.01, (min(rates), max(rates))
    whip(pan, 300, eye=(0, -8, 1), aim=((0, 0, 1), (8, -8, 1)))
    rates = turn_steps(pan, 300, 308)
    assert rates[-1] > max(rates) - 1e-3, rates
    try:
        whip(pan, 320, eye=(0, 0, 1), aim=((0, 8, 1), (8 * math.sin(2.7925), 8 * math.cos(2.7925), 1)), frames=6)
        raise AssertionError("a whip that reads as a snap must be rejected")
    except ValueError:
        pass

    # Keying a range keeps sparse BEZIER motion outside it (neighbour segments and the one past the next key),
    # for key_move and for roll_kick inside a sparse segment.
    sparse = new_camera("Sparse")
    for frame, x, z in ((1, 0, 0), (150, 8, 70), (200, 10, 90)):
        sparse.location, sparse.rotation_euler = (x, -8, 1), (math.radians(80), 0, math.radians(z))
        sparse.keyframe_insert("location", frame=frame)
        sparse.keyframe_insert("rotation_euler", frame=frame)
    outside = (20, 49, 101, 120, 149, 160, 169, 179, 190, 230)
    before = {frame: matrix_at(sparse, frame) for frame in outside}
    key_move(sparse, 50, 100, eye=((2, -8, 1), (4, -8, 1)), aim=((2, 0, 1), (4, 0, 1)))
    roll_kick(sparse, 170, degrees=4, frames=8)
    for frame in outside:
        drift = max(abs(a - b) for row_a, row_b in zip(before[frame], matrix_at(sparse, frame)) for a, b in zip(row_a, row_b))
        assert drift < 1e-6, (frame, drift)

    # push_in fits the framing at the lens it keys.
    fitted = new_camera("Fitted")
    push_in(fitted, 1, 61, [subject], lens=24)
    scene.frame_set(61)
    xs = [world_to_camera_view(scene, fitted, subject.matrix_world @ Vector(c)).x for c in subject.bound_box]
    assert fitted.data.lens == 24 and abs(min(xs) - 0.1) < 1e-3 and abs(max(xs) - 0.9) < 1e-3, xs

    # Refusals: NLA-driven, constrained (roll_kick too), zero-length kick. Whole float frames are accepted.
    driven = new_camera("Driven")
    driven.keyframe_insert("location", frame=1)
    driven.animation_data.nla_tracks.new().strips.new("old", 1, driven.animation_data.action)
    driven.animation_data.action = None
    tracked = new_camera("Tracked")
    tracked.constraints.new("TRACK_TO").target = subject
    for call in (lambda: key_move(driven, 10, 20, eye=((0, -8, 1), (1, -8, 1)), aim=((0, 0, 1), (1, 0, 1))),
                 lambda: roll_kick(tracked, 10), lambda: roll_kick(camera, 10, frames=0)):
        try:
            call()
            raise AssertionError("must be refused")
        except ValueError:
            pass
    key_move(new_camera("Floats"), 10.0, 20.0, eye=((0, -8, 1), (1, -8, 1)), aim=walker)

    # Slow pans read as moving at both production frame rates (per-second threshold).
    for fps in (60, 30):
        scene.render.fps = fps
        slow = new_camera(f"Slow{fps}")
        for frame, z in ((1, 0), (1 + 4 * fps, 4)):
            slow.rotation_euler = (math.radians(80), 0, math.radians(z))
            slow.keyframe_insert("rotation_euler", frame=frame)
        linear(slow)
        report = camera_report(slow, 1, 1 + 4 * fps)
        assert report["moving_fraction"] == 1.0 and report["peak_angular_accel"] < 1.0, (fps, report)
    print("camera_moves: all checks passed")


def new_camera(name):
    camera = bpy.data.objects.new(name, bpy.data.cameras.new(name))
    bpy.context.scene.collection.objects.link(camera)
    return camera


def linear(idb):
    data = idb.animation_data
    for curve in data.action.layers[0].strips[0].channelbag(data.action_slot).fcurves:
        for point in curve.keyframe_points:
            point.interpolation = "LINEAR"


def matrix_at(camera, frame):
    bpy.context.scene.frame_set(frame)
    return camera.matrix_world.copy()


def turn_steps(camera, start, end):
    """Degrees turned between each pair of frames."""
    turns = [matrix_at(camera, frame).to_quaternion() for frame in range(start, end + 1)]
    return [math.degrees(a.rotation_difference(b).angle) for a, b in zip(turns, turns[1:])]


def ride_scene(fps):
    """An 18 s path_ride past a static floor and three subjects, one moving: 6 waypoints, 3 interior ones timed with
    Object aims. Frames are written at 60 fps and scaled to fps. Intensity goes low, high, then to a drift."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = fps, 1
    scene.render.resolution_x, scene.render.resolution_y = 1080, 1440

    def at(frame):
        return 1 + round((frame - 1) * fps / 60)
    scene.frame_start, scene.frame_end = 1, at(1081)
    bpy.ops.mesh.primitive_plane_add(size=120, location=(0, 20, 0))
    subjects = []
    for name, location in (("Kiosk", (6, 14, 1)), ("Skater", (-5, 21, 1)), ("Sign", (2, 44, 2))):
        bpy.ops.mesh.primitive_cube_add(size=1, location=location)
        bpy.context.object.name = name
        subjects.append(bpy.context.object)
    kiosk, skater, sign = subjects
    for frame, location in ((1, (-5, 21, 1)), (at(1081), (-1, 23, 1))):
        skater.location = location
        skater.keyframe_insert("location", frame=frame)
    linear(skater)
    camera = new_camera("Ride")
    scene.camera = camera
    waypoints = [
        {"eye": (0, 0, 2), "aim": (0, 10, 1), "lens": 24},
        {"eye": (2.5, 8, 2.5), "aim": kiosk, "frame": at(293)},
        {"eye": (0, 16, 3), "aim": skater, "frame": at(409)},
        {"eye": (-3, 24, 2.5), "aim": (-3, 32, 1), "lens": 30},
        {"eye": (-1.5, 32, 2), "aim": sign, "frame": at(621)},  # level aims at the sign, so roll_of reads roll
        {"eye": (1.5, 38, 2), "aim": sign, "roll": 2},
    ]
    keys = ((1, 1.0), (241, 1.0), (361, 3.0), (601, 3.0), (751, 0.25), (1081, 0.25))
    assert path_ride(camera, 1, at(1081), waypoints, intensity=[(at(f), v) for f, v in keys]) is camera
    return scene, camera, waypoints, at(1081)


def ride_checks():
    """path_ride: one 18 s ride at 60 fps hits its timed waypoints, follows intensity, drifts without stopping,
    and keeps speed continuous; bad input is refused. A 30 fps copy has no CAMERA_JERK or CAMERA_JITTER either."""
    from motion_audit import audit_motion  # here, so the camera_moves checks above do not depend on round 2c's module
    scene, camera, waypoints, end = ride_scene(FPS)
    kiosk = waypoints[1]["aim"]
    timed = {0: 1, len(waypoints) - 1: end, **{i: w["frame"] for i, w in enumerate(waypoints) if "frame" in w}}
    for i, frame in timed.items():
        w = waypoints[i]
        assert (matrix_at(camera, frame).translation - Vector(w["eye"])).length < 0.01, (i, frame)
        if isinstance(w["aim"], bpy.types.Object):
            view = world_to_camera_view(scene, camera, w["aim"].matrix_world.translation)
            assert view.z > 0 and 0.3 < view.x < 0.7 and 0.3 < view.y < 0.7, (i, frame, view)
    assert sum(isinstance(waypoints[i]["aim"], bpy.types.Object) for i in timed if 0 < i < len(waypoints) - 1) >= 3
    # Lens carries forward from the waypoint that sets it; roll blends from 0 to the last waypoint's 2 degrees.
    for i, lens in ((1, 24), (4, 30)):
        scene.frame_set(waypoints[i]["frame"])
        assert abs(camera.data.lens - lens) < 1e-4, (i, camera.data.lens)
    assert abs(roll_of(camera, waypoints[4]["frame"])) < 1e-3 and abs(roll_of(camera, end) - 2) < 1e-3

    places = [matrix_at(camera, frame).translation for frame in range(1, end + 1)]
    speeds = [(b - a).length * FPS for a, b in zip(places, places[1:])]  # speeds[k]: frame k + 1 to k + 2
    mean = sum(speeds) / len(speeds)
    low, high = (sum(speeds[a - 1:b - 1]) / (b - a) for a, b in ((1, 241), (361, 601)))
    drift = speeds[751 - 1:]
    assert high >= 2 * low, (low, high)
    assert len(drift) >= 1.5 * FPS and all(MOVING_SPEED < s < 0.5 * mean for s in drift), (min(drift), max(drift), mean)
    assert min(speeds) >= 0.15 * mean, (min(speeds), mean)
    step = max(abs(b - a) for a, b in zip(speeds, speeds[1:]))
    report = assert_moving(camera, 1, end, "path_ride")
    assert step < 0.05 and report["peak_angular_accel"] / FPS < 5.0, (step, report)
    audit = audit_motion(scene=scene, start=1, end=end)
    codes = sorted({f["code"] for f in audit["findings"]})
    assert not {"CAMERA_JERK", "CAMERA_JITTER"} & set(codes), audit["findings"]
    print(f"path_ride 60 fps: peak {max(speeds):.3f} m/s, high/low {high / low:.3f}, min {min(speeds):.3f} m/s "
          f"({min(speeds) / mean:.1%} of mean {mean:.3f}), speed step {step:.4f} m/s, "
          f"angular step {report['peak_angular_accel'] / FPS:.3f} deg/s, audit {codes}")

    # Two waypoints and no intensity: a straight constant-speed ride that leaves lens alone.
    good = [{"eye": (0, 0, 2), "aim": (0, 10, 1)}, {"eye": (0, 8, 2), "aim": (0, 20, 1)}]
    plain = new_camera("Plain")
    path_ride(plain, 1, 61, good)
    rates = [(matrix_at(plain, f + 1).translation - matrix_at(plain, f).translation).length * FPS for f in range(1, 61)]
    assert max(abs(rate - 8) for rate in rates) < 1e-3 and plain.data.animation_data is None, rates
    # Intensity keys inside the ride hold at both ends: 1x up to frame 21, 3x from frame 41.
    held = new_camera("Held")
    path_ride(held, 1, 61, good, intensity=[(21, 1.0), (41, 3.0)])
    rates = [(matrix_at(held, f + 1).translation - matrix_at(held, f).translation).length * FPS for f in range(1, 61)]
    assert max(rates[:20]) - min(rates[:20]) < 1e-3 and abs(rates[-1] / rates[0] - 3) < 1e-3, rates
    # Centripetal, not uniform, Catmull-Rom: a 0.3 m jog between two 8 m legs stays a bend (uniform loops 1.9 m).
    jog = new_camera("Jog")
    path_ride(jog, 1, 121, [{"eye": eye, "aim": (20, 20, 0), "frame": frame}
                            for eye, frame in zip(((0, 0, 2), (8, 0, 2), (8.3, 0, 2), (8.3, 8, 2)), (1, 51, 71, 121))])
    bend = [matrix_at(jog, frame).translation for frame in range(51, 72)]
    assert sum((b - a).length for a, b in zip(bend, bend[1:])) < 1.5 * 0.3, bend
    # A rushed stretch (2, 2, 12, 2, 2 m, 1 s each) bends only the stretches beside it: the first keeps a constant
    # 2 m/s and no frame drops under half that (a Fritsch-Carlson limiter gives 1.66-2.12 m/s and a 0.73 m/s dip).
    rush = new_camera("Rush")
    path_ride(rush, 1, 301, [{"eye": (x, 0, 2), "aim": (x, 10, 2), "frame": 1 + 60 * i}
                             for i, x in enumerate((0, 2, 4, 16, 18, 20))])
    rates = [(matrix_at(rush, f + 1).translation - matrix_at(rush, f).translation).length * FPS for f in range(1, 301)]
    assert max(abs(rate - 2) for rate in rates[:60]) < 0.01 and min(rates) > 1.0, (rates[:60], min(rates))
    # A full loop round a subject passes the yaw where to_track_quat flips the quaternion's sign; the snap check must
    # measure the shorter way round there, or it reads about 360 degrees and refuses this smooth ride.
    loop = new_camera("Loop")
    path_ride(loop, 1, 241, [{"eye": (6 * math.cos(a), 6 * math.sin(a), 2), "aim": (0, 0, 1)}
                             for a in (0, 1.6, 3.2, 4.8, 6.4)])
    assert_moving(loop, 1, 241, "loop")
    # A 1 cm last segment 300 m out: its float32 table samples coincide at the end, and the ride still lands on it.
    far, tail = new_camera("Far"), [{"eye": (300 + x, 300, 2), "aim": (306, 320, 2)} for x in (0, 5, 5.01)]
    tail[1]["frame"] = 61
    path_ride(far, 1, 181, tail)
    assert (matrix_at(far, 181).translation - Vector((305.01, 300, 2))).length < 1e-4, matrix_at(far, 181).translation

    middle = {"eye": (0, 4, 2), "aim": (0, 9, 1)}
    refused = [
        ([good[0]], None),  # one waypoint
        ([{**good[0], "frame": 2}, good[1]], None),  # first waypoint off frame_start
        ([good[0], {**good[1], "frame": 60}], None),  # last waypoint off frame_end
        ([good[0], {**middle, "frame": 30.5}, good[1]], None),  # part frame
        ([good[0], {**middle, "frame": 61}, good[1]], None),  # interior frame not inside the ride
        ([good[0], {**middle, "frame": 40}, {"eye": (0, 6, 2), "aim": (0, 9, 1), "frame": 30}, good[1]], None),
        ([good[0], {**middle, "frmae": 30}, good[1]], None),  # misspelt key
        (good, [(1, 1.0), (30, 0.0)]), (good, [(1, -1.0)]), (good, [(1, math.nan)]), (good, [(1, math.inf)]),
        (good, [(30, 1.0), (10, 2.0)]),  # intensity frames backwards
        ([good[0], dict(good[0]), good[1]], None),  # coincident consecutive eyes
        ([{"eye": (0, 0, 2), "aim": (0, 0, 2)}, good[1]], None),  # aim meets its eye
        ([good[0], {"eye": tuple(kiosk.location), "aim": kiosk}, good[1]], None),  # untimed Object aim on its own eye
        ([good[0], {"eye": tuple(kiosk.location), "aim": kiosk, "frame": 31}, good[1]], None),  # meets at frame 31
        ([good[0], {"eye": (0, 6, 2), "aim": (0, -4, 1)}], None),  # the aim passes under the eye: a 180-degree snap
        ([{"eye": (0, 0, math.nan), "aim": (0, 10, 1)}, good[1]], None),  # NaN eye
        ([good[0], {"eye": (0, 8, 2), "aim": (0, math.inf, 1)}], None),  # infinite aim
        ([{"eye": (0, 0), "aim": (0, 10, 1)}, good[1]], None),  # two-value eye
        ([{**good[0], "lens": 0}, good[1]], None), ([{**good[0], "lens": math.nan}, good[1]], None),  # bad lenses
        ([good[0], {**good[1], "roll": math.inf}], None),  # infinite roll
    ]
    for index, (waypoints, intensity) in enumerate(refused):
        keyed = new_camera("Refused")
        for frame in (1, 61):
            keyed.keyframe_insert("location", frame=frame)
        try:
            path_ride(keyed, 1, 61, waypoints, intensity=intensity)
            raise AssertionError(f"refused[{index}] must raise ValueError")
        except ValueError:
            pass
        data = keyed.animation_data
        curves = data.action.layers[0].strips[0].channelbag(data.action_slot).fcurves
        count = sum(len(curve.keyframe_points) for curve in curves)
        assert count == 6, (index, count)  # refused before any key changed

    scene, _, _, end = ride_scene(30)
    audit = audit_motion(scene=scene, start=1, end=end)
    codes = sorted({f["code"] for f in audit["findings"]})
    assert not {"CAMERA_JERK", "CAMERA_JITTER"} & set(codes), audit["findings"]
    print(f"path_ride 30 fps: audit {codes}")
    print("path_ride: all checks passed")


if __name__ == "__main__":
    main()
    ride_checks()

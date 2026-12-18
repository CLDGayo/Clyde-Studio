"""Blender controls: motion_audit, the library and the IK helpers together on the stock Blocky rig (skinned
feet) and a variant with box shoes parented to its Foot bones; then smooth and shaky cameras at 24, 30 and 60 fps.

/Applications/Blender.app/Contents/MacOS/Blender -t 2 -b --factory-startup --python-exit-code 1 \
    --python tests/test_motion_controls.py -- --rig /path/to/Starter_Blocky_Rig.blend
Without --rig, the rig is extracted from the user's Roblox Starter Rigs v1.2 archive.
"""

from contextlib import redirect_stdout
from io import StringIO
import math
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
import time
from zipfile import ZipFile

import bpy
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from apply_verified_action import action_curves, apply_idle, apply_verified_action
import motion_audit as ma
from motion_audit import audit_motion
from motion_helpers import cycle_speed, match_ik_to_fk, place_ik_target, travel_root
import test_motion_helpers as ik


def _rig():
    return next(o for o in bpy.data.objects if o.type == "ARMATURE" and "Arm Settings.R" in o.pose.bones)


def _skins(rig):
    return [o for o in bpy.context.scene.objects if o.type == "MESH"
            and any(m.type == "ARMATURE" and m.object == rig for m in o.modifiers)]


def _shoes(rig):
    """Box shoes on the Foot bones around the soles the skin renders (the audit then measures the shoes)."""
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    for bone in ("Foot.L", "Foot.R"):
        pb = rig.pose.bones[bone]
        sole = [p for o in _skins(rig) if bone in o.vertex_groups
                for p in ma._sole({"sole": {}, "rig": rig, "bone": bone}, o.evaluated_get(dg))]
        lo, hi = (Vector([pick(p[i] for p in sole) for i in range(3)]) for pick in (min, max))
        local = (rig.matrix_world @ pb.matrix @ Matrix.Translation((0, pb.length, 0))).inverted()  # bone parents sit on the tail
        mesh = bpy.data.meshes.new(f"Shoe {bone}")
        mesh.from_pydata([local @ Vector((x, y, z)) for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)], [],
                         [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
        shoe = bpy.data.objects.new(f"Shoe {bone}", mesh)
        bpy.context.scene.collection.objects.link(shoe)
        shoe.parent, shoe.parent_type, shoe.parent_bone = rig, "BONE", bone
    bpy.context.view_layer.update()
    shoe = bpy.data.objects["Shoe Foot.L"]
    assert abs(min((shoe.matrix_world @ v.co).z for v in shoe.data.vertices) - lo.z) < 1e-5, "The shoe sits on the sole."


def _stage(path, shoes, fps):
    """The rig on a floor at its rest sole height, at fps."""
    bpy.ops.wm.open_mainfile(filepath=path)
    scene, rig = bpy.context.scene, _rig()
    scene.render.fps, scene.render.fps_base = fps, 1.0
    dg = bpy.context.evaluated_depsgraph_get()
    z = min((e.matrix_world @ v.co).z for o in _skins(rig) for e in (o.evaluated_get(dg),) for v in e.data.vertices)
    floor = bpy.data.objects.new("Floor", bpy.data.meshes.new("Floor"))
    floor.data.from_pydata([(-30, -30, z), (30, -30, z), (30, 30, z), (-30, 30, z)], [], [(0, 1, 2, 3)])
    scene.collection.objects.link(floor)
    if shoes:
        _shoes(rig)
    return scene, rig


def _camera(scene, name, location, *, track=None, rotation=(math.radians(90), 0, 0)):
    camera = bpy.data.objects.new(name, bpy.data.cameras.new(name))
    scene.collection.objects.link(camera)
    camera.location, camera.rotation_euler = location, rotation
    if track:
        aim = camera.constraints.new("TRACK_TO")
        aim.target, aim.track_axis, aim.up_axis = track, "TRACK_NEGATIVE_Z", "UP_Y"
    scene.camera = camera
    return camera


def _codes(report, severity="fail"):
    return {f["code"] for f in report["findings"] if f["severity"] == severity}


def _contacts(scene, end, shoes):
    """Planted contact runs per foot, found exactly as the audit finds them, from the shoes or else the skin."""
    shot = {"id": "walk", "scene": scene, "camera": scene.camera, "start": 1, "end": end}
    _frames, _tracks, feet, *_ = ma._sample(shot, re.compile(""), 1)
    assert all(bool(ft["verts"]) == shoes and bool(ft["skin"]) != shoes for ft in feet), "measured from the wrong sole"
    th, dt, count = ma.THRESHOLDS, 1 / scene.render.fps, {}
    for ft in feet:
        gap = ft["gap"]
        flags = [i > 0 and None not in (gap[i], gap[i - 1]) and abs(gap[i] - gap[i - 1]) / dt < th["contact_vz_m_s"]
                 and gap[i] <= th["float_search_m"] for i in range(len(gap))]
        count[ft["bone"]] = sum(b - a + 1 >= th["contact_min_s"] / dt - 1e-9
                                and sorted(gap[a:b + 1])[(b - a) // 2] <= th["contact_gap_m"] for a, b in ma._runs(flags))
    return count


def _walk(path, shoes, fps, fancy=True):
    """Walk_Clean x4 at cycle_speed past a tracking camera; fancy=False drops its Fancy Feet keys and sets it off."""
    scene, rig = _stage(path, shoes, fps)
    strip = apply_verified_action(rig, "Walk_Clean", frame_start=1, repeat=4)
    if not fancy:  # the stock rig's default: the skinned sole rolls off its planted bone and sinks
        bag = strip.action.layers[0].strips[0].channelbag(strip.action_slot)
        for curve in [c for c in bag.fcurves if c.data_path.endswith('["Fancy Feet"]')]:
            bag.fcurves.remove(curve)
        for side in "LR":
            rig.pose.bones[f"Leg Settings.{side}"]["Fancy Feet"] = 0.0
    end, speed = int(round(strip.frame_end)), cycle_speed(strip)
    travel_root(rig, 1, end, (0, 0, 0), (0, speed * (end - 1) / fps, 0))
    _camera(scene, "Walk Camera", (12, -4, 3), track=rig)
    return scene, rig, end, speed


def case_walk(path, shoes, fps, tag):
    """1. Walk_Clean x4 at cycle_speed plants and passes. 2. The root 30% fast fails FOOT_SLIDE (at 30 fps)."""
    scene, rig, end, speed = _walk(path, shoes, fps)
    report = audit_motion(scene=scene, start=1, end=end)
    contacts = _contacts(scene, end, shoes)
    assert min(contacts.values()) >= 4 and len(contacts) == 2, (tag, fps, contacts)
    assert report["status"] == "pass", (tag, fps, report["summary"], [f for f in report["findings"] if f["severity"] == "fail"][:3])
    print(f"PASS {tag} {fps} fps walk at cycle_speed: contacts {contacts}, {report['summary']['by_code']}")
    if fps != 30:
        return
    travel_root(rig, 1, end, (0, 0, 0), (0, 1.3 * speed * (end - 1) / fps, 0))
    report = audit_motion(scene=scene, start=1, end=end)
    slides = [f for f in report["findings"] if f["code"] == "FOOT_SLIDE" and f["severity"] == "fail"]
    assert slides, (tag, report["summary"])
    print(f"PASS {tag} 30 fps root 30% fast: FOOT_SLIDE fail x{len(slides)}, worst {max(f['value'] for f in slides):.3f} m")


def case_fancy_off(path, shoes, fps, tag):
    """1b. Fancy Feet off: the clean walk fails FOOT_SINK with no FOOT_SLIDE, and 30% fast fails FOOT_SLIDE.

    Bone-parented shoes sink too, but their 30%-fast skate is not judged (A-4, deferred): only FOOT_SINK is asserted."""
    scene, rig, end, speed = _walk(path, shoes, fps, fancy=False)
    report = audit_motion(scene=scene, start=1, end=end)
    sinks = [f for f in report["findings"] if f["code"] == "FOOT_SINK" and f["severity"] == "fail"]
    assert sinks and "FOOT_SLIDE" not in report["summary"]["by_code"], (tag, fps, report["summary"])
    travel_root(rig, 1, end, (0, 0, 0), (0, 1.3 * speed * (end - 1) / fps, 0))
    fast = audit_motion(scene=scene, start=1, end=end)
    slides = [f for f in fast["findings"] if f["code"] == "FOOT_SLIDE" and f["severity"] == "fail"]
    assert "FOOT_SINK" in _codes(fast) and (slides or shoes), (tag, fps, fast["summary"])
    print(f"PASS {tag} {fps} fps Fancy Feet off: walk FOOT_SINK fail x{len(sinks)}, deepest "
          f"{max(f['value'] for f in sinks) * 1000:.1f} mm, no FOOT_SLIDE; 30% fast {fast['summary']['by_code']}")


def case_without_fancy_feet(path, shoes, tag):
    """FF-KEYS: a rig without the Fancy Feet property takes Walk_Clean, minus that curve, and says so."""
    scene, rig = _stage(path, shoes, 30)
    for side in "LR":
        del rig.pose.bones[f"Leg Settings.{side}"]["Fancy Feet"]
    with redirect_stdout(StringIO()) as said:
        strip = apply_verified_action(rig, "Walk_Clean", frame_start=1, repeat=2)
    paths = {c.data_path for c in action_curves(strip.action, strip.action_slot)}
    assert not any(p.endswith('["Fancy Feet"]') for p in paths) and 'pose.bones["IkFeet.L"].location' in paths, paths
    notes = said.getvalue().splitlines()
    assert len(notes) == 2 and all("skipped" in n and "Fancy Feet" in n for n in notes), notes
    print(f"PASS {tag} a rig without Fancy Feet takes Walk_Clean ({len(paths)} curves): {notes[0]}")


def case_idle_then_body(path, shoes, tag):
    """IDLE-GUARD: a held body Action applied after apply_idle goes on a track below the idle, which still moves."""
    scene, rig = _stage(path, shoes, 30)
    idle = apply_idle(rig, 1, 90)
    strip = apply_verified_action(rig, "Walk_Clean", frame_start=1)  # held after its end, under the idle
    tracks = list(rig.animation_data.nla_tracks)
    below = next(t for t in tracks if strip in t.strips[:])
    above = next(t for t in tracks if idle in t.strips[:])
    assert tracks.index(below) < tracks.index(above), [t.name for t in tracks]
    head = rig.pose.bones["Head"]

    def turns():
        out = []
        for frame in range(1, 91, 3):
            scene.frame_set(frame)
            out.append((rig.matrix_world @ head.matrix).to_quaternion())
        return out
    layered = turns()
    above.mute = True
    bare = turns()
    above.mute = False
    survives = max(math.degrees(a.rotation_difference(b).angle) for a, b in zip(layered, bare))
    assert survives > 1.0, survives
    print(f"PASS {tag} body Action after the idle: tracks {[t.name for t in tracks]}; the idle turns the head "
          f"up to {survives:.2f} deg over it")


def case_glide(path, shoes, tag):
    """3. A rest-pose glide at 1 m/s fails FOOT_SLIDE, and passes inside allow_glides."""
    scene, rig = _stage(path, shoes, 30)
    travel_root(rig, 1, 61, (0, 0, 0), (0, 2, 0))
    _camera(scene, "Glide Camera", (12, -4, 3), track=rig)
    report = audit_motion(scene=scene, start=1, end=61)
    assert "FOOT_SLIDE" in _codes(report), (tag, report["summary"])
    allowed = audit_motion(scene=scene, start=1, end=61, allow_glides=[(1, 61, f"^{re.escape(rig.name)}$")])
    assert allowed["status"] == "pass", (tag, allowed["summary"])
    print(f"PASS {tag} rest-pose glide: {report['summary']['by_code']}, inside allow_glides {allowed['status']}")


def case_frozen(path, shoes, tag):
    """4. A rig frozen 2 s under a panning camera fails RIG_FROZEN; apply_idle clears it with no pop, flip or slide.
    The armature is hidden from render, as episode rigs often are: its rendered meshes put it on screen."""
    scene, rig = _stage(path, shoes, 30)
    rig.hide_render = True
    camera = _camera(scene, "Pan Camera", (0, -16, 2.5))
    for frame, degrees in ((1, -4), (61, 4)):
        camera.rotation_euler.z = math.radians(degrees)
        camera.keyframe_insert("rotation_euler", index=2, frame=frame)
    for key in action_curves(camera.animation_data.action, camera.animation_data.action_slot)[0].keyframe_points:
        key.interpolation = "LINEAR"
    report = audit_motion(scene=scene, start=1, end=61)
    frozen = [f for f in report["findings"] if f["code"] == "RIG_FROZEN"]
    assert [(f["severity"], f["object"], f["on_screen"]) for f in frozen] == [("fail", rig.name, True)], (tag, frozen)
    apply_idle(rig, 1, 61)
    idle = audit_motion(scene=scene, start=1, end=61)
    assert not {f["code"] for f in idle["findings"]} & {"RIG_FROZEN", "POSE_POP", "ROT_FLIP", "FOOT_SLIDE"}, (tag, idle["summary"])
    print(f"PASS {tag} frozen rig under a pan: RIG_FROZEN fail {frozen[0]['value']:.2f} s; with apply_idle "
          f"{idle['summary']['by_code']}")


def case_cut_leak(path, shoes, tag):
    """5. A staging key on the cut, BEZIER from 20 frames before, fails CUT_LEAK; a CONSTANT hold on cut - 1 clears it."""
    scene, rig = _stage(path, shoes, 30)
    for name, x, frame in (("Shot A", 0.0, 1), ("Shot B", 1.5, 41)):
        scene.timeline_markers.new(name, frame=frame).camera = _camera(scene, name, (x, -16, 2.5))
    for frame, x in ((21, 0.0), (41, 1.5)):
        rig.location.x = x
        rig.keyframe_insert("location", index=0, frame=frame)
    apply_idle(rig, 1, 80)
    report = audit_motion(scene=scene, start=1, end=80)
    leaks = [(f["severity"], f["frame"], f["object"], f["bone"]) for f in report["findings"] if f["code"] == "CUT_LEAK"]
    assert leaks == [("fail", 40, rig.name, None)], (tag, leaks)
    rig.location.x = 0.0
    rig.keyframe_insert("location", index=0, frame=40)
    curve = action_curves(rig.animation_data.action, rig.animation_data.action_slot)[0]
    next(k for k in curve.keyframe_points if k.co.x == 40).interpolation = "CONSTANT"
    held = audit_motion(scene=scene, start=1, end=80)
    assert held["status"] == "pass" and "CUT_LEAK" not in held["summary"]["by_code"], (tag, held["summary"])
    print(f"PASS {tag} staging key on cut 41: CUT_LEAK fail at 40; with a CONSTANT hold on 40 {held['summary']['by_code']}")


def _shot(fps, seconds):
    """An empty scene at fps holding frames 1 to seconds * fps + 1."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene, end = bpy.context.scene, seconds * fps + 1
    scene.render.fps, scene.render.fps_base = fps, 1.0
    scene.frame_start, scene.frame_end = 1, end
    return scene, end


def _keys(owner, prop, index, keys, kind):
    for frame, value in keys:
        getattr(owner, prop)[index] = value
        owner.keyframe_insert(prop, index=index, frame=frame)
    for curve in action_curves(owner.animation_data.action, owner.animation_data.action_slot):
        if curve.data_path == prop and curve.array_index == index:
            for key in curve.keyframe_points:
                key.interpolation = kind


def _follow(path, fps):
    """(a) Walk_Clean x4 at cycle_speed and two TRACK_TO cameras, 60/fps times as far as at 60 fps, so each turns the
    same angle a frame at every fps: one beside the walk (round 2b's (14, -6, 3) at 60 fps), 0.06-0.09 deg a frame,
    and one far ahead, 0.005-0.01 deg a frame."""
    scene, rig, end, _speed = _walk(path, False, fps)
    scene.camera.location = Vector((14, -6, 3)) * (60 / fps)
    _camera(scene, "Ahead Camera", Vector((2, 26, 1.5)) * (60 / fps), track=rig)
    return scene, [("Walk Camera", end), ("Ahead Camera", end)]


def _head(fps, name):
    """A camera on a head that pans 8 deg over 2 s on two Bezier keys, from 176 to 184 deg yaw, across the flip of
    the quaternion's sign at 180; (c) and (d) key the camera itself through the middle second."""
    scene, end = _shot(fps, 2)
    head = bpy.data.objects.new("Head", None)
    scene.collection.objects.link(head)
    head.location = (0, 16, 2.5)
    _keys(head, "rotation_euler", 2, ((1, math.radians(176)), (end, math.radians(184))), "BEZIER")
    camera = _camera(scene, name, (0, 0, 0))
    camera.parent = head
    return scene, end, camera


def _smooth(path, fps):
    """(b) The head's pan, and a Bezier path through five waypoints at about 1 m/s aimed at a subject 14 m x 60/fps
    away, 0.07 deg a frame at every fps."""
    scene, end, pan = _head(fps, "Pan")
    subject = bpy.data.objects.new("Subject", None)
    scene.collection.objects.link(subject)
    subject.location = (0, 14 * 60 / fps, 1)
    camera = _camera(scene, "Path", (0, 0, 0), track=subject)
    for k, (x, y, z) in enumerate(((-2, 0, 1.6), (-1, 0.15, 1.65), (0, 0.2, 1.7), (1, 0.15, 1.65), (2, 0, 1.6))):
        camera.location = (x, y, z)
        camera.keyframe_insert("location", frame=1 + k * fps)
    return scene, [(pan.name, end), (camera.name, 1 + 4 * fps)]


def _middle(fps):
    return 1 + fps // 2, 1 + 3 * fps // 2


def _aim_shake(path, fps):
    """(c) Through the middle second the aim alternates +-0.3 deg every frame."""
    (scene, end, camera), (s, e) = _head(fps, "Aim Shake"), _middle(fps)
    _keys(camera, "rotation_euler", 2, [(f, math.radians(0.3 * (-1) ** f) if s <= f <= e else 0.0)
                                        for f in range(s - 1, e + 2)], "LINEAR")
    return scene, [(camera.name, end)]


def _position_shake(path, fps):
    """(c) Through the middle second the camera's position alternates +-2 cm every frame."""
    (scene, end, camera), (s, e) = _head(fps, "Position Shake"), _middle(fps)
    _keys(camera, "location", 0, [(f, 0.02 * (-1) ** f if s <= f <= e else 0.0) for f in range(s - 1, e + 2)], "LINEAR")
    return scene, [(camera.name, end)]


def _aim_snap(path, fps):
    """(d) Through the middle second the aim snaps into a 45 deg/s turn that stops dead."""
    (scene, end, camera), (s, e) = _head(fps, "Aim Snap"), _middle(fps)
    _keys(camera, "rotation_euler", 2, ((s, 0.0), (e, math.radians(45))), "LINEAR")
    return scene, [(camera.name, end)]


def _slam(path, fps):
    """(d) Through the middle second the camera dollies at 1 m/s, from a standstill to a dead stop."""
    (scene, end, camera), (s, e) = _head(fps, "Slam"), _middle(fps)
    _keys(camera, "location", 0, ((s, 0.0), (e, 1.0)), "LINEAR")
    return scene, [(camera.name, end)]


CAMERAS = {"follow": (_follow, None, None), "smooth": (_smooth, None, None),
           "aim shake": (_aim_shake, "CAMERA_JITTER", "deg/s2"), "position shake": (_position_shake, "CAMERA_JITTER", "m/s2"),
           "aim snap": (_aim_snap, "CAMERA_JERK", "deg/s2"), "slam": (_slam, "CAMERA_JERK", "m/s2")}


def camera_control(path, name, fps):
    """CAM-JIT-60, per camera: (camera, passed, moving fraction, its findings). Every camera moves on every frame, so
    it must move in at least 99% of them; a smooth one has no finding, a shake one CAMERA_JITTER from the shake's
    start and a snap or slam a CAMERA_JERK where it starts and where it stops, failing in the unit of what moved."""
    build, code, unit = CAMERAS[name]
    scene, rows = build(path, fps)
    s, e = _middle(fps)
    want = {None: [], "CAMERA_JITTER": [s], "CAMERA_JERK": [s + 1, e + 1]}[code]
    report = audit_motion(scene=scene, shots=[{"id": cam, "scene": scene.name, "camera": cam, "start": 1, "end": end}
                                              for cam, end in rows])
    out = []
    for shot in report["shots"]:
        found = [(f["code"], f["severity"], f["frame"], round(f["value"], 3), f["limit"], f["unit"])
                 for f in report["findings"] if f["shot"] == shot["id"] and f["object"] == shot["camera"]]
        passed = shot["moving_fraction"] >= 0.99 and len(found) == len(want) and all(
            f[0] == code and f[1] == "fail" and f[3] > f[4] and f[5] == unit and abs(f[2] - frame) <= (code == "CAMERA_JITTER")
            for f, frame in zip(found, want))
        out.append((shot["camera"], passed, shot["moving_fraction"], found))
    return out


def case_camera(path, name, fps):
    verdicts = camera_control(path, name, fps)
    assert all(passed for _camera, passed, _moving, _found in verdicts), (name, fps, verdicts)
    print(f"PASS camera {name} {fps} fps: " + "; ".join(f"{cam} moves {moving:.0%}, {found or 'no finding'}"
                                                       for cam, _passed, moving, found in verdicts))


def _switch_rig(path, shoes):
    """An FK arm moving through an IK/FK switch on frame 20, frames 1-40."""
    rig = ik._stock_rig(path)
    if shoes:
        _shoes(rig)
    scene = bpy.context.scene
    _camera(scene, "IK Camera", (2, -6, 1))
    for frame, bend in ((1, 0.4), (40, 1.2)):
        rig.pose.bones["Upperarm.R"].rotation_quaternion = Euler((-0.9, 0.35, 0.3)).to_quaternion()
        rig.pose.bones["Lowerarm.R"].rotation_quaternion = Euler((bend, 0, 0)).to_quaternion()
        for name in ("Upperarm.R", "Lowerarm.R"):
            rig.pose.bones[name].keyframe_insert("rotation_quaternion", frame=frame)
    ik._key_switch(rig, "Arm.R", ((19, 0.0), (20, 1.0)))
    return scene, rig


def case_ik(path, shoes, tag):
    """6. A mid-shot IK/FK switch pops unless match_ik_to_fk matches it; the idle goes on first (IDLE-ORDER).
    7. place_ik_target clamps and refuses a crossing."""
    scene, rig = _switch_rig(path, shoes)
    report = audit_motion(scene=scene, start=1, end=40)
    pops = [f for f in report["findings"] if f["code"] == "POSE_POP" and f["severity"] == "fail" and f["frame"] == 20]
    assert pops, (tag, report["summary"])
    gap = match_ik_to_fk(rig, "Arm.R", 20)
    matched = audit_motion(scene=scene, start=1, end=40)
    assert matched["status"] == "pass", (tag, matched["summary"], matched["findings"][:3])
    ik._refused("Add the idle first", apply_idle, rig, 1, 40)
    print(f"PASS {tag} mid-shot IK/FK switch: POSE_POP fail x{len(pops)} unmatched; matched ({gap * 1000:.3f} mm) "
          f"{matched['summary']['by_code']}; apply_idle after the match raises")

    scene, rig = _switch_rig(path, shoes)
    apply_idle(rig, 1, 40)
    gap = match_ik_to_fk(rig, "Arm.R", 20)
    first = audit_motion(scene=scene, start=1, end=40)
    assert first["status"] == "pass" and not {"POSE_POP", "ROT_FLIP"} & set(first["summary"]["by_code"]), (
        tag, first["summary"], first["findings"][:3])
    print(f"PASS {tag} apply_idle, then match_ik_to_fk ({gap * 1000:.3f} mm): {first['summary']['by_code']}")

    rig = ik._stock_rig(path)
    if shoes:
        _shoes(rig)
    ik._key_switch(rig, "Arm.R", ((1, 1.0),))
    scene = bpy.context.scene
    scene.frame_set(30)
    bones = rig.pose.bones
    shoulder = rig.matrix_world @ bones["Upperarm.R"].head
    chain = rig.scale.x * (bones["Upperarm.R"].bone.length + bones["Lowerarm.R"].bone.length)
    forward = rig.matrix_world.to_3x3().normalized() @ Vector((0, -1, -1)).normalized()
    placed = place_ik_target(rig, "Arm.R", shoulder + forward * 3 * chain, 30)
    scene.frame_set(30)
    reach = (placed - shoulder).length / chain
    assert math.isclose(reach, 0.95, rel_tol=1e-5) and (rig.matrix_world @ bones["Lowerarm.R"].tail - placed).length < 1e-3, reach
    place_ik_target(rig, "Arm.R", ik._aim(rig, 40, 0.6), 60)
    place_ik_target(rig, "Arm.R", ik._aim(rig, 15, 0.6), 70)
    ik._refused("crosses", place_ik_target, rig, "Arm.R", ik._aim(rig, 20, 0.6, -1.0), 80)
    print(f"PASS {tag} place_ik_target clamps a 3-chain reach to {reach:.2f} and refuses a pole-line crossing")


def main(path):
    for shoes, tag in ((False, "skinned"), (True, "shoes")):
        for fps in (60, 30):
            case_walk(path, shoes, fps, tag)
            case_fancy_off(path, shoes, fps, tag)
        case_without_fancy_feet(path, shoes, tag)
        case_idle_then_body(path, shoes, tag)
        case_glide(path, shoes, tag)
        case_frozen(path, shoes, tag)
        case_cut_leak(path, shoes, tag)
        case_ik(path, shoes, tag)
    for fps in (24, 30, 60):
        for name in CAMERAS:
            case_camera(path, name, fps)


if __name__ == "__main__":
    started = time.time()
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if "--rig" in args:
        main(args[args.index("--rig") + 1])
    else:
        with TemporaryDirectory() as directory, ZipFile(Path.home() / "Downloads/Content/Roblox Starter Rigs v1.2.zip") as zf:
            main(zf.extract("Roblox Starter Rigs/Rigs/Starter_Blocky_Rig.blend", directory))
    print(f"test_motion_controls OK in {time.time() - started:.1f} s")

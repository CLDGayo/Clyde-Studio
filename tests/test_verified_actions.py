"""Blender regression on the user's supplied stock Blocky rig.

blender --background --factory-startup --python-exit-code 1 \
    --python tests/test_verified_actions.py -- --rig /path/to/Starter_Blocky_Rig.blend
Without --rig, look in the user's supplied Roblox Starter Rigs v1.2 archive.
"""

import argparse
import hashlib
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from apply_verified_action import (
    STARTER_ACTIONS,
    STARTER_LIBRARY,
    action_curves,
    aim_forward_y,
    apply_idle,
    apply_verified_action,
)
from build_starter_actions import build_library
from motion_audit import audit_motion
from motion_helpers import cycle_speed, travel_root


ARCHIVE_MEMBER = "Roblox Starter Rigs/Rigs/Starter_Blocky_Rig.blend"
GROUND_Z = 0.193
# Keys, interpolation, seams and metadata of each shipped Action. The hand-tuned Actions are
# carried from the asset, so only these pins catch a changed asset. Re-verify an Action before
# updating its pin. Round 2 added Idle_Breathe, keyed Fancy Feet on in every body Action, and
# re-authored Climb_Stairs' foot swing and plants. Round 2B re-keyed the arms, poles, stance and
# Turn_InPlace's hips so Walk, Climb, Turn, Eat and Talk clear the 1 mm gate, and lifts Eat_Scoop's hand
# beside the face on a bent elbow. Round 2c lowers Turn_InPlace's pelvis 0.08 and eases the arm
# targets of Talk, Eat, Counter and Sit short of full reach, so no IK limb snaps straight. Round 2d keys Talk's and
# Sit's FK legs to the solved IK pose, so the planted feet stop sliding; no other Action changed. Round 2e does the
# same for Turn_InPlace, whose feet drifted 5.8-6.1 mm over six cycles; no other Action changed. Round 2f thins
# Counter_Handoff's Head keys on frames 24-26, so the nod after its grip eases in and no longer trips POSE_POP
# on the Settings control bone at 30 fps, and its right hand's key on frame 11, so the hand eases into its turn on
# frame 12 and the upper arm no longer pops at 23.976 fps; its reach and every other Action are unchanged. Round 2g
# thins Eat_Scoop's IkArm.R keys 45-50 after the hold falls out, so the arm no longer pops at NTSC and sub-frame rates;
# no other Action changed. The dressed cast's round dips Climb_Stairs' swing foot 0.045 at phase 19 (CLIMB_DIP), so a
# dressed right leg's trim clears the folded ankle on frame 20; no other Action changed.
SHIPPED_SHA256 = {
    "Walk_Clean": "19678d7de7d8a2a78431815386e769e2279689dfb723929718d911ef06df33b1",
    "Turn_InPlace": "11a47c24b14f5ad84f33dda724cb06c9e2d3eb0cf29eb7df6bcc0dfc3b82fc16",
    "Sit_Bench": "67068cab06e80ed3dbd2025fa703b1cbd263db8b73d222804528407fea3201e9",
    "Counter_Handoff": "ff5eb46d8fbb0e9c9678f13002403cf15caa3207bcc558a6e44993a776fa84c9",
    "Eat_Scoop": "6a1869cab0dcc9395da54190a42c544c7ccd2ffb83eedc6b0e3674cacf8eee3e",
    "Talk_Gesture": "d1d538dd2f3e2cc1e224806d0ab7faf99bdf5b845de28c0703d97c1f94e126d8",
    "Climb_Stairs": "1e5d8430fa2ae8a9fc6e26b30774a044409e00ef45350aa3b4d521e1bc253883",
    "Idle_Breathe": "6505de0e6338709ff81727bc0de72cc905cd0565d86ad9a08fccd065f6e73de5",
}
# Self-clearance (USR-01): deepest interpenetration in mm, per pair of non-adjacent body parts, on
# the stock rig at every native frame; ("Feet", "Floor") is the sole's depth below its rest height.
# Every pair is gated at 1 mm.
JOINTS = {frozenset(("Head", "TorsoBendy"))} | {
    frozenset(pair) for side in (".L", ".R") for pair in (
        ("TorsoBendy", "Upperarm" + side), ("Upperarm" + side, "Lowerarm" + side), ("Lowerarm" + side, "Hand" + side),
        ("TorsoBendy", "Upperleg" + side), ("Upperleg" + side, "Lowerleg" + side), ("Lowerleg" + side, "Foot" + side),
    )
}


def _open_rig(explicit_rig):
    if explicit_rig:
        bpy.ops.wm.open_mainfile(filepath=str(explicit_rig))
        return
    archive = Path.home() / "Downloads" / "Content" / "Roblox Starter Rigs v1.2.zip"
    if not archive.is_file():
        raise FileNotFoundError("Use --rig to supply Starter_Blocky_Rig.blend.")
    with TemporaryDirectory() as directory, ZipFile(archive) as source:
        path = Path(source.extract(ARCHIVE_MEMBER, directory))
        bpy.ops.wm.open_mainfile(filepath=str(path))


def _mesh_signature(rig):
    return {
        obj.name: (len(obj.data.vertices), tuple(obj.matrix_parent_inverse))
        for obj in rig.children_recursive if obj.type == "MESH"
    }


def _bone_positions(scene, rig, frame):
    scene.frame_set(frame)
    evaluated = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return {
        name: evaluated.matrix_world @ evaluated.pose.bones[name].head
        for name in ("Head", "Lowertorso", "Foot.R", "Foot.L", "Hand.R", "Hand.L")
    }


def _assert_gait(scene, rig, name, action):
    travel = action["kreelux_cycle_travel_y"]
    rise = action["kreelux_cycle_rise_z"]
    for side, phase_offset in (("R", 0), ("L", 12)):
        planted = {}
        for elapsed in range(25):
            phase = (elapsed + phase_offset) % 24
            if phase > 14:
                continue
            point = _bone_positions(scene, rig, 1 + elapsed)[f"Foot.{side}"]
            point += Vector((0.0, travel * elapsed / 24.0, rise * elapsed / 24.0))
            cycle = (elapsed + phase_offset) // 24
            if cycle in planted:
                assert (point - planted[cycle]).length < 0.006, (name, side, elapsed, point, planted[cycle])
            else:
                planted[cycle] = point
            if name == "Walk_Clean":
                assert abs(point.z - GROUND_Z) < 0.006, (name, side, elapsed, point)
    start = _bone_positions(scene, rig, 1)
    opposite = _bone_positions(scene, rig, 13)
    assert opposite["Hand.R"].y - start["Hand.R"].y > 0.50
    assert start["Hand.L"].y - opposite["Hand.L"].y > 0.50


def _assert_acting(scene, rig, name):
    start = _bone_positions(scene, rig, 1)
    if name == "Turn_InPlace":
        scene.frame_set(20)
        assert abs(rig.pose.bones["Head"].matrix.to_euler().z) > 0.3
    elif name == "Sit_Bench":
        pose = _bone_positions(scene, rig, 23)
        assert start["Lowertorso"].z - pose["Lowertorso"].z > 0.60
        assert abs(pose["Foot.R"].z - GROUND_Z) < 0.006
    elif name == "Counter_Handoff":
        pose = _bone_positions(scene, rig, 23)
        assert pose["Hand.R"].y - start["Hand.R"].y > 0.75
    elif name == "Eat_Scoop":
        pose = _bone_positions(scene, rig, 28)
        # The Action carries the hand on the front side of the face. The spoon
        # reaches the mouth, and fitted meshes are checked in the showcase audit.
        assert pose["Hand.R"].z - start["Hand.R"].z > 1.20
        assert pose["Hand.R"].y - pose["Head"].y > 0.75, pose
        settled = _bone_positions(scene, rig, 35)
        assert (pose["Hand.R"] - settled["Hand.R"]).length < 0.01
    elif name == "Talk_Gesture":
        first = _bone_positions(scene, rig, 20)
        second = _bone_positions(scene, rig, 33)
        assert first["Hand.R"].z - second["Hand.R"].z > 0.45
        assert second["Hand.L"].z - first["Hand.L"].z > 0.40


def _assert_facing(scene, rig):
    scene.frame_set(1)
    rig.rotation_euler.z = math.radians(179)
    origin = rig.location.copy()
    direction = Vector((math.sin(math.radians(179)), math.cos(math.radians(179)), 0.0))
    angle = aim_forward_y(rig, origin + direction * 4.0 + Vector((0.0, 0.0, 6.0)), frame=1)
    assert math.isclose(angle, 2.0, abs_tol=1e-4)
    assert math.isclose(math.degrees(rig.rotation_euler.z), 181.0, abs_tol=1e-4)
    assert (rig.location - origin).length < 1e-5
    aim_forward_y(rig, origin + direction * 8.0, frame=8)
    action = rig.animation_data.action
    assert all(
        key.interpolation == "BEZIER" and key.handle_left_type == key.handle_right_type == "AUTO_CLAMPED"
        for curve in action_curves(action, rig.animation_data.action_slot)
        for key in curve.keyframe_points
    )


def _raises(call):
    try:
        call()
    except ValueError:
        return True
    return False


def _assert_walk_60(scene, rig, name="Walk_Clean"):
    """Four cycles at 60 fps on matched LINEAR root travel (and rise) keep planted feet within 2 mm."""
    scene.render.fps, scene.render.fps_base = 60, 1.0
    strip = apply_verified_action(rig, name, frame_start=1, repeat=4)
    end = int(round(strip.frame_end))
    rise = 4 * strip.action["kreelux_cycle_rise_z"]
    travel_root(rig, 1, end, (0.0, 0.0, 0.0), (0.0, cycle_speed(strip) * (end - 1) / 60.0, rise))
    feet = {frame: _bone_positions(scene, rig, frame) for frame in range(1, end + 6)}
    parts = [part for part in _body_parts(rig) if part[1] in {"Foot.R", "Foot.L"}]
    soles = {}
    for frame in range(1, end + 1):
        scene.frame_set(frame)
        soles[frame] = _part_points(parts)
    for side, offset in (("R", 0), ("L", 12)):
        windows = {}
        for frame in range(1, end + 1):
            cycle, phase = divmod((frame - 1) / 2.5 + offset, 24)
            if phase <= 14:
                windows.setdefault(cycle, []).append(frame)
        for frames in windows.values():
            planted = feet[frames[0]][f"Foot.{side}"]
            drift = max((feet[f][f"Foot.{side}"] - planted).length for f in frames)
            assert drift < 0.002, (name, side, frames[0], drift)
            # The rendered sole, not only the ankle, stays put (the stock Foot rocks with the shin unless Fancy Feet).
            sole = soles[frames[0]][f"Foot.{side}"]
            sole = sole[:, 2] < sole[:, 2].min() + 0.01
            rock = max(np.linalg.norm(soles[f][f"Foot.{side}"][sole] - soles[frames[0]][f"Foot.{side}"][sole], axis=1).max() for f in frames)
            assert rock < 0.002, (name, side, frames[0], "sole", rock)
    assert all((feet[end + k][name] - feet[end][name]).length < 1e-6 for k in range(1, 6) for name in feet[end])
    action = strip.action
    rig.animation_data.action = None
    rig.location = (0.0, 0.0, 0.0)
    rig.animation_data.nla_tracks.remove(rig.animation_data.nla_tracks[-1])
    bpy.data.actions.remove(action)
    scene.render.fps = 24
    print(f"PASS 60 fps {name} x4 on matched root travel: planted ankle and sole drift under 2 mm, held after the strip")


def _assert_climb_audit(scene, rig):
    """Two Climb_Stairs cycles at 30 fps on matched travel and rise: no POSE_POP or ROT_FLIP in the swing."""
    scene.render.fps, scene.render.fps_base = 30, 1.0
    strip = apply_verified_action(rig, "Climb_Stairs", frame_start=1, repeat=2)
    end = int(round(strip.frame_end))
    travel_root(rig, 1, end, (0.0, 0.0, 0.0), (0.0, cycle_speed(strip) * (end - 1) / 30.0, 2 * strip.action["kreelux_cycle_rise_z"]))
    camera = bpy.data.objects.new("Climb Camera", bpy.data.cameras.new("Climb Camera"))
    camera.location, camera.rotation_euler = (12.0, 2.0, 3.0), (math.radians(80), 0.0, math.radians(90))
    scene.collection.objects.link(camera)
    scene.camera = camera
    bad = [f for f in audit_motion(scene=scene, start=1, end=end)["findings"] if f["code"] in {"POSE_POP", "ROT_FLIP"}]
    assert not bad, bad[:3]
    bpy.data.objects.remove(camera)
    action = strip.action
    rig.animation_data.action = None
    rig.location = (0.0, 0.0, 0.0)
    rig.animation_data.nla_tracks.remove(rig.animation_data.nla_tracks[-1])
    bpy.data.actions.remove(action)
    scene.render.fps = 24
    print("PASS 30 fps Climb_Stairs x2 on matched travel and rise: no POSE_POP or ROT_FLIP")


def _handles(action):
    return {
        (curve.data_path, curve.array_index): [(*key.handle_left, *key.handle_right) for key in curve.keyframe_points]
        for curve in action_curves(action, action.slots[0])
    }


def _assert_applier_seams(rig):
    """A modifier-free vault-style loop gets CYCLES and seam handles; a stepped Action is refused."""
    for track in list(rig.animation_data.nla_tracks):
        rig.animation_data.nla_tracks.remove(track)
    with bpy.data.libraries.load(str(STARTER_LIBRARY)) as (source, target):
        target.actions = ["Walk_Clean"]
    smooth = target.actions[0]
    smooth.name, shipped = "Seamless", _handles(target.actions[0])
    for curve in action_curves(smooth, smooth.slots[0]):
        curve.modifiers.remove(curve.modifiers[0])
        curve.update()
    assert _handles(smooth) != shipped, "Removing CYCLES must change the seam handles."
    stepped = smooth.copy()
    stepped.name = "Stepped"
    body = next(c for c in action_curves(stepped, stepped.slots[0]) if c.data_path.endswith(".location"))
    body.keyframe_points[1].interpolation = "CONSTANT"
    with TemporaryDirectory() as directory:
        library = Path(directory) / "vault.blend"
        bpy.data.libraries.write(str(library), {smooth, stepped}, fake_user=True)
        strip = apply_verified_action(rig, "Seamless", frame_start=1, fps=24, repeat=2, library=library)
        try:
            apply_verified_action(rig, "Stepped", frame_start=1, fps=24, library=library)
        except ValueError as error:
            assert "style experiments" in str(error), error
        else:
            raise AssertionError("A stepped Action must be refused.")
    assert all([m.type for m in curve.modifiers] == ["CYCLES"] for curve in action_curves(strip.action, strip.action_slot))
    seams = _handles(strip.action)
    assert all(math.dist(a, b) < 1e-5 for key in shipped for a, b in zip(shipped[key], seams[key])), "Seam handles."
    print("PASS repeat adds CYCLES seams to a modifier-free loop; stepped Actions are refused as style experiments")


def _assert_object_travel_refused(rig):
    """BF-07: object-level transforms are refused; object custom properties (face selectors) stay allowed."""
    for track in list(rig.animation_data.nla_tracks):
        rig.animation_data.nla_tracks.remove(track)
    rig.animation_data.action = None
    rig.location, rig.rotation_euler = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
    rig["Face Expression"] = 0.0
    with bpy.data.libraries.load(str(STARTER_LIBRARY)) as (source, target):
        target.actions = ["Walk_Clean"]
    face = target.actions[0]
    face.name = "Face"
    bag = face.layers[0].strips[0].channelbag(face.slots[0])
    curve = bag.fcurves.new('["Face Expression"]')
    for frame in (1, 25):
        curve.keyframe_points.insert(frame, 0.0).interpolation = "CONSTANT"
    variants = {face}
    refused = (("location", 1), ("rotation_euler", 2), ("rotation_quaternion", 0), ("scale", 0), ("delta_location", 1))
    assert rig.rotation_mode == "XYZ"  # so the rotation_quaternion curve is also incompatible with the rig
    for path, index in refused:
        variant = face.copy()
        variant.name = path
        variant.layers[0].strips[0].channelbag(variant.slots[0]).fcurves.new(path, index=index).keyframe_points.insert(1, 0.0)
        variants.add(variant)
    with TemporaryDirectory() as directory:
        library = Path(directory) / "vault.blend"
        bpy.data.libraries.write(str(library), variants, fake_user=True)
        strip = apply_verified_action(rig, "Face", frame_start=1, fps=24, library=library)
        for path, _ in refused:
            try:
                apply_verified_action(rig, path, frame_start=1, fps=24, library=library)
            except ValueError as error:
                assert path in str(error) and "travel_root" in str(error) and "placement pivot" in str(error), error
            else:
                raise AssertionError(f"An Action keying object-level {path} must be refused.")
    assert len(rig.animation_data.nla_tracks) == 1
    action = strip.action
    rig.animation_data.nla_tracks.remove(rig.animation_data.nla_tracks[0])
    bpy.data.actions.remove(action)
    del rig["Face Expression"]
    print("PASS object-level location, rotation, scale and delta curves are refused; object custom properties apply")


def _assert_optional_fancy_feet(rig):
    """FF-KEYS: a rig without Fancy Feet gets the Action minus that curve; any other unresolved curve still refuses."""
    _clear_nla(rig)
    saved = {}
    for side in ("R", "L"):
        bone = rig.pose.bones[f"Leg Settings.{side}"]
        saved[bone] = bone["Fancy Feet"], bone.id_properties_ui("Fancy Feet").as_dict()
        del bone["Fancy Feet"]
    strip = apply_verified_action(rig, "Walk_Clean", frame_start=1, fps=24)
    paths = {curve.data_path for curve in action_curves(strip.action, strip.action_slot)}
    assert not any(path.endswith('["Fancy Feet"]') for path in paths) and 'pose.bones["IkFeet.R"].location' in paths
    with bpy.data.libraries.load(str(STARTER_LIBRARY)) as (source, target):
        target.actions = ["Walk_Clean"]
    vault = target.actions[0]
    vault.name = "Toe Spread"
    curve = vault.layers[0].strips[0].channelbag(vault.slots[0]).fcurves.new('pose.bones["Leg Settings.R"]["Toe Spread"]')
    curve.keyframe_points.insert(1, 0.0)
    with TemporaryDirectory() as directory:
        library = Path(directory) / "vault.blend"
        bpy.data.libraries.write(str(library), {vault}, fake_user=True)
        try:
            apply_verified_action(rig, "Toe Spread", frame_start=1, fps=24, library=library)
        except ValueError as error:
            assert "compatible Action slot" in str(error), error
        else:
            raise AssertionError("A curve keying a property the rig lacks must be refused.")
    bpy.data.actions.remove(vault)
    for bone, (value, ui) in saved.items():
        bone["Fancy Feet"] = value
        bone.id_properties_ui("Fancy Feet").update(**{k: v for k, v in ui.items() if k != "subtype" or v})
    _clear_nla(rig)
    print("PASS a rig without Fancy Feet gets the Action without that curve; other unresolved curves are refused")


def _pose_points(scene, rig, frame):
    scene.frame_set(frame)
    evaluated = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
    world = evaluated.matrix_world
    return {bone.name: (world @ bone.head, world @ bone.tail) for bone in evaluated.pose.bones}


def _head_turns(scene, rig, frames):
    turns = []
    for frame in frames:
        scene.frame_set(frame)
        turns.append(rig.evaluated_get(bpy.context.evaluated_depsgraph_get()).pose.bones["Head"].matrix.to_quaternion())
    return turns


def _turn_range(turns):
    return max(math.degrees(a.rotation_difference(b).angle) for a in turns for b in turns)


def _clear_nla(rig):
    for track in list(rig.animation_data.nla_tracks):
        action = track.strips[0].action if track.strips else None
        rig.animation_data.nla_tracks.remove(track)
        if action is not None and action.users == 0:
            bpy.data.actions.remove(action)


def _assert_idle(scene, rig):
    """apply_idle breathes every frame without moving the feet, fades at its span ends, and goes on last."""
    _clear_nla(rig)
    scene.render.fps, scene.render.fps_base = 30, 1.0
    rest = _pose_points(scene, rig, 1)
    strip = apply_idle(rig, 1, 151)
    assert strip.blend_type == "COMBINE" and strip.extrapolation == "NOTHING" and math.isclose(strip.frame_end, 151.0)
    assert strip.blend_in == strip.blend_out == 15
    assert rig.animation_data.nla_tracks[-1].strips[0] == strip
    assert all([m.type for m in c.modifiers] == ["CYCLES"] for c in action_curves(strip.action, strip.action_slot))
    assert {c.data_path for c in action_curves(strip.action, strip.action_slot)} == {
        'pose.bones["Uppertorso"].rotation_quaternion', 'pose.bones["Head"].rotation_quaternion'}
    poses = {frame: _pose_points(scene, rig, frame) for frame in range(1, 152)}
    steps = {}
    for frame in range(2, 152):
        steps[frame] = max((a - b).length for name in rest for a, b in zip(poses[frame][name], poses[frame - 1][name]))
        assert steps[frame] > 1e-5, (frame, steps[frame])
    # The fades keep the span ends from snapping (an unfaded span jumped 20x the idle's own step).
    assert max(steps[2], steps[151]) <= 2 * max(steps[f] for f in range(20, 130)), (steps[2], steps[151])
    feet = ("Foot.R", "Foot.L", "IkFeet.R", "IkFeet.L", "IkFoot.R", "IkFoot.L")
    assert max((poses[f][name][0] - rest[name][0]).length for f in poses for name in feet) < 1e-4
    head = max((poses[f]["Head"][0] - rest["Head"][0]).length for f in poses)
    assert 0.002 < head <= 0.02, head
    # The shoulders ride the breathing chest.
    shoulder = max((poses[f]["Upperarm.R"][0] - rest["Upperarm.R"][0]).length for f in poses)
    # prepreview CROWD_FROZEN asks 1 degree per 2 s; the idle turns the head at least 1.5 degrees in every 2 s.
    turns = _head_turns(scene, rig, range(1, 152))
    least = min(_turn_range(turns[i:i + 61]) for i in range(len(turns) - 60))
    assert least >= 1.5, least
    assert all((a - b).length < 1e-6 for name in rest for a, b in zip(_pose_points(scene, rig, 152)[name], rest[name]))
    floor = bpy.data.objects.new("Floor", bpy.data.meshes.new("Floor"))
    floor.data.from_pydata([(-5, -5, 0), (5, -5, 0), (5, 5, 0), (-5, 5, 0)], [], [(0, 1, 2, 3)])
    camera = bpy.data.objects.new("Idle Camera", bpy.data.cameras.new("Idle Camera"))
    camera.location, camera.rotation_euler = (0.0, -16.0, 3.0), (math.radians(90), 0.0, 0.0)
    for obj in (floor, camera):
        scene.collection.objects.link(obj)
    scene.camera = camera
    report = audit_motion(scene=scene, start=1, end=151)
    bad = [f for f in report["findings"] if f["code"] in {"POSE_POP", "ROT_FLIP", "FOOT_SLIDE"}]
    assert not bad, bad
    # IDLE-GUARD: a held body Action applied after the idle goes below it, and the idle still breathes on top.
    late = apply_verified_action(rig, "Walk_Clean", frame_start=1)
    assert rig.animation_data.nla_tracks[-1].strips[0] == strip and late not in rig.animation_data.nla_tracks[-1].strips[:]
    assert _turn_range(_head_turns(scene, rig, range(60, 131))) > 1.5
    strip.blend_type = "ADD"  # an ADD layer counts as an idle layer too
    added = apply_verified_action(rig, "Walk_Clean", frame_start=1)
    assert [t.strips[0] for t in rig.animation_data.nla_tracks[-2:]] == [added, strip]
    _clear_nla(rig)
    apply_idle(rig, 1, 151)
    rig.animation_data.nla_tracks.remove(rig.animation_data.nla_tracks[0])  # an idle on the bottom track, as before round 2B
    try:
        apply_verified_action(rig, "Walk_Clean", frame_start=1, extrapolation="NOTHING")
    except ValueError as error:
        assert "bottom NLA track" in str(error), error
    else:
        raise AssertionError("A body Action cannot go below an idle on the bottom track.")
    base = _turn_range(turns[40:111])
    _clear_nla(rig)
    apply_idle(rig, 1, 151, strength=2.0)
    stronger = _turn_range(_head_turns(scene, rig, range(41, 112)))
    assert 1.8 < stronger / base < 2.2, (base, stronger)
    # Body Actions first, then the idle: it breathes on top of the held walk.
    _clear_nla(rig)
    walk = apply_verified_action(rig, "Walk_Clean", frame_start=1)
    held = _turn_range(_head_turns(scene, rig, range(60, 131)))
    strip = apply_idle(rig, 1, 151)
    assert walk.frame_end < 60 and held < 1e-4 and _turn_range(_head_turns(scene, rig, range(60, 131))) > 1.5
    offset = strip.action_frame_start
    name = rig.name
    rig.name = "Idle Phase Probe"
    other = apply_idle(rig, 1, 151)
    assert other.action_frame_start != offset and math.isclose(other.action_frame_end - other.action_frame_start, 72.0, abs_tol=1e-4)
    rig.name = name
    assert _raises(lambda: apply_idle(rig, 1, 151, strength=0)) and _raises(lambda: apply_idle(rig, 5, 5))
    # An Euler-mode Head (most episode rigs) gets Euler idle keys with the same motion.
    _clear_nla(rig)
    rig.pose.bones["Head"].rotation_mode = "XYZ"
    euler = apply_idle(rig, 1, 151)
    assert 'pose.bones["Head"].rotation_euler' in {c.data_path for c in action_curves(euler.action, euler.action_slot)}
    assert math.isclose(_turn_range(_head_turns(scene, rig, range(41, 112))), base, rel_tol=0.05)
    # An active Action keying the idle's channels would cover it.
    _clear_nla(rig)
    rig.pose.bones["Head"].keyframe_insert("rotation_euler", frame=1)
    try:
        apply_idle(rig, 1, 151)
    except ValueError as error:
        assert "Stash" in str(error), error
    else:
        raise AssertionError("An active Action on the Head rotation must be refused.")
    active = rig.animation_data.action
    rig.animation_data.action = None
    bpy.data.actions.remove(active)
    rig.pose.bones["Head"].rotation_mode = "QUATERNION"
    for obj in (floor, camera):
        bpy.data.objects.remove(obj)
    scene.render.fps = 24
    print(f"PASS apply_idle: COMBINE top track with 0.5 s fades, pose moves every frame, feet still, head {head * 1000:.1f} mm, "
          f"shoulder {shoulder * 1000:.1f} mm, at least {least:.2f} degrees per 2 s, strength 2 gives {stronger / base:.2f}x, "
          "no POSE_POP/ROT_FLIP/FOOT_SLIDE, a later held Action goes below it, Euler heads, phase from the rig name")


def _body_parts(rig):
    """Evaluated render meshes split into parts by dominant vertex group (or bone parent for the head)."""
    parts = []
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for obj in rig.children:
        if obj.type != "MESH" or obj.hide_render:
            continue
        if obj.parent_type == "BONE":
            parts.append((obj, obj.parent_bone.split(".")[0], None))
            continue
        mesh = obj.evaluated_get(depsgraph).to_mesh()
        names = {group.index: group.name for group in obj.vertex_groups}
        owner = np.array([names[max(v.groups, key=lambda g: g.weight).group] if v.groups else "" for v in mesh.vertices])
        obj.evaluated_get(depsgraph).to_mesh_clear()
        parts.extend((obj, str(name), owner == name) for name in set(owner) - {"", "Group"})
    return parts


def _part_points(parts):
    """World-space evaluated vertices of each body part."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = {}
    for obj, name, mask in parts:
        owner = obj.evaluated_get(depsgraph)
        mesh = owner.to_mesh()
        co = np.empty(len(mesh.vertices) * 3)
        mesh.vertices.foreach_get("co", co)
        owner.to_mesh_clear()
        matrix = np.array(owner.matrix_world)
        world = co.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
        points[name] = world if mask is None else world[mask]
    return points


def _clearance(rig, parts, rest_boxes):
    """Deepest point of one part inside another, over non-adjacent part pairs.

    Limb parts are boxes in their deform bone's frame (extents measured at rest); the bendy
    torso and the rounded head are their evaluated closed surfaces, a point being inside when it
    lies behind the nearest face.
    """
    evaluated = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
    points, boxes, shells = _part_points(parts), {}, {}
    for name in points:
        if name in evaluated.pose.bones and name not in {"TorsoBendy", "Head"}:
            inverse = np.linalg.inv(np.array(evaluated.matrix_world @ evaluated.pose.bones[name].matrix))
            local = points[name] @ inverse[:3, :3].T + inverse[:3, 3]
            rest_boxes.setdefault(name, (local.min(axis=0), local.max(axis=0)))
            boxes[name] = (inverse, *rest_boxes[name])
    for obj, name, _ in parts:
        if name in {"TorsoBendy", "Head"}:
            owner = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
            mesh = owner.to_mesh()
            shells[name] = BVHTree.FromPolygons([owner.matrix_world @ v.co for v in mesh.vertices], [p.vertices[:] for p in mesh.polygons])
            owner.to_mesh_clear()

    def depth(cloud, name):
        if name in shells:
            deepest = 0.0
            for point in map(Vector, cloud):
                hit, normal, _, distance = shells[name].find_nearest(point)
                if hit is not None and (point - hit).dot(normal) < 0:
                    deepest = max(deepest, distance)
            return deepest
        if name not in boxes:
            return 0.0
        inverse, low, high = boxes[name]
        local = cloud @ inverse[:3, :3].T + inverse[:3, 3]
        return float(np.minimum(local - low, high - local).min(axis=1).max(initial=0.0))

    names = sorted(points)
    return {
        (a, b): max(depth(points[a], b), depth(points[b], a))
        for i, a in enumerate(names) for b in names[i + 1:] if frozenset((a, b)) not in JOINTS
    }


def _assert_self_clearance(scene, rig):
    """USR-01 gate: every starter Action, every frame, every pair of non-adjacent parts within 1 mm, soles on the floor."""
    _clear_nla(rig)
    def rest():  # removed strips leave their last pose and switch values behind; use the stock defaults
        for bone in rig.pose.bones:
            bone.location, bone.rotation_quaternion, bone.scale = (0, 0, 0), (1, 0, 0, 0), (1, 1, 1)
            for switch in {"IK/FK Switch", "Fancy Feet", "Fancy Wrists"} & set(bone.keys()):
                bone[switch] = 0.0
    rest()
    scene.frame_set(1)
    parts = _body_parts(rig)
    feet = [part for part in parts if part[1] in {"Foot.R", "Foot.L"}]
    rest_boxes = {}
    assert max(_clearance(rig, parts, rest_boxes).values()) < 1e-4, "The rest pose must be clear."
    floor = min(points[:, 2].min() for points in _part_points(feet).values())
    for name in STARTER_ACTIONS:
        rest()
        strip = apply_verified_action(rig, name, frame_start=1, fps=24)
        worst = {}
        for frame in range(1, int(strip.frame_end) + 1):
            scene.frame_set(frame)
            depths = _clearance(rig, parts, rest_boxes)
            if name != "Climb_Stairs":  # the climb's plants descend in rig space; its treads rise with it
                depths["Feet", "Floor"] = float(floor - min(points[:, 2].min() for points in _part_points(feet).values()))
            for pair, depth in depths.items():
                worst[pair] = max(worst.get(pair, (0.0, 0)), (depth * 1000, frame))
        over = {pair: (round(mm, 1), frame) for pair, (mm, frame) in worst.items() if mm > 1.0}
        assert not over, f"{name} clips (mm, native frame): {over}"
        action = strip.action
        rig.animation_data.nla_tracks.remove(rig.animation_data.nla_tracks[-1])
        bpy.data.actions.remove(action)
        pair, (mm, frame) = max(worst.items(), key=lambda item: item[1])
        print(f"PASS self-clearance {name}: deepest {mm:.1f} mm at frame {frame} {pair}; every pair within 1 mm")


def _signature(action):
    return {
        "props": {key: (value.to_list() if hasattr(value, "to_list") else value) for key, value in action.items()},
        "curves": {
            (curve.data_path, curve.array_index): (
                len(curve.keyframe_points), [mod.type for mod in curve.modifiers], curve.auto_smoothing,
                [(round(key.co.x, 4), round(key.co.y, 6), key.interpolation) for key in curve.keyframe_points],
            )
            for curve in action_curves(action, action.slots[0])
        },
    }


def _assert_library_rebuilds(rig):
    for action in list(bpy.data.actions):
        bpy.data.actions.remove(action)
    with TemporaryDirectory() as directory:
        built = {action.name: _signature(action) for action in build_library(rig, Path(directory) / "Animations.blend")}
    with bpy.data.libraries.load(str(STARTER_LIBRARY), link=True) as (source, target):
        target.actions = list(source.actions)
    shipped = {action.name: _signature(action) for action in target.actions}
    assert built.keys() == shipped.keys() == set(STARTER_ACTIONS)
    digests = {name: hashlib.sha256(repr(shipped[name]).encode()).hexdigest() for name in shipped}
    assert digests == SHIPPED_SHA256, f"The shipped Actions changed: {digests}"
    for name in STARTER_ACTIONS:
        assert built[name]["props"] == shipped[name]["props"], name
        assert built[name]["curves"] == shipped[name]["curves"], name
        seams = ["CYCLES"] if shipped[name]["props"]["kreelux_loop"] else []  # a one-shot (Fall_Hold) keeps its ends
        assert all(curve[1] == seams for curve in shipped[name]["curves"].values()), name
    print("PASS a scratch build reproduces the shipped library: curve paths, keys, seams and metadata")


# In-place gate (LIB-POPS): every shipped Action in place on the clean stock rig with the idle layer over it
# (so Sit_Bench's held sit is not a DEAD_HOLD), a static camera and a z=0 floor (so the foot codes are judged;
# Walk_Clean and Climb_Stairs travel, so in place they get no floor), audited for 6 cycles at 24, 30 and 60 fps.
# Round 3's story Actions go through _story_strip: Fall_Hold runs once, Skate_Glide and Crawl travel on travel_root
# as declared glides (no floor here; the story gate judges them on a floor), and lying bodies take no idle layer.
# Every fail of any code fails the gate. Round 2c's builder took the library's POSE_POPs from 71 to none; round 2d's
# took Talk_Gesture's and Sit_Bench's planted-foot drift (IK residual noise, 5-15 mm a run) to under 0.1 mm. Two
# cycles hid Turn_InPlace's drift, which grows with the run; six showed it, and round 2e took it under 0.4 mm. Two
# cycles at 30 fps also hid a POSE_POP on Counter_Handoff's Settings control bone (frame 162, as its nod starts).
# A whole fps samples every cycle at the same sub-frame alignment, which hid another on its right upper arm (local
# frame 10.7: at 23.976 fps, or at 24 with the strip 0.3 frame late). At 23.976 and 29.97 fps the samples drift
# 0.05-0.07 frame a cycle against the keys, so Counter_Handoff's 24 cycles there try every alignment. Round 2f eased
# the nod in and the hand into its turn on frame 12, and took both to none. A sweep of every alignment found Eat_Scoop's
# right elbow popping where its hold falls out near full reach (the fall key 44 is a flat minimum, so the IK target's
# velocity turns about 60 degrees within a frame); whole fps miss it, so Eat_Scoop runs x24 there too. Round 2g eased
# it out, to none.
IN_PLACE_FAILS = {}


def _assert_in_place_gate(scene, rig):
    stock = {pb.name: pb.matrix_basis.copy() for pb in rig.pose.bones}
    camera = bpy.data.objects.new("InPlaceCam", bpy.data.cameras.new("InPlaceCam"))
    camera.location, camera.rotation_euler = (0.0, -16.0, 3.0), (math.radians(90), 0.0, 0.0)
    scene.collection.objects.link(camera)
    floor = bpy.data.objects.new("InPlaceFloor", bpy.data.meshes.new("InPlaceFloor"))
    floor.data.from_pydata([(-5, -5, 0), (5, -5, 0), (5, 5, 0), (-5, 5, 0)], [], [(0, 1, 2, 3)])
    scene.camera, fps = camera, (scene.render.fps, scene.render.fps_base)
    counts = {}
    travelling = {"Walk_Clean", "Climb_Stairs", "Skate_Glide", "Crawl"}  # in place they get no floor
    runs = [(rate, 1.0, STARTER_ACTIONS, 6) for rate in (24, 30, 60)]
    runs += [(rate, 1.001, ("Counter_Handoff", "Eat_Scoop"), 24) for rate in (24, 30)]  # every sub-frame alignment, see above
    for rate, base, names, cycles in runs:
        scene.render.fps, scene.render.fps_base = rate, base
        for name in names:
            if name in travelling and floor.name in scene.collection.objects:
                scene.collection.objects.unlink(floor)
            elif name not in travelling and floor.name not in scene.collection.objects:
                scene.collection.objects.link(floor)
            for bone in rig.pose.bones:
                bone.matrix_basis = stock[bone.name]
            glides = []
            if name in STORY_ACTIONS:  # round 3: a one-shot runs once, a glide travels as in a shot
                strip, glides = _story_strip(scene, rig, name, cycles=cycles)
            else:
                strip = apply_verified_action(rig, name, frame_start=1, repeat=cycles)
            if name not in STORY_LYING:  # a lying body takes no standing idle
                apply_idle(rig, 1, int(round(strip.frame_end)))
            report = audit_motion(scene=scene, start=1, end=int(round(strip.frame_end)), allow_glides=glides)
            fails = [finding for finding in report["findings"] if finding["severity"] == "fail"]
            if fails:
                counts[(round(rate / base, 3), name)] = sorted((f["code"], f["bone"], f["frame"]) for f in fails)
            _story_rest(rig) if name in STORY_ACTIONS else _clear_nla(rig)  # a glide's travel keys go too
    scene.render.fps, scene.render.fps_base = fps
    scene.camera = None
    bpy.data.objects.remove(camera)
    bpy.data.objects.remove(floor)
    for bone in rig.pose.bones:
        bone.matrix_basis = stock[bone.name]
    assert counts == IN_PLACE_FAILS, f"In-place audit fails changed: {counts}"
    print(f"PASS in-place gate: all {len(STARTER_ACTIONS)} Actions in place, x6 at 24, 30 and 60 fps, and Counter_Handoff "
          f"and Eat_Scoop x24 at 23.976 and 29.97 fps, give {counts}")


# ---------------------------------------------------------------- round 3 story Actions (checklist A2, A3)
from build_starter_actions import FALL_TIP  # noqa: E402  (Fall_Hold's tip starts upright on FALL_TIP[0])

STORY_ACTIONS = ("Skate_Glide", "Fall_Hold", "Flail", "Cheer", "Crawl")
STORY_GLIDES = ("Skate_Glide", "Crawl")  # kreelux_glide: travel on the placement pivot at cycle_speed, declared glides
STORY_PLANTED = ("Flail", "Cheer")  # feet planted all cycle; Fall_Hold's until its tip
STORY_LYING = ("Fall_Hold", "Crawl")  # the whole body stays out of the floor at every frame
SHIPPED_SHA256.update({
    "Skate_Glide": "1d9168de6a50b4d514a1e7dbbc587da0d6acf04981a073d5b8f93337a2bd46d9",
    "Fall_Hold": "bd64fb6eb6c0ffa6fa4b08f57527b000ede315ba97b8f5a71dfdfb89337e24e5",
    "Flail": "cc8027589c058e5ffb3419cdf8d50128c2b33705c96158517a6202a92b54a69f",
    "Cheer": "297468ae6b663d941c6cf3b3199d9833f7a6c12e5766abe2f4abeec6b08046e2",
    "Crawl": "b8091c1f807502871319edf502c1b245d6eca65e0d32d0b631afb29ae376a65d",
})


def _story_rest(rig):
    """No NLA and no active Action; the rig at the origin in its stock rest pose and switch defaults."""
    animation = rig.animation_data_create()
    _clear_nla(rig)
    if animation.action is not None:
        action, animation.action = animation.action, None
        bpy.data.actions.remove(action)
    rig.location = (0.0, 0.0, 0.0)
    for bone in rig.pose.bones:
        bone.location, bone.rotation_quaternion, bone.scale = (0, 0, 0), (1, 0, 0, 0), (1, 1, 1)
        for switch in {"IK/FK Switch", "Fancy Feet", "Fancy Wrists"} & set(bone.keys()):
            bone[switch] = 0.0


def _story_floor_depth(parts):
    """Deepest evaluated body vertex below z = 0, in m (0 when the body is above the floor)."""
    return max(0.0, -min(points[:, 2].min() for points in _part_points(parts).values()))


def _story_strip(scene, rig, name, library=None, cycles=2):
    """Apply name from frame 1 on the rested rig as its metadata asks and return (strip, allow_glides).

    A loop runs cycles cycles and a one-shot (kreelux_loop False) one; a kreelux_glide Action travels on travel_root at
    cycle_speed and is declared as a glide. A gate that runs every STARTER_ACTIONS name can apply them through this.
    """
    _story_rest(rig)
    strip = apply_verified_action(rig, name, frame_start=1, library=library)
    if strip.action["kreelux_loop"]:
        _story_rest(rig)
        strip = apply_verified_action(rig, name, frame_start=1, repeat=cycles, library=library)
    end, glides = int(round(strip.frame_end)), []
    if strip.action.get("kreelux_glide"):
        fps = scene.render.fps / scene.render.fps_base
        travel_root(rig, 1, end, (0.0, 0.0, 0.0), (0.0, cycle_speed(strip) * (end - 1) / fps, 0.0))
        glides = [(1, end, rig.name)]
    return strip, glides


def _story_stage(scene):
    """A 100 m floor at z = 0 and a static camera, linked into scene; returns (floor, camera)."""
    floor = bpy.data.objects.new("Story Floor", bpy.data.meshes.new("Story Floor"))
    floor.data.from_pydata([(-50, -50, 0), (50, -50, 0), (50, 50, 0), (-50, 50, 0)], [], [(0, 1, 2, 3)])
    camera = bpy.data.objects.new("Story Camera", bpy.data.cameras.new("Story Camera"))
    camera.location, camera.rotation_euler = (0.0, -16.0, 3.0), (math.radians(90), 0.0, 0.0)
    for obj in (floor, camera):
        scene.collection.objects.link(obj)
    scene.camera = camera
    return floor, camera


def _plant_drift(scene, rig, feet, frames):
    """Per frame, the farthest an ankle or a sole vertex (lowest 1 cm) moved since frames[0], in m."""
    ankles, soles = [], []
    for frame in frames:
        ankles.append(np.array([_bone_positions(scene, rig, frame)[name] for name in ("Foot.R", "Foot.L")]))
        soles.append(np.vstack([points for _, points in sorted(_part_points(feet).items())]))
    low = soles[0][:, 2] < soles[0][:, 2].min() + 0.01
    return [max(np.linalg.norm(a - ankles[0], axis=1).max(), np.linalg.norm(s[low] - soles[0][low], axis=1).max())
            for a, s in zip(ankles, soles)]


def _assert_story_actions(scene, rig, library=None):
    """Round 3 gates on the story Actions, each applied alone from frame 1 on a floor at z = 0.

    - motion_audit at 24, 30 and 60 fps under a static camera: no finding but STATIC_CAMERA warns; Flail, Cheer and
      Fall_Hold run in place, the glides on matched travel_root at cycle_speed with allow_glides over their span;
    - plants: Flail's and Cheer's ankles and soles drift 2 mm or less at 60 fps, and Fall_Hold's until its tip;
    - Fall_Hold: the tip from the plant to flat contact (on kreelux_fall_contact) takes 12-18 frames at 60 fps, the
      hold lasts at least 1 s, and no body vertex rises over 1 mm after contact;
    - Fall_Hold and Crawl: no body vertex under -1 mm at any frame of any rate; Crawl starts from Fall_Hold's held
      pose within 1 cm.
    """
    floor, camera = _story_stage(scene)
    _story_rest(rig)
    scene.frame_set(1)
    parts = _body_parts(rig)
    feet = [part for part in parts if part[1] in {"Foot.R", "Foot.L"}]
    drift = lambda frames: _plant_drift(scene, rig, feet, frames)

    held = {}
    for fps in (24, 30, 60):
        scene.render.fps, scene.render.fps_base = fps, 1.0
        for name in STORY_ACTIONS:
            strip, glides = _story_strip(scene, rig, name, library)
            action, end = strip.action, int(round(strip.frame_end))
            one_shot = not action["kreelux_loop"]
            assert one_shot == (name == "Fall_Hold") and bool(glides) == (name in STORY_GLIDES), (name, "metadata")
            assert not glides or action["kreelux_cycle_travel_y"] > 0, name
            report = audit_motion(scene=scene, start=1, end=end, allow_glides=glides)
            bad = [f for f in report["findings"] if f["severity"] == "fail" or f["code"] == "FOOT_SINK"]
            assert not bad, (name, fps, bad[:4])
            assert set(report["summary"]["by_code"]) <= {"STATIC_CAMERA"}, (name, fps, report["summary"]["by_code"])
            note = f"warns {report['summary']['by_code']}"
            if fps == 60 and name in STORY_PLANTED:
                worst = max(drift(range(1, end + 1)))
                assert worst <= 0.002, (name, worst)
                note += f", feet drift {worst * 1000:.2f} mm"
            if name in STORY_LYING:
                deepest = 0.0
                for frame in range(1, end + 1):
                    scene.frame_set(frame)
                    deepest = max(deepest, _story_floor_depth(parts))
                assert deepest <= 0.001, (name, fps, "floor (m)", deepest)
                note += f", floor {deepest * 1000:.2f} mm"
            if fps == 60 and one_shot:
                assert action.frame_range[1] - action["kreelux_hold_start"] >= 24
                contact = round(1 + (action["kreelux_fall_contact"] - 1) * fps / 24)
                assert action["kreelux_fall_contact"] <= action["kreelux_hold_start"] and contact < end
                moved = drift(range(1, contact + 1))
                plant = next(i for i, d in enumerate(moved, 1) if d > 0.002) - 1  # the last planted frame
                assert plant >= round(1 + (FALL_TIP[0] - 1) * fps / 24), ("planted until the tip", plant)
                assert 12 <= contact - plant <= 18, ("tip frames at 60 fps", plant, contact)
                spine = []
                for frame in (contact - 1, contact):
                    scene.frame_set(frame)
                    bone = rig.evaluated_get(bpy.context.evaluated_depsgraph_get()).pose.bones["Lowertorso"]
                    spine.append(math.degrees((bone.matrix.to_3x3() @ Vector((0, 1, 0))).angle(Vector((0, 0, 1)))))
                assert spine[0] < 89.5 and abs(spine[1] - 90.0) < 0.05, ("flat contact", spine)
                scene.frame_set(contact)
                landed = np.vstack([points for _, points in sorted(_part_points(parts).items())])
                rise = 0.0
                for frame in range(contact + 1, end + 1):
                    scene.frame_set(frame)
                    now = np.vstack([points for _, points in sorted(_part_points(parts).items())])
                    rise = max(rise, float((now[:, 2] - landed[:, 2]).max()))
                assert rise <= 0.001, ("rebound (m)", rise)
                note += f", tip {contact - plant} frames, rebound {rise * 1000:.2f} mm"
            if fps == 24 and name in STORY_LYING:
                held[name] = _pose_points(scene, rig, end if one_shot else 1)
            print(f"PASS story {name} at {fps} fps: no motion_audit fails, no FOOT_SINK; {note}")
    gap = max((held["Fall_Hold"][bone][0] - held["Crawl"][bone][0]).length for bone in held["Crawl"])
    assert gap <= 0.01, ("Crawl starts off Fall_Hold's held pose (m)", gap)
    print(f"PASS Crawl starts from Fall_Hold's held pose: every bone head within {gap * 1000:.2f} mm")
    _story_rest(rig)
    for obj in (floor, camera):
        bpy.data.objects.remove(obj)
    scene.render.fps = 24


def _assert_story_chain(scene, rig):
    """One rig, one chain of ordinary apply_verified_action calls, audited at 24, 30 and 60 fps:

    rest -> Flail (blend_in 0.5 s) -> Fall_Hold (blend_in 0.5 s, started mid-cycle, 3.5 Flail cycles in) -> the lying
    pose held 1 s past Fall_Hold's end -> Crawl (travel_root at cycle_speed). allow_glides covers Crawl only and
    allow_holds the lying hold only; motion_audit warns nothing but STATIC_CAMERA (so no POSE_POP, ROT_FLIP, FOOT_SLIDE or
    FOOT_SINK anywhere else), and from rest to the tip the ankles and soles drift 2 mm or less.
    """
    floor, camera = _story_stage(scene)
    _story_rest(rig)
    scene.frame_set(1)
    parts = _body_parts(rig)
    feet = [part for part in parts if part[1] in {"Foot.R", "Foot.L"}]
    for fps in (24, 30, 60):
        scene.render.fps, scene.render.fps_base = fps, 1.0
        _story_rest(rig)
        cycle, blend = 16 * fps / 24, round(0.5 * fps)  # Flail's 16 native frames; half a second at this rate
        fall_at = 1 + round(3.5 * cycle)
        flail = apply_verified_action(rig, "Flail", frame_start=1, repeat=math.ceil((fall_at - 1 + blend) / cycle),
                                      blend_in=blend)  # the Flail runs on under the blend, so it lasts past it
        fall = apply_verified_action(rig, "Fall_Hold", frame_start=fall_at, blend_in=blend)
        hold_from = int(round(fall.frame_end))
        crawl_at = hold_from + fps  # the strip holds the lying pose; Crawl starts one second on
        crawl = apply_verified_action(rig, "Crawl", frame_start=crawl_at)
        end = int(round(crawl.frame_end))
        travel_root(rig, crawl_at, end, (0.0, 0.0, 0.0), (0.0, cycle_speed(crawl) * (end - crawl_at) / fps, 0.0))
        assert flail.frame_end < fall.frame_end and (flail.blend_in, fall.blend_in) == (0.0, 0.0), "eased blends"
        report = audit_motion(scene=scene, start=1, end=end, allow_glides=[(crawl_at, end, rig.name)],
                              allow_holds=[(hold_from + 1, crawl_at)])
        assert set(report["summary"]["by_code"]) <= {"STATIC_CAMERA"}, (fps, report["findings"][:4])
        tip = fall_at + round((FALL_TIP[0] - 1) * fps / 24)  # Fall_Hold's last planted frame
        worst = max(_plant_drift(scene, rig, feet, range(1, tip + 1)))
        assert worst <= 0.002, (fps, "plant drift (m)", worst)
        print(f"PASS story chain at {fps} fps: rest, Flail, Fall_Hold from frame {fall_at}, held lying pose, Crawl "
              f"(frames 1-{end}); warns {report['summary']['by_code']}, feet drift {worst * 1000:.2f} mm until the tip")
    _story_rest(rig)
    for obj in (floor, camera):
        bpy.data.objects.remove(obj)
    scene.render.fps = 24


def main(explicit_rig):
    _open_rig(explicit_rig)
    scene = bpy.context.scene
    rig = bpy.data.objects["Blocky Rig"]
    geometry_before = _mesh_signature(rig)
    assert len(geometry_before) > 0
    stock_pose = {bone.name: bone.matrix_basis.copy() for bone in rig.pose.bones}
    _assert_in_place_gate(scene, rig)
    with bpy.data.libraries.load(str(STARTER_LIBRARY)) as (source, target):
        assert set(source.actions) == set(STARTER_ACTIONS)
        assert not (source.objects or source.meshes or source.armatures or source.scenes or source.materials)
    for name in STARTER_ACTIONS:
        strip = apply_verified_action(rig, name, frame_start=1, fps=24)
        action = strip.action
        assert action.get("kreelux_forward_axis") == "+Y"
        start = _bone_positions(scene, rig, 1)
        end = _bone_positions(scene, rig, int(strip.frame_end))
        assert not action["kreelux_loop"] or all((start[name] - end[name]).length < 0.006 for name in start)
        after = _bone_positions(scene, rig, int(strip.frame_end) + 1)
        assert all((after[name] - end[name]).length < 1e-6 for name in end), "The strip must hold its last pose."
        assert all(curve.data_path.startswith("pose.bones[") for curve in action_curves(action, strip.action_slot))
        if name in {"Walk_Clean", "Climb_Stairs"}:
            _assert_gait(scene, rig, name, action)
        else:
            _assert_acting(scene, rig, name)
        rig.animation_data.nla_tracks.remove(rig.animation_data.nla_tracks[-1])
        bpy.data.actions.remove(action)
        print(f"PASS {name} applied to stock Blocky Rig and closed its loop")
    _story_rest(rig)  # Crawl, last above, leaves IkFeet turned face down; the walk does not key IkFeet rotation
    _assert_walk_60(scene, rig)
    _assert_walk_60(scene, rig, "Climb_Stairs")
    _assert_climb_audit(scene, rig)
    assert _raises(lambda: apply_verified_action(rig, "Walk_Clean", frame_start=10, fps=30, blend_out=4))
    strip = apply_verified_action(
        rig, "Walk_Clean", frame_start=10, fps=30, repeat=2, blend_in=4, blend_out=4, successor=True,
    )
    assert math.isclose(strip.frame_end, 70.0)
    assert strip.blend_in == strip.blend_out == 4
    assert strip.blend_type == "REPLACE" and strip.extrapolation == "HOLD_FORWARD"
    assert _raises(lambda: apply_verified_action(rig, "Talk_Gesture", frame_start=1, fps=30, extrapolation="HOLD"))
    # A held strip ending at 52 would cover the walk's 52-70 on the shared body channels.
    assert _raises(lambda: apply_verified_action(rig, "Talk_Gesture", frame_start=20, fps=12))
    assert apply_verified_action(rig, "Talk_Gesture", frame_start=20, fps=12, extrapolation="NOTHING").extrapolation == "NOTHING"
    for track in rig.animation_data.nla_tracks:
        track.mute = True  # muted tracks and stashes never evaluate, so they never block a held strip
    assert apply_verified_action(rig, "Talk_Gesture", frame_start=20, fps=12).extrapolation == "HOLD_FORWARD"
    assert _mesh_signature(rig) == geometry_before
    _assert_facing(scene, rig)
    print("PASS 30 fps NLA retiming/blending, held extrapolation, unchanged meshes, and shortest-path +Y facing")
    _assert_applier_seams(rig)
    _assert_object_travel_refused(rig)
    _assert_optional_fancy_feet(rig)
    _assert_idle(scene, rig)
    _assert_story_actions(scene, rig)
    _assert_story_chain(scene, rig)
    _assert_self_clearance(scene, rig)
    # The rebuild's legs pass solves the IK on the posed rig, so start it from the stock pose: Crawl, the last
    # Action above, leaves channels the older Actions never key (IkFeet turned face down).
    _story_rest(rig)
    for bone in rig.pose.bones:
        bone.matrix_basis = stock_pose[bone.name]
    _assert_library_rebuilds(rig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rig", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    main(args.rig)

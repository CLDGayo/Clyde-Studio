"""Blender regression for motion_helpers on a tiny procedural fixture, then the stock Blocky rig.

/Applications/Blender.app/Contents/MacOS/Blender -t 2 -b --factory-startup --python-exit-code 1 \
    --python tests/test_motion_helpers.py -- --rig /path/to/Starter_Blocky_Rig.blend
Without --rig, the IK test extracts the rig from the user's Roblox Starter Rigs v1.2 archive.
"""

import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import bpy
from mathutils import Euler, Matrix, Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from apply_verified_action import IK_MARK, action_curves, apply_idle
from motion_helpers import (
    IK_FLIP_CONE_DEG, IK_SWITCH, attach_prop, cycle_speed, key_rotation, key_yaw, match_ik_to_fk, pin_bone_world,
    place_ik_target, release_prop, support_height, travel_root, unwrap_rotation_keys,
)


def _keys(obj, path):
    animation = obj.animation_data
    curves = [c for c in action_curves(animation.action, animation.action_slot) if c.data_path == path]
    return sorted(curves, key=lambda c: c.array_index)


def _empty(name, mode="XYZ"):
    obj = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(obj)
    obj.rotation_mode = mode
    return obj


def _box(name, location, size):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=location)
    obj = bpy.context.object
    obj.name, obj.scale = name, size
    return obj


def _rig():
    bpy.ops.object.armature_add(location=(0, 0, 0))
    rig = bpy.context.object
    bpy.ops.object.mode_set(mode="EDIT")
    bones = rig.data.edit_bones
    bones[0].name = "Hips"
    for name, head, tail in (("Foot", (0.2, 0, 0.1), (0.2, 0.2, 0.1)), ("Hand", (0.4, 0, 1), (0.4, 0.2, 1))):
        bone = bones.new(name)
        bone.head, bone.tail, bone.parent = head, tail, bones["Hips"]
    bpy.ops.object.mode_set(mode="OBJECT")
    hips = rig.pose.bones["Hips"]
    for frame, x in ((1, 0.0), (30, 1.5)):
        hips.location = (x, 0.3 * x, 0.0)
        hips.rotation_quaternion = Quaternion((0, 0, 1), 0.4 * x)
        hips.keyframe_insert("location", frame=frame)
        hips.keyframe_insert("rotation_quaternion", frame=frame)
    return rig


def test_rotation_keys():
    root = _empty("Euler root")
    key_rotation(root, 1, Euler((0, 0, math.radians(179))), group="Kreelux facing")
    stored = key_rotation(root, 10, Matrix.Rotation(math.radians(-179), 4, "Z"))
    assert math.isclose(math.degrees(stored.z), 181.0, abs_tol=1e-3), stored
    assert math.isclose(math.degrees(key_yaw(root, 20, -170).z), 190.0, abs_tol=1e-3)
    assert all(k.interpolation == "BEZIER" and k.handle_left_type == k.handle_right_type == "AUTO_CLAMPED"
               for c in _keys(root, "rotation_euler") for k in c.keyframe_points)
    bpy.context.scene.frame_set(5)
    assert 179 < math.degrees(root.rotation_euler.z) < 181

    rig = _rig()
    hand = rig.pose.bones["Hand"]
    turn = Quaternion((0, 0, 1), math.radians(170))
    key_rotation(hand, 1, turn)
    stored = key_rotation(hand, 10, Quaternion((0, 0, 1), math.radians(-170)))
    assert stored.dot(turn) > 0, stored
    assert key_yaw(hand, 20, 200).dot(stored) > 0

    raw = _empty("Raw keys")
    for frame, degrees in ((1, 170), (10, -170), (20, 170)):
        raw.rotation_euler.z = math.radians(degrees)
        raw.keyframe_insert("rotation_euler", frame=frame)
    assert unwrap_rotation_keys(raw) == 1
    assert [round(math.degrees(k.co.y)) for k in _keys(raw, "rotation_euler")[2].keyframe_points] == [170, 190, 170]
    flip = _empty("Raw quaternion", "QUATERNION")
    for frame, q in ((1, turn), (10, Quaternion((0, 0, 1), math.radians(-170))), (20, turn)):
        flip.rotation_quaternion = q
        flip.keyframe_insert("rotation_quaternion", frame=frame)
    assert unwrap_rotation_keys(flip) == 1 and unwrap_rotation_keys(flip) == 0
    print("PASS continuity-safe Euler, quaternion, yaw and unwrap")


def test_support_height():
    floor = _box("Floor", (0, 0, -0.5), (10, 10, 1))
    step = _box("Step", (3, 0, 0.15), (1, 2, 0.3))
    assert math.isclose(support_height((0, 0), [floor, step], from_z=2), 0.0, abs_tol=1e-6)
    assert math.isclose(support_height((3, 0.5), [floor, step], from_z=2), 0.3, abs_tol=1e-6)
    try:
        support_height((30, 0), [floor, step], from_z=2)
    except ValueError:
        pass
    else:
        raise AssertionError("A missing support must raise.")
    print("PASS support raycast")


def test_pin_and_custody():
    scene = bpy.context.scene
    rig = bpy.data.objects["Armature"]
    animation = rig.animation_data
    pose, slot = animation.action, animation.action_slot
    animation.action = None
    for frame, y in ((1, 0.0), (30, 0.8)):  # the foot is NLA-driven, as under a library cycle
        rig.pose.bones["Foot"].location.y = y
        rig.pose.bones["Foot"].keyframe_insert("location", frame=frame)
    stride = animation.action
    animation.action, animation.action_slot = pose, slot
    animation.nla_tracks.new().strips.new("Stride", 1, stride)
    for frame, x in ((1, 0.0), (30, -2.0)):  # and the rig object travels
        rig.location.x = x
        rig.keyframe_insert("location", frame=frame)
    foot = lambda frame: (scene.frame_set(frame), (rig.matrix_world @ rig.pose.bones["Foot"].head).copy())[1]
    outside = {frame: foot(frame) for frame in (1, 3, 19, 25, 30)}
    anchor = foot(4)
    assert pin_bone_world(rig, "Foot", 4, 18) < 0.0005
    assert all((foot(frame) - anchor).length < 0.0005 for frame in (4, 11, 18))
    assert all((foot(frame) - point).length < 1e-6 for frame, point in outside.items()), "The pin ends at its range."

    prop = _box("Spoon", (1, -1, 0.5), (0.1, 0.1, 0.1))
    tub = _box("Tub", (2, 2, 0.2), (0.4, 0.4, 0.4))
    for frame, z in ((1, 0.2), (25, 0.2), (30, 1.0)):
        tub.location.z = z
        tub.keyframe_insert("location", frame=frame)
    assert attach_prop(prop, rig, "Hand", 8) < 0.002
    hand = lambda: rig.matrix_world @ rig.pose.bones["Hand"].matrix
    scene.frame_set(9)
    held = hand().inverted() @ prop.matrix_world
    scene.frame_set(16)
    assert ((hand().inverted() @ prop.matrix_world).translation - held.translation).length < 1e-5
    assert release_prop(prop, 20, support=tub) < 0.002
    scene.frame_set(22)
    rest, base = prop.matrix_world.translation.copy(), tub.matrix_world.translation.copy()
    scene.frame_set(30)
    lift = tub.matrix_world.translation - base
    assert lift.z > 0.5 and (prop.matrix_world.translation - rest - lift).length < 1e-5, "The support carries the prop."
    for frame in (5, 12, 26):
        scene.frame_set(frame)
        assert sum(c.influence for c in prop.constraints) <= 1.0
    loose = _box("Coin", (0, -2, 0.5), (0.1, 0.1, 0.1))
    attach_prop(loose, rig, "Hand", 3)
    assert release_prop(loose, 12) < 0.002
    scene.frame_set(12)
    dropped = loose.matrix_world.translation.copy()
    scene.frame_set(28)
    assert (loose.matrix_world.translation - dropped).length < 1e-5, "A world release stays put."
    print("PASS world pin and custody hand-offs")


def test_travel_and_speed():
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = 60, 1.0
    root = _empty("Travel root")
    speed = travel_root(root, 1, 121, (0, 0, 0), (0, 3, 0))
    assert math.isclose(speed, 1.5, rel_tol=1e-6)
    scene.frame_set(31)
    assert math.isclose(root.location.y, 0.75, abs_tol=1e-6)
    eased = _empty("Eased root")
    speed = travel_root(eased, 1, 121, (0, 0, 0), (0, 3, 0), ease_frames=20)
    curve = _keys(eased, "location")[1]
    step = [curve.evaluate(f + 1) - curve.evaluate(f) for f in range(1, 121)]
    assert abs(step[0]) < 0.1 * step[60] and abs(step[-1]) < 0.1 * step[60]
    assert max(step) - min(step[20:100]) < 1e-6 and max(abs(b - a) for a, b in zip(step, step[1:])) < 0.06 * step[60]
    assert math.isclose(curve.evaluate(121), 3.0) and math.isclose(speed, step[60] * 60, rel_tol=1e-4)

    owner = _empty("Cycle owner")
    for frame in (1, 25):
        owner.keyframe_insert("location", frame=frame)
    action = owner.animation_data.action
    action["kreelux_cycle_travel_y"], action["kreelux_native_fps"] = 1.5, 24
    assert math.isclose(cycle_speed(action), 1.5) and math.isclose(cycle_speed(action, rig_scale=2.0), 3.0)
    strip = owner.animation_data.nla_tracks.new().strips.new("Cycle", 1, action)
    strip.scale = 2.5
    assert math.isclose(cycle_speed(strip), 1.5)
    del action["kreelux_cycle_travel_y"]
    try:
        cycle_speed(action)
    except ValueError:
        pass
    else:
        raise AssertionError("A cycle without travel metadata must raise.")
    print("PASS constant-speed travel, eased ends and cycle speed")


def _stock_rig(explicit):
    """Open the stock rig (or --rig, e.g. Clyde's) and strip its animation, keeping its drivers."""
    if explicit:
        bpy.ops.wm.open_mainfile(filepath=explicit)
    else:
        archive = Path.home() / "Downloads" / "Content" / "Roblox Starter Rigs v1.2.zip"
        with TemporaryDirectory() as directory, ZipFile(archive) as source:
            bpy.ops.wm.open_mainfile(filepath=source.extract("Roblox Starter Rigs/Rigs/Starter_Blocky_Rig.blend", directory))
    rig = next(o for o in bpy.data.objects if o.type == "ARMATURE" and "Arm Settings.R" in o.pose.bones)
    animation = rig.animation_data
    animation.action = None
    for track in list(animation.nla_tracks):
        animation.nla_tracks.remove(track)
    for bone in rig.pose.bones:
        bone.location, bone.rotation_quaternion, bone.scale = (0, 0, 0), (1, 0, 0, 0), (1, 1, 1)
        if IK_SWITCH in bone:
            bone[IK_SWITCH] = 0.0
    rig.location, rig.rotation_euler, rig.scale = (2, -1, 0), (0, 0, math.radians(30)), (0.3, 0.3, 0.3)
    bpy.context.scene.render.fps = 30
    return rig


def _key_switch(rig, limb, frames_values):
    part, _, side = limb.partition(".")
    settings = rig.pose.bones[f"{part} Settings.{side}"]
    for frame, value in frames_values:
        settings[IK_SWITCH] = value
        settings.keyframe_insert(f'["{IK_SWITCH}"]', frame=frame)
    for curve in action_curves(rig.animation_data.action, rig.animation_data.action_slot):
        if curve.data_path.endswith(f'["{IK_SWITCH}"]'):
            for key in curve.keyframe_points:
                key.interpolation = "CONSTANT"


def _end_points(rig, bone, frame):
    bpy.context.scene.frame_set(frame)
    pose = rig.pose.bones[bone]
    matrix = rig.matrix_world @ pose.matrix
    return [matrix @ Vector(p) for p in ((0, 0, 0), (0, pose.length, 0), (pose.length, 0, 0))]


def _refused(words, call, *args, **kwargs):
    try:
        call(*args, **kwargs)
    except ValueError as error:
        assert words in str(error), error
    else:
        raise AssertionError(f"{call.__name__} must refuse ({words}).")


def _limb_points(rig, frames, bones=("Hand.R", "Lowerarm.R")):
    """World heads of bones on each frame."""
    points = {}
    for frame in frames:
        bpy.context.scene.frame_set(frame)
        points[frame] = [rig.matrix_world @ rig.pose.bones[bone].head for bone in bones]
    return points


def test_ik_match(explicit_rig):
    rig = _stock_rig(explicit_rig)
    fk_poses = {  # an FK pose moving through the switch on frame 10, with upper-bone twist
        "Leg.L": ("Upperleg.L", "Lowerleg.L", "Foot.L", Euler((0.6, 0.2, 0)), Euler((-0.3, 0, 0)), Euler((-1.0, 0, 0))),
        "Arm.R": ("Upperarm.R", "Lowerarm.R", "Hand.R", Euler((-0.9, 0.35, 0.3)), Euler((0.4, 0, 0)), Euler((1.1, 0, 0))),
        "Arm.L": ("Upperarm.L", "Lowerarm.L", "Hand.L", Euler((-0.2, -0.3, -0.5)), Euler((0.9, 0, 0)), Euler((0.3, 0, 0))),
    }
    for limb, (upper, lower, end, twist, bend_start, bend_end) in fk_poses.items():
        for frame, bend in ((1, bend_start), (20, bend_end)):
            rig.pose.bones[upper].rotation_quaternion = twist.to_quaternion()
            rig.pose.bones[lower].rotation_quaternion = bend.to_quaternion()
            for name in (upper, lower):
                rig.pose.bones[name].keyframe_insert("rotation_quaternion", frame=frame)
        fk, before = _end_points(rig, end, 10), _end_points(rig, end, 9)
        _key_switch(rig, limb, ((9, 0.0), (10, 1.0)))
        popped = max((a - b).length for a, b in zip(_end_points(rig, end, 10), fk))
        assert popped > 0.02, (limb, "the unmatched switch must pop", popped)
        gap = match_ik_to_fk(rig, limb, 10)
        landed = max((a - b).length for a, b in zip(_end_points(rig, end, 10), fk))
        assert gap < 0.002 and landed < 0.002, (limb, gap, landed)
        driver = next(d for d in rig.animation_data.drivers if lower in d.data_path and d.data_path.endswith("influence"))
        held = max((a - b).length for a, b in zip(_end_points(rig, end, 9), before))
        assert not driver.mute and held < 1e-6, (limb, "the switch driver works again after matching", held)
        assert bool(rig.get(IK_MARK)) == (limb != "Leg.L"), "only arm matches mark the rig: the idle leaves the legs"
        print(f"PASS {limb} IK/FK switch: {popped * 100:.1f} cm unmatched, {landed * 1000:.3f} mm matched")
    keyed = {c.data_path for c in action_curves(rig.animation_data.action, rig.animation_data.action_slot)}
    assert 'pose.bones["IkFeet.L"].location' in keyed and 'pose.bones["IkFoot.L"].location' not in keyed, \
        "A leg moves the IkFeet control the library keys, not the roll chain's IkFoot."
    assert list(rig[IK_MARK]) == [10.0], "match_ik_to_fk marks the arm frame it keys."
    _refused("Add the idle first", apply_idle, rig, 1, 60)  # IDLE-ORDER: the idle goes on before the matches
    apply_idle(rig, 100, 160)  # a span without the IK frame is fine
    for track in list(rig.animation_data.nla_tracks):
        rig.animation_data.nla_tracks.remove(track)

    driver = next(d for d in rig.animation_data.drivers if "Lowerleg.R" in d.data_path)
    driver.mute = True  # a user's own muted driver stays muted
    knee = rig.pose.bones["Lowerleg.R"]
    knee.lock_ik_x = knee.lock_ik_y = knee.lock_ik_z = True  # so the IK cannot bend the FK knee
    knee.rotation_quaternion = Euler((-0.8, 0, 0)).to_quaternion()
    knee.keyframe_insert("rotation_quaternion", frame=1)
    _key_switch(rig, "Leg.R", ((9, 0.0), (10, 1.0)))
    _refused("still moves", match_ik_to_fk, rig, "Leg.R", 10)
    assert driver.mute, "match_ik_to_fk restores the driver's own mute state."
    print("PASS match_ik_to_fk refuses an FK pose the IK cannot reach and restores the driver")


def test_ik_sections(explicit_rig):
    rig = _stock_rig(explicit_rig)
    bones = rig.pose.bones
    control = bones["IkArm.R"]
    for frame, x in ((1, 0.0), (20, 0.4), (100, -0.3), (125, 0.2)):  # IK animation around the matched sections
        control.location = (x, -0.5, x)
        control.keyframe_insert("location", frame=frame)
    for frame, bend in ((30, 0.4), (60, 1.1)):
        bones["Upperarm.R"].rotation_quaternion = Euler((-0.9, 0.35, 0.3)).to_quaternion()
        bones["Lowerarm.R"].rotation_quaternion = Euler((bend, 0, 0)).to_quaternion()
        for name in ("Upperarm.R", "Lowerarm.R"):
            bones[name].keyframe_insert("rotation_quaternion", frame=frame)
    fk = {frame: _end_points(rig, "Hand.R", frame) for frame in (50, 90)}
    _key_switch(rig, "Arm.R", ((1, 1.0), (30, 0.0), (50, 1.0), (70, 0.0), (90, 1.0)))
    camera = bpy.data.objects.new("Cut camera", bpy.data.cameras.new("Cut camera"))
    bpy.context.scene.collection.objects.link(camera)
    bpy.context.scene.timeline_markers.new("C02", frame=105).camera = camera  # the second section ends at a cut
    before, sections = _limb_points(rig, range(1, 131)), []
    for frame, end in ((50, 70), (90, 105)):
        gap = match_ik_to_fk(rig, "Arm.R", frame)
        assert gap < 0.002 and max((a - b).length for a, b in zip(_end_points(rig, "Hand.R", frame), fk[frame])) < 0.002
        sections.append(range(frame, end))
        outside = [f for f in range(1, 131) if not any(f in section for section in sections)]
        after = _limb_points(rig, outside)
        moved = max((a - b).length for f in outside for a, b in zip(before[f], after[f]))
        assert moved < 1e-5, f"Frames outside the matched IK sections {sections} moved {moved * 1000:.3f} mm."
    held = _limb_points(rig, (50, 69))
    assert max((a - b).length for a, b in zip(held[50], held[69])) < 1e-5, "An unkeyed section holds the match."

    strip_action = bpy.data.actions.new("Library reach")  # a library clip that drives IkArm.L from the NLA
    slot = strip_action.slots.new(id_type="OBJECT", name=rig.name)
    curve = strip_action.layers.new("Clip").strips.new(type="KEYFRAME").channelbag(slot, ensure=True).fcurves.new(
        'pose.bones["IkArm.L"].location', index=0)
    curve.keyframe_points.insert(1, 0.0)
    curve.keyframe_points.insert(40, 0.5)
    strip = rig.animation_data.nla_tracks.new().strips.new("Library reach", 1, strip_action)
    strip.action_slot = slot
    _key_switch(rig, "Arm.L", ((1, 0.0), (20, 1.0)))
    _refused("NLA strip", match_ik_to_fk, rig, "Arm.L", 20)
    _refused("NLA strip", place_ik_target, rig, "Arm.L", rig.matrix_world @ bones["IkArm.L"].head, 20)
    print(f"PASS matched IK section: {gap * 1000:.3f} mm at the switch, other frames within {moved * 1000:.4f} mm; "
          "NLA-driven controls are refused")


def _aim(rig, theta, r, side=1.0):
    """World point r chains from the right shoulder at theta degrees from the riding ArmPole.R line."""
    world, bones = rig.matrix_world, rig.pose.bones
    shoulder = world @ bones["Upperarm.R"].head
    chain = 0.3 * (bones["Upperarm.R"].bone.length + bones["Lowerarm.R"].bone.length)
    offset = world.to_3x3() @ (bones["ArmPole.R"].head - bones["IkArm.R"].head)
    forward = _perp(world.to_3x3() @ Vector((0, -1, 0)), offset).normalized()
    low, high = 0.0, math.pi  # the pole rides with the target, so solve the target's angle from the offset
    for _ in range(60):
        alpha = (low + high) / 2
        got = math.degrees(math.atan2(offset.length * math.sin(alpha), r * chain + offset.length * math.cos(alpha)))
        low, high = (alpha, high) if got < theta else (low, alpha)
    return shoulder + r * chain * (math.cos(alpha) * offset.normalized() + side * math.sin(alpha) * forward)


def _perp(vector, axis):
    return vector - vector.project(axis)


def test_place_ik_target(explicit_rig):
    rig = _stock_rig(explicit_rig)
    scene = bpy.context.scene
    _key_switch(rig, "Arm.R", ((1, 1.0),))
    scene.frame_set(30)
    shoulder = rig.matrix_world @ rig.pose.bones["Upperarm.R"].head
    chain = 0.3 * (rig.pose.bones["Upperarm.R"].bone.length + rig.pose.bones["Lowerarm.R"].bone.length)
    turn = rig.matrix_world.to_3x3().normalized()
    forward = turn @ Vector((0, -1, -1)).normalized()
    _refused("beyond 30%", place_ik_target, rig, "Arm.R", shoulder + forward * 0.2 * chain, 30)
    assert not rig.get(IK_MARK), "A refused placement marks nothing."
    placed = place_ik_target(rig, "Arm.R", shoulder + forward * 3 * chain, 30)
    assert math.isclose((placed - shoulder).length, 0.95 * chain, rel_tol=1e-5), (placed - shoulder).length / chain
    scene.frame_set(30)
    hand = rig.matrix_world @ rig.pose.bones["Lowerarm.R"].tail
    assert (hand - placed).length < 1e-3, "The IK hand reaches the clamped target."
    assert rig.get(IK_MARK), "place_ik_target marks the rig it keys."
    _refused("Add the idle first", apply_idle, rig, 1, 60)
    keys = lambda: sum(len(c.keyframe_points) for c in action_curves(rig.animation_data.action, rig.animation_data.action_slot))
    before = keys()
    assert IK_FLIP_CONE_DEG == 12.0, "the cone measured on the stock rig (R2-C coneprobe)"
    for words, point in (("within", _aim(rig, 8, 0.6)),  # near side of the pole line
                         ("within", _aim(rig, 175, 0.6)),  # far side, as One Scoop 803 and 6956
                         ("beyond 30%", shoulder + forward * 0.2 * chain),
                         ("passes", shoulder + turn @ Vector((0, 1, 1)).normalized() * 0.8 * chain)):  # through the shoulder
        _refused(words, place_ik_target, rig, "Arm.R", point, 40)
    assert keys() == before, "A refused placement keys nothing."
    up = turn @ Vector((0, -0.7, 1)).normalized()  # a 95 degree forward raise at 0.9 chain, as a smooth gesture
    place_ik_target(rig, "Arm.R", shoulder + up * 0.9 * chain, 45)
    place_ik_target(rig, "Arm.R", _aim(rig, 40, 0.6), 60)
    place_ik_target(rig, "Arm.R", _aim(rig, 15, 0.6), 70)  # just outside the cone
    _refused("crosses", place_ik_target, rig, "Arm.R", _aim(rig, 20, 0.6, -1.0), 80)  # straight across the pole line
    print("PASS place_ik_target clamps reach, refuses the two-sided pole cone, the shoulder and pole-line "
          "crossings, and accepts a forward raise")


if __name__ == "__main__":
    bpy.ops.wm.read_factory_settings(use_empty=True)
    test_rotation_keys()
    test_support_height()
    test_pin_and_custody()
    test_travel_and_speed()
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    explicit = args[args.index("--rig") + 1] if "--rig" in args else None
    test_ik_match(explicit)
    test_ik_sections(explicit)
    test_place_ik_target(explicit)

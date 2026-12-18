"""Continuity-safe keying, contact pinning, prop custody and cycle travel for Blender 5.2."""

import math
from pathlib import Path
import sys

import bpy
from mathutils import Euler, Matrix, Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from apply_verified_action import IK_MARK, action_curves


PIN_TOLERANCE = 0.0005
CUSTODY_TOLERANCE = 0.002


def _owner_curves(owner, prop):
    """Return (id, data_path, curves) for an Object or PoseBone property."""
    if isinstance(owner, bpy.types.PoseBone):
        target = owner.id_data
        path = f'pose.bones["{bpy.utils.escape_identifier(owner.name)}"].{prop}'
    else:
        target, path = owner, prop
    animation = target.animation_data
    if animation is None or animation.action is None:
        return target, path, []
    curves = [c for c in action_curves(animation.action, animation.action_slot) if c.data_path == path]
    return target, path, sorted(curves, key=lambda c: c.array_index)


def _smooth_keys(curves, first, last=None):
    """Make the keys from first to last (inclusive) BEZIER with AUTO_CLAMPED handles."""
    last = first if last is None else last
    for curve in curves:
        for key in curve.keyframe_points:
            if first - 1e-6 <= key.co.x <= last + 1e-6:
                key.interpolation = "BEZIER"
                key.handle_left_type = key.handle_right_type = "AUTO_CLAMPED"
        curve.update()


def _rotation_path(owner):
    mode = owner.rotation_mode
    if mode == "AXIS_ANGLE":
        raise ValueError(f"Switch {owner.name!r} to an Euler or Quaternion rotation mode before keying it.")
    return "rotation_quaternion" if mode == "QUATERNION" else "rotation_euler"


def _previous_key_frame(curves, frame):
    earlier = [key.co.x for curve in curves for key in curve.keyframe_points if key.co.x < frame - 1e-6]
    return max(earlier) if earlier else None


def _previous_key_value(owner, path, frame):
    _, _, curves = _owner_curves(owner, path)
    at = _previous_key_frame(curves, frame)
    if at is None:
        return None
    return [curve.evaluate(at) for curve in curves] if len(curves) == len(getattr(owner, path)) else None


def key_rotation(owner, frame, rotation, *, group=None):
    """Key an Object or PoseBone rotation continuous with its previous key; return the keyed value."""
    path = _rotation_path(owner)
    if isinstance(rotation, Matrix):
        rotation = rotation.to_quaternion()
    previous = _previous_key_value(owner, path, frame)
    if path == "rotation_quaternion":
        value = rotation.to_quaternion() if isinstance(rotation, Euler) else Quaternion(rotation)
        value.normalize()
        reference = Quaternion(previous) if previous else owner.rotation_quaternion
        if value.dot(reference) < 0:
            value.negate()
    else:
        order = owner.rotation_mode
        if isinstance(rotation, Quaternion):
            value = rotation.to_euler(order)
        else:
            value = Euler(rotation, order) if not isinstance(rotation, Euler) else rotation.copy()
            if value.order != order:
                value = value.to_quaternion().to_euler(order)
        value.make_compatible(Euler(previous, order) if previous else owner.rotation_euler)
    setattr(owner, path, value)
    owner.keyframe_insert(data_path=path, frame=frame, **({"group": group} if group else {}))
    _smooth_keys(_owner_curves(owner, path)[2], frame)
    return value.copy()


def key_yaw(owner, frame, degrees):
    """Key local Z yaw in degrees, unwrapped to the turn nearest the previous key."""
    path = _rotation_path(owner)
    current = owner.rotation_euler.copy() if path == "rotation_euler" else owner.rotation_quaternion.to_euler("XYZ")
    current.z = math.radians(degrees)
    return key_rotation(owner, frame, current)


def unwrap_rotation_keys(owner):
    """Repair Euler key jumps over 180 degrees and quaternion sign flips in place; return the count."""
    _, _, curves = _owner_curves(owner, _rotation_path(owner))
    repaired = 0
    if owner.rotation_mode == "QUATERNION":
        if len(curves) != 4 or len({len(c.keyframe_points) for c in curves}) != 1:
            raise ValueError(f"Key all four quaternion channels of {owner.name!r} on the same frames first.")
        keys = list(zip(*(c.keyframe_points for c in curves)))
        for before, after in zip(keys, keys[1:]):
            if sum(a.co.y * b.co.y for a, b in zip(before, after)) < 0:
                for key in after:
                    key.co.y, key.handle_left.y, key.handle_right.y = -key.co.y, -key.handle_left.y, -key.handle_right.y
                repaired += 1
    else:
        for curve in curves:
            points = curve.keyframe_points
            for before, after in zip(points, points[1:]):
                shift = math.tau * round((before.co.y - after.co.y) / math.tau)
                if abs(after.co.y - before.co.y) > math.pi and shift:
                    after.co.y += shift
                    after.handle_left.y += shift
                    after.handle_right.y += shift
                    repaired += 1
    for curve in curves:
        curve.update()
    return repaired


def support_height(xy, supports, *, from_z):
    """Return the highest world Z of the evaluated supports straight below (x, y, from_z)."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    origin = Vector((xy[0], xy[1], from_z))
    hits = []
    for obj in getattr(supports, "all_objects", supports):
        if obj.type != "MESH":
            continue
        inverse = obj.matrix_world.inverted()
        direction = (inverse.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
        found, location, _, _ = obj.evaluated_get(depsgraph).ray_cast(inverse @ origin, direction)
        if found:
            hits.append((obj.matrix_world @ location).z)
    if not hits:
        raise ValueError(f"No support mesh lies below {tuple(xy)} from Z {from_z}. Add the floor or tread.")
    return max(hits)


def _bone_head(rig, bone):
    return rig.matrix_world @ rig.pose.bones[bone].head


def pin_bone_world(rig, bone, frame_start, frame_end, *, point=None):
    """Hold a bone's head at one world point from frame_start to frame_end; return the max residual.

    The per-frame location keys go into their own Action on a new top NLA track whose
    REPLACE strip spans only the range with extrapolation NOTHING, so the bone's NLA
    and active-Action motion outside the range is untouched. Pin after applying the
    Actions it overrides; a later held strip on top would cover the pin.
    """
    if type(frame_start) is not int or type(frame_end) is not int or frame_end <= frame_start:
        raise ValueError("Pin over integer frames with frame_end after frame_start.")
    scene = bpy.context.scene
    pose_bone = rig.pose.bones[bone]
    _, path, owned = _owner_curves(pose_bone, "location")
    if owned:
        raise ValueError(f"The active Action keys {bone!r} location; stash it in NLA before pinning.")
    scene.frame_set(frame_start)
    point = _bone_head(rig, bone).copy() if point is None else Vector(point)
    values = []
    for frame in range(frame_start, frame_end + 1):
        scene.frame_set(frame)  # the rig object may travel, so re-solve the local point every frame
        matrix = pose_bone.matrix.copy()
        matrix.translation = rig.matrix_world.inverted() @ point
        pose_bone.matrix = matrix
        values.append(pose_bone.location.copy())
    action = bpy.data.actions.new(f"Kreelux pin | {bone} | {frame_start}-{frame_end}")
    slot = action.slots.new(id_type="OBJECT", name=rig.name)
    bag = action.layers.new("Pin").strips.new(type="KEYFRAME").channelbag(slot, ensure=True)
    for index in range(3):
        curve = bag.fcurves.new(path, index=index, group_name=bone)
        for frame, value in enumerate(values, frame_start):
            curve.keyframe_points.insert(frame, value[index])
    _smooth_keys(bag.fcurves, frame_start, frame_end)
    track = rig.animation_data_create().nla_tracks.new()
    track.name = action.name
    strip = track.strips.new(action.name, frame_start, action)
    strip.action_slot = slot
    strip.blend_type, strip.extrapolation = "REPLACE", "NOTHING"
    residual = 0.0
    for frame in range(frame_start, frame_end + 1):
        scene.frame_set(frame)
        residual = max(residual, (_bone_head(rig, bone) - point).length)
    if residual >= PIN_TOLERANCE:
        rig.animation_data.nla_tracks.remove(track)
        bpy.data.actions.remove(action)
        raise ValueError(f"{bone!r} drifts {residual * 1000:.2f} mm from its pin; check its constraints and parents.")
    return residual


def _custody(prop):
    return [c for c in prop.constraints if c.type == "CHILD_OF" and c.name.startswith("Kreelux custody")]


def _basis_world(prop):
    if prop.parent is None:
        return prop.matrix_basis.copy()
    return prop.parent.matrix_world @ prop.matrix_parent_inverse @ prop.matrix_basis


def _switch_custody(prop, frame, owner):
    """Hand the prop to one owner at frame, keeping its world matrix from frame - 1."""
    scene = bpy.context.scene
    scene.frame_set(frame - 1)
    before = prop.matrix_world.copy()
    for constraint in _custody(prop):
        constraint.keyframe_insert("influence", frame=frame - 1)
        constraint.influence = 0.0
        constraint.keyframe_insert("influence", frame=frame)
    if owner is not None:  # created at influence 0, so `before` ignores it
        owner.keyframe_insert("influence", frame=frame - 1)
        scene.frame_set(frame)
        target = owner.target.matrix_world
        if owner.subtarget:
            target = target @ owner.target.pose.bones[owner.subtarget].matrix
        owner.inverse_matrix = target.inverted() @ before @ _basis_world(prop).inverted()
        owner.influence = 1.0
        owner.keyframe_insert("influence", frame=frame)
    else:  # world custody: the prop's own transform takes over, held from frame - 1
        paths = ("location", _rotation_path(prop), "scale")
        previous = getattr(prop, paths[1]).copy()
        for path in paths:
            prop.keyframe_insert(path, frame=frame - 1)
        scene.frame_set(frame)
        parent = Matrix.Identity(4) if prop.parent is None else prop.parent.matrix_world @ prop.matrix_parent_inverse
        prop.matrix_basis = parent.inverted() @ before
        if paths[1] == "rotation_euler":
            prop.rotation_euler.make_compatible(previous)
        elif prop.rotation_quaternion.dot(previous) < 0:
            prop.rotation_quaternion.negate()
        for path in paths:
            prop.keyframe_insert(path, frame=frame)
    for curve in action_curves(prop.animation_data.action, prop.animation_data.action_slot):
        if curve.data_path.startswith('constraints["Kreelux custody'):
            keys = curve.keyframe_points
        else:  # world release holds the old transform until the switch frame
            keys = [k for k in curve.keyframe_points if owner is None and abs(k.co.x - (frame - 1)) < 1e-6]
        for key in keys:
            key.interpolation = "CONSTANT"
        curve.update()
    scene.frame_set(frame - 1)
    start = prop.matrix_world.translation.copy()
    scene.frame_set(frame)
    jump = (prop.matrix_world.translation - start).length
    if jump >= CUSTODY_TOLERANCE:
        raise ValueError(f"{prop.name!r} jumps {jump * 1000:.1f} mm at custody frame {frame}; check its owners.")
    return jump


def attach_prop(prop, rig, bone, frame):
    """Give a prop to a rig bone from frame on with a world-preserving Child Of; return the jump in m."""
    owner = prop.constraints.new("CHILD_OF")
    owner.name = f"Kreelux custody | {rig.name}:{bone} | {frame}"
    owner.target, owner.subtarget = rig, bone
    owner.set_inverse_pending, owner.influence = False, 0.0
    return _switch_custody(prop, frame, owner)


def release_prop(prop, frame, *, support=None):
    """Release a prop from frame on to a support object, or to the world; return the jump in m."""
    owner = None
    if support is not None:
        owner = prop.constraints.new("CHILD_OF")
        owner.name = f"Kreelux custody | {support.name} | {frame}"
        owner.target = support
        owner.set_inverse_pending, owner.influence = False, 0.0
    return _switch_custody(prop, frame, owner)


def travel_root(root, frame_start, frame_end, start, end, *, ease_frames=0):
    """Key constant-speed LINEAR root travel (optionally eased at both ends); return the speed in m/s."""
    if type(frame_start) is not int or type(frame_end) is not int or frame_end <= frame_start:
        raise ValueError("Travel needs integer frames with frame_end after frame_start.")
    duration = frame_end - frame_start
    if type(ease_frames) is not int or not 0 <= 2 * ease_frames < duration:
        raise ValueError("ease_frames must be a whole number under half the travel.")
    start, end = Vector(start), Vector(end)
    speed = (end - start) / (duration - ease_frames)  # units per frame on the constant section
    _, _, curves = _owner_curves(root, "location")
    for curve in curves:
        for key in [k for k in curve.keyframe_points if frame_start < k.co.x < frame_end][::-1]:
            curve.keyframe_points.remove(key)
    marks = [(frame_start, start), (frame_end, end)]
    if ease_frames:
        marks[1:1] = [(frame_start + ease_frames, start + speed * ease_frames / 2),
                      (frame_end - ease_frames, end - speed * ease_frames / 2)]
    for frame, value in marks:
        root.location = value
        root.keyframe_insert(data_path="location", frame=frame)
    curves = _owner_curves(root, "location")[2]
    for curve in curves:
        keys = {round(k.co.x): k for k in curve.keyframe_points}
        axis_speed = speed[curve.array_index]
        for frame, _ in marks:
            keys[frame].interpolation = "LINEAR"
        if ease_frames:
            for frame in (frame_start, frame_end - ease_frames):
                keys[frame].interpolation = "BEZIER"
            third = ease_frames / 3
            for key, side, slope in (
                (keys[frame_start], "right", 0.0), (keys[frame_start + ease_frames], "left", axis_speed),
                (keys[frame_end - ease_frames], "right", axis_speed), (keys[frame_end], "left", 0.0),
            ):
                setattr(key, f"handle_{side}_type", "FREE")
                sign = 1 if side == "right" else -1
                setattr(key, f"handle_{side}", (key.co.x + sign * third, key.co.y + sign * slope * third))
        curve.update()
    render = bpy.context.scene.render
    return speed.length * render.fps / render.fps_base


def cycle_speed(strip_or_action, rig_scale=1.0):
    """Return the root speed in m/s that matches a cycle's kreelux_cycle_travel_y."""
    strip = strip_or_action if isinstance(strip_or_action, bpy.types.NlaStrip) else None
    action = strip.action if strip else strip_or_action
    travel = action.get("kreelux_cycle_travel_y")
    if travel is None:
        raise ValueError(f"{action.name!r} has no kreelux_cycle_travel_y; measure its stride first.")
    if strip:
        render = bpy.context.scene.render
        frames = (strip.action_frame_end - strip.action_frame_start) * strip.scale
        seconds = frames * render.fps_base / render.fps
    else:
        first, last = action.frame_range
        seconds = (last - first) / action["kreelux_native_fps"]
    return travel * rig_scale / seconds


IK_SWITCH = "IK/FK Switch"  # 1 = IK; the stock rig's drivers feed it to the IK influence
IK_MATCH_TOLERANCE = 0.002
# Stock-rig probe (R2-C coneprobe): a target 4.2 chain lengths/s fast (One Scoop's 2.8 cm/frame at
# 60 fps) turns the upper arm over 900 deg/s inside 12 degrees of the shoulder-to-pole line, both ways.
IK_FLIP_CONE_DEG = 12.0
# The same 4.2 chain lengths/s swings the shoulder-to-target line at 4.2 / r rad/s: under 900 deg/s needs
# r >= 0.27 chain (One Scoop 5070-5071 passed at 0.02). The stock elbow limit cannot fold under 0.51 anyway.
IK_MIN_REACH = 0.3


def _ik_limb(rig, limb):
    """Return (IK constraint, its bone, influence driver, IK control, pole bone or None) of 'Arm.R', 'Leg.L'..."""
    part, _, side = limb.partition(".")
    switch = f'pose.bones["{part} Settings.{side}"]["{IK_SWITCH}"]'
    for driver in rig.animation_data.drivers if rig.animation_data else ():
        names = driver.data_path.split('"')
        if driver.data_path.endswith(".influence") and len(names) == 5 and any(
                target.data_path == switch for variable in driver.driver.variables for target in variable.targets):
            bone = rig.pose.bones[names[1]]
            constraint = bone.constraints[names[3]]
            if constraint.type == "IK" and constraint.target == rig and constraint.chain_count == 2:
                break
    else:
        raise ValueError(f"{rig.name!r} has no 2-bone IK driven by {part} Settings.{side}[{IK_SWITCH!r}]; "
                         "name the limb 'Arm.L', 'Arm.R', 'Leg.L' or 'Leg.R'.")
    control = rig.pose.bones[constraint.subtarget]  # move the topmost control the chain does not ride on
    while control.parent and control.parent not in bone.parent.parent_recursive:
        control = control.parent
    if constraint.pole_target is None:
        return constraint, bone, driver, control, None
    if constraint.pole_target != rig or not constraint.pole_subtarget:
        raise ValueError(f"The {limb} pole of {rig.name!r} must be a bone of the rig.")
    return constraint, bone, driver, control, rig.pose.bones[constraint.pole_subtarget]


def _refuse_nla(rig, bones):
    """Refuse to key bones whose location an NLA strip animates: an active-Action key overrides it on every frame."""
    animation = rig.animation_data
    if animation is None:
        return
    paths = {f'pose.bones["{bpy.utils.escape_identifier(bone.name)}"].location' for bone in bones}
    paths -= {c.data_path for c in action_curves(animation.action, animation.action_slot)} if animation.action else set()
    for track in animation.nla_tracks:
        for strip in track.strips:
            if strip.action and not (track.mute or strip.mute):
                clash = paths & {c.data_path for c in action_curves(strip.action, strip.action_slot)}
                if clash:
                    raise ValueError(f"NLA strip {strip.name!r} animates {min(clash)}; a key in the active Action would "
                                     "override it on every frame. Switch at a cut, or bake that strip into the active "
                                     "Action first.")


def _split_key(curve, at):
    """Key frame `at` on curve without changing the curve's shape; freeze the handles around it."""
    points = curve.keyframe_points
    i = sum(k.co.x < at - 1e-6 for k in points)
    a, b = (points[i - 1] if i else None), (points[i] if i < len(points) else None)
    if b and abs(b.co.x - at) < 1e-6:
        frozen = {i: (b.handle_left.copy(), b.handle_right.copy())}
    else:
        value, left, right = curve.evaluate(at), None, None
        mode = a.interpolation if a else "BEZIER"
        frozen = {k: (p.handle_left.copy(), p.handle_right.copy()) for k, p in ((i - 1, a), (i + 1, b)) if p}
        # ponytail: exact for BEZIER, LINEAR and CONSTANT segments whose handles stay inside them, and before
        # the first or past the last key while those keep flat auto handles; easing modes and overlapping
        # or tilted end handles drift, so split them by hand if one matters.
        if a and b and a.interpolation == "BEZIER":  # de Casteljau split of the segment
            p0, p1, p2, p3 = a.co.copy(), a.handle_right.copy(), b.handle_left.copy(), b.co.copy()
            low, high = 0.0, 1.0
            for _ in range(60):
                t = (low + high) / 2
                x = (1 - t) ** 3 * p0.x + 3 * (1 - t) ** 2 * t * p1.x + 3 * (1 - t) * t * t * p2.x + t ** 3 * p3.x
                low, high = (t, high) if x < at else (low, t)
            q0, q1, q2 = p0.lerp(p1, t), p1.lerp(p2, t), p2.lerp(p3, t)
            left, right = q0.lerp(q1, t), q1.lerp(q2, t)
            value = left.lerp(right, t).y
            frozen[i - 1], frozen[i + 1] = (frozen[i - 1][0], q0), (q2, frozen[i + 1][1])
        points.insert(at, value, options={"FAST"})
        points[i].interpolation = mode  # `a` and `b` are stale once the insert grows the array
        frozen[i] = (left or Vector((at - 1, value)), right or Vector((at + 1, value)))
    for index, (left, right) in frozen.items():
        key = points[index]
        key.handle_left_type = key.handle_right_type = "FREE"
        key.handle_left, key.handle_right = left, right
    curve.update()


def _ik_section(rig, limb, frame):
    """Return (last frame kept before, end, first frame kept after) of limb's IK section from frame; None if open.

    The section runs until the keyed IK/FK switch is 0 or the next camera cut. Frames up to the IK frame
    before it, and from the IK frame (or cut) after it, keep their IK control and pole.
    """
    part, _, side = limb.partition(".")
    path = f'pose.bones["{part} Settings.{side}"]["{IK_SWITCH}"]'
    animation = rig.animation_data
    curves = [c for c in action_curves(animation.action, animation.action_slot) if c.data_path == path]
    keys = curves[0].keyframe_points if curves else []
    low, high = (math.floor(keys[0].co.x) - 1, math.ceil(keys[-1].co.x) + 1) if keys else (frame, frame)
    on = lambda f: curves[0].evaluate(f) > 1e-6
    cuts = sorted(m.frame for m in bpy.context.scene.timeline_markers if m.camera)
    before = ([f for f in range(low, frame) if on(f)] or [None])[-1]
    end = min([f for f in range(frame + 1, high + 1) if not on(f)][:1] + [c for c in cuts if c > frame][:1], default=None)
    if end is None or end in cuts:  # IK on into the next shot: keep that shot from its cut
        return before, end, end
    return before, end, next((f for f in range(end, high + 1) if on(f)), None)


def _move_head(bone, delta):
    """Shift a pose bone by an armature-space delta, keeping its orientation."""
    matrix = bone.matrix.copy()
    matrix.translation += delta
    bone.matrix = matrix


def _perp(vector, axis):
    return vector - vector.project(axis)


def _mark_ik(rig, limb, frame):
    """Record an arm's IK frame for apply_idle; the idle turns the chest only, so legs are left out."""
    if limb.startswith("Arm"):
        rig[IK_MARK] = sorted({*rig.get(IK_MARK, ()), float(frame)})


def match_ik_to_fk(rig, limb, frame):
    """Key limb's IK control and pole onto its evaluated FK pose at frame; return the hand or foot gap in m.

    Key the IK/FK switch first: to 1 on frame, and to 0 where the limb next goes back to FK. The FK pose
    is read with the IK muted, so the hand or foot then moves under 2 mm at the switch. The keys go into
    the rig's active Action. The IK section runs from frame until the switch is 0 again or the next
    camera cut: the matched key runs into the control's own later keys there, and the last one holds to
    the section's end. The curves are split exactly at the IK frames or cuts on either side, so every
    other IK frame keeps its control and pole; they ease in and out through the FK frames between.
    Raises ValueError, keeping its best keys, when the gap stays at 2 mm or more. Call it after
    apply_idle: an arm's frame goes into the rig's IK_MARK, and apply_idle refuses a span holding it.
    """
    constraint, lower, driver, control, pole = _ik_limb(rig, limb)
    owners = [control] + ([pole] if pole else [])
    _refuse_nla(rig, owners)
    upper, target = lower.parent, rig.pose.bones[constraint.subtarget]
    end = min(lower.children, key=lambda c: (c.head - lower.tail).length) if lower.children else lower
    scene = bpy.context.scene
    before, section_end, after = _ik_section(rig, limb, frame)
    for owner in owners:  # exact keys on the kept frames either side leave the curves there unchanged
        for index in range(3):
            if all(c.array_index != index for c in _owner_curves(owner, "location")[2]):
                owner.keyframe_insert("location", index=index, frame=frame)
        for curve in _owner_curves(owner, "location")[2]:
            for at in (before, after):
                if at is not None:
                    _split_key(curve, at)
    muted, influence = driver.mute, constraint.influence

    def solve(weight):  # evaluate frame with the IK forced off (FK) or fully on
        driver.mute, constraint.influence = True, weight
        scene.frame_set(frame)
        matrix = rig.matrix_world @ end.matrix
        return [matrix @ Vector(point) for point in ((0, 0, 0), (0, end.length, 0), (end.length, 0, 0))]

    try:
        fk = solve(0.0)
        shoulder, elbow, wrist = upper.head.copy(), lower.head.copy(), lower.tail.copy()
        _move_head(control, wrist - target.head)
        control.keyframe_insert("location", frame=frame)
        _mark_ik(rig, limb, frame)
        axis, want = wrist - shoulder, _perp(elbow - shoulder, wrist - shoulder)
        for _ in range(3 if pole and want.length > 1e-6 else 0):  # turn the pole until the elbows agree
            solve(1.0)
            have = _perp(lower.head - shoulder, axis)
            angle = math.atan2(axis.normalized().dot(have.cross(want)), have.dot(want))
            _move_head(pole, shoulder + Matrix.Rotation(angle, 3, axis) @ (pole.head - shoulder) - pole.head)
            pole.keyframe_insert("location", frame=frame)
        for owner in owners:  # the section's last key holds flat to its end (no CONSTANT step for the audit)
            for curve in _owner_curves(owner, "location")[2]:
                keys = curve.keyframe_points
                inside = [k for k in keys if frame - 1e-6 < k.co.x < (section_end or math.inf) - 1e-6]
                inside[0].handle_left_type = inside[0].handle_right_type = "AUTO_CLAMPED"
                if section_end is not None and inside[-1].co.x < section_end - 1 - 1e-6:
                    inside[-1].interpolation, hold = "LINEAR", inside[-1].co.y
                    keys.insert(section_end - 1, hold)
                curve.update()
        gap = max((a - b).length for a, b in zip(solve(1.0), fk))
    finally:
        driver.mute, constraint.influence = muted, influence
        scene.frame_set(frame)
    if gap >= IK_MATCH_TOLERANCE:
        raise ValueError(f"{limb} of {rig.name!r} still moves {gap * 1000:.1f} mm when it switches to IK on frame "
                         f"{frame}; check its FK twist keys and Limit Rotation.")
    return gap


def place_ik_target(rig, limb, point, frame, *, reach=0.95):
    """Key limb's IK control so its target sits at a world point clamped to reach x chain length; return it.

    Refuses a target within IK_FLIP_CONE_DEG of the shoulder-to-pole line (either way) or nearer the
    shoulder than IK_MIN_REACH chain lengths, and a move from the control's previous key whose straight
    path (the pole moving with it) dips into either zone, so the limb would flip on the way.
    Call it after apply_idle: when it keys an arm, the frame goes into the rig's IK_MARK, and apply_idle
    refuses a span holding it.
    """
    if not 0 < reach <= 1:
        raise ValueError("reach is a fraction of the chain length, above 0 and at most 1.")
    constraint, lower, _, control, pole = _ik_limb(rig, limb)
    _refuse_nla(rig, [control])
    upper, target = lower.parent, rig.pose.bones[constraint.subtarget]
    rides = pole is not None and (pole == control or control in pole.parent_recursive)
    scene = bpy.context.scene
    chain = upper.bone.length + lower.bone.length
    cone = math.sin(math.radians(IK_FLIP_CONE_DEG))

    def risk(aim, pole_aim):  # (distance from the shoulder in chains, sine of the angle to the pole line)
        sine = 1.0 if pole_aim is None else aim.cross(pole_aim).length / (aim.length * pole_aim.length or 1.0)
        return aim.length / chain, sine

    at = _previous_key_frame(_owner_curves(control, "location")[2], frame)
    if at is not None:  # shoulder-relative target and pole at the previous key
        scene.frame_set(round(at))
        start = (target.head - upper.head, None if pole is None else pole.head - upper.head)
    scene.frame_set(frame)
    aim = rig.matrix_world.inverted() @ Vector(point) - upper.head
    if aim.length > reach * chain:
        aim = aim.normalized() * reach * chain
    delta = aim - (target.head - upper.head)
    pole_aim = None if pole is None else pole.head + (delta if rides else Vector()) - upper.head
    near, sine = risk(aim, pole_aim)
    if near < IK_MIN_REACH:
        raise ValueError(f"The {limb} target at frame {frame} is {near:.0%} of the chain from {upper.name}; keep "
                         f"it beyond {IK_MIN_REACH:.0%} of the shoulder, where the limb swings round.")
    if sine < cone:
        raise ValueError(f"The {limb} target at frame {frame} lies within {IK_FLIP_CONE_DEG:g} degrees of the "
                         f"line from {upper.name} to {pole.name}, where the elbow or knee flips; move the pole "
                         "or reach from another side.")
    if at is not None:
        near0, sine0 = risk(*start)
        for step in range(1, 32):
            t = step / 32
            near, sine = risk(start[0].lerp(aim, t), None if pole is None else start[1].lerp(pole_aim, t))
            if near < min(IK_MIN_REACH, near0) or sine < min(cone, sine0):
                way = (f"passes {near:.0%} of the chain from {upper.name}" if near < min(IK_MIN_REACH, near0)
                       else f"crosses the line from {upper.name} to {pole.name}")
                raise ValueError(f"The {limb} target's move from frame {at:g} to {frame} {way}, so the limb flips; "
                                 "add a key that goes round, or move the pole.")
    _move_head(control, delta)
    control.keyframe_insert("location", frame=frame)
    _mark_ik(rig, limb, frame)
    return rig.matrix_world @ (upper.head + aim)

"""Apply a compatible Blender Action and aim a +Y-forward rig at a shot target."""

import math
import re
from pathlib import Path
import zlib

import bpy
from mathutils import Matrix, Quaternion, Vector


STARTER_LIBRARY = Path(__file__).resolve().parents[1] / "assets" / "Animations.blend"
STARTER_ACTIONS = (
    "Walk_Clean", "Climb_Stairs", "Turn_InPlace", "Sit_Bench",
    "Counter_Handoff", "Eat_Scoop", "Talk_Gesture", "Idle_Breathe",
    "Skate_Glide", "Fall_Hold", "Flail", "Cheer", "Crawl",  # round 3 story Actions
)
# Object-level transforms replace the rig's shot placement (BF-07); travel belongs on the placement pivot.
OBJECT_TRANSFORMS = {"location", "rotation_euler", "rotation_quaternion", "rotation_axis_angle", "scale"}
# The starter body Actions key the stock rig's Fancy Feet on; a rig without the property skips that curve.
OPTIONAL_PROPERTY = '["Fancy Feet"]'
# match_ik_to_fk and place_ik_target add each arm frame they key to this rig property; apply_idle refuses
# a span holding one of those frames (IDLE-ORDER). The idle does not move the legs.
IK_MARK = "kreelux_ik_keyed"
LAYER_BLENDS = {"COMBINE", "ADD"}  # idle layers; body strips go below them and the hold guard ignores them


def action_curves(action, slot):
    """Read the curves of a Blender 5.2 layered Action slot."""
    if slot is None:
        return []
    return [
        curve
        for layer in action.layers
        for strip in layer.strips
        if strip.type == "KEYFRAME"
        if (bag := strip.channelbag(slot)) is not None
        for curve in bag.fcurves
    ]


def _compatible_curve(rig, curve):
    path = curve.data_path
    try:
        value = rig.path_resolve(path)
        stem, _, channel = path.rpartition(".")
        if channel.startswith("rotation_") or path.startswith("rotation_"):
            channel = channel or path
            control = rig.path_resolve(stem) if stem else rig
            mode = control.rotation_mode
            if channel == "rotation_quaternion" and mode != "QUATERNION":
                return False
            if channel == "rotation_euler" and mode in {"QUATERNION", "AXIS_ANGLE"}:
                return False
            if channel == "rotation_axis_angle" and mode != "AXIS_ANGLE":
                return False
        count = len(value) if hasattr(value, "__len__") else 1
        return 0 <= curve.array_index < count
    except (AttributeError, ValueError):
        return False


def _object_transform(curve):
    return curve.data_path in OBJECT_TRANSFORMS or curve.data_path.startswith("delta_")


def _find_slot(action, rig):
    """Return the one slot whose curves all resolve on rig, and its curves; a missing Fancy Feet curve is removed."""
    compatible = []
    for slot in action.slots:
        curves = action_curves(action, slot)
        skipped = [c for c in curves if c.data_path.endswith(OPTIONAL_PROPERTY) and not _compatible_curve(rig, c)]
        kept = [c for c in curves if c not in skipped]
        if slot.target_id_type == "OBJECT" and kept and all(
            _compatible_curve(rig, curve) or _object_transform(curve) for curve in kept
        ):
            compatible.append((slot, kept, skipped))
    if len(compatible) != 1:
        raise ValueError(f"{action.name!r} needs one compatible Action slot for {rig.name!r}.")
    slot, kept, skipped = compatible[0]
    for layer in action.layers:
        for strip in layer.strips:
            bag = strip.channelbag(slot) if strip.type == "KEYFRAME" else None
            for curve in [c for c in bag.fcurves if c in skipped] if bag else ():
                print(f"{action.name}: skipped {curve.data_path}; {rig.name!r} has no such property.")
                bag.fcurves.remove(curve)
    return slot, kept


def _validate_curves(action, curves, repeat):
    first, last = action.frame_range
    if not math.isfinite(first) or not math.isfinite(last) or last <= first:
        raise ValueError(f"{action.name!r} needs a finite Action frame range.")
    for curve in curves:
        if _object_transform(curve):
            raise ValueError(
                f"{action.name!r} keys the armature object's {curve.data_path}, which replaces the rig's shot "
                "placement and crab-slides on a placed, turned or scaled rig. Keep travel off library Actions: "
                "key it with travel_root on the rig's placement pivot."
            )
        path = curve.data_path.casefold()
        selector = re.sub(r"[^a-z]", "", path.rsplit('["', 1)[-1])
        discrete = selector in {"faceexpression", "facialexpression", "ikfkswitch"}
        if (any(mod.type == "STEPPED" for mod in curve.modifiers)
                or any(not (discrete and key.interpolation == "CONSTANT") and (
                    key.interpolation != "BEZIER" or key.handle_left_type != "AUTO_CLAMPED"
                    or key.handle_right_type != "AUTO_CLAMPED"
                ) for key in curve.keyframe_points)):
            raise ValueError(
                f"{action.name!r} has stepped, CONSTANT or non-AUTO_CLAMPED keys on {curve.data_path}. Stepped stop-motion "
                "Actions are style experiments and are never retimed into production scenes; use a smooth "
                "BEZIER cycle such as the starter Walk_Clean."
            )
        if repeat > 1 and not math.isclose(
            curve.evaluate(first), curve.evaluate(last), rel_tol=1e-5, abs_tol=1e-5
        ):
            raise ValueError(f"{action.name!r} does not close its loop on {curve.data_path}.")
    return first, last


def _cycle_seams(curves, first, last):
    """Make full-range looping curves cycle-aware so repeat seams keep their velocity."""
    for curve in curves:
        # ponytail: Blender cannot reorder modifiers, so curves with other modifiers keep their seam.
        if tuple(curve.range()) == (first, last) and not curve.modifiers:
            curve.modifiers.new("CYCLES")
        curve.update()


def _finite_number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _append_action(path, name):
    with bpy.data.libraries.load(str(path), link=False) as (source, target):
        if name not in source.actions:
            raise ValueError(f"Action {name!r} is missing from {path}.")
        target.actions = [name]
    action = target.actions[0]
    if action is None:
        raise RuntimeError(f"Blender could not append Action {name!r} from {path}.")
    return action


def _ease_blends(strip, blend_in, blend_out):
    """Replace Blender's linear blend_in/blend_out with a smoothstep influence ramp (zero slope at both ends).

    A linear blend steps every limb's velocity where it starts and ends, and a straight IK arm or leg meeting a
    target it just misses bends in proportion to the square root of the miss, so a linear blend between two far-apart
    poses pops the elbows and knees. The eased ramp keeps that bend smooth in time.
    """
    strip.use_animated_influence = True
    curve = strip.fcurves.find("influence")
    for key in list(curve.keyframe_points)[::-1]:
        curve.keyframe_points.remove(key)
    first, last = strip.frame_start, strip.frame_end
    ramp = [(first, 0.0 if blend_in else 1.0), (first + blend_in, 1.0), (last - blend_out, 1.0), (last, 0.0 if blend_out else 1.0)]
    for frame, value in dict.fromkeys(ramp):
        key = curve.keyframe_points.insert(frame, value)
        key.interpolation, key.handle_left_type, key.handle_right_type = "BEZIER", "AUTO_CLAMPED", "AUTO_CLAMPED"


def apply_verified_action(
    rig, action_name, *, frame_start, fps=None, source_fps=None, repeat=1,
    blend_in=0, blend_out=0, library=None, extrapolation="HOLD_FORWARD", successor=False,
):
    """Append an isolated Action copy and return its NLA strip on the supplied rig.

    Review the intended Action separately on the approved rig and surfaces.
    Actions that key the armature object's own transforms are refused; travel
    goes on the placement pivot (travel_root). Object custom properties stay.
    The strip holds its last pose (HOLD_FORWARD) unless extrapolation="NOTHING"
    is explicit. The held pose may not cover an unmuted REPLACE strip on the
    same channels that runs past this strip's end. COMBINE and ADD layers
    (apply_idle) do not count: the new track goes below the lowest of them, so
    they stay on top. A curve on a Fancy Feet property the rig lacks is skipped
    with a printed note. blend_out fades toward whatever lies below, so it
    needs successor=True to confirm a following strip or pose Action covers it.
    """
    if rig.type != "ARMATURE" or type(frame_start) is not int:
        raise ValueError("Supply an armature and an integer starting frame.")
    if type(repeat) is not int or not 1 <= repeat <= 1000:
        raise ValueError("Repeat must be a whole number of cycles from 1 to 1000.")
    if any(not _finite_number(value) or value < 0 for value in (blend_in, blend_out)):
        raise ValueError("Blend lengths must be finite and nonnegative.")
    if extrapolation not in {"HOLD_FORWARD", "NOTHING"}:
        raise ValueError("Use extrapolation HOLD_FORWARD (default) or NOTHING.")
    if blend_out > 0 and not successor:
        raise ValueError(
            "blend_out fades the rig to its rest pose. Pass successor=True only when a following "
            "strip or pose Action covers the blend; otherwise use blend_out=0."
        )
    if fps is None:
        render = bpy.context.scene.render
        fps = render.fps / render.fps_base
    if not _finite_number(fps) or fps <= 0:
        raise ValueError("Use the shot's positive approved FPS.")

    path = Path(library).expanduser().resolve() if library is not None else STARTER_LIBRARY
    action = _append_action(path, action_name)
    track = None
    try:
        if path == STARTER_LIBRARY and not action.get("kreelux_verified_action"):
            raise ValueError(f"Starter Action {action_name!r} lacks its verification metadata.")
        native = action.get("kreelux_native_fps") if source_fps is None else source_fps
        if not _finite_number(native) or native <= 0:
            raise ValueError("Supply the approved source FPS from the project Action index.")
        slot, curves = _find_slot(action, rig)
        first, last = _validate_curves(action, curves, repeat)
        if repeat > 1:
            _cycle_seams(curves, first, last)
        scale = fps / native
        duration = (last - first) * scale * repeat
        if blend_in + blend_out >= duration:
            raise ValueError("The NLA blend lengths leave no room for the Action.")
        animation = rig.animation_data_create()
        driven = {(curve.data_path, curve.array_index) for curve in curves}
        shares = lambda other, slot: any(
            (curve.data_path, curve.array_index) in driven for curve in action_curves(other, slot)
        )
        if animation.action is not None and shares(animation.action, animation.action_slot):
            raise ValueError("Stash the overlapping active pose Action in NLA before layering motion.")
        if extrapolation == "HOLD_FORWARD" and any(
            strip.frame_end > frame_start + duration + 1e-4 and strip.blend_type not in LAYER_BLENDS
            and strip.action and shares(strip.action, strip.action_slot)
            for track in animation.nla_tracks if not track.mute
            for strip in track.strips if not strip.mute
        ):
            raise ValueError(
                "An NLA strip on the same channels runs past this strip's end, and the held pose would cover it. "
                "Apply body Actions in shot order, or pass extrapolation='NOTHING'."
            )
        tracks = list(animation.nla_tracks)
        layer = next((i for i, t in enumerate(tracks) if any(s.blend_type in LAYER_BLENDS for s in t.strips)), None)
        if layer == 0:
            raise ValueError("A COMBINE or ADD layer is the rig's bottom NLA track, so a body Action cannot go "
                             "below it. Remove that layer, apply the body Actions, then apply_idle again.")
        track = animation.nla_tracks.new(prev=tracks[layer - 1] if layer else None)
        track.name = f"Kreelux | {action_name}"
        strip = track.strips.new(action_name, frame_start, action)
        strip.action_slot = slot
        strip.action_frame_start = first
        strip.action_frame_end = last
        strip.scale = scale
        strip.repeat = repeat
        strip.blend_type = "REPLACE"
        strip.extrapolation = extrapolation
        if action.get("kreelux_ease_blend") and (blend_in or blend_out):
            _ease_blends(strip, blend_in, blend_out)
        else:
            strip.blend_in = blend_in
            strip.blend_out = blend_out
        if not math.isclose(strip.frame_end, frame_start + duration, rel_tol=1e-5, abs_tol=1e-4):
            raise ValueError("Blender clamped the requested NLA timing.")
        return strip
    except Exception:
        if track is not None:
            animation.nla_tracks.remove(track)
        bpy.data.actions.remove(action)
        raise


def apply_idle(rig, frame_start, frame_end, *, phase=None, strength=1.0):
    """Layer the starter Idle_Breathe over frame_start..frame_end and return its NLA strip.

    The strip sits on its own top track with blend_type COMBINE (Blender's ADD
    sums quaternion components, which doubles w and halves the rotation; COMBINE
    multiplies the idle onto the pose below), repeats to cover exactly the span
    with CYCLES seams, and uses extrapolation NOTHING. It keys Uppertorso and
    Head rotation only, converted to the bone's Euler order when the bone is
    not in quaternion mode. It fades in and out over up to 0.5 s, so a span
    end inside a shot does not snap. phase is a fraction of the 3 s cycle;
    None derives it from the rig name so crowds do not breathe in sync.
    strength scales the motion. Order: body Actions, then apply_idle, then
    match_ik_to_fk and place_ik_target. A body Action applied later goes on a
    track below the idle. A span holding an arm frame those IK helpers keyed
    (IK_MARK) is refused: the idle's chest turn would move the matched FK arm
    off its IK target.
    """
    if rig.type != "ARMATURE" or type(frame_start) is not int or type(frame_end) is not int or frame_end <= frame_start:
        raise ValueError("Supply an armature and integer frames with frame_end after frame_start.")
    if keyed := [frame for frame in rig.get(IK_MARK, ()) if frame_start <= frame <= frame_end]:
        raise ValueError(
            f"{rig.name!r} has arm IK keys from match_ik_to_fk or place_ik_target on frame {keyed[0]:g}, and the "
            f"idle's chest turn would pop the matched hand. Add the idle first: remove those IK keys and their frames "
            f"from the rig's {IK_MARK!r} property, call apply_idle, then redo the matches."
        )
    if phase is None:
        phase = zlib.crc32(rig.name.encode()) / 2**32
    if not _finite_number(phase) or not 0 <= phase < 1:
        raise ValueError("phase is a fraction of the idle cycle, from 0 up to 1.")
    if not _finite_number(strength) or strength <= 0:
        raise ValueError("strength must be a positive finite number.")
    render = bpy.context.scene.render
    fps = render.fps / render.fps_base
    action = _append_action(STARTER_LIBRARY, "Idle_Breathe")
    track = None
    try:
        bag = action.layers[0].strips[0].channelbag(action.slots[0])
        quaternions = {}
        for curve in bag.fcurves:
            quaternions.setdefault(curve.data_path, {})[curve.array_index] = curve
        for path, parts in quaternions.items():
            rows = list(zip(*(parts[index].keyframe_points for index in range(4))))
            turns = [Quaternion([key.co.y for key in keys]) for keys in rows]
            turns = [Quaternion(turn.axis, turn.angle * strength) for turn in turns]
            bone = rig.pose.bones.get(path.split('"')[1])
            if bone is None or bone.rotation_mode == "QUATERNION":
                for keys, turn in zip(rows, turns):
                    for key, value in zip(keys, turn):
                        key.co.y = value
                continue
            if bone.rotation_mode == "AXIS_ANGLE":
                raise ValueError(f"Idle_Breathe cannot key {bone.name!r} in AXIS_ANGLE mode; use QUATERNION or an Euler order.")
            frames = [keys[0].co.x for keys in rows]
            for index in range(4):
                bag.fcurves.remove(parts[index])
            for axis in range(3):
                curve = bag.fcurves.new(path.replace("rotation_quaternion", "rotation_euler"), index=axis, group_name=bone.name)
                curve.auto_smoothing = "NONE"
                for frame, turn in zip(frames, turns):
                    key = curve.keyframe_points.insert(frame, turn.to_euler(bone.rotation_mode)[axis])
                    key.interpolation = "BEZIER"
                    key.handle_left_type = key.handle_right_type = "AUTO_CLAMPED"
                curve.modifiers.new("CYCLES")
        for curve in bag.fcurves:
            curve.update()
        slot, curves = _find_slot(action, rig)
        first, last = _validate_curves(action, curves, 2)
        animation = rig.animation_data_create()
        driven = {(curve.data_path, curve.array_index) for curve in curves}
        if animation.action is not None and any(
            (curve.data_path, curve.array_index) in driven for curve in action_curves(animation.action, animation.action_slot)
        ):
            raise ValueError("Stash the overlapping active pose Action in NLA; it would cover the idle.")
        scale = fps / action["kreelux_native_fps"]
        offset = phase * (last - first)
        if not animation.nla_tracks:  # body Actions applied later need a track below the idle
            animation.nla_tracks.new().name = "Kreelux | below idle"
        track = animation.nla_tracks.new()
        track.name = "Kreelux idle | Idle_Breathe"
        strip = track.strips.new("Idle_Breathe", frame_start, action)
        strip.action_slot = slot
        strip.action_frame_end = last + offset
        strip.action_frame_start = first + offset
        strip.scale = scale
        strip.repeat = (frame_end - frame_start) / ((last - first) * scale)
        strip.blend_type = "COMBINE"
        strip.extrapolation = "NOTHING"
        strip.blend_in = strip.blend_out = min(round(0.5 * fps), (frame_end - frame_start) // 4)
        if not math.isclose(strip.frame_end, frame_end, rel_tol=1e-5, abs_tol=1e-4):
            raise ValueError("Blender clamped the requested idle timing.")
        return strip
    except Exception:
        if track is not None:
            animation.nla_tracks.remove(track)
        bpy.data.actions.remove(action)
        raise


def aim_forward_y(root, target, *, frame=None):
    """Turn the existing +Y axis along the shortest world-ground yaw to target.

    The target is an object or world-space XYZ. The key, when requested, is
    on the supplied placement object. Use the armature's outer shot pivot
    if constraints or drivers own the armature object's rotation.
    """
    if root.rotation_mode == "AXIS_ANGLE":
        raise ValueError("Choose an Euler or Quaternion placement control before keying the aim.")
    if frame is not None and type(frame) is not int:
        raise ValueError("Aim keys use integer shot frames.")
    view_layer = bpy.context.view_layer
    if view_layer.objects.get(root.name) != root:
        raise ValueError("Aim a placement object in the active view layer.")
    scene = bpy.context.scene
    if frame is not None:
        scene.frame_set(frame)
    view_layer.update()
    origin = root.matrix_world.translation
    target_position = target.matrix_world.translation if isinstance(target, bpy.types.Object) else Vector(target)
    if len(target_position) != 3 or not all(math.isfinite(value) for value in target_position):
        raise ValueError("Supply a finite world-space XYZ target.")
    direction = target_position - origin
    current = root.matrix_world.to_3x3() @ Vector((0.0, 1.0, 0.0))
    direction.z = current.z = 0.0
    if direction.length < 1e-8 or current.length < 1e-8:
        raise ValueError("The target and the current forward axis need a ground-plane direction.")
    delta = math.atan2(current.cross(direction).z, current.dot(direction))
    previous_matrix = root.matrix_world.copy()
    path = "rotation_quaternion" if root.rotation_mode == "QUATERNION" else "rotation_euler"
    previous_rotation = getattr(root, path).copy()
    turned = Matrix.Rotation(delta, 4, "Z") @ previous_matrix
    turned.translation = origin
    root.matrix_world = turned
    if path == "rotation_quaternion" and root.rotation_quaternion.dot(previous_rotation) < 0:
        root.rotation_quaternion.negate()
    elif path == "rotation_euler":
        root.rotation_euler.make_compatible(previous_rotation)
    view_layer.update()
    actual = root.matrix_world.to_3x3() @ Vector((0.0, 1.0, 0.0))
    actual.z = 0.0
    if actual.length < 1e-8 or actual.normalized().dot(direction.normalized()) < 0.9999:
        root.matrix_world = previous_matrix
        setattr(root, path, previous_rotation)
        view_layer.update()
        raise ValueError("The placement transform could not aim reliably. Use the approved outer shot pivot.")
    if frame is not None:
        root.keyframe_insert(data_path=path, frame=frame, group="Kreelux facing")
        action = root.animation_data.action
        for curve in action_curves(action, root.animation_data.action_slot):
            if curve.data_path == path:
                for key in curve.keyframe_points:
                    if abs(key.co.x - frame) < 1e-6:
                        key.interpolation = "BEZIER"
                        key.handle_left_type = key.handle_right_type = "AUTO_CLAMPED"
    return math.degrees(delta)

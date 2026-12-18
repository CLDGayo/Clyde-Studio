"""Write the pose-only Kreelux starter library from Roblox Starter Rigs v1.2.

Open Starter_Blocky_Rig.blend in Blender 5.2.5 and run this script with the
new destination path after Blender's -- separator. The source stays unsaved.
Walk_Clean, Idle_Breathe and the story Actions are generated; the hand-tuned Actions come from
--tuned (default: the shipped assets/Animations.blend), and Climb_Stairs gets
an eased foot swing with on-line plant shoulders. Every body Action keys Fancy Feet on. The
Actions in CLEARANCE are re-keyed so no body part sinks into another, no planted foot slides and no IK limb snaps
straight. Every Action gets its metadata, and every looping Action its cycle-aware loop seams.
"""

import argparse
import math
from pathlib import Path
import sys

import bpy
from mathutils import Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from apply_verified_action import STARTER_ACTIONS, STARTER_LIBRARY, _cycle_seams, action_curves


SETTINGS = ("Leg Settings.R", "Leg Settings.L", "Arm Settings.R", "Arm Settings.L")
HALF_STRIDE = 0.44
PLANT_SPEED = 2.0 * HALF_STRIDE / 14.0  # rig units per 24 fps frame, equal to the root speed
# Walk_Clean and Idle_Breathe are generated here. The other Actions were hand-tuned after generation
# (foot rolls, hold windows, grips), so the build carries their keys from --tuned.
TUNED = tuple(name for name in STARTER_ACTIONS if name not in {"Walk_Clean", "Idle_Breathe"})
IDLE_FRAMES = 72  # one 3 s breath at 24 fps
CLIMB_ARC = 0.2  # rig units the climbing foot lifts above its eased rise, to clear the tread nose
CLIMB_DIP = 0.045  # rig units the swing dips at phase 19, so the folding right knee and ankle keep dressed trim apart
# Pitch amplitudes in degrees. The Head lags the chest, so some bone always moves; together they
# turn the head about 1.55 degrees (prepreview CROWD_FROZEN needs 1 degree per 2 s) and move
# the Head bone about 1 cm.
IDLE_PITCH = {"Uppertorso": (0.6, 0.0), "Head": (1.0, 0.5)}
METADATA = {
    "Walk_Clean": {"kreelux_cycle_travel_y": 24.0 * PLANT_SPEED},
    "Climb_Stairs": {
        "kreelux_cycle_travel_y": 2.46, "kreelux_cycle_rise_z": 0.64,
        "kreelux_stock_foot_basis_R": [
            -1.0, 6.516825692415296e-07, -6.357296911119192e-08, -6.516827397717861e-07,
            -0.9999997019767761, -1.1920930376163597e-07, -6.357306148174757e-08, 0.0, 0.9999999403953552,
        ],
        "kreelux_stock_foot_basis_L": [
            -1.0, -5.851451874150371e-07, 6.357298332204664e-08, 5.851446758242673e-07,
            -0.9999997019767761, -1.1920948850274726e-07, 6.357288384606363e-08, -1.8675577577453861e-13,
            0.9999999403953552,
        ],
    },
    "Counter_Handoff": {"kreelux_parcel_grip_local": 23, "kreelux_parcel_release_local": 36},
    "Eat_Scoop": {"kreelux_eat_hold_start": 28, "kreelux_eat_hold_end": 35},
    "Sit_Bench": {"kreelux_sit_hold_start": 23, "kreelux_sit_hold_end": 56},
}
# Self-clearance (USR-01). The stock parts are boxes whose faces touch at rest (arms on the torso,
# legs on each other), so a chest twist, an inward hand or a pelvis turn sinks one into another.
# _clear re-keys only that, and every step is a projection, so a rebuild changes nothing:
# - arms (R, L): each IkArm target stays out from the chest's centre line by its rest width plus
#   that many rig units per degree the chest is rotated from the pelvis (twist or lean), with its
#   pole level with the chest so the forearm cannot roll into the torso; gap adds that many rig
#   units to both arms' width (Eat_Scoop's wrist roll dips the forearm about 2 mm inward);
# - reach: the target stays at most this far above the rest wrist in the chest frame (the climb's
#   crouch had folded both arms behind the back);
# - hips: the pelvis turns at most this many degrees, and the rest of the turn moves to the chest;
# - stance: each foot stays this far out from its rest line; floor keeps it out of the floor;
# - hold (rise, start, end, fall, wrist): from start to end the right wrist target sits at this
#   rest-frame point carried by the chest (its side pole bends the elbow down), and the keys strictly
#   inside rise..start and end..fall are removed, so the arm eases into the hold and back out of it.
# The stock IK limbs snap where a target crosses full reach: the elbow or knee locks straight or
# unlocks 10-48 degrees within one frame (round 2c's POSE_POP fails). Two more projections stop that:
# - drop: the pelvis stays at least this far below its rest height, so the legs never straighten,
#   and the arm targets come down with it, so the arms keep their pose against the chest;
# - extend (limit, soft): an arm whose keys cross limit has its reach (target distance over chain
#   length) eased past limit - soft so it stays under limit; the hand keeps its distance across
#   from the shoulder and the target comes in toward it, so the elbow keeps a slight bend;
# - thin {bone: frames}: the bone's transform keys on those frames are removed, so the AUTO_CLAMPED curve eases
#   through a keyed stop, lift-off or nod instead of turning within one frame;
# - legs N: the stock leg IK misses its target by 0.1-0.45 mm, by a residual that jumps up to about 0.3 mm a frame
#   whenever the pelvis moves. The legs' FK rotations are keyed N times to the solved pose on every IkFeet key, so the
#   solver starts at its own answer and lands on it. Until the FOOT_SLIDE band (December 9) the audit summed those jumps
#   into a 5-15 mm "slide" over a run; the band ignores them now, and this pass stays because it makes the solve exact.
CLEARANCE = {
    "Walk_Clean": {"stance": 0.02},
    "Climb_Stairs": {"arms": (0.0, 0.0), "reach": 0.12, "stance": 0.03},
    "Turn_InPlace": {
        "arms": (0.01, 0.01), "hips": 10.0, "stance": 0.05, "floor": True, "drop": 0.08, "thin": {"IkFeet.L": (5, 6, 7)},
        "legs": 4,
    },
    "Talk_Gesture": {"arms": (0.01, 0.01), "extend": (0.99, 0.03), "legs": 4},
    # The left arm hangs from a chest leaning 9 degrees. A straight arm cannot swing inward without
    # sinking into the torso, so the scoop bends the elbow down and lifts the hand beside the face. The fall key 44 is
    # a flat AUTO_CLAMPED minimum in IkArm.R y, so near full reach the IK target's velocity turned about 60 degrees
    # within a frame and the elbow popped at sub-frame alignments; thinning 45-50 lets the curve ease out of the hold.
    "Eat_Scoop": {
        "arms": (0.0, 0.02), "gap": 0.005, "hold": (16, 28, 35, 44, (1.5, 0.96, 4.13)), "extend": (0.99, 0.03),
        "thin": {"IkArm.R": (45, 46, 47, 48, 49, 50)},
    },
    "Counter_Handoff": {"extend": (0.92, 0.08), "thin": {"IkArm.R": (11, 42), "Head": (24, 25, 26)}},
    "Sit_Bench": {"extend": (0.99, 0.03), "legs": 4},
}


def _smoothstep(fraction):
    fraction = min(max(fraction, 0.0), 1.0)
    return fraction * fraction * (3.0 - 2.0 * fraction)


def _foot_stride(phase):
    """Plant for phases 0-14, lift in place, swing one cycle of travel over 15-23, then set down.

    The keys either side of each plant stay on the plant line, so the AUTO_CLAMPED
    curve is exactly linear through the contact when retimed to 60 fps.
    """
    y = HALF_STRIDE - PLANT_SPEED * phase
    if phase <= 14:
        return 0.0, y, 0.0
    return 0.0, y + 24.0 * PLANT_SPEED * _smoothstep((phase - 15.0) / 8.0), 0.29 * math.sin(math.pi * (phase - 14.0) / 10.0) ** 2


def _gait(frame):
    index = (frame - 1) % 24
    t = math.tau * index / 24.0
    swings = {}
    for side, phase, polarity in (("R", index, -1.0), ("L", (index + 12) % 24, 1.0)):
        swings[f"IkFeet.{side}"] = _foot_stride(phase)
        arm_swing = polarity * math.cos(t)
        swings[f"IkArm.{side}"] = (-0.06 * polarity, 0.29 * arm_swing, 0.07 + 0.05 * arm_swing ** 2)
    swings["Lowertorso"] = (0.054 * math.sin(t), 0.04, -0.15 - 0.025 * math.cos(2.0 * t))
    return swings, {
        "Lowertorso": (3.0, 2.0 * math.sin(t), 4.0 * math.cos(t)),
        "Uppertorso": (-1.5, -1.8 * math.sin(t), -6.0 * math.cos(t)),
        "Head": (-1.2, 0.0, 1.1 * math.sin(t)),
    }


def _build_walk(rig):
    animation = rig.animation_data_create()
    action = bpy.data.actions.new("Walk_Clean")
    animation.action = action
    first, last = 1, 25
    for control in SETTINGS:
        bone = rig.pose.bones[control]
        bone["IK/FK Switch"] = 1.0
        for frame in (first, last):
            bone.keyframe_insert(data_path='["IK/FK Switch"]', frame=frame, group=control)
    for frame in range(first, last + 1):
        positions, rotations = _gait(frame)
        for control, offset in positions.items():
            bone = rig.pose.bones[control]
            bone.location = bone.bone.matrix_local.to_3x3().inverted() @ Vector(offset)
            bone.keyframe_insert(data_path="location", frame=frame, group=control)
        for control, (pitch, roll, yaw) in rotations.items():
            bone = rig.pose.bones[control]
            basis = bone.bone.matrix_local.to_quaternion()
            orientation = (
                Quaternion((0, 0, 1), math.radians(yaw))
                @ Quaternion((0, 1, 0), math.radians(roll))
                @ Quaternion((1, 0, 0), math.radians(pitch))
            )
            bone.rotation_quaternion = basis.inverted() @ orientation @ basis
            bone.keyframe_insert(data_path="rotation_quaternion", frame=frame, group=control)
    for curve in action_curves(action, animation.action_slot):
        # Blender 5 defaults new curves to CONT_ACCEL, which bends the swing into the plant.
        curve.auto_smoothing = "NONE"
        for key in curve.keyframe_points:
            key.interpolation = "CONSTANT" if curve.data_path.endswith('["IK/FK Switch"]') else "BEZIER"
            key.handle_left_type = key.handle_right_type = "AUTO_CLAMPED"
    return action


def _build_idle(rig):
    """Breathe: subtle Uppertorso and Head pitch, a closed 3 s loop that apply_idle layers with COMBINE."""
    animation = rig.animation_data_create()
    action = bpy.data.actions.new("Idle_Breathe")
    animation.action = action
    for frame in range(1, IDLE_FRAMES + 2, 6):
        t = math.tau * (frame - 1) / IDLE_FRAMES
        for control, (degrees, lag) in IDLE_PITCH.items():
            bone = rig.pose.bones[control]
            basis = bone.bone.matrix_local.to_quaternion()
            bone.rotation_quaternion = basis.inverted() @ Quaternion((1, 0, 0), math.radians(degrees) * math.sin(t - lag)) @ basis
            bone.keyframe_insert(data_path="rotation_quaternion", frame=frame, group=control)
            bone.rotation_quaternion = (1, 0, 0, 0)
    for curve in action_curves(action, animation.action_slot):
        curve.auto_smoothing = "NONE"
        for key in curve.keyframe_points:
            key.interpolation = "BEZIER"
            key.handle_left_type = key.handle_right_type = "AUTO_CLAMPED"
    animation.action = None
    return action


def _plant_climb(action):
    """Re-key each Climb_Stairs foot's swing and keep its plant (phases 0-14) exactly linear.

    The hand-tuned swing lifted the foot 1.15 above the plant line within a frame or two: the
    knee folded shut (Foot 250 mm into the thigh) and the leg flipped at 2365 deg/s at 30 fps.
    The swing now eases up one cycle's rise over phases 14-20 with a CLIMB_ARC lift for the
    tread nose, less a CLIMB_DIP at phase 19, and travels forward over phases 16-23. On-line keys half a frame outside each
    plant keep the AUTO_CLAMPED plant linear at 60 fps (CONT_ACCEL had carried the swing in).
    """
    def frame(phase, offset):
        return 1.0 + (phase - offset) % 24.0
    for curve in action_curves(action, action.slots[0]):
        side = curve.data_path.removeprefix('pose.bones["IkFeet.').removesuffix('"].location')
        if side not in {"R", "L"}:
            continue
        offset = 0 if side == "R" else 12
        curve.auto_smoothing = "NONE"
        value = lambda phase: curve.evaluate(frame(phase, offset))
        start, cycle = value(0), (value(14) - value(0)) * 24.0 / 14.0  # the plant's travel over one cycle
        if curve.array_index:
            for index in reversed(range(len(curve.keyframe_points))):
                if 14 < (curve.keyframe_points[index].co.x - 1.0 + offset) % 24.0 < 24:
                    curve.keyframe_points.remove(curve.keyframe_points[index])
            for phase in range(15, 24):
                back = _smoothstep((phase - 16) / 7.0) if curve.array_index == 1 else _smoothstep((phase - 14) / 6.0)
                arc = CLIMB_ARC * math.sin(math.pi * (phase - 14) / 10.0) ** 2 if curve.array_index == 2 else 0.0
                if phase == 19 and curve.array_index == 2:
                    arc -= CLIMB_DIP
                key = curve.keyframe_points.insert(frame(phase, offset), start + cycle * (phase / 24.0 - back) + arc)
                key.interpolation = "BEZIER"
                key.handle_left_type = key.handle_right_type = "AUTO_CLAMPED"
            curve.update()
        for phase, line in ((-0.5, 1.5 * value(0) - 0.5 * value(1)), (14.5, 1.5 * value(14) - 0.5 * value(13))):
            key = curve.keyframe_points.insert(frame(phase, offset), line)
            key.interpolation = "BEZIER"
            key.handle_left_type = key.handle_right_type = "AUTO_CLAMPED"
        curve.update()


def _level_feet(action):
    """Key Fancy Feet on, so each Foot copies its IK foot's rotation and the sole stays flat on a plant.

    With the stock default (off) the skinned foot follows the shin: Walk_Clean's toe rocks 170 mm
    while the ankle stays planted, and the tuned Actions sink the sole 26-78 mm into the floor.
    Keying it in every body Action also keeps a held walk from changing the next Action's feet.
    On Climb_Stairs it overrides the hand-keyed foot rolls.
    """
    bag = action.layers[0].strips[0].channelbag(action.slots[0])
    first, last = action.frame_range
    for side in ("R", "L"):
        path = f'pose.bones["Leg Settings.{side}"]["Fancy Feet"]'
        curve = bag.fcurves.find(path) or bag.fcurves.new(path, group_name=f"Leg Settings.{side}")
        for frame in (first, last):
            key = curve.keyframe_points.insert(frame, 1.0)
            key.interpolation = "BEZIER"
            key.handle_left_type = key.handle_right_type = "AUTO_CLAMPED"


def _set_key(curve, frame, value):
    """Key value on frame, leaving a key that already holds it (within 1e-5) untouched."""
    key = next((k for k in curve.keyframe_points if abs(k.co.x - frame) < 1e-6), None)
    if key is None:
        key = curve.keyframe_points.insert(frame, value)
        key.interpolation = "BEZIER"
        key.handle_left_type = key.handle_right_type = "AUTO_CLAMPED"
    elif abs(key.co.y - value) > 1e-5:
        key.co.y = value


def _soften(reach, limit, soft):
    """Ease reach past limit - soft toward limit: unchanged below it, smooth (C1) through it, always under limit."""
    knee = limit - soft
    return reach if reach <= knee else limit - soft * math.exp((knee - reach) / soft)


def _clear(rig, action, arms=None, gap=0.0, reach=None, hips=None, stance=0.0, floor=False, hold=None, drop=0.0,
           extend=None, thin=None, legs=0):
    """Re-key action so the stock parts stay apart and no IK limb snaps straight (see CLEARANCE); a second pass
    changes nothing."""
    bag = action.layers[0].strips[0].channelbag(action.slots[0])

    def curves(bone, path, count):
        name = f'pose.bones["{bone}"].{path}'
        return [bag.fcurves.find(name, index=i) or bag.fcurves.new(name, index=i, group_name=bone) for i in range(count)]
    for bone, frames in (thin or {}).items():
        for curve in [c for c in bag.fcurves if c.data_path.startswith(f'pose.bones["{bone}"].')]:
            for frame in frames:
                if key := next((k for k in curve.keyframe_points if abs(k.co.x - frame) < 1e-6), None):
                    curve.keyframe_points.remove(key)
    for side, sign in (("R", -1.0), ("L", 1.0)):  # IkFeet local x points to world -x
        across, _, height = curves(f"IkFeet.{side}", "location", 3)
        for key in across.keyframe_points:
            if sign * key.co.y < stance - 1e-6:
                key.co.y = sign * stance
        for key in height.keyframe_points:
            if floor and key.co.y < -1e-6:
                key.co.y = 0.0
    if drop:
        pelvis = curves("Lowertorso", "location", 3)[1]  # local Y points up
        for side in ("R", "L"):  # the arm targets hang from FlipBone, so they come down with the chest
            for key in curves(f"IkArm.{side}", "location", 3)[2].keyframe_points:  # local Z points up
                if (height := pelvis.evaluate(key.co.x)) > 1e-6 - drop:
                    key.co.y -= height + drop
        for key in pelvis.keyframe_points:
            key.co.y = min(key.co.y, -drop)
    if hips is not None:
        # ponytail: assumes both torso bones are keyed on the same frames, as the tuned Actions are.
        pelvis, chest = curves("Lowertorso", "rotation_quaternion", 4), curves("Uppertorso", "rotation_quaternion", 4)
        for low, up in zip(zip(*(c.keyframe_points for c in pelvis)), zip(*(c.keyframe_points for c in chest))):
            swing, twist = Quaternion([k.co.y for k in low]).to_swing_twist("Y")  # local Y points up
            keep = max(-math.radians(hips), min(math.radians(hips), twist))
            if abs(twist - keep) > 1e-6:
                turned = Quaternion((0.0, 1.0, 0.0), twist - keep) @ Quaternion([k.co.y for k in up])
                for key, value in (*zip(low, swing @ Quaternion((0.0, 1.0, 0.0), keep)), *zip(up, turned)):
                    key.co.y = value
    for curve in bag.fcurves:
        curve.update()
    if arms is None and extend is None and not legs:
        return
    animation = rig.animation_data_create()
    animation.action = action
    chest = rig.pose.bones["Uppertorso"]
    for (side, sign), flare in zip((("R", 1.0), ("L", -1.0)), arms or ()):
        control, pole = rig.pose.bones[f"IkArm.{side}"], rig.pose.bones[f"ArmPole.{side}"]
        rest, keyed = control.bone.head_local, {}
        for frame in [key.co.x for key in curves(control.name, "location", 3)[0].keyframe_points]:
            bpy.context.scene.frame_set(round(frame))
            turn = chest.matrix @ chest.bone.matrix_local.inverted()  # the chest's pose against its rest
            local = turn.inverted() @ control.head
            turned = math.degrees(chest.matrix_basis.to_quaternion().angle)  # Uppertorso rides Lowertorso
            local.x = sign * max(sign * local.x, sign * rest.x + flare * turned + gap)
            local.z = local.z if reach is None else min(local.z, rest.z + reach)
            if hold and side == "R" and hold[1] <= frame <= hold[2]:
                local = Vector(hold[4])
            for bone, point in ((control, turn @ local), (pole, turn @ local + turn.to_3x3() @ Vector((sign, 0.0, 0.0)))):
                matrix = bone.matrix.copy()
                matrix.translation = point
                bone.matrix = matrix
                bpy.context.view_layer.update()
            keyed[frame] = control.location.copy(), pole.location.copy()
        for bone, index in ((control, 0), (pole, 1)):
            for curve in curves(bone.name, "location", 3):
                curve.auto_smoothing = "NONE"
                for frame, values in keyed.items():
                    _set_key(curve, frame, values[index][curve.array_index])
                for key in reversed(curve.keyframe_points) if hold and side == "R" else ():
                    if hold[0] < key.co.x < hold[1] or hold[2] < key.co.x < hold[3]:
                        curve.keyframe_points.remove(key)
                curve.update()
    for side in ("R", "L") if extend else ():
        control, shoulder = rig.pose.bones[f"IkArm.{side}"], rig.data.bones[f"Upperarm.{side}"]
        chain, aims, keyed = shoulder.length + rig.data.bones[f"Lowerarm.{side}"].length, {}, {}
        for frame in [key.co.x for key in curves(control.name, "location", 3)[0].keyframe_points]:
            bpy.context.scene.frame_set(round(frame))
            turn = chest.matrix @ chest.bone.matrix_local.inverted()
            aims[frame] = turn, turn.inverted() @ control.head - shoulder.head_local  # hand from shoulder, at rest
        spans = [offset.length / chain for _, offset in aims.values()]
        if max(spans) < extend[0] + 1e-4 or min(spans) >= 1.0:
            continue  # never near straight, or straight throughout: the elbow never locks or unlocks
        for (frame, (turn, offset)), span in zip(aims.items(), spans):
            if (eased := _soften(span, *extend) * chain) < offset.length - 1e-6:
                # keeps the hand's distance across from the shoulder; a hand straight out sideways past the eased
                # reach has no room for that, so it eases radially instead
                along = Vector((0.0, offset.y, offset.z))
                if along.length > 1e-6 and eased > abs(offset.x):
                    offset = Vector((offset.x, 0.0, 0.0)) + along * (math.sqrt(eased ** 2 - offset.x ** 2) / along.length)
                else:
                    offset = offset * (eased / offset.length)
                bpy.context.scene.frame_set(round(frame))
                matrix = control.matrix.copy()
                matrix.translation = turn @ (shoulder.head_local + offset)
                control.matrix = matrix  # its pole is its child, so the pole keeps its place beside it
                bpy.context.view_layer.update()
                keyed[frame] = control.location.copy()
        for curve in curves(control.name, "location", 3):
            for frame, value in keyed.items():
                _set_key(curve, frame, value[curve.array_index])
            curve.update()
    for side in ("R", "L") if legs else ():
        chain = [rig.pose.bones[f"{part}.{side}"] for part in ("Upperleg", "Lowerleg")]
        frames = [key.co.x for key in curves(f"IkFeet.{side}", "location", 3)[0].keyframe_points]
        for _ in range(legs):
            solved = {}
            for frame in frames:
                bpy.context.scene.frame_set(round(frame))
                solved[frame] = [rig.convert_space(pose_bone=bone, matrix=bone.matrix, from_space="POSE",
                                                   to_space="LOCAL").to_quaternion() for bone in chain]
            for index, bone in enumerate(chain):
                for curve in curves(bone.name, "rotation_quaternion", 4):
                    curve.auto_smoothing = "NONE"
                    for frame, pose in solved.items():
                        _set_key(curve, frame, pose[index][curve.array_index])
                    curve.update()
    animation.action = None


def _finish(action):
    """Write the metadata and, for a looping Action, make every full-range curve cycle-aware at the loop seam."""
    for key, value in {
        "kreelux_verified_action": True, "kreelux_native_fps": 24, "kreelux_loop": True,
        "kreelux_forward_axis": "+Y", "kreelux_cycle_travel_y": 0.0, "kreelux_cycle_rise_z": 0.0,
        **METADATA.get(action.name, {}),
    }.items():
        action[key] = value
    first, last = action.frame_range
    curves = action_curves(action, action.slots[0]) if action["kreelux_loop"] else []  # a one-shot keeps its ends
    _cycle_seams(curves, first, last)
    for curve in curves:
        if not math.isclose(curve.evaluate(first), curve.evaluate(last), abs_tol=1e-5):
            raise ValueError(f"{action.name} does not close on {curve.data_path}.")
    action.asset_mark()
    action.asset_data.description = f"{action.name.replace('_', ' ')} for the stock Blocky Rig at 24 fps."
    return action


def build_library(rig, output, tuned=STARTER_LIBRARY):
    """Build the starter Actions on the stock rig and write them to a new .blend; return the Actions."""
    output = Path(output)
    if output.suffix != ".blend" or output.exists():
        raise ValueError("Choose a new .blend destination.")
    if any(name in bpy.data.actions for name in STARTER_ACTIONS):
        raise ValueError("Start from the supplied rig without existing starter-named Actions.")
    with bpy.data.libraries.load(str(tuned), link=False) as (source, target):
        if missing := set(TUNED) - set(source.actions):
            raise ValueError(f"{tuned} lacks the hand-tuned Actions {sorted(missing)}.")
        target.actions = list(TUNED)
    walk, climb = _build_walk(rig), next(action for action in target.actions if action.name == "Climb_Stairs")
    _plant_climb(climb)
    for action in (walk, *target.actions):
        _level_feet(action)
        if action.name in CLEARANCE:
            _clear(rig, action, **CLEARANCE[action.name])
    actions = {_finish(action) for action in (walk, _build_idle(rig), *target.actions)}
    actions |= {_finish(action) for action in _build_story_actions(rig)}
    bpy.data.libraries.write(str(output), actions, fake_user=True, compress=True)
    return actions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--tuned", type=Path, default=STARTER_LIBRARY, help="library holding the hand-tuned Actions")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    rig = bpy.data.objects.get("Blocky Rig")
    if rig is None or rig.type != "ARMATURE":
        raise ValueError("Load Starter_Blocky_Rig.blend before running this script.")
    actions = build_library(rig, args.output.expanduser().resolve(), args.tuned.expanduser().resolve())
    print(f"Wrote {len(actions)} Actions to {args.output}.")


# ---------------------------------------------------------------- round 3: story Actions
# Skate_Glide, Fall_Hold, Flail, Cheer and Crawl are generated like Walk_Clean: every native frame is keyed from
# code on the stock IK controls. An arm is its rest pose turned rigidly about the shoulder (IK target and pole
# together, so the elbow never flips) and carried by the chest; a falling or prone body is the whole pose turned
# about the soles' front edge. Fall_Hold does not loop, so _finish gives it no cycle seams.
STORY = {"Skate_Glide": 49, "Fall_Hold": 55, "Flail": 17, "Cheer": 25, "Crawl": 61}  # last native frame
FALL_TIP = (19, 25)  # the wobble eases upright on 19, then the tip lands flat on 25: 15 frames at 60 fps
FALL_ANGLES = (8.0, 24.0, 41.0, 58.0, 75.0)  # degrees forward on 20-24, from 0 to 90: near-linear, eased into contact
TOE = Vector((0.0, 0.5, 0.0))  # the stock soles' front edge; the tip and the prone pose turn about it
PRONE_HEAD = 25.0  # degrees the head tilts back, so the face clears the ice lying face down
PRONE_ARMS = (170.0, 8.0)  # degrees out from the side: right arm flung ahead, left along the body
# The prone arms and the wobble's legs must not sit at exactly full reach. There an IK target that falls 0.3 mm short
# between two keys bends the joint: the prone elbow 2.5 degrees, tipping the upper arm 3 mm into the ice at 30 and 60 fps;
# the wobble's knee 12 mm, a POSE_POP at 48 and 120 fps. PRONE_REACH scales the prone arms just past full reach. The
# wobble's legs get the opposite margin, LEG_SLACK, a pelvis that stands that low: the knees bend a few degrees and stay
# clear of the singularity. Lowering the foot targets 3 mm past reach instead made a blend from the Flail's bent legs sink
# the soles 3 mm and snap them back as the legs straightened.
PRONE_REACH = 1.002
LEG_SLACK = 0.003
PRONE_KNEES = 15.0  # degrees the shins kick up lying face down: a flat-lying foot's rounded sole floats 10.8 mm,
# which motion_audit reads as FOOT_FLOAT; lifted, it is well clear of the audit's 80 mm plant search
SKATE_TRAVEL = 7.5  # rig units per 2 s stroke cycle (one push per leg), about 2.5x Walk_Clean's speed
CRAWL_TRAVEL = 5.0  # rig units per 2.5 s cycle: about both hands' backward sweeps
METADATA.update({
    "Skate_Glide": {"kreelux_glide": True, "kreelux_cycle_travel_y": SKATE_TRAVEL},
    "Fall_Hold": {"kreelux_loop": False, "kreelux_fall_contact": FALL_TIP[1], "kreelux_hold_start": FALL_TIP[1],
                  "kreelux_ease_blend": True},
    "Flail": {"kreelux_ease_blend": True},  # apply_verified_action eases blend_in/out: see _ease_blends
    "Crawl": {"kreelux_glide": True, "kreelux_cycle_travel_y": CRAWL_TRAVEL},
})
TUNED = tuple(name for name in TUNED if name not in STORY)  # generated here, not carried from --tuned


def _turn(pitch=0.0, roll=0.0, yaw=0.0):
    """Degrees about X, then Y, then Z, composed as _build_walk does."""
    return (Quaternion((0, 0, 1), math.radians(yaw)) @ Quaternion((0, 1, 0), math.radians(roll))
            @ Quaternion((1, 0, 0), math.radians(pitch)))


def _arm(rig, side, out, forward=0.0, reach=1.0):
    """Chest-frame (IK target, pole) of an arm turned rigidly about its shoulder: forward degrees, then out
    degrees from the side; reach under 1 draws the target in, so the elbow bends back."""
    bones = rig.data.bones
    shoulder = bones[f"Upperarm.{side}"].head_local
    turn = _turn(forward, -out if side == "R" else out)
    target = shoulder + reach * (turn @ (bones[f"IkArm.{side}"].head_local - shoulder))
    return target, shoulder + turn @ (bones[f"ArmPole.{side}"].head_local - shoulder)


def _story_pose(rig, *, arms, body=None, pelvis=None, chest=None, head=None, feet=None):
    """Armature-space keys {control: (location offset, rotation)} of a body-frame pose.

    body (turn, pivot) carries everything rigidly (a fall, a prone crawl); pelvis (offset, turn) moves
    Lowertorso about its head; chest and head turn Uppertorso and Head on their parents; arms {side: (target,
    pole)} ride the chest; feet {side: (offset, turn)} move IkFeet from rest (default: planted at rest).
    """
    bones = rig.data.bones
    spin, pivot = body or (Quaternion(), Vector())
    shift, sway = pelvis or (Vector(), Quaternion())
    chest = chest or Quaternion()
    hips, waist = bones["Lowertorso"].head_local, bones["Uppertorso"].head_local
    carry = lambda point: pivot + spin @ (point - pivot)
    ride = lambda point: carry(hips + shift + sway @ (waist + chest @ (point - waist) - hips))
    keys = {"Lowertorso": (carry(hips + shift) - hips, spin @ sway), "Uppertorso": (None, chest),
            "Head": (None, head or Quaternion())}
    for side in ("R", "L"):
        target, pole = arms[side]
        hand = ride(target) - bones[f"IkArm.{side}"].head_local
        keys[f"IkArm.{side}"] = (hand, None)
        keys[f"ArmPole.{side}"] = (ride(pole) - bones[f"ArmPole.{side}"].head_local - hand, None)  # rides IkArm
        offset, turn = (feet or {}).get(side, (Vector(), Quaternion()))
        rest = bones[f"IkFeet.{side}"].head_local
        keys[f"IkFeet.{side}"] = (carry(rest + offset) - rest, spin @ turn)
    return keys


def _knees(rig, bend):
    """Body-frame IkFeet (offset, turn) with both knees bent bend degrees: thighs kept, shins and feet swung back."""
    bones, turn, feet = rig.data.bones, _turn(-bend), {}
    for side in ("R", "L"):
        knee, ankle = bones[f"Lowerleg.{side}"].head_local, bones[f"IkFeet.{side}"].head_local
        feet[side] = (knee + turn @ (ankle - knee) - ankle, turn)
    return feet


def _leg_start(rig, keys):
    """Add Upperleg and Lowerleg turns that put the FK legs exactly on their IK targets, for legs that bend in
    their own side planes (no sideways hips or stance).

    The stock legacy IK stops up to 0.4 mm short of a bent target, by a different amount on every pose, so a knee
    bounce walks the planted soles 6-10 mm (FOOT_SLIDE at 30 and 60 fps). Started on its answer it lands within
    0.001 mm.
    """
    bones, hips = rig.data.bones, rig.data.bones["Lowertorso"].head_local
    shift, pelvis = keys["Lowertorso"]
    for side in ("R", "L"):
        rest_hip, rest_knee = bones[f"Upperleg.{side}"].head_local, bones[f"Lowerleg.{side}"].head_local
        rest_ankle = bones[f"Lowerleg.{side}"].tail_local
        hip, ankle = hips + shift + pelvis @ (rest_hip - hips), rest_ankle + keys[f"IkFeet.{side}"][0]
        thigh, shin, reach = (rest_knee - rest_hip).length, (rest_ankle - rest_knee).length, ankle - hip
        along = (thigh * thigh - shin * shin + reach.length_squared) / (2.0 * reach.length)
        # ponytail: the knee bends forward in the side plane only; a sideways stance or hip roll needs the pole plane
        ahead = Vector((0.0, -reach.z, reach.y)).normalized()
        knee = hip + along * reach.normalized() + math.sqrt(thigh * thigh - along * along) * ahead
        upper = (rest_knee - rest_hip).rotation_difference(knee - hip)
        keys[f"Upperleg.{side}"] = (None, pelvis.inverted() @ upper)  # Upperleg rides Hips on Lowertorso
        keys[f"Lowerleg.{side}"] = (None, upper.inverted() @ (rest_ankle - rest_knee).rotation_difference(ankle - knee))
    return keys


def _flail(rig, frame):
    """Off balance: both arms windmill out at the sides half a turn apart and the chest wobbles over still, bent
    hips, so the planted legs keep one shape and the feet stay at the rest stance, where Fall_Hold starts and a blend
    from rest or into Fall_Hold slides nothing."""
    t = math.tau * (frame - 1) / (STORY["Flail"] - 1)
    arms = {side: _arm(rig, side, 95.0 + 20.0 * math.sin(t + phase), 30.0 * math.cos(t + phase))
            for side, phase in (("R", 0.0), ("L", math.pi))}
    keys = _story_pose(rig, arms=arms, pelvis=(Vector((0.0, 0.0, -0.12)), Quaternion()),
                       chest=_turn(-3.0 * math.cos(t), 8.0 * math.sin(t)),
                       head=_turn(3.0 * math.sin(t), -5.0 * math.sin(t + 1.0)))
    return _leg_start(rig, keys)


def _cheer(rig, frame):
    """Two fist pumps a second, from a bent V to nearly straight overhead as the knees bounce up; the feet stay
    planted under the hips, where _leg_start holds them. The reach eases under full stretch like extend (0.99, 0.03),
    so the elbows never lock and unlock."""
    up = 0.5 + 0.5 * math.cos(2.0 * math.tau * (frame - 1) / (STORY["Cheer"] - 1))
    reach = _soften(0.72 + 0.28 * up, 0.99, 0.03)
    arms = {side: _arm(rig, side, 150.0 + 22.0 * up, 10.0, reach) for side in ("R", "L")}
    pelvis = (Vector((0.0, 0.0, -0.26 + 0.16 * up)), _turn(-3.0 * (1.0 - up)))
    keys = _story_pose(rig, arms=arms, pelvis=pelvis, chest=_turn(4.0 * up), head=_turn(2.0 + 8.0 * up))
    return _leg_start(rig, keys)


def _skate_foot(phase, side):
    """Body-frame IkFeet (offset, turn) on a 48-frame stroke: glide under the body, push out and back on the ice
    with the toe turning out (phases 20-32), then lift and return (32-46). The glide line sits 0.16 out, so the
    returning thigh clears the other one."""
    sign = 1.0 if side == "R" else -1.0
    push, lift = 0.0, 0.0
    if 20 <= phase < 32:
        push = _smoothstep((phase - 20) / 12.0)
    elif 32 <= phase < 46:
        push = 1.0 - _smoothstep((phase - 32) / 14.0)
        lift = 0.3 * math.sin(math.pi * (phase - 32) / 14.0) ** 2
    return Vector((sign * (0.16 + 0.6 * push), 0.1 - 0.65 * push, lift)), _turn(yaw=-sign * 25.0 * push)


def _skate(rig, frame):
    """Push and glide: lean forward, weight over the gliding skate, each arm swinging forward as its leg pushes."""
    t = math.tau * (frame - 1) / (STORY["Skate_Glide"] - 1)
    feet = {side: _skate_foot((frame - 1 + offset) % 48, side) for side, offset in (("R", 0), ("L", 24))}
    arms = {side: _arm(rig, side, 20.0, 35.0 * math.cos(t - math.tau * peak / 48), 0.95)
            for side, peak in (("R", 26), ("L", 2))}  # the middles of each leg's push
    pelvis = (Vector((0.2 * math.cos(t - math.tau * 15 / 48), 0.0, -0.32 + 0.03 * math.cos(2.0 * t))), _turn(-20.0))
    return _story_pose(rig, arms=arms, pelvis=pelvis, chest=_turn(-8.0), head=_turn(24.0), feet=feet)


def _prone(rig, head, right, left):
    """Face down on the ice: the rest pose turned 90 degrees forward about the toe edge, arms right and left
    degrees out from the side, shins kicked up PRONE_KNEES."""
    arms = {"R": _arm(rig, "R", right, reach=PRONE_REACH), "L": _arm(rig, "L", left, reach=PRONE_REACH)}
    return _story_pose(rig, arms=arms, body=(_turn(-90.0), TOE), head=head, feet=_knees(rig, PRONE_KNEES))


def _fall(rig, frame):
    """Wobble on the ankles reaching up, ease upright, a near-linear tip about the toe edge, flat contact, hold.

    The sway turns about the ankle line, so the soles stay flat and planted until the tip. After contact only the
    head moves, turning on the ice, so the body never rises (no rebound) and the hold never freezes.
    """
    start, contact = FALL_TIP
    if frame >= contact:
        u = (frame - contact) / (STORY["Fall_Hold"] - contact)
        return _prone(rig, _turn(PRONE_HEAD, 8.0 * math.sin(math.tau * u) * math.sin(math.pi * u)), *PRONE_ARMS)
    w = min(frame - 1, start - 1) / (start - 1)  # 0..1 over frames 1-19; the tip starts as the wobble eases out
    right, left = PRONE_ARMS
    arms = {"R": _arm(rig, "R", right * _smoothstep(w), 25.0 * math.sin(math.tau * w) * math.sin(math.pi * w)),
            "L": _arm(rig, "L", left * _smoothstep(w) + 55.0 * math.sin(math.pi * w) ** 2,
                      -25.0 * math.sin(math.tau * w) * math.sin(math.pi * w))}
    head = _turn(PRONE_HEAD * _smoothstep(w), 6.0 * math.sin(math.tau * w) * math.sin(math.pi * w))
    if frame > start:  # the shins kick up over the last three frames, past 41 degrees, so the toes rise
        feet = _knees(rig, PRONE_KNEES * _smoothstep((frame - contact + 3) / 3.0))
        slack = Vector((0.0, 0.0, -LEG_SLACK * (contact - frame) / (contact - start)))  # standing slack tips out
        return _story_pose(rig, arms=arms, body=(_turn(-FALL_ANGLES[frame - start - 1]), TOE), pelvis=(slack, Quaternion()),
                           head=head, feet=feet)
    # Degrees of lean: forward, back, forward, eased in and out by the sin^2 taper; the last lean carries into the tip.
    # The middle extreme sits on frame 10. Over 17 frames it fell between frames 9 and 10, whose equal AUTO_CLAMPED keys
    # stopped the lean for a frame: a POSE_POP at 26, 28, 29 and 35 fps.
    sway = -4.5 * math.sin(3.0 * math.pi * w) * math.sin(math.pi * w) ** 2
    ankle = Vector((0.0, 0.0, rig.data.bones["IkFeet.R"].head_local.z))
    flat = {side: (Vector(), _turn(-sway)) for side in ("R", "L")}  # the soles stay flat on the ice
    return _story_pose(rig, arms=arms, body=(_turn(sway), ankle), pelvis=(Vector((0.0, 0.0, -LEG_SLACK)), Quaternion()),
                       head=head, feet=flat)


def _crawl(rig, frame):
    """Belly crawl from Fall_Hold's landing: straight arms sweep along the ice, the right pulling back while the
    left reaches ahead and then the other way, head turning to the reaching hand, legs trailing."""
    u = (frame - 1) / (STORY["Crawl"] - 1)
    sweep = lambda phase: (PRONE_ARMS[0] + PRONE_ARMS[1]) / 2 + (PRONE_ARMS[0] - PRONE_ARMS[1]) / 2 * math.cos(
        math.tau * (u + phase))
    return _prone(rig, _turn(PRONE_HEAD, -10.0 * math.sin(math.tau * u)), sweep(0.0), sweep(0.5))


def _build_story(rig, name, pose):
    """Key pose(rig, frame) on every native frame with the IK switches on, as _build_walk does."""
    animation = rig.animation_data_create()
    action = bpy.data.actions.new(name)
    animation.action = action
    first, last = 1, STORY[name]
    for control in SETTINGS:
        bone = rig.pose.bones[control]
        bone["IK/FK Switch"] = 1.0
        for frame in (first, last):
            bone.keyframe_insert(data_path='["IK/FK Switch"]', frame=frame, group=control)
    previous = {}
    for frame in range(first, last + 1):
        for control, (offset, turn) in pose(rig, frame).items():
            bone = rig.pose.bones[control]
            rest = bone.bone.matrix_local.to_3x3()
            if offset is not None:
                bone.location = rest.inverted() @ offset
                bone.keyframe_insert(data_path="location", frame=frame, group=control)
            if turn is not None:
                basis = rest.to_quaternion()
                turn = basis.inverted() @ turn @ basis
                if turn.dot(previous.get(control, Quaternion())) < 0:  # adjacent keys share a hemisphere
                    turn.negate()
                bone.rotation_quaternion = previous[control] = turn
                bone.keyframe_insert(data_path="rotation_quaternion", frame=frame, group=control)
    for curve in action_curves(action, animation.action_slot):
        curve.auto_smoothing = "NONE"
        for key in curve.keyframe_points:
            key.interpolation = "CONSTANT" if curve.data_path.endswith('["IK/FK Switch"]') else "BEZIER"
            key.handle_left_type = key.handle_right_type = "AUTO_CLAMPED"
    animation.action = None
    return action


def _build_story_actions(rig):
    """Build the round 3 story Actions with Fancy Feet keyed on, ready for _finish."""
    poses = {"Skate_Glide": _skate, "Fall_Hold": _fall, "Flail": _flail, "Cheer": _cheer, "Crawl": _crawl}
    actions = [_build_story(rig, name, pose) for name, pose in poses.items()]
    for action in actions:
        _level_feet(action)
    return actions


if __name__ == "__main__":
    main()

"""Blender fixture for motion_audit: one injected glitch per shot, one clean shot. Rigs idle unless a shot freezes them.

/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup -t 2 --python-exit-code 1 \
    --python tests/test_motion_audit.py
"""

from contextlib import redirect_stdout
from io import StringIO
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
from mathutils import Quaternion

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from apply_verified_action import action_curves  # noqa: E402
from motion_audit import audit_motion  # noqa: E402

FPS = 60
SHOTS = [("clean", 60), ("pop", 60), ("flip", 60), ("slide", 60), ("float", 60), ("stepped", 60), ("rest", 60),
         ("nla", 60), ("euler", 60), ("quat", 60), ("camstep", 60), ("slam", 60), ("face", 60), ("hold", 480), ("jitter", 60),
         ("glide", 60), ("pan", 30), ("pop1", 60), ("offscreen", 60), ("static", 60), ("slidewarn", 60), ("talk", 180),
         ("frozen", 90), ("lift", 60), ("leak", 60), ("leakfix", 60), ("tail", 30), ("hover", 60), ("swing", 60),
         ("sink", 60), ("sinkskate", 60), ("stutter", 60), ("overhang", 60), ("sinkoff", 60), ("air", 60),
         ("propstutter", 60), ("roll", 60), ("wobble", 360), ("creep", 360), ("skid", 60)]
START = {}
frame = 1
for name, length in SHOTS:
    START[name] = (frame, frame + length - 1)
    frame += length


def key(owner, prop, frame, value, index=-1, kind="LINEAR"):
    if index < 0:
        setattr(owner, prop, value) if not prop.startswith("[") else owner.__setitem__(prop[2:-2], value)
    else:
        getattr(owner, prop)[index] = value
    owner.keyframe_insert(prop, index=index, frame=frame)
    ad = owner.id_data.animation_data
    path = prop if owner == owner.id_data else owner.path_from_id(prop)
    for curve in action_curves(ad.action, ad.action_slot):
        if curve.data_path == path and index in (-1, curve.array_index):
            for k in curve.keyframe_points:
                if k.co.x == frame:
                    k.interpolation = kind


def window(owner, prop, index, name, keys, default=0.0):
    """Hold the last value to the shot end and key the default just outside the shot."""
    s, e = START[name]
    key(owner, prop, s - 1, default, index)
    for f, v in keys:
        key(owner, prop, s + f, v, index)
    key(owner, prop, e, keys[-1][1], index)
    key(owner, prop, e + 1, default, index)


def idle(owner, prop, index, freeze, amp=math.radians(1)):
    """A LINEAR +-amp zigzag every 30 frames that crosses zero on the rest snap, held still over the freeze windows."""
    phase = START["rest"][0] + 21 + 15
    def wave(f):
        return amp * (1 - 4 * abs((f - phase) / 60 % 1 - 0.5))
    keys = {f: wave(f) for f in range(phase % 30, frame + 31, 30) if not any(a <= f <= b for a, b in freeze)}
    for a, b in freeze:
        keys[a] = keys[b] = wave(a)
    for f, v in sorted(keys.items()):
        key(owner, prop, f, v, index)


def armature(name, bones, location):
    arm = bpy.data.armatures.new(name)
    rig = bpy.data.objects.new(name, arm)
    bpy.context.scene.collection.objects.link(rig)
    rig.location = location
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for bone, head, tail, parent in bones:
        eb = arm.edit_bones.new(bone)
        eb.head, eb.tail = head, tail
        eb.parent = arm.edit_bones.get(parent) if parent else None
    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in rig.pose.bones:
        pb.rotation_mode = "XYZ"
    return rig


def fixture():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = FPS, 1.0
    scene.frame_start, scene.frame_end = 1, frame - 1
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, -0.025), scale=(20, 20, 0.05))  # a sole can sink right through
    bpy.context.object.name = "Floor"
    rig = armature("Rig", [("Lowertorso", (0, 0, 0.5), (0, 0, 0.9), None), ("Head", (0, 0, 0.9), (0, 0, 1.2), "Lowertorso"),
                           ("Arm", (0.3, 0, 0.85), (0.7, 0, 0.85), "Lowertorso"),
                           ("Foot.L", (0.15, 0, 0.1), (0.15, 0.15, 0.1), None), ("Foot.R", (-0.15, 0, 0.1), (-0.15, 0.15, 0.1), None)],
                   (0, 0, 0))
    rig.hide_render = True  # as episode rigs often are: the meshes it owns put it on screen
    for side, x in (("L", 0.15), ("R", -0.15)):  # Shoe.L is bone-parented, Shoe.R is skinned like the Blocky rig
        bpy.ops.mesh.primitive_cube_add(size=1)
        shoe = bpy.context.object
        shoe.name, shoe.scale = f"Shoe.{side}", (0.1, 0.2, 0.1)
        if side == "L":
            shoe.parent, shoe.parent_type, shoe.parent_bone = rig, "BONE", "Foot.L"
        else:
            shoe.parent = rig
            shoe.modifiers.new("Armature", "ARMATURE").object = rig
            shoe.vertex_groups.new(name="Lowertorso").add(range(8), 0.5, "REPLACE")
            shoe.vertex_groups.new(name="Foot.R").add(range(8), 0.5, "REPLACE")
        bpy.context.view_layer.update()
        shoe.matrix_world.translation = (x, 0.075, 0.05)
    bpy.ops.mesh.primitive_cube_add(size=0.1)  # a render-hidden costume swap's shoe, 50 mm under the floor: never the sole
    ghost = bpy.context.object
    ghost.name, ghost.hide_render = "GhostShoe.L", True
    ghost.parent, ghost.parent_type, ghost.parent_bone = rig, "BONE", "Foot.L"
    bpy.context.view_layer.update()
    ghost.matrix_world.translation = (0.15, 0.075, -0.1)
    for name, x, y, z0, z1 in (("Ledge", 0.15, 3.075, 0.13, 0.3), ("Beam", -0.15, 1.575, 0.11, 0.14)):  # the overhang shot's
        bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, (z0 + z1) / 2), scale=(0.1, 0.3, z1 - z0))
        bpy.context.object.name = name  # the cast starts inside the Ledge; the Beam lies wholly between sole and ankle
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0.15, 3.075, 0.05), rotation=(math.radians(10), 0, 0),
                                    scale=(0.1, 0.02, 0.6))  # a fin 80 degrees steep through the Ledge foot: no floor
    bpy.context.object.name = "Fin"
    alt = bpy.data.objects["Shoe.R"].copy()  # a skin outside the depsgraph would be its unposed cage
    alt.name, skip = "AltShoe.R", bpy.data.collections.new("Excluded")
    scene.collection.children.link(skip)
    skip.objects.link(alt)
    bpy.context.view_layer.layer_collection.children["Excluded"].exclude = True
    bpy.ops.mesh.primitive_plane_add(size=0.2, location=(-0.15, 0.075, 0.002))  # a hem the shin dominates hangs by the sole
    cuff = bpy.context.object
    cuff.name, cuff.parent = "Cuff.R", rig
    cuff.matrix_parent_inverse = rig.matrix_world.inverted()
    cuff.modifiers.new("Armature", "ARMATURE").object = rig
    cuff.vertex_groups.new(name="Lowertorso").add(range(4), 0.9, "REPLACE")
    cuff.vertex_groups.new(name="Foot.R").add(range(4), 0.1, "REPLACE")
    rig2 = armature("Rig2", [("Body", (0, 0, 0.3), (0, 0, 1.0), None), ("Arm2", (0, 0, 0.9), (0.4, 0, 0.9), "Body")], (1.6, 1, 0))
    cam_data = bpy.data.cameras.new("Cam")
    cam = bpy.data.objects.new("Cam", cam_data)
    scene.collection.objects.link(cam)
    cam.location, cam.rotation_euler = (0, -6, 1), (math.radians(90), 0, 0)
    scene.camera = cam
    props, hidden = {}, bpy.data.collections.new("Hidden")
    scene.collection.children.link(hidden)
    hidden.hide_render = True
    for name, loc, mode in (("PropE", (1, 0, 1), "XYZ"), ("PropQ", (-1, 0, 1), "QUATERNION"), ("PropB", (0, -12, 1), "XYZ"),
                            ("PropH", (-1, 0, 1.5), "XYZ")):
        props[name] = bpy.data.objects.new(name, None)
        (hidden if name == "PropH" else scene.collection).objects.link(props[name])
        props[name].location, props[name].rotation_mode = loc, mode
    rig3 = armature("Rig3", [("Spin", (0, 0, 0), (0, 0, 0.5), None)], (0, -12, 0))  # renders only through its body
    rig4 = armature("Rig4", [("Bone4", (0, 0, 0), (0, 0, 0.3), None)], (0, -12, 0))  # renders nothing: never frozen
    for r in (rig3, rig4):
        hidden.objects.link(r)
        scene.collection.objects.unlink(r)
    rig3.scale = (0.5, 0.5, 0.5)
    body = bpy.data.objects.new("Rig3Body", bpy.data.meshes.new("Rig3Body"))
    body.data.from_pydata([(0, 0, 0), (0.1, 0, 0), (0, 0.1, 0)], [], [(0, 1, 2)])
    scene.collection.objects.link(body)
    body.parent = rig3
    cam2 = bpy.data.objects.new("Cam2", bpy.data.cameras.new("Cam2"))  # an unused camera's key wrap is not in any shot
    scene.collection.objects.link(cam2)
    key(cam2, "rotation_euler", 1, 0.0, 2)
    key(cam2, "rotation_euler", 50, math.radians(270), 2)
    cam3 = bpy.data.objects.new("Cam3", bpy.data.cameras.new("Cam3"))  # the tail cuts to its own camera
    scene.collection.objects.link(cam3)
    cam3.location, cam3.rotation_euler = cam.location, cam.rotation_euler
    for name, _ in SHOTS:
        scene.timeline_markers.new(name, frame=START[name][0]).camera = cam3 if name == "tail" else cam

    for name, (s, e) in START.items():  # camera dollies at 0.5 m/s in every shot; the leakfix dolly ends on the cut to Cam3
        if name not in {"slam", "hold", "jitter", "static", "talk", "tail"}:
            key(cam, "location", s, -0.3, 0)
            key(cam, "location", e + (name == "leakfix"), -0.3 + 0.5 * (e + (name == "leakfix") - s) / FPS, 0)
    s, e = START["tail"]
    for f in (s, e):
        key(cam3, "location", f, -0.3 + 0.5 * (f - s) / FPS, 0)
    s, e = START["slam"]
    for f, x in ((s, -0.3), (s + 50, 0.2), (e, 0.2)):
        key(cam, "location", f, x, 0)
    s, e = START["jitter"]
    for f in range(s, e + 1):
        key(cam, "location", f, -0.3 + 0.5 * (f - s) / FPS + (0.008 * (-1) ** f if s + 10 <= f <= s + 30 else 0.0), 0)
    s, e = START["hold"]
    for f, x in ((s, -0.4), (s + 150, 0.0), (s + 220, 0.0), (e, 0.4)):
        key(cam, "location", f, x, 0, "BEZIER")
    s, e = START["static"]
    for f in (s, e):
        key(cam, "location", f, -0.3, 0)
    s, e = START["talk"]
    for f, x in ((s, -0.4), (s + 60, 0.0), (s + 90, 0.0), (e, 0.4)):
        key(cam, "location", f, x, 0, "BEZIER")
    rig["Expression"] = 0
    for k, f in enumerate(range(s + 55, s + 96, 5)):  # CONSTANT face swaps keep a held camera alive
        key(rig, '["Expression"]', f, k % 3, kind="CONSTANT")
    s, e = START["pan"]
    for f, deg in ((s, 0), (e, 4 * (e - s)), (e + 1, 0)):  # 240 deg/s constant pan has no angular acceleration
        key(cam, "rotation_euler", f, math.radians(deg), 2)
    s, e = START["glide"]
    for f, x in ((s, 0.0), (e, (e - s) / FPS), (e + 1, 0.0)):  # 1 m/s root glide with planted feet: a skate
        key(rig, "location", f, x, 0)
    s, e = START["hover"]
    for f, x in ((s, 0.0), (e, (e - s) / FPS), (e + 1, 0.0)):  # the same glide with the soles 15 mm up
        key(rig, "location", f, x, 0)
    arm, foot_l, foot_r = rig.pose.bones["Arm"], rig.pose.bones["Foot.L"], rig.pose.bones["Foot.R"]
    window(foot_l, "location", 2, "hover", [(0, 0.015)])
    window(foot_r, "location", 2, "hover", [(0, 0.03)])  # Shoe.R is half-weighted
    s, e = START["swing"]  # still 15 mm up, the foot swings 0.5 m/s in its rig: a step, not a skate
    for f, z, y in ((s, 0.015, 0.0), (e, 0.015, 0.5 * (e - s) / FPS), (e + 1, 0.0, 0.0)):
        key(foot_l, "location", f, z, 2)
        key(foot_l, "location", f, y, 1)
    window(arm, "rotation_euler", 1, "glide", [(0, math.radians(20)), (30, 0.0), (59, math.radians(-20))])
    window(arm, "location", 1, "pop1", [(0, 0.0), (1, 0.3)])
    window(props["PropB"], "location", 0, "offscreen", [(29, 0.0), (30, 0.3)])
    window(props["PropH"], "location", 2, "offscreen", [(39, 1.5), (40, 1.8)], 1.5)
    window(foot_l, "location", 0, "slidewarn", [(10, 0.0), (40, 0.003)])
    s, e = START["static"]
    for f, deg in ((s, 0), (s + 30, 20), (e, 0)):
        key(arm, "rotation_euler", f, math.radians(deg), 0, "BEZIER")
    for f, v in ((1, 0.0), (30, math.radians(40)), (60, 0.0), (61, 0.0)):
        key(arm, "rotation_euler", f, v, 0, "BEZIER")

    window(arm, "location", 1, "pop", [(29, 0.0), (30, 0.3)])
    window(arm, "rotation_euler", 1, "pop", [(29, 0.0), (30, math.radians(179))])  # the head jumps too: both codes
    window(arm, "rotation_euler", 1, "flip", [(29, 0.0), (30, math.radians(179))])
    window(foot_l, "location", 0, "slide", [(10, 0.0), (40, 0.012)])
    for name, rate in (("wobble", 0.0), ("creep", 0.001)):  # the stock leg IK's residual jumps 0.3 mm a frame: a wobble
        s, e = START[name]  # that never adds up to a slide, unless the foot also creeps 1 mm/s
        window(foot_l, "location", 0, name, [(f, rate * f / FPS + 0.00015 * (-1) ** f) for f in range(e - s + 1)])
    s, e = START["skid"]  # heel-first: toe 7 mm up, it flattens while it skids 6 mm, so the toe joins the low band late
    pose = []
    for f in range(e - s + 1):
        u = min(max(f - 10, 0) / 6, 1.0)
        t = math.radians(2.0 * (1 - u))  # about the heel edge, 25 mm behind and 100 mm under the bone head
        pose.append((t, 0.006 * u - 0.025 + 0.025 * math.cos(t) - 0.1 * math.sin(t), 0.025 * math.sin(t) + 0.1 * math.cos(t) - 0.1))
    for prop, index, col in (("rotation_euler", 0, 0), ("location", 1, 1), ("location", 2, 2)):
        window(foot_l, prop, index, "skid", [(f, p[col]) for f, p in enumerate(pose)])
    window(foot_r, "location", 2, "float", [(10, 0.0), (22, 0.03)])
    window(arm, "location", 0, "stepped", [(f, 0.01 * (f // 2)) for f in range(60)])
    window(arm, "rotation_euler", 2, "rest", [(0, math.radians(40)), (20, math.radians(40)), (21, 0.0)])
    s, e = START["euler"]
    for f, deg in ((s + 5, -177), (s + 45, 159), (START["quat"][0] + 10, -41)):  # the second pair spans the cut
        key(props["PropE"], "rotation_euler", f, math.radians(deg), 2)
    s, e = START["quat"]
    for f, q in ((s + 5, Quaternion((1, 0, 0, 0))), (s + 45, -Quaternion((0, 0, 1), math.radians(120)))):
        key(props["PropQ"], "rotation_quaternion", f, q)
    s, e = START["camstep"]
    for f, lens, kind in ((s - 1, 35, "LINEAR"), (s + 29, 35, "CONSTANT"), (s + 30, 25, "LINEAR"), (e, 25, "LINEAR"),
                           (e + 1, 35, "LINEAR")):
        key(cam_data, "lens", f, lens, kind=kind)
    rig["Face"] = 0.0
    s, e = START["face"]
    key(rig, '["Face"]', s + 10, 0.0)
    key(rig, '["Face"]', s + 20, 1.0)

    # idle layers: the Head bone and Rig2's parent empty sway, except in the freezes these shots test
    hold, talk = START["hold"][0], START["talk"][0]
    freeze = [(hold + 150, hold + 220), (talk + 60, talk + 90)]
    whole = [(START[name][0] - 1, START[name][1]) for name in ("stepped", "frozen")]  # from cut - 1: no key on the cut
    idle(rig.pose.bones["Head"], "rotation_euler", 0, freeze + whole)
    # a roll moves no head or tail; in the roll shot Spin rolls 0.01 deg a frame, which float32 acos read as no turn
    roll = START["roll"]
    idle(rig3.pose.bones["Spin"], "rotation_euler", 1, [(talk - 1, START["talk"][1]), (roll[0] - 1, roll[1])])
    spin = next(c for c in action_curves(rig3.animation_data.action, rig3.animation_data.action_slot)
                if c.data_path.endswith('["Spin"].rotation_euler') and c.array_index == 1)
    key(rig3.pose.bones["Spin"], "rotation_euler", roll[1], spin.evaluate(roll[1]) + math.radians(0.01 * 61), 1)
    sway = bpy.data.objects.new("Rig2Idle", None)
    scene.collection.objects.link(sway)
    rig2.parent = sway
    idle(sway, "rotation_euler", 2, freeze)

    lift = bpy.data.objects["Shoe.R"]  # a shape key lifts the skinned sole 20 mm while the Foot.R bone stays put
    lift.shape_key_add(name="Basis")
    block = lift.shape_key_add(name="Lift", from_mix=False)
    for v in block.data:
        v.co.z += 0.2
    window(block, "value", -1, "lift", [(10, 0.0), (14, 1.0)])
    sink = lift.shape_key_add(name="Sink", from_mix=False)  # the sole sinks 80 mm, like a Blocky skin with Fancy Feet off
    for v in sink.data:
        v.co.z -= 0.8
    window(sink, "value", -1, "sink", [(10, 0.0), (14, 1.0)])
    window(sink, "value", -1, "sinkskate", [(0, 0.0), (59, 1.0)])
    shoe_l = bpy.data.objects["Shoe.L"]  # the bone-parented shoe sinks too: no ankle contact, so no slide, only the sink
    window(shoe_l, "location", 2, "sinkskate", [(0, shoe_l.location.z), (59, shoe_l.location.z - 0.08)], shoe_l.location.z)
    s, e = START["sinkskate"]  # a sole sinking 80 mm/s is never steady: the contact is the still Foot.R head; it skates
    for f, x in ((s, 0.0), (e, (e - s) / FPS), (e + 1, 0.0)):
        key(rig, "location", f, x, 0)
    window(rig.pose.bones["Lowertorso"], "location", 1, "stutter", [(29, 0.0), (30, 0.3)])  # it and its children pop
    tag2 = bpy.data.objects.new("Tag2", None)  # then a second off-screen part of the rig alone: the same stutter
    scene.collection.objects.link(tag2)
    tag2.parent, tag2.location = rig, (5, 0, 1.0)
    window(tag2, "location", 1, "stutter", [(30, 0.0), (31, 0.3)])
    tag = bpy.data.objects.new("Tag", None)  # an off-screen empty the rig carries pops worst, and only warns
    scene.collection.objects.link(tag)
    tag.parent, tag.parent_type, tag.parent_bone = rig, "BONE", "Lowertorso"
    bpy.context.view_layer.update()
    tag.matrix_world.translation = (5, 0, 0.5)
    base = tag.location.y
    window(tag, "location", 1, "stutter", [(29, base), (30, base + 0.3)], base)
    window(foot_l, "location", 1, "overhang", [(0, 3.0)])  # the feet step under the Ledge and the half-weighted Beam
    window(foot_r, "location", 1, "overhang", [(0, 3.0)])
    s, e = START["sinkoff"]  # a 6 m/s dolly: Foot.R's sole enters the frame on the last two frames only (too brief for a
    key(cam, "location", s, -3.437 - 0.1 * (e - s), 0)  # fail) and Foot.L's never does (35 mm lens, 6 m away)
    key(cam, "location", e, -3.437, 0)
    window(sink, "value", -1, "sinkoff", [(10, 0.0), (14, 1.0)])  # Foot.R sinks to the end; Foot.L only off screen
    z0 = shoe_l.location.z
    window(shoe_l, "location", 2, "sinkoff", [(12, z0), (32, z0 - 0.08), (36, z0 - 0.08), (56, z0)], z0)
    s, e = START["air"]  # feet held 0.3 m up while the rig glides: the ankles hold height but touch nothing
    for f, x in ((s, 0.0), (e, (e - s) / FPS), (e + 1, 0.0)):
        key(rig, "location", f, x, 0)
    window(foot_l, "location", 2, "air", [(0, 0.3)])
    window(foot_r, "location", 2, "air", [(0, 0.3)])
    s, e = START["propstutter"]  # props no rig owns pop together: one finding per top-most ancestor no rig owns
    def empty(name, parent, at):
        ob = bpy.data.objects.new(name, None)
        scene.collection.objects.link(ob)
        ob.parent, ob.location = parent, at
        return ob
    crate = empty("Crate", empty("Cart", None, (-0.8, 1, 0.5)), (0, 0, 0))  # the unkeyed Cart is the root
    key(empty("Lid", crate, (0, 0, 0.2)), "location", s, 0.2, 2)  # keyed, so audited: it rides the Crate's jump
    tail = empty("Tail", crate, (-9, 0, 0))  # off screen, it jumps worst and only warns
    patch = bpy.data.objects.new("Patch", bpy.data.meshes.new("Patch"))  # the rig's through its Armature modifier,
    scene.collection.objects.link(patch)  # so each pin is its own root
    patch.location = (0.4, 1, 1.4)
    patch.modifiers.new("Armature", "ARMATURE").object = rig
    for ob in (crate, tail, empty("Barrel", None, (0.8, 1, 0.5)), empty("Pin1", patch, (-0.1, 0, 0)),
               empty("Pin2", patch, (0.1, 0, 0))):
        window(ob, "location", 1, "propstutter", [(29, 0.0), (30, 0.2 if ob == tail else 0.3)])
    window(empty("Late", bpy.data.objects["Cart"], (0, 0, 0.4)), "location", 1, "propstutter", [(30, 0.0), (31, 0.3)])

    s, e = START["leak"]  # staging keyed on the cut, interpolated from 20 frames before it
    prop_l = bpy.data.objects.new("PropL", None)
    scene.collection.objects.link(prop_l)
    prop_l.location = (0.5, 0, 1.2)
    for f, x, kind in ((s + 40, 0.5, "BEZIER"), (e + 1, 1.0, "LINEAR"), (e + 41, 1.38, "LINEAR")):
        key(prop_l, "location", f, x, 0, kind)
    k = action_curves(prop_l.animation_data.action, prop_l.animation_data.action_slot)[0].keyframe_points[1]
    k.handle_left_type = "FREE"  # it eases into the cut and creeps on at a third of its staging pace
    k.handle_left = (e - 6, 1.0 - 7 * 0.0095)
    for f, deg in ((s + 40, 0), (e + 1, 30)):  # at full pace onto the cut, then it stops
        key(arm, "rotation_euler", f, math.radians(deg), 2)
    for f, half in ((s + 40, 240), (e + 1, 265)):  # a 50 deg turn in the hemisphere of the quat shot's last key
        key(props["PropQ"], "rotation_quaternion", f, Quaternion((math.cos(math.radians(half)), 0, 0, math.sin(math.radians(half)))),
            kind="BEZIER")
    for f, deg in ((s + 40, 0), (e + 1, 0.5)):  # under the 1 deg limit: warn
        key(props["PropE"], "rotation_euler", f, math.radians(deg), 0, "BEZIER")
    spin = rig3.pose.bones["Spin"]  # 1 m in the bone's frame of a half-scale rig drifts 0.5 m; off screen: warn
    for f, y in ((s + 40, 0.0), (e + 1, 1.0)):
        key(spin, "location", f, y, 1, "BEZIER")
    prop_c = bpy.data.objects.new("PropC", None)  # steady 0.5 m/s with a waypoint key on the cut: no leak
    scene.collection.objects.link(prop_c)
    prop_c.location = (-0.2, 0, 0.3)
    for f in (s + 40, e + 1, e + 21):
        key(prop_c, "location", f, -0.2 + 0.5 * (f - s - 40) / FPS, 0)
    prop_n = bpy.data.objects.new("PropN", None)  # NLA strips are library motion, not staging
    scene.collection.objects.link(prop_n)
    prop_n.location = (0.6, 0, 0.3)
    for f, x in ((s + 40, 0.6), (e + 1, 1.1)):
        key(prop_n, "location", f, x, 0, "BEZIER")
    action = prop_n.animation_data.action
    prop_n.animation_data.action = None
    prop_n.animation_data.nla_tracks.new().strips.new("staged", s + 40, action).action_slot = action.slots[0]
    s, e = START["leakfix"]  # the same staging held CONSTANT into the cut: a hold key on cut - 1, or a held earlier key
    prop_k = bpy.data.objects.new("PropK", None)
    scene.collection.objects.link(prop_k)
    prop_k.location = (-0.5, 0, 1.2)
    for f, x, kind in ((s + 40, -0.5, "BEZIER"), (e, -0.5, "CONSTANT"), (e + 1, -1.0, "LINEAR")):
        key(prop_k, "location", f, x, 0, kind)
    for f, deg, kind in ((s + 40, 30, "CONSTANT"), (e + 1, 0, "LINEAR")):
        key(arm, "rotation_euler", f, math.radians(deg), 2, kind)

    s, e = START["nla"]
    key(rig2.pose.bones["Arm2"], "rotation_euler", 1, math.radians(30), 0)
    key(rig2.pose.bones["Arm2"], "rotation_euler", 10, math.radians(30), 0)
    action = rig2.animation_data.action
    rig2.animation_data.action = None
    strip = rig2.animation_data.nla_tracks.new().strips.new("pose", s, action)
    strip.action_slot = action.slots[0]
    strip.repeat = 3
    strip.extrapolation = "NOTHING"
    assert strip.frame_end == s + 27, strip.frame_end
    return scene


F = ("fail", True)
EXPECTED = {  # shot -> [(code, first allowed frame offset, last allowed frame offset, severity, on_screen)]; others clean
    "pop": [("POSE_POP", 30, 30, *F), ("ROT_FLIP", 30, 30, *F)], "flip": [("ROT_FLIP", 30, 30, *F)], "slide": [("FOOT_SLIDE", 10, 40, *F)],
    "float": [("FOOT_FLOAT", 20, 25, *F)], "stepped": [("STEPPED_MOTION", 1, 10, *F)], "rest": [("REST_POSE", 21, 21, *F)],
    "nla": [("REST_POSE", 28, 28, *F)], "euler": [("KEY_WRAP", 5, 5, *F), ("KEY_WRAP", 45, 45, *F)],
    "quat": [("KEY_WRAP", 0, 0, *F), ("KEY_WRAP", 5, 5, *F)],
    "camstep": [("CAMERA_STEP", 30, 30, *F)], "slam": [("CAMERA_JERK", 51, 51, *F)],
    "face": [("FACE_SELECTOR_INTERP", 10, 10, *F)], "hold": [("DEAD_HOLD", 140, 160, *F)],
    "jitter": [("CAMERA_JITTER", 8, 32, *F)], "pop1": [("POSE_POP", 1, 1, *F)],
    "offscreen": [("POSE_POP", 30, 30, "warn", False), ("POSE_POP", 40, 40, "warn", False)],
    "static": [("STATIC_CAMERA", 0, 0, "warn", True)], "slidewarn": [("FOOT_SLIDE", 10, 40, "warn", True)],
    "glide": [("FOOT_SLIDE", 0, 3, *F)] * 2, "hover": [("FOOT_SLIDE", 0, 3, *F)] * 2,
    "talk": [("RIG_FROZEN", 0, 0, "warn", False)] + [("RIG_FROZEN", 60, 60, "warn", True)] * 2,
    "frozen": [("RIG_FROZEN", 0, 0, *F)], "lift": [("FOOT_FLOAT", 14, 16, *F)],
    "leak": [("CUT_LEAK", 59, 59, "warn", True)] + [("CUT_LEAK", 59, 59, *F)] * 3 + [("CUT_LEAK", 59, 59, "warn", False)],
    "sink": [("FOOT_SINK", 11, 14, *F)], "sinkskate": [("FOOT_SLIDE", 1, 3, *F)] + [("FOOT_SINK", 7, 9, *F)] * 2,
    "stutter": [("POSE_POP", 30, 30, *F)], "sinkoff": [("FOOT_SINK", 11, 14, "warn", True), ("FOOT_SINK", 14, 16, "warn", False)],
    "propstutter": [("POSE_POP", 30, 30, *F)] * 4 + [("POSE_POP", 31, 31, *F)],  # Late, a frame after: its own
    "creep": [("FOOT_SLIDE", 290, 310, *F)], "skid": [("FOOT_SLIDE", 10, 17, *F)],
}
FINDING_KEYS = {"code", "severity", "frame", "shot", "object", "bone", "value", "limit", "unit", "on_screen", "detail"}


def test_glitch_fixture():
    scene = fixture()
    scene.frame_set(7)
    report = audit_motion(scene=scene)
    assert {"tool", "version", "blend", "blend_sha256", "scene", "fps", "range", "step", "thresholds", "shots", "findings",
            "summary", "status", "allowed"} == set(report), sorted(report)
    assert report["allowed"] == {"holds": [], "glides": [], "snaps": []}, report["allowed"]
    assert report["tool"] == "kreelux.motion_audit" and report["version"] == 1 and report["fps"] == FPS
    assert [s["id"] for s in report["shots"]] == [name for name, _ in SHOTS]
    by_shot = {}
    for f in report["findings"]:
        assert set(f) - {"objects"} == FINDING_KEYS, f  # objects: only when one finding covers several parts
        by_shot.setdefault(f["shot"], []).append(f)
    problems = []
    for shot, _ in SHOTS:
        start, want = START[shot][0], EXPECTED.get(shot, [])
        got = sorted(by_shot.get(shot, []), key=lambda f: f["frame"])
        if len(got) != len(want) or any(
                (f["code"], f["severity"], f["on_screen"]) != (code, sev, seen) or not start + lo <= f["frame"] <= start + hi
                for f, (code, lo, hi, sev, seen) in zip(got, want)):
            problems.append((shot, [(f["code"], f["frame"] - start, f["severity"], f["object"], f["bone"], f["value"]) for f in got]))
    assert not problems, problems
    measured = {f["shot"]: f["value"] for f in report["findings"]}
    # Shoe.R is half-weighted to Foot.R, so blend skinning lifts the sole 15 mm of the bone's 30 mm
    assert abs(measured["slide"] - 0.012) < 0.001 and abs(measured["float"] - 0.015) < 0.001, measured
    assert abs(measured["slidewarn"] - 0.003) < 0.0005 and measured["pop1"] == 0.3, measured
    assert abs(measured["creep"] - 0.006) < 0.0005 and abs(measured["skid"] - 0.006) < 0.0005, measured
    wobble = audit_motion(scene=scene, shot_ids="^wobble$", thresholds={"slide_band_m": 0.0})  # the band keeps it quiet
    assert [(f["code"], f["severity"]) for f in wobble["findings"]] == [("FOOT_SLIDE", "fail")], wobble["findings"]
    assert {(f["object"], f["bone"]) for f in by_shot["glide"]} == {("Rig", "Foot.L"), ("Rig", "Foot.R")}, by_shot["glide"]
    assert {f["object"]: f["on_screen"] for f in by_shot["talk"]} == {"Rig": True, "Rig2": True, "Rig3": False}, by_shot["talk"]
    assert by_shot["frozen"][0]["object"] == "Rig"
    assert abs(measured["lift"] - 0.02) < 0.001, measured  # the evaluated skin, shape key included
    assert abs(measured["sink"] - 0.08) < 0.001 and by_shot["sink"][0]["bone"] == "Foot.R", by_shot["sink"]
    assert {(f["code"], f["bone"]) for f in by_shot["sinkskate"]} == {
        ("FOOT_SINK", "Foot.R"), ("FOOT_SINK", "Foot.L"), ("FOOT_SLIDE", "Foot.R")}, by_shot["sinkskate"]
    pop = by_shot["stutter"][0]  # Lowertorso, Head, Arm and Tag jump together, then Arm: one finding, worst value, the count
    assert pop["object"] == "Rig" and pop["bone"] is None and pop["unit"] == "m/s2" and abs(pop["value"] - 0.6 * FPS ** 2) < 0.1 \
        and pop["detail"].startswith("4 POSE_POPs") and "worst Tag:" in pop["detail"], pop
    assert "objects" not in pop, pop  # Tag is off screen and only warns, so the rig's name says it all
    props = {f["object"]: f for f in by_shot["propstutter"]}  # Crate, Lid and Tail under Cart; Barrel; each pin alone
    assert set(props) == {"Cart", "Barrel", "Pin1", "Pin2", "Late"} and abs(props["Cart"]["value"] - 0.5 * FPS ** 2) < 0.1 \
        and props["Cart"]["detail"].startswith("3 POSE_POPs on this object and its children; worst Tail:"), props
    assert props["Cart"]["objects"] == ["Crate", "Lid"] and "objects" not in props["Barrel"], props
    leak = {(f["object"], f["bone"]): (f["unit"], f["value"]) for f in by_shot["leak"]}
    assert leak[("PropL", None)][0] == "m" and leak[("PropL", None)][1] > 0.45, leak
    assert leak[("Rig", "Arm")][0] == "deg" and leak[("Rig", "Arm")][1] > 25, leak
    assert leak[("PropQ", None)][0] == "deg" and leak[("PropQ", None)][1] > 45 and leak[("PropE", None)][1] < 1, leak
    assert leak[("Rig3", "Spin")][0] == "m" and 0.45 < leak[("Rig3", "Spin")][1] <= 0.5, leak  # world metres
    assert report["status"] == "fail" and report["summary"]["fail"] == sum(w[3] == "fail" for v in EXPECTED.values() for w in v)
    assert all(s["moving_fraction"] >= 0.8 for s in report["shots"] if s["id"] != "static"), report["shots"]
    assert scene.frame_current == 7, scene.frame_current

    s, e = START["pop"]
    draft = {"id": "D1", "scene": scene.name, "camera": None, "start": s, "end": e}  # filtered out before it resolves
    manifest = audit_motion(shots={"shots": [{"id": "M1", "scene": scene.name, "camera": "Cam", "start": s, "end": e}, draft]},
                            shot_ids="^M1$")
    assert [(f["code"], f["frame"], f["shot"]) for f in manifest["findings"]] == [("POSE_POP", s + 30, "M1"),
                                                                                  ("ROT_FLIP", s + 30, "M1")], manifest["findings"]
    s, e = START["hold"]
    allowed = audit_motion(scene=scene, shot_ids="^hold$", allow_holds=[(s + 100, s + 250)])
    assert allowed["findings"] == [] and allowed["status"] == "pass", allowed["findings"]
    s, e = START["frozen"]
    snapped = [audit_motion(scene=scene, shot_ids="^slam$", allow_snaps=w)["summary"]["by_code"].get("CAMERA_JERK", 0)
               for w in ((), [(0, 10 ** 6)])]
    assert snapped[0] and not snapped[1], snapped
    allowed = audit_motion(scene=scene, shot_ids="^frozen$", allow_holds=[(s, e)])
    assert allowed["findings"] == [] and allowed["allowed"]["holds"] == [[s, e]], allowed
    s, e = START["glide"]  # a story glide passes only inside its window and for the rigs it names
    allowed = audit_motion(scene=scene, shot_ids="^glide$", allow_glides=[(s, e, "^Rig$")])
    assert allowed["findings"] == [] and allowed["allowed"]["glides"] == [[s, e, "^Rig$"]], allowed
    other = audit_motion(scene=scene, shot_ids="^glide$", allow_glides=[(s, e, "^Rig2$"), (s + 30, e, None)])
    assert [f["code"] for f in other["findings"]] == ["FOOT_SLIDE"] * 2, other["findings"]
    s, e = START["hover"]
    assert audit_motion(scene=scene, shot_ids="^hover$", allow_glides=[(s, e, None)])["findings"] == []
    s, e = START["lift"]
    allowed = audit_motion(scene=scene, shot_ids="^lift$", allow_glides=[(s, e, None)])
    assert [f["code"] for f in allowed["findings"]] == ["FOOT_FLOAT"], allowed["findings"]
    try:
        audit_motion(scene=scene, thresholds={"pop_m": 1})
    except ValueError:
        pass
    else:
        raise AssertionError("unknown threshold accepted")


def test_distant_contact():
    # A nonuniform support 680 m from the origin once added ~0.06 mm of phantom drift per frame.
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.frame_end = 414
    bpy.ops.mesh.primitive_cube_add(size=1, location=(680, -65, -0.025))
    floor = bpy.context.object
    floor.scale = (1.7, 10, 0.05)
    rig = armature("Rider", [("Foot.L", (0, 0, 0), (0, 0.1, 0), None)], (680, -65, 0))
    bpy.ops.object.camera_add(location=(680, -65, 3))
    scene.camera = bpy.context.object

    def slides():
        return [f for f in audit_motion(scene=scene)["findings"] if f["code"] == "FOOT_SLIDE"]

    stationary = slides()
    assert not stationary, stationary
    # A distant foot can also stand on a wide floor at the world origin.
    bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, -0.025))
    wide = bpy.context.object
    wide.scale = (1300, 200, 0.025)
    floor.hide_set(True)
    stationary = slides()
    assert not stationary, stationary
    bpy.data.objects.remove(wide, do_unlink=True)
    floor.hide_set(False)
    for obj in (floor, rig):
        key(obj, "location", 1, 680, 0)
        key(obj, "location", 414, 680.25, 0)
    carried = slides()
    assert not carried, carried
    foot = rig.pose.bones["Foot.L"]
    key(foot, "location", 1, 0, 0)
    key(foot, "location", 414, 0.012, 0)
    shifted = slides()
    assert len(shifted) == 1 and abs(shifted[0]["value"] - 0.012) < 0.0005, shifted


def test_new_video(root):
    """Clyde is made of objects, as a Three.js take brings him in; Mom is an armature. She waves unless all stop."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps, scene.frame_end = 24, 288
    parts = {}
    for name, parent, at in (("CLYDE_ROOT", None, (-0.5, 0, 0)), ("CLYDE_torso", "CLYDE_ROOT", (0, 0, 1)),
                             ("CLYDE_armR", "CLYDE_torso", (0.3, 0, 0.4))):
        part = parts[name] = bpy.data.objects.new(name, None)
        scene.collection.objects.link(part)
        part.parent, part.location = parts.get(parent), at
    mom = armature("MOM", [("Uppertorso", (0, 0, 0.5), (0, 0, 1), None),
                           ("Arm", (0.3, 0, 1), (0.7, 0, 1), "Uppertorso")], (0.5, 0, 0))
    box = bpy.data.objects.new("Toy_Chest", None)   # a chest is nobody, however long it rests
    scene.collection.objects.link(box)
    key(box, "location", 1, 0, 0)
    bpy.ops.object.camera_add(location=(0, -6, 1), rotation=(math.radians(90), 0, 0))
    cam = scene.camera = bpy.context.object

    def wave(owner, spans, fast=True):  # 60 or 4 degrees a second, still between the spans
        angle, turn = 0.0, 1
        for a, b in spans:
            key(owner, "rotation_euler", a, angle, 0)
            for f in range(a + 12, b + 1, 12):
                angle, turn = angle + turn * math.radians(30 if fast else 2), -turn
                key(owner, "rotation_euler", f, angle, 0)
    arm, moms = parts["CLYDE_armR"], mom.pose.bones["Arm"]
    # hold: 97-109 is 0.5 s and 121-137 is 0.67 s without any movement. The camera travels up to 96 and again from 193.
    wave(arm, [(1, 25), (85, 97), (109, 121), (137, 197), (257, 281)])
    wave(moms, [(1, 97), (109, 121), (137, 281)])
    for f, x in ((1, 0), (96, 0.5), (97, 0), (192, 0), (193, 0), (288, 0.5)):
        key(cam, "location", f, x, 0)
    shots = [{"id": i, "camera": cam.name, "start": a, "end": b}
             for i, a, b in (("pose", 1, 96), ("hold", 97, 192), ("short", 193, 280))]
    new = {"STOPPED_PICTURE", "LONG_POSE", "HERO_STILL"}

    def audit(rules, table="", shots=shots, **options):
        story = root / "Episode/01_formula/beat-table.md"
        story.parent.mkdir(parents=True, exist_ok=True)
        story.write_text(f"Rules: {rules}\n\n{table}")
        bpy.ops.wm.save_as_mainfile(filepath=str(root / "Episode/shot.blend"))
        report = audit_motion(scene=scene, shots=shots, **options)
        return report, {f["code"]: f for f in report["findings"] if f["code"] in new | {"DEAD_HOLD"}}

    report, found = audit("new", hero="CLYDE")
    stop = found["STOPPED_PICTURE"]
    assert (stop["severity"], stop["shot"], stop["frame"], stop["limit"]) == ("fail", "hold", 121, 0.5), stop
    assert abs(stop["value"] - 16 / 24) < 0.01 and found["DEAD_HOLD"]["frame"] == 97, found   # 0.5 s is still allowed
    poses = [f for f in report["findings"] if f["code"] == "LONG_POSE"]
    assert not poses, poses   # Clyde rests over 25-85 and 197-257, 2.5 s each: just allowed
    hero = report["hero"]
    assert hero["object"] == "CLYDE" and 40 < hero["value"] < 60 and hero["seconds"] > 11, hero
    assert found["HERO_STILL"]["severity"] == "warn" and found["HERO_STILL"]["limit"] == 60, found
    assert "wants 85%" in next(f["detail"] for f in report["findings"] if f["code"] == "STATIC_CAMERA")
    mom_only = audit("new", hero="MOM")[0]
    assert mom_only["hero"]["object"] == "MOM" and mom_only["hero"]["value"] > 60
    assert "HERO_STILL" not in mom_only["summary"]["by_code"]
    assert audit("new", hero="Clyde")[0]["hero"] == hero   # the plan writes the name the ordinary way
    said = StringIO()
    with redirect_stdout(said):
        nobody = audit("new", hero="Dad")[0]
    assert "hero" not in nobody and "Dad" in said.getvalue() and "CLYDE, MOM" in said.getvalue(), said.getvalue()

    for f in (37, 49, 61, 73, 85):   # he starts again 4 frames later, after 2.67 s
        key(arm, "rotation_euler", f, arm.rotation_euler[0], 0)
    rest = arm.animation_data.action
    for curve in action_curves(rest, arm.animation_data.action_slot):
        held = curve.evaluate(25)
        for k in curve.keyframe_points:
            if 25 <= k.co.x <= 85:
                k.co.y = held
            if k.co.x == 85:
                k.co.x = 89
        curve.update()
    report, found = audit("new")
    pose = found["LONG_POSE"]
    assert (pose["severity"], pose["shot"], pose["object"], pose["frame"]) == ("warn", "pose", "CLYDE", 25), pose
    assert abs(pose["value"] - 64 / 24) < 0.01 and pose["limit"] == 2.5, pose

    reason = "| Exception | Reason |\n| --- | --- |\n| longest-stop | Everyone holds their breath |\n"
    report, found = audit("new", reason)
    assert "STOPPED_PICTURE" not in found and found["LONG_POSE"], found
    scene.render.fps = 12   # the same stop lasts 1.33 s, long enough for a DEAD_HOLD fail
    report, found = audit("new", reason, shots=shots[1:2])
    dead = [(f["severity"], f["value"]) for f in report["findings"] if f["code"] == "DEAD_HOLD"]
    assert dead == [("warn", 1.0), ("warn", 1.333333)] and report["status"] == "pass", report["findings"]
    assert audit("new")[1]["STOPPED_PICTURE"]["severity"] == audit("old")[1]["DEAD_HOLD"]["severity"] == "fail"
    scene.frame_end = 241 * 12   # a long film: the new number is a note, the older rule still decides
    report, found = audit("new")
    assert (found["STOPPED_PICTURE"]["severity"], found["DEAD_HOLD"]["severity"]) == ("warn", "fail"), found
    scene.render.fps, scene.frame_end = 24, 288
    assert "STOPPED_PICTURE" not in audit("new", allow_holds=[(121, 137)])[1]
    bpy.ops.wm.save_as_mainfile(filepath=str(root / "loose.blend"))   # no episode, so no film to judge
    assert not new & set(audit_motion(scene=scene, shots=shots)["summary"]["by_code"])
    report, found = audit("old")
    assert not new & set(found) and "hero" not in report, found
    assert [f["value"] for f in report["findings"] if f["code"] == "DEAD_HOLD"] == [0.5, 0.666667], report["findings"]
    assert "long-take profile wants 95%" in next(f["detail"] for f in report["findings"] if f["code"] == "STATIC_CAMERA")

    # Without Mom only Clyde's shoulder turns, about its own point. That is acting, but an older video keeps DEAD_HOLD.
    alone = dict(shots=[{"id": "alone", "camera": cam.name, "start": 137, "end": 192}], rigs="nobody")
    assert audit("old", **alone)[1]["DEAD_HOLD"]["severity"] == "fail"
    report, found = audit("new", **alone)
    assert not {"STOPPED_PICTURE", "DEAD_HOLD"} & set(found), found
    # A sea with its waves as shape keys. The middle of the big mesh lies behind the camera.
    bpy.ops.mesh.primitive_plane_add(size=40, location=(0, -8, 0))
    sea = bpy.context.object
    sea.shape_key_add(name="Basis")
    sea.shape_key_add(name="Wave").data[0].co.z = 1
    for f, value in ((121, 0), (137, 1)):
        key(sea.data.shape_keys.key_blocks["Wave"], "value", f, value)
    assert audit("old")[1]["DEAD_HOLD"]["value"] == 0.666667 and "STOPPED_PICTURE" not in audit("new")[1]
    sea.location.y = -40   # all of it behind the camera
    assert "STOPPED_PICTURE" in audit("new")[1]


test_distant_contact()
test_glitch_fixture()
with TemporaryDirectory() as tmp:
    test_new_video(Path(tmp).resolve())
print("test_motion_audit OK")

"""Blender 5.2.5 checks for far_detail.py, on the user's own copy of the stock Blocky rig.

blender -b --factory-startup --python-exit-code 1 --python tests/test_far_detail.py -- [--red]

--red breaks the module on purpose and fails unless a check notices each break.
"""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import dress_cast
import far_detail as far
from apply_verified_action import apply_verified_action
from fast_eevee_scene import evaluate_render_graph
from test_dress_cast import stock, unpack_faces
from test_verified_actions import _story_rest

CUTS = dict(ROUGH=60, TRIM=60, SCENERY=80, UNSEEN=True, SHADOW=12)


def build(folder):
    rig = stock()
    scene = bpy.context.scene
    for cut in CUTS:  # checks turn on what they test
        setattr(far, cut, 0)
    dress_cast.dress(rig, dress_cast.LOOKS["jacket_curls"], "day", folder)
    _story_rest(rig)
    apply_verified_action(rig, "Walk_Clean", frame_start=1, fps=24)
    camera = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.rotation_euler = (1.5708, 0, 3.14159)  # looks along -y
    camera.data.lens, camera.data.clip_end = 45, 5000
    scene.render.resolution_x, scene.render.resolution_y = 1080, 1920
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=5, radius=1.5, location=(10, 0, 3))
    ball = bpy.context.object
    park = bpy.data.collections.new("Park")
    scene.collection.children.link(park)
    park.objects.link(ball)
    place(10_000, 10_000)
    row = {"cast": [{"id": "extra", "root": rig.name, "rig": rig.name, "role": "background"}]}
    return rig, ball, dict(id="S", start=1, end=8, audit=row)


def place(near, away):
    """Key the camera so a figure at the origin is `near` pixels tall on the last frame and `away` on the first."""
    camera = bpy.context.scene.camera
    for frame, pixels in ((1, away), (8, near)):
        camera.location = (0, 5.1 / 0.8 * 1920 / pixels + 5.1 / 2, 3)
        camera.keyframe_insert("location", frame=frame)


def inside(shot, look):
    scene, layer = bpy.context.scene, bpy.context.view_layer
    with far.far_detail(scene, layer, shot):
        scene.frame_set(2)
        return look()


def state():
    """Everything the module could leave behind."""
    blocks = {kind: sorted(b.name for b in getattr(bpy.data, kind))
              for kind in ("objects", "meshes", "collections", "scenes", "node_groups")}
    return blocks, sorted((o.name, o.hide_render, o.visible_shadow, o.data.name if o.data else "", sorted(c.name for c in o.users_collection))
                          for o in bpy.data.objects)


def check_decision(rig, ball, shot):
    """Decided on the largest size over the shot, per saver, and never for what the audit names."""
    far.ROUGH, far.SCENERY = 60, 80
    layer = bpy.context.view_layer
    held = lambda: rig.name not in layer.objects
    thin = lambda: len(ball.data.polygons) < 5000
    both = lambda: (held(), thin())
    place(50, 50)
    assert inside(shot, both) == (True, True), "small for the whole shot, yet kept in full"
    place(70, 20)
    assert not inside(shot, held), "simplified though the figure grows past the cut-off at the end of the shot"
    place(50, 50)
    name = rig.name
    hero = {"cast": [{**shot["audit"]["cast"][0], "role": "hero"}]}
    for audit in (hero, {}, {**shot["audit"], "hero": name},
                  {**shot["audit"], "face_actions": [{"actor": name}]},
                  {**shot["audit"], "cue_map": [{"cue": "c", "assets": [rig.children[0].name]}]},
                  {**shot["audit"], "geometry": {"obstacles": [name]}}):
        assert not inside({**shot, "audit": audit}, held), f"simplified what the audit protects: {audit}"
    assert not inside({key: value for key, value in shot.items() if key != "audit"}, held), "ran without an audit"
    for audit in ({"geometry": {"obstacles": [ball.name]}}, {"cue_map": [{"assets": ["Park"]}]}):
        assert not inside({**shot, "audit": audit}, thin), f"thinned what the audit names: {audit}"
    bpy.context.scene.camera.data.dof.focus_object = ball
    assert not inside(shot, thin), "thinned the focus object"
    bpy.context.scene.camera.data.dof.focus_object = None
    rider = bpy.data.objects.new("Rides", None)
    bpy.context.scene.collection.objects.link(rider)
    rig.parent = rider
    assert not inside(shot, held), "held a rig that rides on something"
    rig.parent = None
    bpy.data.objects.remove(rider)
    rest = rig.constraints.new("LIMIT_LOCATION")
    assert not inside(shot, held), "held a rig that is constrained"
    rig.constraints.remove(rest)
    tucked = bpy.data.collections.new("Tucked away")
    tucked.hide_render = True
    bpy.context.scene.collection.children.link(tucked)
    part = next(obj for obj in rig.children if obj.name == "Torso")
    tucked.objects.link(part)
    assert not inside(shot, held), "held a rig with a part its collection hides"
    bpy.data.collections.remove(tucked)
    part.hide_set(True)  # it still renders
    assert not inside(shot, held), "held a rig with a part that only renders"
    part.hide_set(False)
    bakes, far.BAKES = far.BAKES, 3  # its eight frames take four
    assert not inside(shot, held), "baked more poses than allowed"
    far.BAKES = 4
    assert inside(shot, held), "held fewer rigs than allowed"
    far.BAKES = bakes
    cart = bpy.data.objects.new("Carried", None)
    bpy.context.scene.collection.objects.link(cart)
    cart.constraints.new("CHILD_OF").target = rig
    assert not inside(shot, held), "held a rig that something rides on"
    bpy.data.objects.remove(cart)
    far.ROUGH = far.SCENERY = 0
    assert inside(shot, both) == (False, False), "a switch at 0 did not turn its saver off"


def check_grown(rig, ball, shot):
    """What pops up or grows during the shot is as big as it gets, however it is scaled."""
    far.ROUGH, far.SCENERY = 60, 80
    place(40, 40)
    for thing, size in ((ball, 6), (rig.pose.bones["Master"], 2)):
        for frame, scale in ((1, 0.01), (8, size)):
            thing.scale = (scale,) * 3
            thing.keyframe_insert("scale", frame=frame)
    layer = bpy.context.view_layer
    assert not inside(shot, lambda: len(ball.data.polygons) < 5000), "thinned scenery that grows"
    assert not inside(shot, lambda: rig.name not in layer.objects), "held a figure that grows"


def drawn(shot, frame, subframe=0.0):
    """World positions of the figure's drawn trim, part by part in a fixed order."""
    scene, layer = bpy.context.scene, bpy.context.view_layer

    def points(graph):
        found = []
        for item in graph.object_instances:
            if item.object.type == "MESH" and item.show_self and "|" in item.object.name:
                found.append(np.array([item.matrix_world @ v.co for v in item.object.data.vertices]))
        return sorted(found, key=lambda part: (len(part), part[:, 0].mean()))

    with far.far_detail(scene, layer, shot):
        scene.frame_set(frame, subframe=subframe)
        return evaluate_render_graph(scene, layer, points) if not subframe else points(
            bpy.context.evaluated_depsgraph_get())


def same(one, other):
    return len(one) == len(other) and all(
        len(a) == len(b) and np.abs(a - b).max() < 0.002 for a, b in zip(one, other))


def check_held(rig, ball, shot):
    """A held frame draws exactly the pose it holds, steps only between frames, and blurs across no step."""
    place(50, 50)
    far.ROUGH = 0
    full = {frame: drawn(shot, frame) for frame in (3, 5)}
    assert full[3] and not same(full[3], full[5]), "the walk does not move"
    far.ROUGH = 60
    for frame, pose in ((3, 3), (4, 3), (5, 5)):
        assert same(drawn(shot, frame), full[pose]), f"frame {frame} does not show the pose of frame {pose}"
    for frame, subframe, pose in ((4, 0.75, 5), (5, 0.25, 5), (4, 0.25, 3)):  # the ends of a 180 degree shutter
        assert same(drawn(shot, frame, subframe), full[pose]), f"frame {frame + subframe} blurs into another pose"
    far.ROUGH = 0


def check_trim(rig, ball, shot):
    """The detail trim goes and everything else stays; no look's whole part is detail."""
    place(50, 50)
    count = lambda: sum(len(o.data.polygons) for o in rig.children if o.type == "MESH")
    before = count()
    tagged = sum(item.value for o in rig.children if o.type == "MESH"
                 for item in getattr(o.data.attributes.get("kreelux_detail"), "data", ()))
    assert 100 < tagged < before / 4, (tagged, before)
    far.TRIM = 60
    assert inside(shot, count) == before - tagged, "the faces left out are not the tagged ones"
    far.TRIM = 0
    assert inside(shot, count) == before


def check_thin(rig, ball, shot):
    """Far scenery keeps its size and materials on fewer faces, one mesh shared as before; light scenery is let be."""
    place(50, 50)
    ball.data.materials.append(bpy.data.materials.new("paint"))
    twin = bpy.data.objects.new("Twin", ball.data)
    bpy.ops.mesh.primitive_cube_add(location=(-8, 0, 1))
    cube = bpy.context.object
    bpy.context.scene.collection.objects.link(twin)
    twin.location = (-12, 0, 3)
    size, faces, light = ball.dimensions.copy(), len(ball.data.polygons), cube.data
    far.SCENERY = 80

    def look():
        bpy.context.view_layer.update()
        assert ball.data == twin.data, "linked scenery no longer shares its mesh"
        assert len(ball.data.polygons) < faces * 0.3, "not thinned"
        assert (ball.dimensions - size).length < 0.1 and ball.data.materials[:] == [bpy.data.materials["paint"]]
        assert cube.data == light, "thinned light scenery"
    inside(shot, look)
    group = bpy.data.collections.new("Instanced")  # an instancer may show it near: leave it
    group.objects.link(ball)
    empty = bpy.data.objects.new("Instancer", None)
    empty.instance_type, empty.instance_collection = "COLLECTION", group
    bpy.context.scene.collection.objects.link(empty)
    bpy.context.view_layer.update()
    assert inside(shot, lambda: len(ball.data.polygons)) == faces, "thinned a mesh that is also instanced"
    for block in (empty, twin, cube):
        bpy.data.objects.remove(block)
    bpy.data.collections.remove(group)
    far.SCENERY = 0


def check_undone(rig, ball, shot):
    place(50, 50)
    for cut, value in CUTS.items():
        setattr(far, cut, value)
    before = state()
    inside(shot, lambda: None)
    assert state() == before, "a shot left something behind"
    try:
        inside(shot, lambda: 1 / 0)
    except ZeroDivisionError:
        pass
    assert state() == before, "a failed shot left something behind"
    for cut in CUTS:
        setattr(far, cut, 0)


def sun(tilt):
    """A sun leaning `tilt` radians towards +x, so shadows run to -x."""
    key = bpy.data.objects.new("Key", bpy.data.lights.new("Key", "SUN"))
    key.rotation_euler.y = tilt
    bpy.context.scene.collection.objects.link(key)
    return key


def box(name, at, material=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], [],
                     [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
    obj = bpy.data.objects.new(name, mesh)
    obj.location = at
    if material:
        mesh.materials.append(material)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def check_unseen(rig, ball, shot):
    """Only what never shows, itself or by its shadow, is left out, and not if anything seen makes use of it."""
    scene = bpy.context.scene
    place(400, 400)  # at about y 18, looking along -y
    key = sun(1.4)
    shot = {**shot, "shadow_key": key.name}
    floor = box("Floor", (0, 0, -1.1))
    floor.scale = (200, 200, 0.1)
    glow = bpy.data.materials.new("Glow")
    glow.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 1
    away = {name: box(name, (index * 4, 90, 0), glow if name == "Lamp" else None) for index, name in enumerate((
        "Behind", "Lamp", "Cutter", "Parent", "Instanced", "Pair", "Grows", "Crosses", "Jumps", "Secret"))}
    seen = box("Seen", (0, 0, 0))
    sun_side, dark_side = box("Sun side", (22, 0, 1)), box("Dark side", (-22, 0, 1))
    cut = seen.modifiers.new("Cut", "BOOLEAN")
    cut.object = away["Cutter"]
    child = box("Child", (0, 0, 2))
    child.parent = away["Parent"]
    child.matrix_parent_inverse = away["Parent"].matrix_world.inverted()
    child.location = (0, -180, 0)
    partner = box("Partner", (24, 94, 0))
    partner.constraints.new("COPY_ROTATION").target = away["Pair"]
    group = bpy.data.collections.new("Group")
    group.objects.link(away["Instanced"])
    empty = bpy.data.objects.new("Instancer", None)
    empty.instance_type, empty.instance_collection, empty.location = "COLLECTION", group, (0, -90, 0)
    scene.collection.objects.link(empty)
    reach = away["Grows"].modifiers.new("Reach", "ARRAY")  # its own bounds stop short of the view
    reach.use_relative_offset, reach.use_constant_offset = False, True
    reach.constant_offset_displace, reach.count = (-24, -90, 0), 2
    secret = away["Secret"].modifiers.new("Reach", "ARRAY")  # only the render shows it
    secret.show_viewport = False
    for name, spots in (("Crosses", ((1, 90), (4, 90), (5, 0), (6, 90))), ("Jumps", ((1, 40), (4, 40), (5, -40)))):
        for frame, spot in spots:  # one is in view on one frame, the other between two frames
            away[name].location = (0, spot, 0) if name == "Crosses" else (spot, 0, 0)
            away[name].keyframe_insert("location", frame=frame)
    far.UNSEEN = True

    def hidden():
        return {obj.name for obj in scene.objects if obj.hide_render}

    before = hidden()
    gone = inside(shot, hidden) - before
    assert gone >= {"Behind", "Parent", "Pair", "Partner"}, f"kept what never shows: {gone}"
    assert "Dark side" in gone, "kept a thing beside the view whose shadow falls away from it"
    wrong = gone & {"Lamp", "Cutter", "Instanced", "Secret", "Grows", "Crosses", "Jumps", "Seen", "Child", "Floor",
                    "Sun side", ball.name}
    assert not wrong, f"left out {sorted(wrong)}"
    sun_side.visible_shadow = False
    assert "Sun side" in inside(shot, hidden), "kept a thing beside the view that casts no shadow"
    sun_side.visible_shadow = True
    key.data.type = "POINT"
    assert not inside(shot, hidden) - before - {"Sun side"}, "left out casters under a key whose shadows are not worked out"
    key.data.type = "SUN"
    probe = bpy.data.objects.new("Probe", bpy.data.lightprobes.new("Probe", "SPHERE"))
    scene.collection.objects.link(probe)
    assert inside(shot, hidden) == before, "left out what a light probe may show"
    group.objects.link(probe)
    scene.collection.objects.unlink(probe)
    assert inside(shot, hidden) == before, "left out what an instanced light probe may show"
    bpy.data.objects.remove(probe)
    scene.world = bpy.data.worlds.new("Sky")
    scene.world.use_sun_shadow = True
    inner = bpy.data.node_groups.new("Sky", "ShaderNodeTree")
    inner.nodes.new("ShaderNodeTexEnvironment")
    scene.world.node_tree.nodes.new("ShaderNodeGroup").node_tree = inner
    assert not inside(shot, hidden) - before, "left out casters under a sky picture, which may have a sun"
    scene.world.use_sun_shadow = False
    assert "Behind" in inside(shot, hidden), "kept casters under a sky whose sun casts no shadow"
    far.UNSEEN = False
    assert inside(shot, hidden) == before, "the switch did not turn the saver off"


def check_faint(rig, ball, shot):
    """Small things lose their shadow only while the shadow is small too."""
    place(50, 50)
    key = sun(0.5)
    shot = {**shot, "shadow_key": key.name}
    floor = box("Floor", (0, 0, -0.1))
    floor.scale = (500, 500, 0.1)
    small, tall, hero = box("Small", (0, 0, 0.2)), box("Tall", (3, 0, 0.2)), box("Prop", (6, 0, 0.2))
    for obj in (small, tall, hero):
        obj.scale = (0.2, 0.2, 0.2)
    hero["kreelux_hero_prop"] = True
    far.SHADOW = 12
    bright = lambda: {obj.name for obj in (small, tall, hero, floor, ball) if not obj.visible_shadow}
    assert inside(shot, bright) == {"Small", "Tall"}, inside(shot, bright)
    tall.location.z = 9
    assert inside(shot, bright) == {"Small"}, "a thing high up lost a shadow that falls far from it"
    key.rotation_euler.y = 1.55
    assert not inside(shot, bright), "a long shadow from a low sun went"
    far.SHADOW = 0
    key.rotation_euler.y = 0.5
    assert not inside(shot, bright), "the switch did not turn the saver off"


def check_share(rig, ball, shot):
    """Like materials become one; unlike, animated, named and otherwise used ones are let be."""
    def paint(name, red=0.2, roughness=0.5):
        material = bpy.data.materials.new(name)
        shader = material.node_tree.nodes["Principled BSDF"].inputs
        shader["Base Color"].default_value, shader["Roughness"].default_value = (red, 0.2, 0.2, 1), roughness
        ramp = material.node_tree.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[1].position = 0.9
        return material

    names = ("A", "Twin", "Red", "Rough", "Ramped", "Wired", "Keyed", "Driven", "Planned", "Slotted")
    mats = {name: paint(name, 0.9 if name == "Red" else 0.2, 0.9 if name == "Rough" else 0.5) for name in names}
    tree = lambda name: mats[name].node_tree
    ramp = lambda name: next(node for node in tree(name).nodes if node.type == "VALTORGB")
    ramp("Ramped").color_ramp.elements[1].position = 0.5
    tree("Wired").links.new(ramp("Wired").outputs[0], tree("Wired").nodes["Principled BSDF"].inputs["Emission Color"])
    tree("Keyed").nodes["Principled BSDF"].inputs["Roughness"].keyframe_insert("default_value", frame=1)
    tree("Driven").nodes["Principled BSDF"].inputs["Roughness"].driver_add("default_value")
    boxes = {name: box(name, (0, 0, 0), material) for name, material in mats.items()}
    slot = boxes["Slotted"].material_slots[0]
    slot.link = "OBJECT"
    slot.material = mats["Slotted"]
    worn = lambda: {name for name, obj in boxes.items() if obj.data.materials[0] != mats[name]}
    far.SHARE = False
    assert far.share_materials() == 0 and not worn(), "the switch did not turn the saver off"
    far.SHARE = True
    far.share_materials("the plan reads Planned")
    assert worn() == {"Twin"} and boxes["Twin"].data.materials[0] == mats["A"], worn()


def ball_at(name, at, radius=0.5, parent=None):
    """A ball of 1,280 faces, enough for the thinning."""
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=4, radius=radius, location=at)
    obj = bpy.context.object
    obj.name, obj.parent = name, parent
    return obj


def leaves(name, at):
    """1,200 loose cards: thinning them would take leaves away."""
    turn = np.random.default_rng(3)
    spots = turn.normal(scale=0.4, size=(1200, 1, 3)) + turn.normal(scale=0.05, size=(1200, 4, 3))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(spots.reshape(-1, 3).tolist(), [], np.arange(4800).reshape(-1, 4).tolist())
    obj = bpy.data.objects.new(name, mesh)
    obj.location = at
    bpy.context.scene.collection.objects.link(obj)
    return obj


def check_three(rig, ball, shot):
    """A Three.js shot has no audit row: its take, plan and review say what stays whole, the rest gets lighter."""
    place(50, 50)
    far.SCENERY, far.SHADOW, far.UNSEEN = 80, 12, True
    scene = bpy.context.scene
    key = sun(0.5)
    empty = lambda name, at, parent=None: scene.collection.objects.link(obj := bpy.data.objects.new(name, None)) or (
        setattr(obj, "location", at), setattr(obj, "parent", parent), obj)[2]
    dad = empty("DAD", (-8, 0, 0))
    ball_at("DAD_torso", (0, 0, 1), parent=dad)
    empty("DAD_palmL", (1, 0, 1), dad)
    tool = empty("TOOL", (-6.6, 0, 1))  # in his hand, but not on him
    ball_at("Handle", (0, 0, 0), 0.2, tool)
    ball_at("Blade", (1, 0, 0), 0.2, tool)
    ball_at("MOM_torso", (-12, 0, 1))
    for name, x in (("Extra", 4), ("House", 6), ("Named", 14), ("Dressed", 16), ("Judged", 18), ("Seen", 20)):
        ball_at(name, (x, 0, 1))
    tree = leaves("Tree", (24, 0, 1))
    away = box("Away", (0, 400, 0))  # behind the camera
    whole = lambda: {obj.name for obj in scene.objects if obj.type == "MESH" and obj.name in full
                     and len(obj.data.polygons) == full[obj.name]}
    bpy.context.view_layer.update()
    full = {obj.name: len(obj.data.polygons) for obj in scene.objects
            if obj.type == "MESH" and len(obj.data.polygons) >= far.HEAVY and obj.parent != rig}
    take = dict(controls=["DAD_palmL", "House_PALM"])
    owner = dict(id="S", start=1, end=8, camera="Cam", subject="Seen")
    row = dict(id="S", start=1, end=8, scene=scene.name, shadow_key=key.name, hero="Named")
    talk = [dict(type="face", actor="MOM"), dict(type="switch", node="House")]
    judged = [dict(shot="S*", object=["Judg*"]), dict(shot="T9", object="Extra")]
    three = lambda take, events=(), review=(): {**row, "audit": far.stay_whole(
        take, events, dict(added_objects=["Dress*"]), owner, row, review)}
    gone = {"Extra", "House", ball.name}
    assert set(full) - inside(three(take, talk, judged), whole) == gone, inside(three(take, talk, judged), whole)
    assert set(full) - inside(three(take), whole) == gone | {"MOM_torso", "Judged"}, "kept what nobody names"
    assert inside(three(take), lambda: away.hide_render), "drew what never shows"
    scene["kreelux_practicals"] = ["Lamp"]
    assert not inside(three(take), lambda: away.hide_render), "a second lamp's shadows are not worked out"
    del scene["kreelux_practicals"]
    assert not any(far.stay_whole(take, (), {}, owner, row, ()) for take in (
        {}, dict(controls=["House_PALM"]))), "simplified with nobody named"
    assert "Tree" not in inside({**row, "audit": {}}, whole), "the audited route changed"
    assert len(tree.data.polygons) == 1200
    tool.location.x = -4
    assert not inside(three(take), whole) & {"Handle", "Blade"}, "kept what no hand holds"


CHECKS = (check_decision, check_grown, check_held, check_trim, check_thin, check_unseen, check_faint, check_share,
          check_three, check_undone)


def run(check, folder):
    check(*build(folder))


def main():
    with TemporaryDirectory() as directory:
        folder = unpack_faces(directory)
        if "--red" not in sys.argv:
            for check in CHECKS:
                run(check, folder)
                print(f"{check.__name__} passed")
            return
        scene_nodes, walk, swap, measure = far._pose_nodes, far._walk, far._swap, far._measure

        def unscaled(watch):
            for obj, (cut, space, centre, size) in watch.things.items():
                watch.things[obj] = cut, lambda space=space: space().normalized(), centre, size
            measure(watch)
        no_shadow = lambda watch, points: (points.copy(), np.zeros(points.shape[:2]))
        breaks = (
            (check_decision, "_kept", lambda scene, audit: set()),
            (check_decision, "_walk", lambda scene, layer, shot: walk(scene, layer, {**shot, "end": shot["start"]})),
            (check_decision, "_alone", lambda scene, rig: True),
            (check_grown, "_measure", unscaled),
            (check_held, "_pose_nodes", lambda poses, first: scene_nodes(poses, first + 0.5)),
            (check_held, "HOLD", 3),
            (check_trim, "_drop_trim", lambda rig, undo: None),
            (check_thin, "THIN", 0.9),
            (check_thin, "HEAVY", 1),
            (check_unseen, "_walk", lambda scene, layer, shot: walk(scene, layer, {**shot, "end": shot["start"]})),
            (check_unseen, "MARGIN", 20),
            (check_unseen, "Watch", type("NoShadow", (far.Watch,), {"_shadows": no_shadow})),
            (check_unseen, "Watch", type("NoStep", (far.Watch,), {"sides": property(lambda watch: None, lambda *_: None)})),
            (check_unseen, "_hideable", set),
            (check_unseen, "_emits", lambda material: False),
            (check_unseen, "_special", lambda obj: False),
            (check_unseen, "_sky_sun", lambda world: False),
            (check_faint, "Watch", type("NoShadow", (far.Watch,), {"_shadows": no_shadow})),
            (check_faint, "_kept", lambda scene, audit: set()),
            (check_share, "_values", lambda block: 0),
            (check_share, "PRIVATE", far.PRIVATE | {"color_ramp"}),
            (check_three, "SURFACE", 0),
            (check_three, "GRIP", 0),
            (check_three, "THING", 0),
            (check_undone, "_swap", lambda obj, mesh, undo: setattr(obj, "data", mesh)),
        )
        missed = []
        for check, name, broken in breaks:
            good = getattr(far, name)
            setattr(far, name, broken)
            try:
                run(check, folder)
                missed.append(f"{check.__name__} missed a broken {name}")
            except AssertionError as error:
                print(f"{check.__name__} caught a broken {name}: {error}")
            finally:
                setattr(far, name, good)
        assert not missed, missed


main()
print("far detail checks passed")

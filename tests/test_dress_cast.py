"""Blender 5.2.5 checks for the dressed default cast, on the user's own copy of the stock Blocky rig.

blender -b --factory-startup --python-exit-code 1 --python tests/test_dress_cast.py -- [--sheet DIR] [--red]

--red breaks each check's subject on purpose and fails unless the check notices. Every check runs before the
script reports, so one failure does not hide another. Checks 3 and 9 are the slow ones (several minutes).
"""

import argparse
import hashlib
from math import radians
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import dress_cast
import prepreview_geometry as geometry
from apply_verified_action import STARTER_ACTIONS, apply_verified_action
from prepreview_audit import candidate_roots, mesh_candidates
from scaffold_manifest import _mesh_inventory
from test_verified_actions import _open_rig, _story_rest

TOLERANCE = 0.001  # the geometry audit's 1 mm
MARGIN = 0.1  # how far trim may stand off the stock block, in rig units
MAX_TRIANGLES = 40_000
FINISHES = {  # the approved plan's
    "plastic": {"Roughness": 0.35, "Coat Weight": 0.15, "Coat Roughness": 0.15},
    "fabric": {"Roughness": 0.75, "Sheen Weight": 0.35, "Sheen Roughness": 0.5},
    "gloss": {"Roughness": 0.12, "Coat Weight": 0.7, "Coat Roughness": 0.03},
    "decal": {"Roughness": 0.35, "Coat Weight": 0.15, "Coat Roughness": 0.15},
}
GARMENTS = {"chore_jacket": ("jacket", "jacket"), "argyle_sweater": ("sweater", "sweater"),
            "quilted_vest": ("vest", "sleeves")}  # each top's torso and sleeve materials
BARE = {part: name for name, part in dress_cast.PARTS.items()}


def unpack_faces(folder):
    names = {look["face"]["png"] for look in dress_cast.LOOKS.values()}
    with ZipFile(Path.home() / "Downloads" / "Content" / "Roblox HD Faces.zip") as archive:
        for name in archive.namelist():
            if not name.startswith("__MACOSX") and Path(name).name in names:
                (Path(folder) / Path(name).name).write_bytes(archive.read(name))
    return Path(folder)


def stock():
    _open_rig(None)
    return bpy.data.objects["Blocky Rig"]


def rig_state(rig):
    """What dressing must leave alone: bones, rest pose, stock vertices, weights and every Action."""
    def curves(action):
        return [(c.data_path, c.array_index, [tuple(k.co) for k in c.keyframe_points])
                for layer in action.layers for strip in layer.strips for bag in strip.channelbags for c in bag.fcurves]
    return {
        "bones": {b.name: (b.parent and b.parent.name, round(b.length, 5),
                           [round(x, 5) for row in b.matrix_local for x in row]) for b in rig.data.bones},
        "meshes": {o.name: (len(o.data.vertices), [g.name for g in o.vertex_groups],
                            [k.name for k in o.data.shape_keys.key_blocks] if o.data.shape_keys else [])
                   for o in rig.children if o.type == "MESH" and "|" not in o.name},
        "actions": {a.name: hashlib.sha256(repr(curves(a)).encode()).hexdigest() for a in bpy.data.actions},
    }


def dressed(key, faces):
    rig = stock()
    for name in STARTER_ACTIONS:
        _story_rest(rig)
        apply_verified_action(rig, name, frame_start=1, fps=24)
    before = rig_state(rig)
    _story_rest(rig)
    records = dress_cast.dress(rig, dress_cast.LOOKS[key], "day", face_dir=faces)
    bpy.context.view_layer.update()
    return rig, records, before


def pieces(rig):
    return [o for o in rig.children if o.type == "MESH" and "|" in o.name and not o.hide_render]


def visible(rig):
    return [o for o in rig.children if o.type == "MESH" and not o.hide_render]


def evaluated_triangles(obj):
    graph = bpy.context.evaluated_depsgraph_get()
    mesh = obj.evaluated_get(graph).to_mesh()
    mesh.calc_loop_triangles()
    return len(mesh.loop_triangles)


def check_1_pieces(rig, records, **_):
    found = pieces(rig)
    assert len(found) == len(dress_cast.PARTS), [o.name for o in found]
    for obj in found:
        assert obj.parent == rig and obj.parent_type == "BONE" and obj.parent_bone in rig.data.bones, obj.name
        head = obj.name.endswith("| head")  # rigid; the trim on a soft body part follows it through one modifier
        assert [m.name for m in obj.modifiers] == ([] if head else ["Kreelux trim"]), obj.name


def check_2_rig_untouched(rig, before, **_):
    after = rig_state(rig)
    for key in before:
        for name, value in before[key].items():
            assert after[key].get(name) == value, (key, name)
        assert key == "actions" or set(after[key]) == set(before[key]), key


class _Scene:
    tolerance, meters_per_unit, geometry_cache = TOLERANCE, 1.0, None

    def __init__(self):
        self.depsgraph = bpy.context.evaluated_depsgraph_get()

    def object(self, name):
        return bpy.context.scene.objects[name]


def folded(frame, names):
    """The audit's own SELF_FOLD rule: only skinned or keyed meshes are tested."""
    meshes = [frame.mesh(name) for name in names]
    return {m.obj.name for m in meshes
            if (m.obj.data.shape_keys or any(x.type == "ARMATURE" for x in m.obj.modifiers))
            and geometry._folds(m.load(frame.context.depsgraph), TOLERANCE)}


def clearance_faults(rig, frames, stock_folds=frozenset()):
    """What the outfit adds over the bare rig, whose own parts already cross at the neck, shoulders and hips:
    trim through its own part or another outfit piece, or through a part its own part does not already cross."""
    names = [o.name for o in visible(rig)]

    def last(name):  # "Blocky Rig | night | torso" is trim, "Blocky Rig | night | Torso" a later outfit's own body
        return name.rsplit(" | ", 1)[-1]

    def bare(name):
        return BARE.get(last(name), last(name))
    faults = []
    for where, _ in frames:
        frame = geometry._Frame(_Scene())
        faults += [(*where, "SELF_FOLD", name) for name in folded(frame, names) if (*where, name) not in stock_folds]
        meshes = [frame.mesh(name) for name in names]
        hits = {(a.obj.name, b.obj.name) for i, a in enumerate(meshes) for b in meshes[i + 1:]
                if all(ah >= bl and bh >= al for (al, ah), (bl, bh) in zip(a.bounds, b.bounds))
                and geometry._penetrates(a, b, TOLERANCE, frame.context.depsgraph)}
        already = {frozenset(map(bare, pair)) for pair in hits if not any(last(name) in BARE for name in pair)}
        for pair in hits:
            parts = frozenset(map(bare, pair))
            if any(last(name) in BARE for name in pair) and (len(parts) == 1 or parts not in already):
                faults.append((*where, "PENETRATION", *pair))
    return faults


def every_frame(rig, actions=STARTER_ACTIONS):
    scene = bpy.context.scene
    _story_rest(rig)
    scene.frame_set(1)
    yield ("rest", 1), None
    for name in actions:
        _story_rest(rig)
        strip = apply_verified_action(rig, name, frame_start=1, fps=24)
        for number in range(1, int(strip.frame_end) + 1):
            scene.frame_set(number)
            yield (name, number), None


def stock_self_folds():
    rig = stock()
    names = [o.name for o in visible(rig)]
    return {(*where, name) for where, _ in every_frame(rig) for name in folded(geometry._Frame(_Scene()), names)}


def check_3_clearance(rig, stock_folds, **_):
    faults = clearance_faults(rig, every_frame(rig), stock_folds)
    assert not faults, f"{len({f[:2] for f in faults})} frames: {sorted(faults)}"


def hair_under_hat(rig, hair, hat, under_hat=True):
    """The smallest gap between a hair style and a hat, in rig units; 0 or less where they cross."""
    tailor = dress_cast._Tailor(rig, f"{hair} {hat}")
    dress_cast.HAIR[hair](tailor, {"colour": "382622"}, under_hat=under_hat)
    verts, faces, *_ = tailor.pieces.pop("head")
    dress_cast.HEADWEAR[hat](tailor, {"colour": "B0A390", "peak": "A0937F"})
    hat_verts, hat_faces, *_ = tailor.pieces["head"]
    tree = BVHTree.FromPolygons(hat_verts, hat_faces)
    if tree.overlap(BVHTree.FromPolygons(verts, faces)):
        return 0.0
    return min(tree.find_nearest(v)[3] for v in verts)


def check_4_hair_and_hats(rig, under_hat=True, **_):
    gaps = {(hair, hat): hair_under_hat(rig, hair, hat, under_hat)
            for hair in dress_cast.HAIR for hat in dress_cast.HEADWEAR}
    print("  hair under hats, gap in mm:", {" + ".join(k): round(v * 1000, 1) for k, v in gaps.items()})
    assert all(gap > TOLERANCE for gap in gaps.values()), gaps


def check_5_triangles(rig, **_):
    total = sum(map(evaluated_triangles, visible(rig)))
    print("  triangles:", total)
    assert total <= MAX_TRIANGLES, total


def check_6_finishes_and_face(rig, records, look, **_):
    assert dress_cast.FINISHES == FINISHES
    for name in records["meshes"]:
        for material in bpy.data.objects[name].data.materials:
            tag = material.get("kreelux_finish")
            assert tag in dress_cast.FINISHES, (name, material.name, tag)
            for node in material.node_tree.nodes:
                if node.type == "BSDF_PRINCIPLED":
                    for key, value in dress_cast.FINISHES[tag].items():
                        socket = node.inputs[key]
                        assert socket.is_linked or abs(socket.default_value - value) < 1e-5, (material.name, key)
    head = bpy.data.objects["Head"]
    material = next(m for m in head.data.materials if m["kreelux_finish"] == "decal")
    texture = material.node_tree.nodes["Face Texture"]
    assert Path(texture.image.filepath).name == look["face"]["png"] or texture.image.name.startswith(
        look["face"]["png"]), texture.image.name
    reached, queue = set(), [texture]  # the decal still drives the plastic's colour
    while queue:
        node = queue.pop()
        for link in (link for out in node.outputs for link in out.links):
            reached.add((link.to_node.type, link.to_socket.name))
            queue.append(link.to_node)
    assert ("BSDF_PRINCIPLED", "Base Color") in reached, reached
    for socket in ("Specular IOR Level", "Coat Weight"):  # flat ink: a glint must not turn a black eye grey
        assert ("BSDF_PRINCIPLED", socket) in reached, f"the ink is not masked out of {socket}"
    rig.data.pose_position = "REST"
    graph = bpy.context.evaluated_depsgraph_get()
    graph.update()
    middle = head.evaluated_get(graph).matrix_world @ Vector(np.mean([tuple(c) for c in head.bound_box], axis=0))
    covered = set()
    for x in np.linspace(-0.38, 0.38, 9):  # eyes to mouth on the 1.2-unit head
        for z in np.linspace(-0.3, 0.28, 8):
            hit, _, _, _, obj, _ = bpy.context.scene.ray_cast(graph, middle + Vector((x, 4, z)), (0, -1, 0))
            covered.add(obj.name if hit else None)
    rig.data.pose_position = "POSE"
    assert covered == {"Head"}, f"the face is covered by {covered}"


def check_7_records(rig, records, **_):
    (_, found), = mesh_candidates(candidate_roots(bpy.context.scene), bpy.context.scene.objects)
    assert {o.name for o in found if not o.hide_render} == set(records["meshes"]), records["meshes"]
    assert records == dress_cast.records(rig), dress_cast.records(rig)
    surfaces = {name for name in records["required_objects"]}
    assert surfaces and all(bpy.data.objects[name].type == "MESH" for name in surfaces), surfaces


def check_8_silhouette(rig, **_):
    """At rest every evaluated trim vertex is where it was modelled, near its body part and above the floor."""
    tailor = dress_cast._Tailor(rig, "measure")
    rig.data.pose_position = "REST"
    graph = bpy.context.evaluated_depsgraph_get()
    graph.update()
    for obj in pieces(rig):
        part = obj.name.rsplit(" | ", 1)[1]
        if part == "head":
            continue  # hair and hats are the silhouette
        body, shown = tailor.body[part], obj.evaluated_get(graph)
        to_rig = rig.matrix_world.inverted() @ shown.matrix_world
        for modelled, vert in zip(obj.data.vertices, shown.data.vertices, strict=True):
            co = to_rig @ vert.co
            assert (co - modelled.co).length < 1e-4, f"{obj.name} drifts {(co - modelled.co).length * 1000:.1f} mm"
            for k in range(3):
                assert body.lo[k] - MARGIN <= co[k] <= body.hi[k] + MARGIN, (obj.name, tuple(co))
            assert co.z >= 0, f"{obj.name} dips below the floor"
    rig.data.pose_position = "POSE"


def check_10_parts(rig, look, **_):
    """What renders: smoothed bodies, each part in its own colours, and hair that stays under a hat."""
    graph = bpy.context.evaluated_depsgraph_get()

    def role(material):
        return material.name.rsplit(" | ", 1)[-1]

    def colour(name):
        return bpy.data.materials[f"{rig.name} | day | {name}"].node_tree.nodes["Principled BSDF"].inputs["Base Color"]
    torso, sleeve = GARMENTS[look["top"]["style"]]
    painted = {}
    for name in dress_cast.PARTS:
        obj = bpy.data.objects[name]
        mesh = obj.evaluated_get(graph).data
        assert len(mesh.polygons) == len(obj.data.loops), f"{name} is not smoothed"
        faces = sorted((-f.center.z, role(mesh.materials[f.material_index])) for f in mesh.polygons)
        painted[name] = list(dict.fromkeys(r for _, r in faces))  # from the top down
    limbs = {"Arm": [sleeve, "skin"], "Leg": ["jeans", "shoe", "sole"]}
    expected = {"Torso": [torso], "Head": ["face"], **{f"{side} {limb}": roles for limb, roles in limbs.items()
                                                       for side in ("Left", "Right")}}
    assert painted == expected, painted
    for name, hex_rgb in ((torso, look["top"]["colour"]), ("skin", look["skin"]), ("jeans", look["legs"]["colour"]),
                          ("shoe", look["shoes"]["colour"]), ("sole", look["shoes"]["sole"])):
        socket = colour(name)
        assert not socket.is_linked and np.allclose(socket.default_value, dress_cast._linear(hex_rgb)), name
    tree = bpy.data.materials[f"{rig.name} | day | face"].node_tree
    queue, plain = [next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"]], []
    while queue:
        socket = queue.pop()
        if not socket.is_linked:
            plain += [tuple(socket.default_value)] if socket.type == "RGBA" and socket.enabled else []
        queue += [i for link in socket.links for i in link.from_node.inputs]
    skin = dress_cast._linear(look["skin"])
    assert any(np.allclose(c, skin) for c in plain), f"the face's skin is {plain}"
    if look["head"]:
        mesh = trim(rig, "head").data
        hair, hat = ([list(f.vertices) for f in mesh.polygons
                      if role(mesh.materials[f.material_index]).startswith("hair") == want] for want in (True, False))
        verts = [v.co.copy() for v in mesh.vertices]
        tree = BVHTree.FromPolygons(verts, hat)
        assert not tree.overlap(BVHTree.FromPolygons(verts, hair)), "hair crosses the hat"
        gap = min(tree.find_nearest(verts[i])[3] for f in hair for i in f)
        assert gap > TOLERANCE, f"hair is {gap * 1000:.1f} mm from the hat"


def check_11_lean(rig, **_):
    """LEAN's nodes draw what the plain ones do, on bent elbows and knees, without smoothing unseen UVs."""
    lean = {name: bpy.data.node_groups[name] for name in ("Kreelux body", "Kreelux trim")}
    users = [(m, m.node_group.name) for o in rig.children for m in o.modifiers
             if m.type == "NODES" and m.node_group.name in lean]

    def drawn(groups):
        for modifier, name in users:
            body = modifier.properties.inputs.Socket_2.value if name == "Kreelux trim" else None
            modifier.node_group = groups[name]
            if body:
                modifier.properties.inputs.Socket_2.value = body
        shapes = {}
        for frame in (1, 8, 20):
            bpy.context.scene.frame_set(frame)
            graph = bpy.context.evaluated_depsgraph_get()
            for obj in visible(rig):
                mesh = obj.evaluated_get(graph).data
                shapes[frame, obj.name] = [np.array(values, float) for values in (
                    [v.co for v in mesh.vertices], [n.vector for n in mesh.corner_normals],
                    [(f.material_index, f.use_smooth) for f in mesh.polygons])]
                if groups is lean and obj.name in dress_cast.PARTS:
                    assert bool(mesh.uv_layers) == (obj.name == "Head"), f"{obj.name}: {mesh.uv_layers.keys()}"
        return shapes
    _story_rest(rig)
    apply_verified_action(rig, "Climb_Stairs", frame_start=1, fps=24)
    for name, group in lean.items():
        group.name = f"{name} lean"
    dress_cast.LEAN = False
    plain = {"Kreelux body": dress_cast._body_nodes("Kreelux body", "None"), "Kreelux trim": dress_cast._follow_nodes()}
    dress_cast.LEAN = True
    for name in lean:
        plain[name].name, lean[name].name = f"{name} plain", name
    try:
        expected, found = drawn(plain), drawn(lean)
    finally:
        _story_rest(rig)
    for where in expected:
        for what, a, b in zip(("shape", "shading", "paint"), expected[where], found[where]):
            assert a.shape == b.shape and abs(a - b).max() < 1e-4, f"{where}: the {what} differs"


def check_9_sheet(rig, look_name, folder):
    """Front, side and back at phone size, to look at. Not scored."""
    scene = bpy.context.scene
    _story_rest(rig)
    scene.frame_set(1)
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 360, 480, 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    scene.world = bpy.data.worlds.new("Sheet")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.55, 0.57, 0.6, 1)
    sun = bpy.data.objects.new("Sheet sun", bpy.data.lights.new("Sheet sun", "SUN"))
    sun.data.energy = 2.5
    camera = bpy.data.objects.new("Sheet camera", bpy.data.cameras.new("Sheet camera"))
    for obj in (sun, camera):
        scene.collection.objects.link(obj)
    camera.data.type, camera.data.ortho_scale = "ORTHO", 6.6
    scene.camera = camera
    views = []
    for degrees in (0, 90, 180):
        away = Vector((np.sin(radians(degrees)), np.cos(radians(degrees)), 0))  # the rig faces +Y
        camera.location = away * 20 + Vector((0, 0, 2.8))
        camera.rotation_euler = (-away).to_track_quat("-Z", "Y").to_euler()
        sun.rotation_euler = (-(away + Vector((0.5 * away.y, -0.5 * away.x, 0.9)))).to_track_quat("-Z", "Y").to_euler()
        path = Path(folder) / f"{look_name}_{degrees}.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        image = bpy.data.images.load(str(path))
        views.append(np.array(image.pixels[:]).reshape(480, 360, 4))
        path.unlink()
    sheet = bpy.data.images.new("Sheet", 1080, 480)
    sheet.pixels[:] = np.concatenate(views, axis=1).ravel()
    sheet.filepath_raw, sheet.file_format = str(Path(folder) / f"{look_name}.png"), "PNG"
    sheet.save()
    print("  sheet:", sheet.filepath_raw)


def check_second_outfit(rig, faces):
    """A second outfit hides the first, shares the head and leaves the first's paint alone."""
    def paint(name):
        return [m.name for m in bpy.data.objects[name].data.materials]
    first = paint("Torso")
    records = dress_cast.dress(rig, dress_cast.LOOKS["vest_crop"], "night", face_dir=faces)
    day, night = (set(records["wardrobe"][label]) for label in ("day", "night"))
    assert not day & night and "Head" not in day | night and paint("Torso") == first, records
    for label, shown, hidden in (("day", day, night), ("night", night, day)):
        dress_cast.wear(rig, label)
        assert {o.name for o in visible(rig)} == shown | {"Head"}, (label, [o.name for o in visible(rig)])
        assert all(bpy.data.objects[name].hide_viewport for name in hidden), label
        (_, found), = mesh_candidates(candidate_roots(bpy.context.scene), bpy.context.scene.objects)
        assert shown <= {o.name for o in found} and set(records["meshes"]) >= shown
        faults = clearance_faults(rig, every_frame(rig, ("Turn_InPlace",)))
        assert not faults, faults
    dress_cast.wear(rig, "day")
    dress_cast.wear(rig, "night", frame=120)  # keying only the change
    for frame, shown in ((1, day), (119, day), (120, night)):
        bpy.context.scene.frame_set(frame)
        assert {o.name for o in visible(rig)} == shown | {"Head"}, (frame, [o.name for o in visible(rig)])


def check_appended(faces):
    """Two dressed characters appended from saved files keep their own records, accessories and outfits."""
    rig = stock()
    for label, key in (("day", "jacket_curls"), ("night", "vest_crop")):
        dress_cast.dress(rig, dress_cast.LOOKS[key], label, face_dir=faces)
    bpy.ops.mesh.primitive_cube_add(size=0.3)
    scarf = bpy.context.object
    scarf.name, scarf.parent = "Scarf", rig
    for collection in list(scarf.users_collection):
        collection.objects.unlink(scarf)
    rig.users_collection[0].objects.link(scarf)
    with TemporaryDirectory() as folder:
        path = str(Path(folder) / "cast.blend")
        name = rig.users_collection[0].name
        bpy.data.libraries.write(path, {rig.users_collection[0]})
        bpy.ops.wm.read_factory_settings(use_empty=True)
        rigs = []
        for _ in range(2):
            with bpy.data.libraries.load(path, link=False) as (_, wanted):
                wanted.collections = [name]
            bpy.context.scene.collection.children.link(wanted.collections[0])
            rigs.append(next(o for o in wanted.collections[0].all_objects if o.type == "ARMATURE"))
        bpy.context.view_layer.update()
        rows = {row["object"]: row for row in _mesh_inventory(bpy.context.scene, rigs)}
        for rig in rigs:
            own = {o.name for o in rig.children if o.type == "MESH"}
            records, row = dress_cast.records(rig), rows[rig.name]
            assert set(records["meshes"]) < own and set(row["meshes"]) == own, (own, records, row)
            assert any(n.startswith("Scarf") for n in own) and row["wardrobe"] == records["wardrobe"], row
            assert set(row["required_objects"]) < own and list(records["wardrobe"]) == ["day", "night"], row
        before = [o.name for o in visible(rigs[0])]
        dress_cast.wear(rigs[1], "night")
        assert [o.name for o in visible(rigs[0])] == before
        assert set(dress_cast.records(rigs[1])["wardrobe"]["night"]) < {o.name for o in visible(rigs[1])}
        dress_cast.dress(rigs[1], dress_cast.LOOKS["argyle_cap"], "cap", face_dir=faces)  # dressing it again works too
        assert [o.name for o in visible(rigs[0])] == before


def trim(rig, part):
    return bpy.data.objects[f"{rig.name} | day | {part}"]


def break_1(rig, **_):
    trim(rig, "torso").modifiers.new("Stray", "SUBSURF")


def break_2(rig, **_):
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    rig.data.edit_bones["Head"].tail.z += 0.1
    bpy.ops.object.mode_set(mode="OBJECT")


def break_3(rig, **_):
    trim(rig, "arm_l").modifiers.clear()  # rigid on its bone, as in step 1


def break_5(rig, **_):
    modifier = trim(rig, "head").modifiers.new("Too fine", "SUBSURF")
    modifier.levels = modifier.render_levels = 2


def break_6(rig, **_):
    bpy.data.materials[f"{rig.name} | day | jeans"].node_tree.nodes["Principled BSDF"].inputs[
        "Roughness"].default_value = 0.2


def break_6_face(rig, **_):
    bpy.ops.mesh.primitive_cube_add(size=0.5, location=(0, 1.2, 4.6))


def break_7(rig, records, **_):
    records["meshes"].remove(trim(rig, "head").name)


def break_8(rig, **_):
    for vert in trim(rig, "torso").data.vertices:
        vert.co.y *= 1.4


def break_8_nodes(rig, **_):
    """Trim that reads other normals than it was placed by floats off its place."""
    nodes = bpy.data.node_groups["Kreelux trim"]
    normal = next(n for n in nodes.nodes if n.bl_idname == "GeometryNodeInputNormal")
    for link in list(normal.outputs["True Normal"].links):
        nodes.links.new(normal.outputs["Normal"], link.to_socket)


def break_10_paint(rig, **_):
    nodes = bpy.data.node_groups["Kreelux body"]
    colour = next(n for n in nodes.nodes if n.bl_idname == "GeometryNodeSetMaterialIndex")
    nodes.links.remove(colour.inputs["Material Index"].links[0])


def break_10_arm(rig, **_):
    arm = bpy.data.objects["Left Arm"].data
    slot = next(k for k, m in enumerate(arm.materials) if m.name.endswith("skin"))
    arm.attributes["kreelux_paint"].data.foreach_set("value", [slot] * len(arm.loops))


def break_10_smooth(rig, **_):
    bpy.data.objects["Torso"].modifiers.remove(bpy.data.objects["Torso"].modifiers["Kreelux body"])


def break_10_skin(rig, **_):
    skin = dress_cast._linear(dress_cast.LOOKS["jacket_curls"]["skin"])
    for node in bpy.data.materials[f"{rig.name} | day | face"].node_tree.nodes:
        for socket in node.inputs:
            if socket.type == "RGBA" and np.allclose(socket.default_value, skin):
                socket.default_value = (0, 0, 0, 1)


def break_10_hat(rig, **_):
    """Swap in the curls a bare head wears, as if the hat had not switched them."""
    tailor = dress_cast._Tailor(rig, "bare")
    dress_cast.HAIR["crop"](tailor, {"colour": "382622"}, under_hat=False)
    verts, faces, *_ = tailor.pieces["head"]
    mesh = trim(rig, "head").data
    hat = [f for f in mesh.polygons if "hair" not in mesh.materials[f.material_index].name]
    kept = [v.co.copy() for v in mesh.vertices]
    polygons = [list(f.vertices) for f in hat] + [[len(kept) + i for i in f] for f in faces]
    slots = [f.material_index for f in hat]
    slots += [next(k for k, m in enumerate(mesh.materials) if m.name.endswith("| hair"))] * len(faces)
    mesh.clear_geometry()
    mesh.from_pydata(kept + verts, [], polygons)
    mesh.polygons.foreach_set("material_index", slots)
    mesh.update()


def break_11_body(rig, **_):
    """Smooth an unseen UV again."""
    drop = next(n for n in bpy.data.node_groups["Kreelux body"].nodes if n.bl_idname == "GeometryNodeRemoveAttribute")
    drop.inputs["Name"].default_value = "kreelux_paint"


def break_11_trim(rig, **_):
    """Work the trim out once a face, which is cheaper still and wrong."""
    nodes = bpy.data.node_groups["Kreelux trim"].nodes
    next(n for n in nodes if n.bl_idname == "GeometryNodeCaptureAttribute").domain = "FACE"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sheet", type=Path)
    parser.add_argument("--red", action="store_true")
    parser.add_argument("--look", choices=list(dress_cast.LOOKS), help="only this look")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    failed = []
    with TemporaryDirectory() as folder:
        faces = unpack_faces(folder)
        if args.red:
            def few(rig, **_):
                faults = clearance_faults(rig, every_frame(rig, ("Walk_Clean",)))
                assert not faults, faults
            for check, broken in ((check_1_pieces, break_1), (check_2_rig_untouched, break_2), (few, break_3),
                                  (check_4_hair_and_hats, None), (check_5_triangles, break_5),
                                  (check_6_finishes_and_face, break_6), (check_6_finishes_and_face, break_6_face),
                                  (check_7_records, break_7), (check_8_silhouette, break_8),
                                  (check_8_silhouette, break_8_nodes), (check_10_parts, break_10_paint),
                                  (check_10_parts, break_10_arm), (check_10_parts, break_10_smooth),
                                  (check_10_parts, break_10_skin), (check_10_parts, break_10_hat),
                                  (check_11_lean, break_11_body), (check_11_lean, break_11_trim)):
                key = "argyle_cap" if broken is break_10_hat else "jacket_curls"
                rig, records, before = dressed(key, faces)
                state = {"rig": rig, "records": records, "before": before, "look": dress_cast.LOOKS[key]}
                if check is few or broken is None:
                    state["under_hat"] = broken is not None
                else:
                    check(**state)  # passes first
                if broken:
                    broken(**state)
                bpy.context.view_layer.update()
                try:
                    check(**state)
                except AssertionError as error:
                    print("RED OK", check.__name__, "-", str(error)[:150])
                else:
                    failed.append(f"{check.__name__} did not notice {broken and broken.__name__}")
        else:
            folds = stock_self_folds()
            for key in [args.look] if args.look else dress_cast.LOOKS:
                rig, records, before = dressed(key, faces)
                state = {"rig": rig, "records": records, "before": before, "look": dress_cast.LOOKS[key],
                         "stock_folds": folds}
                for check in (check_1_pieces, check_2_rig_untouched, check_4_hair_and_hats, check_5_triangles,
                              check_6_finishes_and_face, check_7_records, check_8_silhouette, check_10_parts,
                              check_11_lean, check_3_clearance):
                    try:
                        check(**state)
                        print("PASS", key, check.__name__, flush=True)
                    except AssertionError as error:
                        failed.append(f"{key} {check.__name__}: {error}")
                        print("FAIL", failed[-1], flush=True)
                with TemporaryDirectory() as scratch:
                    if args.sheet:
                        args.sheet.mkdir(parents=True, exist_ok=True)
                    check_9_sheet(rig, key, args.sheet or scratch)
            rig, *_ = dressed("jacket_curls", faces)
            try:
                check_second_outfit(rig, faces)
                print("PASS check_second_outfit")
            except AssertionError as error:
                failed.append(f"check_second_outfit: {error}")
            try:
                check_appended(faces)
                print("PASS check_appended")
            except AssertionError as error:
                failed.append(f"check_appended: {error}")
    if failed:
        raise AssertionError("\n".join(failed))
    print("PASS dress_cast", "red run" if args.red else "")


if __name__ == "__main__":
    main()

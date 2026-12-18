"""Build an instanced crowd of chunky R6 toy figures that cycle seeded poses with no Python handlers.

crowd, members = build_crowd(scene, count=500, area=(-45, -30, 45, 30), scale=0.35, seed=11)

One Geometry Nodes instancer places every member. Scene Time picks each member's pose mesh per frame
from its seeded phase, and the shaders read each member's jacket, shirt, skin, hair and hat colours and bib
number from its instance attributes. Members near the active camera get hair, a collar, a shirt, cuffs, hands and
shoes (about 900 triangles); the rest are a few hundred triangles each. 500 members cost one object.
"""

import json
import math
from functools import partial
from pathlib import Path
import random
import sys
from tempfile import TemporaryDirectory

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dress_cast import finish  # noqa: E402


# The stock Starter_Blocky_Rig.blend (Roblox Starter Rigs v1.2), measured once in its own units: legs and
# arms 1 x 1 x 2, torso 2 x 1 x 2 at z 2-4, head a 1.2 rounded cube at z 3.9-5.1, shoulder joints
# (Upperarm heads) at x +-1.5, z 3.49, hip joints (Upperleg heads) at x +-0.49, z 1.99 and the neck at
# z 4.0. It faces +Y with its right side on +X, like aim_forward_y.
PARTS = {  # part: (size, centre, joint)
    "leg_r": ((1, 1, 2), (0.5, 0, 1), (0.49, 0, 1.99)),
    "leg_l": ((1, 1, 2), (-0.5, 0, 1), (-0.49, 0, 1.99)),
    "torso": ((2, 1, 2), (0, 0, 3), (0, 0, 2)),
    "arm_r": ((1, 1, 2), (1.5, 0, 3), (1.5, 0, 3.49)),
    "arm_l": ((1, 1, 2), (-1.5, 0, 3), (-1.5, 0, 3.49)),
    "head": ((1.2, 1.2, 1.2), (0, 0, 4.5), (0, 0, 4)),
}
HEIGHT = 5.1
REACH = 6.12  # twice the widest figure's XY radius (3.054: cheer, arms up, on the pose library), rig units: never touch
BEVEL = 0.08
POSE_SETS = {"skate": 1.4, "cheer": 1.0, "idle": 4.0}  # seconds per cycle
POSES = 12  # per cycle; phases spread evenly, so at most 1/12 of a set (+1 member) shares a pose
# ponytail: 12 baked poses per cycle step every 5-20 frames at 60 fps; bake more if a close-up needs smoother motion.
HATS = ("none", "beanie", "bobble hat", "cap", "top hat", "earmuffs", "helmet", "headband")
JACKETS = ("D7263D", "F46036", "F7B32B", "9BC53D", "2E933C", "1B998B",
           "3ABEFF", "2D5BE3", "1B2A6B", "7B2CBF", "E63FA4", "222222")  # sRGB
HAIR_STYLES = ("crop", "curls", "buns", "bob")  # for members with no hat; a hat goes over the crop
HEADS = (*((0, style) for style in HAIR_STYLES), *((hat, "crop") for hat in range(1, len(HATS))))  # (HATS index, hair)
SHIRTS = ("F2E4C6", "F4F4F0", "B9D3EA", "F1B9B0", "3C3A42")
HAIRS = ("261D21", "382622", "6B4226", "B98A45", "DAD6CE")
SKINS = ("F6D7C3", "E8B796", "C68863", "8D5A3B", "5A3825")
TROUSERS, SHOE, SOLE = "2B2D42", "6B4630", "E0DCCF"
DETAIL = 15.0  # figures nearer the active camera than this many figure heights get the near detail
HEADING_JITTER = 8.0  # degrees, so members never face in lockstep
MAX_MEMBERS = 900  # ponytail: 3-digit bibs (100-999); add a digit cell to the bib shader for bigger crowds
# 3 x 5 digits, top row first, then the face: a 5 x 7 cell with eyes and a smile.
DIGITS = ("111101101101111", "010110010010111", "111001111100111", "111001111001111", "101101111001001",
          "111100111001111", "111100111101111", "111001001001001", "111101111101111", "111101111001111")
FACE = (".....", ".....", ".X.X.", ".X.X.", ".....", "X...X", ".XXX.")
CELLS = len(DIGITS) + 1
SKIN, JACKET, PANTS, HAT, BIB, FACE_INK, SHIRT, HAIR, SHOES, SOLES = range(10)  # material slots


def _linear(hex_rgb):
    srgb = (int(hex_rgb[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb)


def _shape(bm, material):
    bm.verts.index_update()
    shape = [v.co.copy() for v in bm.verts], [[v.index for v in f.verts] for f in bm.faces], material, None
    bm.free()
    return shape


def _box(size, centre, material, bevel=BEVEL):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    bmesh.ops.bevel(bm, geom=bm.verts[:] + bm.edges[:], offset=min(bevel, min(size) / 4),
                    segments=1, affect="EDGES")
    bmesh.ops.translate(bm, vec=centre, verts=bm.verts)
    return _shape(bm, material)


def _cylinder(radius, depth, centre, axis="Z"):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=radius, radius2=radius, depth=depth)
    if axis == "X":
        bmesh.ops.rotate(bm, verts=bm.verts, matrix=Matrix.Rotation(math.pi / 2, 3, "Y"))
    bmesh.ops.translate(bm, vec=centre, verts=bm.verts)
    return _shape(bm, HAT)


def _ball(radius, centre, material=HAT, segments=8, rings=6):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=rings, radius=radius)
    bmesh.ops.translate(bm, vec=centre, verts=bm.verts)
    return _shape(bm, material)


def _quad(width, height, centre, facing, material):
    """A decal card facing +Y (facing=1) or -Y, with UVs left to right as its viewer sees it."""
    right, up, centre = Vector((-facing * width / 2, 0, 0)), Vector((0, 0, height / 2)), Vector(centre)
    verts = [centre - right - up, centre + right - up, centre + right + up, centre - right + up]
    return verts, [[0, 1, 2, 3]], material, [(0, 0), (1, 0), (1, 1), (0, 1)]


def _hats():
    """Hat shapes around the head centre (the head spans +-0.6); brows stay clear for the face decal."""
    def crown(height=0.42):
        return [_box((1.32, 1.32, height), (0, 0, 0.32 + height / 2), HAT), _box((1.38, 1.38, 0.14), (0, 0, 0.37), HAT)]
    muff = [_cylinder(0.27, 0.16, (side * 0.68, 0, -0.02), "X") for side in (1, -1)]
    return [
        [],
        crown(),
        [*crown(), _ball(0.2, (0, 0, 0.86))],
        [_box((1.3, 1.3, 0.34), (0, 0, 0.49), HAT), _box((1.0, 0.62, 0.06), (0, 0.9, 0.33), HAT)],
        [_cylinder(0.78, 0.06, (0, 0, 0.62)), _cylinder(0.48, 0.86, (0, 0, 1.08))],
        [*muff, _box((1.52, 0.12, 0.08), (0, 0, 0.68), HAT),
         *(_box((0.08, 0.12, 0.46), (side * 0.72, 0, 0.42), HAT) for side in (1, -1))],
        [_box((1.4, 1.46, 0.56), (0, 0, 0.58), HAT, bevel=0.2), _box((0.16, 1.2, 0.1), (0, 0, 0.88), HAT)],
        [_box((1.28, 1.28, 0.16), (0, 0, 0.38), HAT)],
    ]


def _hair():
    """Hair shapes by style around the head centre, clear of the face decal; the crop fits under every hat."""
    top = _box((1.24, 1.24, 0.26), (0, 0, 0.51), HAIR)
    crop = [top, _box((1.26, 0.5, 0.75), (0, -0.38, 0.22), HAIR)]
    ring = [math.radians(60 * i + 30) for i in range(6)]
    return {
        "cap": [top],  # the far level's
        "crop": crop,
        "curls": [top, *(_ball(0.36, (0.5 * math.cos(a), 0.5 * math.sin(a), 0.56), HAIR, 6, 5) for a in ring)],
        "buns": [*crop, *(_ball(0.32, (side * 0.48, -0.1, 0.82), HAIR, 6, 5) for side in (1, -1))],
        "bob": [_box((1.3, 1.3, 0.3), (0, 0, 0.51), HAIR), _box((1.36, 0.8, 1.0), (0, -0.3, 0.06), HAIR, bevel=0.16)],
    }


def _bodies():
    """The (part, shape) body at the far level (the plain block) and the near one, which splits the limbs at the
    wrist and ankle into sleeve and hand, trousers and shoe. Both keep the stock outline; only trim stands off it."""
    plain = {"leg_r": PANTS, "leg_l": PANTS, "torso": JACKET, "arm_r": JACKET, "arm_l": JACKET, "head": SKIN}
    decals = [("torso", _quad(1.5, 0.7, (0, side * 0.51, 3.15), side, BIB)) for side in (1, -1)]
    decals.append(("head", _quad(0.84, 0.7, (0, 0.61, 4.41), 1, FACE_INK)))
    far = [(part, _box(size, centre, plain[part])) for part, (size, centre, _) in PARTS.items()] + decals

    def limb(part, *cuts):  # (bottom, top, material, outset) lengths of a leg or arm
        (width, depth, _), (x, y, _), _ = PARTS[part]
        return [(part, _box((width + out, depth + out, z1 - z0), (x, y, (z0 + z1) / 2), material))
                for z0, z1, material, out in cuts]

    near = [item for item in far if item[0] in ("torso", "head")]
    for side in "rl":
        near += limb(f"leg_{side}", (0.42, 2, PANTS, 0), (0.1, 0.52, SHOES, 0), (0, 0.16, SOLES, 0.04))
        near += limb(f"arm_{side}", (2.5, 4, JACKET, 0), (2.48, 2.68, SHIRT, 0.08), (2, 2.6, SKIN, 0))
    # The shirt shows above and below the bib, under a collar.
    near += [("torso", _quad(0.7, top - bottom, (0, 0.51, (bottom + top) / 2), 1, SHIRT))
             for bottom, top in ((2.08, 2.78), (3.52, 3.92))]
    for side in (1, -1):
        turn = Matrix.Translation((side * 0.4, 0.5, 3.8)) @ Matrix.Rotation(math.radians(side * 30), 4, "Y")
        verts, *rest = _box((0.46, 0.14, 0.24), (0, 0, 0), JACKET)
        near.append(("torso", ([turn @ v for v in verts], *rest)))
    return far, near


def _pose(pose_set, t):
    """Joint rotations in degrees (X forward pitch, Y roll, Z yaw) and a hop height at cycle fraction t."""
    s, c = math.sin(2 * math.pi * t), math.cos(2 * math.pi * t)
    if pose_set == "skate":  # lean in, push one leg out and back, swing the arms against it
        right, left = max(s, 0), max(-s, 0)
        return {"torso": (-28, -8 * s, 6 * c), "head": (22, 0, -6 * c),
                "leg_r": (-30 * right, -22 * right, 0), "leg_l": (-30 * left, 22 * left, 0),
                "arm_r": (20 - 35 * s, -8, 0), "arm_l": (20 + 35 * s, 8, 0)}, 0.0
    if pose_set == "cheer":  # arms pump overhead with a small hop
        up = 0.5 - 0.5 * c
        return {"torso": (-4 * up, 0, 0), "head": (12 * up, 0, 0),
                "arm_r": (15 * up, -25 - 135 * up, 0), "arm_l": (15 * up, 25 + 135 * up, 0)}, 0.25 * up
    return {"torso": (0, 4 * s, 0), "head": (0, -3 * s, 12 * c),  # idle: a slow sway, looking around
            "arm_r": (5 * s, -4, 0), "arm_l": (-5 * s, 4, 0)}, 0.0


def _pose_matrices(rotations):
    joints = {}
    for part, (_, _, joint) in PARTS.items():
        pivot = Matrix.Translation(joint)
        turn = Euler([math.radians(a) for a in rotations.get(part, (0, 0, 0))]).to_matrix().to_4x4()
        joints[part] = pivot @ turn @ pivot.inverted()
    return {part: joints["torso"] @ m if part in ("head", "arm_r", "arm_l") else m for part, m in joints.items()}


def _pieces_mesh(name, materials):
    """Every detail level x pose x head figure in one mesh; the face attribute crowd_piece names the piece."""
    hats, hair = _hats(), _hair()
    verts, faces, slots, pieces, uvs = [], [], [], [], []

    def add(shape_verts, shape, piece):
        base = len(verts)
        verts.extend(shape_verts)
        for face in shape[1]:
            faces.append([base + i for i in face])
            slots.append(shape[2])
            pieces.append(piece)
            uvs.extend(shape[3][i] if shape[3] else (0, 0) for i in face)

    for level, body in enumerate(_bodies()):
        for set_index, pose_set in enumerate(POSE_SETS):
            for pose in range(POSES):
                rotations, hop = _pose(pose_set, pose / POSES)
                matrices = _pose_matrices(rotations)
                posed = [([matrices[part] @ v for v in shape[0]], shape) for part, shape in body]
                lift = Vector((0, 0, hop - min(v.z for shape_verts, _ in posed for v in shape_verts)))
                head = Matrix.Translation(lift) @ matrices["head"] @ Matrix.Translation(PARTS["head"][1])
                for head_index, (hat, style) in enumerate(HEADS):
                    piece = ((level * len(POSE_SETS) + set_index) * POSES + pose) * len(HEADS) + head_index
                    for shape_verts, shape in posed:
                        add([v + lift for v in shape_verts], shape, piece)
                    for shape in hats[hat] + hair[style if level else "cap"]:
                        add([head @ v for v in shape[0]], shape, piece)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.polygons.foreach_set("material_index", slots)
    mesh.attributes.new("crowd_piece", "INT", "FACE").data.foreach_set("value", pieces)
    mesh.uv_layers.new(name="UVMap").data.foreach_set("uv", [c for uv in uvs for c in uv])
    for material in materials:
        mesh.materials.append(material)
    mesh.update()
    return mesh


def _glyph_image(name, size=8):
    """Digits 0-9 and the face as dark-on-light ink masks, packed into the .blend (no external file)."""
    cells = [["00000", *("0" + code[i:i + 3] + "0" for i in range(0, 15, 3)), "00000"] for code in DIGITS]
    cells.append(FACE)
    width, height = CELLS * 5 * size, 7 * size
    pixels = []
    for y in range(height):
        row = 6 - y // size  # image rows start at the bottom
        for x in range(width):
            cell, column = divmod(x // size, 5)
            ink = float(cells[cell][row][column] in "1X")
            pixels.extend((ink, ink, ink, 1.0))
    image = bpy.data.images.new(name, width, height)
    image.colorspace_settings.name = "Non-Color"  # first: changing it regenerates a generated image's pixels
    image.pixels.foreach_set(pixels)
    with TemporaryDirectory() as folder:  # Blender 5.2 packs a generated image only once it is a saved file
        image.filepath_raw = str(Path(folder) / f"{name}.png")
        image.file_format = "PNG"
        image.save()
        image.pack()
    return image


def _math(tree, operation, a, b=0.0):
    """A Math node on `tree` wired to the sockets in a and b (or set to the numbers); returns its output."""
    node = tree.nodes.new("ShaderNodeMath")
    node.operation = operation
    for socket, value in zip(node.inputs, (a, b)):
        if isinstance(value, bpy.types.NodeSocket):
            tree.links.new(value, socket)
        else:
            socket.default_value = value
    return node.outputs[0]


def _material(name, colour=None, attribute=None, image=None, digits=False, tag="plastic"):
    """Toy plastic whose colour is fixed, read from an instance attribute, or inked with atlas glyphs."""
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes, link = material.node_tree.nodes, material.node_tree.links.new
    shader = nodes["Principled BSDF"]
    op = partial(_math, material.node_tree)
    if image:
        shader.inputs["Roughness"].default_value = 1.0  # matte ink: no near-axis sheen to grey it
        shader.inputs["Specular IOR Level"].default_value = 0.0

    def instance(key):
        node = nodes.new("ShaderNodeAttribute")
        node.attribute_type = "INSTANCER"
        node.attribute_name = key
        return node.outputs

    base = instance(attribute)["Color"] if attribute else None
    if image is None:
        if base:
            link(base, shader.inputs["Base Color"])
        else:
            shader.inputs["Base Color"].default_value = (*_linear(colour), 1)
        return finish(material, tag)
    uv = nodes.new("ShaderNodeUVMap")
    uv.uv_map = "UVMap"
    split = nodes.new("ShaderNodeSeparateXYZ")
    link(uv.outputs["UV"], split.inputs[0])
    u = split.outputs["X"]
    if digits:  # three cells, each showing one digit of the member's bib number
        scaled = op("MULTIPLY", u, 3)
        place = op("POWER", 10, op("SUBTRACT", 2, op("FLOOR", scaled)))
        # +0.5 keeps floor() off a digit boundary when the GPU power is a hair above 10 or 100.
        number = op("ADD", instance("crowd_number")["Fac"], 0.5)
        digit = op("FLOORED_MODULO", op("FLOOR", op("DIVIDE", number, place)), 10)
        u = op("ADD", digit, op("FRACT", scaled))
    else:
        u = op("ADD", u, CELLS - 1)
    lookup = nodes.new("ShaderNodeCombineXYZ")
    link(op("DIVIDE", u, CELLS), lookup.inputs["X"])
    link(split.outputs["Y"], lookup.inputs["Y"])
    texture = nodes.new("ShaderNodeTexImage")
    texture.image, texture.interpolation, texture.extension = image, "Closest", "EXTEND"
    link(lookup.outputs[0], texture.inputs["Vector"])
    inked = nodes.new("ShaderNodeVectorMath")
    inked.operation = "SCALE"
    if base:
        link(base, inked.inputs[0])
    else:
        inked.inputs[0].default_value = _linear(colour)
    link(op("SUBTRACT", 1, texture.outputs["Color"]), inked.inputs["Scale"])
    link(inked.outputs["Vector"], shader.inputs["Base Color"])
    return material


def _split_nodes(name):
    """Split the pieces mesh into one instance per piece, sorted by piece number. It is the pieces object's own
    modifier because the crowd's re-runs every frame (Scene Time) and this one must not."""
    tree = bpy.data.node_groups.new(name, "GeometryNodeTree")
    for in_out in ("INPUT", "OUTPUT"):
        tree.interface.new_socket("Geometry", in_out=in_out, socket_type="NodeSocketGeometry")
    nodes, link = tree.nodes, tree.links.new
    piece = nodes.new("GeometryNodeInputNamedAttribute")
    piece.data_type = "INT"
    piece.inputs["Name"].default_value = "crowd_piece"
    split = nodes.new("GeometryNodeSplitToInstances")
    split.domain = "FACE"
    link(nodes.new("NodeGroupInput").outputs[0], split.inputs["Geometry"])
    link(piece.outputs["Attribute"], split.inputs["Group ID"])
    link(split.outputs["Instances"], nodes.new("NodeGroupOutput").inputs[0])
    return tree


def _crowd_nodes(name, pieces, *, drift, start_seconds, scale, detail):
    """Instance one detail x pose x head piece per member point; the pose follows Scene Time and the member's phase,
    and the detail the active camera's distance, so cuts and camera moves need no handler."""
    tree = bpy.data.node_groups.new(name, "GeometryNodeTree")
    tree.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    tree.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nodes, link = tree.nodes, tree.links.new

    def attribute(key, data_type="FLOAT"):
        node = nodes.new("GeometryNodeInputNamedAttribute")
        node.data_type = data_type
        node.inputs["Name"].default_value = key
        return node.outputs["Attribute"]

    op = partial(_math, tree)
    seconds = nodes.new("GeometryNodeInputSceneTime").outputs["Seconds"]
    move = nodes.new("GeometryNodeSetPosition")
    link(nodes.new("NodeGroupInput").outputs[0], move.inputs["Geometry"])
    offset = nodes.new("ShaderNodeVectorMath")
    offset.operation = "SCALE"
    offset.inputs[0].default_value = (*drift, 0)
    link(op("SUBTRACT", seconds, start_seconds), offset.inputs["Scale"])
    link(offset.outputs["Vector"], move.inputs["Offset"])

    source = nodes.new("GeometryNodeObjectInfo")
    source.inputs["Object"].default_value = pieces

    cycle = op("ADD", op("MULTIPLY", seconds, attribute("crowd_rate")), attribute("crowd_phase"))
    pose = op("FLOORED_MODULO", op("FLOOR", op("MULTIPLY", cycle, POSES)), POSES)
    heading = nodes.new("ShaderNodeCombineXYZ")
    link(attribute("crowd_heading"), heading.inputs["Z"])
    place = nodes.new("GeometryNodeInstanceOnPoints")
    link(move.outputs[0], place.inputs["Points"])
    link(source.outputs["Geometry"], place.inputs["Instance"])
    place.inputs["Pick Instance"].default_value = True
    camera = nodes.new("GeometryNodeObjectInfo")
    camera.transform_space = "RELATIVE"
    link(nodes.new("GeometryNodeInputActiveCamera").outputs[0], camera.inputs["Object"])
    away = nodes.new("ShaderNodeVectorMath")
    away.operation = "DISTANCE"
    link(nodes.new("GeometryNodeInputPosition").outputs[0], away.inputs[0])
    link(camera.outputs["Location"], away.inputs[1])
    near = op("LESS_THAN", away.outputs["Value"], detail * HEIGHT * scale)
    figure = op("ADD", pose, op("MULTIPLY", near, len(POSE_SETS) * POSES))
    link(op("ADD", op("MULTIPLY", figure, len(HEADS)), attribute("crowd_piece0", "INT")), place.inputs["Instance Index"])
    link(heading.outputs[0], place.inputs["Rotation"])
    place.inputs["Scale"].default_value = (scale,) * 3
    link(place.outputs[0], nodes.new("NodeGroupOutput").inputs[0])
    return tree


def _scatter(rng, count, area, spacing):
    """Uniform points in the rectangle, each at least spacing from the others (dart throwing on a grid)."""
    x0, y0, x1, y1 = area
    cell = spacing / math.sqrt(2)  # one point per cell at most
    grid, points = {}, []
    for _ in range(60 * count):
        point = (rng.uniform(x0, x1), rng.uniform(y0, y1))
        i, j = int((point[0] - x0) // cell), int((point[1] - y0) // cell)
        near = (grid.get((i + di, j + dj)) for di in range(-2, 3) for dj in range(-2, 3))
        if all(other is None or math.dist(point, other) >= spacing for other in near):
            grid[i, j] = point
            points.append(point)
            if len(points) == count:
                return points
    raise ValueError(f"Only {len(points)} of {count} members fit the area {area} at spacing {spacing}")


def _finite(*values):
    return all(type(v) in (int, float) and math.isfinite(v) for v in values)


def build_crowd(scene, *, count=None, area=None, points=None, z=0.0, seed=0, spacing=None, heading=None,
                toward=None, drift=(0.0, 0.0), poses=tuple(POSE_SETS), scale=1.0, start_frame=None,
                name="Crowd", detail=DETAIL):
    """Build one instanced crowd in a new collection `name` and return (instancer, member table).

    Members stand on `area` (x0, y0, x1, y1) or on explicit (x, y) `points` at ground height `z`. On an area
    they are at least `spacing` apart (default REACH * scale, the widest figure's reach, so neighbours never
    pass through each other; a smaller value packs them tighter and they may overlap); `spacing` is ignored
    when `points` are given. They face `heading` degrees (0 = +Y like the stock rig, counter-clockwise) or
    `toward` an (x, y) point, within HEADING_JITTER; with neither, they face along `drift`, or +Y without
    one. `drift` (x, y) moves every member at constant scene units per second from `start_frame` (default
    the scene start), so pair it with poses=("skate",); that origin is fixed in seconds at the scene fps
    when you build, so rebuild after changing the fps. `poses` lists the pose sets to share out evenly: no
    pose holds over 10% of a set only from 60 members per set (fewer members share fewer poses unevenly).
    `scale` is the figure's scale relative to the stock rig (HEIGHT units tall at 1.0): pass the hero rigs'
    scale. Members within `detail` figure heights of the active camera get the near detail, about 900 triangles
    each against about 400 (0 = none do). The build parameters are stored as JSON in the instancer's kreelux_crowd_params, so
    build_crowd(scene, **params) with a new name rebuilds the same crowd.

    Each table row has position (world, at start_frame), pose_set, jacket (index into JACKETS), hat (a HATS
    name), style (a HAIR_STYLES name), shirt, hair and skin (indexes into SHIRTS, HAIRS and SKINS), number,
    phase (cycle fraction at Scene Time 0) and heading (degrees).
    world_state sees the crowd as one member root, the instancer, whose origin is the crowd's centre.
    """
    if (area is None) == (points is None):
        raise ValueError("Give either an area (x0, y0, x1, y1) or a list of (x, y) member points")
    if points is not None:
        points = [tuple(point) for point in points]
        if not points or any(len(point) != 2 or not _finite(*point) for point in points) or count not in (None, len(points)):
            raise ValueError("Member points must be finite (x, y) pairs, one per member")
        count = len(points)
    elif len(area) != 4 or not _finite(*area) or not (area[0] < area[2] and area[1] < area[3]):
        raise ValueError(f"The area must be finite (x0, y0, x1, y1) with x0 < x1 and y0 < y1, not {area!r}")
    if type(count) is not int or not 1 <= count <= MAX_MEMBERS:
        raise ValueError(f"A crowd has 1 to {MAX_MEMBERS} members, not {count!r}")
    if heading is not None and toward is not None:
        raise ValueError("Face either a heading or toward a point, not both")
    poses = list(poses)
    start_frame = scene.frame_start if start_frame is None else start_frame
    if (not _finite(z, scale, 0.0 if heading is None else heading, *drift, *(toward or ())) or scale <= 0
            or not _finite(detail) or detail < 0
            or len(drift) != 2 or (toward is not None and len(toward) != 2)
            or (spacing is not None and not (_finite(spacing) and spacing > 0))
            or type(seed) is not int or type(start_frame) is not int
            or not poses or len(set(poses)) != len(poses) or not set(poses) <= POSE_SETS.keys()):
        raise ValueError("Use finite z, heading, toward and drift, a positive scale and spacing, a detail of 0 or more, "
                         f"integer seed and start frame, and pose sets from {tuple(POSE_SETS)}")
    if not isinstance(name, str) or not name.strip() or bpy.data.collections.get(name) or bpy.data.objects.get(name):
        raise ValueError(f"Choose a new crowd name, not {name!r}")
    params = dict(count=count, area=None if area is None else list(area), points=points and [list(p) for p in points],
                  z=z, seed=seed, spacing=spacing, heading=heading, toward=toward and list(toward),
                  drift=list(drift), poses=poses, scale=scale, start_frame=start_frame, name=name,
                  detail=detail)

    rng = random.Random(seed)
    spots = points or _scatter(rng, count, area, spacing or REACH * scale)

    def balanced(size):  # each variant once per round in a seeded order, so counts differ by at most one
        order = rng.sample(range(size), size)
        values = [order[i % size] for i in range(count)]
        rng.shuffle(values)
        return values

    sets, jackets, hats, skins = (balanced(size) for size in (len(poses), len(JACKETS), len(HATS), len(SKINS)))
    numbers = rng.sample(range(100, 1000), count)
    phases = [0.0] * count
    for index in range(len(poses)):  # evenly spaced phases per set, in seeded order
        members = [i for i in range(count) if sets[i] == index]
        for i, rank in zip(members, rng.sample(range(len(members)), len(members))):
            phases[i] = (rank + 0.5) / len(members)
    headings = []
    for x, y in spots:
        if toward:
            base = math.degrees(math.atan2(x - toward[0], toward[1] - y))
        elif heading is None:
            base = math.degrees(math.atan2(-drift[0], drift[1])) if any(drift) else 0.0  # along the drift
        else:
            base = heading
        headings.append(base + rng.uniform(-HEADING_JITTER, HEADING_JITTER))
    # Drawn last, so a seed keeps the rest of the crowd it gave before members had hair and shirts.
    shirts, hairs = balanced(len(SHIRTS)), balanced(len(HAIRS))
    bare = [i for i in range(count) if hats[i] == 0]
    heads = [len(HAIR_STYLES) + h - 1 for h in hats]  # indexes into HEADS
    for i, rank in zip(bare, rng.sample(range(len(bare)), len(bare))):
        heads[i] = rank % len(HAIR_STYLES)
    table = [dict(position=(x, y, z), pose_set=poses[s], jacket=j, hat=HATS[h], skin=k, number=n, phase=p, heading=a,
                  style=HEADS[d][1], shirt=t, hair=c)
             for (x, y), s, j, h, k, n, p, a, d, t, c in zip(spots, sets, jackets, hats, skins, numbers, phases, headings,
                                                             heads, shirts, hairs)]

    image = _glyph_image(f"{name} Glyphs")
    materials = [_material(f"{name} Skin", attribute="crowd_skin"), _material(f"{name} Jacket", attribute="crowd_jacket"),
                 _material(f"{name} Trousers", TROUSERS, tag="fabric"),
                 _material(f"{name} Hat", attribute="crowd_hat_color"),
                 _material(f"{name} Bib", "F4F4F0", image=image, digits=True),
                 _material(f"{name} Face", attribute="crowd_skin", image=image),
                 _material(f"{name} Shirt", attribute="crowd_shirt"), _material(f"{name} Hair", attribute="crowd_hair"),
                 _material(f"{name} Shoes", SHOE), _material(f"{name} Soles", SOLE)]
    pieces = bpy.data.objects.new(f"{name} Pieces", _pieces_mesh(f"{name} Pieces", materials))  # never linked
    pieces.modifiers.new("Kreelux Pieces", "NODES").node_group = _split_nodes(f"{name} Pieces")

    # The origin sits at the crowd's centre, which world_state's anchor/zone check reads.
    centre = Vector([sum(axis) / count for axis in zip(*(row["position"] for row in table))])
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([Vector(row["position"]) - centre for row in table], [], [])
    set_ids = [list(POSE_SETS).index(poses[s]) for s in sets]
    for key, kind, values in (
        ("crowd_piece0", "INT", [sid * POSES * len(HEADS) + d for sid, d in zip(set_ids, heads)]),
        ("crowd_rate", "FLOAT", [1 / POSE_SETS[poses[s]] for s in sets]),
        ("crowd_phase", "FLOAT", phases),
        ("crowd_heading", "FLOAT", [math.radians(a) for a in headings]),
        ("crowd_number", "FLOAT", numbers),
    ):
        mesh.attributes.new(key, kind, "POINT").data.foreach_set("value", values)
    for key, palette, picks in (("crowd_jacket", JACKETS, jackets), ("crowd_skin", SKINS, skins),
                                ("crowd_shirt", SHIRTS, shirts), ("crowd_hair", HAIRS, hairs),
                                ("crowd_hat_color", JACKETS, [(j + 6) % len(JACKETS) for j in jackets])):
        colours = [c for i in picks for c in (*_linear(palette[i]), 1.0)]
        mesh.attributes.new(key, "FLOAT_COLOR", "POINT").data.foreach_set("color", colours)

    collection = bpy.data.collections.new(name)
    scene.collection.children.link(collection)
    collection["kreelux_crowd"] = True  # scaffold_manifest lists it as a crowd candidate
    crowd = bpy.data.objects.new(name, mesh)
    crowd.location = centre
    collection.objects.link(crowd)
    crowd["kreelux_crowd_member"] = True
    crowd["kreelux_crowd_params"] = json.dumps(params)
    # ponytail: the drift origin is fixed in seconds at build time (see the docstring); rebuild after an fps change.
    fps = scene.render.fps / scene.render.fps_base
    crowd.modifiers.new("Kreelux Crowd", "NODES").node_group = _crowd_nodes(
        name, pieces, drift=drift, start_seconds=start_frame / fps, scale=scale, detail=detail)
    return crowd, table

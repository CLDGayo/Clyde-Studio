"""Dress a Roblox Starter Blocky rig in the default Kreelux look: modelled trim on a satin toy-plastic block.

records = dress(rig, LOOKS["jacket_curls"], label="day", face_dir=Path("Roblox HD Faces"))

The body is the outfit: dress() colours the torso, arms and legs as the garments and models only the trim on top.
The torso and limbs are soft, so trim on them cannot ride one rigid bone: each part's trim is one mesh, parented to
a bone, whose "Kreelux trim" nodes keep every vertex at its place over the posed body. Head pieces are rigid. The
body's own level-1 smoothing becomes the "Kreelux body" nodes, which render simplification cannot switch off. Bones,
rest pose, stock vertices and weights are untouched. The kit is original geometry and holds no rig data; it dresses
the user's own rig copy.

Dress every outfit before keying a change. The first call's outfit shows; wear() changes it:

dress(rig, LOOKS["vest_crop"], label="night"); wear(rig, "night", frame=120)
"""

from collections import Counter
from math import cos, pi, radians, sin, sqrt
from pathlib import Path
import random

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree


# Sizes are stock rig units: torso 2 x 1 x 2 at z 2-4, limbs 1 x 1 x 2, head a 1.2 rounded cube, waist at z 3.0.
GAP = 0.0021  # rig units off the body (2 mm, plus rounding), against the geometry audit's 1 mm tolerance
SINK = 0.005  # the buried side of a sunk piece sits this far off the body; its flat facets dip closer
ROOM = 0.012  # cuffs stand this far off the limb, so a bent joint does not squeeze them into it
MERGE = 0.009  # body edges nearer than this in height or depth count as one when a piece is cut along them
CLOSE = {"torso": 0.035, "arm_l": 0.06, "arm_r": 0.06, "leg_l": 0.056, "leg_r": 0.056}  # see _Tailor._crease
INSIDE = 0.03  # cuffs and soles stop this far short of a limb's inner face, which touches the torso or other leg
WRIST, ANKLE = 0.30, 0.26  # fraction of the arm and leg height that is skin (hand) and shoe
LEAN = True  # False keeps unseen work in the smoothing and trim nodes of rigs dressed next, for the same picture
FINISHES = {  # Principled inputs per kreelux_finish tag; decal is the plastic base under the HD face
    "plastic": {"Roughness": 0.35, "Coat Weight": 0.15, "Coat Roughness": 0.15},
    "fabric": {"Roughness": 0.75, "Sheen Weight": 0.35, "Sheen Roughness": 0.5},
    "gloss": {"Roughness": 0.12, "Coat Weight": 0.7, "Coat Roughness": 0.03},
    "decal": {"Roughness": 0.35, "Coat Weight": 0.15, "Coat Roughness": 0.15},
}
PARTS = {"Torso": "torso", "Head": "head", "Left Arm": "arm_l", "Right Arm": "arm_r",
         "Left Leg": "leg_l", "Right Leg": "leg_r"}  # stock object names; left is -X, the rig faces +Y
LOOKS = {
    "jacket_curls": {
        "skin": "AA7158",
        "hair": {"style": "curls", "colour": "261D21", "highlight": "342830"},
        "top": {"style": "chore_jacket", "colour": "355CAB", "under": "F2E4C6", "trim": "EACB87"},
        "legs": {"style": "rolled_jeans", "colour": "465267", "cuff": "465267"},
        "shoes": {"style": "sneaker", "colour": "454B59", "sole": "C7BD9E", "laces": "F2E4C6"},
        "head": None,
        "face": {"png": "Freckles.png", "freckles": False},
    },
    "argyle_cap": {
        "skin": "C98F6C",
        "hair": {"style": "crop", "colour": "DAD6CE", "highlight": "F2EFE8"},
        "top": {"style": "argyle_sweater", "colour": "64794B", "diamonds": ("839662", "BAC69B"),
                "knit": "D4D3B0", "rib": "586B43", "under": "EADEBC"},
        "legs": {"style": "rolled_jeans", "colour": "55515A"},
        "shoes": {"style": "sneaker", "colour": "573F35", "sole": "E6DDC8", "laces": "EADEBC"},
        "head": {"style": "flat_cap", "colour": "B0A390", "peak": "A0937F"},
        "face": {"png": "Thinking.png", "freckles": False},
    },
    "vest_crop": {
        "skin": "8D5A3B",
        "hair": {"style": "crop", "colour": "382622", "highlight": "4A3129"},
        "top": {"style": "quilted_vest", "colour": "B45B2D", "under": "F1E6CF", "cuff": "D8CAB0",
                "seams": "934B2A", "pockets": "A8512E"},
        "legs": {"style": "rolled_jeans", "colour": "3C3A42"},
        "shoes": {"style": "sneaker", "colour": "293447", "sole": "E0DCCF", "laces": "F1E6CF"},
        "head": None,
        "face": {"png": "Cheerful Grin.png", "freckles": False},
    },
}


def _linear(hex_rgb):
    srgb = (int(hex_rgb[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return (*(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb), 1.0)


def finish(material, tag):
    """Tag a material with its kreelux_finish and set the finish's values on unlinked Principled inputs."""
    material["kreelux_finish"] = tag
    for node in material.node_tree.nodes:
        if node.type == "BSDF_PRINCIPLED":
            for name, value in FINISHES[tag].items():
                if not node.inputs[name].is_linked:
                    node.inputs[name].default_value = value
    return material


# Primitives: each returns a bmesh in rig rest space; faces that should shade round are marked smooth.

def _box(size, centre, angles=(0, 0, 0), bevel=0.03):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    for face in bm.faces:
        face.smooth = False
    if bevel:
        rounded = bmesh.ops.bevel(bm, geom=bm.verts[:] + bm.edges[:], offset=min(bevel, min(size) / 2.5),
                                  segments=2, profile=0.5, affect="EDGES")["faces"]  # 0 would cut inward
        for face in rounded:
            face.smooth = True
    bmesh.ops.rotate(bm, verts=bm.verts, matrix=Euler([radians(a) for a in angles]).to_matrix())
    bmesh.ops.translate(bm, vec=centre, verts=bm.verts)
    return bm


def _ball(size, centre, segments=(14, 9), angles=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segments[0], v_segments=segments[1], radius=0.5)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    bmesh.ops.rotate(bm, verts=bm.verts, matrix=Euler([radians(a) for a in angles]).to_matrix())
    bmesh.ops.translate(bm, vec=centre, verts=bm.verts)
    for face in bm.faces:
        face.smooth = True
    return bm


def _tube(points, radius, closed=False, sides=8, square=False):
    """A tube along a polyline; radius is round or (across the path's side, along its normal). Ends stay open.

    square gives a rounded-square section, for flat bands such as cuffs."""
    r1, r2 = radius if isinstance(radius, tuple) else (radius, radius)
    points = [Vector(p) for p in points]
    count = len(points)
    bm = bmesh.new()
    rings = []
    for i, point in enumerate(points):
        ahead = points[(i + 1) % count] if closed or i + 1 < count else point
        behind = points[i - 1] if closed or i else point
        tangent = (ahead - behind).normalized()
        up = Vector((0, 0, 1)) if abs(tangent.z) < 0.9 else Vector((1, 0, 0))
        side = tangent.cross(up).normalized()
        normal = side.cross(tangent).normalized()
        shape = (lambda v: v) if not square else (lambda v: (abs(v) ** 0.55) * (1 if v >= 0 else -1))
        rings.append([bm.verts.new(point + side * shape(cos(a)) * r1 + normal * shape(sin(a)) * r2)
                      for a in (2 * pi * k / sides for k in range(sides))])
    for i in range(count if closed else count - 1):
        a, b = rings[i], rings[(i + 1) % count]
        for k in range(sides):
            bm.faces.new((a[k], a[(k + 1) % sides], b[(k + 1) % sides], b[k])).smooth = True
    return bm


def _prism(outline, depth, y, bevel=0.0):
    """A flat panel from an x-z outline, from y to y + depth, with optionally rounded edges."""
    bm = bmesh.new()
    near = [bm.verts.new((x, y, z)) for x, z in outline]
    far = [bm.verts.new((x, y + depth, z)) for x, z in outline]
    bm.faces.new(near)
    bm.faces.new(far[::-1])
    for k in range(len(outline)):
        bm.faces.new((near[k], far[k], far[k - 1], near[k - 1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel:
        for face in bmesh.ops.bevel(bm, geom=bm.verts[:] + bm.edges[:], offset=bevel, segments=2,
                                    profile=0.5, affect="EDGES")["faces"]:
            face.smooth = True
    return bm


def _shell(body, keep, offset, thickness, outside=None):
    """An open cap following the body's faces where keep(point) holds, offset and thick along vertex normals;
    outside(point), if given, places its outer surface instead of the thickness."""
    faces = [f for f in body.faces if all(keep(body.verts[i]) for i in f)]
    bm = bmesh.new()
    inner, outer = {}, {}
    for f in faces:
        for i in f:
            if i not in inner:
                inner[i] = bm.verts.new(body.verts[i] + body.normals[i] * offset)
                outer[i] = bm.verts.new(outside(body.verts[i]) if outside else
                                        body.verts[i] + body.normals[i] * (offset + thickness))
    edges = [(a, b) for f in faces for a, b in zip(f, f[1:] + f[:1])]
    shared = Counter(frozenset(edge) for edge in edges)
    for f in faces:
        bm.faces.new([outer[i] for i in f]).smooth = True
        bm.faces.new([inner[i] for i in reversed(f)]).smooth = True
    for a, b in edges:
        if shared[frozenset((a, b))] == 1:  # the open rim
            bm.faces.new((outer[b], outer[a], inner[a], inner[b])).smooth = True
    return bm


class _Body:
    """One stock body part in rig rest space, for fitting pieces and measuring their clearance."""

    def __init__(self, obj, matrix):
        mesh = _evaluated(obj)
        rotation = matrix.to_3x3()
        self.obj = obj
        self.verts = [matrix @ v.co for v in mesh.vertices]
        self.normals = [(rotation @ v.normal).normalized() for v in mesh.vertices]
        self.faces = [list(p.vertices) for p in mesh.polygons]
        if "custom_normal" in mesh.attributes:
            mesh.attributes.remove(mesh.attributes["custom_normal"])
        self.true = [(rotation @ v.normal).normalized() for v in mesh.vertices]  # the normals the trim nodes read
        bpy.data.meshes.remove(mesh)
        self.bvh = BVHTree.FromPolygons(self.verts, self.faces)
        self.lo = Vector([min(v[k] for v in self.verts) for k in range(3)])
        self.hi = Vector([max(v[k] for v in self.verts) for k in range(3)])
        self.mid = (self.lo + self.hi) / 2
        self.lines = [[], [], []]  # the x, y and z of the body's edges, taking those within MERGE as one
        for lines, values in zip(self.lines, zip(*self.verts)):
            for value in sorted(values):
                if not lines or value - lines[-1] > MERGE:
                    lines.append(value)

    def place(self, point):
        """The body triangle under a rest point, its place there (u and v along the sides, w along the blended
        true vertex normals), and twice the triangle's area."""
        near = self.faces[self.bvh.find_nearest(point)[2]]
        best = None
        for face in [near] + [f for f in self.faces if f is not near and set(near) & set(f)]:
            for tri in ((face[0], face[k], face[k + 1]) for k in range(1, len(face) - 1)):
                a, b, c = (self.verts[i] for i in tri)
                na, nb, nc = (self.true[i] for i in tri)
                ab, ac = b - a, c - a
                over = Matrix((ab, ac, ab.cross(ac).normalized())).transposed().inverted() @ (point - a)
                for _ in range(8):  # Newton: the normal turns with u and v
                    blend = na + over.x * (nb - na) + over.y * (nc - na)
                    normal = blend.normalized()
                    turn = [over.z * (d - normal * d.dot(normal)) / blend.length for d in (nb - na, nc - na)]
                    miss = a + over.x * ab + over.y * ac + over.z * normal - point
                    over -= Matrix((ab + turn[0], ac + turn[1], normal)).transposed().inverted_safe() @ miss
                if miss.length < 1e-5:
                    option = (max(-over.x, -over.y, over.x + over.y - 1), tri, over, ab.cross(ac).length)
                    best = min(best or option, option, key=lambda o: o[0])
            if best and best[0] < 1e-4:
                break
        return best[1:]

    def frame(self, tri, uvw):
        """The axes of a place: the triangle's sides from its first corner and the blended normal."""
        a, b, c = (self.verts[i] for i in tri)
        na, nb, nc = (self.true[i] for i in tri)
        normal = (na + uvw.x * (nb - na) + uvw.y * (nc - na)).normalized()
        return Matrix((b - a, c - a, normal)).transposed()

    def clearance(self, point):
        """Signed distance from the surface, negative inside."""
        location, normal, _, distance = self.bvh.find_nearest(point)
        return distance if (point - location).dot(normal) >= 0 else -distance

    def corner(self, z):
        """Radius of the sharpest corner of a square limb's rounded cross-section at height z, from diagonal rays."""
        half, axis = (self.hi.x - self.lo.x) / 2, Vector((self.mid.x, self.mid.y, z))
        reach = max((self.bvh.ray_cast(axis, Vector((sx, sy, 0)).normalized())[0] - axis).length
                    for sx in (-1, 1) for sy in (-1, 1))
        return max(0.0, (sqrt(2) * half - reach) / (sqrt(2) - 1))

    def fits(self, bm):
        """Clearance of a piece's vertices, and whether any of its triangles cross the body anyway."""
        low = min(self.clearance(v.co) for v in bm.verts)
        return low, low >= GAP and not BVHTree.FromBMesh(bm).overlap(self.bvh)


def _evaluated(obj):
    graph = bpy.context.evaluated_depsgraph_get()
    graph.update()
    return bpy.data.meshes.new_from_object(obj.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph)


def _body_nodes(name, uv_smooth, unseen=()):
    """The stock level-1 smoothing as nodes, which render simplification cannot switch off, plus the garment paint.

    The kreelux_paint corner attribute holds the material slot of each smoothed face: smoothing splits every face
    into one face per corner, in corner order. At the default Quality, or with its UVs smoothed, the node takes many
    times as long a frame; at level 1 Quality changes nothing, and only the head's face shows its UVs. Smoothing
    the unseen attributes takes a third of the rest."""
    group = bpy.data.node_groups.get(name)
    if group:
        return group
    group = bpy.data.node_groups.new(name, "GeometryNodeTree")
    for way in ("INPUT", "OUTPUT"):
        group.interface.new_socket("Geometry", in_out=way, socket_type="NodeSocketGeometry")
    nodes, link = group.nodes, group.links.new
    cage, out = nodes.new("NodeGroupInput"), nodes.new("NodeGroupOutput")
    smooth, colour = nodes.new("GeometryNodeSubdivisionSurface"), nodes.new("GeometryNodeSetMaterialIndex")
    smooth.inputs["Quality"].default_value, smooth.inputs["UV Smooth"].default_value = 1, uv_smooth
    paint, pick = nodes.new("GeometryNodeInputNamedAttribute"), nodes.new("GeometryNodeSampleIndex")
    paint.data_type = pick.data_type = "INT"
    paint.inputs["Name"].default_value = "kreelux_paint"
    pick.domain = "CORNER"
    seen = cage.outputs[0]
    for attribute in unseen:
        drop = nodes.new("GeometryNodeRemoveAttribute")
        drop.inputs["Name"].default_value = attribute
        link(seen, drop.inputs[0])
        seen = drop.outputs[0]
    link(seen, smooth.inputs["Mesh"])
    link(smooth.outputs[0], colour.inputs["Geometry"])
    link(cage.outputs[0], pick.inputs["Geometry"])
    link(next(o for o in paint.outputs if o.enabled), next(i for i in pick.inputs if i.name == "Value" and i.enabled))
    link(nodes.new("GeometryNodeInputIndex").outputs[0], pick.inputs["Index"])
    link(next(o for o in pick.outputs if o.enabled), colour.inputs["Material Index"])
    link(colour.outputs[0], out.inputs[0])
    return group


def _smooth(rig):
    """Swap the body's Subdivision modifiers for _body_nodes in the same stack place. The meshes keep their
    vertices, weights and elbow and knee correctives, so a dressed limb bends exactly as the stock one does."""
    for obj in rig.children:
        old = next((m for m in obj.modifiers if m.type == "SUBSURF"), None)
        if old is None:
            continue
        if obj.animation_data:
            for curve in [c for c in obj.animation_data.drivers if c.data_path.startswith("modifiers[")]:
                obj.animation_data.drivers.remove(curve)
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        place = obj.modifiers.find(old.name)
        obj.modifiers.remove(old)
        head = not any(m.type == "ARMATURE" for m in obj.modifiers)
        obj.modifiers.new("Kreelux body", "NODES").node_group = (
            _body_nodes("Kreelux head", "Keep Boundaries") if head else
            _body_nodes("Kreelux body", "None", ("Face", "Faceless", "Col") if LEAN else ()))
        obj.modifiers.move(len(obj.modifiers) - 1, place)


def _follow_nodes():
    """Carry trim on the posed body: every trim vertex keeps its place over one triangle of the smoothed body.

    kreelux_tri holds the triangle's vertices and kreelux_uvw the place: u and v along its sides, w off its face.
    A triangle squeezed below its kreelux_area, as in the crook of a bent elbow, flattens the trim with it."""
    group = bpy.data.node_groups.get("Kreelux trim")
    if group:
        return group
    group = bpy.data.node_groups.new("Kreelux trim", "GeometryNodeTree")
    group.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    group.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    group.interface.new_socket("Body", in_out="INPUT", socket_type="NodeSocketObject")
    nodes, link = group.nodes, group.links.new
    trim, out = nodes.new("NodeGroupInput"), nodes.new("NodeGroupOutput")
    body, place = nodes.new("GeometryNodeObjectInfo"), nodes.new("GeometryNodeSetPosition")
    body.transform_space = "RELATIVE"
    link(trim.outputs[1], body.inputs["Object"])

    def attribute(name, kind):
        node = nodes.new("GeometryNodeInputNamedAttribute")
        node.data_type = kind
        node.inputs["Name"].default_value = name
        return next(o for o in node.outputs if o.enabled)

    def split(socket):
        node = nodes.new("ShaderNodeSeparateXYZ")
        link(socket, node.inputs[0])
        return node.outputs

    def math(operation, *inputs, kind="ShaderNodeVectorMath"):
        node = nodes.new(kind)
        node.operation = operation
        sockets = [i for i in node.inputs if i.enabled]
        if kind == "ShaderNodeMath":
            sockets[1].default_value = 1.0
        for source, socket in zip(inputs, sockets):
            link(source, socket)
        return next(o for o in node.outputs if o.enabled)

    def corners(field):
        sockets = []
        for index in split(attribute("kreelux_tri", "FLOAT_VECTOR")):
            node = nodes.new("GeometryNodeSampleIndex")
            node.data_type, node.domain = "FLOAT_VECTOR", "POINT"
            link(body.outputs["Geometry"], node.inputs["Geometry"])
            link(field, next(i for i in node.inputs if i.name == "Value" and i.enabled))
            link(index, node.inputs["Index"])
            sockets.append(next(o for o in node.outputs if o.enabled))
        return sockets

    def blend(a, b, c):
        for side, amount in ((math("SUBTRACT", b, a), u), (math("SUBTRACT", c, a), v)):
            a = math("ADD", a, math("SCALE", side, amount))
        return a

    u, v, w = split(attribute("kreelux_uvw", "FLOAT_VECTOR"))
    a, b, c = corners(nodes.new("GeometryNodeInputPosition").outputs[0])
    normals = corners(nodes.new("GeometryNodeInputNormal").outputs["True Normal"])
    area = math("LENGTH", math("CROSS_PRODUCT", math("SUBTRACT", b, a), math("SUBTRACT", c, a)))
    ratio = math("DIVIDE", area, attribute("kreelux_area", "FLOAT"), kind="ShaderNodeMath")
    lift = math("MULTIPLY", w, math("MINIMUM", ratio, kind="ShaderNodeMath"), kind="ShaderNodeMath")
    up = math("NORMALIZE", blend(*normals))
    point = math("ADD", blend(a, b, c), math("SCALE", up, lift))
    # Shade from kreelux_shade, the rest normal along the same sides and up, except on flat faces.
    x, y, z = split(attribute("kreelux_shade", "FLOAT_VECTOR"))
    rounded = math("ADD", math("ADD", math("SCALE", math("SUBTRACT", b, a), x), math("SCALE", math("SUBTRACT", c, a), y)),
                   math("SCALE", up, z))
    flat, pick = nodes.new("GeometryNodeFieldOnDomain"), nodes.new("GeometryNodeSwitch")
    flat.data_type, flat.domain, pick.input_type = "FLOAT_VECTOR", "FACE", "VECTOR"
    link(nodes.new("GeometryNodeInputNormal").outputs["True Normal"], next(i for i in flat.inputs if i.enabled))
    link(nodes.new("GeometryNodeInputShadeSmooth").outputs[0], pick.inputs["Switch"])
    link(next(o for o in flat.outputs if o.enabled), pick.inputs["False"])
    link(rounded, pick.inputs["True"])
    shade = nodes.new("GeometryNodeSetMeshNormal")
    shade.mode, shade.domain = "FREE", "CORNER"
    link(pick.outputs[0], shade.inputs["Custom Normal"])
    start = trim.outputs[0]
    if LEAN:  # work both out once a vertex; the shading would work them out again for every corner of every face
        held = nodes.new("GeometryNodeCaptureAttribute")
        held.domain = "POINT"
        for name, source in (("Position", point), ("Shade", rounded)):
            held.capture_items.new("VECTOR", name)
            link(source, held.inputs[name])
        link(start, held.inputs["Geometry"])
        start, point = held.outputs["Geometry"], held.outputs["Position"]
        link(held.outputs["Shade"], pick.inputs["True"])
    link(start, place.inputs["Geometry"])
    link(point, place.inputs["Position"])
    link(place.outputs[0], shade.inputs["Mesh"])
    link(shade.outputs[0], out.inputs[0])
    return group


def _rest_matrix(rig, obj):
    matrix = obj.matrix_parent_inverse @ obj.matrix_basis
    if obj.parent_type == "BONE":
        bone = rig.data.bones[obj.parent_bone]
        matrix = bone.matrix_local @ Matrix.Translation((0, bone.length, 0)) @ matrix
    return matrix


class _Tailor:
    """Collects one outfit's pieces per body part in rig rest space, then joins each part's pieces into one mesh."""

    def __init__(self, rig, label):
        self.rig, self.label = rig, label
        self.body = {}
        pose, rig.data.pose_position = rig.data.pose_position, "REST"
        bpy.context.view_layer.update()
        for obj in rig.children:
            part = PARTS.get(obj.name.rsplit(".", 1)[0] if obj.name[-4:-3] == "." else obj.name)
            if part and obj.type == "MESH" and not obj.hide_render:
                self.body[part] = _Body(obj, _rest_matrix(rig, obj))
        rig.data.pose_position = pose
        bpy.context.view_layer.update()
        if len(self.body) != len(PARTS):
            raise ValueError(f"{rig.name}: expected the stock body parts {sorted(PARTS)}")
        self.waist = rig.data.bones["Uppertorso"].head_local.z  # the argyle rows sit either side of it
        self.bones = {"head": self.body["head"].obj.parent_bone, "torso": "Uppertorso",
                      "arm_l": "Lowerarm.L", "arm_r": "Lowerarm.R", "leg_l": "Lowerleg.L", "leg_r": "Lowerleg.R"}
        self.pieces, self.shade = {}, {}
        self.paint_map = {part: [None] * len(body.faces) for part, body in self.body.items()}
        self.materials = {}

    def copy_body(self):
        """Give a later outfit its own torso, arms and legs to paint; the head is shared."""
        for part, body in self.body.items():
            if part != "head":
                old = body.obj
                body.obj = old.copy()
                body.obj.name = f"{self.rig.name} | {self.label} | {old.name}"
                body.obj.data = old.data.copy()
                for collection in old.users_collection:
                    collection.objects.link(body.obj)

    def mat(self, role, hex_rgb, tag="plastic"):
        key = f"{self.rig.name} | {self.label} | {role}"
        material = self.materials.get(key)
        if material is None:
            material = bpy.data.materials.new(key)
            material.use_nodes = True
            material.diffuse_color = _linear(hex_rgb)
            material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = _linear(hex_rgb)
            self.materials[key] = finish(material, tag)
        return material

    def paint(self, part, material, where=None):
        """Colour body faces as a garment: all of them, or those where(centre, normal) picks."""
        body = self.body[part]
        for k, face in enumerate(body.faces):
            centre = sum((body.verts[i] for i in face), Vector()) / len(face)
            normal = sum((body.normals[i] for i in face), Vector()).normalized()
            if where is None or where(centre, normal):
                self.paint_map[part][k] = material

    def edge(self, part, z):
        """The painted edge nearest below height z: a garment can only end on a row of body faces."""
        body = self.body[part]
        return max(max(body.verts[i].z for i in face) for face in body.faces
                   if sum(body.verts[i].z for i in face) / len(face) < z)

    def put(self, bm, material, part, settle=True, sink=False, detail=False):
        """Add a piece on a body part, pushed GAP off it along the surface normal nearest its centre.

        detail marks trim too small to see from far off, which far_detail.py leaves out there.

        sink first flattens the side inside the body against its surface, so a ball reads as half buried."""
        body = self.body[part]
        for vert in bm.verts if sink else ():
            if body.clearance(vert.co) < SINK:
                location, normal, _, _ = body.bvh.find_nearest(vert.co)
                vert.co = location + normal * SINK
        for _ in range(20 if sink else 0):  # lift the facets that dip under GAP between their corners
            bm.faces.ensure_lookup_table()
            tree, lift = BVHTree.FromBMesh(bm), {}
            for point, normal in zip(body.verts, body.normals):
                index = tree.find_nearest(point, GAP + 2e-4)[2]
                if index is not None:
                    lift.update((vert, normal) for vert in bm.faces[index].verts)
            if not lift:
                break
            for vert, normal in lift.items():
                vert.co += normal * 0.001
        if sink:
            # Nobody sees the faces pressed against the body. Left in, dozens of balls stack them a few microns
            # apart, where the geometry audit's rays miscount and report a false PENETRATION.
            bm.normal_update()
            bmesh.ops.delete(bm, context="FACES", geom=[
                face for face in bm.faces if all(body.clearance(v.co) < 2 * SINK for v in face.verts)
                and face.normal.dot(body.bvh.find_nearest(face.calc_center_median())[1]) < -0.5])
        for _ in range(12 if settle else 0):
            low, ok = body.fits(bm)
            if ok:
                break
            centre = sum((v.co for v in bm.verts), Vector()) / len(bm.verts)
            step = max(GAP - low, 0) + 0.001  # a millimetre more each time a facet still crosses a rounded edge
            bmesh.ops.translate(bm, vec=body.bvh.find_nearest(centre)[1] * step, verts=bm.verts)
        if part != "head":
            self._crease(bm, body, CLOSE[part])
        verts, faces, smooth, mats, small = self.pieces.setdefault(part, ([], [], [], [], []))
        bm.verts.index_update()
        start = len(verts)
        verts.extend(v.co.copy() for v in bm.verts)
        if part != "head":
            shade = bm.verts.layers.float_vector["shade"]
            self.shade.setdefault(part, []).extend(v[shade].copy() for v in bm.verts)
        for face in bm.faces:
            faces.append([start + v.index for v in face.verts])
            smooth.append(face.smooth)
            mats.append(material)
            small.append(detail)
        bm.free()

    @staticmethod
    def _crease(bm, body, close):
        """Cut a piece so it bends where the body does: on every body row, and where it lies close, over every
        edge of the body's triangles."""
        leg = body.lo.z < 1  # a limb that reaches the floor
        shade = bm.verts.layers.float_vector.new("shade")  # as uncut: new corners on a flat side would sharpen its edges
        bm.normal_update()
        for vert in bm.verts:
            vert[shade] = vert.normal
        layer = bm.faces.layers.int.new("close")
        for face in bm.faces:
            face[layer] = all(body.clearance(v.co) < close for v in face.verts)

        def cut(faces, point, normal):
            geom = {g for f in faces for g in (f, *f.edges, *f.verts)}
            if geom:
                bmesh.ops.bisect_plane(bm, geom=list(geom), plane_co=point, plane_no=normal)
        for k in (2, 0, 1):
            lo, hi = min(v.co[k] for v in bm.verts), max(v.co[k] for v in bm.verts)
            for at in body.lines[k]:
                if lo + 1e-3 < at < hi - 1e-3:
                    cut([f for f in bm.faces if k == 2 or f[layer] or k == 1 and leg and abs(at - body.mid.y) < 0.33], [at] * 3, [k == axis for axis in range(3)])
        over = {}
        for face in bm.faces:
            if face[layer]:
                over.setdefault(body.bvh.find_nearest(face.calc_center_median())[2], []).append(face)
        for index, faces in over.items():  # the diagonal that splits a body face into two triangles
            face = body.faces[index]
            normal = sum((body.normals[i] for i in face), Vector())
            cut([f for f in faces if f.is_valid], body.verts[face[0]],
                (body.verts[face[2]] - body.verts[face[0]]).cross(normal))
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.0008)  # slivers between cuts poke into a bent ankle

    def cuff(self, part, material, z, radius, toe=0.0, square=True):
        """A tube round a limb at height z, stopping short of its inner face; toe extends it forward."""
        body = self.body[part]
        r1, r2 = radius
        for extra in (k * 0.001 for k in range(10)):
            tube = self._cuff(body, z, r1, r2, toe, ROOM + r1 + extra, body.corner(z), square)
            if body.fits(tube)[1]:
                return self.put(tube, material, part, settle=False)
            tube.free()
        raise ValueError(f"{self.label}: no clear fit for a cuff on {part} at z {z:.3f}")

    @staticmethod
    def _cuff(body, z, r1, r2, toe, offset, rounding, square):
        corner = rounding + offset
        x0, x1 = body.lo.x - offset, body.hi.x + offset
        y0, y1 = body.lo.y - offset, body.hi.y + offset + toe
        inner = 1 if body.mid.x < 0 else -1  # toward the torso or the other leg
        if inner < 0:
            x0, x1 = -x1, -x0  # build with the inner face on +x, then mirror back
        cx = (x0 + x1) / 2
        loop = [Vector((x1, (y0 + y1) / 2))]
        for corner_x, corner_y, start in ((x1 - corner, y1 - corner, 0), (x0 + corner, y1 - corner, 90),
                                          (x0 + corner, y0 + corner, 180), (x1 - corner, y0 + corner, 270)):
            loop += [Vector((corner_x + corner * cos(radians(start + a)), corner_y + corner * sin(radians(start + a))))
                     for a in (90 * k / 4 for k in range(5))]
        limit = (x1 - cx) - offset - INSIDE
        bm = _tube([(p.x * inner, p.y, z) for p in loop if p.x - cx < limit], (r1, r2), sides=8, square=square)
        bmesh.ops.holes_fill(bm, edges=bm.edges[:], sides=8)  # close the two ends, so they read as tucked in
        return bm

    def build(self):
        """Join each body part's pieces into one mesh parented to its bone, and apply the body paint."""
        collection = self.rig.users_collection[0]
        objects = []
        for part, (verts, faces, smooth, mats, small) in self.pieces.items():
            bone = self.bones[part]
            name = f"{self.rig.name} | {self.label} | {part}"
            mesh = bpy.data.meshes.new(name)
            mesh.from_pydata(verts, [], faces)
            slots = {m: k for k, m in enumerate(dict.fromkeys(mats))}
            for material in slots:
                mesh.materials.append(material)
            mesh.polygons.foreach_set("material_index", [slots[m] for m in mats])
            mesh.polygons.foreach_set("use_smooth", smooth)
            mesh.attributes.new("kreelux_detail", "BOOLEAN", "FACE").data.foreach_set("value", small)
            mesh.update()
            obj = bpy.data.objects.new(name, mesh)
            collection.objects.link(obj)
            obj.parent, obj.parent_type, obj.parent_bone = self.rig, "BONE", bone
            rest = self.rig.data.bones[bone]
            obj.matrix_parent_inverse = (rest.matrix_local @ Matrix.Translation((0, rest.length, 0))).inverted()
            objects.append(obj)
            if part == "head":
                continue  # rigid, as the head itself is
            places = [self.body[part].place(vert) for vert in verts]
            shades = [self.body[part].frame(tri, uvw).inverted() @ normal
                      for (tri, uvw, _), normal in zip(places, self.shade[part])]
            for key, kind, field, values in (
                    ("kreelux_shade", "FLOAT_VECTOR", "vector", [x for shade in shades for x in shade]),
                    ("kreelux_tri", "FLOAT_VECTOR", "vector", [i for tri, _, _ in places for i in tri]),
                    ("kreelux_uvw", "FLOAT_VECTOR", "vector", [x for _, uvw, _ in places for x in uvw]),
                    ("kreelux_area", "FLOAT", "value", [area for _, _, area in places])):
                mesh.attributes.new(key, kind, "POINT").data.foreach_set(field, values)
            follow = obj.modifiers.new("Kreelux trim", "NODES")
            follow.node_group = _follow_nodes()
            follow.properties.inputs.Socket_2.value = self.body[part].obj  # the Body socket
        for part, paint in self.paint_map.items():
            mesh = self.body[part].obj.data
            if all(m is None for m in paint):
                continue
            keep = mesh.materials[0] if mesh.materials else None
            paint = [m or keep for m in paint]
            slots = {m: k for k, m in enumerate(dict.fromkeys(paint))}
            mesh.materials.clear()
            for material in slots:
                mesh.materials.append(material)
            attribute = mesh.attributes.get("kreelux_paint") or mesh.attributes.new("kreelux_paint", "INT", "CORNER")
            attribute.data.foreach_set("value", [slots[m] for m in paint])
        return objects


# Hair: every style has an under-hat version that stops below the hat line and keeps its volume low.

def _head(t):
    head = t.body["head"]
    half = (head.hi - head.lo) / 2
    hat_line = head.mid.z + 0.74 * half.z  # clear of every HD face's eyes

    def hairline(front, back, under_hat):
        """Hair above a line at front over the brow, stepping down to back behind the ears; under a hat, only
        the sides and back below the hat line."""
        def keep(p):
            behind = (head.mid.y - p.y) / half.y  # -1 at the face, 0 at the ears, 1 at the back
            if under_hat:
                return behind > -0.1 and back < p.z < hat_line - 0.02
            return p.z > (back if behind > 0.5 else front)
        return keep
    return head, half, hat_line, hairline


def _curl_rings(t, spec, rings, size):
    """Overlapping curls half sunk in the head: rings of (count, reach, height, start and sweep in degrees)."""
    head, half, _, _ = _head(t)
    hair, highlight = t.mat("hair", spec["colour"]), t.mat("hair highlight", spec.get("highlight", spec["colour"]))
    rng = random.Random(521)
    for ring, (n, reach, height, start, sweep) in enumerate(rings):
        for i in range(n):
            a = radians(start + sweep * ((i + 0.5 * (ring % 2)) / n if sweep == 360 else (i + 0.5) / n))
            d = rng.uniform(*size)
            centre = head.mid + Vector((reach * half.x * cos(a), reach * half.y * sin(a),
                                        height * half.z + rng.uniform(-0.02, 0.02)))
            ball = _ball((d, d, d * 0.95), centre, segments=(16, 10) if d > 0.28 else (12, 8))
            t.put(ball, highlight if i % 6 == 0 else hair, "head", sink=True)


def _curls(t, spec, under_hat):
    head, half, hat_line, hairline = _head(t)
    c = head.mid
    back = c.z + (0.02 if under_hat else 0.62) * half.z
    t.put(_shell(head, hairline(c.z + 0.62 * half.z, back, under_hat), GAP, 0.04), t.mat("hair", spec["colour"]),
          "head", settle=False)
    if under_hat:  # one low ring round the sides and back, below the brim
        return _curl_rings(t, spec, [(14, 0.95, 0.34, 165, 210)], (0.2, 0.26))
    _curl_rings(t, spec, [(16, 0.92, 0.84, 0, 360), (12, 0.7, 1.1, 0, 360), (7, 0.38, 1.24, 0, 360),
                          (1, 0, 1.3, 0, 360)], (0.29, 0.34))


def _buns(t, spec, under_hat):
    head, half, hat_line, hairline = _head(t)
    hair, highlight = t.mat("hair", spec["colour"]), t.mat("hair highlight", spec.get("highlight", spec["colour"]))
    c = head.mid
    t.put(_shell(head, hairline(c.z + 0.5 * half.z, c.z - 0.4 * half.z, under_hat), GAP, 0.03), hair, "head",
          settle=False)
    for side in (-1, 1):
        if under_hat:  # low buns at the nape
            centre, d = c + Vector((side * 0.3 * half.x, -half.y, -0.5 * half.z)), 0.4
        else:  # two high buns
            centre, d = c + Vector((side * 0.55 * half.x, -0.1 * half.y, 1.12 * half.z)), 0.5
        t.put(_ball((d, d, d * 0.95), centre), hair, "head", sink=True)
        for i in range(7):
            a = 2 * pi * i / 7
            dot = centre + Vector((0.3 * d * cos(a), 0.3 * d * sin(a), 0.1 * d * sin(2 * a)))
            t.put(_ball((0.42 * d,) * 3, dot, segments=(10, 7)), highlight if i % 3 == 0 else hair, "head")


def _crop(t, spec, under_hat):
    head, half, hat_line, hairline = _head(t)
    hair, c = t.mat("hair", spec["colour"]), head.mid
    back = c.z if under_hat else c.z + 0.62 * half.z
    t.put(_shell(head, hairline(c.z + 0.62 * half.z, back, under_hat), GAP, 0.05), hair, "head", settle=False)
    if under_hat:  # fluffy tufts from ear to ear round the back
        return _curl_rings(t, spec, [(9, 0.88, 0.31, 165, 210), (10, 0.88, 0.12, 172, 196)], (0.34, 0.4))
    _curl_rings(t, spec, [(20, 0.94, 0.76, 0, 360), (16, 0.82, 1.0, 0, 360), (11, 0.55, 1.1, 0, 360),
                          (5, 0.24, 1.14, 0, 360)], (0.22, 0.27))


HAIR = {"curls": _curls, "buns": _buns, "crop": _crop}


# Tops: the torso and arms are the garment; the hands below WRIST are skin.

def _wrist(t, part):
    body = t.body[part]
    return t.edge(part, body.lo.z + WRIST * (body.hi.z - body.lo.z))


def _sleeves(t, material, skin):
    for part in ("arm_l", "arm_r"):
        hand = _wrist(t, part)
        t.paint(part, material)
        t.paint(part, skin, lambda c, n: c.z < hand)


def _chore_jacket(t, spec, skin):
    jacket, tee, stitch = t.mat("jacket", spec["colour"]), t.mat("tee", spec["under"]), t.mat("stitch", spec["trim"])
    torso, top = t.body["torso"], t.body["torso"].hi.z - 0.06
    front = torso.hi.y + GAP
    t.paint("torso", jacket)
    _sleeves(t, jacket, skin)
    low = torso.lo.z + 0.08  # tee insert and the two plackets over it
    t.put(_box((0.7, 0.03, top - low), (0, front + 0.015, (low + top) / 2), bevel=0), tee, "torso")
    for side in (-1, 1):
        t.put(_box((0.1, 0.05, top - low), (side * 0.4, front + 0.025, (low + top) / 2), bevel=0), jacket, "torso")
    for side in (-1, 1):  # collar wing: a turned-down flap, nearly meeting the other at the neck
        t.put(_prism([(side * x, z) for x, z in ((0.16, top + 0.03), (0.55, top - 0.1), (0.4, top - 0.36),
                                                 (0.05, top - 0.2))], 0.07, front + 0.025, bevel=0.025), jacket, "torso")
        t.put(_box((0.4, 0.05, 0.36), (side * 0.66, front + 0.025, 3.2), bevel=0.03), jacket, "torso",
              detail=True)  # pocket
        t.put(_tube([(side * 0.66 - 0.17, front + 0.062, 3.31), (side * 0.66 + 0.17, front + 0.062, 3.31)], 0.012,
                    sides=6), stitch, "torso", detail=True)
    for z in (2.4, 2.76, 3.14):
        t.put(_ball((0.065, 0.035, 0.065), (-0.4, front + 0.06, z), segments=(10, 6)), stitch, "torso",
              detail=True)  # snap
    for part in ("arm_l", "arm_r"):
        t.cuff(part, jacket, _wrist(t, part) + 0.085, (0.04, 0.1))


def _argyle_sweater(t, spec, skin):
    sweater, knit = t.mat("sweater", spec["colour"]), t.mat("argyle knit", spec["knit"])
    shades = [t.mat(f"argyle {k}", hex_rgb) for k, hex_rgb in enumerate(spec["diamonds"])]
    rib, collar = t.mat("knit rib", spec["rib"], "fabric"), t.mat("shirt collar", spec["under"])
    torso, top = t.body["torso"], t.body["torso"].hi.z - 0.06
    front, back = torso.hi.y + GAP, torso.lo.y - GAP
    t.paint("torso", sweater)
    _sleeves(t, sweater, skin)
    for row, z in enumerate((t.waist - 0.25, t.waist + 0.25)):
        for col, x in enumerate((-0.48, 0, 0.48)):
            t.put(_prism([(x, z + 0.25), (x + 0.23, z), (x, z - 0.25), (x - 0.23, z)], 0.02, front),
                  shades[1 - col % 2], "torso")
            for dx in (-1, 1):
                t.put(_tube([(x - dx * 0.23, front + 0.032, z + 0.24), (x + dx * 0.23, front + 0.032, z - 0.24)],
                            0.009, sides=6), knit, "torso", detail=True)
    t.put(_prism([(-0.53, top), (0.53, top), (0, top - 0.34)], 0.012, front), collar, "torso")  # shirt in the V
    for y, depth in ((front, 0.035), (back, -0.035)):  # knitted hem, front and back only: the arms hide the sides
        t.put(_box((1.9, abs(depth), 0.17), (0, y + depth / 2, torso.lo.z + 0.11), bevel=0.015), rib, "torso")
    for part in ("arm_l", "arm_r"):
        t.cuff(part, collar, _wrist(t, part) + 0.04, (0.014, 0.05))  # shirt cuff


def _quilted_vest(t, spec, skin):
    vest, sleeves = t.mat("vest", spec["colour"]), t.mat("sleeves", spec["under"])
    seams, pockets = t.mat("quilt seams", spec["seams"]), t.mat("vest pockets", spec["pockets"])
    cuffs = t.mat("knit cuffs", spec["cuff"], "fabric")
    torso, top = t.body["torso"], t.body["torso"].hi.z - 0.06
    front, back = torso.hi.y + GAP, torso.lo.y - GAP
    t.paint("torso", vest)
    _sleeves(t, sleeves, skin)
    t.put(_prism([(-0.56, top), (0.56, top), (0, top - 0.62)], 0.012, front), sleeves, "torso")  # shirt in the V
    for y, r in ((front + 0.016, 0.014), (back - 0.016, 0.014)):
        for z in (2.74, 3.1) if y > 0 else (2.72, 3.3, 3.62):  # the V takes the top seam's place in front
            t.put(_tube([(-0.92, y, z), (-0.5, y, z + 0.026), (0.5, y, z + 0.026), (0.92, y, z)], r, sides=6),
                  seams, "torso", detail=True)
    for side in (-1, 1):
        t.put(_box((0.52, 0.05, 0.3), (side * 0.5, front + 0.025, 2.42), bevel=0.03), pockets, "torso", detail=True)
    for part in ("arm_l", "arm_r"):
        t.cuff(part, cuffs, _wrist(t, part) + 0.04, (0.012, 0.05))


TOPS = {"chore_jacket": _chore_jacket, "argyle_sweater": _argyle_sweater, "quilted_vest": _quilted_vest}


def _rolled_jeans(t, spec):
    jeans = t.mat("jeans", spec["colour"], "fabric")
    cuff = t.mat("jeans cuff", spec.get("cuff", spec["colour"]), "fabric")  # the turned-up inside, often lighter
    for part in ("leg_l", "leg_r"):
        body = t.body[part]
        t.paint(part, jeans)
        ankle = body.lo.z + ANKLE * (body.hi.z - body.lo.z)
        if "cuff" in spec:
            t.cuff(part, cuff, t.edge(part, ankle) + 0.06, (0.022, 0.07))


LEGS = {"rolled_jeans": _rolled_jeans}


def _sneaker(t, spec):
    shoe, sole, laces = t.mat("shoe", spec["colour"]), t.mat("sole", spec["sole"]), t.mat("laces", spec["laces"])
    for part in ("leg_l", "leg_r"):
        body = t.body[part]
        ankle, welt = body.lo.z + ANKLE * (body.hi.z - body.lo.z), body.lo.z + 0.1
        top, m, floor = t.edge(part, ankle), body.mid, body.lo.z + 0.004
        inner = 1 if m.x < 0 else -1
        t.paint(part, shoe, lambda c, n: c.z < ankle)
        t.paint(part, sole, lambda c, n: c.z < welt)

        def slab(reach):
            def outside(p):
                dx, dy = p.x - m.x, p.y - m.y
                k = reach / (abs(dx) ** 8 + abs(dy) ** 8) ** 0.125
                x = dx * k if inner * dx < 0 else inner * min(abs(dx * k), 0.485)  # never past the limb's inner face
                return Vector((m.x + x, m.y + dy * k, p.z if p.z > body.lo.z + 0.08 else floor))
            return outside

        def keep(low, high):
            return lambda p: (low < p.z < high and inner * (p.x - m.x) < 0.47
                              and max(abs(p.x - m.x), abs(p.y - m.y)) > 0.35)
        bm = _shell(body, keep(body.lo.z + 0.03, body.lo.z + 0.14), 4 * GAP, 0, slab(0.55))
        wall = {f for f in bm.faces if min(v.co.z for v in f.verts) < floor + 1e-4 and max(v.co.z for v in f.verts) > welt}
        rounding = 0.035  # the sole's lower edge
        for height in (rounding, rounding / 3):
            geom = {g for f in wall for g in (f, *f.edges, *f.verts)}
            cut = bmesh.ops.bisect_plane(bm, geom=list(geom), plane_co=(0, 0, floor + height), plane_no=(0, 0, 1))
            wall = {g for g in cut["geom"] if isinstance(g, bmesh.types.BMFace)}
        for vert in {v for f in wall for v in f.verts if v.co.z < floor + rounding}:
            inset = rounding - sqrt(max(0, rounding ** 2 - (floor + rounding - vert.co.z) ** 2))
            dx, dy = vert.co.x - m.x, vert.co.y - m.y
            k = 1 - inset / max(abs(dx), abs(dy))
            vert.co.x, vert.co.y = m.x + dx * k, m.y + dy * k
        t.put(bm, sole, part, settle=False)
        t.cuff(part, shoe, body.lo.z + 0.365, (0.02, 0.168))  # shoe above the ankle joint (z 0.193)
        t.cuff(part, shoe, body.lo.z + 0.16, (0.02, 0.03))  # and below it
        for k in range(2):
            t.put(_box((0.42, 0.03, 0.025), (m.x, body.hi.y + 0.055, top - 0.05 - 0.06 * k), bevel=0.008), laces, part,
                  settle=False, detail=True)


SHOES = {"sneaker": _sneaker}


def _flat_cap(t, spec):
    head, half, hat_line, _ = _head(t)
    cap, peak = t.mat("cap", spec["colour"]), t.mat("cap peak", spec["peak"])
    c, size = head.mid, Vector((half.x + 0.07, half.y + 0.08, 0.36))
    centre = Vector((c.x, c.y + 0.03, hat_line + 0.05))

    def dome(p):
        out = p - centre
        out.z *= 3 if out.z > 0 else 1  # spread the sparse head-top vertices, or the crown comes to a point
        q = centre + out / Vector([a / b for a, b in zip(out, size)]).length
        if head.clearance(q) < 0.03:
            q = p + head.normals[min(range(len(head.verts)), key=lambda i: (head.verts[i] - p).length)] * 0.035
        return q
    crown = _shell(head, lambda p: p.z > hat_line - 0.01, GAP, 0, dome)
    t.put(crown, cap, "head", settle=False)
    bm, rows = bmesh.new(), []  # the peak: a crescent round the brow
    for k in range(17):
        a = radians(25 + 130 * k / 16)
        near, far = half.x + 0.02, half.x + 0.05 + 0.1 * sin(pi * k / 16)
        rows.append([bm.verts.new((c.x + r * cos(a), c.y + r * sin(a), hat_line + z))
                     for r, z in ((near, 0.14), (far, 0.12), (far, 0.04), (near, 0.0))])
    for a, b in zip(rows, rows[1:]):
        for k in range(4):
            bm.faces.new((a[k], a[k - 1], b[k - 1], b[k])).smooth = k != 1
    bm.faces.new(rows[0]), bm.faces.new(rows[-1][::-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    t.put(bm, peak, "head")


HEADWEAR = {"flat_cap": _flat_cap}


def _face(t, look, face_dir):
    """The kreelux HD face: a copy of the rig's material with the chosen PNG in its Face Texture node."""
    head = t.body["head"].obj
    material = head.data.materials[0].copy()
    material.name = f"{t.rig.name} | {t.label} | face"
    tree = material.node_tree
    texture = tree.nodes["Face Texture"]
    texture.image = bpy.data.images.load(str(Path(face_dir) / look["face"]["png"]), check_existing=True)
    texture.image.pack()
    for link in [link for link in tree.links if link.from_node.name == "Image Texture"]:
        socket = link.to_socket  # the template body texture under the decal becomes plain skin
        tree.links.remove(link)
        socket.default_value = _linear(look["skin"])
    if look["face"].get("freckles"):  # Clyde's freckle band, kept over whatever expression is shown
        principled = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
        base = principled.inputs["Base Color"].links[0].from_socket
        uv = texture.inputs["Vector"].links[0].from_socket
        freckles = tree.nodes.new("ShaderNodeTexImage")
        freckles.label = "Freckle band"
        freckles.image = bpy.data.images.load(str(Path(face_dir) / "Freckles.png"), check_existing=True)
        freckles.image.pack()
        freckles.extension = "CLIP"
        tree.links.new(uv, freckles.inputs["Vector"])
        height = tree.nodes.new("ShaderNodeSeparateXYZ")
        tree.links.new(uv, height.inputs[0])
        band = tree.nodes.new("ShaderNodeMath")
        band.operation = "COMPARE"
        band.label = "Cheeks between the eyes and mouth"
        band.inputs[1].default_value, band.inputs[2].default_value = 0.545, 0.068
        tree.links.new(height.outputs["Y"], band.inputs[0])
        alpha = tree.nodes.new("ShaderNodeMath")
        alpha.operation = "MULTIPLY"
        tree.links.new(freckles.outputs["Alpha"], alpha.inputs[0])
        tree.links.new(band.outputs[0], alpha.inputs[1])
        mix = tree.nodes.new("ShaderNodeMix")
        mix.data_type, mix.label = "RGBA", "Freckle band"
        tree.links.new(alpha.outputs[0], mix.inputs["Factor"])
        tree.links.new(base, mix.inputs[6])  # colour A
        tree.links.new(freckles.outputs["Color"], mix.inputs[7])  # colour B
        tree.links.new(mix.outputs[2], principled.inputs["Base Color"])
    # Flat ink: a highlight turns a black eye grey, so colours much darker than the skin lose the gloss. Read off the
    # final colour, so a keyed expression's eyes get it too.
    principled = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    luminance = tree.nodes.new("ShaderNodeRGBToBW")
    tree.links.new(principled.inputs["Base Color"].links[0].from_socket, luminance.inputs[0])
    skin = sum(w * c for w, c in zip((0.2126, 0.7152, 0.0722), _linear(look["skin"])))
    for name, gloss in (("Specular IOR Level", principled.inputs["Specular IOR Level"].default_value),
                        ("Coat Weight", FINISHES["decal"]["Coat Weight"])):
        mask = tree.nodes.new("ShaderNodeMapRange")
        mask.label = f"Flat ink: {name}"
        for socket, value in zip(mask.inputs[1:5], (0.1 * skin, 0.5 * skin, 0.0, gloss)):
            socket.default_value = value
        tree.links.new(luminance.outputs[0], mask.inputs[0])
        tree.links.new(mask.outputs[0], principled.inputs[name])
    t.paint("head", finish(material, "decal"))


def records(rig):
    """A dressed rig's meshes, required_objects and wardrobe, or {} for an undressed one.

    Read off the tags dress() leaves on the rig's children, so they hold after an append renames the objects."""
    wardrobe, head = {label: [] for label in rig.get("kreelux_outfits", ())}, []
    for obj in rig.children:
        if obj.get("kreelux_outfit") is not None:
            wardrobe.get(obj["kreelux_outfit"], head).append(obj.name)
    return {"meshes": sorted(sum(wardrobe.values(), head)), "required_objects": head, "wardrobe": wardrobe} if head else {}


def dress(rig, look, label, face_dir):
    """Dress a Starter Blocky rig in a look and return its records: meshes, required_objects, wardrobe.

    face_dir holds the unpacked Roblox HD Faces PNGs. A hat switches the hair to its under-hat version. A second
    label adds another outfit with its own torso, arms, legs and hair; the head, its skin and face stay the first's.
    """
    hat = look.get("head")
    wear_hat = HEADWEAR[hat["style"]] if hat else None  # look every style up before changing anything
    hair, top, legs, shoes = (kit[look[key]["style"]] for kit, key in (
        (HAIR, "hair"), (TOPS, "top"), (LEGS, "legs"), (SHOES, "shoes")))
    outfits = list(rig.get("kreelux_outfits", ()))
    if not label or label in outfits:
        raise ValueError(f"{rig.name} needs a new outfit label, not {label!r}")
    if outfits:
        wear(rig, outfits[0])  # measure the stock body parts, which the first outfit wears
    _smooth(rig)
    t = _Tailor(rig, label)
    if outfits:
        t.copy_body()
    skin = t.mat("skin", look["skin"])
    if not outfits:
        _face(t, look, face_dir)
    hair(t, look["hair"], under_hat=bool(hat))
    if hat:
        wear_hat(t, hat)
    top(t, look["top"], skin)
    legs(t, look["legs"])
    shoes(t, look["shoes"])
    for obj in [*t.build(), *(body.obj for body in t.body.values())]:
        obj["kreelux_outfit"] = label
    t.body["head"].obj["kreelux_outfit"] = ""  # every outfit's
    rig["kreelux_outfits"] = [*outfits, label]
    wear(rig, (outfits or [label])[0])
    return records(rig)


def wear(rig, label, frame=None):
    """Show one of the rig's outfits and hide the rest, keyed at frame if one is given; until the first key, the
    outfit showing now stays on."""
    wardrobe = records(rig).get("wardrobe", {})
    if label not in wardrobe:
        raise ValueError(f"{rig.name} has no outfit {label!r}: {sorted(wardrobe)}")
    for outfit, names in wardrobe.items():
        for obj in (bpy.data.objects[name] for name in names):
            first = frame is not None and not (obj.animation_data and obj.animation_data.action)
            for hide in ("hide_render", "hide_viewport"):
                if first:
                    obj.keyframe_insert(hide, frame=min(frame - 1, bpy.context.scene.frame_start))
                setattr(obj, hide, outfit != label)
                if frame is not None:
                    obj.keyframe_insert(hide, frame=frame)

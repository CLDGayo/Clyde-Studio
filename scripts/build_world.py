"""Ray-traced water, clear ice, and the view from beneath either.

Import (inside Blender, after configure_scene so only the sun casts shadows):
    from build_world import clear_surface, ray_trace_water, underwater_view, water_material, water_surface
    surface = water_surface(scene, size=3000, beneath=[seabed, *posts], ripple=0.25)   # sea, lake, river, pond, pool
    surface = clear_surface(scene, size=400, beneath=[roof, bell], frost=0.0)          # ice or glass: not ray traced
    parts = underwater_view(scene, surface)     # optional: what a camera under the surface needs
Check: blender -t 2 -b --factory-startup --python-exit-code 1 --python tests/test_world_builders.py -- [--out DIR]

Volumes are off in Fast EEVEE, so every fog here is a surface-shader term: a "Kreelux Depth Tint" node group
mixes each beneath material toward fog_color by the length of the view ray inside the water (works from above and
from below). Water is ray traced, in every look. On ice, reflections of scene geometry come from an EEVEE planar
light probe fitted to the surface; water needs none (near things would leave its reflections, and far_detail's
hiding of what is out of view would stop).
"""

import math
import random

import bpy
from mathutils import Vector

FOG_COLOR = (0.005, 0.07, 0.085)  # deep teal, linear
FOG_DEPTH = 6.0                 # metres of water that fog an object by 63%
# Reference measure: the mirror holds 0.94 / 0.57 / 0.24 of the mirrored sky at 3 / 20 / 40% of frame height
# below the horizon (eye-level frame). Keys are (share of frame height below the horizon, ramp value); the values
# (0.94 / 0.56 / 0.23) are tuned so the rendered ratios land on that reference. They become cos(incidence) keys for
# the scene camera's lens and aspect when clear_surface runs. The two MIRROR_STEEP keys are steep views.
MIRROR_FRAMES = ((0.0, 1.0), (0.03, 0.94), (0.2, 0.56), (0.4, 0.23))
MIRROR_STEEP = ((0.7, 0.05), (1.0, 0.02))   # (cos incidence, reflection)
# EEVEE shades a glossy reflection per-pixel noisily whenever the same material's Transparent weight is below 1
# (Mix or Add alike): 4 samples leave grain (4 vs 64 sample luma error 0.02 on the crowd reflection). So the surface
# is two stacked quads in one mesh: a shade quad (slot 0, drawn first) that dims what lies behind by (1 - mirror) and
# carries the frost and the detail (scratches, bubbles, specks), and the mirror quad (slot 1) that adds the reflection,
# scaled by (1 - frost)(1 - detail), over a fully clear Transparent. Roughness stays 0. Blended over each other they
# give (1 - d)[(1 - f)(behind (1 - r) + r reflection) + f frost] + d detail, linear in f and d (measured). The old
# single material was not: EEVEE weighs Glossy against Diffuse there non-linearly (reflection kept 0.77 at cover 0.375,
# 0.13 at cover 0.75, not 0.625 / 0.25), so FROST_MAX was refitted to keep frost=1 at saturation 0.15.
SHADE_GAP = 0.003       # metres the shade quad sits below the mirror quad
FROST_MAX = 0.71        # share of the beneath view that frost=1 covers; saturation 0.14 vs ~0.9 clear in the reference
FROST_WHITE = (0.12, 0.123, 0.13)  # linear and dim on purpose: a sun-lit white clips in AgX and hides what lies beneath
SNELL_DEG = 48.6        # half-angle of the window overhead, water
WINDOW_VEIL = 0.65      # how much pale veil washes the window: sky saturation falls to <= 0.3
SHAFT_TILT_DEG = 17.5   # reference shafts lean 15-20 degrees
CELL_FRAC = 0.065       # underside cells, share of frame width (reference 5-8%)
DEPTH = 12.0            # underwater floor depth in metres
SPECK_BOX = 30.0        # specks and bubbles drift inside a box this wide, below the surface (ponytail: fixed on the centre)
TINT_GROUP = "Kreelux Depth Tint"
UNDERSIDE = "Kreelux Underside Mix"
WATER_GROUP = "Kreelux Water"
WATER_TAG = "kreelux_water"  # on a material: fast_eevee_scene keeps ray tracing on where it shows
WATER_IOR = 1.333
WATER_ROUGH = 0.08      # what the ripples too far off to see add to the roughness, at full ripple
# Ripples at full strength: size and height in metres, speed, and the distance (m) at which they begin to fade.
WAVES = {"Ripples": (0.5, 0.15, 0.8, 15), "Swell": (3.0, 1.2, 0.5, 80)}


def node(tree, kind, label, **inputs):
    made = tree.nodes.new(kind)
    made.name = made.label = label
    for key, value in inputs.items():
        made.inputs[key.replace("_", " ")].default_value = value
    return made


def fit_ramp(made, points):
    """Make a colour ramp pass through (position, grey) points, first at 0 and last at 1; safe to repeat."""
    elements = made.color_ramp.elements
    while len(elements) > 1:
        elements.remove(elements[-1])
    elements[0].position, elements[0].color = points[0][0], (points[0][1],) * 3 + (1,)
    for position, value in points[1:]:
        elements.new(position).color = (value, value, value, 1)


def ramp(tree, label, points):
    made = node(tree, "ShaderNodeValToRGB", label)
    fit_ramp(made, points)
    return made


def math_node(tree, label, op, a=None, b=None, clamp=False):
    made = node(tree, "ShaderNodeMath", label)
    made.operation, made.use_clamp = op, clamp
    for index, value in enumerate((a, b)):
        if isinstance(value, (int, float)):
            made.inputs[index].default_value = value
        elif value is not None:
            tree.links.new(value, made.inputs[index])
    return made.outputs[0]


def _owned(name):
    """An object this module made earlier, or None; refuses a same-named foreign object."""
    existing = bpy.data.objects.get(name)
    if existing is not None and not existing.get("kreelux_world"):
        raise ValueError(f"{name!r} already exists and was not built by build_world")
    return existing


def _object(scene, name, data):
    obj = _owned(name) or bpy.data.objects.new(name, data)
    obj["kreelux_world"] = True
    if obj.name not in scene.objects:
        scene.collection.objects.link(obj)
    return obj


def _mesh(name, verts, faces):
    mesh = bpy.data.meshes.get(name) or bpy.data.meshes.new(name)
    mesh.clear_geometry()
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    return mesh


def _check_seed(seed):
    if type(seed) is not int:
        raise ValueError(f"seed must be a whole number, not {seed!r}")


def _check_colour(colour, what):
    if len(colour) != 3 or not all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in colour):
        raise ValueError(f"{what} must be three linear colour values from 0 to 1, not {colour!r}")


# --- depth tint: one shared node group, inserted before every material output ---------------------------------

def _tint_group():
    group = bpy.data.node_groups.get(TINT_GROUP)
    if group is not None:
        return group
    group = bpy.data.node_groups.new(TINT_GROUP, "ShaderNodeTree")
    for name, kind in (("Shader", "NodeSocketShader"), ("Fog Color", "NodeSocketColor"),
                       ("Fog Depth", "NodeSocketFloat"), ("Surface Z", "NodeSocketFloat")):
        group.interface.new_socket(name, in_out="INPUT", socket_type=kind)
    group.interface.new_socket("Shader", in_out="OUTPUT", socket_type="NodeSocketShader")
    group.interface.items_tree["Fog Depth"].default_value = FOG_DEPTH
    group.interface.items_tree["Fog Color"].default_value = (*FOG_COLOR, 1)
    box = node(group, "NodeGroupInput", "In")
    out = node(group, "NodeGroupOutput", "Out")
    geo = node(group, "ShaderNodeNewGeometry", "Geometry")
    view = node(group, "ShaderNodeCameraData", "Camera")
    xyz = node(group, "ShaderNodeSeparateXYZ", "Position Z")
    inc = node(group, "ShaderNodeSeparateXYZ", "Incoming Z")
    group.links.new(geo.outputs["Position"], xyz.inputs[0])
    group.links.new(geo.outputs["Incoming"], inc.inputs[0])
    pz, z0, dist = xyz.outputs["Z"], box.outputs["Surface Z"], view.outputs["View Distance"]
    cz = math_node(group, "Camera Z", "ADD", pz, math_node(group, "Incoming reach", "MULTIPLY", inc.outputs["Z"], dist))
    below_p = math_node(group, "Depth of point", "MAXIMUM", math_node(group, "z0-pz", "SUBTRACT", z0, pz), 0)
    below_c = math_node(group, "Depth of camera", "MAXIMUM", math_node(group, "z0-cz", "SUBTRACT", z0, cz), 0)
    # Share of the view ray that lies under z0: |dP - dC| / |Pz - Cz|, or 1 when both ends are under.
    run = math_node(group, "Rise", "MAXIMUM", math_node(group, "abs rise", "ABSOLUTE", math_node(group, "pz-cz", "SUBTRACT", pz, cz)), 1e-4)
    ratio = math_node(group, "Ray share", "DIVIDE", math_node(group, "abs d", "ABSOLUTE", math_node(group, "dP-dC", "SUBTRACT", below_p, below_c)), run, clamp=True)
    both = math_node(group, "Both under", "MINIMUM", math_node(group, "sign p", "SIGN", below_p), math_node(group, "sign c", "SIGN", below_c))
    path = math_node(group, "Water path", "MULTIPLY", math_node(group, "Share", "MAXIMUM", ratio, both), dist)
    # Beer-Lambert: fraction of the beneath colour lost = 1 - exp(-path / fog depth)
    fog = math_node(group, "Fog", "SUBTRACT", 1.0, math_node(group, "Transmit", "POWER", math.e, math_node(
        group, "-path/depth", "MULTIPLY", math_node(group, "path/depth", "DIVIDE", path, box.outputs["Fog Depth"]), -1.0)), clamp=True)
    emit = node(group, "ShaderNodeEmission", "Fog Emission")
    group.links.new(box.outputs["Fog Color"], emit.inputs["Color"])
    mix = node(group, "ShaderNodeMixShader", "Tint")
    group.links.new(fog, mix.inputs[0])
    group.links.new(box.outputs["Shader"], mix.inputs[1])
    group.links.new(emit.outputs[0], mix.inputs[2])
    group.links.new(mix.outputs[0], out.inputs["Shader"])
    return group


def _insert_tint(material, fog_color, fog_depth, z):
    """Put the tint group before every material output of the material; update values if already there."""
    tree, group = material.node_tree, _tint_group()
    for output in [n for n in tree.nodes if n.type == "OUTPUT_MATERIAL"]:
        source = output.inputs["Surface"]
        if not source.is_linked:
            raise ValueError(f"Material {material.name!r} has no surface shader to tint")
        if source.links[0].from_node.type == "GROUP" and source.links[0].from_node.node_tree == group:
            tint = source.links[0].from_node
        else:
            tint = tree.nodes.new("ShaderNodeGroup")
            tint.node_tree, tint.label = group, "Kreelux Depth Tint"
            tree.links.new(source.links[0].from_socket, tint.inputs["Shader"])
            tree.links.new(tint.outputs["Shader"], source)
        tint.inputs["Fog Color"].default_value = (*fog_color, 1)
        tint.inputs["Fog Depth"].default_value = fog_depth
        tint.inputs["Surface Z"].default_value = z


def _tinted_copy(material):
    """A copy of a shared material, made once, so the tint never reaches objects above the surface."""
    if material.get("kreelux_tinted"):
        return material
    copy = bpy.data.materials.get(f"{material.name} (beneath)") or material.copy()
    copy.name, copy["kreelux_tinted"], copy["kreelux_original"] = f"{material.name} (beneath)", True, material
    return copy


def _restore_dropped(names, keep):
    """Objects that were beneath on an earlier call and are not now get their untinted materials back."""
    for name in names:
        obj = bpy.data.objects.get(name)
        if obj is not None and obj not in list(keep):
            for slot in obj.material_slots:
                slot.material = slot.material.get("kreelux_original") or slot.material


def _check_beneath(objects):
    for obj in objects:
        if not isinstance(obj, bpy.types.Object) or not obj.material_slots:
            raise ValueError(f"beneath items must be objects with materials, not {obj!r}")
        if any(slot.material is None for slot in obj.material_slots):
            raise ValueError(f"{obj.name} has an empty material slot; give it a material to tint")


def _tint_beneath(objects, fog_color, fog_depth, z):
    for obj in objects:
        for slot in obj.material_slots:
            tinted = _tinted_copy(slot.material)
            slot.link = "OBJECT"  # a mesh shared with objects above the surface keeps its own material
            slot.material = tinted
            _insert_tint(slot.material, fog_color, fog_depth, z)
        # ponytail: materials assigned by Geometry Nodes (Set Material) are not tinted; give those objects slots.


# --- the surface ----------------------------------------------------------------------------------------------

def _detail(tree, source, seed):
    """Scratches, bubbles and specks as one 0..1 mask over the Object coordinates (metres)."""
    shift = node(tree, "ShaderNodeMapping", "Kreelux Seed", Location=(seed * 13.7, seed * 7.3, 0))
    tree.links.new(source, shift.inputs[0])
    masks = []
    wide = node(tree, "ShaderNodeTexNoise", "Scratch patches", Scale=0.12)  # scratches cover scattered patches only
    tree.links.new(shift.outputs[0], wide.inputs["Vector"])
    patches = math_node(tree, "Scratch patch mask", "GREATER_THAN", wide.outputs["Fac"], 0.6)
    for index, (angle, stretch) in enumerate(((0.3, 0.03), (1.9, 0.03))):
        flat = node(tree, "ShaderNodeMapping", f"Scratch {index} Axes", Rotation=(0, 0, angle), Scale=(stretch * 6, 3.0, 1))
        tree.links.new(shift.outputs[0], flat.inputs[0])
        noise = node(tree, "ShaderNodeTexNoise", f"Scratch {index}", Scale=1.0, Detail=1.0)
        tree.links.new(flat.outputs[0], noise.inputs["Vector"])
        line = math_node(tree, f"Scratch {index} line", "ABSOLUTE", math_node(tree, f"Scratch {index} centre", "SUBTRACT", noise.outputs["Fac"], 0.5))
        thin = math_node(tree, f"Scratch {index} thin", "LESS_THAN", line, 0.004)
        masks.append(math_node(tree, f"Scratch {index} mask", "MULTIPLY", math_node(tree, f"Scratch {index} sparse", "MULTIPLY", thin, patches), 0.6))
    for label, scale, keep, radius, gain in (("Bubbles", 0.5, 0.2, 0.07, 0.7), ("Specks", 6.0, 0.12, 0.10, 0.5)):
        cells = node(tree, "ShaderNodeTexVoronoi", label, Scale=scale)
        cells.voronoi_dimensions = "2D"
        tree.links.new(shift.outputs[0], cells.inputs["Vector"])
        pick = node(tree, "ShaderNodeSeparateColor", f"{label} pick")
        tree.links.new(cells.outputs["Color"], pick.inputs[0])
        inside = math_node(tree, f"{label} disc", "LESS_THAN", cells.outputs["Distance"], radius)
        dots = math_node(tree, f"{label} sparse", "MULTIPLY", inside, math_node(tree, f"{label} keep", "LESS_THAN", pick.outputs["Red"], keep))
        masks.append(math_node(tree, f"{label} mask", "MULTIPLY", dots, gain))
    mask = masks[0]
    for index, other in enumerate(masks[1:]):
        mask = math_node(tree, f"Detail {index}", "MAXIMUM", mask, other)
    return mask


def _cover(tree, lift=0.0):
    """Frost share f and detail share d, built alike in both materials so the two quads always agree.

    lift: the shade quad reads the detail where its view ray meets the mirror quad, lift metres up, so a speck seen
    at a grazing angle (3 mm down is 9 cm along the ice at 2 degrees) lands on the same pixel in both quads.
    ponytail: Object coordinates against world Incoming, so it assumes the surface is not rotated or scaled.
    """
    frost = node(tree, "ShaderNodeValue", "Kreelux Frost")
    coords = node(tree, "ShaderNodeTexCoord", "Coords").outputs["Object"]
    if lift:
        toward = node(tree, "ShaderNodeNewGeometry", "Lift Geometry").outputs["Incoming"]
        split = node(tree, "ShaderNodeSeparateXYZ", "Lift Incoming Z")
        tree.links.new(toward, split.inputs[0])
        step = node(tree, "ShaderNodeVectorMath", "Lift step")
        step.operation = "SCALE"
        tree.links.new(toward, step.inputs[0])
        tree.links.new(math_node(tree, "Lift reach", "DIVIDE", lift, split.outputs["Z"]), step.inputs["Scale"])
        lifted = node(tree, "ShaderNodeVectorMath", "Lifted coords")
        lifted.operation = "ADD"
        tree.links.new(coords, lifted.inputs[0])
        tree.links.new(step.outputs[0], lifted.inputs[1])
        coords = lifted.outputs[0]
    detail = _detail(tree, coords, 0)
    return math_node(tree, "Frost cover", "MULTIPLY", frost.outputs[0], FROST_MAX), detail


def _falloff(tree):
    """The mirror falloff ramp on |incoming z|; its real keys come from the camera in clear_surface."""
    split = node(tree, "ShaderNodeSeparateXYZ", "Incoming Z")
    tree.links.new(node(tree, "ShaderNodeNewGeometry", "Geometry").outputs["Incoming"], split.inputs[0])
    reflect = ramp(tree, "Mirror falloff", ((0, 1), (1, 0)))
    tree.links.new(math_node(tree, "Facing", "ABSOLUTE", split.outputs["Z"]), reflect.inputs[0])
    return reflect


def _new_material(name, culled):
    mat = bpy.data.materials.new(name)
    mat.surface_render_method = "BLENDED"  # real transparency; dithered would be noisy at 4 samples
    mat.use_backface_culling = culled
    mat.node_tree.nodes.clear()
    return mat, mat.node_tree, node(mat.node_tree, "ShaderNodeOutputMaterial", "Output")


def _surface_material(name):
    """The mirror quad: Add(Transparent at weight 1, Glossy coloured by falloff x (1 - frost)(1 - detail))."""
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat, tree, out = _new_material(name, False)
    link = tree.links.new
    cover, detail = _cover(tree)
    keep = math_node(tree, "Mirror keep", "MULTIPLY", math_node(tree, "Unfrosted", "SUBTRACT", 1.0, cover),
                     math_node(tree, "Undetailed", "SUBTRACT", 1.0, detail))
    strength = node(tree, "ShaderNodeVectorMath", "Mirror strength")
    strength.operation = "SCALE"
    link(_falloff(tree).outputs["Color"], strength.inputs[0])
    link(keep, strength.inputs["Scale"])
    mirror = node(tree, "ShaderNodeBsdfGlossy", "Mirror", Roughness=0.0)
    link(strength.outputs[0], mirror.inputs["Color"])
    base = node(tree, "ShaderNodeAddShader", "Mirror add")
    link(node(tree, "ShaderNodeBsdfTransparent", "See through").outputs[0], base.inputs[0])
    link(mirror.outputs[0], base.inputs[1])
    link(base.outputs[0], out.inputs["Surface"])
    return mat


def _shade_material(name):
    """The shade quad: dims what lies behind by (1 - mirror falloff), then frost and detail over it.

    Camera above only, so culled from below. Diffuse next to a Transparent below 1 is not grainy; only Glossy is.
    """
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat, tree, out = _new_material(name, True)
    link = tree.links.new
    cover, detail = _cover(tree, SHADE_GAP)
    dim = node(tree, "ShaderNodeInvert", "Dim")
    link(_falloff(tree).outputs["Color"], dim.inputs["Color"])
    clear = node(tree, "ShaderNodeBsdfTransparent", "Dim behind")
    link(dim.outputs[0], clear.inputs["Color"])
    white = node(tree, "ShaderNodeBsdfDiffuse", "Frost white", Color=(*FROST_WHITE, 1))
    frosted = node(tree, "ShaderNodeMixShader", "Frost mix")
    link(cover, frosted.inputs[0])
    link(clear.outputs[0], frosted.inputs[1])
    link(white.outputs[0], frosted.inputs[2])
    chalk = node(tree, "ShaderNodeBsdfDiffuse", "Detail white", Color=(0.92, 0.95, 1.0, 1))  # scratches stay bright under any frost
    top = node(tree, "ShaderNodeMixShader", "Detail mix")
    link(detail, top.inputs[0])
    link(frosted.outputs[0], top.inputs[1])
    link(chalk.outputs[0], top.inputs[2])
    link(top.outputs[0], out.inputs["Surface"])
    return mat


def _abyss(name, size, floor):
    """An open tub under the surface: a floor and four walls, so no view below the surface shows the void."""
    h = size / 2
    corners = [(-h, -h), (h, -h), (h, h), (-h, h)]
    verts = [(x, y, -floor) for x, y in corners] + [(x, y, 0) for x, y in corners]
    faces = [(0, 1, 2, 3)] + [(i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4)]
    return _mesh(name, verts, faces)


def _floor_material(name, fog_color):
    """Fog-coloured emission through the depth tint; underwater_view adds caustics to it."""
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
        tree = mat.node_tree
        tree.nodes.clear()
        out, emit = node(tree, "ShaderNodeOutputMaterial", "Output"), node(tree, "ShaderNodeEmission", "Floor")
        tree.links.new(emit.outputs[0], out.inputs["Surface"])
    mat.node_tree.nodes["Floor"].inputs["Color"].default_value = (*fog_color, 1)
    return mat


def _mirror_keys(scene):
    """Ramp keys in cos(incidence) for a camera at eye level: a frame share f below the horizon looks down atan(f * k)."""
    k = 36 / 35  # 3:4 frame at 35 mm, the reference look, when the scene has no camera
    if scene.camera is not None:
        corners = scene.camera.data.view_frame(scene=scene)
        k = (max(c.y for c in corners) - min(c.y for c in corners)) / abs(corners[0].z)
    # ponytail: a very wide lens would push the 40% key past the steep keys; it is capped so the ramp stays rising.
    return [(min(math.sin(math.atan(f * k)), 0.68), value) for f, value in MIRROR_FRAMES] + list(MIRROR_STEEP)


def _check_surface(size, z, color, color_name, depth, depth_name, beneath):
    if not (isinstance(size, (int, float)) and math.isfinite(size) and size > 0):
        raise ValueError(f"size must be a positive number of metres, not {size!r}")
    if not (isinstance(depth, (int, float)) and math.isfinite(depth) and depth > 0):
        raise ValueError(f"{depth_name} must be a positive number of metres, not {depth!r}")
    if not math.isfinite(z):
        raise ValueError(f"z must be a finite height, not {z!r}")
    _check_colour(color, color_name)
    _check_beneath(beneath)


def _fill(scene, surface, size, z, beneath, fog_color, fog_depth):
    """The water under a surface: its fog-coloured tub, and the tint on what lies beneath."""
    name = surface.name
    floor = _object(scene, f"{name} Abyss", _abyss(f"{name} Abyss", size, surface.get("kreelux_floor", 3 * fog_depth)))
    floor.location = (0, 0, z)
    floor.visible_shadow = False
    floor.data.materials.clear()
    floor_mat = _floor_material(f"{name} Abyss", fog_color)
    floor.data.materials.append(floor_mat)
    _insert_tint(floor_mat, fog_color, fog_depth, z)
    _restore_dropped(surface.get("kreelux_beneath", ()), beneath)
    _tint_beneath(beneath, fog_color, fog_depth, z)
    surface["kreelux_beneath"] = sorted({obj.name for obj in beneath})
    surface["kreelux_size"] = size
    surface["kreelux_fog_depth"] = fog_depth
    surface["kreelux_fog_color"] = list(fog_color)
    if "kreelux_floor" in surface:  # underwater_view ran before: its fog-coloured parts follow the new fog_color
        underwater_view(scene, surface, depth=surface["kreelux_floor"], seed=surface["kreelux_seed"])


def clear_surface(scene, *, size, z=0.0, beneath=(), fog_color=FOG_COLOR, fog_depth=FOG_DEPTH, frost=0.0,
                  seed=0, name="Kreelux Clear Surface"):
    """Build or update clear ice (or glass) at height z; returns the surface object. Water is water_surface.

    One mesh covers size x size metres (a shade quad and a mirror quad, two material slots: slot 1 is the mirror, see
    SHADE_GAP; keep that order if you edit slots). It is near-zero roughness: transparent at steep angles, mirror at
    grazing ones, with a planar probe so it reflects scene geometry. frost runs 0 (clear) to 1 (white, never
    opaque). Each object in beneath is tinted toward fog_color by its depth below z; one dropped from beneath on
    a later call gets its own material back. Calling it again updates the same objects, probe, materials and
    tints in place, and refreshes underwater_view's parts if it was built.

    The mirror falloff is the reference's share of the frame below the horizon (0.94 / 0.57 / 0.24 at 3 / 20 / 40%)
    for an eye-level camera; it is fitted to scene.camera's lens and aspect now, so set the camera first and call
    again after changing the lens.
    """
    _check_seed(seed)
    _check_surface(size, z, fog_color, "fog_color", fog_depth, "fog_depth", beneath)
    if not (isinstance(frost, (int, float)) and 0 <= frost <= 1):
        raise ValueError(f"frost must run from 0 (clear) to 1 (white), not {frost!r}")
    _owned(name)  # refuse a foreign object of that name before anything is built
    half = size / 2
    quad = [(-half, -half), (half, -half), (half, half), (-half, half)]
    surface = _object(scene, name, _mesh(name, [(x, y, 0) for x, y in quad] + [(x, y, -SHADE_GAP) for x, y in quad], [(0, 1, 2, 3), (4, 5, 6, 7)]))
    surface.location = (0, 0, z)
    surface.visible_shadow = False  # a see-through sheet must not shade what lies beneath it
    mat = _surface_material(name)
    shade = _shade_material(f"{name} Shade")
    surface.data.materials.clear()
    surface.data.materials.append(shade)  # slot 0 draws first, then the mirror in slot 1
    surface.data.materials.append(mat)
    surface.data.polygons[0].material_index, surface.data.polygons[1].material_index = 1, 0
    for each in (mat, shade):
        each.node_tree.nodes["Kreelux Frost"].outputs[0].default_value = frost
        each.node_tree.nodes["Kreelux Seed"].inputs["Location"].default_value = (seed * 13.7, seed * 7.3, 0)
        fit_ramp(each.node_tree.nodes["Mirror falloff"], _mirror_keys(scene))

    probe_data = bpy.data.lightprobes.get(f"{name} Probe") or bpy.data.lightprobes.new(f"{name} Probe", "PLANE")
    probe = _object(scene, f"{name} Probe", probe_data)
    probe.location, probe.scale = (0, 0, z), (half, half, 1)
    probe_data.influence_distance = 0.5

    _fill(scene, surface, size, z, beneath, fog_color, fog_depth)
    return surface


# --- ray-traced water ------------------------------------------------------------------------------------------

def _water_group():
    """Water from a smooth normal: a traced mirror over a traced view of what lies beneath, by Fresnel."""
    group = bpy.data.node_groups.get(WATER_GROUP)
    if group is not None:
        return group
    group = bpy.data.node_groups.new(WATER_GROUP, "ShaderNodeTree")
    for name, kind in (("Color", "NodeSocketColor"), ("Roughness", "NodeSocketFloat"), ("Normal", "NodeSocketVector")):
        group.interface.new_socket(name, in_out="INPUT", socket_type=kind)
    group.interface.items_tree["Normal"].hide_value = True
    group.interface.items_tree["Color"].default_value = (1, 1, 1, 1)
    group.interface.items_tree["Roughness"].default_value = 0.02
    group.interface.new_socket("Shader", in_out="OUTPUT", socket_type="NodeSocketShader")
    box, out = node(group, "NodeGroupInput", "In"), node(group, "NodeGroupOutput", "Out")
    share = node(group, "ShaderNodeFresnel", "Mirror share", IOR=WATER_IOR)
    under = node(group, "ShaderNodeBsdfRefraction", "Beneath", Roughness=0.0, IOR=WATER_IOR)
    mirror = node(group, "ShaderNodeBsdfGlossy", "Mirror", Color=(1, 1, 1, 1))
    mix = node(group, "ShaderNodeMixShader", "Water")
    link = group.links.new
    place = node(group, "ShaderNodeNewGeometry", "Geometry")
    toward = place.outputs["Incoming"]

    def vector(label, kind, *inputs):
        made = node(group, "ShaderNodeVectorMath", label)
        made.operation = kind
        for socket, value in zip(made.inputs, inputs):
            link(value, socket)
        return made

    # A ripple tipped far from the eye would mirror what lies under the water, where a screen trace finds only bright
    # sky: lift such a reflection until it skims the surface, and tip the ripple back to match.
    away = vector("Away", "SCALE", toward)
    away.inputs["Scale"].default_value = -1
    bounce = vector("Bounce", "REFLECT", away.outputs[0], box.outputs["Normal"]).outputs[0]
    above = vector("Above", "DOT_PRODUCT", bounce, place.outputs["True Normal"]).outputs["Value"]
    lift = vector("Lift", "SCALE", place.outputs["True Normal"])
    link(math_node(group, "Short", "MAXIMUM", math_node(group, "Under", "SUBTRACT", 0.01, above), 0.0), lift.inputs["Scale"])
    skim = vector("Skim", "ADD", bounce, lift.outputs[0]).outputs[0]
    normal = vector("Ripple", "NORMALIZE", vector("Half way", "ADD", toward, skim).outputs[0]).outputs[0]
    for made in (share, mirror):
        link(normal, made.inputs["Normal"])
    # Straight through, not bent: a screen trace cannot see behind things or past the frame, where a bent ray ends, so
    # it would draw bright sky edges round posts and people.
    link(toward, under.inputs["Normal"])
    link(box.outputs["Color"], under.inputs["Color"])
    link(box.outputs["Roughness"], mirror.inputs["Roughness"])
    link(share.outputs[0], mix.inputs[0])
    link(under.outputs[0], mix.inputs[1])
    link(mirror.outputs[0], mix.inputs[2])
    link(mix.outputs[0], out.inputs["Shader"])
    return group


def ray_trace_water(material):
    """Make a hand-built water material ray traced, and tag it so configure_scene keeps ray tracing on in every look.

    See-through water (Principled with Alpha below 1 or Transmission, or Glass) becomes true water with its own colour
    and ripples; opaque water stays opaque and mirrors. Nothing tints the ground under it. Safe to repeat.
    """
    if not material.get(WATER_TAG) and not any(n.type in ("BSDF_PRINCIPLED", "BSDF_GLASS") for n in material.node_tree.nodes):
        raise ValueError(f"{material.name!r} has no Principled or Glass shader to ray trace; use water_material")
    material.surface_render_method = "DITHERED"  # EEVEE never traces BLENDED
    material.use_raytrace_refraction = True
    material[WATER_TAG] = True
    tree, link = material.node_tree, material.node_tree.links.new
    for old in [n for n in tree.nodes if n.type in ("BSDF_PRINCIPLED", "BSDF_GLASS")]:
        glass, rough = old.type == "BSDF_GLASS", old.inputs["Roughness"]
        if not rough.is_linked:
            rough.default_value = min(rough.default_value, 0.1)
        alpha, clear = (None, None) if glass else (old.inputs["Alpha"], old.inputs["Transmission Weight"])
        if not (glass or alpha.is_linked or alpha.default_value < 1 or clear.is_linked or clear.default_value > 0):
            continue
        water = tree.nodes.new("ShaderNodeGroup")
        water.node_tree, water.label = _water_group(), WATER_GROUP
        for source, name in (("Color" if glass else "Base Color", "Color"), ("Roughness",) * 2, ("Normal",) * 2):
            if old.inputs[source].is_linked:
                link(old.inputs[source].links[0].from_socket, water.inputs[name])
            elif source == "Normal":
                link(node(tree, "ShaderNodeNewGeometry", "Water Normal").outputs["Normal"], water.inputs[name])
            else:
                water.inputs[name].default_value = old.inputs[source].default_value
        shader = water.outputs[0]
        if not glass and not clear.is_linked and clear.default_value == 0:  # clear by Alpha alone
            if alpha.is_linked:  # a mask, such as a puddle's edge
                edge = node(tree, "ShaderNodeMixShader", "Water Edge")
                link(alpha.links[0].from_socket, edge.inputs[0])
                link(node(tree, "ShaderNodeBsdfTransparent", "Water Dry").outputs[0], edge.inputs[1])
                link(shader, edge.inputs[2])
                shader = edge.outputs[0]
            else:  # its colour lay over only this much of the bed
                tint = _mix_colour(tree, "Water Tint", (1, 1, 1, 1), water.inputs["Color"].default_value)
                tint.inputs[0].default_value = alpha.default_value
                if water.inputs["Color"].is_linked:
                    link(water.inputs["Color"].links[0].from_socket, tint.inputs[7])
                link(tint.outputs[2], water.inputs["Color"])
        for wire in tuple(old.outputs[0].links):
            link(shader, wire.to_socket)
        tree.nodes.remove(old)
    for out in [n for n in tree.nodes if n.type == "OUTPUT_MATERIAL"]:
        if not out.inputs["Thickness"].is_linked:  # 0: one surface, with no far side for the light to leave by
            link(node(tree, "ShaderNodeValue", "Water Thickness").outputs[0], out.inputs["Thickness"])


def _clock(tree, path, index, speed):
    """Drive a socket with scene seconds x speed: a driver expression, not a handler."""
    driver = tree.driver_add(path, index).driver
    for var_name, prop in (("fps", "render.fps"), ("base", "render.fps_base")):  # read live, so a later fps change holds
        var = driver.variables.new()
        var.name, var.type = var_name, "CONTEXT_PROP"  # the scene drawn: appending a set must not bring its old scene along
        var.targets[0].context_property, var.targets[0].data_path = "ACTIVE_SCENE", prop
    driver.expression = f"frame * base / fps * {speed}"


def water_material(name="Kreelux Water", ripple=0.3):
    """Rippling ray-traced water, for water_surface or a hand-built river, pond or pool; a call sets its ripple.

    Give each body of water its own name. Then run configure_scene again, so that its shadow does not darken the bed.
    """
    if not (isinstance(ripple, (int, float)) and 0 <= ripple <= 1):
        raise ValueError(f"ripple must run from 0 (still) to 1 (choppy), not {ripple!r}")
    mat = bpy.data.materials.get(name)
    if mat is not None and not mat.get(WATER_TAG):
        raise ValueError(f"{name!r} already exists and was not built by build_world")
    if mat is None:
        mat = bpy.data.materials.new(name)
        tree, link = mat.node_tree, mat.node_tree.links.new
        tree.nodes.clear()
        out = node(tree, "ShaderNodeOutputMaterial", "Output")
        shader = node(tree, "ShaderNodeBsdfGlass", "Glass", Color=(1, 1, 1, 1))
        link(shader.outputs[0], out.inputs["Surface"])
        node(tree, "ShaderNodeTexCoord", "Coords")  # for underwater_view
        place = node(tree, "ShaderNodeNewGeometry", "Geometry").outputs["Position"]
        dist = node(tree, "ShaderNodeCameraData", "Water Camera").outputs["View Distance"]
        force = node(tree, "ShaderNodeValue", "Water Ripple").outputs[0]
        normal = None
        for label, (size, height, speed, reach) in WAVES.items():
            stretch = node(tree, "ShaderNodeMapping", f"{label} Axes", Rotation=(0, 0, 6 * size), Scale=(0.6 / size, 1 / size, 1))
            noise = node(tree, "ShaderNodeTexNoise", label, Scale=1.0, Detail=2.0)
            noise.noise_dimensions = "4D"
            link(place, stretch.inputs[0])
            link(stretch.outputs[0], noise.inputs["Vector"])
            _clock(tree, f'nodes["{label}"].inputs[1].default_value', -1, speed)
            bump = node(tree, "ShaderNodeBump", f"{label} Bump")
            fade = math_node(tree, f"{label} Fade", "DIVIDE", reach, math_node(tree, f"{label} Near", "MAXIMUM", dist, reach))
            link(fade, bump.inputs["Strength"])  # too small to see far off, where it would only shimmer
            link(math_node(tree, f"{label} Height", "MULTIPLY", force, height), bump.inputs["Distance"])
            link(noise.outputs[0], bump.inputs["Height"])
            if normal:
                link(normal, bump.inputs["Normal"])
            normal = bump.outputs[0]
        link(normal, shader.inputs["Normal"])
        # What the fade takes from the ripples comes back as blur.
        blur = math_node(tree, "Water Blur", "MULTIPLY", math_node(tree, "Water Far", "SUBTRACT", 1.0, fade), math_node(
            tree, "Water Rough", "MULTIPLY", force, WATER_ROUGH))
        link(math_node(tree, "Water Roughness", "ADD", blur, 0.02), shader.inputs["Roughness"])
        ray_trace_water(mat)
    mat.node_tree.nodes["Water Ripple"].outputs[0].default_value = ripple
    return mat


def water_surface(scene, *, size, z=0.0, beneath=(), color=FOG_COLOR, depth=FOG_DEPTH, ripple=0.3, name="Kreelux Water"):
    """Build or update ray-traced water at height z, size x size metres about the origin; returns its object.

    ripple runs 0 (still) to 1 (choppy) and moves by itself. color is the deep water, linear: match it to the sky, darker
    at dusk. depth is the metres of water that hide a thing by 63%. Put the bed, shore, posts and hulls in beneath:
    only what lies below z is tinted. Where the shore should show, let it rise through the water.
    """
    _check_surface(size, z, color, "color", depth, "depth", beneath)
    _owned(name)
    mat, half = water_material(name, ripple), size / 2
    surface = _object(scene, name, _mesh(name, [(-half, -half, 0), (half, -half, 0), (half, half, 0), (-half, half, 0)],
                                         [(0, 1, 2, 3)]))
    surface.location = (0, 0, z)
    surface.visible_shadow = False  # it must not shade what lies beneath
    surface.data.materials.clear()
    surface.data.materials.append(mat)
    _fill(scene, surface, size, z, beneath, color, depth)
    return surface


# --- the view from beneath ------------------------------------------------------------------------------------

def _mix_colour(tree, label, a, b):
    mix = node(tree, "ShaderNodeMix", label)
    mix.data_type = "RGBA"
    mix.inputs[6].default_value, mix.inputs[7].default_value = a, b
    return mix  # inputs: 0 factor, 6 A, 7 B; output 2


def _cell_metres(scene, z, depth):
    """Underside cell size: CELL_FRAC of the frame width at 1.5x the camera's height under the surface."""
    camera = scene.camera
    bpy.context.view_layer.update()  # a camera moved in this script has no world matrix yet
    if camera is None:  # ponytail: without a camera, size the cells for a viewer half way down
        return CELL_FRAC * depth
    corners = camera.data.view_frame(scene=scene)
    width = (max(c.x for c in corners) - min(c.x for c in corners)) / abs(corners[0].z)
    return CELL_FRAC * width * max(1.5 * abs(camera.matrix_world.translation.z - z), 1.0)


def _underside(mat, cell_m):
    """Backfacing branch of the surface material: Snell's window, total reflection outside it, cells."""
    tree, link = mat.node_tree, mat.node_tree.links
    out = tree.nodes["Output"]
    mix = tree.nodes.get(UNDERSIDE)
    if mix is None:
        above = out.inputs["Surface"].links[0].from_socket
        mix = node(tree, "ShaderNodeMixShader", UNDERSIDE)
        # Camera rays only: the planar probe looks at the surface from below, and must not see the opaque underside.
        back = math_node(tree, "Underside is back", "MULTIPLY", node(tree, "ShaderNodeNewGeometry", "Underside Backfacing").outputs["Backfacing"],
                         node(tree, "ShaderNodeLightPath", "Underside Light path").outputs["Is Camera Ray"])
        link.new(back, mix.inputs[0])
        link.new(above, mix.inputs[1])
        link.new(mix.outputs[0], out.inputs["Surface"])
    for old in [n for n in tree.nodes if n.label.startswith("Under ")]:
        tree.nodes.remove(old)
    split = node(tree, "ShaderNodeSeparateXYZ", "Under Incoming")
    link.new(tree.nodes["Geometry"].outputs["Incoming"], split.inputs[0])
    edge = math.cos(math.radians(SNELL_DEG))
    window = node(tree, "ShaderNodeMapRange", "Under Window", From_Min=edge - 0.03, From_Max=edge + 0.03)
    link.new(math_node(tree, "Under facing", "ABSOLUTE", split.outputs["Z"]), window.inputs["Value"])
    # Inside the window: the sky and everything above show through, washed pale so saturation drops.
    # ponytail: no refraction, so the window shows the world undistorted; add a refracted lookup if a shot needs the fisheye.
    veil = node(tree, "ShaderNodeEmission", "Under Veil", Color=(0.80, 0.95, 1.0, 1), Strength=1.2)
    wash = node(tree, "ShaderNodeMixShader", "Under Washed sky", Fac=WINDOW_VEIL)
    water = next((n for n in tree.nodes if n.type == "GROUP" and n.node_tree.name == WATER_GROUP), None)
    link.new((water or node(tree, "ShaderNodeBsdfTransparent", "Under Sky")).outputs[0], wash.inputs[1])
    link.new(veil.outputs[0], wash.inputs[2])
    # Outside it: total reflection of the water, shown as teal cells (ponytail: not a true mirror of the beneath objects).
    cells = node(tree, "ShaderNodeTexVoronoi", "Under Cells", Scale=1.0 / cell_m)
    cells.voronoi_dimensions, cells.feature = "2D", "DISTANCE_TO_EDGE"
    link.new(tree.nodes["Coords"].outputs["Object"], cells.inputs["Vector"])
    shade = node(tree, "ShaderNodeMapRange", "Under Cell shade", From_Max=0.12, To_Min=0.25, To_Max=1.0)
    link.new(cells.outputs["Distance"], shade.inputs["Value"])
    tint = _mix_colour(tree, "Under Cell tint", (0.03, 0.38, 0.46, 1), (1, 1, 1, 1))
    tint.blend_type = "MULTIPLY"
    tint.inputs[0].default_value = 1.0
    link.new(shade.outputs[0], tint.inputs[7])
    total = node(tree, "ShaderNodeEmission", "Under Total reflection", Strength=0.17)
    link.new(tint.outputs[2], total.inputs["Color"])
    both = node(tree, "ShaderNodeMixShader", "Under Window mix")
    link.new(window.outputs[0], both.inputs[0])
    link.new(total.outputs[0], both.inputs[1])
    link.new(wash.outputs[0], both.inputs[2])
    link.new(both.outputs[0], mix.inputs[2])


def _caustic_floor(mat, fog_color):
    """Two animated Voronoi edge layers on the floor emission. Time is a driver expression, not a handler."""
    tree, link = mat.node_tree, mat.node_tree.links
    if tree.animation_data:
        tree.animation_data_clear()
    for old in [n for n in tree.nodes if n.label.startswith("Caustic")]:
        tree.nodes.remove(old)
    coords = node(tree, "ShaderNodeTexCoord", "Caustic Coords")
    layers = []
    for index, (scale, speed) in enumerate(((0.9, 0.35), (1.4, -0.5))):
        drift = node(tree, "ShaderNodeMapping", f"Caustic Drift {index}")
        link.new(coords.outputs["Object"], drift.inputs[0])
        _clock(tree, f'nodes["{drift.name}"].inputs[1].default_value', 2, speed)
        cells = node(tree, "ShaderNodeTexVoronoi", f"Caustic Cells {index}", Scale=scale)
        cells.voronoi_dimensions, cells.feature = "3D", "DISTANCE_TO_EDGE"
        link.new(drift.outputs[0], cells.inputs["Vector"])
        layers.append(math_node(tree, f"Caustic Line {index}", "SUBTRACT", 1.0, math_node(
            tree, f"Caustic Width {index}", "DIVIDE", cells.outputs["Distance"], 0.05), clamp=True))
    bright = math_node(tree, "Caustic Sum", "MULTIPLY", math_node(tree, "Caustic Add", "ADD", *layers), 1.5, clamp=True)
    colour = _mix_colour(tree, "Caustic Colour", (*fog_color, 1), (0.35, 0.95, 0.95, 1))
    link.new(bright, colour.inputs[0])
    link.new(colour.outputs[2], tree.nodes["Floor"].inputs["Color"])
    tree.nodes["Floor"].inputs["Strength"].default_value = 3.0


def _shaft_material():  # shared by every surface: each card reads its own surface height from Object Info
    mat = bpy.data.materials.get("Kreelux Shaft")
    if mat is not None:
        return mat
    mat = bpy.data.materials.new("Kreelux Shaft")
    mat.surface_render_method, mat.use_backface_culling = "BLENDED", False
    tree, link = mat.node_tree, mat.node_tree.links
    tree.nodes.clear()
    out = node(tree, "ShaderNodeOutputMaterial", "Output")
    split = node(tree, "ShaderNodeSeparateXYZ", "UV split")
    link.new(node(tree, "ShaderNodeTexCoord", "UV").outputs["UV"], split.inputs[0])
    off = math_node(tree, "Off centre", "ABSOLUTE", math_node(
        tree, "u-.5", "SUBTRACT", math_node(tree, "u*2", "MULTIPLY", split.outputs["X"], 2.0), 1.0))
    across = math_node(tree, "Across", "SUBTRACT", 1.0, math_node(tree, "Edge", "POWER", off, 2.0), clamp=True)
    fade = math_node(tree, "Depth fade", "POWER", split.outputs["Y"], 1.6)  # v: 1 at the surface, 0 at the tip
    soft_top = math_node(tree, "Soft top", "MULTIPLY", math_node(tree, "1-v", "SUBTRACT", 1.0, split.outputs["Y"]), 20.0, clamp=True)
    # Shafts show only to a camera under the surface: its height is Position + Incoming * View Distance.
    geo, dist = node(tree, "ShaderNodeNewGeometry", "Shaft Geometry"), node(tree, "ShaderNodeCameraData", "Shaft Camera")
    point, toward = node(tree, "ShaderNodeSeparateXYZ", "Shaft Position"), node(tree, "ShaderNodeSeparateXYZ", "Shaft Incoming")
    link.new(geo.outputs["Position"], point.inputs[0])
    link.new(geo.outputs["Incoming"], toward.inputs[0])
    cam_z = math_node(tree, "Shaft Camera Z", "ADD", point.outputs["Z"], math_node(
        tree, "Shaft reach", "MULTIPLY", toward.outputs["Z"], dist.outputs["View Distance"]))
    origin = node(tree, "ShaderNodeSeparateXYZ", "Shaft Origin")  # the cards' origin sits at the surface height
    link.new(node(tree, "ShaderNodeObjectInfo", "Shaft Surface").outputs["Location"], origin.inputs[0])
    under = math_node(tree, "Camera under", "GREATER_THAN", math_node(tree, "Surface above camera", "SUBTRACT", origin.outputs["Z"], cam_z), 0.0)
    emit = node(tree, "ShaderNodeEmission", "Shaft", Color=(0.45, 0.95, 0.95, 1))
    profile = math_node(tree, "Shaft profile", "MULTIPLY", across, fade)
    shown = math_node(tree, "Shaft shown", "MULTIPLY", soft_top, under)
    link.new(math_node(tree, "Shaft strength", "MULTIPLY", math_node(tree, "Shaft visible", "MULTIPLY", profile, shown), 0.35),
             emit.inputs["Strength"])
    add = node(tree, "ShaderNodeAddShader", "Shaft add")
    link.new(node(tree, "ShaderNodeBsdfTransparent", "Shaft clear").outputs[0], add.inputs[0])
    link.new(emit.outputs[0], add.inputs[1])
    link.new(add.outputs[0], out.inputs["Surface"])
    return mat


def _shaft_names(surface):
    return [f"{surface.name} Shaft {i:02}" for i in range(1, 15)]  # 7 shafts, two crossed cards each


def _shafts(scene, names, z, depth, seed, spread):
    """Seven crossed-card shafts leaning SHAFT_TILT_DEG from vertical, bright at the surface, gone at the floor."""
    rng = random.Random(seed)
    azimuth = rng.uniform(0, math.tau)
    lean = Vector((math.cos(azimuth), math.sin(azimuth), 0)) * depth * math.tan(math.radians(SHAFT_TILT_DEG))
    cards = []
    for index in range(7):
        top = Vector((rng.uniform(-spread, spread), rng.uniform(-spread, spread), 0))
        width = rng.uniform(0.9, 1.8)
        for cross in range(2):  # two crossed cards per shaft are never edge-on
            angle = azimuth + math.pi / 2 * cross
            side = Vector((math.cos(angle), math.sin(angle), 0)) * width / 2
            foot = top + lean + Vector((0, 0, -depth))
            verts = [top - side, top + side, foot + side, foot - side]
            name = names[index * 2 + cross]
            obj = _object(scene, name, _mesh(name, verts, [(0, 1, 2, 3)]))
            obj.location = (0, 0, z)
            obj.visible_shadow = False
            layer = obj.data.uv_layers.get("Shaft UV") or obj.data.uv_layers.new(name="Shaft UV")
            for loop, uv in zip(layer.data, ((0, 1), (1, 1), (1, 0), (0, 0))):
                loop.uv = uv
            obj.data.materials.clear()
            obj.data.materials.append(_shaft_material())
            cards.append(obj)
    return cards


def _drift_group():
    """Points in a box that drift by Scene Time and wrap round: specks and bubbles share it."""
    group = bpy.data.node_groups.get("Kreelux Drift")
    if group is not None:
        return group
    group = bpy.data.node_groups.new("Kreelux Drift", "GeometryNodeTree")
    group.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    group.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    for name, kind in (("Count", "NodeSocketInt"), ("Box", "NodeSocketVector"), ("Velocity", "NodeSocketVector"),
                       ("Size", "NodeSocketFloat"), ("Seed", "NodeSocketInt"), ("Material", "NodeSocketMaterial")):
        group.interface.new_socket(name, in_out="INPUT", socket_type=kind)
    box, out = node(group, "NodeGroupInput", "In"), node(group, "NodeGroupOutput", "Out")
    place = node(group, "FunctionNodeRandomValue", "Start")
    place.data_type = "FLOAT_VECTOR"
    place.inputs["Max"].default_value = (1, 1, 1)
    group.links.new(box.outputs["Seed"], place.inputs["Seed"])
    start = node(group, "ShaderNodeVectorMath", "Start in box")
    start.operation = "MULTIPLY"
    group.links.new(place.outputs[0], start.inputs[0])
    group.links.new(box.outputs["Box"], start.inputs[1])
    moved = node(group, "ShaderNodeVectorMath", "Drifted")
    moved.operation = "SCALE"
    group.links.new(box.outputs["Velocity"], moved.inputs[0])
    group.links.new(node(group, "GeometryNodeInputSceneTime", "Time").outputs["Seconds"], moved.inputs["Scale"])
    total = node(group, "ShaderNodeVectorMath", "Start plus drift")
    total.operation = "ADD"
    group.links.new(start.outputs[0], total.inputs[0])
    group.links.new(moved.outputs[0], total.inputs[1])
    wrap = node(group, "ShaderNodeVectorMath", "Wrap in box")
    wrap.operation = "WRAP"
    group.links.new(total.outputs[0], wrap.inputs[0])
    group.links.new(box.outputs["Box"], wrap.inputs[1])
    centre = node(group, "ShaderNodeVectorMath", "Centre box")
    centre.operation = "MULTIPLY"
    group.links.new(box.outputs["Box"], centre.inputs[0])
    centre.inputs[1].default_value = (0.5, 0.5, 0.5)
    local = node(group, "ShaderNodeVectorMath", "Local position")
    local.operation = "SUBTRACT"
    group.links.new(wrap.outputs[0], local.inputs[0])
    group.links.new(centre.outputs[0], local.inputs[1])
    points = node(group, "GeometryNodePoints", "Points")
    group.links.new(box.outputs["Count"], points.inputs["Count"])
    group.links.new(local.outputs[0], points.inputs["Position"])
    shape = node(group, "GeometryNodeMeshIcoSphere", "Speck shape", Radius=1.0, Subdivisions=1)
    painted = node(group, "GeometryNodeSetMaterial", "Speck paint")
    group.links.new(shape.outputs[0], painted.inputs["Geometry"])
    group.links.new(box.outputs["Material"], painted.inputs["Material"])
    jitter = node(group, "FunctionNodeRandomValue", "Size jitter")
    jitter.data_type = "FLOAT"
    jitter.inputs["Min"].default_value, jitter.inputs["Max"].default_value = 0.6, 1.4
    group.links.new(box.outputs["Seed"], jitter.inputs["Seed"])
    scale = math_node(group, "Speck size", "MULTIPLY", jitter.outputs["Value"], box.outputs["Size"])
    round_ = node(group, "ShaderNodeCombineXYZ", "Uniform scale")
    for axis in "XYZ":
        group.links.new(scale, round_.inputs[axis])
    spots = node(group, "GeometryNodeInstanceOnPoints", "Place")
    group.links.new(points.outputs[0], spots.inputs["Points"])
    group.links.new(painted.outputs[0], spots.inputs["Instance"])
    group.links.new(round_.outputs[0], spots.inputs["Scale"])
    group.links.new(spots.outputs[0], out.inputs["Geometry"])
    return group


def _drift(scene, name, z, box, count, velocity, size, material, seed):
    obj = _object(scene, name, bpy.data.meshes.get(name) or bpy.data.meshes.new(name))
    obj.location = (0, 0, z)
    obj.visible_shadow = False
    group = _drift_group()
    mod = obj.modifiers.get("Kreelux Drift") or obj.modifiers.new("Kreelux Drift", "NODES")
    mod.node_group = group
    for key, value in (("Count", count), ("Box", box), ("Velocity", velocity), ("Size", size), ("Seed", seed),
                       ("Material", material)):
        getattr(mod.properties.inputs, group.interface.items_tree[key].identifier).value = value
    obj.update_tag()
    return obj


def _glow_material(name, strength, fog_color, fog_depth, z):
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
        tree = mat.node_tree
        tree.nodes.clear()
        out, emit = node(tree, "ShaderNodeOutputMaterial", "Output"), node(tree, "ShaderNodeEmission", "Glow", Color=(0.6, 0.92, 0.95, 1), Strength=strength)
        tree.links.new(emit.outputs[0], out.inputs["Surface"])
    _insert_tint(mat, fog_color, fog_depth, z)  # far specks fade into the fog like everything else
    return mat


def underwater_view(scene, surface, *, depth=DEPTH, seed=0):
    """Build what a camera under the surface needs; returns a dict of what it made.

    Keys: underside (the surface material, now branching on backfacing), floor, shafts, specks, bubbles.
    The surface still looks the same from above: shaft cards draw only for a camera under the surface.
    Calling it again, or the surface builder again, updates everything in place. Cell size is fitted to scene.camera now.
    Caustic time follows the scene's fps live, so call order against configure_scene does not matter.
    Every part is named after the surface, so two surfaces each keep their own.
    """
    _check_seed(seed)
    if not isinstance(surface, bpy.types.Object) or not surface.get("kreelux_world") or "kreelux_size" not in surface:
        raise ValueError("Pass the surface object that water_surface or clear_surface returned")
    if not (isinstance(depth, (int, float)) and math.isfinite(depth) and depth > 0):
        raise ValueError(f"depth must be a positive number of metres, not {depth!r}")
    for name in _shaft_names(surface) + [f"{surface.name} Specks", f"{surface.name} Bubbles"]:
        _owned(name)  # refuse a foreign object of one of these names before anything is changed
    z, size = surface.location.z, surface["kreelux_size"]
    fog_color, fog_depth = tuple(surface["kreelux_fog_color"]), surface["kreelux_fog_depth"]
    mat = surface.data.materials[-1]
    _underside(mat, _cell_metres(scene, z, depth))
    floor = bpy.data.objects[f"{surface.name} Abyss"]
    _abyss(floor.data.name, size, depth)
    surface["kreelux_floor"], surface["kreelux_seed"] = depth, seed
    _caustic_floor(floor.data.materials[0], fog_color)
    reach = min(size / 2, SPECK_BOX / 2)
    shafts = _shafts(scene, _shaft_names(surface), z, depth, seed, reach)
    box = (SPECK_BOX, SPECK_BOX, depth)
    specks = _drift(scene, f"{surface.name} Specks", z - depth / 2, box, 600, (0.02, 0.01, -0.03), 0.03,
                    _glow_material(f"{surface.name} Speck", 1.5, fog_color, fog_depth, z), seed)
    bubbles = _drift(scene, f"{surface.name} Bubbles", z - depth / 2, box, 14, (0, 0, 0.5), 0.08,
                     _glow_material(f"{surface.name} Bubble", 2.5, fog_color, fog_depth, z), seed + 1)
    return {"underside": mat, "floor": floor, "shafts": shafts, "specks": specks, "bubbles": bubbles}

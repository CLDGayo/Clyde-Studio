"""Skies by time of day, and distance haze, for Fast EEVEE shots (no volumes, no handlers).

Import inside Blender::

    from build_sky import sky, distance_haze
    key = sky(scene, "golden", sun_heading=40)         # or golden, sunset, night, aurora, rain, storm, snow
    configure_scene(scene, shadow_key=key.name, ...)   # the returned sun/moon is the one shadow key
    distance_haze(scene, start=60, end=400, strength=0.8, exempt=["Destination"])
    key = sky(scene, "day", fill=.4)                   # darker shade: less light from the sky, the same sky behind it
    rainy, key = look_scene(scene, "rain", sun_heading=40)   # the same place in rain, storm, snow or any other preset

Call sky() after the camera and its clip_end are final (the curtains hang at 0.8 of clip_end around the origin).
sky() replaces any earlier Kreelux sky (collection "Kreelux Sky", world "Kreelux Sky") and returns the one
sun/moon light. Headings are compass degrees, clockwise from +Y. The aurora hangs opposite the sun heading.
distance_haze() works in the compositor group, so it coexists with build_modular_set.configure_glare in
either call order; exempt objects (by name) are cut out with a Cryptomatte matte.

Tune a target by editing PRESETS, HAZE_PRESETS or the AURORA_* constants; their defaults are the numbers
measured on the reference Short. Check: blender --python-exit-code 1 --python tests/test_sky.py
"""

import colorsys
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_modular_set import mesh_object, sky_world, sun_light  # noqa: E402

COLLECTION = WORLD = "Kreelux Sky"
CURTAIN = "Kreelux Aurora Curtain"
HAZE_NODE = "Kreelux Haze"
LOOK = "kreelux_look"
SKY_DEPTH = 1e9  # the Depth pass of the background is 1e10
# Aurora: 3-4 staggered bands, hue (degrees) bottom/middle/top, ray width as a share of frame height.
AURORA_BANDS, AURORA_HUES, AURORA_RAY = 3, (163, 183, 210), 0.075
AURORA_GAIN, AURORA_SPEED = .6, 0.5  # emission strength; pattern drift in noise units per second
RAY_NOISE = 0.7  # noise scale of the stripe pattern, calibrated so a lit stripe is about AURORA_RAY of the frame height

# sun: (colour, W/m2, angle deg); sky stops at z = 0, mid_z, 0.9; haze = colour and reach toward the sun;
# side = brightness multiplier on the sun's side; cloud = (coverage 0..1, lit colour, shade colour).
# air = start, end and strength of the haze that look_scene adds.
PRESETS = {
    "day": dict(elev=30, sun=((1, .95, .88), 3.5, 1.5), gain=1.0, horizon=(.78, .85, .95), mid=(.12, .30, .80),
                zenith=(.05, .18, .65), mid_z=.30, haze=((.85, .92, 1), .8, .6), glow=((2.5, 2.2, 1.8), 150),
                side=1.0, cloud=(.45, (1.1, 1.1, 1.1), (.55, .62, .78)), stars=0, aurora=False),
    "golden": dict(elev=16, sun=((1, .5, .2), 6.0, 1.5), gain=.8, horizon=(.95, .6, .35), mid=(.5, .36, .5),
                   zenith=(.2, .2, .45), mid_z=.35, haze=((1, .6, .3), .9, .5),
                   glow=((3.5, 1.4, .5), 30), side=1.0, cloud=(.45, (1.2, .62, .34), (.5, .3, .35)),
                   stars=0, aurora=False),
    "sunset": dict(elev=4, sun=((1, .4, .2), 12.0, 1.5), gain=.55, horizon=(.95, .35, .18), mid=(.30, .14, .35),
                   zenith=(.04, .06, .2), mid_z=.4, haze=((1, .35, .15), .95, .45),
                   glow=((4, 1, .3), 25), side=1.0, cloud=(.45, (1.1, .4, .25), (.25, .12, .22)),
                   stars=0, aurora=False),
    "night": dict(elev=40, sun=((.7, .8, 1), .42, .5), gain=.11, horizon=(.12, .17, .3), mid=(.04, .07, .18),
                  zenith=(.01, .02, .07), mid_z=.35, haze=((.4, .5, .8), .0, .5), glow=((.0, .0, .0), 40),
                  side=2.0, cloud=(.0, (.3, .35, .5), (.05, .06, .1)), stars=1.0, aurora=False),
    "aurora": dict(elev=40, sun=((.7, .8, 1), .12, .5), gain=.06, horizon=(.03, .05, .08), mid=(.015, .03, .06),
                   zenith=(.01, .02, .05), mid_z=.35, haze=((.4, .5, .8), .0, .5), glow=((.0, .0, .0), 40),
                   side=1.0, cloud=(.0, (.3, .35, .5), (.05, .06, .1)), stars=1.0, aurora=True),
    "rain": dict(elev=55, sun=((.8, .88, 1), .7, 8), gain=.62, horizon=(.50, .57, .64), mid=(.30, .35, .42),
                 zenith=(.20, .24, .30), mid_z=.35, haze=((.6, .66, .72), .25, .3), glow=((0, 0, 0), 40),
                 side=1.0, cloud=(.72, (.42, .48, .55), (.17, .20, .25)), stars=0, aurora=False, air=(15, 190, .75)),
    "storm": dict(elev=50, sun=((.72, .84, 1), .45, 8), gain=.36, horizon=(.46, .54, .60), mid=(.24, .29, .36),
                  zenith=(.12, .15, .20), mid_z=.4, haze=((.6, .66, .72), .2, .4), glow=((0, 0, 0), 40),
                  side=1.0, cloud=(.75, (.40, .47, .54), (.07, .09, .12)), stars=0, aurora=False, air=(10, 130, .8)),
    "snow": dict(elev=25, sun=((1, .95, .9), 1.8, 6), gain=.82, horizon=(.72, .76, .82), mid=(.55, .61, .70),
                 zenith=(.42, .48, .58), mid_z=.4, haze=((.95, .93, .9), .5, .5), glow=((.6, .55, .5), 60),
                 side=1.0, cloud=(.5, (.72, .76, .82), (.50, .55, .63)), stars=0, aurora=False, air=(15, 170, .8)),
}
HAZE_STRENGTH = .45  # far darks lift to ~0.8 of the horizon luma through AgX (reference 0.7-0.9)
# Haze: colour (None: take the horizon sky) and the strength reached at `end`.
HAZE_PRESETS = {"cool": ((.62, .68, .78), HAZE_STRENGTH), "golden": ((.85, .55, .35), HAZE_STRENGTH), "whiteout": ((.9, .92, .96), .97)}


def _direction(heading, elevation):
    h, e = math.radians(heading), math.radians(elevation)
    return Vector((math.sin(h) * math.cos(e), math.cos(h) * math.cos(e), math.sin(e)))


def _sky_of(scene):
    return next((c for c in scene.collection.children if c.name.startswith(COLLECTION)), None)


def _clear(scene):
    """Remove an earlier Kreelux sky: objects and their data, materials, world, collection.
    The other scenes of a season run keep theirs."""
    others = [s for s in bpy.data.scenes if s != scene and LOOK in s]
    kept = [_sky_of(s) for s in others]
    for collection in [c for c in bpy.data.collections if c.name.startswith(COLLECTION) and c not in kept]:
        for obj in list(collection.objects):
            data = obj.data
            bpy.data.objects.remove(obj)
            if data and not data.users:
                bpy.data.batch_remove([data])
        bpy.data.collections.remove(collection)
    stale = [m for m in bpy.data.materials if m.name.startswith(CURTAIN) and not m.users]
    stale += [w for w in bpy.data.worlds if w.name.startswith(WORLD) and w not in [s.world for s in others]]
    bpy.data.batch_remove(stale)


def _mix(nodes, links, fac, a, b, blend="MIX"):
    """Colour mix node; a/b are sockets or RGB tuples. Returns its colour output."""
    node = nodes.new("ShaderNodeMix")
    node.data_type, node.blend_type = "RGBA", blend
    for index, value in ((6, a), (7, b)):
        if isinstance(value, tuple):
            node.inputs[index].default_value = (*value, 1)
        else:
            links.new(value, node.inputs[index])
    if isinstance(fac, (int, float)):
        node.inputs[0].default_value = fac
    else:
        links.new(fac, node.inputs[0])
    return node.outputs[2]


def _map(nodes, links, value, lo, hi, out_lo=0.0, out_hi=1.0):
    node = nodes.new("ShaderNodeMapRange")
    for name, number in (("From Min", lo), ("From Max", hi), ("To Min", out_lo), ("To Max", out_hi)):
        node.inputs[name].default_value = number
    links.new(value, node.inputs["Value"])
    return node.outputs["Result"]


def _math(nodes, links, op, a, b=0.0):
    node = nodes.new("ShaderNodeMath")
    node.operation = op
    for index, value in enumerate((a, b)):
        if isinstance(value, (int, float)):
            node.inputs[index].default_value = value
        else:
            links.new(value, node.inputs[index])
    return node.outputs[0]


def _sky_world(p, to_sun, seed, fill):
    world = sky_world(WORLD)  # gradient world: TexCoord -> Separate Z -> ramp -> Background
    nodes, links = world.node_tree.nodes, world.node_tree.links
    # sky_world reads the Normal socket, which is not the view direction in EEVEE; Generated is.
    normal, z = nodes["Texture Coordinate"].outputs["Generated"], nodes["Separate XYZ"].outputs["Z"]
    links.new(normal, nodes["Separate XYZ"].inputs[0])
    ramp = nodes["Color Ramp"].color_ramp
    ramp.elements[0].position, ramp.elements[0].color = 0.0, (*p["horizon"], 1)
    ramp.elements[1].position, ramp.elements[1].color = 0.9, (*p["zenith"], 1)
    ramp.elements.new(p["mid_z"]).color = (*p["mid"], 1)
    color = nodes["Color Ramp"].outputs["Color"]
    # Bearing: how close the view is to the sun, then white haze and a glow toward it.
    dot = nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = to_sun
    links.new(normal, dot.inputs[0])
    toward = _math(nodes, links, "MAXIMUM", dot.outputs["Value"], 0.0)
    haze_color, haze_k, haze_from = p["haze"]
    color = _mix(nodes, links, _map(nodes, links, dot.outputs["Value"], haze_from, 1.0, 0.0, haze_k),
                 color, haze_color)
    glow_color, glow_power = p["glow"]
    color = _mix(nodes, links, _math(nodes, links, "POWER", toward, float(glow_power)), color,
                 glow_color, "ADD")
    # Clouds: one 3D noise squashed vertically (ponytail: no planar projection, so none flatten at the horizon).
    cover, lit, shade = p["cloud"]
    if cover:
        mapping = nodes.new("ShaderNodeMapping")
        mapping.inputs["Scale"].default_value = (2, 2, 6)
        mapping.inputs["Location"].default_value = (seed * 7.3, seed * 3.1, 0)
        links.new(normal, mapping.inputs["Vector"])
        noise = nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 1.0
        noise.inputs["Detail"].default_value, noise.inputs["Roughness"].default_value = 5.0, 0.55
        links.new(mapping.outputs[0], noise.inputs["Vector"])
        cloud = nodes.new("ShaderNodeValToRGB")  # density -> colour (lit edge, grey base) and opacity
        edge = 1 - cover
        cloud.color_ramp.elements[0].position, cloud.color_ramp.elements[0].color = edge, (*lit, 0)
        cloud.color_ramp.elements[1].position, cloud.color_ramp.elements[1].color = min(edge + .35, .99), (*shade, 1)
        cloud.color_ramp.elements.new(min(edge + .12, .98)).color = (*lit, 1)
        links.new(noise.outputs["Fac"], cloud.inputs[0])
        horizon_fade = _map(nodes, links, z, 0.0, 0.1)
        color = _mix(nodes, links, _math(nodes, links, "MULTIPLY", cloud.outputs["Alpha"], horizon_fade),
                     color, cloud.outputs["Color"])
    if p["stars"]:
        cells = nodes.new("ShaderNodeTexVoronoi")
        cells.inputs["Scale"].default_value = 90.0
        links.new(normal, cells.inputs["Vector"])
        shine = nodes.new("ShaderNodeTexWhiteNoise")
        shine.noise_dimensions = "3D"
        links.new(cells.outputs["Position"], shine.inputs["Vector"])
        dot_mask = _map(nodes, links, cells.outputs["Distance"], 0.0, 0.07, 1.0, 0.0)
        some = _map(nodes, links, shine.outputs["Value"], 0.82, 1.0)
        star = _math(nodes, links, "MULTIPLY", _math(nodes, links, "MULTIPLY", dot_mask, some),
                     _map(nodes, links, z, 0.02, 0.2))
        color = _mix(nodes, links, star, color, (2.5 * p["stars"] / p["gain"],) * 3, "ADD")
    # Strength: overall gain, times the sun-side multiplier (the moonlit side glows brighter).
    side = nodes.new("ShaderNodeMath")
    side.operation = "MULTIPLY_ADD"
    side.inputs[1].default_value, side.inputs[2].default_value = p["side"] - 1.0, 1.0
    links.new(toward, side.inputs[0])
    strength = _math(nodes, links, "MULTIPLY", side.outputs[0], p["gain"])
    if fill != 1:
        seen = nodes.new("ShaderNodeLightPath").outputs["Is Camera Ray"]
        strength = _math(nodes, links, "MULTIPLY", strength, _map(nodes, links, seen, 0, 1, fill, 1))
    background = nodes["Background"]
    links.new(color, background.inputs["Color"])
    links.new(strength, background.inputs["Strength"])
    return world


def _curtain_material(scene, index, rays, seed):
    mat = bpy.data.materials.new(f"{CURTAIN} {index + 1}")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    uv = nodes.new("ShaderNodeTexCoord")
    drift = nodes.new("ShaderNodeMapping")  # driven by the frame number: no handlers
    drift.name = "Aurora Drift"
    drift.inputs["Scale"].default_value = (rays, .3, 1)
    drift.inputs["Location"].default_value = (index * 11.0 + seed * 5.0, 0, index * 3.0 + seed)
    links.new(uv.outputs["UV"], drift.inputs["Vector"])
    for axis, rate in ((0, AURORA_SPEED * .3), (2, AURORA_SPEED)):
        driver = mat.node_tree.driver_add('nodes["Aurora Drift"].inputs["Location"].default_value', axis).driver
        driver.expression = f"frame / fps * {rate}"
        variable = driver.variables.new()
        variable.name = "fps"
        variable.targets[0].id_type, variable.targets[0].id = "SCENE", scene
        variable.targets[0].data_path = "render.fps"
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = RAY_NOISE, 3.0
    links.new(drift.outputs[0], noise.inputs["Vector"])
    stripes = nodes.new("ShaderNodeValToRGB")
    stripes.color_ramp.elements[0].position, stripes.color_ramp.elements[1].position = .44, .5  # near-binary: see below
    links.new(noise.outputs["Fac"], stripes.inputs[0])
    height = nodes.new("ShaderNodeValToRGB")  # bright lower edge, fading up
    for position, value in ((.08, 1), (.55, .5)):
        height.color_ramp.elements.new(position).color = (value,) * 3 + (1,)
    height.color_ramp.elements[0].color = (0, 0, 0, 1)
    height.color_ramp.elements[-1].position = 1.0
    height.color_ramp.elements[-1].color = (0, 0, 0, 1)
    separate = nodes.new("ShaderNodeSeparateXYZ")
    links.new(uv.outputs["UV"], separate.inputs[0])
    links.new(separate.outputs["Y"], height.inputs[0])
    hue = nodes.new("ShaderNodeValToRGB")
    hue.color_ramp.elements[0].position, hue.color_ramp.elements[1].position = 0.0, 1.0
    hue.color_ramp.elements.new(.5)
    for element, degrees in zip(hue.color_ramp.elements, AURORA_HUES):
        element.color = (*colorsys.hsv_to_rgb(degrees / 360, 1, 1), 1)
    links.new(separate.outputs["Y"], hue.inputs[0])
    ends = nodes.new("ShaderNodeValToRGB")  # the ribbon's two ends fade out
    ends.color_ramp.elements[0].color, ends.color_ramp.elements[1].color = (0, 0, 0, 1), (0, 0, 0, 1)
    for position in (.12, .88):
        ends.color_ramp.elements.new(position).color = (1, 1, 1, 1)
    links.new(separate.outputs["X"], ends.inputs[0])
    shape = _math(nodes, links, "MULTIPLY", height.outputs["Color"], ends.outputs["Color"])
    # Opaque stripes (alpha 0 or 1) so screen-space reflections hit them; the brightness fades with shape instead.
    opacity = _math(nodes, links, "MULTIPLY", stripes.outputs["Color"], _math(nodes, links, "GREATER_THAN", shape, .03))
    emission = nodes.new("ShaderNodeEmission")
    links.new(_math(nodes, links, "MULTIPLY", shape, AURORA_GAIN), emission.inputs["Strength"])
    links.new(hue.outputs["Color"], emission.inputs["Color"])
    blend = nodes.new("ShaderNodeMixShader")
    links.new(opacity, blend.inputs[0])
    links.new(nodes.new("ShaderNodeBsdfTransparent").outputs[0], blend.inputs[1])
    links.new(emission.outputs[0], blend.inputs[2])
    output = nodes.new("ShaderNodeOutputMaterial")
    links.new(blend.outputs[0], output.inputs["Surface"])
    return mat


def _curtains(scene, collection, away, seed):
    """Emissive ribbons staggered in distance, height and azimuth; their rays drift with the frame."""
    camera = scene.camera
    reach = 0.8 * (camera.data.clip_end if camera else 400.0)
    vfov = camera.data.angle_y if camera else math.radians(40)
    for index in range(AURORA_BANDS):
        radius = reach * (1 - .07 * index)
        low = math.radians(6 + 11 * index)
        high = low + math.radians(10)
        span = math.radians(60)
        arc = radius * span
        frame_height = 2 * radius * math.tan(vfov / 2)
        rays = arc / (AURORA_RAY * frame_height)
        verts, faces, uvs = [], [], []
        columns, rows = 48, 6
        for i in range(columns + 1):
            heading = away + math.degrees((i / columns - .5) * span) + index * 9
            sway = 1 + .08 * math.sin(2 * math.pi * (i / columns * 2 + index / 3))
            for j in range(rows + 1):
                z = radius * math.tan(low + (high - low) * j / rows)
                verts.append(Vector((math.sin(math.radians(heading)), math.cos(math.radians(heading)), 0))
                             * radius * sway + Vector((0, 0, z)))
                uvs.append((i / columns, j / rows))
        for i in range(columns):
            for j in range(rows):
                a = i * (rows + 1) + j
                faces.append((a, a + rows + 1, a + rows + 2, a + 1))
        obj = mesh_object(collection, f"Aurora Band {index + 1}", verts, faces,
                          _curtain_material(scene, index, rays, seed))
        layer = obj.data.uv_layers.new(name="Curtain UV")
        for loop in obj.data.loops:
            layer.data[loop.index].uv = uvs[loop.vertex_index]
        obj.visible_shadow = False  # emission only: curtains never shade the ground


def sky(scene, preset, *, sun_heading=0.0, sun_elevation=None, seed=0, fill=1):
    """Build the sky for `preset`, replace any earlier one, and return its sun/moon light (the shadow key).

    `fill` is the share of the sky's light that falls on the set. Below 1 the shade gets darker and mirrors of the sky
    dimmer; the sky itself, as the camera sees it, and the sun stay.
    """
    if preset not in PRESETS:
        raise ValueError(f"Sky preset must be one of {tuple(PRESETS)}, not {preset!r}")
    p = PRESETS[preset]
    elevation = p["elev"] if sun_elevation is None else sun_elevation
    if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in (sun_heading, elevation)):
        raise ValueError("Sun heading and elevation must be finite degrees")
    if not 0 <= elevation <= 90:
        raise ValueError(f"Sun elevation must be 0 to 90 degrees, not {elevation!r}")
    if type(seed) is not int:
        raise ValueError("Sky seed must be an integer")
    if isinstance(fill, bool) or not isinstance(fill, (int, float)) or not 0 < fill <= 1:
        raise ValueError(f"Sky fill must be over 0 and up to 1, not {fill!r}")
    _clear(scene)
    collection = bpy.data.collections.new(COLLECTION)
    scene.collection.children.link(collection)
    collection["kreelux_sun_heading"] = float(sun_heading)
    to_sun = _direction(sun_heading, elevation)
    color, energy, angle = p["sun"]
    light = sun_light(collection, "Kreelux Moon" if p["stars"] else "Kreelux Sun", to_sun * 50,
                      -to_sun, energy, color, True)
    light.data.angle = math.radians(angle)
    scene.world = _sky_world(p, to_sun, seed, fill)
    # The linear radiance at the horizon is the colour land fades to in distance_haze.
    scene.world["kreelux_horizon"] = [v * p["gain"] for v in p["horizon"]]
    if p["aurora"]:
        _curtains(scene, collection, sun_heading + 180, seed)
    _refresh_haze(scene)
    return light


def look_scene(scene, preset, **sun):
    """The same place, camera and frames under another sky: a linked copy of `scene`, and its shadow key.

    Name the copy and the key as `scene` and `shadow_key` of a part of the shot in the render plan. The copy leaves out
    the sun lamps of `scene`. `sun` goes to sky(). Do it last: things added to `scene` later are not in the copy.
    """
    name = f"{scene.name} {preset}"
    if name in bpy.data.scenes:
        bpy.data.scenes.remove(bpy.data.scenes[name])
    scene[LOOK] = scene.get(LOOK, "first")  # _clear keeps the sky of every scene marked so
    copy = scene.copy()
    copy.name, copy.world, copy[LOOK] = name, None, preset
    if earlier := _sky_of(copy):
        copy.collection.children.unlink(earlier)
    for obj in [o for o in copy.collection.objects if o.type == "LIGHT" and o.data.type == "SUN"]:
        copy.collection.objects.unlink(obj)
    for node in _haze_tree(copy).nodes:
        if node.type == "R_LAYERS":
            node.scene = copy
    key = sky(copy, preset, **sun)
    if "air" in PRESETS[preset]:
        start, end, strength = PRESETS[preset]["air"]
        haze = json.loads(copy.compositing_node_group.get("kreelux_haze", "{}"))  # the first scene's own
        distance_haze(copy, start=start, end=end, strength=strength, exempt=haze.get("exempt", ()))
    return copy, key


def _haze_tree(scene):
    """The scene's compositor group, created like configure_glare creates it (copied when shared)."""
    tree = scene.compositing_node_group
    if tree is None:
        tree = bpy.data.node_groups.new("Living World Picture", "CompositorNodeTree")
        scene.compositing_node_group = tree
        tree.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        tree.links.new(tree.nodes.new("CompositorNodeRLayers").outputs["Image"],
                       tree.nodes.new("NodeGroupOutput").inputs["Image"])
    elif tree.users > 1:
        tree = scene.compositing_node_group = tree.copy()
    return tree


def _refresh_haze(scene):
    """Redo the haze after the sky is rebuilt: a sky-coloured haze takes the new horizon, new curtains are matted."""
    tree = scene.compositing_node_group
    if tree is not None and "kreelux_haze" in tree:
        args = json.loads(tree["kreelux_haze"])
        args["exempt"] = [name for name in args["exempt"] if name in scene.objects]
        distance_haze(scene, **args)


def distance_haze(scene, *, color=None, start, end, strength=None, exempt=(), preset=None):
    """Fade land toward `color` between camera distances start and end (metres); the sky is untouched.

    color=None uses the horizon of the scene's sky() (or the preset's colour). preset is one of
    "cool", "golden" or "whiteout" and supplies the colour and strength you leave out; the default
    strength is HAZE_STRENGTH. Objects named in `exempt` keep their own values. Calling again updates in place.
    """
    if preset is not None and preset not in HAZE_PRESETS:
        raise ValueError(f"Haze preset must be one of {tuple(HAZE_PRESETS)}, not {preset!r}")
    preset_color, preset_strength = HAZE_PRESETS.get(preset, (None, HAZE_STRENGTH))
    color_arg, from_sky = color, color is None and preset_color is None
    horizon = scene.world.get("kreelux_horizon") if scene.world else None
    color = color or preset_color or horizon
    strength_arg, strength = strength, preset_strength if strength is None else strength
    if color is None:
        raise ValueError("Pass a haze color or a preset, or build sky() first so the horizon sets it")
    if len(color) != 3 or not all(isinstance(v, (int, float)) and v >= 0 for v in color):
        raise ValueError("Haze color must be three non-negative RGB values")
    if not (isinstance(start, (int, float)) and isinstance(end, (int, float)) and 0 <= start < end):
        raise ValueError("Haze start and end must satisfy 0 <= start < end (metres)")
    if not 0 <= strength <= 1:
        raise ValueError("Haze strength must be 0 to 1")
    if isinstance(exempt, str):
        exempt = (exempt,)
    exempt = tuple(exempt)
    asked = dict(color=color_arg, start=start, end=end, strength=strength_arg,
                 exempt=list(exempt), preset=preset)
    missing = [name for name in exempt if scene.objects.get(name) is None or "," in name]
    if missing:
        raise ValueError(f"Exempt objects must be named objects in {scene.name} without commas: {missing}")

    tree = _haze_tree(scene)
    layers = [n for n in tree.nodes if n.type == "R_LAYERS"]
    if not layers:
        raise ValueError("The compositor group has no Render Layers node to haze")
    source = layers[0]
    view_layer = scene.view_layers[source.layer] if source.layer in scene.view_layers else scene.view_layers[0]
    view_layer.use_pass_z = True
    # The aurora curtains are meshes, but they are sky: matte them out with the exempt objects.
    sky_objects = _sky_of(scene)
    matted = exempt + tuple(o.name for o in sky_objects.objects if o.type == "MESH") if sky_objects else exempt
    if matted and not view_layer.use_pass_cryptomatte_object:
        view_layer.use_pass_cryptomatte_object, view_layer["kreelux_crypto"] = True, True
    elif not matted and view_layer.get("kreelux_crypto"):
        view_layer.use_pass_cryptomatte_object, view_layer["kreelux_crypto"] = False, False
    scene.render.use_compositing = True

    # Rebuild from scratch each call: splice our nodes out first, handing their consumers back to the picture.
    old = [n for n in tree.nodes if n.name.startswith(HAZE_NODE)]
    result = next((n for n in old if n.name == f"{HAZE_NODE} Mix"), None)
    if result is not None:
        for link in tuple(result.outputs[2].links):
            tree.links.new(source.outputs["Image"], link.to_socket)
    for node in old:
        tree.nodes.remove(node)
    consumers = [link.to_socket for link in source.outputs["Image"].links]

    def made(kind, name, **props):
        node = tree.nodes.new(kind)
        node.name = f"{HAZE_NODE} {name}"
        for key, value in props.items():
            setattr(node, key, value)
        return node

    colour = made("CompositorNodeRGB", "Colour")
    colour.outputs[0].default_value = (*color, 1)
    colour["from_sky"] = from_sky
    # Depth and colour do not anti-alias alike: an edge pixel that shows some land can read as pure sky in depth.
    # Take the nearest depth within one pixel (a min filter) so edges are hazed like the land beside them: no
    # 1 px fringe. (ponytail: sky pixels touching land get hazed too, in the haze colour, which is the sky's at the horizon.)
    near = made("CompositorNodeDilateErode", "Edge")  # Type is Steps by default
    near.inputs["Size"].default_value = -1
    tree.links.new(source.outputs["Depth"], near.inputs[0])
    ramp = made("ShaderNodeMapRange", "Ramp", interpolation_type="SMOOTHSTEP")
    ramp.inputs["From Min"].default_value, ramp.inputs["From Max"].default_value = start, end
    ramp.inputs["To Max"].default_value = strength
    tree.links.new(near.outputs[0], ramp.inputs["Value"])
    land = made("ShaderNodeMath", "Land", operation="LESS_THAN")
    land.inputs[1].default_value = SKY_DEPTH
    tree.links.new(near.outputs[0], land.inputs[0])
    amount = made("ShaderNodeMath", "Amount", operation="MULTIPLY")
    tree.links.new(ramp.outputs["Result"], amount.inputs[0])
    tree.links.new(land.outputs[0], amount.inputs[1])
    last = amount.outputs[0]
    if matted:
        matte = made("CompositorNodeCryptomatteV2", "Exempt", source="RENDER", scene=scene,
                     layer_name=f"{view_layer.name}.CryptoObject", matte_id=",".join(matted))
        tree.links.new(source.outputs["Image"], matte.inputs["Image"])
        # ponytail: any pixel the matte touches is left unhazed, so an exempt object has a 1 px unhazed rim.
        keep = made("ShaderNodeMath", "Keep", operation="LESS_THAN")
        keep.inputs[1].default_value = .01
        tree.links.new(matte.outputs["Matte"], keep.inputs[0])
        masked = made("ShaderNodeMath", "Masked", operation="MULTIPLY")
        tree.links.new(last, masked.inputs[0])
        tree.links.new(keep.outputs[0], masked.inputs[1])
        last = masked.outputs[0]
    # Saturation falls first (toward grey), then the picture fades into the haze colour.
    grey = made("CompositorNodeHueSat", "Grey")
    grey.inputs["Saturation"].default_value = 0.0
    tree.links.new(source.outputs["Image"], grey.inputs["Image"])
    fade = made("ShaderNodeMix", "Fade", data_type="RGBA")
    tree.links.new(last, fade.inputs[0])
    tree.links.new(source.outputs["Image"], fade.inputs[6])
    tree.links.new(grey.outputs["Image"], fade.inputs[7])
    mix = made("ShaderNodeMix", "Mix", data_type="RGBA")
    tree.links.new(last, mix.inputs[0])
    tree.links.new(fade.outputs[2], mix.inputs[6])
    tree.links.new(colour.outputs[0], mix.inputs[7])
    for socket in consumers:
        tree.links.new(mix.outputs[2], socket)
    tree["kreelux_haze"] = json.dumps(asked)
    return mix

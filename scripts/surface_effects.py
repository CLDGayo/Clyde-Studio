"""Surface effects: glide fans, impact rings, frosted crack lines and mirror water.

Run it from Blender with this scripts folder on sys.path:

    from surface_effects import glide_fan, impact_rings, crack_lines, mirror_water
    fan = glide_fan(skater, 1, 1200, surface_z=0.0, width=0.6, life=1.0)
    rings = impact_rings((x, y, 0.0), frame, radius=3.0, count=2)
    crack = crack_lines((x, y, 0.0), frame, seed=4, length=6.0, branches=3)
    mirror_water(film.active_material)  # a wet film, a pool, calm water beside a person

Each of the first three is a flat, unlit (emission) shape a few millimetres above the surface plane, built in
bpy.context.scene. All timing is in seconds and is converted with the scene fps when you build, so
build after you set the fps. Nothing uses handlers or simulation: the animation is linear keys on the
object (scale and colour). The shaders read those keys through Object Info, so the render needs no
scripts. The object colour is a channel here, not a tint: rings use its alpha, crack lines and fans use
its red channel as a clock (metres revealed, or seconds). The same seed gives the same geometry.

Reference targets, all parameters: an impact ring grows as a disc in 0.15 s, the disc fades once it is
68% of its final size, and a wisp ring lasts 1 s. A crack line crosses a frame width in 0.25 s (speed
defaults to length / 0.25), turns from bright to a near-black core with white rims within 1 s, and
branches in Y and T junctions.

Test: blender -t 2 -b --factory-startup --python-exit-code 1 --python tests/test_surface_effects.py
"""

import math
import random

import bpy
from mathutils import Vector

from build_modular_set import mesh_object
from build_world import WATER_GROUP, WAVES, _clock as _seconds, ray_trace_water

LIFT = {'fan': .002, 'ring': .003, 'crack': .004}  # metres above the surface plane, per effect
RING_SEGMENTS, RING_STEP, RING_DELAY = 64, .25, .5  # delay is a fraction of the grow time
RING_FADE_AT, RING_PEAK, WISP_PEAK, WISP_INNER, WISP_GROW = .68, .85, .45, .9, .15
CROSS_S, DARKEN_S, RIM_STRENGTH = .25, 1.0, 3.0
CRACK_STEPS, CRACK_JITTER = 10, math.radians(14)
CRACK_JUNCTIONS = (('Y', 40, 65), ('T', 85, 95))  # degrees from the parent's heading
FAN_HZ, FAN_SPREAD, FAN_PEAK = 10, .15, .7


def _fps(scene):
    return scene.render.fps / scene.render.fps_base


def _positive(name, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise ValueError(f'{name} must be a positive finite number, not {value!r}')


def _colour(value):
    if not isinstance(value, (tuple, list)) or len(value) != 3 \
            or not all(isinstance(c, (int, float)) and math.isfinite(c) and c >= 0 for c in value):
        raise ValueError(f'Colour must be 3 non-negative numbers (r, g, b), not {value!r}; opacity is animated')
    return (*value, 1.0)


def _seed(value):
    if type(value) is not int:
        raise ValueError(f'seed must be a whole number, not {value!r}')
    return value


def _point(value, what):
    if not isinstance(value, (tuple, list, Vector)) or len(value) not in (2, 3) \
            or not all(isinstance(c, (int, float)) and math.isfinite(c) for c in value):
        raise ValueError(f'{what} must be an (x, y) or (x, y, z) location, not {value!r}')
    return Vector((*value, 0.0)[:3]) if len(value) == 2 else Vector(value)


def _frame(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f'Frame must be a finite number, not {value!r}')
    return value


# ---- shader and key helpers -------------------------------------------------------------------

def _math(tree, op, a, b=0.0, c=0.0, clamp=False):
    node = tree.nodes.new('ShaderNodeMath')
    node.operation, node.use_clamp = op, clamp
    for index, value in enumerate((a, b, c)):
        if isinstance(value, bpy.types.NodeSocket):
            tree.links.new(value, node.inputs[index])
        else:
            node.inputs[index].default_value = value
    return node.outputs[0]


def _mix(tree, factor, a, b):
    node = tree.nodes.new('ShaderNodeMixRGB')
    for name, value in (('Fac', factor), ('Color1', a), ('Color2', b)):
        if isinstance(value, bpy.types.NodeSocket):
            tree.links.new(value, node.inputs[name])
        else:
            node.inputs[name].default_value = value
    return node.outputs[0]


def _material(name, build):
    """Blended emission material; build(tree) returns (color, alpha, strength), each a socket or a value."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.surface_render_method = 'BLENDED'
    tree = mat.node_tree
    tree.nodes.clear()
    out, emission, mix, clear = (tree.nodes.new(kind) for kind in (
        'ShaderNodeOutputMaterial', 'ShaderNodeEmission', 'ShaderNodeMixShader', 'ShaderNodeBsdfTransparent'))
    tree.links.new(clear.outputs[0], mix.inputs[1])
    tree.links.new(emission.outputs[0], mix.inputs[2])
    tree.links.new(mix.outputs[0], out.inputs['Surface'])
    for socket, value in zip((emission.inputs['Color'], mix.inputs['Fac'], emission.inputs['Strength']), build(tree)):
        if isinstance(value, bpy.types.NodeSocket):
            tree.links.new(value, socket)
        else:
            socket.default_value = value
    return mat


def _clock(tree):
    """Return the (u, v, clock) sockets: the strip's UV, and the red channel of the Object Info colour."""
    info = tree.nodes.new('ShaderNodeObjectInfo')
    clock = tree.nodes.new('ShaderNodeSeparateColor')
    tree.links.new(info.outputs['Color'], clock.inputs[0])
    uv = tree.nodes.new('ShaderNodeSeparateXYZ')
    tree.links.new(tree.nodes.new('ShaderNodeTexCoord').outputs['UV'], uv.inputs[0])
    return uv.outputs['X'], uv.outputs['Y'], clock.outputs['Red']


def _key(obj, frame, **props):
    for path, value in props.items():
        setattr(obj, path, value)
        obj.keyframe_insert(path, frame=frame)


def _linear(obj):
    action = obj.animation_data.action
    for curve in action.layers[0].strips[0].channelbag(action.slots[0]).fcurves:
        for point in curve.keyframe_points:
            point.interpolation = 'LINEAR'


def _finish(obj, kind):
    _linear(obj)
    obj.visible_shadow = False
    obj['kreelux_effect'] = kind
    scene = bpy.context.scene
    scene.frame_set(scene.frame_current)
    return obj


def _uv(obj, uvs):
    layer = obj.data.uv_layers.new(name='Effect UV')
    for loop in obj.data.loops:
        layer.data[loop.index].uv = uvs[loop.vertex_index]


def _ribbon(points, halves, values, z, verts, faces, uvs, lo=-1, hi=1):
    """Append a strip along 2D points; each cross-section runs from lo to hi of the half width and carries
    u=values[i] and v=lo or hi."""
    count, base = len(points), len(verts)
    ahead = [(points[i + 1] - points[i]).normalized() for i in range(count - 1)]
    for i, point in enumerate(points):
        sides = [Vector((-d.y, d.x)) for d in ahead[max(i - 1, 0):i + 1]]
        normal = sum(sides, Vector((0, 0))).normalized()
        scale = 1 / max(.66, normal.dot(sides[0]))  # miter, clamped so sharp turns do not spike
        left, right = point + normal * halves[i] * scale * lo, point + normal * halves[i] * scale * hi
        verts += [(left.x, left.y, z), (right.x, right.y, z)]
        uvs += [(values[i], lo), (values[i], hi)]
    for i in range(count - 1):
        a = base + 2 * i
        faces.append((a, a + 1, a + 3, a + 2))


# ---- impact rings -----------------------------------------------------------------------------

def _annulus(inner):
    """A unit-radius flat disc (inner=0) or ring with the given inner radius."""
    angles = [math.tau * i / RING_SEGMENTS for i in range(RING_SEGMENTS)]
    rim = [(math.cos(a), math.sin(a), 0) for a in angles]
    if not inner:
        return [*rim, (0, 0, 0)], [(i, (i + 1) % RING_SEGMENTS, RING_SEGMENTS) for i in range(RING_SEGMENTS)]
    verts = rim + [(x * inner, y * inner, 0) for x, y, _ in rim]
    return verts, [(i, (i + 1) % RING_SEGMENTS, RING_SEGMENTS + (i + 1) % RING_SEGMENTS, RING_SEGMENTS + i)
                   for i in range(RING_SEGMENTS)]


def impact_rings(location, frame, *, radius, count=1, grow=.15, wisp=1.0, color=(1, 1, 1), seed=0):
    """Concentric flat rings from location at frame; returns [disc, wisp, disc, wisp, ...] objects.

    Ring i starts i * grow / 2 s later and ends 25% larger than the one before it (+-2% from the seed).
    Each disc grows to its radius in grow seconds, fades once it is 68% of that size, and leaves a wisp
    ring that fades out wisp seconds after the grow.
    """
    scene = bpy.context.scene
    origin = _point(location, 'location')
    for name, value in (('radius', radius), ('grow', grow), ('wisp', wisp)):
        _positive(name, value)
    if type(count) is not int or not 1 <= count <= 12:
        raise ValueError(f'count must be a whole number from 1 to 12, not {count!r}')
    frame, color, fps, rng = _frame(frame), _colour(color), _fps(scene), random.Random(_seed(seed))
    mat = _material('Impact ring', lambda tree: (color, tree.nodes.new('ShaderNodeObjectInfo').outputs['Alpha'], 1.0))
    steps = max(1, math.ceil(grow * fps))
    fade_u = 1 - math.sqrt(1 - RING_FADE_AT)  # ease-out grow, so the disc is 68% grown at this fraction
    ease = lambda u: 1 - (1 - u) ** 2
    objects = []
    for i in range(count):
        final = radius * (1 + RING_STEP * i) * rng.uniform(.98, 1.02)
        start = frame + i * RING_DELAY * grow * fps
        for kind, inner in (('disc', 0), ('wisp', WISP_INNER)):
            obj = mesh_object(scene.collection, f'Impact {kind} {i + 1:02}', *_annulus(inner), mat)
            obj.location = (origin.x, origin.y, origin.z + LIFT['ring'] + i * .0002)
            for u in sorted({k / steps for k in range(steps + 1)} | {fade_u}):
                size = final * max(ease(u), 1e-3)
                if kind == 'disc':
                    alpha = 0 if u == 0 else RING_PEAK if u <= fade_u else RING_PEAK * (1 - u) / (1 - fade_u)
                else:
                    alpha = 0 if u <= fade_u else WISP_PEAK * (u - fade_u) / (1 - fade_u)
                _key(obj, start + u * grow * fps, scale=(size, size, 1), color=(1, 1, 1, alpha))
            if kind == 'wisp':
                size = final * (1 + WISP_GROW)
                _key(obj, start + (grow + wisp) * fps, scale=(size, size, 1), color=(1, 1, 1, 0))
            objects.append(_finish(obj, 'impact_ring'))
    return objects


# ---- crack lines ------------------------------------------------------------------------------

def _hit(p, q, lines):
    """Return the smallest fraction along p->q at which it meets an existing segment, or None."""
    r, best = q - p, None
    for points in lines:
        for a, b in zip(points, points[1:]):
            d = b - a
            den = r.x * d.y - r.y * d.x
            if abs(den) < 1e-12:
                continue
            t = ((a.x - p.x) * d.y - (a.y - p.y) * d.x) / den
            s = ((a.x - p.x) * r.y - (a.y - p.y) * r.x) / den
            if 1e-6 < t <= 1 and -1e-9 <= s <= 1 + 1e-9 and (best is None or t < best):
                best = t
    return best


def _walk(rng, start, heading, total, step, lines, u0):
    """Walk a jittered line (the first step is straight); it stops where it meets a line, so a branch ends in a T and nothing crosses."""
    points, us, remaining = [start], [u0], total
    while remaining > 1e-9:
        length = min(step, remaining)
        nxt = points[-1] + Vector((math.cos(heading), math.sin(heading))) * length
        t = _hit(points[-1], nxt, [*lines, points])
        if t is not None:
            nxt = points[-1] + (nxt - points[-1]) * t
            length *= t
        points.append(nxt)
        us.append(us[-1] + length)
        remaining -= length
        heading += rng.uniform(-CRACK_JITTER, CRACK_JITTER)  # after the step, so a branch leaves at its exact junction angle
        if t is not None:
            break
    return points, us


def _crack_network(rng, length, branches):
    step = length / CRACK_STEPS
    trunk = _walk(rng, Vector((0, 0)), rng.uniform(0, math.tau), length, step, [], 0.0)
    lines, used, degrees = [trunk], set(), []
    for _ in range(branches):
        for _attempt in range(60):
            parent = rng.randrange(len(lines))
            points, us = lines[parent]
            if len(points) < 3:
                continue
            k = rng.randrange(1, len(points) - 1)
            kind, low, high = rng.choice(CRACK_JUNCTIONS)
            degree = rng.uniform(low, high)
            if any(p == parent and abs(k - j) < 2 for p, j in used):  # no twin branches side by side
                continue
            ahead = points[k + 1] - points[k - 1]
            heading = math.atan2(ahead.y, ahead.x) + rng.choice((-1, 1)) * math.radians(degree)
            branch = _walk(rng, points[k], heading, rng.uniform(.3, .6) * length, step,
                           [p for p, _ in lines], us[k])
            if branch[1][-1] - us[k] >= .99 * step:
                lines.append(branch)
                used.add((parent, k))
                degrees.append(degree)
                break
        else:
            raise ValueError('No room to branch the crack: lower branches or raise length')
    return lines, degrees


def crack_lines(origin, frame, *, seed, length, branches=3, speed=None, core_color=(.01, .012, .016),
                rim_color=(.95, .98, 1.0), rim_width=.03, darken=DARKEN_S):
    """A seeded branching crack that grows from origin at frame; returns the strip-mesh object.

    length is the main line in metres, branches the Y and T side lines. speed is the reveal speed in m/s
    (default length / 0.25 s, one frame width in a quarter second when length is the frame width). Each
    point is bright when revealed and darkens to core_color within darken seconds, framed by rim_color
    rims rim_width wide on each side. The crack persists after it has grown. Lines stop where they meet
    another line, so none cross: the only meetings are the junctions. Lines that run close and parallel
    can still overlap their rims.
    """
    scene = bpy.context.scene
    origin, frame, fps = _point(origin, 'origin'), _frame(frame), _fps(scene)
    for name, value in (('length', length), ('rim_width', rim_width), ('darken', darken)):
        _positive(name, value)
    speed = length / CROSS_S if speed is None else speed
    _positive('speed', speed)
    _seed(seed)
    if type(branches) is not int or not 0 <= branches <= 40:
        raise ValueError(f'branches must be a whole number from 0 to 40, not {branches!r}')
    core, rim = _colour(core_color), _colour(rim_color)
    lines, degrees = _crack_network(random.Random(seed), length, branches)
    verts, faces, uvs = [], [], []
    for lo, hi in ((-1, -.5), (.5, 1), (-.5, .5)):  # both rims first, then the core, so every core covers every rim
        for points, us in lines:
            _ribbon(points, [2 * rim_width] * len(points), us, 0.0, verts, faces, uvs, lo, hi)
    total = max(u for _, us in lines for u in us)

    def build(tree):
        u, v, reveal = _clock(tree)
        age = _math(tree, 'SUBTRACT', reveal, u)
        fresh = _math(tree, 'DIVIDE', age, speed * darken, clamp=True)
        across = _math(tree, 'ABSOLUTE', v)
        inside = _math(tree, 'LESS_THAN', across, .5)
        frost = _math(tree, 'MULTIPLY', _math(tree, 'SUBTRACT', 1.0, across), 4.0, clamp=True)
        return (_mix(tree, inside, rim, _mix(tree, fresh, rim, core)),
                _math(tree, 'MULTIPLY', _math(tree, 'GREATER_THAN', age, 0.0), frost),
                _math(tree, 'MULTIPLY_ADD', inside, 1 - RIM_STRENGTH, RIM_STRENGTH))
    obj = mesh_object(scene.collection, 'Crack lines', verts, faces, _material('Crack lines', build))
    obj.location = (origin.x, origin.y, origin.z + LIFT['crack'])
    _uv(obj, uvs)
    obj['kreelux_junction_deg'] = degrees
    _key(obj, frame, color=(0, 0, 0, 1))
    done = total / speed + darken
    _key(obj, frame + done * fps, color=(speed * done, 0, 0, 1))
    return _finish(obj, 'crack_lines')


# ---- glide fan --------------------------------------------------------------------------------

def glide_fan(subject, frame_start, frame_end, *, surface_z=0.0, width=.6, life=1.0, color=(.7, .92, 1.0), seed=0):
    """A fading fan trail on the surface behind a moving subject; returns the object.

    The path is the subject's evaluated world position, sampled 10 times a second. Each part fades out
    over life seconds after the subject passes, and widens as it ages. width (metres) is the full width
    at the end of its life, varied by +-10% per sample from the seed.
    """
    scene = bpy.context.scene
    if not isinstance(subject, bpy.types.Object):
        raise ValueError(f'subject must be an Object, not {subject!r}')
    frame_start, frame_end = _frame(frame_start), _frame(frame_end)
    if frame_end <= frame_start:
        raise ValueError('frame_end must be after frame_start')
    for name, value in (('width', width), ('life', life)):
        _positive(name, value)
    color, fps, rng = _colour(color), _fps(scene), random.Random(_seed(seed))
    if isinstance(surface_z, bool) or not isinstance(surface_z, (int, float)) or not math.isfinite(surface_z):
        raise ValueError('surface_z must be finite')
    step = max(1, round(fps / FAN_HZ))
    frames = list(range(math.ceil(frame_start), math.floor(frame_end) + 1, step))
    if not frames:
        raise ValueError('frame range holds no whole frame')
    if frames[-1] != math.floor(frame_end):
        frames.append(math.floor(frame_end))
    current, path = scene.frame_current, []
    try:
        for f in frames:
            scene.frame_set(f)
            where = subject.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.translation
            if not path or (Vector(where[:2]) - path[-1][0]).length > 1e-4:  # skip samples where it stood still
                path.append((Vector(where[:2]), f / fps))
    finally:
        scene.frame_set(current)
    if len(path) < 2:
        raise ValueError('The subject does not move between the frames, so there is no trail to build')
    verts, faces, uvs = [], [], []
    home = path[0][0]  # local vertices, so the object origin sits on the trail and blended sorting uses its depth
    _ribbon([p - home for p, _ in path], [width / 2 * rng.uniform(.9, 1.1) for _ in path], [t for _, t in path],
            0.0, verts, faces, uvs)

    def build(tree):
        u, v, now = _clock(tree)
        age = _math(tree, 'SUBTRACT', now, u)
        spent = _math(tree, 'DIVIDE', age, life, clamp=True)
        spread = _math(tree, 'MULTIPLY_ADD', spent, 1 - FAN_SPREAD, FAN_SPREAD)
        inside = _math(tree, 'LESS_THAN', _math(tree, 'ABSOLUTE', v), spread)
        fade = _math(tree, 'MULTIPLY', _math(tree, 'SUBTRACT', 1.0, spent), FAN_PEAK)
        return (color, _math(tree, 'MULTIPLY', _math(tree, 'MULTIPLY', fade, inside),
                             _math(tree, 'GREATER_THAN', age, 0.0)), 1.0)
    obj = mesh_object(scene.collection, 'Glide fan', verts, faces, _material('Glide fan', build))
    obj.location = (home.x, home.y, surface_z + LIFT['fan'])
    _uv(obj, uvs)
    _key(obj, frames[0], color=(frames[0] / fps, 0, 0, 1))
    end = frames[-1] + math.ceil(life * fps) + 1
    _key(obj, end, color=(end / fps, 0, 0, 1))
    return _finish(obj, 'glide_fan')


# ---- mirror water -----------------------------------------------------------------------------

def mirror_water(material, strength=.9, ripple=.1):
    """Turn a wet film, a pool or water into a mirror with ripples that move; a second call sets both again.

    strength is the share of light it mirrors at every angle, on top of what water mirrors by itself: 0 for a
    rough sea, .9 for a film, a pool or calm water beside a person. ripple runs 0 (still) to 1 (choppy). The
    colour, and a mask in Alpha such as a puddle's edge, stay. Reflections hold only what is in the picture.
    """
    for name, value in (('strength', strength), ('ripple', ripple)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
            raise ValueError(f'{name} must run from 0 to 1, not {value!r}')
    tree = material.node_tree
    if 'Mirror share' not in tree.nodes:
        ray_trace_water(material)
        shaders = [n for n in tree.nodes
                   if n.type == 'BSDF_PRINCIPLED' or n.type == 'GROUP' and n.node_tree.name == WATER_GROUP]
        if not shaders:
            raise ValueError(f'{material.name!r} has no Principled or water shader to mirror')
        chop, share = (tree.nodes.new('ShaderNodeValue') for _ in range(2))
        chop.name, share.name = 'Mirror ripple', 'Mirror share'
        place, normal = tree.nodes.new('ShaderNodeNewGeometry').outputs['Position'], None
        distance = tree.nodes.new('ShaderNodeCameraData').outputs['View Distance']
        for label, (size, height, speed, reach) in WAVES.items():
            axes, noise, bump = (tree.nodes.new(f'ShaderNode{kind}') for kind in ('Mapping', 'TexNoise', 'Bump'))
            axes.inputs['Rotation'].default_value = 0, 0, 6 * size
            axes.inputs['Scale'].default_value = .6 / size, 1 / size, 0
            noise.name, noise.noise_dimensions = f'Mirror {label}', '4D'
            noise.inputs['Scale'].default_value = 1
            _seconds(tree, f'nodes["{noise.name}"].inputs[1].default_value', -1, speed)
            fade = _math(tree, 'DIVIDE', reach, _math(tree, 'MAXIMUM', distance, reach))  # far ripples would shimmer
            for a, b in ((place, axes.inputs[0]), (axes.outputs[0], noise.inputs['Vector']),
                         (noise.outputs[0], bump.inputs['Height']), (fade, bump.inputs['Strength']),
                         (_math(tree, 'MULTIPLY', chop.outputs[0], height), bump.inputs['Distance'])):
                tree.links.new(a, b)
            if normal:
                tree.links.new(normal, bump.inputs['Normal'])
            normal = bump.outputs[0]
        for shader in shaders:
            tree.links.new(normal, shader.inputs['Normal'])
            glossy, mix = tree.nodes.new('ShaderNodeBsdfGlossy'), tree.nodes.new('ShaderNodeMixShader')
            glossy.inputs['Color'].default_value, glossy.inputs['Roughness'].default_value = (1, 1, 1, 1), .03
            wires = [link.to_socket for link in shader.outputs[0].links]
            for a, b in ((normal, glossy.inputs['Normal']), (share.outputs[0], mix.inputs[0]),
                         (shader.outputs[0], mix.inputs[1]), (glossy.outputs[0], mix.inputs[2]),
                         *((mix.outputs[0], wire) for wire in wires)):
                tree.links.new(a, b)
    tree.nodes['Mirror share'].outputs[0].default_value = strength
    tree.nodes['Mirror ripple'].outputs[0].default_value = ripple

"""Apply explicit lighting and surface choices to a fresh, verified Three.js import."""

import math
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

GLOW = 4.5  # radius of the glow, in widths of the thing
STAR, THIN = .17, .0015  # length and thickness of an arm of the star, in picture heights


def _number(value, field, *, positive=False, maximum=math.inf):
    if (type(value) not in (float, int) or not math.isfinite(value)
            or (positive and value <= 0) or value > maximum):
        raise ValueError(f"Invalid {field}: {value!r}")
    return value


def _object(scene, obj, kind):
    if not isinstance(obj, bpy.types.Object) or obj.type != kind or scene.objects.get(obj.name) != obj:
        raise ValueError(f"Expected a {kind} in {scene.name}")


def _closed(obj):
    # glTF splits vertices along UV seams. Weld only in the temporary inspection mesh.
    mesh = bmesh.new()
    try:
        mesh.from_mesh(obj.data)
        bmesh.ops.remove_doubles(mesh, verts=list(mesh.verts), dist=1e-6)
        if (not mesh.faces or not all(e.is_manifold for e in mesh.edges)
                or not mesh.calc_volume() or not obj.matrix_world.determinant()):
            raise ValueError(f"Open or flat volume proxy: {obj.name}")
    finally:
        mesh.free()


def _world(scene, path, visible_sky, strength, rotation):
    image = bpy.data.images.load(str(path), check_existing=False)
    if not all(image.size) or not image.is_float:  # Request dimensions before testing lazy image data.
        bpy.data.images.remove(image)
        raise ValueError(f"Unreadable HDR sky: {path}")
    image.pack()
    world = scene.world.copy() if scene.world else bpy.data.worlds.new("Kreelux HDR sky")
    world.sun_threshold = 0  # Never turn excess energy into a second EEVEE Sun.
    world.use_sun_shadow = False
    tree = world.node_tree
    target = tree.get_output_node("EEVEE") or tree.nodes.new("ShaderNodeOutputWorld")
    surface = target.inputs["Surface"]

    def node(kind, x, y=-480):
        n = tree.nodes.new("ShaderNode" + kind)
        n.location = x, y
        return n

    coords = node("TexCoord", -1550)
    rotate = node("VectorRotate", -1340)
    rotate.rotation_type = 'Z_AXIS'
    rotate.inputs['Angle'].default_value = rotation
    env = node("TexEnvironment", -1120)
    env.image = image
    cap = node("VectorMath", -780)
    cap.operation = 'MINIMUM'
    cap.inputs[1].default_value = (8, 8, 8)
    light = node("Background", -560)
    light.inputs["Strength"].default_value = strength
    link = tree.links.new
    link(coords.outputs["Generated"], rotate.inputs["Vector"])
    link(rotate.outputs[0], env.inputs["Vector"])
    link(env.outputs["Color"], cap.inputs[0])
    link(cap.outputs[0], light.inputs["Color"])
    output = light.outputs[0]
    if not visible_sky:
        mix = node("MixShader", -230)
        ray = node("LightPath", -570, -710)
        link(ray.outputs["Is Camera Ray"], mix.inputs[0])
        link(output, mix.inputs[1])
        if surface.is_linked:
            link(surface.links[0].from_socket, mix.inputs[2])
        output = mix.outputs[0]
    link(output, surface)
    scene.world = world


def _material(slot, bsdf_name, sss, ao, group):
    # Slot-local override leaves shared meshes, cast materials and glTF map links intact.
    material = slot.material.copy()
    tree = material.node_tree
    shader = tree.nodes[bsdf_name]
    if sss:
        shader.inputs['Subsurface Weight'].default_value = sss[0]
        shader.inputs['Subsurface Scale'].default_value = sss[1]
    if ao:
        base = shader.inputs['Base Color']
        source = tree.nodes[group].inputs['Occlusion'].links[0].from_socket
        mix = tree.nodes.new("ShaderNodeMix")
        mix.location = shader.location.x - 245, shader.location.y + 180
        mix.label = "Mapped occlusion"
        mix.data_type = 'RGBA'
        mix.blend_type = 'MULTIPLY'
        mix.inputs['Factor'].default_value = ao
        if base.is_linked:
            tree.links.new(base.links[0].from_socket, mix.inputs[6])
        else:
            mix.inputs[6].default_value = base.default_value[:]
        tree.links.new(source, mix.inputs[7])
        tree.links.new(mix.outputs[2], base)
    slot.link = 'OBJECT'
    slot.material = material


def _volume(obj, density):
    material = bpy.data.materials.new("Kreelux local light")
    material["kreelux_local_volume"] = True
    tree = material.node_tree
    tree.nodes.clear()
    output = tree.nodes.new("ShaderNodeOutputMaterial")
    scatter = tree.nodes.new("ShaderNodeVolumeScatter")
    scatter.location = -250, 0
    scatter.inputs["Density"].default_value = density
    scatter.inputs["Anisotropy"].default_value = .35
    tree.links.new(scatter.outputs["Volume"], output.inputs["Volume"])
    obj.material_slots[0].link = "OBJECT"
    obj.material_slots[0].material = material


def _magic(scene: bpy.types.Scene) -> list[dict]:
    """Every lamp of magic_light.mjs with its brightness and place in the picture on each frame of its moment."""
    rows, now, fps = [], scene.frame_current, scene.render.fps / scene.render.fps_base
    for lamp in [o for o in scene.objects if "kreeluxMagic" in o]:
        _object(scene, lamp, "LIGHT")
        note = lamp["kreeluxMagic"]
        if abs(note["fps"] - fps) > 1e-3:
            raise ValueError(f"{lamp.name} was made for {note['fps']:g} fps, the scene has {fps:g}")
        up, hold, down = note["up"], note["hold"], note["down"]
        shares = {}
        for frame in range(note["start"], note["start"] + math.ceil((up + hold + down) * fps - 1e-6) + 1):
            t = (frame - note["start"]) / fps
            shares[frame] = max(0, min(1, t / up, (up + hold + down - t) / down))
        row = dict(lamp=lamp, power=note["power"], shares=shares, star=bool(note["star"]))
        if row["star"]:
            row.update(_in_picture(scene, lamp, note["size"], shares))
        rows.append(row)
    if rows:
        scene.frame_set(now)
    return rows


def _in_picture(scene: bpy.types.Scene, lamp: bpy.types.Object, size: float, shares: dict[int, float]) -> dict:
    """Where the lamp is in the picture on each frame, how large the thing is there, and what stands before it."""
    places, seen_by, peak = {}, {}, max(shares, key=shares.get)
    for frame in (*shares, peak):  # the brightest frame again at the end, to measure there
        scene.frame_set(frame)
        camera, spot = scene.camera, lamp.matrix_world.translation.copy()
        if camera is None:
            raise ValueError(f"{lamp.name} needs the shot's camera for its star")
        x, y, depth = world_to_camera_view(scene, camera, spot)
        places[frame], seen_by[frame] = (x, y, 0), camera if depth > 0 else None
    if depth <= 0 or not (0 <= x <= 1 and 0 <= y <= 1):
        raise ValueError(f"{lamp.name} is outside the picture of {camera.name} at frame {peak}")
    eye, up = camera.matrix_world.translation, camera.matrix_world.col[1].to_3d().normalized()
    way = spot - eye
    hit, _, _, _, front, _ = scene.ray_cast(bpy.context.evaluated_depsgraph_get(), eye, way,
                                            distance=max(0, way.length - size))
    # The compositor draws over everything: no glow or star in another shot, or with the lamp behind the camera.
    glow = {frame: share if seen_by[frame] == camera else 0 for frame, share in shares.items()}
    return dict(places=places, glow=glow, width=world_to_camera_view(scene, camera, spot + up * size).y - y,
                behind=front.name if hit and not front.get("kreeluxParticle") else None)


def _flare(scene: bpy.types.Scene, row: dict) -> None:
    """Add a glow and a star with four arms to the finished picture, round the lamp alone: white snow stays as it is."""
    from build_sky import _haze_tree
    tree = _haze_tree(scene)
    picture = next(n for n in tree.nodes if n.type == "GROUP_OUTPUT" and n.is_active_output).inputs["Image"]

    def made(kind: str, *values, **props) -> bpy.types.Node:
        node = tree.nodes.new(kind)
        for key, value in props.items():
            setattr(node, key, value)
        for socket, value in zip(node.inputs, values):
            if isinstance(value, bpy.types.NodeSocket):
                tree.links.new(value, socket)
            else:
                socket.default_value = value
        return node

    def vector(operation: str, *values, out: int = 0) -> bpy.types.NodeSocket:
        return made("ShaderNodeVectorMath", *values, operation=operation).outputs[out]

    def number(operation: str, *values) -> bpy.types.NodeSocket:
        return made("ShaderNodeMath", *values, operation=operation, use_clamp=operation == "SUBTRACT").outputs[0]

    where = made("CompositorNodeImageCoordinates", picture.links[0].from_socket)
    centre = made("ShaderNodeVectorMath", where.outputs["Normalized"], operation="SUBTRACT")
    aspect = scene.render.resolution_x / scene.render.resolution_y
    spot = vector("MULTIPLY", centre.outputs[0], (aspect, 1, 0))
    glow = number("SUBTRACT", 1, number("DIVIDE", vector("LENGTH", spot, out=1), GLOW * row["width"]))
    # Each arm fades along its own axis and is thin across the other.
    away = vector("ABSOLUTE", spot)
    along = vector("MAXIMUM", vector("SUBTRACT", (1, 1, 1), vector("DIVIDE", away, (STAR,) * 3)), (0, 0, 0))
    thin = vector("DIVIDE", away, (THIN,) * 3)
    across = made("ShaderNodeSeparateXYZ", vector("DIVIDE", (1, 1, 1), vector("MULTIPLY_ADD", thin, thin, (1, 1, 1))))
    across = made("ShaderNodeCombineXYZ", across.outputs[1], across.outputs[0]).outputs[0]
    star = vector("DOT_PRODUCT", vector("MULTIPLY", along, along), across, out=1)
    share = made("ShaderNodeValue").outputs[0]
    for frame, place in row["places"].items():
        for socket, value in ((centre.inputs[1], place), (share, row["glow"][frame])):
            socket.default_value = value
            socket.keyframe_insert("default_value", frame=frame)
    # The arms are paler than the glow, or they are lost on a bright wall.
    for shape, power, strength, pale in ((glow, 3, 1, 0), (star, 1, 6, .35)):
        light = number("MULTIPLY", number("MULTIPLY", number("POWER", shape, power), strength), share)
        add = made("ShaderNodeMix", data_type="RGBA", blend_type="ADD")
        tree.links.new(light, add.inputs[0])
        tree.links.new(picture.links[0].from_socket, add.inputs[6])
        add.inputs[7].default_value = (*(c + (1 - c) * pale for c in row["lamp"].data.color), 1)
        tree.links.new(add.outputs[2], picture)
    scene.render.use_compositing = True


def _light(scene: bpy.types.Scene, row: dict) -> None:
    lamp = row["lamp"]
    if lamp.data.users > 1:
        lamp.data = lamp.data.copy()
    lamp.data.use_shadow = False
    lamp.data.shadow_soft_size = lamp["kreeluxMagic"]["size"] / 2
    for frame, share in row["shares"].items():
        lamp.data.energy = 4 * math.pi * row["power"] * share  # candela of Three.js to watts
        lamp.data.keyframe_insert("energy", frame=frame)
    if row["star"]:
        _flare(scene, row)


def apply(scene, *, hdri=None, visible_sky=False, strength=.35, rotation=0., soft_key=None,
          subsurface=(), occlusion=(), planes=(), volumes=(), exposure=None):
    """Run once before fast_eevee_scene.configure_scene on a fresh Step 11 import.

    hdri is a local EXR/HDR file. Rotate about Z in radians. Keep the approved sky
    on camera unless visible_sky is true. soft_key is the approved Sun object.
    subsurface rows: (mesh, slot, weight, scale in metres). occlusion rows:
    (mesh, slot, strength) for glTF mapped AO parked at the importer's output.
    planes: (world position, world normal, half extent). volumes: (dedicated
    closed mesh, density). exposure is an optional AgX adjustment in stops.
    The lamps of magic_light.mjs are found by themselves and get their keys, glow and star.
    No other animation, transforms, geometry or global volume are authored here.
    """
    if hdri is not None:
        path = Path(hdri).expanduser().resolve()
        if path.suffix.lower() not in ('.hdr', '.exr') or not path.is_file():
            raise ValueError("Supply a local .hdr or .exr sky")
        _number(strength, "sky strength", positive=True)
        _number(rotation, "sky rotation")
        if type(visible_sky) is not bool:
            raise ValueError("visible_sky must be a boolean")
    if exposure is not None:
        if _number(exposure, "exposure", maximum=32) < -32:
            raise ValueError("Exposure below -32 stops")
    if soft_key is not None:
        _object(scene, soft_key, "LIGHT")
        if soft_key.data.type != "SUN":
            raise ValueError("Supply the shot's Sun key for soft shadows")
    fog = {}
    for obj, density in volumes:
        _object(scene, obj, "MESH")
        if len(obj.material_slots) != 1 or obj in fog:
            raise ValueError("Use a dedicated closed proxy with one slot per volume")
        _closed(obj)
        fog[obj] = _number(density, "scatter density", positive=True)

    mirrors = []
    for point, normal, half in planes:
        point, normal = Vector(point), Vector(normal)
        if (len(point) != 3 or len(normal) != 3 or not normal.length
                or not all(math.isfinite(v) for v in (*point, *normal))):
            raise ValueError("Supply a finite point and nonzero normal for each plane")
        mirrors.append((point, normal.normalized(), _number(half, "probe extent", positive=True)))

    surfaces = {}
    for obj, index, weight, scale in subsurface:
        surfaces.setdefault((obj, index), {})["sss"] = (
            _number(weight, "SSS weight", positive=True, maximum=1),
            _number(scale, "SSS scale", positive=True))
    for obj, index, amount in occlusion:
        surfaces.setdefault((obj, index), {})["ao"] = _number(amount, "AO strength", positive=True, maximum=1)
    edits = []
    for (obj, index), values in surfaces.items():
        _object(scene, obj, "MESH")
        if type(index) is not int or not 0 <= index < len(obj.material_slots) or obj in fog:
            raise ValueError(f"Invalid surface slot on {obj.name}")
        slot = obj.material_slots[index]
        tree = slot.material.node_tree if slot.material else None
        shaders = [n for n in tree.nodes if n.type == 'BSDF_PRINCIPLED'] if tree else []
        if len(shaders) != 1:
            raise ValueError(f"Expected one Principled shader on {obj.name}")
        shader = shaders[0]
        if 'sss' in values and any(shader.inputs[k].is_linked for k in ('Subsurface Weight', 'Subsurface Scale')):
            raise ValueError(f"Keep authored scattering on {obj.name}")
        groups = [n.name for n in tree.nodes if n.type == 'GROUP' and n.inputs.get('Occlusion')
                  and n.inputs['Occlusion'].is_linked]
        if 'ao' in values and len(groups) != 1:
            raise ValueError(f"Expected one mapped glTF Occlusion input on {obj.name}")
        edits.append((slot, shader.name, values.get('sss'), values.get('ao'), next(iter(groups), None)))
    magic = _magic(scene)

    if hdri is not None:
        _world(scene, path, visible_sky, strength, rotation)
    if soft_key is not None:
        if soft_key.data.users > 1:
            soft_key.data = soft_key.data.copy()
        soft_key.data.angle = math.radians(.53)
        soft_key["kreelux_soft_key"] = True
    if exposure is not None:
        scene.view_settings.exposure = exposure
    for edit in edits:
        _material(*edit)
    for obj, density in fog.items():
        _volume(obj, density)
    for row in magic:
        _light(scene, row)
    probes = []
    for point, normal, half in mirrors:
        data = bpy.data.lightprobes.new("Kreelux reflection", "PLANE")
        data.influence_distance = .5
        probe = bpy.data.objects.new(data.name, data)
        probe.location = point
        probe.rotation_euler = normal.to_track_quat('Z', 'Y').to_euler()
        probe.scale = (half, half, 1)
        scene.collection.objects.link(probe)
        probes.append(probe.name)
    return dict(surfaces=len(edits), probes=probes, volumes=len(fog), hdri=hdri is not None,
                soft_key=soft_key.name if soft_key else None, exposure=scene.view_settings.exposure,
                magic=[dict(lamp=r["lamp"].name, first=min(r["shares"]), last=max(r["shares"]), star=r["star"],
                            behind=r.get("behind")) for r in magic])

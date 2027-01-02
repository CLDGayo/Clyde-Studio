"""Prepare and inspect a Fast EEVEE shot in a background render process."""

from contextlib import contextmanager

import bpy
import numpy as np


TRIANGLE_BUDGET = 4_500_000
TEXTURE_LIMIT = 1024
LOOKS = ("fast", "reference", "photoreal")
SAMPLES = (4, 6, 8, 16)
MINECRAFT_PROFILES = {"kreelux-minecraft-hrr3-x64-v2", "kreelux-minecraft-hrr3-sp2-x64-v3"}
# Pinned so the traced tiers trace the same way in every blend (Blender 5.2 factory values).
REFERENCE_TRACING = dict(resolution_scale="2", trace_max_roughness=0.5, screen_trace_quality=0.25,
                         screen_trace_thickness=0.1, use_denoise=True)


def _layer_collections(root):
    for child in root.children:
        yield child
        yield from _layer_collections(child)


def _render_objects(layer):
    if layer.exclude or layer.collection.hide_render:
        return
    yield from layer.collection.objects
    for child in layer.children:
        yield from _render_objects(child)


@contextmanager
def apply_location_culling(scene, view_layer, names):
    """Exclude each approved collection and restore shot-local layer state."""
    if scene.view_layers.get(view_layer.name) != view_layer:
        raise ValueError(f"{view_layer.name} is not a view layer in {scene.name}")
    requested = set(names)
    matches = [
        layer for layer in _layer_collections(view_layer.layer_collection)
        if layer.collection.name in requested
    ]
    missing = requested - {layer.collection.name for layer in matches}
    if missing:
        raise ValueError(f"{scene.name}: unknown culling collections {sorted(missing)}")
    by_name = {}
    for layer in matches:
        collection = layer.collection
        if by_name.setdefault(collection.name, collection) != collection:
            raise ValueError(f"{scene.name}: culling collection {collection.name!r} matches multiple datablocks")

    window = bpy.context.window
    if window is None:
        raise RuntimeError("The Fast EEVEE helper requires Blender's background window context")
    previous_scene, previous_layer = window.scene, window.view_layer
    previous_layers = [(layer, layer.use) for layer in scene.view_layers]
    previous_excludes = [(layer, layer.exclude) for layer in matches]
    system = bpy.context.preferences.system
    previous_texture_limit = system.gl_texture_limit
    try:
        window.scene = scene
        window.view_layer = view_layer
        for layer, _ in previous_layers:
            layer.use = layer == view_layer
        for layer in matches:
            layer.exclude = True
        yield
    finally:
        if system.gl_texture_limit != previous_texture_limit:
            system.gl_texture_limit = previous_texture_limit
        for layer, excluded in reversed(previous_excludes):
            layer.exclude = excluded
        for layer, enabled in previous_layers:
            layer.use = enabled
        window.scene = previous_scene
        window.view_layer = previous_layer


def _disable_volumes():
    for owner in (*bpy.data.worlds, *bpy.data.materials):
        # Only the bounded scatter meshes from finish_fx survive a shot reset.
        if isinstance(owner, bpy.types.Material) and owner.get("kreelux_local_volume"):
            continue
        tree = owner.node_tree
        if tree is None:
            continue
        for node in tree.nodes:
            if node.type in {"OUTPUT_WORLD", "OUTPUT_MATERIAL"}:
                for link in tuple(node.inputs["Volume"].links):
                    tree.links.remove(link)

    for obj in bpy.data.objects:
        gas_domain = any(
            mod.type == "FLUID" and mod.fluid_type == "DOMAIN"
            and mod.domain_settings and mod.domain_settings.domain_type == "GAS"
            for mod in obj.modifiers
        )
        if obj.type == "VOLUME" or gas_domain:
            _mute_curves(obj, {"hide_render", "hide_viewport"})
            obj.hide_render = True
            obj.hide_viewport = True


def _action_bindings(animation):
    if animation.action is not None:
        yield animation.action, animation.action_slot
    strips = [strip for track in animation.nla_tracks for strip in track.strips]
    while strips:
        strip = strips.pop()
        if strip.type == "META":
            strips.extend(strip.strips)
        elif strip.type == "CLIP" and strip.action is not None:
            yield strip.action, strip.action_slot


def _mute_curves(owner, paths):
    """Neutralize only channels that could override the fixed render settings."""
    animation = owner.animation_data
    if animation is None:
        return
    for curve in animation.drivers:
        if curve.data_path in paths:
            curve.mute = True
    for action, slot in _action_bindings(animation):
        if slot is None:
            continue
        for layer in action.layers:
            for strip in layer.strips:
                if strip.type != "KEYFRAME":
                    continue
                bag = strip.channelbag(slot)
                if bag is not None:
                    for curve in bag.fcurves:
                        if curve.data_path in paths:
                            curve.mute = True


def check_format(*, resolution=(1080, 1920), look="photoreal"):
    """Reject a raster or look tier that configure_scene cannot apply."""
    if (not isinstance(resolution, (list, tuple)) or len(resolution) != 2
            or any(type(n) is not int or not 4 <= n <= 65536 or n % 2 for n in resolution)):
        # Blender clamps sizes below 4, and libx264 yuv420p needs even sizes.
        raise ValueError(f"Resolution must be two even pixel sizes from 4 to 65536, such as (1080, 1920), "
                         f"not {resolution!r}")
    if look not in LOOKS:
        raise ValueError(f"Look must be one of {LOOKS}, not {look!r}")


def _practicals(scene):
    """Allow only explicitly staged Minecraft practicals alongside the shadow key."""
    if scene.get("kreelux_minecraft_look") not in MINECRAFT_PROFILES:
        return set()
    names = set(scene.get("kreelux_practicals", ()))
    if len(names) > 3:
        raise ValueError("At most three Minecraft practical lights can cast shadows")
    for name in names:
        obj = scene.objects.get(name)
        if obj is None or obj.type != "LIGHT" or obj.data.type not in {"POINT", "SPOT"}:
            raise ValueError(f"Missing or invalid Minecraft practical light: {name}")
    return names


def configure_scene(scene, *, samples=8, shadow_key, fps=24, resolution=(1080, 1920), look="photoreal",
                    motion_blur=True):
    """Apply the proved preset to the in-memory scene after entering its culling context.

    The defaults are the series settings (user, 2026-12-10): 9:16, 24 fps, 8 samples (2026-12-11), photoreal, PNG frames.
    Kreelux water in the view layer is ray traced in every look.
    look="reference" adds ray-traced reflections and full-resolution shadows to "fast"; look="photoreal" also adds
    fast GI, softer shadows and a 180 degree motion blur, which motion_blur=False leaves out (film style). Depth of field belongs to the camera: camera_moves.set_focus.
    """
    if type(samples) is not int or samples not in SAMPLES:
        raise ValueError(f"Fast EEVEE samples must be one of {SAMPLES}, not {samples!r}")
    if type(fps) not in (float, int) or not 1 <= fps <= 32767:
        raise ValueError("Frame rate must be a Blender-compatible positive number")
    check_format(resolution=resolution, look=look)
    if bpy.context.scene != scene:
        raise ValueError(f"Activate {scene.name} before configuring its Fast EEVEE preset")
    visible = set(_render_objects(bpy.context.view_layer.layer_collection))
    key = scene.objects.get(shadow_key)
    if key is None or key.type != "LIGHT" or key not in visible or key.hide_render:
        raise ValueError(f"{scene.name}: shadow key {shadow_key!r} must be a renderable light")
    practicals = _practicals(scene) - {shadow_key}

    photoreal, full = look == "photoreal", look != "fast"
    wet = {obj: [bool(slot.material and slot.material.get("kreelux_water")) for slot in obj.material_slots]  # build_world.WATER_TAG
           for obj in visible if not obj.hide_render}
    for obj, slots in wet.items():
        if (slots and all(slots)) or (obj.type == "MESH" and obj.get("kreeluxParticle")):
            obj.visible_shadow = False  # Water looks solid and tiny particles stain faces.
    traced = full or any(map(any, wet.values()))
    render = scene.render
    render.engine = "BLENDER_EEVEE"
    render.resolution_x, render.resolution_y = resolution
    render.resolution_percentage = 100
    render.pixel_aspect_x = 1
    render.pixel_aspect_y = 1
    render.fps = round(fps)
    render.fps_base = render.fps / fps
    render.use_motion_blur = photoreal and motion_blur
    if render.use_motion_blur:
        render.motion_blur_shutter = 0.5
    render.use_simplify = True
    render.simplify_subdivision_render = 0
    render.use_sequencer = False
    render.use_border = False
    render.use_persistent_data = True
    render.use_file_extension = True
    render.use_overwrite = False
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGB"
    render.image_settings.color_depth = "8"

    eevee = scene.eevee
    eevee.taa_render_samples = samples
    eevee.use_raytracing = traced
    if traced:
        eevee.ray_tracing_method = "SCREEN"
        for name, value in REFERENCE_TRACING.items():
            setattr(eevee.ray_tracing_options, name, value)
    eevee.use_shadows = True
    eevee.shadow_resolution_scale = 1.0 if full else 0.5
    eevee.shadow_ray_count, eevee.shadow_step_count = (2, 8) if photoreal else (1, 2)
    if photoreal:
        eevee.use_fast_gi = True
        if scene.get("kreelux_minecraft_look") in MINECRAFT_PROFILES:
            eevee.fast_gi_method = "GLOBAL_ILLUMINATION"
        eevee.shadow_pool_size = "1024"  # 512 overflowed on a large set: missing shadows
    eevee.use_shadow_jitter_viewport = False
    eevee.use_volumetric_shadows = photoreal and any(
        slot.material and slot.material.get("kreelux_local_volume")
        for obj in wet for slot in obj.material_slots)
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"

    shadow_data = set()
    for name in practicals | {shadow_key}:
        obj = scene.objects[name]
        if obj.data.users - int(obj.data.use_fake_user) > 1:
            obj.data = obj.data.copy()
        shadow_data.add(obj.data)
    # Lights from instanced collections may not occur in scene.objects.
    for light in bpy.data.lights:
        _mute_curves(light, {"use_shadow", "use_shadow_jitter"})
        casts_shadow = light in shadow_data
        if light.use_shadow != casts_shadow:
            light.use_shadow = casts_shadow
        jitter = bool(photoreal and light == key.data and key.get("kreelux_soft_key"))
        if light.use_shadow_jitter != jitter:
            light.use_shadow_jitter = jitter
    # Subdivision level 0 alone leaves the stock Roblox rigs' custom normals, which shade their blocks lumpy.
    # Their own "Subdivs. Render" at 0 renders the same blocks with weighted normals, smooth at no extra cost.
    for rig in bpy.data.objects:
        settings = None if rig.pose is None else rig.pose.bones.get("Settings")
        if settings is not None and "Subdivs. Render" in settings:
            _mute_curves(rig, {'pose.bones["Settings"]["Subdivs. Render"]'})  # Select-all and I keys it.
            if settings["Subdivs. Render"] != 0:
                settings["Subdivs. Render"] = 0.0  # A float, as the rig stores it.
                rig.update_tag()

    _disable_volumes()
    system = bpy.context.preferences.system
    texture_limit = f"CLAMP_{TEXTURE_LIMIT}"
    if system.gl_texture_limit != texture_limit:
        system.gl_texture_limit = texture_limit


def _mesh_triangles(obj, counts):
    if obj.type == "MESH":
        mesh = obj.data
        pointer = mesh.as_pointer()
        if pointer not in counts:
            mesh.calc_loop_triangles()
            counts[pointer] = len(mesh.loop_triangles)
        return counts[pointer]
    if obj.type not in {"CURVE", "SURFACE", "FONT", "META"}:
        return 0
    pointer = obj.as_pointer()
    if pointer not in counts:
        mesh = obj.to_mesh()
        try:
            if mesh is None:
                return 0
            mesh.calc_loop_triangles()
            counts[pointer] = len(mesh.loop_triangles)
        finally:
            obj.to_mesh_clear()
    return counts[pointer]


class _RenderGraphProbe(bpy.types.RenderEngine):
    bl_idname = "KREELUX_RENDER_GRAPH_PROBE"
    bl_label = "Kreelux Render Graph Probe"
    bl_use_postprocess = False
    callback = None
    result = None
    failure = None
    visited = False

    def render(self, graph):
        probe = type(self)
        if probe.visited:
            return
        probe.visited = True
        try:
            probe.result = probe.callback(graph)
        except Exception as error:
            # Blender can report FINISHED when a Python callback fails.
            probe.failure = error


def evaluate_render_graph(scene, view_layer, callback):
    """Run a callback on the view layer's native render graph at the scene's current frame, without writing pixels.

    The scene need not be the context scene, but animated objects it shares with the context scene keep
    this frame's values until the next frame_set. The callback must return ordinary values. Evaluated
    Blender objects and the dependency graph belong to the native render and cannot be kept afterward.
    """
    if scene.view_layers.get(view_layer.name) != view_layer:  # Another scene's same-named layer can crash Blender.
        raise ValueError(f"{view_layer.name} is not a view layer in {scene.name}")
    engine, use_sequencer = scene.render.engine, scene.render.use_sequencer
    previous_layers = [(layer, layer.use) for layer in scene.view_layers]
    probe = _RenderGraphProbe
    bpy.utils.register_class(probe)
    try:
        probe.callback = callback
        probe.result = probe.failure = None
        probe.visited = False
        scene.render.engine = probe.bl_idname
        scene.render.use_sequencer = False
        for layer, _ in previous_layers:  # A background render ignores layer=... and renders every layer in use.
            layer.use = layer == view_layer
        # render(scene=...) first copies the context scene's frame into the named scene, so render from its own context.
        with bpy.context.temp_override(scene=scene, view_layer=view_layer):
            result = bpy.ops.render.render(scene=scene.name, layer=view_layer.name, write_still=False)
        if probe.failure is not None:
            raise probe.failure
        if result != {"FINISHED"} or not probe.visited:
            raise RuntimeError(f"Render graph probe did not complete for {scene.name}/{view_layer.name}")
        return probe.result
    finally:
        scene.render.engine = engine
        scene.render.use_sequencer = use_sequencer
        for layer, enabled in previous_layers:
            layer.use = enabled
        probe.callback = probe.result = probe.failure = None
        bpy.utils.unregister_class(probe)


def triangles_in_graph(graph, *, shadow_key=None):
    """Count all render-eligible triangles and instances in an existing render graph."""
    counts = {}
    triangles = 0
    shadow_lights = []
    practicals = _practicals(graph.scene) - {shadow_key} if shadow_key is not None else set()
    for item in graph.object_instances:
        if not item.show_self:
            continue
        obj = item.object
        triangles += _mesh_triangles(obj, counts)
        if shadow_key is not None and obj.type == "LIGHT" and obj.data.use_shadow:
            if obj.original.name in practicals:
                practicals.remove(obj.original.name)  # Reject a second instance.
                continue
            shadow_lights.append(obj.original.name)
    if shadow_key is not None and shadow_lights != [shadow_key]:
        raise ValueError(f"{graph.scene.name} f{graph.scene.frame_current}: expected one {shadow_key!r} shadow key, "
                         f"found {shadow_lights!r}")
    return triangles


def triangles_in_picture(graph: bpy.types.Depsgraph) -> int:
    """Count those of triangles_in_graph that reach into the camera's picture, also behind something else."""
    render, camera = graph.scene.render, graph.scene.camera.evaluated_get(graph)
    view = np.array(camera.calc_matrix_camera(graph, x=render.resolution_x, y=render.resolution_y)
                    @ camera.matrix_world.normalized().inverted())

    def beyond(matrix: np.ndarray, points: np.ndarray) -> np.ndarray:
        """For each point, which of the six sides of the picture it lies beyond."""
        x, y, z, w = (points @ matrix[:, :3].T + matrix[:, 3]).T
        return np.stack((x > w, x < -w, y > w, y < -w, z > w, z < -w), 1)

    counts, corners, inside = {}, {}, 0
    for item in graph.object_instances:
        obj = item.object
        if not item.show_self or not (triangles := _mesh_triangles(obj, counts)):
            continue
        matrix = view @ np.array(item.matrix_world)
        box = beyond(matrix, np.array(obj.bound_box))
        if box.all(0).any():
            continue
        if box.any() and obj.type == "MESH":  # ponytail: text and curves count whole once any of them shows
            mesh = obj.data
            if (key := mesh.as_pointer()) not in corners:
                points = np.empty(len(mesh.vertices) * 3, np.float32)
                mesh.vertices.foreach_get("co", points)
                index = np.empty(triangles * 3, np.int32)
                mesh.loop_triangles.foreach_get("vertices", index)
                corners[key] = points.reshape(-1, 3), index.reshape(-1, 3)
            points, index = corners[key]
            triangles -= int(beyond(matrix, points)[index].all(1).any(1).sum())
        inside += triangles
    return inside


def visible_triangles(scene, view_layer, *, shadow_key=None):
    """Count render-visible geometry, including render-only Geometry Nodes branches."""
    return evaluate_render_graph(scene, view_layer, lambda graph: triangles_in_graph(graph, shadow_key=shadow_key))

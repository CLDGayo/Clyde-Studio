"""Build a stylized exterior kit for an approved location and shot camera."""

import argparse
import math
from pathlib import Path
import random
import sys

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepreview_optics import SUN_RAY_TAG  # noqa: E402
from world_state import render_object_names  # noqa: E402


def material(name, color):
    result = bpy.data.materials.new(name)
    result.diffuse_color = (*color, 1)
    result.use_nodes = True
    shader = result.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*color, 1)
    shader.inputs['Roughness'].default_value = .82
    return result


def mesh_object(collection, name, verts, faces, surface):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    mesh.materials.append(surface)
    return obj


def sky_world(name):
    world = bpy.data.worlds.new(name)
    world.use_nodes = True
    nodes, links = world.node_tree.nodes, world.node_tree.links
    separate = nodes.new('ShaderNodeSeparateXYZ')
    links.new(nodes.new('ShaderNodeTexCoord').outputs['Normal'], separate.inputs[0])
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].color = (0.39, 0.67, 0.97, 1)
    ramp.color_ramp.elements[1].position = 0.76
    ramp.color_ramp.elements[1].color = (0.025, 0.20, 0.66, 1)
    links.new(separate.outputs['Z'], ramp.inputs[0])
    links.new(ramp.outputs[0], nodes.get('Background').inputs['Color'])
    return world


def configure_glare(scene):
    tree = scene.compositing_node_group
    if tree is None:
        tree = bpy.data.node_groups.new('Living World Picture', 'CompositorNodeTree')
        scene.compositing_node_group = tree
        tree.interface.new_socket(name='Image', in_out='OUTPUT', socket_type='NodeSocketColor')
        source = tree.nodes.new('CompositorNodeRLayers')
        output = tree.nodes.new('NodeGroupOutput')
        tree.links.new(source.outputs['Image'], output.inputs['Image'])
    output = next((n for n in tree.nodes if n.type == 'GROUP_OUTPUT' and n.is_active_output), None)
    picture = output.inputs.get('Image') if output else None
    if picture is None or not picture.is_linked:
        raise ValueError('Connect the approved compositor picture to its Image output before adding glare')
    if tree.users > 1:
        tree = tree.copy()
        scene.compositing_node_group = tree
        output = tree.nodes[output.name]
        picture = output.inputs['Image']
    source = picture.links[0].from_socket
    if source.node.label != 'Kreelux Sun Glare':
        glare = tree.nodes.new('CompositorNodeGlare')
        glare.label = 'Kreelux Sun Glare'
        glare.inputs['Type'].default_value = 'Fog Glow'
        glare.inputs['Strength'].default_value = 0.2
        tree.links.new(source, glare.inputs['Image'])
        tree.links.new(glare.outputs['Image'], picture)
    scene.render.compositor_device = 'GPU'


def sun_light(collection, name, location, direction, energy, color, shadow):
    data = bpy.data.lights.new(name, 'SUN')
    data.energy, data.color, data.use_shadow = energy, color, shadow
    data.use_shadow_jitter = False
    obj = bpy.data.objects.new(name, data)
    collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    return obj


def cloud_layer(collection, origin, forward, right, reach, surface, rng):
    for index in range(6):
        position = (origin + forward * rng.uniform(.42, .68) * reach
                    + right * (index - 2.5) * reach * .19
                    + Vector((0, 0, reach * rng.uniform(.19, .32))))
        data = bpy.data.meshes.new(f'Cloud {index + 1:02}')
        geometry = bmesh.new()
        for puff in range(5):
            result = bmesh.ops.create_uvsphere(geometry, u_segments=18, v_segments=12, radius=1)
            radius = reach * rng.uniform(.024, .045)
            for vert in result['verts']:
                vert.co.x = vert.co.x * radius + puff * reach * .019
                vert.co.y *= radius * .73
                vert.co.z = vert.co.z * radius * .55 + reach * rng.uniform(-.001, .001)
        geometry.to_mesh(data)
        geometry.free()
        data.materials.append(surface)
        for face in data.polygons:
            face.use_smooth = True
        obj = bpy.data.objects.new(data.name, data)
        collection.objects.link(obj)
        obj.location = position


def ray_surface():
    mat = bpy.data.materials.new('Soft additive sunlight')
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    transparent = nodes.new('ShaderNodeBsdfTransparent')
    emission = nodes.new('ShaderNodeEmission')
    emission.inputs['Color'].default_value = (1, .75, .40, 1)
    multiply = nodes.new('ShaderNodeMath')
    multiply.operation = 'MULTIPLY'
    multiply.inputs[1].default_value = .13
    coords = nodes.new('ShaderNodeTexCoord')
    separate = nodes.new('ShaderNodeSeparateXYZ')
    fade = nodes.new('ShaderNodeValToRGB')
    for element in fade.color_ramp.elements:
        element.color = (0, 0, 0, 1)
    fade.color_ramp.elements.new(.5).color = (1, 1, 1, 1)
    add = nodes.new('ShaderNodeAddShader')
    links.new(coords.outputs['UV'], separate.inputs[0])
    links.new(separate.outputs['X'], fade.inputs[0])
    end_fade = nodes.new('ShaderNodeValToRGB')
    for element in end_fade.color_ramp.elements:
        element.color = (0, 0, 0, 1)
    end_fade.color_ramp.elements.new(.22).color = (1, 1, 1, 1)
    end_fade.color_ramp.elements.new(.68).color = (1, 1, 1, 1)
    beam_mask = nodes.new('ShaderNodeMath')
    beam_mask.operation = 'MULTIPLY'
    links.new(separate.outputs['Y'], end_fade.inputs[0])
    links.new(fade.outputs[0], beam_mask.inputs[0])
    links.new(end_fade.outputs[0], beam_mask.inputs[1])
    links.new(beam_mask.outputs[0], multiply.inputs[0])
    links.new(multiply.outputs[0], emission.inputs['Strength'])
    links.new(transparent.outputs[0], add.inputs[0])
    links.new(emission.outputs[0], add.inputs[1])
    links.new(add.outputs[0], nodes.get('Material Output').inputs['Surface'])
    return mat


def ray_cards(collection, origin, right, sunlight, view_position, reach):
    mat = ray_surface()
    for index in range(3):
        start = origin + right * (index - 1) * reach * .12 + sunlight * reach * .42
        end = start - sunlight * reach * .5
        width = sunlight.cross(view_position - (start + end) / 2)
        if width.length < 1e-6:
            width = right.copy()
        width = width.normalized() * reach * .012
        obj = mesh_object(collection, f'Sun Ray {index + 1}', [
            start - width * .25, start + width * .25, end + width, end - width,
        ], [(0, 1, 2, 3)], mat)
        obj[SUN_RAY_TAG] = True
        for loop, uv in zip(obj.data.uv_layers.new(name='Beam UV').data,
                            ((0, 0), (1, 0), (1, 1), (0, 1))):
            loop.uv = uv


def modular_run(collection, name, origin, forward, right, width, depth, count, rise, surface):
    verts, faces = [], []
    for index in range(-count, count + 1):
        low, high = index * depth, (index + 1) * depth
        z = index * rise
        offset = len(verts)
        verts.extend(origin + forward * distance + right * lateral + Vector((0, 0, z))
                     for distance, lateral in ((low, -width / 2), (low, width / 2),
                                               (high, width / 2), (high, -width / 2)))
        faces.append(tuple(offset + i for i in (0, 1, 2, 3)))
        if index > -count and rise:
            faces.append((offset - 1, offset - 2, offset + 1, offset))
    obj = mesh_object(collection, name, verts, faces, surface)
    obj['kreelux_module_depth_m'] = depth
    obj['kreelux_extent_m'] = count * depth
    return obj


def terrain_ridges(collection, origin, forward, right, reach, rng):
    for index, color in enumerate(((.17, .36, .35), (.24, .43, .41))):
        verts, faces = [], []
        layer = origin + forward * reach * (.58 + .13 * index)
        for section in range(13):
            point = layer + right * ((section - 6) * reach * .15)
            ridge = point + forward * reach * .055
            verts.extend((point, ridge + Vector((0, 0, reach * rng.uniform(.12, .30))),
                          ridge + forward * reach * .10))
            if section:
                a = section * 3
                faces.extend(((a - 3, a, a + 1, a - 2), (a - 2, a + 1, a + 2, a - 1)))
        mesh_object(collection, f'Steep Terrain {index + 1}', verts, faces,
                    material(f'Ridge {index + 1}', color))


def build_modular_set(scene, camera, *, name, origin=(0, 0, 0), forward=(0, 1),
                      kind='both', width=4, step_depth=.32, step_rise=.16,
                      minimum_run=30, focus_distance=12, seed=12, disable_shadows=()):
    """Build a location-owned kit sized beyond the approved camera's clipping volume."""
    if bpy.context.scene != scene:
        raise ValueError('Activate the working scene to build its modular set')
    if camera.type != 'CAMERA' or scene.objects.get(camera.name) != camera:
        raise ValueError('Supply an exact camera in the working scene')
    if kind not in ('road', 'stairs', 'both') or not name.strip() or bpy.data.collections.get(name):
        raise ValueError('Use a new location collection name and select road, stairs, or both')
    if not all(math.isfinite(v) and v > 0 for v in
               (width, step_depth, step_rise, minimum_run, focus_distance)):
        raise ValueError('Dimensions, minimum run, and focus distance must be positive and finite')
    origin = Vector(origin)
    forward = Vector((*forward, 0))
    if not forward.length or not all(math.isfinite(v) for v in (*origin, *forward)):
        raise ValueError('Specify a finite site origin and nonzero horizontal forward direction')
    forward.normalize()
    right = forward.cross(Vector((0, 0, 1)))
    graph = bpy.context.evaluated_depsgraph_get()
    evaluated = camera.evaluated_get(graph)
    camera_matrix = evaluated.matrix_world.normalized()
    eye = camera_matrix.translation.copy()
    data = evaluated.data
    if data.type not in {'PERSP', 'ORTHO'}:
        raise ValueError('The modular kit needs a perspective or orthographic camera')
    # Project the actual far corners, including portrait shift and orthographic scale.
    # Every calculated mesh endpoint lies outside the camera in the run-axis direction.
    depths = (data.clip_start, data.clip_end)
    corners = [corner * (depth / abs(corner.z)) if data.type == 'PERSP'
               else Vector((corner.x, corner.y, -depth))
               for corner in data.view_frame(scene=scene) for depth in depths]
    extent = max(abs((camera_matrix @ corner - origin).dot(forward)) for corner in corners)
    span = max(minimum_run, extent + 2 * max(width, step_depth))
    roads, steps = math.ceil(span / 4), math.ceil(span / step_depth)
    module_count = max(roads if kind != 'stairs' else 0, steps if kind != 'road' else 0)
    if module_count > 15000:
        raise ValueError('Camera clip requires over 30,000 kit modules; tighten its approved clipping range')
    render_names = render_object_names(bpy.context.view_layer)
    existing_keys = {obj.name: obj for obj in scene.objects
                     if obj.type == 'LIGHT' and obj.name in render_names and not obj.hide_render
                     and obj.data.use_shadow}
    if set(disable_shadows) != existing_keys.keys():
        raise ValueError('Review and name the existing shadow lights to disable: ' +
                         (', '.join(sorted(existing_keys)) or 'none'))
    reach = data.clip_end
    if reach <= 2 * data.clip_start or reach < 10:
        raise ValueError('Use an exterior camera clip end of at least 10 m with usable depth')
    stage_forward = camera_matrix.to_quaternion() @ Vector((0, 0, -1))
    stage_forward.z = 0
    stage_forward = stage_forward.normalized() if stage_forward.length > 1e-6 else forward
    stage_right = stage_forward.cross(Vector((0, 0, 1)))
    horizon = Vector((eye.x, eye.y, origin.z))
    rng = random.Random(seed)

    configure_glare(scene)
    for obj in existing_keys.values():
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        obj.data.use_shadow = False
    collection = bpy.data.collections.new(name)
    scene.collection.children.link(collection)
    collection['kreelux_location'] = name
    if kind in ('road', 'both'):
        modular_run(collection, 'Modular Road', origin, forward, right, width, 4,
                    roads, 0, material('Blue gray asphalt', (.13, .16, .19)))
    if kind in ('stairs', 'both'):
        offset = right * width * 1.45 if kind == 'both' else Vector()
        modular_run(collection, 'Modular Stairs', origin + offset, forward, right, width,
                    step_depth, steps, step_rise, material('Pale stone stair tread', (.50, .48, .40)))
    cloud_layer(collection, horizon, stage_forward, stage_right, reach, material('White clouds', (.9, .93, 1)), rng)
    terrain_ridges(collection, horizon, stage_forward, stage_right, reach, rng)
    sunlight = (-stage_right * .52 - stage_forward * .20 + Vector((0, 0, .82))).normalized()
    key = sun_light(collection, 'Living World Sun', origin + sunlight * 20,
                -sunlight, 2.5, (1, .87, .68), True)
    key.data.angle = math.radians(1.2)
    sun_light(collection, 'Living World Cool Fill', origin,
              stage_right * .65 + stage_forward * .2 + Vector((0, 0, -.72)),
              .36, (.55, .71, 1), False)
    ray_cards(collection, origin, stage_right, sunlight, eye, reach)
    scene.world = sky_world(f'{name} Blue Sky')
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.use_motion_blur = False
    scene.render.use_simplify = True
    scene.render.simplify_subdivision_render = 0
    scene.eevee.taa_render_samples = 4
    scene.eevee.use_raytracing = False
    scene.eevee.use_shadows = True
    scene.eevee.shadow_resolution_scale = 0.5
    scene.eevee.shadow_ray_count = 1
    scene.eevee.shadow_step_count = 2
    scene.eevee.use_shadow_jitter_viewport = False
    scene.eevee.use_volumetric_shadows = False
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    if camera.data.users > 1:
        camera.data = camera.data.copy()
    camera.data.dof.focus_object = None
    camera.data.dof.use_dof = True
    camera.data.dof.focus_distance = focus_distance
    camera.data.dof.aperture_fstop = 5.6
    return collection, key


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name', required=True)
    parser.add_argument('--camera', required=True)
    parser.add_argument('--kind', choices=('road', 'stairs', 'both'), default='both')
    parser.add_argument('--origin', nargs=3, type=float, default=(0, 0, 0))
    parser.add_argument('--forward', nargs=2, type=float, default=(0, 1))
    parser.add_argument('--minimum-run', type=float, default=30)
    parser.add_argument('--focus-distance', type=float, default=12)
    parser.add_argument('--disable-shadow', action='append', default=[], metavar='LIGHT')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    output = args.output.expanduser().resolve()
    if output.exists() or output.suffix != '.blend':
        parser.error('Choose a new .blend output for the builder')
    scene = bpy.context.scene
    camera = scene.objects.get(args.camera)
    if camera is None:
        parser.error(f'Unknown camera {args.camera!r} in {scene.name}')
    collection, key = build_modular_set(
        scene, camera, name=args.name, origin=args.origin, forward=args.forward, kind=args.kind,
        minimum_run=args.minimum_run, focus_distance=args.focus_distance, disable_shadows=args.disable_shadow)
    bpy.ops.wm.save_as_mainfile(filepath=str(output))
    print(f'Render setup: {collection.name}; shadow key: {key.name}')


if __name__ == '__main__':
    main()

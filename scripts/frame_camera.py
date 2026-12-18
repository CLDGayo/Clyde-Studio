"""Fit a Blender perspective or orthographic camera to evaluated target bounds."""

import argparse
import math
from pathlib import Path
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector


def target_bounds(depsgraph, targets):
    """Collect points from exact objects, collections, and rendered placements."""
    names = set()
    for target in targets:
        if isinstance(target, bpy.types.Collection):
            names.update(obj.name for obj in target.all_objects)
        else:
            names.add(target.name)
            names.update(child.name for child in target.children_recursive)
    points = []
    for instance in depsgraph.object_instances:
        obj = instance.object
        belongs = obj.original.name in names or (
            instance.parent is not None and instance.parent.original.name in names
        )
        if not belongs or obj.type in {'CAMERA', 'LIGHT', 'ARMATURE'} or obj.hide_render:
            continue
        matrix = instance.matrix_world
        if obj.type == 'EMPTY':
            if not obj.is_instancer:
                points.append(matrix.translation.copy())
        elif instance.show_self and obj.visible_camera and not obj.is_holdout:
            points.extend(matrix @ Vector(corner) for corner in obj.bound_box)
    if not points:
        raise ValueError('The chosen targets have no evaluated picture bounds.')
    return points


def action_trace(scene, camera, subject, reference, frames, *, view_layer=None):
    """Project two witness origins through a shot. Top-left is (0, 0), down is positive.

    Compare subject travel with travel relative to a landmark or hand. This diagnoses
    camera tracking and crop, not occlusion, captions or the quality of the performance.
    """
    frames = list(frames)
    if (len(frames) < 2 or any(type(f) is not int for f in frames)
            or any(b <= a for a, b in zip(frames, frames[1:]))):
        raise ValueError('Supply at least two increasing frame numbers within one shot.')
    layer = view_layer or (bpy.context.view_layer if scene == bpy.context.scene else scene.view_layers[0])
    if (camera.type != 'CAMERA' or camera.data.type not in {'PERSP', 'ORTHO'}
            or any(layer.objects.get(o.name) != o for o in (camera, subject, reference))):
        raise ValueError('Use the shot view layer, a perspective or orthographic camera and two bound witnesses.')
    saved = scene.frame_current, scene.frame_subframe, scene.camera
    samples, outside = [], []
    with bpy.context.temp_override(scene=scene, view_layer=layer):
        try:
            for f in frames:
                scene.frame_set(f)
                graph = bpy.context.evaluated_depsgraph_get()
                cam = camera.evaluated_get(graph)
                points = [world_to_camera_view(scene, cam, obj.evaluated_get(graph).matrix_world.translation)
                          for obj in (subject, reference)]
                if any(not (0 <= p.x <= 1 and 0 <= p.y <= 1
                            and cam.data.clip_start <= p.z <= cam.data.clip_end) for p in points):
                    outside.append(f)
                a, b = [(p.x, 1.0 - p.y) for p in points]
                samples.append(dict(frame=f, subject=a, reference=b))
        finally:
            scene.frame_set(saved[0], subframe=saved[1])
            if scene.camera != saved[2]:
                scene.camera = saved[2]

    def delta(key):
        return tuple(end - start for start, end in zip(samples[0][key], samples[-1][key]))

    travel = delta('subject')
    relative = tuple(a - b for a, b in zip(travel, delta('reference')))
    return dict(samples=samples, outside=outside, subject_delta=travel, relative_delta=relative)


def framed_transform(scene, camera, points, view_from, *, margin=0.10):
    """Return the camera world transform and orthographic scale, when applicable."""
    if camera.type != 'CAMERA' or camera.data.type not in {'PERSP', 'ORTHO'}:
        raise ValueError('Expected a perspective or orthographic Blender camera.')
    if not points or not math.isfinite(margin) or not 0 <= margin < 0.5:
        raise ValueError('Supply target points and a per-edge margin in [0, 0.5).')
    direction = Vector(view_from)
    if len(direction) != 3 or not all(math.isfinite(value) for value in direction) or direction.length == 0:
        raise ValueError('View direction must be a nonzero finite XYZ vector from the target to the camera.')
    rotation = (-direction).to_track_quat('-Z', 'Y')
    orientation = rotation.to_matrix()
    # Center in camera axes, so tilted shots do not leave more room on one side.
    provisional = [orientation.transposed() @ point for point in points]
    local_center = Vector(tuple((min(p[i] for p in provisional) + max(p[i] for p in provisional)) / 2
                                for i in range(3)))
    points_local = [point - local_center for point in provisional]
    view = camera.data.view_frame(scene=scene)
    clip_start = camera.data.clip_start
    room = 1 - 2 * margin
    padding = max(clip_start * 0.001, 1e-6)
    scale = None
    if camera.data.type == 'ORTHO':
        old_scale = camera.data.ortho_scale
        axes = [[point[i] / old_scale for point in view] for i in range(2)]
        size = [max(axis) - min(axis) for axis in axes]
        midpoint = [(max(axis) + min(axis)) / 2 for axis in axes]
        required = [2 * max(abs(point[i]) for point in points_local) / (room * size[i]) for i in range(2)]
        scale = max(*required, 1e-4)
        distance = max(point.z for point in points_local) + max(clip_start + padding, 1.0)
        offset = (-midpoint[0] * scale, -midpoint[1] * scale, distance)
    else:
        axes = [[point[i] / -point.z for point in view] for i in range(2)]
        midpoint = [(max(axis) + min(axis)) / 2 for axis in axes]
        half_size = [(max(axis) - min(axis)) * room / 2 for axis in axes]
        distance = max(
            point.z + max(clip_start, *(abs(point[i] + midpoint[i] * point.z) / half_size[i]
                                        for i in range(2)))
            for point in points_local
        ) + padding
        offset = (-midpoint[0] * distance, -midpoint[1] * distance, distance)
    if distance - min(point.z for point in points_local) >= camera.data.clip_end:
        raise ValueError('The fitted picture crosses the camera far clip. Check the approved lens and clip range.')
    location = orientation @ (local_center + Vector(offset))
    return Matrix.Translation(location) @ rotation.to_matrix().to_4x4(), scale


def frame_camera(scene, camera, targets, *, view_from=(0, -1, 0.2), margin=0.10, depsgraph=None):
    """Apply a measured fit to an editable camera on the current frame."""
    depsgraph = depsgraph or bpy.context.evaluated_depsgraph_get()
    points = target_bounds(depsgraph, targets)
    matrix, scale = framed_transform(scene, camera, points, view_from, margin=margin)
    original_matrix, original_data = camera.matrix_world.copy(), camera.data
    original_scale = original_data.ortho_scale
    camera.matrix_world = matrix
    if scale is not None:
        if camera.data.users > 1:
            camera.data = camera.data.copy()
        camera.data.ortho_scale = scale
    depsgraph.update()
    active = camera.evaluated_get(depsgraph)
    tolerance = .0001
    for point in points:
        uv = world_to_camera_view(scene, active, point)
        if (margin - tolerance <= uv.x <= 1 - margin + tolerance
                and margin - tolerance <= uv.y <= 1 - margin + tolerance
                and active.data.clip_start <= uv.z <= active.data.clip_end):
            continue
        replacement = camera.data
        camera.data = original_data
        camera.data.ortho_scale = original_scale
        camera.matrix_world = original_matrix
        if replacement != original_data:
            bpy.data.cameras.remove(replacement)
        depsgraph.update()
        raise ValueError('Evaluated camera does not fit the target. Check its constraints, animation and parenting.')
    scene.camera = camera
    return camera


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--camera', required=True)
    parser.add_argument('--target', action='append', default=[])
    parser.add_argument('--collection', action='append', default=[])
    parser.add_argument('--view-from', type=float, nargs=3, default=(0, -1, 0.2))
    parser.add_argument('--margin', type=float, default=0.10)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args(argv)
    output = args.output.expanduser().resolve()
    if output.exists() or output.suffix != '.blend':
        parser.error('--output must be a new .blend file.')
    scene = bpy.context.scene
    camera = scene.objects.get(args.camera)
    if camera is None:
        camera = bpy.data.objects.new(args.camera, bpy.data.cameras.new(args.camera))
        scene.collection.objects.link(camera)
    try:
        targets = [scene.objects[name] for name in args.target]
        targets += [bpy.data.collections[name] for name in args.collection]
        frame_camera(scene, camera, targets, view_from=args.view_from, margin=args.margin)
    except (KeyError, ValueError) as error:
        parser.error(str(error))
    bpy.ops.wm.save_as_mainfile(filepath=str(output))


if __name__ == '__main__':
    main(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])

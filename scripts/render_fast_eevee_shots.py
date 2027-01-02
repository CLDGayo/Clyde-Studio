"""Inspect, benchmark, or export an approved cut directly from its picture scenes.

Run as a background Blender script with --plan, --output, and optionally
--mode export and --audio after Blender's `--` separator. The saved blend is read-only.

A cut built in Three.js names source.take, binding and transfer in its plan instead of an audit manifest. Its camera,
picture and stray-object findings are collected for finish_gate.py, which decides whether --mode export may run.
--mode preview renders that whole cut at a quarter of its size and 2 samples for the playback review.
"""

import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from fnmatch import fnmatchcase
from fractions import Fraction
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from delivery_format import verify_format  # noqa: E402
from far_detail import Watch, far_detail, share_materials, stay_whole  # noqa: E402
from fast_eevee_scene import (  # noqa: E402
    SAMPLES,
    TRIANGLE_BUDGET,
    apply_location_culling,
    check_format,
    configure_scene,
    evaluate_render_graph,
    triangles_in_graph,
    triangles_in_picture,
)
from finish_gate import FinishBlocked, check as check_finish, runs, unjudged  # noqa: E402
from prepreview_audit import blueprint_approval_path, require_pass, visual_findings  # noqa: E402
from prepreview_framing import SURFACES, _bounds, _pictured_instances, _screen_rect  # noqa: E402
from production_blueprints import _read_json as read_json, _sha256 as file_sha256, verify_approval  # noqa: E402
from production_review import FINISH, verify_review  # noqa: E402
from targets import is_new  # noqa: E402
from three_workprint import inputs as take_inputs  # noqa: E402
from world_state import load_world_state, render_object_names  # noqa: E402


TIMED_FRAMES = 10
CAP_SECONDS = 14400
PREVIEW_SAMPLES = 2
STILLS = 8  # runs of at least this many frames in which nothing changes are drawn once; 0 draws every frame
FRAME_DIGITS = 6
# Blender's PNGs say sRGB. ffmpeg 9.1 copies that label onto the movie whatever -color_trc asks for, so the frames are
# relabelled here. setparams changes labels only, never the picture.
BT709 = ('scale=out_color_matrix=bt709:out_range=tv,'
         'setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv')


class OccupancyError(RuntimeError):
    def __init__(self, shot, frame, failures):
        self.evidence = dict(shot=shot, frame=frame, failures=[
            dict(entity_id=entity_id, detail=detail) for entity_id, detail in failures
        ])
        details = '. '.join(f'{entity_id}: {detail}' for entity_id, detail in failures)
        super().__init__(f'World occupancy failed in {shot} f{frame}: {details}')


class GeometryBudgetError(RuntimeError):
    def __init__(self, shot, frame, triangles):
        self.evidence = dict(shot=shot, frame=frame, triangles=triangles, limit=TRIANGLE_BUDGET)
        super().__init__(f'{shot} f{frame} exceeds the {TRIANGLE_BUDGET:,} evaluated triangle cap ({triangles:,}).')


def load_plan(path):
    plan = json.loads(path.read_text(encoding='utf-8'))
    preset = render_format(plan)
    blend = (path.parent / plan['source']['blend']).resolve(strict=True)
    if not bpy.app.background or not bpy.data.filepath or Path(bpy.data.filepath).resolve() != blend:
        raise ValueError('Start background Blender with the saved source.blend named in the plan.')
    start, end = plan['range_start'], plan['range_end']
    if any(type(frame) is not int for frame in (start, end)) or not 0 <= start <= end:
        raise ValueError('The approved range needs nonnegative inclusive integer frame bounds.')
    fps = plan.get('fps', 24)
    samples = plan.get('samples', 8)
    if type(fps) not in (int, float) or not math.isfinite(fps) or fps <= 0:
        raise ValueError('The approved frame rate must be positive and finite.')
    if type(samples) is not int or samples not in SAMPLES:
        raise ValueError(f'Samples must be one of {SAMPLES}, not {samples!r}.')

    shots = plan['shots']
    seen = set()
    next_start = start
    for shot in shots:
        shot_id, first, last = shot['id'], shot['start'], shot['end']
        if not isinstance(shot_id, str) or not shot_id or shot_id in seen:
            raise ValueError(f'Invalid or duplicate shot ID: {shot_id!r}')
        if any(type(frame) is not int for frame in (first, last)) or not first == next_start <= last <= end:
            raise ValueError(f'Gap, overlap, or bad frame range in {shot_id} at frame {next_start}.')
        seen.add(shot_id)
        next_start = last + 1

        scene = bpy.data.scenes.get(shot['scene'])
        if not scene or not scene.view_layers.get(shot['view_layer']):
            raise ValueError(f'{shot_id} needs an exact saved scene and view layer.')
        camera = scene.objects.get(shot['camera'])
        if not camera or camera.type != 'CAMERA':
            raise ValueError(f'{shot_id} needs an exact camera in {scene.name}.')
        if not scene.frame_start <= first <= last <= scene.frame_end:
            raise ValueError(f'{shot_id} is outside the saved timeline of {scene.name}.')
        effective_fps = scene.render.fps / scene.render.fps_base
        if not math.isclose(fps, effective_fps, rel_tol=0, abs_tol=1e-5):
            raise ValueError(f'{shot_id}: source FPS {effective_fps:g} differs from approved FPS {fps:g}.')
        raster = [scene.render.resolution_x, scene.render.resolution_y]
        if 'resolution' in preset and list(preset['resolution']) != raster:
            raise ValueError(f'{shot_id}: plan resolution {list(preset["resolution"])} differs from the {raster} '
                             f'raster saved in {scene.name}, which the prepreview audit reviewed. Save the scene '
                             'at the plan raster and audit again, or fix the plan.')
        # picture_scene hands the plan format to configure_scene on every render path.
        shot['render_format'] = preset
        culling = shot['cull_collections']
        if not isinstance(culling, list) or any(not isinstance(name, str) or not name.strip() for name in culling):
            raise ValueError(f'{shot_id} needs an explicit list of approved off-location collection names.')
        extra = shot.get('geometry_frames', [])
        if not isinstance(extra, list) or any(type(frame) is not int or not first <= frame <= last for frame in extra):
            raise ValueError(f'{shot_id} geometry_frames must be within the shot.')

    if next_start != end + 1:
        raise ValueError('The shots do not cover the entire approved range.')
    return plan, blend, fps, samples


def render_format(plan):
    """Return the optional plan raster and look; absent fields use configure_scene's defaults."""
    verify_format("render_plan", plan)
    preset = {key: plan[key] for key in ('resolution', 'look') if key in plan}
    check_format(**preset)
    return preset


def source_path(path, source, key):
    value = source.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'The render plan needs source.{key}.')
    return (path.parent / value).resolve(strict=True)


def verify_audit_routes(plan_path, plan, blend, ledger_path, fps, mode):
    manifest_path = source_path(plan_path, plan['source'], 'audit_manifest')
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes)
    verify_format("manifest", manifest, against=plan)
    if (source_path(manifest_path, manifest['source'], 'blend') != blend
            or source_path(manifest_path, manifest['source'], 'world_state') != ledger_path
            or manifest['fps'] != fps):
        raise ValueError('The render plan must use the blend, ledger, and FPS from its audit manifest.')
    original = {shot['id']: shot for shot in manifest['shots']}
    if len(original) != len(manifest['shots']):
        raise ValueError('The audit manifest contains duplicate shots.')
    fields = ('start', 'end', 'scene', 'view_layer', 'camera', 'scene_block_id')
    for shot in plan['shots']:
        approved = original.get(shot['id'])
        if (approved is None or any(approved.get(key) != shot.get(key) for key in fields)
                or sorted(approved.get('cull_collections', [])) != sorted(shot['cull_collections'])):
            raise ValueError(f'{shot["id"]} does not match its audited picture route and culling.')
        for key in ('location', 'time_block'):
            if shot.get(key) is not None and shot[key] != approved.get(key):
                raise ValueError(f'{shot["id"]} does not match its audit manifest {key}.')
        for key in ('cast', 'cue_map', 'face_actions', 'geometry', 'state', 'hero', 'near_plane_exemptions'):
            if key in approved:
                shot[key] = approved[key]
            else:
                shot.pop(key, None)
        shot['audit'] = approved
    blueprint_path = blueprint_approval_path(manifest, manifest_path)
    if mode == 'export':
        if ([shot['id'] for shot in plan['shots']] != [shot['id'] for shot in manifest['shots']]
                or (plan['range_start'], plan['range_end']) != (manifest['range_start'], manifest['range_end'])):
            raise ValueError('Full export must match the whole range certified by its audit manifest.')
        if (manifest['range_start'], manifest['range_end']) != (manifest['full_start'], manifest['full_end']):
            raise ValueError('Final export requires the full cut and its reviewed climax checkpoint.')
        audit_directory = source_path(plan_path, plan['source'], 'audit_directory')
        prepreview = require_pass(manifest_path, audit_directory)
        review = require_pass(manifest_path, audit_directory, stage='review')
        verify_review(audit_directory, certified={'prepreview': prepreview, 'review': review})
    return manifest_path, hashlib.sha256(manifest_bytes).hexdigest(), blueprint_path


class NoLedger:
    """A Three.js cut whose world state is not mapped to Blender: its verified transfer says who is on stage."""

    def validate_culling(self, shot, _layer):
        if shot['cull_collections']:
            raise ValueError(f'{shot["id"]} can only cull collections named in a mapped source.world_state.')

    def check_frame(self, *_args, **_kwargs):
        return []


def verify_three_route(plan_path, plan, blend, fps, mode):
    """Bind the plan to its verified Three.js transfer. An export also needs its finish review and Step 12 record."""
    source = plan['source']
    # Everything in the plan that changes the picture: the export must match the preview that was reviewed.
    picture = dict(look=plan.get('look', 'photoreal'), world_state=source.get('world_state'),
                   added_objects=plan.get('added_objects', []),
                   shots=[{key: shot[key] for key in ('id', 'start', 'end', 'scene', 'view_layer', 'camera', 'shadow_key',
                                                      'cull_collections')} for shot in plan['shots']])
    take_path, binding_path, transfer_path = (source_path(plan_path, source, key) for key in ('take', 'binding', 'transfer'))
    take, _, hashes = take_inputs(take_path)
    verify_format('take', take, against=plan)
    binding, transfer = read_json(binding_path), read_json(transfer_path)
    staged = transfer_path.with_name('transfer.blend')
    if (any(binding.get(key) != value for key, value in dict(
            hashes, type='Blender binding evidence', blend_sha256=file_sha256(blend),
            transfer_sha256=file_sha256(transfer_path)).items()) or transfer['blend_sha256'] != file_sha256(staged)):
        raise ValueError('Run three_handoff.py verify on this saved finishing file before rendering it.')
    if (plan['range_start'], plan['range_end'], fps) != (take['start'], take['end'], take['fps']):
        raise ValueError('The render plan must cover the whole take at its frame rate.')
    with bpy.data.libraries.load(str(staged)) as (saved, _):
        known = {*saved.objects}
    added = picture['added_objects']  # approved dressing: exact names or * patterns
    if any(not pattern.strip('*?') for pattern in added):
        raise ValueError('Name the approved dressing in added_objects: a bare * would switch off the stray-object check.')
    strangers = {obj.name for obj in bpy.data.objects if obj.type in SURFACES and obj.name not in known
                 and not any(fnmatchcase(obj.name, pattern) for pattern in added)}
    for shot in plan['shots']:
        # One take shot may be split where its key light changes.
        owner = next((s for s in take['shots'] if s['start'] <= shot['start'] and shot['end'] <= s['end']), None)
        if owner is None or owner['camera'] != shot['camera']:
            raise ValueError(f'{shot["id"]} does not follow the shots and cameras of the take.')
        shot.update(take_shot=owner['id'], last_of_take_shot=shot['end'] == owner['end'], found=[], strangers=strangers,
                    preview=mode == 'preview')
    rows = None
    if mode == 'export':
        review_path = source_path(plan_path, source, 'finish_review')
        if review_path.name != FINISH:
            raise ValueError(f'source.finish_review must be the {FINISH} that Step 12 recorded.')
        review = check_finish(review_path, blend=blend, take=take_path)
        reviewed, rows = review['picture'] or {}, review['rows']
        if changed := [key for key, value in picture.items() if reviewed.get(key) != value]:
            raise ValueError(f'The plan changed after its preview was reviewed ({", ".join(changed)}). Preview and review it again.')
        verify_review(review_path.parent)
    if is_new(plan_path):
        events = read_json(take_path.parent / take['events'])['events'] if 'events' in take else ()
        for shot in plan['shots']:
            owner = next(s for s in take['shots'] if s['id'] == shot['take_shot'])
            if row := stay_whole(take, events, plan, owner, shot, rows or ()):
                shot['audit'] = row
        if 'audit' not in shot:
            print('Nothing far off gets lighter: list the palms of the cast (CLYDE_palmL) in the controls of the take.',
                  flush=True)
    return take_path, rows, picture


def trial_plan(plan, selection, frame):
    shot_id, camera_name = selection
    shot = next((row for row in plan['shots'] if row['id'] == shot_id), None)
    if shot is None:
        raise ValueError(f'Unknown camera-trial shot {shot_id!r}.')
    scene = bpy.data.scenes[shot['scene']]
    camera = scene.objects.get(camera_name)
    if camera is None or camera.type != 'CAMERA':
        raise ValueError(f'{shot_id} trial camera {camera_name!r} is missing from {scene.name}.')
    trial_frame = (shot['start'] + shot['end']) // 2 if frame is None else frame
    if type(trial_frame) is not int or not shot['start'] <= trial_frame <= shot['end']:
        raise ValueError(f'{shot_id} trial frame must lie inside that shot.')
    # The trial changes framing only. Preserve the original scene, layer, block, and culling.
    return {**plan, 'shots': [{**shot, 'camera': camera_name}]}, trial_frame


def benchmark_window(plan):
    shot = next((item for item in plan['shots'] if item['id'] == plan.get('benchmark_shot')), None)
    if shot is None:
        raise ValueError('Name one representative heavy shot in benchmark_shot.')
    first = plan.get('benchmark_start', shot['start'])
    if type(first) is not int or not shot['start'] <= first <= first + TIMED_FRAMES <= shot['end']:
        raise ValueError('The benchmark needs one warm-up and ten consecutive timed frames in the heavy shot.')
    return shot, first, first + TIMED_FRAMES


def mute_compositor_file_outputs(scene):
    root = scene.compositing_node_group
    if root is None:
        return
    groups = [root]
    visited = set()
    while groups:
        tree = groups.pop()
        pointer = tree.as_pointer()
        if pointer in visited:
            continue
        visited.add(pointer)
        for node in tree.nodes:
            if node.type == 'OUTPUT_FILE' and not node.mute:
                node.mute = True
            elif node.type == 'GROUP' and node.node_tree is not None:
                groups.append(node.node_tree)


@contextmanager
def picture_scene(shot, samples, fps, ledger):
    scene = bpy.data.scenes[shot['scene']]
    layer = scene.view_layers[shot['view_layer']]
    ledger.validate_culling(shot, layer)
    with apply_location_culling(scene, layer, shot['cull_collections']):
        camera = layer.objects.get(shot['camera'])
        if camera is None:
            raise ValueError(f'{shot["id"]} culls or excludes the planned camera.')
        original = scene.camera
        bindings = [(m, m.camera) for m in scene.timeline_markers if m.camera is not None]
        try:
            scene.frame_set(shot['start'])
            configure_scene(scene, samples=samples, shadow_key=shot['shadow_key'], fps=fps,
                            **shot.get('render_format', {}))
            scene.render.resolution_percentage = 25 if shot.get('preview') else 100
            if shot.get('preview'):
                # Each sample draws the whole scene again, so a quarter-size frame costs as much as a full one: Dad Dives
                # Into Lava took 4.0 s at 8 samples and 1.1 s at 2, with no difference to see at phone size.
                scene.eevee.taa_render_samples = PREVIEW_SAMPLES
            if 'take_shot' in shot:
                # Three.js tracks run on across a cut. Blur that only looks ahead keeps the old place out of the first frame.
                scene.render.motion_blur_position = 'START'
            mute_compositor_file_outputs(scene)
            # Editing a marker can reselect the scene camera. Always set the camera last.
            for marker, _ in bindings:
                marker.camera = None
            scene.camera = camera
            yield scene, layer
        finally:
            for marker, bound in bindings:
                marker.camera = bound
            scene.camera = original


def inspect_picture_frame(scene, layer, ledger, shot, frame, render_names, check_shadow_key):
    found = shot.get('found')  # a Three.js cut lists its findings for the finish review; an audited cut stops at one

    def inspect(graph):
        problems = ledger.check_frame(scene, layer, graph, shot, frame, render_names=render_names)
        if problems and found is None:
            raise OccupancyError(shot['id'], frame, problems)
        triangles = triangles_in_graph(graph, shadow_key=shot['shadow_key'] if check_shadow_key else None)
        if triangles > TRIANGLE_BUDGET:
            raise GeometryBudgetError(shot['id'], frame, triangles)
        findings = visual_findings(scene, graph, scene.camera, shot, frame)
        if found is not None:
            findings += [('WORLD_OCCUPANCY', detail, (entity_id,)) for entity_id, detail in problems]
            strays = set()
            if shot['strangers']:
                camera = scene.camera.evaluated_get(graph)
                inverse = camera.matrix_world.normalized().inverted_safe()
                strays = {item.object.original.name for item in _pictured_instances(graph, render_names)
                          if item.object.original.name in shot['strangers']
                          and _screen_rect(scene, camera, inverse, _bounds(item.object, item.matrix_world)) is not None}
            if strays:
                findings.append(('STRAY_OBJECT', 'Not in the Three.js transfer or the plan\'s added_objects.', strays))
            found.extend((shot['take_shot'], frame, code, detail, names) for code, detail, names in findings)
        elif findings:
            code, detail, names = findings[0]
            subjects = f" ({', '.join(names)})" if names else ""
            raise ValueError(f"{shot['id']} f{frame} {code}: {detail}{subjects}")
        return triangles, triangles_in_picture(graph) if check_shadow_key else None

    return evaluate_render_graph(scene, layer, inspect)


@contextmanager
def noting_changes():
    """Yield a set that collects what each frame change makes Blender work out again, until it is cleared.

    Other shots' cameras do not count: nothing draws them, and what follows one is worked out again itself."""
    kinds = set()

    def note(scene, graph):
        if graph.mode != 'VIEWPORT':  # a render's own graph is always new
            return
        spare = {part for obj in scene.objects if obj.type == 'CAMERA' and obj != scene.camera
                 for part in (obj, obj.data)}
        spare |= {part.animation_data.action for part in spare if part.animation_data}
        kinds.update(type(update.id).__name__ for update in graph.updates if update.id.original not in spare)

    bpy.app.handlers.frame_change_post.append(note)
    try:
        yield kinds
    finally:
        bpy.app.handlers.frame_change_post.remove(note)


def still_runs(first, last, changed):
    """(start, end) of each long run with no change on its frames or on the step after, so none is in their blur."""
    runs, start = [], None
    for frame in range(first, last + 1):
        still = frame > first and frame < last and not {frame, frame + 1} & changed
        if still and start is None:
            start = frame
        elif not still and start is not None:
            runs.append((start, frame - 1))
            start = None
    return [(a, b) for a, b in runs if STILLS and b - a + 1 >= STILLS]


def moves_unseen(scene):
    """Whether something may change with no sign of it at a frame change: film pictures, the compositor, the scene."""
    trees = [tree for tree in bpy.data.node_groups if tree.type == 'COMPOSITING']
    return (scene.animation_data is not None or any(image.source in ('MOVIE', 'SEQUENCE') for image in bpy.data.images)
            or any(tree.animation_data or any(node.type in ('TIME', 'SCENE_TIME', 'IMAGE', 'MOVIECLIP', 'SEQUENCER_STRIP_INFO')
                                              for node in tree.nodes) for tree in trees))


def inspect_geometry(plan, samples, fps, window, ledger, trial_frame=None):
    rows = []
    for shot in plan['shots']:
        first, last = shot['start'], shot['end']
        frames = {first, (first + last) // 2, last, *shot.get('geometry_frames', [])}
        if window is not None and shot is window[0]:
            frames.update(range(window[1], window[2] + 1))
        if trial_frame is not None:
            frames.add(trial_frame)
        with picture_scene(shot, samples, fps, ledger) as (scene, layer), noting_changes() as kinds:
            changed = set(range(first, last + 1)) if moves_unseen(scene) else set()
            render_names = render_object_names(layer)
            watch = shot['watch'] = Watch(scene, layer, shot)  # far_detail's, at no extra frame change
            for frame in range(first, last + 1):
                kinds.clear()
                start = time.perf_counter()
                scene.frame_set(frame)
                frame_set_seconds = time.perf_counter() - start
                watch.look()
                if kinds - {'Scene'}:  # the triangle probe marks the scene itself
                    changed.add(frame)
                start = time.perf_counter()
                triangles, pictured = inspect_picture_frame(scene, layer, ledger, shot, frame, render_names,
                                                            frame in frames)
                triangle_probe_seconds = time.perf_counter() - start
                if frame not in frames:
                    continue
                row = dict(shot=shot['id'], scene=scene.name, frame=frame, triangles=triangles,
                           triangles_in_picture=pictured,
                           frame_set_seconds=frame_set_seconds, triangle_probe_seconds=triangle_probe_seconds,
                           shadow_key=shot['shadow_key'], shadow_ray_count=scene.eevee.shadow_ray_count,
                           shadow_step_count=scene.eevee.shadow_step_count,
                           culled_collections=shot['cull_collections'], over_budget=False)
                rows.append(row)
            shot['still'] = still_runs(first, last, changed)
        most, inside = (max(row[key] for row in rows if row['shot'] == shot['id'])
                        for key in ('triangles', 'triangles_in_picture'))
        print(f'Triangles {shot["id"]}: {most:,} switched on, {inside:,} inside the picture', flush=True)
    return rows


def pixels(path):
    image = bpy.data.images.load(str(path))
    try:
        values = np.empty(len(image.pixels), np.float32)
        image.pixels.foreach_get(values)
        return values
    finally:
        bpy.data.images.remove(image)


def render_span(shot, first, last, output, samples, fps, ledger, *, still=()):
    """Render a range, and return how many of its frames were copied: the rest of each still run whose first,
    middle and last frames come out the same."""
    copied = 0
    with picture_scene(shot, samples, fps, ledger) as (scene, layer), far_detail(scene, layer, shot):
        scene.render.use_file_extension = True
        scene.render.use_overwrite = False
        scene.render.use_placeholder = False
        scene.render.filepath = str(output / ('#' * FRAME_DIGITS))
        verified = set()
        wrong = []

        def check_camera(current, *_):
            actual = current.camera.name if current.camera else None
            if (current.name, actual) != (shot['scene'], shot['camera']) and not wrong:
                wrong.append(f'{shot["id"]} f{current.frame_current}: expected {shot["scene"]}/{shot["camera"]}, '
                             f'rendered {current.name}/{actual}.')

        def written(current, *_):
            check_camera(current)
            verified.add(current.frame_current)

        def draw(start, end):
            scene.frame_start, scene.frame_end, scene.frame_step = start, end, 1
            scene.frame_set(start)
            # Blender swallows handler exceptions. Check the recorded result outside the callbacks.
            bpy.app.handlers.render_pre.append(check_camera)
            bpy.app.handlers.render_write.append(written)
            try:
                result = bpy.ops.render.render(animation=True, scene=scene.name)
            finally:
                bpy.app.handlers.render_pre.remove(check_camera)
                bpy.app.handlers.render_write.remove(written)
            if wrong:
                raise RuntimeError(wrong[0])
            if result != {'FINISHED'}:
                raise RuntimeError(f'{shot["id"]} stopped while rendering {start}–{end}.')
            for frame in range(start, end + 1):
                if frame not in verified:
                    raise RuntimeError(f'{shot["id"]} f{frame}: missing verified camera write.')

        for start, end in still:
            proof = [start, (start + end) // 2, end]
            for frame in proof:
                draw(frame, frame)
            picture, *others = (output / f'{frame:0{FRAME_DIGITS}d}.png' for frame in proof)
            if all(np.array_equal(pixels(picture), pixels(other)) for other in others):
                for frame in sorted(set(range(start, end + 1)) - set(proof)):
                    shutil.copyfile(picture, output / f'{frame:0{FRAME_DIGITS}d}.png')
                    verified.add(frame)
                    copied += 1
        if last == shot['end'] and shot.get('last_of_take_shot'):
            # Looking ahead from this frame would reach into the next shot, so it has no blur.
            blur, scene.render.use_motion_blur = scene.render.use_motion_blur, False
            draw(last, last)
            scene.render.use_motion_blur = blur
        draw(first, last)  # what exists by now is not drawn again
    for frame in range(first, last + 1):
        path = output / f'{frame:0{FRAME_DIGITS}d}.png'
        if not path.is_file() or path.stat().st_size == 0:
            raise RuntimeError(f'{shot["id"]} is missing frame {frame}: {path}')
    print(f'Rendered {shot["id"]} f{first}–{last}, {copied} of them copied from a still', flush=True)
    return copied


def project_seconds(timings, frame_count):
    if len(timings) != TIMED_FRAMES or any(not math.isfinite(t) or t <= 0 for t in timings):
        raise RuntimeError('The benchmark needs ten complete render-and-write timings.')
    return sum(timings) / TIMED_FRAMES * frame_count


def benchmark(window, frame_count, report, output, samples, fps, ledger):
    """Time the heavy shot. Its speed stands for that shot alone, so only shot_costs() can stop a film."""
    shot, first, last = window
    writes = []

    def record_write(_scene):
        writes.append(time.perf_counter())

    folder = output / 'benchmark'
    folder.mkdir()
    bpy.app.handlers.render_write.append(record_write)
    start = time.perf_counter()
    try:
        render_span(shot, first, last, folder, samples, fps, ledger)
    finally:
        bpy.app.handlers.render_write.remove(record_write)
    if len(writes) != TIMED_FRAMES + 1:
        raise RuntimeError('Blender did not report a completed PNG write for all benchmark frames.')
    timings = [last_write - previous for previous, last_write in zip(writes, writes[1:])]
    report['benchmark'] = dict(shot=shot['id'], warmup_frame=first, warmup_seconds=writes[0] - start,
                               timed_range=[first + 1, last], seconds_per_frame=timings,
                               projected_seconds=project_seconds(timings, frame_count), cap_seconds=CAP_SECONDS)


def encode(ffmpeg, folder, output, start, count, fps, audio):
    frame_rate = Fraction(fps).limit_denominator(1001)
    clip_seconds = float(count / frame_rate)
    temporary = output / 'video.partial.mp4'
    cmd = [ffmpeg, '-hide_banner', '-loglevel', 'error', '-xerror', '-nostdin', '-n',
           '-framerate', str(frame_rate), '-start_number', str(start),
           '-i', str(folder / f'%0{FRAME_DIGITS}d.png')]
    if audio is not None:
        cmd += ['-i', str(audio), '-map', '0:v:0', '-map', '1:a:0', '-af', 'apad', '-c:a', 'aac', '-b:a', '192k']
    # Never add frame-blending filters (minterpolate, tblend, framerate): each output frame is one render.
    # PNG is untagged RGB: convert and tag as BT.709, or HD players shift the colours.
    cmd += ['-t', f'{clip_seconds:.9f}', '-frames:v', str(count), '-fps_mode', 'cfr', '-vf', BT709,
            '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709',
            '-color_trc', 'bt709', '-color_range', 'tv',
            '-crf', '18', '-preset', 'fast', '-movflags', '+faststart', str(temporary)]
    subprocess.run(cmd, check=True)
    # A short PNG sequence can still produce a successful ffmpeg exit.
    probe = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-count_frames',
                            '-show_entries', 'stream=nb_read_frames', '-of', 'csv=p=0', str(temporary)],
                           capture_output=True, text=True, check=True)
    actual = probe.stdout.strip()
    if actual != str(count) or probe.stderr.strip():
        raise RuntimeError(f'Encoded {actual or "unknown"} of {count} frames. {probe.stderr.strip()}')
    result = output / 'video.mp4'
    temporary.rename(result)
    return result


def shot_rates(shots, output, samples, fps, ledger):
    """Seconds per frame in every shot, from up to six timed frames each, and the seconds each takes to load. One slow
    shot says nothing about the others: a dark bedroom that opened a film took twice as long per frame as the rest and
    stopped an export that fitted."""
    rates, loads = {}, {}
    for shot in shots:
        writes, times = [], []

        def written(_scene):
            writes.append(time.perf_counter())

        # In a shot of one or two frames both places are its first frame, and Blender draws no frame twice.
        for first in sorted({shot['start'] + int((shot['end'] - shot['start']) * share) for share in (0.2, 0.7)}):
            folder = output / 'speed' / f'{shot["id"]}_{first}'
            folder.mkdir(parents=True, exist_ok=True)
            writes.clear()
            bpy.app.handlers.render_write.append(written)
            began = time.perf_counter()
            try:
                render_span(shot, first, min(first + 3, shot['end']), folder, samples, fps, ledger)
            finally:
                bpy.app.handlers.render_write.remove(written)
            loads.setdefault(shot['id'], writes[0] - began)
            # The first frame also loads the shot. It counts only when the shot has no other.
            times += [b - a for a, b in zip(writes, writes[1:])] or [writes[0] - began]
        rates[shot['id']] = sum(times) / len(times)
        loads[shot['id']] = max(0.0, loads[shot['id']] - rates[shot['id']])
        print(f'Speed {shot["id"]}: {rates[shot["id"]]:.2f} s a frame, {loads[shot["id"]]:.1f} s to load', flush=True)
    return rates, loads


def project_cut(elapsed, done, rest):
    """Time spent plus the expected seconds of the rest, stretched when the finished shots ran slower than expected."""
    return elapsed + rest * max(1.0, elapsed / done if done else 1.0)


def shot_costs(shots, report):
    """Expected seconds of each shot: its own speed times its own frames, plus its loading. The heavy shot costs at least
    its benchmark speed: in a long take its worst part lies between the few frames timed for the others."""
    timed, loads = report['shot_rates'], report['shot_loads']
    benchmark_rate = report['benchmark']['projected_seconds'] / report['frame_count']
    heavy = report['benchmark'].get('shot')

    def costs(rates):
        return {shot['id']: rates[shot['id']] * (shot['end'] - shot['start'] + 1) + loads[shot['id']] for shot in shots}

    cost = costs({**timed, heavy: max(timed[heavy], benchmark_rate)} if heavy in timed else timed)
    total = report['forecast_seconds'] = sum(cost.values())
    if total > CAP_SECONDS:
        report['status'] = 'blocked_render_budget'
        note = '' if sum(costs(timed).values()) > CAP_SECONDS else (
            f'{heavy} counts at its benchmark speed, {benchmark_rate:.2f}s a frame. '
            'If only a part of it is that slow, give that part its own shot in the plan. ')
        raise RuntimeError(f'Every shot at its own measured speed needs {total:.0f}s, over the {CAP_SECONDS / 3600:g}-hour budget. '
                           f'{note}Ask the user before the full export.')
    return cost


def render_cut(shots, report, output, samples, fps, ledger):
    folder = output / 'frames'
    folder.mkdir()
    cost = shot_costs(shots, report)
    done, total = 0.0, sum(cost.values())
    start = time.perf_counter()
    complete = copied = 0
    for shot in shots:
        copied += render_span(shot, shot['start'], shot['end'], folder, samples, fps, ledger,
                              still=shot.get('still', ()))
        complete += shot['end'] - shot['start'] + 1
        elapsed = time.perf_counter() - start
        done += cost[shot['id']]
        projected = project_cut(elapsed, done, total - done)
        report['export_progress'] = dict(completed_frames=complete, elapsed_seconds=elapsed,
                                         updated_projection_seconds=projected, last_shot=shot['id'],
                                         copied_still_frames=copied)
        if projected > CAP_SECONDS:
            report['status'] = 'blocked_render_budget'
            raise RuntimeError(f'Actual shot timings put this export over the {CAP_SECONDS / 3600:g}-hour budget. '
                               'Completed PNGs are available for review. Ask the user before another render.')
    return folder


def write_report(path, report):
    temporary = path.with_suffix('.json.tmp')
    temporary.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


def run(plan_path, output, mode, audio, *, camera_trial=None, trial_frame=None):
    plan, blend, fps, samples = load_plan(plan_path)
    if (mode == 'trial') != (camera_trial is not None) or (trial_frame is not None and mode != 'trial'):
        raise ValueError('Use --camera-trial SHOT CAMERA and optional --trial-frame only in trial mode.')
    three = 'take' in plan['source']
    if mode == 'preview' and not three:
        raise ValueError('Use the guarded prepreview_audit.py preview for a cut with an audit manifest.')
    if three and 'world_state' not in plan['source']:
        ledger_path, ledger = None, NoLedger()
    else:
        ledger_path = source_path(plan_path, plan['source'], 'world_state')
        ledger = load_world_state(ledger_path, plan['shots'])
    rows = None
    if three:
        manifest_path, rows, picture = verify_three_route(plan_path, plan, blend, fps, mode)
        blueprint_path = source_path(plan_path, plan['source'], 'blueprint_approval')
        verify_approval(blueprint_path)
    else:
        manifest_path, _, blueprint_path = verify_audit_routes(plan_path, plan, blend, ledger_path, fps, mode)
    locked = {path: file_sha256(path) for path in (ledger_path, manifest_path, blueprint_path) if path}
    picture_plan = plan
    if camera_trial is not None:
        picture_plan, trial_frame = trial_plan(plan, camera_trial, trial_frame)
    movie = mode in ('export', 'preview')
    window = benchmark_window(plan) if movie or mode == 'benchmark' else None
    ffmpeg = shutil.which('ffmpeg') if movie else None
    if movie and not (ffmpeg and shutil.which('ffprobe')):
        raise RuntimeError('Install FFmpeg and FFprobe before starting an export.')
    if audio is not None and not (movie and audio.is_file()):
        raise ValueError('--audio must be an existing mix file for export or preview mode.')

    start, end = plan['range_start'], plan['range_end']
    frame_count = end - start + 1
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise FileExistsError(f'Choose an empty output directory: {output}')
    destination = output / 'fast_eevee_report.json'
    report = dict(status='running', mode=mode, blend=str(blend), fps=fps, samples=samples,
                  range_start=start, range_end=end, frame_count=frame_count, triangle_budget=TRIANGLE_BUDGET,
                  blueprint_approval=str(blueprint_path), blueprint_approval_sha256=locked[blueprint_path],
                  **render_format(plan))
    route = 'take' if three else 'audit_manifest'
    report.update({route: str(manifest_path), f'{route}_sha256': locked[manifest_path]})
    if ledger_path:
        report.update(world_state=str(ledger_path), world_state_sha256=locked[ledger_path])
    if three:
        report.update(blend_sha256=file_sha256(blend), picture=picture)
        if mode == 'preview':
            report['samples'] = PREVIEW_SAMPLES
    if camera_trial is not None:
        report['camera_trial'] = dict(shot=camera_trial[0], camera=camera_trial[1], frame=trial_frame)
    with destination.open('x', encoding='utf-8') as stream:
        json.dump(report, stream)
    preferences = bpy.context.preferences.system
    previous_texture_limit = preferences.gl_texture_limit
    try:
        if previous_texture_limit != 'CLAMP_1024':
            preferences.gl_texture_limit = 'CLAMP_1024'
        report['geometry'] = inspect_geometry(picture_plan, samples, fps, window, ledger, trial_frame)
        if any(file_sha256(path) != digest for path, digest in locked.items()):
            raise RuntimeError('The ledger, take, audit manifest, or blueprint receipt changed during preflight. Revalidate before rendering.')
        verify_approval(blueprint_path)
        if three:
            report['findings'] = runs(note for shot in picture_plan['shots'] for note in shot['found'])
            if rows is not None and (missed := unjudged(report['findings'], rows)):
                raise FinishBlocked(missed)
        report['occupancy_frames'] = sum(shot['end'] - shot['start'] + 1 for shot in picture_plan['shots'])
        report['shared_materials'] = share_materials(  # parsed first, so no name hides behind an escape
            ''.join(str(json.loads(path.read_text(encoding='utf-8'))) for path in (ledger_path, manifest_path) if path))
        if window is not None:
            # Finished films put their own benchmark() here, with exactly these seven arguments.
            benchmark(window, frame_count, report, output, samples, fps, ledger)
            write_report(destination, report)
            report['shot_rates'], report['shot_loads'] = shot_rates(plan['shots'], output, samples, fps, ledger)
            shot_costs(plan['shots'], report)
            print(f'Forecast, shot by shot: {report["forecast_seconds"]:.0f}s for {frame_count} frames.', flush=True)
            write_report(destination, report)
        if movie:
            folder = render_cut(plan['shots'], report, output, samples, fps, ledger)
            video = encode(ffmpeg, folder, output, start, frame_count, fps, audio)
            report.update(video=str(video), video_sha256=file_sha256(video))
        elif mode == 'trial':
            folder = output / 'frames'
            folder.mkdir()
            render_span(picture_plan['shots'][0], trial_frame, trial_frame, folder, samples, fps, ledger)
        report['status'] = 'complete'
    except OccupancyError as error:
        report.update(status='blocked_world_occupancy', occupancy_failure=error.evidence, error=str(error))
        raise
    except GeometryBudgetError as error:
        report.update(status='blocked_geometry_budget', geometry_failure=error.evidence, error=str(error))
        raise
    except Exception as error:
        if report['status'] == 'running':
            report['status'] = 'error'
        report['error'] = str(error)
        raise
    finally:
        if preferences.gl_texture_limit != previous_texture_limit:
            preferences.gl_texture_limit = previous_texture_limit
        write_report(destination, report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--mode', choices=('inspect', 'benchmark', 'preview', 'export', 'trial'), default='benchmark')
    parser.add_argument('--audio', type=Path)
    parser.add_argument('--camera-trial', nargs=2, metavar=('SHOT', 'CAMERA'))
    parser.add_argument('--trial-frame', type=int)
    cli = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    args = parser.parse_args(cli)
    run(args.plan.resolve(), args.output.resolve(), args.mode, args.audio.resolve() if args.audio else None,
        camera_trial=args.camera_trial, trial_frame=args.trial_frame)


if __name__ == '__main__':
    main()

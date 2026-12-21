"""Scaffold a shot manifest and preserve or create its project world-state ledger."""

import argparse
import json
import math
import os
from pathlib import Path
import re
import sys

import bpy

# Blender's --python CLI may not add the script directory to sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from delivery_format import verify_format
from dress_cast import records
from prepreview_audit import candidate_roots, mesh_candidates, read_json
from production_blueprints import verify_approval


RENDERABLE_TYPES = {'CURVE', 'CURVES', 'FONT', 'GREASEPENCIL', 'MESH', 'META', 'POINTCLOUD', 'SURFACE', 'VOLUME'}


def _bound_markers(scene):
    return sorted(
        (marker for marker in scene.timeline_markers if marker.camera is not None),
        key=lambda marker: marker.frame,
    )


def _marker_shots(scene):
    start, end = scene.frame_start, scene.frame_end
    markers = _bound_markers(scene)
    cuts = sorted({start, *(marker.frame for marker in markers if start < marker.frame <= end)})
    marker_names = {marker.frame: marker.name for marker in markers}
    return [
        {'id': marker_names.get(first) or f'S{index:03d}', 'start': first, 'end': stop - 1}
        for index, (first, stop) in enumerate(zip(cuts, [*cuts[1:], end + 1]), 1)
    ]


def _mesh_inventory(scene, roots):
    return [
        {'object': root.name, 'type': root.type, 'entity_id': _tag(root, 'kreelux_entity_id'),
         'meshes': sorted({mesh.name for mesh in meshes}), **_dressed(root)}
        for root, meshes in mesh_candidates(roots, scene.objects)
    ]


def _dressed(root):
    """The outfits dress_cast.dress() left on a character's rig; its meshes are in the scan like any other rig's."""
    return {key: value for key, value in records(root).items() if key != 'meshes'}


def _tag(item, key):
    value = item.get(key)
    return value.strip() if isinstance(value, str) and value.strip() else None


def _crowd_candidate(collection, actor_names):
    if not (collection.get('kreelux_crowd') or
            re.search(r'\b(?:crowd|audience|spectators)\b', collection.name, re.I)):
        return None
    members = sorted(obj.name for obj in collection.all_objects if obj.name in actor_names or
                     obj.get('kreelux_crowd_member') or obj.instance_type == 'COLLECTION')
    return {'collection': collection.name, 'members': members,
            'entity_id': _tag(collection, 'kreelux_entity_id')}


def _scene_inventory(scene):
    collections = {coll.as_pointer(): coll for coll in
                   (scene.collection, *scene.collection.children_recursive)}.values()
    actors = _mesh_inventory(scene, candidate_roots(scene))
    props = _mesh_inventory(scene, [obj for obj in scene.objects if obj.get('kreelux_hero_prop') or
                                    obj.get('kreelux_persistent_prop')])
    actor_names = {row['object'] for row in actors}
    crowds = [entry for coll in collections if (entry := _crowd_candidate(coll, actor_names)) is not None]
    classified = {name for row in [*actors, *props] for name in (row['object'], *row['meshes'])}
    tagged_locations = [{'collection': coll.name, 'location': name} for coll in collections
                        if (name := _tag(coll, 'kreelux_location'))]
    return {
        'frame_start': scene.frame_start,
        'frame_end': scene.frame_end,
        'fps': scene.render.fps / scene.render.fps_base,
        'collections': sorted({coll.name for coll in collections}),
        'view_layers': sorted(layer.name for layer in scene.view_layers),
        'armatures': sorted(obj.name for obj in scene.objects if obj.type == 'ARMATURE'),
        'actor_candidates': actors, 'prop_candidates': props, 'crowd_candidates': crowds,
        'collection_locations': tagged_locations,
        'unclassified_renderables': sorted(obj.name for obj in scene.objects
                                           if obj.name not in classified and
                                           (obj.type in RENDERABLE_TYPES or obj.instance_type == 'COLLECTION')),
        'cameras': sorted(obj.name for obj in scene.objects if obj.type == 'CAMERA'),
        'active_camera': scene.camera.name if scene.camera else None,
        'camera_markers': [
            {'name': marker.name, 'frame': marker.frame, 'camera': marker.camera.name}
            for marker in _bound_markers(scene)
        ],
    }


def _shot(row, scene, default_layer, notes, markers):
    name = row['id']
    start, end = row['start'], row['end']
    if not isinstance(name, str) or not name.strip() or type(start) is not int or type(end) is not int or start > end:
        raise ValueError('Every breakdown shot needs a nonempty id and an inclusive integer frame range.')
    for key in ('scene_block_id', 'location', 'time_block', 'block'):
        value = row.get(key)
        if value is not None and (not isinstance(value, str) or not value.strip()):
            raise ValueError(f'{name}: {key} must be a nonempty string when supplied.')
    if not scene.frame_start <= start <= end <= scene.frame_end:
        notes.append(f'{name} lies outside {scene.name} scene frame bounds.')
    active = [marker for marker in markers if marker.frame <= start]
    camera = None
    if active:
        latest_frame = active[-1].frame
        candidates = {marker.camera.name for marker in active if marker.frame == latest_frame}
        if len(candidates) == 1:
            camera = candidates.pop()
    if camera is None or any(start < marker.frame <= end for marker in markers):
        notes.append(f'{name} needs exactly one bound timeline camera across the listed range.')
    if row.get('camera') and row['camera'] != camera:
        notes.append(f"{name}: breakdown camera {row['camera']} differs from the bound camera {camera}.")
    layer = row.get('view_layer') or default_layer
    if layer is None or layer not in scene.view_layers:
        notes.append(f'{name} needs a confirmed view layer in {scene.name}.')
    return {
        'id': name, 'start': start, 'end': end, 'scene': scene.name,
        'view_layer': layer, 'camera': camera,
        'block': row.get('block'), 'location': row.get('location'),
        'scene_block_id': row.get('scene_block_id'), 'time_block': row.get('time_block'),
        'audience_in_shot': None, 'min_audience_in_camera': None,
        'exterior_visible': None, 'exterior_views': [], 'doors': [],
        'cast': [], 'props': [], 'foreground_pov': None,
        'geometry': {key: [] for key in ('obstacles', 'contacts', 'camera_checks', 'foreground', 'crouches', 'apertures')},
        'state': {
            **{key: [] for key in ('persistent', 'seating', 'crowd_pairs', 'swaps', 'collective', 'templates', 'magic')},
            'occupied_audience': None,
            'teleport': {},
        },
        'cue_map': [], 'review_cue_frames': [], 'light_probes': [],
    }


def _world_path(snapshot, explicit):
    if explicit is not None:
        return Path(explicit).expanduser().resolve()
    stage = next((folder for folder in snapshot.parents if folder.name.lower() in
                  {'04_blender', '04-blender'}), None)
    return (stage.parent if stage else snapshot.parent) / 'world_state.json'


def _occupant_candidates(scene_names, scenes, notes):
    occupants = {}
    for scene_name in sorted(scene_names):
        inventory = scenes[scene_name]
        for kind, rows, binding_key in (
            ('character', inventory['actor_candidates'], 'object'),
            ('crowd', inventory['crowd_candidates'], 'collection'),
            ('prop', inventory['prop_candidates'], 'object'),
        ):
            for row in rows:
                name = row[binding_key]
                identity = row['entity_id'] or f'{kind}:{name}'
                state = {'presence': 'present'}
                if kind == 'character':
                    state['wardrobe'] = None
                elif kind == 'prop':
                    state['support'] = None
                candidate = {'entity_id': identity, 'kind': kind, 'anchor': None, 'state': state,
                             'bindings': {}}
                if kind == 'character':
                    candidate['neighbors'] = []
                elif kind == 'crowd':
                    candidate['expected_count'] = None
                entry = occupants.setdefault(identity, candidate)
                if entry['kind'] != kind or scene_name in entry['bindings']:
                    notes.append(f'{scene_name}: resolve duplicate occupant identity {identity!r} for {name!r}.')
                    continue
                if kind == 'crowd':
                    entry['bindings'][scene_name] = {binding_key: name, 'members': row['members']}
                else:
                    # Alternate wardrobe surfaces can be legitimately hidden. The full mesh inventory above
                    # is evidence for choosing required surfaces, never an automatic visibility mandate.
                    entry['bindings'][scene_name] = {binding_key: name, 'required_objects': row.get('required_objects', [])}
                    if row.get('wardrobe'):
                        entry['bindings'][scene_name]['wardrobe'] = row['wardrobe']
                        if len(row['wardrobe']) == 1:  # with more, the story says which is worn
                            entry['state']['wardrobe'] = next(iter(row['wardrobe']))
    return list(occupants.values())


def _new_world_state(shots, scenes, notes):
    blocks, scene_names, scope_ids = {}, {}, {}
    reserved = {shot['scene_block_id'] for shot in shots if shot['scene_block_id']}
    for shot in shots:
        scope = (shot['location'], shot['time_block'] or shot['block'])
        explicit = shot['scene_block_id']
        if explicit and all(scope) and scope_ids.setdefault(scope, explicit) != explicit:
            raise ValueError(f'{scope!r} needs one Scene Block ID across all its shots.')
    previous = None
    previous_key = None
    cursor = 1
    for shot in shots:
        location, time_block = shot['location'], shot['time_block'] or shot['block']
        scope = (location, time_block)
        explicit = shot['scene_block_id']
        identity = explicit or scope_ids.get(scope)
        # When location or story time is unknown, group only contiguous cuts of the same scene.
        key = (*scope, None if all(scope) else shot['scene'])
        if not identity and not all(scope) and previous and previous_key == key and previous['end_frame'] + 1 == shot['start']:
            identity = previous['scene_block_id']
        if not identity:
            while (identity := f'BLOCK_{cursor:03d}') in reserved:
                cursor += 1
            cursor += 1
        if identity in blocks:
            block = blocks[identity]
            if any(block[field] is not None and value is not None and block[field] != value
                   for field, value in zip(('location', 'time_block'), scope)):
                raise ValueError(f'{identity!r} names conflicting location or story-time values.')
            block['location'] = block['location'] or location
            block['time_block'] = block['time_block'] or time_block
            block['end_frame'] = max(block['end_frame'], shot['end'])
        else:
            block = {'scene_block_id': identity, 'location': location, 'time_block': time_block,
                     'start_frame': shot['start'], 'end_frame': shot['end'], 'anchors': {},
                     'occupants': [], 'transitions': []}
            blocks[identity] = block
            scene_names[identity] = set()
        resolved_scope = (block['location'], block['time_block'])
        if all(resolved_scope) and scope_ids.setdefault(resolved_scope, identity) != identity:
            raise ValueError(f'{resolved_scope!r} needs one Scene Block ID across all its shots.')
        previous = block
        previous_key = key
        shot['scene_block_id'] = identity
        scene_names[identity].add(shot['scene'])

    for shot in shots:
        block = blocks[shot['scene_block_id']]
        shot['location'] = block['location']
        shot['time_block'] = block['time_block']

    locations, conflicts = {}, set()
    for inventory in scenes.values():
        for record in inventory['collection_locations']:
            name, location = record['collection'], record['location']
            if locations.setdefault(name, location) != location:
                conflicts.add(name)
    for name in sorted(conflicts):
        locations.pop(name)
        notes.append(f'Confirm a single location owner for collection {name!r}.')
    for block in blocks.values():
        block['occupants'] = _occupant_candidates(scene_names[block['scene_block_id']], scenes, notes)
    return {'schema_version': 1, 'draft': True, 'collection_locations': locations, 'scene_blocks': list(blocks.values())}


def _reuse_world_state(ledger, shots, scenes, notes):
    if (not isinstance(ledger, dict) or ledger.get('schema_version') != 1 or
            not isinstance(ledger.get('scene_blocks'), list)):
        raise ValueError('The existing world-state ledger needs a v1 scene_blocks array; it was left unchanged.')
    proposals, scenes_by_block = [], {}
    for shot in shots:
        compatible = [block for block in ledger['scene_blocks']
                      if block['start_frame'] <= shot['start'] <= shot['end'] <= block['end_frame'] and
                      all(shot[key] is None or shot[key] == block[key]
                          for key in ('scene_block_id', 'location', 'time_block'))]
        if len(compatible) != 1:
            notes.append(f"{shot['id']} needs a compatible Scene Block in the persistent ledger. Review the cut "
                         'and propose the block revision explicitly.')
            continue
        block = compatible[0]
        for key in ('scene_block_id', 'location', 'time_block'):
            shot[key] = block[key]
        scenes_by_block.setdefault(block['scene_block_id'], set()).add(shot['scene'])
    for block in ledger['scene_blocks']:
        identity = block['scene_block_id']
        if identity not in scenes_by_block:
            continue
        known = {(scene, key, binding[key]) for occupant in block.get('occupants', [])
                 for scene, binding in occupant.get('bindings', {}).items()
                 for key in ('object', 'collection') if key in binding}
        for candidate in _occupant_candidates(scenes_by_block[identity], scenes, notes):
            additions = {scene: binding for scene, binding in candidate['bindings'].items()
                         if all((scene, key, binding[key]) not in known for key in ('object', 'collection')
                                if key in binding)}
            if additions:
                proposals.append({'scene_block_id': identity, **candidate, 'bindings': additions})
    if proposals:
        notes.append('Review world_state_review against the approved roster. No candidates were merged into the ledger.')
    return proposals


def _write_new_json(path, data):
    with path.open('x', encoding='utf-8') as output:
        output.write(json.dumps(data, indent=2, ensure_ascii=False) + '\n')


def scaffold(output_file, shot_breakdown=None, world_state=None, *, blueprint_approval=None):
    """Inspect the saved Blender project and write a new draft manifest.

    A breakdown is an optional dict or JSON path containing a shots array.
    Each row supplies id, start, end, and optionally scene, view_layer,
    camera, block, location, scene_block_id, and time_block. The optional
    world_state path identifies a project ledger to reuse or draft exclusively.
    blueprint_approval must identify a verified Post-Step-3 receipt.
    """
    if blueprint_approval is None:
        raise ValueError('Provide the user-approved production blueprint receipt before Step 4.')
    receipt = Path(blueprint_approval).expanduser().resolve()
    approval = verify_approval(receipt)
    fps = approval['fps']
    active = bpy.context.scene
    if active is None or not bpy.data.filepath:
        raise ValueError('Open a saved .blend file before generating a draft manifest.')
    snapshot = Path(bpy.data.filepath).resolve()
    destination = Path(output_file).expanduser().resolve()
    ledger_path = _world_path(snapshot, world_state)
    protected = {receipt, *((receipt.parent / record['path']).resolve() for record in approval['inputs'].values())}
    protected.update((receipt.parent / filename).resolve() for filename in approval['plans'])
    if destination == ledger_path or protected.intersection({destination, ledger_path}):
        raise ValueError('The draft manifest, world-state ledger, and approved blueprint files need distinct paths.')
    if destination.exists():
        raise FileExistsError(f'Choose a new draft manifest path: {destination}')
    if not destination.parent.is_dir():
        raise FileNotFoundError(f'Create the draft manifest directory first: {destination.parent}')
    breakdown = read_json(Path(shot_breakdown)) if isinstance(shot_breakdown, (str, Path)) else shot_breakdown
    if breakdown is not None and not isinstance(breakdown, dict):
        raise ValueError('The optional shot breakdown must be a JSON object with a shots array.')
    rows = _marker_shots(active) if breakdown is None else breakdown.get('shots')
    if not isinstance(rows, list) or not rows or any(not isinstance(row, dict) for row in rows):
        raise ValueError('The shot breakdown must hold a nonempty array of shot objects.')
    breakdown = breakdown or {}
    if any(type(row.get('start')) is not int or type(row.get('end')) is not int or
           row['start'] > row['end'] for row in rows):
        raise ValueError('Every breakdown shot needs an inclusive integer frame range.')
    cut_start, cut_end = min(row['start'] for row in rows), max(row['end'] for row in rows)
    full_start, full_end = breakdown.get('full_start', cut_start), breakdown.get('full_end', cut_end)
    range_start, range_end = breakdown.get('range_start', cut_start), breakdown.get('range_end', cut_end)
    if (any(type(frame) is not int for frame in (full_start, full_end, range_start, range_end))
            or not full_start <= range_start <= cut_start <= cut_end <= range_end <= full_end):
        raise ValueError('The scoped shot ranges must lie inside the approved full timeline.')
    if full_end - full_start + 1 != approval['frame_count']:
        raise ValueError(f"The full timeline must contain {approval['frame_count']} blueprint-approved frames.")
    declared_fps = breakdown.get('fps', fps)
    if type(declared_fps) not in (int, float) or not math.isclose(declared_fps, fps, rel_tol=0, abs_tol=1e-6):
        raise ValueError(f'The breakdown FPS must match the approved blueprint FPS of {fps:g}.')
    delivery = {}
    if 'delivery' in breakdown:
        verify_format('manifest', breakdown)
        delivery = {key: breakdown[key] for key in ('resolution', 'delivery')}
    scenes, markers, notes, shots = {}, {}, [], []
    for row in rows:
        scene_name = row.get('scene') or active.name
        scene = bpy.data.scenes.get(scene_name)
        if scene is None:
            raise ValueError(f'Shot {row.get("id")} names a missing scene {scene_name}.')
        if scene_name not in scenes:
            observed_fps = scene.render.fps / scene.render.fps_base
            if not math.isclose(observed_fps, fps, rel_tol=0, abs_tol=1e-6):
                raise ValueError(f'{scene_name}: Blender {observed_fps:g} fps differs from blueprint {fps:g} fps.')
            if delivery:
                render = scene.render
                if (delivery['resolution'] != [render.resolution_x, render.resolution_y]
                        or render.resolution_percentage != 100 or render.pixel_aspect_x != render.pixel_aspect_y
                        or render.use_border):
                    raise ValueError(f'{scene_name}: check full raster and square pixels against the delivery preset')
            scenes[scene_name] = _scene_inventory(scene)
            markers[scene_name] = _bound_markers(scene)
        layer = bpy.context.view_layer.name if scene == active else (
            scene.view_layers[0].name if len(scene.view_layers) == 1 else None
        )
        shots.append(_shot(row, scene, layer, notes, markers[scene_name]))
    shots.sort(key=lambda shot: shot['start'])
    seen = set()
    for index, shot in enumerate(shots):
        if shot['id'] in seen:
            notes.append(f"Shot ID {shot['id']} is duplicated in the draft.")
        if index and shot['start'] != shots[index - 1]['end'] + 1:
            notes.append(f"Resolve the frame gap or overlap before {shot['id']}.")
        seen.add(shot['id'])
    proposals = []
    if ledger_path.exists():
        proposals = _reuse_world_state(read_json(ledger_path), shots, scenes, notes)
    else:
        _write_new_json(ledger_path, _new_world_state(shots, scenes, notes))
    manifest = {
        'draft': True,
        **delivery,
        'source': {
            'blend': str(snapshot),
            **{key: os.path.relpath((receipt.parent / record['path']).resolve(), destination.parent)
               for key, record in approval['inputs'].items()},
            'blueprint_approval': os.path.relpath(receipt, destination.parent),
            'cue_inventory': None,
            'world_map': None, 'world_state': os.path.relpath(ledger_path, destination.parent),
            'dependencies': [],
        },
        'fps': fps,
        'full_start': full_start,
        'full_end': full_end,
        'range_start': range_start,
        'range_end': range_end,
        'shots': shots,
        'approved_waivers': [],
        'scaffold_inventory': scenes,
        'world_state_review': proposals,
        'scaffold_notes': [
            'Verify full and approved frame ranges with the production timeline.',
            'Review persistent occupants and unclassified renderables across every Scene Block, including excluded '
            'and off-camera assets. Resolve stable identities, anchors, required surfaces, wardrobe, crowd counts, '
            'prop support, location ownership and any explicit transitions before approving the ledger.',
            'Complete the source paths, dependency list, scene roles, geometry/state coverage, script cues and evidence.',
            'Review the completed manifest before clearing its draft flag or running preexecution.',
            *notes,
        ],
    }
    _write_new_json(destination, manifest)
    return destination


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='New draft manifest JSON path')
    parser.add_argument('--shot-breakdown', type=Path, help='Optional shot breakdown JSON')
    parser.add_argument('--world-state', type=Path, help='Existing or new project world_state.json path')
    parser.add_argument('--blueprint-approval', type=Path, required=True,
                        help='User-approved Post-Step-3 blueprint_approval.json path')
    arguments = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    args = parser.parse_args(arguments)
    draft = scaffold(args.output, args.shot_breakdown, args.world_state,
                     blueprint_approval=args.blueprint_approval)
    print(f'Wrote draft manifest to {draft}')

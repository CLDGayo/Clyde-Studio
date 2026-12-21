"""Read-only Blender scene audit. Invoke run() or require_pass() from Blender MCP."""

import argparse
from contextlib import ExitStack, contextmanager
import hashlib
import json
import math
from pathlib import Path
import re
import sys

import bpy

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
from prepreview_audience import inspect_native_audience, rows_for, seated_bindings
from prepreview_framing import audit_framing, visual_workprint_names
from prepreview_signage import audit_signage
from prepreview_geometry import audit_geometry, in_camera
from prepreview_review import audit_review
from prepreview_state import audit_state, cue_window, magic_frames
from prepreview_magic import include_linked_frames, inspect_cut_magic, verify_cut_payoff
from fast_eevee_scene import TRIANGLE_BUDGET, apply_location_culling, evaluate_render_graph, triangles_in_graph
from production_blueprints import verify_approval
from world_state import load_world_state, render_object_names as world_render_object_names


STAGES = ('preexecution', 'prepreview', 'review')
TOLERANCE_M = 0.001
AUDIT_ERRORS = (ValueError, TypeError, KeyError, AttributeError, IndexError, OSError, RuntimeError)


def need(condition, detail):
    if not condition:
        raise ValueError(detail)


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def file_sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def resolve_file(path, base):
    result = (base / path).resolve()
    need(result.is_file(), f'Missing input {result}')
    return result


def world_state_path(manifest, manifest_path):
    binding = manifest['source'].get('world_state')
    need(isinstance(binding, str) and binding.strip(), 'Bind the approved source.world_state continuity ledger')
    return resolve_file(binding, manifest_path.parent)


def blueprint_approval_path(manifest, manifest_path):
    source = manifest['source']
    binding = source.get('blueprint_approval')
    need(isinstance(binding, str) and binding.strip(),
         'Bind the user-approved Post-Step-3 source.blueprint_approval receipt')
    first, last = manifest['full_start'], manifest['full_end']
    need(type(first) is int and type(last) is int and first <= last, 'The full timeline needs an inclusive frame range')
    base = manifest_path.parent
    receipt = resolve_file(binding, base)
    locked_inputs = {key: resolve_file(source[key], base) for key in ('script', 'narration', 'words')}
    verify_approval(receipt, **locked_inputs, fps=manifest['fps'], frame_count=last - first + 1)
    return receipt


def source_files(manifest, manifest_path, *, require_world_state=True, require_blueprint=True):
    need(manifest.get('draft', False) is False, 'Complete and verify the scaffold before validating')
    base = manifest_path.parent
    sources = manifest['source']
    paths = {key: resolve_file(sources[key], base) for key in
             ('blend', 'narration', 'words', 'script', 'cue_inventory', 'world_map')}
    if require_world_state:
        paths['world_state'] = world_state_path(manifest, manifest_path)
    if require_blueprint:
        paths['blueprint_approval'] = blueprint_approval_path(manifest, manifest_path)
    for file in sources['dependencies']:
        paths[f'dependency:{file}'] = resolve_file(file, base)
    need(Path(bpy.data.filepath).resolve() == paths['blend'],
         'The active Blender file differs from source.blend')
    need(not bpy.data.is_dirty, 'Save the working .blend revision before auditing')
    return paths


def revision_inputs(manifest_path, paths):
    inputs = {'manifest': manifest_path, **paths}
    inputs.update({p.name: p for p in SCRIPT_DIR.glob('prepreview_*.py')})
    inputs['world_state.py'] = SCRIPT_DIR / 'world_state.py'
    inputs['fast_eevee_scene.py'] = SCRIPT_DIR / 'fast_eevee_scene.py'
    inputs['production_blueprints.py'] = SCRIPT_DIR / 'production_blueprints.py'
    inputs['build_signage.py'] = SCRIPT_DIR / 'build_signage.py'
    if 'delivery' in read_json(manifest_path):
        for name in ('delivery_format.py', 'delivery_formats.json'):
            inputs[name] = SCRIPT_DIR / name
    return {key: file_sha256(path) for key, path in sorted(inputs.items())}


def shot_range(manifest, *, diagnostic_only=False):
    start, end = manifest['range_start'], manifest['range_end']
    full_start, full_end = manifest['full_start'], manifest['full_end']
    need(all(type(n) is int for n in (start, end, full_start, full_end)), 'Frame ranges must be integers')
    need(full_start <= start <= end <= full_end, 'Approved range lies outside the full cut')
    fps = manifest['fps']
    need(type(fps) in (int, float) and fps > 0 and math.isfinite(fps), 'Invalid approved frame rate')
    shots = manifest['shots']
    need(shots, 'No shots to audit')
    seen, next_start = set(), start
    for shot in shots:
        shot_id = shot['id']
        need(isinstance(shot_id, str) and shot_id and shot_id not in seen, f'Invalid or duplicate shot ID {shot_id}')
        seen.add(shot_id)
        need(type(shot['start']) is int and type(shot['end']) is int and
             shot['start'] == next_start <= shot['end'] <= end, f'Gap or overlap at {shot_id}')
        if not diagnostic_only:
            need(shot['block'] and shot['location'], f'Missing location/time block for {shot_id}')
        next_start = shot['end'] + 1
    need(next_start == end + 1, 'Shots do not cover the complete approved range')
    return shots


def words_in(text):
    return re.findall(r"[\w]+(?:['’-][\w]+)*", text.casefold())


def validate_waivers(manifest, shots):
    """Validate explicit approvals and route exact named mesh pairs to their shots."""
    rows = manifest.get('approved_waivers', [])
    need(isinstance(rows, list), 'approved_waivers must be an array')
    by_shot = {shot['id']: shot for shot in shots}
    ranges = {}
    for shot in shots:
        need('approved_waivers' not in shot, 'Waivers belong in the top-level approved_waivers array')
    for entry in rows:
        need(isinstance(entry, dict), 'Invalid waiver record')
        shot_id = entry['shot_id']
        need(isinstance(shot_id, str) and shot_id in by_shot, 'Waiver names an unknown shot')
        shot = by_shot[shot_id]
        objects = entry['objects']
        need(isinstance(objects, list) and len(objects) == 2 and
             all(isinstance(name, str) and name.strip() for name in objects) and objects[0] != objects[1],
             f'{shot_id} waiver must name two distinct Blender mesh objects')
        start, end = entry['start'], entry['end']
        limit = entry['max_depth_mm']
        need(type(start) is int and type(end) is int and shot['start'] <= start <= end <= shot['end'],
             f'{shot_id} waiver frames must fall inside its shot')
        need(type(limit) in (int, float) and limit > 0 and (type(limit) is int or math.isfinite(limit)),
             f'{shot_id} waiver requires a finite positive max_depth_mm')
        need(entry['approved_by'] == 'user' and isinstance(entry['reason'], str) and entry['reason'].strip(),
             f'{shot_id} waiver requires a reason and explicit user approval')
        scene = bpy.data.scenes.get(shot['scene'])
        need(scene is not None and all(scene.objects.get(name) is not None and scene.objects[name].type == 'MESH'
                                    for name in objects), f'{shot_id} waiver names a missing or non-mesh object')
        pair = tuple(sorted(objects))
        intervals = ranges.setdefault((shot_id, pair), [])
        need(all(end < low or start > high for low, high in intervals),
             f'{shot_id} has overlapping waivers for {pair}')
        intervals.append((start, end))
        shot.setdefault('approved_waivers', []).append({**entry, 'objects': list(pair)})


def camera_for(scene, shot, fps):
    markers = sorted((m for m in scene.timeline_markers if m.camera), key=lambda m: m.frame)
    active = [m for m in markers if m.frame <= shot['start']]
    need(active and active[-1].camera.name == shot['camera'] and
         not any(shot['start'] < m.frame <= shot['end'] for m in markers),
         f"{shot['id']} does not match a single bound timeline camera")
    need(scene.frame_start <= shot['start'] <= shot['end'] <= scene.frame_end,
         f"{shot['id']} is outside its Blender scene frame range")
    if fps is not None:
        need(math.isclose(scene.render.fps / scene.render.fps_base, fps, rel_tol=0, abs_tol=1e-6),
             f"{shot['id']}: {scene.render.fps / scene.render.fps_base:g} fps differs from approved {fps:g} fps")
    return active[-1].camera


def verify_scene_fps(shots, expected, report):
    # FPS parity is independent of the spoken-cue plan.
    for name in dict.fromkeys(shot['scene'] for shot in shots):
        scene = bpy.data.scenes.get(name)
        if scene is None:
            report.fail('SCENE_INPUT', f'Missing scene {name}')
            continue
        observed = scene.render.fps / scene.render.fps_base
        if not math.isclose(observed, expected, rel_tol=0, abs_tol=1e-6):
            report.fail('FPS_MISMATCH', f'{name}: Blender {observed:g} fps, approved manifest {expected:g} fps')


def verify_cues(manifest, files):
    words = read_json(files['words'])
    inventory = read_json(files['cue_inventory'])
    need(inventory['narration_sha256'] == file_sha256(files['narration']) and
         inventory['words_sha256'] == file_sha256(files['words']) and
         inventory['script_sha256'] == file_sha256(files['script']),
         'Cue inventory belongs to another narration, alignment, or script')
    need(inventory['reviewer'].strip() and inventory['reviewed_complete'] is True,
         'A reviewed inventory of all concrete nouns and action/emotion cues is required')
    need(words and words_in(' '.join(word['word'] for word in words)) ==
         words_in(files['script'].read_text(encoding='utf-8')), 'Word timing does not match the clean script')
    last = -1
    for word in words:
        need(0 <= word['start'] <= word['end'] and word['start'] >= last, 'Unordered or invalid word timing')
        last = word['start']
    entries = inventory['cues']
    need(entries, 'Cue inventory is empty')
    seen, applicable = set(), {}
    for cue in entries:
        cue_id = cue['id']
        need(cue_id and cue_id not in seen, f'Duplicate/empty cue ID {cue_id}')
        seen.add(cue_id)
        first, end = cue['words']
        need(0 <= first <= end < len(words) and
             words_in(cue['phrase']) == words_in(' '.join(w['word'] for w in words[first:end + 1])),
             f"{cue_id} does not match the aligned words")
        floor = manifest['full_start'] + math.floor(words[first]['start'] * manifest['fps'])
        ceil = manifest['full_start'] + math.ceil(words[end]['end'] * manifest['fps'])
        need(floor <= cue['frame'] <= ceil, f'{cue_id} falls outside its spoken phrase')
        need(cue['kind'] in ('literal', 'floor', 'aperture', 'swap', 'collective', 'magic', 'shout', 'emotion'),
             f'Unknown cue kind for {cue_id}')
        if manifest['range_start'] <= cue['frame'] <= manifest['range_end']:
            applicable[cue_id] = cue
    need(applicable, 'No spoken or visual cues cover this range')
    return applicable


def belongs_to(mesh, asset):
    current = mesh
    while current:
        if current == asset:
            return True
        current = current.parent
    return mesh.type == 'MESH' and any(mod.type == 'ARMATURE' and mod.object == asset
                                       for mod in mesh.modifiers)


def check_cue_mapping(shot, cue, mapping, obj):
    frame = cue['frame']
    witnesses = mapping['witnesses']
    need(witnesses, f"{cue['id']} has no camera witnesses")
    subjects = []
    for name in witnesses:
        obj(name)
        candidates = [x for x in shot['geometry']['camera_checks']
                      if x['point'] == name and x['start'] <= frame <= x['end']]
        need(candidates, f"{cue['id']} has no camera clearance check for {name} at {frame}")
        subjects.extend(obj(x['subject']) for x in candidates)
    kind = cue['kind']
    asset_names = mapping['assets']
    need(asset_names, f"{cue['id']} has no exact Blender assets")
    for name in asset_names:
        asset = obj(name)
        need(any(belongs_to(subject, asset) for subject in subjects),
             f"{cue['id']} has no camera witness on nominated asset {name}")
    if kind in ('emotion', 'shout'):
        actor = next((entry for entry in shot['cast'] if entry['root'] == mapping['actor']), None)
        need(actor is not None, f"{cue['id']} has no cast member")
        expr = actor['expressions']
        keys = [key for key in expr['keys'] if key['frame'] <= frame]
        need(keys and keys[-1]['emotion'] == cue['emotion'] and
             (kind != 'shout' or keys[-1]['mouth_open'] is True and
              any(start <= frame <= end for start, end in expr['shouts'])),
             f"{cue['id']} has mismatched emotion or shout expression")
        return
    if kind == 'floor':
        need(any(c['contact_start'] <= frame <= c['contact_end'] and c['ground'] in asset_names and
                 any(t['owner'] == c['owner'] and t['action'] == c['action'] and t['start'] <= c['start'] and
                     t['end'] >= c['end'] for t in shot['state']['templates'])
                 for c in shot['geometry']['crouches']), f"{cue['id']} needs a validated crouch/kneel Action")
    elif kind == 'aperture':
        need(any(x['start'] <= frame <= x['end'] and set(x['solids']).intersection(asset_names)
                 for x in shot['geometry']['apertures']), f"{cue['id']} has no rim/base trajectory check")
    elif kind == 'swap':
        need(any(x['new'] in asset_names and x['hide_by'] < x['show_from'] <= frame
                 for x in shot['state']['swaps']), f"{cue['id']} lacks a preceding wardrobe removal")
    elif kind == 'collective':
        need(any(x['cue'] <= frame <= x['end'] and len(x['roots']) == cue['count']
                 for x in shot['state']['collective']), f"{cue['id']} lacks the narrated group turn and count")
    elif kind == 'magic' and 'magic_payoff' not in mapping:
        need(any(x['anticipation'] <= frame <= x['end'] for x in shot['state']['magic']),
             f"{cue['id']} lacks a scripted magic motion interval")


def check_plan(shots, cues, manifest, world_map, *, ledger=None):
    used = set()
    previous = {}
    used_payoffs = set()
    cut_payoffs = {}
    for shot in shots:
        scene = bpy.data.scenes.get(shot['scene'])
        need(scene is not None, f"{shot['id']} names a missing scene")
        need(scene.view_layers.get(shot['view_layer']) is not None, f"{shot['id']} names a missing view layer")
        camera_for(scene, shot, manifest['fps'])

        def obj(name):
            result = scene.objects.get(name)
            need(result is not None, f"{shot['id']} names missing object {name}")
            return result

        location = world_map['locations'][shot['location']]
        need(location['biome'] and location['architecture'], 'Missing approved setting tags')
        block = location['blocks'][shot['block']]
        expected = set(block['persistent_ids'])
        persistence = {entry['id']: entry for entry in shot['state']['persistent']}
        need(expected == persistence.keys(), f"{shot['id']} is missing a mapped persistent collection")
        audience = {root for entry in persistence.values() for root in entry['audience_roots']}
        need(len(audience) >= block['min_audience'], f"{shot['id']} omits the occupied audience")
        need(type(shot['min_audience_in_camera']) is int and 0 <= shot['min_audience_in_camera'] <= len(audience),
             f"{shot['id']} has an invalid in-camera audience minimum")
        if shot['audience_in_shot']:
            need(shot['min_audience_in_camera'] >= 1, f"{shot['id']} must keep its visible audience populated")
        need(not shot['foreground_pov'] or shot['geometry']['foreground'],
             f"{shot['id']} omits torso or shoulder anchors for the foreground")
        exterior_views = shot['exterior_views']
        need(bool(exterior_views) == shot['exterior_visible'], 'Exterior sightline inventory is incomplete')
        for visible in exterior_views:
            exterior = obj(visible['asset'])
            need(visible['map_feature'] in location['exterior_features'] and
                 exterior.get('kreelux_map_feature') == visible['map_feature'] and
                 exterior.get('kreelux_biome') == location['biome'] and
                 exterior.get('kreelux_architecture') == location['architecture'],
                 f"{shot['id']} has a backdrop that disagrees with the approved map")
        for entry in shot['doors']:
            door = obj(entry['asset'])
            approved = location['doors'][entry['map_feature']]
            need(door.get('kreelux_map_feature') == entry['map_feature'] and
                 door.get('kreelux_door_zone') == approved['zone'],
                 f"{shot['id']} has incorrect functional door staging")
            need(approved['function'] != 'loading' or approved['zone'] in ('side', 'backstage') or
                 approved.get('story_exception'), 'Loading door needs a mapped side/backstage position')
        need(shot['geometry']['camera_checks'], f"{shot['id']} lacks camera witnesses")
        obstacles = set(shot['geometry']['obstacles'])
        native_seats = seated_bindings(shot, scene)
        if native_seats and ledger is not None:
            declared_sources = {root: obj(root).instance_collection.name for root in native_seats}
            failures = ledger.check_native_seats(shot, shot['start'], rows_for(shot), native_seats, declared_sources, previous)
            if failures:
                raise ValueError(f"{shot['id']} {failures[0][1]}")
        for seat in shot['state']['seating']:
            if seat['root'] not in native_seats:
                need({seat['chair'], seat['backrest']} <= obstacles,
                     f"{shot['id']} omits its seat or backrest from collision checks")
        need(set(shot['review_cue_frames']).issubset(range(shot['start'], shot['end'] + 1)),
             f"{shot['id']} declares a review cue outside the shot")
        for actor in shot['cast']:
            root = obj(actor['root'])
            rig = obj(actor['rig'])
            need(root.get('kreelux_actor_root') or rig.type == 'ARMATURE',
                 f"{shot['id']} uses an untagged object-control actor {root.name}")
            for name in actor['meshes']:
                obj(name)
        for prop in shot['props']:
            need(obj(prop['object']).get('kreelux_hero_prop') is True,
                 f"{prop['object']} is missing its persistent hero-prop tag")
        mapped_magic = []
        linked_magic = set()
        for map_entry in shot['cue_map']:
            cue = cues[map_entry['cue']]
            frame = cue['frame']
            need(cue['id'] not in used and shot['start'] <= frame <= shot['end'],
                 f"{cue['id']} is duplicate or routed to the wrong shot")
            need(frame in shot['review_cue_frames'], f"{cue['id']} needs a cue-frame witness in Step 11")
            check_cue_mapping(shot, cue, map_entry, obj)
            if 'magic_payoff' in map_entry:
                need(cue['kind'] == 'magic', f"{cue['id']} is not a magic cause")
                causes, target, results, roots = verify_cut_payoff(
                    shots, cues, shot, cue, map_entry, used_payoffs, belongs_to)
                need(linked_magic.isdisjoint(roots), f"{cue['id']} reuses an existing linked magic event")
                linked_magic.update(roots)
                cut_payoffs.setdefault(shot['id'], []).extend(causes)
                cut_payoffs.setdefault(target, []).extend(results)
            elif cue['kind'] == 'magic':
                mapped_magic.append((frame, [obj(name) for name in map_entry['assets']]))
            used.add(cue['id'])
        for event in shot['state']['magic']:
            root = obj(event['root'])
            need(root.name in linked_magic or any(event['anticipation'] <= frame <= event['end'] and
                     any(belongs_to(root, asset) for asset in assets) for frame, assets in mapped_magic),
                 f"{shot['id']} contains an unscripted magic pop on {root.name}")
    need(used == cues.keys(), f'Unmapped in-range cues {sorted(cues.keys() - used)}')
    return cut_payoffs


class Report:
    def __init__(self):
        self.events = {}
        self.waivers = {}
        self.shot = None
        self.frame = None

    def waiver_used(self, entry, upper_bound_mm):
        key = (entry['shot_id'], tuple(entry['objects']), entry['start'], entry['end'])
        record = self.waivers.setdefault(key, {**entry, 'used_frames': [], 'max_bound_mm_seen': 0.0})
        record['used_frames'].append(self.frame)
        record['max_bound_mm_seen'] = max(record['max_bound_mm_seen'], upper_bound_mm)

    def fail(self, code, detail, objects=()):
        key = code, str(detail), tuple(objects), self.shot
        record = self.events.setdefault(key, {'code': code, 'detail': str(detail), 'objects': list(objects),
                                             'shot': self.shot, 'frame_runs': []})
        frames = record['frame_runs']
        if self.frame is None:
            return
        if frames and self.frame == frames[-1][-1]:
            return
        if frames and self.frame == frames[-1][-1] + 1:
            frames[-1][-1] = self.frame
        else:
            frames.append([self.frame, self.frame])


def render_object_names(view_layer):
    visible = set()

    def walk(layer):
        if layer.exclude or layer.collection.hide_render:
            return
        visible.update(o.name for o in layer.collection.objects)
        for child in layer.children:
            walk(child)

    walk(view_layer.layer_collection)
    return visible


class FrameContext:
    tolerance = TOLERANCE_M

    def __init__(self, scene, layer, previous, report, geometry_cache, *, complete_shot,
                 entry_transition=None, render_names=None, world_render_names=None):
        self.scene = scene
        self.layer = layer
        self.previous = previous
        self.fail = report.fail
        self.waiver_used = report.waiver_used
        self.geometry_cache = geometry_cache
        self.complete_shot = complete_shot
        self.entry_transition = entry_transition
        self.meters_per_unit = scene.unit_settings.scale_length
        need(self.meters_per_unit > 0, 'Invalid Blender scene unit scale')
        self.render_names = render_object_names(layer) if render_names is None else render_names
        self.world_render_names = world_render_names
        self.native_audience = None
        self.native_audience_collision = False

    def object(self, name):
        item = self.scene.objects.get(name)
        need(item is not None, f'Missing scene object {name}')
        return item

    def is_visible(self, obj):
        return obj.name in self.render_names and not obj.evaluated_get(self.depsgraph).hide_render

    def is_viewport_visible(self, obj):
        return obj.visible_get(view_layer=self.layer)

    def set_frame(self, frame):
        whole = math.floor(frame)
        self.scene.frame_set(whole, subframe=frame - whole)

    def refresh_graph(self, camera):
        self.depsgraph = bpy.context.evaluated_depsgraph_get()
        need(self.depsgraph.scene.name == self.scene.name, 'Dependency graph resolved the wrong scene')
        need(self.depsgraph.view_layer.name == self.layer.name, 'Dependency graph resolved the wrong view layer')
        self.camera = camera.evaluated_get(self.depsgraph)

    def evaluate(self, camera, frame):
        self.set_frame(frame)
        self.refresh_graph(camera)


_HEAD_PARTS = {'head', 'face', 'eye', 'eyes', 'muzzle', 'beak'}
_BODY_PARTS = {'body', 'torso', 'chest', 'pelvis'}
_LIMB_PARTS = {'arm', 'hand', 'leg', 'foot', 'feet', 'paw', 'wing', 'hoof'}
_PART_WORDS = _HEAD_PARTS | _BODY_PARTS | _LIMB_PARTS | {
    'left', 'right', 'upper', 'lower', 'front', 'rear', 'back', 'mesh', 'part', 'original',
}
_FACE_SELECTORS = {'faceexpression', 'facialexpression'}


def parent_names(obj):
    while obj.parent is not None:
        obj = obj.parent
        yield obj.name


def candidate_roots(scene):
    """Find declared rigs and legacy part-based characters before the frame sweep."""
    objects = {obj.name: obj for obj in scene.objects}
    armatures = {name for name, obj in objects.items() if obj.type == 'ARMATURE'}
    explicit = {name for name, obj in objects.items()
                if obj.get('kreelux_actor_root')} | armatures
    explicit_relatives = {parent for name in explicit for parent in parent_names(objects[name])}
    armature_wrappers = set()
    roles = {}
    for mesh in objects.values():
        if mesh.type != 'MESH':
            continue
        parents = tuple(parent_names(mesh))
        if armatures.intersection(parents) or any(
            modifier.type == 'ARMATURE' and modifier.object and modifier.object.name in armatures
            for modifier in mesh.modifiers
        ):
            # The armature's inventory already owns this geometry, even when
            # its transform hierarchy runs through a separate EMPTY.
            armature_wrappers.update(parents)
            continue
        prefix, _, piece = mesh.name.rpartition('|')
        tokens = re.findall(r'[a-z]+', piece.casefold())
        # Accumulate parts of the same named asset, rather than combining the
        # body of a piano with the head of a light under a staging EMPTY.
        family = prefix.casefold().strip() or next((word for word in tokens if word not in _PART_WORDS), '')
        for name in parents:
            if name in objects and objects[name].type == 'EMPTY':
                roles.setdefault(name, {}).setdefault(family, set()).update(tokens)

    legacy = {name for name in roles
              if name not in explicit and name not in explicit_relatives
              and not explicit.intersection(parent_names(objects[name]))
              and not objects[name].get('kreelux_hero_prop')}
    face_roots = {
        name for name in legacy - armature_wrappers
        if any(re.sub(r'[^a-z]', '', key.casefold()) in _FACE_SELECTORS for key in objects[name].keys())
    }
    # A face-control EMPTY can contain another control on the same actor.
    face_roots -= {parent for name in face_roots for parent in parent_names(objects[name])}
    face_ancestors = {parent for name in face_roots for parent in parent_names(objects[name])}
    modeled_roots = {
        name for name in legacy
        if name not in face_roots and name not in face_ancestors
        and not face_roots.intersection(parent_names(objects[name]))
        and any(all(words & part for part in (_HEAD_PARTS, _BODY_PARTS, _LIMB_PARTS))
                for words in roles[name].values())
    }
    # Separate descendant actors take precedence over a collection wrapper.
    modeled_roots -= {parent for name in modeled_roots for parent in parent_names(objects[name])}
    candidates = explicit | face_roots | modeled_roots
    return [obj for name, obj in objects.items() if name in candidates]


def sweep(frame, shot, roots, prop_candidates, allowed_actors=(), allowed_props=()):
    cast = {name for actor in shot['cast'] for name in (actor['rig'], actor['root'])} | set(allowed_actors)
    audience = {root for entry in shot['state']['persistent'] for root in entry['audience_roots']}
    in_crop = sum(any(frame.is_visible(mesh) and in_camera(frame, mesh)
                      for mesh in map(frame.object, actor['meshes']))
                  for actor in shot['cast'] if actor['root'] in audience)
    if frame.native_audience:
        in_crop += len(frame.native_audience['in_crop'])
    if in_crop < shot['min_audience_in_camera']:
        frame.fail('audience_out_of_camera', f'In camera: {in_crop}, expected at least {shot["min_audience_in_camera"]}')
    props = {prop['object'] for prop in shot['props']} | set(allowed_props)
    discovered = {obj.name: {mesh.name for mesh in meshes} for obj, meshes in [*roots, *prop_candidates]}
    for owner, bound_names, declared_meshes in (
        *((actor['root'], (actor['rig'], actor['root']), actor['meshes']) for actor in shot['cast']),
        *((prop['object'], (prop['object'],), prop['meshes']) for prop in shot['props']),
    ):
        meshes = set().union(*(discovered.get(name, set()) for name in bound_names))
        declared = set(declared_meshes)
        missing = sorted(name for name in meshes - declared if frame.is_visible(frame.object(name)))
        foreign = sorted(declared - meshes)
        if missing or foreign:
            frame.fail('mesh_scope', 'Manifest omits evaluated meshes or includes meshes from another root',
                       [owner, *missing, *foreign])
    for candidates, allowed, code in ((roots, cast, 'stray_rig'), (prop_candidates, props, 'missing_hero_prop')):
        for root, meshes in candidates:
            if root.name not in allowed and any(frame.is_visible(m) and in_camera(frame, m) for m in meshes):
                frame.fail(code, 'Visible asset omitted from the shot manifest', [root.name])


def mesh_candidates(roots, objects):
    candidates = {o.name: [] for o in roots}
    for mesh in objects:
        if mesh.type != 'MESH':
            continue
        if mesh.name in candidates:
            candidates[mesh.name].append(mesh)
        parent = mesh.parent
        while parent:
            if parent.name in candidates:
                candidates[parent.name].append(mesh)
            parent = parent.parent
        for mod in mesh.modifiers:
            if mod.type == 'ARMATURE' and mod.object and mod.object.name in candidates:
                members = candidates[mod.object.name]
                if mesh not in members:
                    members.append(mesh)
    return [(root, candidates[root.name]) for root in roots]


def selected_frame_sets(shots, shot_ids, frame_range, *, fps=24):
    """Return output-frame samples by shot, or None for complete coverage."""
    if shot_ids is None and frame_range is None:
        return None
    need((shot_ids is None) != (frame_range is None), 'Use one scope selector')
    first_frame, last_frame = shots[0]['start'], shots[-1]['end']
    if shot_ids is not None:
        need(shot_ids and len(shot_ids) == len(set(shot_ids)), 'Supply distinct shot IDs')
        unknown = set(shot_ids) - {shot['id'] for shot in shots}
        need(not unknown, f'Unknown shot IDs: {", ".join(sorted(unknown))}')
        intervals = [(shot['start'], shot['end']) for shot in shots if shot['id'] in shot_ids]
    else:
        start, end = frame_range
        need(type(start) is int and type(end) is int and first_frame <= start <= end <= last_frame,
             'Scoped frame range must be within the approved range')
        intervals = [(start, end)]

    frames = set()
    for start, end in intervals:
        frames.update(range(max(first_frame, start - 1), min(last_frame, end + 1) + 1))
        first_shot = next(shot for shot in shots if shot['start'] <= start <= shot['end'])
        last_shot = next(shot for shot in shots if shot['start'] <= end <= shot['end'])
        for cut in (first_shot['start'], last_shot['end'] + 1):
            if first_frame < cut <= last_frame:
                frames.update((cut - 1, cut))

    selected = {}
    for shot in shots:
        local = {frame for frame in frames if shot['start'] <= frame <= shot['end']}
        if not local:
            continue
        add_event_context(shot, local, fps=fps)
        selected[shot['id']] = sorted(local)
    return selected


def add_event_context(shot, frames, *, fps=24):
    # A final magic sample requires the short event history. A collective cue
    # comparison requires its baseline, and its eased start needs the cue window.
    # These windows can overlap each other.
    requirements = []
    shortest, longest = magic_frames(fps)
    for cue in shot['state']['magic']:
        start, end = cue['anticipation'], cue['end']
        need(shot['start'] <= start <= end <= shot['end'] and shortest <= end - start + 1 <= longest,
             f"{shot['id']} has an invalid magic event interval")
        interval = set(range(start, end + 1))
        requirements.append((interval, interval))
    for event in shot['state']['collective']:
        need(shot['start'] <= event['baseline'] < event['cue'] <= event['end'] <= shot['end'],
             'Invalid collective event interval')
        window = {event['cue'], cue_window(event, fps)}
        requirements.append(({*window, event['end']}, {event['baseline']}))
        requirements.append((window, window))
    while True:
        before = len(frames)
        for trigger, samples in requirements:
            if not frames.isdisjoint(trigger):
                frames.update(samples)
        if len(frames) == before:
            return


def record_frame(coverage, shot_id, frame):
    entry = coverage.setdefault(shot_id, {'frame_runs': [], 'subframes': []})
    if isinstance(frame, float):
        entry['subframes'].append(frame)
        return
    runs = entry['frame_runs']
    if runs and runs[-1][1] + 1 == frame:
        runs[-1][1] = frame
    else:
        runs.append([frame, frame])


def run_check(report, code, check, *args, diagnostic_only):
    if not diagnostic_only:
        return check(*args)
    try:
        return check(*args)
    except AUDIT_ERRORS as error:
        report.fail(code, f'{type(error).__name__}: {error}')


def diagnostic_shots(shots, report, *, fps=24):
    # Supply empty structural containers and record omissions.
    result = []
    shortest, longest = magic_frames(fps)
    for entry in shots:
        shot = dict(entry)
        report.shot = shot['id']
        if not shot.get('block'):
            report.fail('DIAGNOSTIC_INPUT', 'Missing time block, cross-shot continuity cannot be established')
            shot['block'] = f"unknown:{shot['id']}"
        for group_name, keys in (
            ('geometry', ('obstacles', 'contacts', 'camera_checks', 'foreground', 'crouches', 'apertures')),
            ('state', ('persistent', 'seating', 'crowd_pairs', 'swaps', 'collective', 'templates', 'magic')),
        ):
            existing = shot.get(group_name)
            group = dict(existing) if isinstance(existing, dict) else {}
            missing = [key for key in keys if not isinstance(group.get(key), list)]
            if missing:
                report.fail('DIAGNOSTIC_INPUT', f"Missing {group_name} records: {', '.join(missing)}")
                for key in missing:
                    group[key] = []
            shot[group_name] = group
        # Keep incomplete timed rows from suppressing other evidence in a shot.
        timed_groups = (
            (shot['geometry'], ('contacts', 'camera_checks', 'foreground', 'crouches', 'apertures'), ('start', 'end')),
            (shot['state'], ('magic',), ('anticipation', 'end')),
            (shot['state'], ('collective',), ('baseline', 'cue', 'end')),
        )
        for group, keys, bounds in timed_groups:
            for key in keys:
                valid = []
                for row in group[key]:
                    times = [row.get(bound) for bound in bounds] if isinstance(row, dict) else []
                    if (not times or not all(type(time) is int for time in times)
                            or times != sorted(times) or times[0] < shot['start'] or times[-1] > shot['end']
                            or (key == 'magic' and not shortest <= times[-1] - times[0] + 1 <= longest)
                            or (key == 'collective' and times[0] == times[1])):
                        report.fail('DIAGNOSTIC_INPUT', f'Skipping incomplete or invalid interval in {key}')
                        continue
                    valid.append(row)
                group[key] = valid
        for key in ('cast', 'props'):
            if not isinstance(shot.get(key), list):
                report.fail('DIAGNOSTIC_INPUT', f'Missing {key} mapping')
                shot[key] = []
        if shot['state'].get('occupied_audience') is None:
            report.fail('DIAGNOSTIC_INPUT', 'Audience occupancy is unspecified')
            shot['state']['occupied_audience'] = False
        if shot.get('min_audience_in_camera') is None:
            report.fail('DIAGNOSTIC_INPUT', 'In-camera audience minimum is unspecified')
            shot['min_audience_in_camera'] = 0
        if not shot['geometry']['camera_checks']:
            report.fail('MISSING_CAMERA_WITNESS', 'No ray witness is mapped for this shot')
        result.append(shot)
    report.shot = None
    return result


def visual_findings(scene, graph, camera, shot, frame, *, partial_preview=False):
    findings = audit_framing(scene, graph, camera, shot, frame, partial_preview=partial_preview)
    # Slate lettering is not a sign. The dedicated overlay check controls its use.
    slates = visual_workprint_names(scene, graph, camera)
    return [*findings, *audit_signage(scene, graph, camera, ignore=slates)]


def check_render_picture(ledger, context, shot, report, camera, frame, *, partial_preview, payoffs=(),
                         occupancy_only=False):
    def inspect(graph):
        if ledger is None:
            failures, triangles = [], None
        else:
            failures = ledger.check_frame(
                context.scene, context.layer, graph, shot, frame, render_names=context.world_render_names)
            triangles = triangles_in_graph(graph) if not failures else None
        findings = (visual_findings(context.scene, graph, camera, shot, frame, partial_preview=partial_preview)
                    if not failures and (triangles is None or triangles <= TRIANGLE_BUDGET) else ())
        missing = inspect_cut_magic(context.scene, context.layer, graph, payoffs, frame)
        native_audience = (
            inspect_native_audience(context, shot, camera, graph, frame, geometry=not occupancy_only, ledger=ledger)
            if rows_for(shot) and not failures and (triangles is None or triangles <= TRIANGLE_BUDGET) else None
        )
        if native_audience and 'world_state_failures' in native_audience:
            failures.extend(native_audience['world_state_failures'])
            native_audience = None
        return failures, triangles, findings, missing, native_audience

    try:
        failures, triangles, findings, missing, native_audience = evaluate_render_graph(context.scene, context.layer, inspect)
    except AUDIT_ERRORS as error:
        report.fail('RENDER_GRAPH_INPUT', f'{type(error).__name__}: {error}')
        return False
    context.native_audience = native_audience
    context.native_audience_collision = native_audience is not None and not occupancy_only
    for entity_id, detail in failures:
        report.fail('WORLD_OCCUPANCY', detail, [entity_id])
    over_budget = triangles is not None and triangles > TRIANGLE_BUDGET
    if over_budget:
        report.fail('GEOMETRY_BUDGET', f'{triangles:,} evaluated render triangles exceed the {TRIANGLE_BUDGET:,} cap')
    for code, detail, names in findings:
        report.fail(code, detail, names)
    for code, detail, names in missing:
        report.fail(code, detail, names)
    return not failures and not over_budget and not missing


def evaluate_frame(context, camera, ledger, shot, report, coverage, frame, *, occupancy_only,
                   partial_preview, payoffs=()):
    report.frame = frame
    context.set_frame(frame)
    if context.scene.camera != camera:
        context.scene.camera = camera
    record_frame(coverage, shot['id'], frame)
    if not check_render_picture(ledger, context, shot, report, camera, frame,
                                partial_preview=partial_preview, payoffs=payoffs, occupancy_only=occupancy_only):
        return False
    if not occupancy_only:
        # The render dependency graph is released at the end of its callback.
        # Refresh the viewport graph for legacy geometry without re-stepping simulation.
        context.refresh_graph(camera)
    return True


@contextmanager
def preview_shot_range(scene, shot, path):
    original = scene.frame_start, scene.frame_end, scene.frame_step, scene.render.filepath
    try:
        scene.frame_start, scene.frame_end, scene.frame_step = shot['start'], shot['end'], 1
        scene.render.filepath = str(path)
        yield
    finally:
        scene.frame_start, scene.frame_end, scene.frame_step, scene.render.filepath = original


def evaluate_range(shots, manifest, report, coverage, selected=None, *, diagnostic_only=False,
                   ledger=None, trial_camera=None, occupancy_only=False, preview_target=None,
                   partial_preview=False, cut_payoffs=None):
    cut_payoffs = cut_payoffs or {}
    occupancy_only = occupancy_only or trial_camera is not None
    inventory = {}
    geometry_caches = {}
    last_frame, previous, stored_frames = {}, {}, {}
    try:
        for shot in shots:
            frames = range(shot['start'], shot['end'] + 1) if selected is None else selected.get(shot['id'])
            if not frames:
                continue
            report.shot = shot['id']
            report.frame = None
            try:
                scene = bpy.data.scenes[shot['scene']]
                layer = scene.view_layers[shot['view_layer']]
                if trial_camera is None:
                    camera = camera_for(scene, shot, None if diagnostic_only else manifest['fps'])
                else:
                    camera = layer.objects.get(trial_camera)
                    need(camera is not None and camera.type == 'CAMERA',
                         f'{shot["id"]} trial camera {trial_camera!r} is missing from its saved scene/view layer')
            except AUDIT_ERRORS as error:
                if not diagnostic_only:
                    raise
                report.fail('SCENE_INPUT', str(error))
                continue
            if ledger is not None:
                try:
                    ledger.validate_culling(shot, layer)
                except AUDIT_ERRORS as error:
                    report.frame = frames[0]
                    report.fail('WORLD_CULLING', str(error))
                    return False
            if scene.name not in inventory:
                stored_frames[scene.name] = (scene.frame_current, scene.frame_subframe, scene.camera)
                inventory[scene.name] = () if occupancy_only else (
                    mesh_candidates(candidate_roots(scene), scene.objects),
                    mesh_candidates([o for o in scene.objects if o.get('kreelux_hero_prop')], scene.objects),
                )
            with ExitStack() as stack:
                culling = shot.get('cull_collections', ()) if ledger is not None else ()
                if culling:
                    try:
                        stack.enter_context(apply_location_culling(scene, layer, culling))
                    except AUDIT_ERRORS as error:
                        report.frame = frames[0]
                        report.fail('WORLD_CULLING', str(error))
                        return False
                stack.enter_context(bpy.context.temp_override(scene=scene, view_layer=layer))
                if preview_target is not None:
                    stack.enter_context(preview_shot_range(scene, shot, preview_target))
                layer.update()
                render_names = render_object_names(layer)
                world_render_names = world_render_object_names(layer) if ledger is not None else None
                if camera.name not in render_names:
                    report.frame = frames[0]
                    report.fail('SCENE_INPUT', f'Camera {camera.name!r} is excluded from its shot view layer')
                    return False
                cache = geometry_caches.setdefault((scene.name, layer.name, frozenset(culling)), {})
                complete_shot = len(frames) == shot['end'] - shot['start'] + 1
                entry_transition = None if ledger is None else lambda root, frame: ledger.allows_entry(shot, frame, root)
                context = FrameContext(scene, layer, previous, report, cache, complete_shot=complete_shot,
                                       entry_transition=entry_transition, render_names=render_names,
                                       world_render_names=world_render_names)
                world = scene.rigidbody_world
                for frame in frames:
                    if world and not world.point_cache.is_baked:
                        first = last_frame.get(scene.name, world.point_cache.frame_start - 1) + 1
                        for warm_frame in range(first, frame):
                            context.evaluate(camera, warm_frame)
                    if not evaluate_frame(context, camera, ledger, shot, report, coverage, frame,
                                          occupancy_only=occupancy_only, partial_preview=partial_preview,
                                          payoffs=cut_payoffs.get(shot['id'], ())):
                        return False
                    if not occupancy_only:
                        audit_state(context, shot, frame, diagnostic_only=diagnostic_only)
                        run_check(report, 'GEOMETRY_INPUT', audit_geometry, context, shot, frame,
                                  diagnostic_only=diagnostic_only)
                        allowed = ledger.allowed_roots(shot, frame) if ledger is not None else ((), ())
                        run_check(report, 'SWEEP_INPUT', sweep, context, shot, *inventory[scene.name], *allowed,
                                  diagnostic_only=diagnostic_only)
                    if frame < shot['end'] and any(
                        x['start'] <= frame < x['end'] for x in shot['geometry']['apertures']
                    ):
                        if not evaluate_frame(context, camera, ledger, shot, report, coverage, frame + 0.5,
                                              occupancy_only=occupancy_only, partial_preview=partial_preview,
                                              payoffs=cut_payoffs.get(shot['id'], ())):
                            return False
                        if not occupancy_only:
                            run_check(report, 'GEOMETRY_INPUT', audit_geometry, context, shot, frame + 0.5,
                                      diagnostic_only=diagnostic_only)
                    last_frame[scene.name] = frame
    finally:
        for scene_name, (frame, subframe, camera) in stored_frames.items():
            scene = bpy.data.scenes[scene_name]
            scene.frame_set(frame, subframe=subframe)
            scene.camera = camera
    return True


def output_report(stage, output_dir, *, scoped=False, diagnostic_only=False, partial_preview=False):
    scope = 'scoped_' if scoped else ''
    mode = 'diagnostic_only_' if diagnostic_only else ''
    partial = 'partial_preview_' if partial_preview else ''
    return output_dir / f'{partial}{mode}{scope}{stage}_diagnostic.json'


def require_pass(manifest_file, output_dir, stage='prepreview', *, partial_preview=False):
    """Check the exact saved revision before any authorized render/export call."""
    need(stage in STAGES, f'Unknown stage {stage}')
    manifest_path = Path(manifest_file).resolve()
    manifest = read_json(manifest_path)
    paths = source_files(manifest, manifest_path)
    report = read_json(output_report(stage, Path(output_dir).resolve(), partial_preview=partial_preview))
    need(report['stage'] == stage and report.get('scoped') is False and report.get('diagnostic_only') is False and
         report.get('partial_preview') is partial_preview and
         report['status'] == 'pass' and not report['failures'] and
         (stage != 'prepreview' or report['saved_snapshot'] is True) and
         report['inputs'] == revision_inputs(manifest_path, paths) and
         (report['range_start'], report['range_end']) == (manifest['range_start'], manifest['range_end']),
         f'Render/export blocked by missing, failed, or stale {stage} diagnostic')
    for path, digest in report['evidence_sha256'].items():
        need(file_sha256(Path(path)) == digest, f'Review artifact changed since {stage}: {path}')
    return report


def render_checked_preview(manifest_file, output_dir, *, partial_preview=False):
    """Render the certified Step 11 picture routes as a numbered PNG sequence."""
    return _render_preview(manifest_file, output_dir, partial_preview=partial_preview, rough=False)


def render_rough_cut(manifest_file, output_dir):
    """Render all Step 9 shots for human feedback. Never issue a certificate."""
    return _render_preview(manifest_file, output_dir, partial_preview=False, rough=True)


def render_repair_shots(manifest_file, output_dir, shot_ids):
    """Render only changed and dependent shots for a legacy Blender comparison."""
    need(not isinstance(shot_ids, str), 'Pass a sequence of affected shots')
    selected = set(shot_ids)
    need(selected, 'Name affected shots for the repair comparison')
    return _render_preview(manifest_file, output_dir, partial_preview=False, rough=True, selected=selected)


def _render_preview(manifest_file, output_dir, *, partial_preview, rough, selected=None):
    from render_fast_eevee_shots import mute_compositor_file_outputs

    need(bpy.app.background, 'Run the guarded preview renderer in background Blender')
    manifest_path = Path(manifest_file).resolve()
    manifest = read_json(manifest_path)
    blend = resolve_file(manifest['source']['blend'], manifest_path.parent)
    bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False, use_scripts=False)
    if rough:
        need((manifest['range_start'], manifest['range_end']) == (manifest['full_start'], manifest['full_end']),
             'The human review needs a full cut manifest')
        blueprint_approval_path(manifest, manifest_path)
        directory = 'rough_frames' if selected is None else 'repair_frames'
    else:
        require_pass(manifest_path, output_dir, partial_preview=partial_preview)
        directory = 'preview_frames'
    shots = shot_range(manifest)
    ledger = load_world_state(world_state_path(manifest, manifest_path), shots)
    if selected is not None:
        need(rough and selected <= {shot['id'] for shot in shots}, 'Unknown or unauthorized shot selection')
        shots = [shot for shot in shots if shot['id'] in selected]
    preview = Path(output_dir).resolve() / directory
    preview_target = preview / '######'
    need(not preview.exists(), f'Use a fresh preview take directory: {preview}')
    routes = []
    try:
        configured = set()
        for shot in shots:
            scene = bpy.data.scenes[shot['scene']]
            layer = scene.view_layers[shot['view_layer']]
            camera = camera_for(scene, shot, manifest['fps'])
            if rough:
                ledger.validate_culling(shot, layer)
            routes.append((shot, scene, layer, camera))
            if scene.name in configured:
                continue
            configured.add(scene.name)
            render = scene.render
            render.engine = 'BLENDER_EEVEE'
            render.resolution_percentage = 25
            render.use_sequencer = False
            render.use_motion_blur = False
            render.use_border = False
            render.use_file_extension = True
            render.use_overwrite = False
            render.use_placeholder = False
            render.image_settings.file_format = 'PNG'
            scene.eevee.taa_render_samples = 2
            scene.eevee.use_raytracing = False
            mute_compositor_file_outputs(scene)

        report = Report()
        if not rough:
            evaluate_range(shots, manifest, report, {}, ledger=ledger, occupancy_only=True,
                           preview_target=preview_target, partial_preview=partial_preview)
        if report.events:
            failure = next(iter(report.events.values()))
            location = failure['shot']
            if failure['frame_runs']:
                location += f" f{failure['frame_runs'][0][0]}"
            occupants = ', '.join(failure['objects'])
            suffix = f' ({occupants})' if occupants else ''
            raise RuntimeError(f"Preview blocked at {location}: {failure['detail']}{suffix}")

        preview.mkdir(parents=True)
        for shot, scene, layer, camera in routes:
            with (apply_location_culling(scene, layer, shot.get('cull_collections', ())),
                  preview_shot_range(scene, shot, preview_target)):
                need(camera.name in render_object_names(layer), f"{shot['id']} excludes its preview camera")
                scene.camera = camera
                need(bpy.ops.render.render(animation=True, scene=scene.name, layer=layer.name) == {'FINISHED'},
                     f"Preview rendering stopped in {shot['id']}")
            for frame in range(shot['start'], shot['end'] + 1):
                path = preview / f'{frame:06d}.png'
                need(path.is_file() and path.stat().st_size > 0, f"{shot['id']} is missing preview frame {frame}")
        return preview
    finally:
        bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False, use_scripts=False)


def run(manifest_file, output_dir, *, stage='prepreview', shot_ids=None, frame_range=None,
        diagnostic_only=False, camera_trial=None, partial_preview=False):
    """Evaluate the current saved project revision and write an auditable JSON gate."""
    need(stage in STAGES, f'Unknown stage {stage}')
    manifest_path = Path(manifest_file).resolve()
    output = Path(output_dir).resolve()
    output.mkdir(parents=True, exist_ok=True)
    report = Report()
    manifest, hashes, evidence = {}, {}, {}
    coverage, prior_waivers = {}, []
    scoped = shot_ids is not None or frame_range is not None or camera_trial is not None
    diagnostic_only = diagnostic_only or camera_trial is not None
    saved_snapshot = False
    try:
        need(not scoped or stage == 'prepreview', 'Scope selectors apply only to prepreview')
        need(not diagnostic_only or stage == 'prepreview', 'Diagnostic-only mode applies only to prepreview')
        manifest = read_json(manifest_path)
        if partial_preview:
            need(stage in ('prepreview', 'review') and camera_trial is None,
                 '--partial-preview is for excerpt prepreview and review only')
            need((manifest['range_start'], manifest['range_end']) != (manifest['full_start'], manifest['full_end']),
                 '--partial-preview requires an approved excerpt. A scoped selection does not make a full cut partial.')
        if stage == 'prepreview' and bpy.app.background:
            snapshot = resolve_file(manifest['source']['blend'], manifest_path.parent)
            need(Path(bpy.data.filepath).resolve() == snapshot, 'Audit must start with the approved .blend')
            bpy.ops.wm.open_mainfile(filepath=str(snapshot), load_ui=False, use_scripts=False)
            saved_snapshot = True
        # Strict prepreview reports bookkeeping failures and still evaluates the picture leniently.
        # The failure keeps the report uncertified, so certification still needs a complete manifest.
        lenient = diagnostic_only
        try:
            shots = shot_range(manifest, diagnostic_only=diagnostic_only)
        except AUDIT_ERRORS as error:
            if lenient or stage != 'prepreview':
                raise
            report.fail('audit_input_or_execution_error', f'{type(error).__name__}: {error}')
            lenient = True
            shots = shot_range(manifest, diagnostic_only=True)
        ledger = None
        cut_payoffs = {}
        trial_camera = None
        if camera_trial is not None:
            need(shot_ids is None and frame_range is None, 'Use only one scope selector')
            need(isinstance(camera_trial, (tuple, list)) and len(camera_trial) == 2 and
                 all(isinstance(item, str) and item for item in camera_trial),
                 'Supply the trial shot ID and exact trial camera name')
            trial_id, trial_camera = camera_trial
            trial = next((shot for shot in shots if shot['id'] == trial_id), None)
            need(trial is not None, f'Unknown trial shot ID: {trial_id}')
            verify_scene_fps([trial], manifest['fps'], report)
        else:
            verify_scene_fps(shots, manifest['fps'], report)
        timeline_ok = not any(event['code'] in ('SCENE_INPUT', 'FPS_MISMATCH') for event in report.events.values())
        if camera_trial is not None:
            snapshot = resolve_file(manifest['source']['blend'], manifest_path.parent)
            need(Path(bpy.data.filepath).resolve() == snapshot and not bpy.data.is_dirty,
                 'Open the saved manifest .blend for the camera trial')
            ledger_file = world_state_path(manifest, manifest_path)
            receipt = blueprint_approval_path(manifest, manifest_path)
            hashes = revision_inputs(manifest_path, {'blend': snapshot, 'world_state': ledger_file,
                                                    'blueprint_approval': receipt})
            ledger = load_world_state(ledger_file, shots)
            # The alternate camera changes framing only. Retain the approved
            # location, block, view layer and any mapped subframe samples.
            geometry = {'apertures': [], **trial.get('geometry', {})}
            shots = [{**trial, 'geometry': geometry}]
        elif timeline_ok and not lenient:
            try:
                files = source_files(manifest, manifest_path)
                hashes = revision_inputs(manifest_path, files)
                ledger = load_world_state(files['world_state'], shots)
                validate_waivers(manifest, shots)
                if stage == 'review':
                    certificate = require_pass(manifest_path, output, partial_preview=partial_preview)
                    evidence.update(certificate['evidence_sha256'])
                    prior_waivers = certificate['waivers_used']
                else:
                    cues = verify_cues(manifest, files)
                    cut_payoffs = check_plan(shots, cues, manifest, read_json(files['world_map']), ledger=ledger)
            except AUDIT_ERRORS as error:
                if stage != 'prepreview':
                    raise
                report.fail('audit_input_or_execution_error', f'{type(error).__name__}: {error}')
                lenient, ledger = True, None
                # Re-read to drop waivers already attached to the strict shot list.
                manifest = read_json(manifest_path)
                shots = shot_range(manifest, diagnostic_only=True)
        if lenient and camera_trial is None:
            snapshot = resolve_file(manifest['source']['blend'], manifest_path.parent)
            need(Path(bpy.data.filepath).resolve() == snapshot and not bpy.data.is_dirty,
                 'Open the saved manifest .blend for diagnostics')
            files = run_check(report, 'MANIFEST_INPUT',
                              lambda: source_files(manifest, manifest_path, require_world_state=False,
                                                   require_blueprint=False),
                              diagnostic_only=True)
            ledger_file = run_check(report, 'WORLD_STATE_INPUT', world_state_path, manifest, manifest_path,
                                    diagnostic_only=True)
            inputs = files if files is not None else {'blend': snapshot}
            receipt = run_check(report, 'BLUEPRINT_INPUT', blueprint_approval_path, manifest, manifest_path,
                                diagnostic_only=True)
            if receipt is not None:
                inputs['blueprint_approval'] = receipt
            if ledger_file is not None:
                inputs['world_state'] = ledger_file
                ledger = run_check(report, 'WORLD_STATE_INPUT', load_world_state, ledger_file, shots,
                                   diagnostic_only=True)
            hashes = revision_inputs(manifest_path, inputs)
            if files:
                cues = run_check(report, 'CUE_INPUT', verify_cues, manifest, files, diagnostic_only=True)
                if cues is not None:
                    cut_payoffs = run_check(
                        report, 'MAPPING_INPUT',
                        lambda: check_plan(shots, cues, manifest, read_json(files['world_map']), ledger=ledger),
                        diagnostic_only=True,
                    ) or {}
            # Validate the exact entries without applying a partial waiver list on error.
            allowed = [{**shot} for shot in shots]
            def verified_waivers():
                validate_waivers(manifest, allowed)
                return allowed

            waived_shots = run_check(report, 'WAIVER_INPUT', verified_waivers, diagnostic_only=True)
            if waived_shots is None:
                shots = [{key: value for key, value in shot.items() if key != 'approved_waivers'}
                         for shot in shots]
            else:
                shots = waived_shots
            shots = diagnostic_shots(shots, report, fps=manifest['fps'])
        selected = None if camera_trial is not None else selected_frame_sets(
            shots, shot_ids, frame_range, fps=manifest['fps'])
        selected = include_linked_frames(selected, cut_payoffs)
        occupancy_ok = True
        if stage == 'prepreview' and (lenient or timeline_ok):
            occupancy_ok = evaluate_range(shots, manifest, report, coverage, selected,
                                           diagnostic_only=lenient, ledger=ledger, trial_camera=trial_camera,
                                           partial_preview=partial_preview, cut_payoffs=cut_payoffs)
        report.shot = report.frame = None
        if stage != 'preexecution' and camera_trial is None and occupancy_ok and (lenient or timeline_ok):
            review_manifest = {**manifest, 'shots': shots}
            if scoped:
                edited = set(shot_ids) if shot_ids is not None else {
                    shot['id'] for shot in shots if shot['start'] <= frame_range[1] and shot['end'] >= frame_range[0]
                }
                review_manifest = {**manifest, 'shots': [shot for shot in shots if shot['id'] in edited]}
            artifact_paths = audit_review(review_manifest, output, stage, report.fail,
                                          diagnostic_only=lenient, partial_preview=partial_preview)
            evidence.update({str(path): file_sha256(Path(path)) for path in artifact_paths})
    except AUDIT_ERRORS as error:
        report.fail('audit_input_or_execution_error', f'{type(error).__name__}: {error}')
    result = {
        'stage': stage, 'status': 'fail' if report.events else 'pass', 'blend': bpy.data.filepath,
        'range_start': manifest.get('range_start'), 'range_end': manifest.get('range_end'),
        'saved_snapshot': saved_snapshot, 'scoped': scoped, 'diagnostic_only': diagnostic_only,
        'partial_preview': partial_preview,
        'requested_scope': {'shots': shot_ids, 'frame_range': frame_range} if scoped else None,
        'audited_shots': coverage,
        'inputs': hashes, 'evidence_sha256': evidence,
        'waivers_used': [*prior_waivers, *report.waivers.values()],
        'failures': list(report.events.values()),
    }
    if camera_trial is not None:
        result['requested_scope'] = {'camera_trial': camera_trial}
        destination = output / 'camera_trial_prepreview_diagnostic.json'
    else:
        destination = output_report(stage, output, scoped=scoped, diagnostic_only=diagnostic_only,
                                    partial_preview=partial_preview)
    temporary = destination.with_suffix('.json.tmp')
    temporary.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    temporary.replace(destination)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest')
    parser.add_argument('output_dir')
    parser.add_argument('stage', choices=STAGES)
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument('--shots', nargs='+', metavar='ID')
    scope.add_argument('--frame-range', '--frames', nargs=2, type=int, metavar=('START', 'END'))
    scope.add_argument('--camera-trial', nargs=2, metavar=('SHOT', 'CAMERA'),
                       help='Check world occupancy and framing with an alternate camera, without certifying')
    parser.add_argument('--diagnostic-only', action='store_true', help='Check available evidence without certifying')
    parser.add_argument('--partial-preview', action='store_true', help='Permit slates only on an approved excerpt')
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    if args.stage != 'prepreview':
        if args.shots is not None or args.frame_range is not None or args.camera_trial is not None:
            parser.error('Scope selectors apply only to prepreview')
        if args.diagnostic_only:
            parser.error('Diagnostic-only mode applies only to prepreview')
    result = run(args.manifest, args.output_dir, stage=args.stage, shot_ids=args.shots, frame_range=args.frame_range,
                 diagnostic_only=args.diagnostic_only, camera_trial=args.camera_trial, partial_preview=args.partial_preview)
    print(f"Kreelux {result['stage']}: {result['status']}")
    if result['status'] != 'pass':
        raise RuntimeError('Kreelux diagnostic failed. See the JSON report.')

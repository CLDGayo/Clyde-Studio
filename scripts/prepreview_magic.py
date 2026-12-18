"""Validate a photographed clap and its magic doubling across an existing cut."""
from dataclasses import dataclass
import re
from types import SimpleNamespace

import bpy

from prepreview_geometry import _Mesh, _penetrates
from world_state import render_object_names


@dataclass(frozen=True)
class Clap:
    link_id: str
    frame: int
    meshes: tuple
    palms: tuple


@dataclass(frozen=True)
class Population:
    link_id: str
    frame: int
    members: tuple


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _creatures(shot, identity_key, belongs_to):
    scene = bpy.data.scenes[shot['scene']]
    creatures = {}
    for actor in shot['cast']:
        if actor['kind'] != 'creature':
            continue
        root = scene.objects[actor['root']]
        identity = root.get(identity_key)
        if identity is None:
            continue
        _require(type(identity) in (int, str) and identity != '' and identity not in creatures,
                 f"{shot['id']} has a repeated or invalid magic creature identity")
        primary = {}
        for name in actor['meshes']:
            obj = scene.objects[name]
            part = re.findall(r'[a-z]+', name.rsplit('|', 1)[-1].casefold())
            if obj.type == 'MESH' and part and part[0] in ('body', 'head') and belongs_to(obj, root):
                if part in (['body'], ['head'], ['head', 'plush']):
                    primary.setdefault(part[0], []).append(name)
        _require(set(primary) == {'body', 'head'},
                 f"{shot['id']} magic creature {root.name} needs its actual body and head surfaces")
        creatures[identity] = (root.name, tuple(primary['body']), tuple(primary['head']))
    return creatures


def _clap(cause, cue, mapping, belongs_to):
    scene = bpy.data.scenes[cause['scene']]
    link = mapping['magic_payoff']
    meshes, palms = link['clap_meshes'], link['palm_points']
    actor = next((actor for actor in cause['cast'] if actor['root'] == link['clap_actor']), None)
    _require(actor is not None and actor['kind'] == 'blocky' and
             isinstance(meshes, list) and len(meshes) == 2 and len(set(meshes)) == 2 and
             isinstance(palms, list) and len(palms) == 2 and len(set(palms)) == 2 and
             set(meshes) <= set(mapping['assets']).intersection(actor['meshes']),
             f"{cue['id']} needs two photographed opposite arm meshes of the same cast actor")
    root = scene.objects[actor['root']]
    for side, name, point in zip(('left', 'right'), meshes, palms):
        obj, palm = scene.objects[name], scene.objects[point]
        words = set(re.findall(r'[a-z]+', name.rsplit('|', 1)[-1].casefold()))
        _require(obj.type == 'MESH' and side in words and words.intersection({'arm', 'hand', 'palm'}) and
                 belongs_to(obj, root) and palm.type == 'EMPTY' and palm.parent == obj,
                 f"{cue['id']} needs a palm surface anchor on {root.name}'s {side} arm")
    return Clap(cue['id'], cue['frame'], tuple(meshes), tuple(palms))


def verify_cut_payoff(shots, cues, cause, cue, mapping, used_payoffs, belongs_to):
    """Return frame-specific native checks for both sides of the same authored beat."""
    clap = _clap(cause, cue, mapping, belongs_to)
    link = mapping['magic_payoff']
    payoff_id = link['cue']
    payoff = cues.get(payoff_id)
    _require(payoff is not None and payoff['kind'] == 'literal' and payoff_id not in used_payoffs,
             f"{cue['id']} needs a distinct aligned literal payoff cue")
    count = cue.get('count')
    _require(type(count) is int and count > 1 and count % 2 == 0 and payoff.get('count') == count,
             f"{cue['id']} and {payoff_id} need the same reviewed doubling count")
    target = next((shot for shot in shots if shot['start'] == cause['end'] + 1), None)
    _require(target is not None and target['block'] == cause['block'] and target['location'] == cause['location'],
             f"{cue['id']} needs the next approved shot in the same location and Scene Block")
    frame = payoff['frame']
    _require(clap.frame < frame and target['start'] <= frame <= target['end'] and frame in target['review_cue_frames'],
             f"{payoff_id} must be mapped to its actual next-shot review frame")
    target_entry = next((item for item in target['cue_map'] if item['cue'] == payoff_id), None)
    _require(target_entry is not None and 'magic_payoff' not in target_entry,
             f"{payoff_id} requires an independent next-shot camera witness")
    identity_key = link['identity_property']
    _require(isinstance(identity_key, str) and identity_key.strip(),
             f"{cue['id']} needs the saved creature identity property")
    before = _creatures(cause, identity_key, belongs_to)
    after = _creatures(target, identity_key, belongs_to)
    _require(before.keys() == after.keys() and len(after) == count,
             f"{cue['id']} needs {count} matching creature identities across the cut")
    selected = link['spawn_roots']
    _require(isinstance(selected, list) and len(selected) == count // 2 and len(set(selected)) == len(selected),
             f"{cue['id']} requires {count // 2} distinct authored spawn events to double the population")
    source_identities = {member[0]: identity for identity, member in before.items()}
    events = {event['root']: event for event in cause['state']['magic']}
    for root in selected:
        event = events.get(root)
        _require(root in source_identities and event is not None and
                 clap.frame < event['spawn'] < event['end'] <= cause['end'],
                 f"{cue['id']} spawn {root!r} must follow its visible cause and settle before the cut")
    subjects = {row['subject'] for row in target['geometry']['camera_checks']
                if row['point'] in target_entry['witnesses'] and row['start'] <= frame <= row['end']}
    spawned_surfaces = {name for root in selected for group in after[source_identities[root]][1:] for name in group}
    _require(not subjects.isdisjoint(spawned_surfaces),
             f"{payoff_id} requires a camera ray on the body or head of a newly spawned creature")
    first, last = clap.frame, cause['end']
    unspawned = set(selected)
    cause_checks = [clap]
    for sample in range(first, last + 1):
        members = tuple((*member, member[0] not in unspawned or events[member[0]]['spawn'] <= sample)
                        for member in before.values())
        cause_checks.append(Population(cue['id'], sample, members))
    settled = tuple((*member, True) for member in after.values())
    target_checks = tuple(Population(cue['id'], sample, settled)
                          for sample in range(target['start'], frame + 1))
    used_payoffs.add(payoff_id)
    return tuple(cause_checks), target['id'], target_checks, set(selected)


def include_linked_frames(selection, requirements):
    if selection is None:
        return None
    linked = {check.link_id for shot in selection for check in requirements.get(shot, ())}
    expanded = {shot: set(frames) for shot, frames in selection.items()}
    for shot, checks in requirements.items():
        for check in checks:
            if check.link_id in linked:
                expanded.setdefault(shot, set()).add(check.frame)
    return {shot: sorted(frames) for shot, frames in expanded.items()}


def _check_clap(scene, graph, clap, visible, tolerance):
    if not set(clap.meshes) <= visible:
        return ('MAGIC_CLAP_HIDDEN', f'{clap.link_id} is missing a clap mesh', clap.meshes)
    ctx = SimpleNamespace(depsgraph=graph)
    first, second = (_Mesh(ctx, scene.objects[name]).load(graph) for name in clap.meshes)
    points = [scene.objects[name].evaluated_get(graph).matrix_world.translation for name in clap.palms]
    gaps = [first.bvh.find_nearest(points[0])[3], second.bvh.find_nearest(points[1])[3], (points[0]-points[1]).length]
    if max(gaps) > tolerance or _penetrates(first, second, tolerance, graph):
        return ('MAGIC_CLAP_CONTACT', f'{clap.link_id} lacks a clear paired palm contact within 1 mm', clap.meshes)
    return None


def inspect_cut_magic(scene, layer, graph, requirements, frame):
    applicable = [requirement for requirement in requirements if requirement.frame == frame]
    if not applicable:
        return []
    eligible = render_object_names(layer)
    visible = {item.object.original.name for item in graph.object_instances
               if item.show_self and not item.is_instance and item.object.type == 'MESH'
               and not item.object.hide_render and item.object.visible_camera and not item.object.is_holdout
               and len(item.object.data.polygons) and item.object.original.name in eligible}
    failures = []
    for requirement in applicable:
        if isinstance(requirement, Clap):
            failure = _check_clap(scene, graph, requirement, visible, .001 / scene.unit_settings.scale_length)
            if failure:
                failures.append(failure)
            continue
        for root, body, head, expected in requirement.members:
            has_body, has_head = not visible.isdisjoint(body), not visible.isdisjoint(head)
            if (expected and not (has_body and has_head)) or (not expected and (has_body or has_head)):
                failures.append(('MAGIC_POPULATION', f'{requirement.link_id} has incorrect native body or head visibility', (root,)))
    return failures

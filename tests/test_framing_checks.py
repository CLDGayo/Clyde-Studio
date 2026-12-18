"""Blender 5.2.5 fixtures for target framing and unregistered visual defects."""

from pathlib import Path
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))

from build_modular_set import ray_surface
from prepreview_optics import SUN_RAY_TAG
from fast_eevee_scene import evaluate_render_graph
from frame_camera import action_trace, frame_camera, target_bounds
from prepreview_audit import visual_findings
from prepreview_framing import audit_framing, visual_workprint_names


def add_object(scene, name, data=None, parent=None):
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.parent = parent
    return obj


def cube(name, location, dimensions, parent=None):
    bpy.ops.mesh.primitive_cube_add(size=1)
    obj = bpy.context.object
    obj.name = name
    obj.parent = parent
    obj.location = location
    obj.scale = dimensions
    return obj


def fixture():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.resolution_x = 1080
    scene.render.resolution_y = 1920
    camera = add_object(scene, 'Vertical camera', bpy.data.cameras.new('Lens'))
    scene.camera = camera
    actor = add_object(scene, 'Clyde')
    actor.location.z = -4
    actor['kreelux_hero'] = True
    cube('Head', (0, 0, 0), (0.45, 0.65, 0.5), actor)
    eye = add_object(scene, 'Clyde Left Eye', parent=actor)
    eye.location = (0.05, 0.09, 0.253)
    mouth = add_object(scene, 'Lower decal guide', parent=actor)
    mouth['kreelux_face_feature'] = 'mouth'
    mouth.location = (0, -0.075, 0.254)
    shot = {
        'id': 'S001',
        'start': 1,
        'end': 3,
        'face_actions': [{'actor': actor.name, 'kind': 'eating', 'start': 1, 'end': 3}],
    }
    return scene, camera, actor, eye, mouth, shot


def report(scene, camera, shot, *, partial=False):
    scene.frame_set(1)
    return evaluate_render_graph(scene, bpy.context.view_layer, lambda graph: audit_framing(
        scene, graph, camera, shot, 1, partial_preview=partial,
    ))


def matching(findings, code, name):
    return [detail for kind, detail, objects in findings if kind == code and name in objects]


def test_render_framing():
    scene, camera, actor, eye, mouth, shot = fixture()
    assert report(scene, camera, shot) == [], 'Centered acting must pass.'

    eye.location.y = 1.30
    findings = report(scene, camera, shot)
    assert matching(findings, 'FACE_FRAMING', eye.name), findings
    eye.location.y = 0.09

    # Scene discovery cannot substitute a bystander's visible face.
    stranger = add_object(scene, 'Other actor')
    other_eye = add_object(scene, 'Other Eye', parent=stranger)
    other_eye.location = (0, 0, -4)
    eye.hide_render = True
    findings = report(scene, camera, shot)
    assert matching(findings, 'FACE_EVIDENCE', actor.name), findings
    eye.hide_render = False

    blocker = cube('Unregistered foreground obstruction', (0, 0, -0.35), (0.8, 0.8, 0.01))
    findings = report(scene, camera, shot)
    blockers = matching(findings, 'NEAR_PLANE_BLOCKER', blocker.name)
    assert any('sampled frame area' in finding for finding in blockers), findings
    assert any(eye.name in finding for finding in blockers), findings
    partial_findings = report(scene, camera, shot, partial=True)
    assert matching(partial_findings, 'NEAR_PLANE_BLOCKER', blocker.name), partial_findings

    # An approved composition may still fail an exact face ray.
    shot['near_plane_exemptions'] = [{
        'object': blocker.name, 'start': 1, 'end': 3, 'approved_by': 'user', 'reason': 'Foreground screen',
    }]
    blocker.scale = (0.012, 0.012, 0.01)
    blocker.location.y = mouth.location.y * 0.35 / (4 - mouth.location.z)
    findings = report(scene, camera, shot)
    blockers = matching(findings, 'NEAR_PLANE_BLOCKER', blocker.name)
    assert blockers and all('sampled frame area' not in finding for finding in blockers), findings
    assert any(mouth.name in finding for finding in blockers), findings
    bpy.data.objects.remove(blocker, do_unlink=True)
    shot.pop('near_plane_exemptions')

    embedded = cube('Camera-enclosing shell', (0, 0, 0), (0.8, 0.8, 0.8))
    findings = report(scene, camera, shot)
    assert matching(findings, 'CAMERA_INSIDE_BODY', embedded.name), findings
    bpy.data.objects.remove(embedded, do_unlink=True)

    text = bpy.data.curves.new('Plain fixture text', 'FONT')
    text.body = 'DEBUG RANGE SLATE F001-F010'
    text.align_x = 'CENTER'
    text.size = 0.16
    slate = add_object(scene, 'Generic text', text)
    slate.location.z = -2
    findings = report(scene, camera, shot)
    assert matching(findings, 'WORKPRINT_OVERLAY', slate.name), findings
    assert report(scene, camera, shot, partial=True) == [], 'Explicit partial previews can use a range slate.'
    overlay_names = evaluate_render_graph(scene, bpy.context.view_layer, lambda graph: visual_workprint_names(
        scene, graph, camera,
    ))
    assert overlay_names == {slate.name}, overlay_names
    slate.location.x = 100
    assert report(scene, camera, shot) == [], 'A slate outside the camera must not fail.'


def test_render_instances():
    scene, camera, _, _, _, shot = fixture()
    library = bpy.data.collections.new('Set dressing instance source')
    prop = cube('Unlisted instance mesh', (0, 0, 0), (0.8, 0.8, 0.01))
    for collection in list(prop.users_collection):
        collection.objects.unlink(prop)
    library.objects.link(prop)
    placement = add_object(scene, 'Set dressing placement')
    placement.instance_type = 'COLLECTION'
    placement.instance_collection = library
    placement.location.z = -0.32
    findings = report(scene, camera, shot)
    assert matching(findings, 'NEAR_PLANE_BLOCKER', prop.name), findings
    placement.hide_render = True
    assert report(scene, camera, shot) == [], 'A disabled instance cannot block the camera.'


def test_semantic_face_activation():
    scene, camera, actor, eye, _, shot = fixture()
    shot.pop('face_actions')
    eye.location.y = 1.30
    stranger = add_object(scene, 'Offscreen extra speaking')
    shot['cue_map'] = [{'actor': stranger.name}]
    assert report(scene, camera, shot) == [], 'Unrelated acting must not nominate Clyde.'
    shot['cue_map'] = [{'actor': actor.name}]
    findings = report(scene, camera, shot)
    assert matching(findings, 'FACE_FRAMING', eye.name), findings
    shot['cue_map'] = []
    actor.animation_data_create()
    actor.animation_data.action = bpy.data.actions.new('Talk_Gesture')
    findings = report(scene, camera, shot)
    assert matching(findings, 'FACE_FRAMING', eye.name), findings


def test_legacy_cast_and_sun_cards():
    scene, camera, actor, eye, _, shot = fixture()
    shot.pop('face_actions')
    del actor['kreelux_hero']
    shot['cast'] = [{'root': actor.name, 'expressions': {'shouts': []}}]
    shot['cue_map'] = [{'actor': actor.name}]
    eye.location.y = 1.3
    findings = report(scene, camera, shot)
    assert matching(findings, 'FACE_FRAMING', eye.name), findings
    eye.location.y = .09
    card = cube('Near optical effect', (0, 0, -.30), (.8, .8, .005))
    card[SUN_RAY_TAG] = True
    card.data.materials.append(ray_surface())
    assert report(scene, camera, shot) == [], 'An additive ray transmits the underlying shot.'
    card.material_slots[0].link = 'OBJECT'
    card.material_slots[0].material = bpy.data.materials.new('Opaque replacement')
    findings = report(scene, camera, shot)
    assert matching(findings, 'NEAR_PLANE_BLOCKER', card.name), findings


def test_picture_integration():
    scene, camera, _, eye, _, shot = fixture()
    eye.location.y = 1.30
    blocker = cube('Unrecorded camera blocker', (0, 0, -0.35), (0.8, 0.8, 0.01))
    tree = bpy.data.node_groups.new('Fixture picture', 'CompositorNodeTree')
    tree.interface.new_socket(name='Image', in_out='OUTPUT', socket_type='NodeSocketColor')
    output = tree.nodes.new('NodeGroupOutput')
    slate = tree.nodes.new('CompositorNodeImage')
    slate.label = 'Workprint debug overlay'
    link = tree.links.new(slate.outputs['Image'], output.inputs['Image'])
    scene.compositing_node_group = tree
    findings = evaluate_render_graph(scene, bpy.context.view_layer, lambda graph: visual_findings(
        scene, graph, camera, shot, 1,
    ))
    assert matching(findings, 'FACE_FRAMING', eye.name), findings
    assert matching(findings, 'NEAR_PLANE_BLOCKER', blocker.name), findings
    assert matching(findings, 'WORKPRINT_OVERLAY', slate.name), findings
    shot['face_actions'] = None
    findings = report(scene, camera, shot)
    assert matching(findings, 'FRAMING_INPUT', camera.name), findings
    assert matching(findings, 'WORKPRINT_OVERLAY', slate.name), findings
    assert matching(findings, 'NEAR_PLANE_BLOCKER', blocker.name), findings
    tree.links.remove(link)
    assert not matching(report(scene, camera, shot), 'WORKPRINT_OVERLAY', slate.name)


def test_target_bounds():
    scene, camera, actor, _, _, _ = fixture()
    targets = [actor, cube('Secondary framing target', (2, 1, 2), (0.4, 1.7, 2.2))]
    camera.data.shift_x, camera.data.shift_y = 0.07, -0.13
    bpy.context.view_layer.update()
    points = target_bounds(bpy.context.evaluated_depsgraph_get(), targets)
    for projection in ('PERSP', 'ORTHO'):
        camera.data.type = projection
        frame_camera(scene, camera, targets, view_from=(1, -3, 1), margin=0.11)
        bpy.context.view_layer.update()
        for location in points:
            uv = world_to_camera_view(scene, camera, location)
            assert 0.1099 <= uv.x <= 0.8901 and 0.1099 <= uv.y <= 0.8901, (projection, uv)
            assert camera.data.clip_start <= uv.z < camera.data.clip_end, (projection, uv)

    control = add_object(scene, 'Externally controlled position')
    control.location = (30, -12, 0)
    constraint = camera.constraints.new('COPY_LOCATION')
    constraint.target = control
    bpy.context.view_layer.update()
    original_scale = camera.data.ortho_scale
    try:
        frame_camera(scene, camera, targets)
    except ValueError as error:
        assert 'Evaluated camera does not fit' in str(error), error
    else:
        raise AssertionError('A constraint overrode the camera fit without an error.')
    assert camera.data.ortho_scale == original_scale


def test_action_trace():
    scene, camera, actor, _, _, _ = fixture()
    rock = add_object(scene, 'Rock tip')
    rock.location = (0.25, 0, -4)
    for obj in (camera, actor):
        obj.keyframe_insert('location', frame=1)
        obj.location.y = -0.6
        obj.keyframe_insert('location', frame=3)
    scene.frame_set(2, subframe=0.25)
    moving = action_trace(scene, camera, actor, rock, [1, 2, 3])
    assert abs(moving['subject_delta'][1]) < 1e-5, moving
    assert moving['relative_delta'][1] > 0.2, moving
    camera.animation_data_clear()
    camera.location.y = 0
    still = action_trace(scene, camera, actor, rock, [1, 2, 3])
    assert still['subject_delta'][1] > 0.2 and not still['outside'], still
    rock.location.x = 5
    assert action_trace(scene, camera, actor, rock, [1, 3])['outside'] == [1, 3]
    assert scene.frame_current == 2 and scene.frame_subframe == 0.25 and scene.camera == camera


if __name__ == '__main__':
    test_action_trace()
    test_render_framing()
    test_render_instances()
    test_semantic_face_activation()
    test_legacy_cast_and_sun_cards()
    test_picture_integration()
    test_target_bounds()
    print('FRAMING_FIXTURES_PASSED')

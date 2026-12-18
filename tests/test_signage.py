"""Blender 5.2.5 regression for auto-discovered sign margins."""

from math import pi
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_signage import BOARD_TAG, TEXT_TAG, build_signage
from fast_eevee_scene import evaluate_render_graph
from prepreview_signage import audit_signage


def camera(scene, position, subject):
    data = bpy.data.cameras.new("Sign review camera")
    data.type = "ORTHO"
    data.ortho_scale = 8
    obj = bpy.data.objects.new(data.name, data)
    scene.collection.objects.link(obj)
    obj.location = position
    obj.rotation_euler = (Vector(subject) - obj.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = obj
    return obj


def check(scene, shot_camera, *, ignore=()):
    return evaluate_render_graph(
        scene, bpy.context.view_layer,
        lambda graph: audit_signage(scene, graph, shot_camera, ignore=ignore),
    )


def check_collection_instances(scene, shot_camera):
    collection = bpy.data.collections.new("Sign assets")
    scene.collection.children.link(collection)
    board, lettering = build_signage("Lettering sample", "Exit", 1.2, 0.4, collection=collection)
    scene.collection.children.unlink(collection)
    instances = []
    for index, position in enumerate((-1.3, 1.3)):
        root = bpy.data.objects.new(f"Sign instance {index}", None)
        scene.collection.objects.link(root)
        root.instance_type = "COLLECTION"
        root.instance_collection = collection
        root.location.x = position
        instances.append(root)
    assert not check(scene, shot_camera)
    lettering.scale *= 1.4
    results = check(scene, shot_camera)
    assert [(code, objects) for code, _, objects in results] == [
        ("SIGN_TEXT_OVERFLOW", (lettering.name, board.name)),
    ], results
    for root in instances:
        bpy.data.objects.remove(root, do_unlink=True)
    bpy.data.collections.remove(collection)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.resolution_x, scene.render.resolution_y = 1080, 1920
    shot_camera = camera(scene, (0, 0, 10), (0, 0, 0))
    check_collection_instances(scene, shot_camera)

    prior_material = bpy.data.materials.new("Kreelux Sign Board")
    prior_color = tuple(prior_material.diffuse_color)
    text = "Return your library books at the front desk"
    board, lettering = build_signage("Library notice", text, 2.4, 1.8)
    assert " ".join(lettering.data.body.split()) == text
    assert "\n" in lettering.data.body, lettering.data.body
    assert board.data.materials[0] != prior_material
    assert tuple(prior_material.diffuse_color) == prior_color
    assert not check(scene, shot_camera)

    # This legacy sign never appeared in the manifest and has no Kreelux tags.
    del board[BOARD_TAG]
    del lettering[BOARD_TAG]
    del lettering[TEXT_TAG]
    initial_scale = lettering.scale.copy()
    lettering.scale = initial_scale * 1.4
    results = check(scene, shot_camera)
    assert [(code, objects) for code, _, objects in results] == [
        ("SIGN_TEXT_OVERFLOW", (lettering.name, board.name)),
    ], results
    lettering.hide_render = True
    assert not check(scene, shot_camera)
    lettering.hide_render = False
    assert not check(scene, shot_camera, ignore=(lettering.name,))

    # Named board fallback works when an imported sign is unparented.
    bpy.context.view_layer.update()
    lettering_world = lettering.matrix_world.copy()
    lettering.parent = None
    lettering.matrix_world = lettering_world
    results = check(scene, shot_camera)
    assert [item[0] for item in results] == ["SIGN_TEXT_OVERFLOW"], results
    board.hide_render = True
    results = check(scene, shot_camera)
    assert [item[0] for item in results] == ["SIGN_BOARD_MISSING"], results
    lettering.location.x = 100
    assert not check(scene, shot_camera)
    bpy.data.objects.remove(lettering, do_unlink=True)
    bpy.data.objects.remove(board, do_unlink=True)

    # An installed board may use XZ axes, and the shot may turn to face it.
    board, lettering = build_signage("Counter sign", "Exact change only", 2.1, 0.55)
    board.rotation_euler.x = pi / 2
    shot_camera.location = (0, -10, 0)
    shot_camera.rotation_euler = Vector((0, 1, 0)).to_track_quat("-Z", "Y").to_euler()
    bpy.context.view_layer.update()
    assert not check(scene, shot_camera)
    lettering.location.y += 0.20
    results = check(scene, shot_camera)
    assert [item[0] for item in results] == ["SIGN_TEXT_OVERFLOW"], results

    # Also catch legacy lettering converted to a mesh with no manifest or tags.
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(lettering.evaluated_get(graph))
    converted = bpy.data.objects.new("Counter_sign_text", mesh)
    scene.collection.objects.link(converted)
    converted.parent = board
    converted.matrix_basis = lettering.matrix_basis.copy()
    lettering.hide_render = True
    results = check(scene, shot_camera)
    assert [(code, objects) for code, _, objects in results] == [
        ("SIGN_TEXT_OVERFLOW", (converted.name, board.name)),
    ], results
    hidden_layer = bpy.data.collections.new("Holdout lettering")
    scene.collection.children.link(hidden_layer)
    title = bpy.data.curves.new("Invisible canvas", "FONT")
    title.body = "Not rendered"
    hidden_text = bpy.data.objects.new(title.name, title)
    hidden_layer.objects.link(hidden_text)
    hidden_text.matrix_world = lettering.matrix_world.copy()
    bpy.context.view_layer.layer_collection.children[hidden_layer.name].holdout = True
    assert not any(hidden_text.name in names for _, _, names in check(scene, shot_camera))
    print("PASS: deterministic fit, unregistered FONT and mesh overflow, backing, visibility, frustum, rotation, instances")


if __name__ == "__main__":
    main()

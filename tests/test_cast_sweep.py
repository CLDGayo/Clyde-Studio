"""Blender 5.2.5 regression for legacy characters omitted from a shot roster."""

import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy

scripts = Path(os.environ.get("KREELUX_TEST_MODULES", Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(scripts))
from prepreview_audit import FrameContext, Report, candidate_roots, mesh_candidates, sweep
sys.path.append(str(Path(__file__).resolve().parent))
import dress_cast
from test_dress_cast import stock, unpack_faces


def empty(scene, name, parent=None, location=(0, 0, 0)):
    obj = bpy.data.objects.new(name, None)
    scene.collection.objects.link(obj)
    obj.parent = parent
    obj.location = location
    return obj


def piece(name, actor):
    bpy.ops.mesh.primitive_cube_add(size=0.25)
    obj = bpy.context.object
    obj.name = name
    obj.parent = actor
    return obj


def check_cast_sweep():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    bpy.ops.object.camera_add(location=(0, 0, 10))
    camera = bpy.context.object
    scene.camera = camera

    wrapper = empty(scene, "Set staging wrapper")
    performer = empty(scene, "Garden Volunteer | Root", wrapper)
    performer["Face Expression"] = 0
    face_mesh = piece("Garden Volunteer | Costume surface", performer)
    hand_mesh = piece("Garden Volunteer | Hand", performer)
    by_shape = empty(scene, "Untagged modular actor", wrapper, (1, 0, 0))
    for part in ("Head", "Torso", "Left paw"):
        piece(f"Modular actor | {part}", by_shape)

    behind = empty(scene, "Off-camera actor", wrapper, (0, 0, 20))
    behind["Face Expression"] = 0
    piece("Off-camera actor | Costume", behind)
    hidden = empty(scene, "Hidden actor", wrapper)
    hidden["Face Expression"] = 0
    piece("Hidden actor | Costume", hidden).hide_render = True

    scenery = empty(scene, "Stage props", wrapper)
    for part in ("Piano body", "Piano leg", "Piano lid", "Spotlight head"):
        piece(part, scenery)

    report = Report()
    report.shot = "S048"
    report.frame = 1
    ctx = FrameContext(scene, bpy.context.view_layer, {}, report, {}, complete_shot=True)
    ctx.evaluate(camera, 1)
    roots = mesh_candidates(candidate_roots(scene), scene.objects)
    assert {root.name for root, _ in roots} == {performer.name, by_shape.name, hidden.name, behind.name}

    shot = {"cast": [], "state": {"persistent": []}, "min_audience_in_camera": 0, "props": []}
    sweep(ctx, shot, roots, [])
    stray = {event["objects"][0] for event in report.events.values() if event["code"] == "stray_rig"}
    assert stray == {performer.name, by_shape.name}, report.events

    report.events.clear()
    shot["cast"] = [
        {"root": performer.name, "rig": performer.name, "meshes": [face_mesh.name, hand_mesh.name]},
        {"root": by_shape.name, "rig": by_shape.name, "meshes": [obj.name for obj in by_shape.children]},
    ]
    sweep(ctx, shot, roots, [])
    assert not report.events, report.events

    shot["cast"][0]["meshes"].remove(hand_mesh.name)
    sweep(ctx, shot, roots, [])
    assert [event["code"] for event in report.events.values()] == ["mesh_scope"], report.events
    print("PASS: visible untagged legacy cast, hidden and off-camera cast, stage exclusion and exact roster scope")


def check_armature_with_separate_mesh_parent():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    bpy.ops.object.camera_add(location=(0, 0, 10))
    scene.camera = bpy.context.object
    rig = bpy.data.objects.new("Known armature", bpy.data.armatures.new("Known armature data"))
    scene.collection.objects.link(rig)
    wrapper = empty(scene, "Separate character geometry parent")
    wrapper["Face Expression"] = 0
    skinned = []
    for part in ("Head", "Torso", "Left leg"):
        mesh = piece(f"Rigged actor | {part}", wrapper)
        mesh.modifiers.new("Character skin", "ARMATURE").object = rig
        skinned.append(mesh.name)

    assert candidate_roots(scene) == [rig]
    independent = empty(scene, "Independent character under shared parent", wrapper, (1, 0, 0))
    for part in ("Head", "Torso", "Left paw"):
        piece(f"Independent actor | {part}", independent)
    roots = mesh_candidates(candidate_roots(scene), scene.objects)
    assert {root.name for root, _ in roots} == {rig.name, independent.name}

    report = Report()
    report.shot = "S048"
    report.frame = 1
    ctx = FrameContext(scene, bpy.context.view_layer, {}, report, {}, complete_shot=True)
    ctx.evaluate(scene.camera, 1)
    shot = {"cast": [{"root": rig.name, "rig": rig.name, "meshes": skinned}],
            "state": {"persistent": []}, "min_audience_in_camera": 0, "props": []}
    sweep(ctx, shot, roots, [])
    assert [(event["code"], event["objects"]) for event in report.events.values()] == [
        ("stray_rig", [independent.name])
    ], report.events
    print("PASS: separate transform parent does not duplicate known armature, independent unbound actor stays detectable")


def check_dressed_actor():
    """dress() records cover every mesh of a dressed actor; leaving out its hair is caught."""
    rig = stock()
    with TemporaryDirectory() as folder:
        records = dress_cast.dress(rig, dress_cast.LOOKS["jacket_curls"], "day", face_dir=unpack_faces(folder))
    scene = bpy.context.scene
    bpy.ops.object.camera_add(location=(0, 20, 3), rotation=(1.5708, 0, 3.1416))
    scene.camera = bpy.context.object
    roots = mesh_candidates(candidate_roots(scene), scene.objects)
    shot = {"cast": [{"root": rig.name, "rig": rig.name, "meshes": records["meshes"]}],
            "state": {"persistent": []}, "min_audience_in_camera": 0, "props": []}

    def codes():
        report = Report()
        report.shot, report.frame = "S001", 1
        ctx = FrameContext(scene, bpy.context.view_layer, {}, report, {}, complete_shot=True)
        ctx.evaluate(scene.camera, 1)
        sweep(ctx, shot, roots, [])
        return [(event["code"], event["objects"]) for event in report.events.values()]

    assert codes() == []
    hair = f"{rig.name} | day | head"
    shot["cast"][0]["meshes"] = [name for name in records["meshes"] if name != hair]
    assert codes() == [("mesh_scope", sorted([rig.name, hair]))] or codes() == [("mesh_scope", [rig.name, hair])], codes()
    print("PASS: dressed actor's records match its meshes, and a missing hair mesh fails mesh_scope")


if __name__ == "__main__":
    check_cast_sweep()
    check_armature_with_separate_mesh_parent()
    check_dressed_actor()

"""Blender regression fixtures for exclusive wardrobe-slot render visibility."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.append(str(Path(__file__).resolve().parent))

import dress_cast
from prepreview_audit import FrameContext, Report
from prepreview_state import _check_swaps_and_templates, _check_wardrobe_slots, audit_state
from scaffold_manifest import _mesh_inventory, _occupant_candidates
from test_dress_cast import stock, unpack_faces


def make_mesh(name, x, root):
    bpy.ops.mesh.primitive_cube_add(size=0.15, location=(x, 0, 0))
    obj = bpy.context.object
    obj.name = name
    obj.parent = root
    return obj


def check():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    root = bpy.data.objects.new("June legacy root", None)
    scene.collection.objects.link(root)
    base = make_mesh("Original shoe shell", 0, root)
    sole = make_mesh("Original shoe sole", 0.2, root)
    replacement = make_mesh("Replacement tap shoe", 1.5, root)
    assert base.dimensions.x < 0.3 and replacement.location.x - base.location.x > 1

    camera_data = bpy.data.cameras.new("Fixture camera")
    camera = bpy.data.objects.new("Fixture camera", camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    state = {
        "wardrobe_slots": [{
            "root": root.name,
            "slot": "footwear",
            "items": [[base.name, sole.name], [replacement.name]],
        }],
        "swaps": [{
            "old": base.name,
            "new": replacement.name,
            "hide_by": 5,
            "show_from": 6,
        }],
        "templates": [],
    }

    def evaluate(frame):
        layer = bpy.context.view_layer
        layer.update()
        report = Report()
        context = FrameContext(scene, layer, {}, report, {}, complete_shot=False)
        context.evaluate(camera, frame)
        return context, report

    context, report = evaluate(4)
    _check_wardrobe_slots(context, state)
    conflict, = report.events.values()
    assert conflict["code"] == "WARDROBE_SLOT_CONFLICT", conflict
    assert set(conflict["objects"]) == {base.name, sole.name, replacement.name}, conflict

    context, report = evaluate(4)
    _check_swaps_and_templates(context, {"start": 1, "end": 10}, state, 4)
    assert {event["code"] for event in report.events.values()} == {"DOUBLE_WARDROBE"}

    partial_shot = {
        "id": "S021", "block": "auditorium", "start": 1, "end": 10, "props": [],
        "cast": [{"root": root.name, "kind": "blocky", "meshes": [base.name, sole.name, replacement.name]}],
        "state": {**state, "persistent": [], "occupied_audience": True},
    }
    context, report = evaluate(4)
    audit_state(context, partial_shot, 4, diagnostic_only=True)
    codes = {event["code"] for event in report.events.values()}
    assert {"STATE_INPUT", "EMPTY_AUDIENCE", "WARDROBE_SLOT_CONFLICT", "DOUBLE_WARDROBE"} <= codes, codes
    try:
        audit_state(context, partial_shot, 4)
    except KeyError as error:
        assert error.args == ("limits",), error
    else:
        raise AssertionError("Strict validation must reject the missing actor limits")

    replacement.hide_set(True)
    context, report = evaluate(4)
    assert not context.is_viewport_visible(replacement) and context.is_visible(replacement)
    _check_wardrobe_slots(context, state)
    assert report.events

    replacement.hide_render = True
    context, report = evaluate(4)
    assert context.is_visible(base) and context.is_visible(sole)
    _check_wardrobe_slots(context, state)
    assert not report.events, report.events

    base.hide_render = sole.hide_render = True
    base.hide_set(True)
    replacement.hide_set(False)
    replacement.hide_render = False
    context, report = evaluate(6)
    _check_wardrobe_slots(context, state)
    _check_swaps_and_templates(context, {"start": 1, "end": 10}, state, 6)
    assert not report.events, report.events

    state["wardrobe_slots"][0]["items"].append([replacement.name])
    try:
        _check_wardrobe_slots(context, state)
    except ValueError:
        pass
    else:
        raise AssertionError("A mesh cannot occur in two mutually exclusive alternatives")

    print("PASS wardrobe: independent render conflicts, multipart items, viewport hiding, and swap timing")


def check_dressed():
    """Changing between two dress() outfits passes; pieces of both on one frame fail."""
    rig = stock()
    with TemporaryDirectory() as folder:
        faces = unpack_faces(folder)
        dress_cast.dress(rig, dress_cast.LOOKS["jacket_curls"], "day", face_dir=faces)
        row, = _mesh_inventory(bpy.context.scene, [rig])
        occupant, = _occupant_candidates(["Scene"], {"Scene": {
            "actor_candidates": [row], "crowd_candidates": [], "prop_candidates": []}}, [])
        assert occupant["state"]["wardrobe"] == "day", occupant  # only one outfit, so it is the one worn
        records = dress_cast.dress(rig, dress_cast.LOOKS["vest_crop"], "night", face_dir=faces)
    row, = _mesh_inventory(bpy.context.scene, [rig])
    occupant, = _occupant_candidates(["Scene"], {"Scene": {
        "actor_candidates": [row], "crowd_candidates": [], "prop_candidates": []}}, [])
    assert set(row["meshes"]) >= set(records["meshes"]) and occupant["state"]["wardrobe"] is None, occupant
    assert occupant["bindings"]["Scene"] == {"object": rig.name, "required_objects": ["Head"],
                                             "wardrobe": records["wardrobe"]}, occupant

    scene, wardrobe = bpy.context.scene, records["wardrobe"]
    bpy.ops.object.camera_add(location=(0, 20, 3), rotation=(1.5708, 0, 3.1416))
    scene.camera = bpy.context.object
    dress_cast.wear(rig, "day", frame=1)
    dress_cast.wear(rig, "night", frame=6)
    state = {"wardrobe_slots": [{"root": rig.name, "slot": "outfit", "items": list(wardrobe.values())}],
             "swaps": [{"old": wardrobe["day"][0], "new": wardrobe["night"][0], "hide_by": 5, "show_from": 6}],
             "templates": []}

    def codes(frame):
        scene.frame_set(frame)
        report = Report()
        context = FrameContext(scene, bpy.context.view_layer, {}, report, {}, complete_shot=False)
        context.evaluate(scene.camera, frame)
        _check_wardrobe_slots(context, state)
        _check_swaps_and_templates(context, {"start": 1, "end": 10}, state, frame)
        return {event["code"] for event in report.events.values()}

    for frame in (1, 4, 6, 9):
        assert codes(frame) == set(), (frame, codes(frame))
    hair = bpy.data.objects[f"{rig.name} | day | head"]  # the day's hair stays on at night
    hair.animation_data_clear()
    hair.hide_render = hair.hide_viewport = False
    assert codes(4) == set() and codes(6) >= {"WARDROBE_SLOT_CONFLICT"}, codes(6)
    print("PASS dressed wardrobe: an outfit change passes and mixed outfits fail")


if __name__ == "__main__":
    check()
    check_dressed()

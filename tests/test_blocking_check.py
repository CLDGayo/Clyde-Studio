"""Run in background Blender with factory startup. No renders or disk assets."""

from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from blocking_check import probe_shot


def empty(name, parent, z):
    item = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(item)
    item.parent = parent
    item.location.z = z
    return item


def cube(name, xyz, size):
    bpy.ops.mesh.primitive_cube_add(size=size, location=xyz)
    obj = bpy.context.object
    obj.name = name
    return obj


def move(obj, values):
    for f, x in enumerate(values, 1):
        obj.location.x = x
        obj.keyframe_insert("location", index=0, frame=f)


def run():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.scale_length = 0.1
    bpy.ops.object.camera_add(location=(0, 0, 6))
    cam = scene.camera = bpy.context.object
    scene.timeline_markers.new("Track", frame=1).camera = cam
    car = cube("Step", (0, 0, -0.5), 1)
    boot = cube("Boot", (0, 0, 0.1), 0.2)
    empty("Plant", car, 0.5)
    empty("Sole", boot, -0.1)
    empty("Seen", boot, 0.1)
    seat = cube("Seat", (3, 0, 0.1), 0.12)
    screen = cube("Panel", (4, 0, 1.2), 0.35)
    for obj in (car, boot, cam):
        move(obj, [-1, -0.5, 0, 0.5, 1])
    shot = dict(id="S01", scene=scene.name, view_layer=bpy.context.view_layer.name,
                camera=cam.name, start=1, end=5, geometry={"camera_checks": [
                    dict(point="Seen", subject="Boot", start=1, end=5)]})
    plant = dict(point="Sole", anchor="Plant", sole="Boot", support="Step", start=1, end=5)
    scene.frame_set(4, subframe=0.25)

    def check(contact=plant):
        result = probe_shot(shot, [1, 5], contacts=[contact], clearances=[("Boot", "Seat")])
        assert scene.frame_current == 4 and scene.frame_subframe == 0.25 and scene.camera == cam
        assert result["frames"] == [1, 3, 5]
        return {event["code"]: event["frame_runs"] for event in result["findings"]}

    assert not check()
    move(boot, [-1, -0.5, 0.015, 0.5, 1])  # 1.5 mm at this scene scale
    assert not check()
    assert check(dict(point="Sole", anchor="Plant", start=1, end=5)) == {"ANCHOR_DRIFT": [[3, 3]]}
    move(boot, [-1, -0.5, 0.05, 0.5, 1])
    seat.location.x = 0
    screen.location.x = 0
    problems = check()
    for code in ("ANCHOR_DRIFT", "PROXY_COLLISION", "CAMERA_OBSTRUCTION"):
        assert problems.get(code) == [[3, 3]], problems
    other = bpy.data.collections.new("Other set")
    scene.collection.children.link(other)
    other.objects.link(screen)
    scene.collection.objects.unlink(screen)
    shot["cull_collections"] = [other.name]
    assert "CAMERA_OBSTRUCTION" not in check()
    assert screen.name in bpy.context.view_layer.objects
    move(cam, [-1, -0.5, 7, 0.5, 1])
    assert check()["CAMERA_CLIP"] == [[3, 3]]
    car.location.z = -0.7
    assert "SUPPORT_GAP" in check()
    assert "BLOCKING_INPUT" in check(dict(plant, anchor="absent"))
    test = TestCase()
    with test.assertRaises(ValueError):
        probe_shot(shot, [6])
    with patch("blocking_check._camera", side_effect=RuntimeError("interrupted")), test.assertRaises(RuntimeError):
        check()
    assert screen.name in bpy.context.view_layer.objects
    assert scene.frame_current == 4 and scene.frame_subframe == 0.25 and scene.camera == cam


if __name__ == "__main__":
    run()
    print("PASS: moving contact, scaled drift, support, collision, visibility and frame restoration")

"""motion_audit: an object switched on mid-shot (scale 0 + hide_render, as three_handoff stages it) is not a pop or
flip; the same jump while shown still fails.

/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python-exit-code 1 \
    --python tests/test_motion_audit_switch.py
"""
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from motion_audit import audit_motion  # noqa: E402


def keyed(obj, frame, loc, rot_z, shown):
    obj.location, obj.rotation_euler = loc, (0, 0, rot_z)
    obj.scale = (1, 1, 1) if shown else (0, 0, 0)
    obj.hide_render = not shown
    for path in ("location", "rotation_euler", "scale", "hide_render"):
        obj.keyframe_insert(path, frame=frame)


def build(hidden_before):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps, scene.frame_start, scene.frame_end = 24, 1, 48
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    scene.collection.objects.link(cam)
    cam.location, cam.rotation_euler = (0, -8, 1), (1.5708, 0, 0)
    scene.camera = cam
    bpy.ops.mesh.primitive_cube_add(size=0.3)
    hat = bpy.context.object
    hat.name = "Hat"
    keyed(hat, 1, (3, 20, 0), 0.0, not hidden_before)     # parked far away (and hidden in the switch case)
    keyed(hat, 23, (3, 20, 0), 0.0, not hidden_before)
    keyed(hat, 24, (0, 0, 1.2), 2.5, True)                # appears on the head: a 20 m jump and a 143 deg turn
    keyed(hat, 48, (0.2, 0, 1.2), 2.6, True)
    for c in _curves(hat):
        for k in c.keyframe_points:
            k.interpolation = "CONSTANT" if c.data_path in ("scale", "hide_render") or k.co.x <= 23 else "LINEAR"
    return scene


def _curves(obj):
    act = obj.animation_data.action
    if hasattr(act, "fcurves"):
        return list(act.fcurves)
    from apply_verified_action import action_curves
    return list(action_curves(act, obj.animation_data.action_slot))


def codes(scene):
    return [(f["code"], f["frame"]) for f in audit_motion(scene=scene)["findings"]
            if f["object"] == "Hat" and f["code"] in ("POSE_POP", "ROT_FLIP")]


if __name__ == "__main__":
    switched = codes(build(hidden_before=True))
    assert switched == [], switched
    jumped = codes(build(hidden_before=False))
    assert any(c == "POSE_POP" and f == 24 for c, f in jumped), jumped
    assert any(c == "ROT_FLIP" and f == 24 for c, f in jumped), jumped
    print("PASS switched-on object is not a pop or flip; the same jump while shown still fails")

"""Blender background tests for staging fixes. Supply a verified skinned take folder with
take.json (faces, limits, events), world.ndjson and review/workprint.json."""
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from motion_audit import audit_motion  # noqa: E402
from prepreview_state import _check_blocky_limits, _check_decal  # noqa: E402
from three_handoff import (add_limits, check_events, check_witnesses, fcurves, limit_targets, node,  # noqa: E402
                           scan, snap_keys, stage_motion, verify_binding)

test = TestCase()


def late_switch_glb(path, fps, count=7200):
    """One node whose z scale flips on frames where float32 seconds * fps lands after the frame."""
    f32 = lambda x: struct.unpack("f", struct.pack("f", x))[0]  # noqa: E731
    late = [k for k in range(1, count) if f32(f32(k / fps) * fps) > k]
    keys = [0, *late, count - 1]
    times = struct.pack(f"<{len(keys)}f", *(k / fps for k in keys))
    scales = struct.pack(f"<{3 * len(keys)}f", *(v for i in range(len(keys)) for v in (1, 1, i % 2 + 1)))
    gltf = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"name": "S"}],
            "animations": [{"samplers": [{"input": 0, "output": 1, "interpolation": "STEP"}],
                            "channels": [{"sampler": 0, "target": {"node": 0, "path": "scale"}}]}],
            "buffers": [{"byteLength": len(times) + len(scales)}],
            "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(times)},
                            {"buffer": 0, "byteOffset": len(times), "byteLength": len(scales)}],
            "accessors": [{"bufferView": 0, "componentType": 5126, "count": len(keys), "type": "SCALAR",
                           "min": [0], "max": [keys[-1] / fps]},
                          {"bufferView": 1, "componentType": 5126, "count": len(keys), "type": "VEC3"}]}
    text = json.dumps(gltf).encode()
    text += b" " * (-len(text) % 4)
    body = times + scales
    path.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(text) + len(body))
                     + struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(body), 0x004E4942) + body)
    return keys


def check_snap(root):
    keys = late_switch_glb(root / "late.glb", 30)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = 30
    bpy.ops.import_scene.gltf(filepath=str(root / "late.glb"))
    action = bpy.data.objects["S"].animation_data.action
    curve = next(c for c in fcurves(action) if c.data_path == "scale" and c.array_index == 1)  # glTF z is Blender y
    late = lambda: [k for i, k in enumerate(keys) if curve.evaluate(k) != i % 2 + 1]  # noqa: E731
    test.assertTrue(late(), "fixture must reproduce late switches")
    snap_keys()
    test.assertEqual(late(), [])
    test.assertTrue(all(key.co.x == round(key.co.x) for key in curve.keyframe_points))


class Context:
    def __init__(self, scene):
        self.scene, self.failures = scene, []

    def object(self, name):
        return self.scene.objects[name]

    def fail(self, code, detail, ids=()):
        self.failures.append((code, detail, ids))

    def at(self, frame):
        self.scene.frame_set(frame)
        self.depsgraph = bpy.context.evaluated_depsgraph_get()


def run(folder):
    path, ref, workprint = folder / "take.json", folder / "world.ndjson", folder / "review" / "workprint.json"
    take = json.loads(path.read_text())
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        check_snap(root)
        with test.assertRaisesRegex(ValueError, "workprint"):
            stage_motion(path, ref, root / "none", workprint=None)
        stage_motion(path, ref, root / "stage", workprint=workprint)
        record = json.loads((root / "stage" / "transfer.json").read_text())
        scene = bpy.context.scene
        test.assertIn("Sun", record["nodes"])  # lights pass the axis check
        with test.assertRaisesRegex(ValueError, "is a bone"):
            node(scene, "A_Spine")

        # Objects scaled to zero are hidden on exactly those frames.
        for frame, hidden in ((35, True), (36, False)):
            scene.frame_set(frame)
            test.assertEqual(scene.objects["B_HatBrim"].hide_render, hidden)
            test.assertEqual(scene.objects["B_Hat"].hide_viewport, hidden)

        # Face layers hide from render only. A viewport-disabled layer keeps a stale matrix that motion_audit
        # reports as a POSE_POP on every face swap.
        faces = set(take["faces"][0])
        for frame in (69, 70, 99, 100):
            scene.frame_set(frame)
            test.assertFalse(any(scene.objects[n].hide_viewport for n in faces))
        test.assertFalse([x for x in audit_motion(scene=scene)["findings"] if x["object"] in faces])

        # The read-only checker accepts the converted face selector and the added limits.
        face = record["faces"][0]
        names = take["faces"][0]
        actor = {"root": "A_Root", "meshes": names, "limits": take["limits"]["A_Root"]}
        spec = {k: face[k] for k in ("owner", "property", "mesh", "material_slot", "selector_node")}
        context = Context(scene)
        for frame, layer in ((1, 0), (69, 0), (70, 1), (99, 1), (100, 0), (120, 0)):
            context.at(frame)
            selected = {"value": layer, "emotion": "happy", "decal_node": face["decal_nodes"][names[layer]]}
            _check_decal(context, actor, spec, selected, True, True)
            _check_blocky_limits(context, actor)
        test.assertEqual(context.failures, [])
        context.at(70)
        _check_decal(context, actor, spec, {"value": 0, "emotion": "happy", "decal_node": "Face 0"}, True, False)
        test.assertEqual([f[0] for f in context.failures], ["EXPRESSION"])

        # Witnesses and events.
        zero, _ = scan(scene, take, [])
        for name, error in (("A_Spine_Mk", "A_Spine"), ("B_Hat", "switch layers B_Hat")):
            with test.assertRaisesRegex(ValueError, error):
                check_witnesses(scene, {**take, "controls": [c for c in take["controls"] if c != name]}, zero)
        switches = check_witnesses(scene, take, zero)
        events = json.loads((folder / take["events"]).read_text())["events"]
        other = root / "take.json"
        for changed, error in (([e for e in events if e.get("node") != "B_Hat"], "Undeclared switches: B_Hat@36"),
                               ([dict(e, frame=37) if e.get("node") else e for e in events], "B_Hat does not switch"),
                               ([*events, {"frame": 0, "type": "sound", "text": "x"}], "Invalid event")):
            (root / "events.json").write_text(json.dumps({"events": changed}))
            with test.assertRaisesRegex(ValueError, error):
                check_events(other, {**take, "events": "events.json"}, zero, switches)
        with test.assertRaisesRegex(ValueError, "events sidecar"):
            check_events(other, {k: v for k, v in take.items() if k != "events"}, zero, switches)

        # Finishing-file verification and binding evidence.
        finishing = root / "finishing.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(finishing))
        evidence = verify_binding(path, ref, root / "stage" / "transfer.json", root / "binding.json")
        result = json.loads(evidence.read_text())
        test.assertEqual(result["blend"], str(finishing))
        test.assertFalse([u for u in result["unmapped_controls"] if ":" in u])  # every bone has a marker
        print("unmapped", result["unmapped_controls"])
        test.assertNotIn("A_Face_Rest", result["unmapped_controls"])
        with test.assertRaises(FileExistsError):
            verify_binding(path, ref, root / "stage" / "transfer.json", root / "binding.json")
        stale = root / "stale.ndjson"
        stale.write_text(ref.read_text() + "\n")
        with test.assertRaisesRegex(ValueError, "Stale world reference"):
            verify_binding(path, stale, root / "stage" / "transfer.json", root / "other.json")

        # A limit that would clamp the performance is refused.
        tight = {"A_Root": {"torso_bend": {**take["limits"]["A_Root"]["torso_bend"], "constraint": "Tight",
                                           "min_deg": -1, "max_deg": 1}}}
        targets = limit_targets(scene, {"limits": tight})
        _, poses = scan(scene, take, targets)
        with test.assertRaisesRegex(ValueError, "Tight clamps"):
            add_limits(scene, take, targets, poses)
    print("PASS key snapping, required workprint, lights, bone names, hidden zero scale, face selector and limits "
          "accepted by the checker, witnesses, events, binding evidence, clamping limits")


if __name__ == "__main__":
    run(Path(sys.argv[-1]).resolve())

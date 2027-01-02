"""Blender background tests. Supply a captured 8-frame, two-shot take and its reference."""
import json
import math
from pathlib import Path
from shutil import copytree
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

import bpy
from mathutils import Matrix

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_world_state import fixture, write_json
from three_handoff import AXES, BACK, assemble_review, compare, key_focus, stage_motion


def check_axes():
    """A slight nonuniform squash can put the quaternion at a branch boundary."""
    # Measured source and independently evaluated glTF import, omitting translation.
    source = Matrix(((-3.14186543e-8, .89117384, .219918802),
                     (0, .219328821, -.888783097),
                     (-.917908013, -3.05035819e-8, -7.52749951e-9))).to_4x4()
    imported = Matrix(((-3.14186543e-8, -.219918758, .89117384),
                       (.917907953, -7.5275004e-9, 3.05035854e-8),
                       (0, .888783157, .219328806))).to_4x4()
    a = (AXES @ source @ BACK).to_quaternion()
    b = imported.to_quaternion()
    chord = min(math.dist(a, b), math.dist(a, -b))
    test = TestCase()
    test.assertLessEqual(math.degrees(4 * math.asin(chord / 2)), .01)
    test.assertEqual(list(map(tuple, AXES @ BACK)), list(map(tuple, Matrix.Identity(4))))
    test.assertEqual(tuple((AXES @ Matrix.Translation((2, 3, 4))).translation), (2, -4, 3))


def check_focus():
    """Focus and blur follow the plan, and a camera used by two shots never drifts toward the other shot's focus."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    data = bpy.data.cameras.new("Cam")
    data.lens = 50
    scene.collection.objects.link(bpy.data.objects.new("Cam", data))
    key_focus(scene, {"shots": [{"camera": "Cam", "start": 1, "end": 10, "focus": [[1, 2.0, .05]]},
                                {"camera": "Cam", "start": 11, "end": 20, "focus": [[13, 4.0, .02], [17, 6.0, .02]]},
                                {"camera": "Cam", "start": 21, "end": 30}]})
    for frame, distance, stop in ((1, 2, 1), (10, 2, 1), (11, 4, 2.5), (13, 4, 2.5), (15, 5, 2.5), (20, 6, 2.5)):
        scene.frame_set(frame)
        assert data.dof.use_dof and abs(data.dof.focus_distance - distance) < 1e-4, (frame, data.dof.focus_distance)
        assert abs(data.dof.aperture_fstop - stop) < 1e-4, (frame, data.dof.aperture_fstop)


def run(folder):
    check_axes()
    check_focus()
    test = TestCase()
    take = folder / "take.json"
    frames = folder / "frames"
    ref = folder / "world.ndjson"
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        manifest, _, _ = fixture(root)
        path = root / "manifest.json"
        manifest["shots"][0]["camera"] = "Some other camera"
        write_json(path, manifest)
        with test.assertRaisesRegex(ValueError, "route"):
            assemble_review(take, path, frames, root / "no")
        manifest["shots"][0]["camera"] = "Main Camera"
        write_json(path, manifest)
        changed_frames = copytree(frames, root / "changed")
        (changed_frames / "000008.png").write_bytes((changed_frames / "000001.png").read_bytes())
        with test.assertRaisesRegex(ValueError, "Changed Three.js frames"):
            assemble_review(take, path, changed_frames, root / "no")
        movie = assemble_review(take, path, frames, root / "movie")
        assert movie.is_file()
        with test.assertRaises(FileExistsError):
            assemble_review(take, path, frames, root / "movie")

        target = root / "stage"
        workprint = movie.with_name("workprint.json")
        stage_motion(take, ref, target, workprint=workprint)
        saved = target / "transfer.blend"
        assert saved.is_file() and (target / "transfer.json").is_file()
        with test.assertRaises(FileExistsError):
            stage_motion(take, ref, target, workprint=workprint)
        scene = bpy.context.scene
        scene.frame_set(1)
        assert scene.camera.name == "Main Camera"
        scene.frame_set(8)
        assert scene.camera.name == "Second Camera"
        # Wrong timing or a late movement cannot pass on a few matching key poses.
        rows = ref.read_text().splitlines()
        last = json.loads(rows[-1])
        last["matrices"][0][12] += .08
        bad = root / "bad.ndjson"
        bad.write_text("\n".join([*rows[:-1], json.dumps(last)]) + "\n")
        with test.assertRaisesRegex(ValueError, "frame 8"):
            compare(take, bad, scene)
        bad.write_text("\n".join(rows[:-1]) + "\n")
        with test.assertRaises(ValueError):
            compare(take, bad, scene)
        other = root / "altered.json"
        changed = json.loads(take.read_text())
        changed["glb"] = str(folder / changed["glb"])
        other.write_text(json.dumps(changed))
        with test.assertRaisesRegex(ValueError, "Stale"):
            stage_motion(other, ref, root / "wrong", workprint=workprint)
        assert not (root / "wrong").exists()
        movie.write_bytes(b"replaced")
        with test.assertRaisesRegex(ValueError, "reviewed movie"):
            stage_motion(take, ref, root / "wrong", workprint=workprint)
        assert not (root / "wrong").exists()
    print("PASS Three.js review, narration/captions, two cameras, late error, stale and incomplete input")


if __name__ == "__main__":
    run(Path(sys.argv[-1]).resolve())

"""A tiny Three.js cut from preview to export: what is caught, what blocks, and what the user can ship.

blender -t 2 -b --factory-startup --python-exit-code 1 --python tests/test_finish_route.py
"""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
import wave

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import finish_gate  # noqa: E402
import production_review  # noqa: E402
import redraw_frames  # noqa: E402
import render_fast_eevee_shots as shots  # noqa: E402
from test_finish_gate import sha, write_case  # noqa: E402

check = TestCase()


def add(name, data, location=(0, 0, 0)):
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = location
    return obj


def cube(name, half):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(x, y, z) for x in (-half, half) for y in (-half, half) for z in (-half, half)], [],
                     [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
    return mesh


def build(root):
    """Cam2 passes through the porch on frames 20-21. The finishing file gains one cube the take never had."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, 24
    scene.render.fps, scene.render.resolution_x, scene.render.resolution_y = 24, 64, 96
    add("Key", bpy.data.lights.new("Key", "SUN"))
    add("Clyde", cube("Clyde", .5))
    add("Porch", cube("Porch", .5), (0, 0, 20))
    add("Cam1", bpy.data.cameras.new("Cam1"), (0, 0, 5))
    cam = add("Cam2", bpy.data.cameras.new("Cam2"), (3, 0, 20))
    for frame, x in ((19, 3), (20, 0), (21, 0), (22, 3)):
        cam.location.x = x
        cam.keyframe_insert("location", frame=frame)
    bpy.ops.wm.save_as_mainfile(filepath=str(root / "transfer.blend"))
    add("Left over", cube("Left over", .2), (1, 0, 0))
    add("Out of frame", cube("Out of frame", .2), (0, 0, 60))  # behind both cameras
    bpy.ops.wm.save_as_mainfile(filepath=str(root / "finishing.blend"))


def redraw_check(root, plan):
    """Two frames of the finished export are spoiled. A redraw brings back the same pictures without touching the export."""
    export, shared = root / "final", root / "final/frames"
    clean = {frame: shots.pixels(shared / f"{frame:06d}.png") for frame in range(1, 25)}
    for frame in (5, 24):  # inside a shot, and the last frame of one, which has no blur
        shared.joinpath(f"{frame:06d}.png").write_bytes((shared / "000020.png").read_bytes())
    path = root / "plan.json"

    def redraw(folder, *spans, **changes):
        path.write_text(json.dumps({**plan, **changes}))
        bpy.ops.wm.open_mainfile(filepath=str(root / "finishing.blend"))
        return redraw_frames.redraw(path, export, spans, root / "mix.wav", root / folder)

    for spans in (("12-13",), ("5-6", "6-7"), ("24-25",)):
        with check.assertRaisesRegex(ValueError, "one shot"):
            redraw("refused", *spans)
    for spans in (("1-12",), ("13-15", "16-18")):  # nothing left in the shot to compare with
        with check.assertRaisesRegex(ValueError, "no good frame"):
            redraw("refused", *spans)
    with check.assertRaisesRegex(ValueError, "samples"):
        redraw("refused", "5-5", samples=8)
    assert not (root / "refused").exists()
    with check.assertRaisesRegex(RuntimeError, r"\[5\]"):  # a span beside the fault finds the fault
        redraw("beside", "6-6")
    assert not (root / "beside/frames").exists()

    video = redraw("corrected", "5-5", "24-24")
    got = {frame: root / f"corrected/frames/{frame:06d}.png" for frame in range(1, 25)}
    off = {frame: np.abs(shots.pixels(png) - clean[frame]).max() for frame, png in got.items()}
    assert max(off.values()) < 10 / 255, off  # the same pictures as the first time
    assert [f for f, png in got.items() if not png.samefile(shared / png.name)] == [5, 24], "unchanged frames are not links"
    for frame in (5, 24):
        assert np.array_equal(shots.pixels(shared / f"{frame:06d}.png"), clean[20]), "the export was changed"
    report = json.loads((root / "corrected/fast_eevee_report.json").read_text())
    assert report["video_sha256"] == sha(video) and [row["first"] for row in report["redrawn"]] == [5, 24], report
    label = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=color_transfer",
                            "-of", "csv=p=0", str(video)], capture_output=True, text=True, check=True).stdout.strip()
    assert label == "bt709", label  # a real Blender PNG, which says sRGB


def redraw_preview_check(root, plan):
    """A broken preview frame can be drawn again before anyone has reviewed the preview, with the preview's own samples."""
    frame = root / "preview/frames/000005.png"
    kept = frame.read_bytes()
    clean = shots.pixels(frame)
    frame.write_bytes((root / "preview/frames/000020.png").read_bytes())
    (root / "plan.json").write_text(json.dumps(plan))
    bpy.ops.wm.open_mainfile(filepath=str(root / "finishing.blend"))
    redraw_frames.redraw(root / "plan.json", root / "preview", ["5-5"], root / "mix.wav", root / "preview-fixed")
    report = json.loads((root / "preview-fixed/fast_eevee_report.json").read_text())
    assert report["mode"] == "preview" and report["samples"] == 2 and report["findings"], report
    assert np.abs(shots.pixels(root / "preview-fixed/frames/000005.png") - clean).max() < 10 / 255, "not the same picture"
    frame.write_bytes(kept)


def main():
    shots.verify_approval = lambda _path: None  # test_production_blueprints.py covers the receipt
    with TemporaryDirectory() as directory:
        root = Path(directory).resolve() / "qa"
        records, save = write_case(root)
        build(root)
        blend = sha(root / "finishing.blend")
        (root / "transfer.json").write_text(json.dumps(dict(blend_sha256=sha(root / "transfer.blend"))))
        (root / "approval.json").write_text("{}")
        for name in ("binding.json", "motion.json"):
            records[name]["blend_sha256"] = blend
        records["binding.json"]["transfer_sha256"] = sha(root / "transfer.json")
        for name in ("binding.json", "motion.json"):
            (root / name).write_text(json.dumps(records[name]))
        layer = bpy.context.view_layer.name
        row = dict(scene="Scene", view_layer=layer, shadow_key="Key", cull_collections=[])
        plan = dict(source=dict(blend="finishing.blend", take="take.json", binding="binding.json", transfer="transfer.json",
                                blueprint_approval="approval.json", finish_review="finish_review.json"),
                    range_start=1, range_end=24, fps=24, samples=4, resolution=[64, 96], benchmark_shot="S01",
                    shots=[dict(row, id="S01", start=1, end=12, camera="Cam1"),
                           dict(row, id="S02a", start=13, end=18, camera="Cam2"),  # one take shot in two parts
                           dict(row, id="S02b", start=19, end=24, camera="Cam2")])

        with wave.open(str(root / "mix.wav"), "wb") as mix:
            mix.setparams((1, 2, 48000, 48000, "NONE", "none"))
            mix.writeframes(bytes(2 * 48000))

        def run(mode, folder, **changes):
            path = root / "plan.json"
            path.write_text(json.dumps({**plan, **changes}))
            bpy.ops.wm.open_mainfile(filepath=str(root / "finishing.blend"))
            shots.run(path, root / folder, mode, root / "mix.wav" if mode in ("preview", "export") else None)
            return json.loads((root / folder / "fast_eevee_report.json").read_text())

        samples = {}
        count = lambda scene, *_: samples.__setitem__(scene.frame_current, scene.eevee.taa_render_samples)  # noqa: E731
        bpy.app.handlers.persistent(count)
        bpy.app.handlers.render_pre.append(count)
        report = run("preview", "preview")
        assert set(samples.values()) == {2} == {report["samples"]}, samples  # 8 would cost as much as the final render
        streams = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0",
                                  report["video"]], capture_output=True, text=True, check=True).stdout.split()
        assert sorted(streams) == ["audio", "video"], streams
        assert bpy.data.images.load(str(root / "preview/frames/000001.png")).size[:] == (16, 24)
        assert report["video_sha256"] == sha(root / "preview/video.mp4") and report["blend_sha256"] == blend
        found = {(f["shot"], f["code"], f["start"], f["end"], *f["objects"]) for f in report["findings"]}
        assert not any("Out of frame" in f["objects"] for f in report["findings"]), report["findings"]
        assert {("S01", "STRAY_OBJECT", 1, 12, "Left over"), ("S02", "STRAY_OBJECT", 13, 24, "Left over"),
                ("S02", "CAMERA_INSIDE_BODY", 20, 21, "Porch")} <= found, found
        redraw_preview_check(root, plan)
        run("inspect", "declared", added_objects=["Left *"])
        declared = json.loads((root / "declared/fast_eevee_report.json").read_text())["findings"]
        assert "STRAY_OBJECT" not in {f["code"] for f in declared}, declared
        with check.assertRaisesRegex(ValueError, "added_objects"):
            run("inspect", "blanket", added_objects=["*"])

        review = dict(preview="preview/fast_eevee_report.json", watched=report["video_sha256"])
        with check.assertRaisesRegex(finish_gate.FinishBlocked, "Porch"):
            finish_gate.check(save(**review))
        with check.assertRaisesRegex(ValueError, "Porch"):
            run("export", "blocked")
        assert not (root / "blocked").exists(), "a blocked export left a folder"

        ship = [dict(shot=f["shot"], code=f["code"], object=f["objects"], start=f["start"], end=f["end"], visible=True,
                     note="Seen.", clip="clip.mp4", decision="ship", user="ship it") for f in report["findings"]]
        finish_gate.check(save(**review, findings=ship))
        with check.assertRaisesRegex(ValueError, "Step 12"):
            run("export", "unreviewed")
        production_review.record_review(root, dict(execution="Built", audit="Checked", outcome="no_change", reason="Sound"))

        with check.assertRaisesRegex(ValueError, "look"):  # not the picture that was reviewed
            run("export", "restyled", look="fast")
        (root / "finish_review_v2.json").write_bytes((root / "finish_review.json").read_bytes())
        with check.assertRaisesRegex(ValueError, "finish_review.json"):
            run("export", "renamed", source={**plan["source"], "finish_review": "finish_review_v2.json"})

        blurred = {}
        note = lambda scene, *_: blurred.__setitem__(  # noqa: E731
            scene.frame_current, scene.render.use_motion_blur and scene.render.motion_blur_position)
        shots.STILLS = 0  # draw every frame, so every frame reports its blur
        bpy.app.handlers.persistent(note)
        opened = shots.render_cut

        def watched(*args):
            bpy.app.handlers.render_pre.append(note)
            return opened(*args)

        shots.render_cut = watched
        samples.clear()
        final = run("export", "final")
        assert set(samples.values()) == {4} == {final["samples"]}, samples
        assert final["status"] == "complete" and (root / "final/video.mp4").is_file()
        # No blur on the last frame of a take shot, and never back into the shot before.
        assert blurred == {f: f not in (12, 24) and "START" for f in range(1, 25)}, blurred
        assert bpy.data.images.load(str(root / "final/frames/000001.png")).size[:] == (64, 96)
        redraw_check(root, plan)

        for changes, pattern in ((dict(range_end=18, shots=plan["shots"][:2]), "whole take"),
                                 (dict(shots=[dict(plan["shots"][0], camera="Cam2"), *plan["shots"][1:]]), "cameras of the take"),
                                 (dict(shots=[dict(plan["shots"][0], cull_collections=["Town"]), *plan["shots"][1:]]), "cull")):
            with check.assertRaisesRegex(ValueError, pattern):
                run("inspect", f"bad-{pattern.split()[0]}", **changes)
        bpy.ops.wm.open_mainfile(filepath=str(root / "finishing.blend"))
        bpy.data.objects["Clyde"].location.x = 1
        bpy.ops.wm.save_mainfile()
        with check.assertRaisesRegex(ValueError, "verify"):
            run("export", "stale")
    print("finish route checks passed")


main()

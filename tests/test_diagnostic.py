"""Blender 5.2.5 regression for FPS parity and non-certifying diagnostics."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
import wave

import bpy
from mathutils import Vector

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from prepreview_audit import render_rough_cut, require_pass, run
from production_blueprints import PLAN_NAMES, approve_blueprints, inspect_blueprints
from scaffold_manifest import scaffold


def write_json(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def cube(name, location, scale):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    mesh = bpy.context.object
    mesh.name = name
    mesh.scale = scale
    return mesh


def scene_fixture(root):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.frame_end = 3
    scene.render.fps = 30
    actor = cube("Fixture actor", (0, 0, 1), (1, 1, 1))
    actor["kreelux_actor_root"] = True
    witness = bpy.data.objects.new("Fixture face witness", None)
    scene.collection.objects.link(witness)
    witness.parent = actor
    witness.location = (0, -0.5, 0)
    near = cube("Fixture handrail", (0, -2, 1), (1.0, 0.15, 0.3))
    crossing = cube("Fixture intersecting box", (0.3, 0.3, 1), (0.5, 0.5, 0.5))
    bpy.ops.object.camera_add(location=(0, -6, 1))
    camera = bpy.context.object
    camera.rotation_euler = (Vector((0, 0, 1)) - camera.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = camera
    scene.timeline_markers.new("S1", frame=1).camera = camera
    bpy.context.view_layer.update()
    shot = {
        "id": "S1", "start": 1, "end": 3, "block": "show", "location": "gym", "scene_block_id": "gym-show",
        "scene": scene.name, "view_layer": bpy.context.view_layer.name, "camera": camera.name,
        "min_audience_in_camera": 1, "cast": [
            {"root": actor.name, "rig": actor.name, "meshes": [actor.name], "kind": "blocky", "role": "hero"}
        ],
        "props": [], "geometry": {
            "obstacles": [near.name, crossing.name], "contacts": [], "foreground": [], "apertures": [{"start": 2}], "crouches": [],
            "camera_checks": [{"point": witness.name, "subject": actor.name, "start": 1, "end": 3}],
        },
        "state": {
            "occupied_audience": True, "persistent": [], "seating": [], "crowd_pairs": [],
            "collective": [], "swaps": [], "templates": [], "magic": [], "teleport": {actor.name: 0.25},
        },
        "cue_map": [], "review_cue_frames": [],
        "light_probes": [{"frame": frame, "path": "dark.png", "roi": [0.1, 0.1, 0.9, 0.9]} for frame in (2, 3)],
    }
    blend = root / "fixture.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend))
    return blend, shot


def evidence_fixture(root, dark):
    image = bpy.data.images.new("Dark face fixture", width=16, height=16, alpha=True)
    image.pixels[:] = [0.03, 0.03, 0.03, 1.0] * 256
    image.filepath_raw = str(dark)
    image.file_format = "PNG"
    image.save()
    bpy.data.images.remove(image)
    narration = root / "narration.wav"
    with wave.open(str(narration), "wb") as stream:
        stream.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
        stream.writeframes(b"\x00\x00" * 2400)
    script = root / "script.txt"
    script.write_text("Test", encoding="utf-8")
    words = root / "words.json"
    write_json(words, [{"word": "Test", "start": 0, "end": 0.09}])
    write_json(root / "cues.json", {
        "reviewer": "test", "reviewed_complete": False, "cues": [],
        "narration_sha256": digest(narration), "script_sha256": digest(script), "words_sha256": digest(words),
    })
    write_json(root / "world.json", {})
    plans = root / "03_plans"
    plans.mkdir()
    for filename in PLAN_NAMES.values():
        (plans / filename).write_text(
            "# Test Plan\n\n## What TO DO\n\nUse the approved fixture timeline.\n\n"
            "## What NOT TO DO\n\nChange its frame rate.\n", encoding="utf-8")
    reviewed = inspect_blueprints(plans, script, narration, words, fps=30)
    return approve_blueprints(plans, script, narration, words, fps=30, reviewed_digest=reviewed["reviewed_digest"])


def check_scaffold(root, approval, shot):
    draft = root / "scaffold.json"
    world = root / "scaffold_world_state.json"
    try:
        scaffold(draft, world_state=world)
    except ValueError as error:
        assert "blueprint" in str(error).lower(), error
    else:
        raise AssertionError("Step 4 ran without a blueprint receipt")
    assert not draft.exists() and not world.exists()
    timeline = {"shots": [{**shot, "start": 2}], "full_start": 1, "full_end": 4, "fps": 30}
    try:
        scaffold(draft, timeline, world, blueprint_approval=approval)
    except ValueError as error:
        assert "blueprint-approved frames" in str(error), error
    else:
        raise AssertionError("The scaffold accepted a timeline longer than the approved audio")
    assert not draft.exists() and not world.exists()
    timeline["full_end"] = 3
    scaffold(draft, timeline, world, blueprint_approval=approval)
    manifest = json.loads(draft.read_text())
    assert manifest["source"]["blueprint_approval"] == str(approval.relative_to(root)), manifest
    assert manifest["source"]["narration"] == "narration.wav", manifest
    assert (manifest["full_start"], manifest["full_end"], manifest["range_start"], manifest["range_end"]) == (1, 3, 2, 3)
    assert world.is_file()


def check_diagnostic():
    with TemporaryDirectory(prefix="kreelux-diagnostic-") as temp:
        root = Path(temp).resolve()
        output = root / "results"
        output.mkdir()
        # Save the scene after creating the separate evidence PNG, so the parent
        # Blender session starts with the fixture on disk and no unsaved inputs.
        approval = evidence_fixture(root, output / "dark.png")
        blend, shot = scene_fixture(root)
        before = digest(blend)
        check_scaffold(root, approval, shot)
        actor = shot["cast"][0]["root"]
        write_json(root / "world_state.json", {
            "schema_version": 1, "draft": False, "collection_locations": {}, "scene_blocks": [{
                "scene_block_id": "gym-show", "location": "gym", "time_block": "show",
                "start_frame": 1, "end_frame": 3,
                "anchors": {"stage": {"point": [0, 0, 1], "tolerance": 0.05}},
                "occupants": [{
                    "entity_id": "test-actor", "kind": "character", "anchor": "stage",
                    "state": {"presence": "present", "wardrobe": "default"},
                    "bindings": {shot["scene"]: {"object": actor, "required_objects": [actor]}},
                }],
                "transitions": [],
            }],
        })
        manifest = {
            "range_start": 1, "range_end": 3, "full_start": 1, "full_end": 3,
            "fps": 30, "shots": [shot], "source": {
                "blend": "fixture.blend", "narration": "narration.wav", "script": "script.txt",
                "words": "words.json", "cue_inventory": "cues.json", "world_map": "world.json",
                "world_state": "world_state.json", "blueprint_approval": str(approval.relative_to(root)),
                "dependencies": [],
            },
        }
        manifest_path = root / "manifest.json"
        write_json(manifest_path, manifest)
        strict = run(manifest_path, output)
        # QA-2: bookkeeping failures no longer stop strict mode before frame 1.
        assert strict["status"] == "fail" and strict["audited_shots"]["S1"]["frame_runs"] == [[1, 3]], strict
        assert strict["diagnostic_only"] is False and "PENETRATION" in {row["code"] for row in strict["failures"]}
        assert any("A reviewed inventory" in row["detail"] for row in strict["failures"]), strict
        strict_report = output / "prepreview_diagnostic.json"
        before_strict = strict_report.read_bytes()
        # The first full-length picture may contain known defects. It never certifies a revision.
        rough = root / "rough"
        frames = render_rough_cut(manifest_path, rough)
        assert frames == rough / "rough_frames"
        assert sorted(p.name for p in frames.glob("*.png")) == [f"{i:06d}.png" for i in range(1, 4)]
        assert not (rough / "preview_frames").exists()
        assert not (rough / "prepreview_diagnostic.json").exists()
        assert digest(blend) == before and strict_report.read_bytes() == before_strict
        try:
            require_pass(manifest_path, rough)
        except FileNotFoundError:
            pass
        else:
            raise AssertionError("A rough cut satisfied the strict gate")
        excerpt = root / "excerpt.json"
        write_json(excerpt, {**manifest, "range_end": 2, "shots": [{**shot, "end": 2}]})
        try:
            render_rough_cut(excerpt, root / "short")
        except ValueError as error:
            assert "full cut" in str(error)
        else:
            raise AssertionError("An excerpt was accepted at Checkpoint 2")
        command = [bpy.app.binary_path, "-b", str(blend), "--python-exit-code", "1", "--python",
                   str(SCRIPTS / "prepreview_audit.py"), "--", str(manifest_path), str(output),
                   "prepreview", "--diagnostic-only"]
        process = subprocess.run(command, capture_output=True, text=True, timeout=90)
        assert process.returncode == 1, process.stdout + process.stderr
        report_path = output / "diagnostic_only_prepreview_diagnostic.json"
        report = json.loads(report_path.read_text())
        assert report["diagnostic_only"] is True and report["audited_shots"]["S1"]["frame_runs"] == [[1, 3]], report
        assert {
            "CUE_INPUT", "STATE_INPUT", "PENETRATION", "EMPTY_AUDIENCE",
            "CAMERA_OBSTRUCTION", "FACE_LUMINANCE", "FACE_PROBE_EVIDENCE", "DIAGNOSTIC_INPUT",
        } <= {row["code"] for row in report["failures"]}, report
        assert sum(row["code"] == "FACE_LUMINANCE" for row in report["failures"]) == 1, report
        assert any("incomplete or invalid interval in apertures" in row["detail"] for row in report["failures"]), report
        assert strict_report.read_bytes() == before_strict and digest(blend) == before
        without_blueprint = root / "unapproved.json"
        write_json(without_blueprint, {
            **manifest, "source": {key: path for key, path in manifest["source"].items()
                                   if key != "blueprint_approval"},
        })
        blocked = run(without_blueprint, root / "unapproved", stage="preexecution")
        assert blocked["status"] == "fail" and any(
            "source.blueprint_approval" in item["detail"] for item in blocked["failures"]), blocked
        incomplete = run(without_blueprint, root / "unapproved", diagnostic_only=True)
        assert {"BLUEPRINT_INPUT", "PENETRATION"} <= {item["code"] for item in incomplete["failures"]}, incomplete
        assert incomplete["audited_shots"]["S1"]["frame_runs"] == [[1, 3]], incomplete
        with patch("prepreview_audit.TRIANGLE_BUDGET", 1):
            over_budget = run(manifest_path, root / "over_budget", diagnostic_only=True)
        budget_failures = [item for item in over_budget["failures"] if item["code"] == "GEOMETRY_BUDGET"]
        assert [(item["shot"], item["frame_runs"]) for item in budget_failures] == [("S1", [[1, 1]])], over_budget
        assert over_budget["audited_shots"]["S1"]["frame_runs"] == [[1, 1]], over_budget
        # A clean diagnostic receipt placed at the certificate path must still fail.
        write_json(strict_report, {**report, "status": "pass", "failures": []})
        try:
            require_pass(manifest_path, output)
        except ValueError as error:
            assert "Render/export blocked" in str(error), error
        else:
            raise AssertionError("Diagnostic-only receipt accepted as certification")
        manifest["fps"] = 24
        write_json(manifest_path, manifest)
        mismatch = run(manifest_path, output, stage="preexecution")
        assert mismatch["status"] == "fail" and mismatch["audited_shots"] == {}, mismatch
        assert any(row["code"] == "FPS_MISMATCH" and "Blender 30 fps, approved manifest 24 fps" in row["detail"]
                   for row in mismatch["failures"]), mismatch
        mismatched_diagnostic = run(manifest_path, output, diagnostic_only=True)
        assert mismatched_diagnostic["audited_shots"]["S1"]["frame_runs"] == [[1, 3]], mismatched_diagnostic
        assert {"FPS_MISMATCH", "PENETRATION", "FACE_LUMINANCE"} <= {
            item["code"] for item in mismatched_diagnostic["failures"]
        }, mismatched_diagnostic
        assert digest(blend) == before
    print("PASS: approved Step 4 scaffold, FPS and frame-count parity, incomplete blueprint diagnostics, "
          "geometry/continuity/rays/lighting, partial face probes, certificate isolation, saved scene integrity")


if __name__ == "__main__":
    check_diagnostic()

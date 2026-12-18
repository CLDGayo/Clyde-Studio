"""Run in background Blender 5.2.5 with --python-exit-code 1."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
import wave

import bpy
from mathutils import Vector

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from prepreview_audit import render_checked_preview, render_repair_shots, render_rough_cut, require_pass, run
from rough_cut import assemble
from production_blueprints import PLAN_NAMES, approve_blueprints, inspect_blueprints
from production_review import record_review, verify_review
from prepreview_review import CHECKLIST
from render_fast_eevee_shots import OccupancyError, run as render, verify_audit_routes


def write_json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cube(collection, name, location=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.object
    for current in tuple(obj.users_collection):
        current.objects.unlink(obj)
    collection.objects.link(obj)
    obj.name = name
    return obj


def camera(scene, name, location):
    camera_data = bpy.data.cameras.new(name)
    obj = bpy.data.objects.new(name, camera_data)
    scene.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = (Vector((0, 0, 0)) - obj.location).to_track_quat("-Z", "Y").to_euler()
    return obj


def fixture(root):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.frame_end = 8
    scene.render.fps = 24
    layer = bpy.context.view_layer
    east_layer = scene.view_layers.new("Second cut layer")
    collections = {name: bpy.data.collections.new(name) for name in
                   ("Hall neighbors", "Hall props", "Hall crowd", "Courtyard trees")}
    for collection in collections.values():
        scene.collection.children.link(collection)
    cube(collections["Courtyard trees"], "Courtyard tree", (70, 0, 0))
    neighbor = cube(collections["Hall neighbors"], "Neighbor mesh", (20, 0, 0))
    neighbor["kreelux_actor_root"] = True
    prop = cube(collections["Hall props"], "Program mesh", (-20, 0, 0))
    prop["kreelux_hero_prop"] = True
    # The scene features this clock, not the neighbor, program, or crowd.
    clock = cube(scene.collection, "Clock face")
    witness = bpy.data.objects.new("Clock witness", None)
    scene.collection.objects.link(witness)
    witness.parent = clock
    witness.location = (0, -0.5, 0)
    asset = bpy.data.collections.new("Crowd source")
    cube(asset, "Seat occupant surface")
    seat_names = ["Seat instance A", "Seat instance B"]
    for index, name in enumerate(seat_names):
        seat = bpy.data.objects.new(name, None)
        collections["Hall crowd"].objects.link(seat)
        seat.instance_type = "COLLECTION"
        seat.instance_collection = asset
        seat.location = (10 + index, 0, 0)
    cameras = [camera(scene, "Main Camera", (0, -6, 0)),
               camera(scene, "Second Camera", (1, -6, 0))]
    alternative = camera(scene, "Trial Camera", (-1, -6, 0))
    scene.camera = cameras[0]
    light = bpy.data.objects.new("Room Key", bpy.data.lights.new("Room Key", "SUN"))
    scene.collection.objects.link(light)
    shot_specs = [(1, 3, cameras[0], layer), (4, 8, cameras[1], east_layer)]
    shots = []
    for i, (first, last, cam, view_layer) in enumerate(shot_specs, 1):
        shot_id = f"S{i:02}"
        scene.timeline_markers.new(shot_id, frame=first).camera = cam
        mapped = first == 1
        shots.append({
            "id": shot_id, "start": first, "end": last, "camera": cam.name,
            "scene": scene.name, "view_layer": view_layer.name,
            "block": "show", "location": "hall", "scene_block_id": "hall-show",
            "shadow_key": light.name, "cull_collections": ["Courtyard trees"],
            "cast": [], "props": [], "audience_in_shot": False, "min_audience_in_camera": 0,
            "foreground_pov": False, "exterior_visible": False, "exterior_views": [], "doors": [],
            "geometry": {
                "obstacles": [], "contacts": [], "apertures": [], "crouches": [], "foreground": [],
                "camera_checks": [{"point": witness.name, "subject": clock.name, "start": first, "end": last}],
            },
            "state": {
                "occupied_audience": False, "persistent": [], "seating": [], "crowd_pairs": [],
                "swaps": [], "collective": [], "templates": [], "magic": [], "teleport": {},
            },
            "cue_map": [{"cue": "clock", "assets": [clock.name], "witnesses": [witness.name]}] if mapped else [],
            "review_cue_frames": [2] if mapped else [],
            "light_probes": [], "face_offscreen_reason": "Only the clock is in frame.",
        })

    def point(x):
        return {"point": [x, 0, 0], "tolerance": 0.05}

    block = {
        "scene_block_id": "hall-show", "location": "hall", "time_block": "show",
        "start_frame": 1, "end_frame": 8,
        "anchors": {"left": point(20), "right": point(20.4), "table": point(-20)},
        "occupants": [
            {"entity_id": "adjacent-neighbor", "kind": "character", "anchor": "left",
             "state": {"presence": "present", "wardrobe": "show"},
             "bindings": {scene.name: {"object": neighbor.name, "required_objects": [neighbor.name]}}},
            {"entity_id": "hall-program", "kind": "prop", "anchor": "table",
             "state": {"presence": "present", "support": "grounded"},
             "bindings": {scene.name: {"object": prop.name}}},
            {"entity_id": "hall-spectators", "kind": "crowd", "expected_count": 2,
             "state": {"presence": "present"},
             "bindings": {scene.name: {"collection": "Hall crowd", "members": seat_names}}},
        ],
        "transitions": [],
    }
    ledger = {
        "schema_version": 1, "draft": False, "scene_blocks": [block],
        "collection_locations": {name: "court" if name == "Courtyard trees" else "hall"
                                 for name in collections},
    }
    write_json(root / "world_state.json", ledger)
    write_json(root / "map.json", {"locations": {"hall": {
        "biome": "fixture biome", "architecture": "fixture hall",
        "blocks": {"show": {"persistent_ids": [], "min_audience": 0}},
    }}})
    with wave.open(str(root / "clip.wav"), "wb") as clip:
        clip.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
        clip.writeframes(b"\x00\x00" * 8000)
    (root / "script.txt").write_text("Clock", encoding="utf-8")
    write_json(root / "words.json", [{"word": "Clock", "start": 0, "end": 0.09}])
    plans = root / "03_plans"
    plans.mkdir()
    for filename in PLAN_NAMES.values():
        (plans / filename).write_text(
            "# Fixture Plan\n\n## What TO DO\n\nKeep the approved Clock scene.\n\n"
            "## What NOT TO DO\n\nChange the approved scene timing.\n", encoding="utf-8")
    inputs = (root / "script.txt", root / "clip.wav", root / "words.json")
    reviewed = inspect_blueprints(plans, *inputs, fps=24)
    approval = approve_blueprints(plans, *inputs, fps=24, reviewed_digest=reviewed["reviewed_digest"])
    write_json(root / "cues.json", {
        "reviewer": "fixture", "reviewed_complete": True,
        "narration_sha256": digest(root / "clip.wav"),
        "script_sha256": digest(root / "script.txt"), "words_sha256": digest(root / "words.json"),
        "cues": [{"id": "clock", "phrase": "Clock", "words": [0, 0], "frame": 2, "kind": "literal"}],
    })
    manifest = {
        "draft": False, "fps": 24, "range_start": 1, "range_end": 8, "full_start": 1, "full_end": 8,
        "shots": shots, "source": {
            "blend": "base.blend", "world_state": "world_state.json", "world_map": "map.json",
            "narration": "clip.wav", "words": "words.json", "script": "script.txt",
            "cue_inventory": "cues.json", "blueprint_approval": str(approval.relative_to(root)),
            "dependencies": [],
        },
    }
    bpy.ops.wm.save_as_mainfile(filepath=str(root / "base.blend"))
    write_json(root / "manifest.json", manifest)
    return manifest, ledger, alternative.name


def open_blend(path):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)


def render_plan(manifest_path):
    data = json.loads(manifest_path.read_text())
    data["source"]["audit_manifest"] = manifest_path.name
    path = manifest_path.with_name(f"{manifest_path.stem}-render.json")
    write_json(path, data)
    return path


def revised(root, manifest, name, edit):
    open_blend(root / "base.blend")
    edit()
    revision = deepcopy(manifest)
    revision["source"]["blend"] = f"{name}.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(root / revision["source"]["blend"]))
    manifest_path = root / f"{name}.json"
    write_json(manifest_path, revision)
    return manifest_path


def hide_during_second_cut(name, flag="hide_render"):
    item = bpy.data.objects[name]
    for frame, hidden in ((1, False), (4, True), (5, False)):
        setattr(item, flag, hidden)
        item.keyframe_insert(data_path=flag, frame=frame)


def occupancy_failure(report, entity, frame=4):
    failures = [item for item in report["failures"] if item["code"] == "WORLD_OCCUPANCY"]
    assert report["status"] == "fail" and failures, report
    assert [(item["shot"], item["objects"], item["frame_runs"]) for item in failures] == [
        ("S02", [entity], [[frame, frame]])
    ], report
    return failures[0]


def write_review_evidence(take, manifest, preview_frames):
    preview = take / "preview.mp4"
    subprocess.run([
        "ffmpeg", "-v", "error", "-framerate", "24", "-i", str(take / "preview_frames/%06d.png"),
        "-i", str(take.parent / "clip.wav"), "-c:v", "libx264rgb", "-crf", "0", "-c:a", "aac", str(preview),
    ], check=True, timeout=60)

    def sample(frame):
        return {"frame": frame, "path": str(preview_frames[frame - 1].relative_to(take))}

    evidence = {
        "preview": preview.name,
        "contact_sheet": sample(1)["path"],
        "shots": {},
    }
    # QA-8: the motion item cites a motion_audit report for this exact .blend revision.
    write_json(take / "motion_audit.json", {
        "tool": "kreelux.motion_audit", "version": 1, "blend": str(take.parent / "base.blend"),
        "blend_sha256": digest(take.parent / "base.blend"), "scene": manifest["shots"][0]["scene"], "fps": 24.0,
        "range": [1, 8], "step": 1, "thresholds": {}, "shots": [], "findings": [],
        "summary": {"fail": 0, "warn": 0, "by_code": {}}, "status": "pass",
    })
    for shot in manifest["shots"]:
        first, last = shot["start"], shot["end"]
        evidence["shots"][shot["id"]] = {
            "samples": {"start": sample(first), "mid": sample((first + last) // 2), "end": sample(last)},
            "cues": [sample(frame) for frame in shot["review_cue_frames"]],
            "checks": {item: {"status": "pass", "note": "Synthetic review fixture",
                              "evidence": [sample(first)["path"]] + (["motion_audit.json"] if item == "motion" else [])}
                       for item in CHECKLIST},
        }
    write_json(take / "review_evidence.json", evidence)
    return evidence


def verify_review_checkpoint(root, manifest, preview_frames):
    take = root / "baseline"
    evidence = write_review_evidence(take, manifest, preview_frames)
    evidence_path = take / "review_evidence.json"
    manifest_path = root / "manifest.json"
    result = run(manifest_path, take, stage="review")
    assert result["status"] == "fail" and result["failures"][0]["code"] == "REVIEW_ARTIFACT", result
    plan_path = render_plan(manifest_path)
    plan = json.loads(plan_path.read_text())
    plan["source"]["audit_directory"] = take.name
    try:
        verify_audit_routes(plan_path, plan, root / "base.blend", root / "world_state.json", 24, "export")
    except ValueError as error:
        assert "review diagnostic" in str(error), error
    else:
        raise AssertionError("Full export accepted an unresolved Checkpoint 3")
    evidence["climax"] = {
        "contact_sheet": evidence["shots"]["S01"]["cues"][0]["path"], "hero_faces_readable": True, "no_workprint": True,
        "samples": [{"shot": "S01", "frame": 2, "payoff_verb": "recognizes", "tile": [0, 0]}],
    }
    alternate = take / "wrong-tile.png"
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(preview_frames[1]), "-vf", "negate",
                    "-frames:v", "1", str(alternate)], check=True, timeout=60)
    evidence["climax"]["contact_sheet"] = alternate.name
    write_json(evidence_path, evidence)
    result = run(manifest_path, take, stage="review")
    assert result["status"] == "fail" and "does not match its climax" in result["failures"][0]["detail"], result
    evidence["climax"]["contact_sheet"] = evidence["shots"]["S01"]["cues"][0]["path"]
    write_json(evidence_path, evidence)
    result = run(manifest_path, take, stage="review")
    assert result["status"] == "pass", result
    require_pass(manifest_path, take, stage="review")
    verify_retrospective(take, plan_path, plan)
    assert all(shot["audit"]["id"] == shot["id"] for shot in plan["shots"]), "far_detail gets no audit row"


def verify_retrospective(take, plan_path, plan):
    root = take.parent
    manifest_path = root / "manifest.json"
    check = TestCase()

    def export_gate():
        verify_audit_routes(plan_path, plan, root / "base.blend", root / "world_state.json", 24, "export")

    notes = {
        "execution": "Both Clock shots preserved the planned crowd and program.",
        "audit": "The first climax tile differed from frame 2. The corrected tile passed.",
        "outcome": "no_change",
        "reason": "The existing pixel comparison caught the incorrect tile.",
    }
    path = take / "production_review.json"
    with check.assertRaisesRegex(ValueError, "Step 12"):
        export_gate()
    report = take / "review_diagnostic.json"
    original = report.read_bytes()
    for bad in ({"scoped": True}, {"diagnostic_only": True}, {"partial_preview": True},
                {"status": "fail"}, {"range_end": 7}, {"inputs": {"blend": "wrong"}}, {"evidence_sha256": {}}):
        write_json(report, {**json.loads(original), **bad})
        with check.assertRaises(ValueError):
            record_review(take, notes, manifest_path)
    report.write_bytes(original)
    for bad in ({"audit": " "}, {"reports": {}}, {"outcome": "updated", "changes": [{"change": "Fix"}]}):
        with check.assertRaises(ValueError):
            record_review(take, {**notes, **bad}, manifest_path)
    with check.assertRaisesRegex(ValueError, "manifest"):
        record_review(take, notes, plan_path)
    assert not path.exists()
    record_review(take, notes, manifest_path)
    with check.assertRaises(FileExistsError):
        record_review(take, {**notes, "outcome": "deferred"}, manifest_path)
    assert verify_review(take)["outcome"] == "no_change"
    export_gate()

    # Even an equivalent re-serialization leaves a valid strict pass but a different reviewed file.
    for stage in ("prepreview", "review"):
        report = take / f"{stage}_diagnostic.json"
        original = report.read_bytes()
        report.write_bytes(original + b"\n")
        with check.assertRaisesRegex(ValueError, "Step 12"):
            export_gate()
        report.write_bytes(original)
    record = json.loads(path.read_text())
    write_json(path, {**record, "execution": ""})
    with check.assertRaisesRegex(ValueError, "Step 12"):
        export_gate()
    path.rename(take / "earlier-review.json")
    record_review(take, {
        **notes, "outcome": "updated", "reason": "The frame lookup failed on two repeated cuts.",
        "changes": [{"change": "Correct tile indexing", "recovery": "fixture/backup",
                     "verification": "The wrong tile fails and the restored frame 2 passes."}],
    }, manifest_path)
    export_gate()


def verify_partial_scope(root, manifest):
    result = run(root / "manifest.json", root / "full-partial-option", partial_preview=True)
    assert result["status"] == "fail" and "approved excerpt" in result["failures"][0]["detail"], result
    assert not (root / "full-partial-option" / "prepreview_diagnostic.json").exists()

    excerpt = deepcopy(manifest)
    excerpt["range_end"] = excerpt["shots"][-1]["end"] = 7
    path = root / "excerpt.json"
    write_json(path, excerpt)
    take = root / "excerpt"
    result = run(path, take, partial_preview=True)
    assert result["status"] == "pass" and result["partial_preview"] is True, result
    require_pass(path, take, partial_preview=True)
    assert not (take / "prepreview_diagnostic.json").exists()

    # A non-slated excerpt can have two passing reports without ever checking a climax.
    take = root / "unslated"
    run(path, take)
    render_checked_preview(path, take)
    write_review_evidence(take, excerpt, sorted((take / "preview_frames").glob("*.png")))
    result = run(path, take, stage="review")
    assert result["status"] == "pass" and result["partial_preview"] is False, result
    notes = {"execution": "Clock and crowd persisted.", "audit": "All seven frames passed.",
             "outcome": "no_change", "reason": "No repairs were needed."}
    cli = subprocess.run(
        ["python3", str(SCRIPTS / "production_review.py"), str(take), "--record", "--manifest", str(path)],
        input=json.dumps(notes), text=True, capture_output=True, timeout=20,
    )
    assert cli.returncode != 0 and "full cut" in cli.stderr, cli
    assert not (take / "production_review.json").exists()


def verify_rough_cut(root):
    path = root / "manifest.json"
    take = root / "first-view"
    frames = render_rough_cut(path, take)
    assert sorted(int(p.stem) for p in frames.glob("*.png")) == list(range(1, 9))
    movie = assemble(path, frames, take)
    assert movie.is_file() and json.loads(Path(f"{movie}.captions.json").read_text())["video"] == str(movie)
    duration = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=duration",
        "-of", "csv=p=0", str(movie),
    ], text=True)
    assert abs(float(duration) - 8 / 24) < 0.002, duration
    assert not (take / "prepreview_diagnostic.json").exists()
    check = TestCase()
    with check.assertRaises(FileNotFoundError):
        render_checked_preview(path, take)
    with check.assertRaisesRegex(ValueError, "Unknown"):
        render_repair_shots(path, root / "bad-shot", ["S03"])
    repaired = render_repair_shots(path, root / "batch", ["S02"])
    assert sorted(int(p.stem) for p in repaired.glob("*.png")) == list(range(4, 9))
    with check.assertRaisesRegex(ValueError, "Missing rough frame"):
        assemble(path, repaired, root / "incomplete")


def verify_baseline(root, manifest, ledger, trial):
    report = run(root / "manifest.json", root / "baseline")
    assert report["status"] == "pass" and report["scoped"] is False, report
    assert report["audited_shots"]["S02"]["frame_runs"] == [[4, 8]], report
    assert report["inputs"]["world_state"] == digest(root / "world_state.json"), report
    assert report["inputs"]["blueprint_approval"] == digest(root / manifest["source"]["blueprint_approval"]), report
    require_pass(root / "manifest.json", root / "baseline")
    plan = (root / manifest["source"]["blueprint_approval"]).parent / PLAN_NAMES[8]
    original_plan = plan.read_bytes()
    plan.write_bytes(original_plan + b"\nNew unapproved animation beat.\n")
    try:
        require_pass(root / "manifest.json", root / "baseline")
    except ValueError:
        pass
    else:
        raise AssertionError("A changed blueprint was accepted by the prior certificate")
    finally:
        plan.write_bytes(original_plan)
    altered = deepcopy(ledger)
    altered["collection_locations"]["Unused fixture collection"] = "outside"
    write_json(root / "world_state.json", altered)
    try:
        require_pass(root / "manifest.json", root / "baseline")
    except ValueError as error:
        assert "stale" in str(error), error
    else:
        raise AssertionError("Changed ledger was accepted by the prior certificate")
    preview_dir = root / "baseline" / "preview_frames"
    try:
        render_checked_preview(root / "manifest.json", root / "baseline")
    except ValueError as error:
        assert "stale" in str(error), error
    else:
        raise AssertionError("Guarded preview rendered against a stale ledger")
    assert not list(preview_dir.glob("*")), "Stale receipt wrote preview frames"
    write_json(root / "world_state.json", ledger)
    render_checked_preview(root / "manifest.json", root / "baseline")
    preview_frames = sorted(preview_dir.glob("*"))
    assert [int(path.stem) for path in preview_frames] == list(range(1, 9)), preview_frames
    verify_review_checkpoint(root, manifest, preview_frames)
    verify_partial_scope(root, manifest)
    open_blend(root / "base.blend")

    # Geometry and occupants outside the shot's crop do not need a cast entry.
    audit = run(root / "manifest.json", root / "good-audit-trial", camera_trial=("S02", trial))
    assert audit["status"] == "pass" and audit["scoped"] and audit["diagnostic_only"], audit
    good = root / "good-trial"
    render(render_plan(root / "manifest.json"), good, "trial", None,
           camera_trial=("S02", trial), trial_frame=5)
    result = json.loads((good / "fast_eevee_report.json").read_text())
    assert result["geometry"][0]["culled_collections"] == ["Courtyard trees"], result
    assert result["camera_trial"]["camera"] == trial and result["occupancy_frames"] == 5, result
    assert (good / "frames" / "000005.png").is_file(), result
    assert {item["triangles"] for item in result["geometry"]} == {60}, result
    open_blend(root / "base.blend")

    uncropped = deepcopy(manifest)
    uncropped["shots"][1]["cull_collections"] = []
    write_json(root / "unculled.json", uncropped)
    unculled = root / "unculled"
    render(render_plan(root / "unculled.json"), unculled, "inspect", None)
    counts = json.loads((unculled / "fast_eevee_report.json").read_text())["geometry"]
    assert {item["triangles"] for item in counts if item["shot"] == "S02"} == {72}, counts
    open_blend(root / "base.blend")

    spoof_path = render_plan(root / "manifest.json")
    spoof = json.loads(spoof_path.read_text())
    # This layer is in the saved scene but is not the approved route for S02.
    spoof["shots"][1]["view_layer"] = spoof["shots"][0]["view_layer"]
    write_json(spoof_path, spoof)
    try:
        render(spoof_path, root / "route-spoof", "trial", None, camera_trial=("S02", trial))
    except ValueError as error:
        assert "S02" in str(error), error
    else:
        raise AssertionError("Renderer accepted a valid layer outside the approved shot route")
    assert not list((root / "route-spoof").rglob("*.png"))

    export = root / "export-without-receipt"
    try:
        render(render_plan(root / "manifest.json"), export, "export", None)
    except ValueError as error:
        assert "audit_directory" in str(error), error
    else:
        raise AssertionError("Full export ran without a bound prepreview receipt")
    assert not list(export.rglob("*.png"))

    invalid = deepcopy(manifest)
    invalid["shots"][1]["cull_collections"] = ["Hall neighbors"]
    write_json(root / "bad-cull.json", invalid)
    bad = root / "bad-cull"
    try:
        render(render_plan(root / "bad-cull.json"), bad, "trial", None, camera_trial=("S02", trial))
    except ValueError as error:
        assert "Hall neighbors" in str(error) and "other-location ownership" in str(error), error
    else:
        raise AssertionError("Camera trial culled a current-location collection")
    assert not list(bad.rglob("*.png"))


def verify_failures(root, manifest, trial):
    neighbor_path = revised(root, manifest, "hidden-neighbor",
                            lambda: hide_during_second_cut("Neighbor mesh"))
    scoped = run(neighbor_path, root / "scoped-neighbor", shot_ids=["S02"])
    event = occupancy_failure(scoped, "adjacent-neighbor")
    assert scoped["scoped"] and "Neighbor mesh" in event["detail"], scoped
    assert scoped["audited_shots"]["S02"]["frame_runs"] == [[4, 4]], scoped

    def exclude_prop():
        scene = bpy.context.scene
        scene.view_layers["Second cut layer"].layer_collection.children["Hall props"].exclude = True

    prop_path = revised(root, manifest, "omitted-prop", exclude_prop)
    trial_audit = root / "failed-audit-trial"
    command = [bpy.app.binary_path, "-b", str(root / "omitted-prop.blend"), "--python-exit-code", "1",
               "--python", str(SCRIPTS / "prepreview_audit.py"), "--", str(prop_path), str(trial_audit),
               "prepreview", "--camera-trial", "S02", trial]
    process = subprocess.run(command, capture_output=True, text=True, timeout=90)
    assert process.returncode == 1, process.stdout + process.stderr
    diagnostic = json.loads((trial_audit / "camera_trial_prepreview_diagnostic.json").read_text())
    assert diagnostic["scoped"] and diagnostic["diagnostic_only"], diagnostic
    assert "Program mesh" in occupancy_failure(diagnostic, "hall-program")["detail"], diagnostic
    bad = root / "failed-render-trial"
    try:
        render(render_plan(prop_path), bad, "trial", None,
               camera_trial=("S02", trial), trial_frame=8)
    except OccupancyError as error:
        assert error.evidence["frame"] == 4 and error.evidence["failures"][0]["entity_id"] == "hall-program"
    else:
        raise AssertionError("Trial rendered despite missing an off-camera prop")
    report = json.loads((bad / "fast_eevee_report.json").read_text())
    assert report["status"] == "blocked_world_occupancy" and not list(bad.rglob("*.png")), report

    crowd_path = revised(root, manifest, "crowd-shortfall", lambda: hide_during_second_cut("Seat instance B"))
    crowded = run(crowd_path, root / "scoped-crowd", shot_ids=["S02"])
    event = occupancy_failure(crowded, "hall-spectators")
    assert "1 active members; expected 2" in event["detail"] and "Seat instance B" in event["detail"], crowded

    def exclude_crowd():
        layer = bpy.context.scene.view_layers["Second cut layer"]
        layer.layer_collection.children["Hall crowd"].exclude = True

    collection_path = revised(root, manifest, "omitted-crowd", exclude_crowd)
    group = run(collection_path, root / "scoped-crowd-collection", shot_ids=["S02"])
    event = occupancy_failure(group, "hall-spectators")
    assert "Hall crowd" in event["detail"] and "expected 2 members" in event["detail"], group


def verify_render_isolation(root, manifest, ledger, trial):
    holdout_path = revised(root, manifest, "object-holdout",
                           lambda: hide_during_second_cut("Neighbor mesh", "is_holdout"))
    trial_report = run(holdout_path, root / "trial-object-holdout", camera_trial=("S02", trial))
    occupancy_failure(trial_report, "adjacent-neighbor")

    def holdout_props():
        layer = bpy.context.scene.view_layers["Second cut layer"]
        layer.layer_collection.children["Hall props"].holdout = True

    holdout_path = revised(root, manifest, "collection-holdout", holdout_props)
    scoped = run(holdout_path, root / "scoped-collection-holdout", shot_ids=["S02"])
    occupancy_failure(scoped, "hall-program")

    def make_viewport_only():
        item = bpy.data.objects["Neighbor mesh"]
        tree = bpy.data.node_groups.new("Viewport-only neighbor", "GeometryNodeTree")
        tree.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        tree.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        incoming = tree.nodes.new("NodeGroupInput")
        outgoing = tree.nodes.new("NodeGroupOutput")
        flag = tree.nodes.new("GeometryNodeIsViewport")
        switch = tree.nodes.new("GeometryNodeSwitch")
        switch.input_type = "GEOMETRY"
        tree.links.new(flag.outputs["Is Viewport"], switch.inputs["Switch"])
        tree.links.new(incoming.outputs["Geometry"], switch.inputs["True"])
        tree.links.new(switch.outputs["Output"], outgoing.inputs["Geometry"])
        item.modifiers.new("Viewport-only render isolation", "NODES").node_group = tree
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        assert graph.mode == "VIEWPORT" and len(item.evaluated_get(graph).data.polygons) == 6

    geometry_path = revised(root, manifest, "viewport-only-neighbor", make_viewport_only)
    geometry_trial = run(geometry_path, root / "trial-viewport-geometry", camera_trial=("S02", trial))
    event = occupancy_failure(geometry_trial, "adjacent-neighbor")
    assert "surface" in event["detail"] and "Neighbor mesh" in event["detail"], geometry_trial

    aliased = deepcopy(ledger)
    occupants = aliased["scene_blocks"][0]["occupants"]
    copy = deepcopy(occupants[0])
    copy["entity_id"] = "duplicate-neighbor"
    occupants.append(copy)
    write_json(root / "aliased-ledger.json", aliased)
    duplicated = deepcopy(manifest)
    duplicated["source"]["world_state"] = "aliased-ledger.json"
    write_json(root / "duplicate-binding.json", duplicated)
    open_blend(root / "base.blend")
    report = run(root / "duplicate-binding.json", root / "aliased-rejection")
    assert report["status"] == "fail" and report["audited_shots"]["S02"]["frame_runs"] == [[4, 8]], report
    assert any("shares physical root" in issue["detail"] and "duplicate-neighbor" in issue["detail"]
               for issue in report["failures"]), report


def verify_transitions(root, manifest, ledger):
    planned = deepcopy(ledger)
    block = planned["scene_blocks"][0]
    absent = {"presence": "absent", "wardrobe": "show"}
    present = {"presence": "present", "wardrobe": "show"}
    neighbor = block["occupants"][0]
    neighbor["state"] = absent
    neighbor["anchor"] = None
    block["transitions"] = [
        {"entity_id": neighbor["entity_id"], "from_frame": 1, "to_frame": 2,
         "from_anchor": None, "to_anchor": "left", "from_state": absent, "to_state": present,
         "reason": "Neighbor enters after the clock rings"},
        {"entity_id": neighbor["entity_id"], "from_frame": 4, "to_frame": 6,
         "from_anchor": "left", "to_anchor": "right", "from_state": present, "to_state": present,
         "reason": "Neighbor changes seats"},
        {"entity_id": neighbor["entity_id"], "from_frame": 7, "to_frame": 8,
         "from_anchor": "right", "to_anchor": None, "from_state": present, "to_state": absent,
         "reason": "Neighbor leaves the hall"},
    ]
    write_json(root / "transitions-ledger.json", planned)

    def animate():
        root_obj = bpy.data.objects["Neighbor mesh"]
        for frame, hidden in ((1, True), (2, False), (8, True)):
            root_obj.hide_render = hidden
            root_obj.keyframe_insert(data_path="hide_render", frame=frame)
        for frame, x in ((1, 20), (2, 20), (3, 20.02), (4, 20), (5, 20.2), (6, 20.4)):
            root_obj.location.x = x
            root_obj.keyframe_insert(data_path="location", index=0, frame=frame)
        root_obj.animation_data.action.name = "Neighbor Planned Movement"

    revised_manifest = deepcopy(manifest)
    revised_manifest["source"]["world_state"] = "transitions-ledger.json"
    # Bind the neighbor to the legacy cast here to exercise the POP_IN check
    # as well as the world-state gate during the logged entry.
    for shot in revised_manifest["shots"]:
        shot["cast"] = [{
            "root": "Neighbor mesh", "rig": "Neighbor mesh", "meshes": ["Neighbor mesh"],
            "kind": "creature", "role": "supporting",
            "idle": {"owner": "Neighbor mesh", "action": "Neighbor Planned Movement"},
            "expressions": {"mode": "pose", "shouts": [], "keys": [
                {"frame": frame, "emotion": "neutral", "mouth_open": False,
                 "controls": [{"owner": "Neighbor mesh", "axis": "x", "min_deg": -1, "max_deg": 1}]}
                for frame in (shot["start"], shot["end"])
            ]},
        }]
        shot["geometry"]["obstacles"] = ["Clock face"]
        shot["state"]["teleport"] = {"Neighbor mesh": 0.25}
    path = revised(root, revised_manifest, "transitions", animate)
    good = run(path, root / "transition-audit")
    assert good["status"] == "pass" and good["audited_shots"]["S02"]["frame_runs"] == [[4, 8]], good

    # Without the reviewed move, frame 5 is outside both registered seat tolerance and the crop.
    block["transitions"].pop(1)
    exit_transition = block["transitions"][1]
    exit_transition["from_anchor"] = "left"
    write_json(root / "transitions-ledger.json", planned)
    invalid = run(path, root / "unlogged-move", shot_ids=["S02"])
    event = occupancy_failure(invalid, "adjacent-neighbor", frame=5)
    assert "outside its assigned anchor/zone" in event["detail"], invalid


def check():
    with TemporaryDirectory(prefix="kreelux-world-state-") as directory:
        root = Path(directory).resolve()
        manifest, ledger, trial = fixture(root)
        initial = digest(root / "base.blend")
        verify_rough_cut(root)
        verify_baseline(root, manifest, ledger, trial)
        verify_failures(root, manifest, trial)
        verify_render_isolation(root, manifest, ledger, trial)
        verify_transitions(root, manifest, ledger)
        assert digest(root / "base.blend") == initial
    print("PASS: full and scoped occupancy, render isolation, crowd instancers, camera trials, "
          "location culling, transitions, stale ledger, partial receipt isolation, Checkpoint 3 and Step 12 export gates")


if __name__ == "__main__":
    check()

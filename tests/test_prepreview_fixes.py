"""Blender 5.2.5 fixtures for the WP5 prepreview fixes (QA-4..QA-9, QA-11, EE-07).

Run: Blender -t 2 -b --factory-startup --python-exit-code 1 --python tests/test_prepreview_fixes.py
QA-2 is covered by test_diagnostic.py and test_world_state.py (strict mode now evaluates frames).
"""

from contextlib import closing
import hashlib
import json
import math
from math import radians
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory

import bpy
from mathutils import Euler, Vector

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import prepreview_state as state
from fast_eevee_scene import evaluate_render_graph
from prepreview_framing import audit_framing
from prepreview_repair import RepairLimitReached, reserve_repair, reserve_round
from prepreview_review import _check_motion_report


class Ctx:
    meters_per_unit = 1.0
    tolerance = 0.001
    entry_transition = None
    complete_shot = True

    def __init__(self):
        self.scene = bpy.context.scene
        self.previous = {}
        self.out = []
        self.frame = None

    def at(self, frame):
        self.frame = frame
        self.scene.frame_set(frame)
        self.depsgraph = bpy.context.evaluated_depsgraph_get()

    def object(self, name):
        return self.scene.objects[name]

    def is_visible(self, obj):
        return not obj.evaluated_get(self.depsgraph).hide_render

    def fail(self, code, detail, objects=()):
        self.out.append((self.frame, code, detail))

    def frames(self, code, text=""):
        return [frame for frame, kind, detail in self.out if kind == code and text in detail]


def reset(fps):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = fps
    return bpy.context.scene


def mesh(name, location=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=0.5, location=location)
    obj = bpy.context.object
    obj.name = name
    return obj


def check_keyed_limit():
    """QA-4: keys past a Limit Rotation are caught even though the constraint clamps them."""
    reset(60)
    bpy.ops.object.armature_add()
    rig = bpy.context.object
    rig.name = "Rig"
    roles = sorted(state._LIMIT_ROLES)
    bpy.ops.object.mode_set(mode="EDIT")
    for index in range(1, len(roles)):
        bone = rig.data.edit_bones.new(f"Bone{index}")
        bone.head, bone.tail = (index, 0, 0), (index, 0, 1)
    bpy.ops.object.mode_set(mode="OBJECT")
    limits = {}
    for role, bone in zip(roles, rig.pose.bones):
        bone.rotation_mode = "XYZ"
        limit = bone.constraints.new("LIMIT_ROTATION")
        limit.owner_space = "LOCAL"
        limit.use_limit_x = limit.use_transform_limit = True
        limit.min_x, limit.max_x = radians(-45), radians(45)
        limits[role] = {"owner": rig.name, "bone": bone.name, "constraint": limit.name,
                        "axis": "x", "min_deg": -45, "max_deg": 45}
    moving = rig.pose.bones[0]
    for frame, degrees in ((1, 0), (61, 300)):
        moving.rotation_euler = (radians(degrees), 0, 0)
        moving.keyframe_insert("rotation_euler", frame=frame)
    ctx = Ctx()
    for frame in range(1, 62):
        ctx.at(frame)
        state._check_blocky_limits(ctx, {"root": rig.name, "limits": limits})
    keyed = ctx.frames("RIG_POSE", "keyed beyond")
    # Before the fix, RIG_POSE never fired: the clamped angle froze at 45 then snapped to -45 at f36.
    assert keyed and keyed[0] in (15, 16) and 36 in keyed and keyed == list(range(keyed[0], 62)), ctx.out
    assert not ctx.frames("RIG_LIMIT"), ctx.out
    # A 370° key is 10° to the limit, so nothing clamps and nothing fires.
    rig.pose.bones[1].rotation_euler = (radians(370), 0, 0)
    rig.pose.bones[1].keyframe_insert("rotation_euler", frame=1)
    ctx = Ctx()
    ctx.at(1)
    state._check_blocky_limits(ctx, {"root": rig.name, "limits": limits})
    assert ctx.out == [], ctx.out


def check_teleport_per_second():
    """QA-5: the same m/s gives the same result at 24 and 60 fps; a cut is not a teleport."""
    for fps in (24, 60):
        for speed, expect in ((4.8, False), (9.0, True)):
            reset(fps)
            actor = mesh("Actor")
            shots = [{"id": "S1", "block": "B", "start": 1, "end": 3, "props": []},
                     {"id": "S2", "block": "B", "start": 4, "end": 6, "props": []}]
            cast = {"Actor": {"root": "Actor", "meshes": ["Actor"], "kind": "blocky"}}
            ctx = Ctx()
            for frame in range(1, 7):
                shot = shots[frame > 3]
                # Constant speed inside each shot, plus a 5 m relocation exactly at the cut.
                actor.location.x = speed * frame / fps + (5 if frame > 3 else 0)
                ctx.at(frame)
                state._check_teleports(ctx, shot, {"teleport": {"Actor": 0.25}, "magic": []}, frame, cast)
            hits = ctx.frames("TELEPORT")
            assert bool(hits) is expect and 4 not in hits, (fps, speed, ctx.out)
    assert state.magic_frames(24) == (4, 6) and state.magic_frames(30) == (5, 7) and state.magic_frames(60) == (10, 15)
    magic = {"root": "Actor", "anticipation": 1, "spawn": 3, "end": 6, "driver": "Actor"}
    try:
        state._check_teleports(Ctx(), {**shots[0], "end": 20}, {"teleport": {"Actor": 0.25}, "magic": [magic]}, 9, cast)
    except ValueError as error:
        assert "10–15 frame" in str(error), error
    else:
        raise AssertionError("A 100 ms magic cue passed at 60 fps")
    ctx = Ctx()
    ctx.at(15)
    state._check_teleports(ctx, {**shots[0], "end": 20}, {"teleport": {"Actor": 0.25},
                           "magic": [{**magic, "end": 12}]}, 15, cast)


def smoothstep(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def check_collective_ease():
    """QA-6: an eased 45 degree turn starting on the cue passes; one starting 200 ms late fails."""
    for delay, expect in ((0, False), (12, True)):
        reset(60)
        actors = [mesh(name, (index * 2, 0, 0)) for index, name in enumerate(("A", "B"))]
        direction = Vector((0, 1, 0))
        direction.rotate(Euler((0, 0, radians(45))))
        target = mesh("Target", Vector((1, 0, 0)) + direction * 20)
        cue, end = 11, 11 + delay + 40
        event = {"roots": ["A", "B"], "controls": [{"owner": "A", "forward": [0, 1, 0]},
                                                   {"owner": "B", "forward": [0, 1, 0]}],
                 "baseline": cue - 1, "cue": cue, "end": end, "target": target.name,
                 "min_turn_deg": 40, "max_error_deg": 5}
        shot = {"id": "S1", "start": 1, "end": end}
        ctx = Ctx()
        for frame in range(cue - 1, end + 1):
            for actor in actors:
                actor.rotation_euler.z = radians(45) * smoothstep((frame - cue - delay + 1) / 30)
            ctx.at(frame)
            state._check_collective(ctx, shot, {"collective": [event]}, frame, {"A": {}, "B": {}})
        assert bool(ctx.frames("COLLECTIVE_CUE")) is expect, (delay, ctx.out)
        assert not ctx.frames("COLLECTIVE_TARGET"), ctx.out


def check_clear_glass():
    """QA-7: clear glass near the lens passes coverage; a diffuse plane fails; glass still embeds.
    Transmission is clear only with EEVEE ray tracing and raytraced refraction; the fast look renders it opaque."""
    scene = reset(24)
    camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Lens"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    pane = mesh("Porthole quartz", (0, 0, -0.3))
    pane.scale = (1.6, 1.6, 0.01)
    material = bpy.data.materials.new("Quartz")
    material.use_nodes = True
    principled = next(node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
    principled.inputs["Transmission Weight"].default_value = 1.0
    pane.data.materials.append(material)
    shot = {"id": "S1", "start": 1, "end": 1}

    def findings():
        scene.frame_set(1)
        return evaluate_render_graph(scene, bpy.context.view_layer,
                                     lambda graph: audit_framing(scene, graph, camera, shot, 1))

    def blocked():
        return any(code == "NEAR_PLANE_BLOCKER" for code, _, _ in findings())

    scene.eevee.use_raytracing = False
    assert blocked(), findings()
    scene.eevee.use_raytracing = material.use_raytrace_refraction = True
    assert findings() == [], findings()
    material.use_raytrace_refraction = False
    assert blocked(), findings()
    scene.eevee.use_raytracing = False
    principled.inputs["Transmission Weight"].default_value = 0.0
    assert blocked(), findings()
    principled.inputs["Alpha"].default_value = 0.095
    assert findings() == [], findings()
    principled.inputs["Transmission Weight"].default_value = 1.0
    pane.location.z, pane.scale = 0, (1, 1, 1)
    assert any(code == "CAMERA_INSIDE_BODY" for code, _, _ in findings()), findings()


def check_motion_evidence(root):
    """QA-8: the review motion item validates a WP1 report against the shot frames."""
    blend = root / "reviewed.blend"
    blend.write_bytes(b"BLENDER fixture")
    shot = {"id": "S1", "scene": "Scene", "start": 10, "end": 20}
    base = {"tool": "kreelux.motion_audit", "version": 1, "blend": str(blend),
            "blend_sha256": hashlib.sha256(blend.read_bytes()).hexdigest(),
            "scene": "Scene", "fps": 60.0, "range": [1, 30], "step": 1, "thresholds": {}, "shots": [],
            "findings": [], "summary": {"fail": 0, "warn": 0, "by_code": {}}, "status": "pass"}

    def finding(frame, severity="fail"):
        return {"code": "POSE_POP", "severity": severity, "frame": frame, "shot": "S1", "object": "Rig",
                "bone": None, "value": 90.0, "limit": 60.0, "unit": "m/s2", "on_screen": True, "detail": "pop"}

    def check(**changes):
        path = root / "motion.json"
        path.write_text(json.dumps({**base, **changes}), encoding="utf-8")
        _check_motion_report(path, shot, blend.resolve(), {})

    check()
    check(findings=[finding(25), finding(15, "warn")], status="fail")
    for changes, message in (
        ({"findings": [finding(12)], "status": "fail"}, "fails at frames [12]"),
        ({"tool": "other"}, "not a kreelux.motion_audit"),
        ({"range": [12, 30]}, "must audit every frame"),
        ({"step": 2}, "must audit every frame"),
        ({"blend_sha256": "0" * 64}, "earlier or unsaved revision"),
        ({"blend_sha256": None}, "earlier or unsaved revision"),
        ({"scene": "Other"}, "another .blend or scene"),
        ({"findings": [{**finding(25), "on_screen": "yes"}], "status": "fail"}, "malformed finding"),
        ({"findings": [finding(25)]}, "status disagrees"),
    ):
        try:
            check(**changes)
        except ValueError as error:
            assert message in str(error), (changes, error)
        else:
            raise AssertionError(f"Accepted {changes}")


def check_repair_ledger(root):
    """One reservation covers the whole batch. Neither shot changes nor direction reset the cut."""
    from concurrent.futures import ThreadPoolExecutor
    from unittest import TestCase

    check = TestCase()
    ledger = root / "repairs.sqlite"
    review = "qa/review_log.md#9 — user reviewed rough take 1"
    with closing(sqlite3.connect(ledger)) as db:
        db.execute("CREATE TABLE repairs (shot TEXT PRIMARY KEY, attempts INTEGER NOT NULL)")
        db.execute("INSERT INTO repairs VALUES ('S27', 2)")
        db.commit()
    with check.assertRaises(ValueError):
        reserve_round(ledger, {"S27": ["CONTACT"]}, review="  ")
    with check.assertRaises(ValueError):
        reserve_repair(ledger, ["S27"], code="CONTACT")
    with check.assertRaises(ValueError):
        reserve_round(ledger, {"S27": []}, review=review)
    assert reserve_repair(ledger, ["S27"], code="DRAFT") == {"S27": 0}
    assert reserve_round(ledger, {"S27": ["contact", "SIGNAGE"], "S28": ["POSE_POP"],
                                  "S29": ["CUE_INPUT"]}, review=review) == 1
    assert reserve_repair(ledger, ["S99"], code="CAMERA", review=review, user_directed=True) == {"S99": 2}
    for code in ("POSE_POP", "NEW", None):
        with check.assertRaises(RepairLimitReached):
            reserve_repair(ledger, ["S88"], code=code, review="different take", user_directed=True)
    with closing(sqlite3.connect(ledger)) as db:
        assert db.execute("SELECT attempts FROM repairs").fetchone() == (2,)
        assert db.execute("SELECT COUNT(*) FROM repair_rounds").fetchone() == (2,)

    def batch(i):
        try:
            return reserve_round(root / "race.sqlite", {str(i): ["A"]}, review=review)
        except RepairLimitReached:
            return 0

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sorted(pool.map(batch, range(4))) == [0, 0, 1, 2]


def check_crowd_liveness():
    """QA-11: a 2 s on-screen span under 1 degree of bone motion fails; a looping idle passes."""
    for name, wobble, expect in (("Blinker", lambda frame: 0.5 if frame == 40 else 0.0, True),
                                 ("Idler", lambda frame: 3 * math.sin(frame / 60 * 2 * math.pi), False)):
        reset(60)
        bpy.ops.object.armature_add()
        rig = bpy.context.object
        rig.name = name
        bone = rig.pose.bones[0]
        bone.rotation_mode = "XYZ"
        for frame in range(1, 151):
            bone.rotation_euler.x = radians(wobble(frame))
            bone.keyframe_insert("rotation_euler", frame=frame)
        rig.animation_data.action.name = "Idle"
        body = mesh(f"{name} body")
        body.parent = rig
        actor = {"root": name, "role": "background", "kind": "blocky", "meshes": [body.name],
                 "idle": {"owner": name, "action": "Idle"}, "expressions": {"mode": "pose"}}
        shot = {"id": "S1", "start": 1, "end": 150}
        ctx = Ctx()
        for frame in range(1, 151):
            ctx.at(frame)
            state._check_crowd_actions(ctx, shot, frame, {name: actor}, ())
        frozen = ctx.frames("CROWD_FROZEN", "over 2 s")
        assert bool(frozen) is expect, (name, ctx.out)
        assert not ctx.frames("CROWD_FROZEN", "anywhere in the shot"), ctx.out
        if expect:
            assert frozen == [121], frozen
    # A 1.5° peak-to-peak idle passes whatever its phase when the span starts.
    for phase in (0.0, math.pi / 2):
        reset(60)
        bpy.ops.object.armature_add()
        rig = bpy.context.object
        rig.name = "Swayer"
        bone = rig.pose.bones[0]
        bone.rotation_mode = "XYZ"
        for frame in range(1, 301):
            bone.rotation_euler.x = radians(0.75 * math.sin(phase + frame / 90 * 2 * math.pi))
            bone.keyframe_insert("rotation_euler", frame=frame)
        rig.animation_data.action.name = "Idle"
        body = mesh("Swayer body")
        body.parent = rig
        actor = {"root": "Swayer", "role": "background", "kind": "blocky", "meshes": [body.name],
                 "idle": {"owner": "Swayer", "action": "Idle"}, "expressions": {"mode": "pose"}}
        ctx = Ctx()
        for frame in range(1, 301):
            ctx.at(frame)
            state._check_crowd_actions(ctx, {"id": "S1", "start": 1, "end": 300}, frame, {"Swayer": actor}, ())
        assert not ctx.frames("CROWD_FROZEN"), (phase, ctx.out)


if __name__ == "__main__":
    check_keyed_limit()
    check_teleport_per_second()
    check_collective_ease()
    check_clear_glass()
    check_crowd_liveness()
    with TemporaryDirectory(prefix="kreelux-prepreview-fixes-") as directory:
        check_motion_evidence(Path(directory))
    with TemporaryDirectory(prefix="kreelux-repair-") as directory:
        check_repair_ledger(Path(directory))
    print("PASS: keyed rig limits, per-second teleport and magic, eased collective cue, clear glass, "
          "crowd liveness windows, motion review evidence, two full-cut repair rounds")

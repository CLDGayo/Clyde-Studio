"""Run with python3 -B tests/test_finish_gate.py. Plain Python on small stand-in records."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import finish_gate  # noqa: E402
from prepreview_repair import RepairLimitReached, reserve_round  # noqa: E402


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_case(root):
    """One passing two-shot review with nothing found. Returns the review dict and a function that saves it."""
    root.mkdir(parents=True, exist_ok=True)
    for name in ("motion.glb", "finishing.blend", "video.mp4", "climax.png", "clip.mp4"):
        (root / name).write_bytes(name.encode())
    shots = [dict(id="S01", camera="Cam1", start=1, end=12), dict(id="S02", camera="Cam2", start=13, end=24)]
    (root / "take.json").write_text(json.dumps(dict(
        glb="motion.glb", start=1, end=24, fps=24, width=64, height=96, shots=shots)))
    blend = sha(root / "finishing.blend")
    records = {
        "binding.json": dict(type="Blender binding evidence", take_sha256=sha(root / "take.json"),
                             glb_sha256=sha(root / "motion.glb"), blend_sha256=blend, frames=24),
        "preview.json": dict(mode="preview", status="complete", blend=str(root / "finishing.blend"), blend_sha256=blend,
                             take_sha256=sha(root / "take.json"), range_start=1, range_end=24,
                             video=str(root / "video.mp4"), video_sha256=sha(root / "video.mp4"), findings=[]),
        "motion.json": dict(tool="kreelux.motion_audit", blend_sha256=blend, step=1, findings=[],
                            shots=[dict(id=s["id"], start=s["start"], end=s["end"]) for s in shots]),
    }
    for name, record in records.items():
        (root / name).write_text(json.dumps(record))
    review = dict(take="take.json", binding="binding.json", preview="preview.json", motion=["motion.json"],
                  watched=sha(root / "video.mp4"),
                  climax="climax.png", shots=dict(S01="Clyde reads clearly.", S02="The door shuts on cue."), findings=[])

    def save(**changes):
        path = root / "finish_review.json"
        path.write_text(json.dumps({**review, **changes}))
        return path
    return records, save


class FinishGate(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.records, self.save = write_case(self.root)

    def change(self, name, **fields):
        (self.root / name).write_text(json.dumps({**self.records[name], **fields}))

    def blocked(self, pattern, **changes):
        with self.assertRaisesRegex(finish_gate.FinishBlocked, pattern):
            finish_gate.check(self.save(**changes))

    def pop(self, **fields):
        return dict(severity="fail", on_screen=True, shot="S01", code="POSE_POP", frame=5, object="Spark_1", **fields)

    def test_clean_cut_passes(self):
        self.assertEqual(finish_gate.check(self.save()), dict(rows=[], shipped=[], logged=0, picture=None))

    def test_measured_only_findings_are_written_down(self):
        self.change("motion.json", findings=[
            self.pop(), {**self.pop(), "object": "Spark_2", "shot": "S02", "frame": 14},
            {**self.pop(), "object": "Hidden", "on_screen": False}, {**self.pop(), "object": "Tiny", "severity": "warn"}])
        self.blocked("Nobody has judged S01 f5 POSE_POP .*Spark_1")
        sparks = dict(shot="*", code="POSE_POP", object="Spark_*", visible=False, note="Sparks restarting their loop.")
        self.assertEqual(finish_gate.check(self.save(findings=[sparks]))["logged"], 1)
        self.blocked("Spark_2", findings=[{**sparks, "shot": "S01"}])
        self.blocked("start and end", findings=[{**sparks, "object": "*"}])  # no blanket pardon
        self.blocked("note", findings=[{**sparks, "note": " "}])
        self.blocked("matches no shot", findings=[{**sparks, "shot": "S1"}])

    def test_a_crowded_finding_needs_every_part_judged(self):
        # motion_audit joins the parts that jump on one frame under their scene root and lists them in objects
        self.change("motion.json", findings=[{**self.pop(), "object": "Scene_root", "objects": ["DAD_leg", "Spark_1"]}])
        sparks = dict(shot="*", code="POSE_POP", object="Spark_*", visible=False, note="Sparks restarting their loop.")
        self.blocked(r"\(DAD_leg\)", findings=[sparks])
        self.blocked("DAD_leg", findings=[{**sparks, "object": "Scene_root"}])
        leg = dict(shot="S01", code="POSE_POP", object="DAD_leg", visible=False, note="Behind the counter.")
        self.assertEqual(finish_gate.check(self.save(findings=[sparks, leg]))["logged"], 2)

    def test_visible_problem_needs_a_fix_or_the_user(self):
        seen = dict(shot="S02", code="HAND_GAP", object="Mom", start=14, end=20, visible=True, note="Cup floats off her hand.")
        self.blocked("S02 f14-20 .*Cup floats", findings=[seen])
        self.blocked("Cup floats", findings=[{**seen, "decision": "fix", "user": "fix it"}])
        ship = {**seen, "decision": "ship", "user": "ship it, 2026-12-22", "clip": "clip.mp4"}
        self.assertEqual(finish_gate.check(self.save(findings=[ship]))["shipped"], [ship])
        self.blocked("clip", findings=[{**ship, "clip": "missing.mp4"}])
        self.blocked("user", findings=[{**ship, "user": ""}])
        self.blocked("start and end", findings=[{k: v for k, v in ship.items() if k != "start"}])
        for wide in (dict(shot="*"), dict(object="*"), dict(object=["Mom", "Wall_*"])):  # one clip never clears the rest
            self.blocked("exact shot and objects", findings=[{**ship, **wide}])

    def test_kept_checks_cannot_be_called_invisible(self):
        for code in finish_gate.KEPT:
            self.change("preview.json", findings=[dict(shot="S02", code=code, start=13, end=14, objects=["Porch"], detail="")])
            row = dict(shot="S02", code=code, object="Porch", start=13, end=14, visible=False, note="Quick.")
            self.blocked(f"S02 f13-14 {code}", findings=[row])
            finish_gate.check(self.save(findings=[{**row, "visible": True, "decision": "ship", "user": "ok", "clip": "clip.mp4"}]))

    def test_goal_review_after_two_rounds_accepts_only_documented_minor_findings(self):
        goal = dict(goal="Test goal through Step 13", reviewer="Kreelux reviewer",
                    reviewed_digest=sha(self.root / "video.mp4"), reason="Checked the full cut and sheet.")
        minor = dict(shot="S02", code="GESTURE", object="Mom", start=14, end=16, visible=True,
                     note="Brief hand wobble", decision="ship", approved_by="goal", severity="minor",
                     reason="The hand still points at the right door.", clip="clip.mp4",
                     clip_sha256=sha(self.root / "clip.mp4"))
        opts = dict(goal_review=goal, findings=[minor])
        self.blocked("two repair rounds", **opts)
        ledger = self.root / "qa" / "repair-attempts.sqlite3"
        self.assertFalse(ledger.exists())
        ledger.parent.mkdir()
        for n in (1, 2):
            self.assertEqual(reserve_round(ledger, {"S02": ["GESTURE"]}, review="Checkpoint 2 goal review"), n)
            if n == 1:
                self.blocked("two repair rounds", **opts)
        with self.assertRaises(RepairLimitReached):
            reserve_round(ledger, {"S02": ["OTHER"]}, review="Resume")
        self.assertEqual(finish_gate.check(self.save(**opts))["shipped"], [minor])
        self.blocked("goal", findings=[minor])
        self.blocked("goal", goal_review={**goal, "reviewed_digest": "0"*64}, findings=[minor])
        for change in (dict(severity="blocker"), dict(reason=" "), dict(user="ship"),
                       dict(approved_by="goall", user="ship"),
                       dict(clip_sha256="other"), dict(clip="missing"), dict(reserved=True),
                       dict(shot="S0?"), dict(object="M[oa]m"), dict(end=25),
                       *(dict(code=code) for code in finish_gate.KEPT)):
            with self.subTest(change=change):
                self.blocked("goal|exact shot|clip", goal_review=goal, findings=[{**minor, **change}])
        self.blocked("earlier preview", watched="old", **opts)
        (self.root / "clip.mp4").write_bytes(b"replaced")
        self.blocked("clip", **opts)

    def test_goal_uses_two_rounds_for_whole_film_only(self):
        film = self.root / "Sunrise"
        (film / "shared").mkdir(parents=True)
        (film / "qa").mkdir()
        ledger = film / "qa" / "repair-attempts.sqlite3"
        for n in (1, 2):
            chapter = film / f"Sunrise - Chapter {n}"
            (chapter / "qa").mkdir(parents=True)
            reserve_round(ledger, {f"{n}/S02": ["GESTURE"]}, review="Full film review")
            reserve_round(chapter / "qa" / ledger.name, {"S02": ["GESTURE"]}, review="Chapter evidence")
        for name in ("Sunrise - Chapter 1", "Sunrise - Chapter 2", "Another - Chapter 1"):
            root = film / name / "04_three" / "take-02"
            _, save = write_case(root)
            goal = dict(goal="Long film", reviewer="Kreelux", reason="Reviewed film and chapter",
                        reviewed_digest=sha(root / "video.mp4"))
            row = dict(shot="S02", code="GESTURE", object="Mom", start=14, end=16, visible=True,
                       note="Brief wobble", decision="ship", approved_by="goal", severity="minor",
                       reason="Pose still reads", clip="clip.mp4", clip_sha256=sha(root / "clip.mp4"))
            path = save(goal_review=goal, findings=[row])
            if name.startswith("Another"):
                with self.assertRaisesRegex(finish_gate.FinishBlocked, "two repair rounds"):
                    finish_gate.check(path)
            else:
                self.assertEqual(finish_gate.check(path)["shipped"], [row])

    def test_evidence_must_match_the_saved_file(self):
        for name, fields, pattern in (
                ("binding.json", dict(blend_sha256="old"), "binding"), ("binding.json", dict(take_sha256="old"), "binding"),
                ("preview.json", dict(blend_sha256="old"), "preview"), ("preview.json", dict(mode="inspect"), "preview"),
                ("preview.json", dict(range_end=12), "preview"), ("preview.json", dict(video_sha256="old"), "preview"),
                ("motion.json", dict(blend_sha256="old"), "motion"), ("motion.json", dict(step=2), "motion"),
                ("motion.json", dict(shots=self.records["motion.json"]["shots"][:1]), "motion.*S02")):
            self.change(name, **fields)
            self.blocked(pattern)
            self.change(name)
        self.blocked("S02", shots=dict(S01="Only one watched."))
        self.blocked("climax", climax="none.png")
        self.blocked("earlier preview", watched="old")  # new evidence under an old review
        path = self.save()
        (self.root / "finishing.blend").write_bytes(b"edited")
        with self.assertRaisesRegex(finish_gate.FinishBlocked, "saved again"):
            finish_gate.check(path)

    def test_runs_join_neighbouring_frames(self):
        found = [("S01", 3, "X", "a", ["B"]), ("S01", 4, "X", "b", ["A"]), ("S01", 6, "X", "c", ["A"]), ("S02", 7, "X", "d", [])]
        self.assertEqual([(r["shot"], r["start"], r["end"], r["objects"]) for r in finish_gate.runs(found)],
                         [("S01", 3, 4, ["A", "B"]), ("S01", 6, 6, ["A"]), ("S02", 7, 7, [])])

    def test_command_line(self):
        run = lambda path: subprocess.run([sys.executable, "-B", str(SCRIPTS / "finish_gate.py"), str(path)],
                                          capture_output=True, text=True)
        self.assertIn("READY", run(self.save()).stdout)
        result = run(self.save(shots={}))
        self.assertEqual(result.returncode, 1)
        self.assertIn("S01", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()

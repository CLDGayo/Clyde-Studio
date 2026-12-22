"""Run with python3 -B tests/test_review_storage.py. All records stay in a temporary home."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from test_finish_gate import write_case


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "production_review.py"


class ReviewStorage(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.library = self.home / "Documents/ChatGPT/Kreelux Records"

    def run_cli(self, *args, notes=None, success=True):
        result = subprocess.run([sys.executable, "-B", str(SCRIPT), *args],
                                input=json.dumps(notes), text=True, capture_output=True,
                                env={**os.environ, "HOME": str(self.home)}, timeout=10)
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result

    def full_cut(self):
        project = self.home / "An Episode"
        qa = project / "04_blender/qa"
        take = qa / "take-02"
        take.mkdir(parents=True)
        evidence = take / "review_evidence.json"
        evidence.write_bytes(b"{}")
        log = qa / "production-review.md"
        log.write_bytes(b"initial")
        manifest = qa / "shot_manifest.json"
        manifest.write_bytes(b'{"range_start":1,"range_end":12,"full_start":1,"full_end":12}')
        for stage in ("prepreview", "review"):
            report = dict(stage=stage, status="pass", failures=[], saved_snapshot=True, scoped=False,
                          partial_preview=False, diagnostic_only=False, range_start=1, range_end=12,
                          inputs=dict(blend="fixture", manifest=hashlib.sha256(manifest.read_bytes()).hexdigest()),
                          evidence_sha256={str(evidence): hashlib.sha256(evidence.read_bytes()).hexdigest()})
            (take / f"{stage}_diagnostic.json").write_text(json.dumps(report))
        notes = dict(execution="Setup", audit="Checked", outcome="no_change", reason="Sound",
                     lessons=["Lantern handoff — show the new grip before the release."])
        return project, take, manifest, notes

    def test_lesson_graph(self):
        project, take, manifest, notes = self.full_cut()
        self.run_cli(take, "--record", "--manifest", manifest, notes=notes)
        graph = self.library / "graphify-out/graph.json"
        before = graph.read_bytes()
        self.run_cli(take, "--preserve")
        self.assertEqual(graph.read_bytes(), before)
        history = self.home / "Old Episode/qa/step10-retrospective.md"
        history.parent.mkdir(parents=True)
        history.write_text("## Lessons\n\n- Balloon float — keep a fixed landmark.\n")
        self.run_cli(history, "--preserve")
        self.assertNotEqual(graph.read_bytes(), before)
        project.rename(self.home / "archived")
        history.unlink()
        for query, expected, source in [("lantern", "new grip", "An Episode"),
                                        ("balloon", "fixed landmark", "Old Episode")]:
            result = subprocess.run([sys.executable, "-B", str(SCRIPT.with_name("review_graph.py")), "query", query],
                                    env={**os.environ, "HOME": str(self.home)}, text=True,
                                    capture_output=True, timeout=20, check=True)
            self.assertIn(expected, result.stdout)
            self.assertIn(source, result.stdout)
        self.assertEqual(sum(n.get("kind") == "lesson" for n in json.loads(graph.read_bytes())["nodes"]), 2)

    def test_measurement_graph_and_export_refresh(self):
        project, take, manifest, notes = self.full_cut()
        from test_review_metrics import issue, sample
        notes["performance"] = sample()
        notes["performance"]["first_pass"] = "unknown"
        self.run_cli(take, "--record", "--manifest", manifest, notes=notes, success=False)
        self.assertFalse((take / "production_review.json").exists())
        notes["performance"] = sample()
        from retention_score import score
        notes["performance"]["mistakes"][0]["detected_step"] = 11
        card = score("cut", "take-02", {"hook": "pass", "payoff": "warning"})
        notes["performance"]["retention_scorecard"] = card
        self.run_cli(take, "--record", "--manifest", manifest, notes=notes)
        saved = self.library / project.name / "04_blender/qa/take-02/production_review.json"
        before = saved.read_bytes()
        self.assertEqual(json.loads(before)["workflow_steps"], 15)
        output = self.library / "graphify-out"
        report = output / "improvement-report.md"
        self.assertIn("1 complete", report.read_text())
        self.assertNotIn("Improved ", report.read_text())
        self.run_cli(take, "--preserve", "--post-export", notes=[issue()], success=False)
        self.assertTrue((output / ".reviews_pending").exists())
        export = [dict(issue("AUDIO_PEAK"), detected_step=13)]
        self.run_cli(take, "--preserve", "--post-export",
                     notes=[dict(export[0], detected_step=11)], success=False)
        self.run_cli(take, "--preserve", "--post-export", notes=export)
        self.assertEqual(saved.read_bytes(), before)
        self.assertEqual((take / saved.name).read_bytes(), before)
        self.run_cli(take)
        other = self.home / "Past Episode/qa/step10-retrospective.md"
        other.parent.mkdir(parents=True)
        other.write_text("# Older production\n")
        self.run_cli(other, "--preserve")
        supplement = self.library / "Past Episode/qa/step10-retrospective.lessons.json"
        partial = dict(sample(), coverage="partial", mistakes=[dict(export[0], detected_step=11)])
        supplement.write_text(json.dumps(dict(sha256=hashlib.sha256(other.read_bytes()).hexdigest(),
                                               performance=partial)))
        self.run_cli(other, "--preserve")
        graph = json.loads((output / "graph.json").read_bytes())
        self.assertEqual(json.loads(before)["performance"]["retention_scorecard"], card)
        self.assertIn(card, [n.get("performance", {}).get("retention_scorecard") for n in graph["nodes"]])
        audio = next(n for n in graph["nodes"] if n.get("code") == "AUDIO_PEAK")
        self.assertEqual(audio["affected_videos"], 2)
        self.assertIn("AUDIO_PEAK", report.read_text())
        previous = report.read_bytes()
        report.unlink()
        self.run_cli(take, "--preserve")
        self.assertEqual(report.read_bytes(), previous)

    def test_legacy_review_can_add_current_export_findings(self):
        from test_review_metrics import issue, sample
        project, take, manifest, notes = self.full_cut()
        reports = {name: hashlib.sha256((take / f"{name}_diagnostic.json").read_bytes()).hexdigest()
                   for name in ("prepreview", "review")}
        legacy = json.dumps(dict(notes, performance=sample(), reports=reports)).encode()
        (take / "production_review.json").write_bytes(legacy)
        self.run_cli(take, "--preserve")
        saved = self.library / project.name / "04_blender/qa/take-02/production_review.json"
        supplement = saved.with_suffix(".lessons.json")
        prior = dict(issue("OLD_AUDIO"), detected_step=11)
        supplement.write_text(json.dumps(dict(sha256=hashlib.sha256(legacy).hexdigest(), post_export=[prior])))
        self.run_cli(take, "--preserve")
        self.run_cli(take, "--preserve", "--post-export", success=False,
                     notes=[prior, dict(issue("NEW_AUDIO"), detected_step=11)])
        self.run_cli(take, "--preserve", "--post-export", success=False,
                     notes=[dict(prior, detected_step=13)])
        findings = [prior, dict(issue("NEW_AUDIO"), detected_step=13)]
        self.run_cli(take, "--preserve", "--post-export", notes=findings)
        self.assertEqual(saved.read_bytes(), legacy)
        self.assertEqual(json.loads(supplement.read_bytes())["post_export"], findings)

    def test_graph_failure_keeps_review_and_previous_graph(self):
        project, take, manifest, notes = self.full_cut()
        self.run_cli(take, "--record", "--manifest", manifest, notes=notes)
        graph = self.library / "graphify-out/graph.json"
        prior = graph.read_bytes()
        copy = self.library / project.name / "04_blender/qa/take-02/production_review.json"
        extra = copy.with_suffix(".lessons.json")
        extra.write_text('{"sha256": "wrong", "items": []}')
        failed = self.run_cli(take, "--preserve", success=False)
        self.assertIn("review_graph.py update", failed.stderr)
        self.assertEqual(copy.read_bytes(), (take / copy.name).read_bytes())
        self.assertEqual(graph.read_bytes(), prior)
        extra.unlink()
        graph.unlink()
        self.run_cli(take, "--preserve")
        self.assertEqual(len(json.loads(graph.read_bytes())["nodes"]), 2)

    def test_invalid_lessons_stop_before_recording(self):
        _, take, manifest, notes = self.full_cut()
        notes["lessons"] = [" "]
        self.run_cli(take, "--record", "--manifest", manifest, notes=notes, success=False)
        self.assertFalse((take / "production_review.json").exists())

    def test_query_recovers_pending_update(self):
        _, take, manifest, notes = self.full_cut()
        self.run_cli(take, "--record", "--manifest", manifest, notes=notes)
        note = self.home / "Another Episode/qa/retrospective.md"
        note.parent.mkdir(parents=True)
        note.write_text("## Lessons\n- Parachute descent — show the landing zone.\n")
        failed = subprocess.run([sys.executable, "-B", str(SCRIPT), note, "--preserve"],
                                env={**os.environ, "HOME": str(self.home), "PATH": ""},
                                capture_output=True, text=True, timeout=10)
        self.assertNotEqual(failed.returncode, 0)
        pending = self.library / "graphify-out/.reviews_pending"
        self.assertTrue(pending.exists())
        result = subprocess.run([sys.executable, "-B", str(SCRIPT.with_name("review_graph.py")), "query", "parachute"],
                                env={**os.environ, "HOME": str(self.home)}, text=True,
                                capture_output=True, timeout=20, check=True)
        self.assertIn("landing zone", result.stdout)
        self.assertFalse(pending.exists())

    def test_incomplete_save_does_not_publish_review(self):
        project, take, manifest, notes = self.full_cut()
        stored = self.library / project.name / "04_blender/qa"
        (stored / "production-review.md").mkdir(parents=True)
        self.run_cli(take, "--record", "--manifest", manifest, notes=notes, success=False)
        self.assertTrue((take / "production_review.json").exists())
        self.assertFalse((stored / take.name / "production_review.json").exists())

    def test_full_cut_and_refresh(self):
        project, take, manifest, notes = self.full_cut()
        log = take.parent / "production-review.md"
        self.run_cli(take, "--record", "--manifest", manifest, notes=notes)
        stored = self.library / project.name / "04_blender/qa"
        copy = stored / take.name / "production_review.json"
        record = take / copy.name
        self.assertEqual(record.read_bytes(), copy.read_bytes())
        self.assertFalse(record.samefile(copy))
        self.run_cli(take)
        log.write_bytes(b"updated after export")
        prior = stored / ".previous" / hashlib.sha256(b"initial").hexdigest() / log.name
        prior.parent.mkdir(parents=True)
        prior.write_bytes(b"damaged")
        self.run_cli(take, "--preserve", success=False)
        self.assertEqual((stored / log.name).read_bytes(), b"initial")
        prior.unlink()
        self.run_cli(take, "--preserve")
        self.assertEqual(prior.read_bytes(), b"initial")
        self.run_cli(take, "--preserve")
        self.assertEqual((stored / log.name).read_bytes(), log.read_bytes())
        self.assertEqual(len(list(stored.rglob(copy.name))), 1)
        original = copy.read_bytes()
        record.write_text(json.dumps({**json.loads(original), "reason": "different"}))
        self.run_cli(take, "--preserve", success=False)
        self.assertEqual(copy.read_bytes(), original)
        record.write_bytes(original)
        (take / "review_evidence.json").write_bytes(b"changed")
        self.run_cli(take, "--preserve", success=False)
        project.rename(self.home / "archived")
        self.assertEqual(copy.read_bytes(), original)

    def test_retry_after_storage_failure(self):
        project, take, manifest, notes = self.full_cut()
        self.library.parent.mkdir(parents=True)
        self.library.touch()
        failed = self.run_cli(take, "--record", "--manifest", manifest, notes=notes, success=False)
        self.assertIn("--preserve", failed.stderr)
        self.library.unlink()
        self.run_cli(take, "--preserve")
        self.assertTrue((self.library / project.name / "04_blender/qa/take-02/production_review.json").is_file())

    def test_three_cut_uses_its_finish_review(self):
        take = self.home / "Lava/04_three/qa/step11"
        _, save = write_case(take)
        save(shots={})
        notes = dict(execution="Setup", audit="Checked", outcome="no_change", reason="Sound", lessons=["Sparks loop."])
        self.assertIn("S01", self.run_cli(take, "--record", notes=notes, success=False).stderr)
        self.assertFalse((take / "production_review.json").exists())
        save()
        self.run_cli(take, "--record", notes=notes)
        stored = self.library / "Lava/04_three/qa/step11"
        self.assertEqual({p.name for p in stored.iterdir()}, {"production_review.json", "finish_review.json"})
        graph = json.loads((self.library / "graphify-out/graph.json").read_bytes())
        self.assertEqual([n["project"] for n in graph["nodes"] if n.get("kind") == "review"], ["Lava"])
        save(shots=dict(S01="Changed later.", S02="Changed later."))
        self.assertIn("stale", self.run_cli(take, success=False).stderr)

    def test_historical(self):
        for name, step in (("Older Project", 10), ("Another Project", 12)):
            qa = self.home / name / "qa"
            qa.mkdir(parents=True)
            history = qa / f"step{step}-retrospective.md"
            history.write_text(name)
            self.run_cli(history, "--preserve")
            self.assertEqual((self.library / name / "qa" / history.name).read_text(), name)
        self.assertFalse(list(self.library.rglob("production_review.json")))
        graph = json.loads((self.library / "graphify-out/graph.json").read_bytes())
        self.assertEqual(sum(n.get("kind") == "historical" for n in graph["nodes"]), 2)


if __name__ == "__main__":
    unittest.main()

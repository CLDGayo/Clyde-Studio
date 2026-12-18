"""Run with python3 -B tests/test_improvement_report.py."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from improvement_report import render_report


def issue(code, severity="minor"):
    return {"code": code, "severity": severity, "prevention": "Check the camera before rendering."}


def video(day, **metrics):
    title = f"Cut {day}"
    performance = dict(coverage="complete", completed_at=f"2026-01-{day:02d}T12:00:00+00:00",
                       comparison_group="Portrait", skill_version="A", mistakes=[],
                       first_pass=True, repair_attempts=0, major_story_defects=0,
                       production_seconds=60, tokens=1200)
    performance.update(metrics)
    return dict(project=title, source_file=f"{title}/qa/take/production_review.json",
                kind="review", counted=True, performance=performance)


class ReportTests(unittest.TestCase):
    def test_earlier_export_is_still_a_confirmed_incident(self):
        earlier = dict(video(1), counted=False, post_export=[issue("AAC_PEAK")],
                       post_export_source="Cut 1/first/production_review.lessons.json")
        latest = video(1)
        other = dict(video(2), post_export=[issue("AAC_PEAK")])
        text = render_report({"nodes": [earlier, latest, other]})
        self.assertIn("| `AAC_PEAK` | 2 |", text)
        self.assertIn("Cut%201/first/production_review.lessons.json", text)
        self.assertIn("| Recurring mistake classes per video | 0 | 2/2 |", text)

    def test_partial_and_export_observations_are_evidence_only(self):
        first = video(1, coverage="partial", completed_at=None, mistakes=[issue("WOBBLE"), issue("ONCE")])
        first.update(kind="historical", performance_source="A #1/qa/note (1).json",
                     post_export=[issue("WOBBLE", "blocker")], post_export_source="A #1/qa/export.json")
        second = video(2, coverage="partial", completed_at=None, mistakes=[issue("WOBBLE", "major")])
        second["performance_source"] = "Later/qa/review.lessons.json"
        ignored = dict(first, project="Retake", counted=False)
        result = render_report({"nodes": [first, second, ignored, {"kind": "lesson"}]})
        self.assertIn("2 partial", result)
        self.assertIn("| `WOBBLE` | 2 | Blocker |", result)
        self.assertIn("../A%20%231/qa/export.json", result)
        self.assertIn("../Later/qa/review.lessons.json", result)
        self.assertNotIn("ONCE", result)
        self.assertIn("Baseline only", result)
        self.assertNotIn("Improved", result)

    def test_latest_twenty_distinct_cuts_and_six_metrics(self):
        nodes = [video(1, skill_version="old", repair_attempts=999)]
        for i in range(20):
            regular = [issue("MOVEMENT")] * 2 if i < 15 else []
            if i == 0:
                regular.append(issue("ONCE"))
            cut = video(i + 2, mistakes=regular, first_pass=i % 10 < (5 if i < 10 else 8),
                        repair_attempts=2 if i < 10 else 1, production_seconds=80 if i < 10 else 120,
                        tokens=1000 if i != 19 else None, major_story_defects=int(i >= 10),
                        skill_version="A" if i < 10 else "B")
            if i < 10:
                cut["post_export"] = [issue("MUX")]
            nodes.append(cut)
        nodes.append(dict(video(22, tokens=5000), counted=False))
        result = render_report({"nodes": nodes[::-1]})
        self.assertIn("2026-01-02", result)
        self.assertNotIn("2026-01-01", result)
        self.assertIn("| Recurring mistake classes per video | 1 | 0.5 | Improved 50% |", result)
        self.assertIn("| Repair attempts per video | 2 | 1 | Improved 50% |", result)
        self.assertIn("| First-pass success | 50% | 80% | Improved 30 pp |", result)
        self.assertIn("| Production seconds per video | 80 | 120 | Worse 50% |", result)
        self.assertIn("| Tokens per video | 1,000 | Unavailable (9/10) | — |", result)
        self.assertIn("| Major story defects per video | 0 | 1 | Worse (from zero) |", result)
        self.assertIn("Kreelux A", result)
        self.assertIn("Kreelux B", result)
        self.assertIn("| `MUX` | 10 |", result)

    def test_no_mixing_profiles_or_partial_records(self):
        nodes = [video(i + 1, comparison_group="A" if i < 19 else "B") for i in range(21)]
        nodes.append(video(22, coverage="partial", comparison_group="A"))
        result = render_report({"nodes": nodes})
        self.assertIn("Baseline only", result)
        self.assertIn("19/20", result)
        self.assertNotIn("| Earlier 10 | Latest 10 |", result)

    def test_current_group_baseline_preserves_unknowns(self):
        nodes = [video(1, first_pass=False, tokens=None, mistakes=[issue("GRIP")]),
                 video(2, production_seconds=80, mistakes=[issue("GRIP")])]
        result = render_report({"nodes": nodes})
        self.assertIn("| First-pass success | 50% | 2/2 |", result)
        self.assertIn("| Production seconds per video | 70 | 2/2 |", result)
        self.assertIn("| Recurring mistake classes per video | 1 | 2/2 |", result)
        self.assertIn("| Tokens per video | Unavailable | 1/2 |", result)
        self.assertNotIn("Improved", result)

    def test_timezone_order_and_zero_baseline(self):
        nodes = [video(i + 1, first_pass=False) for i in range(20)]
        nodes[9]["performance"].update(completed_at="2026-01-10T23:00:00-09:00", first_pass=True)
        nodes[10]["performance"].update(completed_at="2026-01-11T00:00:00+09:00")
        result = render_report({"nodes": nodes})
        self.assertIn("| First-pass success | 0% | 10% | Improved 10 pp |", result)
        self.assertIn("| Repair attempts per video | 0 | 0 | Unchanged |", result)

    def test_empty_and_unmeasured(self):
        for nodes in ([], [{"kind": "review", "counted": True, "project": "Unknown"}]):
            result = render_report({"nodes": nodes})
            self.assertIn("Baseline only", result)
            self.assertNotIn("Improved", result)


if __name__ == "__main__":
    unittest.main()

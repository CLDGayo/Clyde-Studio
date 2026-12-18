"""Run from the skill folder with python3 -B tests/test_review_metrics.py."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from review_metrics import add_mistakes, skill_version, validate_mistakes, validate_performance


def issue(code="CAMERA_MARKER_OVERRIDE"):
    return dict(code=code, severity="major", cause="Marker reset", introduced_step=7, detected_step=9,
                repair_attempts=1, prevention="Check the active render camera.", evidence="qa/review_log.md L20")


def sample(day=1):
    return dict(coverage="complete", completed_at=f"2026-11-{day:02}T11:00:00+09:00",
                skill_version="v2", comparison_group="reference-24-90s", mistakes=[issue()],
                evidence="qa/review_log.md L20–24", first_pass=False, repair_attempts=1,
                production_seconds=1400.0, tokens=None, major_story_defects=1)


class ReviewMetrics(unittest.TestCase):
    def test_numbered_steps_and_legacy_cutoffs(self):
        for step in (10, 11):
            data = dict(sample(), mistakes=[dict(issue(), detected_step=step)])
            validate_performance(data)
            with self.assertRaises(ValueError):
                validate_performance(data, workflow_steps=13)
        with self.assertRaises(ValueError):
            validate_performance(dict(sample(), mistakes=[dict(issue(), detected_step=12)]))
        validate_mistakes([dict(issue(), detected_step=13)], export=True)
        with self.assertRaises(ValueError):
            validate_mistakes([dict(issue(), detected_step=11)], export=True)
        validate_mistakes([dict(issue(), detected_step=15)])
        with self.assertRaises(ValueError):
            validate_mistakes([dict(issue(), detected_step=16)])

    def test_coverage(self):
        validate_performance(sample())
        validate_performance(dict(sample(), mistakes=[], first_pass=True, repair_attempts=0,
                                  major_story_defects=0, production_seconds=None))
        for key, value in (("first_pass", 1), ("production_seconds", float("nan")), ("tokens", -1),
                           ("repair_attempts", 1.5), ("comparison_group", ""), ("completed_at", "2026-01-01"),
                           ("completed_at", "2026-11-01T11:00:00+0900"), ("first_pass", True),
                           ("skill_version", None), ("mistakes", [issue(), issue()]), ("mistakes", [issue(" ")]),
                           ("mistakes", [dict(issue(), severity="minor-ish")]),
                           ("mistakes", [dict(issue(), detected_step=6)])):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_performance({**sample(), key: value})
        with self.assertRaises(ValueError):
            validate_performance(sample(), historical=True)
        validate_performance(dict(sample(), coverage="partial", skill_version=None, completed_at=None,
                                  comparison_group=None), historical=True)
        self.assertEqual(skill_version(), skill_version())

    def test_code_once_per_video(self):
        def review(name, take, day):
            return dict(id=f"{name}_{take}", project=name, source_file=f"{name}/qa/{take}/production_review.json",
                        kind="review", performance=sample(day))
        old = review("A", "take-11", 1)
        old["performance"]["mistakes"].append(issue("OLD_TAKE_ONLY"))
        recent, other = review("A", "take-2", 2), review("B", "take", 3)
        recent["post_export"] = [dict(issue(), detected_step=13), dict(issue("AUDIO_PEAK"), detected_step=13)]
        old["post_export"] = [dict(issue("PRIOR_EXPORT"), detected_step=11)]
        other["post_export"] = [dict(issue("PRIOR_EXPORT"), detected_step=13)]
        nodes = [other, recent, old, dict(id="legacy", kind="review", source_file="legacy/qa/take/r.json")]
        backup = deepcopy(nodes)
        edges = []
        add_mistakes(nodes, edges)
        self.assertFalse(old["counted"])
        self.assertTrue(recent["counted"])
        counts = {n["code"]: n["affected_videos"] for n in nodes if n["kind"] == "mistake"}
        self.assertEqual(counts, {"CAMERA_MARKER_OVERRIDE": 2, "AUDIO_PEAK": 1, "OLD_TAKE_ONLY": 1, "PRIOR_EXPORT": 2})
        self.assertEqual(sum(e["counted"] for e in edges), 6)
        self.assertEqual(backup[1]["performance"], recent["performance"])


if __name__ == "__main__":
    unittest.main()

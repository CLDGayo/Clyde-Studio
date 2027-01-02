"""Run from the skill folder with python3 -B tests/test_retention_score.py."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from retention_score import pace, score
from targets import judge

SCRIPT = {
    "hook": 10,
    "world": 6,
    "storytelling": 9,
    "curiosity": 8,
    "character": 7,
    "emotion": 8,
    "progression": 8,
    "payoff": 9,
    "ending": 5,
    "originality": 4,
}
CUT_ONLY = {"visual": 6, "camera": 5, "animation": 6, "narration": 5, "audio": 4}
WEIGHTS = {**SCRIPT, **CUT_ONLY}
PASS = dict.fromkeys(WEIGHTS, "pass")


class RetentionScore(unittest.TestCase):
    def test_partial_is_never_scaled_to_100(self):
        for stage, rows, earned, possible in [
            ("script", dict.fromkeys(SCRIPT, "pass"), 74, 74),
            ("script", {"hook": "pass", "storytelling": "warning", "audio": None}, 14.5, 19),
            ("cut", dict(PASS, audio=None), 96, 96),
            ("cut", {"ending": "fail"}, 0, 5),
        ]:
            with self.subTest(stage=stage, possible=possible):
                result = score(stage, "draft", rows)
                self.assertEqual((result["earned"], result["possible"]), (earned, possible))
                self.assertIsNone(result["total"])
                self.assertEqual(result["verdict"], "partial")

    def test_weights_and_failure_overrides(self):
        for key, points in WEIGHTS.items():
            with self.subTest(key=key):
                warn = score("cut", "demo", dict(PASS, **{key: "warning"}))
                self.assertEqual(warn["total"], 100 - points / 2)
                fail = score("cut", "demo", dict(PASS, **{key: "fail"}))
                self.assertEqual(fail["total"], 100 - points)
                critical = key in {"storytelling", "ending", "originality"}
                self.assertEqual(fail["verdict"], "fail" if critical else "warning")

    def test_boundaries(self):
        for warnings, total, verdict in [
            ("", 100, "pass"),
            ("hook world curiosity visual", 85, "pass"),
            ("hook world curiosity character", 84.5, "warning"),
            ("hook world storytelling curiosity character emotion progression originality", 70, "warning"),
            ("hook world storytelling curiosity character emotion progression ending", 69.5, "fail"),
        ]:
            with self.subTest(total=total):
                rows = {**PASS, **dict.fromkeys(warnings.split(), "warning")}
                result = score("cut", "demo", rows)
                self.assertEqual((result["total"], result["verdict"]), (total, verdict))

    def test_invalid_inputs(self):
        for args in [
            ("other", "demo", PASS),
            ("cut", "", PASS),
            ("cut", "demo", {"views": "pass"}),
            ("cut", "demo", {"hook": "unknown"}),
            ("cut", "demo", {"hook": True}),
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                score(*args)
        for key in CUT_ONLY:
            with self.subTest(key=key), self.assertRaises(ValueError):
                score("script", "draft", {key: "pass"})

    def test_cli(self):
        rows = dict(PASS, narration="warning")
        run = subprocess.run(
            [sys.executable, "-B", str(SCRIPTS / "retention_score.py"), "cut", "--revision", "demo"],
            text=True,
            input=json.dumps(rows),
            capture_output=True,
            check=True,
        )
        result = json.loads(run.stdout)
        self.assertEqual(result, score("cut", "demo", rows))
        self.assertEqual((result["stage"], result["revision"], result["ratings"]), ("cut", "demo", rows))

    def test_counted_rows(self):
        def grade(stage, rows, *more):
            return subprocess.run(
                [sys.executable, "-B", str(SCRIPTS / "retention_score.py"), stage, "--revision", "demo", *more],
                text=True,
                input=json.dumps(rows),
                capture_output=True,
                check=False,
            )

        with TemporaryDirectory() as root:
            path = Path(root) / "counts.json"
            for places, verdict in ((8, "pass"), (7, "warning")):
                values = {"seen": 94, "places": places, "actions": 13.8, "talk": 11, "light-kinds": 3}
                rows = [judge(check, value) for check, value in values.items()]
                path.write_text(json.dumps({"tool": "kreelux.plan_counts", "counts": rows}))
                run = grade("cut", PASS, "--counts", str(path))
                result = json.loads(run.stdout)
                self.assertEqual((result["verdict"], result["total"], run.stderr), (verdict, 100, ""))
                self.assertEqual(result["counted"], rows[:4])
            failed = grade("cut", dict(PASS, ending="fail"), "--counts", str(path))
            self.assertEqual(json.loads(failed.stdout)["verdict"], "fail")
            for wrong in ({"tool": "kreelux.plan_counts", "counts": rows[1:]}, [{"word": "a"}],
                          {"tool": "kreelux.plan_counts", "counts": [{"what": "places"}]}):
                path.write_text(json.dumps(wrong))
                refused = grade("cut", PASS, "--counts", str(path))
                self.assertEqual(refused.returncode, 2)
                self.assertIn("doesn't hold the numbers of plan_counts.py", refused.stderr)
        ratings = {"hook": "pass"}
        plain = grade("script", ratings)
        self.assertEqual(json.loads(plain.stdout), score("script", "demo", ratings))
        self.assertIn("--counts", plain.stderr)
        self.assertEqual(grade("cut", PASS).stderr, "")

    def test_duplicate_rating_is_rejected(self):
        run = subprocess.run(
            [sys.executable, "-B", str(SCRIPTS / "retention_score.py"), "cut", "--revision", "demo"],
            text=True,
            input='{"hook":"pass","hook":"fail"}',
            capture_output=True,
            check=False,
        )
        self.assertNotEqual(run.returncode, 0)


class Timing(unittest.TestCase):
    def test_receipt_duration_at_one_sample_limit(self):
        with TemporaryDirectory() as root:
            words = Path(root) / "words.json"
            for runtime, endpoint in [("500001/4000", 125.0003125), ("13758/125", 110.0640625)]:
                words.write_text(json.dumps([{"word": "last", "start": endpoint - 0.1, "end": endpoint}]))
                run = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        str(SCRIPTS / "retention_score.py"),
                        "pace",
                        str(words),
                        "--seconds",
                        runtime,
                    ],
                    text=True,
                    capture_output=True,
                    check=True,
                )
                self.assertLess(json.loads(run.stdout)["seconds"], endpoint)

    def test_resampling_allows_only_the_final_sample_and_preserves_duration(self):
        words = [{"word": "last", "start": 0.95, "end": 1.0000625}]
        result = pace(words, 1)
        self.assertEqual(result["seconds"], 1)
        self.assertEqual(result["wpm_by_runtime_pct"]["90-100"], 600)
        for key, value in [("end", 1.000125), ("start", 1)]:
            with self.assertRaises(ValueError):
                pace([{**words[0], key: value}], 1)

    def test_onsets_at_band_edges_and_holds(self):
        words = [{"word": "Test", "start": t, "end": t + 0.3} for t in (0, 1, 10, 35, 70, 90)]
        result = pace(words, 100, [12, 25, 40, 52, 64, 76, 87], 60, 81)
        self.assertEqual(list(result["wpm_by_runtime_pct"].values()), [12, 2.4, 1.7, 3, 6])
        self.assertEqual(result["longest_gap_s"], 15)
        self.assertEqual(result["review_intervals_s"], [[12, 25], [25, 40], [87, 100]])
        self.assertEqual(result["turn_to_climax_pct"], 21)
        self.assertEqual(pace(words, 150, turn=90, climax=120)["turn_to_climax_pct"], 20)
        self.assertNotIn("longest_gap_s", pace(words, 150))
        self.assertNotIn("turn_to_climax_s", pace(words, 150))

    def test_no_misaligned_or_invented_cues(self):
        words = [{"word": "Test", "start": 0, "end": 1}]
        for args in [
            (words, 0),
            ([], 1),
            (words * 2, 2),
            (words, 0.5),
            (words, 3, [2, 1]),
            (words, 3, [4]),
            (words, 3, [float("nan")]),
            (words, 3, None, 1),
            (words, 3, None, 2, 1),
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                pace(*args)


if __name__ == "__main__":
    unittest.main()

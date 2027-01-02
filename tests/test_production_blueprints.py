"""Regression coverage for the post-Step-3 blueprint approval gate."""

import json
import shutil
import subprocess
import sys
import unittest
import wave
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from production_blueprints import PLAN_NAMES, approve_blueprints, inspect_blueprints, verify_approval
from targets import LIMITS


REQUIRED_PLANS = {
    4: "04_project_setup_plan.md",
    5: "05_characters_cast_plan.md",
    6: "06_location_world_plan.md",
    7: "07_lighting_camera_fx_plan.md",
    8: "08_animation_continuity_plan.md",
}

PLAN = """# Episode plan

## What TO DO

- At frames 1–3, bind the hall anchor to the narrator’s opening line.

## What NOT TO DO

- Keep the adjacent resident visible through the camera cut.
"""

SAMPLE_RATE = 48000
SAMPLE_COUNT = 4801


class ProductionBlueprintTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix="kreelux-blueprint-test-")
        self.addCleanup(directory.cleanup)
        root = Path(directory.name).resolve()
        self.plans = root / "03_plans"
        self.plans.mkdir()
        self.story = root / "01_formula/beat-table.md"
        self.story.parent.mkdir()
        self.story.write_text("Rules: old\n")
        self.receipt = self.plans / "blueprint_approval.json"
        self.script = root / "spoken script.txt"
        self.script.write_text("Élodie’s plan works.\n", encoding="utf-8")
        self.narration = root / "approved take.wav"
        self.write_audio(self.narration, SAMPLE_COUNT)
        self.words = root / "word timings.json"
        self.alignment = [
            {"word": "Élodie’s", "start": 0, "end": 0.02},
            {"word": "plan", "start": 0.03, "end": 0.06},
            {"word": "works", "start": 0.07, "end": 0.09},
        ]
        self.write_words()
        for name in REQUIRED_PLANS.values():
            (self.plans / name).write_text(PLAN, encoding="utf-8")

    @staticmethod
    def write_audio(path, frames, value=b"\x01\x00"):
        with wave.open(str(path), "wb") as stream:
            stream.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
            stream.writeframes(value * frames)

    def write_words(self):
        self.words.write_text(json.dumps(self.alignment, ensure_ascii=False), encoding="utf-8")

    def approve(self, fps=24):
        inputs = (self.plans, self.script, self.narration, self.words)
        reviewed = inspect_blueprints(*inputs, fps=fps)
        return approve_blueprints(*inputs, fps=fps, reviewed_digest=reviewed["reviewed_digest"])

    def cli(self, command, *extra):
        if command == "verify":
            args = ("--receipt", self.receipt)
        else:
            args = ("--plans-dir", self.plans, "--script", self.script, "--audio", self.narration,
                    "--words", self.words, "--fps", "24")
        return subprocess.run([sys.executable, str(SCRIPTS / "production_blueprints.py"), command,
                               *map(str, args), *extra], capture_output=True, text=True, timeout=20)

    def test_whole_story_plan_must_match_the_script_and_stays_bound(self):
        page = self.plans / "Whole story plan.md"
        self.assertNotIn("story_plan", inspect_blueprints(self.plans, self.script, self.narration, self.words))
        page.write_text("## 1. Hall\n\n- **Words:** Élodie’s plan\n- **Camera:** still\n\n## 2. Door\n\n- **Words:** fails.\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "word 3"):
            self.approve()
        page.write_text("## 1. Hall\n\n- **Words:** Élodie’s plan\n- **Camera:** still\n\n## 2. Door\n\n- **Words:** works.\n", encoding="utf-8")
        self.approve()
        self.assertIn("story_plan", verify_approval(self.receipt))
        page.write_text(page.read_text(encoding="utf-8").replace("still", "moving"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "whole story plan"):
            verify_approval(self.receipt)
        page.unlink()
        with self.assertRaisesRegex(ValueError, "whole story plan"):
            verify_approval(self.receipt)

    def test_validate_is_read_only_and_cli_requires_explicit_approval_source(self):
        self.assertEqual(PLAN_NAMES, REQUIRED_PLANS)
        validated = self.cli("validate")
        self.assertEqual(validated.returncode, 0, validated.stderr)
        review = json.loads(validated.stdout)
        self.assertEqual(set(review["plans"]), set(REQUIRED_PLANS.values()))
        digest_arg = ("--reviewed-digest", review["reviewed_digest"])
        self.assertFalse(self.receipt.exists())
        self.assertNotEqual(self.cli("verify").returncode, 0)
        for arguments in [(), ("--approved-by", "assistant")]:
            with self.subTest(arguments=arguments):
                result = self.cli("approve", *digest_arg, *arguments)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn("--approved-by", result.stderr)
                self.assertFalse(self.receipt.exists())
        missing_digest = self.cli("approve", "--approved-by", "user")
        self.assertNotEqual(missing_digest.returncode, 0, missing_digest.stdout)
        self.assertIn("--reviewed-digest", missing_digest.stderr)
        self.assertFalse(self.receipt.exists())
        approved = self.cli("approve", "--approved-by", "user", *digest_arg)
        self.assertEqual(approved.returncode, 0, approved.stderr)
        verified = self.cli("verify")
        self.assertEqual(verified.returncode, 0, verified.stderr)
        self.assertEqual(json.loads(verified.stdout)["approved_by"], "user")

    def test_goal_review_is_saved_separately_and_bound_to_the_reviewed_bundle(self):
        digest = json.loads(self.cli("validate").stdout)["reviewed_digest"]
        review = dict(goal="episode-4-through-step-13", reviewer="Codex",
                      reason="Five plans agree with the timed narration.", reviewed_digest=digest)
        evidence = self.plans / "review.json"
        evidence.write_text(json.dumps(review))
        args = ("--reviewed-digest", digest, "--approved-by")
        self.assertNotEqual(self.cli("approve", *args, "goal").returncode, 0)
        self.assertNotEqual(self.cli("approve", *args, "user", "--goal-review", evidence).returncode, 0)
        self.assertFalse(self.receipt.exists())
        approved = self.cli("approve", *args, "goal", "--goal-review", evidence)
        self.assertEqual(approved.returncode, 0, approved.stderr)
        evidence.unlink()
        saved = verify_approval(self.receipt)
        self.assertEqual(saved["approved_by"], "goal")
        self.assertEqual(saved["goal_review"], review)
        for changes in ({"approved_by": "user"}, {"goal_review": None},
                        {"goal_review": {**review, "reviewed_digest": "0" * 64}}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.receipt.write_text(json.dumps({**saved, **changes}))
                verify_approval(self.receipt)
        self.receipt.write_text(json.dumps(saved))
        (self.plans / REQUIRED_PLANS[7]).write_text(PLAN + "\nCamera switch.\n")
        with self.assertRaisesRegex(ValueError, "Stale blueprint approval"):
            verify_approval(self.receipt)

    def test_invalid_goal_review_preserves_existing_user_receipt(self):
        self.approve()
        previous = self.receipt.read_bytes()
        digest = json.loads(previous)["reviewed_digest"]
        valid = dict(goal="part-1", reviewer="Codex", reason="Coverage checked.", reviewed_digest=digest)
        for changes in ({"goal": " "}, {"reviewer": "User"}, {"reviewer": "human reviewer"},
                        {"reason": 2}, {"reason": ""}, {"reserved": True}, {"user": "approved"},
                        {"reviewed_digest": "0" * 64}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                approve_blueprints(self.plans, self.script, self.narration, self.words,
                                   reviewed_digest=digest, approved_by="goal", goal_review={**valid, **changes})
        self.assertEqual(previous, self.receipt.read_bytes())

    def test_requires_all_five_named_plans(self):
        missing = self.plans / REQUIRED_PLANS[8]
        missing.rename(self.plans / "08_animation_plan.md")
        with self.assertRaisesRegex(ValueError, REQUIRED_PLANS[8]):
            self.approve()
        self.assertFalse(self.receipt.exists())

    def continuity(self, extra=()):
        return subprocess.run([
            sys.executable, str(SCRIPTS / "validate_continuity.py"),
            "--plans-dir", str(self.plans), "--script", str(self.script),
            "--audio", str(self.narration), "--words", str(self.words), "--fps", "24", *extra,
        ], capture_output=True, text=True, timeout=20)

    def write_continuity(self, first=1):
        roles = {4: "Scene Block | Frames | Cast IDs | Prop IDs",
                 5: "Scene Block | Character ID", 6: "Scene Block | Prop ID",
                 7: "Shot | Frames | Scene Block | Cue IDs",
                 8: "Shot | Frames | Scene Block | Cue IDs | Cast IDs | Prop IDs"}
        shots = [f"S1 | {first}-{first+1} | hall | A,B", f"S2 | {first+2}-{first+2} | hall | -"]
        rows = {4: [f"hall | {first}-{first+2} | clyde | key"],
                5: ["hall | clyde"], 6: ["hall | key"], 7: shots,
                8: [shots[0].replace("A,B", "B,A") + " | clyde | key", shots[1] + " | - | -"]}
        for step, header in roles.items():
            divider = " --- |" * (header.count("|") + 2)
            table = f"| {header} | Detail |\n|{divider}\n"
            table += "".join(f"| {row} | Action |\n" for row in rows[step])
            plan = PLAN.replace("## What NOT", table + "\n## What NOT")
            (self.plans / PLAN_NAMES[step]).write_text(plan, encoding="utf-8")

    def test_continuity_review_binds_existing_approval_and_custom_start(self):
        self.write_continuity(first=10)
        self.assertNotEqual(self.continuity().returncode, 0)
        checked = self.continuity(["--first-frame", "10"])
        self.assertEqual(checked.returncode, 0, checked.stderr)
        self.assertFalse(self.receipt.exists())
        digest = json.loads(checked.stdout)["reviewed_digest"]
        self.approve()
        self.assertEqual(verify_approval(self.receipt)["reviewed_digest"], digest)

    def test_empty_location_still_needs_a_plan_and_cast_and_props_are_distinct(self):
        self.write_continuity()

        def revise(step, old, new):
            path = self.plans / PLAN_NAMES[step]
            text = path.read_text(encoding="utf-8")
            self.assertIn(old, text)
            path.write_text(text.replace(old, new), encoding="utf-8")

        revise(4, "| hall | 1-3", "| yard | 3-3 | - | - | Outside |\n| hall | 1-2")
        revise(5, "| hall | clyde", "| yard | - | Empty |\n| hall | clyde")
        for step in (7, 8):
            revise(step, "| S2 | 3-3 | hall", "| S2 | 3-3 | yard")
        self.assertNotEqual(self.continuity().returncode, 0)
        revise(6, "| hall | key", "| yard | - | Outside |\n| hall | key")
        result = self.continuity()
        self.assertEqual(result.returncode, 0, result.stderr)
        for step in (4, 6, 8):
            revise(step, "| key |", "| clyde |")
        self.assertNotEqual(self.continuity().returncode, 0)

    def test_continuity_rejects_drift_before_approval(self):
        self.write_continuity()
        passed = self.continuity()
        self.assertEqual(passed.returncode, 0, passed.stderr)
        for step, old, new in [
            (4, "1-3", "1-2"), (5, "clyde", "guest"), (6, "key", "ring"),
            (6, "hall | key", "gym | key"), (7, "S2", "S1"), (7, "A,B", "B"),
            (7, "3-3", "2-3"), (8, "S2", "S3"), (8, "1-2", "1-1"),
            (8, "hall", "gym"), (8, "clyde", "guest"), (8, "key", "ring"),
        ]:
            with self.subTest(step=step, replacement=new):
                path = self.plans / PLAN_NAMES[step]
                original = path.read_text(encoding="utf-8")
                try:
                    path.write_text(original.replace(old, new), encoding="utf-8")
                    result = self.continuity()
                    self.assertNotEqual(result.returncode, 0, result.stdout)
                    self.assertNotIn("Traceback", result.stderr)
                finally:
                    path.write_text(original, encoding="utf-8")
        self.assertFalse(self.receipt.exists())

    def test_new_video_is_counted_and_a_miss_blocks_without_a_reason(self):
        self.write_continuity()
        old = self.continuity()
        table = "Rules: new\n\n| Exception | Reason |\n| --- | --- |\n" + "".join(
            f"| {check} | Three frames of film |\n" for check in LIMITS)
        self.story.write_text(table)
        passed = self.continuity()
        self.assertEqual((passed.returncode, passed.stdout), (0, old.stdout), passed.stderr)
        self.assertIn("words that are talk", passed.stderr)
        cues = self.story.parents[1] / "02_script/Cue inventory.md"
        cues.parent.mkdir(exist_ok=True)
        cues.write_text("| ID | Words | Seen | Acts |\n| --- | --- | --- | --- |\n| C1 | 0 | 2 | Mia |\n")
        for hero, did in ((), 0), (("--hero", "Mia"), 1):
            self.assertIn(f"actions by the hero: {did} ", self.continuity(hero).stderr)
        cues.unlink()
        self.story.write_text(table.replace("| places |", "| talk |"))
        blocked = self.continuity()
        self.assertEqual((blocked.returncode, blocked.stdout), (1, ""))
        self.assertIn("Blueprint continuity blocked", blocked.stderr)
        self.assertIn("[places]", blocked.stderr)
        self.assertIn("| Place | Starts | Where | Wide and outdoors |", blocked.stderr)

    def test_rejects_non_headings_empty_sections_and_duplicates(self):
        plan = self.plans / REQUIRED_PLANS[7]
        invalid_plans = {
            "fenced heading": PLAN.replace(
                "## What NOT TO DO", "```markdown\n## What NOT TO DO\n```"
            ),
            "commented heading": PLAN.replace(
                "## What NOT TO DO", "<!--\n## What NOT TO DO\n-->"
            ),
            "raw HTML preformatted heading": PLAN.replace(
                "## What NOT TO DO", "<pre>\n## What NOT TO DO\n</pre>"
            ),
            "empty instructions": PLAN.replace(
                "- At frames 1–3, bind the hall anchor to the narrator’s opening line.",
                "<!-- This is a placeholder. -->",
            ),
            "nested prohibitions pretending to be instructions": (
                "## What TO DO\n\n### What NOT TO DO\n\n- Never launch Blender before approval.\n"
            ),
            "table header without implementation rows": (
                "## What TO DO\n\n| Shot | Asset |\n| --- | --- |\n\n"
                "## What NOT TO DO\n\n- Never launch Blender before approval.\n"
            ),
            "duplicated heading": PLAN + "\n## What TO DO\n\n- Run the check.\n",
        }
        for description, content in invalid_plans.items():
            with self.subTest(description=description):
                plan.write_text(content, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, REQUIRED_PLANS[7]):
                    self.approve()
                self.assertFalse(self.receipt.exists())

    def test_exact_wav_duration_rounds_up_and_preserves_approved_fps(self):
        duration = Fraction(SAMPLE_COUNT, SAMPLE_RATE)
        for fps, frame_count in [(24, 3), (30, 4), (29.97, 3)]:
            with self.subTest(fps=fps):
                self.assertEqual(self.approve(fps), self.receipt)
                data = verify_approval(self.receipt, script=self.script, narration=self.narration,
                                       words=self.words, fps=fps, frame_count=frame_count)
                self.assertEqual(Fraction(data["duration_seconds"]), duration)
                self.assertEqual(data["frame_count"], frame_count)
                self.assertEqual(data["fps"], fps)
                with self.assertRaisesRegex(ValueError, "frame count"):
                    verify_approval(self.receipt, frame_count=frame_count - 1)
        with self.assertRaisesRegex(ValueError, "FPS"):
            verify_approval(self.receipt, fps=24)

    def test_detects_each_changed_plan_or_locked_input(self):
        self.approve()
        original_receipt = self.receipt.read_bytes()
        changed_files = [
            (self.plans / REQUIRED_PLANS[5], (PLAN + "\nApproved change pending.\n").encode()),
            (self.script, "Élodie’s plan fails.\n".encode()),
            (self.words, json.dumps([
                {**self.alignment[0], "start": 0.01}, *self.alignment[1:]
            ]).encode()),
        ]
        for path, replacement in changed_files:
            with self.subTest(path=path.name):
                original = path.read_bytes()
                try:
                    path.write_bytes(replacement)
                    with self.assertRaisesRegex(ValueError, "Stale blueprint approval"):
                        verify_approval(self.receipt)
                    self.assertEqual(self.receipt.read_bytes(), original_receipt)
                finally:
                    path.write_bytes(original)
        self.write_audio(self.narration, SAMPLE_COUNT, value=b"\x02\x00")
        with self.assertRaisesRegex(ValueError, "locked narration changed"):
            verify_approval(self.receipt)
        self.assertEqual(self.receipt.read_bytes(), original_receipt)

    def test_rejects_mismatched_supplied_production_input(self):
        self.approve()
        alternate = self.script.with_name("another script.txt")
        alternate.write_text("Other spoken material.\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Production script"):
            verify_approval(self.receipt, script=alternate)

    def test_rejects_corrupt_receipts(self):
        self.approve()
        original = json.loads(self.receipt.read_text(encoding="utf-8"))
        for description, broken in [
            ("missing user approval", {**original, "approved_by": "assistant"}),
            ("inconsistent duration", {**original, "duration_seconds": "2/3"}),
            ("inconsistent count", {**original, "frame_count": 42}),
            ("partial plan list", {**original, "plans": {}}),
            ("missing narration binding", {**original, "inputs": {"script": original["inputs"]["script"]}}),
        ]:
            with self.subTest(description=description):
                self.receipt.write_text(json.dumps(broken), encoding="utf-8")
                with self.assertRaises(ValueError):
                    verify_approval(self.receipt)
        self.receipt.write_text("{", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "JSON"):
            verify_approval(self.receipt)

    def test_rejects_invalid_fps_and_truncated_wav(self):
        for invalid_fps in [False, "unknown", 0, float("inf")]:
            with self.subTest(fps=invalid_fps):
                with self.assertRaisesRegex(ValueError, "Approved FPS"):
                    self.approve(invalid_fps)
                self.assertFalse(self.receipt.exists())
        self.narration.write_bytes(self.narration.read_bytes()[:-1])
        with self.assertRaisesRegex(ValueError, "Truncated audio"):
            self.approve()
        self.assertFalse(self.receipt.exists())

    def test_failed_reapproval_leaves_the_previous_receipt_and_reviewed_edit_can_be_approved(self):
        self.approve()
        previous = self.receipt.read_bytes()
        plan = self.plans / REQUIRED_PLANS[4]
        plan.write_text("# Interrupted edit\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.approve()
        self.assertEqual(self.receipt.read_bytes(), previous)
        with self.assertRaisesRegex(ValueError, "Stale blueprint approval"):
            verify_approval(self.receipt)
        plan.write_text(PLAN + "\n## Approved adjustments\n\n- Updated the reviewed hall anchor.\n",
                        encoding="utf-8")
        self.approve()
        self.assertNotEqual(self.receipt.read_bytes(), previous)
        self.assertEqual(verify_approval(self.receipt)["approved_by"], "user")

    def test_stale_review_cannot_approve_an_edited_valid_plan(self):
        self.approve()
        previous = self.receipt.read_bytes()
        reviewed = self.cli("validate")
        self.assertEqual(reviewed.returncode, 0, reviewed.stderr)
        reviewed_digest = json.loads(reviewed.stdout)["reviewed_digest"]
        edited_plan = self.plans / REQUIRED_PLANS[6]
        edited_plan.write_text(PLAN.replace("hall anchor", "courtyard anchor"), encoding="utf-8")
        result = self.cli("approve", "--approved-by", "user", "--reviewed-digest", reviewed_digest)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.receipt.read_bytes(), previous)
        with self.assertRaisesRegex(ValueError, "Stale blueprint approval"):
            verify_approval(self.receipt)

    def test_rejects_invalid_or_unaligned_word_timestamps(self):
        original = self.words.read_text(encoding="utf-8")
        for broken_word in [{"end": 0.11}, {"word": "fails"}, {"start": None},
                            {"start": 0.05}, {"end": float("nan")}]:
            with self.subTest(broken_word=broken_word):
                rows = json.loads(original)
                rows[-1].update(broken_word)
                self.words.write_text(json.dumps(rows), encoding="utf-8")
                with self.assertRaises(ValueError):
                    self.approve()
                self.assertFalse(self.receipt.exists())

    def test_last_word_accepts_resampler_rounding_without_extending_timeline(self):
        native_count = 48002
        self.write_audio(self.narration, native_count)
        # align_words measures its final decoded sample at 16 kHz.
        self.alignment[-1] = {"word": "works", "start": 0.9, "end": 1.0000625}
        self.write_words()
        self.approve()
        data = verify_approval(self.receipt, fps=24, frame_count=25)
        self.assertEqual(Fraction(data["duration_seconds"]), Fraction(native_count, SAMPLE_RATE))
        for out_of_bounds in [{"end": 1.000125}, {"start": 1.00005}]:
            with self.subTest(out_of_bounds=out_of_bounds):
                self.alignment[-1] = {"word": "works", "start": 0.9, "end": 1.0000625, **out_of_bounds}
                self.write_words()
                with self.assertRaisesRegex(ValueError, "outside the narration"):
                    self.approve()

    @unittest.skipUnless(shutil.which("ffprobe") and shutil.which("ffmpeg"), "FFmpeg tools unavailable")
    def test_mp3_uses_decoded_audio_duration(self):
        mp3 = self.narration.with_suffix(".mp3")
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(self.narration),
                        "-codec:a", "libmp3lame", str(mp3)], check=True, timeout=20)
        decoded = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp3), "-ar", str(SAMPLE_RATE),
                                  "-ac", "1", "-f", "s16le", "-"], check=True, timeout=20,
                                 capture_output=True)
        duration = Fraction(len(decoded.stdout) // 2, SAMPLE_RATE)
        self.assertEqual(duration, Fraction(SAMPLE_COUNT, SAMPLE_RATE))
        inputs = (self.plans, self.script, mp3, self.words)
        reviewed = inspect_blueprints(*inputs)
        receipt = approve_blueprints(*inputs, reviewed_digest=reviewed["reviewed_digest"])
        data = verify_approval(receipt, narration=mp3, fps=24, frame_count=3)
        self.assertEqual(Fraction(data["duration_seconds"]), duration)


if __name__ == "__main__":
    unittest.main(argv=[__file__], verbosity=2)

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
from targets import judge  # noqa: E402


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


PLACES = """# 6
| Prop | Build |
| --- | --- |
| SEA | `tidal_surface.mjs` water with foam at the edge |
| TV | Black glass, fine dust |
"""
LIGHT = """# 7
| Shot | Light | Finish |
| --- | --- | --- |
| T01 | Early sun through the window, dust in it. No fog | Neon bloom under 2% |

| Sunny place | Sunny spot | Shady spot | Frame |
| --- | --- | --- | --- |
| Beach | sand by the couch | sand under it | 20 |
| Cellar | none: no sun gets in | | |

| Magic light | Shot | At | Colour | Up, hold, down | Sparks | Glow or star |
| --- | --- | --- | --- | --- | --- | --- |
| String | S02 | his hand | gold | 0.1, 0.1, 0.4 | 80 | star |

## Sound
Rain on the roof.

## What NOT TO DO
- Never add snow.
"""
SCENE = """import {sea} from './tidal_surface.mjs';   // rain, snow
const foam = 1, name = 'WindowDust', post = 'bloom';
"""


class DrawnByThree(unittest.TestCase):
    """The same review for a film that Three.js draws itself: a movie and a camera check, and nothing from Blender."""

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        _, self.save = write_case(self.root)
        (self.root / "rough-cut.mp4").write_bytes(b"drawn by Three.js")
        self.hashes = dict(take_sha256=sha(self.root / "take.json"), glb_sha256=sha(self.root / "motion.glb"))
        self.write("workprint.json", movie_sha256=sha(self.root / "rough-cut.mp4"))
        self.write("camera.json", start=1, end=24, findings=[])

    def write(self, name, **record):
        (self.root / name).write_text(json.dumps({**self.hashes, **record}))

    def check(self, more={}, **changes):
        path = self.save(movie="workprint.json", camera="camera.json", watched=sha(self.root / "rough-cut.mp4"), **changes)
        review = json.loads(path.read_text())
        for name in ("binding", "preview", "motion"):
            review.pop(name)
        path.write_text(json.dumps({**review, **more}))
        return finish_gate.check(path)

    def test_it_opens_without_blender_and_still_stops_for_faults(self):
        self.assertEqual(self.check()["rows"], [])
        for name, record, said in (
                ("camera.json", dict(start=1, end=23, findings=[]), "another take"),
                ("camera.json", dict(start=1, end=24, findings=[dict(shot="S02", code="CAMERA_INSIDE_BODY", start=13, end=14,
                                                                     objects=["Camera"], detail="inside")]), "S02 f13-14 CAMERA"),
                ("workprint.json", dict(movie_sha256=sha(self.root / "rough-cut.mp4"), glb_sha256="old"), "another take"),
                ("workprint.json", dict(movie_sha256="old"), "missing or changed")):
            kept = (self.root / name).read_text()
            self.write(name, **record)
            with self.assertRaisesRegex(finish_gate.FinishBlocked, said):
                self.check()
            (self.root / name).write_text(kept)
        with self.assertRaisesRegex(finish_gate.FinishBlocked, "what the reviewer saw in S02"):
            self.check(shots={"S01": "fine"})
        with self.assertRaisesRegex(finish_gate.FinishBlocked, "not both: take out binding, motion"):
            self.check(dict(binding="binding.json", motion=["motion.json"]))

    def test_an_approved_blender_finish_needs_the_users_word(self):
        plan, log = self.root / "03_plans/04_project_setup_plan.md", self.root / "qa/review_log.md"
        for file in (plan, log):
            file.parent.mkdir(exist_ok=True)
        for text, said, stops in (("Final: EEVEE, 8 samples", "", True), ("Final: EEVEE, 8 samples", "- Keep Blender: yes", True),
                                  ("Final: EEVEE, 8 samples", "- Skip Blender: \u201cyes please\u201d", False),
                                  ("No Blender before Step 11, then EEVEE", "", True), ("Blender renders in Cycles", "", True),
                                  ("EEVEE", "- Skip Blender: no, keep it", True), ("EEVEE", "- **Skip Blender:**\nNext", True),
                                  ("EEVEE", 'Skip Blender: "yes"\nKeep Blender: "changed my mind"', True),
                                  ("EEVEE", '- **Skip Blender:** "Skip"', False), ("Renderer: Three.js", "", False),
                                  ("Three.js from Step 4 to Step 13, no Blender. EEVEE is not used", "", False)):
            plan.write_text(text)
            log.write_text(said)
            self.assertEqual(bool(finish_gate._kept_blender(self.root)), stops, (text, said))


class NewVideo(unittest.TestCase):
    """A cut inside the folder of a video that follows the new rules."""

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve() / "Film"
        self.root = self.folder / "04_three" / "take-01"
        _, save = write_case(self.root)
        self.review = save()
        self.write("01_formula/beat-table.md", "Rules: new\n")
        self.write("03_plans/06_location_world_plan.md", PLACES)
        self.write("03_plans/07_lighting_camera_fx_plan.md", LIGHT)
        self.write("04_three/scene.mjs", SCENE)
        self.write("04_three/tidal_surface.mjs", "export const sea = 1;")
        self.write("qa/sun.png", "sun")
        self.scan = dict(take_sha256=sha(self.root / "take.json"), scene_sha256=sha(self.root / "motion.glb"),
                         counts=[judge("world-fullest", 30)])
        self.frames = dict(counts=[judge("shade", 4), judge("magic-light", 2)],
                           spots=[{"check": "shade-sunset", "for": "beach"}, {"check": "magic-light", "for": "String"},
                                  {"check": "magic-sparks", "for": "String"}, {"check": "star", "for": "string"}],
                           pictures={"sun.png": sha(self.folder / "qa/sun.png")})
        self.evidence()

    def write(self, name, text):
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def evidence(self, scan=(), frames=()):
        self.write("qa/world_scan.json", json.dumps({**self.scan, **dict(scan)}))
        self.write("qa/frame_checks.json", json.dumps({**self.frames, **dict(frames)}))

    def blocked(self, pattern):
        with self.assertRaisesRegex(finish_gate.FinishBlocked, pattern):
            finish_gate.check(self.review)

    def named(self):
        return [line.split(" is planned")[0] for line in finish_gate.missing(self.folder)]

    def test_everything_planned_is_there(self):
        self.assertEqual(self.named(), [])
        self.assertEqual(finish_gate.check(self.review)["rows"], [])

    def test_a_missing_effect_stops_the_render(self):
        self.write("04_three/scene.mjs", "// tidal_surface.mjs, dust and bloom come later\n/* foam */ 'Remote'")
        self.assertEqual(self.named(), ["tidal_surface.mjs", "foam", "dust", "bloom"])   # the copied file is not used
        self.blocked('dust is planned but not there: plan 07 says "Early sun through the window, dust in it"')
        self.write("qa/review_log.md", "Left out: tidal_surface.mjs, foam. Why: the sea is a still lake now.\n"
                                       "- **Left out: dust in the window light. Why** the window is shut\n"
                                       "Left out: neon bloom. Why: ...\n- And the next line of the log\n")
        self.assertEqual(self.named(), ["bloom"])   # no reason given
        self.write("03_plans/06_location_world_plan.md", "# 6\n")
        self.write("03_plans/07_lighting_camera_fx_plan.md", "# 7\n- Rain from C09\n")
        self.write("qa/review_log.md", "Left out: film grain. Why: the look stays clean.\n"
                                       "Left out: the train. Why: nobody sees it.\n")
        self.assertEqual(self.named(), ["rain"])

    def test_dust_on_a_prop_is_no_effect(self):
        self.write("03_plans/07_lighting_camera_fx_plan.md", LIGHT.replace(", dust in it", ""))
        self.write("04_three/scene.mjs", SCENE.replace("Dust", ""))
        self.assertEqual(self.named(), [])   # the TV is dusty in plan 06

    def test_the_water_script_makes_foam_and_splash(self):
        self.write("03_plans/06_location_world_plan.md", PLACES.replace("foam", "foam where the boat hits, and a splash,"))
        self.write("04_three/scene.mjs", SCENE.replace("foam", "waves"))
        self.assertEqual(self.named(), [])

    def test_common_words_for_an_effect(self):
        plan = "| Shot | Light |\n| --- | --- |\n| T01 | {} |\n"
        self.write("03_plans/06_location_world_plan.md", "# 6\n")
        self.write("04_three/scene.mjs", "")
        for text, name in (("It is raining", "rain"), ("rainy night", "rain"), ("a rainstorm", "rain"),
                           ("Snowing softly", "snow"), ("snowy roofs", "snow"),
                           ("Foggy morning", "fog"), ("misty lake", "fog"), ("hazy hills", "fog"),
                           ("Embers rise", "sparks"), ("Sparkles fly off the knot", "sparks"),
                           ("sun rays", "light shafts"), ("Light rays", "light shafts"),
                           ("Dusty air in the window", "dust"), ("a dusty pink wall", None), ("a rainbow", None),
                           ("It drizzles", "rain"), ("A blizzard", "snow"), ("no sky, embers in the wind", "sparks"),
                           ("Splash after the jump", "splash"), ("no sky, fog in front of the door or daylight", None),
                           ("No grain, bloom, haze or light shafts", None), ("never use bloom and haze", None),
                           ("No sun gets in, the rain runs down the window and one lamp or candle burns", "rain"),
                           ("after the rain stops, steam rises", "steam or smoke"), ("after the rain starts", "rain"),
                           ("a dust storm at noon", "dust"), ("Snow is over the roofs", "snow"), ("neither rain nor snow", None),
                           ("No umbrella in the pouring rain", "rain"), ("There isn't any fog", None), ("Bloom off", None),
                           # a no ends with its sentence, however that ends
                           ("**No wind.** Rain falls from C09", "rain"), ('Clyde says "No." Rain starts', "rain"),
                           ("No sun.<br>Rain on the roofs", "rain"), ("No snow! Dust instead", "dust"),
                           # a limit rules nothing out, and what comes at the same time is there
                           ("No fewer than 45 rain streaks", "rain"), ("Never place fog closer than 8 m", "fog"),
                           ("No spark lives longer than 0.8 s", "sparks"), ("No matter how hard the rain falls", "rain"),
                           ("The boat isn't ready when the rain comes", "rain"), ("He can't get out of the rain", "rain"),
                           ("No shadow because the fog is thick", "fog"), ("after the rain comes, the stones shine", "rain"),
                           ("Distant rain over the sea", "rain"), ("Rain off the awning", "rain"),
                           ("Fog: none", None), ("bloom is off", None), ("Fog: not used in this film", None),
                           # a no may go on: where, why, or for how long
                           ("Fog: none in this film", None), ("Rain: none needed, a dry street", None),
                           ("Bloom: off for the whole film", None), ("Bloom is off in this film", None),
                           ("Bloom off in every shot", None), ("Fog is off so the street reads", None),
                           ("No rain in this film (the street dried before he came)", None),
                           ("No fog: the air is clearer than at home", None), ("No fog because the sun was up before noon", None),
                           ("Never let the highlights bloom", None), ("Vignette off, bloom off, fog off", None),
                           ("Bloom: none at all", None), ("Fog: none for clarity", None),
                           # Kreelux's own rule for Minecraft, and what stands before the off
                           ("Keep outdoor distance fog off", None), ("Outdoor distance fog off.", None),
                           ("Keep the haze off", None), ("Keep the mist off", None),
                           ("Mist off the sea rolls in", "fog"), ("The haze has passed", None),
                           ("A thin beam of light falls through the roof", "light shafts"),
                           ("The fog is gone and the island is there", None), ("The mist has cleared", None),
                           ("The fog is over the harbour", "fog"), ("Same evening, rain over, wet asphalt", None),
                           ("Rain over.", None), ("Rain over the harbour", "rain"),
                           ("No fog – the air is clearer than at home", None), ("No fog but a sky lighter than before", None),
                           ("No dust while he waits until morning", None), ("No splash when the truck stops before the water", None),
                           ("Fog: no", None),
                           # a no for one part, and the rest has it
                           ("Fog: none at home, dark red in the Nether", "fog"), ("Sparks: none by day, 40 at the end", "sparks"),
                           ("Rain: none in the first scene, heavy from C14", "rain"), ("Bloom: off at home, 2% in the city", "bloom"),
                           ("Rain: none for the first scene, then heavy", "rain"),
                           ("Never let bloom reach the faces", "bloom"), ("No rain (until S14)", "rain"),
                           # off the faces is not off
                           ("Dust stays off the faces", "dust"), ("Rain is off the porch roof", "rain"),
                           ("Dust stays off faces", "dust"), ("Rain: none until C09", "rain"),
                           ("Sparks: none in front of the faces", "sparks"),
                           # it does come, only later, or somewhere else, or without an end
                           ("It never stops raining", "rain"), ("No snow before C20", "snow"), ("No rain until C20", "rain"),
                           ("Don't let the sparks hide his face", "sparks")):
            self.write("03_plans/07_lighting_camera_fx_plan.md", plan.format(text))
            self.assertEqual(self.named(), [name] if name else [], text)

    def test_what_the_plan_rules_out_is_not_asked_for(self):
        self.write("03_plans/06_location_world_plan.md", PLACES + (
            "\nThe lake is still, so no `breaking_wave.mjs`.\n<!-- `harbor.mjs` was an idea -->\n"
            "### What NOT TO DO\n- Never build it from `quay_town.mjs`.\n- `landscape.mjs` looks too smooth.\n"
            "#### Weather\n- Fog that hides the street\n### Rocks\n- `intertidal.mjs` pools\n"))
        self.assertEqual(self.named(), ["intertidal.mjs"])
        self.write("03_plans/06_location_world_plan.md", "# 6 · Places and sound\n## Harbour\n- `harbor.mjs`, steam\n")
        self.assertEqual(self.named(), ["harbor.mjs", "steam or smoke"])   # the title rules nothing out
        self.write("qa/harbor.mjs", "// checks the plan")
        self.assertEqual(self.named(), ["steam or smoke"])
        self.write("03_plans/06_location_world_plan.md", "# 6\n## Light, sound and weather\n### Quay\n- steam\n"
                   "## Sound\n- fog horn\n")
        self.assertEqual(self.named(), ["steam or smoke"])
        for heading, read in (("Sound effects", False), ("Music and sound effects", False), ("SFX", False), ("4 · Room sounds", False),
                              ("Sound and review", False), ("Captions", False), ("Avoid", False), ("Do not", False),
                              ("Left out", False), ("Approved adjustments", False), ("FX and sound", True),
                              ("Don't use", False), ("Things to avoid", False), ("Sound list", False), ("Ambience", False),
                              ("Sound per scene", False), ("Never empty", True), ("Avoid flat light", True),
                              ("VFX, sound and captions", True), ("Atmosphere and sound", True), ("Rain and sound", True),
                              ("The music room", True), ("Music shop", True), ("Sound studio", True), ("Weather adjustments", True)):
            self.write("03_plans/06_location_world_plan.md", f"# 6\n## {heading}\n- fog\n")
            self.assertEqual(self.named(), ["fog"] if read else [], heading)

    def test_the_effect_table_says_what_to_look_for(self):
        table = "| Effect | Look for |\n| --- | --- |\n| Dust in the window | `{}` |\n"
        lost = ["Dust in the window"]
        for look, found in (("WindowDust", []), ("windowdust, tidal_surface.mjs", []), ("dust", lost), ("Window", lost),
                            ("DUST_SMALL", lost), ("", lost), ("—", lost), ("n/a", lost)):
            self.write("03_plans/07_lighting_camera_fx_plan.md", LIGHT + "\n## Effects\n" + table.format(look))
            self.assertEqual(self.named(), found, look)
        self.write("03_plans/07_lighting_camera_fx_plan.md", LIGHT + "\n## Effects\n" + table.format("")
                   .replace("Dust in the window", "—").replace("``", "—"))
        self.assertEqual(self.named(), [])   # a row of dashes names nothing

    def test_a_name_inside_a_longer_word_is_not_the_effect(self):
        self.write("03_plans/06_location_world_plan.md", "# 6\n")
        for code, found in (("const start=1, terrain=2", False), ("restart(train, starfish)", False), ("rainCoat, star_fish", False),
                            ("{rain: false, 'star':null}", False), ("scene.rain = null; fx.star=false", False),
                            ("rain(T), {star: true}", True), ("name='Rain_01'; `Star_${i}`", True), ("fx.rain2, Star.003", True)):
            self.write("04_three/scene.mjs", code)
            for look in ("rain", "Star", "star()"):
                self.write("03_plans/07_lighting_camera_fx_plan.md", f"| Effect | Look for |\n| --- | --- |\n| It | `{look}` |\n")
                self.assertEqual(self.named(), [] if found else ["It"], (code, look))

    def test_a_command_in_the_readme_uses_a_tool(self):
        self.write("03_plans/06_location_world_plan.md", "# 6\nSigns from `build_signage.py`\n")
        self.write("03_plans/07_lighting_camera_fx_plan.md", "# 7\n")
        for text, names in (("`build_signage.py` makes the signs.", ["build_signage.py"]),
                            ('```sh\nblender -b --python "$K/build_signage.py" -- signs.json\n```', [])):
            self.write("11_finish/rebuild/README.md", text)
            self.assertEqual(self.named(), names, text)

    def test_an_effect_that_the_code_switches_off_is_not_there(self):
        self.write("03_plans/06_location_world_plan.md", "# 6\n")
        for name, plan in (("rain", "Rain falls"), ("bloom", "A soft bloom"), ("dust", "Dust in the air"), ("fog", "Fog over the lake")):
            self.write("03_plans/07_lighting_camera_fx_plan.md", f"# 7\n- {plan}\n")
            for code, found in ((f"town({{{name}: false}})", False), (f"fx.{name} = null", False), (f"finish({name}=None)", False),
                                (f"dict({name}=False)", False),
                                (f"town({{{name}: true}})", True), (f"let {name} = null; {name} = make()", True),
                                (f"function town({{{name} = false}}) {{ if ({name}) make() }}", True)):
                self.write("04_three/scene.mjs", code)
                self.assertEqual(self.named(), [] if found else [name], code)

    def test_a_chapter_reads_what_the_film_shares(self):
        chapter = self.folder / "Film - Chapter 2"
        for name in ("06_location_world_plan.md", "07_lighting_camera_fx_plan.md"):
            self.write(f"{chapter.name}/03_plans/{name}", (self.folder / "03_plans" / name).read_text())
        self.write(f"{chapter.name}/04_three/scene.mjs", "import {place} from '../../shared/places/harbour.mjs'")
        self.assertIn("tidal_surface.mjs", [line.split(" is")[0] for line in finish_gate.missing(chapter)])
        self.write("shared/places/harbour.mjs", "import {town} from '../town.mjs'")
        self.write("shared/town.mjs", SCENE)
        self.write("shared/tidal_surface.mjs", "export const sea = 1;")
        self.assertEqual(finish_gate.missing(chapter), [])
        self.write(f"{chapter.name}/04_three/scene.mjs", "const street = 1; // the harbour belongs to chapter 1")
        self.assertIn("foam", [line.split(" is")[0] for line in finish_gate.missing(chapter)])
        readme = f"{chapter.name}/11_finish/rebuild/README.md"
        for text, counts in (("`a.mjs` first. `shared/town.mjs`: only for chapter 1, like ../shared/town.mjs. `node a.mjs`", False),
                             ("Build it with `node ../shared/town.mjs --chapter 2`.", True),
                             ("```\nnode ../shared/town.mjs\n```", True), ("```sh\n# node ../shared/town.mjs\n```", False)):
            self.write(readme, text)
            self.assertEqual("foam" not in [line.split(" is")[0] for line in finish_gate.missing(chapter)], counts, text)
        self.write("04_three/scene.mjs", "")
        self.write("../shared/places/harbour.mjs", SCENE)
        self.assertIn("foam", self.named())

    def test_the_world_scan_belongs_to_this_take_and_has_no_miss(self):
        self.evidence(scan=dict(take_sha256="old"))
        self.blocked("world scan belongs to another take")
        self.evidence(scan=dict(scene_sha256="exported again"))
        self.blocked("world scan belongs to another take")
        self.evidence(scan=dict(counts=[judge("world-fullest", 29)]))
        self.blocked(r"fullest view: 29 \(at least 30\).*world-fullest")
        self.write("qa/review_log.md", "| Exception | Reason |\n| --- | --- |\n| world-fullest | It is one lift |\n")
        finish_gate.check(self.review)
        (self.folder / "qa/world_scan.json").unlink()
        self.blocked("world_scan.json is missing")

    def test_the_frame_checks_cover_every_place_and_light(self):
        self.evidence(frames=dict(counts=[judge("shade", 1.9)]))
        self.blocked("sun against shade")
        self.evidence(frames=dict(spots=self.frames["spots"][:1]))
        self.blocked("magic-light for String")
        self.evidence(frames=dict(spots=self.frames["spots"][1:]))
        self.blocked("shade for Beach")
        self.evidence()
        self.write("qa/sun.png", "drawn again")
        self.blocked("sun.png")
        (self.folder / "qa/frame_checks.json").unlink()
        self.blocked("frame_checks.json is missing")

    def test_the_frame_checks_cover_what_the_plans_promise(self):
        self.write("04_three/scene.mjs", SCENE + "weather(); roomDust()")
        self.write("01_formula/beat-table.md", """Rules: new

| Place | Starts | Where | Wide and outdoors |
| --- | --- | --- | --- |
| 1 | 0 | Harbour | yes |
| 2 | 9 | Library | no |
| 3 | 20 | Attic | no |
""")
        self.write("03_plans/06_location_world_plan.md", PLACES + """
| Effect | Look for |
| --- | --- |
| Dust in the attic | roomDust |

| Star thing | Where |
| --- | --- |
| far | Hills |
| Red boat | Harbour |

| Water | Mirror |
| --- | --- |
| Storm wave | - |
| Evening pool | 0.6 |
""")
        crab = "| 80 | star |\n| Crab | S03 | | | | 9 | both |"
        self.write("03_plans/07_lighting_camera_fx_plan.md", LIGHT.replace("| 80 | star |", crab) + """
## Tables
| Light | Kind |
| --- | --- |
| 1 | storm at night |
| 2 | snowy morning |

| Effect | Look for |
| --- | --- |
| Specks in the library | roomDust |
""")
        self.evidence(frames=dict(spots=[*self.frames["spots"], {"check": "magic-light", "for": "Crab"}]))
        with self.assertRaises(finish_gate.FinishBlocked) as stopped:
            finish_gate.check(self.review)
        asked = [("rain", "storm at night"), ("wet-ground", "storm at night"), ("snow", "snowy morning"), ("glow", "Crab"),
                 ("star", "Crab"), ("wear", "Red boat"), ("mirror", "Evening pool"), ("edge", "Evening pool"),
                 ("dust", "Specks in the library"), ("dust", "Dust in the attic"), ("shade-room", "Library")]
        said = "\n".join(stopped.exception.reasons)
        self.assertEqual(len(stopped.exception.reasons), len(asked), said)
        for check, row in asked:
            self.assertRegex(said, rf"no {check} for {row} \((plan 0[67]|the story table)\).*under {check} ")
        self.write("qa/review_log.md", "| Exception | Reason |\n| --- | --- |\n" + "".join(
            f"| {check} | It is seen from afar |\n" for check, _ in asked))
        finish_gate.check(self.review)
        (self.folder / "qa/review_log.md").unlink()
        # Any row will do for the film, but a glow, a star and the dust of a room belong to their own.
        spots = [*self.frames["spots"], *({"check": check, "for": row if row == "Crab" or check == "dust" else "any"}
                                          for check, row in [("magic-light", "Crab"), *asked])]
        self.evidence(frames=dict(spots=spots))
        finish_gate.check(self.review)
        for left in ("Specks in the library", "Dust in the attic"):
            self.evidence(frames=dict(spots=[spot for spot in spots if spot["for"] != left]))
            self.blocked(f"no dust for {left}")
        self.evidence(frames=dict(spots=[spot for spot in spots if spot["check"] != "shade-room"]))
        self.blocked("no shade-room for Library")   # the sunny sand says nothing about a room
        self.write("01_formula/beat-table.md", "Rules: new\n\n| Place | Starts | Where | Wide and outdoors |\n"
                   "| --- | --- | --- | --- |\n| 1 | 0 | Harbour | yes, the whole bay |\n")
        finish_gate.check(self.review)

    def test_a_row_of_dashes_needs_no_frame(self):
        self.write("03_plans/06_location_world_plan.md", "# 6\n")
        for empty in ("-", "–", "—", "n/a"):
            self.write("03_plans/07_lighting_camera_fx_plan.md", "\n".join(
                f"| {head} |\n|{' --- |' * (head.count('|') + 1)}\n|{f' {empty} |' * (head.count('|') + 1)}\n" for head in (
                    "Sunny place | Sunny spot | Shady spot | Frame", "Star thing | Where", "Effect | Look for",
                    "Magic light | Shot | At | Colour | Up, hold, down | Sparks | Glow or star")))
            self.assertEqual((finish_gate._marks(self.folder), self.named()), ([], []), empty)

    def test_which_weather_needs_a_frame(self):
        self.write("03_plans/06_location_world_plan.md", "# 6\n")
        wet, white = {"rain", "wet-ground"}, {"snow", "wet-ground"}
        rain = ("thunderstorm at dusk", "cold rainstorm", "stormy", "after the storm, heavy rain", "no sun, steady rain",
                "without sun, pouring rain", "no wind and heavy rain", "after dark, rain", "rain after sunset",
                "after sunset rain falls", "after the game the rain starts", "it rains", "rains hard, grey", "storm with hail",
                "drizzle", "a downpour", "summer showers", "monsoon", "hailstorm", "rain over the harbour", "sun, then rain",
                "the storm passes over the town", "no sun - rain all day", "before the rain stops", "dark, after the storm hits")
        snow = ("snowstorm", "no moon, heavy snow", "not yet dark, snowing", "before dawn, snow falls", "blizzard", "sleet",
                "flurries at noon", "snow after sunset", "not windy but snowing")
        dry = ("dry, before the storm", "sun after rain", "sun after the heavy rain", "sun after a long storm", "after the snow, bright sun",
               "before the big storm", "calm before the first snow", "after last night's rain, sunny", "after-rain haze",
               "a dust storm", "dust-storm", "dusty storm", "sandstorm", "meteor storm", "magic storm of stars", "distant storm",
               "no rain, clear", "no rain, fog or snow", "without rain and snow", "the storm has passed, clear sky",
               "rain has stopped", "clear, the rain is over", "it stopped raining", "storm clouds far off, dry",
               "rain clouds, still dry", "snow-capped peaks at sunrise", "snow globe glow", "rainbow light")
        for kinds, checks in ((rain, wet), (snow, white), (dry, set())):
            for kind in kinds:
                self.write("03_plans/07_lighting_camera_fx_plan.md", f"| Light | Kind |\n| --- | --- |\n| 1 | {kind} |\n")
                self.assertEqual({check for check, *_ in finish_gate._marks(self.folder)}, checks, kind)

    def test_an_older_video_owes_only_its_planned_effects(self):
        self.write("01_formula/beat-table.md", "Rules: old\n")
        for name in ("world_scan", "frame_checks"):
            (self.folder / f"qa/{name}.json").unlink()
        self.assertEqual(finish_gate.check(self.review), dict(rows=[], shipped=[], logged=0, picture=None))
        self.write("04_three/scene.mjs", SCENE.replace("Dust", ""))
        with self.assertRaises(finish_gate.FinishBlocked) as stopped:
            finish_gate.check(self.review)
        self.assertEqual([line.split(" is planned")[0] for line in stopped.exception.reasons], ["dust"])
        self.write("qa/review_log.md", "Left out: dust in the window light. Why: the window stays shut.\n")
        self.assertEqual(finish_gate.check(self.review)["rows"], [])

    def test_planned_on_the_command_line(self):
        run = lambda *words: subprocess.run([sys.executable, "-B", str(SCRIPTS / "finish_gate.py"), *map(str, words)],
                                            capture_output=True, text=True)
        self.write("01_formula/beat-table.md", "Rules: old\n")
        self.assertEqual((run("planned", self.folder).returncode, run("planned", self.root).returncode), (0, 0))
        self.write("04_three/scene.mjs", "")
        result = run("planned", self.folder)
        self.assertEqual(result.returncode, 1)
        self.assertIn("tidal_surface.mjs", result.stderr)
        self.write("04_three/scene.mjs", SCENE)   # what it understood, so that a word it does not know can be seen
        names = r"^No planned effect or tool is missing by name\. The plans name: bloom, dust, foam, tidal_surface\.mjs\n"
        self.assertRegex(run("planned", self.folder).stdout, names + r"\Z")
        self.write("03_plans/07_lighting_camera_fx_plan.md", LIGHT + """
## Effects
| Effect | Where | How it is made |
| --- | --- | --- |
| The flash | S02+4 | one white picture |
| The wink | S03 | the left eye shuts |
""")   # words say nothing about these two, so somebody has to look
        self.assertRegex(run("planned", self.folder).stdout,
                         names + r"This finds words, not pictures\..*\n- The flash \(S02\+4\)\n- The wink \(S03\)\n\Z")
        self.write("01_formula/beat-table.md", "Rules: new\n")
        self.assertRegex(run("planned", self.folder).stdout, names + r"Test frames .*shade for Beach.*star for String.*\n\Z")
        self.assertNotEqual(run("planned", self.folder.parent).returncode, 0)   # not a video


if __name__ == "__main__":
    unittest.main()

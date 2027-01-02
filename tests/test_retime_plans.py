"""Cuts must stay on their words when the voice changes, and approved plans must stay untouched."""
import json
import shutil
import subprocess
import sys
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from production_blueprints import PLAN_NAMES
from retime_plans import time_map

TABLES = {
    4: "| Scene Block | Frames | Cast IDs | Prop IDs |\n| --- | --- | --- | --- |\n| YARD | 1-72 | CLYDE | TREE |\n",
    5: "| Scene Block | Character ID |\n| --- | --- |\n| YARD | CLYDE |\n",
    6: "| Scene Block | Prop ID |\n| --- | --- |\n| YARD | TREE |\n",
    7: "| Shot | Frames | Scene Block | Cue IDs |\n| --- | --- | --- | --- |\n| S01 | 1-24 | YARD | C1 |\n| S02 | 25-48 | YARD | C2 |\n| S03 | 49-72 | YARD | C3 |\n"
       "\n| Light | Starts |\n| --- | --- |\n| 1 | C2+1.5 |\n| 2 | 2.5 |\n",
    8: "| Shot | Frames | Scene Block | Cue IDs | Cast IDs | Prop IDs | Notes |\n| --- | --- | --- | --- | --- | --- | --- |\n"
       "| S01 | 1-24 | YARD | C1 | CLYDE | TREE | lands on S01+9 |\n| S02 | 25-48 | YARD | C2 | CLYDE | TREE | lands at 30 |\n| S03 | 49-72 | YARD | C3 | CLYDE | TREE | - |\n",
}


def take(folder, name, words, seconds):
    (folder / f"{name}.json").write_text(json.dumps([{"word": w, "start": a, "end": b} for w, a, b in words]))
    with wave.open(str(folder / f"{name}.wav"), "wb") as audio:
        audio.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        audio.writeframes(b"\1\0" * int(seconds * 8000))


def run(tool, folder, *extra):
    return subprocess.run([sys.executable, "-B", str(SCRIPTS / tool), "--plans-dir", str(folder / "plans"), *map(str, extra)],
                          capture_output=True, text=True, timeout=30)


with TemporaryDirectory() as root:
    root = Path(root)
    plans = root / "plans"
    plans.mkdir()
    for step, table in TABLES.items():
        (plans / PLAN_NAMES[step]).write_text(f"# Plan\n\nLocked: old.wav, old.json\n\n## What TO DO\n\n{table}\n## What NOT TO DO\n\n- Hide the tree.\n")
    (root / "script.txt").write_text("Dad hit the tree.")
    take(root, "old", [("Dad", 0, .5), ("hit", 1, 1.5), ("the", 2, 2.2), ("tree.", 2.3, 2.8)], 3)
    # slower start, then a long silence before "the"; S02 now starts exactly on the later "hit"
    take(root, "new", [("Dad", 0, 1), ("hit", 2, 2.5), ("the", 5, 5.2), ("tree.", 5.3, 5.8)], 6)
    args = ("--old-words", root / "old.json", "--old-audio", root / "old.wav", "--new-words", root / "new.json", "--new-audio", root / "new.wav")

    before = {p.name: p.read_bytes() for p in plans.iterdir()}
    report = run("retime_plans.py", root, *args)
    assert report.returncode == 0, report.stderr
    assert {p.name: p.read_bytes() for p in plans.iterdir()} == before, "a report must change nothing"
    assert "08_animation_continuity_plan.md, lines 10" in report.stdout and "S02" in report.stdout, report.stdout
    assert "07_lighting_camera_fx_plan.md, lines 16\n" in report.stdout, report.stdout   # a light that starts at 2.5 s
    story = root / "01_formula/beat-table.md"
    story.parent.mkdir()
    story.write_text("Rules: old\n")   # an older video has no such table, and its list stays as it was
    older = run("retime_plans.py", root, *args).stdout
    assert "08_animation_continuity_plan.md, lines 10" in older and "07_lighting" not in older, older
    for name in ("plans", "03_plans"):   # a copy of the plans, while the voice still lies in the episode
        with TemporaryDirectory() as copy:
            shutil.copytree(plans, Path(copy) / name)
            assert run("retime_plans.py", Path(copy), "--plans-dir", Path(copy) / name, *args).stdout == older, name
    with TemporaryDirectory() as film:   # a new video that starts from the voice of this older one
        shutil.copytree(plans, Path(film) / "plans")
        (Path(film) / "01_formula").mkdir()
        (Path(film) / "01_formula/beat-table.md").write_text("Rules: new\n")
        assert run("retime_plans.py", Path(film), *args).stdout == report.stdout
    story.unlink(), story.parent.rmdir()

    slow = run("retime_plans.py", root, *args, "--fps", 60, "--write")
    assert slow.returncode == 1 and "FPS" in slow.stderr, "a wrong frame rate must be refused"
    assert run("retime_plans.py", root, *args, "--write").returncode == 0
    again = run("retime_plans.py", root, *args, "--write")
    assert again.returncode == 1 and "doesn't name old.json" in again.stderr, "a second run must not move the shots twice"
    text = (plans / PLAN_NAMES[7]).read_text()
    assert "| S01 | 1-48 |" in text and "| S02 | 49-120 |" in text and "| S03 | 121-144 |" in text, text
    assert "| YARD | 1-144 |" in (plans / PLAN_NAMES[4]).read_text()
    assert "S01+9" in (plans / PLAN_NAMES[8]).read_text()
    checked = run("validate_continuity.py", root, "--script", root / "script.txt", "--audio", root / "new.wav",
                  "--words", root / "new.json", "--fps", 24)
    assert checked.returncode == 0 and "Whole story plan.md" in checked.stderr, checked.stderr

    # A line cut from the script leaves its shot with no time: refuse and change nothing.
    take(root, "cut", [("Dad", 0, 1), ("the", 1, 1.2), ("tree.", 1.3, 1.8)], 2)
    (plans / "blueprint_approval.json").write_text("{}")
    kept = {p.name: p.read_bytes() for p in plans.iterdir()}
    back = ("--old-words", root / "new.json", "--old-audio", root / "new.wav", "--new-words", root / "cut.json", "--new-audio", root / "cut.wav", "--write")
    refused = run("retime_plans.py", root, *back)
    assert refused.returncode == 1 and "approved" in refused.stderr
    (plans / "blueprint_approval.json").unlink()
    kept.pop("blueprint_approval.json")
    gone = run("retime_plans.py", root, *back)
    assert gone.returncode == 1 and "GONE" in gone.stdout, gone.stdout + gone.stderr
    assert {p.name: p.read_bytes() for p in plans.iterdir()} == kept

    # A cut on "hit" sits half a frame early after rounding. It must still wait for "hit" through a new silence.
    for name in (5, 6, 7, 4, 8):
        (plans / PLAN_NAMES[name]).write_text((plans / PLAN_NAMES[name]).read_text().replace("new.", "c."))
    take(root, "c", [("Dad", 0, 1.99), ("hit", 2.018, 2.5), ("the", 5, 5.2), ("tree.", 5.3, 5.8)], 6)
    take(root, "d", [("Dad", 0, 1.99), ("hit", 5.018, 5.5), ("the", 8, 8.2), ("tree.", 8.3, 8.8)], 9)
    late = run("retime_plans.py", root, "--old-words", root / "c.json", "--old-audio", root / "c.wav",
               "--new-words", root / "d.json", "--new-audio", root / "d.wav")
    assert "1-120" in late.stdout and "121-192" in late.stdout, late.stdout + late.stderr

rows = [{"word": w, "start": i, "end": i + .5} for i, w in enumerate("a b c d".split())]
same = time_map(rows, rows, 4, 4)
assert all(abs(same(t / 10) - t / 10) < 1e-9 for t in range(41))
try:
    time_map(rows, [{"word": "x", "start": 0, "end": 1}], 4, 1)
except ValueError:
    pass
else:
    raise AssertionError("unrelated takes must be refused")
print("retime_plans tests passed")

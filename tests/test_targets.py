"""A video begun before the new targets must stay out of their reach, and a table must be read as it is written.

python3 -B tests/test_targets.py
"""

import os
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
from targets import LIMITS, LONG, START, episode, is_long, is_new, judge, lines, reasons, rows, why  # noqa: E402

BEFORE, AFTER = START.timestamp() - 3600, START.timestamp() + 3600


def video(root: Path, name: str, when: float, table: str = "") -> Path:
    folder = root / name
    for part in ("01_formula", "02_script", "05_output"):
        (folder / part).mkdir(parents=True)
    (folder / "01_formula/beat-table.md").write_text(table)
    for part in ("01_formula", "02_script"):
        os.utime(folder / part, (when, when))   # an earlier time also moves the birth time back
    return folder


with TemporaryDirectory() as root:
    root = Path(root).resolve()
    old, new = video(root, "Old", BEFORE), video(root, "New", AFTER, "Rules: new\n")
    assert episode(old / "05_output/final.mp4") == old and episode(root / "loose.mp4") is None
    assert not is_new(old / "05_output/final.mp4") and why(old)[1].startswith("it was begun on")
    assert is_new(new) and is_new(root / "loose.mp4")
    assert is_new(video(root, "Asked", BEFORE, "# Story\n\n**Rules: new**\n"))
    for number, line in enumerate(("Rules: old", "**Rules:** old", "- `Rules: old`", "Rules: old, a rebuild of last year's film",
                                   "Rules: old (the series began before)")):
        assert not is_new(video(root, f"Kept {number}", AFTER, f"# Story\n\n{line}\n")), line
    # a story may have rules of its own
    for number, text in enumerate(("Rules: old maps come alive at night.", "## Rules\n\nOld stones stay in the chest.",
                                   "| Rules | Old bed colours |", "Rules: old-fashioned magic costs three apples",
                                   "The rules: old")):
        assert why(video(root, f"World {number}", AFTER, text))[1].startswith("it was begun on"), text
    film = video(root, "Film", BEFORE)   # a chapter follows its film
    chapter = video(film, "Film - Chapter 2", AFTER)
    assert not is_new(chapter) and is_long(chapter / "05_output/final.mp4", 60)
    assert [is_long(path, s) for path in (new, root / "loose.mp4") for s in (LONG, LONG + 1)] == [False, True] * 2
    for inside in ("qa/step11/source", "04_three/take-17", "11_finish/rebuild"):   # a copy of its plans is no video
        (old / inside / "03_plans").mkdir(parents=True)
        assert episode(old / inside / "03_plans/x.md") == old, inside
    series = video(root, "Series", BEFORE)
    assert episode(video(series, "Part 2", AFTER) / "qa/x.json") == series / "Part 2"
    said = subprocess.run([sys.executable, "-B", str(SCRIPTS / "targets.py"), str(old)], capture_output=True, text=True)
    assert said.stdout.startswith("old: it was begun on"), said

    text = ("| Place | Starts | Wide |\n| --- | --- | --- |\n| 1 | 0:00 | yes |\n| | | |\n| - | - | - |\n| 2 | 0:09 |\n\ntalk\n"
            "```\n| Place | Starts |\n| --- | --- |\n| code | 0:00 |\n```\n| Exception | Reason |\n|---|---|\n"
            "| `places` | The whole story is one lift |\n| talk | none |\n")
    assert [r["place"] for r in rows(text, "place", "Starts")] == ["1", "2"] and rows(text, "Place")[1]["wide"] == ""
    (new / "01_formula/beat-table.md").write_text(text)
    let = reasons(new)
    assert let == {"places": "The whole story is one lift"}, let   # one word is no reason
    found = [judge("places", 1, let), judge("talk", 31, let), judge("seen", 90), judge("ending", 3, soft=True), judge("shelf", None)]
    assert [r["status"] for r in found] == ["excused", "miss", "pass", "note", "miss"], found
    assert "[talk]" in lines(found) and "because: The whole story" in lines(found) and "nothing found" in lines(found)
    assert "at most 1.1, stops above 2.2" in lines([judge("ending", 2)]) and "stops" not in lines([judge("dust", 2), found[1]])
for name, (what, low, high, stop) in LIMITS.items():
    # every number is a note or a miss as soon as it is missed, and with a stop line a miss from there on
    edge, step = (high, .01) if low is None else (low, -.01)
    assert (low is None) != (high is None) and judge(name, edge)["status"] == "pass", name
    assert judge(name, edge + step)["status"] == ("miss" if stop is True else "note"), name
    if not isinstance(stop, bool):
        assert [judge(name, value)["status"] for value in (stop, stop + step, None)] == ["note", "miss", "miss"], name
page = {}   # references/targets.md tells the same numbers
for line in (ROOT / "references/targets.md").read_text(encoding="utf-8").splitlines():
    if found := re.match(r"\| `([\w-]+)` \| [^|]+ \| ([≥≤]) ([\d.]+) \| ([\w.]+) \|", line):
        name, sign, target, stop = found.groups()
        page[name] = (None, None)[:sign == "≤"] + (float(target),) + (None,) * (sign == "≥"), stop
says = {True: "target", False: "never"}
assert page == {name: ((low, high), says[stop] if isinstance(stop, bool) else f"{stop:g}")
                for name, (_, low, high, stop) in LIMITS.items()}, set(page) ^ set(LIMITS)
print("targets tests passed")

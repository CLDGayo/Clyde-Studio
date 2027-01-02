"""Every number on paper needs a video that meets it and one that misses it, and an older video must be left alone.

python3 -B tests/test_plan_counts.py
"""

from __future__ import annotations

import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from plan_counts import clock, count, sentences, spoken  # noqa: E402
from production_blueprints import PLAN_NAMES  # noqa: E402
from targets import LIMITS  # noqa: E402
from validate_continuity import check_counts  # noqa: E402

SECONDS, FPS = 120, 24
LIGHT = "Light | Starts | Kind | Where | What changes"
STAR = ("Star thing | Where | Story mark | Wear | Shiny part | Stands on | Kinds of parts | "
        "Found on Poly Haven and Sketchfab")
MAGIC = "Magic light | Shot | At | Colour | Up, hold, down | Sparks | Glow or star"
WATER = "Water | Shot | Wave height | When | What it lifts | Mirror"
STILL = "Still shot or hold | Frames | Why"
VIEWS = ["below, close", "above", "straight down", "through", "far", "shoulder", "middle", "middle"]
SPANS = [f"{i * 96 + 1}-{i * 96 + 96}" for i in range(30)]
STORY = {   # headings: rows. 120 seconds, 120 words, a cue and a sentence every 4 seconds, 30 shots
    "Place | Starts | Where | Wide and outdoors": [
        [i + 1, i * 7, f"Place {i + 1}", "yes" if i < 3 else "no"] for i in range(7)] + [[8, "0:90", "Lake", "no"]],
    LIGHT: [[i + 1, i * 8, f"kind {i}", f"Place {i}", "-"] for i in range(9)] + [
        [10, 72, "summer", "Lake", "-"], [11, 73, "rain", "Lake", "wet sand, a puddle"],
        [12, 74, "snow", "Lake", "white sand"], [13, 75, "dusk", "Lake", "-"], [14, "1:36", "night", "Lake", "-"]],
    "Last question | Opens | New thing we see | On screen from": [["Who is she?", "C28+2", "The mother", 117]],
}
# whole, only the start, in other letters, with a gap, or none
PHRASES = ["“Go now,” said Dad.", "June saw him Monday.", "June saw", "june saw _him_ monday", "June … Monday.",
           "June ... Monday.", "", "-"]
CUES = {"ID | Words | Seen | Acts | Spoken phrase": [
    [f"C{i + 1:02}", f"{i * 4}–{i * 4 + 3}", 2, "-" if i in (0, 9, 19) else "Clyde, June", phrase]
    for i, phrase in enumerate(PHRASES + ["..."] * 22)]
    + [["C31", "silent", "", "", "A bell."]]}
PLANS = {
    4: {"Episode | Approved FPS": [["One", FPS]]},
    6: {"Scene Block | Prop ID": [["ONE", "POOL_WATER"]],
        STAR: [[f"Boat {i}", f"Place {i + 1}", "a mark", "chips", "a bell", "a rack", 9, "nothing"] for i in range(7)]
        + [["far", "Lake", "-", "-", "-", "-", "-", "-"]],
        WATER: [["Storm", "S5", "0.5 P", "C05", "the boat", "-"], ["Pool", "S6", "-", "-", "-", "0.6"]]},
    7: {"Shot | Frames | Scene Block | Cue IDs | View | Over the cut": [
            [f"S{i}", span, "ONE", f"C{i + 1:02}", VIEWS[i % 8], ["move, body", "thing", "body"][i % 3] if i else "-"]
            for i, span in enumerate(SPANS)],
        LIGHT: STORY[LIGHT],
        "Sunny place | Sunny spot | Shady spot | Frame": [
            ["Place 1", "wall", "wall under the roof", "S1+9"], ["Place 2", "none: it rains", "", ""],
            ["place 3", "sand", "sand", "S3"]],
        MAGIC: [["String", "S2", "his hand", "red", "0.1, 0.1, 0.4", 60, "both"],
                ["Eye", "S9", "the eye", "gold", "0.1 0.1 0.4", 80, "-"]],
        "Effect | Look for": [["Dust", "windowDust"]]},
    8: {"Shot | Frames | Scene Block | Main move | Second move": [
            [f"S{i}", span, "ONE", *(["-", "-"] if i == 4 else ["he runs", "the sea"])] for i, span in enumerate(SPANS)],
        "Pause after | Seconds | What we see in it": [
            ["him Monday.", 1, "the door opens"], ["Monday.", 0.9, "she looks up"]],
        STILL: [["S4", "all", "he listens"], ["S5", "all", "she listens"], ["S6", "all", "all listen"]]},
}
WORDS = [w for i in range(30) for w in ("June saw him Monday." if i else "“Go now,” said Dad.").split()]
TIMES = [{"word": w, "start": i, "end": i + 1 - {39: .95, 79: .9, 100: .8}.get(i, 0)} for i, w in enumerate(WORDS)]


def put(tables: dict[str, list[list[object]]]) -> str:
    return "\n".join(f"| {head} |\n|{' --- |' * (head.count('|') + 1)}\n" + "".join(
        f"| {' | '.join(map(str, row))} |\n" for row in body) for head, body in tables.items())


def video(folder: Path, story: dict, cues: dict, plans: dict, more: str = "Rules: new\n\n") -> Path:
    for path, text in {"01_formula/beat-table.md": more + put(story), "02_script/Cue inventory.md": put(cues),
                       "02_script/spoken.txt": " ".join(WORDS), "03_audio/words.json": json.dumps(TIMES),
                       **{f"03_plans/{PLAN_NAMES[step]}": put(tables) for step, tables in plans.items()}}.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(text, encoding="utf-8")
    return folder


def counted(folder: Path) -> tuple[dict[str, dict], str]:
    found, said = count(folder, " ".join(WORDS), TIMES, SECONDS, plans=folder / "03_plans", fps=FPS)
    return {row["check"]: row for row in found}, "\n".join(said)


def run(*args: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-B", str(SCRIPTS / "plan_counts.py"), *map(str, args)],
                          capture_output=True, text=True)


def change(tables: dict, head: str, row: int, column: int, value: object, *more: int) -> None:
    name = next(name for name in tables if name.startswith(head))
    for index in (row, *more):
        tables[name][index][column] = value


# one number too few or too many for each check
MISSES = {
    "seen": lambda s, c, p: change(c, "ID", 0, 2, 1, 1, 2, 3, 4),
    "places": lambda s, c, p: change(s, "Place", 7, 2, "place 7"),
    "places-early": lambda s, c, p: change(s, "Place", 4, 1, 30.1, 5, 6),
    "places-wide": lambda s, c, p: change(s, "Place", 2, 3, "no"),
    "actions": lambda s, c, p: change(c, "ID", 10, 3, "-", 11, 12, 13),
    "hero-actions": lambda s, c, p: change(c, "ID", 10, 3, "June", *range(11, 30)),
    "action-run": lambda s, c, p: change(c, "ID", 5, 3, "-", 15, 25),
    "light-kinds": lambda s, c, p: change(p[7], "Light", 1, 2, "kind 0", 3, 5),
    "light-changes": lambda s, c, p: [change(p[7], "Light", row, 2, f"kind {row - 1}") for row in (1, 6)],
    "light-longest": lambda s, c, p: change(p[7], "Light", 13, 1, "1:34.9"),
    "seasons": lambda s, c, p: change(p[7], "Light", 10, 4, "wet sand"),
    "last-question": lambda s, c, p: change(s, "Last", 0, 1, "1:49.9"),
    "last-thing": lambda s, c, p: change(s, "Last", 0, 3, "C30+1.1"),
    "pauses-named": lambda s, c, p: change(p[8], "Pause", 1, 2, "-"),
    "still-shots": lambda s, c, p: p[8][STILL].append(["S7 to its middle", "1-20", "a hold"]),
    "second-move": lambda s, c, p: change(p[8], "Shot", 3, 4, "nothing"),
    "views": lambda s, c, p: change(p[7], "Shot", 3, 4, "above", 11, 19, 27),
    "middle-views": lambda s, c, p: change(p[7], "Shot", 0, 4, "middle", 1, 2, 8, 9, 10, 16),
    "cut-move": lambda s, c, p: change(p[7], "Shot", 3, 5, "body", 6, 9),
    "cut-nothing": lambda s, c, p: change(p[7], "Shot", 1, 5, "nothing", 2, 4, 5, 7),
    "star-things": lambda s, c, p: change(p[6], "Star", 2, 1, "elsewhere"),
    "star-parts": lambda s, c, p: change(p[6], "Star", 2, 6, 8),
    "waves": lambda s, c, p: change(p[6], "Water", 0, 2, "0.8 m"),
    "water-rows": lambda s, c, p: change(p[6], "Water", 1, 5, ""),
    "sunny-spots": lambda s, c, p: change(p[7], "Sunny", 0, 2, ""),
    "magic-rows": lambda s, c, p: change(p[7], "Magic", 1, 4, "0.1, 0.4"),
    "magic-sparks": lambda s, c, p: change(p[7], "Magic", 0, 5, 59, 1),
    "magic-stars": lambda s, c, p: p[7][MAGIC].extend(
        [["Nose", "S3", "nose", "red", "0.1, 0.1, 0.4", 60, end] for end in ("star", "glow")]),
    "effects": lambda s, c, p: change(p[7], "Effect", 0, 1, ""),
}
assert set(MISSES) <= set(LIMITS)
# other ways to miss a number, and what the message names
MORE = [
    ("star-things", lambda s, c, p: change(p[6], "Star", 2, 3, "-"), "star thing row for: Place 3"),
    ("star-things", lambda s, c, p: change(p[6], "Star", 4, 7, ""), "star thing row for: Place 5"),
    ("star-parts", lambda s, c, p: change(p[6], "Star", 1, 6, 8), "kinds of parts: Boat 1"),
    ("water-rows", lambda s, c, p: change(p[6], "Water", 1, 5, "-"), "without a job: Pool"),
    ("water-rows", lambda s, c, p: change(p[6], "Water", 0, 4, "–"), "without a job: Storm"),
    ("water-rows", lambda s, c, p: p[6].update({WATER: [["-"] * 6]}), "without a job: Lake"),
    ("magic-rows", lambda s, c, p: change(p[7], "Magic", 1, 3, "-"), "times: Eye"),
    ("second-move", lambda s, c, p: change(p[8], "Shot", 7, 4, "-"), "two moves: S7"),
    ("actions", lambda s, c, p: [change(c, "ID", row, 3, cell) for row, cell in
                                 enumerate(("none", "–", "nobody", "nothing"), 10)], ""),
    # a long dash and n/a fill no cell either
    ("actions", lambda s, c, p: [change(c, "ID", row, 3, cell) for row, cell in
                                 enumerate(("—", "n/a", "N/A", " — "), 10)], ""),
    ("second-move", lambda s, c, p: change(p[8], "Shot", 7, 4, "—"), "two moves: S7"),
    ("second-move", lambda s, c, p: change(p[8], "Shot", 7, 3, "n/a"), "two moves: S7"),
    ("pauses-named", lambda s, c, p: change(p[8], "Pause", 1, 2, "—"), "| June saw him Monday. | 0.90 |"),
    ("star-things", lambda s, c, p: change(p[6], "Star", 2, 3, "—"), "star thing row for: Place 3"),
    ("star-things", lambda s, c, p: change(p[6], "Star", 4, 7, "n/a"), "star thing row for: Place 5"),
    ("water-rows", lambda s, c, p: p[6].update({WATER: [["—"] * 6]}), "without a job: Lake"),
    ("light-kinds", lambda s, c, p: [change(p[7], "Light", row, 2, cell) for row, cell in ((1, "—"), (3, "n/a"), (5, "-"))], ""),
]
# what can't be read is refused, and the message says where it stands
REFUSED = [
    (lambda s, c, p: c.clear(), "| ID | Words | Seen | Acts |"),
    (lambda s, c, p: change(c, "ID", 2, 1, "June saw him"), "Words of C03"),
    (lambda s, c, p: change(c, "ID", 2, 0, "C02"), "the ID C02"),
    (lambda s, c, p: change(s, "Place", 3, 1, ""), "Starts of '4'"),
    (lambda s, c, p: change(p[6], "Water", 0, 3, "the storm"), "When of 'Storm'"),
    (lambda s, c, p: change(p[7], "Shot", 3, 4, "-"), "View of S3"),
    (lambda s, c, p: change(p[7], "Shot", 3, 5, ""), "Over the cut of S3"),
    (lambda s, c, p: change(p[8], "Still", 0, 0, "S4–S9"), "'S4–S9'"),
    (lambda s, c, p: change(p[8], "Still", 0, 0, "S04"), "'S04'"),
    (lambda s, c, p: change(p[8], "Still", 1, 2, "-"), "'S5'"),
    (lambda s, c, p: change(p[8], "Still", 1, 2, "—"), "'S5'"),
    # the finished film finds a hold only by all or by its film frames
    *((lambda s, c, p, cell=cell: change(p[8], "Still", 1, 1, cell), f"'S5' in {PLAN_NAMES[8]} is {cell!r}")
      for cell in ("S05+84–S05+96", "S05+84-96", "12", "0.5 s", "soon", "", "480-385")),
    # each phrase stands beside its own words: the first row that has moved is named
    (lambda s, c, p: change(c, "ID", 7, 4, "“Go now,” said Dad.", 9), "Spoken phrase of C08"),
    (lambda s, c, p: change(c, "ID", 0, 4, "June saw"), "Spoken phrase of C01"),
]

# words and sentences as the study counted them
assert [t for _, t in spoken('“Go on. Now!” he "said" so')] == [True, True, True, False, True, False]
assert [len(s) for s in sentences('"Where?" said Dad. I ran! “No…” I said. The end'.split())] == [3, 2, 3, 2]
assert [len(s) for s in sentences('“Run!” Mom shouted. “Now!” Grandpa Joe yelled. We ran.'.split())] == [3, 4, 2]
assert [len(s) for s in sentences('“Run!” Mom grabbed me. We ran. Mom shouted at us.'.split())] == [1, 3, 2, 4]
for text, seconds in (("C2", 4), ("C2+1.5", 5.5), ("0:12.5", 12.5), ("12.5", 12.5)):
    assert clock(text, {"C2": 4}, 20) == seconds
for text in ("C3", "soon", "0:21", "", "C2+"):
    try:
        clock(text, {"C2": 4}, 20)
    except ValueError:
        continue
    raise AssertionError(f"{text!r} is no time in this film")

with TemporaryDirectory() as root:
    root = Path(root).resolve()
    good, said = counted(video(root / "Good", STORY, CUES, PLANS))
    assert {k: r["value"] for k, r in good.items() if r["status"] != "pass"} == {}
    assert set(good) == set(MISSES) | {"talk"} and good["talk"]["value"] == 1.67 and not said, said
    for check, spoil in MISSES.items():
        parts = deepcopy((STORY, CUES, PLANS))
        spoil(*parts)
        found, said = counted(video(root / check, *parts))
        assert found[check]["status"] == ("miss" if LIMITS[check][3] is True else "note"), (check, found[check])
        assert [name for name, row in found.items() if row["status"] != "pass"] == [check], (check, found)
        if check == "pauses-named":
            assert f"{PLAN_NAMES[8]}:\n| June saw him Monday. | 0.90 |  |\n" in said, said
    for number, (check, spoil, named) in enumerate(MORE):
        parts = deepcopy((STORY, CUES, PLANS))
        spoil(*parts)
        found, said = counted(video(root / f"More {number}", *parts))
        assert [name for name, row in found.items() if row["status"] != "pass"] == [check] and named in said, (named, said)
    for number, (spoil, named) in enumerate(REFUSED):
        parts = deepcopy((STORY, CUES, PLANS))
        spoil(*parts)
        try:
            counted(video(root / f"Refused {number}", *parts))
        except ValueError as error:
            assert named in str(error), (named, error)
        else:
            raise AssertionError(f"{named} must be refused")
    # a closed ending asks no last question, but still shows a last thing
    story = deepcopy(STORY)
    change(story, "Last", 0, 0, "-")
    change(story, "Last", 0, 1, "-")
    found, _ = counted(video(root / "Closed", story, CUES, PLANS))
    assert (found["last-question"]["status"], found["last-thing"]["status"]) == ("note", "pass"), found

    loud = [{**row, "word": f"“{row['word']}”"} for row in TIMES]
    found, _ = count(root / "Good", " ".join(row["word"] for row in loud), loud, SECONDS)
    assert [row["check"] for row in found if row["status"] != "pass"] == ["action-run", "talk"], found

    # a missing table is a miss and names its headings, an empty one says there is nothing
    story, cues, plans = deepcopy((STORY, CUES, PLANS))
    cues["ID | Words | Seen | Acts | Spoken phrase"].pop(1)
    plans[8][STILL] = [["—", "–", "n/a"]]
    plans[6].pop(WATER)
    plans[7].pop(MAGIC)
    plans[7] = {name: body[:8] if name.startswith("Shot") else body for name, body in plans[7].items()}
    found, said = counted(video(root / "Gaps", story, cues, plans))
    assert all(found[check]["value"] is None for check in ("water-rows", "magic-rows", "magic-sparks", "magic-stars"))
    assert f"| {WATER} |" in said and "Words in no cue: 4–7 June saw him Monday." in said, said
    assert found["still-shots"]["value"] == 0 and "waves" not in found
    plans[7][MAGIC] = [["—"] * 7]
    found, _ = counted(video(root / "No magic", story, cues, plans))
    assert found["magic-rows"]["value"] == 0 and not {"magic-sparks", "magic-stars"} & set(found)
    assert "cut-move" not in found   # 7 cuts are too few to judge

    # the commands: a miss stops, a reason lets it pass, an older video is left alone
    out, words = root / "Good/qa/counts.json", root / "Good/03_audio/words.json"
    done = run("plans", root / "Good", "--words", words, "--json", out)
    assert done.returncode == 0, done.stdout + done.stderr
    data = json.loads(out.read_text())
    assert data == {"tool": "kreelux.plan_counts", "stage": "plans", "seconds": 120, "counts": [*good.values()]}
    done = run("story", root / "seen", "--seconds", 120, "--json", out)
    assert done.returncode == 1 and "[seen]" in done.stdout, done.stdout
    assert len(json.loads(out.read_text())["counts"]) == 14
    table = root / "seen/01_formula/beat-table.md"
    table.write_text(table.read_text() + "\n| Exception | Reason |\n| --- | --- |\n| seen | The joke is his face |\n")
    assert run("story", root / "seen", "--seconds", 120).returncode == 0
    assert "actions by the hero: 0 " in run("story", root / "Good", "--seconds", 120, "--hero", "Bob").stdout
    table.write_text("Rules: old\n")
    done = run("story", root / "seen", "--seconds", 120)
    assert done.returncode == 0 and "keeps the rules" in done.stdout, done
    assert run("plans", root / "Good", "--seconds", 120).returncode == 2   # pauses are counted in the voice
    # in a film over 240 seconds, and in a chapter of one, every number is only a note
    chapter = video(root / "Film/Film - Chapter 1", {}, CUES, {})
    for folder, seconds in ((root / "places", 241), (chapter, SECONDS)):
        assert {row["status"] for row in count(folder, " ".join(WORDS), TIMES, seconds)[0]} == {"pass", "note"}
    # and there a table that can't be read is told, but it stops no approval
    for folder, stops in ((video(root / "Film/Film - Chapter 2", STORY, {}, PLANS), False),
                          (video(root / "Short", STORY, {}, PLANS), True)):
        try:
            check_counts(folder / "03_plans", {"frame_count": SECONDS * FPS, "fps": FPS},
                         folder / "02_script/spoken.txt", folder / "03_audio/words.json", "Clyde")
        except ValueError as error:
            assert stops and "| ID | Words | Seen | Acts |" in str(error), error
        else:
            assert not stops
print("plan_counts tests passed")

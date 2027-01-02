"""Count a new video on paper, before anything is built, against the numbers of references/targets.md.

    python3 plan_counts.py story EPISODE --seconds 140        after the script: the cue list and the story table
    python3 plan_counts.py plans EPISODE --words WORDS.json   before the approval: these and plans 06 to 08

It reads the tables by their headings (references/targets.md) and exits 1 when a number is missed without a reason.
Without a voice the words are spread evenly over the planned seconds.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Dict, Optional

from production_blueprints import PLAN_NAMES
from targets import LIMITS, STORY, _read, episode, is_long, judge, lines, reasons, rows, tables, why
from validate_continuity import _frames

CUES = "02_script/Cue inventory.md"
SCRIPT = "02_script/spoken.txt"
PERSON = 1.7   # metres
Values = Dict[str, Optional[float]]
VIEWS = {"below", "above", "straight down", "through", "far", "close", "shoulder", "riding"}
CARRIES = {"body", "move", "thing", "nothing"}
TIME = re.compile(r"(?:(\d+):)?(\d+(?:\.\d+)?)|([A-Za-z]\w*)(?:\s*\+\s*(\d+(?:\.\d+)?))?")
PAUSE = "Pause after | Seconds | What we see in it"
STAR = ("Star thing | Where | Story mark | Wear | Shiny part | Stands on | Kinds of parts | "
        "Found on Poly Haven and Sketchfab")
SEA = "Water | Shot | Wave height | When | What it lifts | Mirror"
MAGIC = "Magic light | Shot | At | Colour | Up, hold, down | Sparks | Glow or star"
WATER = re.compile(r"\b(sea|ocean|water|river|lake|pool|flood)s?\b", re.IGNORECASE)
SAID = re.compile(r"[A-Z]\w* (?:[A-Z]\w* )?(?:said|asked|shouted|yelled|screamed|whispered|answered|replied)\b")


def clock(text: str, cues: dict[str, float], seconds: float) -> float:
    """C12, C12+1.5, 0:12.5 or 12.5 as seconds of the film."""
    found = TIME.fullmatch(text)
    if not found or (found[3] and found[3] not in cues):
        raise ValueError(f"Can't read the time {text!r}. Write C12, C12+1.5, 0:12.5 or 12.5. The cue needs words.")
    at = cues[found[3]] + float(found[4] or 0) if found[3] else 60 * int(found[1] or 0) + float(found[2])
    if at > seconds:
        raise ValueError(f"{text!r} lies after the end of the film at {seconds:g} s.")
    return at


def spoken(text: str) -> list[tuple[str, bool]]:
    """Every word as the aligner counts them, and whether somebody says it out loud."""
    found = []
    inside = False
    for token in text.split():
        talk = False
        for char in token:
            if char in "“”\"":
                inside = char == "“" or (char == '"' and not inside)
            elif char.isalnum():
                talk |= inside
        if any(char.isalnum() for char in token):
            found.append((token, talk))
    return found


def sentences(words: list[str]) -> list[range]:
    """The word numbers of each sentence. "Where?" said Dad. is one, and so is "Run!" Mom shouted."""
    found, start = [], 0
    for end, word in enumerate(words, 1):
        after = " ".join(words[end:end + 3])
        goes_on = re.match(r"[a-z]|I (said|asked)\b", after) or re.search(r"[”\"]$", word) and SAID.match(after)
        if not after or re.search(r"[.?!…]\W*$", word) and not goes_on:
            found.append(range(start, end))
            start = end
    return found


def _said(cell: str) -> str:
    """A cell in small letters. A dash or n/a says nothing."""
    text = cell.strip(" -–—").casefold()
    return "" if text == "n/a" else text


def _full(cell: str) -> bool:
    return _said(cell) not in ("", "no", "none", "nothing", "nobody")


def _names(cell: str) -> set[str]:
    return {name.strip().casefold() for name in cell.split(",") if _full(name)}


def _choice(row: dict[str, str], heading: str, allowed: set[str]) -> set[str]:
    chosen = {name.strip().casefold() for name in row[heading].split(",")} - {""}
    if not chosen or not chosen <= allowed:
        raise ValueError(f"{heading.capitalize()} of {row['shot']} is {row[heading]!r}. "
                         f"Choose from: {', '.join(sorted(allowed))}.")
    return chosen


def _number(cell: str) -> float:
    found = re.match(r"\d+(?:\.\d+)?", cell)
    return float(found[0]) if found else 0


def _wave(cell: str) -> float:
    found = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([mP])", cell)
    if not found:
        raise ValueError(f"Can't read the wave height {cell!r}. Write 0.9 m or 0.5 P.")
    return float(found[1]) * (PERSON if found[2] == "P" else 1)


def _share(part: int, whole: int) -> float | None:
    return 100 * part / whole if whole else None


class Paper:
    """The tables of one video, and what to say about them."""

    def __init__(self, texts: dict[str, str], seconds: float) -> None:
        self.texts, self.seconds = texts, seconds
        self.cues: dict[str, float] = {}
        self.said: list[str] = []

    def table(self, file: str, headings: str) -> list[dict[str, str]] | None:
        """Its rows, none when it only holds dashes, None when it isn't there."""
        heads = headings.split(" | ")
        if any({head.lower() for head in heads} <= set(have) for have, _ in tables(self.texts[file])):
            return [row for row in rows(self.texts[file], *heads) if any(map(_said, row.values()))]
        self.said.append(f"No table in {file} with | {headings} |")
        return None

    def when(self, row: dict[str, str], heading: str) -> float:
        try:
            return clock(row[heading], self.cues, self.seconds)
        except ValueError as error:   # what was said before may name the cause, such as a missing cue list
            raise ValueError("\n".join([f"{heading.capitalize()} of {next(iter(row.values()))!r}: {error}",
                                        *self.said])) from None

    def name(self, what: str, names: list[str]) -> int:
        """How many there are, and which."""
        if names:
            self.said.append(f"{what}: {', '.join(names)}")
        return len(names)

    def without(self, places: list[str], have: list[str], what: str) -> int:
        """How many places aren't in the list, and their names."""
        known = {place.casefold() for place in have}
        return self.name(f"No {what} for", [place for place in places if place.casefold() not in known])


def _cue_list(paper: Paper, text: list[tuple[str, bool]], words: list[dict[str, object]], hero: str) -> Values:
    marks: list[int | None] = [None] * len(text)
    acts: list[set[str]] = [set() for _ in text]
    marked = paper.table(CUES, "ID | Words | Seen | Acts")
    for row in rows(paper.texts[CUES], "ID", "Words"):
        span = re.fullmatch(r"(\d+)(?:\s*[-–]\s*(\d+))?", row["words"])
        if not span:
            if _full(row["words"]) and not row["words"].casefold().startswith("silent"):
                raise ValueError(f"Words of {row['id']} is {row['words']!r}. Write the numbers of its first and last word "
                                 f"in {SCRIPT}, counted from 0, such as 0-9, or silent.")
            continue
        first, last = int(span[1]), int(span[2] or span[1])
        if not first <= last < len(text):
            raise ValueError(f"{row['id']} covers the words {row['words']}, the script has 0–{len(text) - 1}.")
        if row["id"] in paper.cues:
            raise ValueError(f"Two rows of the cue list have the ID {row['id']}. Give each its own.")
        paper.cues[row["id"]] = float(words[first]["start"])
        phrase = re.split(r"…|\.\.\.", row.get("spoken phrase", ""))[0]   # the start is enough
        said, real = (re.findall(r"[^\W_]+", part.casefold())
                      for part in (phrase, " ".join(word for word, _ in text[first:])))
        if said != real[:len(said)]:
            raise ValueError(f"Spoken phrase of {row['id']} is {row['spoken phrase']!r}, but the words {row['words']} in "
                             f"{SCRIPT} are {' '.join(word for word, _ in text[first:last + 1])!r}.")
        if "seen" in row and "acts" in row:
            if row["seen"] not in ("0", "1", "2"):
                raise ValueError(f"Seen of {row['id']} is {row['seen']!r}. Write 2, 1 or 0.")
            for at in range(first, last + 1):
                marks[at] = max(marks[at] or 0, int(row["seen"]))
                acts[at] |= _names(row["acts"])
    talk = _share(sum(aloud for _, aloud in text), len(text))
    if marked is None:
        return {"talk": talk, **dict.fromkeys(("seen", "actions", "hero-actions", "action-run"))}
    bare = [at for at, mark in enumerate(marks) if mark is None]
    for first in (at for at in bare if at - 1 not in bare):
        last = next(at for at in range(first, len(text) + 1) if at not in bare)
        paper.said.append(f"Words in no cue: {first}–{last - 1} {' '.join(word for word, _ in text[first:last])}")
    done = []
    run = longest = 0
    for span in sentences([word for word, _ in text]):
        done.append(set().union(*(acts[at] for at in span)))
        run = run + 1 if done[-1] and not any(text[at][1] for at in span) else 0
        longest = max(longest, run)
    return {"seen": _share(marks.count(2), len(text)), "actions": 60 * sum(map(bool, done)) / paper.seconds,
            "hero-actions": sum(hero.casefold() in names for names in done), "action-run": longest, "talk": talk}


def _places(paper: Paper) -> tuple[Values, list[tuple[str, bool]]]:
    """The numbers, and each place once with its name and whether it is wide and outdoors."""
    places = paper.table(STORY, "Place | Starts | Where | Wide and outdoors")
    if places is None:
        return dict.fromkeys(("places", "places-early", "places-wide")), []
    seen: set[str] = set()
    fresh = []
    for row in places:
        known = {row["place"], row["where"].casefold()} - {""}
        if not known & seen:
            wide = row["wide and outdoors"].casefold().startswith("yes")
            fresh.append((paper.when(row, "starts"), row["where"], wide))
        seen |= known
    early = [wide for at, _, wide in fresh if at < 30]
    return ({"places": len(fresh), "places-early": len(early), "places-wide": sum(early)},
            [(name, wide) for _, name, wide in fresh])


def _lights(paper: Paper, file: str) -> Values:
    lights = paper.table(file, "Light | Starts | Kind | Where | What changes")
    if not lights:
        return dict.fromkeys(("light-kinds", "light-changes", "light-longest", "seasons"))
    looks = sorted(((paper.when(row, "starts"), row["kind"].casefold(), row["where"].casefold(),
                     _names(row["what changes"])) for row in lights), key=lambda look: look[0])
    starts = [0, *(b[0] for a, b in zip(looks, looks[1:]) if a[1] != b[1]), paper.seconds]
    seasons = 0
    for at, _, place, _ in looks:
        spot = [look for look in looks if look[2] == place and at <= look[0] <= at + 3]
        if len(set().union(*(look[3] for look in spot))) > 2:
            seasons = max(seasons, len({look[1] for look in spot}))
    return {"light-kinds": len({look[1] for look in looks if _full(look[1])}),
            "light-changes": 60 * (len(starts) - 2) / paper.seconds,
            "light-longest": max(b - a for a, b in zip(starts, starts[1:])), "seasons": seasons}


def _ending(paper: Paper) -> Values:
    last = paper.table(STORY, "Last question | Opens | New thing we see | On screen from")
    # a closed ending has a dash for the question
    return {check: paper.seconds - paper.when(last[-1], heading) if last and _full(last[-1][heading]) else None
            for check, heading in (("last-question", "opens"), ("last-thing", "on screen from"))}


def _pauses(paper: Paper, text: list[tuple[str, bool]], words: list[dict[str, object]]) -> Values:
    planned = [re.findall(r"\w+", row["pause after"].casefold()) for row in paper.table(PLAN_NAMES[8], PAUSE) or ()
               if _full(row["what we see in it"])]
    bare = []
    for at, (one, two) in enumerate(zip(words, words[1:]), 1):
        gap = float(two["start"]) - float(one["end"])
        if round(gap, 3) <= .8:
            continue
        before = re.findall(r"\w+", " ".join(word for word, _ in text[:at]).casefold())
        row = next((row for row in planned if row and before[-len(row):] == row), None)
        if row:
            planned.remove(row)   # one row, one pause
        else:
            bare.append(f"| {' '.join(word for word, _ in text[max(0, at - 4):at])} | {gap:.2f} |  |")
    if bare:
        paper.said += [f"Pauses to shorten, or to fill in under | {PAUSE} | in {PLAN_NAMES[8]}:", *bare]
    return {"pauses-named": len(bare)}


def _shots(paper: Paper, fps: float) -> Values:
    moves = paper.table(PLAN_NAMES[8], "Shot | Frames | Scene Block | Main move | Second move") or []
    still = paper.table(PLAN_NAMES[8], "Still shot or hold | Frames | Why")
    held = {}
    for row in still or () if moves else ():
        cell = row["still shot or hold"]
        named = [move["shot"] for move in moves if re.search(rf"(?<!\w){re.escape(move['shot'])}(?!\w)", cell)]
        if len(named) != 1 or not _full(row["why"]):
            raise ValueError(f"Still shot or hold {cell!r} in {PLAN_NAMES[8]}: give each one its own row, with its ID "
                             "from the shot table and why it is still.")
        held[named[0]] = row["frames"].casefold()
        if held[named[0]] != "all":
            try:
                _frames(row["frames"])
            except ValueError:   # the finished film would not find it
                raise ValueError(f"Frames of still shot or hold {cell!r} in {PLAN_NAMES[8]} is {row['frames']!r}. Write all, or "
                                 "the first and the last film frame of the hold, such as 800-812.") from None
    bare = [row["shot"] for row in moves for first, last in [_frames(row["frames"])]
            if last + 1 - first > 2 * fps and held.get(row["shot"]) != "all"
            and not (_full(row["main move"]) and _full(row["second move"]))]
    shots = paper.table(PLAN_NAMES[7], "Shot | Frames | Scene Block | View | Over the cut") or []
    views = [_choice(row, "view", VIEWS | {"middle"}) for row in shots]
    cuts = [_choice(row, "over the cut", CARRIES) for row in shots[1:]]
    values = {
        "still-shots": None if still is None else _share(len(held), len(moves)),
        "second-move": paper.name("Shots over 2 s without two moves", bare) if moves else None,
        "views": len(set().union(*views) - {"middle"}) if views else None,
        "middle-views": _share(sum("middle" in shot and 1 / len(shot) for shot in views), len(views))}
    if len(cuts) > 7:
        values["cut-move"] = _share(sum("move" in cut for cut in cuts), len(cuts))
        values["cut-nothing"] = _share(sum(not cut - {"nothing"} for cut in cuts), len(cuts))
    return values


def _world(paper: Paper, places: list[tuple[str, bool]]) -> Values:
    six, seven = PLAN_NAMES[6], PLAN_NAMES[7]
    values: Values = {}
    stars = paper.table(six, STAR)
    near = [row for row in stars or () if row["star thing"].casefold() != "far"]
    *told, looked = STAR.lower().split(" | ")   # "nothing" is an answer to what the search found
    bare = [row for row in near if not (all(_full(row[head]) for head in told) and _said(row[looked]))]
    values["star-things"] = None if stars is None or not places else paper.without(
        [name for name, _ in places], [row["where"] for row in stars if row not in bare], "full star thing row")
    values["star-parts"] = min((_number(row["kinds of parts"]) for row in near), default=None)
    few = LIMITS["star-parts"][1]
    paper.name(f"Fewer than {few} kinds of parts",
               [row["star thing"] for row in near if _number(row["kinds of parts"]) < few])

    wet = [name for name, _ in places]
    wet += [row[head] for row in rows(paper.texts[seven], "Light", "Kind", "Where") for head in ("kind", "where")]
    wet += [row["prop id"].replace("_", " ") for row in rows(paper.texts[six], "Scene Block", "Prop ID")]
    if any(map(WATER.search, wet)) or rows(paper.texts[six], *SEA.split(" | ")):
        water = paper.table(six, SEA)
        lifts = [row for row in water or () if _full(row["wave height"]) and _full(row["when"])]
        bare = [row["water"] for row in water or ()
                if not (_number(row["mirror"]) or row in lifts and _full(row["what it lifts"]))]
        if water == []:   # dashes say there is none, a place called Lake says there is
            bare = [name for name, _ in places if WATER.search(name)]
        values["water-rows"] = None if water is None else paper.name("Water without a job", bare)
        for row in lifts:
            paper.when(row, "when")
        if lifts:
            values["waves"] = min(_wave(row["wave height"]) for row in lifts)

    sunny = paper.table(seven, "Sunny place | Sunny spot | Shady spot | Frame")
    values["sunny-spots"] = None if sunny is None or not places else paper.without(
        [name for name, wide in places if wide],
        [row["sunny place"] for row in sunny if re.match(r"none: *\w", row["sunny spot"], re.IGNORECASE)
         or all(_full(row[head]) for head in ("sunny spot", "shady spot", "frame"))], "sunny and shady spot")

    magic = paper.table(seven, MAGIC)
    values["magic-rows"] = None if magic is None else paper.name("Magic lights without place, colour or times", [
        row["magic light"] for row in magic if not (_full(row["at"]) and _full(row["colour"]) and len(
            re.findall(r"\d*\.?\d+", row["up, hold, down"])) == 3)])
    if magic != []:   # a table of dashes: no magic in this film
        values["magic-sparks"] = max((_number(row["sparks"]) for row in magic or ()), default=None)
        values["magic-stars"] = None if magic is None else sum(_full(row["glow or star"]) for row in magic)

    effects = rows(paper.texts[six], "Effect", "Look for") or paper.table(seven, "Effect | Look for") or []
    values["effects"] = sum(_full(row["effect"]) and _full(row["look for"]) for row in effects)
    return values


def count(folder: Path, script: str, words: list[dict[str, object]], seconds: float, hero: str = "Clyde",
          plans: Path | None = None, fps: float = 24) -> tuple[list[dict[str, object]], list[str]]:
    """The judged numbers of the story, with `plans` also those of the plans, and what to say about them."""
    text = spoken(script)
    if len(text) != len(words):
        raise ValueError(f"The script has {len(text)} words, the words file {len(words)}. Align the voice again.")
    texts = {STORY: _read(folder / STORY), CUES: _read(folder / CUES)}
    if plans:
        texts.update({name: _read(plans / name) for name in PLAN_NAMES.values()})
    paper = Paper(texts, seconds)
    values = _cue_list(paper, text, words, hero)   # first, because the times count from its cues
    numbers, places = _places(paper)
    values.update({**numbers, **_lights(paper, PLAN_NAMES[7] if plans else STORY), **_ending(paper)})
    if plans:
        values.update({**_pauses(paper, text, words), **_shots(paper, fps), **_world(paper, places)})

    let = reasons(folder)
    found = [judge(check, None if values[check] is None else round(values[check], 2), let, is_long(folder, seconds))
             for check in LIMITS if check in values]
    if any(row["status"] == "miss" for row in found):
        paper.said.append("Change what is missed, or give the reason in an | Exception | Reason | table "
                          "(references/targets.md).")
    return found, paper.said


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("stage", choices=("story", "plans"))
    parser.add_argument("episode", type=Path)
    length = parser.add_mutually_exclusive_group(required=True)
    length.add_argument("--words", type=Path, help="the aligned words of the voice")
    length.add_argument("--seconds", type=float, help="the planned length, before there is a voice")
    parser.add_argument("--hero", default="Clyde", help="the hero's name in the Acts column")
    parser.add_argument("--json", type=Path, help="write the numbers here")
    args = parser.parse_args()
    if args.stage == "plans" and not args.words:
        parser.error("plans needs --words, because pauses are counted in the voice")
    try:
        folder = episode(args.episode)
        if folder is None:
            raise ValueError(f"{args.episode} is no episode folder.")
        age, reason = why(folder)
        if age == "old":
            print(f"{folder.name} keeps the rules it began with: {reason}. Nothing was counted.")
            return
        plans, fps = None, 24.0
        script = (folder / SCRIPT).read_text(encoding="utf-8-sig")
        if args.words:
            words = json.loads(args.words.read_text(encoding="utf-8-sig"))
            seconds = float(words[-1]["end"])
        else:
            seconds = args.seconds
            total = len(spoken(script))
            words = [{"start": seconds * at / total, "end": seconds * (at + 1) / total} for at in range(total)]
        if args.stage == "plans":
            plans = folder / "03_plans"
            rate = rows(_read(plans / PLAN_NAMES[4]), "Approved FPS")
            shots = rows(_read(plans / PLAN_NAMES[7]), "Shot", "Frames", "Scene Block")
            if not rate or not shots:
                raise ValueError(f"{PLAN_NAMES[4]} needs an Approved FPS and {PLAN_NAMES[7]} a shot table with Frames.")
            fps = float(rate[0]["approved fps"].lower().removesuffix("fps"))
            seconds = (_frames(shots[-1]["frames"])[1] + 1 - _frames(shots[0]["frames"])[0]) / fps
        found, said = count(folder, script, words, seconds, args.hero, plans, fps)
        if args.json:
            data = {"tool": "kreelux.plan_counts", "stage": args.stage, "seconds": round(seconds, 3), "counts": found}
            args.json.parent.mkdir(parents=True, exist_ok=True)
            args.json.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError, IndexError, ZeroDivisionError) as error:
        parser.exit(1, f"Plans not counted: {error}\n")
    print("\n".join([lines(found), *said]))
    raise SystemExit(any(row["status"] == "miss" for row in found))


if __name__ == "__main__":
    main()

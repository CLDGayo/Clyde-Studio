"""The targets of references/targets.md, which videos they are for, and the tables and written reasons in a video's plans.

    python3 targets.py EPISODE     prints new or old, and why

A video begun since START follows references/targets.md. An older one keeps the rules it began with, so the new checks
leave it alone, except the three that page names under Older videos. The line "Rules: new" or "Rules: old" in
01_formula/beat-table.md settles it either way. A file outside any episode counts as new.
"""

from __future__ import annotations

import argparse
import re
from datetime import datetime
from pathlib import Path

from production_blueprints import PLAN_NAMES, TABLE_DIVIDER, _visible_markdown

START = datetime(2026, 12, 31, 22, 36)
FOLDERS = ("01_formula", "02_script", "03_audio", "03_plans")
WORK = ("04_three", "05_output", "11_finish", "qa")   # a copy of the plans in there is no video of its own
STORY = "01_formula/beat-table.md"
LOG = "qa/review_log.md"
# a line of its own; "Rules: old maps come alive" is a rule of the story
SETTLED = re.compile(r"^[ \t>*_`-]*rules[*_]*[ \t]*:[ \t*_`]*(new|old)[*_`]*(?:[ \t]*$|[.,;:].*$|[ \t]+[(–—-].*$)",
                     re.IGNORECASE | re.MULTILINE)
CELL = re.compile(r"(?<!\\)\|")
LONG = 240   # seconds

# check: (what is counted, at least, at most, where the work stops). True: at the target itself. A number: only beyond it,
# because one of his three videos misses the target or it was measured roughly. False: never, because only one of them
# reaches it or it was measured too loosely.
LIMITS: dict[str, tuple[str, float | None, float | None, bool | float]] = {
    # 1 the voice's words are in the picture, in many places
    "seen": ("words we see while we hear them, %", 85, None, True),
    "places": ("places", 8, None, True),
    "places-early": ("places before 0:30", 5, None, 4),
    "places-wide": ("of these, wide and outdoors", 3, None, True),
    "actions": ("actions a minute", 12, None, 7),
    "hero-actions": ("actions by the hero", 10, None, 7),
    "action-run": ("actions in a row without talk", 8, None, 3),
    "talk": ("words that are talk, %", None, 20, True),
    # 2 the picture never stops
    "still-shots": ("still shots, %", None, 10, True),
    "second-move": ("shots over 2 s without two moves", None, 0, True),
    "camera-moves": ("time the camera moves, %", 85, None, True),
    "stopped": ("time the whole picture stands still, %", None, 2, True),
    "longest-stop": ("longest stop of the picture, s", None, .5, True),
    "hero-moves": ("time the hero moves while on screen, %", 60, None, False),
    "pose": ("longest pose, s", None, 2.5, False),
    # 3 the view behind the people is full
    "world-fullest": ("things in the fullest view", 30, None, True),
    "world-rings": ("of these in each of near, middle and far", 5, None, True),
    "world-wide": ("things in the emptiest other wide view", 20, None, True),
    "world-far-views": ("two-second views that open far", 2, None, True),
    "world-50p": ("film with something we know beyond 50 P, %", 55, None, 50),
    "world-300p": ("film with something beyond 300 P or open sea, %", 35, None, 25),
    "world-rise": ("rise of the land behind the people, degrees", 15, None, 9),
    "world-high": ("longest view from 6 m or higher, s", 1.5, None, True),
    # 4 the shade is dark
    "sunny-spots": ("sunny places without two marked spots", None, 0, True),
    "shade": ("sun against shade, times", 4, None, 2),
    "shade-sunset": ("light against shade on the ground at sunset, times", 4, None, 2),
    "shade-room": ("best-lit against darkest part of a room, times", 8, None, True),
    # 5 a pause needs something to see
    "pauses-named": ("pauses over 0.8 s with nothing planned", None, 0, True),
    "pauses": ("pauses over 0.4 s", None, 23, True),
    "pause-seconds": ("seconds of pause", None, 14, True),
    "long-pauses": ("pauses over 1 s", None, 2, True),
    "all-still": ("time voice, people and camera all rest, s", None, .5, True),
    # 6 light and weather change
    "light-kinds": ("kinds of light", 12, None, 8),
    "light-changes": ("changes of light a minute", 6, None, 4),
    "light-longest": ("longest time in one light, s", None, 25, 62),
    "seasons": ("looks of one place within 3 s", 4, None, False),
    "rain": ("rain streaks in the picture", 45, None, True),
    "snow": ("flakes in the picture above the captions", 60, None, 30),
    "wet-ground": ("change of the ground from dry to wet or white, of 255", 30, None, 25),
    # 7 magic lights up what is round it
    "magic-rows": ("magic lights without place, colour and times", None, 0, True),
    "magic-stars": ("moments with a glow and star", None, 2, True),
    "magic-light": ("light on what is beside it, times", 2, None, True),
    "magic-sparks": ("sparks", 60, None, True),
    "spark-life": ("life of the sparks, s", None, .8, 1),
    "glow": ("width of the glow, times the thing", 3, None, True),
    "star": ("width of the star, picture heights", .12, None, False),
    # 8 water has a job
    "water-rows": ("water without wave, time, load or mirror", None, 0, True),
    "waves": ("lowest story wave, m", .85, None, True),
    "mirror": ("clear mirror in the water, 0 to 1", .6, None, .2),
    "edge": ("colour steps at the water's edge", None, 5, 7),
    # 9 one star thing in each place
    "star-things": ("places without a star thing", None, 0, True),
    "star-parts": ("kinds of parts on the plainest star thing", 9, None, 6),
    "wear": ("change of lightness over its main side", 2, None, False),
    # 10 cuts happen while something moves
    "views": ("kinds of view, of 8", 7, None, True),
    "middle-views": ("plain middle views, % of all views", None, 40, True),
    "cut-move": ("cuts with a move that goes on, %", 25, None, False),
    "cut-nothing": ("cuts with nothing that goes on, %", None, 15, False),
    # 11 the sound is never empty
    "sound-empty": ("seconds with nothing under the voice", None, 0, True),
    "swell": ("rise of the music at the biggest moment, dB", 10, None, False),
    # 12 planned effects are there
    "effects": ("effects listed with what to look for", 1, None, True),
    # 13 the end opens a new danger and still moves
    "last-question": ("the last question opens, s before the end", None, 10, False),
    "last-thing": ("the last new thing is seen for, s", 3, None, True),
    "ending": ("seconds after the last word", None, 1.1, 2.2),
    "end-moves": ("stopped time in the last second, s", None, 0, True),
    # 14 rooms have dust and full shelves
    "dust": ("dust specks in a room", 30, None, False),
    "shelf": ("things on a big shelf", 60, None, True),
}


def episode(path: str | Path) -> Path | None:
    """The video's folder: the nearest one round `path` that holds a script, a story table or plans."""
    here = Path(path).expanduser().resolve()
    homes = [p for p in (here, *here.parents) if any((p / name).is_dir() for name in FOLDERS)]
    return next((home for home in homes if not any(
        home != outer and home.is_relative_to(outer) and home.relative_to(outer).parts[0] in WORK for outer in homes)), None)


def why(path: str | Path) -> tuple[str, str]:
    """("new" or "old", the reason in words)."""
    folder = episode(path)
    if folder is None:
        return "new", "it is not inside an episode folder"
    homes = [folder.parent, folder] if _chapter(folder) else [folder]
    for home in homes:
        if found := SETTLED.search(_read(home / STORY)):
            return found[1].lower(), f"{STORY} says so"
    stats = [(home / name).stat() for home in homes for name in FOLDERS if (home / name).is_dir()]
    begun = datetime.fromtimestamp(min(min(s.st_mtime, getattr(s, "st_birthtime", s.st_mtime)) for s in stats))
    return "old" if begun < START else "new", f"it was begun on {begun:%Y-%m-%d}"


def is_new(path: str | Path) -> bool:
    return why(path)[0] == "new"


def _chapter(folder: Path) -> bool:
    return folder.name.startswith(f"{folder.parent.name} - Chapter ")


def is_long(path: str | Path, seconds: float) -> bool:
    """A film over LONG, or a chapter of one. The limits come from Shorts, so there they are only notes."""
    folder = episode(path)
    return seconds > LONG or bool(folder and _chapter(folder))


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig") if path.is_file() else ""


def tables(text: str) -> list[tuple[tuple[str, ...], list[dict[str, str]]]]:
    """Every Markdown table as (its headings, its rows by heading), all headings in lower case. Code and comments don't count."""
    lines = [line.strip() if active else "" for line, active in _visible_markdown(text)]
    found: list[tuple[tuple[str, ...], list[dict[str, str]]]] = []
    inside = False
    for line, after in zip(lines, [*lines[1:], ""]):
        if not line.startswith("|"):
            inside = False
        elif not TABLE_DIVIDER.fullmatch(line):
            cells = [cell.strip().replace("\\|", "|") for cell in CELL.split(line[1:].removesuffix("|"))]
            if inside:   # first, because a row of dashes under it looks like a divider
                heads, rows = found[-1]
                rows.append(dict(zip(heads, [*cells, *[""] * len(heads)])))
            elif TABLE_DIVIDER.fullmatch(after):
                found.append((tuple(cell.lower() for cell in cells), []))
                inside = True
    return found


def rows(text: str, *headings: str) -> list[dict[str, str]]:
    """The rows of every table that has all these headings, without the empty ones."""
    want = {heading.lower() for heading in headings}
    return [row for heads, body in tables(text) if want <= set(heads) for row in body if any(row.values())]


def story(folder: Path) -> str:
    return _read(folder / STORY)


def plan(folder: Path, step: int) -> str:
    return _read(folder / "03_plans" / PLAN_NAMES[step])


def reasons(folder: Path) -> dict[str, str]:
    """What the video may miss, by check: the | Exception | Reason | tables in its story table, plans and review log."""
    texts = [story(folder), *(plan(folder, step) for step in PLAN_NAMES), _read(folder / LOG)]
    return {row["exception"].strip("` ").lower(): row["reason"] for text in texts for row in rows(text, "Exception", "Reason")
            if len(row["reason"].split()) > 2}


def judge(check: str, value: float | None, let: dict[str, str] | None = None, soft: bool = False) -> dict[str, object]:
    """One counted number against its limits. None means there was nothing to count. A reason lets a miss pass."""
    what, low, high, stop = LIMITS[check]
    target = high if low is None else low

    def inside(edge: float) -> bool:
        return value is not None and (value <= edge if low is None else value >= edge)

    met = inside(target)
    stops = not soft and stop is not False and not inside(target if stop is True else stop)
    reason = None if met else (let or {}).get(check)
    status = "pass" if met else "excused" if reason else "miss" if stops else "note"
    return dict(check=check, what=what, value=value, low=low, high=high, stop=stop, status=status, reason=reason)


def lines(found: list[dict[str, object]]) -> str:
    """The numbers for a person to read. A miss ends with the word to use in the Exception table."""
    out = []
    for row in found:
        low = row["low"] is not None
        limits = f"at least {row['low']:g}" if low else f"at most {row['high']:g}"
        if not isinstance(row["stop"], bool):
            limits += f", stops {'below' if low else 'above'} {row['stop']:g}"
        value = "nothing found" if row["value"] is None else f"{row['value']:g}"
        end = f"  [{row['check']}]" if row["status"] == "miss" else f"  because: {row['reason']}" if row["reason"] else ""
        out.append(f"{row['status']:8}{row['what']}: {value} ({limits}){end}")
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("episode", type=Path)
    print("{}: {}".format(*why(parser.parse_args().episode)))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Move every planned shot to the same words in a new voice take, before the plans are approved."""

import argparse
import json
import math
import re
from bisect import bisect_right
from difflib import SequenceMatcher
from pathlib import Path

from production_blueprints import PLAN_NAMES, RECEIPT_NAME, STORY_PLAN, _audio_duration, _sha256
from targets import STORY, episode, is_new
from validate_continuity import _frames, _rows

# Numbers that would silently keep the old timing: frame 340, at 340, | 340 |, 1-352, 0:14, 12.40-13.10 s
ROW = re.compile(r"^([ \t]*\|[ \t]*)([^|\n]+?)([ \t]*\|[ \t]*)([^|\n]+?)(?=[ \t]*\|)", re.MULTILINE)
LEFTOVER = re.compile(r"\bframes? \d+|\b(?:at|from|to|until|by|and) \d{2,}\b|\|\s*\d{2,}\s*(?=\|)|\b\d+\s*[-–]\s*\d{2,}\b"
                      r"|\b\d+:[0-5]\d\b|\b\d+\.\d+\s*[-–]\s*\d+\.\d+\s*s\b")
SECONDS = re.compile(r"\|\s*\d+\.\d+\s*(?=\|)")  # | 12.5 | in the tables of a new video


def time_map(old, new, old_end, new_end):
    """Map old seconds to new seconds through every word both takes share, in order."""
    def key(row):
        return re.sub(r"\W", "", row["word"].casefold())

    points = [(0.0, 0.0)]
    for i, j, size in SequenceMatcher(None, [*map(key, old)], [*map(key, new)], autojunk=False).get_matching_blocks():
        for a, b in zip(old[i:i + size], new[j:j + size]):
            points += [(a["start"], b["start"]), (a["end"], b["end"])]
    if len(points) < len(old):
        raise ValueError("The takes share less than half of their words. Plan the new script instead of moving the old shots.")
    points.append((max(old_end, points[-1][0]), max(new_end, points[-1][1])))
    xs = [x for x, _ in points]

    def convert(t):
        i = min(max(bisect_right(xs, t), 1), len(points) - 1)
        (x0, y0), (x1, y1) = points[i - 1], points[i]
        return y1 if x1 <= x0 else y0 + (y1 - y0) * (min(max(t, x0), x1) - x0) / (x1 - x0)
    return convert


def retime(folder, old, new, old_duration, duration, fps):
    """Return the new Frames cell for every old one, and one report row per shot."""
    current = {"plans": {name: _sha256(folder / name) for name in PLAN_NAMES.values()}}
    tables = {step: [(row[0], row[1]) for row in _rows(folder, step, current)] for step in (4, 7, 8)}
    shots = [(shot, *_frames(cell)) for shot, cell in tables[7]]
    first, last = shots[0][1], shots[-1][2]
    if last - first + 1 != math.ceil(old_duration * fps):
        raise ValueError(f"The shots cover {last - first + 1} frames, but the old take has {math.ceil(old_duration * fps)} "
                         f"at {fps} fps. Pass the take and FPS these plans were timed to.")
    convert = time_map(old, new, (last - first + 1) / fps, float(duration))
    end = first + math.ceil(duration * fps)

    def move(frame):  # frame is where something starts; one past the last frame maps to the new end
        if frame <= first or frame > last:
            return first if frame <= first else end
        at = (frame - first) / fps
        # Frames are rounded, so a cut on a word can sit just before it. Follow the word, not the gap.
        at = min((row["start"] for row in old if abs(row["start"] - at) * fps <= .5), key=lambda s: abs(s - at), default=at)
        return first + round(convert(at) * fps)

    def spoken(rows, start, stop):
        return [row["word"] for row in rows if start <= first + row["start"] * fps + .5 < stop]

    report = []
    for shot, start, stop in shots:
        a, b = move(start), move(stop + 1)
        before, after = stop + 1 - start, b - a
        notes = ["GONE"] if after < 1 else ["shorter"] * (after < before * .8) + ["longer"] * (after > before * 1.25)
        if spoken(old, start, stop + 1) != spoken(new, a, b):
            notes.append("words changed")
        report.append((shot, f"{start}-{stop}", f"{a}-{b - 1}", before / fps, after / fps, ", ".join(notes)))
    cells = {}
    for step, rows in tables.items():
        for name, cell in rows:
            start, stop = _frames(cell)
            cells[step, name, cell] = f"{move(start)}-{move(stop + 1) - 1}"
    return cells, report


def fill(text, step, cells):
    """Put the new value in the Frames cell of every row that names this shot or block and its old range."""
    return ROW.sub(lambda row: "".join(row.group(1, 2, 3)) + cells.get((step, row[2], row[4]), row[4]), text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("plans-dir", "old-words", "old-audio", "new-words", "new-audio"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--fps", type=int, default=24)
    parser.add_argument("--write", action="store_true", help="change the Frames columns; without it only report")
    args = parser.parse_args()
    try:
        folder = args.plans_dir.expanduser().resolve()
        if args.write and (folder / RECEIPT_NAME).exists():
            raise ValueError(f"These plans are approved. Move the shots in a copy without {RECEIPT_NAME}, show the user, then refresh the approval.")
        # The plans name their take, so a second run or a wrong old take can't move the shots twice.
        swaps = [(args.old_words.name, args.new_words.name), (args.old_audio.name, args.new_audio.name)]
        named = (folder / PLAN_NAMES[7]).read_text(encoding="utf-8")
        for was, now in swaps:
            if was == now:
                raise ValueError(f"Both takes are called {was}. Give the new take its own file name.")
            if was not in named:
                raise ValueError(f"{PLAN_NAMES[7]} doesn't name {was}. Pass the take in its Locked inputs table.")
        old, new = (json.loads(path.expanduser().read_text(encoding="utf-8-sig")) for path in (args.old_words, args.new_words))
        old_duration, duration = (_audio_duration(path.expanduser().resolve()) for path in (args.old_audio, args.new_audio))
        cells, report = retime(folder, old, new, old_duration, duration, args.fps)
        for shot, before, after, seconds, now, notes in report:
            print(f"{shot:8} {before:>11} -> {after:<11} {seconds:6.2f}s -> {now:6.2f}s  {notes}".rstrip())
        print(f"New take: {float(duration):.3f} s, {math.ceil(duration * args.fps)} frames.")
        if any("GONE" in row[-1] for row in report):
            raise ValueError("A shot lost all its time. Drop it or merge it in the plans first. Nothing was changed.")
        home = episode(folder)   # a copy of the plans has no story table: there the old voice decides
        ready, new_video = {}, is_new(folder if home and (home / STORY).is_file() else args.old_words)
        for step, name in [*PLAN_NAMES.items(), (0, STORY_PLAN)]:
            path = folder / name
            text = path.read_text(encoding="utf-8") if path.is_file() else ""
            handled = fill(text, step, dict.fromkeys(cells, "-"))
            found = [str(n) for n, line in enumerate(handled.splitlines(), 1)
                     if LEFTOVER.search(line) or new_video and SECONDS.search(line)]
            if found:
                print(f"Old times left to check by hand in {name}, lines {', '.join(found)}")
            if step:
                moved = fill(text, step, cells) if step in (4, 7, 8) else text
                for was, now in swaps:
                    moved = moved.replace(was, now)
                ready[path] = moved
        if args.write:
            try:
                for path, text in ready.items():
                    path.write_text(text, encoding="utf-8")
            except OSError as error:
                parser.exit(1, f"Only some plans were moved. Restore all five before running again: {error}\n")
            print("Frames columns updated in plans 4, 7 and 8, and the take's file names in all five.")
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Shots not moved: {error}\n")


if __name__ == "__main__":
    main()

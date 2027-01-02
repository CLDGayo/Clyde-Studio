"""Check linked Step 4–8 tables before presenting the five plans for approval."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import targets
from production_blueprints import PLAN_NAMES, STORY_PLAN, TABLE_DIVIDER, _visible_markdown, inspect_blueprints


HEADERS = {
    4: ("Scene Block", "Frames", "Cast IDs", "Prop IDs"),
    5: ("Scene Block", "Character ID"),
    6: ("Scene Block", "Prop ID"),
    7: ("Shot", "Frames", "Scene Block", "Cue IDs"),
    8: ("Shot", "Frames", "Scene Block", "Cue IDs", "Cast IDs", "Prop IDs"),
}


def _rows(folder, step, reviewed):
    """Use the active implementation table, ignoring examples and revision history."""
    name = PLAN_NAMES[step]
    raw = (folder / name).read_bytes()
    if hashlib.sha256(raw).hexdigest() != reviewed["plans"][name]:
        raise ValueError(f"{name} changed during review. Validate again.")
    header = HEADERS[step]
    in_plan = False
    in_table = False
    found = False
    lines = [line.strip() if active else "" for line, active in
             _visible_markdown(raw.decode("utf-8-sig"))]
    for number, line in enumerate(lines, 1):
        if line.startswith(("## ", "# ")):
            in_plan = line == "## What TO DO"
        if not in_plan or not line.startswith("|"):
            in_table = False
            continue
        if TABLE_DIVIDER.fullmatch(line):
            continue
        cells = tuple(cell.strip() for cell in line[1:].removesuffix("|").split("|"))
        if number < len(lines) and TABLE_DIVIDER.fullmatch(lines[number]):
            in_table = cells[:len(header)] == header
        elif in_table:
            if len(cells) < len(header) or not all(cells[:len(header)]):
                raise ValueError(f"{name} line {number} has missing continuity fields.")
            found = True
            yield cells[:len(header)]
    if not found:
        raise ValueError(f"{name} needs rows under What TO DO starting with | {' | '.join(header)} |")


def _ids(value):
    if value == "-":
        return set()
    parts = [part.strip() for part in value.split(",")]
    if any(part in {"", "-"} for part in parts) or len(parts) != len(set(parts)):
        raise ValueError(f"Invalid or duplicate IDs in {value!r}")
    return set(parts)


def _frames(value):
    match = re.fullmatch(r"(\d+)\s*[-–]\s*(\d+)", value)
    if not match or int(match[1]) > int(match[2]):
        raise ValueError(f"Expected inclusive frames such as 1-24, got {value!r}")
    return int(match[1]), int(match[2])


def check_continuity(folder, reviewed, first_frame):
    """Join the block rosters and compare both shot timelines to the approved duration."""
    if first_frame < 0:
        raise ValueError("The first frame must be nonnegative.")
    blocks = {}
    for block, frames, cast, props in _rows(folder, 4, reviewed):
        if block == "-" or block in blocks:
            raise ValueError(f"Invalid or duplicate Scene Block {block!r} in Step 4.")
        blocks[block] = (_frames(frames), _ids(cast), _ids(props))
        overlap = blocks[block][1] & blocks[block][2]
        if overlap:
            raise ValueError(f"Scene Block {block} reuses cast IDs for props: {sorted(overlap)}.")

    for step, column in ((5, 1), (6, 2)):
        roster = {}
        for block, entity in _rows(folder, step, reviewed):
            if block not in blocks:
                raise ValueError(f"Step {step} uses unknown Scene Block {block}.")
            roster.setdefault(block, set()).update(_ids(entity))
        absent = blocks.keys() - roster.keys()
        if absent:
            raise ValueError(f"Step {step} omits Scene Blocks {sorted(absent)}. Use '-' for an empty roster.")
        for block, entries in roster.items():
            difference = entries ^ blocks[block][column]
            if difference:
                raise ValueError(f"Steps 4 and {step} disagree in {block} on {sorted(difference)}.")

    shots = {}
    spans = {}
    expected = first_frame
    for shot, frames, block, cues in _rows(folder, 7, reviewed):
        start, end = _frames(frames)
        if shot == "-" or shot in shots or start != expected or block not in blocks:
            raise ValueError(f"Check Step 7 shot {shot}, block {block} and expected start {expected}.")
        shots[shot] = ((start, end), block, _ids(cues))
        spans[block] = (spans.get(block, (start, end))[0], end)
        expected = end + 1
    if expected != first_frame + reviewed["frame_count"]:
        raise ValueError("Step 7 shots must cover the complete locked narration, including holds.")
    for block, (limits, _, _) in blocks.items():
        if spans.get(block) != limits:
            raise ValueError(f"Steps 4 and 7 disagree on the first or last frame of {block}.")

    remaining = iter(shots)
    for shot, frames, block, cues, cast, props in _rows(folder, 8, reviewed):
        if next(remaining, None) != shot or shots[shot] != (_frames(frames), block, _ids(cues)):
            raise ValueError(f"Steps 7 and 8 disagree on shot order, frames, block or cues at {shot}.")
        _, actors, objects = blocks[block]
        missing = (_ids(cast) - actors) | (_ids(props) - objects)
        if missing:
            raise ValueError(f"Step 8 shot {shot} references undeclared IDs in {block}: {sorted(missing)}.")
    missing_shot = next(remaining, None)
    if missing_shot:
        raise ValueError(f"Step 8 omits shot {missing_shot}.")


def check_counts(folder: Path, reviewed: dict, script: Path, words: Path, hero: str) -> None:
    """Count a new video's plans. A missed number without a written reason blocks them, but never a long film."""
    from plan_counts import count  # it needs _frames from this file

    home = targets.episode(folder)
    if home is None or not targets.is_new(home):
        return
    seconds = reviewed["frame_count"] / reviewed["fps"]
    try:
        found, said = count(home, script.read_text(encoding="utf-8-sig"), json.loads(words.read_text(encoding="utf-8-sig")),
                            seconds, hero, folder, reviewed["fps"])
    except ValueError as error:
        if not targets.is_long(home, seconds):
            raise
        print(f"Not counted: {error}", file=sys.stderr)
        return
    text = "\n".join([targets.lines(found), *said])
    if any(row["status"] == "miss" for row in found):
        raise ValueError(f"a number is missed.\n{text}")
    print(text, file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("plans-dir", "script", "audio", "words"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--fps", required=True)
    parser.add_argument("--first-frame", type=int, default=1)
    parser.add_argument("--hero", default="Clyde", help="the hero's name in the Acts column of the cue list")
    args = parser.parse_args()
    try:
        folder = args.plans_dir.expanduser().resolve()
        reviewed = inspect_blueprints(folder, args.script, args.audio, args.words, args.fps)
        check_continuity(folder, reviewed, args.first_frame)
        check_counts(folder, reviewed, args.script, args.words, args.hero)
        print(json.dumps(reviewed, ensure_ascii=False, indent=2))
        if "story_plan" not in reviewed:
            print(f"Note: no {STORY_PLAN!r} in {folder}. A new video needs it before approval.", file=sys.stderr)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Blueprint continuity blocked: {error}\n")


if __name__ == "__main__":
    main()

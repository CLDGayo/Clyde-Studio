#!/usr/bin/env python3
"""Validate post-narration plans and record a personal or delegated approval."""

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import wave
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from tempfile import NamedTemporaryFile


PLAN_NAMES = {
    4: "04_project_setup_plan.md",
    5: "05_characters_cast_plan.md",
    6: "06_location_world_plan.md",
    7: "07_lighting_camera_fx_plan.md",
    8: "08_animation_continuity_plan.md",
}
RECEIPT_NAME = "blueprint_approval.json"
STORY_PLAN = "Whole story plan.md"
STORY_WORDS = re.compile(r"^\s*[-*+]\s+\*\*Words:\*\*(.*)$", re.MULTILINE)
SCHEMA_VERSION = 1
REQUIRED_SECTIONS = ("What TO DO", "What NOT TO DO")
INPUT_KEYS = ("script", "narration", "words")
ATX_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*)")
SETEXT_HEADING = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
TABLE_DIVIDER = re.compile(r"^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)+\|?\s*$")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)")
HTML_LITERAL = re.compile(r"^ {0,3}<(pre|script|style|textarea)(?=[\s>/]|$)", re.IGNORECASE)
WORD = re.compile(r"[\w]+(?:['’\-][\w]+)*")
ALIGNMENT_SAMPLE = Fraction(1, 16_000)


def _require_file(path):
    path = Path(path).expanduser().resolve()
    if not path.is_file():
        raise ValueError(f"Required file is missing: {path}")
    return path


def _sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_json(path, **kwargs):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"), **kwargs)
    except (ValueError, OSError) as error:
        raise ValueError(f"Cannot read JSON from {path}: {error}") from error


def _visible_markdown(text):
    """Separate active section headings from literal code and hidden comments."""
    fence = None
    in_comment = False
    literal_tag = None
    for raw in text.splitlines():
        if fence is not None:
            closing = FENCE.fullmatch(raw)
            if (closing and closing[1].startswith(fence)
                    and not closing[2].strip()):
                fence = None
                yield "", False
            else:
                yield raw, False
            continue

        if literal_tag is not None:
            if f"</{literal_tag}>" in raw.casefold():
                literal_tag = None
            yield "", False
            continue

        # A fence opener takes precedence over comment-like text in its info string.
        if not in_comment:
            opening = FENCE.fullmatch(raw)
            if opening and (opening[1][0] == "~" or "`" not in opening[2]):
                fence = opening[1]
                yield "", False
                continue
            opening_html = HTML_LITERAL.match(raw)
            if opening_html:
                tag = opening_html[1].casefold()
                if f"</{tag}>" not in raw.casefold():
                    literal_tag = tag
                yield "", False
                continue

        visible = []
        while raw:
            if in_comment:
                _, end, raw = raw.partition("-->")
                if not end:
                    break
                in_comment = False
            else:
                prefix, start, raw = raw.partition("<!--")
                visible.append(prefix)
                in_comment = bool(start)
        yield "".join(visible), True


def _validate_plan(path):
    lines = list(_visible_markdown(path.read_text(encoding="utf-8-sig")))
    headings = []
    index = 0
    while index < len(lines):
        line, allow_heading = lines[index]
        atx = ATX_HEADING.fullmatch(line) if allow_heading else None
        setext = None
        if allow_heading and index + 1 < len(lines) and lines[index + 1][1]:
            setext = SETEXT_HEADING.fullmatch(lines[index + 1][0])
        if atx:
            title = re.sub(r"[ \t]+#+[ \t]*$", "", atx[2]).strip()
            headings.append((index, index + 1, len(atx[1]), title))
        elif setext and line.strip() and not line.startswith(("    ", "\t", "- ", "+ ", "* ", ">")):
            level = 1 if setext[1].startswith("=") else 2
            headings.append((index, index + 2, level, line.strip()))
            index += 1
        index += 1

    sections = {}
    for title in REQUIRED_SECTIONS:
        matches = [(i, body, level) for i, (_, body, level, name) in enumerate(headings)
                   if name == title]
        if len(matches) != 1:
            raise ValueError(f"{path.name} needs exactly one '{title}' Markdown section.")
        sections[title] = matches[0]
    if len({level for _, _, level in sections.values()}) != 1:
        raise ValueError(f"{path.name} needs separate peer headings for 'What TO DO' and 'What NOT TO DO'.")

    heading_lines = {line for start, body, _, _ in headings for line in range(start, body)}
    for title, (index, body, level) in sections.items():
        end = next((start for start, _, next_level, _ in headings[index + 1:] if next_level <= level),
                   len(lines))
        content = (lines[i][0] for i in range(body, end) if i not in heading_lines and not (
            "|" in lines[i][0] and lines[i][1] and i + 1 < end and lines[i + 1][1]
            and TABLE_DIVIDER.fullmatch(lines[i + 1][0])
        ))
        if not any(any(char.isalnum() for char in line) for line in content):
            raise ValueError(f"{path.name} has an empty '{title}' section.")


def _approved_fps(value):
    if type(value) not in (int, float, str):
        raise ValueError("Approved FPS must be a finite positive number.")
    try:
        fps = float(value)
    except (ValueError, OverflowError) as error:
        raise ValueError("Approved FPS must be a finite positive number.") from error
    if not math.isfinite(fps) or fps <= 0:
        raise ValueError("Approved FPS must be a finite positive number.")
    return int(fps) if fps.is_integer() else fps


def _audio_duration(path):
    if path.suffix.casefold() in {".wav", ".wave"}:
        try:
            with wave.open(str(path), "rb") as recording:
                count, rate = recording.getnframes(), recording.getframerate()
                if count and rate:
                    recording.setpos(count - 1)
                    if len(recording.readframes(1)) != recording.getsampwidth() * recording.getnchannels():
                        raise ValueError(f"Truncated audio data in {path}")
                    return Fraction(count, rate)
        except (EOFError, wave.Error):
            pass  # Compressed and extended WAV variants can use the decoder below.

    # The decoded sample count excludes MP3 encoder delay and gapless padding.
    command = [
        "ffprobe", "-v", "error", "-select_streams", "a:0", "-show_frames", "-show_streams",
        "-show_entries", "stream=sample_rate:frame=nb_samples", "-of", "json", str(path),
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=True, timeout=60)
        if result.stderr.strip():
            raise ValueError(result.stderr.strip())
        probe = json.loads(result.stdout)
        rate = int(probe["streams"][0]["sample_rate"])
        count = sum(int(frame["nb_samples"]) for frame in probe["frames"])
        if rate > 0 and count > 0:
            return Fraction(count, rate)
    except FileNotFoundError as error:
        raise ValueError("Install ffprobe to measure decoded MP3 or extended WAV duration.") from error
    except (subprocess.SubprocessError, ValueError, TypeError, KeyError, IndexError) as error:
        raise ValueError(f"Cannot measure decoded narration duration from {path}: {error}") from error
    raise ValueError(f"No decoded audio samples in {path}")


def _timestamps(script, words_path, duration):
    expected = WORD.findall(script.read_text(encoding="utf-8-sig").casefold())
    if not expected:
        raise ValueError(f"No spoken words in the locked script: {script}")
    rows = _read_json(words_path, parse_float=Decimal)
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"Expected a nonempty array of aligned words in {words_path}")
    previous_end = Fraction(0)
    spoken = []
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict) or not isinstance(row.get("word"), str) or not row["word"].strip():
            raise ValueError(f"Aligned word {index} is missing its spoken text in {words_path}")
        values = (row.get("start"), row.get("end"))
        if any(type(value) not in (int, Decimal) or not Decimal(value).is_finite() for value in values):
            raise ValueError(f"Aligned word {index} has invalid timestamps in {words_path}")
        start, end = map(Fraction, values)
        # The aligner's 16 kHz decode can round the final endpoint up by one sample.
        latest_end = duration + ALIGNMENT_SAMPLE if index == len(rows) else duration
        if not (previous_end <= start < min(end, duration) and end <= latest_end):
            raise ValueError(f"Aligned word {index} is out of order or outside the narration in {words_path}")
        previous_end = end
        spoken.append(row["word"])
    if WORD.findall(" ".join(spoken).casefold()) != expected:
        raise ValueError("The aligned words do not match the locked spoken script.")


def _check_story_plan(path, script):
    """The page the user reads must hold every spoken word, in order."""
    shown = WORD.findall(" ".join(STORY_WORDS.findall(path.read_text(encoding="utf-8-sig"))).casefold())
    spoken = WORD.findall(script.read_text(encoding="utf-8-sig").casefold())
    if shown != spoken:
        at = next((i for i, pair in enumerate(zip(shown, spoken)) if pair[0] != pair[1]), min(len(shown), len(spoken)))
        raise ValueError(f"{path.name} differs from the script at word {at + 1}: "
                         f"{' '.join(shown[at:at + 6]) or 'nothing'!r} instead of {' '.join(spoken[at:at + 6]) or 'nothing'!r}")


def inspect_blueprints(plans_dir, script, narration, words, fps=24):
    """Read and validate the five plans and their locked inputs without recording approval."""
    folder = Path(plans_dir).expanduser().resolve()
    inputs = {key: _require_file(path) for key, path in zip(INPUT_KEYS, (script, narration, words))}
    plans = {name: _require_file(folder / name) for name in PLAN_NAMES.values()}
    story_plan = folder / STORY_PLAN  # absent from episodes approved before 2026-12-26
    files = set(inputs.values()) | set(plans.values()) | ({story_plan} if story_plan.is_file() else set())
    digests = {path: _sha256(path) for path in files}
    for path in plans.values():
        _validate_plan(path)
    fps = _approved_fps(fps)
    duration = _audio_duration(inputs["narration"])
    _timestamps(inputs["script"], inputs["words"], duration)
    if story_plan in digests:
        _check_story_plan(story_plan, inputs["script"])
    if any(_sha256(path) != digest for path, digest in digests.items()):
        raise ValueError("A plan or locked input changed while the blueprint gate was reading it. Review again.")
    bundle = {
        "schema_version": SCHEMA_VERSION,
        "fps": fps,
        "frame_count": math.ceil(duration * Fraction(str(fps))),
        "duration_seconds": str(duration),
        "inputs": {key: {"path": os.path.relpath(path, folder), "sha256": digests[path]}
                   for key, path in inputs.items()},
        "plans": {name: digests[path] for name, path in plans.items()},
        **({"story_plan": digests[story_plan]} if story_plan in digests else {}),
    }
    snapshot = json.dumps(bundle, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return {**bundle, "reviewed_digest": hashlib.sha256(snapshot.encode("utf-8")).hexdigest()}


def validate_goal_review(record, reviewed_digest):
    """Check a delegated decision against the reviewed artifact. The coordinator checks goal authority."""
    fields = {"goal", "reviewer", "reason", "reviewed_digest"}
    if (not isinstance(record, dict) or set(record) != fields
            or any(not isinstance(value, str) or not value.strip() for value in record.values())):
        raise ValueError("Goal review requires exactly goal, reviewer, reason and reviewed_digest as nonempty strings.")
    if re.search(r"\b(user|human|reserved)\b", record["reviewer"].replace("_", " "), re.IGNORECASE):
        raise ValueError("Goal review must identify a delegated reviewer. Keep personal decisions separate.")
    if not _is_digest(reviewed_digest) or record["reviewed_digest"] != reviewed_digest:
        raise ValueError("Goal review does not match the reviewed digest.")


def approve_blueprints(plans_dir, script, narration, words, fps=24, *, reviewed_digest,
                       approved_by="user", goal_review=None):
    """Record the reviewed bundle with the named approval source."""
    folder = Path(plans_dir).expanduser().resolve()
    receipt = inspect_blueprints(folder, script, narration, words, fps)
    if receipt["reviewed_digest"] != reviewed_digest:
        raise ValueError("The blueprint bundle differs from the reviewed digest. Share the revised plans before recording approval.")
    receipt["approved_by"] = approved_by
    if goal_review is not None:
        receipt["goal_review"] = goal_review
    _check_receipt_schema(receipt, folder / RECEIPT_NAME)
    target = folder / RECEIPT_NAME
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder, delete=False) as temp:
        temporary_path = Path(temp.name)
        try:
            json.dump(receipt, temp, ensure_ascii=False, indent=2, allow_nan=False)
            temp.write("\n")
            temp.close()
            os.replace(temporary_path, target)
        finally:
            temporary_path.unlink(missing_ok=True)
    return target


def _is_digest(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _check_receipt_schema(data, path):
    if (not isinstance(data, dict) or type(data.get("schema_version")) is not int
            or data["schema_version"] != SCHEMA_VERSION or data.get("approved_by") not in ("user", "goal")
            or not _is_digest(data.get("reviewed_digest"))):
        raise ValueError(f"Invalid blueprint approval receipt: {path}")
    if data["approved_by"] == "goal":
        if "user" in data or "reserved" in data:
            raise ValueError(f"Goal approval cannot include a personal or reserved decision: {path}")
        validate_goal_review(data.get("goal_review"), data["reviewed_digest"])
    elif "goal_review" in data:
        raise ValueError(f"User approval cannot include a delegated goal review: {path}")
    fps = data.get("fps")
    frame_count = data.get("frame_count")
    duration = data.get("duration_seconds")
    try:
        if type(fps) not in (int, float) or type(frame_count) is not int or not isinstance(duration, str):
            raise ValueError("Invalid timing fields")
        duration = Fraction(duration)
        if duration <= 0 or frame_count != math.ceil(duration * Fraction(str(_approved_fps(fps)))):
            raise ValueError("Inconsistent frame count and duration")
    except (ValueError, ZeroDivisionError) as error:
        raise ValueError(f"Invalid timing in blueprint approval receipt {path}: {error}") from error

    plans = data.get("plans")
    if (not isinstance(plans, dict) or set(plans) != set(PLAN_NAMES.values())
            or not all(_is_digest(digest) for digest in plans.values())):
        raise ValueError(f"Receipt must bind all five required plans: {path}")
    inputs = data.get("inputs")
    if (not isinstance(inputs, dict) or set(inputs) != set(INPUT_KEYS) or any(
            not isinstance(record, dict) or not isinstance(record.get("path"), str)
            or not record["path"].strip() or not _is_digest(record.get("sha256"))
            for record in inputs.values())):
        raise ValueError(f"Receipt must bind the locked script, narration, and word timestamps: {path}")


def verify_approval(receipt, *, script=None, narration=None, words=None, fps=None, frame_count=None):
    """Reject a missing, malformed, stale, or mismatched blueprint approval receipt."""
    path = _require_file(receipt)
    data = _read_json(path)
    _check_receipt_schema(data, path)
    if fps is not None and _approved_fps(fps) != data["fps"]:
        raise ValueError(f"Production FPS does not match the blueprint approval in {path}")
    if frame_count is not None and (type(frame_count) is not int or frame_count != data["frame_count"]):
        raise ValueError(f"Production frame count does not match the blueprint approval in {path}")

    folder = path.parent
    approved_paths = {}
    for key, expected_path in zip(INPUT_KEYS, (script, narration, words)):
        record = data["inputs"][key]
        approved_path = _require_file(folder / record["path"])
        approved_paths[key] = approved_path
        if _sha256(approved_path) != record["sha256"]:
            raise ValueError(f"Stale blueprint approval. The locked {key} changed: {approved_path}")
        if expected_path is not None and _sha256(_require_file(expected_path)) != record["sha256"]:
            raise ValueError(f"Production {key} does not match the blueprint approval in {path}")
    for name, digest in data["plans"].items():
        plan = _require_file(folder / name)
        if _sha256(plan) != digest:
            raise ValueError(f"Stale blueprint approval. Review the changed plan with the user: {plan}")

    page = folder / STORY_PLAN
    if data.get("story_plan") != (_sha256(page) if page.is_file() else None):
        raise ValueError(f"Stale blueprint approval. The whole story plan was added, changed or removed: {page}")
    current = inspect_blueprints(folder, **approved_paths, fps=data["fps"])
    if (current["reviewed_digest"] != data["reviewed_digest"] or current["plans"] != data["plans"]
            or current["duration_seconds"] != data["duration_seconds"]
            or any(current["inputs"][key]["sha256"] != data["inputs"][key]["sha256"] for key in INPUT_KEYS)):
        raise ValueError(f"Stale or inconsistent blueprint approval: {path}")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("validate", "approve"):
        command = commands.add_parser(name)
        command.add_argument("--plans-dir", required=True, type=Path)
        command.add_argument("--script", required=True, type=Path)
        command.add_argument("--audio", required=True, type=Path)
        command.add_argument("--words", required=True, type=Path)
        command.add_argument("--fps", default=24)
        if name == "approve":
            command.add_argument("--approved-by", choices=("user", "goal"), required=True,
                                 help="Name the approval source for the reviewed plans")
            command.add_argument("--goal-review", type=Path, help="JSON evidence required only for delegated approval")
            command.add_argument("--reviewed-digest", required=True, help="Use the digest shown by validate before review")
    commands.add_parser("verify").add_argument("--receipt", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.command == "verify":
            print(json.dumps(verify_approval(args.receipt), indent=2, ensure_ascii=False))
        elif args.command == "validate":
            validated = inspect_blueprints(args.plans_dir, args.script, args.audio, args.words, args.fps)
            print(json.dumps(validated, indent=2, ensure_ascii=False))
        else:
            if (args.approved_by == "goal") != (args.goal_review is not None):
                parser.error("Supply --goal-review exactly when using --approved-by goal")
            record = _read_json(_require_file(args.goal_review)) if args.goal_review is not None else None
            print(approve_blueprints(args.plans_dir, args.script, args.audio, args.words, args.fps,
                                     reviewed_digest=args.reviewed_digest, approved_by=args.approved_by,
                                     goal_review=record))
    except (ValueError, OSError) as error:
        parser.exit(1, f"Blueprint gate blocked: {error}\n")


if __name__ == "__main__":
    main()

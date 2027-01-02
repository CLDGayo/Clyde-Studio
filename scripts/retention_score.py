"""Calculate Kreelux editorial points and timing diagnostics without changing a take."""

from __future__ import annotations

import argparse
import json
import math
import sys
from fractions import Fraction
from pathlib import Path

WEIGHTS = {
    "hook": 10,
    "world": 6,
    "storytelling": 9,
    "curiosity": 8,
    "character": 7,
    "emotion": 8,
    "progression": 8,
    "payoff": 9,
    "visual": 6,
    "camera": 5,
    "animation": 6,
    "narration": 5,
    "audio": 4,
    "ending": 5,
    "originality": 4,
}
PLAYBACK = {"visual", "camera", "animation", "narration", "audio"}
CRITICAL = {"storytelling", "ending", "originality"}
CREDIT = {"pass": 1, "warning": 0.5, "fail": 0}
COUNTED = ("seen", "places", "actions", "talk")


def score(
    stage: str, revision: str, ratings: dict[str, str | None], counted: list[dict[str, object]] | None = None
) -> dict[str, object]:
    """Unassessed criteria contribute neither points nor available weight. A missed count rules out a pass."""
    if stage not in ("script", "cut") or not isinstance(revision, str) or not revision.strip():
        raise ValueError("Supply script or cut and the reviewed revision.")
    if not isinstance(ratings, dict) or ratings.keys() - WEIGHTS.keys():
        raise ValueError("Use an object keyed by the 15 scorecard IDs.")
    earned = 0.0
    possible = 0
    failed = set()
    for key, weight in WEIGHTS.items():
        rating = ratings.get(key)
        if rating is None:
            continue
        if not isinstance(rating, str) or rating not in CREDIT:
            raise ValueError(f"Use pass, warning, fail or null for {key}.")
        if stage == "script" and key in PLAYBACK:
            raise ValueError(f"Leave {key} unrated until playback.")
        earned += weight * CREDIT[rating]
        possible += weight
        if rating == "fail":
            failed.add(key)

    verdict = "partial"
    if possible == 100:
        if earned < 70 or failed & CRITICAL:
            verdict = "fail"
        elif earned < 85 or failed:
            verdict = "warning"
        else:
            verdict = "warning" if any(row["status"] == "miss" for row in counted or ()) else "pass"
    return {
        "rubric": "kreelux-editorial-v1",
        "stage": stage,
        "revision": revision.strip(),
        "ratings": {k: ratings.get(k) for k in WEIGHTS},
        "earned": earned,
        "possible": possible,
        "total": earned if possible == 100 else None,
        "verdict": verdict,
        **({"counted": counted} if counted else {}),
    }


def _counted(path: Path) -> list[dict[str, object]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    counts = data.get("counts", ()) if isinstance(data, dict) and data.get("tool") == "kreelux.plan_counts" else ()
    rows = [row for row in counts if row.get("check") in COUNTED]
    if len(rows) != len(COUNTED):
        raise ValueError(f"{path} doesn't hold the numbers of plan_counts.py.")
    return rows


def _time(value: object) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (float, int))
        or not math.isfinite(value)
        or value < 0
    ):
        raise ValueError("Use finite, nonnegative seconds.")
    return value


def pace(
    words: list[dict[str, object]],
    seconds: float | Fraction,
    events: list[float] | None = None,
    turn: float | None = None,
    climax: float | None = None,
) -> dict[str, object]:
    """Use full duration for comparable bands. Event times come from the beat table."""
    exact = seconds if isinstance(seconds, Fraction) else Fraction(str(_time(seconds)))
    duration = _time(float(exact))
    if not duration or not isinstance(words, list) or not words:
        raise ValueError("Supply a positive duration and nonempty word alignment.")
    bands = (0, 10, 35, 70, 90, 100)
    bounds = [float(exact * x / 100) for x in bands]
    # Apply the planner's 16 kHz sample allowance before converting to float.
    final_limit = float(exact + Fraction(1, 16_000))
    counts = [0] * (len(bands) - 1)
    previous_end = 0.0
    for index, row in enumerate(words, 1):
        word = row.get("word") if isinstance(row, dict) else None
        if not isinstance(word, str) or not word.strip():
            raise ValueError("Expected word, start and end for each aligned word.")
        start, end = _time(row.get("start")), _time(row.get("end"))
        limit = final_limit if index == len(words) else duration
        if not (previous_end <= start < min(end, duration) and end <= limit):
            raise ValueError("Use ordered word times within the approved runtime.")
        previous_end = end
        for band, right in enumerate(bounds[1:]):
            if start < right:
                counts[band] += 1
                break
    result: dict[str, object] = {
        "seconds": duration,
        "wpm_by_runtime_pct": {
            f"{left}-{right}": round(count * 6000 / (duration * (right - left)), 1)
            for left, right, count in zip(bands, bands[1:], counts)
        },
    }
    if events:
        times = [0, *map(_time, events), duration]
        if times != sorted(times):
            raise ValueError("Supply chronological development times within the runtime.")
        pairs = list(zip(times, times[1:]))
        result["longest_gap_s"] = round(max(b - a for a, b in pairs), 3)
        result["review_intervals_s"] = [[a, b] for a, b in pairs if round(b - a, 3) > 12]
    if turn is not None or climax is not None:
        if turn is None or climax is None:
            raise ValueError("Supply --turn and --climax together, or omit both.")
        if not _time(turn) <= _time(climax) <= duration:
            raise ValueError("Use a reversal followed by the climax within the runtime.")
        result["turn_to_climax_s"] = round(climax - turn, 3)
        result["turn_to_climax_pct"] = round(100 * (climax - turn) / duration, 1)
    return result


def _unique_rows(items: list[tuple[str, object]]) -> dict[str, object]:
    ratings = {}
    for key, value in items:
        if key in ratings:
            raise ValueError(f"Duplicate rating for {key}.")
        ratings[key] = value
    return ratings


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="stage", required=True)
    for stage in ("script", "cut"):
        grading = commands.add_parser(stage, help="Read a JSON object of editorial ratings from stdin.")
        grading.add_argument("--revision", required=True, help="Script hash or reviewed cut identifier")
        grading.add_argument("--counts", type=Path, help="What plan_counts.py wrote with --json")
    timing = commands.add_parser("pace", help="Read aligned words and optional story times in seconds.")
    timing.add_argument("words", type=Path)
    timing.add_argument(
        "--seconds", required=True, help="Full runtime in seconds or the receipt's duration_seconds fraction"
    )
    timing.add_argument("--events", nargs="+", type=float, help="Ordered development times in seconds")
    timing.add_argument("--turn", type=float, help="Selected reversal in seconds, paired with --climax")
    timing.add_argument("--climax", type=float, help="Decisive moment in seconds, paired with --turn")
    args = parser.parse_args()
    try:
        if args.stage == "pace":
            words = json.loads(args.words.read_text(encoding="utf-8"))
            result = pace(words, Fraction(args.seconds), args.events, args.turn, args.climax)
        else:
            counted = _counted(args.counts) if args.counts else None
            result = score(args.stage, args.revision, json.load(sys.stdin, object_pairs_hook=_unique_rows), counted)
            if args.stage == "script" and not counted:
                print("Note: a new video needs --counts with the numbers of plan_counts.py story.", file=sys.stderr)
    except (ValueError, OSError, ZeroDivisionError, OverflowError) as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()

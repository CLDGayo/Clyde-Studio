# /// script
# requires-python = ">=3.10"
# dependencies = ["faster-whisper>=1.2,<2", "numpy"]
# ///
"""Align English narration against its plain spoken script with faster-whisper.

Write one row per script word, with start and end in recording seconds.
Choose a fresh output filename for each take. Review suggested spelling matches.
"""

import argparse
import json
import os
import subprocess
import sys
from dataclasses import replace
from difflib import SequenceMatcher
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
from faster_whisper import WhisperModel
from faster_whisper.transcribe import Word

SAMPLE_RATE = 16_000
SMALL_NUMBERS = (
    "zero one two three four five six seven eight nine ten eleven twelve "
    "thirteen fourteen fifteen sixteen seventeen eighteen nineteen"
).split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()


def decode_audio(path: Path) -> np.ndarray:
    command = [
        "ffmpeg", "-nostdin", "-v", "error", "-i", str(path.resolve()),
        "-map", "0:a:0", "-ac", "1", "-ar", str(SAMPLE_RATE),
        "-c:a", "pcm_f32le", "-f", "f32le", "pipe:1",
    ]
    pcm = subprocess.run(command, stdout=subprocess.PIPE, check=True).stdout
    if not pcm:
        raise ValueError(f"No audio samples in {path}")
    return np.frombuffer(pcm, dtype="<f4")


def word_key(word: str) -> str:
    token = word.strip().casefold().strip("()[]{}\"'“”‘’?!,:;").rstrip(".")
    if any(c.isdigit() for c in token):
        # A date, fraction or decimal must keep the punctuation that gives it meaning.
        if not (token.isascii() and token.isdigit() and len(token) <= 2):
            return token
        number = int(token)
        if number < 20:
            return SMALL_NUMBERS[number]
        tens, ones = divmod(number, 10)
        return TENS[tens - 2] + (SMALL_NUMBERS[ones] if ones else "")
    return "".join(c for c in token if c.isalnum())


def voiced_span(audio: np.ndarray, anchor: float, left: float, right: float):
    """Recover a zero-width ASR timestamp only inside a distinct burst of speech."""
    frame = SAMPLE_RATE // 100  # 10 ms
    first = round(max(left, anchor - 0.75) * SAMPLE_RATE)
    last = round(min(right, anchor + 0.75) * SAMPLE_RATE)
    count = (last - first) // frame
    center = (round(anchor * SAMPLE_RATE) - first) // frame
    if not 0 <= center < count:
        return None
    frames = audio[first:first + count * frame].reshape(count, frame)
    rms = np.sqrt(np.mean(frames ** 2, axis=1))
    quiet = rms < max(0.003, 0.08 * float(rms.max()))
    before = np.flatnonzero(quiet[:center])
    after = np.flatnonzero(quiet[center:])
    if quiet[center] or not before.size or not after.size:
        return None
    start = first + (int(before[-1]) + 1) * frame
    end = first + (center + int(after[0])) * frame
    return start / SAMPLE_RATE, end / SAMPLE_RATE


def timed_words(audio: np.ndarray, words: list[Word]) -> list[Word]:
    duration = len(audio) / SAMPLE_RATE
    result = []
    for index, word in enumerate(words):
        start, end = word.start, min(word.end, duration)
        if start == end and 0 <= start < duration:
            left = result[-1].end if result else 0.0
            right = words[index + 1].start if index + 1 < len(words) else duration
            span = voiced_span(audio, start, left, min(right, duration))
            if span:
                start, end = span
        if 0 <= start < end:
            result.append(replace(word, start=start, end=end))
        else:
            print(f"Review discarded ASR word {word.word.strip()!r} at "
                  f"{word.start:.2f}–{word.end:.2f}s: no usable timestamp.", file=sys.stderr)
    return result


def align(script: list[str], heard: list[Word]) -> tuple[list[dict], list[str]]:
    script_keys = [word_key(w) for w in script]
    heard_keys = [word_key(w.word) for w in heard]
    matcher = SequenceMatcher(None, script_keys, heard_keys, autojunk=False)
    rows = []
    missed = []
    for op, start, stop, audio_start, audio_stop in matcher.get_opcodes():
        if op == "equal":
            for spelling, timing in zip(script[start:stop], heard[audio_start:audio_stop]):
                rows.append({"word": spelling, "start": timing.start, "end": timing.end})
            continue
        if op == "insert":
            for word in heard[audio_start:audio_stop]:
                print(f"Review extra speech at {word.start:.2f}s: {word.word.strip()}", file=sys.stderr)
            continue
        if op == "replace" and stop == start + 1:
            # Between matching runs, a single word can have a different spelling
            # (woolly/wooly) or be split by Whisper (downhill/down hill).
            target = script_keys[start]
            candidate = "".join(heard_keys[audio_start:audio_stop])
            if candidate == target or (
                audio_stop == audio_start + 1 and min(len(target), len(candidate)) >= 3
                and not any(c.isdigit() for c in target + candidate)
                and SequenceMatcher(None, target, candidate).ratio() >= 0.72
            ):
                if candidate != target:
                    recognized = heard[audio_start]
                    print(f"Review spelling at {recognized.start:.2f}s: "
                          f"{recognized.word.strip()!r} matched to {script[start]!r}.", file=sys.stderr)
                rows.append({"word": script[start], "start": heard[audio_start].start,
                             "end": heard[audio_stop - 1].end})
                continue
        missed.extend(script[start:stop])
    return rows, missed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path, help="Narration recording readable by FFmpeg")
    parser.add_argument("--script", type=Path, required=True, help="UTF-8 spoken text without markup")
    parser.add_argument("--output", type=Path, required=True, help="New JSON file in an existing directory")
    parser.add_argument("--model", default="small", help="Whisper model name or local directory")
    args = parser.parse_args()

    if os.path.lexists(args.output):
        parser.exit(1, f"Output already exists: {args.output}. Choose a new filename.\n")
    if not args.output.parent.is_dir():
        parser.exit(1, f"Output directory does not exist: {args.output.parent}\n")
    script = [w for w in args.script.read_text(encoding="utf-8-sig").split() if word_key(w)]
    if not script:
        parser.exit(1, "No script words found.\n")
    audio = decode_audio(args.recording)
    model = WhisperModel(args.model, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(audio, language="en", word_timestamps=True)
    heard = [w for segment in segments for w in (segment.words or []) if word_key(w.word)]
    rows, missed = align(script, timed_words(audio, heard))
    print(f"Matched {len(rows)} of {len(script)} script words.")
    if missed:
        parser.exit(1, "Unmatched script words: " + " ".join(missed) + "\n")
    previous_end = 0.0
    duration = len(audio) / SAMPLE_RATE
    for row in rows:
        if not previous_end <= row["start"] < row["end"] <= duration:
            parser.exit(1, f"Review invalid timing for {row['word']!r}: {row['start']}–{row['end']}.\n")
        previous_end = row["end"]

    # Publish a complete file atomically, without overwriting a concurrent run.
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.output.parent,
                            delete=False) as temp:
        temp_path = Path(temp.name)
        try:
            json.dump(rows, temp, ensure_ascii=False, indent=2, allow_nan=False)
            temp.write("\n")
            temp.close()
            try:
                os.link(temp_path, args.output)
            except FileExistsError:
                parser.exit(1, f"Output already exists: {args.output}. Choose a new filename.\n")
        finally:
            temp_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()

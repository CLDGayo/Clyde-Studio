# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy"]
# ///
"""Join the chapters of a long-form film (references/long-form.md). Nothing is re-encoded.

    uv run join_chapters.py OUT --voice C1.wav C2.wav --words C1.json C2.json [--sfx C1.wav C2.wav] [--video C1.mp4 C2.mp4]

OUT is a new folder. It gets voice.wav and words.json on the film's clock, plus sfx.wav and a silent
picture.mp4 when asked. Each chapter lasts ceil(voice seconds x fps) frames, the rule its plans already use.
A video with any other frame count, or a sound longer than its chapter, is refused, so the voice cannot drift.
The report gives each chapter's voice loudness. master_audio.py then puts one finished sound on the picture.
"""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np

from master_audio import SR, ebur128, load


def need(ok, message):
    if not ok:
        raise ValueError(message)


def facts(video):
    stream = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
         "stream=codec_name,profile,level,width,height,pix_fmt,r_frame_rate,color_transfer,nb_read_packets", "-of", "json", str(video)],
        capture_output=True, text=True, check=True).stdout)["streams"][0]
    return int(stream.pop("nb_read_packets")), stream


def write_wav(path, pcm):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-n", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
                    "-c:a", "pcm_s24le", str(path)], input=pcm.astype("<f4").tobytes(), check=True)


def join(out, voice, words, sfx=None, video=None, fps=24):
    need(all(len(x) == len(voice) for x in (words, sfx, video) if x is not None), "Give one file per chapter in every list.")
    step = SR // fps
    takes = [load(p) for p in voice]
    frames = [-(-len(t) // step) for t in takes]
    starts = [sum(frames[:i]) for i in range(len(frames))]

    def fill(tracks, names):
        for t, n, name in zip(tracks, frames, names):
            need(len(t) <= n * step, f"{name} is longer than its chapter ({n / fps:.2f} s).")
        return np.concatenate([np.pad(t, ((0, n * step - len(t)), (0, 0))) for t, n in zip(tracks, frames)])

    rows = [{**w, "start": w["start"] + a / fps, "end": w["end"] + a / fps}
            for p, a in zip(words, starts) for w in json.loads(Path(p).read_text())]
    need(all(a["end"] <= b["start"] + 1e-6 for a, b in zip(rows, rows[1:])), "The words of two chapters overlap.")
    if video:
        seen = [facts(v) for v in video]
        for v, n, (count, kind) in zip(video, frames, seen):
            need(count == n, f"{v} has {count} frames; its voice needs {n}.")
            need(kind == seen[0][1], f"{v} is encoded differently from the first chapter: {kind}.")
    out = Path(out)
    out.mkdir(parents=True)
    write_wav(out / "voice.wav", fill(takes, voice))
    (out / "words.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n")
    if sfx:
        write_wav(out / "sfx.wav", fill([load(p) for p in sfx], sfx))
    if video:
        quoted = (str(Path(v).resolve()).replace("'", "'\\''") for v in video)
        listing = out / "chapters.txt"
        # Without a duration ffmpeg spaces the chapters by their longest stream, and a long sound makes the picture stutter.
        listing.write_text("ffconcat version 1.0\n" + "".join(f"file '{v}'\nduration {n / fps:.6f}\n" for v, n in zip(quoted, frames)))
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(listing), "-map", "0:v:0",
                        "-c", "copy", "-movflags", "+faststart", str(out / "picture.mp4")], check=True)
        need(facts(out / "picture.mp4")[0] == sum(frames), "The joined film lost or gained frames.")
    return {"chapters": [{"start_s": a / fps, "frames": n, "voice_lufs": ebur128(v)["lufs_i"]}
                         for a, n, v in zip(starts, frames, voice)],
            "frames": sum(frames), "end": sum(frames) / fps}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    for name in ("voice", "words", "sfx", "video"):
        parser.add_argument(f"--{name}", nargs="+", type=Path, required=name in ("voice", "words"))
    parser.add_argument("--fps", type=int, default=24, choices=(24, 60))
    print(json.dumps(join(**vars(parser.parse_args())), indent=1))

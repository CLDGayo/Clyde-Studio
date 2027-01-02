# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy"]
# ///
"""Mix narration over a bed and an SFX stem, then master it to the reference loudness.

    uv run "$HOME/.codex/skills/kreelux/scripts/master_audio.py" --voice 03_audio/take.wav \
      [--music 03_audio/music.json | --bed 03_audio/bed.wav] [--room 03_audio/room.json] [--sfx 03_audio/sfx.wav] \
      [--words 03_audio/take-words.json] \
      --output 05_output/master.wav [--bed-under 8] [--bed-dip 95-106:6 ...] \
      [--target-lufs -10.5] [--true-peak -1.0] [--video 05_output/final.mp4]

New episodes use --music, the scene-by-scene plan in references/scene-music.md. Its cues
are already levelled and run to the film's end, so --bed-under and --bed-dip do not apply.
--bed is for an approved existing mix or a recreation.

--room adds the sound of each place, from the first frame to the last, also where the music
stops. scene_music.py shows its plan. The "hole" of the music plan is the one moment without it.
Give --video too, so that it reaches the video's last frame. Without it the room ends with the mix.

A new video fails when a second stands empty under the voice, unless its episode gives a reason
(references/targets.md). How far the music rises at the "swell" of its plan is a note. The first line
says when a video counts as new, and why.

--video also puts the finished mix on a copy of that video, beside --output with the ending
.mp4. The picture is copied bit for bit, so new music never needs a render.

The bed gain is set so the bed sits --bed-under dB (RMS) under the voice inside the
speech windows (the words' spans, or gated voice RMS without --words). Each
--bed-dip START-END[:DB] thins the bed by DB (default 6) with 0.25 s ramps. The
voice and SFX are not changed. The output runs as long as the voice or SFX, with no
fade; the bed must be at least that long. Up to four gain passes through a
4x-oversampled look-ahead limiter start 0.5 dB under --true-peak and add headroom
only if a measured peak requires it. ebur128 checks the WAV and a temporary stereo
192 kb/s AAC encode. <output>.master.json records the results. Existing files are
never overwritten. Exit 1 if WAV loudness misses by over 0.5 LU or either peak
exceeds the limit.
"""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

from targets import STORY, is_new, lines, why

SR = 48000
RAMP_S = 0.25
DIP_DB = 6.0
MAX_PASSES = 4
TOLERANCE_LU = 0.5
AAC_MARGIN_DB = 0.5  # starting headroom, expanded only after a measured overshoot
TP_PRINT_DB = 0.05  # ebur128 prints 0.1 dB steps, so a printed -1.0 may really be -0.95
GATE_BLOCK_S, GATE_FLOOR_DB, GATE_RANGE_DB = 0.05, -50.0, 30.0


def load(path, filters: str | None = None):
    pcm = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map", "0:a:0",
                          *(["-af", filters] if filters else []), "-ac", "2",
                          "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    if not pcm:
        raise ValueError(f"No audio samples in {path}.")
    return np.frombuffer(pcm, "<f4").reshape(-1, 2).astype(np.float64)


def db(x):
    return 10 * np.log10(np.mean(np.square(x)) + 1e-20)


def speech_mask(voice, words=None):
    """Samples inside the spoken words, or (no words) 50 ms blocks within 30 dB of the loud end of the take.
    ponytail: RMS gate, not a VAD; pass --words for exact windows."""
    mask = np.zeros(len(voice), bool)
    if words:
        for w in words:
            mask[round(w["start"] * SR):round(w["end"] * SR)] = True
    else:
        block = int(GATE_BLOCK_S * SR)
        m = len(voice) // block
        levels = 10 * np.log10(np.mean(np.square(voice[:m * block]).reshape(m, -1), 1) + 1e-20)
        gate = max(GATE_FLOOR_DB, float(np.percentile(levels, 95)) - GATE_RANGE_DB)
        mask[:m * block] = np.repeat(levels > gate, block)
    if not mask.any():
        raise ValueError("No speech found in the voice; check --voice or pass --words.")
    return mask


def parse_dip(text):
    m = re.fullmatch(r"\s*([\d.]+)\s*-\s*([\d.]+)\s*(?::\s*([\d.]+))?\s*", text)
    if not m or float(m.group(1)) >= float(m.group(2)):
        raise ValueError(f"--bed-dip {text!r}: use START-END[:DB] in seconds with START < END, e.g. 95-106:6.")
    return float(m.group(1)), float(m.group(2)), float(m.group(3) or DIP_DB)


def dip_envelope(n, dips):
    """Bed gain in dB per sample: -DB inside each dip, ramped over RAMP_S at both edges."""
    t = np.arange(n) / SR
    env = np.zeros(n)
    for a, b, depth in dips:
        env -= depth * np.clip(np.minimum(t - a, b - t) / RAMP_S, 0, 1)
    return env


def mix(voice, bed=None, sfx=None, *, words=None, bed_under=8.0, dips=()):
    n = max(len(voice), len(sfx) if sfx is not None else 0)
    pad = lambda x: np.pad(x, ((0, n - len(x)), (0, 0)))  # noqa: E731
    voice = pad(voice)
    out, info = voice.copy(), {"seconds": round(n / SR, 3)}
    if sfx is not None:
        out += pad(sfx)
    if bed is not None:
        if len(bed) < n:
            raise ValueError(f"The bed is {len(bed) / SR:.2f} s but the mix needs {n / SR:.2f} s; extend the bed.")
        bed = bed[:n]
        mask = speech_mask(voice, words)
        voice_db, bed_db = db(voice[mask]), db(bed[mask])
        if bed_under is not None and bed_db < -100:
            raise ValueError("The bed is silent under the speech; check --bed.")
        gain = 0.0 if bed_under is None else voice_db - bed_under - bed_db
        out += bed * (10 ** ((gain + dip_envelope(n, dips)) / 20))[:, None]
        info.update(speech_seconds=round(mask.sum() / SR, 3), voice_db=round(voice_db, 2),
                    bed_db_in=round(bed_db, 2), bed_gain_db=round(gain, 2), bed_under_db=bed_under,
                    dips=[{"start": a, "end": b, "db": d} for a, b, d in dips])
    return out, info


def ebur128(path):
    err = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", str(path), "-af", "ebur128=peak=true",
                          "-f", "null", "-"], capture_output=True, text=True, check=True).stderr
    found = dict(re.findall(r"^\s+(I|LRA|Peak):\s+(-?[\d.]+|-inf)", err.split("Summary:")[-1], re.M))
    return {"lufs_i": float(found["I"]), "lra": float(found["LRA"]), "true_peak_dbtp": float(found["Peak"])}


def measure_aac(wav):
    """Probe the renderer's AAC settings without rendering video or replacing the master."""
    with tempfile.TemporaryDirectory() as tmp:
        probe = Path(tmp) / "delivery.m4a"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(wav), "-ac", "2",
                        "-c:a", "aac", "-b:a", "192k", str(probe)], check=True)
        return ebur128(probe)


def limit_to(src, gain_db, true_peak, dst, *, headroom=AAC_MARGIN_DB):
    """Gain, then a look-ahead limiter at 4x (192 kHz), back to 48 kHz."""
    ceiling = 10 ** ((true_peak - headroom) / 20)
    af = (f"volume={gain_db:.3f}dB,aresample={SR * 4},"
          f"alimiter=limit={ceiling:.5f}:attack=1:release=80:level=false:latency=true,aresample={SR}")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(src), "-af", af, "-c:a", "pcm_s24le",
                    "-n", str(dst)], check=True)
    return ebur128(dst)


def master(voice, output, *, bed=None, music=None, room=None, sfx=None, words=None, bed_under=8.0, dips=(),
           target_lufs=-10.5, true_peak=-1.0, film=None):
    """`film` is the length in seconds of the video that gets the mix. The room sound fills it."""
    output = Path(output)
    report_path = Path(f"{output}.master.json")
    for p in (output, report_path):
        if p.exists():
            raise FileExistsError(f"{p} already exists. Choose a fresh output path.")
    rows = json.loads(Path(words).read_text()) if words else None
    from scene_music import build, empty, judged, level, rise, room_sound  # it imports this module
    voice_pcm, sfx_pcm, bed_pcm, cues = load(voice), load(sfx) if sfx else None, load(bed) if bed else None, None
    plan = json.loads(Path(music).read_text()) if music else {}
    hole = plan.get("hole")
    n = max(len(voice_pcm), len(sfx_pcm) if sfx else 0)
    if music:
        bed_pcm, cues = build(music, voice_pcm, rows, n)
        n = len(bed_pcm)
    if film and music and plan["end"] < film - 0.05:
        raise ValueError(f"The music plan's 'end' ({plan['end']:g} s) comes before the video's end ({film:.2f} s), "
                         "so the rest would be silent. Set 'end' to the video's length.")
    if film and room:
        n = max(n, round(film * SR))
    if room:
        songs = {(Path(music).parent / str(s.get("file"))).resolve() for s in plan.get("songs", {}).values()}
        air, places = room_sound(room, voice_pcm, rows, n, songs)
        if bed_pcm is not None:
            air[:len(bed_pcm)] += bed_pcm
        bed_pcm = air
    if music or room:
        voice_pcm = np.pad(voice_pcm, ((0, n - len(voice_pcm)), (0, 0)))  # both run to the film's end
        bed_under, dips = None, [(*hole, 200.0)] if hole else ()
    mixed, info = mix(voice_pcm, bed_pcm, sfx_pcm, words=rows, bed_under=bed_under,
                      dips=[parse_dip(d) if isinstance(d, str) else d for d in dips])
    if music:
        info["music"] = cues
    if room:
        info["room"] = places
    checks = []
    if is_new(music or voice):
        under = mixed.copy()
        under[:len(voice_pcm)] -= voice_pcm
        curve = level(under)
        gaps = empty(curve, db(voice_pcm[speech_mask(voice_pcm, rows)]), hole)
        found = {"sound-empty": round(sum(z - a for a, z in gaps), 2)}
        if music:
            found["swell"] = rise(curve, plan["swell"]["at"]) if plan.get("swell") else None
        checks = judged(music or voice, n / SR, found)
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "mix.wav"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
                        "-c:a", "pcm_f32le", str(src)], input=mixed.astype("<f4").tobytes(), check=True)
        pre = ebur128(src)
        # The limiter eats part of each gain step, so secant passes walk the gain onto the target.
        headroom = AAC_MARGIN_DB
        points, passes = [(0.0, pre["lufs_i"])], []
        gain, slope = target_lufs - pre["lufs_i"], 1.0
        peak_limit = true_peak - TP_PRINT_DB
        for k in range(MAX_PASSES):
            path = Path(tmp) / f"pass{k}.wav"
            result = limit_to(src, gain, true_peak, path, headroom=headroom)
            row = {"gain_db": round(gain, 2), "headroom_db": round(headroom, 2), **result}
            passes.append(row)
            points.append((gain, result["lufs_i"]))
            error = target_lufs - result["lufs_i"]
            extra = 0.0
            if abs(error) <= TOLERANCE_LU:
                row["aac_192k"] = measure_aac(path)
                peak = max(result["true_peak_dbtp"], row["aac_192k"]["true_peak_dbtp"])
                if peak > peak_limit:
                    extra = peak - peak_limit + 0.25  # allow for AAC variation after re-limiting
                elif abs(error) <= 0.2:
                    break
            (g0, i0), (g1, i1) = points[-2:]
            if g1 != g0:
                slope = min(1.0, max(0.1, (i1 - i0) / (g1 - g0)))
            # Lowering the ceiling by d is equivalent to adding d before limiting and removing d after.
            gain += (error + extra) / slope - extra
            if extra:
                headroom += extra
                points = [(g1 - extra, i1 - extra)]

        def rank(i):
            row = passes[i]
            safe = ("aac_192k" in row and row["true_peak_dbtp"] <= peak_limit
                    and row["aac_192k"]["true_peak_dbtp"] <= peak_limit)
            return not safe, abs(row["lufs_i"] - target_lufs)

        best = min(range(len(passes)), key=rank)
        aac = passes[best].get("aac_192k") or measure_aac(Path(tmp) / f"pass{best}.wav")
        shutil.copyfile(Path(tmp) / f"pass{best}.wav", output)
    result = ebur128(output)
    ok = (abs(result["lufs_i"] - target_lufs) <= TOLERANCE_LU
          and result["true_peak_dbtp"] <= peak_limit and aac["true_peak_dbtp"] <= peak_limit
          and all(c["status"] != "miss" for c in checks))
    report = {"tool": "kreelux.master_audio", "version": 1, "output": str(output),
              "inputs": {"voice": str(voice), "bed": str(bed) if bed else None, "sfx": str(sfx) if sfx else None,
                         "music": str(music) if music else None, "words": str(words) if words else None},
              "mix": info, "target": {"lufs_i": target_lufs, "true_peak_dbtp": true_peak},
              "pre_master": pre, "passes": passes, "result": result, "aac_192k": aac,
              "status": "pass" if ok else "fail"}
    if room:
        report["inputs"]["room"] = str(room)
    if checks:
        report["checks"], report["empty"] = checks, gaps
    report["sha256"] = hashlib.sha256(output.read_bytes()).hexdigest()   # three_film.py takes no other file by this name
    report_path.write_text(json.dumps(report, indent=1) + "\n")
    return report


def seconds(path: Path, stream: str) -> float:
    """How long the first video or sound stream of a file runs."""
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", stream, "-show_entries", "stream=duration",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True).stdout
    return float(out.split()[0])


def put_on(video, sound, output):
    """Put a mastered sound on a copy of a video. Refuse it unless the picture is bit-for-bit the same."""
    def picture(path):
        return subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map", "0:v:0", "-c", "copy",
                               "-f", "md5", "-"], capture_output=True, text=True, check=True).stdout

    length, sounded = seconds(video, "v:0"), seconds(sound, "a:0")
    if sounded > length + 0.05:
        raise ValueError(f"The sound runs {sounded:.2f} s but {video} is {length:.2f} s. Fix the plan's end.")
    done = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-n", "-i", str(video), "-i", str(sound), "-map", "0:v:0",
                           "-map", "1:a:0", "-c:v", "copy", "-af", f"apad=whole_dur={length}", "-c:a", "aac",
                           "-b:a", "192k", "-movflags", "+faststart", str(output)])
    if done.returncode or picture(video) != picture(output):
        output.unlink(missing_ok=True)
        raise ValueError(f"The picture of {video} could not be copied exactly, so no video was saved.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--voice", type=Path, required=True)
    parser.add_argument("--music", type=Path, help="scene music plan; replaces --bed")
    parser.add_argument("--room", type=Path, help="recorded sounds of the places; goes with --music or alone")
    parser.add_argument("--bed", type=Path, help="an approved existing mix or a recreation only")
    parser.add_argument("--sfx", type=Path)
    parser.add_argument("--words", type=Path, help="aligner JSON rows with start and end (speech windows)")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--video", type=Path, help="also put the mix on a copy of this video, picture untouched")
    parser.add_argument("--bed-under", type=float, default=8.0, help="dB the bed sits under the voice in speech")
    parser.add_argument("--bed-dip", action="append", default=[], metavar="START-END[:DB]")
    parser.add_argument("--target-lufs", type=float, default=-10.5)
    parser.add_argument("--true-peak", type=float, default=-1.0)
    args = parser.parse_args()
    if args.bed_dip and not args.bed:
        parser.error("--bed-dip needs --bed.")
    if args.music and (args.bed or not args.words):
        parser.error("--music replaces --bed and needs --words.")
    if args.room and args.bed:
        parser.error("--room goes with --music, not with --bed.")
    copy = args.output.with_suffix(".mp4")
    if args.video and args.output.suffix != ".wav":
        parser.error("--output must end in .wav; the video is saved beside it as .mp4.")
    if args.video and (not args.video.is_file() or copy.exists()):
        parser.error(f"--video needs an existing video, and {copy} must not exist yet.")
    if args.bed:
        print("Note: --bed is for an approved existing mix or a recreation. New episodes use --music "
              "(references/scene-music.md).", file=sys.stderr)
    try:
        dips = [parse_dip(d) for d in args.bed_dip]
    except ValueError as exc:
        parser.error(str(exc))
    rules, reason = why(args.music or args.voice)
    if rules == "new":  # a fresh copy of an old film counts as new, and its approved sound would change
        print(f"Rules for new videos, because {reason}. If this is an older one, first write the line "
              f"\"Rules: old\" in its {STORY}.", file=sys.stderr)
    try:
        report = master(args.voice, args.output, bed=args.bed, music=args.music, room=args.room, sfx=args.sfx,
                        words=args.words, bed_under=args.bed_under, dips=dips, target_lufs=args.target_lufs,
                        true_peak=args.true_peak,
                        film=seconds(args.video, "v:0") if args.video and (args.room or rules == "new") else None)
        if args.room and not args.video:
            print(f"The room sound runs to {report['mix']['seconds']:g} s, the end of this mix. A longer video would "
                  "be silent after it, so give --video.", file=sys.stderr)
        if report.get("checks"):
            print(lines(report["checks"]), file=sys.stderr)
            if report["empty"]:
                print("Empty at " + ", ".join(f"{a:g}-{z:g}" for a, z in report["empty"]) + " s.", file=sys.stderr)
        if args.video and report["status"] != "pass":
            print("No video was saved, because the sound failed its check.", file=sys.stderr)
        elif args.video:
            put_on(args.video, args.output, copy)
            print(f"Saved {copy}. Its picture is an exact copy of {args.video}.", file=sys.stderr)
    except ValueError as exc:  # a refused plan or bed: the reason, not a traceback
        parser.error(str(exc))
    print(json.dumps(report, indent=1))
    sys.exit(0 if report["status"] == "pass" else 1)


if __name__ == "__main__":
    main()

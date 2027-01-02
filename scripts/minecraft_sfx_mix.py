"""Build a local Minecraft effects stem for master_audio.py --sfx.

    python3 minecraft_sfx_mix.py 03_audio/minecraft-cues.json --output 03_audio/sfx.wav

Plan: {"fps":24, "frames":240, "cues":[{"id":"creeper_hurt1", "frame":25,
"gain_db":-12, "pan":0.2}]}. Or use duration and cue time in seconds. Frame 1
starts at time 0. Pan balances stereo channels, -1 left to +1 right.
Actions & Stuff IDs use ans: (for example ans:kn). Optional trim_samples
counts 48 kHz frames before changing playback speed with pitch.
"""

import argparse
import hashlib
import json
import math
import mmap
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import wave
from collections import defaultdict

LIBRARY = Path(__file__).resolve().parents[1] / "assets" / "minecraft-sounds"
PACK = LIBRARY.parent / "actions-motion" / "1.13" / "sounds-v1"
SR = 48000
FLOAT = "f32le" if sys.byteorder == "little" else "f32be"
PCM = ["-ar", str(SR), "-ac", "2"]
FFMPEG = ["ffmpeg", "-nostdin", "-v", "error", "-xerror"]


def number(value):
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ValueError(f"Expected a finite number, got {value!r}")
    return value


def sample(row, fps, end=False):
    frames, seconds = ("frames", "duration") if end else ("frame", "time")
    if (frames in row) == (seconds in row):
        raise ValueError(f"Specify exactly one of {frames} or {seconds}")
    if seconds in row:
        return round(number(row[seconds]) * SR)
    frame = row[frames]
    if type(frame) is not int or frame < 1 or number(fps) <= 0:
        raise ValueError("Frame numbers start at one and require a positive fps")
    return round((frame if end else frame - 1) * SR / fps)


def decode(root, entry, pitch=1, trim_samples=0):
    rel = Path(entry["file"])
    path = root / rel
    if (rel.is_absolute() or len(rel.parts) != 2 or rel.parent != Path("files")
            or rel.suffix.lower() not in {".ogg", ".wav"} or path.resolve() != path
            or not path.is_file() or path.stat().st_size > 12_000_000):
        raise ValueError(f"Expected a regular local file in files/, got {rel}")
    data = path.read_bytes()
    fmt = rel.suffix[1:].lower()
    valid = (data.startswith(b"OggS") if fmt == "ogg"
             else data.startswith(b"RIFF") and data[8:12] == b"WAVE")
    if not valid or hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise ValueError(f"Corrupt or changed effect: {rel}")
    cmd = FFMPEG + ["-protocol_whitelist", "pipe", "-f", fmt, "-i", "pipe:0", "-map", "0:a:0"]
    if pitch != 1 or trim_samples:
        # Trim the decoded onset on the mix clock, then apply the pack's
        # playback rate. Cutting after the rate change would move the contact.
        filters = [f"aresample={SR}", f"atrim=start_sample={trim_samples}", "asetpts=PTS-STARTPTS"]
        if pitch != 1:
            filters.extend([f"asetrate={round(SR * pitch)}", f"aresample={SR}"])
        cmd += ["-af", ",".join(filters)]
    cmd += ["-t", "300", *PCM, "-f", FLOAT, "pipe:1"]
    raw = subprocess.run(cmd, input=data, stdout=subprocess.PIPE, check=True, timeout=30).stdout
    if not raw or len(raw) % 8:
        raise ValueError(f"Empty or partial effect: {rel}")
    return memoryview(raw).cast("f")


def load_index(index, pack):
    catalog = json.loads(index.read_text(encoding="utf8"))["sounds"]
    sounds = {row["id"]: row for row in catalog}
    if len(sounds) != len(catalog) or any(
            not isinstance(key, str) or key.startswith("ans:") != pack for key in sounds):
        raise ValueError("Duplicate or misclassified IDs in the local sound index")
    return sounds


def render(plan, output, index):
    roots = {False: index.resolve().parent, True: PACK.resolve()}
    receipt = Path(str(output) + ".sources.json")
    if output.suffix.lower() != ".wav" or any(
            output.parent.resolve().is_relative_to(folder) for folder in (*roots.values(), LIBRARY.resolve())):
        raise ValueError("Choose a .wav outside the sound library")
    if output.exists() or receipt.exists():
        raise FileExistsError("Use a new filename to preserve the previous stem and receipt")
    fps = plan.get("fps")
    length = sample(plan, fps, end=True)
    if not 0 < length <= (2**32 - 1024) // 4 or not plan["cues"]:
        raise ValueError("Expected a valid WAV duration and at least one effect")
    catalogs = {}
    groups = defaultdict(list)
    for cue in plan["cues"]:
        effect = cue["id"]
        if not isinstance(effect, str):
            raise ValueError("Expected a sound ID")
        pack = effect.startswith("ans:")
        if pack not in catalogs:
            catalogs[pack] = load_index(PACK / "index.json" if pack else index, pack)
        start = sample(cue, fps)
        db = number(cue["gain_db"])
        pan = number(cue.get("pan", 0))
        pitch = number(cue.get("pitch", 1))
        trim = cue.get("trim_samples", 0)
        if effect not in catalogs[pack] or not 0 <= start < length:
            raise ValueError(f"Unknown effect or out-of-range cue: {cue}")
        if not -120 <= db <= 24 or abs(pan) > 1:
            raise ValueError("Use gain_db from -120 to +24 and pan from -1 to 1")
        if not .1 <= pitch <= 4 or type(trim) is not int or not 0 <= trim < 300 * SR:
            raise ValueError("Use pitch from 0.1 to 4 and trim_samples in whole 48 kHz frames")
        if "origin" in cue and not isinstance(cue["origin"], dict):
            raise ValueError("Expected an origin object")
        groups[pack, effect, pitch, trim].append((start, db, pan, cue.get("origin")))

    output.parent.mkdir(parents=True, exist_ok=True)
    used = []
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        raw, wav, log = (Path(temp) / name for name in ("mix.pcm", "mix.wav", "sources.json"))
        # Disk-backed float mixing keeps memory proportional to the largest individual effect.
        with raw.open("w+b") as backing:
            backing.truncate(length * 8)
            with mmap.mmap(backing.fileno(), 0) as buf, memoryview(buf).cast("f") as mix:
                for (pack, effect, pitch, trim), events in groups.items():
                    entry = catalogs[pack][effect]
                    sound = decode(roots[pack], entry, pitch, trim)
                    for start, db, pan, origin in events:
                        gain = 10 ** (db / 20)
                        left, right = gain * min(1, 1 - pan), gain * min(1, 1 + pan)
                        take = min(length - start, len(sound) // 2)
                        offset = start * 2
                        for j in range(0, take * 2, 2):
                            mix[offset + j] += left * sound[j]
                            mix[offset + j + 1] += right * sound[j + 1]
                        record = dict(id=effect, source=entry["source"], sha256=entry["sha256"],
                                      sample=start, samples=take, gain_db=db, pan=pan)
                        if pack or pitch != 1 or trim:
                            record.update(pitch=pitch, trim_samples=trim)
                        if origin is not None:
                            record["origin"] = origin
                        used.append(record)
                peak = max(max(mix), -min(mix))
        scale = .98 / peak if peak > .98 else 1.0
        subprocess.run(FFMPEG + ["-f", FLOAT, *PCM, "-i", str(raw), "-af", f"volume={scale}",
                                 "-c:a", "pcm_s16le", str(wav)], check=True, timeout=120)
        with wave.open(str(wav), "rb") as check:
            if (check.getnframes(), check.getnchannels(), check.getframerate()) != (length, 2, SR):
                raise ValueError("Decoded stem duration or format mismatch")
        report = dict(rate=SR, samples=length, gain=scale, cues=sorted(used, key=lambda x: x["sample"]))
        log.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
        os.link(wav, output)
        try:
            os.link(log, receipt)
        except OSError:
            if output.samefile(wav):
                output.unlink()
            raise
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--index", type=Path, default=LIBRARY / "index.json")
    args = parser.parse_args()
    try:
        result = render(json.loads(args.plan.read_text(encoding="utf8")), args.output, args.index)
    except (ValueError, KeyError, TypeError, OverflowError, OSError, subprocess.SubprocessError) as error:
        parser.error(str(error))
    print(f"{args.output}: {len(result['cues'])} cues, {result['samples']} stereo samples at {SR} Hz")

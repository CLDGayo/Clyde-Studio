"""Compare decoded 8-bit YUV frames and relative presentation times without resizing."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
import json
from pathlib import Path
import subprocess


def decode(path):
    """Use the demuxer time base to avoid frame-rate conversion or dropped samples."""
    cmd = ["ffmpeg", "-v", "error", "-xerror", "-nostdin", "-i", str(path.resolve(strict=True)),
           "-map", "0:v:0", "-pix_fmt", "yuv420p", "-fps_mode", "passthrough",
           "-enc_time_base", "demux", "-f", "framehash", "-hash", "sha256", "-"]
    data = subprocess.check_output(cmd, text=True)
    headers = {}
    samples = []
    for line in data.splitlines():
        if line.startswith("#"):
            field, _, value = line.partition(":")
            headers[field] = value.strip()
        elif line:
            _, _, pts, duration, _, digest = line.split(",")
            samples.append((int(pts), int(duration), digest.strip()))
    if not samples or any(x[0] >= y[0] for x, y in zip(samples, samples[1:])):
        raise ValueError("Missing or non-monotonic decoded frames")
    base = Fraction(headers["#tb 0"])
    first = samples[0][0]
    pts = [(x[0]-first)*base for x in samples]
    duration = pts[-1] + samples[-1][1]*base
    if duration <= 0 or samples[-1][1] <= 0:
        raise ValueError("Missing final frame duration")
    return (dict(file=path.name, frames=len(samples), raster=headers["#dimensions 0"],
                 sample_aspect=headers.get("#sar 0"), seconds=float(duration),
                 first_pts_s=float(first*base), fps=str(len(samples)/duration),
                 constant_cadence=all(t * len(samples) == i * duration for i, t in enumerate(pts))),
            pts, [s[2] for s in samples])


def compare(source, result):
    with ThreadPoolExecutor(max_workers=2) as pool:
        (ref, times, hashes), (out, other, keys) = pool.map(decode, [source, result])
    same_size = ref["raster"] == out["raster"]
    equal = sum(a == b for a, b in zip(hashes, keys)) if same_size else None
    return dict(source=ref, result=out, decoding="FFmpeg yuv420p, no scaling, SHA-256",
                compared=min(len(times), len(other)), identical_picture_frames=equal,
                max_relative_pts_difference_s=float(max(abs(a-b) for a, b in zip(times, other))),
                timing_matches=times == other and ref["seconds"] == out["seconds"],
                same_display_geometry=same_size and ref["sample_aspect"] == out["sample_aspect"],
                all_decoded_pictures_equal=equal == len(times) == len(other),
                caveat="Video only. Image equality in normalized 8-bit 4:2:0 does not cover color metadata or audio.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("result", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.source, args.result), ensure_ascii=False, indent=2))

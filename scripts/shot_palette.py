"""Estimate bounded white balance, exposure and contrast from shot-level statistics."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import subprocess

import numpy as np


def measurements(path, count, fps):
    info = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames", "-show_entries",
        "stream=nb_read_frames,avg_frame_rate,r_frame_rate", "-of", "json", str(path),
    ]))["streams"][0]
    if int(info["nb_read_frames"]) != count or any(Fraction(info[k]) != fps for k in ("r_frame_rate", "avg_frame_rate")):
        raise ValueError("Shot list, cadence and video length must match")
    # Exclude the subtitle strip. At 60 fps a 2.5 Hz sample is sufficient for lighting trends.
    command = [
        "ffmpeg", "-v", "error", "-i", str(path), "-an", "-filter:v",
        "select='not(mod(n,24))',scale=48:64:flags=area", "-fps_mode", "passthrough",
        "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1",
    ]
    data = np.frombuffer(subprocess.check_output(command), np.uint8).reshape(-1, 64, 48, 3)
    if len(data) != (count + 23) // 24:
        raise ValueError("Wrong sampling duration")
    pixels = np.delete(data, np.s_[40:50], 1).reshape(len(data), -1, 3) / 255.0
    rgb = pixels.mean(axis=1)
    spread = np.std(pixels @ np.array([.2126, .7152, .0722]), axis=1)
    return np.column_stack((rgb, spread))


def estimate(shots, benchmark, previous, fps=60):
    count = shots[-1]["end"]
    reference, test = [measurements(p, count, fps) for p in (benchmark, previous)]
    points = np.arange(len(test)) * 24
    result = {}
    for shot in shots:
        first, end = shot["start"], shot["end"]
        active = (points >= first) & (points < end)
        if not np.any(active):
            continue
        keys = []
        for index in range(first, end, 36):
            # Window a single shot. Never interpolate an exposure through a hard cut.
            w = np.exp(-.5 * ((points[active] - index) / 48.0) ** 2)
            dest, src = [np.average(a[active], axis=0, weights=w) for a in (reference, test)]
            gain = np.clip((dest[3] + .08) / (src[3] + .08), .78, 1.26)
            lift = np.clip(dest[:3] - src[:3], -.12, .12)
            neutral = np.mean(lift)
            color = np.clip(lift - neutral, -.055, .055)
            keys.append([index-first, *np.round([*src[:3], *(neutral*.68 + color*.6),
                                                 1 + (gain - 1)*.46], 6)])
        result[shot["id"]] = keys
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("shots", "benchmark", "previous", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--fps", type=int, default=60)
    args = parser.parse_args()
    observations = estimate(json.loads(args.shots.read_text()), args.benchmark, args.previous, args.fps)
    with args.output.open("x") as out:
        json.dump(observations, out, indent=1, allow_nan=False)

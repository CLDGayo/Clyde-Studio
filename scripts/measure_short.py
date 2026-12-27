# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "opencv-python-headless"]
# ///
"""Measure a finished Short (or just its aligned words) against a pacing profile.

    uv run "$HOME/.codex/skills/kreelux/scripts/measure_short.py" final.mp4 \
      [--words 03_audio/take-words.json] [--captions final.mp4.captions.json] \
      [--profile hybrid|continuous|reference|film|fast-cut|ocean|long-hybrid|long|long-film|none] [--format 9:16|16:9|1:1|3:4|native] [--fps 24|60] [--out report.json]

The default is hybrid tracking with brief film inserts. Use long-hybrid for long form.
Without VIDEO it measures only the narration in --words (the Step 3 voice check).
Picture: format, identical frames, cuts (ffmpeg scene scores or masked luma with protected captions), shot lengths, cuts on
sentence starts, camera-moving fraction (optical flow on a 270 px wide grey proxy
with the caption band masked, sampled about 15 times a second), pop/flash frames
and frozen shot tails. A frame pair is identical when no 8x8 block of a 540 px proxy
moves by a grey level on average and optical flow sees no camera move. Sound: ebur128 integrated loudness, LRA and true peak.
Narration: wpm, pauses over 0.4 s, longest pause and voiced fraction. Captions:
the burn_captions sidecar's on-screen fraction. Each check is pass, warn or fail;
the exit code is 1 when any check fails.
"""

import argparse
import json
import re
import statistics
import subprocess
import sys
import tempfile
from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np

from delivery_format import RASTERS, RATES, settings

PROXY_W = 270  # flow, cut and pop proxy
# Identity proxy and the worst 8x8 block's mean grey difference (0-255) for a repeated frame.
# ponytail: tuned on x264 masters; a YouTube re-encode adds about 3 levels of noise, so repeats there read unique.
ID_W, ID_BLOCK = 540, 1.0
BAND = (0.60, 0.76)  # caption band before a protected lane shift, fraction of frame height
SAMPLES_PER_S = 15  # camera-motion pairs per second
POP_RATIO, POP_FLOOR = 4.0, 2.0  # spike over the local (±0.5 s) median, and a minimum grey difference
CUT_GUARD_S, POP_GROUP_S, FLASH_S = 0.1, 0.05, 0.15  # no pops this near a cut; one pop event; longest flash
FROZEN_TAIL_S = 0.25
SENTENCE_WINDOW = (-0.1, 0.3)
PAUSE_S = 0.4

# (check id, metric, min, max, status when missed, optional warn band (min, max))
LOUDNESS = [
    ("audio", "has_audio", 1, None, "fail"),  # a video without sound would skip every loudness check
    ("loudness_i", "lufs_i", -11.0, -10.0, "fail"),
    ("loudness_lra", "lra", None, 2.0, "fail", (None, 4.0)),
    ("true_peak", "true_peak_dbtp", None, -1.05, "fail"),  # ebur128 prints 0.1 dB steps: -1.0 may be -0.95
]
# Blender's sRGB label on a BT.709 movie: some players then show other colours.
COLOUR = ("colour_label", "bt709", 1, None, "warn")
PROFILES = {
    "reference": [
        ("runtime", "duration_s", 130, 150, "warn"),
        ("aspect", "aspect", 0.555, 0.57, "warn"),
        ("fps", "fps", 23.9, 24.1, "warn"),
        ("cuts", "cuts", None, 15, "fail"),
        ("median_shot", "median_shot_s", 6.0, None, "fail"),
        ("long_takes", "takes_over_15s", 4, None, "warn"),
        ("cuts_on_sentence", "cuts_on_sentence_fraction", 0.7, None, "warn"),
        ("camera_moving", "camera_moving_fraction", 0.95, None, "fail"),
        ("unique_frames", "unique_fraction", 0.99, None, "fail"),
        ("longest_hold", "longest_identical_s", None, FROZEN_TAIL_S, "warn"),
        ("pops", "pops", None, 0, "warn"),
        ("frozen_tails", "frozen_tails", None, 0, "warn"),
        COLOUR,
        *LOUDNESS,
        ("wpm", "wpm", 180, 195, "fail"),
        ("pauses", "pauses_over_0_4s", None, 15, "fail"),
        ("longest_pause", "longest_pause_s", None, 1.2, "fail"),
        ("captions", "caption_coverage", 0.97, None, "warn"),
    ],
    "fast-cut": [
        ("runtime", "duration_s", 140, 160, "warn"),
        ("aspect", "aspect", 0.555, 0.57, "warn"),
        ("mean_shot", "mean_shot_s", 1.2, 1.6, "warn"),
        COLOUR,
        *LOUDNESS,
        ("wpm", "wpm", 300, 325, "warn"),
        ("captions", "caption_coverage", 0.97, None, "warn"),
    ],
    "ocean": [  # The Ocean Pulls Back: default voice, about 19.5 cuts/min, one 6-8 s hook move
        ("runtime", "duration_s", 125, 150, "warn"),
        ("aspect", "aspect", 0.555, 0.57, "warn"),
        ("fps", "fps", 23.9, 24.1, "warn"),
        ("cuts", "cuts", 34, 54, "fail", (28, 60)),
        ("median_shot", "median_shot_s", 2.0, 3.2, "fail", (1.7, 4.0)),
        ("long_takes", "takes_over_15s", None, 0, "warn"),
        ("hook_take", "first_shot_s", 5.0, 9.0, "warn"),
        ("cuts_on_sentence", "cuts_on_sentence_fraction", 0.7, None, "warn"),
        ("camera_moving", "camera_moving_fraction", 0.95, None, "fail"),
        ("unique_frames", "unique_fraction", 0.99, None, "fail"),
        ("longest_hold", "longest_identical_s", None, FROZEN_TAIL_S, "warn"),
        ("pops", "pops", None, 0, "warn"),
        ("frozen_tails", "frozen_tails", None, 0, "warn"),
        COLOUR,
        *LOUDNESS,
        ("wpm", "wpm", 180, 205, "fail"),
        ("pauses", "pauses_over_0_4s", None, 15, "fail"),
        ("longest_pause", "longest_pause_s", None, 1.5, "fail"),
        ("captions", "caption_coverage", 0.97, None, "warn"),
    ],
    "long": [  # references/long-form.md. Pace comes from one 9-minute video without audience data, so it only warns.
        ("cuts_per_min", "cuts_per_min", 6, 14, "warn"),
        ("camera_moving", "camera_moving_fraction", 0.70, None, "warn"),
        ("unique_frames", "unique_fraction", 0.97, None, "fail"),
        ("pops", "pops", None, 0, "warn"),
        ("frozen_tails", "frozen_tails", None, 0, "warn"),
        COLOUR,
        ("audio", "has_audio", 1, None, "fail"),
        ("loudness_i", "lufs_i", -14.6, -13.4, "fail"),
        ("loudness_lra", "lra", None, 6.0, "warn"),
        ("true_peak", "true_peak_dbtp", None, -1.05, "fail"),
        ("wpm", "wpm", 135, 165, "warn"),
        ("longest_pause", "longest_pause_s", None, 3.0, "warn"),
        ("captions", "caption_coverage", 0.97, None, "warn"),
    ],
    "none": [],
}
# Keep the original reference rules for previously approved narrator-led episodes.
# Dialogue can include reaction pauses in both continuous and film-style Shorts.
DEFAULT_PROFILE = "hybrid"
SHORT_VOICE = [
    ("wpm", "wpm", 145, 195, "fail"),
    ("pauses", "pauses_over_0_4s", None, 60, "warn"),
    ("longest_pause", "longest_pause_s", None, 2.5, "fail"),
]
VOICE_IDS = {rule[0] for rule in SHORT_VOICE}
PROFILES["continuous"] = [rule for rule in PROFILES["reference"] if rule[0] not in VOICE_IDS] + SHORT_VOICE

# An insert may push in or hold still. Derive the actual edit mix from the shot routes
# in hybrid_camera.mjs. Optical flow is only a warning for unusually static footage.
_HYBRID_REPLACED = {"cuts", "cuts_per_min", "median_shot", "long_takes", "cuts_on_sentence", "camera_moving"}
for _profile, _base in ((DEFAULT_PROFILE, "continuous"), ("long-hybrid", "long")):
    PROFILES[_profile] = [
        *(rule for rule in PROFILES[_base] if rule[0] not in _HYBRID_REPLACED),
        ("camera_moving", "camera_moving_fraction", 0.70, None, "warn"),
    ]

# Film-style long videos retain their original movement target.
PROFILES["long-film"] = [
    ("camera_moving", "camera_moving_fraction", 0.35, None, "warn") if rule[0] == "camera_moving" else rule
    for rule in PROFILES["long"]
]
# Optional short-shot pacing from references/film-camera.md.
PROFILES["film"] = [
    ("cuts_per_min", "cuts_per_min", 14, 24, "fail", (11, 28)),
    ("median_shot", "median_shot_s", 1.9, 3.2, "fail", (1.6, 4.0)),
    ("camera_moving", "camera_moving_fraction", 0.35, 0.85, "warn"),
    ("unique_frames", "unique_fraction", 0.99, None, "fail", (0.96, None)),  # a still, empty frame may wait for someone
    *(r for r in PROFILES["reference"] if r[0] not in VOICE_IDS
      and r[0] not in {"cuts", "median_shot", "long_takes", "cuts_on_sentence", "camera_moving", "unique_frames"}),
    *SHORT_VOICE,
]


def run(cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True)


def probe(video):
    d = json.loads(run(["ffprobe", "-v", "error", "-show_entries",
                        "stream=codec_type,width,height,r_frame_rate,avg_frame_rate,sample_aspect_ratio,color_transfer"
                        ":format=duration", "-of", "json", str(video)]).stdout)
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), None)
    info = {"duration_s": round(float(d["format"]["duration"]), 3),
            "has_audio": any(s["codec_type"] == "audio" for s in d["streams"])}
    if v:
        num, den = map(int, v["r_frame_rate"].split("/"))
        info.update(width=v["width"], height=v["height"], aspect=round(v["width"] / v["height"], 4),
                    fps=round(num / den, 3), bt709=v.get("color_transfer") == "bt709")
        avg_n, avg_d = map(int, v.get("avg_frame_rate", "0/0").split("/"))
        info.update(avg_fps=avg_n / avg_d if avg_d else 0,
                    square_pixels=v.get("sample_aspect_ratio", "1:1") in ("1:1", "N/A"))
    return info


def check_timestamps(video, fps, frames):
    """Check presentation order, including B-frame streams. A matching average can hide skipped frames."""
    data = json.loads(run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                           "stream=time_base:stream_side_data=rotation:packet=pts", "-of", "json", str(video)]).stdout)
    stream = data["streams"][0]
    time_base = Fraction(stream["time_base"])
    packets = data.get("packets", [])
    pts = sorted(int(p["pts"]) for p in packets if "pts" in p)
    unrotated = all(float(side.get("rotation", 0)) % 360 == 0 for side in stream.get("side_data_list", []))
    consistent = bool(pts) and time_base > 0 and len(packets) == len(pts) == len(set(pts)) == frames and all(
        abs((t - pts[0]) * time_base - Fraction(index, fps)) <= time_base for index, t in enumerate(pts))
    return dict(constant_rate=consistent, unrotated=unrotated)


def detect_cuts(frames, hard=0.30, floor=0.10, rel=4.0, min_gap=0.15):
    """prep_analysis.py's detector: hard threshold OR a local peak well above its neighbourhood median.
    A cut closer than min_gap to the start counts as part of the first frame.
    ponytail: heuristic; soft cuts include whip pans, so eyeball them."""
    sc = [s for _, _, s in frames]
    cuts = []
    for i in range(1, len(sc)):
        s = sc[i]
        neigh = sc[max(0, i - 15):i] + sc[i + 1:i + 16]
        med = statistics.median(neigh) if neigh else 0.0
        peak = s >= max(sc[max(0, i - 2):i + 3])
        if frames[i][1] >= min_gap and (s >= hard or (s >= floor and peak and s >= rel * max(med, 0.01))):
            c = dict(frame=frames[i][0], t=round(frames[i][1], 3), score=round(s, 3),
                     kind="hard" if s >= hard else "soft")
            if cuts and c["t"] - cuts[-1]["t"] < min_gap:
                if s > cuts[-1]["score"]:
                    cuts[-1] = c
                continue
            cuts.append(c)
    return cuts


def parse_scores(text):
    frames, cur = [], None
    for line in text.splitlines():
        m = re.match(r"frame:(\d+)\s+pts:\S+\s+pts_time:(\S+)", line)
        if m:
            cur = [int(m.group(1)), float(m.group(2)), 0.0]
            frames.append(cur)
            continue
        m = re.match(r"lavfi\.scene_score=(\S+)", line)
        if m and cur:
            cur[2] = float(m.group(1))
    return frames


def camera_moving(prev, cur, mask, fps):
    """camera_motion.py's test: similarity fit of tracked features; moving when pan > 0.02 widths/s,
    |zoom| > 0.01 /s or median feature flow > 0.03 widths/s. Featureless pairs count as still."""
    h, w = prev.shape
    p0 = cv2.goodFeaturesToTrack(prev, maxCorners=400, qualityLevel=0.01, minDistance=6, blockSize=7, mask=mask)
    if p0 is None or len(p0) < 12:
        return False
    p1, st, _ = cv2.calcOpticalFlowPyrLK(prev, cur, p0, None, winSize=(21, 21), maxLevel=3)
    ok = st.reshape(-1) == 1
    centre = np.array([w / 2, h / 2], np.float32)
    g0, g1 = p0.reshape(-1, 2)[ok] - centre, p1.reshape(-1, 2)[ok] - centre
    if len(g0) < 12:
        return False
    m, _ = cv2.estimateAffinePartial2D(g0, g1, method=cv2.RANSAC, ransacReprojThreshold=1.5)
    if m is None:
        return False
    short = min(w, h)  # the width on every upright format
    pan = float(np.hypot(m[0, 2] / short, m[1, 2] / h)) * fps
    zoom = abs(float(np.hypot(m[0, 0], m[1, 0])) - 1.0) * fps
    flow = float(np.median(np.linalg.norm(g1 - g0, axis=1))) / short * fps
    return pan > 0.02 or zoom > 0.01 or flow > 0.03


def band_mask(h, w):
    keep = np.ones(h, bool)
    keep[int(BAND[0] * h):int(BAND[1] * h)] = False
    return keep, np.where(keep[:, None], 255, 0).astype(np.uint8).repeat(w, 1)


def caption_lanes(side, info):
    """Validate the protected burner's zero-based frame schedule before masking pixels."""
    if side is None or "lane_changes" not in side:
        return {}
    try:
        fps = round(float(Fraction(str(side.get("fps")))), 3)
    except (ValueError, ZeroDivisionError, OverflowError) as exc:
        raise ValueError("Invalid protected caption frame rate") from exc
    if (side.get("size") != [info["width"], info["height"]]
            or fps != info["fps"]
            or type(side.get("frames")) is not int or side["frames"] <= 0):
        raise ValueError("Caption lanes do not match the video raster, FPS or frame count")
    changes = side["lane_changes"]
    if not isinstance(changes, list) or not changes:
        raise ValueError("Expected a nonempty caption lane schedule")
    lanes = {}
    last = -1
    for change in changes:
        if not isinstance(change, dict):
            raise ValueError("Expected a frame and pixel shift for each caption lane")
        f, shift = change.get("frame"), change.get("shift_px")
        if (type(f) is not int or type(shift) is not int or not last < f < side["frames"]
                or (not lanes and f != 0) or not -.60 <= shift / info["height"] <= .24):
            raise ValueError("Invalid caption lane or frame order")
        lanes[f] = shift / info["height"]
        last = f
    return lanes


def lane_keep(height, *lanes):
    """Exclude each shifted caption band including codec and resampling margins."""
    keep = np.ones(height, bool)
    for shift in lanes:
        start, end = (round((b + shift) * height) for b in BAND)
        keep[max(0, start - 2):end + 2] = False
    return keep


def scan_video(video, info, lanes=None):
    """One decode: scene scores at 160 px (as prep_analysis) and a 540 px grey proxy, halved for diffs and flow.
    Returns scene frames, d[f] = diff(frame f-1, f), same[f] (frame f repeats f-1), {f: moving} and
    16x-smaller thumbnails for the flash test."""
    fps = info["fps"]
    W = ID_W
    H = max(4, round(ID_W * info["height"] / info["width"] / 4) * 4)
    w, h = W // 2, H // 2
    big_keep, _ = band_mask(H, W)
    keep, mask = band_mask(h, w)
    lane, last_diff = 0, 0
    masked_scores = []
    step = max(1, round(fps / SAMPLES_PER_S))
    with tempfile.TemporaryDirectory() as tmp:
        graph = "[0:v]"
        if not lanes:
            graph += ("split[a][b];[a]scale=160:-2,select='gte(scene,0)',"
                      "metadata=mode=print:key=lavfi.scene_score:file=scores.txt,nullsink;[b]")
        graph += f"scale={W}:{H}:flags=area,format=gray[v]"
        proc = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-i", str(Path(video).resolve()),
                                 "-filter_complex", graph, "-map", "[v]", "-an", "-fps_mode", "passthrough",
                                 "-f", "rawvideo", "-"], cwd=tmp, stdout=subprocess.PIPE)
        d, same, moving, thumbs = [np.nan], [False], {}, []
        prev = None
        f = 0
        while len(buf := proc.stdout.read(W * H)) == W * H:
            big = np.frombuffer(buf, np.uint8).reshape(H, W)
            if lanes:
                old_lane, lane = lane, lanes.get(f, lane)
                # Both images need the same mask even when a word moves between lanes.
                big_keep = lane_keep(H, old_lane, lane)
                keep = lane_keep(h, old_lane, lane)
                mask = np.broadcast_to(keep[:, None], (h, w)).astype(np.uint8) * 255
            g = cv2.resize(big, (w, h), interpolation=cv2.INTER_AREA)
            if lanes:
                thumb = cv2.resize(g, (w // 8, h // 8), interpolation=cv2.INTER_AREA).astype(np.int16)
                thumb[~lane_keep(len(thumb), lane)] = -1
                thumbs.append(thumb)
                masked_scores.append([f, f / fps, 0.0])
            else:
                thumbs.append(cv2.resize(g[keep], (w // 8, keep.sum() // 8), interpolation=cv2.INTER_AREA))
            if prev is not None:
                delta = cv2.absdiff(prev[0], g)[keep]
                d.append(float(np.mean(delta)))
                hb = big_keep.sum() // 8 * 8
                diff = cv2.absdiff(prev[1], big)[big_keep][:hb, :W // 8 * 8]
                still = diff.reshape(hb // 8, 8, W // 8, 8).mean((1, 3)).max() < ID_BLOCK
                p, q = prev[0], g
                if lanes:
                    # Exclude caption gradients from the flow window, including pyramid levels.
                    p, q = cv2.bitwise_and(p, mask), cv2.bitwise_and(q, mask)
                    # ffmpeg scores the entire unmasked frame. Apply its scene formula
                    # to the common, visible luma area when lane metadata is available.
                    mafd = d[-1]
                    masked_scores[-1][2] = min(mafd, abs(mafd - last_diff), 100) / 100
                    last_diff = mafd
                # Sub-pixel pushes over flat colour change less than a grey level per block; flow still sees them.
                flow = camera_moving(p, q, mask, fps) if still or f % step == 0 else None
                same.append(still and not flow)
                if f % step == 0:
                    moving[f] = flow
            prev = (g, big)
            f += 1
        if proc.wait():
            raise RuntimeError(f"ffmpeg could not decode {video}")
        scores = masked_scores if lanes else parse_scores((Path(tmp) / "scores.txt").read_text())
    return scores, np.array(d), np.array(same), moving, np.array(thumbs, np.int16)


def runs_of(flags):
    """Lengths and end indices (exclusive) of True runs."""
    out, r = [], 0
    for i, x in enumerate(list(flags) + [False]):
        if x:
            r += 1
        elif r:
            out.append((r, i))
            r = 0
    return out


def is_flash(thumbs, c, k):
    """A flash, not a cut: some frame within k frames after the jump comes back near a frame within k before it."""
    def diff(a, b):
        valid = (thumbs[a] >= 0) & (thumbs[b] >= 0)
        return float(np.mean(np.abs(thumbs[a] - thumbs[b])[valid])) if valid.any() else np.inf
    before, after = range(max(0, c - k - 1), c), range(c, min(len(thumbs), c + k + 1))
    return min((diff(i, j) for i in before for j in after), default=np.inf) < 0.5 * diff(c - 1, c)


def picture_metrics(scores, d, same, moving, thumbs, fps):
    n = len(d)
    cuts = detect_cuts(scores)
    flashes = [c["frame"] for c in cuts if 0 < c["frame"] < n and is_flash(thumbs, c["frame"], round(FLASH_S * fps))]
    cuts = [c for c in cuts if c["frame"] not in flashes]
    cut_frames = [c["frame"] for c in cuts]
    bounds = [0] + cut_frames + [n]
    shots = [(b - a) / fps for a, b in zip(bounds, bounds[1:])]
    near_cut = np.zeros(n, bool)
    near_cut[:round(0.15 * fps) + 1] = True  # the opening frame, like detect_cuts' min_gap
    guard = round(CUT_GUARD_S * fps)
    for c in cut_frames:
        near_cut[max(0, c - guard):c + guard + 1] = True
    half = max(1, round(fps / 2))
    padded = np.pad(np.nan_to_num(d), half, mode="edge")
    local = np.median(np.lib.stride_tricks.sliding_window_view(padded, 2 * half + 1), axis=1)
    spike = (d >= np.maximum(POP_RATIO * local, POP_FLOOR)) & ~near_cut
    pops = sorted({int(f) for f in np.flatnonzero(spike)} | set(flashes))
    group = max(1, round(POP_GROUP_S * fps))
    pop_events = [f for i, f in enumerate(pops) if i == 0 or f - pops[i - 1] > group]
    holds = runs_of(same)
    frozen = []
    for a, b in zip(bounds, bounds[1:]):
        tail = min(next((r for r, end in holds if end == b), 0), b - a - 1)
        if tail / fps >= FROZEN_TAIL_S:
            frozen.append({"shot_start_s": round(a / fps, 3), "frozen_s": round(tail / fps, 3)})
    sampled = [v for f, v in moving.items() if f not in cut_frames]
    return {
        "frames": n, "identical_pairs": int(same.sum()), "unique_fraction": round(1 - same.sum() / max(1, n - 1), 4),
        "longest_identical_pairs": max((r for r, _ in holds), default=0),
        "longest_identical_s": round(max((r for r, _ in holds), default=0) / fps, 3),
        "cuts": len(cuts), "hard_cuts": sum(c["kind"] == "hard" for c in cuts),
        "cuts_per_min": round(len(cuts) / (n / fps) * 60, 2),
        "median_shot_s": round(statistics.median(shots), 3), "mean_shot_s": round(statistics.mean(shots), 3),
        "takes_over_15s": sum(s >= 15 for s in shots), "first_shot_s": round(shots[0], 3),
        "camera_moving_fraction": round(sum(sampled) / len(sampled), 4) if sampled else None,
        "pops": len(pop_events), "pop_frames": pop_events,
        "frozen_tails": len(frozen), "frozen_tail_shots": frozen,
        "cut_list": cuts, "shot_lengths_s": [round(s, 3) for s in shots],
    }


def loudness(path):
    err = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", str(path), "-vn", "-af", "ebur128=peak=true",
                          "-f", "null", "-"], capture_output=True, text=True).stderr
    summary = err.split("Summary:")[-1]
    found = dict(re.findall(r"^\s+(I|LRA|Peak):\s+(-?[\d.]+|-inf)", summary, re.M))
    if "I" not in found:
        raise RuntimeError(f"ebur128 gave no summary for {path}")
    return {"lufs_i": float(found["I"]), "lra": float(found["LRA"]), "true_peak_dbtp": float(found["Peak"])}


def sentence_starts(words):
    return [w["start"] for i, w in enumerate(words)
            if i == 0 or str(words[i - 1]["word"]).rstrip("\"'”’)").endswith((".", "!", "?"))]


def narration_metrics(words):
    if not words:
        raise ValueError("The words file has no rows; pass the aligner's words JSON.")
    span = words[-1]["end"] - words[0]["start"]
    gaps = [round(b["start"] - a["end"], 3) for a, b in zip(words, words[1:])]
    starts = sentence_starts(words)
    return {"words": len(words), "wpm": round(len(words) / span * 60, 1),
            "pauses_over_0_4s": sum(g > PAUSE_S for g in gaps), "longest_pause_s": round(max(gaps, default=0), 3),
            "voiced_fraction": round(sum(w["end"] - w["start"] for w in words) / span, 3),
            "mean_sentence_words": round(len(words) / len(starts), 1)}


def cuts_on_sentences(cut_list, words, fps):
    hard = [c["frame"] / fps for c in cut_list if c["kind"] == "hard"]
    starts = sentence_starts(words)
    lo, hi = SENTENCE_WINDOW
    hits = sum(any(lo <= t - s <= hi for s in starts) for t in hard)
    return round(hits / len(hard), 3) if hard else None


def grade(value, lo, hi, miss, warn=None):
    def inside(a, b):
        return (a is None or value >= a) and (b is None or value <= b)
    if inside(lo, hi):
        return "pass"
    return "warn" if warn and inside(*warn) else miss


def measure(video=None, *, words=None, captions=None, profile=DEFAULT_PROFILE, delivery=None, fps=None):
    if profile not in PROFILES:
        raise ValueError(f"Unknown profile {profile!r}; use one of {', '.join(PROFILES)}.")
    if video is None and words is None:
        raise ValueError("Pass a VIDEO, --words, or both.")
    target = None
    if delivery is not None or fps is not None:
        if video is None:
            raise ValueError("Delivery checks require a video")
        target = settings(delivery if delivery is not None else "9:16", fps)["take"]
    rows = json.loads(Path(words).read_text()) if words else None
    side = json.loads(Path(captions).read_text()) if captions else None
    metrics = {}
    if video:
        info = probe(video)
        if target and "fps" not in info:
            raise ValueError("Delivery input contains no video track")
        metrics.update(info)
        if "fps" in info:
            lanes = caption_lanes(side, info)
            metrics.update(picture_metrics(*scan_video(video, info, lanes), info["fps"]))
            if lanes:
                if side["frames"] != metrics["frames"]:
                    raise ValueError("Caption lanes do not match the decoded frame count")
                metrics["picture_mask"] = "protected caption lanes, pairwise union"
                metrics["scene_score"] = "masked luma, 270 px"
            if target:
                metrics.update(check_timestamps(video, target["fps"], metrics["frames"]))
            if rows:
                metrics["cuts_on_sentence_fraction"] = cuts_on_sentences(metrics["cut_list"], rows, info["fps"])
        if info["has_audio"]:
            metrics.update(loudness(video))
    if rows:
        metrics.update(narration_metrics(rows))
    if captions:
        if target and (side.get("size") != [target["width"], target["height"]]
                       or str(side.get("fps")) != str(target["fps"]) or side["frames"] != metrics["frames"]):
            raise ValueError("Caption sidecar does not match the delivery raster, FPS or frame count")
        first = side["events"][0]["frame"] if side["events"] else side["frames"]
        metrics["caption_coverage"] = round((side["frames"] - first) / side["frames"], 4)
    checks = []
    rules = PROFILES[profile]
    if target:
        # Opt-in format checks replace only raster/rate expectations, never the pace or audio rules.
        exact = dict(width=target["width"], height=target["height"], fps=target["fps"],
                     aspect=round(target["width"] / target["height"], 4), avg_fps=target["fps"],
                     square_pixels=True, constant_rate=True, unrotated=True)
        rules = [(k, k, v, v, "fail") for k, v in exact.items()] + [r for r in rules if r[0] not in exact]
    for cid, key, lo, hi, miss, *warn in rules:
        if metrics.get(key) is not None:
            checks.append({"id": cid, "value": metrics[key], "target": [lo, hi],
                           "status": grade(metrics[key], lo, hi, miss, *warn)})
    status = next((s for s in ("fail", "warn") if any(c["status"] == s for c in checks)), "pass")
    return {"tool": "kreelux.measure_short", "version": 1, "video": str(video) if video else None,
            **({"delivery": target} if target else {}),
            "profile": profile, "metrics": metrics, "checks": checks, "status": status}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video", type=Path, nargs="?")
    parser.add_argument("--words", type=Path, help="aligner JSON rows with word, start and end")
    parser.add_argument("--captions", type=Path, help="burn_captions sidecar <output>.captions.json")
    parser.add_argument("--profile", default=DEFAULT_PROFILE, choices=list(PROFILES))
    parser.add_argument("--format", dest="delivery", choices=RASTERS, help="strict delivery raster, independent of pace")
    parser.add_argument("--fps", type=int, choices=RATES, help="strict frame rate, default 60 for native and 24 otherwise")
    parser.add_argument("--out", type=Path, help="write the JSON report here")
    args = parser.parse_args()
    if args.video is None and args.words is None:
        parser.error("Pass a VIDEO, --words, or both.")
    if args.video is None and (args.fps or args.delivery):
        parser.error("--format and --fps need a video")
    report = measure(args.video, words=args.words, captions=args.captions, profile=args.profile,
                     delivery=args.delivery, fps=args.fps)
    text = json.dumps(report, indent=1)
    if args.out:
        args.out.write_text(text + "\n")
    print(json.dumps({"status": report["status"], "checks": report["checks"]}, indent=1))
    sys.exit(1 if report["status"] == "fail" else 0)


if __name__ == "__main__":
    main()

"""measure_short regression on a synthetic Short, no Blender needed.

uv run --with numpy --with opencv-python-headless python tests/test_measure_short.py
"""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import cv2
import numpy as np

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from measure_short import PROFILES, camera_moving, detect_cuts, grade, measure, narration_metrics  # noqa: E402

# Detector: a hard jump and a soft local peak; anything inside the opening 0.15 s is the first frame.
frames = [[i, i / 30, 0.01] for i in range(120)]
frames[2][2], frames[40][2], frames[80][2] = 0.9, 0.8, 0.12
assert [(c["frame"], c["kind"]) for c in detect_cuts(frames)] == [(40, "hard"), (80, "soft")]

assert grade(-10.3, -11, -10, "fail") == "pass"
assert grade(3.0, None, 2.0, "fail", (None, 4.0)) == "warn" and grade(5.0, None, 2.0, "fail", (None, 4.0)) == "fail"
assert grade(1.1, None, -1.0, "fail") == "fail"

# Six words over 2.0 s: 180 wpm, one pause over 0.4 s (an exact 0.4 s gap is not over), two sentences.
WORDS = [{"word": "Ice", "start": 0.0, "end": 0.3}, {"word": "froze.", "start": 0.3, "end": 0.6},
         {"word": "Then", "start": 1.0, "end": 1.2}, {"word": "the", "start": 1.2, "end": 1.3},
         {"word": "whales", "start": 1.3, "end": 1.5}, {"word": "sang.", "start": 1.9, "end": 2.0}]
n = narration_metrics(WORDS)
assert (n["wpm"], n["pauses_over_0_4s"], n["longest_pause_s"], n["mean_sentence_words"]) == (180.0, 0, 0.4, 3.0), n
assert n["voiced_fraction"] == 0.6, n
assert narration_metrics(WORDS[:2] + [dict(WORDS[2], start=1.1, end=1.2)])["pauses_over_0_4s"] == 1

with TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    # 30 fps 3:4: 2 s pan with a one-frame half-white flash at frame 30, hard cut to 1 s of frozen bars,
    # hard cut to a 2 s pan. Audio: a stereo 1 kHz sine at -20 dBFS (reads -20 LUFS, -20 dBTP).
    graph = ("[0:v]crop=240:320:x='t*30':y=0,drawbox=x=0:y=0:w=iw:h=ih/2:c=white:t=fill:enable='eq(n,30)'[a];"
             "[2:v]crop=240:320:x='200-t*30':y=0[c];[a][1:v][c]concat=n=3:v=1:a=0[v]")
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i", "testsrc2=s=480x320:r=30:d=2",
                    "-f", "lavfi", "-i", "smptebars=s=240x320:r=30:d=1", "-f", "lavfi", "-i",
                    "testsrc2=s=480x320:r=30:d=2", "-f", "lavfi", "-i",
                    "aevalsrc=0.1*sin(2*PI*1000*t)|0.1*sin(2*PI*1000*t):s=48000:d=5",
                    "-filter_complex", graph, "-map", "[v]", "-map", "3:a", "-c:v", "libx264", "-crf", "16",
                    "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le", "-t", "5", str(tmp / "short.mov")], check=True)
    video = tmp / "short.mov"
    words = tmp / "words.json"
    # Sentence starts at 1.95 s and 3.2 s: the cut at 2.0 s lands 0.05 s after one, the 3.0 s cut 0.2 s early.
    words.write_text(json.dumps([{"word": "Bars.", "start": 1.95, "end": 2.5},
                                 {"word": "Pan", "start": 3.2, "end": 3.4}, {"word": "on.", "start": 3.4, "end": 4}]))
    side = tmp / "short.captions.json"
    side.write_text(json.dumps({"frames": 150, "events": [{"frame": 3}, {"frame": 60}]}))
    r = measure(video, words=words, captions=side, profile="reference")
    m = r["metrics"]
    assert (m["frames"], m["fps"], m["aspect"]) == (150, 30.0, 0.75), m
    assert [c["frame"] for c in m["cut_list"]] == [60, 90] and m["hard_cuts"] == 2, m["cut_list"]
    assert m["shot_lengths_s"] == [2.0, 1.0, 2.0] and m["median_shot_s"] == 2.0
    assert 30 in m["pop_frames"] or 31 in m["pop_frames"], m["pop_frames"]  # the flash is a pop, not a cut
    assert 29 <= m["identical_pairs"] <= 30 and abs(m["longest_identical_s"] - 29 / 30) < 0.05, m
    assert m["frozen_tails"] == 1 and m["frozen_tail_shots"][0]["shot_start_s"] == 2.0, m["frozen_tail_shots"]
    assert 0.7 <= m["camera_moving_fraction"] <= 0.85, m["camera_moving_fraction"]  # the bars shot is still
    assert m["cuts_on_sentence_fraction"] == 0.5
    assert abs(m["lufs_i"] + 20) <= 0.5 and abs(m["true_peak_dbtp"] + 20) <= 0.5 and m["lra"] == 0, m
    assert m["caption_coverage"] == 0.98 and m["cuts_per_min"] == 24.0 and m["duration_s"] == 5.0
    status = {c["id"]: c["status"] for c in r["checks"]}
    assert status["cuts"] == "pass" and status["median_shot"] == "fail" and status["camera_moving"] == "fail"
    assert status["loudness_i"] == "fail" and status["true_peak"] == "pass" and status["pops"] == "warn"
    assert status["audio"] == "pass" and r["status"] == "fail" and measure(video, profile="none")["checks"] == []
    fast = {c["id"]: c["status"] for c in measure(video, captions=side, profile="fast-cut")["checks"]}
    assert fast == {"runtime": "warn", "aspect": "warn", "mean_shot": "warn", "colour_label": "warn", "audio": "pass", "loudness_i": "fail",
                    "loudness_lra": "pass", "true_peak": "pass", "captions": "pass"}, fast
    ocean = {c["id"]: c["status"] for c in measure(video, words=words, captions=side, profile="ocean")["checks"]}
    assert m["first_shot_s"] == 2.0 and ocean["hook_take"] == "warn" and ocean["long_takes"] == "pass", ocean
    assert ocean["cuts"] == "fail" and ocean["median_shot"] == "pass" and ocean["cuts_on_sentence"] == "warn", ocean
    # The reference Short's pacing (44 cuts, 2.533 s median) passes ocean and fails the long-take default.
    def g(p, cid, v):
        _, _, lo, hi, miss, *w = next(r for r in PROFILES[p] if r[0] == cid)
        return grade(v, lo, hi, miss, *w)
    assert g("ocean", "cuts", 44) == g("ocean", "median_shot", 2.533) == "pass" and g("ocean", "cuts", 30) == "warn"
    assert g("reference", "cuts", 44) == g("reference", "median_shot", 2.533) == "fail"
    # Continuous takes keep the long-take camera checks and the current dialogue allowance.
    assert g("continuous", "cuts", 15) == g("continuous", "median_shot", 6) == "pass"
    assert g("continuous", "cuts", 16) == g("continuous", "median_shot", 5.9) == "fail"
    assert g("continuous", "camera_moving", 0.95) == "pass"
    assert g("continuous", "camera_moving", 0.949) == "fail"
    assert g("continuous", "wpm", 149) == g("continuous", "longest_pause", 2.3) == "pass"
    assert g("long", "camera_moving", 0.70) == "pass"
    assert g("long", "camera_moving", 0.69) == "warn"
    assert g("film", "camera_moving", 0.4) == g("long-film", "camera_moving", 0.4) == "pass"
    # Hybrid edits leave the base shot for reaction inserts. Optical flow cannot count authored inserts.
    for profile, base in (("hybrid", "continuous"), ("long-hybrid", "long")):
        assert g(profile, "camera_moving", 0.70) == "pass"
        assert g(profile, "camera_moving", 0.69) == "warn"
        camera_rules = {"cuts", "cuts_per_min", "median_shot", "long_takes", "cuts_on_sentence", "camera_moving"}
        assert [r for r in PROFILES[profile] if r[0] != "camera_moving"] == [
            r for r in PROFILES[base] if r[0] not in camera_rules
        ]
    # A final that lost its audio fails instead of skipping the loudness checks.
    silent = tmp / "silent.mov"
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(video), "-an", "-c", "copy", str(silent)], check=True)
    assert {c["id"]: c["status"] for c in measure(silent)["checks"]}["audio"] == "fail"

    # 60 fps flat-colour shapes (the Roblox look): a slow 0.04/s push for 2 s, then a slow 0.04 W/s pan with a
    # three-frame white flash at frames 150-152. Only the flash repeats a frame, and nothing is cut.
    base = np.full((960, 720, 3), (200, 170, 120), np.uint8)
    cv2.rectangle(base, (0, 520), (720, 960), (90, 160, 80), -1)
    for x, y, c in [(160, 380, (40, 40, 200)), (440, 420, (200, 200, 30)), (300, 600, (30, 120, 220))]:
        cv2.rectangle(base, (x, y), (x + 90, y + 140), c, -1, cv2.LINE_AA)
        cv2.circle(base, (x + 45, y - 30), 30, (60, 200, 250), -1, cv2.LINE_AA)
    push = tmp / "push.mp4"
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-nostdin", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "360x480",
                            "-r", "60", "-i", "-", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", str(push)],
                           stdin=subprocess.PIPE)
    for f in range(240):
        t = f / 60
        z = 0.5 * (1 + 0.04 * min(t, 2.0))
        dx = 0.04 * 360 * max(0.0, t - 2.0)
        frame = cv2.warpAffine(base, np.float32([[z, 0, 180 - z * 360 - dx], [0, z, 240 - z * 480]]), (360, 480))
        enc.stdin.write((np.full_like(frame, 255) if 150 <= f <= 152 else frame).tobytes())
    enc.stdin.close()
    assert enc.wait() == 0
    m = measure(push, profile="none")["metrics"]
    assert m["identical_pairs"] == 2 and m["cuts"] == 0 and m["camera_moving_fraction"] >= 0.9, m
    assert len(m["pop_frames"]) == 1 and 150 <= m["pop_frames"][0] <= 153, m["pop_frames"]
    # The same slow pan, as a share of the picture's short side, reads as moving on a tall and on a wide film.
    texture = cv2.GaussianBlur(np.random.default_rng(3).integers(0, 255, (640, 640), np.uint8), (0, 0), 3)
    for w, h in ((270, 480), (480, 270)):
        shift = 0.035 * 270 / 24  # pixels a frame, just over the 0.03 threshold
        pair = [cv2.warpAffine(texture, np.float32([[1, 0, -x], [0, 1, 0]]), (w, h)) for x in (20, 20 + shift)]
        assert camera_moving(*pair, np.full((h, w), 255, np.uint8), 24), (w, h)
    # CLI: exits 1 on a fail and writes the report; words alone measure only the narration.
    out = tmp / "report.json"
    cli = subprocess.run([sys.executable, str(SCRIPTS / "measure_short.py"), str(video), "--out", str(out)],
                         capture_output=True)
    assert cli.returncode == 1 and json.loads(out.read_text())["tool"] == "kreelux.measure_short"
    assert json.loads(out.read_text())["profile"] == "hybrid"
    only = measure(words=words)
    assert only["profile"] == "hybrid"
    assert {c["id"] for c in only["checks"]} == {"wpm", "pauses", "longest_pause"} and "fps" not in only["metrics"]
    # 198 wpm (21 words in 6.35 s) with a 1.42 s signature gap: ocean passes, the reference profile fails both.
    fast_words = tmp / "fast-words.json"
    fast_words.write_text(json.dumps([{"word": "w", "start": i * 0.24, "end": i * 0.24 + 0.19} for i in range(20)]
                                     + [{"word": "w.", "start": 6.17, "end": 6.35}]))
    voice = {p: {c["id"]: c["status"] for c in measure(words=fast_words, profile=p)["checks"]}
             for p in ("ocean", "reference")}
    assert voice["ocean"] == {"wpm": "pass", "pauses": "pass", "longest_pause": "pass"}, voice
    assert voice["reference"]["wpm"] == "fail" and voice["reference"]["longest_pause"] == "fail", voice
film = [row[0] for row in PROFILES["film"]]  # the long-take voice and sound with film cutting
assert len(film) == len(set(film)) and {"wpm", "captions", "loudness_i", "unique_frames"} <= set(film), film
# A talk-led read (149 wpm, 54 pauses, one 2.3 s silence) passes the film voice range; dead air and a rushed read don't.
def film_voice(**m):
    lim = {r[0]: r for r in PROFILES["film"]}
    return {k: grade(v, *lim[k][2:]) for k, v in m.items()}
assert set(film_voice(wpm=149.0, pauses=54, longest_pause=2.329).values()) == {"pass"}
assert film_voice(wpm=140) == {"wpm": "fail"}
assert film_voice(wpm=205, pauses=70, longest_pause=3.1) == {"wpm": "fail", "pauses": "warn", "longest_pause": "fail"}
print("measure_short tests passed")

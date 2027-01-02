"""master_audio regression on synthetic stems, no Blender needed.

uv run --with numpy python tests/test_master_audio.py
"""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from master_audio import SR, db, dip_envelope, ebur128, load, master, mix, parse_dip, speech_mask  # noqa: E402

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "master_audio.py"

assert parse_dip("95-106") == (95.0, 106.0, 6.0) and parse_dip("1.5-3:4") == (1.5, 3.0, 4.0)
for bad in ("5-2", "a-b", "3"):
    try:
        parse_dip(bad)
        raise AssertionError(f"accepted {bad!r}")
    except ValueError:
        pass
env = dip_envelope(4 * SR, [(1.0, 3.0, 6.0)])
assert env[int(0.5 * SR)] == 0 and env[2 * SR] == -6 and abs(env[int(1.125 * SR)] + 3) < 1e-6  # ramped edge


def lavfi(path, src):
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i", src, "-c:a", "pcm_f32le", str(path)],
                   check=True)


with TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    (tmp / "01_formula").mkdir()
    (tmp / "01_formula/beat-table.md").write_text("Rules: old")  # test_scene_music.py covers the checks of new videos
    voice, bed, short_bed, sfx = (tmp / n for n in ("voice.wav", "bed.wav", "short_bed.wav", "sfx.wav"))
    # Voice: 0.6 s bursts of 300 Hz each second for 8 s. Bed: steady pink noise. SFX: one 2 kHz blip at 8.5 s.
    lavfi(voice, "aevalsrc=0.3*sin(2*PI*300*t)*lt(mod(t\\,1)\\,0.6):s=48000:d=8")
    lavfi(bed, "anoisesrc=c=pink:a=0.2:r=48000:d=10:seed=7")
    lavfi(short_bed, "anoisesrc=c=pink:a=0.2:r=48000:d=5:seed=7")
    lavfi(sfx, "aevalsrc=0.5*sin(2*PI*2000*t)*between(t\\,8.5\\,8.55):s=48000:d=9")
    words = [{"word": f"w{k}", "start": float(k), "end": k + 0.6} for k in range(8)]
    (tmp / "words.json").write_text(json.dumps(words))

    v, b = load(voice), load(bed)
    # Without words the gate finds the bursts; with words the windows are exact.
    assert abs(speech_mask(v).mean() - 0.6) < 0.03 and speech_mask(v, words).mean() == 0.6
    dips = [(4.0, 7.0, 6.0)]
    out, info = mix(v, b, words=words, dips=dips)
    mask = speech_mask(v, words)
    bed_part = out - v
    # The bed sits 8 dB under the voice in the speech windows outside the dip, and the dip takes 6 dB more.
    clear, dipped = mask.copy(), mask.copy()
    clear[int(4.0 * SR):] = False
    dipped[:int(4.25 * SR)] = False
    dipped[int(6.75 * SR):] = False
    assert abs(db(v[clear]) - db(bed_part[clear]) - 8.0) < 0.5, (db(v[clear]), db(bed_part[clear]))
    assert abs(db(bed_part[clear]) - db(bed_part[dipped]) - 6.0) < 0.5
    assert info["bed_under_db"] == 8.0 and info["seconds"] == 8.0
    try:
        mix(v, load(short_bed), words=words)
        raise AssertionError("a bed shorter than the voice was accepted")
    except ValueError:
        pass

    output = tmp / "master.wav"
    report = master(voice, output, bed=bed, sfx=sfx, words=tmp / "words.json", dips=["4-7:6"])
    r = report["result"]
    assert report["status"] == "pass" and abs(r["lufs_i"] + 10.5) <= 0.5 and r["true_peak_dbtp"] <= -1.0, report
    assert json.loads(Path(f"{output}.master.json").read_text())["result"] == r
    # The delivered Short carries AAC; the limiter margin keeps that copy under the ceiling too.
    aac = tmp / "master.m4a"
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(output), "-c:a", "aac", "-b:a", "192k", str(aac)],
                   check=True)
    delivery = ebur128(aac)
    assert delivery == report["aac_192k"] and delivery["true_peak_dbtp"] <= -1.05, report
    assert all(p["headroom_db"] == 0.5 for p in report["passes"]), report
    # Model an overrun on the first viable candidate regardless of local encoder version.
    with patch("master_audio.measure_aac", side_effect=[{**delivery, "true_peak_dbtp": -0.9}] + [delivery] * 3):
        fixed = master(voice, tmp / "retry.wav", bed=bed)
    assert fixed["status"] == "pass" and len(fixed["passes"]) <= 4, fixed
    assert fixed["passes"][-1]["headroom_db"] > 0.5 and fixed["aac_192k"] == delivery, fixed
    with patch("master_audio.measure_aac", return_value={**delivery, "true_peak_dbtp": -1.0}):
        failed = master(voice, tmp / "unresolved.wav", bed=bed)
    assert failed["status"] == "fail" and len(failed["passes"]) == 4, failed
    assert failed["result"]["true_peak_dbtp"] <= -1.05 and failed["aac_192k"]["true_peak_dbtp"] == -1.0
    final = load(output)
    assert len(final) == 9 * SR, len(final)  # as long as the SFX stem, no fade, no padding
    # The limiter and resampling keep sync: the master lines up with the pre-master mix within 2 samples.
    pre, _ = mix(v, b, load(sfx), words=words, dips=dips)
    a, c = pre[SR:3 * SR, 0], final[SR - 480:3 * SR + 480, 0]
    lag = int(np.argmax(np.correlate(c, a, "valid"))) - 480
    assert abs(lag) <= 2, lag
    try:
        master(voice, output, bed=bed)
        raise AssertionError("existing output was overwritten")
    except FileExistsError:
        pass
    # Swapping the sound copies the picture bit for bit, pads a short sound and refuses a long one.
    clip = lambda name, s: subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"testsrc=s=64x64:r=24:d={s}",
                                           "-c:v", "libx264", str(tmp / name)], check=True) and tmp / name
    swap = lambda video, out: subprocess.run([sys.executable, str(SCRIPT), "--voice", str(voice), "--output",
                                              str(tmp / out), "--video", str(video)], capture_output=True, text=True)
    film = clip("film.mp4", 10)
    done = swap(film, "film-02.wav")
    assert done.returncode == 0 and "exact copy" in done.stderr, done.stderr
    assert len(load(tmp / "film-02.mp4")) >= 9.9 * SR
    assert db(load(tmp / "film-02.mp4")[:8 * SR]) > -40
    assert swap(film, "film-02.wav").returncode == 2  # never overwrites
    assert "must end in .wav" in swap(film, "film-03.mp4").stderr and not (tmp / "film-03.mp4").exists()
    assert "The sound runs" in swap(clip("short.mp4", 3), "short-02.wav").stderr and not (tmp / "short-02.mp4").exists()
    # CLI: a dip without a bed is a usage error; a target the ceiling cannot reach exits 1 with a report.
    cli = [sys.executable, str(SCRIPT), "--voice", str(voice)]
    assert subprocess.run(cli + ["--output", str(tmp / "x.wav"), "--bed-dip", "1-2"], capture_output=True).returncode == 2
    loud = subprocess.run(cli + ["--output", str(tmp / "loud.wav"), "--target-lufs", "0"], capture_output=True)
    assert loud.returncode == 1 and json.loads((tmp / "loud.wav.master.json").read_text())["status"] == "fail"
print("master_audio tests passed")

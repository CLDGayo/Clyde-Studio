"""uv run --offline --with numpy python tests/test_join_chapters.py"""
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from join_chapters import join
from master_audio import SR, load

ff = ["ffmpeg", "-nostdin", "-v", "error", "-n"]
with TemporaryDirectory(prefix="Clyde's film ") as tmp:
    root, parts = Path(tmp), []
    for i, seconds in enumerate((2.01, 1.5, 1.99)):  # 49, 36 and 48 frames
        n = -(-round(seconds * SR) // 2000)
        wav, words, mp4 = (root / f"p{i}.{e}" for e in ("wav", "json", "mp4"))
        subprocess.run([*ff, "-f", "lavfi", "-i", f"sine=f={300 + 200 * i}:r={SR}:d={seconds}", str(wav)], check=True)
        words.write_text(json.dumps([{"word": f"w{i}", "start": 0.5, "end": 0.8}]))
        # The middle clip's own sound outlasts its picture by 0.3 s, which used to make the joined film stutter.
        silent = root / f"silent{i}.mp4"
        subprocess.run([*ff, "-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=24", "-vf", f"hue=h={90 * i}", "-frames:v", str(n),
                        "-c:v", "libx264", "-crf", "18", "-preset", "fast", "-pix_fmt", "yuv420p", str(silent)], check=True)
        subprocess.run([*ff, "-i", str(silent), "-f", "lavfi", "-i", f"sine=d={n / 24 + (.3 if i == 1 else 0)}",
                        "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", str(mp4)], check=True)
        parts.append((wav, words, mp4))
    voice, words, video = zip(*parts)
    report = join(root / "film", voice, words, sfx=voice, video=video)
    assert [p["frames"] for p in report["chapters"]] == [49, 36, 48] and report["frames"] == 133
    assert all(-30 < c["voice_lufs"] < -10 for c in report["chapters"]), report
    said = json.loads((root / "film/words.json").read_text())
    assert [round(w["start"] * 24, 6) for w in said] == [12, 61, 97]
    assert len(load(root / "film/voice.wav")) == len(load(root / "film/sfx.wav")) == 133 * 2000
    pictures = lambda p: subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(p), "-map", "0:v", "-f", "framemd5", "-"],  # noqa: E731
                                        capture_output=True, text=True, check=True).stdout.splitlines()
    md5 = lambda p: [r.split(",")[-1] for r in pictures(p) if not r.startswith("#")]  # noqa: E731
    stamps = [int(r.split(",")[2]) for r in pictures(root / "film/picture.mp4") if not r.startswith("#")]
    assert md5(root / "film/picture.mp4") == sum((md5(v) for v in video), [])  # every joined frame is the chapter's frame
    assert len({b - a for a, b in zip(stamps, stamps[1:])}) == 1  # no stutter at a join
    for bad in (dict(video=(video[0], video[2], video[1])), dict(words=words[:2])):
        with TestCase().assertRaises(ValueError):
            join(root / "bad", **{**dict(voice=voice, words=words, video=video), **bad})
    assert not (root / "bad").exists()
print("PASS join_chapters: exact frames, steady clock, words on the film's clock, mismatches refused")

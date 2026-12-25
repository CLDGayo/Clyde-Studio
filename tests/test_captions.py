"""Caption burner regression, no Blender needed.

uv run --with pillow python tests/test_captions.py
"""

from fractions import Fraction
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from burn_captions import build_events, burn, frame_image, probe  # noqa: E402

FPS = Fraction(60)
WORDS = [
    {"word": "In", "start": 0.2}, {"word": "this,", "start": 0.4}, {"word": "Thud!", "start": 0.9},
    {"word": "thud", "start": 1.1}, {"word": "world.", "start": 1.5},
]
SFX = [{"text": "BWAAA", "start": 1.3}]

# Lead of two frames, punctuation stripped, repeats merged, SFX slotted by time.
events = build_events(WORDS, SFX, FPS, 120, lead=2)
assert events == [(10, "In"), (22, "this"), (52, "Thud"), (76, "BWAAA"), (88, "world")], events
# Colliding onsets keep their order one frame apart; words past the picture are skipped.
assert build_events([{"word": "a", "start": 2.0}, {"word": "b", "start": 2.004}, {"word": "c", "start": 9}],
                    [], FPS, 200) == [(118, "a"), (119, "b")]

with TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    source, words, output = tmp / "source.mp4", tmp / "words.json", tmp / "captioned.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i", "color=c=0x2a6f97:s=270x360:r=60:d=2",
                    "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "2", "-c:v", "libx264", "-pix_fmt",
                    "yuv420p", "-c:a", "aac", str(source)], check=True)
    words.write_text(json.dumps(WORDS))
    sfx = tmp / "sfx.json"
    sfx.write_text(json.dumps(SFX))
    report = burn(source, words, output, sfx=sfx, size=(540, 720))
    assert report["frames"] == 120 and report["size"] == [540, 720] and report["captions"] == 5, report
    assert probe(output) == ((540, 720), FPS, 120)
    assert all(check["mean_change"] >= 30 for check in report["checks"]), report["checks"]
    audio = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_name",
                            "-of", "csv=p=0", str(output)], capture_output=True, text=True, check=True).stdout
    assert audio.strip() == "aac", audio
    # Before the first caption the picture is untouched; while a word holds, its band is white-and-black text.
    band = (0, int(0.62 * 720), 540, int(0.73 * 720))
    plain = frame_image(output, 5, FPS).crop(band).getcolors(1 << 20)
    held = frame_image(output, 40, FPS).crop(band).getcolors(1 << 20)
    assert not any(min(c) > 235 or max(c) < 25 for _, c in plain), "caption leaked before its first frame"
    assert any(min(c) > 235 for _, c in held) and any(max(c) < 25 for _, c in held), "caption missing while held"
    assert json.loads(Path(f"{output}.captions.json").read_text())["events"][3]["text"] == "BWAAA"
    # A silent ending: the last word stays until --until and is gone from that frame on.
    quiet = tmp / "quiet.mp4"
    assert burn(source, words, quiet, size=(540, 720), until=1.75)["last_frame"] == 104
    white = lambda frame: any(min(c) > 235 for _, c in frame_image(quiet, frame, FPS).crop(band).getcolors(1 << 20))  # noqa: E731
    assert white(103) and not white(106) and not white(118), "the last caption did not end"
    try:
        burn(source, words, tmp / "early.mp4", until=1.0)
        raise AssertionError("the end cut a caption off")
    except ValueError:
        pass
    try:
        burn(source, words, output)
        raise AssertionError("existing output was overwritten")
    except FileExistsError:
        pass
print("caption tests passed")

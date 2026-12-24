"""uv run --offline --with numpy --with opencv-python-headless --with pillow python tests/test_delivery_format.py [fresh-output-directory]"""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from burn_captions import burn, default_font, render_caption
from delivery_format import settings, verify_format
from measure_short import measure


def audio_packets(video):
    result = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-count_packets",
                             "-show_entries", "stream=duration,nb_read_packets", "-of", "json", str(video)],
                            check=True, capture_output=True)
    return json.loads(result.stdout)["streams"][0]


def check(root):
    test = TestCase()
    assert settings()["take"] == dict(delivery="9:16", width=1080, height=1920, fps=24)
    assert settings("native")["take"]["fps"] == 60
    verify_format("take", {"width": 1920, "height": 1080, "fps": 30})
    for name, fps in [("4:3", 24), ("native", 30), ("1:1", 60.0), ("1:1", True)]:
        with test.assertRaises(ValueError):
            settings(name, fps)
    square = settings("1:1", 60)
    for change in [{"resolution": [1080, 1920]}, {"delivery": "9:16"}, {"fps": 24}]:
        with test.assertRaises(ValueError):
            verify_format("manifest", {**square["manifest"], **change}, against=square["take"])
    with test.assertRaises(ValueError):
        verify_format("manifest", {"fps": 60}, against=square["take"])
    with test.assertRaises(ValueError):
        verify_format("render_plan", {"delivery": "3:4", "fps": 24})

    words = root / "words.json"
    words.write_text(json.dumps([{"word": "Ocean", "start": 0}, {"word": "undertow", "start": .28}]))
    matrix = []
    for delivery, width, height in [("9:16", 1080, 1920), ("16:9", 1920, 1080), ("1:1", 1080, 1080),
                                    ("3:4", 1080, 1440), ("native", 720, 960)]:
        for fps in (24, 60):
            preset = settings(delivery, fps)
            verify_format("take", preset["take"])
            verify_format("manifest", preset["manifest"], against=preset["take"])
            verify_format("render_plan", preset["render_plan"], against=preset["manifest"])
            assert preset["preview"] == [width // 4, height // 4]
            for w, h in [(width, height), preset["preview"]]:
                ink = render_caption("Extraordinary!", (w, h), default_font()).getbbox()
                x0, y0, x1, y1 = ink
                assert x0 >= .05 * w - 1 and x1 <= .95 * w + 1
                assert y0 >= .60 * h - 1 and y1 <= .76 * h + 1
            stem = root / f"{width}x{height}-{fps}"
            source = stem.with_suffix(".mp4")
            output = stem.with_suffix(".captioned.mp4")
            subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-n", "-f", "lavfi", "-i",
                            f"testsrc2=s={width}x{height}:rate={fps}:d=0.5", "-f", "lavfi", "-i",
                            "sine=frequency=400:sample_rate=48000:duration=0.5", "-c:v", "libx264",
                            "-pix_fmt", "yuv420p", "-preset", "ultrafast", "-c:a", "aac", str(source)], check=True)
            with test.assertRaisesRegex(ValueError, "aspect"):
                burn(source, words, output, size=(width, height + 16))
            side = burn(source, words, output)
            assert side["events"][1]["frame"] == round(.28 * fps) - 2
            report = measure(output, profile="none", delivery=delivery, fps=fps, captions=f"{output}.captions.json")
            assert report["status"] == "pass", report
            assert report["metrics"]["has_audio"] and report["metrics"]["frames"] == fps // 2
            audio = audio_packets(output)
            assert audio == audio_packets(source)
            stem.with_suffix(".json").write_text(json.dumps(report, indent=2))
            matrix.append({key: report["metrics"][key] for key in
                           ("width", "height", "fps", "frames", "caption_coverage", "has_audio", "square_pixels",
                            "constant_rate", "unrotated")})
            matrix[-1]["audio"] = audio
            print("PASS", delivery, fps, matrix[-1], flush=True)
    wrong = measure(output, profile="ocean", delivery="1:1", fps=24)
    checks = {row["id"]: row["status"] for row in wrong["checks"]}
    assert checks["width"] == checks["height"] == checks["fps"] == "fail" and "cuts" in checks
    with test.assertRaisesRegex(ValueError, "sidecar"):
        measure(output, profile="none", delivery="native", fps=60,
                captions=root / "1080x1080-60.captioned.mp4.captions.json")
    (root / "matrix.json").write_text(json.dumps(matrix, indent=2))
    print("PASS delivery presets, caption bounds, strict encode checks and mismatches")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        folder = Path(sys.argv[1]).resolve()
        folder.mkdir()
        check(folder)
    else:
        with TemporaryDirectory() as temp:
            check(Path(temp))

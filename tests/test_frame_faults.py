"""frame_faults.py on two tiny synthetic renders of one cut: what is listed, where, and what is refused.

uv run --no-project --with numpy --with pillow python tests/test_frame_faults.py
"""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from frame_faults import compare, find, tiles

check = TestCase()
SHOTS = [{"id": "A", "start": 1, "end": 60}, {"id": "B", "start": 61, "end": 120}]


def report(folder: Path, **changes: object) -> None:
    (folder / "fast_eevee_report.json").write_text(json.dumps({
        "status": "complete", "mode": "export", "blend_sha256": "a", "picture": {"shots": SHOTS}, "range_start": 1,
        "range_end": 120, "frame_count": 120, "fps": 24, **changes}))


def picture(frame: int, grain: float) -> np.ndarray:
    """A 90 x 160 preview frame with noise and a bar that moves the whole time. Shot B is brighter."""
    noise = np.random.default_rng(frame + int(grain * 1000)).normal(0, grain, (160, 90, 3))
    base = np.full((160, 90, 3), 90 if frame <= 60 else 150, float)
    base[:, frame % 80:frame % 80 + 4] += 40
    return np.clip(base + noise, 0, 255).astype(np.uint8)


def main() -> None:
    with TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        export, preview = root / "export", root / "preview"
        for folder in (export, preview):
            (folder / "frames").mkdir(parents=True)
        for frame in range(1, 121):
            small, large = picture(frame, 12), picture(frame, 4).repeat(4, 0).repeat(4, 1)
            large[480:, 200:] = np.minimum(large[480:, 200:].astype(int) + 30, 255)  # always different here: not a fault
            if 20 <= frame <= 23:
                large[120:240, 60:180] = 20  # a blank patch at 30, 45 of the preview, in the export only
            if frame in (20, 21):
                large[440:560, 260:350] = 250  # another at the same moment, elsewhere
            if frame in (61, 62):
                small[100:130, 10:40] = 0  # the preview's own fault, on the first frames of a shot
            Image.fromarray(large).save(export / "frames" / f"{frame:06d}.png")
            Image.fromarray(small).save(preview / "frames" / f"{frame:06d}.png")
        report(export)
        report(preview, mode="preview")

        found = compare(export, preview, root / "check")
        moments = {(m["shot"], m["first"], m["last"]) for m in found["moments"]}  # one fault may need several close-ups
        assert {("A", 20, 23), ("A", 20, 21), ("B", 61, 62)} <= moments, found["moments"]
        assert all(20 <= first <= last <= 23 or 61 <= first <= last <= 62 for _, first, last in moments), found["moments"]
        jumps = [m["jump"] for m in found["moments"]]
        assert jumps == sorted(jumps, reverse=True) and found["moments"][-1]["number"] == len(jumps), jumps
        blank = next(m for m in found["moments"] if m["last"] == 23)
        assert 12 <= blank["x"] <= 48 and 27 <= blank["y"] <= 63, blank  # preview pixels
        assert json.loads((root / "check/frame_faults.json").read_text()) == found
        assert [p.name for p in sorted((root / "check").glob("*.png"))] == found["sheets"] == ["close-ups-01.png"]

        with check.assertRaises(FileExistsError):  # never over an earlier check
            compare(export, preview, root / "check")
        for changes, pattern in (({"blend_sha256": "b"}, "blend_sha256"), ({"range_end": 119}, "range_end"),
                                 ({"status": "running"}, "finished"), ({"mode": "trial"}, "finished")):
            report(preview, **{"mode": "preview", **changes})
            with check.assertRaisesRegex(ValueError, pattern):
                compare(export, preview, root / "refused")
        assert not (root / "refused").exists()

        Image.new("RGB", (100, 131), (9, 9, 9)).save(root / "odd.png")  # edge tiles average only the pixels they have
        odd = tiles(root / "odd.png", (100, 131))
        assert odd.shape == (43, 33, 3) and np.allclose(odd, 9)

    # A fault close to a longer and stronger movement: a close-up shows a frame where the fault is there.
    beside = np.zeros((200, 20, 20), np.float32)
    beside[80:100, 8, 8], beside[92:97, 8, 10] = 50, 45
    assert any(92 <= f.peak <= 96 and f.y == 72 and abs(f.x - 88) <= 16 for f in find(beside, 0, 8)), find(beside, 0, 8)
    # Faults of 13 to 30 frames, inside a shot and at its start and end, short shots included. My Family Has Never Played
    # lost a head for 23 frames, up to one frame before the end of the film.
    for length, first, last in ((200, 100, 129), (200, 0, 12), (200, 0, 29), (200, 176, 198), (200, 170, 199), (32, 9, 21),
                                (32, 0, 12)):
        shot = np.zeros((length, 20, 20), np.float32)
        shot[first:last + 1, 5, 5] = 42
        assert {(f.first, f.last) for f in find(shot, 0, 8)} == {(first, last)}, (length, first, last)
    print("frame fault checks passed")


main()

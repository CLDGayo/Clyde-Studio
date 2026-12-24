"""caption_faces.py on a tiny made-up take: which words are listed, and which faces are left out.

uv run --no-project --with numpy --with pillow python tests/test_caption_faces.py
"""

import hashlib
import json
import struct
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from burn_captions import default_font
from caption_faces import check

LOW, HIGH = -.44, .5  # heights in metres, two metres from the lens: on the words, and well above them


def place(x: float, y: float, turned: bool = False, size: float = 1) -> list[float]:
    side = -size if turned else size
    return [side, 0, 0, 0, 0, size, 0, 0, 0, 0, side, 0, x, y, -2, 1]


def main() -> None:
    names = ["ANN_face_rest_0", "ANN_face_glad_0", "BOB_face_rest_0", "CAT_1_face_rest_0", "CAT_2_face_rest_0", "CAM"]
    with TemporaryDirectory() as directory:
        root = Path(directory)
        glb = json.dumps({
            "nodes": [{"name": n, "children": [5 + i]} for i, n in enumerate(names[:5])] + [{"mesh": 0}] * 5,
            "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
            "accessors": [{"min": [-.2, -.2, 0], "max": [.2, .2, 0]}]}).encode()
        (root / "motion.glb").write_bytes(struct.pack("<III", 0x46546C67, 2, 20 + len(glb))
                                          + struct.pack("<I", len(glb)) + b"JSON" + glb)
        take = root / "take.json"
        take.write_text(json.dumps({"start": 1, "end": 60, "fps": 24, "width": 1080, "height": 1920, "glb": "motion.glb",
                                    "faces": [names[:2], names[2:3], names[3:4], names[4:5]],
                                    "shots": [{"id": "A", "start": 1, "end": 30}, {"id": "B", "start": 31, "end": 60}]}))
        rows = []
        for frame in range(1, 61):
            low = frame <= 20 or frame in (31, 32, 36, 37) or frame >= 50  # 31-37 has four frames, too few to notice
            rows.append({"f": frame, "camera": "CAM", "yfov": 60, "matrices": [
                place(0, LOW if low else HIGH), place(0, LOW, size=0),  # ANN, and an expression that is switched off
                place(0, LOW, turned=True),  # BOB looks away
                *[place(0, LOW if frame in range(40, 44) else HIGH)] * 2,  # two cats, each covered too briefly to notice
                [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]]})
        head = {"names": names, "take_sha256": hashlib.sha256(take.read_bytes()).hexdigest(),
                "glb_sha256": hashlib.sha256((root / "motion.glb").read_bytes()).hexdigest()}
        (root / "world.ndjson").write_text("\n".join(json.dumps(r) for r in [head, *rows]) + "\n")
        captions = root / "cut.captions.json"
        report = {"size": [270, 480], "frames": 60, "font": str(default_font()),
                  "events": [{"frame": 0, "text": "hello"}, {"frame": 10, "text": "there"}]}
        captions.write_text(json.dumps(report))
        found = [(r.shot, r.face, r.first, r.last, r.words) for r in check(take, captions)]
        assert found == [("A", "ANN", 1, 20, ["hello", "there"]), ("B", "ANN", 50, 60, ["there"])], found

        captions.write_text(json.dumps({**report, "lane_changes": [{"frame": 0, "shift_px": 0}, {"frame": 30, "shift_px": -260}]}))
        assert [r.first for r in check(take, captions)] == [1]  # shot B has its words in a higher lane
        captions.write_text(json.dumps({**report, "frames": 59}))
        with TestCase().assertRaisesRegex(ValueError, "same cut"):
            check(take, captions)
        captions.write_text(json.dumps(report))
        for changed in (root / "motion.glb", take):  # exported again, or edited, after the motion was recorded
            before = changed.read_bytes()
            changed.write_bytes(before + b" ")
            with TestCase().assertRaisesRegex(ValueError, "another version"):
                check(take, captions)
            changed.write_bytes(before)
        take.write_text(json.dumps({k: v for k, v in json.loads(take.read_text()).items() if k != "faces"}))
        with TestCase().assertRaisesRegex(ValueError, "no faces"):
            check(take, captions)
    print("caption face checks passed")


main()

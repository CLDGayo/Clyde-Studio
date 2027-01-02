"""frame_checks.py on small painted pictures: every check meets its number once and misses it once.

uv run --no-project --with numpy --with opencv-python-headless --with pillow python -B tests/test_frame_checks.py
"""

import hashlib
import json
import os
import subprocess
import sys
from collections.abc import Callable, Iterable
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np
from PIL import Image

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from frame_checks import CHECKS, check_marks, load  # noqa: E402
from targets import LIMITS, START  # noqa: E402

W, H, FPS = 540, 960, 30
random = np.random.default_rng(7)
SPOTS = [(int(x), int(y)) for y in range(60, 940, 40) for x in range(30, 520, 45) if not 560 < y < 720]


def plain(value: int | tuple[int, int, int]) -> np.ndarray:
    return np.full((H, W, 3), value, np.uint8)


def halves(left: int, right: int) -> np.ndarray:
    picture = plain(left)
    picture[:, W // 2:] = right
    return picture


def dots(count: int, size: tuple[int, int], back: int = 60, shift: float = 0, light: int = 255) -> np.ndarray:
    picture = plain(back)
    for x, y in SPOTS[::len(SPOTS) // count][:count]:
        picture[round(y + shift):round(y + shift) + size[1], x:x + size[0]] = light
    return picture


def blotches(strength: float) -> np.ndarray:
    noise = cv2.GaussianBlur(random.normal(0, 1, (H, W)).astype(np.float32), (0, 0), 4)
    return np.repeat(np.clip(120 + noise / noise.std() * strength, 0, 255).astype(np.uint8)[..., None], 3, 2)


def glowing(halo: float) -> np.ndarray:
    off = np.abs(np.arange(W) - W // 2)
    line = np.where(off < 5, 1, halo * np.exp(-(off / 25) ** 2))[:, None] * np.array([180, -20, -10]) + 50
    return np.repeat(np.clip(line, 0, 255).astype(np.uint8)[None], H, 0)


def star(arm: int) -> np.ndarray:
    picture = plain(60)
    picture[478:482, W // 2 - arm:W // 2 + arm] = picture[480 - arm:480 + arm, W // 2 - 2:W // 2 + 2] = 220
    cv2.circle(picture, (W // 2, 480), 8, (255, 255, 255), -1)
    return picture


def mirrored(strength: float) -> np.ndarray:
    picture = blotches(25)
    above = picture[300:480].astype(float)
    picture[480:660] = 120 + (above[::-1] - 120) * strength
    return picture


def edged(step: int) -> np.ndarray:
    picture = plain((40, 90, 120))
    picture[:, -12:] -= np.uint8(step)
    return picture


def sparks(count: int, life: float) -> Iterable[np.ndarray]:
    """0.1 s of nothing, then a burst that falls slowly."""
    for frame in range(round(1.5 * FPS)):
        t = frame / FPS - .1
        yield dots(count, (6, 6), shift=t * 30) if 0 <= t < life else plain(60)


def dust(count: int, speed: float) -> Iterable[np.ndarray]:
    """Every speck drifts its own way, before a pattern the camera can be followed by."""
    ways = random.uniform(-speed, speed, (count, 2))
    for frame in range(FPS + 6):
        picture = plain(30)
        picture[590:690, ::40] = picture[590:690, 1::40] = picture[600:700:20] = 90
        for (x, y), (dx, dy) in zip(SPOTS[::len(SPOTS) // count], ways):
            left, top = round(x + dx * frame), round(y + dy * frame)
            picture[top:top + 2, left:left + 2] = 200
        yield picture


def film(path: Path, frames: Iterable[np.ndarray]) -> str:
    save = subprocess.Popen(["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                             "-r", str(FPS), "-i", "-", "-c:v", "ffv1", str(path)], stdin=subprocess.PIPE)
    for frame in frames:
        save.stdin.write(frame.tobytes())
    save.stdin.close()
    assert save.wait() == 0
    return path.name


MIDDLE, SMALL = [.1, .4, .8, .15], [.48, .48, .04, .04]
TWO = {"light": [.6, .1, .3, .1], "shade": [.1, .1, .3, .1]}
# check: (its boxes, a picture that meets the number, one that misses it). Two pictures are before and after.
PICTURES: dict[str, tuple[dict[str, list[float]], Callable | tuple, Callable | tuple]] = {
    "shade": (TWO, halves(60, 200), halves(150, 200)),
    "shade-sunset": (TWO, halves(60, 200), halves(150, 200)),
    "shade-room": (TWO, halves(20, 200), halves(80, 200)),
    "magic-light": ({"patch": MIDDLE}, (plain(80), plain(140)), (plain(80), plain(100))),
    "glow": ({"thing": [.48, .4, .04, .05]}, glowing(.5), glowing(0)),
    "star": ({"thing": SMALL}, star(80), star(30)),
    "mirror": ({"thing": [.2, 300 / H, .6, 180 / H]}, mirrored(.9), mirrored(.3)),
    "edge": ({"water": [0, .6, 1, .1]}, edged(3), edged(30)),
    "wear": ({"side": MIDDLE}, blotches(12), blotches(2)),
    "rain": ({}, dots(60, (3, 22), light=85), dots(20, (3, 22), light=85)),
    "snow": ({}, dots(80, (4, 4)), dots(20, (4, 4))),
    "wet-ground": ({"ground": MIDDLE}, (plain(160), plain(100)), (plain(160), plain(140))),
}
FILMS = {
    "magic-sparks": (sparks(90, .5), sparks(30, .5), .1),
    "spark-life": (sparks(90, .5), sparks(90, 1.3), .1),
    "dust": (dust(60, 1), dust(60, 0), .5),   # a printed dot stays where it is
}


def mark(root: Path, check: str, name: str, boxes: dict, made: np.ndarray | tuple) -> dict:
    pictures = made if isinstance(made, tuple) else (made,)
    for part, picture in zip(("after", "before"), reversed(pictures)):
        Image.fromarray(picture).save(root / f"{check}-{name}-{part}.png")
    return {"check": check, "for": name, "picture": f"{check}-{name}-after.png", "boxes": boxes,
            **({"before": f"{check}-{name}-before.png"} if len(pictures) == 2 else {})}


def run(marks: Path, *more: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-B", str(SCRIPTS / "frame_checks.py"), str(marks), *more],
                          capture_output=True, text=True)


def main() -> None:
    assert PICTURES.keys() | FILMS.keys() == CHECKS.keys()
    with TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        marks = root / "marks.json"
        cases = {check: [mark(root, check, name, boxes, made) for name, made in (("good", good), ("bad", bad))]
                 for check, (boxes, good, bad) in PICTURES.items()}
        for check, (good, bad, at) in FILMS.items():
            cases[check] = [{"check": check, "for": name, "video": film(root / f"{check}-{name}.mkv", frames), "at": at}
                            for name, frames in (("good", good), ("bad", bad))]
        for check, (good, bad) in cases.items():
            stop = LIMITS[check][3]
            for one, may in ((good, {"pass"}), (bad, {"miss"} if stop is True else {"note"} if stop is False else {"miss", "note"})):
                marks.write_text(json.dumps([one]))
                found = check_marks(load(marks))
                assert found["counts"][0]["status"] in may, (check, one["for"], found)
        # The worst of two marks counts, but the middle of all sunny spots.
        marks.write_text(json.dumps([*cases["wear"], *[cases["shade"][i] for i in (0, 0, 1)]]))
        counts = {row["check"]: row for row in check_marks(load(marks))["counts"]}
        assert counts["wear"]["status"] == "note" and counts["wear"]["for"] == "bad", counts
        assert counts["shade"]["status"] == "pass", counts

        # Bright grains low in the picture are sand or grass, but streaks there are rain. A thin snow is worth a look.
        sand, wet = plain(60), plain(60)
        for x, y in ((x, y) for x in range(10, W - 10, 14) for y in range(710, 940, 14)):
            sand[y:y + 4, x:x + 4] = 255
        for x, y in ((x, y) for x in range(20, W - 20, 40) for y in range(720, 920, 45)):
            wet[y:y + 22, x:x + 3] = 85
        for check, name, picture, status in (("snow", "sand", sand, "miss"), ("snow", "thin", dots(45, (4, 4)), "note"),
                                             ("rain", "low", wet, "pass")):
            marks.write_text(json.dumps([mark(root, check, name, {}, picture)]))
            assert check_marks(load(marks))["counts"][0]["status"] == status, name

        # A patch that moved, and a time in a film.
        moved = mark(root, "magic-light", "moved", {"patch": TWO["light"], "patch before": TWO["shade"]},
                     (halves(80, 200), halves(20, 140)))
        timed = {"check": "magic-light", "for": "timed", "before": .05,
                 "boxes": {"patch": [30 / W, 60 / H, 6 / W, 10 / H]},
                 **{key: cases["magic-sparks"][0][key] for key in ("video", "at")}}
        marks.write_text(json.dumps([moved, timed]))
        assert [row["value"] > 2 for row in check_marks(load(marks))["spots"]] == [True, True]

        for wrong, says in (({"check": "seen"}, "seen"), ({"for": ""}, "for"), ({"picture": "gone.png"}, "gone.png"),
                            ({"boxes": {"light": [0, 0, 1, 1]}}, "'shade'"),
                            ({"boxes": {**TWO, "shade": [.9, 0, .5, .1]}}, "'shade'"),
                            ({"boxes": {**TWO, "shade": [.1, .1, .002, .002]}}, "'shade'"),   # nobody sees two pixels
                            ({"boxes": {**TWO, "shade": [0, "0.6", .1, .1]}}, "'shade'"),
                            ({"boxes": {**TWO, "shade": [0, .6, .1]}}, "'shade'"), ({"boxes": [0, .6, .1, .1]}, "boxes"),
                            ({"for": 7}, "for"), ({"check": ["shade"]}, "check"), ({"picture": 7}, "there is no")):
            marks.write_text(json.dumps([{**cases["shade"][0], **wrong}]))
            said = run(marks)
            assert said.returncode == 2 and says in said.stderr and "Traceback" not in said.stderr, (wrong, said)
            assert "Mark 1" in said.stderr, (wrong, said)
        for wrong in ("shade", {**cases["magic-sparks"][0], "until": "1.2"},
                      {**cases["glow"][0], "boxes": {"thing": [0, 0, 1, 1]}}):
            marks.write_text(json.dumps([cases["shade"][0], wrong]))
            said = run(marks)
            assert said.returncode == 2 and "Mark 2" in said.stderr and "Traceback" not in said.stderr, (wrong, said)

        # In a black picture there is nothing to measure, and nobody sees light that goes from 0 to 3 of 255.
        black = [mark(root, "shade", "black", TWO, halves(0, 3)),
                 mark(root, "edge", "black", {"water": [0, .6, 1, .1]}, plain(0)),
                 mark(root, "magic-light", "black", {"patch": MIDDLE}, (plain(0), plain(3)))]
        marks.write_text(json.dumps(black))
        assert [spot["value"] for spot in check_marks(load(marks))["spots"]] == [None] * 3

        # The command, in an episode.
        qa = root / "Film/qa"
        for folder in (qa, root / "Film/02_script", root / "Film/01_formula", root / "Film/03_plans"):
            folder.mkdir(parents=True)
        story, marks = root / "Film/01_formula/beat-table.md", qa / "marks.json"
        bad = {**cases["shade"][1], "picture": "../../" + cases["shade"][1]["picture"]}
        marks.write_text(json.dumps([bad]))
        story.write_text("Rules: new\n")
        out, sheet = qa / "new/frame_checks.json", qa / "new/sheet.jpg"
        said = run(marks, "--json", str(out), "--sheet", str(sheet))
        assert said.returncode == 1 and "[shade]" in said.stdout, said
        report = json.loads(out.read_text())
        assert report["tool"] == "kreelux.frame_checks" and report["counts"][0]["status"] == "miss"
        assert (report["spots"][0]["check"], report["spots"][0]["for"]) == ("shade", "bad")
        picture = (qa / bad["picture"]).resolve()
        assert report["pictures"] == {str(picture): hashlib.sha256(picture.read_bytes()).hexdigest()}
        assert Image.open(sheet).height > 400
        story.write_text("Rules: new\n\n| Exception | Reason |\n| --- | --- |\n| shade | The whole film is in fog |\n")
        assert run(marks).returncode == 0
        story.write_text("Rules: new\n")
        (root / "Film/03_plans/blueprint_approval.json").write_text('{"duration_seconds": "601/2"}')
        said = run(marks)
        assert said.returncode == 0 and said.stdout.count("note") == 1, said   # over 240 s the numbers are only notes
        (root / "Film/03_plans/blueprint_approval.json").unlink()
        story.write_text("")
        for folder in (root / "Film/02_script", root / "Film/01_formula", root / "Film/03_plans"):
            os.utime(folder, (START.timestamp() - 3600,) * 2)
        out.unlink()
        said = run(marks, "--json", str(out))
        assert said.returncode == 0 and "keeps the rules" in said.stdout and not out.exists(), said
        assert run(marks, "--rules", "new").returncode == 1
    print("frame_checks tests passed")


if __name__ == "__main__":
    main()

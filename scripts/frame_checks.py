# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "opencv-python-headless", "pillow>=10.1"]
# ///
r"""Measure light, magic, water, wear, dust, rain and snow in the marked test frames of a video.

    uv run "$HOME/.codex/skills/kreelux/scripts/frame_checks.py" EPISODE/qa/marks.json \
      --json EPISODE/qa/frame_checks.json --sheet EPISODE/qa/marks.jpg

MARKS is a list. Each mark has a check, "for" (the first cell of its row in the plan), a picture or a "video" with "at"
in seconds, and boxes as shares of the picture [x, y, width, height]. Paths start at the MARKS file.

    [{"check": "shade", "for": "beach", "picture": "beach.png",
      "boxes": {"light": [0.72, 0.86, 0.10, 0.03], "shade": [0.28, 0.87, 0.10, 0.03]}},
     {"check": "magic-light", "for": "the string", "video": "test.mp4", "before": 28.367, "at": 28.533,
      "boxes": {"patch": [0.23, 0.60, 0.07, 0.06]}}]

shade, shade-sunset, shade-room  light, shade: the same material at its lightest and darkest. Not in rain, snow or dusk
magic-light   patch: skin or cloth beside the thing. "before" is the picture or time just before, "at" the brightest one
magic-sparks, spark-life  video. "at" is when the burst starts. "until" (else 1.2 s later) must come before the next cut
glow, star    thing: close round the glowing thing. For a string, round a short piece of it
mirror        thing: what stands over the water. The box ends at the waterline
edge          water: a strip of plain water that reaches the left edge of the picture, the right one or both
wear          side: the main painted or metal side of the star thing
dust          video, with half a second before and after "at"
rain, snow    a picture
wet-ground    ground: the same patch in the dry picture ("before") and the wet or white one
A thing that moved between the two pictures gets a second box, such as "patch before".

Use pictures without captions. "shade" is the middle of all its spots, any other number the worst one. The limits are in
targets.py. Exits 1 on a miss without a written reason. A video begun before the targets keeps its own rules,
unless --rules new.
"""

import argparse
import hashlib
import json
import subprocess
from collections.abc import Callable, Iterator
from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from production_blueprints import _read_json as read_json
from targets import LIMITS, episode, is_long, judge, lines, reasons, why

H = 960  # every picture is measured at this height, as the limits were
LUMA = np.array([.2126, .7152, .0722])
DARK = .002  # of full light. Anything darker is black, and there is nothing to measure
Spot = tuple[float, float, float]  # x, y and width


def frames(video: Path, start: float, end: float) -> Iterator[tuple[float, np.ndarray]]:
    """(time, picture) for every frame between two times."""
    shape = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height,r_frame_rate", "-of", "json", str(video)],
                           check=True, capture_output=True, text=True)
    stream = json.loads(shape.stdout)["streams"][0]
    width, height, rate = stream["width"], stream["height"], float(Fraction(stream["r_frame_rate"]))
    first, last = round(max(start, 0) * rate), round(end * rate)
    ffmpeg = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{max(0, (first - .5) / rate):.5f}",
                               "-i", str(video), "-map", "0:v:0", "-fps_mode", "passthrough",
                               "-frames:v", str(last - first + 1), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                              stdout=subprocess.PIPE)
    with ffmpeg:
        for number in range(first, last + 1):
            data = ffmpeg.stdout.read(width * height * 3)
            if len(data) < width * height * 3:
                break
            yield number / rate, shrink(np.frombuffer(data, np.uint8).reshape(height, width, 3))


def shrink(picture: np.ndarray) -> np.ndarray:
    height, width = picture.shape[:2]
    return cv2.resize(picture, (round(width * H / height), H), interpolation=cv2.INTER_AREA)


def look(mark: dict, when: str = "at") -> np.ndarray:
    """The marked picture, or with "before" the one it is compared with."""
    if "video" in mark:
        picture = next((picture for _, picture in frames(mark["video"], mark[when], mark[when])), None)
        if picture is None:
            raise ValueError(f"{mark['video']} has no picture at {mark[when]} s")
        return picture
    with Image.open(mark["picture" if when == "at" else "before"]) as image:
        return shrink(np.asarray(image.convert("RGB")))


def edges(picture: np.ndarray, box: list[float]) -> tuple[int, int, int, int]:
    """Left, top, right and bottom of a box in pixels."""
    height, width = picture.shape[:2]
    x, y, w, h = box
    return round(x * width), round(y * height), round((x + w) * width), round((y + h) * height)


def cut(picture: np.ndarray, box: list[float]) -> np.ndarray:
    left, top, right, bottom = edges(picture, box)
    return picture[top:bottom, left:right]


def boxes(mark: dict, when: str) -> dict[str, list[float]]:
    """The boxes of one of the two pictures. "patch before" is where the patch was in the first one."""
    every = mark.get("boxes", {})
    return {name: every.get(f"{name} {when}", box) for name, box in every.items() if not name.endswith(" before")}


def before_after(mark: dict, name: str) -> list[np.ndarray]:
    """The mean colour of one patch in both pictures."""
    return [cut(look(mark, when), boxes(mark, when)[name]).reshape(-1, 3).mean(0) for when in ("before", "at")]


def light(colour: np.ndarray) -> np.ndarray:
    """Real light instead of screen brightness, 0 to 1."""
    share = colour / 255
    return np.where(share <= .04045, share / 12.92, ((share + .055) / 1.055) ** 2.4) @ LUMA


def shade(mark: dict) -> tuple[float | None, dict]:
    picture = look(mark)
    lit, dark = (np.median(light(cut(picture, mark["boxes"][name]))) for name in ("light", "shade"))
    return lit / (dark + 1e-4) if lit >= DARK else None, {}


def magic_light(mark: dict) -> tuple[float | None, dict]:
    before, after = (light(colour) for colour in before_after(mark, "patch"))
    return after / max(before, 1e-4) if after >= DARK else None, {}


def wet_ground(mark: dict) -> tuple[float, dict]:
    """The colour that changes most: snow on sunny sand is hardly lighter, but it is white."""
    before, after = before_after(mark, "ground")
    return np.abs(after - before).max(), {}


def blobs(mask: np.ndarray) -> Iterator[tuple[int, int, int, int, int, float, float, np.ndarray]]:
    """Left, top, width, height, area, middle x, middle y and the pixels of every spot."""
    count, labels, stats, centres = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    for i in range(1, count):
        x, y, w, h, area = map(int, stats[i])
        yield x, y, w, h, area, *centres[i], labels[y:y + h, x:x + w] == i


def specks(picture: np.ndarray) -> list[Spot]:
    """Small round spots with a glowing core."""
    green = cv2.morphologyEx(picture[..., 1], cv2.MORPH_TOPHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)))
    brightest, found = picture.max(2), []
    for x, y, w, h, area, cx, cy, spot in blobs(green > 45):
        caption = .60 < cy / H < .73 and .25 < cx / picture.shape[1] < .75
        if (area >= 5 and max(w, h) <= min(16, 2 * min(w, h)) and area >= .5 * w * h
                and brightest[y:y + h, x:x + w][spot].max() >= 235 and cy >= 34 and not caption):
            found.append((cx, cy, 2 * (area / np.pi) ** .5))
    return found


def burst(mark: dict) -> tuple[float, list[tuple[float, list[Spot]]]]:
    """How many specks the picture had just before the burst, and the specks of every frame."""
    at = mark["at"]
    found = [(time, specks(picture)) for time, picture in frames(mark["video"], at - .1, mark.get("until", at + 1.2))]
    earlier = [len(spots) for time, spots in found if time < at - .01]
    return float(np.median(earlier)) if earlier else 0, found


def magic_sparks(mark: dict) -> tuple[float, dict]:
    usual, found = burst(mark)
    return max([0, *(len(spots) - usual for time, spots in found if time >= mark["at"] - .01)]), {}


def spark_life(mark: dict) -> tuple[float | None, dict]:
    """Specks are followed from frame to frame. Nine in ten live no longer than the answer."""
    _, found = burst(mark)
    tracks: list[list[tuple[int, float, float]]] = []
    live: list[list[tuple[int, float, float]]] = []
    for i, (_, spots) in enumerate(found):
        free, going = {j: spot[:2] for j, spot in enumerate(spots)}, []
        for track in live:
            x, y = track[-1][1:]
            if len(track) > 1:   # it goes on as it went
                x, y = 2 * x - track[-2][1], 2 * y - track[-2][2]
            gap, j = min(((np.hypot(a - x, b - y), j) for j, (a, b) in free.items()), default=(H, None))
            if gap < .035 * H:
                track.append((i, *free.pop(j)))
                going.append(track)
        fresh = [[(i, *spot)] for spot in free.values()]
        tracks += fresh
        live = going + fresh
    lives = [len(track) for track in tracks if len(track) >= 3 and found[track[0][0]][0] >= mark["at"] - .01]
    return float(np.percentile(lives, 90)) * (found[1][0] - found[0][0]) if lives else None, {}


def glow(mark: dict) -> tuple[float | None, dict]:
    """Across the short side of the box: how far the thing's colour reaches, over the width of the thing itself."""
    picture, box = cv2.GaussianBlur(look(mark), (0, 0), 1).astype(float), mark["boxes"]["thing"]
    left, top, right, bottom = edges(picture, box)
    if right - left > bottom - top:
        picture, left, top, right, bottom = picture.transpose(1, 0, 2), top, left, bottom, right
    reach = max(70, 4 * (right - left))
    wide = np.full((bottom - top, picture.shape[1] + 2 * reach, 3), np.nan)   # nothing is known beyond the picture
    wide[:, reach:-reach] = picture[top:bottom]
    ends = np.r_[:reach // 5, -(reach // 5):0]
    middle = (left + right) // 2 + reach
    around = wide[:, middle - reach:middle + reach + 1][:, ends]
    if np.isnan(around).all():
        raise ValueError("the box must go close round the glowing thing, with some of the picture beside it")
    far = np.nanmedian(around, (0, 1))
    rows = []
    for row in wide:   # a slanted string is somewhere else in every row
        away = np.linalg.norm(row[left + reach:right + reach] - far, axis=1)
        centre = left + reach + round(float(np.flatnonzero(away >= away.max() / 2).mean()))
        rows.append(row[centre - reach:centre + reach + 1])
    profile = np.median(rows, 0)
    colour = profile[reach - 2:reach + 3].mean(0) - np.nanmedian(profile[ends], 0)
    strength = (profile - np.nanmedian(profile[ends], 0)) @ colour / max(np.linalg.norm(colour), 1e-6)

    def width(over: float) -> int:
        there = strength > over
        return sum(next((n for n in range(reach) if not side[n]), reach)
                   for side in (there[reach:], there[reach - 1::-1]))

    thing = width(np.nanmax(strength[reach - 10:reach + 11]) / 2)
    return (width(10) / thing if thing else None), {"thing": round(thing / H, 4)}


def star(mark: dict) -> tuple[float, dict]:
    """From the brightest point, four arms go on while they are brighter than what is beside them."""
    picture = look(mark).astype(np.float32)
    left, top, right, bottom = edges(picture, mark["boxes"]["thing"])
    total = cv2.GaussianBlur(picture.sum(2), (0, 0), 2)[top:bottom, left:right]
    y, x = np.add(np.unravel_index(total.argmax(), total.shape), (top, left))
    grey = np.pad(cv2.GaussianBlur(picture.mean(2), (0, 0), .8), 20, mode="edge")
    body = max(8, (right - left) // 2, (bottom - top) // 2)

    def arm(x: int, y: int, dx: int, dy: int) -> int:
        length, step = 0, body
        while (step - max(length, body) <= 6 and 8 <= x + dx * step < picture.shape[1] - 8
               and 8 <= y + dy * step < H - 8):
            line = [grey[y + dy * step + abs(dx) * q + 20, x + dx * step + abs(dy) * q + 20] for q in range(-7, 8)]
            if max(line[6:9]) - np.mean(line[:3] + line[-3:]) > 6:
                length = step
            step += 1
        return length

    # The best row and column near the point are those whose shorter arm is longest: a star, not one edge.
    across = max(([arm(x, y + k, -1, 0), arm(x, y + k, 1, 0)] for k in range(-9, 10)), key=min)
    down = max(([arm(x + k, y, 0, -1), arm(x + k, y, 0, 1)] for k in range(-9, 10)), key=min)
    return min(sum(across), sum(down)) / H, {}


def mirror(mark: dict) -> tuple[float, dict]:
    """The thing upside down against the water under it, at the best of several heights and lengths.

    A mirror is as clear (match) as it is strong (contrast): glitter has contrast but shows something else."""
    picture = cv2.GaussianBlur(look(mark), (0, 0), 3).astype(np.float32)
    left, top, right, bottom = edges(picture, mark["boxes"]["thing"])
    thing, best = picture[top:bottom, left:right][::-1], (-1.0, 0.0)
    for line in range(bottom - round(.025 * H), bottom + round(.025 * H) + 1, 3):
        for stretch in np.arange(.5, 1.31, .1):
            tall = round((bottom - top) * stretch)
            water = picture[line:line + tall, left:right]
            if len(water) < max(12, .45 * tall):
                continue
            image = cv2.resize(thing, (right - left, tall), interpolation=cv2.INTER_AREA)[:len(water)]
            a, b = (part - part.mean((0, 1)) for part in (image, water))
            match = ((a * b).sum((0, 1)) / np.sqrt((a * a).sum((0, 1)) * (b * b).sum((0, 1)) + 1e-6)).mean()
            best = max(best, (float(match), float(b.std((0, 1)).mean() / max(a.std((0, 1)).mean(), 1e-6))))
    match, strength = best
    return max(match, 0) * strength, {"match": round(match, 2), "strength": round(strength, 2)}


def edge(mark: dict) -> tuple[float | None, dict]:
    """The outer 1.5% of the picture against the water 5 to 8% in. "middle" is the same step away from the edges."""
    x, y, w, h = mark["boxes"]["water"]
    picture = look(mark)
    if light(cut(picture, [x, y, w, h])).mean() < DARK:
        return None, {}
    strip = cut(cv2.cvtColor(picture.astype(np.float32) / 255, cv2.COLOR_RGB2LAB), [0, y, 1, h])
    width = strip.shape[1]

    def step(outer: float, inner: float) -> float:
        a, b = (strip[:, round(at * width):round((at + size) * width)].mean((0, 1))
                for at, size in ((outer, .015), (inner, .03)))
        return float(np.linalg.norm(a - b))

    sides = [step(*side) for side, there in (((0, .05), x < .01), ((.985, .92), x + w > .99)) if there]
    if not sides:
        raise ValueError("the water box must reach the left or right edge of the picture")
    inside = np.arange(max(x, .1), min(x + w, .9) - .08, .05)
    middle = {"middle": round(float(np.median([step(at, at + .05) for at in inside])), 1)} if len(inside) else {}
    return max(sides), middle


def wear(mark: dict) -> tuple[float, dict]:
    """How much the lightness changes over 2 to 8 pixels: stains, chips and joints, no grain and no big shadows."""
    side = cut(cv2.cvtColor(look(mark).astype(np.float32) / 255, cv2.COLOR_RGB2LAB)[..., 0], mark["boxes"]["side"])
    fine, broad = (cv2.GaussianBlur(side, (0, 0), size, borderType=cv2.BORDER_REFLECT) for size in (2, 8))
    return float((fine - broad).std()), {}


def smooth(picture: np.ndarray, inner: int, limit: float) -> np.ndarray:
    """Where the ring round a pixel hardly changes. On anything else a speck is texture."""
    y, x = np.mgrid[-11:12, -11:12]
    ring = ((np.hypot(x, y) >= inner) & (np.hypot(x, y) <= 11)).astype(np.float32)
    ring /= ring.sum()
    grey = picture.astype(np.float32) @ LUMA.astype(np.float32)
    mean = cv2.filter2D(grey, -1, ring)
    return np.sqrt(np.maximum(cv2.filter2D(grey * grey, -1, ring) - mean * mean, 0)) < limit


def falling(mark: dict) -> tuple[float, dict]:
    """Streaks or flakes before smooth things, without the captions. Below them sand and grass look like snow."""
    picture, rain = look(mark), mark["check"] == "rain"
    bright = picture.max(2) if rain else picture.min(2)   # the darkest channel, so that green needles are no flakes
    top = cv2.morphologyEx(bright, cv2.MORPH_TOPHAT, np.ones((1, 9) if rain else (11, 11), np.uint8))
    flat, count = smooth(picture, 5, 9 if rain else 5), 0
    for _, _, w, h, area, cx, cy, _ in blobs(top > (9 if rain else 12)):
        if cy >= 34 and (cy <= .61 * H or rain and cy >= .73 * H) and flat[int(cy), int(cx)]:
            count += h >= 14 and w <= max(5, h * .25) if rain else area >= 3 and max(w, h) <= 9
    return count, {}


def lay(picture: np.ndarray, onto: np.ndarray) -> np.ndarray:
    """One frame laid over another, so that the camera stands still."""
    old, new = (cv2.cvtColor(image, cv2.COLOR_RGB2GRAY) for image in (onto, picture))
    points = cv2.goodFeaturesToTrack(old, 700, .005, 9)
    if points is None or len(points) < 4:
        return picture
    moved, found, _ = cv2.calcOpticalFlowPyrLK(old, new, points, None, winSize=(25, 25), maxLevel=4)
    found = found[:, 0] == 1
    matrix = cv2.findHomography(moved[found], points[found], cv2.RANSAC, 1.5)[0] if found.sum() >= 4 else None
    if matrix is None:
        return picture
    return cv2.warpPerspective(picture, matrix, onto.shape[1::-1], borderMode=cv2.BORDER_REPLICATE)


def dust(mark: dict) -> tuple[float | None, dict]:
    """Specks that drift in front of smooth things. The room without them is the middle of the frames round this one.

    They are only seen before smooth things, so the number is for a whole picture of such ground."""
    found = list(frames(mark["video"], mark["at"] - .5, mark["at"] + .5))
    if len(found) < 5:
        return None, {}
    now = min(range(len(found)), key=lambda i: abs(found[i][0] - mark["at"]))
    picture = found[now][1]
    laid = [picture if i == now else lay(other, picture) for i, (_, other) in enumerate(found)][::2]
    room = np.median(np.stack(laid), 0).astype(np.uint8)
    busy = (np.abs(picture.astype(int) - room).max(2) > 12).astype(np.uint8)   # people and other big things that move
    busy = cv2.morphologyEx(busy, cv2.MORPH_OPEN, np.ones((6, 6), np.uint8))
    busy = cv2.dilate(busy, np.ones((25, 25), np.uint8)) > 0
    width = picture.shape[1]
    busy[int(.61 * H):int(.73 * H), int(.2 * width):int(.8 * width)] = True
    busy[:12] = busy[-12:] = busy[:, :12] = busy[:, -12:] = True
    bright, flat = picture.max(2), smooth(picture, 4, 5)
    top = cv2.morphologyEx(bright, cv2.MORPH_TOPHAT, np.ones((9, 9), np.uint8))
    new = (bright.astype(int) - room.max(2) > 60) & (top > 60) & ~busy
    seen = sum(area <= 30 and max(w, h) <= 8 and flat[int(cy), int(cx)] for _, _, w, h, area, cx, cy, _ in blobs(new))
    share = float((~busy & flat)[::6, ::6].mean())
    return round(seen / max(share, .02)), {"seen": int(seen), "smooth": round(share, 2)}


# check: (how it is measured, its boxes)
CHECKS: dict[str, tuple[Callable[[dict], tuple[float | None, dict]], tuple[str, ...]]] = {
    **dict.fromkeys(("shade", "shade-sunset", "shade-room"), (shade, ("light", "shade"))),
    "magic-light": (magic_light, ("patch",)), "magic-sparks": (magic_sparks, ()), "spark-life": (spark_life, ()),
    "glow": (glow, ("thing",)), "star": (star, ("thing",)), "mirror": (mirror, ("thing",)), "edge": (edge, ("water",)),
    "wear": (wear, ("side",)), "dust": (dust, ()), "rain": (falling, ()), "snow": (falling, ()),
    "wet-ground": (wet_ground, ("ground",)),
}
FILMS, PAIRS = ("magic-sparks", "spark-life", "dust"), ("magic-light", "wet-ground")


def called(number: int, mark: dict) -> str:
    return f"Mark {number} ({mark['check']}, {mark['for']})"


def load(path: Path) -> list[dict]:
    """The marks with their full paths. A mark that can't be measured is an error that names it."""
    marks = read_json(path)
    if not isinstance(marks, list) or not marks:
        raise ValueError(f"{path} must hold a list of marks")
    for number, mark in enumerate(marks, 1):
        name = f"Mark {number}"
        if not isinstance(mark, dict):
            raise ValueError(f'{name}: write it as {{"check": ..., "for": ...}}, not {mark!r}')
        if mark.get("check") not in list(CHECKS):
            raise ValueError(f"{name}: no check {mark.get('check')!r}. Choose from {', '.join(CHECKS)}")
        if not mark.get("for") or not isinstance(mark["for"], str):
            raise ValueError(f'{name}: "for" must name its row in the plan')
        name, film = called(number, mark), "video" in mark
        if film == ("picture" in mark) or not film and mark["check"] in FILMS:
            more = "" if mark["check"] in FILMS else ' or a "picture"'
            raise ValueError(f'{name}: needs a "video" with "at"{more}')
        for key in ("at",) * film + ("until",) * (film and "until" in mark) + ("before",) * (mark["check"] in PAIRS):
            if not isinstance(mark.get(key), (int, float) if film else str):
                raise ValueError(f'{name}: "{key}" must be ' + ("a time in seconds" if film else "a picture"))
        for key in ("video",) if film else ("picture", "before"):
            if key in mark:
                mark[key] = (path.parent / str(mark[key])).resolve()
                if not mark[key].is_file():
                    raise ValueError(f"{name}: there is no {mark[key]}")
        given = mark.get("boxes", {})
        if not isinstance(given, dict):
            raise ValueError(f'{name}: "boxes" needs a name for each box, such as {{"patch": [x, y, width, height]}}')
        for box in {*CHECKS[mark["check"]][1], *given}:
            sizes = given.get(box)
            fits = isinstance(sizes, list) and len(sizes) == 4 and all(isinstance(size, (int, float)) for size in sizes)
            if fits:
                x, y, w, h = sizes
                fits = min(x, y) >= 0 and min(w, h) >= .01 and max(x + w, y + h) <= 1.001
            if not fits:
                raise ValueError(f"{name}: box {box!r} must be [x, y, width, height] in shares of the picture, "
                                 "at least 0.01 wide and high")
    return marks


def check_marks(marks: list[dict], let: dict[str, str] | None = None, soft: bool = False) -> dict:
    """Every mark's own number (spots), and one judged number for each check (counts) with its worst mark's name."""
    spots = []
    for number, mark in enumerate(marks, 1):
        try:
            value, more = CHECKS[mark["check"]][0](mark)
        except (ArithmeticError, LookupError, OSError, ValueError, subprocess.CalledProcessError, cv2.error) as error:
            raise ValueError(f"{called(number, mark)} can't be measured: {error}") from error
        value = None if value is None else round(float(value), 2)
        spots.append({"check": mark["check"], "for": mark["for"], "value": value, **more})
    counts = []
    for check in dict.fromkeys(spot["check"] for spot in spots):
        mine = [spot for spot in spots if spot["check"] == check]
        nothing = [spot for spot in mine if spot["value"] is None]
        worst = (nothing or [(min if LIMITS[check][1] is not None else max)(mine, key=lambda spot: spot["value"])])[0]
        value = worst["value"]
        if check == "shade" and not nothing:
            value = round(float(np.median([spot["value"] for spot in mine])), 2)
        counts.append({**judge(check, value, let, soft), "for": worst["for"]})
    paths = {path for mark in marks for path in mark.values() if isinstance(path, Path)}
    return {"tool": "kreelux.frame_checks", "counts": counts, "spots": spots,
            "pictures": {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(paths)}}


def draw(marks: list[dict], spots: list[dict], out: Path) -> None:
    """Every marked picture with its boxes, for a person to see that both lie on the same material."""
    cells, font = [], ImageFont.load_default(26)
    for mark, spot in zip(marks, spots):
        for when in ("before", "at") if mark["check"] in PAIRS else ("at",):
            image = Image.fromarray(look(mark, when))
            pen = ImageDraw.Draw(image)
            for name, box in boxes(mark, when).items():
                left, top, right, bottom = edges(np.asarray(image), box)
                pen.rectangle((left, top, right, bottom), outline="yellow", width=3)
                pen.text((left, top - 32), name, "yellow", font, stroke_width=2, stroke_fill="black")
            title = f"{mark['check']}: {mark['for']}\n{spot['value'] if when == 'at' else 'before'}"
            pen.text((6, 4), title, "white", font, stroke_width=3, stroke_fill="black")
            image.thumbnail((H, H // 2))
            cells.append(image)
    wide, columns = max(cell.width for cell in cells) + 4, 6
    sheet = Image.new("RGB", (wide * min(columns, len(cells)), (H // 2 + 4) * -(-len(cells) // columns)))
    for i, cell in enumerate(cells):
        sheet.paste(cell, (i % columns * wide, i // columns * (H // 2 + 4)))
    sheet.save(out)


def seconds(folder: Path) -> float:
    """The approved length of the film, 0 while nobody approved one."""
    receipt = folder / "03_plans/blueprint_approval.json"
    return float(Fraction(json.loads(receipt.read_text(encoding="utf-8"))["duration_seconds"])) if receipt.is_file() else 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("marks", type=Path, metavar="MARKS.json")
    parser.add_argument("--json", type=Path, help="write the numbers and the pictures' checksums")
    parser.add_argument("--sheet", type=Path, help="write the marked pictures with their boxes")
    parser.add_argument("--rules", choices=("old", "new"), help="settle whether the new targets are for this video")
    args = parser.parse_args()
    rules, reason = why(args.marks)
    if (args.rules or rules) == "old":
        print(f"An older video ({reason}). It keeps the rules it began with, so nothing was checked.")
        return
    folder = episode(args.marks)
    try:
        marks = load(args.marks)
        found = check_marks(marks, reasons(folder) if folder else None, bool(folder) and is_long(folder, seconds(folder)))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
    for out in filter(None, (args.json, args.sheet)):
        out.parent.mkdir(parents=True, exist_ok=True)
    if args.json:
        args.json.write_text(json.dumps(found, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.sheet:
        draw(marks, found["spots"], args.sheet)
    for spot in found["spots"]:
        print(f"        {spot['check']}, {spot['for']}: {'nothing found' if spot['value'] is None else spot['value']}")
    print(lines(found["counts"]))
    raise SystemExit(any(row["status"] == "miss" for row in found["counts"]))


if __name__ == "__main__":
    main()

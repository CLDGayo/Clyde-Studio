# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "pillow>=10"]
# ///
r"""List the captions that sit on a character's face, from the take's own motion record.

    uv run "$HOME/.codex/skills/kreelux/scripts/caption_faces.py" 04_three/take/take.json \
      04_three/take/review/rough-cut.mp4.captions.json

world.ndjson and the GLB must be beside take.json. Works on the rough cut and on the delivered film, because both
encodes save a .captions.json. The list is not a verdict: it cannot see that a face is behind something. Look at each
listed frame. Reframe the shot in Three.js, or move the words of that span with burn_captions.py --protect.
"""

import argparse
import hashlib
import json
import struct
from functools import cache
from pathlib import Path
from typing import NamedTuple

import numpy as np
from burn_captions import render_caption

COVER = 0.10  # the share of the eyes-to-mouth area under the words that is worth a look
SMALL = 0.06  # a face narrower than this share of the picture is too small to read anyway
GAP = 12  # frames without overlap that still count as one place
BRIEF = 0.25  # seconds. Nobody reads a face that a word touches for less.


class Row(NamedTuple):
    shot: str
    face: str
    first: int
    last: int
    worst: int
    cover: float
    total: float  # cover added up over the frames, so a long touch ranks above a short one
    frames: int
    words: list[str]


def local(node: dict) -> np.ndarray:
    if "matrix" in node:
        return np.array(node["matrix"], float).reshape(4, 4).T
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    m = np.eye(4)
    m[:3, :3] = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                          [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                          [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]) * node.get("scale", (1, 1, 1))
    m[:3, 3] = node.get("translation", (0, 0, 0))
    return m


def face_quads(glb: Path, selectors: list[str]) -> dict[str, np.ndarray]:
    """The eyes-to-mouth part of each face plate, in its selector's own space. Faces look along +Z."""
    with glb.open("rb") as stream:
        size = struct.unpack("<I", stream.read(20)[12:16])[0]
        data = json.loads(stream.read(size))
    nodes = data["nodes"]
    index = {node.get("name"): i for i, node in enumerate(nodes)}

    def corners(i: int, m: np.ndarray) -> list[np.ndarray]:
        found = []
        for part in data["meshes"][nodes[i]["mesh"]]["primitives"] if "mesh" in nodes[i] else ():
            box = data["accessors"][part["attributes"]["POSITION"]]
            found += [(m @ (x, y, z, 1))[:3] for x, y, z in np.array(np.meshgrid(*zip(box["min"], box["max"]))).T.reshape(-1, 3)]
        return found + [p for child in nodes[i].get("children", ()) for p in corners(child, m @ local(nodes[child]))]

    quads = {}
    for name in selectors:
        points = np.array(corners(index[name], np.eye(4)))
        (x0, y0, _), (x1, y1, z) = points.min(0), points.max(0)
        x, y = lambda u: x0 + u * (x1 - x0), lambda v: y0 + v * (y1 - y0)
        quads[name] = np.array([(x(.15), y(.15), z, 1), (x(.85), y(.15), z, 1), (x(.85), y(.8), z, 1), (x(.15), y(.8), z, 1)])
    return quads


def on_screen(quad: np.ndarray, world: np.ndarray, view: np.ndarray, yfov: float, aspect: float) -> tuple | None:
    """The face's box in the picture, 0 to 1 from the top left. None when it is hidden, turned away or behind us."""
    if abs(np.linalg.det(world[:3, :3])) < 1e-9:
        return None  # an expression that is switched off
    p = (view @ world @ quad.T).T[:, :3]
    if (p[:, 2] > -.02).any() or np.cross(p[1] - p[0], p[3] - p[0]) @ p.mean(0) >= 0:
        return None
    half = np.tan(np.radians(yfov) / 2)
    x, y = p[:, 0] / -p[:, 2] / half / aspect, p[:, 1] / -p[:, 2] / half
    return (1 + x.min()) / 2, (1 - y.max()) / 2, (1 + x.max()) / 2, (1 - y.min()) / 2


def check(take_path: Path, captions_path: Path) -> list[Row]:
    take, captions = (json.loads(p.read_text(encoding="utf-8")) for p in (take_path, captions_path))
    count = take["end"] - take["start"] + 1
    width, height = captions["size"]
    if captions["frames"] != count or width * take["height"] != height * take["width"]:
        raise ValueError("The captions and the take are not the same cut.")
    if not take.get("faces"):
        raise ValueError("take.json lists no faces, so nothing was checked.")

    @cache
    def ink(text: str) -> tuple:
        left, top, right, bottom = render_caption(text, (width, height), captions["font"]).getbbox()
        return left / width, top / height, right / width, bottom / height

    words, lanes = [None] * count, [0] * count
    for table, key, rows in ((words, "text", captions["events"]), (lanes, "shift_px", captions.get("lane_changes", ()))):
        for row in rows:
            table[row["frame"]:] = [row[key]] * (count - row["frame"])
    shots = {f: s["id"] for s in take["shots"] for f in range(s["start"], s["end"] + 1)}
    short = [group[0].split("_")[0] for group in take["faces"]]  # BOY_1 and BOY_2 keep their full names
    faces = {name: s if short.count(s) == 1 else group[0] for s, group in zip(short, take["faces"]) for name in group}
    glb = take_path.parent / take["glb"]
    quads = face_quads(glb, list(faces))
    found: list[Row] = []
    with (take_path.parent / "world.ndjson").open(encoding="utf-8") as stream:
        head = json.loads(next(stream))
        for path, key in ((take_path, "take_sha256"), (glb, "glb_sha256")):
            if head[key] != hashlib.sha256(path.read_bytes()).hexdigest():
                raise ValueError(f"world.ndjson was recorded from another version of {path.name}.")
        where = {name: i for i, name in enumerate(head["names"])}
        for line in stream:
            row = json.loads(line)
            frame, i = row["f"], row["f"] - take["start"]
            if words[i] is None:
                continue
            matrix = lambda name: np.array(row["matrices"][where[name]], float).reshape(4, 4).T
            view, (left, top, right, bottom) = np.linalg.inv(matrix(row["camera"])), ink(words[i])
            top, bottom = top + lanes[i] / height, bottom + lanes[i] / height
            for name, face in faces.items():
                box = on_screen(quads[name], matrix(name), view, row["yfov"], width / height)
                if not box or box[2] - box[0] < SMALL:
                    continue
                cover = (max(0, min(right, box[2]) - max(left, box[0])) * max(0, min(bottom, box[3]) - max(top, box[1]))
                         / ((box[2] - box[0]) * (box[3] - box[1])))
                if cover < COVER:
                    continue
                at = next((k for k, r in enumerate(found) if r.shot == shots[frame] and r.face == face
                           and frame - r.last <= GAP), None)
                if at is None:
                    found.append(Row(shots[frame], face, frame, frame, frame, cover, cover, 1, [words[i]]))
                    continue
                old = found[at]
                worst, most = (frame, cover) if cover > old.cover else (old.worst, old.cover)
                found[at] = old._replace(last=frame, worst=worst, cover=most, total=old.total + cover, frames=old.frames + 1,
                                         words=old.words + [words[i]] * (old.words[-1] != words[i]))
    return sorted((r for r in found if r.frames >= BRIEF * take["fps"]), key=lambda r: -r.total)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("take", type=Path, help="take.json, with its GLB and world.ndjson beside it")
    parser.add_argument("captions", type=Path, help="the .captions.json saved beside a captioned movie")
    args = parser.parse_args()
    rows = check(args.take, args.captions)
    print(f"{len(rows)} places where a caption may cover a face, worst first:")
    for r in rows:
        print(f"  {r.shot}  {r.first}-{r.last}  {r.face}  {r.cover:.0%} at frame {r.worst}  {' '.join(r.words)[:70]}")


if __name__ == "__main__":
    main()

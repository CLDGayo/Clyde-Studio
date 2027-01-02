# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "pillow>=10", "numba"]
# ///
r"""Count what the viewer sees of the world, in the finished Three.js scene of a take. No Blender.

    uv run "$HOME/.codex/skills/kreelux/scripts/world_scan.py" 04_three/take/take.json \
      [--json qa/world_scan.json] [--hero Clyde] [--rules new]

Twice a second it draws a small distance picture, 480 dots high, and knows for every dot which object it shows and how
far away that is. Things people know are found by their name in the scene (THINGS below): HOUSE_01, TREE_big_3, BOAT.
Everything inside a group with the thing's name is one thing, and so are loose pieces with one name and number, such as
HOUSE_1_front and HOUSE_1_roof. All other pieces go by where they stand: what is on a house belongs to that house.
A group of many things needs a plural name (HOUSES), or it counts as one.
LAND, PLACES and the open SEA are known from afar but are not counted. Wide shots are the ones with far or above in the
View column of plan 07. The limits are in targets.py. Exit 1 on a miss without a written reason.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import mmap
import re
import struct
import sys
from collections import Counter, defaultdict
from collections.abc import Callable
from itertools import groupby, product
from pathlib import Path

import numpy as np
from numba import njit
from PIL import Image

from targets import LIMITS, episode, is_long, judge, lines, plan, reasons, rows, why
from three_workprint import inputs, need

P = 1.7       # the height of a person, metres
HIGH = 480    # dots
DOTS = 40     # a thing with fewer dots is not seen
STEP = .5     # seconds
RINGS = (0, 30, 90, 200)
THINGS = ("[a-z]*house(?!_?plant)|cabin|cottage|hut|villa|shop|store|hotel|tower|building|church|castle|temple|barn|"
          "mill|windmill|tree|palm|pine|[a-z]*boat|ship|rock|boulder|wreck|iceberg|"
          "(?<!head_)(?<!tail_)(?:street)?lamp(?:post)?|car|truck|bus|train|bridge|statue|tent|book|shelf|shelve")
HILL = "hill|hillside|mountain|cliff|headland|island|valley|bluff|escarpment|volcano|canyon|dune|spire|peak|ridge|slope"
LAND = f"{HILL}|land|ground|terrain"
PLACES = "town|city|village|street|forest|woodland|skyline|harbou?r"
SEA = "sea|ocean|swell"
PART = ("window|door|roof|wall|chimney|awning|balcony|balconie|shutter|step|stair|sign|glass|frame|floor|light|trim|"
        "rail|railing|tile|plank|column|pillar|arm|gable|porch|porche|fence|gate|garden|yard|leaf|leave|foliage|frond|"
        "canopy|canopie|trunk|bark|branch|branche|twig|crown|needle|sail|mast|hull|deck|wheel|bulb|post|pole|base")
CARRY = {"wall", "roof", "trunk", "hull", "post", "pole", "base"}   # where one stands alone, a thing stands
WOODS = {"tree", "palm", "pine", "rock", "boulder", "iceberg"}   # only these grow into each other
LARGE = {"hotel", "tower", "building", "church", "castle", "temple", "ship", "rock", "boulder", "wreck", "iceberg", "train",
         "bridge", "lighthouse"}
BOOKS = {"book", "shelf", "shelve"}
ROOMS = {"cabin", "wheelhouse", "deckhouse", "tower", "bridge"}   # on one of these they are a part, no building
HOLDS = re.compile("[a-z]*boat|ship|car|truck|bus|train|church|castle|windmill|lighthouse|bridge")
NEAR = .7     # metres from the middle of a piece to the outline of its thing; a small boat beside another is farther off
WIDE = 20     # metres: one house is not wider
SIDE = re.compile(r"(?<![a-z])(front|back|left|right|side|top)$")   # HOUSE_1_left, but HOUSE_2_left_3 is a house
RIG = re.compile(r"_(root|rig)$", re.IGNORECASE)
BODY = re.compile(r"(?:^|_)(torso|body|head|leg|arm|hand|foot|face|hair|hips|neck)[-_]?[LR]?[-_]?\d*$", re.IGNORECASE)
SKY = "sky|horizon|cloud|sun|moon|star(?!_?thing)|haze|air"
FLAT = "road|asphalt|paving|paver|lane|kerb|sand|grass|meadow|turf|sod|soil|ground|snow|water|sea|ocean|surf|swamp"
TYPES = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
SIZES = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def words(names: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![a-z])({names})(e?s|)(?![a-z])", re.IGNORECASE)


THING, KNOWN, HILLS, LANDS, SEAS, SKIES, FLATS, PARTS, SETS = map(
    words, (THINGS, f"{THINGS}|{LAND}|{PLACES}", HILL, LAND, SEA, SKY, FLAT, PART, "scene|world|set|map|stage"))


def is_sky(name: str) -> bool:
    """SKY and CITY_SKY are, SKY_ISLAND and STAR_HOTEL are not."""
    found = SKIES.search(name)
    return bool(found and not KNOWN.search(name, found.end()))


def letters(name: str) -> str:
    return re.sub(r"[^a-z]", "", name.lower())


def turned(points: np.ndarray, way: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """x and z on the ground, along a direction and across it."""
    x, z, a, b = points[..., 0], points[..., 1], way[..., 0], way[..., 1]
    return x * a + z * b, z * a - x * b


def matrices(move: np.ndarray, turn: np.ndarray, size: np.ndarray) -> np.ndarray:
    x, y, z, w = np.moveaxis(turn / np.linalg.norm(turn, axis=-1, keepdims=True), -1, 0)
    out = np.zeros((*move.shape[:-1], 4, 4))
    out[..., :3, :3] = np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w),
                                 2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
                                 2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
                                -1).reshape(*move.shape[:-1], 3, 3) * size[..., None, :]
    out[..., :3, 3], out[..., 3, 3] = move, 1
    return out


class Scene:
    """A GLB, every mesh copy in it, and what the names say each copy is."""
    # ponytail: skinned and morphing meshes keep their rest shape, which only matters for people and waves up close

    def __init__(self, path: Path, times: np.ndarray, hero: str) -> None:
        with path.open("rb") as stream:
            self.raw = mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ)
        size = struct.unpack("<I", self.raw[12:16])[0]
        self.data, self.base = json.loads(self.raw[20:20 + size]), 28 + size
        nodes = self.data["nodes"]
        self.names = [re.sub(r"(?<=[a-z])(?=[A-Z])", "_", node.get("name", "")) for node in nodes]
        self.parent = np.full(len(nodes), -1)
        for i, node in enumerate(nodes):
            self.parent[node.get("children", [])] = i
        self.levels = [np.flatnonzero(self.parent < 0)]
        while len(level := np.flatnonzero(np.isin(self.parent, self.levels[-1]))):
            self.levels.append(level)
        self.still = {key: np.array([node.get(key, rest) for node in nodes], float)
                      for key, rest in (("translation", (0, 0, 0)), ("rotation", (0, 0, 0, 1)), ("scale", (1, 1, 1)))}
        self.fixed = {i: np.reshape(node["matrix"], (4, 4)).T for i, node in enumerate(nodes) if "matrix" in node}
        self.moves = [(to["node"], to["path"], self.sample(clip["samplers"][channel["sampler"]], times))
                      for clip in self.data.get("animations", ()) for channel in clip["channels"]
                      if (to := channel["target"])["path"] != "weights"]
        self.cameras = {node.get("name"): i for i, node in enumerate(nodes) if "camera" in node}
        self.shapes: dict[tuple[int, int], tuple] = {}
        self.holes: dict[int, np.ndarray] = {}
        self.copies(nodes)
        self.read_names(hero)

    def array(self, index: int) -> np.ndarray:
        accessor = self.data["accessors"][index]
        view = self.data["bufferViews"][accessor["bufferView"]]
        kind, wide = np.dtype(TYPES[accessor["componentType"]]), SIZES[accessor["type"]]
        start = self.base + view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
        out = np.ndarray((accessor["count"], wide), kind, self.raw, start,
                         (view.get("byteStride") or kind.itemsize * wide, kind.itemsize))
        return np.maximum(out / np.iinfo(kind).max, -1) if accessor.get("normalized") else out

    def sample(self, track: dict, times: np.ndarray) -> np.ndarray:
        need(track.get("interpolation") != "CUBICSPLINE", "Bake the motion to linear or step keys")
        keys, values = self.array(track["input"]).ravel().astype(float), self.array(track["output"]).astype(float)
        before = np.clip(np.searchsorted(keys, times + 1e-4, "right") - 1, 0, len(keys) - 1)
        after = np.minimum(before + 1, len(keys) - 1)
        share = np.clip((times - keys[before]) / np.maximum(keys[after] - keys[before], 1e-9), 0, 1)[:, None]
        if track.get("interpolation") == "STEP":
            return values[before]
        first, second = values[before], values[after]
        if values.shape[1] == 4:
            second = np.where((first * second).sum(1, keepdims=True) < 0, -second, second)
        return first * (1 - share) + second * share

    def copies(self, nodes: list[dict]) -> None:
        owner, turn, shape, local, boxes = [], [], [], [], []
        for i, node in enumerate(nodes):
            for part, piece in enumerate(self.data["meshes"][node["mesh"]]["primitives"] if "mesh" in node else ()):
                if piece.get("mode", 4) != 4:
                    continue
                spots = np.eye(4)[None]
                if held := node.get("extensions", {}).get("EXT_mesh_gpu_instancing", {}).get("attributes"):
                    many = self.data["accessors"][next(iter(held.values()))]["count"]
                    rest = {"TRANSLATION": (0, 0, 0), "ROTATION": (0, 0, 0, 1), "SCALE": (1, 1, 1)}
                    spots = matrices(*(self.array(held[key]).astype(float) if key in held
                                       else np.tile(np.float64(still), (many, 1)) for key, still in rest.items()))
                low, high = self.shape(node["mesh"], part)[-2:]
                owner += [i] * len(spots)
                turn += range(len(spots))
                shape += [(node["mesh"], part)] * len(spots)
                boxes += [[(*corner, 1) for corner in product(*zip(low, high))]] * len(spots)
                local.append(spots)
        self.owner, self.turn, self.shape_of = np.array(owner), np.array(turn), shape   # turn: 0, 1, 2 in a mesh with copies
        self.local, self.boxes = np.concatenate(local), np.array(boxes, float)

    def shape(self, mesh: int, part: int) -> tuple:
        """Points, triangles, and where the picture on them has holes, such as between leaves."""
        if (mesh, part) not in self.shapes:
            piece = self.data["meshes"][mesh]["primitives"][part]
            points = self.array(piece["attributes"]["POSITION"]).astype(np.float32)
            faces = self.array(piece["indices"]).ravel() if "indices" in piece else np.arange(len(points))
            look = self.data["materials"][piece["material"]] if "material" in piece else {}
            spots, hole, solid = np.zeros((1, 2), np.float32), np.full((1, 1), 255, np.uint8), 1.
            if look.get("alphaMode", "OPAQUE") != "OPAQUE":
                skin = look.get("pbrMetallicRoughness", {})
                solid, texture = float(skin.get("baseColorFactor", (1, 1, 1, 1))[3]), skin.get("baseColorTexture", {})
                spread = f"TEXCOORD_{texture.get('texCoord', 0)}"
                if texture and spread in piece["attributes"]:
                    move = texture.get("extensions", {}).get("KHR_texture_transform", {})
                    spots = (self.array(piece["attributes"][spread]) * np.float32(move.get("scale", (1, 1)))
                             + np.float32(move.get("offset", (0, 0)))).astype(np.float32)
                    hole = self.hole(texture["index"])
            faces = faces.astype(np.int32).reshape(-1, 3)
            self.shapes[mesh, part] = points, faces, spots, hole, solid, points.min(0), points.max(0)
        return self.shapes[mesh, part]

    def hole(self, index: int) -> np.ndarray:
        if index not in self.holes:
            texture = self.data["textures"][index]
            source = texture.get("source", texture.get("extensions", {}).get("EXT_texture_webp", {}).get("source"))
            view = self.data["bufferViews"][self.data["images"][source]["bufferView"]]
            start = self.base + view.get("byteOffset", 0)
            picture = Image.open(io.BytesIO(self.raw[start:start + view["byteLength"]])).convert("RGBA").getchannel("A")
            picture.thumbnail((256, 256))
            self.holes[index] = np.array(picture)
        return self.holes[index]

    def above(self, i: int) -> list[int]:
        out = [i]
        while self.parent[out[-1]] >= 0:
            out.append(int(self.parent[out[-1]]))
        return out

    def people(self) -> set[int]:
        """The groups that are a person or an animal: CLYDE_ROOT holds a CLYDE_torso, Environment_root no such thing."""
        first = [letters(RIG.sub("", name)) for name in self.names]
        out = {i for i, name in enumerate(self.names) if name.lower() == "cast"}
        for i, name in enumerate(self.names):
            if body := BODY.search(name):
                own, torso = letters(name[:body.start()]), body[1].lower() == "torso"
                for k in self.above(i)[1:]:
                    rig, group = RIG.search(self.names[k]), self.names[k]
                    if own and first[k] and re.fullmatch(first[k] + "(left|right|front|back|upper|lower|hind|l|r)*", own):
                        if rig and (torso or not KNOWN.search(group) and not SETS.search(group)) or torso and own == first[k]:
                            out.add(k)
                    elif rig and torso and not own and k == self.parent[i]:   # Bob_rig with a plain Torso
                        out.add(k)
        return out

    def read_names(self, hero: str) -> None:
        """For every copy: the piece of a thing it is in, and whether it is land, sea, sky, the hero or something known."""
        people, copies, found, pieces = self.people(), Counter(self.owner[self.turn > 0].tolist()), {}, {}
        for i in set(self.owner.tolist()):
            line = self.above(i)
            path = [self.names[k] for k in line]
            sky, person = any(map(is_sky, path)), not people.isdisjoint(line)
            known = any(map(KNOWN.search, path)) and (   # HILL_Snow is, the snow in the street is not
                not FLATS.search(path[0]) or any(map(HILLS.search, path[:2])))
            called = [[(word.lower(), s.lower()) for word, s in THING.findall(name)] for name in path]
            near = next((k for k, held in enumerate(called) if held), None)
            if near is not None and (part := called[near][-1][0]) in ROOMS and any(
                    HOLDS.fullmatch(word) and word != part
                    for word, _ in called[near][:-1] + [pair for held in called[near + 1:] for pair in held]):
                called[near].pop()
                near = next(k for k, held in enumerate(called) if held)
            thing = near is not None and not sky and not person
            if thing:
                pieces[i] = self.piece(line, called, near, i in copies)
            plain = near is None and not sky and not person   # a boat in the group SEA is no sea
            land, sea = (plain and any(map(names.search, path[:2])) for names in (LANDS, SEAS))
            found[i] = (land, sea, sky, any(re.match(rf"{re.escape(hero)}(_|$)", name, re.IGNORECASE) for name in path),
                        bool(thing or known and not sky and not person))
        self.land, self.sea, self.sky, self.hero, self.known = (
            np.array([*mask, False]) for mask in zip(*(found[i] for i in self.owner.tolist())))
        self.sky[-1] = True   # the last one stands for a dot that shows nothing
        self.gather(pieces)

    def piece(self, line: list[int], called: list[list[tuple]], near: int, many: bool) -> dict:
        """What the names say of one mesh. top: the group that is one thing with all it holds, or the mesh itself."""
        word, plural = called[near][-1]
        said = [re.match(rf"(.*?(?<![a-z]){word}){plural}(?![a-z])((?:_?\d+)*)(.*)", self.names[line[k]].lower())
                if (word, plural) in held else None for k, held in enumerate(called)]
        top = near
        for k in range(near + 1, len(line)):   # up to the highest group of this name, but HOUSE_1 in HOUSE_ROW is a house
            if said[k]:
                if said[top][2] and not said[k][2]:
                    break
                top = k
        each = bool(plural) or top == 0
        named = [self.names[k].lower() for k in line[:near]] + [said[near][3]] if each else [said[top][3]]
        part = word not in BOOKS and next(filter(None, map(PARTS.search, named)), None)
        number = re.match(rf"(.*?{word}.*?\d+(?:_\d+)*)(.*)", said[top][0])
        return dict(node=line[0], top=None if each else line[top], word=word, stem=said[top][1] + said[top][2],
                    look=re.sub(r"\d+", "#", said[top][0]), name=self.names[line[top]],
                    # 0 says only what it is (HOUSE_12), 1 more than that (HOUSE_red), 2 a piece that carries, 3 a small piece
                    role=int(bool(letters("".join(named)))) if not part
                    else 2 if part[1] in CARRY or (word, part[1]) == ("bridge", "deck") else 3,
                    crowd=bool(plural) and near == 0 and not many,
                    # HOUSE_1_front_door and HOUSE_1_mailbox are pieces of HOUSE_1
                    family=number and not plural and not (each and many) and word not in BOOKS
                    and (not number[2] or PARTS.search(number[2]) or SIDE.search(number[2])
                         or said[top][2] and not re.search(r"\d", number[2]))
                    and (int(self.parent[line[top]]), number[1]))

    def gather(self, pieces: dict[int, dict]) -> None:
        """Give every copy its unit: a group, one copy of a mesh, or all loose pieces with one name and number."""
        families, numbers, units = defaultdict(dict), {}, []
        for i, piece in pieces.items():
            families[piece["family"]][i if piece["top"] is None else piece["top"]] = piece["name"].lower()
        self.unit = np.full(len(self.owner), -1)
        for n, (i, turn) in enumerate(zip(self.owner.tolist(), self.turn.tolist())):
            if i in pieces:
                piece = pieces[i]
                key = (i, turn) if piece["top"] is None else (piece["top"], 0)   # its own mesh and all that hangs on it
                names = families[piece["family"]]
                if piece["family"] and len(names) > 1 and len(set(names.values())) == len(names):   # copies may share a name
                    key, piece = piece["family"], dict(piece, look=re.sub(r"\d+", "#", piece["family"][1]))
                if key not in numbers:
                    numbers[key] = len(units)
                    units.append(piece)
                self.unit[n] = numbers[key]
                units[numbers[key]] = dict(units[numbers[key]], role=min(units[numbers[key]]["role"], piece["role"]))
        self.words, self.word = np.unique(np.array([unit["word"] for unit in units], str), return_inverse=True)
        self.stem, self.look = (np.unique(np.array([unit[key] for unit in units], str), return_inverse=True)[1]
                                for key in ("stem", "look"))
        self.role, self.crowd = (np.array([unit[key] for unit in units], int) for key in ("role", "crowd"))
        self.top = np.array([-1 if unit["top"] is None else unit["top"] for unit in units], int)
        self.called = [unit["name"] for unit in units]
        self.wide: dict[str, tuple[float, str]] = {}
        self.last: tuple = (None, None)

    def join(self, world: np.ndarray, placed: np.ndarray, corners: np.ndarray, there: np.ndarray) -> tuple[np.ndarray, list]:
        """For every copy the number of the thing it belongs to at this moment, or -1, and the word for every thing.

        HOUSE_3 is always one. What else lies on a bigger piece with the same word belongs to it, whatever its name says,
        but trees and rocks may grow into each other, and on a whole street in one mesh lie only its own roofs. Small
        pieces make no thing, unless nothing else has their word and they hang on nothing. Most places of a film are
        hidden until their shot, so this is worked out anew whenever something changes."""
        copies = np.flatnonzero(there & (self.unit >= 0))
        copies = copies[np.argsort(self.unit[copies], kind="stable")]
        state = copies.tobytes() + corners[copies].tobytes()
        if state == self.last[0]:
            return self.last[1]
        thing, kinds = np.full(len(self.owner), -1), []
        self.last = state, (thing, kinds)
        if not len(copies):
            return self.last[1]
        # the outline of every unit on the ground, along its own sides
        units, first, of = np.unique(self.unit[copies], return_index=True, return_inverse=True)
        own = np.where((self.top[units] >= 0)[:, None, None], world[self.top[units]], placed[copies[first]])
        sides = own[:, [0, 2], :3]
        way = sides[np.arange(len(units)), :, np.linalg.norm(sides, axis=1).argmax(1)]
        way = way / np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-12)
        points = corners[copies]
        along, across = turned(points[..., [0, 2]], way[of][:, None])
        low, high = (np.stack([least.reduceat(getattr(side, end)(1), first) for side in (along, across, points[..., 1])], 1)
                     for least, end in ((np.minimum, "min"), (np.maximum, "max")))
        base, flat = own[:, :3, 3], np.stack([way[:, 0], -way[:, 1]], 1)   # flat turns back
        near = np.stack(turned(base[:, [0, 2]], way), 1)
        middle = np.stack(turned((low[:, :2] + high[:, :2]) / 2, flat), 1)
        inside = ((near >= low[:, :2] - 1) & (near <= high[:, :2] + 1)).all(1)   # not so after merging
        spot = np.where(inside[:, None], base, np.column_stack([middle[:, 0], (low[:, 2] + high[:, 2]) / 2, middle[:, 1]]))
        spot[self.words[self.word[units]] != "book", 1] = 0   # books also lie above each other
        # what shares one spot is one thing: a trunk and its crown
        place = np.unique(np.column_stack([self.stem[units], np.round(spot * 100)]), axis=0, return_inverse=True)[1].ravel()
        size = (high - low)[:, :2].prod(1)
        big = np.lexsort((-size, place))
        big = big[np.unique(place[big], return_index=True)[1]]   # the largest unit of every spot
        role = np.full(len(big), 3)
        np.minimum.at(role, place, self.role[units])
        low, high, way, middle, size, units = low[big, :2], high[big, :2], way[big], middle[big], size[big], units[big]
        word, look, crowd, number = self.word[units], self.look[units], self.crowd[units] > 0, np.full(len(big), -1)
        long = (high - low).max(1)

        def found(new: np.ndarray) -> None:
            number[new] = np.arange(len(kinds), len(kinds) + len(new))
            kinds.extend(self.words[word[new]].tolist())
            for k in new[long[new] > WIDE]:
                if kinds[number[k]] not in LARGE | BOOKS:
                    self.wide[self.called[units[k]]] = float(long[k]), kinds[number[k]]

        def lay(some: np.ndarray, things: np.ndarray, small: bool = True) -> np.ndarray:
            """Give each piece to the thing it lies on, and say which ones lie on none."""
            free = np.ones(len(some), bool)
            for start in range(0, len(some) if len(things) else 0, 512):
                part = some[start:start + 512]
                at = np.stack(turned(middle[part][:, None], way[things]), -1)
                gap = np.linalg.norm(np.maximum(0, np.maximum(low[things] - at, at - high[things])), axis=-1)
                if not small:
                    gap[(crowd[part][:, None] != crowd[things]) | (long[part][:, None] > 4 * long[things])] = np.inf
                best = (gap + 1e-6 * np.linalg.norm(at - (low[things] + high[things]) / 2, axis=-1)).argmin(1)
                on = gap[np.arange(len(part)), best] <= NEAR
                number[part[on]] = number[things[best[on]]]
                free[start:start + 512] = ~on
            return free

        def looks(some: np.ndarray) -> list[np.ndarray]:
            return [some[look[some] == k] for k in np.unique(look[some])]

        every, lost = [np.empty(0, int)], []
        for k, name in enumerate(self.words.tolist()):
            mine = np.flatnonzero(word == k)
            strong, small = mine[role[mine] < 3], mine[role[mine] == 3]
            if name in BOOKS:
                found(mine)
                continue
            if not len(strong):
                lost.append(small)
                continue
            if name in WOODS:
                rounds = [strong[role[strong] < 2], *sorted(looks(strong[role[strong] == 2]), key=len)]
            else:
                rounds = [strong[role[strong] == 0],
                          *sorted(looks(strong[role[strong] > 0]), key=lambda some: -np.median(size[some]))]
            things = np.empty(0, int)
            for some in rounds:
                new = some[lay(some, things, small=False)]
                found(new)
                things = np.concatenate([things, new])
            lay(small, things)
            every.append(things)
        for small in lost:   # shop signs without a shop
            if len(free := small[lay(small, np.concatenate(every))]):
                few = min(looks(free), key=len)
                found(few)
                lay(np.setdiff1d(free, few), few)
        thing[copies] = number[place[of]]
        return self.last[1]

    def world(self, moment: int) -> np.ndarray:
        now = {key: value.copy() for key, value in self.still.items()}
        for node, path, values in self.moves:
            now[path][node] = values[moment]
        out = matrices(now["translation"], now["rotation"], now["scale"])
        for i, matrix in self.fixed.items():
            out[i] = matrix
        for level in self.levels[1:]:
            out[level] = out[self.parent[level]] @ out[level]
        return out


@njit(cache=False)
def draw(points, turn, faces, spots, hole, solid, near, far, depth, owner, number):   # untyped: numba reads the arrays
    """Draw one copy. `turn` takes its points to the lens: x and y so that the frame is -1..1 at depth 1, and depth."""
    high, wide = depth.shape
    tall, broad = hole.shape
    seen = np.empty((len(points), 3))
    for i in range(len(points)):
        for k in range(3):
            seen[i, k] = turn[k, 0] * points[i, 0] + turn[k, 1] * points[i, 1] + turn[k, 2] * points[i, 2] + turn[k, 3]
    cut = np.zeros((4, 5))
    for face in faces:
        a, b, c = seen[face[0]], seen[face[1]], seen[face[2]]
        if a[2] <= near and b[2] <= near and c[2] <= near:
            continue
        if ((a[0] > a[2] and b[0] > b[2] and c[0] > c[2]) or (a[0] < -a[2] and b[0] < -b[2] and c[0] < -c[2])
                or (a[1] > a[2] and b[1] > b[2] and c[1] > c[2]) or (a[1] < -a[2] and b[1] < -b[2] and c[1] < -c[2])):
            continue
        n = 0
        for k in range(3):   # cut off what is behind the lens
            i, j = face[k], face[(k + 1) % 3]
            if seen[i, 2] > near:
                cut[n, :3] = seen[i]
                if len(spots) > 1:
                    cut[n, 3:] = spots[i]
                n += 1
            if (seen[i, 2] > near) != (seen[j, 2] > near):
                share = (near - seen[i, 2]) / (seen[j, 2] - seen[i, 2])
                cut[n, :3] = seen[i] + share * (seen[j] - seen[i])
                if len(spots) > 1:
                    cut[n, 3:] = spots[i] + share * (spots[j] - spots[i])
                n += 1
        for q in range(1, n - 1):
            r = q + 1
            w0, w1, w2 = 1 / cut[0, 2], 1 / cut[q, 2], 1 / cut[r, 2]
            x0, y0 = (cut[0, 0] * w0 + 1) * wide / 2, (1 - cut[0, 1] * w0) * high / 2
            x1, y1 = (cut[q, 0] * w1 + 1) * wide / 2, (1 - cut[q, 1] * w1) * high / 2
            x2, y2 = (cut[r, 0] * w2 + 1) * wide / 2, (1 - cut[r, 1] * w2) * high / 2
            area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
            if area == 0:
                continue
            top, bottom = math.ceil(min(y0, y1, y2) - .5), math.floor(max(y0, y1, y2) - .5)
            left, right = math.ceil(min(x0, x1, x2) - .5), math.floor(max(x0, x1, x2) - .5)
            for y in range(max(0, top), min(high - 1, bottom) + 1):
                for x in range(max(0, left), min(wide - 1, right) + 1):
                    px, py = x + .5 - x0, y + .5 - y0
                    s = (px * (y2 - y0) - (x2 - x0) * py) / area
                    t = ((x1 - x0) * py - px * (y1 - y0)) / area
                    if s < 0 or t < 0 or s + t > 1:
                        continue
                    z = 1 / ((1 - s - t) * w0 + s * w1 + t * w2)
                    if z >= depth[y, x] or z > far:
                        continue
                    if len(spots) > 1:
                        u = ((1 - s - t) * w0 * cut[0, 3] + s * w1 * cut[q, 3] + t * w2 * cut[r, 3]) * z
                        v = ((1 - s - t) * w0 * cut[0, 4] + s * w1 * cut[q, 4] + t * w2 * cut[r, 4]) * z
                        i, j = int((v - math.floor(v)) * tall) % tall, int((u - math.floor(u)) * broad) % broad
                        if hole[i, j] * solid < 127:
                            continue
                    depth[y, x], owner[y, x] = z, number


def picture(scene: Scene, placed: np.ndarray, corners: np.ndarray, there: np.ndarray, view: np.ndarray, near: float,
            far: float, size: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    """The depth of every dot, and the copy it shows (-1 is nothing)."""
    x, y, z = np.moveaxis(corners @ np.vstack([view, (0, 0, 0, 1)]).T, -1, 0)[:3]
    shown = (there & (z.max(1) > near) & (z.min(1) < far) & ((x - z).min(1) < 0) & ((x + z).max(1) > 0)
             & ((y - z).min(1) < 0) & ((y + z).max(1) > 0))
    depth, owner = np.full(size, np.inf), np.full(size, -1, np.int32)
    for i in np.flatnonzero(shown):
        points, faces, spots, hole, solid, *_ = scene.shape(*scene.shape_of[i])
        if solid >= .5:
            draw(points, view @ placed[i], faces, spots, hole, solid, near, far, depth, owner, i)
    return depth, owner


def look(scene: Scene, world: np.ndarray, camera: str, aspect: float) -> dict[str, np.ndarray | list]:
    """For every dot the copy it shows, its distance and its place; for every copy its foot and its thing."""
    node = scene.cameras[camera]
    lens = scene.data["cameras"][scene.data["nodes"][node]["camera"]]["perspective"]
    axes = world[node][:3, :3] / np.linalg.norm(world[node][:3, :3], axis=0)
    eye = world[node][:3, 3]
    # Three.js keeps the zoom in the camera's scale
    up = 1 / math.tan(lens["yfov"] / 2) / np.linalg.norm(world[node][:3, 1])
    side = up / aspect
    view = np.zeros((3, 4))
    view[:, :3] = (axes * (side, up, -1)).T
    view[:, 3] = -view[:, :3] @ eye
    placed = world[scene.owner] @ scene.local
    corners = scene.boxes @ np.swapaxes(placed, 1, 2)
    there = np.abs(np.linalg.det(placed[:, :3, :3])) > 1e-15   # hidden things are squeezed to nothing
    thing, kinds = scene.join(world, placed, corners, there)
    near, far = lens["znear"], lens.get("zfar", math.inf)
    depth, owner = picture(scene, placed, corners, there, view, near, far, (HIGH, round(HIGH * aspect)))
    # one dot straight down, 2 cm wide at 1 m
    down = np.array([(99, 0, 0, -99 * eye[0]), (0, 0, 99, -99 * eye[2]), (0, -1, 0, eye[1])])
    under, below = picture(scene, placed, corners, there, down, near, far, (1, 1))
    side_way = ((np.arange(depth.shape[1]) + .5) / depth.shape[1] * 2 - 1) / side
    up_way = (1 - (np.arange(HIGH) + .5) / HIGH * 2) / up
    ray = np.stack([*np.broadcast_arrays(side_way[None], up_way[:, None]), np.full(depth.shape, -1.)], -1)
    away = np.where(owner < 0, 0, depth)
    return dict(owner=owner.ravel(), away=(away * np.linalg.norm(ray, axis=-1)).ravel(), eye=eye, ahead=-axes[:, 2],
                at=((ray * away[..., None]) @ axes.T + eye).reshape(-1, 3), foot=corners[..., 1].min(1),
                thing=thing, kinds=kinds, under=under[0, 0] if not scene.sky[below[0, 0]] else 0)


def measure(scene: Scene, seen: dict[str, np.ndarray | list]) -> dict[str, object]:
    owner, away, at, thing, kinds = (seen[key] for key in ("owner", "away", "at", "thing", "kinds"))
    dots = len(owner)
    shown, total = (np.bincount(owner + 1, weights, len(scene.owner) + 1)[1:] for weights in (None, away))
    size, far = (np.bincount(thing + 1, weights, len(kinds) + 1)[1:] for weights in (shown, total))
    things = [k for k in np.flatnonzero(size >= DOTS) if kinds[k] not in BOOKS]
    books = [k for k in np.flatnonzero(size >= DOTS) if kinds[k] in BOOKS]
    solid, known, sea = ~scene.sky[owner], scene.known[owner], scene.sea[owner]
    open_sea = (sea & (away > 300 * P)).sum() >= DOTS   # from eye height it is a thin line
    return dict(things=len(things), rings=np.histogram(far[things] / size[things], RINGS)[0].tolist(),
                kinds=dict(Counter(kinds[k] for k in things).most_common()),
                behind=round(float((solid & (away > 10 * P)).mean()), 3),
                known_50p=bool(open_sea or (known & (away > 50 * P)).mean() >= .005),
                known_300p=bool(open_sea or (known & (away > 300 * P)).mean() >= .005),
                high=high(scene, seen),
                shelf=sum(kinds[k] == "book" for k in books) if size[books].sum() >= dots / 4 else None,
                rise=rise(scene, seen))


def high(scene: Scene, seen: dict[str, np.ndarray | list]) -> bool:
    """6 m above ground that fills a tenth of the picture. A lens that looks up from there must be so high above the
    ground under it and above the hero, because some rooms have no floor under the lens."""
    low = seen["eye"][1] - 6
    return bool((~scene.sky[seen["owner"]] & (seen["at"][:, 1] < low)).mean() >= .1
                or seen["under"] >= 6 and seen["foot"][scene.hero[:-1]].min(initial=math.inf) < low)


def rise(scene: Scene, seen: dict[str, np.ndarray | list]) -> float | None:
    """Degrees from the hero's feet up to the land behind, or up to the foot of the things that stand on it."""
    owner, at = seen["owner"], seen["at"]
    own = scene.hero[owner]
    if own.sum() < DOTS:
        return None
    feet = np.append(np.median(at[own], 0)[[0, 2]], seen["foot"][np.unique(owner[own])].min())
    behind = seen["ahead"] @ (at - np.median(at[own], 0)).T > 0
    flat = np.linalg.norm(at[:, [0, 2]] - feet[:2], axis=1)
    foot = np.full(len(seen["kinds"]) + 1, np.inf)   # of the whole house, not of its roof
    np.minimum.at(foot, seen["thing"], seen["foot"])
    foot[:-1][["lamp" in kind for kind in seen["kinds"]]] = np.nan   # it may hang in the air
    thing = np.append(seen["thing"], -1)[owner]
    height = np.where(thing >= 0, foot[thing], np.where(scene.land[owner], at[:, 1], np.nan))
    angle = np.degrees(np.arctan2(height - feet[2], flat))[behind & (flat > 10 * P)]
    angle = np.sort(angle[~np.isnan(angle)])[::-1]
    enough = len(owner) // 200
    return round(float(angle[enough]), 1) if len(angle) > enough else 0.


def stretches(frames: list[dict], on: Callable[[dict], bool]) -> list[float]:
    """Seconds of every unbroken stretch inside one shot."""
    return [STEP * len(list(run)) for (_, yes), run in groupby(frames, lambda f: (f["shot"], on(f))) if yes]


def count(frames: list[dict], wide: dict[str, bool] | None) -> tuple[dict[str, float | None], dict]:
    """The number for each check, and the fullest view. `wide` holds the shots that the plan calls far (True) or only
    above (False). From above, or without a plan, a shot is wide when the picture itself shows the world: a look down at
    a bed doesn't."""
    full, some = LIMITS["world-fullest"][1], LIMITS["world-wide"][1]
    best = max(frames, key=lambda f: (min(f["things"], full), min(f["rings"]), f["things"]))
    shots = {shot: list(run) for shot, run in groupby(frames, lambda f: f["shot"])}
    others = [max(f["things"] for f in run) for shot, run in shots.items() if shot != best["shot"] and (
        wide is not None and wide.get(shot) or (wide is None or shot in wide) and any(f["behind"] >= .3 for f in run))]
    far = stretches(frames, lambda f: f["behind"] >= .3 and (f["known_300p"] or f["things"] >= some))
    rises = [f for f in frames if f["rise"] is not None]
    values = {"world-fullest": best["things"], "world-rings": min(best["rings"]),
              "world-wide": min(others, default=None),
              "world-far-views": sum(seconds >= 2 for seconds in far),
              "world-50p": round(100 * np.mean([f["known_50p"] for f in frames]), 1),
              "world-300p": round(100 * np.mean([f["known_300p"] for f in frames]), 1),
              "world-rise": max(rises, key=lambda f: f["things"])["rise"] if rises else None,
              "world-high": max(stretches(frames, lambda f: f["high"]), default=0)}
    if shelves := [f["shelf"] for f in frames if f["shelf"] is not None]:
        values["shelf"] = max(shelves)
    return values, best


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("take", type=Path)
    parser.add_argument("--json", type=Path, help="write the numbers here (the finish gate reads qa/world_scan.json)")
    parser.add_argument("--hero", default="Clyde", help="the first word of the hero's name in the scene")
    parser.add_argument("--rules", choices=("new",), help="count an older video too")
    args = parser.parse_args()
    age, reason = why(args.take)
    if age == "old" and not args.rules:
        print(f"This video keeps the rules it began with ({reason}). Nothing was counted.")
        return
    take, glb, hashes = inputs(args.take.resolve())
    first, last, rate = take["start"], take["end"], take["fps"]
    at = np.arange(first, last + 1, STEP * rate).round().astype(int)
    scene = Scene(glb, (at - first) / rate, args.hero)   # the clip begins with the take
    frames = []
    for moment, frame in enumerate(at.tolist()):
        shot = next(s for s in take["shots"] if s["start"] <= frame <= s["end"])
        world = scene.world(moment)
        frames.append(dict(frame=frame, seconds=round((frame - first) / rate, 2), shot=shot["id"],
                           **measure(scene, look(scene, world, shot["camera"], take["width"] / take["height"]))))
    folder = episode(args.take)
    views = rows(plan(folder, 7), "Shot", "View") if folder else []
    wide = None
    if views:
        wide = {}
        for row in views:
            if found := re.findall(r"\b(?:far|above)\b", row["view"].casefold()):
                shot = row["shot"].strip("` ")
                wide[shot] = wide.get(shot, False) or "far" in found
    values, best = count(frames, wide)
    let, soft = reasons(folder) if folder else {}, is_long(args.take, (last - first + 1) / rate)
    counts = [judge(check, value, let, soft) for check, value in values.items()]
    print(lines(counts))
    print(f"The fullest view is at {best['seconds']:g} s, shot {best['shot']}: "
          + (", ".join(f"{n} {word}" for word, n in best["kinds"].items()) or "nothing with a name people know"))
    for name, (across, word) in list(scene.wide.items())[:5]:
        print(f"{name} is {across:.0f} m wide and counts as one {word}. If it holds many, give each its own copy or number, in "
              f"a group called {word.upper()}S.")
    if wide is None:
        print("Plan 07 has no View column, so a shot is wide when the world beyond 10 P fills 30% of its picture.")
    if not scene.hero.any():
        print(f"Nothing in the scene is called {args.hero}. Name the hero with --hero.")
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        record = dict(tool="kreelux.world_scan", scene_sha256=hashes["glb_sha256"], take_sha256=hashes["take_sha256"],
                      counts=counts, frames=frames)
        args.json.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    sys.exit(any(row["status"] == "miss" for row in counts))


if __name__ == "__main__":
    main()

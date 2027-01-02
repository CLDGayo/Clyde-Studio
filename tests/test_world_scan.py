"""A full world meets every number of the world scan, a bare one misses every number.

uv run --with numpy python tests/test_world_scan.py
"""

import hashlib
import json
import math
import os
import struct
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from targets import LIMITS, START  # noqa: E402

CHECKS = [name for name in LIMITS if name.startswith("world-")] + ["shelf"]
CUBE = np.array([[x, y, z] for x in (-.5, .5) for y in (0, 1) for z in (-.5, .5)], np.float32)   # its foot is at 0
FACES = np.array([[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]])
SIDES = np.concatenate([FACES[:, [0, 1, 2]], FACES[:, [0, 2, 3]]]).astype(np.uint16)


class Baked(tuple):
    """A place that is worked into the points of the mesh, as after merging. The origin of the mesh stays at 0."""


def write(folder: Path, parts: list[tuple], cameras: list[tuple], start: int = 0,
          jump: tuple[float, list[float]] | None = None, hidden: tuple[float, str] | None = None) -> Path:
    """parts: name, place, size, and a parent's name if there is one. A list of places makes one mesh with copies, and
    without a size it is a group, turned by the place in degrees. jump: the second of the clip at which the first camera
    leaves for another place. hidden: until this second the group with this name is squeezed to nothing."""
    data, views, accessors, nodes, names = b"", [], [], [], {}

    def store(array: np.ndarray, kind: str) -> int:
        nonlocal data
        views.append(dict(buffer=0, byteOffset=len(data), byteLength=array.nbytes))
        accessors.append(dict(bufferView=len(views) - 1, count=len(array), type=kind,
                              componentType={"float32": 5126, "uint16": 5123}[array.dtype.name]))
        data += array.tobytes().ljust((array.nbytes + 3) // 4 * 4, b"\0")
        return len(accessors) - 1

    sides = store(SIDES.reshape(-1, 1), "SCALAR")
    meshes = [dict(primitives=[dict(attributes=dict(POSITION=store(CUBE, "VEC3")), indices=sides)])]
    for name, place, size, *above in parts:
        names[name] = len(nodes)
        if size is None:
            half = math.radians(place or 0) / 2
            node = dict(name=name, rotation=[0, math.sin(half), 0, math.cos(half)])
        elif isinstance(place, list):
            spots = np.array(place, np.float32)
            sizes = np.tile(np.float32(size), (len(spots), 1))
            copies = dict(TRANSLATION=store(spots, "VEC3"), SCALE=store(sizes, "VEC3"))
            node = dict(name=name, mesh=0, extensions=dict(EXT_mesh_gpu_instancing=dict(attributes=copies)))
        elif isinstance(place, Baked):
            points = store(np.float32(CUBE * size + place), "VEC3")
            meshes.append(dict(primitives=[dict(attributes=dict(POSITION=points), indices=sides)]))
            node = dict(name=name, mesh=len(meshes) - 1)
        else:
            node = dict(name=name, mesh=0, translation=place, scale=size)
        nodes.append(node)
        if above:
            nodes[names[above[0]]].setdefault("children", []).append(names[name])
    shots, frame = [], start
    for number, (place, seconds) in enumerate(cameras, 1):
        nodes.append(dict(name=f"cam_{number}", camera=0, translation=place))
        shots.append(dict(id=f"S{number:02}", camera=f"cam_{number}", start=frame, end=frame + seconds * 24 - 1))
        frame += seconds * 24
    lens = dict(type="perspective", perspective=dict(aspectRatio=.5625, yfov=math.radians(60), znear=.05, zfar=2000))
    scene = dict(asset=dict(version="2.0"), buffers=[dict(byteLength=len(data))], bufferViews=views,
                 accessors=accessors, meshes=meshes, nodes=nodes, cameras=[lens])
    moves = [(jump[0], len(parts), "translation", [cameras[0][0], jump[1]])] if jump else []
    moves += [(hidden[0], names[hidden[1]], "scale", [[0, 0, 0], [1, 1, 1]])] if hidden else []
    for second, node, path, values in moves:
        keys, spots = store(np.float32([[0], [second]]), "SCALAR"), store(np.float32(values), "VEC3")
        scene.setdefault("animations", []).append(
            dict(samplers=[dict(input=keys, output=spots, interpolation="STEP")],
                 channels=[dict(sampler=0, target=dict(node=node, path=path))]))
    scene["buffers"][0]["byteLength"] = len(data)
    text = json.dumps(scene).encode()
    text = text.ljust((len(text) + 3) // 4 * 4)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "scene.glb").write_bytes(
        struct.pack("<4sIII4s", b"glTF", 2, 28 + len(text) + len(data), len(text), b"JSON") + text
        + struct.pack("<I4s", len(data), b"BIN\0") + data)
    take = folder / "take.json"
    take.write_text(json.dumps(
        dict(glb="scene.glb", start=start, end=frame - 1, fps=24, width=1080, height=1920, shots=shots)))
    return take


def scan(take: Path, *more: str) -> tuple[int, str, dict[str, dict], dict]:
    out = take.with_name("scan.json")
    out.unlink(missing_ok=True)
    command = ["uv", "run", "--offline", "-q", str(SCRIPTS / "world_scan.py"), str(take), "--json", str(out), *more]
    done = subprocess.run(command, capture_output=True, text=True)
    assert done.returncode in (0, 1) and "Traceback" not in done.stderr, done.stderr
    data = json.loads(out.read_text()) if out.exists() else {}
    return done.returncode, done.stdout, {row["check"]: row for row in data.get("counts", ())}, data


MANY = """import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from world_scan import Scene, look, measure, np
for take in map(Path, sys.argv[2:]):
    scene = Scene(take.with_name("scene.glb"), np.zeros(1), "Clyde")
    print(json.dumps(measure(scene, look(scene, scene.world(0), "cam_1", .5625))))
"""


def views(folder: Path, scenes: list[list[tuple]]) -> list[dict]:
    """What one still view of each scene shows. One process for all, because each start takes 4 seconds."""
    takes = [write(folder / str(number), parts, [((0, 1.7, 0), 1)]) for number, parts in enumerate(scenes)]
    command = ["uv", "run", "--offline", "-q", "--no-project", "--with", "numpy", "--with", "pillow", "--with", "numba",
               "python", "-B", "-c", MANY, str(SCRIPTS), *map(str, takes)]
    return [json.loads(line) for line in subprocess.run(command, check=True, stdout=subprocess.PIPE).stdout.splitlines()]


HERO = ("CLYDE_ROOT", (0, 0, -6), (.6, 1.7, .4))
RISE = math.tan(math.radians(20))


def hill(distance: float, across: int) -> list[tuple[float, float, float]]:
    wide = distance * math.tan(math.radians(30)) * .5625 * 2
    return [((i + .5) / across * wide - wide / 2, (distance - 6) * RISE, -distance) for i in range(across)]


def shelf(count: int) -> list[tuple]:
    """A room of its own, with the books facing the third camera."""
    books = [(500 + (i % 16 - 7.5) * .075, .3 + i // 16 * .5, -2) for i in range(count)]
    return [("SHELF_1", (500, 0, -2.4), (1.7, 2.4, .1)), ("BOOK_red", books, (.06, .4, .2))]


SEA = ("OPEN_SEA", (0, -.4, -900), (3000, .1, 1700))
near, middle, far = hill(24, 6), [*hill(45, 9), *hill(70, 9)], hill(130, 20)
FULL = [("GROUND", (0, -.3, 24), (400, .3, 72)), ("HILL", (0, 0, -190), (400, 184 * RISE, 1)), HERO, SEA,
        ("HOUSES", None, None), ("HOUSE_near_walls", near, (2.4, 3, 2), "HOUSES"),
        ("HOUSE_near_roof", near, (2.6, 3.4, 1.8), "HOUSES"),
        ("HOUSE_middle", middle, (3, 3, 3), "HOUSES"),
        ("HOUSES_far", far, (3.4, 9, 5)), ("TOWER_1", None, None),
        ("TOWER_1_stone", (0, 240, -700), (60, 90, 60), "TOWER_1"),
        ("TOWER_1_door", (0, 240, -660), (30, 40, 1), "TOWER_1"), *shelf(64)]
VIEWS = [((0, 1.7, 0), 2), ((0, 9, 0), 2), ((500, 1.2, 0), 1)]
BARE = [("GROUND", (0, -.3, 0), (400, .3, 400)), HERO, ("HOUSE_1", (-3, 0, -20), (3, 4, 3)),
        ("HOUSE_2", (5, 0, -40), (3, 4, 3)), ("Box_7", (0, 0, -300), (100, 60, 5)), *shelf(24)]

with TemporaryDirectory() as root:
    root = Path(root).resolve()
    take = write(root / "full", FULL, VIEWS)
    code, said, rows, data = scan(take)
    assert set(rows) == set(CHECKS), rows
    assert code == 0 and all(row["status"] == "pass" for row in rows.values()), said
    assert data["tool"] == "kreelux.world_scan" and len(data["frames"]) == 10
    for key, path in (("take_sha256", take), ("scene_sha256", take.with_name("scene.glb"))):
        assert data[key] == hashlib.sha256(path.read_bytes()).hexdigest()
    # Walls and roof of one copy are one house, the parts of a tower one tower: 44 houses and 1 tower stand there.
    assert 41 <= rows["world-fullest"]["value"] <= 45, said
    assert abs(rows["world-rise"]["value"] - 20) < 1.5 and rows["world-high"]["value"] == 2, said
    assert rows["shelf"]["value"] == 64, said   # the books, not the boards

    code, said, rows, _ = scan(write(root / "bare", BARE, [((0, 1.7, 0), 2), ((0, 1.7, 1), 2), ((500, 1.2, 0), 1)]))
    assert code == 1 and all(row["status"] == "miss" for row in rows.values()), said   # Box_7 is nothing people know
    assert rows["world-fullest"]["value"] == 2 and rows["shelf"]["value"] == 24 and "[world-fullest]" in said, said

    # The clip begins with the take, wherever the take begins in the film.
    row = [(x, 0, -20.) for x in range(-4, 5, 2)]
    take = write(root / "late", [("HOUSES", row, (1, 1, 1))], [((0, 1.7, 0), 4)], 480, (2, [0, 1.7, -50]))
    assert [frame["things"] for frame in scan(take)[3]["frames"]] == [5] * 4 + [0] * 4

    # Most places of a film are hidden until their shot, so the pieces are sorted anew at every moment.
    town = [((k % 6 - 2.5) * 4, 1.6 * (k // 6), -30. - 5 * (k // 6)) for k in range(24)]   # a hillside
    street = [("Harbour", None, None), ("HOUSE_WALLS", town, (2, 3, 2), "Harbour"), ("HOUSE_ROOFS", town, (2.2, 3.4, 2.2), "Harbour"),
              ("HOUSE_ROW", None, None), ("HOUSE_BRICKS", [(x + 200, y, z) for x, y, z in town], (2, 3, 2), "HOUSE_ROW")]
    _, said, _, data = scan(write(root / "hidden", street, [((0, 1.7, 0), 4)], hidden=(2, "Harbour")))
    assert [frame["things"] for frame in data["frames"]] == [0] * 4 + [24] * 4, data["frames"]
    assert "HOUSE_ROW" in said and "counts as one house" in said, said   # a group of many without the plural is named

    # Pieces are no things of their own, and no whole thing gets lost.
    size, big = (.4, .4, .4), (2, 3, 2)
    three, corner = [(x, 0, -20.) for x in (-3, 0, 3)], [(x + dx, .5, -19.) for x in (-3, 0, 3) for dx in (-.6, 0, .6)]
    front = [(x, y + 1, z + 1.1) for x, y, z in town]
    sides = [(x + dx, y + 1, z) for x, y, z in town for dx in (-1.1, 1.1)]
    lone = (0, 0, -26)
    walls, roofs = ("HOUSE_WALLS", town, big), ("HOUSE_ROOFS", town, (2.2, 3.4, 2.2))
    strip, post = (2.6, .2, 20), (.4, 3, .4)
    palms = [(x + dx, 2, z + dz) for x, _, z in three for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))]
    cases = {
        # sheets of pieces, with and without a whole thing among them
        "windows on walls": ([("HOUSE_WALLS", three, size), ("HOUSE_WINDOWS", corner, size)], {"house": 3}),
        "windows on houses": ([("HOUSES", three, size), ("HOUSE_WINDOWS", corner, size)], {"house": 3}),
        "doors with a word of their own": (
            [walls, roofs, ("HOUSE_FRONT_DOORS", front, size), ("HOUSE_LIT_WINDOWS", sides, size)], {"house": 24}),
        "a sheet of wholes and one of roofs": ([("HOUSES", town, big), roofs], {"house": 24}),
        "columns, porches, a fence and curtains": (
            [walls, ("HOUSE_COLUMNS", front, size), ("HOUSE_PORCHES", front, (1.6, 2, 1)), ("HOUSE_CURTAINS", sides, size),
             ("HOUSE_FENCE_POSTS", [(x + 1.9, y, z + 2.4) for x, y, z in town], size),
             ("HOUSE_GARDEN_WALLS", [(x, y, z + 2.4) for x, y, z in town], (1.8, .8, .2))], {"house": 24}),
        "one landmark in its street": (
            [("TOWN_HOUSE_1", lone, big), ("TOWN_HOUSE_WALLS", town, big), ("TOWN_HOUSE_ROOFS", town, big)], {"house": 25}),
        "two streets": ([("HOUSE_near_walls", town[:6], big), ("HOUSE_near_roof", town[:6], big),
                         ("HOUSE_far_walls", town[6:], big)], {"house": 24}),
        "one merged street behind the others": (
            [walls, roofs, ("HOUSES_far", None, None), ("HOUSES_far_brick", Baked((0, 0, -60)), (120, 1, 70), "HOUSES_far")],
            {"house": 25}),
        "one merged street in sheets": (
            [(f"HOUSES_{piece}", Baked((shift, y, -20)), (8, 1, 8)) for y, (piece, shift) in enumerate(
                (("walls", 0), ("roofs", .3), ("windows", -.3)))], {"house": 1}),
        "a house, a tower and a palm on merged rows": (
            [("HOUSES_row", Baked((-3, 0, -20)), strip), ("HOUSE_12", (-3, 0, -14), post),
             ("TOWN_tower_1_day", Baked((0, 0, -20)), strip), ("LIFEGUARD_TOWER", (0, 0, -14), post), ("PALM", (3, 0, -14), post),
             ("ROAD_PALMS_0", None, None), ("ROAD_PALMS_0_trunks", Baked((3, 0, -20)), strip, "ROAD_PALMS_0"),
             ("ROAD_PALMS_0_fronds", Baked((3, 4, -20)), strip, "ROAD_PALMS_0")], {"house": 2, "tower": 2, "palm": 2}),
        "the same in the middle of the rows": (
            [("TOWN_tower_1_day", Baked((-2, 0, -20)), strip), ("LIFEGUARD_TOWER", (-2, 0, -20), post), ("PALM", (2, 0, -20), post),
             ("ROAD_PALMS_0", None, None), ("ROAD_PALMS_0_trunks", Baked((2, 0, -20)), strip, "ROAD_PALMS_0")],
            {"tower": 2, "palm": 2}),
        "one house of single walls": (
            [(f"HOUSE_{side}_wall", (x, 0, z), wall) for side, x, z, wall in (
                ("left", -3, -20, (.2, 3, 6)), ("right", 3, -20, (.2, 3, 6)), ("back", 0, -23, (6, 3, .2)))]
            + [("HOUSE_roof", (0, 3, -20), (6.4, 1, 6.4))], {"house": 1}),
        "a sign and two rows": ([("HOUSE_WALLS", three, size), ("HOUSE_SIGN", (-3, 1, -19), size)], {"house": 3}),
        "shop signs on houses": ([("HOUSES", town, big), ("SHOP_SIGNS", front, size)], {"house": 24}),
        "only signs": ([("SHOP_SIGNS", three, size), ("SHOP_AWNINGS", corner, size)], {"shop": 3}),
        "rows to the left and right": ([("HOUSE_left", town[:12], big), ("HOUSE_right", town[12:], big)], {"house": 24}),
        # trees, lamps, boats, bridges
        "leaves beside one tree": ([("TREE_1", (0, 0, -20), size), ("TREE_LEAVES", corner, size)], {"tree": 1}),
        "a forest beside one tree": (
            [("PINE_TREE_1", (-5, 0, -20), size), ("PINE_TREE_TRUNKS", three, size), ("PINE_TREE_NEEDLES", three, (1, 1, 1))],
            {"tree": 4}),
        "palms": ([("PALM_TRUNKS", three, size), ("PALM_FRONDS", palms, (2, .2, 2))], {"palm": 3}),
        "birches under oaks": ([("TREE_oak", [(x, 2, z) for x, _, z in three], (2.4, 2, 2.4)),
                                ("TREE_birch", [(x + .8, 0, z + .8) for x, _, z in three], size)], {"tree": 6}),
        "foliage": ([("TREE_TRUNKS", three, size), ("TREE_FOLIAGE", corner, size)], {"tree": 3}),
        "lamps on posts": ([("LAMPS", [(x + .8, 1, -20.) for x, *_ in three], size), ("LAMP_POSTS", three, size)], {"lamp": 3}),
        "posts beside one lamp": (
            [("LAMP_1", (-5, 0, -20), size), *((f"LAMP_POST_{i}", spot, size) for i, spot in enumerate(three))], {"lamp": 4}),
        "the pieces of one post": (
            [(f"LAMP_POST_1{piece}", (x, 0, -9), size) for piece, x in (("", 0), ("_arm", .3), ("_glass", .6))], {"lamp": 1}),
        "a bridge on posts": ([("BRIDGE_DECK", (0, 2, -30), (12, .4, 3)),
                               ("BRIDGE_POSTS", [(x, 0, -30.) for x in range(-5, 6)], (.3, 2, .3))], {"bridge": 1}),
        "compound words": ([("LAMPPOSTS", three, size), ("SAILBOAT_1", lone, big), ("FARMHOUSES", town[:2], big)],
                           {"lamppost": 3, "sailboat": 1, "farmhouse": 2}),
        # a name with a number
        "pieces of house 1": (
            [*((f"HOUSE_1_{part}", (x, 0, -20), size) for x, part in enumerate(("front", "left", "roof", "door"), -2)),
             ("HOUSE_RED", (-4, 0, -20), size), ("HOUSE_BLUE", (4, 0, -20), size)], {"house": 3}),
        "house 1 and its pieces": (
            [("HOUSE_1", (0, 0, -20), size), ("HOUSE_1_front_door", (3, 0, -19), size), ("HOUSE_1_roof", (-3, 0, -19), size)],
            {"house": 1}),
        "walls of two numbers": (
            [(f"HOUSE_{name}", (x, 0, -20), size) for x, name in enumerate(("1_left_wall", "1_right_wall", "2_left_wall", "2_roof"))],
            {"house": 2}),
        "row 2, house 1 to 3": (
            [(f"HOUSE_2_{i}_{piece}", (x, 0, -20), size) for i, (x, *_) in enumerate(three) for piece in ("wall", "roof")],
            {"house": 3}),
        "copies of type 1": ([("HOUSE_type1_walls", three, size), ("HOUSE_type1_roof", three, size)], {"house": 3}),
        "meshes with more hung on them": (
            [part for i, (x, *_) in enumerate(three) for part in (
                (f"HOUSE_{i}", (x, 0, -20), (2, 3, 5)), ("Door", (0, 0, .52), (.3, .6, .02), f"HOUSE_{i}"),
                (f"ROCK_{i}", Baked((x, 6, -30)), big), (f"ROCK_{i}_Snow", Baked((x + .3, 8, -30)), (1, 2, 1), f"ROCK_{i}"))],
            {"house": 3, "rock": 3}),
        "a sheet hung on a sheet": (
            [("HOUSE_middle", town, big), ("HOUSE_middle_roof", [(0, 1, 0)], (1, .2, 1), "HOUSE_middle")], {"house": 24}),
        "a mailbox at each house": (
            [(f"HOUSE_{i}_{piece}", (x + dx, 0, z), at) for i, (x, *_) in enumerate(three) for piece, dx, z, at in (
                ("walls", 0, -20, big), ("roof", 0, -20, (2.2, 3.4, 2.2)), ("mailbox", .8, -16, size))], {"house": 3}),
        "a cabin, a tower and two towers that belong to something": (
            [("BOAT_1", None, None), ("Hull", (-3, 0, -20), (2, 1, 5), "BOAT_1"), ("Cabin", (-3, 0, -17), (1, 2, 1), "BOAT_1"),
             ("BOAT_2_hull", (0, 0, -20), (2, 1, 5)), ("BOAT_2_cabin", (0, 0, -17), (1, 2, 1)),
             ("CHURCH_1_nave", (3, 0, -20), big), ("CHURCH_1_tower", (3, 0, -17), (1, 5, 1)),
             ("BRIDGE_deck", (0, 5, -40), (12, .4, 3)), ("BRIDGE_tower_left", (-5, 5, -39), (1, 6, 1)),
             ("BRIDGE_tower_right", (5, 5, -39), (1, 6, 1)), ("LIGHTHOUSE_1_tower", (6, 0, -20), (1, 5, 1)),
             ("LIGHTHOUSE_1_gallery", (6, 3, -20), (2, .3, 2))], {"boat": 2, "church": 1, "bridge": 1, "lighthouse": 1}),
        "buses and churches": ([("BUSES", three, size), ("CHURCHES", town[:2], big)], {"bus": 3, "church": 2}),
        "one spot, two looks": (
            [("BOOK_Wall_front_001", (-1, 0, -9), size), ("HOUSE_left_001", (0, 0, -20), size),
             ("HOUSE_left_002", (2, 0, -20), size), ("HOUSES_back", three, size)], {"house": 4}),
        "the origin of the scene": (
            [*((f"BOAT_red_{i}", Baked(spot), size) for i, spot in enumerate(three)),
             *((f"HOUSE_{part}_{i}", Baked((x, 4, z)), size) for i, (x, _, z) in enumerate(three) for part in ("wall", "roof"))],
            {"boat": 3, "house": 3}),
        # groups
        "numbered pieces in a numbered group": (
            [part for i, (x, *_) in enumerate(three, 1) for part in (
                (f"TREE_00{i}", None, None), (f"TREE_00{i}_1", (x, 0, -20), size, f"TREE_00{i}"),
                (f"TREE_00{i}_2", (x, 3, -20), size, f"TREE_00{i}"))], {"tree": 3}),
        "a house from a library, with its own numbers": (
            [("HOUSE_1", None, None), ("house_02", (0, 0, -20), size, "HOUSE_1"), ("house_02_1", (0, 3, -20), size, "HOUSE_1")],
            {"house": 1}),
        "a singular group of many": ([("HOUSE_ROW", None, None), ("HOUSE_1", (-3, 0, -20), size, "HOUSE_ROW"),
                                      ("HOUSE_2", (3, 0, -20), size, "HOUSE_ROW")], {"house": 2}),
        "pieces named after the group only": (
            [("TREES", None, None), ("Trunks", three, size, "TREES"),
             ("Crowns", [(x + .3, 1, z) for x, _, z in three], big, "TREES")], {"tree": 3}),
        "copies that keep their name": (
            [part for spot in three for part in (("TREE_1", spot, size), ("HOUSE_1_wall", (spot[0], 0, -30), big),
                                                 ("HOUSE_1_roof", (spot[0], 3, -30), big))], {"tree": 3, "house": 3}),
        "a street at an angle, wall to wall": (
            [("Street", 45, None), *((f"HOUSES_{look}", [(x + 28.3, 0, -28.3) for x in range(first, 13, 8)], (3.9, 3, 6), "Street")
                                     for look, first in (("red", -12), ("blue", -8)))], {"house": 7}),
        "one tree in many pieces": (
            [("TREE", None, None), ("TREE_crown", None, None, "TREE"),
             *((f"TREE_c{i}", spot, size, "TREE_crown") for i, spot in enumerate(three))], {"tree": 1}),
        "windows in the group of house 1": (
            [("HOUSE_1", None, None), ("HOUSE_1_walls", (0, 0, -20), big, "HOUSE_1"), ("HOUSE_WINDOWS", three, size, "HOUSE_1")],
            {"house": 1}),
        "a pier with a lamp's arm": (
            [("PIER_ROOT", None, None), ("PIER_LAMP_1_post", (-1, 0, -9), size, "PIER_ROOT"),
             ("PIER_LAMP_1_arm", (-1, 1, -9), size, "PIER_ROOT"), ("HOUSE_1", (2, 0, -20), big, "PIER_ROOT")],
            {"lamp": 1, "house": 1}),
        "a person's glasses": (
            [("Environment_root", None, None), ("Boat", None, None, "Environment_root"), ("Boat_Hull", (0, 0, -9), big, "Boat"),
             *(part for x, person, root in ((-1, "BOB", "BOB_ROOT"), (0, "BUS_DRIVER", "BUS_DRIVER_ROOT"), (1, "Ann2", "Ann2"))
               for part in ((root, None, None, "Boat"), (f"{person}_Torso", None, None, root),
                            (f"{person}_glasses_temple", (x, 1, -3), size, f"{person}_Torso")))], {"boat": 1})}
    for (name, (parts, count)), frame in zip(cases.items(), views(root / "parts", [parts for parts, _ in cases.values()]),
                                             strict=True):
        assert frame["kinds"] == count, (name, count, frame["kinds"])

    # What a name says about the group it is in.
    slab, hut = ((0, 0, -500), (900, 300, 1)), ((0, 0, -20), (3, 3, 3))
    groups = (("SEA", "TidalSheet", "known_300p", True), ("HILL", "Slab", "rise", None),
              ("SEA", "CLOUD", "known_300p", False), ("Place", "HILL_Snow", "known_50p", True),
              ("HILL", "Grass", "known_50p", True), ("Place", "GROUND", "known_50p", False),
              ("Place", "Ridge0", "known_50p", True), ("Place", "Ridge0", "rise", None))
    tops = (("Scene_root", 1), ("Environment_root", 1), ("SKY_ISLAND", 1), ("HOUSE_1_rig", 1), ("STAR_HOTEL", 1),
            ("STAR_THINGS", 1), ("Cast", 0), ("CITY_SKY", 0))
    frames = iter(views(root / "groups", [
        *([(group, None, None), (part, *slab, group), HERO] for group, part, *_ in groups),
        *([("World", None, None), (top, None, None, "World"), ("HOUSE_1", *hut, top)] for top, _ in tops),
        [("SEA", None, None), ("BOAT_1", *slab, "SEA")],
        [("GROUND", (0, -.3, 0), (400, .3, 400)), HERO, *((f"LAMP_{i}", (2 * i - 6, 5, -24), (1, 1, 1)) for i in range(7))]]))
    for (group, part, key, value), frame in zip(groups, frames):
        assert frame[key] is value if value is not None else frame[key] > 15, (group, part, frame)
    for (top, count), frame in zip(tops, frames):
        assert sum(frame["kinds"].values()) == count, (top, frame)
    assert next(frames)["kinds"] == {"boat": 1}
    assert next(frames)["rise"] < 1   # lamps hang in the air, so they make no hill
    # In an episode: the plan names the wide shots, a written reason excuses a miss, and an older video is left alone.
    film = root / "Film"
    for part in ("01_formula", "02_script", "03_plans"):
        (film / part).mkdir(parents=True)
    plan = film / "03_plans/07_lighting_camera_fx_plan.md"
    head = "| Shot | View |\n| --- | --- |\n| S01 | far |\n"
    plan.write_text(head + "| S02 | middle |\n| S03 | far |\n")
    (film / "01_formula/beat-table.md").write_text(
        "Rules: new\n\n| Exception | Reason |\n| --- | --- |\n| world-wide | The library is one small room |\n")
    take = write(film / "04_three/take-01", FULL, VIEWS)
    code, said, rows, _ = scan(take)
    assert code == 0 and rows["world-wide"]["value"] < 20 and rows["world-wide"]["status"] == "excused", said
    plan.write_text(head + "| S02 | far, riding |\n| S03 | close |\n")
    assert scan(take)[2]["world-wide"]["status"] == "pass"
    # Above the roofs the town must be full. A look down at a shelf in the library is no wide view.
    plan.write_text(head.replace("far", "Above") + "| S01 | close |\n| S02 | middle |\n| S03 | above |\n")
    assert scan(take)[2]["world-wide"]["value"] == 27
    (film / "01_formula/beat-table.md").write_text("")
    for part in ("01_formula", "02_script", "03_plans"):
        os.utime(film / part, (START.timestamp() - 3600,) * 2)
    code, said, rows, _ = scan(take)
    assert code == 0 and "keeps the rules it began with" in said and not rows, said
    assert set(scan(take, "--rules", "new")[2]) == set(CHECKS)
print("world scan tests passed")

"""Blender 5.2 check for build_crowd.py: 500 instanced members, variety, seeded poses, drift, near and far detail,
bib digits and one Fast EEVEE frame.

blender -t 2 -b --factory-startup --python-exit-code 1 --python tests/test_crowd.py -- [--out DIR]
--out keeps the full 1080x1440 frame and a close crop for a human check (default: a temporary folder).
"""

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_crowd import (BIB, DETAIL, DIGITS, HAIR_STYLES, HAIRS, HATS, HEADING_JITTER, HEADS, HEIGHT,  # noqa: E402
                         JACKETS, MAX_MEMBERS, POSE_SETS, POSES, REACH, SHIRTS, SKINS, build_crowd)
from fast_eevee_scene import TRIANGLE_BUDGET, configure_scene, visible_triangles  # noqa: E402

FPS = 60
AREA = (-45, -30, 45, 30)


def members(crowd):
    """Each member's (pose set, pose, hat, hair style, near) and world matrix at the current frame, from the evaluated instances."""
    graph = bpy.context.evaluated_depsgraph_get()
    geometry = crowd.evaluated_get(graph).evaluated_geometry()  # owns the cloud: keep it alive while reading
    cloud = geometry.instances_pointcloud()
    pieces = [ref.mesh.attributes["crowd_piece"].data[0].value for ref in geometry.instance_references()]
    picks = []
    for item in cloud.attributes[".reference_index"].data:
        figure, head = divmod(pieces[item.value], len(HEADS))
        group, pose = divmod(figure, POSES)
        near, group = divmod(group, len(POSE_SETS))
        picks.append((group, pose, *HEADS[head], bool(near)))
    return picks, [crowd.matrix_world @ item.value for item in cloud.attributes["instance_transform"].data]


def camera(scene, name, eye, target, lens):
    obj = bpy.data.objects.new(name, bpy.data.cameras.new(name))
    scene.collection.objects.link(obj)
    obj.location = eye
    obj.rotation_euler = (Vector(target) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
    obj.data.lens, obj.data.clip_end = lens, 300
    return obj


def raises(call, text):
    try:
        call()
    except ValueError as error:
        assert text in str(error), error
    else:
        raise AssertionError(f"expected a ValueError about {text!r}")


def hue_bins(path, size):
    """Coarse 30-degree hue bins holding at least 200 vivid pixels of a rendered picture."""
    image = bpy.data.images.load(str(path))
    try:
        assert tuple(image.size) == size, tuple(image.size)
        rgb = np.empty(size[0] * size[1] * 4, np.float32)
        image.pixels.foreach_get(rgb)
        rgb = rgb.reshape(-1, 4)[:, :3]
    finally:
        bpy.data.images.remove(image)
    top, low = rgb.max(1), rgb.min(1)
    vivid = rgb[(top > 0.03) & (top - low > 0.5 * top)]
    r, g, b = vivid.T
    hue = np.degrees(np.arctan2(math.sqrt(3) * (g - b), 2 * r - g - b)) % 360
    return int((np.bincount((hue // 30).astype(int), minlength=12) >= 200).sum())


def scene_setup():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.world = bpy.data.worlds.new("Sky")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.45, 0.55, 0.7, 1)
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    scene.collection.objects.link(sun)
    sun.data.energy = 3.5
    sun.rotation_euler = (math.radians(50), 0, math.radians(-25))
    ground = bpy.data.meshes.new("Ice")
    ground.from_pydata([(-150, -150, 0), (150, -150, 0), (150, 150, 0), (-150, 150, 0)], [], [(0, 1, 2, 3)])
    ground.materials.append(bpy.data.materials.new("Ice"))
    ground.materials[0].diffuse_color = (0.6, 0.65, 0.7, 1)
    scene.collection.objects.link(bpy.data.objects.new("Ice", ground))
    scene.camera = camera(scene, "Wide", (0, -70, 75), (0, 0, 0), 24)
    # Build at the final frame rate: the drift origin is fixed in seconds.
    configure_scene(scene, look="fast", samples=4, shadow_key="Sun", fps=FPS, resolution=(1080, 1440))
    return scene


def decode_bibs(out):
    """Render 8 members' front and back bibs under a key light along the view axis, and read their digits."""
    width, height, gap = 2400, 150, 5.0
    scene = bpy.data.scenes.new("Bibs")
    bpy.context.window.scene = scene  # configure_scene and the depsgraph below work on the active scene
    scene.world = bpy.data.worlds.new("Bib Dark")
    scene.world.color = (0.02, 0.02, 0.02)
    sun = bpy.data.objects.new("Bib Sun", bpy.data.lights.new("Bib Sun", "SUN"))
    cam = bpy.data.objects.new("Bib Cam", bpy.data.cameras.new("Bib Cam"))
    scene.collection.objects.link(sun)
    scene.collection.objects.link(cam)
    sun.data.energy = 4.0
    cam.data.type, cam.data.ortho_scale, cam.data.clip_end = "ORTHO", 8 * gap, 60
    scene.camera = cam
    configure_scene(scene, look="fast", samples=4, shadow_key="Bib Sun", fps=FPS, resolution=(width, height))
    crowd, table = build_crowd(scene, points=[(i * gap, 0) for i in range(8)], poses=("idle",), heading=180,
                               seed=5, name="Bibs")
    scene.frame_set(37)
    geometry = crowd.evaluated_get(bpy.context.evaluated_depsgraph_get()).evaluated_geometry()
    cloud, refs = geometry.instances_pointcloud(), list(geometry.instance_references())  # refs own their meshes
    indices = [item.value for item in cloud.attributes[".reference_index"].data]
    matrices = [crowd.matrix_world @ item.value for item in cloud.attributes["instance_transform"].data]
    for side in (1, -1):  # 1: the camera at -Y sees the front bibs; -1: the camera at +Y sees the back bibs
        cam.location = (3.5 * gap, -20 * side, 3.2)
        cam.rotation_euler = (math.radians(90), 0, 0 if side == 1 else math.pi)
        sun.rotation_euler = (math.radians(80 * side), 0, math.radians(5))  # ~10 degrees off the view axis
        scene.render.filepath = str(out / f"bibs_{'front' if side == 1 else 'back'}")
        assert bpy.ops.render.render(write_still=True, scene="Bibs") == {"FINISHED"}
        image = bpy.data.images.load(scene.render.filepath + ".png")
        luma = np.empty(width * height * 4, np.float32)
        image.pixels.foreach_get(luma)
        bpy.data.images.remove(image)
        luma = luma.reshape(height, width, 4)[:, :, :3].mean(axis=2)  # row 0 is the bottom
        for i, row in enumerate(table):
            mesh, uv = refs[indices[i]].mesh, refs[indices[i]].mesh.uv_layers["UVMap"].data
            corners, facing = None, Vector((0, -side, 0))  # from the bib toward the camera
            for poly in (p for p in mesh.polygons if p.material_index == BIB):
                got = {tuple(round(c) for c in uv[loop].uv): matrices[i] @ mesh.vertices[mesh.loops[loop].vertex_index].co
                       for loop in poly.loop_indices}
                quad = [got[0, 0], got[1, 0], got[1, 1], got[0, 1]]
                if (quad[1] - quad[0]).cross(quad[3] - quad[0]).dot(facing) > 0:
                    corners = quad

            def at(u, v):
                p = world_to_camera_view(scene, cam, corners[0] + (corners[1] - corners[0]) * u + (corners[3] - corners[0]) * v)
                return float(luma[int(p.y * height), int(p.x * width)])

            cells = [[[at((d + (c + 0.5) / 5) / 3, 1 - (r + 0.5) / 7) for c in range(5)] for r in range(7)] for d in range(3)]
            paper = float(np.median([cell[r][c] for cell in cells for r in range(7) for c in range(5)
                                     if c in (0, 4) or r in (0, 6)]))
            darkest = min(cell[r][c] for cell in cells for r in range(1, 6) for c in range(1, 4))
            assert paper > 0.5 and darkest < 0.5 * paper, (side, i, paper, darkest)  # ink stays dark, not greyed
            read = "".join(str(DIGITS.index(bits)) if bits in DIGITS else "?" for bits in (
                "".join("1" if cell[r][c] < (paper + darkest) / 2 else "0" for r in range(1, 6) for c in range(1, 4))
                for cell in cells))
            assert read == str(row["number"]), (side, i, read, row["number"])  # wrong place values or mirrored bibs fail


def check_detail(scene):
    """Near and far figures stay in reach, switch on the active camera's distance, and 200 near ones keep their budget."""
    scene.collection.children["Crowd"].hide_viewport = scene.collection.children["Crowd"].hide_render = True
    crowd, table = build_crowd(scene, count=200, area=(-25, -18, 25, 18), scale=0.35, seed=7, name="Levels")
    mesh = bpy.data.objects["Levels Pieces"].data
    reach, figures = [0.0, 0.0], [Counter(), Counter()]
    for poly, piece in zip(mesh.polygons, mesh.attributes["crowd_piece"].data):
        near = piece.value // (len(POSE_SETS) * POSES * len(HEADS))
        reach[near] = max(reach[near], *(mesh.vertices[i].co.xy.length for i in poly.vertices))
        figures[near][piece.value] += len(poly.vertices) - 2
    assert max(reach) <= REACH / 2, reach  # so no two members at the default spacing can touch
    print("detail: widest far and near figures %.3f and %.3f (limit %.2f); triangles %s and %s" % (
        *reach, REACH / 2, *(f"{min(f.values())}-{max(f.values())}" for f in figures)))

    # The switch follows the active camera: one near the crowd's edge, then the wide one, then a marker cut between them.
    wide = scene.camera
    edge = camera(scene, "Edge", (0, -24, 2), (0, 0, 1), 30)
    cutoff = DETAIL * HEIGHT * 0.35

    def near_flags():
        return [pick[4] for pick in members(crowd)[0]]

    def expected(cam):
        bpy.context.view_layer.update()
        return [(Vector(row["position"]) - cam.matrix_world.translation).length < cutoff for row in table]

    scene.camera = edge
    assert 20 < sum(expected(edge)) < 180 and near_flags() == expected(edge)
    scene.camera = wide
    assert not any(expected(wide)) and not any(near_flags())
    edge.location.y = -14  # a moving camera
    scene.camera = edge
    assert near_flags() == expected(edge)
    frame = scene.frame_current
    for at, cam in ((frame, wide), (frame + 10, edge)):
        scene.timeline_markers.new(cam.name, frame=at).camera = cam
    for at, cam in ((frame + 1, wide), (frame + 11, edge), (frame + 2, wide)):
        scene.frame_set(at)
        assert scene.camera == cam and near_flags() == expected(cam), (at, cam.name)
    scene.timeline_markers.clear()

    # A cut-off of 0 never shows the near level; one past the whole crowd always does, within budget.
    far = build_crowd(scene, count=20, area=(-5, -5, 5, 5), spacing=0.5, detail=0.0, name="All far")[0]
    edge.location = (0, 0, 2)
    assert not any(pick[4] for pick in members(far)[0])
    scene.collection.children.unlink(bpy.data.collections["All far"])
    scene.collection.children.unlink(bpy.data.collections["Levels"])
    crowd, _ = build_crowd(scene, count=200, area=(-25, -18, 25, 18), scale=0.35, seed=7, detail=1000.0, name="All near")
    assert all(near_flags())
    triangles = visible_triangles(scene, bpy.context.view_layer, shadow_key="Sun") - 2  # less the floor
    assert triangles < 220_000, triangles
    scene.collection.children.unlink(bpy.data.collections["All near"])
    scene.collection.children["Crowd"].hide_viewport = scene.collection.children["Crowd"].hide_render = False
    scene.camera = wide
    return triangles


def main(out):
    scene = scene_setup()
    started = time.perf_counter()
    crowd, table = build_crowd(scene, count=500, area=AREA, scale=0.35, seed=7, toward=(0, -50))
    build_seconds = time.perf_counter() - started
    collection = bpy.data.collections["Crowd"]
    assert list(collection.objects) == [crowd] and crowd.modifiers[0].type == "NODES"
    assert not (bpy.app.handlers.frame_change_pre or bpy.app.handlers.frame_change_post)
    # The shaders read the instancer's per-member attributes: jacket, shirt, skin, hair and hat
    # colours, and the bib number.
    read = {node.attribute_name for material in bpy.data.objects["Crowd Pieces"].data.materials
            for node in material.node_tree.nodes if node.type == "ATTRIBUTE"}
    assert len(read) == 6 and read <= set(crowd.data.attributes.keys()), read

    # Variety: 500 unique bibs; every jacket, hat, skin and pose set used, evenly.
    assert len(JACKETS) >= 12 and len(HATS) == 8 and "none" in HATS and len(SKINS) >= 4
    assert len(table) == 500 and len({row["number"] for row in table}) == 500
    for key, variants in (("jacket", range(len(JACKETS))), ("hat", HATS), ("skin", range(len(SKINS))),
                          ("shirt", range(len(SHIRTS))), ("hair", range(len(HAIRS))),
                          ("pose_set", POSE_SETS)):
        counts = Counter(row[key] for row in table)
        assert set(counts) == set(variants) and max(counts.values()) - min(counts.values()) <= 1, (key, counts)
    bare = Counter(row["style"] for row in table if row["hat"] == "none")
    assert set(bare) == set(HAIR_STYLES) and max(bare.values()) - min(bare.values()) <= 1, bare
    assert all(row["style"] == "crop" for row in table if row["hat"] != "none")
    spots = [row["position"][:2] for row in table]
    assert all(AREA[0] <= x <= AREA[2] and AREA[1] <= y <= AREA[3] for x, y in spots)
    assert min(math.dist(a, b) for i, a in enumerate(spots) for b in spots[i + 1:]) >= REACH * 0.35  # default: no overlap
    assert all(row["position"][2] == 0.0 for row in table)

    # The same seed (from the stored parameters) rebuilds the same crowd; another seed does not.
    scene.frame_set(37)
    picks, matrices = members(crowd)
    assert len(picks) == 500
    for matrix, row in zip(matrices, table):  # on its spot, at scale, facing the point within the jitter
        assert (matrix.translation - Vector(row["position"])).length < 1e-5
        assert abs(matrix.to_scale().x - 0.35) < 1e-5
        forward = (matrix.to_3x3() @ Vector((0, 1, 0))).xy
        assert math.degrees(forward.angle(Vector((0, -50)) - matrix.translation.xy)) <= HEADING_JITTER + 0.01
    assert [pick[0] for pick in picks] == [list(POSE_SETS).index(row["pose_set"]) for row in table]
    assert [(HATS[pick[2]], pick[3]) for pick in picks] == [(row["hat"], row["style"]) for row in table]
    params = json.loads(crowd["kreelux_crowd_params"])
    again, same = build_crowd(scene, **{**params, "name": "Crowd again"})
    assert same == table and members(again) == (picks, matrices)
    other = build_crowd(scene, **{**params, "name": "Crowd other", "seed": 8})[1]
    assert [row["position"] for row in other] != [row["position"] for row in table]
    assert [row["number"] for row in other] != [row["number"] for row in table]
    for name in ("Crowd again", "Crowd other"):
        scene.collection.children.unlink(bpy.data.collections[name])

    # Poses: no pose holds over 10% of its set at any sampled frame, and every member changes pose within 2 s.
    sizes = Counter(row["pose_set"] for row in table)
    seen = [set() for _ in table]
    worst_share = 0.0
    started = time.perf_counter()
    window = range(scene.frame_start, scene.frame_start + 2 * FPS + 1, FPS // 10)
    for frame in window:
        scene.frame_set(frame)
        picks = members(crowd)[0]
        shared = Counter(pick[:2] for pick in picks)
        worst = max(count / sizes[list(POSE_SETS)[group]] for (group, _), count in shared.items())
        assert worst <= 0.10, (frame, worst, shared)
        worst_share = max(worst_share, worst)
        for poses, pick in zip(seen, picks):
            poses.add(pick[1])
    frame_seconds = (time.perf_counter() - started) / len(window)
    assert all(len(poses) > 1 for poses in seen), [i for i, poses in enumerate(seen) if len(poses) < 2]

    # Drift: a member moves by drift x time from its table position at the start frame.
    skaters, rows = build_crowd(scene, count=12, area=(-10, 36, 10, 50), poses=("skate",), drift=(1.5, -0.5),
                                scale=0.35, seed=3, name="Skaters")
    scene.frame_set(scene.frame_start)
    start = [matrix.translation for matrix in members(skaters)[1]]
    assert all((p - Vector(row["position"])).length < 1e-5 for p, row in zip(start, rows))
    scene.frame_set(scene.frame_start + 90)
    moved = [matrix.translation for matrix in members(skaters)[1]]
    assert all((b - a - Vector((2.25, -0.75, 0))).length < 1e-4 for a, b in zip(start, moved))
    for matrix in members(skaters)[1]:  # with no heading or toward, they face along the drift
        forward = (matrix.to_3x3() @ Vector((0, 1, 0))).xy
        assert math.degrees(forward.angle(Vector((1.5, -0.5)))) <= HEADING_JITTER + 0.01
    scene.collection.children.unlink(bpy.data.collections["Skaters"])

    near_triangles = check_detail(scene)

    # Bad input raises.
    raises(lambda: build_crowd(scene, count=3, area=AREA, points=[(0, 0)] * 3, name="X"), "either an area")
    raises(lambda: build_crowd(scene, count=MAX_MEMBERS + 1, area=AREA, name="X"), "members")
    raises(lambda: build_crowd(scene, count=50, area=(0, 0, 2, 2), spacing=1.0, name="X"), "fit the area")
    raises(lambda: build_crowd(scene, count=5, area=AREA, poses=("dance",), name="X"), "pose sets")
    raises(lambda: build_crowd(scene, count=5, area=AREA, detail=-1.0, name="X"), "a detail of 0 or more")
    raises(lambda: build_crowd(scene, count=5, area=AREA), "new crowd name")
    for bad in (None, 5, "  "):
        raises(lambda: build_crowd(scene, count=5, area=AREA, name=bad), "new crowd name")

    # Budget, then one saved-and-reopened Fast EEVEE frame of the full crowd and a close crop.
    scene.frame_set(scene.frame_start + 30)
    triangles = visible_triangles(scene, bpy.context.view_layer, shadow_key="Sun")
    assert triangles < 300_000 and triangles < TRIANGLE_BUDGET, triangles
    framed = [world_to_camera_view(scene, scene.camera, Vector(row["position"]) + Vector((0, 0, z)))
              for row in table for z in (0, 1.8)]
    assert all(0 < p.x < 1 and 0 < p.y < 1 and p.z > 0 for p in framed)
    front = min((row for row in table if abs(row["position"][0]) < 4), key=lambda row: row["position"][1])
    x, y, _ = front["position"]
    camera(scene, "Close", (x + 0.4, y - 4.2, 1.4), (x, y + 1.0, 0.8), 30)
    path = out / "crowd.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(path))
    bpy.ops.wm.open_mainfile(filepath=str(path))
    scene = bpy.context.scene
    glyphs = bpy.data.images["Crowd Glyphs"]
    ink = np.empty(len(glyphs.pixels), np.float32)
    glyphs.pixels.foreach_get(ink)
    assert glyphs.packed_file is not None and 0 < ink[0::4].sum() < len(ink) / 8, "bib and face glyphs lost on reload"
    timings, bins = {}, {}
    for name, size in (("Wide", (1080, 1440)), ("Close", (720, 960))):
        scene.camera = scene.objects[name]
        scene.render.resolution_x, scene.render.resolution_y = size
        scene.render.filepath = str(out / f"crowd_{name.lower()}")
        started = time.perf_counter()
        assert bpy.ops.render.render(write_still=True) == {"FINISHED"}
        timings[name] = time.perf_counter() - started
        bins[name] = hue_bins(out / f"crowd_{name.lower()}.png", size)
        print(f"{name}: {size[0]}x{size[1]} rendered in {timings[name]:.1f} s, {bins[name]} vivid hue bins")
    decode_bibs(out)
    # Jackets, hats and skins read instance attributes; broken wiring renders them black (2 bins or fewer).
    assert bins["Wide"] >= 6, bins
    print(f"crowd: built in {build_seconds:.2f} s, {frame_seconds * 1000:.0f} ms per evaluated frame, "
          f"largest share of a set in one pose {worst_share:.1%}, "
          f"{triangles:,} evaluated frame triangles (crowd plus a 2-triangle floor), "
          f"{near_triangles:,} for 200 near members alone, "
          f"full frame {timings['Wide']:.1f} s")
    print("PASS: 500 members, unique bibs, even variety, seeded rebuild, pose spread and change, drift, "
          "near and far detail, bib digits, bad input, triangle budget, saved Fast EEVEE frame")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        main(args.out)
    else:
        with TemporaryDirectory(prefix="kreelux-crowd-") as folder:
            main(Path(folder))

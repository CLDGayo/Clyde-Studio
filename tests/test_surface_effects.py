"""Blender 5.2 regression for surface_effects.py: impact rings, crack lines and the glide fan.

blender -t 2 -b --factory-startup --python-exit-code 1 --python tests/test_surface_effects.py
"""

import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from fast_eevee_scene import TRIANGLE_BUDGET, configure_scene  # noqa: E402
from surface_effects import (  # noqa: E402
    DARKEN_S, RING_DELAY, RING_PEAK, RING_STEP, WISP_GROW, WISP_PEAK, crack_lines, glide_fan, impact_rings,
)

SIZE = (270, 360)


def fresh(fps, *, ortho=6.0, center=(0, 0)):
    """An empty scene at fps with a dark world, a sun to act as the shadow key and an overhead camera."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = fps, 1
    scene.render.resolution_x, scene.render.resolution_y = SIZE
    scene.render.resolution_percentage = 100
    scene.frame_start, scene.frame_end = 1, 400
    scene.world = bpy.data.worlds.new("World")
    scene.world.color = (.05, .05, .05)
    sun = bpy.data.objects.new("Key", bpy.data.lights.new("Key", "SUN"))
    scene.collection.objects.link(sun)
    camera = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    scene.collection.objects.link(camera)
    camera.data.type, camera.data.ortho_scale = "ORTHO", ortho
    camera.location = (*center, 5)
    scene.camera = camera
    return scene, camera


def at(frame):
    bpy.context.scene.frame_set(frame)


def triangles(obj):
    obj.data.calc_loop_triangles()
    return len(obj.data.loop_triangles)


def world_z(objs):
    zs = [(obj.matrix_world @ v.co).z for obj in objs for v in obj.data.vertices]
    return min(zs), max(zs)


def check_flat(objs, surface_z):
    low, high = world_z(objs)
    assert surface_z < low and high - surface_z <= .005, (surface_z, low, high)  # above the surface, a few mm
    assert sum(triangles(o) for o in objs) < TRIANGLE_BUDGET // 500, [triangles(o) for o in objs]


def pixels(scene, name):
    """Render the current frame to a PNG and return a luma(x, y) reader for it (y up, display values)."""
    scene.render.image_settings.file_format = "PNG"
    scene.render.use_overwrite = True
    scene.render.filepath = str(Path(TMP) / name)
    assert bpy.ops.render.render(write_still=True) == {"FINISHED"}
    image = bpy.data.images.load(str(Path(TMP) / name))
    image.colorspace_settings.name = "Non-Color"  # read the stored display values untouched
    data, width = list(image.pixels), image.size[0]
    bpy.data.images.remove(image)

    def luma(x, y):
        i = (int(y) * width + int(x)) * 4
        return .2126 * data[i] + .7152 * data[i + 1] + .0722 * data[i + 2]
    return luma


def pixel(scene, camera, point):
    view = world_to_camera_view(scene, camera, Vector(point))
    return view.x * SIZE[0], view.y * SIZE[1]


def test_rings():
    for fps in (24, 30, 60):
        scene, _ = fresh(fps)
        start, grow, wisp, radius = 10, .15, 1.0, 2.0
        objs = impact_rings((1, 2, .5), start, radius=radius, count=2, grow=grow, wisp=wisp, seed=3)
        assert len(objs) == 4
        check_flat(objs, .5)
        end = math.ceil(start + RING_DELAY * grow * fps + (grow + wisp) * fps) + 1
        at(end)
        assert all(o.color[3] < 1e-6 for o in objs), "every ring is invisible at the end"
        for i, (disc, ring) in enumerate(zip(objs[0::2], objs[1::2])):
            first = start + i * RING_DELAY * grow * fps
            grown = math.ceil(first + grow * fps) + 1
            at(grown)
            final = max(math.hypot(v.co.x, v.co.y) for v in disc.data.vertices) * disc.scale.x
            assert abs(final - radius * (1 + RING_STEP * i)) <= .05 * final, (fps, i, final)
            for f in range(math.ceil(first) + 1, grown):
                at(f)
                u = min((f - first) / fps / grow, 1)
                size = max(math.hypot(v.co.x, v.co.y) for v in disc.data.vertices) * disc.scale.x
                assert abs(size - final * (1 - (1 - u) ** 2)) <= .05 * final, (fps, i, f, size)
                if size <= .6 * final:
                    assert disc.color[3] >= .99 * RING_PEAK, (fps, f, disc.color[3])
                if size >= .9 * final:
                    assert disc.color[3] < .6 * RING_PEAK, (fps, f, disc.color[3])
            at(grown)
            assert disc.color[3] < 1e-6 and ring.color[3] > .6 * WISP_PEAK, (fps, disc.color[3], ring.color[3])
            at(math.floor(first))
            assert ring.color[3] == 0 and disc.color[3] == 0
            at(round(first + (grow + wisp / 2) * fps))  # half way through the wisp
            assert abs(ring.color[3] - WISP_PEAK / 2) < .12 * WISP_PEAK, (fps, ring.color[3])
            at(round(first + (grow + wisp) * fps))
            size = max(math.hypot(v.co.x, v.co.y) for v in ring.data.vertices) * ring.scale.x
            assert abs(size - final * (1 + WISP_GROW)) <= .05 * final and ring.color[3] < .05 * WISP_PEAK
        assert "Impact" in objs[0].name and objs[0].visible_shadow is False
    for bad in (dict(radius=0), dict(radius=1, count=0), dict(radius=1, grow=-1), dict(radius=1, color=(1, 1)),
                dict(radius=1, color=(1, 1, 1, .5)), dict(radius=1, seed="a")):
        try:
            impact_rings((0, 0, 0), 1, **bad)
        except ValueError:
            continue
        raise AssertionError(f"impact_rings accepted {bad}")


def segments(obj):
    """Centre-line segments (a, b, u_a, u_b) of a strip mesh, read back from its geometry and UVs."""
    mesh, uv = obj.data, obj.data.uv_layers[0].data
    out, polys = [], mesh.polygons
    if obj["kreelux_effect"] == "crack_lines":
        polys = polys[len(polys) * 2 // 3:]  # the core strips come last, after the two rim strips
    for poly in polys:
        v = [mesh.vertices[i].co for i in poly.vertices]
        out.append((((v[0] + v[1]) / 2).to_2d(), ((v[3] + v[2]) / 2).to_2d(),
                    uv[poly.loop_start].uv.x, uv[poly.loop_start + 2].uv.x))
    return out


def revealed(obj, frame):
    at(frame)
    return sum((b - a).length * min(1, max(0, (obj.color[0] - ua) / (ub - ua))) for a, b, ua, ub in segments(obj))


def proper_crossings(segs):
    found = 0
    for i, (a, b, *_) in enumerate(segs):
        for c, d, *_ in segs[i + 1:]:
            r, s = b - a, d - c
            den = r.x * s.y - r.y * s.x
            if abs(den) < 1e-12:
                continue
            t = ((c.x - a.x) * s.y - (c.y - a.y) * s.x) / den
            w = ((c.x - a.x) * r.y - (c.y - a.y) * r.x) / den
            found += 1e-4 < t < 1 - 1e-4 and 1e-4 < w < 1 - 1e-4  # float32 mesh: ends touch within 1e-4
    return found


def junction_angles(segs):
    """Angle (degrees) between each branch's first segment and its parent's tangent, measured on the mesh."""
    spokes = {}
    for a, b, *_ in segs:
        for p, q in ((a, b), (b, a)):
            spokes.setdefault((round(p.x, 5), round(p.y, 5)), []).append((p, q - p))
    out = []
    for hub in (v for v in spokes.values() if len(v) == 3):
        # the parent's two segments are the pair that runs closest to straight on; the third is the branch
        pair = max(((i, j) for i in range(3) for j in range(i + 1, 3)), key=lambda ij: hub[ij[0]][1].angle(hub[ij[1]][1]))
        branch = hub[3 - sum(pair)][1]
        tangent = hub[pair[1]][1] - hub[pair[0]][1]  # next point minus previous point
        out.append(math.degrees(branch.angle(tangent)))
    return out


def shape(obj):
    return [tuple(round(c, 7) for c in v.co) for v in obj.data.vertices]


def test_cracks():
    for fps in (24, 30, 60):
        scene, _ = fresh(fps)
        start, speed = 10, 6.0
        crack = crack_lines((1, -1, .2), start, seed=7, length=3, branches=3, speed=speed, rim_width=.06)
        segs = segments(crack)
        total, umax = sum((b - a).length for a, b, *_ in segs), max(s[3] for s in segs)
        done = start + umax / speed * fps
        grown = [revealed(crack, f) for f in range(start - 2, math.ceil(done) + 4)]
        assert grown[:3] == [0, 0, 0], grown[:3]
        assert all(x <= y + 1e-9 for x, y in zip(grown, grown[1:])), "reveal must never shrink"
        assert all(x < y for x, y in zip(grown[2:], grown[3:math.ceil(done) - start + 3])), "reveal grows every frame"
        assert grown[math.ceil(done) - start + 2] > total - 1e-6, (fps, grown[-5:], total)
        assert revealed(crack, math.floor(done) - 1) < total - 1e-3
        half = start + round(umax / speed * fps / 2)
        at(half)
        assert abs(crack.color[0] - speed * (half - start) / fps) < .01 * speed * (half - start) / fps
    # Geometry: seeded, branching, flat, no crossings, Y and T junctions.
    scene, _ = fresh(60)
    crack = crack_lines((1, -1, .2), 10, seed=7, length=3, branches=3, rim_width=.06)
    segs = segments(crack)
    degree = {}
    for a, b, *_ in segs:
        for p in (a, b):
            key = (round(p.x, 5), round(p.y, 5))
            degree[key] = degree.get(key, 0) + 1
    junctions = [p for p, n in degree.items() if n >= 3]
    angles = list(crack["kreelux_junction_deg"])
    assert len(junctions) == len(angles) == 3, (junctions, angles)
    assert all(40 <= a <= 65 or 85 <= a <= 95 for a in angles), angles
    measured = junction_angles(segs)
    assert all(abs(m - r) < 1 for m, r in zip(sorted(measured), sorted(angles))), (measured, angles)  # recorded = real
    for seed in range(40):  # the real first branch segment leaves at a Y or T angle, on every seed
        measured = junction_angles(segments(crack_lines((0, 0, 0), 1, seed=seed, length=3, branches=4)))
        assert len(measured) == 4 and all(39 <= m <= 66 or 84 <= m <= 96 for m in measured), (seed, measured)
    assert proper_crossings(segs) == 0, "no two lines may cross"
    assert crack.location.z > .2 and max(abs(v.co.z) for v in crack.data.vertices) == 0
    check_flat([crack], .2)
    assert max(s[3] for s in segs) > 3, "branches add reach beyond the main line"
    for seed in range(20):  # many seeds, wider networks: still nothing crosses
        assert proper_crossings(segments(crack_lines((0, 0, 0), 1, seed=seed, length=3, branches=6))) == 0, seed
    same = crack_lines((5, 5, 0), 10, seed=7, length=3, branches=3, rim_width=.06)
    other = crack_lines((1, -1, .2), 10, seed=8, length=3, branches=3, rim_width=.06)
    assert shape(same) == shape(crack) and shape(other) != shape(crack)
    assert same.location.x == 5 and crack.location.x == 1
    default = crack_lines((0, 0, 0), 10, seed=1, length=2, branches=0)
    at(10 + round(60 * .25))  # default speed: the main line (length 2) is done in a quarter second
    assert abs(default.color[0] - 2.0) < .05 and not default["kreelux_junction_deg"].to_list()
    for bad in (dict(length=0), dict(length=1, speed=0), dict(length=1, branches=-1), dict(length=1, seed=1.5),
                dict(length=1, rim_color=(1, 1, 1, 1, 1))):
        try:
            crack_lines((0, 0, 0), 1, **{"seed": 1, **bad})
        except ValueError:
            continue
        raise AssertionError(f"crack_lines accepted {bad}")


def test_crack_render():
    scene, camera = fresh(60, ortho=6, center=(0.5, 0))
    start = 10
    crack = crack_lines((0, 0, 0), start, seed=11, length=2, branches=2, rim_width=.06)
    configure_scene(scene, samples=4, shadow_key="Key", fps=60, resolution=SIZE, look="fast")
    segs = segments(crack)
    centre = sum((p for s in segs for p in s[:2]), Vector((0, 0))) / (2 * len(segs))
    camera.location = (centre.x, centre.y, 5)  # keep the whole crack in the tiny frame
    speed, umax = 2 / .25, max(s[3] for s in segs)
    far = lambda s: min(((s[0] + s[1]) / 2 - p).length for o in segs[10:] for p in o[:2])
    a, b, ua, ub = max(segs[:10], key=far)  # a main-line segment far from any branch
    mid, normal = (a + b) / 2, Vector((a.y - b.y, b.x - a.x)).normalized()

    def probe(luma, offset):
        point = mid + normal * offset
        return luma(*pixel(scene, camera, (point.x, point.y, .004)))
    at(round(start + ((ua + ub) / 2 / speed + .05) * 60))  # the head just passed: still bright
    luma = pixels(scene, "crack_head.png")
    assert probe(luma, 0) > .5, probe(luma, 0)
    at(start - 1)
    luma = pixels(scene, "crack_before.png")
    assert abs(probe(luma, 0) - probe(luma, .5)) < .02, "nothing shows before the crack starts"
    at(math.ceil(start + (umax / speed + DARKEN_S) * 60) + 6)  # every point is revealed and has darkened
    luma = pixels(scene, "crack_done.png")
    core, rims = probe(luma, 0), (probe(luma, .075), probe(luma, -.075))
    assert core <= .1 and min(rims) >= .8, (core, rims)
    assert probe(luma, .5) < .5, "the frost does not flood the surface"


def test_fan():
    for fps in (24, 30, 60):
        scene, _ = fresh(fps)
        mover = bpy.data.objects.new("Mover", None)
        scene.collection.objects.link(mover)
        last = 1 + 2 * fps  # 2 s at 2 m/s
        for frame, x in ((1, 0), (last, 4)):
            mover.location = (x, 0, 0)
            mover.keyframe_insert("location", frame=frame)
        for curve in mover.animation_data.action.layers[0].strips[0].channelbag(
                mover.animation_data.action.slots[0]).fcurves:
            for point in curve.keyframe_points:
                point.interpolation = "LINEAR"
        fan = glide_fan(mover, 1, last, surface_z=.1, width=.5, life=1.0, seed=2)
        check_flat([fan], .1)
        mesh, uv = fan.data, fan.data.uv_layers[0].data
        times = {mesh.loops[i].vertex_index: uv[i].uv.x for i in range(len(mesh.loops))}
        assert len(mesh.vertices) >= 2 * 2 * 10, len(mesh.vertices)  # sampled about 10 times a second
        for i in range(0, len(mesh.vertices), 2):
            assert times[i] == times[i + 1]
            at(round(times[i] * fps))
            middle = fan.location + (mesh.vertices[i].co + mesh.vertices[i + 1].co) / 2
            assert (middle.to_2d() - mover.location.to_2d()).length < 1e-3, (fps, i)
        at(last // 2)
        assert abs(fan.color[0] - (last // 2) / fps) < 1e-5
        at(last)
        assert abs(fan.color[0] - last / fps) < 1e-5
    other = glide_fan(mover, 1, last, seed=3)
    assert shape(other) != shape(fan) and shape(glide_fan(mover, 1, last, surface_z=.1, width=.5, seed=2)) == shape(
        glide_fan(mover, 1, last, surface_z=.1, width=.5, seed=2))
    for bad in (dict(frame_start=1.5, frame_end=1.9), dict(frame_start=1, frame_end=9, seed=object())):
        try:
            glide_fan(mover, **bad)
        except ValueError:
            continue
        raise AssertionError(f"glide_fan accepted {bad}")
    still = bpy.data.objects.new("Still", None)
    scene.collection.objects.link(still)
    try:
        glide_fan(still, 1, 20)
    except ValueError:
        pass
    else:
        raise AssertionError("glide_fan built a trail behind a subject that does not move")
    # Render: the trail is fainter and wider with age, and gone after its life.
    scene, camera = fresh(30, ortho=6, center=(2, 0))
    mover = bpy.data.objects.new("Mover", None)
    scene.collection.objects.link(mover)
    for frame, x in ((1, 0), (61, 4)):
        mover.location = (x, 0, 0)
        mover.keyframe_insert("location", frame=frame)
    for curve in mover.animation_data.action.layers[0].strips[0].channelbag(
            mover.animation_data.action.slots[0]).fcurves:
        for point in curve.keyframe_points:
            point.interpolation = "LINEAR"
    glide_fan(mover, 1, 61, width=.5, life=1.0)
    configure_scene(scene, samples=4, shadow_key="Key", fps=30, resolution=SIZE, look="fast")
    at(61)
    luma = pixels(scene, "fan.png")
    ground = luma(*pixel(scene, camera, (2, 2.5, 0)))

    def lit(age):  # (brightness on the centre line, width in metres), age seconds behind the subject
        x = 4 - 2 * age
        centre = luma(*pixel(scene, camera, (x, 0, .002))) - ground
        across = sum(luma(*pixel(scene, camera, (x, y / 100, .002))) - ground > .04 for y in range(-40, 41))
        return centre, across / 100
    young, old, gone = lit(.2), lit(.6), lit(1.3)
    assert young[0] > old[0] > .05, (young, old)
    assert 0 < young[1] < old[1] and old[1] > .25, (young, old)
    assert abs(gone[0]) < .02 and gone[1] == 0, gone


def test_looks():
    scene, camera = fresh(24, ortho=6, center=(.5, 0))
    impact_rings((-1, 0, 0), 2, radius=1.0, count=2)
    crack_lines((0, 0, 0), 2, seed=5, length=2, branches=2, rim_width=.05)
    mover = bpy.data.objects.new("Mover", None)
    scene.collection.objects.link(mover)
    for frame, y in ((1, -2), (49, 2)):
        mover.location = (1.5, y, 0)
        mover.keyframe_insert("location", frame=frame)
    glide_fan(mover, 1, 49, width=.5)
    for look in ("fast", "reference"):
        configure_scene(scene, samples=4, shadow_key="Key", fps=24, resolution=SIZE, look=look)
        at(40)
        luma = pixels(scene, f"look_{look}.png")
        ground = luma(1, 1)
        lit = sum(abs(luma(x, y) - ground) > .05 for x in range(0, SIZE[0], 3) for y in range(0, SIZE[1], 3))
        assert lit > 100, (look, lit)  # the rings, crack and fan all drew something


def main():
    global TMP
    with TemporaryDirectory() as TMP:
        test_rings()
        test_cracks()
        test_crack_render()
        test_fan()
        test_looks()
    print("PASS: rings, cracks, glide fan at 24/30/60 fps, flat and cheap, fast and reference looks")


TMP = None
main()

"""Blender 5.2.5 check of build_sky: the five skies (day, golden, sunset, night, aurora) and distance_haze.

Run: blender --python-exit-code 1 --python tests/test_sky.py
Every number is measured on tiny EEVEE renders (270x360, 4 samples) of a snow field under each sky, read back
as display values. The reference targets and the tolerance the test allows are in REF below.
"""

import math
from pathlib import Path
import sys
import time
from tempfile import TemporaryDirectory

import bpy
from bpy_extras.object_utils import world_to_camera_view
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_modular_set import configure_glare, material  # noqa: E402
from build_sky import AURORA_BANDS, AURORA_RAY, PRESETS, distance_haze, look_scene, sky  # noqa: E402
from fast_eevee_scene import TRIANGLE_BUDGET, configure_scene, visible_triangles  # noqa: E402
from targets import judge  # noqa: E402

# Reference value (draft world analysis) and the (low, high) band this test accepts.
REF = {
    "sat_away": (0.36, 0.47), "sat_toward": (0.05, 0.20),   # sky saturation 30% of frame height above the horizon
    "ray_share": (0.05, 0.10),                              # aurora ray width / frame height, measured on pixels
    "mirror": (0.55, 0.75),                                 # reflected / direct aurora (reference 0.6-0.7), at MIRROR_RES
    "night_side": (1.6, 2.4),                               # night sky brightness toward the moon / away (reference ~2)
    "aurora_haze": 0.10,                                    # curtain saturation lost to distance_haze, at most
    "haze_lift": (0.7, 0.9),                                # far land's darks / horizon luma
    "exempt_p5": 0.06,                                      # exempt object's 5th-percentile luma
    "shadow_day": (0.77, 0.81), "shadow_night": (0.3, 0.4),  # shadowed / lit ground, display luma
    "sun_elev_day": (19, 34), "sun_elev_golden": (14, 19),  # degrees above the horizon
    "night_luma": 0.2, "clip": 0.01,
}
SHADOW_TOLERANCE = 0.04
FRINGE = 0.08   # largest colour excursion of a silhouette pixel; an unhazed edge pixel gives about 0.15
RES = (270, 360)
MEASURE_RES = (540, 720)   # ray width and mirror ratio depend on resolution; measure them here
HEADING = 40
HORIZON, ABOVE = 0.386, 0.30   # horizon from the top of the frame; sky is read 30% of frame height above it


def luma(a):
    return a[..., 0] * .2126 + a[..., 1] * .7152 + a[..., 2] * .0722


def saturation(a):
    top = a.max(-1)
    return (top - a.min(-1)) / np.maximum(top, 1e-6)


def snow_field():
    """An empty scene with a big ground, a box and a level 35 mm camera, horizon at 38.6% from the top."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 60
    mesh = bpy.data.meshes.new("Field")
    mesh.from_pydata([(-3000, -3000, 0), (3000, -3000, 0), (3000, 3000, 0), (-3000, 3000, 0)], [], [(0, 1, 2, 3)])
    field = bpy.data.objects.new("Field", mesh)
    mesh.materials.append(material("Snow", (.8, .8, .82)))
    scene.collection.objects.link(field)
    block = bpy.data.objects.new("Block", bpy.data.meshes.new("Block"))
    block.data.from_pydata([(x, y, z) for z in (0, 2) for y in (-1, 1) for x in (-1, 1)], [],
                           [(0, 1, 3, 2), (4, 6, 7, 5), (0, 2, 6, 4), (1, 5, 7, 3), (0, 4, 5, 1), (2, 3, 7, 6)])
    block.data.materials.append(material("Block", (.45, .30, .20)))
    block.location = (0, 14, 0)
    scene.collection.objects.link(block)
    camera = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    camera.data.lens, camera.data.clip_end, camera.data.shift_y = 35, 3000, -(.5 - HORIZON)
    camera.location = (0, 0, 1.6)
    scene.collection.objects.link(camera)
    scene.camera = camera
    return scene, camera


def face(camera, bearing, pitch=0):
    camera.rotation_euler = (math.radians(90 + pitch), 0, -math.radians(bearing))


def shoot(scene, path, frame=1, linear=False):
    """Render to a PNG of display values, or (linear=True) a 16-bit EXR of scene-linear ones."""
    scene.frame_set(frame)
    scene.render.image_settings.file_format = "OPEN_EXR" if linear else "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.use_file_extension = False
    scene.render.use_overwrite = True
    scene.render.filepath = str(path)
    assert bpy.ops.render.render(write_still=True) == {"FINISHED"}
    return read(path)


def read(path):
    picture = bpy.data.images.load(str(path))
    try:
        picture.colorspace_settings.name = "Non-Color"  # raw display values
        w, h = picture.size
        data = np.empty(w * h * 4, dtype=np.float32)
        picture.pixels.foreach_get(data)
        return data.reshape(h, w, 4)[::-1, :, :3].copy()
    finally:
        bpy.data.images.remove(picture)


def sky_stats(a):
    """Frame luma, warmth (red minus blue), clipped share, and sky saturation 30% of frame height above the horizon."""
    h = a.shape[0]
    row = round((HORIZON - ABOVE) * h)
    band = a[row - 4:row + 5]
    return dict(sky_luma=float(luma(band).mean()), luma=float(luma(a).mean()), warmth=float((a[..., 0] - a[..., 2]).mean()),
                clip=float((a.max(-1) >= .99).mean()), sat=float(np.median(saturation(band))))


def render_sky(preset, facing, path, **kwargs):
    scene, camera = snow_field()
    key = sky(scene, preset, sun_heading=HEADING, **kwargs)
    configure_scene(scene, look="fast", samples=4, shadow_key=key.name, fps=60, resolution=RES)
    face(camera, HEADING + (180 if facing == "away" else 0))
    return shoot(scene, path), scene


def check_presets(root):
    stats = {}
    for preset in ("day", "golden", "sunset", "night", "aurora"):
        for facing in ("away", "toward"):
            a, _ = render_sky(preset, facing, root / f"{preset}-{facing}.png")
            stats[preset, facing] = sky_stats(a)
            print(f"{preset:7} {facing:6}", {k: round(v, 3) for k, v in stats[preset, facing].items()})
    low, high = REF["sat_away"]
    assert low <= stats["day", "away"]["sat"] <= high, ("day away saturation", stats["day", "away"])
    assert REF["sat_toward"][0] <= stats["day", "toward"]["sat"] <= REF["sat_toward"][1], stats["day", "toward"]
    assert stats["day", "toward"]["sat"] < stats["day", "away"]["sat"] - 0.1
    assert stats["golden", "away"]["warmth"] > stats["day", "away"]["warmth"] + 0.15, stats
    assert stats["golden", "away"]["warmth"] > 0 > stats["day", "away"]["warmth"], stats
    for preset in ("night", "aurora"):
        for facing in ("away", "toward"):
            assert stats[preset, facing]["luma"] <= REF["night_luma"], (preset, facing, stats[preset, facing])
    assert stats["night", "away"]["luma"] >= .08, stats["night", "away"]
    side = stats["night", "toward"]["sky_luma"] / stats["night", "away"]["sky_luma"]
    print("night sky brightness toward the moon / away: %.2f" % side)
    assert REF["night_side"][0] <= side <= REF["night_side"][1], side
    for key, value in stats.items():
        assert value["clip"] < REF["clip"], (key, value)
    return stats


def shadow_ratio(preset, path):
    """Luma of ground in the block's shadow over lit ground, from a top-down render."""
    scene, camera = snow_field()
    scene.objects["Block"].location = (0, 0, 0)
    scene.objects["Field"].data.materials[0] = material("Mid grey", (.3, .3, .3))  # snow would sit on AgX's white shoulder
    key = sky(scene, preset, sun_heading=HEADING)
    configure_scene(scene, look="fast", samples=4, shadow_key=key.name, fps=60, resolution=RES)
    scene.eevee.taa_render_samples = 32  # converge the shadow edge: this measures the light, not the 4-sample noise
    camera.data.type, camera.data.ortho_scale, camera.data.shift_y = "ORTHO", 30, 0
    camera.location, camera.rotation_euler = (0, 0, 30), (0, 0, 0)
    a = shoot(scene, path)
    toward = Vector((math.sin(math.radians(HEADING)), math.cos(math.radians(HEADING)), 0))
    return float(luma(patch(a, scene, camera, -toward * 2.4, 2)).mean() / luma(patch(a, scene, camera, toward * 7, 2)).mean())


def check_shadows(root):
    ratios = {p: shadow_ratio(p, root / f"shadow-{p}.png") for p in ("day", "golden", "sunset", "night", "aurora")}
    print("shadow / lit ground", {k: round(v, 3) for k, v in ratios.items()})
    for preset, band in (("day", REF["shadow_day"]), ("night", REF["shadow_night"])):
        assert band[0] - SHADOW_TOLERANCE <= ratios[preset] <= band[1] + SHADOW_TOLERANCE, (preset, ratios)
    return ratios


def hide_curtains(scene, hidden):
    for obj in bpy.data.collections["Kreelux Sky"].objects:
        if obj.type == "MESH":
            obj.hide_render = hidden


def ray_share(part):
    """Mean width of the lit runs in the middle third of a band's rows, as a share of frame height."""
    rows = np.nonzero(part.any(1))[0]
    runs = []
    for row in rows[len(rows) // 3:2 * len(rows) // 3]:
        edges = np.diff(np.concatenate([[0], part[row].astype(int), [0]]))
        runs += [stop - start for start, stop in zip(np.nonzero(edges == 1)[0], np.nonzero(edges == -1)[0])
                 if start > 0 and stop < part.shape[1]]  # runs cut by the frame edge are not whole rays
    assert len(runs) > 20, f"only {len(runs)} whole rays to measure"
    return float(np.mean(runs)) / part.shape[0]


def check_fill(root):
    """Less light from the sky darkens the shade to the target of new videos and leaves the sky itself as it was."""
    def shade(preset, fill):
        """How much more light the ground beside the block's shadow gets, seen from eye height with the sun ahead."""
        scene, camera = snow_field()
        scene.objects["Block"].location = (0, 0, 0)
        scene.objects["Field"].data.materials[0] = material("Sand", (.42, .32, .2))
        key = sky(scene, preset, fill=fill)
        configure_scene(scene, look="photoreal", samples=8, shadow_key=key.name, fps=60, resolution=RES)
        camera.data.shift_y, camera.location = 0, (.6, -11, 1.7)
        face(camera, 0, -4)
        a = shoot(scene, root / f"fill-{preset}-{fill}.png")
        lit, dark = (patch(a, scene, camera, point, 2) for point in ((1.9, -3.2, 0), (0, -2.6, 0)))
        lit, dark = (luma(np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)).mean() for c in (lit, dark))
        return float(lit / dark), a[:RES[1] // 5]

    for preset in ("day", "sunset"):
        (pale, above), (deep, same) = shade(preset, 1), shade(preset, .5)
        print(f"{preset}: sunny ground gets {pale:.1f} times the light of the shade, with half the sky's light {deep:.1f} times")
        assert judge("shade", pale)["status"] != "pass" and judge("shade", deep)["status"] == "pass", (preset, pale, deep)
        assert np.abs(above - same).max() < .01, preset
    for wrong in (0, 1.2, True, "half"):
        try:
            sky(bpy.context.scene, "day", fill=wrong)
        except ValueError:
            continue
        raise AssertionError(f"fill={wrong!r} was taken")


def check_aurora(root):
    scene, camera = snow_field()
    key = sky(scene, "aurora", sun_heading=HEADING)
    configure_scene(scene, look="fast", samples=4, shadow_key=key.name, fps=60, resolution=MEASURE_RES)
    face(camera, HEADING + 180, pitch=18)
    bands = [o for o in bpy.data.collections["Kreelux Sky"].objects if o.type == "MESH"]
    assert AURORA_BANDS in (3, 4) and len(bands) == AURORA_BANDS
    assert len({o.location.length for o in bands} | {round(o.dimensions.length, 2) for o in bands}) > 1
    first = shoot(scene, root / "aurora-1.png", frame=1)
    later = shoot(scene, root / "aurora-121.png", frame=121)
    hide_curtains(scene, True)
    bare = shoot(scene, root / "aurora-bare.png", frame=1)
    mask = np.abs(first - bare).max(-1) > .05
    assert mask.mean() > .02, f"curtains cover only {mask.mean():.3f} of the frame"
    # Each band is green at the bottom and bluer at the top: judge the bands one at a time.
    leans, shares = [], []
    for lone in bands:
        for obj in bands:
            obj.hide_render = obj is not lone
        part = np.abs(shoot(scene, root / f"aurora-{lone.name}.png") - bare).max(-1) > .05
        shares.append(ray_share(part))
        spans = np.nonzero(part.any(1))[0]
        third = max(len(spans) // 3, 1)
        low, high = part.copy(), part.copy()
        low[:spans[-third]] = False
        high[spans[third]:] = False
        blue_minus_green = lambda pixels: float(pixels[:, 2].mean() - pixels[:, 1].mean())
        leans.append((blue_minus_green(first[low]), blue_minus_green(first[high])))
    hide_curtains(scene, False)
    print("aurora blue-minus-green (bottom, top) per band:", [(round(a, 3), round(b, 3)) for a, b in leans],
          "covered %.3f" % mask.mean(), "ray share of frame height per band:", [round(x, 3) for x in shares])
    assert all(REF["ray_share"][0] <= x <= REF["ray_share"][1] for x in shares), shares
    assert all(bottom < 0 < top for bottom, top in leans), leans
    # It moves on its own; nothing else does.
    moved = float(np.abs(first - later)[mask].mean())
    print("aurora change over 2 s: %.3f" % moved)
    assert moved > .01, moved
    # Emission only: no colour on the ground, which also does not change with time.
    ground = slice(int(.75 * MEASURE_RES[1]), MEASURE_RES[1])
    assert np.abs(first[ground] - later[ground]).max() < 2 / 255, "the ground changed over time"
    assert np.abs(first[ground] - bare[ground]).max() < 2 / 255, "curtains tinted the ground"
    assert all(not o.visible_shadow for o in bands)
    triangles = visible_triangles(scene, bpy.context.view_layer, shadow_key=key.name)
    assert triangles < 20000, triangles  # three ribbons of 576 triangles; the frame budget is 4.5 M
    return moved


def check_mirror(root):
    """The curtains reflect in a mirror under the reference look's screen-space tracing."""
    scene, camera = snow_field()
    mat = bpy.data.materials.new("Perfect mirror")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    nodes.clear()
    glossy = nodes.new("ShaderNodeBsdfGlossy")
    glossy.inputs["Color"].default_value = (1, 1, 1, 1)
    glossy.inputs["Roughness"].default_value = 0.0
    mat.node_tree.links.new(glossy.outputs[0], nodes.new("ShaderNodeOutputMaterial").inputs[0])
    scene.objects["Field"].data.materials[0] = mat
    key = sky(scene, "aurora", sun_heading=HEADING)
    configure_scene(scene, samples=4, shadow_key=key.name, fps=60, resolution=MEASURE_RES, look="reference")
    camera.data.shift_y = 0  # horizon mid-frame: a row above it mirrors to the same row below
    face(camera, HEADING + 180)
    seen = shoot(scene, root / "mirror-1.exr", linear=True)
    hide_curtains(scene, True)
    bare = shoot(scene, root / "mirror-0.exr", linear=True)
    glow = (seen - bare).clip(0).sum(-1)
    half = MEASURE_RES[1] // 2
    ratio = float(glow[half:][::-1].sum() / glow[:half].sum())
    print("mirrored curtains / direct curtains (perfect mirror, reference look): %.2f" % ratio)
    assert REF["mirror"][0] <= ratio <= REF["mirror"][1], ratio
    return ratio


def stars(root):
    scene, camera = snow_field()
    key = sky(scene, "night", sun_heading=HEADING)
    configure_scene(scene, look="fast", samples=4, shadow_key=key.name, fps=60, resolution=RES)
    face(camera, HEADING + 180, pitch=25)
    a = luma(shoot(scene, root / "night-up.png"))
    top = a[:int(.3 * RES[1])]
    spark = float((top > np.median(top) + .08).mean())
    print("night star pixels: %.4f" % spark)
    assert spark > 0.0005, spark


def check_light(root):
    """Every preset's light keeps the sun's bearing; elevations and colours follow the reference."""
    scene, camera = snow_field()
    lights = {}
    for preset in PRESETS:
        key = sky(scene, preset, sun_heading=HEADING)
        to_sun = -(key.rotation_euler.to_quaternion() @ Vector((0, 0, -1)))
        heading = math.degrees(math.atan2(to_sun.x, to_sun.y)) % 360
        assert abs(heading - HEADING) < .5 and key.data.type == "SUN" and key.data.use_shadow, (preset, heading)
        lights[preset] = (math.degrees(math.asin(to_sun.z)), key.data.color[0] - key.data.color[2])
    print("sun elevation and warmth per preset:", {k: (round(e), round(w, 2)) for k, (e, w) in lights.items()})
    assert REF["sun_elev_day"][0] <= lights["day"][0] <= REF["sun_elev_day"][1], lights
    assert REF["sun_elev_golden"][0] <= lights["golden"][0] <= REF["sun_elev_golden"][1], lights
    assert lights["sunset"][0] < lights["golden"][0] < lights["day"][0], lights
    assert lights["golden"][1] > lights["day"][1] + .3 and lights["sunset"][1] >= lights["golden"][1], lights
    key = sky(scene, "day", sun_heading=HEADING, sun_elevation=50)
    assert abs(math.degrees(math.asin(-(key.rotation_euler.to_quaternion() @ Vector((0, 0, -1))).z)) - 50) < .5


def check_replace(root):
    scene, camera = snow_field()
    for preset in ("aurora", "day", "night", "day"):
        key = sky(scene, preset, seed=2)
    assert [c.name for c in bpy.data.collections if c.name.startswith("Kreelux Sky")] == ["Kreelux Sky"]
    assert [o.name for o in bpy.data.collections["Kreelux Sky"].objects] == [key.name]
    assert len(bpy.data.lights) == 1 and len(bpy.data.worlds) == 1 and not bpy.data.materials.get("Kreelux Aurora Curtain 1")
    assert not [m for m in bpy.data.meshes if m.name.startswith("Aurora")]
    for bad in (dict(preset="dusk"), dict(preset="day", sun_elevation=95), dict(preset="day", seed=1.5),
                dict(preset="day", sun_heading=float("nan"))):
        try:
            sky(scene, **bad)
        except ValueError:
            continue
        raise AssertionError(f"accepted {bad}")
    # The returned light is the shadow key configure_scene accepts, and the only shadow caster.
    configure_scene(scene, look="fast", samples=4, shadow_key=key.name, fps=60, resolution=RES)
    assert [light.name for light in bpy.data.lights if light.use_shadow] == [key.data.name]


# --- haze -----------------------------------------------------------------------------------------------

def emissive(name, color):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    nodes.clear()
    emission = nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = (*color, 1)
    mat.node_tree.links.new(emission.outputs[0], nodes.new("ShaderNodeOutputMaterial").inputs[0])
    return mat


def haze_field(boxes, resolution=RES):
    """Orange emissive ground with near-black 4 m boxes (name, distance, side) seen under the day sky."""
    scene, camera = snow_field()
    camera.location.z = 8  # high enough that far ground sits well below the horizon
    scene.objects["Field"].data.materials[0] = emissive("Orange ground", (.55, .34, .10))
    scene.collection.objects.unlink(scene.objects["Block"])
    for name, distance, side in boxes:
        box = scene.objects["Field"].copy()
        box.data = bpy.data.meshes.new(name)
        box.data.from_pydata([(x, y, z) for z in (0, 4) for y in (-2, 2) for x in (-2, 2)], [],
                             [(0, 1, 3, 2), (4, 6, 7, 5), (0, 2, 6, 4), (1, 5, 7, 3), (0, 4, 5, 1), (2, 3, 7, 6)])
        box.data.materials.append(emissive("Dark " + name, (.004, .004, .004)))
        box.name = name
        box.location = (side * distance * math.tan(math.radians(12)), distance, 0)
        scene.collection.objects.link(box)
    key = sky(scene, "day", sun_heading=180)  # behind the camera, which looks along +Y
    configure_scene(scene, look="fast", samples=4, shadow_key=key.name, fps=60, resolution=resolution)
    face(camera, 0)
    return scene, camera


def patch(a, scene, camera, point, radius=1):
    u, v, _ = world_to_camera_view(scene, camera, Vector(point))
    x, y = round(u * RES[0]), round((1 - v) * RES[1])
    return a[y - radius:y + radius + 1, x - radius:x + radius + 1]


def contrast(a, scene, camera, name):
    box = scene.objects[name]
    x, y, _ = box.location
    dark = patch(a, scene, camera, (x, y - 2.01, 1.5))
    ground = patch(a, scene, camera, (x + 4.5, y - 2.01, 0))
    return float(luma(ground).mean() - luma(dark).mean())


def check_haze(root):
    boxes = [("Near", 25, -1), ("Mid", 70, 0), ("Far", 160, 1)]
    scene, camera = haze_field(boxes)
    plain = shoot(scene, root / "haze-off.png")
    base = [contrast(plain, scene, camera, n) for n, _, _ in boxes]
    distance_haze(scene, start=10, end=150)
    hazy = shoot(scene, root / "haze-on.png")
    fall = [contrast(hazy, scene, camera, n) for n, _, _ in boxes]
    print("box contrast without haze", np.round(base, 3), "with haze", np.round(fall, 3))
    assert max(base) - min(base) < .15 * max(base), base          # the fall is the haze, not the lighting
    assert fall[0] > fall[1] > fall[2] and fall[2] < .5 * fall[0], fall
    horizon = round(HORIZON * RES[1])
    sky_rows = slice(0, horizon - 8)
    assert np.abs(hazy[sky_rows] - plain[sky_rows]).max() < 2 / 255, "haze changed the sky"
    # Ladder: saturation falls from the near ground to just below the horizon, toward the sky's.
    near = np.median(saturation(plain[-30:]))
    below = np.median(saturation(hazy[horizon + 3:horizon + 10]))
    above = np.median(saturation(hazy[horizon - 10:horizon - 3]))
    print("saturation near %.2f, just below horizon %.2f, sky at horizon %.2f" % (near, below, above))
    assert near > .35 and below < .20 and abs(below - above) < .1, (near, below, above)
    # Far darks lift to 0.7-0.9 of the horizon luma.
    far = luma(patch(hazy, scene, camera, scene.objects["Far"].location + Vector((0, -2.01, 1.5)))).min()
    lift = float(far / luma(hazy[horizon - 10:horizon - 3]).mean())
    print("far dark / horizon luma %.2f" % lift)
    assert REF["haze_lift"][0] <= lift <= REF["haze_lift"][1], lift
    return near, below, above, lift


def check_fringe(root):
    """No outline at a silhouette: edge pixels (part sky, part land) are hazed like the land beside them."""
    cloud = PRESETS["day"]["cloud"]
    PRESETS["day"]["cloud"] = (0, *cloud[1:])  # a clear sky, so the sky beside the wall is one smooth colour
    try:
        scene, camera = haze_field([("Wall", 120, 0)], MEASURE_RES)
    finally:
        PRESETS["day"]["cloud"] = cloud
    camera.location.z = 1.6
    camera.rotation_euler.y = math.radians(3)  # a slanted edge crosses pixels at every coverage
    for v in scene.objects["Wall"].data.vertices:
        v.co.x, v.co.z = v.co.x * 4, v.co.z * 12
    distance_haze(scene, start=10, end=150, strength=.8)
    a = shoot(scene, root / "haze-fringe.png")
    h, w = a.shape[:2]
    worst = 0.0
    for row in range(int(.03 * h), int(.1 * h)):
        sky_side, wall_side = a[row, 4], a[row, w // 2]
        assert np.abs(sky_side - wall_side).max() > .05, "the wall is not in view"
        lo, hi = np.minimum(sky_side, wall_side), np.maximum(sky_side, wall_side)
        outside = np.maximum(lo - a[row, 4:w // 2], a[row, 4:w // 2] - hi).max()  # how far a pixel leaves the sky-to-wall range
        worst = max(worst, float(outside))
    print("silhouette outline (largest excursion from the sky-to-wall colour range): %.3f" % worst)
    assert worst < FRINGE, worst  # a part-sky edge pixel is hazed as land: the rim is a little light, never a dark outline


def check_aurora_haze(root):
    """Curtains are sky: distance_haze leaves them alone, whichever of sky() and distance_haze came first."""
    saturations = []
    for order in ("sky-first", "haze-first", "off"):
        scene, camera = snow_field()
        if order == "haze-first":
            distance_haze(scene, color=(.002, .003, .005), start=60, end=400, strength=.8)
        key = sky(scene, "aurora", sun_heading=HEADING)
        configure_scene(scene, look="fast", samples=4, shadow_key=key.name, fps=60, resolution=MEASURE_RES)
        face(camera, HEADING + 180, pitch=18)
        if order == "sky-first":
            distance_haze(scene, start=60, end=400, strength=.8)  # colour from the dark night horizon
        a = shoot(scene, root / f"aurora-haze-{order}.png")
        lit = luma(a) > .05
        assert lit.mean() > .02, order
        saturations.append(float(saturation(a)[lit].mean()))
    print("aurora saturation sky-first / haze-first / no haze:", np.round(saturations, 3))
    assert all(x >= saturations[2] * (1 - REF["aurora_haze"]) for x in saturations[:2]), saturations


def check_exempt(root):
    boxes = [("Plain", 160, -1), ("Destination", 160, 1)]
    scene, camera = haze_field(boxes)
    distance_haze(scene, start=10, end=150, exempt=["Destination"])
    a = shoot(scene, root / "haze-exempt.png")
    lows = {}
    for name, _, _ in boxes:
        lows[name] = float(np.percentile(luma(patch(a, scene, camera, scene.objects[name].location + Vector((0, -2.01, 1.5)), 2)), 5))
    print("exempt p5", lows)
    assert lows["Destination"] <= REF["exempt_p5"] and lows["Plain"] > .3, lows
    for preset in ("rain", "sunset"):  # rain brings its own haze, sunset keeps this one
        tree = look_scene(scene, preset)[0].compositing_node_group
        kept = [n.matte_id for n in tree.nodes if n.type == "CRYPTOMATTE_V2"]
        assert kept == ["Destination"], f"{preset}: the kept-clear destination fades, {kept}"
    for bad in (dict(exempt=["Nothing"]), dict(strength=2), dict(start=9, end=5), dict(preset="fog"), dict(color=(1, 1))):
        try:
            distance_haze(scene, **{"start": 10, "end": 150, **bad})
        except ValueError:
            continue
        raise AssertionError(f"accepted {bad}")


def check_crypto_pass(root):
    """A Cryptomatte pass the user turned on is not switched off by distance_haze."""
    scene, camera = haze_field([("Far", 160, 1)])
    scene.view_layers[0].use_pass_cryptomatte_object = True
    distance_haze(scene, start=10, end=150, exempt=["Far"])
    distance_haze(scene, start=10, end=150)
    assert scene.view_layers[0].use_pass_cryptomatte_object


def check_int_numbers(root):
    """PRESETS can be tuned with whole numbers (1, not 1.0)."""
    scene, camera = snow_field()
    gain = PRESETS["day"]["gain"]
    PRESETS["day"]["gain"] = 1
    try:
        sky(scene, "day")
    finally:
        PRESETS["day"]["gain"] = gain


def check_haze_presets(root):
    results = {}
    for preset in ("cool", "golden", "whiteout"):
        scene, camera = haze_field([("Far", 160, 0)])
        distance_haze(scene, start=10, end=150, preset=preset)
        a = shoot(scene, root / f"haze-{preset}.png")
        dark = patch(a, scene, camera, scene.objects["Far"].location + Vector((0, -2.01, 1.5)))
        results[preset] = (float(luma(dark).mean()), float((dark[..., 0] - dark[..., 2]).mean()))
    print("far dark luma and warmth by haze preset:", {k: tuple(round(x, 3) for x in v) for k, v in results.items()})
    assert results["golden"][1] > results["cool"][1] + .1, results       # warm haze
    assert results["whiteout"][0] > results["cool"][0] + .1, results     # whiteout lifts darks furthest


def wired(tree):
    """Names along the picture path: Group Output <- ... <- Render Layers."""
    out, chain = next(n for n in tree.nodes if n.type == "GROUP_OUTPUT"), []
    node = out
    while node.inputs and node.inputs[0].is_linked or node.type == "GROUP_OUTPUT":
        socket = node.inputs[0] if node.type in {"GROUP_OUTPUT", "GLARE"} else node.inputs[6]
        node = socket.links[0].from_node
        chain.append(node.name if node.type != "GLARE" else node.label)
        if node.type == "R_LAYERS":
            break
    return chain


def check_glare(root):
    for order in ("glare-first", "haze-first"):
        scene, camera = haze_field([("Far", 160, 1)])
        if order == "glare-first":
            configure_glare(scene)
        for _ in range(2):  # idempotent
            distance_haze(scene, start=10, end=150, exempt=["Far"])
        if order == "haze-first":
            configure_glare(scene)
            configure_glare(scene)
        tree = scene.compositing_node_group
        chain = wired(tree)
        print(order, chain)
        assert chain == ["Kreelux Sun Glare", "Kreelux Haze Mix", "Kreelux Haze Fade", "Render Layers"], chain
        names = [n.name for n in tree.nodes if n.name.startswith("Kreelux Haze")]
        assert names and not [n for n in names if n[-4:-3] == "."], names  # a rebuild leaves no ".001" duplicates
        count = len(names)
        a = shoot(scene, root / f"{order}.png")
        dark = luma(patch(a, scene, camera, scene.objects["Far"].location + Vector((0, -2.01, 1.5)), 2))
        assert dark.max() < .15, f"{order}: the exempt object lost its darks ({dark.max():.3f})"  # glare bleeds a little
        distance_haze(scene, start=20, end=300, strength=.3, exempt=[])  # updates in place, drops the exemption
        assert not [n for n in tree.nodes if n.name == "Kreelux Haze Exempt"]
        assert len([n for n in tree.nodes if n.name.startswith("Kreelux Haze")]) == count - 3, "exemption nodes left behind"
        assert not scene.view_layers[0].use_pass_cryptomatte_object, "the pass this module turned on is still on"
        assert abs(tree.nodes["Kreelux Haze Ramp"].inputs["To Max"].default_value - .3) < 1e-6
        assert len([n for n in tree.nodes if n.type == "GLARE"]) == 1 and wired(tree)[0] == "Kreelux Sun Glare"
        assert luma(shoot(scene, root / f"{order}-updated.png")).mean() > .05
    before = tuple(scene.compositing_node_group.nodes["Kreelux Haze Colour"].outputs[0].default_value)[:3]
    sky(scene, "golden", sun_heading=HEADING)  # a rebuilt sky recolours a sky-coloured haze
    after = tuple(scene.compositing_node_group.nodes["Kreelux Haze Colour"].outputs[0].default_value)[:3]
    assert np.allclose(after, scene.world["kreelux_horizon"], atol=1e-5) and not np.allclose(before, after), (before, after)


def check_looks(root):
    for preset in ("golden", "aurora"):
        for look in ("fast", "reference"):
            scene, camera = snow_field()
            key = sky(scene, preset, sun_heading=HEADING)
            configure_scene(scene, samples=4, shadow_key=key.name, fps=60, resolution=(1080, 1440), look=look)
            face(camera, HEADING + 180, pitch=18 if preset == "aurora" else 0)
            distance_haze(scene, start=40, end=400, preset="golden" if preset == "golden" else None)  # the aurora gets the night horizon
            triangles = visible_triangles(scene, bpy.context.view_layer, shadow_key=key.name)
            assert triangles < TRIANGLE_BUDGET, triangles
            began = time.time()
            a = shoot(scene, root / f"full-{preset}-{look}.png")
            print(f"{preset} {look}: 1080x1440 frame rendered in {time.time() - began:.1f} s, {triangles} triangles")
            assert a.shape[:2] == (1440, 1080) and (a.max(-1) >= .99).mean() < REF["clip"]


def check_looks_of_one_place(root):
    """Four looks share one place and camera, each with its own sky, sun and haze; the first scene keeps its own."""
    scene, camera = snow_field()
    scene.objects["Field"].data.materials[0] = material("Sand", (.45, .34, .2))
    face(camera, HEADING + 180)
    base = sky(scene, "day", sun_heading=HEADING)
    distance_haze(scene, start=60, end=900, strength=.3)
    looks = {preset: look_scene(scene, preset, sun_heading=HEADING) for preset in ("rain", "storm", "snow", "sunset", "rain")}
    looks["day"] = scene, base
    assert len(bpy.data.scenes) == len(bpy.data.worlds) == 5, [w.name for w in bpy.data.worlds]
    stats = {}
    for preset, (place, key) in looks.items():
        bpy.context.window.scene = place
        assert place.camera == camera and place.objects["Field"] == scene.objects["Field"]
        assert [o for o in place.objects if o.type == "LIGHT"] == [key], preset
        layers = [n for n in place.compositing_node_group.nodes if n.type == "R_LAYERS"]
        assert [n.scene for n in layers] == [place], preset
        configure_scene(place, look="fast", samples=4, shadow_key=key.name, fps=60, resolution=RES)
        a = shoot(place, root / f"look-{preset}.png")
        stats[preset] = sky_stats(a) | dict(ground=float(luma(a[-60:]).mean()))
        assert stats[preset]["clip"] < REF["clip"], (preset, stats[preset])
    print("looks of one place:", {k: {n: round(v, 2) for n, v in s.items()} for k, s in stats.items()})
    lumas = [stats[p]["sky_luma"] for p in ("storm", "rain", "snow")]
    assert lumas[0] + .06 < lumas[1] < lumas[2] - .15, lumas
    assert all(stats[p]["sat"] < .35 for p in ("storm", "rain", "snow")) and stats["day"]["sat"] > .35, stats
    assert stats["rain"]["ground"] < stats["day"]["ground"] - .1, stats
    # A new sky in the first scene leaves the looks alone.
    sky(scene, "golden")
    assert all(place.world and [o for o in place.objects if o.type == "LIGHT"] == [key]
               for preset, (place, key) in looks.items() if preset != "day")


def main():
    with TemporaryDirectory() as folder:
        root = Path(folder)
        check_presets(root)
        check_shadows(root)
        check_fill(root)
        check_aurora(root)
        check_mirror(root)
        stars(root)
        check_light(root)
        check_replace(root)
        check_looks_of_one_place(root)
        check_haze(root)
        check_fringe(root)
        check_aurora_haze(root)
        check_exempt(root)
        check_crypto_pass(root)
        check_int_numbers(root)
        check_haze_presets(root)
        check_glare(root)
        check_looks(root)
    print("PASS: skies by time of day, aurora, distance haze with exemptions, glare coexistence, both looks")


if __name__ == "__main__":
    main()

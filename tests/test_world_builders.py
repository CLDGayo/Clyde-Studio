"""Blender 5.2 check for build_world.py: water_surface, clear_surface (mirror, beneath, frost, idempotence) and underwater_view.

blender -t 2 -b --factory-startup --python-exit-code 1 --python tests/test_world_builders.py -- [--out DIR]
Tiny renders (270x360, 4 samples) measure every target; one 1080x1440 frame per look proves both looks render, and
check_grain adds four more (reference look at 4 and 64 samples, frost 0 and 0.5).
--out keeps the renders for a human check (default: a temporary folder).
"""

import argparse
import colorsys
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_modular_set import sky_world, sun_light  # noqa: E402
from build_world import (CELL_FRAC, FOG_COLOR, FOG_DEPTH, SHAFT_TILT_DEG, UNDERSIDE, clear_surface,  # noqa: E402
                         ray_trace_water, underwater_view, water_material, water_surface)
from fast_eevee_scene import TRIANGLE_BUDGET, configure_scene, visible_triangles  # noqa: E402
from render_fast_eevee_shots import noting_changes  # noqa: E402

TINY = (270, 360)
HORIZON = 0.38           # eye-level frame: the horizon sits 38% from the top
MIRROR = ((0.03, 0.94), (0.20, 0.57), (0.40, 0.24))   # reference reflection ratios, share of frame height below it
MIRROR_TOLERANCE = 0.12
FROST_SATURATION = (0.07, 0.20)   # reference 0.14 at frost=1
LUMA = np.array([0.2126, 0.7152, 0.0722])


def new_scene(look="fast", size=TINY):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.world = sky_world("Test sky")
    sun = sun_light(scene.collection, "Test sun", (0, 0, 20), Vector((0.3, 0.2, -1)).normalized(), 3, (1, 0.9, 0.8), True)
    camera = bpy.data.objects.new("Test camera", bpy.data.cameras.new("Test camera"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.data.lens, camera.data.clip_end = 35, 1000
    configure_scene(scene, samples=4, shadow_key=sun.name, resolution=size, look=look)
    return scene, camera


def aim(camera, eye, target):
    camera.location = eye
    camera.rotation_euler = (Vector(target) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()


def colour(name, rgb):
    mat = bpy.data.materials.new(name)
    mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*rgb, 1)
    return mat


def cube(scene, name, where, size, mat):
    mesh = bpy.data.meshes.new(name)
    geometry = bmesh.new()
    bmesh.ops.create_cube(geometry, size=1)
    geometry.to_mesh(mesh)
    geometry.free()
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.location, obj.scale = where, size
    return obj


def load(path):
    image = bpy.data.images.load(str(path))
    image.colorspace_settings.name = "Non-Color"  # raw stored values: linear for EXR, display for PNG
    width, height = image.size
    data = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(data)
    bpy.data.images.remove(image)
    return data.reshape(height, width, 4)[::-1, :, :3]  # top row first


def shoot(scene, folder, name):
    """Render one frame; returns (linear, display) arrays, both (H, W, 3) with the top row first."""
    render = scene.render
    render.use_overwrite = True
    render.image_settings.file_format, render.image_settings.color_depth = "OPEN_EXR", "32"
    render.filepath = str(Path(folder) / name)
    started = time.time()
    assert bpy.ops.render.render(write_still=True) == {"FINISHED"}
    seconds = time.time() - started
    render.image_settings.file_format, render.image_settings.color_depth = "PNG", "8"
    bpy.data.images["Render Result"].save_render(str(Path(folder) / f"{name}.png"), scene=scene)
    return load(Path(folder) / f"{name}.exr"), load(Path(folder) / f"{name}.png"), seconds


def saturation(rgb):
    top, bottom = rgb.max(-1), rgb.min(-1)
    return np.where(top > 1e-6, (top - bottom) / np.maximum(top, 1e-6), 0)


def spot(image, scene, camera, point, radius=3):
    """Median colour of a small patch around a world point (scratches and bubbles are sparse white detail)."""
    x, y, _ = world_to_camera_view(scene, camera, Vector(point))
    height, width = image.shape[:2]
    column, row = int(x * width), int((1 - y) * height)
    return np.median(image[row - radius:row + radius + 1, column - radius:column + radius + 1].reshape(-1, 3), axis=0)


def raises(call, text):
    try:
        call()
    except ValueError as error:
        assert text in str(error), error
    else:
        raise AssertionError(f"expected a ValueError about {text!r}")


def counts():
    nodes = sum(len(m.node_tree.nodes) for m in bpy.data.materials if m.node_tree)
    return (len(bpy.data.objects), len(bpy.data.lightprobes), len(bpy.data.materials), len(bpy.data.meshes),
            len(bpy.data.node_groups), nodes)


def check_bad_input():
    scene, _ = new_scene()
    raises(lambda: clear_surface(scene, size=0), "size must be a positive")
    raises(lambda: clear_surface(scene, size=100, frost=1.5), "frost must run from 0")
    raises(lambda: clear_surface(scene, size=100, fog_color=(0, 2, 0)), "fog_color")
    raises(lambda: clear_surface(scene, size=100, fog_depth=-1), "fog_depth must be a positive")
    raises(lambda: clear_surface(scene, size=100, beneath=["roof"]), "beneath items must be objects")
    bare = cube(scene, "Bare", (0, 0, -1), (1, 1, 1), colour("Bare", (1, 0, 0)))
    bare.data.materials.clear()
    bare.data.materials.append(None)
    raises(lambda: clear_surface(scene, size=100, beneath=[bare]), "empty material slot")
    before = counts()
    for seed in (None, 1.5, "3", True):  # refused before any data block is made
        raises(lambda: clear_surface(scene, size=100, seed=seed), "seed must be a whole number")
    assert counts() == before and "Kreelux Clear Surface" not in bpy.data.objects, "a refused seed left data behind"
    surface = clear_surface(scene, size=100, seed=2)
    before = counts()
    for seed in (None, 1.5, "3", True):
        raises(lambda: underwater_view(scene, surface, seed=seed), "seed must be a whole number")
    assert counts() == before and "kreelux_seed" not in surface and "kreelux_floor" not in surface, "a refused seed changed the surface"
    assert UNDERSIDE not in surface.data.materials[1].node_tree.nodes
    scene, _ = new_scene()
    foreign = bpy.data.objects.new("Kreelux Clear Surface", None)
    scene.collection.objects.link(foreign)
    raises(lambda: clear_surface(scene, size=100), "was not built by build_world")
    raises(lambda: underwater_view(scene, foreign), "Pass the surface object")


def check_mirror(look, folder, view=False, lens=35):
    """Reflection ratios below the horizon, and a tall object mirrored below its base.

    view=True builds underwater_view first: the surface must still look the same from above.
    lens re-checks the same frame-share targets with another focal length: the ramp follows the camera.
    """
    scene, camera = new_scene(look)
    camera.data.lens = lens
    camera.data.shift_y = -(0.5 - HORIZON) * 360 / 360  # shift is in units of the longer side
    aim(camera, (0, -10, 1.7), (0, 0, 1.7))
    tower = cube(scene, "Tower", (0, 0, 2), (1, 1, 4), colour("Tower", (0.02, 0.02, 0.02)))
    surface = clear_surface(scene, size=400)
    if view:
        underwater_view(scene, surface)
    tag = f"{look}{'_with_view' if view else ''}{'' if lens == 35 else f'_{lens}mm'}"
    mirrored, _, _ = shoot(scene, folder, f"mirror_{tag}")
    tower.hide_render = surface.hide_render = True  # same view without the surface: sky above, abyss below
    bare, _, _ = shoot(scene, folder, f"mirror_bare_{tag}")
    height = mirrored.shape[0]
    horizon = HORIZON * height
    left = slice(15, 105)  # columns clear of the tower

    def band(image, row):
        return np.median(image[int(row) - 1:int(row) + 2, left] @ LUMA, axis=1).mean()

    ratios = []
    for share, target in MIRROR:
        row, up = horizon + share * height, max(horizon - share * height, 3)  # 40% mirrors above the frame: use its top
        beneath = band(bare, row)
        ratios.append((band(mirrored, row) - beneath) / (band(bare, up) - beneath))
    print(f"mirror {tag}: ratio at 3/20/40% below the horizon = " + " / ".join(f"{r:.2f}" for r in ratios) +
          " (reference 0.94 / 0.57 / 0.24)")
    for ratio, (share, target) in zip(ratios, MIRROR):
        assert abs(ratio - target) <= MIRROR_TOLERANCE, (look, share, ratio, target)
    assert ratios[0] > ratios[1] > ratios[2]
    # The tower stands 10 m away: its base sits 16% below the horizon at 35 mm. Its mirror image darkens those columns.
    base = HORIZON + 1.7 / 10 * lens / 36
    rows = slice(int((base + 0.06) * height), int((base + 0.16) * height))
    centre, side = slice(131, 140), np.r_[slice(60, 90), slice(180, 210)]
    inside = (mirrored[rows, centre] @ LUMA).mean()
    beside = (mirrored[rows][:, side] @ LUMA).mean()
    print(f"mirror {tag}: tower reflection {inside:.3f} against water beside it {beside:.3f}")
    assert inside < 0.75 * beside, "the tower is not mirrored below its base: only the sky reflects"


def check_above_water_shafts(folder):
    """underwater_view must not change the view from above: the shaft cards draw only for a camera under the surface."""
    for tag, eye, target in (("graze", (0, -10, 1.7), (0, 0, 1.7)), ("steep", (0, -8, 6), (0, 0, -2))):
        scene, camera = new_scene()
        camera.data.shift_y = -(0.5 - HORIZON)
        aim(camera, eye, target)
        cube(scene, "Tower", (0, 0, 2), (1, 1, 4), colour("Tower", (0.02, 0.02, 0.02)))
        surface = clear_surface(scene, size=400)
        parts = underwater_view(scene, surface)
        shown, _, _ = shoot(scene, folder, f"above_{tag}_shafts")
        for card in parts["shafts"]:
            card.hide_render = True
        hidden, _, _ = shoot(scene, folder, f"above_{tag}_no_shafts")
        change = np.abs(shown - hidden).max()
        print(f"above water ({tag}): the shaft cards change the frame by at most {change:.5f} (linear)")
        assert change < 1e-4, "shafts show through the surface from above"


GRAIN_MAX = {"reflection": 0.006, "mid ice": 0.004}   # 4 vs 64 sample luma error (0-1 display); see check_grain


def check_grain(folder):
    """The ice must not be grainy at 4 samples in the reference look: bright boxes on a far shore, mirrored.

    Noise = mean |luma(4 samples) - luma(64 samples)| of the same frame, in the boxes' reflection and on the mid ice,
    clear and at frost 0.5 (per-shot frost is normal use). Measured here (reflection / mid ice):
      the old Transparent+Glossy mix          frost 0 0.0032 / 0.0062, frost 0.5 0.0072 / 0.0172
      shade + mirror, frost on the mirror     frost 0 0.0037 / 0.0022, frost 0.5 0.0158 / 0.0052
      shade + mirror, frost on the shade      frost 0 0.0035 / 0.0023, frost 0.5 0.0039 / 0.0030
    What is left is antialiasing of the scratches and specks (detail off: 0.0009 / 0.0000 at either frost). The
    reflection band is mostly box-edge antialiasing, so its limit only guards gross grain; the mid ice (mirror weight
    0.4-0.8, where a per-pixel flip is loudest) is the one that separates them. In the rehearsal frame the old mix
    measured 0.021 / 0.017 and the pair 0.002 / 0.0003.
    """
    def grainy(mat):  # toy-plastic style micro-roughness: per-pixel sparkle in what the ice mirrors
        tree = mat.node_tree
        noise = tree.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = 400.0, 0.0
        tree.links.new(tree.nodes.new("ShaderNodeTexCoord").outputs["Object"], noise.inputs["Vector"])
        tree.links.new(noise.outputs["Fac"], tree.nodes["Principled BSDF"].inputs["Roughness"])
        return mat

    for frost in (0.0, 0.5):
        scene, camera = new_scene("reference", (1080, 1440))
        camera.data.shift_y = -0.12
        aim(camera, (0, -10, 1.7), (0, 60, 1.7))
        scene.render.use_persistent_data = False
        cube(scene, "Shore", (0, 80, 0.3), (200, 40, 0.6), grainy(colour("Shore", (0.8, 0.8, 0.85))))  # stands 0.6 m above the ice
        for index, rgb in enumerate(((1, .05, .05), (1, .5, 0), (1, .9, 0), (.1, .8, .1), (0, .5, 1), (.6, .1, .9), (1, .1, .6), (.95, .95, .95))):
            cube(scene, f"Box {index}", (-14 + 4 * index, 70, 2.1), (1.6, 1.6, 3), grainy(colour(f"Box {index}", rgb)))
        bed = cube(scene, "Lake bed", (0, 0, -10.5), (400, 400, 1), colour("Lake bed", (0.35, 0.3, 0.25)))
        clear_surface(scene, size=400, beneath=[bed], frost=frost)
        scene.eevee.taa_render_samples = 4
        _, rough, _ = shoot(scene, folder, f"grain_frost{frost}_4")
        scene.eevee.taa_render_samples = 64
        _, clean, _ = shoot(scene, folder, f"grain_frost{frost}_64")
        height = rough.shape[0]
        row = lambda y, z=0: (1 - world_to_camera_view(scene, camera, Vector((0, y, z)))[1]) * height
        bands = {"reflection": (row(60, 0) + 4, row(60, 0) + 60, slice(240, 840)), "mid ice": (row(2), row(-3), slice(None))}
        noise = {}
        for name, (top, bottom, columns) in bands.items():
            part = slice(int(top), int(bottom))
            noise[name] = np.abs(rough[part, columns] @ LUMA - clean[part, columns] @ LUMA).mean()
        print(f"grain at frost {frost}: 4 vs 64 sample luma error, reflection {noise['reflection']:.4f}, "
              f"mid ice {noise['mid ice']:.4f} (limits {GRAIN_MAX})")
        assert all(noise[name] <= GRAIN_MAX[name] for name in noise), (frost, noise)


def beneath_scene(look="fast"):
    scene, camera = new_scene(look)
    aim(camera, (0, -8, 6), (0, 0, -2))
    orange = colour("Orange", (0.6, 0.12, 0.02))
    near = cube(scene, "Near", (-2, 0, -1.5), (1, 1, 1), orange)
    deep = cube(scene, "Deep", (2, 0, -9), (1, 1, 1), orange)
    above = cube(scene, "Above", (4, 2, 1.0), (1, 1, 1), orange)
    return scene, camera, orange, near, deep, above


def top(obj):
    """Centre of a cube's top face: the camera looks down on it, so the patch never lands on an edge."""
    return obj.location + Vector((0, 0, 0.5))


def check_beneath(folder):
    scene, camera, orange, near, deep, above = beneath_scene()
    above.location = (6, 6, 1.0)  # in frame, beside the beneath pair
    surface = clear_surface(scene, size=400, beneath=[near, deep], fog_depth=FOG_DEPTH)
    assert above.material_slots[0].material is orange and near.material_slots[0].material is not orange
    assert not any(n.type == "GROUP" for n in orange.node_tree.nodes), "the tint leaked into the shared material"
    first, first_display, _ = shoot(scene, folder, "beneath_clear")
    near.hide_render = deep.hide_render = True
    without, _, _ = shoot(scene, folder, "beneath_without")
    near.hide_render = deep.hide_render = False
    fog = np.array(FOG_COLOR)
    margin = np.abs(spot(first, scene, camera, top(near)) - spot(without, scene, camera, top(near))).max()
    print(f"beneath: the near object changes its region by {margin:.3f} (linear)")
    assert margin > 0.03, "an object beneath the surface is not visible"
    gap_near = np.linalg.norm(spot(first, scene, camera, top(near)) - fog)
    gap_deep = np.linalg.norm(spot(first, scene, camera, top(deep)) - fog)
    print(f"beneath: distance to the fog colour, near {gap_near:.3f}, deep {gap_deep:.3f}")
    assert gap_deep < 0.7 * gap_near, "a deeper identical object is not closer to the fog colour"
    # Weber contrast in display space of the near object against the water beside it (reference: pale parts >= +0.2).
    def weber(display, obj):
        inside, outside = (spot(display, scene, camera, top(obj) + Vector(shift)) @ LUMA for shift in ((0, 0, 0), (0, 3, 0)))
        return (inside - outside) / outside

    clear_weber, clear_sat = weber(first_display, near), saturation(spot(first_display, scene, camera, top(near)))
    print(f"beneath: Weber contrast near {clear_weber:+.2f} (>= +0.2), deep {weber(first_display, deep):+.2f}")
    assert clear_weber >= 0.2, "near beneath parts are not pale enough against the water"
    # Frost: same call updates in place. Clear keeps the colour; white washes it out but never hides the object.
    before = counts()
    clear_surface(scene, size=400, beneath=[near, deep], frost=1.0)
    assert counts() == before
    _, frosted_display, _ = shoot(scene, folder, "beneath_frost")
    frost_sat, frost_weber = saturation(spot(frosted_display, scene, camera, top(near))), weber(frosted_display, near)
    print(f"frost: saturation clear {clear_sat:.2f} -> frost 1 {frost_sat:.2f} (reference 0.9 -> 0.14; AgX caps the clear value); "
          f"Weber contrast of the object at frost 1 {frost_weber:+.2f}")
    assert FROST_SATURATION[0] <= frost_sat <= FROST_SATURATION[1], "frost=1 is not near white at saturation 0.14"
    assert clear_sat >= 0.3, "frost=0 lost the beneath colour"
    assert frost_weber >= 0.05, "frost hid the object beneath"
    return surface


def check_idempotence():
    scene, camera, orange, near, deep, _ = beneath_scene()
    surface = clear_surface(scene, size=400, beneath=[near, deep])
    before = counts()
    again = clear_surface(scene, size=400, beneath=[near, deep])
    assert again is surface and counts() == before, (before, counts())
    parts = underwater_view(scene, surface)
    before = counts()
    assert underwater_view(scene, surface)["floor"] is parts["floor"] and counts() == before, (before, counts())
    assert clear_surface(scene, size=400, beneath=[near, deep]) is surface and counts() == before
    assert sum(n.type == "GROUP" for n in near.material_slots[0].material.node_tree.nodes) == 1, "tints stacked"
    print(f"idempotence: objects/probes/materials/meshes/groups/nodes unchanged at {before}")
    # Updates reach everything: a new fog_color recolours the underwater parts, a dropped object loses its tint.
    clear_surface(scene, size=400, beneath=[near], fog_color=(0.2, 0.0, 0.0))
    assert deep.material_slots[0].material is orange, "an object dropped from beneath keeps its tinted material"
    assert near.material_slots[0].material is not orange
    tint = next(n for n in bpy.data.materials["Kreelux Clear Surface Speck"].node_tree.nodes if n.type == "GROUP")
    assert np.allclose(tint.inputs["Fog Color"].default_value[:3], (0.2, 0.0, 0.0)), "speck tint did not follow fog_color"
    caustic = bpy.data.materials["Kreelux Clear Surface Abyss"].node_tree.nodes["Caustic Colour"]
    assert np.allclose(caustic.inputs[6].default_value[:3], (0.2, 0.0, 0.0)), "caustic colour did not follow fog_color"


def check_underwater_build_rules():
    """Caustic time follows the scene's fps even if it changes after the build; a foreign name stops the build first."""
    scene, _ = new_scene()  # configure_scene made 24 fps
    surface = clear_surface(scene, size=100)
    parts = underwater_view(scene, surface)
    scene.render.fps = 60
    scene.frame_set(61)
    drift = bpy.data.materials["Kreelux Clear Surface Abyss"].node_tree.nodes["Caustic Drift 0"].inputs[1].default_value[2]
    print(f"caustic drift at frame 61 after fps 24 -> 60: {drift:.4f} (expected {61 / 60 * 0.35:.4f})")
    assert abs(drift - 61 / 60 * 0.35) < 1e-3, "caustic time did not follow the new fps"
    scene, _ = new_scene()
    foreign = bpy.data.objects.new("Kreelux Clear Surface Shaft 14", None)
    scene.collection.objects.link(foreign)
    surface = clear_surface(scene, size=100)
    raises(lambda: underwater_view(scene, surface), "was not built by build_world")
    assert UNDERSIDE not in surface.data.materials[1].node_tree.nodes and "kreelux_floor" not in surface, "a failed build left a half-built state"


def check_two_surfaces():
    """Two surfaces at different heights each keep their own shafts and speck/bubble depth tint, call after call."""
    scene, _ = new_scene()
    low = clear_surface(scene, size=60, z=0.0, name="Low Pond")
    high = clear_surface(scene, size=60, z=8.0, name="High Pond")

    def own(surface):
        shafts = [o for o in bpy.data.objects if o.name.startswith(f"{surface.name} Shaft ")]
        tints = [next(n for n in bpy.data.materials[f"{surface.name} {kind}"].node_tree.nodes if n.type == "GROUP")
                 .inputs["Surface Z"].default_value for kind in ("Speck", "Bubble")]
        return len(shafts), {round(o.location.z, 6) for o in shafts}, tints

    for surface in (low, high, low):  # the second view of low must not move high's parts
        parts = underwater_view(scene, surface, seed=3)
        assert all(card.name.startswith(surface.name) for card in parts["shafts"])
    before = counts()
    for surface in (high, low, high):
        underwater_view(scene, surface, seed=3)
        clear_surface(scene, size=60, z=surface.location.z, name=surface.name)
    assert counts() == before, (before, counts())
    for surface in (low, high):
        count, heights, tints = own(surface)
        print(f"two surfaces: {surface.name} at z {surface.location.z:g} keeps {count} shaft cards at z {sorted(heights)}, "
              f"speck/bubble tint at z {tints}")
        assert count == 14 and heights == {surface.location.z} and tints == [surface.location.z] * 2, surface.name


def under_scene(look="fast", size=TINY):
    scene, camera = new_scene(look, size)
    camera.location = (0, 0, -3)  # the cell size is built for the camera's depth under the surface
    surface = clear_surface(scene, size=400)
    parts = underwater_view(scene, surface)
    return scene, camera, surface, parts


def check_underwater(folder):
    scene, camera, surface, parts = under_scene()
    # Looking up through the surface: the window is the brightest part, washed pale, over teal water.
    aim(camera, (0, -8, -3), (0, 0, 6))
    _, disp, _ = shoot(scene, folder, "under_up")
    luma = disp @ LUMA
    height, width = luma.shape
    grid = luma.reshape(3, height // 3, 3, width // 3).mean((1, 3))
    window = disp[:height // 3, width // 3:2 * width // 3]
    bottom = disp[2 * height // 3:]
    ratio = grid[0, 1] / grid[2].mean()
    window_sat, water_sat = saturation(window).mean(), saturation(bottom).mean()
    hue = colorsys.rgb_to_hsv(*bottom.reshape(-1, 3).mean(0))[0] * 360
    print(f"underwater: window luma {grid[0, 1]:.2f}, water below {grid[2].mean():.2f} (ratio {ratio:.1f}:1, reference ~3:1); "
          f"saturation window {window_sat:.2f} <= 0.3, water {water_sat:.2f}; water hue {hue:.0f} deg")
    assert grid[0, 1] >= grid.max() - 0.01 and grid[0].min() > grid[1:].max(), f"the window overhead is not the brightest part: {grid.round(2)}"
    assert window_sat <= 0.3, "colour seen through the window is not desaturated"
    assert abs(hue - 191) <= 10 and water_sat > window_sat, "the water is not a cool teal (reference hue 191) with peak saturation"
    assert 2.4 <= ratio <= 4.0, "luma gradient from the surface to the depth is far from 3:1"
    # Cells: crossings along a row looking at the underside just outside the window.
    camera.location, camera.rotation_euler = (0, 0, -3), (math.radians(90 + 33), 0, 0)
    _, disp, _ = shoot(scene, folder, "under_cells")
    row = (disp[height // 2 - 2:height // 2 + 3, 40:230] @ LUMA).mean(0)
    dark = (row < 0.88 * np.convolve(row, np.ones(25) / 25, "same"))[40:150]  # columns 80..190
    crossings = int((dark[1:] & ~dark[:-1]).sum())
    assert crossings >= 3, "no cell pattern on the underside"
    hit = 3 / math.sin(math.radians(33))  # slant distance of the centre ray to the surface
    # A line crosses Voronoi edges every ~0.84 cells (pi * area / perimeter of a six-sided cell).
    cell = (110 / width / crossings) / 0.84
    built = CELL_FRAC * 1.5 * 3 / hit  # built for the frame width 1.5x the camera depth away, seen from `hit`
    print(f"underwater: underside cell {cell:.3f} of frame width, built for {built:.3f} (reference 5-8%)")
    assert 0.6 * built <= cell <= 1.6 * built and 0.04 <= cell <= 0.10
    # Caustics: the floor changes with Scene Time and repeats at the same frame.
    extras = parts["shafts"] + [parts["specks"], parts["bubbles"]]
    for obj in extras:
        obj.hide_render = True
    aim(camera, (0, 0, -3), (0, 8, -12))
    scene.frame_set(1)
    one, _, _ = shoot(scene, folder, "floor_f1")
    scene.frame_set(13)
    other, _, _ = shoot(scene, folder, "floor_f13")
    scene.frame_set(1)
    same, _, _ = shoot(scene, folder, "floor_f1_again")
    change = np.abs(one - other).mean()
    print(f"underwater: caustic floor changes by {change:.4f} between frames 1 and 13 (identical frame: {np.abs(one - same).mean():.4f})")
    assert np.abs(one - same).mean() == 0 and change > 0.002, "the caustic floor does not animate with Scene Time"
    for obj in extras:
        obj.hide_render = False


def check_shafts_and_fog(folder):
    scene, camera, surface, parts = under_scene()
    for card in parts["shafts"]:
        top = (card.data.vertices[0].co + card.data.vertices[1].co) / 2
        foot = (card.data.vertices[2].co + card.data.vertices[3].co) / 2
        lean = math.degrees(math.atan2(math.hypot(foot.x - top.x, foot.y - top.y), top.z - foot.z))
        assert abs(lean - SHAFT_TILT_DEG) < 0.5 and 15 <= lean <= 20, lean
    # Shaft brightness by depth: render with and without the shafts, look at the difference in three depth bands.
    aim(camera, (0, -22, -6), (0, 0, -6))
    for obj in (parts["specks"], parts["bubbles"]):
        obj.hide_render = True
    with_shafts, _, _ = shoot(scene, folder, "shafts_on")
    for card in parts["shafts"]:
        card.hide_render = True
    without, _, _ = shoot(scene, folder, "shafts_off")
    added = (with_shafts - without).mean(-1)
    height = added.shape[0]
    metres_per_row = 22 * 36 / 35 / height   # frame height at the shafts' distance: 22 m * sensor 36 / lens 35
    bands = []
    for lo, hi in ((0, 4), (4, 8), (8, 12)):
        rows = slice(int(height / 2 - (6 - lo) / metres_per_row), int(height / 2 - (6 - hi) / metres_per_row))
        bands.append(float(added[rows].mean()))
    print(f"shafts: added brightness by depth 0-4 / 4-8 / 8-12 m = {bands[0]:.4f} / {bands[1]:.4f} / {bands[2]:.4f}")
    assert bands[0] > bands[1] > bands[2] > -1e-6 and bands[0] > 0.002, "shaft brightness does not fall with depth"
    for card in parts["shafts"]:
        card.hide_render = False
    # Distance fog under the surface: three identical objects 4, 9 and 16 m away.
    for obj in (parts["specks"], parts["bubbles"]):
        obj.hide_render = True
    paint = colour("Fog test", (0.8, 0.3, 0.1))
    objs = [cube(scene, f"Fog {d}", (x, d, -3), (1, 1, 1), paint) for x, d in ((-1.2, 4), (0, 9), (2.5, 16))]
    clear_surface(scene, size=400, beneath=objs)
    aim(camera, (0, 0, -3), (0, 10, -3))
    lin, _, _ = shoot(scene, folder, "fog")
    gaps = [float(np.linalg.norm(spot(lin, scene, camera, o.location, 2) - np.array(FOG_COLOR))) for o in objs]
    print("underwater fog: distance to the fog colour at 4 / 9 / 16 m = " + " / ".join(f"{g:.3f}" for g in gaps))
    assert gaps[0] > gaps[1] > gaps[2] and gaps[2] < 0.5 * gaps[0], "fog does not grow with distance under the surface"
    # Specks drift with Scene Time.
    specks = parts["specks"]

    def positions(frame):
        scene.frame_set(frame)
        geometry = specks.evaluated_get(bpy.context.evaluated_depsgraph_get()).evaluated_geometry()
        return np.array([item.value.translation for item in geometry.instances_pointcloud().attributes["instance_transform"].data])

    start, later = positions(1), positions(61)
    print(f"specks: {len(start)} instances, mean drift {np.linalg.norm(later - start, axis=1).mean():.3f} m in 1 s at 60 fps")
    assert len(start) == 600 and np.abs(later - start).max() > 0.01


def check_both_looks(folder):
    for look in ("fast", "reference"):
        scene, camera, surface, parts = under_scene(look, (1080, 1440))
        camera.data.shift_y = -0.12
        aim(camera, (0, -10, 1.7), (0, 0, 1.7))
        cube(scene, "Tower", (0, 0, 2), (1, 1, 4), colour("Tower", (0.02, 0.02, 0.02)))
        triangles = visible_triangles(scene, scene.view_layers[0], shadow_key="Test sun")
        assert triangles < TRIANGLE_BUDGET, triangles
        _, _, cold = shoot(scene, folder, f"full_{look}")
        _, _, warm = shoot(scene, folder, f"full_{look}_second")
        print(f"render {look} 1080x1440, 4 samples: first frame {cold:.2f} s, second {warm:.2f} s; {triangles} triangles (budget {TRIANGLE_BUDGET})")
        aim(camera, (0, -8, -3), (0, 0, 6))
        _, _, under = shoot(scene, folder, f"full_{look}_under")
        print(f"render {look} underwater 1080x1440: {under:.2f} s")


def check_water_is_traced(folder):
    """Ray tracing off loses the tower's reflection and the block beneath, and nothing above the water."""
    scene, camera = new_scene("photoreal", (540, 960))
    aim(camera, (0, -10, 2.5), (0, 0, 0.5))
    cube(scene, "Tower", (1, 0, 2), (1, 1, 4), colour("Tower", (0.02, 0.02, 0.02)))
    block = cube(scene, "Block", (-0.6, -5, -0.8), (1, 1, 1), colour("Block", (0.8, 0.1, 0.02)))
    water_surface(scene, size=400, beneath=[block], ripple=0)
    traced, _, _ = shoot(scene, folder, "water_traced")
    scene.eevee.use_raytracing = False
    plain, _, _ = shoot(scene, folder, "water_untraced")
    where = {"reflection": (0.9, -2.7, 0), "refraction": top(block), "sky": (-2.5, 0, 3.5)}
    change = {name: float(np.abs(spot(traced, scene, camera, at) - spot(plain, scene, camera, at)).max())
              for name, at in where.items()}
    print("water: ray tracing changes " + ", ".join(f"{name} by {v:.4f}" for name, v in change.items()) + " (linear)")
    seen = spot(traced, scene, camera, where["refraction"])
    beside = spot(traced, scene, camera, where["refraction"] + Vector((-1.2, 0, 0)))
    print(f"water: red over blue, block {seen[0] / seen[2]:.2f}, beside it {beside[0] / beside[2]:.2f}")
    assert change["reflection"] > 0.1 and change["refraction"] > 0.1 and change["sky"] < 0.005, change
    assert seen[0] / seen[2] > 2 * beside[0] / beside[2], "the block beneath does not show"


def check_water_stays_traced():
    """Water keeps ray tracing on in the fast look, at the fast look's other settings; a dry or hidden scene pays nothing."""
    scene, _ = new_scene()
    assert not scene.eevee.use_raytracing
    surface = water_surface(scene, size=100)

    def traced():
        configure_scene(scene, samples=4, shadow_key="Test sun", resolution=TINY, look="fast")
        return scene.eevee.use_raytracing

    assert traced() and scene.eevee.ray_tracing_method == "SCREEN" and scene.eevee.shadow_resolution_scale == 0.5
    surface.hide_render = True
    assert not traced()
    pond = colour("Pond", (0.1, 0.4, 0.5))
    pond.surface_render_method = "BLENDED"
    pond.node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = 0.4
    cube(scene, "Pond", (0, 0, 0), (4, 4, 0.1), pond)
    assert not traced()
    ray_trace_water(pond)
    before = counts()
    ray_trace_water(pond)
    assert counts() == before and pond.surface_render_method == "DITHERED" and pond.use_raytrace_refraction and traced()
    group, = (n for n in pond.node_tree.nodes if n.type == "GROUP")
    assert not scene.objects["Pond"].visible_shadow  # it would darken the bed
    tint = group.inputs["Color"].links[0].from_node  # alpha 0.4: the colour over that much of the bed
    assert np.allclose(tint.inputs[7].default_value[:3], (0.1, 0.4, 0.5)) and abs(tint.inputs[0].default_value - 0.4) < 1e-6
    assert group.inputs["Normal"].is_linked
    assert pond.node_tree.nodes["Material Output"].inputs["Surface"].links[0].from_node == group
    puddle = colour("Puddle", (0.1, 0.4, 0.5))  # masked water keeps its edge
    nodes, link = puddle.node_tree.nodes, puddle.node_tree.links.new
    mask = nodes.new("ShaderNodeTexChecker").outputs[1]
    link(mask, nodes["Principled BSDF"].inputs["Alpha"])
    ray_trace_water(puddle)
    edge = nodes["Material Output"].inputs["Surface"].links[0].from_node
    assert edge.inputs[0].links[0].from_socket == mask and edge.inputs[1].links[0].from_node.type == "BSDF_TRANSPARENT"
    glow = bpy.data.materials.new("Glow")
    glow.node_tree.nodes.clear()
    raises(lambda: ray_trace_water(glow), "no Principled or Glass")
    assert not glow.get("kreelux_water")
    deep = colour("Deep", (0, 0.05, 0.1))  # opaque water stays opaque, and mirrors
    ray_trace_water(deep)
    shader = deep.node_tree.nodes["Principled BSDF"]
    assert shader.outputs[0].is_linked and abs(shader.inputs["Roughness"].default_value - 0.1) < 1e-6


def check_water_rebuild():
    scene, _, orange, near, deep, _ = beneath_scene()
    surface = water_surface(scene, size=100, beneath=[near, deep])
    underwater_view(scene, surface)
    assert surface.data.materials[0] not in bpy.data.user_map(subset=[scene])[scene], "appending this water would bring its scene"
    before = counts()
    assert water_surface(scene, size=100, beneath=[near, deep], ripple=0.8) is surface and counts() == before
    assert not bpy.data.lightprobes
    assert abs(surface.data.materials[0].node_tree.nodes["Water Ripple"].outputs[0].default_value - 0.8) < 1e-6
    water_surface(scene, size=100, beneath=[near])
    assert deep.material_slots[0].material is orange and near.material_slots[0].material is not orange
    for bad, text in ((dict(size=0), "size must be a positive"), (dict(size=9, ripple=2), "ripple must run from 0"),
                      (dict(size=9, depth=0), "depth must be a positive"), (dict(size=9, color=(0, 2, 0)), "color")):
        raises(lambda: water_surface(scene, **bad), text)
    colour("Mine", (1, 0, 0))
    raises(lambda: water_material("Mine"), "was not built by build_world")


def check_water_moves(folder):
    """Ripples move by themselves, alike at each visit to a frame, and the still-frame saver sees them."""
    scene, camera = new_scene("photoreal")
    aim(camera, (0, -10, 2), (0, 0, 0))
    cube(scene, "Tower", (0, 0, 2), (1, 1, 4), colour("Tower", (0.02, 0.02, 0.02)))
    water_surface(scene, size=400)
    frames = []
    with noting_changes() as kinds:
        for frame in (1, 2, 13, 1):
            kinds.clear()
            scene.frame_set(frame)
            assert kinds - {"Scene"}, (frame, kinds)
            frames.append(shoot(scene, folder, f"water_moves_{frame}")[0])
    first, next_, later, again = frames
    step, change, same = (float(np.abs(first - other).mean()) for other in (next_, later, again))
    print(f"water: ripples change the frame by {step:.4f} in 1 frame, {change:.4f} in 12; the same frame again, {same:.4f}")
    assert change > 0.005 and 0.0005 < step < change and same < 0.1 * step


def check_water_foot(folder):
    """Ripples that would mirror what lies under the water must not glow with sky at the foot of a dark wall."""
    scene, camera = new_scene("photoreal")
    aim(camera, (0, -10, 1.7), (0, 12, 1))
    cube(scene, "Wall", (0, 12, 10), (80, 1, 24), colour("Wall", (0.02, 0.02, 0.02)))
    water_surface(scene, size=400, ripple=1)
    group = bpy.data.node_groups["Kreelux Water"]
    foot = []
    for source in (group.nodes["Ripple"].outputs[0], group.nodes["In"].outputs["Normal"]):  # as built, then untreated
        for name in ("Mirror", "Mirror share"):
            group.links.new(source, group.nodes[name].inputs["Normal"])
        image, _, _ = shoot(scene, folder, "water_foot")
        rows = [int((1 - world_to_camera_view(scene, camera, Vector((0, y, 0))).y) * image.shape[0]) for y in (11, 0)]
        foot.append(float((image[slice(*rows)] @ LUMA).mean()))
    print(f"water: at the foot of a dark wall {foot[0]:.4f}, untreated {foot[1]:.4f}")
    assert foot[0] < 0.8 * foot[1]


WATER_GRAIN = 0.006  # measured 0.0039


def check_water_grain(folder):
    scene, camera = new_scene("photoreal", (1080, 1920))
    aim(camera, (0, -10, 1.7), (0, 20, 0))
    for index, rgb in enumerate(((1, .05, .05), (1, .9, 0), (.1, .8, .1), (0, .5, 1), (.95, .95, .95))):
        cube(scene, f"Box {index}", (-6 + 3 * index, 12, 1.5), (1.6, 1.6, 3), colour(f"Box {index}", rgb))
    bed = cube(scene, "Bed", (0, 0, -3.5), (400, 400, 1), colour("Bed", (0.6, 0.5, 0.35)))
    water_surface(scene, size=400, beneath=[bed])
    shots = {}
    for samples in (8, 64):
        scene.eevee.taa_render_samples = samples
        _, shots[samples], seconds = shoot(scene, folder, f"water_grain_{samples}")
    half = slice(1100, None)  # water only
    noise = float(np.abs((shots[8] - shots[64])[half] @ LUMA).mean())
    print(f"water grain: 8 vs 64 sample luma error {noise:.4f} (limit {WATER_GRAIN})")
    assert noise <= WATER_GRAIN


def check_water_from_below(folder):
    """underwater_view works under water too: a bright window overhead, dark water below."""
    scene, camera = new_scene("photoreal")
    surface = water_surface(scene, size=400)
    parts = underwater_view(scene, surface)
    for obj in (*parts["shafts"], parts["specks"], parts["bubbles"]):
        obj.hide_render = True
    camera.data.lens = 18
    aim(camera, (0, 0, -3), (0, 4, 2))
    _, display, _ = shoot(scene, folder, "water_below")
    luma = display @ LUMA
    print(f"water from below: overhead {luma[:60].mean():.2f}, below {luma[-60:].mean():.2f}")
    assert luma[:60].mean() > 2 * luma[-60:].mean()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    with TemporaryDirectory() as temporary:
        folder = args.out.expanduser().resolve() if args.out else Path(temporary)
        folder.mkdir(parents=True, exist_ok=True)
        check_bad_input()
        check_water_is_traced(folder)
        check_water_stays_traced()
        check_water_rebuild()
        check_water_moves(folder)
        check_water_foot(folder)
        check_water_grain(folder)
        check_water_from_below(folder)
        for look in ("fast", "reference"):
            check_mirror(look, folder)
        check_mirror("fast", folder, view=True)
        check_mirror("fast", folder, lens=24)
        check_above_water_shafts(folder)
        check_beneath(folder)
        check_grain(folder)
        check_idempotence()
        check_underwater_build_rules()
        check_two_surfaces()
        check_underwater(folder)
        check_shafts_and_fog(folder)
        check_both_looks(folder)
    print("PASS: water is ray traced, moves and updates in place; clear surface mirrors scene geometry, tints beneath objects by depth, frosts, updates in place; "
          "underwater view has window, cells, caustics, shafts, specks and distance fog")


main()

"""Blender 5.2: worn paint against plain paint, measured in a rendered picture."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from finish_surfaces import apply_wear  # noqa: E402
from targets import LIMITS  # noqa: E402

WOOD = {"Hull": (.01, .13, .19), "White": (.8, .8, .78), "Sun": (.8, .4, .04)}
METAL = {"Door": (.55, .01, .01), "Night": (.012, .016, .03), "Leaf": (.05, .2, .06)}
PAINTS = {**WOOD, **METAL}
HIGH = 960


def lightness(rgb: np.ndarray) -> np.ndarray:
    linear = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4) @ (.2126, .7152, .0722)
    return np.where(linear > .008856, 116 * np.cbrt(linear) - 16, 903.3 * linear)


def blur(picture: np.ndarray, sigma: float) -> np.ndarray:
    reach = round(4 * sigma)
    weights = np.exp(-np.arange(-reach, reach + 1) ** 2 / (2 * sigma ** 2))
    for axis in (0, 1):
        padded = np.pad(picture, [(reach, reach) if a == axis else (0, 0) for a in (0, 1)], "symmetric")
        picture = np.apply_along_axis(np.convolve, axis, padded, weights / weights.sum(), "valid")
    return picture


def wear(patch: np.ndarray) -> float:
    """Stains and chips of 2 to 8 dots in a picture 960 high."""
    light = lightness(patch)
    return float((blur(light, 2) - blur(light, 8)).std())


def picture(folder: Path) -> np.ndarray:
    path = folder / "wear.png"
    bpy.context.scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(str(path), check_existing=False)
    pixels = np.array(image.pixels[:]).reshape(image.size[1], image.size[0], -1)[::-1, :, :3]
    bpy.data.images.remove(image)
    return pixels


def check(folder: Path) -> None:
    case = TestCase()
    scene = bpy.context.scene
    for obj in list(scene.objects):
        bpy.data.objects.remove(obj)
    camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    camera.data.type, camera.data.ortho_scale = "ORTHO", 6.75
    camera.location, camera.rotation_euler = (0, -9, 0), (np.pi / 2, 0, 0)
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    sun.data.energy, sun.rotation_euler = 3, (.9, 0, .5)
    for obj in (camera, sun):
        scene.collection.objects.link(obj)
    scene.camera = camera
    scene.render.engine, scene.eevee.taa_render_samples = "BLENDER_EEVEE", 8
    scene.render.resolution_x, scene.render.resolution_y = 1080, HIGH

    # Two copies of one mesh for each paint: long boards, doors below them, a row of skin at the bottom.
    places = {name: (3, .7, [(-1.6, 2.5 - .83 * row), (1.6, 2.5 - .83 * row)]) for row, name in enumerate(WOOD)}
    places |= {name: (1, 1.7, [(-2.8 + 2.24 * i, -.65), (-1.68 + 2.24 * i, -.65)]) for i, name in enumerate(METAL)}
    places["Skin"] = (3, .7, [(-1.6, -2.2), (1.6, -2.2)])
    panels = {}
    for name, (wide, high, spots) in places.items():
        bpy.ops.mesh.primitive_cube_add(size=1)
        first = bpy.context.object
        material = bpy.data.materials.new(name)
        base = material.node_tree.nodes["Principled BSDF"].inputs["Base Color"]
        base.default_value = (*PAINTS.get(name, (.5, .25, .15)), 1)
        first.data.materials.append(material)
        if name == "Leaf":  # paint from a picture or another node must keep its colour
            paint = material.node_tree.nodes.new("ShaderNodeRGB")
            paint.outputs[0].default_value = (*METAL[name], 1)
            material.node_tree.links.new(paint.outputs[0], base)
        second = first.copy()
        scene.collection.objects.link(second)
        for column, obj in enumerate((first, second)):
            obj.name = f"{name} {column}"
            obj.scale, obj.location = (wide, .1, high), (spots[column][0], 0, spots[column][1])
            panels[name, column] = obj
    bpy.context.view_layer.update()

    def patches() -> dict[tuple[str, int], np.ndarray]:
        shot, dots = picture(folder), HIGH / 6
        out = {}
        for key, obj in panels.items():
            x, y = 540 + obj.location.x * dots, HIGH / 2 - obj.location.z * dots
            across, down = (.45 * size * dots for size in (obj.scale.x, obj.scale.z))
            out[key] = shot[round(y - down):round(y + down), round(x - across):round(x + across)]
        return out

    low = LIMITS["wear"][1]
    originals = {name: bpy.data.materials[name] for name in places}
    plain = patches()
    assert all(wear(patch) < low for patch in plain.values()), "plain paint must miss the limit"

    objects = list(panels.values())
    recipes = {name: ("wood" if name in WOOD else "metal", 1) for name in PAINTS}
    for bad in ({"Hull": ("wood", 1), "Nowhere": ("wood", 1)}, {"Hull": ("glass", 1)}, {"Hull": ("wood", 0)},
                {"Hull": ("wood", 3)}):
        with case.assertRaises(ValueError):
            apply_wear(objects, bad)
    assert all(obj.active_material == originals[name] for (name, _), obj in panels.items())

    bare = bpy.data.materials.new("Glow")
    bare.node_tree.nodes.clear()
    panels["Skin", 0].material_slots[0].link = "OBJECT"
    panels["Skin", 0].material_slots[0].material = bare
    with case.assertRaisesRegex(ValueError, "Principled shader.*Glow"):
        apply_wear(objects, {"Hull": ("wood", 1), "Glow": ("metal", 1)})
    panels["Skin", 0].material_slots[0].material = originals["Skin"]
    assert panels["Hull", 0].active_material == originals["Hull"], "nothing may change before the error"

    changed = apply_wear(objects, recipes, seed=2)
    assert len(changed) == 2 * len(PAINTS)
    assert all(obj.data.materials[0] == originals[name] for (name, _), obj in panels.items()), "keep the shared mesh"
    assert panels["Skin", 0].active_material == originals["Skin"]
    worn = patches()
    for name in PAINTS:
        for column in (0, 1):
            print(f"{name:6} {column}  plain {wear(plain[name, column]):.2f}  worn {wear(worn[name, column]):.2f}")
    for name in PAINTS:
        assert min(wear(worn[name, column]) for column in (0, 1)) >= low, name
        assert np.abs(worn[name, 0] - worn[name, 1]).mean() > .01, "two copies must differ"
    assert np.abs(worn["Skin", 0] - plain["Skin", 0]).max() < .02

    def redo(**options: float) -> dict[tuple[str, int], np.ndarray]:
        for (name, _), obj in panels.items():
            obj.material_slots[0].material = originals[name]
        strength = options.pop("strength", 1)
        apply_wear(objects, {name: (kind, strength) for name, (kind, _) in recipes.items()}, **options)
        return patches()

    same, other, light = redo(seed=2), redo(seed=3), redo(seed=2, strength=.4)
    assert np.abs(same["Hull", 0] - worn["Hull", 0]).max() < .02
    assert np.abs(other["Hull", 0] - worn["Hull", 0]).mean() > .01
    for name in PAINTS:
        assert wear(light[name, 0]) + wear(light[name, 1]) < wear(worn[name, 0]) + wear(worn[name, 1]), name


with TemporaryDirectory() as temporary:
    check(Path(temporary))
print("PASS finish surfaces")

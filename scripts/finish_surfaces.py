"""Step 11 only. Add metre-scaled relief or wear to named non-character materials on a fresh import."""
from __future__ import annotations

import random
from collections.abc import Iterable

import bpy

PROFILES = {
    "TidalSand": (83, .38, .009, .65),
    "Stone": (7, .49, .066, .85),
    "Shingle": (54, .29, .009, .72),
    "SeaGlass": (2.7, .23, .075, .17),
    "TidalPools": (6, .125, .016, .15),
    "BreakerFace": (4, .29, .078, .21),
    "Whitewater": (19, .3, .04, .46),
    "Spindrift": (14, .53, .08, .4),
}


def apply_relief(objects, profiles=None):
    """Copy each named material before connecting bump. Never modify a shared cast shader."""
    recipes = profiles if profiles is not None else PROFILES
    changed = []
    for obj in objects:
        if obj.type != "MESH":
            continue
        for slot in obj.material_slots:
            original = slot.material
            if not original or original.name not in recipes or not original.node_tree:
                continue
            shader = next((n for n in original.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if shader is None or shader.inputs["Normal"].is_linked:
                continue
            scale, strength, distance, roughness = recipes[original.name]
            mat = original.copy()
            slot.link = 'OBJECT'
            slot.material = mat
            tree = mat.node_tree
            bsdf = tree.nodes[shader.name]
            if not bsdf.inputs["Roughness"].is_linked:
                bsdf.inputs["Roughness"].default_value = roughness
            coords = tree.nodes.new("ShaderNodeTexCoord")
            noise = tree.nodes.new("ShaderNodeTexNoise")
            bump = tree.nodes.new("ShaderNodeBump")
            coords.location = (-1090, -620)
            noise.location = (-855, -620)
            bump.location = (-580, -620)
            noise.inputs["Scale"].default_value = scale
            noise.inputs["Detail"].default_value = 5
            bump.inputs["Strength"].default_value = strength
            bump.inputs["Distance"].default_value = distance
            tree.links.new(coords.outputs["Object"], noise.inputs["Vector"])
            tree.links.new(noise.outputs["Fac"], bump.inputs["Height"])
            tree.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
            if original.name in ("SeaGlass", "TidalPools"):
                mat["kreelux_water"] = True
                bsdf.inputs["IOR"].default_value = 1.333
            changed.append((obj.name, original.name, mat.name))
    return changed


# Where the paint is gone, linear RGB: the dark and the light of what is under it, and the edge of a chip.
UNDER_PAINT = {"wood": ((.13, .05, .026), (.3, .16, .085), (.4, .37, .32)),
               "metal": ((.03, .009, .005), (.12, .042, .016), (.24, .08, .025))}


def apply_wear(objects: Iterable[bpy.types.Object], recipes: dict[str, tuple[str, float]], seed: int = 0
               ) -> list[tuple[str, str, str]]:
    """Fade, stain and chip painted wood or metal: {material name: (kind, strength)}. Every object wears differently."""
    if not all(kind in UNDER_PAINT and 0 < strength <= 1.5 for kind, strength in recipes.values()):
        raise ValueError(f"A wear recipe is (one of {', '.join(UNDER_PAINT)}, a strength over 0 and up to 1.5)")
    slots = [(obj, slot, slot.material) for obj in objects if obj.type == "MESH" for slot in obj.material_slots
             if slot.material and slot.material.name in recipes]
    if missing := recipes.keys() - {original.name for _, _, original in slots}:
        raise ValueError(f"No selected object has the material {', '.join(sorted(missing))}")
    if bare := {m.name for _, _, m in slots
                if not m.node_tree or all(n.type != "BSDF_PRINCIPLED" for n in m.node_tree.nodes)}:
        raise ValueError(f"Wear needs a Principled shader. Add one to, or leave out, the material "
                         f"{', '.join(sorted(bare))}")
    changed = []
    for obj, slot, original in slots:
        slot.link = "OBJECT"
        slot.material = _worn(original, obj, *recipes[original.name], seed)
        changed.append((obj.name, original.name, slot.material.name))
    return changed


def _worn(original: bpy.types.Material, obj: bpy.types.Object, kind: str, strength: float, seed: int
          ) -> bpy.types.Material:
    material = original.copy()
    tree = material.node_tree
    shader = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    base = shader.inputs["Base Color"]
    wood, once = kind == "wood", min(strength, 1)
    count = 0

    def node(name: str, inputs: dict[int | str, object], output: int | str = 0, **settings: object
             ) -> bpy.types.NodeSocket:
        """A new node. An input takes a value, another node's output, or what an input of the shader has now."""
        nonlocal count
        made = tree.nodes.new("ShaderNode" + name)
        made.location = shader.location.x - 1700 + 180 * (count // 3), shader.location.y - 700 - 280 * (count % 3)
        count += 1
        for setting, value in settings.items():
            setattr(made, setting, value)
        for place, value in inputs.items():
            if isinstance(value, bpy.types.NodeSocket) and not value.is_output:
                value = value.links[0].from_socket if value.is_linked else value.default_value
            if isinstance(value, bpy.types.NodeSocket):
                tree.links.new(value, made.inputs[place])
            else:
                made.inputs[place].default_value = value
        return made.outputs[output]

    def noise(size: list[float], scale: float, detail: float) -> bpy.types.NodeSocket:
        place = node("Mapping", {"Vector": node("TexCoord", {}, "Object"), "Location": start_at, "Scale": size})
        return node("TexNoise", {"Vector": place, "Scale": scale, "Detail": detail, "Roughness": .62})

    def ramp(value: bpy.types.NodeSocket, low: float, high: float, top: float) -> bpy.types.NodeSocket:
        return node("MapRange", {"Value": value, "From Min": low, "From Max": high, "To Max": top},
                    interpolation_type="SMOOTHSTEP")

    def mix(factor: bpy.types.NodeSocket, old: object, new: object, blend: str = "MIX") -> bpy.types.NodeSocket:
        return node("Mix", {0: factor, 6: old, 7: new}, 2, data_type="RGBA", blend_type=blend)

    def total(value: object, times: object, plus: object) -> bpy.types.NodeSocket:
        return node("Math", {0: value, 1: times, 2: plus}, operation="MULTIPLY_ADD")

    # Marks keep their size against the thing, so that a door and a hull both read in a picture they fill.
    unit = min(3, max(.3, *obj.dimensions))
    start_at = random.Random(f"{seed} {obj.name}").choices(range(100), k=3)
    sizes = [size / unit for size in obj.matrix_world.to_scale()]
    grain = list(obj.dimensions).index(max(obj.dimensions)) if wood else 2  # along the board, or down with the rain
    along = [size * (.14 if axis == grain else 1) for axis, size in enumerate(sizes)]
    patches, streaks = noise(sizes, 5, 3), noise(along, 22 if wood else 13, 4)
    chips = noise(along if wood else sizes, 17, 7)

    # Chips gather where the paint is poor and low down, where it stays wet. Stains run from them.
    height = node("SeparateXYZ", {0: node("TexCoord", {}, "Generated")}, "Z")
    poor = total(patches, .55, total(height, -.1, chips))
    start = (.9 if wood else .96) - .1 * strength
    bare = ramp(poor, start, start + .02, 1)
    edge = ramp(poor, start - .02, start - .01, .6)
    stained = total(ramp(poor, start - .16, start, once if wood else 1.5 * once), streaks, 0)

    dark, light, rim = ((*colour, 1) for colour in UNDER_PAINT[kind])
    if not wood and not base.is_linked and max(base.default_value[:3]) < .06:
        light = rim = (.4, .17, .06, 1)  # old rust would not show on almost black paint
    paint = mix(ramp(streaks, .4, .7, once if wood else .7 * once), base, (.08, .075, .07, 1), "SCREEN")
    paint = mix(ramp(patches, .35, .7, .4 * once), paint, (.5, .46, .4, 1), "MULTIPLY")
    paint = mix(edge, mix(stained, paint, dark), rim)
    tree.links.new(mix(bare, paint, mix(ramp(streaks, .35, .65, 1), dark, light)), base)
    for name, value in (("Roughness", .85), ("Metallic", 0)):
        tree.links.new(node("Mix", {0: bare, 2: shader.inputs[name], 3: value}), shader.inputs[name])
    if not shader.inputs["Normal"].is_linked:
        bump = node("Bump", {"Height": bare, "Strength": .6, "Distance": .002 * unit}, invert=True)
        tree.links.new(bump, shader.inputs["Normal"])
    return material
